# SPDX-License-Identifier: LGPL-2.1-or-later
"""Builds VR's drawn controllers (fission180/vr_controller.py) as real CAD in FreeCAD, and writes
what the VR module ships: fission180/vr_assets/controller_left.json and controller_right.json.

Luca (2026-12-12): "they aren't Quest controllers at all ... not the shitty stick in a ring" and
"it needs to be a good quality model, but also not so geometrically complex that it burns a hole
into my cpu". So: our own look-alike of a ringless Quest 3 "Touch Plus" style controller, modelled
here from public facts only (about 126 x 67 x 43 mm; a handle, a face with a thumbstick, two face
buttons, a small menu button and a thumb rest, an index trigger, a grip button on the side). No
3D model, texture or logo of anyone else's is used or copied.

Run it with FreeCAD's own command line program (no window; an absolute path: FreeCADCmd runs
a script file it is given as a module named after the file):

    .fission180-cache/freecad/squashfs-root/AppRun freecadcmd "$PWD/tools/fission180/make_vr_controller.py"

then look at it: tools/fission180/render_vr_controller.py (docs/fission180/vr-feedback/controller-*.png).

How it is made (millimetres; the right controller is built, the left one is its mirror image):
- the BODY is one smooth cubic B-spline surface over a control net of egg-shaped rings (stations
  along the handle, flaring into the head, every parameter running smoothly from one station to
  the next, so the surface has no ripples), its two ends rounded off into flat ends: the
  handle's end, and the face plate, tilted back; wells for the stick and the buttons are cut into
  the face (their rims filleted), a shallow pocket for the grip button into the handle;
- the TRIGGER is a loft through true ellipses along a curved blade under the head's nose, its tip
  half an ellipsoid;
- the GRIP BUTTON is the part of a slightly bigger copy of the body inside a rounded slot;
- the THUMBSTICK is a shaft and a dished, filleted cap; the BUTTONS are filleted, slightly domed
  discs; the THUMB REST a low filleted oval pad on the face.

Every part is tessellated on its own (0.2 mm deviation), with the exact surface normal at every
vertex (smooth shading), into the OpenXR GRIP space of its hand, in metres: the origin where the
palm sits around the handle, -Z up the handle (from the little finger to the thumb), +X to the
right, +Y to the back (the OpenXR specification's grip pose). With each part goes how it moves:
the trigger turns about its pivot, the stick tilts about its own, buttons slide in.

The data: JSON with the parts' arrays packed (little-endian; zlib; base64): vertices float32 x y z,
normals int16 x y z (divided by 32767), triangles uint16 or uint32 vertex numbers (counter-clockwise
seen from outside). Accent lines (the face's rim, the wells' rims, a belt round the head, the
handle's end: Neon Lights' neon edges) as float32 polylines. fission180/vr_controller_core.py
reads it (unit tested: Fission180Tests/unit/test_vr_controller.py).
"""

import base64
import json
import math
import os
import struct
import sys
import time
import zlib

import FreeCAD as App
import MeshPart
import Part

V = App.Vector
DEVIATION = 0.2  # mm: how far the triangles may be from the true surface
ANGULAR = 0.5  # radians: the most a triangle edge may turn on a curved face
MAX_EDGE = 5.0  # mm: longer triangle edges are split (smoother lighting; see refine)
BUDGET = 12000  # triangles per controller, all parts together
FORMAT = 1


def _out_dir():
    here = os.path.dirname(os.path.abspath(__file__))
    repo = os.path.dirname(os.path.dirname(here))
    return os.environ.get("FISSION180_VR_ASSETS_OUT") or os.path.join(
        repo, "src", "Mod", "Fission180", "fission180", "vr_assets")


_T0 = time.time()


def say(text):
    print("[Fission 180] make_vr_controller: %s (%.1f s)" % (text, time.time() - _T0), flush=True)


# -- design coordinates -------------------------------------------------------------------------
# The controller is designed with X to the right, Y forward (where the trigger is) and Z up the
# handle; the grip pose's origin at (0, 0, 0). GRIP turns that into OpenXR's grip space (Y back,
# Z down: half a turn about X).


def _sgn(x):
    return -1.0 if x < 0 else 1.0


def plane_axes(tilt_deg):
    """A section plane tilted back by tilt (its normal leans towards -Y): (forward, normal)."""
    t = math.radians(tilt_deg)
    return V(0, math.cos(t), math.sin(t)), V(0, -math.sin(t), math.cos(t))


RING = 16  # control points around a section


