# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's own loft skin: the lofts OpenCASCADE cannot make. No GUI code; the solid Loft
(loft.py) and the surface Loft (surface_geom.py) use it for

  three or more rails, and rails on a closed loft
  a closed loft along a centerline
  start points: which place of one closed profile lofts to which place of the next

Autodesk's help: a loft takes any number of rails, each touching every profile; on a closed
loft the first profile is also the last and the join is smooth. (OpenCASCADE's loft chooses
the start of every outline itself, joins a closed loft with a corner at the first profile
and knows no rails.)

How: the outlines run the same way round, are divided into pieces that belong together
(loft_skin_core.match_pieces: rails and start points meet, corner lofts to corner), and each
piece becomes one cubic B-spline face through all profiles. With rails or a centerline there
are sections between the profiles as well (Stations): the skin of the profiles alone gives
their shape, the rails or the centerline their place (loft_skin_core.Fit). Every face is
smooth (C2) both ways, and the rails run in the faces.
"""

import math

import FreeCAD as App

from . import curves
from . import loft_skin_core as core
from .loft_skin_core import SkinError
from .i18n import tr

STEP = math.radians(6.0)  # a curve gets a knot at least every 6 degrees of its turn
LONG_STEP = math.radians(5.0)  # and the loft a section every 5 degrees of a rail's turn
STATIONS = 14  # sections between two profiles, at least
MAX_STATIONS = 60
TIP_STATIONS = 30  # between a profile and the point the loft comes together in
TOUCH = 1e-3  # a rail this near (x the profile's size) touches it


def _tuple(v):
    return (v.x, v.y, v.z)


def _vec(t):
    return App.Vector(*t)


# -- one profile ------------------------------------------------------------------------------
class Profile:
    """A profile's outline (one wire, design coordinates) or its point."""

    def __init__(self, wire=None, point=None, normal=None, merge=False):
        self.point = App.Vector(point) if point is not None else None
        self.merge = merge
        self.path = None
        if self.point is not None:
            self.closed = None
            self.center = self.point
            self.normal = None
            self.size = 0.0
            return
        self.path = curves.Path(list(wire.Edges))
        self.closed = self.path.closed
        points = [_tuple(self.path.point_at(self.path.length * k / 96.0)) for k in range(96)]
        if not self.closed:
            points.append(_tuple(self.path.end))
        self.area = _area(points)
        if self.closed:
            self.center = _vec(_centroid(points, self.area))
        else:
            self.center = _vec(core.mean(points))
        if normal is not None and App.Vector(normal).Length > 1e-9:
            self.normal = App.Vector(normal)
        elif core.norm(self.area) > 1e-9 * self.path.length**2:
            self.normal = _vec(self.area)
        else:
            self.normal = None
        if self.normal is not None:
            self.normal.normalize()
        c = _tuple(self.center)
        self.size = max(core.norm(core.sub(p, c)) for p in points)
        if self.normal is not None:
            gone = max(abs(core.dot(core.sub(p, c), _tuple(self.normal))) for p in points)
            self.flat = gone < 1e-5 * max(1.0, self.size)
        else:
            self.flat = False

    def turn_over(self):
        self.path = self.path.reversed()
        self.area = core.mul(self.area, -1.0)

    def breaks(self):
        """Shares of the outline where a new side face begins: where its curves meet (merge:
        only where they meet at a corner). The seam of a circle is none."""
        path, found = self.path, []
        count = len(path.edges)
        for i in range(count):
            if i == 0 and not path.closed:
                continue
            smooth = _smooth(path.edges[i - 1], path.edges[i])
            if not smooth or (count > 1 and not self.merge):
                found.append(path.starts[i] / path.length)
        return found

    def corners(self):
        path = self.path
        return [
            path.starts[i] / path.length
            for i in range(len(path.edges))
            if (i or path.closed) and not _smooth(path.edges[i - 1], path.edges[i])
        ]

    def at(self, share):
        """(point, tangent) at a share of the way round (over 1: once round and on)."""
        if self.closed:
            share = share % 1.0
        s = share * self.path.length
        return self.path.point_at(s), self.path.tangent_at(s)

    def share_of(self, point):
        """(the share nearest `point`, how far it is)."""
        s = self.path.length_at(point)
        return s / self.path.length, (self.path.point_at(s) - point).Length


def _area(points):
    total = (0.0, 0.0, 0.0)
    base = points[0]
    for a, b in zip(points[1:], points[2:]):
        total = core.add(total, core.cross(core.sub(a, base), core.sub(b, base)))
    return core.mul(total, 0.5)


def _centroid(points, area):
    size = core.norm(area)
    if size < 1e-12:
        return core.mean(points)
    n = core.mul(area, 1.0 / size)
    base, total = points[0], (0.0, 0.0, 0.0)
    for a, b in zip(points[1:], points[2:]):
        part = 0.5 * core.dot(core.cross(core.sub(a, base), core.sub(b, base)), n)
        total = core.add(total, core.mul(core.add(core.add(a, b), base), part / 3.0))
    return core.mul(total, 1.0 / size)


