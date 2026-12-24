#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: builds ICU 75.1 (icu4c) for Android arm64-v8a into
# .fission180-cache/android/prefix/arm64-v8a: STATIC libicuuc.a and libicui18n.a, ICU's STUB data
# library libicudata.a (no 30.7 MB data), the headers (include/unicode) and icu-uc.pc / icu-i18n.pc.
# Why: FreeCAD 1.1.4's Base library calls ICU in one place, Base::Tools::getIdentifier
# (src/Base/Tools.cpp: u_charType and icu::UnicodeString), which turns object names into valid
# identifiers; CMakeLists.txt asks for find_package(ICU REQUIRED COMPONENTS uc i18n).
# (A core patch made in parallel, core-patches.md #23, answers the same question on Android with
# Qt's QChar tables instead and skips ICU there. If that patch stays, nothing in the APK needs ICU
# and this library is the fallback. `build.sh --compare-qchar` measures how far the two agree:
# Qt 6.8.3 follows Unicode 16.0, ICU 75.1 (the desktop) Unicode 15.1, so 4,433 code points, all
# new in Unicode 16.0, give a different object name on the Quest than on the PC.)
#
# Version: 75.1, what pixi.lock builds FreeCAD 1.1.4 / Fission with today (conda-forge
# icu-75.1-he02047a_0, pixi.lock:7706): same tarball and sha256 as that package's recipe; its
# sha512 matches ICU's published SHASUM512.txt for release-75-1.
#
# Configuration, and why it is safe:
#   - STUB data. u_charType reads a table compiled into the code (common/uchar.cpp:36-51, the
#     generated common/uchar_props_data.h: `static const UTrie2 propsTrie`), and ICU says so itself
#     (common/uinit.cpp:48: "hardcodes the data for Unicode character properties"). UnicodeString's
#     fromUTF8 / toUTF8String / char32At are pure code (common/unistr.cpp:445, :1012, :831 ->
#     u_strFromUTF8WithSub / u_strToUTF8WithSub in common/ustrtrns.cpp, no udata call). Checked
#     below: the same stub on the build machine gives, for all 1,114,112 code points and for
#     FreeCAD's own getIdentifier code, the same answers as FreeCAD's desktop ICU with full data.
#   - STATIC, not shared, because it is much smaller and safe here:
#       * size: FreeCAD links only what it calls (u_charType, UTF-8 <-> UTF-16). Measured by the
#         link test's linker map: 60,058 bytes end up in the library (46,448 of them the
#         general-category table), nothing from libicui18n.a or libicudata.a; a shared
#         libicuuc.so + libicui18n.so would carry at least 1,719,576 + 2,578,313 bytes of code and
#         data (llvm-size of the same objects), all mapped at start;
#       * one user: only libFreeCADBase.so links ICU. Qt 6.8.3 for Android is built without ICU
#         (QT_FEATURE_icu -1, no libicu in any Qt library's NEEDED), Xerces-C uses iconv
#         (deps/xerces-c), Python/PySide/OCCT do not use it. So there is one copy, no shared state;
#       * hidden: compiled with -fvisibility=hidden and U_STATIC_IMPLEMENTATION, so no ICU function
#         is exported from the library that links it (checked below; ICU's version renaming stays
#         on too: u_charType_75, so nothing can meet Android's own ICU by name), and --gc-sections
#         (NDK default) drops every ICU function FreeCAD does not reach;
#       * no packaging work: ICU's shared build names its libraries libicuuc.so.75(.1) with that
#         SONAME, while an APK carries plain lib<name>.so files; static needs no renaming and
#         loads no extra library at start.
#     If a second library ever needs ICU, switch to shared rather than linking it twice.
#   - Data packaging "library" (ICU's Linux default) but the data/ folder is never built: the
#     installed libicudata.a is the stub (stubdata/stubdata.cpp, an empty table of contents). Not
#     "archive": that mode compiles the install path into putil (U_ICU_DATA_DEFAULT_DIR,
#     common/Makefile.in:75-76), a build-machine path. Nothing ICU-side looks for data unless asked.
#   - Only stubdata, common and i18n are compiled: no tools, io, layoutex, extras, samples, tests;
#     --disable-dyload (no dlopen in putil), plugins off (ICU's default).
#   - FreeCAD's CMake asks for uc and i18n only, not data, and that is enough: nothing FreeCAD
#     calls reaches ICU's data loader, so the link needs no libicudata.a (link test "freecad", NDK
#     defaults --no-undefined --fatal-warnings). ICU::data / -licudata (the 1,132-byte stub) is
#     only needed if FreeCAD ever calls a data-dependent ICU function (link test "withdata").
#   - -O2, -fPIC (it goes into a shared library), -ffunction-sections -fdata-sections.
# Cross-compiling ICU needs a host ICU build first (ICU's configure stops otherwise:
# source/configure.ac:229-231). It is built in .fission180-cache/android/build/icu-host with the
# same source, archive data packaging (so its libicudata is the stub too) and is reused while this
# script is unchanged. The Android build compiles no data, so it does not run the host tools.
#
# Usage: tools/fission180/android/deps/icu/build.sh            build + checks (FORCE=1 rebuilds;
#                                                               JOBS=n, default 2)
#        tools/fission180/android/deps/icu/build.sh --check    checks only (needs a build)
#        tools/fission180/android/deps/icu/build.sh --compare-qchar
#            host only: ICU 75.1 (stub) vs Qt 6.8.3's QChar (host Qt in .fission180-cache/android/qt)
#            on every code point and on FreeCAD's getIdentifier, ICU version vs QChar version.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../common.sh
source "${HERE}/../common.sh"

