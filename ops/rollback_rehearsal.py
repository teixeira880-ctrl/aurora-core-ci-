"""Ensaio de rollback COM dados (Genesis fase II, fase A). Nada de servidores: dois checkouts e uma pasta de dados temporária.

  python3 ops/rollback_rehearsal.py <árvore_nova> <árvore_anterior>

1. a versão NOVA escreve dados (chave com motores novos, limites, uso registado, revogação);
2. a versão ANTERIOR (rollback) lê esses mesmos dados: a chave autentica, mantém scopes, motores e limites, o uso conta,
   a revogação continua a valer;
3. a versão anterior escreve dados e a NOVA volta a lê-los (voltar a avançar depois do rollback).
Cada passo corre num processo próprio com AUA_DATA a apontar para a mesma pasta. Sai com 0 se tudo bater certo."""
import json, os, subprocess, sys, tempfile

STEP = r'''
import json, sys, time
sys.path.insert(0, "aurora_unified")
import keystore, usage
act, arg = sys.argv[1], json.loads(sys.argv[2])
out = {}
if act == "write":
    tok, kid = keystore.create("ensaio-" + arg["tag"], scopes=["chat", "vision"], rate_chat=5, daily_requests=50, engines=arg["engines"])
    tok2, kid2 = keystore.create("ensaio-rev-" + arg["tag"], scopes=["chat"])
    keystore.revoke(kid2)
    L = usage.Store(); L.refresh(); L.record(key=kid, method="POST", path="/v1/chat/completions", status=200, model="aurora-fast", engines=["chat"], tin=3, tout=4, rid="r1")
    out = {"tok": tok, "id": kid, "tok_rev": tok2}
else:
    r, why = keystore.lookup(arg["tok"]); rr, why2 = keystore.lookup(arg["tok_rev"])
    out = {"found": isinstance(r, dict), "state": why or "active", "scopes": (r or {}).get("scopes"), "engines": (r or {}).get("engines"),
           "daily_requests": (r or {}).get("daily_requests"), "rev_state": why2,
           "day_requests": (lambda L: (L.refresh(), L.consumed(arg["id"], time.time()))[1])(usage.Store())["day_requests"]}
print("RESULT " + json.dumps(out))
'''


def step(tree, data, act, arg):
    env = {**os.environ, "AUA_DATA": data}
    p = subprocess.run([sys.executable, "-B", "-c", STEP, act, json.dumps(arg)], cwd=tree, env=env, capture_output=True, text=True, timeout=60)
    line = [l for l in p.stdout.splitlines() if l.startswith("RESULT ")]
    if p.returncode or not line: raise SystemExit("falhou em %s (%s): %s" % (tree, act, (p.stderr or p.stdout)[-800:]))
    return json.loads(line[-1][7:])


def main(new, old):
    data = tempfile.mkdtemp(prefix="aurora-rollback-")
    ok = True
    def check(name, cond, info):
        nonlocal ok; ok &= bool(cond); print(("OK   " if cond else "FAIL ") + name, json.dumps(info, ensure_ascii=False))
    w = step(new, data, "write", {"tag": "nova", "engines": ["chat", "video", "imagegen"]})
    r = step(old, data, "read", w)
    check("rollback: chave escrita pela nova autentica na anterior", r["found"] and r["state"] == "active", r)
    check("rollback: scopes, motores e limites preservados", r["scopes"] == ["chat", "vision"] and r["engines"] == ["chat", "video", "imagegen"] and r["daily_requests"] == 50, r)
    check("rollback: uso registado pela nova conta na anterior", r["day_requests"] >= 1, r)
    check("rollback: revogação feita na nova continua a valer", r["rev_state"] == "revoked", r)
    w2 = step(old, data, "write", {"tag": "anterior", "engines": ["chat"]})
    r2 = step(new, data, "read", w2)
    check("voltar a avançar: chave escrita pela anterior autentica na nova", r2["found"] and r2["state"] == "active" and r2["engines"] == ["chat"], r2)
    r3 = step(new, data, "read", w)
    check("voltar a avançar: chave original continua válida", r3["found"] and r3["state"] == "active", r3)
    print("pasta de dados do ensaio:", data)
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 3: raise SystemExit(__doc__)
    sys.exit(main(os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])))
