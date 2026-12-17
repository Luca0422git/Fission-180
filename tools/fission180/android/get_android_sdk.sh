#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest (experimental-vr): Android's NDK and the SDK pieces an APK needs.
#
#   tools/fission180/android/get_android_sdk.sh [TARGET]      (default .fission180-cache/android/sdk)
#
# NDK r26b (26.1.10909125): the NDK Qt 6.8 and PySide6's Android wheels are built with. Every
# library in the APK must share one C++ runtime (libc++_shared.so), so every part is built with it.
# SDK: command-line tools, then build-tools (aapt2, zipalign, apksigner) and platform android-32
# (android.jar; Meta's recommended target for Quest apps) through sdkmanager.
# Downloads come from dl.google.com (Google's own server; allowed in the Fission-180 environment).
# Prints the paths to export: ANDROID_HOME, ANDROID_NDK_HOME.
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
TARGET="${1:-${F180_ANDROID:-${REPO}/.fission180-cache/android}/sdk}"
NDK_VERSION="26.1.10909125"
NDK_ZIP="android-ndk-r26b-linux.zip"
TOOLS_ZIP="commandlinetools-linux-11076708_latest.zip"
BUILD_TOOLS="34.0.0"
PLATFORM="android-32"
# Qt 6.8's Android packaging (androiddeployqt + Gradle) pulls AndroidX libraries that must be
# compiled against API 34 or later (Gradle's checkReleaseAarMetadata refuses android-32), and the
# Fission APK's minSdk is 34 (PySide6's Android wheels): the Qt app compiles against android-34.
QT_PLATFORM="android-34"

mkdir -p "${TARGET}"
TARGET="$(cd "${TARGET}" && pwd)"
fetch() {  # fetch URL FILE: with retries (the proxy can cut long transfers)
    local i
    for i in 1 2 3 4; do
        curl -fSL --retry 3 -C - -o "$2" "$1" && return 0
        sleep $((i * 4))
    done
    return 1
}

if [ ! -f "${TARGET}/ndk/${NDK_VERSION}/source.properties" ]; then
    echo "[Fission 180] downloading the Android NDK r26b"
    fetch "https://dl.google.com/android/repository/${NDK_ZIP}" "${TARGET}/${NDK_ZIP}"
    mkdir -p "${TARGET}/ndk"
    (cd "${TARGET}/ndk" && unzip -q "${TARGET}/${NDK_ZIP}" && mv android-ndk-r26b "${NDK_VERSION}")
    rm -f "${TARGET}/${NDK_ZIP}"
fi

if [ ! -x "${TARGET}/cmdline-tools/latest/bin/sdkmanager" ]; then
    echo "[Fission 180] downloading the Android SDK command-line tools"
    fetch "https://dl.google.com/android/repository/${TOOLS_ZIP}" "${TARGET}/${TOOLS_ZIP}"
    mkdir -p "${TARGET}/cmdline-tools"
    (cd "${TARGET}/cmdline-tools" && unzip -q "${TARGET}/${TOOLS_ZIP}" && rm -rf latest && mv cmdline-tools latest)
    rm -f "${TARGET}/${TOOLS_ZIP}"
fi

if [ ! -x "${TARGET}/build-tools/${BUILD_TOOLS}/aapt2" ] || [ ! -f "${TARGET}/platforms/${PLATFORM}/android.jar" ] \
    || [ ! -f "${TARGET}/platforms/${QT_PLATFORM}/android.jar" ]; then
    echo "[Fission 180] installing build-tools ${BUILD_TOOLS}, ${PLATFORM} and ${QT_PLATFORM}"
    yes | "${TARGET}/cmdline-tools/latest/bin/sdkmanager" --sdk_root="${TARGET}" --licenses >/dev/null 2>&1 || true
    "${TARGET}/cmdline-tools/latest/bin/sdkmanager" --sdk_root="${TARGET}" \
        "build-tools;${BUILD_TOOLS}" "platforms;${PLATFORM}" "platforms;${QT_PLATFORM}" "platform-tools" >/dev/null
fi

echo "[Fission 180] Android SDK ready:"
echo "export ANDROID_HOME=${TARGET}"
echo "export ANDROID_NDK_HOME=${TARGET}/ndk/${NDK_VERSION}"
