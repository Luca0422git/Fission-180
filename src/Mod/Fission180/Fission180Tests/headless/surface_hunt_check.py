# SPDX-License-Identifier: LGPL-2.1-or-later
"""The SURFACE tab's bug hunt (2026-12-18), in real FreeCAD without a window
(Fission180Tests/unit/test_surface_hunt_freecad.py runs it).

OpenCASCADE turns a round face inside out and calls the result valid (docs/fission180/dev/
lessons.md, "OpenCASCADE's offsets turn a round wall inside out"). Found in the SURFACE tab:

- Offset, Sharp Offset: a cylinder of radius 10 offset -15 came back as a cylinder of radius 5,
  -25 as radius 15, -10 as a face of no area; a sphere of radius 10 offset -12 as a sphere of
  radius 2 (Rounded refused them). Now refused with the reason, so the dialog holds the
  distance at the furthest that works.
- Extrude with a taper: an open arc of radius 10 extruded 20 mm with a taper that takes it in
  by more than its radius came out flipped, an arc on the other side of its centre (a closed
  circle was refused). Now refused the same way.
- Ruled, Tangent: a band 30 mm into a disc of radius 10 ran through the centre and out to
  radius 20; 15 folded over itself; exactly 10 gave OpenCASCADE's bare
  "Standard_ConstructionError". Now refused with the reason.
- Stitch of faces that face in (Patch steps): the solid looked right (+6000) but a fillet on
  it came back invalid, -5496.58 (shell_solid.solid_of, used wherever a shell is made solid).
- Unstitch with the whole body picked: one new body for a cylinder's three faces, two lost.

Each check compares with the geometry the case builds (radii, areas), never with the code's
own reading of it. Prints "surface hunt check OK|BAD <what>" and "surface hunt check done <n>".
"""

import math

import FreeCAD as App
import Part

from fission180 import surface_core as core
from fission180 import surface_geom as g
from fission180.surface_core import SurfaceError

