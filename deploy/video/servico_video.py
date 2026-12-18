"""Aurora — gerador de vídeos local (Wan 2.2 TI2V-5B, Apache-2.0), só em 127.0.0.1:8794.

Vídeos longos: o 1.º troço (≈5 s, 24 fps) sai do texto (ou da foto enviada); cada troço seguinte parte da última
imagem do anterior (imagem→vídeo), e no fim os troços são juntos num só MP4. Os pedidos ficam numa fila (um de cada
vez); a app pergunta o estado e descarrega o MP4 quando está pronto. O modelo sai da GPU após 10 min sem uso.

  POST /gerar        {"prompt", "segundos": 5..60, "formato": "paisagem|retrato|quadrado", "imagem_b64"?, "fala"?, "fala_lingua"?, "fala_triste"?} -> {"id", "estimativa_s"}
  GET  /estado/<id>  -> {"estado": "fila|a_gerar|pronto|erro", "progresso": 0..1, "troco", "trocos", "erro"?}
  GET  /video/<id>   -> MP4
"""
import base64, gc, glob, io, json, os, queue, re, subprocess, tempfile, threading, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPO = os.environ.get("AURORA_VIDEO_REPO", "Wan-AI/Wan2.2-TI2V-5B-Diffusers")
DIR = os.environ.get("AURORA_VIDEO_DIR", "/var/lib/aurora-video")
OCIOSO = int(os.environ.get("AURORA_VIDEO_OCIOSO", "600"))
MAX_S = int(os.environ.get("AURORA_VIDEO_MAX_S", "60"))
PASSOS = int(os.environ.get("AURORA_VIDEO_PASSOS", "40"))
SEG_S_ESTIMADO = int(os.environ.get("AURORA_VIDEO_SEG_S", "300"))   # tempo médio por troço (ajustado após cada vídeo)
VOZ_DIR = os.environ.get("AURORA_VOZ_DIR", "/opt/aurora-voz")                       # Piper (voz humana: pt_PT, fr_FR, es_ES, en_US)
SOM_ON = os.environ.get("AURORA_VIDEO_SOM", "1") == "1" and (os.environ.get("AURORA_PROFILE", "default").strip().lower() or "default") == "default"   # MMAudio (pesos CC-BY-NC): desligado com AURORA_VIDEO_SOM=0 ou em qualquer perfil que não o por omissão
AUDIO_DIR = os.environ.get("AURORA_AUDIO_DIR", "/opt/aurora-audio")                 # MMAudio (som a partir do vídeo; pesos CC-BY-NC: uso não comercial)
USO = "/var/lib/aurora/data/usage/video.jsonl"                     # o desligar automático conta a data deste ficheiro
FPS, FRAMES = 24, 121                                               # 121 imagens = 5 s a 24 fps (4k+1, como o Wan pede)
TAM = {"paisagem": (1280, 704), "retrato": (704, 1280), "quadrado": (960, 960)}
NEG = ("blurry, low quality, static, distorted, deformed, watermark, text, subtitles, jpeg artifacts, worst quality, "
       "extra fingers, bad hands, bad face, still picture, frozen")

_t2v = _i2v = None; _ultimo = 0.0; _lock = threading.Lock()
_jobs, _fila = {}, queue.Queue()
os.makedirs(DIR, exist_ok=True)


def _uso():
    try: os.makedirs(os.path.dirname(USO), exist_ok=True); open(USO, "a").close(); os.utime(USO, None)
    except OSError: pass


