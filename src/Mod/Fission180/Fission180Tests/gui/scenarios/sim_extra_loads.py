# SPDX-License-Identifier: LGPL-2.1-or-later
"""LOADS > Linear and Angular Global Load, Point Mass (Auto) and (Manual), CONSTRAINTS > Bolt
Connector and Rigid Body Connector with real clicks, on the bracket with a block (the "Motor")
on its plate.

A  Linear Global Load: Direction Type Normal, a click on the plate's top, Magnitude 5 g; OK:
   49033 mm/s2 down in the browser and the study, its arrow drawn. Undo, Redo.
B  Angular Global Load: Direction Type Pick, a click on a hole's wall; 3000 rpm; OK: about the
   hole's axis. Cancel of a second one leaves nothing.
C  Point Mass (Auto): a click on the Motor, then the Faces box and the plate's top; the dialog
   says what it weighs; OK: the Motor is out of the study.
D  Bolt Connector: the hole's upper edge, then (seen from below) its lower edge; the bolt takes
   the hole's 8 mm; OK is refused with a preload of 0, kept with 2000 N. Edit from the browser:
   7 mm typed, OK; Undo: 8 mm again.
E  Rigid Body Connector: a corner of the arm as the anchor, then its top face; OK.
F  Point Mass (Manual): the point starts at the middle of the picked face.
"""

import FreeCAD as App

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as s

state = {}


def start():
    s.block(s.doc(), "Motor", (20, 14, 12), (40, 8, 6))
    s.sim().create_study(s.doc())
    h.fit()
    s.workspace("Simulation")


def panel():
    from fission180 import simulation_extras_ui

    p = simulation_extras_ui.ExtraPanel.last
    return p if p is not None and not p._closed else None


def item(label):
    return next((i for i in s.items() if i.Label == label), None)


def options(label):
    found = item(label)
    return s.sim().item_data(found)["options"] if found is not None else {}


def opened(title):
    p = panel()
    return h.check("%s opened" % title, p is not None and p.title == title, p and p.title)


def free_plate():
    """A point of the plate's top beside the Motor and the holes."""
    return App.Vector(28, 15, 6)


# -- A ------------------------------------------------------------------------------------------
def a_open():
    h.check("in SIMULATION with the study", s.active_study() is not None)
    s.menu_item("LOADS", "Linear Global Load")


def a_fill():
    if not opened("Linear Global Load"):
        return
    s.choose("Fission180Sim_direction", "Normal")
    h.click(free_plate())
    s.type_in("Fission180Sim_magnitude", "5 g")


def a_ok():
    h.check("its arrow is previewed", panel() and _preview() == 1, _preview())
    h.check("no complaint", s.message() == "", s.message())
    s.ok()


def _preview():
    from fission180 import simulation_glyphs

    return simulation_glyphs.preview_count()


def a_made():
    opts = options("Linear Global Load 1")
    h.check("5 g kept", abs(opts.get("magnitude", 0) - 5 * 9806.65) < 1e-6, opts)
    from fission180 import simulation_extras as extras

    d = extras.reference(item("Linear Global Load 1"))[1]
    h.check("into the plate: down", abs(d[2] + 1) < 1e-9, d)
    h.check("in the browser", "Linear Global Load 1" in s.browser_labels(), s.browser_labels())
    h.check("its arrow is drawn", 1 in s.glyph_counts().values(), s.glyph_counts())
    s.undo()


def a_undone():
    h.check("one Undo takes it back", not s.items(), [i.Label for i in s.items()])
    s.redo()


# -- B ------------------------------------------------------------------------------------------
def b_open():
    h.check("Redo: back", item("Linear Global Load 1") is not None)
    s.menu_item("LOADS", "Angular Global Load")


def b_fill():
    if not opened("Angular Global Load"):
        return
    s.choose("Fission180Sim_direction", "Pick")
    bracket = s.body("Bracket")
    s.click_face(bracket, s.hole_faces(bracket)[0])
    s.type_in("Fission180Sim_velocity", "3000 rpm")


def b_ok():
    h.check("no complaint", s.message() == "", s.message())
    s.ok()


def b_made():
    from fission180 import simulation_extras as extras

    load = item("Angular Global Load 1")
    if h.check("made", load is not None):
        h.check("3000 rpm", abs(options(load.Label)["velocity"] - 314.159265) < 1e-5)
        point, axis = extras.reference(load)
        h.check("about the hole", abs(point[0] - 10) < 1e-6 and abs(abs(axis[2]) - 1) < 1e-9, (point, axis))
    state["count"] = len(s.items())
    s.menu_item("LOADS", "Angular Global Load")


def b_cancel():
    s.cancel()


# -- C ------------------------------------------------------------------------------------------
def c_open():
    h.check("Cancel leaves nothing", len(s.items()) == state["count"])
    s.menu_item("LOADS", "Point Mass (Auto)")


def c_body():
    if opened("Point Mass (Auto)"):
        h.click(App.Vector(50, 15, 18))


