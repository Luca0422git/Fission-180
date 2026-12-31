#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Checks VR (beta; the VR line experimental-vr until 0.1.0-beta.4.5.0) on Linux without a headset:
#   1. the C++ module's vector maths unit tests (src/Mod/Fission180XR/tests/test_xr_math.cpp), and those
#      of the picture kept moving while Fission computes: whose turn it is with the headset
#      (test_xr_turn.cpp, also under ThreadSanitizer), the kept picture's shape (test_xr_still.cpp) and
#      its drawing with OpenGL ES 3 against a made-up room's true picture (still_check.cpp, no window);
#   2. the module Fission180XR built for this machine against the FreeCAD AppImage's own Coin
#      (tools/fission180/get_freecad.sh), with Khronos' loader from src/3rdParty/OpenXR-SDK;
#   3. a real FreeCAD window (xvfb, GLX) with Monado as the OpenXR runtime: its simulated
#      headset and its null compositor (no screen, no GPU: Mesa's llvmpipe and lavapipe):
#      3a. the module's own API (Fission180Tests/gui/xr_api_gui.py drives Fission180XR
#          directly: a room of its own, wait / render, info, background, haptic, stop / start),
#          with Monado's simulated controllers too (Khronos' simple controller: the hands' input);
#      3b. the VR view in Fission (Fission180Tests/gui/vr_gui.py: the VR button, the left eye);
#      3c. the same with the picture kept moving while Fission computes (vr_keep_gui.py), and
#          the module's second thread on its own, every frame it submits looked at, 200 short
#          computings in a row (src/Mod/Fission180XR/tests/keeper_check.cpp: keeper.log).
#      Each gets a fresh Monado and its own log and result (xr_api.log / .json, vr.log / .json);
#      the summary says which passed;
#   4. Quest mode (Fission as it runs on the Quest: VR the only screen, one OpenGL context) with
#      the pretend headset in Python: tools/fission180/android/quest_mode_check.sh (its logs in
#      OUT_DIR/quest-mode/fake/). It needs no module build, so it runs even when 2 failed;
#   5. flat mode (the same app on a phone: no VR runtime, Fission's window on the screen, one
#      OpenGL context): tools/fission180/android/flat_mode_check.sh (OUT_DIR/flat-mode/phone/);
#   6. pictures drawn the old OpenGL way (glDrawPixels: FreeCAD's constraint icons, Coin's labels)
#      through the phone's gl4es on Mesa's OpenGL ES: tools/fission180/android/gl4es_pixels_check.py
#      (black boxes on a phone, 2026-12-14; needs the Linux gl4es of quest_spike/build_linux.sh);
#   7. display lists that call display lists (Coin's render caches) through the same gl4es: the called
#      list keeps its own buffers when the caller is freed: tools/fission180/android/gl4es_lists_check.py
#      (VR's controllers on the Quest: stray polygons, then no housings, 2026-12-15);
#   8. every character Fission shows drawn by Qt's own Android font lookup with Android 14's fonts,
#      not a box: tools/fission180/android/android_fonts_check.sh (OUT_DIR/android-fonts/: before
#      and after Fission's fonts; boxes for the backspace key and the ribbon's triangles on phones,
#      2026-12-15). Skipped where the Linux Qt kit or the qtbase source of the Android build is
#      missing; fetches Android 14's fonts once (the emulator image, 705 MB).
#
#   tools/fission180/xr_check.sh [--install] [OUT_DIR]
#
# --install: the Ubuntu 24.04 packages first (monado-service, Coin's headers, Vulkan on the CPU).
# What it cannot check: Windows' WGL binding, Virtual Desktop and a real Quest 3 (Luca does).
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
if [ "${1:-}" = "--install" ]; then
    shift
    sudo=""; [ "$(id -u)" = 0 ] || sudo=sudo
    DEBIAN_FRONTEND=noninteractive ${sudo} apt-get install -y -qq monado-service libcoin-dev \
        mesa-vulkan-drivers libgl-dev libegl-dev libgles-dev libx11-dev python3-dev cmake g++ xvfb xauth libgl1-mesa-dri >/dev/null
