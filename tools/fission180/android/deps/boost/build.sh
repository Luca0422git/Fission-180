#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: builds Boost 1.86.0 for Android arm64-v8a: all the headers, the four
# compiled libraries FreeCAD 1.1 asks for (libboost_program_options.so, libboost_thread.so,
# libboost_regex.so, libboost_date_time.so) and their CMake package files, into
# .fission180-cache/android/prefix/arm64-v8a.
# Why: FreeCAD's CMake stops without them (cMake/FreeCAD_Helpers/SetupBoost.cmake:6-8:
# find_package(Boost COMPONENTS program_options regex thread date_time REQUIRED)), and FreeCAD's
# C++ uses many header-only Boost libraries (signals2, graph, geometry, polygon, regex,
# multi_index, statechart, uuid, iostreams' array devices, interprocess' file_lock, ...).
#
# Which compiled libraries, and why only these (FreeCAD 1.1.4 / Fission tree, 2026-12-14):
#   - the only find_package(Boost COMPONENTS ...) that a Linux/Android build runs is
#     SetupBoost.cmake:6 (program_options regex thread date_time). The others are not used here:
#     cMake/UseLibPack3.cmake:9 (Windows LibPack only), src/Tools/embedded/Qt/cxx/CMakeLists.txt:11
#     (an old example, not part of the build).
#   - what FreeCAD's code really calls into, measured on desktop FreeCAD 1.1 (the AppImage in
#     .fission180-cache/freecad, built by conda-forge against these same Boost 1.86.0 sources;
#     nm -D --undefined-only of its 1,826 non-Boost shared objects against what each libboost_*
#     defines): libFreeCADApp.so imports 34 program_options symbols (parseProgramOptions,
#     src/App/Application.cpp:2188); libSMESH.so (conda-forge's external SMESH 9.9 there; the
#     in-tree src/3rdParty/salomesmesh an Android build would use calls boost::thread too,
#     SMESH_Mesh.cpp:230) imports 5 Boost.Thread symbols; nothing else imports a single symbol
#     from libboost_program_options / _regex / _thread / _date_time, although 51 of them list
#     those libraries as NEEDED (FreeCAD links ${Boost_LIBRARIES} everywhere, without
#     --as-needed). Boost 1.86's libboost_regex.so only adds the POSIX-style regcompA/regexecA/...
#     functions (its exports, checked with llvm-nm; boost::regex itself is all in the headers) and
#     libboost_date_time.so holds one empty function (libs/date_time/src/gregorian/greg_month.cpp).
#     They are built because find_package demands them; see the --as-needed result printed at the
#     end (with it they drop out of the NEEDED lists and need not ship in the APK).
#   - not built: Boost.Python (FreeCAD binds Python with PyCXX; no boost/python include in src/),
#     filesystem, serialization, iostreams (desktop gets those only through conda's external
#     SMESH 9.9, VTK and PCL; the in-tree salomesmesh needs Boost.Thread only), locale, log,
#     random (no shared object of desktop FreeCAD imports a libboost_random symbol; FreeCAD seeds
#     with std::random_device), chrono (Boost.Thread's pthread build defines
#     BOOST_THREAD_DONT_USE_CHRONO and its CMake package depends on the headers only; checked
#     below), atomic (b2's test "lockfree boost::atomic_flag: yes" for aarch64, so Thread does not
#     need it: libs/thread/build/Jamfile.v2 requirements).
#
# Version: 1.86.0, what pixi.lock builds FreeCAD 1.1.4 / Fission with today (conda-forge
# libboost-devel-1.86.0-hfcd1e18_4, libboost 1.86.0 hed09d94_4).
# Source: boostorg's own GitHub release tarball boost-1.86.0-b2-nodocs.tar.xz (github.com is in
# this environment's allowed hosts; archives.boost.io, which conda-forge's recipe downloads from,
# is not). Checked 2026-12-14 against conda-forge's pinned tarball (boost_1_86_0.tar.bz2, sha256
# 1bed88e40401b2cb7a1f76d4bab499e352fa4d0c5f31c0dbae64e24d34d7513b, fetched from Boost's
# SourceForge mirror, sha256 matched): `diff -rq` of the two trees differs only in doc/ folders,
# index.html, libs/libraries.htm, 4 date_time xmldoc files and CI dot-files: every header,
# source and build file is byte-identical.
#
# Configuration, and why it is safe:
#   - b2 ("the officially supported way to build Boost remains with b2": tools/cmake/README.md:6
#     in this tarball; conda-forge builds 1.86.0 with b2 too), toolset clang with the NDK r26b
#     wrapper aarch64-linux-android29-clang++, target-os=android: shared
#     libraries named plainly libboost_<name>.so with SONAME libboost_<name>.so (boostcpp.jam:209:
#     no version suffix for android; an APK holds no symlinks), libc++_shared, C++20 (as FreeCAD
#     1.1 and conda-forge's build: cxxstd=20), --layout=system.
#   - the same base flags the NDK's CMake toolchain gives every other library in the prefix
#     (build/cmake/flags.cmake): -DANDROID -fdata-sections -ffunction-sections -funwind-tables
#     -fstack-protector-strong -D_FORTIFY_SOURCE=2 -Wformat -Werror=format-security; links with
#     --build-id=sha1, --no-rosegment (API < 30), --no-undefined, --no-undefined-version,
#     --fatal-warnings and --gc-sections. -O2 (b2's release would be -O3); checked below in
#     every compile command.
#   - hidden visibility (Boost's default: Jamroot:196 <visibility>hidden): only what Boost marks
#     BOOST_*_DECL / BOOST_SYMBOL_EXPORT is exported. Every program_options symbol desktop
#     libFreeCADApp.so imports and the 5 Thread symbols libSMESH.so imports are exported here
#     (names compared with llvm-nm, 2026-12-14).
#   - no -Wl,-Bsymbolic-functions (unlike Xerces): measured, it would save 115 of 743 load-time
#     symbol lookups in libboost_program_options.so (2.3 KB) and 9 of 273 in libboost_thread.so,
#     nothing in the other two: microseconds, not worth leaving upstream's binding rules.
#   - -m64 appears in the compile lines (b2's clang-linux toolset adds it for address-model=64);
#     clang treats it as a no-op for aarch64 (the objects are aarch64, checked below).
#   - no ICU (--disable-icu: conda-forge links Regex to ICU; FreeCAD never includes
#     boost/regex/icu.hpp, and Regex 1.86 is header-only anyway), no zlib/bzip2/lzma/zstd
#     (iostreams not built), no Python, no MPI, no docs, no tests, no debug symbols.
#   - __FILE__ paths (Boost can record source locations in its exceptions) mapped to
#     boost-1.86.0/... (-ffile-prefix-map): no build-machine path in the shipped libraries.
#   - installed libraries stripped (--strip-unneeded); unstripped copies stay in
#     build/boost/unstripped (cheap: b2 builds them without debug info).
#   - Boost.Thread's headers choose the monotonic clock and pthread timed locks for any Android
#     API >= 21 (boost/thread/detail/config.hpp:429-449): the same choice in this library (API 29)
#     and in the code that includes them (the app, API 34), so both sides agree.
#
# Notes for FreeCAD's Android build (not changed here):
#   - SetupBoost.cmake:10-13 appends "pthread" to Boost_LIBRARIES on UNIX AND NOT APPLE. The NDK
#     has no libpthread (bionic's libc holds those functions): linking with -lpthread fails,
#     "ld.lld: error: unable to find library -lpthread" (NDK r26b, checked 2026-12-14). It needs
#     an "AND NOT ANDROID" there (a FreeCAD change: FISSION180 comment, core-patches.md).
#   - link with -Wl,--as-needed (the NDK does not by default; the link test below shows both):
#     then only libFreeCADApp keeps libboost_program_options.so and only SMESH keeps
#     libboost_thread.so, and libboost_regex.so / libboost_date_time.so need not be in the APK.
#
# Usage: tools/fission180/android/deps/boost/build.sh   (FORCE=1 rebuilds; JOBS=n, default 2)

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../common.sh
source "${HERE}/../common.sh"

