# SPDX-License-Identifier: LGPL-2.1-or-later
"""import("logo.svg") and import("plate.dxf") in a Partdown sketch: the outlines of a drawing file.

check() reads the file while the plan is made and leaves its curves in the shape, in mm, so that a sketch can follow its
parameters without the file. outlines() makes the outlines of what is filled, or of what the closed lines enclose. Each
curve is cut where it meets another one, and what has the area on one side only is kept: the curves stay the exact ones
of the file. Only the cutting needs FreeCAD, and only where curves meet."""

import json
import math

from . import drawn, dxf_shapes, svg_colors, svg_shapes
from .shapes import Arc, Cubic, Line, _crossing, _rows
from .strokes import turned
from .telling import listed
from .text import Trouble, near, unknown
from .values import number
from ..i18n import tfmt, tjoin, tr, trn

ENDINGS = (".svg", ".dxf")
MOST = 2000  # lines and curves in one import (more than 4000 in a sketch are too many for Fission's areas)
ROOM = 100.0  # mm: a drawing is this large while its outlines are worked out, whatever its size
NEAR = 2e-2  # curves of different outlines that come closer than this may meet
COARSE = 5e-3  # how far a chord may lie beside its curve where that is asked
SAME = 2e-3  # curves this close lie on each other: files round their numbers, and slits of that width are none
KINDS = {  # how many of them -> that in words
    "text": lambda n: trn("{n} text", "{n} texts", n),
    "image": lambda n: trn("{n} image", "{n} images", n),
    "hidden": lambda n: trn("{n} hidden shape", "{n} hidden shapes", n),
    "foreignObject": lambda n: trn("{n} block of web text", "{n} blocks of web text", n),
    "elsewhere": lambda n: trn("{n} part of another file", "{n} parts of another file", n),
    "other": lambda n: trn("{n} shape of an unknown kind or size", "{n} shapes of an unknown kind or size", n),
    "faint": lambda n: trn("{n} shape that hardly shows", "{n} shapes that hardly show", n),
    "lines": lambda n: trn("{n} line without a fill", "{n} lines without a fill", n),
    "fills": lambda n: trn("{n} shape without a line", "{n} shapes without a line", n),
    "open": lambda n: trn("{n} line that is not closed", "{n} lines that are not closed", n),
    "twice": lambda n: trn("{n} line that is drawn twice", "{n} lines that are drawn twice", n),
    "dashed": lambda n: trn("{n} line with gaps (dashed)", "{n} lines with gaps (dashed)", n),
    "tilted": lambda n: trn("{n} curve that does not lie flat", "{n} curves that do not lie flat", n),
    "dimensions": lambda n: trn("{n} dimension or leader", "{n} dimensions or leaders", n),
}

_made = {}  # what check() left in a shape -> (its outlines in mm, the box of the whole)


# ---- while the plan is made


def check(shape, name, data):
    """Puts what is needed of the file into the shape; what is worth telling. Trouble when it cannot be done."""
    given = [word for word in ("width", "height", "scale") if word in shape]
    if len(given) > 1:
        raise Trouble(tr("import() takes one of width:, height: and scale:, not {options}.", options=listed([w + ":" for w in given])))
    if given and number(shape[given[0]]) <= 0:
        raise Trouble(tr("import: {option} has to be larger than 0.", option=given[0]))
    try:
        told, said = (_of_dxf if name.lower().endswith(".dxf") else _of_svg)(shape, data)
    except Trouble as trouble:
        reason = trouble.reason
        raise Trouble(reason if reason[:1].isupper() else tfmt("{name}: {reason}.", name=name, reason=reason), meant=trouble.meant)
    many = sum(len(row) - 1 for row in told.get("lines") or [r for _rule, _color, rows in told["fills"] for r in rows])
    if many > MOST:
        raise Trouble(trn(
            "{file} has {n} line or curve here, and {most} are the most: take one layer of it, or a simpler file.",
            "{file} has {n} lines and curves here, and {most} are the most: take one layer of it, or a simpler file.",
            many, file=name, most=MOST,
        ))  # fmt: skip
    shape["drawing"] = json.dumps(told, separators=(",", ":"))
    return tfmt("{name}: {facts}", name=name, facts=tjoin(" ", said))


