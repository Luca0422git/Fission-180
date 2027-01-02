# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sizes a part needs to be made that its drawing does not give (no Qt).

A reader was told that only "\u23008" was missing while nothing said where the holes were or how
deep the step went (drawings through the AI connector, 2026-12-22). Looking for the numbers on the
sheet is not enough either: 40 on the sheet is the step's length, and says nothing of a hole 40
from the other end. So the places of the part are followed, each along its own axes:

  a place      a flat face, a hole's or round's middle, a corner of a slanted face
  is given     when dimensions lead to it from the part's edge: a chain of them, an ordinate, a hole
               table; a hole's depth in its note; two places as far from both edges as each other
               (a symmetrical part); holes on a circle by the circle's size

`missing(pages)` lists what is left, in words; [] for an assembly (its parts have drawings).
"""

import math
import re

import FreeCAD as App

from . import drawing
from . import drawing_core as core

# no-tr: begin (what the AI tools read)
V = App.Vector
NEAR = 0.01  # mm: the same place (a note is rounded to that)
MOST_FACES = 600  # a part with more (a modeled thread, a scan) is asked its overall sizes only


class Places:
    """The places along one axis and which of them dimensions tie together."""

    def __init__(self, low, high):
        self.low, self.high = low, high
        self.at, self.words, self.head = [], [], []
        self.measured = []  # the pairs a dimension was put between
        self.add(low, "")
        self.add(high, "")

    def find(self, value):
        for i, known in enumerate(self.at):
            if abs(known - value) < NEAR:
                return i
        return None

    def add(self, value, words):
        i = self.find(value)
        if i is None:
            self.at.append(value)
            self.words.append(words)
            self.head.append(len(self.head))
        elif words and not self.words[i]:
            self.words[i] = words

    def root(self, i):
        while self.head[i] != i:
            i = self.head[i]
        return i

    def tie(self, a, b):
        """A size from a to b is given. (A place no face has, a tangent's end, counts as well: it
        may be a link of a chain.)"""
        for value in (a, b):
            if self.find(value) is None:
                self.add(value, None)
        self.head[self.root(self.find(a))] = self.root(self.find(b))

    def tied(self, a, b):
        return self.root(self.find(a)) == self.root(self.find(b))

    def measure(self, a, b):
        self.tie(a, b)
        self.measured.append((a, b))

    def symmetrical(self):
        """A dimension between two places as far from both ends as each other gives both (two
        holes 60 apart on a part of 100). A slot in the middle, tied together by its own size,
        is not given by that: nothing says that it is in the middle."""
        for a, b in self.measured:
            if abs(a + b - self.low - self.high) < NEAR and abs(a - self.low) > NEAR:
                self.tie(a, self.low)

    def left(self):
        """[(distance from the low end, words)]: one place of each group nothing leads to."""
        groups = {}
        for i, value in enumerate(self.at):
            groups.setdefault(self.root(i), []).append((value, self.words[i]))
        mine = groups.pop(self.root(self.find(self.low)))
        out = []
        for group in groups.values():
            real = [g for g in group if g[1] is not None]
            if any(abs(value - self.high) < NEAR for value, _w in real):
                out.append((self.high - self.low, ""))
            elif real:
                # (a hole's or slot's middle before the flat it belongs with)
                value, words = min(real, key=lambda g: (g[1] == "a flat face", g[0]))
                out.append((value - self.low, words))
        return sorted(out, key=lambda o: (bool(o[1]), o[0])) if mine else []


def _part(pages):
    """(the one body the sheets show, its views) or (None, [])."""
    views = [v for page in pages for v in drawing.all_views(page)]
    bodies = {b.Name: b for v in views for b in drawing._view_sources(v) if drawing.alive(b)}
    if len(bodies) != 1:
        return None, []
    return next(iter(bodies.values())), views


def _numbers(text):
    """The numbers a text on the sheet says ("4x \u23006.60 THRU" -> 4, 6.6)."""
    import re

    # (words on a sheet, most of them the program's own, no box: 6,605 there is 6.605)
    said = str(text).replace(",", ".")
    return [float(n) for n in re.findall(r"\d+(?:\.\d+)?", said)]


class _Sheet:
    """What the sheets give: sizes (mm), numbers in texts, and pairs of model points."""

    def __init__(self, pages):
        self.rounds, self.texts, self.pairs, self.loose = [], [], [], []
        self.rows = []  # (size, direction in the design) of "8x 7.5": every such gap has it
        for page in pages:
            unit = 25.4 if drawing.units_of(page) == "in" else 1.0
            for obj in drawing.annotations(page):
                if drawing._get(obj, "Visibility", True):
                    self._read(obj, unit)

    def _read(self, obj, unit):
        from . import drawing_annot, drawing_holetable

        if obj.TypeId == drawing.DIMENSION:
            self._dimension(obj)
        elif drawing.kind(obj) == "HoleTable":
            for row in drawing.table_rows(obj):
                self.texts += [n * unit for n in _numbers(row.get("Size", ""))]
            view = drawing_holetable.view_of(obj)
            if view is not None and drawing.has_geometry(view):
                anchor = drawing_holetable.origin_of(obj)
                rows, marks, _anchor = drawing_holetable.work_out(view, anchor)
                from . import drawing_annot as annot

                origin = drawing_holetable._origin_point(view, anchor, annot.elements(view))[1]
                for _tag, u, v, _r in marks if rows else []:
                    self._pair(view, origin, (u, v), (1.0, 0.0))
                    self._pair(view, origin, (u, v), (0.0, 1.0))
        elif drawing_annot.is_annotation(obj):
            data = drawing_annot.annotation_data(obj)
            view = drawing_annot.annotation_view(obj, data)
            if data.get("kind") == "ordinate" and view is not None:
                a, b = (drawing_annot.centre_point(data[k]) for k in ("origin", "anchor"))
                way = (1.0, 0.0) if data.get("axis", "x") == "x" else (0.0, 1.0)
                self._pair(view, a, b, way)
            elif data.get("kind") in ("holenote", "leader"):
                self.texts += [n * unit for n in _numbers(drawing_annot.describe(obj))]
        elif obj.TypeId == drawing.ANNOTATION:
            self.texts += [n * unit for n in _numbers(" ".join(obj.Text))]

    def _dimension(self, dim):
        value = drawing.dimension_value(dim)
        if value is None or dim.Type.startswith("Angle") or not dim.References2D:
            return
        value = abs(value)
        if dim.Type in ("Radius", "Diameter"):
            self.rounds.append(value * (2.0 if dim.Type == "Radius" else 1.0))
            from . import drawing_annot, drawing_dim_holes

            unit = 25.4 if drawing.units_of(drawing.page_of(dim)) == "in" else 1.0
            after = drawing_annot.dimension_settings(dim)["suffix"]
            self.texts += [n * unit for n in drawing_dim_holes.depths_in(after)]
            return
        view = dim.References2D[0][0]
        if view.TypeId in (drawing.DETAIL, drawing.BROKEN) or drawing.is_isometric(view):
            self.loose.append(value)  # (its points are in a frame of its own)
            return
        try:
            p, q = dim.getLinearPoints()
        except Exception:
            self.loose.append(value)
            return
        s, turn = drawing.scale_of(view) or 1.0, drawing.rotation_of(view)
        a, b = (core.turned((e.x / s, -e.y / s), -turn) for e in (p, q))
        way = {"DistanceX": (1.0, 0.0), "DistanceY": (0.0, 1.0)}.get(dim.Type)
        if way is None:
            far = math.dist(a, b)
            if far < 1e-9:
                return
            way = ((b[0] - a[0]) / far, (b[1] - a[1]) / far)
        else:
            way = core.turned(way, -turn)
        self._pair(view, a, b, way)
        from . import drawing_annot

        counted = re.match(r"\s*(\d+) ?[x\u00d7]", drawing_annot.dimension_settings(dim)["prefix"] or "")
        if counted and int(counted.group(1)) > 1 and self.pairs:
            self.rows.append((value, self.pairs[-1][2]))

    def _pair(self, view, a, b, way):
        if a is None or b is None:
            return
        axes, middle = drawing.axes_of(view), drawing.centre_of(view)
        p, q = (V(*core.to_model(axes, middle, *e)) for e in (a, b))
        run = V(*core.v_add(core.v_mul(axes[0], way[0]), core.v_mul(axes[1], way[1])))
        self.pairs.append((p, q, run))

    def says(self, size, doubled=True, texts=True):
        near = 0.006 + 1e-4 * size
        given = self.rounds + (self.texts if texts else [])
        return any(abs(g - size) < near or (doubled and abs(2 * g - size) < near) for g in given)

    def lengths(self):
        return self.loose + self.texts


def _frame(views):
    """The part's own X, Y and Z in the design (a sheet for one part of an assembly is drawn
    square to that part)."""
    turn = next((t for t in map(drawing.part_turn, views) if t is not None), None)
    axes = [V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)]
    return [turn.multVec(a) for a in axes] if turn is not None else axes


def _whole(face):
    u0, u1, _v0, _v1 = face.ParameterRange
    return abs(u1 - u0) > math.pi + 1e-3  # (a hole cut in two halves counts as an arc's R)


def _along(axes, way):
    """The index of the axis a direction runs along, or None."""
    for i, axis in enumerate(axes):
        if abs(abs(way.dot(axis)) - way.Length) < 1e-7 * max(1.0, way.Length):
            return i
    return None


def _inside(face):
    """A round face that is a hole's (its material lies outside it)."""
    u0, u1, v0, v1 = face.ParameterRange
    u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
    point, normal = face.valueAt(u, v), face.normalAt(u, v)
    axis = V(face.Surface.Axis)
    out = point - V(face.Surface.Center)
    out = out - axis * out.dot(axis)
    return normal.dot(out) < 0


