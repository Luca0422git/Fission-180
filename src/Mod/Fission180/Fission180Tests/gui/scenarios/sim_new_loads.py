# SPDX-License-Identifier: LGPL-2.1-or-later
"""Hydrostatic Pressure, a Force with a Limit Target, Remote Moment, a safety factor's basis per
body and the Reaction Force window, with real clicks, against hand calculations.

A wall 60 x 10 x 40 mm and a post 20 x 20 x 30 mm stand on their own Fixed supports (by script).

A  Structural Loads > Hydrostatic Pressure on the wall's front face: the density starts at water,
   the surface point jumps to the top of the picked face; OK. Its arrows are drawn.
B  Force on the post's top, Direction Type Normal: no Limit Target. Vector: it is offered; ticked,
   its circle starts in the middle of the face; radius 4 typed, Fz -100; OK.
C  Remote Moment on the post's top, about X, "1 N m" typed; OK.
D  Study Materials: Ultimate Tensile Strength in the Post's row only: the box for every row goes
   blank; OK. The Wall's eye is off meanwhile: a body added later is in the study all the same.
   Undo and Redo.
E  Solve; Results; INSPECT > Reaction Force. The wall's support takes density x g x h / 2 x area =
   0.4707 N, and h / 3 times that about the base; the post's 100 N and 1000 N mm; the window says
   the loads arrived. Results Details names each body's own strength.
"""

import FreeCAD as App
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simres_steps as r
from Fission180Tests.gui import simsetup_steps as s
from Fission180Tests.gui import widget_input as w

state = {}
THRUST = 1000e-12 * 9806.65 * 40 / 2 * 60 * 40  # N


def face(body, side, at):
    """The face of the body that lies in the plane `side` (x, y, z) = at."""
    low, high = side.upper() + "Min", side.upper() + "Max"
    return s.face_named(
        body,
        lambda f: abs(getattr(f.BoundBox, low) - at) < 1e-6
        and abs(getattr(f.BoundBox, high) - at) < 1e-6,
    )


def setup():
    doc = App.newDocument("SimNewLoads")
    wall = s.block(doc, "Wall", (60, 10, 40), (0, 0, 0))
    post = s.block(doc, "Post", (20, 20, 30), (90, 0, 0))
    sim = s.sim()
    study = sim.create_study(doc)
    for body in (wall, post):
        sim.add_item(study, "constraint", "fixed", [(body, face(body, "z", 0))])
    doc.recompute()
    h.fit()


def enter():
    s.workspace("Simulation")


def made(kind):
    found = [i for i in s.items("load") if s.sim().item_data(i)["kind"] == kind]
    h.check("one %s made" % kind, len(found) == 1, [i.Label for i in found])
    return s.sim().item_data(found[0])["options"] if len(found) == 1 else {}


def drawn(kind):
    found = [i for i in s.items("load") if s.sim().item_data(i)["kind"] == kind]
    count = s.glyph_counts().get(found[0].Name, 0) if found else 0
    h.check("%s: its picture is drawn" % kind, count >= 1, s.glyph_counts())


def number(name):
    return s.panel_field("Fission180Sim_" + name).text()


# -- A ------------------------------------------------------------------------------------------
def loads():
    h.ribbon("Structural Loads")


def a_choose():
    h.check("Structural Loads opened", s.item_panel() is not None)
    s.choose("Fission180SimItemType", "Hydrostatic Pressure")


def a_pick():
    h.check("water to begin with", number("magnitude").startswith("1000"), number("magnitude"))
    s.click_face(s.body("Wall"), face(s.body("Wall"), "y", 0))


def a_ok():
    p = s.item_panel()
    h.check("the front face picked", len(p.picks) == 1, p.picks)
    h.check("the surface at the top of the face", number("pz").startswith("40"), number("pz"))
    h.check("its arrows previewed", s.preview_count() > 1, s.preview_count())
    h.shot("hydrostatic")
    s.ok()


def a_check():
    opts = made("hydrostatic")
    h.check("1000 kg/m3", abs(opts.get("magnitude", 0) - 1000.0) < 1e-6, opts)
    h.check("surface at z 40", abs(opts.get("point", [0, 0, 0])[2] - 40.0) < 1e-6, opts)
    drawn("hydrostatic")


# -- B ------------------------------------------------------------------------------------------
def b_pick():
    s.click_face(s.body("Post"), face(s.body("Post"), "z", 30))


def b_vector():
    tick = s.panel_field("Fission180Sim_limit_on")
    h.check("Normal: no Limit Target", tick is not None and not tick.isVisible())
    s.choose("Fission180Sim_direction", "Vector")


