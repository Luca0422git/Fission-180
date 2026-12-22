# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form > MODIFY against real bodies, in FreeCAD without a window (Fission180Tests/unit/
test_form_modify_freecad.py runs it). Prints "form modify OK|BAD <what>" and "form modify done <n>".

  * Pull to a cylinder that stands elsewhere and turned, seen from a form with a place of its own: every
    point of the surface lies on it exactly; to a mesh; to the nearest of two bodies;
  * Match to a circle of a body, G0 and G1: the row beside the rim lies in the face there;
  * what every tool makes of a box becomes a valid solid."""

import math

import numpy as np

DONE = [0]


def check(what, good, note=""):
    DONE[0] += 1
    print("form modify %s %s%s" % ("OK" if good else "BAD", what, " (%s)" % (note,) if note else ""))


def _tube(radius, heights, n=8):
    from fission180 import form_cage as fc

    points = [(radius * math.cos(2 * math.pi * i / n), radius * math.sin(2 * math.pi * i / n), z)
              for z in heights for i in range(n)]  # fmt: skip
    return fc.Cage(points, [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i)
                            for k in range(len(heights) - 1) for i in range(n)])  # fmt: skip


def pulls():
    import FreeCAD as App
    import Mesh

    from fission180 import form_cage as fc, form_modify, form_outside, form_subdiv as fs, form_tools as ft  # noqa: F401

    doc = App.newDocument("FormPull")
    turn = App.Rotation(App.Vector(1, 2, 3), 40)
    body = doc.addObject("PartDesign::Body", "Body")
    step = body.newObject("PartDesign::AdditiveCylinder", "Cylinder")
    step.Radius, step.Height = 15, 80
    body.Placement = App.Placement(App.Vector(100, 20, 5), turn)
    doc.recompute()
    # the form's own axes: the cylinder's, 40 mm up its middle
    place = body.Placement.multiply(App.Placement(App.Vector(0, 0, 40), App.Rotation()))
    target = form_outside.read(body, "", ("models",), place)
    check("the cylinder is picked", target is not None)
    cage = _tube(22, (-20, -10, 0, 10, 20))
    boxes = {"points": {"points": list(range(40))}, "target": {"models": [target]}}
    for kind, near in (("Control Points", 1e-6), ("Surface Points", 2e-4)):
        made = ft.TOOLS["Pull"](cage, boxes, {"kind": kind, "target": "Select Targets"})[0]
        places = made.points if kind == "Control Points" else fs.Refined(made, 1).points[:40]
        off = abs(np.hypot(places[:, 0], places[:, 1]) - 15).max()
        check("%s on the cylinder" % kind, off < near, off)
    ball = App.ActiveDocument.addObject("Mesh::Feature", "Ball")
    ball.Mesh = Mesh.createSphere(12, 60)
    ball.Placement = place
    doc.recompute()
    mesh = form_outside.read(ball, "", ("models",), place)
    check("a mesh is picked", mesh is not None)
    if mesh is not None:
        made = ft.TOOLS["Pull"](cage, {"points": boxes["points"], "target": {"models": [mesh]}},
                                {"kind": "Control Points", "target": "Select Targets"})[0]  # fmt: skip
        away = np.linalg.norm(made.points, axis=1)
        check("on the mesh", away.min() > 11.9 and away.max() < 12.001, (away.min(), away.max()))
        both = {"points": boxes["points"], "target": {"models": [mesh, target]}}
        made = ft.TOOLS["Pull"](cage, both, {"kind": "Control Points", "target": "Select Targets"})[0]
        off = abs(np.hypot(made.points[:, 0], made.points[:, 1]) - 15).max()
        check("the nearest of two bodies", off < 1e-6, off)
        context = ft.Context(doc, placement=place)
        made = ft.TOOLS["Pull"](cage, {"points": {"points": list(range(40))}},
                                {"kind": "Control Points"}, context)[0]  # fmt: skip
        off = abs(np.hypot(made.points[:, 0], made.points[:, 1]) - 15).max()
        check("Auto: the bodies in sight", off < 1e-6, off)
    try:
        ft.TOOLS["Pull"](cage, {"points": {"points": [0]}}, {}, ft.Context(App.newDocument("Empty")))
        check("Auto without a body is said", False)
    except fc.FormError as err:
        check("Auto without a body is said", "no other body" in str(err), err)
    App.closeDocument("Empty")
    App.closeDocument(doc.Name)


def matches():
    import FreeCAD as App

    from fission180 import form_modify, form_outside, form_subdiv as fs, form_tools as ft  # noqa: F401

    doc = App.newDocument("FormMatch")
    body = doc.addObject("Part::Cylinder", "Cylinder")
    body.Radius, body.Height = 15, 30
    body.Placement = App.Placement(App.Vector(-40, 7, 3), App.Rotation(App.Vector(0, 1, 1), 70))
    doc.recompute()
    place = body.Placement
    sub = next("Edge%d" % n for n, e in enumerate(body.Shape.Edges, 1)
               if e.Closed and abs(body.Placement.inverse().multVec(e.CenterOfMass).z - 30) < 1e-6)  # fmt: skip
    edge = form_outside.read(body, sub, ("curves",), place)
    check("the circle is picked", edge is not None and edge.closed)
    faces = form_modify.faces_beside([edge], doc)
    check("two faces beside it", len(faces) == 2, len(faces))
    cage = _tube(18, (60, 50, 42, 34))  # above the cylinder, its rim near the circle
    cage.faces = [f[::-1] for f in cage.faces]
    cage = cage.copy()
    rim = [e for e in cage.rim() if min(e) >= 24]
    boxes = {"rim": {"edges": rim}, "match": {"curves": [edge]}}
    context = ft.Context(doc)
    for gap in ("Connected (G0)", "Tangent (G1)"):
        made = ft.TOOLS["Match"](cage, boxes, {"continuity": gap}, context)[0]
        fine = fs.Refined(made, 3)
        seam = fine.points[sorted({p for e in rim for p in fine.lines[e]})]
        off = max(abs(np.hypot(seam[:, 0], seam[:, 1]) - 15).max(), abs(seam[:, 2] - 30).max())
        check("%s: the rim on the circle" % gap, off < 0.03, off)
        if "G1" in gap:
            step = made.points[16:24] - made.points[24:32]
            lean = abs(step[:, :2]).max()  # (the cylinder's side runs straight up from the circle)
            check("goes on along the cylinder's side", lean < 1e-6 and (step[:, 2] > 1).all(), lean)
    App.closeDocument(doc.Name)


def solids():
    from fission180 import form_brep, form_cage as fc, form_modify as fm

    box = fc.box(40, 40, 40)
    ring = [e for e in box.edges() if all(abs(box.points[p][2]) < 1e-9 for p in e)]
    lid = [n for n, f in enumerate(box.faces) if all(box.points[p][2] == 20 for p in f)]
    side = [next(n for n, f in enumerate(box.faces) if np.allclose(box.points[list(f)].mean(axis=0), at))
            for at in ((20, 10, 10), (-10, -20, -10))]  # fmt: skip
    every = range(len(box.faces))
    open_box = fm.delete(box, lid)[0]
    made = {
        "Insert Edge": fm.insert_edge(box, ring, 0.3)[0],
        "Insert Edge, Exact": fm.insert_edge(box, ring, 0.5, "both", "exact")[0],
        "Subdivide": fm.subdivide(box, every, 2, 2, "exact")[0],
        "Bridge": fm.bridge(box, {"faces": side[:1]}, {"faces": side[1:]}, 3)[0],
        "Fill Star": fm.fill_hole(open_box, open_box.rim()[0], "star")[0],
        "Collapse": fm.fill_hole(open_box, open_box.rim()[0], "collapse")[0],
        "Crease": fm.crease(box, ring)[0],
        "Bevel Edge": fm.bevel_edge(box, ring, 0.3, 2)[0],
        "Slide Edge": fm.slide_edge(box, ring, 0.4)[0],
        "Smooth": fm.smooth(box, lid, 0.5)[0],
        "Interpolate": fm.interpolate(box)[0],
        "Thicken, sharp": fm.thicken(open_box, 3)[0],
        "Thicken, soft": fm.thicken(open_box, 3, "soft")[0],
    }
    for name, cage in made.items():
        try:
            shape = form_brep.shape(cage)
        except Exception as err:
            check(name, False, err)
            continue
        check(name, shape.isValid() and shape.ShapeType == "Solid" and shape.Volume > 0,
              (shape.ShapeType, round(shape.Volume, 1)))  # fmt: skip


def _volume(shape):
    points, corners = shape.tessellate(0.01)
    p, t = np.array([tuple(x) for x in points]), np.array(corners)
    return float(np.einsum("ij,ij->i", p[t[:, 0]], np.cross(p[t[:, 1]], p[t[:, 2]])).sum() / 6)


def things():
    """A mouse, a bottle, a mask, a cup: solids of the volume of their surface; a fillet on the mouse's
    foot, a hole through the mask."""
    import FreeCAD as App
    import Part

    from Fission180Tests import form_things
    from fission180 import form_brep, form_subdiv as fs

    for name, make in form_things.THINGS.items():
        cage = list(make())[-1][1]
        shape = form_brep.shape(cage)
        kind = "Solid" if cage.is_closed() else "Shell"
        check(name, shape.isValid() and shape.ShapeType == kind, (shape.ShapeType, len(shape.Faces)))
        if kind == "Solid":
            volume = fs.Refined(cage, 4).volume()
            # (from its triangles: FreeCAD's own sum is 1.7 % off on the mouse, hunt-reports/modify.md)
            check("%s: its volume" % name, abs(_volume(shape) / volume - 1) < 1e-3,
                  (round(_volume(shape), 1), round(volume, 1), "FreeCAD says %.1f" % shape.Volume))  # fmt: skip
        if name == "mouse":
            foot = [e for e in shape.Edges if e.BoundBox.ZMax < 1e-3 and e.Length > 1]
            round_ = shape.makeFillet(1.0, foot)
            check("a fillet round the foot", round_.isValid() and _volume(round_) < _volume(shape), len(foot))
        if name == "mask":
            cut = shape.cut(Part.makeCylinder(4, 400, App.Vector(0, -60, -100)))
            check("a hole for the mouth", cut.isValid() and cut.Volume < shape.Volume, cut.Volume)


def main():
    for part in (pulls, matches, solids, things):
        try:
            part()
        except Exception as err:
            import traceback

            traceback.print_exc()
            check(part.__name__, False, err)
    print("form modify done %d" % DONE[0])
