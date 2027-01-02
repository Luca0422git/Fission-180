# SPDX-License-Identifier: LGPL-2.1-or-later
"""Reads Gerber files (RS-274X with X2 and X3, and most of what older programs write) and Excellon drill files.

    layer = gerber_read.read_file("board-F_Cu.gtl")
    layer.attributes[".FileFunction"]      # ["Copper", "L1", "Top"]
    layer.items                            # Flash, Stroke and Region, in the order they are drawn
    item.dark                              # False: it takes away what lies under it (%LPC*%)
    item.attributes                        # {".N": ["GND"], ".P": ["R1", "1"]}: the net, the pad
    item.polygons()                        # its area as polygons with holes, as ecad/poly.py has them
    layer.problems                         # what it did not understand; it goes on after it

Whole nanometres, with y upwards as in the file (the board in model.py has y downwards). Aperture macros, step and
repeat and block apertures are worked out, so whoever draws it needs none of them. Nothing in a file makes it raise,
except that it is no Gerber or drill file at all (NotGerber).

Written after Ucamco's published "Gerber Layer Format Specification" and the common description of the Excellon format;
no code of another reader is in here. It shares nothing with the writer (gerber.py), so that each can check the other.
"""

import math
import re
from dataclasses import dataclass, field

from . import poly
from ..i18n import tr

MM = 1_000_000
INCH = 25_400_000
#: How far a straight piece may be from the curve it stands for.
ERROR = 500


class NotGerber(ValueError):
    """The text is neither a Gerber nor an Excellon file."""


# ------------------------------------------------------------------------------------------------------ results
@dataclass
class Aperture:
    """What is stamped: `polygons` around (0, 0). A round one without a hole has its `diameter` too."""

    code: int
    kind: str  # "C", "R", "O", "P", "block" or the macro's name
    values: tuple = ()  # as written: sizes in the file's unit
    polygons: list = field(default_factory=list)
    diameter: int = None
    attributes: dict = field(default_factory=dict)
    items: list = field(default_factory=list)  # of a block


@dataclass
class Flash:
    x: int
    y: int
    aperture: Aperture
    shape: list  # the aperture's polygons, mirrored, turned and scaled as the file asks
    dark: bool = True
    attributes: dict = field(default_factory=dict)

    def polygons(self, error=ERROR):
        return poly.moved(self.shape, self.x, self.y)


@dataclass
class Stroke:
    """A line or an arc drawn with an aperture. `width` is None for one that is not round."""

    start: tuple
    end: tuple
    aperture: Aperture
    width: int
    shape: list
    dark: bool = True
    attributes: dict = field(default_factory=dict)
    center: tuple = None  # of an arc
    clockwise: bool = False

    def points(self, error=ERROR):
        if self.center is None:
            return [self.start, self.end]
        return arc(self.start, self.end, self.center, self.clockwise, error)

    def polygons(self, error=ERROR):
        chain = self.points(error)
        if self.width is None:
            return _swept(self.shape, chain)
        half = self.width / 2
        if half <= 0:
            return []
        if self.center is None or len(chain) < 3:
            return [[_capsule(self.start, self.end, half, error)]]
        radius = math.dist(self.start, self.center)
        if radius <= half * 1.01:
            return [[_capsule(a, b, half, error)] for a, b in zip(chain, chain[1:])]
        if self.start == self.end:
            return [[_circle(*self.center, radius + half, error), _circle(*self.center, radius - half, error)[::-1]]]
        return [[_band(chain, self.center, half, self.clockwise, error)]]


@dataclass
class Region:
    """A filled area. `contours`: closed rings (the first point is not repeated), arcs already as short lines."""

    contours: list
    dark: bool = True
    attributes: dict = field(default_factory=dict)
    aperture_attributes: dict = field(default_factory=dict)

    def polygons(self, error=ERROR):
        # A hole is drawn as part of the outline, joined to it by a cut of no width: it needs nothing special.
        return [[ring if poly.ring_area(ring) > 0 else ring[::-1]] for ring in self.contours]


@dataclass
class Area:
    """A piece of a block aperture that was flashed: polygons that are worked out already."""

    shape: list
    dark: bool = True
    attributes: dict = field(default_factory=dict)

    def polygons(self, error=ERROR):
        return self.shape


@dataclass
class Layer:
    kind: str  # "gerber" or "excellon"
    items: list = field(default_factory=list)
    apertures: dict = field(default_factory=dict)  # number: Aperture; the tools of a drill file
    attributes: dict = field(default_factory=dict)  # of the file: {".FileFunction": [...]}
    unit: int = MM  # nanometres in the file's unit
    problems: list = field(default_factory=list)

    @property
    def function(self):
        """ "Copper,L1,Top": what the file is for, "" when it does not say."""
        return ",".join(self.attributes.get(".FileFunction", ()))

    def bounds(self):
        """(x1, y1, x2, y2) of all that is dark, None for an empty file."""
        boxes = [poly.bounds(item.polygons(20 * ERROR)) for item in self.items if item.dark]
        boxes = [box for box in boxes if box]
        if not boxes:
            return None
        return (*(min(b[n] for b in boxes) for n in (0, 1)), *(max(b[n] for b in boxes) for n in (2, 3)))


