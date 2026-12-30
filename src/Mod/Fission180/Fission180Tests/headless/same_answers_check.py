# SPDX-License-Identifier: LGPL-2.1-or-later
"""Work Fission 180 now skips or does once gives the answers it gave before, on real
FreeCAD shapes (the Quest efficiency pass, group g08). Runs in FreeCAD without a window;
Fission180Tests/unit/test_same_answers_freecad.py runs it. The logic that needs no shapes is
in Fission180Tests/unit/test_same_answers_quicker.py.

- appearance.face_looks: faces with their own look are found with a box check first (S03-03):
  the same look on every face as the plain test of every face against every look, on a
  holed plate, a cylinder, a filleted box, a curved (B-spline) face and a moved body.
- taskui's "heavy part" count: countSubElements("Face") is len(shape.Faces) (S15-07).
- derive.masters: the same Derives in the same order as the scan of every object (S04-08).
- surface_iso.lengths: the same lengths as with the surface read at every sample (S14-19).
- hole_snaps: closing a design lets the snap indexes go (S06-09).
- pattern_ui.Marks: the same highlight asked for again is not drawn again (S09-04).
- section_ui: a body's section cut is kept while its solid and the cut are the same, and the
  picture is the one drawn from scratch (S11-06).

Prints "same answers OK|BAD <what>" per check and "same answers done <n>"."""

COUNT = {"done": 0}


def _print(ok, what):
    print("same answers %s %s" % ("OK" if ok else "BAD", what))
    return ok


def _check(ok, what):
    COUNT["done"] += 1
    return _print(bool(ok), what)


# -- appearance.face_looks --------------------------------------------------------------------------
def _old_face_looks(shape, data, frame=None):
    """face_looks as it was: every face against every look with the distance test."""
    import FreeCAD as App

    from fission180 import appearance

    frame = frame if frame is not None else App.Placement()
    shifts = [appearance._shift(frame, entry) for entry in data["faces"]]
    out = []
    for face in shape.Faces:
        look = None
        for entry, shift in zip(data["faces"], shifts):
            if appearance._matches(face, entry, shift):
                look = entry["look"]
        out.append(look)
    return out


def _entries(faces, picks, frame, nudge=0.0):
    """Face looks on faces `picks`, each its own colour, given while the body was at `frame`.
    `nudge` moves each point off its face along the normal (mm)."""
    import FreeCAD as App

    from fission180 import appearance

    entries = []
    for k, i in enumerate(picks):
        point, normal = appearance._probe(faces[i])
        point = point + normal * nudge
        look = appearance.custom((0.1 + 0.08 * k, 0.9 - 0.07 * k, 0.3))
        if frame is not None:  # given at `frame`: stored where it was then
            point = frame.multVec(point)
            normal = frame.Rotation.multVec(normal)
        entries.append(
            {
                "point": [point.x, point.y, point.z],
                "normal": [normal.x, normal.y, normal.z],
                "look": look,
                "frame": appearance._save(frame if frame is not None else App.Placement()),
            }
        )
    return {"faces": entries}


def _plate(doc):
    body = doc.addObject("PartDesign::Body", "Plate")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 80, 60, 8
    for i in range(3):
        for j in range(3):
            hole = body.newObject("PartDesign::SubtractiveCylinder", "H%d%d" % (i, j))
            hole.Radius, hole.Height = 3, 30
            hole.Placement.Base = (15 + 25 * i, 12 + 18 * j, -5)
    doc.recompute()
    return body.Tip.Shape


def _curved():
    import FreeCAD as App
    import Part

    low = Part.Wire(Part.makeCircle(10, App.Vector(0, 0, 0)))
    mid = Part.Wire(Part.Ellipse(App.Vector(0, 0, 15), 14, 8).toShape())
    top = Part.Wire(Part.makeCircle(6, App.Vector(2, 1, 30)))
    return Part.makeLoft([low, mid, top], True, False)