BOOST_VERSION="1.86.0"
BOOST_URL="https://github.com/boostorg/boost/releases/download/boost-${BOOST_VERSION}/boost-${BOOST_VERSION}-b2-nodocs.tar.xz"
BOOST_SHA256="a4d99d032ab74c9c5e76eddcecc4489134282245fffa7e079c5804b92b45f51d"
# The compiled libraries (b2 --with-<name>), see above.
BOOST_LIBS=(program_options thread regex date_time)

SRC_ROOT="${F180_SRC}/boost"
TARBALL="${SRC_ROOT}/boost-${BOOST_VERSION}-b2-nodocs.tar.xz"
SRC_DIR="${SRC_ROOT}/boost-${BOOST_VERSION}"
BUILD_ROOT="${F180_BUILD}/boost"
B2_BUILD="${BUILD_ROOT}/b2"
STAGE="${BUILD_ROOT}/stage"
UNSTRIPPED="${BUILD_ROOT}/unstripped"
B2_LOG="${BUILD_ROOT}/b2.log"
MANIFEST="${BUILD_ROOT}/install_manifest.txt"
STAMP="${BUILD_ROOT}/installed.stamp"
B2="${SRC_DIR}/tools/build/src/engine/b2"
READELF="${F180_LLVM}/bin/llvm-readelf"
STRIP="${F180_LLVM}/bin/llvm-strip"

