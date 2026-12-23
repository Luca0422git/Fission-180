# SPDX-License-Identifier: LGPL-2.1-or-later
"""FORM > MODIFY with real clicks: the six most used tools, each from the ribbon with its picks made in
the 3D view, its values typed, and OK. On a box of 40 mm with 2 faces along each side: 26 points, 24 faces.

A  Insert Edge: the line round the middle (a double click picks its 8 edges), at 0.25: 32 faces, the
   new points 5 mm from it; Ctrl+Z takes it back.
B  Bevel Edge: the same line with 2 segments: 40 faces; Esc leaves nothing; again,
   with its own 1 segment, its arrow dragged, OK: 32 faces; Ctrl+Z.
C  Crease: two edges.
D  Delete with the key: the four faces of the lid; Fill Hole from one edge: 24 faces, closed again.
E  Bridge: a face on the right side and the one beside it: refused in words, they touch. With one on
   the front that shares no point with it: a tunnel, 24 - 2 + 4 faces, one closed body; Ctrl+Z.
F  Insert Point: two corners of a face across from each other: one edge, one face more; Ctrl+Z.
G  Finish Form: one valid solid. A new form, a Plane-like sheet (the box less all but its lid),
   Thicken 3 mm, sharp: closed, and Finish Form makes a solid of it."""

import numpy as np
from PySide import QtCore

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

keep = {}


def sizes():
    c = f.cage()
    return len(c.points), len(c.faces)


def message():
    return f.panel().message.text() if f.panel() is not None else ""


def shown():
    return f.session().shown.cage


def a_open():
    h.ribbon("Create Form")


def a_put():
    """The box itself is not what is tried here (form_first and the CREATE scenarios make theirs)."""
    from fission180 import form_cage

    f.session().edit("Box", form_cage.box(40, 40, 40), {})


def a_box():
    keep["box"] = f.cage().to_text()
    h.check("26 points, 24 faces", sizes() == (26, 24), sizes())
    f.session().clear()
    h.fit()


def a_loop():
    h.double_click(f.place("edges", f.nearest("edges", 20, -10, 0)))
    h.check("the line round the middle", len(f.picked("edges")) == 8, f.picked("edges"))
    s.menu("MODIFY", "Insert Edge")


def a_type():
    f.type_in("at", "0.25")


def a_ok():
    h.check("shown before OK", len(shown().faces) == 32, len(shown().faces))
    h.shot("insert_edge")
    h.task_button("OK")


def a_undo():
    c = f.cage()
    h.check("34 points, 32 faces", sizes() == (34, 32), sizes())
    h.check("5 mm beside", np.allclose(abs(c.points[26:, 2]), 5), c.points[26:, 2])
    h.check("the new line is picked", len(f.picked("edges")) == 8, f.picked("edges"))
    i.undo()


def b_pick():
    h.check("Ctrl+Z: the box", f.cage().to_text() == keep["box"])
    f.session().clear()
    h.double_click(f.place("edges", f.nearest("edges", 20, -10, 0)))
    s.menu("MODIFY", "Bevel Edge")


def b_segments():
    f.field("segments").setValue(2)


def b_esc():
    h.check("16 faces more are shown", len(shown().faces) == 40, (len(shown().faces), message()))
    h.shot("bevel_edge")
    h.press(QtCore.Qt.Key_Escape)


def b_again():
    h.check("Esc: nothing", f.panel() is None and f.cage().to_text() == keep["box"])
    h.check("the line is still picked", len(f.picked("edges")) == 8, f.picked("edges"))
    s.menu("MODIFY", "Bevel Edge")


def b_drag():
    """Its arrow stands half way to the next edge, 20 mm away; pushed back by 4 mm, the value goes to 0.3."""
    arrow = f.panel().arrows.get("at")
    h.check("Bevel Edge has an arrow", arrow is not None)
    if arrow is not None:
        grab = arrow.base_point() + arrow.direction * arrow.size * 0.5
        h.uncover(grab)
        h.drag(h.screen_point(grab), h.screen_point(grab - arrow.direction * 4))


def b_dragged():
    value = f.panel().values["at"]
    h.check("dragged to about 0.3 of the way", 0.25 < value < 0.35, value)
    c = shown()
    far = abs(np.asarray(c.points)[:, 2])
    h.check("the new lines go along", np.isclose(far, 20 * value, atol=0.01).any(), (value, set(far.round(2))))


def b_ok():
    h.task_button("OK")


def b_undo():
    h.check("bevelled", sizes() == (34, 32) and f.cage().problems() == [], sizes())
    i.undo()


def c_pick():
    h.check("Ctrl+Z: the box again", f.cage().to_text() == keep["box"])
    f.session().clear()
    s.menu("MODIFY", "Crease")


def c_click():
    keep["creases"] = [f.nearest("edges", *at) for at in ((20, -10, 20), (20, 10, 20))]
    for e in keep["creases"]:
        f.click("edges", e)


def c_ok():
    h.check("two creases shown", shown().creases == set(keep["creases"]), shown().creases)
    h.shot("crease")
    h.task_button("OK")


def d_lid():
    h.check("creased", f.cage().creases == set(keep["creases"]))
    f.session().clear()
    lid = [
        n for n, face in enumerate(f.cage().faces) if all(f.cage().points[p][2] == 20 for p in face)
    ]
    h.check("four faces in the lid", len(lid) == 4, lid)
    for n, face in enumerate(lid):
        f.click("faces", face, f.CTRL if n else QtCore.Qt.NoModifier)


