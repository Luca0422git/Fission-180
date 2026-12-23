# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: the drawing of the form bodies in the 3D view (Coin). What is drawn is form_look's arrays;
the picks and the hover are drawn from the same places, so a drag moves everything at once by writing
one block of numbers. Every node here is made and owned here; FreeCAD does not pick them."""

import numpy as np

from . import form_edit, form_look, log, theme, warn
from . import form_pick
from .neon_scene_core import Live

# (dark and light look; Neon Lights has its own of the role named)
BODY = {"dark": (0.60, 0.67, 0.76), "light": (0.70, 0.76, 0.83)}
LINES = {"dark": (0.10, 0.13, 0.17), "light": (0.20, 0.25, 0.31)}
SHARP = {"dark": (0.02, 0.03, 0.05), "light": (0.05, 0.07, 0.10)}
FRAME = {"dark": (0.80, 0.84, 0.90), "light": (0.30, 0.35, 0.42)}
PICK = Live((0.16, 0.50, 0.93), "pick")
HOVER = Live((0.45, 0.78, 1.0), "hover")
MIRROR = Live((0.20, 0.75, 0.40), "alert")  # what a symmetry moves along
FROZEN = Live((0.55, 0.80, 0.95), "preview")
WRONG = Live((0.92, 0.30, 0.25), "cut")
# Lines and dots are drawn a hair nearer than the body they lie on (else a wide line sinks half into
# it), and what is picked nearer than the plain lines it covers.
LINE, SHARPER, SIDE, PICKED, HOVERED = 0.9992, 0.9990, 0.9988, 0.9984, 0.9980
NEON_ROLES = {"BODY": "ghost_glow", "LINES": "primary", "SHARP": "bright", "FRAME": "text_dim"}


def _colour(name):
    table = globals()[name]
    if theme.is_neon():
        try:
            from . import neon_scene_core

            return tuple(neon_scene_core.role_rgb(NEON_ROLES[name]) or table["dark"])
        except Exception:
            return table["dark"]
    return table["light" if theme.is_light() else "dark"]


def _put(field, rows):
    """Coin's list of 3D numbers from an (n, 3) array, straight into its memory."""
    from .mesh_fast import _array

    rows = np.asarray(rows, dtype="<f4").reshape(-1, 3)
    field.setNum(len(rows))
    if len(rows):
        _array(field, 3 * len(rows), "<f4")[:] = rows.ravel()
        field.finishEditing()


def _put_int(field, numbers):
    from .mesh_fast import _array

    numbers = np.asarray(numbers, dtype="<i4")
    field.setNum(len(numbers))
    if len(numbers):
        _array(field, len(numbers), "<i4")[:] = numbers
        field.finishEditing()


class _Lines:
    """Some of the edges, in one colour."""

    def __init__(self, coin, parent, coords, colour, width, near=LINE):
        self.node = coin.SoSeparator()
        self.colour = coin.SoBaseColor()
        self.colour.rgb.setValue(*colour)
        self.style = style = coin.SoDrawStyle()
        style.lineWidth.setValue(width)
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        self.lines = coin.SoIndexedLineSet()
        front = coin.SoDepthBuffer()  # (a hair nearer: a wide line would sink half into the body)
        front.range.setValue(0.0, near)
        for node in (front, light, self.colour, style, coords, self.lines):
            self.node.addChild(node)
        parent.addChild(self.node)

    def show(self, index):
        _put_int(self.lines.coordIndex, index if len(index) else [-1])


class _Faces:
    """Some of the faces over the body, in one colour."""

    def __init__(self, coin, parent, coords, normals, bind, colour, clear):
        self.node = coin.SoSeparator()
        self.paint = coin.SoMaterial()
        self.paint.diffuseColor.setValue(*colour)
        self.paint.emissiveColor.setValue(*(0.35 * c for c in colour))
        self.paint.transparency.setValue(clear)
        over = coin.SoPolygonOffset()
        over.factor.setValue(0.5)
        over.units.setValue(0.5)
        self.faces = coin.SoIndexedFaceSet()
        for node in (self.paint, over, coords, normals, bind, self.faces):
            self.node.addChild(node)
        parent.addChild(self.node)

    def show(self, index, normal):
        _put_int(self.faces.coordIndex, index if len(index) else [-1])
        _put_int(self.faces.normalIndex, normal if len(normal) else [-1])


