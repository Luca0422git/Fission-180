#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: pivy 0.6.9 (Coin's Python bindings, "from pivy import coin") for Android
# arm64-v8a (API 29, NDK r26b, libc++_shared), into
#     .fission180-cache/android/prefix/arm64-v8a/lib/python3.11/site-packages/pivy/
#         __init__.py, pivy_meta.py, coin.py (SWIG's proxy classes), __pycache__/*.cpython-311.pyc,
#         _coin<EXT_SUFFIX>  (".cpython-311.so": read from the Quest Python's own sysconfig)
# Why: 82 Fission files and FreeCAD's Gui, Sketcher, Draft and Assembly Python use pivy.coin, and
# FreeCAD's C++ hands Coin nodes to Python through it (Gui/View3DPy.cpp, ViewProviderPyImp.cpp,
# Application.cpp -> Base::Interpreter().createSWIGPointerObj("pivy.coin", ...)).
#
# HOW, and why this way:
#   - Source: github.com/coin3d/pivy, tag 0.6.9 (pixi.lock: pivy-0.6.9-py311qt6*), pinned by commit and
#     by the sha256 of `git archive` of it. That tar, gzip -n, has exactly the sha256 conda-forge's
#     pivy 0.6.9 recipe pins for GitHub's tarball (c207f5ed..., info/recipe/meta.yaml of
#     pivy-0.6.9-py311qt6h646dae5_2.conda, the package pixi.lock installs): the same source as the
#     desktop's pivy. (GitHub's archive URL itself answers 403 through this sandbox's proxy.)
#   - Built with pivy's own CMake (as conda-forge does) and the NDK's toolchain file; only pivy.coin:
#     SoQt is not searched (CMAKE_DISABLE_FIND_PACKAGE_SoQt), so no pivy.gui; quarter/, qt/, gui/,
#     graphics/, sogui.py and utils.py are not installed (nothing in src/ imports them except BIM's
#     OfflineRenderingUtils and TemplatePyMod, neither on the Quest).
#   - android.patch (two changes, both marked FISSION180):
#       1. fake_headers/memory: Coin 4.0.9's Inventor/SbByteBuffer.h includes <memory> (4.0.3, the
#          desktop's Coin, did not) and SWIG's -includeall must find it; pivy master added the same
#          (empty) file in commit 26b38e0.
#       2. interfaces/CMakeLists.txt, Android only: link libpython (Android extension modules must:
#          CPython configure.ac, and the NDK links --no-undefined), link Fission180::gl4es (W1's GL names
#          model: every file compiled with -include f180_gl_names.h -idirafter <prefix>/include/gl4es,
#          linked to libgl4es_f180.so: docs/fission180/quest-native/gl4es-proof.md section 4), and name
#          the module with the target Python's EXT_SUFFIX.
#   - Two fixes of pivy itself, kept in our tree only (Luca, 2026-12-14: nothing is offered to outside
#     projects; they carry no FISSION180 markers; each
#     file starts with its description; docs/fission180/quest-native/efficiency/vr-frame.md E3-02):
#       pivy-typemaps-leak.patch: every Python str turned into an SbName or SbString (getField("x"),
#          node.field, setName, SoType.fromName, ...) leaked a bytes object (44 B per
#          getField("translation"); 181 MB to 1.57 GB an hour in VR); also the name lists of
#          SoMFName/SoMFString.setValues and str pixels of SoSFImage(3).setValue; and an SbName /
#          SbString / SbTime object passed in was disowned (its C++ object never freed).
#       pivy-cast-type-cache.patch: every node, field, path or engine a pivy call returned cost a scan
#          of all 1,423 SWIG types (~25-30 us), because cast_internal() first asks for Coin's type
#          name without "So", which SWIG never caches as missing; the answers are now remembered
#          (same order of queries, so the same Python types).
#     Applied after android.patch, in that order; step "build" checks the generated wrapper.
#   - SWIG 4.3.1 on the build machine: conda-forge's swig-4.3.1-h32e72b7_1 + pcre2-10.45-hc749103_0,
#     exactly the packages pixi.lock gives FreeCAD (same pins and folder as
#     tools/fission180/android/freecad/build.sh's "host" step, so FreeCAD's swigpyrun.h and pivy come
#     from one SWIG: runtime "swig_runtime_data4"). The desktop's pivy 0.6.9 was made with SWIG 4.2.1
#     (its recipe), also runtime 4. SWIG >= 4.4 must not be used (FreeCAD's SetupSwig.cmake refuses
#     pivy built with <= 4.3 against a 4.4 runtime).
#   - Python: the Quest build of CPython 3.11.14 in the prefix (tools/fission180/android/deps/python):
#     its headers, its libpython3.11.so (SONAME libpython3.11.so, linked by name), its sysconfig's
#     EXT_SUFFIX. The build machine's python3.11 only runs pivy's header helper (install_helpers.py),
#     satisfies CMake's FindPython "Interpreter", and byte-compiles the .py files (same .pyc magic for
#     every 3.11.x). Nothing of the build machine's Python reaches the compile (checked).
#   - Flags: -O2 (as Coin and gl4es in this prefix) instead of the NDK's Release -O3; --gc-sections
#     (NDK Release default); --as-needed, so NEEDED lists only libraries pivy really calls (whether
#     pivy calls GL is then visible: see the check); -ffile-prefix-map (no build-machine paths).
#   - Installed like the Quest's Python (deps/python): .so stripped (unstripped copy in
#     build/pivy/unstripped), one .pyc per module, "unchecked-hash" (import never stats the .py).
#
# Checks (step "check", on the installed files): aarch64 Android ELF; NEEDED only libCoin.so,
# libpython3.11.so (by name), libc++_shared.so and Android system libraries, never a path; no
# RUNPATH; no plain gl*/glX*/glu*/egl* import (W1's gate); every Python C-API symbol it imports is
# exported by the prefix's libpython3.11.so; exports PyInit__coin; SWIG runtime "swig_runtime_data4";
# file name = EXT_SUFFIX, which libpython's own import table also lists; no build-machine paths.
# Step "qemu": runs quest_pivy_test.py on the Quest build of Python under qemu-aarch64 with Android
# 10's bionic (the root deps/python's F180_QEMU_TEST=1 prepared): scene graphs, fields, Inventor
# read/write, bounding box, ray pick, Python callbacks from C++, and the C++ <-> pivy hand-over FreeCAD
# uses (swig_interop_check.cpp, built against SWIG 4.3.1's swigpyrun.h as FreeCAD's Base is), and the
# two pivy fixes (str names keep no Python block per call; returned nodes/fields autocast to the same
# types at the cost of a cached type query, not a type-table scan).
# Not the Quest (no GPU, no Horizon OS), but the same C library and loader rules.
#
# Usage: tools/fission180/android/deps/pivy/build.sh [STEP...]
#   status   what is there and what is missing (exit 2 = blocked: a dependency is not in the prefix)
#   host     SWIG 4.3.1 for the build machine
#   source   fetch and verify pivy 0.6.9, unpack, patch
#   build    configure + SWIG + compile + install into a staging folder (under the build lock)
#   install  strip, byte-compile, copy into the prefix (removes the files of an earlier install first)
#   check    the checks above, on the prefix
#   qemu     the run test (skipped with a note when the qemu root or qemu-aarch64 is missing)
#   No STEP: status host source build install check qemu.
#   FORCE=1 rebuilds even when nothing changed; JOBS=n (default 2); F180_HOST_PYTHON (default python3.11).

