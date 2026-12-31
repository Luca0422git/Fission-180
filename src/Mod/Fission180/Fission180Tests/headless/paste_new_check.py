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
  kept         the copy's steps keep the shapes they are copied with: they are those that computing them
               gives, names of faces and edges included (on a FreeCAD that can write these names on a copy)
  on_a_face    ... those on a face or a sketch area as well (a step of its own): only that face is taken anew; one
               that is not what its original has is computed with all that stands on it
  worked_on    the copy that kept its shapes takes a fillet, its Undo and Redo and a changed size as one that was
               computed
  others_steps  a component that takes something from a body of ANOTHER one (a face, a copied body, a hole) and that
               body does not stand at 0: the copy is like its original, computed once, and brings no step along that
               stands in no body (it lay somewhere else, or had another face, and nothing said so)
  shared_steps a step of ANOTHER component goes through this one as well (a cut, a Hole, a Box that cuts, a Mirror,
               a Join, a split) and that component stands somewhere else, turned: the copy has it where the original
               has it, wherever the copy is moved, and a copy of the copy too
  still_used   ... in a design in which such steps stand (pasted before 2026-12-30): they stay when any body is
               deleted (one went as a leftover: the copy was in error and followed nothing more)
  told         a copy that is not like its original is noticed: a body with a hole less, one at another place
  not_kept     a step of the first one that waits to be computed or is in error is computed in the copy

