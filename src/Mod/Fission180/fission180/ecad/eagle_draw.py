# SPDX-License-Identifier: LGPL-2.1-or-later
"""What EAGLE draws (wires, arcs, circles, rectangles, polygons, texts, dimensions, frames) as our Graphics, its layers as
ours, and its design rules. Used by eagle_lib.py, eagle_sch.py and eagle_brd.py."""

import math
from collections import Counter

from . import geom, model
from .eagle_xml import Turn, length_of, lengths_of, middle_of_arc, turn_of
from .place import cos_sin
from .units import MM, angle as tidy

LINE_PITCH = 1.61  # of our letters (stroke_font.LINE)
ERROR = 2_000  # nm: how far the pieces of a flattened arc may be off

# EAGLE's layers with a meaning -> ours. The others get a "User.<n>" layer with EAGLE's name as its title
BOARD_LAYERS = {
    1: "F.Cu", 16: "B.Cu", 20: "Edge.Cuts", 21: "F.SilkS", 22: "B.SilkS", 25: "F.SilkS", 26: "B.SilkS", 27: "F.Fab", 28: "B.Fab",
    29: "F.Mask", 30: "B.Mask", 31: "F.Paste", 32: "B.Paste", 35: "F.Adhes", 36: "B.Adhes", 47: "Dwgs.User", 48: "Cmts.User",
    49: "Cmts.User", 51: "F.Fab", 52: "B.Fab",
}  # fmt: skip
TITLES = {
    17: "Pads", 18: "Vias", 19: "Unrouted", 23: "tOrigins", 24: "bOrigins", 33: "tFinish", 34: "bFinish", 37: "tTest", 38: "bTest",
    39: "tKeepout", 40: "bKeepout", 41: "tRestrict", 42: "bRestrict", 43: "vRestrict", 44: "Drills", 45: "Holes", 46: "Milling",
}  # fmt: skip
UNROUTED, MILLING, HIDDEN = 19, 46, (17, 18, 23, 24)
KEEPOUT = {39: "F.CrtYd", 40: "B.CrtYd"}
RESTRICT = {41: "F.Cu", 42: "B.Cu", 43: "*.Cu"}
MOST_USER = 45


class Layers:
    """The layers of one board: `numbers`: the copper layers it uses (1, 2, 15, 16)."""

    def __init__(self, numbers=(1, 16), nodes=()):
        self.copper = {number: "In%d.Cu" % at for at, number in enumerate(numbers)}
        self.copper[numbers[0]], self.copper[numbers[-1]] = "F.Cu", "B.Cu"
        self.titles = {**TITLES, **{int(one.number("number")): one.get("name") for one in nodes}}
        self.user = {}  # {EAGLE's number: "User.3"}
        self.missing = Counter()  # {copper layer that the board does not have: things on it}

    def name(self, number):
        if 1 <= number <= 16:
            found = self.copper.get(number)
            if found is None:
                self.missing[number] += 1
            return found or self.other(number)
        return BOARD_LAYERS.get(number) or self.other(number)

    def other(self, number):
        if number not in self.user:
            self.user[number] = "User.%d" % min(len(self.user) + 1, MOST_USER)
        return self.user[number]

    def made(self):
        """The model's Layers: the copper, the usual ones, and what name() was asked for."""
        found = model.default_layers(len(self.copper))
        titles = {}
        for number, name in self.user.items():
            titles.setdefault(name, []).append(self.titles.get(number) or str(number))
        for name, words in titles.items():
            found.append(model.Layer(name, "user", ", ".join(words), 37 + 2 * int(name[5:])))
        for number, name in self.copper.items():
            title = self.titles.get(number) or ""
            layer = next(one for one in found if one.name == name)
            layer.title = title if title.lower() not in ("top", "bottom", "") and not title.lower().startswith("route") else ""
        return found


