@echo off
title Aurora - teste do Qwen3.8-27B contra o 30B (mesmo exame do novo6)
cd /d "%~dp0"
set LOG=%~dp0modelo_q38.log
echo == inicio %DATE% %TIME% > "%LOG%"
copy /Y "C:\temp\aurora-install\novo6\orchestrator.py" "C:\temp\aurora-core\aurora_unified\orchestrator.py" >> "%LOG%"
copy /Y "C:\temp\aurora-install\novo6\kb.py" "C:\temp\aurora-core\aurora_unified\kb.py" >> "%LOG%"
set /p IP=<..\gpu\gpu_ip.txt
scp -i "%USERPROFILE%\.ssh\aurora_gpu" -o ConnectTimeout=20 q38_prep.sh root@%IP%:/root/q38_prep.sh >> "%LOG%" 2>&1
ssh -i "%USERPROFILE%\.ssh\aurora_gpu" -o ConnectTimeout=20 root@%IP% "bash /root/q38_prep.sh" >> "%LOG%" 2>&1
findstr /C:"PREP OK" "%LOG%" >nul || (echo GPU desligada ou pull falhou >> "%LOG%" & echo FIM > modelo_q38.fim & exit /b 1)
start "tunel-aurora-gpu" /min ssh -i "%USERPROFILE%\.ssh\aurora_gpu" -N -o ServerAliveInterval=30 -L 11435:127.0.0.1:11434 root@%IP%
timeout /t 8 /nobreak >nul
set CORE_OLLAMA_URL=http://127.0.0.1:11435
set CORE_PRO_MODEL=qwen3.8:27b
cd /d C:\temp\aurora-install\diag
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py gpuq38 AC-LANG-04 AC-LANG-01 AC-LANG-02 AC-LANG-03 AC-KB-01 AC-KB-02 AC-KB-03 AC-KB-ES-01 AC-KB-ES-02 AC-KB-FR-01 AC-KB-FR-02 AC-BTP-01 AC-BTP-02 AC-BTP-03 AC-BTP-04 AC-BTP-05 AC-BTP-06 AC-BTP-07 AC-BTP-08 >> "%LOG%" 2>&1
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B file_run.py fichq38 fixtures >> "%LOG%" 2>&1
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B diag_run.py gpuq38exp AC-EXP-08,AC-EXP-09 knowledge_v9.jsonl >> "%LOG%" 2>&1
set CORE_OLLAMA_URL=
set CORE_PRO_MODEL=
taskkill /FI "WINDOWTITLE eq tunel-aurora-gpu*" /T /F >nul
echo == fim %DATE% %TIME% >> "%LOG%"
echo FIM > C:\temp\aurora-install\nuvem\modelo_q38.fim
