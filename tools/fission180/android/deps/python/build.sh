#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: builds CPython 3.11.14 for Android arm64-v8a (libpython3.11.so, the
# standard library, its extension modules) with OpenSSL 3.6.0 (_ssl, _hashlib), libffi 3.4.6
# (_ctypes), xz 5.8.1 (_lzma), bzip2 1.0.8 (_bz2), SQLite 3.51.1 (_sqlite3), and numpy 1.26.4,
# into .fission180-cache/android/prefix/arm64-v8a.
# Why: FreeCAD and Fission are Python programs on top of C++ (709 Python files in fission180/);
# PySide6, pivy and FreeCAD's own modules are Python extension modules. Nothing of Fission starts
# without a Python for the headset, and it must be the one Qt's PySide6 Android wheels expect.
#
# HOW, and why this way (evidence in the report this script prints and in the coordinator notes):
#   - Built from source with the NDK (r26b, API 29), not taken prebuilt (Chaquopy's MIT-licensed
#     com.chaquo.python:target:3.11.14-0 on Maven Central, BeeWare, python-for-android), because:
#       * Qt's PySide6/shiboken6 6.8.3 cp311 android_aarch64 wheels list "libpython3.11.so" in
#         DT_NEEDED and import only stable-ABI symbols (abi3; checked below against this build).
#         Qt's tool for building them (pyside-setup v6.8.3 tools/cross_compile_android,
#         templates/cross_compile.tmpl.sh) cross-builds a plain CPython 3.11: ./configure --host
#         --enable-shared, make INSTSONAME=libpython3.11.so. This script does the same, plus the
#         libraries that minimal build leaves out (OpenSSL, libffi, xz, bzip2, SQLite).
#       * every library in the APK is then built by the same NDK r26b (the one Qt and PySide6
#         use: one libc++_shared.so) for API 29, with our flags: -O2, sections + --gc-sections,
#         stripped, unused modules off; OpenSSL named so Qt loads the same copy (below).
#   - Sources: CPython, SQLite and bzip2 come from git (python.org, sqlite.org and sourceware.org
#     are not reachable from the build machine), pinned by commit: CPython tag v3.11.14, SQLite's
#     official GitHub mirror at tag version-3.51.1 (check-in 281fc0e9..., the SQLITE_SOURCE_ID of
#     the official 3.51.1 header; the amalgamation is generated here and its sqlite3.h is checked
#     byte for byte against the official one), bzip2 1.0.8 from python/cpython-source-deps (the
#     copy CPython's own Windows build uses). OpenSSL, libffi, xz and numpy are the GitHub release
#     tarballs with the sha256 that pixi.lock's conda-forge recipes pin.
#   - Versions = pixi.lock (python 3.11.14, openssl 3.6.0, libffi 3.4.6, liblzma 5.8.1,
#     bzip2 1.0.8, libsqlite 3.51.1, numpy 1.26.4; numpy built with Cython 3.0.8 as conda-forge's
#     numpy-1.26.4-py311h64a7726_0 was). Zlib is Android's own libz.so (always on the device).
#
# What is left out, and why it is safe (details next to each step below):
#   - OpenSSL: no QUIC, CMP, TS, SRP (neither CPython 3.11's _ssl/_hashlib nor Qt 6.8.3's TLS
#     plugin calls them: checked in their sources/strings), no engines, no loadable modules,
#     no legacy provider (neither loads it), no apps, tests or docs. Shared, named
#     libcrypto_3.so / libssl_3.so: the names Qt 6.8's Android TLS plugin loads
#     (qsslsocket_openssl_symbols.cpp: "ssl"/"crypto" + "_3"), so Qt and Python share one copy.
#   - CPython modules not built: _tkinter, _curses, readline, _dbm/_gdbm, nis, _crypt, spwd,
#     ossaudiodev, _uuid (uuid.py falls back to pure Python), audioop (deprecated; nothing in
#     src/ imports it, wave.py 3.11.14 does not), _xxsubinterpreters, xxlimited*, test modules.
#     Stdlib folders removed: test suites, idlelib, tkinter, turtledemo/turtle.py (need Tk),
#     ensurepip (no pip on the headset), lib2to3 (migration tool), venv (no venvs inside an APK).
#   - numpy without BLAS/LAPACK (its bundled lapack_lite): Fission's numpy is element-wise work
#     plus stacked 3x3 det/solve/eigvalsh (simulation*.py); OpenBLAS would add a large library
#     and its own worker threads for no gain at that size (not measured here). No f2py,
#     numpy.distutils, tests, type stubs, _simd and the C test-helper modules (except
#     _multiarray_tests: "import numpy" imports it).
#   - .pyc: one level (no -O/-OO copies), "unchecked-hash" (import never stats the .py; the
#     mtime-based check would also fail after the files are copied out of an APK).
#   - every shared library stripped; unstripped copies in build/python/unstripped.
#   - libpython linked with -Wl,-Bsymbolic-functions and compiled -fno-semantic-interposition (what
#     CPython itself adds for optimised builds): calls inside libpython bind at link time.
#
# Checks (after every build; see check_install): architecture, NEEDED, RUNPATH, SONAMEs, every
# undefined symbol resolved against Android API-29 stubs, PySide6/shiboken6 6.8.3 ABI against
# this libpython, OpenSSL exports what Qt's TLS plugin resolves (qt-openssl-symbols.txt), link
# tests. F180_QEMU_TEST=1 also runs the interpreter, numpy, TLS, ctypes and PySide6's QtCore on
# Android 10's real bionic under qemu-aarch64.
#
# Usage: tools/fission180/android/deps/python/build.sh
#   FORCE=1      rebuild everything (each step is otherwise skipped when its stamp matches)
#   JOBS=n       parallel jobs (default 2)
#   F180_RECHECK=1   run the checks and the size report again on an existing install
#   F180_QEMU_TEST=1 also run the build on Android 10's bionic under qemu-aarch64 (downloads the
#                    474 MB arm64 emulator image once; see qemu_test)

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../common.sh
source "${HERE}/../common.sh"

# ---------------------------------------------------------------------------------------------
# Versions and pins.
PY_VER="3.11.14"
PY_MM="3.11"
CPYTHON_GIT="https://github.com/python/cpython.git"
CPYTHON_COMMIT="cd1c3a6342869b7346c1b5c27b8de9c6ef9c4e69"          # tag v3.11.14 (peeled)
OPENSSL_VER="3.6.0"
OPENSSL_URL="https://github.com/openssl/openssl/releases/download/openssl-${OPENSSL_VER}/openssl-${OPENSSL_VER}.tar.gz"
OPENSSL_SHA256="b6a5f44b7eb69e3fa35dbf15524405b44837a481d43d81daddde3ff21fcbb8e9"
LIBFFI_VER="3.4.6"
LIBFFI_URL="https://github.com/libffi/libffi/releases/download/v${LIBFFI_VER}/libffi-${LIBFFI_VER}.tar.gz"
LIBFFI_SHA256="b0dea9df23c863a7a50e825440f3ebffabd65df1497108e5d437747843895a4e"
XZ_VER="5.8.1"
XZ_URL="https://github.com/tukaani-project/xz/releases/download/v${XZ_VER}/xz-${XZ_VER}.tar.gz"
XZ_SHA256="507825b599356c10dca1cd720c9d0d0c9d5400b9de300af00e4d1ea150795543"
BZIP2_VER="1.0.8"
BZIP2_GIT="https://github.com/python/cpython-source-deps.git"
BZIP2_COMMIT="05301997b2f9590f49c672cf3dfd3d3dfa7ad521"            # tag bzip2-1.0.8
SQLITE_VER="3.51.1"
SQLITE_GIT="https://github.com/sqlite/sqlite.git"
SQLITE_COMMIT="a1de06a4c639a5d741b2b424e5dfea45eaa30e70"           # tag version-3.51.1
SQLITE_CHECKIN="281fc0e9afc38674b9b0991943b9e9d1e64c6cbdb133d35f6f5c87ff6af38a88"
# sha256 of the official sqlite-autoconf-3510100 headers (as shipped in pixi.lock's
# conda-forge libsqlite-3.51.1-h0c1763c_0, include/): the generated ones must be identical.
SQLITE_H_SHA256="4340a24cda7bc436d62459c3c5237f67b9ab716ddca872faf8052d0ce0d97119"
SQLITE_EXT_H_SHA256="ea81fb7bd05882e0e0b92c4d60f677b205f7f1fbf085f218b12f0b5b3f0b9e48"
NUMPY_VER="1.26.4"
NUMPY_URL="https://github.com/numpy/numpy/releases/download/v${NUMPY_VER}/numpy-${NUMPY_VER}.tar.gz"
NUMPY_SHA256="2a02aba9ed12e4ac4eb3ea9421c420301a0c6460d9830d74a9df87efa4912010"
CYTHON_VER="3.0.8"
CYTHON_WHL="Cython-${CYTHON_VER}-cp311-cp311-manylinux_2_17_x86_64.manylinux2014_x86_64.whl"
CYTHON_URL="https://files.pythonhosted.org/packages/26/2c/6a887c957aa53e44f928119dea628a5dfacc8e875424034f5fecac9daba4/${CYTHON_WHL}"
CYTHON_SHA256="5a567d4b9ba70b26db89d75b243529de9e649a2f56384287533cf91512705bee"

# ---------------------------------------------------------------------------------------------
# Folders.
SRC_ROOT="${F180_SRC}/python"            # downloads/, git/ (bare repos), pristine source trees
DL="${SRC_ROOT}/downloads"
GITS="${SRC_ROOT}/git"
BUILD_ROOT="${F180_BUILD}/python"
STAMPS="${BUILD_ROOT}/stamps"
HOSTPY_PREFIX="${BUILD_ROOT}/host"       # CPython 3.11.14 for the build machine (--with-build-python)
HOSTPY="${HOSTPY_PREFIX}/bin/python${PY_MM}"
HOSTTOOLS="${BUILD_ROOT}/hosttools"      # Cython for the build machine
DEPS="${BUILD_ROOT}/deps"                # private prefix: static libffi, liblzma, libbz2, libsqlite3
OSSL_STAGE="${BUILD_ROOT}/openssl-stage/usr/local"
PY_STAGE_ROOT="${BUILD_ROOT}/cpython-stage"
PY_STAGE="${PY_STAGE_ROOT}/usr/local"
NP_STAGE_ROOT="${BUILD_ROOT}/numpy-stage"
# Pristine stages stay as "make install" left them; the trimmed, stripped, byte-compiled copies
# that go into the prefix are made from them every run (so that step can be re-run safely).
OSSL_FINAL="${BUILD_ROOT}/openssl-final"
PY_FINAL="${BUILD_ROOT}/cpython-final"
NP_FINAL="${BUILD_ROOT}/numpy-final"
UNSTRIPPED="${BUILD_ROOT}/unstripped"
MANIFEST="${BUILD_ROOT}/installed-files.txt"
STAMP="${BUILD_ROOT}/installed.stamp"
SITE="${F180_PREFIX}/lib/python${PY_MM}/site-packages"
F180_READELF="${F180_LLVM}/bin/llvm-readelf"  # (not READELF: native_env unsets that)
LLVM_STRIP="${F180_LLVM}/bin/llvm-strip"
NDK_SYSROOT="${F180_LLVM}/sysroot"
NDK_LIBDIR="${NDK_SYSROOT}/usr/lib/${F180_TRIPLE}"
mkdir -p "${DL}" "${GITS}" "${BUILD_ROOT}" "${STAMPS}"