def _carregar():
    global _t2v, _i2v
    import torch
    from diffusers import WanPipeline
    _t2v = WanPipeline.from_pretrained(REPO, torch_dtype=torch.bfloat16)
    _t2v.enable_model_cpu_offload()      # cabe ao lado do modelo de texto (Ollama) e do FLUX
    try:
        from diffusers import WanImageToVideoPipeline
        _i2v = WanImageToVideoPipeline.from_pretrained(REPO, vae=_t2v.vae, transformer=_t2v.transformer, text_encoder=_t2v.text_encoder,
                                                       tokenizer=_t2v.tokenizer, scheduler=_t2v.scheduler, torch_dtype=torch.bfloat16)
        _i2v.enable_model_cpu_offload()
    except Exception as e:               # sem imagem→vídeo: os troços seguintes saem só do texto
        print("i2v indisponível:", type(e).__name__, str(e)[:200], flush=True); _i2v = None


def _libertar():
    global _t2v, _i2v
    import torch
    _t2v = _i2v = None; gc.collect(); torch.cuda.empty_cache()


def _troco(prompt, w, h, img, seed, passo=None):
    import torch
    g = torch.Generator("cpu").manual_seed(seed)
    cb = {}
    if passo:                            # progresso passo a passo (a app mostra a % a subir durante cada troço)
        def _cb(pipe, i, t, kw): passo((i + 1) / PASSOS); return kw
        cb = {"callback_on_step_end": _cb}
    if img is not None and _i2v is not None:
        img = img.convert("RGB").resize((w, h))
        out = _i2v(image=img, prompt=prompt, negative_prompt=NEG, height=h, width=w, num_frames=FRAMES,
                   num_inference_steps=PASSOS, guidance_scale=5.0, generator=g, output_type="pil", **cb)
    else:
        out = _t2v(prompt=prompt, negative_prompt=NEG, height=h, width=w, num_frames=FRAMES,
                   num_inference_steps=PASSOS, guidance_scale=5.0, generator=g, output_type="pil", **cb)
    return out.frames[0]


def _mp4(frames, destino):
    from diffusers.utils import export_to_video
    tmp = destino + ".tmp.mp4"; export_to_video(frames, tmp, fps=FPS)
    # H.264 + faststart: abre logo no telemóvel, mesmo antes de descarregar tudo
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", destino], capture_output=True)
    if r.returncode != 0: os.replace(tmp, destino)
    else: os.remove(tmp)


