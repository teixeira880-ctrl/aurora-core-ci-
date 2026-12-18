@echo off
title Aurora - AMALIA vs aurora-4b-r3 na GPU (nao mexe na producao)
cd /d "%~dp0..\gpu"
set /p IP=<gpu_ip.txt
scp -i "%USERPROFILE%\.ssh\aurora_gpu" -r "%~dp0..\amalia" "%~dp0..\fase0" root@%IP%:/root/
ssh -i "%USERPROFILE%\.ssh\aurora_gpu" root@%IP% "bash /root/amalia/instalar_e_comparar.sh; tail -15 /root/amalia.log"
scp -i "%USERPROFILE%\.ssh\aurora_gpu" root@%IP%:/root/amalia_resultado.json "%~dp0amalia_resultado.json"
pause