# Flags for everything compiled for the Quest (the NDK CMake toolchain's defaults for API < 30,
# flags.cmake, plus -O2). -ffile-prefix-map keeps build-machine paths out of __FILE__ strings.
F180_CFLAGS="-O2 -fPIC -DANDROID -ffunction-sections -fdata-sections -funwind-tables"
F180_CFLAGS+=" -fstack-protector-strong -D_FORTIFY_SOURCE=2"
F180_CFLAGS+=" -ffile-prefix-map=${SRC_ROOT}/=src/ -ffile-prefix-map=${BUILD_ROOT}/=build/"
F180_LDFLAGS="-Wl,--gc-sections -Wl,--build-id=sha1 -Wl,--no-rosegment"

# Libraries an installed ELF may need besides the prefix's own (the task's allowed list).
ALLOWED_SYSTEM_LIBS=" libc.so libm.so libdl.so liblog.so libandroid.so libz.so libEGL.so libGLESv2.so libGLESv3.so libc++_shared.so "

# ---------------------------------------------------------------------------------------------
# Helpers.

# Cross toolchain for autoconf builds.
android_env() {
    export PATH="${F180_LLVM}/bin:${PATH}"
    export CC="${CC_ANDROID}" CXX="${CXX_ANDROID}"
    export AR="${F180_LLVM}/bin/llvm-ar" RANLIB="${F180_LLVM}/bin/llvm-ranlib"
    export NM="${F180_LLVM}/bin/llvm-nm" STRIP="${LLVM_STRIP}" READELF="${F180_READELF}"
    export LD="${F180_LLVM}/bin/ld.lld" OBJDUMP="${F180_LLVM}/bin/llvm-objdump"
    export CFLAGS="${F180_CFLAGS}" CXXFLAGS="${F180_CFLAGS}" LDFLAGS="${F180_LDFLAGS}"
    export CPPFLAGS=""
    # pkg-config must never see the build machine's .pc files.
    export PKG_CONFIG_LIBDIR="${DEPS}/lib/pkgconfig" PKG_CONFIG_PATH=""
    unset PKG_CONFIG_SYSROOT_DIR
}

# Plain build-machine toolchain (host CPython, the SQLite amalgamation generator).
native_env() {
    unset CC CXX AR RANLIB NM STRIP READELF LD OBJDUMP CFLAGS CXXFLAGS LDFLAGS CPPFLAGS
    unset PKG_CONFIG_LIBDIR PKG_CONFIG_PATH PKG_CONFIG_SYSROOT_DIR
}

# git_source NAME URL COMMIT DEST: the pinned commit, fetched once into a bare repository of our
# own (never the Fission checkout), exported with git archive into a new empty DEST.
git_source() {
    local name="$1" url="$2" commit="$3" dest="$4" repo="${GITS}/$1.git"
    if ! git --git-dir="${repo}" cat-file -e "${commit}^{commit}" 2>/dev/null; then
        rm -rf "${repo}"
        git init -q --bare "${repo}"
        git --git-dir="${repo}" fetch -q --depth 1 "${url}" "${commit}"
    fi
    [ "$(git --git-dir="${repo}" rev-parse "${commit}^{commit}")" = "${commit}" ] \
        || { f180_log "python: ${name}: commit ${commit} not found"; return 1; }
    rm -rf "${dest}"
    mkdir -p "${dest}"
    git --git-dir="${repo}" archive --format=tar "${commit}" | tar --no-same-owner -x -C "${dest}"
}

# untar TARBALL TOPDIR DEST: extract into a new empty folder, move TOPDIR to DEST.
untar() {
    local tarball="$1" top="$2" dest="$3" tmp="$3.extract"
    rm -rf "${dest}" "${tmp}"
    mkdir -p "${tmp}"
    tar --no-same-owner -xzf "${tarball}" -C "${tmp}"
    [ -d "${tmp}/${top}" ] || { f180_log "python: unexpected layout in ${tarball}"; return 1; }
    mv "${tmp}/${top}" "${dest}"
    rmdir "${tmp}"
}

# Run a command with its output in LOG; on failure show the end of the log.
logged() {
    local log="$1"; shift
    if ! "$@" >"${log}" 2>&1; then
        tail -n 60 "${log}" >&2
        f180_log "python: failed: $* (log: ${log})"
        return 1
    fi
}

# Steps and their inputs. A step's stamp is the hash of its own code, the helpers, the pins and
# the stamps of the steps it depends on: change any of them and the step (and what follows) reruns.
STEPS=(host_python openssl libffi xz bzip2 sqlite cpython numpy)
step_deps() {
    case "$1" in
        cpython) echo "host_python openssl libffi xz bzip2 sqlite" ;;
        numpy) echo "host_python cpython" ;;
        *) echo "" ;;
    esac
}
step_hash() {
    local s="$1" d
    {
        declare -f "step_$1" android_env native_env git_source untar logged
        echo "${F180_CFLAGS}|${F180_LDFLAGS}|${F180_API}|${ANDROID_NDK_HOME}|${F180_PREFIX}"
        echo "${PY_VER} ${CPYTHON_COMMIT} ${OPENSSL_SHA256} ${LIBFFI_SHA256} ${XZ_SHA256}"
        echo "${BZIP2_COMMIT} ${SQLITE_COMMIT} ${NUMPY_SHA256} ${CYTHON_SHA256}"
        [ "${s}" != cpython ] || sha256sum "${HERE}/libpython-soname.patch" | cut -d' ' -f1
        for d in $(step_deps "${s}"); do cat "${STAMPS}/${d}" 2>/dev/null || echo "missing ${d}"; done
    } | sha256sum | cut -d' ' -f1
}
step_done() { [ "${FORCE:-0}" != 1 ] && [ -f "${STAMPS}/$1" ] && [ "$(cat "${STAMPS}/$1")" = "$(step_hash "$1")" ]; }
# run_step NAME: runs inside the locked build session (see __build at the end).
run_step() {
    local s="$1"
    if step_done "${s}"; then
        f180_log "python: step ${s}: up to date"
        return 0
    fi
    rm -f "${STAMPS}/${s}" "${STAMP}"
    f180_log "python: step ${s}"
    ( "step_${s}" )
    step_hash "${s}" > "${STAMPS}/${s}"
}

# =============================================================================================
# Step: CPython 3.11.14 for the build machine. Cross-compiling CPython needs a build-machine
# Python of the same version (--with-build-python: it freezes and deep-freezes the startup
# modules); the same tag is used so the bytecode compiled into libpython and the .pyc files are
# byte-identical to what the Quest's interpreter would produce. Also runs meson for numpy.
step_host_python() {
    native_env
    local src="${BUILD_ROOT}/host-src" b="${BUILD_ROOT}/host-build"
    git_source cpython "${CPYTHON_GIT}" "${CPYTHON_COMMIT}" "${src}"
    rm -rf "${b}" "${HOSTPY_PREFIX}"
    mkdir -p "${b}"
    f180_log "python: host CPython ${PY_VER}: configure"
    (cd "${b}" && logged "${b}/configure.log" "${src}/configure" --prefix="${HOSTPY_PREFIX}" \
        --disable-test-modules --without-ensurepip)
    f180_log "python: host CPython ${PY_VER}: compile (-j${F180_JOBS})"
    logged "${b}/make.log" make -C "${b}" -j"${F180_JOBS}"
    # make install byte-compiles with "compileall -j0" (one process per CPU): keep it on 2 CPUs.
    logged "${b}/install.log" taskset -c 0,1 make -C "${b}" install
    "${HOSTPY}" -c 'import sys, zlib, ssl; assert sys.version.startswith("3.11.14"), sys.version' \
        || { f180_log "python: host CPython is not 3.11.14 with zlib and ssl"; return 1; }

    # Cython 3.0.8 for numpy's build: the wheel unpacked, run through a wrapper.
    f180_fetch "${CYTHON_URL}" "${DL}/${CYTHON_WHL}" "${CYTHON_SHA256}"
    rm -rf "${HOSTTOOLS}"
    mkdir -p "${HOSTTOOLS}/site" "${HOSTTOOLS}/bin"
    "${HOSTPY}" -I -m zipfile -e "${DL}/${CYTHON_WHL}" "${HOSTTOOLS}/site"
    cat > "${HOSTTOOLS}/bin/cython" <<EOF
#!/bin/sh
PYTHONPATH="${HOSTTOOLS}/site" exec "${HOSTPY}" -m cython "\$@"
EOF
    chmod +x "${HOSTTOOLS}/bin/cython"
    "${HOSTTOOLS}/bin/cython" --version 2>&1 | grep -q "${CYTHON_VER}" \
        || { f180_log "python: Cython ${CYTHON_VER} does not run"; return 1; }
}

# =============================================================================================
# Step: OpenSSL 3.6.0, shared, as libcrypto_3.so / libssl_3.so (OpenSSL's "shlib_variant": the
# variant is part of the file name and the SONAME). In-tree build (its sources' __FILE__ names are
# then relative: no build-machine path in the library); OPENSSLDIR /usr/local/ssl does not exist
# on Android and cannot be created by an app, so no config file or CA store is read from there:
# CA certificates must be given to Python/Qt by the app (see the coordinator notes).
# Disabled, all unused by CPython 3.11 (Modules/_ssl.c, _hashopenssl.c) and Qt 6.8.3's TLS
# plugin (its symbol list): quic cmp ts srp (protocol modules), engine module legacy (nothing
# loads engines/providers; legacy-only digests such as MD4 are gone from hashlib), apps tests docs.
# Kept: everything Qt resolves (DTLS, OCSP, PKCS12, PSK, deprecated RSA/DH/DSA/EC calls).
step_openssl() {
    android_env
    export ANDROID_NDK_ROOT="${ANDROID_NDK_HOME}"
    unset CFLAGS CXXFLAGS LDFLAGS CPPFLAGS CC CXX AR RANLIB NM STRIP LD    # Configure picks them
    local src="${BUILD_ROOT}/openssl"
    f180_fetch "${OPENSSL_URL}" "${DL}/openssl-${OPENSSL_VER}.tar.gz" "${OPENSSL_SHA256}"
    untar "${DL}/openssl-${OPENSSL_VER}.tar.gz" "openssl-${OPENSSL_VER}" "${src}"
    cat > "${src}/f180-android.conf" <<'EOF'
# Fission 180: android-arm64 with the "_3" variant (libcrypto_3.so, libssl_3.so).
my %targets = (
    "f180-android-arm64" => {
        inherit_from  => [ "android-arm64" ],
        shlib_variant => "_3",
    },
);
EOF
    f180_log "python: OpenSSL ${OPENSSL_VER}: configure"
    (cd "${src}" && logged "${src}/f180-configure.log" ./Configure \
        --config="${src}/f180-android.conf" f180-android-arm64 \
        -D__ANDROID_API__="${F180_API}" \
        --prefix=/usr/local --openssldir=/usr/local/ssl --libdir=lib \
        shared no-apps no-tests no-docs no-engine no-module no-legacy \
        no-quic no-cmp no-ts no-srp \
        -O2 -ffunction-sections -fdata-sections -funwind-tables -fstack-protector-strong \
        -D_FORTIFY_SOURCE=2 \
        -Wl,--gc-sections -Wl,--build-id=sha1 -Wl,--no-rosegment)
    f180_log "python: OpenSSL ${OPENSSL_VER}: compile (-j${F180_JOBS})"
    logged "${src}/f180-make.log" make -C "${src}" -j"${F180_JOBS}" build_libs
    rm -rf "${BUILD_ROOT}/openssl-stage"
    logged "${src}/f180-install.log" make -C "${src}" install_dev DESTDIR="${BUILD_ROOT}/openssl-stage"
}

