/*
FreeCAD Installer Language File
Language: French

FISSION180: Fission 180's own texts (docs/fission180/core-patches.md #13).
*/

!insertmacro LANGFILE_EXT "French"

${LangFileString} TEXT_INSTALL_CURRENTUSER "(installé pour l'utilisateur actuel)"
${LangFileString} TEXT_WELCOME "Cet assistant va vous guider dans l'installation de $(^NameDA).$\r$\n$\r$\n$_CLICK"
${LangFileString} TEXT_FINISH_WEBSITE "Ouvrir la page de ${APP_DISPLAY_NAME} sur GitHub"

${LangFileString} SecFileAssocTitle "Associations de fichiers"
${LangFileString} SecDesktopTitle "Icône sur le bureau"
${LangFileString} SecCoreDescription "Les fichiers de ${APP_DISPLAY_NAME}."
${LangFileString} SecFileAssocDescription "Les fichiers .FCStd s'ouvriront dans ${APP_DISPLAY_NAME} par un double-clic. Désactivé par défaut : laissez ainsi si FreeCAD doit continuer à les ouvrir."
${LangFileString} SecDesktopDescription "Une icône de ${APP_DISPLAY_NAME} sur le bureau."

${LangFileString} AlreadyInstalled "${APP_DISPLAY_NAME} ${APP_SERIES_KEY2} est déjà installé.$\r$\nVoulez-vous tout de même installer ${APP_DISPLAY_NAME} par-dessus la version existante ?"
${LangFileString} NewerInstalled "Vous essayez d'installer une version de ${APP_DISPLAY_NAME} plus ancienne que celle déjà installée.$\r$\nSi c'est vraiment ce que vous voulez, désinstallez d'abord ${APP_DISPLAY_NAME} $OldVersionNumber."
${LangFileString} NeedsWindows "${APP_DISPLAY_NAME} ${APP_VERSION} nécessite Windows 10 ou une version plus récente."
${LangFileString} CheckingSystem "Vérification du système"
${LangFileString} DirNotEmptyWarning "Le dossier choisi « $INSTDIR » n'est pas vide.$\r$\nLe programme d'installation supprimera tout son contenu avant l'installation. Continuer ?"
${LangFileString} FinishPageRun "Lancer ${APP_DISPLAY_NAME}"

${LangFileString} ShortcutInfo "${APP_DISPLAY_NAME} : CAO paramétrique avec la façon de travailler de Fusion"
${LangFileString} WebpageLinkName "${APP_DISPLAY_NAME} sur GitHub"
${LangFileString} ProblemLinkName "Signaler un problème de ${APP_DISPLAY_NAME}"
${LangFileString} DocumentType "Document ${APP_DISPLAY_NAME}"

${LangFileString} CleaningFolder "Nettoyage du dossier d'installation"
${LangFileString} ExtractingFiles "Extraction des fichiers"
${LangFileString} WritingUninstaller "Création du programme de désinstallation"
${LangFileString} RemovingFiles "Désinstallation des fichiers"

${LangFileString} ConnectorRunning "Le connecteur IA de ${APP_DISPLAY_NAME} est en cours d'exécution : une application d'IA que vous avez connectée à ${APP_DISPLAY_NAME} (Claude Desktop, Gemini CLI ou Claude Code) garde ouvert le python.exe de ${APP_DISPLAY_NAME}, ses fichiers ne peuvent donc pas être remplacés.$\r$\n$\r$\nCliquez sur OK pour arrêter le connecteur et continuer (l'application d'IA le relancera à sa prochaine ouverture), ou sur Annuler pour en rester là.$\r$\n$\r$\nRien n'a encore été modifié."
${LangFileString} ConnectorName "python.exe (le connecteur IA de ${APP_DISPLAY_NAME} : quittez Claude Desktop par son icône près de l'horloge, ou fermez Gemini CLI ou Claude Code)"
${LangFileString} StillRunning "Toujours en cours d'exécution depuis « $INSTDIR » : $R0.$\r$\n$\r$\nFermez-le (enregistrez d'abord votre travail), puis cliquez sur Réessayer.$\r$\n$\r$\nRien n'a encore été modifié : votre ${APP_DISPLAY_NAME} actuel fonctionne toujours."
${LangFileString} FolderInUse "Un fichier de « $INSTDIR » est encore ouvert (une fenêtre de l'Explorateur ou une invite de commandes dans ce dossier, un programme lancé depuis celui-ci ou une analyse antivirus), Windows ne permet donc pas de remplacer l'ancien ${APP_DISPLAY_NAME}.$\r$\n$\r$\nFermez-le, puis cliquez sur Réessayer.$\r$\n$\r$\nRien n'a encore été modifié : votre ${APP_DISPLAY_NAME} actuel fonctionne toujours."
${LangFileString} RemovingOldVersion "Suppression de l'ancienne version (déplacée vers « $R1 »)"
${LangFileString} OldFilesStay "Certains fichiers de l'ancienne version restent dans « $R1 » (en cours d'utilisation) ; la prochaine mise à jour les supprimera."
${LangFileString} SciForgeRunning "SciForge (l'ancien nom de ${APP_DISPLAY_NAME}) est encore ouvert et ne peut donc pas être supprimé.$\r$\n$\r$\nFermez-le, puis cliquez sur OK. Avec Annuler, SciForge reste installé à côté de ${APP_DISPLAY_NAME} (vous pourrez le désinstaller plus tard dans Paramètres > Applications)."
${LangFileString} RemovingSciForge "Suppression de SciForge, l'ancien nom de ${APP_DISPLAY_NAME} (« $R3 ») ; ses réglages sont conservés"

${LangFileString} UnNotInRegistryLabel "${APP_DISPLAY_NAME} est introuvable dans le Registre.$\r$\nLes raccourcis du bureau et du menu Démarrer ne seront pas supprimés."
${LangFileString} UnInstallRunning "Fermez d'abord ${APP_DISPLAY_NAME}."
${LangFileString} UnNotAdminLabel "Vous devez disposer des droits d'administrateur pour désinstaller ${APP_DISPLAY_NAME}."
${LangFileString} UnReallyRemoveLabel "Voulez-vous vraiment supprimer complètement ${APP_DISPLAY_NAME} et tous ses composants ?"
${LangFileString} UnFreeCADPreferencesTitle "Préférences utilisateur de ${APP_DISPLAY_NAME}"
${LangFileString} SecUnPreferencesDescription "Supprime la configuration de ${APP_DISPLAY_NAME}$\r$\n(dossier$\r$\n$\"$AppPre\username\$\r$\n$AppSuff\$\r$\n${APP_DIR_USERDATA}$\"$\r$\n)$\r$\npour vous ou pour tous les utilisateurs (si vous êtes administrateur)."
${LangFileString} DialogUnPreferences "Vous avez choisi de supprimer la configuration utilisateur de ${APP_DISPLAY_NAME}$\r$\n(le dossier ${APP_DIR_USERDATA}, avec ses extensions et ses réglages).$\r$\nLes réglages propres à FreeCAD ne sont pas modifiés.$\r$\nVoulez-vous vraiment continuer ?"
${LangFileString} SecUnProgramFilesDescription "Désinstalle ${APP_DISPLAY_NAME} et tous ses composants."
