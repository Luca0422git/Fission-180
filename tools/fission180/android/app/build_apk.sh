#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest (W4b, app shell): builds the app's APK and checks it.
#
#   tools/fission180/android/app/build_apk.sh [python-qt|fission|auto] [release|debug]
#                                                  (default: auto release; or F180_VARIANT=debug)
#
#   python-qt  milestone: the app shell with Python 3.11, PySide6, numpy (and pivy when built);
#              main() runs python/f180_selftest.py, writes results-python-qt.{json,txt} into the
#              app's external files folder, logs to logcat (tag Fission180) and exits.
#   fission    the Fission app: main() runs FreeCAD's own main() (src/Main/MainGui.cpp) = FreeCAD +
#              Fission. Needs W3's FreeCAD build tree and install (BUILD_GUI=ON).
#   auto       fission when W3's install holds FreeCADGui, python-qt otherwise.
#
#   release    (default) NOT debuggable: what goes on the headset. Only a non-debuggable APK proves
#              that Android installs every native module: for a debuggable one Android 14 also
#              installs files not named lib*.so (frameworks/base android14-release
#              libs/androidfw/ApkParsing.cpp:64-70, used by core/jni/
#              com_android_internal_content_NativeLibraryHelper.cpp:283-307), which would hide a
#              wrong name. Output fission180-<flavour>.apk.
#   debug      debuggable (adb shell run-as reaches the app's files; W6's quick updates). Output
#              fission180-<flavour>-debug.apk. Both are signed with the same kept key, so either
#              installs over the other ("adb install -r") and keeps the app's data.
#
# Steps (docs/fission180/quest-native/app-shell.md has the why of each):
#   1. inputs: Qt 6.8.3 for Android + host Qt, SDK platform android-34 (installed if missing),
#      build-tools 34.0.0, PySide6/shiboken6 6.8.3 (deps/qt-pyside), Python 3.11 for Android
#      (deps/python's install in the prefix; until it exists, Chaquopy's 3.11.14-0 build, pinned),
#      numpy and pivy from the prefix's site-packages when there, the OpenXR loader (fission),
#      certifi's CA bundle (cacert.sh, pinned), Qt's Android platform plugin rebuilt with the touch
#      fix (deps/qt-android-plugin; required)
#   2. stage.py: libraries -> libs/arm64-v8a, Python and FreeCAD files -> asset zips + install plan;
#      the rebuilt platform plugin into the package (it replaces the Qt kit's prebuilt one)
#   3. (fission) MainGui.cpp compiled with FreeCAD's own flags, its main renamed
#   4. libFission180_arm64-v8a.so with Qt's CMake for Android
#   5. androiddeployqt + Gradle: the APK (one copy of Qt and libc++_shared.so, from the Qt kit),
#      Gradle's release or debug build type
#   6. zipalign + apksigner with the kept key in .fission180-cache/android/keys/ (made once on
#      2026-12-14, kept, never committed: the same key every build and both variants, so
#      "adb install -r" updates keep the app's data). A missing key is NOT made again: the build
#      stops at step 1 and says to restore it from Luca's copy (signing_key.sh)
#   7. check_apk.sh: the variant, aapt2 badging, every library aarch64 with its NEEDED inside the APK
#      or Android's public libraries, the GL-symbol gate, the install plan, the flavour's required
#      parts, the CA bundle, apksigner verify, sizes
# Output: .fission180-cache/android/apk/fission180-<flavor>[-debug].apk (+ .check.txt, .report.json)
#
# Environment: JOBS (default 2), F180_VARIANT (release|debug), F180_ALLOW_MISSING=1 (build even if
# a required input is missing; check_apk.sh then warns loudly instead of failing: for trying the
# shell only, never for an APK that goes to Luca), F180_LOCK=0 (the compile steps and Gradle run at
# nice 19 WITHOUT the shared build lock: for when another long build holds it; plan rule 5 allows
# short builds outside it), F180_XR_MODULE (a Fission180XR.so for Android to ship instead of the one
# this script builds with src/Mod/Fission180XR/tests/android_check.sh), F180_NEW_SIGNING_KEY=1
# (only on purpose: make a NEW signing key when the kept one is gone, or sign with another one;
# the headset must then uninstall Fission 180 first, losing its data: signing_key.sh).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../deps/common.sh
source "${HERE}/../deps/common.sh"
# shellcheck source=cacert.sh
source "${HERE}/cacert.sh"
# shellcheck source=pyyaml.sh
source "${HERE}/pyyaml.sh"
# shellcheck source=signing_key.sh
source "${HERE}/signing_key.sh"
export LC_ALL=C.UTF-8