fi
case "${1:-}" in -*) echo "usage: xr_check.sh [--install] [OUT_DIR]" >&2; exit 2 ;; esac
OUT="${1:-${REPO}/.fission180-cache/xr-check}"
mkdir -p -- "${OUT}" || exit 2
OUT="$(cd -- "${OUT}" && pwd)" || exit 2   # (an empty OUT wrote its files into /)
SHORT_RUNTIME=""   # (run_with_headset: Monado's folder when OUT is too long for its socket)
trap '[ -z "${SHORT_RUNTIME}" ] || rm -rf "${SHORT_RUNTIME}"' EXIT
FREECAD_DIR="${REPO}/.fission180-cache/freecad"
APPDIR="${FREECAD_DIR}/squashfs-root"
FAILED=()

echo "[Fission 180] xr_check: 1. the vector maths"
if g++ -std=c++17 -Wall -Wextra -o "${OUT}/test_xr_math" "${REPO}/src/Mod/Fission180XR/tests/test_xr_math.cpp" \
    && "${OUT}/test_xr_math" > "${OUT}/math.log"; then
    tail -1 "${OUT}/math.log"
else
    cat "${OUT}/math.log" 2>/dev/null
    FAILED+=("1. the vector maths")
fi
XR="${REPO}/src/Mod/Fission180XR"
# small NAME LABEL COMPILER_ARGUMENTS...: builds a check of its own and runs it
small() {
    local name="$1" label="$2"
    shift 2
    if g++ -std=c++17 -Wall -Wextra -o "${OUT}/${name}" "$@" > "${OUT}/${name}.log" 2>&1 \
        && "${RUN[@]}" "${OUT}/${name}" >> "${OUT}/${name}.log" 2>&1; then
        echo "[Fission 180] xr_check: 1. ${label}: passed"
    else
        grep -vE "^ok" "${OUT}/${name}.log" | tail -20
        FAILED+=("1. ${label}")
    fi
}
RUN=(env)
small test_xr_turn "whose turn it is" -pthread "${XR}/tests/test_xr_turn.cpp"
# (setarch -R: ThreadSanitizer cannot live with this kernel's random addresses)
RUN=(setarch -R)
small test_xr_turn_tsan "whose turn it is (ThreadSanitizer)" -g -O1 -fsanitize=thread -pthread "${XR}/tests/test_xr_turn.cpp"
RUN=(env)
small test_xr_still "the kept picture's shape" "${XR}/tests/test_xr_still.cpp"
RUN=(env EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1)
small still_check "the kept picture drawn" -O2 "${XR}/tests/still_check.cpp" "${XR}/xr_still.cpp" "${XR}/xr_gl3.cpp" -lEGL

echo "[Fission 180] xr_check: 2. the module"
[ -x "${APPDIR}/AppRun" ] || "${REPO}/tools/fission180/get_freecad.sh" "${FREECAD_DIR}"
BUILD="${OUT}/build"
mkdir -p "${BUILD}"
cat > "${BUILD}/CMakeLists.txt" <<EOF
cmake_minimum_required(VERSION 3.22)
project(Fission180XRCheck C CXX)
set(FISSION180_XR_STANDALONE ON)
add_subdirectory("${REPO}/src/Mod/Fission180XR" xr)
EOF
BUILT=0
if cmake -S "${BUILD}" -B "${BUILD}/b" -DCMAKE_BUILD_TYPE=RelWithDebInfo \
        -DFISSION180_XR_KEEPER_CHECK=ON \
        -DCOIN3D_LIBRARIES="${APPDIR}/usr/lib/libCoin.so.80" -DCOIN3D_INCLUDE_DIRS=/usr/include > "${OUT}/cmake.log" 2>&1 \
    && cmake --build "${BUILD}/b" -j"$(nproc)" > "${OUT}/build.log" 2>&1; then
    echo "[Fission 180] xr_check: built ${BUILD}/b/xr/Fission180XR.so"
    BUILT=1
