# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a recompute of a big design asks of its shapes, asked with less work and answered the same (speed round,
2026-12-29), in real FreeCAD without a window (unit/test_same_answers_quicker_freecad.py runs it). Work is counted, not
timed. The parts are made up here.

  read     shape_read.of(...) gives what the attribute gives, for faces, edges and corners.
  changed  shape_checks.changed_faces finds what holding every face against every other finds, also when a step takes the
           first faces away, and holds each face against a few only.
  origins  the names of a step that keeps none (Press Pull) are read one step back, not to their beginning, and the
           origins are those of before.
  merge    a merge that merged nothing is not looked at edge by edge, and says so; a real one is.
  info     which edges can be rounded is worked out once for a part, however often a value is typed.

Prints "[Fission 180] same answers OK|BAD <what>" per check, and "... done <n>"."""

import FreeCAD as App
import Part

from fission180 import blend, carried, lineage, merge_faces, presspull, refind, shape_checks, shape_read

V = App.Vector
_checks = {"n": 0}


def _say(ok, what):
    _checks["n"] += 1
    print("[Fission 180] same answers %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _plate(holes=8, more=0):
    """A plate with holes x holes bores, and `more` bosses cut into it."""
    shape = Part.makeBox(10.0 * holes, 10.0 * holes, 6.0)
    bores = [Part.makeCylinder(2.0, 6.0, V(10 * i + 5, 10 * k + 5, 0)) for i in range(holes) for k in range(holes)]
    shape = shape.cut(bores)
    if more:
        shape = shape.cut([Part.makeBox(1.0, 1.0, 1.0, V(10 * i, 10, 5.5)) for i in range(1, 1 + more)])
    return shape


def _numbers(value):
    if hasattr(value, "TypeId"):
        return value.TypeId
    if isinstance(value, (list, tuple)):
        return [_numbers(one) for one in value]
    if hasattr(value, "hashCode"):
        return value.hashCode()
    return str(value)


def _read():
    part = _plate(2)
    for kind, items, names in (
        ("Shape", part.Faces + part.Edges, ("BoundBox", "Orientation", "Edges", "Vertexes")),
        ("Face", part.Faces, ("Surface", "Area", "ParameterRange", "CenterOfMass", "Length")),
        ("Edge", part.Edges, ("Curve", "FirstParameter", "LastParameter", "Length")),
        ("Vertex", part.Vertexes, ("Point",)),
    ):
        for name in names:
            read = shape_read.of(name, kind)
            _say(all(_numbers(read(one)) == _numbers(getattr(one, name)) for one in items), "read %s of a %s" % (name, kind))
    a, b = part.Faces[0], part.Faces[1]
    _say(shape_read.of("isPartner")(a, a) and not shape_read.of("isPartner")(a, b), "read a method")
    try:
        shape_read.of("NoSuchThing")
        _say(False, "read what no shape has")
    except AttributeError:
        _say(True, "read what no shape has")


def _held_against_all(before, after):
    old, new, taken = before.Faces, [], set()
    for face in after.Faces:
        hit = next((i for i, other in enumerate(old) if i not in taken and face.isPartner(other)), None)
        if hit is None:
            new.append(face)
        else:
            taken.add(hit)
    return [face for i, face in enumerate(old) if i not in taken], new


def _changed():
    plate = _plate(8)
    shell = Part.makeCompound(plate.Faces)
    for what, before, after in (
        ("a cut", plate, _cut_again(plate)),
        ("nothing", plate, plate),
        ("the first ten faces gone", shell, Part.makeCompound(plate.Faces[10:])),
        ("ten faces before the others", Part.makeCompound(plate.Faces[10:]), shell),
        ("the other way round", shell, Part.makeCompound(plate.Faces[::-1])),
        ("nothing in common", plate, _plate(3)),
    ):
        codes = lambda some: sorted(face.hashCode() for face in some)  # noqa: E731
        gone, new = shape_checks.changed_faces(before, after)
        was_gone, was_new = _held_against_all(before, after)
        _say(codes(gone) == codes(was_gone) and codes(new) == codes(was_new), "changed faces: %s" % what)
    asked, real = [0], shape_read.of("isPartner")

    def counted(a, b):
        asked[0] += 1
        return real(a, b)

    shape_read._FOUND[("Shape", "isPartner")] = counted
    try:
        after = _cut_again(plate)
        shape_checks.changed_faces(plate, after)
    finally:
        shape_read._FOUND[("Shape", "isPartner")] = real
    faces = len(plate.Faces) + len(after.Faces)
    _say(0 < asked[0] <= 6 * faces, "changed faces: %d questions for %d faces" % (asked[0], faces))


def _cut_again(plate):
    return plate.cut([Part.makeBox(1.0, 1.0, 1.0, V(10 * i, 10, 5.5)) for i in range(1, 7)])


def _pushed(steps=12):
    """A block with a row of pockets, one step each, and a face of it pushed at the end."""
    doc = App.newDocument("SameAnswers")
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Outline")
    _square(sketch, 0, 0, 10.0 * steps, 20)
    pad = body.newObject("PartDesign::Pad", "Block")
    pad.Profile, pad.Length = sketch, 10
    doc.recompute()
    for i in range(steps):
        drawn = body.newObject("Sketcher::SketchObject", "Hole")
        drawn.Placement = App.Placement(V(0, 0, 10), App.Rotation())
        _square(drawn, 10 * i + 3, 5, 4, 4)
        cut = body.newObject("PartDesign::Pocket", "Pocket")
        cut.Profile, cut.Length = drawn, 3
        doc.recompute()
    top = max(range(len(body.Shape.Faces)), key=lambda i: body.Shape.Faces[i].CenterOfMass.x)
    push = presspull.make(body, body.Tip, ["Face%d" % (top + 1)], 2.0)
    doc.recompute()
    return doc, push


def _square(sketch, x, y, wide, high):
    at = [V(x, y, 0), V(x + wide, y, 0), V(x + wide, y + high, 0), V(x, y + high, 0)]
    for a, b in zip(at, at[1:] + at[:1]):
        sketch.addGeometry(Part.LineSegment(a, b), False)


def _origins():
    doc, push = _pushed()
    try:
        _say(push.isValid() and bool(push.Shape.Solids), "origins: the part is built")
        reads, real = [0], lineage._read

        def counted(hasher, number, index):
            reads[0] += 1
            return real(hasher, number, index)

        sketches = lineage.sketches_of(doc)
        faces = range(1, len(push.Shape.Faces) + 1)
        base = push.BaseFeature
        lineage._read = counted
        try:
            for step in (push, base):
                here = carried._Step(step, step.Shape, None, None)
                reads[0], count = 0, step.Shape.countElement("Face")
                here.called("Face1")
                _say(reads[0] <= 4 * count, "origins: %d names read for the %d faces of %s" % (reads[0], count, step.Name))
        finally:
            lineage._read = real
        found = [lineage.origin(push, "Face%d" % i, sketches) for i in faces]
        _say(sum(1 for one in found if one) >= len(found) - 2, "origins: told of a pushed part's faces")
        _say(len({one for one in found if one}) == sum(1 for one in found if one), "origins: each its own")
        same = refind.Pool(push.Shape, push)
        _say([same.origin(i) for i in faces] == found, "origins: asked again the same")
        _say(carried._by_number(doc, push.ID) is push, "origins: an object by its number")
        _say(carried._by_number(doc, 10**6) is None and carried._by_number(doc, 1 << 80) is None, "origins: no such number")
    finally:
        App.closeDocument(doc.Name)


def _merge():
    looked, real = [0], merge_faces._kept

    def counted(*args):
        looked[0] += 1
        return real(*args)

    merge_faces._kept = counted
    try:
        plate = _plate(4)
        out = merge_faces.refined(plate)
        _say(looked[0] == 0 and merge_faces.untouched(out), "merge: nothing to merge, nothing looked at")
        _say(out.isValid() and len(out.Faces) == len(plate.Faces) and abs(out.Volume - plate.Volume) < 1e-6, "merge: the same solid")
        two = Part.makeBox(10, 10, 10).fuse(Part.makeBox(10, 10, 10, V(10, 0, 0)))
        out = merge_faces.refined(two)
        _say(looked[0] == 1 and not merge_faces.untouched(out), "merge: a real one is looked at")
        _say(len(out.Faces) == 6 and len(two.Faces) == 10, "merge: two boxes are one")
        _say(not merge_faces.untouched(None) and not merge_faces.untouched(two), "merge: another shape is not it")
    finally:
        merge_faces._kept = real


def _info():
    plate = _plate(3)
    first = blend.info_of(plate)
    _say(first.sharp("Edge1") == blend.ShapeInfo(plate).sharp("Edge1"), "info: the same answer")
    _say(blend.info_of(plate.copy()) is not first, "info: another part, another one")
    _say(blend.info_of(plate) is first, "info: once for a part")
    _say(blend.info_of(plate.reversed()) is not first, "info: not for the part inside out")


def main():
    for check in (_read, _changed, _origins, _merge, _info):
        try:
            check()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _say(False, "%s raised %s" % (check.__name__, exc))
    print("[Fission 180] same answers done %d" % _checks["n"], flush=True)