stamp_text() {
    echo "boost ${BOOST_VERSION} ${BOOST_LIBS[*]}"
    sha256sum "${HERE}/build.sh" "${HERE}/../common.sh" | cut -d' ' -f1
}

is_installed() {
    local l
    [ -f "${STAMP}" ] && [ "$(cat "${STAMP}")" = "$(stamp_text)" ] || return 1
    [ -f "${F180_PREFIX}/include/boost/version.hpp" ] || return 1
    [ -f "${F180_PREFIX}/lib/cmake/Boost-${BOOST_VERSION}/BoostConfig.cmake" ] || return 1
    for l in "${BOOST_LIBS[@]}"; do
        [ -f "${F180_PREFIX}/lib/libboost_${l}.so" ] || return 1
        [ -f "${F180_PREFIX}/lib/cmake/boost_${l}-${BOOST_VERSION}/boost_${l}-config.cmake" ] || return 1
    done
}

# ---------------------------------------------------------------------------------------------
# Sources: pinned tarball, extracted into its own new folder, then moved into place.
prepare_sources() {
    f180_fetch "${BOOST_URL}" "${TARBALL}" "${BOOST_SHA256}"
    rm -rf "${SRC_DIR}" "${SRC_ROOT}/extract"
    mkdir "${SRC_ROOT}/extract"
    f180_log "boost: extracting $(basename "${TARBALL}")"
    tar --no-same-owner -xJf "${TARBALL}" -C "${SRC_ROOT}/extract"
    [ -f "${SRC_ROOT}/extract/boost-${BOOST_VERSION}/boost/version.hpp" ] \
        || { f180_log "boost: unexpected tarball layout"; return 1; }
    grep -q '^#define BOOST_LIB_VERSION "1_86"$' "${SRC_ROOT}/extract/boost-${BOOST_VERSION}/boost/version.hpp" \
        || { f180_log "boost: boost/version.hpp is not 1.86"; return 1; }
    mv "${SRC_ROOT}/extract/boost-${BOOST_VERSION}" "${SRC_DIR}"
    rmdir "${SRC_ROOT}/extract"
    f180_log "boost: sources ready in ${SRC_DIR}"
}

# ---------------------------------------------------------------------------------------------
# b2's configuration: our own files, never the build machine's (site-config ignored).
write_b2_config() {
    local f
    local compile_flags=(
        -DANDROID -fdata-sections -ffunction-sections -funwind-tables -fstack-protector-strong
        -no-canonical-prefixes -D_FORTIFY_SOURCE=2 -Wformat -Werror=format-security
        "-ffile-prefix-map=${SRC_DIR}/=boost-${BOOST_VERSION}/"
    )
    local link_flags=(
        -Wl,--build-id=sha1 -Wl,--no-rosegment -Wl,--no-undefined-version -Wl,--fatal-warnings
        -Wl,--gc-sections -Qunused-arguments -Wl,--no-undefined
    )
    mkdir -p "${BUILD_ROOT}"
    {
        echo "# Fission 180: Boost for Android arm64-v8a, API ${F180_API} (written by deps/boost/build.sh)."
        echo "using clang : android : \"${CXX_ANDROID}\""
        echo "    : <archiver>\"${F180_LLVM}/bin/llvm-ar\""
        echo "      <ranlib>\"${F180_LLVM}/bin/llvm-ranlib\""
        for f in "${compile_flags[@]}"; do echo "      <compileflags>${f}"; done
        for f in "${link_flags[@]}"; do echo "      <linkflags>${f}"; done
        echo "    ;"
    } > "${BUILD_ROOT}/user-config.jam"
    # Replaces the project-config.jam bootstrap.sh would write (it would add Python and ICU).
    echo "# Fission 180: nothing here on purpose (no Python, no ICU)." > "${BUILD_ROOT}/project-config.jam"
}

