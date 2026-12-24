#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: a second Android system for qemu_check.sh, from Android 14 (API 34),
# the Android the Quest 3 runs.
#
#   tools/fission180/android/app/qemu_root_34.sh        makes .fission180-cache/android/build/qemu-root-34
#   F180_QEMU_ROOT=<repo>/.fission180-cache/android/build/qemu-root-34 F180_QEMU_WORK=<own folder> \
#       tools/fission180/android/app/qemu_check.sh <apk>
#
# qemu_check.sh's first root (deps/python/build.sh with F180_QEMU_TEST=1) is Android 10 (API 29),
# the oldest C library the APK must work with. Android 14's differs where bugs hide: its memory
# allocator is Scudo (Android 10's is jemalloc), which stops the program on a double free, on a
# free() of a pointer malloc never gave, or when something wrote over a block's header ("Scudo
# ERROR" on stderr, then abort), where jemalloc carries on; and its linker is four versions newer.
#
# From Google's emulator image (pinned below; its sha1 is also in Google's sys-img2-3.xml) this takes
# only what qemu-aarch64 needs to run the APK's code: /system/lib64 (the system libraries; libc.so,
# libm.so and libdl.so there link into the runtime APEX), the runtime APEX (bionic: linker64, libc,
# libm, libdl, malloc debug), the i18n APEX (ICU: libandroid.so needs libicu.so and libandroidicu.so)
# and the tzdata APEX (time zones: without it bionic says "couldn't find any tzdata"). The image is
# only read here (android_image.py, debugfs); later qemu_check.sh runs its linker and C library.
# The root also says what it is and which APEX folders the device's linker adds for the system
# libraries (.f180-root.sh, which qemu_check.sh reads). The Android 10 root stays as it is.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../deps/common.sh
source "${HERE}/../deps/common.sh"

IMG_URL="https://dl.google.com/android/repository/sys-img/android/arm64-v8a-34_r04.zip"
IMG_SHA256="1447958a4c6747c44390ac5f5f4c894be6d1dfce93868a0385a95c5f0ae4c339"   # sha1 d9f20111... in Google's sys-img2-3.xml
IMG_NAME="Android 14 (API 34, emulator image arm64-v8a-34_r04, build UE1A.230829.036.A1)"
ROOT_NAME="Android 14"
ROOT_API=34
APEXES=(com.android.runtime com.android.i18n com.android.tzdata)
LD_PATH="/apex/com.android.runtime/lib64:/apex/com.android.i18n/lib64"
# Public NDK libraries (check_apk.sh prints the ones the APK uses): each, with all it needs, must be here.
APP_NEEDS=(libc.so libdl.so libm.so liblog.so libz.so libandroid.so libEGL.so libGLESv2.so libGLESv3.so
           libjnigraphics.so libnativewindow.so libsync.so libvulkan.so libOpenSLES.so libmediandk.so)

SRC="${F180_SRC}/qemu-root-34"                 # the download and, for a while, what is unpacked from it
ROOT="${F180_BUILD}/qemu-root-34"
[ -f "${ROOT}/.ready" ] && { f180_log "qemu root: ${ROOT} is ready (${IMG_NAME})"; exit 0; }
command -v debugfs > /dev/null || { f180_log "qemu root: needs debugfs (e2fsprogs)"; exit 2; }
command -v unzip > /dev/null || { f180_log "qemu root: needs unzip"; exit 2; }

f180_fetch "${IMG_URL}" "${SRC}/arm64-v8a-34_r04.zip" "${IMG_SHA256}"
X="${SRC}/unpacked"                            # a new, empty folder for what comes out of the image
rm -rf "${X}" "${ROOT}"
mkdir -p "${X}" "${ROOT}/system/bin" "${ROOT}/apex"
unzip -o -q "${SRC}/arm64-v8a-34_r04.zip" arm64-v8a/system.img -d "${X}"
python3 -I "${HERE}/android_image.py" system "${X}/arm64-v8a/system.img" "${X}/system.ext4"
rm -f "${X}/arm64-v8a/system.img"
debugfs -R "rdump /system/lib64 ${ROOT}/system" "${X}/system.ext4" > /dev/null 2>&1
mkdir -p "${ROOT}/system/etc"
debugfs -R "dump /system/etc/public.libraries.txt ${ROOT}/system/etc/public.libraries.txt" "${X}/system.ext4" > /dev/null 2>&1
for a in "${APEXES[@]}"; do
    f=""
    for ext in apex capex; do
        debugfs -R "dump /system/apex/${a}.${ext} ${X}/${a}.${ext}" "${X}/system.ext4" > /dev/null 2>&1
        [ -s "${X}/${a}.${ext}" ] && { f="${X}/${a}.${ext}"; break; }
        rm -f "${X}/${a}.${ext}"
    done
    [ -n "${f}" ] || { f180_log "qemu root: no ${a} APEX in the image"; exit 1; }
    python3 -I "${HERE}/android_image.py" apex "${f}" "${X}/${a}.img"
    mkdir -p "${ROOT}/apex/${a}"
    debugfs -R "rdump / ${ROOT}/apex/${a}" "${X}/${a}.img" > /dev/null 2>&1
    rm -rf "${ROOT}/apex/${a}/lost+found" "${f}" "${X}/${a}.img"
done
rm -rf "${X}"
# Absolute links (/apex/..., /system/...) would point into this machine: make them relative.
python3 -I "${HERE}/android_image.py" relink "${ROOT}"
# On the device /system/bin/linker64 is a link to the runtime APEX's; a copy works under qemu -L.
cp "${ROOT}/apex/com.android.runtime/bin/linker64" "${ROOT}/system/bin/linker64"
for f in apex/com.android.runtime/lib64/bionic/libc.so system/lib64/libc.so system/lib64/libandroid.so; do
    [ -f "${ROOT}/${f}" ] || { f180_log "qemu root: no ${f} in the image"; exit 1; }
done
if ! grep -q -a "Scudo ERROR" "${ROOT}/apex/com.android.runtime/lib64/bionic/libc.so"; then
    f180_log "qemu root: this C library has no Scudo allocator (not what the Quest runs)"; exit 1
fi
python3 -I "${HERE}/android_image.py" needs "${ROOT}" "${F180_LLVM}/bin/llvm-readelf" "${LD_PATH}" "${APP_NEEDS[@]}"
cat > "${ROOT}/.f180-root.sh" <<EOF
# ${IMG_NAME}, made by tools/fission180/android/app/qemu_root_34.sh; read by qemu_check.sh
F180_ROOT_NAME="${ROOT_NAME}"
F180_ROOT_API=${ROOT_API}
F180_ROOT_LD_PATH="${LD_PATH}"
EOF
touch "${ROOT}/.ready"
f180_log "qemu root: ${IMG_NAME} ready in ${ROOT} ($(du -sh "${ROOT}" | cut -f1))"
