/*
FreeCAD Installer Language File
Language: Arabic

FISSION180: Fission 180's own texts (docs/fission180/core-patches.md #13).
*/

!insertmacro LANGFILE_EXT "Arabic"

${LangFileString} TEXT_INSTALL_CURRENTUSER "(مثبت للمستخدم الحالي)"
${LangFileString} TEXT_WELCOME "سيرشدك هذا المعالج خلال تثبيت $(^NameDA).$\r$\n$\r$\n$_CLICK"
${LangFileString} TEXT_FINISH_WEBSITE "فتح صفحة ${APP_DISPLAY_NAME} على GitHub"

${LangFileString} SecFileAssocTitle "اقترانات الملفات"
${LangFileString} SecDesktopTitle "أيقونة سطح المكتب"
${LangFileString} SecCoreDescription "ملفات ${APP_DISPLAY_NAME}."
${LangFileString} SecFileAssocDescription "ستُفتح الملفات ذات الامتداد FCStd في ${APP_DISPLAY_NAME} عند النقر المزدوج فوقها. الخيار معطل افتراضيًا: اتركه معطلًا إذا أردت أن يستمر FreeCAD في فتحها."
${LangFileString} SecDesktopDescription "أيقونة ${APP_DISPLAY_NAME} على سطح المكتب."

${LangFileString} AlreadyInstalled "البرنامج ${APP_DISPLAY_NAME} ${APP_SERIES_KEY2} مثبت بالفعل.$\r$\nهل تريد مع ذلك تثبيت ${APP_DISPLAY_NAME} فوق الإصدار الموجود؟"
${LangFileString} NewerInstalled "الإصدار الذي تحاول تثبيته من ${APP_DISPLAY_NAME} أقدم من الإصدار المثبت.$\r$\nإذا كنت تريد ذلك فعلًا، فألغِ أولًا تثبيت ${APP_DISPLAY_NAME} $OldVersionNumber."
${LangFileString} NeedsWindows "يتطلب ${APP_DISPLAY_NAME} ${APP_VERSION} نظام Windows 10 أو أحدث."
${LangFileString} CheckingSystem "جارٍ فحص النظام"
${LangFileString} DirNotEmptyWarning "المجلد المحدد «‎$INSTDIR‎» ليس فارغًا.$\r$\nسيزيل برنامج التثبيت كل محتوياته قبل التثبيت. هل تريد المتابعة؟"
${LangFileString} FinishPageRun "تشغيل ${APP_DISPLAY_NAME}"

${LangFileString} ShortcutInfo "برنامج ${APP_DISPLAY_NAME}: تصميم بارامتري بأسلوب عمل Fusion"
${LangFileString} WebpageLinkName "صفحة ${APP_DISPLAY_NAME} على GitHub"
${LangFileString} ProblemLinkName "الإبلاغ عن مشكلة في ${APP_DISPLAY_NAME}"
${LangFileString} DocumentType "مستند ${APP_DISPLAY_NAME}"

${LangFileString} CleaningFolder "جارٍ إفراغ مجلد التثبيت"
${LangFileString} ExtractingFiles "جارٍ استخراج الملفات"
${LangFileString} WritingUninstaller "جارٍ إنشاء برنامج إلغاء التثبيت"
${LangFileString} RemovingFiles "جارٍ إلغاء تثبيت الملفات"

