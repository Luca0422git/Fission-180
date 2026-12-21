# SPDX-License-Identifier: LGPL-2.1-or-later
"""An extrude keeps the area it was made from while its sketch is edited by hand
(sketch_area_id.py), with real clicks and keys.

Two circles of r 20, 24 mm apart; E, a click in the lens between them, 5 mm, OK.
A  The sketch opened from the timeline, a line drawn across the lens (L, two clicks), Finish
   Sketch: the extrude is as it was. Undo takes the line away, Redo brings it back: the same.
B  The second circle dragged by its centre: the extrude follows, still the lens (its volume
   from the circles as they lie then).
C  The second circle deleted: the step takes what is left there, the first circle; Undo: the lens again.
D  The extrude edited: its dialog shows the picked areas; the left crescent clicked too, OK;
   the sketch edited once more (a circle beside it): nothing changes.
E  Saved, closed, opened, the sketch edited: the same.
"""

import math
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import arrow_input as arrows
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as w

V = App.Vector
R = 20.0
s = {}


def near(a, b, tol=1e-6):
    return abs(a - b) <= tol * max(1.0, abs(b))


def sketch():
    return App.ActiveDocument.getObject(s["sk"])


def step():
    from fission180 import extrude

    return next((o for o in App.ActiveDocument.Objects if extrude.META in o.PropertiesList), None)


def lens():
    a, b = [g for g in sketch().Geometry if isinstance(g, Part.Circle)][:2]
    d = (a.Center - b.Center).Length
    r1, r2 = a.Radius, b.Radius
    x = (d * d + r1 * r1 - r2 * r2) / (2 * d)
    return (r1 * r1 * math.acos(x / r1) + r2 * r2 * math.acos((d - x) / r2)
            - d * math.sqrt(r1 * r1 - x * x))


def holds(what, want=None):
    want = 5.0 * lens() if want is None else want
    bad = [o.Name for o in App.ActiveDocument.Objects if "Invalid" in o.State]
    h.check(what, near(h.solid_volume(), want, 1e-5) and not bad, (h.solid_volume(), want, bad))


def edit(name):
    from fission180 import timeline_ui

    widget = timeline_ui.widget()
    widget.refresh()
    QtWidgets.QApplication.processEvents()
    button = next((b for b in widget._buttons if b.item.name == name), None)
    h.check("the timeline has %s" % name, button is not None, widget.titles())
    if button is not None:
        w.double_click(button)


def panel():
    from fission180 import extrude_ui

    p = extrude_ui.ExtrudePanel.last
    return p if p is not None and not p._closed else None


def setup():
    from fission180 import commands, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("Follow")
    body = commands.ensure_body()
    sk = sketch_ui.create_sketch(body, (sketch_ui.origin_planes(body)["XY_Plane"], ""))
    s["sk"] = sk.Name
    sk.addGeometry([Part.Circle(V(0, 0, 0), V(0, 0, 1), R), Part.Circle(V(24, 0, 0), V(0, 0, 1), R)])
    App.ActiveDocument.recompute()
    h.fit()
    h.press("e")


def pick_lens():
    h.click(V(12, 3, 0))


def lens_picked():
    h.check("the lens is picked", len(panel().profiles) == 1, panel().profiles)
    arrows.type_distance("5")


def ok():
    h.task_button("OK")


def made():
    holds("the lens extruded")
    s["volume"] = h.solid_volume()
    edit(s["sk"])


# -- A
def draw_line():
    h.check("A the sketch is open", h.in_sketch() is sketch(), h.in_sketch())
    h.press("l")


def line_start():
    si.click(V(-3, 1, 0))


def line_end():
    si.click(V(32, 4, 0))


def line_done():
    h.press(QtCore.Qt.Key_Escape)


def finish():
    if h.in_sketch() is not None:
        h.ribbon("Finish Sketch")


def across():
    n = len(sketch().Geometry)
    h.check("A a line was drawn across", n == 3, n)
    holds("A the extrude is as it was", s["volume"])
    h.shot("1-across")
    s["undos"] = 0
    Gui.runCommand("Std_Undo")


def undo_until():
    if len(sketch().Geometry) == 3 and s["undos"] < 4:
        s["undos"] += 1
        Gui.runCommand("Std_Undo")


def undone():
    h.check("A Undo took the line away", len(sketch().Geometry) == 2, len(sketch().Geometry))
    holds("A ... the same", s["volume"])
    for _ in range(s["undos"] + 1):
        Gui.runCommand("Std_Redo")


def redone():
    h.check("A Redo brought it back", len(sketch().Geometry) == 3, len(sketch().Geometry))
    holds("A ... the same again", s["volume"])
    edit(s["sk"])


# -- B
def drag_circle():
    h.drag_points(V(24, 0, 0), V(18, 6, 0))


def dragged():
    centre = sketch().Geometry[1].Center
    h.check("B the circle moved", (centre - V(24, 0, 0)).Length > 3, centre)


def followed():
    holds("B the extrude follows: still the lens")
    s["volume"] = h.solid_volume()
    h.shot("2-dragged")
    # -- C
    sk = sketch()
    App.ActiveDocument.openTransaction("Delete circle")
    sk.delGeometries([1])
    App.ActiveDocument.recompute()
    App.ActiveDocument.commitTransaction()


def gone():
    h.check("C the circle is deleted", len(sketch().Geometry) == 2, len(sketch().Geometry))
    holds("C the areas left inside the first circle", 5.0 * math.pi * R * R)
    Gui.runCommand("Std_Undo")


def back():
    App.ActiveDocument.recompute()
    holds("C Undo: right again", s["volume"])
    edit(step().Name)


# -- D
def add_crescent():
    p = panel()
    h.check("D the dialog shows the picked areas", p is not None and len(p.profiles) == 2,
            p and p.profiles)
    h.click(V(-12, 3, 0))


def crescent_added():
    h.check("D the crescent is added", len(panel().profiles) == 3, panel().profiles)
    h.task_button("OK")


def circle_beside():
    holds("D the whole left circle", 5.0 * math.pi * R * R)
    sk = sketch()
    sk.addGeometry(Part.Circle(V(80, 0, 0), V(0, 0, 1), 6))
    App.ActiveDocument.recompute()
    holds("D a circle beside changes nothing", 5.0 * math.pi * R * R)
    # -- E
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-follow-"), "follow.FCStd")
    doc = App.ActiveDocument
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    App.openDocument(path)


def reopened():
    holds("E opened again", 5.0 * math.pi * R * R)
    edit(s["sk"])


def second_line():
    h.press("l")


def second_start():
    si.click(V(-10, -25, 0))


def second_end():
    si.click(V(-9, 25, 0))


def end():
    n = len(sketch().Geometry)
    h.check("E another line was drawn across", n == 5, n)
    holds("E the extrude is as it was", 5.0 * math.pi * R * R)
    h.shot("3-end")


h.run(
    "sketch_area_follow",
    [setup, pick_lens, lens_picked, ok, made, draw_line, line_start, line_end, line_done, finish,
     across, undo_until, undo_until, undone, redone, drag_circle, dragged, finish, followed, gone,
     back, add_crescent, crescent_added, circle_beside, reopened, second_line, second_start,
     second_end, line_done, finish, end],
    paced_by="state",
)  # fmt: skip
