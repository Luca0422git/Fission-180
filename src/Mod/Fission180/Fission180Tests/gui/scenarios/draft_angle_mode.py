# SPDX-License-Identifier: LGPL-2.1-or-later
"""MODIFY > Draft, Angle Mode (Fusion, October 2026) with real input.

The block: 40 wide at its foot, 20 high, 30 long; the right wall leans 10 degrees in.

A  Draft, the XY plane's row picked before it opens, the right wall clicked: Angle Mode is there
   and says Relative.
B  2 typed: the wall leans 12 (its exact volume), the live picture shown while
   typing lies on that solid; the angle disc starts at the wall as it stands.
C  Absolute: the wall leans 2. Relative again.
D  Type Parting Line: Angle Mode is hidden (Fusion has it for Fixed Plane only); Fixed Plane:
   it is back. OK.
E  The step opened from the timeline: Relative and 2 are read back; Absolute, OK: the wall leans
   2; one Undo brings 12 back.
"""

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import shell_draft_steps as sd
from Fission180Tests.gui import timeline_input as ti
from Fission180Tests.headless import draft_angle_mode_check as c

V = App.Vector
S = {}


def panel():
    return sd.draft_panel()


def previewed():
    p = panel()
    return p is not None and p.target is not None and not p._timer.isActive()


def is_volume(what, right):
    got, wanted = h.solid_volume(), c.volume(0, right)
    h.check(what, sd.close(got, wanted, 1e-6), (got, wanted))


def shows_mode(p):
    return p.angle_mode.isVisible(), p.angle_mode.currentText()


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("AngleMode")
    doc.UndoMode = 1
    _body, _base, S["walls"] = c.block(doc)
    doc.clearUndos()
    h.fit()


def a_open():
    body = h.body()
    plane = [o for o in body.Origin.OriginFeatures if o.Role == "XY_Plane"][0]
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(plane)
    sd.modify_menu("Draft")


a_open.done = lambda: panel() is not None and panel().plane_ref is not None
a_open.done_what = "the Draft dialog with its pull direction"


def a_wall():
    h.fit()
    wall = h.body().Tip.Shape.getElement(S["walls"]["right"])
    h.click(wall.CenterOfMass)


a_wall.done = previewed
a_wall.done_what = "the Draft preview is built"


def b_type():
    p = panel()
    h.check("A: the leaning wall is picked", p.names() == [S["walls"]["right"]], p.names())
    h.check("A: Angle Mode is Relative", shows_mode(p) == (True, "Relative"), shows_mode(p))
    shots = []
    original = p.live_shown

    def shown(angle):
        live = p._live
        shots.append((live.angles[0], live.pictures[0].points_at(*live.angles)[0]))
        return original(angle)

    p.live_shown = shown
    try:
        sd.type_into(p.angle.widget, "2")
    finally:
        p.live_shown = original
    if h.check("B: the live picture showed", bool(shots)):
        angle, points = shots[-1]
        exact = Part.makePolygon(
            [V(0, 0, 0), V(40, 0, 0), V(40 - 20 * c.tan(10 + angle), 0, 20), V(0, 0, 20), V(0, 0, 0)]
        )
        solid = Part.Face(exact).extrude(V(0, 30, 0))
        worst = max(solid.distToShape(Part.Vertex(V(*q)))[0] for q in points)
        h.check("B: the picture lies on the solid", worst < 2e-3, (angle, worst))


b_type.done = previewed
b_type.done_what = "the preview at 2 degrees"


def b_check():
    p = panel()
    h.check("B: no message", not p.error, p.error)
    is_volume("B: the wall leans 10 + 2", 12)
    h.shot("B-relative")
    h.check("Absolute picked", sd.choose(p.angle_mode, "Absolute"))


b_check.done = previewed
b_check.done_what = "the preview in Absolute"


def c_check():
    is_volume("C: the wall leans 2", 2)
    h.check("Relative picked", sd.choose(panel().angle_mode, "Relative"))


c_check.done = previewed
c_check.done_what = "the preview in Relative"


def d_type():
    is_volume("C: 12 again", 12)
    p = panel()
    h.check("Parting Line picked", sd.choose(p.type, "Parting Line"))
    h.check("D: no Angle Mode for a Parting Line", not p.angle_mode.isVisible())
    h.check("Fixed Plane picked", sd.choose(p.type, "Fixed Plane"))
    h.check("D: it is back", shows_mode(p) == (True, "Relative"), shows_mode(p))


d_type.done = previewed
d_type.done_what = "the preview of the Fixed Plane"


def d_ok():
    h.task_button("OK")


d_ok.done = lambda: panel() is None
d_ok.done_what = "the dialog closed"


def e_open():
    is_volume("D: kept", 12)
    S["title"] = [t for t in sd.timeline_titles() if "Draft" in t][0]
    sd.timeline_double_click(S["title"])


e_open.done = previewed
e_open.done_what = "the Draft dialog from the timeline"


def e_change():
    p = panel()
    h.check("E: Relative read back", shows_mode(p) == (True, "Relative"), shows_mode(p))
    h.check("E: 2 read back", abs(p.angle.value() - 2) < 1e-9, p.angle.value())
    h.check("Absolute picked", sd.choose(p.angle_mode, "Absolute"))


e_change.done = previewed
e_change.done_what = "the preview in Absolute"


def e_ok():
    h.task_button("OK")


e_ok.done = lambda: panel() is None
e_ok.done_what = "the dialog closed"


def e_check():
    is_volume("E: Absolute", 2)
    ti.undo()
    is_volume("E: one Undo", 12)
    h.shot("E-end")


h.run(
    "draft_angle_mode",
    [setup, a_open, a_wall, b_type, b_check, c_check, d_type, d_ok, e_open, e_change, e_ok, e_check],
    paced_by="state",
)