def _of_svg(shape, data):
    page, layer = svg_shapes.read(data), shape.get("layer")
    left, shapes, said = dict(page.left), page.shapes, []
    if layer is not None:
        shapes = [s for s in shapes if layer in s.names]
        if not shapes:
            raise _no_such(tr('Unknown group or shape in this SVG: "{word}".'), layer, page.groups + page.ids)
    if page.size is None and "at" not in shape:
        raise Trouble(tr("it does not say how large its page is, so where the lower left corner of that lies is not known: give at:"))
    filled = _seen([s for s in shapes if s.fill and any(not _is_flat(row) for row, _closed in s.rows)], "fill_seen", {})
    if shape.get("lines") or not filled:
        told = _svg_lines(shape, shapes, left, said)
    else:
        told = _svg_fills(shape, shapes, left, said)
    if page.pixels and not {"width", "height"} & set(shape):
        said.append(tr("It does not say how large it is: its unit is taken as a pixel, 1/96 inch."))
    _own_size(shape, said)
    names = list(dict.fromkeys(page.groups)) or list(dict.fromkeys(page.ids))
    if names:
        if page.groups:
            said.append(tr("Its groups: {names}.", names=listed(names, 12)))
        else:
            said.append(tr("Its shapes with a name: {names}.", names=listed(names, 12)))
    if left.get("clipping"):
        said.append(tr("What is clipped or masked in it comes in whole."))
    if left.get("markers"):
        said.append(tr("The arrowheads and marks on its lines are not read."))
    if left.get("broken"):
        said.append(
            trn(
                "{n} path has an error in it, and stops there, as in a web browser.",
                "{n} paths have an error in them, and stop there, as in a web browser.",
                left["broken"],
            )
        )
    if left.get("rules"):
        said.append(
            trn(
                "{n} rule of its style sheet could not be read, so a color or what is hidden can be another.",
                "{n} rules of its style sheet could not be read, so a color or what is hidden can be another.",
                left["rules"],
            )
        )
    _left_out(left, said)
    return told, said


def _seen(shapes, key, left):
    """The shapes that show, by how much of their fill or line does."""
    out = []
    for shape in shapes:
        much = getattr(shape, key)
        if much >= svg_shapes.FAINT:
            out.append(shape)
        else:
            what = "faint" if much > 0 else "hidden"
            left[what] = left.get(what, 0) + 1
    return out


def _svg_fills(shape, shapes, left, said):
    fills, colors = [], []
    for one in _seen([s for s in shapes if s.fill], "fill_seen", left):
        rows = [drawn.closed(row) if not closed else row for row, closed in one.rows if not _is_flat(row)]
        if rows:
            fills.append([one.rule, one.fill, [drawn.packed(row) for row in rows]])
            colors.append(one.fill)
    lines = sum(not s.fill and bool(s.stroke) and s.stroke_seen > 0 for s in shapes)
    if lines:
        left["lines"] = lines
    white = colors.count(svg_colors.WHITE)
    if white == len(colors):
        raise Trouble(tr("all that is filled in it is white, so nothing of it is left"))
    if len(colors) == 1:
        said.append(tr("It has one filled shape."))
    else:
        filled = trn("{n} filled shape", "{n} filled shapes", len(colors) - white)
        if white:
            said.append(
                trn(
                    "The area is its {shapes}, less what its {n} white shape covers.",
                    "The area is its {shapes}, less what its {n} white shapes cover.",
                    white,
                    shapes=filled,
                )
            )
        else:
            said.append(tr("The area is its {shapes}.", shapes=filled))
    if any(s.fill and s.stroke and s.stroke_seen > 0 for s in shapes):
        said.append(tr("How wide the lines round its shapes are is not read."))
    thin = sum(svg_shapes.FAINT <= s.fill_seen < 0.999 for s in shapes if s.fill)
    if thin:
        said.append(
            trn(
                "{n} shape lets some of what is behind it through, and counts as whole.",
                "{n} shapes let some of what is behind them through, and count as whole.",
                thin,
            )
        )
    told = {"fills": fills}
    if shape.get("color") is not None:
        told["color"] = _color(shape["color"], colors)
        said.append(tr("Of it, what shows of {color} is taken, in the size and at the place that it has in the whole.", color=told["color"]))
    said.append(tr("Its colors: {colors}.", colors=listed(dict.fromkeys(colors), 12)))
    return told


