#!/usr/bin/env bash
# Runs Fission 180's Static Stress checks with FreeCAD for Windows (on a Windows machine, in Git
# Bash): the hand calculations (Fission180Tests/headless/sim_benchmarks.py) and the QA's own
# (sim_accuracy_qa.py), meshed by the gmsh.exe and solved by the ccx.exe FreeCAD ships.
#
#   tools/fission180/windows_sim.sh --stock DIR OUT
#       the official FreeCAD for Windows (downloaded and unpacked into DIR when it is not
#       there yet) with Fission 180 added as an add-on, like the quick update on Luca's PC
#   tools/fission180/windows_sim.sh --built DIR OUT
#       a Fission 180 build unpacked in DIR (Fission 180 built in, bin/Fission180Cmd.exe)
#
#   tools/fission180/windows_sim.sh --lab DIR OUT
#       (as --stock) counts how often ccx.exe crashes on the hand calculations' inputs, started
#       in different ways (tools/fission180/ccx_lab.py): a diagnosis, not a check
#
# Then our own calculations (airflow, the best shape), which run in a second FreeCAD without a window.
#
# Writes OUT/sim-benchmarks.json / .md and OUT/sim-accuracy-qa.json / .md, a .log of the others; exit 1 when a
# check fails.
#
# Why: Luca runs Fission 180 on Windows, where the solve goes through other programs (ccx.exe,
# gmsh.exe), other paths and another file system than the Linux tests see.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VERSION="${FREECAD_VERSION:-1.1.4}"
MODE="${1:-}"
DIR="${2:-}"
OUT="${3:-}"
if [ -z "${MODE}" ] || [ -z "${DIR}" ] || [ -z "${OUT}" ]; then
    echo "usage: $0 --stock|--built DIR OUT" >&2
    exit 2
fi
case "${MODE}" in
    --stock | --built) ;;
    --lab) ;;  # (as --stock, but counts CalculiX's crashes: ccx_lab.py)
    *) echo "the first argument must be --stock, --built or --lab" >&2; exit 2 ;;
esac
LAB=0
if [ "${MODE}" = "--lab" ]; then MODE="--stock"; LAB=1; fi

