@echo off
title Aurora - chave SSH para a GPU alugada
if not exist "%USERPROFILE%\.ssh\aurora_gpu" ssh-keygen -t ed25519 -N "" -C aurora-gpu -f "%USERPROFILE%\.ssh\aurora_gpu"
echo.
echo Copie a linha seguinte (chave PUBLICA, pode ser partilhada) para a consola Scaleway, em "SSH keys":
echo.
type "%USERPROFILE%\.ssh\aurora_gpu.pub"
echo.
type "%USERPROFILE%\.ssh\aurora_gpu.pub" | clip
copy /Y "%USERPROFILE%\.ssh\aurora_gpu.pub" "%~dp0aurora_gpu.pub" >nul
echo (ja ficou copiada para a area de transferencia)
timeout /t 5 >nul
