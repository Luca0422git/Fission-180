#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Puts Python's bytecode (.pyc) into an unpacked Fission 180, so that no start compiles it again.

    <bundle>/bin/python.exe -I tools/fission180/compile_bundle.py BUNDLE        (Windows)
    <AppDir>/usr/bin/python -I tools/fission180/compile_bundle.py APPDIR        (Linux)
    ... compile_bundle.py --check BUNDLE     only looks: is what a start imports compiled, and still valid?

Why: a start imports about 1450 modules. Fission 180 in "C:\\Program Files" or in an AppImage cannot save what
Python compiled, so it was done at every start: 8.2 s of computing instead of 3.2 (2026-12-29).
Run by the bundle's own Python (bytecode belongs to one version of it): package/rattler-build/windows/
create_bundle.sh, tools/fission180/repack_module.sh (patch releases); --check: test_installer.ps1.

What a start imports: the standard library, FreeCAD's and Fission 180's modules (Mod, Ext) and some packages.
Timestamp .pyc, Python's default: a .py replaced later is compiled again, never run stale. A file that cannot be
compiled is left as source, as it always was. A .pyc holds its source's time, and NSIS keeps times in steps of two
seconds only, rounded down: so each source first gets such a time (without it a third to a half of the installed
files were compiled at every start all the same).
"""

import concurrent.futures
import contextlib
import importlib.util
import os
import py_compile
import sys
import sysconfig

PACKAGES = ("numpy", "pivy", "PySide6", "shiboken6", "defusedxml", "freecad")
TESTS = ("test", "tests", "idle_test", "Fission180Tests")
OURS = os.path.join("Mod", "Fission180")


def valid(path):
    """Would Python take the .pyc beside this file as it is?"""
    try:
        with open(importlib.util.cache_from_source(path), "rb") as kept:
            head = kept.read(16)
        there = os.stat(path)
    except OSError:
        return False
    word = [int.from_bytes(head[at : at + 4], "little") for at in (4, 8, 12)]
    return head[:4] == importlib.util.MAGIC_NUMBER and word == [
        0,
        int(there.st_mtime) & 0xFFFFFFFF,
        there.st_size & 0xFFFFFFFF,
    ]


def even_time(path):
    """A time that every packer keeps (see above). Where it cannot be set the file is compiled as it is."""
    there = os.stat(path)
    even = int(there.st_mtime) // 2 * 2
    if there.st_mtime != even:
        with contextlib.suppress(OSError):
            os.utime(path, (even, even))


def sources(folder, without=TESTS):
    for here, folders, files in os.walk(folder):
        folders[:] = sorted(one for one in folders if one not in without and one != "__pycache__")
        for name in sorted(files):
            if name.endswith(".py"):
                yield os.path.join(here, name)


def _module_folders(root):
    for top in (root, os.path.join(root, "usr")):
        for name in ("Mod", "Ext"):
            if os.path.isdir(os.path.join(top, name)):
                yield os.path.join(top, name)


def all_sources(root, library=None):
    found = []
    if library:
        found += sources(library, TESTS + ("site-packages",))
        for name in PACKAGES:
            found += sources(os.path.join(library, "site-packages", name))
    for folder in _module_folders(root):
        found += sources(folder)
    return found


def compile_one(path):
    """None when its bytecode is there now, else why not."""
    try:
        even_time(path)
        if not valid(path):
            py_compile.compile(path, doraise=True, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
        return None
    except (py_compile.PyCompileError, OSError, ValueError) as exc:
        return "%s: %s" % (path, str(exc).strip().splitlines()[-1][:200])


def compile_all(paths):
    with concurrent.futures.ProcessPoolExecutor() as pool:
        return [said for said in pool.map(compile_one, paths, chunksize=25) if said]


def compiles(path):
    """Could it be compiled at all? (Some packages bring files for other versions of Python.)"""
    try:
        with open(path, "rb") as source:
            compile(source.read(), path, "exec", dont_inherit=True)
        return True
    except (SyntaxError, ValueError, OSError):
        return False


def ours(root):
    for folder in _module_folders(root):
        if os.path.basename(folder) == "Mod" and os.path.isdir(os.path.join(folder, "Fission180")):
            return os.path.join(folder, "Fission180")
    return None


def main(argv):
    check = "--check" in argv
    rest = [one for one in argv if one != "--check"]
    root = os.path.realpath(rest[0]) if len(rest) == 1 else ""
    module = ours(root) if root else None
    if module is None:
        print("[Fission 180] compile_bundle.py: give the folder of an unpacked Fission 180 (with %s)" % OURS)
        return 2
    library = os.path.realpath(sysconfig.get_path("stdlib"))
    if not os.path.normcase(library).startswith(os.path.normcase(os.path.join(root, ""))):
        print("[Fission 180] compile_bundle.py: run it with that Fission 180's own Python, not %s" % sys.executable)
        return 2
    paths = all_sources(root, library)
    if check:
        missing = [one for one in paths if not valid(one)]
        missing = [one for one in missing if one.startswith(module) or compiles(one)]
        print("[Fission 180] %d of %d of the files a start needs are compiled" % (len(paths) - len(missing), len(paths)))
        for one in missing[:10]:
            print("    not (or an older one): %s" % one)
        return 1 if missing or not paths else 0
    failed = compile_all(paths)
    for said in failed:
        print("    left as source: %s" % said)
    print("[Fission 180] %d Python files compiled, %d left as source" % (len(paths) - len(failed), len(failed)))
    own = [said for said in failed if said.startswith(module)]
    return 1 if own else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