FLAVOR="${1:-auto}"
VARIANT="${2:-${F180_VARIANT:-release}}"
QT_A="${F180_ANDROID}/qt/6.8.3/android_arm64_v8a"
QT_H="${F180_ANDROID}/qt/6.8.3/gcc_64"
SITE="${F180_PREFIX}/lib/python3.11/site-packages"
FC_INSTALL="${F180_ANDROID}/freecad-install"
FC_BUILD="${F180_BUILD}/freecad"
PLATFORM="android-34"
BUILD_TOOLS="${ANDROID_HOME}/build-tools/34.0.0"
READELF="${F180_LLVM}/bin/llvm-readelf"
# Qt's Android platform plugin, rebuilt with one fix (deps/qt-android-plugin/build.sh, touch-mapping.patch):
# Qt 6.8.3 moves every finger touch by its window's position twice (once in its Java QtWindow, once in
# the plugin's touchAdd()), so taps in menus, drop-downs and dialogs land in the wrong place
# (QTBUG-127925, QTBUG-130576; Qt fixed it in 6.9.1, commits 1bf44cc7 and 141f0611). The APK ships it
# instead of the kit's prebuilt plugin of the same name.
QPA_PLUGIN_NAME="libplugins_platforms_qtforandroid_${F180_ABI}.so"
QPA_PLUGIN="${F180_PREFIX}/plugins/platforms/${QPA_PLUGIN_NAME}"
HOST_PY="${F180_HOST_PYTHON:-$(command -v python3.11 || true)}"
OUT_DIR="${F180_ANDROID}/apk"
# (F180_KEYS: a build machine that must not keep the key gives it in a temporary folder; the
# home server: from GitHub secrets, docs/fission180/quest-native/apk-releases.md)
KEYS="${F180_KEYS:-${F180_ANDROID}/keys}"
# The kept key (its file name says "debug" from the first builds; it signs both variants).
KEYSTORE="${KEYS}/fission180-debug.keystore"
KEYPASS="${KEYS}/fission180-debug.pass"
DL="${F180_SRC}/app-shell"

# Pins. Chaquopy's CPython 3.11.14-0 for Android (Maven Central com.chaquo.python:target; sha1 from
# Maven's .sha1 files, sha256 measured; dependencies.md 1.1) and Khronos' OpenXR loader AAR 1.1.49
# (as W1: tools/fission180/quest_spike/build_apk.sh).
MAVEN="https://repo1.maven.org/maven2"
CHAQUOPY_TARGET="${MAVEN}/com/chaquo/python/target/3.11.14-0/target-3.11.14-0-arm64-v8a.zip"
CHAQUOPY_TARGET_SHA="b92651286e61d3e72b8fcb23289d6a2eb243b9c2b8ee7bde9a350f8923e481a1"
CHAQUOPY_STDLIB="${MAVEN}/com/chaquo/python/target/3.11.14-0/target-3.11.14-0-stdlib-pyc.zip"
CHAQUOPY_STDLIB_SHA="f073506702d3ab29130444a8c3be8b43476d8d4cb718de9a579c7287f164d697"
OPENXR_AAR="${MAVEN}/org/khronos/openxr/openxr_loader_for_android/1.1.49/openxr_loader_for_android-1.1.49.aar"
OPENXR_AAR_SHA="9a731db8a21bfc5c4be47c8862a508a2e4db3d7167062dc65683cedf7563f0cd"

die() { f180_log "build_apk: $*"; exit 1; }

# The shared build lock (plan rule 5), or with F180_LOCK=0 nice 19 without it.
heavy() {
    if [ "${F180_LOCK:-1}" = 0 ]; then nice -n 19 "$@"; else f180_locked "$@"; fi
}

