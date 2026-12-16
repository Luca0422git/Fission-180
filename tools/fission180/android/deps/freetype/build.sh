#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: builds FreeType 2.14.1 for Android arm64-v8a (shared libfreetype.so,
# headers, CMake config, pkg-config file) into .fission180-cache/android/prefix/arm64-v8a.
# Why: FreeCAD's Part module turns text into outlines with it (FT2FC.cpp: ShapeString,
# Part.makeWireString, Fission's text tools) and OpenCASCADE's TKService draws its labels with it.
#
# Version: 2.14.1, what pixi.lock builds FreeCAD 1.1.4 / Fission with today
# (conda-forge freetype-2.14.1-ha770c72_0); same source tarball (same sha256 as that package's recipe).
# Configuration, and why it is safe:
#   - shared library, unversioned SONAME libfreetype.so (Android packages only lib*.so);
#   - zlib: the NDK's system libz.so (always present on Android; WOFF and .gz fonts);
#   - no HarfBuzz, Brotli or bzip2: conda-forge's build has none of them either;
#   - no libpng (conda-forge has it): PNG is only for colour emoji bitmaps (sbix/CBDT). FreeCAD asks
#     for outlines (FT_LOAD_NO_BITMAP), OCCT 7.8.1's Font_FTFont accepts only gray/mono bitmaps,
#     Coin renders gray (ft_render_mode_normal);
#   - font drivers trimmed (ftmodule.patch): kept TrueType, Type 1, CFF/OpenType, SFNT, auto-hinter,
#     PostScript hinter, gray and mono rasterizers: every format FreeCAD's ShapeString (.ttf .otf .ttc
#     .pfb), Fission's fonts.py (.ttf .otf .ttc), OCCT (.ttf .otf .ttc .pfa .pfb) and Qt on Android
#     (.ttf .otf .ttc) open. Also kept: the OT-SVG renderer, because base/ftobjs.c dereferences the
#     "ot-svg" module without a check (FT_LOAD_COLOR on an OT-SVG font crashed without it).
#     Dropped: CID-keyed Type 1, PFR, Type 42, Windows FNT, PCF, BDF (bitmap or obsolete formats) and
#     the two SDF renderers (nothing asks for FT_RENDER_MODE_SDF; asking gives an error, no crash).
#     The kept modules keep their order, so the formats in use load exactly as before (checked on
#     the build machine: identical outlines, kerning and bitmaps for 132 TTF/OTF/TTC/PFB fonts);
#   - -O2, -ffunction-sections -fdata-sections with --gc-sections (drops the unregistered drivers'
#     code), hidden visibility except the public FT_* API (FreeType's own CMake default);
#   - every exported symbol carries the version F180_FREETYPE_2.14.1 (f180_freetype.map, a linker
#     version script). Why: Qt's libQt6Gui_arm64-v8a.so carries its own FreeType and exports its FT_*
#     functions (as FT_...@@Qt_6). Android's linker binds an UNversioned reference to the first
#     library in the load order that defines the name, so Coin, OCCT or FreeCAD's Part could call
#     some FreeType functions in Qt's copy and others in ours (a face made by one, used by the other).
#     A reference to a versioned symbol only binds to a definition of that version
#     (bionic linker.cpp check_symbol_version), so every library linked against this one calls this
#     one, whatever the load order. The users (Coin: deps/coin-gl4es, OCCT's TKService: deps/occt,
#     FreeCAD's Part) must be linked after this library is installed: their FT_ references then show
#     the version (llvm-readelf --dyn-syms / -V); tools/fission180/android/app/check_apk.sh refuses an
#     APK with an unversioned FT_ reference outside Qt;
#   - installed library stripped; the unstripped copy stays in build/freetype/unstripped;
#   - installed through a stage folder: a file in the prefix is replaced (atomic rename) only when its
#     content changed, so a build linking against the prefix at the same time never reads a half-written
#     file, and unchanged headers keep their time stamps (no needless recompiles of their users).
#
# Usage: tools/fission180/android/deps/freetype/build.sh   (FORCE=1 rebuilds; JOBS=n, default 2)

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../common.sh
source "${HERE}/../common.sh"

FT_VERSION="2.14.1"
FT_URL="https://downloads.sourceforge.net/project/freetype/freetype2/${FT_VERSION}/freetype-${FT_VERSION}.tar.gz"
FT_SHA256="174d9e53402e1bf9ec7277e22ec199ba3e55a6be2c0740cb18c0ee9850fc8c34"
# sha256 of the untouched include/freetype/config/ftmodule.h the patch expects.
FT_MODULE_H_SHA256="61c76e01106e7b7c80f39f8d6fd479b5323b54d757c9a2cb66d07064ef616649"

