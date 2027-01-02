# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 2-bend corner relief (Round / Square) of an edge Flange's mitred corner, cut into the
folded part. FreeCAD side, no Qt.

Fusion puts the rule's 2-bend corner relief (or the flange's Corner Relief override) where two
flanges' bends meet: a hole placed on the flat pattern (Intersection: centred where the two
bend centre lines cross; Tangent: reaching the far side of both bend zones; research 4.6,
A[R1]) that folds with the part. Until 2026-12-18 Fission 180 cut it on the flat pattern only
(flatpattern.with_corner_reliefs), so the folded part, Unfold / Refold and drawings of the
folded part did not show it.

The relief is drawn on the flat and mapped onto the folded corner piece by piece, without
laying the part flat (an unfold and a refold cost about a second a corner, and Round is the
default rule):

* the plate: the region where it lies before both bends' start lines, a prism through it;
* each bend: the flat lays a bend of angle a out as a (R + K T) long; the region's chord
  across the bend at each angle (a shell section from just inside to just outside the sheet)
  is lofted smoothly round the bend's axis;
* each wall: the region beyond the bend's end line, a prism through the wall.

Every piece stays on its own flange's side of the gap between the two (the flanges' mitres
face each other across it), so one flange's piece never cuts the other's sheet. What the cut
costs is the bends' pieces (a plate with four flanges: 4.1 of its 4.2 s of work), so theirs are
made easy for the boolean: inside and outside they are cylinders round the bend's axis, as the
bend is (the loft's own surfaces there ran a hair beside the bend's), and the two of a corner
end short of the middle of the gap, where there is no material (they met there face to face).
A gap wider than the relief cuts the bends' ends back past it: the corner of the plate then stood
between them as one or two teeth (0.4 mm in 2 mm steel by the default rule, 1.8 mm with a gap of
twice the thickness). An edge flange's corner (its "tips") has the relief drawn on, straight, to
both bends' ends (_tips).
The tools of the last corners are kept (_KEPT): changing the flanges' height leaves them. A corner a
later Corner Closure step closes is left to the closure (its own relief), as the flat pattern
always did.
"""

import math

import FreeCAD as App

from . import log, sheetmetal_bend as sb
from . import sheetmetal_bend_core as bend_core
from . import sheetmetal_weld as weld
from . import merge_faces
from .i18n import tr

V = App.Vector
SHAPES = ("round", "square")
REACH = 0.25  # the bend's piece reaches past the sheet by this much of its thickness
SHORT = 0.8  # and ends this much of the half gap before the middle of the gap
KEEP = 64  # corners whose tools are kept
_KEPT = {}  # what a corner's tools are made from (_kept_key) -> the tools
SECTIONS = 24  # sections of a bend's piece across the relief (a smooth loft through them)


class ReliefError(ValueError):
    """A corner relief that cannot be cut, with the reason in plain words."""


class _Frame:
    """One bend of the corner as the flat lays it out: s along its axis, u across it from its
    start line (u 0 .. ba the bend, below 0 the plate, above ba the wall)."""

    def __init__(self, centre, axis, frame, thickness, k_factor):
        rho0, sign, sweep, radius, plane_point, plane_normal = frame
        self.c, self.a = centre, axis
        self.rho0, self.sign, self.sweep, self.R = rho0, sign, sweep, radius
        self.T = thickness
        self.rn = radius + k_factor * thickness
        self.ba = sweep * self.rn
        self.start = centre + rho0 * radius  # on the start line, the bend's inside face
        self.e = sb.unit(axis.cross(rho0) * sign)  # the flat's way from the plate into the bend
        end_dir = weld._turned(axis, rho0, sign, sweep)
        self.end = centre + end_dir * radius  # on the end line, inside face
        self.end_rho = end_dir
        self.w = sb.unit(axis.cross(end_dir) * sign)  # along the wall, away from the bend
        self.seam_point, self.seam_normal = plane_point, plane_normal

    def flat(self, point):
        """(s, u) of a point of the flat (the plate's plane, laid out)."""
        rel = point - self.start
        return rel.dot(self.a), rel.dot(self.e)

    def flat_point(self, s, u):
        return self.start + self.a * s + self.e * u


def _chord(shape, s_c, u_c, size, square_dirs, u):
    """(s_lo, s_hi) of the relief at u across a bend (the bend's flat coordinates), or None.
    Round: a circle of diameter size at (s_c, u_c). Square: side size, centred there, its
    sides along square_dirs (two unit 2D vectors in (s, u))."""
    if shape == "round":
        r = size / 2.0
        du = u - u_c
        if abs(du) >= r:
            return None
        h = math.sqrt(r * r - du * du)
        return s_c - h, s_c + h
    half = size / 2.0
    d1, d2 = square_dirs
    corners = []
    for k1, k2 in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        corners.append(
            (s_c + (d1[0] * k1 + d2[0] * k2) * half, u_c + (d1[1] * k1 + d2[1] * k2) * half)
        )
    hits = []
    for i in range(4):
        (s0, u0), (s1, u1) = corners[i], corners[(i + 1) % 4]
        if (u0 - u) * (u1 - u) > 0 or abs(u1 - u0) < 1e-12:
            continue
        t = (u - u0) / (u1 - u0)
        hits.append(s0 + (s1 - s0) * t)
    if len(hits) < 2 or max(hits) - min(hits) < 1e-9:
        return None
    return min(hits), max(hits)


def _span(shape, u_c, size, square_dirs):
    """(u_lo, u_hi) the relief covers across a bend."""
    if shape == "round":
        return u_c - size / 2.0, u_c + size / 2.0
    d1, d2 = square_dirs
    reach = (abs(d1[1]) + abs(d2[1])) * size / 2.0
    return u_c - reach, u_c + reach


def _bend_piece(fr, shape, s_c, u_c, size, dirs, r1, r2):
    """The bend's piece between two radii: a smooth loft of shell sections across the relief."""
    import Part

    lo, hi = _span(shape, u_c, size, dirs)
    lo, hi = max(lo, 0.0), min(hi, fr.ba)
    if hi - lo < 1e-6:
        return None
    eps = 1e-4 * size
    wires = []
    for i in range(SECTIONS + 1):
        u = lo + (hi - lo) * i / SECTIONS
        if shape == "round":
            u = min(max(u, u_c - size / 2.0 + eps), u_c + size / 2.0 - eps)
        chord = _chord(shape, s_c, u_c, size, dirs, u)
        if chord is None:
            continue
        angle = u / fr.rn
        d = weld._turned(fr.a, fr.rho0, fr.sign, angle)
        pts = [
            fr.c + d * r1 + fr.a * chord[0],
            fr.c + d * r2 + fr.a * chord[0],
            fr.c + d * r2 + fr.a * chord[1],
            fr.c + d * r1 + fr.a * chord[1],
        ]
        wires.append(Part.makePolygon(pts + pts[:1]))
    if len(wires) < 2:
        return None
    return Part.makeLoft(wires, True, False)


def _region_face(shape, centre, size, d1, d2, normal):
    """The relief as a flat face at centre (3D) in the plane square to normal; d1, d2 the
    square's side directions (3D)."""
    import Part

    if shape == "round":
        circle = Part.Circle(centre, normal, size / 2.0)
        return Part.Face(Part.Wire(circle.toShape()))
    half = size / 2.0
    pts = [
        centre + d1 * (k1 * half) + d2 * (k2 * half)
        for k1, k2 in ((-1, -1), (1, -1), (1, 1), (-1, 1))
    ]
    return Part.Face(Part.makePolygon(pts + pts[:1]))


def _tips(frames, centre, normal, shape, size, d1, d2, thickness):
    """[flat faces] that carry the relief on to where the two bends end, on the plate; [] when it
    reaches that far, or when it leaves the plate's corner alone."""
    import Part

    def flat(point):
        return point - normal * (point - centre).dot(normal)

    def inside(point, by=1e-6):
        if shape == "round":
            return (point - centre).Length < size / 2.0 + by
        rel = point - centre
        return max(abs(rel.dot(d1)), abs(rel.dot(d2))) < size / 2.0 + by

    def along(fr, plane_point, plane_normal):
        """Where a plane crosses the bend's start line, on each of the sheet's two sides."""
        found = []
        slope = fr.a.dot(plane_normal)
        if abs(slope) < 1e-6:
            return None
        for depth in (0.0, thickness):
            at = fr.start + fr.rho0 * depth
            found.append(at + fr.a * ((plane_point - at).dot(plane_normal) / slope))
        return found

    one, two = frames
    corner = along(one, two.start, two.e)
    if corner is None:
        return []
    corner = flat(corner[0])
    if not inside(corner):
        return []
    outside = []
    for fr in frames:
        ends = along(fr, fr.seam_point, fr.seam_normal)
        if ends is None:
            return []
        end = max((flat(p) for p in ends), key=lambda p: (p - corner).Length)
        if (end - corner).Length > 10.0 * thickness + size:
            return []  # (not this corner's end)
        if not inside(end):
            outside.append(end)
    if not outside:
        return []
    if shape != "round":
        half = size / 2.0
        points = [centre + d1 * (i * half) + d2 * (j * half) for i in (-1, 1) for j in (-1, 1)]
        return [Part.Face(Part.makePolygon(_hull(points + outside, centre, d1, d2)))]
    faces = []
    radius = size / 2.0
    for end in outside:
        rel = end - centre
        far = rel.Length
        turn = math.degrees(math.acos(radius / far))
        unit = rel * (radius / far)
        touch = [centre + App.Rotation(normal, t).multVec(unit) for t in (turn, -turn)]
        faces.append(Part.Face(Part.makePolygon([centre, touch[0], end, touch[1], centre])))
    if len(outside) == 2:
        faces.append(Part.Face(Part.makePolygon([centre] + outside + [centre])))
    return faces


def _hull(points, centre, d1, d2):
    """The points round the outside of all of them, closed."""
    flat = sorted(((p - centre).dot(d1), (p - centre).dot(d2)) for p in points)

    def chain(row):
        out = []
        for p in row:
            while len(out) > 1 and (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1]) <= (
                out[-1][1] - out[-2][1]
            ) * (p[0] - out[-2][0]) + 1e-12:
                out.pop()
            out.append(p)
        return out[:-1]

    ring = chain(flat) + chain(flat[::-1])
    return [centre + d1 * x + d2 * y for x, y in ring + ring[:1]]