def egg_points(centre, a, front, back, n, tilt_deg, count=RING, delta=0.0):
    """Points around an egg-shaped section: half-width a (along X), half-depth front / back (along
    the tilted forward direction), squareness n (2: an ellipse). delta grows it all round."""
    fwd, _normal = plane_axes(tilt_deg)
    pts = []
    for i in range(count):
        th = 2.0 * math.pi * i / count
        c, s = math.cos(th), math.sin(th)
        x = (a + delta) * _sgn(c) * abs(c) ** (2.0 / n)
        # (front and back blended smoothly round the sides: a sudden change there shows as a
        # line in the shine along the handle)
        depth = (front + back) / 2.0 + (front - back) / 2.0 * s
        y = (depth + delta) * _sgn(s) * abs(s) ** (2.0 / n)
        pts.append(centre + V(1, 0, 0) * x + fwd * y)
    return pts


def net_solid(rings, what):
    """A closed solid from a control net: rings of control points (bottom to top, RING each) of a
    smooth cubic B-spline surface, closed around, its two ends planar (a ring's last two rows in
    one plane give a rounded edge that meets the flat end smoothly)."""
    nu, nv = len(rings[0]), len(rings)
    poles = [[rings[j][i] for j in range(nv)] for i in range(nu)]
    spans = nv - 3 + 1
    surface = Part.BSplineSurface()
    surface.buildFromPolesMultsKnots(poles, [1] * (nu + 1), [4] + [1] * (spans - 2) + [4], list(range(nu + 1)),
                                     [k / float(spans - 1) for k in range(spans)], True, False, 3, 3)
    side = surface.toShape()
    caps = [Part.Face(Part.Wire([e])) for e in side.Edges if e.isClosed()]
    skin = Part.Compound([side] + caps)
    skin.sewShape()
    solid = Part.Solid(skin.Shells[0])
    if solid.Volume < 0:
        solid.reverse()
    solid.fix(1e-7, 1e-7, 1e-7)
    if not solid.isValid():
        say("WARNING: %s is not a valid solid" % what)
    return solid


def catmull(values, t):
    """Catmull-Rom through values (at 0, 1, 2 ...), at t: a smooth curve through every value."""
    n = len(values)
    i = min(max(int(t), 0), n - 2)
    u = t - i
    p0, p1, p2, p3 = values[max(i - 1, 0)], values[i], values[i + 1], values[min(i + 2, n - 1)]
    return 0.5 * (2 * p1 + (p2 - p0) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u
                  + (3 * p1 - p0 - 3 * p2 + p3) * u ** 3)


def station_rings(stations, per_span, delta=0.0):
    """Rings between the stations (h, f, r, a, front, back, n, tilt), every parameter running
    smoothly from one station to the next (a fair control net: no ripples in the surface)."""
    columns = list(zip(*stations))
    rings = []
    for k in range((len(stations) - 1) * per_span + 1):
        h, f, r, a, front, back, n, tilt = (catmull(col, k / float(per_span)) for col in columns)
        rings.append(egg_points(V(r, f, h), a, front, back, n, tilt, delta=delta))
    return rings


def rounded_end(station, radius, outward, delta=0.0):
    """Rings that round an end off (a quarter circle of `radius` seen from the side), ending in
    a flat end square to the station's plane; outward +1: along the plane's normal (the top),
    -1: against it (the bottom)."""
    h, f, r, a, front, back, n, tilt = station
    _fwd, normal = plane_axes(tilt)
    centre = V(r, f, h)
    radius = radius + delta
    rings = []
    for deg in (22.0, 45.0, 68.0, 90.0):
        th = math.radians(deg)
        at = centre + normal * (outward * radius * math.sin(th))
        rings.append(egg_points(at, a, front, back, n, tilt, delta=delta - radius * (1.0 - math.cos(th))))
    rings.append(egg_points(centre + normal * (outward * radius), a, front, back, n, tilt, delta=delta - radius - 1.2))
    return rings


