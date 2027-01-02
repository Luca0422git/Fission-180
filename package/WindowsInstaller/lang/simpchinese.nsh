/*
FreeCAD Installer Language File
Language: Chinese (Simplified)

FISSION180: Fission 180's own texts (docs/fission180/core-patches.md #13).
*/

!insertmacro LANGFILE_EXT "SimpChinese"

${LangFileString} TEXT_INSTALL_CURRENTUSER "（为当前用户安装）"
${LangFileString} TEXT_WELCOME "此向导将引导您完成 $(^NameDA) 的安装。$\r$\n$\r$\n$_CLICK"
${LangFileString} TEXT_FINISH_WEBSITE "打开 ${APP_DISPLAY_NAME} 的 GitHub 页面"

${LangFileString} SecFileAssocTitle "文件关联"
${LangFileString} SecDesktopTitle "桌面图标"
${LangFileString} SecCoreDescription "${APP_DISPLAY_NAME} 的程序文件。"
${LangFileString} SecFileAssocDescription "双击扩展名为 .FCStd 的文件时将用 ${APP_DISPLAY_NAME} 打开。默认关闭：如果希望仍由 FreeCAD 打开这些文件，请保持关闭。"
${LangFileString} SecDesktopDescription "桌面上的 ${APP_DISPLAY_NAME} 图标。"

${LangFileString} AlreadyInstalled "${APP_DISPLAY_NAME} ${APP_SERIES_KEY2} 已安装。$\r$\n仍要在现有版本上安装 ${APP_DISPLAY_NAME} 吗？"
${LangFileString} NewerInstalled "您要安装的 ${APP_DISPLAY_NAME} 版本比已安装的版本旧。$\r$\n如果确实需要，请先卸载现有的 ${APP_DISPLAY_NAME} $OldVersionNumber。"
${LangFileString} NeedsWindows "${APP_DISPLAY_NAME} ${APP_VERSION} 需要 Windows 10 或更高版本。"
${LangFileString} CheckingSystem "正在检查系统"
${LangFileString} DirNotEmptyWarning "所选文件夹“$INSTDIR”不为空。$\r$\n安装程序会在安装前删除其中的所有内容。是否继续？"
${LangFileString} FinishPageRun "启动 ${APP_DISPLAY_NAME}"

${LangFileString} ShortcutInfo "${APP_DISPLAY_NAME} - 采用 Fusion 工作流程的参数化 CAD"
${LangFileString} WebpageLinkName "GitHub 上的 ${APP_DISPLAY_NAME}"
${LangFileString} ProblemLinkName "报告 ${APP_DISPLAY_NAME} 的问题"
${LangFileString} DocumentType "${APP_DISPLAY_NAME} 文档"

${LangFileString} CleaningFolder "正在清理安装文件夹"
${LangFileString} ExtractingFiles "正在解压文件"
${LangFileString} WritingUninstaller "正在写入卸载程序"
${LangFileString} RemovingFiles "正在卸载文件"

${LangFileString} ConnectorRunning "${APP_DISPLAY_NAME} 的 AI 连接器正在运行：您连接到 ${APP_DISPLAY_NAME} 的 AI 应用（Claude Desktop、Gemini CLI 或 Claude Code）占用了 ${APP_DISPLAY_NAME} 的 python.exe，因此无法替换其文件。$\r$\n$\r$\n单击“确定”停止连接器并继续（AI 应用下次打开时会重新启动它），或单击“取消”停止安装。$\r$\n$\r$\n目前未做任何更改。"
${LangFileString} ConnectorName "python.exe（${APP_DISPLAY_NAME} 的 AI 连接器：请通过时钟旁的图标退出 Claude Desktop，或关闭 Gemini CLI 或 Claude Code）"
${LangFileString} StillRunning "仍有程序从“$INSTDIR”运行：$R0。$\r$\n$\r$\n请将其关闭（先保存您的工作），然后单击“重试”。$\r$\n$\r$\n目前未做任何更改：现有的 ${APP_DISPLAY_NAME} 仍可使用。"
${LangFileString} FolderInUse "“$INSTDIR”中的某个文件仍处于打开状态（该文件夹的资源管理器窗口或命令提示符、从中启动的程序，或病毒扫描），因此 Windows 不允许替换旧的 ${APP_DISPLAY_NAME}。$\r$\n$\r$\n请将其关闭，然后单击“重试”。$\r$\n$\r$\n目前未做任何更改：现有的 ${APP_DISPLAY_NAME} 仍可使用。"
${LangFileString} RemovingOldVersion "正在移除旧版本（已移至“$R1”）"
${LangFileString} OldFilesStay "旧版本的部分文件仍留在“$R1”中（正在使用）；下次更新时会将其移除。"
${LangFileString} SciForgeRunning "SciForge（${APP_DISPLAY_NAME} 的旧名称）仍处于打开状态，因此无法移除。$\r$\n$\r$\n请将其关闭，然后单击“确定”。单击“取消”则保留 SciForge，与 ${APP_DISPLAY_NAME} 并存（以后可在“设置 > 应用”中卸载）。"
${LangFileString} RemovingSciForge "正在移除 SciForge，即 ${APP_DISPLAY_NAME} 的旧名称（“$R3”）；其设置会保留"

${LangFileString} UnNotInRegistryLabel "在注册表中找不到 ${APP_DISPLAY_NAME}。$\r$\n桌面和“开始”菜单中的快捷方式不会被移除。"
${LangFileString} UnInstallRunning "请先关闭 ${APP_DISPLAY_NAME}。"
${LangFileString} UnNotAdminLabel "卸载 ${APP_DISPLAY_NAME} 需要管理员权限。"
${LangFileString} UnReallyRemoveLabel "确定要彻底移除 ${APP_DISPLAY_NAME} 及其所有组件吗？"
${LangFileString} UnFreeCADPreferencesTitle "${APP_DISPLAY_NAME} 的用户首选项"
${LangFileString} SecUnPreferencesDescription "删除 ${APP_DISPLAY_NAME} 的配置$\r$\n（文件夹$\r$\n$\"$AppPre\username\$\r$\n$AppSuff\$\r$\n${APP_DIR_USERDATA}$\"$\r$\n），$\r$\n仅限您自己或所有用户（如果您是管理员）。"
${LangFileString} DialogUnPreferences "您选择了删除 ${APP_DISPLAY_NAME} 的用户配置$\r$\n（${APP_DIR_USERDATA} 文件夹及其中的附加组件和设置）。$\r$\nFreeCAD 自己的设置不受影响。$\r$\n确定要继续吗？"
${LangFileString} SecUnProgramFilesDescription "卸载 ${APP_DISPLAY_NAME} 及其所有组件。"
