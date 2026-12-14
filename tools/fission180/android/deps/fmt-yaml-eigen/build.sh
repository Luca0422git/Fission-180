#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: builds fmt 12.0.0 (shared libfmt.so), yaml-cpp 0.8.0 (shared
# libyaml-cpp.so) and installs Eigen 3.4.0 (headers only) for Android arm64-v8a into
# .fission180-cache/android/prefix/arm64-v8a.
# Why: FreeCAD 1.1 cannot be configured without them (CMakeLists.txt: SetupLibFmt, SetupYamlCpp,
# SetupEigen). fmt formats every Console message (src/Base/Console.h includes <fmt/printf.h>);
# yaml-cpp reads the material cards (src/Mod/Material/App) and the style parameters
# (src/Gui/StyleParameters/ParameterManager.cpp); Eigen is the linear algebra of the sketch
# solver (Sketcher/App/planegcs), Mesh, MeshPart, Points, Robot and the NaviCube.
#
# Versions: what pixi.lock builds FreeCAD 1.1.4 / Fission with today: conda-forge
# fmt-12.0.0-h2b0788b_0, yaml-cpp-0.8.0-h3f2d84a_0, eigen-3.4.0-h171cf75_1. Same sources: the
# recipes inside those packages name the GitHub/GitLab tarballs and their sha256. GitHub archive
# downloads are refused in this sandbox, so fmt and yaml-cpp come from the same git tags, pinned by
# commit; `git archive <commit> | gzip -n` gives byte for byte the tarball conda-forge built from
# (same sha256), and the tar stream's own sha256 is pinned here too.
#
# Shared or static (measured 2026-12-14 with NDK r26b, same flags; loadable bytes = text+data+bss):
#   - fmt: shared. In the desktop build 44 FreeCAD libraries import fmt symbols (every module that
#     logs through Base/Console.h). Static, each would carry its own copy of fmt's compiled part:
#     +18.6 KB per library for a Console.h-style user (fmt::sprintf + fmt::format), about 817 KB
#     for 44, against 139 KB for one libfmt.so. One copy also means one fmt::format_error type,
#     which Console.h catches by type (libc++ on Android compares type_info by address).
#   - yaml-cpp: shared. Exactly two libraries use it (Materials and FreeCADGui import 23 and 21
#     yaml-cpp symbols in the desktop build) and both need the parser, the node code and the
#     emitter (YAML::Load, YAML::Dump / operator<<). Static copies measured in a Gui-like and a
#     Materials-like test library: 177 KB + 167 KB = 344 KB, against 283 KB for libyaml-cpp.so
#     once; and when both run, two copies of the parser are in memory instead of one. Both also
#     catch yaml-cpp exceptions by type, which needs one type_info per class across libraries.
#     What shared costs: one more library to load (545 relocations, 249 exported symbols: hidden
#     visibility keeps only YAML_CPP_API; conda-forge's desktop build exports 577).
#   - Eigen: headers only (nothing to link).
# Configuration, and why it is safe:
#   - Release, -O2 (the NDK toolchain's -O3 is overridden), -ffunction-sections -fdata-sections
#     and --gc-sections (the NDK toolchain adds them for Release), hidden visibility except the
#     public API (fmt's own default; YAML_CPP_API for yaml-cpp), unversioned SONAMEs (CMake on
#     Android; an APK carries only lib*.so);
#   - installed shared libraries stripped (--strip-unneeded); unstripped copies, with debug info
#     for symbolising a crash on the headset, stay in build/fmt-yaml-eigen/unstripped;
#   - fmt: FMT_OS=OFF drops src/os.cc (about 4 KB: fmt::file, buffered_file, output_file of
#     <fmt/os.h>). FreeCAD includes only <fmt/format.h>, <fmt/printf.h> and <fmt/ranges.h>, and
#     no library of the desktop build imports an os.cc symbol. A future user of <fmt/os.h> gets a
#     link error, not a silent fault. No docs, tests, fuzzers or C++20 module;
#   - yaml-cpp: YAML_CPP_BUILD_CONTRIB=OFF drops the graph builder (YAML::BuildGraphOfNextDocument,
#     nothing in FreeCAD or Fission uses it); no tools, no tests, no clang-format target;
#   - Eigen: no tests, no docs (they look for host programs), no BLAS/LAPACK (never built: the
#     Fortran check is skipped), no entry in the build machine's CMake package registry.
#     The unsupported/ headers are installed as Eigen installs them: headers cost nothing in the
#     APK, only what FreeCAD includes is compiled;
#   - .pc files rewritten relative to their own folder (${pcfiledir}): no build-machine paths.
#   - Not used: lld --icf=safe (measured: no byte saved; the NDK's objects carry no address-
#     significance tables) and --icf=all (would fold 18 small sections of yaml-cpp, not worth
#     breaking function-pointer equality).
#
# Usage: tools/fission180/android/deps/fmt-yaml-eigen/build.sh   (FORCE=1 rebuilds; JOBS=n, default 2)

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../common.sh
source "${HERE}/../common.sh"

NAME="fmt-yaml-eigen"

