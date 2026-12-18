import asyncio, json
from playwright.async_api import async_playwright
U = "file:///home/claude/app-wt/apps/aurora-chat/web/index.html"
APP = """<!DOCTYPE html><html><head><meta name=viewport content="width=device-width"><style>body{margin:0;font-family:sans-serif}header{background:#075e54;color:#fff;padding:14px}.m{margin:8px;padding:8px 12px;border-radius:10px;background:#dcf8c6;max-width:70%;margin-left:auto}</style></head>
<body><header>Chats · Obra Braga</header><div id=l><div class=m>Olá!</div></div><input id=t placeholder=Mensagem><script>var n=+(localStorage.getItem('n')||0);document.title='n'+n;</script><button onclick="var d=document.createElement('div');d.className='m';d.textContent=t.value;l.appendChild(d);localStorage.setItem('n',n+1)">Enviar</button></body></html>"""
MODO = {"n": 0}
async def main():
    async with async_playwright() as p:
        br = await p.chromium.launch(); pg = await br.new_page(viewport={"width":412,"height":880}, device_scale_factor=2)
        await pg.add_init_script("if (window===top) localStorage.setItem('aurora_cfg', JSON.stringify({base:'https://exemplo.test/v1', key:'x'}));")
        async def rota(route):
            u = route.request.url
            if u.endswith("/chat/completions"):
                MODO["n"] += 1; body = json.loads(route.request.post_data)
                if MODO["n"] == 1: c = ""          # 1.º pedido: resposta vazia
                elif MODO["n"] == 2: c = "```html\n" + APP[:300]   # 2.º: cortada
                elif MODO["n"] == 3: c = APP[300:] + "\n```"          # continuação
                else: c = "```html\n" + APP + "\n```"
                print("pedido", MODO["n"], "max_tokens", body["max_tokens"], "sys:", body["messages"][0]["content"][:40])
                return await route.fulfill(status=200, content_type="application/json", body=json.dumps({"choices":[{"message":{"content":c},"finish_reason":"stop"}]}))
            return await route.fulfill(status=404, body="{}")
        await pg.route("**/v1/**", rota); pg.on("pageerror", lambda e: print("ERRO PAGINA:", e))
        await pg.goto(U); await pg.wait_for_timeout(1000); await pg.evaluate("document.querySelectorAll('dialog[open]').forEach(d=>d.close())")
        await pg.click("#abas button[data-v=code]"); await pg.wait_for_timeout(300); await pg.screenshot(path="/tmp/g_lista_vazia.png")
        await pg.click("#cnova"); await pg.type("#cped", "cria me uma aplicação de chat tipo whatsapp"); await pg.dispatch_event("#cped", "change"); await pg.wait_for_timeout(200)
        await pg.screenshot(path="/tmp/g_sessao.png")
        await pg.click("#cpede"); await pg.wait_for_timeout(800); await pg.screenshot(path="/tmp/g_vazia.png")
        await pg.click("#cpede"); await pg.wait_for_timeout(1500)
        print("tem </html>:", "</html>" in await pg.input_value("#cedit"))
        await pg.wait_for_timeout(500); await pg.screenshot(path="/tmp/g_app.png")
        f = pg.frame_locator("#capp"); await f.locator("#t").fill("Betonagem amanhã às 8h"); await f.locator("button").click(); await pg.wait_for_timeout(300)
        await pg.screenshot(path="/tmp/g_app_msg.png")
        print("guardado:", await pg.evaluate("localStorage.getItem(Object.keys(localStorage).find(k=>k.startsWith('aurora_appdata_')))"))
        await pg.click("#cabre"); await pg.wait_for_timeout(500); print("reaberta, titulo:", await pg.frame_locator("#capp").locator("title").inner_text() if False else await pg.evaluate("document.querySelector('#capp').contentWindow.document.title") if False else "")
        await pg.click("#cvolta"); await pg.click("#abas button[data-v=art]"); await pg.wait_for_timeout(300); await pg.screenshot(path="/tmp/g_artef.png")
        await br.close()
asyncio.run(main())