ICU_VERSION="75.1"
ICU_URL="https://github.com/unicode-org/icu/releases/download/release-75-1/icu4c-75_1-src.tgz"
ICU_SHA256="cb968df3e4d2e87e8b11c49a5d01c787bd13b9545280fc6642f826527618caef"

SRC_ROOT="${F180_SRC}/icu"
TARBALL="${SRC_ROOT}/icu4c-75_1-src.tgz"
SRC_DIR="${SRC_ROOT}/icu-${ICU_VERSION}"
HOST_DIR="${F180_BUILD}/icu-host"
BUILD_ROOT="${F180_BUILD}/icu"
BUILD_DIR="${BUILD_ROOT}/android"
TEST_DIR="${BUILD_ROOT}/tests"
STAMP="${BUILD_ROOT}/installed.stamp"
HOST_STAMP="${HOST_DIR}/built.stamp"
LIBS=(libicuuc.a libicui18n.a libicudata.a)
READELF="${F180_LLVM}/bin/llvm-readelf"
# FreeCAD's desktop build (AppImage, ICU 75.1 with the full 30.7 MB data): the reference, if present.
APPIMAGE_LIB="${F180_REPO}/.fission180-cache/freecad/squashfs-root/usr/lib"
HOST_QT="${F180_ANDROID}/qt/6.8.3/gcc_64"

stamp_text() {
    echo "icu ${ICU_VERSION}"
    sha256sum "${HERE}/build.sh" "${HERE}/icu_check.cpp" "${HERE}/../common.sh" | cut -d' ' -f1
}
host_stamp_text() {
    echo "icu-host ${ICU_VERSION}"
    sed -n '/^build_host() {/,/^}/p' "${HERE}/build.sh" | sha256sum | cut -d' ' -f1
}

is_installed() {
    [ -f "${STAMP}" ] && [ "$(cat "${STAMP}")" = "$(stamp_text)" ] || return 1
    local l
    for l in "${LIBS[@]}"; do [ -f "${F180_PREFIX}/lib/${l}" ] || return 1; done
    [ -f "${F180_PREFIX}/include/unicode/uchar.h" ] && [ -f "${F180_PREFIX}/lib/pkgconfig/icu-uc.pc" ]
}

# ---------------------------------------------------------------------------------------------
# Sources: pinned tarball, extracted into its own new folder.
prepare_sources() {
    f180_fetch "${ICU_URL}" "${TARBALL}" "${ICU_SHA256}"
    if [ -f "${SRC_DIR}/source/configure" ] && [ -f "${SRC_DIR}/.f180-extracted" ] \
        && [ "$(cat "${SRC_DIR}/.f180-extracted")" = "${ICU_SHA256}" ]; then
        return 0
    fi
    rm -rf "${SRC_DIR}" "${SRC_ROOT}/extract"
    mkdir "${SRC_ROOT}/extract"
    tar --no-same-owner -xzf "${TARBALL}" -C "${SRC_ROOT}/extract"
    [ -f "${SRC_ROOT}/extract/icu/source/configure" ] || { f180_log "icu: unexpected tarball layout"; return 1; }
    mv "${SRC_ROOT}/extract/icu" "${SRC_DIR}"
    rmdir "${SRC_ROOT}/extract"
    echo "${ICU_SHA256}" > "${SRC_DIR}/.f180-extracted"
    f180_log "icu: sources ready in ${SRC_DIR}"
}

