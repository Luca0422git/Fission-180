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
# - the app's icon: the manifest names one and the APK holds ic_launcher.png in all five densities
# - every file in lib/arm64-v8a is lib*.so (Android installs nothing else), AArch64, and every
#   library it needs is in the APK or one of Android's public NDK libraries (API 34); no
#   build-machine paths; one Qt, one libc++_shared.so
# - Qt's Android platform plugin is the one rebuilt with the touch fix (deps/qt-android-plugin), not
#   the Qt kit's: it uses QPlatformWindow::mapToGlobalF and no longer QWindow::mapToGlobal(QPointF)
#   (with the kit's, taps in menus, drop-downs and dialogs land in the wrong place)
# - the GL-symbol gate (gl4es-proof.md section 4): no library calls a plain OpenGL name
#   (gl*/glX*/glu*) except Qt's own libraries and PySide6's Qt modules, which use the real
#   OpenGL ES; plain egl* only in Qt, PySide6, Fission180XR, gl4es and the OpenXR loader
# - the install plan: every zip and every linked library exists; no ELF file inside a zip;
#   the standard library zip is stored (zipimport needs no zlib)
# - FreeType: every FT_* reference outside Qt carries the version F180_FREETYPE_2.14.1, so it binds
#   to our libfreetype.so and never to the copy inside libQt6Gui (deps/freetype/build.sh)
# - fission: the load groups (stage.py's docstring says why). Group 1: libfission180_app.so (which
#   main() dlopen()s) needs FreeCAD's core libraries and no module; main()'s own library needs none
#   of FreeCAD's. Group 2: libfission180_mods.so (sitecustomize.py dlopen()s it, the plan's
#   F180_LOAD_GROUP names it) needs group 1's libraries in group 1's breadth-first load order first,
#   then every FreeCAD module, Fission180XR and pivy; a NEEDED name Android cannot install
#   (PartGui.so -> "Part.so") is allowed only as the SONAME of a library group 2 needs
# - licences: share/doc/licenses/ holds every part's texts (none missing)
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

F180_ANDROID="${F180_ANDROID}" "${HOST_PY}" -I - "${APK}" "${FLAVOR}" "${TMP}" "${F180_LLVM}" "${F180_TRIPLE}" "${F180_REPO}" "${EXPECT_VARIANT}" <<'EOF'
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
    "android.permission.MANAGE_EXTERNAL_STORAGE (designs in shared Documents)": "android.permission.MANAGE_EXTERNAL_STORAGE",
    "com.oculus.supportedDevices quest2|quest3|quest3s|questpro": '"quest2|quest3|quest3s|questpro"',
    "com.oculus.vr.focusaware": "com.oculus.vr.focusaware",
    "more processor, less graphics chip (Quest 3, 3S)": "com.oculus.trade_cpu_for_gpu_amount",
    "FissionActivity": "org.fission180.FissionActivity",
    "extractNativeLibs=true": "extractNativeLibs(0x010104ea)=true",
    "extract_android_style none": '"none"',
    "hand tracking (oculus.software.handtracking, optional)": "oculus.software.handtracking",
    "com.oculus.permission.HAND_TRACKING": "com.oculus.permission.HAND_TRACKING",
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

# --- the app's icon (its Library tile): Fission's own mark in every density --------------------------
z = zipfile.ZipFile(apk)
names = z.namelist()
# aapt2: "application-icon-160:'res/mipmap-mdpi-v4/ic_launcher.png'" per density, and
# "application: label='...' icon='res/...'" (icon='' when the manifest names none).
icons = dict(re.findall(r"^application-icon-(\d+):'([^']*)'", badging, re.M))
app_icon = re.search(r"^application: .*?icon='([^']*)'", badging, re.M)
icon_lines = []
# (a release build shortens resource paths, e.g. res/9w.png: the path aapt2 names is checked as a PNG
#  of the density's launcher size, 48 dp = 48 px at 160 dpi, not by its name)
for dpi, density in (("160", "mdpi"), ("240", "hdpi"), ("320", "xhdpi"), ("480", "xxhdpi"), ("640", "xxxhdpi")):
    path = icons.get(dpi, "")
    data = z.read(path) if path in names else b""
    size = int.from_bytes(data[16:20], "big") if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR" else 0
    ok = size == 48 * int(dpi) // 160
    icon_lines.append(("ok      " if ok else "MISSING ") + "%s (%s dpi): %s%s" % (
        density, dpi, path or "-", " (%d px)" % size if size else ""))
    if not ok:
        bad("app icon: no ic_launcher.png for %s (%s dpi) in the APK (android/res/mipmap-%s, "
            "tools/fission180/make_app_icons.py)" % (density, dpi, density))
