# SPDX-License-Identifier: LGPL-2.1-or-later
"""The timeline and Undo hunt of 2026-12-21 (docs/fission180/dev/hunt-reports/timeline-undo.md)
in the window. The designs are set up through the AI tools; what is tested is real input.

  M  Two bodies; Roll History Marker Here on Extrude 1, then Create Sketch on XY: the new
     sketch goes in at the marker, right after Extrude 1 (it went in after the second body's
     step, among the rolled-back ones, and disappeared). Undo takes it away.
  D  A box and its Mirror (a second body): Delete on Mirror 1 takes both away as one undo step
     (the copy went a moment later, as an undo step of its own); one Undo brings both back.
  C  Two components; the marker before the second, active one: the design itself takes new
     work (a sketch went into the hidden component); rolled forward it is active again. Both
     components selected in the browser and deleted: one undo step.
  O  A pattern of components, saved and opened again: the hidden steps its copies are built
     from stay hidden (they came on, and stayed in view with a copy's body switched off).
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


steps = [m_setup, m_roll, m_sketch, m_plane, m_draw, m_finish, m_made]
steps += [d_setup, d_delete, d_deleted, d_undone]
steps += [c_setup, c_roll, c_rolled, c_forward, c_body]
steps += [o_save, o_open, o_opened, o_select, o_delete, o_deleted]

h.run("timeline_undo_hunt", steps, paced_by="state")
