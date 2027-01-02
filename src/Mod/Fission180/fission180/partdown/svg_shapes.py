# SPDX-License-Identifier: LGPL-2.1-or-later
"""The shapes that an SVG file shows, as closed and open rows of lines, arcs and cubic pieces in mm, y upwards, the lower
left corner of the page at (0, 0). Pure logic, no FreeCAD; the file is data: nothing that it names elsewhere is opened.

svg_tidy.py puts the parts that are used in their places first and leaves out what is never drawn."""

import math
import re
import xml.etree.ElementTree as ET

from .. import svg_tidy
from ..svg_tidy import _COUNTS, _NUMBER, _box, _local, fit, length
from . import drawn, svg_colors
from .shapes import Cubic, Line
from .text import Trouble
from ..i18n import tr

PIXEL = 25.4 / 96.0  # mm
FAINT = 0.5  # a shape of which less than this shows is faint
MOST = 60000  # lines and curves in one file
HANDED_ON = ("fill", "stroke", "fill-rule", "fill-opacity", "stroke-opacity", "stroke-width", "color", "visibility")
LOOKS = HANDED_ON + ("opacity", "display", "clip-path", "mask", "transform", "transform-origin", "marker", "marker-start",
                     "marker-mid", "marker-end")  # fmt: skip
SIZES = ("x", "y", "width", "height", "rx", "ry", "cx", "cy", "r")
FIRST = {"fill": "black", "fill-rule": "nonzero", "color": "black"}
GROUPS = ("svg", "g", "a")
SILENT = ("style", "title", "desc")
STATES = re.compile(r":(hover|focus|focus-within|focus-visible|active|visited|target)\b")

_ENTITY = re.compile(rb"<!ENTITY\s+(%\s+)?([\w.:-]+)\s+(\"[^\"]*\"|'[^']*'|[A-Z]+)")
_WORD = re.compile(r"(\*|[\w-]+)?((?:[.#][\w-]+)*)$")
_MOVE = re.compile(r"([a-zA-Z]+)\s*\(([^()]*)\)")


class Shape:
    """rows: [(pieces, whether the file closes it)]; fill, stroke: "#rrggbb" or None, and how much of each shows (0 to 1);
    names: the ids and labels of it and of the groups it is in."""

    __slots__ = ("rows", "rule", "fill", "fill_seen", "stroke", "stroke_seen", "names", "said")


class Page:
    def __init__(self):
        self.shapes, self.left = [], {}
        self.size, self.pixels = None, False  # (width, height) in mm; pixels: the file does not say how large its page is
        self.groups, self.ids = [], []  # names of the groups and of the shapes, in order

    def leave(self, what, many=1):
        self.left[what] = self.left.get(what, 0) + many


def read(data):
    """The Page of an SVG's bytes. Trouble says why it cannot be read, after the name of the file."""
    _no_tricks(data)
    try:
        root, tree, left = svg_tidy.drawn(data)
    except svg_tidy.TooMuch as exc:
        raise Trouble(str(exc))
    except (ET.ParseError, ValueError, LookupError, RecursionError) as exc:
        raise Trouble(tr("it is no SVG that can be read ({error})", error=str(exc)[:80]))
    if tree is None:
        raise Trouble(tr("it is no SVG file"))
    page = Page()
    page.left.update(left)
    _Reader(page, root).all(tree)
    return page


def _no_tricks(data):
    """Names for texts can stand for each other and grow without end; those that programs write are a few short ones."""
    much = 0
    for _parameter, name, said in _ENTITY.findall(data):
        if said[:1] not in (b'"', b"'") or b"&" in said or b"%" in said:
            raise Trouble(tr("it takes parts of itself from other places, which is not read"))
        much += len(said) * data.count(b"&" + name + b";")
    if much > 4 * len(data) + 1000:
        raise Trouble(tr("it repeats parts of itself without end"))


# ---- its style sheets


