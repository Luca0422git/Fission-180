# SPDX-License-Identifier: LGPL-2.1-or-later
"""An SVG file with what FreeCAD's reader gets wrong put right before it is read (no FreeCAD here;
dxf_tidy.py is the same for DXF). Found by drawing each case with hand-worked sizes, 2026-12-22:

  - arc flags written together ("a20 20 0 0140 0", as programs that shrink SVGs write them): the
    whole drawing came in empty
  - parts that are never drawn themselves came in as curves: clip paths, masks, patterns, markers,
    symbols, and what is hidden (display none, visibility hidden, also by a style sheet's class)
  - a symbol was placed at its own size, not the size it is used at; an SVG inside an SVG lost its
    place and scale; the content of a link (<a>) its transform
  - a rounded corner bigger than half the rectangle folded over itself
  - a file that gives only its width, or only its height, came in at another scale

tidy(data) gives the bytes to read, or None when the file is fine as it is."""

import re
import xml.etree.ElementTree as ET

SVG = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"
PREFIXES = {
    XLINK: "xlink",
    "http://www.inkscape.org/namespaces/inkscape": "inkscape",
    "http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd": "sodipodi",
}
MISTAKEN = {"clipPath", "mask", "pattern", "marker", "symbol", "foreignObject"}  # were drawn
NEVER_DRAWN = MISTAKEN | {
    "defs",
    "linearGradient",
    "radialGradient",
    "filter",
    "metadata",
    "script",
}
GROUPS = {"a": "g", "switch": "g"}  # drawn as a group is
SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "image"}
PIXELS = {
    "": 1.0,
    "px": 1.0,
    "mm": 96 / 25.4,
    "cm": 960 / 25.4,
    "in": 96.0,
    "pt": 96 / 72.0,
    "pc": 16.0,
}
MOST = 300000  # elements: a file that uses itself over and over ends here
DEEPEST = 40

_NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_LENGTH = re.compile(r"\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*([a-z%]*)\s*$")
_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
_COUNTS = {"m": 2, "l": 2, "h": 1, "v": 1, "c": 6, "s": 4, "q": 4, "t": 2, "a": 7, "z": 0}


class TooMuch(ValueError):
    """The file uses parts of itself without end."""


def _local(tag):
    """An SVG element's name; "" for a comment and for what a drawing program keeps for itself."""
    if not isinstance(tag, str):
        return ""
    if tag.startswith("{") and not tag.startswith("{%s}" % SVG):
        return ""
    return tag.rsplit("}", 1)[-1]


def length(text, whole=None):
    """A length in the drawing's units (pixels), None when it is not one; `whole`: what 100 % is."""
    match = _LENGTH.match(text or "")
    if match is None:
        return None
    value, unit = float(match.group(1)), match.group(2)
    if unit == "%":
        return None if whole is None else value * whole / 100.0
    return value * PIXELS[unit] if unit in PIXELS else None


# -- paths -----------------------------------------------------------------------------------------
def path_apart(d):
    """The path's data with every arc flag on its own, or None when they are already (or the data
    has an error: up to there it is drawn, as a web browser does)."""
    if "a" not in d and "A" not in d:
        return None
    out, at, together, command = [], 0, False, ""
    while True:
        while at < len(d) and d[at] in " \t\r\n\f,":
            at += 1
        if at >= len(d):
            break
        if d[at].lower() in _COUNTS:
            command = d[at]
            at += 1
            out.append(command)
            if command in "zZ":
                continue
        elif not command or command in "zZ":
            break
        values = []
        for index in range(_COUNTS[command.lower()]):
            while at < len(d) and d[at] in " \t\r\n\f,":
                at += 1
            if command in "aA" and index in (3, 4):
                if d[at : at + 1] not in ("0", "1"):
                    return None
                values.append(d[at])
                at += 1
                together = together or d[at : at + 1] not in (" ", ",", "\t", "\r", "\n")
                continue
            match = _NUMBER.match(d, at)
            if match is None:
                return None
            values.append(match.group(0))
            at = match.end()
        out.append(" ".join(values))
    return " ".join(out) if together else None


# -- what is hidden --------------------------------------------------------------------------------
def _said(text):
    """{"display": .., "visibility": ..} of a style's declarations."""
    found = {}
    for part in (text or "").split(";"):
        name, _colon, value = part.partition(":")
        if name.strip() in ("display", "visibility"):
            found[name.strip()] = value.replace("!important", "").strip()
    return found


def _sheet(root):
    """[(tag, class, id, what it says)] of the style sheets' plain rules on what is shown."""
    rules = []
    for item in root.iter():
        if _local(item.tag) != "style":
            continue
        text = re.sub(r"/\*.*?\*/", "", item.text or "", flags=re.S)
        for names, declared in _RULE.findall(text):
            said = _said(declared)
            for name in names.split(",") if said else ():
                match = re.fullmatch(r"\s*([\w-]*)(?:\.([\w-]+)|#([\w-]+))?\s*", name)
                if match and match.group(0).strip():
                    rules.append((match.group(1), match.group(2), match.group(3), said))
    return rules


