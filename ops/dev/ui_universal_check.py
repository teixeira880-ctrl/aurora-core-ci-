"""DEV: start the disposable real stack (ops/e2e_conversations_real.stack) and run ui_universal_check.mjs against it.
  python -B ops/dev/ui_universal_check.py <out_dir>"""
import os, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from e2e_conversations_real import stack
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
with stack() as (g, ka, kb, _):
    env = dict(os.environ, AURORA_BASE=g + "/v1", AURORA_KEY=ka, OUT=str(out))
    sys.exit(subprocess.run(["node", str(Path(__file__).with_name("ui_universal_check.mjs"))], env=env).returncode)