def _svg_lines(shape, shapes, left, said):
    lines = _seen([s for s in shapes if s.stroke], "stroke_seen", left)
    if not lines:
        raise Trouble(tr("there is no line in it that shows, only filled shapes: leave lines: out") if shape.get("lines") else tr("nothing in it shows"))
    bare = sum(bool(s.fill) and not s.stroke for s in shapes)
    if bare:
        left["fills"] = bare
    colors = list(dict.fromkeys(s.stroke for s in lines))
    if shape.get("color") is not None:
        wanted = _color(shape["color"], colors)
        lines = [s for s in lines if s.stroke == wanted]
    told = _closed_lines([drawn.closed(row) if closed else row for s in lines for row, closed in s.rows], left, said)
    said.append(tr("Its lines have the colors {colors}.", colors=listed(colors, 12)) if len(colors) > 1 else tr("Its lines are {color}.", color=colors[0]))
    return told


def _of_dxf(shape, data):
    page, layer = dxf_shapes.read(data), shape.get("layer")
    if shape.get("color") is not None:
        raise Trouble(tr("import() with color: is for an SVG; of a DXF, layer: takes a part."))
    left, said, rows = dict(page.left), [], page.rows
    if layer is not None:
        known = list(dict.fromkeys(page.layers + sorted(page.off)))
        found = [n for n in known if n == layer] or [n for n in known if n.upper() == layer.upper()]
        if not found:
            raise _no_such(tr('Unknown layer in this DXF: "{word}".'), layer, known)
        if found[0] in page.off:
            raise Trouble(tr('its layer "{layer}" is switched off, and what is hidden is not read', layer=found[0]))
        rows = [(on, row) for on, row in rows if on == found[0]]
    told = _closed_lines([row for _layer, row in rows], left, said)
    if page.unit is None and not {"width", "height"} & set(shape):
        said.append(tr("It does not say what its unit is: its numbers are taken as mm."))
    if page.through:
        said.append(
            trn(
                "{n} spline is known only by points on it: the curve between them can lie a little beside that of the program it comes from.",
                "{n} splines are known only by points on them: the curve between them can lie a little beside that of the program it comes from.",
                page.through,
            )
        )
    _own_size(shape, said)
    if page.layers:
        said.append(tr("Its layers: {layers}.", layers=listed(page.layers, 12)))
    _left_out(left, said)
    return told, said


def _closed_lines(rows, left, said):
    found, open_, twice, wide = drawn.joined([row for row in rows if row])
    many = len(found)
    found = _without_twins(found)
    twice += many - len(found)
    if open_:
        left["open"] = open_
    if twice:
        left["twice"] = twice
    if not found:
        if not open_:
            raise Trouble(tr("it has no closed line here"))
        raise Trouble(
            trn(
                "it has no closed line here, only {n} line that is not closed",
                "it has no closed line here, only {n} lines that are not closed",
                open_,
            )
        )
    said.append(
        trn(
            "{n} closed line makes the outlines; of those that lie in each other every second one is a hole.",
            "{n} closed lines make the outlines; of those that lie in each other every second one is a hole.",
            len(found),
        )
    )
    if wide > 1e-4:
        said.append(tr("Ends of its lines up to {distance} mm apart were put together.", distance="%.4f" % (wide),))
    return {"lines": [drawn.packed(row) for row in found]}


