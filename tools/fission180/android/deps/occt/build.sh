#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: builds OpenCASCADE (OCCT) 7.8.1 for Android arm64-v8a, API 29, NDK r26b,
# libc++_shared: shared libraries, headers, CMake config, into .fission180-cache/android/prefix/arm64-v8a.
# Why: OCCT is FreeCAD's geometry kernel. Part and everything built on it (Sketcher, PartDesign,
# Import, Mesh, TechDraw, Assembly, Fission's own tools) call it.
#
# What is built: only the 34 toolkits FreeCAD links, nothing else (no Draw, samples, tests, OpenGL /
# GLES renderer, VTK, FFmpeg, FreeImage, OpenVR, Draco, TBB, Eigen). The 34 are FreeCAD's own list
# (cMake/FindOCC.cmake:92-136, which also runs when OCCT's CMake config is found: it overwrites
# OCC_LIBRARIES from :22) plus TKDE, which OCCT needs under TKDESTEP/TKDEIGES/TKDESTL/TKDEGLTF; the same
# 34 the FreeCAD 1.1.4 AppImage's NEEDED closure shows (docs/fission180/quest-native/dependencies.md 1.5).
# All OCCT modules are off; the toolkits are named in BUILD_ADDITIONAL_TOOLKITS, OCCT adds their
# dependencies (src/TK*/EXTERNLIB): the closure of the 33 FindOCC toolkits is exactly these 34.
# Visualization's TKService and TKV3d are built (TKXCAF, TKVCAF, TKMeshVS, TKRWMesh need them, and
# FreeCAD links them); TKOpenGl / TKOpenGles are not.
#
# Same source and options as the desktop build FreeCAD 1.1.4 / Fission use today (pixi.lock:307,
# conda-forge occt-7.8.1-all_h4c4714a_203, whose recipe is inside that package: info/recipe/):
#   - source: tag V7_8_1, commit pinned below (GitHub archive URLs answer 403 here, so git clone);
#   - the 16 patches that build applies (patches/, copied unchanged from that recipe, in its order;
#     0012 is commented out there, so it is not here either). They fix fillets, filling, offsets,
#     sweeps and crashes; without them the Quest would model differently from the desktop.
#     0006 applies with fuzz (GNU patch default, as conda-build does); the desktop library carries it
#     (libTKOffset's TryProject tests BuildCurve3d's result). One more patch of our own,
#     f180-0001: four DE providers include a header of TKBinXCAF (not built) and never use it;
#     the include is removed (no code change; the desktop's TKDE* libraries do not need TKBinXCAF);
#     f180-0002: FreeType 2.13.3 made FT_Outline.tags unsigned (the prefix has 2.14.1, the desktop
#     OCCT was compiled against 2.12.1): one line of StdPrs_BRepFont, fixed as OCCT 7.9.0 does;
#   - exceptions kept in Release (BUILD_RELEASE_DISABLE_EXCEPTIONS=OFF): FreeCAD catches
#     Standard_Failure; OCCT's default would remove the range checks that throw it;
#   - RapidJSON on (headers only, at the commit conda-forge's rapidjson 1.1.0.post20240409 uses,
#     pixi.lock:357; its headers are byte-identical to that package's). Without it TKDEGLTF builds,
#     but glTF import/export (FreeCAD's Import module offers both: src/Mod/Import/Init.py:36,38)
#     fails with "OCCT has been built without RapidJSON support". Only needed while compiling OCCT:
#     no installed header FreeCAD includes pulls it in, so it is not installed;
#   - no TBB (the desktop build has none either: USE_TBB OFF, no tbb in the package's depends);
#     OCCT's parallel code then uses its own thread pool (OSD_ThreadPool), same results;
#   - FreeType from the prefix (tools/fission180/android/deps/freetype): TKService needs it.
#   Desktop extras left out, and why that is safe: FreeImage (OCCT image files: FreeCAD includes no
#   TKService header at all), fontconfig and X11 (Linux only), VTK (TKIVtk is not built).
# Compiler and linker: -O2, -ffunction-sections -fdata-sections, --gc-sections, --as-needed (as the
# desktop build: its libraries list only the libraries they call), -g0 (the NDK adds -g; OCCT links
# with -Wl,-s anyway, so debug info would only slow the compile), -ffile-prefix-map (no build-machine
# paths in the messages OCCT builds from __FILE__). Installed libraries stripped, SONAME libTK*.so
# (no version suffix: Android packages only lib*.so).
# Not installed: OCCT's env.sh / custom*.sh (build-machine scripts) and the resources for parts not
# built (DrawResources, Shaders, Textures, XRResources). OCCT reads resources only when a CSF_*Defaults
# variable names their folder (src/Resource/Resource_Manager.cxx, GetResourcePath); the desktop
# FreeCAD sets none, so the APK does not need share/opencascade/resources to behave the same.
#
# Usage: tools/fission180/android/deps/occt/build.sh           build if not installed, then check
#        tools/fission180/android/deps/occt/build.sh --check   only check what is installed
#        FORCE=1 rebuilds; JOBS=n compile jobs (default 3; the compile holds the shared build lock).
#        F180_QEMU_TEST=1 also RUNS OCCT on Android's own C library (with the build or --check): see
#        qemu_numbers below (needs qemu-aarch64 and the Android 10 runtime deps/python unpacks).
# "Installed" means: build/occt/installed.stamp matches this script's version, commits, toolkit
# list, patches and configuration, and every toolkit library, the headers and the CMake config exist.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../common.sh
source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"