def _way(face):
    """Where a round face lies from its middle, summed over its arc: a slot's end in two pieces
    points along the slot like one in a single piece."""
    u0, u1, v0, v1 = face.ParameterRange
    axis = V(face.Surface.Axis)
    out = face.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0) - V(face.Surface.Center)
    out = out - axis * out.dot(axis)
    return out * (math.sin(abs(u1 - u0) / 2.0) / (out.Length or 1.0))


def _end_words(one, d, axis, units):
    """A slot's end as a workshop says it: the slot's centre line across it, the end's centre
    along it (both for a slanted slot)."""
    if not one["hole"]:
        return "the middle of a round end"
    way = one["way"]
    level = abs(way.dot(axis)) < 1e-3 * (way.Length or 1.0)
    what = "the centre line of" if level else "the centre of an end of"
    return "%s a slot %s wide" % (what, core.format_value(d, units))


class _Rounds:
    """The round faces of the part, as one hole or boss each."""

    def __init__(self, shape, axes):
        self.axes = axes
        self.found = {}  # (axis, places across, radius) -> {"span", "ends", "hole"}
        self.arcs = set()  # diameters of rounds that are no whole hole or boss
        for face in shape.Faces:
            if face.Surface.TypeId != "Part::GeomCylinder":
                continue
            d = round(2.0 * face.Surface.Radius, 4)
            run = _along(axes, V(face.Surface.Axis))
            if run is None:
                self.arcs.add((d, _whole(face)))
                continue
            centre = V(face.Surface.Center)
            across = tuple(round(centre.dot(axes[k]), 3) + 0.0 for k in range(3) if k != run)
            u0, u1, _v0, _v1 = face.ParameterRange
            one = self.found.setdefault(
                (run, across, d),
                {"span": 0.0, "ends": [], "hole": _inside(face), "half": False, "way": V()},
            )
            one["span"] += abs(u1 - u0)
            one["half"] |= _whole(face)
            one["way"] += _way(face)
            one["ends"] += [v.Point.dot(axes[run]) for v in face.Vertexes]

    def whole(self):
        for (run, across, d), one in self.found.items():
            if one["span"] > 2.0 * math.pi - 0.2 or one["half"]:
                yield run, across, d, dict(one, end=False)

    def placed(self):
        """Those that have a place of their own: whole ones, and the half rounds a slot ends in
        (a rounded corner has none: its two sides place it)."""
        yield from self.whole()
        for (run, across, d), one in self.found.items():
            if abs(one["span"] - math.pi) < 1e-2 and not one["half"]:
                yield run, across, d, dict(one, end=True)