# ---------------------------------------------------------------------------------------------
# Host build (build machine, x86_64): ICU's tools for the cross build, and the stub-data test.
build_host() {
    rm -rf "${HOST_DIR}"
    mkdir -p "${HOST_DIR}"
    f180_log "icu: host build in ${HOST_DIR} (-j${F180_JOBS})"
    (cd "${HOST_DIR}" && env CC=cc CXX=c++ CFLAGS="-O2" CXXFLAGS="-O2" CPPFLAGS="" LDFLAGS="" \
        "${SRC_DIR}/source/configure" --prefix="${HOST_DIR}/not-installed" \
        --disable-samples --disable-tests --disable-extras --disable-layoutex --disable-icuio \
        --with-data-packaging=archive) > "${HOST_DIR}/configure.log" 2>&1 \
        || { tail -30 "${HOST_DIR}/configure.log"; f180_log "icu: host configure failed"; return 1; }
    # ICU 75.1 bug: in archive mode with the prebuilt data/in/icudt75l.dat, data/Makefile writes
    # out/tmp/icudata.lst without creating out/tmp first (data/Makefile.in:274, "No such file").
    mkdir -p "${HOST_DIR}/data/out/tmp"
    make -C "${HOST_DIR}" -j "${F180_JOBS}" > "${HOST_DIR}/make.log" 2>&1 \
        || { tail -40 "${HOST_DIR}/make.log"; f180_log "icu: host build failed"; return 1; }
    [ -f "${HOST_DIR}/config/icucross.mk" ] && [ -x "${HOST_DIR}/bin/icupkg" ] \
        || { f180_log "icu: host build has no config/icucross.mk or bin/icupkg"; return 1; }
    host_stamp_text > "${HOST_STAMP}"
}

# ---------------------------------------------------------------------------------------------
# Android build: configure, compile stubdata / common / i18n, install. Under the build lock.
build_locked() {
    if [ ! -f "${HOST_STAMP}" ] || [ "$(cat "${HOST_STAMP}")" != "$(host_stamp_text)" ]; then
        build_host
    else
        f180_log "icu: host build up to date in ${HOST_DIR}"
    fi

    rm -rf "${BUILD_DIR}"
    mkdir -p "${BUILD_DIR}"
    local cflags="-O2 -fPIC -ffunction-sections -fdata-sections -fvisibility=hidden"
    f180_log "icu: configure for ${F180_TRIPLE} API ${F180_API} (static, stub data)"
    (cd "${BUILD_DIR}" && env \
        CC="${CC_ANDROID}" CXX="${CXX_ANDROID}" \
        AR="${F180_LLVM}/bin/llvm-ar" RANLIB="${F180_LLVM}/bin/llvm-ranlib" \
        CFLAGS="${cflags}" CXXFLAGS="${cflags} -fvisibility-inlines-hidden" \
        CPPFLAGS="-DU_STATIC_IMPLEMENTATION" LDFLAGS="" \
        "${SRC_DIR}/source/configure" \
        --build="$(sh "${SRC_DIR}/source/config.guess")" --host="${F180_TRIPLE}" \
        --with-cross-build="${HOST_DIR}" \
        --prefix="${F180_PREFIX}" --libdir="${F180_PREFIX}/lib" --includedir="${F180_PREFIX}/include" \
        --enable-static --disable-shared \
        --disable-tools --disable-tests --disable-samples --disable-extras \
        --disable-layoutex --disable-icuio --disable-plugins --disable-dyload \
        --with-data-packaging=library) > "${BUILD_DIR}/configure.log" 2>&1 \
        || { tail -30 "${BUILD_DIR}/configure.log"; f180_log "icu: configure failed"; return 1; }

    # The top-level make (not run: it would build tools and data) creates these output folders.
    mkdir -p "${BUILD_DIR}/lib" "${BUILD_DIR}/bin"
    local d
    for d in stubdata common i18n; do
        f180_log "icu: compile ${d} (-j${F180_JOBS})"
        make -C "${BUILD_DIR}/${d}" -j "${F180_JOBS}" > "${BUILD_DIR}/make-${d}.log" 2>&1 \
            || { tail -40 "${BUILD_DIR}/make-${d}.log"; f180_log "icu: ${d} failed"; return 1; }
    done

    # Re-install from clean: earlier ICU files out of the prefix first.
    rm -rf "${F180_PREFIX}/include/unicode"
    rm -f "${F180_PREFIX}"/lib/libicu* "${F180_PREFIX}"/lib/pkgconfig/icu-*.pc
    f180_log "icu: install into ${F180_PREFIX}"
    for d in stubdata common i18n; do
        make -C "${BUILD_DIR}/${d}" install > "${BUILD_DIR}/install-${d}.log" 2>&1 \
            || { tail -20 "${BUILD_DIR}/install-${d}.log"; f180_log "icu: install ${d} failed"; return 1; }
    done
    make -C "${BUILD_DIR}" install-pkgconfig > "${BUILD_DIR}/install-pkgconfig.log" 2>&1 \
        || { tail -20 "${BUILD_DIR}/install-pkgconfig.log"; f180_log "icu: install .pc failed"; return 1; }
}

