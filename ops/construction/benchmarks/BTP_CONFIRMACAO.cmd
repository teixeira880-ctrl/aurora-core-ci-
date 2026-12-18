@echo off
title Aurora - confirmacao BTP e regressao
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py btpconf AC-BTP-02
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B file_run.py fich11 fixtures
echo.
echo Terminado. Pode fechar esta janela.
