# SPDX-License-Identifier: LGPL-2.1-or-later
"""Editing the only step of a design, and the only step after its one body: no other body is there.

Every dialog asks which bodies are in the way of its solid. With no body there before the step the answer is an
empty one of another kind, and an edited Extrude could not read it ("This extrude cannot be built", 2026-12-29).

For each command: the step alone in its design (a New Body), and again as a Cut in one block. Its dialog is opened
from the timeline's side, a value typed, OK. The body has then the volume of the same step made with that value.
"""

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import exercise_input as e
from Fission180Tests.gui import harness as h

V = App.Vector


def sketch(body, role, *curves, up=0.0):
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.AttachmentSupport = [([f for f in body.Origin.OriginFeatures if f.Role == role][0], "")]
    sk.MapMode = "FlatFace"
    sk.AttachmentOffset = App.Placement(V(0, 0, up), App.Rotation())
    for curve in curves:
        sk.addGeometry(curve, False)
    App.ActiveDocument.recompute()
    return sk


def lines(*points, closed=True):
    points = [V(x, y, 0) for x, y in points]
    ends = points[1:] + points[:1] if closed else points[1:]
    return [Part.LineSegment(p, q) for p, q in zip(points, ends)]


def circle(x, y, r):
    return Part.Circle(V(x, y, 0), V(0, 0, 1), r)


def plane(body):
    return ([f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0], "")


def extrude(body, value, operation):
    from fission180 import extrude

    sk = sketch(body, "XY_Plane", *lines((10, 10), (20, 10), (20, 30), (10, 30)))
    return extrude.make(body, sk, {"distance": value, "operation": operation})


def revolve(body, value, operation):
    from fission180 import revolve

    sk = sketch(body, "XY_Plane", *lines((30, 10), (35, 10), (35, 20), (30, 20)), up=15.0)
    return revolve.make([(sk, "")], (sk, "V_Axis"), {"angle": value, "operation": operation})


def sweep(body, value, operation):
    from fission180 import sweep

    path = sketch(body, "XY_Plane", *lines((10, 30), (50, 30), closed=False), up=10.0)
    profile = sketch(body, "YZ_Plane", circle(30, 10, 3), up=10.0)
    return sweep.make([(profile, "")], [(path, "Edge1")], {"distance": value, "operation": operation})


def loft(body, value, operation):
    from fission180 import loft

    low, high = (sketch(body, "XY_Plane", circle(30, 30, r), up=z) for r, z in ((6, 2.0), (4, 16.0)))
    options = {"start_condition": "direction", "start_weight": value, "operation": operation}
    return loft.make([(low, ""), (high, "")], options)


def pipe(body, value, operation):
    from fission180 import pipe

    path = sketch(body, "XY_Plane", *lines((10, 30), (50, 30), closed=False), up=10.0)
    return pipe.make([(path, "Edge1")], {"section_size": value, "operation": operation})


def coil(body, value, operation):
    from fission180 import coil

    options = {"x": 30, "y": 30, "diameter": value, "revolutions": 2, "height": 8, "operation": operation}
    return coil.make(plane(body), options)


def gear(body, value, operation):
    from fission180 import gear

    options = dict(gear.DEFAULTS, x=30.0, y=30.0, module=1.0, teeth=12, thickness=value, hole=0.0, fillet=0.2)
    return gear.make(plane(body), dict(options, operation=operation))


def shape(kind, **options):
    def build(body, value, operation):
        from fission180 import primitives

        which = {k: value if v is None else v for k, v in options.items()}
        return primitives.make(kind, plane(body), dict(which, operation=operation))

    return build


def hole(body, value, _operation):
    from fission180 import hole

    faces = body.Tip.Shape.Faces
    top = max(range(len(faces)), key=lambda i: faces[i].CenterOfMass.z)
    return hole.make_single(body, body.Tip, "Face%d" % (top + 1), V(30, 30, 20), {"diameter": value})


