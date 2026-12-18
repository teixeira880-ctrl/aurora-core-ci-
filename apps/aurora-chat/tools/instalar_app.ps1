$ErrorActionPreference = 'Stop'
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Zip = Get-ChildItem (Join-Path $Here 'Aurora-Windows-*.zip') | Sort-Object Name | Select-Object -Last 1 -ExpandProperty FullName
Write-Host "Pacote: $Zip"
$Dest = Join-Path $env:LOCALAPPDATA 'Programs\Aurora'
Get-Process aurora -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$Dest*" } | Stop-Process -Force
Start-Sleep 2
if (Test-Path $Dest) { Remove-Item $Dest -Recurse -Force }
New-Item -ItemType Directory -Path $Dest | Out-Null
Expand-Archive -Path $Zip -DestinationPath $Dest -Force
$Exe = Join-Path $Dest 'Aurora-win32-x64\Aurora.exe'
$Desk = [Environment]::GetFolderPath('Desktop')
$W = New-Object -ComObject WScript.Shell
$S = $W.CreateShortcut((Join-Path $Desk 'Aurora.lnk')); $S.TargetPath = $Exe; $S.WorkingDirectory = (Split-Path $Exe); $S.Save()
$S2 = $W.CreateShortcut((Join-Path $Here 'Aurora.lnk')); $S2.TargetPath = $Exe; $S2.Save()
Write-Host "Aurora instalada em $Dest e atalho criado no ambiente de trabalho."
