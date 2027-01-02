# SPDX-License-Identifier: LGPL-2.1-or-later
"""What KiCad's schematic and symbol files have in common: texts' looks, lines' looks, colours, drawings.

Every reader here goes through a node's children one by one; what it does not know goes, as text, to the `extra` of the
object, and the writer puts it back. Which KiCad's notation is written: Notation."""

import contextlib
import math
import re

from .. import model
from ..units import angle as tidy
from ..units import mm_text
from . import sexpr
from .sexpr import Quoted, word
from ...i18n import tjoin, tr

KICAD_9 = 20250114  # the version a schematic is written in, unless it came from a newer one
KICAD_9_LIBRARY = 20241209
KICAD_10 = 20260306
PRIVATE = "(private)"  # in `extra`: KiCad's bare word "private" (shown in the symbol editor only)


class KiCadFileError(sexpr.SexprError):
    """A file that cannot be read; the message is for the person."""


@contextlib.contextmanager
def reading(node, what=""):
    """Whatever goes wrong while `node` is read becomes a KiCadFileError that shows the place."""
    try:
        yield
    except KiCadFileError:
        raise
    except (ValueError, IndexError, KeyError, TypeError, OverflowError, AttributeError, RecursionError) as problem:
        try:
            shown = sexpr.one_line(node)
        except (RecursionError, TypeError):
            shown = str(sexpr.name(node))
        shown = shown if len(shown) <= 120 else shown[:120] + "..."
        if what:
            raise KiCadFileError(tr("cannot read this in {place}: {found} ({problem})", place=what, found=shown, problem=str(problem))) from problem
        raise KiCadFileError(tr("cannot read this: {found} ({problem})", found=shown, problem=str(problem))) from problem


class Notation:
    """Which KiCad a file is written for. `newer`: what turned up in it that KiCad 9 has no words for (KiCad 9 does not
    open a file with a word it does not know, so such a file is written for KiCad 10)."""

    def __init__(self, version):
        self.version = version
        self.ten = version > KICAD_9
        self.newer = []

    def needs_10(self, what):
        if not self.ten and what not in self.newer:
            self.newer.append(what)

    def text(self, tree):
        """The file's text; for KiCad 9 words it does not know are noticed."""
        text = sexpr.write(tree) + "\n"
        if not self.ten:
            unknown = set(_FIRST_WORD.findall(text)) - KNOWN_TO_9
            for tag in sorted(unknown & set(_NEWER)):  # (what KiCad 10 does not know either stays as it was found)
                self.needs_10(_NEWER[tag])
        return text


_FIRST_WORD = re.compile(r"^\t*\(([^\s()]+)", re.M)
KNOWN_TO_9 = frozenset(  # no-tr: begin
    "alternate angles arc at bezier bold border bottom_right bus bus_alias bus_entry cells center checksum circle col_widths color"
    " cols column_count column_widths columns comment company convert data date default_instance descr diameter dnp"
    " do_not_autoplace effects embedded_files embedded_fonts end exclude_from_sim extends external face fields_autoplaced"
    " file fill font footprint generator generator_version global_label header hide hierarchical_label href id image in_bom"
    " instances italic iref junction justify kicad_sch kicad_symbol_lib label length lib_id lib_name lib_symbols line_spacing"
    " margins members mid mirror name netclass_flag no_connect number offset on_board page paper path pin pin_names pin_numbers"
    " polyline power project property pts radius rectangle reference rev row_heights rows rule_area scale separators shape"
    " sheet sheet_instances show_name size span start stroke symbol symbol_instances table table_cell text text_box thickness"
    " title title_block type unit unit_name uuid value version width wire xy".split()
)  # no-tr: end
_NEWER = {
    "group": tr("groups", about="drawings that belong together"), "variant": tr("variants of the design"), "body_styles": tr("body styles with names of their own"),
    "duplicate_pin_numbers_are_jumpers": tr("pins of one number that are joined inside the part"),
    "jumper_pin_groups": tr("pins that are joined inside the part"),
}  # fmt: skip


def without_newer(node):
    """The tree without what KiCad 9 does not know."""
    return [without_newer(one) if isinstance(one, list) else one for one in node
            if not isinstance(one, list) or sexpr.name(one) in KNOWN_TO_9]  # fmt: skip


