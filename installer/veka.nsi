Unicode true
RequestExecutionLevel user
Name "KotoLens 0.10.0"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\KotoLens"
CRCCheck force
ManifestDPIAware true
BrandingText "KotoLens • Mise à jour Veka"
!include "MUI2.nsh"
!define MUI_DIRECTORYPAGE_TEXT_TOP "Ferme KotoLens. Si tu utilises la version portable, sélectionne le dossier contenant KotoLens.exe. Les modèles déjà installés seront conservés."
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_LANGUAGE "French"

Section "Correctif"
  IfFileExists "$INSTDIR\KotoLens.exe" 0 missing
  IfFileExists "$INSTDIR\engine.py" 0 missing
  IfFileExists "$INSTDIR\runtime\python312.dll" 0 missing
  IfFileExists "$INSTDIR\models\fugu\model.bin" 0 missing
  ClearErrors
  FileOpen $0 "$INSTDIR\runtime\python312.dll" a
  IfErrors busy
  FileClose $0
  SetOutPath "$INSTDIR"
  SetOverwrite on
  File "../veka.dll"
  File "../BIZUDGothic-Regular.ttf"
  File "../BIZUDGothic-OFL.txt"
  File "../KotoLens.vk"
  File "../Guide.vk"
  File "../Notice.vk"
  File "../Context.vk"
  File "../game_context.py"
  File "../test_context.py"
  File "../Options.vk"
  File "../Review.vk"
  File "../History.vk"
  File "../Updates.vk"
  File "../languages.py"
  SetOutPath "$INSTDIR\models"
  File "${LATIN}"
  SetOutPath "$INSTDIR"
  File "../veka_ui.py"
  File "../updater.py"
  File "../update_ui.py"
  File "../test_updates.py"
  File "../app.py"
  File "../LIRE-MOI.txt"
  File "../engine.py"
  File "../test_local.py"
  ReadRegStr $1 HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\KotoLens" "InstallLocation"
  StrCmp $1 $INSTDIR 0 done
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\KotoLens" "DisplayVersion" "0.10.0"
done:
  DetailPrint "Correctif installé. Tu peux relancer KotoLens."
  Goto end
missing:
  MessageBox MB_ICONSTOP "KotoLens 0.2.0 avec FuguMT est introuvable dans ce dossier. Relance le correctif et sélectionne le dossier de l’application."
  Abort
busy:
  MessageBox MB_ICONSTOP "Ferme KotoLens et relance le correctif."
  Abort
end:
SectionEnd

!include "FileFunc.nsh"
Function .onInstSuccess
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/KOTOUPDATE" $1
  IfErrors done
  SetOutPath "$INSTDIR"
  Exec '"$INSTDIR\KotoLens.exe"'
done:
FunctionEnd
