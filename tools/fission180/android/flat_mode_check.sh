#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Checks Fission's flat mode (src/Mod/Fission180/fission180/flat_mode.py) on Linux, without a
# phone: real FreeCAD (tools/fission180/get_freecad.sh) on a virtual screen (xvfb, the GUI tests'
# environment: tools/fission180/gui_env.sh), started as if it ran on an Android PHONE: Quest
# mode's start-up (FISSION180_TEST_QUEST_MODE=fake) on a device that is not a headset and whose VR
# module answers "no VR runtime" (FISSION180_TEST_PHONE=1), running
# Fission180Tests/gui/flat_mode_gui.py. It passes when the test's checks pass, FreeCAD printed no
# Python error, ended with exit code 0 and left no Fission crash marker.
#
#   tools/fission180/android/flat_mode_check.sh [OUT_DIR]
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
OUT="${1:-${REPO}/.fission180-cache/flat-mode-check}"
mkdir -p "${OUT}"
OUT="$(cd "${OUT}" && pwd)"
APPDIR="${REPO}/.fission180-cache/freecad/squashfs-root"
[ -x "${APPDIR}/AppRun" ] || "${REPO}/tools/fission180/get_freecad.sh" "${REPO}/.fission180-cache/freecad"
APPRUN="${APPDIR}/AppRun"
# (run_tests.sh's copy keeps gui_env.sh's fonts; the plain AppRun when it has not made one yet)
[ -x "${APPDIR}/AppRun-fission180-tests" ] && APPRUN="${APPDIR}/AppRun-fission180-tests"
# shellcheck source=../gui_env.sh
source "${REPO}/tools/fission180/gui_env.sh"
export FISSION180_NO_INTERNET=1 FISSION180_AI_NAMES=off
GUI="${REPO}/src/Mod/Fission180/Fission180Tests/gui/flat_mode_gui.py"
dir="${OUT}/phone"
rm -rf "${dir}" && mkdir -p "${dir}"
profile="$(mktemp -d)"
mkdir -p "${profile}/Mod"
ln -s "${REPO}/src/Mod/Fission180" "${profile}/Mod/Fission180"
ok=1
# (F180_RESULTS_DIR: the app's results folder, as FissionActivity sets it: flat mode writes
#  display-state.txt there)
XDG_CONFIG_HOME="$(own_documents "${profile}")" FREECAD_USER_HOME="${profile}" FISSION180_TEST_QUEST_MODE=fake FISSION180_TEST_PHONE=1 FISSION180_SMOKE_OUT="${dir}" \
    F180_RESULTS_DIR="${dir}" \
    timeout 600 xvfb-run -a -s "${FISSION180_XVFB_ARGS}" "${APPRUN}" freecad "${GUI}" > "${dir}/flat_mode.log" 2>&1
rc=$?
grep -aoE "\[Fission 180\] flat_mode (FAIL|note).*" "${dir}/flat_mode.log" | cut -c1-400
grep -aoE "\[Fission 180\] Flat mode.*" "${dir}/flat_mode.log" | cut -c1-240
if grep -aq "Traceback (most recent call last)" "${dir}/flat_mode.log"; then
    grep -a -A 8 "Traceback (most recent call last)" "${dir}/flat_mode.log" | head -40
    ok=0
fi
python3 -c "import json,sys; r=json.load(open(sys.argv[1])); print('[Fission 180] flat_mode_check: %d checks, %d failed' % (len(r['checks']), sum(not c['ok'] for c in r['checks']))); sys.exit(0 if r['passed'] else 1)" \
    "${dir}/flat_mode-result.json" 2>/dev/null || ok=0
if [ "${rc}" != 0 ]; then
    echo "[Fission 180] flat_mode_check: FreeCAD ended with exit code ${rc}"
    ok=0
fi
if compgen -G "${profile}/Fission180/crash/running-*.json" > /dev/null; then
    echo "[Fission 180] flat_mode_check: Fission's crash marker was left (FreeCAD did not end cleanly)"
    ok=0
fi
rm -rf "${profile}"
if [ "${ok}" = 1 ]; then
    echo "[Fission 180] flat_mode_check: passed (logs in ${OUT})"
    exit 0
fi
echo "[Fission 180] flat_mode_check: FAILED (see ${dir}/flat_mode.log)"
exit 1
