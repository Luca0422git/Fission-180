# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drill files: Excellon (what every board house reads) or Gerber X2, a file for each pair of layers a hole goes
through, plated and unplated holes in files of their own or together, and a drill map with a table.

    files(design, options) -> {file name: text}
    holes(board) -> [Hole]          table(holes) -> [Tool]

y is turned over here (the file's y goes up), as in the Gerber files, so that both lie on each other."""

import math
from dataclasses import dataclass

from .. import __version__
from . import gerber, stroke_font
from .model import TextStyle
from .place import cos_sin, footprint_matrix, apply
from .units import INCH
from ..i18n import tr


@dataclass
class Options:
    format: str = "excellon"  # or "gerber" (X2)
    unit: str = "mm"  # or "inch"
    merge: bool = False  # plated and unplated in one file
    slots: str = "g85"  # or "route": the milled way, M15 / M16
    origin: str = "page"  # or "drill"
    map: str = ""  # "gerber": also a drill map
    date: str = ""
    version: str = __version__


@dataclass
class Hole:
    """In board coordinates (nm, y down). A slot goes from (x, y) to (x2, y2) with a tool of `size`."""

    x: int
    y: int
    size: int
    x2: int = None
    y2: int = None
    plated: bool = True
    layers: tuple = (1, 2)  # the copper layers' numbers it goes from and to, 1 the front
    use: str = "via"  # "via", "component", "castellated"
    owner: str = ""
    ref: str = ""
    net: str = ""

    @property
    def slot(self):
        return self.x2 is not None

    @property
    def middle(self):
        return ((self.x + self.x2) // 2, (self.y + self.y2) // 2) if self.slot else (self.x, self.y)


@dataclass
class Tool:
    number: int
    size: int
    plated: bool
    use: str
    holes: list


def holes(board, notes=None):
    """Every hole of the board: vias, then pads."""
    out, copper = [], list(board.copper)
    for via in board.vias:
        if via.drill <= 0:
            if notes is not None:
                notes.append(tr("A via at {position} has no drill size: it is not in the drill file.", position=_where(via.x, via.y)))
            continue
        ends = (1, len(copper))
        if via.kind != "through" and all(name in copper for name in via.layers):
            ends = tuple(sorted(copper.index(name) + 1 for name in via.layers))
        out.append(Hole(via.x, via.y, via.drill, layers=ends, owner=via.uid, net=via.net))
    for placed in board.footprints:
        matrix = footprint_matrix(placed)
        for pad in placed.pads:
            if pad.drill <= 0 or pad.kind in ("smd", "edge"):
                if pad.drill > 0 and notes is not None:
                    notes.append(tr("Pad {number} of {part} has a hole, but is a pad for soldering on top: the hole is not drilled.", number=pad.number, part=placed.reference))
                continue
            x, y = apply(matrix, pad.x, pad.y)
            hole = Hole(x, y, pad.drill, plated=pad.kind != "npth", layers=(1, len(copper)), use="component",
                        owner=pad.uid, ref=placed.reference, net=pad.net)  # fmt: skip
            if pad.purpose == "castellated":
                hole.use = "castellated"
            if pad.drill_height and pad.drill_height != pad.drill:
                long, small = max(pad.drill, pad.drill_height), min(pad.drill, pad.drill_height)
                c, s = cos_sin(placed.angle + pad.angle)
                half = (long - small) / 2
                # along the pad's x, or its y when the slot is taller than wide
                dx, dy = (half * c, -half * s) if pad.drill > pad.drill_height else (half * s, half * c)
                hole.size = small
                hole.x, hole.y = _whole(x - dx), _whole(y - dy)
                hole.x2, hole.y2 = _whole(x + dx), _whole(y + dy)
            out.append(hole)
    return out


def _whole(value):
    return int(math.floor(value + 0.5))


def _where(x, y):
    return "(%.2f, %.2f) mm" % (x / 1e6, -y / 1e6)


def table(found):
    """The tools for these holes, the smallest first: one for each size, plating and use."""
    groups = {}
    for hole in found:
        groups.setdefault((not hole.plated, hole.size, hole.use != "via", hole.use), []).append(hole)
    out = []
    for number, key in enumerate(sorted(groups), 1):
        group = sorted(groups[key], key=lambda h: (h.slot, h.x, h.y))
        out.append(Tool(number, key[1], not key[0], key[3], group))
    return out


def sets(design, options):
    """[(what is added to the file's name, layers, holes)]: a set for each file."""
    found = holes(design.board)
    count = len(design.board.copper)
    out = []
    for pair in sorted({one.layers for one in found} | {(1, count)}, key=lambda p: (p != (1, count), p)):
        here = [one for one in found if one.layers == pair]
        if pair != (1, count):
            out.append(("L%d-L%d" % pair, pair, here))
        elif options.merge:
            out.append(("", pair, here))
        else:
            out.append(("PTH", pair, [one for one in here if one.plated]))
            bare = [one for one in here if not one.plated]
            out.append(("NPTH", pair, bare))
    return out


def files(design, options=None, name=None, notes=None):
    """{file name: text}. A file is written even when it has no holes in it: an empty NPTH file says that there are
    none, a missing one leaves the board house guessing."""
    options = options or Options()
    if notes is not None:
        holes(design.board, notes)
    base = gerber.safe_name(name or design.name)
    out = {}
    for suffix, pair, found in sets(design, options):
        plating = "mixed" if options.merge and pair == (1, len(design.board.copper)) else suffix
        if options.format == "gerber":
            out["%s-%sdrl.gbr" % (base, suffix + "-" if suffix else "")] = _gerber(design, found, pair, plating, options)
        else:
            out["%s%s.drl" % (base, "-" + suffix if suffix else "")] = _excellon(design, found, pair, plating, options)
    if options.map:
        out["%s-drl_map.gbr" % base] = drill_map(design, options)
    return out


def _function(design, pair, plating):
    """The X2 attribute "file function" of a drill file."""
    first, last = pair
    count = len(design.board.copper)
    if plating == "mixed":
        return "MixedPlating,%d,%d" % pair
    if plating == "NPTH":
        return "NonPlated,%d,%d,NPTH" % pair
    if (first, last) == (1, count):
        return "Plated,%d,%d,PTH" % pair
    return "Plated,%d,%d,%s" % (first, last, "Blind" if first == 1 or last == count else "Buried")


def _use(tool, pair, count):
    kind = "NPTH" if not tool.plated else "PTH" if pair == (1, count) else (
        "Blind" if pair[0] == 1 or pair[1] == count else "Buried")  # fmt: skip
    use = {"via": "ViaDrill", "castellated": "CastellatedDrill"}.get(tool.use, "ComponentDrill")
    return "%s,%s,%s" % ("Plated" if tool.plated else "NonPlated", kind, use)


def _number(value, unit):
    """A coordinate with a decimal point: a tenth of a micrometre, or a millionth of an inch."""
    text = "%.4f" % (value / 1e6) if unit == "mm" else "%.6f" % (value / INCH)
    whole, _dot, rest = text.partition(".")
    text = "%s.%s" % (whole, rest.rstrip("0") or "0")
    return "0.0" if text == "-0.0" else text


def _excellon(design, found, pair, plating, options):
    metric = options.unit == "mm"
    ox, oy = design.board.origin if options.origin == "drill" else (0, 0)
    tools = table(found)
    date = options.date or gerber._now(options)
    lines = [
        "M48",
        "; DRILL file Fission 180 %s date %s" % (options.version, date[:19]),  # no-tr
        "; FORMAT={-:-/ absolute / %s / decimal}" % ("metric" if metric else "inch"),  # no-tr
        "; #@! TF.CreationDate,%s" % date,  # no-tr
        "; #@! TF.GenerationSoftware,%s,%s,%s" % (gerber.SOFTWARE + (options.version,)),  # no-tr
        "; #@! TF.FileFunction,%s" % _function(design, pair, plating),  # no-tr
        "FMAT,2",
        "METRIC" if metric else "INCH",
    ]
    for tool in tools:
        lines.append("; #@! TA.AperFunction,%s" % _use(tool, pair, len(design.board.copper)))  # no-tr
        lines.append("T%dC%s" % (tool.number, "%.3f" % (tool.size / 1e6) if metric else "%.4f" % (tool.size / INCH)))
    lines += ["%", "G90", "G05"]

    def at(x, y):
        return "X%sY%s" % (_number(x - ox, options.unit), _number(oy - y, options.unit))

    for tool in tools:
        lines.append("T%d" % tool.number)
        for hole in tool.holes:
            if not hole.slot:
                lines.append(at(hole.x, hole.y))
            elif options.slots == "route":
                lines += ["G00" + at(hole.x, hole.y), "M15", "G01" + at(hole.x2, hole.y2), "M16", "G05"]
            else:
                lines += [at(hole.x, hole.y) + "G85" + at(hole.x2, hole.y2), "G05"]
    return "\n".join(lines + ["M30", ""])


def _gerber(design, found, pair, plating, options):
    """The holes as a Gerber file: a flash for each, a stroke for a slot."""
    count = len(design.board.copper)
    ops = []
    for tool in table(found):
        use = _use(tool, pair, count).rsplit(",", 1)[1]
        for hole in tool.holes:
            op = gerber.Op("flash", (hole.x, hole.y), ("C", hole.size), function=use, net=hole.net or None, ref=hole.ref)
            if hole.slot:
                op.kind, op.width, op.points = "draw", hole.size, [(hole.x, hole.y), (hole.x2, hole.y2)]
            ops.append(op)
    opts = gerber.Options(origin=options.origin, date=options.date, version=options.version)
    slots = any(hole.slot for hole in found)
    round_ones = any(not hole.slot for hole in found)
    kind = "Mixed" if slots and round_ones else "Rout" if slots else "Drill"
    return gerber.write(design, ops, opts, "%s,%s" % (_function(design, pair, plating), kind))


# ------------------------------------------------------------------------------------------------- the drill map
def _mark(index, r):
    """A sign for a tool, as strokes around (0, 0): no two alike among the first 24."""
    cross = [[(-r, -r), (r, r)], [(-r, r), (r, -r)]]
    plus = [[(-r, 0), (r, 0)], [(0, -r), (0, r)]]
    square = [[(-r, -r), (r, -r), (r, r), (-r, r), (-r, -r)]]
    diamond = [[(-r, 0), (0, -r), (r, 0), (0, r), (-r, 0)]]
    triangle = [[(-r, r), (r, r), (0, -r), (-r, r)]]
    circle = [gerber.circle_points(0, 0, r)]
    circle = [circle[0] + circle[0][:1]]
    signs = [cross, plus, circle, square, diamond, triangle, circle + plus, circle + cross, square + plus, square + cross,
             diamond + plus, diamond + cross, triangle + plus, cross + plus, circle + square, circle + diamond,
             square + diamond, circle + triangle, square + triangle, cross + plus + circle, cross + plus + square,
             cross + plus + diamond, circle + square + plus, circle + square + cross]  # fmt: skip
    return signs[index % len(signs)]


def drill_map(design, options=None):
    """A drawing for people: the outline, a sign for each tool at its holes, and the table of the tools. In English, whatever
    the window's language: it goes to the board house, and the letters of a stroke font are few."""
    # no-tr: begin
    options = options or Options()
    layers = gerber.Layers(design)
    ops = layers.ops("Edge.Cuts")
    for op in ops:
        op.function = ""
    tools = table(holes(design.board))
    pen = 100_000

    def put(chains, x, y):
        for chain in chains:
            ops.append(gerber.Op("draw", width=pen, points=[(px + x, py + y) for px, py in chain]))

    box = gerber.outline_box(design) or (0, 0, 0, 0)
    style = TextStyle(height=1_500_000, justify="left")
    y = box[3] + 6_000_000
    put(stroke_font.strokes("Drill map: %s" % design.name, style), box[0], y)
    for index, tool in enumerate(tools):
        r = max(tool.size // 2, 200_000)
        for hole in tool.holes:
            put(_mark(index, r), *hole.middle)
            if hole.slot:
                ops.append(gerber.Op("draw", width=pen, points=[(hole.x, hole.y), (hole.x2, hole.y2)]))
        y += 3_000_000
        put(_mark(index, min(r, 1_000_000)), box[0] + 1_000_000, y)
        slots = sum(1 for hole in tool.holes if hole.slot)
        text = "%.3f mm  %.4f in  %d %s%s%s" % (
            tool.size / 1e6, tool.size / INCH, len(tool.holes), "hole" if len(tool.holes) == 1 else "holes",
            " (%d slot%s)" % (slots, "" if slots == 1 else "s") if slots else "", "" if tool.plated else ", not plated",
        )  # fmt: skip
        put(stroke_font.strokes(text, style), box[0] + 3_000_000, y)
    # no-tr: end
    opts = gerber.Options(origin=options.origin, date=options.date, version=options.version)
    return gerber.write(design, ops, opts, "Drillmap")