# ---------------------------------------------------------------------------------------------
# After install: relocatable .pc files that link the stub data too; the list of installed files.
post_install() {
    local pc
    for pc in "${F180_PREFIX}"/lib/pkgconfig/icu-uc.pc "${F180_PREFIX}"/lib/pkgconfig/icu-i18n.pc; do
        # "prefix = /abs/path" -> relative to the .pc file, so the prefix can move.
        sed -i -e 's|^prefix *=.*|prefix = ${pcfiledir}/../..|' \
               -e "s|${F180_PREFIX}|\${prefix}|g" "${pc}"
    done
    (cd "${F180_PREFIX}" && ls -1 lib/libicu*.a lib/pkgconfig/icu-*.pc && find include/unicode -type f | sort) \
        > "${BUILD_ROOT}/installed-files.txt"
}

# ---------------------------------------------------------------------------------------------
# FreeCAD's own getIdentifier code, cut out of src/Base/Tools.cpp: "icu" = the ICU version (the
# desktop one), "qchar" = the Android version of core patch #23 (if Tools.cpp has it).
extract_identifier_code() {
    local want="$1" out="$2" tools="${F180_REPO}/src/Base/Tools.cpp"
    awk -v want="${want}" '
        /^#include "Tools.h"/ { inr = 1; next }
        /^std::wstring Base::Tools::widen/ { inr = 0 }
        !inr { next }
        /^#ifdef __ANDROID__/ { branch = "android"; next }
        branch != "" && /^#else/ { branch = "other"; next }
        branch != "" && /^#endif/ { branch = ""; next }
        branch == "android" && want == "icu" { next }
        branch == "other" && want == "qchar" { next }
        { print }' "${tools}" > "${out}"
    grep -q 'Base::Tools::getIdentifier' "${out}" && ! grep -q '^#' "${out}" \
        || { f180_log "icu: could not cut getIdentifier out of ${tools}"; return 1; }
    if [ "${want}" = icu ]; then
        grep -q 'u_charType' "${out}" && ! grep -q 'QChar' "${out}" \
            || { f180_log "icu: the ICU getIdentifier is not in ${tools}"; return 1; }
    else
        grep -q 'QChar::category' "${out}" || return 2
    fi
}