def _half(point, normal, size):
    """The half space (a box) on the side of the plane through point that normal points to."""
    import Part

    box = Part.makeBox(2 * size, 2 * size, size, V(-size, -size, 0))
    box.Placement = App.Placement(point, App.Rotation(V(0, 0, 1), normal))
    return box


def _sector(fr, s_c, half_length, r1, r2):
    """The ring sector round the bend's axis from its start line to its end line, between two
    radii: its round faces are exact cylinders."""
    import Part

    ends = (s_c - half_length, s_c + half_length)
    pts = [fr.c + fr.rho0 * r + fr.a * s for r, s in ((r1, ends[0]), (r2, ends[0]))]
    pts += [fr.c + fr.rho0 * r + fr.a * s for r, s in ((r2, ends[1]), (r1, ends[1]))]
    face = Part.Face(Part.makePolygon(pts + pts[:1]))
    return face.revolve(fr.c, fr.a * fr.sign, math.degrees(fr.sweep))


def _corner_place(fr, other, normal):
    """Where a corner lies: the placement of the axes (bend a's axis, square to it in the plate,
    the plate's normal) where the lines the two bends start at cross."""
    x = sb.unit(V(fr.a))
    y = sb.unit(normal.cross(x))
    z = x.cross(y)
    out = sb.unit(V(other.e))  # (square to the other bend's start line, in the plate)
    lean = x.dot(out)
    o = V(fr.start)
    if abs(lean) > 1e-6:
        o = o + x * ((other.start - o).dot(out) / lean)
    rows = (x.x, y.x, z.x, o.x, x.y, y.y, z.y, o.y, x.z, y.z, z.z, o.z)
    return App.Placement(App.Matrix(*(rows + (0, 0, 0, 1))))


