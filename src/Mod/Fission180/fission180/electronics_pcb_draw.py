# SPDX-License-Identifier: LGPL-2.1-or-later
"""The picture of a board: from ecad.model.Board to electronics_draw's scene. No window here.

    look = Look()                                  # which layers show, the active one, seen from below...
    picture = Picture(design.board, look)          # .scene for a Canvas
    picture.update({"uid", ...})                   # these are new, were changed or are gone
    picture.arrange()                              # the look was changed: no item is made again
    render(design, 1200, 800, layers=None, below=False) -> QImage          (AI tools, documents)

The keys in the scene: a thing's uid; a footprint's text ("field", footprint's uid, "Reference"); a pour's copper
("fill", uid), which is only looked at (a pour is taken at its edge)."""

import math

from . import electronics_draw as draw
from .compat import QtCore, QtGui
from .ecad import board_ops, drawings, items, place
from .i18n import tfmt, tr

MM = 1_000_000
SHOWN = ("F.SilkS", "B.SilkS", "Edge.Cuts", "Dwgs.User", "Cmts.User", "Eco1.User", "Eco2.User", "Margin")
# what a person calls a layer (KiCad's names stay in the files)
TITLES = {
    "F.Cu": tr("Top", about="side of a circuit board"), "B.Cu": tr("Bottom", about="side of a circuit board"), "F.SilkS": tr("Silkscreen Top"), "B.SilkS": tr("Silkscreen Bottom"), "F.Mask": tr("Solder Mask Top"),
    "B.Mask": tr("Solder Mask Bottom"), "F.Paste": tr("Stencil Top"), "B.Paste": tr("Stencil Bottom"), "F.Fab": tr("Document Top"),
    "B.Fab": tr("Document Bottom"), "F.CrtYd": tr("Courtyard Top"), "B.CrtYd": tr("Courtyard Bottom"), "F.Adhes": tr("Glue Top"),
    "B.Adhes": tr("Glue Bottom"), "Edge.Cuts": tr("Board Outline"), "Dwgs.User": tr("Drawings", about="layer of a circuit board"), "Cmts.User": tr("Comments"),
    "Eco1.User": tr("User 1", about="layer of a circuit board"), "Eco2.User": tr("User 2", about="layer of a circuit board"), "Margin": tr("Margin"),
}
# the names KiCad itself writes for them where the person gave none
PLAIN = {
    "F.Adhesive", "B.Adhesive", "F.Silkscreen", "B.Silkscreen", "F.Courtyard", "B.Courtyard", "User.Drawings", "User.Comments",
    "User.Eco1", "User.Eco2",
}
MARKS = 600  # painted at once
_TECH = ("Paste", "Mask", "Adhes", "SilkS", "Fab", "CrtYd")


def title(board, name):
    """ "Top", "Inner 1", "Silkscreen Top": the person's own name for the layer first."""
    own = next((one.title for one in board.layers if one.name == name and one.title), "")
    if own and own != name and own not in PLAIN:
        return own
    if name in TITLES:
        return TITLES[name]
    if name.startswith("In") and name.endswith(".Cu"):
        return tr("Inner {number}", about="copper layer of a circuit board", number=name[2:-3])
    return name


class Look:
    """How the board is shown: the person's view, not part of the design."""

    def __init__(self):
        self.hidden = {"F.Paste", "B.Paste", "F.Mask", "B.Mask", "F.Adhes", "B.Adhes", "F.Fab", "B.Fab", "F.CrtYd", "B.CrtYd"}
        self.active = "F.Cu"
        self.dim = None  # the other copper layers fainter; None: on a board with more than two of them
        self.many = False  # it is such a board (the editor says so)
        self.below = False
        self.fills = True  # the pours' copper, else their edges only
        self.airwires = True
        self.names = True  # pad numbers and nets on the pads
        self.quiet_nets = set()  # nets whose airwires do not show
        self.colours = {}  # layer -> "#rrggbb": the person's own

    def shows(self, layer):
        return layer not in self.hidden

    @property
    def fainter(self):
        return self.many if self.dim is None else self.dim

    def to_dict(self):
        return {"hidden": sorted(self.hidden), "dim": self.dim, "fills": self.fills, "airwires": self.airwires,
                "names": self.names, "colours": dict(self.colours)}

    def take(self, held):
        self.hidden = set(held.get("hidden", self.hidden))
        self.dim = held.get("dim", self.dim)
        for name in ("fills", "airwires", "names"):
            setattr(self, name, bool(held.get(name, getattr(self, name))))
        self.colours = dict(held.get("colours", {}))


