#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180: a patch release's APK (docs/fission180/quest-native/apk-releases.md): the base
# release's APK with the patch's Fission module put in (app/repack_apk.py), aligned, signed with the
# kept key, then the checks a full build's APK gets: check_apk.sh, and the APK run under qemu on
# Android 14 (the Quest's) and Android 10 (its FreeCAD + Fission started, every fission180 *_core
# module imported). The home server runs it in Fission 180 patch release (job "android"). Minutes.
#
#   tools/fission180/android/patch_apk.sh --base BASE.apk --module DIR --version VERSION --out FILE
#
# DIR: the patch's Fission180 module folder (make_quick_update.sh's Fission180/). VERSION: the
# patch's (DIR/VERSION says the same). It uses what build_all.sh leaves in F180_ANDROID (the SDK's
# build-tools and NDK, Python for Android's Android 10 root, the Android 14 root) and makes what is
# missing the same way; python3.11 compiles the module for the APK's Python 3.11.
# Environment: F180_ANDROID, F180_KEYS (as build_all.sh: the key in a temporary folder on the server).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../../.." && pwd)"
export F180_ANDROID="${F180_ANDROID:-${REPO}/.fission180-cache/android}"
BASE="" MODULE="" VERSION="" OUT=""
while [ $# -gt 0 ]; do
    case "$1" in
        --base) BASE="$2"; shift 2 ;;
        --module) MODULE="$2"; shift 2 ;;
        --version) VERSION="$2"; shift 2 ;;
        --out) OUT="$2"; shift 2 ;;
        *) echo "[Fission 180] patch APK: unknown argument $1" >&2; exit 2 ;;
    esac
done
[ -f "${BASE}" ] && [ -d "${MODULE}" ] && [ -n "${VERSION}" ] && [ -n "${OUT}" ] \
    || { echo "[Fission 180] patch APK: --base APK, --module DIR, --version and --out are required" >&2; exit 2; }

say() { printf '[Fission 180] patch APK: %s\n' "$*"; }

step() {
    local name="$1" start=${SECONDS}
    shift
    say "${name} ..."
    if ! "$@"; then
        say "${name} FAILED"
        echo "::error::[Fission 180] patch APK: ${name} failed (its log is above)"
        exit 1
    fi
    say "${name}: done in $(( SECONDS - start )) s"
}

HOST_PY="${F180_HOST_PYTHON:-$(command -v python3.11 || true)}"
[ -n "${HOST_PY}" ] || { say "python3.11 is needed (the module is compiled for the APK's Python 3.11)"; exit 1; }

# shellcheck source=qemu_pinned.sh
source "${HERE}/qemu_pinned.sh"
f180_pinned_qemu || { say "no QEMU for the checks"; exit 1; }
step "Android SDK and NDK" bash "${HERE}/get_android_sdk.sh"
ANDROID_HOME="${F180_ANDROID}/sdk"
BUILD_TOOLS="${ANDROID_HOME}/build-tools/34.0.0"
[ -x "${BUILD_TOOLS}/apksigner" ] || { say "no build-tools 34.0.0 in ${ANDROID_HOME}"; exit 1; }

KEYS="${F180_KEYS:-${F180_ANDROID}/keys}"
KEYSTORE="${KEYS}/fission180-debug.keystore"
KEYPASS="${KEYS}/fission180-debug.pass"
# shellcheck source=app/signing_key.sh
source "${HERE}/app/signing_key.sh"
f180_signing_key "${KEYSTORE}" "${KEYPASS}" || { say "no APK made: the signing key (above)"; exit 1; }

WORK="$(mktemp -d "${TMPDIR:-/tmp}/f180-patch-apk.XXXXXX")"
trap 'rm -rf "${WORK}"' EXIT
APK="${WORK}/fission180-fission.apk"

step "the base APK with the new module" "${HOST_PY}" -I "${HERE}/app/repack_apk.py" repack \
    --base "${BASE}" --module "${MODULE}" --version "${VERSION}" --out "${WORK}/unsigned.apk" \
    --report "${WORK}/repack.json"
step "aligned and signed" bash -c '
    "$1/zipalign" -p -f 4 "$2/unsigned.apk" "$2/aligned.apk" &&
    "$1/apksigner" sign --ks "$3" --ks-key-alias fission180 --ks-pass "file:$4" --out "$5" "$2/aligned.apk" &&
    rm -f "$5.idsig" "$2/unsigned.apk" "$2/aligned.apk"' _ "${BUILD_TOOLS}" "${WORK}" "${KEYSTORE}" "${KEYPASS}" "${APK}"
step "the APK's checks" bash "${HERE}/app/check_apk.sh" "${APK}" fission release

# Python for Android's build leaves the Android 10 root (F180_QEMU_TEST=1); qemu_root_34.sh the 14 one.
step "Python for Android (its Android 10 root)" env F180_QEMU_TEST=1 bash "${HERE}/deps/python/build.sh"
ROOT34="${F180_ANDROID}/build/qemu-root-34"
if [ -d "${ROOT34}" ] && [ -n "$(ls -A "${ROOT34}" 2>/dev/null)" ]; then
    say "Android 14 root: already made (${ROOT34})"
else
    step "Android 14 root" bash "${HERE}/app/qemu_root_34.sh"
fi
step "the APK on Android 14 (qemu)" env F180_QEMU_ROOT="${ROOT34}" F180_QEMU_WORK="${WORK}/34" \
    bash "${HERE}/app/qemu_check.sh" "${APK}"
step "the APK on Android 10 (qemu)" env F180_QEMU_WORK="${WORK}/29" bash "${HERE}/app/qemu_check.sh" "${APK}"

mkdir -p "$(dirname "${OUT}")"
cp "${APK}" "${OUT}"
cp "${WORK}/repack.json" "${OUT%.apk}.repack.json"
say "the checked APK: ${OUT} ($(du -h "${OUT}" | cut -f1), sha256 $(sha256sum "${OUT}" | cut -c1-16)...)"
"${HOST_PY}" -I "${HERE}/app/repack_apk.py" info --apk "${OUT}"
say "done"
