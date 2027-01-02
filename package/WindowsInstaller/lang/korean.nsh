/*
FreeCAD Installer Language File
Language: Korean

FISSION180: Fission 180's own texts (docs/fission180/core-patches.md #13).
*/

!insertmacro LANGFILE_EXT "Korean"

${LangFileString} TEXT_INSTALL_CURRENTUSER "(현재 사용자용으로 설치됨)"
${LangFileString} TEXT_WELCOME "이 마법사가 $(^NameDA) 설치 과정을 안내합니다.$\r$\n$\r$\n$_CLICK"
${LangFileString} TEXT_FINISH_WEBSITE "GitHub의 ${APP_DISPLAY_NAME} 페이지 열기"

${LangFileString} SecFileAssocTitle "파일 연결"
${LangFileString} SecDesktopTitle "바탕 화면 아이콘"
${LangFileString} SecCoreDescription "${APP_DISPLAY_NAME} 프로그램 파일입니다."
${LangFileString} SecFileAssocDescription "확장자가 .FCStd인 파일을 두 번 클릭하면 ${APP_DISPLAY_NAME}에서 열립니다. 기본값은 꺼짐입니다. FreeCAD에서 계속 열려면 꺼진 상태로 두세요."
${LangFileString} SecDesktopDescription "바탕 화면에 ${APP_DISPLAY_NAME} 아이콘을 만듭니다."

${LangFileString} AlreadyInstalled "${APP_DISPLAY_NAME} ${APP_SERIES_KEY2} 버전이 이미 설치되어 있습니다.$\r$\n그래도 기존 버전 위에 ${APP_DISPLAY_NAME} 프로그램을 설치할까요?"
${LangFileString} NewerInstalled "설치된 버전보다 오래된 ${APP_DISPLAY_NAME} 버전을 설치하려고 합니다.$\r$\n그래도 설치하려면 먼저 기존 ${APP_DISPLAY_NAME} $OldVersionNumber 버전을 제거하세요."
${LangFileString} NeedsWindows "${APP_DISPLAY_NAME} ${APP_VERSION} 버전에는 Windows 10 이상이 필요합니다."
${LangFileString} CheckingSystem "시스템 확인 중"
${LangFileString} DirNotEmptyWarning "선택한 폴더 “$INSTDIR”이(가) 비어 있지 않습니다.$\r$\n설치하기 전에 폴더의 모든 내용이 삭제됩니다. 계속할까요?"
${LangFileString} FinishPageRun "${APP_DISPLAY_NAME} 실행"

${LangFileString} ShortcutInfo "${APP_DISPLAY_NAME} - Fusion 작업 방식의 파라메트릭 CAD"
${LangFileString} WebpageLinkName "GitHub의 ${APP_DISPLAY_NAME}"
${LangFileString} ProblemLinkName "${APP_DISPLAY_NAME} 문제 신고"
${LangFileString} DocumentType "${APP_DISPLAY_NAME} 문서"

${LangFileString} CleaningFolder "설치 폴더를 정리하는 중"
${LangFileString} ExtractingFiles "파일 압축을 푸는 중"
${LangFileString} WritingUninstaller "제거 프로그램을 만드는 중"
${LangFileString} RemovingFiles "파일을 제거하는 중"

