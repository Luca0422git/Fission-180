#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: gets Qt 6.8.3 for Android arm64-v8a, the matching host Qt 6.8.3 (Linux
# x86_64) and the official PySide6 / shiboken6 6.8.3 Android wheels (CPython 3.11, android_aarch64).
# Nothing is compiled here: it downloads (every file pinned by sha256), trims, strips and checks.
# Why: FreeCAD 1.1.4 / Fission are built with Qt 6.8.3 and PySide6 6.8.3 on CPython 3.11 today
# (pixi.lock: qt6-main-6.8.3-h75f3359_4, pyside6-6.8.3-py311h9053184_0, python-3.11.14), and Qt
# publishes Android builds of exactly that Qt and that PySide6, so the Quest runs the same Qt and
# the same bindings as the desktop. Cross-compiling FreeCAD needs a host Qt of the same version
# for moc, rcc, uic (also PySide's uic/rcc: --generator=python), lrelease and androiddeployqt.
#
# Where things go (never committed):
#   .fission180-cache/android/qt/6.8.3/android_arm64_v8a   Qt for Android (headers, libs, CMake)
#   .fission180-cache/android/qt/6.8.3/gcc_64              host Qt (aqt's folder name for linux_gcc_64)
#   .fission180-cache/android/wheels/                      the two Android wheels, as downloaded
#   .fission180-cache/android/prefix/arm64-v8a/lib/python3.11/site-packages/
#       PySide6/, shiboken6/                               the wheels, unpacked (see "bundled Qt")
#       shiboken6_generator/include/                       shiboken6's C++ headers (see below)
#   .fission180-cache/android/src/qt-pyside/archives/      Qt's .7z archives as downloaded
#                                                          (= the unstripped originals, kept: free)
#
# What is left out, and why it is safe:
#   Android Qt: only qtbase, qtsvg, qttools, qttranslations of the base package. Left out:
#     qtdeclarative (QML / Quick: FreeCAD links none of it, src/Mod/Start/Gui/CMakeLists.txt:107 is
#     commented out; Fission imports no QtQml/QtQuick) and every add-on (qt5compat: no Core5Compat
#     anywhere in FreeCAD's CMake; multimedia, webview, 3D, charts, ...: unused). qttools is kept
#     for QtUiTools (FreeCAD: cMake/FreeCAD_Helpers/SetupQt.cmake:19, PySide.QtUiTools).
#   Host Qt: qtbase, qtsvg, qttools, icu (host Qt6Core needs ICU). Left out: qtdeclarative,
#     qttranslations, qtwayland, debug symbols (nothing of the host Qt ships).
#   PySide6: the Android wheel is "standalone": it carries its own copy of Qt (PySide6/Qt/...).
#     The APK must hold exactly one Qt. The copy is compared file by file with the Android Qt
#     above; identical files and files of Qt modules not installed here are left out of
#     site-packages (the PySide6 modules for those Qt modules then do not load: FreeCAD and
#     Fission import none of them; the list is printed). If any file differs, the copy is kept
#     and the script says so (two different Qt builds: a decision for the coordinator).
#   shiboken6's C++ headers: Qt publishes no Android shiboken6_generator wheel, and FreeCAD's
#     Gui/PythonWrapper.cpp uses them (cMake/FindShiboken6.cmake looks in
#     site-packages/shiboken6_generator/include). They are taken from conda-forge's
#     pyside6-6.8.3-py311h9053184_0, the very package pixi.lock pins (same sha256): same source,
#     same version; the script checks that its PySide6 headers equal the Android wheel's.
#   Android libraries are stripped (llvm-strip --strip-unneeded; static archives --strip-debug):
#     dynamic symbols, Qt's plugin metadata and unwind tables stay.
#
# Downloads: the small files (Qt's Updates.xml and .sha256 files) come from download.qt.io
# itself; download.qt.io sends big files to a mirror. F180_QT_BASE (default
# https://download.qt.io) is where the big files come from; any official Qt mirror will do,
# since every file is checked against the sha256 pinned here, which were read from download.qt.io.
#
# Usage: tools/fission180/android/deps/qt-pyside/build.sh
#   FORCE=1          reinstall everything
#   F180_RECHECK=1   run the checks again on an existing install
#   F180_QT_BASE=URL mirror for the big downloads (a folder holding online/ and official_releases/)

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../common.sh
source "${HERE}/../common.sh"

QT_VER="6.8.3"
PY_VER="3.11"
F180_QT_BASE="${F180_QT_BASE:-https://download.qt.io}"
F180_QT_BASE="${F180_QT_BASE%/}"
QT_TRUSTED="https://download.qt.io"

QT_ROOT="${F180_ANDROID}/qt"
QT_A="${QT_ROOT}/${QT_VER}/android_arm64_v8a"
QT_H="${QT_ROOT}/${QT_VER}/gcc_64"
WHEELS="${F180_ANDROID}/wheels"
SITE="${F180_PREFIX}/lib/python${PY_VER}/site-packages"
SRC_ROOT="${F180_SRC}/qt-pyside"
ARCHIVES="${SRC_ROOT}/archives"
BUILD_ROOT="${F180_BUILD}/qt-pyside"
VENV="${F180_ANDROID}/venv"
PY="${VENV}/bin/python"
STAMP_QT="${QT_ROOT}/${QT_VER}/.f180-installed"
STAMP_PYSIDE="${SITE}/.f180-pyside-${QT_VER}-installed"
STAMP_CHECKED="${BUILD_ROOT}/checked.stamp"
QT_A_MANIFEST="${QT_ROOT}/${QT_VER}/android_arm64_v8a.orig.sha256"
LLVM_STRIP="${F180_LLVM}/bin/llvm-strip"
READELF="${F180_LLVM}/bin/llvm-readelf"
NDK_SYSLIB="${F180_LLVM}/sysroot/usr/lib/${F180_TRIPLE}/${F180_API}"

