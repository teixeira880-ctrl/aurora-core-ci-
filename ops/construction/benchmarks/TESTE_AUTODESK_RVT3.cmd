@echo off
title Aurora - teste real Autodesk RVT
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B aps_run.py apsrvt3 fixtures\racbasicsampleproject.rvt
echo.
echo Terminado. Pode fechar esta janela.
