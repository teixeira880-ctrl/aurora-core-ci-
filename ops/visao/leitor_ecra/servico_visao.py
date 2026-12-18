"""Aurora — leitor de documentos e de ecrãs, só em 127.0.0.1:8796.
- POST /ocr   {imagem_base64, tarefa: "ocr"|"tabela"}   -> {texto, tempo_s}      PaddleOCR-VL-1.6 (Apache-2.0)
- POST /ecra  {imagem_base64, pergunta}                  -> {resposta, tempo_s}   GUI-Owl-1.5-8B-Instruct (MIT)
Cada modelo carrega no primeiro pedido e é libertado após 10 min sem uso (convive com o Ollama, imagem e vídeo).
Teste 12/12/2026: OCR de auto de medição digitalizado 100 % correcto (20 s/página); GUI-Owl 3/4 alvos certos (1-4 s)."""
import base64, gc, io, json, os, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import torch
from PIL import Image

M = os.environ.get("AURORA_VISAO_MODELOS", "/opt/aurora-visao/modelos")
OCIOSO = int(os.environ.get("AURORA_VISAO_OCIOSO", "600"))
MODELOS = {"ocr": os.path.join(M, "PaddleOCR-VL-1.6"), "ecra": os.path.join(M, "GUI-Owl-1.5-8B-Instruct")}
TAREFA = {"ocr": "OCR:", "tabela": "Table Recognition:"}
_m, _ult, _lock = {}, {}, {k: threading.Lock() for k in MODELOS}


def _carregar(k):
    from transformers import AutoProcessor
    try:
        from transformers import AutoModelForImageTextToText as A
        mod = A.from_pretrained(MODELOS[k], dtype=torch.bfloat16, trust_remote_code=True)
    except Exception:
        from transformers import AutoModelForCausalLM as A
        mod = A.from_pretrained(MODELOS[k], dtype=torch.bfloat16, trust_remote_code=True)
    _m[k] = (mod.to("cuda").eval(), AutoProcessor.from_pretrained(MODELOS[k], trust_remote_code=True))


def _libertar(k):
    _m.pop(k, None); gc.collect(); torch.cuda.empty_cache()


def _vigia():
    while True:
        time.sleep(30)
        for k in list(_m):
            with _lock[k]:
                if k in _m and time.time() - _ult.get(k, 0) > OCIOSO: _libertar(k)


def correr(k, img, texto, maxt):
    with _lock[k]:
        if k not in _m: _carregar(k)
        _ult[k] = time.time(); mod, proc = _m[k]
        msgs = [{"role": "user", "content": [{"type": "image", "image": img}, {"type": "text", "text": texto}]}]
        ins = proc.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, return_dict=True, return_tensors="pt").to("cuda")
        with torch.inference_mode():
            out = mod.generate(**ins, max_new_tokens=maxt, do_sample=False)
        _ult[k] = time.time()
        return proc.batch_decode(out[:, ins["input_ids"].shape[1]:], skip_special_tokens=True)[0].strip()


def _img(b64, lado):
    im = Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")
    k = min(1.0, lado / max(im.size)); return im.resize((int(im.width * k), int(im.height * k))) if k < 1 else im


class H(BaseHTTPRequestHandler):
    def _json(self, code, d):
        b = json.dumps(d, ensure_ascii=False).encode(); self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        self._json(200, {"ok": True, "carregados": sorted(_m), "instalados": {k: os.path.isdir(v) for k, v in MODELOS.items()}})

    def do_POST(self):
        k = self.path.strip("/")
        if k not in MODELOS: return self._json(404, {"erro": "not found"})
        if not os.path.isdir(MODELOS[k]): return self._json(503, {"erro": "modelo não instalado"})
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}"); t0 = time.time()
            if k == "ocr":
                txt = correr(k, _img(d["imagem_base64"], 2000), TAREFA.get(d.get("tarefa", "ocr"), "OCR:"), 2500)
                return self._json(200, {"texto": txt, "motor": "paddleocr-vl-1.6", "tempo_s": round(time.time() - t0, 1)})
            p = str(d.get("pergunta") or "Descreve o ecrã.")[:2000]
            txt = correr(k, _img(d["imagem_base64"], 1920), p, 700)
            return self._json(200, {"resposta": txt, "motor": "gui-owl-1.5-8b", "coordenadas": "0-1000", "tempo_s": round(time.time() - t0, 1)})
        except torch.cuda.OutOfMemoryError:
            with _lock[k]: _libertar(k)
            return self._json(503, {"erro": "GPU sem memória livre neste momento"})
        except Exception as e:
            return self._json(500, {"erro": "%s: %s" % (type(e).__name__, str(e)[:200])})

    def log_message(self, *a): pass


if __name__ == "__main__":
    threading.Thread(target=_vigia, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("AURORA_VISAO_PORTA", "8796"))), H).serve_forever()
