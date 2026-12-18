@echo off
title Aurora - exame Assistente BTP (antes)
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py btpantes AC-BTP-01 AC-BTP-02
echo.
echo Terminado. Pode fechar esta janela.
