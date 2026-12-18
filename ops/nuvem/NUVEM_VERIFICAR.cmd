@echo off
title Aurora - verificar a Aurora na nuvem
cd /d "%~dp0"
set /p IP=<..\gpu\gpu_ip.txt
ssh -i "%USERPROFILE%\.ssh\aurora_gpu" root@%IP% "systemctl is-active aurora-core aurora-worker aurora-gateway caddy ollama; curl -s -o /dev/null -w 'core live %%{http_code}\n' http://127.0.0.1:8781/live; tail -25 /var/log/aurora/core.out; tail -15 /var/log/aurora/gateway.out; cat /etc/aurora/host" > nuvem_verificar.log 2>&1
set /p HOST=<nul
for /f %%h in ('ssh -i "%USERPROFILE%\.ssh\aurora_gpu" root@%IP% "cat /etc/aurora/host"') do set HOST=%%h
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B nuvem_teste.py %HOST% >> nuvem_verificar.log 2>&1
type nuvem_verificar.log
echo.
echo Terminado. Pode fechar esta janela.