set -euo pipefail
export LC_ALL=C

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../common.sh
source "${HERE}/../common.sh"

# ---------------------------------------------------------------------------------------------
# Versions and pins.
PIVY_VER="0.6.9"
PIVY_GIT="https://github.com/coin3d/pivy.git"
PIVY_COMMIT="85dffc6a735c73159af3fc490ee74836f023e1b4"     # tag 0.6.9 (lightweight: names this commit)
PIVY_TREE="399dab8650ea0ade96b07ea76a08159998ba9466"
# sha256 of `git archive --format=tar --prefix=pivy-0.6.9/ <commit>`; that tar | gzip -n has the sha256
# conda-forge's recipe pins for https://github.com/coin3d/pivy/archive/refs/tags/0.6.9.tar.gz:
PIVY_TAR_SHA256="3a2003eb08e9dcb23f288d2440d3eee3ee557bf8815335a79eb64617cd705d42"
PIVY_TGZ_SHA256="c207f5ed73089b2281356da4a504c38faaab90900b95639c80772d9d25ba0bbc"
# Applied in this order by step "source" (patch -p1): ours, then our two fixes of pivy itself.
PATCHES=(android.patch pivy-typemaps-leak.patch pivy-cast-type-cache.patch)
COIN_VERSION="4.0.9"
PY_MM="3.11"
SWIG_VER="4.3.1"
SWIG_DIR="${F180_ANDROID}/host/swig-${SWIG_VER}"
declare -A CONDA_PIN=(
    [swig-4.3.1-h32e72b7_1.conda]=1db074e3671dd736f2d44c42f8cdf7a4afe879b1fbfcffb3b3f87b40777239fd
    [pcre2-10.45-hc749103_0.conda]=27c4014f616326240dcce17b5f3baca3953b6bc5f245ceb49c3fa1e6320571eb
)
CONDA_URL="https://conda.anaconda.org/conda-forge/linux-64"
VENV_PY="${F180_ANDROID}/venv/bin/python"       # made by deps/qt-pyside; has backports.zstd for .conda

# ---------------------------------------------------------------------------------------------
# Folders and tools.
SRC_ROOT="${F180_SRC}/pivy"                     # git/pivy.git (bare, pinned commit only)
B="${F180_BUILD}/pivy"
WORK_SRC="${B}/src"                             # unpacked + patched; pivy's helper writes into it
BUILD_DIR="${B}/build"
STAGE="${B}/stage"                              # cmake --install
FINAL="${B}/final"                              # trimmed, stripped, byte-compiled: what is installed
UNSTRIPPED="${B}/unstripped"
LOGS="${B}/logs"
CHECK_DIR="${B}/check"
MANIFEST="${B}/installed-files.txt"
STAMP="${B}/build.stamp"
SITE="${F180_PREFIX}/lib/python${PY_MM}/site-packages"
PY_INC="${F180_PREFIX}/include/python${PY_MM}"
PY_LIB="${F180_PREFIX}/lib/libpython${PY_MM}.so"
GL4ES_CFG="${F180_PREFIX}/lib/cmake/Fission180GL4ES/Fission180GL4ESConfig.cmake"
COIN_CFG="${F180_PREFIX}/lib/cmake/Coin-${COIN_VERSION}/coin-config.cmake"
NDK_LIBDIR="${F180_LLVM}/sysroot/usr/lib/${F180_TRIPLE}"
READELF="${F180_LLVM}/bin/llvm-readelf"
NM="${F180_LLVM}/bin/llvm-nm"
STRIP="${F180_LLVM}/bin/llvm-strip"
# The build machine's CPython 3.11.14 that deps/python made (same version as the Quest's), else python3.11.
if [ -n "${F180_HOST_PYTHON:-}" ]; then
    HOST_PY="$(command -v "${F180_HOST_PYTHON}" || true)"
