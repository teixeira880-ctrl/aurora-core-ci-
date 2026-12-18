"""Correção de código por qualquer um dos agentes, em qualquer um dos repositórios (o seu e o do outro).

Percurso: clone → ramo sentinela/… → a Aurora escreve o patch → política (caminhos protegidos, tamanho, conteúdo) →
git apply → testes de regressão num contentor sem rede → PR com etiqueta aguarda-claude.
Nada é fundido aqui: o merge acontece no ciclo noturno, só com claude-aprovado e dentro da janela das 22h.
"""
from __future__ import annotations

import asyncio
import re
import shlex
import time
from pathlib import Path

from . import policy

FILE_RE = re.compile(r'File "([^"]+\.py)", line (\d+)')
PREFIXES = ("/app/", "/opt/aurora/core/", "/opt/construpilot/pt/", "/opt/construpilot/fr/")


def files_from_traceback(tb: str, root: Path) -> list[str]:
    """Ficheiros do repositório citados no traceback (do mais profundo para o mais alto), máximo 3, sem bibliotecas."""
    out = []
    for path, _ in reversed(FILE_RE.findall(tb)):
        if "site-packages" in path or "/usr/lib" in path:
            continue
        rel = path
        for p in PREFIXES:
            if rel.startswith(p):
                rel = rel[len(p):]
        rel = rel.lstrip("/")
        if (root / rel).resolve().is_relative_to(root.resolve()) and (root / rel).is_file() and rel not in out and not policy.is_protected(rel):
            out.append(rel)
    return out[:3]


# Nomes citados na mensagem de erro que apontam para o código do repositório, mesmo quando o traceback só passa por
# bibliotecas (ex.: o openapi do FastAPI/pydantic a rebentar por causa de um modelo de uma rota).
_SYMBOL_RES = (
    re.compile(r"ForwardRef\('([A-Za-z_]\w{2,})'\)"),
    re.compile(r"name '([A-Za-z_]\w{2,})' is not defined"),
    re.compile(r"has no attribute '([A-Za-z_]\w{2,})'"),
    re.compile(r"cannot import name '([A-Za-z_]\w{2,})'"),
    re.compile(r"`([A-Z]\w{2,})`"),
)
_SKIP_DIRS = {".git", "node_modules", "site-packages", "__pycache__", ".venv", "venv", "tests", "test"}
_MAX_SCAN = 20000          # ficheiros .py vistos no máximo (repositórios grandes)

# Padrões conhecidos: a causa não está onde o traceback aponta. Entram nas lições dadas à Aurora.
KNOWN_HINTS = (
    ("ForwardRef(", "Query(",
     "Padrão conhecido: um modelo Pydantic tratado como parâmetro de query com ForwardRef acontece quando o módulo da rota "
     "tem `from __future__ import annotations` e a função está embrulhada por um decorador de outro módulo (ex.: "
     "`@limiter.limit` do slowapi): o FastAPI resolve a anotação nos globais do decorador. Correção mínima: retirar "
     "`from __future__ import annotations` desse módulo de rotas (como já foi feito em routes/prompt_fill.py). "
     "Mudar a ordem das classes NÃO resolve."),
)


def symbols_from_error(text: str) -> list[str]:
    out: list[str] = []
    for rx in _SYMBOL_RES:
        for s in rx.findall(text or ""):
            if s not in out:
                out.append(s)
    return out[:5]


def files_from_symbols(text: str, root: Path) -> list[str]:
    """Ficheiros do repositório que DEFINEM os nomes citados no erro (classe/função), máximo 3, sem testes nem protegidos.
    Entre vários, ficam primeiro os que também usam `from __future__ import annotations` quando o erro é de ForwardRef."""
    syms = symbols_from_error(text)
    if not syms:
        return []
    defs = [re.compile(rf"^\s*(?:class|def|async def)\s+{re.escape(s)}\b", re.M) for s in syms]
    fwd = "ForwardRef(" in (text or "")
    found: list[tuple[int, str]] = []
    for n, p in enumerate(root.rglob("*.py")):
        if n > _MAX_SCAN:
            break
        rel = p.relative_to(root).as_posix()
        if _SKIP_DIRS & set(rel.split("/")[:-1]) or p.name.startswith("test_") or policy.is_protected(rel):
            continue
        try:
            src = p.read_text(errors="replace")
        except OSError:
            continue
        hits = sum(1 for d in defs if d.search(src))
        if hits:
            score = hits * 10 + (5 if fwd and "from __future__ import annotations" in src else 0)
            found.append((-score, rel))
    return [rel for _, rel in sorted(found)[:3]]


