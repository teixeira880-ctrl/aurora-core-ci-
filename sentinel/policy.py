"""Regras de segurança dos agentes. ESTE FICHEIRO É PROTEGIDO: nenhum agente o pode alterar (ver PROTECTED).

Níveis de ação:
  N0 — operacional reversível (reiniciar serviço, limpar imagens Docker, recarregar modelo): imediato, a qualquer hora.
  N1 — código com testes verdes: ramo + PR; merge e deploy automáticos SÓ entre 22h e 6h15 (regra de produção; sites a 100 % antes das 7h) e se o
       repositório o permitir; o deploy passa pela bancada e faz rollback sozinho se falhar.
  N2 — precisa de aprovação humana: aurora-core/main (Ângelo), qualquer ficheiro protegido, alterações à própria Sentinela.
"""
from __future__ import annotations

import fnmatch
import re
from datetime import datetime, time
from zoneinfo import ZoneInfo

# caminhos que um patch automático NUNCA pode tocar (preços, faturação, autenticação, segredos, DNS, dados, a política)
PROTECTED = [
    "sentinel/policy.py", "sentinel/config.py",
    "*.env", "*.env.*", "**/secrets*", "**/*secret*", "**/creds*", "**/.github/**",
    "**/auth*", "**/security*", "**/billing*", "**/stripe*", "**/pricing*", "**/precos*", "**/prix*", "**/invoice*",
    "**/fatur*", "**/factur*", "**/keystore*", "**/revoked*",
    "**/migrations/**", "**/migr*", "**/dns*", "**/Caddyfile", "**/nginx*",
    "ops/deploy_com_bancada.sh", "**/bancada/**",          # o juiz não pode ser alterado por quem é julgado
    "**/noturno*", "**/ciclo_noturno*",                     # o portão do treino noturno também não
]
# padrões de conteúdo proibidos num diff (apagar dados, desligar verificações)
FORBIDDEN_DIFF = [
    r"drop_database|dropDatabase|\.drop\(\)|delete_many\(\s*\{\s*\}\s*\)|rm\s+-rf\s+/",
    r"verify\s*=\s*False|--no-verify|pytest\.skip\(|@pytest\.mark\.skip",
    r"AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY",
]
MAX_PATCH_LINES = 120          # correções pequenas e cirúrgicas; mais que isto vai para revisão humana
MAX_AUTO_FIXES_PER_NIGHT = 3   # por repositório
MAX_OPS_ACTIONS_PER_HOUR = 6   # reinícios, etc. — evita ciclos de reinício infinitos
DEPLOY_WINDOW = (time(22, 0), time(6, 15))   # último merge às 6h15: deploy + bancada acabam antes das 7h


def is_protected(path: str) -> bool:
    p = path
    while p.startswith("./"):
        p = p[2:]
    p = p.lstrip("/")
    base = p.rsplit("/", 1)[-1]
    for pat in PROTECTED:
        tail = pat[3:] if pat.startswith("**/") else pat
        if fnmatch.fnmatch(p, pat) or fnmatch.fnmatch(p, tail) or fnmatch.fnmatch("/" + p, "*/" + tail) or fnmatch.fnmatch(base, tail):
            return True
    return False


def diff_paths(diff: str) -> list[str]:
    out = []
    for line in diff.splitlines():
        m = re.match(r"^\+\+\+ b/(.+)$", line) or re.match(r"^--- a/(.+)$", line)
        if m and m.group(1) != "/dev/null" and m.group(1) not in out:
            out.append(m.group(1))
    return out


def check_diff(diff: str) -> tuple[bool, str]:
    """(aceite, motivo). Um patch recusado aqui nunca chega a ser aplicado."""
    paths = diff_paths(diff)
    if not paths:
        return False, "diff sem ficheiros"
    prot = [p for p in paths if is_protected(p)]
    if prot:
        return False, "toca em ficheiros protegidos: " + ", ".join(prot)
    changed = sum(1 for l in diff.splitlines() if l[:1] in "+-" and not l.startswith(("+++", "---")))
    if changed > MAX_PATCH_LINES:
        return False, f"patch demasiado grande ({changed} linhas > {MAX_PATCH_LINES})"
    added = "\n".join(l[1:] for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++"))
    for pat in FORBIDDEN_DIFF:
        if re.search(pat, added):
            return False, "conteúdo proibido no patch (" + pat.split("|")[0] + "…)"
    return True, "ok"


def in_deploy_window(now: datetime | None = None, tz: str = "Europe/Paris") -> bool:
    t = (now or datetime.now(ZoneInfo(tz))).astimezone(ZoneInfo(tz)).time()
    a, b = DEPLOY_WINDOW
    return t >= a or t < b


def level_for(repo_auto_merge: bool, diff_ok: bool) -> str:
    if not diff_ok:
        return "recusado"
    return "N1" if repo_auto_merge else "N2"
