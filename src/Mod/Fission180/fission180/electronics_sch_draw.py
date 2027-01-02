# SPDX-License-Identifier: LGPL-2.1-or-later
"""A schematic sheet as a picture: what electronics_draw.py paints, made from the ecad model. No window here.

    scene = sheet_scene(design, "Lamp.kicad_sch")       everything on a sheet, to show, to pick in or for render()
    items = Sheet(design, ...).of(thing)                one thing's (a part on the pointer, what a move will bring)
    scene = symbol_scene(symbol)                        a library symbol by itself (previews, the library editor)

The keys: the uid of a thing; ("field", uid, name) of a text that belongs to one (it moves by itself); ("finding", key) of a rule
check's mark."""

import base64
import math

from . import electronics_draw as draw
from .ecad import drawings, geom, netlist, place, sch_ops, textvars
from .ecad import model as m
from .ecad.kicad import pieces
from .electronics_draw import Item, Layer, Scene
from .i18n import known_text, tjoin, tr

MM = 1_000_000
WIRE, BUS, BODY, FRAME = 152_400, 304_800, 152_400, 150_000
GAP = 254_000  # between a line and its text
OPEN = 330_000  # the ring at an end that is joined to nothing
FLIPPED = {"left": "right", "right": "left", "": ""}
PAPERS = {  # mm, lying
    "A5": (210, 148), "A4": (297, 210), "A3": (420, 297), "A2": (594, 420), "A1": (841, 594), "A0": (1189, 841),
    "A": (279.4, 215.9), "B": (431.8, 279.4), "C": (558.8, 431.8), "D": (863.6, 558.8), "E": (1117.6, 863.6),
    "USLetter": (279.4, 215.9), "USLegal": (355.6, 215.9), "USLedger": (431.8, 279.4),
}


def layers():
    return [
        Layer("fill", "symbol_fill", pickable=False, lit=False),
        Layer("frame", "frame", pickable=False),
        Layer("notes", "note"),
        Layer("boxes", "sheet"),
        Layer("wires", "wire"),
        Layer("symbols", "symbol"),
        Layer("joints", "junction"),
        Layer("pins", "text"),  # (their numbers and names)
        Layer("texts", "text"),
        Layer("marks", "error"),
        Layer("values", "probe", pickable=False),
    ]


def paper_size(paper):
    """(width, height) in nm of a Sheet.paper."""
    words = (paper or "A4").split()
    if words and words[0] == "User" and len(words) >= 3:
        try:
            return int(float(words[1]) * MM), int(float(words[2]) * MM)
        except ValueError:
            words = ["A4"]
    wide, high = PAPERS.get(words[0] if words else "A4", PAPERS["A4"])
    if "portrait" in words:
        wide, high = high, wide
    return int(wide * MM), int(high * MM)


def _colour(text, else_):
    return text if text and text[0] == "#" and not text.endswith("00000000") else else_


def _picture(graphic, x, y):
    """The "picture" of an image: its pixels are 1/300 inch, times its scale."""
    try:
        data = base64.b64decode(graphic.text)
    except ValueError:
        return []
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        wide, high = int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    else:
        from .compat import QtGui

        image = QtGui.QImage.fromData(data)
        wide, high = image.width(), image.height()
    if not wide or not high:
        return []
    dot = 25_400_000 / 300 * (graphic.scale or 1.0)
    return [("picture", x, y, wide * dot, high * dot, data)]


