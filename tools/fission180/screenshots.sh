#!/usr/bin/env bash
# Makes the pictures of the GitHub page (README.md) with the real Fission 180 on a virtual screen of twice the points:
# runs the chapters of Fission180Tests/gui/readme_chapters.py, one start of the program for each, and writes
# docs/fission180/images/<name>.webp (docs/fission180/dev/front-page.md says what belongs to which part of the page).
#
#   tools/fission180/screenshots.sh [--freecad DIR] [--out DIR] [CHAPTER ...]
#
# CHAPTER    build sketch explode study board drawing milling render neon headset (default: all of them)
# --freecad  as for run_tests.sh; give an unpacked RELEASED Fission 180, so that the page shows what people download
#            (default .fission180-cache/freecad: tools/fission180/get_freecad.sh)
# --out      where the raw pictures and the made-up designs go (default .fission180-cache/shots-raw). The designs are
#            built once and used again: delete <out>/designs after a change to readme_designs.py
#
# Look at every picture before you commit it (the 3D view is drawn by software OpenGL here; a blank view means the
# picture is not usable). Needs xvfb-run and Python with Pillow (with WebP).
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
FREECAD_DIR="${REPO}/.fission180-cache/freecad"
OUT="${REPO}/.fission180-cache/shots-raw"
CHAPTERS=()
while [ $# -gt 0 ]; do
    case "$1" in
        --freecad) FREECAD_DIR="$2"; shift 2 ;;
        --out) OUT="$2"; shift 2 ;;
        -*) echo "unknown argument: $1" >&2; exit 2 ;;
        *) CHAPTERS+=("$1"); shift ;;
    esac
done
if [ ${#CHAPTERS[@]} -eq 0 ]; then
    CHAPTERS=(build sketch explode study board drawing milling render neon headset)
fi

mkdir -p "${OUT}"
OUT="$(cd "${OUT}" && pwd)"
export FISSION180_README_RAW="${OUT}/raw" FISSION180_README_DESIGNS="${OUT}/designs"
export FISSION180_SCENARIO_LIMIT_S=5400 FISSION180_GUI_SCALE=2 FISSION180_SYSTEM_FONTS="${FISSION180_SYSTEM_FONTS-1}"
failed=()
for chapter in "${CHAPTERS[@]}"; do
    FISSION180_README_SHOTS="${chapter}" "${REPO}/tools/fission180/run_tests.sh" --freecad "${FREECAD_DIR}" \
        --out "${OUT}/${chapter}" --scenario readme_shots || failed+=("${chapter}")
done

python3 "${REPO}/tools/fission180/front_page_pictures.py" "${OUT}/raw" "${REPO}/docs/fission180/images" || exit 1
if [ ${#failed[@]} -gt 0 ]; then
    echo "not everything worked in: ${failed[*]} (see ${OUT}/<chapter>)" >&2
    exit 1
fi
