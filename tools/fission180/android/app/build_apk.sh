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
#      certifi's CA bundle (cacert.sh, pinned)
#   2. stage.py: libraries -> libs/arm64-v8a, Python and FreeCAD files -> asset zips + install plan
#   3. (fission) MainGui.cpp compiled with FreeCAD's own flags, its main renamed
#   4. libFission180_arm64-v8a.so with Qt's CMake for Android
#   5. androiddeployqt + Gradle: the APK (one copy of Qt and libc++_shared.so, from the Qt kit),
#      Gradle's release or debug build type
#   6. zipalign + apksigner with the kept key in .fission180-cache/android/keys/ (made once, kept,
#      never committed: the same key every build and both variants, so "adb install -r" updates
#      keep the app's data)
#   7. check_apk.sh: the variant, aapt2 badging, every library aarch64 with its NEEDED inside the APK
#      or Android's public libraries, the GL-symbol gate, the install plan, the flavour's required
#      parts, the CA bundle, apksigner verify, sizes
# Output: .fission180-cache/android/apk/fission180-<flavor>[-debug].apk (+ .check.txt, .report.json)
#
# Environment: JOBS (default 2), F180_VARIANT (release|debug), F180_ALLOW_MISSING=1 (build even if
# a required input is missing; check_apk.sh then warns loudly instead of failing: for trying the
# shell only, never for an APK that goes to Luca).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../deps/common.sh
source "${HERE}/../deps/common.sh"
# shellcheck source=cacert.sh
source "${HERE}/cacert.sh"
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
HOST_PY="${F180_HOST_PYTHON:-$(command -v python3.11 || true)}"
OUT_DIR="${F180_ANDROID}/apk"
KEYS="${F180_ANDROID}/keys"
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
[ -n "${HOST_PY}" ] || die "no python3.11 on this machine (it compiles the .pyc files: same 3.11 bytecode)"
command -v java > /dev/null || die "no Java (JDK 17+)"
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
if [ "${FLAVOR}" = "fission" ]; then
    [ -d "${FC_INSTALL}/Mod/Fission180" ] || die "W3's install has no Mod/Fission180 (${FC_INSTALL})"
    [ -f "${FC_BUILD}/build.ninja" ] || die "no FreeCAD build tree (${FC_BUILD}): MainGui.cpp's flags come from it"
    f180_fetch "${OPENXR_AAR}" "${DL}/openxr_loader_for_android-1.1.49.aar" "${OPENXR_AAR_SHA}"
    mkdir -p "${DL}/openxr"
    "${HOST_PY}" -I -c 'import sys, zipfile; open(sys.argv[2], "wb").write(zipfile.ZipFile(sys.argv[1]).read("jni/arm64-v8a/libopenxr_loader.so"))' \
        "${DL}/openxr_loader_for_android-1.1.49.aar" "${DL}/openxr/libopenxr_loader.so"
    EXTRA_LIBDIRS+=(--lib-dir "${FC_INSTALL}/lib" --lib-dir "${DL}/openxr")
fi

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
# 2. Stage
STAGE_ARGS=(--flavor "${FLAVOR}" --stage "${WORK}/stage" --package "${WORK}/package" --app-dir "${HERE}"
            --readelf "${READELF}" --prefix "${F180_PREFIX}" --python-lib "${PY_LIB}"
            --python-libdir "${PY_LIBDIR}" "${PY_ARGS[@]}" --site "${SITE}" --cacert "${CACERT}"
            --package-name "${PACKAGE_NAME}" --label "${LABEL}" --version-name "${VERSION_NAME}"
            "${EXTRA_LIBDIRS[@]}" --android-public "${ANDROID_PUBLIC[@]}")
[ "${FLAVOR}" = "fission" ] && STAGE_ARGS+=(--freecad-install "${FC_INSTALL}")
mkdir -p "${WORK}/stage"
if ! "${HOST_PY}" -I "${HERE}/stage.py" "${STAGE_ARGS[@]}"; then
    if [ "${F180_ALLOW_MISSING:-0}" = "1" ]; then
        f180_log "build_apk: inputs missing (above); building anyway (F180_ALLOW_MISSING=1)"
    else
        die "inputs missing (above). F180_ALLOW_MISSING=1 builds anyway."
    fi