elif "${F180_BUILD}/python/host/bin/python3.11" -I -c '' 2>/dev/null; then
    HOST_PY="${F180_BUILD}/python/host/bin/python3.11"
else
    HOST_PY="$(command -v python3.11 || true)"
fi
QEMU_ROOT="${F180_QEMU_ROOT:-${F180_BUILD}/python/qemu-root}"   # Android 10's bionic (deps/python, F180_QEMU_TEST=1)
SYSTEM_LIBS=" libc.so libm.so libdl.so liblog.so libandroid.so libz.so libc++_shared.so "
PREFIX_MAP="-ffile-prefix-map=${WORK_SRC}/=pivy/ -ffile-prefix-map=${BUILD_DIR}/=pivy-build/"
PREFIX_MAP+=" -ffile-prefix-map=${F180_PREFIX}/=prefix/ -ffile-prefix-map=${ANDROID_NDK_HOME}/=ndk/"

mkdir -p "${SRC_ROOT}" "${B}" "${LOGS}"

fail() { f180_log "pivy: FAILED: $*"; exit 1; }

# Run a command with its output in LOG; on failure show the end of the log.
logged() {
    local log="$1"; shift
    if ! "$@" > "${log}" 2>&1; then
        grep -n -E "error|Error|FAILED|undefined" "${log}" | head -40 >&2 || true
        tail -n 20 "${log}" >&2
        fail "$* (log: ${log})"
    fi
}

# ---------------------------------------------------------------------------------------------
# What the build needs from the prefix. Prints one line per missing piece; returns 1 if any.
missing_deps() {
    local miss=0 f
    for f in "${F180_PREFIX}/lib/libCoin.so" "${COIN_CFG}" "${F180_PREFIX}/include/Inventor/SbByteBuffer.h"; do
        [ -e "${f}" ] || { f180_log "pivy: missing (deps/coin-gl4es): ${f}"; miss=1; }
    done
    for f in "${GL4ES_CFG}" "${F180_PREFIX}/lib/libgl4es_f180.so" "${F180_PREFIX}/include/f180_gl_names.h" \
             "${F180_PREFIX}/include/gl4es/GL/gl.h"; do
        [ -e "${f}" ] || { f180_log "pivy: missing (deps/coin-gl4es): ${f}"; miss=1; }
    done
    for f in "${PY_INC}/Python.h" "${PY_INC}/pyconfig.h" "${PY_INC}/patchlevel.h" "${PY_LIB}"; do
        [ -e "${f}" ] || { f180_log "pivy: missing (deps/python): ${f}"; miss=1; }
    done
    [ -n "$(sysconfig_file)" ] || { f180_log "pivy: missing (deps/python): ${F180_PREFIX}/lib/python${PY_MM}/_sysconfigdata_*.py (the Quest Python's EXT_SUFFIX)"; miss=1; }
    if [ -z "${HOST_PY}" ] || ! "${HOST_PY}" -c 'import sys; sys.exit(sys.version_info[:2] != (3, 11))'; then
        f180_log "pivy: missing on the build machine: python3.11 (F180_HOST_PYTHON)"; miss=1
    fi
    command -v cmake >/dev/null && command -v ninja >/dev/null || { f180_log "pivy: missing on the build machine: cmake, ninja"; miss=1; }
    return "${miss}"
}

sysconfig_file() {
    compgen -G "${F180_PREFIX}/lib/python${PY_MM}/_sysconfigdata_*.py" | head -1 || true
}

# The Quest Python's sysconfig value NAME (a literal dict; read with ast, never executed).
target_config_var() {
    "${HOST_PY}" -I - "$(sysconfig_file)" "$1" <<'EOF'
import ast, sys
tree = ast.parse(open(sys.argv[1]).read())
for node in tree.body:
    if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "build_time_vars":
        print(ast.literal_eval(node.value).get(sys.argv[2], ""))
        break
EOF
}

# EXT_SUFFIX of the Quest's Python, cross-checked: sysconfig's SOABI, and libpython's own import
# table (_PyImport_DynLoadFiletab is compiled into libpython3.11.so as plain strings).
ext_suffix() {
    local soabi ext
    soabi="$(target_config_var SOABI)"
    ext="$(target_config_var EXT_SUFFIX)"
    [ -n "${ext}" ] && [ "${ext}" = ".${soabi}.so" ] || fail "unexpected EXT_SUFFIX '${ext}' / SOABI '${soabi}' in $(sysconfig_file)"
    grep -qaF -- "${ext}" "${PY_LIB}" || fail "${PY_LIB} does not list ${ext} among its extension suffixes"
    echo "${ext}"
}