Prints "paste new ok|BAD <what>", then "paste new done <n>"."""

import math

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
    from fission180 import bodies, components, joints, kept_copies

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
        check((computed or kept_copies.STATE["kept"]) and not twice, "%s: every step is computed once" % what, twice)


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


def _state(made):
    """{copy: (its size, its number of faces, the names of its faces, edges and corners, its shape)}"""
    found = {}
    for obj in made:
        if "Shape" in obj.PropertiesList and not obj.Shape.isNull():
            shape = obj.Shape
            size = [round(x, 7) for x in (shape.Volume if shape.Solids else 0, shape.Area, shape.Length)]
            found[obj.Name] = (size, len(shape.Faces), shape.ElementMap, shape)
    return found


def kept():
    from fission180 import kept_copies, timeline_ops

    from . import copied_names_check

    can = hasattr(Part, "copyElementNames")
    if not can:
        print("paste new: this FreeCAD cannot name the faces of a copy, so every step is computed", flush=True)
    doc = App.newDocument("Kept")
    rig = copied_names_check.rig(doc)
    timeline_ops.settle(doc)
    done = set()

    class Counter:
        def slotRecomputedObject(self, obj):
            done.add(obj.Name)

    counter = Counter()
    App.addDocumentObserver(counter)
    copy, made = _paste(doc, rig)
    App.removeDocumentObserver(counter)
    steps = [o for o in made if o.isDerivedFrom("PartDesign::Feature") or o.isDerivedFrom("Part::FeaturePython")]
    again = [o.Label for o in steps if o.Name in done]
    check(len(steps) > 8, "the copy has steps enough", len(steps))
    check(again == [] if can else len(again) == len(steps), "steps computed for the copy: %d" % len(again), again)
    check(can == bool(kept_copies.STATE["kept"]), "kept: %d" % kept_copies.STATE["kept"])
    check(not [o.Label for o in made if not o.isValid()], "nothing of the copy is red")
    given = _state(made)
    for obj in made:
        obj.touch()
    doc.recompute()
    computed = _state(made)
    check(set(given) == set(computed), "the same things have a shape")
    for name, (size, faces, names, _shape) in given.items():
        label = doc.getObject(name).Label
        check((size, faces) == computed[name][:2], "%s: as big as when it is computed" % label, (size, computed[name][:2]))
        if can:
            same = kept_copies._finds(computed[name][3], names)
            check(same, "%s: its faces and edges have the names that computing it gives" % label)


def _edges(shape):
    return [i for i, e in enumerate(shape.Edges, 1) if len(e.Vertexes) == 2 and abs(e.tangentAt(0).z) > 0.99]


def worked_on():
    """The same work on a copy that kept its shapes and on one that was computed as before."""
    from fission180 import instances, kept_copies, timeline_ops

    from . import copied_names_check

    names, told = kept_copies._names, {}
    for how in ("kept", "computed"):
        kept_copies.STATE["kept"] = 0
        doc = App.newDocument("WorkedOn")
        doc.UndoMode = 1
        rig = copied_names_check.rig(doc)
        timeline_ops.settle(doc)
        said = told[how] = []

        def note(what, made):
            wrong = [o.Label for o in doc.Objects if not o.isValid() or "Touched" in o.State]
            said.append((what, wrong, {n: x[:2] for n, x in _state([o for o in made if o in doc.Objects]).items()}))

        before = {o.Name for o in doc.Objects}
        kept_copies._names = names if how == "kept" else lambda pairs: set()
        try:
            doc.openTransaction("Paste New")
            copy = instances.paste_new(rig)
            doc.recompute()
            doc.commitTransaction()
        finally:
            kept_copies._names = names
        made = [o for o in doc.Objects if o.Name not in before]
        note("pasted", made)
        plate = copied_names_check.plate_of(copied_names_check._bodies(doc, copy))
        doc.openTransaction("Fillet")
        fillet = plate.newObject("PartDesign::Fillet", "Round")
        was = [o for o in plate.Group if o is not fillet and o.isDerivedFrom("PartDesign::Feature")][-1]
        fillet.Base = (was, ["Edge%d" % i for i in _edges(was.Shape)[:3]])
        fillet.Radius = 0.5
        doc.recompute()
        doc.commitTransaction()
        note("a fillet", made + [fillet])
        for turn in range(2):
            doc.undo()
            note("undone", made)
            doc.redo()
            note("done again", made + [fillet])
        box = [o for o in plate.Group if o.isDerivedFrom("PartDesign::Feature")][0]
        for size in (33, 41):
            box.Length = size
            doc.recompute()
            timeline_ops.settle(doc)
            note("%d long" % size, made + [fillet])
        for _turn in range(2):
            doc.undo()
        note("the paste undone", made)
        doc.redo()
        note("... and there again", made)
        doc.recompute()
        note("... and computed", made)
    # (Undo and Redo leave marks in FreeCAD by themselves: compared below)
    waits = [x[:2] for x in told["kept"] if x[1] and ("undone" not in x[0] and "again" not in x[0])]
    check(not waits, "nothing waits or is red after the paste, the fillet and the changes", waits)
    for one, other in zip(told["kept"], told["computed"]):
        check(one == other, "%s: the same on the copy that kept its shapes" % one[0], (one, other))


def _on_a_face(doc):
    """A block with a boss from the areas of two sketches and a round on it; a peg made longer by an Extrude of the
    block's upper face: both profiles are binders."""
    from fission180 import components, extrude, timeline_ops

    from . import copied_names_check

    rig = components.new_component(doc, "OnAFace")
    block = _box(doc, rig, "Block", (30, 20, 5), (3, 4, 0))
    doc.recompute()
    top = next(i for i, f in enumerate(block.Tip.Shape.Faces, 1) if abs(f.CenterOfMass.z - 5) < 1e-6)
    sketch = block.newObject("Sketcher::SketchObject", "OnTop")
    sketch.AttachmentSupport = [(block.Tip, "Face%d" % top)]
    sketch.MapMode = "FlatFace"
    copied_names_check._square(sketch, 2, 2, 6)
    other = block.newObject("Sketcher::SketchObject", "Beside")
    other.AttachmentSupport = [(block.Tip, "Face%d" % top)]
    other.MapMode = "FlatFace"
    copied_names_check._square(other, 12, 2, 6)
    doc.recompute()
    extrude.make(block, [(sketch, "InternalFace1"), (other, "InternalFace1")], {"operation": "join", "distance": 9.0}, "Boss")
    doc.recompute()
    peg = _box(doc, rig, "Peg", (3, 3, 30), (0, 40, 0))
    doc.recompute()
    extrude.make(peg, [(block.Group[0], "Face%d" % top)], {"operation": "join", "distance": 2.0, "bodies": [peg]}, "Taken")
    doc.recompute()
    fillet = block.newObject("PartDesign::Fillet", "Round")
    was = [o for o in block.Group if o is not fillet and o.isDerivedFrom("PartDesign::Feature")][-1]
    fillet.Base = (was, ["Edge%d" % i for i in _edges(was.Shape)[:2]])
    fillet.Radius = 0.5
    doc.recompute()
    timeline_ops.settle(doc)
    return rig, block


