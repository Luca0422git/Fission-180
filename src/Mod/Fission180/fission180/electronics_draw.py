# SPDX-License-Identifier: LGPL-2.1-or-later
"""The picture of an electronics sheet, board or library part: what it is made of, how it is found under the pointer
and how it is painted. No window here: electronics_canvas.py shows it, render() makes a QImage of it anywhere (the AI
tools, the documentation, a test), without a window too.

A **Scene** is a list of Layers (painted in that order) and of Items. An **Item** belongs to a `key` (the uid of the
thing it draws, or a tuple such as ("field", uid, "Value"): several items may have the same one; None: only looked at) and holds
primitives, plain tuples in whole nanometres, x to the right and **y down** as everywhere (model.py):

    ("line", [(x, y), ...], width, colour[, dash])    a chain with round ends; dash: "", "dash", "dot", "dash_dot"
    ("area", [ring, hole, ...], colour)               filled; a ring is [(x, y), ...]
    ("disc", x, y, radius, colour)
    ("ring", x, y, radius, width, colour)
    ("text", x, y, text, height, colour, angle, across, up[, how[, (width, pen, line spacing)]])
                                                      across "left" "middle" "right", up "top" "middle" "bottom": which side of
                                                      the text is at (x, y); how: a tuple of "bold", "italic", "mirror"; a width or pen of 0: the
                                                      height's. text_of() makes it from a model.TextStyle
    ("picture", x, y, width, height, bytes)           (x, y): its middle

`colour`: a role of the Palette ("wire", "F.Cu"), "#rrggbb" / "#rrggbbaa", or None: the item's layer's. A width of 0 is the thinnest
line that shows. Within one layer all areas are painted first, then lines, rings, discs and texts (that is what makes ten thousand
of them quick): what must lie over something else goes on a layer of its own.
"""

import functools
import math
import re

from .compat import QtCore, QtGui
from .ecad import stroke_font
from .ecad.model import TextStyle
from .ecad.place import cos_sin

INF = float("inf")
_DASH = {"dash": (6, 3), "dot": (1, 2.5), "dash_dot": (6, 2.5, 1, 2.5), "dash_dot_dot": (6, 2.5, 1, 2.5, 1, 2.5)}
TEXT_BAR_PX = 3.6  # a text lower than this many pixels is a grey bar
THIN = 1.0  # pixels: no line is thinner


# ------------------------------------------------------------------------------------------------- colours
_COPPER_INNER = ("#c9a227", "#3fae6a", "#c66bd0", "#d9803a", "#4fb8c8", "#a3b83f", "#8f7be0", "#cf5f86")
_BOARD = {
    "F.Cu": "#d9453f", "B.Cu": "#4a7de8", "F.SilkS": "#e9e2c4", "B.SilkS": "#b9a6e8", "F.Mask": "#a04fb5",
    "B.Mask": "#2f9d96", "F.Paste": "#a9a39a", "B.Paste": "#7fa7ad", "F.Adhes": "#a5548f", "B.Adhes": "#5c62b8",
    "F.Fab": "#b8b48c", "B.Fab": "#7d8fb5", "F.CrtYd": "#e07fd6", "B.CrtYd": "#56cfcf", "Edge.Cuts": "#efe05c",
    "Margin": "#e07ad0", "Dwgs.User": "#c9c9c9", "Cmts.User": "#7fa4e0", "Eco1.User": "#6fc07a", "Eco2.User": "#d6c45c",
    "pad": "#cfa545", "via": "#c9b98a", "hole": "#1b1d21", "npth": "#4fb0b8", "airwire": "#f2f2e6", "outline": "#efe05c",
    "pad_text": "#ffffff", "net_text": "#ffffff",
}
_BOARD_LIGHT = {
    "F.SilkS": "#7d6a2e", "B.SilkS": "#7a5fc0", "F.Fab": "#8a8455", "Edge.Cuts": "#a08a00", "outline": "#a08a00", "Dwgs.User": "#6a6f78",
    "airwire": "#4b4f57", "hole": "#ffffff", "F.Cu": "#d33a34", "B.Cu": "#2f66d6", "pad": "#b98a24", "via": "#a08d56", "F.CrtYd": "#c04fb4",
    "B.CrtYd": "#1f9c9c",
}
_COMMON = {"error": "#ff5a4d", "warning": "#ffb02e", "accepted": "#8a94a3", "probe": "#ffd84d"}
DARK = dict(
    _BOARD, **_COMMON,
    board="#2d323a", paper="#23262b", grid="#525a66", grid_major="#737d8b", frame="#5f6875", text="#e8ebef", text_dim="#a9b1bd",
    wire="#4fc47f", bus="#5a9bf0", junction="#4fc47f", symbol="#e08a7a", symbol_fill="#2f333a", pin="#e08a7a",
    pin_name="#8fc7d9", pin_number="#c39a92", pin_open="#e08a7a", reference="#e8ebef", value="#cfd6df", field="#97a1af",
    label="#e8ebef", label_global="#f0a35c", label_sheet="#c8b45a", label_class="#8fc7d9", power="#e08a7a", sheet="#c98fe0",  # no-tr
    sheet_fill="#2d2a36", note="#8fa3c4", no_connect="#6fa3f2", select="#3fa9f5", hover="#9fd4ff", window="#3fa9f5",  # no-tr
    crossing="#4fc47f", cursor="#c3cad4", ghost="#9fd4ff",
)
LIGHT = dict(
    dict(_BOARD, **_BOARD_LIGHT), **dict(_COMMON, error="#d32f2f", warning="#c77700", probe="#b07a00"),
    board="#f3f5f2", paper="#ffffff", grid="#c6ccd5", grid_major="#a5adb9", frame="#a5adb9", text="#1f2329", text_dim="#5b6573",
    wire="#1e8a48", bus="#2460c4", junction="#1e8a48", symbol="#a8392c", symbol_fill="#fff7e0", pin="#a8392c",
    pin_name="#1c6f86", pin_number="#9a5b50", pin_open="#a8392c", reference="#1f2329", value="#3d4551", field="#6a7482",
    label="#1f2329", label_global="#b05a00", label_sheet="#7a6500", label_class="#1c6f86", power="#a8392c", sheet="#8a3fae",
    sheet_fill="#faf4ff", note="#42598a", no_connect="#2460c4", select="#1f78c8", hover="#5aa7e6", window="#1f78c8",
    crossing="#1e8a48", cursor="#5b6573", ghost="#1f78c8",
)


