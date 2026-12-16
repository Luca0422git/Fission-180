#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 VR for the Quest: builds src/Mod/Fission180XR standalone for Android (arm64-v8a,
# API 29, NDK r26b, libc++_shared: tools/fission180/android/deps/common.sh) and checks it.
#   src/Mod/Fission180XR/tests/android_check.sh [OUT_DIR]     (default .fission180-cache/quest-native/fission180xr-android)
#
# Inputs (defaults: the Android prefix .fission180-cache/android/prefix/arm64-v8a, as FreeCAD's
# Android build uses it; each can be given in the environment):
#   gl4es                the prefix's package lib/cmake/Fission180GL4ES (tools/fission180/android/deps/coin-gl4es),
#                        found by the module's CMakeLists.txt with find_package; or W1's spike tree with
#   F180_GL4ES_DIR       gl4es built with F180_GL_NAMES (include/, lib/libgl4es_f180.so) and
#   F180_GL_NAMES_H      its f180_gl_names.h (then Coin defaults to W1's spike Coin too)
#   F180_COIN_PREFIX     Coin compiled with that gl4es' header (include/, lib/libCoin.so); default: the
#                        prefix's Coin, found with find_package(Coin) (lib/cmake/Coin-4.0.9)
#   F180_OPENXR_ANDROID  Khronos' OpenXR loader for Android 1.1.49 (lib/libopenxr_loader.so, from the AAR);
#                        default: W1's (tools/fission180/quest_spike/build_apk.sh), the prefix has none yet
#   Qt 6.8.3 for Android + host Qt: .fission180-cache/android/qt/6.8.3 (tools/fission180/android/deps/qt-pyside)
#   Python 3.11 for Android: the prefix's (tools/fission180/android/deps/python: include/python3.11,
#                        lib/libpython3.11.so), else Chaquopy's target 3.11.14-0 from Maven Central
#                        (sha256 pinned; dependencies.md 1.1)
# Checks: the picture format choice (tests/test_xr_format.cpp, on this machine); the build (with the
# GL gate, android_gl_gate.cmake, after the link); every file AArch64; no plain gl*/glX*/glu*
# import; NEEDED holds only names (no build-machine path); PyInit_Fission180XR exported; every
# NEEDED library is one the APK carries or an NDK system library.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../../../.." && pwd)"
# shellcheck source=../../../../tools/fission180/android/deps/common.sh
source "${REPO}/tools/fission180/android/deps/common.sh"
OUT="${1:-${REPO}/.fission180-cache/quest-native/fission180xr-android}"
mkdir -p "${OUT}"
OUT="$(cd "${OUT}" && pwd)"
SPIKE="${REPO}/.fission180-cache/quest-spike/build/android"
OPENXR="${F180_OPENXR_ANDROID:-${SPIKE}/openxr}"
QT="${F180_ANDROID}/qt/6.8.3"
NM="${F180_LLVM}/bin/llvm-nm"
READELF="${F180_LLVM}/bin/llvm-readelf"
NEEDS=("${OPENXR}/lib/libopenxr_loader.so" "${QT}/android_arm64_v8a/lib/cmake/Qt6/Qt6Config.cmake" "${QT}/gcc_64/bin/qmake")
if [ -n "${F180_GL4ES_DIR:-}" ] || [ -n "${F180_GL_NAMES_H:-}" ]; then
    # W1's spike tree (both named), with W1's Coin unless another is named
    GL_ARGS=(-DF180_GL4ES_DIR="${F180_GL4ES_DIR:-}" -DF180_GL_NAMES_H="${F180_GL_NAMES_H:-}")
    NEEDS+=("${F180_GL4ES_DIR:-F180_GL4ES_DIR}/lib/libgl4es_f180.so" "${F180_GL_NAMES_H:-F180_GL_NAMES_H}")
    COIN="${F180_COIN_PREFIX:-${SPIKE}/prefix}"
    f180_log "android_check: gl4es from W1's tree ${F180_GL4ES_DIR:-?}"
