#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest (W4b, app shell): checks a built app APK.
#
#   tools/fission180/android/app/check_apk.sh APK [python-qt|fission] [release|debug]
#
# - the variant: release (not debuggable) or debug, as aapt2 reads it; the third argument, when
#   given, must match. Only a release APK proves the native module names on the headset: Android
#   installs files not named lib*.so from a debuggable APK too (ApkParsing.cpp:64-70)
# - the flavour's required parts: python-qt needs numpy and the CA bundle; fission also FreeCAD's
#   core libraries, the Part module, Coin, OCCT (+ its licence), pivy and Fission180XR. A missing one
#   FAILS the check; with F180_ALLOW_MISSING=1 it is a loud warning and the last line says
#   "INCOMPLETE" instead of "passed" (for trying the shell only)
# - aapt2: package, SDK levels (min 34, target 34), arm64-v8a only, the manifest's Quest/OpenXR
#   entries (both VR categories, vr_only, head tracking, passthrough, ES 3.2, OpenXR permissions
#   and queries, focus aware, supported devices, extractNativeLibs=true), Qt's library lists
# - every file in lib/arm64-v8a is lib*.so (Android installs nothing else), AArch64, and every
#   library it needs is in the APK or one of Android's public NDK libraries (API 34); no
#   build-machine paths; one Qt, one libc++_shared.so
# - the GL-symbol gate (gl4es-proof.md section 4): no library calls a plain OpenGL name
#   (gl*/glX*/glu*) except Qt's own libraries and PySide6's Qt modules, which use the real
#   OpenGL ES; plain egl* only in Qt, PySide6, Fission180XR, gl4es and the OpenXR loader
# - the install plan: every zip and every linked library exists; no ELF file inside a zip;
#   the standard library zip is stored (zipimport needs no zlib)
# - apksigner verify (v2/v3), the signing certificate's SHA-256
# - sizes: the APK, by part, and an estimate of the installed size
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../deps/common.sh
source "${HERE}/../deps/common.sh" || exit 1
APK="$1"
FLAVOR="${2:-python-qt}"
EXPECT_VARIANT="${3:-}"
BUILD_TOOLS="${ANDROID_HOME}/build-tools/34.0.0"
HOST_PY="${F180_HOST_PYTHON:-$(command -v python3.11 || command -v python3)}"
TMP="$(mktemp -d)"
trap 'rm -rf "${TMP}"' EXIT
FAILED=0
INCOMPLETE=0

"${BUILD_TOOLS}/aapt2" dump badging "${APK}" > "${TMP}/badging.txt" 2>&1 || { echo "aapt2 dump badging failed"; FAILED=1; }
"${BUILD_TOOLS}/aapt2" dump xmltree --file AndroidManifest.xml "${APK}" > "${TMP}/manifest.txt" 2>&1 || FAILED=1
"${BUILD_TOOLS}/aapt2" dump resources "${APK}" > "${TMP}/resources.txt" 2>&1 || FAILED=1
if "${BUILD_TOOLS}/apksigner" verify --verbose --print-certs "${APK}" > "${TMP}/verify.txt" 2>&1; then
    echo "apksigner verify: ok" >> "${TMP}/verify.txt"
else
    echo "apksigner verify: FAILED" >> "${TMP}/verify.txt"
fi

"${HOST_PY}" -I - "${APK}" "${FLAVOR}" "${TMP}" "${F180_LLVM}" "${F180_TRIPLE}" "${F180_REPO}" "${EXPECT_VARIANT}" <<'EOF'
import os, re, subprocess, sys, zipfile
apk, flavor, tmp, llvm, triple, repo, expect_variant = sys.argv[1:8]
readelf, nm = os.path.join(llvm, "bin", "llvm-readelf"), os.path.join(llvm, "bin", "llvm-nm")
problems = []
def bad(msg):
    problems.append(msg)
def show(title, lines):
    print("[Fission 180] check: " + title)
    for l in lines:
        print("    " + l)

# --- aapt2 -----------------------------------------------------------------------------------------
badging = open(os.path.join(tmp, "badging.txt")).read()
show("aapt2 badging", [l for l in badging.splitlines()
                       if l.startswith(("package:", "sdkVersion", "targetSdkVersion", "native-code",
                                        "uses-feature", "uses-permission", "launchable-activity",
                                        "application-label:"))])
