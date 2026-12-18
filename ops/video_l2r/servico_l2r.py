"""Aurora — vídeo fotorrealista a partir do layout 3D (LTX-2.5 22B destilado + IC-LoRA «Layout to Render»). 127.0.0.1:8795.
POST /gerar  {prompt, layout_b64 (mp4), frame0_b64? (png/jpeg), formato? paisagem|retrato|quadrado, seed?} -> {id, estimativa_s}
GET  /estado/<id>  -> {estado: fila|a_gerar|pronto|erro, progresso 0..1, etapa, erro?, criado}
GET  /video/<id>   -> mp4
Um trabalho de cada vez. O fotograma 0 é fotorrealizado pelo FLUX.2 klein (serviço de imagens 8793) se não vier já pronto.
O LTX corre num processo à parte (venv próprio) com o transformador em RAM (--offload cpu), para caber ao lado dos modelos de texto.
Pesos: licença LTX-2.x Community (gratuita abaixo de 10 M USD de receita anual do grupo)."""
import base64, json, os, re, shutil, subprocess, threading, time, uuid, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

L = os.environ.get("L2R_DIR", "/opt/aurora-ltx"); M = L + "/modelos/ltx-2.5"; LORA = L + "/modelos/l2r/ltx-2.5-22b-ic-lora-layout-to-render-1.0.safetensors"
DADOS = os.environ.get("L2R_DADOS", "/var/lib/aurora/l2r"); PORTA = int(os.environ.get("L2R_PORTA", "8795"))
OFFLOAD = os.environ.get("L2R_OFFLOAD", "cpu")
PRIO = "/dev/shm/aurora_prioridade.json"
TAM = {"paisagem": (1280, 704), "retrato": (704, 1280), "quadrado": (960, 960)}
FOTO0 = ("Turn this 3D model render into a photorealistic architectural photograph. Keep exactly the same building, geometry, proportions, camera angle, "
         "number and position of windows and doors, and the same materials and colours. Natural daylight, soft realistic shadows, real textures, high detail. No text.")
os.makedirs(DADOS, exist_ok=True)
TRAB = {}; FILA = []; LOCK = threading.Lock(); TEMPO_MEDIO = [130.0]


def _guardar():
    with LOCK:
        try:
            tmp = DADOS + "/trabalhos.json.tmp"; json.dump(dict(TRAB), open(tmp, "w")); os.replace(tmp, DADOS + "/trabalhos.json")
        except Exception: pass


def _carregar():
    try: TRAB.update(json.load(open(DADOS + "/trabalhos.json")))
    except Exception: pass
    for k, v in TRAB.items():
        if v.get("estado") in ("fila", "a_gerar"): v.update(estado="erro", erro="serviço reiniciado durante a geração")


def _conversa_ocupada():
    try:
        d = json.load(open(PRIO)); return d.get("ativos", 0) > 0 and time.time() - d.get("ts", 0) < 120
    except Exception: return False


def _frames_validos(n):
    """LTX: número de fotogramas 8k+1, no máximo 121 (5 s a 24 fps)."""
    n = min(int(n), 121); return max(9, (n - 1) // 8 * 8 + 1)


def _ffprobe_frames(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", p],
                       capture_output=True, text=True, timeout=120)
    try: return int(r.stdout.strip().split(",")[0])
    except Exception: return 0


def _klein(img_path, w, h, prompt):
    b = base64.b64encode(open(img_path, "rb").read()).decode()
    p = FOTO0 + (" Scene: " + prompt[:600] if prompt else "")
    rq = urllib.request.Request(os.environ.get("L2R_IMG", "http://127.0.0.1:8793") + "/editar", json.dumps({"prompt": p, "imagem_base64": b, "largura": w, "altura": h, "forca": 0.55}).encode(),
                                {"Content-Type": "application/json"})
    with urllib.request.urlopen(rq, timeout=600) as r: return base64.b64decode(json.loads(r.read())["base64"])


def _executar(vid):
    t = TRAB[vid]; d = os.path.join(DADOS, vid); w, h = TAM.get(t.get("formato"), TAM["paisagem"])
    try:
        t.update(estado="a_gerar", etapa="preparar", progresso=0.02, inicio=time.time()); _guardar()
        # 1) layout normalizado: 24 fps, WxH (corta para o enquadramento), 8k+1 fotogramas
        bruto = d + "/layout_original.mp4"; lay = d + "/layout.mp4"
        n0 = _ffprobe_frames(bruto) or 121
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", bruto, "-vf", f"fps=24,scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}",
                        "-an", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", lay], check=True, timeout=300)
        n = _frames_validos(min(n0, _ffprobe_frames(lay) or n0))
        # 2) fotograma 0 fotorrealista
        t.update(etapa="fotograma0", progresso=0.06); _guardar()
        f0 = d + "/frame0.jpg"
        if os.path.exists(d + "/frame0_dado"):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", d + "/frame0_dado", "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}", "-q:v", "2", f0], check=True, timeout=60)
        else:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", lay, "-frames:v", "1", d + "/layout0.png"], check=True, timeout=60)
            open(f0, "wb").write(_klein(d + "/layout0.png", w, h, t.get("prompt", "")))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f0, "-vf", f"scale={w}:{h}", "-q:v", "2", f0 + ".jpg"], check=True, timeout=60); os.replace(f0 + ".jpg", f0)
        # 3) conversa primeiro: espera até 2 min que a GPU fique livre de pedidos de texto
        t.update(etapa="espera_gpu", progresso=0.1); _guardar()
        fim = time.time() + 120
        while _conversa_ocupada() and time.time() < fim: time.sleep(1)
        # 4) LTX-2.5 + Layout to Render
        t.update(etapa="gerar", progresso=0.12, gerar_inicio=time.time()); _guardar()
        cmd = [L + "/LTX-2/.venv/bin/python", "-m", "ltx_pipelines.ic_lora",
               "--transformer-path", M + "/diffusion_models/ltx-2.5-22b-distilled-transformer-bf16.safetensors",
               "--text-encoder-path", M + "/text_encoders/gemma4-12b-with-proj-ltx-2.5-bf16.safetensors",
               "--video-vae-path", M + "/vae/ltx-2.5-video-vae-bf16.safetensors", "--audio-vae-path", M + "/vae/ltx-2.5-audio-vae-bf16.safetensors",
               "--spatial-upsampler-path", M + "/latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors",
               "--lora", LORA, "1.0", "--video-conditioning", lay, "1.0", "--image", f0, "0", "1.0",
               "--prompt", t["prompt"], "--height", str(h), "--width", str(w), "--num-frames", str(n), "--frame-rate", "24",
               "--quantization", "fp8-cast", "--offload", OFFLOAD, "--seed", str(int(t.get("seed") or 42)), "--output-path", d + "/saida.mp4"]
        with open(d + "/ltx.log", "w") as lg:
            r = subprocess.run(cmd, cwd=L + "/LTX-2", stdout=lg, stderr=subprocess.STDOUT, timeout=1800)
        if r.returncode != 0 or not os.path.exists(d + "/saida.mp4"):
            cauda = open(d + "/ltx.log", errors="ignore").read()[-600:]
            raise RuntimeError("LTX terminou com código %s: %s" % (r.returncode, cauda.strip().splitlines()[-1] if cauda.strip() else ""))
        # sem a faixa de som gerada pelo LTX (vídeo de arquitetura); mantém o vídeo tal como saiu
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", d + "/saida.mp4", "-an", "-c:v", "copy", "-movflags", "+faststart", d + "/saida_sem_som.mp4"], check=True, timeout=120)
        os.replace(d + "/saida_sem_som.mp4", d + "/saida.mp4")
        dur = time.time() - t["gerar_inicio"]; TEMPO_MEDIO[0] = 0.7 * TEMPO_MEDIO[0] + 0.3 * dur
        t.update(estado="pronto", etapa="pronto", progresso=1.0, fim=time.time(), segundos_gerar=round(dur, 1)); _guardar()
    except Exception as e:
        t.update(estado="erro", erro=("%s: %s" % (type(e).__name__, e))[:300]); _guardar()


