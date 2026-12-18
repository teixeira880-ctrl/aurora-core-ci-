@echo off
title Aurora - exame BTP varias mensagens (antes)
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py btp2antes AC-BTP-03 AC-BTP-04
echo.
echo Terminado. Pode fechar esta janela.
