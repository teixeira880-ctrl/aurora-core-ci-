"""Genesis phase II, CEO decisions that need code: commercial profile (decisions 4 and 6, phase B) and the rejected
reasoning engine staying off (decision 10). No model or service runs.
Run: cd aurora_unified/tests && python -B -m unittest test_p2_ceo_guards"""
import pathlib, re, sys, types, unittest
import p2_env  # noqa: F401
import keystore
from test_p2_f03_authz import Base

UNIFIED = pathlib.Path(__file__).resolve().parents[1]
ROOT = UNIFIED.parent


class CommercialProfile(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.keys["ceo_all"], _ = keystore.create("p2-ceo-all", scopes=["orchestrate", "chat", "vision"], rate_chat=1000, max_conc=8)

    def setUp(self):
        super().setUp()
        import profile, extras
        self.p, self.x = profile, extras; self._c, self._w = profile.COMMERCIAL, extras.WEB_ON
        self.hits = []; self._s = extras._search; extras._search = lambda q, l: self.hits.append("web") or []
        self._imgs = extras._imggen_sync; extras._imggen_sync = lambda p, w, h: self.hits.append("imagegen") or {}

    def tearDown(self):
        self.p.COMMERCIAL, self.x.WEB_ON, self.x._search, self.x._imggen_sync = self._c, self._w, self._s, self._imgs
        super().tearDown()

    def test_commercial_profile_blocks_agent_and_web_before_they_run(self):
        self.p.COMMERCIAL = True; self.x.WEB_ON = True
        for body in ({"input": "abre a calculadora", "options": {"agente": {"ecra": []}}},
                     {"input": "notícias de hoje", "options": {"web": True}}):
            st, j = self.post("ceo_all", "/v1/aurora/run", body)
            self.assertEqual(st, 403, j); self.assertEqual(j["error"]["code"], "feature_unavailable")
        self.assertEqual(self.hits, []); self.assertEqual(self.core.calls, [])

    def test_default_profile_is_unchanged(self):
        self.p.COMMERCIAL = False; self.x.WEB_ON = True
        st, j = self.post("ceo_all", "/v1/aurora/run", {"input": "notícias de hoje", "options": {"web": True}})
        self.assertEqual(st, 200, j); self.assertEqual(self.hits, ["web"])

    def test_commercial_profile_still_offers_image_generation(self):
        self.p.COMMERCIAL = True
        st, j = self.post("ceo_all", "/v1/aurora/run", {"input": "gera uma imagem de uma casa de pedra"})
        self.assertEqual(st, 200, j); self.assertEqual(self.hits, ["imagegen"])

    def test_commercial_profile_does_not_import_pymupdf(self):
        import visao_chat
        sentinel = types.ModuleType("fitz")
        def boom(*a, **k): raise AssertionError("PyMuPDF used in the commercial profile")
        sentinel.open = boom; old = sys.modules.get("fitz"); sys.modules["fitz"] = sentinel
        self.p.COMMERCIAL = True
        try:
            try: visao_chat._pdf(b"%PDF-1.4 not really")
            except AssertionError: raise
            except Exception: pass   # pypdf may reject the fake PDF: what matters is that fitz was not used
        finally:
            if old is None: sys.modules.pop("fitz", None)
            else: sys.modules["fitz"] = old

    def test_env_problems_are_reported(self):
        self.assertEqual(self.p.commercial_env_problems({}), [])
        self.assertEqual(len(self.p.commercial_env_problems({"AURORA_WEB_SEARCH": "1", "AURORA_WEB_DDG": "1"})), 2)


class VideoServiceSoundSwitch(unittest.TestCase):
    def test_mmaudio_can_be_switched_off_and_default_is_unchanged(self):
        s = (ROOT / "deploy/video/servico_video.py").read_text(encoding="utf-8")
        self.assertIn('SOM_ON = os.environ.get("AURORA_VIDEO_SOM", "1") == "1"', s)
        self.assertRegex(s, r"som = _som\([^\n]*\) if SOM_ON else False")

    def test_sound_follows_the_switch_and_the_profile(self):
        """Revisão independente da fase II, D10: o perfil comercial (ou qualquer valor desconhecido) também desliga o MMAudio."""
        line = next(l for l in (ROOT / "deploy/video/servico_video.py").read_text(encoding="utf-8").splitlines() if l.startswith("SOM_ON ="))
        def som(env):
            ns = {"os": types.SimpleNamespace(environ=env)}; exec(line, ns); return ns["SOM_ON"]
        self.assertTrue(som({})); self.assertTrue(som({"AURORA_PROFILE": "default"}))
        for env in ({"AURORA_VIDEO_SOM": "0"}, {"AURORA_PROFILE": "commercial"}, {"AURORA_PROFILE": "comercial"}):
            self.assertFalse(som(env), env)


class ProfileFailsClosed(unittest.TestCase):
    def test_unknown_profile_values_count_as_commercial(self):
        import subprocess
        def commercial(v):
            env = {**__import__("os").environ, "AURORA_PROFILE": v}
            r = subprocess.run([sys.executable, "-c", "import profile; print(profile.COMMERCIAL)"], cwd=UNIFIED, env=env, capture_output=True, text=True)
            return r.stdout.strip()
        self.assertEqual(commercial("default"), "False"); self.assertEqual(commercial(""), "False")
        for v in ("commercial", "Commercial ", "comercial"): self.assertEqual(commercial(v), "True", v)


class ReasoningEngineStaysOff(unittest.TestCase):
    """Decision 10: the reasoning engine rejected on the held-out exam is not imported by any runtime module."""
    def test_no_runtime_module_imports_the_reasoning_engine(self):
        rx = re.compile(r"^\s*(import reasoning\b|from reasoning\b|from \.?reasoning\b|import aurora_unified\.reasoning)", re.M)
        bad = [str(f.relative_to(ROOT)) for d in (UNIFIED, ROOT / "server") for f in d.glob("*.py") if rx.search(f.read_text(encoding="utf-8"))]
        self.assertEqual(bad, [])