${LangFileString} ConnectorRunning "موصل الذكاء الاصطناعي الخاص ببرنامج ${APP_DISPLAY_NAME} قيد التشغيل: تطبيق ذكاء اصطناعي وصلته ببرنامج ${APP_DISPLAY_NAME} ‏(Claude Desktop أو Gemini CLI أو Claude Code) يُبقي الملف python.exe الخاص بالبرنامج مفتوحًا، لذلك لا يمكن استبدال ملفاته.$\r$\n$\r$\nانقر فوق «موافق» لإيقاف الموصل والمتابعة (سيشغله تطبيق الذكاء الاصطناعي من جديد عند فتحه في المرة القادمة)، أو فوق «إلغاء الأمر» للتوقف هنا.$\r$\n$\r$\nلم يتغير أي شيء بعد."
${LangFileString} ConnectorName "الملف python.exe (موصل الذكاء الاصطناعي الخاص ببرنامج ${APP_DISPLAY_NAME}: أغلق Claude Desktop من أيقونته بجوار الساعة، أو أغلق Gemini CLI أو Claude Code)"
${LangFileString} StillRunning "ما زال قيد التشغيل من المجلد «‎$INSTDIR‎»: $R0.$\r$\n$\r$\nاحفظ عملك أولًا وأغلقه، ثم انقر فوق «إعادة المحاولة».$\r$\n$\r$\nلم يتغير أي شيء بعد: ما زال ${APP_DISPLAY_NAME} المثبت لديك يعمل."
${LangFileString} FolderInUse "ما زال أحد الملفات في المجلد «‎$INSTDIR‎» مفتوحًا (نافذة مستكشف الملفات أو موجه الأوامر في ذلك المجلد، أو برنامج شُغّل منه، أو فحص للفيروسات)، لذلك لا يسمح Windows باستبدال إصدار ${APP_DISPLAY_NAME} القديم.$\r$\n$\r$\nأغلقه، ثم انقر فوق «إعادة المحاولة».$\r$\n$\r$\nلم يتغير أي شيء بعد: ما زال ${APP_DISPLAY_NAME} المثبت لديك يعمل."
${LangFileString} RemovingOldVersion "جارٍ إزالة الإصدار القديم (نُقل إلى «‎$R1‎»)"
${LangFileString} OldFilesStay "بقيت بعض ملفات الإصدار القديم في «‎$R1‎» لأنها قيد الاستخدام؛ وسيزيلها التحديث القادم."
${LangFileString} SciForgeRunning "ما زال SciForge (الاسم القديم لبرنامج ${APP_DISPLAY_NAME}) مفتوحًا، لذلك لا يمكن إزالته.$\r$\n$\r$\nأغلقه، ثم انقر فوق «موافق». وعند اختيار «إلغاء الأمر» يبقى SciForge مثبتًا إلى جانب ${APP_DISPLAY_NAME} (يمكنك إلغاء تثبيته لاحقًا من الإعدادات ← التطبيقات)."
${LangFileString} RemovingSciForge "جارٍ إزالة SciForge، الاسم القديم لبرنامج ${APP_DISPLAY_NAME} («‎$R3‎»)؛ وتبقى إعداداته"

${LangFileString} UnNotInRegistryLabel "تعذر العثور على ${APP_DISPLAY_NAME} في سجل النظام.$\r$\nلن تُزال الاختصارات من سطح المكتب وقائمة ابدأ."
${LangFileString} UnInstallRunning "أغلق ${APP_DISPLAY_NAME} أولًا."
${LangFileString} UnNotAdminLabel "يلزم امتلاك صلاحيات المسؤول لإلغاء تثبيت ${APP_DISPLAY_NAME}."
${LangFileString} UnReallyRemoveLabel "هل تريد فعلًا إزالة ${APP_DISPLAY_NAME} وكل مكوناته بالكامل؟"
${LangFileString} UnFreeCADPreferencesTitle "تفضيلات المستخدم لبرنامج ${APP_DISPLAY_NAME}"
${LangFileString} SecUnPreferencesDescription "حذف إعدادات ${APP_DISPLAY_NAME}$\r$\n(المجلد$\r$\n$\"$AppPre\username\‎$\r$\n$AppSuff\‎$\r$\n${APP_DIR_USERDATA}$\"$\r$\n)$\r$\nلك أو لكل المستخدمين (إذا كنت المسؤول)."
${LangFileString} DialogUnPreferences "اخترت حذف إعدادات المستخدم لبرنامج ${APP_DISPLAY_NAME}$\r$\n(المجلد ${APP_DIR_USERDATA} مع إضافاته وإعداداته).$\r$\nلن تتغير إعدادات FreeCAD نفسه.$\r$\nهل تريد المتابعة؟"
${LangFileString} SecUnProgramFilesDescription "إلغاء تثبيت ${APP_DISPLAY_NAME} وكل مكوناته."