def _som(mp4, prompt, segundos):
    """Acrescenta som (motor, vento, passos…) gerado a partir das imagens. Se falhar, o vídeo fica sem som."""
    py, demo = os.path.join(AUDIO_DIR, "venv/bin/python"), os.path.join(AUDIO_DIR, "MMAudio/demo.py")
    if not (os.path.exists(py) and os.path.exists(demo)): return False
    with tempfile.TemporaryDirectory(prefix="aurora-som-") as out:
        env = {k: v for k, v in os.environ.items() if k not in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")}   # o MMAudio confirma a configuração do CLIP no Hugging Face: em modo offline falhava sempre ("…config")
        r = subprocess.run([py, demo, "--video", mp4, "--prompt", prompt[:300], "--duration", str(max(1, round(segundos))), "--output", out],
                           cwd=os.path.join(AUDIO_DIR, "MMAudio"), capture_output=True, text=True, timeout=900, env=env)
        novos = sorted(glob.glob(os.path.join(out, "*.mp4")), key=os.path.getmtime)
        if r.returncode != 0 or not novos:
            print("som falhou:", " ".join((r.stderr or r.stdout)[-600:].split()), flush=True); return False
        tmp = mp4 + ".som.mp4"   # imagem tal como estava (H.264 já pronto) + áudio AAC do MMAudio
        r2 = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp4, "-i", novos[-1], "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                             "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", tmp], capture_output=True)
        if r2.returncode != 0: return False
        os.replace(tmp, mp4); return True


_PT = [(r"\bnao\b", "não"), (r"\bentao\b", "então"), (r"\bmae\b", "mãe"), (r"\bvoce\b", "você"), (r"\bcao\b", "cão"), (r"\bestao\b", "estão"),
       (r"\bsao\b", "são"), (r"\bja\b", "já"), (r"\bate\b", "até"), (r"\bpai\b", "pai")]


def _texto_voz(fala, lg):
    t = str(fala or "").strip()
    if lg == "pt":   # escrito sem acentos no telemóvel: a voz lê «nao» mal
        for a, b in _PT: t = re.sub(a, b, t, flags=re.I)
    return t


def audio_fala(fala, lg, triste, fx):
    """Grava em fx (WAV 48 kHz estéreo) a frase dita pela voz humana. Devolve True/False."""
    py = os.path.join(VOZ_DIR, "venv/bin/python"); modelo = os.path.join(VOZ_DIR, "vozes", lg + ".onnx")
    if not (os.path.exists(py) and os.path.exists(modelo)): print("voz: Piper ou modelo em falta", lg, flush=True); return False
    with tempfile.TemporaryDirectory(prefix="aurora-voz-") as tmp:
        wav = os.path.join(tmp, "voz.wav")
        # «Marta... não desesperes... a corrigir os testes»: cada pedaço é dito à parte e as reticências passam a pausas
        partes = [x.strip(" ,") for x in re.split(r"\.{2,}|…", _texto_voz(fala, lg)) if x.strip(" ,.")]
        pausa = 0.75 if triste else 0.45
        lista = os.path.join(tmp, "lista.txt"); linhas = []
        sil = os.path.join(tmp, "sil.wav")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono", "-t", str(pausa), sil])
        for k, parte in enumerate(partes or [fala]):
            pw = os.path.join(tmp, "p%d.wav" % k)
            r = subprocess.run([py, os.path.join(VOZ_DIR, "falar.py"), modelo, pw, "1.25" if triste else "1.0"], input=parte + ("..." if len(partes) > 1 else ""),
                               capture_output=True, text=True, timeout=120)
            if r.returncode != 0 or not os.path.exists(pw): print("voz falhou:", (r.stderr or r.stdout)[-400:], flush=True); return False
            linhas += ["file '%s'" % pw] + (["file '%s'" % sil] if k < len(partes) - 1 else [])
        open(lista, "w").write("\n".join(linhas) + "\n")
        if subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lista, "-c", "copy", wav]).returncode != 0: return False
        # triste e calmo: mais devagar, voz um pouco mais aguda e trémula, mais suave (menos agudos fortes); normal: só nivelada
        af = ("asetrate=22050*1.04,aresample=22050,atempo=0.94,vibrato=f=5:d=0.22,highshelf=f=4000:g=-4,loudnorm=I=-18"
              if triste else "loudnorm=I=-16")
        if subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-af", af, "-ar", "48000", "-ac", "2", fx]).returncode != 0:
            return subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-ar", "48000", "-ac", "2", fx]).returncode == 0
        return True


def _voz(mp4, fala, lg, triste, segundos):
    """Voz humana (Piper) com a frase exata; triste = mais lenta e trémula (choramingar). Mistura por cima do som do MMAudio."""
    with tempfile.TemporaryDirectory(prefix="aurora-voz-") as tmp:
        fx = os.path.join(tmp, "voz_fx.wav")
        if not audio_fala(fala, lg, triste, fx): return False
        tem_som = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", mp4],
                                 capture_output=True, text=True).stdout.strip() != ""
        dur = "%.2f" % segundos
        if tem_som:   # o som do vídeo fica baixo por trás da fala
            fc = "[0:a]volume=0.30[f];[1:a]adelay=700|700,volume=1.0[v];[f][v]amix=inputs=2:duration=first:normalize=0[a]"
        else:
            fc = "[1:a]adelay=700|700,apad[a]"
        tmpmp4 = mp4 + ".voz.mp4"
        r2 = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp4, "-i", fx, "-filter_complex", fc, "-map", "0:v", "-map", "[a]",
                             "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-t", dur, "-movflags", "+faststart", tmpmp4], capture_output=True, text=True)
        if r2.returncode != 0: print("voz: mistura falhou", r2.stderr[-300:], flush=True); return False
        os.replace(tmpmp4, mp4); return True


