# Compila o APK Android da app Aurora neste PC.
# Descarrega (cerca de 1 GB no total): JDK 21 (Adoptium), Android command-line tools (Google), SDK Platform 35 e
# Build-Tools 35 (Google) e Gradle 8.11 com as dependências (Gradle / Google Maven).
# As licenças do Android SDK são mostradas e aceites por si nesta janela (sdkmanager --licenses).
$ErrorActionPreference = 'Stop'
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$B = 'C:\temp\aurora-build'; New-Item -ItemType Directory -Force -Path $B | Out-Null
$Log = Join-Path $Here 'compilar_apk.log'
function L($m) { $t = (Get-Date -Format 'HH:mm:ss') + '  ' + $m; Write-Host $t; Add-Content $Log $t }
Set-Content $Log ('INICIO ' + (Get-Date -Format s))
$ProgressPreference = 'SilentlyContinue'

L '1. JDK 21'
$Jdk = Get-ChildItem "$B\jdk" -Directory -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $Jdk) {
  Invoke-WebRequest 'https://api.adoptium.net/v3/binary/latest/21/ga/windows/x64/jdk/hotspot/normal/eclipse' -OutFile "$B\jdk.zip"
  Expand-Archive "$B\jdk.zip" "$B\jdk" -Force; $Jdk = Get-ChildItem "$B\jdk" -Directory | Select-Object -First 1
}
$env:JAVA_HOME = $Jdk.FullName; $env:Path = "$($Jdk.FullName)\bin;$env:Path"; L ("JAVA_HOME = " + $env:JAVA_HOME)

L '2. Android command-line tools'
$Sdk = "$B\sdk"; $Tools = "$Sdk\cmdline-tools\latest"
if (-not (Test-Path "$Tools\bin\sdkmanager.bat")) {
  Invoke-WebRequest 'https://dl.google.com/android/repository/commandlinetools-win-11076708_latest.zip' -OutFile "$B\clt.zip"
  Expand-Archive "$B\clt.zip" "$B\clt" -Force
  New-Item -ItemType Directory -Force -Path "$Sdk\cmdline-tools" | Out-Null
  if (Test-Path $Tools) { Remove-Item $Tools -Recurse -Force }
  Move-Item "$B\clt\cmdline-tools" $Tools
}
$env:ANDROID_HOME = $Sdk; $env:ANDROID_SDK_ROOT = $Sdk

L '3. Licencas do Android SDK - leia e responda y para aceitar'
& "$Tools\bin\sdkmanager.bat" --sdk_root=$Sdk --licenses
L '4. SDK Platform 35 e Build-Tools 35'
& "$Tools\bin\sdkmanager.bat" --sdk_root=$Sdk "platforms;android-35" "build-tools;35.0.0" "platform-tools"

L '5. Projeto'
$P = "$B\aurora-android"
if (Test-Path $P) { Remove-Item $P -Recurse -Force }
Expand-Archive (Join-Path $Here 'aurora-android-projeto.zip') $B -Force
Set-Content "$P\android\local.properties" ("sdk.dir=" + ($Sdk -replace '\\','\\\\')) -Encoding ASCII
Push-Location "$P\android"
$ErrorActionPreference = 'Continue'   # avisos do javac/gradle no stderr nao sao erros
& cmd /c "gradlew.bat assembleDebug --no-daemon 2>&1" | ForEach-Object { Add-Content $Log ('  ' + $_); Write-Host $_ }
$rc = $LASTEXITCODE; Pop-Location
$Apk = "$P\android\app\build\outputs\apk\debug\app-debug.apk"
if ($rc -eq 0 -and (Test-Path $Apk)) {
  Copy-Item $Apk (Join-Path $Here 'Aurora-Android-1.0.1.apk') -Force
  L ('APK criado: ' + (Join-Path $Here 'Aurora-Android-1.0.1.apk') + ' (' + [math]::Round((Get-Item $Apk).Length/1MB,1) + ' MB)')
  L 'FIM: CONCLUIDO'
} else { L ("FIM: FALHOU (gradle rc=$rc)") }
