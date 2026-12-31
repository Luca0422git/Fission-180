#!/usr/bin/env bash
# Runs one Python file of this folder in FreeCAD's command line, with this checkout's Fission 180 and a throw-away
# profile (README.md):    fc.sh FILE.py [seconds]      its settings go by the environment
#   FISSION180_FC_DIR     the folder of get_freecad.sh, or an unpacked Fission 180 AppImage's (default: the cache's)
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../../.." && pwd)"
DIR="${FISSION180_FC_DIR:-${REPO}/.fission180-cache/freecad}"
RUN="${DIR}/squashfs-root/AppRun"
[ -x "${RUN}" ] || { echo "no FreeCAD in ${DIR}: run tools/fission180/get_freecad.sh" >&2; exit 2; }
PROGRAM=freecadcmd
[ -x "${DIR}/squashfs-root/usr/bin/fission180cmd" ] && PROGRAM=fission180cmd
PROFILE="$(mktemp -d)"
trap 'rm -rf "${PROFILE}"' EXIT
mkdir -p "${PROFILE}/Mod"
ln -s "${REPO}/src/Mod/Fission180" "${PROFILE}/Mod/Fission180"
export FREECAD_USER_HOME="${PROFILE}" NIGHT="${HERE}" NIGHT_FILE="$(realpath "$1")"
export QT_QPA_PLATFORM=offscreen LC_ALL=C.UTF-8 PYTHONUTF8=1 FISSION180_NO_INTERNET=1 FISSION180_AI_NAMES=off
export OPENBLAS_NUM_THREADS=1
unset DISPLAY
timeout --foreground -k 10 "${2:-600}" "${RUN}" "${PROGRAM}" -c "import os, runpy, sys
sys.dont_write_bytecode = True
sys.path.insert(0, os.environ['NIGHT'])
runpy.run_path(os.environ['NIGHT_FILE'], run_name='__main__')" < /dev/null 2>&1 | tr '\r' '\n'
exit "${PIPESTATUS[0]}"