OCCT_VERSION="7.8.1"
OCCT_TAG="V7_8_1"
OCCT_GIT="https://github.com/Open-Cascade-SAS/OCCT"
OCCT_COMMIT="bd2a789f15235755ce4d1a3b07379a2e062fdc2e"
RAPIDJSON_GIT="https://github.com/Tencent/rapidjson"
RAPIDJSON_COMMIT="ab1842a2dae061284c0a62dca1cc6d5e7e37e346"
OCCT_JOBS="${JOBS:-3}"

# The toolkits FreeCAD needs (sorted). Nothing else is built or installed.
TOOLKITS=(
    TKBO TKBRep TKBin TKBinL TKBool TKCAF TKCDF TKDE TKDEGLTF TKDEIGES TKDESTEP TKDESTL
    TKFeat TKFillet TKG2d TKG3d TKGeomAlgo TKGeomBase TKHLR TKLCAF TKMath TKMesh TKMeshVS
    TKOffset TKPrim TKRWMesh TKService TKShHealing TKTopAlgo TKV3d TKVCAF TKXCAF TKXSBase TKernel
)
# conda-forge occt 7.8.1 build 203's patches, in its order, with their sha256; then Fission's.
PATCHES=(
    "0001-cmake-Don-t-try-to-write-to-install-directory.-You-k.patch 5f6b1dadb0754f1f7e9d39cf8dde9b5a53b6718cd2a3463d463ff359c9afa17b"
    "0002-GeomPlate_BuildAveragePlane-BasePlan-Don-t-set-yvect.patch 3e4226d62f9674b68c107a00a8f3194bb30161231570a1ea2d8595367793de3e"
    "0003-BRepFill_Filling-WireFromList-We-can-t-assume-that-a.patch 1aa36f7e8baddd67aa0f955cd1d74b78ee9c380722f72ab38fc6aba44dfad3b6"
    "0004-BRepFill_Filling-Curve-constraints-confused-by-impli.patch 88c74a86bdd5e6f6fa6c7b796307844cae9f83460e3a4d0244ea49f07be7d634"
    "0005-BRepFill_Filling-Don-t-even-attempt-to-build-with-em.patch c515acdca417f19b43b28c450a25e577f2c5d573e2fd3b44db80f243e417517e"
    "0006-BRepOffset_Tool-TryProject-Check-return-of-BRepLib-B.patch 5973c315eeab47a0a833e33bdd346438078368b400898f1cb23fbe55601c52b9"
    "0007-ChFi3d_Builder-ChFi3d_ComputeCurves-set-tolreached-f.patch 17a66ed11e68e986c857b9024086658a6b5aee2c573a9abff049ff027b256545"
    "0008-BRepLib-MakeEdge-Setting-closed-flag-of-generated-ed.patch 0399ada81ee6e0f9cb655749096f8e40cf5976eed8cd24a073a41cc5203765ae"
    "0009-BRepFill_CompatibleWires-segfault.-See-following.patch 77c4b245d19daedebac28cfbef7ac967c08c45a57cb353e3b482ea079f7c4058"
    "0010-BRepFill_OffsetWire-segfault.-See-following.patch 79df3cb879584aacb4e1a15c08ac4e26f613e3bb64765a95b8b43a5912a90849"
    "0011-ChFiDS_FilSpine-Allow-usage-of-externally-assigned-l.patch d5ab7c5a3ad811a73e8916fe27e9af3006503460bc4d159eeb51ccf3374ef8df"
    "0013-BRepFill_PipeShell-Fix-segfault-with-line-as-profile.patch eedbd4d86fa922110a76468347c77add99ab32d6b7e76f74c316cc5a1cf9723a"
    "0015-build-Expand-preprocessor-conditional-on-non-standar.patch 5afb514bbbf2197ecd332e2898b2ecd4d2f5c61547f14ffd319fceb6ea6d51d7"
    "0016-IntPatch_Intersection-Consider-intersection-of-a-clo.patch 9e28c212a65eb2cb6cedf0f7670a08d672079a4d3a85d16798e630e030e9c661"
    "0017-ChFi3d_Builder-Fix-blend-across-seam.-See-following.patch 32d3d6f47dfed01b7293a760be4d2891b9e6e32c35d8222c9ec6c30f77bb1a1e"
    "0018-Fix-0033576-BRepTools_NurbsConvertModification-NewPo.patch 2a4447051125acd28509575f40db99ec7f8d1533ac7b535b4d99d458161b5bf3"
    # Fission 180's own: needed only because TKBinXCAF is not built (no code change; see the file).
    "f180-0001-drop-unused-BinXCAFDrivers-include.patch cb53d8faff4217bdf6600f6b7d41ec81be3f9d58d3970b24ed50eeb3c045b301"
    # FreeType 2.13.3+ (the prefix has 2.14.1): OCCT 7.9.0's own fix of the same line.
    "f180-0002-freetype-2.13.3-outline-tags.patch e8e1301ca4f6ad64beaf7eb09eb33334a8f786d9d77d109480da306bd32d0207"
)

