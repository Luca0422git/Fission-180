# SPDX-License-Identifier: LGPL-2.1-or-later
"""PLASTIC > Lip on a parting line that is not flat, like a Fusion user, real input.

A rounded housing 80 x 50 x 40 (corners 8, walls 2) in two halves, split along an arc that
rises 8 mm in the middle. The upper half hidden with its eye; Lip; a click on the lower half's
curved rim takes its 8 inside edges (refused before 2026-12-22: "in one plane"). Lip And Groove
in both halves at once, its volumes against the hand sums of
headless/plastic_walls_check.py; the height arrow stands on the rim, points up and makes the
lip 1 mm taller; OK; Undo and Redo; a double click on the timeline opens it again with its 8
edges, Esc leaves it as it was."""

import math

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plastic2_steps as ps

V = App.Vector
s = {}


def ring(a, b):
    """Area from a to b mm outside the inside outline, seen from above (76 x 46, corners 6)."""

    def area(o):
        return (76 + 2 * o) * (46 + 2 * o) - (4 - math.pi) * (6 + o) ** 2

    return area(b) - area(a)


def halves():
    outer = Part.makeBox(80, 50, 40, V(-40, -25, -20))
    inner = Part.makeBox(76, 46, 36, V(-38, -23, -18))

    def upright(box):
        return [e for e in box.Edges if abs(e.Vertexes[0].Z - e.Vertexes[1].Z) > 30]

    box = outer.makeFillet(8, upright(outer)).cut(inner.makeFillet(6, upright(inner)))
    a, b = V(-60, 0, 0), V(60, 0, 0)
    arc = Part.Arc(a, V(0, 0, 8), b).toShape()
    under = [Part.makeLine(b, V(60, 0, -100)), Part.makeLine(V(60, 0, -100), V(-60, 0, -100))]
    under.append(Part.makeLine(V(-60, 0, -100), a))
    tool = Part.Face(Part.Wire([arc] + under)).extrude(V(0, 200, 0))
    tool.translate(V(0, -100, 0))
    return box.common(tool).Solids[0], box.cut(tool).Solids[0]


def body(shape, label):
    doc = App.ActiveDocument
    made = doc.addObject("PartDesign::Body", label)
    base = doc.addObject("Part::Feature", label + "Shape")
    base.Shape = shape
    made.BaseFeature = base
    base.Visibility = False
    return made


def changes():
    return ps.volume(s["low"]) - s["v_low"], ps.volume(s["up"]) - s["v_up"]


def setup():
    ps.clear_plastic_prefs()
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("LipCurved")
    low, up = halves()
    s["v_low"], s["v_up"] = low.Volume, up.Volume
    s["low"], s["up"] = body(low, "Lower"), body(up, "Upper")
    App.ActiveDocument.recompute()
    h.fit()
    ps.click_eye("Upper")


def open_lip():
    h.check("the upper half is hidden", not s["up"].ViewObject.Visibility)
    ps.plastic_tab()
    h.ribbon("Lip")


def click_rim():
    ps.settle(ps.lip_panel)
    h.check("the Lip dialog is open", ps.lip_panel() is not None)
    h.fit()
    radius = (60.0**2 + 8.0**2) / 16.0
    h.click(V(-39, 0, 8 - radius + math.sqrt(radius**2 - 39.0**2)))


def sums(p):
    """(lip, groove) by hand for the dialog's values: prismatoids between the rim and the top."""
    o = p.options
    lean = [math.tan(math.radians(o[k])) for k in ("inner_draft", "outer_draft")]

    def solid(a, b, height):
        def at(share):
            up = height * share
            return ring(a + up * lean[0], b - up * lean[1])

        return height / 6.0 * (at(0) + 4 * at(0.5) + at(1))

    c = o["clearance"]
    lip = solid(0, o["lip_width"], o["lip_height"])
    # (between the inside wall and the edges the groove's clearance cuts nothing)
    groove = o["lip_height"] + o["clearance_height"]

    def cut(share):
        up = groove * share
        return ring(max(0.0, -c + up * lean[0]), o["lip_width"] + c - up * lean[1])

    n = 200
    return lip, sum(cut((i + 0.5) / n) for i in range(n)) * groove / n


def previewed():
    ps.settle(ps.lip_panel)
    p = ps.lip_panel()
    if not h.check("still open", p is not None):
        return
    text = p.field.button.text()
    h.check("a click on the curved rim: its 8 inside edges", text == "8 edges", text)
    h.check("no error", "⚠" not in ps.message(p), ps.message(p))
    low, up = changes()
    lip, groove = sums(p)
    h.check("the lip on the lower half", abs(low - lip) < 0.3, (low, lip))
    h.check("the groove in the upper half", abs(-up - groove) < 0.3, (up, groove))
    h.check("the wall is told: 2 mm", "2.00 mm" in p.shoulder.text(), p.shoulder.text())
    arrow = p.arrows.get("lip_height")
    h.check("the height and width arrows", sorted(p.arrows) == ["lip_height", "lip_width"])
    if arrow is not None:
        h.shot("plastic2_lip_curved")
        ps.drag_arrow(p, "lip_height", p.options["lip_height"] + 1.0)


def taller():
    ps.settle(ps.lip_panel)
    p = ps.lip_panel()
    h.check("the arrow made the lip taller", p.options["lip_height"] > 1.5, p.options["lip_height"])
    low, _up = changes()
    lip, _groove = sums(p)
    h.check("the taller lip", abs(low - lip) < 0.5, (low, lip))
    ps.ok()


def made():
    h.check("OK closes it", ps.lip_panel() is None)
    h.check("one Lip in the timeline", len(ps.lip_steps()) == 1)
    s["made"] = changes()
    both = s["low"].Shape.common(s["up"].Shape).Volume
    h.check("the halves do not run into each other", both < 1e-6, both)
    ps.undo()


def undone():
    low, up = changes()
    h.check("Undo: both halves as they were", ps.near(low, 0, 1e-6) and ps.near(up, 0, 1e-6))
    ps.redo()


def redone():
    low, up = changes()
    h.check(
        "Redo: the lip and the groove", ps.near(low, s["made"][0]) and ps.near(up, s["made"][1])
    )
    ps.double_click_timeline("Lip 1")


def edited():
    ps.settle(ps.lip_panel)
    p = ps.lip_panel()
    if h.check("a double click opens it again", p is not None):
        h.check("its 8 edges", p.field.button.text() == "8 edges", p.field.button.text())
    ps.esc()


def left_alone():
    h.check("Esc closes it", ps.lip_panel() is None)
    low, up = changes()
    h.check("nothing changed", ps.near(low, s["made"][0]) and ps.near(up, s["made"][1]))
    ps.no_popups("at the end")


h.run(
    "plastic2_lip_curved",
    [
        setup,
        open_lip,
        click_rim,
        previewed,
        taller,
        made,
        undone,
        redone,
        edited,
        left_alone,
    ],
    paced_by="state",
)