step_status() {
    f180_log "pivy ${PIVY_VER} for ${F180_ABI} (API ${F180_API}): prefix ${F180_PREFIX}"
    [ -x "${SWIG_DIR}/bin/swig" ] && f180_log "pivy: SWIG for the build machine: $("${SWIG_DIR}/bin/swig" -version | grep -o 'SWIG Version [0-9.]*')" \
        || f180_log "pivy: SWIG ${SWIG_VER} for the build machine: not yet (step host installs it)"
    if missing_deps; then
        local py_ver
        py_ver="$(sed -n 's/^#define PY_VERSION[[:space:]]*"\(.*\)"/\1/p' "${PY_INC}/patchlevel.h")"
        f180_log "pivy: everything it needs is there (Coin ${COIN_VERSION}, gl4es, Python ${py_ver}, EXT_SUFFIX $(ext_suffix))"
        if [ -f "${SITE}/pivy/__init__.py" ]; then f180_log "pivy: installed: ${SITE}/pivy"; fi
        return 0
    fi
    f180_log "pivy: BLOCKED until the files above are in the prefix"
    return 2
}

# ---------------------------------------------------------------------------------------------
# host: SWIG 4.3.1 (+ pcre2 10.45) from conda-forge, unpacked; bin/swig points SWIG at its own
# library folder (the conda binary carries conda's build prefix). Same as freecad/build.sh "host".
step_host() {
    if [ -x "${SWIG_DIR}/bin/swig" ] && "${SWIG_DIR}/bin/swig" -version | grep -q "SWIG Version ${SWIG_VER}$"; then
        f180_log "pivy: SWIG ${SWIG_VER} for the build machine: present (${SWIG_DIR})"
    else
        [ -x "${VENV_PY}" ] || fail "no ${VENV_PY} (made by deps/qt-pyside; needed to unpack .conda)"
        local dl="${F180_SRC}/freecad-host" pkg stage
        mkdir -p "${dl}"
        for pkg in "${!CONDA_PIN[@]}"; do
            f180_fetch "${CONDA_URL}/${pkg}" "${dl}/${pkg}" "${CONDA_PIN[${pkg}]}"
        done
        stage="${SWIG_DIR}.tmp"
        rm -rf "${stage}" && mkdir -p "${stage}"
        for pkg in "${!CONDA_PIN[@]}"; do
            "${VENV_PY}" -I - "${dl}/${pkg}" "${stage}/conda" <<'EOF'
import io, sys, tarfile, zipfile
from backports import zstd
z = zipfile.ZipFile(sys.argv[1])
for inner in [n for n in z.namelist() if n.startswith("pkg-") and n.endswith(".tar.zst")]:
    with tarfile.open(fileobj=io.BytesIO(zstd.decompress(z.read(inner)))) as tar:
        tar.extractall(sys.argv[2], filter="data")
EOF
        done
        mkdir -p "${stage}/bin"
        cat > "${stage}/bin/swig" <<EOF
#!/bin/sh
# Fission 180: conda-forge's SWIG ${SWIG_VER}, told where its own library folder is.
here="\$(cd "\$(dirname "\$0")/.." && pwd)"
SWIG_LIB="\${here}/conda/share/swig/${SWIG_VER}" exec "\${here}/conda/bin/swig" "\$@"
EOF
        chmod +x "${stage}/bin/swig"
        rm -rf "${SWIG_DIR}" && mv "${stage}" "${SWIG_DIR}"
    fi
    # The runtime pivy will publish (and FreeCAD's swigpyrun.h will look for).
    mkdir -p "${CHECK_DIR}"
    "${SWIG_DIR}/bin/swig" -python -external-runtime "${CHECK_DIR}/swigpyrun.h"
    grep -q '^#define SWIG_RUNTIME_VERSION "4"' "${CHECK_DIR}/swigpyrun.h" || fail "SWIG ${SWIG_VER}: runtime version is not 4"
    f180_log "pivy: $("${SWIG_DIR}/bin/swig" -version | grep -o 'SWIG Version [0-9.]*'), runtime version 4"
}

# ---------------------------------------------------------------------------------------------
# source: pivy 0.6.9 at its pinned commit, verified, unpacked fresh (pivy's install_helpers.py writes
# swigified copies of Coin's headers into the source folder), PATCHES applied in order.
step_source() {
    local repo="${SRC_ROOT}/git/pivy.git" got tgz
    if ! git --git-dir="${repo}" cat-file -e "${PIVY_COMMIT}^{commit}" 2>/dev/null; then
        rm -rf "${repo}"
        git init -q --bare "${repo}"
        git --git-dir="${repo}" fetch -q --depth 1 "${PIVY_GIT}" "refs/tags/${PIVY_VER}:refs/tags/${PIVY_VER}"
    fi
    [ "$(git --git-dir="${repo}" rev-parse "${PIVY_COMMIT}^{commit}")" = "${PIVY_COMMIT}" ] || fail "commit ${PIVY_COMMIT} not found"
    [ "$(git --git-dir="${repo}" rev-parse "${PIVY_COMMIT}^{tree}")" = "${PIVY_TREE}" ] || fail "tree of ${PIVY_COMMIT} is not ${PIVY_TREE}"
    got="$(git --git-dir="${repo}" archive --format=tar --prefix="pivy-${PIVY_VER}/" "${PIVY_COMMIT}" | sha256sum | cut -d' ' -f1)"
    [ "${got}" = "${PIVY_TAR_SHA256}" ] || fail "sha256 of pivy ${PIVY_VER}'s tar is ${got}, expected ${PIVY_TAR_SHA256}"
    tgz="$(git --git-dir="${repo}" archive --format=tar --prefix="pivy-${PIVY_VER}/" "${PIVY_COMMIT}" | gzip -n | sha256sum | cut -d' ' -f1)"
    if [ "${tgz}" = "${PIVY_TGZ_SHA256}" ]; then
        f180_log "pivy: source ${PIVY_COMMIT} = conda-forge's pivy ${PIVY_VER} tarball (sha256 ${PIVY_TGZ_SHA256:0:16}...)"
    else
        f180_log "pivy: note: gzip -n of the verified tar gives ${tgz:0:16}... (this gzip compresses differently; the tar itself is verified)"
    fi
    rm -rf "${WORK_SRC}" && mkdir -p "${WORK_SRC}"
    git --git-dir="${repo}" archive --format=tar "${PIVY_COMMIT}" | tar --no-same-owner -x -C "${WORK_SRC}"
    local p
    for p in "${PATCHES[@]}"; do
        patch -d "${WORK_SRC}" -p1 --forward --quiet < "${HERE}/${p}" || fail "${p} does not apply"
    done
    f180_log "pivy: ${PIVY_VER} unpacked and patched (${PATCHES[*]}) in ${WORK_SRC}"
}

