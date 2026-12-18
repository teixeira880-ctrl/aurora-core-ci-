@echo off
title Aurora - reexame F10 imagem
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B file_run.py fich5 fixtures F10
echo.
echo Terminado. Pode fechar esta janela.
