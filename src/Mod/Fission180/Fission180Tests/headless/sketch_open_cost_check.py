# SPDX-License-Identifier: LGPL-2.1-or-later
"""What Create Sketch reads and computes does not grow with everything else in the design, and
gives what it gave (sketch_ui.create_sketch, hole.earliest_faces, sketch_external.Place,
bodies.global_box), in real FreeCAD without a window; run by
Fission180Tests/unit/test_sketch_open_cost_freecad.py. Prints "sketch cost BAD <what>" for every
failed check and "sketch cost done <n>" at the end.

The made-up design: a plate with six posts added one after the other (its top face is there from
the first step on; its outline changes at the fourth, which sticks out over the side), 70 small
blocks beside it and a step that waits to be tried
again at every recompute."""

import math

import FreeCAD as App
import Part

V = App.Vector
_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("sketch cost %s %s %s" % ("ok" if ok else "BAD", what, detail), flush=True)


class Counted:
    """Counts the calls of a module's function while the block runs."""

    def __init__(self, module, name):
        self.module, self.name, self.n = module, name, 0

    def __enter__(self):
        self.real = getattr(self.module, self.name)

        def counted(*args, **kwargs):
            self.n += 1
            return self.real(*args, **kwargs)

        setattr(self.module, self.name, counted)
        return self

    def __exit__(self, *_error):
        setattr(self.module, self.name, self.real)


class Recomputes:
    """The recomputes of the whole design: those that reach a step nothing asked for."""

    def __init__(self):
        self.whole = 0

    def slotRecomputedObject(self, obj):
        if obj.Name == "Waits":
            self.whole += 1


class Waits:
    """A step like one in error: every recompute of the design tries it again."""

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        pass


def _design():
    doc = App.newDocument("sketch_open_cost_check")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Plate")
    first = body.newObject("PartDesign::AdditiveBox", "First")
    first.Length, first.Width, first.Height = 60, 40, 5
    doc.recompute()
    for i in range(6):
        post = body.newObject("PartDesign::FeaturePython", "Post%d" % i)
        Post(post, 5 + 8 * i, -2 if i == 3 else 4)
        doc.recompute()
    for i in range(70):
        other = doc.addObject("PartDesign::Body", "Small%d" % i)
        box = other.newObject("PartDesign::AdditiveBox", "SmallBox%d" % i)
        box.Length, box.Width, box.Height = 2, 2, 2
        other.Placement.Base = V(100 + 5 * i, 0, 0)
    doc.addObject("App::FeaturePython", "Waits")
    Waits(doc.Waits)
    doc.recompute()
    return doc, body


class Post:
    """A post on the plate; one with a negative `side` also widens the plate."""

    def __init__(self, obj, at, side):
        obj.addProperty("App::PropertyFloat", "At")
        obj.addProperty("App::PropertyFloat", "Side")
        obj.Proxy = self
        obj.At, obj.Side = at, side

    def execute(self, obj):
        shape = obj.BaseFeature.Shape.fuse(Part.makeBox(2, 2, 12, V(obj.At, 4, 0)))
        if obj.Side < 0:
            shape = shape.fuse(Part.makeBox(10, 5, 5, V(obj.At, obj.Side, 0)))
        obj.Shape = shape.removeSplitter()


def _top(step, point):
    for i, face in enumerate(step.Shape.Faces, start=1):
        if abs(face.CenterOfMass.z - 5) < 1e-6 and face.isInside(point, 1e-6, True):
            return "Face%d" % i
    raise RuntimeError("no top face on %s" % step.Name)


def _faces(body):
    from fission180 import flat_faces, hole

    point = V(30, 30, 5)
    name = _top(body.Tip, point)
    with Counted(hole, "base_face_at") as searched, Counted(flat_faces, "near_number") as looked:
        made, alike = hole.earliest_faces(body.Tip, name, point)
    _print(looked.n == 6, "both answers from one walk through the history", looked.n)
    _print(searched.n == 0, "no step's faces are all gone through", searched.n)
    near, flat_faces.near_number = flat_faces.near_number, lambda *_args: None
    try:
        _print(hole.earliest_faces(body.Tip, name, point) == (made, alike), "going through them all gives the same")
    finally:
        flat_faces.near_number = near
    _print(made[0].Name == "First", "the step that made the face", made[0].Name)
    _print(alike[0].Name == "Post3", "the earliest with this outline", alike[0].Name)
    _print(made[1] == _top(made[0], point), "its face there", made[1])
    _print(alike[1] == _top(alike[0], point), "its face with this outline", alike[1])
    _print(hole.earliest_face(body.Tip, name, point) == made, "asked alone: the same step")
    _print(
        hole.earliest_face(body.Tip, name, point, same_outline=True) == alike,
        "asked alone with the outline: the same step",
    )
    return name


class _Step:
    """A step of a body for hole.base_face_at: its shape."""

    def __init__(self, shape):
        self.Shape = shape


def _by_number():
    """The face looked for from the number it had is the one a search through all faces finds, or none is named."""
    from fission180 import flat_faces, hole

    plate = Part.makeBox(60, 40, 10)
    drilled = plate.cut(Part.makeCylinder(5, 20, V(15, 20, -5)))
    slotted = drilled.cut(Part.makeBox(4, 40, 3, V(40, 0, 7))).cut(Part.makeBox(60, 4, 3, V(0, 30, 0)))
    bossed = slotted.fuse(Part.makeBox(8, 8, 6, V(45, 5, 10)))
    split = plate.fuse(Part.makeBox(20, 40, 10, V(60, 0, 0)))  # (the top in two faces, side by side)
    up, high = V(0, 0, 1), 10.0
    points = {"the middle": V(28, 12, high), "5e-5 from an outer edge": V(28, 5e-5, high),
              "5e-5 from a hole's rim": V(20 + 5e-5, 20, high), "in the hole": V(15, 20, high),
              "2e-4 from the rim": V(20 + 2e-4, 20, high), "5e-5 above": V(28, 12, high + 5e-5),
              "in the slot": V(42, 12, high), "on the boss": V(48, 8, 16.0), "where two faces meet": V(60, 12, high),
              "next to that": V(60 - 5e-5, 12, high), "on the second": V(70, 12, high), "outside": V(28, 60, high)}
    named = wrong = 0
    for shape in (plate, drilled, slotted, bossed, split):
        for what, point in points.items():
            for normal in (up, V(0, 0, -1), V(1, 0, 0)):
                found = hole.base_face_at(_Step(shape), point, normal_hint=normal, loose=0.0)
                for number in range(1, len(shape.Faces) + 3):  # (any face's number, also ones it does not have)
                    near = flat_faces.near_number(shape, "Face%d" % number, point, normal)
                    named += near is not None
                    if near is not None and near != found:
                        wrong += 1
                        _print(False, "the face at %s from Face%d on" % (what, number), (near, found))
    _print(named > 100 and not wrong, "a face looked for from any number is the one a search finds", (named, wrong))

    def near(shape, what, number=1):
        return flat_faces.near_number(shape, "Face%d" % number, points[what], up)

    _print(all(near(s, "the middle", n) for s in (plate, drilled, slotted, bossed) for n in range(1, len(s.Faces) + 1)),
           "in the middle of a face it is found from every other's number")
    edges = [w for w in ("5e-5 from an outer edge", "5e-5 from a hole's rim", "in the hole", "5e-5 above")
             if near(drilled, w)] + [w for w in ("where two faces meet", "next to that") if near(split, w)]
    _print(not edges, "at an edge, a rim, or off the face it leaves the answer to the search", edges)
    _print(near(drilled, "2e-4 from the rim") is not None, "a little further in it answers")
    _print(near(slotted, "on the boss") is None and near(bossed, "on the boss") is not None, "a face not made yet")
    _print(flat_faces.near_number(plate, "", points["the middle"], up) is None, "what it cannot read: search")


