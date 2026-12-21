# SPDX-License-Identifier: LGPL-2.1-or-later
"""Files that are empty, cut off or something else altogether, inserted (files bug hunt,
2026-12-21): every one is refused in words, and the program lives on (FreeCAD's IGES reader
ended it on a file without parts). Real FreeCAD, no window; run by
Fission180Tests/unit/test_insert_damaged_freecad.py. Prints "damaged check BAD <what>" for every
failed check and "damaged check done <n>" at the end."""

import os
import tempfile

import FreeCAD as App
import Part

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("damaged check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def main():
    from fission180 import exchange, exchange_core, export, insert, step_import

    folder = tempfile.mkdtemp(prefix="damaged-")
    doc = App.newDocument("Damaged")
    body = doc.addObject("PartDesign::Body", "Body")
    body.addObject(doc.addObject("PartDesign::AdditiveTorus", "Ring"))
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    for i in range(40):
        sketch.addGeometry(Part.Circle(App.Vector(i * 10, 0, 0), App.Vector(0, 0, 1), 3))
    doc.recompute()
    whole = [
        exchange.export_cad(doc, "step", os.path.join(folder, "a")),
        exchange.export_cad(doc, "iges", os.path.join(folder, "a")),
        exchange.export_dxf((sketch, ""), os.path.join(folder, "a")),
        export.export_mesh_files(doc, [body], "STL (Binary)", os.path.join(folder, "a"))[0][0],
        export.export_mesh_files(doc, [body], "3MF", os.path.join(folder, "a"))[0][0],
        os.path.join(os.path.dirname(os.path.dirname(__file__)), "fixtures", "shape.svg"),
    ]

    def read(path):
        kind = os.path.splitext(path)[1]
        if kind in (".step", ".igs"):
            return len(step_import.read(path)[0])
        if kind in (".dxf", ".svg"):
            return sum(len(edges) for _layer, edges in insert.read_curves(path))
        return insert.read_mesh(path).CountFacets

    for path in whole:
        kind = os.path.splitext(path)[1]
        with open(path, "rb") as handle:
            data = handle.read()
        _print(read(path) > 0, "%s: the whole file is read" % kind)
        lines = data.splitlines(True)
        cases = [
            ("empty", b""),
            ("a letter", b"Dear Luca, this is something else\n"),
            ("cut near its start", data[: min(400, len(data) // 3)]),
            ("cut after two thirds", data[: len(data) * 2 // 3]),
        ]
        if kind == ".igs":
            cases.append(("only its head", b"".join(n for n in lines if n[72:73] in b"SG")))
        for what, bad in cases:
            path = os.path.join(folder, "bad" + kind)
            with open(path, "wb") as handle:
                handle.write(bad)
            try:
                got = read(path)
                # (a drawing without curves is refused by its dialog)
                # A binary STL cut short gives its whole triangles, and says so (READ_NOTE).
                told = kind == ".stl" and "cut short" in insert.READ_NOTE["text"]
                _print(got == 0 or told, "%s: %s: nothing comes in unsaid" % (kind, what), got)
            except (exchange_core.ExchangeError, insert.InsertError) as exc:
                _print(True, "%s: %s: %s" % (kind, what, exc))
            except Exception as exc:
                _print(False, "%s: %s: refused in words" % (kind, what), repr(exc))
    print("damaged check done %d" % _count[0], flush=True)
