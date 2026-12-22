# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sketches of 200, 500 and 1000 curves: how long a person waits (information: the times are
printed and written to sketch-many-curves.md; nothing fails on time). The checks say that each action did
what it should.

The sketch: rectangles of 10 x 7, four lines each, joined and level or upright, every second one with
its width as a dimension. FISSION180_CURVES=200 (or 500, 1000; several with commas) picks the sizes.

For each size: open the sketch, hover over 12 lines, pull a loose corner, a dimension placed (D, a line,
beside it) and typed, a line drawn (L, two clicks), a side trimmed (T), Ctrl+Z, a line deleted, Finish
Sketch. A time runs from the input until nothing is left to do.
"""

import cProfile
import io
import os
import pstats
import statistics
import time

import FreeCAD as App
import FreeCADGui as Gui
from PySide6 import QtCore, QtTest, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
SIZES = [int(n) for n in os.environ.get("FISSION180_CURVES", "200,500,1000").split(",")]
ROWS = []  # (curves, action, ms)
PROFILES = []
s = st.s


def timed(what, call, wait=None):
    """The time from the input `call` until the app has nothing left to do; kept with its
    profile."""
    app = QtWidgets.QApplication
    h.settle()
    pr = cProfile.Profile()
    if os.environ.get("FISSION180_PROFILE"):
        pr.enable()
    start = last = time.perf_counter()
    call()
    quiet = 0
    while quiet < 3:
        app.processEvents()
        if h.busy() or (wait is not None and not wait()):
            quiet = 0
        else:
            quiet += 1
        now = time.perf_counter()
        if quiet == 1:
            last = now
        if now - start > 240:
            h.check("%s ends" % what, False, h.busy())
            break
    pr.disable()
    ms = (last - start) * 1000.0
    ROWS.append((s["n"], what, ms))
    print("[Fission 180] many curves: %d %s: %.0f ms" % (s["n"], what, ms), flush=True)
    if os.environ.get("FISSION180_PROFILE"):
        out = io.StringIO()
        pstats.Stats(pr, stream=out).sort_stats("cumulative").print_stats(45)
        PROFILES.append("## %d %s: %.0f ms\n```\n%s\n```\n" % (s["n"], what, ms, out.getvalue()))
    return ms


def places(n):
    """The lower left corners of n rectangles, 12 in a row."""
    return [(14 * (i % 12), 11 * (i // 12)) for i in range(n)]


def build(n):
    def step():
        import Part
        import Sketcher

        from fission180 import commands, sketch_ui

        s["n"] = n
        Gui.activateWorkbench("Fission180Workbench")
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        App.newDocument("Many%d" % n)
        body = commands.ensure_body()
        sk = sketch_ui.create_sketch(body, (sketch_ui.origin_planes(body)["XY_Plane"], ""))
        geo, con = [], []
        for k, (x, y) in enumerate(places(n // 4)):
            p = [V(x, y, 0), V(x + 10, y, 0), V(x + 10, y + 7, 0), V(x, y + 7, 0)]
            b = 4 * k
            for i in range(4):
                geo.append(Part.LineSegment(p[i], p[(i + 1) % 4]))
                con.append(Sketcher.Constraint("Coincident", b + i, 2, b + (i + 1) % 4, 1))
                con.append(Sketcher.Constraint("Horizontal" if i % 2 == 0 else "Vertical", b + i))
            if k % 2 == 0:
                con.append(Sketcher.Constraint("DistanceX", b, 1, b, 2, 10.0))
        sk.addGeometry(geo, False)
        sk.addConstraint(con)
        App.ActiveDocument.recompute()
        commands.leave_edit()
        s["sk"] = sk
        h.fit()

    step.__name__ = "build_%d" % n
    step.timeout_s = 300
    return step


def open_it():
    timed(
        "open", lambda: Gui.ActiveDocument.setEdit(s["sk"].Name), lambda: st.session() is not None
    )
    h.check("%d: open" % s["n"], h.in_sketch() is s["sk"])
    h.fit(iso=False)
    # close to the first rows, as a person works
    camera = Gui.ActiveDocument.ActiveView.getCameraNode()
    camera.position.setValue(30, 14, camera.position.getValue()[2])
    camera.height.setValue(50)
    h.view_still()


def hover():
    def go():
        for i in range(12):
            x, y = places(6)[i % 6]
            h.pointer_to(h.gl_widget(), h.screen_point(V(x + 3 + i % 4, y if i < 6 else y + 7, 0)))

    timed("hover over 12 lines", go)


def drag():
    sk = s["sk"]
    x, y = places(3)[1]  # (a rectangle without a width)
    a, b = h.screen_point(V(x + 10, y + 7, 0)), h.screen_point(V(x + 11.5, y + 8.5, 0))
    gl = h.gl_widget()
    h.pointer_to(gl, a)
    h.view_drawn()
    moves = []

    def press():
        QtTest.QTest.mousePress(gl, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, a)

    timed("drag: press", press)
    for i in range(1, 9):
        p = QtCore.QPoint(
            int(a.x() + (b.x() - a.x()) * i / 8.0), int(a.y() + (b.y() - a.y()) * i / 8.0)
        )
        t = time.perf_counter()
        h.pointer_to(gl, p)
        QtWidgets.QApplication.processEvents()
        moves.append((time.perf_counter() - t) * 1000.0)
    ROWS.append((s["n"], "drag: one move", statistics.median(moves)))
    print(
        "[Fission 180] many curves: %d drag: one move: %.0f ms" % (s["n"], ROWS[-1][2]), flush=True
    )
    timed(
        "drag: let go",
        lambda: QtTest.QTest.mouseRelease(gl, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, b),
    )
    corner = sk.Geometry[5].EndPoint
    h.check("%d: the corner moved" % s["n"], abs(corner.x - (x + 11.5)) < 0.6, corner)


def dimension():
    x, y = places(3)[1]
    count = s["sk"].ConstraintCount
    timed("dimension: D", lambda: h.press("d"))
    timed("dimension: the line", lambda: st.click(V(x + 4, y, 0)))
    timed("dimension: place it", lambda: st.click(V(x + 5, y - 2.5, 0)))
    h.check("%d: a dimension more" % s["n"], s["sk"].ConstraintCount == count + 1)
    timed("dimension: type 11, Enter", lambda: st.keys("11\n"))
    value = s["sk"].Constraints[count].Value
    h.check("%d: it is 11" % s["n"], abs(value - 11) < 1e-6, value)
    st.esc()
    st.esc()


def draw_line():
    count = s["sk"].GeometryCount
    timed("line: L", lambda: h.press("l"))
    timed("line: first click", lambda: st.click(V(4, -4, 0)))
    timed("line: second click", lambda: st.click(V(33, 5, 0)))
    st.esc()
    st.esc()
    h.check("%d: a line more" % s["n"], s["sk"].GeometryCount == count + 1, s["sk"].GeometryCount)


def trim():
    line = s["sk"].GeometryCount - 1
    before = s["sk"].Geometry[line].length()
    timed("trim: T", lambda: h.press("t"))
    timed("trim: a click", lambda: st.click(V(6, -3.4, 0)))
    st.esc()
    geo = s["sk"].Geometry
    now = geo[line].length() if len(geo) > line else 0.0
    h.check("%d: the line is shorter" % s["n"], now < before - 0.5, (before, now))
    timed("Ctrl+Z", st.undo)
    back = s["sk"].Geometry[line].length()
    h.check("%d: and whole again" % s["n"], abs(back - before) < 1e-6, (before, back))


def delete():
    count = s["sk"].GeometryCount
    timed("select a line", lambda: st.click(V(6, -3.4, 0)))
    timed("delete it", lambda: st.si.key(QtCore.Qt.Key_Delete))
    h.check("%d: a line less" % s["n"], s["sk"].GeometryCount == count - 1, s["sk"].GeometryCount)


def finish():
    timed("Finish Sketch", lambda: h.ribbon("Finish Sketch"), lambda: h.in_sketch() is None)
    h.check("%d: closed" % s["n"], h.in_sketch() is None)


def report():
    actions = []
    for _n, what, _ms in ROWS:
        if what not in actions:
            actions.append(what)
    lines = ["| Action (ms) | %s |" % " | ".join("%d curves" % n for n in SIZES)]
    lines.append("|---|%s" % ("---:|" * len(SIZES)))
    for what in actions:
        row = [next((ms for n, w, ms in ROWS if n == size and w == what), None) for size in SIZES]
        lines.append(
            "| %s | %s |" % (what, " | ".join("" if v is None else "%.0f" % v for v in row))
        )
    path = os.path.join(
        os.environ.get("FISSION180_SMOKE_OUT") or os.getcwd(), "sketch-many-curves.md"
    )
    with open(path, "w", encoding="utf-8") as out:
        out.write("\n".join(lines) + "\n\n" + "\n".join(PROFILES))
    for text in lines:
        print("[Fission 180] " + text, flush=True)
    h.check("the times are written", os.path.exists(path))


STEPS = []
for size in SIZES:
    STEPS += [build(size), open_it, hover, drag, dimension, draw_line, trim, delete, finish]
for step in STEPS:
    step.timeout_s = 600
h.run("sketch_many_curves", STEPS + [report], paced_by="state")
