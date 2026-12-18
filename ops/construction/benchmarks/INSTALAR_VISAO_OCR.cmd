@echo off
title Aurora - instalar visao e OCR
cd /d "%~dp0"
echo inicio %date% %time% > instalar_visao.log
echo A descarregar o modelo de visao (cerca de 3 GB)...
ollama pull qwen3-vl:4b-instruct-q4_K_M
echo pull_exit=%errorlevel% >> instalar_visao.log
echo A instalar o Tesseract OCR...
winget install -e --id UB-Mannheim.TesseractOCR --accept-package-agreements --accept-source-agreements >> instalar_visao.log 2>&1
echo winget_exit=%errorlevel% >> instalar_visao.log
if exist "C:\Program Files\Tesseract-OCR\tesseract.exe" ("C:\Program Files\Tesseract-OCR\tesseract.exe" --version >> instalar_visao.log 2>&1) else (echo tesseract_nao_encontrado >> instalar_visao.log)
ollama list >> instalar_visao.log 2>&1
echo fim %date% %time% >> instalar_visao.log
"C:\temp\aurora-core\.venv\Scripts\python.exe" -B file_run.py fich6 fixtures F10
echo.
echo Terminado. Pode fechar esta janela.
