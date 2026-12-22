# SPDX-License-Identifier: LGPL-2.1-or-later
"""FORM > CREATE with real clicks: a Box placed on the Top plane (its middle, its corner, the height
typed), a Cylinder with every size typed, a Face corner by corner, Extrude of a sketch's circle. Finish
Form: each a body of its own."""

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import plane_input as pl

V = App.Vector
keep = {}


def values(*names):
    return [round(f.panel().values[n], 6) for n in names]


def a_sketch():
    import Part

    doc = App.ActiveDocument
    from fission180 import commands

    body = commands.find_body() or commands.ensure_body()
    sketch = body.newObject("Sketcher::SketchObject", "Circle")
    sketch.AttachmentSupport = (body.Origin.OriginFeatures[3], [""])
    sketch.MapMode = "FlatFace"
    sketch.addGeometry(Part.Circle(V(0, 70, 0), V(0, 0, 1), 10), False)
    doc.recompute()
    h.fit()


def b_box():
    h.ribbon("Box")


def b_plane():
    h.check("it waits for a plane", f.panel().tool.waiting(f.panel().boxes) is not None)
    pl.click_square("XY_Plane")


def b_middle():
    h.check("a plane is picked", bool(f.panel().boxes["plane"]["plane"]))
    h.check("it says what to click", "middle" in f.panel().message.text(), f.panel().message.text())
    h.shot("plane_picked")
    h.click(V(20, 10, 0))


def b_corner():
    x, y = values("x", "y")
    h.check("its middle where it was clicked", abs(x - 20) < 3 and abs(y - 10) < 3, (x, y))
    keep["middle"] = (x, y)
    h.click(V(x + 15, y + 10, 0))


def b_height():
    length, width = values("length", "width")
    h.check(
        "its sides twice as far as the corner",
        abs(length - 30) < 6 and abs(width - 20) < 6,
        (length, width),
    )
    h.click(V(-40, -40, 0))
    h.check("placed: more clicks change nothing", values("length", "width") == [length, width])
    f.type_in("height", "12")


def b_ok():
    low, high = f.cage(), f.session().shown.cage
    h.check("shown before OK", not low.faces and len(high.faces) == 24)
    h.check("an arrow for the height", "height" in f.panel().arrows)
    h.shot("box")
    h.task_button("OK")


def c_cylinder():
    from fission180 import form_create

    low, high = form_create.size_of(f.cage())
    h.check("the smooth body is 12 high", abs(high[2] - low[2] - 12) < 1e-6, (low, high))
    h.ribbon("Cylinder")


def c_typed():
    for name, text in (("x", "-40"), ("diameter", "20"), ("height", "15")):
        f.type_in(name, text)


def c_ok():
    h.check(
        "typed: nothing left to click",
        "Click" not in f.panel().message.text(),
        f.panel().message.text(),
    )
    h.task_button("OK")


def d_face():
    h.check("two bodies", len(f.session().visit.bodies) == 2, len(f.session().visit.bodies))
    h.ribbon("Face")


def d_corners():
    for x, y in ((-20, -60), (0, -60), (0, -40), (-20, -40)):
        h.click(V(x, y, 0))


def d_ok():
    h.check(
        "four corners, a face", len(f.session().shown.cage.bodies()) == 3, f.panel().message.text()
    )
    h.shot("face")
    h.task_button("OK")


def e_extrude():
    s.menu("CREATE", "Extrude")


def e_circle():
    h.click(V(10, 70, 0))


def e_ok():
    h.check(
        "the circle is the profile",
        len(f.panel().boxes["curves"]["curves"]) == 1,
        f.panel().message.text(),
    )
    f.type_in("distance", "25")
    h.shot("extrude")
    h.task_button("OK")


def g_finish():
    keep["count"] = len(f.session().visit.bodies)
    h.check("four bodies", keep["count"] == 4, keep["count"])
    h.shot("all")
    h.ribbon("Finish Form")


def g_done():
    made = f.steps_made()
    h.check(
        "four steps, sound", len(made) == 4 and all(one.Shape.isValid() for one in made), len(made)
    )
    solids = [one for one in made if one.Shape.Solids]
    h.check("the box is a solid, the others surfaces", len(solids) == 1, len(solids))
    top = max(one.Shape.BoundBox.ZMax for one in made)
    h.check("the extrude is 25 high", abs(top - 25) < 1e-3, top)
    h.shot("finished")


h.run("form_create",
      [i.new_design("FormCreate"), a_sketch, lambda: h.ribbon("Create Form"), b_box, b_plane, b_middle,
       b_corner, b_height, b_ok, c_cylinder, f.top_plane, c_typed, c_ok, d_face, d_corners, d_ok,
       e_extrude, e_circle, e_ok, g_finish, g_done], paced_by="state")  # fmt: skip
