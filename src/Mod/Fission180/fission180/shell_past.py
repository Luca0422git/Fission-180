# SPDX-License-Identifier: LGPL-2.1-or-later
"""The inside wall of a part with free-form faces (a finished Form) that is open at flat faces (no Qt).

A computer mouse: a smooth body on a flat bottom, Shell with the bottom taken away. Its sides do not stand
square on the bottom, they lean in and out by a few degrees along it. OpenCASCADE's thick solid gives up on
that at every thickness, and the other ways in shelling.py need square rims. Here the wall is made like this:

- the faces that stay are carried on past the opening, straight on the way they were going there. Of a
  B-spline patch that is exact: the strip's far row of poles is the patch's first row less a multiple of
  its slope across the edge. Two strips side by side share their border, because the patches share theirs;
- that open skin is moved in by the wall's thickness: a surface, with nothing to fit at a rim;
- it cuts the opening's face in two, a ring and a hole, and the ring, what is left of the moved skin on
  this side of the opening and the outside make one closed skin. (Dividing the whole part by the skin
  gives the same, in eight seconds instead of half a one.)

None when it is no such part, or when something does not come out as it should; the caller measures the wall."""

import Part

from . import kernel_offset

PAST = 1.5  # the strips reach this many wall thicknesses past the opening ...
MORE = 0.5  # ... and this much (mm)
LEAN = 0.3  # of a strip's length at least must go straight away from the opening (17 degrees)
SAME = 1e-6  # mm: corners of two strips this near are one
LOOSE = 1e-5  # mm, for sewing
PLACES = ((0.5, 0.5), (0.3, 0.6), (0.7, 0.4), (0.2, 0.2), (0.8, 0.8), (0.1, 0.9), (0.9, 0.1), (0.03, 0.5), (0.5, 0.97))


def walls(solid, kept, openings, wall):
    """`solid` with a wall `wall` thick inside its faces `kept`, open at the flat faces `openings`."""
    try:
        strips = []
        for opening in openings:
            if type(opening.Surface).__name__ != "Plane":
                return None
            strips += _strips(opening, kept, wall)
        skin = _one_shell(list(kept) + strips)
        if skin is None:
            return None
        out = _outward(skin, kept)
        moved = kernel_offset.offset(skin, -wall if out else wall, SAME / 10, False, False, 0, 0, False)
        if len(moved.Faces) != len(skin.Faces):
            return None
        pieces = Part.Compound(list(openings)).generalFuse([moved])[0].Faces
        flat = [f for f in pieces if _in_plane(f, openings)]
        rings = [f for f in flat if _at_outline(f, openings)]
        if len(rings) != len(openings) or len(flat) == len(rings):
            return None  # (the skin does not come through)
        flat = {f.hashCode() for f in flat}
        inside = [f for f in pieces if f.hashCode() not in flat and _is_within(f, solid, openings)]
        came = [_source(f, kept, wall) for f in inside]
        if out:  # (seen from the wall, its inside looks the other way)
            inside = [f.reversed() for f in inside]
        shell = Part.Shell(list(kept) + rings + inside)  # (they share their edges already)
        if len(Part.Compound([shell]).Shells) != 1 or not shell.isClosed():
            return None
        made = Part.Solid(shell)
        if made.Volume < 0:
            made = Part.Solid(shell.reversed())
        of = [next(o for o in openings if _at_outline(ring, [o])) for ring in rings]
        made.mapSubElement([solid, _named(solid, rings, of, "rim"), _named(solid, inside, came, "in")])
        return made
    except Exception:
        return None


