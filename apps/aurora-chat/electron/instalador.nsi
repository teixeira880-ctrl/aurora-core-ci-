; Instalador Windows da Aurora (ConstruPilot). Compila em Linux: makensis -DVERSAO=x.y.z instalador.nsi
; Instala só para o utilizador atual (não precisa de administrador), em %LOCALAPPDATA%\Programs\Aurora.
Unicode true
SetCompressor /SOLID lzma
!include "MUI2.nsh"
!ifndef VERSAO
  !define VERSAO "0.0.0"
!endif
Name "Aurora"
OutFile "dist\Aurora-Instalar-${VERSAO}.exe"
InstallDir "$LOCALAPPDATA\Programs\Aurora"
InstallDirRegKey HKCU "Software\ConstruPilot\Aurora" "InstallDir"
RequestExecutionLevel user
BrandingText "ConstruPilot"
VIProductVersion "${VERSAO}.0"
VIAddVersionKey "ProductName" "Aurora"
VIAddVersionKey "CompanyName" "ConstruPilot"
VIAddVersionKey "FileDescription" "Instalador da Aurora"
VIAddVersionKey "FileVersion" "${VERSAO}"
VIAddVersionKey "LegalCopyright" "ConstruPilot"
!define MUI_ICON "icon.ico"
!define MUI_UNICON "icon.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\Aurora.exe"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Portuguese"
!insertmacro MUI_LANGUAGE "French"
!insertmacro MUI_LANGUAGE "Spanish"
!insertmacro MUI_LANGUAGE "English"
!define UNINST "Software\Microsoft\Windows\CurrentVersion\Uninstall\Aurora"

Section "Aurora"
  ; fecha a Aurora se estiver aberta (para poder substituir os ficheiros numa atualização)
  nsExec::Exec 'taskkill /F /IM Aurora.exe /T'
  SetOutPath "$INSTDIR"
  File /r "dist\win-unpacked\*.*"
  File "icon.ico"
  WriteUninstaller "$INSTDIR\Desinstalar Aurora.exe"
  CreateShortcut "$DESKTOP\Aurora.lnk" "$INSTDIR\Aurora.exe" "" "$INSTDIR\icon.ico"
  CreateDirectory "$SMPROGRAMS\Aurora"
  CreateShortcut "$SMPROGRAMS\Aurora\Aurora.lnk" "$INSTDIR\Aurora.exe" "" "$INSTDIR\icon.ico"
  CreateShortcut "$SMPROGRAMS\Aurora\Desinstalar Aurora.lnk" "$INSTDIR\Desinstalar Aurora.exe"
  WriteRegStr HKCU "Software\ConstruPilot\Aurora" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${UNINST}" "DisplayName" "Aurora"
  WriteRegStr HKCU "${UNINST}" "DisplayVersion" "${VERSAO}"
  WriteRegStr HKCU "${UNINST}" "Publisher" "ConstruPilot"
  WriteRegStr HKCU "${UNINST}" "DisplayIcon" "$INSTDIR\icon.ico"
  WriteRegStr HKCU "${UNINST}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST}" "UninstallString" '"$INSTDIR\Desinstalar Aurora.exe"'
  WriteRegDWORD HKCU "${UNINST}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  nsExec::Exec 'taskkill /F /IM Aurora.exe /T'
  Delete "$DESKTOP\Aurora.lnk"
  RMDir /r "$SMPROGRAMS\Aurora"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKCU "${UNINST}"
  DeleteRegKey HKCU "Software\ConstruPilot\Aurora"
  ; as definições e a chave cifrada (pasta de dados do utilizador) ficam, para uma reinstalação
SectionEnd
