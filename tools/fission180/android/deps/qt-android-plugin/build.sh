#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on Android: rebuilds Qt 6.8.3's Android platform plugin
# (libplugins_platforms_qtforandroid_arm64-v8a.so) with one fix, touch-mapping.patch, and installs it
# into .fission180-cache/android/prefix/arm64-v8a/plugins/platforms/. build_apk.sh ships it instead of
# the prebuilt one from the Qt kit (deps/qt-pyside).
#
# Why: with Qt 6.8.3 a finger tap lands in the wrong place in every window that is not at the
# screen's top-left corner (menus, drop-downs, dialogs): the touch is moved by the window's position
# twice, once in Qt's Java code and once in the plugin (QTBUG-127925, QTBUG-130576; fixed upstream
# in Qt 6.9.1). touch-mapping.patch says exactly what goes wrong and what it changes: one function,
# touchAdd() in androidjniinput.cpp, nothing else in Qt.
#
# How (CMakeLists.txt says more): qtbase's own plugin CMakeLists.txt, built against the installed Qt
# for Android with Qt's own internal build rules (Qt6BuildInternals, in the kit), so the source list,
# features, flags, version script and plugin metadata are those of Qt's build. Same NDK as Qt's
# (r26b) and as the app; API level 28 as Qt's own libraries (the prebuilt plugin's Android note says
# 28; it loads on every newer Android). Built RelWithDebInfo as Qt's release kit, then stripped like
# the prebuilt (no symbol table); the unstripped copy stays in build/qt-android-plugin/unstripped.
#
# Sources: qtbase-everywhere-src-6.8.3.tar.xz from download.qt.io (sha256 pinned below, read from
# download.qt.io's .sha256 file); extracted: the plugin's folder, src/3rdparty/android (extract.h, the
# style extractor's header) and qtbase's .cmake.conf.
#
# Checks, against the prebuilt plugin of the kit (every run, a few seconds):
#   - AArch64; no SONAME, as the prebuilt (a CMake MODULE library); the same NEEDED list;
#   - the same exported dynamic symbols, versions included (qt_plugin_instance,
#     qt_plugin_query_metadata_v2, JNI_OnLoad, ...);
#   - the same plugin metadata (the .note.qt.metadata ELF note: IID, class name, "android" key);
#   - every undefined symbol is exported, with its version, by a library in its NEEDED list (the Qt
#     kit's libQt6Gui/libQt6Core, the NDK's API 28 stubs, libc++_shared.so);
#   - the fix is in: the undefined symbols differ from the prebuilt's by exactly two, touchAdd's:
#     QPlatformWindow::mapToGlobalF(QPointF) is used, QWindow::mapToGlobal(QPointF) no longer is.
#
# Usage: tools/fission180/android/deps/qt-android-plugin/build.sh   (FORCE=1 rebuilds; JOBS=n, default 2)

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../common.sh
source "${HERE}/../common.sh"

QT_VER="6.8.3"
QTBASE_URL="https://download.qt.io/archive/qt/6.8/${QT_VER}/submodules/qtbase-everywhere-src-${QT_VER}.tar.xz"
QTBASE_SHA256="56001b905601bb9023d399f3ba780d7fa940f3e4861e496a7c490331f49e0b80"
# The untouched androidjniinput.cpp the patch expects, and the prebuilt plugin it is compared with
# (Qt's archive qtbase-MacOS-MacOS_13-Clang-Android-Android_ANY-ARM64.7z, as deps/qt-pyside installs it).
JNIINPUT_SHA256="f15cec498c4d7a2188853bd84dc0bbf790953f6aa84f367363fa34807231d651"
PREBUILT_SHA256="8d80fb648660a6c285cf251992b15d4a8438a34301a41ccab4893f1d8a1245a8"
PLUGIN_API="28"

QT_A="${F180_ANDROID}/qt/${QT_VER}/android_arm64_v8a"
QT_H="${F180_ANDROID}/qt/${QT_VER}/gcc_64"
PLUGIN="libplugins_platforms_qtforandroid_${F180_ABI}.so"
PREBUILT="${QT_A}/plugins/platforms/${PLUGIN}"
SRC_ROOT="${F180_SRC}/qt-android-plugin"
TARBALL="${SRC_ROOT}/qtbase-everywhere-src-${QT_VER}.tar.xz"
SRC_DIR="${SRC_ROOT}/qtbase-everywhere-src-${QT_VER}"
BUILD_ROOT="${F180_BUILD}/qt-android-plugin"
BUILD_DIR="${BUILD_ROOT}/cmake"
UNSTRIPPED="${BUILD_ROOT}/unstripped/${PLUGIN}"
OUT="${F180_PREFIX}/plugins/platforms/${PLUGIN}"
STAMP="${BUILD_ROOT}/installed.stamp"
READELF="${F180_LLVM}/bin/llvm-readelf"
NM="${F180_LLVM}/bin/llvm-nm"
NDK_LIBS="${F180_LLVM}/sysroot/usr/lib/${F180_TRIPLE}"

