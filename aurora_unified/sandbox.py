"""Sandbox de código da Aurora (Python 3): bubblewrap sem rede, sistema só de leitura, pasta de trabalho temporária,
utilizador nobody, limites de CPU/memória/processos/ficheiros. Bibliotecas: numpy, sympy, pandas, scipy, matplotlib.
Usado por POST /v1/aurora/code (separador Code da app) e pelas contas com código do orquestrador."""
import base64, os, shutil, subprocess, tempfile, time
VENV = "/opt/aurora-sandbox/venv"
LIM_S, LIM_MEM = 30, 2 * 1024 ** 3
MAX_OUT, MAX_FICH = 20000, 2_000_000


def _cmd(work, tempo):
    ro = []
    for p in ("/usr", "/lib", "/lib64", "/bin", "/sbin", "/etc/alternatives", "/etc/ssl", "/etc/fonts", VENV):
        if os.path.exists(p): ro += ["--ro-bind", p, p]
    return (["prlimit", "--cpu=%d" % tempo, "--as=%d" % LIM_MEM, "--nproc=256", "--fsize=%d" % (50 * 1024 ** 2), "--nofile=256", "--",
             "bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL", "--uid", "65534", "--gid", "65534",
             *ro, "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--bind", work, "/work", "--chdir", "/work",
             "--setenv", "HOME", "/work", "--setenv", "MPLBACKEND", "Agg", "--setenv", "MPLCONFIGDIR", "/tmp", "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
             "--setenv", "OPENBLAS_NUM_THREADS", "4", "--setenv", "OMP_NUM_THREADS", "4",
             VENV + "/bin/python", "-I", "/work/programa.py"])


def correr(codigo, tempo=LIM_S, stdin=""):
    tempo = max(1, min(int(tempo or LIM_S), 120))
    work = tempfile.mkdtemp(prefix="aurora-sbx-"); os.chmod(work, 0o777)
    try:
        with open(os.path.join(work, "programa.py"), "w", encoding="utf-8") as f: f.write(codigo)
        os.chmod(os.path.join(work, "programa.py"), 0o644)
        t0 = time.monotonic()
        try:
            r = subprocess.run(_cmd(work, tempo), input=(stdin or "").encode(), capture_output=True, timeout=tempo + 10)
            code, out, err = r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired as e:
            code, out, err = -9, e.stdout or b"", (e.stderr or b"") + ("\n[parado: passou de %d s]" % tempo).encode()
        ms = int((time.monotonic() - t0) * 1000)
        fich = []
        for nome in sorted(os.listdir(work))[:20]:
            p = os.path.join(work, nome)
            if nome == "programa.py" or not os.path.isfile(p) or os.path.islink(p): continue
            tam = os.path.getsize(p)
            fich.append({"name": nome, "bytes": tam, **({"base64": base64.b64encode(open(p, "rb").read()).decode()} if tam <= MAX_FICH else {})})
        dec = lambda b: b.decode("utf-8", "replace")[-MAX_OUT:]
        return {"exit_code": code, "stdout": dec(out), "stderr": dec(err), "ms": ms, "files": fich, "timed_out": code == -9}
    finally:
        shutil.rmtree(work, ignore_errors=True)