SRC_ROOT="${F180_SRC}/occt"
SRC_DIR="${SRC_ROOT}/OCCT-${OCCT_VERSION}"
RJ_DIR="${SRC_ROOT}/rapidjson"
BUILD_ROOT="${F180_BUILD}/occt"
BUILD_DIR="${BUILD_ROOT}/cmake"
LOG_DIR="${BUILD_ROOT}/logs"
STAMP="${BUILD_ROOT}/installed.stamp"
OCC_INC="${F180_PREFIX}/include/opencascade"
OCC_CMAKE="${F180_PREFIX}/lib/cmake/opencascade"
mkdir -p "${SRC_ROOT}" "${BUILD_ROOT}" "${LOG_DIR}"

# Everything given to OCCT's CMake (also the configuration fingerprint in the stamp).
occt_cmake_args() {
    local maps="-ffile-prefix-map=${SRC_DIR}/=occt-${OCCT_VERSION}/ -ffile-prefix-map=${BUILD_DIR}/=occt-build/"
    maps+=" -ffile-prefix-map=${RJ_DIR}/=rapidjson/ -ffile-prefix-map=${F180_PREFIX}/=prefix/"
    maps+=" -ffile-prefix-map=${ANDROID_NDK_HOME}/=ndk/"
    printf '%s\n' "${F180_CMAKE_ARGS[@]}" \
        -DCMAKE_C_FLAGS_RELEASE="-O2 -DNDEBUG -g0 -ffunction-sections -fdata-sections ${maps}" \
        -DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG -g0 -ffunction-sections -fdata-sections ${maps}" \
        -DCMAKE_SHARED_LINKER_FLAGS="-Wl,--gc-sections -Wl,--as-needed" \
        -DINSTALL_DIR="${F180_PREFIX}" \
        -DINSTALL_DIR_LAYOUT=Unix \
        -DBUILD_LIBRARY_TYPE=Shared \
        -DBUILD_SOVERSION_NUMBERS=0 \
        -DBUILD_MODULE_FoundationClasses=OFF -DBUILD_MODULE_ModelingData=OFF \
        -DBUILD_MODULE_ModelingAlgorithms=OFF -DBUILD_MODULE_Visualization=OFF \
        -DBUILD_MODULE_ApplicationFramework=OFF -DBUILD_MODULE_DataExchange=OFF \
        -DBUILD_MODULE_DETools=OFF -DBUILD_MODULE_Draw=OFF \
        -DBUILD_ADDITIONAL_TOOLKITS="${TOOLKITS[*]}" \
        -DBUILD_RELEASE_DISABLE_EXCEPTIONS=OFF \
        -DBUILD_DOC_Overview=OFF -DBUILD_Inspector=OFF -DBUILD_SAMPLES_QT=OFF \
        -DINSTALL_SAMPLES=OFF -DINSTALL_TEST_CASES=OFF -DBUILD_YACCLEX=OFF -DBUILD_RESOURCES=OFF \
        -DBUILD_USE_PCH=OFF -DUSE_MMGR_TYPE=NATIVE \
        -DUSE_FREETYPE=ON -DUSE_RAPIDJSON=ON \
        -DUSE_FREEIMAGE=OFF -DUSE_FFMPEG=OFF -DUSE_OPENVR=OFF -DUSE_DRACO=OFF -DUSE_TBB=OFF \
        -DUSE_EIGEN=OFF -DUSE_VTK=OFF -DUSE_TK=OFF \
        -DINSTALL_FREETYPE=OFF -DINSTALL_RAPIDJSON=OFF \
        -D3RDPARTY_FREETYPE_DIR="${F180_PREFIX}" \
        -D3RDPARTY_FREETYPE_INCLUDE_DIR_ft2build="${F180_PREFIX}/include/freetype2" \
        -D3RDPARTY_FREETYPE_INCLUDE_DIR_freetype2="${F180_PREFIX}/include/freetype2" \
        -D3RDPARTY_FREETYPE_LIBRARY="${F180_PREFIX}/lib/libfreetype.so" \
        -D3RDPARTY_FREETYPE_LIBRARY_DIR="${F180_PREFIX}/lib" \
        -D3RDPARTY_RAPIDJSON_DIR="${RJ_DIR}" \
        -D3RDPARTY_RAPIDJSON_INCLUDE_DIR="${RJ_DIR}/include"
}

patches_sha() { local p; for p in "${PATCHES[@]}"; do echo "${p}"; done | sha256sum | cut -c1-64; }

# Sources: what the prepared tree is made of.
source_text() {
    echo "occt ${OCCT_VERSION} ${OCCT_COMMIT} rapidjson ${RAPIDJSON_COMMIT} patches $(patches_sha)"
}

# What the stamp records: any change here means a rebuild (comments in this script do not).
stamp_text() {
    source_text
    echo "toolkits ${TOOLKITS[*]}"
    echo "config $(occt_cmake_args | sha256sum | cut -c1-64)"
}

is_installed() {
    local tk
    [ -f "${STAMP}" ] && [ "$(cat "${STAMP}")" = "$(stamp_text)" ] || return 1
    for tk in "${TOOLKITS[@]}"; do [ -f "${F180_PREFIX}/lib/lib${tk}.so" ] || return 1; done
    [ -f "${OCC_CMAKE}/OpenCASCADEConfig.cmake" ] \
        && grep -Eq "define OCC_VERSION_COMPLETE[[:space:]]+\"${OCCT_VERSION}\"" "${OCC_INC}/Standard_Version.hxx" 2>/dev/null
}

