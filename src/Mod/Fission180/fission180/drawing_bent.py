# SPDX-License-Identifier: LGPL-2.1-or-later
"""Section Depth (Full / Slice / Distance) on a cut line with bends (no Qt): the half,
offset and aligned sections TechDraw makes with a DrawComplexSection. drawing_depth.py
switches the lines off; this says which.

TechDraw cuts along such a line in one of two ways, and both can be built again as pieces,
one per run of the line:

  Offset (half and offset sections): everything in front of the stepped line is taken away
    and the rest is seen square to the first run. A run square to the view is a piece; a
    jog (a run along the view) is only where two pieces meet. The first and the last run
    go on past their ends; beyond a last run that comes towards the viewer (a half
    section) the part is not cut at all.
  Aligned: every run cuts out what lies behind it, between its own ends, and the pieces
    are laid flat side by side, each as wide as what is in it.

Each run has its own depth: a Distance is measured from the run itself, so a hole 5 mm
behind the second step of the line shows as one 5 mm behind the first does.

Where two pieces meet TechDraw draws a line even in the middle of cut material; Fusion
draws none. It is switched off where the same part is cut on both sides of it, or the same face
behind the cut goes on across it.
"""

import FreeCAD as App

from . import drawing
from . import drawing_depth as depth

V = App.Vector
EPS = 0.005  # mm beside a jog and behind the cut, where the material is looked for
ENOUGH = 0.9  # of the section's lines must be found again, else nothing is switched off
AXIS = 1e-3  # an aligned section is laid out across or up the sheet only


class NotFound(Exception):
    """The section's lines are not the ones worked out here: nothing may be switched off."""


class _Piece:
    """What one run of the cut line shows. Its own coordinates: along t (the run), p (the
    parent view's direction) and b (behind the cut); n0 is where the cut lies along b."""

    def __init__(self, t, p, b, n0, lo, hi, uncut=False):
        self.t, self.p, self.b = t, p, b
        self.n0, self.lo, self.hi = n0, lo, hi
        self.uncut = uncut
        self.solids = []
        self.matrix = None
        self.d = (-b.x, -b.y, -b.z)  # (seam_lines: the way it is looked at)

    def point(self, p):
        q = self.matrix.multVec(V(p))
        return V(q.x, q.y, 0)

    def shape(self, shape):
        return shape.transformed(self.matrix, True)

    def cut(self, whole, value=None):
        """The solids of the parts within the piece, `value` mm deep (None: all)."""
        import Part

        box = whole.BoundBox
        size = max(box.DiagonalLength * 2.0, 10.0)
        middle = box.Center
        at = middle.dot(self.t)
        lo = at - size if self.lo is None else self.lo
        hi = at + size if self.hi is None else self.hi
        if hi - lo < 1e-6:
            return []
        far = middle.dot(self.b) + size
        near = self.n0 - depth.FRONT
        if self.uncut:
            near = min(near, middle.dot(self.b) - size)
        if value is not None:
            far = min(far, self.n0 + value)
        if far - near < 1e-9:
            return []
        q = self.b.cross(self.t)  # (t, q, b: right-handed)
        up = middle.dot(q)
        tool = Part.makeBox(hi - lo, 2.0 * size, far - near)
        corner = self.t * lo + q * (up - size) + self.b * near
        tool.Placement = App.Placement(
            App.Matrix(
                self.t.x, q.x, self.b.x, corner.x,
                self.t.y, q.y, self.b.y, corner.y,
                self.t.z, q.z, self.b.z, corner.z,
                0, 0, 0, 1,
            )
        )  # fmt: skip
        found = depth._common(whole, tool)
        return found.Solids if found is not None else []


def line_points(section):
    """The cut line's points in the model, from its hidden sketch ([] without one)."""
    profile = drawing._get(section, "CuttingToolWireObject", None)
    if not drawing.alive(profile):
        return []
    place = profile.getGlobalPlacement()
    points = []
    for item in profile.Geometry:
        if not points:
            points.append(place.multVec(V(item.StartPoint)))
        points.append(place.multVec(V(item.EndPoint)))
    return points


def _unit(vector):
    vector = V(vector)
    vector.normalize()
    return vector


def _parent_way(section):
    return _unit(section.BaseView.Direction)


def _offset_pieces(section, points):
    p = _parent_way(section)
    b = _unit(section.SectionNormal) * -1.0
    t = _unit(points[1] - points[0])
    pieces = []
    last = len(points) - 2
    for i, (a, z) in enumerate(zip(points, points[1:])):
        way = _unit(z - a)
        if abs(way.dot(b)) < 0.5:  # a run square to the view
            if way.dot(t) < 0.0:
                raise NotFound("the cut line runs back over itself")
            pieces.append(
                _Piece(
                    t, p, b, a.dot(b),
                    None if i == 0 else a.dot(t),
                    None if i == last else z.dot(t),
                )
            )  # fmt: skip
        elif i == last and way.dot(b) < 0.0:  # a last run towards the viewer: not cut
            pieces.append(_Piece(t, p, b, pieces[-1].n0, a.dot(t), None, uncut=True))
    return pieces


