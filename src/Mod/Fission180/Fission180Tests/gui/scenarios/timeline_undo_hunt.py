# SPDX-License-Identifier: LGPL-2.1-or-later
"""The timeline and Undo hunt of 2026-12-21 (docs/fission180/dev/hunt-reports/timeline-undo.md)
in the window. The designs are set up through the AI tools; what is tested is real input.

  M  Two bodies; Roll History Marker Here on Extrude 1, then Create Sketch on XY: the new
     sketch goes in at the marker, right after Extrude 1 (it went in after the second body's
     step, among the rolled-back ones, and disappeared).
  H  The marker before an extrude's sketch, the extrude deleted: its sketch stays hidden until
     the marker passes it (Fusion shows the sketch of a deleted extrude; it showed at once).
  D  A box and its Mirror (a second body): Delete on Mirror 1 takes both away as one undo step
     (the copy went a moment later, as an undo step of its own); one Undo brings both back.
  C  Two components; the marker before the second, active one: the design itself takes new
     work (a sketch went into the hidden component); rolled forward it is active again. Both
     components selected in the browser and deleted: one undo step.
  O  A pattern of components, saved and opened again: the hidden steps its copies are built
     from stay hidden (they came on, and stayed in view with a copy's body switched off).
  V  A construction plane suppressed with the marker before it, then the marker to the end and
     Unsuppress Features: it is shown again (it stayed hidden for good). Unsuppressed with the
     marker before it, it stays hidden until the marker passes it (it showed at once).
  S  A rounded plate with a boss sketched on its top; the plate's sketch edited into a circle:
     its corner rounds turn red. Ctrl+Z: everything as before, the boss's sketch on the top
     face (it stayed red, on another face: that was changed after the undo step had closed).
  F  Fillet, then Chamfer, opened and Ctrl+Z before anything is picked: the dialog closes and
     no undo step stays open (the next change was filed under "Fillet").
  L  Thirty changes in a row, Ctrl+Z thirty times: all undone (FreeCAD kept the last 20 only).
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import timeline_input as t

S = {}
HOST = {}


def doc():
    return App.ActiveDocument


def ai(tool, **args):
    from fission180.ai import bridge, executor

    if "host" not in HOST:
        HOST["host"] = bridge.GuiHost()
    answer = executor.run(tool, args, HOST["host"])
    h.check("set-up: %s" % tool, not answer.get("is_error"), answer.get("text", "")[:200])


def box(x, **more):
    size = {"length": 10, "width": 10, "height": 10}
    ai("primitive", kind="box", plane="XY", x=x, y=0, **size, **more)


def row():
    return [(i.display, i.state) for i in t.tl().items()]


def body_count():
    return len([o for o in doc().Objects if o.TypeId == "PartDesign::Body"])


# -- M -------------------------------------------------------------------------------------------
def m_setup():
    Gui.activateWorkbench("Fission180Workbench")
    ai("new_design", name="UndoHunt")
    ai("create_sketch", plane="XY", geometry=[{"rect": [0, 0, 40, 30]}])
    ai("extrude", profile="Sketch1", distance=10)
    box(80, operation="new_body")
    ai("activate", target="Body")
    h.fit()


def m_roll():
    t.menu("Extrude 1", "Roll History Marker Here")


m_roll.done = lambda: row()[-1] == ("Box 1", "rolled_back")
m_roll.done_what = "Box 1 rolled back"


def m_sketch():
    h.fit()
    h.ribbon("Create Sketch")


m_sketch.done = lambda: pl.picker() is not None
m_sketch.done_what = "the plane squares"


def m_plane():
    pl.click_square("XY_Plane")


m_plane.done = lambda: h.in_sketch() is not None
m_plane.done_what = "the sketch open"


def m_draw():
    S["sketch"] = h.in_sketch().Name
    h.draw_rectangle(h.in_sketch(), 5, 5, 15, 15)


def m_finish():
    h.ribbon("Finish Sketch")


m_finish.done = lambda: h.in_sketch() is None
m_finish.done_what = "the sketch closed"


def m_made():
    want = [
        ("Sketch 1", "done"),
        ("Extrude 1", "done"),
        ("Sketch 2", "done"),
        ("Box 1", "rolled_back"),
    ]
    h.check("M the new sketch is at the marker, not after it", row() == want, row())
    h.check("M ...and shown", t.shown(doc().getObject(S["sketch"])))
    t.playback("end")


m_made.done = lambda: all(state == "done" for _n, state in row())
m_made.done_what = "the marker at the end"


# -- H -------------------------------------------------------------------------------------------
def h_setup():
    ai("new_design", name="UndoHuntHidden")
    box(0)
    ai("create_sketch", plane="XY", offset=10, geometry=[{"circle": [5, 5, 2]}])
    ai("extrude", profile="Sketch1", distance=5, operation="join")
    h.fit()


def h_roll():
    t.menu("Box 1", "Roll History Marker Here")


h_roll.done = lambda: ("Extrude 1", "rolled_back") in row()
h_roll.done_what = "Extrude 1 rolled back"


def h_delete():
    t.menu("Extrude 1", "Delete")


h_delete.done = lambda: "Extrude 1" not in t.titles()
h_delete.done_what = "Extrude 1 deleted"


def h_deleted():
    h.check("H its sketch, after the marker, stays hidden", not t.shown(t.obj("Sketch 1")))
    t.drag_marker(to_end=True)


h_deleted.done = lambda: row()[-1] == ("Sketch 1", "done")
h_deleted.done_what = "the marker at the end"


def h_shown():
    h.check("H ...and shows once the marker passes it", t.shown(t.obj("Sketch 1")))


# -- D -------------------------------------------------------------------------------------------
def d_setup():
    ai("new_design", name="UndoHuntMirror")
    box(20)
    ai("mirror", bodies=["Primitive1"], plane="YZ")
    S["undo"] = len(doc().UndoNames)
    h.check("D two bodies", body_count() == 2, body_count())
    h.fit()


def d_delete():
    t.menu("Mirror 1", "Delete")


d_delete.done = lambda: t.titles() == ["Box 1"] and body_count() == 1
d_delete.done_what = "the mirror and its copy gone"


def d_deleted():
    names = list(doc().UndoNames)
    h.check("D ...as one undo step", len(names) == S["undo"] + 1, names[:3])
    t.undo()


d_deleted.done = lambda: t.titles() == ["Box 1", "Mirror 1"]
d_deleted.done_what = "Mirror 1 back"


def d_undone():
    h.check("D one Undo brings its body back too", body_count() == 2, body_count())


# -- C -------------------------------------------------------------------------------------------
def c_setup():
    from fission180 import components

    ai("new_design", name="UndoHuntParts")
    ai("new_component", label="Base")
    box(0)
    ai("new_component", label="Wheel")
    box(40)
    S["wheel"] = components.active_component(doc())
    h.check("C Wheel is active", S["wheel"] is not None and S["wheel"].Label == "Wheel", S["wheel"])
    ai("pattern_components", component="Wheel", kind="circular", axis="Z", quantity=3)
    components.set_active(None, doc())
    h.fit()


def c_roll():
    t.menu("Box 1", "Roll History Marker Here")


c_roll.done = lambda: ("Wheel", "rolled_back") in row()
c_roll.done_what = "Wheel rolled back"


def c_rolled():
    from fission180 import components

    components.set_active(S["wheel"], doc())
    active = components.active_component(doc())
    h.check("C Wheel is after the marker: the design is active", active is None, active)
    t.playback("end")


c_rolled.done = lambda: ("Wheel", "done") in row() or not row()
c_rolled.done_what = "the marker at the end"


def c_forward():
    from fission180 import components

    active = components.active_component(doc())
    h.check("C at the end Wheel is the active one again", active is S["wheel"], active)
    t.playback("start")


c_forward.done = lambda: ("Wheel", "rolled_back") in row() and len(row()) > 3
c_forward.done_what = "the marker at the start"


def c_body():
    from fission180 import commands, components

    body = commands.ensure_body()
    inside = components.container_of(body)
    h.check("C at the start a new sketch goes into the design, not Wheel", inside is None, inside)
    components.set_active(None, doc())
    t.playback("end")


c_body.done = lambda: bool(row()) and all(state == "done" for _n, state in row())
c_body.done_what = "the marker at the end again"


# -- O -------------------------------------------------------------------------------------------
def hidden_steps():
    return [o for o in doc().Objects if getattr(o, "Fission180Type", "") == "InstanceCopy"]


def o_save():
    S["path"] = os.path.join(tempfile.mkdtemp(prefix="fission180_undo_"), "Parts.FCStd")
    found = hidden_steps()
    h.check("O two copies, their steps hidden", len(found) == 2, len(found))
    h.check("O ...before saving", not any(t.shown(o) for o in found))
    doc().saveAs(S["path"])
    App.closeDocument(doc().Name)


o_save.done = lambda: doc() is None or doc().FileName != S["path"]
o_save.done_what = "the design to close"


def o_open():
    App.openDocument(S["path"])


o_open.done = lambda: doc() is not None and doc().FileName == S["path"] and bool(row())
o_open.done_what = "the design to open"


def o_opened():
    shown = [o.Name for o in hidden_steps() if t.shown(o)]
    h.check("O opened again: the copies' own steps stay hidden", not shown, shown)
    S["undo"] = len(doc().UndoNames)
    S["row"] = row()
    S["wheel_name"] = next(i.name for i in t.tl().items() if i.display == "Wheel")


def o_select():
    t.click_row("Base")
    t.click_row("Wheel", QtCore.Qt.ControlModifier)


o_select.done = lambda: len(t.selected_rows()) == 2
o_select.done_what = "both components selected in the browser"


def o_delete():
    t.row_menu("Wheel", "Delete")


# (one of Wheel's occurrences takes its place, as in Fusion)
o_delete.done = lambda: "Base" not in t.titles() and doc().getObject(S["wheel_name"]) is None
o_delete.done_what = "both components deleted"


def o_deleted():
    names = list(doc().UndoNames)
    h.check("O two components deleted: one undo step", len(names) == S["undo"] + 1, names[:3])
    t.undo()


o_deleted.done = lambda: row() == S["row"]
o_deleted.done_what = "the timeline as it was"


# -- V -------------------------------------------------------------------------------------------
def v_setup():
    ai("new_design", name="UndoHuntPlane")
    box(0)
    refs = [{"plane": "XY"}]
    ai("construct_plane", preset="OffsetPlane", refs=refs, distance=25)
    h.fit()
    h.check("V the plane shows", plane_shown())


def plane_shown():
    return t.shown(t.obj("Plane 1"))


def plane_state():
    return t.states().get("Plane 1", ("", "", None))


def v_step(what, action, done, shown):
    """(step, check): `action`, until `done`; the plane is then shown or not."""

    def check():
        h.check("V %s: %s" % (what, "shown" if shown else "hidden"), plane_shown() is shown)

    name = "v_" + what.replace(" ", "_").replace(",", "")
    first = t.step(lambda: action(), name)
    first.done, first.done_what = done, what
    return [first, t.step(check, name + "_check")]


def roll_before():
    t.drag_marker(before_title="Plane 1")


def suppress():
    t.menu("Plane 1", "Suppress Features")


def unsuppress():
    t.menu("Plane 1", "Unsuppress Features")


def to_end():
    t.drag_marker(to_end=True)


def is_off():
    return plane_state()[2] is True


def is_on():
    return plane_state()[2] is False


def is_before():
    return plane_state()[0] == "rolled_back"


def is_after():
    return plane_state()[0] == "done"


V_STEPS = (
    v_step("marker before it", roll_before, is_before, False)
    + v_step("suppressed there", suppress, is_off, False)
    + v_step("marker at the end, still off", to_end, is_after, False)
    + v_step("unsuppressed", unsuppress, is_on, True)
    + v_step("suppressed at the end", suppress, is_off, False)
    + v_step("marker before it again", roll_before, is_before, False)
    + v_step("unsuppressed there", unsuppress, is_on, False)
    + v_step("marker past it", to_end, is_after, True)
)


# -- S -------------------------------------------------------------------------------------------
def s_setup():
    ai("new_design", name="UndoHuntSketch")
    ai("create_sketch", plane="XY", geometry=[{"rect": [0, 0, 80, 50]}])
    ai("extrude", profile="Sketch1", distance=12)
    corners = {"type": "line", "parallel": [0, 0, 1], "count": 4}
    ai("fillet", edges=corners, radius=4)
    top = {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}
    ai("create_sketch", face=top, geometry=[{"circle": [40, 25, 3]}])
    ai("extrude", profile="Sketch2", distance=15, operation="join")
    h.fit()
    S["plate"] = plate()


def plate():
    states = [(i.display, i.status) for i in t.tl().items()]
    return states, round(t.volume(), 6)


def s_edit():
    t.double_click("Sketch 1")


s_edit.done = lambda: h.in_sketch() is not None
s_edit.done_what = "Sketch 1 open"


def s_finish():
    import Part

    sketch = h.in_sketch()
    doc().openTransaction("Circle")
    sketch.delGeometries(list(range(len(sketch.Geometry))))
    circle = Part.Circle(App.Vector(40, 25, 0), App.Vector(0, 0, 1), 30)
    sketch.addGeometry(circle)
    doc().commitTransaction()
    h.ribbon("Finish Sketch")


def s_red():
    if h.in_sketch() is not None or ("Fillet 1", "error") not in plate()[0]:
        return False
    # (FreeCAD's own recompute as the sketch closes prints why the rounds fail: expected)
    return all("Fillet1" in line or "Invalid edge link" in line for line in h.new_errors())


s_finish.done = s_red
s_finish.done_what = "the sketch closed, the corner rounds red"


def s_undo():
    t.ctrl("z")


s_undo.done = lambda: ("Fillet 1", "ok") in plate()[0]
s_undo.done_what = "the corner rounds back"


def s_undone():
    h.check("S Undo: every step and the volume as before", plate() == S["plate"], plate())


# -- F -------------------------------------------------------------------------------------------
def f_steps(tool):
    def begin():
        h.click_empty()
        h.ribbon(tool)

    begin.done = lambda: t.dialog_open()
    begin.done_what = "the %s dialog" % tool

    def undo():
        t.ctrl("z")

    undo.done = lambda: not t.dialog_open()
    undo.done_what = "the %s dialog closed" % tool

    def check():
        left = App.getActiveTransaction()
        h.check("F %s ended by Ctrl+Z: no undo step left open" % tool, left is None, left)

    name = "f_" + tool.lower()
    return [t.step(begin, name), t.step(undo, name + "_undo"), t.step(check, name + "_check")]


# -- L -------------------------------------------------------------------------------------------
def l_changes():
    from fission180 import timeline_ops as ops

    S["undo"] = len(doc().UndoNames)
    for i in range(30):
        ops.rename(doc(), t.item(t.titles()[0]).name, "Name %d" % i)
    h.check("L thirty undo steps more", len(doc().UndoNames) == S["undo"] + 30, doc().UndoCount)
    for _i in range(30):
        t.ctrl("z")


l_changes.done = lambda: len(doc().UndoNames) == S["undo"]
l_changes.done_what = "thirty changes undone"


def l_undone():
    h.check("L the first name is back", t.titles()[0] == "Sketch 1", t.titles())


steps = [m_setup, m_roll, m_sketch, m_plane, m_draw, m_finish, m_made]
steps += [h_setup, h_roll, h_delete, h_deleted, h_shown]
steps += [d_setup, d_delete, d_deleted, d_undone]
steps += [c_setup, c_roll, c_rolled, c_forward, c_body]
steps += [o_save, o_open, o_opened, o_select, o_delete, o_deleted]
steps += [v_setup] + V_STEPS
steps += [s_setup, s_edit, s_finish, s_undo, s_undone]
steps += f_steps("Fillet") + f_steps("Chamfer")
steps += [l_changes, l_undone]

h.run("timeline_undo_hunt", steps, paced_by="state")
