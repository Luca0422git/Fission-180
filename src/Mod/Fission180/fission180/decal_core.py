# SPDX-License-Identifier: LGPL-2.1-or-later
"""Decal maths without FreeCAD or Qt (unit tested in Fission180Tests/unit/test_misc_cores.py).

A decal is a picture laid on a face. Its frame sits on the face: an origin, the face's outward
normal, an X direction along the face. Points of the face get picture coordinates (u, v) in
0..1 from where they are in that frame: straight onto the plane for a flat face, unrolled
around the axis for a cylinder (the picture wraps without stretching), straight onto the
frame's plane for other curved faces. The face's triangles are cut at the picture's edges so
only the part the picture covers is drawn.
"""

import math
from .i18n import tr

MAX_TEXTURE = 1024  # the picture is drawn at most this many pixels wide (big photos stay quick)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _norm(a):
    length = math.sqrt(_dot(a, a))
    if length < 1e-15:
        return (0.0, 0.0, 0.0)
    return (a[0] / length, a[1] / length, a[2] / length)


def frame_axes(normal, hint=(1.0, 0.0, 0.0)):
    """(x, y, z) of a frame whose z is `normal`: x is `hint` laid onto the plane (the design's
    X, else its Y when the plane faces X), y = z x x. A picture on a wall reads upright."""
    z = _norm(normal)
    x = _sub(hint, _mul(z, _dot(hint, z)))
    if math.sqrt(_dot(x, x)) < 1e-6:
        alt = (0.0, 1.0, 0.0) if abs(z[1]) < 0.9 else (0.0, 0.0, 1.0)
        x = _sub(alt, _mul(z, _dot(alt, z)))
    x = _norm(x)
    y = _cross(z, x)
    return x, y, z


def upright_hint(normal, up=(0.0, 0.0, 1.0), right=(1.0, 0.0, 0.0)):
    """The X direction a picture gets on a face: for a wall (normal level), along the wall so
    that the picture's up is the design's up (Z); else the design's X. `up` / `right`: the
    design's Z / X in the coordinates `normal` is given in (a turned body's own)."""
    z = _norm(normal)
    up = _norm(up)
    if abs(_dot(z, up)) < 0.7:  # a wall: x horizontal along it, y up
        return _norm(_cross(up, z))
    return _norm(right)


def placed(u, v, options):
    """Picture coordinates from the frame coordinates (u, v in mm, before the decal's own
    move / turn / scale / flips): the decal's centre is (XDistance, YDistance), turned by
    ZAngle, its size BaseWidth x BaseHeight times ScaleX / ScaleY."""
    du = u - options.get("dx", 0.0)
    dv = v - options.get("dy", 0.0)
    angle = math.radians(options.get("angle", 0.0))
    c, s = math.cos(angle), math.sin(angle)
    lx = c * du + s * dv
    ly = -s * du + c * dv
    width = max(1e-9, options["width"] * options.get("scale_x", 1.0))
    height = max(1e-9, options["height"] * options.get("scale_y", 1.0))
    pu = 0.5 + lx / width
    pv = 0.5 + ly / height
    if options.get("flip_h"):
        pu = 1.0 - pu
    if options.get("flip_v"):
        pv = 1.0 - pv
    return pu, pv


def flat_coords(point, origin, x, y):
    """(u, v) mm of a point in a plane frame."""
    d = _sub(point, origin)
    return _dot(d, x), _dot(d, y)


def cylinder_coords(point, origin, axis_point, axis, radius):
    """(u, v) mm of a point of a cylinder unrolled about its axis: u = the arc from the
    frame's origin (positive turning right-handed about the axis), v = along the axis."""
    axis = _norm(axis)
    rel_o = _sub(origin, axis_point)
    rel_p = _sub(point, axis_point)
    radial_o = _norm(_sub(rel_o, _mul(axis, _dot(rel_o, axis))))
    radial_p = _norm(_sub(rel_p, _mul(axis, _dot(rel_p, axis))))
    tangent = _cross(axis, radial_o)
    angle = math.atan2(_dot(radial_p, tangent), _dot(radial_p, radial_o))
    return radius * angle, _dot(rel_p, axis) - _dot(rel_o, axis)


def clip(polygon, lo=0.0, hi=1.0):
    """Sutherland-Hodgman: the part of a convex polygon inside lo <= u, v <= hi. A vertex is
    a tuple whose first two entries are (u, v); every entry is interpolated."""

    def cut(poly, inside, cross):
        out = []
        for i, current in enumerate(poly):
            previous = poly[i - 1]
            if inside(current):
                if not inside(previous):
                    out.append(cross(previous, current))
                out.append(current)
            elif inside(previous):
                out.append(cross(previous, current))
        return out

    def crossing(index, limit):
        def at(a, b):
            t = (limit - a[index]) / (b[index] - a[index])
            return tuple(p + (q - p) * t for p, q in zip(a, b))

        return at

    poly = list(polygon)
    for index, limit, keep in ((0, lo, 1), (0, hi, -1), (1, lo, 1), (1, hi, -1)):
        if not poly:
            break
        poly = cut(
            poly,
            (lambda k, i, lim: (lambda p: (p[i] - lim) * k >= -1e-12))(keep, index, limit),
            crossing(index, limit),
        )
    return poly


def fan(polygon):
    """Triangles [(a, b, c)] of a convex polygon (indices into it)."""
    return [(0, i, i + 1) for i in range(1, len(polygon) - 1)]


def _beside(uvs):
    """The picture lies wholly beside these corners."""
    return (
        all(u < 0 for u, v in uvs)
        or all(u > 1 for u, v in uvs)
        or all(v < 0 for u, v in uvs)
        or all(v > 1 for u, v in uvs)
    )