def graphic_prims(one, matrix=None, role="note", width=BODY, fill_role="symbol_fill", text=None, stand=None):
    """([behind], [in front]) of a Graphic through `matrix`. `stand(angle, justify, vertical)`: how its text is turned."""
    matrix = matrix or (1, 0, 0, 1, 0, 0)
    put = [place.apply(matrix, x, y) for x, y in one.points]
    colour = _colour(one.color, role)
    wide = one.width or width
    if one.width < 0:  # (KiCad: no outline)
        wide = 0
    chain, closed = None, False
    kind = one.kind
    if kind in ("text", "textbox"):
        style = one.style or m.TextStyle()
        words = one.text if text is None else text
        angle, justify, vertical = one.angle, style.justify, style.vertical
        out, box = [], None
        if kind == "textbox" and len(put) >= 2:
            box = _box(put)
            if wide:
                out.append(("line", box + box[:1], wide, colour, one.line))
        elif put:
            x, y = put[0]
        else:
            return [], []
        if stand is not None:
            angle, justify, vertical = stand(angle, justify, vertical)
        else:
            angle, justify, vertical = _readable(angle, justify, vertical)
        styled = style.copy()
        styled.justify, styled.vertical = justify, vertical
        if box:
            words, x, y = drawings.text_box(words, styled, box, angle, one.margins or None, wide)
        return [], out + [draw.text_of(words, x, y, styled, _colour(style.color, colour), angle)] if words else out
    if kind == "image":
        return [], _picture(one, *put[0]) if put else []
    if kind == "rect" and len(put) >= 2:
        (x1, y1), (x2, y2) = put[0], put[1]
        chain, closed = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)], True
    elif kind == "circle" and len(put) >= 2:
        (cx, cy), (px, py) = put[0], put[1]
        r = math.hypot(px - cx, py - cy)
        chain = [(cx + r * math.cos(n * math.pi / 24), cy + r * math.sin(n * math.pi / 24)) for n in range(48)]
        closed = True
    elif kind == "arc" and len(put) >= 3:
        chain = geom.arc_points(*put[:3], error=20_000)
    elif kind == "curve" and len(put) >= 4:
        chain = geom.curve_points(put, error=20_000)
    elif kind in ("line", "polyline", "poly") and len(put) >= 2:
        chain = put
        closed = kind == "poly"
    if not chain:
        return [], []
    behind = []
    front = [("line", chain + chain[:1] if closed else chain, wide, colour, one.line)] if wide or not one.fill else []
    if one.fill and len(chain) > 2:
        if one.fill == "background":
            behind.append(("area", [chain], fill_role))
        elif one.fill == "color" and _colour(one.fill_color, None):
            behind.append(("area", [chain], one.fill_color))
        elif one.fill != "color":
            front.append(("area", [chain], colour))
    return behind, front


def _readable(angle, justify, vertical):
    """A text is read from below or from the right, never upside down."""
    turned = angle % 360
    if 90 < turned <= 270:
        up = {"top": "bottom", "bottom": "top"}.get(vertical, "")
        return turned - 180, FLIPPED[justify], up
    return turned, justify, vertical


def _box(points):
    (x1, y1), (x2, y2) = points[0], points[-1]
    x1, x2, y1, y2 = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
    return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]


# ------------------------------------------------------------------------------------------------- symbols
def _line_end(x, y, tx, ty, length):
    return x + tx * length, y + ty * length


def pin_prims(pin, x, y, tx, ty, symbol, role="pin", names=True, alternate=""):
    """([lines], [texts]) of a pin whose wire end is at (x, y) on the sheet; (tx, ty): the way to the body."""
    lines, texts = [], []
    ex, ey = _line_end(x, y, tx, ty, pin.length)
    nx, ny = -ty, tx  # across the pin
    if pin.length:
        stop = 760_000 if pin.shape in ("inverted", "inverted_clock") and pin.length > 760_000 else 0
        lines.append(("line", [(x, y), _line_end(x, y, tx, ty, pin.length - stop)], BODY, role))
        if stop:
            lines.append(("ring", *_line_end(x, y, tx, ty, pin.length - 380_000), 380_000, BODY, role))
    size = 640_000
    if pin.shape in ("clock", "inverted_clock", "clock_low", "edge_clock_high"):
        tip = _line_end(ex, ey, tx, ty, size)
        lines.append(("line", [(ex + nx * size, ey + ny * size), tip, (ex - nx * size, ey - ny * size)], BODY, role))
    if pin.shape in ("input_low", "clock_low", "output_low"):
        up = -1 if (ny if ty == 0 else nx) > 0 else 1  # (its slant lies above a level pin, left of an upright one)
        top = _line_end(ex, ey, -tx, -ty, 2 * size)
        if pin.shape == "output_low":
            lines.append(("line", [(ex + nx * up * size * 1.4, ey + ny * up * size * 1.4), top], BODY, role))
        else:
            lines.append(("line", [(ex, ey), (top[0] + nx * up * size * 1.4, top[1] + ny * up * size * 1.4), top], BODY, role))
    if pin.shape == "non_logic":
        for a, b in ((1, 1), (1, -1)):
            half = size * 0.8
            lines.append(("line", [(ex - half * a, ey - half * b), (ex + half * a, ey + half * b)], BODY, role))
    if not names:
        return lines, texts
    level = ty == 0
    angle = 0 if level else 90
    towards = "left" if (tx > 0 if level else ty < 0) else "right"
    name = alternate or pin.name
    name = "" if name == "~" or symbol.pin_names_hidden else name
    number = "" if symbol.pin_numbers_hidden else pin.number
    mx, my = _line_end(x, y, tx, ty, pin.length / 2)
    above = (0, -GAP) if level else (-GAP, 0)
    if name:
        if symbol.pin_name_offset:
            at = _line_end(ex, ey, tx, ty, symbol.pin_name_offset)
            texts.append(("text", *at, name, pin.name_size, "pin_name", angle, towards, "middle"))
        else:
            texts.append(("text", mx + above[0], my + above[1], name, pin.name_size, "pin_name", angle, "middle", "bottom"))
    if number:
        below = name and not symbol.pin_name_offset
        shift = (-above[0], -above[1]) if below else above
        texts.append(
            ("text", mx + shift[0], my + shift[1], number, pin.number_size, "pin_number", angle, "middle", "top" if below else "bottom")
        )
    return lines, texts