class _Counter:
    def __init__(self):
        self.done = []

    def slotRecomputedObject(self, obj):
        self.done.append(obj.Name)

    def of(self, work):
        App.addDocumentObserver(self)
        try:
            return work()
        finally:
            App.removeDocumentObserver(self)


def on_a_face():
    from fission180 import components, kept_copies

    can, binder = hasattr(Part, "copyElementNames"), "PartDesign::SubShapeBinder"
    doc = App.newDocument("OnAFace")
    rig, block = _on_a_face(doc)
    first = [o for o in block.Group if o.TypeId == binder]
    check(first, "a profile of it is a binder", [o.Label for o in doc.Objects if o.TypeId == binder])
    counter = _Counter()
    copy, made = counter.of(lambda: _paste(doc, rig))
    steps = [o for o in made if o.isDerivedFrom("PartDesign::Feature") or o.TypeId == binder]
    again = {o.Name: counter.done.count(o.Name) for o in steps if o.Name in counter.done}
    binders = {o.Name: 1 for o in steps if o.TypeId == binder}
    check(again == binders if can else set(again) == {o.Name for o in steps}, "only the faces are taken anew, once", again)
    check(not [o.Label for o in made if not o.isValid() or "Touched" in o.State], "nothing waits or is red")
    given = _state(made)
    for obj in made:
        obj.touch()
    doc.recompute()
    computed = _state(made)
    for name, (size, faces, names, _shape) in given.items():
        label = doc.getObject(name).Label
        check((size, faces) == computed[name][:2], "%s: as big as when it is computed" % label, (size, computed[name][:2]))
        if can:
            check(kept_copies._finds(computed[name][3], names), "%s: named as when it is computed" % label)
    whole = _volumes(doc, rig)
    check(_volumes(doc, copy) == whole, "it is as big as the first one", (_volumes(doc, copy), whole))
    for one in (block, components.bodies_in(doc, copy)[0]):  # the same change on both
        one.Group[0].Width, one.Group[0].Height = 24, 7
    doc.recompute()
    check(_volumes(doc, copy) == _volumes(doc, rig) != whole, "changed like it", (_volumes(doc, copy), _volumes(doc, rig)))
    # a face that is not what computing it gives (1 mm lower), without a mark, and a boss computed on it as it is
    taken = next(o for o in first if "Boss" in o.Label)
    old, down, there = _volumes(doc, rig), App.Matrix(), taken.Placement
    down.move(V(0, 0, -1))
    taken.Shape = taken.Shape.transformed(down, True)  # (in its corners and curves: a placement would be kept)
    taken.purgeTouched()
    next(o for o in block.Group if o.Label == "Boss").touch()
    doc.recompute()
    wrong = _volumes(doc, rig)
    right = wrong[0] < old[0] and taken.Shape.ElementMapSize and taken.Placement.isSame(there, 1e-9)
    check(right, "the boss stands on the lower face", (old, wrong, taken.Shape.ElementMapSize, taken.Placement))
    copy, made = _paste(doc, rig)
    check(_volumes(doc, copy) == old, "... in the copy on the right one, with all that comes after it", (_volumes(doc, copy), old))
    check(not [o.Label for o in made if not o.isValid() or "Touched" in o.State], "... and nothing waits or is red")