variant = "debug" if re.search(r"^application-debuggable", badging, re.M) else "release"
show("variant", ["%s (%s)" % (variant, "not debuggable: Android installs only lib*.so files from it, "
                                       "as on the headset" if variant == "release" else
                              "debuggable: Android also installs files not named lib*.so from it, "
                              "so this APK cannot prove the module names; release is the default")])
if expect_variant and expect_variant != variant:
    bad("the APK is %s, %s was asked for" % (variant, expect_variant))
if "native-code: 'arm64-v8a'" not in badging:
    bad("native code is not arm64-v8a only")
if "sdkVersion:'34'" not in badging:
    bad("minSdkVersion is not 34")
if "targetSdkVersion:'34'" not in badging:
    bad("targetSdkVersion is not 34")
manifest = open(os.path.join(tmp, "manifest.txt")).read()
need_in_manifest = {
    "com.oculus.intent.category.VR (category)": 'android:name(0x01010003)="com.oculus.intent.category.VR"',
    "org.khronos.openxr.intent.category.IMMERSIVE_HMD": "org.khronos.openxr.intent.category.IMMERSIVE_HMD",
    "vr_only": '"vr_only"',
    "android.hardware.vr.headtracking": "android.hardware.vr.headtracking",
    "com.oculus.feature.PASSTHROUGH": "com.oculus.feature.PASSTHROUGH",
    "OpenGL ES 3.2": "glEsVersion(0x01010281)=0x00030002",
    "org.khronos.openxr.permission.OPENXR_SYSTEM": "org.khronos.openxr.permission.OPENXR_SYSTEM",
    "OpenXR runtime broker query": "org.khronos.openxr.runtime_broker",
    "OpenXRRuntimeService query": "org.khronos.openxr.OpenXRRuntimeService",
    "android.permission.INTERNET": "android.permission.INTERNET",
    "com.oculus.supportedDevices quest2|quest3|quest3s|questpro": '"quest2|quest3|quest3s|questpro"',
    "com.oculus.vr.focusaware": "com.oculus.vr.focusaware",
    "FissionActivity": "org.fission180.FissionActivity",
    "extractNativeLibs=true": "extractNativeLibs(0x010104ea)=true",
    "extract_android_style none": '"none"',
}
found = []
for label, needle in need_in_manifest.items():
    ok = needle in manifest
    found.append(("ok      " if ok else "MISSING ") + label)
    if not ok:
        bad("manifest: " + label)
show("manifest entries", found)
gles = re.findall(r"glEsVersion\(0x01010281\)=(0x\w+)", manifest)
if len(gles) != 1:
    bad("manifest: %d glEsVersion entries (%s), expected exactly one" % (len(gles), gles))
res = open(os.path.join(tmp, "resources.txt")).read()
def res_array(name):  # aapt2: "resource 0x... array/NAME", "() (array) size=N", ["a", "b", ...]
    m = re.search(r"array/%s\n(.*?)(?=\n\s+resource |\n\s+type |\Z)" % name, res, re.S)
    return re.findall(r'"([^"]*)"', m.group(1)) if m else None
qt_libs, bundled, local = res_array("qt_libs"), res_array("bundled_libs"), res_array("load_local_libs")
if qt_libs is None or bundled is None or local is None:
    bad("Qt's library lists (qt_libs, bundled_libs, load_local_libs) not found in the resources")
    qt_libs, bundled, local = qt_libs or [], bundled or [], local or []
show("Qt's loader lists (res/values/libs.xml): loaded by Qt before main()",
     ["qt_libs (%d): %s" % (len(qt_libs), " ".join(x.split(";")[-1] for x in qt_libs)),
      "load_local_libs: %s" % " ".join(x.split(";")[-1] for x in local),
      "bundled_libs (%d): %s" % (len(bundled), " ".join(bundled))])
if bundled:
    bad("bundled_libs is not empty: Qt would load those at start (Python modules belong to Python)")
if not any(x.endswith(";Qt6Core_arm64-v8a") for x in qt_libs):
    bad("qt_libs does not list Qt6Core")

# --- libraries ---------------------------------------------------------------------------------------
z = zipfile.ZipFile(apk)
names = z.namelist()
libs = sorted(n for n in names if n.startswith("lib/"))
os.makedirs(os.path.join(tmp, "lib"), exist_ok=True)
own = set()
for n in libs:
    base = os.path.basename(n)
    if not n.startswith("lib/arm64-v8a/"):
        bad("library outside lib/arm64-v8a: " + n)
    if not re.fullmatch(r"lib[A-Za-z0-9._+-]+\.so", base):
        bad("%s: Android does not install files not named lib*.so" % n)
    own.add(base)
    with open(os.path.join(tmp, "lib", base), "wb") as f:
        f.write(z.read(n))
