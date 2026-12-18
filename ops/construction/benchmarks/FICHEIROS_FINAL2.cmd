@echo off
title Aurora - exame completo AC-FILE-01
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B file_run.py fich8 fixtures
echo.
echo Terminado. Pode fechar esta janela.
