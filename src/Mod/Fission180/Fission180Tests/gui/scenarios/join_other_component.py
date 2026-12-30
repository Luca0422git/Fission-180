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
  H  the other way round: Part active, a face of Stand picked: it belongs to the design itself"""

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


def opened(command, name, at, axis=None):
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
        if h.check("%s: the dialog is open" % command, p is not None) and command in ("Cylinder", "Coil"):
            for point in ((20.0, 20.0), (26.0, 20.0)):  # (the middle of the top, a circle there)
                p._clicked(point)

    step.__name__ = "open_" + command.lower()
    return step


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


def apart(letter):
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
        h.check("%s: the dialog says why" % letter, SAID in words() and "Touches no body" not in words(), words())
        h.check("%s: OK" % letter, p.accept() is not False, getattr(p, "error", ""))
        h.check("%s: the same when it is made" % letter, shown("made") == volume and panel() is None, volume)
        s.setdefault(letter[0], []).append(volume)

    step.__name__ = "apart_" + letter.split(",")[0].lower()
    return step


def same(letter):
    def step():
        h.check("%s: the same step both ways" % letter, len(set(s[letter])) == 1 and len(s[letter]) == 2, s[letter])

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
    ],
    paced_by="state",
)
