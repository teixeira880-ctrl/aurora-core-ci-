@echo off
title Aurora - preparar a GPU alugada
cd /d "%~dp0"
if not exist gpu_ip.txt (echo Falta o ficheiro gpu_ip.txt com o endereco IP da maquina & pause & exit /b 1)
set /p IP=<gpu_ip.txt
ssh -i "%USERPROFILE%\.ssh\aurora_gpu" -o StrictHostKeyChecking=accept-new root@%IP% "bash -s" < instalar_gpu.sh > instalar_gpu.log 2>&1
type instalar_gpu.log
echo.
echo Terminado. Pode fechar esta janela.
pause
