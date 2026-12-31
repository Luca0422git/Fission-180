# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step's solid is where it was made, in a part that was moved and turned, in real FreeCAD without a window: run by
Fission180Tests/unit/test_step_place_freecad.py. Prints "step place OK|BAD <what>" for each thing looked at and, last,
"step place done <n> <bad>".

While a step is computed, FreeCAD puts the step's own Placement in the place of the one its new shape carries. A solid
that carries one is one a boolean gave back whole: a Box away from the origin that lies all in the room an Intersect
keeps, or a tool that lies all inside the part. Such a part jumped to its origin (2026-12-30), and so did a sheet that
starts with a Box, at its first Hem, Bend or rounded corner.

  inside   the tool of an Intersect lies all in the part: what is left is the tool, where it was drawn
  over     the part lies all in the tool: the part stays where it is (the part starts with a Box or a Cylinder
           that was put away from the origin, and turned)
  older    a design that an older program saved with its part jumped, and more steps on it since: it stays as it is
  joined   a Join never moved its part
  older_.. such a step pasted as a new one; edited; one that had not jumped
  edited   a step of this program is never taken for one of those, whatever is typed, undone, saved and opened
  on       a step on such a Box is the step on the same Box at the origin, carried along (Draft is not among them:
           FreeCAD's own is wrong at its first computing there, cured by core patch 70)"""

import FreeCAD as App

V = App.Vector
RESULTS = []
MOVED = App.Placement(V(70, -40, 30), App.Rotation(V(1, 2, 3), 40))  # the part in the design
AWAY = App.Placement(V(40, 45, 30), App.Rotation(V(3, -1, 2), 25))  # its Box in the part


def _say(what, ok, more=""):
    RESULTS.append(bool(ok))
    print("step place %s %s %s" % ("OK" if ok else "BAD", what, more), flush=True)


def _box_of(shape):
    b = shape.BoundBox
    return [b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax]


def _off(one, other):
    """How far two solids are from being the same: the ends of their boxes, their volumes."""
    ends = max(abs(a - b) for a, b in zip(_box_of(one), _box_of(other)))
    return max(ends, abs(one.Volume - other.Volume) / max(1.0, abs(other.Volume)))


def _part(size, place, kind="Box", component=None):
    """A new design with one part, moved and turned, that starts with a Box (or Cylinder) at `place` in it."""
    from fission180 import components

    doc = App.newDocument("StepPlace")
    components.keep_root_origin(doc)
    holder = components.new_component(doc, component) if component else None
    body = components.new_body_in(doc, holder, "Part")
    first = body.newObject("PartDesign::Additive" + kind, "First")
    if kind == "Box":
        first.Length, first.Width, first.Height = size
    else:
        first.Radius, first.Height = size
    first.Placement = place
    body.Placement = MOVED
    doc.recompute()
    return doc, body, first


# -- the tools of an Intersect -----------------------------------------------------------------
def _plane(body, height):
    made = body.newObject("PartDesign::Plane", "Plane")
    flat = next(o for o in body.Origin.OriginFeatures if o.Name.startswith("XY_Plane"))
    made.AttachmentSupport = [(flat, "")]
    made.MapMode = "FlatFace"
    made.AttachmentOffset.Base = V(0, 0, height)
    body.Document.recompute()
    return made


def _sketch(body, plane, height, at=None, size=0.0, line=None):
    import Part

    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    flat = next(o for o in body.Origin.OriginFeatures if o.Name.startswith(plane))
    sketch.AttachmentSupport = [(flat, "")]
    sketch.MapMode = "FlatFace"
    sketch.AttachmentOffset = App.Placement(V(0, 0, height), App.Rotation())
    if line:
        sketch.addGeometry(Part.LineSegment(V(*line[0], 0), V(*line[1], 0)), False)
    else:
        x, y = at
        p = [V(x, y, 0), V(x + size, y, 0), V(x + size, y + size, 0), V(x, y + size, 0)]
        for i in range(4):
            sketch.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4]), False)
    body.Document.recompute()
    return sketch


