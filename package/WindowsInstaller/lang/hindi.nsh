/*
FreeCAD Installer Language File
Language: Hindi

FISSION180: Fission 180's own texts (docs/fission180/core-patches.md #13).
*/

!insertmacro LANGFILE_EXT "Hindi"

${LangFileString} TEXT_INSTALL_CURRENTUSER "(मौजूदा यूज़र के लिए इंस्टॉल किया गया)"
${LangFileString} TEXT_WELCOME "यह विज़ार्ड $(^NameDA) इंस्टॉल करने में मदद करेगा।$\r$\n$\r$\n$_CLICK"
${LangFileString} TEXT_FINISH_WEBSITE "GitHub पर ${APP_DISPLAY_NAME} का पेज खोलें"

${LangFileString} SecFileAssocTitle "फ़ाइल एसोसिएशन"
${LangFileString} SecDesktopTitle "डेस्कटॉप आइकन"
${LangFileString} SecCoreDescription "${APP_DISPLAY_NAME} की फ़ाइलें।"
${LangFileString} SecFileAssocDescription ".FCStd एक्सटेंशन वाली फ़ाइलें डबल-क्लिक करने पर ${APP_DISPLAY_NAME} में खुलेंगी। यह पहले से बंद है: अगर इन्हें आगे भी FreeCAD में खोलना है, तो बंद ही रहने दें।"
${LangFileString} SecDesktopDescription "डेस्कटॉप पर ${APP_DISPLAY_NAME} का आइकन।"

${LangFileString} AlreadyInstalled "${APP_DISPLAY_NAME} ${APP_SERIES_KEY2} पहले से इंस्टॉल है।$\r$\nक्या फिर भी मौजूदा वर्शन के ऊपर ${APP_DISPLAY_NAME} इंस्टॉल करना है?"
${LangFileString} NewerInstalled "आप ${APP_DISPLAY_NAME} का जो वर्शन इंस्टॉल कर रहे हैं, वह पहले से इंस्टॉल वर्शन से पुराना है।$\r$\nअगर यही करना है, तो पहले मौजूदा ${APP_DISPLAY_NAME} $OldVersionNumber को अनइंस्टॉल करें।"
${LangFileString} NeedsWindows "${APP_DISPLAY_NAME} ${APP_VERSION} के लिए Windows 10 या उससे नया वर्शन ज़रूरी है।"
${LangFileString} CheckingSystem "सिस्टम की जाँच हो रही है"
${LangFileString} DirNotEmptyWarning "चुना गया फ़ोल्डर “$INSTDIR” खाली नहीं है।$\r$\nइंस्टॉल करने से पहले उसकी सारी सामग्री हटा दी जाएगी। जारी रखें?"
${LangFileString} FinishPageRun "${APP_DISPLAY_NAME} शुरू करें"

${LangFileString} ShortcutInfo "${APP_DISPLAY_NAME} - Fusion जैसे वर्कफ़्लो वाला पैरामीट्रिक CAD"
${LangFileString} WebpageLinkName "GitHub पर ${APP_DISPLAY_NAME}"
${LangFileString} ProblemLinkName "${APP_DISPLAY_NAME} की समस्या की रिपोर्ट करें"
${LangFileString} DocumentType "${APP_DISPLAY_NAME} डॉक्यूमेंट"

${LangFileString} CleaningFolder "इंस्टॉल फ़ोल्डर खाली किया जा रहा है"
${LangFileString} ExtractingFiles "फ़ाइलें निकाली जा रही हैं"
${LangFileString} WritingUninstaller "अनइंस्टॉलर बनाया जा रहा है"
${LangFileString} RemovingFiles "फ़ाइलें अनइंस्टॉल की जा रही हैं"

