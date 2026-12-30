# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Join on a face of a body in another component than the active one: the same result whatever was picked before.

Block (40 x 40 x 20) is in the component Part; Stand (20 x 40 x 20, 5 mm beside it) belongs to the design itself, which
is active. A Join reaches the bodies of the active component, as in Fusion, so a new step on Block's top is a body of
its own. Picked after a Cut it went into Block: the preview of the cut sat in Block, and counted as an older step of
Part that is being edited.

  A  Extrude: Join picked at once; and picked after a Cut. Both: a body of its own, Block whole
  B  the same with Cylinder, C with Coil, D with Revolve. The Cylinder also with no operation picked: down into Block it
     proposes a Cut, up again it has to propose what it proposes when it goes up at once
  E  what the dialog says of it: the component Block is in, and what to do. With Part active it says nothing of it and
     Block is joined
  F  that Join, an older step now, opened with the design active: another number, Cut and Join again, everything
     computed anew: it stays in Block
  G  a face of Stand extruded until it touches Block: joined to Stand, not a word of Block, which only stands there
  H  the other way round: Part active, a face of Stand picked: it belongs to the design itself
  I  Extrude and Cylinder, a Join down into Block and one that only stands on it: the dialog knows that it touches Block
     without laying faces on each other (the Cylinder that stands on it: once). An extrusion that starts 3 above touches nothing
  A again, shorter, with the other tools that follow the same rule: Box, Sphere, Torus and Gear on Block's top; Sweep, Loft
     and Pipe of sketches kept in Block; Code, whose part runs into Block and picks nothing of it"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h

V = App.Vector
s = {}
BLOCK, STAND = 40.0 * 40.0 * 20.0, 20.0 * 40.0 * 20.0


def doc():
    return App.ActiveDocument


def panel():
    from fission180 import taskui

    return taskui.current()


def body(name):
    return doc().getObject(s[name])


def new_design():
    from fission180 import components

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("JoinOther").UndoMode = 1
    part = components.new_component(doc(), "Part")
    s["Part"] = part.Name
    for name, home, x, width in (("Block", part, 0.0, 40.0), ("Stand", None, 45.0, 20.0)):
        made = components.new_body_in(doc(), home, name)
        box = made.newObject("PartDesign::AdditiveBox", name + "Box")
        box.Length, box.Width, box.Height = width, 40.0, 20.0
        box.Placement = App.Placement(V(x, 0, 0), App.Rotation())
        s[name] = made.Name
    doc().recompute()
    components.set_active(None, doc())
    h.fit()


def active(component):
    def step():
        from fission180 import components

        components.set_active(doc().getObject(s[component]) if component else None, doc())

    step.__name__ = "%s_active" % (component or "the design").replace(" ", "_").lower()
    return step


def side(name, at):
    """The name of a body's face on the plane through `at` with the normal that points there."""
    shape = body(name).Shape
    return next("Face%d" % i for i, f in enumerate(shape.Faces, 1) if f.CenterOfMass.distanceToPoint(V(*at)) < 1e-6)


def opened(command, name, at, axis=None, points=((20.0, 20.0), (26.0, 20.0))):  # (the middle of the top, a circle there)
    def step():
        Gui.Selection.clearSelection()
        s["bodies"] = [o.Name for o in doc().Objects if o.TypeId == "PartDesign::Body"]
        Gui.Selection.addSelection(doc().Name, s[name], side(name, at))
        if axis:
            shape = body(name).Shape
            edge = next(i for i, e in enumerate(shape.Edges, 1) if e.CenterOfMass.distanceToPoint(V(*axis)) < 1e-6)
            Gui.Selection.addSelection(doc().Name, s[name], "Edge%d" % edge)
        Gui.runCommand("Fission180_" + command)
        p = panel()
        if h.check("%s: the dialog is open" % command, p is not None) and command not in ("Extrude", "Revolve"):
            for point in points[: p.clicks]:
                p._clicked(point)

    step.__name__ = "open_" + command.lower()
    return step


