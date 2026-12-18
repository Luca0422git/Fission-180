# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawing dimensions keep measuring the same edges of the part when it moves or changes
(bug hunt 2026-12-18: after Drive Joints a 20 mm dimension on the moved part read 0: it kept
the number of the view edge it was put on, and that number was another edge once the view
was drawn again). Real input for the drive, the undo and the redo; the dimensions are made
with the dimension tools' own function (drawing.add_dimension, which every tool calls), the
ordinate with drawing_annot.add_ordinate.

drawing_fixtures.assembly: Plate (80 x 50 x 8 at the origin) and Post (20 x 20 x 30, x 30..50,
y 15..35, on the plate), the Post with a pin on top (radius 4, at (40, 25)); an as-built
Slider between them along X (by script, the dialog's own function). A drawing, base view Top
at 1:1, and on it:
  - the Post's front edge, horizontal: 20
  - aligned, from the Post's front left corner to the Plate's front left corner: hypot(30, 15)
  - the pin's diameter 8, its radius 4
  - the angle between the Post's left edge and the Plate's front edge: 90
  - an ordinate (X) from the Plate's front left corner to the pin: 40

  A  the values as made
  B  Workspace > Design, ASSEMBLE > Drive Joints, the joint's row, 50, OK; the drawing: the
     Post 50 to the right: 20, hypot(80, 15), 8, 4, 90, ordinate 90; every reference on the
     element its source is seen as
  C  Workspace > Design, Ctrl+Z: the drawing: the values of A again; Ctrl+Y: those of B.
     Known (not fixed): right after Ctrl+Y (and Ctrl+Z) FreeCAD recomputes the dimensions before TechDraw
     has drawn the view again, with the references the Undo / Redo put back for the new drawing, and
     TechDraw reports "2d reference is a Line" / "Invalid selection" once; the dimensions are
     right as soon as the view is drawn. Only those messages are let through, only here.
  D  save, close, reopen: the values of B
  E  a design edit (the pin's radius 5, by script): diameter 10, radius 5, the rest as B
"""

import math
import os
import tempfile

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import drawing_fixtures as fx
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import timeline_input as t

V = App.Vector
state = {}


def jm():
    from fission180 import joints

    return joints


def doc():
    return App.ActiveDocument


def new_design():
    s.new_design("DimFollow")()
    (plate, _pb), (post, body) = fx.assembly(doc())
    pin = body.newObject("PartDesign::AdditiveCylinder", "Pin")
    pin.Radius, pin.Height = 4.0, 5.0
    pin.Placement.Base = V(40, 25, 38)
    body.Tip = pin
    doc().recompute()
    best = None
    for i, face in enumerate(body.Shape.Faces):
        try:
            n = face.normalAt(0.5, 0.5)
        except Exception:
            continue
        if abs(n.x - 1) > 1e-6 or face.Area < 500:
            continue
        pick = jm().Pick(post, body, "Face%d" % (i + 1))
        for snap in jm().snap_candidates(pick):
            dist = (snap["point"] - V(50, 25, 23)).Length
            if best is None or dist < best[0]:
                best = (dist, pick, snap)
    doc().openTransaction("As-built Joint")
    jm().create_as_built_joint(doc(), "slider", post, plate, best[1], best[2])
    doc().commitTransaction()
    doc().recompute()
    h.fit()


def view():
    return d.bases()[0]


def width():
    from fission180 import drawing

    w, _h = drawing.view_extent(view())
    return 2 * w


def elements():
    from fission180 import drawing_annot

    return drawing_annot.elements(view())


def seen(point):
    v = view()
    q = v.projectPoint(point - v.getGeometricCenter())
    return (q.x, q.y)


def near(a, b, tol=1e-4):
    return math.hypot(a[0] - b[0], a[1] - b[1]) <= tol


def line_at(a, b):
    """The view edge drawn from global point a to b."""
    pa, pb = seen(a), seen(b)
    for name, info in elements():
        if info["kind"] == "line" and (
            (near(info["p1"], pa) and near(info["p2"], pb)) or (near(info["p1"], pb) and near(info["p2"], pa))
        ):
            return name
    return None


def vertex_at(p):
    pp = seen(p)
    for name, info in elements():
        if info["kind"] == "vertex" and near(info["point"], pp):
            return name
    return None


def circle_at(c, r):
    cc = seen(c)
    for name, info in elements():
        if info["kind"] == "circle" and near(info["center"], cc) and abs(info["radius"] - r) < 1e-6:
            return name
    return None


def a_dimensions():
    from fission180 import drawing, drawing_annot

    v = view()
    top = 38.0
    names = {
        "front": line_at(V(30, 15, top), V(50, 15, top)),
        "post_corner": vertex_at(V(30, 15, top)),
        "plate_corner": vertex_at(V(0, 0, 8)),
        "pin": circle_at(V(40, 25, 43), 4.0),
        "post_left": line_at(V(30, 15, top), V(30, 35, top)),
        "plate_front": line_at(V(0, 0, 8), V(80, 0, 8)),
    }
    h.check("A the elements to dimension are on the view", all(names.values()), names)
    if not all(names.values()):
        return
    doc().openTransaction("Dimensions")
    state["dims"] = {
        "horizontal": drawing.add_dimension(v, [names["front"]], "DistanceX", (150, 110)),
        "aligned": drawing.add_dimension(
            v, [names["post_corner"], names["plate_corner"]], "Distance", (110, 130)
        ),
        "diameter": drawing.add_dimension(v, [names["pin"]], "Diameter", (190, 150)),
        "radius": drawing.add_dimension(v, [names["pin"]], "Radius", (195, 160)),
        "angle": drawing.add_dimension(v, [names["post_left"], names["plate_front"]], "Angle", (120, 200)),
    }
    origin = drawing_annot.make_anchor(v, names["plate_corner"], seen(V(0, 0, 8)))
    anchor = drawing_annot.make_anchor(v, names["pin"], seen(V(44, 25, 43)))
    state["ordinate"] = drawing_annot.add_ordinate(v, origin, anchor, "x", (180, 230))
    doc().commitTransaction()
    doc().recompute()


def values():
    from fission180 import drawing, drawing_annot

    out = {k: drawing.dimension_value(dim) for k, dim in state["dims"].items()}
    out["ordinate"] = drawing_annot.ordinate_value(state["ordinate"])
    return out


def expected(slide, pin=4.0):
    return {
        "horizontal": 20.0,
        "aligned": math.hypot(30.0 + slide, 15.0),
        "diameter": 2 * pin,
        "radius": pin,
        "angle": 90.0,
        "ordinate": 40.0 + slide,
    }


def right(slide, pin=4.0):
    def condition():
        got, want = values(), expected(slide, pin)
        return all(got[k] is not None and abs(got[k] - want[k]) < 1e-3 for k in want)

    condition.__doc__ = "the dimensions to measure the parts with the Post at %g" % slide
    return condition


def check_values(where, slide, pin=4.0):
    h.wait_for(right(slide, pin), "%s: the dimensions on their edges" % where)
    got, want = values(), expected(slide, pin)
    for k in want:
        h.check("%s: %s %.4g" % (where, k, want[k]), got[k] is not None and abs(got[k] - want[k]) < 1e-3, got[k])


def a_check():
    state["label"] = d.page().Label
    check_values("A as made", 0.0)


def b_design():
    d.workspace("Design")


def b_drive():
    h.fit()
    j.menu("Drive Joints")


def b_row():
    t.click_row("Slider 1")


def b_type():
    p = j.panel()
    s.type_value(p.slide.widget, "50")


def b_ok():
    j.ok()


def b_drawing():
    d.workspace("Drawing", state["label"])


def b_check():
    h.wait_for(lambda: abs(width() - 100) < 1e-3, "the view to show the driven Post")
    check_values("B after Drive Joints", 50.0)


def c_design():
    d.workspace("Design")


import re

KNOWN_UNDO = re.compile(r"2d reference is a |Invalid selection - Det = 0")


def known_undo_messages(where):
    """Errors so far: only TechDraw's known message after Undo (see C) may be among them."""
    h.settle()
    errors = h.new_errors()
    others = [e for e in errors if not KNOWN_UNDO.search(e)]
    h.check("%s: no other error" % where, not others, others)
    if errors and not others:
        print("[Fission 180] %s: TechDraw's known message after Undo: %d lines" % (where, len(errors)), flush=True)


def c_undo():
    s.undo()


def c_drawing():
    known_undo_messages("C after Ctrl+Z")
    d.workspace("Drawing", state["label"])


def c_undone():
    check_values("C after Ctrl+Z", 0.0)
    known_undo_messages("C the drawing after Ctrl+Z")


def c_redo():
    s.redo()
    check_values("C after Ctrl+Y", 50.0)
    known_undo_messages("C after Ctrl+Y")


def d_save():
    path = os.path.join(tempfile.mkdtemp(), "dim_follow.FCStd")
    state["path"] = path
    doc().saveAs(path)
    App.closeDocument(doc().Name)


def d_open():
    App.openDocument(state["path"])
    doc().recompute()


def d_reopened():
    from fission180 import drawing

    page = drawing.drawings(doc())[0]
    dims = {}
    for obj in page.Views:
        if obj.TypeId == drawing.DIMENSION:
            dims.setdefault(obj.Type, []).append(obj)
    state["dims"] = {
        "horizontal": dims["DistanceX"][0],
        "aligned": dims["Distance"][0],
        "diameter": dims["Diameter"][0],
        "radius": dims["Radius"][0],
        "angle": dims["Angle"][0],
    }
    from fission180 import drawing_annot

    state["ordinate"] = [
        o for o in drawing_annot.annotations_of(page) if drawing_annot.annotation_data(o).get("kind") == "ordinate"
    ][0]
    check_values("D after save and reopen", 50.0)


def e_edit():
    pin = doc().getObject("Pin")
    doc().openTransaction("Pin radius")
    pin.Radius = 5.0
    doc().commitTransaction()
    doc().recompute()


def e_check():
    check_values("E after the pin's radius changed", 50.0, pin=5.0)


h.run(
    "drawing_dimension_follow",
    [new_design]
    + d.drawing_steps("asm", base_at=(150.0, 180.0), scale="1:1", orientation="Top")
    + [a_dimensions, a_check, b_design, b_drive, b_row, b_type, b_ok, b_drawing, b_check]
    + [c_design, c_undo, c_drawing, c_undone, c_redo, d_save, d_open, d_reopened, e_edit, e_check],
    paced_by="state",
)
