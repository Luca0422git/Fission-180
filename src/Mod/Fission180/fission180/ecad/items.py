# SPDX-License-Identifier: LGPL-2.1-or-later
"""What lies on a board, layer by layer, as shapes (geom.Shape): what the rule check, the router, the pours, the canvas
and the fabrication files all look at.

    items.copper(board, "F.Cu")      -> [Item]: pads, tracks, arcs, vias, filled pours, drawings and texts on that copper
    items.holes(board)               -> [Item]: what is drilled or milled ("hole": plated, "npth": bare)
    items.outline(board)             -> (polygons, problems): the board's edge from Edge.Cuts
    items.edges(board)               -> [Item]: the lines of the edge one by one (no width)
    items.on(board, "F.SilkS")       -> [Item] of any other layer; "F.Mask": the openings, "F.CrtYd": the closed courtyards

    state = items.Items(board)       # the same, kept, for what asks at every move of the mouse
    state.near("F.Cu", bounds)       -> the Items there (their boxes touch the bounds)
    state.update(track)              # it is new or was changed;  state.remove(uid): it is gone

An Item's `uid` is the thing's; a pad without one gets "<footprint's uid>/<its place in the list>". One thing can have
several Items on one layer (a custom pad, a text, a pour of several pieces): the same uid, they belong together."""

import math
from dataclasses import dataclass

from . import geom, place, stroke_font
from .geom import Shape
from ..i18n import tr, trn

JOIN = 10_000  # ends of the board's edge that are nearer than this belong together (nm)
DEFAULT_LINE = 100_000  # a drawing that says no width


class Item:
    """`kind`: "pad", "track", "arc", "via", "zone", "graphic", "text", "hole", "npth", "edge", "courtyard". `owner`: the
    BoardFootprint it is part of, or None. `thing`: the Pad, Track, Via, Zone, Graphic or Field itself."""

    __slots__ = ("uid", "net", "kind", "shape", "owner", "thing", "layer")

    def __init__(self, uid, net, kind, shape, owner=None, thing=None, layer=""):
        self.uid, self.net, self.kind, self.shape = uid, net, kind, shape
        self.owner, self.thing, self.layer = owner, thing, layer

    @property
    def bounds(self):
        return self.shape.bounds

    def __repr__(self):
        return "Item(%s %s, net %r, %s, %r)" % (self.kind, self.uid, self.net, self.layer, self.shape)  # no-tr


@dataclass
class Problem:
    """Something about a drawing that has to be closed and is not. `text`: a sentence for the person."""

    text: str
    place: tuple
    uids: tuple = ()
    rule: str = "invalid_outline"  # KiCad's name of the finding
    gap: float = 0  # nm


# ----------------------------------------------------------------------------------------------------- pads
def pad_uid(footprint, pad, number=None):
    """The uid a pad is known by here (its own one, where it has one)."""
    if pad.uid:
        return pad.uid
    if number is None:
        number = next(n for n, one in enumerate(footprint.pads) if one is pad)
    return "%s/%d" % (footprint.uid, number)


def on_layer(pad, layer="", copper=()):
    """The pad (or via) as it is on that copper layer: itself, or what its `stack` says of the layer."""
    if not pad.stack or not layer.endswith(".Cu"):
        return pad
    for name in (layer, "Inner" if layer not in ("F.Cu", "B.Cu") else ""):
        for one in pad.stack:
            if name and one.layer == name:
                return one
    return pad