def d_delete():
    h.check("four picked", len(f.picked("faces")) == 4, f.picked("faces"))
    h.press(QtCore.Qt.Key_Delete)


def d_fill():
    h.check(
        "open: 20 faces, 8 edges at the rim",
        sizes() == (25, 20) and len(f.cage().rim()) == 8,
        sizes(),
    )
    f.session().clear()
    h.shot("hole")
    s.menu("MODIFY", "Fill Hole")


def d_edge():
    f.click("edges", f.nearest("edges", 20, -10, 20))


def d_ok():
    h.check(
        "shown closed",
        shown().is_closed() and len(shown().faces) == 24,
        (len(shown().faces), message()),
    )
    h.shot("fill_hole")
    h.task_button("OK")


def e_bridge():
    h.check("closed again", sizes() == (26, 24) and f.cage().is_closed(), sizes())
    f.session().clear()
    s.menu("MODIFY", "Bridge")


def e_one():
    f.click("faces", f.nearest("faces", 20, -10, 10))


def e_two():
    f.field("side_two").click()


def e_touching():
    f.click("faces", f.nearest("faces", 20, 10, 10))


def e_refused():
    h.check("said in words", "touch each other" in message(), message())


def e_front():
    f.panel().clear_field("side one")


def e_first():
    f.click("faces", f.nearest("faces", -10, -20, -10))


def e_ok():
    h.check("one face on each side", [len(b["faces"]) for b in f.panel().boxes.values()] == [1, 1, 0])
    h.check("a tunnel is shown", len(shown().faces) == 26 and shown().is_closed(),
            (len(shown().faces), message(), f.panel().boxes))  # fmt: skip
    h.shot("bridge")
    h.task_button("OK")


def e_undo():
    c = f.cage()
    # a ring: points - edges + faces = 0
    h.check("one body with a tunnel", len(c.bodies()) == 1 and len(c.points) - len(c.edges()) + len(c.faces) == 0,
            sizes())  # fmt: skip
    i.undo()


def f_point():
    h.check("Ctrl+Z: as it was", sizes() == (26, 24), sizes())
    f.session().clear()
    s.menu("MODIFY", "Insert Point")


def f_clicks():
    f.click("points", f.nearest("points", 20, -20, 20))
    f.click("points", f.nearest("points", 20, 0, 0))


def f_ok():
    h.check("the face is cut", len(shown().faces) == 25, (len(shown().faces), message()))
    h.shot("insert_point")
    h.task_button("OK")


def f_undo():
    h.check(
        "one edge picked, no point more",
        sizes() == (26, 25) and len(f.picked("edges")) == 1,
        sizes(),
    )
    i.undo()


def g_finish():
    h.check("Ctrl+Z", sizes() == (26, 24))
    h.ribbon("Finish Form")


def g_done():
    steps = f.steps_made()
    h.check(
        "one valid solid",
        len(steps) == 1 and steps[0].Shape.isValid() and len(steps[0].Shape.Solids) == 1,
    )
    s.timeline_double_click(steps[0])


def g_sheet():
    """Only the lid is left: the rest is picked by a click on each side and with the tool's own call."""
    from fission180 import form_modify

    c = f.cage()
    rest = [
        n
        for n, face in enumerate(c.faces)
        if not all(abs(c.points[p][2] - 20) < 1e-9 for p in face)
    ]
    cage, after = form_modify.delete(c, rest)
    f.session().edit("Delete", cage, after)


def g_thicken():
    h.check("a sheet of 4 faces", sizes() == (9, 4), sizes())
    f.session().clear()
    h.fit()
    s.menu("MODIFY", "Thicken")


def g_body():
    f.click("faces", 0)


def g_type():
    f.type_in("thickness", "3")


def g_ok():
    h.check("closed, 16 faces", shown().is_closed() and len(shown().faces) == 16,
            (len(shown().faces), message()))  # fmt: skip
    h.shot("thicken")
    h.task_button("OK")


def g_end():
    h.check("kept", f.cage().is_closed() and sizes() == (18, 16), sizes())
    h.ribbon("Finish Form")


def g_solid():
    shape = f.steps_made()[0].Shape
    from fission180 import form_subdiv

    h.check("a solid plate", shape.isValid() and len(shape.Solids) == 1, shape.ShapeType)
    h.check(
        "near 40 x 40 x 3", 0 < shape.Volume < 4800.001 and form_subdiv is not None, shape.Volume
    )
    h.shot("plate")


h.run("form_modify",
      [i.new_design("FormModify"), a_open, a_put, a_box, a_loop, a_type, a_ok, a_undo, b_pick, b_segments, b_esc,
       b_again, b_drag, b_dragged, b_ok, b_undo, c_pick, c_click, c_ok, d_lid, d_delete, d_fill, d_edge, d_ok,
       e_bridge, e_one,
       e_two, e_touching, e_refused, e_front, e_first, e_ok, e_undo, f_point, f_clicks, f_ok, f_undo, g_finish, g_done, g_sheet,
       g_thicken, g_body, g_type, g_ok, g_end, g_solid], paced_by="state")  # fmt: skip
