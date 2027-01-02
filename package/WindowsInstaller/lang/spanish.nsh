/*
FreeCAD Installer Language File
Language: Spanish

FISSION180: Fission 180's own texts (docs/fission180/core-patches.md #13).
*/

!insertmacro LANGFILE_EXT "Spanish"

${LangFileString} TEXT_INSTALL_CURRENTUSER "(instalado para el usuario actual)"
${LangFileString} TEXT_WELCOME "Este asistente le guiará en la instalación de $(^NameDA).$\r$\n$\r$\n$_CLICK"
${LangFileString} TEXT_FINISH_WEBSITE "Abrir la página de ${APP_DISPLAY_NAME} en GitHub"

${LangFileString} SecFileAssocTitle "Asociación de archivos"
${LangFileString} SecDesktopTitle "Icono en el escritorio"
${LangFileString} SecCoreDescription "Los archivos de ${APP_DISPLAY_NAME}."
${LangFileString} SecFileAssocDescription "Los archivos con la extensión .FCStd se abrirán en ${APP_DISPLAY_NAME} al hacer doble clic en ellos. Desactivado de forma predeterminada: déjelo así si FreeCAD debe seguir abriéndolos."
${LangFileString} SecDesktopDescription "Un icono de ${APP_DISPLAY_NAME} en el escritorio."

${LangFileString} AlreadyInstalled "${APP_DISPLAY_NAME} ${APP_SERIES_KEY2} ya está instalado.$\r$\n¿Desea instalar ${APP_DISPLAY_NAME} de todos modos sobre la versión existente?"
${LangFileString} NewerInstalled "Está intentando instalar una versión de ${APP_DISPLAY_NAME} más antigua que la que ya tiene.$\r$\nSi realmente lo desea, desinstale antes ${APP_DISPLAY_NAME} $OldVersionNumber."
${LangFileString} NeedsWindows "${APP_DISPLAY_NAME} ${APP_VERSION} necesita Windows 10 o posterior."
${LangFileString} CheckingSystem "Comprobando el sistema"
${LangFileString} DirNotEmptyWarning "La carpeta seleccionada «$INSTDIR» no está vacía.$\r$\nEl instalador eliminará todo su contenido antes de instalar. ¿Desea continuar?"
${LangFileString} FinishPageRun "Iniciar ${APP_DISPLAY_NAME}"

${LangFileString} ShortcutInfo "${APP_DISPLAY_NAME}: CAD paramétrico con el flujo de trabajo de Fusion"
${LangFileString} WebpageLinkName "${APP_DISPLAY_NAME} en GitHub"
${LangFileString} ProblemLinkName "Informar de un problema de ${APP_DISPLAY_NAME}"
${LangFileString} DocumentType "Documento de ${APP_DISPLAY_NAME}"

${LangFileString} CleaningFolder "Vaciando la carpeta de instalación"
${LangFileString} ExtractingFiles "Extrayendo archivos"
${LangFileString} WritingUninstaller "Creando el desinstalador"
${LangFileString} RemovingFiles "Desinstalando archivos"

${LangFileString} ConnectorRunning "El conector de IA de ${APP_DISPLAY_NAME} está en marcha: una aplicación de IA que usted conectó a ${APP_DISPLAY_NAME} (Claude Desktop, Gemini CLI o Claude Code) mantiene abierto el python.exe de ${APP_DISPLAY_NAME}, por lo que no se pueden reemplazar sus archivos.$\r$\n$\r$\nHaga clic en Aceptar para detener el conector y continuar (la aplicación de IA lo iniciará de nuevo la próxima vez que se abra), o en Cancelar para no seguir.$\r$\n$\r$\nTodavía no se ha cambiado nada."
${LangFileString} ConnectorName "python.exe (el conector de IA de ${APP_DISPLAY_NAME}: cierre Claude Desktop desde su icono junto al reloj, o cierre Gemini CLI o Claude Code)"
${LangFileString} StillRunning "Todavía en ejecución desde «$INSTDIR»: $R0.$\r$\n$\r$\nCiérrelo (guarde antes su trabajo) y haga clic en Reintentar.$\r$\n$\r$\nTodavía no se ha cambiado nada: el ${APP_DISPLAY_NAME} que tiene sigue funcionando."
${LangFileString} FolderInUse "Un archivo de «$INSTDIR» sigue abierto (una ventana del Explorador o un símbolo del sistema en esa carpeta, un programa iniciado desde ella o un análisis antivirus), por lo que Windows no permite reemplazar el ${APP_DISPLAY_NAME} anterior.$\r$\n$\r$\nCiérrelo y haga clic en Reintentar.$\r$\n$\r$\nTodavía no se ha cambiado nada: el ${APP_DISPLAY_NAME} que tiene sigue funcionando."
${LangFileString} RemovingOldVersion "Eliminando la versión anterior (movida a «$R1»)"
${LangFileString} OldFilesStay "Algunos archivos de la versión anterior quedan en «$R1» (en uso); la próxima actualización los eliminará."
${LangFileString} SciForgeRunning "SciForge (el nombre anterior de ${APP_DISPLAY_NAME}) sigue abierto, por lo que no se puede eliminar.$\r$\n$\r$\nCiérrelo y haga clic en Aceptar. Con Cancelar, SciForge sigue instalado junto a ${APP_DISPLAY_NAME} (puede desinstalarlo más tarde en Configuración > Aplicaciones)."
${LangFileString} RemovingSciForge "Eliminando SciForge, el nombre anterior de ${APP_DISPLAY_NAME} («$R3»); sus ajustes se conservan"

${LangFileString} UnNotInRegistryLabel "No se encuentra ${APP_DISPLAY_NAME} en el Registro.$\r$\nNo se eliminarán los accesos directos del escritorio ni del menú Inicio."
${LangFileString} UnInstallRunning "Cierre primero ${APP_DISPLAY_NAME}."
${LangFileString} UnNotAdminLabel "Necesita permisos de administrador para desinstalar ${APP_DISPLAY_NAME}."
${LangFileString} UnReallyRemoveLabel "¿Seguro que desea eliminar por completo ${APP_DISPLAY_NAME} y todos sus componentes?"
${LangFileString} UnFreeCADPreferencesTitle "Preferencias de usuario de ${APP_DISPLAY_NAME}"
${LangFileString} SecUnPreferencesDescription "Elimina la configuración de ${APP_DISPLAY_NAME}$\r$\n(carpeta$\r$\n$\"$AppPre\username\$\r$\n$AppSuff\$\r$\n${APP_DIR_USERDATA}$\"$\r$\n)$\r$\npara usted o para todos los usuarios (si es administrador)."
${LangFileString} DialogUnPreferences "Ha elegido eliminar la configuración de usuario de ${APP_DISPLAY_NAME}$\r$\n(la carpeta ${APP_DIR_USERDATA}, con sus complementos y ajustes).$\r$\nLos ajustes propios de FreeCAD no se modifican.$\r$\n¿Seguro que desea continuar?"
${LangFileString} SecUnProgramFilesDescription "Desinstala ${APP_DISPLAY_NAME} y todos sus componentes."