# ------------------------------------------------------------------------------------------------- design rules
_DEFAULTS = {
    "layerSetup": "(1*16)", "mtCopper": "0.035mm " * 16, "mtIsolate": "1.5mm " + "0.2mm " * 14,
    "mdWireWire": "8mil", "mdWirePad": "8mil", "mdWireVia": "8mil", "mdPadPad": "8mil", "mdPadVia": "8mil", "mdViaVia": "8mil",
    "mdSmdPad": "0", "mdSmdVia": "0", "mdSmdSmd": "0", "mdCopperDimension": "40mil", "mdDrill": "8mil", "mdSmdStop": "0",
    "msWidth": "10mil", "msDrill": "24mil", "msMicroVia": "9.99mm",
    "rvPadTop": "0.25", "rvPadInner": "0.25", "rvPadBottom": "0.25", "rvViaOuter": "0.25", "rvViaInner": "0.25",
    "rlMinPadTop": "10mil", "rlMaxPadTop": "20mil", "rlMinPadInner": "10mil", "rlMaxPadInner": "20mil",
    "rlMinPadBottom": "10mil", "rlMaxPadBottom": "20mil", "rlMinViaOuter": "8mil", "rlMaxViaOuter": "20mil",
    "rlMinViaInner": "8mil", "rlMaxViaInner": "20mil", "rlMinMicroViaOuter": "4mil", "rlMaxMicroViaOuter": "20mil",
    "psTop": "-1", "psBottom": "-1", "psFirst": "-1", "psElongationLong": "100", "psElongationOffset": "100",
    "mvStopFrame": "1", "mvCreamFrame": "0", "mlMinStopFrame": "4mil", "mlMaxStopFrame": "4mil",
    "mlMinCreamFrame": "0", "mlMaxCreamFrame": "0", "mlViaStopLimit": "0",
    "srRoundness": "0", "srMinRoundness": "0", "srMaxRoundness": "0", "slThermalIsolate": "10mil", "slThermalsForVias": "0",
    "useDiameter": "13",
}  # fmt: skip


class DesignRules:
    """EAGLE's design rules by their names in the file; those that are missing at EAGLE's own first values."""

    def __init__(self, node=None):
        self.given = {one.get("name"): one.get("value") for one in node.all("param")} if node is not None else {}
        self.values = dict(_DEFAULTS, **self.given)

    def length(self, name):
        return length_of(self.values.get(name))

    def number(self, name, default=0.0):
        try:
            value = float(self.values.get(name, default))
        except ValueError:
            return default
        return value if math.isfinite(value) else default

    def lengths(self, name):
        return lengths_of(self.values.get(name))

    def between(self, size, share, least, most):
        low, high = self.length(least), self.length(most)
        return max(low, min(max(low, high), int(size * self.number(share) + 0.5)))

    def ring(self, drill, where):
        """The ring of copper round a hole. `where`: "PadTop", "PadInner", "PadBottom", "ViaOuter", "ViaInner"."""
        return self.between(drill, "rv" + where, "rlMin" + where, "rlMax" + where)

    _DIAMETER = {"PadTop": 1, "PadInner": 2, "PadBottom": 4, "ViaOuter": 8, "ViaInner": 16}

    def size(self, drill, diameter, where):
        """A pad's or via's copper: what the rules' ring asks for, or the drawn diameter where that is more."""
        made = drill + 2 * self.ring(drill, where)
        counts = int(self.number("useDiameter", 13)) & self._DIAMETER[where]
        return max(made, diameter) if counts else made

    def stop(self, size):
        return self.between(size, "mvStopFrame", "mlMinStopFrame", "mlMaxStopFrame")

    def cream(self, size):
        return self.between(size, "mvCreamFrame", "mlMinCreamFrame", "mlMaxCreamFrame")

    def roundness(self, short, given):
        """The corner's radius of an SMD pad as a share of its shorter side (0 to 0.5)."""
        if short <= 0:
            return 0
        radius = self.between(short / 2, "srRoundness", "srMinRoundness", "srMaxRoundness")
        return min(0.5, max(radius / short, given / 200.0))

    @property
    def copper(self):
        """The numbers of the copper layers, from the setup "(1*2+15*16)"."""
        import re

        text = re.sub(r"\[\s*\d+\s*:|:\s*\d+\s*\]", "", self.values["layerSetup"])  # (what blind vias are drilled through)
        numbers = sorted({int(one) for one in re.findall(r"\d+", text) if 1 <= int(one) <= 16} | {1, 16})
        return numbers

    def bonded(self, number):
        """The layers under `number` are joined by prepreg ("+"), not a core ("*")."""
        import re

        return re.search(r"(?<!\d)%d[\])\s]*\+" % number, self.values["layerSetup"]) is not None


# ------------------------------------------------------------------------------------------------------ frames
class Frame:
    """From EAGLE's coordinates (nm, y up) to ours: y down and moved by (dx, dy), or `up`: as they are (library symbols)."""

    def __init__(self, dx=0, dy=0, up=False):
        self.dx, self.dy, self.sign = dx, dy, 1 if up else -1
        self.up = up

    def __call__(self, point):
        return _whole(point[0]) + self.dx, self.sign * _whole(point[1]) + self.dy


def _whole(value):
    return value if isinstance(value, int) else int(math.floor(value + 0.5))


def wire_points(node):
    """The 2 ends of a wire, or 3 points of an arc; EAGLE's coordinates."""
    start, end = node.ends()
    curve = node.number("curve")
    if abs(curve) < 0.01 or start == end:
        return [start, end]
    middle = middle_of_arc(start, end, max(-359.9, min(359.9, curve)))
    if math.dist(middle, ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)) < 50:  # (flatter than our unit can say)
        return [start, end]
    return [start, middle, end]