def _boxes(doc, body):
    from fission180 import bodies, sketch_ui

    first = sketch_ui.design_box(body)
    with Counted(bodies, "global_shape") as copied:
        again = sketch_ui.design_box(body)
    _print(copied.n == 0, "no body's shape is copied for its box a second time", copied.n)
    _print(first == again, "the same box")
    _print(abs(first[1] - 447) < 1e-6, "it reaches the last block", first)
    doc.Small69.Placement.Base = V(500, 0, 0)
    doc.recompute()
    _print(abs(sketch_ui.design_box(body)[1] - 502) < 1e-6, "a moved body: its new box")
    doc.SmallBox69.Length = 20
    doc.recompute()
    _print(abs(sketch_ui.design_box(body)[1] - 520) < 1e-6, "a changed body: its new box")


def _create(doc, body, name):
    from fission180 import sketch_ui

    seen = Recomputes()
    App.addDocumentObserver(seen)
    try:
        doc.Waits.touch()
        keep = _KeepWaiting(doc)
        App.addDocumentObserver(keep)
        try:
            sketch = sketch_ui.create_sketch(body, (body.Tip, name))
        finally:
            App.removeDocumentObserver(keep)
    finally:
        App.removeDocumentObserver(seen)
    _print(seen.whole == 1, "one recompute of the whole design for a new sketch", seen.whole)
    support = sketch.AttachmentSupport[0][0].Name
    _print(support == "First", "the sketch hangs on the step that made the face", support)
    _print(sketch.isValid() and "Touched" not in sketch.State, "the sketch is computed")
    _print(abs(sketch.Placement.Base.z - 5) < 1e-6, "it lies on the top", sketch.Placement.Base)
    _print(len(sketch.ExternalGeo) > 6, "the face's edges are projected", len(sketch.ExternalGeo))
    left = [o.Name for o in doc.Objects if "Touched" in o.State and o.Name != "Waits"]
    _print(not left, "nothing is left to compute", left)
    return sketch


class _KeepWaiting:
    """Touches Waits again after every recompute, as FreeCAD does with a step that failed."""

    def __init__(self, doc):
        self.doc = doc

    def slotRecomputedDocument(self, doc):
        doc.Waits.touch()


def _place(doc, body, sketch):
    from fission180 import bodies, sketch_external, timeline_ops

    late = doc.addObject("PartDesign::Body", "Late")
    box = late.newObject("PartDesign::AdditiveBox", "LateBox")
    box.Length = box.Width = box.Height = 3
    doc.recompute()
    with Counted(timeline_ops, "snapshot") as read:
        place = sketch_external.Place(sketch)
    _print(read.n == 0, "the sketch's place without every step's state", read.n)
    items = timeline_ops.timeline(doc, deps=False).items
    _print(
        [(i.index, i.name, i.body) for i in place.items]
        == [(i.index, i.name, i.body) for i in items],
        "the same steps in the same order as the timeline's",
        len(items),
    )
    _print(place.after(box), "a later body's step is after the sketch")
    _print(not place.after(doc.First), "the plate is before it")
    for i in range(10):
        doc.getObject("Small%d" % i).Visibility = False
    with Counted(bodies, "consumers") as asked, Counted(bodies, "has_solid") as solids:
        sketch_external.rolled_away(sketch, skip=body, place=place)
    _print(asked.n <= 1, "what later steps use up is read once, not per hidden body", asked.n)
    _print(solids.n == 0, "no solid is counted for a body no hidden component is around", solids.n)
    # (the newest step from before the sketch says it. Every step of every body was asked, back to the first)
    with Counted(sketch_external.Place, "where") as steps:
        _body, step = sketch_external.design_step(sketch, body, place)
    solid = [o.Name for o in body.Group if o.isDerivedFrom("PartDesign::Feature")]
    _print(step is body.Tip and len(solid) > 1, "a new sketch: its body shows its last step", (step.Name, solid))
    _print(steps.n == 1, "which is the only one asked", steps.n)


class Computed:
    """The names of what is computed while the block runs."""

    def __enter__(self):
        self.names = []
        App.addDocumentObserver(self)
        return self

    def slotRecomputedObject(self, obj):
        self.names.append(obj.Name)

    def __exit__(self, *_error):
        App.removeDocumentObserver(self)


def _holders():
    """A new sketch, and an Undo in one, computes neither the body it is in nor what stands on that body."""
    from fission180 import sketch_ui, timeline_ops

    doc = App.newDocument("sketch_open_cost_holders")
    doc.UndoMode = 1
    part = doc.addObject("App::Part", "Part")
    body = part.newObject("PartDesign::Body", "Held")
    box = body.newObject("PartDesign::AdditiveBox", "HeldBox")
    follower = doc.addObject("App::FeaturePython", "Follower")
    follower.addProperty("App::PropertyLinkGlobal", "Of")
    Waits(follower)
    follower.Of = body
    doc.recompute()
    before = body.Shape.Volume
    with Computed() as made:
        sketch = sketch_ui.create_sketch(body, (box, "Face6"))
    _print(set(made.names) <= {sketch.Name}, "a new sketch: only itself is computed", made.names)
    _print(not [o.Name for o in doc.Objects if "Touched" in o.State], "and nothing waits")
    _print(body.Shape.Volume == before and body.Tip is box, "the body is as it was")

    projected = len(sketch.Shape.Edges)  # (the face's four)
    doc.openTransaction("Draw")
    for a, b in (((0, 0), (4, 0)), ((4, 0), (4, 3)), ((4, 3), (0, 0))):
        sketch.addGeometry(Part.LineSegment(V(*a, 0), V(*b, 0)), False)
    doc.commitTransaction()
    doc.recompute()
    drawn = len(sketch.Shape.Edges)
    doc.undo()
    with Computed() as made:
        alone = sketch_ui.compute_alone(sketch)
    _print(alone and set(made.names) == {sketch.Name}, "after an Undo in it: only the sketch", made.names)
    left = len(sketch.Shape.Edges)
    _print(drawn == projected + 3 and left == projected, "what was drawn is gone", (projected, drawn, left))
    _print(not [o.Name for o in doc.Objects if "Touched" in o.State], "nothing waits after it")

    doc.redo()
    doc.recompute()
    pad = body.newObject("PartDesign::Pad", "Raised")
    pad.Profile = sketch
    pad.Length = 2
    doc.recompute()
    sketch.touch()
    _print(not sketch_ui.compute_alone(sketch), "a sketch a step is made from: the design's recompute")
    _print("Touched" in sketch.State, "for which it waits")
    doc.recompute()

    # Undo in the open sketch: what is made from it waits for Finish Sketch, as after a line drawn
    doc.openTransaction("Draw")
    sketch.addGeometry(Part.Circle(V(2, 1, 0), V(0, 0, 1), 0.4), False)
    doc.commitTransaction()
    doc.undo()
    sketch.touch()
    later = []
    guard = timeline_ops.RecomputeGuard(lambda work, *_ms: later.append(work))  # (as in the program)
    App.addDocumentObserver(guard)
    try:
        with Computed() as made:
            alone = sketch_ui.compute_alone(sketch, rest_waits=True)
            while later:
                later.pop(0)()
        only = alone and set(made.names) == {sketch.Name}
        _print(only, "an Undo in a sketch with steps: only it", made.names)
        _print("Touched" in pad.State, "the step made from it waits")
        with Computed() as made:
            doc.recompute()
        _print("Raised" in made.names, "and is computed as the sketch closes", made.names)
        _print(len(later) == 1, "and the timeline settles the design then", len(later))
        while later:
            later.pop(0)()
    finally:
        App.removeDocumentObserver(guard)
    box.Length = 20
    with Computed() as made:
        sketch_ui.create_sketch(body, (box, "Face6"))
    _print({"HeldBox", "Held", "Follower"} <= set(made.names), "what waited is computed", made.names)
    _print(abs(body.Shape.BoundBox.XMax - 20) < 1e-6, "and the body follows it")
    App.closeDocument(doc.Name)


