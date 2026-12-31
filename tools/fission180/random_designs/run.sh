#!/usr/bin/env bash
# Random designs through one of the scripts beside this file, in real FreeCAD without a window (README.md).
#
#   tools/fission180/random_designs/run.sh SCRIPT [--seed N] [--designs N] [--only 3,17] [--freecad DIR]
#                                          [--seconds N] [--log FILE]
#
# SCRIPT     dialog_against_one_go, marker_and_back, after_undo, dialog_in_pieces, timeline_jobs,
#            jobs_with_endless_fillet or reopened_pattern; "all": one after the other
# --seed     which designs (default 1); the same seed makes the same designs
# --designs  how many (default 40)
# --only     only these cases of the seed, by their numbers
# --freecad  as for run_tests.sh: the folder from get_freecad.sh (default .fission180-cache/freecad), an unpacked
#            Fission 180 AppImage or an install (these two have the module of their own build). Or, for any other
#            program, the whole command in FISSION180_FC_CMD, as run_tests.sh sets it
# --seconds  time limit of a script (default 1800)
# --log      all that FreeCAD said, too (of "all" the last script's)
#
# More settings go by the environment: at the top of each script and of block_designs.py.
# It ends with 0 when nothing differed, 1 when a difference was found, 2 when the run itself did not work out.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../../.." && pwd)"
ALL=(dialog_against_one_go marker_and_back after_undo dialog_in_pieces timeline_jobs jobs_with_endless_fillet
    reopened_pattern)
FREECAD_DIR="${REPO}/.fission180-cache/freecad"
SECONDS_EACH=1800
LOG=""
export SEED=1 DESIGNS=40 ONLY=""
usage() { sed -n '2,/^set /p' "${BASH_SOURCE[0]}" | sed '$d; s/^# \{0,1\}//'; exit 2; }

[ $# -gt 0 ] || usage
WANTED="${1%.py}"; shift
while [ $# -gt 0 ]; do
    [ $# -gt 1 ] || usage
    case "$1" in
        --seed) SEED="$2" ;;
        --designs) DESIGNS="$2" ;;
        --only) ONLY="$2" ;;
        --freecad) FREECAD_DIR="$2" ;;
        --seconds) SECONDS_EACH="$2" ;;
        --log) LOG="$2" ;;
        *) echo "unknown argument: $1" >&2; exit 2 ;;
    esac
    shift 2
done
SCRIPTS=("${WANTED}")
if [ "${WANTED}" = all ]; then SCRIPTS=("${ALL[@]}"); fi
case " all ${ALL[*]} " in *" ${WANTED} "*) ;; *) echo "no such script: ${WANTED}" >&2; usage ;; esac

BUILT_IN=0
if [ -n "${FISSION180_FC_CMD:-}" ]; then
    eval "FC_CMD=(${FISSION180_FC_CMD})"
elif [ -x "${FREECAD_DIR}/squashfs-root/AppRun" ]; then
    FC_CMD=("${FREECAD_DIR}/squashfs-root/AppRun" freecadcmd)
    if [ -x "${FREECAD_DIR}/squashfs-root/usr/bin/fission180cmd" ]; then FC_CMD[1]=fission180cmd; fi
    if [ -d "${FREECAD_DIR}/squashfs-root/usr/Mod/Fission180" ]; then BUILT_IN=1; fi
else
    FC_CMD=("$(ls "${FREECAD_DIR}"/bin/{Fission180Cmd,fission180cmd,FreeCADCmd,freecadcmd} 2>/dev/null | head -1)")
    BUILT_IN=1
fi
if [ -z "${FC_CMD[0]:-}" ]; then
    echo "FreeCAD not found in ${FREECAD_DIR}. Run tools/fission180/get_freecad.sh first." >&2
    exit 2
fi

# A profile of its own for the run, thrown away after it
PROFILE="$(mktemp -d)"
trap 'rm -rf "${PROFILE}"' EXIT
mkdir -p "${PROFILE}/Mod"
if [ "${BUILT_IN}" = 0 ]; then ln -s "${REPO}/src/Mod/Fission180" "${PROFILE}/Mod/Fission180"; fi
OUT="${LOG:-${PROFILE}/log}"
export FREECAD_USER_HOME="${PROFILE}" RANDOM_DESIGNS="${HERE}"
export QT_QPA_PLATFORM=offscreen LC_ALL=C.UTF-8 PYTHONUTF8=1
export FISSION180_NO_INTERNET=1 FISSION180_AI_NAMES=off
unset DISPLAY

run_one() {
    export RANDOM_DESIGNS_SCRIPT="${HERE}/$1.py"
    echo "== $1, seed ${SEED}, ${DESIGNS} designs"
    timeout "${SECONDS_EACH}" "${FC_CMD[@]}" -c "import os, runpy, sys
sys.dont_write_bytecode = True
sys.path.insert(0, os.environ['RANDOM_DESIGNS'])
runpy.run_path(os.environ['RANDOM_DESIGNS_SCRIPT'], run_name='__main__')" < /dev/null 2>&1 \
        | tr '\r' '\n' | tee "${OUT}" | grep -a --line-buffered '^\[random designs\]'
    local code="${PIPESTATUS[0]}"
    if ! grep -aq '^\[random designs\] end: ' "${OUT}"; then
        echo "it did not come to its end (exit ${code}); its last lines:"
        tail -n 15 "${OUT}"
        return 2
    fi
    [ "${code}" -le 1 ] || return 2
    return "${code}"
}

WORST=0
for script in "${SCRIPTS[@]}"; do
    run_one "${script}"
    code=$?
    if [ "${code}" -gt "${WORST}" ]; then WORST="${code}"; fi
done
case "${WORST}" in
    0) echo "nothing differed" ;;
    1) echo "A DIFFERENCE WAS FOUND (one case again: --only with its number, the first one in its brackets)" ;;
    *) echo "THE RUN DID NOT WORK OUT" ;;
esac
exit "${WORST}"