def _aligned_pieces(section, points):
    p = _parent_way(section)
    look = _unit(section.SectionNormal) * -1.0
    first = _unit(points[1] - points[0])
    side = 1.0 if p.cross(first).dot(look) > 0.0 else -1.0
    pieces = []
    for a, z in zip(points, points[1:]):
        t = _unit(z - a)
        b = p.cross(t) * side
        pieces.append(_Piece(t, p, b, a.dot(b), a.dot(t), z.dot(t)))
    return pieces


def _is_aligned(section):
    return drawing._get(section, "ProjectionStrategy", "") == "Aligned"


def behind(section, whole):
    """What an offset section leaves of the parts (a compound), or None (an aligned one is
    centred by TechDraw in a way of its own)."""
    import Part

    if _is_aligned(section):
        return None
    points = line_points(section)
    if len(points) < 3:
        return None
    try:
        solids = [s for piece in _offset_pieces(section, points) for s in piece.cut(whole)]
    except NotFound:
        return None
    return Part.makeCompound(solids) if solids else None


def _paper(section, pieces):
    """The ways of the first run and of the parent's direction on the sheet."""
    x, y, _d = drawing.axes_of(section)
    x, y = V(*x), V(*y)
    t, p = pieces[0].t, pieces[0].p
    return (t.dot(x), t.dot(y)), (p.dot(x), p.dot(y))


def _place(piece, along, up, shift, lift):
    """The piece's matrix: (shift + t) goes along the first run's way on the sheet, (lift + p)
    along the parent's direction, what is nearer the viewer lies higher."""
    t, p, b = piece.t, piece.p, piece.b
    rows = []
    for i in (0, 1):
        row = t * along[i] + p * up[i]
        rows += [row.x, row.y, row.z, shift * along[i] + lift * up[i]]
    piece.matrix = App.Matrix(*rows, -b.x, -b.y, -b.z, piece.n0, 0, 0, 0, 1)
    piece.shift, piece.lift = shift, lift


def _box(solids, way):
    """(lowest, highest) of solids along a way (exact, as TechDraw's AddOptimal)."""
    import Part

    side = way.cross(V(0, 0, 1) if abs(way.z) < 0.9 else V(1, 0, 0))
    side.normalize()
    third = way.cross(side)
    matrix = App.Matrix(
        way.x, way.y, way.z, 0, side.x, side.y, side.z, 0, third.x, third.y, third.z, 0, 0, 0, 0, 1
    )
    turned = Part.makeCompound(solids).transformed(matrix, True)
    box = turned.optimalBoundingBox(True, False)
    return box.XMin, box.XMax


def _lay_out(section, pieces, lines):
    """Gives every piece its place in the section's coordinates (as getEdgeByIndex)."""
    along, up = _paper(section, pieces)
    solids = [s for piece in pieces for s in piece.solids]
    low, high = _box(solids, pieces[0].p)
    lift = -(low + high) / 2.0
    if not _is_aligned(section):
        left, right = _box(solids, pieces[0].t)
        for piece in pieces:
            _place(piece, along, up, -(left + right) / 2.0, lift)
        return along, up
    if min(abs(along[0]), abs(along[1])) > AXIS:
        raise NotFound("its first run is slanted on the sheet")
    # TechDraw keeps an aligned section's height above the model's origin: the lines say where
    middles = []
    for _i, edge in lines:
        box = edge.BoundBox
        middles += [box.XMin * up[0] + box.YMin * up[1], box.XMax * up[0] + box.YMax * up[1]]
    lift += (min(middles) + max(middles)) / 2.0
    cursor = 0.0
    starts = []
    for piece in pieces:
        if not piece.solids:
            starts.append(None)
            continue
        left, right = _box(piece.solids, piece.t)
        starts.append(cursor - left)
        cursor += right - left
    for piece, start in zip(pieces, starts):
        _place(piece, along, up, (start or 0.0) - cursor / 2.0, lift)
    return along, up


def _pieces_of(section, whole):
    """The pieces of a section with a bent cut line with their solids ([]: none)."""
    points = line_points(section)
    if len(points) < 3:
        return []
    pieces = (_aligned_pieces if _is_aligned(section) else _offset_pieces)(section, points)
    for piece in pieces:
        piece.solids = piece.cut(whole)
    return pieces if any(piece.solids for piece in pieces) else []