# Licence texts the APK carries (share/doc/licenses/<name>/; stage.py --licence NAME|WHAT|FILE...).
# Sources: the dependency sources and installs this machine built from (deps/*), the NDK, this
# repository, and the standard texts of the GNU licences (/usr/share/common-licenses) for Qt and
# PySide6, whose binary kits ship no licence file.
licence_args() {
    local src="${F180_SRC}" b="${F180_BUILD}" gnu=/usr/share/common-licenses flavor="$1"
    local fonts="${F180_REPO}/src/Mod/Fission180/fission180/fonts"
    local -a L=(
        "Fission180|Fission 180 and FreeCAD: LGPL-2.1-or-later|${F180_REPO}/LICENSE"
        "Qt|Qt 6.8.3 for Android: LGPL-3.0 (also GPL-2.0/GPL-3.0)|${gnu}/LGPL-3|${gnu}/GPL-3"
        "PySide6|PySide6 and shiboken6 6.8.3: LGPL-3.0 (also GPL-2.0/GPL-3.0)|${gnu}/LGPL-3|${gnu}/GPL-3"
        "Python|CPython 3.11: PSF-2.0 (and the licences of the code it bundles)|${b}/python/cpython-cross/LICENSE"
        "OpenSSL|OpenSSL 3.6.0 (Python's ssl): Apache-2.0|${b}/python/openssl/LICENSE.txt"
        "libffi|libffi (Python's ctypes): MIT|${b}/python/libffi-src/LICENSE"
        "SQLite|SQLite (Python's sqlite3): public domain|${b}/python/sqlite-gen/LICENSE.md"
        "xz|xz / liblzma (Python's lzma): 0BSD|${b}/python/xz-src/COPYING|${b}/python/xz-src/COPYING.0BSD"
        "bzip2|bzip2 (Python's bz2)|${b}/python/bzip2-src/LICENSE"
        "numpy|numpy 1.26.4: BSD-3-Clause (and bundled code)|${b}/python/numpy-src/LICENSE.txt|${b}/python/numpy-src/LICENSES_bundled.txt"
        "certifi|certifi 2025.11.12's CA bundle: MPL-2.0|${gnu}/MPL-2.0"
        "libcxx|LLVM libc++ (libc++_shared.so, Android NDK r26b): Apache-2.0 WITH LLVM-exception|${ANDROID_NDK_HOME}/NOTICE"
        "pivy|pivy 0.6.9: ISC|${b}/pivy/src/LICENSE"
        "Coin|Coin 4.0.9: BSD-3-Clause|${src}/coin-gl4es/coin/COPYING"
        "gl4es|gl4es: MIT|${src}/coin-gl4es/gl4es/LICENSE"
        "GLU|SGI GLU (libGLU_f180.so): SGI Free Software License B 2.0|${src}/coin-gl4es/glu/include/GL/glu.h"
    )
    if [ "${flavor}" = "fission" ]; then
        L+=(
            "PyYAML|PyYAML ${PYYAML_VERSION} (the cutting tools' files): MIT|${PYYAML}/LICENSE"
            "OpenCASCADE|Open CASCADE Technology 7.8.1: LGPL-2.1 with the OCCT exception|${F180_PREFIX}/share/doc/opencascade/LICENSE_LGPL_21.txt|${F180_PREFIX}/share/doc/opencascade/OCCT_LGPL_EXCEPTION.txt"
            "FreeType|FreeType 2.14.1: FTL (or GPL-2.0)|${src}/freetype/freetype-2.14.1/LICENSE.TXT|${src}/freetype/freetype-2.14.1/docs/FTL.TXT"
            "Boost|Boost 1.86: BSL-1.0|${src}/boost/boost-1.86.0/LICENSE_1_0.txt"
            "Xerces-C|Xerces-C 3.3.0: Apache-2.0|${src}/xerces-c/xerces-c-3.3.0/LICENSE|${src}/xerces-c/xerces-c-3.3.0/NOTICE"
            "fmt|fmt 12.0.0: MIT|${src}/fmt-yaml-eigen/fmt-12.0.0/LICENSE"
            "yaml-cpp|yaml-cpp 0.8.0: MIT|${src}/fmt-yaml-eigen/yaml-cpp-0.8.0/LICENSE"
            "Eigen|Eigen 3.4.0 (compiled into FreeCAD): MPL-2.0|${src}/fmt-yaml-eigen/eigen-3.4.0/COPYING.MPL2|${src}/fmt-yaml-eigen/eigen-3.4.0/COPYING.README"
            "OpenXR-loader|Khronos OpenXR loader for Android 1.1.49: Apache-2.0 (and others)|${F180_PREFIX}/share/doc/openxr-loader/LICENSE"
            # (Fission's fonts, in Mod/Fission180/fission180/fonts with these files too: the symbol
            # fonts Android needs, android_fonts_core.py, and Neon Lights' fonts)
            "Fonts|Fission 180's fonts: DejaVu Sans 2.37 (Bitstream Vera licence; DejaVu changes public domain); Noto Sans Symbols, Noto Sans Symbols 2, Noto Sans Math, Chakra Petch, Orbitron: SIL OFL 1.1|${fonts}/LICENSE-DejaVu.txt|${fonts}/OFL-NotoSansSymbols.txt|${fonts}/OFL-NotoSansMath.txt|${fonts}/OFL-ChakraPetch.txt|${fonts}/OFL-Orbitron.txt"
        )
    fi
    local x
    for x in "${L[@]}"; do printf -- '--licence\n%s\n' "${x}"; done
}

# Everything below is one function, read whole before it runs: editing this file while a build
# runs cannot change the running build.
main() {
# ---------------------------------------------------------------------------------------------
# 1. Inputs
if [ "${FLAVOR}" = "auto" ]; then
    if [ -f "${FC_INSTALL}/lib/libFreeCADGui.so" ]; then FLAVOR=fission; else FLAVOR=python-qt; fi
fi
case "${FLAVOR}" in
    python-qt) PACKAGE_NAME="org.fission180.pyqtcheck"; LABEL="Fission 180 Python check" ;;
    fission)   PACKAGE_NAME="org.fission180.Fission180"; LABEL="Fission 180" ;;
    *) die "unknown flavour ${FLAVOR} (python-qt, fission, auto)" ;;
esac
case "${VARIANT}" in
    release) APK_SUFFIX="" ;;
    debug)   APK_SUFFIX="-debug" ;;
    *) die "unknown variant ${VARIANT} (release, debug)" ;;
esac
WORK="${F180_ANDROID}/app-shell/${FLAVOR}"
mkdir -p "${WORK}" "${OUT_DIR}" "${DL}"
f180_log "build_apk: flavour ${FLAVOR} (package ${PACKAGE_NAME}), variant ${VARIANT}, work folder ${WORK}"

[ -f "${QT_A}/lib/cmake/Qt6/qt.toolchain.cmake" ] || die "no Qt 6.8.3 for Android (deps/qt-pyside/build.sh)"
[ -x "${QT_H}/bin/androiddeployqt" ] || die "no host Qt 6.8.3 (deps/qt-pyside/build.sh)"
[ -x "${BUILD_TOOLS}/apksigner" ] || die "no build-tools 34.0.0 (tools/fission180/android/get_android_sdk.sh)"
[ -d "${SITE}/PySide6" ] && [ -d "${SITE}/shiboken6" ] || die "no PySide6/shiboken6 in ${SITE} (deps/qt-pyside)"
# Required even with F180_ALLOW_MISSING=1: without it every menu, drop-down and dialog takes taps in
# the wrong place.
[ -f "${QPA_PLUGIN}" ] || die "no rebuilt Qt platform plugin ${QPA_PLUGIN} (Qt's own has the touch bug): run tools/fission180/android/deps/qt-android-plugin/build.sh"
[ -n "${HOST_PY}" ] || die "no python3.11 on this machine (it compiles the .pyc files: same 3.11 bytecode)"
command -v java > /dev/null || die "no Java (JDK 17+)"
command -v keytool > /dev/null || die "no keytool (JDK 17+)"
# The kept signing key, checked before hours of building (step 6 signs with it; signing_key.sh).
f180_signing_key "${KEYSTORE}" "${KEYPASS}" || die "no APK built: the signing key (above)"
if [ ! -f "${ANDROID_HOME}/platforms/${PLATFORM}/android.jar" ]; then
    # Gradle compiles against API 34 (androidx.core 1.13.1, Qt's template dependency, requires it).
    f180_log "build_apk: installing SDK platform ${PLATFORM}"
    yes | "${ANDROID_HOME}/cmdline-tools/latest/bin/sdkmanager" --sdk_root="${ANDROID_HOME}" --licenses > /dev/null 2>&1 || true
    "${ANDROID_HOME}/cmdline-tools/latest/bin/sdkmanager" --sdk_root="${ANDROID_HOME}" "platforms;${PLATFORM}" > /dev/null
