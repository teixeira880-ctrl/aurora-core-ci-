"""Prioridade na GPU: conversa e ConstruPilot primeiro.
- lane.py: a via «heavy» (todos os pedidos ao modelo de texto) publica em /dev/shm/aurora_prioridade.json quantos estão ativos/à espera.
  media_espera(): imagem e 3D esperam (até 60 s) que esses pedidos acabem antes de começar.
- extras.py: gerar_imagem e model3d chamam media_espera(); app.py: /v1/images/* idem.
- servico_video.py: entre passos do Wan, se houver conversa ativa, pausa (até 30 s por passo) e deixa a GPU à conversa.
Idempotente. Uso: aplicar_prioridade.py <dir_gateway> <servico_video.py>"""
import sys, pathlib
D = pathlib.Path(sys.argv[1]); V = pathlib.Path(sys.argv[2])
def troca(p, pares, marca):
    s = p.read_text(encoding="utf-8")
    if marca in s: print(p.name, "já tinha"); return
    for a, b in pares:
        if s.count(a) != 1: sys.exit("FALHA %s: %d x %r" % (p.name, s.count(a), a[:70]))
        s = s.replace(a, b)
    p.write_text(s, encoding="utf-8"); print(p.name, "corrigido")

troca(D / "lane.py", [
    ("import asyncio, contextlib, json, time\n", "import asyncio, contextlib, json, os, time\n"),
    ("        self.waiting += 1\n        try: await asyncio.wait_for(self.sem.acquire(), self.wait)\n        except asyncio.TimeoutError: raise overloaded()\n        finally: self.waiting -= 1\n        self.active += 1\n        try: yield\n        finally:\n            self.active -= 1; self.sem.release()\n",
     "        self.waiting += 1; self._s()\n        try: await asyncio.wait_for(self.sem.acquire(), self.wait)\n        except asyncio.TimeoutError: raise overloaded()\n        finally: self.waiting -= 1; self._s()\n        self.active += 1; self._s()\n        try: yield\n        finally:\n            self.active -= 1; self.sem.release(); self._s()\n\n    def _s(self):\n        if self is heavy: _sinal()\n"),
    ("heavy = Lane(", '''PRIO = "/dev/shm/aurora_prioridade.json"   # lido pelos serviços de imagem/vídeo/3D: conversa e ConstruPilot primeiro


def _sinal():
    try:
        tmp = PRIO + ".tmp"
        with open(tmp, "w") as f: f.write(json.dumps({"ativos": heavy.active + heavy.waiting, "ts": time.time()}))
        os.replace(tmp, PRIO)
    except Exception: pass


def conversa_ocupada():
    try:
        with open(PRIO) as f: d = json.load(f)
        return d.get("ativos", 0) > 0 and time.time() - d.get("ts", 0) < 300
    except Exception: return False


async def media_espera(maximo=60):
    """Imagem e 3D esperam que acabem os pedidos de conversa / ConstruPilot (no máximo `maximo` s)."""
    fim = time.monotonic() + maximo
    while conversa_ocupada() and time.monotonic() < fim: await asyncio.sleep(0.5)


heavy = Lane('''),
], "PRIO =")

troca(D / "extras.py", [
    ("    t0 = time.monotonic()\n    try: r = await asyncio.to_thread(_imggen_sync, prompt, w, h)\n",
     "    import lane; await lane.media_espera()   # conversa e ConstruPilot primeiro\n    t0 = time.monotonic()\n    try: r = await asyncio.to_thread(_imggen_sync, prompt, w, h)\n"),
    ("    t0 = time.monotonic()\n    glb, err = await asyncio.to_thread(_3d_sync, raw, cmd)\n",
     "    import lane; await lane.media_espera()   # conversa e ConstruPilot primeiro\n    t0 = time.monotonic()\n    glb, err = await asyncio.to_thread(_3d_sync, raw, cmd)\n"),
], "lane.media_espera")

troca(D / "app.py", [
    ("async def _img_servico(rota, dados):\n    import httpx\n",
     "async def _img_servico(rota, dados):\n    import httpx\n    await lane.media_espera()   # conversa e ConstruPilot primeiro\n"),
], "await lane.media_espera()")

troca(V, [
    ("def _troco(prompt, w, h, img, seed, passo=None):\n    import torch\n    g = torch.Generator(\"cpu\").manual_seed(seed)\n    cb = {}\n    if passo:                            # progresso passo a passo (a app mostra a % a subir durante cada troço)\n        def _cb(pipe, i, t, kw): passo((i + 1) / PASSOS); return kw\n        cb = {\"callback_on_step_end\": _cb}\n",
     "PRIO = \"/dev/shm/aurora_prioridade.json\"\n\n\ndef _ceder(maximo=30):\n    \"\"\"Conversa e ConstruPilot primeiro: entre passos, espera (até `maximo` s) que os pedidos de texto acabem.\"\"\"\n    fim = time.time() + maximo\n    while time.time() < fim:\n        try:\n            with open(PRIO) as f: d = json.load(f)\n            if not (d.get(\"ativos\", 0) > 0 and time.time() - d.get(\"ts\", 0) < 300): return\n        except Exception: return\n        time.sleep(0.25)\n\n\ndef _troco(prompt, w, h, img, seed, passo=None):\n    import torch\n    g = torch.Generator(\"cpu\").manual_seed(seed)\n    def _cb(pipe, i, t, kw):\n        if passo: passo((i + 1) / PASSOS)   # progresso passo a passo (a app mostra a % a subir durante cada troço)\n        _ceder(); return kw\n    cb = {\"callback_on_step_end\": _cb}\n"),
], "def _ceder(")
