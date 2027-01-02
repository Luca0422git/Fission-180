/*
FreeCAD Installer Language File
Language: German

FISSION180: Fission 180's own texts (docs/fission180/core-patches.md #13).
*/

!insertmacro LANGFILE_EXT "German"

${LangFileString} TEXT_INSTALL_CURRENTUSER "(für den aktuellen Benutzer installiert)"
${LangFileString} TEXT_WELCOME "Dieser Assistent begleitet Sie durch die Installation von $(^NameDA).$\r$\n$\r$\n$_CLICK"
${LangFileString} TEXT_FINISH_WEBSITE "Seite von ${APP_DISPLAY_NAME} auf GitHub öffnen"

${LangFileString} SecFileAssocTitle "Dateizuordnungen"
${LangFileString} SecDesktopTitle "Desktopsymbol"
${LangFileString} SecCoreDescription "Die Dateien von ${APP_DISPLAY_NAME}."
${LangFileString} SecFileAssocDescription "Dateien mit der Endung .FCStd werden beim Doppelklicken in ${APP_DISPLAY_NAME} geöffnet. Standardmäßig aus: Ausgeschaltet lassen, wenn FreeCAD sie weiterhin öffnen soll."
${LangFileString} SecDesktopDescription "Ein Symbol für ${APP_DISPLAY_NAME} auf dem Desktop."

${LangFileString} AlreadyInstalled "${APP_DISPLAY_NAME} ${APP_SERIES_KEY2} ist bereits installiert.$\r$\nMöchten Sie ${APP_DISPLAY_NAME} trotzdem über die vorhandene Version installieren?"
${LangFileString} NewerInstalled "Sie möchten eine ältere Version von ${APP_DISPLAY_NAME} installieren als die bereits vorhandene.$\r$\nWenn Sie das wirklich möchten, müssen Sie zuerst ${APP_DISPLAY_NAME} $OldVersionNumber deinstallieren."
${LangFileString} NeedsWindows "${APP_DISPLAY_NAME} ${APP_VERSION} benötigt Windows 10 oder neuer."
${LangFileString} CheckingSystem "System wird geprüft"
${LangFileString} DirNotEmptyWarning "Der ausgewählte Ordner „$INSTDIR“ ist nicht leer.$\r$\nVor der Installation wird sein gesamter Inhalt gelöscht. Fortfahren?"
${LangFileString} FinishPageRun "${APP_DISPLAY_NAME} starten"

${LangFileString} ShortcutInfo "${APP_DISPLAY_NAME}: parametrisches CAD mit der Arbeitsweise von Fusion"
${LangFileString} WebpageLinkName "${APP_DISPLAY_NAME} auf GitHub"
${LangFileString} ProblemLinkName "Ein Problem mit ${APP_DISPLAY_NAME} melden"
${LangFileString} DocumentType "${APP_DISPLAY_NAME}-Dokument"

${LangFileString} CleaningFolder "Installationsordner wird geleert"
${LangFileString} ExtractingFiles "Dateien werden entpackt"
${LangFileString} WritingUninstaller "Deinstallationsprogramm wird erstellt"
${LangFileString} RemovingFiles "Dateien werden deinstalliert"

${LangFileString} ConnectorRunning "Der KI-Connector von ${APP_DISPLAY_NAME} läuft: Eine KI-App, die Sie mit ${APP_DISPLAY_NAME} verbunden haben (Claude Desktop, Gemini CLI oder Claude Code), hält die python.exe von ${APP_DISPLAY_NAME} geöffnet. Die Dateien können deshalb nicht ersetzt werden.$\r$\n$\r$\nAuf OK klicken, um den Connector zu beenden und fortzufahren (die KI-App startet ihn beim nächsten Öffnen wieder), oder auf Abbrechen, um hier aufzuhören.$\r$\n$\r$\nBisher wurde nichts geändert."
${LangFileString} ConnectorName "python.exe (der KI-Connector von ${APP_DISPLAY_NAME}: Claude Desktop über das Symbol neben der Uhr beenden oder Gemini CLI bzw. Claude Code schließen)"
${LangFileString} StillRunning "Läuft noch aus „$INSTDIR“: $R0.$\r$\n$\r$\nBitte schließen (vorher die Arbeit speichern) und dann auf Wiederholen klicken.$\r$\n$\r$\nBisher wurde nichts geändert: Das vorhandene ${APP_DISPLAY_NAME} funktioniert weiterhin."
${LangFileString} FolderInUse "Eine Datei in „$INSTDIR“ ist noch geöffnet (ein Explorer-Fenster oder eine Eingabeaufforderung in diesem Ordner, ein daraus gestartetes Programm oder ein Virenscan). Windows lässt deshalb nicht zu, dass das alte ${APP_DISPLAY_NAME} ersetzt wird.$\r$\n$\r$\nBitte schließen und dann auf Wiederholen klicken.$\r$\n$\r$\nBisher wurde nichts geändert: Das vorhandene ${APP_DISPLAY_NAME} funktioniert weiterhin."
${LangFileString} RemovingOldVersion "Alte Version wird entfernt (verschoben nach „$R1“)"
${LangFileString} OldFilesStay "Einige Dateien der alten Version bleiben in „$R1“ (in Verwendung); das nächste Update entfernt sie."
${LangFileString} SciForgeRunning "SciForge (der alte Name von ${APP_DISPLAY_NAME}) ist noch geöffnet und kann deshalb nicht entfernt werden.$\r$\n$\r$\nBitte schließen und dann auf OK klicken. Mit Abbrechen bleibt SciForge neben ${APP_DISPLAY_NAME} installiert (es lässt sich später unter Einstellungen > Apps deinstallieren)."
${LangFileString} RemovingSciForge "SciForge, der alte Name von ${APP_DISPLAY_NAME}, wird entfernt („$R3“); die Einstellungen bleiben erhalten"

${LangFileString} UnNotInRegistryLabel "${APP_DISPLAY_NAME} wurde in der Registrierung nicht gefunden.$\r$\nVerknüpfungen auf dem Desktop und im Startmenü werden nicht entfernt."
${LangFileString} UnInstallRunning "Bitte zuerst ${APP_DISPLAY_NAME} schließen."
${LangFileString} UnNotAdminLabel "Zum Deinstallieren von ${APP_DISPLAY_NAME} sind Administratorrechte erforderlich."
${LangFileString} UnReallyRemoveLabel "Möchten Sie ${APP_DISPLAY_NAME} und alle seine Komponenten wirklich vollständig entfernen?"
${LangFileString} UnFreeCADPreferencesTitle "Benutzereinstellungen von ${APP_DISPLAY_NAME}"
${LangFileString} SecUnPreferencesDescription "Löscht die Konfiguration von ${APP_DISPLAY_NAME}$\r$\n(Ordner$\r$\n$\"$AppPre\username\$\r$\n$AppSuff\$\r$\n${APP_DIR_USERDATA}$\"$\r$\n)$\r$\nfür Sie oder für alle Benutzer (als Administrator)."
${LangFileString} DialogUnPreferences "Sie haben ausgewählt, die Benutzerkonfiguration von ${APP_DISPLAY_NAME} zu löschen$\r$\n(den Ordner ${APP_DIR_USERDATA} mit seinen Add-ons und Einstellungen).$\r$\nDie Einstellungen von FreeCAD selbst bleiben unverändert.$\r$\nMöchten Sie wirklich fortfahren?"
${LangFileString} SecUnProgramFilesDescription "Deinstalliert ${APP_DISPLAY_NAME} und alle seine Komponenten."