if not app_icon or not app_icon.group(1):
    bad("app icon: the manifest's <application> names no android:icon (@mipmap/ic_launcher)")
show("app icon (android:icon=@mipmap/ic_launcher)",
     ["application icon: %s" % (app_icon.group(1) if app_icon and app_icon.group(1) else "NONE")] + icon_lines)

# --- libraries ---------------------------------------------------------------------------------------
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
dyn_cache = {}
def dynsec(base):
    if base not in dyn_cache:
        dyn_cache[base] = subprocess.run([readelf, "-h", "-d", os.path.join(tmp, "lib", base)],
                                         capture_output=True, text=True).stdout
    return dyn_cache[base]
def needed_of(base):
    return re.findall(r"\(NEEDED\)\s+Shared library: \[(.*?)\]", dynsec(base))
soname_of = {}
for base in own:
    m = re.search(r"\(SONAME\)\s+Library soname: \[(.*?)\]", dynsec(base))
    soname_of[base] = m.group(1) if m else None
app_lib = "libfission180_app.so"
mods_lib = "libfission180_mods.so"
group = set(needed_of(mods_lib)) if mods_lib in own else set()
by_soname = {so: b for b, so in soname_of.items() if so and so != b and b in group}
via_group = set()
ft_unversioned, ft_versioned = [], 0
for base in sorted(own):
    p = os.path.join(tmp, "lib", base)
    out = dynsec(base)
    machine = (re.search(r"Machine:\s+(.*)", out) or [None, "?"])[1].strip()
    if machine != "AArch64":
        bad("%s is %s, not AArch64" % (base, machine))
    for need in needed_of(base):
        if need in own:
            continue
        if need in public:
            used_public.add(need)
            continue
        if need in by_soname:   # loaded already, in the group of libfission180_mods.so
            via_group.add("%s=%s" % (need, by_soname[need]))
            continue
        bad("%s needs %s, which is neither in the APK nor an Android public library" % (base, need))
    for rp in re.findall(r"\((?:RUNPATH|RPATH)\)\s+Library r\w*path: \[(.*?)\]", out):
        absolute = [x for x in rp.split(":") if x.startswith("/")]
        if absolute:   # harmless on the headset (no such folder), but worth knowing
            host_paths.append("%s RUNPATH %s" % (base, rp))
    undef = subprocess.run([nm, "-D", "--undefined-only", p], capture_output=True, text=True).stdout.split()
    if not gl_ok.fullmatch(base):   # FreeType through our versioned library only (Qt has its own copy)
        dynsyms = subprocess.run([readelf, "--dyn-syms", "--wide", p], capture_output=True, text=True).stdout
        for line in dynsyms.splitlines():
            f = line.split()
            if len(f) >= 8 and f[6] == "UND" and f[7].startswith("FT_"):
                if f[7].endswith("@F180_FREETYPE_2.14.1"):
                    ft_versioned += 1
                else:
                    ft_unversioned.append("%s:%s" % (base, f[7]))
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
    # (the Android folder too: a build machine may keep it outside the repository, the home
    # server's /android-cache)
    for needle in (repo.encode(), b"/.fission180-cache/") + ((os.environ["F180_ANDROID"].encode(),) if os.environ.get("F180_ANDROID") else ()):
        if needle in data:
            host_paths.append("%s contains %s" % (base, needle.decode()))
            break
if ft_unversioned:
    bad("unversioned FreeType references (could bind to Qt's FreeType): " + " ".join(ft_unversioned[:10]))