public = set(os.listdir(os.path.join(llvm, "sysroot", "usr", "lib", triple, "34")))
public = {x for x in public if x.endswith(".so")}
gl_ok = re.compile(r"(libQt6[\w-]+\.so|libplugins_[\w-]+\.so|libpyside6\.abi3\.so|libpym\..*PySide6\.Qt\w+\.abi3\.so)")
egl_ok = re.compile(r"(libQt6[\w-]+\.so|libplugins_[\w-]+\.so|libpyside6\.abi3\.so|libpym\..*PySide6\..*|"
                    r".*Fission180XR.*|libgl4es_f180\.so|libopenxr_loader\.so)")
used_public, gl_users, egl_users, host_paths = set(), [], [], []
for base in sorted(own):
    p = os.path.join(tmp, "lib", base)
    out = subprocess.run([readelf, "-h", "-d", p], capture_output=True, text=True).stdout
    machine = (re.search(r"Machine:\s+(.*)", out) or [None, "?"])[1].strip()
    if machine != "AArch64":
        bad("%s is %s, not AArch64" % (base, machine))
    for need in re.findall(r"\(NEEDED\)\s+Shared library: \[(.*?)\]", out):
        if need in own:
            continue
        if need in public:
            used_public.add(need)
            continue
        bad("%s needs %s, which is neither in the APK nor an Android public library" % (base, need))
    for rp in re.findall(r"\((?:RUNPATH|RPATH)\)\s+Library r\w*path: \[(.*?)\]", out):
        absolute = [x for x in rp.split(":") if x.startswith("/")]
        if absolute:   # harmless on the headset (no such folder), but worth knowing
            host_paths.append("%s RUNPATH %s" % (base, rp))
    undef = subprocess.run([nm, "-D", "--undefined-only", p], capture_output=True, text=True).stdout.split()
    gl = sorted({s for s in undef if re.match(r"(gl|glX|glu)[A-Z]", s)})
    egl = sorted({s for s in undef if re.match(r"egl[A-Z]", s)})
    if gl:
        if gl_ok.fullmatch(base):
            gl_users.append("%s (%d names: real OpenGL ES, allowed)" % (base, len(gl)))
        else:
            bad("%s calls plain GL names (must go through gl4es' f180_ names): %s" % (base, " ".join(gl[:12])))
    if egl:
        if egl_ok.fullmatch(base):
            egl_users.append("%s (%d names)" % (base, len(egl)))
        else:
            bad("%s calls EGL itself: %s" % (base, " ".join(egl[:8])))
    data = open(p, "rb").read()
    for needle in (repo.encode(), b"/.fission180-cache/"):
        if needle in data:
            host_paths.append("%s contains %s" % (base, needle.decode()))
            break
show("libraries", ["%d in lib/arm64-v8a, all lib*.so, AArch64" % len(own),
                   "Android public libraries used: " + " ".join(sorted(used_public)),
                   "plain GL users: " + ("; ".join(gl_users) or "none"),
                   "EGL users: " + ("; ".join(egl_users) or "none")])
for h in host_paths:
    print("    note: " + h)
qtcore = [b for b in own if b.startswith("libQt6Core")]
if len(qtcore) != 1:
    bad("%d copies of QtCore: %s" % (len(qtcore), qtcore))
if [n for n in names if "/Qt/lib/" in n or "PySide6/Qt/" in n]:
    bad("a second Qt inside the APK (PySide6/Qt)")
if "libc++_shared.so" not in own:
    bad("no libc++_shared.so")
main_lib = "libFission180_arm64-v8a.so"
if main_lib not in own:
    bad("no " + main_lib)
else:
    defined = subprocess.run([nm, "-D", "--defined-only", os.path.join(tmp, "lib", main_lib)],
                             capture_output=True, text=True).stdout
    if not re.search(r" T main$", defined, re.M):
        bad(main_lib + " exports no main()")

# --- the install plan and asset zips -----------------------------------------------------------------
plan_name = "assets/f180/install.txt"
if plan_name not in names:
    bad("no " + plan_name)
    plan = []
