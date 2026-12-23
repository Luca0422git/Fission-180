# SPDX-License-Identifier: LGPL-2.1-or-later
"""A simple body for a footprint nobody has a 3D shape for: as wide as the part itself is drawn (the outline on its F.Fab
layer, else a closed outline in its print, else the size in its name), as high as its kind usually is, in its usual colour.

    solids(fp) -> [packages3d.Solid] or None when the footprint does not say how large the part is

It is a stand-in and is counted as one: what is written about a part tells it from Fission 180's own shapes (known3d.py)."""

import math
import re

from .. import board_ops, model, outline
from . import packages3d as p3

MM = 1_000_000
SMALL = 0.25  # mm: an outline thinner than this is a mark, not a part
NUMBER = r"(\d+(?:\.\d+)?)"
SILVER, IVORY, DARK = p3.TIN, "#e9e4d4", "#3b3b3f"

KINDS = (  # what the name says: height (mm, or its share of the smaller side), colour, material, extra
    (r"(?<![a-z])usb\d?.?a(?![a-z])", 7.0, SILVER, "Metal", ""),
    (r"(?<![a-z])usb.?c|type-?c", 3.2, SILVER, "Metal", ""),
    (r"(?<![a-z])usb", 2.7, SILVER, "Metal", ""),
    (r"hdmi", 3.3, SILVER, "Metal", ""),
    (r"rj-?45|rj-?11|8p8c", 13.3, SILVER, "Metal", ""),
    (r"micro.?sd|sim.?card|(?<![a-z])sim\d|sd.?card", 1.8, SILVER, "Metal", ""),
    (r"u\.?fl|ipex|mhf", 1.25, p3.GOLD, "Metal", ""),
    (r"(?<![a-z])sma(?![a-z])", 6.0, p3.GOLD, "Metal", ""),
    (r"shield", 2.0, SILVER, "Metal", ""),
    (r"terminal|phoenix|altech|ak300", 10.0, "#2f7d3a", "Plastic", ""),
    (r"potentiometer|encoder", 6.5, DARK, "Plastic", "shaft"),
    (r"cherry|kailh|(?<![a-z])mx(?![a-z])", 5.0, p3.BLACK, "Plastic", ""),
    (r"button|tact|push|(?<![a-z])sw(?![a-z])|omron|skrk|sktd|evq|(?<![a-z])pb_", "35%", p3.BLACK, "Plastic", "button"),
    (r"led|sk68|ws28|apa10|ltst|kingbright", 0.8, "#f2f2ee", "Plastic", ""),
    (r"xtal|crystal|oscillator|tcxo", "30%", SILVER, "Metal", ""),
    (r"module|wroom|wrover", 3.0, SILVER, "Metal", ""),
    (r"w?l?csp|dsbga|bumped", 0.6, p3.BLACK, "Plastic", "dot"),
    (r"bga", 1.2, p3.BLACK, "Plastic", "dot"),
    (r"lga|qfn|dfn|son(?![a-z])|mlp|mlf|powerpak|sc-?70|sot-?\d", 0.8, p3.BLACK, "Plastic", "dot"),
    (r"qfp|tqfp|lqfp|sop|soic", 1.4, p3.BLACK, "Plastic", "dot"),
    (r"r_array|resistor|shunt|(?<![a-z])r_", "50%", p3.BLACK, "Ceramic", ""),
    (r"dsub|d-sub", 12.5, SILVER, "Metal", ""),
    (r"jack|barrel", "60%", p3.BLACK, "Plastic", ""),
)
BY_LETTER = {  # the part's own name (L3), when the footprint's says nothing
    "L": ("50%", DARK, "Ceramic", ""), "FB": ("50%", DARK, "Ceramic", ""), "C": ("80%", "#b08d62", "Ceramic", ""), "R": ("30%", p3.BLACK, "Ceramic", ""),
    "SW": ("35%", p3.BLACK, "Plastic", "button"), "S": ("35%", p3.BLACK, "Plastic", "button"), "Y": ("30%", SILVER, "Metal", ""), "J": ("60%", IVORY, "Plastic", ""),
    "P": ("60%", IVORY, "Plastic", ""), "CN": ("60%", IVORY, "Plastic", ""), "U": ("20%", p3.BLACK, "Plastic", "dot"), "IC": ("20%", p3.BLACK, "Plastic", "dot"),
}  # fmt: skip


def kind(name, reference=""):
    """(usual height, colour, material, extra) of a part."""
    low = name.rsplit(":", 1)[-1].lower()
    letter = re.match(r"^[A-Z]+", reference or "")
    letter = letter[0] if letter else ""
    if letter in ("L", "FB") or re.match(r"(ind|l)_", low):
        return BY_LETTER["L"]
    for words, *found in KINDS:
        if re.search(words, low):
            return tuple(found)
    return BY_LETTER.get(letter, ("30%", p3.BLACK, "Plastic", ""))


def height(name, wide, long, usual):
    """mm. What the name says (H1.2mm, 3.2x2.5x1.1mm, ...X120N) goes before what is usual."""
    low = name.rsplit(":", 1)[-1]
    said = re.search(r"_?H%s(?:mm|_|$)" % NUMBER, low) or re.search(r"%sx%sx%smm" % (NUMBER, NUMBER, NUMBER), low, re.IGNORECASE)
    if said and 0.2 <= float(said[said.lastindex]) <= 40:
        return float(said[said.lastindex])
    ipc = re.search(r"X(\d{2,4})(?:-\d+)?[NLM]?$", low)
    if ipc and re.match(r"^[A-Z]{3,}\d", low) and 0.2 <= int(ipc[1]) / 100 <= 20:
        return int(ipc[1]) / 100
    if isinstance(usual, str):
        return round(max(0.35, min(12.0, int(usual[:-1]) / 100 * min(wide, long))), 3)
    return min(usual, 0.6) if min(wide, long) <= 1.5 else usual


