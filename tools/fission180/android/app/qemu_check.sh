#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest (W4b, app shell): the built APK's Python on Android's real C library
# and linker, before a headset.
#
#   tools/fission180/android/app/qemu_check.sh [APK]   (default: .fission180-cache/android/apk/fission180-python-qt.apk)
#   F180_QEMU_ROOT=<Android system root>  (default: Android 10's, below; qemu_root_34.sh makes Android 14's)
#   F180_QEMU_WORK=<work folder>          (default: .fission180-cache/android/app-shell/qemu-check[-fission];
#                                          emptied first: give each run of a different root its own)
#
# For the Fission APK (it holds libfission180_app.so) it then runs the APK's own FreeCAD + Fission
# the way the app loads them: first, each on its own, the libraries Qt's loader loads before main()
# (libc++_shared, the APK's qt_libs, the platform plugin, libFission180_arm64-v8a.so), then
# libfission180_app.so with one dlopen() (load group 1: FreeCAD's core libraries), then FreeCAD
# without a window (FreeCAD's MainCmd.cpp main, built into that library), whose Python loads group 2
# (libfission180_mods.so: every module, Fission180XR, pivy) at the first module import, running
# python/f180_fission_qemu.py: FreeCAD's home found by the app's readlink, Python from the layout,
# Part / PartDesign / Sketcher / Mesh / MeshPart / Import / ... imported, a box (12000 mm3), a fillet,
# a cut, a sketch solved, a pad, STEP and STL round trips, a document saved and opened, Materials,
# a ShapeString and a Coin SoText3 through FreeType, numpy, PySide6 modules that need no display,
# the Gui modules' expected refusal without a window, every fission180 *_core module, Quest mode.
# After FreeCAD has run, the binding probe (native/qemu_fcprobe.c, qemu_fission.py) reads what the
# Android linker bound: FreeCAD's readlink and setDefaultFormat to the app's, every FT_* call to our
# libfreetype.so (not Qt's FreeType), and each type_info used by several libraries to one address.
# A negative control loads two of FreeCAD's libraries one by one (as Python's imports would) and
# shows type_info split in two. The PC's freecadcmd (FreeCAD 1.1.4 AppImage) runs the same script
# for reference numbers when it is there.
#
# Takes the APK apart as Android would install it (lib/arm64-v8a -> a "native library folder"),
# runs FissionActivity's install step (emulate_activity.py: unpack, links, stamp), then starts
# Python with FreeCAD's configuration and argv[0] = <F180_HOME>/bin/Fission180 (native/
# qemu_pyprobe.c) under qemu-aarch64 on the Android 10 (API 29) arm64 system image that
# deps/python prepares (.fission180-cache/android/build/python/qemu-root; F180_QEMU_TEST=1
# tools/fission180/android/deps/python/build.sh makes it). It imports through the APK's renamed
# libraries and links: the standard library zip, its native modules, shiboken6, PySide6's modules
# (and numpy / pivy when the APK has them).
# What it cannot show: the app's linker namespace, Qt's Java side (no QApplication), the
# Quest's GPU. On Android 10 a PySide6 library that needs a newer C library function fails here and
# not on the Quest, so those are reported, not failed; on a root of API 34 or newer they must load.
# Android 14 (the Quest's: Scudo allocator, newer linker): tools/fission180/android/app/qemu_root_34.sh
# makes its root, F180_QEMU_ROOT points here to it; a root made that way says what it is and which
# APEX library folders the device's linker adds (.f180-root.sh). Any "Scudo ERROR" fails the check.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../deps/common.sh
source "${HERE}/../deps/common.sh"
APK="${1:-${F180_ANDROID}/apk/fission180-python-qt.apk}"
ROOT="${F180_QEMU_ROOT:-${F180_BUILD}/python/qemu-root}"
# What the root is, and the APEX library folders the device's linker gives the system libraries
# (Android 10's ICU is in its runtime APEX). A root from qemu_root_34.sh says its own (.f180-root.sh).
F180_ROOT_NAME="Android 10"
F180_ROOT_API=29
F180_ROOT_LD_PATH="/apex/com.android.runtime/lib64"
# shellcheck disable=SC1091
[ -f "${ROOT}/.f180-root.sh" ] && source "${ROOT}/.f180-root.sh"
FISSION=0
python3 -I -c 'import sys, zipfile; sys.exit(0 if "lib/arm64-v8a/libfission180_app.so" in zipfile.ZipFile(sys.argv[1]).namelist() else 1)' "${APK}" 2>/dev/null && FISSION=1
W="${F180_ANDROID}/app-shell/qemu-check"
[ "${FISSION}" = 1 ] && W="${F180_ANDROID}/app-shell/qemu-check-fission"
if [ -n "${F180_QEMU_WORK:-}" ]; then
    W="${F180_QEMU_WORK}"
    # The work folder is emptied first: never a folder that is not one of these (no marker, not empty).
    if [ -d "${W}" ] && [ ! -f "${W}/.f180-qemu-work" ] && [ -n "$(ls -A "${W}")" ]; then
        f180_log "qemu: ${W} is not empty and not a qemu_check.sh work folder: give a new or empty one"; exit 2
    fi
