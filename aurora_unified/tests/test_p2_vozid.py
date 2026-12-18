"""Genesis phase II (fase A): identificação pela voz, antes um patch só no servidor (deploy/vozid/instalar_vozid.sh),
agora nativa em extras.voice_in. Mantém o comportamento do instalador (inscrever_voz / minha_voz, AURORA_VOZID_LIMIAR)
e fica bloqueada no perfil comercial (decisão 6 do CEO) antes de qualquer envio ao serviço. Nenhum serviço corre.
Run: cd aurora_unified/tests && python -B -m unittest test_p2_vozid"""
import os, unittest
import p2_env  # noqa: F401
import extras, profile
from errors import ApiError


class VoiceId(unittest.TestCase):
    def setUp(self):
        self.calls = []; self.reply = {}
        self._v, self._c = extras._vozid, profile.COMMERCIAL
        extras._vozid = lambda path, owner, raw: self.calls.append((path, owner)) or self.reply.get(path, {})
        profile.COMMERCIAL = False

    def tearDown(self):
        extras._vozid, profile.COMMERCIAL = self._v, self._c
        os.environ.pop("AURORA_VOZID_LIMIAR", None)

    def run_(self, **opts): return extras._check_voice_id({"owner": "o1"}, {"options": opts}, b"wav")

    def test_no_option_no_call(self):
        self.run_(); self.assertEqual(self.calls, [])

    def test_enrol_ok_and_failure(self):
        self.reply["/inscrever"] = {"ok": True}; self.run_(inscrever_voz=True)
        self.assertEqual(self.calls, [("/inscrever", "o1")])
        self.reply["/inscrever"] = {"erro": "curto"}
        with self.assertRaises(ApiError) as e: self.run_(inscrever_voz=True)
        self.assertEqual(e.exception.code, "voz_falhou")

    def test_other_voice_refused_below_threshold(self):
        self.reply["/verificar"] = {"inscrito": True, "score": 0.10}
        with self.assertRaises(ApiError) as e: self.run_(minha_voz=True)
        self.assertEqual(e.exception.code, "outra_voz")
        self.reply["/verificar"] = {"inscrito": True, "score": 0.50}; self.run_(minha_voz=True)
        os.environ["AURORA_VOZID_LIMIAR"] = "0.60"
        with self.assertRaises(ApiError): self.run_(minha_voz=True)

    def test_not_enrolled_passes(self):
        self.reply["/verificar"] = {"inscrito": False}; self.run_(minha_voz=True)

    def test_commercial_profile_blocks_before_sending_biometrics(self):
        profile.COMMERCIAL = True
        for o in ({"inscrever_voz": True}, {"minha_voz": True}):
            with self.assertRaises(ApiError) as e: self.run_(**o)
            self.assertEqual((e.exception.status, e.exception.code), (403, "feature_unavailable"))
        self.assertEqual(self.calls, [])

    def test_voice_in_calls_the_check(self):
        import asyncio
        self._t, self._r = extras._transcribe_sync, extras._raw_files
        extras._transcribe_sync = lambda raw: ("olá", "pt"); extras._raw_files = lambda c, b, f, m: [("a.wav", b"wav")]
        try:
            self.reply["/verificar"] = {"inscrito": True, "score": 0.0}
            with self.assertRaises(ApiError): asyncio.run(extras.voice_in({"owner": "o1"}, {"options": {"minha_voz": True}}, None))
        finally: extras._transcribe_sync, extras._raw_files = self._t, self._r


if __name__ == "__main__": unittest.main()
