#!/usr/bin/env bash
# window.py in Fission 180's window on a virtual screen, with this checkout's Fission 180 and a throw-away profile
# (README.md):    win.sh OUTDIR [seconds]      NIGHT_RECIPES, NIGHT_OUT and FISSION180_FC_DIR by the environment
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../../.." && pwd)"
DIR="${FISSION180_FC_DIR:-${REPO}/.fission180-cache/freecad}"
RUN="${DIR}/squashfs-root/AppRun"
[ -x "${RUN}" ] || { echo "no FreeCAD in ${DIR}: run tools/fission180/get_freecad.sh" >&2; exit 2; }
PROGRAM=freecad
[ -x "${DIR}/squashfs-root/usr/bin/fission180" ] && PROGRAM=fission180
mkdir -p "$1"
OUT="$(cd "$1" && pwd)"
PROFILE="$(mktemp -d)"
trap 'rm -rf "${PROFILE}"' EXIT
mkdir -p "${PROFILE}/Mod" "${PROFILE}/config" "${PROFILE}/Documents"
ln -s "${REPO}/src/Mod/Fission180" "${PROFILE}/Mod/Fission180"
echo "XDG_DOCUMENTS_DIR=\"${PROFILE}/Documents\"" > "${PROFILE}/config/user-dirs.dirs"
# shellcheck source=../gui_env.sh
source "${REPO}/tools/fission180/gui_env.sh"
export FREECAD_USER_HOME="${PROFILE}" XDG_CONFIG_HOME="${PROFILE}/config" NIGHT="${HERE}" PYTHONDONTWRITEBYTECODE=1
export FISSION180_SCENARIO=window FISSION180_SCENARIO_FILE="${HERE}/window.py" FISSION180_SMOKE_OUT="${OUT}"
export FISSION180_NO_INTERNET=1 FISSION180_AI_NAMES=off FISSION180_KICAD="" FISSION180_STEP_LIMIT_S="${FISSION180_STEP_LIMIT_S:-150}"
export OPENBLAS_NUM_THREADS=1
timeout --foreground -k 10 "${2:-900}" xvfb-run -a -s "${FISSION180_XVFB_ARGS}" \
    "${RUN}" "${PROGRAM}" "${REPO}/src/Mod/Fission180/Fission180Tests/gui/scenario_launcher.py" < /dev/null 2>&1
