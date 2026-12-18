@echo off
title Aurora - exame BTP robustez (antes)
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py btp3antes AC-BTP-05 AC-BTP-06
echo.
echo Terminado. Pode fechar esta janela.