fi

# Python 3.11 for Android: deps/python's install in the prefix (lib/libpython3.11.so with its
# SONAME, include/python3.11, lib/python3.11/{os.py,lib-dynload}); otherwise Chaquopy's build.
PY_ARGS=()
if [ -f "${F180_PREFIX}/lib/libpython3.11.so" ] && [ -f "${F180_PREFIX}/include/python3.11/Python.h" ] \
        && [ -d "${F180_PREFIX}/lib/python3.11/lib-dynload" ]; then
    PY_SOURCE="prefix (deps/python)"
    PY_LIB="${F180_PREFIX}/lib/libpython3.11.so"
    PY_INC="${F180_PREFIX}/include/python3.11"
    PY_LIBDIR="${F180_PREFIX}/lib"
    if [ -f "${F180_PREFIX}/lib/python311.zip" ]; then
        PY_ARGS+=(--stdlib-zip "${F180_PREFIX}/lib/python311.zip")
    else
        [ -f "${F180_PREFIX}/lib/python3.11/os.py" ] || die "the prefix's Python has no standard library"
        PY_ARGS+=(--stdlib-dir "${F180_PREFIX}/lib/python3.11")
    fi
    PY_ARGS+=(--dynload "${F180_PREFIX}/lib/python3.11/lib-dynload")
else
    PY_SOURCE="Chaquopy 3.11.14-0 (deps/python's install is not in the prefix yet)"
    f180_fetch "${CHAQUOPY_TARGET}" "${DL}/chaquopy/target-3.11.14-0-arm64-v8a.zip" "${CHAQUOPY_TARGET_SHA}"
    f180_fetch "${CHAQUOPY_STDLIB}" "${DL}/chaquopy/target-3.11.14-0-stdlib-pyc.zip" "${CHAQUOPY_STDLIB_SHA}"
    CQ="${DL}/chaquopy/target"
    if [ ! -f "${CQ}/.unpacked" ]; then
        rm -rf "${CQ}" && mkdir -p "${CQ}"
        "${HOST_PY}" -I -c 'import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' \
            "${DL}/chaquopy/target-3.11.14-0-arm64-v8a.zip" "${CQ}"
        touch "${CQ}/.unpacked"
    fi
    PY_LIB="${CQ}/jniLibs/arm64-v8a/libpython3.11.so"
    PY_INC="${CQ}/include/python3.11"
    PY_LIBDIR="${CQ}/jniLibs/arm64-v8a"
    PY_ARGS+=(--stdlib-zip "${DL}/chaquopy/target-3.11.14-0-stdlib-pyc.zip" --dynload "${CQ}/lib-dynload/arm64-v8a")
fi
f180_log "build_apk: Python from ${PY_SOURCE}"

EXTRA_LIBDIRS=()
XR_ARGS=()
if [ "${FLAVOR}" = "fission" ]; then
    [ -d "${FC_INSTALL}/Mod/Fission180" ] || die "W3's install has no Mod/Fission180 (${FC_INSTALL})"
    [ -f "${FC_BUILD}/build.ninja" ] || die "no FreeCAD build tree (${FC_BUILD}): MainGui.cpp's flags come from it"
    # Khronos' OpenXR loader: the prefix's (deps/openxr-loader), else from the pinned AAR here.
    if [ -f "${F180_PREFIX}/lib/libopenxr_loader.so" ]; then
        OPENXR_DIR="${F180_PREFIX}"
    else
        f180_fetch "${OPENXR_AAR}" "${DL}/openxr_loader_for_android-1.1.49.aar" "${OPENXR_AAR_SHA}"
        mkdir -p "${DL}/openxr/lib"
        "${HOST_PY}" -I -c 'import sys, zipfile; open(sys.argv[2], "wb").write(zipfile.ZipFile(sys.argv[1]).read("jni/arm64-v8a/libopenxr_loader.so"))' \
            "${DL}/openxr_loader_for_android-1.1.49.aar" "${DL}/openxr/lib/libopenxr_loader.so"
        OPENXR_DIR="${DL}/openxr"
    fi
    EXTRA_LIBDIRS+=(--lib-dir "${FC_INSTALL}/lib" --lib-dir "${OPENXR_DIR}/lib")
    # Fission180XR for Android: FreeCAD's install has it when its build had BUILD_FISSION180_XR=ON;
    # else built here standalone against the prefix (gl4es package, Coin, Python, this loader), the
    # way src/Mod/Fission180XR/tests/android_check.sh does, with its checks (GL gate, NEEDED).
    if [ -n "${F180_XR_MODULE:-}" ]; then
        XR_SO="${F180_XR_MODULE}"
    elif [ -f "${FC_INSTALL}/lib/Fission180XR.so" ]; then
        XR_SO="${FC_INSTALL}/lib/Fission180XR.so"
    else
        f180_log "build_apk: Fission180XR for Android (log ${F180_ANDROID}/app-shell/fission180xr/android_check.log)"
        # (the folder for its log: a new build machine has none yet, the home server's first APK)
        mkdir -p "${F180_ANDROID}/app-shell/fission180xr"
        F180_OPENXR_ANDROID="${OPENXR_DIR}" heavy "${F180_REPO}/src/Mod/Fission180XR/tests/android_check.sh" \
            "${F180_ANDROID}/app-shell/fission180xr" > "${F180_ANDROID}/app-shell/fission180xr/android_check.log" 2>&1 \
            || { tail -20 "${F180_ANDROID}/app-shell/fission180xr/android_check.log"; die "Fission180XR for Android failed (above)"; }
        XR_SO="${F180_ANDROID}/app-shell/fission180xr/build/b/xr/Fission180XR.so"
    fi
    [ -f "${XR_SO}" ] || die "no Fission180XR.so (${XR_SO})"
    # FreeCAD's module folder: where FreeCAD's build puts it (lib/, on sys.path; as on the PC).
    XR_ARGS+=(--extra-module "lib/Fission180XR.so=${XR_SO}")