# =============================================================================================
# Step: libffi 3.4.6, static (linked into _ctypes only: no extra .so to load).
step_libffi() {
    android_env
    local src="${BUILD_ROOT}/libffi-src" b="${BUILD_ROOT}/libffi-build"
    f180_fetch "${LIBFFI_URL}" "${DL}/libffi-${LIBFFI_VER}.tar.gz" "${LIBFFI_SHA256}"
    untar "${DL}/libffi-${LIBFFI_VER}.tar.gz" "libffi-${LIBFFI_VER}" "${src}"
    rm -rf "${b}" "${DEPS}/lib/libffi"* "${DEPS}/include/ffi"*
    mkdir -p "${b}"
    f180_log "python: libffi ${LIBFFI_VER}: configure, compile, install"
    (cd "${b}" && logged "${b}/configure.log" "${src}/configure" \
        --host="${F180_TRIPLE}" --build=x86_64-pc-linux-gnu --prefix="${DEPS}" \
        --disable-shared --enable-static --with-pic --disable-docs --disable-multi-os-directory)
    logged "${b}/make.log" make -C "${b}" -j"${F180_JOBS}"
    logged "${b}/install.log" make -C "${b}" install
}

# =============================================================================================
# Step: xz 5.8.1's liblzma, static (linked into _lzma only). No xz/xzdec/lzmainfo tools,
# scripts, docs or translations.
step_xz() {
    android_env
    local src="${BUILD_ROOT}/xz-src" b="${BUILD_ROOT}/xz-build"
    f180_fetch "${XZ_URL}" "${DL}/xz-${XZ_VER}.tar.gz" "${XZ_SHA256}"
    untar "${DL}/xz-${XZ_VER}.tar.gz" "xz-${XZ_VER}" "${src}"
    rm -rf "${b}" "${DEPS}/lib/liblzma"* "${DEPS}/include/lzma"*
    mkdir -p "${b}"
    f180_log "python: xz ${XZ_VER}: configure, compile, install"
    (cd "${b}" && logged "${b}/configure.log" "${src}/configure" \
        --host="${F180_TRIPLE}" --build=x86_64-pc-linux-gnu --prefix="${DEPS}" \
        --disable-shared --enable-static --with-pic \
        --disable-xz --disable-xzdec --disable-lzmadec --disable-lzmainfo --disable-lzma-links \
        --disable-scripts --disable-doc --disable-nls)
    logged "${b}/make.log" make -C "${b}" -j"${F180_JOBS}"
    logged "${b}/install.log" make -C "${b}" install
}

# =============================================================================================
# Step: bzip2 1.0.8's libbz2, static (linked into _bz2 only): its seven library sources compiled
# directly (upstream's Makefile also builds the bzip2 tools, not wanted).
step_bzip2() {
    android_env
    local src="${BUILD_ROOT}/bzip2-src" f
    git_source bzip2 "${BZIP2_GIT}" "${BZIP2_COMMIT}" "${src}"
    grep -q "bzip2/libbzip2 version ${BZIP2_VER}" "${src}/bzlib.h" \
        || { f180_log "python: bzip2 sources are not ${BZIP2_VER}"; return 1; }
    f180_log "python: bzip2 ${BZIP2_VER}: compile"
    for f in blocksort huffman crctable randtable compress decompress bzlib; do
        "${CC}" ${CFLAGS} -D_FILE_OFFSET_BITS=64 -c "${src}/${f}.c" -o "${src}/${f}.o"
    done
    mkdir -p "${DEPS}/lib" "${DEPS}/include"
    rm -f "${DEPS}/lib/libbz2.a"
    "${AR}" rcs "${DEPS}/lib/libbz2.a" "${src}"/{blocksort,huffman,crctable,randtable,compress,decompress,bzlib}.o
    cp -f "${src}/bzlib.h" "${DEPS}/include/bzlib.h"
}