_ENDPOINT_RE = re.compile(r"/api(/[A-Za-z][\w\-./{}]*)")
_ENDPOINT_GENERICOS = {"openapi.json", "docs", "redoc", "health", ""}


def files_from_endpoints(text: str, root: Path) -> list[str]:
    """Rotas citadas no caso (ex.: «/api/imoveis/publico/x/contacto deu erro») → ficheiros que as declaram, máximo 2."""
    segs: list[str] = []
    for path in _ENDPOINT_RE.findall(text or ""):
        first = path.strip("/").split("/")[0]
        if first not in _ENDPOINT_GENERICOS and first not in segs:
            segs.append(first)
    if not segs:
        return []
    pats = [re.compile(rf"""["']/{re.escape(s)}(["'/{{])""") for s in segs[:3]]
    found: list[tuple[int, str]] = []
    for n, p in enumerate(root.rglob("*.py")):
        if n > _MAX_SCAN:
            break
        rel = p.relative_to(root).as_posix()
        if _SKIP_DIRS & set(rel.split("/")[:-1]) or p.name.startswith("test_") or policy.is_protected(rel):
            continue
        try:
            src = p.read_text(errors="replace")
        except OSError:
            continue
        hits = sum(len(rx.findall(src)) for rx in pats)
        if hits and ("@router." in src or "APIRouter(" in src):
            found.append((-hits, rel))
    return [rel for _, rel in sorted(found)[:2]]


def hints_for(text: str) -> str:
    return "\n".join("- " + h for a, b, h in KNOWN_HINTS if a in (text or "") and b in (text or ""))


