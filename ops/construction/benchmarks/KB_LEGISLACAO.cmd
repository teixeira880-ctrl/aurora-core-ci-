@echo off
title Aurora - base de legislacao (antes / construir / depois)
cd /d "%~dp0"
set PY="C:\temp\aurora-core\.venv\Scripts\python.exe"
if exist "C:\temp\aurora-run\data\kb\index.json" del "C:\temp\aurora-run\data\kb\index.json"
if not exist diagkbantes.log %PY% -B btp_run.py kbantes AC-KB-01 AC-KB-02
%PY% -B kb_build.py > kb_build.log 2>&1
type kb_build.log
if not exist "C:\temp\aurora-run\data\kb\index.json" goto fim
%PY% -B btp_run.py kbdepois AC-KB-01 AC-KB-02
%PY% -B btp_run.py btp7 AC-BTP-01 AC-BTP-02 AC-BTP-03 AC-BTP-04 AC-BTP-05 AC-BTP-06 AC-BTP-07 AC-BTP-08
%PY% -B file_run.py fich16 fixtures
:fim
echo.
echo Terminado. Pode fechar esta janela.
