@echo off
title Aurora - confirmacao AC-BTP-08 e todas as regressoes
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py btp5conf AC-BTP-08 AC-BTP-01 AC-BTP-02 AC-BTP-03 AC-BTP-04 AC-BTP-05 AC-BTP-06 AC-BTP-07
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B file_run.py fich15 fixtures
echo.
echo Terminado. Pode fechar esta janela.
