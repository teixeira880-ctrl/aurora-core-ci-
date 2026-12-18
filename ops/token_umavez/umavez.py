"""Página de uso único para o utilizador colar o token Hugging Face a partir do telemóvel, sem o token passar pelo chat.
Escreve /root/hf_token_umavez (permissões 600) e termina logo a seguir. Termina sozinha ao fim de 30 min. Escuta só em 127.0.0.1:9100."""
import os, threading, urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
DEST = "/root/hf_token_umavez"
PAG = """<!doctype html><html lang=pt><meta name=viewport content="width=device-width,initial-scale=1"><title>Aurora — token</title>
<body style="font-family:system-ui;background:#0f1412;color:#eee;padding:24px;max-width:520px;margin:auto">
<h2>Aurora · token Hugging Face</h2><p>Cola aqui o token (começa por <b>hf_</b>). Vai diretamente para o servidor e esta página desliga-se a seguir.</p>
<form method=post><input name=t type=password autocomplete=off required style="width:100%%;padding:14px;font-size:18px;border-radius:10px;border:1px solid #555;background:#1c2420;color:#fff">
<button style="margin-top:16px;width:100%%;padding:14px;font-size:18px;border-radius:10px;border:0;background:#2e6b4f;color:#fff">Guardar no servidor</button></form>%s</body></html>"""
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _out(self, code, html):
        b = html.encode(); self.send_response(code); self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self): self._out(200, PAG % "")
    def do_POST(self):
        n = min(int(self.headers.get("Content-Length") or 0), 4096)
        t = (urllib.parse.parse_qs(self.rfile.read(n).decode(errors="ignore")).get("t") or [""])[0].strip()
        if not (t.startswith("hf_") and 20 <= len(t) <= 200 and t.isascii() and " " not in t):
            return self._out(400, PAG % "<p style=color:#f88>Isto não parece um token Hugging Face (deve começar por hf_). Tenta outra vez.</p>")
        fd = os.open(DEST, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f: f.write(t)
        self._out(200, "<body style='font-family:system-ui;background:#0f1412;color:#eee;padding:24px'><h2>Guardado ✔</h2><p>Já podes fechar esta página. Avisa a Claude no chat.</p></body>")
        threading.Thread(target=lambda: os._exit(0), daemon=True).start()
threading.Timer(1800, lambda: os._exit(0)).start()
HTTPServer(("127.0.0.1", 9100), H).serve_forever()