def written(build, version, name, notes):
    """The text of the file `name` whose tree is build(notation). `version`: the wish; 0 or older than KiCad 9: 9's
    own, or 10's when something in it needs that. A wish for KiCad 9 is kept, and `notes` says what that costs."""
    wish = version == KICAD_9
    how = Notation(max(version, KICAD_9))
    tree = build(how)
    text = how.text(tree)
    if not how.newer:
        return text
    things = tjoin(", ", how.newer)
    if wish:
        notes.append(tr("{file}: KiCad 9 does not know {things}. That is left out or changed.", file=name, things=things))
        return sexpr.write(without_newer(tree)) + "\n"
    notes.append(tr("{file} is written for KiCad 10: KiCad 9 does not know {things}.", file=name, things=things))
    how = Notation(KICAD_10)
    return how.text(build(how))


def on(node):
    """(hide) and (hide yes) are yes, (hide no) is no."""
    return len(node) < 2 or node[1] in ("yes", "true")


def keep(extra, *nodes):
    """Nodes that are not understood: into `extra`, as text."""
    extra.extend(sexpr.one_line(one) if isinstance(one, list) else "(%s)" % sexpr.atom(one) for one in nodes)


def kept(extra, without=()):
    """The nodes of `extra`, ready to be written, but for the names in `without`."""
    found = [sexpr.parse(text) for text in extra]
    return [one for one in found if one and one[0] not in without]


def kept_one(extra, name):
    """The nodes called `name` in `extra`."""
    start = "(" + name
    return [sexpr.parse(text) for text in extra if text.startswith((start + " ", start + ")"))]


def q(text):
    return Quoted(text)


def yes_no(name, value):
    return [name, "yes" if value else "no"]


def at(x, y, angle=None):
    return ["at", mm_text(x), mm_text(y)] + ([] if angle is None else [number(angle)])


def number(value):
    """A number without a length's meaning: 90, 0.472441."""
    if isinstance(value, float) and value == int(value) and abs(value) < 1e15:
        value = int(value)
    return repr(value) if isinstance(value, float) else str(value)


def place(node):
    """(at x y [angle]) -> (x, y, angle)."""
    return sexpr.nm(node[1]), sexpr.nm(node[2]), tidy(sexpr.num(node[3])) if len(node) > 3 else 0


# ------------------------------------------------------------------------------------------------------ colours
def read_color(node):
    """(color 255 0 0 1) -> "#ff0000ff"; all zeros: "" (the place's own colour)."""
    r, g, b = (min(255, max(0, int(round(sexpr.num(one))))) for one in node[1:4])
    a = min(255, max(0, int(round(sexpr.num(node[4]) * 255)))) if len(node) > 4 else 255
    return "#%02x%02x%02x%02x" % (r, g, b, a) if r or g or b or a else ""


def color(text):
    """ "#ff0000ff" -> (color 255 0 0 1), "" -> (color 0 0 0 0)."""
    text = (text or "").lstrip("#")
    if len(text) not in (6, 8):
        return ["color", "0", "0", "0", "0"]
    a = int(text[6:8], 16) if len(text) == 8 else 255
    share = next(s for s in ("%.*g" % (digits, a / 255) for digits in range(1, 6)) if round(float(s) * 255) == a)
    return ["color"] + [str(int(text[i : i + 2], 16)) for i in (0, 2, 4)] + [share]


# -------------------------------------------------------------------------------------------------- lines, areas
def read_stroke(node, one):
    """(stroke ...) into `one`.width, .line, .color. "default" and nothing are "" ."""
    for part in node[1:]:
        name = sexpr.name(part)
        if name == "width":
            one.width = sexpr.nm(part[1])
        elif name == "type":
            one.line = "" if part[1] == "default" else word(part)
        elif name == "color":
            one.color = read_color(part)
        else:
            keep(one.extra, ["stroke", part])


def stroke(one):
    out = ["stroke", ["width", mm_text(one.width)], ["type", one.line or "default"]]
    if one.color:
        out.append(color(one.color))
    return _with_kept(out, one.extra)


def _with_kept(node, extra):
    for more in kept_one(extra, node[0]):
        node += more[1:]
    return node


_FILLS = {"none": "", "outline": "solid"}
_FILL_WORDS = {"": "none", "solid": "outline"}


def read_fill(node, one):
    for part in node[1:]:
        name = sexpr.name(part)
        if name == "type":
            one.fill = _FILLS.get(part[1], word(part))
        elif name == "color":
            one.fill_color = read_color(part)
        else:
            keep(one.extra, ["fill", part])


def fill(one, how):
    if one.fill not in _FILL_WORDS and one.fill not in ("background", "color"):
        how.needs_10(tr("hatched areas"))
        if not how.ten:
            return ["fill", ["type", "none"]]
    out = ["fill", ["type", _FILL_WORDS.get(one.fill, one.fill)]]
    if one.fill_color:
        out.append(color(one.fill_color))
    return _with_kept(out, one.extra)