fi
PY="$(command -v python3.11)"
command -v qemu-aarch64 > /dev/null || { f180_log "qemu: no qemu-aarch64 on this machine"; exit 2; }
[ -f "${ROOT}/system/bin/linker64" ] || { f180_log "qemu: no Android system root at ${ROOT} (F180_QEMU_TEST=1 deps/python/build.sh)"; exit 2; }
[ -f "${APK}" ] || { f180_log "qemu: no APK ${APK}"; exit 2; }
rm -rf "${W}" && mkdir -p "${W}/nativelibs" "${W}/files" "${W}/apk"
touch "${W}/.f180-qemu-work"

"${PY}" -I -c 'import sys, zipfile; z = zipfile.ZipFile(sys.argv[1]); z.extractall(sys.argv[2], [n for n in z.namelist() if n.startswith(("lib/", "assets/"))])' "${APK}" "${W}/apk"
cp -a "${W}/apk/lib/arm64-v8a/." "${W}/nativelibs/"
"${PY}" -I "${HERE}/emulate_activity.py" "${W}/apk/assets" "${W}/files" "${W}/nativelibs" "${W}/results" > "${W}/env.sh"
# shellcheck disable=SC1090
source "${W}/env.sh"

# Python's headers: the prefix's (deps/python) or Chaquopy's, whichever the APK was built with.
INC="${F180_PREFIX}/include/python3.11"
[ -f "${INC}/Python.h" ] || INC="${F180_SRC}/app-shell/chaquopy/target/include/python3.11"
"${CC_ANDROID}" -O1 -fPIE -pie -I"${INC}" "${HERE}/native/qemu_pyprobe.c" -o "${W}/qemu_pyprobe" \
    -L"${W}/nativelibs" -lpython3.11

cat > "${W}/probe.py" <<'EOF'
import os, sys, time
def say(*a):
    print("[Fission 180]", *a, flush=True)
say("prefix", sys.prefix, "| executable", sys.executable)
say("path", sys.path)
import encodings
say("encodings from", encodings.__file__)
failed, nope = [], []
def need(name, required=True):
    t0 = time.perf_counter()
    try:
        m = __import__(name, fromlist=["*"])
        say("OK  ", name, "(%.0f ms)" % ((time.perf_counter() - t0) * 1000), getattr(m, "__file__", ""))
    except Exception as e:
        (failed if required else nope).append(name)
        say("FAIL" if required else "n/a ", name, type(e).__name__, e)
for n in ("zlib", "_ssl", "ssl", "_sqlite3", "_ctypes", "_lzma", "_bz2", "_decimal", "_hashlib", "_json",
          "unicodedata", "_socket", "select", "pyexpat", "_datetime", "math", "_struct"):
    need(n)
need("shiboken6")
for m in ("QtCore", "QtGui", "QtWidgets", "QtSvg", "QtOpenGL", "QtOpenGLWidgets", "QtNetwork", "QtXml",
          "QtConcurrent", "QtPrintSupport", "QtUiTools", "QtSvgWidgets"):
    # Android 10's C library may lack what API 34 libraries use; from API 34 on they must load.
    need("PySide6." + m, required=int(os.environ.get("F180_ROOT_API", "29")) >= 34)
site = os.path.join(sys.prefix, "lib", "python3.11", "site-packages")
need("numpy", required=os.path.isdir(os.path.join(site, "numpy")))        # required when the APK has it
need("pivy.coin", required=os.path.isdir(os.path.join(site, "pivy")))
if "numpy" in sys.modules:
    import numpy as np
    m = np.array([[4.0, 1.0], [1.0, 3.0]])
    assert np.allclose(m @ np.linalg.solve(m, [1.0, 2.0]), [1.0, 2.0])
    say("numpy", np.__version__, "linalg.solve ok")