class Sheet:
    """Makes the items of a sheet's things. `path`: at which use of the sheet (its parts' references)."""

    def __init__(self, design, sheet=None, path=None, ends=None):
        self.design = design
        self.name = sheet or design.schematic.root
        self.path = path or (sch_ops.paths_of(design, self.name) or [""])[0]
        self.ends = ends  # sch_ops.attached(): then the open ends are marked
        self._drawn = {}
        use = next((one for one in netlist.uses(design.schematic) if one.path == self.path), None)
        self.words = textvars.of_sheet(design, use) if use is not None else {}  # what ${TITLE}, ${#}... are here

    # -- one thing
    def of(self, one):
        kind = type(one).__name__
        make = getattr(self, "_" + kind.lower(), None)
        return make(one) if make else []

    def _shape(self, drawn, placed):
        """(behind, front, texts, zone) of the drawing of a symbol so turned, at (0, 0)."""
        words = tuple(sorted(placed.alternates.items()))
        key = (id(drawn), placed.angle, placed.mirror, placed.unit, placed.body, words)
        found = self._drawn.get(key)
        if found is not None:
            return found
        here = m.SheetSymbol(angle=placed.angle, mirror=placed.mirror)
        matrix = place.symbol_matrix(here)
        role = "power" if drawn.power else "symbol"
        behind, front, texts, notes = [], [], [], []

        def stand(angle, justify, vertical):
            return place.symbol_text(here, angle, justify, vertical)

        for one in drawn.graphics:
            if one.unit not in (0, placed.unit) or one.body not in (0, placed.body) or one.hidden:
                continue
            if one.kind in ("text", "textbox") and "${" in one.text:
                notes.append(one)
                continue
            under, over = graphic_prims(one, matrix, role, stand=stand)
            behind += under
            front += over
        boxes = [draw.box_of(p) for p in front + behind if p[0] != "text"]
        for pin in drawn.pins:
            if pin.unit not in (0, placed.unit) or pin.body not in (0, placed.body) or pin.hidden:
                continue
            x, y = place.apply(matrix, pin.x, pin.y)
            c, s = place.cos_sin(pin.angle)
            tx, ty = matrix[0] * c + matrix[2] * s, matrix[1] * c + matrix[3] * s
            lines, words = pin_prims(pin, x, y, tx, ty, drawn, "power" if drawn.power else "pin", True, placed.alternates.get(pin.number, ""))
            front += lines
            texts += words
        box = draw.join(boxes)
        zone = [(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])] if box else None
        found = self._drawn[key] = (behind, front, texts, zone, notes, drawn)
        return found

    def _sheetsymbol(self, one):
        drawn = netlist.drawing(self.design.schematic, one)
        x, y = one.x, one.y
        items = []
        reference = netlist.reference_of(one, self.path)
        if drawn is None:  # (a file without the drawing: a box with its name says so)
            size = 2_540_000
            ring = [(x - size, y - size), (x + size, y - size), (x + size, y + size), (x - size, y + size)]
            lines = [("line", ring + ring[:1], BODY, "error", "dash"), ("line", [ring[0], ring[2]], BODY, "error")]
            items.append(Item(one.uid, "symbols", lines, 2, ring, tr("The drawing of {symbol} is not in this design", symbol=one.symbol)))
        else:
            behind, front, texts, zone, notes, _drawn = self._shape(drawn, one)
            moved = draw.shifted
            if behind:
                items.append(Item(one.uid, "fill", [moved(p, x, y) for p in behind]))
            front = [moved(p, x, y) for p in front]
            texts = [moved(p, x, y) for p in texts]
            matrix = place.symbol_matrix(one)
            for note in notes:
                words = textvars.expand(note.text, self.design, one, more={"REFERENCE": reference}, sheet=self.words)
                front += graphic_prims(note, matrix, "symbol", text=words, stand=lambda *a: place.symbol_text(one, *a))[1]
            if zone:
                zone = [(px + x, py + y) for px, py in zone]
            if not one.fitted and zone:
                (x1, y1), _b, (x2, y2), _d = zone
                front += [("line", [(x1, y1), (x2, y2)], BODY * 2, "error"), ("line", [(x1, y2), (x2, y1)], BODY * 2, "error")]
            items.append(Item(one.uid, "symbols", front, 2, zone, self._tip(one, drawn, reference)))
            if texts:
                items.append(Item(one.uid, "pins", texts, 2))
            if self.ends is not None:
                rings = [
                    ("ring", px, py, OPEN, 80_000, "pin_open")
                    for pin, px, py in place.pins_of(one, drawn)
                    if not pin.hidden and len(self.ends.get((px, py), ())) < 2 and pin.kind not in ("no_connect", "free")
                ]
                if rings:
                    items.append(Item(one.uid, "pins", rings, 2))
        return items + self._fields(one, reference, drawn)

    def _tip(self, one, drawn, reference):
        words = ["" if drawn.power else reference, m.field_value(one, "Value"), known_text(m.field_value(one, "Description"))]
        return tjoin("  ", dict.fromkeys(word for word in words if word))

    def _below(self, box):
        """What counts on the sheet under a box: its texts say that."""
        use = next((one for one in netlist.uses(self.design.schematic) if one.path == self.path + "/" + box.uid), None)
        return textvars.of_sheet(self.design, use) if use is not None else self.words

    def _fields(self, one, reference="", drawn=None):
        items = []
        symbol = isinstance(one, m.SheetSymbol)
        for text in one.fields:
            if text.hidden or not text.value:
                continue
            words, low = text.value, text.name.lower()
            role = {"reference": "reference", "value": "value"}.get(low, "field")
            if low == "reference" and symbol:
                words = reference
                if drawn is not None and drawn.units > 1:
                    words += _unit_letter(one, self.path, drawn)
            elif isinstance(one, m.SheetBox) and low in ("sheetname", "sheet name"):
                words, role = textvars.expand(one.name, self.design, sheet=self._below(one)), "sheet"
            elif isinstance(one, m.SheetBox) and low in ("sheetfile", "sheet file"):
                words = one.file
            elif isinstance(one, m.SheetBox):
                words = textvars.expand(words, self.design, sheet=self._below(one))
            elif symbol:
                words = textvars.expand(words, self.design, one, more={"REFERENCE": reference}, sheet=self.words)
                if low == "value" and drawn is not None and drawn.power:
                    role = "power"
            if text.show_name:
                words = "%s: %s" % (text.name, words)
            style = text.style.copy()
            stand = (lambda *a: place.symbol_text(one, *a)) if symbol else _readable
            angle, style.justify, style.vertical = stand(text.angle, style.justify, style.vertical)
            prim = draw.text_of(words, text.x, text.y, style, _colour(style.color, role), angle)
            items.append(Item(("field", one.uid, text.name), "texts", [prim], 5))
        return items

    def _wire(self, one):
        points = [tuple(p) for p in one.points]
        role, width = ("bus", BUS) if one.bus else ("wire", WIRE)
        items = [Item(one.uid, "wires", [("line", points, one.width or width, _colour(one.color, role), one.line)], 3)]
        if self.ends is not None:
            rings = [
                ("ring", x, y, OPEN, 80_000, role) for x, y in (points[0], points[-1]) if len(self.ends.get((x, y), ())) < 2
            ]
            if rings:
                items.append(Item(one.uid, "joints", rings, 3))
        return items

    def _busentry(self, one):
        line = ("line", [(one.x, one.y), (one.x + one.dx, one.y + one.dy)], one.width or WIRE, _colour(one.color, "bus"), one.line)
        return [Item(one.uid, "wires", [line], 3)]

    def _junction(self, one):
        return [Item(one.uid, "joints", [("disc", one.x, one.y, (one.diameter or 914_400) / 2, _colour(one.color, "junction"))], 2)]

    def _noconnect(self, one):
        x, y, s = one.x, one.y, 635_000
        lines = [("line", [(x - s, y - s), (x + s, y + s)], BODY, "no_connect"), ("line", [(x - s, y + s), (x + s, y - s)], BODY, "no_connect")]
        return [Item(one.uid, "joints", lines, 5, tip=tr("Left open on purpose"))]

    def _label(self, one):
        if one.kind == "class":
            return self._class_label(one)
        role = {"global": "label_global", "sheet": "label_sheet"}.get(one.kind, "label")
        role = _colour(one.style.color, role)
        style = one.style.copy()
        turned = int(one.angle) % 360
        words = textvars.expand(one.text, self.design, sheet=self.words)
        turn_ = place.turn(turned, one.x, one.y)
        at = lambda along, up: place.apply(turn_, int(along), int(-up))  # noqa: E731
        high = style.height
        half = high * 0.5 + 300_000
        angle, style.justify = {0: (0, "left"), 90: (90, "left"), 180: (0, "right"), 270: (90, "right")}.get(turned, (turned, "left"))
        if one.kind == "local":
            style.vertical = "bottom"
            x, y = one.x, one.y
            if angle == 90:
                x -= GAP
            else:
                y -= GAP
            return [Item(one.uid, "texts", [draw.text_of(words, x, y, style, role, angle)], 5)] + self._fields(one)
        style.vertical = ""
        wide = draw.text_width(words, high, style.bold, style.italic)
        points = _flag(one.shape, one.kind == "sheet", half, wide, high)
        start = points[1]
        chain = [at(a, u) for a, u in points[0]]
        prims = [("line", chain + chain[:1], WIRE, role), draw.text_of(words, *at(start, 0), style, role, angle)]
        return [Item(one.uid, "texts", prims, 5, chain, tr("Net {net}", net=words))] + self._fields(one)

    def _class_label(self, one):
        turn_ = place.turn(one.angle, one.x, one.y)
        long = one.length or 2_540_000
        top = place.apply(turn_, 0, -long)
        mark = ("disc" if one.shape == "dot" else "ring", *top, 500_000)
        prims = [("line", [(one.x, one.y), top], WIRE, "label_class"), mark + (("label_class",) if mark[0] == "disc" else (WIRE, "label_class"))]
        words = m.field_value(one, "Netclass") or one.text
        out = [Item(one.uid, "texts", prims, 5, tip=tr("Net class {name}", name=words))]
        shown = [f for f in one.fields if not f.hidden and f.value]
        if not shown and words:
            style = m.TextStyle(justify="left")
            out.append(Item(one.uid, "texts", [draw.text_of(words, top[0] + 700_000, top[1], style, "label_class")], 5))
        return out + self._fields(one)

    def _sheetbox(self, one):
        x1, y1, x2, y2 = one.x, one.y, one.x + one.width, one.y + one.height
        ring = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
        role = _colour(one.color, "sheet")
        items = [
            Item(one.uid, "fill", [("area", [ring], _colour(one.fill_color, "sheet_fill"))]),
            Item(one.uid, "boxes", [("line", ring + ring[:1], one.line_width or BODY, role)], 1, ring, tr("Sheet {sheet}: double click to open it", sheet=one.name)),
        ]
        if m.find_field(one, "Sheetname") is None and m.find_field(one, "Sheet name") is None:  # no-tr (KiCad's names)
            style = m.TextStyle(justify="left", vertical="bottom")
            items.append(Item(("field", one.uid, "Sheetname"), "texts", [draw.text_of(one.name, x1, y1 - GAP, style, "sheet")], 5))
        for pin in one.pins:
            items += self._sheetpin(pin)
        return items + self._fields(one)

    def _sheetpin(self, one):
        turned = int(one.angle + 180) % 360  # (its text goes into the box)
        turn_ = place.turn(turned, one.x, one.y)
        high = one.style.height
        half = high * 0.5
        shape = {"input": "output", "output": "input"}.get(one.shape, one.shape)
        points, start = _flag(shape, True, half, 0, high)
        chain = [place.apply(turn_, int(a), int(-u)) for a, u in points]
        angle, justify = {0: (0, "left"), 90: (90, "left"), 180: (0, "right"), 270: (90, "right")}.get(turned, (0, "left"))
        style = one.style.copy()
        style.justify, style.vertical = justify, ""
        prims = [("line", chain + chain[:1], WIRE, "label_sheet"), draw.text_of(one.text, *place.apply(turn_, int(start), 0), style, "label_sheet", angle)]
        items = [Item(one.uid, "texts", prims, 5, tip=tr("Pin {pin} of the sheet", pin=one.text))]
        if self.ends is not None and len(self.ends.get((one.x, one.y), ())) < 2:
            items.append(Item(one.uid, "joints", [("ring", one.x, one.y, OPEN, 80_000, "label_sheet")], 5))
        return items

    def _graphic(self, one):
        if one.hidden:
            return []
        if one.kind == "other":
            made = self._table(one)
            return [Item(one.uid, "notes", made, 1)] if made else []
        behind, front = graphic_prims(one, None, "note", fill_role="sheet_fill", text=textvars.expand(one.text, self.design, sheet=self.words) if one.text and one.kind != "image" else None)
        out = [Item(one.uid, "fill", behind)] if behind else []
        return out + ([Item(one.uid, "notes", front, 1)] if front else [])

    def _table(self, one):
        """A table: its lines and the texts of its cells."""
        made = drawings.kept(one)
        if made is None:
            return []
        out = [("area", [_box(cell.points)], cell.fill_color) for cell in pieces.table_cells(one)
               if cell.fill == "color" and len(cell.points) > 1 and _colour(cell.fill_color, None)]
        out += [("line", points, BODY if width == drawings._LINE else width, "note") for width, points in made.lines]
        out += [("line", points, width, "note", kind) for width, points, kind in made.dashed]
        for text, style, x, y, angle in made.texts:
            out.append(draw.text_of(textvars.expand(text, self.design, sheet=self.words), x, y, style, _colour(style.color, "note"), angle))
        return out

    # -- all of it
    def items(self):
        found = []
        for one in sch_ops.everything(self.design, self.name):
            found += self.of(one)
        return found

    def frame(self):
        """The paper with a title block."""
        sheet = sch_ops.sheet_of(self.design, self.name)
        wide, high = paper_size(sheet.paper)
        edge = 10 * MM
        x1, y1, x2, y2 = edge, edge, wide - edge, high - edge
        box = lambda a, b, c, d: ("line", [(a, b), (c, b), (c, d), (a, d), (a, b)], FRAME, "frame")  # noqa: E731
        prims = [("line", [(0, 0), (wide, 0), (wide, high), (0, high), (0, 0)], 0, "frame"), box(x1, y1, x2, y2)]
        known = self.words
        uses = netlist.uses(self.design.schematic)
        number = next((n for n, use in enumerate(uses, 1) if use.path == self.path), 1)
        use = uses[number - 1] if uses else None
        name = known.get("TITLE") or (use.box.name if use is not None and use.box is not None else self.design.name)
        left, top, row = x2 - 100 * MM, y2 - 24 * MM, 8 * MM
        if left < x1:
            return prims
        prims += [box(left, top, x2, y2), ("line", [(left, top + row), (x2, top + row)], FRAME, "frame"), ("line", [(left, top + 2 * row), (x2, top + 2 * row)], FRAME, "frame")]
        cells = [
            (left, top, name, 2_200_000, "text_dim"), (left, top + row, known.get("COMPANY", ""), 1_700_000, "text_dim"),
            (left, top + 2 * row, tr("Date {date}", date=known["ISSUE_DATE"]) if known.get("ISSUE_DATE") else "", 1_500_000, "text_dim"),
            (left + 45 * MM, top + 2 * row, tr("Rev {revision}", revision=known["REVISION"]) if known.get("REVISION") else "", 1_500_000, "text_dim"),
            (left + 72 * MM, top + 2 * row, tr("Sheet {number} of {count}", number=(use.page if use is not None else "") or number, count=max(1, len(uses))), 1_500_000, "text_dim"),
        ]
        for x, y, text, size, role in cells:
            if text:
                text = textvars.expand(text, self.design, sheet=self.words)
                room = (45 if x == left and y == top + 2 * row else 98 if x == left else 27) * MM - 3 * MM
                size = min(size, size * room / max(draw.text_width(text, size), 1))
                prims.append(("text", x + 2 * MM, y + row // 2, text, int(size), role, 0, "left", "middle"))
        return prims


def _unit_letter(one, path, drawn):
    return unit_name(netlist.unit_of(one, path), drawn)


def unit_name(unit, drawn=None):
    """"A", "B"... of a part's unit."""
    named = drawn.unit_names.get(str(unit)) if drawn is not None else ""
    if named and len(named) <= 2:
        return named
    out = ""
    while unit > 0:
        unit, rest = divmod(unit - 1, 26)
        out = chr(65 + rest) + out
    return out


def _flag(shape, arrow, half, wide, high):
    """([(along, up)] of the frame round a name, where the name starts). `arrow`: a small sign before the name instead."""
    if arrow:
        size = high * 0.5
        long = 2 * size
        points = {
            "input": [(0, size), (size, size), (long, 0), (size, -size), (0, -size)],
            "output": [(0, 0), (size, size), (long, size), (long, -size), (size, -size)],
            "bidirectional": [(0, 0), (size, size), (long, 0), (size, -size)],
            "tri_state": [(0, 0), (size, size), (long, 0), (size, -size)],
        }.get(shape, [(0, size), (long, size), (long, -size), (0, -size)])
        return points, long + 350_000
    point, edge = half, 250_000
    if shape == "input":
        end = point + edge + wide + edge
        return [(0, 0), (point, half), (end, half), (end, -half), (point, -half)], point + edge
    if shape == "output":
        end = edge + wide + edge
        return [(0, half), (end, half), (end + point, 0), (end, -half), (0, -half)], edge
    if shape in ("bidirectional", "tri_state"):
        end = point + edge + wide + edge
        return [(0, 0), (point, half), (end, half), (end + point, 0), (end, -half), (point, -half)], point + edge
    end = edge + wide + edge
    return [(0, half), (end, half), (end, -half), (0, -half)], edge


# ------------------------------------------------------------------------------------------------- the marks of a check
def finding_items(findings, accepted=(), path=None):
    """The marks of the ERC's findings on the sheet at `path`."""
    out = []
    for one in findings:
        if one.place is None or (path is not None and one.sheet and one.sheet != path) or one.severity == "ignore":
            continue
        key = one.key()
        role = "accepted" if key in accepted else one.severity
        x, y = one.place
        s = 900_000
        ring = [(x, y), (x + 0.45 * s, y - 1.3 * s), (x + 1.6 * s, y - 2.4 * s), (x + 2.4 * s, y - 1.6 * s), (x + 1.3 * s, y - 0.45 * s)]
        out.append(Item(("finding", key), "marks", [("area", [ring], role), ("ring", x, y, 0.6 * s, 120_000, role)], 6, tip=one.text))
    return out


def sheet_scene(design, sheet=None, path=None, findings=(), accepted=(), marks=True):
    """The Scene of a sheet. `marks`: rings where a pin or a wire's end is joined to nothing."""
    name = sheet or design.schematic.root
    ends = sch_ops.attached(design, name) if marks else None
    maker = Sheet(design, name, path, ends)
    items = [Item(None, "frame", maker.frame())] + maker.items() + finding_items(findings, accepted, maker.path)
    return Scene(layers(), items, (0, 0) + paper_size(sch_ops.sheet_of(design, name).paper))


def alone(symbol, unit=1, body=1):
    """A Design that holds only this library symbol, in the middle of a sheet: (design, the placed symbol)."""
    design = m.new_design("preview")
    key = symbol.id or "symbol"
    design.schematic.symbols[key] = symbol
    placed = m.SheetSymbol(symbol=key, unit=unit, body=body)
    for one in symbol.fields:
        if one.name in ("Reference", "Value"):
            field = one.copy()
            field.y = -one.y
            field.value = field.value + "?" if one.name == "Reference" and not symbol.power else field.value
            placed.fields.append(field)
    design.schematic.top.symbols.append(placed)
    return design, placed


def symbol_scene(symbol, unit=1, body=1):
    design, placed = alone(symbol, unit, body)
    maker = Sheet(design, ends={})
    return Scene(layers(), maker.of(placed), None)
