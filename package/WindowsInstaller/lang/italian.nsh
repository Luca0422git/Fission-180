/*
FreeCAD Installer Language File
Language: Italian

FISSION180: Fission 180's own texts (docs/fission180/core-patches.md #13).
*/

!insertmacro LANGFILE_EXT "Italian"

${LangFileString} TEXT_INSTALL_CURRENTUSER "(installato per l'utente corrente)"
${LangFileString} TEXT_WELCOME "Questa procedura guida l'installazione di $(^NameDA).$\r$\n$\r$\n$_CLICK"
${LangFileString} TEXT_FINISH_WEBSITE "Apri la pagina di ${APP_DISPLAY_NAME} su GitHub"

${LangFileString} SecFileAssocTitle "Associazioni dei file"
${LangFileString} SecDesktopTitle "Icona sul desktop"
${LangFileString} SecCoreDescription "I file di ${APP_DISPLAY_NAME}."
${LangFileString} SecFileAssocDescription "I file con estensione .FCStd si apriranno in ${APP_DISPLAY_NAME} con un doppio clic. Disattivato per impostazione predefinita: lasciare così se deve continuare ad aprirli FreeCAD."
${LangFileString} SecDesktopDescription "Un'icona di ${APP_DISPLAY_NAME} sul desktop."

${LangFileString} AlreadyInstalled "${APP_DISPLAY_NAME} ${APP_SERIES_KEY2} è già installato.$\r$\nInstallare comunque ${APP_DISPLAY_NAME} sopra la versione esistente?"
${LangFileString} NewerInstalled "Si sta tentando di installare una versione di ${APP_DISPLAY_NAME} precedente a quella già installata.$\r$\nPer procedere, disinstallare prima ${APP_DISPLAY_NAME} $OldVersionNumber."
${LangFileString} NeedsWindows "${APP_DISPLAY_NAME} ${APP_VERSION} richiede Windows 10 o versioni successive."
${LangFileString} CheckingSystem "Controllo del sistema"
${LangFileString} DirNotEmptyWarning "La cartella selezionata $\"$INSTDIR$\" non è vuota.$\r$\nTutto il suo contenuto verrà rimosso prima dell'installazione. Continuare?"
${LangFileString} FinishPageRun "Avvia ${APP_DISPLAY_NAME}"

${LangFileString} ShortcutInfo "${APP_DISPLAY_NAME}: CAD parametrico con il flusso di lavoro di Fusion"
${LangFileString} WebpageLinkName "${APP_DISPLAY_NAME} su GitHub"
${LangFileString} ProblemLinkName "Segnala un problema di ${APP_DISPLAY_NAME}"
${LangFileString} DocumentType "Documento di ${APP_DISPLAY_NAME}"

${LangFileString} CleaningFolder "Pulizia della cartella di installazione"
${LangFileString} ExtractingFiles "Estrazione dei file"
${LangFileString} WritingUninstaller "Creazione del programma di disinstallazione"
${LangFileString} RemovingFiles "Disinstallazione dei file"

${LangFileString} ConnectorRunning "Il connettore IA di ${APP_DISPLAY_NAME} è in esecuzione: un'app di IA collegata a ${APP_DISPLAY_NAME} (Claude Desktop, Gemini CLI o Claude Code) tiene aperto il python.exe di ${APP_DISPLAY_NAME}, quindi i suoi file non possono essere sostituiti.$\r$\n$\r$\nFare clic su OK per arrestare il connettore e continuare (l'app di IA lo riavvierà alla prossima apertura), oppure su Annulla per fermarsi qui.$\r$\n$\r$\nNon è ancora stato modificato nulla."
${LangFileString} ConnectorName "python.exe (il connettore IA di ${APP_DISPLAY_NAME}: uscire da Claude Desktop dalla sua icona accanto all'orologio, oppure chiudere Gemini CLI o Claude Code)"
${LangFileString} StillRunning "Ancora in esecuzione da $\"$INSTDIR$\": $R0.$\r$\n$\r$\nChiuderlo (salvando prima il lavoro), poi fare clic su Riprova.$\r$\n$\r$\nNon è ancora stato modificato nulla: la versione di ${APP_DISPLAY_NAME} installata funziona ancora."
${LangFileString} FolderInUse "Un file in $\"$INSTDIR$\" è ancora aperto (una finestra di Esplora file o un prompt dei comandi in quella cartella, un programma avviato da lì o una scansione antivirus), quindi Windows non permette di sostituire la vecchia versione di ${APP_DISPLAY_NAME}.$\r$\n$\r$\nChiuderlo, poi fare clic su Riprova.$\r$\n$\r$\nNon è ancora stato modificato nulla: la versione di ${APP_DISPLAY_NAME} installata funziona ancora."
${LangFileString} RemovingOldVersion "Rimozione della vecchia versione (spostata in $\"$R1$\")"
${LangFileString} OldFilesStay "Alcuni file della vecchia versione restano in $\"$R1$\" (in uso); il prossimo aggiornamento li rimuoverà."
${LangFileString} SciForgeRunning "SciForge (il vecchio nome di ${APP_DISPLAY_NAME}) è ancora aperto, quindi non può essere rimosso.$\r$\n$\r$\nChiuderlo, poi fare clic su OK. Con Annulla, SciForge resta installato accanto a ${APP_DISPLAY_NAME} (si può disinstallare in seguito da Impostazioni > App)."
${LangFileString} RemovingSciForge "Rimozione di SciForge, il vecchio nome di ${APP_DISPLAY_NAME} ($\"$R3$\"); le sue impostazioni restano"

${LangFileString} UnNotInRegistryLabel "${APP_DISPLAY_NAME} non è stato trovato nel Registro di sistema.$\r$\nI collegamenti sul desktop e nel menu Start non verranno rimossi."
${LangFileString} UnInstallRunning "Chiudere prima ${APP_DISPLAY_NAME}."
${LangFileString} UnNotAdminLabel "Per disinstallare ${APP_DISPLAY_NAME} sono necessari i privilegi di amministratore."
${LangFileString} UnReallyRemoveLabel "Rimuovere completamente ${APP_DISPLAY_NAME} e tutti i suoi componenti?"
${LangFileString} UnFreeCADPreferencesTitle "Preferenze utente di ${APP_DISPLAY_NAME}"
${LangFileString} SecUnPreferencesDescription "Elimina la configurazione di ${APP_DISPLAY_NAME}$\r$\n(cartella$\r$\n$\"$AppPre\username\$\r$\n$AppSuff\$\r$\n${APP_DIR_USERDATA}$\"$\r$\n)$\r$\nper l'utente corrente o per tutti gli utenti (se amministratore)."
${LangFileString} DialogUnPreferences "È stata scelta l'eliminazione della configurazione utente di ${APP_DISPLAY_NAME}$\r$\n(la cartella ${APP_DIR_USERDATA}, con i componenti aggiuntivi e le impostazioni).$\r$\nLe impostazioni di FreeCAD non vengono toccate.$\r$\nContinuare?"
${LangFileString} SecUnProgramFilesDescription "Disinstalla ${APP_DISPLAY_NAME} e tutti i suoi componenti."
