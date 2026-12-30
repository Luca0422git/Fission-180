#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Checks Fission's Quest mode (src/Mod/Fission180/fission180/quest_mode.py) on Linux, without a
# Quest: real FreeCAD (tools/fission180/get_freecad.sh) on a virtual screen (xvfb, the GUI tests'
# environment: tools/fission180/gui_env.sh), started as if it ran on the Quest
# (FISSION180_TEST_QUEST_MODE), running Fission180Tests/gui/quest_mode_gui.py:
#   1. fake:   the pretend headset in Python (Fission180Tests/gui/fake_xr.py);
#   2. monado (with --monado): the real VR module Fission180XR, built for this machine, with
#      Monado's simulated headset and null compositor as the OpenXR runtime (xr_check.sh's
#      setup): VR starts by itself at launch, before the test script runs;
#   3. leaving Fission without losing work (the pretend headset): Fission180Tests/gui/
#      quest_exit_gui.py, two starts in one profile: a pretend pause writes a recovery copy, a
#      pretend EXITING (Quit from Meta's menu) quits without starting VR again and keeps the
#      copy; the next start offers it, and ≡ > Quit Fission 180 asks its question as a VR panel.
#      Both starts must end by themselves with exit code 0.
# Each run is told what the app's activity tells Python on Android: a shared Documents folder (in
# the run's profile) and all-files access given (F180_SHARED_DOCUMENTS, F180_ALL_FILES_ACCESS:
# fission180/quest_android.py), so designs go there.
# Each run passes when the test's checks pass, FreeCAD printed no Python error, ended with exit
# code 0 and left no Fission crash marker (Quest mode closes the off-screen main window
# FreeCAD's own way when quitting: Qt's quit does not close off-screen windows).
#
#   tools/fission180/android/quest_mode_check.sh [--monado] [--xr PATH/Fission180XR.so] [OUT_DIR]
#
# --xr: the module to use (default: the one tools/fission180/xr_check.sh builds,
#       .fission180-cache/xr-check/build/b/xr/Fission180XR.so; run xr_check.sh first).
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
MONADO=0
XR_SO="${REPO}/.fission180-cache/xr-check/build/b/xr/Fission180XR.so"
OUT=""
while [ $# -gt 0 ]; do
    case "$1" in
        --monado) MONADO=1; shift ;;
        --xr) XR_SO="$2"; shift 2 ;;
        *) OUT="$1"; shift ;;
    esac
done
OUT="${OUT:-${REPO}/.fission180-cache/quest-mode-check}"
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
GUI="${REPO}/src/Mod/Fission180/Fission180Tests/gui/quest_mode_gui.py"
EXIT_GUI="${REPO}/src/Mod/Fission180/Fission180Tests/gui/quest_exit_gui.py"
FAILED=()

# run NAME MODE [MODULE] [SCRIPT] [PROFILE]: one start of FreeCAD, its log in OUT/NAME/. SCRIPT:
# the GUI test (default quest_mode_gui.py; its result is <script name without _gui.py>-result.json).
# PROFILE: a FreeCAD profile kept for the next start (default: a fresh one, removed afterwards).
run() {
    local name="$1" mode="$2" module="${3:-}" gui="${4:-${GUI}}" keep="${5:-}" dir="${OUT}/$1" profile rc ok=1
    local result
    result="$(basename "${gui}" _gui.py)"
    rm -rf "${dir}" && mkdir -p "${dir}"
    if [ -n "${keep}" ]; then profile="${keep}"; else profile="$(mktemp -d)"; fi
    mkdir -p "${profile}/Mod"
    [ -e "${profile}/Mod/Fission180" ] || ln -s "${REPO}/src/Mod/Fission180" "${profile}/Mod/Fission180"
    if [ -n "${module}" ]; then  # (FreeCAD puts each Mod folder on Python's path at start)
        mkdir -p "${profile}/Mod/Fission180XR"
        ln -s "${module}" "${profile}/Mod/Fission180XR/Fission180XR.so"
    fi
    # (as the app's activity says on Android: the shared Documents folder, all-files access given)
    # (the limit is for a program that hangs: beside other work the 521 checks alone took 590 s, 2026-12-30)
    FREECAD_USER_HOME="${profile}" FISSION180_TEST_QUEST_MODE="${mode}" FISSION180_SMOKE_OUT="${dir}" \
        F180_SHARED_DOCUMENTS="${profile}/shared/Documents" F180_ALL_FILES_ACCESS=1 \
        XDG_CONFIG_HOME="$(own_documents "${profile}")" \
        timeout 1500 xvfb-run -a -s "${FISSION180_XVFB_ARGS}" "${APPRUN}" freecad "${gui}" > "${dir}/${result}.log" 2>&1
    rc=$?
    grep -aoE "\[Fission 180\] ${result} (FAIL|note).*" "${dir}/${result}.log" | cut -c1-400
    grep -aoE "\[Fission 180\] Quest mode.*" "${dir}/${result}.log" | cut -c1-200
    if grep -aq "Traceback (most recent call last)" "${dir}/${result}.log"; then
        grep -a -A 8 "Traceback (most recent call last)" "${dir}/${result}.log" | head -40
        ok=0
    fi
    python3 -c "import json,sys; r=json.load(open(sys.argv[1])); bad=[c for c in r['checks'] if not c['ok']]; print('[Fission 180] quest_mode_check: %s: %d checks, %d failed' % (sys.argv[2], len(r['checks']), len(bad))); [print('[Fission 180] quest_mode_check: failed in %s: %s: %s' % (c.get('step'), c['name'], str(c['detail'])[:1500])) for c in bad]; r['finished'] or print('[Fission 180] quest_mode_check: it ended in the middle of the step %s' % r.get('step')); sys.exit(0 if r['passed'] else 1)" \
        "${dir}/${result}-result.json" "${name}" 2>/dev/null || ok=0
    if [ "${rc}" != 0 ]; then
        echo "[Fission 180] quest_mode_check: ${name}: FreeCAD ended with exit code ${rc}"
        # (a crash says so there, and nowhere else: the log is only an artifact)
        echo "[Fission 180] quest_mode_check: ${name}: the end of its log:"
        tail -n 40 "${dir}/${result}.log" | tr -d '\r' | cut -c1-300
        # (a long trace: its top, where it crashed, is what the end leaves out)
        grep -a -m 1 -A 30 "Program received signal" "${dir}/${result}.log" | tr -d '\r' | cut -c1-300
        ok=0
    fi
    if compgen -G "${profile}/Fission180/crash/running-*.json" > /dev/null; then
        echo "[Fission 180] quest_mode_check: ${name}: Fission's crash marker was left (FreeCAD did not end cleanly)"
        ok=0
    fi
    [ -n "${keep}" ] || rm -rf "${profile}"
    if [ "${ok}" = 1 ]; then
        echo "[Fission 180] quest_mode_check: ${name}: passed"
    else
        echo "[Fission 180] quest_mode_check: ${name}: FAILED (see ${dir}/${result}.log)"
        FAILED+=("${name}")
    fi
}

