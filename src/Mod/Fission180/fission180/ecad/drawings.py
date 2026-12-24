# SPDX-License-Identifier: LGPL-2.1-or-later
"""The drawings that are made of several strokes: text boxes, dimensions, tables, texts cut out of a filled box.

    kept(graphic) -> Drawn           a Graphic of the kind "other": what stands in its `extra` in KiCad's own words
    dimension(text) -> Drawn         `text`: KiCad's "(dimension ...)"; so target(text), table(text)
    box_lines(...)                   how a text is broken to fit into a box
    text_box(...) -> Drawn

A Drawn holds `lines` [(width, [(x, y)...])], `circles` [(width, x, y, radius)] and `texts` [(text, style, x, y, angle)], in
nanometres, y down; `dashed` [(width, [(x, y)...], "dash")] are lines that are not solid. Where things stand was measured on files that KiCad exported."""

import math
from dataclasses import dataclass, field

from . import stroke_font
from .kicad import sexpr
from .model import TextStyle



@dataclass
class Drawn:
    lines: list = field(default_factory=list)
    circles: list = field(default_factory=list)
    texts: list = field(default_factory=list)
    layer: str = ""
    dashed: list = field(default_factory=list)


def _whole(x, y):
    return int(math.floor(x + 0.5)), int(math.floor(y + 0.5))


# ------------------------------------------------------------------------------------------------- text boxes
def box_lines(text, style, room):
    """The text with line ends put in, so that no line is wider than `room` (nm); a word that is wider stands out."""
    out = []
    for line in stroke_font.text_lines(text):
        now = ""
        for word in line.split(" "):
            longer = now + " " + word if now else word
            if now and stroke_font.width_of(longer, style) > room:
                out.append(now)
                now = word
            else:
                now = longer
        out.append(now)
    return "\n".join(out)


def text_box(text, style, corners, angle=0, margins=None, border=0):
    """The text of a box, broken and in its place. `corners`: the box's 4 corners (or 2 opposite ones); `margins`: left,
    top, right, bottom in nm (None: 3/4 of the letters' height); `border`: the frame's line, drawn by whoever has it."""
    if len(corners) == 2:
        (x0, y0), (x1, y1) = corners
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    if margins is None:
        margins = [round(style.height * 0.75)] * 4
    else:
        margins = [one - border / 2 for one in margins]
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    # along the lines of the text, and down from line to line
    along, down = [], []
    for x, y in corners:
        along.append(x * c - y * s)
        down.append(x * s + y * c)
    left, right = min(along) + margins[0], max(along) - margins[2]
    top, bottom = min(down) + margins[1], max(down) - margins[3]
    text = box_lines(text, style, right - left)
    u = {"left": left, "right": right}.get(style.justify, (left + right) / 2)
    if style.mirror:
        u = {"left": right, "right": left}.get(style.justify, u)
    v = {"top": top, "bottom": bottom}.get(style.vertical, (top + bottom) / 2)
    x, y = _whole(u * c + v * s, -u * s + v * c)
    return text, x, y


# ------------------------------------------------------------------------------------------------- dimensions
_ARROW = math.radians(27.5)


def _arrow(out, width, at, towards, long):
    """An arrow's head with its point at `at`; its two lines go `towards` that direction."""
    for turn in (_ARROW, -_ARROW):
        c, s = math.cos(turn), math.sin(turn)
        dx, dy = towards[0] * c - towards[1] * s, towards[0] * s + towards[1] * c
        out.lines.append((width, [_whole(*at), _whole(at[0] + dx * long, at[1] + dy * long)]))


