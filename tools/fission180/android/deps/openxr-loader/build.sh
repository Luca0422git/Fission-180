#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: Khronos' OpenXR loader for Android, 1.1.49, into the Android prefix
# (.fission180-cache/android/prefix/arm64-v8a):
#     lib/libopenxr_loader.so                       (from the AAR's jni/arm64-v8a/, as published)
#     share/doc/openxr-loader/LICENSE               (the AAR's META-INF/LICENSE: Apache-2.0 and others)
# The same pinned AAR W1's spike APK uses (tools/fission180/quest_spike/build_apk.sh) and the headers
# Fission180XR compiles against (src/3rdParty/OpenXR-SDK, also 1.1.49). Fission180XR (src/Mod/Fission180XR,
# CMake F180_OPENXR_ANDROID=<prefix>) links it and the APK ships it (tools/fission180/android/app).
# Nothing is compiled: the published library is copied as it is.
#
#   tools/fission180/android/deps/openxr-loader/build.sh [install|check]   (default: install check)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../common.sh
source "${HERE}/../common.sh"

VERSION="1.1.49"
AAR_URL="https://repo1.maven.org/maven2/org/khronos/openxr/openxr_loader_for_android/${VERSION}/openxr_loader_for_android-${VERSION}.aar"
AAR_SHA="9a731db8a21bfc5c4be47c8862a508a2e4db3d7167062dc65683cedf7563f0cd"
DL="${F180_SRC}/openxr-loader"
AAR="${DL}/openxr_loader_for_android-${VERSION}.aar"
HOST_PY="$(command -v python3.11 || command -v python3)"

step_install() {
    f180_fetch "${AAR_URL}" "${AAR}" "${AAR_SHA}"
    mkdir -p "${F180_PREFIX}/lib" "${F180_PREFIX}/share/doc/openxr-loader"
    # (read with Python's zipfile: the archive is data, nothing in it runs)
    "${HOST_PY}" -I - "${AAR}" "${F180_PREFIX}" <<'PY'
import os, sys, zipfile
aar, prefix = sys.argv[1:3]
z = zipfile.ZipFile(aar)
for member, dest in (("jni/arm64-v8a/libopenxr_loader.so", "lib/libopenxr_loader.so"),
                     ("META-INF/LICENSE", "share/doc/openxr-loader/LICENSE")):
    out = os.path.join(prefix, dest)
    tmp = out + ".tmp"
    with open(tmp, "wb") as f:
        f.write(z.read(member))
    os.chmod(tmp, 0o755 if dest.endswith(".so") else 0o644)
    os.replace(tmp, out)   # atomic: a build reading the old file keeps it
    print("[Fission 180] openxr-loader: %s -> %s" % (member, out))
PY
}

step_check() {
    local lib="${F180_PREFIX}/lib/libopenxr_loader.so" r="${F180_LLVM}/bin/llvm-readelf"
    [ -f "${lib}" ] || { f180_log "openxr-loader: ${lib} missing"; return 1; }
    f180_check_elf "${lib}"
    "${r}" -d "${lib}" | grep -q "Library soname: \[libopenxr_loader.so\]" \
        || { f180_log "openxr-loader: SONAME is not libopenxr_loader.so"; return 1; }
    "${F180_LLVM}/bin/llvm-nm" -D --defined-only "${lib}" | grep -q " T xrInitializeLoaderKHR$" \
        || "${F180_LLVM}/bin/llvm-nm" -D --defined-only "${lib}" | grep -q " T xrGetInstanceProcAddr$" \
        || { f180_log "openxr-loader: no xrGetInstanceProcAddr export"; return 1; }
    # Its NEEDED must be Android public libraries or libc++_shared.so (the one in the APK).
    local n bad=0
    for n in $("${r}" -d "${lib}" | awk '/NEEDED/ {gsub(/[][]/, "", $NF); print $NF}'); do
        [ "${n}" = "libc++_shared.so" ] && continue
        [ -f "${F180_LLVM}/sysroot/usr/lib/${F180_TRIPLE}/29/${n}" ] || { f180_log "openxr-loader: NEEDED ${n} is not an Android public library"; bad=1; }
    done
    [ -s "${F180_PREFIX}/share/doc/openxr-loader/LICENSE" ] || { f180_log "openxr-loader: licence missing"; bad=1; }
    f180_log "openxr-loader: $(sha256sum "${lib}" | cut -c1-16)... $(stat -c %s "${lib}") bytes; $( [ "${bad}" = 0 ] && echo passed || echo FAILED)"
    return "${bad}"
}

steps=("$@")
[ "${#steps[@]}" -eq 0 ] && steps=(install check)
for s in "${steps[@]}"; do
    case "${s}" in
        install|check) "step_${s}" ;;
        *) f180_log "openxr-loader: unknown step ${s}"; exit 64 ;;
    esac
done
