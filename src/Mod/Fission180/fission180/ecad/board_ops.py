# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is done to a board: placing, moving, flipping, tracks, vias, the outline, zones, layers. The board editor and the
AI tools call the same functions.

Each takes a model.Design (or what it says), changes it and returns the uids of what it changed or made. A refusal is
a BoardError: its text is for the person, and nothing was changed then. Lengths are nm, y is down, angles are
counter-clockwise as seen from above. Who calls it opens the undo step (electronics.edit).

What a turned-over footprint holds (seen in KiCad's own files): its pads and drawings mirrored up <-> down in the
footprint's own frame, their layers on the other side; its 3D shapes unchanged."""

import fnmatch
import math
from dataclasses import fields

from . import model, place
from .finding import big
from .units import MM, angle as tidy
from ..i18n import tjoin, tr, trn

EDGE = "Edge.Cuts"
KINDS = ("footprint", "track", "via", "zone", "graphic")


class BoardError(ValueError):
    """A refusal, in words for the person."""


# ------------------------------------------------------------------------------------------------- finding things
def lists(board):
    return (("footprint", board.footprints), ("track", board.tracks), ("via", board.vias), ("zone", board.zones),
            ("graphic", board.graphics))


def everything(board):
    """(kind, thing) of all that lies on the board."""
    for kind, those in lists(board):
        for one in those:
            yield kind, one


def table(board):
    """{uid: (kind, thing)}. A drawing without a uid gets one here."""
    out = {}
    for kind, one in everything(board):
        if not one.uid:
            one.uid = model.new_uid()
        out[one.uid] = (kind, one)
    return out


def find(design, uid):
    """(kind, thing); a BoardError when it is not there."""
    for kind, one in everything(design.board):
        if one.uid == uid:
            return kind, one
    raise BoardError(tr("There is nothing with the id {uid} on the board.", uid=uid))


def named(design, uids):
    """[(kind, thing)] of the uids, each once, in their order."""
    if isinstance(uids, str):
        uids = [uids]
    known, out, seen = table(design.board), [], set()
    for uid in uids:
        if uid not in known:
            raise BoardError(tr("There is nothing with the id {uid} on the board.", uid=uid))
        if uid not in seen:
            seen.add(uid)
            out.append(known[uid])
    return out


def footprint(design, name):
    """The footprint with that reference ("R1") or uid."""
    for one in design.board.footprints:
        if one.uid == name or one.reference == name:
            return one
    raise BoardError(tr("There is no part {name} on the board.", name=name))


def title(kind, thing):
    """How a thing is called in a sentence."""
    if kind == "footprint":
        return thing.reference or thing.name or tr("the part", about="a part on a circuit board")
    if kind == "zone":
        if thing.keepout is not None:
            return tr("the keep-out area")
        name = thing.name or thing.net
        return tr("the pour {name}", name=name) if name else tr("the pour without a net")
    return {"track": tr("the trace"), "via": tr("the via"), "graphic": tr("the drawing")}[kind]


_LOCKED = {
    "changed": lambda n, things: trn(
        "{things} is locked, so nothing was changed. Unlock it first.", "{things} are locked, so nothing was changed. Unlock them first.", n, things=things),
    "moved": lambda n, things: trn(
        "{things} is locked, so nothing was moved. Unlock it first.", "{things} are locked, so nothing was moved. Unlock them first.", n, things=things),
    "turned": lambda n, things: trn(
        "{things} is locked, so nothing was turned. Unlock it first.", "{things} are locked, so nothing was turned. Unlock them first.", n, things=things),
    "flipped": lambda n, things: trn(
        "{things} is locked, so nothing was flipped. Unlock it first.", "{things} are locked, so nothing was flipped. Unlock them first.", n, things=things),
    "deleted": lambda n, things: trn(
        "{things} is locked, so nothing was deleted. Unlock it first.", "{things} are locked, so nothing was deleted. Unlock them first.", n, things=things),
    "split": lambda n, things: trn(
        "{things} is locked, so nothing was split. Unlock it first.", "{things} are locked, so nothing was split. Unlock them first.", n, things=things),
    "replaced": lambda n, things: trn(
        "{things} is locked, so nothing was replaced. Unlock it first.", "{things} are locked, so nothing was replaced. Unlock them first.", n, things=things),
    "cut": lambda n, things: trn(
        "{things} is locked, so nothing was cut. Unlock it first.", "{things} are locked, so nothing was cut. Unlock them first.", n, things=things),
}


def _unlocked(found, what="changed"):
    held = [title(k, t) for k, t in found if getattr(t, "locked", False)]
    if held:
        raise BoardError(_LOCKED[what](len(held), big(_and(held)) if held[0][:4] == "the " else _and(held)))


def _and(names):
    names = list(dict.fromkeys(names))
    if len(names) > 4:
        return tr("{names} and {count} more", names=tjoin(", ", names[:3]), count="%d" % (len(names) - 3))
    return names[0] if len(names) == 1 else tr("{names} and {last}", names=tjoin(", ", names[:-1]), last=names[-1])


def symbol_uid(design, fp):
    """The uid of the schematic's symbol that this footprint stands for, or "" (a part that is only on the board)."""
    last = fp.path.rsplit("/", 1)[-1] if fp.path else ""
    if last:
        for sheet in design.schematic.sheets.values():
            for one in sheet.symbols:
                if one.uid == last:
                    return last
    return ""


def stale(design):
    """The copper changed: what the pours hold is of the board before."""
    for zone in design.board.zones:
        if zone.keepout is None:
            zone.fresh = False


def need_layer(board, layer, copper=False):
    if copper and layer not in board.copper:
        raise BoardError(tr("{layer} is no copper layer of this board (it has {layers}).", layer=layer or '""', layers=", ".join(board.copper)))
    if not copper and board.layers and layer not in [one.name for one in board.layers]:
        raise BoardError(tr("This board has no layer {layer}.", layer=layer))
    return layer


# -------------------------------------------------------------------------------------------------- mirrored, turned
def opposite(layer, copper):
    """The layer on the other side, inner copper counted from the other face: In1 of four layers becomes In2."""
    if layer in copper:
        return copper[len(copper) - 1 - copper.index(layer)]
    return place.other_side(layer)


def _flip_text(graphic, axis):
    """axis "x": mirrored up <-> down (about a level line), "y": left <-> right."""
    graphic.angle = tidy((180 if axis == "x" else 0) - graphic.angle)
    if graphic.style is None:
        graphic.style = model.TextStyle()
    graphic.style.mirror = not graphic.style.mirror


def _mirror_graphic(one, axis, centre=0):
    if axis == "x":
        one.points = [(x, 2 * centre - y) for x, y in one.points]
    else:
        one.points = [(2 * centre - x, y) for x, y in one.points]
    if one.kind in ("text", "textbox"):
        _flip_text(one, axis)


def _mirror_zone(zone, axis, centre=0):
    def at(p):
        return (p[0], 2 * centre - p[1]) if axis == "x" else (2 * centre - p[0], p[1])

    zone.outline = [[[at(p) for p in ring] for ring in poly] for poly in zone.outline]
    zone.filled, zone.fresh = {}, False


_CORNERS = {"top_left": "bottom_left", "bottom_left": "top_left", "top_right": "bottom_right", "bottom_right": "top_right"}
_COPPER = [one.name for one in fields(model.PadLayer) if one.name not in ("layer", "extra")]


def _mirror_copper(one):
    """A pad's shape (or that of one of its layers) upside down."""
    one.offset_y = -one.offset_y
    one.delta_y = -one.delta_y  # (the difference of the upper and the lower edge)
    one.chamfers = [_CORNERS.get(name, name) for name in one.chamfers]
    for drawing in one.primitives:
        _mirror_graphic(drawing, "x")


def _stack_over(pad, copper):
    """A pad whose copper is not the same on all layers: what was on the back is on the front now. The pad itself has the front's."""
    if not pad.stack:
        return
    back = next((one for one in pad.stack if one.layer == "B.Cu"), None)
    if back is None:
        back = model.PadLayer(layer="B.Cu", **{name: getattr(pad, name) for name in _COPPER})
        pad.stack.append(back)
    else:
        for name in _COPPER:
            mine, other = getattr(pad, name), getattr(back, name)
            setattr(pad, name, other)
            setattr(back, name, mine)
    for one in pad.stack:
        if one is not back and one.layer.endswith(".Cu"):
            one.layer = opposite(one.layer, copper)


def _via_over(via, copper):
    """Its solder mask and the rings that differ by layer go to the other side (`via.size` is the front's)."""
    via.tented = {{"front": "back", "back": "front"}.get(side, side): value for side, value in via.tented.items()}
    if not via.stack:
        return
    back = next((one for one in via.stack if one.layer == "B.Cu"), None)
    if back is None:
        via.stack.append(model.PadLayer(layer="B.Cu", width=via.size, height=via.size))
    else:
        via.size, back.width, back.height = back.width, via.size, via.size
    for one in via.stack:
        if one.layer not in ("B.Cu", "Inner"):
            one.layer = opposite(one.layer, copper)


def turn_over(fp, copper):
    """A footprint's own contents turned over (see the module's text); its side changes, place and angle do not."""
    for pad in fp.pads:
        pad.y, pad.angle = -pad.y, tidy(-pad.angle)
        for one in [pad] + pad.stack:
            _mirror_copper(one)
        _stack_over(pad, copper)
        pad.layers = [opposite(one, copper) for one in pad.layers]
    for one in fp.graphics:
        _mirror_graphic(one, "x")
        one.layer = opposite(one.layer, copper)
    for one in fp.fields:
        one.y = -one.y
        _flip_text(one, "x")
        one.layer = opposite(one.layer, copper)
        if one.angle == 180 and one.upright:
            one.angle = 0  # (never upside down: the same picture)
    for zone in fp.zones:
        _mirror_zone(zone, "x")
        zone.layers = [opposite(one, copper) for one in zone.layers]
    fp.private_layers = [opposite(one, copper) for one in fp.private_layers]
    fp.side = "back" if fp.side == "front" else "front"


def _shift_zone(zone, matrix):
    zone.outline = [[[place.apply(matrix, *p) for p in ring] for ring in poly] for poly in zone.outline]
    zone.filled = {
        layer: [[[place.apply(matrix, *p) for p in ring] for ring in poly] for poly in polygons]
        for layer, polygons in zone.filled.items()
    }
    zone.fresh = False


def _apply(kind, thing, matrix, degrees):
    """The thing through a matrix that only moves and turns (by `degrees`)."""
    if kind == "footprint":
        thing.x, thing.y = place.apply(matrix, thing.x, thing.y)
        thing.angle = tidy(thing.angle + degrees)
    elif kind == "track":
        thing.x1, thing.y1 = place.apply(matrix, thing.x1, thing.y1)
        thing.x2, thing.y2 = place.apply(matrix, thing.x2, thing.y2)
        if thing.mid:
            thing.mid = list(place.apply(matrix, *thing.mid))
    elif kind == "via":
        thing.x, thing.y = place.apply(matrix, thing.x, thing.y)
    elif kind == "zone":
        _shift_zone(thing, matrix)
    else:
        if thing.kind == "rect" and degrees % 90 and len(thing.points) == 2:
            (ax, ay), (bx, by) = thing.points  # a tilted rectangle is a closed area with four corners
            thing.kind, thing.points = "poly", [(ax, ay), (bx, ay), (bx, by), (ax, by)]
        if thing.kind == "other":
            from . import dimension

            dimension.put(thing, matrix, degrees)
        thing.points = [place.apply(matrix, *p) for p in thing.points]
        if thing.kind in ("text", "textbox"):
            thing.angle = tidy(thing.angle + degrees)


# --------------------------------------------------------------------------------------------- what hangs on a part
def pad_layers(pad, copper):
    return [one for one in place.expand_layers(pad.layers, copper) if one in copper]


def _corners(pad):
    """Half width and height of the pad's copper (a custom pad: of all its pieces) about (offset): a box."""
    hw, hh = pad.width / 2, pad.height / 2
    if pad.shape == "trapezoid":
        hw, hh = hw + abs(pad.delta_y) / 2, hh + abs(pad.delta_x) / 2
    x1, y1, x2, y2 = pad.offset_x - hw, pad.offset_y - hh, pad.offset_x + hw, pad.offset_y + hh
    for one in pad.primitives:
        box = graphic_box(one)
        if box:
            x1, y1, x2, y2 = min(x1, box[0]), min(y1, box[1]), max(x2, box[2]), max(y2, box[3])
    if pad.drill and pad.kind == "npth":
        r, s = pad.drill / 2, (pad.drill_height or pad.drill) / 2
        x1, y1, x2, y2 = min(x1, -r), min(y1, -s), max(x2, r), max(y2, s)
    return x1, y1, x2, y2


def in_pad(fp, pad, x, y, margin=0):
    """Whether the board point is on the pad (within `margin` of it)."""
    a, b, c, d, e, f = place.pad_matrix(fp, pad)
    x, y = x - e, y - f
    x, y = a * x + b * y, c * x + d * y  # (a turn: its inverse is its transpose)
    x1, y1, x2, y2 = _corners(pad)
    if not (x1 - margin <= x <= x2 + margin and y1 - margin <= y <= y2 + margin):
        return False
    if pad.shape in ("circle", "oval"):
        r = min(pad.width, pad.height) / 2 + margin if pad.shape == "oval" else pad.width / 2 + margin
        hx, hy = max(0, pad.width / 2 + margin - r), max(0, pad.height / 2 + margin - r) if pad.shape == "oval" else 0
        px, py = x - pad.offset_x, y - pad.offset_y
        return math.hypot(max(0, abs(px) - hx), max(0, abs(py) - hy)) <= r
    return True


def followers(design, uids):
    """[(a track's uid, 1 or 2)]: what `follow` of move() and turn() takes, for a part that is carried in many small
    steps: these ends come along the whole way, not those it passes over."""
    return [(track.uid, end) for track, end in _followers(design, named(design, uids))]


def _followers(design, found):
    """[(track, 1 or 2)]: the ends of other tracks that sit on what is about to move, and move along with it."""
    board, moved = design.board, {id(t) for _k, t in found}
    copper = board.copper
    pads, spots, links = [], [], set()
    for kind, thing in found:
        if kind == "footprint":
            box = footprint_box(thing, texts=False)
            by_net = {}
            for pad in thing.pads:
                if pad.kind != "npth":
                    by_net.setdefault(pad.net, []).append((pad, set(pad_layers(pad, copper))))
            pads.append((box, by_net, thing))
        elif kind == "via":
            spots.append((thing.x, thing.y, thing.size / 2, set(place.via_layers(thing, copper))))
        elif kind == "track":
            links |= {(thing.x1, thing.y1, thing.layer), (thing.x2, thing.y2, thing.layer)}
    out = []
    for track in board.tracks:
        if id(track) in moved or track.locked:
            continue
        for end, x, y in ((1, track.x1, track.y1), (2, track.x2, track.y2)):
            hit = (x, y, track.layer) in links or any(
                track.layer in layers and math.hypot(x - vx, y - vy) <= r for vx, vy, r, layers in spots)
            for box, those, fp in pads if not hit else ():
                if not (box and box[0] <= x <= box[2] and box[1] <= y <= box[3]):
                    continue
                if any(track.layer in layers and in_pad(fp, pad, x, y) for pad, layers in those.get(track.net, ())):
                    hit = True
                    break
            if hit:
                out.append((track, end))
    return out


def _with_followers(design, found, matrix, follow=True):
    """`follow`: True, or what followers() gave: then a track that has no length for the moment stays (drop_points())."""
    changed, given = [], follow is not True
    if given:
        wanted = {uid for uid, _end in follow}
        there = {track.uid: track for track in design.board.tracks if track.uid in wanted}
        follow = [(there[uid], end) for uid, end in follow if uid in there]
    for track, end in follow if given else _followers(design, found):
        if end == 1:
            track.x1, track.y1 = place.apply(matrix, track.x1, track.y1)
        else:
            track.x2, track.y2 = place.apply(matrix, track.x2, track.y2)
        track.mid = None if track.mid and not _arc_ok(track) else track.mid
        changed.append(track.uid)
    if given:
        return changed
    drop_points(design.board)
    left = {track.uid for track in design.board.tracks}
    return [uid for uid in changed if uid in left]


def _arc_ok(track):
    return arc_circle((track.x1, track.y1), track.mid, (track.x2, track.y2)) is not None


def drop_points(board):
    """Takes away tracks without a length."""
    if any(t.x1 == t.x2 and t.y1 == t.y2 and not t.mid for t in board.tracks):
        board.tracks = [t for t in board.tracks if (t.x1, t.y1) != (t.x2, t.y2) or t.mid]


# -------------------------------------------------------------------------------------------- placing, moving, turning
def on_board(design, found):
    """A library footprint (a model.Footprint, its id, or a model.Part or its name) as a BoardFootprint at (0, 0)."""
    if isinstance(found, str):
        lib = design.library
        part = next((p for p in lib.parts if p.name == found), None)
        fid = part.footprint if part else found
        found = next((f for f in lib.footprints if f.id == fid or f.name == fid), None)
        if found is None:
            raise BoardError(tr("There is no footprint {footprint} in this design's library.", footprint=fid))
    made = model.BoardFootprint.from_dict(found.to_dict())
    made.uid = model.new_uid()
    for one in list(made.pads) + list(made.graphics) + list(made.fields):
        one.uid = model.new_uid()
    for zone in made.zones:
        zone.uid = model.new_uid()
    return made


def place_footprint(design, found, x, y, angle=0, side="front", reference="", value="", path="", nets=None):
    """Puts a footprint on the board; `nets`: {pad number: net}. -> [its uid]"""
    fp = on_board(design, found)
    fp.x, fp.y, fp.path = int(x), int(y), path
    if side == "back":
        turn_over(fp, design.board.copper)
    elif side != "front":
        raise BoardError(tr("A part is on the front or on the back."))
    fp.angle = tidy(angle)
    if reference or not fp.reference:
        model.set_field(fp, "Reference", reference or free_reference(design, "U"))
    if value:
        model.set_field(fp, "Value", value)
    for pad in fp.pads:
        if nets and pad.number in nets:
            pad.net = nets[pad.number]
            add_net(design, pad.net)
    design.board.footprints.append(fp)
    stale(design)
    return [fp.uid]


def free_reference(design, letters):
    used = {one.reference for one in design.board.footprints}
    n = 1
    while "%s%d" % (letters, n) in used:
        n += 1
    return "%s%d" % (letters, n)


def move(design, uids, dx, dy, follow=True):
    """By (dx, dy); with `follow` the ends of other tracks on it come along (they stretch)."""
    found = named(design, uids)
    _unlocked(found, "moved")
    _outline_free(design, found)
    matrix = (1, 0, 0, 1, int(dx), int(dy))
    more = _with_followers(design, found, matrix, follow) if follow else []
    for kind, thing in found:
        _apply(kind, thing, matrix, 0)
    stale(design)
    return [t.uid for _k, t in found] + more


def move_to(design, uid, x, y, angle=None, side=None, follow=True):
    """A part (or via, text) to an exact place, and turned and on a side when these are given."""
    kind, thing = named(design, [uid])[0]
    if side and kind == "footprint" and side != thing.side:
        flip(design, [uid])
    at = place_of(kind, thing)
    changed = move(design, [uid], x - at[0], y - at[1], follow)
    if angle is not None and kind == "footprint" and tidy(angle - thing.angle):
        changed += turn(design, [uid], angle - thing.angle, follow=follow)
    return list(dict.fromkeys(changed))


def place_of(kind, thing):
    """The point a thing is held at."""
    if kind in ("footprint", "via"):
        return thing.x, thing.y
    if kind == "track":
        return thing.x1, thing.y1
    if kind == "zone":
        return tuple(thing.outline[0][0][0]) if thing.outline and thing.outline[0] else (0, 0)
    return tuple(thing.points[0]) if thing.points else (0, 0)


def centre(design, uids):
    """What a turn or a flip goes about: one thing's own place, the middle of several."""
    found = named(design, uids)
    if len(found) == 1 and found[0][0] in ("footprint", "via"):
        return place_of(*found[0])
    if len(found) == 1 and found[0][0] == "graphic" and found[0][1].kind == "text":
        return place_of(*found[0])
    box = join_boxes(thing_box(kind, thing, texts=False) for kind, thing in found)
    return (box[0] + box[2]) // 2, (box[1] + box[3]) // 2


def turn(design, uids, degrees, about=None, follow=True):
    """Counter-clockwise as seen from above."""
    found = named(design, uids)
    _unlocked(found, "turned")
    _outline_free(design, found)
    cx, cy = about or centre(design, uids)
    matrix = place.then((1, 0, 0, 1, -cx, -cy), place.turn(degrees, cx, cy))
    more = _with_followers(design, found, matrix, follow) if follow else []
    for kind, thing in found:
        _apply(kind, thing, matrix, degrees)
    stale(design)
    return [t.uid for _k, t in found] + more


def flip(design, uids, about=None):
    """To the other side of the board, turned over like a page (left <-> right). Tracks that hang on a part stay where
    they are: their layer has no copper of it any more."""
    found = named(design, uids)
    _unlocked(found, "flipped")
    _outline_free(design, found)
    cx, _cy = about or centre(design, uids)
    copper = design.board.copper
    for kind, thing in found:
        if kind == "footprint":
            turn_over(thing, copper)
            thing.x, thing.angle = 2 * cx - thing.x, tidy(180 - thing.angle)
        elif kind == "track":
            thing.x1, thing.x2, thing.layer = 2 * cx - thing.x1, 2 * cx - thing.x2, opposite(thing.layer, copper)
            if thing.mid:
                thing.mid = [2 * cx - thing.mid[0], thing.mid[1]]
        elif kind == "via":
            thing.x = 2 * cx - thing.x
            thing.layers = sorted((opposite(one, copper) for one in thing.layers), key=model.copper_order)
            _via_over(thing, copper)
        elif kind == "zone":
            _mirror_zone(thing, "y", cx)
            thing.layers = [opposite(one, copper) for one in thing.layers]
        else:
            if thing.kind == "other":
                from . import dimension

                dimension.turned_over(thing, cx, opposite(thing.layer, copper))
                continue
            _mirror_graphic(thing, "y", cx)
            thing.layer = opposite(thing.layer, copper)
    stale(design)
    return [t.uid for _k, t in found]


ALIGN = ("left", "right", "top", "bottom", "middle_x", "middle_y")


def align(design, uids, how, to=None):
    """Edges or middles of the things in line with the first one's (or with the thing `to`)."""
    if how not in ALIGN:
        raise BoardError(tr("Align takes one of: {choices}.", choices=", ".join(ALIGN)))
    found = named(design, uids)
    if len(found) < 2 and to is None:
        raise BoardError(tr("Align needs two things or more."))
    base = thing_box(*(named(design, [to])[0] if to else found[0]), texts=False)
    changed = []
    for kind, thing in found:
        box, dx, dy = thing_box(kind, thing, texts=False), 0, 0
        if how == "left":
            dx = base[0] - box[0]
        elif how == "right":
            dx = base[2] - box[2]
        elif how == "top":
            dy = base[1] - box[1]
        elif how == "bottom":
            dy = base[3] - box[3]
        elif how == "middle_x":
            dx = (base[0] + base[2] - box[0] - box[2]) // 2
        else:
            dy = (base[1] + base[3] - box[1] - box[3]) // 2
        if dx or dy:
            changed += move(design, [thing.uid], dx, dy)
    return list(dict.fromkeys(changed))


def distribute(design, uids, direction="x"):
    """The same distance from middle to middle; the two outer ones stay."""
    found = named(design, uids)
    if len(found) < 3:
        raise BoardError(tr("Distribute needs three things or more."))
    i = 0 if direction == "x" else 1
    placed = []
    for kind, thing in found:
        box = thing_box(kind, thing, texts=False)
        placed.append(((box[i] + box[i + 2]) // 2, thing.uid))
    placed.sort()
    first, last, changed = placed[0][0], placed[-1][0], []
    for n, (at, uid) in enumerate(placed[1:-1], 1):
        want = first + (last - first) * n // (len(placed) - 1)
        if want != at:
            changed += move(design, [uid], want - at if i == 0 else 0, want - at if i else 0)
    return list(dict.fromkeys(changed))


def lay_out_waiting(design, uids, gap=2 * MM):
    """New parts wait to the left of the board, in columns from the top, none on another or on what is there."""
    parts = [thing for kind, thing in named(design, uids) if kind == "footprint"]
    ids = {id(p) for p in parts}
    edge = join_boxes(graphic_box(g) for g in design.board.graphics if g.layer == EDGE)
    others = join_boxes(thing_box(k, t, texts=False) for k, t in everything(design.board) if id(t) not in ids)
    box = edge or others or (0, 0, 0, 0)
    left = min(box[0], others[0]) if others else box[0]
    tall = max(box[3] - box[1], 40 * MM)
    x, y, wide = left - 2 * gap, box[1], 0
    for fp in sorted(parts, key=lambda p: natural(p.reference)):
        own = footprint_box(fp, texts=False) or (fp.x, fp.y, fp.x, fp.y)
        w, h = own[2] - own[0], own[3] - own[1]
        if y > box[1] and y + h > box[1] + tall:
            x, y, wide = x - wide - gap, box[1], 0
        fp.x, fp.y = fp.x + x - own[2], fp.y + y - own[1]
        y, wide = y + h + gap, max(wide, w)
    return [p.uid for p in parts]


def natural(text):
    """A key that sorts R2 before R10."""
    out, digits = [], ""
    for c in text + " ":
        if c.isdigit():
            digits += c
        else:
            if digits:
                out.append((1, int(digits), ""))
                digits = ""
            out.append((0, 0, c))
    return out


# --------------------------------------------------------------------------------------------------- tracks and vias
def arc_circle(p, m, q):
    """(cx, cy, r) through three points, None when they are on a line."""
    ax, ay = m[0] - p[0], m[1] - p[1]
    bx, by = q[0] - p[0], q[1] - p[1]
    d = 2 * (ax * by - ay * bx)
    if abs(d) < 1e-6 * (abs(ax) + abs(ay) + 1) * (abs(bx) + abs(by) + 1):
        return None
    aa, bb = ax * ax + ay * ay, bx * bx + by * by
    ux, uy = (by * aa - ay * bb) / d, (ax * bb - bx * aa) / d
    return p[0] + ux, p[1] + uy, math.hypot(ux, uy)


def arc_sweep(p, m, q):
    """(cx, cy, r, start, sweep) of the arc p - m - q; angles in radians as atan2 gives them (y down), sweep signed."""
    circle = arc_circle(p, m, q)
    if circle is None:
        return None
    cx, cy, r = circle
    a = math.atan2(p[1] - cy, p[0] - cx)
    b = (math.atan2(m[1] - cy, m[0] - cx) - a) % math.tau
    c = (math.atan2(q[1] - cy, q[0] - cx) - a) % math.tau or math.tau
    return cx, cy, r, a, c if b <= c else c - math.tau


def arc_points(p, m, q, error=5_000):
    """The arc as a chain that is off by at most `error`."""
    got = arc_sweep(p, m, q)
    if got is None:
        return [tuple(p), tuple(q)]
    cx, cy, r, start, sweep = got
    step = 2 * math.acos(max(0.0, 1 - min(error, r) / r)) if r > error else math.pi / 4
    n = max(2, int(math.ceil(abs(sweep) / step)))
    inner = [(round(cx + r * math.cos(start + sweep * i / n)), round(cy + r * math.sin(start + sweep * i / n)))
             for i in range(1, n)]
    return [tuple(p)] + inner + [tuple(q)]


def track_points(track, error=5_000):
    p, q = (track.x1, track.y1), (track.x2, track.y2)
    return arc_points(p, track.mid, q, error) if track.mid else [p, q]


def track_length(track):
    p, q = (track.x1, track.y1), (track.x2, track.y2)
    got = arc_sweep(p, track.mid, q) if track.mid else None
    return got[2] * abs(got[4]) if got else math.hypot(q[0] - p[0], q[1] - p[1])


def net_at(design, x, y, layer=None):
    """The net of the copper there ("" when none or without one): pads, vias, then tracks."""
    board = design.board
    copper = board.copper
    for fp in board.footprints:
        for pad in fp.pads:
            if pad.net and in_pad(fp, pad, x, y) and (layer is None or layer in pad_layers(pad, copper)):
                return pad.net
    for via in board.vias:
        if via.net and math.hypot(x - via.x, y - via.y) <= via.size / 2:
            if layer is None or layer in place.via_layers(via, copper):
                return via.net
    for track in board.tracks:
        if track.net and (layer is None or layer == track.layer) and to_track(track, x, y) <= track.width / 2:
            return track.net
    return ""


def class_of(design, net):
    """The NetClass of a net: the one that wins (the smallest priority) of those it is given to by name or pattern."""
    rules = design.rules
    known = {one.name: one for one in rules.classes}
    names = list(rules.assignments.get(net, ()))
    names += [name for pattern, name in rules.patterns if net and fnmatch.fnmatchcase(net, pattern)]
    found = [known[name] for name in names if name in known and known[name] is not rules.classes[0]]
    return min(found, key=lambda one: one.priority) if found else rules.classes[0]


def add_net(design, net):
    """The net's name is known to the board from now on."""
    if net and net not in design.board.nets:
        design.board.nets.append(net)


def add_track(design, points, layer, width=None, net=None, locked=False):
    """Tracks along the points: (x, y), or (mx, my, x, y) for an arc through (mx, my). Without a net it takes that of
    the copper at its start or end; without a width that of the net's class."""
    board = design.board
    need_layer(board, layer, copper=True)
    if len(points) < 2:
        raise BoardError(tr("A trace needs two points or more."))
    if net is None:
        net = net_at(design, *points[0][-2:], layer) or net_at(design, *points[-1][-2:], layer)
    width = int(width or class_of(design, net).track)
    if width <= 0:
        raise BoardError(tr("A trace's width is more than 0."))
    made, last = [], tuple(int(v) for v in points[0][-2:])
    for one in points[1:]:
        here = int(one[-2]), int(one[-1])
        mid = [int(one[0]), int(one[1])] if len(one) == 4 else None
        if mid and arc_circle(last, mid, here) is None:
            mid = None
        if here != last or mid:
            made.append(model.Track(*last, *here, width, layer, net, mid, locked))
        last = here
    if not made:
        raise BoardError(tr("The trace has no length."))
    board.tracks += made
    add_net(design, net)
    stale(design)
    return [one.uid for one in made]


def add_via(design, x, y, net=None, size=None, drill=None, layers=None, kind="through"):
    board = design.board
    copper = board.copper
    layers = list(layers or (copper[0], copper[-1]))
    for one in layers:
        need_layer(board, one, copper=True)
    if kind == "through" and set(layers) != {copper[0], copper[-1]}:
        raise BoardError(tr("A through via goes from {first} to {last}.", first=copper[0], last=copper[-1]))
    if net is None:
        net = net_at(design, x, y)
    cls = class_of(design, net)
    small = kind == "micro"
    size = int(size or (cls.micro_via if small else cls.via))
    drill = int(drill or (cls.micro_via_drill if small else cls.via_drill))
    if not 0 < drill < size:
        raise BoardError(tr("A via's hole is smaller than the via."))
    via = model.Via(int(x), int(y), size, drill, sorted(layers, key=model.copper_order), kind, net)
    board.vias.append(via)
    add_net(design, net)
    stale(design)
    return [via.uid]


def delete(design, uids, force=False):
    """Takes things away. A part that is in the schematic stays (`force`: not even then): it is deleted there."""
    found = named(design, uids)
    _unlocked(found, "deleted")
    _outline_free(design, found)
    if not force:
        held = [title(k, t) for k, t in found if k == "footprint" and symbol_uid(design, t)]
        if held:
            raise BoardError(trn("{parts} is in the schematic: delete it there, and the board follows.",
                                 "{parts} are in the schematic: delete them there, and the board follows.", len(held), parts=_and(held)))
    gone = {t.uid for _k, t in found}
    board = design.board
    for _kind, those in lists(board):
        if any(one.uid in gone for one in those):
            those[:] = [one for one in those if one.uid not in gone]
    for group in list(board.groups):
        group.members = [one for one in group.members if one not in gone]
        if not group.members:
            board.groups.remove(group)
    stale(design)
    return list(gone)


def split_track(design, uid, x, y):
    """A trace in two at the point of it nearest to (x, y). -> [the first half's uid (the old one), the second's]"""
    kind, track = named(design, [uid])[0]
    if kind != "track":
        raise BoardError(tr("Only a trace can be split."))
    _unlocked([(kind, track)], "split")
    x, y = nearest_on_track(track, x, y)
    if (x, y) in ((track.x1, track.y1), (track.x2, track.y2)):
        raise BoardError(tr("Click between the ends of the trace."))
    second = track.copy(fresh=True)
    if track.mid:
        cx, cy, r, start, sweep = arc_sweep((track.x1, track.y1), track.mid, (track.x2, track.y2))
        part = (math.atan2(y - cy, x - cx) - start) % math.tau
        part = part if sweep > 0 else part - math.tau

        def on(a):
            return [round(cx + r * math.cos(start + a)), round(cy + r * math.sin(start + a))]

        track.mid, second.mid = on(part / 2), on((part + sweep) / 2)
    second.x1, second.y1 = x, y
    track.x2, track.y2 = x, y
    those = design.board.tracks
    those.insert(next(i for i, t in enumerate(those) if t is track) + 1, second)
    return [track.uid, second.uid]


def nearest_on_track(track, x, y):
    if track.mid:
        got = arc_sweep((track.x1, track.y1), track.mid, (track.x2, track.y2))
        if got:
            cx, cy, r, start, sweep = got
            part = (math.atan2(y - cy, x - cx) - start) % math.tau
            part = part if sweep > 0 else part - math.tau
            if abs(part) <= abs(sweep):
                return round(cx + r * math.cos(start + part)), round(cy + r * math.sin(start + part))
            ends = ((track.x1, track.y1), (track.x2, track.y2))
            return min(ends, key=lambda p: math.hypot(p[0] - x, p[1] - y))
    return tuple(round(v) for v in _on_line(track.x1, track.y1, track.x2, track.y2, x, y))


def _on_line(ax, ay, bx, by, x, y):
    dx, dy = bx - ax, by - ay
    long = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / long)) if long else 0.0
    return ax + t * dx, ay + t * dy


def to_track(track, x, y):
    """The distance to the track's middle line."""
    px, py = nearest_on_track(track, x, y)
    return math.hypot(px - x, py - y)


def set_width(design, uids, width):
    if int(width) <= 0:
        raise BoardError(tr("A width is more than 0."))
    found = [(k, t) for k, t in named(design, uids) if k in ("track", "graphic")]
    if not found:
        raise BoardError(tr("Choose a trace or a drawn line."))
    _unlocked(found)
    for _kind, thing in found:
        thing.width = int(width)
    stale(design)
    return [t.uid for _k, t in found]


def set_via(design, uids, size=None, drill=None):
    found = [(k, t) for k, t in named(design, uids) if k == "via"]
    if not found:
        raise BoardError(tr("Choose a via."))
    _unlocked(found)
    for _kind, via in found:
        if not 0 < int(drill or via.drill) < int(size or via.size):
            raise BoardError(tr("A via's hole is smaller than the via."))
    for _kind, via in found:
        via.size, via.drill = int(size or via.size), int(drill or via.drill)
    stale(design)
    return [t.uid for _k, t in found]


def set_net(design, uids, net):
    """The net of tracks, vias and pours. A part's pads get theirs from the schematic."""
    found = named(design, uids)
    if any(k == "footprint" and symbol_uid(design, t) for k, t in found):
        raise BoardError(tr("Connections of a part are made in the schematic."))
    _unlocked(found)
    changed = []
    for kind, thing in found:
        if kind == "footprint":
            for pad in thing.pads:
                pad.net = net
        elif kind in ("track", "via", "zone"):
            thing.net = net
        elif thing.layer in design.board.copper:
            thing.net = net
        else:
            continue
        changed.append(thing.uid)
    add_net(design, net)
    stale(design)
    return changed


def set_layer(design, uids, layer):
    """Tracks, drawings and pours to a layer; a part to the side of the layer (it is flipped)."""
    board = design.board
    need_layer(board, layer)
    found = named(design, uids)
    _unlocked(found)
    if any(k in ("track", "zone") for k, _t in found):
        need_layer(board, layer, copper=True)
    changed = []
    for kind, thing in found:
        if kind in ("track", "graphic"):
            if kind == "graphic" and EDGE in (thing.layer, layer):
                _outline_free(design, [(kind, thing)], force=True)
            thing.layer = layer
        elif kind == "zone":
            thing.layers, thing.filled = [layer], {}
        elif kind == "footprint":
            side = "back" if layer.startswith("B.") else "front"
            if side == thing.side:
                continue
            flip(design, [thing.uid])
        else:
            continue
        changed.append(thing.uid)
    stale(design)
    return changed


# ------------------------------------------------------------------------------------------------------------ rip up
def rip_up(design, uids=None, net=None, all=False):
    """Traces and vias back to airwires: those named, those of a net, or all. Locked ones stay. -> what went."""
    board = design.board
    want = set([uids] if isinstance(uids, str) else uids or ())
    gone = [
        one.uid for one in list(board.tracks) + list(board.vias)
        if not one.locked and (all or (net is not None and one.net == net) or one.uid in want)
    ]
    if want and not gone:
        if any(one.uid in want for one in list(board.tracks) + list(board.vias)):
            raise BoardError(tr("The trace is locked: unlock it first."))
        raise BoardError(tr("Choose a trace or a via."))
    dead = set(gone)
    board.tracks[:] = [one for one in board.tracks if one.uid not in dead]
    board.vias[:] = [one for one in board.vias if one.uid not in dead]
    if gone:
        stale(design)
    return gone


def connected(design, uid):
    """The uids of the traces and vias from pad to pad (or to a branch) that this one is part of."""
    board = design.board
    kind, first = named(design, [uid])[0]
    if kind not in ("track", "via"):
        raise BoardError(tr("Choose a trace or a via."))
    copper, spots = board.copper, {}
    for track in board.tracks:
        if track.net == first.net:
            for p in ((track.x1, track.y1), (track.x2, track.y2)):
                spots.setdefault(p + (track.layer,), []).append(track)
    vias = {}
    for via in board.vias:
        if via.net == first.net:
            for layer in place.via_layers(via, copper):
                vias[(via.x, via.y, layer)] = via

    def on_pad(x, y, layer):
        return any(pad.net == first.net and layer in pad_layers(pad, copper) and in_pad(fp, pad, x, y)
                   for fp in board.footprints for pad in fp.pads)

    out, work = {first.uid}, [first]
    while work:
        one = work.pop()
        if isinstance(one, model.Via):
            ends = [(one.x, one.y, layer) for layer in place.via_layers(one, copper)]
            near = [t for end in ends for t in spots.get(end, ())]
            if len(near) > 2 and one is not first:
                continue
        else:
            near = []
            for end in ((one.x1, one.y1, one.layer), (one.x2, one.y2, one.layer)):
                if on_pad(*end):
                    continue
                if end in vias:
                    near.append(vias[end])
                    continue
                here = [t for t in spots.get(end, ()) if t is not one]
                if len(here) == 1:
                    near += here
        for other in near:
            if other.uid not in out:
                out.add(other.uid)
                work.append(other)
    return [one.uid for one in list(board.tracks) + list(board.vias) if one.uid in out]


# ------------------------------------------------------------------------------------------------------- the outline
def _outline_free(design, found, force=False):
    """Refuses a change of an outline that follows a sketch, unless the sketch can follow back (electronics_sketch.py
    does that in the same undo step, or refuses with the reason)."""
    if design.link.outline and design.link.options.get("outline_uids") is None and (force or any(k == "graphic" and t.layer == EDGE for k, t in found)):
        raise BoardError(tr("The board's outline follows the sketch {sketch}: edit the sketch, or break the link first.",
                            sketch=design.link.options.get("sketch_label") or design.link.outline))


def rectangle(x1, y1, x2, y2, radius=0):
    """The pieces of a rectangle with rounded corners: what set_outline and add_cutout take."""
    x1, x2, y1, y2 = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
    if x1 == x2 or y1 == y2:
        raise BoardError(tr("The rectangle has no area."))
    r = int(radius)
    if r < 0 or 2 * r > min(x2 - x1, y2 - y1):
        raise BoardError(tr("The corners' radius is at most half of the shorter side."))
    if not r:
        return polygon([(x1, y1), (x2, y1), (x2, y2), (x1, y2)])
    k = r - round(r * math.sqrt(0.5))
    out = []
    corner = ((x2 - r, y1), (x2 - k, y1 + k), (x2, y1 + r)), ((x2, y2 - r), (x2 - k, y2 - k), (x2 - r, y2)), \
        ((x1 + r, y2), (x1 + k, y2 - k), (x1, y2 - r)), ((x1, y1 + r), (x1 + k, y1 + k), (x1 + r, y1))
    last = corner[3][2]
    for a, m, b in corner:
        if last != a:
            out.append(("line", last, a))
        out.append(("arc", a, m, b))
        last = b
    return out


def polygon(corners):
    corners = [tuple(p) for p in corners]
    if len(corners) > 1 and corners[0] == corners[-1]:
        corners.pop()
    if len(set(corners)) < 3:
        raise BoardError(tr("An area needs three corners or more."))
    return [("line", p, q) for p, q in zip(corners, corners[1:] + corners[:1]) if p != q]


def circle(x, y, radius):
    if radius <= 0:
        raise BoardError(tr("The radius is more than 0."))
    return [("circle", (x, y), (x + int(radius), y))]


def slot(x1, y1, x2, y2, width):
    """A slot from middle to middle of its round ends."""
    long = math.hypot(x2 - x1, y2 - y1)
    if not long or width <= 0:
        raise BoardError(tr("A slot needs a length and a width."))
    ux, uy, r = (x2 - x1) / long, (y2 - y1) / long, width / 2

    def at(x, y, along, across):
        return round(x + (ux * along - uy * across) * r), round(y + (uy * along + ux * across) * r)

    a, b, c, d = at(x1, y1, 0, -1), at(x2, y2, 0, -1), at(x2, y2, 0, 1), at(x1, y1, 0, 1)
    return [("line", a, b), ("arc", b, at(x2, y2, 1, 0), c), ("line", c, d), ("arc", d, at(x1, y1, -1, 0), a)]


def _edge_graphics(pieces, width=50_000):
    out = []
    for piece in pieces:
        kind, pts = piece[0], [(int(x), int(y)) for x, y in piece[1:]]
        if kind not in ("line", "arc", "circle", "curve", "rect"):
            raise BoardError(tr("The outline takes lines, arcs, circles and curves."))
        if kind == "arc" and arc_circle(*pts) is None:
            kind, pts = "line", [pts[0], pts[2]]
        out.append(model.Graphic(kind, pts, width, layer=EDGE, uid=model.new_uid()))
    return out


def ends_of(graphic):
    """The two ends of a drawn line, None for a closed one."""
    if graphic.kind in ("line", "polyline", "arc", "curve") and len(graphic.points) > 1:
        return tuple(graphic.points[0]), tuple(graphic.points[-1])
    return None


def outline_points(graphic, error=5_000):
    """The drawn thing's line as a chain (closed ones end where they start)."""
    pts = [tuple(p) for p in graphic.points]
    if graphic.kind == "arc" and len(pts) == 3:
        return arc_points(*pts, error)
    if graphic.kind == "circle" and len(pts) == 2:
        (cx, cy), (px, py) = pts
        other = (2 * cx - px, 2 * cy - py)
        a, b = (cx - (py - cy), cy + (px - cx)), (cx + (py - cy), cy - (px - cx))
        return arc_points((px, py), a, other, error) + arc_points(other, b, (px, py), error)[1:]
    if graphic.kind == "rect" and len(pts) == 2:
        (ax, ay), (bx, by) = pts
        return [(ax, ay), (bx, ay), (bx, by), (ax, by), (ax, ay)]
    if graphic.kind == "curve" and len(pts) == 4:
        return [bezier(pts, i / 32) for i in range(33)]
    if graphic.kind == "poly" and pts:
        return pts + pts[:1]
    return pts


def bezier(pts, t):
    s = 1 - t
    w = (s * s * s, 3 * s * s * t, 3 * s * t * t, t * t * t)
    return round(sum(a * p[0] for a, p in zip(w, pts))), round(sum(a * p[1] for a, p in zip(w, pts)))


def area(ring):
    """Twice the signed area."""
    return sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(ring, list(ring[1:]) + list(ring[:1])))