b2_args() {
    local l
    B2_ARGS=(
        --user-config="${BUILD_ROOT}/user-config.jam"
        --project-config="${BUILD_ROOT}/project-config.jam"
        --ignore-site-config
        --build-dir="${B2_BUILD}"
        --layout=system
        --disable-icu
    )
    for l in "${BOOST_LIBS[@]}"; do B2_ARGS+=(--with-"${l}"); done
    B2_ARGS+=(
        toolset=clang-android target-os=android
        architecture=arm address-model=64 abi=aapcs binary-format=elf
        variant=release link=shared runtime-link=shared threading=multi threadapi=pthread
        visibility=hidden debug-symbols=off cxxstd=20
        # Last on every command line, so it wins over release's -O3.
        cxxflags=-O2 cflags=-O2
        -j"${F180_JOBS}" -q -d+2
    )
}

# ---------------------------------------------------------------------------------------------
# Configure, compile, install into the stage folder: runs under the shared build lock.
build_locked() {
    if [ ! -x "${B2}" ]; then
        f180_log "boost: building b2 (the build tool, for this machine) with the host's g++"
        (cd "${SRC_DIR}/tools/build/src/engine" && CC=gcc CXX=g++ ./build.sh gcc >"${BUILD_ROOT}/b2-engine.log" 2>&1) \
            || { tail -20 "${BUILD_ROOT}/b2-engine.log"; f180_log "boost: b2 did not build"; return 1; }
    fi
    write_b2_config
    b2_args
    rm -rf "${B2_BUILD}" "${STAGE}"
    f180_log "boost: compile ${BOOST_LIBS[*]} and install into ${STAGE} (-j${F180_JOBS}; log ${B2_LOG})"
    # b2 runs from the Boost tree (its own build); its output goes to the log.
    (cd "${SRC_DIR}" && "${B2}" "${B2_ARGS[@]}" \
        --prefix="${STAGE}" --libdir="${STAGE}/lib" --includedir="${STAGE}/include" install) \
        >"${B2_LOG}" 2>&1 || { tail -40 "${B2_LOG}"; f180_log "boost: b2 failed (log ${B2_LOG})"; return 1; }
}

# ---------------------------------------------------------------------------------------------
# After install: strip (keeping unstripped copies), then copy the stage into the prefix.
post_install() {
    local f
    mkdir -p "${UNSTRIPPED}"
    rm -f "${UNSTRIPPED}"/*.so
    for f in "${STAGE}"/lib/libboost_*.so; do
        cp -f "${f}" "${UNSTRIPPED}/"
        "${STRIP}" --strip-unneeded "${f}"
    done
    # b2's CMake package files find everything relative to themselves, but also carry the folder
    # they were installed to (the stage), used only when it exists and is the same folder through
    # a symlink. Drop that block: no build-machine path in the prefix, same result.
    for f in "${STAGE}"/lib/cmake/*/*-config.cmake; do
        sed -i '/^# If the computed and the original directories are symlink-equivalent, use original$/,/^endif()$/d' "${f}"
    done
    if grep -rlF "${STAGE}" "${STAGE}/lib/cmake"; then
        f180_log "boost: the stage folder is still named in the CMake files above"; return 1
    fi
    sync_into_prefix
    # The staged headers (146 MB) are now in the prefix; the stage keeps lib/ for the checks.
    rm -rf "${STAGE}/include"
}

