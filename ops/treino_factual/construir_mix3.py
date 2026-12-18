"""Mistura da ronda 3: pares da ronda 2 + pares situacionais (~70 %) + conversas gerais (~30 %).
Uso: python construir_mix3.py pares.jsonl pares_situacionais.jsonl geral.jsonl SAIDA"""
import json, random, sys, subprocess
from pathlib import Path
a, b, geral, out = sys.argv[1:5]
junto = Path(out).parent / "pares_r3.jsonl"
junto.write_text(Path(a).read_text(encoding="utf-8") + Path(b).read_text(encoding="utf-8"), encoding="utf-8")
subprocess.run([sys.executable, str(Path(__file__).with_name("construir_mix.py")), str(junto), geral, out], check=True)