# =============================================================================================
# Step: SQLite 3.51.1, static (linked into _sqlite3 only). The amalgamation (sqlite3.c) is made
# from the official sources with SQLite's own build on the build machine (autosetup's bundled
# jimsh: no Tcl needed), checked against the official headers, then compiled for the Quest.
# Options: SQLite's defaults, plus SQLITE_OMIT_LOAD_EXTENSION (CPython 3.11 already compiles
# _sqlite3 with it unless --enable-loadable-sqlite-extensions: no dlopen of extensions) and the
# HAVE_* that SQLite's configure finds on Linux and bionic has at API 29 (usleep: sub-second busy
# waits instead of whole seconds; the _r time functions: thread safety).
step_sqlite() {
    local gen="${BUILD_ROOT}/sqlite-gen" got
    git_source sqlite "${SQLITE_GIT}" "${SQLITE_COMMIT}" "${gen}"
    [ "$(cat "${gen}/VERSION")" = "${SQLITE_VER}" ] && [ "$(cat "${gen}/manifest.uuid")" = "${SQLITE_CHECKIN}" ] \
        || { f180_log "python: SQLite sources are not ${SQLITE_VER} (${SQLITE_CHECKIN})"; return 1; }
    native_env
    f180_log "python: SQLite ${SQLITE_VER}: generating the amalgamation on the build machine"
    (cd "${gen}" && logged "${gen}/f180-configure.log" ./configure --disable-tcl \
        && logged "${gen}/f180-make.log" make -j"${F180_JOBS}" sqlite3.c)
    got="$(sha256sum "${gen}/sqlite3.h" | cut -d' ' -f1)"
    [ "${got}" = "${SQLITE_H_SHA256}" ] || { f180_log "python: generated sqlite3.h differs from the official one (${got})"; return 1; }
    got="$(sha256sum "${gen}/src/sqlite3ext.h" | cut -d' ' -f1)"
    [ "${got}" = "${SQLITE_EXT_H_SHA256}" ] || { f180_log "python: sqlite3ext.h differs from the official one (${got})"; return 1; }
    android_env
    f180_log "python: SQLite ${SQLITE_VER}: compile"
    "${CC}" ${CFLAGS} -DSQLITE_OMIT_LOAD_EXTENSION=1 -DSQLITE_THREADSAFE=1 \
        -DHAVE_USLEEP=1 -DHAVE_LOCALTIME_R=1 -DHAVE_GMTIME_R=1 -DHAVE_FDATASYNC=1 \
        -DHAVE_STRERROR_R=1 -DHAVE_POSIX_FALLOCATE=1 \
        -c "${gen}/sqlite3.c" -o "${gen}/sqlite3.o"
    mkdir -p "${DEPS}/lib/pkgconfig" "${DEPS}/include"
    rm -f "${DEPS}/lib/libsqlite3.a"
    "${AR}" rcs "${DEPS}/lib/libsqlite3.a" "${gen}/sqlite3.o"
    cp -f "${gen}/sqlite3.h" "${gen}/src/sqlite3ext.h" "${DEPS}/include/"
    cat > "${DEPS}/lib/pkgconfig/sqlite3.pc" <<EOF
prefix=\${pcfiledir}/../..
libdir=\${prefix}/lib
includedir=\${prefix}/include
Name: SQLite
Description: SQL database engine (static, for CPython's _sqlite3)
Version: ${SQLITE_VER}
Libs: -L\${libdir} -lsqlite3 -lm
Cflags: -I\${includedir}
EOF
}

# =============================================================================================
# Step: CPython 3.11.14 for the Quest. In-tree build in its own copy of the sources (then
# getpath.c's compiled-in VPATH is "." instead of a build-machine path), libpython-soname.patch
# applied. Configure prefix stays /usr/local (as CPython 3.13's own Android build does): it is
# only the fallback when the app does not set PyConfig.home, and keeps build-machine paths out of
# libpython. Installed into a staging folder, trimmed, then copied into the prefix.
step_cpython() {
    android_env
    local src="${BUILD_ROOT}/cpython-cross"
    git_source cpython "${CPYTHON_GIT}" "${CPYTHON_COMMIT}" "${src}"
    patch -d "${src}" -p1 --forward --quiet < "${HERE}/libpython-soname.patch"
    # Static deps from DEPS (pkg-config: libffi, liblzma, sqlite3; bzip2 by header/library);
    # OpenSSL from its staging copy (same files as installed into the prefix, but no other
    # library of the shared prefix is visible to this build).
    export CPPFLAGS="-I${DEPS}/include"
    export LDFLAGS="-L${DEPS}/lib ${F180_LDFLAGS} -Wl,--as-needed -Wl,-Bsymbolic-functions"
    # CPython's own optimisation flags, -O2 instead of -O3 and no -g; -fwrapv is required by
    # CPython. -fno-semantic-interposition is what CPython adds for --enable-optimizations:
    # calls inside libpython are bound directly instead of through the PLT.
    export OPT="-DNDEBUG -fwrapv -O2 -Wall"
    export CFLAGS="${F180_CFLAGS} -fno-semantic-interposition -ffile-prefix-map=${src}/=cpython/"
    # Answers configure cannot find out when cross-compiling (it cannot run test programs):
    #   /dev/ptmx exists on Android, /dev/ptc does not (pty.openpty, os.openpty);
    #   named POSIX semaphores: bionic's sem_open always fails (ENOSYS), so _multiprocessing is
    #   built without SemLock and multiprocessing.synchronize says "lacks a functioning sem_open"
    #   (multiprocessing.cpu_count, the only use in src/, is unaffected);
    #   --with-computed-gotos: configure's run test would answer "no" when cross-compiling, and
    #   computed gotos are the fast bytecode dispatch clang supports.
    export ac_cv_file__dev_ptmx=yes ac_cv_file__dev_ptc=no
    export ac_cv_posix_semaphores_enabled=no
    # Modules not built (n/a = not available here): see the header.
    local m
    for m in _tkinter _gdbm nis _crypt spwd ossaudiodev _uuid audioop _xxsubinterpreters \
             xxlimited xxlimited_35 _scproxy; do
        export "py_cv_module_${m}=n/a"
    done
    f180_log "python: CPython ${PY_VER} for ${F180_TRIPLE}${F180_API}: configure"
    (cd "${src}" && logged "${src}/f180-configure.log" ./configure \
        --host="${F180_TRIPLE}" --build=x86_64-pc-linux-gnu \
        --with-build-python="${HOSTPY}" \
        --enable-shared --without-static-libpython --without-ensurepip --disable-test-modules \
        --enable-ipv6 --with-computed-gotos --without-readline --with-dbmliborder= \
        --with-openssl="${OSSL_STAGE}")
    f180_log "python: CPython ${PY_VER}: compile (-j${F180_JOBS})"
    logged "${src}/f180-make.log" make -C "${src}" -j"${F180_JOBS}" INSTSONAME="libpython${PY_MM}.so"
    rm -rf "${PY_STAGE_ROOT}"
    logged "${src}/f180-install.log" taskset -c 0,1 make -C "${src}" install \
        DESTDIR="${PY_STAGE_ROOT}" INSTSONAME="libpython${PY_MM}.so"
}

# =============================================================================================
# Step: numpy 1.26.4 for the Quest, with numpy's own meson (vendored-meson, as its pyproject.toml
# says) and a cross file. meson asks "python" for the target's configuration: that python is the
# build machine's CPython 3.11.14 reading the Quest build's _sysconfigdata (with its /usr/local
# paths pointed at the prefix), so the extension suffix (.cpython-311.so) and headers
# (include/python3.11 of the Quest build, via python-3.11.pc) are the target's. libpython is
# linked with plain -L/-l flags: given through pkg-config, meson links it by full path and adds a
# build-time rpath whose text stays in the installed modules after meson removes the entry.
step_numpy() {
    native_env
    local src="${BUILD_ROOT}/numpy-src" b="${BUILD_ROOT}/numpy-build" x="${BUILD_ROOT}/numpy-cross"
    f180_fetch "${NUMPY_URL}" "${DL}/numpy-${NUMPY_VER}.tar.gz" "${NUMPY_SHA256}"
    untar "${DL}/numpy-${NUMPY_VER}.tar.gz" "numpy-${NUMPY_VER}" "${src}"
    rm -rf "${b}" "${x}" "${NP_STAGE_ROOT}"
    mkdir -p "${x}/sysconfig" "${x}/pkgconfig"
    sed -e "s|'/usr/local|'${F180_PREFIX}|g" -e "s|'LIBPC': '[^']*'|'LIBPC': '${x}/pkgconfig'|" \
        "${PY_STAGE}/lib/python${PY_MM}/_sysconfigdata__linux_.py" > "${x}/sysconfig/_sysconfigdata__linux_.py"
    sed -e "s|^prefix=.*|prefix=${F180_PREFIX}|" -e 's|^Libs:.*|Libs:|' \
        "${F180_PREFIX}/lib/pkgconfig/python-${PY_MM}.pc" > "${x}/pkgconfig/python-${PY_MM}.pc"
    cat > "${x}/target-python" <<EOF
#!/bin/sh
# The build machine's CPython ${PY_VER} describing the Quest's (Fission 180 numpy cross build).
export _PYTHON_HOST_PLATFORM=linux-aarch64
export _PYTHON_SYSCONFIGDATA_NAME=_sysconfigdata__linux_
export PYTHONPATH="${x}/sysconfig"
exec "${HOSTPY}" "\$@"
EOF
    chmod +x "${x}/target-python"
    local flags="'-O2', '-fPIC', '-DANDROID', '-ffunction-sections', '-fdata-sections', '-funwind-tables', '-fstack-protector-strong', '-D_FORTIFY_SOURCE=2', '-ffile-prefix-map=${src}/=numpy/', '-ffile-prefix-map=${b}/=numpy-build/'"
    cat > "${x}/android-arm64.ini" <<EOF
[binaries]
c = '${CC_ANDROID}'
cpp = '${CXX_ANDROID}'
ar = '${F180_LLVM}/bin/llvm-ar'
strip = '${LLVM_STRIP}'
pkg-config = '$(command -v pkg-config)'
python = '${x}/target-python'
cython = '${HOSTTOOLS}/bin/cython'

[host_machine]
system = 'android'
cpu_family = 'aarch64'
cpu = 'armv8-a'
endian = 'little'

[properties]
# aarch64 Android: long double is IEEE binary128 (numpy cannot run a test program to find out).
longdouble_format = 'IEEE_QUAD_LE'
needs_exe_wrapper = true

[built-in options]
c_args = [${flags}]
cpp_args = [${flags}]
c_link_args = ['-Wl,--gc-sections', '-Wl,--build-id=sha1', '-Wl,--no-rosegment', '-Wl,--as-needed', '-Wl,-Bsymbolic-functions', '-L${F180_PREFIX}/lib', '-lpython${PY_MM}']
cpp_link_args = ['-Wl,--gc-sections', '-Wl,--build-id=sha1', '-Wl,--no-rosegment', '-Wl,--as-needed', '-Wl,-Bsymbolic-functions', '-L${F180_PREFIX}/lib', '-lpython${PY_MM}']
EOF
    export PKG_CONFIG_LIBDIR="${x}/pkgconfig" PKG_CONFIG_PATH=""
    # Cython runs on the build machine: meson looks for it there (PATH), not in the cross file;
    # numpy's code generators (_build_utils/tempita.py) import it from the build machine's Python.
    export PATH="${HOSTTOOLS}/bin:${PATH}" PYTHONPATH="${HOSTTOOLS}/site"
    f180_log "python: numpy ${NUMPY_VER}: meson setup"
    (cd "${src}" && logged "${x}/setup.log" "${HOSTPY}" vendored-meson/meson/meson.py setup "${b}" \
        --cross-file "${x}/android-arm64.ini" --prefix=/usr/local \
        -Ddebug=false -Doptimization=plain -Db_ndebug=true -Db_pie=false \
        -Dpython.install_env=prefix \
        -Dblas=none -Dlapack=none -Dallow-noblas=true -Dtest-simd=[])
    # Nothing of the build machine's Python may reach the compile lines.
    if grep -q -e "${HOSTPY_PREFIX}/include" -e "/usr/include/python" "${b}/build.ninja"; then
        f180_log "python: numpy: build-machine Python headers in build.ninja"; return 1
    fi
    grep -q -- "-lpython${PY_MM}" "${b}/build.ninja" \
        || { f180_log "python: numpy: extension modules would not link libpython${PY_MM}.so"; return 1; }
    if grep -q -- "-rpath" "${b}/build.ninja"; then
        f180_log "python: numpy: meson adds an rpath"; return 1
    fi
    f180_log "python: numpy ${NUMPY_VER}: compile (-j${F180_JOBS})"
    logged "${x}/compile.log" ninja -C "${b}" -j"${F180_JOBS}"
    logged "${x}/install.log" "${HOSTPY}" "${src}/vendored-meson/meson/meson.py" install -C "${b}" \
        --destdir "${NP_STAGE_ROOT}" --no-rebuild
}

# =============================================================================================
# After the steps (fast, no lock): trim, strip, byte-compile, copy into the prefix.

# strip_elf FILE: keep an unstripped copy under UNSTRIPPED (same relative path), strip in place.
strip_elf() {
    local f="$1" rel="$2"
    mkdir -p "$(dirname "${UNSTRIPPED}/${rel}")"
    cp -f "${f}" "${UNSTRIPPED}/${rel}"
    "${LLVM_STRIP}" --strip-unneeded "${f}"
}

# byte_compile DIR STRIP_PREFIX: one .pyc per module, optimisation level 0, unchecked-hash.
byte_compile() {
    find "$1" -name __pycache__ -type d -prune -exec rm -rf {} +
    "${HOSTPY}" -I -m compileall -q -j "${F180_JOBS}" -o 0 --invalidation-mode unchecked-hash \
        -s "$2" -p /usr/local -x '(^|/)(bad_coding|badsyntax)' "$1" >/dev/null || true
    # compileall reports files it cannot compile through its exit status: list them instead.
    local missing
    missing="$(cd "$1" && find . -name '*.py' -not -path '*/__pycache__/*' | while read -r p; do
        d="$(dirname "${p}")"; n="$(basename "${p}" .py)"
        [ -f "${d}/__pycache__/${n}.cpython-311.pyc" ] || echo "${p}"; done)"
    if [ -n "${missing}" ]; then
        f180_log "python: not byte-compiled (syntax for another Python version, never imported):"
        sed 's/^/    /' <<<"${missing}"
    fi
}

finish_cpython() {
    local st="${PY_FINAL}" lib="${PY_FINAL}/lib/python${PY_MM}" f
    [ -f "${PY_STAGE}/lib/libpython${PY_MM}.so" ] || { f180_log "python: CPython stage missing"; return 1; }
    rm -rf "${PY_FINAL}"
    cp -a "${PY_STAGE}" "${PY_FINAL}"
    f180_log "python: CPython: trimming the staged install"
    # Desktop/developer tools that cannot run on the headset.
    rm -rf "${st}/share" "${st}/bin/idle"* "${st}/bin/pydoc"* "${st}/bin/2to3"* \
        "${st}/bin/python3-config" "${st}/bin/python${PY_MM}-config" "${st}/bin/python3"
    rm -rf "${lib}/idlelib" "${lib}/tkinter" "${lib}/turtledemo" "${lib}/turtle.py" \
        "${lib}/ensurepip" "${lib}/lib2to3" "${lib}/venv" "${lib}/test" \
        "${lib}/ctypes/test" "${lib}/distutils/tests" "${lib}/sqlite3/test" "${lib}/unittest/test" \
        "${lib}/tkinter" "${lib}/lib-dynload/"*_test*.so
    # Relocatable pkg-config files (prefix taken from where the .pc file is).
    for f in "${st}/lib/pkgconfig/"python*.pc; do
        [ -L "${f}" ] && continue
        sed -i 's|^prefix=.*|prefix=${pcfiledir}/../..|' "${f}"
    done
    # On Android an extension module must name libpython in DT_NEEDED (configure.ac: LIBPYTHON
    # "On Android and Cygwin the shared libraries must be linked with libpython"); 3.11's
    # python.pc.in still says "Libs:" (empty), so modules built through pkg-config (numpy's meson)
    # would not. CPython 3.13 has "Libs: -L${libdir} @LIBPYTHON@": the same line, filled in.
    sed -i 's|^Libs:[[:space:]]*$|Libs: -L${libdir} -lpython'"${PY_MM}"'|' "${st}/lib/pkgconfig/python-${PY_MM}.pc"
    grep -q "^Libs: -L\${libdir} -lpython${PY_MM}$" "${st}/lib/pkgconfig/python-${PY_MM}.pc" \
        || { f180_log "python: python-${PY_MM}.pc Libs line not as expected"; return 1; }
    # Strip (unstripped copies kept).
    rm -rf "${UNSTRIPPED}/cpython"
    strip_elf "${st}/lib/libpython${PY_MM}.so" "cpython/lib/libpython${PY_MM}.so"
    strip_elf "${st}/bin/python${PY_MM}" "cpython/bin/python${PY_MM}"
    for f in "${lib}/lib-dynload/"*.so; do
        strip_elf "${f}" "cpython/lib/python${PY_MM}/lib-dynload/$(basename "${f}")"
    done
    f180_log "python: CPython: byte-compiling the standard library"
    byte_compile "${lib}" "${PY_FINAL}"
}