else
    tail -30 "${OUT}/cmake.log" "${OUT}/build.log"
    FAILED+=("2. the module (build)")
fi

# start_monado NAME [VARIABLE=VALUE...]: a fresh Monado (its log: ${OUT}/monado-NAME.log), ${MONADO} its
# process, its standard input held open as file 9; stop_monado ends it.
start_monado() {
    local name="$1"
    shift
    export XDG_RUNTIME_DIR="${OUT}/runtime"
    # Monado's socket, <XDG_RUNTIME_DIR>/monado_comp_ipc, must fit a Unix socket's path (108 bytes
    # with its end): with a long OUT, monado-service and FreeCAD's OpenXR client abort ("buffer
    # overflow detected", FreeCAD exit code 134). Then a short folder in /tmp, removed at the end.
    if [ "${#XDG_RUNTIME_DIR}" -gt 90 ]; then
        [ -n "${SHORT_RUNTIME:-}" ] || SHORT_RUNTIME="$(mktemp -d /tmp/f180-xr-XXXXXX)"
        XDG_RUNTIME_DIR="${SHORT_RUNTIME}"
    fi
    mkdir -p "${XDG_RUNTIME_DIR}" && chmod 700 "${XDG_RUNTIME_DIR}"
    rm -rf "${XDG_RUNTIME_DIR}"/monado* 2>/dev/null
    # (monado-service watches its standard input: a pipe, never /dev/null, which epoll refuses)
    mkfifo "${XDG_RUNTIME_DIR}/monado-stdin"
    XRT_COMPOSITOR_NULL=1 SIMULATED_ENABLE=1 XRT_LOG=warning env "$@" monado-service \
        < "${XDG_RUNTIME_DIR}/monado-stdin" > "${OUT}/monado-${name}.log" 2>&1 &
    MONADO=$!
    exec 9> "${XDG_RUNTIME_DIR}/monado-stdin"  # (held open until the end: no EOF for Monado)
    sleep 3
}
stop_monado() {
    exec 9>&-
    kill "${MONADO}" 2>/dev/null
    wait "${MONADO}" 2>/dev/null
}
RUNTIME_JSON="${XR_RUNTIME_JSON:-/usr/share/openxr/1/openxr_monado.json}"

# run_with_headset NAME SCRIPT [CONTROLLERS [EYE_PERCENT]]: SCRIPT in a real FreeCAD window with a
# fresh Monado (its pretend headset) as the OpenXR runtime. CONTROLLERS: Monado's simulated
# controllers of that kind in both hands ("simple"; none when empty), told to the script in
# FISSION180_XR_CONTROLLERS. EYE_PERCENT: the eye pictures that many percent of Monado's 128 x 128
# (its most: 200, 256 x 256). FreeCAD's output goes to ${OUT}/NAME.log, Monado's to
# ${OUT}/monado-NAME.log; the script writes its result to ${OUT}/NAME.json.
run_with_headset() {
    local name="$1" script="$2" controllers="${3:-}" eye="${4:-}"
    local monado_env=() eye_env=()
    [ -n "${controllers}" ] && monado_env=(SIMULATED_LEFT="${controllers}" SIMULATED_RIGHT="${controllers}")
    [ -n "${eye}" ] && eye_env=(OXR_VIEWPORT_SCALE_PERCENTAGE="${eye}")
    start_monado "${name}" ${monado_env[@]+"${monado_env[@]}"}
    local profile
    profile="$(mktemp -d)"
    mkdir -p "${profile}/Mod"
    ln -s "${REPO}/src/Mod/Fission180" "${profile}/Mod/Fission180"
    rm -f "${OUT}/${name}.json"
    # GLX, not EGL: OpenXR's Linux OpenGL binding takes a GLX context.
    FREECAD_USER_HOME="${profile}" QT_XCB_GL_INTEGRATION=xcb_glx FISSION180_SMOKE_OUT="${OUT}" \
        FISSION180_XR_CONTROLLERS="${controllers}" \
        FISSION180_XR_PATH="${BUILD}/b/xr" XR_RUNTIME_JSON="${RUNTIME_JSON}" \
        env ${eye_env[@]+"${eye_env[@]}"} timeout 900 xvfb-run -a -s "${FISSION180_XVFB_ARGS:--screen 0 1600x1000x24}" \
        "${APPDIR}/AppRun" "${script}" > "${OUT}/${name}.log" 2>&1
    stop_monado
    rm -rf "${profile}"
}