# ---------------------------------------------------------------------------------------------
# Pins. Qt archives: sha256 from <archive>.sha256 next to each archive on download.qt.io
# (online/qtsdkrepository/all_os/android/qt6_683/qt6_683_arm64_v8a/qt.qt6.683.android_arm64_v8a/ and
# online/qtsdkrepository/linux_x64/desktop/qt6_683/qt6_683/qt.qt6.683.linux_gcc_64/), read 2026-12-14.
# Package versions 6.8.3-0-202503201334 (Android) and 6.8.3-0-202503201345 (host), from Updates.xml.
QT_A_ARCHIVES=(qtbase qtsvg qttools qttranslations)
QT_H_ARCHIVES=(qtbase qtsvg qttools icu)
declare -A QT_PIN=(
    [android/qtbase-MacOS-MacOS_13-Clang-Android-Android_ANY-ARM64.7z]=83b195dc06e8543011c7a0abe4442789027bf110ba37d28dc2574d3401e537c1
    [android/qtsvg-MacOS-MacOS_13-Clang-Android-Android_ANY-ARM64.7z]=fc2ac1f7d76da0706a04e58a2f4d74bad79724b22118c5aea0b22fba8aa32e76
    [android/qttools-MacOS-MacOS_13-Clang-Android-Android_ANY-ARM64.7z]=29d18aefd363b405f7f6ed7763d791bb309f31ea623118fee3565e6cbc61b285
    [android/qttranslations-MacOS-MacOS_13-Clang-Android-Android_ANY-ARM64.7z]=2a906c8d5c4b2f20ec5050d42986b74edabc0a0127d986c0fe242b923eba3ddd
    [host/qtbase-Linux-RHEL_8_10-GCC-Linux-RHEL_8_10-X86_64.7z]=d8fe882cae71284a7ca906b70b42840376882fe96f22fce1ba5a7a70ceeec799
    [host/qtsvg-Linux-RHEL_8_10-GCC-Linux-RHEL_8_10-X86_64.7z]=e330eb3abed3e0b9c9a278da971ec67306969f35020a3d54350a6ee86d57983d
    [host/qttools-Linux-RHEL_8_10-GCC-Linux-RHEL_8_10-X86_64.7z]=a39477caa537743afb5575e5c65018a7d62e47ccf15a4e3444ecc43208ac1047
    [host/icu-linux-Rhel8.6-x86_64.7z]=a2543496e1280c6fa348e0791def5026d5bde9e5749d9fc2244866ab0bee8aed
)
# Wheels: sha256 from download.qt.io's .mirrorlist pages (MirrorBrain), read 2026-12-14.
# Android wheels on download.qt.io/official_releases/QtForPython/{pyside6,shiboken6}/ that day:
# 6.8.0, 6.8.0.1, 6.8.0.2, 6.8.1.1, 6.8.2, 6.8.2.1, 6.8.3, 6.9.0-6.9.3, 6.10.0-6.10.3 (cp311),
# 6.11.0-6.11.3 (cp311), 6.12.0-6.12.1 (cp310-abi3); none on PyPI.
PYSIDE_WHL="PySide6-6.8.3-6.8.3-cp311-cp311-android_aarch64.whl"
PYSIDE_SHA="fbb3c4572e2313010a5837635dd629b82622b3049966ec7de937e8aabd6706ff"
SHIBOKEN_WHL="shiboken6-6.8.3-6.8.3-cp311-cp311-android_aarch64.whl"
SHIBOKEN_SHA="dd19a61dc69d097b2283a842bd39295a40f2a1689dce854399edb233e27961a3"
# conda-forge pyside6 (shiboken6's headers only): url and sha256 as in pixi.lock.
CONDA_PYSIDE="pyside6-6.8.3-py311h9053184_0.conda"
CONDA_PYSIDE_URL="https://conda.anaconda.org/conda-forge/linux-64/${CONDA_PYSIDE}"
CONDA_PYSIDE_SHA="cdda9e0679b94f20de6456660ee219659795674428dee1b175ab56306601b5ca"

# PySide6 modules FreeCAD and Fission import (FreeCAD's PySide shims:
# cMake/FreeCAD_Helpers/SetupShibokenAndPyside.cmake:86-107; Fission: QtCore, QtWidgets, QtTest
# (tests only), QtGui, QtSvg, QtOpenGLWidgets, QtOpenGL) plus the Qt modules FreeCAD's C++ links.
PYSIDE_NEEDED=(QtCore QtGui QtWidgets QtSvg QtSvgWidgets QtUiTools QtNetwork QtOpenGL
               QtOpenGLWidgets QtPrintSupport QtXml QtConcurrent QtTest)
# Qt CMake components FreeCAD asks for (cMake/FreeCAD_Helpers/SetupQt.cmake:3-27, GUI build).
FREECAD_QT_COMPONENTS=(Core Concurrent Network Xml GuiTools SvgWidgets OpenGLWidgets OpenGL
                       PrintSupport Svg UiTools Widgets LinguistTools Test)
# The Android system libraries the brief allows without comment; any other NDK stub library
# (present in the NDK sysroot for API ${F180_API}) is allowed but listed.
CORE_SYSTEM_LIBS=" libc.so libm.so libdl.so liblog.so libandroid.so libz.so libEGL.so libGLESv2.so libGLESv3.so libc++_shared.so "

PROBLEMS=0
problem() { f180_log "PROBLEM: $*"; PROBLEMS=$((PROBLEMS + 1)); }

# The PySide6 headers of the Android wheel that are not the same as conda-forge's Linux 6.8.3 ones,
# by design (both inputs are pinned, so this list is fixed; measured 2026-12-17): QtGui's and
# QtOpenGL's type tables (SBK_..._IDX numbers: the Linux build wraps a few X11 classes the Android
# one has not, so the numbers after them shift; FreeCAD for Android compiles with the wheel's own
# headers), and the modules only the Android wheel has. Any other difference is a PROBLEM.
PYSIDE_HEADERS_OWN_TO_ANDROID=(
    QtGui/pyside6_qtgui_python.h QtOpenGL/pyside6_qtopengl_python.h
    QtBluetooth/pyside6_qtbluetooth_python.h QtHttpServer/pyside6_qthttpserver_python.h
    QtLocation/pyside6_qtlocation_python.h QtNetworkAuth/pyside6_qtnetworkauth_python.h
    QtNfc/pyside6_qtnfc_python.h QtPositioning/pyside6_qtpositioning_python.h
    QtRemoteObjects/pyside6_qtremoteobjects_python.h QtScxml/pyside6_qtscxml_python.h
    QtSensors/pyside6_qtsensors_python.h QtSerialBus/pyside6_qtserialbus_python.h
    QtSerialPort/pyside6_qtserialport_python.h QtStateMachine/pyside6_qtstatemachine_python.h
    QtTextToSpeech/pyside6_qttexttospeech_python.h
)
unexpected_header_differences() {
    local h out=""
    for h in $1; do
        [[ " ${PYSIDE_HEADERS_OWN_TO_ANDROID[*]} " == *" ${h} "* ]] || out="${out}${out:+ }${h}"
    done
    printf '%s' "${out}"
}
first_file() { local f; for f in "$@"; do [ -f "${f}" ] && { echo "${f}"; return 0; }; done; return 0; }

