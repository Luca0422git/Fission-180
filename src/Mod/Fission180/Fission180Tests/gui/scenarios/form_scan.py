# SPDX-License-Identifier: LGPL-2.1-or-later
"""FORM: clay laid around a scan, and its colours, with a hand on the mouse.

A  A ring as a mesh body. Create Form, Wrap Mesh, a click on the mesh: clay round it with the hole through it, in
   colours, and the dialog says how far it lies from the mesh. Ball instead: it says that a hole needs the other start.
   Refine Where Far with a tolerance: closer. OK: one undo step; Ctrl+Z, Ctrl+Y.
B  Clay Analysis, Thickness: the thinnest wall is the ring's 12 mm; a limit above it is red and warned of. OK: the
   colours stay on. A dent pressed with Sculpt: the dialog says the thinner wall at once.
C  Clay Analysis, Distance to Mesh, then Curvature, then Nothing: the clay's own colour. Esc keeps what was there.
D  Finish Form: a sound solid with the hole through it."""

import math

import FreeCAD as App
import numpy as np
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import mesh_steps as m

keep = {}
BIG, SMALL = 30.0, 6.0


def ring(n=72, k=28):
    """A ring as triangles, turning outwards."""
    def at(i, j):
        a, b = 2 * math.pi * i / n, 2 * math.pi * j / k
        out = BIG + SMALL * math.cos(b)
        return (out * math.cos(a), out * math.sin(a), SMALL * math.sin(b))

    made = []
    for i_ in range(n):
        for j in range(k):
            p, q, r, t = at(i_, j), at(i_ + 1, j), at(i_ + 1, j + 1), at(i_, j + 1)
            made += [(p, q, r), (p, r, t)]
    return made


def view():
    return f.session().view


def field(name):
    return f.panel().form.findChild(QtWidgets.QWidget, "Fission180FormAnalysis_" + name)


def number(text):
    """The first number of mm in a sentence."""
    import re

    return [float(x) for x in re.findall(r"([\d.]+(?:e-?\d+)?) mm", text)]


def said():
    return f.panel().message.text()


def mesh():
    return m.mesh_objects()[0]


def laid_now():
    """The preview at once, inside this step: it draws its small window while it works, and a step that begins
    meanwhile would hold it up."""
    f.panel()._timer.stop()
    f.panel()._recompute()


def on_ring():
    return App.Vector(BIG * math.cos(-0.9), BIG * math.sin(-0.9), SMALL)


def a_wrap():
    h.fit()
    h.ribbon("Create Form")


def a_open():
    from Fission180Tests.gui import bodies_steps as s

    s.menu("CREATE", "Wrap Mesh")


def a_pick():
    h.click(on_ring())
    laid_now()


def a_laid():
    cage = f.panel().result[0]
    hole = len(cage.points) - len(cage.edges()) + len(cage.faces)
    h.check("one closed body with a hole through it", cage.is_closed() and len(cage.bodies()) == 1 and hole == 0, hole)
    h.check("it says how far", "on average" in said() and number(said())[1] < 0.5, said())
    h.check("in colours", view().painted)
    node = mesh().ViewObject.SwitchNode
    h.check("the scan does not hide them", node.whichChild.getValue() == -1 and m.shown(mesh()))
    label = f.panel().message
    h.check("the whole sentence is seen", label.height() >= label.heightForWidth(label.width()), label.height())
    h.shot("wrapped")
    f.field("start").setCurrentText("Ball")
    laid_now()


def a_ball():
    h.check("a word on the hole", "Faces over the Mesh" in said(), said())
    f.field("start").setCurrentText("Faces over the Mesh")
    laid_now()


def a_closer():
    keep["far"] = number(said())[1]
    f.type_in("tolerance", "0.08")
    f.field("fit").click()
    laid_now()
    h.check("closer", number(said())[1] < keep["far"], (keep["far"], said()))


def a_ok():
    h.check("within the tolerance", number(said())[1] <= 0.08, said())
    h.task_button("OK")


