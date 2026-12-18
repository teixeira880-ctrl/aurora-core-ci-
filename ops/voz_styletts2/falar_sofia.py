"""Voz Sofia (StyleTTS2 MIT, afinado 25 épocas com a voz Sofia): gera WAV 24 kHz a partir de texto em português de Portugal.
Mesmo tratamento do treino: espeak «pt» com acento e pontuação; til combinante → «ʴ». Correr a partir de /scratch/styletts2/StyleTTS2.
Uso: falar_sofia.py <checkpoint.pth> <ref.wav> <saida_dir> "frase 1" "frase 2" …"""
import os, sys, time, yaml, torch, torchaudio, librosa, numpy as np, soundfile as sf
from collections import OrderedDict
from munch import Munch
sys.path.insert(0, os.getcwd())
from models import *
from utils import *
from text_utils import TextCleaner
from Utils.PLBERT.util import load_plbert
from Modules.diffusion.sampler import DiffusionSampler, ADPM2Sampler, KarrasSchedule
from phonemizer.backend import EspeakBackend
CK, REF, OUT, FRASES = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
dev = "cuda"; torch.manual_seed(0); np.random.seed(0)
cfg = yaml.safe_load(open("/scratch/styletts2/config_sofia.yml"))
model_params = recursive_munch(cfg["model_params"])
model = build_model(model_params, load_ASR_models(cfg["ASR_path"], cfg["ASR_config"]), load_F0_models(cfg["F0_path"]), load_plbert(cfg["PLBERT_dir"]))
params = torch.load(CK, map_location="cpu")["net"]
for k in model:
    if k in params:
        try: model[k].load_state_dict(params[k])
        except Exception: model[k].load_state_dict(OrderedDict((n[7:] if n.startswith("module.") else n, v) for n, v in params[k].items()), strict=False)
for k in model: model[k].eval().to(dev)
sampler = DiffusionSampler(model.diffusion.diffusion, sampler=ADPM2Sampler(), sigma_schedule=KarrasSchedule(sigma_min=0.0001, sigma_max=3.0, rho=9.0), clamp=False)
to_mel = torchaudio.transforms.MelSpectrogram(n_mels=80, n_fft=2048, win_length=1200, hop_length=300)
def prep(w):
    m = to_mel(torch.from_numpy(w).float()); return ((torch.log(1e-5 + m.unsqueeze(0)) - (-4)) / 4)
def estilo(p):
    w, _ = librosa.load(p, sr=24000); w, _ = librosa.effects.trim(w, top_db=30); mel = prep(w).to(dev)
    with torch.no_grad(): return torch.cat([model.style_encoder(mel.unsqueeze(1)), model.predictor_encoder(mel.unsqueeze(1))], dim=1)
be = EspeakBackend("pt", preserve_punctuation=True, with_stress=True); tc = TextCleaner()
def falar(texto, ref_s, alpha=0.3, beta=0.7, passos=10):
    ps = be.phonemize([texto.strip()], strip=True)[0].replace("̃", "ʴ")
    tk = tc(ps); tk.insert(0, 0); tk = torch.LongTensor(tk).to(dev).unsqueeze(0)
    with torch.no_grad():
        il = torch.LongTensor([tk.shape[-1]]).to(dev); tm = length_to_mask(il).to(dev)
        t_en = model.text_encoder(tk, il, tm); bd = model.bert(tk, attention_mask=(~tm).int()); d_en = model.bert_encoder(bd).transpose(-1, -2)
        sp = sampler(noise=torch.randn((1, 256)).unsqueeze(1).to(dev), embedding=bd, embedding_scale=1, features=ref_s, num_steps=passos).squeeze(1)
        s = beta * sp[:, 128:] + (1 - beta) * ref_s[:, 128:]; ref = alpha * sp[:, :128] + (1 - alpha) * ref_s[:, :128]
        d = model.predictor.text_encoder(d_en, s, il, tm); x, _ = model.predictor.lstm(d)
        dur = torch.round(torch.sigmoid(model.predictor.duration_proj(x)).sum(axis=-1).squeeze()).clamp(min=1)
        aln = torch.zeros(int(il), int(dur.sum())); c = 0
        for i in range(aln.size(0)): aln[i, c:c + int(dur[i])] = 1; c += int(dur[i])
        en = d.transpose(-1, -2) @ aln.unsqueeze(0).to(dev); asr = t_en @ aln.unsqueeze(0).to(dev)
        if model_params.decoder.type == "hifigan":
            for z in (en, asr): z[:, :, 1:] = z[:, :, :-1].clone()
        F0, N = model.predictor.F0Ntrain(en, s)
        return model.decoder(asr, F0, N, ref.squeeze().unsqueeze(0)).squeeze().cpu().numpy()[..., :-50]
os.makedirs(OUT, exist_ok=True); rs = estilo(REF)
for i, f in enumerate(FRASES, 1):
    t = time.time(); w = falar(f, rs); sf.write(os.path.join(OUT, "sofia_%d.wav" % i), w, 24000)
    print("frase %d: %.1f s de áudio em %.1f s" % (i, len(w) / 24000, time.time() - t), flush=True)