# Stamps: Qt is downloaded again only when its pins change, the wheels only when theirs (or Qt)
# change; the checks run again whenever this script, aqt's pins or common.sh change.
qt_stamp_text() {
    echo "qt ${QT_VER} android: ${QT_A_ARCHIVES[*]}; host: ${QT_H_ARCHIVES[*]}"
    local k
    for k in "${!QT_PIN[@]}"; do echo "${k} ${QT_PIN[${k}]}"; done | LC_ALL=C sort
}
pyside_stamp_text() {
    qt_stamp_text
    echo "${PYSIDE_WHL} ${PYSIDE_SHA} ${SHIBOKEN_WHL} ${SHIBOKEN_SHA} ${CONDA_PYSIDE_SHA} layout 1"
}
check_stamp_text() {
    pyside_stamp_text
    sha256sum "${HERE}/build.sh" "${HERE}/aqt-requirements.txt" "${HERE}/../common.sh" | cut -d' ' -f1
}
stamp_ok() { [ -f "$1" ] && [ "$(cat "$1")" = "$("$2")" ]; }

# ---------------------------------------------------------------------------------------------
# One request, no retries (a host the network refuses stays refused): can a big file on
# F180_QT_BASE be downloaded from here? If not, say where download.qt.io sends it.
qt_probe() {
    local url="$1" where
    if curl -fsSL --max-time 120 -r 0-0 -o /dev/null "${url}" 2>/dev/null; then
        return 0
    fi
    where="$(curl -fsSI --max-time 30 "${url}" 2>/dev/null \
        | awk 'tolower($1) == "location:" {print $2}' | tr -d '\r' | head -1 || true)"
    f180_log "cannot download ${url}"
    if [ -n "${where}" ]; then
        f180_log "  ${F180_QT_BASE} sends it to ${where}; this network refuses that host."
        f180_log "  Allow that host (environment Fission-180), or set F180_QT_BASE to an official Qt"
        f180_log "  mirror the network allows; every file is checked against the sha256 pinned here."
    fi
    return 1
}

# ---------------------------------------------------------------------------------------------
# aqtinstall in .fission180-cache/android/venv, every wheel pinned (aqt-requirements.txt).
setup_aqt() {
    if [ ! -x "${PY}" ]; then
        f180_log "creating ${VENV} (CPython 3.11)"
        /usr/bin/python3.11 -m venv "${VENV}"
    fi
    if [[ "$("${VENV}/bin/aqt" version 2>&1 || true)" != *"v3.3.0"* ]]; then
        f180_log "installing aqtinstall 3.3.0 (hash-pinned)"
        "${PY}" -m pip install --quiet --no-cache-dir --require-hashes --only-binary=:all: \
            -r "${HERE}/aqt-requirements.txt"
    fi
    mkdir -p "${BUILD_ROOT}"
    # aqt settings: big files from F180_QT_BASE only (aqt always picks a "fallback", so the
    # fallback is the same place: no round of other mirrors the network would refuse anyway);
    # hashes from download.qt.io; 2 downloads at a time; archives kept.
    cat > "${BUILD_ROOT}/aqt-settings.ini" <<EOF
[DEFAULTS]

[aqt]
concurrency : 2
baseurl : ${F180_QT_BASE}
7zcmd : 7z
print_stacktrace_on_error : False
always_keep_archives : True
archive_download_location : ${ARCHIVES}
min_module_size : 41

[requests]
connection_timeout : 10
response_timeout : 120
max_retries_on_connection_error : 2
retry_backoff : 2
max_retries_on_checksum_error : 1
max_retries_to_retrieve_hash : 3
hash_algorithm : sha256
INSECURE_NOT_FOR_PRODUCTION_ignore_hash : False

[mirrors]
trusted_mirrors :
    ${QT_TRUSTED}
blacklist :
fallbacks :
    ${F180_QT_BASE}
EOF
}

aqt_run() {  # aqt_run ARGS...: aqt with our settings, its output prefixed
    "${VENV}/bin/aqt" -c "${BUILD_ROOT}/aqt-settings.ini" "$@" 2>&1 \
        | sed -u 's/^/[Fission 180] aqt: /'
}