def _own_size(shape, said):
    if "layer" in shape and {"width", "height", "at"} & set(shape):
        said.append(tr("Its size and its middle here are those of {name} alone.", name=shape["layer"]))


def _left_out(left, said):
    told = [KINDS[what](many) if what in KINDS else "%d %s" % (many, what) for what, many in left.items()
            if what not in ("clipping", "markers", "broken", "rules")]  # fmt: skip
    if told:
        said.append(tr("Left out: {things}.", things=listed(told, 12)))


def _no_such(what, wanted, known):
    known = list(dict.fromkeys(known))
    trouble = unknown(what, wanted, known)
    has = tr("It has {names}.", names=listed(known, 12)) if known else tr("It has none with a name.")
    trouble.reason = tjoin(" ", [trouble.reason, has])
    trouble.meant = near(wanted, known)
    return trouble


def _color(wanted, there):
    found, _seen_ = svg_colors.color(wanted)
    if found not in there or found == svg_colors.MIXED:
        raise Trouble(tr("Nothing in this SVG has the color {color}. It has {colors}.", color=wanted[:40], colors=listed(dict.fromkeys(there), 12)))
    return found


def _is_flat(row):
    """Does all of a row lie on one line?"""
    if any(isinstance(piece, Arc) for piece in row):
        return False
    points = [p for piece in row for p in (piece.poles if isinstance(piece, Cubic) else (piece.a, piece.b))]
    far = max(points, key=lambda p: math.dist(p, points[0]))
    dx, dy = far[0] - points[0][0], far[1] - points[0][1]
    long = math.hypot(dx, dy)
    return long < 1e-9 or all(abs((p[0] - points[0][0]) * dy - (p[1] - points[0][1]) * dx) < 1e-9 * max(long, 1.0) for p in points)


# ---- the outlines


def outlines(shape):
    """[one closed outline, [Line | Arc | Cubic, ...]], in place, the area on the left of each."""
    told = shape["drawing"]
    if told not in _made:
        if len(_made) > 20:
            _made.clear()
        _made[told] = _worked_out(json.loads(told))
    rows, (x0, y0, x1, y1) = _made[told]
    k = number(shape.get("scale", 1.0))
    if "width" in shape:
        k = number(shape["width"]) / (x1 - x0)
    elif "height" in shape:
        k = number(shape["height"]) / (y1 - y0)
    if k <= 0:
        raise Trouble(tr("The size of an import() has to be larger than 0."))
    x = y = 0.0
    if shape.get("at") is not None:
        x, y = (number(v) for v in shape["at"])
        x, y = x - k * (x0 + x1) / 2.0, y - k * (y0 + y1) / 2.0
    return [drawn.put(row, k, x, y) for row in rows]


def chain(shape):
    return [piece for outline in outlines(shape) for piece in outline]


def _worked_out(told):
    if "lines" in told:
        rows = _outline(_Nested([drawn.unpacked(row) for row in told["lines"]]))
        if not rows:
            raise Trouble(tr("The closed lines of this drawing go there and back on themselves, with nothing between them."))
        return rows, drawn.bounds(rows)
    fills = [(rule, color, [drawn.unpacked(row) for row in rows]) for rule, color, rows in told["fills"]]
    whole = _outline(_Painted(fills))
    if not whole:
        raise Trouble(tr("Nothing is left of this drawing: white shapes cover all of it."))
    rows = _outline(_Painted(fills, told["color"])) if "color" in told else whole
    if not rows:
        raise Trouble(tr("Nothing shows of the color {color}: other shapes cover it.", color=told["color"]))
    return rows, drawn.bounds(whole)


