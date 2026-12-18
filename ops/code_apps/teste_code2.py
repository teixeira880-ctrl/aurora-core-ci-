"""Continuação real da app cortada (como a app faz): até 2 pedidos 'continua', depois grava o HTML final."""
import json, re, time, urllib.request, sys
sys.path.insert(0, "/opt/aurora/core/aurora_unified"); import keystore
P = json.load(open("/root/code_prompts.json")); PED = "cria me uma aplicação de chat tipo whatsapp"
txt = open("/root/teste_app_whatsapp.txt").read()
m = re.search(r"```(?:html?)?\s*\n([\s\S]*?)(?:```|$)", txt, re.I); cod = (m.group(1) if m else txt).strip()
tok, kid = keystore.create("teste-code-apps2", ["chat"], 30)
try:
    for i in range(2):
        if re.search(r"</html>\s*$", cod, re.I): break
        msgs = [{"role": "system", "content": P["APP_SYS"]}, {"role": "user", "content": PED}, {"role": "assistant", "content": "```html\n" + cod},
                {"role": "user", "content": "A resposta foi cortada. Continua EXATAMENTE a partir do último carácter, sem repetir nada, até </html>."}]
        t = time.time()
        rq = urllib.request.Request("http://127.0.0.1:8790/v1/chat/completions", json.dumps({"model": "aurora-pro", "messages": msgs, "max_tokens": 8000}).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + tok})
        d = json.load(urllib.request.urlopen(rq, timeout=600)); c = d["choices"][0]; x = c["message"].get("content") or ""
        print("continuação", i + 1, "fim", c.get("finish_reason"), "chars", len(x), "s", round(time.time() - t, 1), "| início:", x[:120].replace("\n", " "))
        cod += "\n" + re.sub(r"```\s*$", "", re.sub(r"^```(?:html?)?\s*\n?", "", x, flags=re.I))
    print("fim com </html>:", bool(re.search(r"</html>\s*$", cod.strip(), re.I)), "| total chars", len(cod))
    open("/root/teste_app_whatsapp_final.html", "w").write(cod.strip())
finally: keystore.revoke(kid)
