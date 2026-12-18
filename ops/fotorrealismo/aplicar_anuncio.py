"""Anuncia o serviço de imagens/vídeo: /v1/models passa a listar aurora-image e aurora-video; /v1/capabilities ganha «imagens» e «videos»
(o ConstruPilot usa isto para saber que o fotorrealismo da Aurora está ativo)."""
import sys
A = sys.argv[1].rstrip("/") + "/app.py"; a = open(A, encoding="utf-8").read()
if '"aurora-image"' in a and "s[\"imagens\"]" in a: print("já aplicado"); sys.exit(0)
x = 'for m in (*translate.MODEL_IDS, "aurora-embed-m3")]}'
assert a.count(x) == 1, "padrão /v1/models"
a = a.replace(x, 'for m in (*translate.MODEL_IDS, "aurora-embed-m3", "aurora-image", "aurora-video")]}')
y = 's = await registry.snapshot(); s["lane"] = lane.heavy.stats(); return s'
assert a.count(y) == 1, "padrão /v1/capabilities"
a = a.replace(y, '''s = await registry.snapshot(); s["lane"] = lane.heavy.stats()
    s["imagens"] = {"ativo": await _img_ok(), "modelo": "aurora-image", "rotas": ["/v1/images/generations", "/v1/images/edits"],
                    "edits": "img2img fotorrealista (FLUX.2 klein 4B; mantém geometria e câmara)", "formato": "openai b64_json"}
    s["videos"] = {"modelo": "aurora-video", "rotas": ["/v1/videos"]}
    return s


async def _img_ok():
    """O serviço de imagens responde? (ligação TCP à porta 8793, sem gerar nada)"""
    import asyncio
    try:
        _, w = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", 8793), 2); w.close(); return True
    except Exception: return False''')
open(A, "w", encoding="utf-8").write(a); print("APLICADO")
