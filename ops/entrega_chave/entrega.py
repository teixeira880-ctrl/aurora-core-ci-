"""Entrega de uso único da chave do exame reservado aos dois fundadores (fase 0: «cada um guarda uma cópia da chave»).
- Corre no porteiro, só em 127.0.0.1:9101, atrás do Caddy (HTTPS) na rota /entrega/<código>/.
- Dois códigos aleatórios (um por fundador) em /root/entrega_codigos; cada um mostra a chave UMA vez e fica inválido.
- A chave chega de servidor para servidor a /root/entrega_chave (600) e é apagada com shred quando as duas cópias foram levantadas,
  ou ao fim de 60 min. Nada é registado em log. A Claude nunca vê a chave."""
import hashlib, html, os, subprocess, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
CH, CODS = "/root/entrega_chave", "/root/entrega_codigos"
pend = dict(l.split() for l in open(CODS) if l.strip())        # código -> nome
lock = threading.Lock()


def acabar():
    subprocess.run(["shred", "-u", CH], check=False); subprocess.run(["shred", "-u", CODS], check=False); os._exit(0)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _out(self, code, body):
        b = ("<!doctype html><html lang=pt><meta name=viewport content='width=device-width,initial-scale=1'><title>Aurora — chave do exame</title>"
             "<body style='font-family:system-ui;background:#0f1412;color:#eee;padding:24px;max-width:560px;margin:auto'>" + body + "</body></html>").encode()
        self.send_response(code); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        # As pré-visualizações de ligações (chat, WhatsApp, e-mail) fazem GET sozinhas: o GET só mostra um botão e não gasta o código.
        cod = self.path.strip("/").split("/")[0]
        with lock: ok = cod in pend
        if not ok: return self._out(404, "<h2>Ligação já usada ou inválida</h2><p>Cada ligação mostra a chave uma só vez.</p>")
        self._out(200, "<h2>Chave do exame reservado</h2><p>Carrega no botão só quando estiveres pronto para a guardar: a chave aparece uma única vez.</p>"
                       "<form method=post><button style='width:100%;padding:14px;font-size:18px;border-radius:10px;border:0;background:#2e6b4f;color:#fff'>Mostrar a minha chave</button></form>")
    def do_POST(self):
        cod = self.path.strip("/").split("/")[0]
        with lock:
            nome = pend.pop(cod, None)
            if nome is None: return self._out(404, "<h2>Ligação já usada ou inválida</h2><p>Cada ligação mostra a chave uma só vez.</p>")
            k = open(CH).read().strip(); fp = hashlib.sha256(k.encode()).hexdigest()[:16]
            fim = not pend
        self._out(200, f"<h2>Chave do exame reservado · {html.escape(nome)}</h2>"
                       "<p>Esta é a tua cópia. A página <b>não volta a abrir</b>: copia já a chave para o teu gestor de palavras-passe "
                       "(entrada «Aurora — chave exame reservado v4»). Não a envies por e-mail nem por mensagem.</p>"
                       f"<textarea readonly id=k style='width:100%;height:90px;font:15px monospace;background:#1c2420;color:#fff;border:1px solid #555;border-radius:10px;padding:10px'>{html.escape(k)}</textarea>"
                       "<button onclick=\"navigator.clipboard.writeText(document.getElementById('k').value);this.textContent='Copiada ✔'\" "
                       "style='margin-top:12px;width:100%;padding:14px;font-size:18px;border-radius:10px;border:0;background:#2e6b4f;color:#fff'>Copiar</button>"
                       f"<p style='color:#9b9'>Impressão digital para confirmar mais tarde (não é a chave): SHA-256 {fp}…</p>")
        if fim: threading.Timer(2, acabar).start()


threading.Timer(3600, acabar).start()
HTTPServer(("127.0.0.1", 9101), H).serve_forever()