echo "[Fission 180] quest_mode_check: 1. the pretend headset"
run fake fake

if [ "${MONADO}" = 1 ]; then
    echo "[Fission 180] quest_mode_check: 2. Monado's simulated headset, the real VR module"
    if [ ! -f "${XR_SO}" ]; then
        echo "[Fission 180] quest_mode_check: no ${XR_SO}: run tools/fission180/xr_check.sh first (it builds it)"
        FAILED+=("monado (no module)")
    else
        export XDG_RUNTIME_DIR="${OUT}/runtime"
        # Monado's socket, <XDG_RUNTIME_DIR>/monado_comp_ipc, must fit a Unix socket's path (108
        # bytes with its end): with a long OUT, monado-service and FreeCAD's OpenXR client abort
        # ("buffer overflow detected", FreeCAD exit code 134). Then a short folder in /tmp.
        if [ "${#XDG_RUNTIME_DIR}" -gt 90 ]; then
            XDG_RUNTIME_DIR="$(mktemp -d /tmp/f180-qm-XXXXXX)"
            trap 'rm -rf "${XDG_RUNTIME_DIR}"' EXIT
        fi
        mkdir -p "${XDG_RUNTIME_DIR}" && chmod 700 "${XDG_RUNTIME_DIR}"
        rm -rf "${XDG_RUNTIME_DIR}"/monado* 2>/dev/null
        # (monado-service watches its standard input: a pipe held open, as xr_check.sh does)
        mkfifo "${XDG_RUNTIME_DIR}/monado-stdin"
        XRT_COMPOSITOR_NULL=1 SIMULATED_ENABLE=1 XRT_LOG=warning monado-service \
            < "${XDG_RUNTIME_DIR}/monado-stdin" > "${OUT}/monado.log" 2>&1 &
        monado=$!
        exec 9> "${XDG_RUNTIME_DIR}/monado-stdin"
        # Monado makes its socket in XDG_RUNTIME_DIR once it runs: wait for that, not a time
        for _ in $(seq 1 100); do
            compgen -G "${XDG_RUNTIME_DIR}/monado*_comp_ipc" > /dev/null && break
            kill -0 "${monado}" 2>/dev/null || break
            sleep 0.1
        done
        # GLX, not EGL: OpenXR's Linux OpenGL binding takes a GLX context (xr_check.sh)
        QT_XCB_GL_INTEGRATION=xcb_glx XR_RUNTIME_JSON="${XR_RUNTIME_JSON:-/usr/share/openxr/1/openxr_monado.json}" \
            run monado 1 "$(cd "$(dirname "${XR_SO}")" && pwd)/$(basename "${XR_SO}")"
        exec 9>&-
        kill "${monado}" 2>/dev/null
        wait "${monado}" 2>/dev/null
    fi
fi

echo "[Fission 180] quest_mode_check: 3. leaving Fission without losing work (the pretend headset, two starts)"
LEAVE_PROFILE="$(mktemp -d)"
# (F180_RESULTS_DIR: the app's results folder on the Quest; here a folder in each run's logs)
export FISSION180_QUEST_EXIT_PHASE=exit F180_RESULTS_DIR="${OUT}/leave-exit/results"
run leave-exit fake "" "${EXIT_GUI}" "${LEAVE_PROFILE}"
export FISSION180_QUEST_EXIT_PHASE=again F180_RESULTS_DIR="${OUT}/leave-again/results"
run leave-again fake "" "${EXIT_GUI}" "${LEAVE_PROFILE}"
unset FISSION180_QUEST_EXIT_PHASE F180_RESULTS_DIR
rm -rf "${LEAVE_PROFILE}"

if [ ${#FAILED[@]} -gt 0 ]; then
    joined="$(printf '%s, ' "${FAILED[@]}")"
    echo "[Fission 180] quest_mode_check: FAILED: ${joined%, }"
    exit 1
fi
echo "[Fission 180] quest_mode_check: passed (logs in ${OUT})"