class _Filled:
    """What rows enclose, by one of the two rules that an SVG knows."""

    def __init__(self, rule, rows):
        self.odd, self.parts, self.bands = rule == "evenodd", [], None
        for row in rows:
            for piece in row:
                for part in _rows(piece):
                    up = 1 if piece.at(part[6])[1] > piece.at(part[5])[1] else -1
                    self.parts.append((*part, up))
        self.low = min((p[0] for p in self.parts), default=0.0)
        self.high = max((p[1] for p in self.parts), default=0.0)
        self.right = max((p[3] for p in self.parts), default=0.0)
        if len(self.parts) > 16:  # (many: sorted by height)
            self.bands = [[] for _k in range(min(len(self.parts), 400))]
            for part in self.parts:
                for k in range(self._band(part[0]), self._band(part[1]) + 1):
                    self.bands[k].append(part)

    def _band(self, y):
        many = len(self.bands)
        return min(max(int((y - self.low) / (self.high - self.low) * many), 0), many - 1)

    def inside(self, x, y):
        if not self.low <= y < self.high or x >= self.right:
            return False
        times = 0
        for low, high, left, right, piece, t0, t1, up in self.parts if self.bands is None else self.bands[self._band(y)]:
            if low <= y < high and x < right and (x < left or _crossing(piece, t0, t1, y) > x):
                times += up
        return bool(times % 2) if self.odd else times != 0


class _Painted:
    """Shapes painted over each other: what is not white, or what shows of one color."""

    def __init__(self, fills, color=None):
        self.rows = [row for _rule, _color, rows in fills for row in rows]
        self.color = color
        self.scale(fills)

    def scale(self, fills):
        x0, y0, x1, y1 = drawn.bounds(self.rows)
        self.k = ROOM / max(x1 - x0, y1 - y0)
        self.large = [drawn.put(row, self.k) for row in self.rows]
        rows, self.fills = iter(self.large), []
        for rule, color, own in fills:
            self.fills.append((_Filled(rule, [next(rows) for _row in own]), color))
        self.fills.reverse()

    def takes(self, x, y):
        for shape, color in self.fills:
            if shape.inside(x, y):
                return color == self.color if self.color else color != svg_colors.WHITE
        return False

    def done(self):
        pass


class _Nested:
    """Closed lines: what an odd number of them goes round."""

    def __init__(self, rows):
        self.rows = rows
        x0, y0, x1, y1 = drawn.bounds(rows)
        self.k = ROOM / max(x1 - x0, y1 - y0)
        self.large = [drawn.put(row, self.k) for row in rows]
        self.shapes = [_Filled("evenodd", [row]) for row in self.large]
        self.met = set()

    def takes(self, x, y):
        inside = frozenset(i for i, shape in enumerate(self.shapes) if shape.inside(x, y))
        self.met.add(inside)
        return len(inside) % 2 == 1

    def done(self):
        """Lines that cross do not say what is inside."""
        for i in range(len(self.shapes)):
            with_i = [m for m in self.met if i in m]
            for k in {k for m in with_i for k in m if k > i}:
                if any(k not in m for m in with_i) and any(i not in m for m in self.met if k in m):
                    x, y = self.rows[i][0].a
                    raise Trouble(tr("Two closed lines of this drawing cross (one goes through {x}, {y} in it), so what is inside"
                                  " and what is a hole is not clear.", x="%.6g" % (x,), y="%.6g" % (y,)))  # fmt: skip


def _outline(area):
    """The closed rows round an area, in the size of the file."""
    meeting, out = _meeting(area.large), []
    for i, row in enumerate(area.large):
        if i in meeting:
            continue
        left, right = _sides(max(row, key=_long), area.takes)
        if left != right:
            out.append(area.rows[i] if left else [turned(piece) for piece in reversed(area.rows[i])])
    if meeting:
        clear = [drawn.put(row, area.k) for row in out]
        out += [drawn.put(row, 1.0 / area.k) for row in _joined([area.large[i] for i in sorted(meeting)], area.takes, clear)]
        area.done()
    return out


