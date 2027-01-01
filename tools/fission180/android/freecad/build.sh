#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest (workstream W3): this repository's FreeCAD 1.1 + Fission, cross-built for
# Android arm64-v8a (API 29, NDK r26b, libc++_shared) against Qt 6.8.3 for Android and the libraries
# tools/fission180/android/deps/*/build.sh install into .fission180-cache/android/prefix/arm64-v8a.
#
#   tools/fission180/android/freecad/build.sh [STEP...]
#     status     what the prefix holds and what the build still waits for (changes nothing)
#     host       build-machine tools the cross build runs: SWIG 4.3.1 (conda-forge, as pixi.lock)
#     configure  configure .fission180-cache/android/build/freecad (cheap to repeat)
#     core       FreeCADBase, FreeCADApp, the FreeCAD Python module (FreeCAD.so), FreeCADCmd
#     modules    the non-graphics (App) side of every module Fission needs
#     gui        FreeCADGui and the modules' Gui sides (BUILD_GUI=ON only: see "Graphics" below)
#     install    install, stripped, into .fission180-cache/android/freecad-install
#     check      every built library: aarch64 Android, every NEEDED library one the APK can hold
#                (FreeCAD's own, the prefix's, Qt's, libpython3.11.so, libc++_shared.so, Android's
#                own public libraries), no build-machine paths (RUNPATH, NEEDED, strings of
#                the stripped file); gui files: no plain gl*/glu* import (all go to gl4es)
#   No STEP: status host configure core modules [gui] install check.
#
# Environment: JOBS (compile jobs, default 2), F180_GUI (1 = BUILD_GUI=ON, 0 = OFF; default: ON as
# soon as Coin/gl4es/GLU for Android and PySide6 are in the prefix), F180_HOST_PYTHON (default
# python3.11).
#
# Modules (docs/fission180/quest-native/freecad-modules.md sections 2 and 6, dependencies.md section 4):
#   on:  Part (+ Material), PartDesign (+ Sketcher), Sketcher, Mesh, MeshPart without SMESH, Import,
#        TechDraw (+ Spreadsheet, Measure, Import), Draft (Fission's DXF/DWG/SVG import and export),
#        Spreadsheet, Measure, Assembly (Fission's joints; OndselSolver from the submodule), Show
#        (Sketcher's edit mode imports it), CAM (the toolpaths of MANUFACTURE; without FreeCAD's own simulator
#        window, core-patches.md #91), Fission180. Fission180XR: off until W4's Android binding.
#   off: FEM, BIM, Points, ReverseEngineering, Robot, Cloud, Web, OpenSCAD, Inspection,
#        FlatMesh, Test, AddonManager, Start (Fission opens in its own workbench:
#        src/Main/MainGui.cpp sets StartWorkbench; no Fission file imports Start), Help, Tux, Idf,
#        Plot, Surface (Fission's surface tools use Part only), and the developer tests.
#
# Why each FreeCAD change is there: docs/fission180/core-patches.md #23 (all guarded by if(ANDROID) /
# __ANDROID__, so desktop builds do not change).
#
# Python: CPython 3.11.14 as tools/fission180/android/deps/python installs it (headers in
# include/python3.11, lib/libpython3.11.so with SONAME libpython3.11.so, as Qt's PySide6 wheels
# expect). Should a libpython without SONAME ever be used (Chaquopy's has none: dependencies.md
# 6.1), CMake notices it and links it as -lpython3.11, so FreeCAD's libraries still record
# NEEDED [libpython3.11.so] (measured on libFreeCADBase.so built against Chaquopy's 3.11.14 file);
# the check step refuses any NEEDED entry that is a path. The build machine's python3.11 runs FreeCAD's code generators (same
# minor version as the headset's).
#
# Graphics (gui step): docs/fission180/quest-native/gl4es-proof.md section 4 is W1's decision: every
# GL call goes to gl4es' f180_ names (libgl4es_f180.so, f180_gl_names.h force-included), Coin 4.0.9
# with W1's patch, GLU on gl4es (libGLU_f180.so). tools/fission180/android/deps/coin-gl4es installs
# them with lib/cmake/Fission180GL4ES: its Fission180GL4ES-OpenGL.cmake is given to CMake (-C) so
# FindOpenGL takes gl4es and that GLU, and its compile flags (-include f180_gl_names.h -idirafter
# include/gl4es -DF180_GL4ES) go on every file: on Base/App too, which call no GL (harmless; it
# means switching from the non-GUI stage to F180_GUI=1 recompiles them once). The gui step stops
# before compiling anything if one of them is missing.
#
# Shiboken / PySide (gui step only): the Android wheels' libraries (site-packages/shiboken6,
# PySide6) and the C++ headers (PySide6/include from the wheel, shiboken6_generator/include from
# conda-forge's identical 6.8.3), given to CMake explicitly (FindShiboken6.cmake / FindPySide6.cmake
# would otherwise ask the build machine's pip).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../deps/common.sh
source "${HERE}/../deps/common.sh"

