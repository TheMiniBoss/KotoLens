Unicode true
RequestExecutionLevel user
ManifestDPIAware true
Name "KotoLens"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\KotoLens"
SetCompressor zlib
CRCCheck force
AutoCloseWindow true
ShowInstDetails nevershow
ShowUninstDetails nevershow
BrandingText "KotoLens   •   0.10.0"
VIProductVersion "0.10.0.0"
VIAddVersionKey "ProductName" "KotoLens"
VIAddVersionKey "FileDescription" "Installation de KotoLens pour Windows"
VIAddVersionKey "FileVersion" "0.10.0"
VIAddVersionKey "LegalCopyright" "KotoLens"
!include "MUI2.nsh"
!include "x64.nsh"
!include "FileFunc.nsh"
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\KotoLens"
!define MUI_HEADER_TEXT "Installation de KotoLens"
!define MUI_HEADER_SUBTEXT "Préparation des modèles locaux et de l’application…"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "French"

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "KotoLens nécessite Windows 64 bits."
    Abort
  ${EndIf}
  System::Call 'kernel32::CreateMutexW(p 0, i 0, w "Local\KotoLensSetup") p .r0 ?e'
  Pop $1
  ${If} $1 = 183
    Abort
  ${EndIf}
  StrCpy $INSTDIR "$LOCALAPPDATA\Programs\KotoLens"
  IfFileExists "$INSTDIR\runtime\python312.dll" 0 done
  FileOpen $2 "$INSTDIR\runtime\python312.dll" a
  IfErrors busy
  FileClose $2
  Goto done
busy:
  MessageBox MB_ICONSTOP "Ferme KotoLens avant de relancer l’installation."
  Abort
done:
FunctionEnd

Section "KotoLens"
  SetShellVarContext current
  SetOverwrite on
  SetOutPath "$INSTDIR"
  File /r "${SOURCE}/*"
  SetOutPath "$INSTDIR"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\KotoLens.lnk" "$INSTDIR\KotoLens.exe"
  CreateShortcut "$DESKTOP\KotoLens.lnk" "$INSTDIR\KotoLens.exe"
  WriteRegStr HKCU "${KEY}" "DisplayName" "KotoLens"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "0.10.0"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\KotoLens.exe"
  WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
  WriteRegDWORD HKCU "${KEY}" "EstimatedSize" ${SIZE}
SectionEnd

Function .onInstSuccess
  IfSilent done
  Exec '"$INSTDIR\KotoLens.exe"'
  IfErrors 0 done
  MessageBox MB_ICONEXCLAMATION "Impossible de démarrer KotoLens. Essaie le raccourci du Bureau."
done:
FunctionEnd

Section "Uninstall"
  SetShellVarContext current
  IfFileExists "$INSTDIR\runtime\python312.dll" 0 proceed
  FileOpen $2 "$INSTDIR\runtime\python312.dll" a
  IfErrors 0 ok
  MessageBox MB_ICONSTOP "Ferme KotoLens avant de le désinstaller."
  Abort
ok:
  FileClose $2
proceed:
  Delete "$SMPROGRAMS\KotoLens.lnk"
  Delete "$DESKTOP\KotoLens.lnk"
  !include "${MANIFEST}"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${KEY}"
SectionEnd
