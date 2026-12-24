#!/usr/bin/env bash
# Runs the checks of AI calls that hang with FreeCAD for Windows (on a Windows machine, in Git
# Bash): Fission180Tests/headless/hang_check.py, without a window and in Fission 180's window.
#
#   tools/fission180/windows_hang.sh --stock DIR OUT
#       the official FreeCAD for Windows (downloaded and unpacked into DIR when it is not
#       there yet) with Fission 180 added as an add-on
#
# Writes OUT/hang-headless.txt, OUT/hang-window.txt (each check) and what the programs said;
# exit 1 when a check fails.
#
# Why: Luca runs Fission 180 on Windows. A calculation that hangs is stopped by ending the
# program and starting it again, and Windows does both in its own way (jobs, files that are open).
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VERSION="${FREECAD_VERSION:-1.1.4}"
DIR="${2:-}"
OUT="${3:-}"
if [ "${1:-}" != "--stock" ] || [ -z "${DIR}" ] || [ -z "${OUT}" ]; then
    echo "usage: $0 --stock DIR OUT" >&2
    exit 2
fi

if ! ls "${DIR}"/*/bin/freecadcmd.exe >/dev/null 2>&1; then
    NAME="FreeCAD_${VERSION}-Windows-x86_64-py311.7z"
    echo "[Fission 180] downloading ${NAME}"
    mkdir -p "${DIR}"
    curl -fsSL --retry 4 -o "${DIR}/${NAME}" \
        "https://github.com/FreeCAD/FreeCAD/releases/download/${VERSION}/${NAME}"
    7z x -y -o"${DIR}" "${DIR}/${NAME}" >/dev/null
    rm -f "${DIR}/${NAME}"
fi
cmd="$(ls "${DIR}"/*/bin/freecadcmd.exe | head -1)"
gui="$(ls "${DIR}"/*/bin/freecad.exe | head -1)"
echo "[Fission 180] FreeCAD: ${cmd}"

profile="$(mktemp -d)"
trap 'rm -rf "${profile}" || true' EXIT
mkdir -p "${profile}/Mod" "${OUT}"
cp -r "${REPO}/src/Mod/Fission180" "${profile}/Mod/Fission180"
out="$(cygpath -w "$(cd "${OUT}" && pwd)")"
export FISSION180_NO_INTERNET=1 PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8

failed=0
# run NAME ARGUMENTS: one run of the check; its lines go to the job's log and the summary
run() {
    local name="$1"
    shift
    echo "== [Fission 180] AI calls that hang: ${name}"
    python "${REPO}/src/Mod/Fission180/Fission180Tests/headless/hang_check.py" --out "${out}" "$@" \
        2>&1 | tr -d '\r' | tee "${OUT}/hang-${name}.txt" || true
    if ! grep -q "hang summary: .* 0 failed" "${OUT}/hang-${name}.txt"; then
        failed=1
        echo "[Fission 180] the end of what the server said:"
        tail -n 40 "${OUT}/hang-${name}.log" || true
    fi
}

FREECAD_USER_HOME="$(cygpath -w "${profile}")" run headless --program "$(cygpath -w "$(realpath "${cmd}")")"
run window --window "$(cygpath -w "$(realpath "${gui}")")"
exit "${failed}"
