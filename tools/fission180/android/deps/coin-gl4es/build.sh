#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: FreeCAD's 3D engine for Android arm64-v8a (API 29, NDK r26b, c++_shared),
# built exactly by W1's linking model (docs/fission180/quest-native/gl4es-proof.md section 4), into
# .fission180-cache/android/prefix/arm64-v8a:
#
#   lib/libgl4es_f180.so      gl4es at W1's pinned commit with W1's patches (+ Fission's glDrawPixels fix,
#                             gl4es-blit-textures.patch, and display-list fix, gl4es-calllist-vbo.patch):
#                             desktop OpenGL on OpenGL ES,
#                             every GL function exported only as f180_<name> (NOEGL, NO_INIT_CONSTRUCTOR,
#                             logcat), configured exactly as W1's spike APK (quest_spike/build_apk.sh)
#   lib/libGLU_f180.so        GLU (ptitSeb's Android port of Mesa GLU 9.0.0) compiled against gl4es'
#                             headers with the f180 names; its own API exported only as f180_glu<name>
#   lib/libCoin.so            Coin 4.0.9 + W1's coin-gl4es.patch, every file compiled with f180_gl_names.h;
#                             FreeType (prefix), zlib (NDK) and GLU linked directly: no run-time dlopen of
#                             FreeType, zlib, GLU, OpenAL, simage, bzip2, fontconfig, SpiderMonkey;
#                             HAVE_SOUND off, no JavaScript, no GLX/EGL glue (the app owns EGL)
#   include/f180_gl_names.h   "#define glFoo f180_glFoo" for every GL name gl4es exports (W1's
#                             make_gl_names.sh: 1,222) + "#define gluFoo f180_gluFoo" for GLU's 59 functions
#   include/gl4es/            GL/gl.h, GL/glext.h, GL/gl_mangle.h (gl4es), GL/glu.h, GL/glu_mangle.h (GLU),
#                             gl4esinit.h, gl4eshint.h. Only these: gl4es' own old EGL/GLES/KHR headers
#                             are not installed (they must never hide the NDK's)
#   include/Inventor/..., lib/cmake/Coin-4.0.9/ (Coin's config: find_package(Coin CONFIG)),
#   lib/pkgconfig/Coin.pc (relocatable), share/Coin/
#   lib/cmake/Fission180GL4ES/ find_package(Fission180GL4ES CONFIG): targets Fission180::gl4es /
#                             Fission180::GLU carrying the compile flags, fission180_use_gl4es(), the
#                             variables; Fission180GL4ES-OpenGL.cmake is an initial cache (`cmake -C`) that
#                             sets OPENGL_INCLUDE_DIR / OPENGL_gl_LIBRARY / OPENGL_glu_LIBRARY for
#                             FindOpenGL (FreeCAD's SetupOpenGL.cmake stops without GLU)
#
# The rule for every GL-calling library built after this (FreeCAD's GUI modules, pivy, Fission180XR):
#   compile every file with  -include <prefix>/include/f180_gl_names.h -idirafter <prefix>/include/gl4es
#   link libgl4es_f180.so (+ libGLU_f180.so if it calls GLU); run-time lookups only via gl4es_GetProcAddress;
#   gate: llvm-nm -D --undefined-only shows no plain gl*/glX*/glu* name.
#
# Sources (pinned; nothing is copied from W1, everything is referenced):
#   gl4es + Coin: tools/fission180/quest_spike/fetch_sources.sh (W1's pins and patches/), run only when
#     its tree is not already at the pins with the patches applied; then snapshotted (without .git) into
#     .fission180-cache/android/src/coin-gl4es/, so a later run of W1's script cannot change files
#     under this build.
#   GLU: github.com/ptitSeb/GLU at GLU_COMMIT, content checked against GLU_TREE_SHA256 (sha256 over the
#     sha256 of every file, sorted by path). Why not Mesa's GLU 9.0.3 (pixi.lock's libglu): the session's
#     network refuses archive.mesa3d.org, mesa.freedesktop.org and gitlab.freedesktop.org (proxy 403,
#     2026-12-14); ptitSeb's port is Mesa GLU 9.0.0 plus two libtess guards (sweep.c), by gl4es' author.
#     FreeCAD calls no GLU function itself (grep src: 0 calls); GLU serves Coin's NURBS nodes and its
#     optional GLU tessellator, and FreeCAD's CMake check (SetupOpenGL.cmake) and MeshGui's link line.
#
# Choices that differ from W1's spike build of Coin (all deliberate):
#   - FreeType, zlib and GLU linked (the spike had none: FREETYPE/ZLIB runtime-linking defaults, no GLU);
#     every *_RUNTIME_LINKING off. Coin only sets HAVE_GLU when `OpenGL_GLU_FOUND` is true, a variable
#     CMake 3.28's FindOpenGL never sets (it sets OPENGL_GLU_FOUND), so it is passed in.
#   - -O2 (as the FreeType build in this prefix) instead of the NDK's Release -O3: smaller code.
#   - config.h's OPENGL_SYSTEM_LIBRARY_NAME (Coin makes it from the build machine's path to the GL
#     library) is set to "libgl4es_f180.so": no build-machine path inside libCoin.so. It is only used by
#     the GLX/WGL/AGL/CGL glue, none of which exists in this build.
#   - Coin's bin/coin-config and share/Coin/conf/ are removed (a host shell tool with build-machine
#     paths; FreeCAD and pivy use the CMake config).
#   gl4es is configured exactly as the spike (same options; only -ffile-prefix-map added, which changes
#   path strings, not code), so the GL part of f180_gl_names.h equals the spike's (checked every build).
#
# Two additions so FreeCAD's GUI files, which put Qt's OpenGL classes and GL/gl.h in one file, compile
# (check_qt_headers proves both include orders with Qt 6.8.3 for Android):
#   - f180_gl_names.h first includes Qt's <QOpenGLExtraFunctions> in C++ files that can see Qt: Qt's
#     <QOpenGLFunctions>/<QOpenGLExtraFunctions> #undef 143/215 GL names, which would undo the renames
#     for the rest of the file (calls compiled to the real GLES names, or errors). Included first, their
#     #undefs run before the renames exist. F180_GL_NAMES_NO_QT turns this off.
#   - the installed GL/glext.h declares glShaderSource / PFNGLSHADERSOURCEPROC const-correct, as the
#     NDK's GLES2/gl2.h (which Qt's <qopengl.h> includes) does: gl4es' older form is a typedef conflict.
#
# Everything is built into a staging folder, checked there (the gate), and only then copied into the
# prefix; files of an earlier install (install manifest) are removed first. Unstripped libraries stay
# in .fission180-cache/android/build/coin-gl4es/unstripped.
#
# Usage: tools/fission180/android/deps/coin-gl4es/build.sh   (FORCE=1 rebuilds; JOBS=n, default 2)
#        tools/fission180/android/deps/coin-gl4es/build.sh check   (only the checks, on the installed prefix)