else
    # the prefix's package (-U: a build tree configured with the spike tree before forgets it)
    GL_ARGS=(-UF180_GL4ES_DIR -UF180_GL_NAMES_H)
    NEEDS+=("${F180_PREFIX}/lib/cmake/Fission180GL4ES/Fission180GL4ESConfig.cmake" "${F180_PREFIX}/lib/libgl4es_f180.so"
            "${F180_PREFIX}/include/f180_gl_names.h")
    COIN="${F180_COIN_PREFIX:-}"
    f180_log "android_check: gl4es from the prefix's package Fission180GL4ES"
fi
if [ -n "${COIN}" ]; then
    COIN_ARGS=(-DCOIN3D_LIBRARIES="${COIN}/lib/libCoin.so" -DCOIN3D_INCLUDE_DIRS="${COIN}/include")
    NEEDS+=("${COIN}/lib/libCoin.so")
else
    # find_package(Coin) in the prefix (CMAKE_FIND_ROOT_PATH), as FreeCAD's Android build
    COIN_ARGS=(-UCOIN3D_LIBRARIES -UCOIN3D_INCLUDE_DIRS)
    NEEDS+=("${F180_PREFIX}/lib/libCoin.so" "${F180_PREFIX}/lib/cmake/Coin-4.0.9/coin-config.cmake")
fi
for need in "${NEEDS[@]}"; do
    [ -e "${need}" ] || { f180_log "android_check: missing ${need} (build the prefix / W1's APK / fetch Qt first)"; exit 1; }
done

# The picture format choice (xr_format.h), on this machine.
FAILED=0
if g++ -std=c++17 -Wall -Wextra -Werror -o "${OUT}/test_xr_format" "${REPO}/src/Mod/Fission180XR/tests/test_xr_format.cpp" \
    && "${OUT}/test_xr_format" > "${OUT}/format.log"; then
    f180_log "android_check: picture format choice: $(tail -1 "${OUT}/format.log")"
else
    cat "${OUT}/format.log" 2>/dev/null
    f180_log "android_check: FAILED: the picture format choice (tests/test_xr_format.cpp)"
    FAILED=1
fi

# Python 3.11 for Android
if [ -f "${F180_PREFIX}/include/python3.11/Python.h" ] && [ -f "${F180_PREFIX}/lib/libpython3.11.so" ]; then
    PY_INCLUDE="${F180_PREFIX}/include/python3.11"
    PY_LIBDIR="${F180_PREFIX}/lib"
    f180_log "android_check: Python from the prefix (W2)"
else
    ZIP="${OUT}/dl/target-3.11.14-0-arm64-v8a.zip"
    f180_fetch "https://repo1.maven.org/maven2/com/chaquo/python/target/3.11.14-0/target-3.11.14-0-arm64-v8a.zip" \
        "${ZIP}" b92651286e61d3e72b8fcb23289d6a2eb243b9c2b8ee7bde9a350f8923e481a1
    PY="${OUT}/python"  # (its own folder: an untrusted archive's contents)
    if [ ! -f "${PY}/include/python3.11/Python.h" ]; then
        rm -rf "${PY}" && mkdir -p "${PY}"
        unzip -q -o "${ZIP}" 'include/python3.11/*' 'jniLibs/arm64-v8a/libpython3.11.so' -d "${PY}"
    fi
    PY_INCLUDE="${PY}/include/python3.11"
    PY_LIBDIR="${PY}/jniLibs/arm64-v8a"
    f180_log "android_check: Python from Chaquopy's target 3.11.14-0 (no Python in the prefix yet)"
fi