# Every kept archive in DIR (android|host) must be one of the pinned files, with its sha256.
verify_archives() {
    local kind="$1" f name want got n=0
    for f in "${ARCHIVES}/${kind}"/*.7z; do
        [ -f "${f}" ] || continue
        name="${kind}/$(basename "${f}")"
        want="${QT_PIN[${name}]:-}"
        [ -n "${want}" ] || { f180_log "unexpected archive ${f}"; return 1; }
        got="$(sha256sum "${f}" | cut -d' ' -f1)"
        [ "${got}" = "${want}" ] || { f180_log "sha256 mismatch for ${f}: ${got}"; return 1; }
        n=$((n + 1))
    done
    local expected=0 k
    for k in "${!QT_PIN[@]}"; do [[ "${k}" == "${kind}/"* ]] && expected=$((expected + 1)); done
    [ "${n}" -eq "${expected}" ] || { f180_log "${kind}: ${n} archives, expected ${expected}"; return 1; }
    f180_log "${kind} Qt archives: ${n} files, each matches its pinned sha256"
}

install_qt() {
    local probe
    probe="${F180_QT_BASE}/online/qtsdkrepository/all_os/android/qt6_683/qt6_683_arm64_v8a/qt.qt6.683.android_arm64_v8a/6.8.3-0-202503201334qtsvg-MacOS-MacOS_13-Clang-Android-Android_ANY-ARM64.7z"
    qt_probe "${probe}" || return 1
    rm -rf "${QT_ROOT:?}/${QT_VER}" "${ARCHIVES}"
    mkdir -p "${ARCHIVES}/host" "${ARCHIVES}/android" "${QT_ROOT}"
    f180_log "host Qt ${QT_VER} (linux_gcc_64): ${QT_H_ARCHIVES[*]}"
    aqt_run install-qt -O "${QT_ROOT}" linux desktop "${QT_VER}" linux_gcc_64 \
        --archives "${QT_H_ARCHIVES[@]}" --keep --archive-dest "${ARCHIVES}/host"
    f180_log "Qt ${QT_VER} for Android (android_arm64_v8a): ${QT_A_ARCHIVES[*]}"
    aqt_run install-qt -O "${QT_ROOT}" all_os android "${QT_VER}" android_arm64_v8a \
        --archives "${QT_A_ARCHIVES[@]}" --keep --archive-dest "${ARCHIVES}/android"
    verify_archives host
    verify_archives android
    [ -x "${QT_H}/libexec/moc" ] && [ -f "${QT_A}/lib/libQt6Core_arm64-v8a.so" ] \
        && [ -f "${QT_A}/lib/cmake/Qt6/qt.toolchain.cmake" ] \
        || { f180_log "Qt install incomplete"; return 1; }
    # sha256 of the Android Qt's binaries as Qt shipped them (before stripping): PySide6's
    # bundled Qt is compared with these.
    (cd "${QT_A}" && { find lib plugins jar -type f 2>/dev/null || true; } | LC_ALL=C sort \
        | xargs -d '\n' sha256sum) > "${QT_A_MANIFEST}"
    strip_tree "${QT_A}"
    qt_stamp_text > "${STAMP_QT}"
}

# ---------------------------------------------------------------------------------------------
fetch_wheels() {
    local qfp="${F180_QT_BASE}/official_releases/QtForPython"
    mkdir -p "${WHEELS}"
    if [ ! -f "${WHEELS}/${SHIBOKEN_WHL}" ] || [ ! -f "${WHEELS}/${PYSIDE_WHL}" ]; then
        qt_probe "${qfp}/shiboken6/${SHIBOKEN_WHL}" || return 1
    fi
    f180_fetch "${qfp}/shiboken6/${SHIBOKEN_WHL}" "${WHEELS}/${SHIBOKEN_WHL}" "${SHIBOKEN_SHA}"
    f180_fetch "${qfp}/pyside6/${PYSIDE_WHL}" "${WHEELS}/${PYSIDE_WHL}" "${PYSIDE_SHA}"
    f180_fetch "${CONDA_PYSIDE_URL}" "${SRC_ROOT}/conda/${CONDA_PYSIDE}" "${CONDA_PYSIDE_SHA}"
}

# Unpack (each archive into its own new folder), compare PySide6's bundled Qt with the Android
# Qt, install into site-packages. Runs before stripping, so the comparison sees original bytes.
install_pyside() {
    local stage="${SRC_ROOT}/unpacked"
    rm -rf "${stage}"
    mkdir -p "${stage}/pyside6" "${stage}/shiboken6" "${stage}/conda"
    "${PY}" -I - "${WHEELS}/${PYSIDE_WHL}" "${stage}/pyside6" <<'EOF'
import sys, zipfile
zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])   # drops absolute and ".." paths
EOF
    "${PY}" -I - "${WHEELS}/${SHIBOKEN_WHL}" "${stage}/shiboken6" <<'EOF'
import sys, zipfile
zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])
EOF
    # conda package: only include/shiboken6 and include/PySide6 (for the header comparison).
    "${PY}" -I - "${SRC_ROOT}/conda/${CONDA_PYSIDE}" "${stage}/conda" <<'EOF'
import io, sys, tarfile, zipfile
from backports import zstd
z = zipfile.ZipFile(sys.argv[1])
inner = [n for n in z.namelist() if n.startswith("pkg-") and n.endswith(".tar.zst")]
tar = tarfile.open(fileobj=io.BytesIO(zstd.decompress(z.read(inner[0]))))
members = [m for m in tar.getmembers()
           if m.name.startswith(("include/shiboken6/", "include/PySide6/")) and (m.isfile() or m.isdir())]
tar.extractall(sys.argv[2], members=members, filter="data")
print("[Fission 180] conda pyside6: %d header files" % sum(m.isfile() for m in members))
EOF
    [ -d "${stage}/pyside6/PySide6" ] && [ -d "${stage}/shiboken6/shiboken6" ] \
        || { f180_log "unexpected wheel layout"; return 1; }

    # PySide6 headers: every header the Android wheel has must equal conda-forge's (6.8.3, built
    # for Linux); conda-forge has more (modules not built for Android). Equal headers show the
    # two builds come from the same sources, so conda-forge's shiboken6 headers fit too.
    local hdr
    hdr="$("${PY}" -I - "${stage}/pyside6/PySide6/include" "${stage}/conda/include/PySide6" <<'EOF'
import filecmp, os, sys
wheel, conda = sys.argv[1:3]
same, diff, missing = 0, [], []
for root, _, files in os.walk(wheel):
    for n in files:
        rel = os.path.relpath(os.path.join(root, n), wheel)
        other = os.path.join(conda, rel)
        if not os.path.isfile(other):
            missing.append(rel)
        elif filecmp.cmp(os.path.join(wheel, rel), other, shallow=False):
            same += 1
        else:
            diff.append(rel)
print(same, len(diff), len(missing), " ".join(sorted(diff + missing)[:10]))
print(" ".join(sorted(diff + missing)))
EOF
)"
    local hdr_all
    hdr_all="$(sed -n 2p <<<"${hdr}")"
    hdr="$(sed -n 1p <<<"${hdr}")"
    local h_same h_diff h_missing h_list
    read -r h_same h_diff h_missing h_list <<<"${hdr}"
    if [ "${h_same}" -gt 0 ] && [ "${h_diff}" -eq 0 ] && [ "${h_missing}" -eq 0 ]; then
        f180_log "PySide6 headers: all ${h_same} in the Android wheel equal conda-forge 6.8.3's (so its shiboken6 headers fit)"
    elif [ "${h_same}" -gt 0 ] && [ -z "$(unexpected_header_differences "${hdr_all}")" ]; then
        f180_log "PySide6 headers: ${h_same} equal; the ${h_diff} that differ and the ${h_missing} only in the Android wheel are the expected ones (PYSIDE_HEADERS_OWN_TO_ANDROID: type tables, Android-only modules)"
    else
        problem "PySide6 headers: ${h_same} equal, ${h_diff} differ, ${h_missing} only in the Android wheel; unexpected: $(unexpected_header_differences "${hdr_all}")"
    fi

    # PySide6's bundled Qt vs the Android Qt.
    mkdir -p "${BUILD_ROOT}"
    local verdict
    verdict="$("${PY}" -I - "${stage}/pyside6/PySide6/Qt" "${QT_A_MANIFEST}" "${BUILD_ROOT}/bundled-qt.tsv" <<'EOF'
import hashlib, os, sys
bundled, manifest, report = sys.argv[1:4]
qt = {}
with open(manifest) as f:
    for line in f:
        digest, rel = line.rstrip("\n").split("  ", 1)
        qt[rel] = digest
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()
rows, same, diff, extra = [], 0, 0, 0
if os.path.isdir(bundled):
    for root, _, files in os.walk(bundled):
        for n in sorted(files):
            p = os.path.join(root, n)
            rel = os.path.relpath(p, bundled)
            if rel not in qt:
                state = "not-in-android-qt"; extra += 1
            elif sha(p) == qt[rel]:
                state = "identical"; same += 1
            else:
                state = "DIFFERENT"; diff += 1
            rows.append((state, rel, os.path.getsize(p)))
with open(report, "w") as f:
    for r in rows:
        f.write("%s\t%s\t%d\n" % r)
print("%d %d %d %d" % (same, diff, extra, sum(r[2] for r in rows)))
EOF
)"
    local same diff extra bytes
    read -r same diff extra bytes <<<"${verdict}"
    f180_log "PySide6's bundled Qt: ${same} files identical to the Android Qt, ${diff} different, ${extra} not in it (${bytes} bytes; list: ${BUILD_ROOT}/bundled-qt.tsv)"
    if [ "${extra}" -gt 0 ]; then
        awk -F'\t' '$1 == "not-in-android-qt" && $2 ~ /^lib\/libQt6/ {sub(/^lib\//, "", $2); print $2}' \
            "${BUILD_ROOT}/bundled-qt.tsv" | sed 's/^/[Fission 180]   left out (module not installed): /' \
            | head -40 || true
    fi

    rm -rf "${SITE}/PySide6" "${SITE}/shiboken6" "${SITE}/shiboken6_generator" \
        "${SITE}"/PySide6-*.dist-info "${SITE}"/shiboken6-*.dist-info "${STAMP_PYSIDE}"
    mkdir -p "${SITE}"
    cp -a "${stage}/shiboken6/." "${SITE}/"
    cp -a "${stage}/pyside6/." "${SITE}/"
    if [ "${diff}" -eq 0 ]; then
        rm -rf "${SITE}/PySide6/Qt"
        f180_log "PySide6/Qt left out of site-packages: the Android Qt is the one copy of Qt"
    else
        problem "PySide6 bundles a Qt that differs from the Android Qt in ${diff} files: kept both; one must go"
    fi
    mkdir -p "${SITE}/shiboken6_generator/include"
    cp -a "${stage}/conda/include/shiboken6/." "${SITE}/shiboken6_generator/include/"
    f180_log "PySide6 + shiboken6 ${QT_VER} in ${SITE}"
}

# ---------------------------------------------------------------------------------------------
android_files() {  # every aarch64 ELF shared library under the given folders
    local f
    while IFS= read -r -d '' f; do
        [[ "$(file -b "${f}")" == *"ARM aarch64"* ]] && printf '%s\n' "${f}"
    done < <(find "$@" -type f \( -name '*.so' -o -name '*.so.*' \) -print0 2>/dev/null)
    return 0
}

# strip_tree DIR: shared libraries --strip-unneeded (dynamic symbols, Qt's plugin metadata and
# unwind tables stay), static archives --strip-debug (their symbols are needed for linking).
strip_tree() {
    local before after f
    before="$(du -sb "$1" | cut -f1)"
    while IFS= read -r f; do
        "${LLVM_STRIP}" --strip-unneeded "${f}"
    done < <(android_files "$1")
    while IFS= read -r -d '' f; do
        "${LLVM_STRIP}" --strip-debug "${f}"
    done < <(find "$1" -type f -name '*.a' -print0)
    after="$(du -sb "$1" | cut -f1)"
    f180_log "stripped $(basename "$1"): ${before} -> ${after} bytes"
}

# ---------------------------------------------------------------------------------------------
# Checks: aarch64 + Android (the NDK's .note.android.ident: API level, NDK), NEEDED, RUNPATH.
check_android_libs() {
    local f n bad=0 others="" py_pending="" rp unused_parts=0
    local -a files
    mapfile -t files < <(android_files "${QT_A}" "${SITE}")
    f180_log "checking ${#files[@]} Android shared libraries"
    for f in "${files[@]}"; do
        f180_check_elf "${f}" >/dev/null || { problem "not aarch64: ${f}"; bad=1; }
    done
    # Static archives: every member aarch64.
    local machines
    while IFS= read -r -d '' f; do
        machines="$("${READELF}" -h "${f}" 2>/dev/null | awk '/Machine:/ {print $2}' | sort -u | tr '\n' ' ')"
        [ "${machines}" = "AArch64 " ] || problem "static archive ${f}: members for ${machines:-nothing}"
    done < <(find "${QT_A}" "${SITE}" -type f -name '*.a' -print0)
    # Android note: which API level and NDK each library was built for.
    "${PY}" -I - "${files[@]}" <<'EOF'
import collections, struct, sys
def note(path):
    with open(path, "rb") as f:
        d = f.read()
    if d[:4] != b"\x7fELF" or d[4] != 2:
        return ("not ELF64", "", "")
    shoff, = struct.unpack_from("<Q", d, 0x28)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", d, 0x3A)
    def sh(i):
        return struct.unpack_from("<IIQQQQIIQQ", d, shoff + i * shentsize)
    stroff = sh(shstrndx)[4]
    for i in range(shnum):
        name, typ, _, _, off, size, *_ = sh(i)
        end = d.index(b"\0", stroff + name)
        if d[stroff + name:end] == b".note.android.ident":
            namesz, descsz, _ = struct.unpack_from("<III", d, off)
            desc = d[off + 12 + ((namesz + 3) & ~3):][:descsz]
            api, = struct.unpack_from("<I", desc, 0)
            ndk = desc[4:68].split(b"\0")[0].decode() if descsz >= 68 else "?"
            build = desc[68:132].split(b"\0")[0].decode() if descsz >= 132 else "?"
            return api, ndk, build
    return ("no Android note", "", "")
groups = collections.defaultdict(list)
for p in sys.argv[1:]:
    groups[note(p)].append(p)
for k, v in sorted(groups.items(), key=lambda kv: -len(kv[1])):
    print("[Fission 180]   built for Android API %s with NDK %s %s: %d libraries (e.g. %s)"
          % (k[0], k[1], k[2], len(v), v[0].rsplit("/", 1)[-1]))
EOF
    # NEEDED: Android system libraries, libc++_shared.so, Qt / PySide / prefix libraries, libpython.
    local -A known=()
    while IFS= read -r n; do known["${n}"]=1; done < <(
        for f in "${files[@]}"; do basename "${f}"; done
        find "${F180_PREFIX}/lib" -maxdepth 1 -name 'lib*.so' -printf '%f\n' 2>/dev/null)
    for f in "${files[@]}"; do
        while IFS= read -r n; do
            if [[ "${CORE_SYSTEM_LIBS}" == *" ${n} "* ]] || [ -n "${known[${n}]:-}" ]; then
                continue
            elif [ -f "${NDK_SYSLIB}/${n}" ]; then
                [[ " ${others} " == *" ${n} "* ]] || others="${others} ${n}"
            elif [ "${n}" = "libpython${PY_VER}.so" ]; then
                py_pending="yes"
            elif [[ "${n}" == libQt6* ]] && { [[ "${f}" == "${SITE}/PySide6/"* ]] || [[ "${f}" == "${QT_A}/plugins/designer/"* ]]; }; then
                # A PySide6 module or a Qt Designer plugin for a Qt part Fission does not install
                # (3D, Qml, Charts, Bluetooth ...): nothing loads them. check_pyside_modules names
                # them and makes it a PROBLEM when a module FreeCAD / Fission needs lacks its Qt.
                # (Until 2026-12-17 each of them was a PROBLEM: 54 lines, and this step failed on
                # every run, also on the build machine that made the APKs.)
                unused_parts=$((unused_parts + 1))
            else
                problem "$(basename "${f}") needs ${n}, which is neither an Android system library nor installed"
            fi
        done < <("${READELF}" -d "${f}" | awk '/\(NEEDED\)/ {gsub(/[\[\]]/, "", $NF); print $NF}')
        rp="$("${READELF}" -d "${f}" | awk '/\((RUNPATH|RPATH)\)/ {print $NF}' | tr -d '[]')"
        if [ -n "${rp}" ]; then
            echo "${rp}" >> "${BUILD_ROOT}/runpaths.txt"
            if [[ ":${rp}" == *":/"* ]]; then
                problem "$(basename "${f}") has a host path in its RUNPATH: ${rp}"
            fi
        fi
    done
    [ -z "${others}" ] || f180_log "  other Android system libraries needed (NDK stubs for API ${F180_API}):${others}"
    [ "${unused_parts}" -eq 0 ] || f180_log "  ${unused_parts} Qt libraries not installed are needed only by PySide6 modules and Designer plugins for Qt parts Fission does not use (below)"
    if [ -n "${py_pending}" ]; then
        if [ -f "${F180_PREFIX}/lib/libpython${PY_VER}.so" ]; then
            f180_log "  libpython${PY_VER}.so: found in the prefix"
        else
            f180_log "  libpython${PY_VER}.so: needed by PySide6/shiboken6, comes from the Python dependency (not in the prefix yet)"
        fi
    fi
    if [ -f "${BUILD_ROOT}/runpaths.txt" ]; then
        f180_log "  RUNPATHs present: $(sort -u "${BUILD_ROOT}/runpaths.txt" | tr '\n' ' ')"
        rm -f "${BUILD_ROOT}/runpaths.txt"
    fi
}

# Each PySide6 module: which Qt libraries and libpython it needs, and whether they are here.
check_pyside_modules() {
    local m f n missing line usable=0 unusable=0
    f180_log "PySide6 / shiboken6 libraries and what they need:"
    for f in "${SITE}"/shiboken6/*.so "${SITE}"/PySide6/libpyside6*.so; do
        [ -f "${f}" ] || continue
        f180_log "  $(basename "${f}"): $("${READELF}" -d "${f}" | awk '/\(NEEDED\)/ {gsub(/[\[\]]/, "", $NF); printf "%s ", $NF}')"
    done
    for f in "${SITE}"/PySide6/Qt*.so; do
        [ -f "${f}" ] || continue
        m="$(basename "${f}")"; m="${m%%.*}"
        missing=""
        while IFS= read -r n; do
            [[ "${n}" == libQt6* ]] || continue
            [ -f "${QT_A}/lib/${n}" ] || missing="${missing} ${n}"
        done < <("${READELF}" -d "${f}" | awk '/\(NEEDED\)/ {gsub(/[\[\]]/, "", $NF); print $NF}')
        if [ -z "${missing}" ]; then
            usable=$((usable + 1))
        else
            unusable=$((unusable + 1))
            line="${line:-}${line:+, }${m}"
            if [[ " ${PYSIDE_NEEDED[*]} " == *" ${m} "* ]]; then
                problem "PySide6.${m} is needed but its Qt is not installed:${missing}"
            fi
        fi
    done
    f180_log "  PySide6 modules that load with this Qt: ${usable}; that do not (their Qt module is not installed): ${unusable}${line:+ (${line})}"
    local absent=""
    for m in "${PYSIDE_NEEDED[@]}"; do
        ls "${SITE}/PySide6/${m}".*so >/dev/null 2>&1 || absent="${absent} ${m}"
    done
    if [ -z "${absent}" ]; then
        f180_log "  needed by FreeCAD / Fission, all in the wheel: ${PYSIDE_NEEDED[*]}"
    else
        problem "PySide6 modules FreeCAD / Fission need that the Android wheel lacks:${absent}"
    fi
}

check_host_tools() {
    local t out flag
    for t in libexec/moc libexec/rcc libexec/uic bin/lrelease; do
        flag="-v"; [ "${t}" = "bin/lrelease" ] && flag="-version"
        if out="$("${QT_H}/${t}" "${flag}" 2>&1)"; then
            f180_log "  host ${t##*/}: $(head -1 <<<"${out}")"
        else
            problem "host ${t} does not run: $(head -1 <<<"${out}")"
        fi
    done
    # androiddeployqt --help exits 1 by design; it runs if it prints its syntax.
    out="$("${QT_H}/bin/androiddeployqt" --help 2>&1 || true)"
    if [[ "${out}" == *"Syntax:"* ]]; then
        f180_log "  host androiddeployqt: runs"
    else
        problem "host androiddeployqt does not run: $(head -1 <<<"${out}")"
    fi
    f180_log "  Android qmake: QT_VERSION=$("${QT_A}/bin/qmake" -query QT_VERSION 2>/dev/null || echo '?')," \
        "QT_HOST_PREFIX=$("${QT_A}/bin/qmake" -query QT_HOST_PREFIX 2>/dev/null || echo '?')"
}