# ---------------------------------------------------------------------------------------------
# Sources: pinned commits (git, checked), each in its own new folder; then the desktop's patches.
prepare_sources() {
    local marker="${SRC_DIR}/.f180-prepared" entry name sha got
    if [ -f "${marker}" ] && [ "$(cat "${marker}")" = "$(source_text)" ] \
        && [ -f "${RJ_DIR}/include/rapidjson/rapidjson.h" ]; then
        f180_log "occt: sources already prepared in ${SRC_DIR}"
        return 0
    fi
    for entry in "${PATCHES[@]}"; do
        name="${entry%% *}"; sha="${entry##* }"
        got="$(sha256sum "${HERE}/patches/${name}" | cut -d' ' -f1)"
        [ "${got}" = "${sha}" ] || { f180_log "occt: patch ${name} has sha256 ${got}, expected ${sha}"; return 1; }
    done
    rm -rf "${SRC_DIR}" "${RJ_DIR}" "${SRC_ROOT}/occt.tmp" "${SRC_ROOT}/rapidjson.tmp" "${BUILD_DIR}"

    f180_log "occt: fetching ${OCCT_GIT} ${OCCT_TAG}"
    git -c advice.detachedHead=false clone --quiet --depth 1 --branch "${OCCT_TAG}" "${OCCT_GIT}" "${SRC_ROOT}/occt.tmp"
    got="$(git -C "${SRC_ROOT}/occt.tmp" rev-parse HEAD)"
    [ "${got}" = "${OCCT_COMMIT}" ] || { f180_log "occt: ${OCCT_TAG} is commit ${got}, expected ${OCCT_COMMIT}"; return 1; }
    rm -rf "${SRC_ROOT}/occt.tmp/.git"
    mv "${SRC_ROOT}/occt.tmp" "${SRC_DIR}"

    f180_log "occt: fetching ${RAPIDJSON_GIT} ${RAPIDJSON_COMMIT}"
    mkdir "${SRC_ROOT}/rapidjson.tmp"
    git -C "${SRC_ROOT}/rapidjson.tmp" init --quiet
    git -C "${SRC_ROOT}/rapidjson.tmp" fetch --quiet --depth 1 "${RAPIDJSON_GIT}" "${RAPIDJSON_COMMIT}"
    git -C "${SRC_ROOT}/rapidjson.tmp" -c advice.detachedHead=false checkout --quiet FETCH_HEAD
    got="$(git -C "${SRC_ROOT}/rapidjson.tmp" rev-parse HEAD)"
    [ "${got}" = "${RAPIDJSON_COMMIT}" ] || { f180_log "occt: rapidjson is commit ${got}, expected ${RAPIDJSON_COMMIT}"; return 1; }
    rm -rf "${SRC_ROOT}/rapidjson.tmp/.git"
    mv "${SRC_ROOT}/rapidjson.tmp" "${RJ_DIR}"

    # Same tool and fuzz as conda-build (GNU patch defaults); a patch that does not apply stops here.
    for entry in "${PATCHES[@]}"; do
        name="${entry%% *}"
        patch -d "${SRC_DIR}" -p1 --forward --batch --no-backup-if-mismatch -i "${HERE}/patches/${name}" \
            | sed 's/^/    /'
    done
    source_text > "${marker}"
    f180_log "occt: sources ready in ${SRC_DIR} (${#PATCHES[@]} patches applied)"
}

# ---------------------------------------------------------------------------------------------
# Configure, compile, install: runs under the shared build lock (one big build at a time).
# An interrupted compile resumes: the build tree is kept while the configuration is unchanged.
build_locked() {
    export PKG_CONFIG_LIBDIR="${F180_PREFIX}/lib/pkgconfig:${F180_PREFIX}/share/pkgconfig"
    export PKG_CONFIG_PATH=""
    unset PKG_CONFIG_SYSROOT_DIR
    local fp args=()
    mapfile -t args < <(occt_cmake_args)
    fp="$(occt_cmake_args | sha256sum | cut -c1-64)"
    if [ ! -f "${BUILD_DIR}/build.ninja" ] || [ "$(cat "${BUILD_DIR}/.f180-config" 2>/dev/null)" != "${fp}" ]; then
        rm -rf "${BUILD_DIR}"
        f180_log "occt: configure (log: ${LOG_DIR}/configure.log)"
        cmake -S "${SRC_DIR}" -B "${BUILD_DIR}" "${args[@]}" > "${LOG_DIR}/configure.log" 2>&1 \
            || { tail -40 "${LOG_DIR}/configure.log"; f180_log "occt: configure failed"; return 1; }
        echo "${fp}" > "${BUILD_DIR}/.f180-config"
    fi
    local n
    n="$(grep -o '^build lin64/clang/lib/lib[A-Za-z0-9]*\.so' "${BUILD_DIR}/build.ninja" | sort -u | wc -l)"
    [ "${n}" = "${#TOOLKITS[@]}" ] || { f180_log "occt: CMake plans ${n} libraries, expected ${#TOOLKITS[@]}"; return 1; }

    # -k 0: keep compiling past a failure, so one run shows every error (printed from this run only).
    local start
    touch "${LOG_DIR}/build.log"
    start="$(($(wc -l < "${LOG_DIR}/build.log") + 1))"
    f180_log "occt: compile ${n} toolkits (-j${OCCT_JOBS}; log: ${LOG_DIR}/build.log)"
    cmake --build "${BUILD_DIR}" -j "${OCCT_JOBS}" -- -k 0 >> "${LOG_DIR}/build.log" 2>&1 \
        || { tail -n "+${start}" "${LOG_DIR}/build.log" | grep -E '^FAILED:|error:' | cut -c1-300 | head -40
             f180_log "occt: compile failed"; return 1; }

    # Remove an earlier OCCT install first (these paths hold nothing else), then install.
    f180_log "occt: install into ${F180_PREFIX}"
    rm -rf "${OCC_INC}" "${OCC_CMAKE}" "${F180_PREFIX}/share/opencascade"
    rm -f "${F180_PREFIX}"/lib/libTK*.so
    cmake --install "${BUILD_DIR}" > "${LOG_DIR}/install.log" 2>&1 \
        || { tail -40 "${LOG_DIR}/install.log"; f180_log "occt: install failed"; return 1; }
}