SRC_ROOT="${F180_SRC}/freetype"
TARBALL="${SRC_ROOT}/freetype-${FT_VERSION}.tar.gz"
SRC_DIR="${SRC_ROOT}/freetype-${FT_VERSION}"
BUILD_ROOT="${F180_BUILD}/freetype"
BUILD_DIR="${BUILD_ROOT}/cmake"
STAGE="${BUILD_ROOT}/stage"
STAMP="${BUILD_ROOT}/installed.stamp"
FT_VERSION_NODE="F180_FREETYPE_${FT_VERSION}"
LIB="${F180_PREFIX}/lib/libfreetype.so"

# What the stamp records: a new version, script or patch means a rebuild.
stamp_text() {
    echo "freetype ${FT_VERSION}"
    sha256sum "${HERE}/build.sh" "${HERE}/ftmodule.patch" "${HERE}/f180_freetype.map" "${HERE}/../common.sh" | cut -d' ' -f1
}

is_installed() {
    [ -f "${STAMP}" ] && [ "$(cat "${STAMP}")" = "$(stamp_text)" ] \
        && [ -f "${LIB}" ] \
        && [ -f "${F180_PREFIX}/include/freetype2/ft2build.h" ] \
        && [ -f "${F180_PREFIX}/lib/cmake/freetype/freetype-config.cmake" ] \
        && [ -f "${F180_PREFIX}/lib/pkgconfig/freetype2.pc" ]
}

# ---------------------------------------------------------------------------------------------
# Sources: pinned tarball, extracted into its own new folder, then the module list patched.
prepare_sources() {
    f180_fetch "${FT_URL}" "${TARBALL}" "${FT_SHA256}"
    rm -rf "${SRC_DIR}" "${SRC_ROOT}/extract"
    mkdir "${SRC_ROOT}/extract"
    tar --no-same-owner -xzf "${TARBALL}" -C "${SRC_ROOT}/extract"
    [ -d "${SRC_ROOT}/extract/freetype-${FT_VERSION}" ] || { f180_log "freetype: unexpected tarball layout"; return 1; }
    mv "${SRC_ROOT}/extract/freetype-${FT_VERSION}" "${SRC_DIR}"
    rmdir "${SRC_ROOT}/extract"
    local got
    got="$(sha256sum "${SRC_DIR}/include/freetype/config/ftmodule.h" | cut -d' ' -f1)"
    [ "${got}" = "${FT_MODULE_H_SHA256}" ] || { f180_log "freetype: ftmodule.h is not the one the patch expects (${got})"; return 1; }
    patch -d "${SRC_DIR}" -p1 --forward --quiet < "${HERE}/ftmodule.patch"
    f180_log "freetype: sources ready in ${SRC_DIR} (module list trimmed)"
}

# ---------------------------------------------------------------------------------------------
# Configure, compile, install: runs under the shared build lock (one big build at a time).
build_locked() {
    # pkg-config must never see the build machine's own .pc files.
    export PKG_CONFIG_LIBDIR="${F180_PREFIX}/lib/pkgconfig:${F180_PREFIX}/share/pkgconfig"
    export PKG_CONFIG_PATH=""
    unset PKG_CONFIG_SYSROOT_DIR

    rm -rf "${BUILD_DIR}"
    f180_log "freetype: configure"
    cmake -S "${SRC_DIR}" -B "${BUILD_DIR}" "${F180_CMAKE_ARGS[@]}" \
        -DCMAKE_INSTALL_LIBDIR=lib \
        -DCMAKE_C_FLAGS_RELEASE="-O2 -DNDEBUG" \
        -DCMAKE_SHARED_LINKER_FLAGS="-Wl,--version-script=${HERE}/f180_freetype.map" \
        -DCMAKE_FIND_USE_PACKAGE_REGISTRY=OFF \
        -DBUILD_SHARED_LIBS=ON \
        -DFT_DISABLE_ZLIB=OFF -DFT_REQUIRE_ZLIB=ON \
        -DFT_DISABLE_BZIP2=ON \
        -DFT_DISABLE_PNG=ON \
        -DFT_DISABLE_HARFBUZZ=ON \
        -DFT_DISABLE_BROTLI=ON \
        -DFT_ENABLE_ERROR_STRINGS=OFF

    f180_log "freetype: compile (-j${F180_JOBS})"
    cmake --build "${BUILD_DIR}" -j "${F180_JOBS}"

    f180_log "freetype: install into the stage ${STAGE}"
    rm -rf "${STAGE}"
    cmake --install "${BUILD_DIR}" --prefix "${STAGE}"
}

