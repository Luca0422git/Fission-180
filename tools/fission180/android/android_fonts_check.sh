#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Checks that every character Fission shows is drawn on Android (not a box), with Qt's own Android
# font lookup run on Linux. Why boxes appeared and the fix: src/Mod/Fission180/fission180/
# android_fonts_core.py.
#   1. Android 14's fonts: /system/fonts and /system/etc/fonts.xml of the emulator image
#      app/qemu_root_34.sh uses (pinned below), kept in .fission180-cache/android/build/android14-fonts
#      (75 MB). The image (705 MB, 2.4 GB unpacked) is unpacked in /dev/shm when it has room, else
#      under .fission180-cache/android/src, and deleted. F180_ANDROID_FONTS=<folder> checks another
#      copy of an Android /system/fonts instead (another device's).
#   2. android_fonts_qpa/: a Qt platform for the check whose font database is Qt 6.8.3's own
#      QAndroidPlatformFontDatabase (qandroidplatformfontdatabase.cpp of the qtbase source the
#      Android build downloaded, compiled unchanged) reading that folder; built with the Linux Qt
#      kit's headers (.fission180-cache/android/qt/6.8.3/gcc_64), loaded by the FreeCAD AppImage's Qt.
#   3. android_fonts_probe.py in the AppImage's Python on that platform: every character
#      (android_fonts_core.ui_characters), before and after fission180.android_fonts.install();
#      OUT_DIR/android_fonts-result.json and the pictures android_fonts-before.png / -after.png.
# Passes when nothing is a box after install(). Exit 0 passed, 1 failed, 77 skipped (a piece is
# missing here: the Linux Qt kit, the qtbase source, the AppImage, g++, or the fonts could not be
# fetched; the reason is printed).
#
#   tools/fission180/android/android_fonts_check.sh [OUT_DIR]
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../../.." && pwd)"
CACHE="${REPO}/.fission180-cache"
OUT="${1:-${CACHE}/android-fonts-check}"
mkdir -p "${OUT}" && OUT="$(cd "${OUT}" && pwd)"
APPDIR="${CACHE}/freecad/squashfs-root"
QT_KIT="${CACHE}/android/qt/6.8.3/gcc_64"
QT_SRC="${CACHE}/android/src/qt-android-plugin"
QT_FONTDB="qtbase-everywhere-src-6.8.3/src/plugins/platforms/android/qandroidplatformfontdatabase"
FONTS="${F180_ANDROID_FONTS:-${CACHE}/android/build/android14-fonts/fonts}"
IMG_URL="https://dl.google.com/android/repository/sys-img/android/arm64-v8a-34_r04.zip"
IMG_SHA256="1447958a4c6747c44390ac5f5f4c894be6d1dfce93868a0385a95c5f0ae4c339"  # (qemu_root_34.sh's)

say() { echo "[Fission 180] android_fonts_check: $*"; }
skip() { say "SKIPPED: $*"; exit 77; }

[ -x "${APPDIR}/usr/bin/python" ] || skip "no FreeCAD AppImage at ${APPDIR} (tools/fission180/get_freecad.sh)"
[ -x "${QT_KIT}/libexec/moc" ] || skip "no Linux Qt kit at ${QT_KIT} (the Android Qt install, tools/fission180/android/deps/qt-pyside)"
command -v g++ > /dev/null || skip "no g++"

# -- 1. the device's fonts ------------------------------------------------------------------------
if [ ! -f "${FONTS}/Roboto-Regular.ttf" ] && [ -z "${F180_ANDROID_FONTS:-}" ]; then
    command -v debugfs > /dev/null && command -v unzip > /dev/null || skip "fetching Android 14's fonts needs debugfs and unzip"
    WORK="${CACHE}/android/src/android14-fonts.work"
    if [ -d /dev/shm ] && [ "$(df -Pk /dev/shm | awk 'NR==2 {print $4}')" -gt 3500000 ]; then
        WORK="$(mktemp -d /dev/shm/f180-android-fonts.XXXXXX)"
    fi
    say "fetching Android 14's fonts (the emulator image, 705 MB; unpacked in ${WORK})"
    rm -rf "${WORK}" && mkdir -p "${WORK}"
    if curl -fsSL --retry 3 -o "${WORK}/img.zip" "${IMG_URL}" \
        && [ "$(sha256sum "${WORK}/img.zip" | cut -d' ' -f1)" = "${IMG_SHA256}" ] \
        && unzip -p "${WORK}/img.zip" arm64-v8a/system.img > "${WORK}/system.img" && rm -f "${WORK}/img.zip" \
        && python3 -I "${HERE}/app/android_image.py" system "${WORK}/system.img" "${WORK}/system.ext4" \
        && rm -f "${WORK}/system.img" \
        && mkdir -p "${WORK}/out/etc" \
        && debugfs -R "rdump /system/fonts ${WORK}/out" "${WORK}/system.ext4" > /dev/null 2>&1 \
        && debugfs -R "dump /system/etc/fonts.xml ${WORK}/out/etc/fonts.xml" "${WORK}/system.ext4" > /dev/null 2>&1 \
        && [ -f "${WORK}/out/fonts/Roboto-Regular.ttf" ]; then
        rm -rf "$(dirname "${FONTS}")" && mkdir -p "$(dirname "$(dirname "${FONTS}")")"
        mv "${WORK}/out" "$(dirname "${FONTS}")"
        rm -rf "${WORK}"
    else
        rm -rf "${WORK}"
        skip "could not fetch Android 14's fonts (network, disk space or the image changed)"
    fi