def _trabalhador():
    while True:
        vid = None
        with LOCK:
            if FILA: vid = FILA.pop(0)
        if vid: _executar(vid)
        else: time.sleep(1)


def _limpar():
    ids = sorted(TRAB, key=lambda k: TRAB[k].get("criado", 0))
    for k in ids[:-60]:
        if TRAB[k].get("estado") in ("pronto", "erro"):
            shutil.rmtree(os.path.join(DADOS, k), ignore_errors=True); TRAB.pop(k, None)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _json(self, code, o):
        b = json.dumps(o).encode(); self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        m = re.match(r"^/(estado|video)/([0-9a-f]{32})$", self.path)
        if self.path == "/saude": return self._json(200, {"ok": True, "pesos": os.path.exists(LORA), "fila": len(FILA)})
        if not m or m.group(2) not in TRAB: return self._json(404, {"erro": "vídeo desconhecido"})
        t = TRAB[m.group(2)]
        if m.group(1) == "estado":
            o = {k: t.get(k) for k in ("estado", "etapa", "progresso", "erro", "criado", "segundos_gerar")}
            if t.get("estado") == "a_gerar" and t.get("gerar_inicio"):
                o["progresso"] = round(min(0.97, 0.12 + 0.85 * (time.time() - t["gerar_inicio"]) / max(30, TEMPO_MEDIO[0])), 2)
            return self._json(200, o)
        p = os.path.join(DADOS, m.group(2), "saida.mp4")
        if t.get("estado") != "pronto" or not os.path.exists(p): return self._json(404, {"erro": "ainda não está pronto"})
        b = open(p, "rb").read(); self.send_response(200); self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_POST(self):
        if self.path != "/gerar": return self._json(404, {"erro": "not found"})
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
            prompt = str(d.get("prompt") or "").strip()[:1500]
            if not prompt: return self._json(400, {"erro": "prompt em falta"})
            if not d.get("layout_b64"): return self._json(400, {"erro": "layout_video em falta"})
            if not os.path.exists(LORA): return self._json(503, {"erro": "pesos do LTX-2.5 ainda não instalados"})
            if len(FILA) >= 6: return self._json(503, {"erro": "fila cheia, tenta daqui a uns minutos"})
            vid = uuid.uuid4().hex; pasta = os.path.join(DADOS, vid); os.makedirs(pasta)
            open(pasta + "/layout_original.mp4", "wb").write(base64.b64decode(d["layout_b64"]))
            if d.get("frame0_b64"): open(pasta + "/frame0_dado", "wb").write(base64.b64decode(d["frame0_b64"]))
            TRAB[vid] = {"estado": "fila", "progresso": 0.0, "criado": time.time(), "prompt": prompt,
                         "formato": d.get("formato") if d.get("formato") in TAM else "paisagem", "seed": d.get("seed")}
            with LOCK: FILA.append(vid)
            _limpar(); _guardar()
            return self._json(200, {"id": vid, "estimativa_s": int(60 + TEMPO_MEDIO[0] * (len(FILA)))})
        except Exception as e:
            return self._json(500, {"erro": "%s: %s" % (type(e).__name__, str(e)[:200])})


if __name__ == "__main__":
    _carregar()
    threading.Thread(target=_trabalhador, daemon=True).start()
    print("aurora-l2r pronto na porta", PORTA, flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORTA), H).serve_forever()
