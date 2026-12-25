#!/usr/bin/env bash
# The renderer of the newest Fission 180 release (Linux), for the tests that render: the official
# FreeCAD that the tests run in has none, and those tests are skipped without it. (They then ran for
# the first time in the release itself: Beta 7 stopped there, 2026-12-25.)
#
#   tools/fission180/get_renderer.sh [target_dir]      (default: .fission180-cache/renderer)
#
# Afterwards: FISSION180_RENDERER=<target_dir>/usr/fission180-renderer
set -euo pipefail

REPO="${FISSION180_REPO:-Luca0422git/Fission-180}"
TARGET="${1:-.fission180-cache/renderer}"

if [ -f "${TARGET}/usr/fission180-renderer/renderer.json" ]; then
    echo "[Fission 180] the renderer is in ${TARGET} already"
    exit 0
fi

auth=()
[ -n "${GH_TOKEN:-}" ] && auth=(-H "Authorization: Bearer ${GH_TOKEN}")
url="$(curl -fsSL --retry 4 "${auth[@]}" "https://api.github.com/repos/${REPO}/releases?per_page=10" |
    python3 -c 'import json, sys
found = [a["browser_download_url"] for r in json.load(sys.stdin) if not r["draft"] for a in r["assets"]]
print(next(u for u in found if u.endswith(".AppImage")))')"
rm -rf "${TARGET}"
mkdir -p "${TARGET}"
work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT
echo "[Fission 180] the renderer out of ${url}"
curl -fsSL --retry 4 -o "${work}/program.AppImage" "${url}"
chmod +x "${work}/program.AppImage"
(
    cd "${work}"
    for depth in '*' '*/*' '*/*/*' '*/*/*/*'; do  # (a * of the AppImage's own unpacker stops at a /)
        ./program.AppImage --appimage-extract "usr/fission180-renderer/${depth}" >/dev/null
    done
)
mv "${work}/squashfs-root/usr" "${TARGET}/usr"
test -f "${TARGET}/usr/fission180-renderer/renderer.json"
echo "[Fission 180] the renderer is ready in ${TARGET}/usr/fission180-renderer"
