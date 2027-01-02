# SPDX-License-Identifier: LGPL-2.1-or-later
"""The board as Gerber files (RS-274X with the X2 attributes), one for each layer, and the job file that lists them.

Written after Ucamco's published Gerber Layer Format specification; names, extensions and the choice of what goes on
which layer follow the files KiCad exports, so that a board house sees what it is used to.

    layer_file(design, "F.Cu", options) -> text       files(design, options) -> {file name: text}

The road is: what is on the layer as a list of ops (layer_ops: flashes, strokes, arcs, areas; board coordinates, y down)
-> _Writer, the only place where y is turned over. Whatever cannot be drawn is told in `notes` (sentences for the person).
Everything is whole nanometres, which Gerber's 4.6 format holds exactly."""

import datetime
import hashlib
import json
import math
from dataclasses import dataclass

from .. import __version__
from . import cut_in, drawings, geom, items, poly, stroke_font, textvars
from .index import Grid
from .model import TextStyle, copper_order
from .place import apply, expand_layers, footprint_matrix, pad_matrix, via_layers
from ..i18n import known_text, tr

SOFTWARE = ("Fission 180", "Electronics")
ARC_ERROR = 2_000  # nm: where an arc has to be straight pieces (inside pads and areas)
DEFAULT_LINE = 100_000  # a drawing that says no width
MACRO_LIMIT = 160  # a pad of more corners is written as an area


@dataclass
class Options:
    layers: list = None  # None: copper, mask, paste, silkscreen, outline (what a board house asks for)
    protel: bool = True  # .gtl, .gbl ... instead of .gbr
    x2: bool = True  # attributes as commands; False: as G04 #@! comments
    netlist: bool = True  # nets, components and pins in the copper files
    origin: str = "page"  # "page" or "drill" (the board's drill / place file origin)
    macros: bool = True  # False: turned pads as areas, for a very old reader
    tent_vias: object = None  # None: as the board says; True / False: all of them
    subtract_mask: bool = False  # the silkscreen is cut where the solder mask is open
    references: bool = True
    values: bool = True
    hidden_text: bool = False
    drawing_unfitted: bool = True  # the fabrication drawing also shows parts that are not fitted
    date: str = ""  # "2026-12-24T10:00:00+00:00"; "": now
    version: str = __version__


# ------------------------------------------------------------------------------------------------- names of files
_LONG = {
    "SilkS": "Silkscreen", "CrtYd": "Courtyard", "Adhes": "Adhesive", "Dwgs.User": "User_Drawings",
    "Cmts.User": "User_Comments", "Eco1.User": "User_Eco1", "Eco2.User": "User_Eco2",
}  # fmt: skip
_EXTENSIONS = {
    "F.Cu": "gtl", "B.Cu": "gbl", "F.Mask": "gts", "B.Mask": "gbs", "F.Paste": "gtp", "B.Paste": "gbp", "F.SilkS": "gto",
    "B.SilkS": "gbo", "F.Adhes": "gta", "B.Adhes": "gba", "Edge.Cuts": "gm1",
}  # fmt: skip


def layer_title(layer, board=None):
    """How a layer is called in file names and by a person: "F.SilkS" -> "F.Silkscreen", or the name given to it."""
    for one in board.layers if board is not None else ():
        if one.name == layer and one.title:
            return one.title
    if layer in _LONG:
        return _LONG[layer].replace("_", ".")
    side, dot, kind = layer.partition(".")
    return side + dot + _LONG.get(kind, kind)


def safe_name(text):
    """For a file's name: no separators, nothing that a system forbids."""
    out = "".join("_" if c in '<>:"/\\|?*' or ord(c) < 32 else c for c in str(text)).strip().strip(".")
    return out or "board"


def extension(layer, protel=True):
    if not protel:
        return "gbr"
    if layer.startswith("In") and layer.endswith(".Cu"):
        return "g%d" % copper_order(layer)
    return _EXTENSIONS.get(layer, "gbr")


def file_name(name, layer, options=None, board=None):
    protel = options is None or options.protel
    title = safe_name(layer_title(layer, board)).replace(".", "_").replace(" ", "_")
    return "%s-%s.%s" % (safe_name(name), title, extension(layer, protel))


def default_layers(board):
    """What a board house asks for."""
    names = list(board.copper)
    for kind in ("Paste", "SilkS", "Mask"):
        names += ["F." + kind, "B." + kind]
    return names + ["Edge.Cuts"]


def file_function(layer, copper):
    """The X2 attribute that says what the file is."""
    if layer in copper:
        index = copper.index(layer) + 1
        side = "Top" if index == 1 else "Bot" if index == len(copper) else "Inr"
        return "Copper,L%d,%s" % (index, side)
    side = {"F.": "Top", "B.": "Bot"}.get(layer[:2], "")
    kind = {
        "Mask": "Soldermask", "Paste": "Paste", "SilkS": "Legend", "Adhes": "Glue", "Fab": "AssemblyDrawing",
    }.get(layer[2:])  # fmt: skip
    if side and kind:
        return "%s,%s" % (kind, side)
    if layer == "Edge.Cuts":
        return "Profile,NP"
    return "Other,User"


# ---------------------------------------------------------------------------------------------------- the ops
# One thing on a layer. `kind`: "flash" (an aperture put down once at `at`), "draw" (a round pen of `width` along
# `points`), "arc" (the same along start, middle, end), "area" (`rings`: closed contours without holes).
@dataclass
class Op:
    kind: str
    at: tuple = None
    aperture: tuple = None
    width: int = 0
    points: list = None
    rings: list = None
    function: str = ""  # X2 aperture function
    net: object = None  # None: says nothing; "": not connected
    ref: str = ""
    pin: str = None
    pin_name: str = ""
    clear: bool = False  # takes away what was drawn before it
    owner: str = ""  # uid


def arc_centre(start, mid, end):
    """(cx, cy, radius) of the circle through three points, or None when they are in one line."""
    ax, ay = mid[0] - start[0], mid[1] - start[1]
    bx, by = end[0] - start[0], end[1] - start[1]
    if bx == 0 and by == 0:  # a full circle: the middle is opposite
        return (start[0] + mid[0]) / 2, (start[1] + mid[1]) / 2, math.hypot(ax, ay) / 2
    cross = 2 * (ax * by - ay * bx)
    if cross == 0:
        return None
    aa, bb = ax * ax + ay * ay, bx * bx + by * by
    ux, uy = (by * aa - ay * bb) / cross, (ax * bb - bx * aa) / cross
    return start[0] + ux, start[1] + uy, math.hypot(ux, uy)


def arc_points(start, mid, end, error=ARC_ERROR):
    """The arc as a chain of straight pieces, its two ends exact."""
    found = arc_centre(start, mid, end)
    if found is None or found[2] > 1e11:
        return [tuple(start), tuple(end)] if tuple(start) != tuple(end) else [tuple(start)]
    cx, cy, r = found
    a0 = math.atan2(start[1] - cy, start[0] - cx)
    am = (math.atan2(mid[1] - cy, mid[0] - cx) - a0) % (2 * math.pi)
    a1 = (math.atan2(end[1] - cy, end[0] - cx) - a0) % (2 * math.pi)
    sweep = (a1 or 2 * math.pi) if am <= (a1 or 2 * math.pi) else a1 - 2 * math.pi
    step = 2 * math.acos(max(0.0, 1 - error / r)) if r > error else math.pi / 2
    count = max(2, int(math.ceil(abs(sweep) / step)))
    out = [tuple(start)]
    for i in range(1, count):
        a = a0 + sweep * i / count
        out.append((_whole(cx + r * math.cos(a)), _whole(cy + r * math.sin(a))))
    out.append(tuple(end))
    return out