def _put_back():
    """Ctrl+Z back to how the sketch opened: nothing has to wait, unless anything else changed meanwhile."""
    from fission180 import sketch_put_back, sketch_ui

    doc = App.newDocument("sketch_open_cost_put_back")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Below")
    sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 5), False)
    pad = body.newObject("PartDesign::Pad", "Post")
    pad.Profile = sketch
    pad.Length = 10
    beside = doc.addObject("Part::Box", "Beside")
    doc.recompute()

    def drawn(times=1):
        for k in range(times):
            doc.openTransaction("Draw")
            sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 2 + k), False)
            doc.commitTransaction()

    def back():
        doc.undo()
        sketch.touch()
        sketch_ui.compute_alone(sketch, rest_waits=True)
        return sorted(o.Name for o in doc.Objects if "Touched" in o.State)

    def finished():
        with Computed() as made:
            doc.recompute()
        return set(made.names)

    def volume():
        return round(pad.Shape.Volume / math.pi, 6)

    sketch_put_back.watch(sketch)
    drawn(2)
    one = back()
    _print("Post" in one, "one of two shapes taken back: the step made from it waits", one)
    none = back()
    _print(not none, "both taken back: nothing waits", none)
    _print(not finished() and volume() == 250, "Finish Sketch computes nothing", volume())

    drawn()
    doc.undo()
    doc.redo()
    sketch.touch()
    sketch_ui.compute_alone(sketch, rest_waits=True)
    _print("Post" in finished() and volume() == 210, "put in again (Ctrl+Y): computed", volume())
    doc.undo()
    doc.recompute()

    sketch_put_back.watch(sketch)
    drawn()
    pad.Length = 12
    left = back()
    _print("Post" in left, "the step itself changed meanwhile: it waits", left)
    _print("Post" in finished() and volume() == 300, "and is computed", volume())

    sketch_put_back.watch(sketch)
    drawn()
    sketch.touch()
    doc.recompute()  # (the step has the ring now)
    left = back()
    _print("Post" in left, "it was computed meanwhile: it waits", left)
    _print("Post" in finished() and volume() == 300, "and has its disc again", volume())

    for what, change in (
        ("another object changed", lambda: setattr(beside, "Length", beside.Length.Value + 1)),
        ("an object made", lambda: doc.addObject("Part::Box", "New")),
        ("an object deleted", lambda: doc.removeObject("New")),
    ):
        doc.recompute()
        sketch_put_back.watch(sketch)
        drawn()
        doc.undo()
        change()
        sketch.touch()
        sketch_ui.compute_alone(sketch, rest_waits=True)
        _print("Touched" in pad.State, "%s meanwhile: no word about what waits" % what)
    doc.recompute()
    sketch.touch()
    sketch_put_back.watch(sketch)
    _print(not sketch_put_back._watched, "a sketch that waits itself is not watched")
    App.closeDocument(doc.Name)
    _print(not sketch_put_back._watched, "nor is anything of a design that closed")


class Fails:
    """A step in error: tried again by every recompute."""

    def __init__(self, obj, after):
        self.n = 0
        obj.addProperty("App::PropertyLink", "After")
        obj.After, obj.Proxy = after, self

    def execute(self, _obj):
        self.n += 1
        raise ValueError("this step fails on purpose")