# ---------------------------------------------------------------------------------------------
# After install: drop build-machine scripts and unused resources, strip, clean the CMake files.
post_install() {
    local manifest="${BUILD_ROOT}/install_manifest.txt" f
    cp -f "${BUILD_DIR}/install_manifest.txt" "${manifest}"
    # env.sh, custom.sh, custom_clang_64.sh: shell scripts for the build machine (host paths).
    while IFS= read -r f; do
        case "${f}" in "${F180_PREFIX}/bin/"*.sh) rm -f "${f}" ;; esac
    done < "${manifest}"
    rmdir "${F180_PREFIX}/bin" 2>/dev/null || true
    # Resources of parts not built (Draw, OpenGL shaders and textures, OpenVR).
    for f in DrawResources Shaders Textures XRResources; do
        rm -rf "${F180_PREFIX}/share/opencascade/resources/${f}"
    done
    for f in "${TOOLKITS[@]}"; do
        "${F180_LLVM}/bin/llvm-strip" --strip-unneeded "${F180_PREFIX}/lib/lib${f}.so"
    done
    # The recorded compiler flags carry the -ffile-prefix-map options (build-machine paths): drop
    # them; nothing that reads these files needs them.
    for f in "${OCC_CMAKE}"/OpenCASCADEConfig.cmake "${OCC_CMAKE}"/OpenCASCADECompileDefinitionsAndFlags-*.cmake; do
        sed -i -E 's/ ?-ffile-prefix-map=[^ "]*//g' "${f}"
    done
    # The exported targets name FreeType by its absolute path (TKService, TKV3d). FreeType is in the
    # same prefix, so write it relative to the targets' own ${_IMPORT_PREFIX}: the prefix can move.
    for f in "${OCC_CMAKE}"/OpenCASCADE*Targets*.cmake; do
        sed -i "s|${F180_PREFIX}/lib/|\${_IMPORT_PREFIX}/lib/|g" "${f}"
    done
}