def edge_loops(board, tolerance=10_000):
    """What is drawn on Edge.Cuts, put together: [(uids, points, closed)], the largest closed one first."""
    left = [g for g in board.graphics if g.layer == EDGE and g.kind not in ("text", "textbox")]
    for one in left:
        one.uid = one.uid or model.new_uid()
    out, open_ = [], []
    for one in left:
        if ends_of(one) is None or ends_of(one)[0] == ends_of(one)[1]:
            out.append(([one.uid], outline_points(one), True))
        else:
            open_.append(one)

    def near(p, q):
        return abs(p[0] - q[0]) <= tolerance and abs(p[1] - q[1]) <= tolerance

    while open_:
        first = open_.pop(0)
        uids, chain, grew = [first.uid], outline_points(first), True
        while grew and not near(chain[0], chain[-1]):
            grew = False
            for one in open_:
                a, b = ends_of(one)
                pts = outline_points(one)
                if near(chain[-1], a):
                    chain += pts[1:]
                elif near(chain[-1], b):
                    chain += pts[::-1][1:]
                elif near(chain[0], b):
                    chain = pts[:-1] + chain
                elif near(chain[0], a):
                    chain = pts[::-1][:-1] + chain
                else:
                    continue
                uids.append(one.uid)
                open_.remove(one)
                grew = True
                break
        out.append((uids, chain, len(chain) > 2 and near(chain[0], chain[-1])))
    return sorted(out, key=lambda loop: (not loop[2], -abs(area(loop[1]))))