# -- the file --------------------------------------------------------------------------------------
class _Tidy:
    def __init__(self, root):
        self.root = root
        self.rules = _sheet(root)
        self.ids = {}
        for item in root.iter():
            if item.get("id"):
                self.ids.setdefault(item.get("id"), item)
        self.changed = False
        self.count = 0
        self.left = {}  # {"hidden" | "foreignObject" | "elsewhere": how many are not drawn}

    def leave(self, what, many=1):
        if many:
            self.left[what] = self.left.get(what, 0) + many

    def shown(self, item, visible):
        """(drawn at all, visible) of an element whose parent is `visible`."""
        said = {k: item.get(k) for k in ("display", "visibility") if item.get(k)}
        classes = (item.get("class") or "").split()
        for tag, name, ident, words in self.rules:
            if tag and tag != _local(item.tag):
                continue
            if (name and name not in classes) or (ident and ident != item.get("id")):
                continue
            said.update(words)
        said.update(_said(item.get("style")))
        if said.get("visibility") not in (None, "inherit"):
            visible = said["visibility"] == "visible"
        return said.get("display") != "none", visible

    def run(self):
        root = self.root
        view = _box(root.get("viewBox"))
        size = [
            None if v.endswith("%") else length(v) for v in map(root.get, ("width", "height"), "%%")
        ]
        if view is not None and size.count(None) == 1:
            # one side given: the other follows the viewBox's proportions
            given = 0 if size[0] is not None else 1
            other = size[given] * view[3 - given] / view[2 + given]
            root.set(("width", "height")[given], "%rpx" % size[given])
            root.set(("width", "height")[1 - given], "%rpx" % other)
            self.changed = True
        port = (view[2], view[3]) if view else tuple(v or 100.0 for v in size)
        out = ET.Element("svg", dict(root.attrib))
        self.children(root, out, port, True, 0, ())
        return out

    def children(self, item, out, port, visible, depth, using):
        for child in item:
            self.element(child, out, port, visible, depth + 1, using)

    def element(self, item, out, port, visible, depth, using):
        name = _local(item.tag)
        if not name:
            return
        self.count += 1
        if self.count > MOST or depth > DEEPEST:
            raise TooMuch("the file uses parts of itself without end")  # no-tr
        if name in NEVER_DRAWN:
            self.changed = self.changed or name in MISTAKEN
            if name == "foreignObject":
                self.leave(name)
            return
        drawn, visible = self.shown(item, visible)
        if not drawn or (name in SHAPES and not visible):
            self.changed = True
            self.leave("hidden", sum(_local(one.tag) in SHAPES | {"use"} for one in item.iter()))
            return
        if name == "use":
            self.changed = True
            self.use(item, out, port, visible, depth, using)
            return
        if name == "svg":
            self.changed = True
            self.inner(
                item, out, port, visible, depth, using, item.get("width"), item.get("height")
            )
            return
        if name in GROUPS:
            self.changed = True
        if item.get("id"):
            using = using + (item,)  # (a part that uses itself is not drawn again in itself)
        made = ET.SubElement(out, GROUPS.get(name, name), dict(item.attrib))
        made.text = item.text
        if name == "path":
            apart = path_apart(item.get("d") or "")
            if apart is not None:
                made.set("d", apart)
                self.changed = True
        elif name == "rect":
            self.corners(made, port)
        self.children(item, made, port, visible, depth, using)

    def corners(self, made, port):
        """A rounded corner is at most half the side."""
        given = {k: length(made.get(k), port[k in ("ry", "height")]) for k in ("rx", "ry")}
        given = {k: v for k, v in given.items() if v is not None}
        wide, high = length(made.get("width"), port[0]), length(made.get("height"), port[1])
        if not given or wide is None or high is None:
            return
        rx = given.get("rx", given.get("ry"))
        ry = given.get("ry", given.get("rx"))
        if rx > wide / 2.0 + 1e-9 or ry > high / 2.0 + 1e-9:
            made.set("rx", repr(min(rx, wide / 2.0)))
            made.set("ry", repr(min(ry, high / 2.0)))
            self.changed = True

    def use(self, item, out, port, visible, depth, using):
        name = (item.get("href") or item.get("{%s}href" % XLINK) or "").strip()
        target = self.ids.get(name[1:]) if name.startswith("#") else None
        if target is None or target in using:
            if target is None and name and not name.startswith("#"):
                self.leave("elsewhere")  # (a part of another file, which is never opened)
            return
        using = using + (target,)
        made = ET.SubElement(out, "g", _kept(item))
        x, y = length(item.get("x"), port[0]) or 0.0, length(item.get("y"), port[1]) or 0.0
        if x or y:
            made = ET.SubElement(made, "g", {"transform": "translate(%r,%r)" % (x, y)})
        if _local(target.tag) in ("symbol", "svg"):
            drawn, visible = self.shown(target, visible)
            if drawn:
                wide = item.get("width") or target.get("width")
                high = item.get("height") or target.get("height")
                self.inner(target, made, port, visible, depth, using, wide, high)
        else:
            self.element(target, made, port, visible, depth + 1, using)

    def inner(self, item, out, port, visible, depth, using, wide, high):
        """A symbol, or an SVG inside the SVG: its own piece of the sheet, its own scale."""
        x, y = length(item.get("x"), port[0]) or 0.0, length(item.get("y"), port[1]) or 0.0
        size = [length(v, p) if v else p for v, p in zip((wide, high), port)]
        size = [p if v is None else v for v, p in zip(size, port)]
        if min(size) <= 0.0:
            return
        moves = ["translate(%r,%r)" % (x, y)] if x or y else []
        view = _box(item.get("viewBox"))
        if view is not None:
            sx, sy, dx, dy = fit(view, size, item.get("preserveAspectRatio"))
            moves.append("translate(%r,%r)" % (dx, dy))
            moves.append("scale(%r,%r)" % (sx, sy))
            size = view[2:]
        made = ET.SubElement(out, "g", _kept(item))
        if item.get("transform") or moves:
            made.set("transform", " ".join([item.get("transform")] * bool(item.get("transform")) + moves))
        self.children(item, made, tuple(size), visible, depth, using)