def _joined(rows, takes, clear):
    """The outlines of rows that meet. OpenCASCADE cuts them at each other, and it goes wrong at times where curves only
    touch: so what comes out is held against the drawing itself, and there is more than one way to it. clear: the
    outlines that were found already."""
    pieces = [piece for row in rows for piece in row]
    spots = _spots(pieces, takes)
    for same, way in ((SAME, _by_wires), (SAME, _by_edges), (SAME / 20.0, _by_wires), (SAME / 20.0, _by_edges)):
        try:
            found = [row for row in drawn.around(way(_split(pieces, same), takes)) if abs(drawn.size(row)) > SAME]
        except (Trouble, ArithmeticError, ValueError, RuntimeError):
            continue
        area = _Filled("evenodd", clear + found)
        if all(area.inside(x, y) == inside for x, y, inside in spots):
            return found
    raise Trouble(tr("The shapes of this drawing overlap in a way that cannot be worked out: join them in the program that drew them."))


def _spots(pieces, takes):
    """[(x, y, whether it is taken)] on both sides of all pieces, where a hair does not change it."""
    out, hair = [], 2.0 * SAME
    for piece in pieces:
        for t in (0.13, 0.5, 0.83):
            for x, y in _both_sides(piece, t, NEAR / 2.0):
                inside = takes(x, y)
                if all(takes(x + dx, y + dy) == inside for dx, dy in ((hair, 0.0), (-hair, 0.0), (0.0, hair), (0.0, -hair))):
                    out.append((x, y, inside))
    return out


def _both_sides(piece, t, far):
    """The places to the left and to the right of a piece."""
    (x, y), (ax, ay), (bx, by) = piece.at(t), piece.at(t - 1e-4), piece.at(t + 1e-4)
    k = far / (math.hypot(bx - ax, by - ay) or 1.0)
    nx, ny = (ay - by) * k, (bx - ax) * k
    return (x + nx, y + ny), (x - nx, y - ny)


def _without_twins(rows):
    """The closed rows without those that lie on another one from end to end (a dark line under a light one)."""
    if len(rows) < 2:
        return rows
    x0, y0, x1, y1 = drawn.bounds(rows)
    large = [drawn.put(row, ROOM / max(x1 - x0, y1 - y0)) for row in rows]
    boxes, stay = [drawn.bounds([row]) for row in large], []
    for i, row in enumerate(large):
        near_ = [k for k in stay if all(abs(a - b) < COARSE for a, b in zip(boxes[i], boxes[k]))]
        if not any(_lie_together(row, large[k]) for k in near_):
            stay.append(i)
    return [rows[i] for i in stay]


def _lie_together(a, b):
    if len(a) == len(b) and all(math.dist(p.at(t), q.at(t)) < COARSE for p, q in zip(a, b) for t in (0.0, 0.5)):
        return True
    chords = []
    for piece in b:
        n = piece.many(COARSE)
        chords += [(piece.at(k / n), piece.at((k + 1) / n)) for k in range(n)]
    if len(a) * len(chords) > 1000000:
        return False
    return all(any(_apart(p, p, *c) < 2.0 * COARSE for c in chords) for piece in a for p in (piece.a, piece.at(0.37)))


def _long(piece):
    points = [piece.at(k / 4.0) for k in range(5)]
    return sum(math.dist(p, q) for p, q in zip(points, points[1:]))


def _sides(piece, takes, far=1e-3):
    """Is the area on the left of a piece, is it on its right?"""
    return tuple(takes(*spot) for spot in _both_sides(piece, 0.5, min(far, _long(piece) / 50.0)))


