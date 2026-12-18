@echo off
title Aurora - instalar na maquina GPU da Scaleway (acesso pelo telemovel sem o PC)
cd /d "%~dp0"
set /p IP=<..\gpu\gpu_ip.txt
echo A preparar os dados (memoria validada, chaves dos aparelhos, base de leis)...
tar -czf aurora-dados.tgz -C C:\temp\aurora-run\data keys.json revoked.json memory kb/index.json kb/raw
echo A enviar para %IP%...
scp -i "%USERPROFILE%\.ssh\aurora_gpu" -o StrictHostKeyChecking=accept-new aurora-core.tgz aurora-dados.tgz aurora_nuvem.sh autooff.py root@%IP%:/root/ > nuvem_instalar.log 2>&1
ssh -i "%USERPROFILE%\.ssh\aurora_gpu" -o StrictHostKeyChecking=accept-new root@%IP% "bash /root/aurora_nuvem.sh" >> nuvem_instalar.log 2>&1
del aurora-dados.tgz
type nuvem_instalar.log
echo.
echo Terminado. Pode fechar esta janela.
