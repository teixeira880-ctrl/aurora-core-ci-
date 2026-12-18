#!/bin/bash
# Creates a FRESH temporary live repo with `release init` done, for channels_test / versions_ui_test (Linux test helper). Usage: make_live_repo.sh /tmp/live3
set -e; L=${1:-/tmp/live3}; SRC="$(cd "$(dirname "$0")/../.." && pwd)"
rm -rf "$L"; mkdir -p "$L"
tar -C "$SRC" --exclude=.git --exclude=__pycache__ --exclude=data --exclude=logs --exclude='.venv*' --exclude=backups --exclude=models --exclude=dev -h -cf - . | tar -C "$L" -xf -
cd "$L"; git init -q -b main; git config user.email t@t; git config user.name t
printf '__pycache__/\n*.pyc\naurora_unified/data/\naurora_unified/logs/\ndev/\n' > .gitignore
git add -A >/dev/null 2>&1; git commit -qm baseline
AUA_LIVE_ROOT="$L" AUA_DATA="$L/aurora_unified/data" python3 aurora_unified/control.py release init >/dev/null
echo "repo novo pronto em $L"
