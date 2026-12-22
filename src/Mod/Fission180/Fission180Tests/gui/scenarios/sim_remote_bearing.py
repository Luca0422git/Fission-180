# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Remote constraint, and a Bearing Load by Reference and by Angle, with real clicks on the
bracket (a plate with two holes along Z, an arm).

A  Structural Constraints > Remote on the arm's top face, from the point (100, 15, 60); six
   buttons, all on; Rz switched off; OK. Edit shows them again.
B  Structural Loads > Bearing Load in a hole, Direction Type Reference: the box takes the clicks;
   the arm's top face (along the hole) is refused with the reason; the plate's front face instead:
   OK, 200 N along +Y. Edit shows Reference and "1 face".
C  Edited to Angle: it starts across the hole (-Y); 90 about Z: along +X; OK.
D  Solved: the Remote takes 200 N along -X, and the loads arrived.
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simres_steps as r
from Fission180Tests.gui import simsetup_steps as s

state = {}


def setup():
    s.new_bracket("SimRemoteBearing")()
    s.sim().create_study(App.ActiveDocument)
    App.ActiveDocument.recompute()


def enter():
    s.workspace("Simulation")


def options(kind):
    found = [i for i in s.items() if s.sim().item_data(i)["kind"] == kind]
    h.check("one %s made" % kind, len(found) == 1, [i.Label for i in found])
    return s.sim().current_options(found[0]) if len(found) == 1 else {}


def front():
    return s.face_named(
        s.body(), lambda f: abs(f.BoundBox.YMin) < 1e-6 and abs(f.BoundBox.YMax) < 1e-6
    )


# -- A ------------------------------------------------------------------------------------------
def a_open():
    h.ribbon("Structural Constraints")


def a_choose():
    s.choose("Fission180SimItemType", "Remote")


def a_pick():
    s.click_face(s.body(), s.arm_top(s.body()))
    on = [s.panel_field("Fission180Sim_" + k).isChecked() for k in ("x", "y", "z", "rx", "ry", "rz")]
    h.check("all six held to begin with", on == [True] * 6, on)
    for name, value in (("px", "100"), ("py", "15"), ("pz", "60")):
        s.type_in("Fission180Sim_" + name, value)
    s.click_widget(s.panel_field("Fission180Sim_rz"))


def a_ok():
    h.check("its picture previewed", s.preview_count() > 1, s.preview_count())
    h.shot("remote")
    s.ok()


def a_check():
    opts = options("remote")
    h.check("from the point (100, 15, 60)", opts.get("point") == [100.0, 15.0, 60.0], opts)
    h.check("free to turn about Z only", opts.get("rx") and opts.get("ry") and not opts.get("rz"))
    s.double_click_row("Remote 1")


def a_edit():
    button = s.panel_field("Fission180Sim_rz")
    h.check("Edit shows Rz off", button is not None and not button.isChecked())
    s.click_widget(button)
    s.ok()


# -- B ------------------------------------------------------------------------------------------
def b_open():
    h.check("held about Z again", options("remote").get("rz") is True)
    h.ribbon("Structural Loads")


def b_choose():
    s.choose("Fission180SimItemType", "Bearing Load")


def b_hole():
    s.click_face(s.body(), s.hole_faces(s.body())[0])
    s.type_in("Fission180Sim_magnitude", "200")
    s.choose("Fission180Sim_direction", "Reference")


def b_along():
    p = s.item_panel()
    h.check("the Reference box takes the clicks", p.active == 1, p.active)
    h.check("the vector's rows are gone", not s.panel_field("Fission180Sim_vx").isVisible())
    s.click_face(s.body(), s.arm_top(s.body()))


def b_refused():
    s.ok()
    text = s.message()
    h.check("along the hole: refused", "along the hole's axis" in text, text)
    s.click_face(s.body(), front())


def b_ok():
    p = s.item_panel()
    h.check("still one target", len(p.picks) == 1, p.picks)
    h.check("the front face is the reference", p.reference == (s.body(), front()), p.reference)
    lit = {(e.ObjectName, n) for e in Gui.Selection.getSelectionEx() for n in e.SubElementNames}
    h.check("the hole and the reference are both lit", len(lit) == 2, lit)
    h.check("its arrows previewed", s.preview_count() > 0, s.preview_count())
    h.shot("bearing_reference")
    s.ok()


def b_check():
    vector = options("bearing").get("vector") or [0, 0, 0]
    h.check("into the front face: +Y", abs(vector[1] - 1.0) < 1e-9, vector)
    s.double_click_row("Bearing Load 1")


# -- C ------------------------------------------------------------------------------------------
def c_edit():
    box = s.panel_field("Fission180Sim_direction")
    h.check("Edit shows Reference", box is not None and box.currentText() == "Reference")
    text = s.panel_field("Fission180SimItemReference").text()
    h.check("and its face", "1 face" in text, text)
    s.choose("Fission180Sim_direction", "Angle")


def c_angle():
    s.type_in("Fission180Sim_az", "90")
    s.ok()


def c_check():
    vector = options("bearing").get("vector") or [0, 0, 0]
    h.check("90 degrees from -Y: +X", abs(vector[0] - 1.0) < 1e-9, vector)
    h.ribbon("Solve")


# -- D ------------------------------------------------------------------------------------------
def d_go():
    dialog = s.solve_dialog()
    if h.check("Solve dialog", dialog is not None):
        s.click_widget(dialog.go)


def d_check():
    done = r.summary()
    row = (done.get("reactions") or {}).get("Remote 1") or {}
    h.check("the Remote takes the 200 N", abs(row.get("x", 0.0) + 200.0) < 2.0, row)
    h.check("the loads arrived", (done.get("balance") or {}).get("ok"), done.get("balance"))


h.run(
    "sim_remote_bearing",
    [
        setup,
        enter,
        a_open,
        a_choose,
        a_pick,
        a_ok,
        a_check,
        a_edit,
        b_open,
        b_choose,
        b_hole,
        b_along,
        b_refused,
        b_ok,
        b_check,
        c_edit,
        c_angle,
        c_check,
        d_go,
        s.wait_solved(),
        d_check,
    ],
    paced_by="state",
)