# The body's stations: (height up the handle, forward offset, sideways offset, half-width,
# front half-depth, back half-depth, squareness, tilt). The handle leans its end back a little;
# the head flares forward (the chin over the trigger, the nose) and ends in the face plate,
# tilted back. Below the first station the handle's end is rounded off (END_R), above the last
# one the face's rim (RIM_R).
BODY = [
    (-43.0, -4.5, 0.0, 15.0, 15.3, 16.6, 2.2, -10.0),
    (-31.0, -2.4, 0.0, 16.2, 16.8, 18.3, 2.2, -4.0),
    (-15.0, -0.9, 0.0, 17.0, 17.6, 19.2, 2.2, -1.0),
    (1.0, 0.2, 0.0, 17.4, 18.2, 19.6, 2.25, 1.0),
    (13.0, 1.0, -0.2, 17.9, 19.6, 19.9, 2.3, 3.0),
    (21.5, 3.0, -0.5, 19.8, 23.5, 20.3, 2.4, 6.0),
    (28.0, 7.5, -0.9, 23.0, 30.0, 21.4, 2.5, 12.0),
    (34.5, 10.6, -1.3, 25.4, 30.6, 22.2, 2.6, 21.0),
    (39.5, 12.6, -1.5, 26.3, 30.0, 22.5, 2.7, 29.0),
    (42.48, 13.69, -1.5, 26.6, 29.6, 22.6, 2.8, 33.0),
]
END_R = 8.0
RIM_R = 3.8
PLATE_TILT = BODY[-1][7]

# The face (right controller; s to the right, t forward along the face, mm from the face's middle)
STICK_AT = (-7.0, 7.5)
STICK_CAP_R, STICK_WELL_R = 8.6, 11.0
BUTTON_R, BUTTON_WELL_R = 5.3, 5.9
PRIMARY_AT = (9.4, -3.0)  # A (X on the left controller)
SECONDARY_AT = (13.2, 10.2)  # B (Y)
SMALL_R, SMALL_WELL_R = 3.2, 3.8
SMALL_AT = (-5.0, -10.0)  # ≡ on the left controller, the system button on the right
THUMBREST_AT = (12.6, -11.6)
THUMBREST_SIZE = (5.2, 3.0)  # half-length (along the face's outer back edge), half-width


def plate_frame():
    """The face plate: (middle point, right s, forward t, normal n), design coordinates."""
    h, f, r = BODY[-1][0], BODY[-1][1], BODY[-1][2]
    fwd, normal = plane_axes(PLATE_TILT)
    return V(r, f, h) + normal * RIM_R, V(1, 0, 0), fwd, normal


def on_plate(st, lift=0.0):
    o, s, t, n = plate_frame()
    return o + s * st[0] + t * st[1] + n * lift


def body_rings(delta=0.0):
    """The body's control net: the handle's rounded end, the stations, the face's rounded rim."""
    bottom = rounded_end(BODY[0], END_R, -1, delta)
    bottom.reverse()
    return bottom + station_rings(BODY, 1, delta) + rounded_end(BODY[-1], RIM_R, 1, delta)


def body_solid(delta=0.0):
    return net_solid(body_rings(delta), "the body")


def _face_where(shape, point, normal, tol=1.0):
    """The planar face of shape through point with this normal."""
    for face in shape.Faces:
        try:
            if face.Surface.TypeId != "Part::GeomPlane":
                continue
            n = face.normalAt(0, 0)
            if abs(n.dot(normal)) > 0.999 and abs((face.CenterOfMass - point).dot(normal)) < tol:
                return face
        except Exception:
            continue
    return None


def _fillet(shape, radius, edges, what):
    try:
        out = shape.makeFillet(radius, edges)
        if out.isValid():
            return out
        say("the fillet of %s is not valid: kept sharp" % what)
    except Exception as exc:
        say("the fillet of %s failed (%s): kept sharp" % (what, exc))
    return shape


def _circle_edges(shape, centre, tol=1e-4):
    return [e for e in shape.Edges if e.Curve.TypeId == "Part::GeomCircle" and (e.Curve.Center - centre).Length < tol]


def well(at, radius, depth):
    _o, _s, _t, n = plate_frame()
    return Part.makeCylinder(radius, depth + 12.0, on_plate(at, -depth), n)


def slot_prism(centre, along, out, half_length, radius, depth):
    """A rounded slot (two half circles and two straight sides) in the plane through centre
    square to `out`, its long side along `along`, pushed `depth` along out."""
    along = V(along).normalize()
    out = V(out).normalize()
    side = out.cross(along).normalize()
    a0 = centre - along * half_length
    a1 = centre + along * half_length
    p1, p2 = a0 + side * radius, a1 + side * radius
    p3, p4 = a1 - side * radius, a0 - side * radius
    arc1 = Part.Arc(p2, a1 + along * radius, p3)
    arc2 = Part.Arc(p4, a0 - along * radius, p1)
    wire = Part.Wire([Part.LineSegment(p1, p2).toShape(), arc1.toShape(), Part.LineSegment(p3, p4).toShape(),
                      arc2.toShape()])
    return Part.Face(wire).extrude(out * depth)