SRC_DIR="${F180_REPO}"
BUILD_DIR="${F180_BUILD}/freecad"
INSTALL_DIR="${F180_ANDROID}/freecad-install"
HOST_DIR="${F180_ANDROID}/host"
LOG_DIR="${BUILD_DIR}-logs"
READELF="${F180_LLVM}/bin/llvm-readelf"
STRIP="${F180_LLVM}/bin/llvm-strip"
F180_GUI="${F180_GUI:-auto}"   # auto: 1 when Coin, gl4es, GLU and PySide are in the prefix (below)
HOST_PYTHON="${F180_HOST_PYTHON:-$(command -v python3.11 || true)}"
VENV_PY="${F180_ANDROID}/venv/bin/python"   # has backports.zstd (qt-pyside's aqt venv)

QT_A="${F180_ANDROID}/qt/6.8.3/android_arm64_v8a"
QT_H="${F180_ANDROID}/qt/6.8.3/gcc_64"
PY_VER="3.11"
PY_INC="${F180_PREFIX}/include/python${PY_VER}"
PY_LIB="${F180_PREFIX}/lib/libpython${PY_VER}.so"
SITE="${F180_PREFIX}/lib/python${PY_VER}/site-packages"
NDK_SYSLIB="${F180_LLVM}/sysroot/usr/lib/${F180_TRIPLE}/${F180_API}"

# SWIG 4.3.1 for the build machine: FreeCAD runs "swig -python -external-runtime" at configure time
# to get swigpyrun.h (src/Base/CMakeLists.txt:113-124), which Base uses to hand Coin nodes to pivy.
# Same package and build as pixi.lock (swig-4.3.1-h32e72b7_1 and its pcre2-10.45-hc749103_0), so the
# SWIG runtime (version 4) matches the desktop's pivy and must match pivy for Android.
SWIG_VER="4.3.1"
SWIG_DIR="${HOST_DIR}/swig-${SWIG_VER}"
declare -A CONDA_PIN=(
    [swig-4.3.1-h32e72b7_1.conda]=1db074e3671dd736f2d44c42f8cdf7a4afe879b1fbfcffb3b3f87b40777239fd
    [pcre2-10.45-hc749103_0.conda]=27c4014f616326240dcce17b5f3baca3953b6bc5f245ceb49c3fa1e6320571eb
)
CONDA_URL="https://conda.anaconda.org/conda-forge/linux-64"

# Targets per step (CMake target names).
CORE_TARGETS=(FreeCADBase FreeCADApp FreeCADMainPy FreeCADMainCmd)
MODULE_TARGETS=(Materials Part Sketcher PartDesign Mesh MeshPart Import Spreadsheet Measure TechDraw
                OndselSolver Assembly)

mkdir -p "${LOG_DIR}"

# ---------------------------------------------------------------------------------------------
# What is there and what is missing.
have_python() {
    [ -f "${PY_INC}/Python.h" ] && [ -f "${PY_LIB}" ]
}
python_soname_ok() {
    "${READELF}" -d "${PY_LIB}" 2>/dev/null | grep -q "Library soname: \[libpython${PY_VER}.so\]"
}
have_boost() {
    compgen -G "${F180_PREFIX}/lib/cmake/Boost-*/BoostConfig.cmake" > /dev/null \
        && compgen -G "${F180_PREFIX}/lib/libboost_regex*.so" > /dev/null
}
have_occt() {
    [ -f "${F180_PREFIX}/lib/cmake/opencascade/OpenCASCADEConfig.cmake" ]
}
GL4ES_CMAKE="${F180_PREFIX}/lib/cmake/Fission180GL4ES"
have_gui_deps() {
    [ -f "${GL4ES_CMAKE}/Fission180GL4ES-OpenGL.cmake" ] && [ -f "${F180_PREFIX}/lib/libgl4es_f180.so" ] \
        && [ -f "${F180_PREFIX}/include/f180_gl_names.h" ] && [ -f "${F180_PREFIX}/include/gl4es/GL/glu.h" ] \
        && [ -f "${F180_PREFIX}/lib/libGLU_f180.so" ] && [ -f "${F180_PREFIX}/lib/libCoin.so" ] \
        && [ -f "${F180_PREFIX}/include/Inventor/So.h" ] && [ -f "${SITE}/PySide6/libpyside6.abi3.so" ] \
        && [ -f "${SITE}/shiboken6_generator/include/sbkversion.h" ]
}

