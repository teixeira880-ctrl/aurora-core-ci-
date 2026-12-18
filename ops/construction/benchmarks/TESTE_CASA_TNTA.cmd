@echo off
title Aurora - teste real casa_tnta.rvt
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B aps_run.py apscasa1 fixtures\casa_tnta.rvt
echo.
echo Terminado. Pode fechar esta janela.