def _same_areas():
    """Finish Sketch builds the steps whose areas changed, and what comes after those; not one made from an
    area something was drawn beside. With what everything computed gives, Undo and Redo included."""
    import base64
    import os
    import shutil
    import tempfile
    import zlib

    import Sketcher

    from fission180 import components, extrude, sketch_area_fill, sketch_put_back, undo_fast

    sketch_area_fill.install()  # (as in the program: areas are followed by what bounds them)
    undo_fast.install()
    doc = App.newDocument("sketch_open_cost_areas")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Base")
    sketch.MakeInternals = True

    def box(x, y, w, h):
        first = sketch.GeometryCount
        p = [V(x, y, 0), V(x + w, y, 0), V(x + w, y + h, 0), V(x, y + h, 0)]
        for i in range(4):
            sketch.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4]), False)
        joined = [Sketcher.Constraint("Coincident", first + i, 2, first + (i + 1) % 4, 1) for i in range(4)]
        level = [Sketcher.Constraint(("Horizontal", "Vertical")[i % 2], first + i) for i in range(4)]
        sketch.addConstraint(joined + level)
        return first

    def area(x, y):
        for i, face in enumerate(sketch.InternalShape.Faces, 1):
            if face.isInside(V(x, y, 0), 1e-6, True):
                return "InternalFace%d" % i
        raise ValueError("no area there")

    size = sketch.addConstraint(Sketcher.Constraint("DistanceX", box(0, 0, 30, 20), 1, 0, 2, 30))
    box(20, 5, 20, 8)
    sketch.addGeometry(Part.Circle(V(120, 0, 0), V(0, 0, 1), 3), False)
    far = sketch.addConstraint(Sketcher.Constraint("Radius", sketch.GeometryCount - 1, 3))
    sketch.renameConstraint(far, "Far")
    doc.recompute()
    first = body.newObject("PartDesign::Pad", "First")
    first.Profile, first.Length = (sketch, [area(5, 15)]), 4
    second = body.newObject("PartDesign::Pad", "Second")
    second.Profile, second.Length = (sketch, [area(35, 8)]), 7
    third = body.newObject("PartDesign::Pocket", "Third")
    third.Profile, third.Length, third.Reversed = (sketch, [area(25, 8)]), 2, True
    doc.recompute()
    top = max(range(len(third.Shape.Edges)), key=lambda i: third.Shape.Edges[i].BoundBox.ZMin)
    after = body.newObject("PartDesign::Chamfer", "After")
    after.Base, after.Size = (third, ["Edge%d" % (top + 1)]), 0.5
    # the first area in another body, as a New Body takes it, and an Extrude of Fission 180's own kind there
    beside = doc.addObject("PartDesign::Body", "Beside")
    copied = beside.newObject("PartDesign::SubShapeBinder", "Copied")
    copied.Support = [(sketch, tuple(first.Profile[1]))]
    doc.recompute()
    fifth = beside.newObject("PartDesign::Pad", "Fifth")
    fifth.Profile, fifth.Length = copied, 3
    doc.recompute()
    own = extrude.make(body, [(sketch, first.Profile[1][0])], {"distance": 3.0, "operation": "intersect"}, "Own")
    doc.recompute()
    # two more of the first area: as high as a value that reads a dimension of the sketch, and up to a face that
    # stands where that value says
    values = doc.addObject("App::VarSet", "Values")
    values.addProperty("App::PropertyFloat", "Far")
    values.setExpression("Far", "Base.Constraints.Far / 1 mm")
    wall = doc.addObject("Part::Box", "Wall")
    wall.Length = wall.Width = 200
    wall.setExpression("Placement.Base.z", "Values.Far * 4")
    sixth = body.newObject("PartDesign::Pad", "Sixth")
    sixth.Profile = (sketch, list(first.Profile[1]))
    sixth.setExpression("Length", "Values.Far * 3")
    doc.recompute()
    seventh = body.newObject("PartDesign::Pad", "Seventh")
    seventh.Profile, seventh.Type = (sketch, list(first.Profile[1])), "UpToFace"
    seventh.UpToFace = (wall, ["Face5"])
    doc.recompute()
    other = doc.addObject("Sketcher::SketchObject", "OnIt")  # (it has a line of the sketch projected)
    doc.recompute()
    other.addExternal("Base", "Edge1")
    doc.recompute()
    steps = (first, second, third, after, copied, fifth, own, sixth, seventh)
    _print(all(s.isValid() and not s.Shape.isNull() for s in steps), "the made-up design stands",
           [s.Name for s in steps if not s.isValid()])

    def shapes(of=steps):
        return [(len(s.Shape.Faces), len(s.Shape.Edges), s.Shape.Volume, s.Shape.Area, tuple(s.Shape.CenterOfGravity))
                for s in of]

    def close(a, b):
        flat = lambda one: [n for s in one for n in s[:4] + s[4]]
        return all(abs(x - y) <= 1e-9 * max(1.0, abs(x)) for x, y in zip(flat(a), flat(b)))

    def change(how):
        sketch_put_back.watch(sketch)
        doc.openTransaction("Draw")
        how()
        doc.commitTransaction()
        sketch.solve()
        sketch.touch()

    def finish():
        with Computed() as made:
            sketch_put_back.finish(sketch)
            doc.recompute()
        return set(made.names) - {"Body", "Base", "Beside"}

    def checked(what, how, built):
        """`how` changes the sketch: Finish Sketch computes `built`, and it is right; Undo, Redo and a
        change after them too."""
        before = shapes()
        change(how)
        names = finish()
        _print(names == set(built), "%s: computed" % what, sorted(names))
        _print(not [o.Name for o in doc.Objects if "Touched" in o.State], "%s: nothing waits" % what)
        now = shapes()

        def everything():
            for obj in (sketch,) + steps:
                obj.touch()
            doc.recompute()
            return shapes()

        depth = doc.UndoCount
        while doc.UndoNames and doc.UndoNames[0] != "Draw":
            doc.undo()
        doc.undo()
        undo_fast.settle_without_rebuild(doc) or doc.recompute()
        _print(close(shapes(), before), "%s: Undo" % what, (depth, doc.UndoCount))
        while doc.RedoCount:
            doc.redo()
        undo_fast.settle_without_rebuild(doc) or doc.recompute()
        after = shapes()
        _print(close(after, now), "%s: Redo" % what,
               [(s.Name, a[:4], b[:4]) for s, a, b in zip(steps, now, after) if not close([a], [b])])
        again = everything()
        _print(all(s.isValid() for s in steps) and close(again, now), "%s: as with all computed" % what,
               [(s.Name, s.isValid(), a[:4], b[:4]) for s, a, b in zip(steps, now, again) if not close([a], [b])])

    def saved_and_built_again(what):
        """Saved as it is, opened, and all of it computed: no error, and the same shapes."""
        here = tempfile.mkdtemp()
        doc.saveCopy(os.path.join(here, "copy.FCStd"))
        copy = App.openDocument(os.path.join(here, "copy.FCStd"))
        try:
            theirs = [copy.getObject(step.Name) for step in steps]
            for obj in copy.Objects:
                obj.touch()
            copy.recompute()
            wrong = [o.Name for o in copy.Objects if not o.isValid()]
            _print(not wrong and close(shapes(theirs), shapes()), "%s: saved, opened and all computed" % what, wrong)
        finally:
            App.closeDocument(copy.Name)
            shutil.rmtree(here)

    ever = ["OnIt", "Values", "Wall", "Sixth", "Seventh"]  # (what reads the sketch in any other way, and its users)
    every = ever + [step.Name for step in steps[:-2]]
    checked("a circle drawn beside",
            lambda: sketch.addGeometry(Part.Circle(V(80, 0, 0), V(0, 0, 1), 3), False), ever)
    checked("a rectangle beside the others", lambda: box(-60, -30, 6, 6), ever)

    def numbers():
        found = [first.Profile[1], second.Profile[1], third.Profile[1], copied.Support[0][1], own.Profiles[0][1]]
        return [int(sub.replace("InternalFace", "")) for (sub,) in found]

    was, many = numbers(), sketch.GeometryCount
    checked("a larger rectangle, which gives the areas other numbers", lambda: box(-160, -130, 90, 60), ever)
    _print(numbers() == [n + 1 for n in was], "the steps have the new numbers", (was, numbers()))
    saved_and_built_again("areas with new numbers")
    checked("it is deleted", lambda: sketch.delGeometries(list(range(many, many + 4))), ever)
    _print(numbers() == was, "the steps have the old numbers again", numbers())
    saved_and_built_again("areas with their old numbers")

    # what a sketch writes down for itself: what Partdown drew it from, what it stands on, projects and lost, and so on
    notes = {"Fission180" + name: '{"No": []}' for name in (
        "Picks", "PickedCurves", "SizedCurves", "LostSizes", "AutoProjected", "AutoProjectedAt", "AutoProjectedGone",
        "AutoProjectedOn", "Centerlines", "NamedDimensions", "SketchPatterns")}
    notes["Fission180PartdownSketch"] = base64.b64encode(zlib.compress(b"{}")).decode("ascii")  # (as Partdown packs it)

    def drawn_and_noted():
        sketch.addGeometry(Part.Circle(V(80, 20, 0), V(0, 0, 1), 3), False)
        for name, text in notes.items():
            setattr(sketch, name, text)

    for name in notes:
        if name not in sketch.PropertiesList:
            sketch.addProperty("App::PropertyString", name)
    checked("a circle, with all the sketch writes down for itself", drawn_and_noted, ever)
    for name in notes:
        setattr(sketch, name, "")
    doc.recompute()

    # a line drawn along another one, which goes a moment later (sketch_infer): FreeCAD goes on making the areas
    def twice(stays):
        for _i in range(2):
            sketch.addGeometry(Part.LineSegment(V(60, 60, 0), V(70, 60, 0)), False)
        if not stays:
            sketch.delGeometry(sketch.GeometryCount - 1)

    checked("a line drawn twice, one of them gone at once", lambda: twice(False), ever)
    _print(sketch.MakeInternals and not sketch_area_fill.own_areas(sketch), "FreeCAD makes the areas as before")
    # both stay: FreeCAD makes no areas, and Fission 180's have no names; the numbers of their edges stand for those
    draws = doc.UndoNames.count("Draw")
    checked("two lines over each other", lambda: twice(True), every)
    _print(sketch_area_fill.own_areas(sketch) and not sketch.InternalShape.ElementMapSize, "areas without names")

    def names():
        return [sorted(step.Shape.ElementMap.items()) for step in steps]

    had = names()
    checked("a circle beside areas without names",
            lambda: sketch.addGeometry(Part.Circle(V(80, -60, 0), V(0, 0, 1), 3), False), ever)
    _print(names() == had, "and all computed gives every face and edge the name it had")
    checked("a circle inside the first area, without names",
            lambda: sketch.addGeometry(Part.Circle(V(6, 5, 0), V(0, 0, 1), 1), False), every)
    while doc.UndoNames.count("Draw") > draws:
        doc.undo()
    doc.recompute()
    _print(sketch.MakeInternals and numbers() == was, "taken back: FreeCAD makes the areas again", numbers())
    sketch.Fission180PartdownSketch = "{}"  # (cannot be read)
    doc.recompute()
    checked("a line across the second area, with a note of Partdown's that is damaged",
            lambda: sketch.addGeometry(Part.LineSegment(V(38, 5, 0), V(38, 13, 0)), False), every)
    while doc.UndoNames[0] != "Draw":
        doc.undo()
    doc.undo(), doc.recompute()
    sketch.Fission180PartdownSketch = ""
    doc.recompute()
    away = doc.addObject("Part::Box", "Away")
    away.Placement.Base = V(100, 50, 0)
    doc.recompute()

    def from_another_part(x, kind=None):
        """A line drawn from the edge of another part: what is projected is copied into the body first."""
        copy = components.reference_binder(body, away, ["Edge%d" % (sketch.GeometryCount % 12 + 1)], before=sketch)
        copy.recompute()
        sketch.addExternal(copy.Name, "Edge1")
        sketch.addGeometry(Part.LineSegment(V(x, 50, 0), V(x + 5, 90, 0)), False)
        if kind:
            setattr(copy, components.ROLE_PROP, kind)

    checked("a line from another part's edge", lambda: from_another_part(100), ever + ["Reference"])
    checked("a helper of another kind made for it", lambda: from_another_part(110, "AnotherKind"),
            every + ["Reference001"])
    checked("a circle inside the first area",
            lambda: sketch.addGeometry(Part.Circle(V(6, 16, 0), V(0, 0, 1), 1), False),
            every)
    checked("a circle inside the second area only",
            lambda: sketch.addGeometry(Part.Circle(V(36, 9, 0), V(0, 0, 1), 1), False),
            ever + ["Second", "Third", "After", "Own"])
    high = sixth.Shape.Volume, seventh.Shape.Volume
    saved_and_built_again("an area changed beside one that did not")
    checked("a dimension that a value reads", lambda: sketch.setDatum(far, App.Units.Quantity("4 mm")), ever)
    _print(sixth.Length.Value == 12 and wall.Placement.Base.z == 16 and sixth.Shape.Volume > high[0]
           and seventh.Shape.Volume > high[1], "the steps that follow the value", (sixth.Length, wall.Placement.Base.z))
    checked("a dimension", lambda: sketch.setDatum(size, App.Units.Quantity("31 mm")),
            every)
    up = App.Placement(V(0, 0, 1), App.Rotation())
    checked("the sketch moved up", lambda: setattr(sketch, "Placement", up),
            every)
    # (FreeCAD leaves an area out here: Fission 180 makes them all, and those have no names to compare)
    checked("a line across the second area",
            lambda: sketch.addGeometry(Part.LineSegment(V(38, 5, 0), V(38, 13, 0)), False),
            every)

    wrong = doc.addObject("Part::FeaturePython", "Wrong")
    Fails(wrong, first)
    waits = doc.addObject("Part::Box", "Waits")
    while doc.UndoNames[0] != "Draw":
        doc.undo()
    doc.undo(), doc.recompute()  # (that line, whose areas have no names)
    waits.Length = 7
    tried = wrong.Proxy.n
    change(lambda: sketch.addGeometry(Part.Circle(V(150, 0, 0), V(0, 0, 1), 2), False))
    names = finish()
    _print("First" not in names and "Waits" in names and abs(waits.Shape.Volume - 700) < 1e-6,
           "a step that waited when the sketch opened is computed", sorted(names))
    _print(wrong.Proxy.n > tried, "a step in error behind one that is the same is tried again", wrong.Proxy.n - tried)

    from fission180 import sketch_same_areas as ssa

    class Table:  # (two entries of FreeCAD's string table: a corner's whole text, and the text all lines share)
        Hasher = property(lambda self: self)

        def getID(self, number):
            self.Data = {4: "g1v1;SKT", 11: "g;SKT"}[number]
            return self

    read = ssa.Areas.__new__(ssa.Areas)
    read.shape = Table()
    corners = [read._corner(name) for name in ("#4:1;:H9,V", "#4;:H9,V", "#b:4;:H9,V", "#4:2;:U;SKF;:H9:7,V")]
    _print(corners == ["#4;:H9,V", "#4;:H9,V", "#b:4;:H9,V", "#4:2;:U;SKF;:H9:7,V"], "a corner's name", corners)

    _print(ssa.areas(first, sketch) == tuple(first.Profile[1]), "an Extrude of areas", ssa.areas(first, sketch))
    _print(bool(ssa.areas(own, sketch) and ssa.areas(copied, sketch)), "and one of Fission 180's own, and a copy",
           (ssa.areas(own, sketch), ssa.areas(copied, sketch), own.Profiles, copied.Support))
    own.Thin = True
    _print(ssa.areas(own, sketch) is None, "but not a thin one")
    _print(ssa.areas(other, sketch) is None, "a projection does not count")
    # what is placed on points of the sketch, follows a line of it, or is not known: always built, even from an area
    others = [body.newObject("PartDesign::Hole", "Hole"), body.newObject("PartDesign::AdditivePipe", "Pipe"),
              body.newObject("PartDesign::AdditiveLoft", "Loft")]
    for one in others:
        one.Profile = (sketch, list(first.Profile[1]))
    for kind in ("Rib", "Web", "Sweep", "Hole"):
        one = body.newObject("PartDesign::FeaturePython", kind)
        one.addProperty("App::PropertyString", "Fission180Type")
        one.addProperty("App::PropertyLinkSubList", "Profiles")
        one.Fission180Type, one.Profiles = kind, [(sketch, tuple(first.Profile[1]))]
        others.append(one)
    known = [one.Name for one in others if ssa.areas(one, sketch) is not None]
    _print(not known, "a Hole, a pipe, a Loft, a Rib, a Web and a Sweep do not count", known)
    first.ReferenceAxis = (sketch, ["Edge1"])
    _print(ssa.areas(first, sketch) is None, "nor a step along a line of the sketch")
    first.ReferenceAxis = (sketch, ["N_Axis"])
    _print(ssa.areas(first, sketch) is not None, "the sketch's own axis is no line of it")
    first.setExpression("Length", "Base.Constraints[%d] / 5" % size)
    _print(ssa.areas(first, sketch) is None, "nor one with a formula of its dimension")
    first.setExpression("Length", None)
    first.Profile = sketch
    _print(ssa.areas(first, sketch) is None, "nor one that takes the whole sketch")
    App.closeDocument(doc.Name)


