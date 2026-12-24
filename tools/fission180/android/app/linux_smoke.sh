#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest (W4b, app shell): the shell's logic, tried on Linux before a headset.
#
#   tools/fission180/android/app/linux_smoke.sh
#
# Same files, same layout, same steps as on the Quest, with the PC's Python 3.11.14, PySide6 6.8.3,
# numpy and pivy from the FreeCAD 1.1.4 AppImage (tools/fission180/get_freecad.sh) instead of the
# Android builds:
#   1. stage.py (python-qt flavour) stages the AppImage's Python, PySide6, numpy, pivy exactly as
#      for the APK: stdlib compiled into a stored lib/python311.zip, native modules renamed to
#      lib*.so names in a "native library folder", asset zip + install plan;
#   2. FissionActivity's install step, line for line in Python (emulate_activity.py; the Java itself
#      runs on the PC in activity_hosttest.sh);
#   3. main_python_qt.cpp + f180_android.cpp compiled for Linux (Qt headers from the host Qt 6.8.3,
#      Qt and Python libraries from the AppImage, so PySide6 sees the Qt it was built for);
#   4. run it (Qt's offscreen platform): Python must find itself from argv[0] alone, import every
#      module through the links, run f180_selftest.py, finalise cleanly.
# What it cannot show: Android's linker, Qt's Android plugin, the Quest's EGL; the device does.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../deps/common.sh
source "${HERE}/../deps/common.sh"
# shellcheck source=cacert.sh
source "${HERE}/cacert.sh"
A="${F180_REPO}/.fission180-cache/freecad/squashfs-root"
QT_H="${F180_ANDROID}/qt/6.8.3/gcc_64"
W="${F180_ANDROID}/app-shell/linux-smoke"
PY="$(command -v python3.11)"
[ -x "${A}/usr/bin/freecad" ] || [ -d "${A}/usr/lib/python3.11" ] || { f180_log "no FreeCAD AppImage: tools/fission180/get_freecad.sh"; exit 1; }
[ -f /usr/include/python3.11/Python.h ] || { f180_log "no Python 3.11 headers on this machine"; exit 1; }
rm -rf "${W}" && mkdir -p "${W}"
CACERT="$(f180_cacert "${F180_SRC}/app-shell/certifi" "${PY}")" || { f180_log "smoke: no CA bundle (cacert.sh)"; exit 1; }

f180_log "smoke: stage (x86-64)"
"${PY}" -I "${HERE}/stage.py" --flavor python-qt --machine X86-64 --stage "${W}/stage" --package "${W}/package" \
    --app-dir "${HERE}" --readelf "${F180_LLVM}/bin/llvm-readelf" --prefix "${A}/usr" \
    --python-lib "${A}/usr/lib/libpython3.11.so.1.0" --python-libdir "${A}/usr/lib" \
    --stdlib-dir "${A}/usr/lib/python3.11" --dynload "${A}/usr/lib/python3.11/lib-dynload" \
    --site "${A}/usr/lib/python3.11/site-packages" --cacert "${CACERT}" --package-name org.fission180.linuxsmoke \
    --label smoke --version-name smoke > "${W}/stage.log" 2>&1 \
    || f180_log "smoke: stage reported missing names (expected on Linux: conda's versioned sonames; the AppImage's lib folder serves them)"
grep -E "stdlib|standard library|lib-dynload|PySide6|numpy|pivy|CA bundle|libraries" "${W}/stage.log" | sed 's/^/    /'

f180_log "smoke: FissionActivity's install step"
mkdir -p "${W}/nativelibs" "${W}/files" "${W}/results"
cp -a "${W}/package/libs/arm64-v8a/." "${W}/nativelibs/"
"${PY}" -I "${HERE}/emulate_activity.py" "${W}/package/assets" "${W}/files" "${W}/nativelibs" "${W}/results" > "${W}/env.sh"

f180_log "smoke: compile main_python_qt.cpp for Linux"
g++ -std=c++17 -O1 -fPIC -I/usr/include/python3.11 -I"${QT_H}/include" -I"${QT_H}/include/QtCore" \
    -I"${QT_H}/include/QtGui" -I"${QT_H}/include/QtWidgets" \
    "${HERE}/native/main_python_qt.cpp" "${HERE}/native/f180_android.cpp" -o "${W}/fission180" \
    -L"${A}/usr/lib" -l:libpython3.11.so.1.0 -l:libQt6Widgets.so.6 -l:libQt6Gui.so.6 -l:libQt6Core.so.6 \
    -Wl,--allow-shlib-undefined

f180_log "smoke: run"
# shellcheck disable=SC1090
source "${W}/env.sh"   # F180_HOME, F180_RESULTS_DIR, SSL_CERT_FILE, ... as the activity sets them
export HOME="${W}/files" QT_QPA_PLATFORM=offscreen \
       QT_PLUGIN_PATH="${A}/usr/lib/qt6/plugins" LD_LIBRARY_PATH="${A}/usr/lib"
set +e
(cd "${W}" && env -u PYTHONHOME -u PYTHONPATH "${W}/fission180") > "${W}/run.log" 2>&1
rc=$?
set -e
sed 's/^/    /' "${W}/run.log" | grep -v "^    \[Fission 180\] fact python.path" | head -80
f180_log "smoke: exit code ${rc}; results ${W}/results/results-python-qt.txt"
exit "${rc}"