def _smooth(a, b):
    try:
        ta, tb = a.tangentAt(a.LastParameter), b.tangentAt(b.FirstParameter)
        return ta.getAngle(tb) < 1e-3
    except Exception:
        return False


# -- start points --------------------------------------------------------------------------------
def start_share(profile, start):
    """The share of the outline of a start point [curve number, share of that curve], or None
    when the outline has no such curve any more."""
    if start is None or profile.path is None:
        return None
    try:
        number, along = int(start[0]), min(1.0, max(0.0, float(start[1])))
    except (TypeError, ValueError, IndexError):
        return None
    path = profile.path
    if not 0 <= number < len(path.edges):
        return None
    share = (path.starts[number] + along * path.lengths[number]) / path.length
    return share % 1.0


def start_at(profile, point):
    """The start point [curve number, share of that curve] of the place nearest `point`."""
    path = profile.path
    s = path.length_at(App.Vector(point))
    for i, (a, n) in enumerate(zip(path.starts, path.lengths)):
        if abs(s - a) < 1e-6:
            return [i, 0.0]
        if s < a + n - 1e-6:
            return [i, (s - a) / n]
    return [0, 0.0] if path.closed else [len(path.edges) - 1, 1.0]


def natural_starts(profiles):
    """The share of each closed outline that starts it without anybody's word, so that the loft
    twists least: corner to corner when every profile has as many, else the place that lies the
    same way from the middle as on the profile before. The outlines run the same way round
    (oriented). None for a point."""
    from . import surface_core

    shaped = [p for p in profiles if p.path is not None]
    corners = [p.corners() for p in shaped]
    count = len(corners[0])
    found = {}
    if count >= 3 and all(len(c) == count for c in corners):
        found[id(shaped[0])] = corners[0][0]
        before = _seen_from(shaped[0], corners[0])
        for a, b, places in zip(shaped, shaped[1:], corners[1:]):
            before = [core.turned(q, _axis(a), _axis(b)) for q in before]
            here = _seen_from(b, places)
            costs = []
            for k in range(count):
                gap = sum(core.norm(core.sub(before[i], here[(i + k) % count])) for i in range(count))
                costs.append((round(gap, 7), k))
            k = min(costs)[1]
            found[id(b)] = places[k]
            before = here[k:] + here[:k]
    else:
        sharpest = max(range(len(shaped)), key=lambda i: (len(corners[i]), -i))
        first = shaped[sharpest]
        share = corners[sharpest][0] if corners[sharpest] else 0.0
        found[id(first)] = share
        for order in (range(sharpest + 1, len(shaped)), range(sharpest - 1, -1, -1)):
            last, way = first, core.sub(_tuple(first.at(share)[0]), _tuple(first.center))
            for i in order:
                p = shaped[i]
                way = core.turned(way, _axis(last), _axis(p))
                found[id(p)] = _toward(p, way)
                last = p
    return [found.get(id(p)) for p in profiles]


def _axis(profile):
    return profile.area if core.norm(profile.area) > 1e-12 else _tuple(profile.normal)


def _seen_from(profile, shares):
    c = _tuple(profile.center)
    return [core.sub(_tuple(profile.at(s)[0]), c) for s in shares]


def _toward(profile, way):
    """The share of the outline that lies toward `way` from the profile's middle."""
    n = core.unit(_axis(profile))
    way = core.sub(way, core.mul(n, core.dot(way, n)))
    if core.norm(way) < 1e-9:
        return 0.0
    way = core.unit(way)
    side = core.cross(n, way)
    c = _tuple(profile.center)

    def angle(share):
        d = core.sub(_tuple(profile.at(share)[0]), c)
        return math.atan2(core.dot(d, side), core.dot(d, way))

    count = 180
    best = min(range(count), key=lambda k: abs(angle(k / float(count))))
    lo, hi = (best - 1) / float(count), (best + 1) / float(count)
    if (angle(lo) < 0) == (angle(hi) < 0):
        return best / float(count)
    for _i in range(50):
        mid = 0.5 * (lo + hi)
        if (angle(mid) < 0) == (angle(lo) < 0):
            lo = mid
        else:
            hi = mid
    share = (0.5 * (lo + hi)) % 1.0
    for b in profile.breaks():  # a corner this near is meant
        if abs(b - share) * profile.path.length < 1e-4 * profile.size:
            return b
    return share


def orient(profiles, ways, closed_loft=False):
    """Turn outlines over so that they all run the same way round (closed ones: seen along
    ways[k], the direction the loft goes through profile k; None: from the profile before)."""
    last = None
    for profile, way in zip(profiles, ways):
        if profile.path is None:
            continue
        if profile.closed:
            size = core.norm(profile.area)
            across = core.dot(profile.area, way) / size if way and size > 1e-12 else 0.0
            if abs(across) > 0.05:
                if across < 0:
                    profile.turn_over()
            elif last is not None and _twist(last, profile, True) < _twist(last, profile, False):
                profile.turn_over()
        elif last is not None:
            a, b = last.path, profile.path
            same = (a.start - b.start).Length + (a.end - b.end).Length
            other = (a.start - b.end).Length + (a.end - b.start).Length
            if other < same - 1e-9:
                profile.turn_over()
        last = profile