def _spread(places, shape, axes, rounds, sheet, units):
    """Every place of the part, with words for it, and what follows from its round sizes."""
    on_arcs = []
    for face in shape.Faces:
        surface = face.Surface
        if surface.TypeId == "Part::GeomCylinder":
            on_arcs += [] if _whole(face) else [v.Point for v in face.Vertexes]
        if surface.TypeId != "Part::GeomPlane":
            continue
        normal = V(face.normalAt(0, 0))
        run = _along(axes, normal)
        if run is not None:
            places[run].add(face.CenterOfMass.dot(axes[run]), "a flat face")
    for face in shape.Faces:
        if face.Surface.TypeId != "Part::GeomPlane":
            continue
        normal = V(face.normalAt(0, 0))
        if _along(axes, normal) is not None or min(abs(normal.dot(a)) for a in axes) > 1e-7:
            continue  # (square to an axis: above; slanted both ways: not told)
        corners = [v.Point for v in face.Vertexes]
        corners = [p for p in corners if all((p - q).Length > 1e-3 for q in on_arcs)]
        for k, axis in enumerate(axes):
            if abs(normal.dot(axis)) < 1e-7 or not corners:
                continue
            ends = min(p.dot(axis) for p in corners), max(p.dot(axis) for p in corners)
            for end in ends:
                places[k].add(end, "a slanted face")
            if any(abs(n - (ends[1] - ends[0])) < NEAR for n in sheet.lengths()):
                places[k].tie(*ends)
    for run, across, d, one in rounds.placed():
        name = "hole" if one["hole"] else "round"
        words = "a %s%s %s" % (core.DIAMETER_SIGN, core.format_value(d, units), name)
        for k, at in zip([k for k in range(3) if k != run], across):
            places[k].add(at, _end_words(one, d, axes[k], units) if one["end"] else words)
            # (its size, which is asked for by itself, leads from its middle to its rim)
            for side in (at - d / 2.0, at + d / 2.0):
                if places[k].find(side) is not None:
                    places[k].tie(at, side)
        low, high = min(one["ends"]), max(one["ends"])
        if any(abs(n - (high - low)) < NEAR for n in sheet.texts):  # (the depth in its note)
            if places[run].find(low) is not None and places[run].find(high) is not None:
                places[run].tie(low, high)


