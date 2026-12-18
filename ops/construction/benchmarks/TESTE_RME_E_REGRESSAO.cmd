@echo off
title Aurora - instalacoes e regressao
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B aps_run.py apsrme2 fixtures\rmebasicsampleproject.rvt mep
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B file_run.py fich10 fixtures
echo.
echo Terminado. Pode fechar esta janela.
