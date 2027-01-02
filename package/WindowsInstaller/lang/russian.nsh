/*
FreeCAD Installer Language File
Language: Russian

FISSION180: Fission 180's own texts (docs/fission180/core-patches.md #13).
*/

!insertmacro LANGFILE_EXT "Russian"

${LangFileString} TEXT_INSTALL_CURRENTUSER "(установлено для текущего пользователя)"
${LangFileString} TEXT_WELCOME "Этот мастер поможет установить $(^NameDA).$\r$\n$\r$\n$_CLICK"
${LangFileString} TEXT_FINISH_WEBSITE "Открыть страницу ${APP_DISPLAY_NAME} на GitHub"

${LangFileString} SecFileAssocTitle "Сопоставление файлов"
${LangFileString} SecDesktopTitle "Значок на рабочем столе"
${LangFileString} SecCoreDescription "Файлы ${APP_DISPLAY_NAME}."
${LangFileString} SecFileAssocDescription "Файлы с расширением .FCStd будут открываться двойным щелчком в ${APP_DISPLAY_NAME}. По умолчанию выключено: оставьте так, если их по-прежнему должен открывать FreeCAD."
${LangFileString} SecDesktopDescription "Значок ${APP_DISPLAY_NAME} на рабочем столе."

${LangFileString} AlreadyInstalled "${APP_DISPLAY_NAME} ${APP_SERIES_KEY2} уже установлен.$\r$\nВсё равно установить ${APP_DISPLAY_NAME} поверх существующей версии?"
${LangFileString} NewerInstalled "Устанавливаемая версия ${APP_DISPLAY_NAME} старше уже установленной.$\r$\nЕсли это действительно нужно, сначала удалите ${APP_DISPLAY_NAME} $OldVersionNumber."
${LangFileString} NeedsWindows "Для ${APP_DISPLAY_NAME} ${APP_VERSION} требуется Windows 10 или новее."
${LangFileString} CheckingSystem "Проверка системы"
${LangFileString} DirNotEmptyWarning "Выбранная папка «$INSTDIR» не пуста.$\r$\nПеред установкой всё её содержимое будет удалено. Продолжить?"
${LangFileString} FinishPageRun "Запустить ${APP_DISPLAY_NAME}"

${LangFileString} ShortcutInfo "${APP_DISPLAY_NAME} — параметрическая САПР с порядком работы как в Fusion"
${LangFileString} WebpageLinkName "${APP_DISPLAY_NAME} на GitHub"
${LangFileString} ProblemLinkName "Сообщить о проблеме ${APP_DISPLAY_NAME}"
${LangFileString} DocumentType "Документ ${APP_DISPLAY_NAME}"

${LangFileString} CleaningFolder "Очистка папки установки"
${LangFileString} ExtractingFiles "Извлечение файлов"
${LangFileString} WritingUninstaller "Создание программы удаления"
${LangFileString} RemovingFiles "Удаление файлов"

${LangFileString} ConnectorRunning "Работает ИИ-коннектор ${APP_DISPLAY_NAME}: ИИ-приложение, которое вы подключили к ${APP_DISPLAY_NAME} (Claude Desktop, Gemini CLI или Claude Code), держит открытым файл python.exe из ${APP_DISPLAY_NAME}, поэтому заменить файлы нельзя.$\r$\n$\r$\nНажмите «ОК», чтобы остановить коннектор и продолжить (ИИ-приложение запустит его снова при следующем открытии), или «Отмена», чтобы остановиться здесь.$\r$\n$\r$\nПока ничего не изменено."
${LangFileString} ConnectorName "python.exe (ИИ-коннектор ${APP_DISPLAY_NAME}: закройте Claude Desktop через его значок возле часов либо закройте Gemini CLI или Claude Code)"
${LangFileString} StillRunning "Всё ещё работает из папки «$INSTDIR»: $R0.$\r$\n$\r$\nСохраните работу, закройте программу и нажмите «Повтор».$\r$\n$\r$\nПока ничего не изменено: установленный ${APP_DISPLAY_NAME} по-прежнему работает."
${LangFileString} FolderInUse "Файл в папке «$INSTDIR» всё ещё открыт (окно Проводника или командная строка в этой папке, запущенная из неё программа или проверка на вирусы), поэтому Windows не даёт заменить старую версию ${APP_DISPLAY_NAME}.$\r$\n$\r$\nЗакройте его и нажмите «Повтор».$\r$\n$\r$\nПока ничего не изменено: установленный ${APP_DISPLAY_NAME} по-прежнему работает."
${LangFileString} RemovingOldVersion "Удаление старой версии (перемещена в «$R1»)"
${LangFileString} OldFilesStay "Некоторые файлы старой версии остались в «$R1» (они используются); их удалит следующее обновление."
${LangFileString} SciForgeRunning "SciForge (прежнее название ${APP_DISPLAY_NAME}) всё ещё открыт, поэтому удалить его нельзя.$\r$\n$\r$\nЗакройте его и нажмите «ОК». При нажатии «Отмена» SciForge останется установленным рядом с ${APP_DISPLAY_NAME} (его можно удалить позже: Параметры > Приложения)."
${LangFileString} RemovingSciForge "Удаление SciForge, прежнего названия ${APP_DISPLAY_NAME} («$R3»); его настройки сохраняются"

${LangFileString} UnNotInRegistryLabel "Не удалось найти ${APP_DISPLAY_NAME} в реестре.$\r$\nЯрлыки на рабочем столе и в меню «Пуск» не будут удалены."
${LangFileString} UnInstallRunning "Сначала закройте ${APP_DISPLAY_NAME}."
${LangFileString} UnNotAdminLabel "Для удаления ${APP_DISPLAY_NAME} нужны права администратора."
${LangFileString} UnReallyRemoveLabel "Полностью удалить ${APP_DISPLAY_NAME} и все его компоненты?"
${LangFileString} UnFreeCADPreferencesTitle "Пользовательские настройки ${APP_DISPLAY_NAME}"
${LangFileString} SecUnPreferencesDescription "Удаляет настройки ${APP_DISPLAY_NAME}$\r$\n(папка$\r$\n$\"$AppPre\username\$\r$\n$AppSuff\$\r$\n${APP_DIR_USERDATA}$\"$\r$\n)$\r$\nдля вас или для всех пользователей (если вы администратор)."
${LangFileString} DialogUnPreferences "Выбрано удаление пользовательских настроек ${APP_DISPLAY_NAME}$\r$\n(папка ${APP_DIR_USERDATA} с дополнениями и настройками).$\r$\nНастройки самого FreeCAD не затрагиваются.$\r$\nПродолжить?"
${LangFileString} SecUnProgramFilesDescription "Удаляет ${APP_DISPLAY_NAME} и все его компоненты."
