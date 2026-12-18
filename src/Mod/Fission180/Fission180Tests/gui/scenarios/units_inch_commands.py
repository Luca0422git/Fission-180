# SPDX-License-Identifier: LGPL-2.1-or-later
"""Seven commands in a design in inches, with real input, then saved and opened again (units
hunt, per-command pass). Every value is typed as a person in an inch design types it: a
fraction or a mixed number, no unit (the design's), finished with Enter, Tab or OK as the
dialog is used. Each command's effect is checked in inches; then Ctrl+S, the tab closed, the
file opened: the same bodies, still in inches, and a step's dialog shows inches.

  A  Browser > Units: Inch. A sketch 2 x 1 1/2 in, E, "1/2" Enter: a plate 1/2 in thick.
  B  Q on the top, "1/4" Enter: 3/4 in thick (Press Pull's box spent the first Enter on its
     fraction text before).
  C  MODIFY > Offset Face, the +X side, "1/8" Enter: 2 1/8 in long.
  D  Hole on the top, Simple, Diameter "1/4", Depth "3/8", OK: a hole 1/4 in across.
     Exactly 3/8 in deep: the box shows 0.37 in, and FreeCAD read that back when the focus
     left the box (the hole was 0.37 in deep).
  G  Shell, the plate's bottom, Inside Thickness "1/16" Tab, OK: a wall 1/16 in thick.
  E  M on the plate, Z Distance "1 1/2" Tab, OK: 1 1/2 in higher.
  F  Rectangular Pattern of the plate along X, quantity 2, spacing "2 1/2" Tab, OK: a copy
     2 1/2 in along.
  H  A sketch on XZ (1/2 x 1 in, 3 in from the Z axis), Revolve round Z, 90 deg, OK.
  R  Ctrl+S, close, open again: still in inches, every body the same, the Extrude dialog
     shows 0.5 in."""

import math
import os
import shutil

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import dialog_input as di
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import hole_steps as hs
from Fission180Tests.gui import pattern_steps as ps
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import regress_steps as r
from Fission180Tests.gui import timeline_input as ti

V = App.Vector
IN = 25.4
OUT = os.path.join(h.OUT_DIR, "units-inch-commands")
s = {}
L, W, T = 2 * IN, 1.5 * IN, 0.5 * IN  # the plate


def design():
    return App.getDocument(s["design"])


def panel():
    from fission180 import taskui

    return taskui.current()


def plate():
    found = r.bodies()
    return found[0] if found else None


def box(obj=None):
    obj = obj or plate()
    return obj.Shape.BoundBox if obj is not None else None


def near(a, c, tol=1e-4):
    return a is not None and abs(a - c) <= tol * max(1.0, abs(c))


def _closed():
    return panel() is None


# -- A ------------------------------------------------------------------------------------------
def a_new():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("InchCommands")
    s["design"] = App.ActiveDocument.Name
    shutil.rmtree(OUT, ignore_errors=True)  # (a run before: the design and its versions)
    os.makedirs(OUT, exist_ok=True)
    h.fit()


def a_units():
    ti.click_row("Units: mm")


def a_inch():
    from fission180 import browser_ui

    p = browser_ui.UnitsPanel.last
    h.check("the units panel opens", p is not None and not p._closed)
    if p is not None:
        di.choose(p.form.findChild(QtWidgets.QComboBox, "Fission180UnitType"), "Inch")
        h.task_button("OK")


a_inch.done = lambda: design().UnitSystem.startswith("Imperial decimal")
a_inch.done_what = "the design is in inches"


def a_sketch():
    h.ribbon("Create Sketch")


def a_plane():
    pl.click_on_plane(V(12, -8, 0))


def a_draw():
    sk = h.in_sketch()
    h.check("A sketch open", sk is not None)
    if sk:
        h.draw_rectangle(sk, 0, 0, L, W)


def a_finish():
    h.ribbon("Finish Sketch")


def a_extrude():
    h.fit()
    h.press("e")


def _type(field_widget, text, finish="enter"):
    b.type_into(field_widget, text)
    if finish == "enter":
        b.press_enter(field_widget)
    elif finish == "tab":
        from PySide6 import QtTest  # (Tab: the box is left as a person leaves it)

        QtTest.QTest.keyClick(field_widget, QtCore.Qt.Key_Tab)
        QtWidgets.QApplication.processEvents()


def a_distance():
    p = panel()
    field = getattr(getattr(p, "distance", None), "widget", None)
    if h.check("A Extrude's Distance box", field is not None):
        _type(field, "1/2")