def _kept_key(frames, normal, place, shape, size, placement, thickness, k_factor):
    """All that a corner's tools are made from, seen from the corner itself (_corner_place): the
    four corners of a box have the same tools, only turned."""
    back = place.inverse()
    turn = back.Rotation
    normal = turn.multVec(normal)
    numbers = [size, thickness, k_factor, *normal]
    for fr in frames:
        numbers += [fr.sign, fr.sweep, fr.R]
        # (only the line of the axis and the plane of the seam count, not the points they are
        # given by: those lie at the far end of the bend)
        axis, q = turn.multVec(fr.a), back.multVec(fr.c)
        q = q - axis * q.dot(axis)
        numbers += [q.x, q.y, q.z]
        numbers.append(back.multVec(fr.seam_point).dot(turn.multVec(fr.seam_normal)))
        for v in (fr.a, fr.rho0, fr.seam_normal):
            q = turn.multVec(v)
            numbers += [q.x, q.y, q.z]
    return (shape, placement) + tuple(round(float(n), 8) + 0.0 for n in numbers)


def corner_tools(solid, corner, thickness, k_factor):
    """The tools cutting one corner's relief out of the folded solid. corner: point (near
    where the two bends start), normal (the plate's, the side the flanges turn to), shape
    (round / square), size (Round: diameter, Square: side), placement (intersection /
    tangent). Raises ReliefError."""
    import Part

    point = V(corner["point"])
    normal = sb.unit(V(corner["normal"]))
    shape, size = corner["shape"], float(corner["size"])
    if shape not in SHAPES or size <= 0:
        return []
    groups = weld._bends_near(solid, point, normal, 8.0 * thickness + 20.0)
    if len(groups) < 2:
        raise ReliefError(tr("the two bends of the corner were not found"))
    (ca, aa, fa), (cb, ab, fb) = groups[0], groups[1]
    if abs(aa.dot(ab)) > 1.0 - 1e-6:
        raise ReliefError(tr("the two bends nearest the corner are parallel"))
    try:
        frames = [
            _Frame(ca, aa, weld._bend_frame(solid, ca, aa, fa, normal, point), thickness, k_factor),
            _Frame(cb, ab, weld._bend_frame(solid, cb, ab, fb, normal, point), thickness, k_factor),
        ]
    except weld.WeldError as exc:
        raise ReliefError(str(exc))
    across = frames[0].e.cross(frames[1].e)
    if across.dot(normal) < 0 and abs(frames[0].e.dot(frames[1].e)) < 1e-9:
        # at a square corner either bend can be the first: always the same one, so that the
        # corners of a box have the same tools (_kept_key)
        frames.reverse()
    fa_, fb_ = frames
    placement = corner.get("placement", "intersection")
    tips = corner.get("tips")
    place = _corner_place(fa_, fb_, normal)
    key = _kept_key(frames, normal, place, shape, size, placement, thickness, k_factor)
    key += (tips is True,)
    kept = _KEPT.pop(key, None)
    if kept is not None:
        _KEPT[key] = kept  # (the newest again)
        there, made, teeth = kept
        if teeth and callable(tips):
            tips()
        move = place.multiply(there.inverse()).toMatrix()
        out = [tool.copy() for tool in made]  # (a boolean may touch what it is given)
        for tool in out:
            tool.transformShape(move)
        return out
    # the relief's centre on the flat (2D in the plate's plane: x along bend a's axis)
    e1 = fa_.a
    e2 = sb.unit(normal.cross(e1))
    origin = fa_.start

    def two(p, point=True):
        q = p - origin if point else p
        return (q.dot(e1), q.dot(e2))

    def bend2d(fr):
        mid = fr.start + fr.e * (fr.ba / 2.0)
        return (two(mid), two(fr.a, False), two(fr.e, False), fr.ba / 2.0)

    from . import flatpattern_core as fcore

    size_for_place = size
    if placement == "tangent":
        # a hair past both zones' far side: an exact touch leaves edges touching in a point
        size_for_place = size - 2.0 * bend_core.TANGENT_OVERRUN
    centre2d = fcore.relief_centre(placement, bend2d(fa_), bend2d(fb_), size_for_place)
    if centre2d is None:
        raise ReliefError(tr("the two bends do not cross on the flat"))
    centre = origin + e1 * centre2d[0] + e2 * centre2d[1]
    # the square's sides run along bend a (as on the flat pattern)
    sq1, sq2 = fa_.a, fa_.e
    # the gap between the two flanges: each piece stays on its own side
    pa, na = fa_.seam_point, fa_.seam_normal
    half_gap = 0.5 * (fb_.seam_point - pa).dot(na)
    mid = pa + na * half_gap
    big = solid.BoundBox.DiagonalLength + 10.0
    margin = 0.02 + thickness * 0.05
    tools = []
    # the plate: before both start lines
    face = _region_face(shape, centre, size, sq1, sq2, normal)
    side = 1.0 if (fa_.c - centre).dot(normal) > 0 else -1.0  # the flanges' side
    more = _tips(frames, centre, normal, shape, size, sq1, sq2, thickness) if tips else []
    if more and callable(tips):  # (a part from before this: it stays as it is)
        tips()
    elif more:
        face = merge_faces.refined(face.fuse(more))
    prism = face.translated(normal * (-side * (thickness + margin))).extrude(
        normal * (side * (2.0 * thickness + 3.0 * margin))
    )
    plate = prism.common(_half(fa_.start, fa_.e * -1.0, big)).common(
        _half(fb_.start, fb_.e * -1.0, big)
    )
    if plate.Volume > 1e-12:
        tools.append(plate)
    for fr, keep in ((fa_, na * -1.0), (fb_, na)):
        s_c, u_c = fr.flat(centre)
        dirs = (
            (sq1.dot(fr.a), sq1.dot(fr.e)),
            (sq2.dot(fr.a), sq2.dot(fr.e)),
        )
        own = _half(mid, keep, big)
        # (the loft reaches past the sector everywhere: only its sides are left of it)
        reach = max(margin, REACH * thickness)
        r1, r2 = max(0.5 * fr.R, fr.R - reach), fr.R + thickness + reach
        piece = _bend_piece(fr, shape, s_c, u_c, size, dirs, max(0.5 * r1, r1 - reach), r2 + reach)
        if piece is not None and not piece.isNull():
            sector = _sector(fr, s_c, 2.0 * size, r1, r2)
            short = keep * (SHORT * max(0.0, half_gap))
            piece = piece.common(sector.common(_half(mid + short, keep, big)))
            if piece.Volume > 1e-12:
                tools.append(piece)
        # the wall: beyond the end line
        lo, hi = _span(shape, u_c, size, dirs)
        if hi > fr.ba:
            wcentre = fr.end + fr.a * s_c + fr.w * (u_c - fr.ba)
            wd1 = fr.a * dirs[0][0] + fr.w * dirs[0][1]
            wd2 = fr.a * dirs[1][0] + fr.w * dirs[1][1]
            wface = _region_face(shape, wcentre, size, wd1, wd2, fr.end_rho)
            out = fr.end_rho  # from the inside face out through the wall
            wall = wface.translated(out * (-margin)).extrude(out * (thickness + 2.0 * margin))
            wall = wall.common(_half(fr.end, fr.w, big)).common(own)
            if wall.Volume > 1e-12:
                tools.append(wall)
    tools = _as_one(tools)
    _KEPT[key] = (place, [tool.copy() for tool in tools], bool(more))
    while len(_KEPT) > KEEP:
        _KEPT.pop(next(iter(_KEPT)))
    return tools