def set_outline(design, pieces, keep_cutouts=True, from_link=False):
    """The board's outer edge: pieces ("line", p, q), ("arc", start, on it, end), ("circle", middle, a point on it),
    ("curve", 4 points); see rectangle(), polygon(), circle(). What was the outer edge and open pieces go."""
    if not from_link:
        _outline_free(design, (), force=True)
    made = _edge_graphics(pieces)
    test = model.Board(graphics=list(made))
    loops = edge_loops(test)
    if not loops or not all(closed for _u, _p, closed in loops):
        gap = next((points for _u, points, closed in loops if not closed), None)
        if gap:
            raise BoardError(tr("The outline is not closed: it starts at {start} and ends at {end}.", start=_spot(gap[0]), end=_spot(gap[-1])))
        raise BoardError(tr("The outline is not closed."))
    board = design.board
    old = edge_loops(board)
    gone = {uid for n, (uids, _p, closed) in enumerate(old) if n == 0 or not closed or not keep_cutouts for uid in uids}
    board.graphics[:] = [g for g in board.graphics if g.uid not in gone] + made
    stale(design)
    return [g.uid for g in made]


def _spot(p):
    return "(%.3f, %.3f) mm" % (p[0] / MM, -p[1] / MM)


def add_cutout(design, pieces):
    """A hole through the board, as a closed line inside the outline."""
    _outline_free(design, (), force=True)
    made = _edge_graphics(pieces)
    loops = edge_loops(model.Board(graphics=list(made)))
    if len(loops) != 1 or not loops[0][2]:
        raise BoardError(tr("The cut-out is not one closed line."))
    outer = next((points for _u, points, closed in edge_loops(design.board) if closed), None)
    if outer is None:
        raise BoardError(tr("Draw the board's outline first."))
    if not all(inside(outer, *p) for p in loops[0][1]):
        raise BoardError(tr("The cut-out crosses the board's outline or lies beside the board."))
    design.board.graphics += made
    stale(design)
    return [g.uid for g in made]


