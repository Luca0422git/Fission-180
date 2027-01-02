# SPDX-License-Identifier: LGPL-2.1-or-later
"""KiCad's footprint files (.kicad_mod), and all that a footprint, a drawing, a pad or a zone looks like in a board file
(pcb.py uses it from here).

    footprint = mod.read(text)        text = mod.write(footprint)
    footprint, notes = mod.load(text) text, notes = mod.save(footprint)      with the sentences for the person

Written after the published description of the format and by looking at files that KiCad's programs wrote.

What stands in a file in another way than in the model (model.py), and is turned round here:

- In a board file, the angle of a pad and of a footprint's text holds the footprint's own angle; in the model it does not.
- In a board file, a footprint's zones, dimensions and points stand where they are on the board, not in the footprint's
  frame; in the model they are in the footprint's frame like everything else of it.
- Net numbers (files up to KiCad 9) are names in the model.
- What we do not understand is kept as text in `extra`. A piece of a part that we do understand is kept inside the name of
  that part: "(fill (new_thing 3))" goes back into the zone's own (fill ...).
"""

import hashlib
import math
import re

from .. import model, place, poly
from ..units import angle as tidy, mm_text
from . import sexpr
from .sexpr import Quoted
from ...i18n import tr

VERSION = 20241229  # what is written: KiCad 9's format
GENERATOR_VERSION = "9.0"
NAMED_NETS = 20251028  # files from about here on name the nets where older ones number them (what counts: has it a table?)
FAR = 2147.0  # mm: KiCad's own limit, whole nanometres in 32 bits


class BoardFileError(ValueError):
    """The board or footprint file is damaged or no such file; the text says what and where."""


# ------------------------------------------------------------------------------------------------- the layers
TECH = {
    "F.Mask": 1, "B.Mask": 3, "F.SilkS": 5, "B.SilkS": 7, "F.Adhes": 9, "B.Adhes": 11, "F.Paste": 13, "B.Paste": 15,
    "Dwgs.User": 17, "Cmts.User": 19, "Eco1.User": 21, "Eco2.User": 23, "Edge.Cuts": 25, "Margin": 27, "B.CrtYd": 29,
    "F.CrtYd": 31, "B.Fab": 33, "F.Fab": 35,
}
NUMBERS = {"F.Cu": 0, "B.Cu": 2}
NUMBERS.update({"In%d.Cu" % n: 2 + 2 * n for n in range(1, 31)})
NUMBERS.update(TECH)
NUMBERS.update({"User.%d" % n: 37 + 2 * n for n in range(1, 46)})
# up to KiCad 8
OLD_NAMES = ["F.Cu"] + ["In%d.Cu" % n for n in range(1, 31)] + ["B.Cu"] + [
    "B.Adhes", "F.Adhes", "B.Paste", "F.Paste", "B.SilkS", "F.SilkS", "B.Mask", "F.Mask", "Dwgs.User", "Cmts.User",
    "Eco1.User", "Eco2.User", "Edge.Cuts", "Margin", "B.CrtYd", "F.CrtYd", "B.Fab", "F.Fab",
] + ["User.%d" % n for n in range(1, 10)]
GROUPS = ("*.Cu", "*.Mask", "*.Paste", "*.SilkS", "*.Adhes", "*.CrtYd", "*.Fab", "*.User", "F&B.Cu", "*In.Cu", "Rescue")
LONG_NAMES = {  # (some files have them so)
    "F.Silkscreen": "F.SilkS", "B.Silkscreen": "B.SilkS", "F.Courtyard": "F.CrtYd", "B.Courtyard": "B.CrtYd",
    "F.Adhesive": "F.Adhes", "B.Adhesive": "B.Adhes", "User.Drawings": "Dwgs.User", "User.Comments": "Cmts.User",
    "User.Eco1": "Eco1.User", "User.Eco2": "Eco2.User", "*.Silkscreen": "*.SilkS", "*.Courtyard": "*.CrtYd",
    "*.Adhesive": "*.Adhes",
}
_KNOWN_LAYERS = {name: name for name in list(NUMBERS) + list(GROUPS)}
_KNOWN_LAYERS.update(LONG_NAMES)


# ------------------------------------------------------------------------------------------------- numbers
def length(text):
    """Millimetres of the file as nanometres; a clear error for what is no place on a board (nan, 1e30, a word)."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        raise BoardFileError(tr("{found} stands where a length should be", found=_short(text))) from None
    if not -FAR < value < FAR:  # (nan too)
        raise BoardFileError(tr("{found} mm is no length on a board", found=_short(text)))
    value *= 1e6
    return int(value + 0.5) if value >= 0 else -int(0.5 - value)


def number(text):
    try:
        value = float(text)
    except (TypeError, ValueError):
        raise BoardFileError(tr("{found} stands where a number should be", found=_short(text))) from None
    if not abs(value) < 1e12:
        raise BoardFileError(tr("{found} is no number for a board", found=_short(text)))
    return int(value) if value == int(value) else value


def degrees(text):
    return tidy(number(text))


def _short(text):
    if isinstance(text, list):
        return "(%s ...)" % (text[0] if text and not isinstance(text[0], list) else "")
    return "'%s'" % (text if len(text) < 40 else text[:37] + "...")


def number_text(value):
    """A number as short as it goes without losing anything, never as 1e-05."""
    if value == int(value) and abs(value) < 1e15:
        return "%d" % value
    out = repr(float(value))
    return ("%.15f" % value).rstrip("0") if "e" in out else out


def _pair(node):
    return length(node[1]), length(node[2])


# ------------------------------------------------------------------------------------------------- arcs
def arc_points(start, mid, end, error=500):
    """The points of an arc through three points, both ends included, off by at most `error` nm."""
    (x1, y1), (x2, y2), (x3, y3) = start, mid, end
    ax, ay, bx, by = x2 - x1, y2 - y1, x3 - x1, y3 - y1
    twice = 2.0 * (ax * by - ay * bx)
    if start == end:  # (a whole circle: the mid point is opposite)
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        sweep = 2 * math.pi
    elif abs(twice) < 1:
        return [start, end]
    else:
        a, b = ax * ax + ay * ay, bx * bx + by * by
        cx, cy = x1 + (by * a - ay * b) / twice, y1 + (ax * b - bx * a) / twice
        first, last = math.atan2(y1 - cy, x1 - cx), math.atan2(y3 - cy, x3 - cx)
        sweep = (last - first) % (2 * math.pi)
        if twice < 0:
            sweep -= 2 * math.pi
    radius = math.hypot(x1 - cx, y1 - cy)
    if radius <= error:
        return [start, mid, end]
    pieces = max(2, math.ceil(abs(sweep) / (2 * math.acos(max(0.0, 1 - error / radius)))))
    pieces = min(pieces, 720)
    begin = math.atan2(y1 - cy, x1 - cx)
    middle = [
        (int(round(cx + radius * math.cos(begin + sweep * n / pieces))), int(round(cy + radius * math.sin(begin + sweep * n / pieces))))
        for n in range(1, pieces)
    ]
    return [start] + middle + [end]


def ring_points(node):
    """(the points of a (pts ...), had it arcs)."""
    out, arcs = [], False
    for one in node:
        if one == "pts":
            continue
        head = one[0] if isinstance(one, list) and one else None
        if head == "xy":
            out.append((length(one[1]), length(one[2])))
        elif head == "arc":
            arcs = True
            found = [_pair(_need(one, key)) for key in ("start", "mid", "end")]
            piece = arc_points(*found)
            out += piece[1:] if out and out[-1] == piece[0] else piece
        else:
            raise BoardFileError(tr("{found} stands in a list of points", found=_short(one)))
    return out, arcs


def _need(node, key):
    found = sexpr.child(node, key)
    if found is None:
        raise BoardFileError(tr("({owner} ...) has no ({key} ...)", owner=sexpr.name(node), key=key))
    return found


# ------------------------------------------------------------------------------------------------- places in raw pieces
_PLACES = {"xy", "start", "mid", "end", "center", "at"}


def moved(node, change, turned=0):
    """A kept piece with every place in it put through change(x, y) and `turned` added to the angle of its texts."""
    if node and node[0] in _PLACES and len(node) > 2 and not isinstance(node[1], list) and not isinstance(node[2], list):
        x, y = change(length(node[1]), length(node[2]))
        rest = list(node[3:])
        if node[0] == "at" and turned:
            have = rest[0] if rest and not isinstance(rest[0], list) else "0"
            rest[:1] = [number_text(tidy(number(have) + turned))]
        return [node[0], mm_text(x), mm_text(y)] + rest
    if node and node[0] == "point":  # (a cross: it has no angle, KiCad refuses one)
        turned = 0
    return [moved(one, change, turned) if isinstance(one, list) else one for one in node]


def move_other(graphic, matrix, turned=0):
    """Moves a Graphic of kind "other" (dimension, table, barcode...), which is kept as KiCad's text, on the board."""
    change = lambda x, y: place.apply(matrix, x, y)  # noqa: E731
    graphic.extra = [
        sexpr.one_line(moved(sexpr.parse(text), change, turned)) if text.startswith("(") else text for text in graphic.extra
    ]


class Frame:
    """The place and angle of a footprint on the board: turns what stands on the board into its frame and back, to the
    nanometre. Rounded places come back the same: board() looks for the one whose local() is the point given."""

    def __init__(self, x, y, angle):
        self.angle = angle
        self.matrix = place.turn(angle, x, y)
        self.inverse = place.then(place.turn(0, -x, -y), place.turn(-angle))
        self.exact = angle % 90 == 0

    def local(self, x, y):
        return place.apply(self.inverse, x, y)

    def board(self, x, y):
        bx, by = place.apply(self.matrix, x, y)
        if self.exact or self.local(bx, by) == (x, y):
            return bx, by
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            if self.local(bx + dx, by + dy) == (x, y):
                return bx + dx, by + dy
        return bx, by