def not_kept():
    from fission180 import components

    doc = App.newDocument("NotKept")
    rig, _plate, pin, _cut = _rig(doc)
    pin.Group[-1].Height = 2  # (not computed yet: it does not reach the plate then)
    copy, _made = _paste(doc, rig)
    volumes = _volumes(doc, copy)
    check(near(volumes[0], 3000) and near(volumes[1], 32), "a step that waits is computed in the copy", volumes)
    check(volumes == _volumes(doc, rig), "... as in the first one", _volumes(doc, rig))
    round_edge = pin.newObject("PartDesign::Fillet", "TooRound")
    round_edge.Base = (pin.Group[0], ["Edge1"])
    round_edge.Radius = 50
    doc.recompute()
    check(not round_edge.isValid(), "a round of 50 mm on a pin of 4 mm is an error")
    copy, made = _paste(doc, rig)
    red = [o.TypeId for o in made if not o.isValid()]
    check(red == ["PartDesign::Fillet"], "... and in the copy too", red)
    check(len(components.bodies_in(doc, copy)) == len(components.bodies_in(doc, rig)), "... with all its bodies")


def _at_the_end(doc):
    from fission180 import timeline_core, timeline_ops

    tl = timeline_ops.timeline(doc)
    return timeline_core.marker_for_slot(tl, len(tl.items))


def _top_face(shape):
    faces = [(f.CenterOfMass.z, "Face%d" % (i + 1)) for i, f in enumerate(shape.Faces) if f.normalAt(0, 0).z > 0.9]
    return max(faces)[1]


def _lid_on(doc, body):
    """(a component of its own with a lid 2 thick on the top of `body`, the lid)."""
    from fission180 import components, timeline_ops

    part = components.new_component(doc, "Lid")
    lid = components.new_body_in(doc, part, "LidBody")
    face = components.reference_binder(lid, body.Tip, [_top_face(body.Tip.Shape)])
    pad = lid.newObject("PartDesign::Pad", "LidPad")
    pad.Profile, pad.Length = (face, ["Face1"]), 2
    doc.recompute()
    timeline_ops.settle(doc)
    return part, lid


def _delete_as_the_browser(doc, body):
    """Delete, and what bodies_gui.Watch does a moment later."""
    from fission180 import delete, timeline_ops

    delete.run(doc, {"curves": {}, "faces": {}, "steps": [], "bodies": [body]})
    delete.remove_orphans(doc)
    timeline_ops.recompute(doc)


def _in_error(doc):
    return [(o.Label, o.getStatusString()) for o in doc.Objects if not o.isValid()]


def _derived_block(doc, folder):
    """A body derived from another design's block, 20 x 20 x 10."""
    import os

    from fission180 import components, derive, timeline_ops

    source = App.newDocument("Source")
    _box(source, components.new_component(source, "Part"), "Block", (20, 20, 10), (0, 0, 0))
    source.recompute()
    source.saveAs(os.path.join(folder, "source.FCStd"))
    data = derive.read_source(source.FileName)
    App.setActiveDocument(doc.Name)
    master = derive.derive(doc, data, [k for k in data["items"] if k.startswith("body:")])
    doc.recompute()
    timeline_ops.settle(doc)
    return derive.result_bodies(master)[0]


def _loose(doc, made):
    """The steps among `made` that stand in no body."""
    from fission180 import bodies

    there = {o.Name for o in doc.Objects}
    made = [o for o in made if o.Name in there and o.TypeId.startswith(("PartDesign::", "Part::", "Sketcher::"))]
    return [o.Label for o in made if bodies.body_of(o) is None]


def _in_design(body):
    """(its volume, its box in the design)"""
    from fission180 import bodies

    box = bodies.global_shape(body).BoundBox
    return [round(x, 5) + 0.0 for x in (body.Shape.Volume, box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)]


