#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 Quest spike (W1): the pinned sources the graphics proof builds.
#   tools/fission180/quest_spike/fetch_sources.sh      -> .fission180-cache/quest-spike/src/{gl4es,coin}
# gl4es (MIT): desktop OpenGL 1.x/2.x on OpenGL ES. Coin 4.0.9 (BSD-3): FreeCAD's 3D engine,
# patched (patches/coin-gl4es.patch) so the GL functions it looks up at run time come from gl4es.
# gl4es is patched (patches/gl4es-f180-names.patch) to export f180_<name> in libgl4es_f180.so,
# (patches/gl4es-blit-textures.patch) so glDrawPixels pictures draw (they were black boxes), and
# (patches/gl4es-calllist-vbo.patch) so a display list calling another keeps its hands off the
# called list's buffers (VR's controllers drew as stray polygons, then without housings).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../../.." && pwd)"
SRC="${REPO}/.fission180-cache/quest-spike/src"
GL4ES_COMMIT=806c8089e60c2a266588f2580a4a3d90452c7b6d
COIN_COMMIT=7c15225c311563ca42e7f0b65b744d7267058d4e   # tag v4.0.9
mkdir -p "${SRC}"

get() {  # get NAME URL COMMIT
    local name="$1" url="$2" commit="$3"
    if [ ! -d "${SRC}/${name}/.git" ]; then
        git clone -q "${url}" "${SRC}/${name}"
    fi
    if [ "$(git -C "${SRC}/${name}" rev-parse HEAD)" != "${commit}" ]; then
        git -C "${SRC}/${name}" fetch -q origin "${commit}" 2>/dev/null || true
        git -C "${SRC}/${name}" checkout -q -f "${commit}"
        git -C "${SRC}/${name}" clean -qfdx
    fi
}
get gl4es https://github.com/ptitSeb/gl4es.git "${GL4ES_COMMIT}"
get coin https://github.com/coin3d/coin.git "${COIN_COMMIT}"
# The patches, applied to a clean checkout each time (idempotent).
git -C "${SRC}/gl4es" checkout -q -f "${GL4ES_COMMIT}"
git -C "${SRC}/gl4es" apply "${HERE}/patches/gl4es-f180-names.patch"
# (Fission's fix, 2026-12-14: glDrawPixels pictures drew as black boxes: the blitted texture's filter
#  never reached the GPU, and the picture was never blended; patches/gl4es-blit-textures.patch)
git -C "${SRC}/gl4es" apply "${HERE}/patches/gl4es-blit-textures.patch"
# (Fission's fix, 2026-12-15: a display list that calls another (Coin's render caches) took the called
#  list's real vertex / index buffers along and deleted them when it was freed: VR's controllers on the
#  Quest drew as huge stray polygons, then without their housings; patches/gl4es-calllist-vbo.patch)
git -C "${SRC}/gl4es" apply "${HERE}/patches/gl4es-calllist-vbo.patch"
git -C "${SRC}/coin" checkout -q -f "${COIN_COMMIT}"
git -C "${SRC}/coin" apply "${HERE}/patches/coin-gl4es.patch"
echo "[Fission 180] quest spike sources ready in ${SRC} (gl4es ${GL4ES_COMMIT:0:10}, Coin ${COIN_COMMIT:0:10} + patch)"