# -- the parts ----------------------------------------------------------------------------------
GRIP_DIR = V(-0.72, 0.69, 0.0)  # the grip button faces the middle finger: front, inner side
GRIP_SPAN = (-10.0, 11.0)  # along the handle
GRIP_HALF_WIDTH = 7.4
GRIP_PROUD, GRIP_POCKET = 1.1, 1.5
WELLS = ((STICK_AT, STICK_WELL_R, 2.6), (PRIMARY_AT, BUTTON_WELL_R, 2.2), (SECONDARY_AT, BUTTON_WELL_R, 2.2),
         (SMALL_AT, SMALL_WELL_R, 1.6))


def _grip_prism(extra):
    centre = V(0, 0, (GRIP_SPAN[0] + GRIP_SPAN[1]) / 2.0)
    return slot_prism(centre - GRIP_DIR * 4.0, V(0, 0, 1), GRIP_DIR, (GRIP_SPAN[1] - GRIP_SPAN[0]) / 2.0,
                      GRIP_HALF_WIDTH + extra, 40.0)


def make_body():
    body = body_solid()
    say("body: the shell")
    o, _s, _t, n = plate_frame()
    for at, radius, depth in WELLS:
        body = body.cut(well(at, radius, depth))
    top = _face_where(body, o, n, tol=1.0)
    if top is not None:  # (the wells' rims, softened)
        rims = [e for w in top.Wires if not w.isSame(top.OuterWire) for e in w.Edges]
        if rims:
            body = _fillet(body, 0.45, rims, "the wells' rims")
    say("body: the wells")
    pocket = _grip_prism(0.45).common(body_solid(0.6)).cut(body_solid(-GRIP_POCKET))
    body = body.cut(pocket)
    say("body: the grip button's pocket")
    return body.removeSplitter()


def make_grip_button():
    button = _grip_prism(0.0).common(body_solid(GRIP_PROUD)).cut(body_solid(-GRIP_POCKET + 0.3))
    outer = [e for e in button.Edges if e.Length > 4.0]
    return _fillet(button, 0.6, outer, "the grip button").removeSplitter()


# The trigger: rounded sections along its middle line (forward, up) from its pivot under the
# head to its tip, with their half-width / half-thickness.
TRIGGER_LINE = [(27.5, 31.0), (29.5, 25.0), (30.6, 19.0), (30.8, 13.0), (31.6, 7.5), (33.6, 3.2)]
TRIGGER_X = -0.8
TRIGGER_W = (9.8, 9.7, 9.4, 9.0, 8.4, 7.6)
TRIGGER_T = (4.6, 4.3, 4.0, 3.6, 3.2, 2.8)
TRIGGER_PROFILES = (0, 2, 5)  # the ellipses the sweep goes through (more would make it wavy)
TRIGGER_PULL = 15.0  # degrees at a full pull


def make_trigger():
    """True ellipses swept along the blade's curved middle line (kept upright: no twist; a few
    profiles only, so the surface stays smooth), its tip rounded off; its root end sits inside
    the head."""
    pts = [V(TRIGGER_X, f, u) for f, u in TRIGGER_LINE]
    spine = Part.BSplineCurve()
    spine.interpolate(pts)
    sweep = Part.BRepOffsetAPI.MakePipeShell(Part.Wire([spine.toShape()]))
    sweep.setBiNormalMode(V(1, 0, 0))
    for i in TRIGGER_PROFILES:
        tangent = spine.tangent(spine.parameter(pts[i]))[0]
        tangent.normalize()
        thick = tangent.cross(V(1, 0, 0))
        thick.normalize()
        ellipse = Part.Ellipse(pts[i] + V(1, 0, 0) * TRIGGER_W[i], pts[i] + thick * TRIGGER_T[i], pts[i])
        sweep.add(Part.Wire([ellipse.toShape()]), False, False)
    sweep.build()
    sweep.makeSolid()
    trigger = sweep.shape()
    # the tip: half an ellipsoid on the last ellipse (its rim is that ellipse: a smooth join)
    tangent = spine.tangent(spine.LastParameter)[0]
    tangent.normalize()
    thick = tangent.cross(V(1, 0, 0))
    thick.normalize()
    side = thick.cross(tangent)
    cap = Part.makeSphere(1.0, V(0, 0, 0), V(0, 0, 1), 0, 90, 360)
    scale = App.Matrix()
    scale.scale(TRIGGER_W[-1], TRIGGER_T[-1], TRIGGER_T[-1] * 1.1)
    cap = cap.transformGeometry(scale)
    place = App.Matrix(side.x, thick.x, tangent.x, pts[-1].x,
                       side.y, thick.y, tangent.y, pts[-1].y,
                       side.z, thick.z, tangent.z, pts[-1].z,
                       0, 0, 0, 1)
    cap = cap.transformGeometry(place)
    try:
        joined = trigger.fuse(cap).removeSplitter()
        if joined.isValid() and joined.Volume > trigger.Volume:
            trigger = joined
        else:
            say("the trigger's rounded tip did not join: kept flat")
    except Exception as exc:
        say("the trigger's rounded tip: %s (kept flat)" % exc)
    return trigger


