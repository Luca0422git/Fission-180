# SPDX-License-Identifier: LGPL-2.1-or-later
"""FORM > Sculpt with a hand on the mouse, on a box 40 x 40 x 40.

A  Sculpt opens; the ring lies on the clay under the mouse. A ring too small for the faces is red, nothing moves,
   Refine Here is there; clicked, the faces are finer and the shape is the same.
B  Inflate: a drag over the lid raises it; Ctrl+Z takes the stroke back and the dialog stays; Ctrl+Y brings it back.
C  Grab: the place under the mouse goes along with it. With Ctrl Inflate goes in. ] makes the ring larger.
D  OK: each stroke is an undo step of the design. Sculpt again, a stroke, Esc: as it was.
E  Finish Form: a sound solid; saved with it, opened, the clay is as it was sculpted."""

import numpy as np
from PySide import QtCore, QtWidgets

import FreeCAD as App

from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

keep = {}
V = App.Vector


def lid(x, y):
    """The place of the clay over (x, y), in the design."""
    look = f.session().view.look
    used = look.points[np.unique(look.corner)]
    up = used[used[:, 2] > 5]
    return V(*map(float, up[np.argmin(np.hypot(up[:, 0] - x, up[:, 1] - y))]))


def button(name):
    return f.panel().form.findChild(QtWidgets.QWidget, "Fission180Sculpt_" + name)


def size(text):
    from Fission180Tests.gui import mesh_steps

    mesh_steps.type_field(f.panel().size, text)


def top():
    return float(f.session().view.look.points[:, 2].max())


def a_open():
    f.session().clear()
    h.fit()
    h.ribbon("Sculpt")


def a_ring():
    h.check("open, no ring yet", f.panel() is not None and f.panel().title == "Sculpt", f.panel())
    h.check("Refine Here waits", not button("refine").isEnabled())
    size("12")
    h.move(h.screen_point(lid(0, 0)))


def a_red():
    p = f.panel()
    h.check("the ring is there", p.ring.shown())
    h.check("it says too coarse", "too coarse" in p.message.text(), p.message.text())
    h.check("Refine Here is there", button("refine").isEnabled())
    h.shot("red")
    keep["text"], keep["top"] = f.cage().to_text(), top()
    button("inflate").click()
    h.drag(h.screen_point(lid(-5, 0)), h.screen_point(lid(5, 0)))


def a_refine():
    h.check("nothing moved", f.cage().to_text() == keep["text"])
    button("refine").click()


def a_refined():
    h.check("finer", len(f.cage().faces) > 24, len(f.cage().faces))
    h.check("the same shape", abs(top() - keep["top"]) < 0.05, (top(), keep["top"]))
    size("24")
    button("strength").setValue(100)
    keep["text"] = f.cage().to_text()
    h.drag(h.screen_point(lid(-8, 0)), h.screen_point(lid(8, 0)), 6)


def b_raised():
    h.check("raised by 2.4 (a tenth of 24)", 1.9 < top() - keep["top"] < 2.6, top() - keep["top"])
    h.check("one stroke", [n for _v, n in f.panel().done] == ["Refine Here", "Inflate"], f.panel().done)
    h.check("sound", not f.cage().problems())
    h.shot("raised")
    keep["raised"] = f.cage().to_text()
    h.press(QtCore.Qt.Key_Z, f.CTRL)


def b_undone():
    h.check("Ctrl+Z: the stroke is gone, the dialog there", f.panel() is not None and f.cage().to_text() == keep["text"])
    h.press(QtCore.Qt.Key_Y, f.CTRL)


def c_grab():
    h.check("Ctrl+Y", f.cage().to_text() == keep["raised"])
    button("grab").click()
    at = lid(0, 0)
    keep["from"] = h.screen_point(at)
    keep["to"] = keep["from"] - QtCore.QPoint(0, 40)
    h.drag(keep["from"], keep["to"], 6)


def c_grabbed():
    import math

    h.check("pulled up", top() > keep["top"] + 3, top())
    near = min((h.screen_point(V(*map(float, p))) - keep["to"] for p in f.session().view.look.points),
               key=lambda d: math.hypot(d.x(), d.y()))  # fmt: skip
    h.check("under the mouse", math.hypot(near.x(), near.y()) < 25, near)
    h.shot("grabbed")
    button("inflate").click()
    keep["cage"], keep["clay"] = f.cage(), f.session().view.look.points.copy()
    spot = f.place("faces", f.nearest("faces", 5, -20, 0))
    h.drag(h.screen_point(spot), h.screen_point(spot + V(2, 0, 0)), 4, modifiers=f.CTRL)


def c_pressed():
    gone = (f.session().view.look.points - keep["clay"])[:, 1]
    h.check("Ctrl: pressed in", 1.4 < gone.max() < 2.6 and gone.min() > -0.3, (gone.min(), gone.max()))
    keep["size"] = f.panel().size.value()
    h.gl_widget().setFocus()
    h.press(QtCore.Qt.Key_BracketRight)


def c_larger():
    h.check("]: larger", f.panel().size.value() > keep["size"] * 1.1, f.panel().size.value())
    keep["done"] = f.cage().to_text()
    h.task_button("OK")


def d_ok():
    h.check("kept", f.panel() is None and f.cage().to_text() == keep["done"])
    h.check("each stroke a step", list(App.ActiveDocument.UndoNames)[:4]
            == ["Sculpt: Inflate", "Sculpt: Grab", "Sculpt: Inflate", "Refine Here"], App.ActiveDocument.UndoNames)  # fmt: skip
    i.undo()


def d_one_back():
    h.check("Ctrl+Z: one stroke back", f.cage().to_text() == keep["cage"].to_text())
    i.redo()


def d_again():
    h.check("Ctrl+Y", f.cage().to_text() == keep["done"])
    h.ribbon("Sculpt")


def d_stroke():
    size("24")
    h.drag(h.screen_point(lid(-8, 0)), h.screen_point(lid(8, 0)), 4)


def d_esc():
    h.check("a stroke", f.cage().to_text() != keep["done"])
    h.press(QtCore.Qt.Key_Escape)


def d_as_before():
    h.check("Esc: as it was", f.panel() is None and f.cage().to_text() == keep["done"])
    h.ribbon("Finish Form")


def e_finished():
    steps = f.steps_made()
    h.check("a sound solid", len(steps) == 1 and steps[0].Shape.isValid() and len(steps[0].Shape.Solids) == 1, steps)
    from fission180 import form, form_cage

    now, was = form.cage_of(steps[0]), form_cage.Cage.from_text(keep["done"])
    h.check("the clay in it", now.faces == was.faces and np.allclose(now.points, was.points))
    h.shot("finished")


h.run("form_sculpt",
      [i.new_design("FormSculpt"), lambda: h.ribbon("Create Form"), *f.make("Box", f.CUBE), a_open, a_ring, a_red,
       a_refine, a_refined, b_raised, b_undone, c_grab, c_grabbed, c_pressed, c_larger, d_ok, d_one_back, d_again,
       d_stroke, d_esc, d_as_before, e_finished],
      paced_by="state")  # fmt: skip