fi
[ -f "${FONTS}/Roboto-Regular.ttf" ] || skip "no Android fonts in ${FONTS} (Roboto-Regular.ttf missing)"
say "the device's fonts: ${FONTS} ($(ls "${FONTS}" | wc -l) files)"

# -- 2. Qt's Android font lookup as a Linux platform ---------------------------------------------
PLUGIN="${OUT}/qpa"
mkdir -p "${PLUGIN}/platforms"
if [ ! -f "${QT_SRC}/${QT_FONTDB}.cpp" ]; then
    [ -f "${QT_SRC}/qtbase-everywhere-src-6.8.3.tar.xz" ] || skip "no qtbase 6.8.3 source in ${QT_SRC} (deps/qt-android-plugin)"
    tar -xJf "${QT_SRC}/qtbase-everywhere-src-6.8.3.tar.xz" -C "${PLUGIN}" "${QT_FONTDB}.cpp" "${QT_FONTDB}.h" || skip "qtbase source unreadable"
    QT_SRC="${PLUGIN}"
fi
cp "${QT_SRC}/${QT_FONTDB}.cpp" "${QT_SRC}/${QT_FONTDB}.h" "${HERE}/android_fonts_qpa/plugin.cpp" \
    "${HERE}/android_fonts_qpa/f180androidfonts.json" "${PLUGIN}/"
INC=(-I"${QT_KIT}/include" -I"${QT_KIT}/include/QtCore" -I"${QT_KIT}/include/QtGui"
     -I"${QT_KIT}/include/QtCore/6.8.3" -I"${QT_KIT}/include/QtCore/6.8.3/QtCore"
     -I"${QT_KIT}/include/QtGui/6.8.3" -I"${QT_KIT}/include/QtGui/6.8.3/QtGui" -I"${PLUGIN}")
if ! ( cd "${PLUGIN}" && "${QT_KIT}/libexec/moc" "${INC[@]}" plugin.cpp -o plugin.moc \
        && g++ -std=c++17 -O1 -fPIC -shared -DQT_NO_DEBUG -DQT_PLUGIN "${INC[@]}" plugin.cpp \
            qandroidplatformfontdatabase.cpp -o platforms/libf180androidfonts.so \
            "${APPDIR}/usr/lib/libQt6Gui.so.6" "${APPDIR}/usr/lib/libQt6Core.so.6" -Wl,--no-undefined ) \
        > "${OUT}/qpa-build.log" 2>&1; then
    tail -20 "${OUT}/qpa-build.log"
    say "FAILED: the check's Qt platform did not build (${OUT}/qpa-build.log)"
    exit 1
fi

# -- 3. every character, before and after Fission's fonts ----------------------------------------
# (the environment Qt's Java loader gives the app: QtLoader.java extractContextMetaData)
env -i PATH=/usr/bin:/bin HOME="${OUT}" LANG=C.UTF-8 PYTHONHOME="${APPDIR}/usr" \
    LD_LIBRARY_PATH="${APPDIR}/usr/lib" QT_PLUGIN_PATH="${PLUGIN}:${APPDIR}/usr/lib/qt6/plugins" \
    F180_ANDROID_FONT_DIR="${FONTS}" \
    QT_ANDROID_FONTS="Roboto;Droid Sans;Droid Sans Fallback" \
    QT_ANDROID_FONTS_MONOSPACE="Droid Sans Mono;Droid Sans;Droid Sans Fallback" \
    QT_ANDROID_FONTS_SERIF="Droid Serif" \
    "${APPDIR}/usr/bin/python" -I "${HERE}/android_fonts_probe.py" "${REPO}/src/Mod/Fission180" "${OUT}" \
    > "${OUT}/probe.log" 2>&1
rc=$?
grep -a "android_fonts_check" "${OUT}/probe.log"
if [ "${rc}" = 0 ]; then
    say "passed (every character drawn after install(); pictures in ${OUT})"
    exit 0
fi
grep -a -A 8 "Traceback" "${OUT}/probe.log" | head -30
say "FAILED (see ${OUT}/probe.log)"
exit 1