def inside(ring, x, y):
    odd, last = False, ring[-1]
    for p in ring:
        if (p[1] > y) != (last[1] > y) and x < (last[0] - p[0]) * (y - p[1]) / (last[1] - p[1]) + p[0]:
            odd = not odd
        last = p
    return odd


def outline_box(design):
    """(x1, y1, x2, y2) of what is drawn on Edge.Cuts, None without an outline."""
    return join_boxes(graphic_box(g) for g in design.board.graphics if g.layer == EDGE)


def add_mounting_hole(design, x, y, drill=3_200_000, pad=0, net=""):
    """A hole for a screw: bare, or plated with a ring of copper `pad` wide across (which can have a net)."""
    if drill <= 0 or (pad and pad <= drill):
        raise BoardError(tr("The ring of copper must be wider than the hole."))
    layers = ["*.Cu", "*.Mask"]
    hole = model.Pad("1" if pad else "", "thru" if pad else "npth", "circle", width=pad or drill, height=pad or drill,
                     drill=drill, layers=layers, net=net if pad else "", uid=model.new_uid())
    room = max(pad, drill * 2) // 2
    name = "MountingHole_%smm%s" % (("%.2f" % (drill / MM)).rstrip("0").rstrip("."), "_Pad" if pad else "")
    fp = model.BoardFootprint(
        name=name, library="Fission180", kind="through_hole" if pad else "", board_only=True, in_bom=False,
        in_positions=False, pads=[hole], x=int(x), y=int(y),
        graphics=[
            model.Graphic("circle", [(0, 0), (room, 0)], 150_000, layer="Cmts.User", uid=model.new_uid()),
            model.Graphic("circle", [(0, 0), (room + 250_000, 0)], 50_000, layer="F.CrtYd", uid=model.new_uid()),
        ],
        fields=[
            model.Field("Reference", free_reference(design, "H"), 0, -room - 1_000_000, layer="F.SilkS", hidden=True, uid=model.new_uid()),
            model.Field("Value", name, 0, room + 1_000_000, layer="F.Fab", hidden=True, uid=model.new_uid()),
        ],
    )
    design.board.footprints.append(fp)
    add_net(design, hole.net)
    stale(design)
    return [fp.uid]