a_distance.done = lambda: _closed() and plate() is not None
a_distance.done_what = "the plate is made and the dialog closed (one Enter)"


def a_made():
    bb = box()
    h.check("A '1/2' is 1/2 in thick", near(bb.ZLength, T), bb)
    h.check("A the plate is 2 x 1 1/2 in", near(bb.XLength, L) and near(bb.YLength, W), bb)
    h.press(QtCore.Qt.Key_Escape)
    Gui.Selection.clearSelection()
    h.click_empty()
    h.fit()
    h.press("q")


# -- B Press Pull --------------------------------------------------------------------------------
a_made.done = lambda: panel() is not None
a_made.done_what = "Press Pull open"


def b_top():
    h.click(V(L / 2, W / 2, T))


def b_value():
    p = panel()
    h.check("B the top face is picked", p is not None and getattr(p, "target", None) is not None)
    if p is not None:
        _type(p.field.widget, "1/4")


b_value.done = _closed
b_value.done_what = "Press Pull finished with one Enter"


def b_made():
    bb = box()
    h.check("B Press Pull '1/4': 3/4 in thick", near(bb.ZLength, 0.75 * IN), bb)
    s["t"] = 0.75 * IN
    Gui.Selection.clearSelection()
    h.click_empty()
    h.fit()
    from Fission180Tests.gui import direct_steps as d

    d.ribbon_menu("MODIFY", "Offset Face")


b_made.done = lambda: panel() is not None and getattr(panel(), "title", "") == "Offset Face"
b_made.done_what = "Offset Face open"


# -- C Offset Face -------------------------------------------------------------------------------
def c_side():
    h.click(V(L, W / 2, s["t"] / 2))


def c_value():
    p = panel()
    h.check("C the +X side is picked", p is not None and getattr(p, "target", None) is not None)
    if p is not None:
        _type(p.field.widget, "1/8")


c_value.done = _closed
c_value.done_what = "Offset Face finished with one Enter"


def c_made():
    bb = box()
    h.check("C Offset Face '1/8': 2 1/8 in long", near(bb.XLength, 2.125 * IN), bb)
    s["volume_c"] = r.volume(plate())
    Gui.Selection.clearSelection()
    h.click_empty()
    h.fit()
    h.ribbon("Hole")


c_made.done = lambda: hs.hole_panel() is not None
c_made.done_what = "the Hole dialog"


# -- D Hole --------------------------------------------------------------------------------------
HOLE_AT = V(0.5 * IN, 0.75 * IN, 0.75 * IN)


def d_place():
    h.click(HOLE_AT)


def d_simple():
    p = hs.hole_panel()
    h.check("D the hole is placed", p is not None and getattr(p, "target", None) is not None, hs.message(p))
    if p is not None and p.tap_type.currentData() != "simple":
        b.choose(p.tap_type, "Simple")


def d_diameter():
    hs.type_into(hs.hole_panel().diameter.widget, "1/4")


def d_depth():
    hs.type_into(hs.hole_panel().depth.widget, "3/8")


def d_ok():
    p = hs.hole_panel()
    h.check("D Diameter '1/4' is 1/4 in", near(p.diameter.value(), IN / 4), p.diameter.text() if hasattr(p.diameter, "text") else p.diameter.value())
    h.check("D Depth '3/8' is 3/8 in", near(p.depth.value(), 3 * IN / 8), p.depth.value())
    h.task_button("OK")


d_ok.done = lambda: hs.hole_panel() is None
d_ok.done_what = "the Hole dialog closed"


def d_made():
    cut = s["volume_c"] - r.volume(plate())
    cylinder = math.pi * (IN / 8) ** 2 * (3 * IN / 8)
    cone = math.pi * (IN / 8) ** 2 * (IN / 8 / math.tan(math.radians(59))) / 3
    h.check("D a hole 1/4 in across, 3/8 in deep", cylinder * 0.999 < cut < (cylinder + cone) * 1.001, (cut, cylinder, cone))
    walls = [f for f in plate().Shape.Faces if f.Surface.__class__.__name__ == "Cylinder"]
    depth = walls[0].BoundBox.ZLength if walls else None
    h.check("D exactly 3/8 in deep (not the 0.37 the box shows)", near(depth, 3 * IN / 8, 1e-7), depth)
    s["volume_f"] = r.volume(plate())  # (before Shell: its dialog shows the shell at once)
    Gui.Selection.clearSelection()
    h.click_empty()
    h.fit()
    h.ribbon("Shell")