# ----------------------------------------------------------------------------------------------- round things
def _steps(radius, turn, error):
    if radius <= error:
        return max(1, math.ceil(turn / (math.pi / 2) - 1e-9))
    return max(1, math.ceil(turn / min(math.pi / 4, 2 * math.acos(1 - error / radius)) - 1e-9))


def _around(cx, cy, radius, first, turn, error):
    """Points from the angle `first` on by `turn` (below zero: clockwise), both ends with it."""
    count = _steps(radius, abs(turn), error)
    angles = [first + turn * n / count for n in range(count + 1)]
    return [(round(cx + radius * math.cos(a)), round(cy + radius * math.sin(a))) for a in angles]


def _circle(x, y, radius, error=ERROR):
    count = 4 * _steps(radius, math.pi / 2, error)  # its four outermost points are exact
    angles = [2 * math.pi * n / count for n in range(count)]
    return [(round(x + radius * math.cos(a)), round(y + radius * math.sin(a))) for a in angles]


def turn_of(start, end, center, clockwise):
    """(first angle, turn) of an arc; a start that is the end means all the way round."""
    first = math.atan2(start[1] - center[1], start[0] - center[0])
    if start == end:
        return first, -2 * math.pi if clockwise else 2 * math.pi
    last = math.atan2(end[1] - center[1], end[0] - center[0])
    turn = (last - first) % (2 * math.pi)
    return first, turn - 2 * math.pi if clockwise else turn


def arc(start, end, center, clockwise, error=ERROR):
    """The points of an arc, both ends exact. Where the two ends are not equally far away, it goes over evenly."""
    first, turn = turn_of(start, end, center, clockwise)
    one, two = math.dist(start, center), math.dist(end, center)
    count = _steps(max(one, two), abs(turn), error)
    points = [start]
    for n in range(1, count):
        angle, radius = first + turn * n / count, one + (two - one) * n / count
        points.append((round(center[0] + radius * math.cos(angle)), round(center[1] + radius * math.sin(angle))))
    return points + [end]


def _capsule(a, b, half, error):
    if a == b:
        return _circle(*a, half, error)
    along = math.atan2(b[1] - a[1], b[0] - a[0])
    ends = _around(*b, half, along - math.pi / 2, math.pi, error)
    return ends + _around(*a, half, along + math.pi / 2, math.pi, error)


def _band(chain, center, half, clockwise, error):
    """The outline of a round line along an arc: out on one side, round the end, back on the other."""
    start, end = chain[0], chain[-1]

    def beside(point, by):
        away = math.dist(point, center)
        part = (away + by) / away
        return (round(center[0] + (point[0] - center[0]) * part), round(center[1] + (point[1] - center[1]) * part))

    out = [beside(p, half) for p in chain]
    back = [beside(p, -half) for p in reversed(chain)]
    way = -math.pi if clockwise else math.pi
    angle_end = math.atan2(end[1] - center[1], end[0] - center[0])
    angle_start = math.atan2(start[1] - center[1], start[0] - center[0])
    cap_end = _around(*end, half, angle_end, way, error)[1:-1]
    cap_start = _around(*start, half, angle_start + math.pi, way, error)[1:-1]
    ring = out + cap_end + back + cap_start
    return ring[::-1] if clockwise else ring


def _hull(points):
    points = sorted(set(points))
    if len(points) < 3:
        return points
    sides = []
    for order in (points, points[::-1]):
        side = []
        for p in order:
            while len(side) > 1:
                (ax, ay), (bx, by) = side[-2:]
                if (bx - ax) * (p[1] - ay) - (by - ay) * (p[0] - ax) > 0:
                    break
                side.pop()
            side.append(p)
        sides += side[:-1]
    return sides


def _swept(shape, chain):
    """What an aperture that is not round covers on its way: exact for a rectangle and all that is convex."""
    corners = [p for polygon in shape for p in polygon[0]]
    found = []
    for (ax, ay), (bx, by) in zip(chain, chain[1:]):
        ring = _hull([(x + ax, y + ay) for x, y in corners] + [(x + bx, y + by) for x, y in corners])
        if len(ring) > 2:
            found.append([ring])
    return found


def _turned(polygons, mirror="", turn=0.0, scale=1.0):
    """Mirrored, then turned, then scaled, as the format has it; holes stay holes."""
    if not mirror and not turn and scale == 1:
        return polygons
    c, s = math.cos(math.radians(turn)) * scale, math.sin(math.radians(turn)) * scale
    fx, fy = -1 if "X" in mirror else 1, -1 if "Y" in mirror else 1
    found = [
        [[(round(fx * x * c - fy * y * s), round(fx * x * s + fy * y * c)) for x, y in r] for r in p] for p in polygons
    ]
    return [[ring[::-1] for ring in p] for p in found] if fx * fy < 0 else found