def _solver_rounds(away=0.0):
    """A line drawn beside an area has the solver touch the last digit of curves nobody changed: the step on the
    area stays as it is. As long as it is still what it was built from: many small differences do not add up. `away`:
    so far from the origin (mm) the sketch is drawn."""
    from fission180 import sketch_put_back, undo_fast

    where = "%g mm away: " % away
    undo_fast.install()
    doc = App.newDocument("sketch_open_cost_rounds")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Drawn")
    sketch.MakeInternals = True
    p = [V(away + x, away + y, 0) for x, y in ((0, 0), (30, 0), (30, 20), (0, 20))]
    sketch.addGeometry([Part.LineSegment(p[i], p[(i + 1) % 4]) for i in range(4)], False)
    sketch.addGeometry(Part.Circle(V(away + 15, away + 10, 0), V(0, 0, 1), 4), False)
    doc.recompute()
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = (sketch, ["InternalFace1"]), 5
    doc.recompute()

    def drawn(by):
        """A line far away, and the rectangle's upper side and the circle a trifle higher. True when the Pad was
        built."""
        sketch_put_back.watch(sketch)
        doc.openTransaction("Draw")
        curves = sketch.Geometry
        high = lambda q: V(q.x, q.y + (by if q.y > away + 9 else 0), 0)
        for line in curves[:4]:
            line.StartPoint, line.EndPoint = high(line.StartPoint), high(line.EndPoint)
        curves[4].Center = high(curves[4].Center)
        sketch.Geometry = curves
        beside = away + 5 * len(curves)
        sketch.addGeometry(Part.LineSegment(V(away + 80, beside, 0), V(away + 90, beside + 1, 0)), False)
        doc.commitTransaction()
        sketch.touch()
        with Computed() as made:
            sketch_put_back.finish(sketch)
            doc.recompute()
        return "Pad" in made.names

    drawn(0)  # (FreeCAD names all edges anew at the first line that bounds no area)
    digit = 1e-13 * max(away, 30)
    built = [drawn(digit) for _ in range(3)]
    _print(not any(built), where + "the solver rounds curves of the area: the step on it stays", (digit, built))
    _print([drawn(by) for by in (1e-6, 1e-8, -1e-7)] == [True] * 3, where + "a millionth of a millimetre is a change")
    built = [drawn(4e-10) for _ in range(6)]  # (told apart above 1e-9)
    _print(built == [False, False, True] * 2, where + "small differences do not add up", built)
    high = max(v.Point.y for v in pad.Shape.Vertexes)
    pad.touch()
    doc.recompute()
    apart = abs(high - max(v.Point.y for v in pad.Shape.Vertexes))
    _print(apart <= 1e-9, where + "and the step is where the area is", apart)
    App.closeDocument(doc.Name)