# -------------------------------------------------------------------------------------------- pours, keep-outs, drawings
def rank_of(priority):
    """Fusion's rank (1 to 6, the low one wins) of KiCad's priority (the high one wins)."""
    return max(1, min(6, 6 - priority))


def priority_of(rank):
    return 6 - int(rank)


def add_zone(design, corners, layers, net="", **settings):
    """A copper pour inside the corners [(x, y)] (or [ring, hole, ...]) on each of the layers; settings: the fields of
    model.Zone. The copper itself is made by pour.py."""
    zone = _zone(design, corners, layers)
    zone.net = net
    zone.priority = priority_of(1)
    zone.connect = "thermal"
    set_zone(design, zone, **settings)
    design.board.zones.append(zone)
    add_net(design, net)
    return [zone.uid]


KEEPOUT = ("tracks", "vias", "pads", "pour", "footprints")


def add_keepout(design, corners, layers, no=("tracks", "vias", "pour"), name=""):
    """An area where something is not allowed: `no` of "tracks", "vias", "pads", "pour", "footprints"."""
    bad = [one for one in no if one not in KEEPOUT]
    if bad or not no:
        raise BoardError(tr("A keep-out area forbids one or more of: {choices}.", choices=", ".join(KEEPOUT)))
    zone = _zone(design, corners, layers)
    zone.keepout, zone.name = {one: one in no for one in KEEPOUT}, name
    design.board.zones.append(zone)
    stale(design)
    return [zone.uid]