# Copy the stage into the shared prefix. A file whose bytes did not change is left alone (its
# date too, so a rebuild of Boost does not make every FreeCAD object that includes a Boost header
# look out of date); a new or changed file is written next to its place and renamed over it (a
# compiler reading it meanwhile sees the old or the new file, never half of one); files an
# earlier run installed that this one does not are removed. Writes the new install manifest.
sync_into_prefix() {
    python3 -I - "${STAGE}" "${F180_PREFIX}" "${MANIFEST}" <<'EOF'
import filecmp, os, shutil, sys
stage, prefix, manifest = sys.argv[1:4]
new = []
for root, dirs, files in os.walk(stage):
    dirs.sort()
    for name in sorted(files):
        new.append(os.path.relpath(os.path.join(root, name), stage))
old = []
if os.path.exists(manifest):
    with open(manifest) as f:
        old = [line.rstrip("\n") for line in f if line.strip()]
copied = same = removed = 0
for rel in new:
    src, dst = os.path.join(stage, rel), os.path.join(prefix, rel)
    if os.path.isfile(dst) and not os.path.islink(dst) and filecmp.cmp(src, dst, shallow=False):
        same += 1
        continue
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".f180-new"
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)
    copied += 1
for rel in sorted(set(old) - set(new)):
    try:
        os.remove(os.path.join(prefix, rel))
        removed += 1
    except FileNotFoundError:
        pass
with open(manifest + ".new", "w") as f:
    f.write("".join(rel + "\n" for rel in new))
os.replace(manifest + ".new", manifest)
print(f"[Fission 180] boost: prefix updated: {copied} files written, {same} unchanged, "
      f"{removed} stale removed ({len(new)} installed; list: {manifest})")
EOF
}

# ---------------------------------------------------------------------------------------------
# Checks: what was built, compile flags, architecture, NEEDED, RUNPATH, SONAME, host paths.
check_install() {
    local bad=0 l f n dyn libs=()
    local allowed=" libc.so libm.so libdl.so liblog.so libandroid.so libz.so libEGL.so libGLESv2.so libGLESv3.so libc++_shared.so "

    # Exactly the libraries asked for: b2 pulls in dependencies on its own, so list what it made.
    for f in "${STAGE}"/lib/libboost_*.so; do libs+=("$(basename "${f}")"); done
    f180_log "boost: libraries built: ${libs[*]}"
    for l in "${BOOST_LIBS[@]}"; do
        [ -f "${STAGE}/lib/libboost_${l}.so" ] || { f180_log "boost: libboost_${l}.so missing"; bad=1; }
    done
    [ "${#libs[@]}" = "${#BOOST_LIBS[@]}" ] \
        || { f180_log "boost: b2 built more libraries than asked for (${libs[*]}): look at why"; bad=1; }
    local others
    others="$(find "${STAGE}/lib" -maxdepth 1 \( -name '*.a' -o -name '*.so.*' -o -type l \) -printf '%f ')"
    [ -z "${others}" ] || { f180_log "boost: static, versioned or symlinked libraries in the stage: ${others}"; bad=1; }

    # Compile flags, from b2's own command lines (-d+2): every compile ends its -O flags with -O2,
    # has the section and visibility flags and targets aarch64-linux-android29; every link has
    # --gc-sections. Compile lines are the ones with " -c -o ".
    local ncomp nlink
    ncomp="$(grep -c -- ' -c -o ' "${B2_LOG}" || true)"
    nlink="$(grep -c -- ' -shared ' "${B2_LOG}" || true)"
    if ! awk '/ -c -o / {
                n++; last = ""
                for (i = 1; i <= NF; i++) if ($i ~ /^-O[0-3sz]$/) last = $i
                if (last != "-O2" || $0 !~ / -ffunction-sections/ || $0 !~ / -fdata-sections/ \
                    || $0 !~ / -fvisibility=hidden/ || $0 !~ /aarch64-linux-android29-clang\+\+/) wrong++ }
              END { exit (n == 0 || wrong > 0) }' "${B2_LOG}"; then
        f180_log "boost: a compile command lacks -O2 (last), the section/visibility flags or the NDK compiler"; bad=1
    fi
    if ! awk '/ -shared / { n++; if ($0 !~ / -Wl,--gc-sections/ || $0 !~ / -Wl,--no-undefined( |$)/) wrong++ }
              END { exit (n == 0 || wrong > 0) }' "${B2_LOG}"; then
        f180_log "boost: a link command lacks --gc-sections or --no-undefined"; bad=1
    fi
    f180_log "boost: ${ncomp} compile commands (-O2 last, -ffunction-sections -fdata-sections, -fvisibility=hidden), ${nlink} links (--gc-sections)"

    for l in "${libs[@]}"; do
        f="${F180_PREFIX}/lib/${l}"
        f180_log "boost: checking ${f}"
        f180_check_elf "${f}"
        # Read the dynamic section once (no `cmd | grep -q` under pipefail).
        dyn="$("${READELF}" -d "${f}")"
        for n in $(awk '/NEEDED/ {gsub(/[\[\]]/, "", $NF); print $NF}' <<<"${dyn}"); do
            if [[ "${allowed}" != *" ${n} "* ]] && [ ! -f "${F180_PREFIX}/lib/${n}" ]; then
                f180_log "boost: ${l} NEEDED ${n} is neither an Android system library nor in the prefix"; bad=1
            fi
        done
        if grep -Eq 'RUNPATH|RPATH' <<<"${dyn}"; then
            f180_log "boost: ${l} has RUNPATH/RPATH: $(grep -E 'RUNPATH|RPATH' <<<"${dyn}")"; bad=1
        fi
        grep -q "SONAME.*\[${l//./\\.}\]" <<<"${dyn}" || { f180_log "boost: ${l}: SONAME is not ${l}"; bad=1; }
        if grep -a -q -e "${F180_REPO}" -e "${ANDROID_NDK_HOME}" -e "${SRC_DIR}" "${f}"; then
            f180_log "boost: build-machine path inside ${f}"; bad=1
        fi
        # Built for API 29 (the NDK writes the API level into .note.android.ident).
        "${READELF}" -n "${f}" | grep -q 'description data: 1d 00 00 00' \
            || { f180_log "boost: ${l} is not built for API 29"; bad=1; }
    done
    # Boost.Thread built without Chrono (pthread build), so it must not need libboost_chrono.
    if "${READELF}" -d "${F180_PREFIX}/lib/libboost_thread.so" | grep -q 'libboost_chrono'; then
        f180_log "boost: libboost_thread.so needs libboost_chrono.so"; bad=1
    fi
    # The CMake package files: relative paths only, nothing from this machine.
    if grep -rl -e "${F180_REPO}" -e "${ANDROID_NDK_HOME}" -e "/usr/" "${F180_PREFIX}/lib/cmake/Boost-${BOOST_VERSION}" \
        "${F180_PREFIX}"/lib/cmake/boost_*-"${BOOST_VERSION}"; then
        f180_log "boost: build-machine path in the CMake files above"; bad=1
    fi
    return "${bad}"
}

