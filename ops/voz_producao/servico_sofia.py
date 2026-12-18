"""Aurora — serviço da voz Sofia (StyleTTS2, código MIT, afinado com a voz Sofia). 127.0.0.1:8798.
POST /falar {"texto": "..."} -> audio/wav 24 kHz.  GET /estado -> {"ok":true,"pedidos":N}.
Corre com WorkingDirectory = pasta do código StyleTTS2 (os caminhos Utils/... do config são relativos)."""
import io, json, os, re, sys, threading, time, warnings
warnings.filterwarnings("ignore")
import yaml, torch, torchaudio, librosa, numpy as np, soundfile as sf
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, os.getcwd())
from models import *
from utils import *
from text_utils import TextCleaner
from Utils.PLBERT.util import load_plbert
from Modules.diffusion.sampler import DiffusionSampler, ADPM2Sampler, KarrasSchedule
from phonemizer.backend import EspeakBackend

M = os.environ.get("SOFIA_DIR", "/opt/aurora-sofia/modelo")
PORTA = int(os.environ.get("SOFIA_PORTA", "8798"))
dev = "cuda"
cfg = yaml.safe_load(open(os.path.join(M, "config.yml")))
mp = recursive_munch(cfg["model_params"])
model = build_model(mp, load_ASR_models(cfg["ASR_path"], cfg["ASR_config"]), load_F0_models(cfg["F0_path"]), load_plbert(cfg["PLBERT_dir"]))
params = torch.load(os.path.join(M, "sofia.pth"), map_location="cpu")["net"]
for k in model:
    if k in params:
        try: model[k].load_state_dict(params[k])
        except Exception: model[k].load_state_dict(OrderedDict((n[7:] if n.startswith("module.") else n, v) for n, v in params[k].items()), strict=False)
for k in model: model[k].eval().to(dev)
sampler = DiffusionSampler(model.diffusion.diffusion, sampler=ADPM2Sampler(), sigma_schedule=KarrasSchedule(sigma_min=0.0001, sigma_max=3.0, rho=9.0), clamp=False)
to_mel = torchaudio.transforms.MelSpectrogram(n_mels=80, n_fft=2048, win_length=1200, hop_length=300)
be = EspeakBackend("pt", preserve_punctuation=True, with_stress=True); tc = TextCleaner()

def _estilo(p):
    w, _ = librosa.load(p, sr=24000); w, _ = librosa.effects.trim(w, top_db=30)
    mel = ((torch.log(1e-5 + to_mel(torch.from_numpy(w).float()).unsqueeze(0)) - (-4)) / 4).to(dev)
    with torch.no_grad(): return torch.cat([model.style_encoder(mel.unsqueeze(1)), model.predictor_encoder(mel.unsqueeze(1))], dim=1)
REF_S = _estilo(os.path.join(M, "ref.wav"))

def _frase(texto, alpha=0.3, beta=0.7, passos=10):
    ps = be.phonemize([texto.strip()], strip=True)[0].replace("̃", "ʴ")
    tk = tc(ps); tk.insert(0, 0); tk = torch.LongTensor(tk).to(dev).unsqueeze(0)
    with torch.no_grad():
        il = torch.LongTensor([tk.shape[-1]]).to(dev); tm = length_to_mask(il).to(dev)
        t_en = model.text_encoder(tk, il, tm); bd = model.bert(tk, attention_mask=(~tm).int()); d_en = model.bert_encoder(bd).transpose(-1, -2)
        sp = sampler(noise=torch.randn((1, 256)).unsqueeze(1).to(dev), embedding=bd, embedding_scale=1, features=REF_S, num_steps=passos).squeeze(1)
        s = beta * sp[:, 128:] + (1 - beta) * REF_S[:, 128:]; ref = alpha * sp[:, :128] + (1 - alpha) * REF_S[:, :128]
        d = model.predictor.text_encoder(d_en, s, il, tm); x, _ = model.predictor.lstm(d)
        dur = torch.round(torch.sigmoid(model.predictor.duration_proj(x)).sum(axis=-1).squeeze()).clamp(min=1)
        aln = torch.zeros(int(il), int(dur.sum())); c = 0
        for i in range(aln.size(0)): aln[i, c:c + int(dur[i])] = 1; c += int(dur[i])
        en = d.transpose(-1, -2) @ aln.unsqueeze(0).to(dev); asr = t_en @ aln.unsqueeze(0).to(dev)
        if mp.decoder.type == "hifigan":
            for z in (en, asr): z[:, :, 1:] = z[:, :, :-1].clone()
        F0, N = model.predictor.F0Ntrain(en, s)
        return model.decoder(asr, F0, N, ref.squeeze().unsqueeze(0)).squeeze().cpu().numpy()[..., :-50]

def _partes(t, maximo=220):
    """Frases curtas (o StyleTTS2 perde qualidade em textos longos)."""
    out = []
    for f in re.split(r"(?<=[.!?…:;])\s+", t.strip()):
        while len(f) > maximo:
            corte = f.rfind(",", 0, maximo); corte = corte if corte > 40 else f.rfind(" ", 0, maximo)
            if corte <= 0: corte = maximo
            out.append(f[:corte + 1].strip()); f = f[corte + 1:].strip()
        if f: out.append(f)
    junta = []
    for f in out:
        if junta and len(junta[-1]) + len(f) < 120: junta[-1] += " " + f
        else: junta.append(f)
    return [f for f in junta if re.search(r"\w", f)]

LOCK = threading.Lock(); ESTADO = {"pedidos": 0, "erros": 0}

def falar(texto):
    pausa = np.zeros(int(0.18 * 24000), dtype=np.float32); peças = []
    with LOCK:
        torch.manual_seed(0); np.random.seed(0)
        for f in _partes(texto[:1500]): peças += [_frase(f).astype(np.float32), pausa]
    if not peças: return None
    buf = io.BytesIO(); sf.write(buf, np.concatenate(peças[:-1]), 24000, format="WAV", subtype="PCM_16"); return buf.getvalue()

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _r(self, code, corpo, tipo="application/json"):
        self.send_response(code); self.send_header("Content-Type", tipo); self.send_header("Content-Length", str(len(corpo))); self.end_headers(); self.wfile.write(corpo)
    def do_GET(self):
        if self.path.startswith("/estado"): self._r(200, json.dumps(dict(ok=True, **ESTADO)).encode())
        else: self._r(404, b"{}")
    def do_POST(self):
        if not self.path.startswith("/falar"): return self._r(404, b"{}")
        try:
            n = int(self.headers.get("Content-Length") or 0); texto = (json.loads(self.rfile.read(n) or b"{}").get("texto") or "").strip()
            if not texto: return self._r(400, b'{"erro":"texto vazio"}')
            t = time.time(); w = falar(texto); ESTADO["pedidos"] += 1
            if not w: return self._r(400, b'{"erro":"sem frases"}')
            ESTADO["ultimo_s"] = round(time.time() - t, 2); self._r(200, w, "audio/wav")
        except Exception as e:
            ESTADO["erros"] += 1; self._r(500, json.dumps({"erro": type(e).__name__}).encode())

falar("Olá.")   # aquecer
print("sofia pronta na porta", PORTA, flush=True)
ThreadingHTTPServer(("127.0.0.1", PORTA), H).serve_forever()
