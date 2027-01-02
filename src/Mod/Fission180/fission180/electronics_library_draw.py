# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Library editor's pictures: a library symbol, a footprint and a 3D model over its pads, as electronics_draw scenes.

    symbol_scene(symbol, unit)      y up in the library, down in the picture; keys ("pin", n), ("graphic", n), ("field", name)
    footprint_scene(footprint)      keys ("pad", n), ("graphic", n), ("field", name)
    ModelViews(footprint, shape, colours)      the model from above, from the front and from the right: .scene(), .paint for
                                              Canvas.overlays; key ("model", 0)"""

import math

from . import electronics_draw as draw
from . import electronics_sch_draw as sch_draw
from .compat import QtCore, QtGui
from .ecad import items, lib_ops, place, stroke_font
from .ecad import model as m
from .electronics_draw import Item, Layer, Scene
from .electronics_pcb_draw import TITLES, Picture, _shape_prims
from .i18n import shown, tr

MM = 1_000_000
UP = (1, 0, 0, -1, 0, 0)  # the library's y up -> the picture's y down
# how the layers lie on each other; the ones a footprint has besides go on top
ORDER = ("B.CrtYd", "B.Fab", "B.SilkS", "B.Cu", "F.CrtYd", "F.Fab", "F.Cu", "pads", "holes", "npth", "F.SilkS")
QUIET = {"F.Mask", "B.Mask", "F.Paste", "B.Paste", "F.Adhes", "B.Adhes"}  # (they follow the pads: they would only hide them)


PIN_KINDS = {
    "input": tr("input", about="kind of a pin"), "output": tr("output", about="kind of a pin"), "bidirectional": tr("bidirectional", about="kind of a pin"),
    "tri_state": tr("tri state", about="kind of a pin"), "passive": tr("passive", about="kind of a pin"), "free": tr("free", about="kind of a pin"),
    "unspecified": tr("unspecified", about="kind of a pin"), "power_in": tr("power in", about="kind of a pin"), "power_out": tr("power out", about="kind of a pin"),
    "open_collector": tr("open collector"), "open_emitter": tr("open emitter"), "no_connect": tr("no connect", about="kind of a pin"),
}  # fmt: skip


# ------------------------------------------------------------------------------------------------- the symbol
def symbol_items(symbol, unit=1, body=1, only=None):
    """The Items of a symbol; `only`: just these keys."""
    out = []

    def wanted(key, one):
        return (only is None or key in only) and getattr(one, "unit", 0) in (0, unit) and getattr(one, "body", 0) in (0, body)

    for n, one in enumerate(symbol.graphics):
        key = ("graphic", n)
        if not wanted(key, one):
            continue
        behind, front = sch_draw.graphic_prims(one, UP, "symbol", 254_000)
        if behind:
            out.append(Item(key, "fill", behind))
        out.append(Item(key, "symbols", front, 1))
    for n, pin in enumerate(symbol.pins):
        key = ("pin", n)
        if not wanted(key, pin):
            continue
        c, s = place.cos_sin(pin.angle)
        x, y = pin.x, -pin.y
        lines, texts = sch_draw.pin_prims(pin, x, y, c, -s, symbol)
        if pin.hidden:
            lines = [one[:3] + ("field",) + one[4:] if one[0] == "line" else one for one in lines]
        name = pin.number + ("" if pin.name == "~" else " " + pin.name)
        kind = PIN_KINDS.get(pin.kind) or pin.kind.replace("_", " ")
        words = tr("Pin {pin}, {kind}, hidden", pin=name, kind=kind) if pin.hidden else tr("Pin {pin}, {kind}", pin=name, kind=kind)
        out.append(Item(key, "symbols", lines, 2, tip=words))
        out.append(Item(key, "joints", [("ring", x, y, 400_000, 130_000, "pin_open")], 3, tip=words))  # the end where a wire joins
        out.append(Item(key, "texts", texts, 2))
    for one in symbol.fields:
        key = ("field", one.name)
        if (only is None or key in only) and one.name in ("Reference", "Value") and not one.hidden and one.value:
            text = one.value + ("?" if one.name == "Reference" and not symbol.power else "")
            role = "reference" if one.name == "Reference" else "value"
            out.append(Item(key, "texts", [draw.text_of(text, one.x, -one.y, _left(one.style), role, one.angle)], 4))
    return out


def _left(style):
    made = style.copy()
    made.justify = made.justify or "left"
    return made


def symbol_scene(symbol, unit=1, body=1):
    layers = sch_draw.layers()
    layers.insert(0, Layer("zero", "grid_major", pickable=False, lit=False))
    return Scene(layers, [_zero(STEP_ZERO)] + symbol_items(symbol, unit, body))


STEP_ZERO = 1_270_000


def _zero(size):
    """The mark of the drawing's own zero."""
    return Item(None, "zero", [("line", [(-size, 0), (size, 0)], 0, None), ("line", [(0, -size), (0, size)], 0, None)])