FMT_VERSION="12.0.0"
FMT_GIT="https://github.com/fmtlib/fmt"
FMT_COMMIT="e424e3f2e607da02742f73db84873b8084fc714c"                         # tag 12.0.0
FMT_TAR_SHA256="3a9d4d827d84271f792b425a2a2236b099f1f6153ce7d755d967e917543d69b5"  # git archive --format=tar --prefix=fmt-12.0.0/
FMT_CONDA_TGZ_SHA256="aa3e8fbb6a0066c03454434add1f1fc23299e85758ceec0d7d2d974431481e40" # conda-forge's source (fmt/archive/12.0.0.tar.gz)

YAML_VERSION="0.8.0"
YAML_GIT="https://github.com/jbeder/yaml-cpp"
YAML_COMMIT="f7320141120f720aecc4c32be25586e7da9eb978"                        # tag 0.8.0
YAML_TAR_SHA256="ea5e502d25bc27bc759841289e084d70efe7f8b670ce49116e921be1d228ae77" # git archive --format=tar --prefix=yaml-cpp-0.8.0/
YAML_CONDA_TGZ_SHA256="fbe74bbdcee21d656715688706da3c8becfd946d92cd44705cc6098bb23b3a16" # conda-forge's source (yaml-cpp/archive/refs/tags/0.8.0.tar.gz)

EIGEN_VERSION="3.4.0"
EIGEN_URL="https://gitlab.com/libeigen/eigen/-/archive/${EIGEN_VERSION}/eigen-${EIGEN_VERSION}.tar.gz"
EIGEN_SHA256="8586084f71f9bde545ee7fa6d00288b264a2b7ac3607b974e54d13e7162c1c72"   # same as conda-forge's recipe

SRC_ROOT="${F180_SRC}/${NAME}"
BUILD_ROOT="${F180_BUILD}/${NAME}"
FMT_SRC="${SRC_ROOT}/fmt-${FMT_VERSION}"
YAML_SRC="${SRC_ROOT}/yaml-cpp-${YAML_VERSION}"
EIGEN_SRC="${SRC_ROOT}/eigen-${EIGEN_VERSION}"
FMT_LIB="${F180_PREFIX}/lib/libfmt.so"
YAML_LIB="${F180_PREFIX}/lib/libyaml-cpp.so"
EIGEN_INC="${F180_PREFIX}/include/eigen3"
READELF="${F180_LLVM}/bin/llvm-readelf"
NM="${F180_LLVM}/bin/llvm-nm"
STRIP="${F180_LLVM}/bin/llvm-strip"

# Release flags: the NDK toolchain puts "-O3 -DNDEBUG" first; ours come after and win (-O2).
RELEASE_FLAGS=(-DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG" -DCMAKE_C_FLAGS_RELEASE="-O2 -DNDEBUG")

# What a stamp records: a new version, script or common.sh means a rebuild of that part.
stamp_text() {
    case "$1" in
        fmt) echo "fmt ${FMT_VERSION} ${FMT_COMMIT}" ;;
        yaml-cpp) echo "yaml-cpp ${YAML_VERSION} ${YAML_COMMIT}" ;;
        eigen) echo "eigen ${EIGEN_VERSION} ${EIGEN_SHA256}" ;;
    esac
    sha256sum "${HERE}/build.sh" "${HERE}/../common.sh" | cut -d' ' -f1
}

is_installed() {
    local stamp="${BUILD_ROOT}/$1.stamp"
    [ -f "${stamp}" ] && [ "$(cat "${stamp}")" = "$(stamp_text "$1")" ] || return 1
    case "$1" in
        fmt) [ -f "${FMT_LIB}" ] && [ -f "${F180_PREFIX}/include/fmt/format.h" ] \
                && [ -f "${F180_PREFIX}/lib/cmake/fmt/fmt-config.cmake" ] ;;
        yaml-cpp) [ -f "${YAML_LIB}" ] && [ -f "${F180_PREFIX}/include/yaml-cpp/yaml.h" ] \
                && [ -f "${F180_PREFIX}/lib/cmake/yaml-cpp/yaml-cpp-config.cmake" ] ;;
        eigen) [ -f "${EIGEN_INC}/signature_of_eigen3_matrix_library" ] \
                && [ -f "${F180_PREFIX}/share/eigen3/cmake/Eigen3Config.cmake" ] ;;
    esac
}

