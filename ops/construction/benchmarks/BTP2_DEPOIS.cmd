@echo off
title Aurora - exame BTP varias mensagens (depois)
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py btp2depois AC-BTP-03
echo.
echo Terminado. Pode fechar esta janela.
