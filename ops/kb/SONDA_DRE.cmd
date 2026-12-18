@echo off
title Aurora - sonda Diario da Republica
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B sonda_dre.py > sonda_dre.log 2>&1
echo Terminado. Pode fechar esta janela.