# ---------------------------------------------------------------- Synthesia (avatar humano a falar, com lábios sincronizados)
# A chave fica em /etc/aurora/synthesia.key (só root lê); avatar, fundo e vozes em /etc/aurora/synthesia.json (opcional):
# {"avatar": "...", "background": "...", "voz": {"pt": "<id da voz>", "fr": "...", "es": "...", "en": "..."}}
SYN = "https://api.synthesia.io/v2/videos"
SYN_CHAVE, SYN_CFG = "/etc/aurora/synthesia.key", "/etc/aurora/synthesia.json"
SYN_ASPETO = {"paisagem": "16:9", "retrato": "9:16", "quadrado": "1:1"}


def synthesia_ok():
    try: return bool(open(SYN_CHAVE).read().strip())
    except OSError: return False


def _syn_pedido(metodo, url, corpo=None):
    import urllib.request
    req = urllib.request.Request(url, method=metodo, data=json.dumps(corpo).encode() if corpo is not None else None,
                                 headers={"Authorization": open(SYN_CHAVE).read().strip(), "Content-Type": "application/json", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r: return json.loads(r.read() or b"{}")


def corpo_synthesia(fala, lg, formato, teste=False):
    try: c = json.load(open(SYN_CFG))
    except (OSError, ValueError): c = {}
    clip = {"scriptText": re.sub(r"\s*(\.{2,}|…)\s*", "... ", _texto_voz(fala, lg)).strip(),
            "avatar": c.get("avatar") or "anna_costume1_cameraA", "background": c.get("background") or "green_screen"}
    voz = (c.get("voz") or {}).get(lg)
    if voz: clip["avatarSettings"] = {"voice": voz}
    return {"test": bool(teste), "title": "Aurora", "visibility": "private", "aspectRatio": SYN_ASPETO.get(formato, "16:9"), "input": [clip]}


def _synthesia(jid, j):
    """Pede o vídeo à Synthesia, acompanha o estado e guarda o MP4 em DIR (o resto da Aurora trata-o como os outros vídeos)."""
    import urllib.request
    t0 = time.time(); j["estado"] = "a_gerar"
    try:
        r = _syn_pedido("POST", SYN, corpo_synthesia(j["fala"], j.get("fala_lingua") or "pt", j.get("formato")))
        sid = r.get("id")
        if not sid: raise RuntimeError("Synthesia não devolveu id")
        while time.time() - t0 < 3600:
            time.sleep(10); _uso()
            v = _syn_pedido("GET", SYN + "/" + sid)
            st = v.get("status")
            j["progresso"] = round(min(0.9, (time.time() - t0) / 400), 3)
            if st == "complete" and v.get("download"):
                with urllib.request.urlopen(v["download"], timeout=300) as d, open(os.path.join(DIR, jid + ".mp4"), "wb") as f:
                    while True:
                        b = d.read(1 << 20)
                        if not b: break
                        f.write(b)
                j.update(estado="pronto", progresso=1.0, tempo_s=round(time.time() - t0), som=True, voz=True, motor="synthesia"); return
            if st in ("failed", "rejected", "error"): raise RuntimeError("Synthesia: " + str(st))
        raise RuntimeError("Synthesia demorou mais de 1 h")
    except Exception as e:
        j.update(estado="erro", erro="%s: %s" % (type(e).__name__, str(e)[:200]))
    _uso()


def _trabalhar():
    global _ultimo, SEG_S_ESTIMADO
    while True:
        jid = _fila.get(); j = _jobs[jid]; j["estado"] = "a_gerar"; t0 = time.time(); img0 = j.pop("imagem", None)
        for tentativa in (1, 2):
            try:
                with _lock:
                    if _t2v is None: _carregar()
                    w, h = TAM.get(j["formato"], TAM["paisagem"]); img = img0; frames = []
                    seed = int(time.time())
                    for i in range(j["trocos"]):
                        j["troco"] = i + 1; _uso(); _ultimo = time.time()
                        def passo(f, i=i): j["progresso"] = round((i + min(f, 1.0)) / j["trocos"] * 0.95, 3)
                        fr = _troco(j["prompt"], w, h, img, seed + i, passo)
                        frames += fr if i == 0 else fr[1:]          # a 1.ª imagem de cada troço repete a última do anterior
                        img = fr[-1]; j["progresso"] = round((i + 1) / j["trocos"] * 0.95, 3)
                    _mp4(frames, os.path.join(DIR, jid + ".mp4")); _ultimo = time.time()
                j["progresso"] = 0.96; _uso()
                try: som = _som(os.path.join(DIR, jid + ".mp4"), j["prompt"], len(frames) / FPS) if SOM_ON else False
                except Exception as e: print("som:", type(e).__name__, e, flush=True); som = False
                voz = None
                if j.get("fala"):
                    try: voz = _voz(os.path.join(DIR, jid + ".mp4"), j["fala"], j.get("fala_lingua") or "pt", j.get("fala_triste"), len(frames) / FPS)
                    except Exception as e: print("voz:", type(e).__name__, e, flush=True); voz = False
                j["voz"] = voz
                j.update(estado="pronto", progresso=1.0, tempo_s=round(time.time() - t0), duracao_s=round(len(frames) / FPS, 1), som=som)
                SEG_S_ESTIMADO = int(0.5 * SEG_S_ESTIMADO + 0.5 * (time.time() - t0) / j["trocos"])
                break
            except Exception as e:
                import torch
                if isinstance(e, torch.cuda.OutOfMemoryError):
                    with _lock: _libertar()
                    if tentativa == 1:   # tira da GPU os modelos de conversa parados (fica o principal) e tenta outra vez
                        print("vídeo: GPU sem memória; a libertar e a tentar outra vez", flush=True)
                        _libertar_ollama(); j.update(progresso=0.0, troco=0); continue
                    j.update(estado="erro", erro="GPU sem memória livre neste momento")
                else:
                    j.update(estado="erro", erro="%s: %s" % (type(e).__name__, str(e)[:200]))
                break
        _uso()


def _libertar_ollama():
    """Tira do Ollama os modelos que não são o principal (CORE_PRO_MODEL em /etc/aurora/aurora.env)."""
    import urllib.request
    principal = "qwen3:30b"
    try:
        for l in open("/etc/aurora/aurora.env"):
            if l.startswith("CORE_PRO_MODEL="): principal = l.split("=", 1)[1].strip()
    except OSError: pass
    def pedir(u, corpo=None):
        r = urllib.request.Request(u, data=json.dumps(corpo).encode() if corpo is not None else None, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=20) as f: return json.loads(f.read() or b"{}")
    try:
        for m in pedir("http://127.0.0.1:11434/api/ps").get("models", []):
            if not m["name"].startswith(principal): pedir("http://127.0.0.1:11434/api/generate", {"model": m["name"], "keep_alive": 0}); print("libertado", m["name"], flush=True)
    except Exception as e: print("ollama:", e, flush=True)


def _vigia():
    while True:
        time.sleep(30)
        with _lock:
            if _t2v is not None and time.time() - _ultimo > OCIOSO: _libertar()
        for p in glob.glob(os.path.join(DIR, "*.mp4")):        # vídeos guardados 24 h
            if time.time() - os.path.getmtime(p) > 86400:
                try: os.remove(p)
                except OSError: pass
        if not _fila.empty() or any(j["estado"] == "a_gerar" for j in _jobs.values()): _uso()


def _imagem(b64):
    from PIL import Image
    im = Image.open(io.BytesIO(base64.b64decode(b64))); im.load(); return im


def pedir(d):
    s = max(1, min(int(d.get("segundos") or 5), MAX_S))
    trocos = max(1, round(s / 5))
    j = {"estado": "fila", "progresso": 0.0, "troco": 0, "trocos": trocos, "prompt": str(d.get("prompt") or "")[:1500],
         "formato": str(d.get("formato") or "paisagem"), "criado": time.time()}
    if str(d.get("fala") or "").strip():
        j.update(fala=str(d["fala"]).strip()[:400], fala_lingua=str(d.get("fala_lingua") or "pt")[:2], fala_triste=bool(d.get("fala_triste")))
    if d.get("imagem_b64"): j["imagem"] = _imagem(d["imagem_b64"])
    if not j["prompt"].strip(): raise ValueError("prompt vazio")
    jid = uuid.uuid4().hex; _jobs[jid] = j
    if d.get("motor") == "synthesia" and j.get("fala") and synthesia_ok():   # avatar humano: não usa a GPU
        threading.Thread(target=_synthesia, args=(jid, j), daemon=True).start()
        return {"id": jid, "trocos": 1, "segundos": 0, "estimativa_s": 240, "motor": "synthesia"}
    espera = sum(x["trocos"] for x in _jobs.values() if x["estado"] in ("fila", "a_gerar") and x is not j)
    _fila.put(jid)
    return {"id": jid, "trocos": trocos, "segundos": trocos * 5, "estimativa_s": (espera + trocos) * SEG_S_ESTIMADO + (90 if _t2v is None else 0)}


ID = re.compile(r"^[0-9a-f]{32}$")


class H(BaseHTTPRequestHandler):
    def _json(self, code, d):
        b = json.dumps(d).encode(); self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        p = self.path.split("?")[0].strip("/").split("/")
        if p == [""]: return self._json(200, {"ok": True, "carregado": _t2v is not None, "i2v": _i2v is not None, "fila": _fila.qsize(),
                                              "ocupado": any(j["estado"] == "a_gerar" for j in _jobs.values()),
                                              "som": os.path.exists(os.path.join(AUDIO_DIR, "venv/bin/python"))})
        if len(p) != 2 or not ID.match(p[1]): return self._json(404, {"erro": "not found"})
        if p[0] == "estado":
            j = _jobs.get(p[1])
            if j is None and os.path.exists(os.path.join(DIR, p[1] + ".mp4")):   # feito antes de o serviço reiniciar
                return self._json(200, {"estado": "pronto", "progresso": 1.0})
            if j is None: return self._json(404, {"erro": "vídeo desconhecido (o servidor pode ter reiniciado)"})
            return self._json(200, {k: v for k, v in j.items() if k in ("estado", "progresso", "troco", "trocos", "erro", "tempo_s", "duracao_s", "som", "voz")})
        if p[0] == "video":
            f = os.path.join(DIR, p[1] + ".mp4")
            if not os.path.exists(f): return self._json(404, {"erro": "vídeo não encontrado"})
            b = open(f, "rb").read(); self.send_response(200); self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
        self._json(404, {"erro": "not found"})

    def do_POST(self):
        if self.path == "/libertar":     # outro motor (ex.: 3D) precisa da GPU: tira o modelo de vídeo da memória se estiver parado
            if _fila.empty() and not any(j["estado"] == "a_gerar" for j in _jobs.values()) and _lock.acquire(timeout=1):
                try: _libertar() if _t2v is not None else None
                finally: _lock.release()
                return self._json(200, {"libertado": True})
            return self._json(409, {"libertado": False, "motivo": "a fazer um vídeo"})
        if self.path != "/gerar": return self._json(404, {"erro": "not found"})
        try: self._json(200, pedir(json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")))
        except Exception as e: self._json(400, {"erro": "%s: %s" % (type(e).__name__, str(e)[:200])})

    def log_message(self, *a): pass


if __name__ == "__main__":
    threading.Thread(target=_trabalhar, daemon=True).start()
    threading.Thread(target=_vigia, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("AURORA_VIDEO_PORT", "8794"))), H).serve_forever()