fi
# PyYAML, for FreeCAD's CAM (Manufacture), pinned.
if [ "${FLAVOR}" = "fission" ]; then
    PYYAML="$(f180_pyyaml "${DL}/pyyaml" "${HOST_PY}")" || die "could not fetch PyYAML (pyyaml.sh)"
fi
mapfile -t LICENCE_ARGS < <(licence_args "${FLAVOR}")

# CA certificates for Python's ssl (none on the Quest otherwise): certifi's bundle, pinned.
CACERT="$(f180_cacert "${DL}/certifi" "${HOST_PY}")" || die "could not fetch certifi's CA bundle (cacert.sh)"

# Version: Fission's own (src/Mod/Fission180/VERSION); the code grows with time (yyDDDHHMM, UTC)
# so each build installs over the previous one.
VERSION_NAME="$(tr -d '[:space:]' < "${F180_REPO}/src/Mod/Fission180/VERSION")-quest"
VERSION_CODE="$(date -u +%y%j%H%M | sed 's/^0*//')"

# Android's public libraries: the NDK's stubs for API 34 (what an app may link).
ANDROID_PUBLIC=()
for f in "${F180_LLVM}/sysroot/usr/lib/${F180_TRIPLE}/34/"*.so; do ANDROID_PUBLIC+=("$(basename "${f}")"); done

# ---------------------------------------------------------------------------------------------
# Fission's own files come from FreeCAD's Android install (Mod/Fission180), which only
# tools/fission180/android/freecad/build.sh's gui + install steps refresh: an APK built after a
# change to src/Mod/Fission180 without them ships the OLD Fission (2026-12-14: five phone APKs had
# no flat mode). Every file of the source must be in the install, the same bytes (the fonts too:
# without fission180/fonts' symbol fonts a phone draws boxes, android_fonts_core.py).
if [ "${FLAVOR}" = "fission" ]; then
    STALE="$("${HOST_PY}" -I - "${F180_REPO}/src/Mod/Fission180" "${FC_INSTALL}/Mod/Fission180" <<'PYEOF'
import filecmp, os, sys
src, inst = sys.argv[1], sys.argv[2]
bad = []
for root, dirs, files in os.walk(src):
    dirs[:] = [d for d in dirs if d not in ("__pycache__", "Fission180Tests", "glossary")]
    for name in files:
        if name == "CMakeLists.txt" or not name.endswith((".py", ".ui", ".svg", ".png", ".json", ".txt", ".qss", ".ttf", ".po")):
            continue  # (CMakeLists.txt: the build's recipe, never installed)
        a = os.path.join(root, name)
        b = os.path.join(inst, os.path.relpath(a, src))
        if not os.path.isfile(b) or not filecmp.cmp(a, b, shallow=False):
            bad.append(os.path.relpath(a, src))
print("%d %s" % (len(bad), " ".join(bad[:8])))
PYEOF
)"
    if [ "${STALE%% *}" != "0" ]; then
        die "FreeCAD's Android install has an old Fission (${STALE} ...): run tools/fission180/android/freecad/build.sh gui install first"
    fi
    f180_log "build_apk: Fission's files in FreeCAD's install match the source"
fi

# ---------------------------------------------------------------------------------------------
# 2. Stage
STAGE_ARGS=(--flavor "${FLAVOR}" --stage "${WORK}/stage" --package "${WORK}/package" --app-dir "${HERE}"
            --readelf "${READELF}" --prefix "${F180_PREFIX}" --python-lib "${PY_LIB}"
            --python-libdir "${PY_LIBDIR}" "${PY_ARGS[@]}" --site "${SITE}" --cacert "${CACERT}"
            --package-name "${PACKAGE_NAME}" --label "${LABEL}" --version-name "${VERSION_NAME}"
            "${EXTRA_LIBDIRS[@]}" "${XR_ARGS[@]}" "${LICENCE_ARGS[@]}" --android-public "${ANDROID_PUBLIC[@]}")
