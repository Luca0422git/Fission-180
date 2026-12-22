# SPDX-License-Identifier: LGPL-2.1-or-later
"""Can a body be 3D printed as it stands: what needs support, walls thinner than two lines of
plastic, how much of it stands on the bed, and which way up needs the least support. For
check_print ("make it so I can print it without supports" had no tool that saw an overhang: twenty
vague requests, 2026-12-22). Needs FreeCAD; reads shapes, changes nothing.

An overhang is a face that looks down and lies flatter than `angle` degrees from upright; what
lies on the bed is none. A small round hole on its side, a flat ceiling held on two sides close
together (a bridge) and a narrow ledge print by themselves. So do the flanks of a thread standing
upright: 60 degrees from upright (the usual limit is 45), but the ridge comes out only a
millimetre or two (every printed jar lid; check_print said to print one on its edge for its own
thread, 2026-12-22)."""

import math

import FreeCAD as App

WAYS = (
    ("+Z", (0, 0, 1)),
    ("-Z", (0, 0, -1)),
    ("+X", (1, 0, 0)),
    ("-X", (-1, 0, 0)),
    ("+Y", (0, 1, 0)),
    ("-Y", (0, -1, 0)),
)
SMALL_HOLE = 8.0  # mm across: the roof of a hole on its side prints without support to here
LEDGE = 3.0  # mm2: less than this under one face is a rounding, not a ceiling
ON_BED = 0.05  # mm above the lowest point still lies on the bed
FIRST_LAYERS = 1.0  # mm above the bed: a rounding down here is pressed onto it
SPOTS = 40.0  # mm2 hanging free in all: small spots a printer manages
BRIDGE = 15.0  # mm: a flat ceiling held on two sides prints in the air to here
RAYS = 4000  # places a wall is measured at, over the whole body
FLANK = 60.0  # degrees from upright: the flanks of a thread print to here
FLANK_WIDE = 6.0  # mm across: a wider face that winds round is no thread's flank
THIN_AREA = 2.0  # mm2 of wall thinner than asked before it is told


