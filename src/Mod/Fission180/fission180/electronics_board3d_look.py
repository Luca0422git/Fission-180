# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is printed on the 3D board: copper under the mask, bare pads and white print, as one picture on each side.

A picture and not bodies: any number of traces costs the same to show (Fusion does it so too). It is drawn from the board
as the fabrication files see it (ecad.items), hangs in the view of the board's body, so that it moves, hides and is
deleted with it, and is never picked: clicks go to the board. In between it is clear, so that the board's own colour and
a face that is lit show through. Made again only when what is on it changed and the 3D view is looked at."""

import hashlib
import os
import tempfile

import FreeCAD as App

from . import electronics, electronics_board3d, warn

PIXELS = 32  # for a mm
MOST = 3000  # pixels a side
ABOVE = 0.004  # mm over the board, besides the polygon offset
_SHOWN = {}  # (document, design) -> what is shown (texts)
NAME = "Fission180BoardPrint"


def image_of(design, back, pixels=PIXELS, everything=None):
    """(QImage with clear parts, its box on the board in nm) of one side, as seen from the front. `everything`: items.everything
    of the board, for who has it already."""
    from . import electronics_draw as draw
    from .compat import QtCore, QtGui
    from .ecad import board_ops, items, outline
    from .electronics_pcb_draw import _shape_prims

    board = design.board
    loops = outline.loops(board)
    box = board_ops.join_boxes(outline.box(one) for one in loops)
    if box is None:
        return None, None
    x1, y1, x2, y2 = box
    scale = min(pixels / 1e6, MOST / max(x2 - x1, y2 - y1))
    wide, high = max(1, round((x2 - x1) * scale)), max(1, round((y2 - y1) * scale))
    image = QtGui.QImage(wide, high, QtGui.QImage.Format_ARGB32_Premultiplied)
    image.fill(0)
    letter = "B" if back else "F"
    seen = {}
    for one in everything or items.everything(board):
        if one.layer in (letter + ".Cu", letter + ".Mask", letter + ".SilkS"):
            seen.setdefault(one.layer[2:], []).append(one)
    mask = electronics_board3d._mask(design, letter + ".Mask")
    copper = [p for one in seen.get("Cu", ()) for p in _shape_prims(one.shape, _lighter(mask))]
    bare = [p for one in seen.get("Mask", ()) for p in _shape_prims(one.shape, "#d9b45a")]
    silk = [p for one in seen.get("SilkS", ()) for p in _shape_prims(one.shape, "#1c1c1e" if mask in _LIGHT else "#f2f2ec")]
    holes = [p for one in items.holes(board) for p in _shape_prims(one.shape, "#000000")]
    painter = QtGui.QPainter(image)
    try:
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setTransform(QtGui.QTransform(scale, 0, 0, scale, -x1 * scale, -y1 * scale))
        palette = draw.Palette("dark")

        def paint(prims):
            if prims:
                draw.paint_items(painter, [draw.Item(None, "x", prims)], palette, scale)

        paint(copper)
        if bare and copper:  # (an opening shows copper only where there is some; elsewhere the bare board)
            over = QtGui.QImage(wide, high, QtGui.QImage.Format_ARGB32_Premultiplied)
            over.fill(0)
            second = QtGui.QPainter(over)
            second.setRenderHint(QtGui.QPainter.Antialiasing)
            second.setTransform(painter.transform())
            draw.paint_items(second, [draw.Item(None, "x", bare)], palette, scale)
            second.resetTransform()
            second.setCompositionMode(QtGui.QPainter.CompositionMode_DestinationIn)
            second.drawImage(0, 0, image)
            second.end()
            keep = painter.transform()
            painter.resetTransform()
            painter.drawImage(0, 0, over)
            painter.setTransform(keep)
        paint(silk)
        painter.setCompositionMode(QtGui.QPainter.CompositionMode_DestinationOut)
        paint(holes)
        beyond = QtGui.QPainterPath()  # (nothing is printed past the edge, or in a cut-out)
        beyond.addRect(x1 - 1e6, y1 - 1e6, x2 - x1 + 2e6, y2 - y1 + 2e6)
        for one in loops:
            if one.closed:
                beyond.addPolygon(QtGui.QPolygonF([QtCore.QPointF(*p) for p in one.ring]))
                beyond.closeSubpath()
        painter.fillPath(beyond, QtGui.QColor("#000000"))
    finally:
        painter.end()
    return image, box


_LIGHT = {electronics_board3d.MASKS["white"], electronics_board3d.MASKS["yellow"]}


def _lighter(color):
    r, g, b = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(min(255, round(c * 1.3 + 8)) for c in (r, g, b))


def _texture(coin, image):
    from .compat import QtGui

    image = image.convertToFormat(QtGui.QImage.Format_RGBA8888).mirrored(False, True)
    data = bytes(image.constBits())[: image.width() * image.height() * 4]
    tex = coin.SoTexture2()
    tex.image.setValue(coin.SbVec2s(image.width(), image.height()), 4, data)
    tex.model = coin.SoTexture2.MODULATE
    tex.wrapS = tex.wrapT = coin.SoTexture2.CLAMP
    return tex


def _node(design):
    from pivy import coin

    from .ecad import items

    everything = items.everything(design.board)
    root = coin.SoSeparator()
    root.setName(NAME)
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE
    root.addChild(pick)
    offset = coin.SoPolygonOffset()
    offset.factor = offset.units = -1.0
    root.addChild(offset)
    material = coin.SoMaterial()
    material.diffuseColor.setValue(1.0, 1.0, 1.0)
    material.specularColor.setValue(0.25, 0.25, 0.25)
    material.shininess = 0.4
    root.addChild(material)
    for back in (False, True):
        image, box = image_of(design, back, everything=everything)
        if image is None:
            continue
        side = coin.SoSeparator()
        side.addChild(_texture(coin, image))
        _back, corners, spots = _sides(design, box)[back]
        coords = coin.SoCoordinate3()
        coords.point.setValues(0, 4, corners)
        uv = coin.SoTextureCoordinate2()
        uv.point.setValues(0, 4, spots)
        normal = coin.SoNormal()
        normal.vector.setValue(0, 0, -1 if back else 1)
        bind = coin.SoNormalBinding()
        bind.value = coin.SoNormalBinding.OVERALL
        faces = coin.SoFaceSet()
        faces.numVertices.setValue(4)
        for one in (uv, normal, bind, coords, faces):
            side.addChild(one)
        root.addChild(side)
    return root


def _sides(design, box, above=ABOVE):
    """[(back, its four corners, where they are in its picture)] of the two pictures, in the board's own frame."""
    high = electronics_board3d.top_of(design)
    a, b = electronics_board3d.spot(design, box[0], box[3]), electronics_board3d.spot(design, box[2], box[1])
    out = []
    for back in (False, True):
        z = -above if back else high + above
        corners = [(a.x, a.y, z), (b.x, a.y, z), (b.x, b.y, z), (a.x, b.y, z)]
        spots = [(0, 0), (1, 0), (1, 1), (0, 1)]
        out.append((back, corners[::-1], spots[::-1]) if back else (back, corners, spots))
    return out


