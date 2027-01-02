# SPDX-License-Identifier: LGPL-2.1-or-later
"""Dimensions on the board: a distance written between two arrows. Kept as KiCad's own "(dimension ...)" in the Graphic, so
that a board file has them as they are; drawings.dimension() says what they draw.

    make(a, b, to, way, layer, unit) -> Graphic    `to`: a place the arrows' line goes through; way: "parallel" (as far as the
                                                   two places are apart), "horizontal", "vertical"
    put(graphic, matrix, degrees)                  a move or a turn; the text stays readable
    turned_over(graphic, cx, copper)               flipped about the upright line x = cx
    prims(graphic) -> drawings.Drawn or None       (also of KiCad's alignment marks and tables)
    box(graphic)
Places in nm, y down."""

import math
import re

from . import drawings, model, stroke_font
from .kicad import mod, sexpr
from ..i18n import tr

MM = 1_000_000
WAYS = ("parallel", "horizontal", "vertical")
UNITS = {"mm": ("2", 1e6, " mm", 2), "in": ("0", 25.4e6, " in", 4), "mil": ("1", 25_400.0, " mils", 0)}  # KiCad's number, nm, mark, digits
_OF_KICAD = {number: unit for unit, (number, *_rest) in UNITS.items()}


class DimensionError(ValueError):
    pass


def make(a, b, to, way="parallel", layer="Dwgs.User", unit="mm", size=MM, digits=None, uid=None):
    a, b = (round(a[0]), round(a[1])), (round(b[0]), round(b[1]))
    if way not in WAYS:
        raise DimensionError(tr("A dimension is one of: {ways}.", ways=", ".join(WAYS)))
    if unit not in UNITS:
        raise DimensionError(tr("There is no unit {unit} for a dimension.", unit=unit))
    if a == b:
        raise DimensionError(tr("The two places are the same."))
    if (way == "horizontal" and a[0] == b[0]) or (way == "vertical" and a[1] == b[1]):
        raise DimensionError(tr("The two places are not apart in this direction."))
    number, _nm, _mark, usual = UNITS[unit]
    if way == "parallel":
        long = math.dist(a, b)
        height = ((to[1] - a[1]) * (b[0] - a[0]) - (to[0] - a[0]) * (b[1] - a[1])) / long
    else:
        height = to[1] - a[1] if way == "horizontal" else to[0] - a[0]
    mm, quoted, uid = mod.mm_text, sexpr.Quoted, uid or model.new_uid()
    thick = round(size * 0.15)
    node = ["dimension", ["type", "aligned" if way == "parallel" else "orthogonal"], ["layer", quoted(layer)],
            ["uuid", quoted(uid)], ["pts", ["xy", mm(a[0]), mm(a[1])], ["xy", mm(b[0]), mm(b[1])]], ["height", mm(round(height))]]
    if way != "parallel":
        node.append(["orientation", "1" if way == "vertical" else "0"])
    node += [["format", ["prefix", quoted("")], ["suffix", quoted("")], ["units", number], ["units_format", "1"], ["precision", str(usual if digits is None else digits)]],
             ["style", ["thickness", "0.1"], ["arrow_length", "1.27"], ["text_position_mode", "0"], ["arrow_direction", "outward"],
              ["extension_height", "0.58642"], ["extension_offset", "0.5"], ["keep_text_aligned", "yes"]],
             ["gr_text", quoted(""), ["at", "0", "0", "0"], ["layer", quoted(layer)], ["uuid", quoted(uid)],
              ["effects", ["font", ["size", mm(size), mm(size)], ["thickness", mm(thick)]]]]]
    made = model.Graphic(kind="other", layer=layer, text="dimension", uid=uid)
    settle(node)
    made.extra = [sexpr.one_line(node)]
    return made


def _index(graphic):
    for n, text in enumerate(graphic.extra):
        if text.startswith("(dimension"):
            return n
    return None


def _value(node, key, otherwise=""):
    found = sexpr.child(node, key) if node is not None else None
    return found[1] if found is not None and len(found) > 1 else otherwise


def _ends(node):
    """(a, b, the two ends of the arrows' line), or None for a dimension of another kind."""
    kind = _value(node, "type")
    if kind not in ("aligned", "orthogonal") or sexpr.child(node, "crossbar") is not None:
        return None
    points = [sexpr.point(one) for one in sexpr.children(sexpr.child(node, "pts"), "xy")]
    height = sexpr.nm(_value(node, "height", "0"))
    a, b = points[:2]
    if kind == "aligned":
        long = math.dist(a, b) or 1
        across = (-(b[1] - a[1]) / long * height, (b[0] - a[0]) / long * height)
        return a, b, [(p[0] + across[0], p[1] + across[1]) for p in (a, b)]
    if _value(node, "orientation", "0") == "1":
        return a, b, [(a[0] + height, a[1]), (a[0] + height, b[1])]
    return a, b, [(a[0], a[1] + height), (b[0], a[1] + height)]


