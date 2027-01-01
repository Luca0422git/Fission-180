#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: pybind11 3.0.1 (headers only) into the Android prefix
# (.fission180-cache/android/prefix/arm64-v8a: include/pybind11, share/cmake/pybind11). FreeCAD's CAM needs it: the
# Python module "area" (src/Mod/CAM/libarea) is written with it. The version is pixi.lock's; GitHub's archives are
# refused in the sandbox, so it comes from the git tag, pinned by commit and by the sha256 of the exported tree.
# PYBIND11_NOPYTHON: it does not look for a Python (it would find the build machine's).
#
#   tools/fission180/android/deps/pybind11/build.sh      (FORCE=1 again)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../common.sh
source "${HERE}/../common.sh"

VERSION="3.0.1"
COMMIT="f5fbe867d2d26e4a0a9177a51f6e568868ad3dc8"
TAR_SHA="1fba0305f52419d0be8669a07e32ca3bd84bdc0f0817ef7301cdf2846e05168f"
SRC="${F180_SRC}/pybind11"
STAMP="${F180_BUILD}/pybind11.stamp"
WANT="pybind11 ${VERSION} ${COMMIT} $(sha256sum "${HERE}/build.sh" | cut -d' ' -f1)"

if [ -z "${FORCE:-}" ] && [ -f "${F180_PREFIX}/include/pybind11/pybind11.h" ] && [ "$(cat "${STAMP}" 2>/dev/null)" = "${WANT}" ]; then
    f180_log "pybind11 ${VERSION}: already there"
    exit 0
fi
rm -rf "${SRC}"
mkdir -p "${SRC}/git" "${SRC}/tree"
git init -q --bare "${SRC}/git"
for i in 1 2 3 4; do
    git --git-dir="${SRC}/git" fetch -q --no-tags --depth 1 https://github.com/pybind/pybind11 "+refs/tags/v${VERSION}:refs/tags/v${VERSION}" && break
    sleep $((i * 4))
done
got="$(git --git-dir="${SRC}/git" rev-parse "refs/tags/v${VERSION}^{commit}")"
[ "${got}" = "${COMMIT}" ] || { f180_log "pybind11: the tag is commit ${got}, expected ${COMMIT}"; exit 1; }
git --git-dir="${SRC}/git" archive --format=tar --prefix="pybind11-${VERSION}/" "${COMMIT}" > "${SRC}/tree.tar"
got="$(sha256sum "${SRC}/tree.tar" | cut -d' ' -f1)"
[ "${got}" = "${TAR_SHA}" ] || { f180_log "pybind11: sha256 of the exported tree is ${got}, expected ${TAR_SHA}"; exit 1; }
tar --no-same-owner -xf "${SRC}/tree.tar" -C "${SRC}/tree"
rm -rf "${F180_BUILD}/pybind11" "${F180_PREFIX}/include/pybind11" "${F180_PREFIX}/share/cmake/pybind11"
cmake -S "${SRC}/tree/pybind11-${VERSION}" -B "${F180_BUILD}/pybind11" "${F180_CMAKE_ARGS[@]}" \
    -DPYBIND11_NOPYTHON=ON -DPYBIND11_TEST=OFF -DPYBIND11_INSTALL=ON > "${F180_BUILD}/pybind11.log" 2>&1 \
    || { tail -30 "${F180_BUILD}/pybind11.log"; exit 1; }
cmake --install "${F180_BUILD}/pybind11" >> "${F180_BUILD}/pybind11.log" 2>&1 || { tail -30 "${F180_BUILD}/pybind11.log"; exit 1; }
for f in include/pybind11/pybind11.h share/cmake/pybind11/pybind11Config.cmake; do
    [ -f "${F180_PREFIX}/${f}" ] || { f180_log "pybind11: ${f} is missing"; exit 1; }
done
echo "${WANT}" > "${STAMP}"
f180_log "pybind11 ${VERSION}: headers in ${F180_PREFIX}/include/pybind11"