# ------------------------------------------------------------------------------------------------- the footprint
def footprint_items(footprint, only=None, names=True):
    board = m.Board(layers=m.default_layers(2))
    alone = m.BoardFootprint(uid="library", fields=footprint.fields, name=footprint.name, library=footprint.library, pads=footprint.pads)
    copper, out = board.copper, []
    for n, pad in enumerate(footprint.pads):
        key = ("pad", n)
        if only is not None and key not in only:
            continue
        words = tr("Pad {number}", number=pad.number) if pad.number else tr("A hole without copper") if pad.kind == "npth" else tr("A pad without a number")
        seen = False
        for made in items.of_pad(pad, alone, board, copper):
            if made.layer in QUIET:
                continue
            if made.kind in ("hole", "npth"):
                out.append(Item(key, "holes", _shape_prims(made.shape), 2, tip=words))
                if made.kind == "npth":
                    out.append(Item(key, "npth", [("line", list(Picture._round(made.shape)), 0, "npth")], 2, tip=words))
                continue
            through = pad.drill > 0 and made.layer.endswith(".Cu")
            if through and seen:
                continue
            seen = seen or through
            out.append(Item(key, "pads" if through else made.layer, _shape_prims(made.shape), 2, tip=words))
        if names and pad.number:
            at = place.pad_matrix(alone, pad)
            x, y = place.apply(at, pad.offset_x, pad.offset_y)
            size = min(min(pad.width, pad.height) * 0.62, max(pad.width, pad.height) * 0.9 / max(1, len(pad.number)))
            out.append(Item(None, "names", [("text", x, y, pad.number, size, None, 0, "middle", "middle")]))
    for n, one in enumerate(footprint.graphics):
        key = ("graphic", n)
        if only is not None and key not in only or one.hidden or one.layer in QUIET:
            continue
        if one.kind == "text" and one.points:
            if one.text == "${REFERENCE}":
                continue  # (the part's own number, small on the document layer: only noise here)
            prims = [draw.text_of(items.shown_text(one.text, None, alone), *one.points[0], one.style or m.TextStyle(), None, items.upright(one.angle))]
        else:
            prims = [prim for shape in items.graphic_shapes(one) for prim in _shape_prims(shape)]
        if prims:
            out.append(Item(key, one.layer or "F.SilkS", prims, 1, tip=TITLES.get(one.layer, one.layer)))
    for one in footprint.fields:
        key = ("field", one.name)
        if one.name in ("Reference", "Value") and one.layer and not one.hidden and one.value and (only is None or key in only):
            out.append(Item(key, one.layer, [draw.text_of(one.value, one.x, one.y, one.style, None, items.upright(one.angle))], 1))
    return out


def footprint_layers(made, faint=1.0):
    names = list(dict.fromkeys(item.layer for item in made))
    colours = {"pads": "pad", "holes": "hole"}
    out = [Layer("zero", "grid_major", pickable=False, lit=False)]
    for name in [one for one in ORDER if one in names] + sorted(one for one in names if one not in ORDER and one != "names"):
        out.append(Layer(name, colours.get(name, name), faint if name != "holes" else 1.0))
    return out + [Layer("names", "text", 0.95 * faint, pickable=False, lit=False)]


def footprint_scene(footprint, names=True):
    made = footprint_items(footprint, None, names)
    return Scene(footprint_layers(made), made + [_zero(600_000)])


