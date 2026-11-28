Unicode True
!include "MUI2.nsh"
!include "x64.nsh"
!include "LogicLib.nsh"

Name "kawollVPN"
OutFile "..\dist\KawollVPN-Windows-x64-Setup.exe"
RequestExecutionLevel admin
InstallDir "$PROGRAMFILES64\KawollVPN"
ShowInstDetails show

!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Russian"

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "Для этого пакета требуется Windows x64." /SD IDOK
    SetErrorLevel 1
    Abort
  ${EndIf}
  SetRegView 64
  StrCpy $INSTDIR "$PROGRAMFILES64\KawollVPN"
FunctionEnd

Section "kawollVPN"
  SetRegView 64
  ${IfNot} ${FileExists} "$PROGRAMFILES64\AmneziaWG\amneziawg.exe"
    DetailPrint "Установка AmneziaWG 3.1.0"
    InitPluginsDir
    SetOutPath "$PLUGINSDIR"
    File "..\bin\amneziawg-amd64-3.1.0.msi"
    ClearErrors
    ExecWait '"$SYSDIR\msiexec.exe" /i "$PLUGINSDIR\amneziawg-amd64-3.1.0.msi" /quiet /norestart DO_NOT_LAUNCH=1' $0
    ${If} ${Errors}
      StrCpy $0 1
    ${EndIf}
    ${If} $0 == 3010
      SetRebootFlag true
    ${ElseIf} $0 != 0
      MessageBox MB_ICONSTOP "Не удалось установить AmneziaWG. Код: $0." /SD IDOK
      SetErrorLevel $0
      Abort
    ${EndIf}
    ${IfNot} ${FileExists} "$PROGRAMFILES64\AmneziaWG\amneziawg.exe"
      MessageBox MB_ICONSTOP "AmneziaWG не найден после установки." /SD IDOK
      SetErrorLevel 1
      Abort
    ${EndIf}
  ${EndIf}

  SetShellVarContext all
  SetOutPath "$INSTDIR"
  File "..\dist\KawollVPN.exe"
  File "..\bin\AmneziaWG-COPYING.txt"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\kawollVPN.lnk" "$INSTDIR\KawollVPN.exe"
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\KawollVPN" "DisplayName" "kawollVPN"
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\KawollVPN" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd

Section "Uninstall"
  SetRegView 64
  SetShellVarContext all
  Delete "$SMPROGRAMS\kawollVPN.lnk"
  Delete "$INSTDIR\KawollVPN.exe"
  Delete "$INSTDIR\AmneziaWG-COPYING.txt"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\KawollVPN"
SectionEnd
