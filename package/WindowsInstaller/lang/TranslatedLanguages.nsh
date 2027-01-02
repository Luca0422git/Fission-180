# FISSION180: one language of the installer: NSIS' own texts, ours (lang\<file>.nsh, all of them in every
# file: Fission180Tests/unit/test_installer_languages.py) and what Windows shows of the installer's file.
# The first word is the file's name, the second one NSIS' name of the language.
!macro LANG LANG_NAME LANG_DEFINE LANG_FILE_DESCRIPTION
  # NSIS language file
  !insertmacro MUI_LANGUAGE "${LANG_DEFINE}"
  # FreeCAD language file
  !insertmacro LANGFILE_INCLUDE_WITHDEFAULT "lang\${LANG_NAME}.nsh" "lang\english.nsh"
  VIAddVersionKey /LANG=${LANG_${LANG_DEFINE}} "ProductName" "${APP_DISPLAY_NAME}"
  VIAddVersionKey /LANG=${LANG_${LANG_DEFINE}} "ProductVersion" "${APP_DIR}.${APP_VERSION_PATCH}"
  VIAddVersionKey /LANG=${LANG_${LANG_DEFINE}} "FileDescription" "${LANG_FILE_DESCRIPTION}"
  VIAddVersionKey /LANG=${LANG_${LANG_DEFINE}} "FileVersion" "${APP_VERSION}"
  VIAddVersionKey /LANG=${LANG_${LANG_DEFINE}} "LegalCopyright" "${APP_COPYRIGHT}"
  VIAddVersionKey /LANG=${LANG_${LANG_DEFINE}} "CompanyName" "${APP_DISPLAY_NAME} contributors"
  VIAddVersionKey /LANG=${LANG_${LANG_DEFINE}} "LegalTrademarks" ""
!macroend

# FISSION180: the languages of the program (fission180/i18n.py). The installer and the uninstaller take
# the one Windows is in, else the first one (init.nsh: traditional Chinese is not simplified Chinese).
# FreeCAD's other files here name FreeCAD in their texts and are not used.
!insertmacro LANG "english" "English" "Install/Uninstall ${APP_DISPLAY_NAME}" # the first language is the default
!insertmacro LANG "spanish" "Spanish" "Instalar/desinstalar ${APP_DISPLAY_NAME}"
!insertmacro LANG "portugueseBR" "PortugueseBR" "Instalar/desinstalar o ${APP_DISPLAY_NAME}"
!insertmacro LANG "french" "French" "Installer/désinstaller ${APP_DISPLAY_NAME}"
!insertmacro LANG "german" "German" "${APP_DISPLAY_NAME} installieren/deinstallieren"
!insertmacro LANG "italian" "Italian" "Installa/disinstalla ${APP_DISPLAY_NAME}"
!insertmacro LANG "simpchinese" "SimpChinese" "安装/卸载 ${APP_DISPLAY_NAME}"
!insertmacro LANG "japanese" "Japanese" "${APP_DISPLAY_NAME} のインストール/アンインストール"
# (NSIS' own Korean file has no words for the page that asks for whom to install: they would be English)
!define /ifndef MULTIUSER_TEXT_INSTALLMODE_TITLE "사용자 선택"
!define /ifndef MULTIUSER_TEXT_INSTALLMODE_SUBTITLE "$(^NameDA) 프로그램을 설치할 사용자를 선택하세요."
!define /ifndef MULTIUSER_INNERTEXT_INSTALLMODE_TOP "$(^NameDA) 프로그램을 현재 사용자에게만 설치할지 이 컴퓨터의 모든 사용자에게 설치할지 선택하세요. $(^ClickNext)"
!define /ifndef MULTIUSER_INNERTEXT_INSTALLMODE_ALLUSERS "이 컴퓨터의 모든 사용자용으로 설치"
!define /ifndef MULTIUSER_INNERTEXT_INSTALLMODE_CURRENTUSER "현재 사용자용으로만 설치"
!insertmacro LANG "korean" "Korean" "${APP_DISPLAY_NAME} 설치/제거"
!insertmacro LANG "russian" "Russian" "Установка и удаление ${APP_DISPLAY_NAME}"
!insertmacro LANG "hindi" "Hindi" "${APP_DISPLAY_NAME} इंस्टॉल/अनइंस्टॉल करें"
!insertmacro LANG "indonesian" "Indonesian" "Instal/Hapus Instalan ${APP_DISPLAY_NAME}"
!insertmacro LANG "arabic" "Arabic" "تثبيت ${APP_DISPLAY_NAME} أو إلغاء تثبيته"