# ---------------------------------------------------------------------------------------------
# Checks: architecture, visibility, host paths, link test (FreeCAD's CMake calls), run tests.
check_archives() {
    local bad=0 l f members aarch hdr syms leaked
    for l in "${LIBS[@]}"; do
        f="${F180_PREFIX}/lib/${l}"
        members="$("${F180_LLVM}/bin/llvm-ar" t "${f}" | wc -l)"
        hdr="$("${READELF}" -h "${f}")"
        aarch="$(grep -c 'Machine:.*AArch64' <<<"${hdr}" || true)"
        printf '    %-14s %3d objects, %3d AArch64 ELF\n' "${l}" "${members}" "${aarch}"
        [ "${members}" -gt 0 ] && [ "${members}" = "${aarch}" ] \
            || { f180_log "icu: ${l} holds objects that are not AArch64"; bad=1; }
        # No ICU symbol with default visibility (they would be exported by the .so that links ICU).
        syms="$("${READELF}" -s --wide "${f}")"
        leaked="$(awk '($5 == "GLOBAL" || $5 == "WEAK") && $6 == "DEFAULT" && $7 != "UND" \
                       && ($8 ~ /_75$/ || $8 ~ /icu_75/) { print $8 }' <<<"${syms}" | sort -u)"
        if [ -n "${leaked}" ]; then
            f180_log "icu: ${l} has default-visibility ICU symbols: $(head -5 <<<"${leaked}" | tr '\n' ' ')"; bad=1
        fi
        if grep -a -q -e "${F180_REPO}" -e "/usr/local/share/icu" "${f}"; then
            f180_log "icu: build-machine path inside ${l}"; bad=1
        fi
    done
    if grep -l -e "${F180_REPO}" "${F180_PREFIX}"/lib/pkgconfig/icu-*.pc; then
        f180_log "icu: build-machine path in the .pc files above"; bad=1
    fi
    # The configuration that was compiled: static only, no dyload, no plugins, stub data.
    grep -q -- '-DU_STATIC_IMPLEMENTATION' "${BUILD_DIR}/icudefs.mk" \
        || { f180_log "icu: U_STATIC_IMPLEMENTATION missing from the build flags"; bad=1; }
    grep -q -- '-DU_ENABLE_DYLOAD=0' "${BUILD_DIR}/icudefs.mk" \
        || { f180_log "icu: dynamic loading not disabled"; bad=1; }
    [ "$("${F180_LLVM}/bin/llvm-ar" t "${F180_PREFIX}/lib/libicudata.a")" = "stubdata.ao" ] \
        || { f180_log "icu: libicudata.a is not the stub"; bad=1; }
    return "${bad}"
}