def sketches():
    """In Block: a circle on its top, a smaller one 10 below it, and a line straight down from the top."""
    import Part

    for name, shape, place in (
        ("Round", Part.Circle(V(0, 0, 0), V(0, 0, 1), 4.0), App.Placement(V(20, 20, 20), App.Rotation())),
        ("Small", Part.Circle(V(0, 0, 0), V(0, 0, 1), 3.0), App.Placement(V(20, 20, 10), App.Rotation())),
        ("Down", Part.LineSegment(V(0, 0, 0), V(0, -10, 0)), App.Placement(V(20, 20, 20), App.Rotation(V(1, 0, 0), 90))),
    ):
        sketch = body("Block").newObject("Sketcher::SketchObject", name)
        sketch.addGeometry(shape, False)
        sketch.Placement = place
        s[name] = sketch.Name
    doc().recompute()


def opened_with(command, *picks):
    def step():
        Gui.Selection.clearSelection()
        s["bodies"] = [o.Name for o in doc().Objects if o.TypeId == "PartDesign::Body"]
        for name in picks:
            Gui.Selection.addSelection(doc().Name, s[name], "Edge1" if name == "Down" else "")
        Gui.runCommand("Fission180_" + command)
        h.check("%s: the dialog is open" % command, panel() is not None)

    step.__name__ = "open_" + command.lower()
    return step


def program_ran():
    p = panel()
    return p.job is None and not p.dirty and not p._typed_timer.isActive() and not p._timer.isActive()


def block_program():
    """(10 x 10 x 10 round the design's origin: a corner of Block)"""
    box = panel().editor
    box.setFocus()
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(box, "make(box(10, 10, 10))")


block_program.done = program_ran