def settle(node):
    """The number is the distance as it is, and the text stands over the middle of the arrows' line, readable from below or
    from the right (when it was not put somewhere by hand)."""
    found = _ends(node)
    label, look, how = sexpr.child(node, "gr_text"), sexpr.child(node, "style"), sexpr.child(node, "format")
    if found is None or label is None or how is None or len(label) < 2:
        return
    ends = found[2]
    far = math.dist(*ends)
    unit = _OF_KICAD.get(_value(how, "units"))
    if unit and _value(how, "units_format", "1") in ("0", "1") and str(_value(how, "precision", "x")).isdigit() \
            and int(_value(how, "precision")) < 6 and sexpr.child(how, "override_value") is None:
        _number, nm, mark, _usual = UNITS[unit]
        label[1] = type(label[1])("%s%.*f%s%s" % (_value(how, "prefix"), int(_value(how, "precision")), far / nm,
                                                  mark if _value(how, "units_format", "1") == "1" else "", _value(how, "suffix")))
    if str(_value(look, "text_position_mode", "0")) != "0":
        return
    dx, dy = ends[1][0] - ends[0][0], ends[1][1] - ends[0][1]
    angle = -math.degrees(math.atan2(dy, dx))
    angle = angle - 180 if angle > 90.0001 else angle + 180 if angle <= -89.9999 else angle
    angle = round(angle, 3) + 0.0
    style = drawings.style_of(label)
    up = style.height + stroke_font.thickness(style)
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    x, y = (ends[0][0] + ends[1][0]) / 2 - up * s, (ends[0][1] + ends[1][1]) / 2 - up * c
    at = sexpr.child(label, "at")
    if at is not None:
        at[1:] = [mod.mm_text(round(x)), mod.mm_text(round(y)), mod.number_text(angle)]


def put(graphic, matrix, degrees=0):
    n = _index(graphic)
    node = sexpr.parse(graphic.extra[n]) if n is not None else None
    if node is not None and _value(node, "type") == "orthogonal" and degrees % 90:
        raise DimensionError(tr("A horizontal or vertical dimension turns in steps of 90 degrees."))
    if graphic.text == "table" and degrees % 360:
        raise DimensionError(tr("A table can be moved here, but not turned."))
    mod.move_other(graphic, matrix, degrees)
    if n is None or not degrees % 360:
        return
    node = sexpr.parse(graphic.extra[n])
    if _value(node, "type") == "orthogonal":
        quarter = round(degrees / 90) % 4  # counter-clockwise: down (y) goes to the right (x), right goes up
        upright = _value(node, "orientation", "0") == "1"
        swap = quarter in (1, 3)
        minus = {1: upright, 2: True, 3: not upright}.get(quarter, False)
        _set(node, "orientation", "1" if upright != swap else "0")
        if minus:
            _set(node, "height", mod.mm_text(-sexpr.nm(_value(node, "height", "0"))))
    settle(node)
    graphic.extra[n] = sexpr.one_line(node)


def _set(node, key, value):
    found = sexpr.child(node, key)
    if found is None:
        node.append([key, value])
    else:
        found[1] = value


def turned_over(graphic, cx, layer):
    """Left and right change places about x = cx, on `layer`; the text is mirrored on the back, as all text there."""
    n = _index(graphic)
    if n is None or _ends(sexpr.parse(graphic.extra[n])) is None:
        raise DimensionError(tr("Only a dimension between two places can be turned over; move it or delete it."))
    node = sexpr.parse(graphic.extra[n])
    points = sexpr.child(node, "pts")
    for one in points[1:]:
        one[1] = mod.mm_text(2 * cx - sexpr.nm(one[1]))
    if _value(node, "type") == "aligned" or _value(node, "orientation", "0") == "1":
        _set(node, "height", mod.mm_text(-sexpr.nm(_value(node, "height", "0"))))
    label = sexpr.child(node, "gr_text")
    old = graphic.layer
    for one in (node, label):
        found = sexpr.child(one, "layer") if one is not None else None
        if found is not None:
            found[1] = type(found[1])(layer)
    if label is not None and layer != old:
        at, effects = sexpr.child(label, "at"), sexpr.child(label, "effects")
        if at is not None:
            at[1] = mod.mm_text(2 * cx - sexpr.nm(at[1]))
        if effects is not None:
            just = sexpr.child(effects, "justify")
            if just is None:
                effects.append(["justify", "mirror"])
            elif "mirror" in just:
                just.remove("mirror")
                if len(just) == 1:
                    effects.remove(just)
            else:
                just.append("mirror")
    settle(node)
    graphic.layer, graphic.extra[n] = layer, sexpr.one_line(node)


def prims(graphic):
    return drawings.kept(graphic)


def renamed(graphic):
    """A copy's own uuids for what is inside it (a table's cells, a dimension's text)."""
    graphic.extra = [re.sub(r'\(uuid "?[0-9a-fA-F-]+"?\)', lambda _found: '(uuid "%s")' % model.new_uid(), text) for text in graphic.extra]


def box(graphic):
    drawn = prims(graphic)
    if drawn is None:
        return None
    xs, ys = [], []
    for width, points, *_dash in drawn.lines + drawn.dashed:
        for x, y in points:
            xs += [x - width // 2, x + width // 2]
            ys += [y - width // 2, y + width // 2]
    for width, x, y, r in drawn.circles:
        xs += [x - r - width / 2, x + r + width / 2]
        ys += [y - r - width / 2, y + r + width / 2]
    for text, style, x, y, angle in drawn.texts:
        for chain in stroke_font.strokes(text, style, x, y, angle):
            xs += [p[0] for p in chain]
            ys += [p[1] for p in chain]
    return (round(min(xs)), round(min(ys)), round(max(xs)), round(max(ys))) if xs else None


def where(graphic):
    """((x, y), (x, y)) the two places it measures, or None."""
    n = _index(graphic)
    found = _ends(sexpr.parse(graphic.extra[n])) if n is not None else None
    return found[:2] if found else None