# ------------------------------------------------------------------------------------------------- the 3D model
THICK = int(1.6 * MM)  # the board's edge as it is drawn
LIGHT = (-0.35, 0.45, 0.82)


def _drawn(text):
    """The words as they stand in the picture: translated when the program's own letters (ecad/stroke_font.py) have all of them."""
    said = shown(text)
    return said if all(c.isspace() or stroke_font.has(c) for c in said) else str(text)


class ModelViews:
    """The 3D model over its pads, from above, from the front (under it) and from the right (beside it), each side view with
    the board's edge: so that height, place and turn can be seen and set. `shape` in mm, y up, placed as on the board."""

    def __init__(self, footprint, shape=None, colours=()):
        self.footprint = footprint
        self.box = None
        self.faces = _triangles(shape, colours) if shape is not None else []
        if self.faces:
            points = [p for _n, _c, corners in self.faces for p in corners]
            self.box = tuple(f(p[k] for p in points) for f in (min, max) for k in range(3))
        self._images = {}
        pads = lib_ops.pads_box(footprint) or (-MM, -MM, MM, MM)
        box = self.box or (0, 0, 0, 0, 0, 1)
        self.left, self.right = min(pads[0], int(box[0] * MM)), max(pads[2], int(box[3] * MM))
        self.top, self.bottom = min(pads[1], int(-box[4] * MM)), max(pads[3], int(-box[1] * MM))
        high = max(int(box[5] * MM), 1 * MM)
        # (the views stand apart by what is in them: the words have their room between them)
        self.word = max(500_000, min(1_200_000, int(0.06 * max(self.right - self.left, self.bottom - self.top, 6 * MM))))
        gap = 2 * MM + 3 * self.word
        self.front = self.bottom + gap + high  # the picture's y of the board's top in the view from the front
        self.side = self.right + 2 * MM + max(int(-box[2] * MM), 0) + THICK + 9 * self.word  # its x in the view from the right

    def spots(self):
        """{view: (x1, y1, x2, y2) in the picture} of the model."""
        if self.box is None:
            return {}
        x1, y1, z1, x2, y2, z2 = (v * MM for v in self.box)
        return {
            "top": (x1, -y2, x2, -y1), "front": (x1, self.front - z2, x2, self.front - z1),
            "side": (self.side + z1, -y2, self.side + z2, -y1),
        }

    def scene(self):
        made = [one for one in footprint_items(self.footprint, None, False) if not (one.key and one.key[0] == "field")]
        for one in made:
            one.key = None  # (only looked at here)
        thick, edge = THICK, MM
        board = [
            _rect(self.left - edge, self.front, self.right + edge, self.front + thick),
            _rect(self.side - thick, self.top - edge, self.side, self.bottom + edge),
        ]
        out = made + [Item(None, "slab", [("area", [ring], "board")]) for ring in board]
        copper = 70_000
        for pad in self.footprint.pads:
            if pad.kind == "npth":
                continue
            x1, y1, x2, y2 = (int(v * MM) for v in lib_ops.draft._pad_box(pad))
            deep = thick + copper if pad.kind == "thru" else 0
            prims = [("area", [_rect(x1, self.front - copper, x2, self.front)], "F.Cu"), ("area", [_rect(self.side, y1, self.side + copper, y2)], "F.Cu")]
            if deep:
                prims += [("area", [_rect(x1, self.front + thick, x2, self.front + deep)], "F.Cu"), ("area", [_rect(self.side - deep, y1, self.side - thick, y2)], "F.Cu")]
            out.append(Item(None, "slab", prims))
        words = {
            "top": tr("The 3D model from above: drag it"), "front": tr("The 3D model from the front: drag it"),
            "side": tr("The 3D model from the right: drag it"),
        }
        spots = self.spots()
        for view, (x1, y1, x2, y2) in spots.items():
            ring = _rect(int(x1), int(y1), int(x2), int(y2))
            out.append(Item(("model", 0), "model", [("line", ring + [ring[0]], 0, "ghost", "dash")], 3, ring, words[view]))
        size, middle = self.word, (self.left + self.right) / 2
        for x, y, text in (
            (middle, self.top - edge - size, tr("From above")), (middle, self.front + thick + 1.6 * size, tr("From the front")),
            (self.side, self.bottom + edge + 1.6 * size, tr("From the right")),
        ):
            out.append(Item(None, "words", [("text", x, y, _drawn(text), size, None, 0, "middle", "middle")]))
        layers = footprint_layers(made)[:-1] + [Layer("slab", "board", pickable=False), Layer("words", "text_dim", pickable=False, lit=False), Layer("model", "ghost")]
        return Scene(layers, out + [_zero(600_000)])

    def paint(self, painter, view, palette):
        """The model itself, shaded (a function for Canvas.overlays)."""
        for name, (x1, y1, x2, y2) in self.spots().items():
            image = self._images.get(name) or self._images.setdefault(name, self._image(name))
            if image is not None:
                painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
                painter.setOpacity(0.86 if name == "top" else 1.0)
                painter.drawImage(QtCore.QRectF(x1, y1, max(x2 - x1, 1), max(y2 - y1, 1)), image)
        painter.setOpacity(1.0)

    def _image(self, name):
        """One view of the model, the far faces first."""
        x1, y1, z1, x2, y2, z2 = self.box
        # (which way it looks: the number of the axis towards the eye and its sign, and how a point goes to the picture)
        axis, sign, put, wide, high = {
            "top": (2, 1, lambda p: (p[0] - x1, y2 - p[1]), x2 - x1, y2 - y1),
            "front": (1, -1, lambda p: (p[0] - x1, z2 - p[2]), x2 - x1, z2 - z1),
            "side": (0, 1, lambda p: (p[2] - z1, y2 - p[1]), z2 - z1, y2 - y1),
        }[name]
        scale = min(900 / max(wide, high, 1e-6), 400)
        image = QtGui.QImage(max(1, math.ceil(wide * scale)), max(1, math.ceil(high * scale)), QtGui.QImage.Format_ARGB32_Premultiplied)
        image.fill(QtCore.Qt.transparent)
        painter = QtGui.QPainter(image)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        seen = [one for one in self.faces if one[0][axis] * sign > 0.02]
        seen.sort(key=lambda one: sign * sum(p[axis] for p in one[2]))
        try:
            for normal, colour, corners in seen:
                light = 0.45 + 0.55 * max(0.0, sum(a * b for a, b in zip(_seen_from(normal, name), LIGHT)))
                made = QtGui.QColor(*(min(255, int(c * light)) for c in colour))
                painter.setPen(QtGui.QPen(made, 0.8))
                painter.setBrush(made)
                painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(*(v * scale for v in put(p))) for p in corners]))
        finally:
            painter.end()
        return image


