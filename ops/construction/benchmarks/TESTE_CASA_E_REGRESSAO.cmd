@echo off
title Aurora - casa_tnta e regressao
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B aps_run.py apscasa2 fixtures\casa_tnta.rvt
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B file_run.py fich9 fixtures
echo.
echo Terminado. Pode fechar esta janela.