# -------------------------------------------------------------------------------------------------------- texts
def read_style(node):
    """(effects ...) -> (TextStyle, hidden)."""
    style, hidden = model.TextStyle(), False
    for part in node[1:]:
        name = sexpr.name(part)
        if name == "font":
            for one in part[1:]:
                _read_font(one, style)
        elif name == "justify":
            for side in part[1:]:
                if side in ("left", "right"):
                    style.justify = str(side)
                elif side in ("top", "bottom"):
                    style.vertical = str(side)
                elif side == "mirror":
                    style.mirror = True
        elif name == "hide":
            hidden = on(part)
        elif part == "hide":
            hidden = True
        else:
            keep(style.extra, part)
    return style, hidden


def _read_font(one, style):
    name = sexpr.name(one)
    if name == "size":
        style.height = sexpr.nm(one[1])
        wide = sexpr.nm(one[2]) if len(one) > 2 else style.height
        style.width = 0 if wide == style.height else wide
    elif name == "thickness":
        style.thickness = sexpr.nm(one[1])
    elif name in ("bold", "italic"):
        setattr(style, name, on(one))
    elif one in ("bold", "italic"):
        setattr(style, one, True)
    elif name == "face":
        style.face = word(one)
    elif name == "line_spacing":
        style.line_spacing = sexpr.num(one[1])
    elif name == "color":
        style.color = read_color(one)
    else:
        keep(style.extra, ["font", one])


def effects(style, hidden=False):
    font = ["font"]
    if style.face:
        font.append(["face", q(style.face)])
    font.append(["size", mm_text(style.height), mm_text(style.width or style.height)])
    if style.line_spacing != 1:
        font.append(["line_spacing", number(style.line_spacing)])
    if style.thickness:
        font.append(["thickness", mm_text(style.thickness)])
    font += [[name, "yes"] for name in ("bold", "italic") if getattr(style, name)]
    if style.color:
        font.append(color(style.color))
    out = ["effects", _with_kept(font, style.extra)]
    words = [style.justify, style.vertical, "mirror" if style.mirror else ""]
    if any(words):
        out.append(["justify"] + [word for word in words if word])
    if hidden:
        out.append(["hide", "yes"])
    return out + kept(style.extra, without=("font",))


def read_field(node):
    """(property "Name" "Value" (at ...) (effects ...)) -> Field."""
    texts = sexpr.values(node)
    one = model.Field()
    if texts and texts[0] == "private" and not isinstance(texts[0], Quoted):
        one.extra.append(PRIVATE)
        texts = texts[1:]
    one.name, one.value = str(texts[0]), str(texts[1]) if len(texts) > 1 else ""
    for part in sexpr.children(node):
        name = part[0]
        if name == "at":
            one.x, one.y, one.angle = place(part)
        elif name == "effects":
            one.style, hidden = read_style(part)
            one.hidden = one.hidden or hidden
        elif name == "hide":
            one.hidden = on(part)
        elif name == "show_name":
            one.show_name = on(part)
        elif name == "id" or name == "do_not_autoplace" and not on(part):
            pass  # KiCad 6's numbers of the fields; KiCad 10's default
        else:
            keep(one.extra, part)
    return one


def field(one, how):
    out = ["property"] + (["private"] if PRIVATE in one.extra else [])
    out += [q(one.name), q(one.value), at(one.x, one.y, one.angle)]
    if how.ten:
        out.append(yes_no("show_name", one.show_name))
        if not kept_one(one.extra, "do_not_autoplace"):
            out.append(["do_not_autoplace", "no"])
        if one.hidden:
            out.append(["hide", "yes"])
    elif one.show_name:
        out.append(["show_name", "yes"])
    return out + kept(one.extra, without=("private",)) + [effects(one.style, one.hidden and not how.ten)]


# ----------------------------------------------------------------------------------------------------- drawings
SHAPES = ("polyline", "rectangle", "circle", "arc", "bezier", "text", "text_box", "image", "rule_area", "table")
_KINDS = {"rectangle": "rect", "bezier": "curve", "text_box": "textbox", "table_cell": "textbox", "table": "other"}