def _primitive(kind, low, **options):
    def make(body):
        from fission180 import primitives

        return primitives.make(kind, (_plane(body, low), ""), dict(options, operation="intersect"))

    return make


def _extrude(low, at, size, far, **options):
    def make(body):
        from fission180 import extrude

        sketch = _sketch(body, "XY_Plane", low, at, size)
        return extrude.make(body, [(sketch, "")], dict(options, operation="intersect", distance=far), "Extrude")

    return make


def _revolve(low, at, size, angle):
    def make(body):
        from fission180 import revolve

        sketch = _sketch(body, "XY_Plane", low, at, size)
        return revolve.make([(sketch, "")], (sketch, "Edge1"), {"operation": "intersect", "angle": angle})

    return make


def _upright(body, at, size, low, high):
    """A line up through the middle of a square."""
    x, y = at[0] + size / 2.0, at[1] + size / 2.0
    return _sketch(body, "XZ_Plane", -y, line=((x, low), (x, high)))


def _sweep(low, at, size, high):
    def make(body):
        from fission180 import sweep

        sketch, path = _sketch(body, "XY_Plane", low, at, size), _upright(body, at, size, low, high)
        return sweep.make([(sketch, "")], [(path, "Edge1")], {"operation": "intersect"})

    return make


def _loft(low, at, size, high):
    def make(body):
        from fission180 import loft

        one, other = _sketch(body, "XY_Plane", low, at, size), _sketch(body, "XY_Plane", high, at, size)
        return loft.make([(one, ""), (other, "")], {"operation": "intersect"})

    return make


def _pipe(low, at, size, high):
    def make(body):
        from fission180 import pipe

        path = _upright(body, at, 0, low, high)
        return pipe.make([(path, "Edge1")], {"operation": "intersect", "section_size": size})

    return make


# (what, the step, the middle of what is left in the part's own coordinates, how much of it; None: not told by hand)
INSIDE = [
    ("a Box", _primitive("box", 30, length=10, width=10, height=10, x=50, y=50), (55, 55, 35), 1000.0),
    ("a Cylinder", _primitive("cylinder", 30, diameter=10, height=10, x=50, y=50), (50, 50, 35), 785.398163),
    ("a Sphere", _primitive("sphere", 30, diameter=10, x=50, y=50), (50, 50, 30), 523.598776),
    ("a Torus", _primitive("torus", 30, x=50, y=50), (50, 50, 30), None),
    ("an Extrude", _extrude(30, (20, 20), 10, 15.0), (25, 25, 37.5), 1500.0),
    ("a Revolve", _revolve(30, (20, 20), 10, 90.0), (25, 24.2441, 34.2441), 785.398163),
    ("a Sweep", _sweep(30, (20, 20), 10, 60), (25, 25, 45), 3000.0),
    ("a Loft", _loft(30, (20, 20), 10, 60), (25, 25, 45), 3000.0),
    ("a Pipe", _pipe(30, (25, 30), 10.0, 60), (25, 30, 45), 2356.194490),
]
OVER = [
    ("a Box", _primitive("box", -10, length=100, width=100, height=100)),
    ("a Cylinder", _primitive("cylinder", -10, diameter=300, height=100)),
    ("a Sphere", _primitive("sphere", -10, diameter=400)),
    ("an Extrude", _extrude(-10, (0, 0), 100, 100.0)),
    ("a tapered Extrude", _extrude(-10, (0, 0), 100, 100.0, taper=2.0)),
    ("a Revolve", _revolve(-10, (0, 0), 100, 359.0)),
    ("a Sweep", _sweep(-10, (0, 0), 100, 90)),
    ("a Loft", _loft(-10, (0, 0), 100, 90)),
    ("a Pipe", _pipe(-10, (45, 50), 100.0, 90)),
]


