"""Container test of STABLE/DEVELOPMENT flow on a TEMPORARY git repo (SIMULATED env: stub Ollama, no Windows).
Usage: AUA_LIVE_ROOT=/tmp/live python3 channels_test.py   (live tree must have `release init` done, DEV stack optional)"""
import os, sys, json, subprocess, time, shutil
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import channels as c
ok = fail = 0
def T(n, cond, info=""):
    global ok, fail
    if cond: ok += 1
    else: fail += 1; print("FAIL", n, info)
def raises(fn, *a, **k):
    try: fn(*a, **k); return None
    except c.ChannelError as e: return str(e)
R = c.ROOT; D = c.DEV
if (D / "NOVO_MOTOR.txt").exists() or (D / "OUTRO.txt").exists() or "stable-0002" in c.tags("stable-*"):
    print("channels_test não é idempotente: precisa de um repositório novo (bash aurora_unified/tests/make_live_repo.sh /tmp/live3)"); sys.exit(2)
stub = [sys.executable, "-c", "import sys;sys.exit(0)"]
T("stable tag existe", "stable-0001" in c.tags("stable-*"))
T("DEV isolado: dados dentro de dev/", str(c._dev_env()["AUA_DATA"]).startswith(str(D)))
T("DEV não usa portas de STABLE", not set(c.DEV_PORTS.values()) & set(c.STABLE_PORTS.values()))
# 1) uncommitted change -> checkpoint -> restore keeps previous state
(D / "NOVO_MOTOR.txt").write_text("motor experimental\n")
cp1 = c.checkpoint("motor experimental"); T("checkpoint criado e commit feito", cp1["committed"] and cp1["tag"].startswith("dev-cp-"))

(D / "NOVO_MOTOR.txt").write_text("alterado\n"); cp2 = c.checkpoint("segunda versão")
r = c.restore_checkpoint(cp1["tag"]); T("restore volta ao checkpoint 1", (D / "NOVO_MOTOR.txt").read_text() == "motor experimental\n")
T("restore guardou o estado anterior", r["previous_state_saved_as"].startswith("dev-cp-"))
c.restore_checkpoint(cp2["tag"]); T("estado anterior recuperável", (D / "NOVO_MOTOR.txt").read_text() == "alterado\n")
T("checkpoint desconhecido recusado", bool(raises(c.restore_checkpoint, "dev-cp-xx")))
# 2) STABLE untouched by dev work
T("STABLE não tem o ficheiro de DEV", not (R / "NOVO_MOTOR.txt").exists())
# 3) gates
h = c.head(D)
T("aprovar sem regressão recusado", bool(raises(c.approve, h)))
T("promover sem aprovação recusado", bool(raises(c.promote, h[:12])))
# 4) breaking change is caught by contract gate: remove a route from DEV app.py
app = D / "aurora_unified" / "app.py"; orig = app.read_text()
import re
m = re.search(r'\n(\s*)\("GET", "/v1/models"[^\n]*\n', orig)
bad = orig.replace('"/v1/models"', '"/v1/modelos"', 1) if '"/v1/models"' in orig else None
T("(pré) rota /v1/models encontrada em app.py", bad is not None)
if bad:
    app.write_text(bad); c.checkpoint("quebra intencional"); diff, *_ = c.contract_diff(D)
    T("contrato deteta rota removida", any("/v1/models" in x for x in diff), diff[:3])
    app.write_text(orig); c.checkpoint("reparada")
T("contrato limpo depois de reparar", not c.contract_diff(D)[0])
# 5) full regression, approve, promote, activate (stub restart), rollback
c.dev_stop(); c.dev_start(); h = c.head(D)
rep = c.run_regression(); T("regressão passa", rep["passed"], [x for x in rep["results"] if not x["ok"]])
T("aprovar exige HEAD limpo e regressão", bool(c.approve(by="teste", note="ok")))
T("confirmação errada recusada", bool(raises(c.promote, "xxxx")))
# drift in STABLE blocks promotion
(R / "VERSION").write_text("alterado direto\n"); T("drift em STABLE bloqueia promoção", "diretas" in (raises(c.promote, h[:12]) or ""), "")
subprocess.run(["git", "checkout", "VERSION"], cwd=R, check=True)
pend = c.promote(h[:12]); T("promoção preparada + backup verificado", os.path.exists(pend["backup"] + "/manifest.json"))
before = c.head(); keys_before = (R / "aurora_unified/data/keys.json").read_text() if (R / "aurora_unified/data/keys.json").exists() else None
T("activar com tag errada recusado", bool(raises(c.activate, "stable-9999")))
cfgp = R / "ops" / "aurora.config.json"; cfgp.parent.mkdir(exist_ok=True)
# STABLE restart command is a stub (SIMULATED: does not restart anything)
orig_restart = c._restart; c._restart = lambda cfg: (True, "stub"); c._stable_smoke = lambda: True
res = c.activate(pend["tag"]); T("activação ok", res["activated"], res)
T("STABLE avançou para o commit de DEV (ff-only)", c.head() == h and (R / "NOVO_MOTOR.txt").exists())
T("nova tag stable-0002", "stable-0002" in c.tags("stable-*"))
T("chaves de clientes intactas", keys_before is None or (R / "aurora_unified/data/keys.json").read_text() == keys_before)
T("contrato regenerado", bool(c._read(c.CONTRACT, None)))
# failed health after activation -> automatic rollback
(D / "OUTRO.txt").write_text("x"); c.checkpoint("outra alteração"); c.dev_stop(); c.dev_start(); c.run_regression(); c.approve(by="teste")
h2 = c.head(D); p2 = c.promote(h2[:12]); c._stable_smoke = lambda: False
res = c.activate(p2["tag"]); T("falha de saúde -> rollback automático", res["activated"] is False and c.head() == h, res)
T("OUTRO.txt não ficou em STABLE", not (R / "OUTRO.txt").exists())
# manual rollback
c._stable_smoke = lambda: True; rb = c.rollback("stable-0001", restart=False); T("rollback manual para stable-0001", not (R / "NOVO_MOTOR.txt").exists())
T("rollback fez backup antes", os.path.exists(rb["backup"] + "/manifest.json"))
# history
acts = [x["action"] for x in c.history(200)]
for a in ("init-stable", "checkpoint", "dev-restore", "regression", "approve", "promote-prepared", "activate", "activate-failed", "rollback"): T("histórico regista " + a, a in acts)
# channel guard: development refused with stable data
p = subprocess.run([sys.executable, "-c", "import aua_defs"], cwd=str(D / "aurora_unified"), env={**os.environ, "AUA_CHANNEL": "development", "AUA_DEV_ROOT": str(D), "AUA_DATA": str(R / "aurora_unified/data")}, capture_output=True, text=True)
T("canal development recusa dados de STABLE", p.returncode != 0 and "refused" in (p.stderr + p.stdout))
print("channels_test: %d ok, %d falhas" % (ok, fail)); sys.exit(1 if fail else 0)