def _named(solid, faces, sources, what):
    """`faces` as one compound with names of their own, made from those of the part's faces they came from
    (`sources`: for each its face of the part, or None), so that later steps in the timeline find them again.
    `what` tells an inside from a rim."""
    made, taken = Part.Compound(faces), {}
    try:
        theirs, names = solid.ElementReverseMap, {}
        for i, source in enumerate(sources):
            if source is None:
                continue
            number = next(j for j, f in enumerate(solid.Faces) if f.isSame(source))
            name = theirs.get("Face%d" % (number + 1), "")
            name = (name if isinstance(name, str) else name[0]).split(";")[0]
            if not name or "#" in name:  # (one of FreeCAD's shortened names: it means nothing by itself)
                name = "f%d" % (number + 1)
            taken[name] = taken.get(name, 0) + 1
            names["%s_%s%s" % (name, what, "" if taken[name] == 1 else taken[name])] = "Face%d" % (i + 1)
        made.ElementMap = names
    except Exception:
        pass
    return made


def _source(face, kept, wall):
    """The kept face that this piece of the moved skin came from: the one a wall's thickness away along the
    piece's normal. None: a strip's."""
    point = _middle(face)
    normal = face.normalAt(*face.Surface.parameter(point))
    for way in (wall, -wall):
        foot = Part.Vertex(point + normal * way)
        for one in kept:
            if one.distToShape(foot)[0] < LOOSE:
                return one
    return None


def _middle(face):
    u0, u1, v0, v1 = face.ParameterRange
    for a, b in PLACES:
        u, v = u0 + (u1 - u0) * a, v0 + (v1 - v0) * b
        if face.isPartOfDomain(u, v):
            return face.valueAt(u, v)
    own = face.copy()  # (a sliver of its patch: the middle of its largest triangle)
    points, triangles = own.tessellate(0.1)
    spots = own.getUVNodes()
    big = max(triangles, key=lambda t: (points[t[1]] - points[t[0]]).cross(points[t[2]] - points[t[0]]).Length)
    return face.valueAt(*(sum(spots[i][k] for i in big) / 3.0 for k in (0, 1)))


def _away(opening):
    return opening.normalAt(*opening.Surface.parameter(opening.CenterOfMass))


def _in_plane(piece, openings):
    return type(piece.Surface).__name__ == "Plane" and any(
        all(abs((v.Point - o.CenterOfMass).dot(_away(o))) < SAME for v in piece.Vertexes) for o in openings)


def _at_outline(piece, openings):
    return any(e.isSame(o) for e in piece.Edges for opening in openings for o in opening.Edges)


def _is_within(face, solid, openings):
    """Is this piece of the moved skin on the part's side of the openings?"""
    point = _middle(face)
    for opening in openings:
        if (point - opening.CenterOfMass).dot(_away(opening)) > -SAME:
            return solid.isInside(point, SAME, False)
    return True


def _one_shell(faces):
    """`faces` sewn to one shell; None when it is in pieces."""
    shape = Part.Compound(faces).copy()
    shape.sewShape(LOOSE)
    if len(shape.Shells) != 1 or len(shape.Shells[0].Faces) != len(faces):
        return None
    return shape.Shells[0]


def _outward(skin, kept):
    """Does the skin look the way the part's faces do (sewing may turn it round)?"""
    first, point = kept[0], _middle(kept[0])
    way = first.normalAt(*first.Surface.parameter(point))
    face = min(skin.Faces, key=lambda f: f.distToShape(Part.Vertex(point))[0])
    return face.normalAt(*face.Surface.parameter(point)).dot(way) > 0