# Link test as FreeCAD will do it: CMake + NDK toolchain, find_package(ICU ... uc i18n)
# (CMakeLists.txt) and ${ICU_LIBRARIES} (src/Base/CMakeLists.txt) into a shared library built from
# FreeCAD's getIdentifier code, then an executable that links that library. Variant "freecad" is
# FreeCAD's exact request (uc i18n); "withdata" adds the data component (the stub).
link_test() {
    local t="${TEST_DIR}/link" variant out so
    rm -rf "${t}"; mkdir -p "${t}"
    extract_identifier_code icu "${t}/freecad_identifier_icu.inc"
    cat > "${t}/ident.cpp" <<'EOF'
#include <unicode/unistr.h>
#include <unicode/uchar.h>
#include <cstring>
#include <sstream>
#include <string>
namespace Base { struct Tools { static std::string getIdentifier(const std::string& name); }; }
#include "freecad_identifier_icu.inc"
extern "C" __attribute__((visibility("default"))) int f180_ident(const char* in, char* out, int cap)
{
    const std::string s = Base::Tools::getIdentifier(in);
    if (static_cast<int>(s.size()) >= cap) return -1;
    std::memcpy(out, s.c_str(), s.size() + 1);
    return static_cast<int>(s.size());
}
EOF
    cat > "${t}/run.cpp" <<'EOF'
#include <cstdio>
extern "C" int f180_ident(const char* in, char* out, int cap);
int main() { char b[64]; int n = f180_ident("1 Box", b, 64); std::printf("%s\n", b); return n == 5 ? 0 : 1; }
EOF
    cat > "${t}/CMakeLists.txt" <<'EOF'
cmake_minimum_required(VERSION 3.16)
project(f180_icu_linktest CXX)
set(CMAKE_CXX_STANDARD 20)
if(VARIANT STREQUAL "withdata")
  find_package(ICU 75.1 REQUIRED COMPONENTS uc i18n data)
else()
  find_package(ICU 75.1 REQUIRED COMPONENTS uc i18n)
endif()
message(STATUS "F180 ICU_VERSION=${ICU_VERSION}")
message(STATUS "F180 ICU_INCLUDE_DIRS=${ICU_INCLUDE_DIRS}")
message(STATUS "F180 ICU_LIBRARIES=${ICU_LIBRARIES}")
add_library(f180icutest SHARED ident.cpp)
target_include_directories(f180icutest PRIVATE ${ICU_INCLUDE_DIRS})
target_link_libraries(f180icutest PRIVATE ${ICU_LIBRARIES})
target_link_options(f180icutest PRIVATE "-Wl,-Map=${CMAKE_BINARY_DIR}/f180icutest.map")
add_executable(f180icurun run.cpp)
target_link_libraries(f180icurun PRIVATE f180icutest)
EOF
    for variant in freecad withdata; do
        out="$(cmake -S "${t}" -B "${t}/build-${variant}" "${F180_CMAKE_ARGS[@]}" -DVARIANT="${variant}" 2>&1)" \
            || { echo "${out}"; f180_log "icu: CMake link test (${variant}) failed to configure"; return 1; }
        sed -n 's/^-- F180 /    /p' <<<"${out}"
        if ! awk -v p="${F180_PREFIX}/" 'index($0, "-- F180 ICU_") == 1 {
                v = substr($0, index($0, "=") + 1); n = split(v, a, ";")
                for (i = 1; i <= n; i++) if (substr(a[i], 1, 1) == "/" && index(a[i], p) != 1) bad = 1 }
              END { exit bad }' <<<"${out}"; then
            f180_log "icu: CMake found ICU outside the prefix"; return 1
        fi
        if ! out="$(cmake --build "${t}/build-${variant}" -j "${F180_JOBS}" 2>&1)"; then
            grep -E 'error|undefined' <<<"${out}" | head -10 | sed 's/^/    /'
            f180_log "icu: link test (${variant}) failed"; return 1
        fi
        so="${t}/build-${variant}/libf180icutest.so"
        f180_check_elf "${so}"
        local dyn dsym
        dyn="$("${READELF}" -d "${so}")"
        if grep -q 'NEEDED.*libicu' <<<"${dyn}"; then f180_log "icu: test library needs a shared ICU"; return 1; fi
        # No ICU function from the archives may be exported (GLOBAL). WEAK ones are ICU header
        # templates the caller's own code instantiates (icu::StringByteSink<std::string> from
        # UnicodeString::toUTF8String), exactly as on the desktop: listed, not an error.
        dsym="$("${READELF}" --dyn-syms --wide "${so}")"
        if awk '$5 == "GLOBAL" && $7 != "UND" && ($8 ~ /_75$/ || $8 ~ /icu_75/) { f = 1 } END { exit !f }' <<<"${dsym}"; then
            f180_log "icu: test library exports ICU functions from the archives"
            awk '$5 == "GLOBAL" && ($8 ~ /_75$/ || $8 ~ /icu_75/)' <<<"${dsym}" | head -5; return 1
        fi
        echo "    weak ICU header-template symbols the caller instantiates: $(awk '$5 == "WEAK" && $7 != "UND" && $8 ~ /icu_75/' <<<"${dsym}" | wc -l)"
        grep -q 'NEEDED.*\[libf180icutest\.so\]' <<<"$("${READELF}" -d "${t}/build-${variant}/f180icurun")" \
            || { f180_log "icu: test program does not need libf180icutest.so"; return 1; }
        # Bytes that came from the ICU archives (input sections in the linker map).
        awk 'function hex(s,  i, n) { n = 0; s = tolower(s)
                 for (i = 1; i <= length(s); i++) n = n * 16 + index("0123456789abcdef", substr(s, i, 1)) - 1
                 return n }
             /libicu(uc|i18n|data)\.a\(/ && /\):\(/ { m = $0; sub(/^.*libicu/, "libicu", m); sub(/\):\(.*/, ")", m)
                 b[m] += hex($3); t += hex($3) }
             END { for (k in b) printf "        %-34s %6d bytes\n", k, b[k]; printf "        %-34s %6d bytes\n", "total from ICU", t }' \
            "${t}/build-${variant}/f180icutest.map" | sort > "${t}/icu-bytes-${variant}.txt"
        f180_log "icu: link test (${variant}) passed: $(stat -c %s "${so}") bytes, no ICU export, no libicu NEEDED"
    done
}

