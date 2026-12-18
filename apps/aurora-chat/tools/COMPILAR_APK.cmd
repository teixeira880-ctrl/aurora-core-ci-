@echo off
title Aurora - compilar a app Android 1.6.0 (controlo do telemovel)
cd /d "%~dp0"
set JAVA_HOME=C:\temp\aurora-build\jdk\jdk-21.0.13.1+2
set ANDROID_HOME=C:\temp\aurora-build\sdk
set ANDROID_SDK_ROOT=C:\temp\aurora-build\sdk
set PATH=%JAVA_HOME%\bin;%PATH%
set P=C:\temp\aurora-build\aurora-android
copy /Y index.html "%P%\www\index.html" > compilar_apk.log
copy /Y index.html "%P%\android\app\src\main\assets\public\index.html" >> compilar_apk.log
if not exist "%P%\www\vendor" mkdir "%P%\www\vendor"
if not exist "%P%\android\app\src\main\assets\public\vendor" mkdir "%P%\android\app\src\main\assets\public\vendor"
copy /Y vendor\*.* "%P%\www\vendor\" >> compilar_apk.log
copy /Y vendor\*.* "%P%\android\app\src\main\assets\public\vendor\" >> compilar_apk.log
copy /Y build.gradle "%P%\android\app\build.gradle" >> compilar_apk.log
copy /Y capacitor.config.json "%P%\capacitor.config.json" >> compilar_apk.log
copy /Y capacitor.config.json "%P%\android\app\src\main\assets\capacitor.config.json" >> compilar_apk.log
set S=%P%\android\app\src\main
copy /Y android-src\AndroidManifest.xml "%S%\AndroidManifest.xml" >> compilar_apk.log
copy /Y android-src\java\*.java "%S%\java\pt\construpilot\aurora\" >> compilar_apk.log
copy /Y android-src\xml\aurora_accessibility.xml "%S%\res\xml\" >> compilar_apk.log
copy /Y android-src\values\strings.xml "%S%\res\values\strings.xml" >> compilar_apk.log
del /Q "%P%\android\app\build\outputs\apk\debug\app-debug.apk" 2>nul
cd /d "%P%\android"
call gradlew.bat assembleDebug --no-daemon >> "%~dp0compilar_apk.log" 2>&1
cd /d "%~dp0"
copy /Y "%P%\android\app\build\outputs\apk\debug\app-debug.apk" "Aurora-Android-1.6.0.apk" >> compilar_apk.log 2>&1
echo FIM >> compilar_apk.log