def _twist(a, b, over):
    """How far matched places of two outlines lie apart, at the best start (b turned over)."""
    n = 24
    pa = [core.sub(_tuple(a.at(k / float(n))[0]), _tuple(a.center)) for k in range(n)]
    pb = [core.sub(_tuple(b.at((-k if over else k) / float(n))[0]), _tuple(b.center)) for k in range(n)]
    return min(
        sum(core.norm(core.sub(pa[k], pb[(k + s) % n])) for k in range(n)) for s in range(n)
    )


# -- rails -------------------------------------------------------------------------------------
def _crossings(path, point, normal, lo, hi, count=16):
    """The lengths of `path` between lo and hi (past its length: round again) where it goes
    through the plane."""

    def side(s):
        return (path.point_at(s % path.length if path.closed else s) - point).dot(normal)

    found = []
    a, fa = lo, side(lo)
    if abs(fa) < 1e-9:
        found.append(a)
    for k in range(1, count + 1):
        b = lo + (hi - lo) * k / float(count)
        fb = side(b)
        if abs(fb) < 1e-9:
            found.append(b)
        elif abs(fa) >= 1e-9 and (fa < 0) != (fb < 0):
            x, y, fx, fy = a, b, fa, fb
            m = x
            for _i in range(60):  # (the Illinois rule: a secant that keeps both sides)
                m = (x * fy - y * fx) / (fy - fx)
                fm = side(m)
                if abs(fm) < 1e-11 or abs(y - x) < 1e-11:
                    break
                if (fm < 0) == (fy < 0):
                    y, fy, fx = m, fm, fx * 0.5
                else:
                    x, y, fx, fy = y, m, fy, fm
            found.append(m)
        a, fa = b, fb
    return found


def split_at_points(paths, points):
    """The rails of a loft to a point: a curve that runs up to the point and down the other
    side (two rails joined smoothly there, or one arc drawn over it) is two rails."""
    for point in points:
        found = []
        for path in paths:
            s = 0.0 if path.closed else path.length_at(point)
            on = (path.point_at(s) - point).Length < TOUCH * max(1.0, path.length)
            if on and 1e-6 * path.length < s < (1.0 - 1e-6) * path.length:
                found += [path.sub(0.0, s), path.sub(s, path.length)]
            else:
                found.append(path)
        paths = found
    return paths


class Rail:
    """A rail and where it touches every profile: `shares` on the outlines, `lengths` along the
    rail (growing; on a closed loft one more: the first profile again, once round)."""

    def __init__(self, path, profiles, number, closed_loft):
        self.path = path
        self.name = tr("Rail {number}", number=number)
        if closed_loft and not path.closed:
            raise SkinError(
                tr("{rail} is open. The rails of a closed loft go all the way round: each one must be "
                "a closed curve through every profile (or clear Closed).", rail=self.name)
            )
        self._touch(profiles)
        if not self._in_order(closed_loft):
            self.path = path.reversed()
            self._touch(profiles)
            if not self._in_order(closed_loft):
                raise SkinError(
                    tr("{rail} must go through the profiles in their order, from the first to the "
                    "last.", rail=self.name)
                )

    def _touch(self, profiles):
        self.shares, self.points, self.lengths = [], [], []
        wire = self.path.wire()
        for i, p in enumerate(profiles):
            if p.path is None:  # a point the loft comes together in: the rail runs into it
                s = self.path.length_at(p.point)
                if (self.path.point_at(s) - p.point).Length > TOUCH * max(1.0, self.path.length):
                    raise SkinError(
                        tr("{rail} does not reach the point of the loft. A rail must run through every "
                        "profile.", rail=self.name)
                    )
                self.points.append(p.point)
                self.lengths.append(s)
                continue
            try:
                gap, pairs, _info = wire.distToShape(p.path.wire())
            except Exception:
                gap, pairs = float("inf"), []
            if not pairs or gap > TOUCH * max(1.0, p.size):
                raise SkinError(
                    tr("{rail} does not touch profile {profile}. A rail must run through every profile.", rail=self.name, profile=i + 1)
                )
            share, _off = p.share_of(pairs[0][1])
            for b in p.breaks():
                if abs(b - share) * p.path.length < TOUCH:
                    share = b
            self.shares.append(share)
            self.points.append(p.at(share)[0])
            self.lengths.append(self.path.length_at(pairs[0][0]))

    def _in_order(self, closed_loft):
        lengths = list(self.lengths)
        if closed_loft:
            total = self.path.length
            lengths = [(x - lengths[0]) % total for x in lengths] + [total]
        if any(b - a < 1e-6 for a, b in zip(lengths, lengths[1:])):
            return False
        if closed_loft:
            self.lengths = [self.lengths[0] + x for x in lengths]
        return True

    def point(self, s):
        return self.path.point_at(s % self.path.length if self.path.closed else s)

    def tangent(self, s):
        return self.path.tangent_at(s % self.path.length if self.path.closed else s)

    def turn(self, a, b):
        """How far (radians) the rail turns between two lengths."""
        ts = [self.tangent(a + (b - a) * k / 32.0) for k in range(33)]
        return sum(_angle(x, y) for x, y in zip(ts, ts[1:]))