# ------------------------------------------------------------------------------------------------- reading: what goes along
def long_uid(text):
    """KiCad 5's "5A2B3C4D" as the uuid later versions make of it."""
    text = str(text)
    if len(text) <= 8 and re.match(r"[0-9A-Fa-f]+\Z", text):
        return "00000000-0000-0000-0000-%012x" % int(text, 16)
    return text


class Reading:
    def __init__(self, version, text, nets=None, layers=None):
        self.version = version
        self.nets = {} if nets is None else nets
        self.layers = dict(_KNOWN_LAYERS) if layers is None else layers
        self.notes = []
        self.used = set()
        self.seed = hashlib.sha1(text.encode("utf-8", "surrogatepass")).hexdigest()[:20]
        self.count = 0
        self.frame = None  # of the footprint that is being read, on a board
        self.unknown = set()
        self.where = ""  # the footprint that is being read

    def note(self, text):
        if text not in self.notes:
            self.notes.append(text)

    def layer(self, name):
        try:
            return self.layers[name]
        except (KeyError, TypeError):
            raise BoardFileError(tr("there is no layer {name}", name=_short(name))) from None

    def new_uid(self):
        """Always the same one for the same file."""
        self.count += 1
        made = hashlib.sha1(("%s %d" % (self.seed, self.count)).encode()).hexdigest()
        return "%s-%s-5%s-a%s-%s" % (made[:8], made[8:12], made[13:16], made[17:20], made[20:32])

    def uid(self, text):
        """The uid of a (uuid ...) or (tstamp ...); a second one of the same gets a new one."""
        text = long_uid(text) if self.version < 20200000 else str(text)
        if not text or text in self.used or text == "00000000-0000-0000-0000-000000000000":
            text = self.new_uid()
        self.used.add(text)
        return text

    def net(self, node):
        """The net's name of a (net ...) in any of the notations: (net 3), (net 3 "GND"), (net "GND")."""
        if len(node) > 2:
            return str(node[2])
        first = node[1]
        if isinstance(first, Quoted):
            return str(first)
        try:
            return self.nets[first]
        except KeyError:
            if first == "0":
                return ""
        if sexpr.plain_word(first) and not first.isdigit():
            return str(first)
        raise BoardFileError(tr("net number {number} is not in the board's list of nets", number=_short(first)))

    def raw(self, node):
        """How a piece we do not understand is kept."""
        if self.version < 20240108:
            node = _new_words(node, self.version < 20200000)
        self.unknown.add(sexpr.name(node))
        return sexpr.one_line(node)

    def raw_place(self, node):
        """The same for one that stands on the board although it belongs to a footprint."""
        if self.frame is not None:
            node = moved(node, self.frame.local, -self.frame.angle)
        return self.raw(node)


def _new_words(node, short):
    """Names that changed from KiCad 7 to 8. `short`: the uuids are KiCad 5's."""
    if node and node[0] == "tstamp" and len(node) == 2 and not isinstance(node[1], list):
        return ["uuid", Quoted(long_uid(node[1]) if short else node[1])]
    return [_new_words(one, short) if isinstance(one, list) else one for one in node]


def _flag(node):
    """(hide yes), (hide) -> True, (hide no) -> False."""
    return len(node) < 2 or node[1] in ("yes", "true")


# ------------------------------------------------------------------------------------------------- reading: texts
def read_style(rd, node):
    """(effects ...) -> (TextStyle, is it hidden)."""
    style, hidden = model.TextStyle(), False
    for one in node[1:]:
        if not isinstance(one, list):
            if one == "hide":
                hidden = True
            continue
        key = one[0]
        if key == "font":
            for part in one[1:]:
                if not isinstance(part, list):
                    if part == "bold":
                        style.bold = True
                    elif part == "italic":
                        style.italic = True
                    continue
                word = part[0]
                if word == "size":
                    style.height = length(part[1])
                    style.width = length(part[2]) if len(part) > 2 else style.height
                    if style.width == style.height:
                        style.width = 0
                elif word == "thickness":
                    style.thickness = length(part[1])
                elif word == "bold":
                    style.bold = _flag(part)
                elif word == "italic":
                    style.italic = _flag(part)
                elif word == "face":
                    style.face = str(part[1])
                elif word == "line_spacing":
                    style.line_spacing = number(part[1])
                elif word == "color":
                    style.color = _color(part)
                else:
                    style.extra.append("(font %s)" % rd.raw(part))  # no-tr
        elif key == "justify":
            for word in one[1:]:
                if word in ("left", "right"):
                    style.justify = str(word)
                elif word in ("top", "bottom"):
                    style.vertical = str(word)
                elif word == "mirror":
                    style.mirror = True
        elif key == "hide":
            hidden = _flag(one)
        else:
            style.extra.append(rd.raw(one))
    return style, hidden


def _color(node):
    """(color 255 0 0 1) -> "#ff0000ff"."""
    if len(node) < 4:
        return ""
    r, g, b = (max(0, min(255, int(number(x)))) for x in node[1:4])
    alpha = number(node[4]) if len(node) > 4 else 1.0
    if not (r or g or b or alpha):
        return ""
    return "#%02x%02x%02x%02x" % (r, g, b, max(0, min(255, round(alpha * 255))))


def _color_node(text):
    r, g, b = (int(text[n : n + 2], 16) for n in (1, 3, 5))
    alpha = int(text[7:9], 16) if len(text) > 7 else 255
    return ["color", str(r), str(g), str(b), number_text(round(alpha / 255, 4))]


def _read_shape(rd, node, owner):
    """(render_cache "text" angle (polygon (pts ...)...)) of a text at (x, y) of the owner."""
    shape = model.TextShape(text=str(node[1]), angle=degrees(node[2]))
    if rd.frame is not None:
        x, y = rd.frame.board(*_spot(owner))
    else:
        x, y = _spot(owner)
    for poly in sexpr.children(node, "polygon"):
        rings = [ring_points(one)[0] for one in sexpr.children(poly, "pts")]
        shape.polygons.append([[(px - x, py - y) for px, py in ring] for ring in rings])
    return shape


def _spot(owner):
    return owner.points[0] if isinstance(owner, model.Graphic) else (owner.x, owner.y)


# ------------------------------------------------------------------------------------------------- reading: drawings
SHAPES = {
    "line": "line", "rect": "rect", "circle": "circle", "arc": "arc", "poly": "poly", "curve": "curve", "text": "text",
    "text_box": "textbox", "bezier": "curve",
}
LINES = {"solid": "solid", "dash": "dash", "dot": "dot", "dash_dot": "dash_dot", "dash_dot_dot": "dash_dot_dot"}
FILLS = {
    "yes": "solid", "solid": "solid", "no": "", "none": "", "hatch": "hatch", "reverse_hatch": "reverse_hatch",
    "cross_hatch": "cross_hatch",
}