# ---------------------------------------------------------------------------------------------
# build: configure, SWIG, compile, link, install into STAGE. Under the build lock.
build_inputs() {
    # Everything that changes the result; the build is skipped when this matches the last one.
    # Python counts by its headers (the compile) and its version/suffix (the link is by SONAME and
    # step "check" compares the C-API symbols with the installed libpython every time), so a
    # re-install of the same Python does not force a rebuild; Coin counts by headers and library.
    {
        echo "${PIVY_COMMIT} ${SWIG_VER} ${F180_API} ${COIN_VERSION} $(ext_suffix)"
        sha256sum "${PATCHES[@]/#/${HERE}/}" "${BASH_SOURCE[0]}" "${F180_PREFIX}/lib/libCoin.so" \
            "${F180_PREFIX}/lib/libgl4es_f180.so" "${F180_PREFIX}/include/f180_gl_names.h" | cut -d' ' -f1
        find "${F180_PREFIX}/include/Inventor" "${F180_PREFIX}/include/gl4es" "${PY_INC}" -type f -print0 \
            | sort -z | xargs -0 sha256sum | sha256sum
    } | sha256sum | cut -d' ' -f1
}

step_build() {
    missing_deps || { f180_log "pivy: BLOCKED (see above)"; exit 2; }
    local inputs
    inputs="$(build_inputs)"
    if [ "${FORCE:-0}" != 1 ] && [ -f "${STAMP}" ] && [ "$(cat "${STAMP}")" = "${inputs}" ] \
        && compgen -G "${STAGE}/lib/python${PY_MM}/site-packages/pivy/_coin*.so" >/dev/null; then
        f180_log "pivy: build up to date (FORCE=1 rebuilds)"
        return 0
    fi
    if [ "${F180_PIVY_LOCKED:-0}" != 1 ]; then
        f180_log "pivy: waiting for the build lock (${F180_ANDROID}/build.lock)"
        f180_locked env F180_PIVY_LOCKED=1 bash "${BASH_SOURCE[0]}" __build
        return 0
    fi
    __build
}

__build() {
    local ext t0
    ext="$(ext_suffix)"
    # Fresh source each build: install_helpers.py edits it at configure time.
    step_source
    rm -rf "${BUILD_DIR}" "${STAGE}"
    f180_log "pivy: configure (log ${LOGS}/configure.log)"
    logged "${LOGS}/configure.log" cmake -S "${WORK_SRC}" -B "${BUILD_DIR}" "${F180_CMAKE_ARGS[@]}" \
        -DCMAKE_INSTALL_PREFIX="${STAGE}" \
        -DCMAKE_CXX_FLAGS="${PREFIX_MAP}" -DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG" \
        -DCMAKE_MODULE_LINKER_FLAGS="-Wl,--as-needed" \
        -DSWIG_EXECUTABLE="${SWIG_DIR}/bin/swig" \
        -DPython_EXECUTABLE="${HOST_PY}" -DPython_INCLUDE_DIR="${PY_INC}" -DPython_LIBRARY="${PY_LIB}" \
        -DPIVY_Python_SITEARCH="lib/python${PY_MM}/site-packages" -DPIVY_EXT_SUFFIX="${ext}" \
        -DCMAKE_DISABLE_FIND_PACKAGE_SoQt=ON
    grep -q "COIN_VERSION: ${COIN_VERSION}" "${LOGS}/configure.log" || fail "pivy did not find Coin ${COIN_VERSION}"
    grep -q "Found SWIG: .*\"${SWIG_VER}\"" "${LOGS}/configure.log" || fail "pivy did not take SWIG ${SWIG_VER}"
    if grep -q "SOQT_FOUND" "${LOGS}/configure.log"; then fail "SoQt was found (only pivy.coin is wanted)"; fi
    # Nothing of the build machine's Python may reach the compile; W1's GL flags must.
    if grep -E -q -e "-I/usr/include/python|-isystem /usr/include/python|/usr/lib/python3" "${BUILD_DIR}/build.ninja"; then
        fail "build-machine Python headers in build.ninja"
    fi
    grep -q -- "-include ${F180_PREFIX}/include/f180_gl_names.h" "${BUILD_DIR}/build.ninja" || fail "f180_gl_names.h not force-included"
    grep -q -- "-idirafter ${F180_PREFIX}/include/gl4es" "${BUILD_DIR}/build.ninja" || fail "gl4es' headers not on the include path"
    f180_log "pivy: SWIG ${SWIG_VER} on coin.i, compile, link (-j${F180_JOBS}; log ${LOGS}/build.log)"
    t0="$(date +%s)"
    logged "${LOGS}/build.log" ninja -C "${BUILD_DIR}" -j"${F180_JOBS}"
    check_wrapper "${BUILD_DIR}/pivy/coinPYTHON_wrap.cxx"
    f180_log "pivy: built in $(( $(date +%s) - t0 )) s; SWIG warnings: $(grep -c 'Warning' "${LOGS}/build.log" || true) (listed in the log)"
    logged "${LOGS}/install.log" cmake --install "${BUILD_DIR}"
    [ -f "${STAGE}/lib/python${PY_MM}/site-packages/pivy/_coin${ext}" ] || fail "no _coin${ext} in ${STAGE}"
    build_inputs > "${STAMP}"
}

