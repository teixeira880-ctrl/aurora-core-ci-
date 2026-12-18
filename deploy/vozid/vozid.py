"""Reconhecimento da voz do dono (só local, 127.0.0.1:8797). Modelo ECAPA-TDNN (SpeechBrain, VoxCeleb).
POST /inscrever {"dono", "wav_b64"} -> junta uma amostra da voz do dono
POST /verificar {"dono", "wav_b64"} -> {"inscrito", "score", "amostras"}
POST /apagar    {"dono"}            -> apaga a voz guardada
As impressões de voz ficam em /var/lib/aurora/data/vozid/<dono>.npy (só neste servidor; nunca saem)."""
import base64, io, json, os, re, subprocess, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import numpy as np, torch
from speechbrain.inference.speaker import EncoderClassifier

D = "/var/lib/aurora/data/vozid"; os.makedirs(D, exist_ok=True)
M = EncoderClassifier.from_hparams(source="speechbrain/spkrec-ecapa-voxceleb", savedir="/opt/aurora-vozid/modelo", run_opts={"device": "cpu"})
L = threading.Lock()

def _wav16k(raw):
    with tempfile.NamedTemporaryFile(suffix=".in") as f:
        f.write(raw); f.flush()
        pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", f.name, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
    return torch.from_numpy(np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0)

def _emb(raw):
    x = _wav16k(raw)
    if x.numel() < 16000 * 0.8: raise ValueError("áudio curto")
    with L, torch.no_grad(): e = M.encode_batch(x.unsqueeze(0)).squeeze().numpy()
    return e / (np.linalg.norm(e) + 1e-9)

def _f(dono): return os.path.join(D, re.sub(r"[^\w-]", "_", str(dono))[:80] + ".npy")

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _ok(self, d, st=200):
        b = json.dumps(d).encode(); self.send_response(st); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}"); f = _f(d.get("dono", ""))
            if self.path == "/apagar":
                if os.path.exists(f): os.remove(f)
                return self._ok({"ok": True})
            e = _emb(base64.b64decode(d["wav_b64"]))
            if self.path == "/inscrever":
                v = np.load(f) if os.path.exists(f) else np.zeros((0, e.shape[0]), dtype=np.float32)
                v = np.vstack([v, e[None]])[-20:]; np.save(f, v)
                return self._ok({"ok": True, "amostras": len(v)})
            if self.path == "/verificar":
                if not os.path.exists(f): return self._ok({"inscrito": False})
                v = np.load(f); c = v.mean(0); c = c / (np.linalg.norm(c) + 1e-9)
                return self._ok({"inscrito": True, "score": float(np.dot(c, e)), "amostras": len(v)})
            self._ok({"erro": "caminho"}, 404)
        except Exception as x: self._ok({"erro": str(x)[:200]}, 400)

if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8797), H).serve_forever()
