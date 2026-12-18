@echo off
title Aurora - confirmacao BTP 2 e regressoes
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py btp2conf AC-BTP-04 AC-BTP-01 AC-BTP-02
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B file_run.py fich12 fixtures
echo.
echo Terminado. Pode fechar esta janela.