# ---------------------------------------------------------------------------------------------
# Sources. fetch_git_tag NAME URL TAG COMMIT TAR_SHA256 DIRNAME CONDA_TGZ_SHA256: fetch one tag
# into a bare repository of its own (never the Fission repository), check the commit, export the
# tree as a tar stream, check its sha256, extract it into a new folder. For the record it also
# says whether `gzip -n` of that stream is conda-forge's source tarball (gzip output can differ
# between gzip versions, so that one only informs).
fetch_git_tag() {
    local name="$1" url="$2" tag="$3" commit="$4" tar_sha="$5" dir="$6" conda_sha="$7"
    local bare="${SRC_ROOT}/${name}.git" tarfile="${SRC_ROOT}/${dir}.tar" got i
    if [ ! -d "${bare}" ]; then
        git init -q --bare "${bare}"
    fi
    if ! git --git-dir="${bare}" rev-parse -q --verify "refs/tags/${tag}^{commit}" >/dev/null; then
        for i in 1 2 3; do
            git --git-dir="${bare}" fetch -q --no-tags --depth 1 "${url}" "+refs/tags/${tag}:refs/tags/${tag}" && break
            sleep $((i * 4))
        done
    fi
    got="$(git --git-dir="${bare}" rev-parse "refs/tags/${tag}^{commit}")" \
        || { f180_log "${name}: could not fetch tag ${tag} from ${url}"; return 1; }
    [ "${got}" = "${commit}" ] || { f180_log "${name}: tag ${tag} is commit ${got}, expected ${commit}"; return 1; }
    git --git-dir="${bare}" archive --format=tar --prefix="${dir}/" "${commit}" > "${tarfile}"
    got="$(sha256sum "${tarfile}" | cut -d' ' -f1)"
    [ "${got}" = "${tar_sha}" ] || { f180_log "${name}: sha256 of the exported tree is ${got}, expected ${tar_sha}"; return 1; }
    got="$(gzip -n -c "${tarfile}" | sha256sum | cut -d' ' -f1)"
    if [ "${got}" = "${conda_sha}" ]; then
        f180_log "${name}: commit ${commit}; gzip -n of the tree = conda-forge's source tarball (sha256 ${conda_sha})"
    else
        f180_log "${name}: commit ${commit}; gzip -n of the tree differs from conda-forge's tarball here (gzip version?)"
    fi
    extract_new "${tarfile}" "${dir}"
    rm -f "${tarfile}"
}

# extract_new ARCHIVE DIRNAME: extract into a new, empty folder, then move the one tree into place.
extract_new() {
    local archive="$1" dir="$2"
    rm -rf "${SRC_ROOT:?}/${dir}" "${SRC_ROOT}/extract-${dir}"
    mkdir "${SRC_ROOT}/extract-${dir}"
    tar --no-same-owner -xf "${archive}" -C "${SRC_ROOT}/extract-${dir}"
    [ -d "${SRC_ROOT}/extract-${dir}/${dir}" ] || { f180_log "${dir}: unexpected archive layout"; return 1; }
    mv "${SRC_ROOT}/extract-${dir}/${dir}" "${SRC_ROOT}/${dir}"
    rmdir "${SRC_ROOT}/extract-${dir}"
}

prepare_sources() {
    mkdir -p "${SRC_ROOT}"
    local part
    for part in "$@"; do
        case "${part}" in
            fmt) fetch_git_tag fmt "${FMT_GIT}" "${FMT_VERSION}" "${FMT_COMMIT}" "${FMT_TAR_SHA256}" "fmt-${FMT_VERSION}" "${FMT_CONDA_TGZ_SHA256}" ;;
            yaml-cpp) fetch_git_tag yaml-cpp "${YAML_GIT}" "${YAML_VERSION}" "${YAML_COMMIT}" "${YAML_TAR_SHA256}" "yaml-cpp-${YAML_VERSION}" "${YAML_CONDA_TGZ_SHA256}" ;;
            eigen)
                f180_fetch "${EIGEN_URL}" "${SRC_ROOT}/eigen-${EIGEN_VERSION}.tar.gz" "${EIGEN_SHA256}"
                extract_new "${SRC_ROOT}/eigen-${EIGEN_VERSION}.tar.gz" "eigen-${EIGEN_VERSION}" ;;
        esac
        f180_log "${part}: sources ready in ${SRC_ROOT}"
    done
}

