@echo off
title Aurora - exames com o cerebro Qwen3.8-27B na GPU alugada (tunel SSH)
cd /d "%~dp0"
set /p IP=<gpu_ip.txt
start "tunel-aurora-gpu" /min ssh -i "%USERPROFILE%\.ssh\aurora_gpu" -N -o ServerAliveInterval=30 -L 11435:127.0.0.1:11434 root@%IP%
timeout /t 8 /nobreak
set CORE_OLLAMA_URL=http://127.0.0.1:11435
set CORE_PRO_MODEL=
for /f "usebackq delims=" %%m in (`ssh -i "%USERPROFILE%\.ssh\aurora_gpu" root@%IP% "cat /root/aurora_cerebro.txt"`) do set CORE_PRO_MODEL=%%m
if not "%~1"=="" set CORE_PRO_MODEL=%~1
if not defined CORE_PRO_MODEL (echo O cerebro ainda nao foi instalado: corra primeiro INSTALAR_GPU.cmd & pause & exit /b 1)
echo Cerebro em ensaio: %CORE_PRO_MODEL%
cd /d C:\temp\aurora-install\diag
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B btp_run.py gpu-%CORE_PRO_MODEL::=-% AC-LANG-04 AC-LANG-01 AC-LANG-02 AC-LANG-03 AC-KB-01 AC-KB-02 AC-KB-03 AC-KB-ES-01 AC-KB-ES-02 AC-KB-FR-01 AC-KB-FR-02 AC-BTP-05 AC-BTP-06
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B diag_run.py gpu-%CORE_PRO_MODEL::=-%-exp AC-EXP-08,AC-EXP-09 knowledge_v9.jsonl
set CORE_OLLAMA_URL=
set CORE_PRO_MODEL=
taskkill /FI "WINDOWTITLE eq tunel-aurora-gpu*" /T /F
echo.
echo Terminado. Pode fechar esta janela. NAO SE ESQUECA de apagar a maquina na consola Scaleway (paga-se por minuto).
pause