${LangFileString} ConnectorRunning "${APP_DISPLAY_NAME} का AI कनेक्टर चल रहा है: ${APP_DISPLAY_NAME} से जोड़े गए AI ऐप (Claude Desktop, Gemini CLI या Claude Code) ने ${APP_DISPLAY_NAME} की python.exe को खोल रखा है, इसलिए फ़ाइलें बदली नहीं जा सकतीं।$\r$\n$\r$\nकनेक्टर को रोककर जारी रखने के लिए “ठीक” पर क्लिक करें (AI ऐप अगली बार खुलने पर इसे फिर से शुरू कर देगा), या यहीं रुकने के लिए “रद्द करें” पर क्लिक करें।$\r$\n$\r$\nअभी तक कुछ भी नहीं बदला गया है।"
${LangFileString} ConnectorName "python.exe (${APP_DISPLAY_NAME} का AI कनेक्टर: घड़ी के पास वाले आइकन से Claude Desktop बंद करें, या Gemini CLI या Claude Code बंद करें)"
${LangFileString} StillRunning "“$INSTDIR” से अब भी चल रहा है: $R0$\r$\n$\r$\nपहले अपना काम सेव करें, इसे बंद करें, फिर दोबारा कोशिश करने वाले बटन पर क्लिक करें।$\r$\n$\r$\nअभी तक कुछ भी नहीं बदला गया है: आपका मौजूदा ${APP_DISPLAY_NAME} काम कर रहा है।"
${LangFileString} FolderInUse "“$INSTDIR” की कोई फ़ाइल अब भी खुली है (उस फ़ोल्डर की Explorer विंडो या कमांड प्रॉम्प्ट, वहाँ से शुरू किया गया प्रोग्राम, या वायरस स्कैन), इसलिए Windows पुराने ${APP_DISPLAY_NAME} को बदलने नहीं दे रहा।$\r$\n$\r$\nउसे बंद करें, फिर दोबारा कोशिश करने वाले बटन पर क्लिक करें।$\r$\n$\r$\nअभी तक कुछ भी नहीं बदला गया है: आपका मौजूदा ${APP_DISPLAY_NAME} काम कर रहा है।"
${LangFileString} RemovingOldVersion "पुराना वर्शन हटाया जा रहा है (“$R1” में ले जाया गया)"
${LangFileString} OldFilesStay "पुराने वर्शन की कुछ फ़ाइलें “$R1” में रह गई हैं (इस्तेमाल में हैं); अगला अपडेट उन्हें हटा देगा।"
${LangFileString} SciForgeRunning "SciForge (${APP_DISPLAY_NAME} का पुराना नाम) अब भी खुला है, इसलिए उसे हटाया नहीं जा सकता।$\r$\n$\r$\nउसे बंद करें, फिर “ठीक” पर क्लिक करें। “रद्द करें” चुनने पर SciForge, ${APP_DISPLAY_NAME} के साथ इंस्टॉल रहेगा (उसे बाद में सेटिंग्स > ऐप्स से अनइंस्टॉल किया जा सकता है)।"
${LangFileString} RemovingSciForge "SciForge (${APP_DISPLAY_NAME} का पुराना नाम) हटाया जा रहा है (“$R3”); उसकी सेटिंग्स बनी रहेंगी"

${LangFileString} UnNotInRegistryLabel "रजिस्ट्री में ${APP_DISPLAY_NAME} नहीं मिला।$\r$\nडेस्कटॉप और स्टार्ट मेन्यू के शॉर्टकट नहीं हटाए जाएँगे।"
${LangFileString} UnInstallRunning "पहले ${APP_DISPLAY_NAME} को बंद करें।"
${LangFileString} UnNotAdminLabel "${APP_DISPLAY_NAME} को अनइंस्टॉल करने के लिए एडमिनिस्ट्रेटर के अधिकार ज़रूरी हैं।"
${LangFileString} UnReallyRemoveLabel "क्या आप वाकई ${APP_DISPLAY_NAME} और उसके सभी कंपोनेंट पूरी तरह हटाना चाहते हैं?"
${LangFileString} UnFreeCADPreferencesTitle "${APP_DISPLAY_NAME} की यूज़र प्राथमिकताएँ"
${LangFileString} SecUnPreferencesDescription "${APP_DISPLAY_NAME} की कॉन्फ़िगरेशन$\r$\n(फ़ोल्डर$\r$\n$\"$AppPre\username\$\r$\n$AppSuff\$\r$\n${APP_DIR_USERDATA}$\"$\r$\n)$\r$\nआपके लिए या सभी यूज़र के लिए हटाता है (अगर आप एडमिनिस्ट्रेटर हैं)।"
${LangFileString} DialogUnPreferences "आपने ${APP_DISPLAY_NAME} की यूज़र कॉन्फ़िगरेशन हटाना चुना है$\r$\n(${APP_DIR_USERDATA} फ़ोल्डर, उसके ऐड-ऑन और सेटिंग्स के साथ)।$\r$\nFreeCAD की अपनी सेटिंग्स नहीं बदलेंगी।$\r$\nक्या आप वाकई आगे बढ़ना चाहते हैं?"
${LangFileString} SecUnProgramFilesDescription "${APP_DISPLAY_NAME} और उसके सभी कंपोनेंट अनइंस्टॉल करता है।"