else:
    plan = [l.split("\t") for l in z.read(plan_name).decode().splitlines() if l and not l.startswith("#")]
zips = [op[1] for op in plan if op[0] == "zip"]
links = [op for op in plan if op[0] == "link"]
stamp = [op[1] for op in plan if op[0] == "stamp"]
home_files = set()
unpacked = 0
for zn in zips:
    an = "assets/" + zn
    if an not in names:
        bad("plan names %s, not in the APK" % an)
        continue
    info = z.getinfo(an)
    if info.compress_type != zipfile.ZIP_STORED:
        print("    note: %s is compressed again inside the APK" % an)
    inner = zipfile.ZipFile(z.open(an))
    for i in inner.infolist():
        home_files.add(i.filename)
        unpacked += i.file_size
        if i.file_size >= 4 and inner.open(i).read(4) == b"\x7fELF":
            bad("ELF file inside %s: %s (Android would not install it as a library)" % (zn, i.filename))
    if "lib/python311.zip" in inner.namelist():
        stdlib = zipfile.ZipFile(inner.open("lib/python311.zip"))
        compressed = [i.filename for i in stdlib.infolist() if i.compress_type != zipfile.ZIP_STORED]
        if compressed:
            bad("lib/python311.zip has %d compressed entries (zipimport would need zlib first)" % len(compressed))
        if "encodings/__init__.pyc" not in stdlib.namelist():
            bad("lib/python311.zip has no encodings package")
for op in links:
    if op[2] not in own:
        bad("plan links %s to %s, which is not in the APK" % (op[1], op[2]))
for need in ["lib/python311.zip"] + (["lib/python3.11/site-packages/f180_selftest.pyc"] if flavor == "python-qt" else
                                    ["Mod/Fission180/InitGui.py", "Mod/Fission180/Init.py"]):
    if need not in home_files:
        bad("missing in the asset zips: " + need)
dyn = [op for op in links if op[1].startswith("lib/python3.11/lib-dynload/")]
pyside = sorted(op[1].split("/")[-1] for op in links if "/PySide6/" in op[1])
show("install plan", ["stamp %s" % (stamp[0] if stamp else "MISSING"),
                      "%d zips (%d files, %.1f MB unpacked), %d native module links (%d in lib-dynload)"
                      % (len(zips), len(home_files), unpacked / 1e6, len(links), len(dyn)),
                      "PySide6 modules: " + " ".join(pyside),
                      "numpy native modules: %d" % sum(1 for op in links if "/numpy/" in op[1]),
                      "pivy: %s" % ("yes" if any("/pivy/" in op[1] for op in links) else "no")])

# --- the flavour's required parts ------------------------------------------------------------------------
env = {op[1]: op[2] for op in plan if op[0] == "env" and len(op) == 3}
def has_link(suffix):
    return any(op[1].endswith(suffix) for op in links)
def module_links(part):
    return sum(1 for op in links if part in op[1])
cacert_n = 0
for zn in zips:
    an = "assets/" + zn
    if an in names:
        inner = zipfile.ZipFile(z.open(an))
        if "ssl/cacert.pem" in inner.namelist():
            cacert_n = inner.read("ssl/cacert.pem").count(b"-----BEGIN CERTIFICATE-----")
required = [
    ("numpy", module_links("/numpy/") > 0 and "lib/python3.11/site-packages/numpy/__init__.pyc" in home_files,
     "%d native modules" % module_links("/numpy/")),
    ("PySide6 QtCore QtGui QtWidgets",
     all(has_link("/PySide6/%s.abi3.so" % m) for m in ("QtCore", "QtGui", "QtWidgets")), ""),
    ("CA bundle ssl/cacert.pem (Python's ssl)", cacert_n >= 100
     and env.get("SSL_CERT_FILE") == "${F180_HOME}/ssl/cacert.pem"
     and "lib/python3.11/site-packages/sitecustomize.pyc" in home_files,
     "%d certificates, SSL_CERT_FILE %s, sitecustomize" % (cacert_n, env.get("SSL_CERT_FILE", "not set"))),
]
if flavor == "fission":
    required += [
        ("FreeCAD's core libraries (FreeCADBase, App, Gui)",
         all(n in own for n in ("libFreeCADBase.so", "libFreeCADApp.so", "libFreeCADGui.so")), ""),
        ("FreeCAD's Part module (lib/Part.so)", has_link("lib/Part.so"), ""),
        ("Coin (libCoin.so)", "libCoin.so" in own, ""),
        ("OpenCASCADE (libTKernel.so) and its licence", "libTKernel.so" in own
         and "share/doc/opencascade/LICENSE_LGPL_21.txt" in home_files
         and "share/doc/opencascade/OCCT_LGPL_EXCEPTION.txt" in home_files, ""),
        ("pivy", module_links("/pivy/") > 0 and "lib/python3.11/site-packages/pivy/__init__.pyc" in home_files, ""),
        ("Fission180XR (VR)", has_link("Fission180XR.so"), ""),
    ]
