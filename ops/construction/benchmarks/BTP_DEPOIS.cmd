@echo off
title Aurora - exame Assistente BTP (depois)
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py btpdepois AC-BTP-01
echo.
echo Terminado. Pode fechar esta janela.
