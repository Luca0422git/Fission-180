# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which constraints and dimensions define an outline, no more and no fewer (ai-solid, round 2,
2026-12-22). Pure logic: no FreeCAD, unit tested.

An outline an AI drew (polyline, segments, lines, a path) had its corners joined and its level
sides held, but no dimensions: "2 mm thicker" first needed a dimension put on it, and that one
moved whatever was free. plan() gives what a person who knows Fusion would put on it:

  1. what is plainly meant: ends that meet joined, smoothly where they run on smoothly;
     symmetric about the sketch's axes when the whole outline is; level and upright lines;
     what lies on an axis stays on it; square corners and parallel sides of a slanted shape;
     equal radii; the equal end faces of a wall that goes round corners (its thickness);
     points at one height or side;
  2. dimensions for the rest: radii, the whole width and height, then the shortest sides
     first (a wall's thickness is a side of the outline), then what still has no place.

Every candidate is kept only when it says something the ones before it do not: its equations,
linearized at the shape as drawn, are tested against theirs (_Rank). So nothing is
over-constrained, and with every candidate tried nothing stays free. The caller lets FreeCAD's
solver confirm it, and leaves it all out when the solver disagrees.

Curves are tuples:
  ("line", (x0, y0), (x1, y1)), ("arc", (cx, cy), r, (x0, y0), (x1, y1)),
  ("circle", (cx, cy), r), ("point", (x, y)), ("fixed", (x0, y0), (x1, y1)) (a spline)
A point of a curve is (curve index, 1 start | 2 end | 3 centre); ORIGIN is the sketch's.
"""

import math

ORIGIN = (-1, 1)
AXIS_X, AXIS_Y = -1, -2  # the sketch's own axes, as FreeCAD numbers them
NEAR = 1e-6  # mm: points this near are one point, heights this near one height
ROUNDED = 5e-3  # mm: the same, for an outline whose numbers were rounded (tolerance)
MAX_CURVES = 80


class _Rank:
    """The equations kept so far as rows in reduced form; add() takes rows only when all of
    them are new."""

    TINY = 1e-6

    def __init__(self):
        self.rows = {}  # pivot variable -> {variable: factor}, the pivot's factor 1

    def _reduced(self, row, extra):
        row = dict(row)
        for table in (self.rows, extra):
            for var in [v for v in row if v in table]:
                factor = row.get(var, 0.0)
                if factor:
                    for v, f in table[var].items():
                        row[v] = row.get(v, 0.0) - factor * f
        return {v: f for v, f in row.items() if abs(f) > 1e-12}

    def add(self, rows):
        extra = {}
        for row in rows:
            size = max([abs(f) for f in row.values()] or [0.0])
            if size <= 0:
                return False
            row = self._reduced({v: f / size for v, f in row.items()}, extra)
            row = self._reduced(row, extra)
            if not row or max(abs(f) for f in row.values()) < self.TINY:
                return False
            pivot = max(row, key=lambda v: abs(row[v]))
            row = {v: f / row[pivot] for v, f in row.items()}
            _clear(extra, pivot, row)
            extra[pivot] = row
        for pivot, row in extra.items():
            _clear(self.rows, pivot, row)
            self.rows[pivot] = row
        return True


def _clear(table, pivot, row):
    """The new pivot taken out of the rows there are."""
    for other in table.values():
        factor = other.get(pivot)
        if factor:
            for v, f in row.items():
                other[v] = other.get(v, 0.0) - factor * f
            other.pop(pivot, None)


class _Outline:
    def __init__(self, curves, formulas=None, near=NEAR):
        self.curves = curves
        self.near = near
        self.even = max(1e-6, near / 5)  # (how far from smooth two curves may meet)
        self.digits = 5 if near <= NEAR else 2
        self.formulas = formulas or {}  # {(curve, point, "x" | "y" | "r"): text}
        self.values = []  # every unknown as drawn
        self.at = {}  # (curve, point) -> (variable of x, variable of y)
        self.radius = {}  # curve -> variable
        self.first = {}  # x variable of a place -> the first (curve, point) there
        self.uses = {}  # x variable -> [(curve, point)]
        places = []
        for i, curve in enumerate(curves):
            for pos, p in _points(curve):
                found = None
                if pos != 3:
                    found = next((v for q, v in places if math.dist(p, q) < self.near), None)
                if found is None:
                    found = (self._new(p[0]), self._new(p[1]))
                    if pos != 3:
                        places.append((p, found))
                    self.first[found[0]] = (i, pos)
                self.at[(i, pos)] = found
                self.uses.setdefault(found[0], []).append((i, pos))
            if curve[0] in ("arc", "circle"):
                self.radius[i] = self._new(curve[2])
        self.rank = _Rank()
        self.out = []
        for i, curve in enumerate(curves):  # (an arc's ends lie on it: FreeCAD keeps that)
            if curve[0] == "arc":
                for pos in (1, 2):
                    self.rank.add(
                        [
                            self._row(
                                lambda v, i=i, p=pos: self._off_arc(v, i, p),
                                self._vars((i, pos), (i, 3)) + [self.radius[i]],
                            )
                        ]
                    )

    def _new(self, value):
        self.values.append(float(value))
        return len(self.values) - 1

    def _vars(self, *points):
        return [v for p in points if p != ORIGIN for v in self.at[p]]

    def _xy(self, values, point):
        if point == ORIGIN:
            return 0.0, 0.0
        x, y = self.at[point]
        return values[x], values[y]

    def xy(self, point):
        return self._xy(self.values, point)

    def _off_arc(self, values, i, pos):
        (x, y), (cx, cy) = self._xy(values, (i, pos)), self._xy(values, (i, 3))
        return math.hypot(x - cx, y - cy) - values[self.radius[i]]

    def _row(self, function, variables):
        """The gradient of an equation at the shape as drawn."""
        step = 1e-4
        row = {}
        for var in set(variables):
            values = self.values
            keep = values[var]
            values[var] = keep + step
            up = function(values)
            values[var] = keep - step
            down = function(values)
            values[var] = keep
            slope = (up - down) / (2 * step)
            if abs(slope) > 1e-9:
                row[var] = slope
        return row

    def keep(self, equations, variables, item):
        """item goes into the plan when its equations are new. Returns whether it did."""
        rows = [self._row(e, variables) for e in equations]
        if not self.rank.add(rows):
            return False
        self.out.append(item)
        return True

    # -- what is plainly meant --------------------------------------------------------------------
    def joints(self):
        """Ends that meet: joined, smoothly where the curves run on smoothly."""
        for uses in list(self.uses.values()):
            for other in uses[1:]:
                a, b = uses[0], other
                smooth = self._runs_on(a, b)
                if smooth and self.keep(
                    [lambda v, a=a, b=b: self._corner(v, a, b)],
                    self._curve_vars(a[0]) + self._curve_vars(b[0]),
                    {"kind": "Tangent", "args": (a[0], a[1], b[0], b[1])},
                ):
                    continue
                self.out.append({"kind": "Coincident", "args": (a[0], a[1], b[0], b[1])})

    def _curve_vars(self, i):
        return self._vars(*[(i, pos) for pos, _p in _points(self.curves[i])])

    def _way(self, values, use):
        """The direction a curve has at one of its ends (its length left as it is)."""
        i, pos = use
        if self.curves[i][0] == "line":
            (x0, y0), (x1, y1) = self._xy(values, (i, 1)), self._xy(values, (i, 2))
            return x1 - x0, y1 - y0
        (x, y), (cx, cy) = self._xy(values, use), self._xy(values, (i, 3))
        return -(y - cy), x - cx

    def _corner(self, values, a, b):
        (ax, ay), (bx, by) = self._way(values, a), self._way(values, b)
        return (ax * by - ay * bx) / (math.hypot(ax, ay) * math.hypot(bx, by))

    def _runs_on(self, a, b):
        kinds = (self.curves[a[0]][0], self.curves[b[0]][0])
        if "arc" not in kinds or not set(kinds) <= {"arc", "line"}:
            return False  # (two lines tied tangent become one line for good)
        if abs(self._corner(self.values, a, b)) > self.even:
            return False
        # out of each curve's end: opposite ways
        ways = []
        for use in (a, b):
            x, y = self._way(self.values, use)
            sign = 1.0 if use[1] == 2 else -1.0
            size = math.hypot(x, y)
            ways.append((sign * x / size, sign * y / size))
        return ways[0][0] * ways[1][0] + ways[0][1] * ways[1][1] < 0

    def splines(self):
        for i, curve in enumerate(self.curves):
            if curve[0] == "fixed":
                variables = sorted(set(self._vars((i, 1), (i, 2))))
                fixed = [{v: 1.0} for v in variables if self.rank.add([{v: 1.0}])]
                if fixed:
                    self.out.append({"kind": "Block", "args": (i,)})

    def symmetric(self):
        """The whole outline mirrors about an axis: its pairs of points held so."""
        points = {x: self.xy(p) for x, p in self.first.items()}
        for k, axis in ((0, AXIS_Y), (1, AXIS_X)):
            if any(key[2] in ("xy"[k], "r") for key in self.formulas):
                continue
            pairs, whole = [], True
            for x, p in points.items():
                if abs(p[k]) < self.near:
                    continue
                mirrored = (-p[0], p[1]) if k == 0 else (p[0], -p[1])
                centre = self.first[x][1] == 3
                twin = next(
                    (
                        y
                        for y, q in points.items()
                        if math.dist(q, mirrored) < self.near and (self.first[y][1] == 3) == centre
                    ),
                    None,
                )
                if twin is None:
                    whole = False
                    break
                if p[k] < 0:
                    pairs.append((self.first[x], self.first[twin]))
            if not whole or not pairs or not self._curves_mirror(k):
                continue
            for a, b in pairs:
                a, b = self._on_a_line(a), self._on_a_line(b)
                if a[0] == b[0] and self.curves[a[0]][0] == "arc":
                    continue  # (FreeCAD takes a Symmetry of one arc's two ends for half of one)
                self.keep(
                    [
                        lambda v, a=a, b=b: self._xy(v, a)[k] + self._xy(v, b)[k],
                        lambda v, a=a, b=b: self._xy(v, a)[1 - k] - self._xy(v, b)[1 - k],
                    ],
                    self._vars(a, b),
                    {"kind": "Symmetric", "args": (a[0], a[1], b[0], b[1], axis)},
                )

    def _on_a_line(self, point):
        """The same place as a line's end, when a line ends there."""
        for use in self.uses[self.at[point][0]]:
            if self.curves[use[0]][0] == "line":
                return use
        return point

    def _curves_mirror(self, k):
        """Every curve has its mirror image among the curves (points alone do not say it)."""

        def key(curve, mirrored):
            def at(p):
                p = (-p[0], p[1]) if mirrored and k == 0 else (p[0], -p[1]) if mirrored else p
                return (round(p[0], self.digits) + 0.0, round(p[1], self.digits) + 0.0)

            ends = tuple(sorted(at(p) for pos, p in _points(curve) if pos != 3))
            if curve[0] in ("arc", "circle"):
                return (curve[0], ends, at(curve[1]), round(curve[2], self.digits))
            return (curve[0], ends)

        there = {key(c, False) for c in self.curves}
        return all(key(c, True) in there for c in self.curves)

    def level_lines(self):
        for i, curve in enumerate(self.curves):
            if curve[0] != "line":
                continue
            a, b = (i, 1), (i, 2)
            for k, kind in ((1, "Horizontal"), (0, "Vertical")):
                texts = {self._text(a, k), self._text(b, k)} - {None}
                if abs(curve[1][k] - curve[2][k]) < self.near and len(texts) < 2:
                    self.keep(
                        [lambda v, a=a, b=b, k=k: self._xy(v, a)[k] - self._xy(v, b)[k]],
                        self._vars(a, b),
                        {"kind": kind, "args": (i,)},
                    )

    def _text(self, point, k):
        """The formula one of a place's points was given with, or None."""
        for use in self.uses.get(self.at[point][0], [point]):
            text = self.formulas.get((use[0], use[1], "xy"[k]))
            if text:
                return text
        return None

    def _same_text(self, a, b, k):
        return self._text(a, k) == self._text(b, k)

    def slanted(self):
        """Square corners and parallel sides of what is drawn at an angle."""
        lines = [
            i
            for i, c in enumerate(self.curves)
            if c[0] == "line" and min(abs(c[1][k] - c[2][k]) for k in (0, 1)) >= self.near
        ]
        self.square = set()
        if self.formulas:
            return
        for n, a in enumerate(lines):
            for b in lines[n + 1 :]:
                share = {self.at[(a, p)][0] for p in (1, 2)} & {self.at[(b, p)][0] for p in (1, 2)}
                turn = self._corner(self.values, (a, 2), (b, 2))
                if share and abs(abs(turn) - 1) < 1e-9:
                    self.square |= {a, b}
                    self.keep(
                        [lambda v, a=a, b=b: self._dot(v, a, b)],
                        self._curve_vars(a) + self._curve_vars(b),
                        {"kind": "Perpendicular", "args": (a, b)},
                    )
                elif not share and abs(turn) < 1e-9 and {a, b} & self.square:
                    self.keep(
                        [lambda v, a=a, b=b: self._corner(v, (a, 2), (b, 2))],
                        self._curve_vars(a) + self._curve_vars(b),
                        {"kind": "Parallel", "args": (a, b)},
                    )

    def _dot(self, values, a, b):
        (ax, ay), (bx, by) = self._way(values, (a, 2)), self._way(values, (b, 2))
        return (ax * bx + ay * by) / (math.hypot(ax, ay) * math.hypot(bx, by))

    def on_axes(self):
        """What lies on the origin or on an axis stays there."""
        zero = [(x, p) for x, p in self.first.items() if max(map(abs, self.xy(p))) < self.near]
        for _x, p in zero[:1]:
            if self._text(p, 0) is None and self._text(p, 1) is None:
                self.keep(
                    [lambda v, p=p: self._xy(v, p)[0], lambda v, p=p: self._xy(v, p)[1]],
                    self._vars(p),
                    {"kind": "Coincident", "args": (p[0], p[1], ORIGIN[0], ORIGIN[1])},
                )
        for k, axis in ((0, AXIS_Y), (1, AXIS_X)):
            for p in self._ranked_places():
                if abs(self.xy(p)[k]) < self.near and self._text(p, k) is None:
                    self.keep(
                        [lambda v, p=p, k=k: self._xy(v, p)[k]],
                        self._vars(p),
                        {"kind": "PointOnObject", "args": (p[0], p[1], axis)},
                    )

    def _order(self, point):
        """0 a corner or a line's end, 1 an arc's centre, 2 where an arc runs smoothly into
        its neighbour (that place follows from the rest)."""
        if point[1] == 3:
            return 1
        uses = self.uses[self.at[point][0]]
        return 2 if len(uses) == 2 and self._runs_on(*uses) else 0

    def _ranked_places(self):
        """One (curve, point) per place, in that order."""
        return sorted(self.first.values(), key=self._order)

    def equal(self):
        """Equal radii, and the equal end faces of a wall that goes round corners."""
        if self.formulas:
            return
        arcs = [i for i in self.radius if self.curves[i][0] == "arc"]
        for n, b in enumerate(arcs):
            for a in arcs[:n]:
                if abs(self.curves[a][2] - self.curves[b][2]) < self.near:
                    self.keep(
                        [lambda v, a=a, b=b: v[self.radius[a]] - v[self.radius[b]]],
                        [self.radius[a], self.radius[b]],
                        {"kind": "Equal", "args": (a, b)},
                    )
                    break
        ends = self._end_faces()
        for n, b in enumerate(ends):
            for a in ends[:n]:
                if abs(self._length(self.values, a) - self._length(self.values, b)) < self.near:
                    self.keep(
                        [lambda v, a=a, b=b: self._length(v, a) - self._length(v, b)],
                        self._curve_vars(a) + self._curve_vars(b),
                        {"kind": "Equal", "args": (a, b)},
                    )
                    break

    def _length(self, values, i):
        return math.dist(self._xy(values, (i, 1)), self._xy(values, (i, 2)))

    def _end_faces(self):
        """Lines of a closed outline between two corners that point outwards, in an outline
        that has an inward corner too (an L, a U, a T): where its walls end."""
        n = len(self.curves)
        if n < 6 or any(c[0] != "line" for c in self.curves):
            return []
        if any(
            math.dist(c[2], self.curves[(i + 1) % n][1]) > self.near
            for i, c in enumerate(self.curves)
        ):
            return []
        turns = []
        for i in range(n):
            (ax, ay), (bx, by) = (self._way(self.values, (j, 2)) for j in ((i - 1) % n, i))
            turns.append(ax * by - ay * bx)
        area = sum(c[1][0] * c[2][1] - c[2][0] * c[1][1] for c in self.curves)
        out = [t * area > 0 for t in turns]  # (the corner before line i points outwards)
        if all(out):
            return []
        return [i for i in range(n) if out[i] and out[(i + 1) % n]]

    def same_levels(self):
        """Level sides of the outline at one height, facing the same way (the tops of a
        channel's two walls), stay at one height. Not a corner that happens to be as high as a
        side elsewhere: a pulley's web 8 thick moved the groove that also starts at 8."""
        for k, kind in ((1, "Horizontal"), (0, "Vertical")):
            heads = {}
            for _at, _run, plus, p in self._square_sides(k):
                here = self.xy(p)[k]
                same = heads.setdefault(plus, [])
                head = next(
                    (
                        h
                        for h in same
                        if abs(self.xy(h)[k] - here) < self.near and self._same_text(h, p, k)
                    ),
                    None,
                )
                if head is None:
                    same.append(p)
                    continue
                self.keep(
                    [lambda v, a=head, b=p, k=k: self._xy(v, a)[k] - self._xy(v, b)[k]],
                    self._vars(head, p),
                    {"kind": kind, "args": (head[0], head[1], p[0], p[1])},
                )

    # -- dimensions -------------------------------------------------------------------------------
    def distance(self, a, b, k, name=None, key=None):
        """The distance from point a to b along an axis (a below or left of b; from the origin:
        signed, as a rectangle's x and y)."""
        va, vb = self.xy(a)[k], self.xy(b)[k]
        if a != ORIGIN and va > vb:
            a, b, va, vb = b, a, vb, va
        if abs(vb - va) < self.near:
            return False
        item = {
            "kind": "DistanceX" if k == 0 else "DistanceY",
            "args": (a[0], a[1], b[0], b[1]),
            "value": vb - va,
            "from": va,
            "to": vb,
            "axis": "xy"[k],
            "name": name,
            "key": key,
        }
        return self.keep([lambda v: self._xy(v, b)[k] - self._xy(v, a)[k]], self._vars(a, b), item)

    def driven(self):
        """Coordinates and radii given as a parameter: a dimension from the origin each."""
        for key in sorted(self.formulas, key=str):
            i, pos, what = key
            if what == "r":
                self._radius(i, key)
            else:
                self.distance(ORIGIN, (i, pos), "xy".index(what), what, key)

    def _radius(self, i, key=None):
        circle = self.curves[i][0] == "circle"
        self.keep(
            [lambda v: v[self.radius[i]]],
            [self.radius[i]],
            {
                "kind": "Diameter" if circle else "Radius",
                "args": (i,),
                "value": self.curves[i][2] * (2 if circle else 1),
                "name": "diameter" if circle else "r",
                "key": key,
            },
        )

    def sizes(self, from_origin):
        for i in self.radius:
            self._radius(i)
        for i in sorted(getattr(self, "square", ())):
            a, b = (i, 1), (i, 2)
            self.keep(
                [lambda v, i=i: self._length(v, i)],
                self._curve_vars(i),
                {
                    "kind": "Distance",
                    "args": (a[0], a[1], b[0], b[1]),
                    "value": self._length(self.values, i),
                    "name": "side",
                },
            )
        for i in sorted(getattr(self, "square", ()))[:1]:
            x, y = self._way(self.values, (i, 2))
            self.keep(
                [lambda v: math.atan2(*reversed(self._way(v, (i, 2))))],
                self._curve_vars(i),
                {"kind": "Angle", "args": (i,), "value": math.atan2(y, x), "name": "angle"},
            )
        places = self._ranked_places()
        for k in (0, 1):
            self._flats(k)
        for k in (0, 1):
            if not from_origin:
                self._overall(k)
                self._sides(k)
            loose = [p for p in places if self.curves[p[0]][0] in ("circle", "point")]
            for p in loose:
                self.distance(ORIGIN, p, k, "xy"[k])
            if from_origin:
                for p in sorted(places, key=lambda p: abs(self.xy(p)[k])):
                    self.distance(ORIGIN, p, k, "xy"[k])
                continue
            # what still has no place: from the lowest corner, that one from the origin
            base = self._base(k)
            for p in sorted(
                places, key=lambda p: (self._order(p), abs(self.xy(p)[k] - self.xy(base)[k]))
            ):
                self.distance(base, p, k)
            self.distance(ORIGIN, base, k, "xy"[k])

    def _flats(self, k):
        """A flat across an arc (a D shaft): how far it is from the arc's centre."""
        for i, c in enumerate(self.curves):
            if c[0] != "line" or abs(c[1][k] - c[2][k]) >= self.near:
                continue
            arcs = [
                [j for j, _pos in self.uses[self.at[(i, end)][0]] if self.curves[j][0] == "arc"]
                for end in (1, 2)
            ]
            both = set(arcs[0]) & set(arcs[1])
            if both and not self._order((i, 1)) + self._order((i, 2)):
                self.distance((min(both), 3), (i, 1), k, "flat")

    def _solid_places(self, k):
        """Places that set the outline's size along an axis: line ends that are corners or on
        a line square to the axis."""
        out = []
        for x, uses in self.uses.items():
            p = self.first[x]
            if p[1] == 3 or self.curves[p[0]][0] in ("circle", "point"):
                continue
            sharp = self._order(p) == 0
            on_line = any(
                self.curves[i][0] == "line"
                and abs(self.curves[i][1][k] - self.curves[i][2][k]) < self.near
                for i, _pos in uses
            )
            if sharp or on_line:
                out.append(p)
        return out

    def _base(self, k):
        """Where the other places are measured from: the origin when the outline is on it,
        else its lowest corner."""
        places = self._solid_places(k)
        if not places:
            places = self._ranked_places()
            places = [p for p in places if self._order(p) == self._order(places[0])]
        for p in places:
            if abs(self.xy(p)[k]) < self.near:
                return p
        return min(places, key=lambda p: self.xy(p)[k])

    def _overall(self, k):
        places = self._solid_places(k)
        if len(places) < 2:
            return
        low = min(places, key=lambda p: self.xy(p)[k])
        high = max(places, key=lambda p: self.xy(p)[k])
        box = [_extent(c, k) for c in self.curves if c[0] not in ("circle", "point")]
        whole = (
            abs(min(b[0] for b in box) - self.xy(low)[k]) < self.near
            and abs(max(b[1] for b in box) - self.xy(high)[k]) < self.near
        )
        self.distance(low, high, k, ("width", "height")[k] if whole else None)

    def _sides(self, k):
        """The sides along an axis and the walls between two sides, the shortest first: what a
        person calls the thickness is one of them."""
        lines = [
            i
            for i, c in enumerate(self.curves)
            if c[0] == "line" and abs(c[1][1 - k] - c[2][1 - k]) < self.near
        ]
        # (not a side that runs smoothly into an arc: the arc's centre is measured)
        ends = [((i, 1), (i, 2)) for i in lines]
        spans = [s for s in ends if not self._order(s[0]) + self._order(s[1])] + self._walls(k)
        for a, b in sorted(spans, key=lambda s: abs(self.xy(s[0])[k] - self.xy(s[1])[k])):
            self.distance(a, b, k)
        slopes = [
            i
            for i, c in enumerate(self.curves)
            if c[0] == "line" and i not in lines and not self._order((i, 1)) + self._order((i, 2))
        ]
        for i in sorted(slopes, key=lambda i: abs(self.curves[i][1][k] - self.curves[i][2][k])):
            self.distance((i, 1), (i, 2), k)

    def _square_sides(self, k):
        """[(place along the axis, its stretch, whether the inside is on its plus side, a
        point of it)] of the straight sides square to an axis."""
        ends = [(_points(c)[0][1], _points(c)[1][1]) for c in self.curves if len(_points(c)) > 1]
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in ends)
        sides = []
        for i, c in enumerate(self.curves):
            if c[0] != "line" or abs(c[1][k] - c[2][k]) >= self.near:
                continue
            run = c[2][1 - k] - c[1][1 - k]
            plus = (run > 0) == (area > 0)  # (counter-clockwise: the inside is on the left)
            if k == 0:
                plus = not plus
            sides.append((c[1][k], sorted((c[1][1 - k], c[2][1 - k])), plus, (i, 1)))
        return sides

    def _walls(self, k):
        """[(point, point)] on two straight sides square to the axis with the outline's inside
        between them (a floor's top and bottom)."""
        sides = self._square_sides(k)
        out = []
        for low, (a0, a1), plus, p in sides:
            for high, (b0, b1), minus, q in sides:
                far = min(a1, b1) - max(a0, b0) > self.near
                if low < high - self.near and plus and not minus and far:
                    out.append((p, q))
        return out

    def named(self, prefix):
        """Names for the dimensions: <prefix>.width, .height, .r, .w1, .h1..."""
        used = {}
        singles = {"width", "height"}
        wanted = [
            item.get("name") or {"x": "w", "y": "h"}[item["axis"]]
            for item in self.out
            if "value" in item
        ]
        words = {"Equal": "equal", "Symmetric": "mirror", "PointOnObject": "axis", "Block": "fixed"}
        numbers = {}
        for item in self.out:  # (what may give way to what is asked for later: outlines.own)
            word = words.get(item["kind"])
            if item["kind"] in ("Horizontal", "Vertical") and len(item["args"]) == 4:
                word = "level"
            if item["kind"] == "Coincident" and item["args"][2:] == ORIGIN:
                word = "axis"
            if word:
                numbers[word] = numbers.get(word, 0) + 1
                item["name"] = "%s.%s%d" % (prefix, word, numbers[word])
        many = {n for n in wanted if n not in singles and (n in "wh" or wanted.count(n) > 1)}
        for item in self.out:
            if "value" not in item:
                continue
            word = item.get("name") or {"x": "w", "y": "h"}[item["axis"]]
            used[word] = used.get(word, 0) + 1
            if word in many or used[word] > 1:
                word = "%s%d" % (word, used[word])
            item["name"] = "%s.%s" % (prefix, word)