def _board_of(body):
    """The electronics design whose board this body is, or None."""
    if body is None or body.TypeId != "PartDesign::Body" or not any(getattr(one, electronics_board3d.KEY, "") for one in body.Group):
        return None
    for obj in electronics.designs(body.Document):
        board = electronics_board3d.component(obj)
        if board is not None and next((one for one in board.Group if one.TypeId == "PartDesign::Body"), None) is body:
            return obj
    return None


def mark_of(body):
    """What the print on this body depends on; "" when it has none."""
    obj = _board_of(body)
    if obj is None or electronics.read(obj).link.options.get("plain"):
        return ""
    return hashlib.sha1("\n".join(_shown_by(obj)).encode()).hexdigest()


def pictures_of(body, above=0.02):
    """The print for a render or an exported scene: [{"file": a PNG with clear parts, "points", "triangles", "normal", "uvs": one
    for each corner of the triangles}] in the body's own frame; [] for every body that is no board, or whose print is off."""
    global _FOLDER
    mark = mark_of(body)
    if not mark:
        return []
    design = electronics.read(_board_of(body))
    if _FOLDER is None:
        _FOLDER = tempfile.TemporaryDirectory(prefix="fission180-print-")  # (gone with the program)
    everything, out = None, []
    for back in (False, True):
        path = os.path.join(_FOLDER.name, "%s-%s.png" % (mark[:16], "back" if back else "front"))
        if path not in _BOXES or not os.path.isfile(path):
            if everything is None:
                from .ecad import items

                everything = items.everything(design.board)
            image, box = image_of(design, back, everything=everything)
            if image is None or not image.save(path, "PNG"):
                continue
            _BOXES[path] = box
        _back, points, uvs = _sides(design, _BOXES[path], above)[back]
        out.append({"file": path, "points": points, "triangles": [(0, 1, 2), (0, 2, 3)], "normal": (0, 0, -1 if back else 1), "uvs": [uvs[n] for n in (0, 1, 2, 0, 2, 3)]})
    return out


_FOLDER, _BOXES = None, {}


def _shown_by(obj):
    names = ("design", "board", "board_footprints", "board_tracks", "board_vias", "board_zones", "board_graphics")
    texts = electronics.texts_of(obj)
    return tuple(texts[name] for name in names)


def refresh(obj):
    """The print as the board is now. -> True when it was made again."""
    if not App.GuiUp:
        return False
    try:
        board = electronics_board3d.component(obj)
        body = next((one for one in board.Group if one.TypeId == "PartDesign::Body"), None) if board is not None else None
        step = electronics_board3d._shape_step(body) if body is not None else None
        key = obj.Document.Name, obj.Name
        if step is None:
            _SHOWN.pop(key, None)
            return False
        now = (step.Name, _shown_by(obj))
        switch = step.ViewObject.SwitchNode
        design = electronics.read(obj)
        plain = bool(design.link.options.get("plain"))
        if _SHOWN.get(key) == now and _hung(switch) != plain:
            return False
        node = None if plain else _node(design)
        for n in range(switch.getNumChildren()):
            mode = switch.getChild(n)
            _take_off(mode)
            if node is not None and n in (0, 1):  # Flat Lines and Shaded: the modes with faces
                mode.addChild(node)
        _SHOWN[key] = now
        return True
    except Exception as exc:
        warn("3D board, the print on it: %s" % exc)
        return False


def hung(obj):
    """Whether the board shows its print."""
    board = electronics_board3d.component(obj)
    body = next(one for one in board.Group if one.TypeId == "PartDesign::Body")
    return _hung(electronics_board3d._shape_step(body).ViewObject.SwitchNode)


def _hung(switch):
    return any(child.getName().getString() == NAME for n in range(switch.getNumChildren()) for child in _children(switch.getChild(n)))


def _children(group):
    return [group.getChild(k) for k in range(group.getNumChildren())] if hasattr(group, "getNumChildren") else []


def _take_off(group):
    for child in _children(group):
        if child.getName().getString() == NAME:
            group.removeChild(child)