def outline_of(node):
    """A polygon's corners, its arcs as fine chains; EAGLE's coordinates."""
    corners = node.all("vertex")
    out = []
    for at, one in enumerate(corners):
        start, end = one.point(), corners[(at + 1) % len(corners)].point()
        out.append(start)
        curve = one.number("curve")
        if abs(curve) >= 0.01 and start != end:
            middle = middle_of_arc(start, end, max(-359.9, min(359.9, curve)))
            out += geom.arc_points(start, tuple(_whole(v) for v in middle), end, ERROR)[1:-1]
    return [p for n, p in enumerate(out) if p != out[n - 1]] if len(out) > 1 else out


def rectangle_of(node):
    """A rectangle's 4 corners; it is turned about its middle."""
    (x1, y1), (x2, y2) = node.ends()
    turn = turn_of(node)
    corners = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
    if turn.angle % 180 == 0:
        return corners
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    c, s = cos_sin(turn.angle)
    return [(_whole(cx + (x - cx) * c - (y - cy) * s), _whole(cy + (x - cx) * s + (y - cy) * c)) for x, y in corners]


_STYLES = {"longdash": "dash", "shortdash": "dot", "dashdot": "dash_dot"}


def drawn(node, frame, layer="", unit=0):
    """[Graphic] of a drawing element (not of texts: see text()), [] for one that draws nothing."""
    width, tag = node.nm("width", 0), node.tag
    more = {"layer": layer, "unit": unit}
    if tag == "wire":
        points = [frame(p) for p in wire_points(node)]
        kind = "arc" if len(points) == 3 else "line"
        return [model.Graphic(kind, points, width, line=_STYLES.get(node.get("style"), ""), **more)]
    if tag == "circle":
        x, y = node.point()
        radius = abs(node.nm("radius"))
        if not radius:
            return []
        fill = "" if width else "solid"  # (a circle without a line is a full one)
        return [model.Graphic("circle", [frame((x, y)), frame((x + radius, y))], width, fill, **more)]
    if tag == "rectangle":
        corners = rectangle_of(node)
        if turn_of(node).angle % 90:
            return [model.Graphic("poly", [frame(p) for p in corners], 0, "solid", **more)]
        return [model.Graphic("rect", [frame(corners[0]), frame(corners[2])], 0, "solid", **more)]
    if tag == "polygon":
        corners = [frame(p) for p in outline_of(node)]
        if len(corners) < 2:
            return []
        fill = {"hatch": "cross_hatch" if layer else "", "cutout": ""}.get(node.get("pour"), "solid")
        return [model.Graphic("poly", corners, width, fill, **more)]
    if tag == "frame":
        return _frame(node, frame, more)
    return []