def read_graphic(rd, node, word, inside=False):
    """A gr_... or fp_... or a pad's primitive. `word` without the gr_; `inside`: belongs to a footprint."""
    kind = SHAPES[word]
    out = model.Graphic(kind=kind)
    extra, places, fill, first = out.extra, {}, None, 1
    if kind in ("text", "textbox"):
        words = [x for x in node[1:4] if not isinstance(x, list)]
        while words and words[0] == "locked" and not isinstance(words[0], Quoted):
            out.locked = True
            words.pop(0)
            first += 1
        if inside and kind == "text":  # fp_text user "..."
            words = words[1:]
            first += 1
        if not words:
            raise BoardFileError(tr("a text without its text"))
        out.text = str(words[0])
        out.style = model.TextStyle()
        first += 1
    cache = None
    for one in node[first:]:
        if not isinstance(one, list):
            if one == "locked":
                out.locked = True
            elif one == "hide":
                out.hidden = True
            else:
                rd.note(tr("A word that stands alone in a drawing is not understood and left out: {word}", word=one))
            continue
        key = one[0]
        if key in ("start", "end", "mid", "center"):
            places[key] = _pair(one)
        elif key == "layer":
            out.layer = rd.layer(one[1])
            if "knockout" in one[2:]:
                out.knockout = True
        elif key == "stroke":
            for part in one[1:]:
                if part[0] == "width":
                    out.width = length(part[1])
                elif part[0] == "type":
                    out.line = LINES.get(part[1], "")  # ("default" is solid on a board)
                elif part[0] == "color":
                    out.color = _color(part)
                else:
                    extra.append("(stroke %s)" % rd.raw(part))  # no-tr
        elif key in ("uuid", "tstamp"):
            out.uid = rd.uid(one[1])
        elif key == "width":
            out.width = length(one[1])
        elif key == "fill":
            fill = one[1] if len(one) > 1 else "yes"
            if fill not in FILLS:
                raise BoardFileError(tr("a filling {fill} is not known", fill=_short(fill)))
            fill = FILLS[fill]
        elif key == "pts":
            out.points, arcs = ring_points(one)
            if arcs:
                extra.append(rd.raw(one))
        elif key == "at":
            out.points = [_pair(one)]
            if len(one) > 3 and not isinstance(one[3], list) and one[3] != "unlocked":
                out.angle = degrees(one[3])
            if "unlocked" in one[3:]:
                out.upright = False
        elif key == "effects":
            out.style, hidden = read_style(rd, one)
            out.hidden = out.hidden or hidden
        elif key == "net":
            out.net = rd.net(one)
        elif key == "locked":
            out.locked = _flag(one)
        elif key == "hide":
            out.hidden = _flag(one)
        elif key == "unlocked":
            out.upright = not _flag(one)
        elif key == "knockout":
            out.knockout = _flag(one)
        elif key == "layers":
            names = [rd.layer(x) for x in one[1:]]
            out.layer = names[0]
            out.mask = any(x.endswith(".Mask") for x in names[1:])
            if len(names) > 2 or (len(names) == 2 and not out.mask):
                extra.append(rd.raw(one))
        elif key == "angle":
            places["angle"] = number(one[1])
        elif key == "radius":
            out.radius = length(one[1])
        elif key == "border":
            out.border = _flag(one)
        elif key == "margins":
            out.margins = [length(x) for x in one[1:]]
        elif key == "render_cache":
            cache = one
        elif key == "status":  # (KiCad 4 and 5: a number for the program itself)
            pass
        else:
            extra.append(rd.raw(one))
    if kind == "arc":
        if "mid" not in places:  # (up to KiCad 5: the centre, the start and the angle)
            places = _old_arc(places)
        out.points = [places[key] for key in ("start", "mid", "end") if key in places]
    elif kind in ("line", "rect"):
        out.points = [places[key] for key in ("start", "end") if key in places]
    elif kind == "circle":
        out.points = [places[key] for key in ("center", "end") if key in places]
    elif kind == "textbox":
        if "start" in places and "end" in places:
            out.points = [places["start"], places["end"]]
        out.angle = tidy(places.get("angle", 0))
    needed = {"line": 2, "rect": 2, "circle": 2, "arc": 3, "poly": 1, "curve": 4, "text": 1, "textbox": 2}[kind]
    if len(out.points) < needed:
        raise BoardFileError(tr("a drawing ({word}) without its points", word=node[0]))
    if fill is None or (kind == "poly" and rd.version < 20200000):
        fill = "solid" if kind == "poly" else ""
    out.fill = fill
    if rd.version < 20200000 and inside and kind == "text":
        for old, new in (("%R", "${REFERENCE}"), ("%V", "${VALUE}")):
            out.text = out.text.replace(old, new)
    if not inside and kind == "text":
        out.hidden = False  # (KiCad knows the word there and draws the text)
    if rd.frame is not None and kind == "text":
        out.angle = tidy(out.angle - rd.frame.angle)
    if cache is not None:
        out.shape = _read_shape(rd, cache, out)
        out.shape.source = out.text
    return out


def _old_arc(places):
    """KiCad 5: (start centre) (end start) (angle clockwise on the screen)."""
    if not {"start", "end", "angle"} <= set(places):
        raise BoardFileError(tr("an arc without its points"))
    (cx, cy), (x, y), sweep = places["start"], places["end"], places["angle"]
    found = {"start": (x, y)}
    for key, part in (("mid", sweep / 2), ("end", sweep)):
        found[key] = place.apply(place.turn(-part, cx, cy), x - cx, y - cy)
    return found


def read_other(rd, node, inside=False):
    """A dimension, table, image that we do not know, target...: whole, as it is."""
    out = model.Graphic(kind="other")
    for one in node[1:]:
        if isinstance(one, list) and one:
            if one[0] == "layer":
                out.layer = rd.layer(one[1])
            elif one[0] in ("uuid", "tstamp"):
                out.uid = rd.uid(one[1])
            elif one[0] == "locked":
                out.locked = _flag(one)
    out.text = sexpr.name(node)
    out.extra = [rd.raw_place(node) if inside else rd.raw(node)]
    return out


def read_image(rd, node):
    out = model.Graphic(kind="image")
    for one in node[1:]:
        if not isinstance(one, list):
            if one == "locked":
                out.locked = True
            continue
        key = one[0]
        if key == "at":
            out.points = [_pair(one)]
        elif key == "layer":
            out.layer = rd.layer(one[1])
        elif key == "scale":
            out.scale = number(one[1])
        elif key == "data":
            out.text = "".join(x for x in one[1:] if not isinstance(x, list)).replace("|", "")
        elif key in ("uuid", "tstamp"):
            out.uid = rd.uid(one[1])
        elif key == "locked":
            out.locked = _flag(one)
        else:
            out.extra.append(rd.raw(one))
    if not out.points:
        raise BoardFileError(tr("a picture without its place"))
    return out


# ------------------------------------------------------------------------------------------------- reading: pads
PAD_KINDS = {"smd": "smd", "thru_hole": "thru", "np_thru_hole": "npth", "connect": "edge"}
CONNECT = {"0": 0, "1": 1, "2": 2, "3": 3, "-1": -1}


def _set_margin(owner, field, key, value):
    if value >= 0:
        setattr(owner, field, value)
    else:
        owner.margins[key] = value


def _set_ratio(owner, value):
    owner.paste_ratio = value
    if not value:
        owner.margins["paste_ratio"] = 0


def _primitives(rd, node, extra):
    found = []
    for one in node[1:]:
        word = one[0][3:] if isinstance(one, list) and one and str(one[0]).startswith("gr_") else ""
        if word in SHAPES and word not in ("text", "text_box"):
            frame, rd.frame = rd.frame, None
            made = read_graphic(rd, one, word)
            rd.frame = frame
            if rd.version < 20200000 and made.kind == "circle" and not made.width:
                made.fill = "solid"  # (KiCad 5: a disc)
            found.append(made)
        else:
            extra.append("(primitives %s)" % rd.raw(one))  # no-tr
    return found


def _shape_part(rd, out, one, key):
    """What a pad and one layer of a pad have in common; True when it was that."""
    if key == "size":
        out.width = length(one[1])
        out.height = length(one[2]) if len(one) > 2 else out.width
    elif key == "roundrect_rratio":
        out.corner = round(number(one[1]), 12)
    elif key == "rect_delta":
        out.delta_y, out.delta_x = length(one[1]), length(one[2])
    elif key == "chamfer_ratio":
        out.chamfer = round(number(one[1]), 12)
    elif key == "chamfer":
        out.chamfers = [str(x) for x in one[1:]]
    elif key == "options":
        for part in one[1:]:
            if part[0] == "anchor":
                out.anchor = str(part[1])
            elif part[0] == "clearance" and isinstance(out, model.Pad):
                out.zone_shape = "" if part[1] == "outline" else str(part[1])
            else:
                out.extra.append("(options %s)" % rd.raw(part))  # no-tr
    elif key == "primitives":
        out.primitives = _primitives(rd, one, out.extra)
    else:
        return False
    return True


def _pad_shape(word):
    if word not in model.PAD_SHAPES:
        raise BoardFileError(tr("a pad's shape {shape} is not known", shape=_short(word)))
    return str(word)


def read_pad(rd, node):
    if len(node) < 4 or isinstance(node[2], list) or isinstance(node[3], list):
        raise BoardFileError(tr("a pad without its kind and shape"))
    if node[2] not in PAD_KINDS:
        raise BoardFileError(tr("a pad of the kind {kind} is not known", kind=_short(node[2])))
    out = model.Pad(number=str(node[1]), kind=PAD_KINDS[node[2]], shape=_pad_shape(node[3]))
    placed = False
    for one in node[4:]:
        if not isinstance(one, list):
            if one == "locked":
                out.locked = True
            continue
        key = one[0]
        if key == "at":
            placed = True
            out.x, out.y = _pair(one)
            turned = number(one[3]) if len(one) > 3 and not isinstance(one[3], list) else 0
            out.angle = tidy(turned - rd.frame.angle) if rd.frame is not None else tidy(turned)
        elif key == "layers":
            out.layers = [rd.layer(x) for x in one[1:]]
        elif key == "net":
            out.net = rd.net(one)
        elif key in ("uuid", "tstamp"):
            out.uid = rd.uid(one[1])
        elif key == "drill":
            values = [x for x in one[1:] if not isinstance(x, list)]
            if values and values[0] == "oval":
                values.pop(0)
                if values:
                    out.drill = length(values[0])
                    out.drill_height = length(values[1]) if len(values) > 1 else 0
                    if out.drill_height == out.drill:
                        out.drill_height = 0
            elif values:
                out.drill = length(values[0])
            for part in sexpr.children(one):
                if part[0] == "offset":
                    out.offset_x, out.offset_y = _pair(part)
                else:
                    out.extra.append("(drill %s)" % rd.raw(part))  # no-tr
        elif key == "pinfunction":
            out.pin_name = str(one[1])
        elif key == "pintype":
            out.pin_kind = str(one[1])
        elif _shape_part(rd, out, one, key):
            pass
        elif key == "remove_unused_layers" or key == "remove_unused_layer":
            if _flag(one):
                out.unused_layers = out.unused_layers or "remove"
        elif key == "keep_end_layers":
            if _flag(one):
                out.unused_layers = "keep_ends"
        elif key == "property":
            word = str(one[1])
            out.purpose = word[9:] if word.startswith("pad_prop_") else word
        elif key == "zone_connect":
            out.zone_connect = int(number(one[1]))
        elif key in ("thermal_bridge_width", "thermal_width"):
            out.thermal_width = length(one[1])
        elif key == "thermal_bridge_angle":
            out.thermal_angle = degrees(one[1])
        elif key == "thermal_gap":
            out.thermal_gap = length(one[1])
        elif key == "clearance":
            out.clearance = length(one[1])
        elif key == "solder_mask_margin":
            _set_margin(out, "mask_margin", "mask", length(one[1]))
        elif key == "solder_paste_margin":
            _set_margin(out, "paste_margin", "paste", length(one[1]))
        elif key in ("solder_paste_margin_ratio", "solder_paste_ratio"):
            _set_ratio(out, number(one[1]))
        elif key == "locked":
            out.locked = _flag(one)
        elif key == "padstack":
            _read_stack(rd, out, one)
        else:
            out.extra.append(rd.raw(one))
    if not placed:
        raise BoardFileError(tr("pad '{number}' has no place", number=out.number))
    if rd.version < 20200000 and out.shape == "custom" and out.anchor == "circle" and out.thermal_angle < 0:
        out.thermal_angle = 90  # (without a word it is 45 since KiCad 6)
    if out.width <= 0 or out.height <= 0:
        if out.width < 0 or out.height < 0:
            raise BoardFileError(tr("pad '{number}' has a size below zero", number=out.number))
        rd.note(tr("Pad '{number}' of {footprint} has no size: it has no copper.", number=out.number, footprint=rd.where))
    if out.drill < 0 or out.drill_height < 0:
        raise BoardFileError(tr("pad '{number}' has a hole smaller than nothing", number=out.number))
    in_order(out.extra)
    return out


