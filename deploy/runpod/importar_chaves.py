"""Importa para o keystore desta máquina as chaves de aparelho que já existem (ficheiro chaves_telemoveis.txt do PC),
para o telemóvel continuar a funcionar com a mesma chave na reserva RunPod. Só guarda o hash (como sempre);
não imprime nenhuma chave. Uso: python importar_chaves.py <ficheiro>"""
import sys
sys.path.insert(0, "aurora_unified")
import keystore, aua_defs as config

TODOS = ["chat", "calc", "embeddings", "files", "documents", "vision", "plans", "memory", "orchestrate"]
linhas = [l.strip() for l in open(sys.argv[1], encoding="utf-8", errors="replace")]
existentes = {e["hash"] for e in keystore._load()["keys"]}
novas, label = 0, "telemovel"
for l in linhas:
    if not l: continue
    if l.startswith(config.ALL_PREFIXES):
        h = keystore._hash(l)
        if h not in existentes:
            e = keystore._new_record(l, label, scopes=TODOS, created_by="importacao-runpod")
            with keystore._locked():
                d = keystore._load(); d["keys"].append(e); keystore._save(d)
            existentes.add(h); novas += 1
    else:
        label = l.split()[0][:80]
print("chaves importadas: %d (total %d)" % (novas, len(existentes)))
