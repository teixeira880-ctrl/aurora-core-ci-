#!/bin/bash
cd /opt/aurora/core/aurora_unified && set -a && . /etc/aurora/aurora.env && set +a
/opt/aurora/venv/bin/python3 /root/teste_code2.py 2>&1 | tail -5
echo "modelos: $(grep -E '^CORE_(PRO|FAST|THINK)_MODEL' /etc/aurora/aurora.env | tr '\n' ' ')"