d_made.done = lambda: panel() is not None and getattr(panel(), "title", "") == "Shell"
d_made.done_what = "Shell open"


# -- G Shell -------------------------------------------------------------------------------------
def g_bottom():
    Gui.ActiveDocument.ActiveView.viewBottom()
    h.fit(iso=False)
    h.click(V(1.5 * IN, 1.2 * IN, 0))


def g_value():
    p = panel()
    h.check("G the bottom face is picked", p is not None and p.has_picks(), p and p.names())
    if p is not None:
        _type(p.inside.widget, "1/16", finish="tab")


def g_ok():
    p = panel()
    h.check("G Inside Thickness '1/16' is 1/16 in", near(p.inside.value(), IN / 16), p.inside.value())
    h.task_button("OK")  # (the box loses the focus: 1/16 stays 1/16)


g_ok.done = _closed
g_ok.done_what = "Shell closed"


def g_made():
    v = r.volume(plate())
    h.check("G the plate is hollow now", 0 < v < 0.6 * s["volume_f"], (v, s["volume_f"]))
    bb = box()
    h.check("G its outside is the same", near(bb.ZLength, 0.75 * IN) and near(bb.XLength, 2.125 * IN), bb)
    s["volume_d"] = v
    s["z0"] = bb.ZMin
    Gui.Selection.clearSelection()
    h.click_empty()
    h.fit()
    h.press("m")


g_made.done = lambda: panel() is not None and getattr(panel(), "title", "") == "Move/Copy"
g_made.done_what = "Move/Copy open"


# -- E Move --------------------------------------------------------------------------------------
def e_pick():
    h.click(V(1.5 * IN, 0.2 * IN, 0.75 * IN))


def e_value():
    p = panel()
    h.check("E the plate is picked", p is not None and p.options.get("bodies") == [plate()], p and p.options.get("bodies"))
    if p is not None:
        _type(p.distance_fields[2].widget, "1 1/2", finish="tab")


def e_ok():
    h.check("E Z Distance '1 1/2' is 1 1/2 in", near(panel().distance_fields[2].value(), 1.5 * IN), panel().distance_fields[2].value())
    h.task_button("OK")


e_ok.done = _closed
e_ok.done_what = "Move closed"


def e_made():
    h.check("E moved 1 1/2 in up", near(box().ZMin - s["z0"], 1.5 * IN), box())
    h.check("E the same plate", near(r.volume(plate()), s["volume_d"]), r.volume(plate()))
    Gui.Selection.clearSelection()
    h.click_empty()
    h.fit()
    h.ribbon("Rectangular Pattern")


e_made.done = lambda: ps.panel() is not None
e_made.done_what = "Rectangular Pattern open"


# -- F Rectangular Pattern -----------------------------------------------------------------------
def f_bodies():
    b.choose(ps.panel().pattern_type, "Bodies")


def f_part():
    h.fit()
    h.click(V(1.5 * IN, 0.2 * IN, 2.25 * IN))


def f_box():
    ps.click_box("direction")


def f_axis():
    h.fit()
    pl.click_on_plane(V(-12, 0, 0))


def f_values():
    p = ps.panel()
    b.choose(p.distribution, "Spacing")
    ps.type_quantity(p.quantity, 2)
    _type(p.distance_field.widget, "2 1/2", finish="tab")


def f_ok():
    p = ps.panel()
    h.check("F spacing '2 1/2' is 2 1/2 in", near(p.distance_field.value(), 2.5 * IN), p.distance_field.value())
    h.task_button("OK")


f_ok.done = lambda: ps.panel() is None
f_ok.done_what = "the pattern dialog closed"


def f_made():
    found = r.bodies()
    xs = sorted(round(o.Shape.BoundBox.XMin, 6) for o in found)
    h.check("F a copy 2 1/2 in along X", len(found) == 2 and near(xs[1] - xs[0], 2.5 * IN), (xs, r.bodies_summary()))
    Gui.Selection.clearSelection()
    h.click_empty()
    h.fit()
    h.ribbon("Create Sketch")


# -- H Revolve -----------------------------------------------------------------------------------
def h_plane():
    pl.click_square("XZ_Plane")


def h_draw():
    sk = h.in_sketch()
    h.check("H a sketch on XZ", sk is not None)
    if sk:
        s["sk_r"] = sk.Name
        h.draw_rectangle(sk, -3.5 * IN, 0, -3 * IN, IN)


def h_finish():
    h.ribbon("Finish Sketch")