set -euo pipefail
export LC_ALL=C

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../common.sh
source "${HERE}/../common.sh"

SPIKE="${F180_REPO}/tools/fission180/quest_spike"
SPIKE_SRC="${F180_REPO}/.fission180-cache/quest-spike/src"
NM="${F180_LLVM}/bin/llvm-nm"
READELF="${F180_LLVM}/bin/llvm-readelf"
STRIP="${F180_LLVM}/bin/llvm-strip"

# W1's pins, read from its script (never copied), and checked against the ones this script was written
# and verified with: a change there must be reviewed here.
GL4ES_COMMIT="$(sed -n 's/^GL4ES_COMMIT=\([0-9a-f]\{40\}\).*/\1/p' "${SPIKE}/fetch_sources.sh")"
COIN_TAG="$(sed -n 's/^COIN_COMMIT=\([0-9a-f]\{40\}\).*/\1/p' "${SPIKE}/fetch_sources.sh")"
EXPECT_GL4ES_COMMIT=806c8089e60c2a266588f2580a4a3d90452c7b6d
EXPECT_COIN_TAG=7c15225c311563ca42e7f0b65b744d7267058d4e        # Coin's annotated tag v4.0.9 ...
COIN_TAG_COMMIT=87eea998ea60518ff710fd4c2a0f32dd8c9b3a4a        # ... and the commit it names ("Create ChangeLog for v4.0.9")
COIN_VERSION=4.0.9
GLU_URL=https://github.com/ptitSeb/GLU.git
GLU_COMMIT=2fed2bda2b725d2b9e32c435b48d5141cc95827f
GLU_TREE_SHA256=294dabe8bfc588c1606af6282461b05a47c1e0d2e77e8626e7441a246c9eba18
GLU_FUNCTION_COUNT=59                                            # GLAPIENTRY glu* declarations in GL/glu.h

SRC_ROOT="${F180_SRC}/coin-gl4es"
B="${F180_BUILD}/coin-gl4es"
STAGE="${B}/stage"
LOGS="${B}/logs"
STAMP="${B}/installed.stamp"
MANIFEST="${B}/installed-files.txt"
LIBS=(libgl4es_f180.so libGLU_f180.so libCoin.so)
# Libraries every Android app may need without shipping them (NDK stable APIs), as W1's check_apk.sh,
# plus the NDK's libc++_shared.so that the APK ships (one C++ runtime for Qt, PySide6 and ours).
# Build-machine paths out of __FILE__ strings (gl4es' loader warnings use it) and debug info.
PREFIX_MAP="-ffile-prefix-map=${SRC_ROOT}/= -ffile-prefix-map=${B}/= -ffile-prefix-map=${F180_PREFIX}/=prefix/ -ffile-prefix-map=${ANDROID_NDK_HOME}/=ndk/"
SYSTEM_LIBS=" libc.so libm.so libdl.so liblog.so libandroid.so libEGL.so libGLESv2.so libGLESv3.so libz.so libjnigraphics.so libvulkan.so libmediandk.so libc++_shared.so "

fail() { f180_log "coin-gl4es: $*" >&2; exit 1; }

