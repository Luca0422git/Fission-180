# SPDX-License-Identifier: LGPL-2.1-or-later
"""Makes copy_joint_v1.FCStd, a design saved by Fission 180 before pasted copies became
flexible (0.1.0-beta.4.5.1): a joint made on a part inside a pasted copy then moved the
whole copy. Run headless at a commit before that change (it was made at 1d2b2360, develop
before the fix), with the module on the path:

    freecadcmd -c "import sys; sys.path.insert(0, '<module>');
                   from Fission180Tests.fixtures import make_old_copy_joint as m; m.main()"

The design (also built by Fission180Tests/headless/copy_joint_check.py with today's code):
  Base     a component, 100 x 100 x 5 block (x 0..100, y 0..100, z -5..0), grounded
  Stator   a component holding Housing (40 x 30 x 10 block at the origin) and Bolt (a
           cylinder r 3, 15 high, at x 10, y 10), standing at x -100
  Stator:2 a copy of Stator (instances.make_instance) at x -200
  Rigid 1  the copy's Bolt (bottom face, centre) onto Base's top face at (60, 50)
"""

import math
import os
import sys

import FreeCAD as App
import Part

HERE = os.path.dirname(os.path.abspath(__file__))
V = App.Vector
FILE = "copy_joint_v1.FCStd"


def _block(doc, container, rect, height, z=0.0):
    from fission180 import components

    body = components.new_body_in(doc, container)
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    plane = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
    sketch.AttachmentSupport = [(plane, "")]
    sketch.MapMode = "FlatFace"
    sketch.AttachmentOffset = App.Placement(V(0, 0, z), App.Rotation())
    x0, y0, x1, y1 = rect
    pts = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = height
    body.Tip = pad
    return body


def _cylinder(doc, container, centre, radius, height):
    from fission180 import components

    body = components.new_body_in(doc, container)
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    plane = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
    sketch.AttachmentSupport = [(plane, "")]
    sketch.MapMode = "FlatFace"
    sketch.addGeometry(Part.Circle(V(centre[0], centre[1], 0), V(0, 0, 1), radius))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = height
    body.Tip = pad
    return body


def bottom_circle(body):
    """Name of the body's flat round face lowest down (a cylinder's bottom)."""
    best = None
    for i, face in enumerate(body.Shape.Faces):
        if face.Surface.TypeId != "Part::GeomPlane":
            continue
        if abs(face.Area - math.pi * 9) > 1e-6:
            continue
        z = face.CenterOfMass.z
        if best is None or z < best[0]:
            best = (z, "Face%d" % (i + 1))
    return best[1] if best else None


def top_face(body):
    best = None
    for i, face in enumerate(body.Shape.Faces):
        if face.Surface.TypeId != "Part::GeomPlane":
            continue
        z = face.CenterOfMass.z
        if best is None or z > best[0]:
            best = (z, "Face%d" % (i + 1))
    return best[1]


def build(doc):
    """The design above; returns {name: object} with base, stator, copy, copy_bolt_body,
    copy_housing_body, joint."""
    from fission180 import components, instances, joints

    base = components.new_component(doc, "Base")
    base_body = _block(doc, base, (0, 0, 100, 100), 5, z=-5)
    stator = components.new_component(doc, "Stator")
    housing = components.new_component(doc, "Housing", parent=stator)
    _block(doc, housing, (0, 0, 40, 30), 10)
    bolt = components.new_component(doc, "Bolt", parent=stator)
    _cylinder(doc, bolt, (10, 10), 3, 15)
    stator.Placement = App.Placement(V(-100, 0, 0), App.Rotation())
    doc.recompute()
    copy = instances.make_instance(stator, placement=App.Placement(V(-200, 0, 0), App.Rotation()))
    doc.recompute()
    instances.sync(doc)
    doc.recompute()
    rows = {  # (the labels get their names back with the workbench's watch: by source)
        instances.nested_source(x).Label: x for x in copy.Group if components.is_component(x)
    }
    copy_bolt = components.bodies_in(doc, rows["Bolt"])[0]
    copy_housing = components.bodies_in(doc, rows["Housing"])[0]
    doc.openTransaction("Ground")
    joints.ground(base)
    doc.commitTransaction()
    p1 = joints.Pick(joints.part_of(copy_bolt), copy_bolt, bottom_circle(copy_bolt))
    p2 = joints.Pick(base, base_body, top_face(base_body), V(60, 50, 0))
    s1 = [c for c in joints.snap_candidates(p1) if c["kind"] == "centre"][0]
    s2 = joints.nearest_snap(joints.snap_candidates(p2), V(60, 50, 0))
    doc.openTransaction("Joint")
    joint = joints.create_joint(doc, "rigid", p1, s1, p2, s2)
    joints.align(joint, first=True)
    doc.commitTransaction()
    doc.recompute()
    joints.solve(doc)
    doc.recompute()
    return {
        "base": base,
        "stator": stator,
        "copy": copy,
        "copy_bolt_body": copy_bolt,
        "copy_housing_body": copy_housing,
        "joint": joint,
    }


def main(out=HERE):
    from fission180 import bodies

    App.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly").SetBool(
        "SolveOnRecompute", False
    )
    doc = App.newDocument("CopyJointV1")
    doc.UndoMode = 1
    made = build(doc)
    for key in ("copy_bolt_body", "copy_housing_body"):
        b = bodies.global_shape(made[key]).BoundBox
        print("make_old_copy_joint %s %.4f %.4f %.4f" % (key, b.XMin, b.YMin, b.ZMin), flush=True)
    path = os.path.join(out, FILE)
    doc.saveAs(path)
    print("make_old_copy_joint saved %s" % path, flush=True)


if __name__ == "__main__" and len(sys.argv) > 1:
    main()
