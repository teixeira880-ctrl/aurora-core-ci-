@echo off
title Aurora - lingua da resposta: 4B e 30B, depois regressao
cd /d "%~dp0"
copy /Y "C:\temp\aurora-install\novo3\orchestrator.py" "C:\temp\aurora-core\aurora_unified\orchestrator.py"
copy /Y "C:\temp\aurora-install\novo3\kb.py" "C:\temp\aurora-core\aurora_unified\kb.py"
set CORE_PRO_MODEL=
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py lg4b AC-LANG-01 AC-LANG-02 AC-LANG-03 AC-KB-03 AC-KB-ES-01 AC-KB-ES-02 AC-KB-FR-01 AC-KB-FR-02
ollama run qwen3:30b-a3b-instruct-2507-q4_K_M "Responde só: pronto" > aquecer_30b.log 2>&1
set CORE_PRO_MODEL=qwen3:30b-a3b-instruct-2507-q4_K_M
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py lg30b AC-LANG-01 AC-LANG-02 AC-LANG-03 AC-KB-03 AC-KB-ES-01 AC-KB-ES-02 AC-KB-FR-01 AC-KB-FR-02
set CORE_PRO_MODEL=
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py reg3 AC-KB-01 AC-KB-02 AC-BTP-01 AC-BTP-02 AC-BTP-03 AC-BTP-04 AC-BTP-05 AC-BTP-06 AC-BTP-07 AC-BTP-08
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B file_run.py fich18 fixtures
echo.
echo Terminado. Pode fechar esta janela.
