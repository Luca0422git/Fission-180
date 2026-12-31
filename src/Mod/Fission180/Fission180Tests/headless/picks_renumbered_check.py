# SPDX-License-Identifier: LGPL-2.1-or-later
"""Later steps keep their faces and edges when an edit renumbers those of a step without
FreeCAD's element names (real FreeCAD, no window; run by
Fission180Tests/unit/test_picks_renumbered_freecad.py). Prints "picks check BAD <what>" for every
failed check and "picks check done <n>" at the end.

A modeled thread, a coil, a loft, a sweep, and a fillet built another way than by FreeCAD's one run,
hand on a shape without element names, so FreeCAD keeps a later step's "Edge12" by its number alone. A hole added to
the first sketch numbers the edges anew: "Edge12" was another edge by then, and the chamfer
went there without a word (found 2026-12-22 in the Tesla turbine's housing: its fillet came back
numbered another way and the chamfer behind it took the round wall for a flat side).
"""

import os

import FreeCAD as App
import Part
import Sketcher

_count = [0]
V = App.Vector


def _print(ok, what, detail=""):
    _count[0] += 1
    print("\npicks check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _edge(shape, *points):
    """The name of the straight edge between two points."""
    for i, e in enumerate(shape.Edges, 1):
        ends = [v.Point for v in e.Vertexes]
        if len(ends) == 2 and all(min((p - q).Length for q in ends) < 1e-5 for p in points):
            return "Edge%d" % i
    raise ValueError("no edge between %s" % (points,))


def _face(shape, normal, at):
    """The name of the flat face facing `normal` whose plane holds the point `at`."""
    for i, f in enumerate(shape.Faces, 1):
        if type(f.Surface).__name__ != "Plane" or (f.normalAt(0, 0) - normal).Length > 1e-6:
            continue
        if abs((f.CenterOfMass - at).dot(normal)) < 1e-6:
            return "Face%d" % i
    raise ValueError("no face facing %s at %s" % (normal, at))


def _middle(obj, name):
    e = obj.Shape.getElement(name)
    return e.CenterOfMass


class Nameless:
    """A step that hands its base on without element names, as those named above do (or, `named`,
    with them: a fillet does one or the other, by the way it could be built)."""

    named = False

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        if self.named:
            obj.Shape = obj.BaseFeature.Shape
            return
        shape = Part.Shape()
        shape.importBrepFromString(obj.BaseFeature.Shape.exportBrepToString())
        obj.Shape = shape

    def dumps(self):
        return None

    def loads(self, _state):
        return None


def _plate(doc):
    """A plate 45 x 30 x 10 from a sketch, handed on without element names."""
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    corners = [V(0, 0, 0), V(45, 0, 0), V(45, 30, 0), V(0, 30, 0)]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        sketch.addGeometry(Part.LineSegment(a, b), False)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 10
    doc.recompute()
    return body, sketch, _nameless(doc, body, pad, "Plain")


def _nameless(doc, body, base, name):
    step = body.newObject("PartDesign::FeaturePython", name)
    Nameless(step)
    step.BaseFeature = base
    body.Tip = step
    doc.recompute()
    return step


def _hole(sketch, x=10, y=15, r=4):
    sketch.addGeometry(Part.Circle(V(x, y, 0), V(0, 0, 1), r), False)


def _cut_corner(sketch):
    """The corner at the origin cut off: a new first edge of the outline."""
    points = [V(0, 5, 0), V(5, 0, 0), V(45, 0, 0), V(45, 30, 0), V(0, 30, 0)]
    sketch.Geometry = [Part.LineSegment(a, b) for a, b in zip(points, points[1:] + points[:1])]


def later_steps(what, edit, high=10.0):
    """A chamfer, a Press Pull of the top and a sketch on the top with an edge projected on
    it, each on a step without names; then `edit` of the first sketch or its extrude. Returns
    how many of the picks have another number afterwards."""
    from fission180 import presspull

    doc = App.newDocument("PicksRenumbered")
    try:
        body, sketch, plain = _plate(doc)
        _print(plain.Shape.ElementMapSize == 0, "%s: the step has no element names" % what)
        chamfer = body.newObject("PartDesign::Chamfer", "Chamfer")
        chamfer.Base = (plain, [_edge(plain.Shape, V(0, 30, 10), V(45, 30, 10))])
        chamfer.Size = 2
        doc.recompute()
        bare = _nameless(doc, body, chamfer, "Bare")
        up = V(0, 0, 1)
        pull = presspull.make(body, bare, [_face(bare.Shape, up, V(0, 0, 10))], 3.0)
        doc.recompute()
        last = _nameless(doc, body, pull, "Last")
        top = body.newObject("Sketcher::SketchObject", "Top")
        top.AttachmentSupport = (last, [_face(last.Shape, up, V(0, 0, 13))])
        top.MapMode = "FlatFace"
        doc.recompute()
        top.addExternal(last.Name, _edge(last.Shape, V(45, 0, 13), V(45, 25, 13)))
        top.addExternal(last.Name, _edge(last.Shape, V(0, 25, 13), V(45, 25, 13)))
        # (a circle kept 6 from the first projected edge and 8 from the second)
        top.addGeometry(Part.Circle(V(30, 12, 0), V(0, 0, 1), 2), False)
        top.addConstraint(Sketcher.Constraint("Distance", 0, 3, -3, 6.0))
        top.addConstraint(Sketcher.Constraint("Distance", 0, 3, -4, 8.0))
        doc.recompute()
        ok = all("Invalid" not in o.State for o in doc.Objects)
        _print(ok, "%s: the design is built" % what)

        def picks():
            return [
                chamfer.Base[1][0],
                pull.Faces[1][0],
                top.AttachmentSupport[0][1][0],
                [x for _o, subs in top.ExternalGeometry for x in subs],
            ]

        before = picks()
        edit(doc, sketch, doc.getObject("Pad"))
        doc.recompute()
        after = picks()
        broken = [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
        _print(not broken, "%s: no step breaks" % what, broken)
        at = _middle(plain, after[0])
        _print(
            (at - V(22.5, 30, high)).Length < 1e-6,
            "%s: the chamfer stays on its edge" % what, (before[0], after[0], at),
        )
        at = _middle(bare, after[1])
        _print(abs(at.z - high) < 1e-6, "%s: the Press Pull stays on its face" % what,
               (before[1], after[1], at))
        at = _middle(last, after[2])
        _print(abs(at.z - high - 3) < 1e-6, "%s: the sketch stays on its face" % what,
               (before[2], after[2], at))
        def places(wanted, points):
            """Every wanted x or y holds for one of the points, and none is left over."""
            on = [abs(p.x - 45) < 1e-6 and 0 <= p.y <= 25 for p in points]
            on2 = [abs(p.y - 25) < 1e-6 and 0 <= p.x <= 45 for p in points]
            return len(points) == wanted and any(on) and any(on2) and all(
                (a or b) and abs(p.z - high - 3) < 1e-6 for a, b, p in zip(on, on2, points)
            )

        at = [_middle(last, x.lstrip("?")) for x in after[3]]
        _print(places(2, at), "%s: its projected edges are the same" % what, (before[3], after[3], at))
        geo = top.ExternalGeo[2:]
        ends = [top.Placement.multVec(p) for g in geo for p in (g.StartPoint, g.EndPoint)]
        _print(places(4, ends), "%s: and drawn where those edges are" % what, ends)
        at = top.Placement.multVec(top.Geometry[0].Center)
        _print(
            (at - V(39, 17, high + 3)).Length < 1e-6,
            "%s: the circle keeps its distances to them" % what, (at, [str(c) for c in top.Constraints]),
        )
        return sum(a != b for a, b in zip(before, after))
    finally:
        App.closeDocument(doc.Name)


def switched_off(what, before, after):
    """A chamfer and a fillet, each on a step without names; `before`, a corner cut off the
    first sketch, `after` (a step switched off and on again, the marker rolled back and to the
    end)."""
    doc = App.newDocument("PicksRenumbered")
    try:
        body, sketch, plain = _plate(doc)
        chamfer = body.newObject("PartDesign::Chamfer", "Chamfer")
        chamfer.Base = (plain, [_edge(plain.Shape, V(0, 30, 10), V(45, 30, 10))])
        chamfer.Size = 2
        doc.recompute()
        bare = _nameless(doc, body, chamfer, "Bare")
        fillet = body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (bare, [_edge(bare.Shape, V(45, 0, 0), V(45, 0, 10))])
        fillet.Radius = 3
        doc.recompute()
        before(doc)
        _cut_corner(sketch)
        doc.recompute()
        after(doc)
        broken = [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
        _print(not broken, "%s: no step breaks" % what, broken)
        at = _middle(plain, chamfer.Base[1][0].lstrip("?"))
        _print(
            (at - V(22.5, 30, 10)).Length < 1e-6,
            "%s: the chamfer stays on its edge" % what, (chamfer.Base[1], at),
        )
        at = _middle(bare, fillet.Base[1][0].lstrip("?"))
        _print(
            (at - V(45, 0, 5)).Length < 1e-6,
            "%s: the fillet stays on its edge" % what, (fillet.Base[1], at),
        )
    finally:
        App.closeDocument(doc.Name)


def other_bodies(what, edit, high=10.0, remembered=True):
    """A Pad of another body from the top face of a chamfered plate (through a binder, as an
    Extrude of a face makes it), and a reference to that face from another component; then
    `edit`. The face is the one the step without names renumbers and the chamfer names after
    it. `remembered`: False for a design made before the helpers were watched."""
    from fission180 import components, picks

    doc = App.newDocument("PicksRenumbered")
    try:
        body, sketch, plain = _plate(doc)
        chamfer = body.newObject("PartDesign::Chamfer", "Chamfer")
        chamfer.Base = (plain, [_edge(plain.Shape, V(0, 30, 10), V(45, 30, 10))])
        chamfer.Size = 2
        doc.recompute()
        top = _face(chamfer.Shape, V(0, 0, 1), V(0, 0, 10))
        other = doc.addObject("PartDesign::Body", "Other")
        binder = other.newObject("PartDesign::SubShapeBinder", "Binder")
        binder.Support = [(chamfer, (top,))]
        pad = other.newObject("PartDesign::Pad", "OtherPad")
        pad.Profile = binder
        pad.Length = 4
        ref = components.reference_binder(other, chamfer, [top], pad)
        doc.recompute()
        ok = all("Invalid" not in o.State for o in doc.Objects)
        _print(ok and len(binder.Shape.Faces) == 1, "%s: the bodies are built" % what)
        if not remembered:
            for helper in (binder, ref):
                helper.removeProperty(picks.PICKS)
        edit(doc, sketch, doc.getObject("Pad"))
        doc.recompute()
        broken = [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
        _print(not broken, "%s: no step breaks" % what, broken)
        for helper, called in ((binder, "the extruded face"), (ref, "the reference")):
            faces = helper.Shape.Faces
            _print(
                len(faces) == 1
                and abs(faces[0].CenterOfMass.z - high) < 1e-6
                and faces[0].Area > 1000,
                "%s: %s is the same one" % (what, called),
                [(round(f.Area, 3), f.CenterOfMass) for f in faces],
            )
        box = pad.Shape.BoundBox
        _print(
            abs(box.ZMin - high) < 1e-6 and abs(box.ZMax - high - 4) < 1e-6,
            "%s: the other body stands on it" % what, box,
        )
        # the whole part instead of its face, on purpose: that stays
        binder.Support = [(chamfer, ("",))]
        pad.Length = 5
        doc.recompute()
        plain.touch()
        doc.recompute()
        subs = [x for _o, names in binder.Support for x in names]
        _print(subs in ([], [""]), "%s: linked to the whole part on purpose, it stays so" % what, subs)
    finally:
        App.closeDocument(doc.Name)


def thread_end():
    """A rod with a modeled thread and a chamfer on its free end, then made shorter: the crest at the end starts at
    another angle by then, and it is still the edge the chamfer is on (a bolt, 2026-12-23: the chamfer was lost)."""
    from fission180.ai import headless

    host = headless.HeadlessHost()

    def call(tool, **args):
        answer = headless.call(tool, args, host)
        _print(not answer["is_error"], "thread end: %s" % tool, answer["text"][:400])
        return answer["text"]

    call("new_design", name="ThreadEnd")
    doc = App.ActiveDocument
    try:
        call("set_parameter", name="Shank", value=45)
        call("set_parameter", name="Cut", expression="Shank / 2")
        call("create_sketch", plane="XZ", geometry=[{"polyline": [
            [0, 0], [4.25, 0], [4.25, 5], [2.5, 5], [2.5, "Shank + 5"], [0, "Shank + 5"]]}])
        call("revolve", profile=doc.Objects[-1].Name if "Sketcher" in doc.Objects[-1].TypeId else "Sketch1",
             axis="sketch_v", name="Bolt")
        call("thread", faces={"type": "cylinder", "radius": 2.5, "count": 1}, modeled=True, full_length=False,
             length="Cut", from_end=True)
        top = {"type": "circle", "at": {"axis": "z", "value": "max"}, "count": 1}
        call("fillet_sets", kind="chamfer", sets=[{"edges": top, "distance": 0.6}])
        step = [o for b in doc.Objects if b.TypeId == "PartDesign::Body" for o in b.Group][-1]
        for shank in (25, 38, 45):
            text = call("set_parameter", name="Shank", value=shank)
            at = [step.BaseFeature.Shape.getElement(sub).BoundBox for sub in step.Picks[1] if not sub.startswith("?")]
            _print(step.isValid() and "now fail" not in text and len(at) == 1
                   and abs(at[0].ZMin - shank - 5) < 1e-6 and abs(at[0].ZMax - shank - 5) < 1e-6,
                   "thread end: the chamfer stays on the free end (%s mm)" % shank, (step.State, at, text[:300]))
            cut = step.BaseFeature.Shape.Volume - step.Shape.Volume
            _print(cut > 0.5, "thread end: and takes something off (%s mm)" % shank, cut)
    finally:
        App.closeDocument(doc.Name)


class Block:
    """A first step that draws its solid itself, as a coil or a written step does: no element names, and nobody can
    say what made its faces."""

    def __init__(self, obj):
        obj.addProperty("App::PropertyVectorList", "Corners")
        obj.Proxy = self

    def execute(self, obj):
        points = list(obj.Corners)
        obj.Shape = Part.Face(Part.makePolygon(points + points[:1])).extrude(V(0, 0, 10))

    def dumps(self):
        return None

    def loads(self, _state):
        return None


def in_pieces(what, compute, radius=3.0, first_radius=None):
    """A block that numbers its edges anew, a pocket and a boss on it, and on the boss's step, which has element names
    (made from those numbers), a chamfer, a fillet and another body's reference. `compute(doc)` after a corner was
    cut: each stays where it was. `radius`: that of the fillet from then on (one that fails must remember its edge
    by the name it has now, or the next edit finds nothing); `first_radius`: it was in error before, with that one.
    Returns how many of the picks have another number."""
    import json

    from fission180 import picks

    doc = App.newDocument("PicksRenumbered")
    doc.UndoMode = 1
    try:
        body = doc.addObject("PartDesign::Body", "Body")

        def step(kind, **values):
            obj = body.newObject("PartDesign::" + kind, kind)
            for prop, value in values.items():
                setattr(obj, prop, value)
            doc.recompute()
            return obj

        def circle(x):
            sketch = body.newObject("Sketcher::SketchObject", "Circle")
            _hole(sketch, x=x)
            return sketch

        block = body.newObject("PartDesign::FeaturePython", "Block")
        Block(block)
        block.Corners = [V(0, 0, 0), V(45, 0, 0), V(45, 30, 0), V(0, 30, 0)]
        body.Tip = block
        doc.recompute()
        step("Pocket", Profile=circle(20), Length=5, Reversed=True)
        boss = step("Pad", Profile=circle(33), Length=15)
        chamfer = step("Chamfer", Base=(boss, [_edge(boss.Shape, V(0, 30, 10), V(45, 30, 10))]), Size=2)
        fillet = step("Fillet", Base=(chamfer, [_edge(chamfer.Shape, V(45, 0, 0), V(45, 0, 10))]), Radius=3)
        binder = doc.addObject("PartDesign::Body", "Other").newObject("PartDesign::SubShapeBinder", "Binder")
        binder.Support = [(boss, (_face(boss.Shape, V(1, 0, 0), V(45, 0, 0)),))]
        side = _face(body.Shape, V(-1, 0, 0), V(0, 0, 0))
        whole = binder.getParentGeoFeatureGroup().newObject("PartDesign::SubShapeBinder", "Whole")
        whole.Support = [(body, (side,))]
        sketch = binder.getParentGeoFeatureGroup().newObject("Sketcher::SketchObject", "OnBody")
        sketch.AttachmentSupport, sketch.MapMode = (body, [side]), "FlatFace"
        doc.recompute()
        _print(all(o.isValid() for o in doc.Objects), "%s: the design is built" % what)
        named = [picks._numbering(o.Shape)[0] for o in (block, boss, chamfer)]
        _print(named == [False, True, True], "%s: only the later steps have element names" % what, named)

        def names():
            on_body = whole.Support[0][1][0], sketch.AttachmentSupport[0][1][0]
            return [chamfer.Base[1][0], fillet.Base[1][0], binder.Support[0][1][0], *on_body]

        if first_radius is not None:
            fillet.Radius = first_radius
            doc.recompute()
            _print("Invalid" in fillet.State, "%s: the fillet is in error" % what, fillet.State)
        before = names()
        block.Corners = [V(0, 5, 0), V(5, 0, 0), V(45, 0, 0), V(45, 30, 0), V(0, 30, 0)]
        fillet.Radius = radius
        doc = compute(doc) or doc  # (it may be the one read from its file again)
        block, boss, chamfer, fillet, binder = map(doc.getObject, ("Block", "Pad", "Chamfer", "Fillet", "Binder"))
        body, whole, sketch = map(doc.getObject, ("Body", "Whole", "OnBody"))
        after = names()
        broken = [o.Name for o in doc.Objects if "Invalid" in o.State]
        _print(broken == ([] if radius < 10 else ["Fillet"]), "%s: what breaks" % what, broken)
        wide = block.Corners[-1].y
        for on, name, place, which in ((boss, after[0], V(22.5, wide, 10), "the chamfer"),
                                       (chamfer, after[1], V(45, 0, 5), "the fillet"),
                                       (boss, after[2], V(45, wide / 2, 5), "the reference")):  # fmt: skip
            at = _middle(on, name.lstrip("?"))
            _print((at - place).Length < 1e-6, "%s: %s stays where it was" % (what, which), (before, after, at))
        for name, which in ((after[3], "the reference on the body"), (after[4], "the sketch on the body")):
            face = body.Shape.getElement(name) if name and not name.startswith("?") else None
            left = face is not None and face.normalAt(0, 0).isEqual(V(-1, 0, 0), 1e-6)
            _print(left and abs(face.CenterOfMass.x) < 1e-6, "%s: %s stays" % (what, which), (before, after))
        for obj, name in zip((chamfer, fillet, binder, whole, sketch), after):
            noted = [row[1] for rows in json.loads(getattr(obj, picks.PICKS)).values() for row in rows]
            _print(noted == [name], "%s: %s remembers its pick by its name of now" % (what, obj.Name), (noted, name))
        return sum(a != b for a, b in zip(before, after))
    finally:
        App.closeDocument(doc.Name)


def in_one_go(doc):
    doc.recompute()


def _roll_to(doc, name):
    """A person drags the history marker to the step `name`."""
    from fission180 import timeline_ops as ops

    timeline = ops.timeline(doc, deps=False)
    tips, note = ops.core.marker_for_slot(timeline, timeline.find(name).index + 1)
    ops.roll(doc, tips, before=note)
    _print(doc.getObject("Body").Tip.Name == name, "the marker is back", doc.getObject("Body").Tip.Name)


def in_a_dialog(step, *typed, cancelled=(), within=False, there=False):
    """...while the dialog of `step` is open: its previews leave the later steps alone, and OK computes them. `typed`:
    the outlines typed before the last one; `cancelled`: those typed in a dialog before, which was cancelled; `within`:
    an undo step of its own is given up while the dialog stays open; `there`: the marker stands at that step already."""

    def opened(doc, outlines):
        from fission180 import edit_rollback, preview

        edit_rollback.request(doc.getObject(step))
        preview.dialog_opened(doc)
        doc.openTransaction("Edit")
        edit_rollback.take(doc)
        preview.hold(doc)
        for outline in outlines:
            doc.getObject("Block").Corners = outline
            preview.recompute(doc)
        _print(preview.held_back(doc), "the later steps wait for OK", [(o.Name, o.State) for o in doc.Objects])

    def compute(doc):
        from fission180 import in_pieces as pieces
        from fission180 import picks, preview, timeline_ops

        last = doc.getObject("Block").Corners
        doc.getObject("Block").Corners = OUTLINES["whole"]
        doc.recompute()
        if cancelled:
            opened(doc, [OUTLINES[name] for name in cancelled])
            preview.end_transaction(doc, abort=True)
            _nothing_noted("after Cancel")
        if there:
            _roll_to(doc, step)
        opened(doc, [OUTLINES[name] for name in typed] + [last])
        if within:
            picks._keeper["observer"].slotAbortTransaction(doc)
        preview.recompute_changed(doc)
        preview.end_transaction(doc)
        timeline_ops.settle(doc)  # (a timer does it in the program)
        if there:
            timeline_ops.roll_to_end(doc)
        _print(not pieces.waiting(doc), "OK computes them", pieces.waiting(doc))
        _nothing_noted("after OK")

    return compute


def then_settled(doc):
    """...as any change in the program: what stands behind a step in error is computed right after the others."""
    from fission180 import timeline_ops

    timeline_ops.recompute(doc)
    _nothing_noted("when it is settled")


def marker_dragged(change=True):
    """The history marker is dragged back, the change is made there (`change`) and the marker goes to the end."""

    def compute(doc):
        from fission180 import timeline_ops as ops

        block = doc.getObject("Block")
        last = block.Corners
        block.Corners = OUTLINES["whole"]
        ops.recompute(doc)
        if not change:
            block.Corners = last
            ops.recompute(doc)
        _roll_to(doc, "Pocket" if change else "Block")
        if change:
            block.Corners = last
            ops.recompute(doc)
        ops.roll_to_end(doc)

    return compute


OUTLINES = {
    "whole": [V(0, 0, 0), V(45, 0, 0), V(45, 30, 0), V(0, 30, 0)],
    "one corner": [V(0, 8, 0), V(8, 0, 0), V(45, 0, 0), V(45, 30, 0), V(0, 30, 0)],
    "two corners": [V(0, 5, 0), V(5, 0, 0), V(40, 0, 0), V(45, 5, 0), V(45, 30, 0), V(0, 30, 0)],
}


NOTCHED = [V(0, 5, 0), V(5, 0, 0), V(12, 0, 0), V(13, 2, 0), V(15, 2, 0), V(16, 0, 0)]


def one_step_each(doc):
    """What a long call of the AI does so that Stop works: doc.recompute() in pieces, here one step in each."""
    from fission180 import picks, timeline_ops

    order, count = [], 0

    def visit(obj):
        if obj.Name not in order:
            for other in obj.OutList:
                visit(other)
            order.append(obj.Name)

    for obj in doc.Objects:
        visit(obj)
    with picks.one_recompute(doc):
        for obj in map(doc.getObject, order):
            if "Touched" in obj.State:
                with picks.one_recompute(doc):  # (one in another: the outer one counts)
                    doc.recompute([obj])
                count += 1
        doc.recompute()
    _print(count > 4, "it was computed in pieces", count)
    timeline_ops.settle(doc)  # (what stands behind a step in error, as after every recompute in the program)
    _nothing_noted("after the last piece")


def given_up(computed):
    """A preview in turns (rest_in_turns.py): after so many steps the next value comes, one of another step."""

    def compute(doc):
        from fission180 import in_pieces as pieces
        from fission180 import picks, timeline_ops

        with picks.one_recompute(doc):
            for _piece in zip(range(computed + 1), pieces.steps(doc, pieces.waiting(doc), first=1, piece_s=1e-9)):
                pass
        _print(pieces.waiting(doc), "it is given up before its end")
        doc.getObject("Pad").Length = 14
        doc.recompute()
        timeline_ops.settle(doc)
        _nothing_noted("when the next one is computed")

    return compute


def _nothing_noted(when):
    from fission180 import picks

    keeper = picks._keeper["observer"]
    left = [keeper._numbered, keeper._renamed, keeper._before, keeper._were_lost, keeper._pending, keeper._whole]
    left += [keeper._stopped.waiting, picks._ONE, keeper._since, keeper._aside, keeper._going_back]
    _print(not any(left), "nothing noted is left %s" % when, left)


def stopped(then, after="Pocket", whole=False):
    """A person stops it (in_pieces.py) when the step `after` is computed: from the pocket on no step without element
    names waits, which would tell the ones on it by itself. then(doc) does what he does next. All that waited is
    computed at the end, in the design `then` returns if it does. `whole`: it was already, by `then`."""

    def compute(doc):
        from fission180 import in_pieces as pieces
        from fission180 import picks, timeline_ops

        _stop_after(doc, after)
        doc = then(doc) or doc
        _print("Fillet" in pieces.waiting(doc) or whole, "the later steps still wait", pieces.waiting(doc))
        doc.recompute()
        holds = sorted(picks._keeper["observer"]._stopped.waiting)
        _print(not holds and not pieces.waiting(doc), "the Stop is over with that, before anything is mended", holds)
        timeline_ops.settle(doc)
        _nothing_noted("when all is built")
        return doc

    return compute


def broken_off(step, told=False):
    """Esc in FreeCAD's progress bar, "Abort the operation?", Yes: the recompute ends after `step`, no step is in error,
    the others wait, and nobody asked for a Stop. (Without a window: only that step is asked for, which leaves the
    same.) `told`: what waits is built by timeline_ops.settle, which comes next in the window."""

    def compute(doc):
        from fission180 import in_pieces as pieces
        from fission180 import picks, timeline_ops

        doc.recompute([doc.getObject(step)])
        left = pieces.waiting(doc)
        _print(step not in left and "Fillet" in left and not pieces.stopped(doc), "broken off after %s" % step, left)
        if not told:
            doc.recompute()
        timeline_ops.settle(doc)
        doc.recompute()
        holds = sorted(picks._keeper["observer"]._stopped.waiting)
        _print(not holds and not pieces.waiting(doc), "it is over once all is built", holds)
        timeline_ops.settle(doc)
        _nothing_noted("when all is built")

    return compute


def _stop_after(doc, step, waits="Fillet"):
    from fission180 import in_pieces as pieces
    from fission180 import in_pieces_ui, picks

    kept = pieces.FIRST, pieces.PIECE_S
    pieces.FIRST, pieces.PIECE_S = 1, 0.0
    try:
        names = pieces.waiting(doc)
        with pieces.run(), picks.one_recompute(doc):
            gone = pieces.ahead(doc, names, lambda done, _total: done <= names.index(step))
            pieces.stop(doc)
    finally:
        pieces.FIRST, pieces.PIECE_S = kept
    in_pieces_ui._after_stop(doc, False)  # (as in the window: it watches for Undo from then on)
    left = pieces.waiting(doc)
    _print(gone is False and pieces.stopped(doc) and step not in left and waits in left, "stopped", left)


def _block_again(doc):
    """The block a little wider: as many faces and edges as a moment ago, not as many as the steps know of."""
    doc.getObject("Block").Corners = [V(0, 5, 0), V(5, 0, 0), V(45, 0, 0), V(45, 33, 0), V(0, 33, 0)]


def _nothing(_doc):
    pass


def _saved_and_opened(doc):
    """...another day."""
    import os
    import tempfile

    path = os.path.join(tempfile.mkdtemp(), "PicksRenumbered.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    return App.openDocument(path)


def _built_and_saved(doc):
    """What is in a file from then on is not that a step waits."""
    from fission180 import picks

    doc = _saved_and_opened(doc)
    key = picks._keeper["observer"]._stopped.KEY
    _print(key in doc.Meta, "what the waiting steps need is in the file", dict(doc.Meta))
    doc.recompute()
    doc.save()
    _print(key not in doc.Meta, "it goes with the first save after they are built", dict(doc.Meta))
    return doc


class Closed(Exception):
    pass


def _closed(_doc):
    raise Closed  # (in_pieces() closes the design)


def _preview_given_up(doc):
    """A dialog whose preview built all, and Cancel."""
    doc.openTransaction("Longer")
    doc.getObject("Pad").Length = 18
    doc.recompute()
    doc.abortTransaction()


def _built_and_undone(doc):
    """The next change builds all, and is taken back: the steps wait once more, on a block they do not know."""
    doc.openTransaction("Longer")
    doc.getObject("Pad").Length = 18
    doc.recompute()
    doc.commitTransaction()
    doc.undo()


def _stopped_with_notches(doc, before=None):
    """The next change of the block is stopped too, an undo step of its own. `before(doc)`: tried first in it, up to
    the chamfer: FreeCAD gave the picks on that other names, the right ones."""
    doc.openTransaction("Block")
    if before is not None:
        before(doc)
        _stop_after(doc, "Chamfer")
    doc.getObject("Block").Corners = [*NOTCHED, V(45, 0, 0), V(45, 38, 0), V(0, 38, 0)]
    _stop_after(doc, "Pocket")
    doc.commitTransaction()


def _pocket_through(doc):
    doc.getObject("Pocket").Length = 10


def _pocket_over_the_side(doc):
    doc.getObject("Pocket").Profile[0].Geometry = [Part.Circle(V(20, 1, 0), V(0, 0, 1), 4)]


def _stopped_twice_built_and_undone(doc):
    """What the second one had left waits once more."""
    _stopped_with_notches(doc)
    _built_and_undone(doc)


def _stopped_again(first, before=None):
    """The next change of the block is stopped too, and taken back; as in the window, what waits then is built after
    an Undo (which keeps what the Undo put back). And the change is done again: the steps wait on a block they do not
    know. `first`: this change is the first one that is stopped, those before it were built. `before`: see above."""

    def built(doc):
        from fission180 import timeline_ops, undo_fast

        if not undo_fast.settle_without_rebuild(doc):
            timeline_ops.recompute_kept(doc)

    def then(doc):
        if first:
            doc.recompute()
        _stopped_with_notches(doc, before)
        doc.undo()
        built(doc)
        doc.redo()
        faces = len(doc.getObject("Block").Shape.Faces)
        _print(faces == 11, "redone", faces)
        built(doc)

    return then


def _a_move_refused(doc):
    """A step is dragged, and the last look at the design finds one that fails there (the pocket, which had been
    computed before the Stop): the move is taken back, and what waited waits again."""
    from fission180 import in_pieces as pieces
    from fission180 import timeline_ops

    waited, rescue, refused = pieces.waiting(doc), timeline_ops._rescue_blends, []

    def fails(doc, _new):
        doc.getObject("Pocket").Length = 0
        timeline_ops.recompute(doc)
        refused.append(doc.getObject("Pocket").isValid())

    timeline_ops._rescue_blends = fails
    try:
        slot = next(item.index for item in timeline_ops.timeline(doc).items if item.name == "Chamfer")
        timeline_ops.move(doc, "Fillet", slot)
    except timeline_ops.TimelineError as exc:
        refused.append(str(exc))
    finally:
        timeline_ops._rescue_blends = rescue
    _print(len(refused) == 2 and not refused[0], "the move is refused, the pocket fails", refused)
    _print(doc.getObject("Pocket").isValid(), "... and is right again after it", "")
    _print(pieces.stopped(doc) and pieces.waiting(doc) == waited, "... what waited waits", pieces.waiting(doc))


def off_and_on(step):
    """The step is suppressed while the block changes twice, and comes back. (FreeCAD followed its edge by name after
    the first, nothing noted that, and after the second it was another one.)"""

    def compute(doc):
        from fission180 import timeline_ops

        doc.recompute()
        timeline_ops.suppress(doc, step)
        for corners in ([V(0, 0, 0), V(45, 0, 0), V(45, 38, 0), V(0, 38, 0)],
                        [*NOTCHED, V(45, 0, 0), V(45, 36, 0), V(0, 36, 0)]):  # fmt: skip
            doc.getObject("Block").Corners = corners
            timeline_ops.recompute(doc)
        timeline_ops.unsuppress(doc, step)

    return compute


def _off_while_it_waits(step):
    """The step is suppressed before it was computed on the block of now, the block changes again, and it comes back."""

    def then(doc):
        from fission180 import timeline_ops

        timeline_ops.suppress(doc, step)
        doc.getObject("Block").Corners = [*NOTCHED, V(45, 0, 0), V(45, 36, 0), V(0, 36, 0)]
        timeline_ops.recompute(doc)
        timeline_ops.unsuppress(doc, step)

    return then


def _all_undone(doc):
    """...and what comes after it is another change, of a design that was built."""
    _built_and_undone(doc)
    doc.redo()
    _print(not doc.getObject("Pad").Shape.isNull() and doc.getObject("Pad").Length.Value == 18, "redone", "")


def red_behind_a_stop(gone):
    """The marker is back at a cut in the block, a chamfer after it is in error for good, and a fillet stands on that. The block
    changes and is stopped when all that is left to compute is in another body; then the marker goes to the end. The
    chamfer is not tried again then, it only gets the shape before it: the fillet finds its edge on that, or not
    (`gone`: its corner is cut off), and never takes the one that has its number now."""
    from fission180 import in_pieces, in_pieces_ui, timeline_ops

    doc = App.newDocument("RedBehindAStop")
    doc.UndoMode = 1
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        block = body.newObject("PartDesign::FeaturePython", "Block")
        Block(block)
        block.Corners = [V(0, 5, 0), V(5, 0, 0), V(60, 0, 0), V(60, 30, 0), V(0, 30, 0)]
        body.Tip = block
        doc.recompute()
        # (it has element names, made from the numbers of the block: they do not tell that these are others now)
        cut = body.newObject("PartDesign::SubtractiveBox", "Cut")
        cut.Length, cut.Width, cut.Height, cut.Placement.Base = 4, 4, 20, V(30, 15, -5)
        doc.recompute()
        for kind, name, size, corner in (
            ("Chamfer", "Chamfer", "Size", V(0, 30, 5)),
            ("Fillet", "Fillet", "Radius", V(60, 0, 5)),
        ):
            before = body.Tip
            number = next(n for n, e in enumerate(before.Shape.Edges, 1) if (e.CenterOfMass - corner).Length < 1e-6)
            step = body.newObject("PartDesign::" + kind, name)
            step.Base = (before, ["Edge%d" % number])
            setattr(step, size, 2)
            body.Tip = step
            doc.recompute()
        other = doc.addObject("PartDesign::Body", "Other")
        outside = other.newObject("PartDesign::SubShapeBinder", "Outside")
        outside.Support = [(cut, ("Face1",))]
        doc.recompute()
        timeline_ops.remember_references(doc)
        chamfer, fillet = doc.getObject("Chamfer"), doc.getObject("Fillet")
        chamfer.Size = 45
        timeline_ops.recompute(doc)
        _print("Invalid" in chamfer.State and fillet.isValid(), "the chamfer is in error, the fillet is not", "")
        in_pieces_ui.operate(doc, "Marker", lambda: timeline_ops.roll(doc, {"Body": "Cut"}, "Back"))
        number = fillet.Base[1][0]
        doc.openTransaction("Block")
        start = [V(0, 5, 0), V(5, 0, 0), V(55, 0, 0), V(60, 5, 0)] if gone else [*NOTCHED, V(60, 0, 0)]
        block.Corners = [*start, V(60, 30, 0), V(0, 30, 0)]
        _stop_after(doc, "Chamfer", waits="Outside")
        doc.commitTransaction()
        in_pieces_ui.operate(doc, "Marker", lambda: timeline_ops.roll_to_end(doc))
        timeline_ops.settle(doc)
        _print(not in_pieces.stopped(doc) and "Invalid" in chamfer.State, "all is computed, the chamfer is in error", "")
        picked = fillet.Base[1][0]
        if gone:
            _print(picked.startswith("?") and not fillet.isValid(), "its corner is gone, it says so", (number, picked))
        else:
            at = fillet.Base[0].Shape.getElement(picked).CenterOfMass if picked[:1] != "?" else None
            right = at is not None and (at - V(60, 0, 5)).Length < 1e-6 and fillet.isValid()
            _print(right and picked != number, "it is on its corner, which has another number", (number, picked, at))
    finally:
        App.closeDocument(doc.Name)


def rim(what, kind, way, delete=False, one_arc=False, nameless=False):
    """The round edge of a hole is picked; the hole moves over the side of its block, or only until it touches it
    (the step cannot be built then), where the edge is two arcs, and away from there again. `way`: its middles.
    `delete`: a step before it is deleted while it is in two. `one_arc`: only one of the two arcs is picked.
    `nameless`: the block draws itself (Block) and has no element names: Fission alone follows the edge."""
    from fission180 import timeline_ops

    doc = App.newDocument("Rim")
    doc.UndoMode = 1
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        corners = [V(0, 0, 0), V(60, 0, 0), V(60, 30, 0), V(0, 30, 0)]
        if nameless:
            block = body.newObject("PartDesign::FeaturePython", "Block")
            Block(block)
            block.Corners = corners
            body.Tip = block
        else:
            outline = body.newObject("Sketcher::SketchObject", "Outline")
            block = body.newObject("PartDesign::Pad", "Block")
            outline.Geometry = [Part.LineSegment(a, b) for a, b in zip(corners, corners[1:] + corners[:1])]
            block.Profile, block.Length = outline, 10
        doc.recompute()
        middle = body.newObject("Sketcher::SketchObject", "Middle")
        middle.Geometry = [Part.Circle(V(way[0], 9, 0), V(0, 0, 1), 3)]
        hole = body.newObject("PartDesign::Pocket", "Hole")
        hole.Profile, hole.Type, hole.Midplane = middle, "ThroughAll", True
        doc.recompute()
        corner = body.newObject("PartDesign::Chamfer", "Corner")
        corner.Base, corner.Size = (hole, [_edge(hole.Shape, V(0, 30, 0), V(0, 30, 10))]), 2
        doc.recompute()

        def round_edges():
            shape = step.Base[0].Shape
            return ["Edge%d" % i for i, e in enumerate(shape.Edges, 1)
                    if type(e.Curve).__name__ == "Circle" and abs(e.CenterOfMass.z) < 1e-6
                    and (e.Curve.Center - V(middle.Geometry[0].Center.x, 9, 0)).Length < 1e-6]  # fmt: skip

        step = body.newObject(kind, "Rim")
        step.Base = (corner, ["Edge1"])
        step.Base = (corner, round_edges()[: 1 if one_arc else None])
        setattr(step, "Size" if kind.endswith("Chamfer") else "Radius", 0.5)
        body.Tip = step
        timeline_ops.recompute(doc)
        timeline_ops.remember_references(doc)
        most = 0
        for x in way[1:]:
            doc.openTransaction("Move the hole")
            try:
                middle.moveGeometry(0, 3, V(x, 9, 0), False)
            except AttributeError:
                middle.movePoint(0, 3, V(x, 9, 0), False)
            timeline_ops.recompute(doc)
            doc.commitTransaction()
            timeline_ops.settle(doc)
            most = max(most, len(round_edges()))
            if delete and x == way[1]:
                timeline_ops.delete(doc, ["Corner"])
        red, now = "Invalid" in step.State, sorted(step.Base[1])
        if one_arc:
            _print(red, "%s: a step on one of two arcs does not take the whole edge" % what, (now, round_edges()))
            return
        _print(most == 2, "%s: the edge was in two meanwhile" % what, most)
        _print(not red, "%s: the step is built" % what, step.getStatusString())
        _print(now == round_edges() and len(now) == 1, "%s: on the whole edge" % what, (now, round_edges()))
    finally:
        App.closeDocument(doc.Name)


def cut_while_off(what, kind, off, one_piece=False, size=0.5, nameless=False):
    """The rim of a hole is picked, and a slot is drawn across the hole while the steps `off` are switched off: once
    they are on again the step is on all the pieces, as if they had been on, and on the whole rim when the slot is gone.
    `one_piece`: the slot was there before and only one piece is picked: it stays that one. `size`: the step can be
    built on none of the pieces."""
    from fission180 import timeline_ops

    def rect(x, wide):
        p = [V(x, 5, 0), V(x + wide, 5, 0), V(x + wide, 25, 0), V(x, 25, 0)]
        return [Part.LineSegment(a, b) for a, b in zip(p, p[1:] + p[:1])]

    doc = App.newDocument("CutWhileOff")
    doc.UndoMode = 1
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        corners = [V(0, 0, 0), V(60, 0, 0), V(60, 30, 0), V(0, 30, 0)]
        if nameless:
            block = body.newObject("PartDesign::FeaturePython", "Block")
            Block(block)
            block.Corners = corners
            body.Tip = block
        else:
            outline = body.newObject("Sketcher::SketchObject", "Outline")
            outline.Geometry = [Part.LineSegment(a, b) for a, b in zip(corners, corners[1:] + corners[:1])]
            block = body.newObject("PartDesign::Pad", "Block")
            block.Profile, block.Length = outline, 10
        doc.recompute()
        middle = body.newObject("Sketcher::SketchObject", "Middle")
        middle.Geometry = [Part.Circle(V(20, 15, 0), V(0, 0, 1), 5)]
        hole = body.newObject("PartDesign::Pocket", "Hole")
        hole.Profile, hole.Type, hole.Midplane = middle, "ThroughAll", True
        doc.recompute()
        line = body.newObject("Sketcher::SketchObject", "Line")
        line.Geometry = rect(19 if one_piece else 40, 2)
        slot = body.newObject("PartDesign::Pocket", "Slot")
        slot.Profile, slot.Length, slot.Reversed = line, 3, True
        doc.recompute()

        def rim_now():
            shape = step.Base[0].Shape
            return ["Edge%d" % i for i, e in enumerate(shape.Edges, 1)
                    if type(e.Curve).__name__ == "Circle" and abs(e.CenterOfMass.z) < 1e-6]  # fmt: skip

        step = body.newObject(kind, "Rim")
        step.Base = (slot, ["Edge1"])
        step.Base = (slot, rim_now()[:1])
        setattr(step, "Size" if kind.endswith("Chamfer") else "Radius", 0.5)
        body.Tip = step
        timeline_ops.recompute(doc)
        timeline_ops.remember_references(doc)
        picked = step.Base[0].Shape.getElement(step.Base[1][0]).CenterOfMass

        def slot_to(x):
            doc.openTransaction("Move the slot")
            line.Geometry = rect(x, 2)
            timeline_ops.recompute(doc)
            doc.commitTransaction()
            timeline_ops.settle(doc)

        for name in off:
            timeline_ops.suppress(doc, [name])
        setattr(step, "Size" if kind.endswith("Chamfer") else "Radius", size)
        if not one_piece:
            slot_to(19)
        for name in reversed(off):
            timeline_ops.unsuppress(doc, [name])
        timeline_ops.settle(doc)
        now, there = sorted(step.Base[1]), rim_now()
        if one_piece:
            at = step.Base[0].Shape.getElement(now[0].lstrip("?")).CenterOfMass
            _print(len(now) == 1 and (at - picked).Length < 1e-6, "%s: on the piece that was picked" % what, (now, at))
            return
        _print(len(there) == 3 and now == sorted(there), "%s: on every piece" % what, (now, there))
        _print(("Invalid" in step.State) == (size > 1), "%s: built, or not" % what, step.State)
        slot_to(40)
        now, there = list(step.Base[1]), rim_now()
        _print(len(there) == 1 and now == there, "%s: on the whole rim again" % what, (now, there))
    finally:
        App.closeDocument(doc.Name)


def face_cut(what, kind, off=(), then="cut"):
    """A shell or a draft of a face of a boss, FreeCAD's step or Fission 180's `own`. `then`: "cut": a slot is cut
    across the boss while the steps `off` are switched off, the step has both halves of the face, and the whole face when the
    slot has gone; "one": the slot was there and one half is picked: it stays that one; "gone": the boss is made so low
    that the face is gone: never another face (its number is one, there are more); "one gone": of two faces picked."""
    from fission180 import drafting, shelling, some_picks, timeline_ops

    def rect(x0, y0, x1, y1):
        p = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
        return [Part.LineSegment(a, b) for a, b in zip(p, p[1:] + p[:1])]

    across, aside = rect(28, -1, 32, 31), rect(53, 10, 57, 20)
    doc = App.newDocument("FaceCut")
    doc.UndoMode = 1
    try:
        body = doc.addObject("PartDesign::Body", "Body")

        def cut_or_add(type_id, name, lines, length, z=0):
            sketch = body.newObject("Sketcher::SketchObject", name + "Lines")
            sketch.Geometry, sketch.Placement.Base = lines, V(0, 0, z)
            step = body.newObject("PartDesign::" + type_id, name)
            step.Profile, step.Length = sketch, length
            doc.recompute()
            return step, sketch

        cut_or_add("Pad", "Block", rect(0, 0, 60, 30), 10)
        boss, _lines = cut_or_add("Pad", "Boss", rect(10, 5, 50, 25), 20)
        cut_or_add("Pad", "Knobs", rect(2, 2, 6, 6) + rect(2, 10, 6, 14) + rect(2, 18, 6, 22), 14)
        slot, line = cut_or_add("Pocket", "Slot", across if then == "one" else aside, 14, z=20)
        draft = "draft" in kind

        def on(y=5):
            shape = slot.Shape
            return ["Face%d" % i for i, f in enumerate(shape.Faces, 1)
                    if (abs(f.CenterOfMass.y - y) < 1e-6 and f.BoundBox.YLength < 1e-6 if draft
                        else abs(f.CenterOfMass.z - 20) < 1e-6)]  # fmt: skip

        first = on()[:1] + (on(25) if then == "one gone" else [])
        own = kind.startswith("own")
        if draft:
            plane = next(o for o in body.Origin.OriginFeatures if o.Role == "XY_Plane")
            options = dict(drafting.default_options(), angle=3.0)
            step = drafting.make(body, slot, (plane, ""), first, options, own=own)
        else:
            both = {"inside": 0.5, "outside": 0.5, "direction": "both"}
            step = shelling.make(body, slot, first, both if own else {"inside": 1.0})
        timeline_ops.recompute(doc)
        timeline_ops.remember_references(doc)
        prop = "Faces" if own else "Base"
        _print(step.isValid() and prop in step.PropertiesList, "%s: built" % what, step.getStatusString())
        picked = slot.Shape.getElement(first[0]).CenterOfMass
        whole = body.Shape.Volume

        def edit(change):
            doc.openTransaction("Edit")
            change()
            timeline_ops.recompute(doc)
            doc.commitTransaction()
            timeline_ops.settle(doc)

        names = {"step": step.Name}
        for name in off:
            timeline_ops.suppress(doc, [names.get(name, name)])
        if then == "cut":
            edit(lambda: setattr(line, "Geometry", across))
        elif then == "gone":
            edit(lambda: setattr(boss, "Length", 5))
        elif then == "one gone":
            edit(lambda: setattr(line, "Geometry", rect(9, -1, 51, 15)))
        for name in reversed(off):
            timeline_ops.unsuppress(doc, [names.get(name, name)])
        timeline_ops.settle(doc)
        now, there = sorted(getattr(step, prop)[1]), sorted(on())
        if then == "cut":
            _print(len(there) == 2 and now == there and step.isValid(), "%s: on both halves" % what, (now, there))
            edit(lambda: setattr(line, "Geometry", aside))
            now, there = list(getattr(step, prop)[1]), on()
            again = abs(body.Shape.Volume - whole) < 1e-6 * whole
            _print(len(there) == 1 and now == there and again, "%s: on the whole face again" % what, (now, there))
        elif then == "one":
            at = slot.Shape.getElement(now[0]).CenterOfMass
            _print(len(now) == 1 and (at - picked).Length < 1e-6, "%s: on the half that was picked" % what, (now, at))
        elif then == "gone":
            number = int(now[0].lstrip("?Face"))
            lost = now[0].startswith("?") and number <= len(slot.Shape.Faces)
            _print(lost, "%s: lost, another face has its number" % what, now)
            _print("Invalid" in step.State, "%s: it says so" % what, (step.State, step.getStatusString()))
            _print(abs(step.Shape.Volume - slot.Shape.Volume) < 1e-6, "%s: no other face" % what, step.Shape.Volume)
        else:
            at = slot.Shape.getElement(now[0].lstrip("?")).CenterOfMass
            _print(len(now) == 1 and abs(at.y - 25) < 1e-6, "%s: it goes on with the other" % what, (now, at))
            warned = getattr(step, some_picks.WARNING, "")
            _print("1 of its 2 faces is no longer there" in warned, "%s: and says so" % what, warned)
            edit(lambda: setattr(line, "Geometry", aside))
            now, there = sorted(getattr(step, prop)[1]), sorted(on() + on(25))
            _print(now == there and not getattr(step, some_picks.WARNING), "%s: both again" % what, (now, there))
    finally:
        App.closeDocument(doc.Name)


def drawn_anew(what, kind, new, how):
    """The rectangle under a boss drawn anew (`new`), of which a draft of Fission 180's own has the front, a shell the
    top. FreeCAD loses the name. `how`: "live": the face is found again when it is the one of the new curves, else the
    step says that it is gone. In a design of before 0.1.0-beta.7.2 the step went on by the number alone: "file": it is
    opened and an earlier step changed; "own": only the step itself is computed again; "unnoted": as "file", of a step
    whose faces were never noted. What came out right stays, another face is said to be gone."""
    import tempfile

    from fission180 import drafting, picks, shelling, timeline_ops

    def lines(*p):
        p = [V(x, y, 0) for x, y in p]
        return [Part.LineSegment(a, b) for a, b in zip(p, p[1:] + p[:1])]

    def rect(x0, y0, x1, y1):
        return lines((x0, y0), (x1, y0), (x1, y1), (x0, y1))

    drawn = {
        "larger": rect(9, 4, 51, 26),
        "two": rect(30, 4, 50, 20) + rect(9, 6, 20, 14),  # (the second has the number, the first is nearer)
        "another": lines((20, 26), (20, 18), (12, 18), (12, 12), (24, 12), (24, 26)),  # (the front is its fourth)
    }[new]
    doc = App.newDocument("Anew")
    doc.UndoMode = 1
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        for name, shape, length in (("Block", rect(0, 0, 60, 30), 10), ("Boss", rect(10, 5, 50, 25), 20)):
            sketch = body.newObject("Sketcher::SketchObject", name + "Lines")
            sketch.Geometry = shape
            boss = body.newObject("PartDesign::Pad", name)
            boss.Profile, boss.Length = sketch, length
            doc.recompute()
        draft = kind == "draft"

        def is_it(face, y=5):
            """The front, or the top."""
            c = face.CenterOfMass
            return abs(c.y - y) < 1e-6 and face.normalAt(0, 0).y < -0.9 if draft else abs(c.z - 20) < 1e-6

        faces = ["Face%d" % i for i, f in enumerate(boss.Shape.Faces, 1) if is_it(f)]
        if draft:
            plane = next(o for o in body.Origin.OriginFeatures if o.Role == "XY_Plane")
            options = dict(drafting.default_options(), angle=3.0)
            step = drafting.make(body, boss, (plane, ""), faces, options, own=True)
        else:
            step = shelling.make(body, boss, faces, {"inside": 0.5, "outside": 0.5, "direction": "both"})
        timeline_ops.recompute(doc)
        timeline_ops.remember_references(doc)
        _print(step.isValid() and len(faces) == 1, "%s: built" % what, (faces, step.getStatusString()))
        if how == "unnoted":
            step.removeProperty(picks.PICKS)

        def draw():
            doc.openTransaction("Edit")
            had = sketch.GeometryCount
            sketch.addGeometry(drawn, False)
            sketch.delGeometries(list(range(had)))
            (timeline_ops.recompute if how == "live" else App.Document.recompute)(doc)
            doc.commitTransaction()

        if how == "live":
            draw()
        else:
            with picks.paused():
                draw()
            if how != "unnoted" and new == "another":  # (it went by the number whatever that was)
                _print(step.Faces[1] == ["?" + faces[0]], "%s: lost" % what, step.Faces)
            else:
                _print(step.isValid() and step.Faces[1] == ["?" + faces[0]], "%s: by its number" % what, step.Faces)
            path = os.path.join(tempfile.mkdtemp(), "Anew.FCStd")
            doc.saveAs(path)
            App.closeDocument(doc.Name)
            doc = App.openDocument(path)
            timeline_ops.settle(doc)
            step, boss, before = doc.getObject(step_name(doc)), doc.Boss, doc.Body.Shape.Volume
            doc.openTransaction("Edit")
            if how == "own":
                step.touch()
            else:
                doc.Block.Length = 9
            timeline_ops.recompute(doc)
            doc.commitTransaction()
        timeline_ops.settle(doc)
        name = step.Faces[1][0]
        face = boss.Shape.getElement(name.lstrip("?"))
        if new == "another" or (how == "live" and new == "two"):
            _print("Invalid" in step.State and name.startswith("?"), "%s: it says so" % what, (name, step.State))
            _print("no longer exists" in step.getStatusString(), "%s: in words" % what, step.getStatusString())
        else:
            right = step.isValid() and is_it(face, {"larger": 4, "two": 6}[new])
            _print(right, "%s: still that one" % what, (name, step.getStatusString()))
            if how == "own":
                same = abs(doc.Body.Shape.Volume - before) < 1e-6 * before
                _print(same, "%s: the same part" % what, (doc.Body.Shape.Volume, before))
            else:
                _print(not name.startswith("?"), "%s: with its name" % what, name)
    finally:
        App.closeDocument(doc.Name)


def step_name(doc):
    return next(o.Name for o in doc.Objects if o.TypeId == "PartDesign::FeaturePython")


def main():
    from fission180 import doc_epoch, picks, timeline_ops, undo_fast

    picks.install()
    doc_epoch.install()  # (as in the program: it tells what a change reached)
    try:
        thread_end()
    except Exception as exc:
        _print(False, "thread end: ran", repr(exc))

    for what, compute, radius in (
        ("in one go", in_one_go, 3.0),
        ("in one go, the fillet fails", in_one_go, 40.0),
        ("settled", then_settled, 3.0),
        ("settled, the fillet fails", then_settled, 40.0),
        ("the marker dragged back, changed, to the end", marker_dragged(), 3.0),
        ("the marker dragged back, changed, to the end, the fillet fails", marker_dragged(), 40.0),
        ("the marker dragged back and to the end", marker_dragged(change=False), 3.0),
        *(("the dialog of %s" % step, in_a_dialog(step), 3.0) for step in ("Block", "Pad")),
        ("a dialog, three outlines typed", in_a_dialog("Block", "two corners", "one corner"), 3.0),
        ("a dialog, back as it was and again", in_a_dialog("Pad", "one corner", "whole"), 3.0),
        ("a dialog, the fillet fails", in_a_dialog("Block", "whole"), 40.0),
        ("the marker at the block, its dialog", in_a_dialog("Block", "two corners", there=True), 3.0),
        ("the marker at the boss, its dialog, the fillet fails", in_a_dialog("Pad", "whole", there=True), 40.0),
        ("a dialog, after one cancelled", in_a_dialog("Block", cancelled=("two corners", "one corner")), 3.0),
        ("a dialog, a step given up in it", in_a_dialog("Block", "two corners", within=True), 3.0),
        ("in pieces", one_step_each, 3.0),
        ("in pieces, the fillet fails", one_step_each, 40.0),
        ("a preview given up after two steps", given_up(2), 3.0),
        ("a preview given up after four steps, the fillet fails", given_up(4), 40.0),
        *(("broken off after %s" % step, broken_off(step), 3.0) for step in ("Block", "Pocket", "Pad")),
        ("broken off, built by settle", broken_off("Pocket", told=True), 3.0),
        ("broken off, the fillet fails", broken_off("Pocket"), 40.0),
        ("stopped, built later", stopped(_nothing), 3.0),
        ("stopped after the boss, built later", stopped(_nothing, "Pad"), 3.0),
        ("stopped, built later, the fillet fails", stopped(_nothing), 40.0),
        ("stopped, the block changed again", stopped(_block_again), 3.0),
        ("stopped, a dialog cancelled", stopped(_preview_given_up), 3.0),
        ("stopped, built, Undo", stopped(_built_and_undone), 3.0),
        ("stopped, built, Undo, Redo", stopped(_all_undone, whole=True), 3.0),
        ("stopped twice, built, Undo", stopped(_stopped_twice_built_and_undone), 3.0),
        ("stopped, a move refused", stopped(_a_move_refused), 3.0),
        *(("the %s off and on" % step, off_and_on(step), 3.0) for step in ("Chamfer", "Fillet")),
        *(("stopped, the %s off and on" % step, stopped(_off_while_it_waits(step), whole=True), 3.0)
          for step in ("Chamfer", "Fillet")),
        ("stopped, saved, opened", stopped(_saved_and_opened), 3.0),
        ("stopped, saved, opened, built, saved", stopped(_built_and_saved, whole=True), 3.0),
    ):
        try:
            moved = in_pieces(what, compute, radius)
            _print(moved >= 2, "%s: the edit does number the picked elements anew" % what, moved)
        except Exception as exc:
            _print(False, "%s: ran" % what, repr(exc))

    try:
        in_pieces("stopped and closed", stopped(_closed))
    except Closed:
        _nothing_noted("when the design is closed")
        at = picks._keeper["observer"]._stopped._at
        _print("PicksRenumbered" not in at, "nor how it was at the Stop", list(at))

    def off(name):
        return lambda doc: timeline_ops.suppress(doc, [name])

    def on(name):
        return lambda doc: timeline_ops.unsuppress(doc, [name])

    def back(doc):
        timeline_ops.set_marker_untracked(doc, {"Body": "Pad"})

    for what, before, after in (
        ("the chamfer off meanwhile", off("Chamfer"), on("Chamfer")),
        ("the fillet off meanwhile", off("Fillet"), on("Fillet")),
        ("the marker rolled back meanwhile", back, timeline_ops.roll_to_end),
    ):
        try:
            switched_off(what, before, after)
        except Exception as exc:
            _print(False, "%s: ran" % what, repr(exc))

    def hole(_doc, sketch, _pad):
        _hole(sketch)

    def corner(_doc, sketch, _pad):
        _cut_corner(sketch)

    def corner_hole_and_height(_doc, sketch, pad):
        _cut_corner(sketch)
        _hole(sketch)
        pad.Length = 12

    cases = [
        ("a hole added", hole, 10.0),
        ("a corner cut", corner, 10.0),
        ("a corner cut, a hole and thicker", corner_hole_and_height, 12.0),
    ]

    def names_again(change):
        def edit(doc, sketch, pad):
            doc.getObject("Plain").Proxy.named = True
            doc.getObject("Plain").touch()
            change(doc, sketch, pad)

        return edit

    renumbered = 0
    for what, edit, high in cases:
        try:
            renumbered += later_steps(what, edit, high)
        except Exception as exc:
            import traceback

            _print(False, "%s: ran" % what, repr(exc) + traceback.format_exc().replace("\n", " | "))
    cases += [
        ("a corner cut, names again", names_again(corner), 10.0),
        ("corner, hole, thicker, names again", names_again(corner_hole_and_height), 12.0),
    ]
    for what, edit, high in cases:
        for remembered in (True, False):
            told = "other bodies, %s%s" % (what, "" if remembered else ", an older design")
            try:
                other_bodies(told, edit, high, remembered)
            except Exception as exc:
                import traceback

                _print(False, "%s: ran" % told, repr(exc) + traceback.format_exc().replace("\n", " | "))
    _print(renumbered >= 6, "the edits do number the picked elements anew", renumbered)

    timeline_ops.install_guard()  # (as in the program: it knows which steps in error were changed since they failed)
    for what, then, radius in (
        ("a red fillet put right, stopped before it", _nothing, 3.0),
        ("a red fillet put right, stopped before it, the block changed again", _block_again, 3.0),
        ("a red fillet given another wrong radius, stopped before it", _nothing, 41.0),
    ):
        try:
            in_pieces(what, stopped(then, "Block"), radius, first_radius=40.0)
        except Exception as exc:
            _print(False, "%s: ran" % what, repr(exc))
    for kind in ("PartDesign::Fillet", "PartDesign::Chamfer"):
        for what, way, how in (
            ("over the side and back", (8, 2, 10), {}),
            ("far over the side and back", (8, 1, 8), {}),
            ("touching the side and back", (10, 3, 8), {}),
            ("touching, over the side and back", (8, 3, 2, 10), {}),
            ("touching the side, a step deleted, and back", (10, 3, 8), {"delete": True}),
            ("over the side, a step deleted, and back", (8, 2, 10), {"delete": True}),
            ("one arc picked, and back", (2, 10), {"one_arc": True}),
            ("no names, over the side and back", (8, 2, 10), {"nameless": True}),
            ("no names, touching the side and back", (10, 3, 8), {"nameless": True}),
            ("no names, touching, a step deleted, and back", (10, 3, 8), {"nameless": True, "delete": True}),
        ):
            what = "%s of a hole, %s" % (kind.split("::")[1], what)
            try:
                rim(what, kind, way, **how)
            except Exception as exc:
                _print(False, "%s: ran" % what, repr(exc))
    for kind in ("PartDesign::Fillet", "PartDesign::Chamfer"):
        for what, off, how in (
            ("the hole off", ["Hole"], {}),
            ("the step off", ["Rim"], {}),
            ("both off", ["Rim", "Hole"], {}),
            ("the hole off, no names", ["Hole"], {"nameless": True}),
            ("the step off, no names", ["Rim"], {"nameless": True}),
            ("the hole off, too big", ["Hole"], {"size": 12}),
            ("the step off, too big", ["Rim"], {"size": 12}),
            ("the slot off", ["Slot"], {}),
            ("the slot off, too big", ["Slot"], {"size": 12}),
            ("the hole off, one piece picked", ["Hole"], {"one_piece": True}),
            ("the step off, one piece picked", ["Rim"], {"one_piece": True}),
        ):
            what = "%s of a rim cut meanwhile, %s" % (kind.split("::")[1], what)
            try:
                cut_while_off(what, kind, off, **how)
            except Exception as exc:
                _print(False, "%s: ran" % what, repr(exc))
    for kind, cases in (
        ("draft", (((), "cut"), (("step",), "cut"), (("Boss",), "cut"), (("step",), "one"))),
        ("shell", (((), "cut"), (("step",), "cut"), (("Boss",), "cut"), (("step",), "one"))),
        ("own draft", (((), "cut"), (("step",), "cut"), (("Boss",), "cut"), (("step",), "one"), ((), "gone"),
                       ((), "one gone"))),
        ("own shell", (((), "cut"), (("step",), "cut"), (("Boss",), "cut"), (("step",), "one"))),
    ):  # fmt: skip
        for off, then in cases:
            what = "%s of a face, %s, off: %s" % (kind, then, " and ".join(off) or "none")
            try:
                face_cut(what, kind, off, then)
            except Exception as exc:
                _print(False, "%s: ran" % what, repr(exc))
    for kind in ("draft", "shell"):
        for new, how in (
            ("larger", "live"), ("larger", "file"), ("larger", "own"), ("larger", "unnoted"), ("two", "live"),
            ("two", "file"), ("two", "own"), ("another", "live"), ("another", "file"), ("another", "own"),
        ):  # fmt: skip
            if kind == "shell" and new != "larger":
                continue
            what = "own %s, its sketch drawn anew: %s, %s" % (kind, new, how)
            try:
                drawn_anew(what, kind, new, how)
            except Exception as exc:
                _print(False, "%s: ran" % what, repr(exc))
    for gone in (True, False):
        try:
            red_behind_a_stop(gone)
        except Exception as exc:
            _print(False, "a step in error, behind it after a Stop: ran", repr(exc))
    undo_fast.install()
    for what, first in (("stopped twice, Undo, Redo", False), ("stopped, Undo, Redo", True)):
        try:
            in_pieces(what, stopped(_stopped_again(first), whole=True))
        except Exception as exc:
            _print(False, "%s: ran" % what, repr(exc))
    # (nothing notes the new names of a step in error once it is computed: it never is)
    for what, before in (("through", _pocket_through), ("over the side", _pocket_over_the_side)):
        what = "a red fillet, the pocket %s, stopped, Undo, Redo" % what
        try:
            in_pieces(what, stopped(_stopped_again(True, before), whole=True), 40.0, first_radius=40.0)
        except Exception as exc:
            _print(False, "%s: ran" % what, repr(exc))
    print("\npicks check done %d" % _count[0], flush=True)