def _angle(a, b):
    try:
        return a.getAngle(b)
    except Exception:
        return 0.0


# -- the skin -----------------------------------------------------------------------------------
class Skin:
    """The outlines of the profiles as rows of control points that belong together."""

    def __init__(self, profiles, anchors, names, bending=False):
        """anchors[k]: a share of every profile (rail k, or the start point)."""
        shaped = [p for p in profiles if p.path is not None]
        self.profiles = profiles
        self.closed = shaped[0].closed
        outlines = [
            core.Outline(p.breaks(), [a[i] for a in anchors], self.closed)
            for i, p in enumerate(shaped)
        ]
        self.pieces = core.match_pieces(outlines, names)
        self.knots = []
        for piece in self.pieces:
            self.knots.append(self._places(piece, shaped, bending))
        rows = iter(self._row(i, p) for i, p in enumerate(shaped))
        count = sum(len(k) + 2 for k in self.knots)
        self.rows = [
            [_tuple(p.point)] * count if p.path is None else next(rows) for p in profiles
        ]
        self.places = self._along(outlines)

    @staticmethod
    def _places(piece, shaped, bending):
        """The knots along a piece: its nodes, and enough between them for its curves."""
        xs = [x for x, _s in piece.nodes]
        out = [xs[0]]
        inside = len(xs) > 2
        for (a, sa), (b, sb) in zip(piece.nodes, piece.nodes[1:]):
            count = 8 if (inside or bending) else 1
            for i, p in enumerate(shaped):
                ts = [p.at(sa[i] + (sb[i] - sa[i]) * (k + 0.5) / 32.0)[1] for k in range(32)]
                turn = sum(_angle(x, y) for x, y in zip(ts, ts[1:]))
                if turn > 1e-6:
                    count = max(count, 12, int(math.ceil(turn / STEP)))
            count = min(count, 240)
            out += [a + (b - a) * k / float(count) for k in range(1, count)] + [b]
        return out

    def _row(self, index, profile):
        row = []
        for piece, knots in zip(self.pieces, self.knots):
            way = core.share_map(piece.nodes, index)
            points, slopes = [], []
            for x in knots:
                share = way.at(x)[0]
                points.append(_tuple(profile.at(share)[0]))
            length = profile.path.length
            for x, inward in ((0.0, 1e-9), (1.0, -1e-9)):
                share = way.at(x)[0]
                tangent = profile.at(share + inward)[1]
                slopes.append(core.mul(_tuple(tangent), way.at(x, 1)[0] * length))
            if piece.ring:
                slopes[1] = slopes[0]
                points[-1] = points[0]
            row += core.poles_of(core.Spline(knots, points, tuple(slopes)))
        return row

    def _along(self, outlines):
        """[(where piece k starts, where it ends)] as shares of the whole outline."""
        found = []
        for piece in self.pieces:
            lo = core.mean([(s,) for s in piece.nodes[0][1]])[0]
            hi = core.mean([(s,) for s in piece.nodes[-1][1]])[0]
            found.append((lo, hi))
        base = found[0][0]
        return [(a - base, b - base) for a, b in found]

    def place_of(self, rail):
        """(where rail k runs along the outline 0..1, is it a corner)."""
        for piece, (lo, hi) in zip(self.pieces, self.places):
            if rail in piece.rails:
                x = piece.rails[rail]
                edge = (x < core.SAME or x > 1.0 - core.SAME) and not piece.ring
                return lo + (hi - lo) * x, edge
        raise SkinError("internal: a rail beside the profile")  # no-tr

    def leftover_row(self, leftover):
        row = []
        for knots, piece, (lo, hi) in zip(self.knots, self.pieces, self.places):
            size = hi - lo
            values = [
                leftover.at(lo + size * x, before=k == len(knots) - 1) for k, x in enumerate(knots)
            ]
            slopes = (
                core.mul(leftover.at(lo, 1), size),
                core.mul(leftover.at(hi, 1, before=True), size),
            )
            row += core.poles_of(core.Spline(knots, values, slopes))
        return row


# -- the sections between the profiles -------------------------------------------------------------
class Section:
    """A row of the loft: its place along it (v), its control points, the profile it is."""

    def __init__(self, v, poles, profile=None):
        self.v = v
        self.poles = poles
        self.profile = profile


def _base(vs, rows, closed):
    """The skin of the profiles alone: a Spline of whole rows (each one long tuple)."""
    flat = [tuple(c for p in row for c in p) for row in rows]
    return core.Spline(vs, flat, "periodic" if closed else None)


def _unflat(line):
    return [line[i : i + 3] for i in range(0, len(line), 3)]