# What the stamp records: new pins, a changed script, patch or W1 helper means a rebuild.
stamp_text() {
    echo "gl4es ${GL4ES_COMMIT} coin ${COIN_TAG_COMMIT} glu ${GLU_COMMIT} ${GLU_TREE_SHA256}"
    sha256sum "${HERE}/build.sh" "${HERE}/glu/CMakeLists.txt" "${HERE}/glu/glu_f180.map" \
        "${HERE}"/cmake/*.cmake "${HERE}/../common.sh" "${SPIKE}/fetch_sources.sh" "${SPIKE}/make_gl_names.sh" \
        "${SPIKE}"/patches/*.patch | cut -d' ' -f1
}

is_installed() {
    local f
    [ -f "${STAMP}" ] && [ "$(cat "${STAMP}")" = "$(stamp_text)" ] || return 1
    for f in lib/libgl4es_f180.so lib/libGLU_f180.so lib/libCoin.so include/f180_gl_names.h \
        include/gl4es/GL/gl.h include/gl4es/GL/glu.h include/Inventor/So.h \
        "lib/cmake/Coin-${COIN_VERSION}/coin-config.cmake" lib/cmake/Fission180GL4ES/Fission180GL4ESConfig.cmake; do
        [ -f "${F180_PREFIX}/${f}" ] || return 1
    done
}

tree_sha256() {  # DIR: sha256 over "sha256  ./path" of every file (not .git), sorted by path
    (cd "$1" && find . -type f ! -path './.git/*' -print0 | LC_ALL=C sort -z | xargs -0 sha256sum) \
        | sha256sum | cut -d' ' -f1
}

# A tree is at the pin with the patch applied: its checked-out commit (read from .git/HEAD, a detached
# HEAD) and GNU patch's dry run of the reverse patch (which only succeeds when the patch is in).
tree_ready() {  # TREE COMMIT PATCH
    [ -f "$1/.git/HEAD" ] && [ "$(cat "$1/.git/HEAD")" = "$2" ] \
        && patch -p1 -R --dry-run --force -s -d "$1" < "$3" > /dev/null 2>&1
}

# gl4es carries three patches: its names (f180_), Fission's glDrawPixels fix (pictures drew as black
# boxes on a phone, 2026-12-14) and Fission's display-list fix (a list calling another took and deleted
# the called list's buffers: VR's controllers on the Quest, 2026-12-15). All must be in.
gl4es_ready() {  # TREE
    tree_ready "$1" "${GL4ES_COMMIT}" "${SPIKE}/patches/gl4es-f180-names.patch" \
        && patch -p1 -R --dry-run --force -s -d "$1" < "${SPIKE}/patches/gl4es-blit-textures.patch" > /dev/null 2>&1 \
        && patch -p1 -R --dry-run --force -s -d "$1" < "${SPIKE}/patches/gl4es-calllist-vbo.patch" > /dev/null 2>&1
}

snapshot() {  # FROM TO: a copy without .git
    rm -rf "$2.tmp" "$2"
    mkdir -p "$2.tmp"
    tar -C "$1" --exclude=.git -cf - . | tar -C "$2.tmp" -xf -
    mv "$2.tmp" "$2"
}

# ---------------------------------------------------------------------------------------------
prepare_sources() {
    [ "${GL4ES_COMMIT}" = "${EXPECT_GL4ES_COMMIT}" ] \
        || fail "W1's gl4es pin is now ${GL4ES_COMMIT:-unreadable}, this script was checked with ${EXPECT_GL4ES_COMMIT}: review it"
    [ "${COIN_TAG}" = "${EXPECT_COIN_TAG}" ] \
        || fail "W1's Coin pin is now ${COIN_TAG:-unreadable}, this script was checked with ${EXPECT_COIN_TAG}: review it"
    mkdir -p "${SRC_ROOT}"

    if gl4es_ready "${SPIKE_SRC}/gl4es" \
        && tree_ready "${SPIKE_SRC}/coin" "${COIN_TAG_COMMIT}" "${SPIKE}/patches/coin-gl4es.patch"; then
        f180_log "coin-gl4es: W1's sources are at the pins with the patches applied (${SPIKE_SRC})"
    else
        f180_log "coin-gl4es: W1's fetch_sources.sh"
        "${SPIKE}/fetch_sources.sh"
        gl4es_ready "${SPIKE_SRC}/gl4es" \
            || fail "gl4es in ${SPIKE_SRC}/gl4es is not ${GL4ES_COMMIT} + gl4es-f180-names.patch + gl4es-blit-textures.patch + gl4es-calllist-vbo.patch"
        tree_ready "${SPIKE_SRC}/coin" "${COIN_TAG_COMMIT}" "${SPIKE}/patches/coin-gl4es.patch" \
            || fail "Coin in ${SPIKE_SRC}/coin is not ${COIN_TAG_COMMIT} + coin-gl4es.patch"
    fi
    snapshot "${SPIKE_SRC}/gl4es" "${SRC_ROOT}/gl4es"
    snapshot "${SPIKE_SRC}/coin" "${SRC_ROOT}/coin"
    # (the snapshots still carry the patches: checked again on the copies)
    patch -p1 -R --dry-run --force -s -d "${SRC_ROOT}/gl4es" < "${SPIKE}/patches/gl4es-f180-names.patch" > /dev/null \
        || fail "gl4es snapshot lacks gl4es-f180-names.patch"
    patch -p1 -R --dry-run --force -s -d "${SRC_ROOT}/gl4es" < "${SPIKE}/patches/gl4es-blit-textures.patch" > /dev/null \
        || fail "gl4es snapshot lacks gl4es-blit-textures.patch"
    patch -p1 -R --dry-run --force -s -d "${SRC_ROOT}/gl4es" < "${SPIKE}/patches/gl4es-calllist-vbo.patch" > /dev/null \
        || fail "gl4es snapshot lacks gl4es-calllist-vbo.patch"
    patch -p1 -R --dry-run --force -s -d "${SRC_ROOT}/coin" < "${SPIKE}/patches/coin-gl4es.patch" > /dev/null \
        || fail "Coin snapshot lacks coin-gl4es.patch"

    # GLU: its own clone (an untrusted tree in its own folder), the pinned commit, its content checked.
    local git_dir="${SRC_ROOT}/glu.git"
    if [ ! -d "${git_dir}/.git" ]; then
        rm -rf "${git_dir}"
        git clone -q "${GLU_URL}" "${git_dir}"
    fi
    if [ "$(cat "${git_dir}/.git/HEAD")" != "${GLU_COMMIT}" ]; then
        git -C "${git_dir}" fetch -q origin "${GLU_COMMIT}" 2>/dev/null || true
        git -C "${git_dir}" -c advice.detachedHead=false checkout -q -f "${GLU_COMMIT}"
    fi
    local got
    got="$(tree_sha256 "${git_dir}")"
    [ "${got}" = "${GLU_TREE_SHA256}" ] || fail "GLU tree sha256 ${got}, expected ${GLU_TREE_SHA256}"
    snapshot "${git_dir}" "${SRC_ROOT}/glu"
    local n
    n="$(grep -o 'GLAPIENTRY glu[A-Za-z0-9_]*' "${SRC_ROOT}/glu/include/GL/glu.h" | sort -u | wc -l)"
    [ "${n}" = "${GLU_FUNCTION_COUNT}" ] || fail "GL/glu.h declares ${n} GLU functions, expected ${GLU_FUNCTION_COUNT}"
    f180_log "coin-gl4es: sources ready in ${SRC_ROOT} (gl4es ${GL4ES_COMMIT:0:10}, Coin ${COIN_VERSION} ${COIN_TAG_COMMIT:0:10}, GLU ${GLU_COMMIT:0:10})"
}

# ---------------------------------------------------------------------------------------------
# The rename header: W1's make_gl_names.sh for gl4es' GL names, then GLU's 59 names in the same file
# (one -include for everything).
make_names_header() {
    local gl="${B}/names/f180_gl_names_gl.h" out="${STAGE}/include/f180_gl_names.h" tmp
    mkdir -p "${B}/names" "${STAGE}/include"
    "${SPIKE}/make_gl_names.sh" "${STAGE}/lib/libgl4es_f180.so" "${NM}" "${gl}"
    [ "$(tail -n 1 "${gl}")" = "#endif" ] || fail "unexpected end of ${gl}"
    tmp="${out}.tmp"
    {
        # W1's header up to its guard, then the Qt block, then W1's names, then GLU's.
        sed -n '1,/^#define F180_GL_NAMES_H$/p' "${gl}"
        cat <<'QT'
/* Qt (tools/fission180/android/deps/coin-gl4es): Qt's <QOpenGLFunctions> and <QOpenGLExtraFunctions>
   #undef 143 and 215 GL names (against GLEW), which would silently undo the renames below for the
   rest of a file: later calls would name the real OpenGL ES functions again, or not compile. So in
   C++ files that can see Qt they are included here, before the renames: their inline functions keep
   Qt's own real OpenGL ES calls (Qt's GL is outside gl4es: docs/fission180/quest-native/gl4es-proof.md
   4.5), and their include guards make every later #include of them a no-op. A call to one of
   QOpenGLFunctions' gl members after this point does not compile (the member keeps its plain name):
   on purpose, such a call would bypass gl4es. Define F180_GL_NAMES_NO_QT to leave Qt out. */
#if defined(__cplusplus) && !defined(F180_GL_NAMES_NO_QT) && defined(__has_include)
#  if __has_include(<QtGui/qopenglextrafunctions.h>)
#    include <QtGui/qopenglextrafunctions.h>
#  endif
#endif
QT
        sed -n '/^#define F180_GL_NAMES_H$/,$p' "${gl}" | sed '1d;$d'
        echo "/* GLU (libGLU_f180.so, tools/fission180/android/deps/coin-gl4es): its API under f180_ names too. */"
        grep -o 'GLAPIENTRY glu[A-Za-z0-9_]*' "${SRC_ROOT}/glu/include/GL/glu.h" | awk '{print $2}' \
            | LC_ALL=C sort -u | awk '{print "#define " $1 " f180_" $1}'
        echo "#endif"
    } > "${tmp}"
    mv "${tmp}" "${out}"
    f180_log "coin-gl4es: ${out}: $(grep -c '^#define gl[A-Z]' "${out}") GL + $(grep -c '^#define glu[A-Z]' "${out}") GLU names"
    # Same pinned source, same options as W1's spike APK: the GL part must be the spike's header.
    local spike_h="${F180_REPO}/.fission180-cache/quest-spike/build/android/f180_gl_names.h"
    if [ -f "${spike_h}" ]; then
        if cmp -s "${spike_h}" "${gl}"; then
            f180_log "coin-gl4es: GL names identical to W1's spike APK build (${spike_h})"
        else
            f180_log "coin-gl4es: NOTE the GL names differ from W1's spike APK build:"
            diff "${spike_h}" "${gl}" | head -20 || true
        fi
    fi
}