# The two pivy fixes reached the generated wrapper: no str is encoded into a bytes object that is never
# released (only SoSFImage/SoSFImage3.setValue still encode a str, and release it), and every type
# query of cast_internal() goes through pivy_type_query().
check_wrapper() {
    local w="$1" n
    [ -f "${w}" ] || fail "no generated wrapper ${w}"
    n="$(grep -c 'PyBytes_AsString(PyUnicode_AsEncodedString' "${w}" || true)"
    [ "${n}" = 0 ] || fail "${n} leaking str -> bytes conversions left in ${w} (pivy-typemaps-leak.patch not applied?)"
    n="$(grep -c 'PyUnicode_AsEncodedString' "${w}" || true)"
    [ "${n}" = 2 ] || fail "expected 2 PyUnicode_AsEncodedString (SoSFImage, SoSFImage3) in ${w}, found ${n}"
    grep -q 'if (b_pixels != pixels) { Py_XDECREF(b_pixels); }' "${w}" || fail "SoSFImage's str pixels are not released in ${w}"
    grep -q 'Py_XDECREF(keep4);' "${w}" || fail "the name lists of SoMFName/SoMFString.setValues are not released in ${w}"
    n="$(grep -c 'swig_type = pivy_type_query(' "${w}" || true)"
    [ "${n}" = 2 ] || fail "cast_internal() does not query through pivy_type_query() in ${w} (pivy-cast-type-cache.patch not applied?)"
    if grep -q 'swig_type = SWIG_TypeQuery(ptr_type)\|swig_type = SWIG_TypeQuery(cast_name)' "${w}"; then
        fail "cast_internal() still calls SWIG_TypeQuery() directly in ${w}"
    fi
    f180_log "pivy: wrapper has both fixes (no leaking str conversion; cast_internal() remembers type queries)"
}

# ---------------------------------------------------------------------------------------------
# install: only pivy.coin's files, stripped, byte-compiled, then into the prefix.
step_install() {
    local ext src pkg f
    ext="$(ext_suffix)"
    src="${STAGE}/lib/python${PY_MM}/site-packages/pivy"
    [ -f "${src}/_coin${ext}" ] || fail "nothing built yet (step build)"
    rm -rf "${FINAL}" "${UNSTRIPPED}"
    pkg="${FINAL}/lib/python${PY_MM}/site-packages/pivy"
    mkdir -p "${pkg}" "${UNSTRIPPED}"
    for f in __init__.py pivy_meta.py coin.py "_coin${ext}"; do
        [ -f "${src}/${f}" ] || fail "${src}/${f} missing"
        cp -p "${src}/${f}" "${pkg}/${f}"
    done
    cp -p "${pkg}/_coin${ext}" "${UNSTRIPPED}/"
    "${STRIP}" --strip-unneeded "${pkg}/_coin${ext}"
    # One .pyc per module, optimisation level 0, unchecked-hash; file names in tracebacks read
    # /usr/local/lib/python3.11/site-packages/pivy/... as the Quest Python's own (deps/python).
    "${HOST_PY}" -I -m compileall -q -o 0 --invalidation-mode unchecked-hash \
        -s "${FINAL}" -p /usr/local "${pkg}" > "${LOGS}/compileall.log" 2>&1 || { cat "${LOGS}/compileall.log"; fail "byte-compile"; }
    for f in __init__ pivy_meta coin; do
        [ -f "${pkg}/__pycache__/${f}.cpython-311.pyc" ] || fail "no .pyc for ${f}.py"
    done
    # Into the prefix: first the files of the last install, then this one, then the manifest.
    if [ -f "${MANIFEST}" ]; then
        while IFS= read -r f; do rm -f "${F180_PREFIX}/${f}"; done < "${MANIFEST}"
    fi
    rm -rf "${SITE}/pivy"
    mkdir -p "${SITE}"
    cp -a "${pkg}" "${SITE}/pivy"
    (cd "${FINAL}" && find . -type f | sed 's|^\./||' | sort) > "${MANIFEST}"
    f180_log "pivy: installed $(wc -l < "${MANIFEST}") files into ${SITE}/pivy"
    size_report
}

