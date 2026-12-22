# SPDX-License-Identifier: LGPL-2.1-or-later
"""The ANIMATION workspace in depth, in real FreeCAD without a window; run by
Fission180Tests/unit/test_animation_depth_freecad.py. Prints "animation depth BAD <what>" for
every failed check and "animation depth done <n>" at the end.

The design: a base 100 x 100 x 10 mm at the origin (component Base), a lid of the same size on
top of it (Lid, z 10 to 20), a subassembly Pump at x 200 with two parts of its own, a housing
40 x 40 x 40 and a shaft 10 x 10 x 60 standing on it (z 40 to 100 inside Pump)."""

import FreeCAD as App

from fission180 import animation, components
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


def main():
    for step in (per_configuration, drawn_per_configuration, tools, hidden_parts):
        try:
            step()
        except Exception as exc:
            import traceback

            check(False, "%s ran" % step.__name__, "%s\n%s" % (exc, traceback.format_exc()))
    print("animation depth done %d" % _count[0], flush=True)
