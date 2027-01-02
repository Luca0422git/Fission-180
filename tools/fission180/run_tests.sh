#!/usr/bin/env bash
# Runs every Fission 180 test that does not need a full Fission 180 build:
#   1. unit tests          (plain Python, no FreeCAD)
#   2. golden models       (real FreeCAD, headless)
#   2b. headless AI tools  (every AI tool once, real FreeCAD without a window, every tool
#                           call of the documentation for AI models, and an AI agent
#                           building and checking a part only through MCP)
#   3. GUI smoke test      (real FreeCAD GUI on a virtual screen via xvfb-run)
#
#   2c. simulation benchmarks (Static Stress against hand calculations, real FreeCAD:
#                           Fission180Tests/headless/sim_benchmarks.py, and the QA agent's
#                           own cases, Fission180Tests/headless/sim_accuracy_qa.py)
#   2d. FreeCAD's own tests (--only freecad, for a program we compiled: freecad_tests.py)
#
#   tools/fission180/run_tests.sh [--freecad DIR] [--out DIR]
#                               [--only unit|golden|headless|sim|recognize|speed|freecad|languages|gui|gui-base|scenarios|base|checks]
#                               [--scenario NAME[,NAME...]]   (files of Fission180Tests/gui/
#                                                   scenarios, each in a fresh profile)
#                               [--shard K/N]       (the K-th of N shares of the scenarios, or of --only unit)
#                               [--repeat N]        (the scenarios N times each)
#                               [--red-of FILE]     (of the share only what was red in the last run)
#                               [--stress]          (on a slow machine on purpose)
#                               [--language CODE]   (the program with a window in this language)
#
# --freecad  folder from tools/fission180/get_freecad.sh (default .fission180-cache/freecad),
#            an unpacked Fission 180 AppImage, or a Fission 180 install prefix containing
#            bin/Fission180Cmd (bin/FreeCADCmd for a build before the branding pass)
# --out      where reports and the screenshot go (default .fission180-cache/test-output)
# --only     base = everything but the scenarios (unit, golden, headless, sim, smoke, journey);
#            checks = base without the unit tests (GitHub runs those on machines of their own);
#            gui-base = the smoke test, the journey and the restart only;
#            speed = the AI tools timed on three big designs (not in base: about 15 minutes;
#            FISSION180_SPEED_DESIGNS=relic,brep,assembly picks some);
#            freecad = FreeCAD's own tests (not in base: a step of its own in the full build,
#            3 to 7 minutes)
# --shard    splits the scenarios over N runs that take about the same time (CI runs them side
#            by side; scenario_shares.py says which scenario is in which; N runs cover all)
# --repeat   runs each scenario N times in a row (a fresh profile each time) and prints how
#            often each passed: a race shows up as a scenario that passes only sometimes
# --red-of   the scenarios_red.json that the last run of the same share left in its --out: only the
#            scenarios it names run (red_again.py; for "re-run failed jobs" on GitHub). Without the
#            file, or from another commit or program (FISSION180_PROGRAM_ID), the whole share runs
# --stress   the GUI tests on a slow machine on purpose: FreeCAD and its X server pinned to
#            one CPU core (FISSION180_STRESS_CPU, default 0) that FISSION180_STRESS_LOAD busy
#            loops (default 2) share with them.
#            A scenario that waits for the app's state passes just as well when slow; one
#            that waits a fixed time shows its race here first.
# --language the parts with a window (gui-base, scenarios) run in this language: xx is a made-up one, every
#            translated text in brackets and longer, xr the same from right to left, de ... a real one. The
#            tests read English in every language (fission180/i18n_qt.py), so what passes in English
#            must pass in it. With FISSION180_UNSHOWN=/path/list.txt the texts that are not translated are
#            added to that file (Fission180Tests/gui/unshown.py). FISSION180_LANGUAGE=xx does the same
#
# FreeCAD runs with a throw-away user profile, so your own FreeCAD settings are untouched.
set -uo pipefail
LC_COLLATE=C  # the same scenario order everywhere
export FISSION180_LANGUAGE="${FISSION180_LANGUAGE:-en}"  # the tests read English, whatever this computer's language is

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
FREECAD_DIR="${REPO}/.fission180-cache/freecad"
OUT="${REPO}/.fission180-cache/test-output"
ONLY=""
SHARD_INDEX=1
SHARD_COUNT=1
REPEAT=1
STRESS=0
RED_OF=""
export FISSION180_LANGUAGE="${FISSION180_LANGUAGE:-en}"  # the tests read English, whatever this computer's language is
while [ $# -gt 0 ]; do
    case "$1" in
        --freecad) FREECAD_DIR="$2"; shift 2 ;;
        --out) OUT="$2"; shift 2 ;;
        --only) ONLY="$2"; shift 2 ;;
        --scenario) SCENARIO="${2// /,}"; ONLY="scenarios"; shift 2 ;;  # ("a b c" ran nothing and said "all passed")
        --repeat)
            REPEAT="$2"
            if ! [[ "${REPEAT}" =~ ^[0-9]+$ ]] || [ "${REPEAT}" -lt 1 ]; then
                echo "--repeat must be a number of runs, e.g. 3" >&2; exit 2
            fi
            shift 2 ;;
        --stress) STRESS=1; shift ;;
        --language) FISSION180_LANGUAGE="$2"; shift 2 ;;
        --red-of) RED_OF="$2"; shift 2 ;;
        --shard)
            SHARD_INDEX="${2%/*}"; SHARD_COUNT="${2#*/}"
            if ! [[ "${SHARD_INDEX}" =~ ^[0-9]+$ && "${SHARD_COUNT}" =~ ^[0-9]+$ ]] \
                || [ "${SHARD_INDEX}" -lt 1 ] || [ "${SHARD_INDEX}" -gt "${SHARD_COUNT}" ]; then
                echo "--shard must be K/N with 1 <= K <= N, e.g. 2/4" >&2; exit 2
            fi
            shift 2 ;;
        *) echo "unknown argument: $1" >&2; exit 2 ;;
    esac