size_report() {
    local ext p
    ext="$(ext_suffix)"
    p="${SITE}/pivy"
    f180_log "pivy: sizes (bytes):"
    printf '    %-44s %12s\n' "_coin${ext} (installed, stripped)" "$(stat -c %s "${p}/_coin${ext}")"
    printf '    %-44s %12s\n' "_coin${ext} (unstripped, build/pivy/unstripped)" "$(stat -c %s "${UNSTRIPPED}/_coin${ext}")"
    printf '    %-44s %12s\n' "coin.py" "$(stat -c %s "${p}/coin.py")"
    printf '    %-44s %12s\n' "__pycache__/coin.cpython-311.pyc" "$(stat -c %s "${p}/__pycache__/coin.cpython-311.pyc")"
    printf '    %-44s %12s\n' "whole pivy folder" "$(du -sb "${p}" | cut -f1)"
    "${F180_LLVM}/bin/llvm-size" "${p}/_coin${ext}" | sed 's/^/    /'
}

# ---------------------------------------------------------------------------------------------
# check: the gates, on the installed files.
step_check() {
    missing_deps >/dev/null || { f180_log "pivy: BLOCKED (dependencies missing)"; exit 2; }
    local ext so dyn und def n bad=0 plain f180 pyneed missing hits
    ext="$(ext_suffix)"
    so="${SITE}/pivy/_coin${ext}"
    [ -f "${so}" ] || fail "not installed: ${so}"
    for n in __init__.py pivy_meta.py coin.py __pycache__/coin.cpython-311.pyc __pycache__/__init__.cpython-311.pyc; do
        [ -f "${SITE}/pivy/${n}" ] || { f180_log "  missing ${SITE}/pivy/${n}"; bad=1; }
    done
    f180_check_elf "${so}" > "${CHECK_DIR}/needed.txt" || bad=1
    dyn="$("${READELF}" -d "${so}")"
    und="$("${NM}" -D --undefined-only "${so}" | awk '{print $NF}' | sed 's/@.*//' | sort -u)"
    def="$("${NM}" -D --defined-only "${so}" | awk '{print $NF}' | sort -u)"
    # NEEDED: by name, each one in the prefix or an Android system library; libCoin and libpython required.
    for n in $(awk '/NEEDED/ {gsub(/[\[\]]/, "", $NF); print $NF}' <<<"${dyn}"); do
        case "${n}" in */*) f180_log "  NEEDED is a path: ${n}"; bad=1; continue ;; esac
        if [[ "${SYSTEM_LIBS}" != *" ${n} "* ]] && [ ! -f "${F180_PREFIX}/lib/${n}" ]; then
            f180_log "  NEEDED ${n} is neither an Android system library nor in the prefix"; bad=1
        fi
    done
    for n in libCoin.so "libpython${PY_MM}.so" libc++_shared.so; do
        grep -q "NEEDED.*\[${n}\]" <<<"${dyn}" || { f180_log "  does not need ${n}"; bad=1; }
    done
    if grep -Eq 'RUNPATH|RPATH' <<<"${dyn}"; then f180_log "  has RUNPATH/RPATH"; bad=1; fi
    # W1's gate: no plain GL/GLU/GLX name, no EGL (only the app owns EGL).
    plain="$(grep -E '^(gl|glX|glu|egl)[A-Z]' <<<"${und}" | tr '\n' ' ' || true)"
    [ -z "${plain}" ] || { f180_log "  imports plain GL/EGL names: ${plain:0:300}"; bad=1; }
    f180="$(grep -c '^f180_' <<<"${und}" || true)"
    if [ "${f180}" = 0 ]; then
        grep -q "NEEDED.*\[libgl4es_f180.so\]" <<<"${dyn}" \
            && { f180_log "  needs libgl4es_f180.so but calls no f180_ GL function"; bad=1; }
        f180_log "  GL: pivy calls no GL function (0 f180_ imports, so --as-needed dropped libgl4es_f180.so; Coin's own GL goes through libCoin.so)"
    else
        grep -q "NEEDED.*\[libgl4es_f180.so\]" <<<"${dyn}" || { f180_log "  calls ${f180} f180_ GL functions but does not need libgl4es_f180.so"; bad=1; }
        f180_log "  GL: pivy calls ${f180} GL functions, all f180_ names from libgl4es_f180.so"
    fi
    # Python C-API: everything imported is exported by the Quest's libpython3.11.so.
    pyneed="$(grep -E '^_?Py' <<<"${und}" || true)"
    missing="$(comm -23 <(sort -u <<<"${pyneed}") <("${NM}" -D --defined-only "${PY_LIB}" | awk '{print $NF}' | sed 's/@.*//' | sort -u))"
    [ -z "${missing}" ] || { f180_log "  imports Python symbols libpython${PY_MM}.so lacks: $(tr '\n' ' ' <<<"${missing}")"; bad=1; }
    grep -qx "PyInit__coin" <<<"${def}" || { f180_log "  does not export PyInit__coin"; bad=1; }
    grep -qaE 'swig_runtime_data4' "${so}" || { f180_log "  no swig_runtime_data4 (SWIG runtime 4) inside"; bad=1; }
    # Android note (.note.android.ident): API level and NDK the module was built for.
    local note
    note="$(android_note "${so}")" || { f180_log "  no readable .note.android.ident"; bad=1; }
    [[ "${note}" == "API ${F180_API},"* ]] || { f180_log "  Android note says '${note}', expected API ${F180_API}"; bad=1; }
    hits="$(grep -rlaF -e "${F180_REPO}" -e "${ANDROID_NDK_HOME}" -e "${B}" "${SITE}/pivy" 2>/dev/null || true)"
    [ -z "${hits}" ] || { f180_log "  build-machine paths in: ${hits}"; bad=1; }
    [ "${bad}" = 0 ] || fail "check FAILED on ${SITE}/pivy"
    f180_log "pivy: check passed: $(basename "${so}") is aarch64 (${note}), needs [$(awk '/NEEDED/ {gsub(/[\[\]]/, "", $NF); printf "%s ", $NF}' <<<"${dyn}")], no RUNPATH, no plain GL/EGL, $(wc -l <<<"${pyneed}") Python C-API symbols all in libpython${PY_MM}.so, PyInit__coin exported, SWIG runtime 4, no build-machine paths"
    build_swig_interop
}

