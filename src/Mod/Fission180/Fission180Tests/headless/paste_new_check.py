# SPDX-License-Identifier: LGPL-2.1-or-later
"""Paste New makes a component of its own, in real FreeCAD without a window (2026-12-29).

    freecadcmd -c "from Fission180Tests.headless import paste_new_check as c; c.main()"

  independent  a component whose Combine cuts with another body of it, and whose pattern copies two of its
               bodies: nothing in the copy names or uses the first one, and what is done to the first one
               leaves the copy as it is
  outside      a Combine that cuts with a body of another component: the copy cuts with that body too
  origins      a joint origin sits on the copy's own body, with joints in the design and without
  once         the copy's steps are computed once, not again by what looks after a recompute
  in_order     the copy's steps come after everything there is, in the order of the first one's: a Move of two
               bodies after both were made (it stood between them, and could not be edited)
  old_copies   a copy whose steps are not in that order (made before 2026-12-29) can be edited all the same
  marker_as_before  in a design in order the marker stands right after the step that opens

Prints "paste new ok|BAD <what>", then "paste new done <n>"."""

import FreeCAD as App
import Part

V = App.Vector
_count = [0]
TEXTS = ("App::PropertyString", "App::PropertyStringList", "App::PropertyMap")


def check(ok, what, detail=""):
    _count[0] += 1
    print("paste new %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def near(a, b):
    return abs(a - b) < 1e-6 * max(1.0, abs(b))


def _box(doc, comp, label, size, at):
    from fission180 import components

    body = components.new_body_in(doc, comp, label)
    box = body.newObject("PartDesign::AdditiveBox", label + "Box")
    box.Length, box.Width, box.Height = size
    body.Placement.Base = V(*at)
    return body


def _rig(doc, tool_in=None):
    """A plate cut by a pin (kept), and the pin and a peg copied beside it."""
    from fission180 import combine, components, pattern

    rig = components.new_component(doc, "Rig")
    plate = _box(doc, rig, "Plate", (30, 20, 5), (0, 0, 0))
    pin = _box(doc, rig if tool_in is None else tool_in, "Pin", (4, 4, 20), (5, 5, -5))
    peg = _box(doc, rig, "Peg", (3, 3, 3), (0, 40, 0))
    doc.recompute()
    cut = combine.build({"target": plate, "tools": [pin], "operation": "cut", "keep_tools": True})
    doc.recompute()
    if tool_in is None:
        along = [f for f in peg.Origin.OriginFeatures if f.Role == "X_Axis"][0]
        options = {"pattern_type": "bodies", "objects": [(pin, ""), (peg, "")], "direction": (along, "")}
        pattern.build("rectangular", dict(options, quantity=2, distance=50.0, distribution="spacing"))
        doc.recompute()
    return rig, plate, pin, cut


def _volumes(doc, comp):
    """The plate, the pin, the peg and their copies."""
    from fission180 import components

    return [round(b.Shape.Volume, 6) for b in components.bodies_in(doc, comp, True)]


def _names_of(first, copy_objects):
    """[(step, property)] of the copies whose text names something of the first component."""
    import re

    found = []
    for obj in copy_objects:
        for prop in obj.PropertiesList:
            if obj.getTypeIdOfProperty(prop) not in TEXTS or prop in ("Label", "Label2", "Fission180StepOwner"):
                continue
            words = set(re.findall(r"[A-Za-z_]\w*", str(getattr(obj, prop))))
            if words & first:
                found.append((obj.Name, prop, sorted(words & first)))
    return found


def _paste(doc, rig):
    from fission180 import instances

    before = {o.Name for o in doc.Objects}
    copy = instances.paste_new(rig)
    doc.recompute()
    return copy, [o for o in doc.Objects if o.Name not in before]


def independent():
    from fission180 import bodies, components, timeline_ops

    doc = App.newDocument("Independent")
    _rig(doc)  # (so that no name in the next one is an everyday word)
    rig, plate, pin, _cut = _rig(doc)
    timeline_ops.settle(doc)
    wanted = _volumes(doc, rig)
    check(near(wanted[0], 3000 - 80), "the plate is cut", wanted)
    first = {o.Name for o in rig.OutListRecursive if o.TypeId.startswith("PartDesign::") or "Fission180Type" in o.PropertiesList}
    copy, made = _paste(doc, rig)
    timeline_ops.settle(doc)
    check(_volumes(doc, copy) == wanted, "the copy is as big", (_volumes(doc, copy), wanted))
    said = _names_of(first, made)
    check(not said, "nothing in the copy names the first one", said[:8])
    combined = [o for o in made if getattr(o, "Fission180Type", "") == "Combine"]
    tools = [bodies.body_of(t) for c in combined for t in c.Tools]
    check(tools and all(t in components.bodies_in(doc, copy) for t in tools), "the copy cuts with its own pin", [t.Name for t in tools])
    pin.Group[-1].Height = 2  # (it ends below the plate now)
    doc.recompute()
    timeline_ops.settle(doc)
    check(near(plate.Shape.Volume, 3000), "the first pin shortened: the first plate is whole", plate.Shape.Volume)
    check(_volumes(doc, copy) == wanted, "... and the copy as it was", (_volumes(doc, copy), wanted))


def outside():
    from fission180 import bodies, components, timeline_ops

    doc = App.newDocument("Outside")
    other = components.new_component(doc, "Tools")
    rig, _plate, pin, _cut = _rig(doc, other)
    timeline_ops.settle(doc)
    copy, made = _paste(doc, rig)
    timeline_ops.settle(doc)
    combined = [o for o in made if getattr(o, "Fission180Type", "") == "Combine"]
    tools = [bodies.body_of(t) for c in combined for t in c.Tools]
    check(tools == [pin], "a pin of another component cuts the copy too", [getattr(t, "Name", None) for t in tools])
    check(near(_volumes(doc, copy)[0], 3000 - 80), "... as deep", _volumes(doc, copy))


def origins():
    from fission180 import bodies, components, joints

    for joined in (False, True):
        doc = App.newDocument("Origins")
        rig, plate, _pin, _cut = _rig(doc)
        origin = plate.newObject("PartDesign::CoordinateSystem", "JointOrigin")
        bodies.mark(origin, "JointOrigin")
        bodies.add_prop(origin, "App::PropertyString", "Fission180On", "Fission180")
        origin.Fission180On = plate.Name
        if joined:
            pair = [components.new_component(doc, name) for name in ("Base", "Arm")]
            for part in pair:
                _box(doc, part, part.Name + "Block", (10, 10, 10), (0, 0, 0))
            joints.create_rigid_group(doc, pair, True)
        doc.recompute()
        counter, computed = _count_computed(doc)
        copy, made = _paste(doc, rig)
        App.removeDocumentObserver(counter)
        what = "something joined elsewhere" if joined else "nothing joined"
        on = [o.Fission180On for o in made if "Fission180On" in o.PropertiesList]
        own = components.bodies_in(doc, copy, True)[0].Name
        check(on == [own], "%s: the joint origin sits on its own plate" % what, (on, own))
        twice = [name for name, times in computed.items() if times > 1]
        check(computed and not twice, "%s: every step is computed once" % what, twice)


def _count_computed(doc):
    """(an observer, {step: how often it is computed from now on})"""
    computed = {}

    class Counter:
        def slotRecomputedObject(self, obj):
            if obj.Document is doc and obj.TypeId.startswith("PartDesign::"):
                computed[obj.Name] = computed.get(obj.Name, 0) + 1

    counter = Counter()
    App.addDocumentObserver(counter)
    return counter, computed


def texts():
    from fission180 import design_sync

    names = {"Body": "Body009"}
    for prop, said, wanted in (
        ("ToolBodies", "Body", "Body009"),
        ("ToolBodies", "Body001", "Body001"),
        ("Frames", "Body|Face3|0.0|1.0", "Body009|Face3|0.0|1.0"),
        ("Results", "body:Body=Body", "body:Body=Body009"),
        ("Results", "Body|Body|12.5", "Body|Body|12.5"),
        ("Results", '{"body": "Body", "note": "a=Body"}', '{"body": "Body009", "note": "a=Body"}'),
        ("Meta", '{"body": "Body", "name": "Body"}', '{"body": "Body009", "name": "Body"}'),
        ("Note", "Body", "Body"),
    ):
        got = design_sync.rename_text(prop, said, names)
        check(got == wanted, "%s: %s" % (prop, said), got)


def in_order():
    from fission180 import components, design_paste, move, timeline_ops

    for moved_up in (False, True):
        doc = App.newDocument("InOrder")
        pair = components.new_component(doc, "Pair")
        made = [_box(doc, pair, "Box%d" % (i + 1), (10, 10, 10), (20 * i, 0, 0)) for i in range(2)]
        doc.recompute()
        move.build({"bodies": made, "dx": 5.0})
        doc.recompute()
        if moved_up:  # (the second box was dragged before the first one)
            for body, rank in zip(made, (made[1].Group[0].ID + 0.25, made[0].Group[0].ID + 0.0)):
                timeline_ops._add_prop(body.Group[0], "App::PropertyFloat", timeline_ops.RANK, "Order")
                setattr(body.Group[0], timeline_ops.RANK, rank)
        first = timeline_ops.step_order(doc)
        kinds = [doc.getObject(n).Label.rstrip("0123456789") for n in first]
        wanted = ["Pair", "Box2Box", "Box1Box"] if moved_up else ["Pair", "Box1Box", "Box2Box"]
        check(kinds == wanted + ["Move", "Move"], "the design of it, %s" % moved_up, kinds)
        there = App.newDocument("Elsewhere")
        for target, paste in ((doc, lambda: _paste(doc, pair)), (there, lambda: design_paste.paste(there, [pair]))):
            paste()
            target.recompute()
            order = timeline_ops.step_order(target)
            got = [timeline_ops._key(target.getObject(n)) and target.getObject(n).Label.rstrip("0123456789 ()") for n in order]
            what = "%s, %s" % (target.Name.rstrip("0123456789"), "one dragged up" if moved_up else "as made")
            told = [doc.getObject(n).Label.rstrip("0123456789 ()") for n in first]
            check(got == (told * 2 if target is doc else told), "the copy's steps in the same order: " + what, got)
            check(target is there or order[: len(first)] == first, "... after all there is: " + what, order)
            steps = [o for o in target.Objects if move.is_move(o)][-1]
            options, both = move.read(steps)
            check(len(both) == 2 and len(options["bodies"]) == 2, "... one Move of both: " + what, options["bodies"])


def old_copies():
    """A copy pasted before its steps came in order: opening its Move of two bodies finds both of them made."""
    from fission180 import components, design_sync, edit_rollback, move, surfmod, timeline_ops

    for old in (True, False):
        doc = App.newDocument("OldCopies")
        pair = components.new_component(doc, "Pair")
        made = [_box(doc, pair, "Box%d" % (i + 1), (10, 10, 10), (20 * i, 0, 0)) for i in range(2)]
        doc.recompute()
        move.build({"bodies": made, "dx": 5.0})
        doc.recompute()
        was = design_sync._same_order
        try:
            if old:
                design_sync._same_order = lambda *_args: None
            _copy, new = _paste(doc, pair)
        finally:
            design_sync._same_order = was
        order = timeline_ops.step_order(doc)
        step = [o for o in new if move.is_move(o)][0]
        what = "an old copy" if old else "a new copy"
        edit_rollback.roll_to(step, for_dialog=True)
        there = [surfmod.body_has_faces(body) for body in move.read(step)[0]["bodies"]]
        check(there == [True, True], "%s: both bodies are there as its Move opens" % what, there)
        after = [i.name for i in timeline_ops.timeline(doc).items if i.state == "rolled_back"]
        check(after == order[-1:], "%s: only the last step waits" % what, after)
        options, steps = move.read(step)
        move.build(dict(options, dx=25.0), steps=steps)
        timeline_ops.set_marker_untracked(doc, *_at_the_end(doc))
        doc.recompute()
        boxes = [b.Shape.BoundBox.XMin for b in components.bodies_in(doc, _copy)]
        check([round(x, 6) for x in boxes] == [25.0, 45.0], "%s: both go as far as typed" % what, boxes)


def marker_as_before():
    """In a design whose steps are in order, the marker lands where it did: right after the step that opens."""
    from fission180 import components, edit_rollback, extrude, move, timeline_ops

    doc = App.newDocument("InPlace")
    pair = components.new_component(doc, "Pair")
    made = [_box(doc, pair, "Box%d" % (i + 1), (10, 10, 10), (20 * i, 0, 0)) for i in range(2)]
    doc.recompute()
    moves = move.build({"bodies": made, "dx": 5.0})
    _box(doc, pair, "Slot", (2, 2, 2), (0, 40, 0))
    sketch = made[0].newObject("Sketcher::SketchObject", "Across")
    corners = [V(6, 4, 0), V(34, 4, 0), V(34, 6, 0), V(6, 6, 0)]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        sketch.addGeometry(Part.LineSegment(a, b))
    doc.recompute()
    cut = extrude.build([(sketch, "")], {"operation": "cut", "distance": 20, "direction": "symmetric", "bodies": made})
    _box(doc, pair, "Last", (3, 3, 3), (0, 60, 0))
    doc.recompute()
    order = timeline_ops.step_order(doc)
    followers = [o for o in cut.InList if timeline_ops.is_follower(o)]
    check(len(followers) == 1, "the cut goes through both boxes", [o.Name for o in cut.InList])
    for step in (*moves, sketch, cut):
        edit_rollback.roll_to(step, for_dialog=True)
        waiting = [i.name for i in timeline_ops.timeline(doc).items if i.state == "rolled_back"]
        check(waiting == order[order.index(step.Name) + 1 :], "%s opens: all after it waits" % step.Label, waiting)
        timeline_ops.set_marker_untracked(doc, *_at_the_end(doc))
        doc.recompute()


def _at_the_end(doc):
    from fission180 import timeline_core, timeline_ops

    tl = timeline_ops.timeline(doc)
    return timeline_core.marker_for_slot(tl, len(tl.items))


CASES = (independent, outside, origins, texts, in_order, old_copies, marker_as_before)


def main():
    for case in CASES:
        try:
            case()
        except Exception:
            import traceback

            check(False, case.__name__, traceback.format_exc())
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("paste new done %d" % _count[0], flush=True)
