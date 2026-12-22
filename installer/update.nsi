Unicode true
RequestExecutionLevel user
Name "KotoLens 0.2.0"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\KotoLens"
CRCCheck force
ManifestDPIAware true
BrandingText "KotoLens • Mise à jour de traduction"
!include "MUI2.nsh"
!define MUI_DIRECTORYPAGE_TEXT_TOP "Ferme KotoLens. Si tu utilises la version portable, sélectionne le dossier contenant KotoLens.exe. Les modèles déjà installés seront conservés."
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_LANGUAGE "French"

Section "Mise à jour"
  IfFileExists "$INSTDIR\KotoLens.exe" 0 missing
  IfFileExists "$INSTDIR\engine.py" 0 missing
  IfFileExists "$INSTDIR\runtime\python312.dll" 0 missing
  IfFileExists "$INSTDIR\models\ja_en\model\model.bin" 0 missing
  ClearErrors
  FileOpen $0 "$INSTDIR\runtime\python312.dll" a
  IfErrors busy
  FileClose $0
  SetOutPath "$INSTDIR"
  SetOverwrite on
  SetOutPath "$INSTDIR\models\fugu"
  File "${FUGU}/model.bin"
  File "${FUGU}/config.json"
  File "${FUGU}/source.spm"
  File "${FUGU}/shared_vocabulary.json"
  File "${FUGU}/README.md"
  SetOutPath "$INSTDIR"
  File "../LIRE-MOI.txt"
  File "../app.py"
  File "../engine.py"
  File "../test_local.py"
  ReadRegStr $1 HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\KotoLens" "InstallLocation"
  StrCmp $1 $INSTDIR 0 done
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\KotoLens" "DisplayVersion" "0.2.0"
done:
  DetailPrint "Mise à jour installée. Tu peux relancer KotoLens."
  Goto end
missing:
  MessageBox MB_ICONSTOP "KotoLens est introuvable dans ce dossier. Relance la mise à jour et sélectionne le dossier de l’application."
  Abort
busy:
  MessageBox MB_ICONSTOP "Ferme KotoLens et relance la mise à jour."
  Abort
end:
SectionEnd