# ---------------------------------------------------------------------------------------------
# Link tests: Boost used the way FreeCAD uses it, compiled for the Quest (cannot run here).
write_check_program() {
    cat > "$1" <<'EOF'
// Fission 180: Boost link test, the way FreeCAD 1.1 uses the compiled Boost libraries.
#include <boost/date_time/posix_time/posix_time.hpp>   // App/Application.cpp:2956 (header-only)
#include <boost/program_options.hpp>                    // App/Application.cpp:2188 parseProgramOptions
#include <boost/regex.hpp>                              // 26 files in src/ (header-only in 1.86)
#include <boost/signals2.hpp>                           // 53 files in src/ (header-only)
#include <boost/thread/lock_guard.hpp>
#include <boost/thread/mutex.hpp>                       // Part Geometry.cpp, Sketcher Constraint.cpp
#include <boost/thread/thread.hpp>                      // salomesmesh SMESH_Mesh.cpp:230
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

namespace po = boost::program_options;

static boost::mutex counterMutex;
static int counter = 0;
static void bump() { boost::lock_guard<boost::mutex> lock(counterMutex); ++counter; }

int main(int argc, char** argv)
{
    int failures = 0;
    // program_options: options, positional arguments, config file, error across the library.
    po::options_description generic("Generic options");
    generic.add_options()
        ("version,v", "Prints version string")
        ("user-cfg,u", po::value<std::string>(), "User config file")
        ("module-path,M", po::value<std::vector<std::string>>()->composing(), "Additional module paths")
        ("run-test,t", po::value<std::string>()->implicit_value(""), "Run a given test case");
    po::options_description hidden("Hidden options");
    hidden.add_options()("input-file", po::value<std::vector<std::string>>(), "input file");
    po::options_description all;
    all.add(generic).add(hidden);
    po::positional_options_description pos;
    pos.add("input-file", -1);
    po::variables_map vm;
    try {
        po::store(po::command_line_parser(argc, argv).options(all).positional(pos).allow_unregistered().run(), vm);
        std::istringstream cfg("user-cfg = /tmp/user.cfg\n");
        po::store(po::parse_config_file(cfg, generic, true), vm);
        po::notify(vm);
    }
    catch (const po::error& e) {
        std::cerr << "program_options: " << e.what() << "\n";
        ++failures;
    }
    try {
        po::variables_map bad;
        const char* args[] = {"prog", "--user-cfg"};
        po::store(po::parse_command_line(2, args, generic), bad);
        ++failures;  // a missing argument must throw
    }
    catch (const po::invalid_command_line_syntax&) {
    }
    std::ostringstream help;
    help << generic;
    // thread: start, join, detach, mutex.
    boost::thread t1(bump), t2(bump);
    t1.join();
    t2.join();
    boost::thread t3(bump);
    t3.join();
    if (counter != 3) ++failures;
    // regex (header-only), date_time (header-only), signals2 (header-only).
    boost::regex re("^([A-Za-z_][A-Za-z0-9_]*)\\.([0-9]+)$");
    boost::smatch m;
    std::string s = "Sketch.12";
    if (!boost::regex_match(s, m, re) || m[2] != "12") ++failures;
    std::string when = boost::posix_time::to_simple_string(boost::posix_time::second_clock::local_time());
    boost::signals2::signal<void(int)> sig;
    int got = 0;
    sig.connect([&got](int v) { got = v; });
    sig(7);
    if (got != 7) ++failures;
    std::cout << "boost " << BOOST_LIB_VERSION << " ok=" << (failures == 0) << " " << when
              << " help=" << help.str().size() << "\n";
    return failures;
}
EOF
}