def rail_sections(profiles, skin, rails, closed):
    """The profiles and, between each two, the sections that touch every rail."""
    count = len(profiles)
    spans = count if closed else count - 1
    vs = [0.0]
    for i in range(spans):
        vs.append(vs[-1] + sum(r.lengths[i + 1] - r.lengths[i] for r in rails) / len(rails))
    order = [i % count for i in range(spans + 1)]
    rows = [skin.rows[i] for i in order]
    touch = [[_tuple(r.points[i]) for r in rails] for i in order]
    normals = [_way(profiles, rails, i) for i in order]
    middles = [_tuple(profiles[i].center) for i in order]
    turns = [
        core.Turn(normals[i], normals[i + 1], middles[i], middles[i + 1]) for i in range(spans)
    ]
    # Every profile as it looks from its own middle, turned back to the first: what changes
    # from one to the next is their shape alone, and it changes smoothly.
    seen = []
    for i in range(spans + 1):
        line = [core.sub(p, middles[i]) for p in rows[i] + touch[i]]
        for turn in reversed(turns[:i]):
            line = [turn.vector(p, -1.0) for p in line]
        seen.append(line)
    again = closed and max(core.norm(core.sub(a, b)) for a, b in zip(seen[0], seen[-1])) < 1e-6
    base = _base(vs, seen, again)
    where = [skin.place_of(k) for k in range(len(rails))]
    in_line = len(rails) > 2 and any(core.on_one_line(t, n) for t, n in zip(touch, normals))
    sections = []
    for i, turn in enumerate(turns):
        sections.append(Section(vs[i], rows[i], i))
        bend = max(r.turn(r.lengths[i], r.lengths[i + 1]) for r in rails)
        extra = min(MAX_STATIONS, max(STATIONS, int(math.ceil(bend / LONG_STEP)) - 1))
        tip = profiles[order[i]].path is None or profiles[order[i + 1]].path is None
        if tip:
            extra = max(extra, TIP_STATIONS)
        ts = [k / float(extra + 1) for k in range(1, extra + 1)]
        if tip:
            ts = [_tip_share(rails[0], i, t, turn) for t in ts]
        # One way for the whole span: sections some of which stand in their plane and some at a
        # share of the rails' lengths went back and forth, and the loft rippled.
        level = all(
            abs(core.dot(core.sub(p, middles[j]), normals[j])) < TOUCH * max(1.0, size)
            for j in (i, i + 1)
            for size in (profiles[order[j]].size,)
            for p in touch[j]
        )
        cuts = [_plane_cuts(rails, i, turn.middle(t), turn.normal(t)) for t in ts] if level else []
        if level and None not in cuts:
            more, cuts = _filled(rails, i, turn, ts, cuts)
            ts = ts if None in cuts else more
        if not level or None in cuts:
            cuts = [[r.lengths[i] + (r.lengths[i + 1] - r.lengths[i]) * t for r in rails] for t in ts]
        for t, places in zip(ts, cuts):
            middle, normal = turn.middle(t), turn.normal(t)
            there = [_tuple(r.point(s)) for r, s in zip(rails, places)]
            along = sum(s - r.lengths[i] for r, s in zip(rails, places)) / len(rails)
            line = _unflat(base.at(vs[i] + along))
            for before in turns[:i]:
                line = [before.vector(p, 1.0) for p in line]
            line = [core.add(middle, turn.vector(p, t)) for p in line]
            poles, here = line[: -len(rails)], line[-len(rails) :]
            fit = core.Fit(here, there, normal, in_line, even=tip)
            moved = [fit.apply(p) for p in poles]
            if len(rails) > 2:
                left = core.Leftover(
                    [w[0] for w in where], [w[1] for w in where], fit.left, skin.closed
                )
                if not left.none:
                    moved = [core.add(p, d) for p, d in zip(moved, skin.leftover_row(left))]
            # (spaced by the rails' own length: an even course keeps the faces close to them)
            sections.append(Section(vs[i] + along, moved))
    sections.append(Section(vs[-1], rows[-1], order[-1]))
    return sections


def _tip_share(rail, i, share, turn):
    """Where between a profile and a point the section stands that a rail meets at `share` of
    its own length: a dome's rails run almost level at its top, and sections evenly spaced in
    height would leave the top out."""
    if turn.axis is not None:
        return share
    a, b = rail.lengths[i], rail.lengths[i + 1]
    whole = core.dot(core.sub(turn.c1, turn.c0), turn.n0)
    at = core.dot(core.sub(_tuple(rail.point(a + (b - a) * share)), turn.c0), turn.n0)
    t = at / whole if abs(whole) > 1e-9 else share
    return t if 1e-4 < t < 1.0 - 1e-6 else share


def _way(profiles, rails, index):
    """The profile's normal, on the side the loft goes to. A point: the way the rails come in
    together, or (they meet from all sides, as on a dome) the profile's beside it."""
    profile = profiles[index]
    way = App.Vector()
    if profile.path is None:
        for r in rails:
            way += r.tangent(r.lengths[index])
        if way.Length > 0.9 * len(rails):
            return _tuple(way.normalize())
        return _way(profiles, rails, 1 if index == 0 else index - 1)
    for r in rails:
        way += r.tangent(r.lengths[index])
    n = profile.normal if profile.normal is not None else way
    return _tuple(n if n.dot(way) >= 0 else n * -1.0)


