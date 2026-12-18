@echo off
title Aurora - exame BTP robustez (depois)
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py btp3depois AC-BTP-05
echo.
echo Terminado. Pode fechar esta janela.