# --------------------------------------------------------------------------------------------------- apertures
def _rectangle(w, h):
    x, y = w / 2, h / 2
    return [(round(a), round(b)) for a, b in ((-x, -y), (x, -y), (x, y), (-x, y))]


def _standard(kind, values, unit):
    """(polygons, diameter) of one of the four standard apertures."""
    v = [number * unit for number in values]
    if kind == "C":
        ring, rest = _circle(0, 0, v[0] / 2), v[1:]
    elif kind == "R":
        ring, rest = _rectangle(v[0], v[1]), v[2:]
    elif kind == "O":
        w, h = v[0], v[1]
        reach = (round(abs(w - h) / 2), 0) if w > h else (0, round(abs(w - h) / 2))
        ring, rest = _capsule((-reach[0], -reach[1]), reach, min(w, h) / 2, ERROR), v[2:]
    else:
        turn = math.radians(values[2]) if len(values) > 2 else 0.0
        count = int(values[1])
        ring = [
            (
                round(v[0] / 2 * math.cos(turn + 2 * math.pi * n / count)),
                round(v[0] / 2 * math.sin(turn + 2 * math.pi * n / count)),
            )
            for n in range(count)
        ]
        rest = v[3:]
    if len(ring) < 3 or not poly.ring_area(ring):
        return [], 0 if kind == "C" else None
    shape = [[ring]]
    if rest and rest[0] > 0:
        hole = _rectangle(rest[0], rest[1]) if len(rest) > 1 and rest[1] > 0 else _circle(0, 0, rest[0] / 2)
        shape = poly.difference(shape, [[hole]])
        return shape, None
    return shape, round(v[0]) if kind == "C" else None


_TOKEN = re.compile(r"\s*(\$\d+|\d+\.?\d*|\.\d+|[-+xX/()])")


def evaluate(text, variables):
    """A sum as a macro writes it: + - x / ( ) numbers and $1, $2..."""
    tokens, at = [], 0
    text = text.strip()
    while at < len(text):
        found = _TOKEN.match(text, at)
        if not found:
            raise ValueError(tr("a macro says {found}", found="%r" % (text,)))
        tokens.append(found[1])
        at = found.end()
    tokens.append("")
    place = [0]

    def take():
        place[0] += 1
        return tokens[place[0] - 1]

    def single():
        token = take()
        if token in ("+", "-"):
            value = single()
            return -value if token == "-" else value
        if token == "(":
            value = total()
            if take() != ")":
                raise ValueError(tr("a macro says {found}", found="%r" % (text,)))
            return value
        if token.startswith("$"):
            return variables.get(int(token[1:]), 0.0)
        return float(token)

    def product():
        value = single()
        while tokens[place[0]] in ("x", "X", "/"):
            if take() == "/":
                by = single()
                value = value / by if by else 0.0
            else:
                value *= single()
        return value

    def total():
        value = product()
        while tokens[place[0]] in ("+", "-"):
            value = value + product() if take() == "+" else value - product()
        return value

    result = total()
    if tokens[place[0]]:
        raise ValueError(tr("a macro says {found}", found="%r" % (text,)))
    return result