def make_stick():
    _o, _s, _t, n = plate_frame()
    base = on_plate(STICK_AT, -2.6)
    shaft = Part.makeCylinder(3.0, 2.6 + 4.0, base, n)
    cap_base = on_plate(STICK_AT, 3.3)
    cap_top = cap_base + n * 4.2
    cap = Part.makeCylinder(STICK_CAP_R, 4.2, cap_base, n)
    cap = _fillet(cap, 1.6, _circle_edges(cap, cap_top), "the stick's cap")
    cap = _fillet(cap, 1.1, _circle_edges(cap, cap_base), "the cap's underside")
    dish = Part.makeSphere(30.0, cap_top + n * (30.0 - 0.9))  # (a thumb rests in it)
    cap = cap.cut(dish)
    return shaft.fuse(cap).removeSplitter()


def make_button(at, radius, height, well_depth):
    _o, _s, _t, n = plate_frame()
    base = on_plate(at, -well_depth + 0.4)
    top = on_plate(at, height)
    button = Part.makeCylinder(radius, (top - base).Length, base, n)
    button = _fillet(button, min(1.2, radius * 0.36), _circle_edges(button, top), "a button")
    dome = Part.makeSphere(radius * 6.0, top + n * (radius * 6.0 - 0.35))
    return button.cut(dome)


def make_thumbrest():
    _o, s, t, n = plate_frame()
    centre = on_plate(THUMBREST_AT, -0.6)
    a, b = THUMBREST_SIZE
    turn = math.radians(-35.0)  # (along the face's outer back edge)
    major = s * math.cos(turn) + t * math.sin(turn)
    minor = n.cross(major)
    pts = []
    for k in range(RING):
        th = 2.0 * math.pi * k / RING
        pts.append(centre + major * (a * math.cos(th)) + minor * (b * math.sin(th)))
    curve = Part.BSplineCurve()
    curve.interpolate(pts, PeriodicFlag=True)
    pad = Part.Face(Part.Wire([curve.toShape()])).extrude(n * 1.45)
    top = [e for e in pad.Edges if e.isClosed() and abs((e.CenterOfMass - centre).dot(n) - 1.45) < 1e-3]
    return _fillet(pad, 0.65, top, "the thumb rest")


# -- tessellation -------------------------------------------------------------------------------
GRIP = App.Placement(V(0, 0, 0), App.Rotation(V(1, 0, 0), 180))  # design -> OpenXR grip space


def to_grip(v):
    return GRIP.multVec(V(v))


def _key(p):
    return (round(p.x, 3), round(p.y, 3), round(p.z, 3))


def tessellate(shape, angular=ANGULAR):
    """(points, normals, triangles) of every face on its own, the normals from the exact surface
    (so the shading is smooth across a face and sharp only where the shape has an edge)."""
    MeshPart.meshFromShape(Shape=shape, LinearDeflection=DEVIATION, AngularDeflection=angular, Relative=False)
    points, normals, tris = [], [], []
    for face in shape.Faces:
        try:
            fp, ft = face.tessellate(10.0)  # (the triangulation just made: reused as it is)
        except Exception as exc:
            say("a face could not be tessellated: %s" % exc)
            continue
        if not ft:
            continue
        exact = {}
        try:
            for u, v in face.getUVNodes():
                exact[_key(face.valueAt(u, v))] = face.normalAt(u, v)
        except Exception as exc:
            say("a face's normals: %s (from its triangles instead)" % exc)
        fn = [exact.get(_key(p)) for p in fp]
        # where the surface gave none: the triangles' own normals around the vertex
        missing = [i for i, nv in enumerate(fn) if nv is None or nv.Length < 1e-9]
        if missing:
            acc = [V(0, 0, 0) for _ in fp]
            for a, b, c in ft:
                tn = (fp[b] - fp[a]).cross(fp[c] - fp[a])
                for i in (a, b, c):
                    acc[i] = acc[i] + tn
            for i in missing:
                fn[i] = acc[i] if acc[i].Length > 1e-12 else V(0, 0, 1)
        base = len(points)
        flipped = 0
        for a, b, c in ft:
            # the triangle's own normal: its winding must agree with the surface's
            tn = (fp[b] - fp[a]).cross(fp[c] - fp[a])
            ref = fn[a] + fn[b] + fn[c]
            if tn.Length > 1e-12 and tn.dot(ref) < 0:
                b, c = c, b
                flipped += 1
            tris.append((base + a, base + b, base + c))
        for i, p in enumerate(fp):
            points.append(V(p))
            normals.append(V(fn[i]).normalize())
    return points, normals, tris


