#!/usr/bin/env bash
# Fetches KiCad's official container image and unpacks it into a plain folder, so that Fission
# 180's electronics can be compared with kicad-cli. No Docker, no installation; needs root or
# user namespaces to run what it unpacked (kicad_run.py does that part).
#
#   tools/fission180/ecad/get_kicad.sh [9|10] [target_dir]
#                              (default: 10, the main checkout's .fission180-cache/kicad/<full version>)
#
# FISSION180_KICAD_DIR  an unpacked KiCad, or a folder with several (9.0.9/, 10.0.9/), that is
#                       used instead: all worktrees can share one. Nothing is written into it.
#
# KiCad is GPL and stays a separate program: nothing of it is copied into Fission 180.
# 1.7 GB (9) and 2.5 GB (10) on the disk, half a minute each.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../../.." && pwd)"

case "${1:-10}" in
    9) VERSION="9.0.9" ;;
    10) VERSION="10.0.9" ;;
    *.*.*) VERSION="$1" ;;
    *) echo "[Fission 180] usage: get_kicad.sh [9|10] [target_dir]" >&2; exit 2 ;;
esac
# One copy for all worktrees, in the main checkout.
MAIN="$(git -C "${REPO}" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)"
case "${MAIN}" in */.git) MAIN="$(dirname "${MAIN}")" ;; *) MAIN="${REPO}" ;; esac
TARGET="${2:-${MAIN}/.fission180-cache/kicad/${VERSION}}"

if [ $# -lt 2 ] && FOUND="$(python3 "${HERE}/kicad_run.py" --where "${VERSION%%.*}" 2>/dev/null)"; then
    TARGET="${FOUND}"
    echo "[Fission 180] KiCad already unpacked in ${TARGET}"
elif [ -f "${TARGET}/fission180-image.json" ]; then
    echo "[Fission 180] KiCad already unpacked in ${TARGET}"
else
    mkdir -p "$(dirname "${TARGET}")"
    python3 "${HERE}/kicad_image.py" "${VERSION}" "${TARGET}"
    echo "[Fission 180] KiCad ready in ${TARGET}"
fi
echo -n "[Fission 180] kicad-cli says: "
FISSION180_KICAD_DIR="${TARGET}" python3 "${HERE}/kicad_run.py" "${VERSION%%.*}" version