def _padlock(zone):
    """A small padlock in the middle of a locked part, no larger than the part."""
    xs, ys = [p[0] for p in zone], [p[1] for p in zone]
    x, y = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    k = min(1.5 * MM, 0.45 * min(max(xs) - min(xs), max(ys) - min(ys))) / 2
    bow = [(x - 0.55 * k * math.cos(a * math.pi / 8), y - 0.25 * k - 0.6 * k * math.sin(a * math.pi / 8)) for a in range(9)]
    body = [(x - 0.85 * k, y - 0.1 * k), (x + 0.85 * k, y - 0.1 * k), (x + 0.85 * k, y + k), (x - 0.85 * k, y + k)]
    return [("line", [(bow[0][0], y)] + bow + [(bow[-1][0], y)], 0.45 * k, "hole"), ("line", [(bow[0][0], y)] + bow + [(bow[-1][0], y)], 0.25 * k, "probe"),
            ("area", [[(px + (0.1 * k if px > x else -0.1 * k), py + (0.1 * k if py > y else -0.1 * k)) for px, py in body]], "hole"),
            ("area", [body], "probe")]


def dimension_prims(one, board=None, matrix=None, footprint=None):
    """A dimension, a table or an alignment mark as primitives, [] for what is not drawn (a barcode)."""
    drawn = drawings.kept(one)
    if drawn is None:
        return []
    put = (lambda x, y: place.apply(matrix, x, y)) if matrix is not None else (lambda x, y: (x, y))
    out = [("line", [put(*p) for p in points], width, None) for width, points in drawn.lines]
    out += [("line", [put(*p) for p in points], width, None, kind) for width, points, kind in drawn.dashed]
    out += [("ring", *put(x, y), r, width, None) for width, x, y, r in drawn.circles]
    turned = footprint.angle if footprint is not None else 0
    return out + [draw.text_of(items.shown_text(text, board, footprint), *put(x, y), style, None, angle + turned)
                  for text, style, x, y, angle in drawn.texts]


def _shape_prims(shape, colour=None):
    """A geom.Shape as primitives."""
    points, r = shape.points, shape.radius
    if len(points) == 1:
        return [("disc", points[0][0], points[0][1], r, colour)] if r else []
    if not shape.filled:
        return [("line", list(points), 2 * r, colour)]
    out = [("area", [list(points)] + [list(ring) for ring in shape.holes], colour)]
    if r:
        for ring in (points,) + tuple(shape.holes):
            out.append(("line", list(ring) + [ring[0]], 2 * r, colour))
    return out


