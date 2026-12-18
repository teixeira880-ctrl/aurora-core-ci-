@echo off
title Aurora - ligar ao espaco Tigris
cd /d "%~dp0"
set S=C:\temp\aurora-run\secrets
if exist "%S%\tigris.env" goto testar
if not exist "%S%\TIGRIS_PREENCHER.txt" (
  echo TIGRIS_ACCESS_KEY_ID=> "%S%\TIGRIS_PREENCHER.txt"
  echo TIGRIS_SECRET_ACCESS_KEY=>> "%S%\TIGRIS_PREENCHER.txt"
  echo TIGRIS_BUCKET=aurora-conhecimento>> "%S%\TIGRIS_PREENCHER.txt"
)
echo Cole a chave e o segredo a seguir ao sinal = , grave (Ctrl+S) e feche o Bloco de Notas.
start /wait notepad "%S%\TIGRIS_PREENCHER.txt"
:testar
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B tigris_setup.py > tigris_setup.log 2>&1
type tigris_setup.log
echo.
echo Terminado. Pode fechar esta janela.
pause
