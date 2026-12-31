# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180 on the Quest (W4b, app shell): stage everything the APK carries.

Run by build_apk.sh with the build machine's Python 3.11 (python3.11 -I stage.py ...). It writes
PACKAGE_DIR, the folder androiddeployqt copies over Qt's own template
(QT_ANDROID_PACKAGE_SOURCE_DIR):

  AndroidManifest.xml, build.gradle, src/org/fission180/FissionActivity.java,
  res/mipmap-*/ic_launcher.png   (the app's icon)
  libs/arm64-v8a/*.so      every native library except Qt's (androiddeployqt adds Qt's, from the one
                           Qt kit, together with libc++_shared.so)
  assets/f180/install.txt  FissionActivity's plan: zips to unpack (with their file counts, for the
                           progress it logs), links to make, environment, the build's stamp
  assets/f180/*.zip        the files Python and FreeCAD read, laid out as <F180_HOME>/...

and STAGE_DIR/report.json (what went in, what is missing).

The layout under F180_HOME (= <app files>/f180) is FreeCAD's own install layout plus Python's:
  bin/Fission180                      empty; argv[0] (FreeCAD's home = bin/..; Python's landmark)
  lib/python311.zip                   the standard library, compiled, stored (no zlib needed)
  lib/python3.11/lib-dynload/*.so     links to the installed native libraries
  lib/python3.11/site-packages/       PySide6, shiboken6, numpy, pivy, yaml (compiled, no sources),
                                      sitecustomize (Python's ssl uses the CA bundle below)
  ssl/cacert.pem                      CA certificates (certifi's bundle; SSL_CERT_FILE points here)
  lib/, Mod/, Ext/, share/ ...        FreeCAD's install (fission flavour), Mod/Fission180 in its own zip
  share/doc/opencascade/              OCCT's licence and LGPL exception (when OCCT is in the APK)
  share/doc/licenses/<part>/          the licence texts of everything in the APK (--licence), README.txt

Load groups (fission flavour): Android's C++ runtime compares type_info by address, and the
Android linker resolves a library's symbols within the group of the dlopen() call that loaded it, so
a type without a key function (Xerces' DOM interfaces, Boost's exception wrappers, PyCXX's
exceptions, ...) gets one type_info copy per group: dynamic_cast and catch fail across two groups
(measured: Xerces verifier, .fission180-cache/android/verify/xerces-c). Python's import of every
extension module is its own dlopen(). So every native library and Python module of FreeCAD,
Fission180XR and pivy is listed in STAGE_DIR/preload.txt: FreeCAD's core libraries (libFreeCAD*)
load with libfission180_app.so (group 1, main() dlopen()s it); all the others load together as group
2 through libfission180_mods.so, whose NEEDED list starts with group 1's own load order (so both
groups bind every symbol group 1 knows to the same definition), when Python first imports one of
them (python/sitecustomize.py; the install plan's F180_LOAD_GROUP): FreeCAD's GUI modules read
FreeCAD's preferences in static constructors, so they cannot load before FreeCAD's App has started.
Python's import then finds each already loaded (same file) and reuses it. Group 2 also resolves
NEEDED names Android never installs (PartGui.so needs "Part.so"): the linker matches them against
the SONAME of a library of the group (bionic linker.cpp find_loaded_library_by_soname; every direct
NEEDED of the group's root is read, SONAME included, before any of their own NEEDED).

Native files: Android installs only lib*.so files from the APK (and only those are on the app's
library path), so every ELF goes to libs/arm64-v8a. A library others link by name keeps its name
(it must already be lib*.so). A Python module (QtCore.abi3.so, _ssl.cpython-311.so, ...) gets a
unique lib*.so name ("libpym.<where>.<name>.so") and FissionActivity links its Python path to it.

Python code: FreeCAD's and Fission's keep their .py files plus __pycache__/*.cpython-311.pyc
(unchecked-hash, so the source is never re-read): FreeCAD executes Init.py / InitGui.py from
source and Fission finds its commands by listing *_ui.py files (commands.py _feature_commands),
so the layout must stay as on the PC (startup.md E1-02). Third-party packages and the standard
library ship compiled only (no sources), as Chaquopy and python-for-android do.
"""
import argparse
import hashlib
import json
import os
import py_compile
import re
import shutil
import stat
import subprocess
import sys
import zipfile

PY_TAG = "cpython-311"
STDLIB_SKIP = ("test/", "idlelib/", "tkinter/", "turtledemo/", "lib2to3/tests/", "ensurepip/",
               "distutils/tests/", "unittest/test/", "ctypes/test/", "sqlite3/test/", "turtle.",
               "venv/scripts/")
SITE_SKIP_DIRS = {"tests", "test", "__pycache__", "include", "jar", "typesystems", "glue",
                  "scripts", "_pyinstaller"}
SITE_SKIP_EXT = (".pyi", ".pxd", ".h", ".c", ".cpp", ".a", ".la", ".lib", ".cmake", ".pc")
FREECAD_SKIP_TOP = ("include/", "lib/cmake/", "lib/pkgconfig/", "share/pkgconfig/", "share/doc/", "share/man/",
                    "share/applications/", "share/metainfo/", "share/mime/", "share/icons/",
                    "share/thumbnailers/")
# FreeCAD's modules for a Python started outside FreeCAD ("import FreeCAD" from python3): the app
# never loads them, FreeCAD registers FreeCAD and FreeCADGui as built-in modules itself
# (src/App/Application.cpp: PyImport_AppendInittab("FreeCAD", ...); src/Gui/Application.cpp).
FREECAD_SKIP_FILES = {
    "lib/FreeCAD.so": "FreeCAD's module for an outside Python; the app registers FreeCAD itself",
    "lib/FreeCADGui.so": "FreeCAD's GUI module for an outside Python; the app registers FreeCADGui itself",
}
LIB_NAME = re.compile(r"lib[A-Za-z0-9._+-]+\.so")
QT_DEPLOYED = re.compile(r"(libQt6\w+_arm64-v8a\.so|libplugins_\w+_arm64-v8a\.so|libc\+\+_shared\.so)")

# PySide6 modules FreeCAD and Fission import (dependencies.md 3, deps/qt-pyside/build.sh PYSIDE_NEEDED
# without QtTest, which only the PC's tests use).
PYSIDE_KEEP = ["QtCore", "QtGui", "QtWidgets", "QtSvg", "QtSvgWidgets", "QtUiTools", "QtNetwork",
               "QtOpenGL", "QtOpenGLWidgets", "QtPrintSupport", "QtXml", "QtConcurrent"]


def log(msg):
    print("[Fission 180] stage: " + msg, flush=True)


def is_elf(path):
    try:
        with open(path, "rb") as f:
            return f.read(4) == b"\x7fELF"
    except OSError:
        return False


class Elf:
    """What llvm-readelf says about one ELF file (cached)."""
    cache = {}
    readelf = None

    def __init__(self, path):
        out = subprocess.run([self.readelf, "-h", "-d", "-l", "--wide", path],
                             capture_output=True, text=True, check=True).stdout
        self.machine = (re.search(r"Machine:\s+(.*)", out) or [None, "?"])[1].strip()
        self.type = (re.search(r"Type:\s+(\w+)", out) or [None, "?"])[1]
        self.needed = re.findall(r"\(NEEDED\)\s+Shared library: \[(.*?)\]", out)
        sonames = re.findall(r"\(SONAME\)\s+Library soname: \[(.*?)\]", out)
        self.soname = sonames[0] if sonames else None
        self.interp = "INTERP" in out and "Requesting program interpreter" in out

    @classmethod
    def of(cls, path):
        real = os.path.realpath(path)
        if real not in cls.cache:
            cls.cache[real] = Elf(real)
        return cls.cache[real]


class Stage:
    def __init__(self, a):
        self.a = a
        self.home = os.path.join(a.stage, "home")          # mirror of F180_HOME, zipped by group
        self.package = a.package
        self.libs = {}       # APK lib name -> source path
        self.links = {}      # path under F180_HOME -> APK lib name
        self.groups = {}     # path under F180_HOME -> asset zip name
        self.touch = []
        self.env = []        # (name, value) the activity sets (value may use ${F180_HOME} etc.)
        self.preload = []    # APK names loaded as one group before Python starts (fission flavour)
        self.preloading = False
        self.report = {"flavor": a.flavor, "notes": [], "missing": [], "python_modules": 0,
                       "compiled": {"sourceless": 0, "cached": 0}, "packages": {}}
        self.runtime_home = "/data/user/0/%s/files/f180" % a.package_name
        for d in (self.home, self.package):
            if os.path.exists(d):
                shutil.rmtree(d)
        os.makedirs(self.home)
        os.makedirs(os.path.join(self.package, "libs", "arm64-v8a"))
        os.makedirs(os.path.join(self.package, "assets", "f180"))
        # Where NEEDED names are looked up (first hit wins).
        self.search = []
        for d in [a.python_libdir, os.path.join(a.prefix, "lib")] + a.lib_dir:
            if d and os.path.isdir(d):
                self.search.append(d)

    # -- bookkeeping --------------------------------------------------------------------------
    def note(self, msg):
        self.report["notes"].append(msg)
        log(msg)

    def put_file(self, rel, src, group):
        dst = os.path.join(self.home, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
        self.groups[rel] = group

    def put_bytes(self, rel, data, group):
        dst = os.path.join(self.home, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as f:
            f.write(data)
        self.groups[rel] = group

    def add_lib(self, src, name=None):
        name = name or os.path.basename(src)
        if not LIB_NAME.fullmatch(name):
            raise SystemExit("[Fission 180] stage: %s cannot be an APK library name" % name)
        old = self.libs.get(name)
        if old and os.path.realpath(old) != os.path.realpath(src):
            if open(old, "rb").read() != open(src, "rb").read():
                raise SystemExit("[Fission 180] stage: two different files want the name %s: %s, %s"
                                 % (name, old, src))
        self.libs[name] = src
        return name

    @staticmethod
    def mangle(rel):
        r = rel
        for prefix, short in (("lib/python3.11/site-packages/", "sp/"),
                              ("lib/python3.11/lib-dynload/", "dyn/"),
                              ("lib/python3.11/", "py/")):
            if r.startswith(prefix):
                r = short + r[len(prefix):]
                break
        name = "libpym." + r.replace("/", ".")
        if not name.endswith(".so"):
            name += ".so"
        if not LIB_NAME.fullmatch(name):
            raise SystemExit("[Fission 180] stage: cannot name %s for the APK" % rel)
        return name

    def add_native(self, src, rel):
        """An ELF found at REL (under F180_HOME)."""
        e = Elf.of(src)
        if self.a.machine not in e.machine:
            raise SystemExit("[Fission 180] stage: %s is not %s (%s)" % (src, self.a.machine, e.machine))
        if e.interp or e.type == "EXEC":
            self.note("left out (a program, not a library): %s" % rel)
            return
        base = os.path.basename(rel)
        if LIB_NAME.fullmatch(base) and (e.soname in (None, base)):
            name = self.add_lib(src, base)     # found by the linker under its own name
        elif e.soname and LIB_NAME.fullmatch(e.soname):
            # A Python module other libraries link (FreeCAD's Part.so built with SONAME
            # libPart.so): the APK carries it under its SONAME, Python finds it through a link.
            name = self.add_lib(src, e.soname)
            self.links[rel] = e.soname
            self.report["python_modules"] += 1
        else:
            name = self.add_lib(src, self.mangle(rel))
            self.links[rel] = name
            self.report["python_modules"] += 1
        if self.preloading and name not in self.preload:
            self.preload.append(name)

    # -- Python code ----------------------------------------------------------------------------
    def compile_sourceless(self, src, rel, group):
        """X.py -> X.pyc next to where X.py would be (no source shipped)."""
        dst_rel = rel[:-3] + ".pyc"
        dst = os.path.join(self.home, dst_rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        py_compile.compile(src, cfile=dst, dfile=self.runtime_home + "/" + rel, doraise=True,
                           invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        self.groups[dst_rel] = group
        self.report["compiled"]["sourceless"] += 1

    def compile_cached(self, src, rel, group):
        """X.py kept, plus __pycache__/X.cpython-311.pyc that Python uses without reading X.py."""
        self.put_file(rel, src, group)
        d, f = os.path.split(rel)
        pyc_rel = os.path.join(d, "__pycache__", f[:-3] + "." + PY_TAG + ".pyc")
        dst = os.path.join(self.home, pyc_rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        py_compile.compile(src, cfile=dst, dfile=self.runtime_home + "/" + rel, doraise=True,
                           invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        self.groups[pyc_rel] = group
        self.report["compiled"]["cached"] += 1

    def add_tree(self, src_root, dest_rel, group, mode, skip=None):
        """Every file under SRC_ROOT to DEST_REL: ELF -> libs, .py -> compiled (MODE), rest copied."""
        n = 0
        for d, dirs, files in os.walk(src_root):
            dirs[:] = sorted(x for x in dirs if x != "__pycache__")
            for f in sorted(files):
                src = os.path.join(d, f)
                rel_in = os.path.relpath(src, src_root)
                rel = os.path.normpath(os.path.join(dest_rel, rel_in))
                if os.path.islink(src) and not os.path.exists(src):
                    continue
                if skip and skip(rel_in):
                    continue
                if f.endswith((".pyc", ".pyo")):
                    continue
                if is_elf(src):
                    self.add_native(src, rel)
                elif f.endswith(".py"):
                    if mode == "cached" or f in ("Init.py", "InitGui.py"):
                        self.compile_cached(src, rel, group)
                    else:
                        self.compile_sourceless(src, rel, group)
                else:
                    self.put_file(rel, src, group)
                n += 1
        return n

    # -- the pieces -----------------------------------------------------------------------------
    def python(self):
        a = self.a
        self.add_lib(a.python_lib, "libpython3.11.so")
        # Standard library: one zip, entries stored (zipimport then needs no zlib), without
        # tests, IDLE, Tk and pip's bundled wheels.
        out = os.path.join(self.home, "lib", "python311.zip")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        kept = skipped = 0
        with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as dst:
            if a.stdlib_zip:
                with zipfile.ZipFile(a.stdlib_zip) as src:
                    for info in src.infolist():
                        name = info.filename
                        if info.is_dir() or name.startswith(STDLIB_SKIP) or name.endswith(".exe"):
                            skipped += 1
                            continue
                        dst.writestr(zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0)), src.read(info))
                        kept += 1
            else:  # a stdlib folder of .py files: compile each (a .pyc without its .py: taken as is)
                for d, dirs, files in os.walk(a.stdlib_dir):
                    dirs[:] = sorted(x for x in dirs if x not in ("__pycache__", "site-packages", "lib-dynload"))
                    cache = os.path.join(d, "__pycache__")
                    if os.path.isdir(cache):
                        for f in sorted(os.listdir(cache)):
                            m = re.fullmatch(r"(\w+)\.%s\.pyc" % PY_TAG, f)
                            if m and not os.path.exists(os.path.join(d, m.group(1) + ".py")):
                                rel = os.path.relpath(os.path.join(d, m.group(1) + ".pyc"), a.stdlib_dir)
                                if rel.startswith(STDLIB_SKIP):
                                    skipped += 1
                                    continue
                                with open(os.path.join(cache, f), "rb") as fh:
                                    dst.writestr(zipfile.ZipInfo(rel, date_time=(2026, 1, 1, 0, 0, 0)), fh.read())
                                kept += 1
                    for f in sorted(files):
                        if not f.endswith(".py"):
                            continue
                        src = os.path.join(d, f)
                        rel = os.path.relpath(src, a.stdlib_dir)
                        if rel.startswith(STDLIB_SKIP):
                            skipped += 1
                            continue
                        tmp = os.path.join(a.stage, "tmp.pyc")
                        py_compile.compile(src, cfile=tmp, dfile="lib/python3.11/" + rel, doraise=True,
                                           invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
                        with open(tmp, "rb") as fh:
                            dst.writestr(zipfile.ZipInfo(rel[:-3] + ".pyc", date_time=(2026, 1, 1, 0, 0, 0)),
                                         fh.read())
                        kept += 1
        self.groups["lib/python311.zip"] = "python"
        self.report["stdlib"] = {"entries": kept, "left_out": skipped, "bytes": os.path.getsize(out)}
        self.note("standard library: %d files in lib/python311.zip (%d left out)" % (kept, skipped))
        # Native standard library modules.
        n = 0
        for f in sorted(os.listdir(a.dynload)):
            src = os.path.join(a.dynload, f)
            if f.endswith(".so") and is_elf(src):
                self.add_native(src, "lib/python3.11/lib-dynload/" + f)
                n += 1
        self.note("lib-dynload: %d native modules" % n)
        # site-packages: the packages Fission needs, nothing else.
        site_rel = "lib/python3.11/site-packages"
        for pkg, required in (("shiboken6", True), ("PySide6", True), ("numpy", True),
                              ("pivy", a.flavor == "fission"), ("yaml", a.flavor == "fission")):
            site = a.yaml or a.site if pkg == "yaml" else a.site
            src = os.path.join(site, pkg)
            if not os.path.isdir(src):
                self.report["packages"][pkg] = "not in the prefix"
                msg = "%s: not in %s" % (pkg, site)
                if required:
                    self.report["missing"].append({"what": pkg, "why": msg})
                self.note(msg + (" (REQUIRED)" if required else " (optional: left out)"))
                continue

            def skip(rel_in, pkg=pkg):
                parts = rel_in.split(os.sep)
                if any(p in SITE_SKIP_DIRS for p in parts[:-1]) or rel_in.endswith(SITE_SKIP_EXT):
                    return True
                if parts[-1] in ("py.typed",):
                    return True
                if pkg == "PySide6":
                    m = re.match(r"(Qt\w+)\.(abi3|cpython-[\w-]+)\.so$", parts[-1])
                    if m and m.group(1) not in PYSIDE_KEEP:
                        return True
                    if parts[-1] == "libpyside6qml.abi3.so" or parts[0] == "QtAsyncio":
                        return True
                return False

            # pivy's _coin (C++, Coin's types) joins FreeCAD's load group (module docstring)
            self.preloading = a.flavor == "fission" and pkg == "pivy"
            n = self.add_tree(src, site_rel + "/" + pkg, "python", "sourceless", skip)
            self.preloading = False
            version = "?"
            for info in os.listdir(site):
                if info.startswith(pkg + "-") and info.endswith(".dist-info"):
                    version = info[len(pkg) + 1:-len(".dist-info")]
                    meta = os.path.join(site, info, "METADATA")
                    if os.path.isfile(meta):   # importlib.metadata.version() keeps working
                        self.put_file(site_rel + "/" + info + "/METADATA", meta, "python")
            self.report["packages"][pkg] = version
            self.note("%s %s: %d files" % (pkg, version, n))
        # Python's ssl: Android has no CA file where OpenSSL looks, and OpenSSL ignores SSL_CERT_FILE
        # there (AT_SECURE): ship certifi's bundle; sitecustomize makes ssl's default use it
        # (python/sitecustomize.py has the why), SSL_CERT_FILE names it for everything else.
        if a.cacert and os.path.isfile(a.cacert):
            data = open(a.cacert, "rb").read()
            n = data.count(b"-----BEGIN CERTIFICATE-----")
            if n < 100:
                raise SystemExit("[Fission 180] stage: %s holds only %d certificates" % (a.cacert, n))
            self.put_bytes("ssl/cacert.pem", data, "python")
            self.env.append(("SSL_CERT_FILE", "${F180_HOME}/ssl/cacert.pem"))
            self.report["cacert"] = {"certificates": n, "bytes": len(data), "source": os.path.basename(a.cacert)}
            self.note("CA bundle: %d certificates (ssl/cacert.pem)" % n)
        else:
            self.report["missing"].append({"what": "CA bundle", "why": "--cacert not given or not a file: "
                                           "Python's ssl would find no CA certificates on the Quest"})
            self.note("CA bundle: missing (REQUIRED)")
        self.compile_sourceless(os.path.join(a.app_dir, "python", "sitecustomize.py"),
                                site_rel + "/sitecustomize.py", "python")
        # The milestone's check script.
        if a.flavor == "python-qt":
            self.compile_sourceless(os.path.join(a.app_dir, "python", "f180_selftest.py"),
                                    site_rel + "/f180_selftest.py", "python")
        self.touch.append("bin/Fission180")

    def freecad(self):
        a = self.a
        root = a.freecad_install

        def skip(rel_in):
            r = rel_in.replace(os.sep, "/")
            return (r.startswith(FREECAD_SKIP_TOP) or r.endswith((".a", ".la", ".h", ".hpp", ".cmake"))
                    or r.startswith("bin/") or r in FREECAD_SKIP_FILES)
        for r in FREECAD_SKIP_FILES:
            if os.path.exists(os.path.join(root, r)):
                self.note("left out: %s (%s)" % (r, FREECAD_SKIP_FILES[r]))
        self.preloading = True

        n_fc = n_fis = 0
        for top in sorted(os.listdir(root)):
            src = os.path.join(root, top)
            if top == "Mod" and os.path.isdir(src):
                for mod in sorted(os.listdir(src)):
                    group = "fission" if mod in ("Fission180",) else "freecad"
                    m = self.add_tree(os.path.join(src, mod), "Mod/" + mod, group, "cached",
                                      lambda r: "Fission180Tests" in r.split(os.sep))
                    if group == "fission":
                        n_fis += m
                    else:
                        n_fc += m
            elif os.path.isdir(src):
                n_fc += self.add_tree(src, top, "freecad", "cached",
                                      lambda r, t=top: skip(t + "/" + r))
            elif not skip(top):
                self.put_file(top, src, "freecad")
        self.preloading = False
        # FreeCAD's own libraries first in the group (the order weak symbols are resolved in).
        core = [n for n in self.preload if n.startswith("libFreeCAD")]
        self.preload = sorted(core, key=lambda n: ("Base" not in n, "App" not in n, n)) + \
            [n for n in self.preload if n not in core]
        self.note("FreeCAD install: %d files, Fission: %d files" % (n_fc, n_fis))

    def extra_modules(self):
        """Native Python modules built outside FreeCAD's install (Fission180XR for Android)."""
        for spec in self.a.extra_module:
            rel, _, path = spec.partition("=")
            if not rel or not os.path.isfile(path):
                self.report["missing"].append({"what": rel or spec, "why": "--extra-module %s: no such file" % spec})
                continue
            self.preloading = True
            self.add_native(path, rel)
            self.preloading = False
            self.note("extra module %s (%s)" % (rel, path))

    def licences(self):
        """Licence texts of what the APK carries, under share/doc/licenses/<name>/, plus a README."""
        lines = ["Fission 180 for the Quest: licences of the parts this app carries.",
                 "Each folder holds the licence texts of one part, as published by that project.", ""]
        n = 0
        for spec in self.a.licence:
            parts = spec.split("|")
            name, what, files = parts[0], parts[1], parts[2:]
            if not re.fullmatch(r"[A-Za-z0-9._+-]+", name) or not files:
                raise SystemExit("[Fission 180] stage: bad --licence %r" % spec)
            got = []
            for path in files:
                if not os.path.isfile(path):
                    self.report["missing"].append({"what": "licence of " + name, "why": "%s: no such file" % path})
                    continue
                base = os.path.basename(path)
                if base in got:
                    base = "%d-%s" % (len(got), base)
                self.put_file("share/doc/licenses/%s/%s" % (name, base), path, "python")
                got.append(base)
                n += 1
            lines.append("%-22s %s (%s)" % (name, what, ", ".join(got) or "MISSING"))
        self.put_bytes("share/doc/licenses/README.txt", ("\n".join(lines) + "\n").encode(), "python")
        self.report["licences"] = [x.split("|")[0] for x in self.a.licence]
        self.note("licences: %d parts, %d files (share/doc/licenses)" % (len(self.a.licence), n))

    # -- the libraries' libraries -------------------------------------------------------------------
    def find(self, name):
        for d in self.search:
            p = os.path.join(d, name)
            if os.path.isfile(p):
                return p
        return None

    def closure(self):
        public = set(self.a.android_public)
        queue = sorted(self.libs)
        seen = set()
        qt = set()
        # NEEDED names that are the SONAME of a library of the preload group (PartGui.so needs
        # "Part.so", shipped as libpym.lib.Part.so with SONAME Part.so): the linker finds them
        # loaded already (module docstring). Only valid because the group's root needs them all.
        by_soname = {}
        for name in self.preload:
            so = Elf.of(self.libs[name]).soname
            if so and so != name:
                by_soname[so] = name
        via_group = set()
        while queue:
            name = queue.pop()
            if name in seen:
                continue
            seen.add(name)
            for need in Elf.of(self.libs[name]).needed:
                if need in public or need in self.libs:
                    continue
                if need in by_soname:
                    via_group.add("%s=%s" % (need, by_soname[need]))
                    continue
                if QT_DEPLOYED.fullmatch(need):
                    qt.add(need)               # androiddeployqt brings it (checked in the APK)
                    continue
                src = self.find(need)
                if src:
                    if not LIB_NAME.fullmatch(need):
                        self.report["missing"].append({"what": need, "why": "needed by %s under a name "
                                                       "Android does not install (not lib*.so)" % name})
                        continue
                    self.add_lib(src, need)
                    queue.append(need)
                else:
                    self.report["missing"].append({"what": need, "why": "needed by %s, found nowhere" % name})
        # Names other libraries need that only a renamed Python module carries.
        renamed = {os.path.basename(r): lib for r, lib in self.links.items()}
        for m in self.report["missing"]:
            if m["what"] in renamed:
                m["why"] += ("; it is the Python module %s: give it a lib*.so SONAME in the build" % m["what"])
        self.report["qt_from_androiddeployqt"] = sorted(qt)
        self.report["needed_via_group"] = sorted(via_group)
        if via_group:
            self.note("%d NEEDED names found through the load group's SONAMEs (%s)"
                      % (len(via_group), " ".join(sorted(via_group)[:6]) + (" ..." if len(via_group) > 6 else "")))
        # OCCT's LGPL 2.1 + exception must travel with its libraries (plan section 2b).
        if any(n.startswith("libTK") for n in self.libs):
            doc = os.path.join(self.a.prefix, "share", "doc", "opencascade")
            for f in ("LICENSE_LGPL_21.txt", "OCCT_LGPL_EXCEPTION.txt"):
                if os.path.isfile(os.path.join(doc, f)):
                    self.put_file("share/doc/opencascade/" + f, os.path.join(doc, f),
                                  "freecad" if self.a.flavor == "fission" else "python")
                else:
                    self.report["missing"].append({"what": "OCCT " + f, "why": "OCCT is in the APK, its "
                                                   "licence file is not in %s" % doc})
        for m in self.report["missing"]:
            log("MISSING: %s (%s)" % (m["what"], m["why"]))

    # -- output ---------------------------------------------------------------------------------
    def write(self):
        a = self.a
        libdir = os.path.join(self.package, "libs", "arm64-v8a")
        total_libs = 0
        for name, src in sorted(self.libs.items()):
            shutil.copyfile(src, os.path.join(libdir, name))
            os.chmod(os.path.join(libdir, name), 0o755)
            total_libs += os.path.getsize(src)
        # Asset zips, one per group (python, freecad, fission), entries relative to F180_HOME.
        by_group = {}
        for rel, group in self.groups.items():
            by_group.setdefault(group, []).append(rel)
        digest = hashlib.sha256()
        zips = []
        for group in sorted(by_group):
            out = os.path.join(self.package, "assets", "f180", group + ".zip")
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
                for rel in sorted(by_group[group]):
                    info = zipfile.ZipInfo(rel.replace(os.sep, "/"), date_time=(2026, 1, 1, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.external_attr = (stat.S_IFREG | 0o644) << 16
                    with open(os.path.join(self.home, rel), "rb") as fh:
                        data = fh.read()
                    z.writestr(info, data, compresslevel=9)
            with open(out, "rb") as fh:
                digest.update(fh.read())
            zips.append((group, out, len(by_group[group])))
        for name in sorted(self.libs):
            digest.update(name.encode())
            with open(self.libs[name], "rb") as fh:
                digest.update(hashlib.sha256(fh.read()).digest())
        stamp = "%s-%s" % (a.version_name, digest.hexdigest()[:16])
        lines = ["# Fission 180: FissionActivity's install plan (written by stage.py). Tab-separated.",
                 "stamp\t" + stamp]
        for group, out, n in zips:
            unpacked = sum(os.path.getsize(os.path.join(self.home, rel)) for rel in by_group[group])
            lines.append("zip\tf180/%s.zip\t.\t%d\t%d" % (group, n, unpacked))
        for rel in sorted(self.links):
            lines.append("link\t%s\t%s" % (rel, self.links[rel]))
        for rel in self.touch:
            lines.append("touch\t" + rel)
        lines.append("env\tF180_FLAVOR\t" + a.flavor)
        if a.flavor == "fission" and self.preload:
            # python/sitecustomize.py loads group 2 with this library (module docstring)
            lines.append("env\tF180_LOAD_GROUP\tlibfission180_mods.so")
        for name, value in self.env:
            lines.append("env\t%s\t%s" % (name, value))
        with open(os.path.join(self.package, "assets", "f180", "install.txt"), "w") as f:
            f.write("\n".join(lines) + "\n")
        # Manifest, Gradle file, Java, the icon (res/): from the app's android/ folder.
        src_android = os.path.join(a.app_dir, "android")
        for d, dirs, files in os.walk(src_android):
            for f in files:
                src = os.path.join(d, f)
                rel = os.path.relpath(src, src_android)
                dst = os.path.join(self.package, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                if f == "AndroidManifest.xml":
                    text = open(src, encoding="utf-8").read()
                    text = text.replace("@PACKAGE@", a.package_name).replace("@LABEL@", a.label)
                    open(dst, "w", encoding="utf-8").write(text)
                else:
                    shutil.copyfile(src, dst)
        self.report.update({
            "stamp": stamp,
            "libs": len(self.libs), "libs_bytes": total_libs,
            "links": len(self.links),
            "zips": {g: {"files": n, "bytes": os.path.getsize(p)} for g, p, n in zips},
            "lib_names": sorted(self.libs),
        })
        self.report["preload"] = self.preload
        with open(os.path.join(a.stage, "preload.txt"), "w") as f:
            f.write("".join(n + "\n" for n in self.preload))
        with open(os.path.join(a.stage, "report.json"), "w") as f:
            json.dump(self.report, f, indent=1)
        log("%d libraries (%.1f MB), %d module links, zips: %s; stamp %s" % (
            len(self.libs), total_libs / 1e6, len(self.links),
            ", ".join("%s %d files %.1f MB" % (g, n, os.path.getsize(p) / 1e6) for g, p, n in zips), stamp))


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--flavor", choices=("python-qt", "fission"), required=True)
    p.add_argument("--stage", required=True, help="work folder (home mirror, report.json)")
    p.add_argument("--package", required=True, help="QT_ANDROID_PACKAGE_SOURCE_DIR to write")
    p.add_argument("--app-dir", required=True)
    p.add_argument("--readelf", required=True)
    p.add_argument("--prefix", required=True)
    p.add_argument("--python-lib", required=True)
    p.add_argument("--python-libdir", default="", help="extra folder for libraries Python needs")
    p.add_argument("--stdlib-zip", default="")
    p.add_argument("--stdlib-dir", default="")
    p.add_argument("--dynload", required=True)
    p.add_argument("--site", required=True)
    p.add_argument("--yaml", default="", help="folder that holds PyYAML's yaml/ (pyyaml.sh)")
    p.add_argument("--cacert", default="", help="CA bundle (certifi's cacert.pem) -> <F180_HOME>/ssl/cacert.pem")
    p.add_argument("--freecad-install", default="")
    p.add_argument("--extra-module", action="append", default=[],
                   help="REL=PATH: a native Python module shipped at REL under F180_HOME (Fission180XR)")
    p.add_argument("--licence", action="append", default=[],
                   help="NAME|DESCRIPTION|FILE[|FILE...]: licence texts -> share/doc/licenses/NAME/")
    p.add_argument("--lib-dir", action="append", default=[], help="more folders to find NEEDED libraries")
    p.add_argument("--android-public", nargs="*", default=[])
    p.add_argument("--package-name", required=True)
    p.add_argument("--label", required=True)
    p.add_argument("--version-name", required=True)
    p.add_argument("--machine", default="AArch64", help="ELF machine (X86-64 for linux_smoke.sh)")
    a = p.parse_args()
    if not a.stdlib_zip and not a.stdlib_dir:
        p.error("--stdlib-zip or --stdlib-dir")
    Elf.readelf = a.readelf
    s = Stage(a)
    s.python()
    if a.flavor == "fission":
        s.freecad()
        s.extra_modules()
    s.licences()
    s.closure()
    s.write()
    return 1 if s.report["missing"] else 0


if __name__ == "__main__":
    sys.exit(main())