# What the stamp records: a new script, patch, recipe, source or Qt kit means a rebuild.
stamp_text() {
    echo "qt-android-plugin ${QT_VER} ${QTBASE_SHA256} ${PREBUILT_SHA256} api ${PLUGIN_API}"
    sha256sum "${HERE}/build.sh" "${HERE}/CMakeLists.txt" "${HERE}/touch-mapping.patch" "${HERE}/../common.sh" | cut -d' ' -f1
}
is_installed() {
    [ -f "${STAMP}" ] && [ "$(cat "${STAMP}")" = "$(stamp_text)" ] && [ -f "${OUT}" ] && [ -f "${UNSTRIPPED}" ]
}

# ---------------------------------------------------------------------------------------------
# Inputs: the Qt kit (deps/qt-pyside/build.sh), the prebuilt plugin it holds, the host Qt (moc).
check_inputs() {
    [ -f "${QT_A}/lib/cmake/Qt6BuildInternals/Qt6BuildInternalsConfig.cmake" ] \
        || { f180_log "qt-android-plugin: no Qt ${QT_VER} for Android with its build rules: run tools/fission180/android/deps/qt-pyside/build.sh"; return 1; }
    [ -x "${QT_H}/libexec/moc" ] \
        || { f180_log "qt-android-plugin: no host Qt ${QT_VER} (moc): run tools/fission180/android/deps/qt-pyside/build.sh"; return 1; }
    [ -f "${PREBUILT}" ] || { f180_log "qt-android-plugin: no prebuilt plugin ${PREBUILT}"; return 1; }
    local got
    got="$(sha256sum "${PREBUILT}" | cut -d' ' -f1)"
    [ "${got}" = "${PREBUILT_SHA256}" ] \
        || { f180_log "qt-android-plugin: the kit's prebuilt plugin is not the one this script knows (${got}): another Qt?"; return 1; }
}

# ---------------------------------------------------------------------------------------------
# Sources: pinned tarball; only the folders the plugin needs (header); then the patch.
prepare_sources() {
    f180_fetch "${QTBASE_URL}" "${TARBALL}" "${QTBASE_SHA256}"
    rm -rf "${SRC_DIR}" "${SRC_ROOT}/extract"
    mkdir "${SRC_ROOT}/extract"
    tar --no-same-owner -xJf "${TARBALL}" -C "${SRC_ROOT}/extract" \
        "qtbase-everywhere-src-${QT_VER}/.cmake.conf" \
        "qtbase-everywhere-src-${QT_VER}/src/3rdparty/android" \
        "qtbase-everywhere-src-${QT_VER}/src/plugins/platforms/android"
    mv "${SRC_ROOT}/extract/qtbase-everywhere-src-${QT_VER}" "${SRC_DIR}"
    rmdir "${SRC_ROOT}/extract"
    local f="${SRC_DIR}/src/plugins/platforms/android/androidjniinput.cpp" got
    got="$(sha256sum "${f}" | cut -d' ' -f1)"
    [ "${got}" = "${JNIINPUT_SHA256}" ] || { f180_log "qt-android-plugin: androidjniinput.cpp is not the one the patch expects (${got})"; return 1; }
    patch -d "${SRC_DIR}" -p1 --forward --quiet < "${HERE}/touch-mapping.patch"
    f180_log "qt-android-plugin: sources ready in ${SRC_DIR} (touch-mapping.patch applied)"
}

# ---------------------------------------------------------------------------------------------
# Configure and compile (under the shared build lock: one big build at a time).
build_locked() {
    rm -rf "${BUILD_DIR}"
    f180_log "qt-android-plugin: configure (log ${BUILD_ROOT}/configure.log)"
    cmake -S "${HERE}" -B "${BUILD_DIR}" -G Ninja \
        -DCMAKE_TOOLCHAIN_FILE="${QT_A}/lib/cmake/Qt6/qt.toolchain.cmake" \
        -DQT_CHAINLOAD_TOOLCHAIN_FILE="${F180_TOOLCHAIN}" \
        -DQT_HOST_PATH="${QT_H}" \
        -DANDROID_SDK_ROOT="${ANDROID_HOME}" -DANDROID_NDK_ROOT="${ANDROID_NDK_HOME}" \
        -DANDROID_ABI="${F180_ABI}" -DANDROID_PLATFORM="android-${PLUGIN_API}" -DANDROID_STL=c++_shared \
        -DCMAKE_BUILD_TYPE=RelWithDebInfo \
        -DCMAKE_FIND_USE_PACKAGE_REGISTRY=OFF \
        -DQT_GENERATE_SBOM=OFF \
        -DF180_QTBASE_SRC="${SRC_DIR}" > "${BUILD_ROOT}/configure.log" 2>&1 \
        || { tail -30 "${BUILD_ROOT}/configure.log"; f180_log "qt-android-plugin: configure failed"; return 1; }
    f180_log "qt-android-plugin: compile (-j${F180_JOBS}, log ${BUILD_ROOT}/build.log)"
    cmake --build "${BUILD_DIR}" -j "${F180_JOBS}" --target QAndroidIntegrationPlugin > "${BUILD_ROOT}/build.log" 2>&1 \
        || { tail -30 "${BUILD_ROOT}/build.log"; f180_log "qt-android-plugin: compile failed"; return 1; }
}

