/*
FreeCAD Installer Language File
Language: Japanese

FISSION180: Fission 180's own texts (docs/fission180/core-patches.md #13).
*/

!insertmacro LANGFILE_EXT "Japanese"

${LangFileString} TEXT_INSTALL_CURRENTUSER "（現在のユーザー用にインストール）"
${LangFileString} TEXT_WELCOME "このウィザードで $(^NameDA) をインストールします。$\r$\n$\r$\n$_CLICK"
${LangFileString} TEXT_FINISH_WEBSITE "GitHubの ${APP_DISPLAY_NAME} のページを開く"

${LangFileString} SecFileAssocTitle "ファイルの関連付け"
${LangFileString} SecDesktopTitle "デスクトップアイコン"
${LangFileString} SecCoreDescription "${APP_DISPLAY_NAME} のファイルです。"
${LangFileString} SecFileAssocDescription "拡張子が .FCStd のファイルは、ダブルクリックすると ${APP_DISPLAY_NAME} で開きます。既定ではオフです。今後もFreeCADで開く場合は、オフのままにしてください。"
${LangFileString} SecDesktopDescription "デスクトップに ${APP_DISPLAY_NAME} のアイコンを作成します。"

${LangFileString} AlreadyInstalled "${APP_DISPLAY_NAME} ${APP_SERIES_KEY2} は既にインストールされています。$\r$\n既存のバージョンに上書きして ${APP_DISPLAY_NAME} をインストールしますか?"
${LangFileString} NewerInstalled "インストール済みのものより古いバージョンの ${APP_DISPLAY_NAME} をインストールしようとしています。$\r$\n続ける場合は、先に既存の ${APP_DISPLAY_NAME} $OldVersionNumber をアンインストールしてください。"
${LangFileString} NeedsWindows "${APP_DISPLAY_NAME} ${APP_VERSION} にはWindows 10以降が必要です。"
${LangFileString} CheckingSystem "システムを確認しています"
${LangFileString} DirNotEmptyWarning "選択したフォルダー「$INSTDIR」は空ではありません。$\r$\nインストールの前に、中身がすべて削除されます。続けますか?"
${LangFileString} FinishPageRun "${APP_DISPLAY_NAME} を起動"

${LangFileString} ShortcutInfo "${APP_DISPLAY_NAME} - Fusionの操作の流れで使えるパラメトリックCAD"
${LangFileString} WebpageLinkName "GitHubの ${APP_DISPLAY_NAME}"
${LangFileString} ProblemLinkName "${APP_DISPLAY_NAME} の問題を報告"
${LangFileString} DocumentType "${APP_DISPLAY_NAME} ドキュメント"

${LangFileString} CleaningFolder "インストール先のフォルダーを空にしています"
${LangFileString} ExtractingFiles "ファイルを展開しています"
${LangFileString} WritingUninstaller "アンインストーラーを作成しています"
${LangFileString} RemovingFiles "ファイルをアンインストールしています"

${LangFileString} ConnectorRunning "${APP_DISPLAY_NAME} のAIコネクターが動作中です。${APP_DISPLAY_NAME} に接続したAIアプリ（Claude Desktop、Gemini CLI、Claude Code）が ${APP_DISPLAY_NAME} の python.exe を開いているため、ファイルを置き換えられません。$\r$\n$\r$\nコネクターを停止して続けるには「OK」をクリックしてください（AIアプリを次に開くと、再び起動します）。中止するには「キャンセル」をクリックしてください。$\r$\n$\r$\nまだ何も変更されていません。"
${LangFileString} ConnectorName "python.exe（${APP_DISPLAY_NAME} のAIコネクター: 時計の横のアイコンからClaude Desktopを終了するか、Gemini CLIまたはClaude Codeを閉じてください）"
${LangFileString} StillRunning "「$INSTDIR」のプログラムがまだ実行中です: $R0$\r$\n$\r$\n作業を保存して終了してから、「再試行」をクリックしてください。$\r$\n$\r$\nまだ何も変更されていません。今の ${APP_DISPLAY_NAME} はそのまま使えます。"
${LangFileString} FolderInUse "「$INSTDIR」のファイルがまだ開かれています（このフォルダーを開いているエクスプローラーやコマンド プロンプト、ここから起動したプログラム、ウイルススキャンなど）。このため、古い ${APP_DISPLAY_NAME} を置き換えられません。$\r$\n$\r$\n閉じてから「再試行」をクリックしてください。$\r$\n$\r$\nまだ何も変更されていません。今の ${APP_DISPLAY_NAME} はそのまま使えます。"
${LangFileString} RemovingOldVersion "古いバージョンを削除しています（移動先: 「$R1」）"
${LangFileString} OldFilesStay "古いバージョンの一部のファイルは使用中のため「$R1」に残ります。次の更新で削除されます。"
${LangFileString} SciForgeRunning "SciForge（${APP_DISPLAY_NAME} の以前の名前）がまだ開いているため、削除できません。$\r$\n$\r$\n閉じてから「OK」をクリックしてください。「キャンセル」をクリックすると、SciForgeは ${APP_DISPLAY_NAME} と並んでインストールされたまま残ります（後で「設定 > アプリ」からアンインストールできます）。"
${LangFileString} RemovingSciForge "${APP_DISPLAY_NAME} の以前の名前であるSciForgeを削除しています（「$R3」）。設定は残ります"

${LangFileString} UnNotInRegistryLabel "レジストリに ${APP_DISPLAY_NAME} が見つかりません。$\r$\nデスクトップとスタートメニューのショートカットは削除されません。"
${LangFileString} UnInstallRunning "先に ${APP_DISPLAY_NAME} を閉じてください。"
${LangFileString} UnNotAdminLabel "${APP_DISPLAY_NAME} をアンインストールするには管理者権限が必要です。"
${LangFileString} UnReallyRemoveLabel "${APP_DISPLAY_NAME} とそのすべてのコンポーネントを完全に削除しますか?"
${LangFileString} UnFreeCADPreferencesTitle "${APP_DISPLAY_NAME} のユーザー環境設定"
${LangFileString} SecUnPreferencesDescription "${APP_DISPLAY_NAME} の設定$\r$\n（フォルダー$\r$\n$\"$AppPre\username\$\r$\n$AppSuff\$\r$\n${APP_DIR_USERDATA}$\"$\r$\n）を$\r$\n現在のユーザー、または管理者の場合はすべてのユーザーから削除します。"
${LangFileString} DialogUnPreferences "${APP_DISPLAY_NAME} のユーザー設定$\r$\n（${APP_DIR_USERDATA} フォルダーと、その中のアドオンと設定）$\r$\nを削除しようとしています。$\r$\nFreeCAD自体の設定は変更されません。$\r$\n続けますか?"
${LangFileString} SecUnProgramFilesDescription "${APP_DISPLAY_NAME} とそのすべてのコンポーネントをアンインストールします。"
