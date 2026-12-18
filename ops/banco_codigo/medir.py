"""Banco de código da Aurora: tarefas reais com testes escondidos. Mede pass@1 por modelo.
Corre na GPU. Tarefas em /scratch/banco_codigo/tarefas (sem as soluções). Código do modelo corre sem rede, como 'nobody', com limite de memória e tempo.
Uso: medir.py [modelo ...]   (omissão: aurora-pro aurora-fast)"""
import json, os, re, shutil, subprocess, sys, tempfile, time, urllib.request, urllib.error
sys.path.insert(0, "/opt/aurora/core/aurora_unified"); import keystore
B = "/scratch/banco_codigo"; GW = "http://127.0.0.1:8790"
SIS = ("És uma programadora sénior de Python. Lê a tarefa e os ficheiros e devolve o código corrigido. "
       "Responde com o conteúdo COMPLETO de cada ficheiro que alterares, cada um assim:\n### FICHEIRO: nome.py\n```python\n...\n```\n"
       "Podes explicar em uma ou duas frases no fim. Não inventes ficheiros novos.")
BLOCO = re.compile(r"###\s*FICHEIRO:\s*`?([\w./-]+)`?\s*\n```[a-zA-Z]*\n(.*?)```", re.S)

def pedir(modelo, tarefa, ficheiros, key):
    corpo = "## Tarefa\n" + tarefa + "\n\n## Ficheiros atuais\n" + "".join(
        "### FICHEIRO: %s\n```python\n%s```\n\n" % (n, c) for n, c in ficheiros.items())
    t = time.time()
    rq = urllib.request.Request(GW + "/v1/chat/completions", json.dumps({"model": modelo, "temperature": 0.2, "max_tokens": 6000,
         "messages": [{"role": "system", "content": SIS}, {"role": "user", "content": corpo}]}).encode(),
         {"Content-Type": "application/json", "Authorization": "Bearer " + key})
    try:
        with urllib.request.urlopen(rq, timeout=900) as r: j = json.loads(r.read())
        txt = j["choices"][0]["message"].get("content") or ""; fim = j["choices"][0].get("finish_reason"); tok = (j.get("usage") or {}).get("completion_tokens")
    except urllib.error.HTTPError as e: txt, fim, tok = "", "HTTP %s" % e.code, None
    except Exception as e: txt, fim, tok = "", "erro %s" % str(e)[:80], None
    return re.sub(r"<think>.*?</think>", "", txt, flags=re.S), round(time.time() - t, 1), fim, tok

def extrair(txt, nomes):
    fs = {n.split("/")[-1]: c for n, c in BLOCO.findall(txt) if n.split("/")[-1] in nomes}
    if not fs and len(nomes) == 1:
        m = re.findall(r"```(?:python)?\n(.*?)```", txt, re.S)
        if m: fs = {nomes[0]: max(m, key=len)}
    return fs

def testar(tdir, novos):
    d = tempfile.mkdtemp(prefix="bc_"); os.chmod(d, 0o777)
    for n in os.listdir(tdir + "/ficheiros"): shutil.copy(tdir + "/ficheiros/" + n, d)
    for n, c in novos.items(): open(os.path.join(d, n), "w").write(c)
    shutil.copy(tdir + "/testes/teste.py", d)
    for n in os.listdir(d): os.chmod(os.path.join(d, n), 0o666)
    try:
        p = subprocess.run(["unshare", "-n", "runuser", "-u", "nobody", "--", "prlimit", "--as=2147483648", "timeout", "40", "/usr/bin/python3", "teste.py"],
                           cwd=d, capture_output=True, text=True, timeout=60)
        ok, err = p.returncode == 0, (p.stderr or p.stdout)[-300:]
    except subprocess.TimeoutExpired: ok, err = False, "tempo esgotado"
    shutil.rmtree(d, ignore_errors=True); return ok, err

def main():
    modelos = sys.argv[1:] or ["aurora-pro", "aurora-fast"]
    tarefas = sorted(x for x in os.listdir(B + "/tarefas") if x.startswith("t"))
    key, kid = keystore.create(label="banco-codigo-temp", scopes=["chat"], rate_chat=30)
    res = {"quando": time.strftime("%Y-%m-%d %H:%M"), "modelos": {}}
    try:
        for m in modelos:
            res["modelos"][m] = {}; certos = 0
            for t in tarefas:
                td = B + "/tarefas/" + t; nomes = sorted(os.listdir(td + "/ficheiros"))
                fich = {n: open(td + "/ficheiros/" + n).read() for n in nomes}
                txt, s, fim, tok = pedir(m, open(td + "/enunciado.md").read(), fich, key)
                novos = extrair(txt, nomes)
                ok, err = testar(td, novos) if novos else (False, "sem código na resposta")
                certos += ok
                res["modelos"][m][t] = {"ok": ok, "segundos": s, "fim": fim, "tokens": tok, "ficheiros": sorted(novos), "erro": "" if ok else err, "resposta": txt[:8000]}
                print("%-12s %-24s %-6s %6.1fs %5s tok  %s" % (m, t, "PASSA" if ok else "FALHA", s, tok, "" if ok else (err.strip().splitlines() or [""])[-1][:90]), flush=True)
            print("== %s: %d/%d" % (m, certos, len(tarefas)), flush=True)
    finally:
        keystore.revoke(kid)
    os.makedirs(B + "/resultados", exist_ok=True); f = B + "/resultados/%s.json" % time.strftime("%Y%m%d_%H%M")
    json.dump(res, open(f, "w"), ensure_ascii=False, indent=1); print("RESULTADO", f)

if __name__ == "__main__": main()