link_tests() {
    local t="${BUILD_ROOT}/linktest" dyn l
    rm -rf "${t}"; mkdir -p "${t}"
    write_check_program "${t}/boostcheck.cpp"

    # Link test 1: the NDK's clang++ directly, installed headers and libraries.
    "${CXX_ANDROID}" -std=c++20 -O2 -DBOOST_ALL_DYN_LINK -I"${F180_PREFIX}/include" "${t}/boostcheck.cpp" \
        -L"${F180_PREFIX}/lib" -lboost_program_options -lboost_thread -lboost_regex -lboost_date_time \
        -Wl,--no-undefined -o "${t}/boostcheck"
    f180_log "boost: link test program ${t}/boostcheck"
    f180_check_elf "${t}/boostcheck"
    dyn="$("${READELF}" -d "${t}/boostcheck")"
    for l in program_options thread; do
        grep -q "NEEDED.*\[libboost_${l}\.so\]" <<<"${dyn}" \
            || { f180_log "boost: link test does not need libboost_${l}.so"; return 1; }
    done

    # Link test 2: through CMake exactly as FreeCAD asks (SetupBoost.cmake, CMP0167 NEW as in
    # FreeCAD's CMakeLists.txt:25-26, so BoostConfig.cmake from this install is what answers).
    mkdir -p "${t}/cmake"
    cp "${t}/boostcheck.cpp" "${t}/cmake/boostcheck.cpp"
    cat > "${t}/cmake/CMakeLists.txt" <<'EOF'
cmake_minimum_required(VERSION 3.16)
if(POLICY CMP0167)
  cmake_policy(SET CMP0167 NEW)
endif()
project(f180_boost_linktest CXX)
set(CMAKE_CXX_STANDARD 20)
find_package(Boost 1.74 COMPONENTS program_options regex thread date_time REQUIRED)
message(STATUS "F180 Boost_VERSION=${Boost_VERSION}")
message(STATUS "F180 Boost_DIR=${Boost_DIR}")
message(STATUS "F180 Boost_INCLUDE_DIRS=${Boost_INCLUDE_DIRS}")
message(STATUS "F180 Boost_LIBRARIES=${Boost_LIBRARIES}")
foreach(c program_options regex thread date_time)
  get_target_property(_loc Boost::${c} IMPORTED_LOCATION_RELEASE)
  message(STATUS "F180 Boost::${c}=${_loc}")
endforeach()
add_executable(boostcheck boostcheck.cpp)
target_link_libraries(boostcheck PRIVATE ${Boost_LIBRARIES})
add_executable(boostcheck_asneeded boostcheck.cpp)
target_link_libraries(boostcheck_asneeded PRIVATE ${Boost_LIBRARIES})
target_link_options(boostcheck_asneeded PRIVATE -Wl,--as-needed)
EOF
    local out
    out="$(cmake -S "${t}/cmake" -B "${t}/cmake/build" "${F180_CMAKE_ARGS[@]}" 2>&1)" \
        || { echo "${out}"; f180_log "boost: CMake find_package(Boost ...) test failed to configure"; return 1; }
    sed -n 's/^-- F180 /    /p' <<<"${out}"
    # Every path CMake found (values starting with /) must be inside the prefix.
    if ! awk -v p="${F180_PREFIX}/" 'index($0, "-- F180 ") == 1 {
            v = substr($0, index($0, "=") + 1)
            if (substr(v, 1, 1) == "/" && index(v, p) != 1) bad = 1 }
          END { exit bad }' <<<"${out}"; then
        f180_log "boost: CMake test found Boost outside the prefix"; return 1
    fi
    cmake --build "${t}/cmake/build" -j "${F180_JOBS}" >/dev/null
    f180_check_elf "${t}/cmake/build/boostcheck" >/dev/null
    f180_log "boost: FreeCAD's way (\${Boost_LIBRARIES}, as linked today) needs:"
    "${READELF}" -d "${t}/cmake/build/boostcheck" | awk '/NEEDED/ {print "    " $NF}'
    f180_log "boost: the same with -Wl,--as-needed needs:"
    "${READELF}" -d "${t}/cmake/build/boostcheck_asneeded" | awk '/NEEDED/ {print "    " $NF}'
    f180_log "boost: link tests passed (NDK clang++; CMake find_package(Boost COMPONENTS program_options regex thread date_time))"
}