# report NAME LABEL PATTERN: the test's own lines ("[Fission 180] PATTERN..."), any Python
# error, and whether it passed (its NAME.json says so and no Python error was printed).
report() {
    local name="$1" label="$2" pattern="$3" ok=1
    grep -aoE "\[Fission 180\] ${pattern}.*" "${OUT}/${name}.log"
    if grep -aq "Traceback (most recent call last)" "${OUT}/${name}.log"; then
        grep -a -A 8 "Traceback (most recent call last)" "${OUT}/${name}.log" | head -40
        ok=0
    fi
    python3 -c "import json,sys; sys.exit(0 if json.load(open(sys.argv[1]))['passed'] else 1)" "${OUT}/${name}.json" \
        2>/dev/null || ok=0
    if [ "${ok}" = 1 ]; then
        echo "[Fission 180] xr_check: ${label}: passed"
    else
        echo "[Fission 180] xr_check: ${label}: FAILED (see ${OUT}/${name}.log, ${OUT}/monado-${name}.log)"
        FAILED+=("${label}")
    fi
}

echo "[Fission 180] xr_check: 3. FreeCAD with a pretend headset"
if [ "${BUILT}" = 1 ]; then
    source "${REPO}/tools/fission180/gui_env.sh"
    export FISSION180_NO_INTERNET=1
    GUI="${REPO}/src/Mod/Fission180/Fission180Tests/gui"

    echo "[Fission 180] xr_check: 3a. the module API"
    run_with_headset xr_api "${GUI}/xr_api_gui.py" simple
    report xr_api "3a. the module API" "xr api "

    echo "[Fission 180] xr_check: 3b. the VR view"
    # (256 x 256 eyes: a drag arrow is a few eye pixels, not one)
    run_with_headset vr "${GUI}/vr_gui.py" "" 200
    report vr "3b. the VR view" "(vr |VR )"

    echo "[Fission 180] xr_check: 3c. the picture kept moving while Fission computes"
    run_with_headset vr_keep "${GUI}/vr_keep_gui.py" "" 200
    report vr_keep "3c. the picture kept moving" "(vr_keep |VR )"
    start_monado keeper
    if XR_RUNTIME_JSON="${RUNTIME_JSON}" LIBGL_ALWAYS_SOFTWARE=1 KEEPER_OUT="${OUT}" timeout 600 \
        xvfb-run -a -s "-screen 0 800x600x24" "${BUILD}/b/xr/keeper_check" 200 > "${OUT}/keeper.log" 2>&1; then
        grep -aE "^     " "${OUT}/keeper.log"
        echo "[Fission 180] xr_check: 3c. the second thread, frame by frame: passed"
    else
        grep -aE "^(FAIL|     )" "${OUT}/keeper.log"
        echo "[Fission 180] xr_check: 3c. the second thread, frame by frame: FAILED (see ${OUT}/keeper.log)"
        FAILED+=("3c. the second thread, frame by frame")
    fi
    stop_monado
else
    echo "[Fission 180] xr_check: 3a to 3c skipped (no module)"
    FAILED+=("3a. the module API (not run)" "3b. the VR view (not run)" "3c. the picture kept moving (not run)")
fi