def _unit(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    long = math.hypot(dx, dy)
    return (dx / long, dy / long) if long else (1.0, 0.0)


def _text_half(text, style):
    """Half the width and height of the frame around a leader's text."""
    pen = stroke_font.thickness(style)
    return (
        stroke_font.width_of(text, style) / 2 + 0.4 * (style.width or style.height) + 1.5 * pen,
        0.585 * style.height + 3.755 * pen,
        pen,
    )


def _around(ends, middle, angle, half_w, half_h):
    """The pieces of a line that are left when a text lies on it."""
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    (ax, ay), (bx, by) = ends
    x, y = ax - middle[0], ay - middle[1]
    dx, dy = bx - ax, by - ay
    first, last = 0.0, 1.0
    for at, step, half in ((x * c - y * s, dx * c - dy * s, half_w), (x * s + y * c, dx * s + dy * c, half_h)):
        if abs(step) < 1e-6:
            if abs(at) >= half:
                return [ends]
            continue
        low, high = sorted(((-half - at) / step, (half - at) / step))
        first, last = max(first, low), min(last, high)
    if first >= last:
        return [ends]
    cut = [(ax + dx * t, ay + dy * t) for t in (first, last)]
    return ([(ends[0], cut[0])] if first > 0 else []) + ([(cut[1], ends[1])] if last < 1 else [])


def style_of(node):
    """A TextStyle from "(effects ...)" inside `node`."""
    style = TextStyle()
    effects = sexpr.child(node, "effects")
    if effects is None:
        return style
    font = sexpr.child(effects, "font")
    if font is not None:
        size = sexpr.child(font, "size")
        if size is not None:
            style.height, style.width = sexpr.nm(size[1]), sexpr.nm(size[2])
        thick = sexpr.child(font, "thickness")
        if thick is not None:
            style.thickness = sexpr.nm(thick[1])
        for name in ("bold", "italic"):
            flag = sexpr.child(font, name)
            setattr(style, name, name in font or (flag is not None and flag[1:] != ["no"]))
    just = sexpr.child(effects, "justify") or []
    for word in just[1:]:
        if word in ("left", "right"):
            style.justify = word
        elif word in ("top", "bottom"):
            style.vertical = word
        elif word == "mirror":
            style.mirror = True
    return style


def _old_dimension(node):
    """KiCad 5 and older: every line of a dimension stands in the file."""
    out = Drawn(layer=sexpr.value(node, "layer", ""))
    width = sexpr.nm(sexpr.value(node, "width", "0.15"))
    for name in ("feature1", "feature2", "crossbar", "arrow1a", "arrow1b", "arrow2a", "arrow2b"):
        line = sexpr.child(node, name)
        points = [sexpr.point(p) for p in sexpr.children(sexpr.child(line, "pts"), "xy")] if line is not None else []
        if len(points) == 2:
            out.lines.append((width, points))
    label = sexpr.child(node, "gr_text")
    if label is not None and str(label[1]):
        at = sexpr.child(label, "at")
        out.texts.append((str(label[1]), style_of(label), *sexpr.point(at), float(at[3]) if len(at) > 3 else 0))
    return out


def dimension(text):
    """What a "(dimension ...)" of a KiCad board draws, or None when it is of a kind that we do not know."""
    node = sexpr.parse(text) if isinstance(text, str) else text
    if sexpr.name(node) != "dimension":
        return None

    def value(of, key, otherwise=None):
        found = sexpr.child(of, key) if of is not None else None
        return found[1] if found is not None and len(found) > 1 else otherwise

    if sexpr.child(node, "crossbar") is not None:
        return _old_dimension(node)
    points = [(sexpr.nm(p[1]), sexpr.nm(p[2])) for p in sexpr.children(sexpr.child(node, "pts") or ["pts"], "xy")]
    if len(points) < 2:
        return None
    a, b = points[:2]
    kind, look = value(node, "type"), sexpr.child(node, "style")
    out = Drawn(layer=value(node, "layer", ""))
    width = sexpr.nm(value(look, "thickness", "0.1"))
    head = sexpr.nm(value(look, "arrow_length", "1.27"))
    gap = sexpr.nm(value(look, "extension_offset", "0"))
    beyond = sexpr.nm(value(look, "extension_height", "0.58642"))
    height = sexpr.nm(value(node, "height", "0"))
    inward = value(look, "arrow_direction", "outward") == "inward"
    label = sexpr.child(node, "gr_text")
    said, style, place, angle = "", TextStyle(), a, 0
    if label is not None:
        said, style, at = str(label[1]), style_of(label), sexpr.child(label, "at")
        place = (sexpr.nm(at[1]), sexpr.nm(at[2]))
        angle = float(at[3]) if len(at) > 3 else 0

    if kind in ("aligned", "orthogonal"):
        if kind == "aligned":
            ux, uy = _unit(a, b)
            across = (-uy, ux)
            ends = [(p[0] + across[0] * height, p[1] + across[1] * height) for p in (a, b)]
            reach = (height, height)
        else:
            upright = value(node, "orientation", "0") == "1"
            across = (1.0, 0.0) if upright else (0.0, 1.0)
            level = (a[0] if upright else a[1]) + height
            ends = [(level, p[1]) if upright else (p[0], level) for p in (a, b)]
            reach = (height, level - (b[0] if upright else b[1]))
        for p, end, far in zip((a, b), ends, reach):
            sign = 1 if far >= 0 else -1
            start = (p[0] + across[0] * gap * sign, p[1] + across[1] * gap * sign)
            stop = (end[0] + across[0] * beyond * sign, end[1] + across[1] * beyond * sign)
            out.lines.append((width, [_whole(*start), _whole(*stop)]))
        half_w, half_h, pen = _text_half(said, style)
        for piece in _around(ends, place, angle, half_w, half_h - 3 * pen) if said else [ends]:
            out.lines.append((width, [_whole(*piece[0]), _whole(*piece[1])]))
        way = _unit(*ends)
        if inward:
            way = (-way[0], -way[1])
        _arrow(out, width, ends[0], way, head)
        _arrow(out, width, ends[1], (-way[0], -way[1]), head)
    elif kind == "center":
        dx, dy = b[0] - a[0], b[1] - a[1]
        out.lines.append((width, [(a[0] - dx, a[1] - dy), (a[0] + dx, a[1] + dy)]))
        out.lines.append((width, [(a[0] + dy, a[1] - dx), (a[0] - dy, a[1] + dx)]))
        return out
    elif kind in ("leader", "radial"):
        way = _unit(a, b)
        if kind == "radial":
            out.lines.append((width, [(a[0], a[1] - head), (a[0], a[1] + head)]))
            out.lines.append((width, [(a[0] - head, a[1]), (a[0] + head, a[1])]))
            more = sexpr.nm(value(node, "leader_length", "0"))
            start, knee = b, (b[0] + way[0] * more, b[1] + way[1] * more)
        else:
            start, knee = (a[0] + way[0] * gap, a[1] + way[1] * gap), b
        out.lines.append((width, [_whole(*start), _whole(*knee)]))
        _arrow(out, width, start, way, head)
        half_w, half_h, pen = _text_half(said, style)
        frame = value(look, "text_frame", "0") if kind == "leader" else "0"
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        if frame == "1":
            corners = [(-half_w, -half_h), (-half_w, half_h), (half_w, half_h), (half_w, -half_h)]
            ring = [_whole(place[0] + x * c + y * s, place[1] - x * s + y * c) for x, y in corners]
            out.lines.append((width, ring + ring[:1]))
        elif frame == "2":
            out.circles.append((width, place[0], place[1], half_w - pen / 2))
        # from the knee towards the text, as far as its frame
        dx, dy = place[0] - knee[0], place[1] - knee[1]
        along, down = abs(dx * c - dy * s), abs(dx * s + dy * c)
        if frame == "2":
            share = 1 - (half_w - pen / 2) / math.hypot(dx, dy) if (dx or dy) else 0
        else:
            share = 1 - min(half_w / along if along else math.inf, half_h / down if down else math.inf)
        if 0 < share <= 1:
            out.lines.append((width, [_whole(*knee), _whole(knee[0] + dx * share, knee[1] + dy * share)]))
    else:
        return None
    if said:
        out.texts.append((said, style, place[0], place[1], angle))
    return out


def target(text):
    """KiCad's alignment mark: "(target plus (at 10 10) (size 5) (width 0.15) (layer "Edge.Cuts"))", or an x."""
    node = sexpr.parse(text) if isinstance(text, str) else text
    x, y = sexpr.point(sexpr.child(node, "at"))
    size, width = sexpr.nm(sexpr.value(node, "size", "5")), sexpr.nm(sexpr.value(node, "width", "0.1"))
    half, slant = size // 2, "x" in node
    ends = [((-half, -half), (half, half)), ((-half, half), (half, -half))] if slant else [
        ((-half, 0), (half, 0)), ((0, -half), (0, half))]  # fmt: skip
    lines = [(width, [(x + a, y + b) for a, b in line]) for line in ends]
    return Drawn(lines=lines, circles=[(width, x, y, half if slant else size / 3)], layer=sexpr.value(node, "layer", ""))


# ---------------------------------------------------------------------------------------------------- tables
_LINE = 150_000  # of a table that does not say how wide


def table(text):
    """KiCad's "(table ...)" of a board or a sheet: its lines, and the text of each cell broken to fit in."""
    node = sexpr.parse(text) if isinstance(text, str) else text
    cells = sexpr.children(sexpr.child(node, "cells") or ["cells"], "table_cell")
    across = int(sexpr.value(node, "column_count", "0"))
    if across < 1 or not cells:
        return None
    out = Drawn(layer=str(sexpr.value(node, "layer", "")))
    border, inside = sexpr.child(node, "border"), sexpr.child(node, "separators")
    rows = -(-len(cells) // across)
    places = [_cell_corners(cell) for cell in cells]
    for number, (cell, corners) in enumerate(zip(cells, places, strict=True)):
        row, column = divmod(number, across)
        wide, high = [int(one) for one in (sexpr.child(cell, "span") or ["span", "1", "1"])[1:3]]
        if not wide or not high:  # (covered by a neighbour that is larger)
            continue
        _top_left, top_right, bottom_right, bottom_left = corners
        if column + wide < across and _on(inside, "cols"):
            _table_line(out, inside, [top_right, bottom_right])
        if row + high < rows:
            if row + high == 1 and _on(border, "header"):
                _table_line(out, border, [bottom_right, bottom_left])
            elif _on(inside, "rows"):
                _table_line(out, inside, [bottom_right, bottom_left])  # (dashes begin at the right, as in KiCad)
        said = str(cell[1]) if len(cell) > 1 and not isinstance(cell[1], list) else ""
        if said:
            style, margins, at = style_of(cell), sexpr.child(cell, "margins"), sexpr.child(cell, "at")
            angle = float(at[3]) if at is not None and len(at) > 3 else float(sexpr.value(cell, "angle", "0"))
            margins = [sexpr.nm(one) for one in margins[1:5]] if margins is not None and len(margins) > 4 else None
            said, x, y = text_box(said, style, corners, angle, margins)
            out.texts.append((said, style, x, y, angle))
    if _on(border, "external"):
        ring = [places[0][0], places[across - 1][1], places[-1][2], places[-across][3]]
        _table_line(out, border, ring + ring[:1])
    return out


def _on(node, name):
    return node is not None and sexpr.value(node, name, "no") == "yes"


def _table_line(out, owner, points):
    stroke = sexpr.child(owner, "stroke") or ["stroke"]
    width, kind = sexpr.nm(sexpr.value(stroke, "width", "0")) or _LINE, str(sexpr.value(stroke, "type", "solid"))
    if width < 0:
        return
    if kind in ("solid", "default"):
        out.lines.append((width, points))
    else:
        out.dashed.append((width, points, kind))


def _cell_corners(cell):
    """Upper left, upper right, lower right, lower left, as the cell's text is read."""
    corners, at = _cell_box(cell), sexpr.child(cell, "at")
    angle = float(at[3]) if at is not None and len(at) > 3 else float(sexpr.value(cell, "angle", "0"))
    for _quarter in range(round(angle / 90) % 4):  # (counter-clockwise: read from the right, "left" is the lower end)
        corners = corners[3:] + corners[:3]
    return corners


def _cell_box(cell):
    points = [sexpr.point(one) for one in sexpr.children(sexpr.child(cell, "pts") or ["pts"], "xy")]
    if len(points) == 4:
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        return [(min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys))]
    x, y = sexpr.point(sexpr.child(cell, "start") or sexpr.child(cell, "at"))
    size = sexpr.child(cell, "size")
    ex, ey = (x + sexpr.nm(size[1]), y + sexpr.nm(size[2])) if size is not None else sexpr.point(sexpr.child(cell, "end"))
    x, ex, y, ey = min(x, ex), max(x, ex), min(y, ey), max(y, ey)
    return [(x, y), (ex, y), (ex, ey), (x, ey)]


def kept(one):
    """What a Graphic of the kind "other" draws; None when it is of a kind that we do not know, or damaged.

    A design comes from anywhere: one drawing that makes no sense is left out (and told by the caller), the rest opens."""
    for text in one.extra:
        reader = {"(dimension": dimension, "(target": target, "(table": table}.get(text.split(None, 1)[0] if text else "")
        if reader is not None:
            try:
                return reader(text)
            except (ValueError, IndexError, KeyError, TypeError, AttributeError):
                return None
    return None


# --------------------------------------------------------------------------------------- texts cut out of a box
def knockout_box(text, style, x, y, angle=0, mirror=None):
    """The 4 corners of the filled box that a "knockout" text is cut out of: the ink with a rim of a ninth of the letters."""
    flat = style.copy()
    flat.mirror = False
    chains = stroke_font.strokes(text, flat, 0, 0, 0)
    if not chains:
        return []
    rim = stroke_font.thickness(style) / 2 + style.height / 9
    xs = [p[0] for chain in chains for p in chain]
    ys = [p[1] for chain in chains for p in chain]
    flip = -1 if (style.mirror if mirror is None else mirror) else 1
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    left, right, top, bottom = min(xs) - rim, max(xs) + rim, min(ys) - rim, max(ys) + rim
    return [
        _whole(px * flip * c + py * s + x, -px * flip * s + py * c + y)
        for px, py in ((left, top), (right, top), (right, bottom), (left, bottom))
    ]