[ "${FLAVOR}" = "fission" ] && STAGE_ARGS+=(--freecad-install "${FC_INSTALL}" --yaml "${PYYAML}")
mkdir -p "${WORK}/stage"
if ! "${HOST_PY}" -I "${HERE}/stage.py" "${STAGE_ARGS[@]}"; then
    if [ "${F180_ALLOW_MISSING:-0}" = "1" ]; then
        f180_log "build_apk: inputs missing (above); building anyway (F180_ALLOW_MISSING=1)"
    else
        die "inputs missing (above). F180_ALLOW_MISSING=1 builds anyway."
    fi
fi
# The rebuilt platform plugin (QPA_PLUGIN, above) goes into the package folder: androiddeployqt first
# copies the kit's prebuilt plugin into the Gradle project, then the package folder over it
# (copyAndroidSources, which overwrites; qtbase 6.8.3 src/tools/androiddeployqt/main.cpp), so the
# APK gets this one. Checked after androiddeployqt (step 5) and by check_apk.sh.
cp "${QPA_PLUGIN}" "${WORK}/package/libs/${F180_ABI}/${QPA_PLUGIN_NAME}"
f180_log "build_apk: Qt's platform plugin: the rebuilt one with the touch fix (${QPA_PLUGIN})"

# ---------------------------------------------------------------------------------------------
# 3. (fission) FreeCAD's MainGui.cpp with FreeCAD's own compile flags, main -> fission180_freecad_main
CMAKE_EXTRA=()
if [ "${FLAVOR}" = "fission" ]; then
    ninja -C "${FC_BUILD}" -t compdb > "${WORK}/compdb.json"
    for MAIN in MainGui MainCmd; do
    "${HOST_PY}" -I - "${WORK}/compdb.json" "${WORK}/${MAIN}.o" "src/Main/${MAIN}.cpp" > "${WORK}/${MAIN}-compile.sh" <<'EOF'
import json, shlex, sys
db, out, want = sys.argv[1:4]
entries = [e for e in json.load(open(db)) if e["file"].replace("\\", "/").endswith(want)]
if not entries:
    sys.exit("[Fission 180] FreeCAD's build tree has no compile command for %s (BUILD_GUI=ON?)" % want)
e = entries[0]
args = shlex.split(e.get("command") or shlex.join(e["arguments"]))
clean, skip = [], 0
for i, a in enumerate(args):
    if skip:
        skip -= 1
        continue
    if a in ("-o", "-MF", "-MT", "-MQ"):
        skip = 1
        continue
    if a in ("-MD", "-MMD"):
        continue
    clean.append("-fPIC" if a == "-fPIE" else a)
if "-fPIC" not in clean:
    clean.append("-fPIC")
print("cd %s && %s -o %s" % (shlex.quote(e["directory"]), shlex.join(clean), shlex.quote(out)))
EOF
    done
    f180_log "build_apk: compiling FreeCAD's MainGui.cpp and MainCmd.cpp with FreeCAD's flags"
    heavy bash "${WORK}/MainGui-compile.sh"
    heavy bash "${WORK}/MainCmd-compile.sh"
    "${F180_LLVM}/bin/llvm-objcopy" --redefine-sym=main=fission180_freecad_main "${WORK}/MainGui.o"
    "${F180_LLVM}/bin/llvm-objcopy" --redefine-sym=main=fission180_freecad_cmd_main "${WORK}/MainCmd.o"
    "${F180_LLVM}/bin/llvm-nm" "${WORK}/MainGui.o" | grep -q " T fission180_freecad_main$" \
        || die "MainGui.o has no fission180_freecad_main after renaming"
    "${F180_LLVM}/bin/llvm-nm" "${WORK}/MainCmd.o" | grep -q " T fission180_freecad_cmd_main$" \
        || die "MainCmd.o has no fission180_freecad_cmd_main after renaming"
    # Group 1 (stage.py preload.txt, its libFreeCAD* part): libfission180_app.so needs FreeCAD's
    # core libraries (MainGui.o calls them); the modules form group 2 (step 4b).
    PRELOAD=""
    while IFS= read -r n; do
        case "${n}" in libFreeCAD*) ;; *) continue ;; esac
        [ -f "${WORK}/package/libs/${F180_ABI}/${n}" ] || die "preload library ${n} is not in the package"
        PRELOAD="${PRELOAD:+${PRELOAD};}${WORK}/package/libs/${F180_ABI}/${n}"
    done < "${WORK}/stage/preload.txt"
    [ -n "${PRELOAD}" ] || die "stage.py listed no FreeCAD core library for the load group"
    # The prefix libraries FreeCAD's three core libraries link (fmt, Boost, ...): MainGui.o may
    # call them directly.
    EXTRA_LINK=""
    for n in $("${READELF}" -d "${FC_INSTALL}/lib/libFreeCADGui.so" "${FC_INSTALL}/lib/libFreeCADApp.so" \
                 "${FC_INSTALL}/lib/libFreeCADBase.so" | awk '/NEEDED/ {gsub(/[][]/, "", $NF); print $NF}' | sort -u); do
        [ -f "${F180_PREFIX}/lib/${n}" ] && EXTRA_LINK="${EXTRA_LINK:+${EXTRA_LINK};}${F180_PREFIX}/lib/${n}"
    done
    CMAKE_EXTRA+=(-DF180_FREECAD_MAIN_OBJECT="${WORK}/MainGui.o" -DF180_FREECAD_CMD_OBJECT="${WORK}/MainCmd.o"
                  -DF180_FREECAD_LIBDIR="${FC_INSTALL}/lib" -DF180_FREECAD_EXTRA_LIBS="${EXTRA_LINK}"
                  -DF180_PRELOAD_LIBS="${PRELOAD}"
                  -DF180_CXX_SHARED="${F180_LLVM}/sysroot/usr/lib/${F180_TRIPLE}/libc++_shared.so")
