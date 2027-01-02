/*
FreeCAD Installer Language File
Language: Indonesian

FISSION180: Fission 180's own texts (docs/fission180/core-patches.md #13).
*/

!insertmacro LANGFILE_EXT "Indonesian"

${LangFileString} TEXT_INSTALL_CURRENTUSER "(Diinstal untuk Pengguna Saat Ini)"
${LangFileString} TEXT_WELCOME "Panduan ini akan membantu Anda menginstal $(^NameDA).$\r$\n$\r$\n$_CLICK"
${LangFileString} TEXT_FINISH_WEBSITE "Buka halaman ${APP_DISPLAY_NAME} di GitHub"

${LangFileString} SecFileAssocTitle "Asosiasi berkas"
${LangFileString} SecDesktopTitle "Ikon desktop"
${LangFileString} SecCoreDescription "Berkas-berkas ${APP_DISPLAY_NAME}."
${LangFileString} SecFileAssocDescription "Berkas berekstensi .FCStd akan dibuka di ${APP_DISPLAY_NAME} saat diklik ganda. Secara bawaan nonaktif: biarkan nonaktif jika FreeCAD harus tetap membukanya."
${LangFileString} SecDesktopDescription "Ikon ${APP_DISPLAY_NAME} di desktop."

${LangFileString} AlreadyInstalled "${APP_DISPLAY_NAME} ${APP_SERIES_KEY2} sudah terinstal.$\r$\nTetap instal ${APP_DISPLAY_NAME} menimpa versi yang ada?"
${LangFileString} NewerInstalled "Anda mencoba menginstal versi ${APP_DISPLAY_NAME} yang lebih lama daripada yang sudah terinstal.$\r$\nJika memang itu yang diinginkan, hapus dahulu instalan ${APP_DISPLAY_NAME} $OldVersionNumber."
${LangFileString} NeedsWindows "${APP_DISPLAY_NAME} ${APP_VERSION} memerlukan Windows 10 atau yang lebih baru."
${LangFileString} CheckingSystem "Memeriksa sistem"
${LangFileString} DirNotEmptyWarning "Folder yang dipilih $\"$INSTDIR$\" tidak kosong.$\r$\nSeluruh isinya akan dihapus sebelum instalasi. Lanjutkan?"
${LangFileString} FinishPageRun "Jalankan ${APP_DISPLAY_NAME}"

${LangFileString} ShortcutInfo "${APP_DISPLAY_NAME} - CAD parametrik dengan alur kerja Fusion"
${LangFileString} WebpageLinkName "${APP_DISPLAY_NAME} di GitHub"
${LangFileString} ProblemLinkName "Laporkan masalah ${APP_DISPLAY_NAME}"
${LangFileString} DocumentType "Dokumen ${APP_DISPLAY_NAME}"

${LangFileString} CleaningFolder "Mengosongkan folder instalasi"
${LangFileString} ExtractingFiles "Mengekstrak berkas"
${LangFileString} WritingUninstaller "Membuat program penghapus instalan"
${LangFileString} RemovingFiles "Menghapus berkas"

${LangFileString} ConnectorRunning "Konektor AI ${APP_DISPLAY_NAME} sedang berjalan: aplikasi AI yang Anda hubungkan ke ${APP_DISPLAY_NAME} (Claude Desktop, Gemini CLI, atau Claude Code) sedang memakai python.exe milik ${APP_DISPLAY_NAME}, sehingga berkasnya tidak dapat diganti.$\r$\n$\r$\nKlik OK untuk menghentikan konektor dan melanjutkan (aplikasi AI akan menjalankannya lagi saat dibuka berikutnya), atau Batal untuk berhenti di sini.$\r$\n$\r$\nBelum ada yang diubah."
${LangFileString} ConnectorName "python.exe (konektor AI ${APP_DISPLAY_NAME}: keluar dari Claude Desktop melalui ikonnya di dekat jam, atau tutup Gemini CLI atau Claude Code)"
${LangFileString} StillRunning "Masih berjalan dari $\"$INSTDIR$\": $R0.$\r$\n$\r$\nSimpan pekerjaan Anda, tutup program itu, lalu klik Coba Lagi.$\r$\n$\r$\nBelum ada yang diubah: ${APP_DISPLAY_NAME} yang ada masih berfungsi."
${LangFileString} FolderInUse "Sebuah berkas di $\"$INSTDIR$\" masih terbuka (jendela Explorer atau prompt perintah di folder itu, program yang dijalankan dari sana, atau pemindaian virus), sehingga Windows tidak mengizinkan ${APP_DISPLAY_NAME} yang lama diganti.$\r$\n$\r$\nTutup berkas itu, lalu klik Coba Lagi.$\r$\n$\r$\nBelum ada yang diubah: ${APP_DISPLAY_NAME} yang ada masih berfungsi."
${LangFileString} RemovingOldVersion "Menghapus versi lama (dipindahkan ke $\"$R1$\")"
${LangFileString} OldFilesStay "Beberapa berkas versi lama masih tersisa di $\"$R1$\" (sedang digunakan); pembaruan berikutnya akan menghapusnya."
${LangFileString} SciForgeRunning "SciForge (nama lama ${APP_DISPLAY_NAME}) masih terbuka, sehingga tidak dapat dihapus.$\r$\n$\r$\nTutup SciForge, lalu klik OK. Jika memilih Batal, SciForge tetap terinstal di samping ${APP_DISPLAY_NAME} (dapat dihapus nanti di Pengaturan > Aplikasi)."
${LangFileString} RemovingSciForge "Menghapus SciForge, nama lama ${APP_DISPLAY_NAME} ($\"$R3$\"); setelannya tetap disimpan"

${LangFileString} UnNotInRegistryLabel "${APP_DISPLAY_NAME} tidak ditemukan di registri.$\r$\nPintasan di desktop dan Menu Mulai tidak akan dihapus."
${LangFileString} UnInstallRunning "Tutup ${APP_DISPLAY_NAME} terlebih dahulu."
${LangFileString} UnNotAdminLabel "Anda memerlukan hak administrator untuk menghapus instalan ${APP_DISPLAY_NAME}."
${LangFileString} UnReallyRemoveLabel "Anda yakin ingin menghapus ${APP_DISPLAY_NAME} dan semua komponennya sepenuhnya?"
${LangFileString} UnFreeCADPreferencesTitle "Preferensi pengguna ${APP_DISPLAY_NAME}"
${LangFileString} SecUnPreferencesDescription "Menghapus konfigurasi ${APP_DISPLAY_NAME}$\r$\n(folder$\r$\n$\"$AppPre\username\$\r$\n$AppSuff\$\r$\n${APP_DIR_USERDATA}$\"$\r$\n)$\r$\nuntuk Anda atau untuk semua pengguna (jika Anda administrator)."
${LangFileString} DialogUnPreferences "Anda memilih untuk menghapus konfigurasi pengguna ${APP_DISPLAY_NAME}$\r$\n(folder ${APP_DIR_USERDATA} beserta add-on dan setelannya).$\r$\nSetelan FreeCAD sendiri tidak diubah.$\r$\nAnda yakin ingin melanjutkan?"
${LangFileString} SecUnProgramFilesDescription "Menghapus instalan ${APP_DISPLAY_NAME} dan semua komponennya."