def _filled(rails, i, turn, ts, cuts):
    """More sections where a rail runs a long way between two of them (its end lies almost along
    the profile's plane): the loft left the rail by 0.14 mm there."""
    ends = [r.lengths[i] for r in rails], [r.lengths[i + 1] for r in rails]
    most = [2.0 * (b - a) / (len(ts) + 1) for a, b in zip(*ends)]
    ts, rows = [0.0] + list(ts) + [1.0], [ends[0]] + list(cuts) + [ends[1]]
    k = 0
    while k < len(ts) - 1 and len(ts) < 2 * MAX_STATIONS:
        wide = any(b - a > m for a, b, m in zip(rows[k], rows[k + 1], most))
        if not wide:
            k += 1
            continue
        if ts[k + 1] - ts[k] < 1e-3:  # (the planes cross the rail twice there: no plane stands
            return ts[1:-1], [None]  # between, so the sections go by the rails' lengths)
        t = (ts[k] + ts[k + 1]) / 2.0
        ts.insert(k + 1, t)
        rows.insert(k + 1, _plane_cuts(rails, i, turn.middle(t), turn.normal(t)))
        if rows[k + 1] is None:
            break
    return ts[1:-1], rows[1:-1] if k >= len(ts) - 1 else [None]


def _plane_cuts(rails, i, middle, normal):
    """Where the plane of a section of span i cuts every rail (lengths along them), or None when
    a rail does not cross it once."""
    at, n = _vec(middle), _vec(normal)
    found = []
    for r in rails:
        a, b = r.lengths[i], r.lengths[i + 1]
        cuts = _crossings(r.path, at, n, a, b)
        if len(cuts) != 1 or not a + 1e-9 < cuts[0] < b - 1e-9:
            return None
        found.append(cuts[0])
    return found


def centerline_sections(profiles, skin, line, closed):
    """The profiles carried along the centerline, each at its angle to the line, changing from
    one into the next. A closed loft's line is closed too."""
    lengths = line_places(profiles, line, closed)
    line = lengths.pop()
    spans = len(profiles) if closed else len(profiles) - 1
    total = lengths[-1] - lengths[0]
    counts = []
    for i in range(spans):
        ts = [line.tangent_at(_round(line, lengths[i] + (lengths[i + 1] - lengths[i]) * k / 32.0)) for k in range(33)]
        turn = sum(_angle(a, b) for a, b in zip(ts, ts[1:]))
        counts.append(min(MAX_STATIONS, max(STATIONS, int(math.ceil(turn / LONG_STEP)) - 1)))
    places = []  # (length, profile or None)
    for i in range(spans):
        a, b = lengths[i], lengths[i + 1]
        places.append((a, i))
        places += [(a + (b - a) * k / float(counts[i] + 1), None) for k in range(1, counts[i] + 1)]
    places.append((lengths[-1], 0 if closed else len(profiles) - 1))
    frames = _frames(line, [s for s, _p in places], closed)
    at_profile = [k for k, (_s, p) in enumerate(places) if p is not None]
    local = []
    for k in at_profile:
        row = skin.rows[places[k][1]]
        local.append([_into(frames[k], p) for p in row])
    base = _base([places[k][0] for k in at_profile], local, closed)
    sections = []
    for (s, index), frame in zip(places, frames):
        if index is not None:
            poles = skin.rows[index]
        else:
            poles = [_out_of(frame, q) for q in _unflat(base.at(s))]
        sections.append(Section((s - lengths[0]) / max(total, 1e-12), poles, index))
    return sections


def _round(line, s):
    return s % line.length if line.closed else min(max(s, 0.0), line.length)


def line_places(profiles, line, closed):
    """The lengths along the centerline where the profiles stand (on a closed loft the first
    again at the end), then the line, turned round when it ran against the profiles."""
    if closed and not line.closed:
        raise SkinError(
            tr("The centerline is open. A closed loft goes all the way round: its centerline must "
            "be a closed curve through the profiles (or clear Closed).")
        )
    for way in (line, line.reversed()):
        lengths = []
        for p in profiles:
            cuts = []
            if p.path is not None and p.flat:
                cuts = _crossings(way, p.center, p.normal, 0.0, way.length, 200)
            if not cuts:
                cuts = [way.length_at(p.center)]
            lengths.append(min(cuts, key=lambda s: (way.point_at(s) - p.center).Length))
        if closed:
            total = way.length
            lengths = [(x - lengths[0]) % total for x in lengths] + [total]
        if all(b - a > 1e-6 for a, b in zip(lengths, lengths[1:])):
            if closed:
                first = min(
                    _crossings(way, profiles[0].center, profiles[0].normal, 0.0, way.length, 200)
                    or [way.length_at(profiles[0].center)],
                    key=lambda s: (way.point_at(s) - profiles[0].center).Length,
                )
                lengths = [first + x for x in lengths]
            return lengths + [way]
    raise SkinError(
        tr("The centerline must go through the profiles in their order, from the first to the last.")
    )