${LangFileString} ConnectorRunning "${APP_DISPLAY_NAME} AI 커넥터가 실행 중입니다. ${APP_DISPLAY_NAME}에 연결한 AI 앱(Claude Desktop, Gemini CLI 또는 Claude Code)이 ${APP_DISPLAY_NAME}의 python.exe를 사용하고 있어 파일을 바꿀 수 없습니다.$\r$\n$\r$\n커넥터를 중지하고 계속하려면 확인을 클릭하세요(AI 앱을 다음에 열면 다시 시작됩니다). 여기서 멈추려면 취소를 클릭하세요.$\r$\n$\r$\n아직 변경된 내용이 없습니다."
${LangFileString} ConnectorName "python.exe(${APP_DISPLAY_NAME} AI 커넥터: 시계 옆 아이콘에서 Claude Desktop을 종료하거나 Gemini CLI 또는 Claude Code를 닫으세요)"
${LangFileString} StillRunning "“$INSTDIR”에서 아직 실행 중: $R0$\r$\n$\r$\n먼저 작업을 저장하고 프로그램을 닫은 다음 다시 시도를 클릭하세요.$\r$\n$\r$\n아직 변경된 내용이 없습니다. 기존 ${APP_DISPLAY_NAME} 프로그램은 그대로 작동합니다."
${LangFileString} FolderInUse "“$INSTDIR”의 파일이 아직 열려 있어(이 폴더를 연 탐색기 창이나 명령 프롬프트, 이 폴더에서 시작한 프로그램 또는 바이러스 검사) Windows에서 이전 ${APP_DISPLAY_NAME} 프로그램을 바꿀 수 없습니다.$\r$\n$\r$\n닫은 다음 다시 시도를 클릭하세요.$\r$\n$\r$\n아직 변경된 내용이 없습니다. 기존 ${APP_DISPLAY_NAME} 프로그램은 그대로 작동합니다."
${LangFileString} RemovingOldVersion "이전 버전을 제거하는 중(이동한 위치: “$R1”)"
${LangFileString} OldFilesStay "이전 버전의 일부 파일이 사용 중이어서 “$R1”에 남습니다. 다음 업데이트에서 제거됩니다."
${LangFileString} SciForgeRunning "SciForge(${APP_DISPLAY_NAME}의 이전 이름)가 아직 열려 있어 제거할 수 없습니다.$\r$\n$\r$\n닫은 다음 확인을 클릭하세요. 취소를 클릭하면 SciForge가 ${APP_DISPLAY_NAME}과 함께 설치된 상태로 남습니다(나중에 설정 > 앱에서 제거할 수 있습니다)."
${LangFileString} RemovingSciForge "${APP_DISPLAY_NAME}의 이전 이름인 SciForge를 제거하는 중(“$R3”), 설정은 유지됩니다"

${LangFileString} UnNotInRegistryLabel "레지스트리에서 ${APP_DISPLAY_NAME} 항목을 찾을 수 없습니다.$\r$\n바탕 화면과 시작 메뉴의 바로 가기는 제거되지 않습니다."
${LangFileString} UnInstallRunning "먼저 ${APP_DISPLAY_NAME} 프로그램을 닫으세요."
${LangFileString} UnNotAdminLabel "${APP_DISPLAY_NAME} 프로그램을 제거하려면 관리자 권한이 필요합니다."
${LangFileString} UnReallyRemoveLabel "${APP_DISPLAY_NAME} 프로그램과 모든 구성요소를 완전히 제거할까요?"
${LangFileString} UnFreeCADPreferencesTitle "${APP_DISPLAY_NAME} 사용자 환경설정"
${LangFileString} SecUnPreferencesDescription "${APP_DISPLAY_NAME} 설정$\r$\n(폴더$\r$\n$\"$AppPre\username\$\r$\n$AppSuff\$\r$\n${APP_DIR_USERDATA}$\"$\r$\n)을$\r$\n현재 사용자 또는 모든 사용자(관리자인 경우)에게서 삭제합니다."
${LangFileString} DialogUnPreferences "${APP_DISPLAY_NAME} 사용자 설정$\r$\n(${APP_DIR_USERDATA} 폴더와 그 안의 애드온 및 설정)을$\r$\n삭제하도록 선택했습니다.$\r$\nFreeCAD 자체 설정은 변경되지 않습니다.$\r$\n계속할까요?"
${LangFileString} SecUnProgramFilesDescription "${APP_DISPLAY_NAME} 프로그램과 모든 구성요소를 제거합니다."
