# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180 on the Quest (app shell): the build machine's half of qemu_check.sh's Fission run.

  qemu_fission.py first RESOURCES                   what Qt's loader loads before main(), in its order
                                                    (aapt2 dump resources: qt_libs, load_local_libs),
                                                    then libFission180_arm64-v8a.so
  qemu_fission.py bindings LIBDIR READELF NM OUT    the relocations the binding probe reads
                                                    (native/qemu_fcprobe.c): FreeCAD's readlink and
                                                    QSurfaceFormat::setDefaultFormat, every FT_*
                                                    outside Qt, and every type_info (_ZTI*) that two
                                                    or more libraries refer to
  qemu_fission.py analyze LIBDIR NM GROUP_LOG CONTROL_LOG FC_RESULTS [PC_RESULTS]
                                                    checks the probe's output and FreeCAD's results;
                                                    prints them; exit 1 when a required check failed

Relocations are read with llvm-readelf -r (R_AARCH64_GLOB_DAT, JUMP_SLOT, ABS64). The probe reads
each one's slot after the Android linker has bound it and names the library that defines the
address it holds.
"""
import json
import os
import re
import subprocess
import sys
from collections import defaultdict

QT = re.compile(r"(libQt6\w+_arm64-v8a\.so|libplugins_\w+\.so|libpym\.sp\.PySide6\..*|libpyside6\.abi3\.so|"
                r"libshiboken6\.abi3\.so|libpym\.sp\.shiboken6\..*)")
REL = re.compile(r"^([0-9a-f]+)\s+[0-9a-f]+\s+(R_AARCH64_(?:GLOB_DAT|JUMP_SLOT|ABS64))\s+[0-9a-f]+\s+(\S+)"
                 r"(?:\s+\+\s+([0-9a-f]+))?")


def cmd_first(resources):
    res = open(resources).read()

    def arr(name):
        m = re.search(r"array/%s\n(.*?)(?=\n\s+resource |\n\s+type |\Z)" % name, res, re.S)
        return re.findall(r'"([^"]*)"', m.group(1)) if m else []
    for x in arr("qt_libs"):
        print("lib%s.so" % x.split(";")[-1])
    for x in arr("load_local_libs"):
        print(x.split(";")[-1])
    print("libFission180_arm64-v8a.so")


def relocs(readelf, path):
    out = subprocess.run([readelf, "-r", "--wide", path], capture_output=True, text=True).stdout
    for line in out.splitlines():
        m = REL.match(line.strip())
        if m:
            yield int(m.group(1), 16), m.group(3).split("@")[0], int(m.group(4) or "0", 16)


def weak_defined(nm, path):
    out = subprocess.run([nm, "-D", "--defined-only", path], capture_output=True, text=True).stdout
    return {l.split()[-1] for l in out.splitlines() if len(l.split()) >= 3 and l.split()[1] in ("V", "W")}


def cmd_bindings(libdir, readelf, nm, out):
    libs = sorted(f for f in os.listdir(libdir) if f.endswith(".so"))
    want = []
    ti_users = defaultdict(set)
    per_lib = {}
    for lib in libs:
        path = os.path.join(libdir, lib)
        first = {}
        for off, sym, addend in relocs(readelf, path):
            if sym in first:
                continue
            if (sym == "readlink" and lib == "libFreeCADApp.so") or \
               (sym == "_ZN14QSurfaceFormat16setDefaultFormatERKS_" and lib == "libFreeCADGui.so") or \
               (sym.startswith("FT_") and not QT.fullmatch(lib)) or sym.startswith("_ZTI"):
                first[sym] = (off, addend)
                if sym.startswith("_ZTI"):
                    ti_users[sym].add(lib)
        per_lib[lib] = first
    weak = set()
    for lib in libs:
        weak |= {s for s in weak_defined(nm, os.path.join(libdir, lib)) if s.startswith("_ZTI")}
    shared_ti = {s for s, users in ti_users.items() if len(users) >= 2}
    n = 0
    with open(out, "w") as f:
        for lib in libs:
            for sym, (off, addend) in sorted(per_lib[lib].items()):
                if sym.startswith("_ZTI") and sym not in shared_ti:
                    continue
                f.write("%s %x %x %s\n" % (lib, off, addend, sym))
                n += 1
    with open(out + ".weak", "w") as f:
        f.write("".join(s + "\n" for s in sorted(weak)))
    print("[Fission 180] qemu: %d relocations to probe in %d libraries (%d type_info shared by 2+ libraries, "
          "%d of them weak somewhere)" % (n, len(libs), len(shared_ti), len(shared_ti & weak)))


def parse(log):
    binds = []
    if os.path.isfile(log):
        for line in open(log, errors="replace"):
            if line.startswith("BIND "):
                p = line.split()
                if len(p) == 5:
                    binds.append(tuple(p[1:]))
    return binds


def cmd_analyze(libdir, nm, group_log, control_log, fc_results, pc_results=None):
    weak = set(open(os.path.join(os.path.dirname(group_log), "bindings.txt.weak")).read().split())
    problems, lines = [], []

    def ok(cond, text):
        lines.append(("ok      " if cond else "FAILED  ") + text)
        if not cond:
            problems.append(text)

    binds = parse(group_log)
    ok(len(binds) > 0, "binding probe ran in the load group (%d bindings)" % len(binds))
    by = defaultdict(dict)
    for lib, sym, definer, addr in binds:
        by[sym][lib] = (definer, addr)
    rl = by.get("readlink", {}).get("libFreeCADApp.so")
    ok(rl is not None and rl[0] == "libfission180_app.so",
       "FreeCAD's readlink (home folder) -> %s" % (rl[0] if rl else "not probed"))
    sf = by.get("_ZN14QSurfaceFormat16setDefaultFormatERKS_", {}).get("libFreeCADGui.so")
    ok(sf is not None and sf[0] == "libfission180_app.so",
       "FreeCAD's QSurfaceFormat::setDefaultFormat -> %s" % (sf[0] if sf else "not probed"))
    ft = [(lib, sym, d) for sym, m in by.items() if sym.startswith("FT_") for lib, (d, a) in m.items()]
    ft_bad = [x for x in ft if x[2] != "libfreetype.so"]
    ft_users = sorted({x[0] for x in ft})
    ok(ft and not ft_bad, "FreeType calls of %s: %d, all bound to libfreetype.so (not Qt's copy)%s"
       % (" ".join(ft_users), len(ft), (": " + " ".join("%s:%s->%s" % x for x in ft_bad[:6])) if ft_bad else ""))
    ti = {sym: m for sym, m in by.items() if sym.startswith("_ZTI")}
    split, split_weak, qt_split = [], [], []
    for sym, m in ti.items():
        nonqt = {a for lib, (d, a) in m.items() if not QT.fullmatch(lib) and a != "0x0"}
        allq = {a for lib, (d, a) in m.items() if a != "0x0"}
        if len(nonqt) > 1:
            split.append(sym)
            if sym in weak:
                split_weak.append(sym)
        elif len(allq) > 1:
            qt_split.append(sym)
    n_weak = sum(1 for s in ti if s in weak)
    ok(ti and not split, "type_info shared by 2+ libraries: %d (%d of them weak, i.e. without a key function); "
       "one address each across FreeCAD, its modules, Fission180XR, pivy and their libraries: %s"
       % (len(ti), n_weak, "yes" if not split else "NO, %d split (%d weak): %s" % (len(split), len(split_weak),
                                                                                    " ".join(split[:6]))))
    lines.append("note    type_info with a second copy in Qt / PySide6 (their own groups, loaded first as "
                 "on the headset): %d%s" % (len(qt_split), (": " + " ".join(qt_split[:6])) if qt_split else ""))
    # The negative control: two libraries each dlopen()ed alone (as Python imports modules).
    cb = parse(control_log)
    cby = defaultdict(dict)
    for lib, sym, definer, addr in cb:
        if addr != "0x0":
            cby[sym][lib] = addr
    csplit = sorted(s for s, m in cby.items() if s.startswith("_ZTI") and len(set(m.values())) > 1)
    lines.append("control two libraries dlopen()ed one by one (no group): %d bindings, type_info split in "
                 "two: %d (%d weak)%s" % (len(cb), len(csplit), sum(1 for s in csplit if s in weak),
                                          (": " + " ".join(csplit[:4])) if csplit else ""))
    # FreeCAD's own checks (f180_fission_qemu.py)
    try:
        fc = json.load(open(fc_results))
    except Exception as exc:
        fc = None
        ok(False, "FreeCAD's results file %s: %s" % (fc_results, exc))
    if fc:
        for r in fc["results"]:
            if r["ok"]:
                lines.append("ok      FreeCAD: %s: %s" % (r["name"], r["detail"][:160]))
            elif r["required"]:
                ok(False, "FreeCAD: %s: %s" % (r["name"], r["detail"][:300]))
            else:
                lines.append("note    FreeCAD: %s: %s" % (r["name"], r["detail"][:160]))
        ok(not fc["failed"], "FreeCAD: %d checks, required failed: %d" % (len(fc["results"]), len(fc["failed"])))
        if pc_results and os.path.isfile(pc_results):
            pc = json.load(open(pc_results))
            for k in ("box", "fillet", "cut", "pad", "step", "fillet_faces"):
                a, b = fc["values"].get(k), pc["values"].get(k)
                if a is None or b is None:
                    continue
                same = abs(a - b) <= 1e-9 * max(1.0, abs(b))
                lines.append("%s FreeCAD on the Quest's C library vs the PC's FreeCAD: %s %.9f vs %.9f"
                             % ("ok     " if same else "note   ", k, a, b))
    print("[Fission 180] qemu: Fission checks")
    for l in lines:
        print("    " + l)
    return 1 if problems else 0


if __name__ == "__main__":
    if sys.argv[1] == "first":
        cmd_first(sys.argv[2])
    elif sys.argv[1] == "bindings":
        cmd_bindings(*sys.argv[2:6])
    elif sys.argv[1] == "analyze":
        sys.exit(cmd_analyze(*sys.argv[2:]))
    else:
        sys.exit("usage: see the module docstring")
