@echo off
title Aurora - reexame F06 F10
cd /d "%~dp0"
ollama list > ollama_modelos.log 2>&1
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B file_run.py fich4 fixtures F06,F10
echo.
echo Terminado. Pode fechar esta janela.