# ---------------------------------------------------------------------------------------------
# Checks: every toolkit installed, aarch64 Android (API 29, r26b), NEEDED, SONAME, no RUNPATH,
# stripped, no build-machine paths; then link tests with the NDK and through CMake.
check_install() {
    local readelf="${F180_LLVM}/bin/llvm-readelf" bad=0 tk lib dyn n missing=() extra
    local allowed=" libc.so libm.so libdl.so liblog.so libandroid.so libz.so libc++_shared.so libfreetype.so "
    for tk in "${TOOLKITS[@]}"; do allowed+="lib${tk}.so "; done

    for tk in "${TOOLKITS[@]}"; do
        [ -f "${F180_PREFIX}/lib/lib${tk}.so" ] || missing+=("${tk}")
    done
    if [ "${#missing[@]}" -gt 0 ]; then f180_log "occt: missing toolkits: ${missing[*]}"; return 1; fi
    extra="$(cd "${F180_PREFIX}/lib" && for f in libTK*.so; do
        [[ " ${TOOLKITS[*]} " == *" $(basename "${f}" .so | cut -c4-) "* ]] || echo "${f}"; done)"
    [ -z "${extra}" ] || { f180_log "occt: toolkits installed that FreeCAD does not need: ${extra}"; bad=1; }

    f180_log "occt: checking ${#TOOLKITS[@]} toolkits in ${F180_PREFIX}/lib"
    local info notes sections
    for tk in "${TOOLKITS[@]}"; do
        lib="${F180_PREFIX}/lib/lib${tk}.so"
        # Tool output is read into variables first (no `cmd | grep -q` under pipefail: an early
        # grep exit could turn a pass into a failure, or hide a hit).
        info="$(file -L "${lib}")"
        grep -q "ELF 64-bit LSB shared object, ARM aarch64" <<<"${info}" \
            || { f180_log "occt: ${lib} is not an aarch64 shared library"; bad=1; continue; }
        dyn="$("${readelf}" -d "${lib}")"
        for n in $(awk '/NEEDED/ {gsub(/[\[\]]/, "", $NF); print $NF}' <<<"${dyn}"); do
            [[ "${allowed}" == *" ${n} "* ]] || { f180_log "occt: lib${tk}.so needs ${n}"; bad=1; }
        done
        grep -q "SONAME.*\[lib${tk}\.so\]" <<<"${dyn}" || { f180_log "occt: lib${tk}.so: wrong SONAME"; bad=1; }
        if grep -Eq 'RUNPATH|RPATH' <<<"${dyn}"; then f180_log "occt: lib${tk}.so has RUNPATH/RPATH"; bad=1; fi
        # .note.android.ident: API level 29 (0x1d), NDK r26b.
        notes="$("${readelf}" -n "${lib}")"
        grep -q 'description data: 1d 00 00 00 72 32 36 62' <<<"${notes}" \
            || { f180_log "occt: lib${tk}.so is not marked Android API 29 / NDK r26b"; bad=1; }
        sections="$("${readelf}" -S "${lib}")"
        if grep -Eq ' \.symtab | \.debug_' <<<"${sections}"; then
            f180_log "occt: lib${tk}.so is not stripped"; bad=1
        fi
        if grep -a -q -e "${F180_REPO}" -e "/home/" -e "/usr/lib" "${lib}"; then
            f180_log "occt: build-machine path inside lib${tk}.so"; bad=1
        fi
    done
    if grep -rl -e "${F180_REPO}" -e "${ANDROID_NDK_HOME}" "${OCC_CMAKE}" "${OCC_INC}"; then
        f180_log "occt: build-machine path in the files above"; bad=1
    fi
    [ "${bad}" = 0 ] || return 1
    f180_log "occt: NEEDED of all toolkits (union):"
    for tk in "${TOOLKITS[@]}"; do "${readelf}" -d "${F180_PREFIX}/lib/lib${tk}.so"; done \
        | awk '/NEEDED/ {gsub(/[\[\]]/, "", $NF); print $NF}' | grep -v '^libTK' | sort | uniq -c \
        | awk '{printf "    %-20s in %2d toolkits\n", $2, $1}'

    # Link test 1: NDK clang++, installed headers and libraries: a box fused with a cylinder,
    # meshed, written to STEP and glTF through an XDE document (TKDESTEP, TKXCAF -> TKV3d/TKService,
    # TKDEGLTF/RapidJSON).
    local t="${BUILD_ROOT}/linktest"
    rm -rf "${t}"; mkdir -p "${t}"
    cat > "${t}/occtlink.cpp" <<'EOF'
#include <BRepAlgoAPI_Fuse.hxx>
#include <BRepMesh_IncrementalMesh.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <BRepPrimAPI_MakeCylinder.hxx>
#include <GProp_GProps.hxx>
#include <BRepGProp.hxx>
#include <Message_ProgressRange.hxx>
#include <RWGltf_CafWriter.hxx>
#include <STEPControl_Writer.hxx>
#include <Standard_Version.hxx>
#include <TColStd_IndexedDataMapOfStringString.hxx>
#include <TDocStd_Document.hxx>
#include <XCAFApp_Application.hxx>
#include <XCAFDoc_DocumentTool.hxx>
#include <XCAFDoc_ShapeTool.hxx>
#include <cstdio>
int main()
{
    TopoDS_Shape box = BRepPrimAPI_MakeBox(10.0, 20.0, 30.0).Shape();
    TopoDS_Shape cyl = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(5, 10, 30), gp::DZ()), 3.0, 10.0).Shape();
    BRepAlgoAPI_Fuse fuse(box, cyl);
    if (!fuse.IsDone()) return 1;
    GProp_GProps props;
    BRepGProp::VolumeProperties(fuse.Shape(), props);
    std::printf("OCCT %s volume %.3f\n", OCC_VERSION_COMPLETE, props.Mass());
    BRepMesh_IncrementalMesh mesh(fuse.Shape(), 0.1);
    STEPControl_Writer step;
    step.Transfer(fuse.Shape(), STEPControl_AsIs);
    Handle(TDocStd_Document) doc;
    XCAFApp_Application::GetApplication()->NewDocument("MDTV-XCAF", doc);
    XCAFDoc_DocumentTool::ShapeTool(doc->Main())->AddShape(fuse.Shape());
    RWGltf_CafWriter gltf("f180.glb", true);
    TColStd_IndexedDataMapOfStringString info;
    return gltf.Perform(doc, info, Message_ProgressRange()) ? 0 : 2;
}
EOF
    local libs=() tk2
    for tk2 in TKernel TKMath TKG2d TKG3d TKGeomBase TKBRep TKTopAlgo TKPrim TKBO TKMesh TKXSBase \
               TKDESTEP TKCDF TKLCAF TKCAF TKXCAF TKDEGLTF TKRWMesh TKDE; do
        libs+=("-l${tk2}")
    done
    "${CXX_ANDROID}" -std=c++17 -O2 -I"${OCC_INC}" "${t}/occtlink.cpp" \
        -nostdlib++ -L"${F180_PREFIX}/lib" -Wl,-rpath-link,"${F180_PREFIX}/lib" "${libs[@]}" -lc++_shared \
        -Wl,--no-undefined -o "${t}/occtlink"
    f180_log "occt: link test program ${t}/occtlink"
    f180_check_elf "${t}/occtlink" | sed 's/^/  /'

    # Link test 2: through CMake the way FreeCAD finds OCCT (its own cMake/FindOCC.cmake with
    # OpenCASCADE's config, OCCT_CMAKE_FALLBACK OFF): every library it names must be an imported
    # target of this install.
    mkdir -p "${t}/cmake"
    cp "${t}/occtlink.cpp" "${t}/cmake/occtlink.cpp"
    cat > "${t}/cmake/CMakeLists.txt" <<'EOF'