# The same check program on the build machine (host ICU, same stub data) and, if qemu-aarch64 is
# installed, the Android static libraries in a static aarch64 program.
run_tests() {
    local t="${TEST_DIR}/run" empty
    rm -rf "${t}"; mkdir -p "${t}" "${t}/no-icu-data"
    empty="${t}/no-icu-data"
    extract_identifier_code icu "${t}/freecad_identifier_icu.inc"
    cp "${HERE}/icu_check.cpp" "${t}/"

    # Host build, linked against the host ICU with its stub data library.
    local hostlib="${HOST_DIR}/lib" stublib="${HOST_DIR}/stubdata"
    c++ -std=c++17 -O2 -I"${SRC_DIR}/source/common" -I"${t}" "${t}/icu_check.cpp" -o "${t}/icu_check_host" \
        -L"${hostlib}" -licuuc -L"${stublib}" -licudata -ldl
    f180_log "icu: host run with ICU's stub data (ICU_DATA points at an empty folder)"
    (cd "${empty}" && LD_LIBRARY_PATH="${hostlib}:${stublib}" ICU_DATA="${empty}" "${t}/icu_check_host") \
        > "${t}/host-stub.txt" || { cat "${t}/host-stub.txt"; f180_log "icu: host stub-data check failed"; return 1; }
    grep -q '^u_init U_FILE_ACCESS_ERROR' "${t}/host-stub.txt" \
        || { f180_log "icu: the host run found ICU data: it is not a stub-data test"; return 1; }
    sed 's/^/    /' "${t}/host-stub.txt" | grep -v '^    ident'
    grep -c '^ident' "${t}/host-stub.txt" | sed 's/^/    identifiers checked: /'

    # Reference: the same program on FreeCAD desktop's ICU 75.1 with its full data.
    if [ -f "${APPIMAGE_LIB}/libicuuc.so.75" ] && [ -f "${APPIMAGE_LIB}/libicudata.so.75" ]; then
        if (cd "${empty}" && LD_LIBRARY_PATH="${APPIMAGE_LIB}" "${t}/icu_check_host") > "${t}/host-full.txt" 2>&1 \
            && grep -q '^u_init U_ZERO_ERROR' "${t}/host-full.txt"; then
            if diff <(grep -E '^(icu|expect|sweep|ident) ' "${t}/host-stub.txt") \
                    <(grep -E '^(icu|expect|sweep|ident) ' "${t}/host-full.txt") > "${t}/stub-vs-full.diff"; then
                f180_log "icu: stub data == FreeCAD desktop's full ICU data ($(stat -L -c %s "${APPIMAGE_LIB}/libicudata.so.75") bytes): every code point and every name identical"
            else
                cat "${t}/stub-vs-full.diff"; f180_log "icu: stub and full data differ"; return 1
            fi
        else
            f180_log "icu: (FreeCAD AppImage ICU could not run here; full-data comparison skipped)"
        fi
    else
        f180_log "icu: (no FreeCAD AppImage in .fission180-cache/freecad; full-data comparison skipped)"
    fi

    # Android: the installed static archives in a static aarch64 program (bionic, c++_static).
    "${CXX_ANDROID}" -O2 -static -static-libstdc++ -I"${F180_PREFIX}/include" -I"${t}" \
        "${t}/icu_check.cpp" -o "${t}/icu_check_android" \
        "${F180_PREFIX}/lib/libicuuc.a" "${F180_PREFIX}/lib/libicudata.a" -Wl,--gc-sections
    f180_check_elf "${t}/icu_check_android"
    if command -v qemu-aarch64 >/dev/null 2>&1; then
        (cd "${empty}" && qemu-aarch64 "${t}/icu_check_android") > "${t}/android-qemu.txt" \
            || { cat "${t}/android-qemu.txt"; f180_log "icu: Android build failed its checks under qemu"; return 1; }
        if diff <(grep -E '^(icu|u_init|expect|sweep|ident) ' "${t}/host-stub.txt") \
                <(grep -E '^(icu|u_init|expect|sweep|ident) ' "${t}/android-qemu.txt") > "${t}/host-vs-android.diff"; then
            f180_log "icu: Android arm64 build (run under qemu-aarch64) == host stub run, line for line"
        else
            cat "${t}/host-vs-android.diff"; f180_log "icu: Android build and host build differ"; return 1
        fi
    else
        f180_log "icu: (no qemu-aarch64: the Android program was built and checked, not run)"
    fi
}