def _zone(design, corners, layers):
    layers = [layers] if isinstance(layers, str) else list(layers)
    for one in layers:
        need_layer(design.board, one, copper=True)
    if not layers:
        raise BoardError(tr("Choose a copper layer."))
    rings = corners if corners and isinstance(corners[0][0], (list, tuple)) else [corners]
    tidy_rings = []
    for ring in rings:
        ring = [(int(x), int(y)) for x, y in ring]
        ring = [p for i, p in enumerate(ring) if p != ring[i - 1]]
        if len(ring) < 3 or not area(ring):
            raise BoardError(tr("An area needs three corners or more, not all in a line."))
        tidy_rings.append(ring)
    return model.Zone(layers=layers, outline=[tidy_rings])


ZONE_SETTINGS = ("net", "layers", "name", "priority", "clearance", "min_width", "connect", "thermal_gap", "thermal_width",
                 "islands", "island_area", "fill", "hatch", "corners", "corner_radius", "keepout", "locked")


def set_zone(design, zone, **settings):
    """Changes a pour (a Zone or its uid)."""
    if isinstance(zone, str):
        kind, zone = named(design, [zone])[0]
        if kind != "zone":
            raise BoardError(tr("Choose a pour."))
    for key, value in settings.items():
        if key not in ZONE_SETTINGS:
            raise BoardError(tr("A pour has no setting {setting}.", setting=key))
        if key in ("clearance", "thermal_gap", "thermal_width", "corner_radius", "island_area") and value < 0:
            raise BoardError(tr("A pour's {setting} is not below 0.", setting=key.replace("_", " ")))
        if key == "min_width" and value < 1_000:
            raise BoardError(tr("A pour's smallest width is more than 0."))
        if key == "layers":
            for one in value:
                need_layer(design.board, one, copper=True)
        setattr(zone, key, value)
    if "layers" in settings:
        zone.filled = {k: v for k, v in zone.filled.items() if k in zone.layers}
    add_net(design, zone.net)
    stale(design)
    return [zone.uid]


def pour_from_outline(design, layers, net="", **settings):
    """A pour as large as the board (its copper keeps the rules' distance from the edge)."""
    outer = next((points for _u, points, closed in edge_loops(design.board) if closed), None)
    if outer is None:
        raise BoardError(tr("The board has no closed outline yet."))
    return add_zone(design, outer[:-1] if outer[0] == outer[-1] else outer, layers, net, **settings)


def add_text(design, text, x, y, layer="F.SilkS", height=1 * MM, thickness=0, angle=0, justify="", mirror=None):
    """A text on the board; on the back it is mirrored, to be read from there."""
    need_layer(design.board, layer)
    if not text.strip():
        raise BoardError(tr("The text is empty."))
    if height <= 0:
        raise BoardError(tr("The text's height is more than 0."))
    style = model.TextStyle(height=int(height), thickness=int(thickness), justify=justify,
                            mirror=layer.startswith("B.") if mirror is None else mirror)
    made = model.Graphic("text", [(int(x), int(y))], text=text, layer=layer, angle=tidy(angle), style=style, uid=model.new_uid())
    design.board.graphics.append(made)
    if layer in design.board.copper:
        stale(design)
    return [made.uid]


def add_graphic(design, kind, points, layer="F.SilkS", width=150_000, fill="", radius=0, net=""):
    """A line, polyline, poly, rect, circle, arc or curve (model.Graphic) on a layer."""
    need = {"line": 2, "rect": 2, "circle": 2, "arc": 3, "curve": 4}.get(kind)
    if kind not in ("line", "rect", "circle", "arc", "curve", "polyline", "poly"):
        raise BoardError(tr("There is no drawing of the kind {kind}.", kind=kind))
    if (need and len(points) != need) or len(points) < 2 or (kind == "poly" and len(points) < 3):
        raise BoardError(trn("A {kind} needs {n} point.", "A {kind} needs {n} points.", need, kind=kind) if need else tr("A {kind} needs more points.", kind=kind))
    need_layer(design.board, layer)
    if layer == EDGE:
        _outline_free(design, (), force=True)
    made = model.Graphic(kind, [(int(x), int(y)) for x, y in points], int(width), fill, layer=layer, net=net, radius=int(radius),
                         uid=model.new_uid())
    design.board.graphics.append(made)
    if layer in design.board.copper or layer == EDGE:
        stale(design)
    return [made.uid]


def add_dimension(design, a, b, to, way="parallel", layer="Dwgs.User", unit="mm"):
    """The distance from a to b, written on the board (dimension.make)."""
    from . import dimension

    need_layer(design.board, layer)
    if layer in design.board.copper or layer == EDGE:
        raise BoardError(tr("A dimension goes on the silkscreen or on a layer for drawings, not on {layer}.", layer=layer))
    made = dimension.make(a, b, to, way, layer, unit)
    design.board.graphics.append(made)
    return [made.uid]


def set_text(design, uid, text=None, field=None, **style):
    """A drawing's text, or a part's field (`field`: its name). style: height, width, thickness, bold, italic, justify..."""
    kind, thing = named(design, [uid])[0]
    if kind == "footprint":
        thing = model.find_field(thing, field or "Reference")
        if thing is None:
            raise BoardError(tr("The part has no {field}.", field=field))
        if text is not None:
            thing.value = text
    elif kind == "graphic" and thing.kind in ("text", "textbox"):
        if text is not None:
            thing.text = text
        thing.style = thing.style or model.TextStyle()
    else:
        raise BoardError(tr("Choose a text."))
    for key, value in style.items():
        if key in ("x", "y", "angle", "layer", "hidden") and hasattr(thing, key):
            setattr(thing, key, value)
        elif hasattr(thing.style, key):
            setattr(thing.style, key, value)
        else:
            raise BoardError(tr("A text has no {setting}.", setting=key))
    return [uid]