# ---------------------------------------------------------------------------------------------
# Link tests. 1: plain NDK clang++ against QtCore (an executable: everything must resolve).
# 2: CMake through Qt's own toolchain file, with every Qt component FreeCAD asks for, host
#    moc / uic / rcc (AUTOMOC, AUTOUIC, AUTORCC as FreeCAD uses them) and Qt6::GuiPrivate.
# 3: shiboken6 + PySide6 C++ API (as FreeCAD's PythonWrapper.cpp), if Python's headers are in
#    the prefix (the Python dependency installs them).
link_tests() {
    local t="${BUILD_ROOT}/linktest" out
    rm -rf "${t}"
    mkdir -p "${t}/qt/src"
    cat > "${t}/qtcore.cpp" <<'EOF'
#include <QtCore/QString>
#include <QtCore/QtGlobal>
int main() { return QString::fromLatin1(qVersion()).isEmpty() ? 1 : 0; }
EOF
    "${CXX_ANDROID}" -std=c++17 -O2 -fPIC -ffunction-sections -fdata-sections \
        -I"${QT_A}/include" -I"${QT_A}/include/QtCore" "${t}/qtcore.cpp" \
        -L"${QT_A}/lib" -lQt6Core_arm64-v8a -Wl,--gc-sections -o "${t}/qtcore-probe" 2> "${t}/qtcore.log" \
        || { problem "link test 1 (NDK clang++ + QtCore) failed:"; head -10 "${t}/qtcore.log" | sed 's/^/[Fission 180]   /'; return 0; }
    f180_log "link test 1 (NDK clang++, QtCore): ok; needs $("${READELF}" -d "${t}/qtcore-probe" | awk '/\(NEEDED\)/ {gsub(/[\[\]]/, "", $NF); printf "%s ", $NF}')"

    cat > "${t}/qt/src/CMakeLists.txt" <<EOF
cmake_minimum_required(VERSION 3.22)
project(f180_qt_probe LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_AUTOMOC ON)
set(CMAKE_AUTOUIC ON)
set(CMAKE_AUTORCC ON)
foreach(c IN ITEMS ${FREECAD_QT_COMPONENTS[*]})
    find_package(Qt6 REQUIRED COMPONENTS \${c})
endforeach()
add_library(f180_qt_probe SHARED probe.cpp probe.ui probe.qrc)
target_compile_options(f180_qt_probe PRIVATE -ffunction-sections -fdata-sections)
target_link_options(f180_qt_probe PRIVATE -Wl,--gc-sections -Wl,--no-undefined)
target_link_libraries(f180_qt_probe PRIVATE Qt6::Core Qt6::Concurrent Qt6::Network Qt6::Xml
    Qt6::Gui Qt6::GuiPrivate Qt6::Widgets Qt6::OpenGL Qt6::OpenGLWidgets Qt6::PrintSupport
    Qt6::Svg Qt6::SvgWidgets Qt6::UiTools)
EOF
    cat > "${t}/qt/src/probe.cpp" <<'EOF'
#include <QtConcurrent/QtConcurrent>
#include <QtGui/private/qguiapplication_p.h>
#include <QtNetwork/QNetworkAccessManager>
#include <QtOpenGL/QOpenGLShaderProgram>
#include <QtOpenGLWidgets/QOpenGLWidget>
#include <QtPrintSupport/QPrinterInfo>
#include <QtSvg/QSvgRenderer>
#include <QtSvgWidgets/QSvgWidget>
#include <QtUiTools/QUiLoader>
#include <QtWidgets/QApplication>
#include <QtXml/QDomDocument>
#include "ui_probe.h"
class F180Probe : public QObject {
    Q_OBJECT
public:
    Q_SIGNAL void pinged(int);
};
extern "C" __attribute__((visibility("default"))) int f180_qt_probe(int argc, char **argv)
{
    QApplication app(argc, argv);
    QWidget w;
    Ui::Probe ui;
    ui.setupUi(&w);
    QUiLoader loader;
    QSvgRenderer svg(QStringLiteral(":/probe.svg"));
    QSvgWidget svgw;
    QOpenGLWidget gl;
    QDomDocument doc;
    QNetworkAccessManager net;
    F180Probe probe;
    int n = QtConcurrent::run([] { return 1; }).result();
#if QT_CONFIG(printer)
    n += int(QPrinterInfo::availablePrinters().size());  // FreeCAD prints and exports PDF with QPrinter
#else
#warning "F180-NO-QPRINTER: this Qt has no QPrinter (QT_CONFIG(printer) off)"
#endif
    return n + (QGuiApplicationPrivate::instance() ? 0 : 1) + (svg.isValid() ? 0 : 1);
}
#include "probe.moc"
EOF
    cat > "${t}/qt/src/probe.ui" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<ui version="4.0"><class>Probe</class>
 <widget class="QWidget" name="Probe"><layout class="QVBoxLayout" name="l">
  <item><widget class="QLabel" name="label"><property name="text"><string>Fission 180</string></property></widget></item>
 </layout></widget><resources/><connections/></ui>
EOF
    cat > "${t}/qt/src/probe.qrc" <<'EOF'
<RCC><qresource prefix="/"><file>probe.svg</file></qresource></RCC>
EOF
    echo '<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"><rect width="4" height="4"/></svg>' \
        > "${t}/qt/src/probe.svg"
    if cmake -S "${t}/qt/src" -B "${t}/qt/build" -G Ninja \
            -DCMAKE_TOOLCHAIN_FILE="${QT_A}/lib/cmake/Qt6/qt.toolchain.cmake" \
            -DQT_CHAINLOAD_TOOLCHAIN_FILE="${F180_TOOLCHAIN}" -DQT_HOST_PATH="${QT_H}" \
            -DANDROID_NDK_ROOT="${ANDROID_NDK_HOME}" -DANDROID_SDK_ROOT="${ANDROID_HOME}" \
            -DANDROID_ABI="${F180_ABI}" -DANDROID_PLATFORM="android-${F180_API}" \
            -DANDROID_STL=c++_shared -DCMAKE_BUILD_TYPE=Release > "${t}/qt/configure.log" 2>&1 \
       && cmake --build "${t}/qt/build" -j "${F180_JOBS}" > "${t}/qt/build.log" 2>&1; then
        out="$(find "${t}/qt/build" -maxdepth 1 -name 'lib*.so' -print -quit)"
        if grep -q "F180-NO-QPRINTER" "${t}/qt/build.log"; then
            f180_log "  note for the FreeCAD build: Qt for Android has no QPrinter (QT_CONFIG(printer) off); FreeCAD's printing / PDF export code needs guards"
        fi
        f180_log "link test 2 (CMake + Qt toolchain, ${#FREECAD_QT_COMPONENTS[@]} components, moc/uic/rcc, GuiPrivate): ok;" \
            "$(basename "${out}") needs $("${READELF}" -d "${out}" | awk '/\(NEEDED\)/ {gsub(/[\[\]]/, "", $NF); printf "%s ", $NF}')"
    else
        problem "link test 2 (CMake + Qt toolchain) failed: ${t}/qt/configure.log, build.log"
        tail -15 "${t}/qt/configure.log" "${t}/qt/build.log" 2>/dev/null | sed 's/^/[Fission 180]   /'
    fi

    local pyinc="${F180_PREFIX}/include/python${PY_VER}"
    if [ ! -f "${pyinc}/Python.h" ]; then
        f180_log "link test 3 (shiboken6 + PySide6 C++): skipped, no Python headers in the prefix yet"
        return 0
    fi
    cat > "${t}/pyside.cpp" <<'EOF'
// The shiboken6 / PySide6 calls FreeCAD's src/Gui/PythonWrapper.cpp makes.
#include <sbkversion.h>
#include <basewrapper.h>
#include <sbkconverter.h>
#include <sbkmodule.h>
#include <shiboken.h>
#include <pyside.h>
#include <QtCore/QObject>
static_assert(SHIBOKEN_MAJOR_VERSION == 6 && SHIBOKEN_MINOR_VERSION == 8, "shiboken 6.8 headers");
extern "C" __attribute__((visibility("default"))) PyObject *f180_wrap(QObject *o)
{
    Shiboken::AutoDecRef mod(Shiboken::Module::import("PySide6.QtCore"));
    if (mod.isNull())
        return nullptr;
    auto *types = Shiboken::Module::getTypes(mod);
    SbkConverter *conv = Shiboken::Conversions::getConverter("QVariant");
    PyTypeObject *type = Shiboken::Conversions::getPythonTypeObject("QObject*");
    if (!types || !conv || !type)
        return nullptr;
    return Shiboken::Object::newObject(type, o, false, false, "QObject");
}
EOF
    local shib pys pylib=()
    shib="$(first_file "${SITE}"/shiboken6/libshiboken6*.so)"
    pys="$(first_file "${SITE}"/PySide6/libpyside6.*so)"
    if [ -z "${shib}" ] || [ -z "${pys}" ]; then
        problem "link test 3: no libshiboken6 / libpyside6 in ${SITE}"
        return 0
    fi
    if [ -f "${F180_PREFIX}/lib/libpython${PY_VER}.so" ]; then
        pylib=(-L"${F180_PREFIX}/lib" -lpython${PY_VER})
    fi
    if "${CXX_ANDROID}" -std=c++17 -O2 -fPIC -shared -I"${pyinc}" \
            -I"${SITE}/shiboken6_generator/include" -I"${SITE}/PySide6/include" \
            -I"${QT_A}/include" -I"${QT_A}/include/QtCore" "${t}/pyside.cpp" \
            "${shib}" "${pys}" -L"${QT_A}/lib" -lQt6Core_arm64-v8a "${pylib[@]}" \
            -o "${t}/libpyside-probe.so" 2> "${t}/pyside.log"; then
        f180_log "link test 3 (shiboken6 + PySide6 C++ API): ok"
    else
        problem "link test 3 (shiboken6 + PySide6 C++ API) failed: ${t}/pyside.log"
        head -15 "${t}/pyside.log" | sed 's/^/[Fission 180]   /'
    fi
}