def _kept(item):
    """What a group that takes the place of a used part goes on saying: its looks too, which the shapes in it get from it
    (they were lost: a symbol of lines without a fill came out filled)."""
    placed = {"x", "y", "width", "height", "viewBox", "preserveAspectRatio", "href", "{%s}href" % XLINK}
    return {k: v for k, v in item.attrib.items() if k not in placed}


def _box(text):
    """(x, y, width, height) of a viewBox, or None."""
    values = [float(v) for v in _NUMBER.findall(text or "")]
    return values if len(values) == 4 and values[2] > 0 and values[3] > 0 else None


def fit(view, size, keep=None):
    """(scale x, scale y, move x, move y) that puts the viewBox into a piece of the sheet."""
    words = (keep or "xMidYMid meet").split()  # no-tr
    sx, sy = size[0] / view[2], size[1] / view[3]
    if words and words[0] == "none":
        return sx, sy, -view[0] * sx, -view[1] * sy
    s = max(sx, sy) if "slice" in words else min(sx, sy)
    place = {"Min": 0.0, "Mid": 0.5, "Max": 1.0}
    match = re.fullmatch(r"x(Min|Mid|Max)Y(Min|Mid|Max)", words[0] if words else "")
    ax, ay = [place[v] for v in match.groups()] if match else (0.5, 0.5)
    return (
        s,
        s,
        (size[0] - view[2] * s) * ax - view[0] * s,
        (size[1] - view[3] * s) * ay - view[1] * s,
    )


def _written(item, out, first=False):
    def escaped(text):
        for a, b in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ('"', "&quot;")):
            text = text.replace(a, b)
        return text

    out.append("<" + item.tag)
    if first:
        out.append(' xmlns="%s"' % SVG)
        out += [' xmlns:%s="%s"' % (prefix, uri) for uri, prefix in PREFIXES.items()]
    for name, value in item.attrib.items():
        if name.startswith("{"):
            uri, _brace, name = name[1:].partition("}")
            if uri not in PREFIXES:
                continue
            name = "%s:%s" % (PREFIXES[uri], name)
        out.append(' %s="%s"' % (name, escaped(value)))
    out.append(">" + escaped(item.text or ""))
    for child in item:
        _written(child, out)
    out.append("</%s>\n" % item.tag)


def drawn(data):
    """(the SVG's root as it is, the same with only what is drawn in it, {what is not drawn: how many}); (None, None, {})
    for another kind of file. Raises ValueError or ET.ParseError when it cannot be looked into."""
    root = ET.fromstring(data)
    if _local(root.tag) != "svg":
        return None, None, {}
    work = _Tidy(root)
    return root, work.run(), work.left


def tidy(data):
    """The bytes of an SVG FreeCAD reads right, or None when `data` is one already. Raises
    ValueError or ET.ParseError when it cannot be looked into."""
    root = ET.fromstring(data)
    if _local(root.tag) != "svg":
        return None
    work = _Tidy(root)
    made = work.run()
    if not work.changed:
        return None
    out = ['<?xml version="1.0" encoding="UTF-8"?>\n']
    _written(made, out, True)
    return "".join(out).encode("utf-8")