# auto: build the Gui from the first configure when its libraries are there, so Base and App are
# compiled once (switching from BUILD_GUI=OFF to ON later recompiles them: see "Graphics" above).
if [ "${F180_GUI}" = "auto" ]; then
    if have_gui_deps; then F180_GUI=1; else F180_GUI=0; fi
fi

# Prints one line per missing piece; returns 1 if configure cannot run yet.
missing_for_configure() {
    local miss=0
    [ -f "${QT_A}/lib/cmake/Qt6/qt.toolchain.cmake" ] || { f180_log "waiting: Qt 6.8.3 for Android (deps/qt-pyside)"; miss=1; }
    [ -x "${QT_H}/bin/qtpaths" ] || [ -x "${QT_H}/libexec/moc" ] || { f180_log "waiting: host Qt 6.8.3 (deps/qt-pyside)"; miss=1; }
    if ! have_python; then
        f180_log "waiting: Python ${PY_VER} for Android (deps/python: ${PY_INC}/Python.h, ${PY_LIB})"; miss=1
    elif ! python_soname_ok; then
        # Not fatal: CMake reads the library's ELF header, sees no SONAME and links it as
        # -lpython3.11 (measured: NEEDED [libpython3.11.so] with Chaquopy's own file); the check
        # step still refuses any NEEDED entry that is a path.
        f180_log "note: ${PY_LIB} has no SONAME (dependencies.md 6.1); CMake links it by name"
    fi
    have_boost || { f180_log "waiting: Boost 1.86 (program_options regex thread date_time, CMake config) (deps/boost)"; miss=1; }
    have_occt || { f180_log "waiting: OpenCASCADE 7.8.1 (lib/cmake/opencascade) (deps/occt)"; miss=1; }
    [ -f "${F180_PREFIX}/lib/libxerces-c.so" ] || { f180_log "waiting: Xerces-C (deps/xerces-c)"; miss=1; }
    [ -f "${F180_PREFIX}/lib/libfmt.so" ] && [ -f "${F180_PREFIX}/lib/libyaml-cpp.so" ] \
        && [ -d "${F180_PREFIX}/include/eigen3" ] || { f180_log "waiting: fmt, yaml-cpp, Eigen (deps/fmt-yaml-eigen)"; miss=1; }
    [ -f "${F180_PREFIX}/lib/libfreetype.so" ] || { f180_log "waiting: FreeType (deps/freetype)"; miss=1; }
    [ -x "${SWIG_DIR}/bin/swig" ] || { f180_log "waiting: SWIG for the build machine (this script's host step)"; miss=1; }
    [ -n "${HOST_PYTHON}" ] || { f180_log "missing: python${PY_VER} on the build machine (F180_HOST_PYTHON)"; miss=1; }
    [ -f "${SRC_DIR}/src/3rdParty/GSL/include/gsl/gsl" ] || { f180_log "missing: the GSL submodule (src/3rdParty/GSL)"; miss=1; }
    [ -f "${SRC_DIR}/src/3rdParty/OndselSolver/CMakeLists.txt" ] || { f180_log "missing: the OndselSolver submodule"; miss=1; }
    return "${miss}"
}

step_status() {
    f180_log "FreeCAD for Android: prefix ${F180_PREFIX}"
    if missing_for_configure; then f180_log "configure: everything it needs is there"; fi
    if have_gui_deps; then
        f180_log "gui: Coin, gl4es and GLU for Android are in the prefix"
    else
        f180_log "gui: waiting for deps/coin-gl4es (lib/cmake/Fission180GL4ES, libgl4es_f180.so, libGLU_f180.so, libCoin.so) and deps/qt-pyside (PySide6, shiboken6 headers) in the prefix"
    fi
    return 0
}