# gl4es' GL/glext.h is older than the NDK's GLES2/gl2.h, which Qt for Android's <qopengl.h> includes:
# glShaderSource's string argument is "const GLchar* *" there and "const GLchar *const*" in GLES (and in
# today's Khronos glext.h), so a file that sees both (FreeCAD's View3DInventorViewer.cpp, NaviCube.cpp,
# QuarterWidget.cpp, ... include Qt's OpenGL classes and GL/gl.h) stops on "typedef redefinition with
# different types" (PFNGLSHADERSOURCEPROC; found by check_qt_headers). The installed header gets the
# const-correct form; the added const changes no ABI (C linkage, same pointer type).
fix_glext() {
    local h="$1" n
    n="$(grep -c 'GLsizei count, const GLchar\* \*string, const GLint \*length);' "${h}" || true)"
    [ "${n}" = 2 ] || fail "${h}: expected 2 old glShaderSource declarations, found ${n}"
    sed -i 's|GLsizei count, const GLchar\* \*string, const GLint \*length);|GLsizei count, const GLchar *const*string, const GLint *length); /* FISSION180: const as GLES2/gl2.h (deps/coin-gl4es) */|' "${h}"
    n="$(grep -c 'const GLchar \*const\*string, const GLint \*length); /\* FISSION180' "${h}" || true)"
    [ "${n}" = 2 ] || fail "${h}: glShaderSource fix not applied (${n})"
}

# ---------------------------------------------------------------------------------------------
# Compiling (gl4es, GLU, Coin): under the shared build lock (one big build at a time).
build_locked() {
    export PKG_CONFIG_LIBDIR="${F180_PREFIX}/lib/pkgconfig:${F180_PREFIX}/share/pkgconfig"
    export PKG_CONFIG_PATH=""
    unset PKG_CONFIG_SYSROOT_DIR
    rm -rf "${STAGE}" "${B}/gl4es" "${B}/glu" "${B}/coin" "${B}/unstripped"
    mkdir -p "${STAGE}/lib" "${STAGE}/include/gl4es/GL" "${LOGS}" "${B}/unstripped"

    # 1. gl4es, exactly as W1's build_apk.sh. Its CMake writes the library into the source tree (lib/).
    f180_log "coin-gl4es: gl4es configure + compile (-j${F180_JOBS}); log ${LOGS}/gl4es.log"
    rm -rf "${SRC_ROOT}/gl4es/lib"
    {
        cmake -S "${SRC_ROOT}/gl4es" -B "${B}/gl4es" "${F180_CMAKE_ARGS[@]}" -DCMAKE_INSTALL_PREFIX="${B}/gl4es-unused" \
            -DCMAKE_C_FLAGS="${PREFIX_MAP}" \
            -DNOX11=ON -DNOEGL=ON -DNO_INIT_CONSTRUCTOR=ON -DF180_GL_NAMES=ON -DUSE_ANDROID_LOG=ON \
        && ninja -C "${B}/gl4es" -j"${F180_JOBS}"
    } > "${LOGS}/gl4es.log" 2>&1 || { tail -30 "${LOGS}/gl4es.log"; fail "gl4es build failed"; }
    cp "${SRC_ROOT}/gl4es/lib/libgl4es_f180.so" "${STAGE}/lib/"
    local h
    for h in GL/gl.h GL/glext.h GL/gl_mangle.h gl4esinit.h gl4eshint.h; do
        cp "${SRC_ROOT}/gl4es/include/${h}" "${STAGE}/include/gl4es/${h}"
    done
    fix_glext "${STAGE}/include/gl4es/GL/glext.h"

    # 2. The rename header (needs the built gl4es and GLU's glu.h).
    make_names_header

    # 3. GLU (glu/CMakeLists.txt) on the staged gl4es.
    f180_log "coin-gl4es: GLU configure + compile; log ${LOGS}/glu.log"
    {
        cmake -S "${HERE}/glu" -B "${B}/glu" "${F180_CMAKE_ARGS[@]}" -DCMAKE_INSTALL_PREFIX="${STAGE}" \
            -DCMAKE_C_FLAGS="${PREFIX_MAP}" -DCMAKE_CXX_FLAGS="${PREFIX_MAP}" \
            -DCMAKE_C_FLAGS_RELEASE="-O2 -DNDEBUG" -DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG" \
            -DGLU_SOURCE_DIR="${SRC_ROOT}/glu" -DF180_GL_NAMES_H="${STAGE}/include/f180_gl_names.h" \
            -DF180_GL4ES_INCLUDE="${STAGE}/include/gl4es" -DF180_GL4ES_LIBRARY="${STAGE}/lib/libgl4es_f180.so" \
        && ninja -C "${B}/glu" -j"${F180_JOBS}" install
    } > "${LOGS}/glu.log" 2>&1 || { grep -n -A6 -E "error|FAILED|undefined" "${LOGS}/glu.log" | head -40; fail "GLU build failed"; }

    # 4. Coin 4.0.9 + W1's patch, every file with the rename header, gl4es' and GLU's headers last.
    local gl_flags="-include ${STAGE}/include/f180_gl_names.h -idirafter ${STAGE}/include/gl4es -DCOIN_GL4ES ${PREFIX_MAP}"
    f180_log "coin-gl4es: Coin configure; log ${LOGS}/coin.configure.log"
    cmake -S "${SRC_ROOT}/coin" -B "${B}/coin" "${F180_CMAKE_ARGS[@]}" \
        -DCMAKE_INSTALL_PREFIX="${STAGE}" -DCMAKE_INSTALL_LIBDIR=lib \
        -DCMAKE_PREFIX_PATH="${STAGE};${F180_PREFIX}" -DCMAKE_FIND_ROOT_PATH="${STAGE};${F180_PREFIX}" \
        -DCMAKE_C_FLAGS="${gl_flags}" -DCMAKE_CXX_FLAGS="${gl_flags}" \
        -DCMAKE_C_FLAGS_RELEASE="-O2 -DNDEBUG" -DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG" \
        -DCOIN_BUILD_TESTS=OFF -DCOIN_BUILD_DOCUMENTATION=OFF -DCOIN_BUILD_EXAMPLES=OFF \
        -DCOIN_BUILD_GLX=OFF -DCOIN_BUILD_EGL=OFF \
        -DHAVE_SOUND=OFF -DCOIN_HAVE_JAVASCRIPT=OFF \
        -DFREETYPE_RUNTIME_LINKING=OFF -DZLIB_RUNTIME_LINKING=OFF -DGLU_RUNTIME_LINKING=OFF \
        -DOPENAL_RUNTIME_LINKING=OFF -DSIMAGE_RUNTIME_LINKING=OFF -DLIBBZIP2_RUNTIME_LINKING=OFF \
        -DFONTCONFIG_RUNTIME_LINKING=OFF -DSPIDERMONKEY_RUNTIME_LINKING=OFF \
        -DOpenGL_GL_PREFERENCE=LEGACY \
        -DOPENGL_INCLUDE_DIR="${STAGE}/include/gl4es" \
        -DOPENGL_gl_LIBRARY="${STAGE}/lib/libgl4es_f180.so" \
        -DOPENGL_glu_LIBRARY="${STAGE}/lib/libGLU_f180.so" \
        -DOPENGL_GLU_INCLUDE_DIR="${STAGE}/include/gl4es" \
        -DOpenGL_GLU_FOUND=TRUE \
        > "${LOGS}/coin.configure.log" 2>&1 || { tail -40 "${LOGS}/coin.configure.log"; fail "Coin configure failed"; }
    local cfg="${B}/coin/src/config.h"
    [ -f "${cfg}" ] || fail "no ${cfg}"
    sed -i 's|^#define OPENGL_SYSTEM_LIBRARY_NAME .*|#define OPENGL_SYSTEM_LIBRARY_NAME "libgl4es_f180.so" /* FISSION180: no build-machine path (deps/coin-gl4es/build.sh) */|' "${cfg}"
    check_coin_config "${cfg}"
    f180_log "coin-gl4es: Coin compile (-j${F180_JOBS}); log ${LOGS}/coin.build.log"
    ninja -C "${B}/coin" -j"${F180_JOBS}" install > "${LOGS}/coin.build.log" 2>&1 \
        || { grep -n -A6 -E "error:|FAILED|undefined" "${LOGS}/coin.build.log" | head -60; fail "Coin build failed"; }
}

