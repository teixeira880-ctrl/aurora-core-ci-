import asyncio, base64
from playwright.async_api import async_playwright
U = "file:///home/claude/app-wt/apps/aurora-chat/web/index.html"
MP4 = base64.b64encode(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 3000).decode()
FAKE = """if (window===top){ localStorage.setItem('aurora_cfg', JSON.stringify({base:'https://exemplo.test/v1', key:'x'}));
 window.__est='parado'; window.AuroraPhone = {ativo:()=>false, cfgLer:()=>null, cfgGuardar:()=>{}, http:null,
  gravarEcra:()=>{ window.__est='a_gravar'; setTimeout(()=>auroraGravacao(),100); return ''; },
  pararGravacao:()=>{ window.__est='pronto'; setTimeout(()=>auroraGravacao(),100); },
  estadoGravacao:()=>window.__est, gravacaoBase64:()=>{ window.__est='parado'; return '%s'; } }; }""" % MP4
async def main():
    async with async_playwright() as p:
        br = await p.chromium.launch(); pg = await br.new_page(viewport={"width":412,"height":880}, device_scale_factor=2)
        await pg.add_init_script(FAKE); pg.on("pageerror", lambda e: print("ERRO", e))
        await pg.route("**/v1/**", lambda r: r.fulfill(status=404, body="{}"))
        await pg.goto(U); await pg.wait_for_timeout(1000); await pg.evaluate("document.querySelectorAll('dialog[open]').forEach(d=>d.close())")
        await pg.evaluate("gravarEcra()"); await pg.wait_for_timeout(400)
        print("indicador:", await pg.locator("#gravInd").count()); await pg.screenshot(path="/tmp/ga1.png")
        await pg.click("#gravInd"); await pg.wait_for_timeout(800)
        print("indicador depois:", await pg.locator("#gravInd").count(), "| pergunta:", await pg.input_value("#q"))
        await pg.screenshot(path="/tmp/ga2.png"); await br.close()
asyncio.run(main())
