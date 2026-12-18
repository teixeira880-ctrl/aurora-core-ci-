@echo off
title Aurora - treinar a Aurora-27B na GPU alugada
cd /d "%~dp0"
set /p IP=<gpu_ip.txt
set K=-i "%USERPROFILE%\.ssh\aurora_gpu"
echo A enviar os scripts de treino e os dados proprios...
ssh %K% root@%IP% "mkdir -p /root/treino_aurora27b/dados_proprios /root/construction"
scp %K% ..\treino_aurora27b\*.py ..\treino_aurora27b\*.sh ..\treino_aurora27b\fontes.json root@%IP%:/root/treino_aurora27b/
scp %K% ..\construction\knowledge_v9.jsonl root@%IP%:/root/construction/
scp %K% ..\construction\btp_gen\teste.jsonl ..\construction\btp_gen\validacao.jsonl root@%IP%:/root/treino_aurora27b/
if exist ..\treino_aurora27b\dados_proprios\*.jsonl scp %K% ..\treino_aurora27b\dados_proprios\*.jsonl root@%IP%:/root/treino_aurora27b/dados_proprios/
ssh %K% root@%IP% "cd /root/treino_aurora27b && sed -i 's#\.\./construction/#/root/construction/#' fontes.json && nohup bash treinar_gpu.sh >/dev/null 2>&1 &"
echo.
echo O treino arrancou na GPU (varias horas). Para ver o progresso, deixe esta janela aberta (Ctrl+C sai sem parar o treino).
ssh %K% root@%IP% "sleep 5; tail -f /root/aurora27b/treino.log"
pause