# Coin's configuration: what is linked, what is not, nothing loaded at run time.
check_coin_config() {
    local cfg="$1" bad=0 d
    for d in FREETYPE_RUNTIME_LINKING ZLIB_RUNTIME_LINKING GLU_RUNTIME_LINKING OPENAL_RUNTIME_LINKING \
        SIMAGE_RUNTIME_LINKING LIBBZIP2_RUNTIME_LINKING FONTCONFIG_RUNTIME_LINKING SPIDERMONKEY_RUNTIME_LINKING \
        HAVE_SOUND HAVE_OPENAL HAVE_SUPERGLU HAVE_LIBSIMAGE HAVE_FONTCONFIG HAVE_BZIP2 HAVE_EGL HAVE_GLX; do
        if grep -Eq "^#define ${d}( |$)" "${cfg}"; then f180_log "coin-gl4es: config.h defines ${d}"; bad=1; fi
    done
    for d in HAVE_FREETYPE HAVE_ZLIB HAVE_GLU; do
        grep -Eq "^#define ${d}( |$)" "${cfg}" || { f180_log "coin-gl4es: config.h lacks ${d}"; bad=1; }
    done
    grep -q '^#define OPENGL_SYSTEM_LIBRARY_NAME "libgl4es_f180.so"' "${cfg}" \
        || { f180_log "coin-gl4es: OPENGL_SYSTEM_LIBRARY_NAME not replaced"; bad=1; }
    # Coin's public GL header must bring GLU's header (FreeCAD and pivy include it through Coin).
    grep -q '^#include <GL/glu.h>' "${B}/coin/include/Inventor/system/gl-headers.h" \
        || { f180_log "coin-gl4es: Inventor/system/gl-headers.h does not include GL/glu.h"; bad=1; }
    [ "${bad}" = 0 ] || fail "Coin is not configured as intended (${cfg})"
    # (HAVE_DYNAMIC_LINKING stays defined: Coin's cc_dl_* is then only used by SoType, which looks for a
    #  library named after an unknown node type found in a file, and by the Cg shader glue; FreeCAD and
    #  Fission use neither.)
    f180_log "coin-gl4es: Coin config.h: FreeType, zlib, GLU linked; no *_RUNTIME_LINKING, no sound/OpenAL/simage/fontconfig/bzip2/EGL/GLX"
}

# ---------------------------------------------------------------------------------------------
# Staged files: strip (keep unstripped copies), the CMake package, a relocatable Coin.pc, no host tools.
post_stage() {
    local lib
    for lib in "${LIBS[@]}"; do
        [ -f "${STAGE}/lib/${lib}" ] || fail "not built: ${lib}"
        cp -f "${STAGE}/lib/${lib}" "${B}/unstripped/${lib}"
        "${STRIP}" --strip-unneeded "${STAGE}/lib/${lib}"
    done
    rm -f "${STAGE}/bin/coin-config"
    rmdir "${STAGE}/bin" 2>/dev/null || true
    rm -rf "${STAGE}/share/Coin/conf"
    mkdir -p "${STAGE}/lib/cmake/Fission180GL4ES"
    cp "${HERE}"/cmake/Fission180GL4ESConfig.cmake "${HERE}"/cmake/Fission180GL4ESConfigVersion.cmake \
        "${HERE}"/cmake/Fission180GL4ES-OpenGL.cmake "${STAGE}/lib/cmake/Fission180GL4ES/"
    # Coin.pc: every path relative to the .pc file (as FreeType's in this prefix).
    local pc="${STAGE}/lib/pkgconfig/Coin.pc"
    [ -f "${pc}" ] || fail "no ${pc}"
    sed -i -e "s|^prefix=.*|prefix=\${pcfiledir}/../..|" -e "s|${STAGE}|\${prefix}|g" "${pc}"
}