def others_steps():
    from fission180 import combine, components, instances, move, timeline_ops

    for kind in ("a face", "a face of a copied body", "a face with a hole", "a copied body with a hole"):
        for at, holder_at in (((0, 0, 0), (0, 0, 0)), ((50, 10, 0), (0, 0, 0)), ((0, 0, 0), (0, 70, 0))):
            what = "%s, body at %s, component at %s" % (kind, at, holder_at)
            doc = App.newDocument("Others")
            holder = components.new_component(doc, "Holder")
            block = _box(doc, holder, "Block", (20, 20, 10), at)
            pin = _box(doc, holder, "Pin", (4, 4, 60), (at[0] + 5, at[1] + 5, at[2] + 3))
            doc.recompute()
            under = block
            if "copied" in kind:
                move.build({"bodies": [block], "copy": True, "dz": 30.0})
                doc.recompute()
                under = [b for b in components.bodies_in(doc, holder) if b not in (block, pin)][0]
            if "hole" in kind:
                combine.build({"target": under, "tools": [pin], "operation": "cut", "keep_tools": True})
                doc.recompute()
            holder.Placement.Base = V(*holder_at)
            doc.recompute()
            timeline_ops.settle(doc)
            part, lid = _lid_on(doc, under)
            size = 768 if "hole" in kind else 800
            check(near(lid.Shape.Volume, size), "a lid on %s" % what, lid.Shape.Volume)
            counter, computed = _count_computed(doc)
            copy, made = _paste(doc, part)
            timeline_ops.settle(doc)
            App.removeDocumentObserver(counter)
            pasted = components.bodies_in(doc, copy)[0]
            both = (_in_design(pasted), _in_design(lid))
            check(both[0] == both[1], "... the copy is like it", both)
            check(not instances.not_alike(part, copy), "... and nothing says it is not")
            check(not _loose(doc, made), "... no step came along that is in no body", _loose(doc, made))
            check(max(computed.values() or [0]) <= 1, "... its steps are computed once", computed)
            for obj in doc.Objects:
                obj.touch()
            doc.recompute()
            timeline_ops.settle(doc)
            check(_in_design(pasted) == _in_design(lid), "... and after Compute All", _in_design(pasted))
            copy.Placement.Base = V(0, 0, 300)
            block.Group[0].Length = 24
            timeline_ops.recompute(doc)
            wide = 928 if "hole" in kind else 960
            sizes = (lid.Shape.Volume, pasted.Shape.Volume)
            follow = near(sizes[0], wide) and near(sizes[1], wide)
            check(follow, "... the block wider, the copy moved: both follow", sizes)

    # An extrude of the first component goes through both: its hidden step in the lid is copied with that extrude (an
    # edit of the first one leaves the copy alone), the face the lid stands on is the first one's all the same.
    from fission180 import extrude, extrude_bodies

    from . import copied_names_check

    doc = App.newDocument("Both")
    holder = components.new_component(doc, "Holder")
    block = _box(doc, holder, "Block", (20, 20, 10), (0, 0, 0))
    doc.recompute()
    part, lid = _lid_on(doc, block)
    box = block.Group[0]
    sketch = block.newObject("Sketcher::SketchObject", "Hole")
    sketch.AttachmentSupport = [(box, _top_face(box.Shape))]
    sketch.MapMode = "FlatFace"
    copied_names_check._square(sketch, 4, 5, 6)
    doc.recompute()
    options = {"operation": "cut", "direction": "symmetric", "distance": 30.0, "bodies": [block, lid]}
    through = extrude.make(block, [(sketch, "InternalFace1")], options, "Through")
    doc.recompute()
    timeline_ops.settle(doc)
    check(near(lid.Shape.Volume, 728), "an extrude of the first component goes through the lid", lid.Shape.Volume)
    copy, made = _paste(doc, part)
    timeline_ops.settle(doc)
    pasted = components.bodies_in(doc, copy)[0]
    check(near(pasted.Shape.Volume, 728), "... and through its copy", pasted.Shape.Volume)
    faces = [components.reference_source(o)[0] for o in pasted.Group if components.is_reference(o)]
    check(faces == [box], "... which stands on the first one's block", faces)
    leads = [extrude_bodies.lead_of(o) for o in pasted.Group if extrude_bodies.is_follower(o)]
    check(len(leads) == 1 and leads[0] is not through, "... with an extrude of its own", leads)
    shown = [o.Label for o in made if o.Label in _loose(doc, made) and o.Visibility]
    check(_loose(doc, made) and not shown, "... whose steps, in no body, are not shown", shown)