# -- the strips ----------------------------------------------------------------------------------------
class _Side:
    """An edge of the opening: the curve it lies on (poles, knots, multiplicities, degree), the part of it
    that it is (None: all of it), and how the face goes on past each pole (None: a flat face)."""

    def __init__(self, face, edge):
        surface = face.Surface
        self.part = self.slopes = None
        if type(surface).__name__ == "Plane":
            line = edge.Curve.toBSpline(edge.FirstParameter, edge.LastParameter)
            self.poles, self.degree = line.getPoles(), line.Degree
            self.knots, self.many = line.getKnots(), line.getMultiplicities()
            return
        if type(surface).__name__ != "BSplineSurface" or surface.isURational() or surface.isVRational():
            raise ValueError("a face of another kind")  # no-tr
        if surface.isUPeriodic() or surface.isVPeriodic():
            raise ValueError("a face that closes in itself")  # no-tr
        line, t0, t1 = face.curveOnSurface(edge)
        ends = [(p.x, p.y) for p in (line.value(t0), line.value(t1))]
        bounds, poles = surface.bounds(), surface.getPoles()
        for across in (1, 0):  # (which of u and v runs away from the edge)
            along = 1 - across
            here = [end for end in (0, 1) if all(abs(p[across] - bounds[2 * across + end]) < 1e-9 for p in ends)]
            if not here:
                continue
            if across == 0:
                rows = list(zip(poles[0], poles[1]) if here[0] == 0 else zip(poles[-1], poles[-2]))
            else:
                rows = [(row[0], row[1]) if here[0] == 0 else (row[-1], row[-2]) for row in poles]
            both = ((surface.getUKnots(), surface.getUMultiplicities(), surface.UDegree),
                    (surface.getVKnots(), surface.getVMultiplicities(), surface.VDegree))  # fmt: skip
            knots, degree = both[across][0], both[across][2]
            step = knots[1] - knots[0] if here[0] == 0 else knots[-1] - knots[-2]
            self.poles = [p for p, _q in rows]
            self.slopes = [(p - q) * (degree / step) for p, q in rows]
            self.knots, self.many, self.degree = both[along]
            low, high = sorted(p[along] for p in ends)
            if high - low < self.knots[-1] - self.knots[0] - 1e-9:
                self.part = low, high
            return
        raise ValueError("an edge across a face")  # no-tr

    def ends(self):
        """[(corner, how the face goes on there)] of a face that is not flat."""
        slopes = Part.BSplineCurve()
        slopes.buildFromPolesMultsKnots(self.slopes, self.many, self.knots, False, self.degree)
        line = Part.BSplineCurve()
        line.buildFromPolesMultsKnots(self.poles, self.many, self.knots, False, self.degree)
        return [(line.value(t), slopes.value(t)) for t in self.part or (self.knots[0], self.knots[-1])]

    def strip(self, far):
        rows = [[p, p + s * far] for p, s in zip(self.poles, self.slopes)]
        made = Part.BSplineSurface()
        made.buildFromPolesMultsKnots(rows, self.many, [2, 2], self.knots, [0.0, 1.0], False, False, self.degree, 1)
        if self.part is not None:
            made.segment(*self.part, 0.0, 1.0)
        return made.toShape()


def _strips(opening, kept, wall):
    """The faces beside the flat face `opening` carried on past it, one strip for each edge."""
    away, sides = _away(opening), []
    for edge in opening.Edges:
        beside = [f for f in kept if any(e.isSame(edge) for e in f.Edges)]
        if len(beside) != 1:
            raise ValueError("no one face beside the opening")  # no-tr
        sides.append(_Side(beside[0], edge))
    slopes = [s for side in sides for s in side.slopes or ()]
    if not slopes:
        raise ValueError("only flat faces")  # no-tr
    if any(s.dot(away) < LEAN * s.Length for s in slopes):
        raise ValueError("a face runs along the opening")  # no-tr
    # one length for all, in the patches' own measure, so that two strips end in one corner
    far = (PAST * wall + MORE) / min(s.dot(away) for s in slopes)
    corners = {_key(p): slope for side in sides if side.slopes for p, slope in side.ends()}
    for side in sides:
        if side.slopes is None:  # a flat neighbour: from the slope at one end to the one at the other
            a, b = (corners.get(_key(p)) for p in (side.poles[0], side.poles[-1]))
            if a is None or b is None:
                raise ValueError("a flat face beside another one")  # no-tr
            last = float(len(side.poles) - 1)
            side.slopes = [a * (1.0 - i / last) + b * (i / last) for i in range(len(side.poles))]
    return [side.strip(far) for side in sides]


def _key(point):
    return tuple(round(x / (10 * SAME)) for x in point)