# ---------------------------------------------------------------------------------------------
# The gate, on a folder laid out as the prefix (the stage before install, the prefix after).
#   every library: AArch64, SONAME = file name, no RUNPATH, every NEEDED an Android system library,
#   the NDK's libc++_shared.so or a library of the prefix; no plain gl*/glX*/glu* (and no egl*) import;
#   f180_ names defined only by gl4es (f180_gl*) and GLU (f180_glu*); every f180_ import defined;
#   no build-machine path inside any installed file.
check_gate() {
    local root="$1" bad=0 lib f n dyn und def plain
    f180_log "coin-gl4es: gate on ${root}"
    local gl4es_defs glu_defs
    gl4es_defs="$("${NM}" -D --defined-only "${root}/lib/libgl4es_f180.so" | awk '{print $NF}' | sort -u)"
    glu_defs="$("${NM}" -D --defined-only "${root}/lib/libGLU_f180.so" | awk '{print $NF}' | sort -u)"
    for lib in "${LIBS[@]}"; do
        f="${root}/lib/${lib}"
        f180_check_elf "${f}" > /dev/null || { bad=1; continue; }
        dyn="$("${READELF}" -d "${f}")"
        und="$("${NM}" -D --undefined-only "${f}" | awk '{print $NF}' | sort -u)"
        def="$("${NM}" -D --defined-only "${f}" | awk '{print $NF}' | sort -u)"
        grep -q "Library soname: \[${lib}\]" <<<"${dyn}" || { f180_log "  ${lib}: SONAME is not ${lib}"; bad=1; }
        if grep -Eq 'RUNPATH|RPATH' <<<"${dyn}"; then f180_log "  ${lib}: has RUNPATH/RPATH"; bad=1; fi
        for n in $(awk '/NEEDED/ {gsub(/[\[\]]/, "", $NF); print $NF}' <<<"${dyn}"); do
            if [[ "${SYSTEM_LIBS}" != *" ${n} "* ]] && [ ! -f "${root}/lib/${n}" ] && [ ! -f "${F180_PREFIX}/lib/${n}" ]; then
                f180_log "  ${lib}: NEEDED ${n} is neither an Android system library nor in the prefix"; bad=1
            fi
        done
        plain="$(grep -E '^(gl|glX|glu)[A-Z]' <<<"${und}" | tr '\n' ' ' || true)"
        [ -z "${plain}" ] || { f180_log "  ${lib}: imports plain GL names: ${plain:0:300}"; bad=1; }
        plain="$(grep -E '^egl[A-Z]' <<<"${und}" | tr '\n' ' ' || true)"
        [ -z "${plain}" ] || { f180_log "  ${lib}: imports EGL (only the app may): ${plain:0:200}"; bad=1; }
        plain="$(grep -E '^(gl|glX|glu)[A-Z]' <<<"${def}" | tr '\n' ' ' || true)"
        [ -z "${plain}" ] || { f180_log "  ${lib}: exports plain GL names: ${plain:0:300}"; bad=1; }
        case "${lib}" in
            libgl4es_f180.so) plain="$(grep -E '^f180_glu[A-Z]' <<<"${def}" | head -3 | tr '\n' ' ' || true)" ;;
            libGLU_f180.so)   plain="$(grep -E '^f180_' <<<"${def}" | grep -Ev '^f180_glu[A-Z]' | head -3 | tr '\n' ' ' || true)" ;;
            *)                plain="$(grep -E '^f180_' <<<"${def}" | head -3 | tr '\n' ' ' || true)" ;;
        esac
        [ -z "${plain}" ] || { f180_log "  ${lib}: defines f180_ names that are not its own: ${plain}"; bad=1; }
        # every f180_ import is defined by gl4es or GLU (the link used --no-undefined; checked again)
        plain="$(grep -E '^f180_' <<<"${und}" | comm -23 - <(sort -u <<<"${gl4es_defs}"$'\n'"${glu_defs}") | tr '\n' ' ' || true)"
        [ -z "${plain}" ] || { f180_log "  ${lib}: f180_ names nobody defines: ${plain:0:300}"; bad=1; }
        f180_log "  ${lib}: AArch64, SONAME ${lib}, needs $(awk '/NEEDED/ {gsub(/[\[\]]/, "", $NF); printf "%s ", $NF}' <<<"${dyn}")| imports $(grep -c '^f180_' <<<"${und}" || true) f180_ names, 0 plain GL"
    done
    # GLU exports exactly its renamed API.
    n="$(grep -cE '^f180_glu[A-Z]' <<<"${glu_defs}" || true)"
    [ "${n}" = "${GLU_FUNCTION_COUNT}" ] || { f180_log "  libGLU_f180.so exports ${n} f180_glu names, expected ${GLU_FUNCTION_COUNT}"; bad=1; }
    n="$(grep -vcE '^f180_glu[A-Z]' <<<"${glu_defs}" || true)"
    [ "${n}" = 0 ] || { f180_log "  libGLU_f180.so exports ${n} other symbols"; bad=1; }
    # Coin: FreeType, zlib, GLU and gl4es linked, nothing of them loaded by name at run time.
    dyn="$("${READELF}" -d "${root}/lib/libCoin.so")"
    for n in libfreetype.so libz.so libGLU_f180.so libgl4es_f180.so; do
        grep -q "NEEDED.*\[${n}\]" <<<"${dyn}" || { f180_log "  libCoin.so does not need ${n}"; bad=1; }
    done
    # (a symbol version is dropped: the app's FreeType names its symbols F180_FREETYPE_<version>,
    #  deps/freetype, so Coin imports FT_Init_FreeType@F180_FREETYPE_2.14.1)
    und="$("${NM}" -D --undefined-only "${root}/lib/libCoin.so" | awk '{print $NF}' | sed 's/@.*//')"
    for n in FT_Init_FreeType FT_Load_Glyph inflate gzdopen f180_gluNewTess f180_gluNewNurbsRenderer gl4es_GetProcAddress; do
        grep -qx "${n}" <<<"${und}" || { f180_log "  libCoin.so does not import ${n}"; bad=1; }
    done
    # No build-machine paths in anything installed (libraries, headers, CMake and pkg-config files).
    local hits
    hits="$(grep -rlaF -e "${F180_REPO}" -e "${ANDROID_NDK_HOME}" "${root}/lib/libgl4es_f180.so" "${root}/lib/libGLU_f180.so" \
        "${root}/lib/libCoin.so" "${root}/include/f180_gl_names.h" "${root}/include/gl4es" "${root}/include/Inventor" \
        "${root}/lib/cmake/Coin-${COIN_VERSION}" "${root}/lib/cmake/Fission180GL4ES" "${root}/lib/pkgconfig/Coin.pc" \
        "${root}/share/Coin" 2>/dev/null || true)"
    [ -z "${hits}" ] || { f180_log "  build-machine paths in: ${hits}"; bad=1; }
    [ "${bad}" = 0 ] || fail "gate FAILED on ${root}"
    f180_log "coin-gl4es: gate passed on ${root}"
}

# ---------------------------------------------------------------------------------------------
install_to_prefix() {
    local f
    if [ -f "${MANIFEST}" ]; then
        while IFS= read -r f; do
            [ -n "${f}" ] && rm -f "${F180_PREFIX}/${f}"
        done < "${MANIFEST}"
    fi
    (cd "${STAGE}" && find . -type f -o -type l | sed 's|^\./||' | LC_ALL=C sort) > "${MANIFEST}.new"
    tar -C "${STAGE}" -cf - . | tar -C "${F180_PREFIX}" -xf -
    mv "${MANIFEST}.new" "${MANIFEST}"
    f180_log "coin-gl4es: installed $(wc -l < "${MANIFEST}") files into ${F180_PREFIX} (list: ${MANIFEST})"
}