def b_tick():
    tick = s.panel_field("Fission180Sim_limit_on")
    if not h.check("Vector: Limit Target offered", tick is not None and tick.isVisible()):
        return
    radius = s.panel_field("Fission180Sim_limit")
    h.check("no radius before it is ticked", radius is not None and not radius.isVisible())
    # (the box itself: the widget is as wide as the dialog, and beside the words a click is none)
    w.click(tick, QtCore.QPoint(8, tick.height() // 2))


def b_values():
    centre = [number("p" + a).split()[0] for a in "xyz"]
    h.check("its circle starts in the middle", centre == ["100", "10", "30"], centre)
    for name, value in (("fx", "0"), ("fy", "0"), ("fz", "-100"), ("limit", "4")):
        s.type_in("Fission180Sim_" + name, value)


def b_ok():
    h.check("circle and arrow previewed", s.preview_count() > 0, s.preview_count())
    h.shot("limit_target")
    s.ok()


def b_check():
    opts = made("force")
    h.check("a circle of 4 mm", abs(opts.get("limit", 0) - 4.0) < 1e-9, opts)
    h.check("100 N down", abs(opts.get("magnitude", 0) - 100.0) < 1e-6, opts)
    drawn("force")


# -- C ------------------------------------------------------------------------------------------
def c_choose():
    s.choose("Fission180SimItemType", "Remote Moment")


def c_pick():
    s.click_face(s.body("Post"), face(s.body("Post"), "z", 30))
    for name, value in (("vx", "1"), ("vy", "0"), ("vz", "0"), ("magnitude", "1 N m")):
        s.type_in("Fission180Sim_" + name, value)


def c_ok():
    h.shot("remote_moment")
    s.ok()


def c_check():
    opts = made("remote_moment")
    h.check("1 N m = 1000 N mm", abs(opts.get("magnitude", 0) - 1000.0) < 1e-6, opts)
    drawn("remote_moment")


# -- D ------------------------------------------------------------------------------------------
def bases():
    sim, study = s.sim(), s.active_study()
    return [sim.body_basis(study, s.body(label)) for label in ("Wall", "Post")]


def d_open():
    s.body("Wall").ViewObject.Visibility = False  # (its eye off: it is in the study all the same)
    h.ribbon("Study Materials")


def d_change():
    from fission180 import simulation_dialogs

    p = simulation_dialogs.MaterialsPanel.last
    if not h.check("Study Materials opened", p is not None and not p._closed):
        return
    row = [b.Label for b in p.bodies].index("Post")
    ui.choose(p.bases[row], "Ultimate Tensile Strength")
    h.check("the box for every row is blank", p.basis.currentIndex() == -1, p.basis.currentText())
    h.shot("materials")


def d_ok():
    s.ok()


def d_check():
    h.check("the Post's own basis", bases() == ["yield", "ultimate"], bases())
    kept = [b.Label for b in s.active_study().SimBodies]
    h.check("every body ticked: the study still takes the design's bodies", kept == [], kept)
    s.body("Wall").ViewObject.Visibility = True
    s.undo()


def d_undone():
    h.check("Undo: yield for both", bases() == ["yield", "yield"], bases())
    s.redo()


def d_redone():
    h.check("Redo: the Post's again", bases() == ["yield", "ultimate"], bases())


# -- E ------------------------------------------------------------------------------------------
def e_solve():
    h.check("nothing red", s.light() != "red", s.light())
    h.ribbon("Solve")


def e_go():
    dialog = s.solve_dialog()
    if h.check("Solve dialog", dialog is not None):
        s.click_widget(dialog.go)


def e_results():
    s.close_popup("Fission180SimJobStatus")
    h.check("solved", bool(r.summary().get("stats")), r.summary().get("notes"))


def e_reactions():
    h.check("in the results", r.tab_visible("sim_results"), r.current_tab())
    r.menu("INSPECT", "Reaction Force")


def cells(name):
    table = s.popup_named("Fission180SimReactions").findChild(QtWidgets.QTableWidget, name)
    return {
        table.item(row, 0).text(): [
            float(table.item(row, c).text().replace(",", ""))
            for c in range(1, table.columnCount())
            if table.item(row, c).text() != "-"
        ]
        for row in range(table.rowCount())
    }


def near(value, wanted, percent=2.0):
    return abs(value - wanted) <= abs(wanted) * percent / 100.0


def e_check():
    dialog = s.popup_named("Fission180SimReactions")
    if not h.check("Reaction Force opened", dialog is not None):
        return
    h.shot("reactions")
    for name in ("Fission180SimReactionTable", "Fission180SimLoadTable"):
        bar = dialog.findChild(QtWidgets.QTableWidget, name).horizontalScrollBar()
        h.check("%s: every column in sight" % name, bar.maximum() == 0, bar.maximum())
    held = cells("Fission180SimReactionTable")
    wall, post = held["Fixed 1"], held["Fixed 2"]
    h.check("the wall holds the water: %.4f N" % THRUST, near(abs(wall[1]), THRUST), wall)
    turn = THRUST * 40.0 / 3.0
    h.check("a third of the height up: %.3f N mm" % turn, near(abs(wall[4]), turn, 3.0), wall)
    h.check("the post holds 100 N", near(post[2], 100.0, 0.5), post)
    h.check("and 1000 N mm about X, no more", near(abs(post[4]), 1000.0, 0.5), post)
    h.check("the circle's force through its middle", abs(post[5]) < 3.0, post)
    given = cells("Fission180SimLoadTable")
    h.check("the loads listed with their sums", "All loads" in given, given)
    text = dialog.findChild(QtWidgets.QLabel, "Fission180SimBalance").text()
    h.check("the loads arrived", "arrived" in text, text)
    s.click_widget(dialog.findChild(QtWidgets.QPushButton, "Fission180SimReactionsClose"))


def e_bodies():
    from fission180 import simulation_results

    rows = {row["body"]: row for row in simulation_results.body_rows(s.active_study())}
    h.check(
        "each body judged by its own strength",
        [rows[b]["basis"] for b in ("Wall", "Post")] == ["yield", "ultimate"]
        and rows["Post"]["strength"] > rows["Wall"]["strength"],
        rows,
    )


h.run(
    "sim_new_loads",
    [
        setup,
        enter,
        loads,
        a_choose,
        a_pick,
        a_ok,
        a_check,
        loads,
        b_pick,
        b_vector,
        b_tick,
        b_values,
        b_ok,
        b_check,
        loads,
        c_choose,
        c_pick,
        c_ok,
        c_check,
        d_open,
        d_change,
        d_ok,
        d_check,
        d_undone,
        d_redone,
        e_solve,
        e_go,
        s.wait_solved(),
        e_results,
        e_reactions,
        e_check,
        e_bodies,
    ],
    paced_by="state",
)