def _points(curve):
    """[(1 start | 2 end | 3 centre, (x, y))] of a curve."""
    kind = curve[0]
    if kind in ("line", "fixed"):
        return [(1, curve[1]), (2, curve[2])]
    if kind == "arc":
        return [(1, curve[3]), (2, curve[4]), (3, curve[1])]
    return [(3 if kind == "circle" else 1, curve[1])]


def _extent(curve, k):
    """(lowest, highest) of a curve along an axis, an arc's belly counted."""
    ends = [p[k] for pos, p in _points(curve) if pos != 3]
    if curve[0] == "arc":
        centre, r = curve[1], curve[2]
        a0 = math.atan2(curve[3][1] - centre[1], curve[3][0] - centre[0])
        a1 = math.atan2(curve[4][1] - centre[1], curve[4][0] - centre[0])
        while a1 <= a0 + 1e-12:
            a1 += 2 * math.pi
        for n in range(-4, 9):
            a = n * math.pi / 2
            if a0 < a < a1:
                ends.append(centre[k] + r * (math.cos(a) if k == 0 else math.sin(a)))
    return min(ends), max(ends)


def _planned(curves, formulas, measure, near):
    outline = _Outline(curves, formulas, near)
    outline.joints()
    outline.splines()
    outline.symmetric()
    outline.level_lines()
    outline.on_axes()
    outline.slanted()
    outline.equal()
    outline.same_levels()
    outline.driven()
    outline.sizes(measure == "origin" or bool(formulas))
    return outline