def _shared(kind, doc, block, lid):
    """The step of `kind` that is `block`'s and goes through `lid` too."""
    from fission180 import extrude, hole, hole_bodies, pattern, primitives

    from . import copied_names_check

    box = block.Group[0]
    if kind == "a cut":
        sketch = block.newObject("Sketcher::SketchObject", "Hole")
        sketch.AttachmentSupport = [(box, _top_face(box.Shape))]
        sketch.MapMode = "FlatFace"
        copied_names_check._square(sketch, 4, 5, 6)
        doc.recompute()
        options = {"operation": "cut", "direction": "symmetric", "distance": 30.0, "bodies": [block, lid]}
        extrude.make(block, [(sketch, "InternalFace1")], options, "Through")
    elif kind == "a Box that cuts":
        plane = [o for o in block.Origin.OriginFeatures if o.Role == "XY_Plane"][0]
        size = {"x": 6, "y": 6, "length": 5, "width": 5, "height": 40}
        primitives.make("box", (plane, ""), dict(size, operation="cut", bodies=[block, lid]))
    elif kind == "a Hole":  # (from below)
        down = [(f.CenterOfMass.z, "Face%d" % (i + 1)) for i, f in enumerate(box.Shape.Faces)]
        step = hole.make_single(block, box, min(down)[1], V(10, 10, 0), {"extent": "all", "diameter": 4.0})
        doc.recompute()
        hole_bodies.cut(step, [block, lid])
    elif kind == "a Mirror":
        side = [o for o in block.Origin.OriginFeatures if o.Role == "YZ_Plane"][0]
        options = {"pattern_type": "bodies", "operation": "join", "objects": [(block, ""), (lid, "")]}
        pattern.build("mirror", dict(options, plane=(side, "")))
    elif kind == "a Join":
        options = {"operation": "join", "distance": 1.0, "bodies": [block, lid]}
        extrude.make(block, [(box, _top_face(box.Shape))], options, "Joined")
    doc.recompute()


def _placed(body):
    """[volume, box] of a body as its component has it."""
    from fission180 import shape_box

    box = shape_box.plain(body.Shape)
    sides = (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)
    return [round(x, 5) + 0.0 for x in (body.Shape.Volume,) + sides]