def _as_one(tools):
    """The pieces of a corner's hole joined: cut from the part in two thirds of the time."""
    if len(tools) < 2:
        return tools
    try:
        one = tools[0].fuse(tools[1:])
        if one.isValid() and one.Volume >= max(tool.Volume for tool in tools) - 1e-9:
            return [one]
    except Exception:
        pass
    return tools


def cut_corners(solid, corners, thickness, k_factor):
    """The solid with the Round / Square reliefs of the given corners cut. Raises
    ReliefError."""
    tools = []
    for corner in corners:
        tools.extend(corner_tools(solid, corner, thickness, k_factor))
    if not tools:
        return solid
    try:
        out = solid.cut(tools)
    except Exception as exc:
        raise ReliefError(tr("the corner relief could not be cut ({error})", error=str(exc)))
    kept = [s for s in out.Solids if s.Volume > 1e-3 * thickness**3]
    if len(kept) != 1:
        raise ReliefError(tr("the corner relief would split the part into {count} pieces", count=len(kept)))
    out = kept[0]
    try:
        out = merge_faces.refined(out)
    except Exception:
        pass
    log("corner reliefs: %d cut, %.4f mm3" % (len(corners), solid.Volume - out.Volume))
    return unnamed(out)


def unnamed(shape):
    """The shape without element names. A cut with throw-away tools names the faces after
    those tools, and the names change at every recompute: a sketch on a wall next to the
    relief then lost its projected edges after a rule edit. Without names FreeCAD keeps to
    the faces' numbers, which stay put while the part keeps its shape (fillet_sets.renamed
    does the same: no names rather than names that change every time)."""
    try:
        out = shape.copy()
        out.ElementMap = {}
        out.Tag = 0
        return out
    except Exception:
        return shape