class Skin:
    """A body's skin as triangles: [(face number, a, b, c, normal, area)]."""

    def __init__(self, shape):
        self.shape, self.faces, self._flanks = shape, shape.Faces, {}
        size = shape.BoundBox.DiagonalLength
        self.rows = []
        for i, face in enumerate(self.faces, start=1):
            points, corners = face.tessellate(max(0.05, min(0.5, size / 500.0)))
            for a, b, c in corners:
                a, b, c = points[a], points[b], points[c]
                normal = (b - a).cross(c - a)
                if normal.Length > 1e-9:
                    self.rows.append((i, a, b, c, normal / normal.Length, normal.Length / 2))
        if sum(a.dot(b.cross(c)) for _i, a, b, c, _n, _r in self.rows) < 0:
            self.rows = [(i, a, c, b, n * -1, r) for i, a, b, c, n, r in self.rows]

    def _flank(self, i):
        """Is this face the side of a thread's ridge: winding round, and narrow?"""
        if i not in self._flanks:
            from .. import kernel_limit

            face = self.faces[i - 1]
            self._flanks[i] = False
            try:
                if kernel_limit.winds(face):
                    around = max(e.Length for e in face.Edges)
                    whole = max(around, _middle_length(face))
                    self._flanks[i] = face.Area / whole <= FLANK_WIDE
            except Exception:
                pass
        return self._flanks[i]

    def _hole_roof(self, i):
        """A round hole narrow enough to print on its side (a rod is no hole)."""
        face = self.faces[i - 1]
        surface = face.Surface
        if surface.TypeId != "Part::GeomCylinder" or 2 * surface.Radius > SMALL_HOLE:
            return False
        u, v = face.ParameterRange[0], face.ParameterRange[2]
        out = face.valueAt(u, v) - surface.Center
        out -= surface.Axis * out.dot(surface.Axis)
        return face.normalAt(u, v).dot(out) < 0

    def _bridge(self, i, up):
        """The width of a flat ceiling that spans between two sides holding it, at most BRIDGE
        (a slot's or a small bore's roof; not a ledge, which is held on one side), else 0."""
        face = self.faces[i - 1]
        if face.Surface.TypeId != "Part::GeomPlane":
            return 0.0
        rim = []  # (point, the way out of the face there, whether material holds it)
        try:
            for edge in face.OuterWire.OrderedEdges:
                for k in range(8):
                    t = edge.FirstParameter + (k + 0.5) / 8 * (
                        edge.LastParameter - edge.FirstParameter
                    )
                    point = edge.valueAt(t)
                    out = edge.tangentAt(t).cross(up).normalize()
                    if face.isInside(point + out * 0.01, 1e-4, True):
                        out = out * -1
                    below = point + out * 0.05 - up * 0.05
                    rim.append((point, out, self.shape.isInside(below, 1e-6, True)))
        except Exception:
            return 0.0
        for _p, way, held in rim:
            if not held:
                continue
            ends = [(p.dot(way), o.dot(way), h) for p, o, h in rim if abs(o.dot(way)) > 0.9]
            if min(o for _at, o, _h in ends) > 0 or not all(h for _at, _o, h in ends):
                continue
            span = max(at for at, _o, _h in ends) - min(at for at, _o, _h in ends)
            if span <= BRIDGE:
                return span
        return 0.0

    def supports(self, up, angle):
        """(mm2 on the bed, {face number: [mm2 over nothing, a point of it]})."""
        up = App.Vector(*up).normalize()
        self.bridges = {}  # face number -> mm it spans, of the last way up asked for
        self.flanks = set()  # threads' flanks that print although they are flatter than angle
        limit = -math.sin(math.radians(angle + 1.0))  # (a slope made at that angle passes)
        steep = min(limit, -math.sin(math.radians(FLANK + 2.0)))  # (triangles round a helix)
        low = min(p.dot(up) for row in self.rows for p in row[1:4])
        bed, under = 0.0, {}
        for i, a, b, c, normal, area in self.rows:
            down = normal.dot(up)
            if down > -0.01:
                continue
            middle = (a + b + c) / 3
            high = middle.dot(up) - low
            if down < -0.999 and high < ON_BED:
                bed += area
            elif high < FIRST_LAYERS and (down > -0.97 or high < 0.1):
                continue  # (the rounded edge it stands on)
            elif down < limit:
                if down > steep and self._flank(i):
                    self.flanks.add(i)
                    continue
                row = under.setdefault(i, [0.0, middle])
                row[0] += area
        for i in list(under):
            if under[i][0] < LEDGE or self._hole_roof(i):
                del under[i]
                continue
            span = self._bridge(i, up)
            if span:
                del under[i]
                self.bridges[i] = span
        return bed, under

    def thin(self, least):
        """(mm, a point on it, mm2) of the thinnest wall under `least` mm, or None."""
        import Mesh

        mesh = Mesh.Mesh([[a, b, c] for _i, a, b, c, _n, _r in self.rows])
        if mesh.CountFacets != len(self.rows):
            return None  # (triangles it threw away: the numbers no longer fit)
        self.looked = True
        total = sum(row[5] for row in self.rows) or 1.0
        found = {}
        rays = max(300, min(RAYS, int(2e7 / len(self.rows))))  # (each ray looks at all of them)
        due = 0.0
        for _i, a, b, c, normal, area in self.rows:
            due += rays * area / total  # (small ones share a ray)
            count = min(400, int(due))
            if not count:
                continue
            due -= count
            area = count * total / rays
            for point in _spread(a, b, c, count):
                start = point - normal * 1e-3
                best = None
                for k, hit in mesh.foraminate(tuple(start), tuple(normal * -1)).items():
                    far = (start - App.Vector(*hit)).dot(normal)
                    if far > 1e-3 and (best is None or far < best[0]):
                        best = (far, k)
                # (only what lies opposite: the tip of a wedge is no wall)
                if best and best[0] < least and self.rows[best[1]][4].dot(normal) < -0.9:
                    row = found.setdefault(round(best[0], 1), [0.0, point, best[0]])
                    row[0] += area / count
        for _key, (area, point, wide) in sorted(found.items()):
            if area >= THIN_AREA:
                return wide, point, area
        return None


def _middle_length(face):
    """The length of the line that winds round in the middle of a face (a thread's edges are cut
    into turns)."""
    u0, u1, v0, v1 = face.ParameterRange
    lines = []
    for at in (
        lambda t: face.valueAt(u0 + (u1 - u0) * t, (v0 + v1) / 2),
        lambda t: face.valueAt((u0 + u1) / 2, v0 + (v1 - v0) * t),
    ):
        points = [at(k / 240) for k in range(241)]
        lines.append(sum((b - a).Length for a, b in zip(points, points[1:])))
    return max(lines)


def _spread(a, b, c, count):
    """About `count` points spread over a triangle."""
    n = max(1, int(math.ceil(math.sqrt(count))))
    for i in range(n):
        for j in range(n - i):
            u, v = (i + 1 / 3) / n, (j + 1 / 3) / n
            yield a + (b - a) * u + (c - a) * v


def best_way(skin, angle):
    """(name of the way up, mm2 needing support, mm2 on the bed) with the least support; one
    that stands on next to nothing only when all do."""
    rows = []
    for name, up in WAYS:
        bed, under = skin.supports(up, angle)
        need = sum(area for area, _p in under.values())
        rows.append((bed < 20.0, round(need), -bed, name))
    _shaky, need, bed, name = min(rows)
    return name, need, -bed