# android_note ELF: "API <n>, NDK <version> <build>" from its .note.android.ident.
android_note() {
    local tmp="${CHECK_DIR}/note.bin"
    rm -f "${tmp}"
    "${F180_LLVM}/bin/llvm-objcopy" --dump-section ".note.android.ident=${tmp}" "$1" "${CHECK_DIR}/note-discard.so" 2>/dev/null || return 1
    rm -f "${CHECK_DIR}/note-discard.so"
    "${HOST_PY}" -I - "${tmp}" <<'EOF'
import struct, sys
d = open(sys.argv[1], "rb").read()
namesz, descsz, _ = struct.unpack_from("<III", d, 0)
desc = d[12 + ((namesz + 3) & ~3):][:descsz]
api = struct.unpack_from("<I", desc, 0)[0]
ndk = desc[4:68].split(b"\0")[0].decode()
build = desc[68:132].split(b"\0")[0].decode()
print(f"API {api}, NDK {ndk} {build}")
EOF
}

# The C++ side of FreeCAD's hand-over, against the same SWIG's swigpyrun.h (FreeCAD's Base does the
# same: src/Base/CMakeLists.txt runs swig -python -external-runtime). Test module only, not installed.
build_swig_interop() {
    local ext out
    ext="$(ext_suffix)"
    [ -f "${CHECK_DIR}/swigpyrun.h" ] || step_host
    out="${CHECK_DIR}/f180_swigcheck${ext}"
    "${CXX_ANDROID}" -shared -fPIC -O2 -std=c++17 -DNDEBUG \
        -include "${F180_PREFIX}/include/f180_gl_names.h" -idirafter "${F180_PREFIX}/include/gl4es" \
        -I"${CHECK_DIR}" -I"${PY_INC}" -I"${F180_PREFIX}/include" \
        "${HERE}/swig_interop_check.cpp" -o "${out}" \
        -L"${F180_PREFIX}/lib" -lCoin -lpython${PY_MM} -Wl,--no-undefined -Wl,--as-needed \
        > "${LOGS}/swigcheck.log" 2>&1 || { cat "${LOGS}/swigcheck.log"; fail "swig_interop_check.cpp does not build"; }
    f180_log "pivy: FreeCAD-style SWIG hand-over test module built: ${out}"
}

# ---------------------------------------------------------------------------------------------
# qemu: run the Quest build of Python with this pivy on Android 10's bionic.
step_qemu() {
    local ext py="${F180_PREFIX}/bin/python${PY_MM}" status=0
    if ! command -v qemu-aarch64 >/dev/null; then
        f180_log "pivy: qemu run test skipped (no qemu-aarch64)"; return 0
    fi
    if [ ! -x "${QEMU_ROOT}/system/bin/linker64" ] || [ ! -f "${QEMU_ROOT}/apex/com.android.runtime/lib64/bionic/libc.so" ]; then
        f180_log "pivy: qemu run test skipped (no Android root at ${QEMU_ROOT}: run deps/python/build.sh with F180_QEMU_TEST=1 once)"; return 0
    fi
    [ -x "${py}" ] || { f180_log "pivy: qemu run test skipped (no ${py})"; return 0; }
    ext="$(ext_suffix)"
    [ -f "${CHECK_DIR}/f180_swigcheck${ext}" ] || build_swig_interop
    mkdir -p "${CHECK_DIR}/lib"
    cp -f "${NDK_LIBDIR}/libc++_shared.so" "${CHECK_DIR}/lib/"
    f180_log "pivy: running quest_pivy_test.py under qemu-aarch64 on Android 10's bionic"
    PYTHONHOME="${F180_PREFIX}" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="${CHECK_DIR}" \
        LD_LIBRARY_PATH="${F180_PREFIX}/lib:${CHECK_DIR}/lib" \
        timeout 1800 qemu-aarch64 -L "${QEMU_ROOT}" "${py}" "${HERE}/quest_pivy_test.py" "${ext}" 2>&1 | tee "${CHECK_DIR}/qemu-result.log" || status=1
    grep -q 'FAIL' "${CHECK_DIR}/qemu-result.log" && status=1
    grep -q 'checks passed' "${CHECK_DIR}/qemu-result.log" || status=1
    [ "${status}" = 0 ] || fail "qemu run test (log ${CHECK_DIR}/qemu-result.log)"
}

# ---------------------------------------------------------------------------------------------
main() {
    local steps=("$@") s
    [ "${#steps[@]}" -gt 0 ] || steps=(status host source build install check qemu)
    for s in "${steps[@]}"; do
        case "${s}" in
            status) step_status || exit $? ;;
            host) step_host ;;
            source) step_source ;;
            build) step_build ;;
            __build) __build ;;
            install) step_install ;;
            check) step_check ;;
            qemu) step_qemu ;;
            *) fail "unknown step ${s}" ;;
        esac
    done
}

main "$@"