def _macro_piece(code, v, unit, say):
    """(dark, polygons) of one line of a macro whose numbers are worked out."""

    def at(points, turn):
        c, s = math.cos(math.radians(turn)) * unit, math.sin(math.radians(turn)) * unit
        return [(round(x * c - y * s), round(x * s + y * c)) for x, y in points]

    def box(x1, y1, x2, y2):
        return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]

    def get(n, default=0.0):
        return v[n] if len(v) > n else default

    rings = []
    dark = get(0) != 0
    if code == 1:
        ((x, y),) = at([(get(2), get(3))], get(4))
        if v[1] > 0:
            rings.append(_circle(x, y, v[1] / 2 * unit))
    elif code in (2, 20):
        wide, x1, y1, x2, y2 = v[1:6]
        long = math.hypot(x2 - x1, y2 - y1)
        if long:
            nx, ny = -(y2 - y1) / long * wide / 2, (x2 - x1) / long * wide / 2
            corners = [(x1 - nx, y1 - ny), (x2 - nx, y2 - ny), (x2 + nx, y2 + ny), (x1 + nx, y1 + ny)]
            rings.append(at(corners, get(6)))
    elif code == 21:
        w, h, x, y = v[1:5]
        rings.append(at(box(x - w / 2, y - h / 2, x + w / 2, y + h / 2), get(5)))
    elif code == 22:
        w, h, x, y = v[1:5]
        rings.append(at(box(x, y, x + w, y + h), get(5)))
    elif code == 4:
        count = int(v[1])
        flat = v[2 : 2 + 2 * (count + 1)]
        ring = at(list(zip(flat[::2], flat[1::2])), get(2 + 2 * (count + 1)))
        rings.append(ring[:-1] if len(ring) > 1 and ring[0] == ring[-1] else ring)
        return dark, poly.clean(rings, "nonzero")
    elif code == 5:
        count, x, y, wide = int(v[1]), v[2], v[3], v[4]
        ring = [
            (x + wide / 2 * math.cos(2 * math.pi * n / count), y + wide / 2 * math.sin(2 * math.pi * n / count))
            for n in range(count)
        ]
        rings.append(at(ring, get(5)))
    elif code == 6:
        # A target: rings one in the other, and a cross. It has no exposure of its own: always dark.
        x, y, outer, thick, gap = v[:5]
        found = []
        for _ in range(int(v[5])):
            if outer <= 0:
                break
            ring = [[_circle(0, 0, outer / 2 * unit)]]
            if outer - 2 * thick > 0:
                ring = poly.difference(ring, [[_circle(0, 0, (outer / 2 - thick) * unit)]])
            found += ring
            outer -= 2 * (thick + gap)
        wide, long = v[6] / 2, v[7] / 2
        if wide > 0 and long > 0:
            found += [[at(box(-long, -wide, long, wide), 0)], [at(box(-wide, -long, wide, long), 0)]]
        shape = poly.moved(poly.union(found), round(x * unit), round(y * unit))
        return True, _turned(shape, "", get(8))
    elif code == 7:
        x, y, outer, inner, gap = v[:5]
        ring = [[_circle(0, 0, outer / 2 * unit)]]
        cuts = [[at(box(-outer, -gap / 2, outer, gap / 2), 0)], [at(box(-gap / 2, -outer, gap / 2, outer), 0)]]
        if inner > 0:
            cuts.append([_circle(0, 0, inner / 2 * unit)])
        shape = poly.moved(poly.difference(ring, cuts), round(x * unit), round(y * unit))
        return True, _turned(shape, "", get(5))
    else:
        say(tr("macro piece {code} is not known", code="%d" % (code),))
    rings = [ring for ring in rings if len(ring) > 2 and poly.ring_area(ring)]
    return dark, [[ring if poly.ring_area(ring) > 0 else ring[::-1]] for ring in rings]


def _macro(lines, values, unit, say):
    variables = {n + 1: value for n, value in enumerate(values)}
    pieces = []
    for line in lines:
        line = line.strip()
        if not line or re.match(r"0(\D|$)", line):  # a remark
            continue
        if line.startswith("$"):
            name, _, text = line.partition("=")
            variables[int(name[1:])] = evaluate(text, variables)
            continue
        numbers = [evaluate(text, variables) for text in line.rstrip(",").split(",")]
        pieces.append(_macro_piece(int(numbers[0]), numbers[1:], unit, say))
    # A piece that is "off" takes away from the pieces before it, not from what lies on the board.
    shape, waiting, kind = [], [], True
    for dark, polygons in pieces + [(None, [])]:
        if dark is not kind:
            if waiting:
                shape = poly.union(shape, waiting) if kind else poly.difference(shape, waiting)
            waiting, kind = [], dark
        waiting += polygons
    return shape


# ------------------------------------------------------------------------------------------------- attributes
def _unescaped(text):
    return re.sub(r"\\u([0-9A-Fa-f]{4})|\\U([0-9A-Fa-f]{8})", lambda m: chr(int(m[1] or m[2], 16)), text)


class _Attributes:
    """The three sets of attributes and the commands that change them."""

    def __init__(self, layer):
        self.file = layer.attributes
        self.aperture = {}
        self.object = {}

    def command(self, text):
        """ "TF.Part,Single" and the like; items share a set, so a change makes a new one."""
        name, *values = text[2:].split(",")
        name, values = _unescaped(name.strip()), [_unescaped(v) for v in values]
        kind = text[:2]
        if kind == "TF":
            self.file[name] = values
        elif kind == "TA":
            self.aperture = {**self.aperture, name: values}
        elif kind == "TO":
            self.object = {**self.object, name: values}
        elif not name:
            self.aperture, self.object = {}, {}
        else:
            self.aperture = {k: v for k, v in self.aperture.items() if k != name}
            self.object = {k: v for k, v in self.object.items() if k != name}


# ------------------------------------------------------------------------------------------------------ Gerber
_WORD = re.compile(r"([GMDXYIJ])\s*([-+]?[\d.]+)")
_SPLIT = re.compile(r"%([^%]*)%|([^*%]*)\*")