import zlib, hashlib, sqlite3
assert zlib.decompress(zlib.compress(b"q" * 99)) == b"q" * 99
con = sqlite3.connect(":memory:"); con.execute("create table t(x)")
# Python's ssl must use the APK's CA bundle (SSL_CERT_FILE + sitecustomize.py), on bionic too.
import ssl
cafile = os.environ.get("SSL_CERT_FILE", "")
in_bundle = open(cafile, "rb").read().count(b"-----BEGIN CERTIFICATE-----") if os.path.isfile(cafile) else 0
loaded = len(ssl.create_default_context().get_ca_certs())
say("ssl:", loaded, "CA certificates loaded, the bundle", cafile, "has", in_bundle,
    "| set by", getattr(ssl.SSLContext.set_default_verify_paths, "__module__", "ssl"))
if in_bundle < 100 or loaded != in_bundle:
    failed.append("ssl CA bundle")
say("required imports failed:", failed or "none", "| not available here:", nope or "none")
if failed:
    raise SystemExit(1)
EOF

f180_log "qemu: running the APK's Python on ${F180_ROOT_NAME}'s bionic (qemu-aarch64, root ${ROOT}, work ${W})"
set +e
(cd "${W}" && LD_LIBRARY_PATH="${W}/nativelibs" F180_ROOT_API="${F180_ROOT_API}" timeout 900 qemu-aarch64 -L "${ROOT}" \
    "${W}/qemu_pyprobe" "${F180_HOME}/bin/Fission180" "${W}/probe.py") > "${W}/run.log" 2>&1
rc=$?
set -e
grep -v "unused DT entry" "${W}/run.log" | sed 's/^/    /' | head -80
f180_log "qemu: exit code ${rc} (log ${W}/run.log)"
# Scudo (Android 11 and later) stops the program on heap misuse; its report goes to stderr here.
scudo_errors() {
    local n
    n="$(cat "$@" 2>/dev/null | grep -c "Scudo ERROR" || true)"
    [ "${n}" = 0 ] && return 0
    f180_log "qemu: ${n} Scudo error(s), the allocator stopped the program:"
    grep -h -A 12 "Scudo ERROR" "$@" 2>/dev/null | sed 's/^/    /' | head -60
    return 1
}
scudo_errors "${W}/run.log" || rc=1
# The control for that check: a double free, on purpose (native/qemu_heapprobe.c). From API 30 on the
# root's allocator must stop it, or a "Scudo ERROR" check here could never fire.
"${CC_ANDROID}" -O0 -fPIE -pie "${HERE}/native/qemu_heapprobe.c" -o "${W}/qemu_heapprobe"
(cd "${W}" && timeout 120 qemu-aarch64 -L "${ROOT}" "${W}/qemu_heapprobe") > "${W}/heap.log" 2>&1 || true
if grep -q "Scudo ERROR" "${W}/heap.log"; then
    f180_log "qemu: ${F180_ROOT_NAME}'s allocator (Scudo) stopped a double free on purpose: $(grep -o "Scudo ERROR.*" "${W}/heap.log" | head -1)"
elif [ "${F180_ROOT_API}" -ge 30 ]; then
    f180_log "qemu: ${F180_ROOT_NAME}'s allocator let a double free pass (log ${W}/heap.log): this root has no Scudo"
    rc=1
else
    f180_log "qemu: note: ${F180_ROOT_NAME}'s allocator (jemalloc) lets a double free pass; the Quest's (Scudo) stops it: run this check with F180_QEMU_ROOT set to qemu_root_34.sh's root too"
fi
[ "${FISSION}" = 1 ] || exit "${rc}"
PY_RC="${rc}"

# ---------------------------------------------------------------------------------------------
# The Fission APK: FreeCAD + Fission in one load group (see the header).
L="${F180_LLVM}/bin"
# (with native/qemu_qtpaths.cpp: Android's answer to QStandardPaths, which needs Java on a device)
QT_INC="${F180_ANDROID}/qt/6.8.3/android_arm64_v8a/include"
"${CC_ANDROID}" -O1 -fPIE -c "${HERE}/native/qemu_fcprobe.c" -o "${W}/qemu_fcprobe.o"
"${CXX_ANDROID}" -O1 -fPIE -std=c++17 -I"${QT_INC}" -I"${QT_INC}/QtCore" -c "${HERE}/native/qemu_qtpaths.cpp" \
    -o "${W}/qemu_qtpaths.o"
