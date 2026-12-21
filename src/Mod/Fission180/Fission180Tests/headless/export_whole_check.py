# SPDX-License-Identifier: LGPL-2.1-or-later
"""Exports are written whole or not at all (bug hunt, 2026-12-18: a STEP or STL whose writing
stopped half-way, a full disk, an error, Fission 180 closed, was left broken under the final
name, over an older file of that name). Real FreeCAD, no window; run by
Fission180Tests/unit/test_export_whole_freecad.py. Prints "export whole check BAD <what>" for
every failed check and "export whole check done <n>" at the end.

1 A STEP of a box: written, and nothing left beside it.
2 An older "old.step" there; the STEP writer stops half-way with an error: the export says
  so, the older file is still there unchanged, nothing left beside it.
3 STL: the disk fills up while it is written: the export says the disk is full, in plain
  words; no file under the final name, nothing left beside it.
4 A writer that writes nothing: refused with a reason, nothing under the final name.
5 The disk really fills up (a limit on the size of the files this program may write, put on
  for the export alone) in every format, over an older file: FreeCAD's STL, 3MF, OBJ and DXF
  writers say nothing then. The export says so, the older file stays, nothing is left beside
  it (files bug hunt, 2026-12-21).
"""

import errno
import os
import tempfile

import FreeCAD as App
import Part

from fission180 import export

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("export whole check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _leftovers(folder, final):
    return [n for n in os.listdir(folder) if n != os.path.basename(final) and n != "old.step"]


def _full_disk(doc, body, folder):
    try:
        import resource
        import signal
    except ImportError:  # (Windows has no such limit)
        return
    from fission180 import exchange

    torus = doc.addObject("PartDesign::Body", "Torus")
    torus.addObject(doc.addObject("PartDesign::AdditiveTorus", "Ring"))
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    for i in range(100):
        sketch.addGeometry(Part.Circle(App.Vector(i, 0, 0), App.Vector(0, 0, 1), 3))
    doc.recompute()
    picked = [body, torus]
    jobs = [
        (fmt, lambda path, fmt=fmt: export.export_mesh_files(doc, picked, fmt, path)[0][0])
        for fmt in ("STL (Binary)", "STL (ASCII)", "3MF", "OBJ", "USDZ")
    ]
    jobs += [
        ("STEP", lambda path: export.export_step(picked, path)),
        ("STEP of the design", lambda path: exchange.export_cad(doc, "step", path)),
        ("IGES of the design", lambda path: exchange.export_cad(doc, "iges", path)),
        ("DXF", lambda path: exchange.export_dxf((sketch, ""), path)),
        ("the design", lambda path: exchange.export_design(doc, path)),
    ]
    old = resource.getrlimit(resource.RLIMIT_FSIZE)
    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    for name, write in jobs:
        place = tempfile.mkdtemp(prefix="full-", dir=folder)
        path = write(os.path.join(place, "part"))
        with open(path, "rb") as handle:
            before = handle.read()
        said = ""
        resource.setrlimit(resource.RLIMIT_FSIZE, (int(len(before) * 0.6), old[1]))
        try:
            write(path)
        except Exception as exc:
            said = str(exc)
        finally:
            resource.setrlimit(resource.RLIMIT_FSIZE, old)
        _print("written" in said or "disk is full" in said, "5: %s: it says so" % name, said)
        with open(path, "rb") as handle:
            _print(handle.read() == before, "5: %s: the older file stays" % name)
        _print(os.listdir(place) == [os.path.basename(path)], "5: %s: nothing beside it" % name, os.listdir(place))


def main():
    doc = App.newDocument("ExportWhole")
    body = doc.addObject("PartDesign::Body", "Body")
    base = doc.addObject("Part::Feature", "BoxShape")
    base.Shape = Part.makeBox(20, 10, 5)
    body.BaseFeature = base
    doc.recompute()
    folder = tempfile.mkdtemp(prefix="export-whole-")

    # 1 a plain STEP
    path = os.path.join(folder, "part.step")
    export.export_step([body], path)
    _print(os.path.isfile(path) and os.path.getsize(path) > 100, "1: the STEP is written")
    _print(not _leftovers(folder, path), "1: nothing left beside it", _leftovers(folder, path))
    os.remove(path)

    # 2 the STEP writer stops half-way, over an older file
    old = os.path.join(folder, "old.step")
    with open(old, "wb") as handle:
        handle.write(b"an older STEP")
    import Import

    real = Import.export

    def broken(objects, name):
        with open(name, "wb") as handle:
            handle.write(b"ISO-10303-21;\nHEADER;\n")  # half a STEP
        raise RuntimeError("the writer stopped")

    Import.export = broken
    try:
        export.export_step([body], old)
        _print(False, "2: the export says it stopped")
    except Exception:
        _print(True, "2: the export says it stopped")
    finally:
        Import.export = real
    with open(old, "rb") as handle:
        _print(handle.read() == b"an older STEP", "2: the older file is still there, unchanged")
    _print(not _leftovers(folder, old), "2: nothing left beside it", _leftovers(folder, old))

    # 3 the disk fills up while the STL is written
    stl = os.path.join(folder, "part.stl")

    def full(union, name, kind):
        with open(name, "wb") as handle:
            handle.write(b"solid half")
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))

    real_stl = getattr(export, "_write_stl", None)
    export._write_stl = full
    said = ""
    try:
        export.export_mesh_files(doc, [body], "STL (Binary)", stl)
    except Exception as exc:
        said = str(exc)
    finally:
        if real_stl is not None:
            export._write_stl = real_stl
        else:
            del export._write_stl
    _print("disk is full" in said, "3: it says the disk is full", said)
    _print(not os.path.exists(stl), "3: no file under the final name")
    _print(not _leftovers(folder, stl), "3: nothing left beside it", _leftovers(folder, stl))

    # 4 a writer that writes nothing
    empty = os.path.join(folder, "empty.step")
    Import.export = lambda objects, name: None
    said = ""
    try:
        export.export_step([body], empty)
    except Exception as exc:
        said = str(exc)
    finally:
        Import.export = real
    _print("nothing came out" in said, "4: refused with a reason", said)
    _print(not os.path.exists(empty), "4: nothing under the final name")
    _print(not _leftovers(folder, empty), "4: nothing left beside it", _leftovers(folder, empty))
    _full_disk(doc, body, folder)
    print("export whole check done %d" % _count[0], flush=True)
    App.closeDocument(doc.Name)
