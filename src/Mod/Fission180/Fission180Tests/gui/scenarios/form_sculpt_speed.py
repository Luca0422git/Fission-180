# SPDX-License-Identifier: LGPL-2.1-or-later
"""FORM > Sculpt on 2,040 faces: how long one mouse move of a stroke takes, all of our own work in the window: what is under
the mouse, the stroke, the surface, its lights and lines handed to the view (the drawing itself is the graphics
card's). Asked for: below 50 ms, by the processor's time. Prints the numbers."""

import time

import numpy as np
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

BIG = {"length": 100.0, "width": 60.0, "height": 40.0, "length_faces": 24, "width_faces": 18, "height_faces": 14,
       "direction": "Symmetric"}  # fmt: skip


def a_open():
    f.session().clear()
    h.fit()
    h.ribbon("Sculpt")


def b_strokes():
    from fission180 import form_brush

    panel = f.panel()
    h.check("2,040 faces", len(f.cage().faces) == 2040, len(f.cage().faces))
    look = f.session().view.look
    top = look.points[np.argmin(np.linalg.norm(look.points - [0, 0, 20], axis=1))]
    import FreeCAD as App

    at = f.session().mouse._pixel(QtCore.QPointF(h.screen_point(App.Vector(*map(float, top)))))
    none = QtCore.Qt.NoModifier
    panel._draw_now, draws = panel.session.redraw, []
    panel.session.redraw = lambda: None  # (the picture itself: without a graphics card it says nothing)
    try:
        for kind in form_brush.KINDS:
            for size in (12.0, 40.0):
                panel.choose(kind)
                panel.size.set_value(size)
                begin = time.process_time()
                panel.pressed(at, none)
                first = time.process_time() - begin
                took = []
                for k in range(1, 16):
                    begin = time.process_time()
                    panel.dragged((at[0] + 8 * k, at[1] + 3 * k))
                    took.append(time.process_time() - begin)
                begin = time.process_time()
                panel.released((at[0] + 120, at[1] + 45))
                last = time.process_time() - begin
                draws.append((kind, size, 1e3 * first, 1e3 * float(np.median(took)), 1e3 * max(took), 1e3 * last))
                panel.undo_inside()
    finally:
        panel.session.redraw = panel._draw_now
    for row in draws:
        print("[Fission 180] sculpt speed %-8s %2.0f mm: press %.0f, a move %.1f (at most %.1f), let go %.0f ms" % row)
    h.check("a move below 50 ms", max(r[3] for r in draws) < 50, draws)


def c_end():
    h.press(QtCore.Qt.Key_Escape)
    h.check("no dialog", QtWidgets.QApplication.activeModalWidget() is None)


h.run("form_sculpt_speed", [i.new_design("FormSculptSpeed"), lambda: h.ribbon("Create Form"), *f.make("Box", BIG),
                            a_open, b_strokes, c_end], paced_by="state")  # fmt: skip