def typed(text, key="distance"):
    def step():
        p = panel()
        h.caught_up(p)
        w = (getattr(p, key, None) or p.fields[key]).widget
        w.setFocus()
        QtTest.QTest.keyClick(w, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
        QtTest.QTest.keyClicks(w, text)

    step.__name__ = "%s_typed" % text
    return step


def pick(operation):
    def step():
        h.caught_up(panel())
        ui.choose(panel().operation, operation)

    step.__name__ = "pick_" + operation.lower()
    return step


def in_block(letter):
    """The Cut is where the fault began: its preview is a step of Block."""

    def step():
        h.caught_up(panel())
        lost = BLOCK - body("Block").Shape.Volume
        h.check("%s: the cut goes into Block" % letter, lost > 1.0, lost)

    step.__name__ = "cut_shown"
    return step


def words():
    p = panel()
    row = getattr(p, "bodies_row", None)
    label = p.bodies_names if row is None else row.names
    return label.text() if label.isVisibleTo(label.window()) else ""


SAID = "Block is in the component Part. Activate it to join to it."


def start_above():
    h.caught_up(panel())
    ui.choose(panel().start, "Offset")


def laid_on(count, said=True, most=0):
    """How often the dialog lays faces on each other from here on, or (count) that it did so `most` times: it takes long
    in a big body, and a picked face, or a point inside both, tells that the step touches Block."""

    def step():
        from fission180 import extrude_bodies as eb

        if not count:
            s["contact"], s["laid"] = eb._face_contact, 0

            def laid(*args):
                s["laid"] += 1
                return s["contact"](*args)

            eb._face_contact = laid
            return
        h.caught_up(panel())
        eb._face_contact = s["contact"]
        told = SAID in words(), "Touches no body" in words()
        h.check("I: the dialog says why, if it touches Block", told == (said, not said), words())
        h.check("I: faces are laid on each other %d times at most" % most, s["laid"] <= most, s["laid"])
        panel().reject()

    step.__name__ = "count" if not count else "not_laid"
    return step


def apart(letter, picked=True):
    """The preview, and then the step made: a body of its own in the design, and Block as it was."""

    def shown(when):
        from fission180 import components

        found = [o for o in doc().Objects if o.TypeId == "PartDesign::Body" and o.Name not in s["bodies"]]
        homes = [components.component_of(o) for o in found]
        h.check("%s, %s: one new body, in the design" % (letter, when), homes == [None], [o.Label for o in found])
        h.check("%s, %s: Block is as it was" % (letter, when), abs(body("Block").Shape.Volume - BLOCK) < 1e-6,
                body("Block").Shape.Volume - BLOCK)  # fmt: skip
        h.check("%s, %s: the new body has a solid" % (letter, when), found and found[0].Shape.Volume > 1.0)
        h.check("%s, %s: nothing is broken" % (letter, when), not [o.Label for o in doc().Objects if "Invalid" in o.State])
        return round(found[0].Shape.Volume, 6) if found else None

    def step():
        p = panel()
        h.caught_up(p)
        h.check("%s: Join stays picked" % letter, p.options["operation"] == "join", p.options["operation"])
        volume = shown("in the dialog")
        told = SAID in words(), "Touches no body" in words()
        h.check("%s: the dialog says why" % letter, told == ((True, False) if picked else (False, True)), words())
        h.check("%s: OK" % letter, p.accept() is not False, getattr(p, "error", ""))
        h.check("%s: the same when it is made" % letter, shown("made") == volume and panel() is None, volume)
        s.setdefault(letter.split(",")[0], []).append(volume)

    step.__name__ = "apart_" + letter.split(",")[0].lower()
    return step


def same(letter):
    def step():
        one, other = s[letter]
        h.check("%s: the same step both ways" % letter, one is not None and one == other, s[letter])

    step.__name__ = "same_" + letter.lower()
    return step


def by_itself(operation):
    def step():
        p = panel()
        h.caught_up(p)
        h.check("B, nothing picked: it proposes " + operation, p.options["operation"] == operation, p.options["operation"])

    step.__name__ = "proposed_" + operation
    return step


def cancel():
    panel().reject()


def undo():
    doc().undo()


def both_ways(letter, command, key, out, into, axis=None, at=(20, 20, 20)):
    start = opened(command, "Block", at, axis)
    return [
        start, typed(out, key), pick("Join"), apart(letter + ", Join at once"), undo,
        start, typed(into, key), pick("Cut"), in_block(letter), pick("Join"), typed(out, key),
        apart(letter + ", Join after a Cut"), undo, same(letter),
    ]  # fmt: skip


def short(letter, start, *more, picked=True, into=()):
    """both_ways() without a value typed over, but `into`: what makes it go into Block. `more`: steps after `start`."""
    return [
        start, *more, pick("Join"), apart(letter + ", Join at once", picked), undo,
        start, *more, *into[:1], pick("Cut"), in_block(letter), pick("Join"), *into[1:],
        apart(letter + ", Join after a Cut", picked), undo, same(letter),
    ]  # fmt: skip


def joined(letter, height, ok=True):
    """The step is in Block, which is that much higher."""

    def step():
        from fission180 import extrude

        p = panel()
        if p is not None:
            h.caught_up(p)
            h.check("%s: not a word of another component" % letter, "component" not in words(), words())
            if ok:
                h.check("%s: OK" % letter, p.accept() is not False, p.error)
        volume = body("Block").Shape.Volume
        h.check("%s: Block has it" % letter, abs(volume - BLOCK - 1600.0 * height) < 1e-6, volume - BLOCK)
        steps = [o for o in doc().Objects if extrude.is_extrude(o)]
        h.check("%s: the step is in Block" % letter, [extrude.owner_body(o) for o in steps] == [body("Block")])
        found = [o.Label for o in doc().Objects if o.TypeId == "PartDesign::Body" and o.Name not in s["bodies"]]
        h.check("%s: no other body" % letter, not found, found)

    step.__name__ = "joined_" + letter.split(",")[0].lower()
    return step


def edit():
    from fission180 import extrude, extrude_ui

    extrude_ui.edit(next(o for o in doc().Objects if extrude.is_extrude(o)))
    h.check("F: the dialog of the older step is open", panel() is not None and panel().editing)


def all_anew():
    for obj in doc().Objects:
        obj.touch()
    doc().recompute()


def g_joined():
    p = panel()
    h.caught_up(p)
    h.check("G: Stand reaches Block", abs(body("Stand").Shape.Volume - STAND - 5.0 * 800.0) < 1e-6, body("Stand").Shape.Volume)
    h.check("G: Block is as it was", abs(body("Block").Shape.Volume - BLOCK) < 1e-6)
    h.check("G: not a word of Block", "Block" not in words() and "component" not in words(), words())
    p.reject()


def h_words():
    h.caught_up(panel())
    said = "Stand is in the design itself, outside the active component. Activate the design to join to it."
    h.check("H: the dialog says where Stand is", said in words(), words())
    h.check("H: Stand is as it was", abs(body("Stand").Shape.Volume - STAND) < 1e-6)
    panel().reject()


top = (20, 20, 20)
h.run(
    "join_other_component",
    [
        new_design,
        *both_ways("A", "Extrude", "distance", "5", "-5"),
        *both_ways("B", "Cylinder", "height", "4", "-4"),
        opened("Cylinder", "Block", (20, 20, 20)),
        typed("4", "height"),
        by_itself("new_body"),
        typed("-4", "height"),
        by_itself("cut"),
        typed("4", "height"),
        by_itself("new_body"),
        cancel,
        *both_ways("C", "Coil", "height", "12", "-12"),
        *both_ways("D", "Revolve", "angle", "30", "-30", (40, 20, 20)),
        active("Part"),
        opened("Extrude", "Block", (20, 20, 20)),
        typed("5"),
        pick("Join"),
        joined("E", 5.0),
        active(None),
        edit,
        typed("7"),
        joined("F, another number", 7.0),
        edit,
        pick("Cut"),
        typed("-3"),
        pick("Join"),
        typed("6"),
        joined("F, Cut and Join again", 6.0),
        all_anew,
        joined("F, computed anew", 6.0),
        undo,
        undo,
        undo,
        opened("Extrude", "Stand", (45, 20, 10)),
        typed("5"),
        pick("Join"),
        g_joined,
        active("Part"),
        opened("Extrude", "Stand", (55, 20, 20)),
        typed("5"),
        pick("Join"),
        h_words,
        active(None),
        opened("Extrude", "Block", top), typed("-5"), pick("Cut"), laid_on(False), pick("Join"), laid_on(True),
        opened("Extrude", "Block", top), typed("5"), laid_on(False), pick("Join"), laid_on(True),
        opened("Extrude", "Block", top), typed("5"), start_above, typed("3", "start_offset"), laid_on(False), pick("Join"),
        laid_on(True, said=False),
        opened("Cylinder", "Block", top), typed("-4", "height"), pick("Cut"), laid_on(False), pick("Join"), laid_on(True),
        opened("Cylinder", "Block", top), typed("4", "height"), laid_on(False), pick("Join"), laid_on(True, most=1),
        *short("Box", opened("Box", "Block", top, points=((10.0, 10.0), (20.0, 20.0))), typed("4", "height"),
               into=(typed("-4", "height"), typed("4", "height"))),
        *short("Sphere", opened("Sphere", "Block", top), typed("10", "diameter")),
        *short("Torus", opened("Torus", "Block", top)),
        *short("Gear", opened("Gear", "Block", top), typed("1", "module"), typed("4", "thickness"),  # (small: not to Stand)
               into=(typed("-4", "thickness"), typed("4", "thickness"))),
        sketches,
        *short("Sweep", opened_with("Sweep", "Round", "Down")),
        *short("Loft", opened_with("Loft", "Round", "Small")),
        *short("Pipe", opened_with("Pipe", "Down")),
        *short("Code", opened_with("Code"), block_program, picked=False),
    ],
    paced_by="state",
)
