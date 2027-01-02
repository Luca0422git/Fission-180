# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's drawn controllers: the Meta Quest Touch Plus model (the Quest 3's controllers, MIT:
vr_assets/controller-model-LICENSE.md), as Coin nodes (vr_room puts one in each hand's grip space).

Luca (2026-12-12): "The whole point of having a Quest 3 style controller is that you are able to
look at it and know where the buttons are", "if you can just use a pre-existing model, that
would be great. Something low poly count is fine", "In place of the meta logo, use the Fission
logo", and "The controller should react to how I'm pressing it, how I'm moving it". The data is
vr_assets/controller_*.json and controller_*.png (tools/fission180/import_vr_controller.py), read
by vr_controller_core. Each part is one SoIndexedFaceSet with a normal and a texture point per
vertex under its own SoTransform and SoMaterial:

    node: SoSeparator
      SoShapeHints (counter-clockwise, solid: the back faces are skipped), SoPolygonOffset
      one SoSeparator per part: SoTransform (how it moves),
                                SoSwitch (the texture, shared: on at rest, off while it glows;
                                a printed button's: its lit texture while lit, the letter kept),
                                SoMaterial (white under the texture; its colour and glow when lit),
                                SoIndexedFaceSet (with its SoVertexProperty)
      lines: where the white plastic meets the face, the rims of the holes (Neon Lights only)

The texture is the model's, its colour table recoloured for the look (vr_controller_core.
texture_table: Light the real white Quest 3, Dark dark plastic, Neon Lights near-black with neon
letters), with the letters printed on the buttons. Every frame update(hand) moves the trigger,
the grip button, the stick and the buttons with the hand's input and lights up what is pressed
(the look's accent colour) or touched (a soft glow); nothing is touched when nothing changed
(Coin keeps its caches). set_look(name, roles, key) takes the look's colours, kept clear of the
green-screen key colour. Never raises out of update / set_look (one warning per kind of trouble,
the controller stays as it was).
"""

from . import warn
from . import vr_controller_core as core

LINE_WIDTH = 1.6
WHITE = (1.0, 1.0, 1.0)


def _vec(coin, v):
    return coin.SbVec3f(float(v[0]), float(v[1]), float(v[2]))


LIT_DIFFUSE = (0.7, 0.7, 0.7)  # a printed button lit: its lit texture, bright from every side
LIT_EMISSIVE = (0.45, 0.45, 0.45)


class _PartNode:
    def __init__(self, coin, part, texture, lit=None, ready=None):
        self.coin = coin
        self.part = part
        self.ready = ready  # ready(level): a lit texture painted before it is first shown
        self.node = coin.SoSeparator()
        self.transform = coin.SoTransform()
        self.node.addChild(self.transform)
        self.textured = coin.SoSwitch()  # (the shared texture: on at rest, off while lit)
        if texture is not None:
            self.textured.addChild(texture)
            self.textured.whichChild = 0
        # a printed button (A, B, X, Y, the menu button) lit shows its lit texture: the face in the
        # glow colour and the letter kept (Luca, 2026-12-14: lit buttons were "opaque"); children
        # 1 (touched) and 2 (pressed) of the switch
        self.printed = bool(texture is not None and lit and core.printed(part) and part.uvs)
        if self.printed:
            self.textured.addChild(lit[core.TOUCHED])
            self.textured.addChild(lit[core.PRESSED])
        self.node.addChild(self.textured)
        self.material = coin.SoMaterial()
        self.material.shininess = 0.28
        self.node.addChild(self.material)
        props = coin.SoVertexProperty()
        props.vertex.setValues(0, len(part.vertices), part.vertices)
        props.normal.setValues(0, len(part.normals), part.normals)
        props.normalBinding = coin.SoVertexProperty.PER_VERTEX_INDEXED
        if part.uvs:
            # (glTF's v runs down from the image's top; OpenGL's t up from its bottom row)
            uvs = [(u, 1.0 - v) for u, v in part.uvs]
            props.texCoord.setValues(0, len(uvs), uvs)
        faces = coin.SoIndexedFaceSet()
        faces.vertexProperty = props
        index = part.coord_index()
        faces.coordIndex.setValues(0, len(index), index)
        self.node.addChild(faces)
        self.has_texture = texture is not None and bool(part.uvs)
        self.base = (0.5, 0.5, 0.5)
        self.level = None
        self.moved = None
        # the fields set while the controller is used, looked up once and kept with their nodes
        # (pivy's node.field looks a field up by name on every use: about 30 us each)
        self.which = self.textured.getField("whichChild")
        self.translation = self.transform.getField("translation")
        self.rotation = self.transform.getField("rotation")
        self.center = self.transform.getField("center")
        self.diffuse = self.material.getField("diffuseColor")
        self.emissive = self.material.getField("emissiveColor")
        self.ambient = self.material.getField("ambientColor")
        self.specular = self.material.getField("specularColor")

    def colour(self, base, specular):
        self.base = base
        self.specular.setValue(*specular)
        self.level = None  # (applied again by the next glow)

    def glow(self, level, accent):
        """At rest: the texture (white under it: its colours as painted). Lit: the part's own
        colour glowing in the accent colour (the texture off: it would darken the glow); a
        printed button: its lit texture (the glow with its letter on it), bright from every side."""
        if level == self.level:
            return
        if level <= 0.0 and self.has_texture:
            diffuse, emissive, ambient = WHITE, (0.0, 0.0, 0.0), (0.35, 0.35, 0.35)
            want = 0
        elif self.printed:
            diffuse, emissive, ambient = LIT_DIFFUSE, LIT_EMISSIVE, (0.35, 0.35, 0.35)
            want = 2 if level >= (core.TOUCHED + core.PRESSED) / 2.0 else 1
            if self.ready is not None:
                self.ready(core.PRESSED if want == 2 else core.TOUCHED)
        else:
            diffuse, emissive = core.lit(self.base, accent, level)
            ambient = tuple(c * 0.35 for c in self.base)
            want = self.coin.SO_SWITCH_NONE
        self.diffuse.setValue(*diffuse)
        self.emissive.setValue(*emissive)
        self.ambient.setValue(*ambient)
        if self.has_texture and self.which.getValue() != want:
            self.which.setValue(want)
        self.level = level

    def move(self, where):
        if where == self.moved:
            return
        translation, rotation, centre = where
        self.translation.setValue(*translation)
        self.rotation.setValue(*rotation)
        self.center.setValue(*centre)
        self.moved = where


class Controller:
    """One drawn controller ("left" or "right"); node goes into the hand's grip space."""

    def __init__(self, coin, side, model=None):
        self.coin = coin
        self.side = side
        self.model = model if model is not None else core.load(side)
        self.node = coin.SoSeparator()
        hints = coin.SoShapeHints()
        hints.vertexOrdering = coin.SoShapeHints.COUNTERCLOCKWISE
        hints.shapeType = coin.SoShapeHints.SOLID
        self.node.addChild(hints)
        offset = coin.SoPolygonOffset()  # (the lines drawn on the surfaces stay in front of them)
        offset.factor = 1.0
        offset.units = 2.0
        self.node.addChild(offset)
        # its size about the grip (vr_settings.controller_size: Luca, 2026-12-13, "a tad bit small")
        self.size = coin.SoScale()
        self.node.addChild(self.size)
        self._told = set()
        self.image = None  # (the texture's picture, its colour table as the model has it)
        self.table = None
        self.texture = self._texture()
        # the printed buttons' lit textures (lit_palette: the glow with the letter on it), each
        # painted the first time a button shows it (3 MB each: most sessions light few buttons)
        self.lit_textures = None
        if self.texture is not None:
            self.lit_textures = {level: self._new_texture() for level in (core.TOUCHED, core.PRESSED)}
        self.lit_colours = {}
        self.lit_painted = {}  # level -> the colour table its lit texture holds (painted so far)
        self.parts = {}
        for part in self.model.parts:
            pn = _PartNode(coin, part, self.texture, self.lit_textures, self._lit_ready)
            self.parts[part.name] = pn
            self.node.addChild(pn.node)
        self.body_material = self.parts["body"].material if "body" in self.parts else None
        self.line_colour = None
        self.lines = self._lines()
        self.palette = core.colours("dark", {})
        self.texture_colours = None  # (the colour table the texture shows now)
        self.look = None
        self._state = None
        self.set_look("dark", {})

    # -- building ---------------------------------------------------------------------------------
    def _texture(self):
        """The model's texture as an SoTexture2 (painted by set_look), or None without Qt or the
        picture (the parts then show their plain colours)."""
        try:
            from .compat import QtGui

            image = QtGui.QImage(self.model.texture_path)
            if image.isNull():
                raise ValueError("cannot read %s" % self.model.texture_path)  # no-tr
            if image.format() != QtGui.QImage.Format_Indexed8:
                image = image.convertToFormat(QtGui.QImage.Format_Indexed8)
            self.image = image
            self.table = [((c >> 16) & 255, (c >> 8) & 255, c & 255) for c in image.colorTable()]
            return self._new_texture()
        except Exception as exc:
            self._once("texture", "VR: the %s controller's texture: %s" % (self.side, exc))  # no-tr
            return None

    def _new_texture(self):
        texture = self.coin.SoTexture2()
        texture.model = self.coin.SoTexture2.MODULATE
        texture.wrapS = self.coin.SoTexture2.CLAMP
        texture.wrapT = self.coin.SoTexture2.CLAMP
        return texture

    def _paint(self, palette, key=None):
        """The texture in the look's colours (its colour table recoloured: no pixel touched), and
        the printed buttons' lit colours (core.lit_palette; their textures are painted in them
        when a button first shows one: _lit_ready)."""
        if self.texture is None or self.image is None:
            return
        colours = core.texture_table(self.table, self.model.tones, palette)
        if colours == self.texture_colours:
            return
        self._fill(self.texture, colours)
        self.texture_colours = colours
        for level in (self.lit_textures or {}):
            lit = core.texture_table(self.table, self.model.tones, core.lit_palette(palette, level, key))
            self.lit_colours[level] = lit

    def _lit_ready(self, level):
        """A printed button is about to show the lit texture of `level`: painted in the lit
        colours now if it does not hold them yet."""
        texture = (self.lit_textures or {}).get(level)
        colours = self.lit_colours.get(level)
        if texture is None or colours is None or self.lit_painted.get(level) == colours:
            return
        try:
            self._fill(texture, colours)
            self.lit_painted[level] = colours
        except Exception as exc:  # (the button then glows without its letter; the rest goes on)
            self._once("lit", "VR: the %s controller's lit buttons: %s" % (self.side, exc))  # no-tr

    def _fill(self, texture, colours):
        """An SoTexture2 holds the model's picture with this colour table."""
        from .compat import QtGui

        image = QtGui.QImage(self.image)
        image.setColorTable([0xFF000000 | (r << 16) | (g << 8) | b for r, g, b in colours])
        rgb = image.convertToFormat(QtGui.QImage.Format_RGB888).mirrored(False, True)  # (OpenGL: bottom row first)
        w, h = rgb.width(), rgb.height()
        line = rgb.bytesPerLine()
        raw = bytes(rgb.constBits())[: line * h]
        if line != w * 3:
            raw = b"".join(raw[y * line : y * line + w * 3] for y in range(h))
        texture.image.setValue(self.coin.SbVec2s(w, h), 3, raw[: w * h * 3])

    def _lines(self):
        coin = self.coin
        polylines = [p for name in sorted(self.model.lines) for p in self.model.lines[name] if len(p) > 1]
        if not polylines:
            return None
        sep = coin.SoSeparator()
        model = coin.SoLightModel()
        model.model = coin.SoLightModel.BASE_COLOR
        sep.addChild(model)
        self.line_colour = coin.SoBaseColor()
        sep.addChild(self.line_colour)
        style = coin.SoDrawStyle()
        style.lineWidth = LINE_WIDTH
        sep.addChild(style)
        points = [p for line in polylines for p in line]
        coords = coin.SoCoordinate3()
        coords.point.setValues(0, len(points), points)
        sep.addChild(coords)
        lines = coin.SoLineSet()
        lines.numVertices.setValues(0, len(polylines), [len(p) for p in polylines])
        sep.addChild(lines)
        switch = coin.SoSwitch()
        switch.addChild(sep)
        switch.whichChild = coin.SO_SWITCH_NONE
        self.node.addChild(switch)
        return switch

    # -- every frame ------------------------------------------------------------------------------
    def set_look(self, name, roles, key=None):
        """The look's colours (name: "dark", "light", "neon"; roles: vr_look.roles), kept clear
        of key (the green-screen colour (r, g, b) 0..255 while keying; None: no keying)."""
        try:
            palette = core.colours(name, roles, key)
            self.palette = palette
            self.look = name
            for pn in self.parts.values():
                pn.colour(core.part_colour(pn.part, palette), palette["specular"])
            self._paint(palette, key)
            if self.lines is not None:
                self.line_colour.rgb.setValue(*palette["line"])
                want = self.coin.SO_SWITCH_ALL if palette["lines_on"] else self.coin.SO_SWITCH_NONE
                if self.lines.whichChild.getValue() != want:
                    self.lines.whichChild = want
            self._state = None
            self._apply(core.State())
        except Exception as exc:
            self._once("look", "VR: the %s controller's colours: %s" % (self.side, exc))  # no-tr

    def set_size(self, size):
        """Drawn `size` times the model's size, about the grip (1.0: as the model is)."""
        try:
            size = float(size)
            if self.size.scaleFactor.getValue().getValue() != (size, size, size):
                self.size.scaleFactor.setValue(size, size, size)
        except Exception as exc:
            self._once("size", "VR: the %s controller's size: %s" % (self.side, exc))  # no-tr

    def update(self, hand):
        """The hand's input this frame (a vr_input.Hand; None: at rest)."""
        try:
            self._apply(core.state_of(hand))
        except Exception as exc:
            self._once("update", "VR: the drawn %s controller: %s" % (self.side, exc))  # no-tr

    def _once(self, key, text):
        """A warning once per kind (a frame that fails every time would flood the report view)."""
        if key not in self._told:
            self._told.add(key)
            warn(text)

    def _apply(self, state):
        key = state.key()
        if key == self._state:
            return
        self._state = key
        accent = self.palette["accent"]
        for pn in self.parts.values():
            pn.move(core.motion(pn.part, state))
            pn.glow(core.glow(pn.part, state), accent)


def make(coin, side):
    """The drawn controller of one hand, or None when its data cannot be read (one warning: VR
    then draws the simple one)."""
    try:
        return Controller(coin, side)
    except Exception as exc:
        warn("VR: the %s controller's model: %s" % (side, exc))
        return None