# ---------------------------------------------------------------------------------------------
# Configure, compile, install: runs under the shared build lock (one big build at a time).
# uninstall_previous PART: remove what this script installed last time (its install manifest),
# so a rebuild never leaves a stale header or file of an older version in the prefix.
uninstall_previous() {
    local manifest="${BUILD_ROOT}/$1.install_manifest.txt" f n=0
    [ -f "${manifest}" ] || return 0
    while IFS= read -r f; do
        case "${f}" in
            "${F180_PREFIX}"/*) if [ -f "${f}" ] || [ -L "${f}" ]; then rm -f "${f}"; n=$((n + 1)); fi ;;
        esac
    done < "${manifest}"
    rm -f "${manifest}"
    f180_log "$1: removed ${n} files of the previous install"
}

build_fmt() {
    local b="${BUILD_ROOT}/fmt"
    uninstall_previous fmt
    rm -rf "${b}"
    f180_log "fmt: configure"
    cmake -S "${FMT_SRC}" -B "${b}" "${F180_CMAKE_ARGS[@]}" "${RELEASE_FLAGS[@]}" \
        -DCMAKE_INSTALL_LIBDIR=lib \
        -DCMAKE_EXPORT_COMPILE_COMMANDS=ON \
        -DBUILD_SHARED_LIBS=ON \
        -DCMAKE_CXX_VISIBILITY_PRESET=hidden -DCMAKE_VISIBILITY_INLINES_HIDDEN=ON \
        -DFMT_DOC=OFF -DFMT_TEST=OFF -DFMT_FUZZ=OFF -DFMT_CUDA_TEST=OFF -DFMT_INSTALL=ON \
        -DFMT_OS=OFF -DFMT_MODULE=OFF
    f180_log "fmt: compile (-j${F180_JOBS})"
    cmake --build "${b}" -j "${F180_JOBS}"
    f180_log "fmt: install into ${F180_PREFIX}"
    cmake --install "${b}"
}

build_yaml() {
    local b="${BUILD_ROOT}/yaml-cpp"
    uninstall_previous yaml-cpp
    rm -rf "${b}"
    f180_log "yaml-cpp: configure"
    cmake -S "${YAML_SRC}" -B "${b}" "${F180_CMAKE_ARGS[@]}" "${RELEASE_FLAGS[@]}" \
        -DCMAKE_INSTALL_LIBDIR=lib \
        -DCMAKE_EXPORT_COMPILE_COMMANDS=ON \
        -DBUILD_SHARED_LIBS=ON -DYAML_BUILD_SHARED_LIBS=ON \
        -DCMAKE_CXX_VISIBILITY_PRESET=hidden -DCMAKE_VISIBILITY_INLINES_HIDDEN=ON \
        -DYAML_CPP_BUILD_CONTRIB=OFF -DYAML_CPP_BUILD_TOOLS=OFF -DYAML_CPP_BUILD_TESTS=OFF \
        -DBUILD_TESTING=OFF -DYAML_CPP_FORMAT_SOURCE=OFF -DYAML_CPP_INSTALL=ON
    f180_log "yaml-cpp: compile (-j${F180_JOBS})"
    cmake --build "${b}" -j "${F180_JOBS}"
    f180_log "yaml-cpp: install into ${F180_PREFIX}"
    cmake --install "${b}"
}

install_eigen() {
    local b="${BUILD_ROOT}/eigen"
    uninstall_previous eigen
    rm -rf "${b}"
    f180_log "eigen: configure (headers only)"
    cmake -S "${EIGEN_SRC}" -B "${b}" "${F180_CMAKE_ARGS[@]}" \
        -DBUILD_TESTING=OFF -DEIGEN_BUILD_DOC=OFF -DEIGEN_BUILD_PKGCONFIG=ON \
        -DEIGEN_BUILD_BTL=OFF -DEIGEN_LEAVE_TEST_IN_ALL_TARGET=OFF \
        -DCMAKE_Fortran_COMPILER=NOTFOUND \
        -DCMAKE_EXPORT_NO_PACKAGE_REGISTRY=ON
    f180_log "eigen: install headers into ${F180_PREFIX}"
    cmake --install "${b}"
}

build_locked() {
    # pkg-config must never see the build machine's own .pc files.
    export PKG_CONFIG_LIBDIR="${F180_PREFIX}/lib/pkgconfig:${F180_PREFIX}/share/pkgconfig"
    export PKG_CONFIG_PATH=""
    unset PKG_CONFIG_SYSROOT_DIR
    local part
    for part in "$@"; do
        case "${part}" in
            fmt) build_fmt ;;
            yaml-cpp) build_yaml ;;
            eigen) install_eigen ;;
        esac
    done
}

# ---------------------------------------------------------------------------------------------
# After install: strip (keeping the unstripped copy), relocatable .pc files.
# pc_relocate FILE: prefix becomes relative to the .pc file; absolute prefix paths become ${prefix}.
pc_relocate() {
    local pc="$1" up="$2"
    sed -i \
        -e "s|^prefix=.*|prefix=\${pcfiledir}/${up}|" \
        -e "s|=${F180_PREFIX}\$|=\${prefix}|" \
        -e "s|=${F180_PREFIX}/|=\${prefix}/|" \
        -e "s|-I${F180_PREFIX}/|-I\${prefix}/|g" -e "s|-L${F180_PREFIX}/|-L\${prefix}/|g" \
        "${pc}"
}

post_install() {
    local part
    mkdir -p "${BUILD_ROOT}/unstripped"
    for part in "$@"; do
        case "${part}" in
            fmt)
                cp -f "${BUILD_ROOT}/fmt/libfmt.so" "${BUILD_ROOT}/unstripped/libfmt.so"
                "${STRIP}" --strip-unneeded "${FMT_LIB}"
                cp -f "${BUILD_ROOT}/fmt/install_manifest.txt" "${BUILD_ROOT}/fmt.install_manifest.txt"
                pc_relocate "${F180_PREFIX}/lib/pkgconfig/fmt.pc" "../.." ;;
            yaml-cpp)
                cp -f "${BUILD_ROOT}/yaml-cpp/libyaml-cpp.so" "${BUILD_ROOT}/unstripped/libyaml-cpp.so"
                "${STRIP}" --strip-unneeded "${YAML_LIB}"
                cp -f "${BUILD_ROOT}/yaml-cpp/install_manifest.txt" "${BUILD_ROOT}/yaml-cpp.install_manifest.txt"
                pc_relocate "${F180_PREFIX}/lib/pkgconfig/yaml-cpp.pc" "../.." ;;
            eigen)
                cp -f "${BUILD_ROOT}/eigen/install_manifest.txt" "${BUILD_ROOT}/eigen.install_manifest.txt"
                pc_relocate "${F180_PREFIX}/share/pkgconfig/eigen3.pc" "../.." ;;
        esac
    done
}

# ---------------------------------------------------------------------------------------------
# Checks: architecture, NEEDED, RUNPATH, SONAME, exported API, host paths, compile flags, link tests.
check_lib() {
    local lib="$1" soname="$2" bad=0 n dyn
    f180_log "checking ${lib}"
    f180_check_elf "${lib}"
    # Read the dynamic section once (no `cmd | grep -q` under pipefail: an early exit could hide a hit).
    dyn="$("${READELF}" -d "${lib}")"
    local allowed=" libc.so libm.so libdl.so liblog.so libandroid.so libz.so libEGL.so libGLESv2.so libGLESv3.so libc++_shared.so "
    for n in $(awk '/NEEDED/ {gsub(/[\[\]]/, "", $NF); print $NF}' <<<"${dyn}"); do
        if [[ "${allowed}" != *" ${n} "* ]] && [ ! -f "${F180_PREFIX}/lib/${n}" ]; then
            f180_log "${soname}: NEEDED ${n} is neither an Android system library nor in the prefix"; bad=1
        fi
    done
    if grep -Eq 'RUNPATH|RPATH' <<<"${dyn}"; then
        f180_log "${soname}: has RUNPATH/RPATH: $(grep -E 'RUNPATH|RPATH' <<<"${dyn}")"; bad=1
    fi
    grep -q "SONAME.*\[${soname//./\\.}\]" <<<"${dyn}" || { f180_log "${soname}: SONAME is not ${soname}"; bad=1; }
    if grep -a -q -e "${F180_REPO}" -e "${ANDROID_NDK_HOME}" "${lib}"; then
        f180_log "${soname}: build-machine path inside ${lib}"; bad=1
    fi
    return "${bad}"
}

# The yaml-cpp symbols desktop FreeCAD 1.1 imports (nm -D --undefined-only of Materials.so and
# libFreeCADGui.so in the 1.1 AppImage, .fission180-cache/freecad/squashfs-root/usr/lib), without
# their std:: argument types (libstdc++ there, libc++ here). Hidden visibility must not hide any.
YAML_FREECAD_IMPORTS=(
    "YAML::Load(std::"                                   # Materials: istream; Gui: string
    "YAML::Dump"                                         # Gui
    "YAML::operator<<(std::"                             # Materials
    "YAML::detail::memory_holder::merge(YAML::detail::memory_holder&)"
    "YAML::detail::memory::create_node()"
    "YAML::detail::node_data::set_scalar(std::"
    "YAML::detail::node_data::mark_defined()"
    "YAML::detail::node_data::convert_to_map(std::"
    "YAML::detail::node_data::insert_map_pair(YAML::detail::node&, YAML::detail::node&)"
    "YAML::detail::node_data::begin()"
    "YAML::detail::node_data::end()"
    "YAML::detail::node_data::set_null()"
    "YAML::detail::node_data::size() const"
    "YAML::InvalidNode::~InvalidNode()"
    "YAML::BadSubscript::~BadSubscript()"
    "YAML::BadConversion::~BadConversion()"
    "typeinfo for YAML::InvalidNode"
    "typeinfo for YAML::BadSubscript"
    "typeinfo for YAML::BadConversion"
    "typeinfo for YAML::Exception"
    "vtable for YAML::InvalidNode"
    "vtable for YAML::BadSubscript"
    "vtable for YAML::RepresentationException"
    "vtable for YAML::Exception"
)

check_exports() {
    local exported s bad=0
    exported="$("${NM}" -D --defined-only -C "${YAML_LIB}")"
    for s in "${YAML_FREECAD_IMPORTS[@]}"; do
        grep -qF -- "${s}" <<<"${exported}" || { f180_log "yaml-cpp: does not export ${s}"; bad=1; }
    done
    [ "${bad}" = 0 ] && f180_log "yaml-cpp: exports all ${#YAML_FREECAD_IMPORTS[@]} symbols desktop FreeCAD imports"
    exported="$("${NM}" -D --defined-only -C "${FMT_LIB}")"
    # fmt::format_error's type_info: Base/Console.h catches the exception by this type.
    grep -qF "typeinfo for fmt::v12::format_error" <<<"${exported}" \
        || { f180_log "fmt: does not export typeinfo for fmt::v12::format_error"; bad=1; }
    return "${bad}"
}

check_flags() {
    # In every compile command of both libraries the last optimisation flag is -O2, and the
    # section and visibility flags are there; both libraries are linked with --gc-sections.
    local part cc bad=0
    for part in fmt yaml-cpp; do
        cc="${BUILD_ROOT}/${part}/compile_commands.json"
        [ -f "${cc}" ] || { f180_log "${part}: no ${cc} (FORCE=1 rebuilds)"; bad=1; continue; }
        if ! awk '/"command"/ { n++; last = ""
                     for (i = 1; i <= NF; i++) if ($i ~ /^-O[0-9sz]$/) last = $i
                     if (last != "-O2") wrong++
                     if ($0 !~ /-ffunction-sections/ || $0 !~ /-fdata-sections/ || $0 !~ /-fvisibility=hidden/) wrong++ }
                   END { exit (n == 0 || wrong > 0) }' "${cc}"; then
            f180_log "${part}: a compile command lacks -O2 (last), -ffunction-sections, -fdata-sections or -fvisibility=hidden"; bad=1
        fi
        grep -q -- '--gc-sections' "${BUILD_ROOT}/${part}/build.ninja" \
            || { f180_log "${part}: not linked with --gc-sections"; bad=1; }
    done
    [ "${bad}" = 0 ] && f180_log "compile flags: -O2, -ffunction-sections -fdata-sections, -fvisibility=hidden; linked with --gc-sections"
    return "${bad}"
}

check_host_paths() {
    local f bad=0
    for f in "${F180_PREFIX}"/lib/cmake/fmt/*.cmake "${F180_PREFIX}"/lib/cmake/yaml-cpp/*.cmake \
             "${F180_PREFIX}"/share/eigen3/cmake/*.cmake \
             "${F180_PREFIX}/lib/pkgconfig/fmt.pc" "${F180_PREFIX}/lib/pkgconfig/yaml-cpp.pc" \
             "${F180_PREFIX}/share/pkgconfig/eigen3.pc"; do
        if grep -q -e "${F180_REPO}" -e "${ANDROID_NDK_HOME}" "${f}"; then
            f180_log "build-machine path in ${f}"; bad=1
        fi
    done
    # pkg-config answers with paths inside the prefix only.
    local out
    out="$(PKG_CONFIG_LIBDIR="${F180_PREFIX}/lib/pkgconfig:${F180_PREFIX}/share/pkgconfig" PKG_CONFIG_PATH="" \
           pkg-config --cflags --libs fmt yaml-cpp eigen3)"
    f180_log "pkg-config fmt yaml-cpp eigen3: ${out}"
    local p
    for f in ${out}; do
        case "${f}" in
            -I*|-L*)
                p="$(realpath -m "${f:2}")"
                if [ "${p}" != "${F180_PREFIX}" ] && [[ "${p}" != "${F180_PREFIX}/"* ]]; then
                    f180_log "pkg-config points outside the prefix: ${f}"; bad=1
                fi ;;
        esac
    done
    if [ -e "${HOME}/.cmake/packages/Eigen3" ]; then
        f180_log "eigen: something wrote ${HOME}/.cmake/packages/Eigen3"; bad=1
    fi
    return "${bad}"
}

LINKTEST_CPP='
// What FreeCAD does with the three libraries.
#include <fmt/format.h>
#include <fmt/printf.h>
#include <fmt/ranges.h>
#include <yaml-cpp/yaml.h>
#include <Eigen/Core>
#include <Eigen/Dense>
#include <Eigen/QR>
#include <Eigen/Eigenvalues>
#include <Eigen/Geometry>
#include <Eigen/SparseCholesky>
#include <Eigen/IterativeLinearSolvers>
#include <cstdio>
#include <sstream>
#include <string>
#include <vector>

int main(int argc, char** argv) {
    (void)argv;
    // fmt: Base/Console.h (fmt::sprintf, catch fmt::format_error), App and Base (fmt::format).
    std::string s;
    try { s = fmt::sprintf("%s %d %.3f", "fission", 180, 3.14159); }
    catch (fmt::format_error& e) { s = e.what(); }
    s += fmt::format(" {} {:.2f} {} {}", argc, 2.5f, 1e-7, std::vector<int>{1, 2, 3});
    try { s += fmt::format(fmt::runtime("{:d}"), "x"); }
    catch (const fmt::format_error&) { s += " [format_error]"; }

    // yaml-cpp: Gui/StyleParameters (Load(string), Dump), Material/App (Load(istream),
    // operator<<, as<std::string>, catch BadConversion and Exception).
    YAML::Node root = YAML::Load("General:\n  UUID: 5dbb7be6\n  Name: Steel\nModels: {}\n");
    std::istringstream in("Density: [7900, kg/m^3]\nColor: {r: 0.5, g: 0.5}\n");
    YAML::Node card = YAML::Load(in);
    root["Card"] = card;
    std::string uuid = root["General"]["UUID"].as<std::string>();
    for (auto it = root.begin(); it != root.end(); ++it) uuid += it->first.as<std::string>();
    try { (void)root["General"]["Name"].as<int>(); }
    catch (const YAML::BadConversion&) { uuid += "!"; }
    try { (void)YAML::Load("[1, 2"); }
    catch (const YAML::Exception&) { uuid += "?"; }
    std::ostringstream out;
    out << root;
    std::string dumped = YAML::Dump(root);

    // Eigen: planegcs (dense QR, sparse Cholesky), Mesh/Points (symmetric eigenvalues),
    // NaviCube (Geometry).
    Eigen::MatrixXd A = Eigen::MatrixXd::Random(6, 6) + 6.0 * Eigen::MatrixXd::Identity(6, 6);
    Eigen::VectorXd b = Eigen::VectorXd::Ones(6);
    Eigen::VectorXd x = A.colPivHouseholderQr().solve(b);
    Eigen::Matrix3d C = (A.topLeftCorner<3, 3>() * A.topLeftCorner<3, 3>().transpose()).eval();
    Eigen::SelfAdjointEigenSolver<Eigen::Matrix3d> es(C);
    Eigen::SparseMatrix<double> S(4, 4);
    for (int i = 0; i < 4; ++i) S.insert(i, i) = 2.0 + i;
    S.makeCompressed();
    Eigen::SimplicialLDLT<Eigen::SparseMatrix<double>> ldlt(S);
    Eigen::VectorXd y = ldlt.solve(Eigen::VectorXd::Ones(4));
    Eigen::ConjugateGradient<Eigen::SparseMatrix<double>> cg(S);
    Eigen::VectorXd z = cg.solve(Eigen::VectorXd::Ones(4));
    Eigen::Quaterniond q(Eigen::AngleAxisd(0.5, Eigen::Vector3d::UnitZ()));

    std::printf("%s | %s | %zu %zu | %f %f %f %f %f\n", s.c_str(), uuid.c_str(),
                out.str().size(), dumped.size(), x.sum(), es.eigenvalues().sum(), y.sum(),
                z.sum(), q.w());
    return 0;
}
'

link_tests() {
    local t="${BUILD_ROOT}/linktest" dyn n
    rm -rf "${t}"; mkdir -p "${t}"
    printf '%s' "${LINKTEST_CPP}" > "${t}/linktest.cpp"

    # 1. NDK clang++ by hand, installed headers and libraries only.
    "${CXX_ANDROID}" -std=c++17 -O2 -I"${F180_PREFIX}/include" -I"${EIGEN_INC}" "${t}/linktest.cpp" \
        -L"${F180_PREFIX}/lib" -lyaml-cpp -lfmt -o "${t}/linktest"
    f180_log "link test program ${t}/linktest"
    f180_check_elf "${t}/linktest"
    dyn="$("${READELF}" -d "${t}/linktest")"
    for n in libfmt.so libyaml-cpp.so libc++_shared.so; do
        grep -q "NEEDED.*\[${n//./\\.}\]" <<<"${dyn}" || { f180_log "link test does not need ${n}"; return 1; }
    done
    if grep -Eq 'RUNPATH|RPATH' <<<"${dyn}"; then f180_log "link test has a RUNPATH"; return 1; fi
    f180_log "link test imports $("${NM}" -D --undefined-only -C "${t}/linktest" | grep -c ' YAML::\| for YAML::') yaml-cpp and $("${NM}" -D --undefined-only -C "${t}/linktest" | grep -c 'fmt::') fmt symbols"
    # 1b. The way Material/App compiles (add_definitions(-DYAML_CPP_STATIC_DEFINE) although
    # yaml-cpp is shared, as on the desktop), with hidden visibility in case FreeCAD gets it.
    "${CXX_ANDROID}" -std=c++17 -O2 -fvisibility=hidden -fvisibility-inlines-hidden -DYAML_CPP_STATIC_DEFINE \
        -I"${F180_PREFIX}/include" -I"${EIGEN_INC}" "${t}/linktest.cpp" \
        -L"${F180_PREFIX}/lib" -lyaml-cpp -lfmt -o "${t}/linktest-materials-flags"

    # 2. CMake. Mode "freecad": FreeCAD's own calls: find_package(fmt QUIET) as in
    # cMake/FreeCAD_Helpers/SetupLibFmt.cmake (its download fallback must not be needed), and the
    # SetupYamlCpp and SetupEigen macros themselves (cMake/FindEigen3.cmake). Mode "config": the
    # three installed CMake config files, with versions.
    mkdir -p "${t}/cmake"
    cp "${t}/linktest.cpp" "${t}/cmake/linktest.cpp"
    cat > "${t}/cmake/CMakeLists.txt" <<'EOF'
cmake_minimum_required(VERSION 3.16)
project(f180_fmt_yaml_eigen_linktest CXX)
set(CMAKE_CXX_STANDARD 17)
if(MODE STREQUAL "config")
  find_package(fmt 12.0.0 EXACT CONFIG REQUIRED)
  find_package(yaml-cpp 0.8.0 EXACT CONFIG REQUIRED)
  find_package(Eigen3 3.4.0 EXACT CONFIG REQUIRED)
  set(EIGEN_TARGET Eigen3::Eigen)
  message(STATUS "F180 Eigen3_DIR=${Eigen3_DIR}")
else()
  find_package(fmt QUIET)
  if(NOT fmt_FOUND OR NOT fmt_VERSION VERSION_EQUAL 12.0.0)
    message(FATAL_ERROR "fmt 12.0.0 not found the way FreeCAD looks for it")
  endif()
  include(FreeCAD_Helpers/SetupLibYaml)
  include(FreeCAD_Helpers/SetupEigen)
  SetupYamlCpp()
  SetupEigen()
  if(NOT EIGEN3_FOUND OR NOT EIGEN3_VERSION VERSION_EQUAL 3.4.0 OR NOT yaml-cpp_VERSION VERSION_EQUAL 0.8.0)
    message(FATAL_ERROR "Eigen 3.4.0 / yaml-cpp 0.8.0 not found the way FreeCAD looks for them")
  endif()
  set(EIGEN_TARGET "")
  include_directories(${EIGEN3_INCLUDE_DIR} ${YAML_CPP_INCLUDE_DIR})
  link_directories(${YAML_CPP_LIBRARY_DIR})
endif()
message(STATUS "F180 fmt_DIR=${fmt_DIR}")
message(STATUS "F180 fmt_VERSION=${fmt_VERSION}")
message(STATUS "F180 yaml-cpp_DIR=${yaml-cpp_DIR}")
message(STATUS "F180 yaml-cpp_VERSION=${yaml-cpp_VERSION}")
message(STATUS "F180 YAML_CPP_INCLUDE_DIR=${YAML_CPP_INCLUDE_DIR}")
message(STATUS "F180 YAML_CPP_LIBRARY_DIR=${YAML_CPP_LIBRARY_DIR}")
message(STATUS "F180 EIGEN3_INCLUDE_DIR=${EIGEN3_INCLUDE_DIR}")
message(STATUS "F180 EIGEN3_VERSION=${EIGEN3_VERSION}${EIGEN3_VERSION_STRING}")
add_executable(linktest linktest.cpp)
target_link_libraries(linktest PRIVATE fmt::fmt yaml-cpp::yaml-cpp ${EIGEN_TARGET})
EOF
    local mode out
    for mode in freecad config; do
        out="$(cmake -S "${t}/cmake" -B "${t}/cmake/build-${mode}" "${F180_CMAKE_ARGS[@]}" \
                -DCMAKE_MODULE_PATH="${F180_REPO}/cMake" -DMODE="${mode}" 2>&1)" \
            || { echo "${out}"; f180_log "CMake ${mode} test failed to configure"; return 1; }
        sed -n 's/^-- F180 /    /p' <<<"${out}"
        # Every path CMake found (value starting with /) must be inside the prefix.
        if ! awk -v p="${F180_PREFIX}/" 'index($0, "-- F180 ") == 1 {
                v = substr($0, index($0, "=") + 1)
                if (substr(v, 1, 1) == "/" && index(v, p) != 1) bad = 1 }
              END { exit bad }' <<<"${out}"; then
            f180_log "CMake ${mode} test found a library outside the prefix"; return 1
        fi
        cmake --build "${t}/cmake/build-${mode}" -j "${F180_JOBS}" >/dev/null
        dyn="$("${READELF}" -d "${t}/cmake/build-${mode}/linktest")"
        grep -q 'NEEDED.*\[libfmt\.so\]' <<<"${dyn}" && grep -q 'NEEDED.*\[libyaml-cpp\.so\]' <<<"${dyn}" \
            || { f180_log "CMake ${mode} test does not need libfmt.so and libyaml-cpp.so"; return 1; }
    done
    f180_log "link tests passed (NDK clang++, also with Materials' flags; CMake with FreeCAD's own find calls and with the config files)"
}

report_sizes() {
    local f
    f180_log "sizes (bytes)"
    for f in libfmt.so libyaml-cpp.so; do
        printf '    %-44s %9s\n' "${f} (installed, stripped)" "$(stat -c %s "${F180_PREFIX}/lib/${f}")"
        printf '    %-44s %9s\n' "${f} (unstripped, build dir)" "$(stat -c %s "${BUILD_ROOT}/unstripped/${f}")"
        "${F180_LLVM}/bin/llvm-size" -A "${F180_PREFIX}/lib/${f}" \
            | awk '$1==".text"||$1==".rodata"||$1==".data.rel.ro"||$1==".dynsym"||$1==".rela.dyn"||$1==".data"||$1==".bss" {printf "      %-42s %9s\n", $1, $2}'
        printf '      %-42s %9s\n' "exported symbols" "$("${NM}" -D --defined-only "${F180_PREFIX}/lib/${f}" | wc -l)"
    done
    printf '    %-44s %9s\n' "include/fmt" "$(du -sb "${F180_PREFIX}/include/fmt" | cut -f1)"
    printf '    %-44s %9s\n' "include/yaml-cpp" "$(du -sb "${F180_PREFIX}/include/yaml-cpp" | cut -f1)"
    printf '    %-44s %9s\n' "include/eigen3 (headers only, not in the APK)" "$(du -sb "${EIGEN_INC}" | cut -f1)"
}

# ---------------------------------------------------------------------------------------------
if [ "${1:-}" = "__locked" ]; then
    shift
    build_locked "$@"
    exit 0
fi

ALL=(fmt yaml-cpp eigen)
TODO=()
for part in "${ALL[@]}"; do
    if [ "${FORCE:-0}" = "1" ] || ! is_installed "${part}"; then
        TODO+=("${part}")
    fi
done

if [ "${#TODO[@]}" = 0 ]; then
    f180_log "fmt ${FMT_VERSION}, yaml-cpp ${YAML_VERSION}, Eigen ${EIGEN_VERSION}: already installed in ${F180_PREFIX} (FORCE=1 rebuilds)"
    exit 0
fi

f180_log "${NAME}: building ${TODO[*]} for ${F180_ABI}, API ${F180_API}"
mkdir -p "${BUILD_ROOT}"
for part in "${TODO[@]}"; do rm -f "${BUILD_ROOT}/${part}.stamp"; done
prepare_sources "${TODO[@]}"
f180_locked bash "${HERE}/build.sh" __locked "${TODO[@]}"
post_install "${TODO[@]}"

check_lib "${FMT_LIB}" libfmt.so
check_lib "${YAML_LIB}" libyaml-cpp.so
check_exports
check_flags
check_host_paths
link_tests
report_sizes
for part in "${TODO[@]}"; do stamp_text "${part}" > "${BUILD_ROOT}/${part}.stamp"; done
f180_log "${NAME}: done"
