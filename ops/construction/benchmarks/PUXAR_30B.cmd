@echo off
title Aurora - descarregar modelo qwen3:30b-a3b-instruct-2507-q4_K_M (19 GB)
cd /d "%~dp0"
ollama pull qwen3:30b-a3b-instruct-2507-q4_K_M > puxar_30b.log 2>&1
ollama list >> puxar_30b.log 2>&1
type puxar_30b.log
echo.
echo Terminado. Pode fechar esta janela.