missing = [what for what, ok, _ in required if not ok]
show("required parts (%s)" % flavor, ["%s %s%s" % ("ok     " if ok else "MISSING", what, " (%s)" % detail if detail else "")
                                      for what, ok, detail in required])
allow_missing = os.environ.get("F180_ALLOW_MISSING") == "1"
if missing and not allow_missing:
    for what in missing:
        bad("required part missing: " + what)

# --- sizes -----------------------------------------------------------------------------------------------
parts = {}
def part(n):
    b = os.path.basename(n)
    if n.startswith("assets/f180/"):
        return "assets " + b
    if b.startswith(("libQt6", "libplugins_")) or b == "libc++_shared.so":
        return "Qt + libc++"
    if "PySide6" in b or "shiboken" in b or "pyside6" in b:
        return "PySide6 + shiboken6"
    if ".numpy." in b:
        return "numpy"
    if "pivy" in b or b in ("libCoin.so", "libgl4es_f180.so", "libGLU.so"):
        return "Coin + gl4es + pivy"
    if b.startswith("libpython") or ".dyn." in b or "_python.so" in b or "_chaquopy.so" in b:
        return "Python"
    if b.startswith(("libTK",)):
        return "OpenCASCADE"
    if n.startswith("lib/"):
        return "other libraries (FreeCAD, deps)"
    return "other (dex, resources, manifest)"
for i in z.infolist():
    k = part(i.filename)
    c, u = parts.get(k, (0, 0))
    parts[k] = (c + i.compress_size, u + i.file_size)
lib_unpacked = sum(i.file_size for i in z.infolist() if i.filename.startswith("lib/"))
size = os.path.getsize(apk)
show("sizes (MB, in the APK / unpacked)", ["%-34s %8.1f %8.1f" % (k, c / 1e6, u / 1e6) for k, (c, u) in sorted(parts.items())]
     + ["APK file: %.1f MB; on the headset after the first start about %.1f MB (APK + installed libraries "
        "%.1f + unpacked files %.1f)" % (size / 1e6, (size + lib_unpacked + unpacked) / 1e6, lib_unpacked / 1e6, unpacked / 1e6)])

if problems:
    for p in problems:
        print("[Fission 180] check: PROBLEM: " + p)
    sys.exit(1)
if missing:   # only here with F180_ALLOW_MISSING=1
    for what in missing:
        print("[Fission 180] check: WARNING: required part missing (allowed by F180_ALLOW_MISSING=1): " + what)
    print("[Fission 180] check: WARNING: this APK is INCOMPLETE: not for the headset")
    sys.exit(3)
EOF
rc=$?
case "${rc}" in
    0) ;;
    3) INCOMPLETE=1 ;;
    *) FAILED=1 ;;
esac
VARIANT_SEEN="$(grep -q "^application-debuggable" "${TMP}/badging.txt" && echo debug || echo release)"

grep -E "Verified using v[234]|Signer #1 certificate SHA-256|apksigner verify" "${TMP}/verify.txt" | sed 's/^/    /'
grep -qE "Verified using v[23] scheme .*: true" "${TMP}/verify.txt" || { echo "[Fission 180] check: PROBLEM: no v2/v3 signature"; FAILED=1; }
grep -q "apksigner verify: ok" "${TMP}/verify.txt" || FAILED=1

if [ "${FAILED}" != 0 ]; then
    echo "[Fission 180] check_apk: FAILED (${VARIANT_SEEN} variant, ${APK})"
    exit 1
elif [ "${INCOMPLETE}" != 0 ]; then
    echo "[Fission 180] check_apk: INCOMPLETE, required parts missing (allowed by F180_ALLOW_MISSING=1; ${VARIANT_SEEN} variant, ${APK})"
else
    echo "[Fission 180] check_apk: passed (${VARIANT_SEEN} variant, ${APK})"
fi