def _neon(colours):
    """The looks' colours made from Neon Lights' own."""
    from . import neon_palette

    mix = neon_palette.mix
    first, second, alert = colours["primary"], colours["secondary"], colours["alert"]
    back, text = colours["background"], colours["text"]
    dim, body = mix(text, back, 0.35), mix(back, first, 0.10)
    made = dict(DARK)
    made.update(
        board=body, paper=back, grid=mix(back, second, 0.30), grid_major=mix(back, second, 0.48), frame=mix(back, second, 0.55), text=text, text_dim=dim,
        wire=second, bus=mix(second, "#ffffff", 0.45), junction=second, symbol=first, symbol_fill=body, pin=first, pin_open=first,
        pin_name=mix(second, text, 0.5), pin_number=dim, reference=text, value=mix(text, back, 0.15), field=dim, label=text, label_global=alert,
        label_sheet=mix(alert, text, 0.4), label_class=mix(second, text, 0.5), power=first, sheet=mix(first, second, 0.5), sheet_fill=body,
        note=mix(second, back, 0.35), no_connect=alert, error=alert, select="#ffffff", hover=mix(second, "#ffffff", 0.6), probe=alert,
        window=second, crossing=first, cursor=dim, ghost=mix(second, "#ffffff", 0.4), hole=back,
    )
    return made


def plain(text):
    """A text for a list or a tool tip: ~{RESET} (a bar over it) is RESET there."""
    return re.sub(r"~\{([^{}]*)\}", r"\1", text)



class Palette:
    """A look's colours: colour(role) -> QColor. `name`: "dark", "light", "neon" or None for the one in use."""

    def __init__(self, name=None, colours=None):
        from . import theme

        name = name or theme.name()
        if colours is None:
            colours = LIGHT if name == "light" else DARK
            if name == "neon":
                neon = theme.palette() if theme.is_neon() else theme._neon_palette()
                colours = _neon(neon)
        self.name, self.roles, self._made = name, colours, {}

    def hex(self, role):
        if role and role[0] == "#":
            return role
        found = self.roles.get(role)
        if found is None and role and role.endswith(".Cu"):
            digits = "".join(c for c in role if c.isdigit())
            found = _COPPER_INNER[(int(digits or 1) - 1) % len(_COPPER_INNER)]
        return found or self.roles["note"]

    def colour(self, role, alpha=None):
        made = self._made.get((role, alpha))
        if made is None:
            text = self.hex(role)
            made = QtGui.QColor(text[:7])
            if len(text) == 9:  # (KiCad's order, #rrggbbaa; Qt's is #aarrggbb)
                made.setAlpha(int(text[7:], 16))
            if alpha is not None:
                made.setAlphaF(alpha)
            self._made[(role, alpha)] = made
        return made


# ------------------------------------------------------------------------------------------------- text
_ACROSS = {"left": "left", "middle": "", "right": "right"}
_UP = {"top": "top", "middle": "", "bottom": "bottom"}
_ONE = 1_000_000