show("libraries", ["%d in lib/arm64-v8a, all lib*.so, AArch64" % len(own),
                   "Android public libraries used: " + " ".join(sorted(used_public)),
                   "FreeType references outside Qt: %d, all with the version F180_FREETYPE_2.14.1: %s"
                   % (ft_versioned + len(ft_unversioned), "yes" if not ft_unversioned else "NO"),
                   "NEEDED names found through the load group's SONAMEs: %d" % len(via_group),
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
# Qt's platform plugin: the rebuilt one (deps/qt-android-plugin/touch-mapping.patch changes the
# references of touchAdd(): + QPlatformWindow::mapToGlobalF(QPointF), - QWindow::mapToGlobal(QPointF)).
qpa = "libplugins_platforms_qtforandroid_arm64-v8a.so"
if qpa not in own:
    bad("no Qt platform plugin " + qpa)
else:
    qpa_undef = subprocess.run([nm, "-D", "--undefined-only", os.path.join(tmp, "lib", qpa)],
                               capture_output=True, text=True).stdout
    qpa_fixed = ("_ZNK15QPlatformWindow12mapToGlobalFERK7QPointF" in qpa_undef
                 and "_ZNK7QWindow11mapToGlobalERK7QPointF" not in qpa_undef)
    show("Qt platform plugin (%s)" % qpa,
         ["rebuilt with the touch fix (deps/qt-android-plugin): %s" % ("yes" if qpa_fixed else
          "NO: the Qt kit's own, taps in menus, drop-downs and dialogs land in the wrong place")])
    if not qpa_fixed:
        bad("%s is not the rebuilt one with the touch fix (tools/fission180/android/deps/qt-android-plugin/build.sh)" % qpa)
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
lic_readme = ""
for zn in zips:
    an = "assets/" + zn
    if an in names:
        inner = zipfile.ZipFile(z.open(an))
        if "share/doc/licenses/README.txt" in inner.namelist():
            lic_readme = inner.read("share/doc/licenses/README.txt").decode()
lic_names = {l.split()[0] for l in lic_readme.splitlines()[3:] if l.strip()}
lic_need = {"Qt", "PySide6", "Python", "numpy", "libcxx", "OpenSSL"}
if flavor == "fission":
    lic_need |= {"Fission180", "Coin", "gl4es", "pivy", "OpenCASCADE", "FreeType", "Boost", "Xerces-C",
                 "OpenXR-loader"}
required.append(("licence texts (share/doc/licenses)", lic_readme != "" and "MISSING" not in lic_readme
                 and lic_need <= lic_names, "%d parts" % len(lic_names)))
if flavor == "fission":
    main_needed = needed_of(main_lib) if main_lib in own else []
    fc_in_main = [n for n in main_needed if n.startswith(("libFreeCAD", "libCoin", "libTK", "libpym."))]
    module_libs = sorted({op[2] for op in links if op[1].startswith(("lib/", "Mod/"))
                          and not op[1].startswith("lib/python3.11/")}
                         | {op[2] for op in links if "/pivy/" in op[1]})
    fc_libs = sorted(b for b in own if b.startswith("libFreeCAD"))
    app_needed = needed_of(app_lib) if app_lib in own else []
    mods_needed = needed_of(mods_lib) if mods_lib in own else []
    # group 1 in the Android linker's breadth-first order (Android's own libraries as leaves)
    g1, queue, seen = [], [app_lib], {app_lib}
    while queue:
        b = queue.pop(0)
        g1.append(b)
        if b in own:
            for n in needed_of(b):
                if n not in seen:
                    seen.add(n)
                    queue.append(n)
    outside1 = [b for b in fc_libs if b not in app_needed]
    modules_in_g1 = [b for b in module_libs if b in seen]
    outside2 = [b for b in module_libs if b not in group]
    prefix_ok = mods_needed[:len(g1)] == g1
    # what Qt loaded before main() (its own groups), first in group 1 and in Qt's order
    qt_order = ["lib%s.so" % x.split(";")[-1] for x in qt_libs]
    qt_first_ok = [n for n in app_needed if n in qt_order] == qt_order and app_needed[:len(qt_order)] == qt_order
    plan_env = env.get("F180_LOAD_GROUP")
    show("load groups (libfission180_app.so, libfission180_mods.so)",
         ["group 1: libfission180_app.so needs FreeCAD's core libraries (%s): %s; modules in group 1: %s"
          % (" ".join(fc_libs), "yes" if not outside1 else "NO, missing " + " ".join(outside1),
             " ".join(modules_in_g1) or "none"),
          "group 1 starts with what Qt loaded before main(), in Qt's order (%s ... %s): %s"
          % (qt_order[0] if qt_order else "?", qt_order[-1] if qt_order else "?", "yes" if qt_first_ok else "NO"),
          "group 1 in load order: %d libraries; libfission180_mods.so needs them first, in that order: %s"
          % (len(g1), "yes" if prefix_ok else "NO"),
          "group 2: FreeCAD / Fission180XR / pivy modules: %d, all needed by libfission180_mods.so: %s"
          % (len(module_libs), "yes" if not outside2 else "NO, missing: " + " ".join(outside2[:8])),
          "the install plan names it (F180_LOAD_GROUP, read by sitecustomize): %s" % (plan_env or "NO"),
          "main()'s library needs FreeCAD's: %s" % (" ".join(fc_in_main) or "no (they load in group 1, on Qt's main thread)"),
          "NEEDED names found through group 2's SONAMEs, e.g.: " + " ".join(sorted(via_group)[:5])])
    if app_lib not in own or mods_lib not in own:
        bad("no libfission180_app.so / libfission180_mods.so (FreeCAD's load groups)")
    else:
        app_defs = subprocess.run([nm, "-D", "--defined-only", os.path.join(tmp, "lib", app_lib)],
                                  capture_output=True, text=True).stdout
        for sym in ("fission180_app_main", "fission180_app_console", "readlink", "_ZN14QSurfaceFormat16setDefaultFormatERKS_"):
            if not re.search(r" T %s$" % re.escape(sym), app_defs, re.M):
                bad("libfission180_app.so does not define %s" % sym)
    cmd_lib = "libfission180_cmd.so"   # the program that makes toolpaths (native/fission_cmd.cpp)
    if cmd_lib not in own:
        bad("no %s (FreeCAD without a window)" % cmd_lib)
    else:
        head = subprocess.run([readelf, "-l", os.path.join(tmp, "lib", cmd_lib)], capture_output=True, text=True).stdout
        if "/system/bin/linker64" not in head:
            bad("%s is not a program (no interpreter /system/bin/linker64)" % cmd_lib)
        cmd_defs = subprocess.run([nm, "-D", "--defined-only", os.path.join(tmp, "lib", cmd_lib)],
                                  capture_output=True, text=True).stdout
        if "QStandardPaths16writableLocation" not in cmd_defs:
            bad("%s does not answer Qt's question for the user's folders" % cmd_lib)
    if outside1 or modules_in_g1:
        bad("group 1 (libfission180_app.so): core libraries missing %s, modules in it %s" % (outside1, modules_in_g1))
    if outside2:
        bad("not in group 2 (libfission180_mods.so): " + " ".join(outside2))
    if not prefix_ok:
        bad("libfission180_mods.so does not start with group 1's load order")
    if not qt_first_ok:
        bad("libfission180_app.so does not need Qt's preloaded libraries first, in Qt's order: %s" % app_needed[:len(qt_order) + 2])
    if plan_env != mods_lib:
        bad("the install plan does not set F180_LOAD_GROUP=%s" % mods_lib)
    if fc_in_main:
        bad("main()'s library needs FreeCAD libraries itself (they would load in a second group): " + " ".join(fc_in_main))
    required += [
        ("Khronos OpenXR loader (libopenxr_loader.so)", "libopenxr_loader.so" in own, ""),
        ("FreeCAD's core libraries (FreeCADBase, App, Gui)",
         all(n in own for n in ("libFreeCADBase.so", "libFreeCADApp.so", "libFreeCADGui.so")), ""),
        ("FreeCAD's Part module (lib/Part.so)", has_link("lib/Part.so"), ""),
        ("Coin (libCoin.so)", "libCoin.so" in own, ""),
        ("OpenCASCADE (libTKernel.so) and its licence", "libTKernel.so" in own
         and "share/doc/opencascade/LICENSE_LGPL_21.txt" in home_files
         and "share/doc/opencascade/OCCT_LGPL_EXCEPTION.txt" in home_files, ""),
        ("pivy", module_links("/pivy/") > 0 and "lib/python3.11/site-packages/pivy/__init__.pyc" in home_files, ""),
        ("PyYAML (FreeCAD's CAM reads its cutting tools with it)",
         "lib/python3.11/site-packages/yaml/__init__.pyc" in home_files, ""),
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