report_sizes() {
    local f
    f180_log "boost: sizes (bytes)"
    for f in "${STAGE}"/lib/libboost_*.so; do
        f="$(basename "${f}")"
        printf '    %-34s %9s installed (stripped)  %9s unstripped (build/boost/unstripped)\n' \
            "${f}" "$(stat -c %s "${F180_PREFIX}/lib/${f}")" "$(stat -c %s "${UNSTRIPPED}/${f}")"
    done
    printf '    %-34s %9s (%s files; build time only, not in the APK)\n' "headers (include/boost)" \
        "$(du -sb "${F180_PREFIX}/include/boost" | cut -f1)" "$(find "${F180_PREFIX}/include/boost" -type f | wc -l)"
    printf '    %-34s %9s\n' "CMake package files (lib/cmake)" \
        "$(du -cb "${F180_PREFIX}/lib/cmake/Boost-${BOOST_VERSION}" "${F180_PREFIX}"/lib/cmake/boost_*-"${BOOST_VERSION}" | tail -1 | cut -f1)"
}

# ---------------------------------------------------------------------------------------------
# All in one function, read whole before it runs (editing this file meanwhile cannot change a run).
main() {
    if [ "${1:-}" = "__locked" ]; then
        # Under the build lock: compile, and change the shared prefix (FreeCAD builds hold the
        # same lock while they read it).
        build_locked
        post_install
        return 0
    fi
    [ -z "${1:-}" ] || { f180_log "boost: unknown argument ${1} (FORCE=1 rebuilds)"; return 2; }

    if [ "${FORCE:-0}" != "1" ] && is_installed; then
        f180_log "boost ${BOOST_VERSION}: already installed in ${F180_PREFIX} (FORCE=1 rebuilds)"
        return 0
    fi

    f180_log "boost ${BOOST_VERSION}: building ${BOOST_LIBS[*]} for ${F180_ABI}, API ${F180_API}"
    rm -f "${STAMP}"
    mkdir -p "${SRC_ROOT}" "${BUILD_ROOT}"
    if [ ! -f "${SRC_DIR}/boost/version.hpp" ] || [ "${FORCE:-0}" = "1" ]; then
        prepare_sources
    else
        f180_fetch "${BOOST_URL}" "${TARBALL}" "${BOOST_SHA256}"
    fi
    f180_locked bash "${HERE}/build.sh" __locked
    check_install
    link_tests
    report_sizes
    stamp_text > "${STAMP}"
    f180_log "boost ${BOOST_VERSION}: done"
}

main "$@"; exit $?