fi

# ---------------------------------------------------------------------------------------------
# 4. libFission180_arm64-v8a.so
f180_log "build_apk: the native entry (CMake log ${WORK}/cmake.log)"
"${QT_A}/bin/qt-cmake" -S "${HERE}" -B "${WORK}/build" -G Ninja -DCMAKE_MAKE_PROGRAM="$(command -v ninja)" \
    -DQT_HOST_PATH="${QT_H}" -DQT_CHAINLOAD_TOOLCHAIN_FILE="${F180_TOOLCHAIN}" \
    -DANDROID_SDK_ROOT="${ANDROID_HOME}" -DANDROID_NDK_ROOT="${ANDROID_NDK_HOME}" \
    -DANDROID_ABI="${F180_ABI}" -DANDROID_PLATFORM="android-${F180_API}" -DANDROID_STL=c++_shared \
    -DCMAKE_BUILD_TYPE=Release -DQT_ANDROID_BUILD_ALL_ABIS=OFF \
    -DF180_FLAVOR="${FLAVOR}" -DF180_PYTHON_INCLUDE="${PY_INC}" -DF180_PYTHON_LIBDIR="${PY_LIBDIR}" \
    -DF180_PACKAGE_DIR="${WORK}/package" -DF180_VERSION_NAME="${VERSION_NAME}" \
    -DF180_VERSION_CODE="${VERSION_CODE}" "${CMAKE_EXTRA[@]}" > "${WORK}/cmake.log" 2>&1 \
    || { tail -30 "${WORK}/cmake.log"; die "CMake configure failed"; }
NATIVE_TARGETS=(Fission180)
[ "${FLAVOR}" = "fission" ] && NATIVE_TARGETS+=(fission180_app fission180_cmd)
heavy ninja -C "${WORK}/build" -j"${F180_JOBS}" "${NATIVE_TARGETS[@]}" > "${WORK}/ninja.log" 2>&1 \
    || { tail -30 "${WORK}/ninja.log"; die "compiling the native entry failed"; }
SETTINGS="${WORK}/build/android-Fission180-deployment-settings.json"
[ -f "${SETTINGS}" ] || die "no ${SETTINGS}"

# ---------------------------------------------------------------------------------------------
# 4b. (fission) libfission180_mods.so: group 2, every FreeCAD module, Fission180XR and pivy
#     (python/sitecustomize.py dlopen()s it at Python's first import of one of them; stage.py's
#     docstring says why not earlier). Its NEEDED list is group 1's load order (the breadth-first
#     order the Android linker builds for libfission180_app.so, root first), then the modules: a
#     symbol group 1 defines therefore binds to the same definition in both groups. lld writes a
#     library's SONAME into NEEDED, and FreeCAD's modules keep SONAMEs such as Part.so (an APK
#     cannot install that name), so those are linked through an empty stand-in whose SONAME is the
#     APK name (stubs/, link time only; the APK holds the real file). An empty library itself.
if [ "${FLAVOR}" = "fission" ]; then
    rm -rf "${WORK}/stubs" && mkdir -p "${WORK}/stubs"
    : > "${WORK}/stubs/empty.c"
    SYSROOT_LIB="${F180_LLVM}/sysroot/usr/lib/${F180_TRIPLE}"
    "${HOST_PY}" -I - "${READELF}" "${WORK}/build/libfission180_app.so" "${WORK}/stage/preload.txt" \
        "${WORK}/package/libs/${F180_ABI}" "${QT_A}/lib" "${SYSROOT_LIB}" "${SYSROOT_LIB}/${F180_API}" \
        > "${WORK}/group2.txt" <<'GROUP2'
import os, re, subprocess, sys
readelf, root, preload, pkg, qtlib, sysroot, sysapi = sys.argv[1:8]
def where(name):
    for d in (pkg, qtlib, sysroot):
        if os.path.isfile(os.path.join(d, name)):
            return os.path.join(d, name)
    if os.path.isfile(os.path.join(sysapi, name)):
        return "SYSTEM"          # Android's own library: a leaf here (its own NEEDED are Android's)
    sys.exit("[Fission 180] group 2: %s found nowhere" % name)
def needed(path):
    out = subprocess.run([readelf, "-d", path], capture_output=True, text=True, check=True).stdout
    return re.findall(r"\(NEEDED\)\s+Shared library: \[(.*?)\]", out)
# group 1 in the linker's breadth-first order, the root first
order, queue, seen = [], [("libfission180_app.so", root)], {"libfission180_app.so"}
while queue:
    name, path = queue.pop(0)
    order.append((name, path))
    if path == "SYSTEM":
        continue
    for n in needed(path):
        if n not in seen:
            seen.add(n)
            queue.append((n, where(n)))
modules = [n for n in open(preload).read().split() if not n.startswith("libFreeCAD")]
for n in modules:
    if n in seen:
        sys.exit("[Fission 180] group 2: module %s is already in group 1" % n)
for name, path in order:
    print("%s\t%s" % (name, os.path.join(sysapi, name) if path == "SYSTEM" else path))
for n in modules:
    print("%s\t%s" % (n, os.path.join(pkg, n)))
