# SPDX-License-Identifier: LGPL-2.1-or-later
"""The size a construction plane is drawn at, from the face it was made on (plane_size.py),
in real FreeCAD without a window; run by Fission180Tests/unit/test_plane_size_freecad.py.
Prints "plane size BAD <what>" for every failed check and "plane size done <n>" at the end.

A plate 100 x 80 x 10 with a post 60..80 x 50..70 on it, 20 high (one body: the post's sides
show from z 10 to 20). By hand, a margin of a tenth of the larger side (2) round each:
  top     an Offset Plane 5 above the post's top: the post's top, 20 x 20, seen square onto
          the plane: x 58..82, y 48..72 in the design's frame, at z 25 (FreeCAD's own square:
          the body's box, 0..100 x 0..80 and more)
  side    an Offset Plane 3 out from the post's front face (y 50, so at y 47): x 58..82,
          z 8..22
  mid     a Midplane of the post's left and right faces (x 70): both faces, y 48..72, z 8..22
  origin  an Offset Plane from XY: no face, no square of its own (FreeCAD's size)
"""

import FreeCAD as App

from fission180 import construct, extrude, plane_size, sketch_ui

V = App.Vector
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("plane size %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _rect(doc, x0, y0, x1, y1, body):
    import Part

    xy = (sketch_ui.origin_planes(body)["XY_Plane"], "")
    sk = sketch_ui.create_sketch(body, xy)
    pts = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    doc.recompute()
    return sk


def _face(feature, test):
    for i, face in enumerate(feature.Shape.Faces):
        if test(face):
            return "Face%d" % (i + 1)
    return None


def _global_box(datum):
    """(x0, x1, y0, y1, z0, z1) of the square plane_size draws, in the design's frame."""
    box = plane_size.rect(plane_size.local_points(datum))
    if box is None:
        return None
    place = datum.getGlobalPlacement()
    pts = [place.multVec(V(x, y, 0)) for x, y, _z in plane_size.corners(box)]
    return (
        round(min(p.x for p in pts), 6),
        round(max(p.x for p in pts), 6),
        round(min(p.y for p in pts), 6),
        round(max(p.y for p in pts), 6),
        round(min(p.z for p in pts), 6),
        round(max(p.z for p in pts), 6),
    )


def _close(a, b, tol=1e-6):
    return a is not None and len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


def main():
    doc = App.newDocument("PlaneSize")
    body = doc.addObject("PartDesign::Body", "Body")
    extrude.make(body, _rect(doc, 0, 0, 100, 80, body), {"distance": 10.0})
    doc.recompute()
    extrude.make(body, _rect(doc, 60, 50, 80, 70, body), {"distance": 20.0})
    doc.recompute()
    post = body.Tip
    top = _face(post, lambda f: abs(f.CenterOfMass.z - 20) < 1e-6)
    front = _face(post, lambda f: abs(f.CenterOfMass.y - 50) < 1e-6 and f.CenterOfMass.z > 10)
    left = _face(post, lambda f: abs(f.CenterOfMass.x - 60) < 1e-6)
    right = _face(post, lambda f: abs(f.CenterOfMass.x - 80) < 1e-6)
    _print(None not in (top, front, left, right), "the post's faces %s" % [top, front, left, right])

    plane = construct.make(body, "OffsetPlane", [(post, top)], {"distance": 5.0})
    doc.recompute()
    got = _global_box(plane)
    _print(_close(got, (58, 82, 48, 72, 25, 25)), "top: over the post's top %s" % (got,))
    _print(plane_size.part_picks(plane) == [(post, top)], "top: built on the face")

    side = construct.make(body, "OffsetPlane", [(post, front)], {"distance": 3.0})
    doc.recompute()
    got = _global_box(side)
    _print(_close(got, (58, 82, 47, 47, 8, 22)), "side: over the post's front %s" % (got,))

    mid = construct.make(body, "Midplane", [(post, left), (post, right)])
    doc.recompute()
    got = _global_box(mid)
    _print(_close(got, (70, 70, 48, 72, 8, 22)), "mid: over both faces %s" % (got,))

    xy = sketch_ui.origin_planes(body)["XY_Plane"]
    origin = construct.make(body, "OffsetPlane", [(xy, "")], {"distance": 40.0})
    doc.recompute()
    _print(plane_size.part_picks(origin) == [], "origin: no face picks")
    _print(_global_box(origin) is None, "origin: no square of its own")
    _print(plane_size.fit(origin) is False, "origin: fit leaves it alone")
    _print(plane_size.fit(plane) is False, "top: fit without a window does nothing")
    App.closeDocument(doc.Name)
    print("plane size done %d" % _count[0], flush=True)
