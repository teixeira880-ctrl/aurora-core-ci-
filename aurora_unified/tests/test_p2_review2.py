"""Genesis fase II: achados da revisão independente sem teste próprio (D8, D9) e dois pontos do Advisor (chamadas ao
serviço vozid fora do ciclo de eventos; o perfil comercial chega ao serviço de vídeo, que não lê /etc/aurora/aurora.env).
Nenhum modelo nem serviço corre. Run: cd aurora_unified/tests && python -B -m unittest test_p2_review2"""
import asyncio, pathlib, threading, unittest
import p2_env  # noqa: F401
import extras, profile
from errors import ApiError

ROOT = pathlib.Path(__file__).resolve().parents[2]


class VoiceIn(unittest.TestCase):
    def setUp(self):
        self.calls = []; self.saved = (extras._transcribe_sync, extras._raw_files, extras._vozid, profile.COMMERCIAL)
        extras._raw_files = lambda c, b, f, m: [("a.wav", b"wav")]
        extras._transcribe_sync = lambda raw: self.calls.append("stt") or ("olá", "pt")

    def tearDown(self):
        extras._transcribe_sync, extras._raw_files, extras._vozid, profile.COMMERCIAL = self.saved

    def test_commercial_refusal_comes_before_transcription(self):   # D8
        profile.COMMERCIAL = True; extras._vozid = lambda *a: self.calls.append("vozid") or {}
        for o in ({"inscrever_voz": True}, {"minha_voz": True}):
            with self.assertRaises(ApiError) as e: asyncio.run(extras.voice_in({"owner": "o"}, {"options": o}, None))
            self.assertEqual(e.exception.status, 403)
        self.assertEqual(self.calls, [])

    def test_voice_id_service_is_called_off_the_event_loop(self):
        profile.COMMERCIAL = False; seen = []
        extras._vozid = lambda *a: seen.append(threading.current_thread() is threading.main_thread()) or {"inscrito": False}
        asyncio.run(extras.voice_in({"owner": "o"}, {"options": {"minha_voz": True}}, None))
        self.assertEqual(seen, [False])


class DwgScope(unittest.TestCase):
    def test_dwg_is_read_with_the_plans_scope(self):   # D9 (= app.KIND_SCOPE)
        import orchestrator, app
        k = orchestrator.kind_of("planta.dwg", b"AC1032" + b"\0" * 64)
        self.assertEqual(k, "dwg")
        self.assertEqual(orchestrator.READ_SCOPE.get(k, "documents"), "plans")
        self.assertEqual(app.KIND_SCOPE["dwg"], "plans")


class VideoServiceProfile(unittest.TestCase):
    def test_commercial_drop_in_reaches_the_video_service(self):
        unit = (ROOT / "producao-gpu/systemd/aurora-video.service").read_text(encoding="utf-8")
        self.assertNotIn("EnvironmentFile=/etc/aurora/aurora.env", unit)   # why the drop-in is needed
        d = (ROOT / "deploy/video/aurora-video-comercial.conf").read_text(encoding="utf-8")
        self.assertIn("[Service]", d)
        self.assertIn("Environment=AURORA_PROFILE=commercial", d); self.assertIn("Environment=AURORA_VIDEO_SOM=0", d)


if __name__ == "__main__": unittest.main()