fi

# ---------------------------------------------------------------------------------------------
# 3. (fission) FreeCAD's MainGui.cpp with FreeCAD's own compile flags, main -> fission180_freecad_main
CMAKE_EXTRA=()
if [ "${FLAVOR}" = "fission" ]; then
    ninja -C "${FC_BUILD}" -t compdb > "${WORK}/compdb.json"
    "${HOST_PY}" -I - "${WORK}/compdb.json" "${WORK}/MainGui.o" > "${WORK}/maingui-compile.sh" <<'EOF'
import json, shlex, sys
db, out = sys.argv[1:3]
entries = [e for e in json.load(open(db)) if e["file"].replace("\\", "/").endswith("src/Main/MainGui.cpp")]
if not entries:
    sys.exit("[Fission 180] FreeCAD's build tree has no compile command for src/Main/MainGui.cpp (BUILD_GUI=ON?)")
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
    f180_log "build_apk: compiling FreeCAD's MainGui.cpp with FreeCAD's flags"
    f180_locked bash "${WORK}/maingui-compile.sh"
    "${F180_LLVM}/bin/llvm-objcopy" --redefine-sym=main=fission180_freecad_main "${WORK}/MainGui.o"
    "${F180_LLVM}/bin/llvm-nm" "${WORK}/MainGui.o" | grep -q " T fission180_freecad_main$" \
        || die "MainGui.o has no fission180_freecad_main after renaming"
    # The prefix libraries FreeCAD's three core libraries link (fmt, Boost, ...): MainGui.o may
    # call them directly.
    EXTRA_LINK=""
    for n in $("${READELF}" -d "${FC_INSTALL}/lib/libFreeCADGui.so" "${FC_INSTALL}/lib/libFreeCADApp.so" \
                 "${FC_INSTALL}/lib/libFreeCADBase.so" | awk '/NEEDED/ {gsub(/[][]/, "", $NF); print $NF}' | sort -u); do
        [ -f "${F180_PREFIX}/lib/${n}" ] && EXTRA_LINK="${EXTRA_LINK:+${EXTRA_LINK};}${F180_PREFIX}/lib/${n}"
    done
    CMAKE_EXTRA+=(-DF180_FREECAD_MAIN_OBJECT="${WORK}/MainGui.o" -DF180_FREECAD_LIBDIR="${FC_INSTALL}/lib"
                  -DF180_FREECAD_EXTRA_LIBS="${EXTRA_LINK}")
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
ninja -C "${WORK}/build" -j"${F180_JOBS}" Fission180 > "${WORK}/ninja.log" 2>&1 \
    || { tail -30 "${WORK}/ninja.log"; die "compiling the native entry failed"; }
SETTINGS="${WORK}/build/android-Fission180-deployment-settings.json"
[ -f "${SETTINGS}" ] || die "no ${SETTINGS}"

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
ok=0
for attempt in 1 2 3 4; do
    if f180_locked "${QT_H}/bin/androiddeployqt" --input "${SETTINGS}" --output "${WORK}/build/android-build" \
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
UNSIGNED="$(ls -t "${WORK}"/build/android-build/build/outputs/apk/"${VARIANT}"/*.apk 2>/dev/null | head -1)"
[ -n "${UNSIGNED}" ] || die "Gradle made no ${VARIANT} APK (${WORK}/deploy.log)"

# ---------------------------------------------------------------------------------------------
# 6. Sign with the kept key (both variants).
mkdir -p "${KEYS}" && chmod 700 "${KEYS}"
if [ ! -f "${KEYSTORE}" ]; then
    f180_log "build_apk: making the app's key ${KEYSTORE} (kept: every build is signed with it)"
    head -c 24 /dev/urandom | base64 | tr -d '/+=' > "${KEYPASS}"
    chmod 600 "${KEYPASS}"
    keytool -genkeypair -keystore "${KEYSTORE}" -storetype PKCS12 -alias fission180 -keyalg RSA \
        -keysize 3072 -validity 10000 -dname "CN=Fission 180 debug, O=Fission 180" \
        -storepass "$(cat "${KEYPASS}")" > /dev/null 2>&1
    chmod 600 "${KEYSTORE}"
fi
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
