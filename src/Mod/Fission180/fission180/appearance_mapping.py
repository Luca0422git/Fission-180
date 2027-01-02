# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a textured look's pattern lands on a body: Fusion's Texture Map Controls as plain
arithmetic. Pure Python (no FreeCAD, no Qt), unit tested (test_appearance_mapping.py).

Points and directions are (x, y, z) tuples in the body's own coordinates, lengths in mm. A
texture coordinate (u, v) counts repeats of the pattern: 1.0 is one whole repeat.

Projections (Fusion's list; "3D Texture" is not offered as a choice: wood is solid already):
  automatic    a wood grain is a solid block of wood the body is cut from (solid_axes): every
               face, flat, round or free-form, shows the grain of the same block, so faces
               meet without a seam. Any other pattern: a flat face is mapped flat on its own
               plane, a free-form face flat on the plane it faces on average (one plane for
               the whole face: no seam inside it), a round face (a cylinder, a cone, a ball,
               anything turned on a lathe) round its own axis with the grain along the axis,
               a ring (a torus) round the ring and round its tube
  box          each triangle is mapped flat along the design axis it faces most
  planar       everything is mapped flat along one axis (stretched on the faces beside it)
  cylindrical  wrapped round one axis through the body's middle
  spherical    wrapped round the body's middle like a globe
"""

import math

from .i18n import tr

PROJECTIONS = ["automatic", "box", "planar", "cylindrical", "spherical"]
PROJECTION_LABELS = {
    "automatic": tr("Automatic"),
    "box": tr("Box", about="how a picture is laid on a body"),
    "planar": tr("Planar"),
    "cylindrical": tr("Cylindrical"),
    "spherical": tr("Spherical"),
}
AXES = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}
DEFAULTS = {
    "projection": "automatic",
    "axis": "z",
    "offset_u": 0.0,  # mm the pattern moves along u (the way the Offset U arrow points)
    "offset_v": 0.0,
    "rotation": 0.0,  # degrees, on top of the look's own Rotation
    "scale": 100.0,  # per cent, times the look's own Scale
}
TWO_PI = 2.0 * math.pi
# The arithmetic a body's patterns are drawn with: stored with its looks ("mapping" in
# appearance.py). A body saved before it (no "mapping") keeps the first arithmetic
# (triangle_uvs_v1: measured from the design's origin, an offset moving the pattern back
# along its arrow, every face on its own plane), so an old design looks exactly as it did;
# a new look, a new map or a new body takes VERSION.
VERSION = 2
# The solid wood block's rings are not square to any side of the body: a board shows its
# rings as lines along the grain on its broad face and on its edge, and slanted across its end.
SOLID_TILT = math.radians(30.0)


def with_defaults(options):
    merged = dict(DEFAULTS)
    for key, value in (options or {}).items():
        if key in DEFAULTS and value is not None:
            merged[key] = value
    if merged["projection"] not in PROJECTIONS:
        merged["projection"] = "automatic"
    if merged["axis"] not in AXES:
        merged["axis"] = "z"
    return merged


def is_default(options):
    merged = with_defaults(options)
    return all(merged[key] == DEFAULTS[key] for key in DEFAULTS)


def repeat_mm(tile_mm, look_scale=100.0, map_scale=100.0):
    """Millimetres one repeat covers: the pattern's own size times the look's Scale times the
    map's Scale (both in per cent; 50 makes the pattern half as big)."""
    factor = max(0.01, float(look_scale) / 100.0) * max(0.01, float(map_scale) / 100.0)
    return max(1e-6, float(tile_mm) * factor)


# -- small vector helpers --------------------------------------------------------------------------
def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(a):
    length = math.sqrt(_dot(a, a))
    if length < 1e-12:
        return (0.0, 0.0, 1.0)
    return (a[0] / length, a[1] / length, a[2] / length)


def triangle_normal(a, b, c):
    return _unit(_cross(_sub(b, a), _sub(c, a)))


def snapped(normal):
    """The design axis (signed) a direction points along most."""
    index = max(range(3), key=lambda i: abs(normal[i]))
    out = [0.0, 0.0, 0.0]
    out[index] = 1.0 if normal[index] >= 0 else -1.0
    return tuple(out)


def plane_frame(normal):
    """(u direction, v direction) on the plane with this outward normal: v points up the
    design's Z where it can (Y on a face that looks along Z), and u runs to the right seen
    from outside, so a pattern is never mirrored."""
    normal = _unit(normal)
    up = (0.0, 0.0, 1.0) if abs(normal[2]) < 0.9 else (0.0, 1.0, 0.0)
    u = _unit(_cross(up, normal))
    v = _cross(normal, u)
    return u, v


def rotated(u, v, degrees):
    if not degrees:
        return u, v
    angle = math.radians(degrees)
    c, s = math.cos(angle), math.sin(angle)
    return u * c - v * s, u * s + v * c


def _finish(pairs, size, options, rotation):
    """mm pairs -> repeats: the offset, the rotation (the look's plus the map's), the size.
    The pattern turns and grows about the point the offset moved it to (where Texture Map
    Controls' handles stand), and moves the way the offset arrows point."""
    out = []
    for u, v in pairs:
        u, v = rotated(u - options["offset_u"], v - options["offset_v"], rotation)
        out.append((u / size, v / size))
    return out


def _flat(points, normal, middle=(0.0, 0.0, 0.0)):
    """Flat on the plane with this normal, measured from the body's middle (the pattern
    turns and grows about the body, not about the design's origin)."""
    u_dir, v_dir = plane_frame(normal)
    return [(_dot(_sub(p, middle), u_dir), _dot(_sub(p, middle), v_dir)) for p in points]


def solid_axes(extent):
    """(grain, across) of the solid wood block a body is cut from: the grain runs along the
    body's longest side (a board's length; X before Y before Z when two are as long), the
    rings lie across it, slanted SOLID_TILT from the body's second longest side. extent:
    the body's box (x, y, z lengths)."""
    order = sorted(range(3), key=lambda i: (-float(extent[i]), i))
    grain = [0.0, 0.0, 0.0]
    grain[order[0]] = 1.0
    across = [0.0, 0.0, 0.0]
    across[order[1]] = math.cos(SOLID_TILT)
    across[order[2]] = math.sin(SOLID_TILT)
    return tuple(grain), tuple(across)


def _solid(points, middle, axes):
    """A solid block: (along the grain, across the rings) of each point in mm. Both are
    the same plain function of the point everywhere, so any two faces that meet meet in the
    same wood."""
    grain, across = axes
    return [(_dot(_sub(p, middle), grain), _dot(_sub(p, middle), across)) for p in points]


# Automatic, any pattern but a wood grain, on a face that is not a whole round (a shaft, a
# ring): three flat projections along the body's axes, each point taking the one its face
# looks along most and the two blended where it looks along two about equally (near 45
# degrees). Every point gets the same pattern from the same projection whichever face it is
# on, so a pattern runs over a fillet, a rounded corner or a free-form face without a jump.
BLEND_SHARPNESS = 6.0  # higher: narrower blends (only close to 45 degrees)
BLEND_FLOOR = 0.02  # a projection weighing less than this at a point is left out there


def axis_weights(normal):
    """[(axis index 0..2, its weight)] at a point whose face looks along `normal`: weights
    add up to 1; one axis alone where the face looks along it clearly."""
    n = _unit(normal)
    raw = [abs(n[i]) ** BLEND_SHARPNESS for i in range(3)]
    total = sum(raw) or 1.0
    kept = [(i, raw[i] / total) for i in range(3) if raw[i] / total >= BLEND_FLOOR]
    total = sum(w for _i, w in kept) or 1.0
    return [(i, w / total) for i, w in kept]


def signed_axis(index, normal):
    """The axis `index` pointing the way `normal` does along it (+ when it is square)."""
    out = [0.0, 0.0, 0.0]
    out[index] = -1.0 if normal[index] < 0 else 1.0
    return tuple(out)


def _unwrapped(angles):
    """Angles of one triangle's corners made continuous across the seam at +-180 degrees."""
    if max(angles) - min(angles) > math.pi:
        return [a + TWO_PI if a < 0 else a for a in angles]
    return list(angles)


def _round_axis(points, origin, axis):
    """(angle round the axis, height along it, distance from it) of each point."""
    axis = _unit(axis)
    u_dir, v_dir = plane_frame(axis)
    out = []
    for p in points:
        rel = _sub(p, origin)
        x, y = _dot(rel, u_dir), _dot(rel, v_dir)
        out.append((math.atan2(y, x), _dot(rel, axis), math.hypot(x, y)))
    return out


def _around(points, origin, axis, radius, size, along_u):
    """Wrapped round an axis: a whole number of repeats round the circumference (no seam),
    the height in mm. along_u: the pattern's u runs along the axis (a turned handle's grain)."""
    polar = _round_axis(points, origin, axis)
    angles = _unwrapped([p[0] for p in polar])
    turns = max(1, int(round(TWO_PI * max(radius, 1e-6) / size)))
    pairs = []
    for angle, (_a, height, _r) in zip(angles, polar):
        round_mm = angle / TWO_PI * turns * size
        pairs.append((height, round_mm) if along_u else (round_mm, height))
    return pairs


def _ring(points, origin, axis, major, minor, size):
    """A torus: u runs round the ring, v round its tube, a whole number of repeats each way
    (no seam anywhere on a doughnut)."""
    polar = _round_axis(points, origin, axis)
    ring = _unwrapped([p[0] for p in polar])
    tube = _unwrapped([math.atan2(p[1], p[2] - major) for p in polar])
    turns = max(1, int(round(TWO_PI * max(major, 1e-6) / size)))
    rounds = max(1, int(round(TWO_PI * max(minor, 1e-6) / size)))
    return [(a / TWO_PI * turns * size, b / TWO_PI * rounds * size) for a, b in zip(ring, tube)]


def _globe(points, origin, axis, radius, size):
    axis = _unit(axis)
    polar = _round_axis(points, origin, axis)
    angles = _unwrapped([p[0] for p in polar])
    turns = max(1, int(round(TWO_PI * max(radius, 1e-6) / size)))
    rows = max(1, int(round(math.pi * max(radius, 1e-6) / size)))
    pairs = []
    for angle, (_a, height, dist) in zip(angles, polar):
        latitude = math.atan2(height, dist)  # -90..90 degrees
        pairs.append((angle / TWO_PI * turns * size, (latitude / math.pi + 0.5) * rows * size))
    return pairs


def triangle_uvs(
    points,
    options,
    size,
    rotation=0.0,
    face=None,
    middle=(0.0, 0.0, 0.0),
    reach=1.0,
    solid=None,
    legacy=False,
):
    """The texture coordinates of one triangle's three corners.

    points    the corners (body coordinates, counter-clockwise seen from outside)
    options   the body's map (with_defaults)
    size      mm one repeat covers (repeat_mm)
    rotation  the look's own Rotation, degrees
    face      what the triangle's face is, for Automatic: ("plane", normal), ("cylinder",
              point on the axis, axis direction, radius), ("torus", centre, axis direction,
              ring radius, tube radius) or None
    middle    the middle of the body's box; reach: half its diagonal (cylindrical, spherical)
    solid     (grain, across) of solid_axes() for a wood grain: Automatic cuts every face from
              that block; None for any other pattern
    legacy    a body saved before VERSION: triangle_uvs_v1
    """
    if legacy:
        return triangle_uvs_v1(points, options, size, rotation, face, middle, reach)
    options = with_defaults(options)
    turn = float(rotation or 0.0) + float(options["rotation"] or 0.0)
    kind = options["projection"]
    axis = AXES[options["axis"]]
    if kind == "automatic" and solid is not None:
        return _finish(_solid(points, middle, solid), size, options, turn)
    if kind == "planar":
        return _finish(_flat(points, axis, middle), size, options, turn)
    if kind == "cylindrical":
        return _finish(_around(points, middle, axis, reach, size, False), size, options, turn)
    if kind == "spherical":
        return _finish(_globe(points, middle, axis, reach, size), size, options, turn)
    normal = triangle_normal(*points)
    if kind == "automatic" and face is not None:
        if face[0] == "plane":
            return _finish(_flat(points, face[1], middle), size, options, turn)
        if face[0] == "cylinder":
            pairs = _around(points, face[1], face[2], face[3], size, True)
            return _finish(pairs, size, options, turn)
        if face[0] == "torus":
            pairs = _ring(points, face[1], face[2], face[3], face[4], size)
            return _finish(pairs, size, options, turn)
    return _finish(_flat(points, snapped(normal), middle), size, options, turn)


# -- the first arithmetic (bodies saved before VERSION 2), kept exactly ------------------------------
def _finish_v1(pairs, size, options, rotation):
    out = []
    for u, v in pairs:
        u, v = rotated(u + options["offset_u"], v + options["offset_v"], rotation)
        out.append((u / size, v / size))
    return out


def _flat_v1(points, normal):
    u_dir, v_dir = plane_frame(normal)
    return [(_dot(p, u_dir), _dot(p, v_dir)) for p in points]


def triangle_uvs_v1(points, options, size, rotation=0.0, face=None, middle=(0.0, 0.0, 0.0), reach=1.0):
    """triangle_uvs as it was until 0.1.0-beta.4.5.0 (a flat face, and under Automatic each
    triangle of any face that is not round, on its own plane: the caller passes ("plane",
    the triangle's normal) for those)."""
    options = with_defaults(options)
    turn = float(rotation or 0.0) + float(options["rotation"] or 0.0)
    kind = options["projection"]
    axis = AXES[options["axis"]]
    if kind == "planar":
        return _finish_v1(_flat_v1(points, axis), size, options, turn)
    if kind == "cylindrical":
        return _finish_v1(_around(points, middle, axis, reach, size, False), size, options, turn)
    if kind == "spherical":
        return _finish_v1(_globe(points, middle, axis, reach, size), size, options, turn)
    normal = triangle_normal(*points)
    if kind == "automatic" and face is not None:
        if face[0] == "plane":
            return _finish_v1(_flat_v1(points, face[1]), size, options, turn)
        if face[0] == "cylinder":
            pairs = _around(points, face[1], face[2], face[3], size, True)
            return _finish_v1(pairs, size, options, turn)
        if face[0] == "torus":
            pairs = _ring(points, face[1], face[2], face[3], face[4], size)
            return _finish_v1(pairs, size, options, turn)
    return _finish_v1(_flat_v1(points, snapped(normal)), size, options, turn)


# -- where Texture Map Controls' handles stand (appearance_map_ui) -----------------------------------
def _add(a, b, k=1.0):
    return (a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k)


def _neg(a):
    return (-a[0], -a[1], -a[2])


def _half_along(extent, direction):
    """Half the body's box measured along a direction (to stand on the box's side)."""
    return 0.5 * sum(abs(direction[i]) * float(extent[i]) for i in range(3))


def handle_frame(options, middle, extent, size, solid=None):
    """Where the handles that move, turn and size a body's pattern stand, in the body's
    coordinates: {"anchor": the point the pattern turns and grows about (the offset moves
    it), "u", "v": the directions Offset U and Offset V move the pattern (a drag of d mm
    along "u" moves it d mm there), "turn": the axis a positive Rotation turns the pattern
    about (right-handed), "radius": the size of the turn ring and of the scale handle's
    reach (mm)}.

    middle, extent: the middle and the (x, y, z) lengths of the body's box; size: mm one
    repeat covers; solid: solid_axes() for a wood grain (Automatic), else None.

    Planar stands on the side of the box its Axis looks out of; Automatic and Box on the top
    (their offsets move each face's pattern along that face: seen from the top, along X and
    Y); a solid wood grain on the side the rings are seen across; Cylindrical and Spherical
    on the wrapped surface, where the offset has moved the pattern round and along."""
    options = with_defaults(options)
    kind = options["projection"]
    ou, ov = float(options["offset_u"]), float(options["offset_v"])
    reach = 0.5 * math.sqrt(sum(float(e) ** 2 for e in extent)) or 1.0
    radius = max(1e-3, 0.3 * reach)
    if kind in ("cylindrical", "spherical"):
        axis = _unit(AXES[options["axis"]])
        u_p, v_p = plane_frame(axis)
        turns = max(1, int(round(TWO_PI * max(reach, 1e-6) / size)))
        angle = TWO_PI * ou / (turns * size)
        out = _add(_add((0.0, 0.0, 0.0), u_p, math.cos(angle)), v_p, math.sin(angle))
        tangent = _add(_add((0.0, 0.0, 0.0), u_p, -math.sin(angle)), v_p, math.cos(angle))
        if kind == "cylindrical":
            anchor = _add(_add(middle, out, reach), axis, ov)
            up = axis
        else:
            rows = max(1, int(round(math.pi * max(reach, 1e-6) / size)))
            lat = max(-1.4, min(1.4, math.pi * ov / (rows * size)))
            radial = _add(_add((0.0, 0.0, 0.0), out, math.cos(lat)), axis, math.sin(lat))
            anchor = _add(middle, radial, reach)
            up = _add(_add((0.0, 0.0, 0.0), out, -math.sin(lat)), axis, math.cos(lat))
            out = radial
        # u (round) x v (along / north) is the outward direction: the texture turns +R about
        # it, so the pattern itself turns -R about it
        return {"anchor": anchor, "u": tangent, "v": up, "turn": _neg(out), "radius": radius}
    if kind == "automatic" and solid is not None:
        u_dir, v_dir = _unit(solid[0]), _unit(solid[1])
    else:
        normal = AXES[options["axis"]] if kind == "planar" else (0.0, 0.0, 1.0)
        u_dir, v_dir = plane_frame(normal)
    normal = _unit(_cross(u_dir, v_dir))
    anchor = _add(middle, normal, _half_along(extent, normal))
    anchor = _add(_add(anchor, u_dir, ou), v_dir, ov)
    return {"anchor": anchor, "u": u_dir, "v": v_dir, "turn": _neg(normal), "radius": radius}



# -- an old body moved to today's arithmetic without its pattern moving ---------------------------
def _sub3(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def converted_v1(options, middle, extent, facing=(0.0, 0.0, 1.0), solid=None):
    """The map (today's arithmetic) that draws a body's pattern where triangle_uvs_v1 drew it
    with `options`: exactly for Planar, Cylindrical and Spherical (only the pivot and the
    offset's direction changed), and for Box and Automatic exactly on the faces that look
    along `facing` (the side the body shows most: each face had its own plane before, one
    offset cannot match them all). A wood grain under Automatic (a solid block now) is matched
    at the middle of that side, its grain turned the same way. Returns the new options."""
    options = with_defaults(options)
    kind = options["projection"]
    out = dict(options)
    ou, ov = float(options["offset_u"]), float(options["offset_v"])
    if kind in ("cylindrical", "spherical"):
        out["offset_u"], out["offset_v"] = -ou, -ov
        return _tidy(out)
    normal = AXES[options["axis"]] if kind == "planar" else snapped(facing)
    u_dir, v_dir = plane_frame(normal)
    if kind == "automatic" and solid is not None:
        grain, across = _unit(solid[0]), _unit(solid[1])
        centre = _add(middle, normal, _half_along(extent, normal))
        old = (_dot(centre, u_dir) + ou, _dot(centre, v_dir) + ov)  # (before the turn)
        # the grain ran along that side's u: the block's grain is turned onto it
        gu, gv = _dot(grain, u_dir), _dot(grain, v_dir)
        delta = 0.0 if abs(gu) + abs(gv) < 1e-9 else math.degrees(math.atan2(gv, gu))
        rel = _sub3(centre, middle)
        new = (_dot(rel, grain), _dot(rel, across))
        back_u, back_v = rotated(old[0], old[1], -delta)
        out["rotation"] = float(options["rotation"]) + delta
        out["offset_u"], out["offset_v"] = new[0] - back_u, new[1] - back_v
        return _tidy(out)
    out["offset_u"] = -ou - _dot(middle, u_dir)
    out["offset_v"] = -ov - _dot(middle, v_dir)
    return _tidy(out)


def _tidy(options):
    for key in ("offset_u", "offset_v", "rotation"):
        options[key] = round(float(options[key]), 9)
    return options