def read_graphic(node, unit=0, body=0, symbol=False):
    """A drawing of a schematic or (symbol=True) of a library symbol."""
    tag = node[0]
    one = model.Graphic(kind=_KINDS.get(tag, tag), unit=unit, body=body)
    if tag == "table":
        one.uid = str(sexpr.value(node, "uuid", ""))
        keep(one.extra, node)
        return one
    if tag in ("text", "text_box", "table_cell"):
        one.style = model.TextStyle()
    if tag == "rule_area":
        return _read_area(node, one)
    where = {}
    for part in node[1:]:
        name = sexpr.name(part)
        if not name:
            if part == "private" and not isinstance(part, Quoted):
                one.extra.append(PRIVATE)
            elif tag in ("text", "text_box", "table_cell"):
                one.text = str(part)
            else:
                keep(one.extra, part)
        elif name == "pts":
            one.points = [sexpr.point(p) for p in sexpr.children(part, "xy")]
            rest = [p for p in part[1:] if sexpr.name(p) != "xy"]
            if rest:
                keep(one.extra, ["pts"] + rest)
        elif name in ("start", "mid", "end", "center", "size"):
            where[name] = sexpr.point(part)
        elif name == "at":
            where["at"] = sexpr.point(part)
            turn = sexpr.num(part[3]) if len(part) > 3 else 0
            one.angle = tidy(turn / 10 if symbol and tag == "text" else turn)  # (tenths of a degree, there alone)
        elif name == "radius" and tag == "rectangle":
            one.radius = sexpr.nm(part[1])
        elif name == "radius":
            where["radius"] = part
        elif name == "stroke":
            read_stroke(part, one)
        elif name == "fill":
            read_fill(part, one)
        elif name == "effects":
            one.style, one.hidden = read_style(part)
        elif name == "uuid":
            one.uid = word(part)
        elif name == "exclude_from_sim" and not on(part):
            pass
        elif name == "margins" and tag in ("text_box", "table_cell") and len(part) == 5:
            one.margins = [sexpr.nm(value) for value in part[1:]]
        elif name == "scale" and tag == "image":
            one.scale = sexpr.num(part[1])
        elif name == "data" and tag == "image":
            one.text = "".join("".join(part[1:]).split())
        else:
            keep(one.extra, part)
    _set_points(one, tag, where)
    return one


def _set_points(one, tag, where):
    if tag == "rectangle":
        one.points = [where["start"], where["end"]]
    elif tag == "circle":
        x, y = where["center"]
        one.points = [(x, y), (x + sexpr.nm(where["radius"][1]), y)]
    elif tag == "arc":
        one.points = [where["start"], where["mid"] if "mid" in where else _old_middle(where), where["end"]]
    elif tag in ("text", "image"):
        one.points = [where["at"]]
    elif tag in ("text_box", "table_cell"):
        x, y = where["at"] if "at" in where else where["start"]
        end = (x + where["size"][0], y + where["size"][1]) if "size" in where else where["end"]
        one.points = [(x, y), end]


def table_cells(one):
    """The cells of a table (a Graphic of the kind "other") as text boxes, to be drawn; [] when it is none."""
    found = []
    for node in kept_one(one.extra, "table"):
        for cell in sexpr.children(sexpr.child(node, "cells") or [""], "table_cell"):
            span = sexpr.child(cell, "span")
            if span is None or [str(value) for value in span[1:]] != ["0", "0"]:  # (0 0: covered by another cell)
                try:
                    found.append(read_graphic(cell))
                except (ValueError, IndexError, KeyError, TypeError):
                    pass  # (a damaged cell is not drawn; it stays in the file)
    return found


def _old_middle(where):
    """An arc of KiCad 5 / 6 that says its centre, radius and angles instead of a point on it."""
    radius = where["radius"]
    x, y = sexpr.point(sexpr.child(radius, "at"))
    first, last = (sexpr.num(one) for one in sexpr.child(radius, "angles")[1:3])
    rough = math.radians(first + ((last - first + 180) % 360 - 180) / 2)  # (tenths of a degree: only good for the side)
    turns = [math.atan2(where[end][1] - y, where[end][0] - x) for end in ("start", "end")]
    middle = sum(turns) / 2
    if math.cos(middle - rough) < 0:
        middle += math.pi
    size = sexpr.nm(sexpr.value(radius, "length"))
    return x + round(size * math.cos(middle)), y + round(size * math.sin(middle))


def _read_area(node, one):
    for part in node[1:]:
        if sexpr.name(part) == "polyline":
            line = read_graphic(part)
            one.points, one.uid, one.extra = line.points, line.uid, one.extra + line.extra
            for name in ("width", "line", "color", "fill", "fill_color"):
                setattr(one, name, getattr(line, name))
        else:
            keep(one.extra, ["rule_area", part])
    return one