def _frame(node, frame, more):
    """A drawing frame: two rectangles, the marks between them, letters and numbers."""
    (x1, y1), (x2, y2) = node.ends()
    x1, x2, y1, y2 = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
    edge = min(int(3.81 * MM), (x2 - x1) // 4, (y2 - y1) // 4)
    left, right = edge * node.yes("border-left", True), edge * node.yes("border-right", True)
    top, bottom = edge * node.yes("border-top", True), edge * node.yes("border-bottom", True)
    out = [model.Graphic("rect", [frame((x1, y1)), frame((x2, y2))], 0, **more)]
    if left or right or top or bottom:
        out.append(model.Graphic("rect", [frame((x1 + left, y1 + bottom)), frame((x2 - right, y2 - top))], 0, **more))
    columns, rows = (max(1, min(100, int(node.number(name, 1)))) for name in ("columns", "rows"))

    def line(a, b):
        out.append(model.Graphic("line", [frame(a), frame(b)], 0, **more))

    def letter(text, x, y):
        out.append(model.Graphic("text", [frame((x, y))], text=text, style=model.TextStyle(height=max(1, edge // 2)), **more))

    for at in range(columns):
        x, step = x1 + (x2 - x1) * at // columns, (x2 - x1) // columns
        for room, a, b, middle in ((top, y2 - top, y2, y2 - top // 2), (bottom, y1, y1 + bottom, y1 + bottom // 2)):
            if room and columns > 1:
                letter(str(at + 1), x + step // 2, middle)
                if at:
                    line((x, a), (x, b))
    for at in range(rows):
        y, step = y2 - (y2 - y1) * at // rows, (y2 - y1) // rows
        for room, a, b, middle in ((left, x1, x1 + left, x1 + left // 2), (right, x2 - right, x2, x2 - right // 2)):
            if room and rows > 1:
                letter(chr(65 + at % 26), middle, y - step // 2)
                if at:
                    line((a, y), (b, y))
    return out


# ------------------------------------------------------------------------------------------------------- texts
_SWAP = {"left": "right", "right": "left", "top": "bottom", "bottom": "top", "": ""}


def style_of(node):
    """A text's TextStyle, not turned: its size, pen and which corner stands at its place."""
    words = node.get("align", "bottom-left").split("-")
    size = max(1, node.nm("size", int(1.27 * MM)))
    ratio = max(0, min(31, node.number("ratio", 8)))
    return model.TextStyle(
        height=size, thickness=max(1, int(size * ratio / 100)), line_spacing=round((1 + node.number("distance", 50) / 100) / LINE_PITCH, 4),
        justify=next((one for one in words if one in ("left", "right")), ""),
        vertical=next((one for one in words if one in ("top", "bottom")), ""),
    )  # fmt: skip


def stand(style, turn, owner=Turn()):
    """How a text stands on the board: (angle, TextStyle). `owner`: how the part it belongs to is turned. EAGLE writes every text to be read
    from below or from the right, over the same place, unless it says "spin"."""
    turn = turn.on(owner)
    angle, style = turn.after, style.copy()
    style.mirror = turn.mirror
    if 90 < turn.angle <= 270 and not turn.spin:
        angle = tidy(angle + 180)
        style.justify, style.vertical = _SWAP[style.justify], _SWAP[style.vertical]
    return angle, style


def text(node, frame, layer="", unit=0, words=None):
    """The Graphic of a <text> on a board or in a package."""
    turn = turn_of(node)
    angle, style = stand(style_of(node), turn)
    return model.Graphic(
        "text", [frame(node.point())], text=node.text if words is None else words, layer=layer, unit=unit, angle=angle, style=style,
        upright=not turn.spin and not 90 < angle <= 270,
    )  # fmt: skip


def sheet_text(node, frame, unit=0, words=None):
    """The Graphic of a <text> of a schematic or a symbol: there the drawing itself keeps it readable (place.symbol_text)."""
    turn = turn_of(node)
    style = style_of(node)
    angle = turn.after
    if turn.mirror:  # (never drawn mirrored on a sheet: it goes the other way from its place)
        style.justify = _SWAP[style.justify]
    return model.Graphic("text", [frame(node.point())], text=node.text if words is None else words, unit=unit, angle=angle, style=style)


# -------------------------------------------------------------------------------------------------- dimensions
def dimension(node, frame, layer="", unit=0):
    """A dimension as lines and its number: [Graphic]."""
    a, b = node.ends()
    c = node.nm("x3", b[0]), node.nm("y3", b[1])
    kind = node.get("dtype", "parallel")
    more = {"layer": layer, "unit": unit}
    width = node.nm("width", int(0.13 * MM))
    size = node.nm("textsize", int(1.27 * MM))
    out = []

    def line(p, q):
        if p != q:
            out.append(model.Graphic("line", [frame(p), frame(q)], width, **more))

    spot, words, angle = c, "", 0
    if kind in ("parallel", "horizontal", "vertical"):
        dx, dy = (b[0] - a[0], b[1] - a[1]) if kind == "parallel" else (1, 0) if kind == "horizontal" else (0, 1)
        long = math.hypot(dx, dy)
        if long:
            ux, uy = dx / long, dy / long

            def foot(p):
                along = (p[0] - c[0]) * ux + (p[1] - c[1]) * uy
                return _whole(c[0] + along * ux), _whole(c[1] + along * uy)

            p, q = foot(a), foot(b)
            line(a, p)
            line(b, q)
            line(p, q)
            spot, words = ((p[0] + q[0]) // 2, (p[1] + q[1]) // 2), _amount(node, math.dist(p, q))
            angle = tidy(math.degrees(math.atan2(uy, ux)))
            angle = tidy(angle + 180) if 90 < angle <= 270 else angle
    elif kind in ("radius", "diameter"):
        line(a, b)
        line(b, c)
        long = math.dist(a, b)
        words = ("R" if kind == "radius" else "Ø") + _amount(node, long)
    else:  # leader, angle
        line(a, b)
        line(b, c)
        if kind == "angle":
            first, last = math.atan2(b[1] - a[1], b[0] - a[0]), math.atan2(c[1] - a[1], c[0] - a[0])
            words = "%.1f°" % (math.degrees(last - first) % 360)
    if words:
        style = model.TextStyle(height=size, thickness=int(size * node.number("textratio", 8) / 100), vertical="bottom", mirror=layer.startswith("B."))
        out.append(model.Graphic("text", [frame(spot)], text=words, angle=angle, style=style, **more))
    return out


def _amount(node, value):
    unit = node.get("unit", "mm")
    places = max(0, min(6, int(node.number("precision", 2))))
    text = "%.*f" % (places, value / {"mm": MM, "mic": 1000, "mil": 25_400, "inch": 25_400_000}.get(unit, MM))
    shown = {"mm": "mm", "mic": "um", "mil": "mil", "inch": '"'}.get(unit, "mm")
    return text + (shown if node.yes("visible") else "")