"${CXX_ANDROID}" -fPIE -pie -rdynamic "${W}/qemu_fcprobe.o" "${W}/qemu_qtpaths.o" -o "${W}/qemu_fcprobe" \
    -L"${W}/nativelibs" -l:libQt6Core_arm64-v8a.so -ldl
cp "${HERE}/python/f180_fission_qemu.py" "${W}/f180_fission_qemu.py"
FONT_SRC="${F180_QEMU_FONT_SRC:-/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf}"
mkdir -p "${W}/fonts" "${W}/tmp" "${W}/cache" "${W}/qtpaths"
[ -f "${FONT_SRC}" ] && cp "${FONT_SRC}" "${W}/fonts/"
FONT="${W}/fonts/$(basename "${FONT_SRC}")"
# What Qt's loader loads before main(), in its order (the APK's res/values/libs.xml).
"${ANDROID_HOME}/build-tools/34.0.0/aapt2" dump resources "${APK}" > "${W}/resources.txt"
"${PY}" -I "${HERE}/qemu_fission.py" first "${W}/resources.txt" > "${W}/first.txt"
"${PY}" -I "${HERE}/qemu_fission.py" bindings "${W}/nativelibs" "${L}/llvm-readelf" "${L}/llvm-nm" "${W}/bindings.txt"
export FREECAD_USER_HOME="${F180_USER}/freecad" FREECAD_USER_DATA="${F180_USER}/freecad" FREECAD_USER_TEMP="${W}/cache/freecad"
mkdir -p "${FREECAD_USER_HOME}" "${FREECAD_USER_TEMP}"
f180_log "qemu: the APK's FreeCAD + Fission on ${F180_ROOT_NAME}'s bionic, load groups as on the headset (log ${W}/fission.log)"
set +e
# (Android 10 keeps ICU, which libandroid.so needs (the OpenXR loader and Qt's plugin need libandroid), in
#  its runtime APEX, Android 14 in its i18n APEX: on the device the linker's namespace config adds that
#  folder; here the path does)
SYSLIBS="${F180_ROOT_LD_PATH}"
(cd "${W}" && LD_LIBRARY_PATH="${W}/nativelibs:${SYSLIBS}" TMPDIR="${W}/tmp" F180_QEMU_RESULTS="${W}/fission-results.json" \
    F180_QEMU_FONT="${FONT}" COIN_FONT_PATH="${W}/fonts" COIN_DEBUG_FONTSUPPORT=1 F180_QEMU_QT_HOME="${W}/qtpaths" \
    timeout 3600 qemu-aarch64 -L "${ROOT}" "${W}/qemu_fcprobe" group "${W}/first.txt" \
    "${W}/nativelibs/libfission180_app.so" "${F180_HOME}/bin/Fission180" "${W}/f180_fission_qemu.py" \
    "${W}/bindings.txt") > "${W}/fission.log" 2>&1
FC_RC=$?
(cd "${W}" && LD_LIBRARY_PATH="${W}/nativelibs:${SYSLIBS}" timeout 900 qemu-aarch64 -L "${ROOT}" "${W}/qemu_fcprobe" control \
    "${W}/bindings.txt" libFreeCADApp.so libpym.lib.Materials.so) > "${W}/control.log" 2>&1
set -e
grep -v -e "^BIND " -e "unused DT entry" "${W}/fission.log" | grep -E "Fission 180|Error|rror:|Traceback|FAIL" \
    | sed 's/^/    /' | head -120 || true
f180_log "qemu: FreeCAD's exit code ${FC_RC}"
scudo_errors "${W}/fission.log" "${W}/control.log" || FC_RC=1
# The PC's FreeCAD runs the same script (reference numbers), when the AppImage is unpacked here.
PC_FC="${F180_REPO}/.fission180-cache/freecad/squashfs-root/usr/bin/freecadcmd"
PC_RESULTS=""
if [ -x "${PC_FC}" ] && [ "${F180_QEMU_PC:-1}" = 1 ]; then
    mkdir -p "${W}/pc"
    (cd "${W}/pc" && F180_QEMU_RESULTS="${W}/pc/results.json" F180_QEMU_FONT="${FONT}" HOME="${W}/pc" \
        timeout 900 "${PC_FC}" "${W}/f180_fission_qemu.py") > "${W}/pc/run.log" 2>&1 || true
    [ -f "${W}/pc/results.json" ] && PC_RESULTS="${W}/pc/results.json"
