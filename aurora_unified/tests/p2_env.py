"""Shared, disposable environment for the phase-2 regression tests (test_p2_*.py). Import it BEFORE any gateway module.
Sets AUA_DATA/AUA_LOGS to a temporary directory so no real key store, ledger or log is touched. No network, no model."""
import atexit, os, shutil, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
UNIFIED = HERE.parent
if "AUA_P2_TMP" not in os.environ:
    _tmp = tempfile.mkdtemp(prefix="aurora-p2-")
    os.environ.update(AUA_P2_TMP=_tmp, AUA_DATA=os.path.join(_tmp, "data"), AUA_LOGS=os.path.join(_tmp, "logs"),
                      AUA_CORE_URL="http://127.0.0.1:9", AUA_WORKER_URL="http://127.0.0.1:9", AUA_CHANNEL="stable")
    for k in ("AUA_CLIENT_IP_HEADER", "AUA_TRUSTED_PROXIES", "AUA_FAIL_PER_CLIENT", "AUA_FAIL_PER_KEY", "AUA_FAIL_GLOBAL", "AUA_CALC_LIMITS"):
        os.environ.pop(k, None)
    os.makedirs(os.environ["AUA_DATA"], exist_ok=True)
    atexit.register(shutil.rmtree, _tmp, True)
if str(UNIFIED) not in sys.path: sys.path.insert(0, str(UNIFIED))
