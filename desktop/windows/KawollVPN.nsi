Unicode True
!include "MUI2.nsh"
!include "x64.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "Sections.nsh"

Name "kawollVPN"
OutFile "..\dist\KawollVPN-Windows-x64-Setup.exe"
RequestExecutionLevel admin
InstallDir "$PROGRAMFILES64\KawollVPN"
ShowInstDetails show

!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Russian"

Section "kawollVPN"
  SectionIn RO
  SetRegView 64
  ${IfNot} ${FileExists} "$PROGRAMFILES64\AmneziaWG\amneziawg.exe"
    DetailPrint "Установка AmneziaWG 3.1.0"
    InitPluginsDir
    SetOutPath "$PLUGINSDIR"
    File "..\bin\amneziawg-amd64-3.1.0.msi"
    StrCpy $1 0
    ${Do}
      ClearErrors
      ExecWait '"$SYSDIR\msiexec.exe" /i "$PLUGINSDIR\amneziawg-amd64-3.1.0.msi" /quiet /norestart DO_NOT_LAUNCH=1' $0
      ${If} ${Errors}
        StrCpy $0 1
      ${EndIf}
      ${If} $0 == 1618
        IntOp $1 $1 + 1
        ${If} $1 >= 7
          ${Break}
        ${EndIf}
        DetailPrint "Windows Installer занят. Повтор через 5 секунд…"
        Sleep 5000
      ${EndIf}
    ${LoopWhile} $0 == 1618
    ${If} $0 == 1618
      MessageBox MB_ICONSTOP "Завершите другую установку или обновление Windows и запустите этот установщик снова (1618)." /SD IDOK
      SetErrorLevel 1618
      Abort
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

Section /o "Исключения приложений (только для теста)" AppSplitLab
  SetShellVarContext all
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File "Install-BundledAppSplit.ps1"
  File "..\bin\mullvad-split-tunnel.sys"
  SetRegView 64
  nsExec::ExecToStack '"$WINDIR\Sysnative\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "$PLUGINSDIR\Install-BundledAppSplit.ps1"'
  Pop $0
  Pop $1
  ${If} $0 == 23
    DetailPrint "$1"
    WriteRegStr HKLM "Software\KawollVPN" "AppSplitSetupError" "$1"
    MessageBox MB_ICONINFORMATION "Тестовые исключения приложений пропущены: установлена несовместимая VPN-служба. Обычный kawollVPN установлен. Сторонние службы не изменены." /SD IDOK
    Goto AppSplitDone
  ${EndIf}
  ${If} $0 == "error"
    StrCpy $0 1
  ${EndIf}
  ${If} $0 != 0
    DetailPrint "$1"
    WriteRegStr HKLM "Software\KawollVPN" "AppSplitSetupError" "$1"
    MessageBox MB_ICONSTOP "Тестовый драйвер не установлен. Обычный kawollVPN уже установлен.$\r$\n$1" /SD IDOK
    SetErrorLevel $0
    Abort
  ${EndIf}
  SetOutPath "$INSTDIR"
  File "..\bin\Mullvad-LICENSE-MPL.txt"
  WriteRegDWORD HKLM "Software\KawollVPN" "AppSplitLab" 1
  DeleteRegValue HKLM "Software\KawollVPN" "AppSplitSetupError"
  CreateShortcut "$SMPROGRAMS\kawollVPN (тест приложений).lnk" "$INSTDIR\KawollVPN.exe" "--app-split-lab"
  AppSplitDone:
SectionEnd

Function .onInit
  ${IfNot} ${IsNativeAMD64}
    MessageBox MB_ICONSTOP "Для этого пакета требуется Windows x64." /SD IDOK
    SetErrorLevel 1
    Abort
  ${EndIf}
  SetRegView 64
  StrCpy $INSTDIR "$PROGRAMFILES64\KawollVPN"
  ${If} ${Silent}
    ${GetParameters} $0
    ClearErrors
    ${GetOptions} $0 "/AppSplitLab" $1
    ${IfNot} ${Errors}
      !insertmacro SelectSection ${AppSplitLab}
    ${EndIf}
  ${EndIf}
FunctionEnd

Section "Uninstall"
  SetRegView 64
  SetShellVarContext all
  StrCpy $INSTDIR "$PROGRAMFILES64\KawollVPN"
  ReadRegDWORD $1 HKLM "Software\KawollVPN" "AppSplitLab"
  ${If} $1 == 1
    InitPluginsDir
    SetOutPath "$PLUGINSDIR"
    File "Remove-AppSplitLab.ps1"
    nsExec::ExecToStack '"$WINDIR\Sysnative\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "$PLUGINSDIR\Remove-AppSplitLab.ps1"'
    Pop $0
    Pop $1
    ${If} $0 == "error"
      StrCpy $0 1
    ${EndIf}
    ${If} $0 != 0
      MessageBox MB_ICONSTOP "Не удалось удалить тестовый драйвер. Отключите VPN, закройте приложение и повторите удаление." /SD IDOK
      SetErrorLevel $0
      Abort
    ${EndIf}
  ${EndIf}
  Delete "$SMPROGRAMS\kawollVPN.lnk"
  Delete "$SMPROGRAMS\kawollVPN (тест приложений).lnk"
  Delete "$INSTDIR\KawollVPN.exe"
  Delete "$INSTDIR\AmneziaWG-COPYING.txt"
  Delete "$INSTDIR\Mullvad-LICENSE-MPL.txt"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\KawollVPN"
  DeleteRegValue HKLM "Software\KawollVPN" "AppSplitLab"
SectionEnd