def _frames(line, lengths, closed):
    """(point, tangent, side, up) at each length, turning no more about the line than it must
    (on a closed line: what is left over once round is spread along it)."""
    fine = []  # small steps between the wanted places
    wanted = []
    for a, b in zip(lengths, lengths[1:]):
        wanted.append(len(fine))
        fine += [a + (b - a) * k / 4.0 for k in range(4)]
    wanted.append(len(fine))
    fine.append(lengths[-1])
    spots = [line.point_at(_round(line, s)) for s in fine]
    tangents = [line.tangent_at(_round(line, s)) for s in fine]
    side = core.basis(_tuple(tangents[0]))[0]
    sides = [side]
    for k in range(1, len(fine)):  # double reflection (Wang and others, 2008)
        move = core.sub(_tuple(spots[k]), _tuple(spots[k - 1]))
        c = core.dot(move, move)
        t0, t1 = _tuple(tangents[k - 1]), _tuple(tangents[k])
        if c > 1e-18:
            side = core.sub(side, core.mul(move, 2.0 * core.dot(move, side) / c))
            t0 = core.sub(t0, core.mul(move, 2.0 * core.dot(move, t0) / c))
        gap = core.sub(t1, t0)
        c = core.dot(gap, gap)
        if c > 1e-18:
            side = core.sub(side, core.mul(gap, 2.0 * core.dot(gap, side) / c))
        side = core.unit(core.sub(side, core.mul(t1, core.dot(side, t1))))
        sides.append(side)
    if closed:
        t = _tuple(tangents[-1])
        off = math.atan2(
            core.dot(core.cross(sides[-1], sides[0]), t), core.dot(sides[-1], sides[0])
        )
        for k, s in enumerate(fine):
            a = off * (s - fine[0]) / (fine[-1] - fine[0])
            t = _tuple(tangents[k])
            sides[k] = core.add(
                core.mul(sides[k], math.cos(a)), core.mul(core.cross(t, sides[k]), math.sin(a))
            )
    return [
        (_tuple(spots[k]), _tuple(tangents[k]), sides[k], core.cross(_tuple(tangents[k]), sides[k]))
        for k in wanted
    ]


def _into(frame, p):
    d = core.sub(p, frame[0])
    return (core.dot(d, frame[1]), core.dot(d, frame[2]), core.dot(d, frame[3]))


def _out_of(frame, q):
    p = frame[0]
    for axis, k in zip(frame[1:], q):
        p = core.add(p, core.mul(axis, k))
    return p


# -- the faces ---------------------------------------------------------------------------------
def _columns(sections, closed, ends):
    """The control points of the loft, one row per control row: (knots, rows). ends: the end
    conditions (loft_ends._end_rule of the first and the last profile), or None."""
    vs = [s.v for s in sections]
    lo, size = vs[0], vs[-1] - vs[0]
    vs = [(v - lo) / size for v in vs]
    vs[-1] = 1.0
    flat = [tuple(c for p in s.poles for c in p) for s in sections]
    if closed and ends is None:
        spline = core.Spline(vs, flat, "periodic")
        return vs, [_unflat(r) for r in core.poles_of(spline)]
    slopes = [None, None]
    if len(sections) > sum(1 for s in sections if s.profile is not None):
        # sections between the profiles: the loft leaves its ends as they say it goes on
        slopes[0] = core.end_slope(vs, flat)
        slopes[1] = core.end_slope(vs[::-1], flat[::-1])
    if ends is not None:
        data = [[_vec(p) for p in s.poles] for s in sections]
        weights = [[1.0] * len(s.poles) for s in sections]
        rules = [ends[0](data, weights), ends[1](data, weights)]
        if any(rule[0] == "d2" for rule in rules):
            return _with_curvature(vs, flat, rules, slopes)
        for k, rule in enumerate(rules):
            if rule[0] == "d1":
                slopes[k] = _three(rule[1])
    spline = core.Spline(vs, flat, tuple(slopes))
    return vs, [_unflat(r) for r in core.poles_of(spline)]


def _three(line):
    """x, y, z of a row of x, y, z, weight."""
    return tuple(c for i, c in enumerate(line) if i % 4 != 3)


def _with_curvature(vs, flat, rules, slopes):
    from . import loft_ends_core

    ends = []
    for rule, slope in zip(rules, slopes):
        if rule[0] == "free":
            ends.append(("d1", slope) if slope is not None else rule)
        else:
            ends.append((rule[0],) + tuple(_three(x) for x in rule[1:]))
    knots, controls = loft_ends_core.interpolate(vs, flat, ends[0], ends[1])
    values, _mults = loft_ends_core.knots_and_mults(knots)
    return values, [_unflat(c) for c in controls]


def _face(us, vs, poles):
    """poles[i][j]: i along the outline, j along the loft."""
    import Part

    surface = Part.BSplineSurface()
    surface.buildFromPolesMultsKnots(
        [[_vec(p) for p in line] for line in poles],
        [4] + [1] * (len(us) - 2) + [4],
        [4] + [1] * (len(vs) - 2) + [4],
        us,
        vs,
        False,
        False,
        3,
        3,
    )
    return surface