def _rules(root, page):
    """[(weight, [selectors, the last one first], {name: value}, important names)]"""
    out = []
    for item in root.iter():
        if _local(item.tag) != "style":
            continue
        text = re.sub(r"/\*.*?\*/|<!--|-->", "", item.text or "", flags=re.S)
        text, others = _without_at(text)
        for names, declared in re.findall(r"([^{}]+)\{([^{}]*)\}", text):
            said, strong = _declared(declared)
            if not said:
                continue
            for name in names.split(","):
                if STATES.search(name):  # (nothing points at a drawing on paper)
                    continue
                found = _selector(name)
                if found is None:
                    others += 1
                    continue
                weight = [sum(len(part[k]) for part, _direct in found) for k in (1, 2)] + [
                    sum(part[0] is not None for part, _direct in found)]  # fmt: skip
                out.append((weight, len(out), found, said, strong))
        if others:
            page.leave("rules", others)
    return sorted(out, key=lambda rule: rule[:2])


def _without_at(text):
    """The style sheet without its @-blocks, and how many of these could change a drawing."""
    out, others, at = [], 0, 0
    while True:
        k = text.find("@", at)
        if k < 0:
            return "".join(out) + text[at:], others
        out.append(text[at:k])
        name, end, deep = re.match(r"@([\w-]*)", text[k:]).group(1), k, 0
        while end < len(text):
            deep += (text[end] == "{") - (text[end] == "}")
            if (text[end] == "}" and deep <= 0) or (text[end] == ";" and not deep):
                break
            end += 1
        others += name in ("media", "import", "supports", "layer", "scope")
        at = end + 1


def _declared(text):
    said, strong = {}, set()
    for part in (text or "").split(";"):
        name, _colon, value = part.partition(":")
        name = name.strip().lower()
        if name in LOOKS + SIZES + ("d",) and value.strip():
            if "!important" in value:
                strong.add(name)
            said[name] = value.replace("!important", "").strip()
    return said, strong


def _selector(text):
    """[((tag or None, ids, classes), whether what stands before it has to be right above it)], the last one first."""
    out, direct = [], False
    for word in reversed(text.replace(">", " > ").split()):
        if word == ">":
            direct = True
            continue
        found = _WORD.match(word)
        if not found:
            return None
        marks = re.findall(r"[.#][\w-]+", found.group(2))
        tag = found.group(1) if found.group(1) not in (None, "*") else None
        if out:
            out[-1] = (out[-1][0], direct)
        out.append(((tag, [m[1:] for m in marks if m[0] == "#"], [m[1:] for m in marks if m[0] == "."]), False))
        direct = False
    return out or None


def _fits(found, line):
    """Does a selector mean the last one of a line of elements [(tag, id, classes)]?"""

    def one(part, item):
        tag, ids, classes = part
        return (tag is None or tag == item[0]) and all(i == item[1] for i in ids) and all(c in item[2] for c in classes)

    if not one(found[0][0], line[-1]):
        return False
    if len(found) == 1:
        return True
    above = line[:-1]
    if found[0][1]:
        return bool(above) and _fits(found[1:], above)
    return any(_fits(found[1:], above[:k]) for k in range(len(above), 0, -1))


# ---- places


def _times(m, n):
    """First n, then m; a matrix is (a, b, c, d, e, f): x' = a x + c y + e, y' = b x + d y + f."""
    a, b, c, d, e, f = m
    g, h, i, j, k, l = n  # noqa: E741
    return a * g + c * h, b * g + d * h, a * i + c * j, b * i + d * j, a * k + c * l + e, b * k + d * l + f