GROUP2
    MODS_ITEMS=()
    while IFS=$'\t' read -r n path; do
        so="$("${READELF}" -d "${path}" | sed -n 's/.*(SONAME).*\[\(.*\)\]/\1/p')"
        if [ "${so}" = "${n}" ]; then
            MODS_ITEMS+=("${path}")
        else
            "${CC_ANDROID}" -shared -nostdlib -Wl,-soname,"${n}" -o "${WORK}/stubs/${n}" "${WORK}/stubs/empty.c"
            MODS_ITEMS+=("${WORK}/stubs/${n}")
        fi
    done < "${WORK}/group2.txt"
    "${CC_ANDROID}" -shared -nostdlib -Wl,-soname,libfission180_mods.so -Wl,--no-as-needed \
        -o "${WORK}/build/libfission180_mods.so" "${WORK}/stubs/empty.c" "${MODS_ITEMS[@]}" \
        || die "linking libfission180_mods.so failed"
    N_MODS="$(grep -vc "^libFreeCAD" "${WORK}/stage/preload.txt" || true)"
    N_ALL="$(grep -c . "${WORK}/group2.txt")"
    f180_log "build_apk: load groups: group 1 (libfission180_app.so) $((N_ALL - N_MODS)) libraries in load order; group 2 (libfission180_mods.so) needs those, then ${N_MODS} modules"
fi

# ---------------------------------------------------------------------------------------------
# 5. androiddeployqt + Gradle: --release = Gradle's release build type (not debuggable), unsigned
#    (step 6 signs it); otherwise the debug build type (debuggable, so `adb shell run-as` reaches the
#    app's files). The native code is our Release build either way. Gradle's 8.10 wrapper and the
#    Android Gradle plugin come from Qt's template; Maven Central sometimes answers 429: retried.
f180_log "build_apk: androiddeployqt + Gradle, ${VARIANT} (log ${WORK}/deploy.log)"
DEPLOY_ARGS=()
[ "${VARIANT}" = "release" ] && DEPLOY_ARGS+=(--release)
# A fresh Gradle project each time (no leftovers from an earlier build), holding the main library
# where androiddeployqt looks for it (Qt's CMake copies it there only when it relinks).
rm -rf "${WORK}/build/android-build"
mkdir -p "${WORK}/build/android-build/libs/${F180_ABI}"
cp "${WORK}/build/libFission180_${F180_ABI}.so" "${WORK}/build/android-build/libs/${F180_ABI}/"
if [ "${FLAVOR}" = "fission" ]; then
    # (into the package folder androiddeployqt copies; not Qt "extra libs": nothing loads them before main())
    cp "${WORK}/build/libfission180_app.so" "${WORK}/build/libfission180_mods.so" "${WORK}/build/libfission180_cmd.so" \
        "${WORK}/package/libs/${F180_ABI}/"
fi
ok=0
for attempt in 1 2 3 4; do
    if heavy "${QT_H}/bin/androiddeployqt" --input "${SETTINGS}" --output "${WORK}/build/android-build" \
            --android-platform "${PLATFORM}" "${DEPLOY_ARGS[@]}" --verbose > "${WORK}/deploy.log" 2>&1; then
        ok=1; break
    fi
    if grep -q "429" "${WORK}/deploy.log"; then
        f180_log "build_apk: Maven answered 429 (attempt ${attempt}); waiting"
        sleep $((attempt * 30))
    else
        break
    fi
done
[ "${ok}" = 1 ] || { { grep -n -A6 "What went wrong\|error:" "${WORK}/deploy.log" || tail -20 "${WORK}/deploy.log"; } | head -40; die "androiddeployqt / Gradle failed"; }
cmp -s "${QPA_PLUGIN}" "${WORK}/build/android-build/libs/${F180_ABI}/${QPA_PLUGIN_NAME}" \
    || die "the Gradle project holds another ${QPA_PLUGIN_NAME} than the rebuilt one (androiddeployqt kept Qt's?)"
UNSIGNED="$(ls -t "${WORK}"/build/android-build/build/outputs/apk/"${VARIANT}"/*.apk 2>/dev/null | head -1)"
[ -n "${UNSIGNED}" ] || die "Gradle made no ${VARIANT} APK (${WORK}/deploy.log)"

# ---------------------------------------------------------------------------------------------
# 6. Sign with the kept key (both variants; step 1 checked it is there: signing_key.sh).
[ -f "${KEYSTORE}" ] && [ -f "${KEYPASS}" ] || die "the signing key went away during the build (${KEYS})"
APK="${OUT_DIR}/fission180-${FLAVOR}${APK_SUFFIX}.apk"
"${BUILD_TOOLS}/zipalign" -p -f 4 "${UNSIGNED}" "${WORK}/aligned.apk"
"${BUILD_TOOLS}/apksigner" sign --ks "${KEYSTORE}" --ks-key-alias fission180 \
    --ks-pass "file:${KEYPASS}" --out "${APK}" "${WORK}/aligned.apk"
rm -f "${APK}.idsig"
cp "${WORK}/stage/report.json" "${OUT_DIR}/fission180-${FLAVOR}${APK_SUFFIX}.report.json"

# ---------------------------------------------------------------------------------------------
# 7. Checks
f180_log "build_apk: checking ${APK}"
CHECK_TXT="${OUT_DIR}/fission180-${FLAVOR}${APK_SUFFIX}.check.txt"
if "${HERE}/check_apk.sh" "${APK}" "${FLAVOR}" "${VARIANT}" | tee "${CHECK_TXT}"; then
    f180_log "build_apk: ${APK} built and checked (${VARIANT})"
else
    die "the checks failed (${CHECK_TXT})"
fi
}

main "$@"
