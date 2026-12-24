#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest (W4b, app shell): FissionActivity.java itself, run on this PC's JVM.
#
#   tools/fission180/android/app/activity_hosttest.sh [ASSETS] [--time N]
#
# ASSETS: a staged Gradle project's assets folder (holding f180/install.txt and the zips); default
# the last python-qt build's (.fission180-cache/android/app-shell/python-qt/package/assets).
# Work folder: F180_HOSTTEST_DIR (default .fission180-cache/android/app-shell/activity-hosttest;
# emptied first: give a folder of your own when others may run it too).
# Compiles the real android/src/org/fission180/FissionActivity.java against small stand-ins for the
# Android classes it uses (hosttest/stubs: Os, Log, AssetManager, QtActivity, ...; the stand-in
# QtActivity does what Qt and our main() do: onCreate starts "QtMainThread", which calls
# FissionActivity.waitForFiles() as native/f180_android.cpp does through JNI) and runs
# hosttest/HostTest.java's scenarios:
#   fresh       first start: the UI thread returns and Qt starts while the unpack (held by a closed
#               gate) waits; install-status.txt and F180_RESULTS_DIR exist before any zip byte is read;
#               the environment is set on the UI thread only; then the files, links, stamp, CA bundle
#   again       second start: nothing unpacked, main() does not wait
#   noexternal  no external files folder: the results folder falls back to <files>/results
#   broken      a damaged zip: main() gets the error, install-status.txt says FAILED, no stamp
#   noplan      no install plan in the APK: Qt still starts, main() gets the error, FAILED status
#   status      (a VR headset) the status screen: never shown by the activity itself; Python's
#               showStatus touches views only on the UI thread, over Qt's view; "" hides it
#   phone       (not a VR headset) the start shown at once and while unpacking; Python takes over
#   devicefail  the device questions throw: safe answers, Qt still starts
#   nocontent   no content view for the status screen: nothing thrown
#   refresh     (not a VR headset, a clock the test drives) the start screen every second while
#               seen: elapsed seconds, native-progress.txt's and start-progress.txt's last step;
#               stopped by onStop, onDestroy and once Python speaks
#   --time N    N first starts on fresh folders: the unpack time of these zips on this machine
# What it cannot show: ART instead of HotSpot, the headset's storage, Android's own classes (the
# views are stand-ins: whether the status screen is really seen over Qt's view, on a phone and on
# the Quest, only a device shows).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../deps/common.sh
source "${HERE}/../deps/common.sh"
ASSETS="${F180_ANDROID}/app-shell/python-qt/package/assets"
TIME=0
while [ $# -gt 0 ]; do
    case "$1" in
        --time) TIME="$2"; shift 2 ;;
        *) ASSETS="$1"; shift ;;
    esac
done
[ -f "${ASSETS}/f180/install.txt" ] || { f180_log "hosttest: no ${ASSETS}/f180/install.txt (build_apk.sh stages it)"; exit 2; }
W="${F180_HOSTTEST_DIR:-${F180_ANDROID}/app-shell/activity-hosttest}"   # (emptied first)
rm -rf "${W}" && mkdir -p "${W}/classes"
export JAVA_TOOL_OPTIONS="" _JAVA_OPTIONS=""   # quiet the JVM's "Picked up ..." lines

f180_log "hosttest: compiling FissionActivity.java with the stand-ins"
mapfile -t SOURCES < <(find "${HERE}/hosttest/stubs" -name "*.java" | sort)
javac -nowarn -d "${W}/classes" "${SOURCES[@]}" "${HERE}/android/src/org/fission180/FissionActivity.java" \
    "${HERE}/hosttest/HostTest.java" 2>&1 | grep -v "^Picked up" || true
[ -f "${W}/classes/org/fission180/FissionActivity.class" ] || { f180_log "hosttest: javac failed"; exit 1; }

run() {  # run ROOT SCENARIO [ARGS...]  (extra -D options in JOPTS)
    local root="$1"; shift
    java -cp "${W}/classes" -Df180.root="${root}" -Df180.assets="${A}" -Df180.nativeLibs="${root}/nativelibs" \
        ${JOPTS:-} HostTest "$@" 2>&1 | grep -v "^Picked up"
    return "${PIPESTATUS[0]}"
}

rc=0
A="${ASSETS}"
if [ "${TIME}" != 0 ]; then
    f180_log "hosttest: timing ${TIME} first starts with ${ASSETS}"
    run "${W}/time" time "${TIME}" || rc=1
    exit "${rc}"
fi
run "${W}/a" fresh || rc=1
run "${W}/a" again || rc=1
JOPTS="-Df180.noExternal=1" run "${W}/b" noexternal || rc=1
# A damaged copy: the first zip of the plan replaced by bytes that are not a zip.
mkdir -p "${W}/broken-assets/f180"
cp "${ASSETS}/f180/install.txt" "${W}/broken-assets/f180/"
first_zip="$(awk -F'\t' '$1 == "zip" {print $2; exit}' "${ASSETS}/f180/install.txt")"
for z in "${ASSETS}"/f180/*.zip; do cp "${z}" "${W}/broken-assets/f180/"; done
head -c 4096 /dev/urandom | tr -d 'PK' > "${W}/broken-assets/${first_zip}"
printf 'PK\003\004 this is not a zip' | cat - "${W}/broken-assets/${first_zip}" > "${W}/broken-assets/${first_zip}.x"
mv "${W}/broken-assets/${first_zip}.x" "${W}/broken-assets/${first_zip}"
A="${W}/broken-assets" run "${W}/c" broken || rc=1
mkdir -p "${W}/empty-assets"
A="${W}/empty-assets" run "${W}/d" noplan || rc=1
A="${ASSETS}"
JOPTS="-Df180.allFiles=1" run "${W}/a" status || rc=1
JOPTS="-Df180.headset=0 -Df180.smallestDp=411" run "${W}/e" phone || rc=1
JOPTS="-Df180.deviceThrows=1" run "${W}/a" devicefail || rc=1
JOPTS="-Df180.noContent=1" run "${W}/a" nocontent || rc=1
JOPTS="-Df180.headset=0" run "${W}/f" refresh || rc=1
if [ "${rc}" = 0 ]; then
    f180_log "hosttest: FissionActivity passed every scenario"
else
    f180_log "hosttest: FAILED (above)"
fi
exit "${rc}"
