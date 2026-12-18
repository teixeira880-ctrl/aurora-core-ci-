"""Teste real do separador Code: pedido antigo (Python, 3000 tokens) e novo (app web HTML, 12000 tokens) no aurora-pro."""
import json, time, urllib.request, sys
sys.path.insert(0, "/opt/aurora/core/aurora_unified"); import keystore
P = json.load(open("/root/code_prompts.json")); PED = "cria me uma aplicação de chat tipo whatsapp"
tok, kid = keystore.create("teste-code-apps", ["chat"], 30)
def chamar(sys_, maxt):
    t = time.time()
    rq = urllib.request.Request("http://127.0.0.1:8790/v1/chat/completions", json.dumps({"model": "aurora-pro", "messages": [{"role": "system", "content": sys_}, {"role": "user", "content": PED}], "max_tokens": maxt}).encode(),
                                {"Content-Type": "application/json", "Authorization": "Bearer " + tok})
    try: d = json.load(urllib.request.urlopen(rq, timeout=600)); st = 200
    except urllib.error.HTTPError as e: return e.code, "", "", round(time.time() - t, 1), e.read()[:300]
    c = d["choices"][0]; return st, c.get("finish_reason"), (c["message"].get("content") or ""), round(time.time() - t, 1), json.dumps(d.get("usage"))
try:
    st, fim, txt, s, u = chamar(P["CODE_SYS"], 3000)
    print("ANTIGO: status", st, "fim", fim, "chars", len(txt), "s", s, "uso", u, "| início:", txt[:160].replace("\n", " "))
    st, fim, txt, s, u = chamar(P["APP_SYS"], 12000)
    print("NOVO: status", st, "fim", fim, "chars", len(txt), "s", s, "uso", u)
    open("/root/teste_app_whatsapp.txt", "w").write(txt)
finally: keystore.revoke(kid)