# ---------------------------------------------------------------------------------------------
# host: SWIG 4.3.1 (+ pcre2 10.45) from conda-forge, unpacked; bin/swig is a wrapper that points
# SWIG at its own library folder (the conda binary carries conda's build prefix).
step_host() {
    if [ -x "${SWIG_DIR}/bin/swig" ] && "${SWIG_DIR}/bin/swig" -version | grep -q "SWIG Version ${SWIG_VER}"; then
        f180_log "SWIG ${SWIG_VER} for the build machine: present (${SWIG_DIR})"
        return 0
    fi
    [ -x "${VENV_PY}" ] || { f180_log "no ${VENV_PY} (made by deps/qt-pyside; needed to unpack .conda)"; return 1; }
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
    "${SWIG_DIR}/bin/swig" -version | grep "SWIG Version" | sed 's/^/[Fission 180] host: /'
    "${SWIG_DIR}/bin/swig" -python -external-runtime "${LOG_DIR}/swigpyrun-check.h"
    grep -m1 '#define SWIG_RUNTIME_VERSION' "${LOG_DIR}/swigpyrun-check.h" | sed 's/^/[Fission 180] host: /'
}

# ---------------------------------------------------------------------------------------------
# configure
cmake_args() {
    local gui="OFF"
    [ "${F180_GUI}" = "1" ] && gui="ON"
    # -gline-tables-only replaces the NDK's default -g: file and line for a crash report from the
    # headset (the build tree keeps unstripped libraries), without full debug info, which would
    # make FreeCAD's objects several GB and its links slow and memory-hungry on this machine.
    # The Android folder first (headers of the prefix, Qt, PySide; on the home server it is
    # /android-cache, outside the repository, so the repository's rule did not cover it: 2026-12-17,
    # four libraries carried /android-cache), then the more specific source and build folders.
    local flags="-gline-tables-only -ffile-prefix-map=${F180_ANDROID}/=android/"
    flags+=" -ffile-prefix-map=${SRC_DIR}/=src/ -ffile-prefix-map=${BUILD_DIR}/=build/"
    ARGS=(
        -S "${SRC_DIR}" -B "${BUILD_DIR}" -G Ninja
        # Qt's own toolchain file, chained to the NDK's (as Qt for Android's CMake expects).
        -DCMAKE_TOOLCHAIN_FILE="${QT_A}/lib/cmake/Qt6/qt.toolchain.cmake"
        -DQT_CHAINLOAD_TOOLCHAIN_FILE="${F180_TOOLCHAIN}"
        -DQT_HOST_PATH="${QT_H}"
        -DANDROID_NDK_ROOT="${ANDROID_NDK_HOME}" -DANDROID_SDK_ROOT="${ANDROID_HOME}"
        -DANDROID_ABI="${F180_ABI}" -DANDROID_PLATFORM="android-${F180_API}" -DANDROID_STL=c++_shared
        -DCMAKE_BUILD_TYPE=Release
        -DCMAKE_INSTALL_PREFIX="${INSTALL_DIR}"
        -DCMAKE_PREFIX_PATH="${F180_PREFIX}"
        -DCMAKE_FIND_ROOT_PATH="${F180_PREFIX}"
        -DCMAKE_POSITION_INDEPENDENT_CODE=ON
        # -O2 (the NDK's Release default is -O3: it comes first, ours wins), one section per
        # function and object, unused ones dropped at link time (--gc-sections, also the NDK's
        # Release default), relative source paths in __FILE__ strings and debug info.
        -DCMAKE_C_FLAGS_RELEASE="-O2 -DNDEBUG" -DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG"
        -DCMAKE_C_FLAGS="-ffunction-sections -fdata-sections ${flags}"
        -DCMAKE_CXX_FLAGS="-ffunction-sections -fdata-sections ${flags}"
        # --as-needed: a library records only the libraries it really calls into (FreeCAD links
        # ${Boost_LIBRARIES} and others everywhere; deps/boost measured that nothing calls
        # Boost regex / date_time / thread), so fewer libraries load at start. Safe with
        # --no-undefined (FreeCAD's and the NDK's default): every symbol still has to resolve.
        -DCMAKE_SHARED_LINKER_FLAGS="-Wl,--gc-sections -Wl,--as-needed"
        -DCMAKE_MODULE_LINKER_FLAGS="-Wl,--gc-sections -Wl,--as-needed"
        -DCMAKE_EXE_LINKER_FLAGS="-Wl,--gc-sections -Wl,--as-needed"
        # No RUNPATH: on the headset the libraries are found by name (the app's library folder).
        -DCMAKE_SKIP_RPATH=ON
        -DFREECAD_USE_CCACHE=OFF
        # Python: the headset's headers and library, the build machine's interpreter.
        -DPython3_EXECUTABLE="${HOST_PYTHON}"
        -DPython3_INCLUDE_DIR="${PY_INC}"
        -DPython3_LIBRARY="${PY_LIB}"
        -DBUILD_DYNAMIC_LINK_PYTHON=ON
        -DINSTALL_TO_SITEPACKAGES=OFF
        -DFREECAD_CHECK_PIVY=OFF
        # SWIG: found on CMAKE_PROGRAM_PATH (SetupSwig.cmake:6-9 unsets SWIG_EXECUTABLE and
        # searches again on every configure, so a -DSWIG_EXECUTABLE would be thrown away).
        -DCMAKE_PROGRAM_PATH="${SWIG_DIR}/bin"
        # Libraries from the prefix. ICU 75.1 is there as static libraries (deps/icu: libicuuc.a,
        # libicui18n.a, stub data): FreeCAD's own find_package(ICU REQUIRED COMPONENTS uc i18n)
        # finds them, so Base::Tools::getIdentifier names objects exactly as on the PC; about 60 KB
        # of it ends up in libFreeCADBase.so, nothing exported (deps/icu/build.sh).
        # No CMake package registry (~/.cmake/packages): only the prefix and Qt's kit are searched.
        -DCMAKE_FIND_USE_PACKAGE_REGISTRY=OFF
        -DFREECAD_USE_EXTERNAL_FMT=ON
        -DFREECAD_USE_FREETYPE=ON
        -DOCCT_CMAKE_FALLBACK=OFF
        -DFREECAD_USE_PCL=OFF
        # Only Points (off) uses libE57Format; "external" just skips building the bundled copy.
        -DFREECAD_USE_EXTERNAL_E57FORMAT=ON
        -DFREECAD_USE_3DCONNEXION_LEGACY=OFF
        -DFREECAD_QT_VERSION=6
        -DENABLE_DEVELOPER_TESTS=OFF
        -DBUILD_GUI="${gui}"
        # Modules Fission needs.
        -DBUILD_PART=ON -DBUILD_MATERIAL=ON -DBUILD_PART_DESIGN=ON -DBUILD_SKETCHER=ON
        -DBUILD_MESH=ON -DBUILD_MESH_PART=ON -DBUILD_IMPORT=ON -DBUILD_TECHDRAW=ON -DBUILD_DRAFT=ON
        -DBUILD_SPREADSHEET=ON -DBUILD_MEASURE=ON -DBUILD_ASSEMBLY=ON -DBUILD_SHOW=ON
        -DBUILD_FISSION180=ON -DBUILD_FISSION180_XR=OFF
        # The toolpaths of MANUFACTURE; its Python module "area" is written with pybind11 (deps/pybind11: headers
        # only; NOPYTHON: its CMake files look for no Python of their own).
        -DBUILD_CAM=ON -DPYBIND11_NOPYTHON=ON
        # Everything else off.
        -DBUILD_FEM=OFF -DBUILD_FEM_NETGEN=OFF -DBUILD_BIM=OFF -DBUILD_POINTS=OFF
        -DBUILD_REVERSEENGINEERING=OFF -DBUILD_ROBOT=OFF -DBUILD_CLOUD=OFF -DBUILD_WEB=OFF
        -DBUILD_OPENSCAD=OFF -DBUILD_INSPECTION=OFF -DBUILD_FLAT_MESH=OFF -DBUILD_TEST=OFF
        -DBUILD_ADDONMGR=OFF -DBUILD_START=OFF -DBUILD_HELP=OFF -DBUILD_TUX=OFF -DBUILD_IDF=OFF
        -DBUILD_PLOT=OFF -DBUILD_SURFACE=OFF -DBUILD_SANDBOX=OFF -DBUILD_TEMPLATE=OFF
        -DBUILD_JTREADER=OFF -DBUILD_DRAWING=OFF -DBUILD_MATERIAL_EXTERNAL=OFF -DBUILD_VR=OFF
        -DBUILD_DESIGNER_PLUGIN=OFF
    )
    if [ "${gui}" = "OFF" ]; then
        ARGS+=(-DCMAKE_PROJECT_INCLUDE="${HERE}/nogui-linguist.cmake")
    else
        ARGS+=(-UCMAKE_PROJECT_INCLUDE)
    fi
    if [ "${gui}" = "ON" ]; then
        # = Fission180GL4ES_COMPILE_FLAGS (lib/cmake/Fission180GL4ES/Fission180GL4ESConfig.cmake)
        local gl="-include ${F180_PREFIX}/include/f180_gl_names.h -idirafter ${F180_PREFIX}/include/gl4es -DF180_GL4ES"
        # -U: the non-GUI stage cached "no GL/gl.h" (ConfigureChecks.cmake:12, QuarterWidget.cpp:59).
        # HAVE_GLESv2: Qt6Gui's FindGLESv2 test-links glClear against libGLESv2; with gl4es' names
        # force-included that call is f180_glClear, which only gl4es defines, so the test cannot
        # pass. The NDK's GLESv2 is there (API 29 sysroot): the answer is given instead.
        ARGS=(-C "${GL4ES_CMAKE}/Fission180GL4ES-OpenGL.cmake" -UHAVE_GL_GL_H -DHAVE_GLESv2=ON "${ARGS[@]}")
        ARGS+=(
            -DCMAKE_C_FLAGS="-ffunction-sections -fdata-sections ${flags} ${gl}"
            -DCMAKE_CXX_FLAGS="-ffunction-sections -fdata-sections ${flags} ${gl}"
            -DCoin_DIR="$(dirname "$(compgen -G "${F180_PREFIX}/lib/cmake/Coin-*/coin-config.cmake" | head -1)")"
            -DShiboken6_INCLUDE_DIR="${SITE}/shiboken6_generator/include"
            -DSHIBOKEN_INCLUDE_DIR="${SITE}/shiboken6_generator/include"
            -DSHIBOKEN_LIBRARY="${SITE}/shiboken6/libshiboken6.abi3.so"
            -DPYSIDE_INCLUDE_DIR="${SITE}/PySide6/include"
            -DPYSIDE_LIBRARY="${SITE}/PySide6/libpyside6.abi3.so"
        )
    fi
}

