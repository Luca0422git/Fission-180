# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch with 300 3D lines and 600 constraints stays usable, real input only.

100 chains of three lines, each line held along an axis and at 10 long. The same pointer moves are
timed with an empty sketch and with the full one: over the curves with no tool, with the Line
tool, dragging a free point, and a dimension typed. The times are printed; the limits are wide (the
machine that runs this has no graphics card): what they catch is work that grows with the square
of the number of curves (a drag step took 0.35 s before 2026-12-22, 0.04 s since).
"""

import time

import FreeCAD as App
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch3d_steps as t3
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

s = st.s
V = App.Vector
COUNT = 100
took = {}


def moves(name, buttons=None, count=12):
    """Seconds per pointer move across the middle of the view, drawn each time."""
    gl = h.gl_widget()
    start = QtCore.QPoint(gl.width() // 2 - 60, gl.height() // 2)
    h.move(start)
    h.view_drawn()
    begun = time.perf_counter()
    for k in range(count):
        h.move(start + QtCore.QPoint(10 * k, 3 * k))
        h.view_drawn()
    took[name] = (time.perf_counter() - begun) / count
    print("[Fission 180] many: %s: %.3f s a move" % (name, took[name]))


def setup():
    t3.look(420.0, V(230, 230, 10), V(1, -1, 1.4))
    t3.three_d_on()


def empty():
    moves("empty, no tool")
    h.press("l")


def empty_line():
    h.check("the 3D Line runs", type(st.tool()).__name__ == "Line3D", st.tool())
    moves("empty, Line")
    st.esc()


def fill():
    """(put in at once: what is timed is using it)"""
    from fission180 import sketch3d, sketch3d_constrain as con

    doc = App.ActiveDocument
    doc.openTransaction("many")
    obj = sketch3d.ensure(s["sk"])
    points, lines, texts, n = [], [], [], 0
    for i in range(COUNT):
        x, y = 50 * (i % 10), 50 * (i // 10)
        first = len(points)
        points += [(x, y, 0), (x + 10, y, 0), (x + 10, y + 10, 0), (x + 10, y + 10, 10)]
        for j in range(3):
            n += 1
            name = "Length%d" % n
            obj.addProperty("App::PropertyDistance", name, "3D Dimensions")
            setattr(obj, name, 10)
            lines += [first + j, first + j + 1]
            texts += [
                "parallel|l%d,%s" % (n - 1, "XYZ"[j]),
                "length|p%d,p%d|%s" % (first + j, first + j + 1, name),
            ]
    points.append((-60, 200, 10))  # a free line to drag, beside the others
    points.append((-40, 200, 10))
    lines += [len(points) - 2, len(points) - 1]
    obj.Points = [V(*p) for p in points]
    obj.PointTies = [""] * len(points)
    obj.Lines = lines
    obj.addProperty("App::PropertyStringList", con.CONS)
    setattr(obj, con.CONS, texts)
    doc.commitTransaction()
    doc.recompute()
    t3.layer().changed()


def full():
    obj = t3.curves()
    h.check("301 lines, 600 constraints", len(obj.Shape.Edges) == 301 and len(t3.cons()) == 600)
    h.shot("many")
    moves("full, no tool")
    h.press("l")


def full_line():
    moves("full, Line")
    st.esc()


def drag():
    t3.click(*t3.points()[-1])


def dragged():
    h.check("the point is picked", t3.layer().triad is not None)
    pos = t3.pixel(t3.points()[-1])
    before = t3.points()[-1]
    begun = time.perf_counter()
    h.drag(pos, pos - QtCore.QPoint(60, 10), steps=10)
    h.view_drawn()
    took["full, drag"] = (time.perf_counter() - begun) / 10
    print("[Fission 180] many: full, drag: %.3f s a move" % took["full, drag"])
    h.check("it moved", not t3.near(before, t3.points()[-1], 0.5), t3.points()[-1])
    st.esc()


def reopen():
    h.ribbon("Finish Sketch")


def opened():
    from Fission180Tests.gui import dialog_input as ui

    s["t"] = time.perf_counter()
    ui.double_click_timeline("Sketch1")


def is_open():
    took["open"] = time.perf_counter() - s["t"]
    print("[Fission 180] many: opened in %.2f s" % took["open"])
    h.check("open again", h.in_sketch() is not None)
    for name, limit in (
        ("full, no tool", 0.35), ("full, Line", 0.35), ("full, drag", 0.6), ("open", 12.0),
    ):
        h.check("%s: no more than %g s" % (name, limit), took[name] < limit, took[name])


h.run(
    "sketch3d_many",
    si.watched(
        st.start_steps("Sketch3DMany")
        + [setup, empty, empty_line, fill, full, full_line, drag, dragged, reopen, opened, is_open]
    ),
    paced_by="state",
)