# ---------------------------------------------------------------------------------------------
# After install: strip, keep the unstripped copy, make the .pc file relocatable and usable.
post_install() {
    mkdir -p "${BUILD_ROOT}/unstripped"
    cp -f "${BUILD_DIR}/libfreetype.so" "${BUILD_ROOT}/unstripped/libfreetype.so"
    "${F180_LLVM}/bin/llvm-strip" --strip-unneeded "${STAGE}/lib/libfreetype.so"
    # (the stage holds what the prefix gets, paths relative to it)
    (cd "${STAGE}" && find . -type f | sed 's|^\./||' | LC_ALL=C sort) > "${BUILD_ROOT}/install_manifest.txt"

    # freetype2.pc: the NDK has libz.so but no zlib.pc, so "Requires.private: zlib" would make
    # every `pkg-config freetype2` query fail; conda-forge deletes that line too. -lz goes to
    # Libs.private instead. prefix= becomes relative to the .pc file so the prefix can move.
    local pc="${STAGE}/lib/pkgconfig/freetype2.pc"
    sed -i \
        -e 's|^prefix=.*|prefix=${pcfiledir}/../..|' \
        -e '/^Requires\.private:/d' \
        -e 's|^Libs\.private:[[:space:]]*$|Libs.private: -lz|' \
        "${pc}"
    grep -q '^Libs\.private: .*-lz' "${pc}" || sed -i 's|^\(Libs\.private:.*\)$|\1 -lz|' "${pc}"
    # FreeType's CMake config names the stage: point it at the prefix it is installed into.
    { grep -rl "${STAGE}" "${STAGE}/lib/cmake" 2>/dev/null || true; } | xargs -r sed -i "s|${STAGE}|${F180_PREFIX}|g"

    # Stage -> prefix: only changed files, each by an atomic rename (see the header).
    local rel n=0
    while IFS= read -r rel; do
        if ! cmp -s "${STAGE}/${rel}" "${F180_PREFIX}/${rel}"; then
            mkdir -p "$(dirname "${F180_PREFIX}/${rel}")"
            cp -p "${STAGE}/${rel}" "${F180_PREFIX}/${rel}.f180new"
            mv -f "${F180_PREFIX}/${rel}.f180new" "${F180_PREFIX}/${rel}"
            n=$((n + 1))
        fi
    done < "${BUILD_ROOT}/install_manifest.txt"
    f180_log "freetype: ${n} of $(wc -l < "${BUILD_ROOT}/install_manifest.txt") files changed in ${F180_PREFIX}"
}

