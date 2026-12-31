# SPDX-License-Identifier: LGPL-2.1-or-later
"""SURFACE > Thicken with rounded corners where a face is round: the booleans that round them take seconds, up to
half a minute with free-form faces, and the window stood still that long. They run in the program beside this one now.

The top and the side of a turned part, 2 mm, Rounded: the dialog says that it works on it, its clock goes on, and Cancel
closes it at once. Again, and OK is pressed before it is there: the dialog stays until it is, then closes, and the body
is the one FreeCAD makes in one go.

Then three sides of a slot that narrows to 4 mm, thickened by 3 mm into it: their walls would run through each other, and
FreeCAD calls that valid. Held where they do not yet."""

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import surface_steps as st

V = App.Vector
S = {"here": 0}


def _body(doc, name, shape):
    body = doc.addObject("PartDesign::Body", name)
    solid = body.newObject("PartDesign::Feature", name + "Solid")
    solid.Shape = shape
    body.Tip = solid
    doc.recompute()
    return body


def note(p):
    return p.limit_label.text() if p is not None and p.limit_label.isVisible() else ""


def setup():
    from fission180 import surface_geom

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Rounded")
    _body(doc, "Turned", Part.makeCone(12, 8, 15))
    real = S["real"] = surface_geom._round_corners

    def counted(*args):
        S["here"] += 1
        return real(*args)

    surface_geom._round_corners = counted
    st.tab("SURFACE")
    h.fit()


def thicken():
    st.menu("CREATE", "Thicken")


def pick():
    h.check("Thicken is open", st.panel() is not None)
    h.click(V(0, 0, 15))
    h.click(V(7.07, -7.07, 7.5))


def two_mm():
    h.check("the top and the side", len(st.panel().picks["faces"]) == 2, st.panel().picks["faces"])
    st.type_field("thickness", "2")


def rounded_there():
    from fission180 import surface_ui, tries_outside

    st.settle()
    p = st.panel()
    real = tries_outside.ask

    def ask(module, function, shapes, arguments, limit=None, bring=False):
        """(work that nothing but Cancel ends, on a quick computer too)"""
        S["asked"] = (module, function, bring)
        return real("Fission180Tests.headless.shell_tries_check", "never_ends", shapes, [], 600.0, bring)

    tries_outside.ask = ask
    try:
        st.choose("thicken_type", "Rounded")
        h.wait_for(lambda: note(p) == surface_ui.MAKING, "the dialog to say that it works on it")
    finally:
        tries_outside.ask = real
    h.check("the solid itself is asked for", S["asked"] == ("fission180.surface_geom", "rounded_there", True), S["asked"])
    ticks, clock = [], QtCore.QTimer()
    clock.timeout.connect(lambda: ticks.append(1))
    clock.start(0)
    h.wait_for(lambda: len(ticks) >= 50, "the window to live meanwhile")
    clock.stop()
    h.check("it still works on it", note(p) == surface_ui.MAKING, note(p))
    h.check("no red text meanwhile", "⚠" not in st.message(), st.message())
    h.shot("1-working")
    S["dropped"] = tries_outside.STATE["dropped"]
    st.cancel()


def cancelled():
    from fission180 import tries_outside

    h.check("Cancel closes it at once", st.panel() is None and not Gui.Control.activeDialog())
    h.check("the work ends with it", tries_outside.STATE["dropped"] == S["dropped"] + 1, tries_outside.STATE)
    h.check("no step is left", len(st.bodies()) == 1, st.bodies())
    thicken()


def ok_at_once():
    from fission180 import surface_ui

    st.settle()
    p = st.panel()
    st.choose("thicken_type", "Rounded")
    h.wait_for(lambda: p._beside is not None, "the work to begin")
    st.ok()
    h.check("the dialog stays while it is worked on", st.panel() is p and note(p) == surface_ui.CLOSING, note(p))
    h.wait_for(lambda: st.panel() is None, "the dialog to close when it is there")


def made():
    from fission180 import surface_geom

    h.check("the corners were never rounded in this program", S["here"] == 0, S["here"])
    surface_geom._round_corners = S["real"]
    made = [b for b in st.bodies() if "Turned" not in b.Name]
    h.check("one body more", len(made) == 1 and made[0].Tip.isValid(), made)
    if made:
        here = surface_geom.thicken(_picked("Turned", (V(0, 0, 15), V(7.07, -7.07, 7.5))), 2.0, "one_side", "rounded")
        there = made[0].Shape
        same = [a.Point.isEqual(b.Point, 0.0) for a, b in zip(here.Vertexes, there.Vertexes)]
        h.check("the one FreeCAD makes in one go", here.Volume == there.Volume and all(same), (here.Volume, there.Volume, same))
    h.shot("2-made")


def _picked(name, points):
    shape = App.ActiveDocument.getObject(name).Shape
    return [min(shape.Faces, key=lambda f: f.distToShape(Part.Vertex(p))[0]) for p in points]


def slot():
    corners = [V(0, 0), V(40, 0), V(40, 30), V(0, 4)]
    block = Part.makeBox(50, 50, 10, V(0, -10, 0))
    cut = Part.Face(Part.makePolygon(corners + corners[:1])).extrude(V(0, 0, 10))
    body = _body(App.ActiveDocument, "Slot", block.cut(cut).translated(V(60, 0, 0)))
    Gui.Selection.clearSelection()
    for number, face in enumerate(body.Shape.Faces, 1):
        middle = face.CenterOfMass - V(60, 0, 0)
        if 0 < middle.x < 40.1 and -1e-6 < middle.y < 30 and abs(middle.z - 5) < 1e-6:
            Gui.Selection.addSelection(body, "Face%d" % number)
    h.fit()
    h.check("three sides selected", len(Gui.Selection.getSelectionEx()[0].SubElementNames) == 3)
    thicken()


def three_mm():
    st.settle()
    h.check("and picked", len(st.panel().picks["faces"]) == 3, st.panel().picks["faces"])
    st.type_field("thickness", "3")


def held():
    st.settle()
    p = st.panel()
    value = p.options["thickness"]
    # (4 mm wide at its end, the one side at an angle: the walls meet from 4 / (1 + cos) = 2.176 mm on)
    h.check("held where the walls meet", 2.1 < value < 2.21, (value, note(p), st.message()))
    h.check("in words", "3 mm does not fit: limited to" in note(p), note(p))
    h.check("no red text", "⚠" not in st.message(), st.message())
    h.shot("3-held")
    st.ok()


def done():
    h.check("OK closes it", st.panel() is None)


h.run(
    "thicken_rounded",
    [
        setup,
        thicken,
        pick,
        two_mm,
        rounded_there,
        cancelled,
        pick,
        two_mm,
        ok_at_once,
        made,
        slot,
        three_mm,
        held,
        done,
    ],
    paced_by="state",
)
