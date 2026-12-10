#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Checks the VR view (experimental-vr) on Linux without a headset:
#   1. the hand math's unit tests (src/Mod/Fission180XR/tests/test_xr_math.cpp);
#   2. the module Fission180XR built for this machine against the FreeCAD AppImage's own Coin
#      (tools/fission180/get_freecad.sh), with Khronos' loader from src/3rdParty/OpenXR-SDK;
#   3. a real FreeCAD window (xvfb, GLX) with Monado as the OpenXR runtime: its simulated
#      headset and its null compositor (no screen, no GPU: Mesa's llvmpipe and lavapipe):
#      Fission180Tests/gui/vr_gui.py presses View's VR button and looks at the left eye.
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
        mesa-vulkan-drivers libgl-dev libx11-dev python3-dev cmake g++ xvfb xauth libgl1-mesa-dri >/dev/null
fi
OUT="${1:-${REPO}/.fission180-cache/xr-check}"
mkdir -p "${OUT}"
OUT="$(cd "${OUT}" && pwd)"
FREECAD_DIR="${REPO}/.fission180-cache/freecad"
APPDIR="${FREECAD_DIR}/squashfs-root"
FAILED=()

echo "[Fission 180] xr_check: 1. the hand math"
if g++ -std=c++17 -Wall -Wextra -o "${OUT}/test_xr_math" "${REPO}/src/Mod/Fission180XR/tests/test_xr_math.cpp" \
    && "${OUT}/test_xr_math" > "${OUT}/math.log"; then
    tail -1 "${OUT}/math.log"
else
    cat "${OUT}/math.log" 2>/dev/null
    FAILED+=("hand math")
fi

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
if cmake -S "${BUILD}" -B "${BUILD}/b" -DCMAKE_BUILD_TYPE=RelWithDebInfo \
        -DCOIN3D_LIBRARIES="${APPDIR}/usr/lib/libCoin.so.80" -DCOIN3D_INCLUDE_DIRS=/usr/include > "${OUT}/cmake.log" 2>&1 \
    && cmake --build "${BUILD}/b" -j"$(nproc)" > "${OUT}/build.log" 2>&1; then
    echo "[Fission 180] xr_check: built ${BUILD}/b/xr/Fission180XR.so"
else
    tail -30 "${OUT}/cmake.log" "${OUT}/build.log"
    FAILED+=("build")
fi

echo "[Fission 180] xr_check: 3. FreeCAD with a pretend headset"
if [ ${#FAILED[@]} -eq 0 ]; then
    export XDG_RUNTIME_DIR="${OUT}/runtime"
    mkdir -p "${XDG_RUNTIME_DIR}" && chmod 700 "${XDG_RUNTIME_DIR}"
    rm -rf "${XDG_RUNTIME_DIR}"/monado* 2>/dev/null
    # (monado-service watches its standard input: a pipe, never /dev/null, which epoll refuses)
    mkfifo "${XDG_RUNTIME_DIR}/monado-stdin"
    XRT_COMPOSITOR_NULL=1 SIMULATED_ENABLE=1 XRT_LOG=warning monado-service \
        < "${XDG_RUNTIME_DIR}/monado-stdin" > "${OUT}/monado.log" 2>&1 &
    MONADO=$!
    exec 9> "${XDG_RUNTIME_DIR}/monado-stdin"  # (held open until the end: no EOF for Monado)
    sleep 3
    PROFILE="$(mktemp -d)"
    mkdir -p "${PROFILE}/Mod"
    ln -s "${REPO}/src/Mod/Fission180" "${PROFILE}/Mod/Fission180"
    source "${REPO}/tools/fission180/gui_env.sh"
    export FISSION180_NO_INTERNET=1
    rm -f "${OUT}/vr.json"
    # GLX, not EGL: OpenXR's Linux OpenGL binding takes a GLX context.
    FREECAD_USER_HOME="${PROFILE}" QT_XCB_GL_INTEGRATION=xcb_glx FISSION180_SMOKE_OUT="${OUT}" \
        FISSION180_XR_PATH="${BUILD}/b/xr" XR_RUNTIME_JSON="${XR_RUNTIME_JSON:-/usr/share/openxr/1/openxr_monado.json}" \
        timeout 300 xvfb-run -a -s "${FISSION180_XVFB_ARGS:--screen 0 1600x1000x24}" \
        "${APPDIR}/AppRun" "${REPO}/src/Mod/Fission180/Fission180Tests/gui/vr_gui.py" > "${OUT}/vr.log" 2>&1
    exec 9>&-
    kill "${MONADO}" 2>/dev/null
    wait "${MONADO}" 2>/dev/null
    rm -rf "${PROFILE}"
    grep -aoE "\[Fission 180\] (vr |VR ).*" "${OUT}/vr.log"
    if grep -aq "Traceback (most recent call last)" "${OUT}/vr.log"; then
        grep -a -A 8 "Traceback (most recent call last)" "${OUT}/vr.log" | head -40
        FAILED+=("Python errors")
    fi
    python3 -c "import json,sys; sys.exit(0 if json.load(open(sys.argv[1]))['passed'] else 1)" "${OUT}/vr.json" 2>/dev/null \
        || FAILED+=("VR in FreeCAD (see ${OUT}/vr.log, ${OUT}/monado.log)")
fi

if [ ${#FAILED[@]} -gt 0 ]; then
    echo "[Fission 180] xr_check: FAILED: ${FAILED[*]}"
    exit 1
fi
echo "[Fission 180] xr_check: passed (pictures in ${OUT})"