def pad_shapes(pad, matrix=None, grow=0, error=geom.ARC_ERROR, layer="", grow_y=None):
    """The pad's copper as [Shape], in the pad's own frame or placed by `matrix` (place.pad_matrix(footprint, pad)).
    `grow`: every side out (below zero: in) by so much, as for a mask opening (`grow_y`: another amount for its height, a
    paste opening's). `layer`: for a pad that is not the same on all. Mostly one shape; a custom pad has several that
    belong together."""
    pad = on_layer(pad, layer)
    if pad.shape == "custom":
        shapes = []
        if pad.width > 0 and pad.height > 0:
            shapes.append(_centred(pad.width, pad.height) if pad.anchor == "rect" else Shape(((0, 0),), pad.width // 2))
        for one in pad.primitives:
            shapes += graphic_shapes(one, None, error)
        if grow:
            shapes = [one.grown(grow) for one in shapes if one.radius + grow >= 0 or one.filled]
    else:
        one = _plain_pad(pad, grow, grow if grow_y is None else grow_y, error)
        shapes = [one] if one is not None else []
    if pad.offset_x or pad.offset_y:
        shapes = [one.moved(pad.offset_x, pad.offset_y) for one in shapes]
    return [one.placed(matrix) for one in shapes] if matrix else shapes


def _centred(width, height, radius=0):
    if width <= 0 or height <= 0:
        return None
    x, y = -(width // 2), -(height // 2)
    return geom.box(x, y, x + width, y + height, radius)


def _plain_pad(pad, grow_x, grow_y, error):
    width, height = pad.width + 2 * grow_x, pad.height + 2 * grow_y
    if width <= 0 or height <= 0:
        return None
    if pad.shape == "circle":
        return Shape(((0, 0),), width // 2)
    if pad.shape == "oval":
        r = min(width, height) // 2
        if width == height:
            return Shape(((0, 0),), r)
        x, y = (width - 2 * r) // 2, (height - 2 * r) // 2
        return Shape(((-x, -y), (x, y)), r)
    even = grow_x == grow_y
    if pad.shape == "trapezoid" and (pad.delta_x or pad.delta_y):
        # delta_x: the lower side is longer than the upper one, delta_y: the left side longer than the right one
        w, h, dx, dy = pad.width // 2, pad.height // 2, pad.delta_x // 2, pad.delta_y // 2
        corners = [(-w + dx, -h - dy), (w - dx, -h + dy), (w + dx, h - dy), (-w - dx, h + dy)]
        return _outline_grown(corners, min(grow_x, grow_y))
    if pad.shape == "roundrect":
        small = min(pad.width, pad.height)
        if pad.chamfers and pad.chamfer > 0:
            radius, cut = int(min(pad.corner, 0.5) * small + 0.5), int(pad.chamfer * small + 0.5)
            shape = _cut_corners(pad.width, pad.height, radius, cut, pad.chamfers, error)
            return _outline_grown(shape.points, min(grow_x, grow_y))
        radius = max(0, int(min(pad.corner, 0.5) * small + 0.5) + (grow_x if even else 0))
        return _centred(width, height, min(radius, width // 2, height // 2))
    if even and grow_x > 0:
        return _centred(pad.width, pad.height).grown(grow_x)
    return _centred(width, height)


def _outline_grown(points, by):
    if by >= 0:
        return Shape(points, by, True)
    from . import poly

    made = poly.offset([[points]], by, join="miter")
    return Shape(made[0][0], 0, True) if made else None


def _cut_corners(width, height, radius, cut, corners, error):
    """A rectangle with some corners cut and the others rounded."""
    x1, y1 = -(width // 2), -(height // 2)
    x2, y2 = x1 + width, y1 + height
    points = []
    # each corner with the way round it: clockwise on the screen from the upper left
    for name, x, y, sx, sy in (
        ("top_left", x1, y1, 1, 1), ("top_right", x2, y1, -1, 1),
        ("bottom_right", x2, y2, -1, -1), ("bottom_left", x1, y2, 1, -1),
    ):
        size = min(cut, width // 2, height // 2) if name in corners else radius
        if not size:
            points.append((x, y))
            continue
        along_x, along_y = (x + sx * size, y), (x, y + sy * size)
        first, last = (along_y, along_x) if sx * sy > 0 else (along_x, along_y)
        if name in corners:
            points += [first, last]
        else:
            mx, my = x + sx * size, y + sy * size
            half = round(size * math.sqrt(0.5))
            points += geom.arc_points(first, (mx - sx * half, my - sy * half), last, error)
    points = [p for n, p in enumerate(points) if p != points[n - 1]]
    return Shape(points, 0, True)


def hole_shape(pad, matrix=None):
    """The pad's hole (round or a slot), or None."""
    if pad.drill <= 0:
        return None
    width, height = pad.drill, pad.drill_height or pad.drill
    r = min(width, height) // 2
    x, y = (width - 2 * r) // 2, (height - 2 * r) // 2
    shape = Shape(((-x, -y), (x, y)) if x or y else ((0, 0),), r)
    return shape.placed(matrix) if matrix else shape


def has_copper(pad):
    """False for a bare hole: a pad that is all drilled away."""
    if pad.shape == "custom" and pad.primitives:
        return True
    if pad.drill > 0 and (pad.kind == "npth" or not pad.drill_height):
        return pad.width > pad.drill or pad.height > (pad.drill_height or pad.drill)
    return pad.width > 0 and pad.height > 0


def margin_of(board, footprint, pad, which="mask"):
    """How much bigger the pad's mask (or paste) opening is than its copper: the pad's own number, else the
    footprint's, else the board's."""
    for owner in (pad, footprint):
        if owner is None:
            continue
        if which in owner.margins:  # (a number below zero, or a given one)
            return owner.margins[which]
        value = getattr(owner, which + "_margin")
        if value != -1:
            return value
    return getattr(board, which + "_margin")


def paste_ratio_of(board, footprint, pad):
    for owner in (pad, footprint):
        if owner is not None and (owner.paste_ratio or "paste_ratio" in owner.margins):
            return owner.paste_ratio
    return board.paste_ratio


# ------------------------------------------------------------------------------------------------- drawings
def graphic_shapes(one, matrix=None, error=geom.ARC_ERROR, thick=None, text=None):
    """A Graphic as [Shape], placed by `matrix`. `text`: what is written instead of its own text (its variables filled
    in). [] for what has no shape (a picture, an unknown kind)."""
    points = list(one.points)
    kind = one.kind
    if kind in ("text", "textbox"):
        return _text_shapes(one, matrix, one.text if text is None else text)
    full = bool(one.fill)
    width = (one.width or (0 if full else DEFAULT_LINE)) if thick is None else thick  # (a filled shape needs no line)
    half = max(0, width) // 2
    if matrix is not None and kind != "rect":
        points = [place.apply(matrix, *p) for p in points]
    if kind == "line" or kind == "polyline":
        return [Shape(points, half)] if points else []
    if kind == "poly":
        if len(points) < 2:
            return []
        return [Shape(points, half, True) if full else Shape(_closed(points), half)]
    if kind == "rect":
        if len(points) < 2:
            return []
        (x1, y1), (x2, y2) = points[:2]
        shape = geom.box(x1, y1, x2, y2)
        if one.radius:
            r = min(one.radius, abs(x2 - x1) // 2, abs(y2 - y1) // 2)
            shape = _rounded(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2), r, error)
        shape = Shape(shape.points, half, True) if full else Shape(_closed(shape.points), half)
        return [shape.placed(matrix) if matrix is not None else shape]
    if kind == "circle":
        if len(points) < 2:
            return []
        (x, y), rim = points[:2]
        radius = math.dist((x, y), rim)
        if full:
            return [Shape(((x, y),), round(radius) + half)]
        if radius < 1:
            return [Shape(((x, y),), half)]
        return [Shape(_closed(geom.circle_points(x, y, radius, error)), half)]
    if kind == "arc":
        if len(points) < 3:
            return []
        chain = geom.arc_points(points[0], points[1], points[2], error)
        return [Shape(chain, half, True) if full else Shape(chain, half)]
    if kind == "curve":
        if len(points) < 4:
            return []
        chain = geom.curve_points(points[:4], error)
        return [Shape(chain, half, True) if full else Shape(chain, half)]
    return []


def _rounded(x1, y1, x2, y2, r, error):
    """The outline of a rectangle with round corners as a fine ring."""
    whole = geom.box(x1, y1, x2, y2, r)
    return Shape(geom.polygon(whole, error, outside=False)[0], 0, True)


def _closed(points):
    points = list(points)
    return points if points[0] == points[-1] else points + points[:1]


def _strokes(text, style, x, y, angle):
    half = max(1, stroke_font.thickness(style) // 2)
    return [Shape(chain if len(chain) > 1 and chain[0] != chain[-1] or len(chain) > 2 else chain[:1], half)
            for chain in stroke_font.strokes(text, style, x, y, angle) if chain]


def written(one, text, style, x, y, angle):
    """What a text covers: its strokes, the areas its outline font covers where the file has them, or the box it is cut
    out of. `one`: the Graphic or Field."""
    drawn = one.shape
    if drawn is not None and drawn.polygons and drawn.source in (text, getattr(one, "text", None), getattr(one, "value", None)) \
            and abs((drawn.angle - angle + 180) % 360 - 180) < 0.01:
        shapes = [Shape([(px + x, py + y) for px, py in polygon[0]], 0, True,
                        [[(px + x, py + y) for px, py in ring] for ring in polygon[1:]])
                  for polygon in drawn.polygons if len(polygon[0]) > 2]
    else:
        shapes = _strokes(text, style, x, y, angle)
    if not one.knockout or not shapes:
        return shapes
    from . import poly

    edge = max(stroke_font.thickness(style), style.height // 9)
    box = geom.polygon(Shape(stroke_font.corners(text, style, x, y, angle), edge, True), 5_000)
    left = poly.difference([box], [geom.polygon(shape, 5_000) for shape in shapes])
    return [geom.area(polygon) for polygon in left]


def _text_shapes(one, matrix, text):
    from .model import TextStyle

    style = one.style or TextStyle()
    points = [place.apply(matrix, *p) for p in one.points] if matrix is not None else list(one.points)
    if not points:
        return []
    angle = one.angle + (_turn_of(matrix) if matrix is not None else 0)
    if one.kind == "text" or len(points) < 2:
        return written(one, text, *standing(style, angle, one.upright and matrix is not None, points[0])) if text else []
    return _box_shapes(one, matrix, text, style, points, angle)


def standing(style, angle, upright_too, at):
    """(style, x, y, angle) of a text at `at`: turned by 180 degrees about its place where it would stand on its head.
    (What it is aligned to stays: a text that began at its place and ran to the left then runs to the right of it.
    KiCad 10 prints it so, for every side, turn and alignment.)"""
    return style, at[0], at[1], upright(angle) if upright_too else angle % 360


def _box_shapes(one, matrix, text, style, points, angle):
    """A text box: its edge and the text in its corner."""
    if len(points) == 2 and matrix is not None:
        (x1, y1), (x2, y2) = one.points
        points = [place.apply(matrix, *p) for p in ((x1, y1), (x2, y1), (x2, y2), (x1, y2))]
    elif len(points) == 2:
        (x1, y1), (x2, y2) = points
        points = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
    out = [Shape(_closed(points), max(0, one.width) // 2)] if one.border else []
    if not text:
        return out
    # the box in the text's own frame
    c, s = place.cos_sin(angle)
    us, vs = [x * c - y * s for x, y in points], [x * s + y * c for x, y in points]
    margins = one.margins or [one.width // 2 + int(0.75 * style.height)] * 4
    left, right, top, bottom = min(us) + margins[0], max(us) - margins[2], min(vs) + margins[1], max(vs) - margins[3]
    side = style.justify
    if style.mirror:
        side = {"left": "right", "right": "left"}.get(side, side)
    u = left if side == "left" else right if side == "right" else (left + right) / 2
    v = top if style.vertical == "top" else bottom if style.vertical == "bottom" else (top + bottom) / 2
    return out + written(one, text, style, round(u * c + v * s), round(v * c - u * s), angle)


def _turn_of(matrix):
    return math.degrees(math.atan2(-matrix[1], matrix[0]))


def upright(angle):
    """The angle, turned round where a text would stand on its head (see standing())."""
    angle %= 360
    return (angle + 180) % 360 if 90 < angle <= 270 else angle


def shown_text(text, board=None, footprint=None, layer=""):
    """The text with its variables filled in (textvars.expand()): ${REFERENCE}, a field's name, the board's own ones."""
    if "${" not in text:
        return text
    from . import model, textvars

    return textvars.expand(text, model.Design(board=board, name="${PROJECTNAME}") if board is not None else None, footprint, layer)


# -------------------------------------------------------------------------------------------- thing by thing
class Neighbours:
    """The vias and pads with a hole that touch each other, net by net: also there a via or pad that drops its unused rings
    keeps its ring. (Measured with KiCad 10: a via counts for every neighbour; a pad only when it is on that layer in any
    case, or when the neighbour is a via.)"""

    def __init__(self, board):
        self.board, self.copper, self.nets = board, board.copper, None

    def _made(self):
        self.nets = {}
        for via in self.board.vias:
            if via.net:
                self.nets.setdefault(via.net, []).append((via, None, via.x, via.y, via.size // 2 + 1))
        for footprint in self.board.footprints:
            for pad in footprint.pads:
                if pad.net and pad.drill > 0:
                    x, y = place.pad_position(footprint, pad)
                    reach = pad.width + pad.height + abs(pad.offset_x) + abs(pad.offset_y)
                    self.nets.setdefault(pad.net, []).append((pad, footprint, x, y, reach))

    def touch(self, thing, layer, shapes):
        """Whether `thing`, whose copper would be `shapes`, has such a neighbour on this layer."""
        if self.nets is None:
            self._made()
        there = self.nets.get(thing.net, ()) if thing.net else ()
        if len(there) < 2:
            return False
        is_via = not hasattr(thing, "number")
        x1, y1, x2, y2 = join_boxes(one.bounds for one in shapes)
        for one, footprint, x, y, reach in there:
            if one is thing or not (x1 - reach <= x <= x2 + reach and y1 - reach <= y <= y2 + reach):
                continue
            if footprint is None:
                on, theirs = place.via_layers(one, self.copper), [_via_shape(one, layer)]
            elif is_via or not one.unused_layers:
                on = place.expand_layers(one.layers, self.copper)
                theirs = pad_shapes(one, place.pad_matrix(footprint, one), layer=layer) if has_copper(one) else []
            else:
                continue
            # (1 nm less: two rings that only meet in a point do not count)
            if layer in on and any(geom.touches(a, b.grown(-1) if b.radius else b) for a in shapes for b in theirs):
                return True
        return False


def join_boxes(boxes):
    boxes = list(boxes)
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


class _Ends:
    """Where the tracks of a net end, and what pours it has: which rings of a via or pad that drops its unused ones stay."""

    def __init__(self, board):
        self.tracks, self.zones, self.near = {}, {}, Neighbours(board)
        for one in board.tracks:
            self.tracks.setdefault((one.layer, one.net), []).append(one)
        for one in board.zones:
            if one.net and not one.keepout:
                for layer in one.layers:
                    self.zones.setdefault((layer, one.net), []).append(one)

    def used(self, layer, net, shapes):
        if not net:
            return False
        for one in self.tracks.get((layer, net), ()):
            half = one.width // 2
            for x, y in ((one.x1, one.y1), (one.x2, one.y2)):
                end = Shape(((x, y),), half)
                if any(geom.touches(end, shape) for shape in shapes):
                    return True
        x, y = shapes[0].points[0]
        return any(
            geom.contains(Shape(polygon[0], 0, True), x, y)
            for zone in self.zones.get((layer, net), ()) for polygon in zone.outline if len(polygon[0]) > 2
        )


def _rings(thing, layers, copper, shapes, ends):
    """The copper layers of `layers` on which a pad or via with a hole has its ring."""
    if not thing.unused_layers or ends is None:
        return layers
    keep = []
    for layer in layers:
        end = layer in (layers[0], layers[-1])
        if (end and thing.unused_layers == "keep_ends") or ends.used(layer, thing.net, shapes) or ends.near.touch(thing, layer, shapes):
            keep.append(layer)
    return keep


def _bare(one, shapes, board):
    """The openings in the solder mask over a track or drawing on outer copper that is to be free of it."""
    if not one.mask or not one.layer in ("F.Cu", "B.Cu"):
        return []
    margin = board.mask_margin if board is not None else 0
    return [Item(one.uid, one.net, "graphic", shape.grown(margin), None, one, one.layer[0] + ".Mask") for shape in shapes]


def of_track(one, error=geom.ARC_ERROR, board=None):
    if one.mid:
        kind, shape = "arc", Shape(geom.arc_points((one.x1, one.y1), one.mid, (one.x2, one.y2), error), one.width // 2)
    else:
        kind, shape = "track", geom.segment(one.x1, one.y1, one.x2, one.y2, one.width)
    return [Item(one.uid, one.net, kind, shape, None, one, one.layer)] + _bare(one, [shape], board)


def of_via(one, copper, ends=None, board=None):
    """Its rings, its hole and, where it is not covered, the openings in the solder mask."""
    span = place.via_layers(one, copper)
    shapes = {layer: _via_shape(one, layer) for layer in span}
    out = [Item(one.uid, one.net, "via", shapes[layer], None, one, layer)
           for layer in _rings(one, span, copper, [shapes[span[0]]], ends)]
    if one.drill > 0:
        out.append(Item(one.uid, one.net, "hole", geom.disc(one.x, one.y, one.drill), None, one, "holes"))
    if board is not None:
        for side, layer, mask in (("front", copper[0], "F.Mask"), ("back", copper[-1], "B.Mask")):
            if layer in span and not one.tented.get(side, side in board.tented):
                out.append(Item(one.uid, one.net, "via", shapes[layer].grown(board.mask_margin), None, one, mask))
    return out


def _via_shape(via, layer):
    for name in (layer, "Inner" if layer not in ("F.Cu", "B.Cu") else ""):
        for one in via.stack:
            if name and one.layer == name:
                return geom.disc(via.x, via.y, one.width)
    return geom.disc(via.x, via.y, via.size)


def via_shapes(via, layer):
    return [_via_shape(via, layer)]


def of_zone(one, footprint=None):
    """What was poured (`filled`), a keep-out nothing."""
    if one.keepout:
        return []
    out = []
    matrix = place.footprint_matrix(footprint) if footprint is not None else None
    for layer, polygons in one.filled.items():
        for polygon in polygons:
            if polygon and len(polygon[0]) > 2:
                shape = Shape(polygon[0], 0, True, polygon[1:])
                out.append(Item(one.uid, one.net, "zone", shape.placed(matrix) if matrix else shape, footprint, one, layer))
    return out


def of_graphic(one, copper, error=geom.ARC_ERROR, footprint=None, matrix=None, board=None, uid=None):
    if one.kind == "other" and not one.hidden:
        return _of_kept(one, copper, error, footprint, matrix, board, uid)
    if one.hidden or one.kind == "image":
        return []
    if one.layer == "Edge.Cuts":
        kind, shapes = "edge", [Shape(s.points, 0) for s in graphic_shapes(_hollow(one), matrix, error, thick=0)]
    else:
        text = shown_text(one.text, board, footprint, one.layer) if one.kind in ("text", "textbox") else None
        kind = "text" if one.kind in ("text", "textbox") else "graphic"
        shapes = graphic_shapes(one, matrix, error, text=text)
    uid = uid or one.uid
    return [
        Item(uid, one.net, kind, shape, footprint, one, layer)
        for layer in place.expand_layers(one.layer.split(","), copper) for shape in shapes
    ] + _bare(one, shapes, board)


def _of_kept(one, copper, error, footprint, matrix, board, uid):
    """A dimension, a table, an alignment mark on copper is metal like any other; on silkscreen it is printed. Other
    layers have nothing to check."""
    from . import drawings

    layers = [layer for layer in place.expand_layers(one.layer.split(","), copper) if layer.endswith((".Cu", ".SilkS"))]
    made = drawings.kept(one) if layers else None
    if made is None:
        return []
    put = (lambda p: place.apply(matrix, *p)) if matrix is not None else tuple
    shapes = [Shape([put(p) for p in points], width // 2) for width, points in made.lines]
    shapes += [Shape([put(p) for p in points], width // 2) for width, points, _dash in made.dashed]
    shapes += [Shape(_closed(geom.circle_points(*put((x, y)), r, error)), width // 2) for width, x, y, r in made.circles]
    turned = _turn_of(matrix) if matrix is not None else 0
    for text, style, x, y, angle in made.texts:
        shapes += _strokes(shown_text(text, board, footprint, one.layer), style, *put((x, y)), angle + turned)
    return [Item(uid or one.uid, "", "graphic", shape, footprint, one, layer) for layer in layers for shape in shapes]


def _hollow(one):
    """A drawing as its line only."""
    if not one.fill:
        return one
    made = one.copy()
    made.fill = ""
    return made


def of_field(one, footprint, matrix, board=None, uid=None):
    """A footprint's field as it is written on its layer."""
    if one.hidden or not one.value:
        return []
    text = shown_text(one.value, board, footprint, one.layer)
    if one.show_name:
        text = "%s: %s" % (one.name, text)
    place_of = standing(one.style, footprint.angle + one.angle, one.upright, place.apply(matrix, one.x, one.y))
    return [Item(uid or one.uid, "", "text", shape, footprint, one, one.layer) for shape in written(one, text, *place_of)]


def of_pad(pad, footprint, board, copper, ends=None, uid=None, error=geom.ARC_ERROR):
    """A pad's copper, holes, mask and paste openings."""
    uid = uid or pad_uid(footprint, pad)
    matrix = place.pad_matrix(footprint, pad)
    layers = place.expand_layers(pad.layers, copper)
    out = []
    if has_copper(pad):
        on = [layer for layer in layers if layer.endswith(".Cu") and layer in copper]
        if on:
            shapes = pad_shapes(pad, matrix, 0, error)
            if pad.drill > 0:
                on = _rings(pad, sorted(on, key=copper.index), copper, shapes, ends)
            for layer in on:
                there = shapes if on_layer(pad, layer) is pad else pad_shapes(pad, matrix, 0, error, layer)
                out += [Item(uid, pad.net, "pad", shape, footprint, pad, layer) for shape in there]
    hole = hole_shape(pad, matrix)
    if hole is not None:
        out.append(Item(uid, pad.net, "npth" if pad.kind == "npth" else "hole", hole, footprint, pad, "holes"))
    for layer in layers:
        grow_y = None
        if layer.endswith(".Mask"):
            grow = margin_of(board, footprint, pad, "mask")
        elif layer.endswith(".Paste"):
            ratio, grow = paste_ratio_of(board, footprint, pad), margin_of(board, footprint, pad, "paste")
            grow, grow_y = grow + int(ratio * pad.width), grow + int(ratio * pad.height)
        elif layer.endswith(".SilkS"):  # (older libraries print the pad too)
            grow = 0
        else:
            continue
        for shape in pad_shapes(pad, matrix, grow, error, layer[0] + ".Cu", grow_y):
            out.append(Item(uid, pad.net, "pad", shape, footprint, pad, layer))
    return out


def of_footprint(one, board, copper, ends=None, error=geom.ARC_ERROR, texts=True):
    """Everything of a footprint but its courtyards (see courtyards())."""
    out = []
    for number, pad in enumerate(one.pads):
        out += of_pad(pad, one, board, copper, ends, pad_uid(one, pad, number), error)
    matrix = place.footprint_matrix(one)
    for number, drawn in enumerate(one.graphics):
        if drawn.layer.endswith(".CrtYd") or (not texts and drawn.kind in ("text", "textbox")):
            continue
        out += of_graphic(drawn, copper, error, one, matrix, board, drawn.uid or "%s/g%d" % (one.uid, number))
    if texts:
        for field in one.fields:
            out += of_field(field, one, matrix, board, field.uid or "%s/%s" % (one.uid, field.name))
    for zone in one.zones:
        out += of_zone(zone, one)
    return out


# ----------------------------------------------------------------------------------------------- closed lines
def join(chains, tolerance=JOIN, what=tr("The board's edge"), rule="invalid_outline"):
    """Chains of points put together to closed rings: [(points, uid)] -> ([(ring, uids)], [Problem]). A ring's first point
    is not repeated. Ends that are nearer than `tolerance` belong together."""
    rings, open_ones, problems = [], [], []
    for points, uid in chains:
        points = [p for n, p in enumerate(points) if not n or p != points[n - 1]]
        if len(points) > 2 and points[0] == points[-1]:
            rings.append((points[:-1], (uid,)))
        elif len(points) > 1:
            open_ones.append((points, uid))
    # the ends, those of one place under one number
    from .index import Grid

    grid, spots = Grid(max(tolerance * 4, 1000)), []
    joined = []

    def root(n):
        while joined[n] != n:
            joined[n] = joined[joined[n]]
            n = joined[n]
        return n

    ends = []
    for number, (points, uid) in enumerate(open_ones):
        for last in (0, 1):
            x, y = points[-last]
            mine = len(spots)
            spots.append((x, y))
            joined.append(mine)
            for other in grid.near((x, y, x, y), tolerance):
                ox, oy = spots[other]
                if (ox - x) ** 2 + (oy - y) ** 2 <= tolerance * tolerance:
                    joined[root(mine)] = root(other)
            grid.add(mine, (x, y, x, y))
            ends.append((number, last))
    meet = {}
    for n, end in enumerate(ends):
        meet.setdefault(root(n), []).append(end)
    where = {end: root(n) for n, end in enumerate(ends)}
    used = set()
    for spot, there in meet.items():
        if len(there) > 2:
            problems.append(Problem(
                trn("{what}: {n} line meets in one place; only two can.", "{what}: {n} lines meet in one place; only two can.", len(there), what=what), spots[spot],
                tuple(dict.fromkeys(open_ones[n][1] for n, _ in there)), rule))

    def follow(number, last):
        """The way from the piece's far end on: ([points], [uids], where it ends)."""
        points, uids = [], []
        while True:
            used.add(number)
            piece = open_ones[number][0] if last else open_ones[number][0][::-1]
            points += piece if not points or piece[0] != points[-1] else piece[1:]
            uids.append(open_ones[number][1])
            spot = where[number, last]
            free = [end for end in meet[spot] if end[0] not in used]
            if not free:
                return points, uids, spot
            number, end = min(free, key=lambda one: math.dist(open_ones[one[0]][0][-one[1]], points[-1]))
            last = 1 - end

    # the open ones first, from a loose end
    starts = [there[0] for there in meet.values() if len(there) == 1]
    starts += [(n, end) for n in range(len(open_ones)) for end in (0,)]
    for number, end in starts:
        if number in used:
            continue
        first = where[number, end]
        points, uids, last = follow(number, 1 - end)
        if first == last and len(points) > 2:
            if math.dist(points[0], points[-1]) < 1 or points[0] == points[-1]:
                points = points[:-1]
            rings.append((points, tuple(dict.fromkeys(uids))))
            continue
        gap = math.dist(points[0], points[-1])
        for x, y in (points[0], points[-1]):
            other = min(
                (math.dist((x, y), p) for p in (points[0], points[-1]) if p != (x, y)), default=0.0)
            problems.append(Problem(
                tr("{what} is not closed: it ends here, {distance} mm from the next end.", what=what, distance="%.3f" % (other / 1e6,)), (x, y),
                tuple(dict.fromkeys(uids)), rule, gap))
    return rings, problems


def _without_jogs(ring, least=100):
    """The ring without points that are nearer than 0.1 micrometre to the one before: two lines that miss each other by
    a nanometre make a step there, which can look like a crossing."""
    out = []
    for point in ring:
        if not out or abs(point[0] - out[-1][0]) > least or abs(point[1] - out[-1][1]) > least:
            out.append(point)
    while len(out) > 1 and abs(out[0][0] - out[-1][0]) <= least and abs(out[0][1] - out[-1][1]) <= least:
        out.pop()
    return out


def nested(rings, what=tr("The board's edge"), rule="invalid_outline", together=False):
    """Closed rings, one inside the other, as polygons: [(ring, uids)] -> ([[outer, hole, ...]], [Problem]). Rings that
    cross themselves or each other are named, and each place that is inside an odd number of them counts as board.
    `together`: two rings may cross, they are then one area (a courtyard with a mark for pin 1 at its corner)."""
    from . import poly

    rings = [(_without_jogs(ring), uids) for ring, uids in rings]
    rings = [(ring, uids) for ring, uids in rings if len(ring) > 2]
    problems = []
    found = poly.crossings([ring for ring, _ in rings])
    joined = sorted({number for one, two, _spot in found for number in (one, two) if one != two}) if together else []
    if together:
        found = [(one, two, spot) for one, two, spot in found if one == two]
    for one, two, spot in found[:20]:
        text = tr("{what} crosses itself.", what=what) if one == two else tr("{what}: two closed lines cross.", what=what)
        problems.append(Problem(text, spot, tuple(dict.fromkeys(rings[one][1] + rings[two][1])), rule))
    polygons = poly.clean([ring for ring, _ in rings], "odd")
    for number in joined:
        polygons = poly.union(polygons, poly.clean([rings[number][0]], "odd"))
    return polygons, problems


def _edge_chains(board, error):
    chains = []
    for one in board.graphics:
        if one.layer == "Edge.Cuts":
            chains += [(shape.points, one.uid) for shape in graphic_shapes(_hollow(one), None, error, 0)
                       if one.kind not in ("text", "textbox")]
    for footprint in board.footprints:
        matrix = None
        for number, one in enumerate(footprint.graphics):
            if one.layer == "Edge.Cuts" and one.kind not in ("text", "textbox"):
                matrix = matrix or place.footprint_matrix(footprint)
                uid = one.uid or "%s/g%d" % (footprint.uid, number)
                chains += [(shape.points, uid) for shape in graphic_shapes(_hollow(one), matrix, error, 0)]
    return chains


def outline(board, tolerance=JOIN, error=geom.ARC_ERROR):
    """The board's edge: (polygons, problems). Each polygon is [outer ring, cut-out, ...]; no polygon and a problem in
    words where there is no closed line."""
    chains = _edge_chains(board, error)
    if not chains:
        return [], [Problem(tr("The board has no edge: nothing is drawn on the layer Edge.Cuts."), (0, 0))]
    rings, problems = join(chains, tolerance)
    polygons, more = nested(rings)
    return polygons, problems + more


def edges(board, error=geom.ARC_ERROR, layers=("Edge.Cuts",)):
    """The lines of the board's edge, one Item each, without their width (`layers`: "Margin" too where that counts)."""
    copper = board.copper
    out = []
    for one in board.graphics:
        if one.layer in layers and one.kind not in ("text", "textbox"):
            out += of_graphic(one, copper, error)
    for footprint in board.footprints:
        for number, one in enumerate(footprint.graphics):
            if one.layer in layers and one.kind not in ("text", "textbox"):
                out += of_graphic(one, copper, error, footprint, place.footprint_matrix(footprint), board,
                                  one.uid or "%s/g%d" % (footprint.uid, number))
    return out


def courtyard(footprint, side="front", tolerance=JOIN, error=geom.ARC_ERROR):
    """The closed area(s) a footprint wants for itself on one side: (polygons, problems)."""
    layer = "F.CrtYd" if side == "front" else "B.CrtYd"
    matrix = place.footprint_matrix(footprint)
    chains = []
    for number, one in enumerate(footprint.graphics):
        if one.layer == layer:
            uid = one.uid or "%s/g%d" % (footprint.uid, number)
            chains += [(shape.points, uid) for shape in graphic_shapes(_hollow(one), matrix, error, 0)]
    if not chains:
        return [], []
    name = getattr(footprint, "reference", "") or footprint.name
    what = tr("The courtyard of {part}", part=name) if name else tr("The courtyard of a footprint")
    rings, problems = join(chains, tolerance, what, "malformed_courtyard")
    polygons, more = nested(rings, what, "malformed_courtyard", True)
    return polygons, problems + more


def courtyards(board, layer=None):
    """[Item] of kind "courtyard" of all footprints ("F.CrtYd", "B.CrtYd" or both), and the problems."""
    out, problems = [], []
    for one in board.footprints:
        for side, name in (("front", "F.CrtYd"), ("back", "B.CrtYd")):
            if layer in (None, name):
                polygons, more = courtyard(one, side)
                problems += more
                out += [Item(one.uid, "", "courtyard", geom.area(polygon), one, one, name) for polygon in polygons]
    return out, problems


# ----------------------------------------------------------------------------------------------- the whole board
def everything(board, error=geom.ARC_ERROR, texts=True):
    """Every Item of the board but the courtyards, in the board's order."""
    copper, ends, out = board.copper, _Ends(board), []
    for one in board.footprints:
        out += of_footprint(one, board, copper, ends, error, texts)
    for one in board.tracks:
        out += of_track(one, error, board)
    for one in board.vias:
        out += of_via(one, copper, ends, board)
    for one in board.zones:
        out += of_zone(one)
    for one in board.graphics:
        if texts or one.kind not in ("text", "textbox"):
            out += of_graphic(one, copper, error, board=board)
    return out


def on(board, layer, error=geom.ARC_ERROR):
    """What is on one layer ("F.Cu", "F.Mask", "F.SilkS", "Edge.Cuts", "holes"; "F.CrtYd": closed areas)."""
    if layer.endswith(".CrtYd"):
        return courtyards(board, layer)[0]
    return [one for one in everything(board, error) if one.layer == layer]


def copper(board, layer, error=geom.ARC_ERROR):
    return on(board, layer, error)


def holes(board):
    """The holes, vias' and pads': `kind` "hole" (plated) or "npth"."""
    copper_layers, out = board.copper, []
    for one in board.footprints:
        for number, pad in enumerate(one.pads):
            shape = hole_shape(pad, place.pad_matrix(one, pad)) if pad.drill > 0 else None
            if shape is not None:
                out.append(Item(pad_uid(one, pad, number), pad.net, "npth" if pad.kind == "npth" else "hole", shape,
                                one, pad, "holes"))
    for one in board.vias:
        out += [item for item in of_via(one, copper_layers) if item.layer == "holes"]
    return out


class Items:
    """The board's Items, kept and found by place. Tell it what was changed: update(thing), remove(uid); a change of the
    layers, or of everything (undo), needs a new one. `texts`: with the texts that are not on copper. `zones`: with what is
    poured."""

    def __init__(self, board, error=geom.ARC_ERROR, texts=False, zones=True):
        self.board, self.error, self.texts = board, error, texts
        self.copper = board.copper
        self._ends = _Ends(board)
        self._layers = {}  # layer -> Grid of numbers
        self._items = {}  # number -> Item
        self._of = {}  # uid of the footprint, track, via, zone or drawing -> [numbers]
        self._next = 0
        for one in board.footprints:
            self._put(one.uid, self._footprint(one))
        for one in board.tracks:
            self._put(one.uid, of_track(one, error, board))
        for one in board.vias:
            self._put(one.uid, of_via(one, self.copper, self._ends, board))
        self._zones = zones
        if zones:
            for one in board.zones:
                self._put(one.uid, of_zone(one))
        for one in board.graphics:
            self._put(one.uid, self._graphic(one))

    def _footprint(self, one):
        made = of_footprint(one, self.board, self.copper, self._ends, self.error, True) if self.texts else [
            item for item in of_footprint(one, self.board, self.copper, self._ends, self.error, _copper_text(one))
            if item.kind != "text" or item.layer.endswith(".Cu")]
        return made

    def _graphic(self, one):
        if one.kind in ("text", "textbox") and not self.texts and not one.layer.endswith(".Cu"):
            return []
        return of_graphic(one, self.copper, self.error, board=self.board)

    def _put(self, uid, made):
        numbers = self._of.setdefault(uid, [])
        for item in made:
            number = self._next
            self._next += 1
            self._items[number] = item
            grid = self._layers.get(item.layer)
            if grid is None:
                from .index import Grid

                grid = self._layers[item.layer] = Grid(1_000_000)
            grid.add(number, item.shape.bounds)
            numbers.append(number)

    def remove(self, uid):
        """The footprint, track, via, zone or drawing with this uid is gone."""
        for number in self._of.pop(uid, ()):
            item = self._items.pop(number)
            self._layers[item.layer].remove(number)

    def update(self, thing):
        """The footprint, track, via, zone or drawing is new, was moved or changed."""
        from . import model

        self.remove(thing.uid)
        if isinstance(thing, model.BoardFootprint):
            made = self._footprint(thing)
        elif isinstance(thing, model.Track):
            made = of_track(thing, self.error, self.board)
        elif isinstance(thing, model.Via):
            made = of_via(thing, self.copper, _Ends(self.board) if thing.unused_layers else None, self.board)
        elif isinstance(thing, model.Zone):
            made = of_zone(thing)
        else:
            made = self._graphic(thing)
        self._put(thing.uid, made)

    def of(self, uid):
        """The Items of a footprint, track, via, zone or drawing."""
        return [self._items[number] for number in self._of.get(uid, ())]

    def on(self, layer):
        grid = self._layers.get(layer)
        return [self._items[number] for number in grid] if grid else []

    def layers(self):
        return [layer for layer, grid in self._layers.items() if len(grid)]

    def near(self, layer, bounds, margin=0):
        """The Items on the layer (a copper layer, "holes", "Edge.Cuts"...) whose boxes touch the bounds."""
        grid = self._layers.get(layer)
        if not grid:
            return []
        return [self._items[number] for number in sorted(grid.near(bounds, margin))]

    def at(self, layer, x, y, reach=0):
        """The Items there: what a click hits."""
        spot = Shape(((x, y),), reach)
        return [one for one in self.near(layer, spot.bounds) if geom.touches(one.shape, spot)]


def _copper_text(footprint):
    return any(one.layer.endswith(".Cu") for one in footprint.fields if not one.hidden) or any(
        one.kind in ("text", "textbox") and one.layer.endswith(".Cu") for one in footprint.graphics)
