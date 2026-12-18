@echo off
title Aurora - confirmacao BTP 3 e regressoes
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py btp3conf AC-BTP-06 AC-BTP-01 AC-BTP-02 AC-BTP-03 AC-BTP-04
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B file_run.py fich13 fixtures
echo.
echo Terminado. Pode fechar esta janela.