finish_numpy() {
    local site="${NP_FINAL}/lib/python${PY_MM}/site-packages" np f rel
    np="${site}/numpy"
    [ -f "${NP_STAGE_ROOT}/usr/local/lib/python${PY_MM}/site-packages/numpy/__init__.py" ] \
        || { f180_log "python: numpy stage missing"; return 1; }
    rm -rf "${NP_FINAL}"
    cp -a "${NP_STAGE_ROOT}/usr/local" "${NP_FINAL}"
    f180_log "python: numpy: trimming the staged install"
    # Build tools and test material that cannot run (or are never imported) on the headset.
    find "${np}" -type d -name tests -prune -exec rm -rf {} +
    # These C test-helper modules are imported only by numpy's tests (conftest.py) and the
    # deprecated numpy.core.umath_tests shim; _simd is the SIMD test module. _multiarray_tests
    # stays: numpy/core/_add_newdocs.py imports it while "import numpy" runs (found by the qemu run).
    rm -rf "${np}/f2py" "${np}/distutils" "${np}/_pyinstaller" "${np}/random/_examples" \
        "${np}/core/_simd"*.so "${np}/conftest.py" "${np}/core/umath_tests.py"
    for f in _operand_flag_tests _struct_ufunc_tests _umath_tests _rational_tests; do
        rm -f "${np}/core/${f}".cpython-311.so
    done
    find "${np}" -name '*.pyi' -delete
    rm -rf "${UNSTRIPPED}/numpy"
    while IFS= read -r f; do
        rel="${f#"${site}/"}"
        strip_elf "${f}" "${rel}"
    done < <(find "${np}" -name '*.so')
    f180_log "python: numpy: byte-compiling"
    byte_compile "${np}" "${NP_FINAL}"
    # Package metadata (meson install writes none): importlib.metadata.version("numpy") works.
    local di="${site}/numpy-${NUMPY_VER}.dist-info"
    rm -rf "${di}"
    mkdir -p "${di}"
    cp "${BUILD_ROOT}/numpy-src/PKG-INFO" "${di}/METADATA"
    echo "fission180-android-build" > "${di}/INSTALLER"
    printf 'Wheel-Version: 1.0\nGenerator: fission180 build.sh\nRoot-Is-Purelib: false\nTag: cp311-cp311-linux_aarch64\n' > "${di}/WHEEL"
    (cd "${site}" && "${HOSTPY}" -I - "numpy" "numpy-${NUMPY_VER}.dist-info" > "${di}/RECORD" <<'EOF'
import base64, hashlib, os, sys
rows = []
for top in sys.argv[1:]:
    for d, _, files in os.walk(top):
        for n in sorted(files):
            p = os.path.join(d, n)
            if p.endswith("RECORD"):
                continue
            h = base64.urlsafe_b64encode(hashlib.sha256(open(p, "rb").read()).digest()).rstrip(b"=")
            rows.append(f"{p},sha256={h.decode()},{os.path.getsize(p)}")
rows.append(f"{sys.argv[2]}/RECORD,,")
print("\n".join(sorted(rows)))
EOF
    )
}

# Copy a staged tree into the prefix, recording every file in the manifest. Files of an earlier
# install of this script (previous manifest) are removed first; nothing else in the shared prefix
# is touched (PySide6, shiboken6 and other libraries live there too).
install_into_prefix() {
    local rel d from
    if [ -f "${MANIFEST}" ]; then
        while IFS= read -r rel; do rm -f "${F180_PREFIX}/${rel}"; done < "${MANIFEST}"
        # Folders this script's files left empty (never inside other packages in site-packages).
        for d in "include/python${PY_MM}" "include/openssl" "lib/cmake/OpenSSL" \
                 "lib/python${PY_MM}/site-packages/numpy" "lib/python${PY_MM}/site-packages/numpy-${NUMPY_VER}.dist-info"; do
            [ -d "${F180_PREFIX}/${d}" ] && find "${F180_PREFIX}/${d}" -depth -type d -empty -delete
        done
        if [ -d "${F180_PREFIX}/lib/python${PY_MM}" ]; then
            find "${F180_PREFIX}/lib/python${PY_MM}" -mindepth 1 -maxdepth 1 -type d -not -name site-packages \
                -exec find {} -depth -type d -empty -delete \;
        fi
    fi
    : > "${MANIFEST}.new"
    for from in "${OSSL_FINAL}" "${PY_FINAL}" "${NP_FINAL}"; do
        [ -d "${from}" ] || continue
        (cd "${from}" && find . \( -type f -o -type l \) -printf '%P\n') >> "${MANIFEST}.new"
        (cd "${from}" && tar -cf - .) | (cd "${F180_PREFIX}" && tar --no-same-owner -xf -)
    done
    sort -u "${MANIFEST}.new" > "${MANIFEST}"
    rm -f "${MANIFEST}.new"
}

finish_openssl() {
    local st="${OSSL_FINAL}" f
    [ -f "${OSSL_STAGE}/lib/libcrypto_3.so" ] || { f180_log "python: OpenSSL stage missing"; return 1; }
    rm -rf "${OSSL_FINAL}"
    cp -a "${OSSL_STAGE}" "${OSSL_FINAL}"
    # Static archives are not wanted in the shared prefix (Python links the shared ones; static
    # copies would let another library embed a second OpenSSL).
    rm -f "${st}/lib/libcrypto.a" "${st}/lib/libssl.a"
    rm -rf "${st}/share" "${st}/bin"
    for f in "${st}/lib/pkgconfig/"*.pc; do
        sed -i -e 's|^prefix=.*|prefix=${pcfiledir}/../..|' -e 's|^exec_prefix=.*|exec_prefix=${prefix}|' \
            -e 's|^libdir=.*|libdir=${exec_prefix}/lib|' -e 's|^includedir=.*|includedir=${prefix}/include|' "${f}"
    done
    rm -rf "${UNSTRIPPED}/openssl"
    strip_elf "${st}/lib/libcrypto_3.so" "openssl/libcrypto_3.so"
    strip_elf "${st}/lib/libssl_3.so" "openssl/libssl_3.so"
}

# =============================================================================================
# Checks.
#   1. every installed ELF is aarch64 Android (f180_check_elf) with no RUNPATH/RPATH and NEEDED
#      only Android system libraries, libc++_shared.so or libraries in the prefix;
#   2. every undefined symbol of every installed ELF is defined by its NEEDED libraries
#      (transitively), with the NDK's API-29 stubs standing for Android's system libraries: a
#      dlopen on the headset cannot fail on a missing symbol or on an API newer than 29;
#   3. ABI: libpython3.11.so's SONAME is the name PySide6/shiboken6 6.8.3 need, and it exports
#      every Python C-API symbol they import;
#   4. link tests with the NDK against the installed headers and libraries: an embedding program
#      (PyConfig, Py_InitializeFromConfig), an OpenSSL client, a numpy C-API extension module;
#   5. no build-machine path inside the installed libraries;
#   6. OpenSSL exports every function Qt 6.8.3's TLS plugin resolves by name (qt-openssl-symbols.txt).
write_checker() {
    cat > "${BUILD_ROOT}/elfcheck.py" <<'EOF'
"""Fission 180: undefined-symbol closure check for Android ELF files (reads llvm-readelf output)."""
import os, subprocess, sys

readelf, prefix_lib, ndk_api_lib, ndk_lib = sys.argv[1:5]
files = sys.argv[5:]
cache = {}

def dyn(path):
    if path in cache:
        return cache[path]
    out = subprocess.run([readelf, "-W", "--dyn-syms", "-d", path], capture_output=True, text=True, check=True).stdout
    needed, defined, undefined, in_syms = [], set(), set(), False
    for line in out.splitlines():
        if "(NEEDED)" in line:
            needed.append(line.rsplit("[", 1)[1].rstrip("]"))
        elif line.startswith("Symbol table '.dynsym'"):
            in_syms = True
        elif in_syms:
            parts = line.split()
            if len(parts) < 8 or not parts[0].rstrip(":").isdigit():
                continue
            bind, vis, ndx, name = parts[4], parts[5], parts[6], parts[7]
            name = name.split("@")[0]
            if not name:
                continue
            if ndx == "UND":
                if bind != "WEAK":
                    undefined.add(name)
            elif bind in ("GLOBAL", "WEAK", "UNIQUE") and vis in ("DEFAULT", "PROTECTED"):
                defined.add(name)
    cache[path] = (needed, defined, undefined)
    return cache[path]

extra = [d for d in os.environ.get("F180_EXTRA_LIBDIRS", "").split(":") if d]

def locate(name, origin):
    for d in [os.path.dirname(origin), prefix_lib] + extra + [ndk_api_lib, ndk_lib]:
        p = os.path.join(d, name)
        if os.path.isfile(p):
            return p
    return None

bad = 0
for f in files:
    needed, _, undefined = dyn(f)
    seen, queue, provided, unresolved = set(), list(needed), set(), []
    while queue:
        n = queue.pop(0)
        if n in seen:
            continue
        seen.add(n)
        p = locate(n, f)
        if p is None:
            unresolved.append(n)
            continue
        nn, d, _ = dyn(p)
        provided |= d
        queue.extend(nn)
    missing = sorted(undefined - provided)
    if unresolved or missing:
        bad = 1
        print(f"[Fission 180] {f}: unresolved NEEDED {unresolved} missing symbols {missing[:20]}"
              f"{' ...' if len(missing) > 20 else ''}")
print(f"[Fission 180] symbol closure: {len(files)} files checked, {'FAILED' if bad else 'all undefined symbols resolved'}")
sys.exit(bad)
EOF
}

installed_elves() {
    local rel
    while IFS= read -r rel; do
        case "${rel}" in
            *.so|*.so.*|bin/python${PY_MM})
                [ -L "${F180_PREFIX}/${rel}" ] && continue
                echo "${F180_PREFIX}/${rel}" ;;
        esac
    done < "${MANIFEST}"
}