def rib(body, value, _operation):
    from fission180 import rib

    line = sketch(body, "XY_Plane", *lines((5, 25), (25, 5), closed=False), up=10.0)
    return rib.make([(line, "Edge1")], {"thickness": value, "depth_type": "depth", "depth": 4.0})


# (command, how it is made, the row typed into, the value it is made with, the value typed, can it be the only step)
STEPS = [
    ("Extrude", extrude, "Distance", 10.0, 12.0, True),
    ("Revolve", revolve, "Angle", 10.0, 20.0, True),
    ("Sweep", sweep, "Distance", 0.5, 0.75, True),
    ("Loft", loft, "Takeoff Weight", 1.0, 1.5, True),
    ("Pipe", pipe, "Section Size", 4.0, 5.0, True),
    ("Coil", coil, "Diameter", 20.0, 24.0, True),
    ("Gear", gear, None, 5.0, 6.0, True),
    ("Box", shape("box", x=10, y=10, length=None, width=10, height=8), "Length", 10.0, 14.0, True),
    ("Cylinder", shape("cylinder", x=30, y=30, diameter=None, height=8), "Diameter", 10.0, 14.0, True),
    ("Sphere", shape("sphere", x=30, y=30, diameter=None), "Diameter", 10.0, 14.0, True),
    ("Torus", shape("torus", x=30, y=30, inner_diameter=None, torus_diameter=5), "Inner Diameter", 20.0, 24.0, True),
    ("Hole", hole, "Diameter", 5.0, 7.0, False),
    ("Rib", rib, "Thickness", 2.0, 3.0, False),
]
s = {}


def build(name, make, value, alone):
    """A design with the step, the body it is in, and the step."""
    doc = App.newDocument("OneBody")
    body = doc.addObject("PartDesign::Body", "Body")
    doc.recompute()
    if name == "Rib":  # (an inner corner for it to stand in)
        extrude_l = lines((0, 0), (40, 0), (40, 5), (5, 5), (5, 40), (0, 40))
        from fission180 import extrude as ex

        ex.make(body, sketch(body, "XY_Plane", *extrude_l), {"distance": 20.0, "operation": "new_body"})
    elif not alone:
        shape("box", x=0, y=0, length=None, width=60, height=20)(body, 60.0, "new_body")
    doc.recompute()
    step = make(body, value, "new_body" if alone else "cut")
    doc.recompute()
    return doc, step


def volumes():
    return [round(v, 4) for _label, v, _box in b.solids()]


def edit(name, make, label, first, then, alone):
    said = "%s, %s" % (name, "the only step" if alone else "in the only body")
    doc, _step = build(name, make, then, alone)
    wanted = volumes()
    App.closeDocument(doc.Name)
    doc, step = build(name, make, first, alone)
    before = volumes()
    h.check("%s: made" % said, len(wanted) == 1 and len(before) == 1 and before != wanted, (before, wanted))
    h.fit()
    from fission180 import taskui

    taskui.edit_object(step)
    h.settle()
    panel = b.panel()
    h.check("%s: its dialog opens" % said, panel is not None)
    if panel is not None:
        if name == "Gear":
            label = panel.field_labels["thickness"]
        e.value(label, "%g" % then)
        h.caught_up(panel)
        h.check("%s: nothing refused" % said, "cannot be" not in b.said(), b.said())
        e.ok()
        near = len(volumes()) == 1 and abs(volumes()[0] - wanted[0]) <= 1e-5 * wanted[0]
        h.check("%s: the new value is there" % said, near, (before, volumes(), wanted))
        h.check("%s: no step in error" % said, not b.broken(), b.broken())
    App.closeDocument(doc.Name)


def start():
    Gui.activateWorkbench("Fission180Workbench")


def steps():
    for name, make, label, first, then, can_be_alone in STEPS:
        for alone in (True, False) if can_be_alone else (False,):

            def one(row=(name, make, label, first, then, alone)):
                edit(*row)

            one.__name__ = "%s_%s" % (name.lower(), "alone" if alone else "cut")
            yield one


h.run("one_body_edited", [start] + list(steps()), paced_by="state")