def inside():
    for what, make, wanted, volume in INSIDE:
        doc, body, _first = _part((100, 100, 100), App.Placement())
        try:
            make(body)
            doc.recompute()
            step = body.Tip
            shape = step.Shape
            middle = shape.Solids[0].CenterOfMass
            told = "%s %.4f" % ([round(v, 3) for v in middle], shape.Volume)
            ok = step.isValid() and len(shape.Solids) == 1 and shape.Volume < 50000
            ok = ok and (middle - V(*wanted)).Length < 0.02 and (volume is None or abs(shape.Volume - volume) < 1e-3)
            _say("%s all inside the part is what an Intersect leaves, where it was drawn" % what, ok, told)
            there = MOVED.multVec(middle)
            _say("%s: and in the design" % what, (body.Shape.Solids[0].CenterOfMass - there).Length < 1e-6)
        finally:
            App.closeDocument(doc.Name)


def over():
    for first, size in (("Box", (10, 12, 14)), ("Cylinder", (5, 14))):
        for what, make in OVER:
            doc, body, _f = _part(size, AWAY, first)
            try:
                was = body.Tip.Shape.copy()
                step = make(body)
                doc.recompute()
                step = body.Tip
                off = _off(step.Shape, was)
                _say(
                    "%s round a part of a %s leaves it where it is" % (what, first),
                    step.isValid() and step.Name != "First" and off < 1e-5,
                    "%.6f" % off,
                )
                step.touch()
                doc.recompute()
                _say("%s round a %s: again when computed once more" % (what, first), _off(body.Tip.Shape, was) < 1e-5)
            finally:
                App.closeDocument(doc.Name)


def over_an_extrude():
    """The part starts with an Extrude of a sketch on a side plane: its Shape carries the sketch's place."""
    from fission180 import components, extrude

    doc = App.newDocument("StepPlace")
    try:
        components.keep_root_origin(doc)
        body = components.new_body_in(doc, None, "Part")
        body.Placement = MOVED
        doc.recompute()
        sketch = _sketch(body, "XZ_Plane", -40, (20, 10), 15)
        extrude.make(body, [(sketch, "")], {"operation": "new_body", "distance": 20.0}, "First")
        doc.recompute()
        body = next(o for o in reversed(doc.Objects) if o.TypeId == "PartDesign::Body" and o.Tip is not None)
        was = body.Tip.Shape.copy()
        body.Placement = MOVED
        doc.recompute()
        first = body.Tip
        _extrude(-10, (0, 0), 100, 100.0)(body)
        doc.recompute()
        off = _off(body.Tip.Shape, was)
        ok = body.Tip is not first and body.Tip.isValid() and off < 1e-5
        _say("an Extrude round a part of an Extrude on a side plane leaves it where it is", ok, "%.6f" % off)
        _say("(and that first Extrude carries a place)", not was.Placement.isIdentity(), was.Placement)
    finally:
        App.closeDocument(doc.Name)


# -- steps on a Box that stands away from the origin -------------------------------------------
def _sheet(body):
    from fission180 import sheetmetal

    sheetmetal.make_sheet_metal_body(body, sheetmetal.active_rule_name(body.Document))
    return float(sheetmetal.rule_for_body(body)["thickness"])


def _edge_at(shape, *point):
    """The edge of a plain Box (its own coordinates) whose middle is nearest."""
    at = [(e.CenterOfMass - V(*point)).Length for e in shape.Edges]
    return "Edge%d" % (at.index(min(at)) + 1)


def _hem(body, first, plain, size):
    from fission180 import sheetmetal_hem

    sheetmetal_hem.make(body, first, [_edge_at(plain, size[0], size[1] / 2, size[2])])


def _sheet_round(kind):
    def make(body, first, plain, size):
        from fission180 import sheetmetal_corner_round

        edge = _edge_at(plain, size[0], size[1], size[2] / 2)
        sheetmetal_corner_round.make(body, first, kind, [{"edges": [edge], "value": 3.0}])

    return make


def _line_over(body, first, height, start, end):
    """A sketch line in the Box's own coordinates, `height` over its foot."""
    import Part

    line = body.newObject("Sketcher::SketchObject", "Line")
    line.addGeometry(Part.LineSegment(V(*start, 0), V(*end, 0)), False)
    line.Placement = first.Placement.multiply(App.Placement(V(0, 0, height), App.Rotation()))
    body.Document.recompute()
    return line


