#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 Quest spike (W1): the Linux builds for the graphics proof and the Monado check.
#   tools/fission180/quest_spike/build_linux.sh
# Builds into .fission180-cache/quest-spike/build/linux:
#   gl4es/      gl4es exactly as on the Quest (NOEGL, NOX11, NO_INIT_CONSTRUCTOR, F180_GL_NAMES) ->
#               libgl4es_f180.so, and f180_gl_names.h generated from what it exports
#   coin-gl4es/ Coin 4.0.9 + patch, compiled with f180_gl_names.h, linked to gl4es (no GLX, no EGL glue)
#   coin-desktop/ the same Coin on the desktop's own OpenGL (Mesa through glvnd, EGL glue): the reference
#   spike/      render_check (both variants) and the spike app for Monado
# Needs (Ubuntu 24.04): cmake ninja g++ libegl-dev libgles-dev libopengl-dev libpng-dev.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../../.." && pwd)"
CACHE="${REPO}/.fission180-cache/quest-spike"
OUT="${CACHE}/build/linux"
JOBS="${JOBS:-2}"
LOCK="${REPO}/.fission180-cache/android/build.lock"
mkdir -p "${OUT}" "$(dirname "${LOCK}")"
"${HERE}/fetch_sources.sh"

echo "[Fission 180] gl4es (Linux)"
rm -rf "${OUT}/gl4es" && mkdir -p "${OUT}/gl4es"
cp -r "${CACHE}/src/gl4es" "${OUT}/gl4es/src"   # (gl4es writes its libraries into its source folder)
cmake -S "${OUT}/gl4es/src" -B "${OUT}/gl4es/b" -G Ninja -DCMAKE_BUILD_TYPE=Release \
    -DNOX11=ON -DNOEGL=ON -DNO_INIT_CONSTRUCTOR=ON -DDEFAULT_ES=2 -DF180_GL_NAMES=ON > "${OUT}/gl4es.cmake.log"
flock "${LOCK}" ninja -C "${OUT}/gl4es/b" -j"${JOBS}" > "${OUT}/gl4es.build.log"
GL4ES_LIB="${OUT}/gl4es/src/lib/libgl4es_f180.so"
"${HERE}/make_gl_names.sh" "${GL4ES_LIB}" nm "${OUT}/f180_gl_names.h"

coin() {  # coin VARIANT CMAKE_ARGS...
    local variant="$1"; shift
    echo "[Fission 180] Coin (${variant})"
    cmake -S "${CACHE}/src/coin" -B "${OUT}/coin-${variant}" -G Ninja -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX="${OUT}/prefix-${variant}" -DCOIN_BUILD_TESTS=OFF -DCOIN_BUILD_DOCUMENTATION=OFF \
        -DCOIN_BUILD_GLX=OFF -DUSE_SUPERGLU=ON -DHAVE_SOUND=OFF -DCOIN_HAVE_JAVASCRIPT=OFF \
        "$@" > "${OUT}/coin-${variant}.cmake.log"
    flock "${LOCK}" ninja -C "${OUT}/coin-${variant}" -j"${JOBS}" install > "${OUT}/coin-${variant}.build.log"
}
# (GLU_RUNTIME_LINKING off: Coin must never load a system GLU, whose GL calls would bypass gl4es)
coin gl4es -DCOIN_BUILD_EGL=OFF -DGLU_RUNTIME_LINKING=OFF -DOpenGL_GL_PREFERENCE=LEGACY \
    -DOPENGL_INCLUDE_DIR="${OUT}/gl4es/src/include" -DOPENGL_gl_LIBRARY="${GL4ES_LIB}" \
    -DCMAKE_C_FLAGS="-include ${OUT}/f180_gl_names.h -DCOIN_GL4ES" \
    -DCMAKE_CXX_FLAGS="-include ${OUT}/f180_gl_names.h -DCOIN_GL4ES"
coin desktop -DCOIN_BUILD_EGL=ON -DOpenGL_GL_PREFERENCE=GLVND

echo "[Fission 180] the spike (Linux)"
cmake -S "${HERE}" -B "${OUT}/spike" -G Ninja -DCMAKE_BUILD_TYPE=Release \
    -DF180_SPIKE_PLATFORM=linux -DF180_GL4ES_DIR="${OUT}/gl4es/src" -DF180_GL_NAMES_H="${OUT}/f180_gl_names.h" \
    -DF180_COIN_GL4ES="${OUT}/prefix-gl4es" -DF180_COIN_DESKTOP="${OUT}/prefix-desktop" \
    -DF180_OPENXR_SDK="${REPO}/src/3rdParty/OpenXR-SDK" > "${OUT}/spike.cmake.log"
ninja -C "${OUT}/spike" -j"${JOBS}" > "${OUT}/spike.build.log"
echo "[Fission 180] Linux builds ready in ${OUT}"