class _Gerber:
    def __init__(self, text):
        self.text = text
        self.layer = Layer("gerber")
        self.attributes = _Attributes(self.layer)
        self.items = self.layer.items
        self.macros = {}
        self.digits = {"X": (4, 6), "Y": (4, 6)}
        self.trailing = self.incremental = False
        self.x = self.y = 0
        self.mode, self.quadrant, self.operation = 1, 75, None
        self.aperture = None
        self.dark, self.mirror, self.turn, self.scale = True, "", 0.0, 1.0
        self.contours = None  # of the region that is being drawn
        self.region_attributes = {}
        self.outer = []  # (items, what to do with the inner ones) of open blocks and repeats
        self.shapes = {}
        self.ended = self.has_format = False

    def say(self, what):
        if len(self.layer.problems) < 100 and what not in self.layer.problems:
            self.layer.problems.append(what)

    def read(self):
        for found in _SPLIT.finditer(self.text):
            if self.ended:
                break
            try:
                if found[1] is not None:
                    self.extended(found[1])
                else:
                    self.command(found[2].strip())
            except (ValueError, IndexError, KeyError, ZeroDivisionError, OverflowError) as error:
                line = self.text.count("\n", 0, found.start()) + 1
                self.say(tr("line {line}: {found} ({error})", line="%d" % (line,), found=found[0].strip()[:60], error=str(error)))
        while self.outer:
            self.say(tr("a block or repeat is not closed"))
            self.close()
        if not self.ended:
            self.say(tr("the file has no end (M02)"))
        return self.layer

    # --- %...% ---
    def extended(self, text):
        text = text.strip()
        if text.startswith("AM"):
            name, *lines = text.rstrip("*").split("*")
            self.macros[name[2:].strip()] = [line.replace("\n", "").replace("\r", "") for line in lines]
            return
        for one in text.split("*"):
            one = one.replace("\n", "").replace("\r", "").strip()
            if one:
                self.setting(one)

    def setting(self, one):
        kind, rest = one[:2], one[2:]
        if kind in ("TF", "TA", "TO", "TD"):
            self.attributes.command(one)
        elif kind == "AD":
            self.define(rest)
        elif kind == "FS":
            self.format(rest)
        elif kind == "MO":
            self.layer.unit = {"MM": MM, "IN": INCH}[rest]
        elif kind == "LP":
            self.dark = {"D": True, "C": False}[rest]
        elif kind == "LM":
            self.mirror = {"N": "", "X": "X", "Y": "Y", "XY": "XY"}[rest]
        elif kind == "LR":
            self.turn = float(rest) % 360
        elif kind == "LS":
            self.scale = float(rest)
        elif kind == "SR":
            self.repeat(rest)
        elif kind == "AB":
            self.block(rest)
        elif kind in ("IN", "LN", "IP", "AS", "MI", "OF", "IR", "SF"):
            # Out of the format for many years; harmless as long as they say what is so anyway.
            usual = {"IP": ("POS",), "AS": ("AXBY",), "MI": ("A0B0", ""), "IR": ("0",), "SF": ("A1.0B1.0", "A1B1")}
            if kind in ("IP", "AS", "MI", "IR", "SF") and rest not in usual[kind]:
                self.say(tr("{command} is an old command that is not followed", command=one))
            elif kind == "OF" and re.search(r"[1-9]", rest):
                self.say(tr("{command} is an old command that is not followed", command=one))
        else:
            self.say(tr("{command} is not known", command=one[:40]))

    def format(self, rest):
        found = re.match(r"([LTD]?)([AI]?).*?X(\d)(\d)Y(\d)(\d)", rest)
        if not found:
            raise ValueError(tr("no number format"))
        self.trailing, self.incremental = found[1] == "T", found[2] == "I"
        self.digits = {"X": (int(found[3]), int(found[4])), "Y": (int(found[5]), int(found[6]))}
        self.has_format = True

    def define(self, rest):
        found = re.match(r"D(\d+)([^,]+),?(.*)$", rest)
        code, kind = int(found[1]), found[2].strip()
        values = tuple(float(v) for v in re.split(r"[Xx]", found[3]) if v.strip())
        key = (kind, values, self.layer.unit)
        if key not in self.shapes:
            if kind in self.macros:
                self.shapes[key] = _macro(self.macros[kind], values, self.layer.unit, self.say), None
            elif kind in ("C", "R", "O", "P"):
                self.shapes[key] = _standard(kind, values, self.layer.unit)
            else:
                raise ValueError(tr("the macro {name} is not there", name=kind))
        shape, diameter = self.shapes[key]
        self.layer.apertures[code] = Aperture(code, kind, values, shape, diameter, self.attributes.aperture)

    def repeat(self, rest):
        if self.outer and self.outer[-1][0] == "repeat":
            self.close()
        if not rest:
            return
        found = {k: float(v) for k, v in re.findall(r"([XYIJ])([\d.]+)", rest)}
        nx, ny = int(found.get("X", 1)), int(found.get("Y", 1))
        if nx * ny > 1:
            if nx * ny > 100_000:
                raise ValueError(tr("too many copies"))
            step = (found.get("I", 0) * self.layer.unit, found.get("J", 0) * self.layer.unit)
            self.outer.append(("repeat", self.items, (nx, ny, *step)))
            self.items = []

    def block(self, rest):
        if rest:
            self.outer.append(("block", self.items, (int(rest[1:]), self.attributes.aperture)))
            self.items = []
        elif self.outer and self.outer[-1][0] == "block":
            self.close()
        else:
            self.say(tr("a block ends that did not begin"))

    def close(self):
        kind, before, data = self.outer.pop()
        inner, self.items = self.items, before
        if kind == "block":
            self.layer.apertures[data[0]] = Aperture(data[0], "block", (), [], None, data[1], inner)
            return
        nx, ny, dx, dy = data
        for column in range(nx):
            for row in range(ny):
                self.items += [_shifted(item, round(column * dx), round(row * dy)) for item in inner]

    # --- words ---
    def command(self, text):
        if not text:
            return
        if text.startswith("G04") or text.startswith("G4 "):
            remark = text[3:].strip()
            if remark.startswith("#@!"):  # X2's attributes as remarks, for old readers
                remark = remark[3:].strip()
                if remark[:2] in ("TF", "TA", "TO", "TD"):
                    self.attributes.command(remark)
            return
        words = _WORD.findall(text)
        if not words or "".join(a + b for a, b in words) != re.sub(r"\s", "", text):
            self.say(tr("{command} is not known", command=text[:40]))
        goal, center, code = {}, {}, None
        for letter, number in words:
            if letter == "G":
                self.general(int(number))
            elif letter == "M":
                if int(number) in (0, 2, 30):
                    self.ended = True
            elif letter == "D":
                code = int(number)
            elif letter in "XY":
                goal[letter] = self.number(number, letter)
            else:
                center[letter] = self.number(number, "X" if letter == "I" else "Y")
        if code is not None and code >= 10:
            self.aperture = self.layer.apertures.get(code)
            if self.aperture is None:
                self.say(tr("aperture D{code} is not there", code="%d" % (code),))
            return
        if code is not None:
            self.operation = code
        elif not goal and not center:
            return
        x, y = self.x, self.y
        if self.incremental:
            to = (x + goal.get("X", 0), y + goal.get("Y", 0))
        else:
            to = (goal.get("X", x), goal.get("Y", y))
        self.operate((x, y), to, (center.get("I", 0), center.get("J", 0)))
        self.x, self.y = to

    def general(self, code):
        if code in (1, 2, 3):
            self.mode = code
        elif code in (74, 75):
            self.quadrant = code
        elif code == 36:
            self.contours, self.region_attributes = [], self.attributes.object
        elif code == 37:
            self.finish_region()
        elif code in (70, 71):
            self.layer.unit = INCH if code == 70 else MM
        elif code in (90, 91):
            self.incremental = code == 91
        elif code not in (0, 54, 55):
            self.say(tr("G{code} is not known", code="%02d" % (code),))

    def number(self, text, axis):
        if "." in text:
            return round(float(text) * self.layer.unit)
        whole, parts = self.digits[axis]
        if self.trailing:
            sign = "-" if text[0] == "-" else ""
            text = sign + text.lstrip("+-").ljust(whole + parts, "0")
        return round(int(text) * self.layer.unit / 10**parts)

    def center(self, start, end, offset):
        if self.quadrant == 75:
            return start[0] + offset[0], start[1] + offset[1]
        # G74: at most a quarter, and the signs of I and J are left to the reader.
        best = None
        for sx in (1, -1):
            for sy in (1, -1):
                c = (start[0] + sx * offset[0], start[1] + sy * offset[1])
                if start == end or abs(turn_of(start, end, c, self.mode == 2)[1]) > math.pi / 2 + 1e-3:
                    continue
                off = abs(math.dist(start, c) - math.dist(end, c))
                if best is None or off < best[0]:
                    best = off, c
        return best[1] if best else None

    def operate(self, start, end, offset):
        center = None
        if self.mode != 1 and self.operation == 1:
            center = self.center(start, end, offset)
            if center == start:
                center = None
        if self.contours is not None:
            if self.operation == 2:
                self.contours.append([end])
            elif self.operation == 1:
                if not self.contours:
                    self.contours.append([start])
                points = [end] if center is None else arc(start, end, center, self.mode == 2)[1:]
                self.contours[-1] += points
            else:
                self.say(tr("a flash inside a region"))
            return
        if self.operation == 2 or self.operation is None:
            return
        aperture = self.aperture
        if aperture is None:
            self.say(tr("something is drawn before an aperture is chosen"))
            return
        attributes = self.attributes.object
        if aperture.kind == "block":
            if self.operation == 3:
                self.flash_block(aperture, end)
            else:
                self.say(tr("a line drawn with a block"))
            return
        key = (id(aperture.polygons), self.mirror, self.turn, self.scale)
        if key not in self.shapes:
            self.shapes[key] = _turned(aperture.polygons, self.mirror, self.turn, self.scale)
        shape = self.shapes[key]
        if self.operation == 3:
            self.items.append(Flash(*end, aperture, shape, self.dark, attributes))
            return
        width = None if aperture.diameter is None else round(aperture.diameter * self.scale)
        self.items.append(
            Stroke(
                start, end, aperture, width, shape, self.dark, attributes, center, self.mode == 2 and center is not None
            )
        )

    def flash_block(self, block, at):
        for item in block.items:
            shape = _turned(item.polygons(), self.mirror, self.turn, self.scale)
            dark = item.dark if self.dark else not item.dark
            attributes = {**item.attributes, **self.attributes.object}
            self.items.append(Area(poly.moved(shape, *at), dark, attributes))

    def finish_region(self):
        rings = []
        for ring in self.contours or ():
            ring = ring[:-1] if len(ring) > 1 and ring[0] == ring[-1] else ring
            if len(ring) > 2:
                rings.append(ring)
        if rings:
            self.items.append(Region(rings, self.dark, self.region_attributes, self.attributes.aperture))
        self.contours = None