def _lofted(body, first, plain, size):
    from fission180 import sheetmetal_lofted

    low = _line_over(body, first, size[2] / 2, (5, 10), (25, 10))  # (in the sheet: Join needs them to meet)
    high = _line_over(body, first, 30.0, (5, 20), (25, 20))
    sheetmetal_lofted.make(body, [(low, [])], [(high, [])], {"operation": "join"})


def _bend(body, first, plain, size):
    from fission180 import sheetmetal_bend

    line = _line_over(body, first, size[2], (size[0] / 2, 0), (size[0] / 2, size[1]))
    top = [i for i, f in enumerate(plain.Faces) if abs(f.CenterOfMass.z - size[2]) < 1e-9][0]
    point = first.Placement.multVec(V(2, 2, size[2]))
    sheetmetal_bend.make(body, first, "Face%d" % (top + 1), point, [(line, ["Edge1"])])


def _fillet(body, first, plain, size):
    from fission180 import fillet_core, fillet_sets

    spec, row = fillet_core.default_spec("fillet"), fillet_core.new_set("fillet")
    row["count"], row["radius"] = 1, 2.0
    spec["sets"] = [row]
    fillet_sets.make(body, first, spec, [_edge_at(plain, size[0], size[1] / 2, size[2])])


def _shell(body, first, plain, size):
    from fission180 import shelling

    shelling.make(body, first, ["Face6"], {"inside": 1.0})


def _scale(body, first, plain, size):
    from fission180 import scale

    scale.make(body, first, (first, "Vertex1"), {"uniform": True, "factor": 1.5})


def _pull(body, first, plain, size):
    from fission180 import presspull

    presspull.make(body, first, ["Face6"], 2.0)


ON = [
    ("a Hem", _hem, True),
    ("a rounded corner of a sheet", _sheet_round("fillet"), True),
    ("a bevelled corner of a sheet", _sheet_round("chamfer"), True),
    ("a Bend", _bend, True),
    ("a Lofted Flange", _lofted, True),
    ("a Fillet", _fillet, False),
    ("a Shell", _shell, False),
    ("a Scale", _scale, False),
    ("a Press Pull", _pull, False),
]


def on():
    for what, make, sheet in ON:
        got = []
        for place in (App.Placement(), AWAY):
            doc, body, first = _part((40, 30, 12), place)
            try:
                size = (40.0, 30.0, 12.0)
                if sheet:
                    size = (40.0, 30.0, _sheet(body))
                    first.Height = size[2]
                doc.recompute()
                plain = first.Shape.copy()
                plain.Placement = App.Placement()
                make(body, first, plain, size)
                doc.recompute()
                step = body.Tip
                if not step.isValid() or step.Name == "First":
                    raise AssertionError("not made: %s" % step.getStatusString())
                shape = step.Shape.copy()
                own = shape.Placement
                shape.Placement = App.Placement()
                shape.transformShape(AWAY.multiply(own).toMatrix() if place.isIdentity() else own.toMatrix(), True)
                got.append(shape)
            except Exception as exc:
                got.append(str(exc)[:200])
            finally:
                App.closeDocument(doc.Name)
        if any(isinstance(one, str) for one in got):
            _say("%s on a Box away from the origin" % what, False, got)
            continue
        off = _off(got[1], got[0])
        told = "%s on a Box away from the origin is the one at the origin, carried along" % what
        _say(told, off < 1e-4, "%.6f" % off)


# -- designs of older programs -----------------------------------------------------------------
def _as_before(make):
    """`make` in a program that let the part jump, and notes nothing."""
    from fission180 import bodies

    ask, note = bodies._older, bodies._note
    bodies._older, bodies._note = lambda _obj: True, lambda *_a: None
    try:
        return make()
    finally:
        bodies._older, bodies._note = ask, note