# ---------------------------------------------------------------------------------------------
# Checks: architecture, NEEDED, RUNPATH, SONAME, host paths, and a link test with the NDK.
check_install() {
    local readelf="${F180_LLVM}/bin/llvm-readelf" bad=0 n dyn
    f180_log "freetype: checking ${LIB}"
    f180_check_elf "${LIB}"
    # Read the dynamic section once (no `cmd | grep -q` under pipefail: an early exit could hide a hit).
    dyn="$("${readelf}" -d "${LIB}")"

    local allowed=" libc.so libm.so libdl.so liblog.so libandroid.so libz.so libEGL.so libGLESv2.so libGLESv3.so libc++_shared.so "
    for n in $(awk '/NEEDED/ {gsub(/[\[\]]/, "", $NF); print $NF}' <<<"${dyn}"); do
        if [[ "${allowed}" != *" ${n} "* ]] && [ ! -f "${F180_PREFIX}/lib/${n}" ]; then
            f180_log "freetype: NEEDED ${n} is neither an Android system library nor in the prefix"; bad=1
        fi
    done
    if grep -Eq 'RUNPATH|RPATH' <<<"${dyn}"; then
        f180_log "freetype: has RUNPATH/RPATH: $(grep -E 'RUNPATH|RPATH' <<<"${dyn}")"; bad=1
    fi
    grep -q 'SONAME.*\[libfreetype\.so\]' <<<"${dyn}" \
        || { f180_log "freetype: SONAME is not libfreetype.so"; bad=1; }
    # Every exported symbol carries our version (f180_freetype.map), none is unversioned.
    local syms
    syms="$("${F180_LLVM}/bin/llvm-readelf" --dyn-syms --wide "${LIB}" | awk '$5 == "GLOBAL" && $7 != "UND" {print $8}')"
    local total versioned
    total="$(grep -c . <<<"${syms}" || true)"
    versioned="$(grep -c "@@${FT_VERSION_NODE}\$" <<<"${syms}" || true)"
    if [ "${total}" = 0 ] || [ "${total}" != "${versioned}" ]; then
        f180_log "freetype: ${versioned} of ${total} exported symbols carry the version ${FT_VERSION_NODE}"; bad=1
    else
        f180_log "freetype: all ${total} exported symbols carry the version ${FT_VERSION_NODE} (e.g. $(grep -m1 '^FT_Init_FreeType@' <<<"${syms}"))"
    fi
    # No build-machine paths in the library or in what consumers read (.pc, CMake config).
    if grep -a -q -e "${F180_REPO}" -e "/usr/lib" "${LIB}"; then
        f180_log "freetype: host path inside ${LIB}"; bad=1
    fi
    if grep -l -e "${F180_REPO}" -e "${ANDROID_NDK_HOME}" \
        "${F180_PREFIX}/lib/pkgconfig/freetype2.pc" "${F180_PREFIX}"/lib/cmake/freetype/*.cmake; then
        f180_log "freetype: host path in the files above"; bad=1
    fi
    [ "${bad}" = 0 ] || return 1

    # Link test 1: plain C, NDK clang, installed headers and library; the calls FreeCAD (FT2FC.cpp),
    # OCCT (Font_FTFont) and Coin (fonts/freetype.cpp) make.
    local t="${BUILD_ROOT}/linktest"
    rm -rf "${t}"; mkdir -p "${t}"
    cat > "${t}/ftlink.c" <<'EOF'
#include <stdio.h>
#include <ft2build.h>
#include FT_FREETYPE_H
#include FT_OUTLINE_H
#include FT_GLYPH_H
static int move_to(const FT_Vector* p, void* u) { (void)p; ++*(int*)u; return 0; }
static int line_to(const FT_Vector* p, void* u) { (void)p; ++*(int*)u; return 0; }
static int conic_to(const FT_Vector* c, const FT_Vector* p, void* u) { (void)c; (void)p; ++*(int*)u; return 0; }
static int cubic_to(const FT_Vector* a, const FT_Vector* b, const FT_Vector* p, void* u) { (void)a; (void)b; (void)p; ++*(int*)u; return 0; }
int main(int argc, char** argv) {
    FT_Library lib; FT_Face face; FT_Int ma, mi, pa; FT_Vector k; FT_Glyph g; int n = 0;
    FT_Outline_Funcs f = { move_to, line_to, conic_to, cubic_to, 0, 0 };
    if (FT_Init_FreeType(&lib)) return 1;
    FT_Library_Version(lib, &ma, &mi, &pa);
    printf("FreeType %d.%d.%d\n", ma, mi, pa);
    if (argc > 1 && !FT_New_Face(lib, argv[1], 0, &face)) {
        FT_Set_Char_Size(face, 0, 48 * 64, 300, 300);
        if (!FT_Load_Char(face, 'A', FT_LOAD_DEFAULT | FT_LOAD_NO_BITMAP)) {
            FT_Outline_Decompose(&face->glyph->outline, &f, &n);
            FT_Get_Kerning(face, 1, 2, FT_KERNING_DEFAULT, &k);
            if (!FT_Get_Glyph(face->glyph, &g)) { FT_Glyph_To_Bitmap(&g, FT_RENDER_MODE_NORMAL, 0, 1); FT_Done_Glyph(g); }
        }
        FT_Done_Face(face);
    }
    printf("segments %d\n", n);
    return FT_Done_FreeType(lib);
}
EOF
    "${CC_ANDROID}" -O2 -I"${F180_PREFIX}/include/freetype2" "${t}/ftlink.c" \
        -L"${F180_PREFIX}/lib" -lfreetype -o "${t}/ftlink"
    f180_log "freetype: link test program ${t}/ftlink"
    f180_check_elf "${t}/ftlink"
    grep -q 'NEEDED.*\[libfreetype\.so\]' <<<"$("${readelf}" -d "${t}/ftlink")" \
        || { f180_log "freetype: link test does not need libfreetype.so"; return 1; }
    # A program linked against it records the version for its FreeType calls.
    grep -q "FT_Init_FreeType@${FT_VERSION_NODE}" <<<"$("${readelf}" --dyn-syms --wide "${t}/ftlink")" \
        || { f180_log "freetype: the link test's FT_Init_FreeType reference has no ${FT_VERSION_NODE} version"; return 1; }

    # Link test 2: C++ (c++_shared) through CMake, the way FreeCAD and OCCT find FreeType
    # (find_package(Freetype): FREETYPE_INCLUDE_DIR_ft2build, ..._freetype2, FREETYPE_LIBRARY_RELEASE)
    # and through the installed config (find_package(freetype CONFIG)).
    mkdir -p "${t}/cmake"
    cp "${t}/ftlink.c" "${t}/cmake/ftlink.cpp"
    cat > "${t}/cmake/CMakeLists.txt" <<'EOF'
cmake_minimum_required(VERSION 3.16)
project(f180_freetype_linktest CXX)
if(MODE STREQUAL "config")
  find_package(freetype 2.14.1 CONFIG REQUIRED)
  message(STATUS "F180 freetype_DIR=${freetype_DIR}")
  message(STATUS "F180 freetype_VERSION=${freetype_VERSION}")
else()
  find_package(Freetype 2.14.1 REQUIRED)
  message(STATUS "F180 FREETYPE_INCLUDE_DIR_ft2build=${FREETYPE_INCLUDE_DIR_ft2build}")
  message(STATUS "F180 FREETYPE_INCLUDE_DIR_freetype2=${FREETYPE_INCLUDE_DIR_freetype2}")
  message(STATUS "F180 FREETYPE_LIBRARY_RELEASE=${FREETYPE_LIBRARY_RELEASE}")
  message(STATUS "F180 FREETYPE_VERSION_STRING=${FREETYPE_VERSION_STRING}")
endif()
add_executable(ftlink ftlink.cpp)
target_link_libraries(ftlink PRIVATE Freetype::Freetype)
EOF
    local mode out
    for mode in module config; do
        out="$(cmake -S "${t}/cmake" -B "${t}/cmake/build-${mode}" "${F180_CMAKE_ARGS[@]}" -DMODE="${mode}" 2>&1)" \
            || { echo "${out}"; f180_log "freetype: CMake ${mode} test failed to configure"; return 1; }
        sed -n 's/^-- F180 /    /p' <<<"${out}"
        # Every path CMake found (value starting with /) must be inside the prefix.
        if ! awk -v p="${F180_PREFIX}/" 'index($0, "-- F180 ") == 1 {
                v = substr($0, index($0, "=") + 1)
                if (substr(v, 1, 1) == "/" && index(v, p) != 1) bad = 1 }
              END { exit bad }' <<<"${out}"; then
            f180_log "freetype: CMake ${mode} test found FreeType outside the prefix"; return 1
        fi
        cmake --build "${t}/cmake/build-${mode}" -j "${F180_JOBS}" >/dev/null
        grep -q 'NEEDED.*\[libfreetype\.so\]' <<<"$("${readelf}" -d "${t}/cmake/build-${mode}/ftlink")" \
            || { f180_log "freetype: CMake ${mode} test does not need libfreetype.so"; return 1; }
    done
    f180_log "freetype: link tests passed (C, C++ via find_package(Freetype) and freetype CONFIG)"
}

report_sizes() {
    f180_log "freetype: sizes"
    printf '    %-40s %9s bytes\n' "libfreetype.so (installed, stripped)" "$(stat -c %s "${LIB}")"
    printf '    %-40s %9s bytes\n' "libfreetype.so (unstripped, build dir)" "$(stat -c %s "${BUILD_ROOT}/unstripped/libfreetype.so")"
    printf '    %-40s %9s bytes\n' "headers (include/freetype2)" "$(du -sb "${F180_PREFIX}/include/freetype2" | cut -f1)"
    "${F180_LLVM}/bin/llvm-size" -A "${LIB}" | awk '$1==".text"||$1==".rodata"||$1==".data.rel.ro"||$1==".dynsym" {printf "    %-40s %9s bytes\n", $1, $2}'
}

# ---------------------------------------------------------------------------------------------
if [ "${1:-}" = "__locked" ]; then
    build_locked
    exit 0
fi

if [ "${FORCE:-0}" != "1" ] && is_installed; then
    f180_log "freetype ${FT_VERSION}: already installed in ${F180_PREFIX} (FORCE=1 rebuilds)"
    exit 0
fi

f180_log "freetype ${FT_VERSION}: building for ${F180_ABI}, API ${F180_API}"
rm -f "${STAMP}"
prepare_sources
f180_locked bash "${HERE}/build.sh" __locked
post_install
check_install
report_sizes
stamp_text > "${STAMP}"
f180_log "freetype ${FT_VERSION}: done"