def _shifted(item, dx, dy):
    def to(p):
        return p and (p[0] + dx, p[1] + dy)

    if isinstance(item, Flash):
        return Flash(item.x + dx, item.y + dy, item.aperture, item.shape, item.dark, item.attributes)
    if isinstance(item, Stroke):
        return Stroke(
            to(item.start),
            to(item.end),
            item.aperture,
            item.width,
            item.shape,
            item.dark,
            item.attributes,
            to(item.center),
            item.clockwise,
        )
    if isinstance(item, Region):
        rings = [[to(p) for p in ring] for ring in item.contours]
        return Region(rings, item.dark, item.attributes, item.aperture_attributes)
    return Area(poly.moved(item.shape, dx, dy), item.dark, item.attributes)


# ---------------------------------------------------------------------------------------------------- Excellon
class _Excellon:
    """Holes come out as Flash, milled slots as Stroke, tools as round apertures."""

    def __init__(self, text):
        self.lines = text.splitlines()
        self.layer = Layer("excellon", unit=INCH)
        self.attributes = _Attributes(self.layer)
        self.whole, self.parts = None, None
        self.zeros = "leading"  # the zeros that are left out
        self.tool = None
        self.x = self.y = 0
        self.routing = self.down = self.incremental = False
        self.mode = 0

    def say(self, what):
        if len(self.layer.problems) < 100 and what not in self.layer.problems:
            self.layer.problems.append(what)

    def read(self):
        header = False
        for number, line in enumerate(self.lines, 1):
            line = line.strip()
            try:
                if line.startswith(";"):
                    self.remark(line[1:].strip())
                elif line == "M48":
                    header = True
                elif line in ("%", "M95"):
                    header = False
                elif line in ("M30", "M00"):
                    break
                elif header and not re.match(r"T\d+", line):
                    self.setting(line)
                elif line:
                    self.command(line)
            except (ValueError, IndexError, KeyError) as error:
                self.say(tr("line {line}: {found} ({error})", line="%d" % (number,), found=line[:60], error=str(error)))
        return self.layer

    def remark(self, text):
        if text.startswith("#@!"):
            text = text[3:].strip()
            if text[:2] in ("TF", "TA", "TO", "TD"):
                self.attributes.command(text)
            return
        found = re.search(r"FILE_FORMAT\s*=\s*(\d):(\d)|FORMAT=\{(\d):(\d)", text)
        if found:
            self.whole, self.parts = (int(v) for v in found.groups() if v)
        if "suppress trailing" in text:
            self.zeros = "trailing"

    def setting(self, line):
        first, *more = line.split(",")
        if first in ("METRIC", "M71", "INCH", "M72"):
            self.layer.unit = MM if first in ("METRIC", "M71") else INCH
            for one in more:
                if one in ("LZ", "TZ"):  # the zeros that are kept
                    self.zeros = "trailing" if one == "LZ" else "leading"
                elif re.fullmatch(r"0+\.0+", one):
                    self.whole, self.parts = (len(half) for half in one.split("."))
        elif first == "ICI":
            self.incremental = more[:1] == ["ON"]
        elif first not in ("FMAT", "VER", "DETECT", "ATC", "R", "G90", "G05", "M47"):
            self.say(tr("{command} is not known", command=line[:40]))

    def number(self, text):
        if "." in text:
            return round(float(text) * self.layer.unit)
        metric = self.layer.unit == MM
        whole = 3 if self.whole is None and metric else 2 if self.whole is None else self.whole
        parts = 3 if self.parts is None and metric else 4 if self.parts is None else self.parts
        if self.zeros == "trailing":
            sign = "-" if text[0] == "-" else ""
            text = sign + text.lstrip("+-").ljust(whole + parts, "0")
        return round(int(text) * self.layer.unit / 10**parts)

    def place(self, text):
        found = {k: self.number(v) for k, v in re.findall(r"([XY])([-+]?[\d.]+)", text)}
        if self.incremental:
            return self.x + found.get("X", 0), self.y + found.get("Y", 0)
        return found.get("X", self.x), found.get("Y", self.y)

    def command(self, line):
        tool = re.match(r"T(\d+)", line)
        if tool:
            code = int(tool[1])
            size = re.search(r"C([\d.]+)", line)
            if size:
                wide = float(size[1])
                shape, diameter = _standard("C", (wide,), self.layer.unit)
                made = Aperture(code, "C", (wide,), shape, diameter, self.attributes.aperture)
                self.layer.apertures[code] = made
            if code:
                self.tool = self.layer.apertures.get(code)
                if self.tool is None:
                    self.say(tr("tool T{code} is not there", code="%d" % (code),))
            return
        repeat = re.match(r"R(\d+)(.*)", line)
        if repeat:
            dx, dy = (self.number(v) for v in self._pair(repeat[2]))
            for _ in range(min(int(repeat[1]), 100_000)):
                self.x, self.y = self.x + dx, self.y + dy
                self.hole()
            return
        for code in re.findall(r"G(\d+)", line.split("G85")[0]):
            self.general(int(code))
        if line in ("M15", "M16", "M17"):
            self.down = line == "M15"
            return
        if line in ("M71", "M72"):
            self.layer.unit = MM if line == "M71" else INCH
            return
        if "G85" in line:
            first, last = line.split("G85")
            self.x, self.y = self.place(first)
            start = self.x, self.y
            self.x, self.y = self.place(last)
            self.slot(start, (self.x, self.y))
        elif "X" in line or "Y" in line:
            start = self.x, self.y
            self.x, self.y = self.place(line)
            if not self.routing:
                self.hole()
            elif self.down and self.mode:
                self.mill(start, line)
        elif not line.startswith("G"):
            self.say(tr("{command} is not known", command=line[:40]))

    @staticmethod
    def _pair(text):
        found = dict(re.findall(r"([XY])([-+]?[\d.]+)", text))
        return found.get("X", "0"), found.get("Y", "0")

    def general(self, code):
        if code in (0, 1, 2, 3):
            self.routing, self.mode = True, code
        elif code == 5:
            self.routing = self.down = False
        elif code in (90, 91):
            self.incremental = code == 91
        elif code not in (40, 41, 42, 93):
            self.say(tr("G{code} is not known", code="%02d" % (code),))

    def hole(self):
        if self.tool is None:
            self.say(tr("a hole before a tool is chosen"))
            return
        self.layer.items.append(Flash(self.x, self.y, self.tool, self.tool.polygons, True, self.attributes.object))

    def slot(self, start, end, center=None, clockwise=False):
        if self.tool is None:
            self.say(tr("a slot before a tool is chosen"))
            return
        tool = self.tool
        self.layer.items.append(
            Stroke(start, end, tool, tool.diameter, tool.polygons, True, self.attributes.object, center, clockwise)
        )

    def mill(self, start, line):
        end = (self.x, self.y)
        center = None
        if self.mode in (2, 3):
            offset = {k: self.number(v) for k, v in re.findall(r"([IJ])([-+]?[\d.]+)", line)}
            radius = re.search(r"A([\d.]+)", line)
            if offset:
                center = start[0] + offset.get("I", 0), start[1] + offset.get("J", 0)
            elif radius:
                center = self._center(start, end, self.number(radius[1]))
        self.slot(start, end, center, self.mode == 2 and center is not None)

    def _center(self, start, end, radius):
        """The centre of the arc of at most half a turn with this radius."""
        half = math.dist(start, end) / 2
        if not half:
            return None
        up = math.sqrt(max(0.0, radius * radius - half * half)) * (-1 if self.mode == 2 else 1)
        nx, ny = -(end[1] - start[1]) / (2 * half), (end[0] - start[0]) / (2 * half)
        return round((start[0] + end[0]) / 2 + nx * up), round((start[1] + end[1]) / 2 + ny * up)


# --------------------------------------------------------------------------------------------- what others call
def read(text):
    """A Layer from the text of a Gerber or an Excellon file."""
    if text.startswith("\ufeff"):
        text = text[1:]
    if re.search(r"^\s*M48\s*$", text, re.M) or re.search(r"^T\d+(F\d+)?(S\d+)?C[\d.]+", text, re.M):
        return _Excellon(text).read()
    if re.search(r"%\s*(FS|MO|AD|AM|TF|LP|IN)|G04|^\s*[XYDG][-+\dXYIJD]*\*", text, re.M):
        return _Gerber(text).read()
    raise NotGerber(tr("this is neither a Gerber nor a drill file"))


def read_file(path):
    with open(path, encoding="utf-8", errors="replace", newline=None) as file:
        return read(file.read())