def _moves(text):
    """The matrix of a transform; Trouble when it is none."""
    out, rest = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0), _MOVE.sub("", text).strip(" ,\t\r\n")
    if rest and rest != "none":
        raise Trouble(tr('it places a shape in a way that is not read: "{text}"', text=text[:60]))
    for name, said in _MOVE.findall(text):
        values = [float(v) for v in _NUMBER.findall(said)]
        units = set(re.findall(r"[a-z%]+", _NUMBER.sub("", said.lower())))
        many, made = len(values), None
        if units <= {"px"} and name == "matrix" and many == 6:
            made = tuple(values)
        elif units <= {"px"} and name in ("translate", "translateX", "translateY") and many in (1, 2):
            x, y = values[0], values[1] if many == 2 else 0.0
            made = (1.0, 0.0, 0.0, 1.0, *((0.0, x) if name == "translateY" else (x, y)))
        elif not units and name == "scale" and many in (1, 2):
            made = (values[0], 0.0, 0.0, values[-1], 0.0, 0.0)
        elif units <= {"deg"} and name == "rotate" and many in (1, 3):
            c, s = math.cos(math.radians(values[0])), math.sin(math.radians(values[0]))
            x, y = values[1:] or (0.0, 0.0)
            made = (c, s, -s, c, x - c * x + s * y, y - s * x - c * y)
        elif units <= {"deg"} and name in ("skewX", "skewY") and many == 1:
            k = math.tan(math.radians(values[0]))
            made = (1.0, 0.0, k, 1.0, 0.0, 0.0) if name == "skewX" else (1.0, k, 0.0, 1.0, 0.0, 0.0)
        if made is None:
            raise Trouble(tr('it places a shape in a way that is not read: "{text}"', text="%s(%s)" % (name, said[:40])))
        out = _times(out, made)
    return out


# ---- the walk