def circle_points(x, y, r, error=ARC_ERROR):
    count = max(12, int(math.ceil(math.pi / math.acos(max(0.0, 1 - error / r)))) if r > error else 12)
    count += -count % 4
    return [
        (_whole(x + r * math.cos(2 * math.pi * i / count)), _whole(y + r * math.sin(2 * math.pi * i / count)))
        for i in range(count)
    ]


def curve_points(points, error=ARC_ERROR):
    """A cubic Bezier as straight pieces."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = points
    bend = max(math.hypot(x0 - 2 * x1 + x2, y0 - 2 * y1 + y2), math.hypot(x1 - 2 * x2 + x3, y1 - 2 * y2 + y3))
    count = min(400, max(4, int(math.ceil(math.sqrt(0.75 * bend / error)))))
    out = []
    for i in range(count + 1):
        t = i / count
        a, b, c, d = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t**3
        out.append((_whole(a * x0 + b * x1 + c * x2 + d * x3), _whole(a * y0 + b * y1 + c * y2 + d * y3)))
    return out


def _whole(value):
    return int(math.floor(value + 0.5))


# ------------------------------------------------------------------------------------------------------- the pads
def _rect(hw, hh):
    return [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]


def _corner_outline(w, h, r, cut, corners):
    """A rectangle with corners rounded by r, those named in `corners` cut off by `cut` instead (pad's frame, y down)."""
    out = []
    for name, sx, sy in (("top_left", -1, -1), ("top_right", 1, -1), ("bottom_right", 1, 1), ("bottom_left", -1, 1)):
        x, y = sx * w / 2, sy * h / 2
        if name in corners:
            two = [(x, y - sy * cut), (x - sx * cut, y)]
        elif r > 0:
            cx, cy = x - sx * r, y - sy * r
            count = max(2, int(math.ceil(math.pi / 4 / math.acos(max(0.0, 1 - 1_000 / r)))) if r > 1_000 else 2)
            two = [
                (cx + sx * r * math.cos(math.pi / 2 * i / count), cy + sy * r * math.sin(math.pi / 2 * i / count))
                for i in range(count + 1)
            ]
        else:
            two = [(x, y)]
        # (each corner goes from its upright side to its level one: every second one the other way, to go round)
        out += two if sx * sy > 0 else two[::-1]
    return out


def pad_shapes(pad, grow_x=0, grow_y=0, scaled=False):
    """The pad's copper as [(points, radius, filled)] in its own frame, the copper's middle at (0, 0): the chain or the
    filled polygon, with a round pen of that radius around it. `grow_x`, `grow_y`: wider by that on each side (solder
    mask, paste); `scaled`: a share of the pad's size, so the corners shrink along."""
    w, h = pad.width + 2 * grow_x, pad.height + 2 * grow_y
    grow = grow_x if grow_x == grow_y and not scaled else 0
    if pad.shape == "custom" and (pad.primitives or w <= 0 or h <= 0):
        return _custom_shapes(pad, min(grow_x, grow_y))
    if w <= 0 or h <= 0:
        return []
    if pad.shape == "circle" or (pad.shape == "custom" and pad.anchor == "circle"):  # (nothing but its anchor)
        return [([(0, 0)], w / 2, False)]
    if pad.shape == "oval":
        return [_oval(w, h)]
    if pad.shape == "trapezoid":
        dx, dy = pad.delta_x / 2, pad.delta_y / 2
        hw, hh = pad.width / 2, pad.height / 2
        points = [(-hw + dx, -hh - dy), (hw - dx, -hh + dy), (hw + dx, hh - dy), (-hw - dx, hh + dy)]
        if grow_x == grow_y >= 0:
            return [(points, grow_x, True)]
        return [(shrink(points, -min(grow_x, grow_y)), 0, True)]
    if pad.shape == "roundrect":
        short = min(pad.width, pad.height)
        if pad.chamfer > 0 and pad.chamfers:
            if grow > 0:
                outline = _corner_outline(
                    pad.width, pad.height, pad.corner * short, pad.chamfer * short, pad.chamfers
                )
                return [(outline, grow, True)]
            short = min(w, h)
            return [(_corner_outline(w, h, pad.corner * short, pad.chamfer * short, pad.chamfers), 0, True)]
        r = min(pad.corner, 0.5) * short + grow if not scaled else min(pad.corner, 0.5) * min(w, h)
        r = max(0.0, min(r, w / 2, h / 2))
        if r > 0:
            return [_rounded(w, h, r)]
    if grow > 0:
        return [(_rect(pad.width / 2, pad.height / 2), grow, True)]
    return [(_rect(w / 2, h / 2), 0, True)]


def _oval(w, h):
    r = min(w, h) / 2
    if w == h:
        return ([(0, 0)], r, False)
    return ([(-(w / 2 - r), 0), (w / 2 - r, 0)], r, False) if w > h else ([(0, -(h / 2 - r)), (0, h / 2 - r)], r, False)


HATCHES = ("hatch", "reverse_hatch", "cross_hatch")


def hatched(ring, style, width, common):
    """The slanting lines in an area, as many as KiCad draws and in the same places: 10 line widths apart, counted from
    the board's corner."""
    out, half = [], math.sqrt(0.5)
    if width <= 0 or len(ring) < 3:
        return out
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    if style == "cross_hatch":
        step, bars, far = 10 * width / half, [], (x1 - x0) + (y1 - y0) + 2 * width
        for sign in (1, -1):  # x + y, x - y
            low, high = (x0 + y0, x1 + y1) if sign > 0 else (x0 - y1, x1 - y0)
            for n in range(int(low // step), int(high // step) + 2):
                a, b = step * n - 2 * width * half, step * n
                bars.append(
                    [[
                        (_whole((v + u) / 2), _whole(sign * (v - u) / 2))
                        for v, u in ((a, x0 - y1 - far), (b, x0 - y1 - far), (b, x1 + y1 + far), (a, x1 + y1 + far))
                    ]]
                )  # fmt: skip
        for polygon in poly.intersection(poly.union(bars), poly.clean([ring], "nonzero")):
            out.append(Op("area", rings=cut_in.contours(polygon), **common))
        return out
    sign, step = (1, 10 * width) if style == "hatch" else (-1, 10 * width)
    values = [x + sign * y for x, y in ring]
    for n in range(int(math.floor(min(values) / step)), int(math.ceil(max(values) / step)) + 1):
        here, spots = step * n, []
        for (a, va), (b, vb) in zip(zip(ring, values), zip(ring[1:] + ring[:1], values[1:] + values[:1])):
            if (va > here) != (vb > here):
                spots.append(a[0] + (b[0] - a[0]) * (here - va) / (vb - va))
        spots.sort()
        for a, b in zip(spots[::2], spots[1::2]):
            ends = [(_whole(x), _whole(sign * (here - x))) for x in (a, b)]
            if ends[0] != ends[1]:
                out.append(Op("draw", width=width, points=ends, **common))
    return out


def _rounded(w, h, r):
    hw, hh = w / 2 - r, h / 2 - r
    if hw < 0.5 and hh < 0.5:
        return ([(0, 0)], r, False)
    if hw < 0.5 or hh < 0.5:
        return _oval(w, h)
    return (_rect(hw, hh), r, True)


def shrink(points, by):
    """A convex polygon moved in by `by` on every side; [] when nothing is left."""
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))
    sign = 1 if area > 0 else -1
    lines = []
    for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
        dx, dy = x1 - x0, y1 - y0
        long = math.hypot(dx, dy)
        if long:
            nx, ny = -dy / long * sign, dx / long * sign
            lines.append((x0 + nx * by, y0 + ny * by, dx, dy))
    out = []
    for (x0, y0, ax, ay), (x1, y1, bx, by_) in zip(lines, lines[1:] + lines[:1]):
        cross = ax * by_ - ay * bx
        if abs(cross) < 1e-9:
            continue
        t = ((x1 - x0) * by_ - (y1 - y0) * bx) / cross
        out.append((x0 + ax * t, y0 + ay * t))
    left = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(out, out[1:] + out[:1]))
    if left * sign <= 0 or any(
        (b[0] - a[0]) * line[2] + (b[1] - a[1]) * line[3] < 0
        for a, b, line in zip(out[-1:] + out[:-1], out, lines)
    ):
        return []
    return out