class _Dots:
    """Some of the points, as square dots of a size in pixels."""

    def __init__(self, coin, parent, colour, size, near=LINE):
        self.node = coin.SoSeparator()
        self.colour = coin.SoBaseColor()
        self.colour.rgb.setValue(*colour)
        self.style = style = coin.SoDrawStyle()
        style.pointSize.setValue(size)
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        self.coords, self.dots = coin.SoCoordinate3(), coin.SoPointSet()
        front = coin.SoDepthBuffer()
        front.range.setValue(0.0, near)
        for node in (front, light, self.colour, style, self.coords, self.dots):
            self.node.addChild(node)
        parent.addChild(self.node)
        self.which = np.zeros(0, dtype=np.int64)

    def show(self, look, which):
        self.which = np.asarray(which, dtype=np.int64)
        self.moved(look)

    def moved(self, look):
        rows = look.points[look.verts[self.which]] if len(self.which) else np.zeros((0, 3))
        self.dots.numPoints.setValue(len(rows))
        if len(rows) or self.coords.point.getNum():
            _put(self.coords.point, rows)


class FormView:
    """show(cage, hidden): the bodies. pick(picks), hover(found): what is lit. move(points): a drag.
    look: form_look.Look of what is drawn, or None (nothing is). bare: the picks and the hover alone."""

    def __init__(self, view, placement, bare=False):
        from pivy import coin

        self.coin, self.view, self.look = coin, view, None
        self.mode, self.quick = form_look.SMOOTH, False
        self.picks, self.lit = {}, None
        self.root = coin.SoSeparator()
        self.root.renderCaching = coin.SoSeparator.OFF  # (changes with every move of a drag)
        nothing = coin.SoPickStyle()
        nothing.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(nothing)
        stand = coin.SoTransform()
        base, turn = placement.Base, placement.Rotation.Q
        stand.translation.setValue(base.x, base.y, base.z)
        stand.rotation.setValue(*turn)
        self.root.addChild(stand)
        hints = coin.SoShapeHints()  # (both sides lit: an open form shows its inside)
        hints.vertexOrdering = coin.SoShapeHints.COUNTERCLOCKWISE
        hints.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE
        hints.faceType = coin.SoShapeHints.UNKNOWN_FACE_TYPE
        self.root.addChild(hints)
        self.coords, self.normals = coin.SoCoordinate3(), coin.SoNormal()
        self.bind = coin.SoNormalBinding()
        self.bind.value = coin.SoNormalBinding.PER_VERTEX_INDEXED
        body = coin.SoSeparator()
        self.paint = coin.SoMaterial()
        back = coin.SoPolygonOffset()
        back.factor.setValue(1.5)
        back.units.setValue(1.5)
        self.faces = coin.SoIndexedFaceSet()
        self.spread = coin.SoMaterialBinding()  # (one colour, or one for each place: colour_by)
        self.painted = False
        for node in (self.paint, self.spread, back, self.coords, self.normals, self.bind, self.faces):
            body.addChild(node)
        if not bare:  # (bare: only what is picked and under the mouse is drawn)
            self.root.addChild(body)
        shared = (coin, self.root, self.coords)
        self.picked_faces = _Faces(*shared, self.normals, self.bind, PICK, 0.15)
        self.hover_faces = _Faces(*shared, self.normals, self.bind, HOVER, 0.45)
        self.partner_faces = _Faces(*shared, self.normals, self.bind, MIRROR, 0.55)
        self.lines = _Lines(*shared, LINES["dark"], 1.3)
        self.sharp = _Lines(*shared, SHARP["dark"], 3.0, SHARPER)
        self.mirror = _Lines(*shared, MIRROR, 2.6, SIDE)
        self.held = _Lines(*shared, FROZEN, 2.6, SIDE)
        self.dots = _Dots(coin, self.root, FRAME["dark"], 5.0)
        self.partner_lines = _Lines(*shared, MIRROR, 4.0, SIDE)
        self.partner_dots = _Dots(coin, self.root, MIRROR, 7.0, SIDE)
        self.picked_lines = _Lines(*shared, PICK, 5.0, PICKED)
        self.hover_line = _Lines(*shared, HOVER, 5.0, HOVERED)
        self.picked_dots = _Dots(coin, self.root, PICK, 9.0, PICKED)
        self.hover_dot = _Dots(coin, self.root, HOVER, 9.0, HOVERED)
        for part in (self.lines, self.sharp, self.mirror, self.held, self.dots) if bare else ():
            self.root.removeChild(part.node)
        self.colours()
        self.scene = view.getSceneGraph()
        self.scene.addChild(self.root)

    def thicker(self, factor):
        """All lines and dots this many times as thick (a picture larger than the screen)."""
        for part in vars(self).values():
            if isinstance(part, _Lines):
                part.style.lineWidth.setValue(part.style.lineWidth.getValue() * factor)
            elif isinstance(part, _Dots):
                part.style.pointSize.setValue(part.style.pointSize.getValue() * factor)

    def remove(self):
        try:
            self.scene.removeChild(self.root)
        except Exception as exc:
            warn("Form: the drawing could not be taken away: %s" % exc)
        self.look = None

    def colours(self):
        """The theme's colours (again after a switch)."""
        body = _colour("BODY")
        if not self.painted:
            self.paint.diffuseColor.setValue(*body)
        self.paint.specularColor.setValue(0.18, 0.18, 0.18)
        self.paint.shininess.setValue(0.35)
        self.paint.ambientColor.setValue(*(0.3 * c for c in body))
        self.lines.colour.rgb.setValue(*_colour("LINES" if self.mode != form_look.FRAME else "FRAME"))
        self.sharp.colour.rgb.setValue(*_colour("SHARP"))
        self.dots.colour.rgb.setValue(*_colour("FRAME"))
        for part, colour in ((self.picked_faces, PICK), (self.hover_faces, HOVER),
                             (self.partner_faces, MIRROR)):  # fmt: skip
            part.paint.diffuseColor.setValue(*colour)
            part.paint.emissiveColor.setValue(*(0.35 * c for c in colour))
        for part, colour in ((self.mirror, MIRROR), (self.partner_lines, MIRROR),
                             (self.partner_dots, MIRROR), (self.held, FROZEN), (self.picked_lines, PICK),
                             (self.hover_line, HOVER), (self.picked_dots, PICK),
                             (self.hover_dot, HOVER)):  # fmt: skip
            part.colour.rgb.setValue(*colour)

    def colour_by(self, rows):
        """A colour for each place of the smooth surface (look.fine's points: form_analysis), None: the clay's own."""
        coin, there = self.coin, self.look is not None and self.look.fine is not None
        if rows is None or not there or len(rows) != len(self.look.fine.points):
            if self.painted:
                self.painted = False
                self.spread.value = coin.SoMaterialBinding.OVERALL
                self.paint.diffuseColor.setNum(1)
                self.colours()
            return False
        _put(self.paint.diffuseColor, rows)
        self.spread.value = coin.SoMaterialBinding.PER_VERTEX_INDEXED
        self.painted = True
        return True

    # ---------------------------------------------------------------- what is there
    def show(self, cage, hidden=()):
        look = self.look
        same = (look is not None and look.cage.faces == cage.faces and look.cage.creases == cage.creases
                and look.cage.tees == cage.tees and look.cage.knots == cage.knots
                and look.hidden == set(hidden)
                and look.cage.corners == cage.corners and look.cage.frozen == cage.frozen
                and look.cage.symmetry == cage.symmetry
                and look.asked == self.mode and look.was_quick == self.quick)  # fmt: skip
        if same:
            look.cage = cage
            self.move(cage.points)
            return
        look = form_look.Look(cage, self.mode, hidden, self.quick)
        self.colour_by(None)  # (they belong to the places from before)
        look.was_quick, look.asked, self.look = self.quick, self.mode, look
        for numbers in (self.faces.coordIndex, self.faces.normalIndex):  # (never numbers past the end)
            _put_int(numbers, [-1])
        self._clear()
        self._places()
        _put_int(self.faces.coordIndex, look.index if len(look.index) else [-1])
        _put_int(self.faces.normalIndex, look.normal_index if len(look.index) else [-1])
        shown = look.shown_edges()
        held = cage.frozen
        self.sharp.show(look.lines_index([e for e in shown if e in cage.creases]))
        self.held.show(look.lines_index([e for e in shown if e[0] in held and e[1] in held]))
        self.lines.show(look.lines_index([e for e in shown if e not in cage.creases]))
        frame = self.mode != form_look.SMOOTH
        seen = np.nonzero(look.picture().show_vert)[0]
        self.dots.show(look, seen if frame else np.array(sorted(set(cage.corners) & set(seen.tolist()))))
        self.colours()
        self.pick(self.picks)

    def empty(self):
        if self.look is not None:
            self.colour_by(None)
            self._clear()
            self.look = None

    def _clear(self):
        nothing = np.zeros(0, dtype=np.int64)
        for part in (self.picked_faces, self.hover_faces, self.partner_faces):
            part.show(nothing, nothing)
        for part in (self.lines, self.sharp, self.mirror, self.held, self.picked_lines, self.hover_line,
                     self.partner_lines):  # fmt: skip
            part.show(nothing)
        for part in (self.picked_dots, self.hover_dot, self.dots, self.partner_dots):
            part.which = nothing
        self.lit = None

    def _places(self):
        _put(self.coords.point, self.look.points)
        _put(self.normals.vector, self.look.normals())
        for part in (self.dots, self.picked_dots, self.hover_dot, self.partner_dots):
            part.moved(self.look)

    def move(self, points):
        """The same cage with its points at other places."""
        if self.look is not None:
            self.look.move(points)
            self._places()

    # ---------------------------------------------------------------- what is lit
    def pick(self, picks):
        self.picks, look = picks or {}, self.look
        if look is None:
            return
        faces = [f for f in self.picks.get("faces", ()) if f < len(look.cage.faces)]
        for body in self.picks.get("bodies", ()):
            faces += [f for f in body if f < len(look.cage.faces)]
        self.picked_faces.show(*look.faces_index(faces))
        self.picked_lines.show(look.lines_index(self.picks.get("edges", ())))
        count = len(look.cage.points)
        self.picked_dots.show(look, [p for p in self.picks.get("points", ()) if p < count])
        more, on = {}, []
        try:
            more, on = form_edit.partners(look.cage, self.picks)
        except Exception as exc:  # (a symmetry that no longer fits: drawn without it)
            log("Form: the symmetry is not drawn: %s" % exc)
        self.partner_faces.show(*look.faces_index(more.get("faces", ())))
        self.partner_lines.show(look.lines_index(more.get("edges", ())))
        self.partner_dots.show(look, more.get("points", ()))
        self.mirror.show(look.lines_index(on))

    def hover(self, found):
        """found: what form_pick.at gives (or ("bodies", faces)); True when the picture changed."""
        if found == self.lit or self.look is None:
            return False
        self.lit = found
        kind, one = found or (None, None)
        faces = [one] if kind == "faces" else list(one) if kind == "bodies" else []
        self.hover_faces.show(*self.look.faces_index(faces))
        self.hover_line.show(self.look.lines_index([one] if kind == "edges" else []))
        self.hover_dot.show(self.look, [one] if kind == "points" else [])
        return True

    # ---------------------------------------------------------------- the mouse
    def camera(self):
        """form_pick.Camera of the view now, for places in the form's own coordinates."""
        from .selection_ui import _camera_matrix

        matrix, width, height = _camera_matrix(self.view)
        return form_pick.Camera(self._stand() @ np.array(matrix), width, height)

    def _stand(self):
        turn = self.root.getChild(1)
        action = self.coin.SoGetMatrixAction(self.coin.SbViewportRegion())
        action.apply(turn)
        return np.array([list(row) for row in action.getMatrix().getValue()])
