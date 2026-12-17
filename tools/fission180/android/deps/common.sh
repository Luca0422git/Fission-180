# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: what every tools/fission180/android/deps/<name>/build.sh shares.
#   source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"
#
# Target: Android arm64-v8a, API 29, libc++ shared (one C++ runtime for the whole app: Qt and
# PySide6's Android builds use NDK r26b's libc++_shared.so), Release.
# Folders (never committed):
#   .fission180-cache/android/sdk                     NDK and SDK (get_android_sdk.sh)
#   .fission180-cache/android/src/<name>              sources (each in its own folder)
#   .fission180-cache/android/build/<name>            build trees
#   .fission180-cache/android/prefix/arm64-v8a        everything installs here (include/, lib/, share/)
# One big build at a time: f180_locked runs a command under .fission180-cache/android/build.lock.

F180_REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
# F180_ANDROID: where the Android build keeps everything; a build machine that checks the
# repository out fresh for every job keeps it outside (the home server: /android-cache,
# docs/fission180/quest-native/apk-releases.md)
F180_ANDROID="${F180_ANDROID:-${F180_REPO}/.fission180-cache/android}"
export ANDROID_HOME="${F180_ANDROID}/sdk"
export ANDROID_NDK_HOME="${ANDROID_HOME}/ndk/26.1.10909125"
F180_ABI="arm64-v8a"
F180_API="29"
F180_PREFIX="${F180_ANDROID}/prefix/${F180_ABI}"
F180_SRC="${F180_ANDROID}/src"
F180_BUILD="${F180_ANDROID}/build"
F180_JOBS="${JOBS:-2}"
F180_TOOLCHAIN="${ANDROID_NDK_HOME}/build/cmake/android.toolchain.cmake"
F180_LLVM="${ANDROID_NDK_HOME}/toolchains/llvm/prebuilt/linux-x86_64"
F180_TRIPLE="aarch64-linux-android"
export CC_ANDROID="${F180_LLVM}/bin/${F180_TRIPLE}${F180_API}-clang"
export CXX_ANDROID="${F180_LLVM}/bin/${F180_TRIPLE}${F180_API}-clang++"
mkdir -p "${F180_PREFIX}" "${F180_SRC}" "${F180_BUILD}"

if [ ! -f "${F180_TOOLCHAIN}" ]; then
    echo "[Fission 180] no NDK at ${ANDROID_NDK_HOME}: run tools/fission180/android/get_android_sdk.sh" >&2
    return 1 2>/dev/null || exit 1
fi

# CMake arguments for a library built for the Quest.
F180_CMAKE_ARGS=(
    -DCMAKE_TOOLCHAIN_FILE="${F180_TOOLCHAIN}"
    -DANDROID_ABI="${F180_ABI}"
    -DANDROID_PLATFORM="android-${F180_API}"
    -DANDROID_STL=c++_shared
    -DCMAKE_BUILD_TYPE=Release
    -DCMAKE_INSTALL_PREFIX="${F180_PREFIX}"
    -DCMAKE_PREFIX_PATH="${F180_PREFIX}"
    -DCMAKE_FIND_ROOT_PATH="${F180_PREFIX}"
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON
    -G Ninja
)

f180_log() { echo "[Fission 180] $*"; }

# f180_locked CMD...: one big build at a time on this machine (4 cores shared by several agents).
f180_locked() {
    mkdir -p "${F180_ANDROID}"
    flock "${F180_ANDROID}/build.lock" "$@"
}

# f180_fetch URL FILE SHA256: download once; refuse a file whose sha256 differs. An empty SHA256
# prints the file's sha256 so the script can pin it (then fail: pin it before relying on it).
f180_fetch() {
    local url="$1" file="$2" sha="$3" i
    if [ ! -f "${file}" ]; then
        mkdir -p "$(dirname "${file}")"
        for i in 1 2 3 4; do
            curl -fSL --retry 3 -o "${file}.part" "${url}" && mv "${file}.part" "${file}" && break
            sleep $((i * 4))
        done
    fi
    [ -f "${file}" ] || { f180_log "download failed: ${url}"; return 1; }
    local got
    got="$(sha256sum "${file}" | cut -d' ' -f1)"
    if [ -z "${sha}" ]; then
        f180_log "sha256 of $(basename "${file}"): ${got} (pin it in the script)"
        return 1
    fi
    if [ "${got}" != "${sha}" ]; then
        f180_log "sha256 mismatch for ${file}: got ${got}, expected ${sha}"
        return 1
    fi
}

# f180_check_elf FILE...: each is an aarch64 Android ELF; prints its NEEDED libraries.
f180_check_elf() {
    local f
    for f in "$@"; do
        file -L "${f}" | grep -q "ARM aarch64" || { f180_log "not an aarch64 file: ${f}"; return 1; }
        "${F180_LLVM}/bin/llvm-readelf" -d "${f}" 2>/dev/null | awk '/NEEDED/ {print "    needs " $NF}'
    done
}