if [ "${MODE}" = "--stock" ] && ! ls "${DIR}"/*/bin/freecadcmd.exe >/dev/null 2>&1; then
    NAME="FreeCAD_${VERSION}-Windows-x86_64-py311.7z"
    echo "[Fission 180] downloading ${NAME}"
    mkdir -p "${DIR}"
    curl -fsSL --retry 4 -o "${DIR}/${NAME}" \
        "https://github.com/FreeCAD/FreeCAD/releases/download/${VERSION}/${NAME}"
    7z x -y -o"${DIR}" "${DIR}/${NAME}" >/dev/null
    rm -f "${DIR}/${NAME}"
fi

exe="$(ls "${DIR}"/bin/Fission180Cmd.exe "${DIR}"/*/bin/Fission180Cmd.exe \
    "${DIR}"/bin/freecadcmd.exe "${DIR}"/*/bin/freecadcmd.exe 2>/dev/null | head -1 || true)"
if [ -z "${exe}" ]; then
    echo "[Fission 180] no bin/Fission180Cmd.exe or bin/freecadcmd.exe in ${DIR}" >&2
    exit 1
fi
echo "[Fission 180] FreeCAD: ${exe}"
ls "$(dirname "${exe}")"/ccx.exe "$(dirname "${exe}")"/gmsh.exe || true

profile="$(mktemp -d)"
trap 'rm -rf "${profile}"' EXIT
if [ "${MODE}" = "--stock" ]; then
    mkdir -p "${profile}/Mod"
    cp -r "${REPO}/src/Mod/Fission180" "${profile}/Mod/Fission180"
fi
mkdir -p "${OUT}"
export FREECAD_USER_HOME="$(cygpath -w "${profile}")"
export FISSION180_HEADLESS_OUT="$(cygpath -w "$(cd "${OUT}" && pwd)")"
rm -f "${OUT}/sim-benchmarks.json" "${OUT}/sim-accuracy-qa.json"

if [ "${LAB}" = 1 ]; then
    out="$(cd "${OUT}" && pwd)"
    export FISSION180_LAB_OUT="$(cygpath -w "${out}")"
    lab="$(cygpath -m "${REPO}/tools/fission180/ccx_lab.py")"
    load="import runpy; lab = runpy.run_path('${lab}')"
    "${exe}" -c "${load}; lab['capture']()" > "${out}/capture.log" 2>&1 || true
    grep -aE "\[Fission 180\] (lab|sim FAIL|sim summary)" "${out}/capture.log" || tail -30 "${out}/capture.log"
    export PYTHONUNBUFFERED=1 FISSION180_LAB_MINUTES="${FISSION180_LAB_MINUTES:-27}"
    export FISSION180_LAB_BIGGEST=300000
    for k in 1 2; do
        FISSION180_LAB_WAYS=watched FISSION180_LAB_PARENT="python${k}" python "${lab}" \
            > "${out}/replay-python${k}.log" 2>&1 &
    done
    FISSION180_LAB_WAYS=watched FISSION180_LAB_PARENT=freecad1 "${exe}" -c "${load}; lab['replay']()" \
        > "${out}/replay-freecad1.log" 2>&1 < /dev/null &
    FISSION180_LAB_WAYS="as is" FISSION180_LAB_PARENT=freecad2 "${exe}" \
        -c "${load}; lab['replay']()" > "${out}/replay-freecad2.log" 2>&1 < /dev/null &
    wait
    grep -ahE "\[Fission 180\] lab" "${out}"/replay-*.log || tail -30 "${out}"/replay-*.log
    exit 0
fi

failed=0
# run NAME MODULE REPORT PREFIX: one runner; its [Fission 180] lines go to the job log, the
# end of its output too when it wrote no report (a start-up error has no [Fission 180] in it).
run() {
    local name="$1" module="$2" report="$3" prefix="$4"
    echo "== [Fission 180] ${name}"
    "${exe}" -c "from Fission180Tests.headless import ${module}; ${module}.main()" 2>&1 \
        | tr -d '\r' > "${OUT}/${module}.log" || true
    # (and the engine's line when CalculiX stopped without a reason and was tried again)
    grep -aE "\[Fission 180\] (${prefix} (FAIL|summary)|simulation: CalculiX stopped)" \
        "${OUT}/${module}.log" || true
    if [ ! -f "${OUT}/${report}" ]; then
        echo "[Fission 180] no ${report}; the end of FreeCAD's output:"
        tail -n 60 "${OUT}/${module}.log"
    fi
    python - "${OUT}/${report}" <<'EOF' || failed=1
import json
import sys

try:
    report = json.load(open(sys.argv[1], encoding="utf-8"))
except Exception as exc:
    print("[Fission 180] no report (FreeCAD or Fission 180 did not start): %s" % exc)
    sys.exit(1)
sys.exit(0 if report.get("passed") else 1)
EOF
}

run "Static Stress hand calculations" sim_benchmarks sim-benchmarks.json sim
run "Static Stress accuracy (the QA's own hand calculations)" sim_accuracy_qa \
    sim-accuracy-qa.json simqa

# says NAME LOG CODE DONE: checks that only print their results: right when a line matches DONE and none says
# "BAD" or "FAIL". (Our own calculations run in a second FreeCAD without a window: Windows starts that in its own way.)
says() {
    local name="$1" log="${OUT}/$2.log" code="$3" done="$4"
    echo "== [Fission 180] ${name}"
    "${exe}" -c "${code}" 2>&1 < /dev/null | tr '\r' '\n' > "${log}" || true
    grep -aE "BAD|FAIL" "${log}" | cut -c1-400 || true
    if grep -aE "${done}" "${log}" && ! grep -aqE "(^| )(BAD|FAIL)( |$)" "${log}"; then return; fi
    echo "[Fission 180] ${name}: NOT RIGHT; the end of FreeCAD's output:"
    tail -n 40 "${log}" | cut -c1-600
    failed=1
}
from="from Fission180Tests.headless import"
says "A calculation in a program of its own, and Cancel" own-process \
    "${from} own_process_check as c; c.main()" "own process done [1-9][0-9]* checks, 0 bad"
COOLING_ONLY="closed fan" says "Electronics Cooling: a closed case and a fan" cooling \
    "${from} cooling_check as c; c.main()" "cooling done 2"
says "Shape Optimization: the study and a real part" shape-study \
    "${from} shape_study_check as c; c.main('study', 'light')" "SHAPE STUDY: [1-9][0-9]* checks, 0 failed"
says "Generative Design, with a stand-in for the long parts" generative \
    "${from} generative_check as c; c.main()" "generative done [1-9][0-9]+"
exit "${failed}"