def _seen_from(normal, view):
    """A direction in the frame of the picture: to the right, up, to the eye."""
    x, y, z = normal
    return {"top": (x, y, z), "front": (x, z, -y), "side": (z, y, x)}[view]


def _rect(x1, y1, x2, y2):
    return [(int(x1), int(y1)), (int(x2), int(y1)), (int(x2), int(y2)), (int(x1), int(y2))]


def _triangles(shape, colours):
    """[(normal, (r, g, b), 3 corners)] of a FreeCAD shape, coarser for a big one."""
    out = []
    box = shape.BoundBox
    if box.DiagonalLength <= 0:
        return out
    fine = max(0.01, box.DiagonalLength / (400 if len(shape.Faces) < 2000 else 120))
    for n, face in enumerate(shape.Faces):
        text = colours[n][0] if n < len(colours) else "#8c8c94"
        colour = tuple(int(text[k:k + 2], 16) for k in (1, 3, 5))
        try:
            points, triangles = face.tessellate(fine)
        except Exception:
            continue
        points = [(p.x, p.y, p.z) for p in points]
        for a, b, c in triangles:
            a, b, c = points[a], points[b], points[c]
            u, v = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
            normal = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            long = math.sqrt(sum(k * k for k in normal))
            if long > 1e-12:
                out.append((tuple(k / long for k in normal), colour, (a, b, c)))
    return out
