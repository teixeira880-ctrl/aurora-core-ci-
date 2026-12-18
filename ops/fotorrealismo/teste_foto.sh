#!/bin/bash
cd /opt/aurora/core/aurora_unified && set -a && . /etc/aurora/aurora.env && set +a
/opt/aurora/venv/bin/python3 /root/teste_foto.py 2>&1 | tail -8
ls /opt/aurora-img/modelos/ 2>/dev/null; nvidia-smi --query-gpu=memory.used --format=csv,noheader
cd /root && tar czf foto_teste.tgz foto_*.jpg
