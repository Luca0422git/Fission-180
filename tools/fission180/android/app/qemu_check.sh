#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest (W4b, app shell): the built APK's Python on Android's real C library
# and linker, before a headset.
#
#   tools/fission180/android/app/qemu_check.sh [APK]   (default: .fission180-cache/android/apk/fission180-python-qt.apk)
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
# Quest's GPU, API 34 (the image is Android 10: a PySide6 library that needs a newer C library
# function fails here and not on the Quest, so those are reported, not failed).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../deps/common.sh
source "${HERE}/../deps/common.sh"
APK="${1:-${F180_ANDROID}/apk/fission180-python-qt.apk}"
ROOT="${F180_BUILD}/python/qemu-root"
W="${F180_ANDROID}/app-shell/qemu-check"
PY="$(command -v python3.11)"
command -v qemu-aarch64 > /dev/null || { f180_log "qemu: no qemu-aarch64 on this machine"; exit 2; }
[ -f "${ROOT}/system/bin/linker64" ] || { f180_log "qemu: no Android system root at ${ROOT} (F180_QEMU_TEST=1 deps/python/build.sh)"; exit 2; }
[ -f "${APK}" ] || { f180_log "qemu: no APK ${APK}"; exit 2; }
rm -rf "${W}" && mkdir -p "${W}/nativelibs" "${W}/files" "${W}/apk"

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
    need("PySide6." + m, required=False)   # Android 10's C library may lack what API 34 libraries use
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

f180_log "qemu: running the APK's Python on Android 10's bionic (qemu-aarch64)"
set +e
(cd "${W}" && LD_LIBRARY_PATH="${W}/nativelibs" timeout 900 qemu-aarch64 -L "${ROOT}" \
    "${W}/qemu_pyprobe" "${F180_HOME}/bin/Fission180" "${W}/probe.py") > "${W}/run.log" 2>&1
rc=$?
set -e
sed 's/^/    /' "${W}/run.log" | head -80
f180_log "qemu: exit code ${rc} (log ${W}/run.log)"
exit "${rc}"
