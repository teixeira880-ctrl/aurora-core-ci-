@echo off
title Aurora - confirmacao AC-BTP-07 e regressoes
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py btp4conf AC-BTP-07 AC-BTP-01 AC-BTP-02 AC-BTP-03 AC-BTP-04 AC-BTP-05
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B file_run.py fich14 fixtures
echo.
echo Terminado. Pode fechar esta janela.