check_install() {
    local bad=0 f n dyn elves
    mapfile -t elves < <(installed_elves)
    f180_log "python: checking ${#elves[@]} installed ELF files (architecture, NEEDED, RUNPATH)"
    for f in "${elves[@]}"; do
        file -L "${f}" | grep -q "ARM aarch64" || { f180_log "python: not aarch64: ${f}"; bad=1; continue; }
        dyn="$("${F180_READELF}" -d "${f}")"
        if grep -Eq 'RUNPATH|RPATH' <<<"${dyn}"; then f180_log "python: RUNPATH/RPATH in ${f}"; bad=1; fi
        for n in $(awk '/NEEDED/ {gsub(/[\[\]]/, "", $NF); print $NF}' <<<"${dyn}"); do
            if [[ "${ALLOWED_SYSTEM_LIBS}" != *" ${n} "* ]] && [ ! -f "${F180_PREFIX}/lib/${n}" ]; then
                f180_log "python: ${f} needs ${n}: neither an Android system library nor in the prefix"; bad=1
            fi
        done
    done
    # The libraries most of the APK will load, with their NEEDED (f180_check_elf prints them).
    for f in "${F180_PREFIX}/lib/libpython${PY_MM}.so" "${F180_PREFIX}/lib/libcrypto_3.so" "${F180_PREFIX}/lib/libssl_3.so" \
             "${SITE}/numpy/core/_multiarray_umath.cpython-311.so"; do
        f180_log "python: $(basename "${f}")"
        f180_check_elf "${f}"
    done
    # Extension modules must name libpython (Android does not put the app's libraries in the
    # global symbol scope that a dlopen'd module could use instead).
    for f in "${elves[@]}"; do
        case "${f}" in *.cpython-311.so)
            grep -q "NEEDED.*\[libpython${PY_MM}\.so\]" <<<"$("${F180_READELF}" -d "${f}")" \
                || { f180_log "python: ${f} does not need libpython${PY_MM}.so"; bad=1; } ;;
        esac
    done
    grep -q "SONAME.*\[libpython${PY_MM}\.so\]" <<<"$("${F180_READELF}" -d "${F180_PREFIX}/lib/libpython${PY_MM}.so")" \
        || { f180_log "python: libpython SONAME is not libpython${PY_MM}.so"; bad=1; }
    grep -q 'SONAME.*\[libcrypto_3\.so\]' <<<"$("${F180_READELF}" -d "${F180_PREFIX}/lib/libcrypto_3.so")" \
        || { f180_log "python: libcrypto SONAME is not libcrypto_3.so"; bad=1; }
    grep -q 'SONAME.*\[libssl_3\.so\]' <<<"$("${F180_READELF}" -d "${F180_PREFIX}/lib/libssl_3.so")" \
        || { f180_log "python: libssl SONAME is not libssl_3.so"; bad=1; }
    # No build-machine path inside the libraries. One known exception, reported: Cython gives the
    # code objects of numpy/random/bit_generator.pyx (compiled with binding=True) the .pyx file's
    # absolute path as co_filename (what a traceback prints); it is never opened (conda-forge's
    # numpy carries its build path the same way).
    local hits
    for f in "${elves[@]}"; do
        hits="$(strings -a "${f}" | grep -F -e "${F180_REPO}" -e "${ANDROID_NDK_HOME}" || true)"
        [ -n "${hits}" ] || continue
        if grep -qv "^${BUILD_ROOT}/numpy-src/numpy/.*\.pyx$" <<<"${hits}"; then
            f180_log "python: build-machine path inside ${f}: ${hits}"; bad=1
        else
            f180_log "python: note: $(basename "${f}") names its Cython source as ${hits} (traceback file name only)"
        fi
    done
    # Every OpenSSL function Qt 6.8.3's TLS plugin resolves by name exists (qt-openssl-symbols.txt).
    local ossl_exports qt_missing
    ossl_exports="$(for f in "${F180_PREFIX}/lib/libssl_3.so" "${F180_PREFIX}/lib/libcrypto_3.so"; do
        "${F180_READELF}" -W --dyn-syms "${f}" | awk '$7 != "UND" && $5 == "GLOBAL" {sub(/@.*/, "", $8); print $8}'; done | sort -u)"
    qt_missing="$(comm -23 <(grep -v '^#' "${HERE}/qt-openssl-symbols.txt" | sort -u) <(echo "${ossl_exports}"))"
    if [ -n "${qt_missing}" ]; then
        f180_log "python: OpenSSL lacks functions Qt's TLS plugin resolves: $(echo ${qt_missing})"; bad=1
    else
        f180_log "python: OpenSSL exports all $(grep -vc '^#' "${HERE}/qt-openssl-symbols.txt") functions Qt 6.8.3's TLS plugin resolves"
    fi
    [ "${bad}" = 0 ] || return 1

    write_checker
    "${HOSTPY}" -I "${BUILD_ROOT}/elfcheck.py" "${F180_READELF}" "${F180_PREFIX}/lib" \
        "${NDK_LIBDIR}/${F180_API}" "${NDK_LIBDIR}" "${elves[@]}"

    # ABI against Qt's PySide6 / shiboken6 6.8.3 Android wheels (unpacked by deps/qt-pyside), for
    # the modules whose Qt libraries are installed: (a) every Python C-API symbol they import
    # (an undefined Py*/_Py* symbol not defined by shiboken6/pyside6 themselves) is exported by
    # this libpython; (b) the full closure check (their Qt, shiboken6, pyside6 and this
    # libpython, Android API 34 stubs: PySide6's libraries target API 34).
    local qtlib="${F180_ANDROID}/qt/6.8.3/android_arm64_v8a/lib" pyside_sos=() n ok
    if [ -d "${SITE}/PySide6" ] && [ -d "${qtlib}" ]; then
        for f in "${SITE}"/shiboken6/*.so "${SITE}"/PySide6/*.so; do
            ok=1
            for n in $("${F180_READELF}" -d "${f}" | awk '/NEEDED/ {gsub(/[\[\]]/, "", $NF); print $NF}' | grep '^libQt6'); do
                [ -f "${qtlib}/${n}" ] || ok=0
            done
            [ "${ok}" = 1 ] && pyside_sos+=("${f}")
        done
        local exported provided needed_syms missing_abi
        exported="$("${F180_READELF}" -W --dyn-syms "${F180_PREFIX}/lib/libpython${PY_MM}.so" \
            | awk '$7 != "UND" && ($5 == "GLOBAL" || $5 == "WEAK") && $6 == "DEFAULT" {sub(/@.*/, "", $8); print $8}' | sort -u)"
        provided="$(for f in "${SITE}"/shiboken6/libshiboken6*.so "${SITE}"/PySide6/libpyside6*.so; do
            "${F180_READELF}" -W --dyn-syms "${f}" | awk '$7 != "UND" {sub(/@.*/, "", $8); print $8}'; done | sort -u)"
        needed_syms="$(for f in "${pyside_sos[@]}"; do "${F180_READELF}" -W --dyn-syms "${f}" | awk '$7 == "UND" {sub(/@.*/, "", $8); print $8}'; done \
            | grep -E '^_?Py' | sort -u | comm -23 - <(echo "${provided}"))"
        missing_abi="$(comm -23 <(echo "${needed_syms}") <(echo "${exported}"))"
        if [ -n "${missing_abi}" ]; then
            f180_log "python: libpython lacks Python C-API symbols PySide6/shiboken6 import: $(echo ${missing_abi})"; return 1
        fi
        F180_EXTRA_LIBDIRS="${SITE}/shiboken6:${SITE}/PySide6:${qtlib}" "${HOSTPY}" -I "${BUILD_ROOT}/elfcheck.py" \
            "${F180_READELF}" "${F180_PREFIX}/lib" "${NDK_LIBDIR}/34" "${NDK_LIBDIR}" "${pyside_sos[@]}"
        local pyneed
        pyneed="$(for f in "${pyside_sos[@]}"; do "${F180_READELF}" -d "${f}" | grep -o 'libpython[^]]*'; done | sort -u | tr '\n' ' ')"
        f180_log "python: PySide6/shiboken6: ${#pyside_sos[@]} modules (those whose Qt libraries are installed) need [${pyneed% }] and import $(wc -l <<<"${needed_syms}") Python C-API symbols: all exported by this libpython${PY_MM}.so"
    else
        f180_log "python: PySide6 or Qt not unpacked: ABI check against them skipped (run deps/qt-pyside/build.sh)"
    fi

    link_tests
}

link_tests() {
    local t="${BUILD_ROOT}/linktest" inc="${F180_PREFIX}/include/python${PY_MM}"
    rm -rf "${t}"; mkdir -p "${t}"
    # 1. Embedding (what the app's native code will do).
    cat > "${t}/embed.c" <<'EOF'
#define PY_SSIZE_T_CLEAN
#include <Python.h>
int main(int argc, char **argv) {
    PyConfig config;
    PyConfig_InitIsolatedConfig(&config);
    PyStatus status = PyConfig_SetBytesString(&config, &config.home, argc > 1 ? argv[1] : "/data/local/tmp/python");
    if (PyStatus_Exception(status)) goto fail;
    status = Py_InitializeFromConfig(&config);
    if (PyStatus_Exception(status)) goto fail;
    PyConfig_Clear(&config);
    PyRun_SimpleString("import sys, ssl, ctypes, zlib, bz2, lzma, sqlite3, decimal, json, select, socket\n"
                       "print(sys.version, ssl.OPENSSL_VERSION)\n");
    return Py_FinalizeEx() < 0 ? 120 : 0;
fail:
    PyConfig_Clear(&config);
    Py_ExitStatusException(status);
}
EOF
    "${CC_ANDROID}" -O2 -I"${inc}" "${t}/embed.c" -L"${F180_PREFIX}/lib" -lpython${PY_MM} -o "${t}/embed"
    grep -q "NEEDED.*\[libpython${PY_MM}\.so\]" <<<"$("${F180_READELF}" -d "${t}/embed")" \
        || { f180_log "python: embed link test does not need libpython${PY_MM}.so"; return 1; }
    # 2. OpenSSL client (what Python's _ssl and Qt's TLS plugin call).
    cat > "${t}/tls.c" <<'EOF'
#include <stdio.h>
#include <openssl/ssl.h>
#include <openssl/crypto.h>
int main(void) {
    SSL_CTX *ctx = SSL_CTX_new(TLS_client_method());
    if (!ctx) return 1;
    SSL_CTX_set_min_proto_version(ctx, TLS1_2_VERSION);
    SSL_CTX_set_default_verify_paths(ctx);
    printf("%s, %s\n", OpenSSL_version(OPENSSL_VERSION), OpenSSL_version(OPENSSL_DIR));
    SSL_CTX_free(ctx);
    return 0;
}
EOF
    "${CC_ANDROID}" -O2 -I"${F180_PREFIX}/include" "${t}/tls.c" -L"${F180_PREFIX}/lib" -lssl -lcrypto -o "${t}/tls"
    grep -q 'NEEDED.*\[libssl_3\.so\]' <<<"$("${F180_READELF}" -d "${t}/tls")" \
        || { f180_log "python: OpenSSL link test does not need libssl_3.so"; return 1; }
    # 3. A numpy C-API extension module (the way FreeCAD-side modules would use numpy).
    cat > "${t}/npytest.c" <<'EOF'
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#define NPY_NO_DEPRECATED_API NPY_1_7_API_VERSION
#include <numpy/arrayobject.h>
static PyObject *zeros3(PyObject *self, PyObject *args) {
    npy_intp dims[1] = {3};
    return PyArray_ZEROS(1, dims, NPY_DOUBLE, 0);
}
static PyMethodDef methods[] = {{"zeros3", zeros3, METH_NOARGS, NULL}, {NULL, NULL, 0, NULL}};
static struct PyModuleDef module = {PyModuleDef_HEAD_INIT, "npytest", NULL, -1, methods};
PyMODINIT_FUNC PyInit_npytest(void) { import_array(); return PyModule_Create(&module); }
EOF
    "${CC_ANDROID}" -O2 -fPIC -shared -I"${inc}" -I"${SITE}/numpy/core/include" "${t}/npytest.c" \
        -L"${F180_PREFIX}/lib" -lpython${PY_MM} -Wl,--no-undefined -o "${t}/npytest.cpython-311.so"
    for f in embed tls npytest.cpython-311.so; do f180_check_elf "${t}/${f}" >/dev/null; done
    "${HOSTPY}" -I "${BUILD_ROOT}/elfcheck.py" "${F180_READELF}" "${F180_PREFIX}/lib" \
        "${NDK_LIBDIR}/${F180_API}" "${NDK_LIBDIR}" "${t}/embed" "${t}/tls" "${t}/npytest.cpython-311.so"
    f180_log "python: link tests passed (embedding, OpenSSL client, numpy C-API module) in ${t}"
}