def move_field(design, uid, field, x, y):
    """A part's name or value to a place on the board."""
    fp = named(design, [uid])[0][1]
    one = model.find_field(fp, field)
    if one is None:
        raise BoardError(tr("The part has no {field}.", field=field))
    a, b, c, d, e, f = place.footprint_matrix(fp)
    x, y = x - e, y - f
    one.x, one.y = place.apply((a, c, b, d, 0, 0), x, y)
    return [uid]


# ------------------------------------------------------------------------------------------------- classes and rules
CLASS_FIELDS = ("clearance", "track", "via", "via_drill", "micro_via", "micro_via_drill", "pair_width", "pair_gap",
                "pair_via_gap", "color", "priority")


def set_class(design, name, **values):
    """Makes or changes a net class. (These give back the class's name: there is nothing on the board to name.)"""
    if not name.strip():
        raise BoardError(tr("A net class needs a name."))
    rules = design.rules
    cls = next((one for one in rules.classes if one.name == name), None)
    new = cls is None
    if new:
        base = rules.classes[0]
        cls = model.NetClass(name, **{key: getattr(base, key) for key in CLASS_FIELDS if key not in ("color", "priority")})
        cls.priority = len(rules.classes) - 1
    test = {key: getattr(cls, key) for key in CLASS_FIELDS}
    for key, value in values.items():
        if key not in CLASS_FIELDS:
            raise BoardError(tr("A net class has no {setting}.", setting=key))
        if key not in ("color", "priority") and (value < 0 or (value == 0 and key != "clearance")):
            raise BoardError(tr("The {setting} of a net class is more than 0.", setting=key.replace("_", " ")))
        test[key] = value
    if test["via_drill"] >= test["via"] or test["micro_via_drill"] >= test["micro_via"]:
        raise BoardError(tr("A via's hole is smaller than the via."))
    for key, value in test.items():
        setattr(cls, key, value)
    if new:
        rules.classes.append(cls)
    stale(design)
    return [name]


def remove_class(design, name):
    rules = design.rules
    if rules.classes and rules.classes[0].name == name:
        raise BoardError(tr("The class {name} stays: nets without another one are in it.", name=name))
    if name not in [one.name for one in rules.classes]:
        raise BoardError(tr("There is no net class {name}.", name=name))
    rules.classes[:] = [one for one in rules.classes if one.name != name]
    rules.assignments = {net: [c for c in names if c != name] for net, names in rules.assignments.items()}
    rules.assignments = {net: names for net, names in rules.assignments.items() if names}
    rules.patterns = [one for one in rules.patterns if one[1] != name]
    stale(design)
    return [name]


def assign_class(design, nets, name):
    """The nets into that class only (the first class: into no other)."""
    rules = design.rules
    if name not in [one.name for one in rules.classes]:
        raise BoardError(tr("There is no net class {name}.", name=name))
    nets = [nets] if isinstance(nets, str) else list(nets)
    for net in nets:
        if name == rules.classes[0].name:
            rules.assignments.pop(net, None)
        else:
            rules.assignments[net] = [name]
    stale(design)
    return nets


RULE_FIELDS = ("clearance", "track", "connection", "annular", "via", "drill", "micro_via", "micro_drill", "hole_to_hole",
               "hole_clearance", "edge_clearance", "silk_clearance", "text_height", "text_thickness", "spokes", "max_error")


def set_rules(design, **values):
    """The board maker's limits (model.Rules)."""
    for key, value in values.items():
        if key not in RULE_FIELDS:
            raise BoardError(tr("There is no rule {rule}.", rule=key))
        if value < 0 and key != "silk_clearance":
            raise BoardError(tr("The rule {rule} is not below 0.", rule=key.replace("_", " ")))
    for key, value in values.items():
        setattr(design.rules, key, value)
    stale(design)
    return list(values)


# ----------------------------------------------------------------------------------------------------- layers, stack
def set_layer_count(design, copper):
    """2, 4, 6... copper layers. Fewer ones only when nothing is on those that go."""
    board = design.board
    old = board.copper
    try:
        fresh = model.default_layers(copper)
    except ValueError as exc:
        raise BoardError(big(str(exc)) + ".")
    names = [one.name for one in fresh if one.name.endswith(".Cu")]
    gone = [one for one in old if one not in names]
    if gone:
        used = [t.uid for t in board.tracks if t.layer in gone] + [z.uid for z in board.zones if set(z.layers) & set(gone)] \
            + [v.uid for v in board.vias if v.kind != "through" and set(v.layers) & set(gone)] \
            + [g.uid for g in board.graphics if g.layer in gone]
        if used:
            layers = gone[0]
            for one in gone[1:]:
                layers = tr("{names} and {last}", names=layers, last=one)
            raise BoardError(trn("There is {n} thing on {layers}: move or delete it first.", "There are {n} things on {layers}: move or delete them first.", len(used), layers=layers))
    known = {one.name: one for one in board.layers}
    board.layers = [known.pop(one.name, one) for one in fresh] + [
        one for name, one in known.items() if not name.endswith(".Cu")]
    if copper != len(old) or not board.stack:
        colours = {one.name: (one.color, one.material) for one in board.stack}
        board.stack = model.default_stack(copper, board.thickness)
        for one in board.stack:
            if one.kind.endswith("Mask") and one.name in colours:
                one.color, one.material = colours[one.name]
    stale(design)
    return names


def set_stack(design, stack):
    """The build-up as a list of model.StackLayer, top to bottom. The board's thickness is its sum."""
    copper = [one.name for one in stack if one.kind == "copper"]
    if copper != design.board.copper:
        raise BoardError(tr("The build-up's copper layers are not the board's ({layers}).", layers=", ".join(design.board.copper)))
    if any(one.thickness <= 0 for one in stack if one.kind in ("copper", "core", "prepreg")):
        raise BoardError(tr("Every layer has a thickness of more than 0."))
    for a, b in zip(stack, stack[1:]):
        if a.kind == b.kind == "copper":
            raise BoardError(tr("Between two copper layers there is a core or a prepreg."))
    design.board.stack = [one.copy() for one in stack]
    design.board.thickness = sum(one.thickness for one in stack)
    return copper


def set_thickness(design, thickness):
    """The finished board's thickness: the dielectrics take up the difference, in proportion."""
    board = design.board
    stack = [one.copy() for one in board.stack] or model.default_stack(len(board.copper), board.thickness)
    inner = [one for one in stack if one.kind in ("core", "prepreg")]
    room = int(thickness) - sum(one.thickness for one in stack if one not in inner)
    if room < 10_000 * len(inner):
        raise BoardError(tr("That is too thin for this build-up."))
    total, left = sum(one.thickness for one in inner), room
    for one in inner[1:]:
        one.thickness = max(10_000, room * one.thickness // total)
        left -= one.thickness
    inner[0].thickness = left
    return set_stack(design, stack)


# ------------------------------------------------------------------------------------------------ locks, groups, names
def lock(design, uids, locked=True):
    found = named(design, uids)
    for _kind, thing in found:
        thing.locked = bool(locked)
    return [t.uid for _k, t in found]


def group(design, uids, name=""):
    found = named(design, uids)
    if len(found) < 2:
        raise BoardError(tr("A group needs two things or more."))
    ids = [t.uid for _k, t in found]
    ungroup(design, ids)
    made = model.Group(name or "", ids)
    design.board.groups.append(made)
    return ids


def ungroup(design, uids):
    want, out = set(uids), []
    for one in list(design.board.groups):
        if want & set(one.members) or one.uid in want:
            out += one.members
            design.board.groups.remove(one)
    return out


def with_groups(design, uids):
    """The uids and everything that is in a group with one of them."""
    out = list(dict.fromkeys(uids))
    for one in design.board.groups:
        if set(out) & set(one.members):
            out += [uid for uid in one.members if uid not in out]
    return out


def renumber(design, order="rows", row=2 * MM, side="", keep_locked=True):
    """The parts' names anew by where they lie: "rows" from the top left, "columns" from the left top; the front first.
    The schematic's symbols get the same names. -> {old name: new name}"""
    parts = [fp for fp in design.board.footprints if fp.reference and (not side or fp.side == side)]
    fixed = {fp.reference for fp in design.board.footprints if fp not in parts or (keep_locked and fp.locked)}
    parts = [fp for fp in parts if fp.reference not in fixed]

    def key(fp):
        a, b = (fp.y, fp.x) if order == "rows" else (fp.x, fp.y)
        return fp.side != "front", a // row, b

    counts, names = {}, {}
    for fp in sorted(parts, key=key):
        letters = fp.reference.rstrip("0123456789?")
        while True:
            counts[letters] = counts.get(letters, 0) + 1
            new = "%s%d" % (letters, counts[letters])
            if new not in fixed:
                break
        names[fp.reference] = new
    names = {old: new for old, new in names.items() if old != new}
    for fp in parts:
        if fp.reference in names:
            model.set_field(fp, "Reference", names[fp.reference])
    for sheet in design.schematic.sheets.values():
        for one in sheet.symbols:
            for held in one.instances.values():
                held[0] = names.get(held[0], held[0])
            shown = model.find_field(one, "Reference")
            if shown is not None:
                shown.value = names.get(shown.value, shown.value)
    return names


# ----------------------------------------------------------------------------------------------------- copy and array
def copies(design, uids):
    """What Copy puts away: {"footprints": [...], "tracks": [...], ...} as plain data. Parts of the schematic stay out."""
    out = {}
    for kind, thing in named(design, uids):
        if kind == "footprint" and symbol_uid(design, thing):
            raise BoardError(tr("{part} is in the schematic: copy it there, and the board gets its footprint.", part=thing.reference))
        out.setdefault(kind, []).append(thing.to_dict())
    return out


_CLASSES = {"footprint": model.BoardFootprint, "track": model.Track, "via": model.Via, "zone": model.Zone, "graphic": model.Graphic}


def paste(design, held, dx=0, dy=0):
    """Puts what copies() gave on the board, moved by (dx, dy), with uids of its own."""
    board = design.board
    into = dict(lists(board))
    made = []
    for kind, those in held.items():
        if kind not in _CLASSES:
            raise BoardError(tr("This cannot be pasted on a board."))
        for data in those:
            one = _CLASSES[kind].from_dict(data).copy(fresh=True)
            layers = [getattr(one, "layer", "")] if kind in ("track", "graphic") else one.layers if kind in ("zone", "via") else []
            for layer in layers:
                need_layer(board, layer)
            made.append((kind, one))
    for kind, one in made:
        one.uid = one.uid or model.new_uid()
        if kind == "footprint":
            one.path = ""
            if one.reference:
                model.set_field(one, "Reference", free_reference(design, one.reference.rstrip("0123456789")))
        if kind == "zone":
            one.filled = {}
        if kind == "graphic" and one.kind == "other":
            from . import dimension

            dimension.renamed(one)
        _apply(kind, one, (1, 0, 0, 1, int(dx), int(dy)), 0)
        into[kind].append(one)
    stale(design)
    return [one.uid for _k, one in made]


def array(design, uids, columns=1, rows=1, dx=0, dy=0):
    """Copies in a grid: (columns x rows - 1) of them, dx to the right and dy down from one to the next."""
    if columns < 1 or rows < 1 or columns * rows < 2:
        raise BoardError(tr("An array needs two columns or two rows."))
    if columns * rows > 10_000:
        raise BoardError(tr("That is more than 10000 copies."))
    if (columns > 1 and not dx) or (rows > 1 and not dy):
        raise BoardError(tr("The copies need a distance."))
    held, made = copies(design, uids), []
    for r in range(rows):
        for c in range(columns):
            if r or c:
                made += paste(design, held, c * dx, r * dy)
    return made


def array_round(design, uids, count, x, y, degrees=360):
    """Copies in a circle about (x, y): `count` with the first one."""
    if not 2 <= count <= 1000:
        raise BoardError(tr("A round array has 2 to 1000 copies."))
    step = degrees / count if degrees % 360 == 0 else degrees / (count - 1)
    held, made = copies(design, uids), []
    for n in range(1, count):
        new = paste(design, held)
        turn(design, new, step * n, (x, y), follow=False)
        made += new
    return made


# --------------------------------------------------------------------------------------------------- boxes and picking
def join_boxes(boxes):
    out = None
    for box in boxes:
        if box:
            out = box if out is None else (min(out[0], box[0]), min(out[1], box[1]), max(out[2], box[2]), max(out[3], box[3]))
    return out


def _box(points, grow=0):
    points = list(points)
    if not points:
        return None
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs) - grow, min(ys) - grow, max(xs) + grow, max(ys) + grow