def refine(points, normals, tris, max_edge=MAX_EDGE):
    """Triangles with an edge longer than max_edge split at that edge's middle, the new vertex's
    normal between its two ends' (the shape stays exactly as it was). Coin lights each vertex
    and blends between them: across a long, thin triangle that shows as streaks in the shine;
    more vertices there light it more like the real surface. An edge is split once for every
    triangle that has it (no cracks; between two faces both split it at the same point)."""
    points, normals = list(points), list(normals)
    for _ in range(8):
        long_edges = set()
        for a, b, c in tris:
            for i, j in ((a, b), (b, c), (c, a)):
                if (points[i] - points[j]).Length > max_edge:
                    long_edges.add((min(i, j), max(i, j)))
        if not long_edges:
            break
        middles = {}

        def middle(i, j):
            key = (min(i, j), max(i, j))
            if key not in middles:
                points.append((points[i] + points[j]) * 0.5)
                n = normals[i] + normals[j]
                normals.append(n.normalize() if n.Length > 1e-9 else V(normals[i]))
                middles[key] = len(points) - 1
            return middles[key]

        out = []
        for tri in tris:
            corners = list(tri)
            flags = [(min(corners[k], corners[(k + 1) % 3]), max(corners[k], corners[(k + 1) % 3])) in long_edges
                     for k in range(3)]
            count = sum(flags)
            if count == 0:
                out.append(tuple(corners))
                continue
            # turned round so the split edges come first: a-b (and b-c)
            for _turn in range(3):
                if (count == 1 and flags == [True, False, False]) or (count == 2 and flags == [True, True, False]) \
                        or count == 3:
                    break
                corners = corners[1:] + corners[:1]
                flags = flags[1:] + flags[:1]
            a, b, c = corners
            if count == 1:
                m = middle(a, b)
                out += [(a, m, c), (m, b, c)]
            elif count == 2:
                mab, mbc = middle(a, b), middle(b, c)
                out += [(mab, b, mbc), (a, mab, mbc), (a, mbc, c)]
            else:
                mab, mbc, mca = middle(a, b), middle(b, c), middle(c, a)
                out += [(a, mab, mca), (mab, b, mbc), (mca, mbc, c), (mab, mbc, mca)]
        tris = out
    return points, normals, tris


def polyline(wire, lift_dir=None, lift=0.12):
    """A wire (its edges in order) as points, lifted a little off the surface."""
    pts = wire.discretize(Deflection=0.08)
    if lift_dir is not None:
        pts = [p + lift_dir * lift for p in pts]
    return pts


# -- packing ------------------------------------------------------------------------------------
def _pack(fmt, values):
    raw = struct.pack("<%d%s" % (len(values), fmt), *values)
    return base64.b64encode(zlib.compress(raw, 9)).decode("ascii")


def _metres(points):
    out = []
    for p in points:
        g = to_grip(p)
        out.extend((round(g.x / 1000.0, 7), round(g.y / 1000.0, 7), round(g.z / 1000.0, 7)))
    return out


def _dirs(vectors):
    out = []
    for v in vectors:
        g = GRIP.Rotation.multVec(V(v))
        out.extend((g.x, g.y, g.z))
    return out


def mirror_values(flat):
    """x -> -x on a flat x, y, z list."""
    out = list(flat)
    for i in range(0, len(out), 3):
        out[i] = -out[i]
    return out