done

MODULE="${REPO}/src/Mod/Fission180"
# An absolute FreeCAD folder: the unit tests run from the module folder and start FreeCAD
# themselves (FISSION180_FC_CMD), so a relative --freecad (CI passes .fission180-cache/freecad)
# pointed nowhere there
if [ -d "${FREECAD_DIR}" ]; then FREECAD_DIR="$(cd "${FREECAD_DIR}" && pwd)"; fi
mkdir -p "${OUT}"
OUT="$(cd "${OUT}" && pwd)"
FAILED=()

# Locate FreeCAD: an unpacked AppImage (stock FreeCAD + Fission 180 as a user add-on)
# or a Fission 180 install where the module is already built in.
if [ -x "${FREECAD_DIR}/squashfs-root/AppRun" ]; then
    # A Fission 180 AppImage has fission180cmd / fission180 (the branding pass), FreeCAD's has
    # freecadcmd / freecad.
    if [ -x "${FREECAD_DIR}/squashfs-root/usr/bin/fission180cmd" ]; then
        FC_CMD=("${FREECAD_DIR}/squashfs-root/AppRun" fission180cmd)
        FC_GUI=("${FREECAD_DIR}/squashfs-root/AppRun" fission180)
    else
        FC_CMD=("${FREECAD_DIR}/squashfs-root/AppRun" freecadcmd)
        FC_GUI=("${FREECAD_DIR}/squashfs-root/AppRun" freecad)
    fi
    # The AppImage's AppRun sets FONTCONFIG_FILE=/etc/fonts/fonts.conf itself, which threw away
    # gui_env.sh's DejaVu-only fonts: until 2026-11-21 every machine drew the GUI tests with its
    # own fonts (the Claude sandbox with Inter, GitHub's runners with theirs), so pictures taken
    # in one place differed from the other (look_unchanged, CI #162). A copy of AppRun that keeps
    # a FONTCONFIG_FILE already set starts FreeCAD instead. (Written under a name of this run's
    # own: runs started side by side took it from each other, and the loser drew other fonts.)
    apprun="${FREECAD_DIR}/squashfs-root/AppRun"
    if grep -q '^export FONTCONFIG_FILE=' "${apprun}"; then
        tests_apprun="${FREECAD_DIR}/squashfs-root/AppRun-fission180-tests"
        sed -e 's|^export FONTCONFIG_FILE=\(.*\)$|export FONTCONFIG_FILE="${FONTCONFIG_FILE:-\1}"|' \
            -e 's|^export FONTCONFIG_PATH=\(.*\)$|export FONTCONFIG_PATH="${FONTCONFIG_PATH:-\1}"|' \
            "${apprun}" > "${tests_apprun}.$$" && chmod 755 "${tests_apprun}.$$" \
            && mv -f "${tests_apprun}.$$" "${tests_apprun}" && apprun="${tests_apprun}"
    fi
    FC_CMD=("${apprun}" "${FC_CMD[@]:1}")
    FC_GUI=("${apprun}" "${FC_GUI[@]:1}")
    # A Fission 180 AppImage already has the module built in; stock FreeCAD needs the add-on link.
    if [ -d "${FREECAD_DIR}/squashfs-root/usr/Mod/Fission180" ]; then ADDON=0; else ADDON=1; fi
elif ls "${FREECAD_DIR}"/bin/{Fission180Cmd,fission180cmd,FreeCADCmd,freecadcmd} >/dev/null 2>&1; then
    FC_CMD=("$(ls "${FREECAD_DIR}"/bin/{Fission180Cmd,fission180cmd,FreeCADCmd,freecadcmd} 2>/dev/null | head -1)")
    FC_GUI=("$(ls "${FREECAD_DIR}"/bin/{Fission180,fission180,FreeCAD,freecad} 2>/dev/null | head -1)")
    ADDON=0
else
    FC_CMD=()
fi

