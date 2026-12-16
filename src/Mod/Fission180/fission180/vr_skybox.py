# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's skyboxes: something to look at in the void (Luca, 2026-12-12: "a vaporwave skybox, a
matrix one with falling text, a gradient, maybe a geometric city. Nothing crazy. Nothing that's
going to take away from GPU and CPU resources"; then "make all of them").

Skybox.switch goes first in the room's scene (vr_room.Room): it is drawn before everything else
and without the depth buffer (it neither hides nor is hidden by depth), so everything VR draws
is in front of it, however far. Skybox.update(head, time) every frame: it follows the head's
position, never its turn (it looks infinitely far away), and slides the matrix's texture.
Skybox.show(kind, look, roles) picks one (vr_skybox_core.KINDS) or None; the room hides it
whenever a green-screen colour is keyed out (vr_settings.keying()).

Cheap: a few hundred triangles each (vr_skybox_core.triangles), the textures painted once with
QPainter when a skybox is first shown in a look (and again only when the look changes), opaque
(red, green, blue only: Coin then draws them in order, never as see-through things after the
design), the matrix animated by moving its texture, never by painting it again.

The shapes and colours are in vr_skybox_core.py, unit tested. Pictures of each:
docs/fission180/vr-feedback/skybox-*.png (tools/fission180/vr_skybox_pictures.py).
"""

import random

from . import vr_skybox_core as core

TEXTURE_PX = 512  # the matrix's characters
WINDOWS_PX = 256  # the city's windows
WINDOWS_ACROSS = 5  # windows across (and floors up) the window texture


def _qt():
    from PySide6 import QtCore, QtGui

    return QtCore, QtGui


def _rgb(value):
    return core._rgb(value)


# -- textures --------------------------------------------------------------------------------------
def rgb_texture(image, texture=None):
    """An SoTexture2 of a QImage's red, green and blue (no alpha: an opaque texture), repeating
    both ways, multiplied by the base colour (white: as painted)."""
    from pivy import coin

    _QtCore, QtGui = _qt()
    rgb = image.convertToFormat(QtGui.QImage.Format_RGB888).mirrored(False, True)  # (OpenGL: bottom row first)
    w, h = rgb.width(), rgb.height()
    line = rgb.bytesPerLine()
    raw = bytes(rgb.constBits())[: line * h]
    if line != w * 3:
        raw = b"".join(raw[y * line : y * line + w * 3] for y in range(h))
    if texture is None:
        texture = coin.SoTexture2()
    texture.model = coin.SoTexture2.MODULATE
    texture.wrapS = coin.SoTexture2.REPEAT
    texture.wrapT = coin.SoTexture2.REPEAT
    texture.image.setValue(coin.SbVec2s(w, h), 3, raw[: w * h * 3])
    return texture


def matrix_image(colours, px=TEXTURE_PX, seed=7):
    """The matrix's characters (vr_skybox_core.matrix_glyphs), mirrored, green on black: a
    QImage that repeats both ways."""
    QtCore, QtGui = _qt()
    image = QtGui.QImage(px, px, QtGui.QImage.Format_RGB32)
    image.fill(QtGui.QColor(colours["ground"]))
    columns = core.matrix_glyphs(seed, core.MATRIX_COLUMNS, core.MATRIX_ROWS)
    cw = px / float(core.MATRIX_COLUMNS)
    ch = px / float(core.MATRIX_ROWS)
    painter = QtGui.QPainter(image)
    try:
        painter.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        font = QtGui.QFont("DejaVu Sans Mono")
        font.setStyleHint(QtGui.QFont.Monospace)
        font.setPixelSize(max(8, int(ch * 0.86)))
        font.setBold(True)
        painter.setFont(font)
        glyph, head = _rgb(colours["glyph"]), _rgb(colours["glyph_head"])
        for c, column in enumerate(columns):
            for r, (char, brightness) in enumerate(column):
                if brightness <= 0.0 or not char:
                    continue
                if brightness >= 1.0:
                    rgb = head
                else:
                    rgb = tuple(g * brightness for g in glyph)
                painter.setPen(QtGui.QColor.fromRgbF(*rgb))
                painter.save()
                painter.translate((c + 0.5) * cw, (r + 0.5) * ch)
                painter.scale(-1.0, 1.0)  # (mirrored, as the film's)
                painter.drawText(QtCore.QRectF(-cw / 2.0, -ch / 2.0, cw, ch), QtCore.Qt.AlignCenter, char)
                painter.restore()
    finally:
        painter.end()
    return image


def windows_image(colours, px=WINDOWS_PX, seed=5):
    """A facade with WINDOWS_ACROSS x WINDOWS_ACROSS windows, some lit: a QImage that repeats
    both ways (the city's near buildings)."""
    QtCore, QtGui = _qt()
    image = QtGui.QImage(px, px, QtGui.QImage.Format_RGB32)
    facade = QtGui.QColor(colours["facade"])
    image.fill(facade)
    rng = random.Random(seed)
    cell = px / float(WINDOWS_ACROSS)
    dark = QtGui.QColor.fromRgbF(*(min(1.0, c * 1.35 + 0.02) for c in _rgb(colours["facade"])))
    painter = QtGui.QPainter(image)
    try:
        painter.setPen(QtCore.Qt.NoPen)
        for i in range(WINDOWS_ACROSS):
            for j in range(WINDOWS_ACROSS):
                roll = rng.random()
                if roll < 0.28:
                    colour = QtGui.QColor(colours["window"])
                elif roll < 0.36:
                    colour = QtGui.QColor(colours["window_alt"])
                else:
                    colour = dark
                painter.setBrush(colour)
                painter.drawRect(QtCore.QRectF(i * cell + cell * 0.22, j * cell + cell * 0.2, cell * 0.56, cell * 0.5))
    finally:
        painter.end()
    return image


# -- shapes ----------------------------------------------------------------------------------------
def _faces(coin, points, polygons, colours=None, uv=None):
    """A separator drawing polygons (index tuples into points); colours: (r, g, b) 0..1 per
    point; uv: (u, v) per point (a texture before it in the scene)."""
    sep = coin.SoSeparator()
    coords = coin.SoCoordinate3()
    coords.point.setValues(0, len(points), [tuple(p) for p in points])
    sep.addChild(coords)
    if colours is not None:
        base = coin.SoBaseColor()
        base.rgb.setValues(0, len(colours), [tuple(c) for c in colours])
        sep.addChild(base)
        binding = coin.SoMaterialBinding()
        binding.value = coin.SoMaterialBinding.PER_VERTEX_INDEXED
        sep.addChild(binding)
    if uv is not None:
        coords2 = coin.SoTextureCoordinate2()
        coords2.point.setValues(0, len(uv), [tuple(t) for t in uv])
        sep.addChild(coords2)
        binding = coin.SoTextureCoordinateBinding()
        binding.value = coin.SoTextureCoordinateBinding.PER_VERTEX_INDEXED
        sep.addChild(binding)
    index = []
    for polygon in polygons:
        index.extend(int(i) for i in polygon)
        index.append(-1)
    faces = coin.SoIndexedFaceSet()
    faces.coordIndex.setValues(0, len(index), index)
    sep.addChild(faces)
    return sep


def _white(coin, sep):
    white = coin.SoBaseColor()
    white.rgb.setValue(1.0, 1.0, 1.0)
    sep.addChild(white)


def _dome(coin, colours, latitudes=core.LATITUDES, shape=None):
    """The dome in the colours' ramp (shape: (points, triangles, elevations), core.dome's by
    default)."""
    points, tris, elevations = shape or core.dome(core.RADIUS, core.AROUND, latitudes=latitudes)
    return _faces(coin, points, tris, colours=[core.ramp(colours["stops"], e) for e in elevations])


def _quads(coin, quads, colour=None, uvs=None, texture=None):
    """Quads (4 points each) in one face set: in one flat colour, or textured with uvs."""
    sep = coin.SoSeparator()
    if texture is not None:
        _white(coin, sep)
        sep.addChild(texture)
    elif colour is not None:
        base = coin.SoBaseColor()
        base.rgb.setValue(*_rgb(colour))
        sep.addChild(base)
    points, polygons, coords = [], [], []
    for k, quad in enumerate(quads):
        polygons.append(tuple(range(len(points), len(points) + 4)))
        points.extend(quad)
        if uvs is not None:
            coords.extend(uvs[k])
    sep.addChild(_faces(coin, points, polygons, uv=coords if uvs is not None else None))
    return sep


def build_gradient(coin, colours, _skybox=None):
    sep = coin.SoSeparator()
    sep.addChild(_dome(coin, colours))
    return sep


def build_vaporwave(coin, colours, _skybox=None):
    sep = coin.SoSeparator()
    sep.addChild(_dome(coin, colours))
    quads, shade = core.sun_bands(core.RADIUS)
    points, polygons, tints = [], [], []
    for quad, (top, bottom) in zip(quads, shade):
        polygons.append(tuple(range(len(points), len(points) + 4)))
        points.extend(quad)
        a = _rgb(core.mix(colours["sun_top"], colours["sun_bottom"], top))
        b = _rgb(core.mix(colours["sun_top"], colours["sun_bottom"], bottom))
        tints.extend([a, a, b, b])
    sep.addChild(_faces(coin, points, polygons, colours=tints))
    grid = coin.SoSeparator()
    style = coin.SoDrawStyle()
    style.lineWidth = 2.0
    grid.addChild(style)
    lines = core.floor_grid(core.RADIUS)
    ends, tints = [], []
    for a, b, fa, fb in lines:
        ends.extend([a, b])
        tints.append(_rgb(core.mix(colours["grid"], colours["grid_far"], fa)))
        tints.append(_rgb(core.mix(colours["grid"], colours["grid_far"], fb)))
    coords = coin.SoCoordinate3()
    coords.point.setValues(0, len(ends), ends)
    grid.addChild(coords)
    base = coin.SoBaseColor()
    base.rgb.setValues(0, len(tints), tints)
    grid.addChild(base)
    # one SoIndexedLineSet (Coin draws it as one vertex array, not a glBegin / glEnd per segment);
    # its colours per vertex through the same indices (no materialIndex): the same colour per end
    binding = coin.SoMaterialBinding()
    binding.value = coin.SoMaterialBinding.PER_VERTEX_INDEXED
    grid.addChild(binding)
    line_set = coin.SoIndexedLineSet()
    index = []
    for i in range(len(lines)):
        index.extend((2 * i, 2 * i + 1, -1))
    line_set.coordIndex.setValues(0, len(index), index)
    grid.addChild(line_set)
    sep.addChild(grid)
    return sep


def build_matrix(coin, colours, skybox=None):
    sep = coin.SoSeparator()
    sep.addChild(_dome(coin, colours, shape=core.matrix_dome()))  # (none of it behind the strips)
    texture = rgb_texture(matrix_image(colours))
    groups = [[] for _speed in core.MATRIX_SPEEDS]
    for i, strip in enumerate(core.strips()):
        groups[i % len(groups)].append(strip)
    for speed, group in zip(core.MATRIX_SPEEDS, groups):
        part = coin.SoSeparator()
        _white(coin, part)
        part.addChild(texture)
        slide = coin.SoTexture2Transform()
        part.addChild(slide)
        points, polygons, uv = [], [], []
        for quad, coords in group:
            polygons.append(tuple(range(len(points), len(points) + 4)))
            points.extend(quad)
            uv.extend(coords)
        part.addChild(_faces(coin, points, polygons, uv=uv))
        sep.addChild(part)
        if skybox is not None:  # (its field looked up once: Skybox.update sets it every frame)
            skybox._scrolls.append((slide, speed, slide.getField("translation")))
    return sep


def build_city(coin, colours, _skybox=None):
    sep = coin.SoSeparator()
    sep.addChild(_dome(coin, colours))
    far = core.building_quads(core.buildings(4, *core.FAR_RING, heights=core.FAR_HEIGHTS), core.FAR_RING[1])
    sep.addChild(_quads(coin, [q for q, _size in far], colour=colours["far"]))
    near = core.building_quads(core.buildings(3, *core.NEAR_RING), core.NEAR_RING[1])
    texture = rgb_texture(windows_image(colours))
    uvs = []
    for _quad, (width, height) in near:
        u, v = width / core.WINDOW_TILE_M, height / core.WINDOW_TILE_M
        uvs.append([(0.0, 0.0), (u, 0.0), (u, v), (0.0, v)])
    sep.addChild(_quads(coin, [q for q, _size in near], uvs=uvs, texture=texture))
    return sep


BUILD = {"gradient": build_gradient, "vaporwave": build_vaporwave, "matrix": build_matrix, "city": build_city}


class Skybox:
    """The skybox of the room (the module's text). switch: its node, first in the room."""

    def __init__(self):
        from pivy import coin

        self.coin = coin
        self.kind = None  # the skybox shown (None: none)
        self._key = None  # the look its colours are in
        self._built = {}  # kind -> its child of self.kinds
        self._scrolls = []  # the matrix's (SoTexture2Transform, speed, its translation field)
        self._at = None
        sep = coin.SoSeparator()
        depth = coin.SoDepthBuffer()  # (behind everything: no depth test, nothing written)
        depth.test = False
        depth.write = False
        sep.addChild(depth)
        self.place = coin.SoTranslation()
        sep.addChild(self.place)
        # (set every frame the head moves: looked up once, pivy's node.field looks it up by name)
        self._place_at = self.place.getField("translation")
        model = coin.SoLightModel()
        model.model = coin.SoLightModel.BASE_COLOR
        sep.addChild(model)
        self.kinds = coin.SoSwitch()
        self.kinds.whichChild = coin.SO_SWITCH_NONE
        sep.addChild(self.kinds)
        self.switch = coin.SoSwitch()
        self.switch.addChild(sep)
        self.switch.whichChild = coin.SO_SWITCH_NONE

    def shown(self):
        return self.switch.whichChild.getValue() == self.coin.SO_SWITCH_ALL

    def show(self, kind, look="dark", roles=None):
        """kind (vr_skybox_core.KINDS) in the colours of a look ("dark", "light", "neon";
        roles: vr_look.roles of it), or None: no skybox. Built the first time it is shown in
        that look."""
        coin = self.coin
        if kind not in core.KINDS:
            self.kind = None
            self.switch.whichChild = coin.SO_SWITCH_NONE
            return
        key = (look, tuple(sorted((roles or {}).items())))
        if key != self._key:  # (another look: everything built again, in its colours)
            self.kinds.whichChild = coin.SO_SWITCH_NONE
            self.kinds.removeAllChildren()
            self._built, self._scrolls, self._key = {}, [], key
        if kind not in self._built:
            node = BUILD[kind](coin, core.palette(kind, look, roles), self)
            self._built[kind] = self.kinds.getNumChildren()
            self.kinds.addChild(node)
        if self.kinds.whichChild.getValue() != self._built[kind]:
            self.kinds.whichChild = self._built[kind]
        self.kind = kind
        if self.switch.whichChild.getValue() != coin.SO_SWITCH_ALL:
            self.switch.whichChild = coin.SO_SWITCH_ALL

    def update(self, head, t):
        """Every frame: around the head (its position), the matrix's characters falling."""
        at = core.place(head)
        if at is not None and at != self._at:
            self._place_at.setValue(*at)
            self._at = at
        if self.kind == "matrix":
            for _slide, speed, slid in self._scrolls:
                slid.setValue(0.0, core.scroll(t, speed))

    def offset(self):
        """How far the matrix's texture has slid (tests): the first strip group's."""
        if not self._scrolls:
            return None
        return tuple(self._scrolls[0][0].translation.getValue().getValue())