def h_revolve():
    Gui.Selection.clearSelection()
    h.fit()
    s["bodies_before"] = len(r.bodies())
    h.ribbon("Revolve")


def h_axis():
    p = panel()
    h.check("H the Revolve dialog takes the profile", p is not None and bool(getattr(p, "profiles", None)))
    h.fit()
    pl.click_on_plane(V(0, 0, 32))


def h_angle():
    _type(panel().angle.widget, "90", finish="tab")


def h_ok():
    h.task_button("OK")


h_ok.done = _closed
h_ok.done_what = "Revolve closed"


def h_made():
    found = r.bodies()
    ring = [o for o in found if o.Shape.BoundBox.XMax < 1e-6]
    want = math.pi / 4 * ((3.5 * IN) ** 2 - (3 * IN) ** 2) * IN
    h.check("H a quarter ring 1/2 x 1 in, 3 in out", len(ring) == 1 and near(r.volume(ring[0]), want), (r.bodies_summary(), want))
    s["before"] = {o.Label: (round(r.volume(o), 4), tuple(round(v, 4) for v in (o.Shape.BoundBox.XMin, o.Shape.BoundBox.YMin, o.Shape.BoundBox.ZMin, o.Shape.BoundBox.XMax, o.Shape.BoundBox.YMax, o.Shape.BoundBox.ZMax))) for o in found}
    h.check("H three bodies", len(found) == 3, r.bodies_summary())


# -- R save and open again -----------------------------------------------------------------------
def r_save():
    h.press(QtCore.Qt.Key_S, QtCore.Qt.ControlModifier)


def r_dialog():
    from Fission180Tests.gui import versions_input as vi

    s["path"] = os.path.join(OUT, "inch-commands.FCStd")
    if h.check("R the Save dialog", vi.save_dialog() is not None, h.popups()):
        vi.fill_save_dialog("inch-commands", OUT)
        vi.click_save()


r_dialog.done = lambda: os.path.isfile(s.get("path", "")) and design().FileName == s["path"]
r_dialog.done_what = "the design saved"


def r_close():
    from Fission180Tests.gui import polish2_steps as p2

    p2.close_tab(design())


r_close.done = lambda: s["design"] not in App.listDocuments()
r_close.done_what = "the design's tab closed"


def r_open():
    s["design"] = App.openDocument(s["path"]).Name  # (File > Open's system dialog)
    h.fit()


def r_same():
    from fission180 import design_units

    h.check("R still in inches", design_units.length_unit(design()) == "in", design().UnitSystem)
    found = r.bodies()
    now = {o.Label: (round(r.volume(o), 4), tuple(round(v, 4) for v in (o.Shape.BoundBox.XMin, o.Shape.BoundBox.YMin, o.Shape.BoundBox.ZMin, o.Shape.BoundBox.XMax, o.Shape.BoundBox.YMax, o.Shape.BoundBox.ZMax))) for o in found}
    h.check("R every body the same", now == s["before"], (now, s["before"]))
    broken = [o.Label for o in design().Objects if "Invalid" in o.State or "Error" in o.State]
    h.check("R no step broken", not broken, broken)
    pads = [t for t in ti.titles() if t.startswith("Extrude")]
    h.check("R the Extrude in the timeline", bool(pads), ti.titles())
    if pads:
        ti.double_click(pads[0])


def r_dialog_inches():
    p = panel()
    field = getattr(getattr(p, "distance", None), "widget", None)
    text = field.findChild(QtWidgets.QLineEdit).text() if field is not None else ""
    number, _, unit = text.partition(" ")
    h.check("R the Extrude dialog shows 0.5 in", unit == "in" and near(float(number or "nan"), 0.5), text)
    h.task_button("Cancel")


r_same.done = lambda: panel() is not None
r_same.done_what = "the Extrude dialog"


h.run(
    "units_inch_commands",
    [
        a_new, a_units, a_inch, a_sketch, a_plane, a_draw, a_finish, a_extrude, a_distance, a_made,
        b_top, b_value, b_made,
        c_side, c_value, c_made,
        d_place, d_simple, d_diameter, d_depth, d_ok, d_made,
        g_bottom, g_value, g_ok, g_made,
        e_pick, e_value, e_ok, e_made,
        f_bodies, f_part, f_box, f_axis, f_values, f_ok, f_made,
        h_plane, h_draw, h_finish, h_revolve, h_axis, h_angle, h_ok, h_made,
        r_save, r_dialog, r_close, r_open, r_same, r_dialog_inches,
    ],
    paced_by="state",
)
