"""Antes de um modelo 3D (TRELLIS precisa de ~15 GB): tira da GPU o que está parado — modelos do Ollama que não são o
principal e o modelo de vídeo se não estiver a fazer nenhum vídeo. O modelo principal de conversa fica sempre."""
import json, os, urllib.request
OLLAMA = os.environ.get("OLLAMA_HOST_URL", "http://127.0.0.1:11434")
def _principal():
    """O modelo de conversa em uso (CORE_PRO_MODEL em /etc/aurora/aurora.env) nunca é tirado da GPU."""
    if os.environ.get("AURORA_MODELO_PRINCIPAL"): return os.environ["AURORA_MODELO_PRINCIPAL"]
    try:
        for l in open("/etc/aurora/aurora.env"):
            if l.startswith("CORE_PRO_MODEL="): return l.split("=", 1)[1].strip()
    except OSError: pass
    return "qwen3:30b"
PRINCIPAL = _principal()
def pedir(url, corpo=None):
    r = urllib.request.Request(url, data=json.dumps(corpo).encode() if corpo is not None else None, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=20) as f: return json.loads(f.read() or b"{}")
try:
    for m in pedir(OLLAMA + "/api/ps").get("models", []):
        if not m["name"].startswith(PRINCIPAL):
            pedir(OLLAMA + "/api/generate", {"model": m["name"], "keep_alive": 0}); print("libertado", m["name"])
except Exception as e: print("ollama:", e)
try: print("vídeo:", pedir("http://127.0.0.1:8794/libertar", {}))
except Exception as e: print("vídeo:", e)
