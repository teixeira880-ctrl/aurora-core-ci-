@echo off
title Aurora (30B) - regras para pedidos que nao sao calculo: antes, instalar, depois, regressao
cd /d "%~dp0"
ollama run qwen3:30b-a3b-instruct-2507-q4_K_M "Responde só: pronto" > aquecer_30b.log 2>&1
set CORE_PRO_MODEL=qwen3:30b-a3b-instruct-2507-q4_K_M
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py rgantes AC-LANG-04
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B diag_run.py rgantesexp AC-EXP-08,AC-EXP-09 knowledge_v9.jsonl
copy /Y "C:\temp\aurora-install\novo4\orchestrator.py" "C:\temp\aurora-core\aurora_unified\orchestrator.py"
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py rgdepois AC-LANG-04 AC-LANG-01 AC-LANG-02 AC-LANG-03 AC-KB-01 AC-KB-02 AC-KB-03 AC-KB-ES-01 AC-KB-ES-02 AC-KB-FR-01 AC-KB-FR-02
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B diag_run.py rgdepoisexp AC-EXP-08,AC-EXP-09 knowledge_v9.jsonl
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py rgreg AC-BTP-01 AC-BTP-02 AC-BTP-03 AC-BTP-04 AC-BTP-05 AC-BTP-06 AC-BTP-07 AC-BTP-08
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B file_run.py fich19 fixtures
set CORE_PRO_MODEL=
echo.
echo Terminado. Pode fechar esta janela.