def _read_stack(rd, out, node):
    for one in node[1:]:
        key = sexpr.name(one)
        if key == "mode":
            out.stack_mode = str(one[1])
        elif key == "layer":
            name = str(one[1])
            layer = model.PadLayer(layer=name if name == "Inner" else rd.layer(name))
            for part in one[2:]:
                word = sexpr.name(part)
                if word == "shape":
                    layer.shape = _pad_shape(part[1])
                elif word == "offset":
                    layer.offset_x, layer.offset_y = _pair(part)
                elif not _shape_part(rd, layer, part, word):
                    layer.extra.append(rd.raw(part))
            out.stack.append(layer)
        else:
            out.extra.append("(padstack %s)" % rd.raw(one))  # no-tr


# ------------------------------------------------------------------------------------------------- reading: zones
CONNECTS = {"yes": "solid", "no": "none", "thru_hole_only": "thru_thermal"}
KEEPOUTS = {"tracks": "tracks", "vias": "vias", "pads": "pads", "copperpour": "pour", "footprints": "footprints"}
ISLANDS = {"0": "remove", "1": "keep", "2": "below"}
HATCH_LENGTHS = ("thickness", "gap")


def read_zone(rd, node):
    out = model.Zone(uid="", thermal_gap=500_000, thermal_width=500_000)
    rings, done, thin = [], False, None
    local = rd.frame.local if rd.frame is not None else None
    for one in node[1:]:
        if not isinstance(one, list):
            if one == "locked":
                out.locked = True
            continue
        key = one[0]
        if key == "filled_polygon":
            layer, ring, island = "", [], False
            for part in one[1:]:
                word = part[0]
                if word == "pts":
                    ring, arcs = ring_points(part)
                elif word == "layer":
                    layer = rd.layer(part[1])
                elif word == "island":
                    island = _flag(part)
                else:
                    raise BoardFileError(tr("{found} in a filled area is not understood", found=_short(part)))
            layer = layer or (out.layers[0] if out.layers else "")
            if local:
                ring = [local(x, y) for x, y in ring]
            kept = out.filled.setdefault(layer, [])
            if island:
                out.island_marks.setdefault(layer, []).append(len(kept))
            kept.append([ring])
        elif key == "polygon":
            ring, arcs = ring_points(_need(one, "pts"))
            if arcs:
                out.extra.append(rd.raw_place(one))
                if local:
                    ring = ring_points(_need(sexpr.parse(out.extra[-1]), "pts"))[0]
            elif local:
                ring = [local(x, y) for x, y in ring]
            rings.append(ring)
        elif key == "net":
            out.net = rd.net(one)
        elif key == "net_name":
            if one[1] and not out.net:
                out.net = str(one[1])
        elif key == "layer":
            out.layers = [rd.layer(one[1])]
        elif key == "layers":
            out.layers = [rd.layer(x) for x in one[1:]]
        elif key in ("uuid", "tstamp"):
            out.uid = rd.uid(one[1])
        elif key == "name":
            out.name = str(one[1])
        elif key == "locked":
            out.locked = _flag(one)
        elif key == "hatch":
            out.hatch_edge = [str(one[1]), length(one[2])]
        elif key == "priority":
            out.priority = int(number(one[1]))
        elif key == "connect_pads":
            for part in one[1:]:
                if not isinstance(part, list):
                    if part not in CONNECTS:
                        raise BoardFileError(tr("a zone's connection {kind} is not known", kind=_short(part)))
                    out.connect = CONNECTS[part]
                elif part[0] == "clearance":
                    out.clearance = length(part[1])
                else:
                    out.extra.append("(connect_pads %s)" % rd.raw(part))  # no-tr
        elif key == "min_thickness":
            out.min_width = length(one[1])
        elif key == "filled_areas_thickness":
            thin = not _flag(one)
        elif key == "keepout":
            out.keepout = dict.fromkeys(KEEPOUTS.values(), False)
            for part in one[1:]:
                if part[0] in KEEPOUTS:
                    out.keepout[KEEPOUTS[part[0]]] = part[1] == "not_allowed"
                else:
                    out.extra.append("(keepout %s)" % rd.raw(part))  # no-tr
        elif key == "fill":
            done = _read_fill(rd, out, one)
        else:
            out.extra.append(rd.raw(one))
    if not out.uid:
        out.uid = rd.new_uid()
    if not rings or len(rings[0]) < 3:
        raise BoardFileError(tr("a zone without its outline"))
    out.outline = [rings]
    out.fresh = bool(out.filled) or (done and out.keepout is None)
    if rd.version < 20250210 and not thin and out.filled:
        # (up to KiCad 5: the areas are drawn with a line of min_width around them; now they are what they are)
        for layer, polygons in out.filled.items():
            wide = [poly.offset(poly.clean(rings, "nonzero"), out.min_width // 2, 1_000, outside=False) for rings in polygons]
            if layer not in out.island_marks or any(len(one) != 1 for one in wide):
                out.island_marks.pop(layer, None)
            out.filled[layer] = [[_one_ring(polygon)] for one in wide for polygon in one]  # (as newer files have them)
    in_order(out.extra)
    return out


def _read_fill(rd, out, node):
    done = False
    for one in node[1:]:
        if not isinstance(one, list):
            if one == "yes":
                done = True
            continue
        key = one[0]
        if key == "thermal_gap":
            out.thermal_gap = length(one[1])
        elif key == "thermal_bridge_width":
            out.thermal_width = length(one[1])
        elif key == "mode":
            out.fill = "hatch" if str(one[1]).startswith("hatch") else "solid"
        elif key == "smoothing":
            out.corners = "" if one[1] == "none" else str(one[1])
        elif key == "radius":
            out.corner_radius = length(one[1])
        elif key == "island_removal_mode":
            out.islands = ISLANDS.get(one[1], "remove")
        elif key == "island_area_min":
            out.island_area = number(one[1])
        elif key.startswith("hatch_") and len(one) == 2 and not isinstance(one[1], list):
            word = key[6:]
            if word in HATCH_LENGTHS:
                out.hatch[word] = length(one[1])
            elif word == "border_algorithm":
                out.hatch[word] = str(one[1])
            else:
                out.hatch[word] = number(one[1])
        elif key in ("arc_segments",):  # (KiCad 5 and before: how fine arcs are drawn)
            pass
        else:
            out.extra.append("(fill %s)" % rd.raw(one))  # no-tr
    return done


# ------------------------------------------------------------------------------------------------- reading: footprints
def read_group(rd, node):
    out = model.Group(uid="")
    for one in node[1:]:
        if not isinstance(one, list):
            if one == "locked" and not isinstance(one, Quoted):
                out.locked = True
            else:
                out.name = str(one)
            continue
        key = one[0]
        if key in ("uuid", "id", "tstamp"):
            out.uid = rd.uid(one[1])
        elif key == "members":
            out.members = [str(x) for x in one[1:]]
        elif key == "locked":
            out.locked = _flag(one)
        elif key == "name":
            out.name = str(one[1])
        else:
            out.extra.append(rd.raw(one))
    out.uid = out.uid or rd.new_uid()
    return out


def read_model(rd, node):
    out = model.Model3D(path=str(node[1]))
    for one in node[2:]:
        if not isinstance(one, list):
            if one == "hide":
                out.hidden = True
            continue
        key = one[0]
        if key in ("offset", "scale", "rotate", "at"):
            found = [number(x) for x in _need(one, "xyz")[1:4]]
            if len(found) != 3:
                raise BoardFileError(tr("a 3D model's {key} needs three numbers", key=key))
            if key == "at":  # (up to KiCad 5: in inches)
                key, found = "offset", [round(x * 25.4, 9) for x in found]
            setattr(out, key, [x + 0.0 for x in found])
        elif key == "opacity":
            out.opacity = number(one[1])
        elif key == "hide":
            out.hidden = _flag(one)
        else:
            out.extra.append(rd.raw(one))
    return out


def read_field(rd, node, name, value, first):
    """A (property "Name" "value" ...) or an older (fp_text reference "R1" ...)."""
    out = model.Field(name=name, value=value)
    cache = None
    for one in node[first:]:
        if not isinstance(one, list):
            if one == "hide":
                out.hidden = True
            continue
        key = one[0]
        if key == "at":
            out.x, out.y = _pair(one)
            turned = one[3] if len(one) > 3 and one[3] != "unlocked" else "0"
            out.angle = tidy(number(turned) - (rd.frame.angle if rd.frame is not None else 0))
            if "unlocked" in one[3:]:
                out.upright = False
        elif key == "layer":
            out.layer = rd.layer(one[1])
            out.knockout = "knockout" in one[2:]
        elif key == "effects":
            out.style, hidden = read_style(rd, one)
            out.hidden = out.hidden or hidden
        elif key == "hide":
            out.hidden = _flag(one)
        elif key == "unlocked":
            out.upright = not _flag(one)
        elif key in ("uuid", "tstamp"):
            out.uid = rd.uid(one[1])
        elif key == "render_cache":
            cache = one
        else:
            out.extra.append(rd.raw(one))
    if cache is not None:
        out.shape = _read_shape(rd, cache, out)
        out.shape.source = value
    return out


ATTRIBUTES = {
    "exclude_from_bom": ("in_bom", False), "exclude_from_pos_files": ("in_positions", False),
    "board_only": ("board_only", True), "allow_missing_courtyard": ("allow_missing_courtyard", True),
}
_ABSOLUTE = ("dimension", "point", "image", "table", "barcode")  # stand on the board, not in the frame


def read_footprint(rd, node, on_board):
    out = model.BoardFootprint(uid="", kind="") if on_board else model.Footprint(kind="")
    if len(node) < 2 or isinstance(node[1], list):
        raise BoardFileError(tr("a footprint without its name"))
    whole = str(node[1])
    out.library, _, out.name = whole.rpartition(":")
    rd.where = whole
    rd.frame = None
    if on_board:
        at = sexpr.child(node, "at")
        if at is None:
            at = ["at", "0", "0"]
        out.x, out.y = _pair(at)
        out.angle = degrees(at[3]) if len(at) > 3 and not isinstance(at[3], list) else 0
        rd.frame = Frame(out.x, out.y, out.angle)
    seen_kind = False
    for one in node[2:]:
        if not isinstance(one, list):
            if one == "locked" and on_board:
                out.locked = True
            elif one == "locked":
                out.extra.append("(locked yes)")  # no-tr
            elif one == "placed":
                out.extra.append("(placed yes)")  # no-tr
            continue
        key = one[0]
        try:
            if key == "pad":
                out.pads.append(read_pad(rd, one))
            elif key[:3] == "fp_" and key[3:] in SHAPES:
                word = key[3:]
                if word == "text" and one[1] in ("reference", "value"):
                    name = one[1].capitalize()
                    known = model.find_field(out, name)
                    made = read_field(rd, one, name, str(one[2]), 3)
                    if known is None:
                        out.fields.append(made)
                    else:
                        out.fields[out.fields.index(known)] = made
                else:
                    out.graphics.append(read_graphic(rd, one, word, inside=True))
            elif key == "property":
                name, value = str(one[1]), str(one[2])
                if len(one) == 3 and name in ("Sheetname", "Sheetfile", "Sheet name", "Sheet file") and on_board:
                    setattr(out, "sheet_name" if name.endswith("name") else "sheet_file", value)
                else:
                    out.fields.append(read_field(rd, one, name, value, 3))
            elif key == "layer":
                layer = rd.layer(one[1])
                if on_board:
                    out.side = "back" if layer == "B.Cu" else "front"
                if layer != "F.Cu" and not (on_board and layer == "B.Cu"):
                    out.extra.append(rd.raw(one))
            elif key == "at":
                pass
            elif key == "descr":
                out.description = str(one[1])
            elif key == "tags":
                out.tags = str(one[1])
            elif key == "attr":
                for word in one[1:]:
                    if word in ("smd", "through_hole"):
                        out.kind = str(word)
                        seen_kind = True
                    elif word == "virtual":  # (KiCad 5: drawn only, no part)
                        out.in_bom = out.in_positions = False
                    elif word == "dnp" and on_board:
                        out.fitted = False
                    elif word in ATTRIBUTES:
                        setattr(out, *ATTRIBUTES[word])
                    else:
                        out.extra.append("(attr %s)" % (rd.raw(word) if isinstance(word, list) else word))  # no-tr
            elif key == "model":
                out.models.append(read_model(rd, one))
            elif key == "zone":
                out.zones.append(read_zone(rd, one))
            elif key == "group":
                out.groups.append(read_group(rd, one))
            elif key == "clearance":
                out.clearance = length(one[1])
            elif key == "solder_mask_margin":
                _set_margin(out, "mask_margin", "mask", length(one[1]))
            elif key == "solder_paste_margin":
                _set_margin(out, "paste_margin", "paste", length(one[1]))
            elif key in ("solder_paste_ratio", "solder_paste_margin_ratio"):
                _set_ratio(out, number(one[1]))
            elif key == "zone_connect":
                out.zone_connect = int(number(one[1]))
            elif key == "net_tie_pad_groups":
                out.net_ties = [str(x) for x in one[1:]]
            elif key == "private_layers":
                out.private_layers = [rd.layer(x) for x in one[1:]]
            elif key in ("version", "generator", "generator_version"):
                out.source[key] = int(number(one[1])) if key == "version" else str(one[1])
            elif key == "tedit":  # (up to KiCad 6: when it was last changed, which later versions no longer keep)
                pass
            elif on_board and key == "path":
                out.path = str(one[1])
                if rd.version < 20200000:
                    out.path = "/".join(long_uid(x) for x in out.path.split("/"))
            elif on_board and key == "sheetname":
                out.sheet_name = str(one[1])
            elif on_board and key == "sheetfile":
                out.sheet_file = str(one[1])
            elif on_board and key == "locked":
                out.locked = _flag(one)
            elif on_board and key in ("uuid", "tstamp"):
                out.uid = rd.uid(one[1])
            elif key in _ABSOLUTE:
                out.graphics.append(read_other(rd, one, inside=True))
            else:
                out.extra.append(rd.raw(one))
        except BoardFileError:
            raise
        except (IndexError, TypeError, AttributeError) as error:
            raise BoardFileError(tr("({key} ...) in the footprint {footprint} is not whole", key=key, footprint=whole)) from error
    if rd.version < 20200000 and not seen_kind and out.in_bom:
        out.kind = "through_hole"  # (KiCad 5 had no word for it)
    if rd.version < 20231000:
        _old_fields(out, "B.Fab" if on_board and out.side == "back" else "F.Fab")
    if rd.version < 20220000 and not out.net_ties and out.tags.lower().startswith("net tie"):
        out.net_ties = [", ".join(dict.fromkeys(pad.number for pad in out.pads if pad.number))]  # (then said by a word)
    if on_board:
        out.uid = out.uid or rd.new_uid()
        for one in out.fields:
            if one.layer:
                one.uid = one.uid or rd.new_uid()
        for one in out.graphics + out.pads:
            one.uid = one.uid or rd.new_uid()
    in_order(out.extra)
    rd.frame = None
    return out


def _old_fields(out, layer):
    """Up to KiCad 7 only the reference and the value had a place; the symbol's own words went along as "ki_...".
    (ki_keywords, the words a symbol is searched by, are the library's and go: KiCad does the same.)"""
    kept = []
    for one in out.fields:
        if one.name == "ki_keywords":
            continue
        if one.name == "ki_description" and model.find_field(out, "Description") is None:
            one.name = "Description"
        if not one.layer and one.name != "ki_fp_filters":
            one.layer, one.hidden, one.style = layer, True, model.TextStyle(1_000_000, thickness=150_000, mirror=layer[0] == "B")
        kept.append(one)
    out.fields = kept


# ------------------------------------------------------------------------------------------------- writing: what goes along
# parts of an object that we write ourselves and into which what was kept of them goes back
_INTO = {
    "effects", "font", "stroke", "fill", "connect_pads", "keepout", "attr", "drill", "options", "primitives", "padstack",
    "general", "setup", "stackup", "thickness", "title_block",
}
# words that KiCad 9 does not know, and what they mean there when they say nothing: left out without a word
_NEW_IN_10 = {
    "duplicate_pad_numbers_are_jumpers": ("no",), "units": None, "point": (), "jumper_pad_groups": (), "barcode": (),
    "covering": ("no", "none"), "plugging": ("no", "none"), "filling": ("no", "none"), "capping": ("no", "none"),
    "backdrill": (), "tertiary_drill": (), "knockout": ("no",), "tenting": ("none",),
}


class Writing:
    def __init__(self, version=VERSION, nets=None, named=False):
        self.version = version
        self.nets = nets or {}  # {name: number}
        self.named = named  # nets by name (KiCad 10)
        self.notes = []
        self.frame = None
        self.seed = ""
        self.count = 0
        self.inside = False  # a footprint on a board, or a board: things have uuids

    def note(self, text):
        if text not in self.notes:
            self.notes.append(text)

    def uid(self, text):
        if not text:
            self.count += 1
            made = hashlib.sha1(("%s %d" % (self.seed, self.count)).encode()).hexdigest()
            text = "%s-%s-5%s-a%s-%s" % (made[:8], made[8:12], made[13:16], made[17:20], made[20:32])
        return ["uuid", Quoted(text)]

    def net(self, name, pad=False):
        if self.named:
            return ["net", Quoted(name)]
        try:
            number = str(self.nets[name])
        except KeyError:
            raise BoardFileError(tr("the net {name} is not in the list of nets", name=_short(name))) from None
        return ["net", number, Quoted(name)] if pad else ["net", number]

    def knows(self, text):
        """Can the version we write read this kept piece? One that says nothing goes without a word."""
        if self.version >= 20250501:
            return True
        head = text[1:].split(None, 1)[0].rstrip(")")
        if head not in _NEW_IN_10:
            return True
        silent = _NEW_IN_10[head]
        if silent is not None:
            words = re.findall(r"[^\s()]+", text)[1:]
            if not words or any(word not in silent + ("front", "back") for word in words):
                self.note(tr("KiCad 9 has no '{word}': it is left out of the file.", word=head))
        return False


def in_order(extra):
    """The kept pieces as the writer brings them out: those that go back into a part of the object first."""
    if len(extra) > 1:
        extra.sort(key=_order)


def _order(text):
    head = text[1:].split(None, 1)[0].rstrip(")")
    return 0 if head in _INTO else 1 if head in ("polygon", "pts") else 2


def put(wr, node, extra):
    """The kept pieces at the end of the node they were in, or inside the part of it they were in."""
    for text in extra:
        head = text[1:].split(None, 1)[0].rstrip(")") if text.startswith("(") else ""
        if not head:
            continue
        if not wr.knows(text):
            continue
        if head in _INTO:
            found = sexpr.parse(text)
            into = node if node[0] == head else sexpr.child(node, head)
            if into is not None:
                _join(wr, into, found)
                continue
        node.append(lines(text))
    return node


def lines(text):
    """A long kept piece (embedded files are megabytes) on lines of some 80 characters: KiCad 9 does not open a file with a
    line of a million."""
    if len(text) < 5_000:
        return text
    out, width = [], 0
    for token in re.findall(r'"(?:[^"\\]|\\.)*"|[^\s"]+|\s+', text):
        if width > 70 and token.isspace():
            token, width = "\n", 0
        out.append(token)
        width += len(token)
    return "".join(out)


def _join(wr, into, found):
    for one in found[1:]:
        if isinstance(one, list):
            text = sexpr.one_line(one)
            deeper = sexpr.child(into, one[0]) if one and isinstance(one[0], str) and one[0] in _INTO else None
            if deeper is not None:
                _join(wr, deeper, one)
            elif wr.knows(text):
                into.append(text)
        else:
            at = next((n for n, x in enumerate(into) if n and isinstance(x, list)), len(into))
            into.insert(at, one)


def points_text(points, indent=3):
    """(pts (xy ...)...) as text, four to a line."""
    pad = "\n" + "\t" * (indent + 1)
    places = ["(xy %s %s)" % (mm_text(x), mm_text(y)) for x, y in points]  # no-tr
    lines = [" ".join(places[n : n + 4]) for n in range(0, len(places), 4)]
    return "(pts" + pad + pad.join(lines) + "\n" + "\t" * indent + ")"


def _at(name, point):
    return [name, mm_text(point[0]), mm_text(point[1])]


# ------------------------------------------------------------------------------------------------- writing: texts
def style_node(wr, style):
    style = style or model.TextStyle()
    font = ["font"]
    if style.face:
        font.append(["face", Quoted(style.face)])
    font.append(["size", mm_text(style.height), mm_text(style.width or style.height)])
    if style.line_spacing != 1:
        font.append(["line_spacing", number_text(style.line_spacing)])
    if style.thickness:
        font.append(["thickness", mm_text(style.thickness)])
    if style.bold:
        font.append(["bold", "yes"])
    if style.italic:
        font.append(["italic", "yes"])
    if style.color:
        font.append(_color_node(style.color))
    node = ["effects", font]
    justify = [x for x in (style.justify, style.vertical, "mirror" if style.mirror else "") if x]
    if justify:
        node.append(["justify"] + justify)
    return put(wr, node, style.extra)


def _shape_node(wr, owner, text, turned):
    """The render_cache of a text, when it is still true."""
    shape = owner.shape
    if shape is None or shape.source != text or tidy(shape.angle) != tidy(turned):
        return []
    x, y = _spot(owner)
    if wr.frame is not None:
        x, y = wr.frame.board(x, y)
    node = ["render_cache", Quoted(shape.text), number_text(shape.angle)]
    for rings in shape.polygons:
        node.append(["polygon"] + [points_text([(px + x, py + y) for px, py in ring], 4) for ring in rings])
    return [node]


def field_node(wr, field, back=False):
    node = ["property", Quoted(field.name), Quoted(field.value)]
    layer = field.layer
    if not layer:
        if field.name not in ("Reference", "Value"):
            return put(wr, node, field.extra)
        layer = "%s.%s" % ("B" if back else "F", "SilkS" if field.name == "Reference" else "Fab")
    turned = tidy(field.angle + (wr.frame.angle if wr.frame is not None else 0))
    node.append(["at", mm_text(field.x), mm_text(field.y), number_text(turned)])
    if not field.upright:
        node.append(["unlocked", "yes"])
    node.append(["layer", Quoted(layer)] + (["knockout"] if field.knockout else []))
    if field.hidden:
        node.append(["hide", "yes"])
    if field.uid or wr.inside:
        node.append(wr.uid(field.uid))
    node.append(style_node(wr, field.style))
    node += _shape_node(wr, field, field.value, turned)
    return put(wr, node, field.extra)


# ------------------------------------------------------------------------------------------------- writing: drawings
_WORDS = {"line": "line", "polyline": "poly", "poly": "poly", "rect": "rect", "circle": "circle", "arc": "arc",
          "curve": "curve", "text": "text", "textbox": "text_box"}
_UNFILL = {"solid": "yes", "": "no"}


def _rounded(points, radius):
    """A rectangle with rounded corners as a polygon, for a KiCad that has none."""
    (x1, y1), (x2, y2) = points
    x1, x2, y1, y2 = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
    r = min(radius, (x2 - x1) // 2, (y2 - y1) // 2)
    s = int(round(r * (1 - math.sqrt(0.5))))
    out = []
    for start, mid, end in (
        ((x1, y1 + r), (x1 + s, y1 + s), (x1 + r, y1)), ((x2 - r, y1), (x2 - s, y1 + s), (x2, y1 + r)),
        ((x2, y2 - r), (x2 - s, y2 - s), (x2 - r, y2)), ((x1 + r, y2), (x1 + s, y2 - s), (x1, y2 - r)),
    ):
        out += arc_points(start, mid, end)
    return out


def _kept_points(extra, points):
    """(the kept (pts ...) with its arcs where it still is these points, or None, the rest of `extra`)."""
    rest, kept = [], None
    for text in extra:
        if text.startswith("(pts "):
            if kept is None and ring_points(sexpr.parse(text))[0] == points:
                kept = text
        else:
            rest.append(text)
    return kept, rest


def graphic_node(wr, one, prefix="gr_", primitive=False):
    """The node of a Graphic; [] for one that has nothing to draw."""
    if one.kind == "other":
        return _other_node(wr, one)
    if one.kind == "image":
        return _image_node(wr, one)
    word, points, extra = _WORDS.get(one.kind), list(one.points), one.extra
    if word is None:
        raise BoardFileError(tr("a drawing of the kind {kind} cannot be written", kind=_short(one.kind)))
    if one.kind == "polyline" and not primitive:
        out = []
        for start, end in zip(points, points[1:]):
            piece = one.copy()
            piece.kind, piece.points, piece.uid = "line", [start, end], one.uid if not out else ""
            out.append(graphic_node(wr, piece, prefix))
        wr.note(tr("A drawing of several lines was written as single lines."))
        return ["*many*"] + out
    if one.kind == "text" and one.hidden and prefix == "gr_":
        wr.note(tr("KiCad has no hidden texts on a board (outside of its parts): they are left out of the file."))
        return []
    fill = one.fill
    if one.kind == "rect" and one.radius and wr.version < 20250501:
        wr.note(tr("KiCad 9 has no rectangle with round corners: it was written as an outline of the same shape."))
        word, points = "poly", _rounded(points, one.radius)
    if fill not in _UNFILL and wr.version < 20250501:
        wr.note(tr("KiCad 9 has no hatched drawings: they were written without a filling."))
        fill = ""
    node = [prefix + word]
    text = one.kind in ("text", "textbox")
    if text:
        if one.kind == "text" and prefix == "fp_":
            node.append("user")
        node.append(Quoted(one.text))
    if one.locked and text:
        node.append(["locked", "yes"])
    turned = 0
    if one.kind == "text":
        turned = tidy(one.angle + (wr.frame.angle if wr.frame is not None else 0))
        node.append(_at("at", points[0]) + [number_text(turned)])
        if prefix == "fp_" and not one.upright:
            node.append(["unlocked", "yes"])
    elif one.kind == "textbox":
        if len(points) == 2:
            node += [_at("start", points[0]), _at("end", points[1])]
        else:
            node.append(points_text(points, 3))
        if one.margins:
            node.append(["margins"] + [mm_text(x) for x in one.margins])
        if one.angle:
            node.append(["angle", number_text(one.angle)])
    elif word in ("line", "rect"):
        node += [_at("start", points[0]), _at("end", points[1])]
    elif word == "circle":
        node += [_at("center", points[0]), _at("end", points[1])]
    elif word == "arc":
        node += [_at("start", points[0]), _at("mid", points[1]), _at("end", points[2])]
    else:
        kept, extra = _kept_points(extra, points)
        node.append(kept or points_text(points, 3 if prefix == "fp_" else 2))
    if one.kind == "rect" and one.radius and word == "rect":
        node.append(["radius", mm_text(one.radius)])
    filled = [["fill", _UNFILL.get(fill, fill)]] if word in ("rect", "circle", "poly") else []
    if primitive:
        node.append(["width", mm_text(one.width)])
        return put(wr, node + (filled if fill or word == "poly" else []), extra)
    if one.kind == "textbox":
        node += _layer_uid(wr, one)
        node += [style_node(wr, one.style), ["border", "yes" if one.border else "no"], _stroke(one)]
        if wr.version >= 20250501:
            node.append(["knockout", "yes" if one.knockout else "no"])
        elif one.knockout:
            wr.note(tr("KiCad 9 has no text boxes with cut-out letters: they were written as plain text boxes."))
        node += _shape_node(wr, one, one.text, turned)
        return put(wr, node, extra)
    if one.kind == "text":
        node += _layer_uid(wr, one)
        if one.hidden:
            node.insert(-1 if node[-1][0] == "uuid" else len(node), ["hide", "yes"])
        node.append(style_node(wr, one.style))
        node += _shape_node(wr, one, one.text, turned)
        return put(wr, node, extra)
    node.append(_stroke(one))
    node += filled
    if one.locked:
        node.append(["locked", "yes"])  # (not earlier: KiCad wants the points first)
    node += _layer_uid(wr, one)
    if one.net:
        node.insert(-1 if node[-1][0] == "uuid" else len(node), wr.net(one.net))
    return put(wr, node, extra)


def _stroke(one):
    node = ["stroke", ["width", mm_text(one.width)], ["type", one.line or "default"]]
    if one.color:
        node.append(_color_node(one.color))
    return node


def _layer_uid(wr, one):
    if one.mask:
        out = [["layers", Quoted(one.layer), Quoted(one.layer[0] + ".Mask")]]
    else:
        out = [["layer", Quoted(one.layer)] + (["knockout"] if one.knockout and one.kind == "text" else [])]
    if any(text.startswith("(layers ") for text in one.extra):
        out = []
    if one.uid or wr.inside:
        out.append(wr.uid(one.uid))
    return out


def _other_node(wr, one):
    out = ["*many*"]
    for text in one.extra:
        if not wr.knows(text):
            continue
        if wr.frame is not None or (one.uid and one.uid not in text):
            node = sexpr.parse(text)
            if wr.frame is not None:
                node = moved(node, wr.frame.board, wr.frame.angle)
            uid = sexpr.child(node, "uuid")
            if uid is not None and one.uid:
                uid[1] = Quoted(one.uid)
            text = sexpr.one_line(node)
        out.append(text)
    return out


def _image_node(wr, one):
    node = ["image", _at("at", one.points[0]), ["layer", Quoted(one.layer)]]
    if one.scale != 1:
        node.append(["scale", number_text(one.scale)])
    if one.locked:
        node.append(["locked", "yes"])
    node.append(["data"] + [Quoted(one.text[n : n + 76]) for n in range(0, len(one.text), 76)])
    node.append(wr.uid(one.uid))
    return put(wr, node, one.extra)


def add(nodes, node):
    """Appends a node, or the several ones it stands for."""
    if node and node[0] == "*many*":
        nodes += node[1:]
    elif node:
        nodes.append(node)


# ------------------------------------------------------------------------------------------------- writing: pads
_KIND_WORDS = {v: k for k, v in PAD_KINDS.items()}


def _margin_nodes(owner, wr):
    out = []
    if owner.mask_margin >= 0 or "mask" in owner.margins:
        value = owner.margins["mask"] if owner.mask_margin < 0 else owner.mask_margin
        out.append(["solder_mask_margin", mm_text(value)])
    if owner.paste_margin >= 0 or "paste" in owner.margins:
        value = owner.margins["paste"] if owner.paste_margin < 0 else owner.paste_margin
        out.append(["solder_paste_margin", mm_text(value)])
    if owner.paste_ratio or "paste_ratio" in owner.margins:
        out.append(["solder_paste_margin_ratio", number_text(owner.paste_ratio)])
    if owner.clearance >= 0:
        out.append(["clearance", mm_text(owner.clearance)])
    if owner.zone_connect >= 0:
        out.append(["zone_connect", str(owner.zone_connect)])
    return out


def _corner_nodes(pad):
    out = []
    if pad.shape == "roundrect":
        out.append(["roundrect_rratio", number_text(pad.corner)])
        if pad.chamfer or pad.chamfers:
            out.append(["chamfer_ratio", number_text(pad.chamfer)])
            out.append(["chamfer"] + pad.chamfers)
    elif pad.corner != 0.25:
        out.append(["roundrect_rratio", number_text(pad.corner)])
    return out


def _custom_nodes(wr, pad):
    out = []
    if pad.shape == "custom":
        shape = getattr(pad, "zone_shape", "") or "outline"
        options = ["options"] + ([["clearance", shape]] if isinstance(pad, model.Pad) else []) + [["anchor", pad.anchor]]
        out.append(options)
        out.append(["primitives"] + [graphic_node(wr, x, primitive=True) for x in pad.primitives])
    return out


def pad_node(wr, pad):
    frame = wr.frame
    turned = tidy(pad.angle + (frame.angle if frame is not None else 0))
    at = ["at", mm_text(pad.x), mm_text(pad.y)] + ([number_text(turned)] if turned else [])
    if pad.kind not in _KIND_WORDS or pad.shape not in model.PAD_SHAPES:
        raise BoardFileError(tr("a pad {kind}, {shape} cannot be written", kind=_short(pad.kind), shape=_short(pad.shape)))
    node = ["pad", Quoted(pad.number), _KIND_WORDS[pad.kind], pad.shape]
    if pad.locked:
        node.append(["locked", "yes"])
    node += [at, ["size", mm_text(pad.width), mm_text(pad.height)]]
    if pad.delta_x or pad.delta_y:
        node.append(["rect_delta", mm_text(pad.delta_y), mm_text(pad.delta_x)])
    if pad.drill or pad.offset_x or pad.offset_y:
        drill = ["drill"]
        if pad.drill_height and pad.drill_height != pad.drill:
            drill += ["oval", mm_text(pad.drill), mm_text(pad.drill_height)]
        elif pad.drill:
            drill.append(mm_text(pad.drill))
        if pad.offset_x or pad.offset_y:
            drill.append(["offset", mm_text(pad.offset_x), mm_text(pad.offset_y)])
        node.append(drill)
    if pad.purpose:
        node.append(["property", "pad_prop_" + pad.purpose])
    node.append(["layers"] + [Quoted(x) for x in pad.layers])
    if pad.kind == "thru":
        node.append(["remove_unused_layers", "yes" if pad.unused_layers else "no"])
        if pad.unused_layers:
            node.append(["keep_end_layers", "yes" if pad.unused_layers == "keep_ends" else "no"])
    node += _corner_nodes(pad)
    if pad.net and wr.inside:
        node.append(wr.net(pad.net, pad=True))
    if pad.pin_name:
        node.append(["pinfunction", Quoted(pad.pin_name)])
    if pad.pin_kind:
        node.append(["pintype", Quoted(pad.pin_kind)])
    node += _margin_nodes(pad, wr)
    if pad.thermal_width:
        node.append(["thermal_bridge_width", mm_text(pad.thermal_width)])
    if pad.thermal_angle >= 0:
        node.append(["thermal_bridge_angle", number_text(pad.thermal_angle)])
    if pad.thermal_gap:
        node.append(["thermal_gap", mm_text(pad.thermal_gap)])
    node += _custom_nodes(wr, pad)
    if pad.stack_mode:
        node.append(_stack_node(wr, pad))
    if pad.uid or wr.inside:
        node.append(wr.uid(pad.uid))
    return put(wr, node, pad.extra)


def _stack_node(wr, owner):
    node = ["padstack", ["mode", owner.stack_mode]]
    via = isinstance(owner, model.Via)
    for one in owner.stack:
        layer = ["layer", Quoted(one.layer)]
        if via:
            layer.append(["size", mm_text(one.width)])
        else:
            layer += [["shape", one.shape], ["size", mm_text(one.width), mm_text(one.height)]]
            if one.offset_x or one.offset_y:
                layer.append(_at("offset", (one.offset_x, one.offset_y)))
            if one.delta_x or one.delta_y:
                layer.append(["rect_delta", mm_text(one.delta_y), mm_text(one.delta_x)])
            layer += _corner_nodes(one) + _custom_nodes(wr, one)
        node.append(put(wr, layer, one.extra))
    return node


# ------------------------------------------------------------------------------------------------- writing: zones
_CONNECT_WORDS = {v: k for k, v in CONNECTS.items()}
_ISLAND_WORDS = {v: k for k, v in ISLANDS.items()}


def zone_node(wr, zone):
    frame = wr.frame
    board = frame.board if frame is not None else None
    node = ["zone"]
    if not wr.named:
        node += [wr.net(zone.net), ["net_name", Quoted(zone.net)]]
    elif zone.net:
        node.append(wr.net(zone.net))
    if zone.locked:
        node.append(["locked", "yes"])
    single = len(zone.layers) == 1 and zone.layers[0][0] != "*" and "&" not in zone.layers[0]
    node.append((["layer"] if single else ["layers"]) + [Quoted(x) for x in zone.layers])
    node.append(wr.uid(zone.uid))
    if zone.name:
        node.append(["name", Quoted(zone.name)])
    edge = zone.hatch_edge or ["edge", 500_000]
    node.append(["hatch", edge[0], mm_text(edge[1])])
    if zone.priority:
        node.append(["priority", str(zone.priority)])
    connect = [_CONNECT_WORDS[zone.connect]] if zone.connect != "thermal" else []
    node.append(["connect_pads"] + connect + [["clearance", mm_text(zone.clearance)]])
    node.append(["min_thickness", mm_text(zone.min_width)])
    if wr.version < 20250210:
        node.append(["filled_areas_thickness", "no"])
    if zone.keepout is not None:
        allowed = [
            [word, "not_allowed" if zone.keepout.get(name) else "allowed"] for word, name in KEEPOUTS.items()
        ]
        node.append(["keepout"] + allowed)
    fill = ["fill"] + (["yes"] if zone.fresh else [])
    if zone.fill == "hatch":
        fill.append(["mode", "hatch"])
    fill += [["thermal_gap", mm_text(zone.thermal_gap)], ["thermal_bridge_width", mm_text(zone.thermal_width)]]
    if zone.corners:
        fill += [["smoothing", zone.corners], ["radius", mm_text(zone.corner_radius)]]
    if zone.islands != "remove" or wr.version >= 20250210:
        fill.append(["island_removal_mode", _ISLAND_WORDS[zone.islands]])
    if zone.islands == "below" or zone.island_area:
        fill.append(["island_area_min", number_text(zone.island_area)])
    for word, value in zone.hatch.items():
        shown = mm_text(value) if word in HATCH_LENGTHS else value if isinstance(value, str) else number_text(value)
        fill.append(["hatch_" + word, shown])
    node.append(fill)
    kept = [x for x in zone.extra if x.startswith("(polygon ")]
    for rings in zone.outline:
        for ring in rings:
            made = None
            for text in kept:
                found = sexpr.parse(text)
                if ring_points(sexpr.child(found, "pts"))[0] == ring:
                    made = sexpr.one_line(moved(found, board)) if board else text
            if made is None:
                made = ["polygon", points_text([board(*p) for p in ring] if board else ring, 3)]
            node.append(made)
    if zone.fresh:
        for layer, polygons in zone.filled.items():
            marks = zone.island_marks.get(layer, ())
            for index, rings in enumerate(polygons):
                ring = rings[0] if len(rings) == 1 else _one_ring(rings)
                piece = ["filled_polygon", ["layer", Quoted(layer)]]
                if index in marks:
                    piece.append(["island", "yes"] if wr.version >= 20250501 else ["island"])  # (KiCad 9 refuses the "yes")
                piece.append(points_text([board(*p) for p in ring] if board else ring, 3))
                node.append(piece)
    rest = [x for x in zone.extra if not x.startswith("(polygon ")]
    return put(wr, node, rest)


def _one_ring(rings):
    """An area with holes as one ring, the holes joined to the edge by cuts of no width, as KiCad's files want it."""
    if len(rings) == 1:
        return list(rings[0])
    # each hole is reached from its leftmost point straight to the left, the leftmost holes first: what is met there is
    # the edge or a hole that is joined already
    holes = sorted((list(hole) for hole in rings[1:] if len(hole) > 2), key=min)
    for turn, hole in enumerate(holes):
        first = hole.index(min(hole))
        holes[turn] = hole[first:] + hole[:first]
    every = [list(rings[0])] + holes
    ys = [y for _x, y in every[0]]
    step = max((max(ys) - min(ys)) // (len(holes) + 16), 1)
    bands = {}  # {number of a strip: [edges that reach into it]}

    def enter(ring_number):
        ring = every[ring_number]
        for index, (x1, y1) in enumerate(ring):
            x2, y2 = ring[index + 1 - len(ring)]
            edge = (x1, y1, x2, y2, ring_number, index)
            for band in range(min(y1, y2) // step, max(y1, y2) // step + 1):
                bands.setdefault(band, []).append(edge)

    enter(0)
    joins = {}  # {(ring, edge): [(how far along, the place, the hole that hangs there)]}
    for turn, hole in enumerate(holes, 1):
        hx, hy = hole[0]
        best = None
        for x1, y1, x2, y2, ring_number, index in bands.get(hy // step, ()):
            if y1 == y2:
                if y1 != hy or min(x1, x2) > hx:
                    continue
                x = min(max(x1, x2), hx)
            elif min(y1, y2) <= hy <= max(y1, y2):
                x = x1 + (x2 - x1) * (hy - y1) / (y2 - y1)
            else:
                continue
            if x <= hx and (best is None or x > best[0]):
                best = (x, ring_number, index, abs(hy - y1) + abs(x - x1))
        if best is None:
            raise BoardFileError(tr("a filled area has a hole outside of its edge"))
        joins.setdefault(best[1:3], []).append((best[3], (int(round(best[0])), hy), turn))
        enter(turn)
    out = []
    waiting = [("ring", 0)]
    while waiting:
        kind, what = waiting.pop()
        if kind == "point":
            if not out or out[-1] != what:
                out.append(what)
            continue
        ring, todo = every[what], []
        for index, point in enumerate(ring):
            todo.append(("point", point))
            for _far, cut, hole_number in sorted(joins.get((what, index), ())):
                todo += [("point", cut), ("ring", hole_number), ("point", every[hole_number][0]), ("point", cut)]
        waiting += reversed(todo)
    if len(out) > 1 and out[0] == out[-1]:
        out.pop()
    return out


# ------------------------------------------------------------------------------------------------- writing: footprints
def group_node(wr, one):
    node = ["group", Quoted(one.name), wr.uid(one.uid)]
    if one.locked:
        node.append(["locked", "yes"])
    node.append(["members"] + [Quoted(x) for x in one.members])
    return put(wr, node, one.extra)


def model_node(wr, one):
    node = ["model", Quoted(one.path)]
    if one.hidden:
        node.append(["hide", "yes"])
    if one.opacity != 1:
        node.append(["opacity", number_text(one.opacity)])
    for key in ("offset", "scale", "rotate"):
        node.append([key, ["xyz"] + [number_text(x) for x in getattr(one, key)]])
    return put(wr, node, one.extra)


def footprint_node(wr, one, on_board):
    node = ["footprint", Quoted(one.id if on_board else one.name)]
    wr.frame = Frame(one.x, one.y, one.angle) if on_board else None
    wr.inside, wr.seed, wr.count = on_board, one.uid if on_board else one.name, 0
    back = on_board and one.side == "back"
    if not on_board:
        node.append(["version", str(wr.version)])
        node.append(["generator", Quoted("fission180")])
        node.append(["generator_version", Quoted(_generator_version(one.source, wr.version))])
    elif one.locked:
        node.append(["locked", "yes"])
    node.append(["layer", Quoted("B.Cu" if back else "F.Cu")])
    if on_board:
        node.append(wr.uid(one.uid))
        turned = tidy(one.angle)
        node.append(["at", mm_text(one.x), mm_text(one.y)] + ([number_text(turned)] if turned else []))
    if one.description:
        node.append(["descr", Quoted(one.description)])
    if one.tags:
        node.append(["tags", Quoted(one.tags)])
    names = [x.name for x in one.fields]
    for name in ("Reference", "Value"):
        if name not in names:
            node.append(field_node(wr, model.Field(name=name, value="REF**" if name == "Reference" else one.name), back))
    node += [field_node(wr, x, back) for x in one.fields]
    if on_board:
        if one.path:
            node.append(["path", Quoted(one.path)])
        if one.sheet_name:
            node.append(["sheetname", Quoted(one.sheet_name)])
        if one.sheet_file:
            node.append(["sheetfile", Quoted(one.sheet_file)])
    node += _margin_nodes(one, wr)
    words = [one.kind] if one.kind else []
    words += [word for word, (field, value) in ATTRIBUTES.items() if getattr(one, field) == value]
    if on_board and not one.fitted:
        words.append("dnp")
    if words:
        node.append(["attr"] + words)
    if one.private_layers:
        node.append(["private_layers"] + [Quoted(x) for x in one.private_layers])
    if one.net_ties:
        node.append(["net_tie_pad_groups"] + [Quoted(x) for x in one.net_ties])
    for graphic in one.graphics:
        add(node, graphic_node(wr, graphic, "fp_"))
    node += [pad_node(wr, pad) for pad in one.pads]
    node += [zone_node(wr, zone) for zone in one.zones]
    node += [group_node(wr, group) for group in one.groups]
    node = put(wr, node, one.extra)
    node += [model_node(wr, x) for x in one.models]
    wr.frame = None
    return node


def _generator_version(source, version):
    return source.get("generator_version") or ("10.0" if version > 20250501 else GENERATOR_VERSION)


# ------------------------------------------------------------------------------------------------- the file
def _version(node):
    found = sexpr.value(node, "version")
    if found is None:
        return 0
    value = int(number(found))
    return value


def load(text):
    """(Footprint, [sentences for the person]) of a .kicad_mod file's text."""
    if not isinstance(text, str) or not text.strip():
        raise BoardFileError(tr("The footprint file is empty."))
    node = sexpr.parse(text)
    if sexpr.name(node) not in ("footprint", "module"):
        raise BoardFileError(tr("This is no footprint file of KiCad: it begins with ({word}", word=sexpr.name(node)))
    # (a footprint file without a version is from KiCad 5 or before)
    rd = Reading(_version(node), text)
    try:
        return read_footprint(rd, node, on_board=False), rd.notes
    except (IndexError, TypeError, AttributeError, KeyError) as error:
        raise BoardFileError(tr("The footprint file is damaged: a piece of it is not whole.")) from error


def read(text):
    return load(text)[0]


def save(footprint):
    """(the text of a .kicad_mod file, [sentences for the person])."""
    version = max(VERSION, int(footprint.source.get("version", 0) or 0))
    wr = Writing(version, named=True)
    if isinstance(footprint, model.BoardFootprint):
        wr.note(tr("Only what belongs to the package was written, not its place on the board."))
    node = footprint_node(wr, footprint, on_board=False)
    return sexpr.write(node) + "\n", wr.notes


def write(footprint):
    return save(footprint)[0]