def part_record(name, shape, motion, mirror=False):
    fine = motion.get("fine")
    points, normals, tris = tessellate(shape, fine[0]) if fine else tessellate(shape)
    if fine:  # (a narrow rounded edge: long thin triangles along it light up in a zigzag)
        points, normals, tris = refine(points, normals, tris, fine[1])
    verts = _metres(points)
    norms = _dirs(normals)
    if mirror:
        verts = mirror_values(verts)
        norms = mirror_values(norms)
        tris = [(a, c, b) for a, b, c in tris]  # a mirror image turns the winding round
    flat = [i for t in tris for i in t]
    big = len(points) > 65535
    rec = {
        "name": name,
        "vertex_count": len(points),
        "triangle_count": len(tris),
        "vertices": _pack("f", verts),
        "normals": _pack("h", [max(-32767, min(32767, int(round(c * 32767.0)))) for c in norms]),
        "triangles": _pack("I" if big else "H", flat),
        "index_type": "uint32" if big else "uint16",
    }
    rec.update(motion_record(motion, mirror))
    return rec


def _p(v, mirror):
    g = to_grip(v)
    x = -g.x if mirror else g.x
    return [round(x / 1000.0, 7), round(g.y / 1000.0, 7), round(g.z / 1000.0, 7)]


def _d(v, mirror):
    g = GRIP.Rotation.multVec(V(v).normalize())
    return [round(-g.x if mirror else g.x, 6), round(g.y, 6), round(g.z, 6)]


def motion_record(motion, mirror):
    kind = motion["kind"]
    out = {"motion": kind, "input": motion.get("input"), "touch": motion.get("touch")}
    if "top" in motion:  # (where the letter goes: the button's top, which way is up on it)
        out["top"] = _p(motion["top"], mirror)
        out["up"] = _d(motion["up"], mirror)
    if kind == "turn":
        out["pivot"] = _p(motion["pivot"], mirror)
        axis = _d(motion["axis"], mirror)
        angle = motion["angle"]
        if mirror:  # a mirrored turn about a mirrored axis turns the other way round
            axis = [-c for c in axis]
        out["axis"] = axis
        out["angle"] = round(math.radians(angle), 6)
    elif kind == "slide":
        out["direction"] = _d(motion["direction"], mirror)
        out["travel"] = round(motion["travel"] / 1000.0, 6)
    elif kind == "tilt":
        out["pivot"] = _p(motion["pivot"], mirror)
        # x: the face's own "right" seen from above, always towards the hand's +X; y forward on
        # the face; z: out of the face
        x = _d(motion["x"], mirror)
        if mirror:
            x = [-c for c in x]
        out["x"] = x
        out["y"] = _d(motion["y"], mirror)
        out["z"] = _d(motion["z"], mirror)
        out["angle"] = round(math.radians(motion["angle"]), 6)
        out["travel"] = round(motion["travel"] / 1000.0, 6)
    return out


def lines_record(name, polylines, mirror=False):
    out = []
    for pts in polylines:
        flat = _metres(pts)
        if mirror:
            flat = mirror_values(flat)
        out.append(_pack("f", flat))
    return {"name": name, "polylines": out}