def _area_deleted():
    """An area is deleted and the number it had is another's now: the step made from it is not left alone, the
    steps of the other two are, with their new numbers."""
    from fission180 import sketch_area_fill, sketch_put_back

    sketch_area_fill.install()
    doc = App.newDocument("sketch_open_cost_deleted")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Three")
    sketch.MakeInternals = True
    for x, w, h in ((0, 30, 20), (40, 20, 15), (70, 10, 10)):
        p = [V(x, 0, 0), V(x + w, 0, 0), V(x + w, h, 0), V(x, h, 0)]
        sketch.addGeometry([Part.LineSegment(p[i], p[(i + 1) % 4]) for i in range(4)], False)
    doc.recompute()
    steps = []
    for number in (1, 2, 3):
        holder = doc.addObject("PartDesign::Body", "Of%d" % number)
        copy = holder.newObject("PartDesign::SubShapeBinder", "Area%d" % number)
        copy.Support = [(sketch, ("InternalFace%d" % number,))]
        doc.recompute()
        pad = holder.newObject("PartDesign::Pad", "Pad%d" % number)
        pad.Profile, pad.Length = copy, 5
        steps += [copy, pad]
    pads = [body.newObject("PartDesign::Pad", "Own%d" % number) for number in (1, 2, 3)]
    for number, pad in enumerate(pads, 1):
        pad.Profile, pad.Length = (sketch, ["InternalFace%d" % number]), 5
        doc.recompute()
    steps += pads

    def built():
        return [(s.isValid(), s.isValid() and (round(s.Shape.Area, 6), round(s.Shape.Volume, 6))) for s in steps]

    _print(all(ok for ok, _size in built()), "three areas, three steps of each kind", built())
    sketch_put_back.watch(sketch)
    doc.openTransaction("Delete")
    sketch.delGeometries([0, 1, 2, 3])
    doc.commitTransaction()
    sketch.touch()
    with Computed() as made:
        sketch_put_back.finish(sketch)
        doc.recompute()
    names, now = set(made.names), built()
    # (one that fails is not told of as computed: Own1 was right before, and says now that its area is gone)
    _print("Area1" in names and not pads[0].isValid(), "the steps of a deleted area are computed", sorted(names))
    _print(not {"Area2", "Pad2", "Area3", "Pad3"} & names, "those of the others are not", sorted(names))
    _print([o.Support[0][1] for o in steps[2:5:2]] == [("InternalFace1",), ("InternalFace2",)], "they have new numbers",
           [o.Support for o in steps[:5:2]])
    for obj in [sketch] + steps:
        obj.touch()
    doc.recompute()
    _print(built() == now, "an area deleted: as with all computed", [pair for pair in zip(now, built()) if pair[0] != pair[1]])
    App.closeDocument(doc.Name)


