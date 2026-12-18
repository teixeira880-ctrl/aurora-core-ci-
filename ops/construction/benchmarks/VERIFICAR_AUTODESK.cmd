@echo off
title Aurora - verificar Autodesk APS
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B aps_setup.py --ficheiro
echo.
echo Terminado. Pode fechar esta janela.
pause