echo "[Fission 180] xr_check: 4. Quest mode with the pretend headset"
if "${REPO}/tools/fission180/android/quest_mode_check.sh" "${OUT}/quest-mode"; then
    echo "[Fission 180] xr_check: 4. Quest mode: passed"
else
    echo "[Fission 180] xr_check: 4. Quest mode: FAILED (see ${OUT}/quest-mode/fake/quest_mode.log)"
    FAILED+=("4. Quest mode")
fi

echo "[Fission 180] xr_check: 5. flat mode on a pretend phone (no VR runtime)"
if "${REPO}/tools/fission180/android/flat_mode_check.sh" "${OUT}/flat-mode"; then
    echo "[Fission 180] xr_check: 5. flat mode: passed"
else
    echo "[Fission 180] xr_check: 5. flat mode: FAILED (see ${OUT}/flat-mode/phone/flat_mode.log)"
    FAILED+=("5. flat mode")
fi

echo "[Fission 180] xr_check: 6. pictures through the phone's gl4es (glDrawPixels: icons, labels)"
mkdir -p "${OUT}/gl4es-pixels"
if python3 -I "${REPO}/tools/fission180/android/gl4es_pixels_check.py" > "${OUT}/gl4es-pixels/check.log" 2>&1; then
    grep -E "^frame|SKIP|gl4es_pixels_check" "${OUT}/gl4es-pixels/check.log"
    if grep -q "^SKIP" "${OUT}/gl4es-pixels/check.log"; then
        echo "[Fission 180] xr_check: 6. pictures through gl4es: skipped (a piece is missing here: see above)"
    else
        echo "[Fission 180] xr_check: 6. pictures through gl4es: passed"
    fi
else
    grep -E "^frame|gl4es_pixels_check|Error" "${OUT}/gl4es-pixels/check.log" | head -5
    echo "[Fission 180] xr_check: 6. pictures through gl4es: FAILED (see ${OUT}/gl4es-pixels/check.log)"
    FAILED+=("6. pictures through gl4es")
fi

echo "[Fission 180] xr_check: 7. display lists calling display lists through gl4es (Coin's caches)"
mkdir -p "${OUT}/gl4es-lists"
if python3 -I "${REPO}/tools/fission180/android/gl4es_lists_check.py" > "${OUT}/gl4es-lists/check.log" 2>&1; then
    grep -E "^step|SKIP|gl4es_lists_check" "${OUT}/gl4es-lists/check.log"
    if grep -q "^SKIP" "${OUT}/gl4es-lists/check.log"; then
        echo "[Fission 180] xr_check: 7. display lists through gl4es: skipped (a piece is missing here: see above)"
    else
        echo "[Fission 180] xr_check: 7. display lists through gl4es: passed"
    fi
else
    grep -E "^step|gl4es_lists_check|Error" "${OUT}/gl4es-lists/check.log" | head -8
    echo "[Fission 180] xr_check: 7. display lists through gl4es: FAILED (see ${OUT}/gl4es-lists/check.log)"
    FAILED+=("7. display lists through gl4es")
fi

echo "[Fission 180] xr_check: 8. every character Fission shows, through Qt's Android font lookup"
"${REPO}/tools/fission180/android/android_fonts_check.sh" "${OUT}/android-fonts"
case $? in
    0) echo "[Fission 180] xr_check: 8. characters on Android: passed" ;;
    77) echo "[Fission 180] xr_check: 8. characters on Android: skipped (a piece is missing here: see above)" ;;
    *) echo "[Fission 180] xr_check: 8. characters on Android: FAILED (see ${OUT}/android-fonts/probe.log)"
       FAILED+=("8. characters on Android") ;;
esac

if [ ${#FAILED[@]} -gt 0 ]; then
    joined="$(printf '%s, ' "${FAILED[@]}")"
    echo "[Fission 180] xr_check: FAILED: ${joined%, }"
    exit 1
fi
echo "[Fission 180] xr_check: passed (pictures in ${OUT})"