# Throw-away FreeCAD profiles; with stock FreeCAD, Fission 180 is linked in as an add-on.
# TEMPLATE is a clean one: every GUI scenario starts from its own fresh copy of it, so
# nothing one scenario leaves behind (window layout, a recovery copy after a kill, a
# selection mode, a preference) can change another (CI #135, #283). PROFILE is the one the
# other tests share (the restart test needs two starts with one profile).
TEMPLATE="$(mktemp -d)"
PROFILE="$(mktemp -d)"
DOCS_PROFILE="$(mktemp -d)"
STRESS_PIDS=()
PIN=()
cleanup() {
    rm -rf "${PROFILE}" "${TEMPLATE}" "${DOCS_PROFILE}"
    [ ${#STRESS_PIDS[@]} -gt 0 ] && kill "${STRESS_PIDS[@]}" 2>/dev/null
    return 0
}
trap cleanup EXIT
for dir in "${TEMPLATE}" "${PROFILE}"; do
    mkdir -p "${dir}/Mod"
    if [ "${ADDON:-0}" = 1 ]; then
        ln -s "${MODULE}" "${dir}/Mod/Fission180"
    fi
done
export FREECAD_USER_HOME="${PROFILE}"
export FISSION180_KICAD=""  # (this computer's own KiCad libraries would change what a search finds)
# The same virtual screen, fonts and Qt settings as on CI (tools/fission180/gui_env.sh)
# shellcheck source=gui_env.sh
source "${REPO}/tools/fission180/gui_env.sh"
XDG_CONFIG_HOME="$(own_documents "${PROFILE}")"
export XDG_CONFIG_HOME
# No test goes online: the update check (fission180/update_core.py) refuses every address but
# this computer's own (the tests' fake GitHub), and does not even start by itself.
export FISSION180_NO_INTERNET=1
# The tests drive the AI tools like scripts, many calls in a row: the rule that an AI must name
# every body and sketch it makes before its next change (fission180/ai/naming.py) is off here;
# its own tests turn it on (naming.FORCE).
export FISSION180_AI_NAMES=off
# The unit tests that check geometry against FreeCAD's exact solids run FreeCAD headless
# themselves (Fission180Tests/unit/test_live_shapes_freecad.py); skipped without it.
if [ ${#FC_CMD[@]} -gt 0 ]; then
    export FISSION180_FC_CMD="$(printf '%q ' "${FC_CMD[@]}")"
fi

run_unit() {
    echo "== [Fission 180] unit tests"
    # several files at a time; it prints the failures themselves, so a CI log says which test
    # failed and why (unit.log has everything)
    local share="1/1"  # (--shard counts here only with --only unit; else it means the scenarios)
    [ "${ONLY}" = unit ] && share="${SHARD_INDEX}/${SHARD_COUNT}"
    FISSION180_LANGUAGE=en python3 "${REPO}/tools/fission180/unit_parallel.py" --log "${OUT}/unit.log" --share "${share}" || FAILED+=("unit")
}

need_freecad() {
    if [ ${#FC_CMD[@]} -eq 0 ]; then
        echo "FreeCAD not found in ${FREECAD_DIR}. Run tools/fission180/get_freecad.sh first." >&2
        FAILED+=("$1 (no FreeCAD)")
        return 1
    fi
}

run_golden() {
    echo "== [Fission 180] golden models"
    need_freecad golden || return
    FISSION180_GOLDEN_OUT="${OUT}" "${FC_CMD[@]}" -c \
        "from Fission180Tests.golden import runner; runner.main()" > "${OUT}/golden.log" 2>&1
    grep -aoE "\[Fission 180\] golden (FAIL|ERROR|XFAIL|XPASS|summary).*" "${OUT}/golden.log"
    python3 - "${OUT}/golden-report.json" <<'EOF' || FAILED+=("golden")
import json, sys
try:
    report = json.load(open(sys.argv[1]))
except Exception as exc:
    print("no golden report: %s" % exc); sys.exit(1)
sys.exit(0 if report.get("passed") else 1)
EOF
}

# Every AI tool called once in real FreeCAD without a window (Fission180Tests/headless).
run_headless() {
    echo "== [Fission 180] headless AI tools"
    need_freecad headless || return
    FISSION180_HEADLESS_OUT="${OUT}" timeout 1200 "${FC_CMD[@]}" -c \
        "from Fission180Tests.headless import runner; runner.main()" > "${OUT}/headless.log" 2>&1
    grep -aoE "\[Fission 180\] headless (FAIL|MISSING|summary).*" "${OUT}/headless.log"
    python3 - "${OUT}/headless-report.json" <<'EOF2' || FAILED+=("headless")
import json, sys
try:
    report = json.load(open(sys.argv[1]))
except Exception as exc:
    print("no headless report: %s" % exc); sys.exit(1)
sys.exit(0 if report.get("passed") else 1)
EOF2
    # Every tool call shown in the documentation for AI models, and every tool's reference
    # example, run in real FreeCAD (Fission180Tests/headless/docs_runner.py).
    # (in a clean profile of their own: list_materials lists the user's materials too, and a test
    # before them had left one, 2026-12-24)
    echo "== [Fission 180] documentation examples (headless)"
    cp -a "${TEMPLATE}/." "${DOCS_PROFILE}/"
    FREECAD_USER_HOME="${DOCS_PROFILE}" FISSION180_HEADLESS_OUT="${OUT}" timeout 1200 "${FC_CMD[@]}" -c \
        "from Fission180Tests.headless import docs_runner; docs_runner.main()" > "${OUT}/docs.log" 2>&1
    grep -aoE "\[Fission 180\] docs (FAIL|summary).*" "${OUT}/docs.log"
    python3 - "${OUT}/docs-report.json" <<'EOF3' || FAILED+=("docs examples")
import json, sys
try:
    report = json.load(open(sys.argv[1]))
except Exception as exc:
    print("no docs report: %s" % exc); sys.exit(1)
sys.exit(0 if report.get("passed") else 1)
EOF3
    # An AI agent builds a part and checks it only through MCP, as an AI app does
    # (tools/fission180/fission180-cli mcp --headless; Fission180Tests/headless/agent_e2e.py).
    echo "== [Fission 180] AI agent end to end (MCP, headless)"
    FISSION180_FREECAD="${FREECAD_DIR}" FISSION180_CLI_PROFILE="${PROFILE}" timeout 900 python3 \
        "${MODULE}/Fission180Tests/headless/agent_e2e.py" --out "${OUT}" \
        > "${OUT}/agent-e2e.log" 2>&1 || FAILED+=("agent e2e")
    grep -aoE "\[Fission 180\] agent (FAIL|summary).*" "${OUT}/agent-e2e.log"
    # The ten tasks that measure how well an AI works with Fission 180 (docs/fission180/dev/
    # ai-try.md): each one's scripted solution passes its checks, its wrong ones are caught.
    echo "== [Fission 180] AI tasks: scripted solutions and mistakes (MCP, headless)"
    FISSION180_FREECAD="${FREECAD_DIR}" timeout 900 python3 "${REPO}/tools/fission180/ai_try.py" \
        prove --in "${OUT}/ai-try" > "${OUT}/ai-try.log" 2>&1 || FAILED+=("AI tasks")
    grep -aoE "\[Fission 180\] ai_try (FAIL|prove).*" "${OUT}/ai-try.log"
    # AI calls that hang, are stopped or break the program, through the same server
    # (Fission180Tests/headless/hang_check.py; in the window: the scenario ai_call_hangs)
    echo "== [Fission 180] AI calls that hang (MCP, headless)"
    FISSION180_FREECAD="${FREECAD_DIR}" FISSION180_CLI_PROFILE="${PROFILE}" timeout 600 python3 \
        "${MODULE}/Fission180Tests/headless/hang_check.py" \
        > "${OUT}/hang.log" 2>&1 || FAILED+=("AI calls that hang")
    grep -aoE "\[Fission 180\] hang (FAIL|summary).*" "${OUT}/hang.log"
    # --- at-tools (beta 3): Auto Timeline, parts without a timeline rebuilt only through the
    # AI tools, in-process and through the real MCP server (Fission180Tests/headless/rebuild_e2e.py)
    echo "== [Fission 180] Auto Timeline end to end (headless)"
    FISSION180_HEADLESS_OUT="${OUT}" timeout 900 "${FC_CMD[@]}" -c \
        "from Fission180Tests.headless import rebuild_e2e; rebuild_e2e.main()" \
        > "${OUT}/rebuild-e2e.log" 2>&1
    grep -aoE "\[Fission 180\] rebuild (FAIL|summary).*" "${OUT}/rebuild-e2e.log"
    python3 - "${OUT}/rebuild-e2e-report.json" <<'EOF_REBUILD' || FAILED+=("rebuild e2e")
import json, sys
try:
    report = json.load(open(sys.argv[1]))
except Exception as exc:
    print("no rebuild report: %s" % exc); sys.exit(1)
sys.exit(0 if report.get("passed") else 1)
EOF_REBUILD
    FISSION180_FREECAD="${FREECAD_DIR}" FISSION180_CLI_PROFILE="${PROFILE}" timeout 900 python3 \
        "${MODULE}/Fission180Tests/headless/rebuild_e2e.py" --mcp --out "${OUT}" \
        > "${OUT}/rebuild-mcp.log" 2>&1 || FAILED+=("rebuild e2e (MCP)")
    grep -aoE "\[Fission 180\] rebuild-mcp (FAIL|summary).*" "${OUT}/rebuild-mcp.log"
    run_recognize  # (at-recognize, beta 3: part of --only headless and base)
    run_languages  # (part of --only headless and base)
}

# A design is the same file in every language: models, AI tools and exports in English, a pseudo language, German and
# Arabic, each opened and changed in another one (Fission180Tests/headless/languages_check.py). Also --only languages.
run_languages() {
    echo "== [Fission 180] the same design in every language (headless)"
    need_freecad languages || return
    timeout 1800 python3 "${MODULE}/Fission180Tests/headless/languages_check.py" --out "${OUT}" -- "${FC_CMD[@]}" \
        > "${OUT}/languages.log" 2>&1 || FAILED+=("languages")
    grep -aoE "\[Fission 180\] languages (FAIL|summary).*" "${OUT}/languages.log"
}

# Auto Timeline (beta 3, at-recognize): parts built, sent through STEP / STL and back,
# described by fission180/recognize.py, rebuilt from the plan by the headless AI executor and
# compared (Fission180Tests/headless/recognize_bench.py). Also --only recognize on its own.
run_recognize() {
    echo "== [Fission 180] Auto Timeline recognition (headless)"
    need_freecad recognize || return
    FISSION180_RECOGNIZE_OUT="${OUT}" timeout 1200 "${FC_CMD[@]}" -c \
        "from Fission180Tests.headless import recognize_bench; recognize_bench.main()" \
        > "${OUT}/recognize.log" 2>&1
    grep -aoE "\[Fission 180\] recognize (FAIL|summary).*" "${OUT}/recognize.log"
    python3 - "${OUT}/recognize-report.json" <<'EOF4' || FAILED+=("recognize")
import json, sys
try:
    report = json.load(open(sys.argv[1]))
except Exception as exc:
    print("no recognize report: %s" % exc); sys.exit(1)
sys.exit(0 if report.get("passed") else 1)
EOF4
}

# The AI tools timed on big designs (wave 8, ai-speed: Fission180Tests/headless/ai_speed_bench.py).
# The report (ai-speed-report.md / .json) names the slowest calls; only an unexpected answer
# fails it, never a slow machine.
run_speed() {
    echo "== [Fission 180] AI tools on big designs (headless, timed)"
    need_freecad speed || return
    FISSION180_SPEED_OUT="${OUT}" timeout 3600 "${FC_CMD[@]}" -c \
        "from Fission180Tests.headless import ai_speed_bench; ai_speed_bench.main()" \
        > "${OUT}/speed.log" 2>&1
    grep -aoE "\[Fission 180\] speed (slowest|summary).*" "${OUT}/speed.log"
    python3 - "${OUT}/ai-speed-report.json" <<'EOF5' || FAILED+=("speed")
import json, sys
try:
    report = json.load(open(sys.argv[1]))
except Exception as exc:
    print("no speed report: %s" % exc); sys.exit(1)
for row in report.get("problems", []):
    print("unexpected: %s %s: %s" % (row.get("design"), row.get("label"), row.get("answer", row.get("why", ""))[:300]))
sys.exit(0 if report.get("passed") else 1)
EOF5
    # The air and heat solver (Electronics Cooling) needs SciPy, which the plain Python of the unit
    # tests may not have: here it runs with FreeCAD's own, and a skipped test counts as failed.
    echo "== [Fission 180] air and heat solver"
    rm -f "${OUT}/air-core.txt"
    FISSION180_AIR_OUT="${OUT}/air-core.txt" OMP_NUM_THREADS=1 timeout 900 "${FC_CMD[@]}" -c \
        "from Fission180Tests.unit import test_air_core; test_air_core.report()" > "${OUT}/air-core.log" 2>&1
    grep -aoE "\[Fission 180\] air .*" "${OUT}/air-core.log"
    grep -qx "passed" "${OUT}/air-core.txt" 2>/dev/null || FAILED+=("air solver (air-core.log)")
}

# The Static Stress engine against hand calculations (beta 3, sim-core): every case at the
# default mesh and a finer one (Fission180Tests/headless/sim_benchmarks.py).
run_sim() {
    echo "== [Fission 180] simulation benchmarks"
    need_freecad sim || return
    FISSION180_HEADLESS_OUT="${OUT}" OMP_NUM_THREADS=1 timeout 1500 "${FC_CMD[@]}" -c \
        "from Fission180Tests.headless import sim_benchmarks; sim_benchmarks.main()" > "${OUT}/sim.log" 2>&1
    grep -aoE "\[Fission 180\] sim (FAIL|summary).*" "${OUT}/sim.log"
    python3 - "${OUT}/sim-benchmarks.json" <<'EOF4' || FAILED+=("sim")
import json, sys
try:
    report = json.load(open(sys.argv[1]))
except Exception as exc:
    print("no simulation report: %s" % exc); sys.exit(1)
sys.exit(0 if report.get("passed") else 1)
EOF4
    # The QA agent's own hand calculations and wrong-without-a-word checks (beta 3 QA,
    # Fission180Tests/headless/sim_accuracy_qa.py), through the engine and the AI tools.
    echo "== [Fission 180] simulation accuracy (QA's own hand calculations)"
    FISSION180_HEADLESS_OUT="${OUT}" OMP_NUM_THREADS=1 timeout 1500 "${FC_CMD[@]}" -c \
        "from Fission180Tests.headless import sim_accuracy_qa; sim_accuracy_qa.main()" > "${OUT}/sim-qa.log" 2>&1
    grep -aoE "\[Fission 180\] simqa (FAIL|summary).*" "${OUT}/sim-qa.log"
    python3 - "${OUT}/sim-accuracy-qa.json" <<'EOF5' || FAILED+=("sim accuracy")
import json, sys
try:
    report = json.load(open(sys.argv[1]))
except Exception as exc:
    print("no simulation accuracy report: %s" % exc); sys.exit(1)
sys.exit(0 if report.get("passed") else 1)
EOF5
    # The air and heat solver (Electronics Cooling) needs SciPy, which the plain Python of the unit
    # tests may not have: here it runs with FreeCAD's own, and a skipped test counts as failed.
    echo "== [Fission 180] air and heat solver"
    rm -f "${OUT}/air-core.txt"
    FISSION180_AIR_OUT="${OUT}/air-core.txt" OMP_NUM_THREADS=1 timeout 900 "${FC_CMD[@]}" -c \
        "from Fission180Tests.unit import test_air_core; test_air_core.report()" > "${OUT}/air-core.log" 2>&1
    grep -aoE "\[Fission 180\] air .*" "${OUT}/air-core.log"
    grep -qx "passed" "${OUT}/air-core.txt" 2>/dev/null || FAILED+=("air solver (air-core.log)")
}

# FreeCAD's own tests: our changes in its compiled part broke nothing that it checks itself.
run_freecad() {
    echo "== [Fission 180] FreeCAD's own tests"
    need_freecad freecad || return
    python3 "${REPO}/tools/fission180/freecad_tests.py" --out "${OUT}" -- "${FC_CMD[@]}" \
        || FAILED+=("FreeCAD's own tests (freecad-tests/)")
}

# run_gui_script NAME SCRIPT LOG RESULT: one GUI test in a real FreeCAD window.
run_gui_script() {
    local name="$1" script="$2" log="$3" result="$4"
    rm -f "${OUT}/${result}"
    FISSION180_SMOKE_OUT="${OUT}" timeout 300 xvfb-run -a -s "${FISSION180_XVFB_ARGS}" \
        "${FC_GUI[@]}" "${MODULE}/Fission180Tests/gui/${script}" > "${OUT}/${log}" 2>&1
    grep -aoE "\[Fission 180\] ${name} .*" "${OUT}/${log}"
    # A Python error that FreeCAD only printed (e.g. inside a Qt callback) is still a failure.
    if grep -aq "Traceback (most recent call last)" "${OUT}/${log}"; then
        echo "Python errors in ${log}:"
        grep -a -A 6 "Traceback (most recent call last)" "${OUT}/${log}" | head -40
        FAILED+=("gui ${name} (Python errors in log)")
    fi
    python3 - "${OUT}/${result}" "${log}" <<'EOF' || FAILED+=("gui ${name}")
import json, sys
try:
    result = json.load(open(sys.argv[1]))
except Exception as exc:
    print("no GUI result (FreeCAD may have crashed; see %s): %s" % (sys.argv[2], exc)); sys.exit(1)
sys.exit(0 if result.get("passed") else 1)
EOF
}

run_gui() {
    run_gui_base && run_scenarios
}

# The GUI smoke test and the journey (not the scenarios).
run_gui_base() {
    echo "== [Fission 180] GUI tests"
    need_freecad gui || return
    if ! command -v xvfb-run >/dev/null; then
        echo "xvfb-run not installed; skipping GUI tests" >&2
        FAILED+=("gui (no xvfb-run)")
        return 1
    fi
    run_gui_script smoke smoke_gui.py gui.log smoke-result.json
    # The journey uses Fission 180 like a person: real clicks and drags on the 3D view.
    run_gui_script journey journey_gui.py journey.log journey-result.json
    # FreeCAD opened twice with one profile: the second start restores the window layout the
    # first one saved, after Fission 180 is on (Luca, 2026-10-17: only the browser was left)
    local phase
    for phase in 1 2; do
        FISSION180_RESTART_PHASE="${phase}" run_gui_script restart restart_gui.py \
            "restart-${phase}.log" "restart-${phase}.json"
    done
    # Quitting with a design open, each case a start and a quit (Luca, 2026-11-26: a 10 s
    # freeze, then FreeCAD's "save changes?" for a design just saved; 2026-12-14: warnings
    # when a sketch was open)
    local case
    for case in saved changed sketch; do
        FISSION180_QUIT_CASE="${case}" run_gui_script quit quit_gui.py \
            "quit-${case}.log" "quit-${case}.json"
    done
    run_gui_languages
    return 0
}

# The same clicks in a window in English and in a program where nothing is: our texts in the pseudo language, FreeCAD's
# in German, a German computer (1,5 for 1.5). The designs they leave must be the same files
# (Fission180Tests/saved_design.py, docs/fission180/dev/languages-neutral.md; without a window: languages_check.py).
LANGUAGE_SCENARIOS="hole drawing_workflow joints_components languages_ai"
run_gui_languages() {
    local out="${OUT}/languages-gui" name german="${MODULE}/Fission180Tests/fixtures/german.user.cfg"
    echo "== [Fission 180] GUI: the same design in every language"
    rm -rf "${out}"
    mkdir -p "${out}"
    localedef -i de_DE -f UTF-8 "${out}/de_DE.UTF-8" 2>/dev/null
    for name in ${LANGUAGE_SCENARIOS}; do
        FISSION180_LANGUAGE=en FISSION180_KEEP_DESIGNS="${out}/en" \
            run_one_scenario "${MODULE}/Fission180Tests/gui/scenarios/${name}.py" "${name}" "${out}/english" "" &
        (
            if [ -d "${out}/de_DE.UTF-8" ]; then
                export LOCPATH="${out}" LC_ALL=de_DE.UTF-8 LANG=de_DE.UTF-8
            fi
            FISSION180_LANGUAGE=xx FISSION180_KEEP_DESIGNS="${out}/xx" SCENARIO_CFG="${german}" \
                FISSION180_TEST_FREECAD_IN=German \
                run_one_scenario "${MODULE}/Fission180Tests/gui/scenarios/${name}.py" "${name}" "${out}/other" ""
        ) || FAILED+=("gui in another language: ${name}")
        wait $! || FAILED+=("gui languages: ${name}")
    done
    python3 "${MODULE}/Fission180Tests/saved_design.py" "${out}/xx" "${out}/en" || FAILED+=("gui languages: the designs differ")
}

# Scenario tests (Fission180Tests/gui/scenarios/*.py, see harness.py): each one a
# person's workflow with real input; any error FreeCAD prints fails it.
#
# run_one_scenario FILE NAME OUTDIR LABEL: one run in a fresh profile; 0 when it passed.
run_one_scenario() {
    local file="$1" name="$2" out="$3" label="$4" profile rc=0 marker left ended=0
    mkdir -p "${out}"
    profile="$(mktemp -d)"
    cp -a "${TEMPLATE}/." "${profile}/"
    # A scenario that needs settings chosen before FreeCAD starts (a session that starts in
    # Neon Lights: neon_start_dark) brings them as Fission180Tests/fixtures/<name>.user.cfg.
    if [ -f "${MODULE}/Fission180Tests/fixtures/${name}.user.cfg" ]; then
        cp "${MODULE}/Fission180Tests/fixtures/${name}.user.cfg" "${profile}/user.cfg"
    fi
    [ -n "${SCENARIO_CFG:-}" ] && cp "${SCENARIO_CFG}" "${profile}/user.cfg"  # (run_gui_languages)
    # Through the launcher: a scenario that does not even load fails at once instead of
    # leaving FreeCAD open until the timeout. The harness ends a stuck step itself (with
    # what was on screen) long before this 15-minute kill (screenshots.sh, which waits for whole
    # films and path-traced pictures, gives more: FISSION180_SCENARIO_LIMIT_S).
    FREECAD_USER_HOME="${profile}" FISSION180_SCENARIO="${name}" FISSION180_SCENARIO_FILE="${file}" \
        FISSION180_SMOKE_OUT="${out}" XDG_CONFIG_HOME="$(own_documents "${profile}")" \
        timeout "${FISSION180_SCENARIO_LIMIT_S:-900}" "${PIN[@]}" xvfb-run -a -s "${FISSION180_XVFB_ARGS}" \
        "${FC_GUI[@]}" "${MODULE}/Fission180Tests/gui/scenario_launcher.py" \
        > "${out}/scenario-${name}.log" 2>&1 || ended=$?
    # (a crash after Fission 180 has closed: its marker is gone by then, only the exit code tells)
    [ "${ended}" -ge 128 ] && echo "  NOTE ${name}: the program ended with signal $((ended - 128)) as it closed"
    # what failed, step by step, in the job log; on CI also as ::error:: lines and in the
    # job summary, so the run page names the broken scenario without an artifact download
    python3 "${REPO}/tools/fission180/scenario_result.py" "${out}" "${name}" \
        ${label:+--attempt "${label}"} || rc=1
    # A FreeCAD that did not end cleanly (a crash at exit after the checks passed, or a
    # kill) leaves Fission 180's crash marker in its profile: name the scenario and keep the
    # marker, its crash log and Fission 180's recovery copies with the reports.
    for marker in "${profile}"/Fission180/crash/running-*.json; do
        [ -e "${marker}" ] || continue
        left="${out}/crash-left-by-${name}"
        mkdir -p "${left}"
        mv "${marker}" "${left}/"
        marker="$(basename "${marker}" .json)"
        mv "${profile}/Fission180/crash/session-${marker#running-}.log" "${left}/" 2>/dev/null || true
        # what Python's faulthandler wrote (the stack at a crash), in the job's own log
        if [ -s "${left}/session-${marker#running-}.log" ]; then
            head -n 80 "${left}/session-${marker#running-}.log" | cut -c1-300 | sed 's/^/    ! /'
        fi
        if compgen -G "${profile}/Fission180/recovery/*" > /dev/null; then
            mkdir -p "${left}/recovery"
            mv "${profile}"/Fission180/recovery/* "${left}/recovery/" 2>/dev/null || true
        fi
        echo "  FAIL ${name}: FreeCAD did not end cleanly (Fission 180's crash marker was left; see ${left})"
        if [ -n "${GITHUB_ACTIONS:-}" ]; then
            echo "::error title=Scenario ${name}::FreeCAD did not end cleanly (crash marker left; see ${left#"${OUT}"/} in the test-output artifact)"
        fi
        rc=2
    done
    rm -rf "${profile}"
    return "${rc}"
}

# --stress: FreeCAD and its X server share CPU core 0 with busy loops
start_stress() {
    PIN=()
    [ "${STRESS}" = 1 ] || return 0
    if ! command -v taskset >/dev/null; then
        echo "--stress needs taskset (util-linux)" >&2
        exit 2
    fi
    local i cpu="${FISSION180_STRESS_CPU:-0}"
    for i in $(seq 1 "${FISSION180_STRESS_LOAD:-2}"); do
        taskset -c "${cpu}" python3 -c 'while True: pass' &
        STRESS_PIDS+=($!)
    done
    PIN=(taskset -c "${cpu}")
    # FreeCAD gets about 1 / (loops + 1) of the core: speed limits in checks scale by it
    export FISSION180_SLOWDOWN=$(( ${#STRESS_PIDS[@]} + 1 ))
    echo "== [Fission 180] stress: FreeCAD pinned to CPU ${cpu} with ${#STRESS_PIDS[@]} busy loops"
}

stop_stress() {
    if [ ${#STRESS_PIDS[@]} -gt 0 ]; then
        kill "${STRESS_PIDS[@]}" 2>/dev/null
        wait "${STRESS_PIDS[@]}" 2>/dev/null
        STRESS_PIDS=()
    fi
    return 0
}

run_scenarios() {
    echo "== [Fission 180] GUI scenarios"
    need_freecad scenarios || return
    local dir="${MODULE}/Fission180Tests/gui/scenarios" file name round rc share="" again=""
    local -a chosen=() red=()
    local key="${GITHUB_SHA:-$(git -C "${REPO}" rev-parse HEAD 2>/dev/null)} ${FISSION180_PROGRAM_ID:-}"
    if [ "${SHARD_COUNT}" -gt 1 ]; then
        # shares that take about the same time (no share: a broken split must not pass)
        share="$(python3 "${REPO}/tools/fission180/scenario_shares.py" "${SHARD_INDEX}/${SHARD_COUNT}")"
        if [ -z "${share}" ]; then
            echo "== [Fission 180] the scenarios could not be divided (scenario_shares.py)"
            FAILED+=("scenarios (not divided)")
            return
        fi
    fi
    if [ -n "${RED_OF}" ]; then
        again="$(python3 "${REPO}/tools/fission180/red_again.py" read "${RED_OF}" "${key}" "${SHARD_INDEX}/${SHARD_COUNT}")"
        if [ -n "${again}" ]; then
            echo "== [Fission 180] only what was red the last time, the others were green on this commit: ${again//$'\n'/, }"
        else
            echo "== [Fission 180] no list of what was red the last time: the whole share"
        fi
    fi
    for file in "${dir}"/*.py; do
        name="$(basename "${file}" .py)"
        [ "${name}" = "__init__" ] && continue
        [ -n "${again}" ] && ! grep -qxF "${name}" <<< "${again}" && continue
        [ -n "${share}" ] && ! grep -qxF "${name}" <<< "${share}" && continue
        # --scenario a,b,c: those, in name order
        [ -n "${SCENARIO:-}" ] && [[ ",${SCENARIO}," != *",${name},"* ]] && continue
        chosen+=("${file}")
    done
    # a name with no file ran nothing and said "all passed" (2026-12-21)
    local wanted="${SCENARIO:-}"
    for name in ${wanted//,/ }; do
        if [ ! -f "${dir}/${name}.py" ]; then
            echo "== [Fission 180] there is no scenario called ${name}"
            FAILED+=("scenario ${name} (no such scenario)")
        fi
    done
    start_stress
    if [ "${REPEAT}" -gt 1 ]; then
        # every scenario REPEAT times, round after round (as REPEAT CI runs would), each run
        # in its own folder; then each scenario's pass count
        declare -A passes=()
        for round in $(seq 1 "${REPEAT}"); do
            echo "== [Fission 180] round ${round} of ${REPEAT}"
            for file in "${chosen[@]}"; do
                name="$(basename "${file}" .py)"
                if run_one_scenario "${file}" "${name}" "${OUT}/run-${round}" "run ${round} of ${REPEAT}"; then
                    passes[${name}]=$(( ${passes[${name}]:-0} + 1 ))
                else
                    passes[${name}]=${passes[${name}]:-0}
                fi
            done
        done
        echo "== [Fission 180] passes in ${REPEAT} runs"
        local table=("| Scenario | Passed |" "|---|---|")
        for file in "${chosen[@]}"; do
            name="$(basename "${file}" .py)"
            echo "  ${name}: ${passes[${name}]} of ${REPEAT}"
            table+=("| ${name} | ${passes[${name}]} of ${REPEAT} |")
            [ "${passes[${name}]}" -lt "${REPEAT}" ] && FAILED+=("scenario ${name} (${passes[${name}]} of ${REPEAT})")
        done
        if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
            {
                echo "#### Scenario passes in ${REPEAT} runs$([ "${STRESS}" = 1 ] && echo ' (under --stress)')"
                echo
                printf '%s\n' "${table[@]}"
                echo
            } >> "${GITHUB_STEP_SUMMARY}"
        fi
    else
        for file in "${chosen[@]}"; do
            name="$(basename "${file}" .py)"
            run_one_scenario "${file}" "${name}" "${OUT}" ""
            rc=$?
            [ "${rc}" -eq 0 ] && continue
            red+=("${name}")
            # Once more in a fresh profile, only to say FLAKY (passes the second time: a race
            # in the test or the app to fix) or FAILED (fails twice). The job stays red
            # either way: a retry never turns a scenario green.
            echo "  ${name}: once more in a fresh profile, to tell a flaky test from a failing one"
            if run_one_scenario "${file}" "${name}" "${OUT}/second-run" "second run"; then
                echo "  ${name}: FLAKY (failed, then passed)"
                FAILED+=("scenario ${name} (FLAKY: failed, then passed)")
                [ -n "${GITHUB_STEP_SUMMARY:-}" ] && echo "**FLAKY** \`${name}\`: failed, then passed in a fresh profile. A race to fix; the job stays red." >> "${GITHUB_STEP_SUMMARY}"
            else
                echo "  ${name}: FAILED (twice)"
                FAILED+=("scenario ${name} (FAILED twice)")
                [ -n "${GITHUB_STEP_SUMMARY:-}" ] && echo "**FAILED** \`${name}\`: failed twice." >> "${GITHUB_STEP_SUMMARY}"
            fi
        done
        [ -z "${SCENARIO:-}" ] && python3 "${REPO}/tools/fission180/red_again.py" write \
            "${OUT}/scenarios_red.json" "${key}" "${SHARD_INDEX}/${SHARD_COUNT}" "${red[@]}"
    fi
    if [ "${#chosen[@]}" -eq 0 ] && { [ -z "${SCENARIO:-}" ] || [ "${SHARD_COUNT}" -le 1 ]; }; then
        echo "== [Fission 180] no scenario ran"
        FAILED+=("scenarios (none ran)")
    fi
    stop_stress
}

case "${ONLY}" in
    unit) run_unit ;;
    golden) run_golden ;;
    headless) run_headless ;;
    sim) run_sim ;;
    recognize) run_recognize ;;
    speed) run_speed ;;
    freecad) run_freecad ;;
    gui) run_gui ;;
    gui-base) run_gui_base ;;
    languages) run_languages; run_gui_languages ;;
    scenarios) run_scenarios ;;
    base) run_unit; run_golden; run_headless; run_sim; run_gui_base ;;
    checks) run_golden; run_headless; run_sim; run_gui_base ;;
    "") run_unit; run_golden; run_headless; run_sim; run_gui ;;
    *) echo "--only must be unit, golden, headless, sim, recognize, speed, freecad, languages, gui, gui-base, scenarios, base or checks" >&2; exit 2 ;;
esac

echo "== [Fission 180] reports in ${OUT}"
if [ ${#FAILED[@]} -gt 0 ]; then
    echo "== [Fission 180] FAILED: ${FAILED[*]}"
    if [ -n "${GITHUB_ACTIONS:-}" ]; then
        # The parts that are not scenarios (their own ::error:: lines came with them) named
        # on the run page too; the job summary gets the whole list.
        for part in "${FAILED[@]}"; do
            case "${part}" in scenario*) ;; *) echo "::error title=Fission 180 tests::${part} failed (its log is in the job output above)" ;; esac
        done
        if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
            {
                echo "#### Failed in this part"
                echo
                for part in "${FAILED[@]}"; do echo "- ${part}"; done
                echo
            } >> "${GITHUB_STEP_SUMMARY}"
        fi
    fi
    exit 1
fi
echo "== [Fission 180] all passed"