def shared_steps():
    from fission180 import components, instances, split, stood, timeline_ops

    turned = App.Placement(V(0, 70, 5), App.Rotation(V(0, 0, 1), 90))
    for kind in ("a cut", "a Hole", "a Box that cuts", "a Mirror", "a Join", "a split"):
        for at, holder_at in (((0, 0, 0), App.Placement()), ((50, 10, 0), App.Placement()), ((3, 0, 0), turned)):
            what = "%s, body at %s, component at %s" % (kind, at, tuple(holder_at.Base))
            doc = App.newDocument("Shared")
            holder = components.new_component(doc, "Holder")
            holder.Placement = holder_at
            block = _box(doc, holder, "Block", (20, 20, 10), at)
            doc.recompute()
            if kind == "a split":  # the piece goes into a component of its own
                step = split.build({"body": block, "tool": (_middle(doc, block), "")})
                doc.recompute()
                part, lid = components.new_component(doc, "Lid"), split.piece_bodies(step)[0]
                components.place(lid, part)
                doc.recompute()
            else:
                part = components.new_component(doc, "Lid")
                lid = components.new_body_in(doc, part, "LidBody")
                lid.Placement = block.getGlobalPlacement().multiply(App.Placement(V(0, 0, 10), App.Rotation()))
                plate = lid.newObject("PartDesign::AdditiveBox", "LidBox")
                plate.Length, plate.Width, plate.Height = 20, 20, 2
                doc.recompute()
                _shared(kind, doc, block, lid)
            timeline_ops.settle(doc)
            source, watched = (holder, block) if kind == "a Join" else (part, lid)
            wanted = _placed(watched)
            size = {"a cut": 728, "a Hole": 800 - 8 * math.pi, "a Box that cuts": 750, "a Mirror": 1600}
            size.update({"a Join": 4800, "a split": 2000})
            check(near(wanted[0], size[kind]), "%s goes through both" % what, wanted[0])
            noted = [o for o in doc.Objects if stood.NOTE in o.PropertiesList]
            check(not noted, "... only a copy remembers where it was")
            copy, made = _paste(doc, source)
            timeline_ops.settle(doc)
            twin = components.bodies_in(doc, copy)[components.bodies_in(doc, source).index(watched)]
            check(_placed(twin) == wanted, "... the copy has it", (_placed(twin), wanted))
            check(not instances.not_alike(source, copy), "... and is like its original")
            if kind == "a Join":
                continue  # (a Combine takes the other body where it stands now: the original does so too)
            copy.Placement = App.Placement(V(0, 0, 300), App.Rotation(V(1, 0, 0), 30)).multiply(copy.Placement)
            there = {o.Name for o in doc.Objects}
            for obj in [o for o in made if o.Name in there]:
                obj.touch()
            timeline_ops.recompute(doc)
            check(_placed(twin) == wanted, "... moved and computed again too", (_placed(twin), wanted))
            third = _paste(doc, copy)[0]
            timeline_ops.settle(doc)
            last = components.bodies_in(doc, third)[components.bodies_in(doc, copy).index(twin)]
            check(_placed(last) == wanted, "... and a copy of the copy", (_placed(last), wanted))


def _middle(doc, body):
    """A plane across the middle of `body`, in it."""
    plane = body.newObject("PartDesign::Plane", "Middle")
    side = [o for o in body.Origin.OriginFeatures if o.Role == "YZ_Plane"][0]
    plane.AttachmentSupport = [(side, "")]
    plane.MapMode = "FlatFace"
    plane.AttachmentOffset.Base = V(0, 0, 10)
    doc.recompute()
    return plane


def told():
    from fission180 import components, instances, timeline_ops

    doc = App.newDocument("Told")
    rig, plate, _pin, _cut = _rig(doc)
    timeline_ops.settle(doc)
    copy, _made = _paste(doc, rig)
    timeline_ops.settle(doc)
    check(instances.not_alike(rig, copy) == [], "a copy like its original", instances.not_alike(rig, copy))
    mine = components.bodies_in(doc, copy)[0]
    was = mine.Placement.Base
    mine.Placement.Base = was + V(3, 0, 0)
    said = instances.not_alike(rig, copy)
    check(said == [mine.Label], "one of its bodies lies 3 mm off", said)
    mine.Placement.Base = was
    check(instances.not_alike(rig, copy) == [], "... and is back", instances.not_alike(rig, copy))
    [o for o in mine.Group if getattr(o, "Fission180Type", "") == "Combine"][0].Suppressed = True
    timeline_ops.recompute(doc)
    check(mine.Shape.Volume > plate.Shape.Volume, "its hole is gone", mine.Shape.Volume)
    check(instances.not_alike(rig, copy) == [mine.Label], "... that is noticed", instances.not_alike(rig, copy))