class Repairer:
    def __init__(self, cfg, mem, brain, gh, shell):
        self.cfg, self.mem, self.brain, self.gh, self.sh = cfg, mem, brain, gh, shell
        self.root = cfg.data_dir / "repos"
        self.root.mkdir(parents=True, exist_ok=True)
        self._locks = {}

    def _git(self, key: str, args: str) -> str:
        auth = shlex.quote("http.extraHeader=" + self.gh.git_auth_header()) if self.gh else "''"
        return f"git -C {shlex.quote(str(self.root / key))} -c {auth} {args}"

    async def checkout(self, key: str, repo) -> tuple[bool, str]:
        d = self.root / key
        if not (d / ".git").exists():
            auth = shlex.quote("http.extraHeader=" + self.gh.git_auth_header())
            rc, o = await self.sh.run(f"git -c {auth} clone -q --depth 50 -b {repo.base} https://github.com/{repo.name} {shlex.quote(str(d))}", 900)
            if rc != 0:
                return False, "clone falhou"
        rc, o = await self.sh.run(self._git(key, f"fetch -q --depth 50 origin {repo.base}") + " && " +
                                  self._git(key, f"checkout -q -f -B {repo.base} origin/{repo.base}") + " && " +
                                  self._git(key, "clean -fdq"), 600)
        return rc == 0, o[-400:]

    def test_command(self, key: str, repo) -> str:
        d = shlex.quote(str(self.root / key))
        if key.startswith("cp-"):
            site = key.split("-")[1]
            # mesma imagem da produção, código do ramo montado por cima, sem rede, segredos falsos (como no deploy com bancada)
            return (f"docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges -v {d}:/app -w /app -e JWT_SECRET=x -e MONGO_URL=mongodb://localhost:1 "
                    f"-e DB_NAME=x -e EMERGENT_LLM_KEY=x -e STUDIES_MODEL_LIGHT=x -e STUDIES_MODEL_ANALYSIS=x "
                    f"construpilot/backend-{site}:atual sh -c {shlex.quote(repo.test_cmd)}")
        return (f"docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges -v {d}:/src -w /src aurora-sentinel-test:local sh -c "
                + shlex.quote("" + repo.test_cmd))

    async def attempt(self, iid: int, finding, key: str) -> tuple[str, str]:
        """Devolve (resultado, nota). resultado: pr | sem_patch | recusado | testes_falharam | erro"""
        if key not in self.cfg.repos():
            return "erro", "unknown repository"
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            return await self._attempt_locked(iid, finding, key)

    async def _attempt_locked(self, iid, finding, key):
        repo = self.cfg.repos()[key]
        if not self.gh:
            return "erro", "GITHUB_TOKEN em falta"
        ok, o = await self.checkout(key, repo)
        if not ok:
            return "erro", o
        d = self.root / key
        texto = f"{finding.summary}\n{finding.detail}"
        files = files_from_traceback(finding.detail, d)
        if not files:      # traceback só com bibliotecas: procurar quem define os nomes citados no erro
            files = files_from_symbols(texto, d)
        if not files:      # caso do teste de utilizador sem traceback: as rotas citadas
            files = files_from_endpoints(texto, d)
        if not files:
            return "sem_patch", "nenhum ficheiro do repositório no traceback, nos nomes do erro nem nas rotas citadas"
        lessons = "\n".join("- " + n[:400] for n in self.mem.lessons(finding.family))[:3000]
        pedidos = [a["note"] for a in self.mem.attempts(iid) if a["action"] == "correcao_martinho" and a["note"]]
        if pedidos:        # o que o Martinho disse sobre este caso pesa mais do que tudo o resto
            lessons = "O dono (Martinho) disse sobre este caso:\n" + "\n".join("- " + n[:500] for n in pedidos[-3:]) + \
                      ("\n\n" + lessons if lessons else "")
        if hints_for(texto):
            lessons = hints_for(texto) + ("\n" + lessons if lessons else "")
        falhas = [a["note"] for a in self.mem.attempts(iid) if a["action"] == "code_fix" and a["outcome"] == "ko"]
        if falhas:   # o que já falhou neste incidente (testes, política ou recusa do Claude) — não repetir
            lessons += "\n\nTentativas anteriores que NÃO resultaram (não repetir, corrige segundo estas notas):\n" + \
                       "\n".join("- " + n[:700] for n in falhas[-3:])
        diff = await self.brain.patch(finding, {f: (d / f).read_text(errors="replace") for f in files}, lessons)
        if not diff:
            return "sem_patch", "a Aurora não propôs correção segura"
        ok, why = policy.check_diff(diff)
        if not ok:
            return "recusado", why
        if not set(policy.diff_paths(diff)).issubset(files):
            return "recusado", "patch outside reviewed files"
        branch = f"sentinela/{key}-{iid}-{int(time.time())}"
        patch = d / ".sentinela.patch"
        patch.write_text(diff)
        rc, o = await self.sh.run(self._git(key, f"checkout -q -b {branch}") + " && " +
                                  self._git(key, f"apply --check {shlex.quote(str(patch))}") + " && " +
                                  self._git(key, f"apply {shlex.quote(str(patch))}"), 60)
        patch.unlink(missing_ok=True)
        if rc != 0:
            return "recusado", "o patch não se aplica: " + o[-300:]
        rc, tlog = await self.sh.run(self.test_command(key, repo), 1800)
        if rc != 0:
            await self.sh.run(self._git(key, f"checkout -q -f {repo.base}"), 30)
            return "testes_falharam", tlog[-1500:]
        msg = f"sentinela: {finding.summary[:70]}"
        rc, o = await self.sh.run(self._git(key, "add -A") + " && " +
                                  self._git(key, f"-c user.name=Sentinela -c user.email=sentinela@construpilot.pt commit -q -m {shlex.quote(msg)}") +
                                  " && " + self._git(key, f"push -q origin {branch}"), 300)
        if rc != 0:
            return "erro", "push falhou"
        lvl = policy.level_for(repo.auto_merge, True)
        body = (f"**Incidente #{iid}** ({finding.system} · {finding.family})\n\n> {finding.summary}\n\n"
                f"**Patch escrito pela Aurora** · ficheiros: {', '.join(files)}\n\n"
                f"**Testes de regressão:** verdes\n```\n[test output withheld]\n```\n\n"
                f"**Nível:** {lvl} — " + ("merge automático na janela das 22h depois de `claude-aprovado`." if lvl == "N1"
                                           else f"precisa de `claude-aprovado` **e** da fusão manual de {repo.approver}.") +
                f"\n\n<details><summary>Traceback</summary>\n\n```\n[production detail withheld]\n```\n</details>")
        pr = await self.gh.open_pr(repo.name, branch, repo.base, msg, body)
        await self.sh.run(self._git(key, f"checkout -q -f {repo.base}"), 30)
        return "pr", f"{repo.name}#{pr['number']} {pr.get('html_url', '')}"