# ---------------------------------------------------------------------------------------------
# Consumers, against the installed prefix, with the NDK:
#  1. find_package(Coin CONFIG) + find_package(Fission180GL4ES CONFIG), a program using Coin, GL and GLU;
#  2. FreeCAD's own SetupOpenGL() and SetupCoin3D() macros with `cmake -C Fission180GL4ES-OpenGL.cmake`,
#     then a FreeCADGui-shaped target (its include/link lines, the flags W3 uses);
#  3. Qt 6.8.3 for Android's OpenGL classes in the same file as the GL headers (check_qt_headers).
check_consumers() {
    local t="${B}/consumers" out mode exe und
    rm -rf "${t}"; mkdir -p "${t}/src"
    cat > "${t}/src/coinlink.cpp" <<'EOF'
// Fission 180: link test for Coin + gl4es + GLU on Android (never run: no GL context here).
#include <Inventor/SoDB.h>
#include <Inventor/nodes/SoSeparator.h>
#include <Inventor/nodes/SoCube.h>
#include <Inventor/nodes/SoNurbsCurve.h>
#include <Inventor/actions/SoGLRenderAction.h>
#include <Inventor/system/gl.h>
#include <GL/glu.h>
#include <gl4esinit.h>
int main(int argc, char**)
{
    SoDB::init();
    SoSeparator* root = new SoSeparator;
    root->ref();
    root->addChild(new SoCube);
    root->addChild(new SoNurbsCurve);
    SoGLRenderAction action(SbViewportRegion(64, 64));
    if (argc > 1) {                       // (never taken by the checks; keeps the calls linked)
        action.apply(root);
        glEnable(GL_DEPTH_TEST);
        GLUtesselator* tess = gluNewTess();
        gluDeleteTess(tess);
    }
    void* p = gl4es_GetProcAddress("glEnable");
    root->unref();
    return p ? 0 : 1;
}
EOF
    cat > "${t}/src/CMakeLists.txt" <<'EOF'
cmake_minimum_required(VERSION 3.22)
project(f180_coin_gl4es_consumer CXX)
if(MODE STREQUAL "config")
    find_package(Coin CONFIG REQUIRED)
    find_package(Fission180GL4ES 1.0 CONFIG REQUIRED)
    message(STATUS "F180 Coin_DIR=${Coin_DIR}")
    message(STATUS "F180 Fission180GL4ES_DIR=${Fission180GL4ES_DIR}")
    message(STATUS "F180 Fission180GL4ES_LIBRARY=${Fission180GL4ES_LIBRARY}")
    add_executable(coinlink coinlink.cpp)
    target_link_libraries(coinlink PRIVATE Coin::Coin)
    fission180_use_gl4es(coinlink PRIVATE)
else()
    # As FreeCAD: cMake/FreeCAD_Helpers/SetupOpenGL.cmake and SetupCoin3D.cmake, src/Gui/CMakeLists.txt.
    include("${F180_FREECAD}/cMake/FreeCAD_Helpers/SetupOpenGL.cmake")
    include("${F180_FREECAD}/cMake/FreeCAD_Helpers/SetupCoin3D.cmake")
    SetupOpenGL()
    SetupCoin3D()
    message(STATUS "F180 OPENGL_GLU_FOUND=${OPENGL_GLU_FOUND}")
    message(STATUS "F180 OPENGL_INCLUDE_DIR=${OPENGL_INCLUDE_DIR}")
    message(STATUS "F180 OPENGL_gl_LIBRARY=${OPENGL_gl_LIBRARY}")
    message(STATUS "F180 OPENGL_glu_LIBRARY=${OPENGL_glu_LIBRARY}")
    message(STATUS "F180 COIN3D_INCLUDE_DIRS=${COIN3D_INCLUDE_DIRS}")
    message(STATUS "F180 COIN3D_LIB_DIRS=${COIN3D_LIB_DIRS}")
    message(STATUS "F180 COIN3D_LIBRARIES=${COIN3D_LIBRARIES}")
    message(STATUS "F180 COIN3D_VERSION=${COIN3D_VERSION}")
    add_executable(coinlink coinlink.cpp)
    target_include_directories(coinlink SYSTEM PUBLIC ${COIN3D_INCLUDE_DIRS})
    target_link_directories(coinlink PUBLIC ${COIN3D_LIB_DIRS})
    target_link_libraries(coinlink ${COIN3D_LIBRARIES} ${OPENGL_gl_LIBRARY} ${OPENGL_glu_LIBRARY})
endif()
EOF
    for mode in config freecad; do
        local extra=()
        if [ "${mode}" = freecad ]; then
            # W3's way: the initial cache, the flags for the whole build
            extra=(-C "${F180_PREFIX}/lib/cmake/Fission180GL4ES/Fission180GL4ES-OpenGL.cmake" -DF180_FREECAD="${F180_REPO}"
                   -DCMAKE_CXX_FLAGS="-include ${F180_PREFIX}/include/f180_gl_names.h -idirafter ${F180_PREFIX}/include/gl4es -DF180_GL4ES")
        fi
        out="$(cmake "${extra[@]}" -S "${t}/src" -B "${t}/build-${mode}" "${F180_CMAKE_ARGS[@]}" -DMODE="${mode}" 2>&1)" \
            || { echo "${out}" | tail -30; fail "consumer test (${mode}) failed to configure"; }
        sed -n 's/^-- F180 /    /p' <<<"${out}"
        if ! awk -v p="${F180_PREFIX}/" 'index($0, "-- F180 ") == 1 {
                v = substr($0, index($0, "=") + 1); n = split(v, a, ";")
                for (i = 1; i <= n; i++) if (substr(a[i], 1, 1) == "/" && index(a[i], p) != 1) bad = 1 }
              END { exit bad }' <<<"${out}"; then
            fail "consumer test (${mode}) found something outside the prefix"
        fi
        if [ "${mode}" = freecad ]; then
            grep -q -- "-- F180 OPENGL_GLU_FOUND=YES" <<<"${out}" || fail "FreeCAD's SetupOpenGL found no GLU"
        fi
        cmake --build "${t}/build-${mode}" -j "${F180_JOBS}" > "${t}/build-${mode}.log" 2>&1 \
            || { tail -30 "${t}/build-${mode}.log"; fail "consumer test (${mode}) failed to build"; }
        exe="${t}/build-${mode}/coinlink"
        f180_check_elf "${exe}" > /dev/null
        und="$("${NM}" -D --undefined-only "${exe}" | awk '{print $NF}')"
        if grep -Eq '^(gl|glX|glu)[A-Z]' <<<"${und}"; then
            fail "consumer test (${mode}) imports plain GL names: $(grep -E '^(gl|glX|glu)[A-Z]' <<<"${und}" | tr '\n' ' ')"
        fi
        for n in f180_glEnable f180_gluNewTess gl4es_GetProcAddress; do
            grep -qx "${n}" <<<"${und}" || fail "consumer test (${mode}) does not import ${n}"
        done
        f180_log "coin-gl4es: consumer (${mode}): built; needs $("${READELF}" -d "${exe}" | awk '/NEEDED/ {gsub(/[\[\]]/, "", $NF); printf "%s ", $NF}')| imports f180_glEnable, f180_gluNewTess, no plain GL"
    done

    check_qt_headers "${t}"
}