def cut_faces(section):
    """The faces the cut line's runs cut, in the section's own coordinates (for hatching)."""
    import Part

    whole = depth._whole(depth._sources(section))
    pieces = _pieces_of(section, whole) if whole is not None else []
    if not pieces:
        return []
    _lay_out(section, pieces, depth.section_lines(section))
    faces = []
    for piece in pieces:
        if piece.uncut:
            continue
        for solid in piece.solids:
            wires = solid.slice(piece.b, piece.n0 + EPS)
            if wires:
                face = Part.makeFace(wires, "Part::FaceMakerBullseye")
                faces.extend(piece.shape(face).Faces)
    return faces


def _met(whole, piece, along, height, reach):
    """(index of the solid, mm behind the cut) of what a piece shows at a point of its cut
    plane, or None when nothing lies there."""
    import Part

    start = piece.t * along + piece.p * (height - piece.lift) + piece.b * piece.n0
    probe = start + piece.b * EPS
    for i, solid in enumerate(whole.Solids):
        if solid.isInside(probe, 1e-7, False):
            return i, 0.0
    ray = Part.makeLine(start, start + piece.b * reach)
    best = None
    for i, solid in enumerate(whole.Solids):
        try:
            hits = ray.common(solid).Vertexes
        except Exception:
            continue
        for vertex in hits:
            far = (vertex.Point - start).dot(piece.b)
            if best is None or far < best[1]:
                best = (i, far)
    return best


def _on_joint(edge, flip, joints, along, up, whole):
    """True when a line of the section lies where two pieces meet and nothing ends there:
    the same part is cut on both sides of it, or both sides show one face behind the cut
    going on (the wall of a hole the line folds in)."""
    first, last = edge.FirstParameter, edge.LastParameter
    spots = []
    for k in depth.SAMPLES:
        point = edge.valueAt(first + (last - first) * k)
        x, y = point.x, flip * point.y
        spots.append((x * along[0] + y * along[1], x * up[0] + y * up[1]))
    reach = max(whole.BoundBox.DiagonalLength * 2.0, 10.0)
    for one, two, step in joints:
        at = one.shift + one.hi
        if abs(two.shift + two.lo - at) > depth.TOLERANCE:
            continue  # (an aligned piece without material up to its end: a real edge)
        if any(abs(s - at) > depth.TOLERANCE for s, _h in spots):
            continue
        smooth = True
        for _s, h in spots:
            a = _met(whole, one, one.hi - EPS, h, reach)
            b = _met(whole, two, two.lo + EPS, h, reach)
            if a is None or b is None or a[0] != b[0]:
                smooth = False
            elif (a[1] == 0.0) != (b[1] == 0.0):
                smooth = False
            elif a[1] > 0.0 and abs(a[1] - b[1] - step) > depth.TOLERANCE:
                smooth = False
            if not smooth:
                break
        if smooth:
            return True
    return False


def hidden_lines(section, lines, whole, mode, value):
    """{index: edge} of the lines of a section with a bent cut line to switch off: deeper
    than its depth, only on a cut hole's seam, or only where the line jogs or folds."""
    import Part

    pieces = _pieces_of(section, whole)
    if not pieces:
        return {}
    along, up = _lay_out(section, pieces, lines)

    def seen(parts):
        flat = [piece.shape(s) for piece, solids in parts for s in solids]
        return depth._Near(depth._seen(Part.makeCompound(flat)) if flat else None)

    every = seen([(piece, piece.solids) for piece in pieces])
    flip = depth._flip(lines, every)
    found = sum(1 for _i, e in lines if depth._covered(e, every, flip))
    if found < ENOUGH * len(lines):
        raise NotFound("%d of its %d lines found again" % (found, len(lines)))
    hidden = {}
    if mode != "Full":
        deep = drawing.SLICE_DEPTH if mode == "Slice" else max(value, drawing.SLICE_DEPTH)
        kept = seen(
            [
                (piece, piece.cut(whole, deep))
                for piece in pieces
                if not (piece.uncut and mode == "Slice")
            ]
        )
        deeper = {i: e for i, e in lines if not depth._covered(e, kept, flip)}
        if len(deeper) < len(lines):
            hidden.update(deeper)
        else:
            raise NotFound("no line lies within the depth")
    seams, others = [], []
    for piece in pieces:
        if piece.solids:
            a, b = depth.seam_lines(Part.makeCompound(piece.solids), piece)
            seams += a.Edges
            others += b.Edges
    seams, others = depth._Near(Part.makeCompound(seams)), depth._Near(Part.makeCompound(others))
    # (step: how much nearer to one face the second run of a jog lies; a fold lays both flat)
    joints = [
        (a, b, 0.0 if _is_aligned(section) else b.n0 - a.n0)
        for a, b in zip(pieces, pieces[1:])
        if a.solids and b.solids and not a.uncut and not b.uncut
    ]
    for i, e in lines:
        if i in hidden:
            continue
        if depth._covered(e, seams, flip) and not depth._covered(e, others, flip):
            hidden[i] = e
        elif _on_joint(e, flip, joints, along, up, whole):
            hidden[i] = e
    return hidden