def build(profiles, sections, skin, closed, ends=None, solid=True):
    """The loft through the sections: a solid, or its open side faces."""
    import Part

    vs, rows = _columns(sections, closed, ends)
    surfaces, k = [], 0
    for knots in skin.knots:
        n = len(knots) + 2
        surfaces.append(_face(knots, vs, [[row[k + i] for row in rows] for i in range(n)]))
        k += n
    faces = [Part.Face(s) for s in surfaces]
    if not solid:
        return _sewn(faces)
    if not closed:
        for end, profile in ((0.0, profiles[0]), (1.0, profiles[-1])):
            if profile.path is not None:
                edges = [s.vIso(end).toShape() for s in surfaces]
                try:
                    faces.append(Part.Face(Part.Wire(edges)))
                except Exception:
                    raise SkinError(tr("The end profiles of a solid loft must be flat."))
    return _solid(faces)


def _sewn(faces):
    import Part

    if len(faces) == 1:
        return faces[0]
    made = Part.makeCompound(faces)
    made.sewShape(1e-6)
    return made


def _solid(faces):
    import Part

    from . import shell_solid

    made = Part.makeCompound(faces)
    made.sewShape(1e-5)
    if len(made.Shells) != 1 or not made.Shells[0].isClosed():
        if len(faces) == 1 and len(made.Faces) == 1:
            shell = Part.makeShell(made.Faces)
        else:
            raise SkinError(tr("The loft does not close into a solid. Check the profiles."))
    else:
        shell = made.Shells[0]
    solid = shell_solid.solid_of(shell)
    if solid is None or solid.isNull() or not solid.isValid():
        raise SkinError(
            tr("The loft runs into itself. Check that the rails do not cross, and that the profiles "
            "stand in their order.")
        )
    return solid


def loft(profiles, rails=None, centerline=None, starts=None, closed=False, ends=None, solid=True):
    """profiles: Profile, in loft order; rails: curves.Path each; centerline: a curves.Path;
    starts: per profile a start point [curve number, share of it] or None; ends: the two end
    rules, or a function giving them."""
    rails = list(rails or [])
    shaped = [p for p in profiles if p.path is not None]
    if len({p.closed for p in shaped}) > 1:
        raise SkinError(tr("Loft open curves with open curves, closed with closed."))
    if closed and len(shaped) != len(profiles):
        raise SkinError(tr("A closed loft goes round through profiles with an area, not a point."))
    if centerline is None and not rails:
        ways = _chords(profiles, closed)
    elif centerline is not None:
        lengths = line_places(profiles, centerline, closed)
        centerline = lengths.pop()
        ways = [
            _tuple(centerline.tangent_at(_round(centerline, s)))
            for s, _p in zip(lengths, profiles)
        ]
    else:
        touched = [Rail(r, profiles, k + 1, closed) for k, r in enumerate(rails)]
        ways = []
        for i in range(len(profiles)):
            way = App.Vector()
            for r in touched:
                way += r.tangent(r.lengths[i])
            ways.append(_tuple(way))
    given = [start_share(p, s) for p, s in zip(profiles, starts or [None] * len(profiles))]
    spots = [p.at(g)[0] if g is not None else None for p, g in zip(profiles, given)]
    orient(profiles, ways, closed)
    anchors, names = [], []
    if rails:
        touched = [Rail(r, profiles, k + 1, closed) for k, r in enumerate(rails)]
        anchors = [list(r.shares) for r in touched]
        names = ["rails"] * len(anchors)
    if shaped[0].closed and (any(s is not None for s in spots) or not anchors):
        natural = natural_starts(profiles)
        wanted = [
            p.share_of(s)[0] if s is not None else n
            for p, s, n in zip(profiles, spots, natural)
            if p.path is not None
        ]
        if any(s is not None for s in spots) or not anchors:
            if not _repeats(anchors, wanted):
                anchors.append(wanted)
                names.append("starts")
    skin = Skin(profiles, anchors, names, bending=len(rails) > 2)
    if rails:
        sections = rail_sections(profiles, skin, touched, closed)
    elif centerline is not None:
        sections = centerline_sections(profiles, skin, centerline, closed)
    else:
        vs = [0.0]
        line = profiles + profiles[:1] if closed else profiles
        for a, b in zip(line, line[1:]):
            vs.append(vs[-1] + max((b.center - a.center).Length, 1e-9))
        rows = skin.rows + skin.rows[:1] if closed else skin.rows
        sections = [
            Section(v, row, i % len(profiles)) for i, (v, row) in enumerate(zip(vs, rows))
        ]
    return build(profiles, sections, skin, closed, ends, solid)


def _repeats(anchors, wanted):
    """The start points sit on a rail already on every profile."""
    return any(all(core._apart(a, w, True) < 1e-6 for a, w in zip(row, wanted)) for row in anchors)


def _chords(profiles, closed):
    count = len(profiles)
    ways = []
    for i in range(count):
        a = profiles[i - 1] if (i or closed) else profiles[0]
        b = profiles[(i + 1) % count] if (i < count - 1 or closed) else profiles[-1]
        ways.append(_tuple(b.center - a.center))
    return ways


def natural_places(profiles, closed=False):
    """Where the start point of every closed profile is when nobody moved it (points, None for
    a point): the dots the dialogs show."""
    orient(profiles, _chords(profiles, closed), closed)
    if any(p.path is not None and not p.closed for p in profiles):
        return [None] * len(profiles)
    return [
        p.at(s)[0] if s is not None else None for p, s in zip(profiles, natural_starts(profiles))
    ]