def _loops(fp, layers):
    graphics = [one.copy() for one in fp.graphics if one.layer in layers and one.kind not in ("text", "textbox")]
    for one in graphics:
        one.layer = outline.EDGE
    return outline.loops(model.Board(graphics=graphics)) if graphics else []


def _pads_box(fp):
    xs = [(pad.x, pad.y, max(pad.width, pad.height) / 2) for pad in fp.pads]
    return (min(x - r for x, _y, r in xs), min(y - r for _x, y, r in xs), max(x + r for x, _y, r in xs), max(y + r for _x, y, r in xs)) if xs else None


def _area(box):
    return (box[2] - box[0]) * (box[3] - box[1])


def _around(found):
    return board_ops.join_boxes([outline.box(one) for one in found])


def _corners(box):
    x1, y1, x2, y2 = box
    return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]


def _large_enough(box, pads, share):
    thin = min(box[2] - box[0], box[3] - box[1])
    return thin >= SMALL * MM and (pads is None or _area(box) >= share * _area(pads))


def body(fp):
    """The part's outline as it is drawn: ("circle", x, y, radius) or ("ring", [(x, y)]), nm as in the footprint; or None."""
    pads = _pads_box(fp)
    back = getattr(fp, "side", "") == "back"
    for layers, share in ((("B.Fab",) if back else ("F.Fab",), 0.15), (("B.SilkS",) if back else ("F.SilkS",), 0.35)):
        found = _loops(fp, layers)
        closed = [(outline.box(one), one) for one in found if one.closed]
        closed = [(box, one) for box, one in closed if _large_enough(box, pads, share)]
        if closed:
            box, one = max(closed, key=lambda pair: abs(board_ops.area(pair[1].ring)))
            if pads and not (box[0] <= (pads[0] + pads[2]) / 2 <= box[2] and box[1] <= (pads[1] + pads[3]) / 2 <= box[3]):
                if layers[0].endswith("Fab"):  # (a part of the drawing, such as a module's antenna)
                    return "ring", _corners(_around(found))
                continue
            if one.pieces[0][0] == "circle":
                (cx, cy), at = one.pieces[0][1:]
                return "circle", cx, cy, math.dist((cx, cy), at)
            return "ring", [q for piece in one.pieces for q in outline.points(piece, 25_000)[:-1]]
        if layers[0].endswith("Fab") and found:  # (drawn with gaps: as large as the lines reach)
            whole = _around(found)
            if _large_enough(whole, pads, 0.3):
                return "ring", _corners(whole)
    said = re.search(r"%sx%s(?:x[\d.]+)?mm" % (NUMBER, NUMBER), fp.name, re.IGNORECASE)
    if said and pads and not re.search(r"p%sx" % NUMBER, said[0], re.IGNORECASE):
        w, h = float(said[1]) * MM, float(said[2]) * MM
        if (w - h) * (pads[2] - pads[0] - pads[3] + pads[1]) < 0:
            w, h = h, w
        if min(w, h) >= SMALL * MM:
            cx, cy = (pads[0] + pads[2]) / 2, (pads[1] + pads[3]) / 2
            return "ring", _corners((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2))
    return None


def solids(fp):
    """The body in mm, y up, as seen from the front, standing on the board; None when its size is nowhere."""
    drawn = body(fp)
    if drawn is None:
        return None
    turned = 1 if getattr(fp, "side", "") == "back" else -1  # (a footprint on the back is stored turned over)
    name, reference = fp.name, getattr(fp, "reference", "")
    usual, color, material, extra = kind(name, reference)
    if drawn[0] == "circle":
        x, y, radius = drawn[1] / MM, turned * drawn[2] / MM, drawn[3] / MM
        x1, y1, x2, y2 = x - radius, y - radius, x + radius, y + radius
        high = height(name, 2 * radius, 2 * radius, usual)
        out = [p3.rod(x, y, 0.0, radius, high, color, "body", material)]
    else:
        ring = [(round(a / MM, 4), round(turned * b / MM, 4)) for a, b in drawn[1]]
        x1, x2 = min(a for a, _b in ring), max(a for a, _b in ring)
        y1, y2 = min(b for _a, b in ring), max(b for _a, b in ring)
        high = height(name, x2 - x1, y2 - y1, usual)
        out = [p3.Solid("extrude", "body", color, material, height=high, points=ring)]
    middle, small = ((x1 + x2) / 2, (y1 + y2) / 2), min(x2 - x1, y2 - y1)
    if extra in ("button", "shaft"):
        up, radius = (min(1.0, high * 0.4), small * 0.25) if extra == "button" else (12.0, min(3.0, small * 0.3))
        out.append(p3.rod(*middle, high, radius, up, SILVER if extra == "shaft" else DARK, extra, "Metal" if extra == "shaft" else "Plastic"))
    elif extra == "dot" and small >= 0.8:
        first = next((pad for pad in fp.pads if pad.number in ("1", "A1")), None)
        if first is not None:
            off = max(0.25, small * 0.12)
            x = min(max(first.x / MM, x1 + off), x2 - off)
            y = min(max(turned * first.y / MM, y1 + off), y2 - off)
            out.append(p3.dot(x, y, high, min(0.4, small * 0.06)))
    return out
