# SPDX-License-Identifier: LGPL-2.1-or-later
"""FORM > MODIFY on one edge or one face, with real clicks: lines that end inside the body (T points).
A box of 40 mm with 2 faces along each side: 26 points, 24 faces.

A  Insert Edge on one edge: 25 faces, two T points. Finish Form: one valid solid.
B  Edited again: Insert Edge Exact on another edge: the volume stays
   the same; no note in the dialog.
C  Bevel Edge on one edge; Ctrl+Z. Subdivide on one face: 27 faces; Ctrl+Z.
D  Insert Point: the middles of two edges of one face: 25 faces, two T points in the middles; Ctrl+Z.
E  Finish Form: a valid solid with the volume of B."""

import numpy as np

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

keep = {}


def sizes():
    c = f.cage()
    return len(c.points), len(c.faces), len(c.tees)


def message():
    return f.panel().message.text() if f.panel() is not None else ""


def shown():
    return f.session().shown.cage


def volume(cage):
    from fission180 import form_subdiv

    return form_subdiv.Refined(cage, 4).volume()


def solid():
    shape = f.steps_made()[0].Shape
    return shape.isValid() and len(shape.Solids) == 1


def a_open():
    h.ribbon("Create Form")


def a_put():
    from fission180 import form_cage

    f.session().edit("Box", form_cage.box(40, 40, 40), {})


def a_pick():
    f.session().clear()
    h.fit()
    f.click("edges", f.nearest("edges", 20, -10, 0))
    s.menu("MODIFY", "Insert Edge")


def a_ok():
    h.check("one face more is shown", len(shown().faces) == 25, (len(shown().faces), message()))
    h.check("nothing to say", message() == "", message())
    h.shot("insert_edge")
    h.task_button("OK")


def a_finish():
    h.check("two T points", sizes() == (28, 25, 2), sizes())
    keep["simple"] = volume(f.cage())
    h.ribbon("Finish Form")


def a_done():
    h.check("one valid solid", solid())
    v = f.steps_made()[0].Shape.Volume
    h.check("its volume", abs(v / keep["simple"] - 1) < 2e-3, (v, keep["simple"]))
    h.shot("solid")
    s.timeline_double_click(f.steps_made()[0])


def b_pick():
    h.check("open again with its T points", sizes() == (28, 25, 2), sizes())
    f.session().clear()
    keep["before"] = volume(f.cage())
    f.click("edges", f.nearest("edges", -10, -20, 0))
    s.menu("MODIFY", "Insert Edge")


def b_exact():
    f.field("mode").setCurrentText("Exact")


def b_ok():
    h.check("no note", message() == "", message())
    h.shot("exact")
    h.task_button("OK")


def b_kept():
    now = volume(f.cage())
    h.check("more faces, the same shape", len(f.cage().faces) > 25 and abs(now / keep["before"] - 1) < 1e-3,
            (len(f.cage().faces), now, keep["before"]))  # fmt: skip
    keep["text"] = f.cage().to_text()
    f.session().clear()
    f.click("edges", f.nearest("edges", 10, 0, 20))
    s.menu("MODIFY", "Bevel Edge")


def c_ok():
    h.check("a bevel is shown", len(shown().faces) > len(f.cage().faces), message())
    h.shot("bevel")
    h.task_button("OK")


def c_undo():
    h.check("bevelled", f.cage().problems() == [] and f.cage().to_text() != keep["text"])
    i.undo()


def c_face():
    h.check("Ctrl+Z", f.cage().to_text() == keep["text"])
    f.session().clear()
    f.click("faces", f.nearest("faces", 10, 10, 20))
    s.menu("MODIFY", "Subdivide")


def c_four():
    h.check("three faces more are shown", len(shown().faces) == len(f.cage().faces) + 3,
            (len(shown().faces), message()))  # fmt: skip
    h.shot("subdivide")
    h.task_button("OK")


def d_undo():
    h.check("subdivided", f.cage().to_text() != keep["text"])
    i.undo()


def d_tool():
    h.check("Ctrl+Z again", f.cage().to_text() == keep["text"])
    f.session().clear()
    s.menu("MODIFY", "Insert Point")


def d_clicks():
    f.click("edges", f.nearest("edges", 10, 0, 20))
    f.click("edges", f.nearest("edges", 10, 20, 20))


def d_ok():
    h.check("one face more is shown", len(shown().faces) == len(f.cage().faces) + 1,
            (len(shown().faces), message()))  # fmt: skip
    h.shot("insert_point")
    h.task_button("OK")


def d_after():
    c = f.cage()
    new = c.points[-2:]
    h.check("the points stand in the middles", np.allclose(new[:, 0], 10, atol=0.5) and c.problems() == [], new)
    i.undo()


def e_finish():
    h.check("as it was", f.cage().to_text() == keep["text"])
    h.ribbon("Finish Form")


def e_done():
    h.check("one valid solid", solid())
    v = f.steps_made()[0].Shape.Volume
    h.check("the volume stays", abs(v / keep["before"] - 1) < 2e-3, (v, keep["before"]))
    h.shot("end")


h.run("form_modify_part",
      [i.new_design("FormPart"), a_open, a_put, a_pick, a_ok, a_finish, a_done, b_pick, b_exact, b_ok, b_kept,
       c_ok, c_undo, c_face, c_four, d_undo, d_tool, d_clicks, d_ok, d_after, e_finish, e_done],
      paced_by="state")  # fmt: skip
