"""SIMULATED cloudflared (tests only): sets process name, serves metrics /quicktunnel and /ready on the --metrics address."""
import ctypes, sys
ctypes.CDLL("libc.so.6").prctl(15, b"cloudflared", 0, 0, 0)
a = sys.argv; m = a[a.index("--metrics") + 1] if "--metrics" in a else "127.0.0.1:20241"
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
class H(BaseHTTPRequestHandler):
    def log_message(self, *x): pass
    def do_GET(self):
        d = {"/quicktunnel": {"hostname": "fake-test-aurora.trycloudflare.com"}, "/ready": {"status": 200, "readyConnections": 1}}.get(self.path)
        self.send_response(200 if d else 404); self.send_header("content-type", "application/json"); self.end_headers(); self.wfile.write(json.dumps(d or {}).encode())
h, p = m.rsplit(":", 1); HTTPServer((h, int(p)), H).serve_forever()