class _Reader:
    def __init__(self, page, root):
        self.page, self.rules, self.many = page, _rules(root, page), 0

    def all(self, tree):
        page, view = self.page, _box(tree.get("viewBox"))
        said = [tree.get(k) or "" for k in ("width", "height")]
        size = [None if v.strip().endswith("%") else length(v) for v in said]
        page.pixels = None in size
        if view and None in size:
            size = list(view[2:])
        if None in size or min(size) <= 0:
            size, high = None, 0.0
        else:
            high = size[1]
            page.size = size[0] * PIXEL, size[1] * PIXEL
        sx, sy, dx, dy = fit(view, size, tree.get("preserveAspectRatio")) if view and size else (1.0, 1.0, 0.0, 0.0)
        self.port = tuple(view[2:]) if view else tuple(size) if size else None
        matrix = (PIXEL * sx, 0.0, 0.0, -PIXEL * sy, PIXEL * dx, PIXEL * (high - dy))
        self.element(tree, matrix, dict(FIRST), 1.0, (), [])

    def said_of(self, item, line):
        """What its attributes, the style sheets and its own style say of it; the last one counts."""
        out = {k: item.get(k) for k in LOOKS if item.get(k)}
        out.update((k, item.get(k)) for k in SIZES + ("d",) if item.get(k) is not None)
        strong = {}
        for _weight, _k, found, said, important in self.rules:
            if _fits(found, line):
                out.update(said)
                strong.update((k, said[k]) for k in important)
        said, important = _declared(item.get("style"))
        out.update(said)
        out.update({k: v for k, v in strong.items() if k not in important})
        return out

    def element(self, item, matrix, above, seen, names, line):
        name = _local(item.tag)
        if not name or name in SILENT:
            return
        line = line + [(name, item.get("id"), (item.get("class") or "").split())]
        said, looks = self.said_of(item, line), dict(above)
        looks.update((k, said[k]) for k in HANDED_ON if said.get(k, "inherit") != "inherit")
        if said.get("display") == "none":
            self.page.leave("hidden", sum(_local(one.tag) in svg_tidy.SHAPES for one in item.iter()))
            return
        seen *= _much(said.get("opacity"))
        for key in ("clip-path", "mask"):
            if said.get(key, "none") != "none":
                self.page.leave("clipping")
        if said.get("transform-origin") and said.get("transform"):
            raise Trouble(tr("it turns a shape about a point given by transform-origin, which is not read"))
        if said.get("transform"):
            matrix = _times(matrix, _moves(said["transform"]))
        label = next((v for k, v in item.attrib.items() if k.endswith("}label") or k == "inkscape:label"), None)
        own = tuple(v for v in (item.get("id"), label) if v)
        names = names + own
        if name in GROUPS:
            if own and line[1:]:
                before = len(self.page.shapes)
            for child in item:
                self.element(child, matrix, looks, seen, names, line)
            if own and line[1:] and len(self.page.shapes) > before:
                self.page.groups.append(label or own[0])
            return
        if name in ("text", "image"):
            self.page.leave(name)
            return
        if looks.get("visibility", "visible") != "visible":
            self.page.leave("hidden")
            return
        if any(said.get(k, "none") != "none" for k in LOOKS if k.startswith("marker")):
            self.page.leave("markers")
        rows = self.rows(name, item, said, matrix)
        if rows is None:
            self.page.leave("other")
            return
        self.many += sum(len(row) for row, _closed in rows)
        if self.many > MOST:
            raise Trouble(tr("it has more than {most} lines and curves", most=MOST))
        shape = Shape()
        shape.rows, shape.names, shape.said = [row for row in rows if row[0]], names, label or item.get("id")
        shape.rule = "evenodd" if looks["fill-rule"] == "evenodd" else "nonzero"
        shape.fill, shape.fill_seen = self.paint(looks, "fill", seen)
        shape.stroke, shape.stroke_seen = self.paint(looks, "stroke", seen)
        wide = length(looks.get("stroke-width") or "1", 1.0)
        if wide is not None and wide <= 0:
            shape.stroke = None
        if shape.rows:
            self.page.shapes.append(shape)
            if own:
                self.page.ids.append(label or own[0])

    def paint(self, looks, key, seen):
        said = looks.get(key) or "none"
        if said.strip().lower() == "currentcolor":
            said = looks["color"]
        found, part = svg_colors.color(said)
        return found, part * seen * _much(looks.get(key + "-opacity"))

    # ---- one shape

    def number(self, said, key, first=0.0):
        """A size of a shape; None when its unit is not known."""
        if said.get(key) in (None, "auto"):
            return first
        port = self.port
        whole = None
        if port:
            whole = {"x": port[0], "w": port[0], "c": port["cxcy".find(key) // 2], "y": port[1], "h": port[1]}.get(key[0])
            if key in ("rx", "ry"):
                whole = port[key == "ry"]
            elif key == "r":
                whole = math.hypot(*port) / math.sqrt(2.0)
        return length(said[key], whole)

    def rows(self, name, item, said, m):
        """[(pieces, whether it is closed)], None for a kind or a size that is not known."""

        def at(x, y):
            return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]

        def bent(x, y, rx, ry, t0, t1):
            u, v = (m[0] * rx, m[1] * rx), (m[2] * ry, m[3] * ry)
            return drawn.conic(at(x, y), u, v, math.radians(t0), math.radians(t1))

        def lines(points, closed):
            row = [Line(at(*a), at(*b)) for a, b in zip(points, points[1:]) if a != b]
            return [(drawn.closed(row) if row and closed else row, closed)]

        if name == "path":
            data = said.get("d") or ""
            if data.startswith("path("):
                data = data[5:].strip(" ()\"'")
            rows, whole = path(data, m)
            if not whole:
                self.page.leave("broken")
            return rows
        if name in ("polyline", "polygon"):
            values = [float(v) for v in _NUMBER.findall(item.get("points") or "")]
            return lines(list(zip(values[::2], values[1::2])), name == "polygon")
        if name == "line":
            ends = [length(item.get(k) or "0", self.port and self.port[k[0] == "y"]) for k in ("x1", "y1", "x2", "y2")]
            return None if None in ends else lines([ends[:2], ends[2:]], False)
        if name in ("circle", "ellipse"):
            x, y = self.number(said, "cx"), self.number(said, "cy")
            rx, ry = (self.number(said, k, None if said.get(k) in (None, "auto") else 0.0) for k in ("rx", "ry"))
            if name == "circle":
                rx = ry = self.number(said, "r")
            elif said.get("rx") in (None, "auto") or said.get("ry") in (None, "auto"):
                rx = ry = rx if rx is not None else ry
            if None in (x, y) or (rx is None and (said.get("rx") or said.get("ry"))):
                return None
            return [(bent(x, y, rx, ry, 0, 360), True)] if rx and ry and min(rx, ry) > 0 else []
        if name != "rect":
            return None
        x, y, w, h = (self.number(said, k) for k in ("x", "y", "width", "height"))
        rx, ry = (self.number(said, k, -1.0) for k in ("rx", "ry"))
        if None in (x, y, w, h, rx, ry):
            return None
        if w <= 0 or h <= 0:
            return []
        rx, ry = (rx if rx >= 0 else ry), (ry if ry >= 0 else rx)
        rx, ry = min(rx, w / 2.0), min(ry, h / 2.0)
        if min(rx, ry) <= 0:
            return lines([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True)
        row = []
        for cx, cy, turn in ((x + w - rx, y + ry, -90), (x + w - rx, y + h - ry, 0), (x + rx, y + h - ry, 90), (x + rx, y + ry, 180)):
            corner = bent(cx, cy, rx, ry, turn, turn + 90)
            if row and math.dist(row[-1].b, corner[0].a) > 1e-9:
                row.append(Line(row[-1].b, corner[0].a))
            elif row:
                corner[0] = drawn.ending(corner[0], row[-1].b, corner[0].b)
            row += corner
        return [(drawn.closed(row, 1e-9), True)]


def _much(text):
    """0 to 1 of an opacity."""
    try:
        value = float(text[:-1]) / 100.0 if text.strip().endswith("%") else float(text)
        return min(max(value, 0.0), 1.0)
    except (AttributeError, TypeError, ValueError):
        return 1.0


# ---- path data


def _commands(data):
    """([(letter, its numbers)], whether all of it could be read). A second set of numbers has its letter again, after an m
    the letter l."""
    out, at, letter = [], 0, ""

    def on(k):
        while k < len(data) and data[k] in " \t\r\n\f,":
            k += 1
        return k

    while True:
        at = on(at)
        if at >= len(data):
            return out, True
        if data[at].lower() in _COUNTS:
            letter = data[at]
            at += 1
            if letter in "zZ":
                out.append((letter, []))
                continue
        elif letter in "mM" and letter:
            letter = "l" if letter == "m" else "L"
        elif not letter or letter in "zZ":
            return out, False
        if not out and letter not in "mM":
            return out, False
        values = []
        for k in range(_COUNTS[letter.lower()]):
            at = on(at)
            if letter in "aA" and k in (3, 4):  # (a flag needs no space behind it)
                if data[at : at + 1] not in ("0", "1"):
                    return out, False
                values.append(float(data[at]))
                at += 1
                continue
            found = _NUMBER.match(data, at)
            if found is None:
                return out, False
            values.append(float(found.group(0)))
            at = found.end()
        out.append((letter, values))


def path(data, m):
    """([(pieces, whether it is closed)], whether all of it could be read) of a path, placed by the matrix m. (Up to an
    error it is drawn, as web browsers do.)"""
    commands, whole = _commands(data)
    rows, row = [], []

    def at(p):
        return m[0] * p[0] + m[2] * p[1] + m[4], m[1] * p[0] + m[3] * p[1] + m[5]

    def to(*points):
        spots = [at(p) for p in points]
        begin = row[-1].b if row else at(here)
        if len(points) == 1:
            if math.dist(begin, spots[0]) > 1e-9:
                row.append(Line(begin, spots[0]))
        elif any(math.dist(begin, p) > 1e-9 for p in spots):
            row.append(Cubic(begin, *spots))

    here = first = (0.0, 0.0)
    before, handle = "", None
    for letter, v in commands:
        kind, (x, y) = letter.lower(), here
        dx, dy = here if letter.islower() else (0.0, 0.0)
        if kind == "z":
            if row:
                rows.append((drawn.closed(row), True))
            row, here = [], first
        elif kind == "m":
            if row:
                rows.append((row, False))
            row, here = [], (v[0] + dx, v[1] + dy)
            first = here
        elif kind in "lhv":
            end = (v[0] + dx if kind != "v" else x), (v[-1] + dy if kind != "h" else y)
            to(end)
            here = end
        elif kind == "a":
            end = v[5] + dx, v[6] + dy
            made = _arc(here, end, v, m)
            if made is None:
                to(end)
            elif made:
                if row:
                    made[0] = drawn.ending(made[0], row[-1].b, made[0].b)
                row += made
            here = end
        else:
            points = [(v[k] + dx, v[k + 1] + dy) for k in range(0, len(v), 2)]
            if kind in "st":
                smooth = before in ("cs" if kind == "s" else "qt")
                points.insert(0, (2 * x - handle[0], 2 * y - handle[1]) if smooth and handle else here)
            handle = points[-2]
            if kind in "qt":
                (px, py), (ex, ey) = points
                points = [(x + 2 * (px - x) / 3, y + 2 * (py - y) / 3), (ex + 2 * (px - ex) / 3, ey + 2 * (py - ey) / 3), (ex, ey)]
            to(*points)
            here = points[-1]
        before = kind
    if row:
        rows.append((row, False))
    return rows, whole


def _arc(a, b, v, m):
    """The pieces of a path's arc (SVG 2, B.2.4); None when it is a line, [] when it is nothing."""
    rx, ry, lean, large, sweep = abs(v[0]), abs(v[1]), math.radians(v[2]), v[3], v[4]
    if a == b:
        return []
    if not rx or not ry:
        return None
    c, s = math.cos(lean), math.sin(lean)
    hx, hy = (a[0] - b[0]) / 2.0, (a[1] - b[1]) / 2.0
    x, y = c * hx + s * hy, -s * hx + c * hy
    much = (x / rx) ** 2 + (y / ry) ** 2
    if much > 1.0:
        rx, ry = rx * math.sqrt(much), ry * math.sqrt(much)
    under = (rx * ry) ** 2 - (rx * y) ** 2 - (ry * x) ** 2
    k = math.sqrt(max(under, 0.0) / ((rx * y) ** 2 + (ry * x) ** 2)) * (1.0 if large != sweep else -1.0)
    px, py = k * rx * y / ry, -k * ry * x / rx
    middle = c * px - s * py + (a[0] + b[0]) / 2.0, s * px + c * py + (a[1] + b[1]) / 2.0
    t0 = math.atan2((y - py) / ry, (x - px) / rx)
    t1 = math.atan2((-y - py) / ry, (-x - px) / rx)
    if sweep:
        while t1 <= t0:
            t1 += 2.0 * math.pi
    else:
        while t1 >= t0:
            t1 -= 2.0 * math.pi
    u, w = (c * rx, s * rx), (-s * ry, c * ry)

    def way(p):
        return m[0] * p[0] + m[2] * p[1], m[1] * p[0] + m[3] * p[1]

    def at(p):
        return way(p)[0] + m[4], way(p)[1] + m[5]

    made = drawn.conic(at(middle), way(u), way(w), t0, t1)
    if not made:
        return None
    made[0] = drawn.ending(made[0], at(a), made[0].b)
    made[-1] = drawn.ending(made[-1], made[-1].a, at(b))
    return made