# -- the controller -----------------------------------------------------------------------------
def build():
    """The right controller's parts: [(name, shape, motion)] and its accent lines."""
    o, s, t, n = plate_frame()
    body = make_body()
    parts = [("body", body, {"kind": "fixed"})]
    trigger = make_trigger()
    pivot = V(TRIGGER_X, TRIGGER_LINE[0][0], TRIGGER_LINE[0][1])
    # pulled: the blade swings back towards the handle (a turn about -X in design coordinates)
    parts.append(("trigger", trigger, {"kind": "turn", "pivot": pivot, "axis": V(-1, 0, 0), "angle": TRIGGER_PULL,
                                       "input": "trigger", "touch": "trigger", "fine": (0.2, 6.0)}))
    parts.append(("grip", make_grip_button(), {"kind": "slide", "direction": GRIP_DIR * -1, "travel": 1.0,
                                               "input": "squeeze"}))
    parts.append(("stick", make_stick(), {"kind": "tilt", "pivot": on_plate(STICK_AT, -7.0), "x": s, "y": t, "z": n,
                                          "angle": 18.0, "travel": 1.0, "input": "stick", "touch": "stick"}))
    parts.append(("primary", make_button(PRIMARY_AT, BUTTON_R, 1.7, 2.2),
                  {"kind": "slide", "direction": n * -1, "travel": 1.2, "input": "primary", "touch": "primary",
                   "top": on_plate(PRIMARY_AT, 1.7 + 0.05), "up": t}))
    parts.append(("secondary", make_button(SECONDARY_AT, BUTTON_R, 1.7, 2.2),
                  {"kind": "slide", "direction": n * -1, "travel": 1.2, "input": "secondary", "touch": "secondary",
                   "top": on_plate(SECONDARY_AT, 1.7 + 0.05), "up": t}))
    parts.append(("small", make_button(SMALL_AT, SMALL_R, 1.0, 1.6),
                  {"kind": "slide", "direction": n * -1, "travel": 0.8}))
    parts.append(("thumbrest", make_thumbrest(), {"kind": "fixed", "touch": "thumbrest"}))
    # accent lines: the face's rim, the wells' rims, the handle's end
    lines = []
    top = _face_where(body, o, n, tol=1.0)
    if top is not None:
        lines.append(("rim", [polyline(top.OuterWire, n)]))
        lines.append(("wells", [polyline(w, n) for w in top.Wires if not w.isSame(top.OuterWire)]))
    else:
        say("WARNING: the face plate was not found (no accent lines on it)")
    # a belt round the head's widest part (Neon Lights: a neon ring, where the real one has its
    # tracking lights)
    h, f, r, _a, _fr, _bk, _n, tilt = BODY[7]
    _fwd, belt_n = plane_axes(tilt)
    centre = V(r, f, h)
    plane = Part.Face(Part.Wire([Part.makeCircle(150.0, centre, belt_n)]))
    edges = body.section(plane).Edges
    try:
        pts = Part.Wire(Part.__sortEdges__(edges)).discretize(Deflection=0.08) if edges else []
    except Exception as exc:
        say("the belt line: %s" % exc)
        pts = []
    if pts:  # (lifted off the surface: outwards in its plane)
        lines.append(("belt", [[p + (p - centre - belt_n * (p - centre).dot(belt_n)).normalize() * 0.12
                                for p in pts]]))
    h, f, r = BODY[0][0], BODY[0][1], BODY[0][2]
    _fwd, end_n = plane_axes(BODY[0][7])
    end = _face_where(body, V(r, f, h) - end_n * END_R, end_n, tol=1.0)
    if end is not None:
        lines.append(("end", [polyline(end.OuterWire, end_n * -1)]))
    return parts, lines


def write(side, parts, lines, out_dir):
    mirror = side == "left"
    names = {"small": "menu" if side == "left" else "system"}
    labels = {"primary": "X" if mirror else "A", "secondary": "Y" if mirror else "B"}
    records = []
    for name, shape, motion in parts:
        motion = dict(motion)
        if name == "small" and side == "left":
            motion["input"] = "menu"
        rec = part_record(names.get(name, name), shape, motion, mirror)
        if name in labels:
            rec["label"] = labels[name]
        records.append(rec)
    total = sum(r["triangle_count"] for r in records)
    data = {
        "format": FORMAT,
        "side": side,
        "what": "Fission 180's own Quest-style VR controller (tools/fission180/make_vr_controller.py)",
        "space": "OpenXR grip space of the %s hand, metres: +X right, +Y back, -Z up the handle" % side,
        "deviation_mm": DEVIATION,
        "triangle_count": total,
        "parts": records,
        "lines": [lines_record(name, polys, mirror) for name, polys in lines],
    }
    path = os.path.join(out_dir, "controller_%s.json" % side)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1)
        handle.write("\n")
    say("%s: %d triangles (%s) -> %s" % (side, total, ", ".join("%s %d" % (r["name"], r["triangle_count"])
                                                                  for r in records), path))
    return total


def main():
    out_dir = _out_dir()
    os.makedirs(out_dir, exist_ok=True)
    parts, lines = build()
    for name, shape, _motion in parts:
        if not shape.isValid() or shape.Volume <= 0:
            say("WARNING: %s is not a valid solid (volume %.1f)" % (name, shape.Volume))
    if os.environ.get("FISSION180_VR_STEP"):  # (to look at it in Fission 180 itself)
        Part.makeCompound([shape for _n, shape, _m in parts]).exportStep(os.environ["FISSION180_VR_STEP"])
    worst = 0
    for side in ("right", "left"):
        worst = max(worst, write(side, parts, lines, out_dir))
    if worst > BUDGET:
        say("FAILED: %d triangles is over the budget of %d" % (worst, BUDGET))
        sys.exit(1)
    say("done")


# (FreeCADCmd runs a script file as a module named after the file, not as "__main__")
if __name__ in ("__main__", "make_vr_controller"):
    main()
