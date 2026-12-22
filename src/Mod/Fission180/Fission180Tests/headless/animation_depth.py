# SPDX-License-Identifier: LGPL-2.1-or-later
"""The ANIMATION workspace in depth, in real FreeCAD without a window; run by
Fission180Tests/unit/test_animation_depth_freecad.py. Prints "animation depth BAD <what>" for
every failed check and "animation depth done <n>" at the end.

The design: a base 100 x 100 x 10 mm at the origin (component Base), a lid of the same size on
top of it (Lid, z 10 to 20), a subassembly Pump at x 200 with two parts of its own, a housing
40 x 40 x 40 and a shaft 10 x 10 x 60 standing on it (z 40 to 100 inside Pump)."""

import os
import tempfile

import FreeCAD as App

from fission180 import animation, bodies, components, design_insert, timeline_ops
from fission180 import animation_core as core
from fission180 import configurations as conf

_count = [0]
V = App.Vector


def check(ok, what, detail=""):
    _count[0] += 1
    print(
        "animation depth %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )


def near(got, wanted, what):
    off = max(abs(a - b) for a, b in zip(got, wanted))
    check(off < 1e-6, what, "%s, not %s" % (tuple(got), tuple(wanted)))


def part(doc, name, size, at, parent=None):
    comp = components.new_component(doc, name, parent)
    body = doc.addObject("PartDesign::Body", name + "Body")
    comp.addObject(body)
    box = body.newObject("PartDesign::AdditiveBox", name + "Box")
    box.Length, box.Width, box.Height = size
    comp.Placement.Base = V(*at)
    return comp


def design(name="AnimationDepth"):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    parts = {"Base": part(doc, "Base", (100, 100, 10), (0, 0, 0))}
    parts["Lid"] = part(doc, "Lid", (100, 100, 10), (0, 0, 10))
    parts["Pump"] = components.new_component(doc, "Pump")
    parts["Pump"].Placement.Base = V(200, 0, 0)
    parts["Housing"] = part(doc, "Housing", (40, 40, 40), (0, 0, 0), parts["Pump"])
    parts["Shaft"] = part(doc, "Shaft", (10, 10, 60), (15, 15, 40), parts["Pump"])
    doc.recompute()
    return doc, parts


def move(doc, board, comp, vector, at):
    animation.change(
        doc,
        "Transform",
        lambda data: core.record_transform(
            animation._board(data, board), comp.Name, vector, (0, 0, 1), 0.0, (0, 0, 0), at
        ),
    )


def place(doc, comp, board, t=None):
    return tuple(animation.placements_at(doc, board, t)[comp.Name].Base)


def per_configuration():
    doc, parts = design()
    lid = parts["Lid"]
    move(doc, "Storyboard1", lid, (0, 0, 50), 2.0)
    conf.create(doc)
    check(animation.storyboards(doc) == ["Storyboard1"], "A: the original keeps its storyboard")
    second = conf.add_rows(doc, 1)[0]
    first = conf.load(doc)["rows"][0]["id"]
    conf.activate(doc, second)
    check(
        animation.storyboards(doc) == [],
        "A: another configuration starts empty",
        animation.storyboards(doc),
    )
    move(doc, "Storyboard1", lid, (0, 0, 9), 1.0)
    near(place(doc, lid, "Storyboard1"), (0, 0, 19), "A: its own move, 10 + 9")
    animation.new_storyboard(doc)
    check(animation.storyboards(doc) == ["Storyboard1", "Storyboard2"], "A: a second of its own")
    conf.activate(doc, first)
    check(
        animation.storyboards(doc) == ["Storyboard1"],
        "A: the original has one still",
        animation.storyboards(doc),
    )
    near(place(doc, lid, "Storyboard1"), (0, 0, 60), "A: with its own move, 10 + 50")
    check(animation.load(doc)["active"] == "Storyboard1", "A: and it is the one shown")
    doc.undo()
    check(
        animation.storyboards(doc) == ["Storyboard1", "Storyboard2"],
        "A: Undo of the switch",
        animation.storyboards(doc),
    )
    check(animation.load(doc)["active"] == "Storyboard2", "A: the one shown there was the second")
    conf.delete_rows(doc, [second])
    text = getattr(animation.store(doc), animation.PROP)
    check(second not in text and "Storyboard2" not in text, "A: a deleted configuration's go", text)
    check(animation.storyboards(doc) == ["Storyboard1"], "A: the original's stay")
    doc.undo()
    check(
        len(animation.storyboards(doc)) == 2,
        "A: Undo of the deletion brings them back",
        animation.storyboards(doc),
    )
    App.closeDocument(doc.Name)


def drawn_per_configuration():
    """An exploded view shows the storyboard of one configuration: it stays as drawn while
    another is active. Heights by hand: the original's lid is moved 100 mm, so its top is at
    10 + 100 + 10 = 120, above the shaft (100); the second configuration hides the lid."""
    from fission180 import drawing, drawing_exploded

    doc, parts = design("AnimationDrawn")
    lid = parts["Lid"]
    move(doc, "Storyboard1", lid, (0, 0, 100), 2.0)
    conf.create(doc)
    eye = conf.add_columns(doc, [conf.aspect_for(doc, "visible", lid)])[0]
    second = conf.add_rows(doc, 1)[0]
    first = conf.load(doc)["rows"][0]["id"]
    conf.set_cell(doc, second, eye, False)
    page = drawing.create_drawing(doc, drawing.design_bodies(doc), contents="Full Assembly")
    view = drawing.add_base_view(page, drawing.design_bodies(doc), 100, 100, "Front", scale=0.5)
    drawing_exploded.add_exploded(view, "Storyboard1")
    doc.recompute()
    copy = drawing_exploded.copy_of(view)

    def top():
        return (copy.Shape.BoundBox.ZMax, len(copy.Shape.Solids))

    check(top() == (120.0, 4), "B: the original's exploded view", top())
    conf.activate(doc, second)
    move(doc, "Storyboard1", parts["Base"], (0, 0, -40), 1.0)
    doc.recompute()
    drawing_exploded.refresh(page)
    check(top() == (120.0, 4), "B: as drawn while the other one is active", top())
    name = conf.load(doc)["rows"][0]["name"]
    said = drawing_exploded.shown_name(view)
    check(said == "Storyboard1 (%s)" % name, "B: named with its configuration", said)
    drawing_exploded.set_representation(view, "Storyboard1")
    copy = drawing_exploded.copy_of(view)
    box = copy.Shape.BoundBox
    check((box.ZMin, len(copy.Shape.Solids)) == (-40.0, 3), "B: the second one's when chosen", box)
    conf.activate(doc, first)
    drawing_exploded.set_representation(view, "Storyboard1")
    copy = drawing_exploded.copy_of(view)
    check(top() == (120.0, 4), "B: and the original's again", top())
    conf.activate(doc, second)
    conf.activate(doc, first)
    move(doc, "Storyboard1", lid, (0, 0, 5), 3.0)
    drawing_exploded.refresh(page)
    check(top() == (125.0, 4), "B: it follows its storyboard when active", top())
    App.closeDocument(doc.Name)


def ai(doc):
    """call(tool, **args) -> (answer text, refused)."""
    from fission180.ai import headless

    host = headless.HeadlessHost()
    App.setActiveDocument(doc.Name)

    def call(name, **args):
        answer = headless.call(name, args, host)
        return answer["text"], bool(answer["is_error"])

    return call


def spans(doc, board="Storyboard1"):
    return [
        (a["id"], a["target"], a["start"], a["end"])
        for a in core.ordered(animation.storyboard(doc, board))
    ]


def tools():
    """The AI's copies and edits. The housing lies in Pump, which is turned a quarter about Z:
    40 along the design's X is -40 along Pump's own Y."""
    doc, parts = design("AnimationTools")
    parts["Pump"].Placement = App.Placement(V(200, 0, 0), App.Rotation(V(0, 0, 1), 90))
    doc.recompute()
    call = ai(doc)
    lid, housing = parts["Lid"].Name, parts["Housing"].Name
    text, wrong = call("anim_transform", at=2, of=[lid], move=[0, 0, 50])
    check(not wrong, "C: a move", text)
    text, wrong = call("anim_action", actions=[1], copy_to=4, reversed=True)
    check(not wrong and spans(doc)[1][2:] == (4.0, 6.0), "C: the way back", text)
    near(place(doc, parts["Lid"], "Storyboard1"), (0, 0, 10), "C: home at the end")
    text, wrong = call("anim_action", actions=[1], duration=1, move=[40, 0, 0])
    check(not wrong and spans(doc)[0][2:] == (0.0, 1.0), "C: a duration", text)
    near(place(doc, parts["Lid"], "Storyboard1", 1.0), (40, 0, 10), "C: another move")
    text, wrong = call("anim_action", actions=[1], copy_to=7, onto=housing)
    check(not wrong, "C: onto the housing", text)
    near(place(doc, parts["Housing"], "Storyboard1"), (0, -40, 0), "C: the same way in the design")
    where = animation.global_placements_at(doc, "Storyboard1")[housing].Base
    near(tuple(where), (240, 0, 0), "C: 40 along X")
    text, wrong = call("anim_action", actions=[1], move=[0, 0, 0])
    check(wrong and "not move at all" in text, "C: nothing left is refused", text)
    text, wrong = call("anim_storyboard", action="copy")
    text, wrong = call("anim_storyboard", action="paste")
    check(animation.storyboards(doc) == ["Storyboard1", "Storyboard1 (copy)"], "C: pasted", text)
    check(animation.COPIED["actions"] is None, "C: what a person copied is left alone")
    App.closeDocument(doc.Name)


def hidden_parts():
    """A base, a lid on it and a storage crate around them, hidden: Auto Explode moves what is
    seen. The two are 100 long, so the gap is a quarter of it: the lid goes up 25."""
    doc = App.newDocument("AnimationHidden")
    base = part(doc, "Base", (100, 100, 20), (0, 0, 0))
    lid = part(doc, "Lid", (100, 100, 10), (0, 0, 20))
    crate = part(doc, "Crate", (400, 400, 400), (-100, -100, -50))
    doc.recompute()
    crate.Visibility = False
    plan = dict(animation.explode_plan(doc, core.new_storyboard("S"), 1.0))
    check(list(plan) == [lid.Name], "D: only the lid moves", plan)
    near(plan.get(lid.Name, (0, 0, 0)), (0, 0, 25), "D: up a gap")
    board = core.new_storyboard("S")
    core.record_visibility(board, crate.Name, True, 3.0)
    plan = dict(animation.explode_plan(doc, board, 1.0))
    check(base.Name in plan, "D: the crate shown later in the storyboard counts", plan)
    App.closeDocument(doc.Name)


def named(doc, label):
    found = [c for c in components.list_components(doc) if c.Label == label]
    return found[0] if found else None


def inserted():
    """A pump (Housing 40 x 40 x 40; Drive, holding Shaft 10 x 10 x 60 at z 40) inserted with a
    link at x 300: its own parts are animated, exploded and hidden, and what was recorded stays
    theirs after Get Latest, Switch Configuration and Break Link."""
    folder = tempfile.mkdtemp()
    pump = App.newDocument("Pump")
    pump.UndoMode = 1
    part(pump, "Housing", (40, 40, 40), (0, 0, 0))
    drive = components.new_component(pump, "Drive")
    drive.Placement.Base = V(15, 15, 40)
    shaft = part(pump, "Shaft", (10, 10, 60), (0, 0, 0), drive)
    pump.recompute()
    conf.create(pump)
    eye = conf.add_columns(pump, [conf.aspect_for(pump, "visible", drive)])[0]
    plain = conf.add_rows(pump, 1)[0]
    full = conf.load(pump)["rows"][0]["id"]
    conf.set_cell(pump, plain, eye, False)
    pump.saveAs(os.path.join(folder, "Pump.FCStd"))

    rig = App.newDocument("Rig")
    rig.UndoMode = 1
    rig.saveAs(os.path.join(folder, "Rig.FCStd"))
    comp = design_insert.insert_linked(rig, pump, configuration=full)
    comp.Placement.Base = V(300, 0, 0)
    rig.recompute()
    here = named(rig, "Shaft")
    check(here is not None and here in animation.movables(rig), "E: its shaft can be animated")
    if here is None:
        return
    box = bodies.global_shape(components.bodies_in(rig, here)[0]).BoundBox
    near((box.XMin, box.YMin, box.ZMin, box.ZMax), (315, 15, 40, 100), "E: it stands right")
    move(rig, "Storyboard1", here, (0, 0, 25), 2.0)
    world = animation.global_placements_at(rig, "Storyboard1")
    near(tuple(world[here.Name].Base), (315, 15, 65), "E: the shaft alone, 25 up")
    near(tuple(world[named(rig, "Housing").Name].Base), (300, 0, 0), "E: the housing stays")
    plan = dict(animation.explode_plan(rig, core.new_storyboard("S"), 1.0, [comp]))
    # the pump is 100 long: a gap of 25; the housing is the biggest, the drive on it goes up
    check(list(plan) == [named(rig, "Drive").Name], "E: exploded inside", plan)
    near(plan.get(named(rig, "Drive").Name, (0, 0, 0)), (0, 0, 25), "E: a gap up")
    animation.change(rig, "Show/Hide", lambda data: core.record_visibility(
        animation._board(data, "Storyboard1"), named(rig, "Housing").Name, False, 3.0))
    check(named(rig, "Housing").Name in animation.hidden_at(rig, "Storyboard1"), "E: hidden")

    # Get Latest: the drive stands 5 higher there now
    drive.Placement.Base = V(15, 15, 45)
    pump.recompute()
    pump.save()
    design_insert.get_latest(comp)
    here = named(rig, "Shaft")
    world = animation.global_placements_at(rig, "Storyboard1")
    near(tuple(world[here.Name].Base), (315, 15, 70), "E: Get Latest, 45 + 25")
    check(len(spans(rig)) == 2, "E: both actions still there", spans(rig))

    design_insert.switch_configuration(comp, plain)
    check(named(rig, "Shaft") is None, "E: the other configuration has no shaft")
    check(len(spans(rig)) == 1, "E: its action rests", spans(rig))
    # (names of deleted objects are used again: two new parts take those of the drive and shaft)
    part(rig, "Bolt", (5, 5, 5), (0, 0, 0))
    part(rig, "Nut", (5, 5, 5), (0, 50, 0))
    check(len(spans(rig)) == 1, "E: a new part does not take over what the shaft did", spans(rig))
    design_insert.switch_configuration(comp, full)
    here = named(rig, "Shaft")
    check([a[1] for a in spans(rig)][:1] == [here.Name], "E: it is the shaft's", spans(rig))
    check(len(spans(rig)) == 2, "E: switched back, it moves again", spans(rig))
    world = animation.global_placements_at(rig, "Storyboard1")
    near(tuple(world[here.Name].Base), (315, 15, 70), "E: to the same place")

    # the row moved while the other configuration was the active one of its design
    conf.activate(pump, plain)
    pump.save()
    design_insert.get_latest(comp)
    check(named(rig, "Shaft") is not None and len(spans(rig)) == 2, "E: whatever is active there")

    with timeline_ops.joined(rig, "Break Link"):
        design_insert.break_link(comp)
    rig.recompute()
    here = rig.getObject(spans(rig)[0][1]) if spans(rig) else None
    check(here is not None and here.Label.startswith("Shaft"), "E: Break Link: the shaft's still")
    check(len(spans(rig)) == 2, "E: Break Link keeps them", spans(rig))
    world = animation.global_placements_at(rig, "Storyboard1")
    near(tuple(world[here.Name].Base), (315, 15, 70), "E: and where they go")
    for doc in (rig, pump):
        App.closeDocument(doc.Name)


def the_same_part():
    """The number a storyboard knows a component by holds after Undo and after a reopen."""
    folder = tempfile.mkdtemp()
    doc, parts = design("AnimationNames")
    lid = parts["Lid"].Name
    move(doc, "Storyboard1", parts["Lid"], (0, 0, 50), 2.0)
    path = os.path.join(folder, "Names.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.UndoMode = 1
    check([a[1] for a in spans(doc)] == [lid], "F: after a reopen", spans(doc))
    with timeline_ops.joined(doc, "Delete"):
        components.remove(doc, doc.getObject(lid))
    check(spans(doc) == [], "F: deleted: nothing left", spans(doc))
    doc.undo()
    check([a[1] for a in spans(doc)] == [lid], "F: Undo brings it back", spans(doc))
    with timeline_ops.joined(doc, "Delete"):
        components.remove(doc, doc.getObject(lid))
    new = part(doc, "Handle", (5, 5, 5), (0, 0, 0))
    print("animation depth: the new part is %s, the lid was %s" % (new.Name, lid))
    check(spans(doc) == [], "F: a new part does nothing by itself", spans(doc))
    App.closeDocument(doc.Name)


def main():
    for step in (per_configuration, drawn_per_configuration, tools, hidden_parts, inserted, the_same_part):
        try:
            step()
        except Exception as exc:
            import traceback

            check(False, "%s ran" % step.__name__, "%s\n%s" % (exc, traceback.format_exc()))
    print("animation depth done %d" % _count[0], flush=True)