def _bolt_circles(places, rounds, sheet):
    """Three or more equal holes evenly round another round's middle: placed by their circle."""
    groups = {}
    middles = {}
    for run, across, d, _one in rounds.whole():
        groups.setdefault((run, d), []).append(across)
        middles.setdefault(run, set()).add(across)
    out = []
    for (run, d), spots in groups.items():
        for centre in middles[run]:
            far = {round(math.dist(centre, s), 2) for s in spots}
            if len(spots) < 3 or len(far) != 1 or not min(far) > d / 2.0:
                continue
            turns = sorted(math.atan2(s[1] - centre[1], s[0] - centre[0]) for s in spots)
            gaps = [b - a for a, b in zip(turns, turns[1:] + [turns[0] + 2 * math.pi])]
            if max(gaps) - min(gaps) > 1e-2:
                continue
            circle = 2.0 * min(far)
            if not sheet.says(circle):
                out.append((circle, len(spots), d))
            for k, axis in enumerate([k for k in range(3) if k != run]):
                for spot in spots:
                    places[axis].tie(spot[k], centre[k])
            break
    return out


def missing(pages):
    """["100 along X", "15 along Y to a \u23008 hole", "\u23008", "R5"]: see the module's text."""
    from . import bodies

    pages = list(pages)
    body, views = _part(pages)
    if body is None:
        return []
    try:
        shape = bodies.global_shape(body)
    except Exception:
        shape = body.Shape
    units = drawing.units_of(pages[0])
    sheet, axes = _Sheet(pages), _frame(views)
    turned = shape.transformed(
        App.Matrix(*[c for a in axes for c in (a.x, a.y, a.z, 0)], 0, 0, 0, 1), True
    )
    box = turned.optimalBoundingBox(False)
    places = [
        Places(box.XMin, box.XMax),
        Places(box.YMin, box.YMax),
        Places(box.ZMin, box.ZMax),
    ]
    out = []
    small = len(shape.Faces) <= MOST_FACES
    rounds = _Rounds(shape, axes)
    circles = []
    if small:
        _spread(places, shape, axes, rounds, sheet, units)
        circles = _bolt_circles(places, rounds, sheet)
    for p, q, run in sheet.pairs:
        k = _along(axes, run)
        if k is not None:
            places[k].measure(p.dot(axes[k]), q.dot(axes[k]))
    for value, run in sheet.rows:  # ("8x 7.5": the fins' distance, given for all of them)
        k = _along(axes, run)
        if k is not None:
            real = sorted(a for a, w in zip(places[k].at, places[k].words) if w is not None)
            for i, a in enumerate(real):
                for b in real[i + 1 :]:
                    if abs(b - a - value) < NEAR:
                        places[k].measure(a, b)
    for k in range(3):
        total = places[k].high - places[k].low
        near = 0.006 + 1e-4 * total
        if any(abs(g - total) < near for g in sheet.lengths() + sheet.rounds):
            places[k].tie(places[k].low, places[k].high)
        for value in sheet.loose:  # (measured in a detail: whichever places are so far apart)
            real = [a for a, w in zip(places[k].at, places[k].words) if w is not None]
            for i, a in enumerate(real):
                for b in real[i + 1 :]:
                    if abs(abs(a - b) - value) < NEAR:
                        places[k].measure(a, b)
        places[k].symmetrical()
    overall, inner = [], []
    for k, name in enumerate("XYZ"):
        for distance, words in places[k].left():
            text = "%s along %s" % (core.format_value(distance, units), name)
            (inner if words else overall).append(text + (" to %s" % words if words else ""))
    out = overall + inner
    for circle, count, d in circles:
        out.append(
            "%s%s, the circle of the %d %s%s holes"
            % (
                core.DIAMETER_SIGN,
                core.format_value(circle, units),
                count,
                core.DIAMETER_SIGN,
                core.format_value(d, units),
            )
        )
    whole = {d for _run, _across, d, _one in rounds.whole()} | {d for d, w in rounds.arcs if w}
    arcs = {d for d, w in rounds.arcs if not w} | {d for _r, _a, d in rounds.found}
    for d in sorted(whole | arcs):
        if not sheet.says(d):
            sign = core.DIAMETER_SIGN if d in whole else "R"
            out.append(sign + core.format_value(d if d in whole else d / 2.0, units))
    return out
# no-tr: end