def tolerance(curves):
    """ROUNDED when ends of the outline meet only nearly, as numbers an AI worked out and
    rounded do (an arc's end at 2.598076, the line from it at 2.598), else NEAR."""
    ends = [p for c in curves for pos, p in _points(c) if pos != 3 and c[0] != "point"]
    for n, p in enumerate(ends):
        for q in ends[n + 1 :]:
            if NEAR < math.dist(p, q) <= ROUNDED:
                return ROUNDED
    return NEAR


def plan(curves, prefix="outline", formulas=None, measure="sizes", near=NEAR):
    """[{"kind", "args", ("value", "name", "key", "from", "to", "axis")}] that define the
    curves, in the order to add them. None: too many curves. formulas: {(curve, point, "x" |
    "y" | "r"): text} of the coordinates given as a parameter; each gets a dimension (its
    "key"). measure: "sizes" (widths, heights, wall thicknesses) or "origin" (every place from
    the sketch's axes: a profile to revolve, whose sizes are radii). near: how close two ends
    or heights are one (tolerance())."""
    if not curves or len(curves) > MAX_CURVES:
        return None
    outline = _planned(curves, formulas, measure, near)
    outline.named(prefix)
    return outline.out


def degrees_left(curves, formulas=None, measure="sizes", near=NEAR):
    """How many degrees of freedom the plan leaves (0: fully defined)."""
    outline = _planned(curves, formulas, measure, near)
    return len(outline.values) - len(outline.rank.rows)


def words(items, most=10, num=None, unit=""):
    """The dimensions in words for an answer: "side.width 107, side.h1 9 (y 0 to 9)", "arm.y1 34
    (= box_h)" for an item with the "formula" it follows. num, unit: how a length is written (a
    design in inches: "3/8", " in")."""
    num = num or _num
    said = []
    for item in items:
        if "value" not in item:
            continue
        value = item["value"]
        if item["kind"] == "Angle":
            said.append("%s %s deg" % (item["name"], _num(math.degrees(value))))
            continue
        text = "%s %s%s" % (item["name"], num(value), unit)
        tail = item["name"].rsplit(".", 1)[-1]
        told = tail[:1] == item.get("axis") and tail[1:].isdigit() and abs(item["from"]) < 1e-9
        if "axis" in item and tail not in ("width", "height", "x", "y") and not told:  # ("x1 45")
            text += " (%s %s to %s)" % (item["axis"], num(item["from"]), num(item["to"]))
        text += " (= %s)" % item["formula"] if item.get("formula") else ""
        said.append(text)
    more = len(said) - most
    return ", ".join(said[:most]) + (" and %d more (get_sketch)" % more if more > 0 else "")


def _num(value):
    return "%.6g" % (round(value, 4) + 0.0)