BUILD="${OUT}/build"
mkdir -p "${BUILD}"
cat > "${BUILD}/CMakeLists.txt" <<EOF
cmake_minimum_required(VERSION 3.22)
project(Fission180XRAndroid C CXX)
set(FISSION180_XR_STANDALONE ON)
add_subdirectory("${REPO}/src/Mod/Fission180XR" xr)
EOF
f180_log "android_check: configuring"
cmake -S "${BUILD}" -B "${BUILD}/b" "${F180_CMAKE_ARGS[@]}" \
    -DCMAKE_FIND_ROOT_PATH="${F180_PREFIX};${QT}/android_arm64_v8a" \
    -DQt6_DIR="${QT}/android_arm64_v8a/lib/cmake/Qt6" -DQT_HOST_PATH="${QT}/gcc_64" \
    "${GL_ARGS[@]}" -DF180_OPENXR_ANDROID="${OPENXR}" "${COIN_ARGS[@]}" \
    -DF180_PYTHON_INCLUDE_DIR="${PY_INCLUDE}" -DF180_PYTHON_LIBRARY_DIR="${PY_LIBDIR}" \
    > "${OUT}/cmake.log" 2>&1 || { tail -40 "${OUT}/cmake.log"; exit 1; }
f180_log "android_check: building (-j${F180_JOBS})"
grep -a "\[Fission 180\]" "${OUT}/cmake.log" | sed 's/^-- //' || true
cmake --build "${BUILD}/b" -j"${F180_JOBS}" > "${OUT}/build.log" 2>&1 || { tail -60 "${OUT}/build.log"; exit 1; }
LIB="${BUILD}/b/xr/Fission180XR.so"
# (the gate also runs after each link; here again, also when nothing had to be rebuilt)
cmake -DNM="${NM}" -DLIBRARY="${LIB}" -P "${REPO}/src/Mod/Fission180XR/android_gl_gate.cmake" 2>&1 | sed 's/^-- //'

f180_log "android_check: ${LIB} ($(stat -c %s "${LIB}") bytes)"
f180_check_elf "${LIB}" || FAILED=1
IMPORTS="$("${NM}" -D --undefined-only "${LIB}" | awk '{print $NF}')"
PLAIN="$(echo "${IMPORTS}" | grep -E '^(gl[A-Z]|glX|glu[A-Z])' || true)"
if [ -n "${PLAIN}" ]; then
    f180_log "android_check: FAILED: plain GL imports: ${PLAIN}"
    FAILED=1
else
    f180_log "android_check: no plain gl*/glX*/glu* imports; $(echo "${IMPORTS}" | grep -c '^f180_gl') gl4es (f180_) imports"
fi
# (outputs read whole first: with pipefail, grep -q stopping early would fail the pipeline)
NEEDED="$("${READELF}" -d "${LIB}" | awk '/NEEDED/ {print $NF}')"
if echo "${NEEDED}" | grep -q '/'; then
    f180_log "android_check: FAILED: a NEEDED entry is a path"
    FAILED=1
fi
EXPORTS="$("${NM}" -D --defined-only "${LIB}" | awk '{print $NF}')"
if ! echo "${EXPORTS}" | grep -qx PyInit_Fission180XR; then
    f180_log "android_check: FAILED: PyInit_Fission180XR is not exported"
    FAILED=1
fi
# Every NEEDED library: one the APK carries (W1's, Qt's, Python's, the NDK's libc++_shared) or an NDK system one.
SYSTEM_LIBS="$(ls "${F180_LLVM}/sysroot/usr/lib/aarch64-linux-android/${F180_API}/" | grep '\.so$' || true)"
for n in $(echo "${NEEDED}" | tr -d '[]'); do
    case "${n}" in
        libgl4es_f180.so|libopenxr_loader.so|libCoin.so|libpython3.11.so|libQt6Core_arm64-v8a.so|libc++_shared.so) ;;
        *) echo "${SYSTEM_LIBS}" | grep -qx "${n}" || { f180_log "android_check: FAILED: NEEDED ${n} is neither shipped nor an NDK system library"; FAILED=1; } ;;
    esac
done
if [ "${FAILED}" = 0 ]; then
    f180_log "android_check: passed"
else
    f180_log "android_check: FAILED"
    exit 1
fi
