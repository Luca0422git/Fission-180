/*
FreeCAD Installer Language File
Language: English

FISSION180: Fission 180's own texts; every other language has the same ones (docs/fission180/core-patches.md #13).
*/

!insertmacro LANGFILE_EXT "English"

${LangFileString} TEXT_INSTALL_CURRENTUSER "(Installed for Current User)"
${LangFileString} TEXT_WELCOME "This wizard will guide you through the installation of $(^NameDA).$\r$\n$\r$\n$_CLICK"
${LangFileString} TEXT_FINISH_WEBSITE "Open the ${APP_DISPLAY_NAME} page on GitHub"

${LangFileString} SecFileAssocTitle "File associations"
${LangFileString} SecDesktopTitle "Desktop icon"
${LangFileString} SecCoreDescription "The ${APP_DISPLAY_NAME} files."
${LangFileString} SecFileAssocDescription "Files with a .FCStd extension will open in ${APP_DISPLAY_NAME} when double-clicked. Off by default: leave it off if FreeCAD should keep opening them."
${LangFileString} SecDesktopDescription "A ${APP_DISPLAY_NAME} icon on the desktop."

${LangFileString} AlreadyInstalled "${APP_DISPLAY_NAME} ${APP_SERIES_KEY2} is already installed!$\r$\nDo you nevertheless want to install ${APP_DISPLAY_NAME} over the existing version?"
${LangFileString} NewerInstalled "You are trying to install an older version of ${APP_DISPLAY_NAME} than what you have installed.$\r$\nIf you really want this, you must uninstall the existing ${APP_DISPLAY_NAME} $OldVersionNumber before."
${LangFileString} NeedsWindows "${APP_DISPLAY_NAME} ${APP_VERSION} requires Windows 10 or newer."
${LangFileString} CheckingSystem "Checking system"
${LangFileString} DirNotEmptyWarning "The selected folder '$INSTDIR' is not empty.$\r$\nThe installer will remove all its content before installing. Continue?"
${LangFileString} FinishPageRun "Launch ${APP_DISPLAY_NAME}"

${LangFileString} ShortcutInfo "${APP_DISPLAY_NAME} - Parametric CAD with the Fusion workflow"
${LangFileString} WebpageLinkName "${APP_DISPLAY_NAME} on GitHub"
${LangFileString} ProblemLinkName "Report a ${APP_DISPLAY_NAME} problem"
${LangFileString} DocumentType "${APP_DISPLAY_NAME} Document"

${LangFileString} CleaningFolder "Cleaning install folder"
${LangFileString} ExtractingFiles "Extracting files"
${LangFileString} WritingUninstaller "Writing uninstaller"
${LangFileString} RemovingFiles "Uninstalling files"

${LangFileString} ConnectorRunning "${APP_DISPLAY_NAME}'s AI connector is running: an AI app you connected to ${APP_DISPLAY_NAME} (Claude Desktop, Gemini CLI or Claude Code) keeps ${APP_DISPLAY_NAME}'s python.exe open, so its files cannot be replaced.$\r$\n$\r$\nClick OK to stop the connector and go on (the AI app starts it again the next time it opens), or Cancel to stop here.$\r$\n$\r$\nNothing has been changed yet."
${LangFileString} ConnectorName "python.exe (${APP_DISPLAY_NAME}'s AI connector: quit Claude Desktop from its icon by the clock, or close Gemini CLI or Claude Code)"
${LangFileString} StillRunning "Still running from '$INSTDIR': $R0.$\r$\n$\r$\nClose it (save your work first), then click Retry.$\r$\n$\r$\nNothing has been changed yet: the ${APP_DISPLAY_NAME} you have still works."
${LangFileString} FolderInUse "A file in '$INSTDIR' is still open (an Explorer window or a command prompt in that folder, a program started from it, or a virus scan), so Windows does not let the old ${APP_DISPLAY_NAME} be replaced.$\r$\n$\r$\nClose it, then click Retry.$\r$\n$\r$\nNothing has been changed yet: the ${APP_DISPLAY_NAME} you have still works."
${LangFileString} RemovingOldVersion "Removing the old version (moved to '$R1')"
${LangFileString} OldFilesStay "Some files of the old version stay in '$R1' (in use); the next update removes them."
${LangFileString} SciForgeRunning "SciForge (${APP_DISPLAY_NAME}'s old name) is still open, so it cannot be removed.$\r$\n$\r$\nClose it, then click OK. Cancel keeps SciForge installed next to ${APP_DISPLAY_NAME} (you can uninstall it later in Settings > Apps)."
${LangFileString} RemovingSciForge "Removing SciForge, ${APP_DISPLAY_NAME}'s old name ('$R3'); its settings stay"

${LangFileString} UnNotInRegistryLabel "Unable to find ${APP_DISPLAY_NAME} in the registry.$\r$\nShortcuts on the desktop and in the Start Menu will not be removed."
${LangFileString} UnInstallRunning "You must close ${APP_DISPLAY_NAME} first!"
${LangFileString} UnNotAdminLabel "You must have administrator privileges to uninstall ${APP_DISPLAY_NAME}!"
${LangFileString} UnReallyRemoveLabel "Are you sure you want to completely remove ${APP_DISPLAY_NAME} and all of its components?"
${LangFileString} UnFreeCADPreferencesTitle "${APP_DISPLAY_NAME}'s user preferences"
${LangFileString} SecUnPreferencesDescription "Deletes ${APP_DISPLAY_NAME}'s configuration$\r$\n(folder$\r$\n$\"$AppPre\username\$\r$\n$AppSuff\$\r$\n${APP_DIR_USERDATA}$\"$\r$\n)$\r$\nfor you or for all users (if you are admin)."
${LangFileString} DialogUnPreferences "You chose to delete the ${APP_DISPLAY_NAME} user configuration$\r$\n(the ${APP_DIR_USERDATA} folder, with its add-ons and settings).$\r$\nFreeCAD's own settings are not touched.$\r$\nAre you sure you want to proceed?"
${LangFileString} SecUnProgramFilesDescription "Uninstall ${APP_DISPLAY_NAME} and all of its components."