def op_shapes(op):
    """An op as geom.Shapes."""
    if op.kind == "area":
        return [geom.Shape(ring, 0, True) for ring in op.rings]
    if op.kind == "draw":
        return [geom.Shape(_apart(op.points), op.width // 2)]
    if op.kind == "arc":
        return [geom.Shape(arc_points(*op.points), op.width // 2)]
    (x, y), kind = op.at, op.aperture[0]
    if kind == "C":
        return [geom.disc(x, y, op.aperture[1])]
    if kind == "R" or kind == "O":
        w, h = op.aperture[1:3]
        return [geom.box(x - w // 2, y - h // 2, x - w // 2 + w, y - h // 2 + h, min(w, h) // 2 if kind == "O" else 0)]
    out = [
        geom.Shape([(px + x, py + y) for px, py in points], size // 2, piece == "poly")
        for piece, size, points in op.aperture[1]
        if piece != "dot" or len(op.aperture[1]) == 1
    ]
    return out


def _custom_shapes(pad, grow):
    shapes = []
    if pad.anchor == "rect":
        shapes.append((_rect(pad.width / 2, pad.height / 2), 0, True))
    else:
        shapes.append(([(0, 0)], pad.width / 2, False))
    for one in pad.primitives:
        shapes += _graphic_shapes(one)
    if grow >= 0:
        return [(points, radius + grow, filled) for points, radius, filled in shapes]
    whole = [
        poly.grown_chain(geom.Shape(_apart([(_whole(x), _whole(y)) for x, y in points]), _whole(radius), filled))
        for points, radius, filled in shapes
    ]
    less = poly.offset(poly.union(whole), grow, error=1_000)
    return [(ring, 0, True) for polygon in less for ring in cut_in.contours(polygon)]


def _graphic_shapes(one):
    """A drawing as [(points, radius, filled)] in its own frame."""
    pen, points = one.width / 2, [tuple(p) for p in one.points]
    fill = bool(one.fill)
    if one.kind == "circle":
        (cx, cy), (px, py) = points
        r = math.hypot(px - cx, py - cy)
        if fill:
            return [([(cx, cy)], r + pen, False)]
        ring = circle_points(cx, cy, r)
        return [(ring + ring[:1], pen, False)]
    if one.kind == "arc":
        return [(arc_points(*points), pen, False)]
    if one.kind == "curve":
        return [(curve_points(points), pen, False)]
    if one.kind == "rect":
        (x0, y0), (x1, y1) = points
        points = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        if one.radius:
            w, h = abs(x1 - x0), abs(y1 - y0)
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            points = [(x + mx, y + my) for x, y in _corner_outline(w, h, min(one.radius, w / 2, h / 2), 0, ())]
        return [(points, pen, True)] if fill else [(points + points[:1], pen, False)]
    if one.kind == "poly":
        if len(points) > 1 and points[0] == points[-1]:
            points = points[:-1]
        return [(points, pen, True)] if fill else [(points + points[:1], pen, False)]
    if one.kind in ("line", "polyline"):
        return [(points, pen, False)]
    return []


def aperture_of(shapes, matrix):
    """The shapes of a pad, turned by `matrix`, as an aperture: ("C", d), ("R", w, h), ("O", w, h) or ("M", pieces)
    with pieces (kind, radius, points): "poly", "line" or "dot". Whole nanometres, y down."""
    a, b, c, d = matrix[:4]
    turned = [
        ([(_whole(a * x + c * y), _whole(b * x + d * y)) for x, y in points], radius, filled)
        for points, radius, filled in shapes
    ]
    if len(turned) == 1:
        points, radius, filled = turned[0]
        size = _whole(2 * radius)
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        if len(points) == 1:
            if points[0] == (0, 0):
                return ("C", size)
        elif len(points) == 2 and (w == 0 or h == 0) and abs(xs[0] + xs[1]) <= 1 and abs(ys[0] + ys[1]) <= 1:
            return ("O", w + size, h + size)
        elif len(points) == 4 and size == 0 and filled and len(set(xs)) == 2 and len(set(ys)) == 2:
            if abs(max(xs) + min(xs)) <= 1 and abs(max(ys) + min(ys)) <= 1:
                aa, bb, cc, dd = shapes[0][0]  # (the exact size, not that of rounded corners)
                exact_w, exact_h = abs(bb[0] - aa[0]) or abs(cc[0] - aa[0]), abs(cc[1] - aa[1])
                return ("R",) + ((_whole(exact_w), _whole(exact_h)) if abs(b) < 0.5 else (_whole(exact_h), _whole(exact_w)))
    pieces = []
    for points, radius, filled in turned:
        points = _clean(points, filled)
        if filled and len(points) > 2:
            pieces.append(("poly", 0, tuple(points)))
        size = _whole(2 * radius)
        if size > 0:
            closed = points + points[:1] if filled and len(points) > 2 else points
            pieces += [("line", size, (p, q)) for p, q in zip(closed, closed[1:])]
            pieces += [("dot", size, (p,)) for p in points]
    return ("M", tuple(pieces))


def _clean(points, closed=False):
    """Without points that repeat the one before."""
    out = [points[0]]
    for p in points[1:]:
        if p != out[-1]:
            out.append(p)
    if closed and len(out) > 1 and out[0] == out[-1]:
        out.pop()
    return out


def _corners_in(aperture):
    return sum(len(piece[2]) for piece in aperture[1]) if aperture[0] == "M" else 0


# ------------------------------------------------------------------------------------------- what is on a layer
class Layers:
    """What is on each layer of one design's board. `notes` fills while layers are asked for."""

    def __init__(self, design, options=None):
        self.design, self.board, self.options = design, design.board, options or Options()
        self.copper = list(self.board.copper)
        self.notes = []
        self.connected = None

    def note(self, text):
        if text not in self.notes:
            self.notes.append(text)

    def ops(self, layer):
        out = []
        for placed in self.board.footprints:
            out += self.footprint_drawings(placed, layer)
        for placed in self.board.footprints:
            out += self.pads(placed, layer)
        out += self.vias(layer)
        out += self.tracks(layer)
        out += self.zones(self.board, layer)
        for one in self.board.graphics:
            out += self.drawing(one, layer, None, "")
        if layer.endswith(".Mask"):
            out = self.with_minimum_web(out)
        if layer.endswith(".SilkS") and self.options.subtract_mask:
            openings = Layers(self.design, self.options).ops(layer[:2] + "Mask")
            for op in openings:
                op.clear = True
                op.function = op.ref = ""
                op.net = op.pin = None
            out += openings
        return out

    # -- pads and vias
    def mask_margin(self, placed, pad, kind="mask"):
        """How much an opening is bigger than the pad. An opening that belongs to no copper is drawn as it is."""
        if not _on_copper(pad):
            return 0
        for owner in (pad, placed):
            if kind in owner.margins:
                return owner.margins[kind]
            own = getattr(owner, kind + "_margin")
            if own >= 0:
                return own
        return getattr(self.board, kind + "_margin")

    def paste_ratio(self, placed, pad):
        if not _on_copper(pad):
            return 0
        for owner in (pad, placed):
            if owner.paste_ratio or "paste_ratio" in owner.margins:
                return owner.paste_ratio
        return self.board.paste_ratio

    def pads(self, placed, layer):
        out = []
        side = layer.partition(".")[2]
        for pad in placed.pads:
            if layer not in expand_layers(pad.layers, self.copper):
                continue
            if side == "Cu":
                if pad.kind == "npth" and _all_hole(pad):
                    continue
                if pad.drill and pad.unused_layers and not self.has_copper(placed, pad, layer):
                    continue
                pad = on_layer(pad, layer)
                shapes = pad_shapes(pad)
            elif side == "Mask":
                grow = self.mask_margin(placed, pad)
                pad = on_layer(pad, layer[:2] + "Cu")
                shapes = pad_shapes(pad, grow, grow)
            elif side == "Paste":
                grow = self.mask_margin(placed, pad, "paste")
                ratio = self.paste_ratio(placed, pad)
                pad = on_layer(pad, layer[:2] + "Cu")
                shapes = pad_shapes(
                    pad, grow + _whole(ratio * pad.width), grow + _whole(ratio * pad.height), bool(ratio)
                )
            else:
                shapes = pad_shapes(pad)
            if not shapes:
                continue
            matrix = pad_matrix(placed, pad)
            at = apply(matrix, pad.offset_x, pad.offset_y)
            op = Op("flash", at, function=self.pad_function(placed, pad, layer), owner=pad.uid)
            if side == "Cu":
                op.net, op.ref, op.pin, op.pin_name = pad.net, placed.reference, pad.number, pad.pin_name
            op.aperture = aperture_of(shapes, matrix)
            if op.aperture[0] == "M" and (not self.options.macros or _corners_in(op.aperture) > MACRO_LIMIT):
                out += _as_areas(op)
            elif op.aperture[0] != "M" or op.aperture[1]:
                out.append(op)
        return out

    def pad_function(self, placed, pad, layer):
        if not layer.endswith(".Cu"):
            return "" if not layer.endswith((".Mask", ".Paste")) else "Material"
        purpose = {
            "bga": "BGAPad,CuDef", "fiducial_glob": "FiducialPad,Global", "fiducial_loc": "FiducialPad,Local",
            "testpoint": "TestPad", "heatsink": "HeatsinkPad", "castellated": "CastellatedPad",
        }.get(pad.purpose)  # fmt: skip
        if purpose:
            return purpose
        return {"thru": "ComponentPad", "npth": "WasherPad", "edge": "ConnectorPad"}.get(pad.kind, "SMDPad,CuDef")

    def vias(self, layer):
        out = []
        kind = layer.partition(".")[2]
        if kind not in ("Cu", "Mask"):
            return out
        for via in self.board.vias:
            spans = via_layers(via, self.copper)
            if kind == "Mask":
                front = layer.startswith("F.")
                if (self.copper[0] if front else self.copper[-1]) not in spans:
                    continue
                tented = self.options.tent_vias
                if tented is None:
                    side = "front" if front else "back"
                    tented = via.tented.get(side, side in self.board.tented)
                if tented:
                    continue
                size = _via_size(via, layer[:2] + "Cu") + 2 * self.board.mask_margin
                out.append(Op("flash", (via.x, via.y), ("C", size), function="Material", owner=via.uid))
                continue
            if layer not in spans or (via.unused_layers and not self.has_copper(None, via, layer)):
                continue
            out.append(
                Op("flash", (via.x, via.y), ("C", _via_size(via, layer)), function="ViaPad", net=via.net, owner=via.uid)
            )
        return out

    def has_copper(self, placed, one, layer):
        """Whether a hole's copper is wanted on a layer where it can be left out: at its ends (when they are kept) and
        where a track, a pour, a via or a pad of its net touches it."""
        ends = self.copper if placed is not None else via_layers(one, self.copper)
        if one.unused_layers == "keep_ends" and layer in (ends[0], ends[-1]):
            return True
        if self.connected is None:
            self.connected, self.neighbours = _Touching(self), items.Neighbours(self.board)
        if self.connected.touches(placed, one, layer):
            return True
        shapes = items.via_shapes(one, layer) if placed is None else items.pad_shapes(one, pad_matrix(placed, one), layer=layer)
        return self.neighbours.touch(one, layer, shapes)

    def tracks(self, layer):
        out = []
        for one in self.board.tracks:
            grow = 0
            if one.layer != layer:
                if not layer.endswith(".Mask") or one.layer[:2] != layer[:2] or not one.layer.endswith(".Cu"):
                    continue
                if not one.mask:
                    continue
                grow = _own_margin(one, self.board.mask_margin)
            ends = (one.x1, one.y1), (one.x2, one.y2)
            op = Op("draw", width=one.width + 2 * grow, points=list(ends), owner=one.uid)
            if one.mid:
                op.kind, op.points = "arc", [ends[0], tuple(one.mid), ends[1]]
            if layer.endswith(".Cu"):
                op.function, op.net = "Conductor", one.net
            if op.width > 0:
                out.append(op)
        out.sort(key=lambda op: (op.width, op.net or ""))
        return out

    # -- areas and drawings
    def zones(self, owner, layer):
        out = []
        for zone in owner.zones:
            if zone.keepout is not None and not zone.net and not zone.filled:
                continue
            names = expand_layers(zone.layers, self.copper)
            if layer not in names:
                continue
            if layer not in zone.filled:
                if zone.name:
                    self.note(tr('The copper area "{area}" on {layer} is not filled: fill the areas first (Ratsnest), or it is missing in the file.', area=zone.name, layer=layer))
                elif zone.net:
                    self.note(tr("The copper area of net {net} on {layer} is not filled: fill the areas first (Ratsnest), or it is missing in the file.", net=zone.net, layer=layer))
                else:
                    self.note(tr("The copper area without a net on {layer} is not filled: fill the areas first (Ratsnest), or it is missing in the file.", layer=layer))
                continue
            rings = [ring for polygon in zone.filled[layer] for ring in cut_in.contours(polygon)]
            if rings:
                copper = layer.endswith(".Cu")
                out.append(
                    Op(
                        "area", rings=rings, function="Conductor" if copper else "", net=zone.net if copper else None,
                        owner=zone.uid,
                    )  # fmt: skip
                )
        return out

    def footprint_drawings(self, placed, layer):
        out = []
        matrix = footprint_matrix(placed)
        opt = self.options
        if layer.endswith(".Fab") and not placed.fitted and not opt.drawing_unfitted:
            return out
        for one in placed.graphics:
            out += self.drawing(one, layer, matrix, placed.reference, placed)
        for one in placed.fields:
            if one.layer != layer or (one.hidden and not opt.hidden_text) or not one.value:
                continue
            low = one.name.lower()
            if (low == "reference" and not opt.references) or (low == "value" and not opt.values):
                continue
            text = ("%s: %s" % (one.name, one.value)) if one.show_name else one.value
            out += self.text(one, text, one.x, one.y, layer, matrix, placed)
        out += self.zones_of_footprint(placed, layer, matrix)
        for op in out:
            op.ref = placed.reference
        return out

    def zones_of_footprint(self, placed, layer, matrix):
        """A footprint's own copper areas; their fill, like their outline, is in the footprint's frame."""
        out = self.zones(placed, layer)
        for op in out:
            op.rings = [[apply(matrix, x, y) for x, y in ring] for ring in op.rings]
        return out

    def text(self, one, text, x, y, layer, matrix, placed):
        """The strokes of a text (a Graphic or a Field) that stands at (x, y)."""
        style, angle = one.style or TextStyle(), one.angle
        if matrix is not None:
            x, y = apply(matrix, x, y)
            angle += placed.angle
            if one.upright:
                angle = items.upright(angle)
        return self.letters(textvars.expand(text, self.design, placed, layer), style, x, y, angle, layer, one)

    def letters(self, text, style, x, y, angle, layer, one=None, knockout=False):
        function = "Conductor" if layer.endswith(".Cu") else ""
        shape = getattr(one, "shape", None)
        knockout = knockout or getattr(one, "knockout", False)
        if style.face and shape is not None and shape.polygons and shape.text == text:
            if not knockout and (shape.angle - angle) % 360 == 0:
                rings = [cut_in.contours([[(px + x, py + y) for px, py in ring] for ring in p]) for p in shape.polygons]
                return [Op("area", rings=[ring for polygon in rings for ring in polygon], function=function)]
        if style.face:
            self.note(
                tr('The font "{face}" of the text "{text}" on {layer} is not known here: the text is written in Fission 180\'s own letters.', face=style.face, text=text.replace("\n", " ")[:40], layer=layer)
            )
        unknown = "".join(sorted({c for c in stroke_font.shown(text) if c > " " and not stroke_font.has(c)}))
        if unknown:
            self.note(
                tr("Fission 180's letters have no {characters}: the text \"{text}\" on {layer} is written with a box in that place.", characters=unknown[:20], text=text.replace("\n", " ")[:40], layer=layer)
            )
        pen = stroke_font.thickness(style)
        chains = stroke_font.strokes(text, style, x, y, angle)
        if knockout:
            box = drawings.knockout_box(text, style, x, y, angle)
            if not box:
                return []
            letters = [poly.grown_chain(geom.Shape(_apart(chain), pen // 2), outside=False) for chain in chains]
            left = poly.difference([[box]], poly.union(letters))
            return [Op("area", rings=[ring for p in left for ring in cut_in.contours(p)], function=function)]
        return [Op("draw", width=pen, points=chain, function=function) for chain in chains]

    def text_box(self, one, layer, matrix, placed):
        place = (lambda p: tuple(p)) if matrix is None else (lambda p: apply(matrix, *p))
        corners = [tuple(p) for p in one.points]
        if len(corners) == 2:
            (x0, y0), (x1, y1) = corners
            corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        corners = [place(p) for p in corners]
        out = []
        function = "Conductor" if layer.endswith(".Cu") else ""
        if one.border and one.width:
            for piece in dashes(corners + corners[:1], one.line, one.width):
                out.append(Op("draw", width=one.width, points=piece, function=function, owner=one.uid))
        text = textvars.expand(one.text, self.design, placed, layer)
        if not text:
            return out
        style, angle = one.style or TextStyle(), one.angle + (placed.angle if placed is not None else 0)
        text, x, y = drawings.text_box(text, style, corners, angle, one.margins or None, one.width)
        return out + self.letters(text, style, x, y, angle, layer, one)

    def other(self, one, layer, matrix, placed):
        """A dimension, a table or an alignment mark; what else is only kept as KiCad wrote it is told."""
        if one.text == "point":  # (a snap point: no program plots it)
            return []
        drawn = drawings.kept(one)
        if drawn is None:
            if one.text:
                self.note(tr("A {kind} on {layer} is not written to the Gerber file.", kind=known_text(one.text), layer=layer))
            else:
                self.note(tr("A drawing on {layer} is not written to the Gerber file.", layer=layer))
            return []
        place = (lambda p: tuple(p)) if matrix is None else (lambda p: apply(matrix, *p))
        out = [Op("draw", width=width, points=[place(p) for p in points]) for width, points in drawn.lines]
        for width, points, kind in drawn.dashed:
            out += [Op("draw", width=width, points=piece) for piece in dashes([place(p) for p in points], kind, width)]
        for width, x, y, r in drawn.circles:
            ends = [place((_whole(x + r), y)), place((_whole(x - r), y))]
            for up, (a, b) in ((-r, ends), (r, ends[::-1])):
                out.append(Op("arc", width=width, points=[a, place((x, _whole(y + up))), b]))
        for text, style, x, y, angle in drawn.texts:
            x, y = place((x, y))
            text = textvars.expand(text, self.design, placed, layer)
            out += self.letters(text, style, x, y, angle + (placed.angle if placed is not None else 0), layer)
        for op in out:
            op.owner = one.uid
        return out

    def drawing(self, one, layer, matrix, ref, placed=None):
        if one.hidden and one.kind == "text" and not self.options.hidden_text:
            return []
        grow = 0
        if one.layer != layer:
            if not one.mask or not one.layer.endswith(".Cu") or layer != one.layer[:2] + "Mask":
                return []
            grow = _own_margin(one, self.board.mask_margin)
        if one.kind == "text":
            at = one.points[0] if one.points else (0, 0)
            return self.text(one, one.text, at[0], at[1], layer, matrix, placed)
        if one.kind == "textbox":
            return self.text_box(one, layer, matrix, placed)
        if one.kind == "other" and one.extra:
            return self.other(one, layer, matrix, placed)
        if one.kind in ("image", "other"):
            # (KiCad does not plot a picture either: it is there to be traced)
            if one.kind == "image":
                self.note(tr("A picture on {layer} is not part of the Gerber file.", layer=layer))
            else:
                self.note(tr("A drawing on {layer} is not part of the Gerber file.", layer=layer))
            return []
        function = "Conductor" if layer.endswith(".Cu") else "Profile" if layer == "Edge.Cuts" else ""
        net = one.net if layer.endswith(".Cu") else None
        width = one.width + 2 * grow if one.width or one.fill else DEFAULT_LINE + 2 * grow
        points = [tuple(p) if matrix is None else apply(matrix, *p) for p in one.points]
        common = {"function": function, "net": net, "owner": one.uid}
        out, round_ = [], False
        if one.kind == "rect":
            place = (lambda x, y: (_whole(x), _whole(y))) if matrix is None else (lambda x, y: apply(matrix, x, y))
            (x0, y0), (x1, y1) = one.points
            x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
            r = min(one.radius, (x1 - x0) / 2, (y1 - y0) / 2)
            if r > 0 and not one.fill:
                return self.rounded_frame(x0, y0, x1, y1, r, place, width, common, one.line)
            points = [place(*p) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
            if r > 0:
                shape = _corner_outline(x1 - x0, y1 - y0, r, 0, ())
                points = [place(x + (x0 + x1) / 2, y + (y0 + y1) / 2) for x, y in shape]
        if one.kind == "circle":
            (cx, cy), (px, py) = points
            r = math.hypot(px - cx, py - cy)
            if one.fill in HATCHES:
                out += hatched(circle_points(cx, cy, r), one.fill, width, common)
            elif one.fill:
                return [Op("flash", (cx, cy), ("C", _whole(2 * r + width)), **common)]
            far = (2 * cx - px, 2 * cy - py)
            if one.line in ("", "solid"):
                up, down = (cx + (py - cy), cy - (px - cx)), (cx - (py - cy), cy + (px - cx))
                return out + [
                    Op("arc", width=width, points=[(px, py), up, far], **common),
                    Op("arc", width=width, points=[far, down, (px, py)], **common),
                ]
            chain = circle_points(cx, cy, r)
            chain, round_ = _from(chain, (px, py)), True
        elif one.kind == "arc":
            if one.line in ("", "solid"):
                return [Op("arc", width=width, points=points, **common)]
            chain, round_ = arc_points(*points), True
            (sx, sy), (cx, cy), (ex, ey) = points
            if (sx - cx) * (ey - cy) - (sy - cy) * (ex - cx) > 0:  # (the pattern begins where the arc runs clockwise)
                chain.reverse()
        elif one.kind == "curve":
            chain = curve_points(points)
        elif one.kind in ("poly", "rect"):
            chain = points + points[:1] if points and points[0] != points[-1] else points
            if one.fill in HATCHES and len(points) > 2:
                out += hatched(_clean(points, True), one.fill, width, common)
            elif one.fill and len(points) > 2:
                out.append(Op("area", rings=[_clean(points, True)], **common))
        else:
            chain = points
        if width > 0 or not out:
            for piece in dashes(chain, one.line, width, round_):
                out.append(Op("draw", width=width, points=piece, **common))
        return out

    def rounded_frame(self, x0, y0, x1, y1, r, place, width, common, line=""):
        """A frame with round corners, the corners as true arcs."""
        d = r * (1 - math.sqrt(0.5))
        corners = [
            ((x0, y0 + r), (x0 + d, y0 + d), (x0 + r, y0)), ((x1 - r, y0), (x1 - d, y0 + d), (x1, y0 + r)),
            ((x1, y1 - r), (x1 - d, y1 - d), (x1 - r, y1)), ((x0 + r, y1), (x0 + d, y1 - d), (x0, y1 - r)),
        ]  # fmt: skip
        out = []
        for here, following in zip(corners, corners[1:] + corners[:1]):
            bend, ends = [place(*p) for p in here], [place(*here[2]), place(*following[0])]
            if line in _PATTERNS:
                for piece in dashes(arc_points(*bend), line, width, True) + dashes(ends, line, width):
                    out.append(Op("draw", width=width, points=piece, **common))
                continue
            out.append(Op("arc", width=width, points=bend, **common))
            if ends[0] != ends[1]:
                out.append(Op("draw", width=width, points=ends, **common))
        return out

    # -- the narrow bridges of the solder mask
    def with_minimum_web(self, ops):
        """Where less mask than the board's minimum would stand between two openings, or in a slot of one, the bridge is
        taken away: it would come off anyway, and then lie somewhere on the board."""
        width = self.board.mask_min_width
        if width <= 0 or not ops:
            return ops
        shapes = [op_shapes(op) for op in ops]
        grid = Grid()
        for number, those in enumerate(shapes):
            if those:  # (one box for all: a key has one place in the grid)
                boxes = [shape.bounds for shape in those]
                grid.add(number, tuple(f(box[i] for box in boxes) for i, f in enumerate((min, min, max, max))))
        group = list(range(len(ops)))

        def root(n):
            while group[n] != n:
                group[n] = group[group[n]]
                n = group[n]
            return n

        wanted = {n for n, those in enumerate(shapes) if len(those) > 1 or ops[n].kind == "area"}
        for a, b in grid.pairs(width):
            if any(geom.closer(one, two, width) is not None for one in shapes[a] for two in shapes[b]):
                wanted.add(a)
                group[root(a)] = root(b)
        groups = {}
        for n in range(len(ops)):
            groups.setdefault(root(n), []).append(n)
        out, half = list(ops), width / 2 - 500
        for members in groups.values():
            if not wanted.intersection(members):
                continue
            whole = poly.union([geom.polygon(shape, 1_000, False) for n in members for shape in shapes[n]])
            closed = poly.offset(poly.offset(whole, _whole(half), 1_000), -_whole(half), 1_000)
            added = poly.opened(poly.difference(closed, whole), 2_000)
            if added:
                # (a little way into the openings, so that no hair is left between them and the bridge)
                added = poly.intersection(poly.offset(added, 2_000), poly.union(closed, whole))
                rings = [ring for polygon in added for ring in cut_in.contours(polygon)]
                out.append(Op("area", rings=rings, function="Material"))
        return out


def _apart(chain):
    """The chain without points that follow each other in the same place."""
    return [p for n, p in enumerate(chain) if not n or p != chain[n - 1]]


def _of_stack(one, layer):
    """The PadLayer of a pad or via for this copper layer; None: it is as on the first layer."""
    if not one.stack_mode or layer == "F.Cu":
        return None
    for name in (layer, "Inner" if layer.startswith("In") else layer):
        for piece in one.stack:
            if piece.layer == name:
                return piece
    return None


def on_layer(pad, layer):
    """The pad as it is on one copper layer."""
    piece = _of_stack(pad, layer)
    if piece is None:
        return pad
    pad = pad.copy()
    for name in ("shape", "width", "height", "offset_x", "offset_y", "corner", "chamfer", "chamfers", "delta_x", "delta_y",
                 "anchor", "primitives"):  # fmt: skip
        setattr(pad, name, getattr(piece, name))
    return pad


def _via_size(via, layer):
    piece = _of_stack(via, layer)
    return piece.width if piece is not None else via.size


def _on_copper(pad):
    return any(name.endswith(".Cu") for name in pad.layers)


def _from(ring, start):
    """The closed ring as a chain that begins and ends at the point nearest to `start`."""
    first = min(range(len(ring)), key=lambda n: (ring[n][0] - start[0]) ** 2 + (ring[n][1] - start[1]) ** 2)
    ring = ring[first:] + ring[:first]
    return [tuple(start)] + ring[1:] + [tuple(start)]


def _all_hole(pad):
    """A hole without copper whose "pad" is no larger than the hole."""
    if pad.offset_x or pad.offset_y or pad.shape not in ("circle", "oval"):
        return False
    return pad.width <= pad.drill and pad.height <= (pad.drill_height or pad.drill)


def _as_areas(op):
    """A flash of a complicated aperture as an area and strokes."""
    out, (x, y) = [], op.at
    common = {"function": op.function, "net": op.net, "ref": op.ref, "owner": op.owner}
    strokes = {}
    for kind, size, points in op.aperture[1]:
        moved = [(px + x, py + y) for px, py in points]
        if kind == "poly":
            out.append(Op("area", rings=[moved], **common))
        elif kind == "line":
            strokes.setdefault(size, []).append(moved)
        elif len(op.aperture[1]) == 1 or not strokes.get(size):
            out.append(Op("flash", moved[0], ("C", size), **common))
    for size, lines in strokes.items():
        chain = list(lines[0])
        for p, q in lines[1:]:
            if p == chain[-1]:
                chain.append(q)
            else:
                out.append(Op("draw", width=size, points=chain, **common))
                chain = [p, q]
        out.append(Op("draw", width=size, points=chain, **common))
    return out


# KiCad's drawing of a dashed line, in pen widths (its Board Setup: 12 on, 3 off, the round ends taken into account)
_PATTERNS = {"dash": (11, 4), "dot": (0.2, 4), "dash_dot": (11, 4, 0.2, 4), "dash_dot_dot": (11, 4, 0.2, 4, 0.2, 4)}


def _dashed_round(chain, pattern, width):
    """A fine chain that stands for an arc: the pattern runs on over its corners."""
    out, now = [], [chain[0]]
    index, left = 0, pattern[0] * width
    for (x0, y0), (x1, y1) in zip(chain, chain[1:]):
        long = math.hypot(x1 - x0, y1 - y0)
        done = 0.0
        while long - done > left:
            done += left
            spot = (_whole(x0 + (x1 - x0) * done / long), _whole(y0 + (y1 - y0) * done / long))
            if index % 2 == 0:
                out.append(now + [spot])
            now = [spot]
            index += 1
            left = pattern[index % len(pattern)] * width
        left -= long - done
        if index % 2 == 0:
            now.append((x1, y1))
    if index % 2 == 0 and len(now) > 1:
        out.append(now)
    return out


def dashes(chain, style, width, round_=False):
    """The chain in the pieces that are drawn. Every straight piece of it starts the pattern anew, as in KiCad; on an arc
    (`round_`) it runs on."""
    pattern = _PATTERNS.get(style)
    if not pattern or width <= 0:
        return [chain] if chain else []
    if round_:
        return _dashed_round(chain, pattern, width)
    out = []
    for (x0, y0), (x1, y1) in zip(chain, chain[1:]):
        long = math.hypot(x1 - x0, y1 - y0)
        done, index = 0.0, 0
        while done < long or (long == 0 and index == 0):
            step = pattern[index % len(pattern)] * width
            if index % 2 == 0:
                a, b = done / (long or 1), min(done + step, long) / (long or 1)
                out.append(
                    [
                        (_whole(x0 + (x1 - x0) * a), _whole(y0 + (y1 - y0) * a)),
                        (_whole(x0 + (x1 - x0) * b), _whole(y0 + (y1 - y0) * b)),
                    ]
                )
            done += step
            index += 1
    return out


def _own_margin(one, otherwise):
    for text in one.extra:
        if text.startswith("(solder_mask_margin"):
            return _whole(float(text.strip("()").split()[1]) * 1e6)
    return otherwise


class _Touching:
    """Which holes meet copper of their net on a layer (only for pads and vias that leave out what is not used)."""

    def __init__(self, layers):
        self.layers, self.found = layers, {}

    def on(self, layer):
        found = self.found.get(layer)
        if found is None:
            found = self.found[layer] = ([], [])
            for one in self.layers.board.tracks:
                if one.layer == layer:
                    chain = [(one.x1, one.y1), (one.x2, one.y2)]
                    if one.mid:
                        chain = arc_points(chain[0], one.mid, chain[1])
                    found[0].append((one.net, chain, one.width / 2))
            for zone in self.layers.board.zones:
                for polygon in zone.filled.get(layer, ()):
                    xs, ys = [p[0] for p in polygon[0]], [p[1] for p in polygon[0]]
                    found[1].append((zone.net, polygon, (min(xs), min(ys), max(xs), max(ys))))
        return found

    def touches(self, placed, one, layer):
        if placed is None:
            x, y, r = one.x, one.y, one.size / 2
        else:
            x, y = apply(pad_matrix(placed, one), one.offset_x, one.offset_y)
            r = max(one.width, one.height) / 2
        tracks, areas = self.on(layer)
        for net, chain, half in tracks:
            if net == one.net and any(_near(x, y, p, q) <= r + half for p, q in zip(chain, chain[1:])):
                return True
        for net, polygon, (x0, y0, x1, y1) in areas:
            if net == one.net and x0 - r <= x <= x1 + r and y0 - r <= y <= y1 + r:
                if _inside(x, y, polygon) or any(
                    _near(x, y, p, q) <= r + 1 for ring in polygon for p, q in zip(ring, ring[1:] + ring[:1])
                ):
                    return True
        return False


def _near(x, y, p, q):
    dx, dy = q[0] - p[0], q[1] - p[1]
    long = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((x - p[0]) * dx + (y - p[1]) * dy) / long)) if long else 0.0
    return math.hypot(p[0] + t * dx - x, p[1] + t * dy - y)


def _inside(x, y, polygon):
    inside = False
    for ring in polygon:
        for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
            if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
                inside = not inside
    return inside


# ------------------------------------------------------------------------------------------------------ the file
def escaped(text):
    """A value of an attribute: what the format uses itself, and what is not plain ASCII, as \\u and four digits."""
    out = []
    for char in str(text):
        code = ord(char)
        if char in "%*,\\" or code < 32 or 126 < code <= 0xFFFF:
            out.append("\\u%04X" % code)
        elif code > 0xFFFF:
            out.append("\\U%08X" % code)
        else:
            out.append(char)
    return "".join(out)


def _mm(value):
    """An aperture's number: millimetres, six decimals."""
    sign = "-" if value < 0 else ""
    whole, rest = divmod(abs(int(value)), 1_000_000)
    return "%s%d.%06d" % (sign, whole, rest)


class _Writer:
    def __init__(self, options, origin=(0, 0)):
        self.x2, self.ox, self.oy = options.x2, origin[0], origin[1]
        self.apertures, self.macros = {}, {}  # (aperture, function): number, body: name
        self.body = []
        self.now = None  # the aperture in use
        self.at = None
        self.state = {}
        self.clear = False

    def attribute(self, text):
        return "%%%s*%%" % text if self.x2 else "G04 #@! %s*" % text

    def x(self, x):
        return x - self.ox

    def y(self, y):
        return self.oy - y

    def use(self, aperture, function):
        number = self.apertures.setdefault((aperture, function), 10 + len(self.apertures))
        if self.now != number:
            self.body.append("D%d*" % number)
            self.now = number

    def to(self, op):
        want = {}
        if op.pin is not None:
            want["P"] = "%s,%s" % (escaped(op.ref), escaped(op.pin))
            if op.pin_name:
                want["P"] += "," + escaped(op.pin_name)
        elif op.ref:
            want["C"] = escaped(op.ref)
        if op.net is not None:
            want["N"] = escaped(op.net)
        for key in list(self.state):
            if key not in want:
                self.body.append(self.attribute("TD.%s" % key))
                del self.state[key]
        for key, value in want.items():
            if self.state.get(key) != value:
                self.body.append(self.attribute("TO.%s,%s" % (key, value)))
                self.state[key] = value

    def polarity(self, clear):
        if clear != self.clear:
            self.body.append("%LPC*%" if clear else "%LPD*%")
            self.clear = clear

    def move(self, p, code):
        self.body.append("X%dY%dD0%d*" % (self.x(p[0]), self.y(p[1]), code))
        self.at = p

    def draw(self, op, attributes=True):
        self.polarity(op.clear)
        if attributes:
            self.to(op)
        if op.kind == "flash":
            self.use(op.aperture, op.function)
            self.move(op.at, 3)
        elif op.kind == "area":
            if op.function:
                self.body.append(self.attribute("TA.AperFunction,%s" % op.function))
            for ring in op.rings:
                if len(ring) < 3:
                    continue
                self.body.append("G36*")
                self.move(ring[0], 2)
                for p in ring[1:]:
                    self.move(p, 1)
                self.move(ring[0], 1)
                self.body.append("G37*")
            if op.function:
                self.body.append(self.attribute("TD.AperFunction"))
        elif op.kind == "draw":
            self.use(("C", op.width), op.function)
            points = _clean(op.points)
            if self.at != points[0] or len(points) == 1:
                self.move(points[0], 2)
            for p in points[1:] or points:
                self.move(p, 1)
        else:
            self.use(("C", op.width), op.function)
            self.arc(*op.points)

    def arc(self, start, mid, end):
        found = arc_centre(start, mid, end)
        if self.at != start:
            self.move(start, 2)
        # (three points in a line, and a radius of metres that I and J cannot hold: straight)
        if found is None or found[2] > 9e9:
            self.move(end, 1)
            return
        cx, cy, _r = found
        # (y down: a positive cross product is a turn clockwise, on the screen and so for the reader of the file)
        cross = (mid[0] - start[0]) * (end[1] - start[1]) - (mid[1] - start[1]) * (end[0] - start[0])
        self.body += ["G75*", "G03*" if cross < 0 else "G02*"]
        self.body.append(
            "X%dY%dI%dJ%dD01*"
            % (self.x(end[0]), self.y(end[1]), _whole(cx) - start[0], start[1] - _whole(cy))
        )
        self.body.append("G01*")
        self.at = end

    def heads(self):
        """The macros and apertures in use, to stand before the body."""
        out, macros = ["G04 APERTURE LIST*"], {}
        define = []
        for (aperture, function), number in self.apertures.items():
            if aperture[0] == "M":
                name = macros.get(aperture)
                if name is None:
                    name = macros[aperture] = "Pad%d" % (len(macros) + 1)
                    out += _macro(name, aperture[1])
                text = name
            else:
                text = "%s,%s" % (aperture[0], "X".join(_mm(max(size, 0)) for size in aperture[1:]))
            if function:
                define.append(self.attribute("TA.AperFunction,%s" % function))
            define.append("%%ADD%d%s*%%" % (number, text))
            if function:
                define.append(self.attribute("TD"))
        return out + define + ["G04 APERTURE END LIST*"]


def _macro(name, pieces):
    lines = []
    for kind, size, points in pieces:
        flat = ",".join("%s,%s" % (_mm(x), _mm(-y)) for x, y in points)
        if kind == "poly":
            # one corner a line: the format allows it, and long lines trouble old readers
            corners = ["%s,%s" % (_mm(x), _mm(-y)) for x, y in points + points[:1]]
            lines.append("4,1,%d,\n%s,\n0*" % (len(points), ",\n".join(corners)))
        elif kind == "line":
            lines.append("20,1,%s,%s,0*" % (_mm(size), flat))
        else:
            lines.append("1,1,%s,%s*" % (_mm(size), flat))
    return ["%%AM%s*" % name] + lines[:-1] + [lines[-1] + "%"]


def _now(options):
    return options.date or datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def _guid(name):
    """The same number for the same project: X2 wants one in the file."""
    digits = hashlib.md5(name.encode("utf-8")).hexdigest()
    return "%s-%s-4%s-8%s-%s" % (digits[:8], digits[8:12], digits[13:16], digits[17:20], digits[20:])


def header(design, options, function, polarity="Positive"):
    """The lines a file of ours begins with, up to the format."""
    revision = design.board.title.revision or "rev?"
    say = (lambda t: "%%%s*%%" % t) if options.x2 else (lambda t: "G04 #@! %s*" % t)
    lines = [
        say("TF.GenerationSoftware,%s,%s,%s" % (SOFTWARE[0], SOFTWARE[1], escaped(options.version))),
        say("TF.CreationDate,%s" % _now(options)),
        say("TF.ProjectId,%s,%s,%s" % (escaped(design.name), _guid(design.name), escaped(revision))),
        say("TF.SameCoordinates,%s" % ("Original" if options.origin == "page" else "PX%xPY%x" % tuple(
            abs(v) for v in design.board.origin
        ))),
        say("TF.FileFunction,%s" % function),
    ]  # fmt: skip
    if polarity:
        lines.append(say("TF.FilePolarity,%s" % polarity))
    return lines


def write(design, ops, options, function, polarity="Positive"):
    """The text of a Gerber file with these ops."""
    origin = tuple(design.board.origin) if options.origin == "drill" else (0, 0)
    writer = _Writer(options, origin)
    for op in ops:
        writer.draw(op, options.netlist or op.pin is None and op.net is None)
    lines = header(design, options, function, polarity)
    lines += [
        "%FSLAX46Y46*%", "G04 Gerber Fmt 4.6, Leading zero omitted, Abs format (unit mm)*",  # no-tr
        "G04 Created by Fission 180*",  # no-tr
        "%MOMM*%", "%LPD*%", "G01*",
    ]  # fmt: skip
    return "\n".join(lines + writer.heads() + writer.body + ["M02*", ""])


def layer_file(design, layer, options=None, layers=None):
    """The Gerber text of one layer. `layers`: a Layers() kept for all of them (its notes come together)."""
    options = options or Options()
    layers = layers or Layers(design, options)
    ops = layers.ops(layer)
    # what takes away comes after everything it takes away from
    ops = [op for op in ops if not op.clear] + [op for op in ops if op.clear]
    polarity = "Negative" if layer.endswith(".Mask") else "" if layer == "Edge.Cuts" else "Positive"
    return write(design, ops, options, file_function(layer, layers.copper), polarity)


def files(design, options=None, name=None, notes=None):
    """{file name: text}: a Gerber file for each layer and the job file."""
    options = options or Options()
    layers = Layers(design, options)
    name = name or design.name
    out, listed = {}, []
    for layer in options.layers or default_layers(design.board):
        named = file_name(name, layer, options, design.board)
        if named.lower() in {one.lower() for one in out}:  # (two layers that a person gave one name: Windows would keep the last)
            named = file_name(name, layer, options)
        out[named] = layer_file(design, layer, options, layers)
        listed.append((named, layer))
    out["%s-job.gbrjob" % safe_name(name)] = job(design, listed, options)
    if notes is not None:
        notes += [one for one in layers.notes if one not in notes]
    return out


# ------------------------------------------------------------------------------------------------ the job file
def board_size(design):
    """(width, height) of the outline in nm, (0, 0) when there is none; the pen's width is not counted."""
    box = outline_box(design)
    return (box[2] - box[0], box[3] - box[1]) if box else (0, 0)


def outline_box(design):
    """(left, top, right, bottom) of what is drawn on Edge.Cuts, or None."""
    xs, ys = [], []
    for op in Layers(design, Options()).ops("Edge.Cuts"):
        points = op.points or []
        if op.kind == "arc":
            points = arc_points(*points, error=100)
        elif op.kind == "area":
            points = [p for ring in op.rings for p in ring]
        elif op.kind == "flash":
            r = op.aperture[1] // 2
            points = [(op.at[0] - r, op.at[1] - r), (op.at[0] + r, op.at[1] + r)]
        xs += [p[0] for p in points]
        ys += [p[1] for p in points]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def _long_mm(value):
    return round(value / 1e6, 6)


_JOB_KINDS = {"copper": "Copper", "core": "Dielectric", "prepreg": "Dielectric"}


def job(design, listed, options):
    """The .gbrjob file: the board's facts and the list of the files (JSON, Ucamco's Gerber Job Format)."""
    board, rules = design.board, design.rules
    copper = list(board.copper)
    width, height = board_size(design)
    default = rules.classes[0] if rules.classes else None
    gap = min([one.clearance for one in rules.classes] or [0])
    line = min([one.width for one in board.tracks] or [default.track if default else 0])
    outer = {"Layers": "Outer", "PadToPad": _long_mm(gap), "PadToTrack": _long_mm(gap), "TrackToTrack": _long_mm(gap),
             "MinLineWidth": _long_mm(line)}  # fmt: skip
    rules_out = [outer] + ([dict(outer, Layers="Inner")] if len(copper) > 2 else [])
    data = {
        "Header": {
            "GenerationSoftware": {"Vendor": SOFTWARE[0], "Application": SOFTWARE[1], "Version": options.version},
            "CreationDate": _now(options),
        },
        "GeneralSpecs": {
            "ProjectId": {
                "Name": design.name, "GUID": _guid(design.name), "Revision": board.title.revision or "rev?",
            },  # fmt: skip
            "Size": {"X": _long_mm(width), "Y": _long_mm(height)},
            "LayerNumber": len(copper),
            "BoardThickness": _long_mm(board.thickness),
        },
        "DesignRules": rules_out,
        "FilesAttributes": [],
        "MaterialStackup": [],
    }
    if board.finish and board.finish != "None":
        data["GeneralSpecs"]["Finish"] = board.finish
    for named, layer in listed:
        function = file_function(layer, copper).replace("Soldermask", "SolderMask").replace("Paste,", "SolderPaste,")
        data["FilesAttributes"].append(
            {
                "Path": named,
                "FileFunction": function.replace("Profile,NP", "Profile"),
                "FilePolarity": "Negative" if layer.endswith(".Mask") else "Positive",
            }
        )
    for one in board.stack:
        kind = _JOB_KINDS.get(one.kind)
        entry = {"Name": one.name}
        if kind is None:
            low = one.kind.lower()
            kind = "SolderMask" if "mask" in low else "Legend" if "silk" in low else "SolderPaste" if "paste" in low else ""
            entry["Name"] = one.kind
        if not kind:
            continue
        entry = dict({"Type": kind}, **entry)
        if one.color:
            entry["Color"] = one.color
        if one.thickness and kind not in ("Legend", "SolderPaste"):
            entry["Thickness"] = _long_mm(one.thickness)
        if one.material:
            entry["Material"] = one.material
        data["MaterialStackup"].append(entry)
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


__all__ = [
    "Layers", "Op", "Options", "default_layers", "file_function", "file_name", "files", "job", "layer_file", "layer_title",
    "outline_box", "pad_shapes", "safe_name", "write",
]  # fmt: skip