report_sizes() {
    local f
    f180_log "sizes:"
    f180_log "  downloads: Qt archives $(du -sh "${ARCHIVES}" | cut -f1), wheels $(du -sh "${WHEELS}" | cut -f1)" \
        "(PySide6 $(du -h "${WHEELS}/${PYSIDE_WHL}" | cut -f1), shiboken6 $(du -h "${WHEELS}/${SHIBOKEN_WHL}" | cut -f1))"
    f180_log "  installed: Android Qt $(du -sh "${QT_A}" | cut -f1) (lib/ $(du -sh "${QT_A}/lib" | cut -f1)," \
        "plugins/ $(du -sh "${QT_A}/plugins" 2>/dev/null | cut -f1)), host Qt $(du -sh "${QT_H}" | cut -f1)," \
        "PySide6 $(du -sh "${SITE}/PySide6" | cut -f1), shiboken6 $(du -sh "${SITE}/shiboken6" | cut -f1)"
    # What FreeCAD's Qt costs in the APK: the libraries of FREECAD_QT_COMPONENTS (stripped).
    local total=0 sz
    for f in Core Gui Widgets Network Xml Concurrent OpenGL OpenGLWidgets PrintSupport Svg SvgWidgets UiTools; do
        sz="$(stat -c %s "${QT_A}/lib/libQt6${f}_arm64-v8a.so" 2>/dev/null || echo 0)"
        total=$((total + sz))
        f180_log "    libQt6${f}_arm64-v8a.so: ${sz} bytes"
    done
    f180_log "  Qt libraries FreeCAD links, together: ${total} bytes (stripped)"
    total=0
    for f in "${PYSIDE_NEEDED[@]}"; do
        sz="$(stat -c %s "${SITE}/PySide6/${f}".*so 2>/dev/null | head -1 || echo 0)"
        total=$((total + ${sz:-0}))
    done
    sz="$(du -cb "${SITE}"/PySide6/libpyside6.*so "${SITE}"/shiboken6/*.so 2>/dev/null | tail -1 | cut -f1 || true)"
    f180_log "  PySide6 modules FreeCAD / Fission import: ${total} bytes, + libpyside6 / shiboken6: ${sz:-0} bytes (stripped)"
}