def a_done():
    h.check("kept", f.panel() is None and f.cage().is_closed(), len(f.cage().faces))
    h.check("the colours went with the dialog", not view().painted)
    h.check("the scan is out of sight", not m.shown(mesh()))
    keep["text"] = f.cage().to_text()
    i.undo()


def a_undone():
    h.check("Ctrl+Z: empty, the scan in sight again", not f.cage().faces and m.shown(mesh()))
    i.redo()


def b_open():
    h.check("Ctrl+Y", f.cage().to_text() == keep["text"])
    h.ribbon("Clay Analysis")


def b_thickness():
    field("kind").setCurrentText("Thickness")
    m.type_field(f.panel().fields["Thickness"], "5")


def b_plain():
    h.check("the ring's own 12 mm", abs(number(said())[0] - 2 * SMALL) < 0.25, said())
    h.check("no warning", not said().startswith("⚠"))
    m.type_field(f.panel().fields["Thickness"], "13")


def b_red():
    h.check("a limit above it: a warning", said().startswith("⚠"), said())
    colours = np.array([list(c) for c in view().paint.diffuseColor.getValues()])
    h.check("and red", (abs(colours - [0.9, 0.16, 0.12]).max(1) < 0.02).mean() > 0.5, colours[:3])
    h.shot("red")
    m.type_field(f.panel().fields["Thickness"], "11.5")


def b_ok():
    h.task_button("OK")


def b_sculpt():
    h.check("the colours stay on", view().painted and f.session().analysis is not None)
    h.ribbon("Sculpt")


def b_dent():
    p = f.panel()
    p.form.findChild(QtWidgets.QWidget, "Fission180Sculpt_inflate").click()
    m.type_field(p.size, "16")
    p.strength.setValue(100)
    at = h.screen_point(on_ring())
    h.drag(at, at + QtCore.QPoint(3, 0), 3, modifiers=f.CTRL)
    h.wait_for(lambda: said().startswith("⚠ The thinnest"), "the thinner wall is said")


def b_dented():
    h.check("about 1.6 mm thinner", 9.9 < number(said())[0] < 10.9, said())
    h.shot("dent")
    h.task_button("OK")


def c_distance():
    h.ribbon("Clay Analysis")
    field("kind").setCurrentText("Distance to Mesh")


def c_far():
    h.check("the dent is the furthest from the mesh", 1.1 < number(said())[1] < 1.8, said())
    h.shot("distance")
    field("kind").setCurrentText("Curvature")


def c_bend():
    h.check("the tightest bend is said", "radius" in said() and number(said())[0] < 6.5, said())
    h.press(QtCore.Qt.Key_Escape)


def c_esc():
    h.check("Esc: Thickness as before", f.panel() is None and f.session().analysis.kind == "Thickness" and view().painted)
    h.ribbon("Clay Analysis")
    field("kind").setCurrentText("Nothing")
    h.task_button("OK")


def d_finish():
    h.check("its own colour", not view().painted and f.session().analysis is None)
    h.ribbon("Finish Form")


def d_solid():
    steps = f.steps_made()
    h.check("a sound solid", len(steps) == 1 and steps[0].Shape.isValid() and len(steps[0].Shape.Solids) == 1, steps)
    shape = steps[0].Shape
    want = 2 * math.pi**2 * BIG * SMALL**2
    h.check("the ring's volume, less the dent", 0.985 * want < shape.Volume < 1.002 * want, (shape.Volume, want))
    h.check("the hole is through it", not shape.isInside(App.Vector(0, 0, 0), 1e-6, True))


h.run("form_scan",
      [i.new_design("FormScan"), *m.insert_file(m.write_stl("ring.stl", ring())), a_wrap, a_open, a_pick, a_laid, a_ball, a_closer, a_ok, a_done, a_undone, b_open,
       b_thickness, b_plain, b_red, b_ok, b_sculpt, b_dent, b_dented, c_distance, c_far, c_bend, c_esc, d_finish,
       d_solid], paced_by="state")  # fmt: skip
