@echo off
title Aurora - linguas e paises: antes, instalar, depois, regressao
cd /d "%~dp0"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py langantes AC-LANG-01 AC-LANG-02 AC-KB-03 AC-KB-ES-01 AC-KB-ES-02 AC-KB-FR-01 AC-KB-FR-02
copy /Y "C:\temp\aurora-install\novo\kb.py" "C:\temp\aurora-core\aurora_unified\kb.py"
copy /Y "C:\temp\aurora-install\novo\orchestrator.py" "C:\temp\aurora-core\aurora_unified\orchestrator.py"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B kb_build.py > kb_build2.log 2>&1
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py langdepois AC-LANG-01 AC-LANG-02 AC-KB-03 AC-KB-ES-01 AC-KB-ES-02 AC-KB-FR-01 AC-KB-FR-02
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py lang_reg AC-KB-01 AC-KB-02 AC-BTP-01 AC-BTP-02 AC-BTP-03 AC-BTP-04 AC-BTP-05 AC-BTP-06 AC-BTP-07 AC-BTP-08
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B file_run.py fich17 fixtures
echo.
echo Terminado. Pode fechar esta janela.