# ---------------------------------------------------------------------------------------------
main() {
    mkdir -p "${BUILD_ROOT}" "${SRC_ROOT}"
    if [ "${FORCE:-0}" = "1" ]; then
        rm -f "${STAMP_QT}" "${STAMP_PYSIDE}" "${STAMP_CHECKED}"
    fi
    if stamp_ok "${STAMP_QT}" qt_stamp_text && stamp_ok "${STAMP_PYSIDE}" pyside_stamp_text \
            && stamp_ok "${STAMP_CHECKED}" check_stamp_text && [ "${F180_RECHECK:-0}" != "1" ]; then
        f180_log "Qt ${QT_VER} (Android + host) and PySide6 ${QT_VER}: already installed and checked"
        return 0
    fi
    setup_aqt
    if ! stamp_ok "${STAMP_QT}" qt_stamp_text; then
        install_qt
    else
        f180_log "Qt ${QT_VER} (Android + host): already installed"
    fi
    if ! stamp_ok "${STAMP_PYSIDE}" pyside_stamp_text; then
        fetch_wheels
        install_pyside
        strip_tree "${SITE}/PySide6"
        strip_tree "${SITE}/shiboken6"
        pyside_stamp_text > "${STAMP_PYSIDE}"
    else
        f180_log "PySide6 / shiboken6 ${QT_VER}: already installed"
    fi
    f180_log "checks:"
    check_host_tools
    check_android_libs
    check_pyside_modules
    link_tests
    report_sizes
    if [ "${PROBLEMS}" -gt 0 ]; then
        f180_log "${PROBLEMS} problem(s): see the PROBLEM lines above"
        return 1
    fi
    check_stamp_text > "${STAMP_CHECKED}"
    f180_log "Qt ${QT_VER} for Android + host Qt ${QT_VER} + PySide6/shiboken6 ${QT_VER}: installed and checked"
}

main "$@"
