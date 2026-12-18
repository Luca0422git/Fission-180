# SPDX-License-Identifier: LGPL-2.1-or-later
"""Export, then insert again, in real FreeCAD without a window (files bug hunt, 2026-12-18);
run by Fission180Tests/unit/test_files_roundtrip_freecad.py. Prints "files check BAD <what>"
for every failed check and "files check done <n>" at the end.

A design with a 40 x 30 x 10 plate holed by a d10 circle (the body named "Pièce & <1>") is
written into a folder whose path has spaces, accents and is long (over 200 characters):
  mesh    STL (binary, ASCII), 3MF and OBJ, in mm and in inches: read again, the volume is
          the solid's (within its meshing, 0.1 %), the 3MF says its unit and Insert Mesh's
          unit (insert.mesh_file_unit) puts an inch 3MF back at its size;
  names   the 3MF names its object after the body, the OBJ each body's (with two bodies), in
          UTF-8 (FreeCAD's OBJ writer wrote "Pi\\xe8ce", Python's escapes, which slicers and
          Blender show as they are);
  cad     STEP and IGES of the design (the plate and a 10 mm cube "Bøx €"): read again, two
          solids of the same volume (1e-6);
  dxf     the plate's sketch as DXF: read again, the same total length; it says its unit;
  design  saved under a name with accents and opened again: the same volume.
"""

import os
import tempfile
import zipfile

_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("files check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _close(a, b, rel):
    return abs(a - b) <= rel * max(1.0, abs(b))


def main():
    import FreeCAD as App
    import Part

    from fission180 import exchange, export, extrude, insert, sketch_ui

    base = tempfile.mkdtemp(prefix="fission180 files ")
    folder = os.path.join(base, "Désign fïles ü", "a" * 70, "b" * 70, "c" * 40)
    os.makedirs(folder, exist_ok=True)
    _print(len(folder) > 200, "a long path (%d characters)" % len(folder))
    doc = App.newDocument("Files")
    body = doc.addObject("PartDesign::Body", "Body")
    body.Label = "Pièce & <1>"
    sk = sketch_ui.create_sketch(body, (sketch_ui.origin_planes(body)["XY_Plane"], ""))
    pts = [App.Vector(0, 0, 0), App.Vector(40, 0, 0), App.Vector(40, 30, 0), App.Vector(0, 30, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    sk.addGeometry(Part.Circle(App.Vector(20, 15, 0), App.Vector(0, 0, 1), 5))
    doc.recompute()
    extrude.make(body, sk, {"distance": 10.0})
    doc.recompute()
    volume = body.Shape.Volume
    cube = doc.addObject("PartDesign::Body", "Cube")
    cube.Label = "Bøx €"
    box = doc.addObject("PartDesign::AdditiveBox", "Box")
    cube.addObject(box)
    box.Placement.Base = App.Vector(100, 0, 0)
    doc.recompute()

    for fmt in ("STL (Binary)", "STL (ASCII)", "3MF", "OBJ"):
        for unit in ("Millimeter", "Inch"):
            what = "%s %s" % (fmt, unit)
            try:
                stem = os.path.join(folder, "mon fichier é %s %s" % (fmt.split()[0], unit))
                path = export.export_mesh_files(doc, [body], fmt, stem, unit=unit)[0][0]
                mesh = insert.read_mesh(path)
                read = mesh.Volume * export.unit_factor(unit) ** 3
                _print(_close(read, volume, 1e-3), "%s: read again %.3f of %.3f" % (what, read, volume))
                if fmt == "3MF":
                    named = insert.mesh_file_unit(path)
                    _print(named == unit, "%s: the 3MF says %s" % (what, named))
                    back = mesh.Volume * insert.unit_scale(named or "Millimeter") ** 3
                    _print(_close(back, volume, 1e-3), "%s: inserted at its unit %.3f" % (what, back))
                    with zipfile.ZipFile(path) as archive:
                        model = [archive.read(n).decode("utf-8") for n in archive.namelist() if n.endswith(".model")]
                    _print(model and 'name="Pièce &amp; &lt;1>"' in model[0], "%s: named after the body" % what)
                if fmt == "OBJ":
                    two = export.export_mesh_files(doc, [body, cube], fmt, stem + " two", unit=unit)
                    with open(two[0][0], encoding="utf-8") as handle:
                        groups = [line.strip() for line in handle if line.startswith(("g ", "o "))]
                    _print(
                        groups == ["g Pièce & <1>", "g Bøx €"],
                        "%s: one object per body, named in UTF-8 %s" % (what, groups),
                    )
            except Exception as exc:
                _print(False, "%s: %r" % (what, exc))

    for kind in ("step", "iges"):
        try:
            path = exchange.export_cad(doc, kind, os.path.join(folder, "Ünïcode name " + kind))
            shape = Part.read(path)  # (the whole design: the plate and the 10 mm cube)
            _print(
                len(shape.Solids) == 2 and _close(shape.Volume, volume + 1000.0, 1e-6),
                "%s: two solids of the same volume (%d, %.4f)" % (kind, len(shape.Solids), shape.Volume),
            )
        except Exception as exc:
            _print(False, "%s: %r" % (kind, exc))

    try:
        path = exchange.export_dxf((sk, ""), os.path.join(folder, "skétch"))
        edges = [e for _layer, found in insert.read_curves(path) for e in found]
        got, want = sum(e.Length for e in edges), sum(e.Length for e in sk.Shape.Edges)
        _print(_close(got, want, 1e-9), "dxf: the same total length (%.4f, %.4f)" % (got, want))
        _print(insert.dxf_file_unit(path) == 1.0, "dxf: it says it is in mm")
    except Exception as exc:
        _print(False, "dxf: %r" % exc)

    try:
        path = os.path.join(folder, "Sävé Ås.FCStd")
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        again = App.openDocument(path)
        bodies = [o for o in again.Objects if o.TypeId == "PartDesign::Body"]
        _print(bodies and _close(bodies[0].Shape.Volume, volume, 1e-9), "design: saved and opened again")
        App.closeDocument(again.Name)
    except Exception as exc:
        _print(False, "design: %r" % exc)
    print("files check done %d" % _count[0], flush=True)