# 3. Qt 6.8.3 for Android's OpenGL classes and the GL headers in one file, as FreeCAD's
#    View3DInventorViewer.cpp, NaviCube.cpp, QuarterWidget.cpp, SoFCOffscreenRenderer.cpp do, in both
#    include orders, compiled with the flags W3 uses: it must compile, and the file's own GL calls must
#    stay gl4es' (glBindTexture is one of the names Qt's <QOpenGLFunctions> #undefs). The object's
#    undefined symbols are read: f180_ names only, no plain gl*.
check_qt_headers() {
    local t="$1" qt="${F180_ANDROID}/qt/6.8.3/android_arm64_v8a" qinc=() m und
    if [ ! -d "${qt}/include/QtOpenGLWidgets" ]; then
        f180_log "coin-gl4es: Qt for Android not in ${qt}: Qt + GL header check skipped"
        return 0
    fi
    for m in "" QtCore QtGui QtWidgets QtOpenGL QtOpenGLWidgets; do qinc+=(-I"${qt}/include/${m}"); done
    local gl='#include <GL/gl.h>
#include <GL/glext.h>
#include <GL/glu.h>
#include <Inventor/system/gl.h>
#include <Inventor/nodes/SoSeparator.h>'
    local qtgl='#include <QOpenGLWidget>
#include <QOpenGLFramebufferObject>
#include <QOpenGLFunctions>
#include <QOpenGLExtraFunctions>
#include <QOpenGLContext>'
    local body='int f180_probe(QOpenGLContext* c, unsigned int tex)
{
    glClear(GL_COLOR_BUFFER_BIT);
    glBindTexture(GL_TEXTURE_2D, tex);
    glBegin(GL_LINES); glVertex3f(0, 0, 0); glEnd();
    GLUtesselator* tess = gluNewTess(); gluDeleteTess(tess);
    return c->functions()->hasOpenGLFeature(QOpenGLFunctions::Framebuffers) ? 1 : 0;  // as StartupProcess.cpp
}'
    printf '%s\n%s\n%s\n' "${gl}" "${qtgl}" "${body}" > "${t}/src/gl_then_qt.cpp"
    printf '%s\n%s\n%s\n' "${qtgl}" "${gl}" "${body}" > "${t}/src/qt_then_gl.cpp"
    for m in gl_then_qt qt_then_gl; do
        "${CXX_ANDROID}" -std=c++17 -fPIC -c -o "${t}/${m}.o" \
            -include "${F180_PREFIX}/include/f180_gl_names.h" -idirafter "${F180_PREFIX}/include/gl4es" -DF180_GL4ES \
            -DQT_NO_KEYWORDS -I"${F180_PREFIX}/include" "${qinc[@]}" "${t}/src/${m}.cpp" > "${t}/${m}.log" 2>&1 \
            || { grep -m5 'error:' "${t}/${m}.log" | sed "s|${F180_ANDROID}/||g"; fail "Qt + GL headers (${m//_/ }) do not compile (${t}/${m}.log)"; }
        und="$("${NM}" --undefined-only "${t}/${m}.o" | awk '{print $NF}')"
        if grep -Eq '^(gl|glX|glu)[A-Z]' <<<"${und}"; then
            fail "Qt + GL headers (${m//_/ }): plain GL calls: $(grep -E '^(gl|glX|glu)[A-Z]' <<<"${und}" | tr '\n' ' ')"
        fi
        for n in f180_glClear f180_glBindTexture f180_glBegin f180_gluNewTess; do
            grep -qx "${n}" <<<"${und}" || fail "Qt + GL headers (${m//_/ }): no ${n} call"
        done
        f180_log "coin-gl4es: Qt 6.8.3 OpenGL classes + GL headers (${m//_/ }): compile ($(grep -c 'warning:' "${t}/${m}.log" || true) warnings); calls are f180_glClear, f180_glBindTexture, f180_glBegin, f180_gluNewTess, no plain GL"
    done
}

report_sizes() {
    f180_log "coin-gl4es: sizes (installed, stripped / unstripped in ${B}/unstripped)"
    local lib
    for lib in "${LIBS[@]}"; do
        printf '    %-22s %10s bytes  (unstripped %s)\n' "${lib}" "$(stat -c %s "${F180_PREFIX}/lib/${lib}")" \
            "$(stat -c %s "${B}/unstripped/${lib}" 2>/dev/null || echo '?')"
    done
    printf '    %-22s %10s bytes\n' "include/Inventor" "$(du -sb "${F180_PREFIX}/include/Inventor" | cut -f1)"
    printf '    %-22s %10s bytes\n' "include/gl4es" "$(du -sb "${F180_PREFIX}/include/gl4es" | cut -f1)"
    printf '    %-22s %10s bytes\n' "share/Coin" "$(du -sb "${F180_PREFIX}/share/Coin" | cut -f1)"
}

# ---------------------------------------------------------------------------------------------
case "${1:-}" in
    __locked) build_locked; exit 0 ;;
    check) check_gate "${F180_PREFIX}"; check_consumers; report_sizes; exit 0 ;;
    "") ;;
    *) fail "usage: $0 [check]" ;;
esac

if [ "${FORCE:-0}" != "1" ] && is_installed; then
    f180_log "coin-gl4es: already installed in ${F180_PREFIX} (FORCE=1 rebuilds; '$0 check' re-checks)"
    exit 0
fi

f180_log "coin-gl4es: building gl4es + GLU + Coin ${COIN_VERSION} for ${F180_ABI}, API ${F180_API}"
if [ ! -f "${F180_PREFIX}/lib/libfreetype.so" ] || [ ! -f "${F180_PREFIX}/include/freetype2/ft2build.h" ]; then
    f180_log "coin-gl4es: FreeType is not in the prefix yet: deps/freetype/build.sh"
    "${HERE}/../freetype/build.sh"
fi
rm -f "${STAMP}"
prepare_sources
f180_locked bash "${HERE}/build.sh" __locked
post_stage
check_gate "${STAGE}"
install_to_prefix
check_gate "${F180_PREFIX}"
check_consumers
report_sizes
stamp_text > "${STAMP}"
f180_log "coin-gl4es: done"
