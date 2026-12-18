"""Liga a voz Sofia ao TTS da Aurora (extras.py): português -> serviço Sofia; se falhar ou outra língua -> Piper como antes."""
import sys
p = sys.argv[1].rstrip("/") + "/extras.py"; s = open(p, encoding="utf-8").read()
if "_tts_sofia" in s: print("já aplicado"); sys.exit(0)
a, b = "def _tts_sync(text, lang):", "async def tts(text, lang):"
assert s.count(a) == 1 and s.count(b) == 1, "extras.py diferente do esperado"
s = s.replace(a, "def _tts_piper(text, lang):")
novo = '''SOFIA_URL = os.environ.get("AURORA_SOFIA_URL", "http://127.0.0.1:8798")


def _tts_sofia(text):
    """Voz própria da Aurora (Sofia, StyleTTS2). None se o serviço não responder -> fica a Piper."""
    try:
        rq = urllib.request.Request(SOFIA_URL + "/falar", data=json.dumps({"texto": text}).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(rq, timeout=90) as r: dados = r.read()
    except Exception: return None
    if len(dados) < 2000: return None
    with tempfile.TemporaryDirectory(prefix="aurora-sofia-") as tmp:
        wav, ogg = os.path.join(tmp, "r.wav"), os.path.join(tmp, "r.ogg")
        Path(wav).write_bytes(dados)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", wav, "-c:a", "libopus", "-b:a", "48k", ogg], capture_output=True, timeout=60)
        p = ogg if os.path.isfile(ogg) and os.path.getsize(ogg) else wav
        return {"formato": "ogg" if p == ogg else "wav", "base64": base64.b64encode(Path(p).read_bytes()).decode()}


def _tts_sync(text, lang):
    if (lang or "pt")[:2] == "pt":
        r = _tts_sofia(text)
        if r: return r
    return _tts_piper(text, lang)


'''
s = s.replace(b, novo + b)
open(p, "w", encoding="utf-8").write(s); print("ok extras.py")