@functools.lru_cache(maxsize=20000)
def _letters(text, across, up, how=(), size=None):
    """(chains, corners, pen) of a text 1 000 000 high at (0, 0), y down, in the program's own letters
    (ecad/stroke_font.py: the ones the Gerber files get)."""
    wide, pen, spacing = size or (1.0, 0.0, 1.0)
    style = TextStyle(
        height=_ONE, width=int(wide * _ONE), thickness=int(pen * _ONE), bold="bold" in how, italic="italic" in how,
        justify=_ACROSS[across], vertical=_UP[up], mirror="mirror" in how, line_spacing=spacing,
    )
    return stroke_font.strokes(text, style), stroke_font.corners(text, style), stroke_font.thickness(style)


def text_width(text, height, bold=False, italic=False):
    """The room `text` takes across (nm)."""
    how = tuple(name for name, on in (("bold", bold), ("italic", italic)) if on)
    corners = _letters(text, "left", "bottom", how)[1]
    return (corners[1][0] - corners[0][0]) * height / _ONE if text else 0


def _text_parts(prim):
    """(chains, corners, pen, matrix) of a "text": the matrix brings the letters on the sheet."""
    _kind, x, y, text, height, _colour, angle, across, up = prim[:9]
    how = tuple(prim[9]) if len(prim) > 9 else ()
    size = None
    if len(prim) > 10 and prim[10]:
        wide, pen, spacing = prim[10]
        size = ((wide or height) / height, pen / height, spacing)
    chains, corners, pen = _letters(text, across, up, how, size)
    k = height / _ONE
    c, s = cos_sin(angle)
    return chains, corners, pen * k, (k * c, -k * s, k * s, k * c, x, y)


def text_of(text, x, y, style, colour=None, angle=0):
    """The "text" primitive of a model.TextStyle."""
    how = tuple(name for name, on in (("bold", style.bold), ("italic", style.italic), ("mirror", style.mirror)) if on)
    size = (style.width, style.thickness, style.line_spacing or 1.0)
    return (
        "text", x, y, text, style.height, colour, angle, style.justify or "middle", style.vertical or "middle", how,
        size if any(size[:2]) or size[2] != 1.0 else None,
    )


def shifted(prim, dx, dy):
    """The primitive, moved."""
    kind = prim[0]
    if kind == "line":
        return (kind, [(x + dx, y + dy) for x, y in prim[1]]) + prim[2:]
    if kind == "area":
        return (kind, [[(x + dx, y + dy) for x, y in ring] for ring in prim[1]]) + prim[2:]
    return (kind, prim[1] + dx, prim[2] + dy) + prim[3:]


def _on(matrix, x, y):
    a, b, c, d, e, f = matrix
    return a * x + c * y + e, b * x + d * y + f


def text_corners(prim):
    _chains, corners, _pen, matrix = _text_parts(prim)
    return [_on(matrix, x, y) for x, y in corners]


def text_lines(prim):
    """The strokes of a "text" as chains of points on the sheet."""
    chains, _corners, _pen, matrix = _text_parts(prim)
    return [[_on(matrix, x, y) for x, y in chain] for chain in chains]


# ------------------------------------------------------------------------------------------------- geometry
def _segment_distance(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    long = dx * dx + dy * dy
    t = 0.0 if not long else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / long))
    return math.hypot(px - x1 - t * dx, py - y1 - t * dy)


def _within(px, py, ring):
    inside, j = False, len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _chain_distance(px, py, chain, closed=False):
    if len(chain) == 1:
        return math.hypot(px - chain[0][0], py - chain[0][1])
    best = min((_segment_distance(px, py, *a, *b) for a, b in zip(chain, chain[1:])), default=INF)
    if closed:
        best = min(best, _segment_distance(px, py, *chain[-1], *chain[0]))
    return best


def distance(prim, px, py):
    """How far (px, py) is from what the primitive paints (nm); 0 on it."""
    kind = prim[0]
    if kind == "line":
        return max(0.0, _chain_distance(px, py, prim[1]) - prim[2] / 2)
    if kind == "area":
        if sum(_within(px, py, ring) for ring in prim[1]) % 2:
            return 0.0
        return min(_chain_distance(px, py, ring, True) for ring in prim[1])
    if kind == "disc":
        return max(0.0, math.hypot(px - prim[1], py - prim[2]) - prim[3])
    if kind == "ring":
        return max(0.0, abs(math.hypot(px - prim[1], py - prim[2]) - prim[3]) - prim[4] / 2)
    if kind == "text":
        corners = text_corners(prim)
        return 0.0 if _within(px, py, corners) else _chain_distance(px, py, corners, True)
    if kind == "picture":
        x, y, w, h = prim[1:5]
        return max(abs(px - x) - w / 2, abs(py - y) - h / 2, 0.0)
    return INF


