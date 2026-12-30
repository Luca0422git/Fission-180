# SPDX-License-Identifier: LGPL-2.1-or-later
"""Undo and Redo in a design with a joint, or after a click on an eye, build nothing again (real FreeCAD, no window; run by
Fission180Tests/unit/test_picks_renumbered_freecad.py). Prints "undo joint check BAD <what>" for every
failed check and "undo joint check done <n>" at the end.

A joint has no shape: a change of a part under one left it out of date after the Undo, and the whole
design was built again for it (two minutes for a design of 39 bodies, found 2026-12-24). What a joint
works out is in its own values, and the Undo puts those back. A component is marked as changed when something
in it is shown or hidden (FreeCAD does it): nothing is to be built for that either.
"""

import FreeCAD as App
import Part

from Fission180Tests.headless.assembly_hunt_check import boxes, joined, step

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("\nundo joint check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _looks(doc):
    """Where every part stands, how large it is, and where the joints meet."""
    out = {}
    for obj in doc.Objects:
        for name in ("Placement", "Placement1", "Placement2"):
            if name in obj.PropertiesList:
                place = getattr(obj, name)
                out[obj.Name, name] = [round(x, 6) for x in tuple(place.Base) + tuple(place.Rotation.getYawPitchRoll())]
        if "Shape" in obj.PropertiesList and not obj.Shape.isNull():
            out[obj.Name, "size"] = round(obj.Shape.Volume, 6)
    return out


def _differ(one, other):
    return {k: (one.get(k), other.get(k)) for k in set(one) | set(other) if one.get(k) != other.get(k)}


def _go(doc, tool, want, what):
    """Undo or redo as an AI app does it: the design as it was (`want`), nothing built again, and nothing
    that a rebuild of everything would still change."""
    from fission180 import undo_fast
    from fission180.ai import headless

    before = undo_fast.stats["rebuilt"]
    said = headless.call(tool, {}, headless.HeadlessHost())
    now = _looks(doc)
    _print(not said["is_error"] and now == want, "%s %s: as it was" % (tool, what), (said["text"][:200], _differ(now, want)))
    _print(undo_fast.stats["rebuilt"] == before, "%s %s: nothing built again" % (tool, what))
    left = [o.Name for o in doc.Objects if "Touched" in o.State or "Invalid" in o.State]
    _print(not left, "%s %s: nothing left to compute" % (tool, what), left)


def eyes():
    """A part in a component is hidden or shown, then a change of the part is undone."""
    from fission180 import components, undo_fast

    doc = App.newDocument("Eyes")
    doc.UndoMode = 1
    part = components.new_component(doc, "Lid")
    body = components.new_body_in(doc, part, "Plate")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    other = components.new_body_in(doc, part, "Knob")
    other.newObject("PartDesign::AdditiveBox", "KnobBox")
    doc.recompute()
    first = _looks(doc)

    def longer():
        with step(doc, "longer"):
            box.Length = 25

    other.Visibility = False
    _print("Touched" in part.State, "FreeCAD marks the component for a hidden part", part.State)
    longer()
    second = _looks(doc)
    _print(_differ(first, second), "the longer part is another one")
    _go(doc, "undo", first, "after a part was hidden")
    _print(not other.Visibility, "...and it is still hidden")
    other.Visibility = True
    before = undo_fast.stats["rebuilt"]
    doc.redo()
    fast = undo_fast.settle_without_rebuild(doc)
    _print(fast and undo_fast.stats["rebuilt"] == before and _looks(doc) == second, "redo after an eye was clicked: nothing built again")
    _print("Touched" not in part.State, "...and the component is not left marked as changed", part.State)
    other.Visibility = False
    _print(undo_fast.settle_without_rebuild(doc), "an eye that follows a moment later is nothing to build either")
    _print("Touched" not in part.State, "...nor does it stay marked", part.State)
    other.Visibility = True
    # a component moved and not computed is another matter
    doc.recompute()
    part.Placement.Base = App.Vector(5, 0, 0)
    other.Visibility = False
    longer()
    box.Length = 25
    doc.recompute()
    with step(doc, "wider"):
        box.Width = 33
    part.Placement.Base = App.Vector(9, 0, 0)
    doc.undo()
    _print(not undo_fast.settle_without_rebuild(doc), "a component moved outside the step still counts")
    doc.recompute()
    _print(box.Width.Value == 10 and abs(body.Shape.Volume - 2500) < 1e-6, "...and the Undo is right", body.Shape.Volume)
    App.closeDocument(doc.Name)


def deleted():
    """A component with joints and a rigid group's locks on it is deleted. FreeCAD empties what a joint points at as it
    goes, and each was worked out for each of its two ends. The group's locks were made anew for the body and once more
    for the component, and all joints were looked through for each step of the body."""
    from fission180 import components, joints, undo_fast

    doc, (foot, far) = boxes(2)
    lid = components.new_component(doc, "Lid")
    body = components.new_body_in(doc, lid, "Plate")
    for name, size in (("Box", 10), ("Rib", 14), ("Knob", 18)):
        made = body.newObject("PartDesign::AdditiveBox", name)
        made.Length = size
    doc.recompute()
    box = made
    joint = joints.create_as_built_joint(doc, "rigid", lid, foot)
    at = joints.Pick(body, lid, "Face6")
    slot = joints.create_as_built_joint(doc, "pinslot", lid, foot, at, joints.snap_candidates(at)[0])
    group = joints.create_rigid_group(doc, [lid, foot, far])
    stays = joints.create_as_built_joint(doc, "rigid", foot, far)
    doc.recompute()
    joints.solve(doc)
    doc.recompute()
    doc.clearUndos()
    first = _looks(doc)
    count, asked = _Computed(), {}
    gone = {o.ID for of in (joint, slot, group) for o in [of] + joints.helpers_of(of) if o is not group}
    names = "reroot", "rebuild_rigid_group", "remove_joints_of"
    own = {name: getattr(joints, name) for name in names}

    def counted(name):
        def work(*args, **more):
            asked[name] = asked.get(name, 0) + 1
            return own[name](*args, **more)

        return work

    for name in names:
        setattr(joints, name, counted(name))
    try:
        count.of(lambda: components.remove(doc, lid))
    finally:
        for name in names:
            setattr(joints, name, own[name])
    kept = {o.Name for o in joints.joints(doc)}
    _print(kept == {stays.Name} and doc.getObject("Plate") is None, "its joints go with a component", kept)
    _print(len(gone) >= 5 and not gone & count.ids, "a joint is not worked out on its way out", (gone, count.ids))
    _print(asked.get("rebuild_rigid_group") == 1, "the group's locks are made anew once", asked)
    _print(asked.get("reroot", 0) <= 1, "the other joints are looked at once", asked)
    _print(asked.get("remove_joints_of", 9) <= 3, "...and not for each step of the body", asked)  # (it, its body, itself)
    _print([m.Name for m in group.Members] == [foot.Name, far.Name], "the rigid group has the other two", group.Members)
    doc.undo()
    undo_fast.settle_without_rebuild(doc)
    _print(_looks(doc) == first, "undo: all of them stand as they did", _differ(_looks(doc), first))
    _print(not joints._BARE and not joints._GOING, "nothing stays marked", (joints._BARE, joints._GOING))
    joint = doc.getObject(joint.Name)
    found = count.of(lambda: setattr(joint, "Reference1", (lid, ["Plate.Face1", "Plate.Vertex1"])))
    _print(found == [joint.Name], "a joint put on another face is worked out", found)
    box.Length = 25
    found = count.of(doc.recompute)
    _print({joint.Name, slot.Name} <= set(found), "a longer part has its joints computed", found)
    App.closeDocument(doc.Name)


class _Computed:
    """The names of the objects computed while it watches."""

    def __init__(self):
        self.names, self.ids = [], set()

    def slotRecomputedObject(self, obj):
        self.names.append(obj.Name)
        self.ids.add(obj.ID)

    def of(self, work):
        self.names, self.ids = [], set()
        App.addDocumentObserver(self)
        try:
            work()
        finally:
            App.removeDocumentObserver(self)
        return sorted(self.names)


def eyes_at_rest():
    """An eye or Isolate, then the next step: FreeCAD computed the component with everything on it (a joint moves
    the next component, and so on). What takes a whole component as one shape still follows its eyes."""
    from fission180 import components, joints, undo_fast

    doc, (foot,) = boxes(1)
    outer = components.new_component(doc, "Outer")
    lid = components.new_component(doc, "Lid", parent=outer)
    bodies = [components.new_body_in(doc, lid, name) for name in ("Plate", "Knob")]
    box, knob = (body.newObject("PartDesign::AdditiveBox", body.Name + "Box") for body in bodies)
    doc.recompute()
    first = joints.create_as_built_joint(doc, "rigid", lid, foot)
    doc.recompute()
    joints.solve(doc)
    doc.recompute()
    count = _Computed()

    def compute():  # (FreeCAD says that a recompute begins only where there is a window)
        undo_fast._observer["app"].slotBeforeRecomputeDocument(doc)
        doc.recompute()

    def longer(size):
        box.Length = size
        compute()

    def click(shown):
        bodies[1].Visibility = shown
        _print("Touched" in lid.State, "FreeCAD marks the component for an eye", lid.State)

    alone = count.of(lambda: longer(20))
    _print(first.Name in alone, "a longer part has its joint computed", alone)
    click(False)
    found = count.of(compute)
    _print(not found, "nothing is computed for an eye alone", found)
    _print(not [o.Name for o in doc.Objects if "Touched" in o.State], "...and nothing is left to compute")
    click(True)
    found = count.of(lambda: longer(30))
    _print(found == alone, "the next step computes what it does without the eye", (found, alone))
    # moved as well, or left waiting: computed as ever
    click(False)
    lid.Placement.Base = App.Vector(0, 0, 3)
    found = count.of(compute)
    _print(lid.Name in found and first.Name in found, "a component moved as well is computed, with its joint", found)
    undo_fast.ledger(doc.Name).waiting = {lid.Name}
    click(True)
    found = count.of(compute)
    _print(lid.Name in found and first.Name in found, "a component a stopped recompute left is computed", found)
    _print(not undo_fast.ledger(doc.Name).waiting, "...and waits no more")
    # the shape FreeCAD keeps of a component around it
    size = Part.getShape(outer).Volume
    click(False)
    compute()
    small = Part.getShape(outer).Volume
    without = abs(size - small - knob.Shape.Volume) < 1e-6
    _print(without, "the shape of the component around it is without it", (size, small))
    click(True)
    compute()
    _print(abs(Part.getShape(outer).Volume - size) < 1e-6, "...and with it again", Part.getShape(outer).Volume)
    # something made from the whole component around it follows
    whole = doc.addObject("PartDesign::SubShapeBinder", "Whole")
    whole.Support = [(outer, ("",))]
    compute()
    size = whole.Shape.Volume
    click(False)
    found = count.of(compute)
    _print(whole.Name in found and abs(size - whole.Shape.Volume - knob.Shape.Volume) < 1e-6,
           "what is made from a whole component follows its eyes", (found, size, whole.Shape.Volume))  # fmt: skip
    click(True)
    compute()
    _print(abs(whole.Shape.Volume - size) < 1e-6, "...and back", whole.Shape.Volume)
    App.closeDocument(doc.Name)


def red():
    """A design with a step in error: an undo beside it builds nothing, one under it does."""
    from fission180 import components, undo_fast

    doc = App.newDocument("Red")
    doc.UndoMode = 1
    root = components.new_component(doc, "Lid")
    good, bad = (components.new_body_in(doc, root, name) for name in ("Plate", "Knob"))
    box = good.newObject("PartDesign::AdditiveBox", "Box")
    knob = bad.newObject("PartDesign::AdditiveBox", "KnobBox")
    doc.recompute()
    fillet = bad.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (knob, ["Edge1"])
    fillet.Radius = 2

    def settled():
        doc.recompute()
        for obj in doc.Objects:  # (as timeline_ops.settle leaves it: the step in error waits for a change)
            obj.purgeTouched()

    def edit(what, change):
        with step(doc, what):
            change()
            settled()

    def back(tool, what, fast):
        before = dict(undo_fast.stats)
        getattr(doc, tool)()
        took = undo_fast.settle_without_rebuild(doc)
        _print(took == fast and undo_fast.stats["skipped"] - before["skipped"] == int(fast),
               "%s %s: %s" % (tool, what, "nothing built again" if fast else "built again"), took)  # fmt: skip
        if not took:
            settled()

    settled()
    edit("the fillet too large", lambda: setattr(fillet, "Radius", 60))
    _print("Invalid" in fillet.State, "the fillet is in error", fillet.State)
    edit("the plate longer", lambda: setattr(box, "Length", 25))
    fillet.AddSubShape = Part.Shape()  # (the failed step is settled a moment after the change)
    fillet.purgeTouched()
    back("undo", "beside a step in error", True)
    _print(box.Length.Value == 10 and abs(good.Shape.Volume - 1000) < 1e-6, "...and the plate is as it was")
    _print("Invalid" in fillet.State, "...and the fillet is still in error")
    back("redo", "beside a step in error", True)
    _print(abs(good.Shape.Volume - 2500) < 1e-6, "...and the plate is longer again")
    edit("the knob under the fillet longer", lambda: setattr(knob, "Length", 25))
    back("undo", "under a step in error", True)  # (it failed on this knob before: it does again)
    _print(knob.Length.Value == 10 and abs(knob.Shape.Volume - 1000) < 1e-6, "...the knob is as it was", knob.Shape.Volume)
    _print("Invalid" in fillet.State, "...and the fillet is still in error", fillet.State)
    back("undo", "older than that one", True)
    back("undo", "what broke the fillet", True)  # (the fillet is computed by itself: undo_fast._errors_right)
    _print("Invalid" not in fillet.State and fillet.Radius.Value == 2, "...and the fillet is right again", fillet.State)
    back("redo", "what broke the fillet", True)
    _print("Invalid" in fillet.State, "...and it is in error again", fillet.State)
    App.closeDocument(doc.Name)


class _Holder:
    def execute(self, obj):
        pass


class _Told:
    def execute(self, obj):
        """Its values are all there is."""


class _Works:
    def execute(self, obj):
        obj.Label2 = "computed"


def holders():
    """What computes nothing is no reason to build the design again: a motion study beside a part deleted and undone."""
    from fission180 import joints, undo_fast

    doc = App.newDocument("Holders")
    doc.UndoMode = 1
    obj = doc.addObject("App::FeaturePython", "Holder")
    for proxy, nothing in ((None, True), (_Holder(), True), (_Told(), True), (_Works(), False)):
        obj.Proxy = proxy
        _print(undo_fast.only_values(obj) == nothing, "%s computes nothing: %s" % (type(proxy).__name__, nothing))
    linked = doc.addObject("App::FeaturePython", "Linked")
    linked.addExtension("App::LinkExtensionPython")
    _print(not undo_fast.only_values(linked), "a link shows a shape")
    for name in (obj.Name, linked.Name):
        doc.removeObject(name)
    box = doc.addObject("Part::Box", "Box")
    study = joints.create_motion_study(doc, {"keys": {}})
    name = study.Name
    doc.recompute()
    with step(doc, "Delete"):
        doc.removeObject(name)
        box.Length = 20
        doc.recompute()
    doc.undo()
    _print(undo_fast.settle_without_rebuild(doc), "a motion study back: nothing built")
    _print(doc.getObject(name) is not None and abs(box.Shape.Volume - 1000) < 1e-6, "...and the part as it was")
    App.closeDocument(doc.Name)


def around_red():
    """A step in error in a component with a joint: FreeCAD leaves the component out of the recompute, and it stayed
    marked as changed for good. Every later step and every Undo then computed it with all that hangs on it."""
    from fission180 import components, joints, timeline_ops, undo_fast

    doc, (foot, aside) = boxes(2)
    lid = components.new_component(doc, "Lid")
    cover, plate = (components.new_body_in(doc, lid, name) for name in ("Cover", "Plate"))
    block, slab = (body.newObject("PartDesign::AdditiveBox", body.Name + "Box") for body in (cover, plate))
    doc.recompute()
    tie = joints.create_as_built_joint(doc, "rigid", lid, foot)
    rounding = cover.newObject("PartDesign::Fillet", "Rounding")
    rounding.Base, rounding.Radius = (block, ["Edge1"]), 500.0
    count = _Computed()

    def edit(change):
        with step(doc, "an edit"):
            change()
            timeline_ops.recompute(doc)
        timeline_ops.settle(doc)  # (as the window does, a moment later)

    def longer(obj, size):
        edit(lambda: setattr(obj, "Length", size))

    def marked():
        return [o.Name for o in doc.Objects if "Touched" in o.State]

    edit(lambda: [obj.touch() for obj in doc.Objects])
    _print("Invalid" in rounding.State, "the rounding is in error", rounding.State)
    _print("Touched" not in lid.State, "Compute All leaves no mark on the component around a step in error", lid.State)
    longer(aside, 31)  # (the step in error is tried a last time, and rests)
    longer(aside, 32)  # (what FreeCAD left out behind it is computed)
    _print(not marked(), "nothing waits any more", marked())
    found = count.of(lambda: longer(aside, 33))
    _print(set(found) == {aside.Name}, "a part beside it is computed alone", found)

    def back():
        doc.undo()
        _print(undo_fast.settle_without_rebuild(doc), "its Undo builds nothing again")

    found = count.of(back)
    _print(not found and aside.Length.Value == 32, "...and computes nothing", found)
    # another body of that component
    longer(slab, 25)
    size = Part.getShape(lid).Volume
    _print("Touched" not in lid.State and abs(size - plate.Shape.Volume - cover.Shape.Volume) < 1e-6,
           "a longer body beside the step in error is in the shape of its component", (lid.State, size))  # fmt: skip

    # moved in the same step: its joint waits for it, so it stays marked
    def moved():
        lid.Placement.Base = lid.Placement.Base + App.Vector(0, 0, 3)
        block.Length = 26

    edit(moved)
    _print("Touched" in lid.State, "a component moved as well stays marked", lid.State)
    longer(aside, 34)
    found = count.of(lambda: longer(aside, 35))
    _print(tie.Name in found and "Touched" not in lid.State, "...until its joint is computed", (found, lid.State))
    # something made from the whole component
    whole = doc.addObject("PartDesign::SubShapeBinder", "Whole")
    whole.Support = [(lid, ("",))]
    for size in (27, 28):
        edit(lambda: [setattr(block, "Length", size), setattr(slab, "Length", size)])
        _print("Touched" in lid.State, "a component that something takes as one shape stays marked", lid.State)
        longer(aside, size)
        longer(aside, size + 0.5)
        want = Part.getShape(lid).Volume
        _print(abs(whole.Shape.Volume - want) < 1e-6, "...and that follows it", (whole.Shape.Volume, want))
    App.closeDocument(doc.Name)


def beside_red():
    """A body with a step in error, and a cut and an Interference made of it. FreeCAD leaves those two out of the
    recompute, so the timeline computes them once the undo step has ended: Undo and Redo compute them again,
    and build nothing else (the first Ctrl+Z after an opening built a whole assembly again, 2026-12-29)."""
    from fission180 import analysis, timeline_ops, undo_fast

    doc = App.newDocument("BesideRed")
    doc.UndoMode = 1
    try:
        body = doc.addObject("PartDesign::Body", "Cover")
        block = body.newObject("PartDesign::AdditiveBox", "Block")
        block.Length = block.Width = block.Height = 20
        rounding = body.newObject("PartDesign::Fillet", "Rounding")
        rounding.Base, rounding.Radius = (block, ["Edge1"]), 500.0
        other = doc.addObject("Part::Box", "Other")
        other.Length = other.Width = other.Height = 10
        other.Placement.Base = App.Vector(15, 5, 5)
        cut = doc.addObject("Part::Cut", "Cutaway")
        cut.Base, cut.Tool = body, other
        doc.recompute()
        timeline_ops.settle(doc)
        shared = analysis.make_interference(doc, [body, other])
        doc.recompute()
        timeline_ops.settle(doc)

        def looks():
            return _looks(doc), list(shared.Results)

        seen = [looks()]
        for length in (24, 28):
            with step(doc, "longer"):
                block.Length = length
                doc.recompute()
            timeline_ops.settle(doc)  # (as the window does, a moment later)
            seen.append(looks())
        _print("Invalid" in rounding.State, "the rounding is in error")
        _print(len({one[0]["Cutaway", "size"] for one in seen}) == 3, "the cut follows its body", seen)
        for go, want in ((doc.undo, 1), (doc.undo, 0), (doc.redo, 1), (doc.redo, 2), (doc.undo, 1)):
            before = dict(undo_fast.stats)
            go()
            fast = undo_fast.settle_without_rebuild(doc)
            _print(fast and undo_fast.stats["rebuilt"] == before["rebuilt"], "%s beside a step in error: no rebuild" % go.__name__)
            _print(looks() == seen[want], "%s beside a step in error: all of it as it was" % go.__name__, (looks(), seen[want]))
    finally:
        App.closeDocument(doc.Name)


def copies_without_their_original():
    """The body a linked copy repeats is deleted: the copy loses its link and keeps its shape. Undo and Redo of that
    build nothing again (the whole design was built, for a few copies beside what was deleted; 2026-12-29)."""
    from fission180 import components, instances, timeline_ops, undo_fast

    doc = App.newDocument("Copies")
    doc.UndoMode = 1
    try:
        arm = components.new_component(doc, "Arm")
        bodies = [components.new_body_in(doc, arm, name) for name in ("Plate", "Knob")]
        for body in bodies:
            body.newObject("PartDesign::AdditiveBox", "Box")
        doc.recompute()
        copy = instances.make_instance(arm, placement=App.Placement(App.Vector(0, 50, 0), App.Rotation()))
        doc.recompute()
        feature = next(f for f, _body in instances.copy_features(copy) if f.Source is bodies[0])
        first, plate = _looks(doc), bodies[0].Name
        with step(doc, "Delete"):
            timeline_ops.delete_bodies(doc, [plate], transaction=False)
            doc.recompute()
        second = _looks(doc)
        _print(doc.getObject(plate) is None and feature.Source is None and abs(feature.Shape.Volume - 1000) < 1e-6,
               "the original is gone, its copy is not")  # fmt: skip
        for go, want in ((doc.undo, first), (doc.redo, second), (doc.undo, first)):
            before = undo_fast.stats["rebuilt"]
            go()
            _print("Touched" in feature.State, "%s: FreeCAD marks the copy" % go.__name__, feature.State)
            fast = undo_fast.settle_without_rebuild(doc)
            what = "%s of the original's deletion" % go.__name__
            _print(fast and undo_fast.stats["rebuilt"] == before, what + ": nothing built again")
            _print(_looks(doc) == want, what + ": all as it was", _differ(_looks(doc), want))
        _print(feature.Source is not None and instances._up_to_date(feature), "...and the copy follows its original again")
        # a copy given another shape since, however quietly: no Undo of what was before has the old one
        doc.redo()
        undo_fast.settle_without_rebuild(doc)
        with undo_fast.uncounted(feature):
            feature.Shape = Part.makeBox(1, 1, 1)
        feature.purgeTouched()
        doc.undo()
        _print(not undo_fast.settle_without_rebuild(doc), "a copy with another shape since is built again")
        doc.recompute()
        _print(_looks(doc) == first, "...and is right", _differ(_looks(doc), first))
    finally:
        App.closeDocument(doc.Name)


def a_corner_gone():
    """A change takes the corner an as-built joint names, and leaves a step in error with another step behind it. The
    joint finds another corner a moment later: only the joint is computed then, and the Undo builds nothing. (The whole
    design was computed for it, outside the undo step: what stood behind the step in error was built a second time, and
    again by the Undo.)"""
    from fission180 import components, delete, joints, joints_ui, timeline_ops, undo_fast

    doc = App.newDocument("Corner")
    doc.UndoMode = 1
    built, whole = [], []

    class Built:
        def slotRecomputedObject(self, obj):
            built.append(obj)

        def slotRecomputedDocument(self, one):
            whole.append(one.Name)

    watch = Built()
    try:
        parts = [components.new_component(doc, name) for name in ("Case", "Lid")]
        case, lid = (components.new_body_in(doc, part, name) for part, name in zip(parts, ("Shell", "Cap")))
        box = case.newObject("PartDesign::AdditiveBox", "Box")
        lid.newObject("PartDesign::AdditiveBox", "CapBox")
        doc.recompute()
        sketch = case.newObject("Sketcher::SketchObject", "Outline")
        points = [App.Vector(12, 0, 0), App.Vector(16, 0, 0), App.Vector(16, 5, 0), App.Vector(5, 5, 0)]
        for a, b in zip(points, points[1:] + points[:1]):
            sketch.addGeometry(Part.LineSegment(a, b))
        wing = case.newObject("PartDesign::Pad", "Wing")
        wing.Profile, wing.Length = sketch, 4
        doc.recompute()
        knob = case.newObject("PartDesign::AdditiveBox", "Knob")
        knob.Length = knob.Width = knob.Height = 3
        knob.Placement.Base = App.Vector(4, 4, 10)
        doc.recompute()
        joint = joints.create_as_built_joint(doc, "rigid", *parts)
        prop = "Reference1" if joint.Reference1[0] is parts[0] else "Reference2"
        last = "%s.%s.Vertex%d" % (case.Name, case.Tip.Name, len(case.Shape.Vertexes))
        setattr(joint, prop, [parts[0], [last, last]])
        doc.recompute()
        timeline_ops.settle(doc)
        look = joints_ui.Watch()
        look._run(doc.Name)  # (as the window does, a moment after each compute)
        doc.recompute()
        first = _looks(doc)
        _print(getattr(joint, prop)[1][0] == last, "the joint names the last corner of its part", getattr(joint, prop))
        delete.run(doc, delete.plan([(sketch, "")]))
        _print("Invalid" in wing.State and "Invalid" not in knob.State, "a step in error, and one behind it", wing.State)
        App.addDocumentObserver(watch)
        look._run(doc.Name)
        App.removeDocumentObserver(watch)
        _print(getattr(joint, prop)[1][0] != last, "the joint found another corner", getattr(joint, prop))
        _print(not whole, "...without the whole design computed", whole)
        shaped = [o.Name for o in built if o.isDerivedFrom("PartDesign::Feature") or o is case or o is lid]
        _print(not shaped, "...and no step is built for it", shaped)
        _print(not joints.lost_reference(joint) and "Touched" not in joint.State, "...the joint is worked out", joint.State)
        before = undo_fast.stats["rebuilt"]
        doc.undo()
        fast = undo_fast.settle_without_rebuild(doc)
        _print(fast and undo_fast.stats["rebuilt"] == before, "the Undo builds nothing again", undo_fast.touched(doc))
        _print(_looks(doc) == first, "...and all is as it was", _differ(_looks(doc), first))
        # something that reads a joint is computed as well: a formula somebody typed
        reader = doc.addObject("App::VarSet", "Reader")
        reader.addProperty("App::PropertyFloat", "Angle")
        reader.setExpression("Angle", "%s.Placement1.Rotation.Angle" % joint.Name)
        doc.recompute()
        _print(reader in joint.InList and joints_ui._worked_out([joint], set()) is False, "a formula reads the joint: all is computed")
    finally:
        App.closeDocument(doc.Name)


def new_body():
    """The undo and the redo of a new body build nothing again."""
    from fission180 import undo_fast

    doc = App.newDocument("NewBody")
    doc.UndoMode = 1
    old = doc.addObject("PartDesign::Body", "Old")
    old.newObject("PartDesign::AdditiveBox", "OldBox")
    assembly = doc.addObject("Assembly::AssemblyObject", "Assembly")
    doc.recompute()
    assembly.touch()  # (FreeCAD leaves what holds the joints marked as changed at times)
    with step(doc, "new body"):
        body = doc.addObject("PartDesign::Body", "New")
        body.newObject("PartDesign::AdditiveBox", "NewBox")
        doc.recompute()
    want = _looks(doc)
    for tool in ("undo", "redo", "undo", "redo"):
        before = undo_fast.stats["skipped"]
        getattr(doc, tool)()
        fast = undo_fast.settle_without_rebuild(doc)
        _print(fast and undo_fast.stats["skipped"] == before + 1, "%s a new body: nothing built again" % tool, undo_fast.touched(doc))
    _print(_looks(doc) == want, "...and it is as it was", _differ(_looks(doc), want))
    App.closeDocument(doc.Name)


def out_of_date_before(all_along=False):
    """Something was out of date before the change (a file saved so): its undo computes only that again.
    `all_along`: it still is after the change, and the change noted on a body that it was hidden."""
    from fission180 import undo_fast

    doc = App.newDocument("Stale")
    doc.UndoMode = 1
    made = []
    for name in ("Plate", "Knob"):
        body = doc.addObject("PartDesign::Body", name)
        body.addProperty("App::PropertyBool", "Fission180RolledHidden")
        made.append((body, body.newObject("PartDesign::AdditiveBox", name + "Box")))
    part = doc.addObject("App::Part", "Lid")
    joints = doc.addObject("Assembly::AssemblyObject", "Assembly")
    doc.recompute()
    joints.purgeTouched()
    (plate, box), (knob, knob_box) = made
    knob_box.Length = 30  # (not computed)
    with step(doc, "the plate longer"):
        box.Length = 25
        if all_along:
            knob.Fission180RolledHidden = True
            part.Label2 = "seen"
            doc.recompute([box, plate])
            joints.touch()
        else:
            doc.recompute()

    class Built:
        names = []

        def slotRecomputedObject(self, obj):
            self.names.append(obj.Name)

    built = Built()
    App.addDocumentObserver(built)
    try:
        for tool, volume in (("undo", 1000), ("redo", 2500), ("undo", 1000)):
            before = undo_fast.stats["skipped"]
            if all_along:
                part.touch()  # (marked, with no value changed)
            del built.names[:]
            getattr(doc, tool)()
            fast = undo_fast.settle_without_rebuild(doc)
            _print(fast and undo_fast.stats["skipped"] == before + 1, "%s, something was out of date: no rebuild" % tool,
                   undo_fast.ledger(doc.Name).decision)
            _print(not {"Plate", "PlateBox"} & set(built.names), "...the plate is not built again", built.names)
            _print(abs(plate.Shape.Volume - volume) < 1e-6, "...it is as it was", plate.Shape.Volume)
            _print(abs(knob.Shape.Volume - 3000) < 1e-6, "...and what was out of date is right", knob.Shape.Volume)
            left = [o.Name for o in doc.Objects if "Touched" in o.State or "Invalid" in o.State]
            _print(not left, "...and nothing is left to compute", left)
    finally:
        App.removeDocumentObserver(built)
        App.closeDocument(doc.Name)


def edited():
    """An early step is edited from the timeline, the marker rolled to it meanwhile: Cancel, and OK with nothing
    changed, build nothing and leave no undo step. A change is built once, and undone without building."""
    from fission180 import direct, edit_rollback, preview, undo_fast

    doc = App.newDocument("Edited")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    steps = [body.newObject("PartDesign::AdditiveBox", "Step%d" % i) for i in range(4)]
    for i, box in enumerate(steps):
        box.Length = 10 + 5 * i
    direct.settings(doc, create=True)  # (where the marker stands is kept in it)
    doc.recompute()

    class Built:
        names = []

        def slotRecomputedObject(self, obj):
            if obj.isDerivedFrom("PartDesign::Feature"):
                self.names.append(obj.Name)

    def dialog(change=None, abort=False):
        doc.openTransaction("Edit a step")
        edit_rollback._PENDING[doc.Name] = "Step1"
        edit_rollback.take(doc)
        preview.hold(doc)
        del Built.names[:]
        if change is not None:
            steps[1].Width = change
        rolled = body.Tip.Name
        preview.recompute(doc)
        preview.end_transaction(doc, abort=abort)
        if abort:
            preview.recompute(doc)
        return rolled

    built = Built()
    App.addDocumentObserver(built)
    try:
        for again in ("", ", once more"):
            size, count = body.Shape.Volume, doc.UndoCount
            for what, args in (
                ("Cancel", {"abort": True}),
                ("OK with nothing changed", {}),
                ("OK with the same value written", {"change": steps[1].Width}),
            ):
                rolled = dialog(**args)
                _print(rolled == "Step1", "%s%s: the marker stood at the step" % (what, again), rolled)
                _print(not built.names, "...no step is built", built.names)
                now = (body.Tip.Name, body.Shape.Volume, doc.UndoCount)
                _print(now == ("Step3", size, count), "...and all is as it was, the undo list too", now)
                left = [o.Name for o in doc.Objects if "Touched" in o.State or "Invalid" in o.State]
                _print(not left, "...nothing left to compute", left)
            dialog(change=20)
            _print(body.Shape.Volume > size + 1 and "Step3" in built.names, "a change%s is built" % again, built.names)
            _print(doc.UndoCount == count + 1, "...as one undo step", doc.UndoNames)
            dialog(change=30, abort=True)
            _print("Step2" not in built.names and steps[1].Width == 20, "Cancel of a change%s" % again, built.names)
            _print(body.Shape.Volume > size + 1, "...the part is as before the dialog", body.Shape.Volume)
            del built.names[:]
            doc.undo()
            fast = undo_fast.settle_without_rebuild(doc)
            _print(fast and not built.names, "the change%s undone: no step is built" % again, (fast, built.names))
            _print(abs(body.Shape.Volume - size) < 1e-6 and body.Tip.Name == "Step3", "...the part is as it was")
    finally:
        App.removeDocumentObserver(built)
        App.closeDocument(doc.Name)


def lying():
    """An undo asks only the sketches and planes it can have reached to lie on their faces again."""
    from fission180 import undo_fast

    doc = App.newDocument("Lying")
    doc.UndoMode = 1
    made = []
    for i in range(6):
        body = doc.addObject("PartDesign::Body", "Part%d" % i)
        box = body.newObject("PartDesign::AdditiveBox", "Box%d" % i)
        doc.recompute()
        sketch = body.newObject("Sketcher::SketchObject", "On%d" % i)
        sketch.AttachmentSupport = [(box, "Face6")]
        sketch.MapMode = "FlatFace"
        made.append((box, sketch))
    doc.recompute()

    with step(doc, "first"):
        made[0][0].Height = 14
        doc.recompute()
    with step(doc, "higher"):
        made[2][0].Height = 25
        doc.recompute()
    asked, placed = [], []

    class Quiet(set):
        def add(self, key):
            placed.append(key[1])
            set.add(self, key)

    lies = undo_fast._lies

    def looked(sketch):
        asked.append(sketch.Name)
        return lies(sketch)

    was, undo_fast._quiet, undo_fast._lies = undo_fast._quiet, Quiet(), looked
    try:
        doc.undo()
        _print(set(asked) == {"On2"}, "only the sketch on the part that changed is looked at", asked)
        _print(abs(made[2][1].Placement.Base.z - 10) < 1e-9, "...and it lies on its face", made[2][1].Placement)
        del asked[:]
        doc.undo()
        _print(set(asked) == {"On0"} and abs(made[0][1].Placement.Base.z - 10) < 1e-9, "the undo before that: its own sketch", asked)
        doc.redo()
        _print(abs(made[0][1].Placement.Base.z - 14) < 1e-9, "a redo: the sketch lies on its face", made[0][1].Placement)
        # (placed again where it is, a sketch lost steps' links to its areas)
        del asked[:], placed[:]
        undo_fast._LAY.clear()
        undo_fast.lie_on_support(doc)
        _print(len(asked) == 6 and not placed, "a sketch that lies right is left alone", (asked, placed))
        made[0][1].Placement = App.Placement()
        undo_fast.lie_on_support(doc)
        _print(placed == ["On0"] and abs(made[0][1].Placement.Base.z - 14) < 1e-9, "one that does not is placed", placed)
    finally:
        undo_fast._quiet, undo_fast._lies = was, lies
        App.closeDocument(doc.Name)


def main():
    from fission180 import joints, undo_fast
    from fission180.ai import headless

    headless.HeadlessHost()  # (starts what watches over a design, undo_fast too)
    doc, (a, b, c) = boxes(3)
    try:
        with step(doc, "joints"):
            first = joined(doc, "rigid", b, a)
            joined(doc, "slider", c, b)
        joints.solve(doc)
        doc.recompute()
        looks = [_looks(doc)]

        def higher():
            a.Height = 16

        def moved():
            joints.set_offset(first, z=4)

        for what, change in (("a part made higher", higher), ("a joint's offset", moved)):
            with step(doc, what):
                change()
                doc.recompute()
                joints.solve(doc)
            looks.append(_looks(doc))
            _print(_differ(looks[-2], looks[-1]), "%s changes the design" % what)
        _go(doc, "undo", looks[1], "a joint's offset")
        _go(doc, "undo", looks[0], "a part made higher")
        _go(doc, "redo", looks[1], "a part made higher")
        _go(doc, "undo", looks[0], "a part made higher, once more")
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        _print(_looks(doc) == looks[0], "all of it built again gives the same", _differ(_looks(doc), looks[0]))
        with step(doc, "higher again"):  # (the joint still follows its part after all that)
            higher()
            doc.recompute()
            joints.solve(doc)
        _print(_looks(doc) == looks[1], "the same change again gives the same", _differ(_looks(doc), looks[1]))
        _print(undo_fast.stats["skipped"] >= 4, "the fast way was taken", undo_fast.stats)
        # (joints_ui's watch, a moment after the step: the joint finds its faces again, outside the step)
        first.Reference1 = first.Reference1
        first.Placement1 = first.Placement1
        _go(doc, "undo", looks[0], "a part made higher, whose joint was looked after since")
    finally:
        App.closeDocument(doc.Name)
    deleted()
    eyes()
    eyes_at_rest()
    red()
    around_red()
    beside_red()
    holders()
    a_corner_gone()
    new_body()
    copies_without_their_original()
    out_of_date_before()
    out_of_date_before(all_along=True)
    lying()
    edited()
    print("\nundo joint check done %d" % _count[0], flush=True)
