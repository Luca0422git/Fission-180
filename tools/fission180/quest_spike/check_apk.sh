#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 Quest spike (W1): checks a built graphics test APK.
#   tools/fission180/quest_spike/check_apk.sh APK
# - aapt2's view of it (package, SDK levels, native code, features)
# - every library is 64-bit ARM, and every library it needs is in the APK or one Android gives apps
# - no library calls a plain OpenGL name (gl*/glX*): Coin, gl4es and the app reach GL only through
#   gl4es' f180_ names or, for the few real calls, a pointer looked up privately; plain egl* calls
#   are allowed only in the app (it creates the real EGL context)
# - the designs are there; the signature verifies
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../../.." && pwd)"
# shellcheck source=../android/deps/common.sh
source "${REPO}/tools/fission180/android/deps/common.sh" || exit 1
APK="$1"
BUILD_TOOLS="${ANDROID_HOME}/build-tools/34.0.0"
NM="${F180_LLVM}/bin/llvm-nm"
READELF="${F180_LLVM}/bin/llvm-readelf"
FAILED=()
TMP="$(mktemp -d)"
trap 'rm -rf "${TMP}"' EXIT

"${BUILD_TOOLS}/aapt2" dump badging "${APK}" > "${TMP}/badging.txt" 2>&1 || FAILED+=("aapt2 dump badging")
grep -E "^package:|sdkVersion|native-code|uses-feature|launchable-activity" "${TMP}/badging.txt" | sed 's/^/    /'
grep -q "native-code: 'arm64-v8a'" "${TMP}/badging.txt" || FAILED+=("native code is not arm64-v8a only")

unzip -q "${APK}" -d "${TMP}/x"
# Libraries Android gives every app (NDK stable APIs) plus the APK's own.
SYSTEM_LIBS="libc.so libm.so libdl.so liblog.so libandroid.so libEGL.so libGLESv2.so libGLESv3.so libz.so libjnigraphics.so libvulkan.so libmediandk.so"
OWN="$(cd "${TMP}/x/lib/arm64-v8a" && ls)"
for so in "${TMP}"/x/lib/arm64-v8a/*.so; do
    name="$(basename "${so}")"
    machine="$("${READELF}" -h "${so}" | awk -F: '/Machine/ {gsub(/^ +/, "", $2); print $2}')"
    needed="$("${READELF}" -d "${so}" | awk '/NEEDED/ {gsub(/[\[\]]/, "", $NF); print $NF}' | tr '\n' ' ')"
    echo "    ${name}: ${machine}; needs: ${needed}"
    [ "${machine}" = "AArch64" ] || FAILED+=("${name} is not AArch64")
    for n in ${needed}; do
        case " ${SYSTEM_LIBS} ${OWN//$'\n'/ } " in
            *" ${n} "*) ;;
            *) FAILED+=("${name} needs ${n}, which is neither in the APK nor given to apps") ;;
        esac
    done
    plain="$("${NM}" -D --undefined-only "${so}" | awk '{print $NF}' | grep -E '^(gl|glX|glu)[A-Z]' | tr '\n' ' ')"
    if [ -n "${plain}" ]; then
        FAILED+=("${name} calls plain GL names: ${plain}")
    fi
    egl="$("${NM}" -D --undefined-only "${so}" | awk '{print $NF}' | grep -cE '^egl[A-Z]')"
    if [ "${egl}" != 0 ] && [ "${name}" != "libfission180quest.so" ]; then
        FAILED+=("${name} calls EGL itself (${egl} names)")
    fi
done
scenes="$(ls "${TMP}/x/assets/scenes" 2>/dev/null | tr '\n' ' ')"
echo "    designs: ${scenes:-none}"
[ -n "${scenes}" ] || FAILED+=("no designs in assets/scenes")
if "${BUILD_TOOLS}/apksigner" verify --verbose "${APK}" > "${TMP}/verify.txt" 2>&1; then
    grep -E "Verifies|Verified using v[23] " "${TMP}/verify.txt" | sed 's/^/    /'
    # (minSdk 29: apksigner signs with v3 only; Android 11+ needs v2 or v3)
    grep -qE "Verified using v[23] scheme .*: true" "${TMP}/verify.txt" || FAILED+=("no v2/v3 signature")
else
    cat "${TMP}/verify.txt"
    FAILED+=("apksigner verify")
fi

if [ ${#FAILED[@]} -eq 0 ]; then
    echo "[Fission 180] check_apk: passed"
else
    printf '[Fission 180] check_apk: FAILED: %s\n' "${FAILED[@]}"
    exit 1
fi
