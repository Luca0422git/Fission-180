# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design is written with its shapes as they are in memory (design_save.fast_writing), and comes back the
same (real FreeCAD, no window; run by Fission180Tests/unit/test_fast_save_freecad.py). Prints "fast save
check BAD <what>" for every failed check and "fast save check done <n>" at the end.

Written as text, a large assembly held the window for 14 s at every save and every recovery
copy (found 2026-12-28)."""

import os
import shutil
import tempfile
import threading
import zipfile

import FreeCAD as App
import Materials
import Part

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("\nfast save check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _looks(doc):
    out = {}
    for obj in doc.Objects:
        shape = getattr(obj, "Shape", None)
        if shape is not None and not shape.isNull():
            out[obj.Name] = (
                [len(shape.Faces), len(shape.Edges), len(shape.Vertexes)],
                [v.Point[:] for v in shape.Vertexes],
                [e.Length for e in shape.Edges],
                shape.Volume,
                sorted(shape.ElementMap.items()),
                shape.Placement.Matrix.A,
            )
    return out


def _no_empty_shapes(file):
    """No shape's part is empty (FreeCAD's reader says "Reading failed" for one), and what stands for
    "no shape" is what this FreeCAD writes for it."""
    import Part

    from fission180 import design_save

    with zipfile.ZipFile(file) as archive:
        shapes = [(i.filename, archive.read(i)) for i in archive.infolist() if i.filename.endswith(".bin")]
    empty = [name for name, data in shapes if not data]
    none = [name for name, data in shapes if data == design_save.NO_SHAPE]
    _print(len(none) > 0 and not empty, "empty shapes are written as such", (none, empty))
    own = file + ".none"
    Part.Shape().exportBinary(own)
    with open(own, "rb") as handle:
        _print(handle.read() == design_save.NO_SHAPE, "...as this FreeCAD writes them")


def _words(value):
    """A property's value as text. A material by what it is: its own text is where a copy of it stood
    in memory, another place each time."""
    if hasattr(value, "PhysicalProperties"):
        return str(
            [value.UUID, value.Name]
            + [sorted(p.items()) for p in (value.PhysicalProperties, value.AppearanceProperties)]
        )
    return str(value)


def _values(doc):
    """Every property of every object, as words (the shapes: _looks)."""
    return {
        (obj.Name, name): _words(getattr(obj, name))
        for obj in doc.Objects
        for name in obj.PropertiesList
        if not name.startswith("_")  # (_ElementMapVersion: FreeCAD notes it when it opens a file)
        and not obj.getTypeIdOfProperty(name).startswith("Part::PropertyPartShape")
        and " object at 0x" not in str(getattr(obj, name))
        and " object>" not in str(getattr(obj, name))
    }


def _packed_beside(doc, folder):
    """A copy packed on a thread while the design goes on changing is the design of the moment it was
    written, whole at every moment and the same when it is opened."""
    from fission180 import design_save

    file = os.path.join(folder, "beside.FCStd")
    looks, values = _looks(doc), _values(doc)
    design_save.write_copy(doc, file, packed=False)
    size = os.path.getsize(file)
    _print(design_save.damage(file) == "", "unpacked: whole", design_save.damage(file))
    halfway, go = threading.Event(), threading.Event()
    real = design_save.settle

    def settle(path):
        halfway.set()
        go.wait(60)
        real(path)

    design_save.settle = settle
    try:
        worker = threading.Thread(target=design_save.finish_copy, args=(file,))
        worker.start()
        halfway.wait(60)
        doc.getObject("Box").Length = 77
        doc.getObject("Free").Label = "Changed since"
        doc.recompute()
        _print(design_save.damage(file) == "", "while it is packed: whole", design_save.damage(file))
        go.set()
        worker.join(60)
    finally:
        design_save.settle = real
    _print(os.path.getsize(file) < 0.9 * size, "packed: smaller", (size, os.path.getsize(file)))
    _print(os.listdir(folder).count("beside.FCStd.packed") == 0, "nothing beside it")
    _no_empty_shapes(file)
    again = App.openDocument(file)
    try:
        _print(_looks(again) == looks, "the shapes of the moment it was written")
        found = _values(again)
        other = [key for key in values if found.get(key) != values[key]]
        _print(len(values) > 60 and not other, "...and every property", (len(values), other[:5]))
    finally:
        App.closeDocument(again.Name)


def _corners(doc):
    return {o.Name: [c for v in o.Shape.Vertexes for c in v.Point] for o in doc.Objects if o.isDerivedFrom("Part::Feature")}


def _farthest(one, other):
    if {k: len(v) for k, v in one.items()} != {k: len(v) for k, v in other.items()}:
        return 1e9
    return max(abs(a - b) for name in one for a, b in zip(one[name], other[name]))


def _saved_again_and_again(folder):
    """Numbers that text cannot hold (freshly computed, freshly placed) come back closer than from a
    file with the shapes as text, and five saves move them no further than one."""
    from fission180 import design_save

    doc = App.newDocument("Again")
    for n in range(6):
        turn = App.Rotation(App.Vector(1, n + 0.3, 2), 33.3 * n + 7.0 / 3.0)
        solid = Part.makeBox(10 + n / 7.0, 20.0 / 3.0, 5)
        solid = solid.cut(Part.makeCylinder(1.0 / 0.7, 30, App.Vector(4, 3, -1)))
        rebuilt = doc.addObject("Part::Feature", "Rebuilt%d" % n)
        rebuilt.Shape = solid.transformGeometry(App.Placement(App.Vector(n / 3.0, 200.0 / 7, 1), turn).toMatrix())
        placed = doc.addObject("Part::Feature", "Placed%d" % n)
        placed.Shape = solid
        placed.Placement = App.Placement(App.Vector(1.0 / 3 + n, 2.0 / 7, 500.0 / 9), turn)
    doc.recompute()
    want = _corners(doc)
    text = os.path.join(folder, "text.FCStd")
    doc.saveCopy(text)
    far = []
    for n in range(5):
        file = os.path.join(folder, "again%d.FCStd" % n)
        design_save.write_copy(doc, file)
        App.closeDocument(doc.Name)
        doc = App.openDocument(file)
        far.append(_farthest(want, _corners(doc)))
        if n == 0:
            rebuilt = {k: v for k, v in _corners(doc).items() if k.startswith("Rebuilt")}
            same = rebuilt == {k: v for k, v in want.items() if k.startswith("Rebuilt")}
            _print(same, "computed numbers come back exactly")
    _print(all(o.Shape.isValid() for o in doc.Objects), "valid after five saves")
    App.closeDocument(doc.Name)
    doc = App.openDocument(text)
    old = _farthest(want, _corners(doc))
    App.closeDocument(doc.Name)
    _print(far[0] < old, "closer than from text", (far[0], old))
    _print(far[-1] <= max(far[0], 5e-14), "five saves move nothing further", far)


def main():
    from fission180 import design_save

    folder = tempfile.mkdtemp(prefix="fission180-fast-save-")
    settings = App.ParamGet(design_save.WRITING)
    try:
        doc = App.newDocument("Fast")
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Placement.Base = 100.0 / 3.0, App.Vector(1.0 / 7.0, 2, 3)
        doc.recompute()
        fillet = body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base, fillet.Radius = (box, ["Edge1", "Edge6"]), 1.7
        curve = Part.BSplineCurve()
        curve.interpolate([App.Vector(x, (x * 7919) % 5 / 3.0, 0) for x in range(9)])
        free = doc.addObject("Part::Feature", "Free")
        free.Shape = curve.toShape().extrude(App.Vector(0, 1, 11))
        materials = Materials.MaterialManager()
        steel = next(uuid for uuid, found in materials.Materials.items() if found.Name == "CalculiX-Steel")
        free.ShapeMaterial = materials.getMaterial(steel)
        doc.recompute()
        want = _looks(doc)
        for level, binary in ((7, False), (9, False)):
            settings.SetInt("CompressionLevel", level)
            settings.SetBool("SaveBinaryBrep", binary)
            file = os.path.join(folder, "level%d.FCStd" % level)
            design_save.write_copy(doc, file)
            now = settings.GetInt("CompressionLevel", 0), settings.GetBool("SaveBinaryBrep", True)
            _print(now == (level, binary), "the settings are as they were", now)
            with zipfile.ZipFile(file) as archive:
                names = [n for n in archive.namelist() if n.endswith((".brp", ".bin"))]
            _print(names and all(n.endswith(".bin") for n in names), "the shapes are written as they are", names)
            _print(design_save.damage(file) == "", "the file is whole", design_save.damage(file))
            again = App.openDocument(file)
            try:
                found = _looks(again)
                _print(found == want, "the design comes back the same", (sorted(found), sorted(want)))
                box2 = again.getObject("Box")
                box2.Height = 14
                again.recompute()
                _print("Invalid" not in again.getObject("Fillet").State, "...and can be changed")
            finally:
                App.closeDocument(again.Name)
        settings.RemInt("CompressionLevel")
        settings.RemBool("SaveBinaryBrep")
        # (FreeCAD's own autosave wrote shapes as text once "SaveBinaryBrep: no" stood there, which nobody had said)
        design_save.write_copy(doc, os.path.join(folder, "nobody.FCStd"))
        left = "CompressionLevel" in settings.GetInts(), "SaveBinaryBrep" in settings.GetBools()
        _print(left == (False, False), "a setting nobody made is not left behind", left)
        _packed_beside(doc, folder)
        App.closeDocument(doc.Name)
        _saved_again_and_again(folder)
    finally:
        settings.RemInt("CompressionLevel")
        settings.RemBool("SaveBinaryBrep")
        shutil.rmtree(folder, ignore_errors=True)
    print("\nfast save check done %d" % _count[0], flush=True)
