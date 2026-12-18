@echo off
title Aurora - teste real RVT instalacoes
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B aps_run.py apsrme1 fixtures\rmebasicsampleproject.rvt mep
echo.
echo Terminado. Pode fechar esta janela.