def round_uvs(corners, coords_of, around, options):
    """The picture coordinates of a triangle on a cylinder: a list of them, one for each way
    round the axis the picture may reach it. coords_of(point) -> (u, v) mm on the unrolled
    cylinder, u in half a turn either side of the decal's frame; around: the circumference.

    The unrolled cylinder is cut opposite the frame. A triangle across that cut has corners at
    both ends of it: taken as they are, the whole picture was squeezed into that one triangle
    (a thin stripe of it on the far side), and a decal moved round past the cut lost what was
    beyond it."""
    raw = [coords_of(p) for p in corners]
    us = [u for u, _v in raw]
    if max(us) - min(us) > 0.5 * around:
        us = [u + around if u < 0 else u for u in us]
    nearest = round((options.get("dx", 0.0) - sum(us) / len(us)) / around)
    wide = options["width"] * options.get("scale_x", 1.0) > around * (1 + 1e-9)
    # (a picture longer than the way round is drawn once round, not over itself)
    turns = (nearest,) if wide else (nearest - 1, nearest, nearest + 1)
    return [[placed(u + k * around, v, options) for u, (_u, v) in zip(us, raw)] for k in turns]


def cover(points, triangles, uv_of, normal_of=None, uvs_of=None, faces_picture=None):
    """The decal's mesh: (vertices [(x, y, z)], uv [(u, v)], normals [(x, y, z)], triangles
    [(a, b, c)]) of the face triangles cut to the picture. uv_of(point) -> (u, v);
    normal_of(point) -> outward normal (None: the triangle's own). uvs_of(corners) -> a list
    of the corners' (u, v)s, instead of uv_of (round_uvs). faces_picture(corners, normals):
    False for a triangle that looks away from the picture (it is laid on what faces it, not
    on the far side of the part as well)."""
    out_points, out_uv, out_normals, out_tris = [], [], [], []
    for tri in triangles:
        corners = [points[i] for i in tri]
        every = uvs_of(corners) if uvs_of is not None else [[uv_of(p) for p in corners]]
        every = [uvs for uvs in every if not _beside(uvs)]
        if not every:
            continue
        if normal_of is not None:
            normals = [normal_of(p) for p in corners]
        else:
            n = _norm(_cross(_sub(corners[1], corners[0]), _sub(corners[2], corners[0])))
            normals = [n, n, n]
        if faces_picture is not None and not faces_picture(corners, normals):
            continue
        for uvs in every:
            _cut_to_picture(uvs, corners, normals, out_points, out_uv, out_normals, out_tris)
    return out_points, out_uv, out_normals, out_tris


def _cut_to_picture(uvs, corners, normals, out_points, out_uv, out_normals, out_tris):
    """Add the part of one triangle the picture covers to cover()'s lists."""
    poly = [uv + p + n for uv, p, n in zip(uvs, corners, normals)]
    cut = clip(poly)
    if len(cut) < 3:
        return
    base = len(out_points)
    for vertex in cut:
        out_uv.append((vertex[0], vertex[1]))
        out_points.append((vertex[2], vertex[3], vertex[4]))
        out_normals.append(_norm((vertex[5], vertex[6], vertex[7])))
    for a, b, c in fan(cut):
        out_tris.append((base + a, base + b, base + c))


TURNED_AWAY = 0.02  # the least a triangle must look the picture's way (cosine)


def looks_along(normals, direction):
    """The corners' normals together look along `direction` (at least a little)."""
    total = _norm(_add(_add(normals[0], normals[1]), normals[2]))
    return _dot(total, direction) > TURNED_AWAY


def lifted(points, normals, distance):
    """The points moved `distance` along their normals (the picture just above the face)."""
    return [_add(p, _mul(n, distance)) for p, n in zip(points, normals)]


def default_size(pixels, face_size):
    """(width, height) mm at scale 1 for a picture of (w, h) pixels on a face whose smaller
    side is `face_size` mm: the longer side of the picture is 80 % of it (it fits on the
    face), the picture keeps its proportions; 50 mm when the face size is unknown."""
    w, h = pixels
    if w <= 0 or h <= 0:
        raise ValueError(tr("The image has no size."))
    longest = 0.8 * face_size if face_size and face_size > 0 else 50.0
    if w >= h:
        return longest, longest * h / float(w)
    return longest * w / float(h), longest


def texture_size(pixels, limit=MAX_TEXTURE):
    """The size the picture is drawn at: at most `limit` pixels on its longer side."""
    w, h = pixels
    longest = max(w, h)
    if longest <= limit:
        return w, h
    k = limit / float(longest)
    return max(1, int(round(w * k))), max(1, int(round(h * k)))


def area(points, triangles):
    """Total area of triangles (mm^2)."""
    total = 0.0
    for a, b, c in triangles:
        cr = _cross(_sub(points[b], points[a]), _sub(points[c], points[a]))
        total += 0.5 * math.sqrt(_dot(cr, cr))
    return total


def in_triangle(p, corners, reach):
    """Is the point on the triangle, at most `reach` mm off its plane (and off its sides)?"""
    a, b, c = [(q[0], q[1], q[2]) for q in corners]
    normal = _cross(_sub(b, a), _sub(c, a))
    size = math.sqrt(_dot(normal, normal))
    if size < 1e-12 or abs(_dot(_sub(p, a), normal)) > reach * size:
        return False
    for one, two in ((a, b), (b, c), (c, a)):
        side = _sub(two, one)
        length = math.sqrt(_dot(side, side))
        if _dot(_cross(side, _sub(p, one)), normal) < -reach * length * size:
            return False
    return True