report_sizes() {
    local l
    f180_log "icu: sizes"
    for l in "${LIBS[@]}"; do
        printf '    %-44s %9s bytes\n' "${l} (installed archive)" "$(stat -c %s "${F180_PREFIX}/lib/${l}")"
    done
    printf '    %-44s %9s bytes\n' "headers (include/unicode)" "$(du -sb "${F180_PREFIX}/include/unicode" | cut -f1)"
    # Code + data a shared libicuuc.so / libicui18n.so would carry at least (text, data, bss).
    for l in libicuuc.a libicui18n.a; do
        "${F180_LLVM}/bin/llvm-size" -t "${F180_PREFIX}/lib/${l}" | awk -v l="${l%.a}.so" \
            '/\(TOTALS\)/ { printf "    %-44s %9d bytes (text %d, data %d)\n", "a shared " l " would hold at least", $1 + $2, $1, $2 }'
    done
    local f
    for f in "${TEST_DIR}/link/icu-bytes-freecad.txt" "${TEST_DIR}/link/icu-bytes-withdata.txt"; do
        [ -f "${f}" ] || continue
        echo "    what FreeCAD's getIdentifier pulls into its library ($(basename "${f}" .txt)):"
        cat "${f}"
        break
    done
    if [ -f "${APPIMAGE_LIB}/libicuuc.so.75.1" ]; then
        echo "    reference, FreeCAD desktop AppImage (x86_64, shared):"
        for l in libicuuc.so.75.1 libicui18n.so.75.1 libicudata.so.75.1; do
            printf '        %-40s %9s bytes\n' "${l}" "$(stat -c %s "$(readlink -f "${APPIMAGE_LIB}/${l}")")"
        done
    fi
}

# ICU (desktop FreeCAD) vs Qt's QChar (core patch #23, Android) on the build machine.
compare_qchar() {
    local t="${TEST_DIR}/qchar" rc=0
    [ -f "${HOST_QT}/lib/libQt6Core.so" ] || { f180_log "icu: no host Qt at ${HOST_QT}"; return 1; }
    [ -f "${HOST_STAMP}" ] || { f180_log "icu: no host ICU build yet: run build.sh first"; return 1; }
    rm -rf "${t}"; mkdir -p "${t}"
    extract_identifier_code icu "${t}/freecad_identifier_icu.inc"
    extract_identifier_code qchar "${t}/freecad_identifier_qchar.inc" || rc=$?
    if [ "${rc}" = 2 ]; then f180_log "icu: src/Base/Tools.cpp has no QChar version to compare"; return 1; fi
    cp "${HERE}/qchar_compare.cpp" "${t}/"
    local qtinc=(-I"${HOST_QT}/include" -I"${HOST_QT}/include/QtCore")
    c++ -std=c++17 -O2 -fPIC -c -DF180_PART_ICU -I"${SRC_DIR}/source/common" -I"${t}" "${t}/qchar_compare.cpp" -o "${t}/icu.o"
    c++ -std=c++17 -O2 -fPIC -c -DF180_PART_QT "${qtinc[@]}" -I"${t}" "${t}/qchar_compare.cpp" -o "${t}/qt.o"
    c++ -std=c++17 -O2 -fPIC -c -DF180_PART_MAIN "${qtinc[@]}" -I"${SRC_DIR}/source/common" "${t}/qchar_compare.cpp" -o "${t}/main.o"
    c++ "${t}/main.o" "${t}/icu.o" "${t}/qt.o" -o "${t}/qchar_compare" \
        -L"${HOST_DIR}/lib" -licuuc -L"${HOST_DIR}/stubdata" -licudata \
        -L"${HOST_QT}/lib" -lQt6Core -Wl,-rpath,"${HOST_QT}/lib"
    (cd "${t}" && LD_LIBRARY_PATH="${HOST_DIR}/lib:${HOST_DIR}/stubdata" ICU_DATA="${t}" "${t}/qchar_compare") \
        | tee "${t}/qchar-vs-icu.txt"
}

# ---------------------------------------------------------------------------------------------
if [ "${1:-}" = "__locked" ]; then
    build_locked
    exit 0
fi
if [ "${1:-}" = "--compare-qchar" ]; then
    prepare_sources
    compare_qchar
    exit $?
fi
if [ "${1:-}" = "--check" ]; then
    # One statement each: inside an && list bash would ignore `set -e` in these functions.
    check_archives
    link_test
    run_tests
    report_sizes
    exit 0
fi

if [ "${FORCE:-0}" != "1" ] && is_installed; then
    f180_log "icu ${ICU_VERSION}: already installed in ${F180_PREFIX} (FORCE=1 rebuilds)"
    exit 0
fi

f180_log "icu ${ICU_VERSION}: building for ${F180_ABI}, API ${F180_API}"
rm -f "${STAMP}"
prepare_sources
f180_locked bash "${HERE}/build.sh" __locked
post_install
f180_log "icu: checking the installed archives"
check_archives
link_test
run_tests
report_sizes
stamp_text > "${STAMP}"
f180_log "icu ${ICU_VERSION}: done"