def c_faces():
    p = panel()
    h.check("the Motor is picked", [b.Label for b, _s in p.picks["body"]] == ["Motor"], p.picks)
    s.click_widget(p.selects["to"].button)
    h.click(free_plate())


def c_ok():
    # 20 x 14 x 12 mm of the default steel
    h.check("what it weighs is said", "0.026" in s.message(), s.message())
    s.ok()


def c_made():
    names = [b.Label for b in s.sim().study_bodies(s.active_study())]
    h.check("the Motor is out of the study", names == ["Bracket"], names)


# -- D ------------------------------------------------------------------------------------------
def d_open():
    s.menu_item("CONSTRAINTS", "Bolt Connector")


def d_head():
    if opened("Bolt Connector"):
        # (a point of the rim that is seen from the default view: the far side)
        h.click(App.Vector(10 - 4 * 0.7071067, 22 + 4 * 0.7071067, 6))


def d_turn():
    p = panel()
    h.check("the head's edge", len(p.picks["head"]) == 1 and p.active == "nut", p.picks)
    h.view().viewBottom()
    h.fit(iso=False)


def d_nut():
    h.click(App.Vector(10, 18, 0))


def d_refused():
    p = panel()
    h.check("the nut's edge", len(p.picks["nut"]) == 1, p.picks)
    h.check("the hole's 8 mm", p.fields["diameter"].text() == "8 mm", p.fields["diameter"].text())
    h.check("its size is said", "8 mm, 6 mm long" in s.message(), s.message())
    s.choose("Fission180Sim_preload", "Axial Force")
    s.type_in("Fission180Sim_force", "0")
    s.ok()


def d_ok():
    h.check("0 N refused", panel() is not None and "above 0" in s.message(), s.message())
    s.type_in("Fission180Sim_force", "2 kN")
    h.shot("bolt")
    s.ok()


def d_made():
    opts = options("Bolt Connector 1")
    h.check("2000 N", opts.get("force") == 2000.0 and opts.get("preload") == "axial", opts)
    h.check("the diameter stays the hole's", opts.get("diameter") == 0.0, opts)
    h.fit()
    s.double_click_row("Bolt Connector 1")


def d_edit():
    if opened("Bolt Connector"):
        s.type_in("Fission180Sim_diameter", "7")
        s.ok()


def d_edited():
    from fission180 import simulation_extras as extras

    bolt = item("Bolt Connector 1")
    h.check("7 mm", extras.bolt_frame(bolt)["diameter"] == 7.0, options(bolt.Label))
    h.check("the picks as they were", extras.roles_of(bolt).count("head") == 1)
    s.undo()


def d_undone():
    from fission180 import simulation_extras as extras

    d = extras.bolt_frame(item("Bolt Connector 1"))["diameter"]
    h.check("Undo: 8 mm again", abs(d - 8.0) < 1e-9, d)


# -- E ------------------------------------------------------------------------------------------
def e_open():
    s.menu_item("CONSTRAINTS", "Rigid Body Connector")


def e_anchor():
    if opened("Rigid Body Connector"):
        h.click(App.Vector(80, 0, 36))


def e_face():
    p = panel()
    h.check("the corner is the anchor", [n[:6] for _b, n in p.picks["anchor"]] == ["Vertex"], p.picks)
    bracket = s.body("Bracket")
    s.click_face(bracket, s.arm_top(bracket))


def e_ok():
    s.ok()


def e_made():
    h.check("made", item("Rigid Body Connector 1") is not None, s.message())


# -- F ------------------------------------------------------------------------------------------
def f_open():
    s.menu_item("LOADS", "Point Mass (Manual)")


def f_face():
    if opened("Point Mass (Manual)"):
        bracket = s.body("Bracket")
        s.click_face(bracket, s.arm_top(bracket))


def f_ok():
    s.type_in("Fission180Sim_mass", "500 g")
    s.ok()


def f_made():
    opts = options("Point Mass (Manual) 1")
    h.check("0.5 kg", abs(opts.get("mass", 0) - 0.5) < 1e-9, opts)
    h.check("at the face's middle", [round(c, 3) for c in opts.get("point", [])] == [77, 15, 36], opts)
    checks = [t for level, t in s.sim().precheck(s.active_study()) if "weighs nothing" in t]
    h.check("a global load acts: it weighs", not checks, checks)


h.run(
    "sim_extra_loads",
    [
        s.new_bracket("SimExtras"),
        start,
        a_open,
        a_fill,
        a_ok,
        a_made,
        a_undone,
        b_open,
        b_fill,
        b_ok,
        b_made,
        b_cancel,
        c_open,
        c_body,
        c_faces,
        c_ok,
        c_made,
        d_open,
        d_head,
        d_turn,
        d_nut,
        d_refused,
        d_ok,
        d_made,
        d_edit,
        d_edited,
        d_undone,
        e_open,
        e_anchor,
        e_face,
        e_ok,
        e_made,
        f_open,
        f_face,
        f_ok,
        f_made,
    ],
    paced_by="state",
)