def graphic(one, how, symbol=False):
    """The node of a drawing."""
    private = ["private"] if PRIVATE in one.extra else []
    rest = kept(one.extra, without=("private", "stroke", "fill", "pts", "rule_area"))
    uid = [] if symbol else [["uuid", q(one.uid or model.new_uid())]]
    points = one.points
    if one.kind == "other":
        node = kept(one.extra)[0]
        return [["uuid", q(one.uid)] if sexpr.name(part) == "uuid" and one.uid else part for part in node]
    if one.kind == "rule_area":
        line = ["polyline", _pts(points, one.extra), stroke(one), fill(one, how)] + uid + rest
        head = ["rule_area"]
        for more in kept_one(one.extra, "rule_area"):
            head += more[1:]
        return head + [line]
    if one.kind in ("line", "polyline", "poly"):
        ring = points + points[:1] if one.kind == "poly" and points[0] != points[-1] else points
        return ["polyline"] + private + [_pts(ring, one.extra), stroke(one), fill(one, how)] + uid + rest
    if one.kind == "curve":
        return ["bezier"] + private + [_pts(points, one.extra), stroke(one), fill(one, how)] + uid + rest
    if one.kind == "rect":
        out = ["rectangle"] + private + [_xy("start", points[0]), _xy("end", points[1])]
        if one.radius:
            how.needs_10(tr("rectangles with rounded corners"))
        out += [["radius", mm_text(one.radius)]] if one.radius and how.ten else []
        return out + [stroke(one), fill(one, how)] + uid + rest
    if one.kind == "circle":
        (x, y), (px, py) = points
        size = round(math.hypot(px - x, py - y))
        out = ["circle"] + private + [_xy("center", points[0]), ["radius", mm_text(size)]]
        return out + [stroke(one), fill(one, how)] + uid + rest
    if one.kind == "arc":
        out = ["arc"] + private + [_xy(name, p) for name, p in zip(("start", "mid", "end"), points, strict=True)]
        return out + [stroke(one), fill(one, how)] + uid + rest
    if one.kind == "image":
        scale = [["scale", number(one.scale)]] if one.scale != 1 else []
        lines = [q(one.text[i : i + 76]) for i in range(0, len(one.text), 76)]
        return ["image", _xy("at", points[0])] + scale + uid + rest + [["data"] + lines]
    style = one.style or model.TextStyle()
    simulated = [] if symbol or kept_one(one.extra, "exclude_from_sim") else [["exclude_from_sim", "no"]]
    if one.kind == "text":
        turn = one.angle * 10 if symbol else one.angle
        out = ["text"] + private + [q(one.text)] + simulated + [at(*points[0], round(turn) if symbol else turn)]
        return out + [effects(style, one.hidden)] + uid + rest
    if one.kind == "textbox":
        (x, y), (ex, ey) = points
        out = ["text_box"] + private + [q(one.text)] + simulated + [at(x, y, one.angle), _xy("size", (ex - x, ey - y))]
        margins = [["margins"] + [mm_text(value) for value in one.margins]] if one.margins else []
        return out + margins + [stroke(one), fill(one, how), effects(style, one.hidden)] + uid + rest
    raise ValueError(tr("a drawing of the kind {kind} has no place in a schematic", kind="%r" % (one.kind),))


def _xy(name, point):
    return [name, mm_text(point[0]), mm_text(point[1])]


def _pts(points, extra):
    return _with_kept(["pts"] + [_xy("xy", p) for p in points], extra)


# ---------------------------------------------------------------------------------------------------- title block
def read_title(node):
    title = model.TitleBlock()
    names = {"title": "title", "date": "date", "rev": "revision", "company": "company"}
    for part in node[1:]:
        name = sexpr.name(part)
        if name in names:
            setattr(title, names[name], word(part) if len(part) > 1 else "")
        elif name == "comment":
            title.comments[word(part)] = word(part, 2)
        else:
            keep(title.extra, part)
    return title


def title_block(title):
    """The node, or None for an empty one."""
    out = ["title_block"]
    for name, value in (("title", title.title), ("date", title.date), ("rev", title.revision), ("company", title.company)):
        if value:
            out.append([name, q(value)])
    out += [["comment", key, q(value)] for key, value in sorted(title.comments.items()) if value]
    out += kept(title.extra)
    return out if len(out) > 1 else None


def read_paper(node):
    """(paper "A4" portrait) -> "A4 portrait"; (paper "User" 200 100) -> "User 200 100"."""
    return " ".join(str(one) for one in node[1:])


def paper(text):
    words = (text or "A4").split()
    return ["paper", q(words[0])] + words[1:]