def still_used():
    import tempfile

    from fission180 import design_sync

    as_now = design_sync._without_what_it_only_uses
    design_sync._without_what_it_only_uses = lambda _sources, everything: (everything, [])  # (until 2026-12-30)
    try:
        with tempfile.TemporaryDirectory(prefix="fission180 paste ") as folder:
            for what in ("copied", "derived"):
                _still_used(what, folder)
    finally:
        design_sync._without_what_it_only_uses = as_now
    _leftover()


def _still_used(what, folder):
    from fission180 import components, move, timeline_ops

    doc = App.newDocument("StillUsed")
    holder = components.new_component(doc, "Holder")
    block = _box(doc, holder, "Block", (20, 20, 10), (0, 0, 0))
    other = _box(doc, components.new_component(doc, "Far"), "Other", (5, 5, 5), (100, 0, 0))
    size = doc.addObject("App::VarSet", "Sizes")
    size.addProperty("App::PropertyLength", "Wide")
    size.Wide = 20
    block.Group[0].setExpression("Length", "Sizes.Wide")
    doc.recompute()
    if what == "copied":
        move.build({"bodies": [block], "copy": True, "dz": 30.0})
        doc.recompute()
        under = [b for b in components.bodies_in(doc, holder) if b is not block][0]
    else:
        under = _derived_block(doc, folder)
    part, lid = _lid_on(doc, under)
    check(near(lid.Shape.Volume, 800), "a lid on a %s body" % what, lid.Shape.Volume)
    copy, made = _paste(doc, part)
    check(len(_loose(doc, made)) > 1, "... whose copy brings steps along, as it did", _loose(doc, made))
    timeline_ops.settle(doc)
    pasted = components.bodies_in(doc, copy)[0]
    check(near(pasted.Shape.Volume, 800), "... its copy is as big", pasted.Shape.Volume)
    check(not _in_error(doc), "... with no step in error", _in_error(doc))
    _delete_as_the_browser(doc, other)
    check(other not in doc.Objects, "another body is deleted")
    check(not _in_error(doc), "... no step is in error (%s)" % what, _in_error(doc))
    check(near(pasted.Shape.Volume, 800), "... the copy stays as big", pasted.Shape.Volume)
    if what == "copied":
        for sizes in [o for o in doc.Objects if "Wide" in o.PropertiesList]:
            sizes.Wide = 24
        timeline_ops.recompute(doc)
        check(near(lid.Shape.Volume, 960), "the block wider: the first lid follows", lid.Shape.Volume)
        check(near(pasted.Shape.Volume, 960), "... and its copy does", pasted.Shape.Volume)


def _leftover():
    from fission180 import bodies, components, delete, move

    for how in ("Delete", "FreeCAD's own Delete"):
        doc = App.newDocument("Leftover")
        holder = components.new_component(doc, "Holder")
        block = _box(doc, holder, "Block", (20, 20, 10), (0, 0, 0))
        doc.recompute()
        move.build({"bodies": [block], "copy": True, "dz": 30.0})
        doc.recompute()
        copied = [b for b in components.bodies_in(doc, holder) if b is not block][0]
        steps = [o for o in doc.Objects if move.is_copy(o)]
        check(len(steps) == 1, "a copied body has one copy step", steps)
        # (what only has it in its list does not keep it)
        doc.addObject("App::DocumentObjectGroup", "Folder").addObject(steps[0])
        if how == "Delete":
            _delete_as_the_browser(doc, copied)
        else:
            bodies.remove_body(copied)
            delete.remove_orphans(doc)
        left = [o.Name for o in doc.Objects if move.is_copy(o)]
        check(not left, "a copied body deleted takes its copy step with it (%s)" % how, left)


CASES = (independent, outside, origins, texts, in_order, old_copies, marker_as_before, kept, on_a_face, worked_on)
CASES += (others_steps, shared_steps, still_used, told, not_kept)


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