step_configure() {
    missing_for_configure || { f180_log "configure: not yet (see above)"; return 2; }
    cmake_args
    f180_log "configure: ${BUILD_DIR} (BUILD_GUI=$([ "${F180_GUI}" = 1 ] && echo ON || echo OFF)); log ${LOG_DIR}/configure.log"
    if ! SWIG_LIB= cmake "${ARGS[@]}" > "${LOG_DIR}/configure.log" 2>&1; then
        f180_log "configure failed:"
        grep -n -B2 -A12 "CMake Error" "${LOG_DIR}/configure.log" | head -60 | sed 's/^/[Fission 180]   /'
        return 1
    fi
    grep -E "^-- (Compiling with Qt|Set up to compile with Qt|Found Python3|SWIG|Compiler:|prefix:)" \
        "${LOG_DIR}/configure.log" | sed 's/^/[Fission 180]   /' || true
}

# ---------------------------------------------------------------------------------------------
# Compiling: one big build at a time (f180_locked), JOBS jobs.
build_targets() {
    local name="$1"; shift
    [ -f "${BUILD_DIR}/build.ninja" ] || { f180_log "${name}: not configured yet"; return 2; }
    f180_log "${name}: ninja ${*} (-j${F180_JOBS}); log ${LOG_DIR}/${name}.log"
    # -k 0: keep compiling what does not depend on a failed file, so one run shows every error.
    if ! f180_locked ninja -C "${BUILD_DIR}" -j"${F180_JOBS}" -k 0 "$@" > "${LOG_DIR}/${name}.log" 2>&1; then
        f180_log "${name} failed:"
        grep -E "error:" "${LOG_DIR}/${name}.log" | sort | uniq -c | sort -rn | head -40 | sed 's/^/[Fission 180]   /'
        return 1
    fi
    f180_log "${name}: built"
}
step_core() { build_targets core "${CORE_TARGETS[@]}"; }
step_modules() {
    # Then everything else the configured tree builds (Python files, resources, translations;
    # with F180_GUI=1 also the Gui libraries).
    build_targets modules "${MODULE_TARGETS[@]}" && build_targets rest all
}
step_gui() {
    if [ "${F180_GUI}" != "1" ]; then
        f180_log "gui: skipped (BUILD_GUI=OFF: F180_GUI=0, or Coin/gl4es/GLU/PySide6 were not in the prefix)"
        return 0
    fi
    have_gui_deps || { step_status; f180_log "gui: stopped before compiling anything"; return 2; }
    build_targets gui all
}

