# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180: the one QEMU every check that runs Android code uses (deps' qemu tests, the APK on
# Android 14 and 10), whatever the build machine has. Sourced by build_all.sh and patch_apk.sh.
#
#   f180_pinned_qemu     fetches it once into $F180_ANDROID/tools, puts it first on PATH
#
# QEMU 6.2 (Ubuntu 22.04, the home server) cannot load the Android 14 root's APEX libraries (dlopen:
# "libicu.so" not found, needed by libharfbuzz_ng.so; reproduced with 6.2, passes with 8.2.2), so
# the checks use the static qemu-aarch64 8.2.2 of Ubuntu 24.04, pinned (2026-12-17, run #37).

F180_QEMU_VERSION="8.2.2+ds-0ubuntu1.20"
F180_QEMU_DEB_URL="http://archive.ubuntu.com/ubuntu/pool/universe/q/qemu/qemu-user-static_${F180_QEMU_VERSION}_amd64.deb"
F180_QEMU_DEB_SHA256="e94a0792dcb65442162635e5c59edde797de30e883e3b6f41927cb9fcdd1dcb2"

f180_pinned_qemu() {
    local dir="${F180_ANDROID}/tools/qemu-${F180_QEMU_VERSION}"
    if [ ! -x "${dir}/qemu-aarch64" ]; then
        printf '[Fission 180] QEMU %s (static, for the checks) ...\n' "${F180_QEMU_VERSION}"
        rm -rf "${dir}.part"
        mkdir -p "${dir}.part"
        curl -fsSL --retry 3 -o "${dir}.part/q.deb" "${F180_QEMU_DEB_URL}" || return 1
        if ! echo "${F180_QEMU_DEB_SHA256}  ${dir}.part/q.deb" | sha256sum -c --quiet -; then
            printf '[Fission 180] QEMU package checksum mismatch\n' >&2
            return 1
        fi
        dpkg-deb --fsys-tarfile "${dir}.part/q.deb" | tar -x -C "${dir}.part" ./usr/bin/qemu-aarch64-static || return 1
        mv "${dir}.part/usr/bin/qemu-aarch64-static" "${dir}.part/qemu-aarch64"
        rm -rf "${dir}.part/usr" "${dir}.part/q.deb"
        rm -rf "${dir}" && mv "${dir}.part" "${dir}"
    fi
    export PATH="${dir}:${PATH}"
    printf '[Fission 180] checks run on %s\n' "$(qemu-aarch64 --version | head -1)"
}