def _meeting(rows):
    """The numbers of the rows that come close to another one or to themselves."""
    chords = []
    for i, row in enumerate(rows):
        for piece in row:
            n = min(piece.many(COARSE), 2000)
            points = [piece.at(k / n) for k in range(n)] + [piece.at(1)]
            chords += [(p, q, i) for p, q in zip(points, points[1:])]
    cells, step, out = {}, ROOM / 64.0, set()
    for number_, (p, q, _i) in enumerate(chords):
        lows = [math.floor((min(p[c], q[c]) - NEAR) / step) for c in (0, 1)]
        highs = [math.floor((max(p[c], q[c]) + NEAR) / step) for c in (0, 1)]
        for x in range(lows[0], highs[0] + 1):
            for y in range(lows[1], highs[1] + 1):
                if _passes(p, q, x * step, y * step, step):
                    cells.setdefault((x, y), []).append(number_)
    lengths = {}
    for _p, _q, i in chords:
        lengths[i] = lengths.get(i, 0) + 1
    for here in cells.values():
        for a, m in enumerate(here):
            p, q, i = chords[m]
            for n in here[:a]:
                r, s, k = chords[n]
                if i in out and k in out:
                    continue
                if i == k and (m - n) in (1, lengths[i] - 1):
                    continue
                if max(p[0], q[0]) + NEAR < min(r[0], s[0]) or max(r[0], s[0]) + NEAR < min(p[0], q[0]):
                    continue
                if max(p[1], q[1]) + NEAR < min(r[1], s[1]) or max(r[1], s[1]) + NEAR < min(p[1], q[1]):
                    continue
                if _apart(p, q, r, s) < NEAR:
                    out |= {i, k}
    return out


def _passes(p, q, x, y, step):
    """Can a chord come into a square (or NEAR to it)?"""
    dx, dy = q[0] - p[0], q[1] - p[1]
    long = math.hypot(dx, dy)
    if long < step:
        return True
    cx, cy = x + step / 2.0 - p[0], y + step / 2.0 - p[1]
    return abs(cx * dy - cy * dx) / long <= step * 0.7072 + NEAR


def _apart(a, b, c, d):
    """How far two chords are apart, 0 where they cross."""

    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    if side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0:
        return 0.0

    def far(p, q, r):
        dx, dy = q[0] - p[0], q[1] - p[1]
        long = dx * dx + dy * dy
        t = min(max(((r[0] - p[0]) * dx + (r[1] - p[1]) * dy) / long, 0.0), 1.0) if long else 0.0
        return math.hypot(p[0] + t * dx - r[0], p[1] + t * dy - r[1])

    return min(far(a, b, c), far(a, b, d), far(c, d, a), far(c, d, b))


# ---- with FreeCAD


def _split(pieces, same):
    """The plane, cut by the pieces; what lies closer than `same` is one."""
    try:
        import FreeCAD as App
        import Part
    except ImportError as exc:
        raise Trouble(tr("The shapes of this drawing overlap; they can only be joined in FreeCAD.")) from exc
    from .. import sketch_regions
    from .outlines import curves_of

    edges = [curve.toShape() for piece in pieces for curve in curves_of([piece])]
    edges = sketch_regions.split_self_crossing(sketch_regions._once([edge for edge in edges if edge.Length > same]))
    sheet = Part.makePlane(9 * ROOM, 9 * ROOM, App.Vector(*(v - 4 * ROOM for v in pieces[0].a), 0))
    return sheet.generalFuse(edges, same)[0]


# (Both give [(the number of its first point, of its last one, its pieces)] of each edge that has what is taken on one
# side only, on its left.)


def _by_edges(split, takes):
    """What is on the two sides of each edge."""
    known, corners, out = Known(), Known(), []
    for edge in split.Edges:
        if known.number(edge) < known.many - 1:
            continue
        row, (a, b) = _read(edge), [corners.number(v) for v in (edge.firstVertex(), edge.lastVertex())]
        left, right = _sides(max(row, key=_long), takes, 2.0 * SAME)
        if left != right:
            out.append((a, b, row) if left else (b, a, [turned(piece) for piece in reversed(row)]))
    return out