# ---------------------------------------------------------------------------------------------
# install: stripped (CMake's install/strip with the NDK's llvm-strip), then every ELF file that is
# not stripped yet (for example Python modules copied, not installed by CMake) stripped too.
step_install() {
    [ -f "${BUILD_DIR}/build.ninja" ] || { f180_log "install: not configured yet"; return 2; }
    f180_log "install: ${INSTALL_DIR}; log ${LOG_DIR}/install.log"
    rm -rf "${INSTALL_DIR}"
    if ! f180_locked cmake --install "${BUILD_DIR}" --strip > "${LOG_DIR}/install.log" 2>&1; then
        f180_log "install failed:"; tail -20 "${LOG_DIR}/install.log" | sed 's/^/[Fission 180]   /'; return 1
    fi
    local f n=0
    while IFS= read -r -d '' f; do
        if file -b "${f}" | grep -q "ELF 64-bit.*not stripped"; then
            "${STRIP}" --strip-unneeded "${f}"; n=$((n + 1))
        fi
    done < <(find "${INSTALL_DIR}" -type f -name '*.so*' -print0)
    f180_log "install: done ($(du -sh "${INSTALL_DIR}" | cut -f1); ${n} more ELF files stripped)"
}

# ---------------------------------------------------------------------------------------------
# check: every ELF file in the install (or the build tree, before install).
step_check() {
    local root="${INSTALL_DIR}"
    [ -d "${root}" ] || root="${BUILD_DIR}"
    [ -d "${root}" ] || { f180_log "check: nothing built yet"; return 2; }
    "${HOST_PYTHON:-python3}" -I - "${root}" "${READELF}" "${F180_PREFIX}" "${QT_A}/lib" "${SITE}" \
        "${NDK_SYSLIB}" "${F180_REPO}" "${F180_ANDROID}" "${STRIP}" "${F180_LLVM}/bin/llvm-nm" <<'EOF'
import os, re, subprocess, sys, tempfile
root, readelf, prefix, qtlib, site, ndklib, repo, cache, strip, nm = sys.argv[1:11]

def elf_files(top):
    for d, dirs, files in os.walk(top):
        dirs[:] = [x for x in dirs if x not in ("CMakeFiles",)]
        for f in files:
            p = os.path.join(d, f)
            if os.path.islink(p) or not os.path.isfile(p):
                continue
            with open(p, "rb") as fh:
                if fh.read(4) == b"\x7fELF":
                    yield p

def dyn(p):
    out = subprocess.run([readelf, "-h", "-d", p], capture_output=True, text=True).stdout
    machine = re.search(r"Machine:\s+(.*)", out)
    needed = re.findall(r"\(NEEDED\)\s+Shared library: \[(.*?)\]", out)
    soname = re.findall(r"\(SONAME\)\s+Library soname: \[(.*?)\]", out)
    runpath = re.findall(r"\((?:RUNPATH|RPATH)\)\s+Library r\w*path: \[(.*?)\]", out)
    return (machine.group(1).strip() if machine else "?"), needed, soname, runpath

def names_in(top, recurse=True):
    found = set()
    if os.path.isdir(top):
        for d, dirs, files in os.walk(top):
            found.update(f for f in files if ".so" in f)
            if not recurse:
                break
    return found

built = list(elf_files(root))
ours = {os.path.basename(p) for p in built}
for p in built:
    m, n, s, r = dyn(p)
    ours.update(s)
prefix_libs = names_in(os.path.join(prefix, "lib"), recurse=False)
qt_libs = names_in(qtlib, recurse=False) | names_in(os.path.join(qtlib, "..", "plugins"))
site_libs = names_in(site)
ndk = names_in(ndklib, recurse=False) | {"libc++_shared.so"}
android_public = {"libc.so", "libm.so", "libdl.so", "liblog.so", "libz.so", "libandroid.so",
                  "libEGL.so", "libGLESv2.so", "libGLESv3.so", "libjnigraphics.so", "libvulkan.so",
                  "libnativewindow.so", "libc++_shared.so"}
problems, uses = [], {}
for p in sorted(built):
    rel = os.path.relpath(p, root)
    machine, needed, soname, runpath = dyn(p)
    if "AArch64" not in machine:
        problems.append(f"{rel}: machine {machine}, not AArch64")
        continue
    for r in runpath:
        problems.append(f"{rel}: RUNPATH/RPATH {r}")
    if p.endswith(".so") and not soname:
        problems.append(f"{rel}: no SONAME")
    for lib in needed:
        if "/" in lib:
            problems.append(f"{rel}: NEEDED is a path: {lib}")
            continue
        if lib in ours:
            where = "FreeCAD"
        elif lib in android_public:
            where = "Android"
        elif lib in prefix_libs:
            where = "prefix"
        elif lib in qt_libs:
            where = "Qt"
        elif lib in site_libs:
            where = "site-packages"
        elif lib in ndk:
            where = "NDK (not a public library: check)"
            problems.append(f"{rel}: NEEDED {lib} is an NDK stub outside the usual public set")
        else:
            where = "MISSING"
            problems.append(f"{rel}: NEEDED {lib} is nowhere (not built here, not in the prefix, Qt or Android)")
        if re.search(r"\.so\.\d", lib):
            problems.append(f"{rel}: NEEDED {lib} has a version suffix (APKs only hold lib*.so names)")
        uses.setdefault(where, set()).add(lib)
    # W1's gate (gl4es-proof.md 4.4): no plain GL/GLU import; every GL call is an f180_ name that
    # only gl4es (libgl4es_f180.so, libGLU_f180.so) defines.
    undef = subprocess.run([nm, "-D", "--undefined-only", p], capture_output=True, text=True).stdout.split()
    plain = sorted({u.split("@")[0] for u in undef if re.match(r"^glu?[A-Z]", u)})
    if plain:
        problems.append(f"{rel}: imports plain GL names (would bypass gl4es): {' '.join(plain[:8])}")
    # Build-machine paths: judged on the file as it ships (stripped). In the build tree the
    # debug information (removed at install) holds source and build paths by design.
    with open(p, "rb") as fh:
        data = fh.read()
    if b".debug_" in data:
        with tempfile.NamedTemporaryFile() as tmp:
            subprocess.run([strip, "--strip-unneeded", "-o", tmp.name, p], check=True)
            data = open(tmp.name, "rb").read()
    # (Not "/home/" alone: FreeCAD's SVG icons, compiled into the libraries as Qt resources, carry
    # Inkscape's "export-filename=/home/<someone>/..." notes from their authors' machines.)
    for host in (repo.encode(), cache.encode(), b"/usr/lib/x86_64", b"/usr/include"):
        if host in data:
            problems.append(f"{rel}: contains the build-machine path {host.decode()}")
            break
print(f"[Fission 180] check: {len(built)} ELF files under {root}")
for where in sorted(uses):
    print(f"[Fission 180]   NEEDED from {where}: {' '.join(sorted(uses[where]))}")
not_lib = sorted(os.path.relpath(p, root) for p in built if p.endswith(".so") and not os.path.basename(p).startswith("lib"))
if not_lib:
    print(f"[Fission 180]   note for the APK (W4): {len(not_lib)} libraries are not named lib*.so "
          f"(Python modules), so they cannot go into the APK's lib/ folder as they are: "
          + " ".join(os.path.basename(x) for x in not_lib))
for line in problems:
    print(f"[Fission 180] PROBLEM: {line}")
print(f"[Fission 180] check: {len(problems)} problem(s)")
sys.exit(1 if problems else 0)
EOF
}

# ---------------------------------------------------------------------------------------------
main() {
    local steps=("$@") s rc=0
    if [ "${#steps[@]}" -eq 0 ]; then
        steps=(status host configure core modules)
        [ "${F180_GUI}" = "1" ] && steps+=(gui)
        steps+=(install check)
    fi
    for s in "${steps[@]}"; do
        case "${s}" in
            status|host|configure|core|modules|gui|install|check) "step_${s}" || rc=$? ;;
            *) f180_log "unknown step ${s}"; return 64 ;;
        esac
        if [ "${rc}" -ne 0 ]; then
            f180_log "stopped at ${s} (exit ${rc})"
            return "${rc}"
        fi
    done
}
# Run only when executed (sourcing gives the functions, for trying single steps by hand).
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
    main "$@"
fi
