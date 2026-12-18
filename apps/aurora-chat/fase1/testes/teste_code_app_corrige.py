import asyncio, json, re
from playwright.async_api import async_playwright
U = "file:///home/claude/app-wt/apps/aurora-chat/web/index.html"
APP = open("/mnt/user-data/uploads/temp/aurora-install/atualizar/teste_app_whatsapp_final.html", encoding="utf-8").read()
async def main():
    async with async_playwright() as p:
        br = await p.chromium.launch(); pg = await br.new_page(viewport={"width":412,"height":880}, device_scale_factor=2)
        await pg.add_init_script("if (window===top) localStorage.setItem('aurora_cfg', JSON.stringify({base:'https://exemplo.test/v1', key:'x'}));")
        async def rota(route):
            if route.request.url.endswith("/chat/completions"):
                b = json.loads(route.request.post_data); u = b["messages"][-1]["content"]
                if "Devolve SÓ o excerto" in u:
                    print("pedido de correção:", u[:120].replace("\n"," "))
                    ex = re.search(r"```html\n([\s\S]*)\n```", u).group(1); c = "```html\n" + ex.replace(',["",""],', ',') + "\n```"
                else: c = "```html\n" + APP + "\n```"
                return await route.fulfill(status=200, content_type="application/json", body=json.dumps({"choices":[{"message":{"content":c},"finish_reason":"stop"}]}))
            return await route.fulfill(status=404, body="{}")
        await pg.route("**/v1/**", rota)
        await pg.goto(U); await pg.wait_for_timeout(1000); await pg.evaluate("document.querySelectorAll('dialog[open]').forEach(d=>d.close())")
        await pg.click("#abas button[data-v=code]"); await pg.click("#cnova"); await pg.type("#cped", "cria me uma aplicação de chat tipo whatsapp")
        await pg.click("#cpede"); await pg.wait_for_timeout(2900)
        await pg.evaluate("document.querySelector('#csaida').scrollIntoView()"); await pg.screenshot(path="/tmp/x0_corrigir.png")
        await pg.wait_for_timeout(4000)
        await pg.evaluate("document.querySelector('#capp').style.height='700px'; document.querySelector('#csaida').scrollIntoView()"); await pg.wait_for_timeout(500)
        print("caixa de erros:", await pg.inner_text("#cerros"))
        await pg.screenshot(path="/tmp/x1_lista.png")
        f = pg.frame_locator("#capp")
        await f.locator("#chatList > *").first.click(); await pg.wait_for_timeout(500)
        await f.locator("#msgInput").fill("Bom dia! A betonagem da laje é amanhã às 8h."); await f.locator("#sendBtn").click(); await pg.wait_for_timeout(5500)
        await pg.screenshot(path="/tmp/x2_conversa.png")
        await br.close()
asyncio.run(main())