cmake_minimum_required(VERSION 3.16)
project(f180_occt_linktest CXX)
list(APPEND CMAKE_MODULE_PATH "${FREECAD_CMAKE_DIR}")
set(OCCT_CMAKE_FALLBACK OFF)
find_package(OCC REQUIRED)
message(STATUS "F180 OpenCASCADE_DIR=${OpenCASCADE_DIR}")
message(STATUS "F180 OCC_INCLUDE_DIR=${OCC_INCLUDE_DIR}")
message(STATUS "F180 OCC_LIBRARY_DIR=${OCC_LIBRARY_DIR}")
message(STATUS "F180 OCC_VERSION_STRING=${OCC_VERSION_STRING}")
message(STATUS "F180 OCC_LIBRARIES ${OCC_LIBRARIES}")
message(STATUS "F180 OCC_OCAF_LIBRARIES ${OCC_OCAF_LIBRARIES}")
foreach(lib ${OCC_LIBRARIES} ${OCC_OCAF_LIBRARIES})
  if(NOT TARGET ${lib})
    message(FATAL_ERROR "F180 ${lib} is not an imported target")
  endif()
  get_target_property(loc ${lib} IMPORTED_LOCATION_RELEASE)
  message(STATUS "F180 ${lib}=${loc}")
endforeach()
add_executable(occtlink occtlink.cpp)
target_include_directories(occtlink PRIVATE ${OCC_INCLUDE_DIR})
target_link_libraries(occtlink PRIVATE ${OCC_LIBRARIES} ${OCC_OCAF_LIBRARIES})
EOF
    local out
    out="$(cmake -S "${t}/cmake" -B "${t}/cmake/build" "${F180_CMAKE_ARGS[@]}" \
            -DFREECAD_CMAKE_DIR="${F180_REPO}/cMake" -DCMAKE_EXE_LINKER_FLAGS="-Wl,--as-needed" 2>&1)" \
        || { echo "${out}"; f180_log "occt: CMake test failed to configure"; return 1; }
    sed -n 's/^-- F180 \(OCC_\|OpenCASCADE_DIR\)/    \1/p' <<<"${out}"
    if ! awk -v p="${F180_PREFIX}/" 'index($0, "-- F180 ") == 1 {
            v = substr($0, index($0, "=") + 1)
            if (index($0, "=") && substr(v, 1, 1) == "/" && index(v, p) != 1) bad = 1 }
          END { exit bad }' <<<"${out}"; then
        f180_log "occt: CMake test found OCCT outside the prefix"; return 1
    fi
    out="$(cmake --build "${t}/cmake/build" -j 2 2>&1)" \
        || { echo "${out}" | tail -40; f180_log "occt: CMake test failed to build"; return 1; }
    grep -q 'NEEDED.*\[libTKBO\.so\]' <<<"$("${readelf}" -d "${t}/cmake/build/occtlink")" \
        || { f180_log "occt: CMake test does not need libTKBO.so"; return 1; }
    f180_log "occt: link tests passed (NDK clang++; CMake through FreeCAD's FindOCC.cmake)"
}