fi
set +e
"${PY}" -I "${HERE}/qemu_fission.py" analyze "${W}/nativelibs" "${L}/llvm-nm" "${W}/fission.log" "${W}/control.log" \
    "${W}/fission-results.json" ${PC_RESULTS:+"${PC_RESULTS}"}
AN_RC=$?
set -e
# The APK's own command line (libfission180_cmd.so, native/fission_cmd.cpp), started as Fission starts it: the library
# folder on LD_LIBRARY_PATH, no Java, one script. It makes the toolpaths of a plate (python/f180_cam_qemu.py).
cp "${HERE}/python/f180_cam_qemu.py" "${W}/f180_cam_qemu.py"
chmod +x "${W}/nativelibs/libfission180_cmd.so"  # (Android's installer does; without it qemu 6.2 ends with 1, and its word on it is lost)
f180_log "qemu: the APK's command line makes toolpaths on ${F180_ROOT_NAME} (log ${W}/cam.log)"
set +e
(cd "${W}" && LD_LIBRARY_PATH="${W}/nativelibs:${SYSLIBS}" TMPDIR="${W}/tmp" F180_QEMU_RESULTS="${W}/cam-results.json" \
    timeout 1800 qemu-aarch64 -L "${ROOT}" "${W}/nativelibs/libfission180_cmd.so" "${W}/f180_cam_qemu.py") > "${W}/cam.log" 2>&1
CAM_RC=$?
set -e
grep -E "qemu-cam:|command line:|Error:|CANNOT LINK" "${W}/cam.log" | sed 's/^/    /' | head -40 || true
scudo_errors "${W}/cam.log" || CAM_RC=1
if [ "${CAM_RC}" != 0 ]; then
    f180_log "qemu: the command line ended with ${CAM_RC}; the end of its log:"
    grep -v "unused DT entry" "${W}/cam.log" | tail -60 | cut -c1-400 | sed 's/^/    /' || true
    wc -c "${W}/cam.log" | sed 's/^/    bytes: /'
    [ -f "${W}/cam-results.json" ] && head -c 3000 "${W}/cam-results.json" | sed 's/^/    /'
    # what it asked the system for last
    (cd "${W}" && LD_LIBRARY_PATH="${W}/nativelibs:${SYSLIBS}" TMPDIR="${W}/tmp" timeout 1800 qemu-aarch64 -strace -L "${ROOT}" \
        "${W}/nativelibs/libfission180_cmd.so" "${W}/f180_cam_qemu.py") > "${W}/cam-trace.log" 2>&1 || true
    grep -v -E "mprotect|mmap|munmap|prctl|madvise|futex|clock_gettime" "${W}/cam-trace.log" | tail -90 | cut -c1-260 | sed 's/^/    /' || true
fi
if [ -n "${PC_RESULTS}" ]; then
    (cd "${W}/pc" && F180_QEMU_RESULTS="${W}/pc/cam.json" HOME="${W}/pc" timeout 600 "${PC_FC}" "${W}/f180_cam_qemu.py") \
        > "${W}/pc/cam.log" 2>&1 || true
    "${PY}" -I - "${W}/cam-results.json" "${W}/pc/cam.json" <<'CAM' || CAM_RC=1
import json, sys
try:
    here, pc = (json.load(open(p, encoding="utf-8"))["operations"] for p in sys.argv[1:3])
except (OSError, KeyError, ValueError) as exc:
    print("[Fission 180] qemu: no PC toolpaths to compare with (%s)" % exc)
    sys.exit(0)
bad = [k for k in pc if k not in here or abs(here[k]["cut"] - pc[k]["cut"]) > 0.01 * max(1.0, pc[k]["cut"])]
print("[Fission 180] qemu: toolpaths as long as on the PC: %s" % ("yes, all %d" % len(pc) if not bad else "NO: %s" % ", ".join(bad)))
sys.exit(1 if bad else 0)
CAM
fi
if [ "${PY_RC}" = 0 ] && [ "${FC_RC}" = 0 ] && [ "${AN_RC}" = 0 ] && [ "${CAM_RC}" = 0 ]; then
    f180_log "qemu: Fission APK passed (Python probe, FreeCAD + Fission, bindings, toolpaths)"
    exit 0
fi
f180_log "qemu: Fission APK FAILED (Python probe ${PY_RC}, FreeCAD ${FC_RC}, checks ${AN_RC}, toolpaths ${CAM_RC})"
exit 1
