/*
FreeCAD Installer Language File
Language: Portuguese (Brazil)

FISSION180: Fission 180's own texts (docs/fission180/core-patches.md #13).
*/

!insertmacro LANGFILE_EXT "PortugueseBR"

${LangFileString} TEXT_INSTALL_CURRENTUSER "(instalado para o usuário atual)"
${LangFileString} TEXT_WELCOME "Este assistente guiará você na instalação do $(^NameDA).$\r$\n$\r$\n$_CLICK"
${LangFileString} TEXT_FINISH_WEBSITE "Abrir a página do ${APP_DISPLAY_NAME} no GitHub"

${LangFileString} SecFileAssocTitle "Associações de arquivos"
${LangFileString} SecDesktopTitle "Ícone na área de trabalho"
${LangFileString} SecCoreDescription "Os arquivos do ${APP_DISPLAY_NAME}."
${LangFileString} SecFileAssocDescription "Arquivos com a extensão .FCStd serão abertos no ${APP_DISPLAY_NAME} com um clique duplo. Desativado por padrão: deixe assim se o FreeCAD deve continuar abrindo esses arquivos."
${LangFileString} SecDesktopDescription "Um ícone do ${APP_DISPLAY_NAME} na área de trabalho."

${LangFileString} AlreadyInstalled "O ${APP_DISPLAY_NAME} ${APP_SERIES_KEY2} já está instalado.$\r$\nDeseja mesmo assim instalar o ${APP_DISPLAY_NAME} sobre a versão existente?"
${LangFileString} NewerInstalled "Você está tentando instalar uma versão do ${APP_DISPLAY_NAME} mais antiga que a já instalada.$\r$\nSe é isso mesmo que deseja, desinstale antes o ${APP_DISPLAY_NAME} $OldVersionNumber."
${LangFileString} NeedsWindows "O ${APP_DISPLAY_NAME} ${APP_VERSION} requer o Windows 10 ou mais recente."
${LangFileString} CheckingSystem "Verificando o sistema"
${LangFileString} DirNotEmptyWarning "A pasta selecionada $\"$INSTDIR$\" não está vazia.$\r$\nO instalador removerá todo o conteúdo dela antes de instalar. Continuar?"
${LangFileString} FinishPageRun "Iniciar o ${APP_DISPLAY_NAME}"

${LangFileString} ShortcutInfo "${APP_DISPLAY_NAME}: CAD paramétrico com o fluxo de trabalho do Fusion"
${LangFileString} WebpageLinkName "${APP_DISPLAY_NAME} no GitHub"
${LangFileString} ProblemLinkName "Relatar um problema do ${APP_DISPLAY_NAME}"
${LangFileString} DocumentType "Documento do ${APP_DISPLAY_NAME}"

${LangFileString} CleaningFolder "Limpando a pasta de instalação"
${LangFileString} ExtractingFiles "Extraindo arquivos"
${LangFileString} WritingUninstaller "Criando o desinstalador"
${LangFileString} RemovingFiles "Desinstalando arquivos"

${LangFileString} ConnectorRunning "O conector de IA do ${APP_DISPLAY_NAME} está em execução: um aplicativo de IA que você conectou ao ${APP_DISPLAY_NAME} (Claude Desktop, Gemini CLI ou Claude Code) mantém aberto o python.exe do ${APP_DISPLAY_NAME}, por isso os arquivos não podem ser substituídos.$\r$\n$\r$\nClique em OK para parar o conector e continuar (o aplicativo de IA o inicia de novo na próxima vez que for aberto) ou em Cancelar para parar aqui.$\r$\n$\r$\nNada foi alterado até agora."
${LangFileString} ConnectorName "python.exe (o conector de IA do ${APP_DISPLAY_NAME}: feche o Claude Desktop pelo ícone ao lado do relógio, ou feche o Gemini CLI ou o Claude Code)"
${LangFileString} StillRunning "Ainda em execução a partir de $\"$INSTDIR$\": $R0.$\r$\n$\r$\nFeche-o (salve antes o seu trabalho) e clique em Repetir.$\r$\n$\r$\nNada foi alterado até agora: o ${APP_DISPLAY_NAME} que você tem continua funcionando."
${LangFileString} FolderInUse "Um arquivo em $\"$INSTDIR$\" ainda está aberto (uma janela do Explorador ou um prompt de comando nessa pasta, um programa iniciado a partir dela ou uma verificação de vírus), por isso o Windows não permite substituir o ${APP_DISPLAY_NAME} antigo.$\r$\n$\r$\nFeche-o e clique em Repetir.$\r$\n$\r$\nNada foi alterado até agora: o ${APP_DISPLAY_NAME} que você tem continua funcionando."
${LangFileString} RemovingOldVersion "Removendo a versão antiga (movida para $\"$R1$\")"
${LangFileString} OldFilesStay "Alguns arquivos da versão antiga permanecem em $\"$R1$\" (em uso); a próxima atualização os remove."
${LangFileString} SciForgeRunning "O SciForge (o antigo nome do ${APP_DISPLAY_NAME}) ainda está aberto, por isso não pode ser removido.$\r$\n$\r$\nFeche-o e clique em OK. Com Cancelar, o SciForge continua instalado ao lado do ${APP_DISPLAY_NAME} (você pode desinstalá-lo depois em Configurações > Aplicativos)."
${LangFileString} RemovingSciForge "Removendo o SciForge, o antigo nome do ${APP_DISPLAY_NAME} ($\"$R3$\"); as configurações dele são mantidas"

${LangFileString} UnNotInRegistryLabel "Não foi possível encontrar o ${APP_DISPLAY_NAME} no Registro.$\r$\nOs atalhos na área de trabalho e no menu Iniciar não serão removidos."
${LangFileString} UnInstallRunning "Feche o ${APP_DISPLAY_NAME} primeiro."
${LangFileString} UnNotAdminLabel "É preciso ter privilégios de administrador para desinstalar o ${APP_DISPLAY_NAME}."
${LangFileString} UnReallyRemoveLabel "Tem certeza de que deseja remover completamente o ${APP_DISPLAY_NAME} e todos os seus componentes?"
${LangFileString} UnFreeCADPreferencesTitle "Preferências de usuário do ${APP_DISPLAY_NAME}"
${LangFileString} SecUnPreferencesDescription "Exclui a configuração do ${APP_DISPLAY_NAME}$\r$\n(pasta$\r$\n$\"$AppPre\username\$\r$\n$AppSuff\$\r$\n${APP_DIR_USERDATA}$\"$\r$\n)$\r$\npara você ou para todos os usuários (se você for administrador)."
${LangFileString} DialogUnPreferences "Você escolheu excluir a configuração de usuário do ${APP_DISPLAY_NAME}$\r$\n(a pasta ${APP_DIR_USERDATA}, com seus complementos e configurações).$\r$\nAs configurações do próprio FreeCAD não são alteradas.$\r$\nTem certeza de que deseja continuar?"
${LangFileString} SecUnProgramFilesDescription "Desinstala o ${APP_DISPLAY_NAME} e todos os seus componentes."
