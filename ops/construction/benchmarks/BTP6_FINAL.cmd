@echo off
title Aurora - verificacao final BTP e ficheiros
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py btp6final AC-BTP-01 AC-BTP-02 AC-BTP-03 AC-BTP-04 AC-BTP-05 AC-BTP-06 AC-BTP-07 AC-BTP-08
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B file_run.py fich16 fixtures
echo.
echo Terminado. Pode fechar esta janela.
