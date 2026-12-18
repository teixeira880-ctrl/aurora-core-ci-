@echo off
title Aurora - chave da API Scaleway para o desligar automatico
cd /d "%~dp0"
set /p IP=<..\gpu\gpu_ip.txt
echo Cole a chave SECRETA da API Scaleway (Secret key, so com acesso a Instances) e carregue Enter.
echo Nada aparece no ecra enquanto escreve. A chave vai so para a maquina da Aurora (/etc/aurora/scw.key).
powershell -NoProfile -Command "$s=Read-Host -AsSecureString; $p=[Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)); [IO.File]::WriteAllText('%TEMP%\aurora_scw.tmp', $p.Trim())"
type "%TEMP%\aurora_scw.tmp" | ssh -i "%USERPROFILE%\.ssh\aurora_gpu" root@%IP% "umask 077; cat > /etc/aurora/scw.key; test -s /etc/aurora/scw.key && echo CHAVE_GUARDADA"
del /q "%TEMP%\aurora_scw.tmp"
echo.
pause
