#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180: the whole Android app (APK) build, from nothing or from where the last one left off,
# and its checks. The home server runs it in every full build (fission180-build.yml, job "android";
# docs/fission180/quest-native/apk-releases.md); a session that has the toolchain can run it too.
#
#   tools/fission180/android/build_all.sh [--out FILE]
#
# The steps, in the order docs/fission180/quest-native/dependencies.md section 5 gives: Android's
# SDK and NDK, Qt and PySide for Android, Python for Android (with its qemu root, Android 10), the
# libraries (fmt/yaml-cpp/Eigen, FreeType, ICU, Boost, Xerces-C, the OpenXR loader, OCCT, gl4es + GLU
# + Coin, pivy, Qt's platform plugin with the touch fix), FreeCAD for Android, the APK (release
# variant, signed with the kept key: build_apk.sh refuses any other), then the APK run under qemu on
# Android 14 (the Quest's) and Android 10 (fission-apk.md section 4). Every step skips what is already
# built (each script's own stamps; FORCE=1 rebuilds that script's part), so after the first build
# (several hours) a build only compiles what changed.
#
# Environment: F180_ANDROID (where everything is kept; default <repo>/.fission180-cache/android),
# F180_KEYS (the folder with fission180-debug.keystore and fission180-debug.pass; default
# $F180_ANDROID/keys), JOBS (default: every core). --out copies the checked APK to FILE.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../../.." && pwd)"
export F180_ANDROID="${F180_ANDROID:-${REPO}/.fission180-cache/android}"
export JOBS="${JOBS:-$(nproc)}"
OUT=""
while [ $# -gt 0 ]; do
    case "$1" in
        --out) OUT="$2"; shift 2 ;;
        *) echo "[Fission 180] android build: unknown argument $1" >&2; exit 2 ;;
    esac
done

say() { printf '[Fission 180] android build: %s\n' "$*"; }

step() {
    local name="$1" start=${SECONDS}
    shift
    say "${name} ..."
    if ! "$@"; then
        say "${name} FAILED"
        echo "::error::[Fission 180] android build: ${name} failed (its log is above)"
        exit 1
    fi
    say "${name}: done in $(( (SECONDS - start) / 60 )) min"
}

mkdir -p "${F180_ANDROID}"
say "kept in ${F180_ANDROID} ($(df -h "${F180_ANDROID}" | awk 'NR==2 {print $4}') free), ${JOBS} jobs"

# One QEMU for every check that runs Android code (deps' qemu tests, the APK on Android 14 and 10),
# whatever the build machine has: QEMU 6.2 (Ubuntu 22.04, the home server) cannot load the Android
# 14 root's APEX libraries (dlopen: "libicu.so" not found, needed by libharfbuzz_ng.so; reproduced
# here with 6.2, passes with 8.2.2), so the checks use the static qemu-aarch64 8.2.2 of Ubuntu 24.04,
# pinned, fetched once into the Android folder.
QEMU_VERSION="8.2.2+ds-0ubuntu1.20"
QEMU_DEB_URL="http://archive.ubuntu.com/ubuntu/pool/universe/q/qemu/qemu-user-static_${QEMU_VERSION}_amd64.deb"
QEMU_DEB_SHA256="e94a0792dcb65442162635e5c59edde797de30e883e3b6f41927cb9fcdd1dcb2"
QEMU_DIR="${F180_ANDROID}/tools/qemu-${QEMU_VERSION}"
if [ ! -x "${QEMU_DIR}/qemu-aarch64" ]; then
    say "QEMU ${QEMU_VERSION} (static, for the checks) ..."
    rm -rf "${QEMU_DIR}.part"
    mkdir -p "${QEMU_DIR}.part"
    curl -fsSL --retry 3 -o "${QEMU_DIR}.part/q.deb" "${QEMU_DEB_URL}"
    echo "${QEMU_DEB_SHA256}  ${QEMU_DIR}.part/q.deb" | sha256sum -c --quiet - \
        || { say "QEMU package checksum mismatch"; exit 1; }
    dpkg-deb --fsys-tarfile "${QEMU_DIR}.part/q.deb" | tar -x -C "${QEMU_DIR}.part" ./usr/bin/qemu-aarch64-static
    mv "${QEMU_DIR}.part/usr/bin/qemu-aarch64-static" "${QEMU_DIR}.part/qemu-aarch64"
    rm -rf "${QEMU_DIR}.part/usr" "${QEMU_DIR}.part/q.deb"
    rm -rf "${QEMU_DIR}" && mv "${QEMU_DIR}.part" "${QEMU_DIR}"
fi
export PATH="${QEMU_DIR}:${PATH}"
say "checks run on $(qemu-aarch64 --version | head -1)"

step "Android SDK and NDK" bash "${HERE}/get_android_sdk.sh"
step "Qt and PySide for Android" bash "${HERE}/deps/qt-pyside/build.sh"
# (F180_QEMU_TEST=1: also the Android 10 root the APK's qemu check runs on)
step "Python for Android" env F180_QEMU_TEST=1 bash "${HERE}/deps/python/build.sh"
for dep in fmt-yaml-eigen freetype icu boost xerces-c openxr-loader occt coin-gl4es pivy qt-android-plugin; do
    step "${dep}" bash "${HERE}/deps/${dep}/build.sh"
done
step "FreeCAD for Android" bash "${HERE}/freecad/build.sh"
step "the APK" bash "${HERE}/app/build_apk.sh" fission release

APK="${F180_ANDROID}/apk/fission180-fission.apk"
ROOT34="${F180_ANDROID}/build/qemu-root-34"
if [ -d "${ROOT34}" ] && [ -n "$(ls -A "${ROOT34}" 2>/dev/null)" ]; then
    say "Android 14 root: already made (${ROOT34})"
else
    step "Android 14 root" bash "${HERE}/app/qemu_root_34.sh"
fi
WORK="$(mktemp -d "${TMPDIR:-/tmp}/f180-qemu.XXXXXX")"
trap 'rm -rf "${WORK}"' EXIT
step "the APK on Android 14 (qemu)" env F180_QEMU_ROOT="${ROOT34}" F180_QEMU_WORK="${WORK}/34" \
    bash "${HERE}/app/qemu_check.sh" "${APK}"
step "the APK on Android 10 (qemu)" env F180_QEMU_WORK="${WORK}/29" bash "${HERE}/app/qemu_check.sh" "${APK}"

if [ -n "${OUT}" ]; then
    mkdir -p "$(dirname "${OUT}")"
    cp "${APK}" "${OUT}"
    say "the checked APK: ${OUT} ($(du -h "${OUT}" | cut -f1), sha256 $(sha256sum "${OUT}" | cut -c1-16)...)"
fi
say "done"