def _by_wires(split, takes):
    """What lies along one wire of an area is all taken or not at all: a shape that comes close to no other one can lie
    between two wires, but it crosses none."""
    known, corners, wires = Known(), Known(), []
    for face in split.Faces:
        own = []
        for wire in face.Wires:
            own.append(along_wire(wire, known, corners))
        if sum(drawn.size(row) for rows in own for _k, _a, _b, row in rows) < 0:  # (a face that lies upside down)
            own = [[(k, b, a, [turned(piece) for piece in reversed(row)]) for k, a, b, row in rows] for rows in own]
        wires += [(rows, _beside(face, [row for _k, _a, _b, row in rows])) for rows in own if rows]
    taken = {i: takes(*spot) for i, (_rows_, spot) in enumerate(wires) if spot is not None}
    along = {}
    for i, (rows, _spot) in enumerate(wires):
        for k, _a, _b, _row in rows:
            along.setdefault(k, []).append(i)
    for i, (rows, spot) in enumerate(wires):
        if spot is None:  # (a mere slit: it belongs to what is beside its longest edge)
            for k, _a, _b, _row in sorted(rows, key=lambda one: -sum(map(_long, one[3]))):
                other = [taken[n] for n in along[k] if n != i and n in taken]
                if other:
                    taken[i] = other[0]
                    break
    out = []
    for i, (rows, _spot) in enumerate(wires):
        if taken.get(i):
            out += [(a, b, row) for k, a, b, row in rows if not all(taken.get(n) for n in along[k])]
    return out


def along_wire(wire, known, corners):
    """[(the number of an edge, those of its first and its last point, its pieces)], as the wire runs."""
    rows = []
    for edge in wire.Edges:
        if edge.Orientation in ("Forward", "Reversed"):
            row, ends = _read(edge), [corners.number(v) for v in (edge.firstVertex(), edge.lastVertex())]
            if edge.Orientation == "Reversed":
                ends, row = ends[::-1], [turned(piece) for piece in reversed(row)]
            rows.append((known.number(edge), *ends, row))
    return rows


def _beside(face, rows):
    """A place in an area, close to these edges of it, None where it is a mere slit."""
    import FreeCAD as App

    for far in (NEAR / 5.0, NEAR / 50.0):
        for row in sorted(rows, key=lambda row: -sum(map(_long, row)))[:6]:
            piece = max(row, key=_long)
            for t in (0.5, 0.21, 0.83):
                x, y = _both_sides(piece, t, far)[0]
                if face.isInside(App.Vector(x, y, 0), 1e-7, False):
                    return x, y
    return None


class Known:
    """Numbers for edges or corners that several areas have together."""

    def __init__(self):
        self.there, self.many = {}, 0

    def number(self, shape):
        alike = self.there.setdefault(shape.hashCode(), [])
        for other, k in alike:
            if other.isSame(shape):
                return k
        alike.append((shape, self.many))
        self.many += 1
        return self.many - 1


def _read(edge):
    from . import letters

    curve, (first, last) = edge.Curve, edge.ParameterRange
    kind = type(curve).__name__
    ends = [(p.x, p.y) for p in (edge.valueAt(first), edge.valueAt(last))]
    if kind in ("Line", "LineSegment"):
        return [Line(*ends)]
    if kind in ("Circle", "ArcOfCircle"):
        turn = (last - first) * (1.0 if curve.Axis.z > 0 else -1.0)
        if abs(turn) > 1.5 * math.pi:
            middle = edge.valueAt((first + last) / 2.0)
            spots = [ends[0], (middle.x, middle.y), ends[1]]
        else:
            spots = ends
        c = curve.Center.x, curve.Center.y
        return [Arc(c, a, b, turn / (len(spots) - 1)) for a, b in zip(spots, spots[1:])]
    if kind in ("Ellipse", "ArcOfEllipse"):
        c, u = curve.Center, curve.XAxis * curve.MajorRadius
        v = curve.Axis.cross(curve.XAxis) * curve.MinorRadius
        return drawn.conic((c.x, c.y), (u.x, u.y), (v.x, v.y), first, last)
    curve = curve.toBSpline(first, last)
    if curve.Degree <= 3 and not curve.isRational():
        return letters._read(curve)
    weights = curve.getWeights() if curve.isRational() else None
    return drawn.spline(curve.Degree, curve.KnotSequence, [(p.x, p.y) for p in curve.getPoles()], weights)