# ---------------------------------------------------------------------------------------------
# The built file: kept unstripped, installed stripped (atomic rename).
install_plugin() {
    local built
    built="$(find "${BUILD_DIR}" -name "${PLUGIN}" -type f | head -1)"
    [ -n "${built}" ] || { f180_log "qt-android-plugin: the build made no ${PLUGIN}"; return 1; }
    mkdir -p "$(dirname "${UNSTRIPPED}")" "$(dirname "${OUT}")"
    cp -f "${built}" "${UNSTRIPPED}"
    "${F180_LLVM}/bin/llvm-strip" --strip-all -o "${OUT}.f180new" "${UNSTRIPPED}"
    mv -f "${OUT}.f180new" "${OUT}"
    f180_log "qt-android-plugin: installed ${OUT} ($(stat -c %s "${OUT}") bytes; prebuilt $(stat -c %s "${PREBUILT}"))"
}

# ---------------------------------------------------------------------------------------------
# Checks (header). Prints what it compared; returns 1 on any difference.
check_plugin() {
    local bad=0 work
    work="$(mktemp -d)"
    # shellcheck disable=SC2064
    trap "rm -rf '${work}'" RETURN
    f180_log "qt-android-plugin: checking ${OUT} against the prebuilt ${PREBUILT}"
    file -L "${OUT}" | grep -q "ARM aarch64" || { f180_log "qt-android-plugin: not an aarch64 file"; bad=1; }

    local f tag
    for tag in new old; do
        f="${OUT}"; [ "${tag}" = old ] && f="${PREBUILT}"
        "${READELF}" -d "${f}" > "${work}/${tag}.dyn"
        awk '/\(NEEDED\)/ {gsub(/[][]/, "", $NF); print $NF}' "${work}/${tag}.dyn" > "${work}/${tag}.needed"
        awk '/\(SONAME\)/ {gsub(/[][]/, "", $NF); print $NF}' "${work}/${tag}.dyn" > "${work}/${tag}.soname"
        # defined symbols with their version (name@@ver / name@ver), sorted
        "${NM}" -D --defined-only "${f}" | awk '{print $NF}' | LC_ALL=C sort > "${work}/${tag}.def"
        "${NM}" -D --undefined-only "${f}" | awk '{print $NF}' | LC_ALL=C sort > "${work}/${tag}.undef"
        "${F180_LLVM}/bin/llvm-objcopy" --dump-section ".note.qt.metadata=${work}/${tag}.meta" "${f}" "${work}/${tag}.copy" \
            || : > "${work}/${tag}.meta"
    done

    if [ -s "${work}/new.soname" ] || [ -s "${work}/old.soname" ]; then
        f180_log "qt-android-plugin: SONAME new '$(cat "${work}/new.soname")', prebuilt '$(cat "${work}/old.soname")' (the prebuilt has none)"
        cmp -s "${work}/new.soname" "${work}/old.soname" || bad=1
    else
        f180_log "qt-android-plugin: SONAME: none, as the prebuilt"
    fi
    if cmp -s "${work}/new.needed" "${work}/old.needed"; then
        f180_log "qt-android-plugin: NEEDED: the same $(wc -l < "${work}/new.needed") libraries in the same order: $(tr '\n' ' ' < "${work}/new.needed")"
    elif cmp -s <(LC_ALL=C sort "${work}/new.needed") <(LC_ALL=C sort "${work}/old.needed"); then
        f180_log "qt-android-plugin: NEEDED: the same $(wc -l < "${work}/new.needed") libraries, other order: $(tr '\n' ' ' < "${work}/new.needed")"
    else
        f180_log "qt-android-plugin: NEEDED differs: new $(tr '\n' ' ' < "${work}/new.needed"); prebuilt $(tr '\n' ' ' < "${work}/old.needed")"
        bad=1
    fi
    if cmp -s "${work}/new.def" "${work}/old.def"; then
        f180_log "qt-android-plugin: exported symbols: the same $(wc -l < "${work}/new.def") ($(grep -o '^[^@]*' "${work}/new.def" | grep -E '^(qt_plugin|JNI_OnLoad)' | tr '\n' ' ')...)"
    else
        f180_log "qt-android-plugin: exported symbols differ (< new, > prebuilt):"
        diff "${work}/new.def" "${work}/old.def" | grep '^[<>]' | sed 's/^/    /' || true
        bad=1
    fi
    if [ -s "${work}/new.meta" ] && cmp -s "${work}/new.meta" "${work}/old.meta"; then
        f180_log "qt-android-plugin: plugin metadata (.note.qt.metadata): identical ($(stat -c %s "${work}/new.meta") bytes)"
    else
        f180_log "qt-android-plugin: plugin metadata (.note.qt.metadata) differs or is missing"; bad=1
    fi

    # The fix: exactly touchAdd's two references changed.
    local plus minus
    plus="$(LC_ALL=C comm -23 "${work}/new.undef" "${work}/old.undef" | tr '\n' ' ')"
    minus="$(LC_ALL=C comm -13 "${work}/new.undef" "${work}/old.undef" | tr '\n' ' ')"
    if [ "${plus}" = "_ZNK15QPlatformWindow12mapToGlobalFERK7QPointF@Qt_6_PRIVATE_API " ] \
            && [ "${minus}" = "_ZNK7QWindow11mapToGlobalERK7QPointF@Qt_6 " ]; then
        f180_log "qt-android-plugin: the fix is in: undefined symbols as the prebuilt's ($(wc -l < "${work}/old.undef")) except touchAdd's: + QPlatformWindow::mapToGlobalF(QPointF), - QWindow::mapToGlobal(QPointF)"
    else
        f180_log "qt-android-plugin: undefined symbols differ from the prebuilt's other than expected: new only: ${plus:-none}; prebuilt only: ${minus:-none}"
        bad=1
    fi

    # Every undefined symbol is exported by a NEEDED library (with its version, when it has one).
    local n lib
    : > "${work}/exports"
    while IFS= read -r n; do
        case "${n}" in
            libQt6*) lib="${QT_A}/lib/${n}" ;;
            libc++_shared.so) lib="${NDK_LIBS}/libc++_shared.so" ;;
            *) lib="${NDK_LIBS}/${PLUGIN_API}/${n}" ;;
        esac
        [ -f "${lib}" ] || { f180_log "qt-android-plugin: NEEDED ${n}: no ${lib}"; bad=1; continue; }
        "${NM}" -D --defined-only "${lib}" | awk '{print $NF}' | sed 's/@@/@/' >> "${work}/exports"
        "${NM}" -D --defined-only "${lib}" | awk '{print $NF}' | sed 's/@.*//' >> "${work}/exports"
    done < "${work}/new.needed"
    LC_ALL=C sort -u -o "${work}/exports" "${work}/exports"
    # weak undefined symbols may stay unresolved; list them apart
    "${NM}" -D --undefined-only "${OUT}" | awk '$1 == "w" || $1 == "v" {print $NF}' | LC_ALL=C sort > "${work}/new.weak"
    LC_ALL=C comm -23 "${work}/new.undef" "${work}/exports" | LC_ALL=C comm -23 - "${work}/new.weak" > "${work}/unresolved"
    if [ -s "${work}/unresolved" ]; then
        f180_log "qt-android-plugin: $(wc -l < "${work}/unresolved") undefined symbols no NEEDED library exports:"
        head -20 "${work}/unresolved" | sed 's/^/    /'
        bad=1
    else
        f180_log "qt-android-plugin: all $(wc -l < "${work}/new.undef") undefined symbols are exported by its NEEDED libraries ($(wc -l < "${work}/new.weak") weak)"
    fi
    return "${bad}"
}

# ---------------------------------------------------------------------------------------------
if [ "${1:-}" = "__locked" ]; then
    build_locked
    exit 0
fi

check_inputs
if [ "${FORCE:-0}" != "1" ] && is_installed; then
    f180_log "qt-android-plugin: already built (${OUT}; FORCE=1 rebuilds)"
else
    mkdir -p "${SRC_ROOT}" "${BUILD_ROOT}"
    rm -f "${STAMP}"
    prepare_sources
    f180_locked bash "${HERE}/build.sh" __locked
    install_plugin
    stamp_text > "${STAMP}"
fi
if check_plugin; then
    f180_log "qt-android-plugin: ${OUT} checked: matches the prebuilt except the fix"
else
    f180_log "qt-android-plugin: CHECK FAILED for ${OUT}"
    rm -f "${STAMP}"
    exit 1
fi