# =============================================================================================
# Optional (F180_QEMU_TEST=1, needs qemu-aarch64 and debugfs): RUN the build on Android's real C
# library. Android 10's arm64 emulator image (API 29 = our minimum) gives bionic's linker64,
# libc/libm/libdl, liblog, libz...; qemu-user runs our aarch64 python3.11 with them on this x86
# machine. Proves what static checks cannot: the interpreter starts, every extension module loads
# and works (OpenSSL handshake, libffi callbacks, numpy maths), PySide6's modules load against
# this libpython. Not the Quest (no GPU, no Horizon OS), but the same C library and loader rules.
QEMU_IMG_URL="https://dl.google.com/android/repository/sys-img/android/arm64-v8a-29_r08.zip"
QEMU_IMG_SHA256="7fd1610e16a69ac2e202278e82077de134ce404fe099d872019f69f3a340acdd"   # sha1 fa0d67d7... in Google's sys-img2-3.xml
qemu_root() {
    local dir="${SRC_ROOT}/android-runtime" root="${BUILD_ROOT}/qemu-root" zip l t
    zip="${dir}/arm64-v8a-29_r08.zip"
    [ -f "${root}/.ready" ] && return 0
    f180_fetch "${QEMU_IMG_URL}" "${zip}" "${QEMU_IMG_SHA256}"
    rm -rf "${dir}/arm64-v8a" "${root}"
    unzip -o -q "${zip}" arm64-v8a/system.img -d "${dir}"
    # system.img = GPT disk; its "super" partition holds the logical partitions (liblp metadata).
    "${HOSTPY}" -I - "${dir}/arm64-v8a/system.img" "${dir}/system.ext4" <<'EOF'
import struct, sys
img, out = sys.argv[1], sys.argv[2]
f = open(img, "rb")
f.seek(512); hdr = f.read(92)
assert hdr[:8] == b"EFI PART"
lba, n, size = struct.unpack_from("<QII", hdr, 72)
f.seek(lba * 512)
parts = {}
for _ in range(n):
    e = f.read(size)
    first, last = struct.unpack_from("<QQ", e, 32)
    parts[e[56:128].decode("utf-16-le").rstrip("\0")] = first * 512
sup = parts["super"]
f.seek(sup + 4096); g = f.read(4096)
assert struct.unpack_from("<I", g, 0)[0] == 0x616C4467            # LP geometry
max_size = struct.unpack_from("<I", g, 40)[0]
f.seek(sup + 3 * 4096); h = f.read(max_size)
assert struct.unpack_from("<I", h, 0)[0] == 0x414C5030            # LP metadata header
hsize = struct.unpack_from("<I", h, 8)[0]
(po, pn, ps), (eo, en, es) = struct.unpack_from("<III", h, 80), struct.unpack_from("<III", h, 92)
t = h[hsize:]
ext = [struct.unpack_from("<QIQI", t, eo + i * es) for i in range(en)]
for i in range(pn):
    e = t[po + i * ps: po + (i + 1) * ps]
    if e[:36].rstrip(b"\0") != b"system":
        continue
    first, num = struct.unpack_from("<II", e, 40)
    with open(out, "wb") as o:
        for nsec, kind, start, _ in ext[first:first + num]:
            assert kind == 0
            f.seek(sup + start * 512); left = nsec * 512
            while left:
                b = f.read(min(left, 1 << 24)); o.write(b); left -= len(b)
EOF
    mkdir -p "${root}/system/bin" "${root}/apex"
    debugfs -R "rdump /system/apex/com.android.runtime.debug ${root}/apex" "${dir}/system.ext4" >/dev/null 2>&1
    mv "${root}/apex/com.android.runtime.debug" "${root}/apex/com.android.runtime"
    debugfs -R "rdump /system/lib64 ${root}/system" "${dir}/system.ext4" >/dev/null 2>&1
    # Absolute symlinks (/apex/...) would point into the build machine: make them relative.
    while IFS= read -r l; do
        t="$(readlink "${l}")"
        case "${t}" in /*) ln -sfn "$(realpath -m --relative-to="$(dirname "${l}")" "${root}${t}")" "${l}" ;; esac
    done < <(find "${root}/system" "${root}/apex" -type l)
    cp "${root}/apex/com.android.runtime/bin/linker64" "${root}/system/bin/linker64"
    rm -rf "${dir}/arm64-v8a" "${dir}/system.ext4"
    [ -f "${root}/apex/com.android.runtime/lib64/bionic/libc.so" ] || { f180_log "python: no bionic in the image"; return 1; }
    touch "${root}/.ready"
}

qemu_test() {
    if ! command -v qemu-aarch64 >/dev/null || ! command -v debugfs >/dev/null; then
        f180_log "python: qemu run test skipped (needs qemu-aarch64 and debugfs)"; return 0
    fi
    qemu_root
    local root="${BUILD_ROOT}/qemu-root" t="${BUILD_ROOT}/qemu-test"
    local qtlib="${F180_ANDROID}/qt/6.8.3/android_arm64_v8a/lib"
    rm -rf "${t}"; mkdir -p "${t}/lib"
    cp "${NDK_LIBDIR}/libc++_shared.so" "${t}/lib/"
    openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -subj /CN=localhost \
        -days 2 -keyout "${t}/key.pem" -out "${t}/cert.pem" >/dev/null 2>&1
    cat > "${t}/quest_python_test.py" <<'EOF'
"""Fission 180: runs on the Quest build of CPython (bionic under qemu). Prints one line per check."""
import sys
STARTUP_MODULES = len(sys.modules)          # what the interpreter itself imported before this script
import os, time
results = []
def check(name, fn, optional=False):
    t0 = time.perf_counter()
    try:
        detail = fn()
        results.append(True)
        print(f"[Fission 180] OK   {name}: {detail} ({time.perf_counter() - t0:.2f} s under qemu)")
    except Exception as exc:
        results.append(optional)
        word = "INFO" if optional else "FAIL"
        print(f"[Fission 180] {word} {name}: {type(exc).__name__}: {exc}")

def interpreter():
    import sysconfig
    assert sys.version_info[:3] == (3, 11, 14)
    return (f"{sys.version.split()[0]} {sys.platform} api={sys.getandroidapilevel()} "
            f"soabi={sysconfig.get_config_var('SOABI')} home={sys.prefix}, "
            f"{STARTUP_MODULES} modules loaded at start-up")
def stdlib_imports():
    names = ("_ssl ssl hashlib hmac ctypes zlib bz2 lzma sqlite3 decimal _decimal json _json select "
             "socket struct mmap array math cmath datetime unicodedata pyexpat xml.etree.ElementTree "
             "xml.dom.minidom binascii zipfile tempfile subprocess threading queue uuid random "
             "statistics base64 csv html secrets pickle fractions colorsys wave http.client "
             "urllib.request multiprocessing asyncio faulthandler resource signal platform cProfile "
             "pstats shlex glob difflib dis inspect runpy getpass importlib.metadata unittest "
             "sqlite3 _multiprocessing fcntl termios grp pwd _posixsubprocess _bisect _heapq _csv "
             "_struct _pickle _datetime _zoneinfo _sha512 _blake2 _sha3 _md5 _sha1 _sha256 _lsprof "
             "_queue _random _socket _statistics _contextvars _asyncio _elementtree _opcode "
             "_codecs_cn _codecs_jp _multibytecodec syslog").split()
    import importlib
    for n in names:
        importlib.import_module(n)
    return f"{len(set(names))} modules"
def pyc_mode():
    import os as m, importlib.util
    pyc = importlib.util.cache_from_source(m.__file__)
    flags = int.from_bytes(open(pyc, "rb").read(8)[4:8], "little")
    assert flags == 1, flags        # hash-based, not checked against the source
    return f"{os.path.basename(pyc)} flags={flags} (unchecked-hash)"
def compression():
    import zlib, bz2, lzma
    data = os.urandom(1000) * 50
    for mod in (zlib, bz2, lzma):
        assert mod.decompress(mod.compress(data)) == data
    return "zlib bz2 lzma round trips"
def hashes():
    import hashlib, hmac
    assert hashlib.sha256(b"abc").hexdigest().startswith("ba7816bf")
    assert hashlib.md5(b"abc").hexdigest() == "900150983cd24fb0d6963f7d28e17f72"
    assert hashlib.sha3_256(b"").hexdigest().startswith("a7ffc6f8")
    hashlib.blake2b(b"x").hexdigest(); hmac.new(b"k", b"m", "sha256").hexdigest()
    return f"{len(hashlib.algorithms_available)} algorithms available"
def tls_loopback():
    import ssl
    here = os.path.dirname(__file__)
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(os.path.join(here, "cert.pem"), os.path.join(here, "key.pem"))
    client = ssl.create_default_context(cafile=os.path.join(here, "cert.pem"))
    a, b = ssl.MemoryBIO(), ssl.MemoryBIO(); c, d = ssl.MemoryBIO(), ssl.MemoryBIO()
    s = server.wrap_bio(a, b, server_side=True)
    cl = client.wrap_bio(c, d, server_hostname="localhost")
    for _ in range(10):
        for obj, inp, out, peer_in in ((cl, c, d, a), (s, a, b, c)):
            try:
                obj.do_handshake()
            except ssl.SSLWantReadError:
                pass
            data = out.read()
            if data:
                peer_in.write(data)
    cl.write(b"ping"); a.write(d.read()); msg = s.read(4)
    assert msg == b"ping"
    return f"{ssl.OPENSSL_VERSION}, {cl.version()} {cl.cipher()[0]}"
def https_via_proxy():
    # A public file on a host the sandbox proxy serves (hosts in NO_PROXY would need DNS, which
    # this qemu setup does not have). The proxy re-signs TLS: SSL_CERT_FILE names its CA bundle.
    import urllib.request, ssl
    if not os.environ.get("HTTPS_PROXY"):
        return "skipped (no HTTPS_PROXY)"
    url = "https://raw.githubusercontent.com/python/cpython/v3.11.14/README.rst"
    with urllib.request.urlopen(url, timeout=60) as r:
        body = r.read(200)
        assert body.startswith(b"This is Python version 3.11.14"), body[:40]
        return f"HTTP {r.status} from {url.split('/')[2]}, certificate verified by OpenSSL 3.6.0 against SSL_CERT_FILE"
def ctypes_ffi():
    import ctypes
    libc = ctypes.CDLL("libc.so")
    assert libc.strlen(b"Fission") == 7
    CMP = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int))
    arr = (ctypes.c_int * 6)(5, 3, 9, 1, 7, 2)
    libc.qsort(arr, 6, ctypes.sizeof(ctypes.c_int), CMP(lambda x, y: x[0] - y[0]))
    assert list(arr) == [1, 2, 3, 5, 7, 9]
    ctypes.CDLL(None); ctypes.CDLL("libpython3.11.so"); ctypes.CDLL("libz.so")
    import ctypes.util
    return f"strlen, qsort with a Python callback (libffi closure), CDLL(None/by soname); find_library('c')={ctypes.util.find_library('c')}"
def sqlite():
    import sqlite3
    con = sqlite3.connect(":memory:")
    con.execute("create table t(x)"); con.executemany("insert into t values (?)", [(i,) for i in range(100)])
    assert con.execute("select sum(x) from t").fetchone()[0] == 4950
    return f"SQLite {sqlite3.sqlite_version}"
def decimal_json_threads():
    import decimal, json, threading, queue
    assert str(decimal.Decimal(1) / decimal.Decimal(7))[:8] == "0.142857"
    assert json.loads(json.dumps({"a": [1, 2.5, None]})) == {"a": [1, 2.5, None]}
    q = queue.Queue(); ts = [threading.Thread(target=q.put, args=(i,)) for i in range(8)]
    [t.start() for t in ts]; [t.join() for t in ts]
    return f"decimal (C), json, 8 threads; {os.cpu_count()} CPUs"
def numpy_checks():
    import numpy as np, importlib.metadata
    assert np.__version__ == "1.26.4" and importlib.metadata.version("numpy") == "1.26.4"
    rng = np.random.default_rng(1)
    m = rng.random((1000, 3, 3)) + np.eye(3) * 3
    b = rng.random((1000, 3, 1))
    x = np.linalg.solve(m, b)
    assert np.allclose(m @ x, b)
    assert np.allclose(np.linalg.det(m), [np.linalg.det(k) for k in m[:]])
    s = np.einsum("nij,nkj->nik", m, m)
    w = np.linalg.eigvalsh(s); assert (w > 0).all()
    v = rng.random(200000).astype(np.float32); assert (np.diff(np.sort(v)) >= 0).all()
    assert np.finfo(np.longdouble).nmant == 112        # IEEE binary128 on aarch64 Android
    feats = np.core._multiarray_umath.__cpu_features__
    on = [k for k, v in feats.items() if v]
    return f"numpy {np.__version__}: solve/det/eigvalsh on 1000 stacked 3x3, einsum, sort; CPU features in use {on}"
def pyside():
    import shiboken6, PySide6
    from PySide6 import QtCore
    return f"PySide6 {PySide6.__version__}, Qt {QtCore.qVersion()}, shiboken6 {shiboken6.__version__}"

for name, fn in [("interpreter", interpreter), ("stdlib imports", stdlib_imports), (".pyc", pyc_mode),
                 ("compression", compression), ("hashlib/hmac", hashes), ("TLS handshake", tls_loopback),
                 ("ctypes/libffi", ctypes_ffi), ("sqlite3", sqlite),
                 ("decimal/json/threads", decimal_json_threads), ("numpy", numpy_checks)]:
    check(name, fn)
# Need the network (the sandbox's proxy) and PySide6 + Qt from deps/qt-pyside: reported, not required.
check("HTTPS through the sandbox proxy", https_via_proxy, optional=True)
check("PySide6 + QtCore load against this libpython", pyside, optional=True)
print(f"[Fission 180] {sum(results)}/{len(results)} checks passed")
EOF
    f180_log "python: running the Quest build under qemu-aarch64 on Android 10's bionic"
    local status=0
    PYTHONHOME="${F180_PREFIX}" PYTHONDONTWRITEBYTECODE=1 SSL_CERT_FILE="${SSL_CERT_FILE:-/etc/ssl/certs/ca-certificates.crt}" \
        LD_LIBRARY_PATH="${F180_PREFIX}/lib:${t}/lib:${qtlib}" \
        timeout 1800 qemu-aarch64 -L "${root}" "${F180_PREFIX}/bin/python${PY_MM}" "${t}/quest_python_test.py" \
        2>&1 | tee "${t}/result.log" || status=1
    LD_LIBRARY_PATH="${F180_PREFIX}/lib:${t}/lib" timeout 600 qemu-aarch64 -L "${root}" \
        "${BUILD_ROOT}/linktest/embed" "${F180_PREFIX}" 2>&1 | tee -a "${t}/result.log" || status=1
    grep -q 'FAIL' "${t}/result.log" && status=1
    return "${status}"
}

module_report() {
    local dyn="${F180_PREFIX}/lib/python${PY_MM}/lib-dynload"
    f180_log "python: extension modules built ($(find "${dyn}" -name '*.so' | wc -l) in lib-dynload):"
    find "${dyn}" -name '*.so' -printf '%f\n' | sed 's/\.cpython-311\.so$//' | sort | tr '\n' ' ' | fold -s -w 96 | sed 's/^/    /'
    echo
    # From the install log: in a cross build CPython 3.11's "sharedmods" (setup.py) does not wait
    # for libpython3.11.so, so with -j2 its first pass in f180-make.log can report link failures
    # ("unable to find library -lpython3.11"); "make install" runs setup.py again once libpython
    # exists, and that pass is the one that counts.
    local log="${BUILD_ROOT}/cpython-cross/f180-install.log" missing
    missing="$(awk '/necessary bits to build these optional modules were not found/ {f = 1; next}
                    f && (/^$/ || /^To find/) {exit} f' "${log}" 2>/dev/null | tr -s ' \n' ' ')"
    [ -z "${missing// /}" ] || f180_log "python: not built (nothing to build them with, as intended): ${missing}"
    if grep -qE '^(Failed to build|The following modules .*removed)' "${log}" 2>/dev/null; then
        grep -E '^(Failed to build|The following modules .*removed)' -A4 "${log}" | sed 's/^/    /'
        f180_log "python: setup.py failed to build modules (see ${log})"; return 1
    fi
}

report_sizes() {
    local lib="${F180_PREFIX}/lib/python${PY_MM}"
    f180_log "python: sizes (bytes; installed = stripped)"
    sz() { printf '    %-56s %12s\n' "$1" "$2"; }
    sz "libpython${PY_MM}.so (installed)" "$(stat -c %s "${F180_PREFIX}/lib/libpython${PY_MM}.so")"
    sz "libpython${PY_MM}.so (unstripped)" "$(stat -c %s "${UNSTRIPPED}/cpython/lib/libpython${PY_MM}.so")"
    sz "libcrypto_3.so (installed)" "$(stat -c %s "${F180_PREFIX}/lib/libcrypto_3.so")"
    sz "libssl_3.so (installed)" "$(stat -c %s "${F180_PREFIX}/lib/libssl_3.so")"
    sz "lib-dynload/*.so ($(find "${lib}/lib-dynload" -name '*.so' | wc -l) modules)" "$(du -cb "${lib}/lib-dynload/"*.so | tail -1 | cut -f1)"
    sz "  of which _ssl, _hashlib, _ctypes, _sqlite3, _lzma, _bz2, _decimal" \
        "$(du -cb "${lib}/lib-dynload/"{_ssl,_hashlib,_ctypes,_sqlite3,_lzma,_bz2,_decimal}.cpython-311.so | tail -1 | cut -f1)"
    sz "stdlib .py (without site-packages, lib-dynload)" "$(find "${lib}" -path "${lib}/site-packages" -prune -o -name '*.py' -printf '%s\n' | awk '{s+=$1} END {print s}')"
    sz "stdlib .pyc" "$(find "${lib}" -path "${lib}/site-packages" -prune -o -name '*.pyc' -printf '%s\n' | awk '{s+=$1} END {print s}')"
    sz "stdlib config-${PY_MM} (build-time only)" "$(du -sb "${lib}/config-${PY_MM}" | cut -f1)"
    sz "include/python${PY_MM} (build-time only)" "$(du -sb "${F180_PREFIX}/include/python${PY_MM}" | cut -f1)"
    sz "include/openssl (build-time only)" "$(du -sb "${F180_PREFIX}/include/openssl" | cut -f1)"
    sz "numpy (all)" "$(du -sb "${SITE}/numpy" | cut -f1)"
    sz "  numpy *.so" "$(find "${SITE}/numpy" -name '*.so' -printf '%s\n' | awk '{s+=$1} END {print s}')"
    sz "  numpy .py + .pyc" "$(find "${SITE}/numpy" \( -name '*.py' -o -name '*.pyc' \) -printf '%s\n' | awk '{s+=$1} END {print s}')"
    sz "  numpy headers + static libs (build-time only)" "$(du -cb "${SITE}/numpy/core/include" "${SITE}/numpy/core/lib" "${SITE}/numpy/random/lib" 2>/dev/null | tail -1 | cut -f1)"
    sz "everything this script installed (manifest)" "$(while IFS= read -r r; do [ -L "${F180_PREFIX}/${r}" ] || stat -c %s "${F180_PREFIX}/${r}"; done < "${MANIFEST}" | awk '{s+=$1} END {print s}')"
}

# =============================================================================================
# Everything that compiles runs in one session under the shared build lock (one big build at a
# time on the 4 shared cores); checks and reports run after it, without the lock.
if [ "${1:-}" = "__build" ]; then
    for s in host_python openssl libffi xz bzip2 sqlite cpython; do run_step "${s}"; done
    finish_openssl
    finish_cpython
    # numpy's meson reads the Quest Python's headers and python-3.11.pc from the prefix.
    install_into_prefix
    run_step numpy
    finish_numpy
    install_into_prefix
    exit 0
fi

if [ "${F180_RECHECK:-0}" = 1 ] && [ -f "${STAMP}" ]; then
    check_install
    module_report
    report_sizes
    [ "${F180_QEMU_TEST:-0}" != 1 ] || qemu_test
    exit 0
fi

# The install is current when every step is, and the trimming/installing code is unchanged.
final_hash() {
    { cat "${STAMPS}"/*; declare -f finish_openssl finish_cpython finish_numpy strip_elf byte_compile install_into_prefix; } \
        | sha256sum | cut -d' ' -f1
}
ALL_DONE=1
for s in "${STEPS[@]}"; do step_done "${s}" || ALL_DONE=0; done
if [ "${ALL_DONE}" = 1 ] && [ -f "${STAMP}" ] && [ "$(cat "${STAMP}")" = "$(final_hash)" ] \
    && [ -f "${F180_PREFIX}/lib/libpython${PY_MM}.so" ] && [ -f "${SITE}/numpy/__init__.py" ]; then
    f180_log "python ${PY_VER} + numpy ${NUMPY_VER}: already installed in ${F180_PREFIX} (FORCE=1 rebuilds)"
    exit 0
fi

f180_log "python ${PY_VER} + numpy ${NUMPY_VER}: building for ${F180_ABI}, API ${F180_API}"
rm -f "${STAMP}"
f180_log "python: waiting for the build lock"
f180_locked bash "${HERE}/build.sh" __build
check_install
module_report
report_sizes
[ "${F180_QEMU_TEST:-0}" != 1 ] || qemu_test
final_hash > "${STAMP}"
f180_log "python ${PY_VER} + numpy ${NUMPY_VER}: done"