def _areas_of_a_file():
    """A design's file has its areas in 15 digits, or worked out by another computer. Computed again they are still
    the same, while the sketch's own curves are what they were; if not, they are not, however little they differ."""
    import os
    import random
    import tempfile

    from fission180 import sketch_same_areas as ssa, sketch_ui

    some = random.Random(4)
    doc = App.newDocument("sketch_open_cost_file")
    names, both = ["Drawn%d" % i for i in range(12)], ("InternalFace1", "InternalFace2")
    for i, name in enumerate(names):
        sketch = doc.addObject("Sketcher::SketchObject", name)
        sketch.MakeInternals = True
        x, y, w, h = some.uniform(-90, 90), some.uniform(-90, 90), some.uniform(1, 70), some.uniform(1, 70)
        p = [V(x, y, 0), V(x + w, y, 0), V(x + w, y + h, 0), V(x, y + h, 0)]
        sketch.Geometry = [Part.LineSegment(p[j], p[(j + 1) % 4]) for j in range(4)] + [
            Part.Circle(V(x + w / 2, y + h / 2, 0), V(0, 0, 1), min(w, h) / 3.3)
        ]
        if i % 2:
            sketch.Placement = App.Placement(V(some.uniform(-9, 9), 1.1, 2.2),
                                             App.Rotation(V(0.3, 1, 0.2), some.uniform(0, 90)))
    doc.recompute()
    path = os.path.join(tempfile.mkdtemp(), "areas.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    sketches = [doc.getObject(name) for name in names]

    def as_they_are():
        return [(ssa.Areas(sketch), sketch_ui._content(sketch, "Geometry")) for sketch in sketches]

    def computed():
        for sketch in sketches:
            sketch.touch()
        doc.recompute()
        return as_they_are()

    def like(before, now):
        return sum(ssa.same(a, both, b, both, ssa.curves_kept(c, d)) for (a, c), (b, d) in zip(before, now))

    read = as_they_are()
    first = computed()
    exact = sum(a.of(one) == b.of(one) for (a, _c), (b, _d) in zip(read, first) for one in both)
    _print(like(read, first) == 12 and exact < 24, "areas read from a file and computed again", (like(read, first), exact))
    for sketch in sketches:
        sketch.addGeometry(Part.LineSegment(V(200, 0, 0), V(210, 1, 0)), False)
    _print(like(read, computed()) == 12, "and with a line drawn elsewhere")
    for sketch in sketches:
        circle = sketch.Geometry[4]
        circle.Radius *= 1 + 1e-13
        sketch.Geometry = sketch.Geometry[:4] + [circle] + sketch.Geometry[5:]
    other = computed()
    _print(like(read, other) == 0 == like(first, other), "areas a little different", (like(read, other), like(first, other)))
    App.closeDocument(doc.Name)
    os.remove(path)
    os.rmdir(os.path.dirname(path))


def _areas_kept():
    """The areas Fission 180 looks for itself are looked for again only when a curve changed."""
    from fission180 import sketch_area_fill, sketch_regions

    sketch_area_fill.install()
    doc = App.newDocument("sketch_open_cost_kept")
    sketch = doc.addObject("Sketcher::SketchObject", "Drawn")
    sketch.MakeInternals = True
    lines = ((0, 0, 30, 0), (30, 0, 30, 20), (30, 20, 0, 20), (0, 20, 0, 0), (12, -5, 12, 25))  # (one across, too long)
    for a, b, c, d in lines:
        sketch.addGeometry(Part.LineSegment(V(a, b, 0), V(c, d, 0)), False)

    def computed(what, looked, areas):
        with Counted(sketch_regions, "regions") as calls:
            sketch.touch()
            doc.recompute()
        faces = sorted(round(f.Area, 6) for f in sketch.InternalShape.Faces)
        _print(calls.n == looked and faces == areas, "areas, %s" % what, (calls.n, faces))

    computed("the first time", 1, [240, 360])
    computed("again", 0, [240, 360])
    sketch_area_fill._take_over(sketch)  # (Fission 180 makes them all now)
    computed("its own", 0, [240, 360])
    loose = sketch.InternalShape
    loose.fixTolerance(0.01)
    sketch.InternalShape = loose
    computed("made looser by a step", 0, [240, 360])
    _print(sketch.InternalShape.getTolerance(1) < 1e-6, "they are exact again", sketch.InternalShape.getTolerance(1))
    sketch.toggleConstruction(4)
    computed("a line made construction", 1, [600])
    sketch.toggleConstruction(4)
    sketch.Geometry = sketch.Geometry[:4] + [Part.LineSegment(V(15, -5, 0), V(15, 25, 0))]
    computed("a line moved", 1, [300, 300])
    title = doc.Name
    App.closeDocument(title)
    _print(not [k for k in sketch_area_fill._FOUND if k[0] == title], "let go with their design")


def _kept_as_looked_for():
    """The areas kept for sketches of many sizes are those that looking for them gives; what cannot be read never
    costs a sketch its areas."""
    import Sketcher

    from fission180 import sketch_area_fill, sketch_regions, sketch_ui

    sketch_area_fill.install()
    doc = App.newDocument("sketch_open_cost_sizes")

    def looked_for(sketch):  # (as before they were kept)
        faces = sketch_regions.regions(sketch_regions.sketch_edges(sketch))
        return [(face, point) for face in faces for point in [sketch_regions.inner_point(face)] if point is not None]

    def areas(sketch):
        shape = sketch.InternalShape
        return [(f.Area, tuple(f.CenterOfGravity), len(f.Edges), f.Orientation) for f in shape.Faces]

    def drawn(n):
        """n rectangles, each with a circle in it and a line across both: FreeCAD makes no areas of these."""
        sketch = doc.addObject("Sketcher::SketchObject", "Drawn%d" % n)
        sketch.MakeInternals = True
        curves, joined = [], []
        for i in range(n):
            x, y, w, h = i % 10 * 40 + i / 7.0, i // 10 * 30, 30 - i / 9.0, 20
            p = [V(x, y, 0), V(x + w, y, 0), V(x + w, y + h, 0), V(x, y + h, 0)]
            joined += [Sketcher.Constraint("Coincident", 6 * i + j, 2, 6 * i + (j + 1) % 4, 1) for j in range(4)]
            curves += [Part.LineSegment(p[j], p[(j + 1) % 4]) for j in range(4)]
            curves.append(Part.LineSegment(V(x + 12, y - 2, 0), V(x + 13, y + h + 2, 0)))
            curves.append(Part.Circle(V(x + 13, y + 10, 0), V(0, 0, 1), 5))
        sketch.addGeometry(curves, False)
        sketch.addConstraint(joined)
        return sketch

    sizes, wrong = (1, 2, 3, 4, 6, 9, 13, 19, 27, 38, 50, 64), []
    for sketch in map(drawn, sizes):
        doc.recompute()
        sketch.touch(), doc.recompute()  # (from those that are kept)
        kept, enclosed = areas(sketch), sketch_area_fill._enclosed
        sketch_area_fill._enclosed = looked_for
        try:
            sketch.touch(), doc.recompute()
        finally:
            sketch_area_fill._enclosed = enclosed
        if areas(sketch) != kept or len(kept) != sketch.GeometryCount // 6 * 4:
            wrong.append((sketch.GeometryCount, len(kept), len(areas(sketch))))
    _print(not wrong, "areas kept as looked for, 6 to %d curves" % (6 * sizes[-1]), wrong)

    sketch, reads = doc.getObject("Drawn3"), sketch_ui._content

    def moved(x):
        """The first line across moved to `x`: are the areas those of the line there?"""
        curves = sketch.Geometry
        curves[4] = Part.LineSegment(V(x, -2, 0), V(x + 1, 22, 0))
        sketch.Geometry = curves
        doc.recompute()
        want = sorted(round(face.Area, 6) for face, _point in looked_for(sketch))
        return sorted(round(face.Area, 6) for face in sketch.InternalShape.Faces) == want and len(want) == 12

    def unreadable(_obj, _prop):
        raise ValueError("cannot be read")

    sketch_ui._content = unreadable
    try:
        _print(moved(10), "areas of a sketch that cannot be read", areas(sketch))
    finally:
        sketch_ui._content = reads
    sketch.addProperty("App::PropertyString", "Fission180PartdownSketch")
    sketch.Fission180PartdownSketch = "{}"
    _print(moved(14), "areas of a sketch with a Partdown note that cannot be read", areas(sketch))
    App.closeDocument(doc.Name)

def _looked_at(doc):
    """FreeCAD's solve as a sketch opens is no change of it; a moved curve is one."""
    from fission180 import sketch_ui

    body = doc.addObject("PartDesign::Body", "Round")
    sketch = body.newObject("Sketcher::SketchObject", "Rounds")
    sketch.addGeometry(Part.Circle(V(1, 2, 0), V(0, 0, 1), 5), False)
    sketch.addGeometry(Part.LineSegment(V(0, 0, 0), V(9, 0.3, 0)), False)
    doc.recompute()
    was = sketch_ui._computed_content(sketch)
    _print(was is not None, "a computed sketch is noted before it opens")
    sketch.Geometry = sketch.Geometry
    sketch.solve()
    _print("Touched" in sketch.State, "written again by the solve: FreeCAD counts it as changed")
    _print(sketch_ui._as_it_was(sketch, was), "it is as it was")
    _print("Touched" not in sketch.State, "so nothing is to be computed", sketch.State)
    sketch.Geometry = [Part.Circle(V(1, 2, 0), V(0, 0, 1), 5.0001)] + sketch.Geometry[1:]
    _print(not sketch_ui._as_it_was(sketch, was), "a curve a little larger is a change")
    _print("Touched" in sketch.State, "it is computed", sketch.State)
    _print(sketch_ui._computed_content(sketch) is None, "one that waits is not noted")
    text = b'<G><GeoExtensions count="1">\n  <A id="1"/></GeoExtensions><C X="%s" T="on"/></G>'
    drawn = b"""<G><GeoExtensions count="2">
      <GeoExtension type="SketcherGui::ViewProviderSketchGeometryExtension" visualLayerId="0"/>
  <A id="1"/></GeoExtensions><C X="%s" T="on"/></G>"""
    same = sketch_ui._same_but_noise
    _print(same(text % b"2.5", drawn % b"2.5000000000000004"), "how it is drawn, and rounding")
    _print(not same(text % b"2.5", text % b"2.500001"), "a number that changed")
    _print(not same(text % b"2.5", (text % b"2.5").replace(b"on", b"off")), "a word that changed")


def _names(doc):
    """The names of a sketch's dimensions, without those of every other sketch."""
    import Sketcher

    from fission180 import doc_epoch
    from fission180 import sketch_dimension_names as sdn

    doc_epoch.install()  # (as in the program: it tells what changed)
    sketches = [doc.addObject("Sketcher::SketchObject", "Named%d" % i) for i in range(3)]
    for sketch in sketches:
        sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 5), False)
        sketch.addConstraint(Sketcher.Constraint("Radius", 0, 5))
    whole = {s.Name: sdn.doc_names(doc)[s.Name] for s in sketches}
    _print([sdn.names(s) for s in sketches] == [whole[s.Name] for s in sketches], "before any is kept")
    for sketch in sketches:
        sdn.keep(sketch)
    whole = {s.Name: sdn.doc_names(doc)[s.Name] for s in sketches}
    _print(len({n for w in whole.values() for n in w.values()}) == 3, "each has its own", whole)
    with Counted(sdn, "_each_named") as every, Counted(sdn, "_design_top") as steps:
        again = {s.Name: sdn.names(s) for s in sketches}
        kept = [sdn.keep(s) for s in sketches]
    _print(every.n == 0 and steps.n == 0, "asked again: no other sketch is read", (every.n, steps.n))
    _print(again == whole and not any(kept), "the same names")
    one = sketches[1]
    one.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, 0, 3, 0.0))
    _print(sdn.names(one) == sdn.doc_names(doc)[one.Name], "a new dimension: the design's next number")
    _print(sdn.keep(one) and len(set(sdn.names(one).values())) == 2, "kept", sdn.names(one))
    sdn.doc_names(doc)
    one.addGeometry(Part.Circle(V(9, 0, 0), V(0, 0, 1), 2), False)
    one.addConstraint(Sketcher.Constraint("Radius", 1, 2))
    with Counted(sdn, "_stored") as reads:
        found = sdn.names(one)
        sdn.keep(one)
    _print(reads.n <= 12, "one more dimension: the other objects are not read again", reads.n)
    numbers = sorted(int(n[1:]) for w in sdn.doc_names(doc).values() for n in w.values())
    _print(len(set(numbers)) == len(numbers) and int(found[2][1:]) == numbers[-1], "the next number", found)
    other = sketches[2]
    setattr(other, sdn.PROP, {k: "d70" for k in getattr(other, sdn.PROP)})
    one.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, 1, 3, 9.0))
    _print(sdn.names(one)[3] == "d71", "after another sketch's number changed", sdn.names(one))


def main():
    doc, body = _design()
    name = _faces(body)
    _by_number()
    _boxes(doc, body)
    sketch = _create(doc, body, name)
    _place(doc, body, sketch)
    _looked_at(doc)
    _names(doc)
    _holders()
    _put_back()
    _same_areas()
    _solver_rounds()
    _solver_rounds(1000.0)
    _area_deleted()
    _areas_of_a_file()
    _areas_kept()
    _kept_as_looked_for()
    from fission180 import bodies

    title = doc.Name
    App.closeDocument(title)
    other = App.newDocument("sketch_open_cost_other")
    box = other.addObject("Part::Box", "Box")
    other.recompute()
    bodies.global_box(box)
    _print(not [k for k in bodies._BOXES if k[0] == title], "a closed design's boxes are let go")
    App.closeDocument(other.Name)
    print("sketch cost done %d" % _count[0], flush=True)