def _hatched(ring, step):
    """Slanted lines in a ring (a keep-out)."""
    sums = [x + y for x, y in ring]
    out, at = [], (min(sums) // step + 1) * step
    while at < max(sums):
        cuts = []
        for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
            a, b = ax + ay, bx + by
            if (a <= at) != (b <= at):
                t = (at - a) / (b - a)
                cuts.append((ax + (bx - ax) * t, ay + (by - ay) * t))
        cuts.sort()
        out += [[p, q] for p, q in zip(cuts[::2], cuts[1::2])]
        at += step
    return out


class Picture:
    def __init__(self, board, look=None, state=None):
        self.look = look or Look()
        self.scene = draw.Scene()
        self.set_board(board, state)

    # -- items
    def set_board(self, board, state=None):
        """Another board, or this one after a change of everything."""
        self.board, self.state = board, state
        self.copper, self._boxes = board.copper, {}
        made = []
        for kind, one in board_ops.everything(board):
            made += self.items_of(kind, one)
        self.scene.layers = self._layers()
        self.scene.set_items(made + self._body())

    def _made(self, thing, make):
        """The thing's Items: the ones that are kept, or made anew."""
        kept = self.state.of(thing.uid) if self.state is not None and thing.uid else None
        return kept or make()  # (a trace that is only proposed is in no state yet)

    def items_of(self, kind, one):
        copper, item = self.copper, draw.Item
        if kind == "footprint":
            return self._footprint(one)
        if kind == "track":
            words = tfmt("{net}, {layer}", net=one.net or tr("no net"), layer=title(self.board, one.layer))
            return [item(one.uid, made.layer, _shape_prims(made.shape), 1, tip=words) for made in self._made(one, lambda: items.of_track(one))]
        if kind == "via":
            out = []
            x, y, r = one.x, one.y, one.size / 2
            words = tr("Via, {net}", net=one.net or tr("no net"))
            out.append(item(one.uid, "vias", [("disc", x, y, r, None)], 3, tip=words))
            span = place.via_layers(one, copper)
            if len(span) < len(copper):  # not through: the colours of its two ends
                out.append(item(one.uid, "vias/ends", [("ring", x, y, r * 0.8, r * 0.3, span[0])], 3))
            out.append(item(one.uid, "holes", [("disc", x, y, one.drill / 2, None)], 3))
            return out
        if kind == "zone":
            return self._zone(one)
        return self._graphic(one)

    def _footprint(self, one):
        item, out = draw.Item, []
        lines, seen = {}, {}
        for made in self._made(one, lambda: items.of_footprint(one, self.board, self.copper, None, texts=False)):
            if made.kind == "text":
                continue
            if made.kind == "pad":
                pad = made.thing
                through = pad.drill > 0 and made.layer.endswith(".Cu")
                if through and made.layer != seen.setdefault(id(pad), made.layer):
                    continue  # (one ring for all layers)
                words = tr("{part} pad {number}", part=one.reference, number=pad.number)
                words = tfmt("{pad}, {net}", pad=words, net=pad.net) if pad.net else words
                out.append(item(one.uid, "pads" if through else made.layer, _shape_prims(made.shape), 2 if made.layer.endswith(".Cu") else 0,
                                tip=words))
            elif made.kind in ("hole", "npth"):
                out.append(item(one.uid, "holes", _shape_prims(made.shape), 2))
                if made.kind == "npth":
                    out.append(item(one.uid, "holes/edge", [("line", list(self._round(made.shape)), 0, "npth")], 2))
            elif made.kind == "zone":
                continue
            else:
                lines.setdefault(made.layer, []).extend(_shape_prims(made.shape))
        matrix = place.footprint_matrix(one)
        for graphic in one.graphics:
            if graphic.layer.endswith(".CrtYd"):
                for shape in items.graphic_shapes(graphic, matrix):
                    lines.setdefault(graphic.layer, []).extend(_shape_prims(shape))
            elif graphic.kind == "other" and not graphic.hidden:
                made = dimension_prims(graphic, self.board, matrix, one)
                for layer in place.expand_layers([graphic.layer], self.copper) if made else ():
                    lines.setdefault(layer, []).extend(made)
            elif graphic.kind in ("text", "textbox") and not graphic.hidden and graphic.style and graphic.points:
                x, y = place.apply(matrix, *graphic.points[0])
                text = items.shown_text(graphic.text, self.board, one)
                for layer in place.expand_layers([graphic.layer], self.copper):
                    lines.setdefault(layer, []).append(draw.text_of(text, x, y, graphic.style, None, items.upright(one.angle + graphic.angle)))
        for zone in one.zones:
            out += self._zone(zone, one)
        zone = self._body_of(one)
        out += [item(one.uid, layer, prims, 0) for layer, prims in lines.items()]
        if zone:
            out.append(item(one.uid, "parts", _padlock(zone) if one.locked else [], 0, zone=zone,
                            tip=tr("{part}  {part_value}, locked", part=one.reference, part_value=one.value) if one.locked else "%s  %s" % (one.reference, one.value)))
        out += self._fields(one, matrix)
        return out

    @staticmethod
    def _round(shape):
        from .ecad import geom

        ring = geom.polygon(shape)[0]
        return list(ring) + [ring[0]]

    def _body_of(self, one):
        """The place where a click means the part: its courtyard, or the box round it."""
        side = "F.CrtYd" if one.side == "front" else "B.CrtYd"
        points = [p for g in one.graphics if g.layer == side and g.kind not in ("text", "textbox") for p in g.points]
        box = None
        if len(points) > 1:
            box = min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points), max(p[1] for p in points)
        else:
            whole = board_ops.footprint_box(one, texts=False)
            if whole:
                return [(whole[0], whole[1]), (whole[2], whole[1]), (whole[2], whole[3]), (whole[0], whole[3])]
        if box is None:
            return None
        matrix = place.footprint_matrix(one)
        return [place.apply(matrix, x, y) for x, y in ((box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3]))]

    def _fields(self, one, matrix):
        out = []
        for field in one.fields:
            if field.hidden or not field.value or not field.layer:  # (without a layer it is only kept: KiCad's ki_...)
                continue
            x, y = place.apply(matrix, field.x, field.y)
            angle = one.angle + field.angle
            text = items.shown_text(field.value, self.board, one)
            if field.show_name:
                text = "%s: %s" % (field.name, text)
            prim = draw.text_of(text, x, y, field.style, None, items.upright(angle) if field.upright else angle)
            out.append(draw.Item(("field", one.uid, field.name), field.layer, [prim], 1))
        return out

    def _zone(self, one, footprint=None):
        out, item = [], draw.Item
        key = footprint.uid if footprint is not None else one.uid
        for layer in place.expand_layers(one.layers, self.copper):
            prims = []
            for polygon in one.outline:
                for ring in polygon:
                    ring = [tuple(p) for p in ring]
                    if len(ring) < 2:
                        continue
                    prims.append(("line", ring + [ring[0]], 0, None, "" if one.keepout else "dash"))
                    if one.keepout:
                        prims += [("line", two, 0, None) for two in _hatched(ring, MM)]
            if prims:
                words = tr("Keep-out") if one.keepout else tr("Pour, {net}, {layer}", net=one.net or tr("no net"), layer=title(self.board, layer))
                out.append(item(key, layer, prims, 1, tip=words))
            prims = []
            for polygon in one.filled.get(layer, ()) if not one.keepout else ():
                if polygon and len(polygon[0]) > 2:
                    prims.append(("area", [list(ring) for ring in polygon], None))
            if prims:
                out.append(item(("fill", one.uid), layer + "/pour", prims, 0))
        return out

    def _graphic(self, one):
        item = draw.Item
        if one.hidden:
            return []
        if one.kind == "other":
            prims = dimension_prims(one, self.board)
            return [item(one.uid, layer, prims, 1) for layer in place.expand_layers([one.layer], self.copper)] if prims else []
        if one.kind in ("text", "textbox") and one.points:
            text = items.shown_text(one.text, self.board)
            if one.kind == "text":
                made = [draw.text_of(text, one.points[0][0], one.points[0][1], one.style, None, one.angle)] if one.style else []
            else:
                made = [prim for shape in items.graphic_shapes(one, text=text) for prim in _shape_prims(shape)]
            return [item(one.uid, layer, made, 1) for layer in place.expand_layers([one.layer], self.copper)]
        if one.layer == "Edge.Cuts":
            shapes = items.graphic_shapes(one, thick=100_000) if not one.fill else [m.shape for m in items.of_graphic(one, self.copper)]
            prims = [prim for shape in shapes for prim in _shape_prims(shape)]
            return [item(one.uid, "Edge.Cuts", prims, 1, tip=tr("Board outline"))]
        prims = {}
        for made in items.of_graphic(one, self.copper, board=self.board):
            prims.setdefault(made.layer, []).extend(_shape_prims(made.shape))
        return [item(one.uid, layer, some, 1) for layer, some in prims.items()]

    def _body(self):
        """The board itself, under everything."""
        polygons, _problems = items.outline(self.board)
        return [draw.Item(("body",), "body", [("area", [list(ring) for ring in polygon], None)]) for polygon in polygons]

    def update(self, uids, body=None):
        """These were changed, are new or are gone (footprints, tracks, vias, zones, drawings). `body`: the outline as well
        (None: when one of them is a drawing)."""
        uids = set(uids)
        for uid in uids:
            self._boxes.pop(uid, None)
        new = []
        edge = bool(body)
        for kind, one in board_ops.everything(self.board):
            if one.uid in uids:
                new += self.items_of(kind, one)
                edge = edge or body is None and (kind == "graphic" and one.layer == "Edge.Cuts")
        keys = set(uids) | {("fill", uid) for uid in uids}
        for item in self.scene.items:
            key = item.key
            if type(key) is tuple and key[0] == "field" and key[1] in uids:
                keys.add(key)
            elif body is None and not edge and item.layer == "Edge.Cuts" and key in uids:
                edge = True  # (a piece of the outline that is gone)
        if edge:
            keys.add(("body",))
            new += self._body()
        self.scene.replace(keys, new)

    # -- layers
    def _layers(self):
        look, layer = self.look, draw.Layer
        copper = list(self.copper)
        near, far = ("B.", "F.") if look.below else ("F.", "B.")
        order = copper if look.below else copper[::-1]  # the far side first
        if look.active in order:
            order = [one for one in order if one != look.active] + [look.active]
        out = [layer("body", "board", pickable=False, ground=True)]
        known = [one.name for one in self.board.layers if not one.name.endswith(".Cu")] or []
        rest = [name for name in ("Eco2.User", "Eco1.User", "Cmts.User", "Dwgs.User", "Margin") if name in known or not known]
        rest += [name for name in known if name not in rest and name != "Edge.Cuts" and not name.startswith(("F.", "B."))]

        def add(name, colour=None, opacity=1.0, shown=None, pickable=True):
            base = name.split("/")[0]
            out.append(layer(name, look.colours.get(base) or colour or base, opacity, look.shows(base) if shown is None else shown, pickable))

        for part in _TECH:
            add(far + part, opacity=0.8)
        for name in order:
            faint = 0.35 if look.fainter and name != look.active else 1.0
            add(name + "/pour", opacity=0.45 * faint, shown=look.shows(name) and look.fills, pickable=False)
            add(name, opacity=0.9 * faint)
        any_copper = any(look.shows(name) for name in copper)
        add("pads", "pad", shown=any_copper)
        add("vias", "via", shown=any_copper)
        add("vias/ends", "via", shown=any_copper)
        add("holes", "hole", shown=any_copper)
        add("holes/edge", "npth", shown=any_copper)
        for part in _TECH:
            add(near + part, opacity=0.55 if part in ("Mask", "Paste", "Adhes") else 0.95)
        for name in rest:
            add(name)
        add("Edge.Cuts", "outline")
        out.append(layer("parts", "note"))
        return out

    def arrange(self):
        """The look was changed."""
        self.scene.layers = self._layers()
        self.scene.stamp += 1
        self.scene._batches = {}

    # -- what is painted over it, only when it can be read
    def paint_names(self, painter, view, palette, width, height, without=()):
        """Pad numbers and nets on the pads, in the reader's own direction whatever way the board is seen."""
        if not self.look.names or view.scale * MM < 9:
            return
        box = view.box(width, height)
        left = 700
        painter.save()
        painter.setWorldTransform(QtGui.QTransform())
        font = QtGui.QFont(painter.font())
        look = self.look
        side = "B.Cu" if look.below else "F.Cu"
        for one in self.board.footprints:
            if one.uid in without:
                continue
            around = self._boxes.get(one.uid)
            if around is None:
                around = self._boxes[one.uid] = board_ops.footprint_box(one, texts=False)
            if not around or around[0] > box[2] or around[2] < box[0] or around[1] > box[3] or around[3] < box[1]:
                continue
            matrix = place.footprint_matrix(one)
            for pad in one.pads:
                if pad.kind == "npth" or not (pad.number or pad.net) or min(pad.width, pad.height) * view.scale < 11:
                    continue
                on = board_ops.pad_layers(pad, self.copper)
                if not on or not any(look.shows(layer) for layer in on) or (len(on) == 1 and on[0] != side and on[0] != look.active):
                    continue
                x, y = place.apply(matrix, pad.x, pad.y)
                px, py = view.to_px(x, y)
                turned = (one.angle + pad.angle) % 180
                wide, high = (pad.height, pad.width) if 45 < turned < 135 else (pad.width, pad.height)
                wide, high = wide * view.scale, high * view.scale
                if not (-wide < px < width + wide and -high < py < height + high):
                    continue
                self._words(painter, font, palette, px, py, wide, high, pad)
                left -= 1
                if left <= 0:
                    painter.restore()
                    return
        painter.restore()

    @staticmethod
    def _words(painter, font, palette, px, py, wide, high, pad):
        upright = high > 1.6 * wide  # (a tall pad: the words run up)
        painter.save()
        painter.translate(px, py)
        if upright:
            painter.rotate(-90)
            wide, high = high, wide
        net = pad.net.rsplit("/", 1)[-1] if pad.net else ""
        both = bool(pad.number and net) and high >= 20
        rows = [(pad.number or net, "pad_text")] if not both else [(pad.number, "pad_text"), (net, "net_text")]
        tall = high * (0.42 if both else 0.7)
        for number, (text, role) in enumerate(rows):
            size = max(1, min(tall, 1.55 * wide * 0.92 / max(1, len(text)), 26))
            if size < 7:
                continue
            font.setPixelSize(int(size))
            painter.setFont(font)
            painter.setPen(palette.colour(role))
            top = -high / 2 + (high * 0.5 * number if both else 0)
            painter.drawText(QtCore.QRectF(-wide / 2, top, wide, high * (0.5 if both else 1)), QtCore.Qt.AlignCenter, text)
        painter.restore()

    def paint_airwires(self, painter, view, palette, wires, role="airwire", strong=()):
        """`wires`: as ecad.connect gives them."""
        look = self.look
        if not look.airwires or not wires:
            return
        line = QtCore.QLineF
        thin = [line(a[0], a[1], b[0], b[1]) for net, a, b, _u, _v in wires if net not in look.quiet_nets and net not in strong]
        thick = [line(a[0], a[1], b[0], b[1]) for net, a, b, _u, _v in wires if net in strong]
        if thin:
            painter.setPen(QtGui.QPen(palette.colour(role, 0.75 if not strong else 0.35), 1.0 / view.scale))
            painter.drawLines(thin)
        if thick:
            painter.setPen(QtGui.QPen(palette.colour("probe"), 1.8 / view.scale))
            painter.drawLines(thick)

    @staticmethod
    def paint_findings(painter, view, palette, findings, chosen=None):
        """A ring at the place of each finding, always as big on the screen; of those that would lie on each other one, and
        no more than a person can tell apart."""
        x1, y1, x2, y2 = view.box(painter.device().width(), painter.device().height())
        spots, room, shown = set(), 8 / view.scale, []
        for one in findings:
            if one.place and one is not chosen and x1 <= one.place[0] <= x2 and y1 <= one.place[1] <= y2:
                spot = (int(one.place[0] // room), int(one.place[1] // room), one.severity == "error")
                if spot not in spots:
                    spots.add(spot)
                    shown.append(one)
        for one in shown[:MARKS] + ([chosen] if chosen is not None and chosen.place else []):
            role = "error" if one.severity == "error" else "warning"
            r = (11 if one is chosen else 7) / view.scale
            x, y = one.place
            k, wide = r * math.sqrt(0.5), (2.6 if one is chosen else 1.8) / view.scale
            painter.setBrush(palette.colour(role, 0.25))
            for pen in (QtGui.QPen(QtGui.QColor(0, 0, 0, 170), wide + 3 / view.scale), QtGui.QPen(palette.colour(role), wide)):  # (dark round it: seen on copper too)
                painter.setPen(pen)
                painter.drawEllipse(QtCore.QPointF(x, y), r, r)
                painter.drawLine(QtCore.QLineF(x - k, y - k, x + k, y + k))
        painter.setBrush(QtCore.Qt.NoBrush)


def render(design, width=1200, height=800, layers=None, below=False, box=None, airwires=True, findings=(), look="dark"):
    """The board as a QImage, without a window. `layers`: only these (the board's edge always)."""
    how = Look()
    how.below = below
    how.active = "B.Cu" if below else "F.Cu"
    if layers is not None:
        every = [one.name for one in design.board.layers] or list(design.board.copper)
        how.hidden = {name for name in every if name not in layers and name != "Edge.Cuts"}
    picture = Picture(design.board, how)
    wires = []
    if airwires:
        from .ecad import connect

        wires = connect.Connections(design.board).airwires()
    view = draw.View.around(box or picture.scene.bounds() or (0, 0, 100 * MM, 80 * MM), width, height, flip=below)
    palette = draw.Palette(look)
    image = draw.new_image(width, height, palette.colour(picture.scene.paper))
    painter = QtGui.QPainter(image)
    try:
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        draw.paint_scene(painter, picture.scene, view, width, height, palette)
        painter.setTransform(view.transform(), True)
        picture.paint_names(painter, view, palette, width, height)
        picture.paint_airwires(painter, view, palette, wires)
        picture.paint_findings(painter, view, palette, findings)
    finally:
        painter.end()
    return image