def face_looks(doc):
    import FreeCAD as App
    import Part

    from fission180 import appearance

    box = Part.makeBox(30, 20, 10)
    fillet = box.makeFillet(3, box.Edges[:6])
    shapes = {
        "holed plate": _plate(doc),
        "cylinder": Part.makeCylinder(8, 25),
        "filleted box": fillet,
        "curved": _curved(),
    }
    moved = App.Placement(App.Vector(12, -7, 3), App.Rotation(App.Vector(1, 1, 0), 37))
    for name, shape in shapes.items():
        faces = shape.Faces
        picks = sorted({0, len(faces) // 3, len(faces) // 2, len(faces) - 1})
        for nudge in (0.0, 4e-6, 3e-5):  # on the face; within the 1e-5 match; beyond it
            data = _entries(faces, picks, None, nudge)
            new = appearance.face_looks(shape, data)
            old = _old_face_looks(shape, data)
            same = all(a is b for a, b in zip(new, old)) and len(new) == len(old)
            lit = sum(1 for a in new if a is not None)
            _check(
                same,
                "face looks: %s, %d of %d faces lit (off by %g mm)" % (name, lit, len(new), nudge),
            )
        # the looks given while the body sat elsewhere (a Move step since): shifted back
        data = _entries(faces, picks, moved.inverse())
        new = appearance.face_looks(shape, data, App.Placement())
        old = _old_face_looks(shape, data, App.Placement())
        same = all(a is b for a, b in zip(new, old)) and len(new) == len(old)
        _check(
            same and any(new),
            "face looks: %s after a move (%d lit)" % (name, sum(1 for a in new if a)),
        )


# -- countSubElements -----------------------------------------------------------------------------
def face_counts(doc):
    import Part

    box = Part.makeBox(10, 10, 10)
    shapes = {
        "box": box,
        "filleted": box.makeFillet(2, box.Edges[:4]),
        "shared faces": Part.makeCompound([box, box, box.copy()]),
        "sphere": Part.makeSphere(5),
        "loft": _curved(),
    }
    for obj in doc.Objects:
        shape = getattr(obj, "Shape", None)
        if shape is not None and not shape.isNull():
            shapes["step %s" % obj.Name] = shape
    for name, shape in shapes.items():
        _check(
            shape.countSubElements("Face") == len(shape.Faces),
            "face count: %s %d" % (name, len(shape.Faces)),
        )


# -- derive.masters -------------------------------------------------------------------------------
def derive_masters(doc):
    from fission180 import bodies, derive

    doc.addObject("App::FeaturePython", "Plain")
    first = derive.make_master(doc, "/nowhere/first.FCStd")
    doc.addObject("Part::Feature", "Solid")
    other = doc.addObject("App::FeaturePython", "Other")
    bodies.mark(other, "Something Else")
    second = derive.make_master(doc, "/nowhere/second.FCStd")
    old = [o for o in doc.Objects if derive.is_derive(o)]
    new = derive.masters(doc)
    _check(new == old and new == [first, second], "derive masters: %s" % [o.Name for o in new])
    _check(derive.masters(None) == [], "derive masters: no design")


# -- surface_iso.lengths --------------------------------------------------------------------------
def iso_lengths(doc):
    import Part

    from fission180 import surface_iso

    def old(face, direction, samples=surface_iso.SAMPLES):
        (a, b), (c, d) = surface_iso.ranges(face, direction)
        middle = 0.5 * (c + d)

        def point(across):
            s = face.Surface
            return s.value(across, middle) if direction == "U" else s.value(middle, across)

        out = [0.0]
        last = point(a)
        for i in range(1, samples + 1):
            here = point(a + (b - a) * i / float(samples))
            out.append(out[-1] + (here - last).Length)
            last = here
        return out

    faces = {"cylinder": Part.makeCylinder(5, 12).Faces[0], "loft": _curved().Faces[0]}
    for name, face in faces.items():
        for direction in ("U", "V"):
            new = surface_iso.lengths(face, direction)
            _check(
                new == old(face, direction),
                "iso lengths: %s %s %.4f mm" % (name, direction, new[-1]),
            )


# -- hole_snaps -----------------------------------------------------------------------------------
def snap_indexes():
    import FreeCAD as App
    import Part

    from fission180 import hole_snaps

    doc = App.newDocument("SameAnswersSnaps")
    shape = Part.makeBox(20, 10, 5).cut(Part.makeCylinder(2, 10, App.Vector(10, 5, -1)))
    before = hole_snaps.snaps(shape, "Face6")
    _check(len(hole_snaps._CACHE) >= 1 and before, "snap index made (%d snaps)" % len(before))
    App.closeDocument(doc.Name)
    _check(hole_snaps._CACHE == [], "snap indexes let go when a design closes")
    again = hole_snaps.snaps(shape, "Face6")
    key = lambda s: (
        s["kind"],
        round(s["point"].x, 9),
        round(s["point"].y, 9),
        round(s["point"].z, 9),
    )  # noqa: E731
    _check(
        sorted(map(key, again)) == sorted(map(key, before)), "snap index made again: the same snaps"
    )


# -- Coin drawings: the pattern highlight and the section caps ----------------------------------
def _scene_digest(node):
    """What a Coin group draws (node kinds, points, indices, colours), as one string."""
    out = []

    def walk(group):
        for i in range(group.getNumChildren()):
            child = group.getChild(i)
            kind = child.getTypeId().getName().getString()
            if kind == "Coordinate3":
                out.append(
                    tuple(round(v, 9) for p in child.point.getValues() for v in p.getValue())
                )
            elif kind == "IndexedFaceSet":
                out.append(tuple(child.coordIndex.getValues()))
            elif kind == "Material":
                out.append(tuple(round(v, 9) for v in child.diffuseColor[0].getValue()))
            else:
                out.append(kind)
            if hasattr(child, "getNumChildren"):
                walk(child)

    walk(node)
    return repr(out)


class _View:
    def __init__(self):
        from pivy import coin

        self.graph = coin.SoSeparator()

    def getSceneGraph(self):
        return self.graph


def pattern_highlight():
    """S09-04: the same faces and lines asked for again are not drawn (and meshed) again."""
    import FreeCAD as App
    import Part

    from fission180 import pattern_ui

    shape = Part.makeBox(40, 30, 6).cut(Part.makeCylinder(3, 10, App.Vector(20, 15, -2)))
    faces = list(shape.Faces)
    lines = [(App.Vector(0, 0, 0), App.Vector(10, 0, 0))]
    marks = pattern_ui.Marks(_View())
    marks.show(faces, lines)
    marks.content.getChild(0).setName("DrawnBefore")  # (a node drawn anew has no name)

    def kept():
        return marks.content.getChild(0).getName().getString() == "DrawnBefore"

    drawn = _scene_digest(marks.content)
    marks.show(faces, [(App.Vector(0, 0, 0), App.Vector(10, 0, 0))])
    _check(kept(), "pattern highlight: the same faces are not drawn again")
    fresh = pattern_ui.Marks(_View())
    fresh.show(faces, lines)
    _check(
        _scene_digest(fresh.content) == drawn, "pattern highlight: the same picture as a new one"
    )
    marks.show(faces, [(App.Vector(0, 0, 0), App.Vector(0, 12, 0))])
    moved = pattern_ui.Marks(_View())
    moved.show(faces, [(App.Vector(0, 0, 0), App.Vector(0, 12, 0))])
    _check(
        not kept() and _scene_digest(marks.content) == _scene_digest(moved.content),
        "pattern highlight: a new direction is drawn",
    )
    marks.show(faces[:2], [])
    _check(marks.content.getNumChildren() == 2, "pattern highlight: fewer faces are drawn")


def section_caps():
    """S11-06: a body's cut is kept while its solid and the cut stay the same: the picture is
    the one a section drawn from scratch gives, with the booleans only for changed bodies."""
    import types

    import FreeCAD as App
    import Part
    from pivy import coin

    from fission180 import section, section_ui

    plate = Part.makeBox(60, 40, 10).cut(
        Part.makeCompound(
            [
                Part.makeCylinder(2.5, 10, App.Vector(8 + i * 13, 8 + j * 13, 0))
                for i in range(4)
                for j in range(3)
            ]
        )
    )
    shapes = {"Body": plate, "Body001": Part.makeCylinder(10, 30, App.Vector(100, 0, -10))}
    targets = [
        types.SimpleNamespace(Name=name, ViewObject=types.SimpleNamespace(ShapeColor=color))
        for name, color in (("Body", (0.8, 0.5, 0.2, 0.0)), ("Body001", (0.2, 0.5, 0.8, 0.0)))
    ]
    cuts, made = section_ui.cut_shapes, section.cap_faces
    count = {"caps": 0}

    def counted(shape, place):
        count["caps"] += 1
        return made(shape, place)

    section_ui.cut_shapes = lambda doc: [(t, shapes[t.Name]) for t in targets]
    section.cap_faces = counted
    # (all bodies at once, however slow the machine: the rest would follow in the next turns, and nothing turns here)
    first, section_ui.FIRST_S = section_ui.FIRST_S, None
    try:
        cut = types.SimpleNamespace(
            CutPlacement=App.Placement(App.Vector(0, 0, 5), App.Rotation()),
            Document=None,
            SectionColor="Body",
            CustomColor=(1.0, 0.0, 0.0),
            ShowHatch=True,
        )

        def drawn(view_provider):
            # (which body is drawn first says nothing: those cut quickest the last time go first)
            content = view_provider.content
            return sorted(_scene_digest(content.getChild(i)) for i in range(content.getNumChildren()))

        def from_scratch():
            fresh = section_ui.ViewProviderSection.__new__(section_ui.ViewProviderSection)
            fresh.content = coin.SoSeparator()
            fresh.redraw(cut, [cut])
            return drawn(fresh)

        vp = section_ui.ViewProviderSection.__new__(section_ui.ViewProviderSection)
        vp.content = coin.SoSeparator()
        vp.redraw(cut, [cut])
        vp.redraw(cut, [cut])
        _check(
            count["caps"] == 2, "section caps: kept for an unchanged design (%d)" % count["caps"]
        )
        _check(drawn(vp) == from_scratch(), "section caps: the same picture")
        moved = shapes["Body001"].copy()
        moved.translate(App.Vector(5, 0, 0))
        shapes["Body001"] = moved
        count["caps"] = 0
        vp.redraw(cut, [cut])
        _check(count["caps"] == 1, "section caps: only the moved body cut again")
        _check(drawn(vp) == from_scratch(), "section caps: the same picture after a move")
        cut.CutPlacement = App.Placement(App.Vector(0, 0, 3), App.Rotation(App.Vector(1, 0, 0), 20))
        count["caps"] = 0
        vp.redraw(cut, [cut])
        _check(count["caps"] == 2, "section caps: a new cut cuts every body again")
        _check(drawn(vp) == from_scratch(), "section caps: the same picture for a new cut")
        cut.SectionColor, cut.ShowHatch = "Custom", False
        vp.redraw(cut, [cut])
        _check(drawn(vp) == from_scratch(), "section caps: colour and hatch follow")
    finally:
        section_ui.cut_shapes, section.cap_faces, section_ui.FIRST_S = cuts, made, first


def main():
    import FreeCAD as App

    doc = App.newDocument("SameAnswers")
    for name, fn in (
        ("face looks", lambda: face_looks(doc)),
        ("face counts", lambda: face_counts(doc)),
        ("derive masters", lambda: derive_masters(doc)),
        ("iso lengths", lambda: iso_lengths(doc)),
        ("snap indexes", snap_indexes),
        ("pattern highlight", pattern_highlight),
        ("section caps", section_caps),
    ):
        try:
            fn()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _check(False, "%s raised %s" % (name, exc))
    App.closeDocument(doc.Name)
    print("same answers done %d" % COUNT["done"])


if __name__ == "__main__":
    main()