def box_of(prim):
    """(x1, y1, x2, y2) round the primitive."""
    kind = prim[0]
    if kind == "line":
        points, half = prim[1], prim[2] / 2
    elif kind == "area":
        points, half = prim[1][0], 0
    elif kind == "text":
        points, half = text_corners(prim), 0
    elif kind == "picture":
        x, y, w, h = prim[1:5]
        return x - w / 2, y - h / 2, x + w / 2, y + h / 2
    else:
        x, y, half = prim[1], prim[2], prim[3] + (prim[4] / 2 if kind == "ring" else 0)
        return x - half, y - half, x + half, y + half
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs) - half, min(ys) - half, max(xs) + half, max(ys) + half


def join(boxes):
    """The box round boxes (None among them left out), or None."""
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


def _touch(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def _segment_in_box(x1, y1, x2, y2, box):
    """Whether a straight piece has a point in the box."""
    if min(x1, x2) > box[2] or max(x1, x2) < box[0] or min(y1, y2) > box[3] or max(y1, y2) < box[1]:
        return False
    if (box[0] <= x1 <= box[2] and box[1] <= y1 <= box[3]) or (box[0] <= x2 <= box[2] and box[1] <= y2 <= box[3]):
        return True
    side = [(x2 - x1) * (cy - y1) - (y2 - y1) * (cx - x1) for cx in (box[0], box[2]) for cy in (box[1], box[3])]
    return min(side) <= 0 <= max(side)


def _crosses(prim, box):
    """Whether what the primitive paints has a point in the box (an area: also when the box is all inside it)."""
    kind = prim[0]
    if kind == "line":
        half, chain = prim[2] / 2, prim[1]
        grown = (box[0] - half, box[1] - half, box[2] + half, box[3] + half)
        if len(chain) == 1:
            return _touch((*chain[0], *chain[0]), grown)
        return any(_segment_in_box(*a, *b, grown) for a, b in zip(chain, chain[1:]))
    if kind in ("area", "text"):
        rings = prim[1] if kind == "area" else [text_corners(prim)]
        if any(_segment_in_box(*a, *b, box) for ring in rings for a, b in zip(ring, ring[1:] + ring[:1])):
            return True
        return sum(_within(box[0], box[1], ring) for ring in rings) % 2 == 1
    if kind == "ring":
        x, y, r = prim[1:4]
        near = math.hypot(max(box[0] - x, 0, x - box[2]), max(box[1] - y, 0, y - box[3]))
        far = max(math.hypot(cx - x, cy - y) for cx in (box[0], box[2]) for cy in (box[1], box[3]))
        return near <= r + prim[4] / 2 and far >= r - prim[4] / 2
    if kind == "disc":
        x, y, r = prim[1:4]
        return math.hypot(max(box[0] - x, 0, x - box[2]), max(box[1] - y, 0, y - box[3])) <= r
    return True


# ------------------------------------------------------------------------------------------------- the scene
class Layer:
    """Painted in the scene's order. `opacity` is the whole layer's (what lies on itself does not get darker). `lit`: what is
    chosen or under the pointer is lit on it (False: the filling behind a symbol). `ground`: it lies under the grid (a
    board's body: the grid is needed most there)."""

    __slots__ = ("name", "colour", "opacity", "visible", "pickable", "lit", "ground")

    def __init__(self, name, colour=None, opacity=1.0, visible=True, pickable=True, lit=True, ground=False):
        self.name, self.colour, self.opacity = name, colour or name, opacity
        self.visible, self.pickable, self.lit, self.ground = visible, pickable, lit, ground


class Item:
    """`rank`: of two things under the pointer the one with the higher rank is taken first. `zone`: a ring that counts as a
    hit though nothing is painted there (the inside of a symbol's box), after everything that is hit itself. `tip`: words
    for the pointer resting on it."""

    __slots__ = ("key", "layer", "prims", "rank", "zone", "tip", "box", "areas")

    def __init__(self, key, layer, prims, rank=0, zone=None, tip=""):
        self.key, self.layer, self.prims, self.rank, self.zone, self.tip = key, layer, prims, rank, zone, tip
        self.areas = None  # Qt's shapes of its areas, made when it is painted first (a pour has thousands of points)
        self.box = join([box_of(p) for p in prims] + ([box_of(("area", [zone], None))] if zone else []))

    def distance(self, x, y):
        """(0, how far) when what is painted is that near, (1, 0) inside its zone."""
        near = min((distance(p, x, y) for p in self.prims), default=INF)
        if near > 0 and self.zone and _within(x, y, self.zone):
            return 1, 0.0
        return 0, near


class Scene:
    """What a canvas shows. `frame`: a box that Fit also shows (the sheet's paper), or None."""

    def __init__(self, layers=(), items=(), frame=None, paper="paper"):
        self.layers = list(layers)
        self.frame, self.paper = frame, paper
        self.stamp = 0  # goes up with every change: what was painted from an older one is old
        self.set_items(items)

    def set_items(self, items):
        """All items anew."""
        self.items = [i for i in items if i.box is not None]
        self._made()

    def replace(self, keys, items):
        """The items of `keys` (a set) go, `items` come: for a change of a few among thousands."""
        keys = set(keys)
        self.items = [i for i in self.items if i.key not in keys] + [i for i in items if i.box is not None]
        self._made()

    def _made(self):
        self.stamp += 1
        self._by_key = {}
        for item in self.items:
            self._by_key.setdefault(item.key, []).append(item)
        self._grid = None
        self._batches = {}

    def layer(self, name):
        return next((one for one in self.layers if one.name == name), None)

    def show_layer(self, name, visible=None, opacity=None):
        one = self.layer(name)
        if one is not None:
            one.visible = one.visible if visible is None else bool(visible)
            one.opacity = one.opacity if opacity is None else opacity
            self.stamp += 1

    @property
    def keys(self):
        return [key for key in self._by_key if key is not None]

    def has(self, key):
        return key in self._by_key

    def of(self, key):
        return self._by_key.get(key, [])

    def lit(self, key):
        """The items of `key` that light up with it."""
        dark = {one.name for one in self.layers if not one.lit}
        return [item for item in self.of(key) if item.layer not in dark]

    def box(self, keys):
        return join([item.box for key in keys for item in self.of(key)])

    def bounds(self):
        """What Fit shows: everything drawn, and the frame."""
        return join([item.box for item in self.items] + [self.frame])

    # -- finding -----------------------------------------------------------------------------------------
    def _index(self):
        if self._grid is None:
            whole = join([item.box for item in self.items]) or (0, 0, 1, 1)
            side = max(whole[2] - whole[0], whole[3] - whole[1], 1)
            cell = side / max(1, min(200, int(math.sqrt(len(self.items)))))
            cells, wide = {}, []
            for n, item in enumerate(self.items):
                x1, y1, x2, y2 = (int(v // cell) for v in item.box)
                if (x2 - x1 + 1) * (y2 - y1 + 1) > 400:
                    wide.append(n)
                    continue
                for cx in range(x1, x2 + 1):
                    for cy in range(y1, y2 + 1):
                        cells.setdefault((cx, cy), []).append(n)
            self._grid = (cell, cells, wide)
        return self._grid

    def near(self, box):
        """The items whose box touches `box`, in the order they are painted in."""
        cell, cells, wide = self._index()
        x1, y1, x2, y2 = (int(v // cell) for v in box)
        if (x2 - x1 + 1) * (y2 - y1 + 1) >= max(64, len(cells)):
            return [item for item in self.items if _touch(item.box, box)]
        found = set(wide)
        for cx in range(x1, x2 + 1):
            for cy in range(y1, y2 + 1):
                found.update(cells.get((cx, cy), ()))
        return [self.items[n] for n in sorted(found) if _touch(self.items[n].box, box)]

    def _pickable(self):
        return {one.name: n for n, one in enumerate(self.layers) if one.visible and one.pickable}

    def pick(self, x, y, reach, only=None):
        """The keys at (x, y), at most `reach` away, the best one first; `only(key)` leaves others out."""
        order, best = self._pickable(), {}
        for item in self.near((x - reach, y - reach, x + reach, y + reach)):
            if item.key is None or item.layer not in order or (only and not only(item.key)):
                continue
            zone, far = item.distance(x, y)
            if zone == 0 and far > reach:
                continue
            size = (item.box[2] - item.box[0]) * (item.box[3] - item.box[1]) if zone else 0
            if not zone and far > 0 and all(prim[0] == "text" for prim in item.prims):
                zone = 2  # (beside a text: what the pointer is inside of comes first)
            place = (zone, -item.rank, far > 0, size, far, -order[item.layer])
            if item.key not in best or place < best[item.key]:
                best[item.key] = place
        return sorted(best, key=lambda key: best[key])

    def inside(self, box, crossing=False, only=None):
        """The keys all of whose items are in the box; `crossing`: the ones with any piece in it."""
        order, found, out = self._pickable(), [], set()
        for item in self.near(box):
            key = item.key
            if key is None or item.layer not in order or key in out or (only and not only(key)):
                continue
            if crossing:
                if key not in found and any(_crosses(p, box) for p in item.prims):
                    found.append(key)
            elif key not in found:
                whole = self.box([key])
                if whole[0] >= box[0] and whole[1] >= box[1] and whole[2] <= box[2] and whole[3] <= box[3]:
                    found.append(key)
                else:
                    out.add(key)
        return found

    def tip(self, x, y, reach):
        for item in reversed(self.near((x - reach, y - reach, x + reach, y + reach))):
            if item.tip and min(item.distance(x, y)) <= reach and item.distance(x, y)[1] <= reach:
                return item.tip
        return ""


# ------------------------------------------------------------------------------------------------- the view
class View:
    """Which part is shown: `scale` pixels for a nanometre, (x0, y0) the place at the top left corner. `flip`: seen from
    behind (a board from below): x runs to the left."""

    __slots__ = ("scale", "x0", "y0", "flip")
    SMALLEST, BIGGEST = 1e-7, 4e-3  # a metre in 100 pixels ... a micrometre in 4

    def __init__(self, scale=2e-5, x0=0.0, y0=0.0, flip=False):
        self.scale, self.x0, self.y0, self.flip = scale, x0, y0, flip

    def __eq__(self, other):
        return isinstance(other, View) and (self.scale, self.x0, self.y0, self.flip) == (
            other.scale, other.x0, other.y0, other.flip)

    def copy(self):
        return View(self.scale, self.x0, self.y0, self.flip)

    @property
    def across(self):
        """The pixels to the right for a nanometre in x."""
        return -self.scale if self.flip else self.scale

    def to_px(self, x, y):
        return (x - self.x0) * self.across, (y - self.y0) * self.scale

    def to_nm(self, px, py):
        return px / self.across + self.x0, py / self.scale + self.y0

    def panned(self, dx, dy):
        return View(self.scale, self.x0 - dx / self.across, self.y0 - dy / self.scale, self.flip)

    def zoomed(self, px, py, factor):
        scale = max(self.SMALLEST, min(self.BIGGEST, self.scale * factor))
        x, y = self.to_nm(px, py)
        return View(scale, x - px / (-scale if self.flip else scale), y - py / scale, self.flip)

    def box(self, width, height):
        x = self.x0 + width / self.across
        return min(self.x0, x), self.y0, max(self.x0, x), self.y0 + height / self.scale

    def turned(self, width):
        """The same place in the middle, seen from the other side."""
        return View(self.scale, self.x0 + width / self.across, self.y0, not self.flip)

    @classmethod
    def around(cls, box, width, height, margin=24, flip=False):
        """The view that shows `box` as big as it goes."""
        wide, high = max(box[2] - box[0], 1000.0), max(box[3] - box[1], 1000.0)
        scale = min(max(width - 2 * margin, 16) / wide, max(height - 2 * margin, 16) / high)
        scale = max(cls.SMALLEST, min(cls.BIGGEST, scale))
        half = -width / 2 if flip else width / 2
        return cls(scale, (box[0] + box[2]) / 2 - half / scale, (box[1] + box[3]) / 2 - height / 2 / scale, flip)

    def transform(self):
        return QtGui.QTransform(self.across, 0, 0, self.scale, -self.x0 * self.across, -self.y0 * self.scale)


# ------------------------------------------------------------------------------------------------- painting
class _Batch:
    """Items of one layer sorted by how they are painted."""

    def __init__(self, items, own=None):
        self.areas, self.lines, self.rings, self.discs, self.texts, self.pictures = [], {}, [], {}, {}, []
        line, point = QtCore.QLineF, QtCore.QPointF
        for item in items:
            made = item.areas
            if made is None:
                made = item.areas = [self._area(prim) for prim in item.prims if prim[0] == "area"]
            self.areas += [(role or own, ring, path) for role, ring, path in made]
            for prim in item.prims:
                kind = prim[0]
                if kind == "line":
                    chain, width, colour = prim[1], prim[2], prim[3] or own
                    dash = prim[4] if len(prim) > 4 else ""
                    if len(chain) == 1 or (len(chain) == 2 and chain[0] == chain[1]):
                        self.discs.setdefault((colour, width / 2), []).append(point(*chain[0]))
                        continue
                    into = self.lines.setdefault((colour, width, dash), [])
                    into += [line(a[0], a[1], b[0], b[1]) for a, b in zip(chain, chain[1:])]
                elif kind == "disc":
                    self.discs.setdefault((prim[4] or own, prim[3]), []).append(point(prim[1], prim[2]))
                elif kind == "ring":
                    self.rings.append((prim[5] or own, prim[4], point(prim[1], prim[2]), prim[3]))
                elif kind == "text" and prim[3]:
                    self._text(prim, prim[5] or own)
                elif kind == "picture":
                    self.pictures.append(prim)

    @staticmethod
    def _area(prim):
        point = QtCore.QPointF
        rings = [QtGui.QPolygonF([point(x, y) for x, y in ring]) for ring in prim[1]]
        if len(rings) == 1:
            return prim[2], rings[0], None
        path = QtGui.QPainterPath()
        for ring in rings:
            path.addPolygon(ring)
            path.closeSubpath()
        return prim[2], None, path

    def _text(self, prim, colour):
        line = QtCore.QLineF
        chains, corners, pen, matrix = _text_parts(prim)
        strokes, bars, dots = self.texts.setdefault((colour, prim[4], pen), ([], [], []))
        (ax, ay), (bx, by), (cx, cy), (dx, dy) = (_on(matrix, x, y) for x, y in corners)
        bars.append(line((ax + dx) / 2, (ay + dy) / 2, (bx + cx) / 2, (by + cy) / 2))
        for chain in chains:
            put = [_on(matrix, x, y) for x, y in chain]
            if len(put) == 1 or (len(put) == 2 and put[0] == put[1]):  # (Qt draws no line without a length)
                dots.append(QtCore.QPointF(*put[0]))
                continue
            strokes += [line(a[0], a[1], b[0], b[1]) for a, b in zip(put, put[1:])]

    def paint(self, painter, palette, scale, recolour=None, grow=0.0, alpha=None):
        """`recolour`: everything in this colour, `grow` pixels thicker (what is chosen or under the pointer)."""

        def paint_of(role):
            return palette.colour(recolour or role, alpha)

        def pen(role, width, dash="", most=None):
            width = max(width, THIN / scale) + (grow / scale if most is None else min(grow / scale, most))
            made = QtGui.QPen(paint_of(role), width, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap, QtCore.Qt.RoundJoin)
            if dash in _DASH:
                made.setCapStyle(QtCore.Qt.FlatCap)
                unit = max(width, 100_000, 1.5 / scale) / width
                made.setDashPattern([n * unit for n in _DASH[dash]])
            return made

        for prim in self.pictures:
            self._picture(painter, prim)
        painter.setPen(QtCore.Qt.NoPen)
        for role, ring, path in self.areas:
            painter.setBrush(paint_of(role))
            if ring is not None:
                painter.drawPolygon(ring)
            else:
                painter.drawPath(path)
        painter.setBrush(QtCore.Qt.NoBrush)
        for (role, width, dash), lines in self.lines.items():
            painter.setPen(pen(role, width, dash))
            painter.drawLines(lines)
        for role, width, middle, radius in self.rings:
            painter.setPen(pen(role, width))
            painter.drawEllipse(middle, radius, radius)
        for (role, radius), points in self.discs.items():
            painter.setPen(pen(role, 2 * radius))
            painter.drawPoints(QtGui.QPolygonF(points))
        for (role, height, width), (strokes, bars, dots) in self.texts.items():
            if height * scale >= TEXT_BAR_PX:
                painter.setPen(pen(role, width, most=0.07 * height))  # (thicker letters run together)
                painter.drawLines(strokes)
                if dots:
                    painter.drawPoints(QtGui.QPolygonF(dots))
            elif height * scale >= 0.8:
                painter.setPen(QtGui.QPen(palette.colour(recolour or role, 0.4), height * 0.55))
                painter.drawLines(bars)

    @staticmethod
    def _picture(painter, prim):
        image = QtGui.QImage.fromData(prim[5])
        if not image.isNull():
            x, y, w, h = prim[1:5]
            painter.drawImage(QtCore.QRectF(x - w / 2, y - h / 2, w, h), image)


def paint_items(painter, items, palette, scale, colour=None, grow=0.0, alpha=None, own=None):
    """A few items over the picture (the painter is in nm): chosen ones, a part on the pointer, a tool's lines."""
    _Batch(items, own).paint(painter, palette, scale, colour, grow, alpha)


def paint_scene(painter, scene, view, width, height, palette, without=(), grid=None):
    """The scene's layers, all but the items of the keys `without`, and the grid over those that are ground. The painter is in pixels."""
    seen = view.box(width, height)
    whole = scene.bounds()
    part = 1.0
    if whole:
        big = max((whole[2] - whole[0]) * (whole[3] - whole[1]), 1.0)
        part = max(0.0, min(whole[2], seen[2]) - max(whole[0], seen[0])) * max(0.0, min(whole[3], seen[3]) - max(whole[1], seen[1])) / big
    if whole is None or not _touch(whole, seen):
        if grid is not None:
            grid.paint(painter, view, width, height, palette)
        return
    if without or part < 0.4:  # few of them are seen: only those
        chosen, by_layer = scene.near(seen), {}
        for item in chosen:
            if item.key is None or item.key not in without:
                by_layer.setdefault(item.layer, []).append(item)
        batches = {one.name: _Batch(by_layer.get(one.name, ()), one.colour) for one in scene.layers if one.visible}
    else:
        batches = scene._batches
        if not batches:
            by_layer = {}
            for item in scene.items:
                by_layer.setdefault(item.layer, []).append(item)
            for one in scene.layers:
                batches[one.name] = _Batch(by_layer.get(one.name, ()), one.colour)
    for one in scene.layers:
        if grid is not None and not one.ground:
            grid.paint(painter, view, width, height, palette)
            grid = None
        if not one.visible or one.opacity <= 0:
            continue
        batch = batches[one.name]
        if one.opacity >= 0.999:
            painter.save()
            painter.setTransform(view.transform(), True)
            batch.paint(painter, palette, view.scale)
            painter.restore()
            continue
        ratio = painter.device().devicePixelRatioF()
        sheet = QtGui.QImage(int(width * ratio), int(height * ratio), QtGui.QImage.Format_ARGB32_Premultiplied)
        sheet.setDevicePixelRatio(ratio)
        sheet.fill(0)
        inner = QtGui.QPainter(sheet)
        inner.setRenderHint(QtGui.QPainter.Antialiasing)
        inner.setTransform(view.transform(), True)
        batch.paint(inner, palette, view.scale)
        inner.end()
        painter.setOpacity(one.opacity)
        painter.drawImage(0, 0, sheet)
        painter.setOpacity(1.0)
    if grid is not None:  # (nothing but ground)
        grid.paint(painter, view, width, height, palette)


class Grid:
    """`step`, `fine` (with Alt) in nm; `style`: "dots", "lines" or "" (hidden, still snapped to)."""

    def __init__(self, step=2_540_000, fine=1_270_000, style="dots", snap=True, origin=(0, 0)):
        self.step, self.fine, self.style, self.snap, self.origin = step, fine, style, snap, origin

    def put(self, x, y, fine=False):
        """The place on the grid nearest to (x, y), in whole nanometres."""
        step = self.fine if fine else self.step
        if not self.snap or step <= 0:
            return int(round(x)), int(round(y))
        ox, oy = self.origin
        return (
            int(ox + math.floor((x - ox) / step + 0.5) * step),
            int(oy + math.floor((y - oy) / step + 0.5) * step),
        )

    def shown_step(self, scale, apart=11):
        """The step that is painted: the grid's, or 2, 5, 10... times it where that would be too close."""
        step, n = self.step, 0
        while step * scale < apart and n < 60:
            step = self.step * (2, 5, 10)[n % 3] * 10 ** (n // 3)
            n += 1
        return step

    def paint(self, painter, view, width, height, palette):
        if not self.style or self.step <= 0:
            return
        step = self.shown_step(view.scale)
        x1, y1, x2, y2 = view.box(width, height)
        ox, oy = self.origin
        columns = range(math.ceil((x1 - ox) / step), math.floor((x2 - ox) / step) + 1)
        rows = range(math.ceil((y1 - oy) / step), math.floor((y2 - oy) / step) + 1)
        point, k = QtCore.QPointF, view.scale
        xs = [(n % 10 == 0, (ox + n * step - view.x0) * view.across) for n in columns]
        ys = [(n % 10 == 0, (oy + n * step - view.y0) * k) for n in rows]
        plain, major = palette.colour("grid"), palette.colour("grid_major")
        if self.style == "lines":
            painter.setRenderHint(QtGui.QPainter.Antialiasing, False)
            for tenth, colour in ((False, palette.colour("grid", 0.55)), (True, palette.colour("grid_major", 0.75))):
                painter.setPen(QtGui.QPen(colour, 0))
                lines = [QtCore.QLineF(x, 0, x, height) for ten, x in xs if ten == tenth]
                lines += [QtCore.QLineF(0, y, width, y) for ten, y in ys if ten == tenth]
                painter.drawLines(lines)
            painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
            return
        painter.setPen(QtGui.QPen(plain, 1.5, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap))
        painter.drawPoints(QtGui.QPolygonF([point(x, y) for _t, x in xs for _u, y in ys]))
        painter.setPen(QtGui.QPen(major, 2.4, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap))
        painter.drawPoints(QtGui.QPolygonF([point(x, y) for t, x in xs if t for u, y in ys if u]))


def new_image(width, height, colour, ratio=1.0):
    image = QtGui.QImage(max(1, int(width * ratio)), max(1, int(height * ratio)), QtGui.QImage.Format_RGB32)
    image.setDevicePixelRatio(ratio)
    image.fill(colour)
    return image


def render(scene, width=1600, height=1000, box=None, look=None, grid=None, chosen=(), margin=24):
    """A QImage of the scene, without a window: `box` (nm) or everything; `look`: "dark", "light", "neon"."""
    palette = Palette(look)
    image = new_image(width, height, palette.colour(scene.paper))
    view = View.around(box or scene.bounds() or (0, 0, 100e6, 70e6), width, height, margin)
    painter = QtGui.QPainter(image)
    try:
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        paint_scene(painter, scene, view, width, height, palette, grid=grid)
        if chosen:
            painter.setTransform(view.transform(), True)
            for key in chosen:
                paint_items(painter, scene.of(key), palette, view.scale, "select", 1.5)
    finally:
        painter.end()
    return image