# ---------------------------------------------------------------------------------------------
# Optional (F180_QEMU_TEST=1): RUN the Quest build. occt_numbers.cpp (booleans, fillet, chamfer,
# shell, loft, B-spline fit, sweep, revolve, section, meshing) is compiled with the NDK against the
# installed headers and libraries and run under qemu-aarch64 on Android 10's bionic (linker64, libc,
# libm, liblog: the runtime deps/python/build.sh unpacks from Google's arm64 emulator image with
# F180_QEMU_TEST=1; read here, never written). Its numbers are compared with occt_numbers.desktop
# (the same program against the desktop's conda-forge OCCT): integers must be equal, the rest within
# 1e-9 relative (golden models allow 1e-6 mm: Fission180Tests/golden/checks.py:53). Measured
# 2026-12-14: 22 of 51 numbers bit-identical, largest difference 3.5e-14 relative (clang fuses
# multiply-adds on aarch64 and bionic's libm is not glibc's; neither moves a result near 1e-9).
qemu_numbers() {
    local root="${F180_BUILD}/python/qemu-root" t="${BUILD_ROOT}/numtest" libs=() tk out
    if ! command -v qemu-aarch64 >/dev/null || [ ! -f "${root}/.ready" ]; then
        f180_log "occt: qemu run skipped (needs qemu-aarch64 and ${root}: F180_QEMU_TEST=1 deps/python/build.sh)"
        return 0
    fi
    rm -rf "${t}"; mkdir -p "${t}/lib"
    cp "${F180_LLVM}/sysroot/usr/lib/${F180_TRIPLE}/libc++_shared.so" "${t}/lib/"
    for tk in TKernel TKMath TKG2d TKG3d TKGeomBase TKGeomAlgo TKBRep TKTopAlgo TKPrim TKBO TKBool \
              TKFillet TKOffset TKShHealing TKMesh; do
        libs+=("-l${tk}")
    done
    "${CXX_ANDROID}" -std=c++17 -O2 -I"${OCC_INC}" "${HERE}/occt_numbers.cpp" -nostdlib++ \
        -L"${F180_PREFIX}/lib" -Wl,-rpath-link,"${F180_PREFIX}/lib" "${libs[@]}" -lc++_shared \
        -Wl,--no-undefined -o "${t}/occt_numbers"
    f180_log "occt: running ${t}/occt_numbers under qemu-aarch64 on Android 10's bionic"
    # The loader's warnings about libc++_shared.so's AArch64 tag (unknown to Android 10) go to
    # stdout too: only the result lines are kept.
    out="$(LD_LIBRARY_PATH="${F180_PREFIX}/lib:${t}/lib" timeout 900 qemu-aarch64 -L "${root}" \
            "${t}/occt_numbers" 2>"${t}/stderr.txt")" \
        || { tail -20 "${t}/stderr.txt"; f180_log "occt: the Quest build did not run"; return 1; }
    grep -E '^[a-z+]+ +(volume|poles|length|triangles) ' <<<"${out}" > "${t}/quest.txt" || true
    python3 -I - "${HERE}/occt_numbers.desktop" "${t}/quest.txt" <<'EOF'
import sys
def rows(path):
    return [l.split() for l in open(path) if l.strip() and not l.startswith("#")]
want, got = rows(sys.argv[1]), rows(sys.argv[2])
bad, same, n, worst = 0, 0, 0, (0.0, "")
if len(want) != len(got):
    print(f"[Fission 180] occt: {len(got)} result lines, expected {len(want)}"); sys.exit(1)
for w, g in zip(want, got):
    if len(w) != len(g) or w[0] != g[0]:
        print(f"[Fission 180] occt: line differs: {' '.join(g)}"); bad = 1; continue
    for i, (a, b) in enumerate(zip(w, g)):
        try:
            x, y = float(a), float(b)
        except ValueError:                      # a word ("volume"): must be the same word
            if a != b:
                print(f"[Fission 180] occt: {w[0]} field {i}: {b}, expected {a}"); bad = 1
            continue
        n += 1
        if a == b:
            same += 1
            continue
        r = abs(x - y) / max(abs(x), 1.0)
        if r > worst[0]:
            worst = (r, f"{w[0]} field {i}")
        integers = a.lstrip("-").isdigit() and b.lstrip("-").isdigit()   # counts: exact
        if integers or r > 1e-9:
            print(f"[Fission 180] occt: {w[0]} field {i}: {b}, desktop {a}"); bad = 1
print(f"[Fission 180] occt: Quest vs desktop: {n} numbers, {same} bit-identical, "
      f"largest relative difference {worst[0]:.1e} {worst[1]}")
sys.exit(bad)
EOF
}

report_sizes() {
    local tk total=0 s
    f180_log "occt: sizes (installed, stripped)"
    for tk in "${TOOLKITS[@]}"; do
        s="$(stat -c %s "${F180_PREFIX}/lib/lib${tk}.so")"
        total=$((total + s))
        printf '    %-22s %10s bytes\n' "lib${tk}.so" "${s}"
    done
    printf '    %-22s %10s bytes\n' "all ${#TOOLKITS[@]} toolkits" "${total}"
    printf '    %-22s %10s bytes (%s files)\n' "headers" "$(du -sb "${OCC_INC}" | cut -f1)" "$(find "${OCC_INC}" -type f | wc -l)"
    printf '    %-22s %10s bytes\n' "resources" "$(du -sb "${F180_PREFIX}/share/opencascade" | cut -f1)"
}

# ---------------------------------------------------------------------------------------------
if [ "${1:-}" = "__locked" ]; then
    build_locked
    exit 0
fi

if [ "${1:-}" = "--check" ]; then
    is_installed || { f180_log "occt ${OCCT_VERSION}: not installed (or the stamp does not match this script)"; exit 1; }
    check_install
    [ "${F180_QEMU_TEST:-0}" != 1 ] || qemu_numbers
    report_sizes
    exit 0
fi

if [ "${FORCE:-0}" != "1" ] && is_installed; then
    f180_log "occt ${OCCT_VERSION}: already installed in ${F180_PREFIX} (--check verifies it; FORCE=1 rebuilds)"
    exit 0
fi
if [ ! -f "${F180_PREFIX}/lib/libfreetype.so" ]; then
    f180_log "occt: needs FreeType in the prefix first: tools/fission180/android/deps/freetype/build.sh"
    exit 1
fi

f180_log "occt ${OCCT_VERSION}: building ${#TOOLKITS[@]} toolkits for ${F180_ABI}, API ${F180_API}"
rm -f "${STAMP}"
if [ "${FORCE:-0}" = "1" ]; then rm -rf "${BUILD_DIR}"; : > "${LOG_DIR}/build.log"; fi
prepare_sources
f180_log "occt: waiting for the build lock (${F180_ANDROID}/build.lock)"
f180_locked bash "${HERE}/build.sh" __locked
post_install
check_install
[ "${F180_QEMU_TEST:-0}" != 1 ] || qemu_numbers
report_sizes
stamp_text > "${STAMP}"
f180_log "occt ${OCCT_VERSION}: done"
