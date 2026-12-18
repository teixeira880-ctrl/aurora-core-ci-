@echo off
title Aurora - ver memoria e placa grafica do PC
cd /d "%~dp0"
(
echo === MEMORIA ===
powershell -NoProfile -Command "(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB; (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB"
echo === PROCESSADOR ===
powershell -NoProfile -Command "Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors | Format-List"
echo === PLACA GRAFICA ===
powershell -NoProfile -Command "Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM,DriverVersion | Format-List"
where nvidia-smi && nvidia-smi
echo === DISCO C ===
powershell -NoProfile -Command "(Get-PSDrive C).Free/1GB"
echo === OLLAMA ===
ollama --version
ollama list
ollama ps
) > specs_pc.log 2>&1
type specs_pc.log
echo.
echo Terminado. Pode fechar esta janela.