V = App.Vector
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("surface hunt check %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _refused(fn):
    try:
        fn()
    except SurfaceError as exc:
        return str(exc)
    return ""


def offset_round_faces():
    cyl = Part.makeCylinder(10, 20)
    side = [f for f in cyl.Faces if f.Surface.TypeId == "Part::GeomCylinder"][0]
    for d in (-10.0, -15.0, -25.0):
        why = _refused(lambda: g.offset_faces([side], d, "sharp"))
        _print(bool(why), "offset: a cylinder of radius 10 offset %g (Sharp) is refused (%s)"
               % (d, why[:80]))
        _print("smaller" in why, "offset %g: the reason asks for a smaller distance" % d)
    for d in (-5.0, -9.9, 5.0):
        got = g.offset_faces([side], d, "sharp")
        want = 2 * math.pi * (10.0 + d) * 20.0
        _print(abs(got.Area - want) < 1e-6 * want,
               "offset: radius 10 offset %g has the area of radius %g (%.4f, %.4f)"
               % (d, 10 + d, got.Area, want))
    sphere = Part.makeSphere(10).Faces[0]
    why = _refused(lambda: g.offset_faces([sphere], -12.0, "sharp"))
    _print(bool(why), "offset: a sphere of radius 10 offset -12 is refused")
    got = g.offset_faces([sphere], -9.0, "sharp")
    _print(abs(got.Area - 4 * math.pi) < 1e-4, "offset: the sphere offset -9 is radius 1")
    # a box's walls (flat faces, sharp corners): carried-on corners are not a fold
    box = Part.makeBox(30, 20, 10)
    walls = [f for f in box.Faces if abs(f.normalAt(0, 0).z) < 1e-9]
    for d in (3.0, -3.0):
        got = g.offset_faces(walls, d, "sharp")
        _print(got.isValid() and len(got.Faces) == 4, "offset: a box's walls %g (Sharp) still work" % d)


def taper_past_centre():
    arc = Part.ArcOfCircle(Part.Circle(V(0, 0, 0), V(0, 0, 1), 10), 0, math.pi).toShape()
    circle = Part.Circle(V(0, 0, 0), V(0, 0, 1), 10).toShape()
    n = V(0, 0, 1)

    def extrude(profile, taper):
        o = core.with_defaults("extrude", {"distance": 20.0, "taper": taper})
        return g.extrude_curves([profile], n, o)

    # the arc runs anticlockwise: a positive taper takes it in towards its centre
    reach = math.degrees(math.atan(10.0 / 20.0))  # 26.57: in by its radius over 20 mm
    for taper in (30.0, 60.0, 85.0):
        why = _refused(lambda: extrude(arc, taper))
        _print(bool(why) and "smaller" in why,
               "taper: an arc of radius 10 tapered %g over 20 mm (past its centre) is refused"
               % taper)
    got = extrude(arc, reach - 1.0)
    top = 10.0 - 20.0 * math.tan(math.radians(reach - 1.0))
    box = got.BoundBox
    _print(abs(box.XMax - 10.0) < 1e-6 and box.YMin > -1e-6,
           "taper: %.2f deg still works, on the arc's own side (its top radius %.3f)"
           % (reach - 1.0, top))
    got = extrude(arc, -60.0)
    _print(got.isValid() and abs(got.BoundBox.XMax - (10 + 20 * math.tan(math.radians(60)))) < 1e-3,
           "taper: -60 deg widens the arc")
    why = _refused(lambda: extrude(circle, -30.0))
    _print(bool(why), "taper: a circle shrunk past its centre is refused (as before)")


def ruled_into_round_edge():
    circle = Part.Circle(V(0, 0, 0), V(0, 0, 1), 10).toShape()
    disc = Part.Face(Part.Wire([circle]))
    edge = disc.Edges[0]
    # Tangent: a negative distance runs into the disc (towards the centre)
    for d in (-10.0, -15.0, -30.0):
        why = _refused(lambda: g.ruled([(edge, disc, None, False)], "tangent", d))
        _print(bool(why) and "smaller" in why,
               "ruled: a band %g into a disc of radius 10 is refused (%s)" % (d, why[:60]))
    got = g.ruled([(edge, disc, None, False)], "tangent", -9.9)
    want = math.pi * (100.0 - 0.1 ** 2)
    _print(abs(got.Area - want) < 1e-3, "ruled: 9.9 into it still works (%.3f, %.3f)"
           % (got.Area, want))
    got = g.ruled([(edge, disc, None, False)], "tangent", 5.0)
    want = math.pi * (225.0 - 100.0)
    _print(abs(got.Area - want) < 1e-4 * want, "ruled: 5 out of it works (%.3f, %.3f)"
           % (got.Area, want))
    got = g.ruled([(edge, disc, None, False)], "normal", -30.0)
    want = 2 * math.pi * 10 * 30
    _print(abs(got.Area - want) < 1e-4 * want, "ruled: Normal (square to the disc) is no fold "
           "at any distance (%.3f, %.3f)" % (got.Area, want))


def stitched_faces_face_out():
    """Faces that face in (as Patch steps came out), stitched into a closed box: the solid must
    face out, so a fillet on it is right (it came back invalid, -5496.58)."""
    box = Part.makeBox(30, 20, 10)
    want = 6000.0 - 30.0 * 4.0 * (1.0 - math.pi / 4.0)
    for name, faces in (
        ("as they are", [f.copy() for f in box.Faces]),
        ("facing in", [f.reversed() for f in box.Faces]),
        ("mixed", [f.reversed() if i % 2 else f.copy() for i, f in enumerate(box.Faces)]),
    ):
        solid, _open = g.stitch([Part.makeCompound(faces)], 1.0)
        solid = solid.Solids[0] if solid.Solids else solid
        edge = [
            e for e in solid.Edges
            if abs(e.BoundBox.ZMin - 10) < 1e-6 and abs(e.BoundBox.ZMax - 10) < 1e-6
            and abs(e.BoundBox.YMax) < 1e-6
        ][0]
        filleted = solid.makeFillet(2.0, [edge])
        _print(filleted.isValid() and abs(filleted.Volume - want) < 1e-6 * want,
               "stitch: a box of faces %s, filleted 2: valid, %.4f (%.4f)"
               % (name, filleted.Volume, want))
    from fission180 import shell_solid

    shell = g.shells_or_faces(g.sew([f.reversed() for f in box.Faces], 0.0))[0]
    _print(shell.Volume < 0, "shell_solid: a shell facing in has a negative volume")
    solid = shell_solid.solid_of(shell)
    centre = V(15, 10, 5)
    out = []
    for face in solid.Faces:
        p = g.face_point(face)
        out.append(g.face_normal_at(face, p).dot(p - centre) > 0)
    _print(all(out) and abs(solid.Volume - 6000.0) < 1e-6,
           "shell_solid: its solid's faces face out (%s), 6000" % out)


def unstitch_whole_body():
    """Unstitch with the whole body picked (its browser row): every face becomes a surface
    body (one body was made for three faces: two were lost)."""
    from fission180 import bodies, surface

    doc = App.newDocument("HuntUnstitch")
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    xy = [p for p in body.Origin.OriginFeatures if "XY_Plane" in p.Name][0]
    sketch.AttachmentSupport = [(xy, "")]
    sketch.MapMode = "FlatFace"
    sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 10))
    doc.recompute()
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 20
    doc.recompute()
    whole = body.Shape.Area
    step = surface.build("unstitch", {"refs": [(body, "")]}, {})
    doc.recompute()
    pieces = surface.pieces_of(step)
    _print(len(pieces) == 2, "unstitch: a cylinder picked whole: 2 new bodies (%d)" % len(pieces))
    areas = [bodies.body_of(p).Shape.Area for p in pieces] + [body.Shape.Area]
    _print(abs(sum(areas) - whole) < 1e-6 * whole,
           "unstitch: every face kept somewhere (%.3f of %.3f)" % (sum(areas), whole))
    App.closeDocument(doc.Name)


def main():
    for case in (offset_round_faces, taper_past_centre, ruled_into_round_edge,
                 stitched_faces_face_out, unstitch_whole_body):
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s" % (case.__name__, exc))
    print("surface hunt check done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