def text_box(text, style, x, y, angle=0):
    """About where a text is: (corners of its box). Its true strokes are stroke_font's."""
    high = (style or model.TextStyle()).height
    wide = (style.width if style and style.width else high)
    rows = text.split("\n") or [""]
    w, h = max(len(r) for r in rows) * wide * 0.95, high * (1 + 1.62 * (len(rows) - 1))
    left = {"left": 0.0, "right": -w}.get(style.justify if style else "", -w / 2)
    top = {"top": 0.0, "bottom": -h}.get(style.vertical if style else "", -h / 2)
    if style and style.mirror:
        left = -left - w
    m = place.turn(angle, x, y)
    return [place.apply(m, *p) for p in ((left, top), (left + w, top), (left + w, top + h), (left, top + h))]


def graphic_box(one, texts=True):
    if one.kind in ("text", "textbox") and len(one.points) == 1:
        return _box(text_box(one.text, one.style, *one.points[0], one.angle)) if texts else None
    if one.kind == "other":
        from . import dimension

        return dimension.box(one)
    return _box(outline_points(one), one.width // 2)


def pad_box(fp, pad):
    m = place.pad_matrix(fp, pad)
    x1, y1, x2, y2 = _corners(pad)
    return _box(place.apply(m, *p) for p in ((x1, y1), (x2, y1), (x2, y2), (x1, y2)))


def footprint_box(fp, texts=True):
    boxes = [pad_box(fp, pad) for pad in fp.pads]
    m = place.footprint_matrix(fp)
    for one in fp.graphics:
        if one.kind in ("text", "textbox"):
            if texts and not one.hidden and one.points:
                boxes.append(_box(place.apply(m, *p) for p in text_box(one.text, one.style, *one.points[0], one.angle)))
        else:
            boxes.append(_box((place.apply(m, *p) for p in outline_points(one)), one.width // 2))
    if texts:
        boxes += [_box(place.apply(m, *p) for p in text_box(one.value, one.style, one.x, one.y, one.angle))
                  for one in fp.fields if not one.hidden and one.value]
    return join_boxes(boxes) or (fp.x, fp.y, fp.x, fp.y)


def thing_box(kind, thing, texts=True):
    if kind == "footprint":
        return footprint_box(thing, texts)
    if kind == "track":
        return _box(track_points(thing), thing.width // 2)
    if kind == "via":
        r = thing.size // 2
        return thing.x - r, thing.y - r, thing.x + r, thing.y + r
    if kind == "zone":
        return _box(p for poly in thing.outline for p in poly[0]) or (0, 0, 0, 0)
    return graphic_box(thing) or (0, 0, 0, 0)


def bounds(design, uids=None):
    """(x1, y1, x2, y2) of the things, or of all; None for an empty board."""
    if uids is None:
        return join_boxes(thing_box(k, t) for k, t in everything(design.board))
    return join_boxes(thing_box(k, t) for k, t in named(design, uids))


def _near_chain(points, x, y):
    return min((math.hypot(*(a - b for a, b in zip(_on_line(*p, *q, x, y), (x, y)))) for p, q in zip(points, points[1:])),
               default=math.inf)


def hit(kind, thing, x, y, reach, copper):
    """How far the thing is from the point (0: on it), None when more than `reach`. A pour counts by its border."""
    box = thing_box(kind, thing)
    if not (box[0] - reach <= x <= box[2] + reach and box[1] - reach <= y <= box[3] + reach):
        return None
    if kind == "track":
        far = to_track(thing, x, y) - thing.width / 2
    elif kind == "via":
        far = math.hypot(thing.x - x, thing.y - y) - thing.size / 2
    elif kind == "zone":
        far = min((_near_chain(ring + ring[:1], x, y) for poly in thing.outline for ring in poly), default=math.inf)
    elif kind == "graphic":
        if thing.kind in ("text", "textbox"):
            far = 0
        else:
            pts = outline_points(thing)
            far = _near_chain(pts, x, y) - thing.width / 2
            if thing.fill and thing.kind in ("rect", "poly", "circle") and inside(pts, x, y):
                far = 0
    else:
        body = footprint_box(thing, texts=False)
        far = 0 if body[0] <= x <= body[2] and body[1] <= y <= body[3] else reach / 2
    far = max(0, far)
    return far if far <= reach else None


def pick(design, x, y, reach=0, kinds=KINDS, layers=None):
    """The uids at a point, the best first: what is nearest, then what is smallest (a track before the part it runs
    under). `layers`: only what is on one of these."""
    copper, out = design.board.copper, []
    for kind, thing in everything(design.board):
        if kind not in kinds or (layers is not None and not on_layers(kind, thing, layers, copper)):
            continue
        far = hit(kind, thing, x, y, reach, copper)
        if far is not None:
            box = thing_box(kind, thing, texts=False)
            size = (box[2] - box[0]) * (box[3] - box[1])
            rank = {"via": 0, "track": 1, "graphic": 2, "footprint": 2, "zone": 3}[kind]
            out.append((far > 0, rank, size, far, thing.uid))
    return [one[-1] for one in sorted(out)]


def on_layers(kind, thing, layers, copper):
    if kind in ("track", "graphic"):
        return thing.layer in layers
    if kind == "via":
        return any(one in layers for one in place.via_layers(thing, copper))
    if kind == "zone":
        return any(one in layers for one in thing.layers)
    return any(one in layers for pad in thing.pads for one in place.expand_layers(pad.layers, copper)) \
        or any(one.layer in layers for one in thing.graphics)


def pad_at(design, x, y, layer=None, reach=0):
    """(footprint, pad) under the point, None without one."""
    copper = design.board.copper
    for fp in reversed(design.board.footprints):
        box = footprint_box(fp, texts=False)
        if box[0] - reach <= x <= box[2] + reach and box[1] - reach <= y <= box[3] + reach:
            for pad in fp.pads:
                if in_pad(fp, pad, x, y, reach) and (layer is None or layer in pad_layers(pad, copper)):
                    return fp, pad
    return None


def in_box(design, box, crossing=False, kinds=KINDS, layers=None):
    """The uids inside a selection box; `crossing`: also what it only touches (by its own box)."""
    x1, y1, x2, y2 = min(box[0], box[2]), min(box[1], box[3]), max(box[0], box[2]), max(box[1], box[3])
    copper, out = design.board.copper, []
    for kind, thing in everything(design.board):
        if kind not in kinds or (layers is not None and not on_layers(kind, thing, layers, copper)):
            continue
        b = thing_box(kind, thing, texts=False)
        if (x1 <= b[0] and b[2] <= x2 and y1 <= b[1] and b[3] <= y2) or (
                crossing and b[0] <= x2 and b[2] >= x1 and b[1] <= y2 and b[3] >= y1):
            out.append(thing.uid)
    return out
