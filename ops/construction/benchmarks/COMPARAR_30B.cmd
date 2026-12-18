@echo off
title Aurora - comparar modelo 4B com 30B-A3B (mesmo codigo, mesmos exames)
cd /d "%~dp0"
copy /Y "C:\temp\aurora-install\novo2\btp_mode.py" "C:\temp\aurora-core\aurora_unified\btp_mode.py"
copy /Y "C:\temp\aurora-install\novo2\orchestrator.py" "C:\temp\aurora-core\aurora_unified\orchestrator.py"
copy /Y "C:\temp\aurora-install\novo2\main.py" "C:\temp\aurora-core\server\main.py"
set CORE_PRO_MODEL=
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py m4b AC-LANG-01 AC-LANG-02 AC-LANG-03 AC-KB-01 AC-KB-02 AC-KB-03 AC-KB-ES-01 AC-KB-ES-02 AC-KB-FR-01 AC-KB-FR-02 AC-BTP-05 AC-BTP-06
ollama run qwen3:30b-a3b-instruct-2507-q4_K_M "Responde só: pronto" > aquecer_30b.log 2>&1
set CORE_PRO_MODEL=qwen3:30b-a3b-instruct-2507-q4_K_M
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py m30b AC-LANG-01 AC-LANG-02 AC-LANG-03 AC-KB-01 AC-KB-02 AC-KB-03 AC-KB-ES-01 AC-KB-ES-02 AC-KB-FR-01 AC-KB-FR-02 AC-BTP-05 AC-BTP-06
set CORE_PRO_MODEL=
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py reg2 AC-BTP-01 AC-BTP-02 AC-BTP-03 AC-BTP-04 AC-BTP-07 AC-BTP-08
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B file_run.py fich17 fixtures
echo.
echo Terminado. Pode fechar esta janela.
