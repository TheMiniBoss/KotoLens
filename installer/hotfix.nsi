Unicode true
RequestExecutionLevel user
Name "KotoLens 0.1.1"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\KotoLens"
CRCCheck force
ManifestDPIAware true
BrandingText "KotoLens • Correctif de traduction"
!include "MUI2.nsh"
!define MUI_DIRECTORYPAGE_TEXT_TOP "Ferme KotoLens. Si tu utilises la version portable, sélectionne le dossier contenant KotoLens.exe. Les modèles déjà installés seront conservés."
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_LANGUAGE "French"

Section "Correctif"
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
  File "../engine.py"
  File "../test_local.py"
  ReadRegStr $1 HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\KotoLens" "InstallLocation"
  StrCmp $1 $INSTDIR 0 done
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\KotoLens" "DisplayVersion" "0.1.1"
done:
  DetailPrint "Correctif installé. Tu peux relancer KotoLens."
  Goto end
missing:
  MessageBox MB_ICONSTOP "KotoLens est introuvable dans ce dossier. Relance le correctif et sélectionne le dossier de l’application."
  Abort
busy:
  MessageBox MB_ICONSTOP "Ferme KotoLens et relance le correctif."
  Abort
end:
SectionEnd