def _go_on(body):
    """A Fillet and a Hole on the part as it is seen."""
    from fission180 import hole

    _fillet(body, body.Tip, body.Tip.Shape, (0, 0, 0))
    body.Document.recompute()
    flat = [f for f in enumerate(body.Tip.Shape.Faces, 1) if f[1].Surface.TypeId == "Part::GeomPlane"]
    number, face = max(flat, key=lambda one: one[1].Area)
    options = {"diameter": 2.0, "extent": "distance", "depth": 3.0}
    hole.make_single(body, body.Tip, "Face%d" % number, face.CenterOfMass, options)
    body.Document.recompute()


def _reopened(doc):
    import os
    import tempfile

    path = os.path.join(tempfile.mkdtemp(), "older.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    return App.openDocument(path)


def _noted(doc):
    """The steps said to stand where an older program put them."""
    from fission180 import bodies, timeline_ops

    said = ("warning", bodies.AT_ORIGIN_TEXT)
    return [o.Name for o in doc.Objects if hasattr(o, "Shape") and timeline_ops.problem(o) == said]


def _all_again(doc):
    for obj in doc.Objects:
        obj.touch()
    doc.recompute()


def older():
    from fission180 import pipe

    def misses(body):
        """A Pipe's own cut that goes past the part (it alone has no word for that)."""
        ask, pipe.needs_own_step = pipe.needs_own_step, lambda *_a: True
        try:
            path = _upright(body, (400, 400), 0, 0, 20)
            return pipe.make([(path, "Edge1")], {"operation": "cut", "section_size": 5.0})
        finally:
            pipe.needs_own_step = ask

    inner = _primitive("box", 30, length=20, width=16, height=12, x=50, y=50)
    cases = [
        ("an Extrude round it", (30, 24, 14), AWAY, _extrude(-10, (0, 0), 100, 100.0)),
        ("a Loft round it", (30, 24, 14), AWAY, _loft(-10, (0, 0), 100, 90)),
        ("a Box inside it", (100, 100, 100), App.Placement(), inner),
        ("a Hem", (40, 30, 12), AWAY, None),
        ("a Pipe that cuts nothing", (30, 24, 14), AWAY, misses),
    ]
    for what, size, place, make in cases:
        doc, body, first = _part(size, place)
        if make is None:
            first.Height = _sheet(body)
            doc.recompute()
            thick = (40.0, 30.0, first.Height.Value)
            plain = first.Shape.copy()
            plain.Placement = App.Placement()
            _as_before(lambda: (_hem(body, first, plain, thick), doc.recompute()))
        else:
            _as_before(lambda: (make(body), doc.recompute()))
        step = body.Tip.Name
        _as_before(lambda: _go_on(body))
        tip = body.Tip.Name
        held = _as_before(lambda: _off(doc.getObject(step).Shape, first.Shape)) if place is AWAY else 50.0
        faces = len(body.Tip.Shape.Faces)
        doc = _reopened(doc)
        try:
            was = doc.getObject(tip).Shape.copy()
            _say("%s, in an older design: the part had jumped" % what, held > 10 and len(was.Faces) == faces)
            quiet = not doc.UndoCount and not any("Touched" in o.State for o in doc.Objects)
            _say("%s: opened, the timeline says which step it is" % what, _noted(doc) == [step], _noted(doc))
            _say("%s: opened, and nothing is touched or can be undone" % what, quiet)
            for time in ("computed", "computed once more", "saved, opened and computed"):
                if time.startswith("saved"):
                    doc = _reopened(doc)
                _all_again(doc)
                now, good = doc.getObject(tip).Shape, all(o.isValid() for o in doc.Objects)
                off = _off(now, was)
                ok = good and off < 1e-5 and len(now.Faces) == faces
                _say("%s: %s, everything on it is as it was saved" % (what, time), ok, "%.6f" % off)
            first = doc.getObject("First")
            first.Length = first.Length.Value + 1.0
            doc.recompute()
            low = doc.getObject(step).Shape.BoundBox
            _say("%s: an earlier step changed, and it stays there" % what, abs(low.XMin) < 5 and abs(low.ZMin) < 5)
            _say("%s: the timeline still says so" % what, _noted(doc) == [step], _noted(doc))
        finally:
            App.closeDocument(doc.Name)


def joined():
    """A Join never moved the part, in the older program either: nothing of it is noted or kept."""
    from fission180 import extrude, loft

    def own(options):
        sketch = _sketch(doc.getObject(body), "XY_Plane", low, at, size)
        if options is None:
            other = _sketch(doc.getObject(body), "XY_Plane", low + high, at, size)
            return loft.make([(sketch, ""), (other, "")], {"operation": "join"})
        return extrude.make(doc.getObject(body), [(sketch, "")], options)

    asks = extrude.own_feature_needed, loft.native_type
    extrude.own_feature_needed, loft.native_type = lambda *_a: True, lambda *_a: None
    try:
        tools = ("inside", 45, (45, 45), 10, 10.0), ("round", -200, (-200, -200), 500, 500.0)
        for what, low, at, size, high in tools:
            for kind, options in (("an Extrude", {"operation": "join", "distance": high}), ("a Loft", None)):
                doc, part, first = _part((100, 100, 100), AWAY)
                body, middles, own_step = part.Name, [], True
                for run in (_as_before, lambda make: make()):
                    run(lambda: (own(options), doc.recompute()))
                    step = doc.getObject(body).Tip
                    own_step = own_step and step.TypeId == "PartDesign::FeaturePython" and step.isValid()
                    middles.append(step.Shape.Solids[0].CenterOfMass)
                wanted = first.Shape.CenterOfMass if what == "inside" else V(50, 50, 50)
                good = own_step and all((m - wanted).Length < 1e-6 for m in middles)
                _say("%s joined %s the part stays, before too" % (kind, what), good and not _noted(doc), middles)
                App.closeDocument(doc.Name)
    finally:
        extrude.own_feature_needed, loft.native_type = asks


def older_and_copied():
    """The component of an older design whose part had jumped, pasted as a new one: the copy stands as it does."""
    from fission180 import components, instances

    doc, body, _first = _part((30, 24, 14), AWAY, component="Whole")
    _as_before(lambda: (_extrude(-10, (0, 0), 100, 100.0)(body), doc.recompute(), _go_on(body)))
    doc = _reopened(doc)
    try:
        body = next(o for o in doc.Objects if o.TypeId == "PartDesign::Body" and o.Tip is not None and len(o.Group) > 2)
        was, names, noted = body.Shape.copy(), {o.Name for o in doc.Objects}, _noted(doc)
        copy = instances.paste_new(components.component_of(body))
        doc.recompute()
        new = next(b for b in components.bodies_in(doc, copy, True) if b.Name not in names)
        for time in ("pasted", "computed"):
            if time == "computed":
                _all_again(doc)
            off = _off(new.Tip.Shape, body.Tip.Shape), _off(body.Shape, was)
            good = new.isValid() and body.isValid() and len(new.Shape.Faces) == len(was.Faces)
            _say("an older part, pasted as a new one: %s, the copy stands as the first does" % time,
                 good and max(off) < 1e-5, off)  # fmt: skip
        _say("... and the timeline says so of both", len(noted) == 1 and len(_noted(doc)) == 2, _noted(doc))
    finally:
        App.closeDocument(doc.Name)


def older_and_edited():
    """The step of an older design made smaller, so that it cuts the part, and whole again."""
    doc, body, first = _part((30, 24, 14), AWAY)
    _as_before(lambda: (_extrude(-10, (0, 0), 100, 100.0)(body), doc.recompute()))
    name, sketch = body.Tip.Name, next(o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject").Name
    doc = _reopened(doc)
    try:
        step, drawn = doc.getObject(name), doc.getObject(sketch)
        was = step.Shape.copy()
        _draw_again(drawn, (0, 0), 55)
        _say("an older step that cuts the part now: nothing is said of it", _noted(doc) == [] and step.isValid())
        _draw_again(drawn, (0, 0), 100)
        _say("... and whole again: where it was, and said", _off(step.Shape, was) < 1e-5 and _noted(doc) == [name])
    finally:
        App.closeDocument(doc.Name)


def _draw_again(sketch, at, size):
    import Part

    sketch.deleteAllGeometry()
    x, y = at
    p = [V(x, y, 0), V(x + size, y, 0), V(x + size, y + size, 0), V(x, y + size, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4]), False)
    sketch.Document.recompute()


def edited():
    """Never taken for an older step: an Intersect of this program that keeps x 3 to 8 of a Box from 3 to 13, and is
    then made to keep all of it. (What is left stood nearer to the Box without its place than to the Box.)"""
    from fission180 import bodies

    at, corner = App.Placement(V(3, 0, 0), App.Rotation()), (-12, -5)
    doc, body, first = _part((10, 10, 10), at)

    def right(what, size):
        step, end = doc.getObject(name), min(13.0, corner[0] + size)
        box = step.Shape.BoundBox
        ok = step.isValid() and abs(box.XMin - 3) < 1e-6 and abs(box.XMax - end) < 1e-6
        ok = ok and abs(step.Shape.Volume - (end - 3) * 100) < 1e-6
        _say(what, ok and getattr(step, bodies.AT_ORIGIN, 0) == bodies.RIGHT, (box.XMin, box.XMax))

    doc.UndoMode = 1
    _extrude(-5, corner, 20, 30.0)(body)
    doc.recompute()
    name, drawn = body.Tip.Name, next(o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject").Name
    right("a new Intersect keeps a half", 20)
    for time in ("", ", saved and opened"):
        if time:
            doc = _reopened(doc)
            doc.UndoMode = 1
        doc.openTransaction("Edit")
        for size in (16, 18, 22, 24, 26, 40):
            _draw_again(doc.getObject(drawn), corner, size)
            right("its size typed, %d%s" % (size, time), size)
        doc.abortTransaction()
        doc.recompute()
        right("Cancel%s" % time, 20)
        doc.openTransaction("Edit")
        _draw_again(doc.getObject(drawn), corner, 40)
        doc.commitTransaction()
        right("OK%s" % time, 40)
        doc.undo()
        doc.recompute()
        right("Undo%s" % time, 20)
        doc.redo()
        doc.recompute()
        right("Redo%s" % time, 40)
        doc.undo()
        doc.recompute()
    doc = _reopened(doc)
    _draw_again(doc.getObject(drawn), corner, 40)
    right("opened a second time and edited", 40)
    App.closeDocument(doc.Name)


def older_and_right():
    """An Intersect of an older design that cut the part, and nothing jumped: its tool is made bigger now."""
    from fission180 import bodies

    doc, body, first = _part((30, 24, 14), AWAY)
    whole = first.Shape.copy()
    _as_before(lambda: (_extrude(-10, (0, 0), 55, 100.0)(body), doc.recompute()))
    name, sketch = body.Tip.Name, next(o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject").Name
    doc = _reopened(doc)
    try:
        step = doc.getObject(name)
        cut = step.Shape.Volume
        geometry = doc.getObject(sketch)
        import Part

        geometry.deleteAllGeometry()
        p = [V(0, 0, 0), V(100, 0, 0), V(100, 100, 0), V(0, 100, 0)]
        for i in range(4):
            geometry.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4]), False)
        doc.recompute()
        ok = cut < whole.Volume - 1.0 and _off(step.Shape, whole) < 1e-5 and step.isValid()
        _say("an older Intersect that was right, now round the whole part: it stays where it is", ok, cut)
        _say("(it is noted as right)", getattr(step, bodies.AT_ORIGIN, None) == bodies.RIGHT)
    finally:
        App.closeDocument(doc.Name)


def main(*only):
    before = (older, older_and_copied, older_and_edited, older_and_right)
    for case in (inside, over, over_an_extrude, on, joined) + before + (edited,):
        if only and case.__name__ not in only:
            continue
        try:
            case()
        except Exception as exc:
            import traceback

            _say(case.__name__, False, "did not get through: %s %s" % (exc, traceback.format_exc()))
    print("step place done %d %d" % (len(RESULTS), RESULTS.count(False)), flush=True)
