# SPDX-License-Identifier: LGPL-2.1-or-later
"""The dimensions and constraint signs of a sketch's 3D curves in the open sketch, and the box
a dimension's value is typed in.

FreeCAD draws the constraints of its flat sketch only, so these are drawn here, over the
design: a dimension with its lines and its text, a small sign beside what a constraint
holds, the tangent handles of the splines. A click on a text or a sign picks it (Delete deletes it), a
drag moves a dimension's text, a double-click opens its value box. Show Dimensions and Show
Constraints in the SKETCH PALETTE hide them, as the flat sketch's.

Never lets an exception out (warn() and carry on)."""

import math

import FreeCAD as App

from . import log, warn
from . import sketch3d, sketch3d_constrain as constrain
from . import sketch3d_core as core
from . import sketch3d_solve_core as solver
from . import sketch_mode, transactions
from .compat import QtCore
from .i18n import tr

SIGN_PX = 13.0
GAP_PX = 14.0
TEXT_PX = 13
CHAR_PX = 7.5
DOT_PICK_PX = 9
HANDLE_RGB = (0.20, 0.55, 0.95)
QUIET_RGB = (0.55, 0.60, 0.66)
PICKED_RGB = (0x3B / 255.0, 0x5B / 255.0, 0xDB / 255.0)
POLL_MS = 150
FLASH_MS = 2500


def _dimension_rgb():
    try:
        value = App.ParamGet("User parameter:BaseApp/Preferences/View").GetUnsigned(
            "ConstrainedDimColor", 0xFF2600FF
        )
        return tuple(((value >> k) & 0xFF) / 255.0 for k in (24, 16, 8))
    except Exception:
        return (1.0, 0.15, 0.0)


class _One:
    """What was drawn for one constraint: its node, its spots, and for a sign the place it stands at
    and how many signs were there before it."""

    def __init__(self, key, node):
        self.key, self.node, self.spots = key, node, []
        self.base, self.place = None, 0


class Marks:
    """What is drawn of the 3D constraints of one open sketch (sketch3d_ui.Layer keeps it)."""

    def __init__(self, session):
        from pivy import coin

        self.session = session
        self.coin = coin
        self.root = coin.SoAnnotation()
        self.root.setName("Fission180Sketch3DMarks")
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)
        self.transform = coin.SoTransform()
        self.root.addChild(self.transform)
        self.content = coin.SoSeparator()
        self.root.addChild(self.content)
        self.attached = False
        self.spots = []  # [(number, "text" | "sign", sketch point, half width px)] drawn
        self.dots = []  # [(spline, place, handle point number or None, sketch point)]
        self.picked = None  # number of the picked constraint
        self.lit = set()  # numbers lit up for a moment (what is in the way)
        self.near = None  # (spline, its fit points asked for) whose handles show
        self.drag = None
        self._drawn_as = None
        self._kept = {}  # {constraint number: _One}: drawn again only where something changed
        self._timer = QtCore.QTimer()
        self._timer.setInterval(POLL_MS)
        self._timer.timeout.connect(self._poll)
        self._unlight = QtCore.QTimer()
        self._unlight.setSingleShot(True)
        self._unlight.setInterval(FLASH_MS)
        self._unlight.timeout.connect(self._dark)

    def obj(self):
        return sketch3d.curves_of(self.session.sketch)

    # -- drawing ------------------------------------------------------------------------------
    def _view(self):
        from .sketch3d_ui import View3D

        return View3D(self.session)

    def _key(self, obj):
        from .sketch_right_angles import RightAngleMarks

        return (
            RightAngleMarks._camera_key(self),
            tuple(constrain.texts(obj)),
            tuple(getattr(obj, constrain.HANDLES, []) or []),
            tuple(sketch3d.resolved_points(obj, self.session.sketch)),
            tuple(sorted(constrain.values(obj).items())),
            sketch_mode.option("dimensions"),
            sketch_mode.option("constraints"),
            self.picked,
            tuple(sorted(self.lit)),
            self.near,
        )

    def _poll(self):
        try:
            from .sketch_right_angles import RightAngleMarks

            if not RightAngleMarks._view_alive(self):
                self._timer.stop()
                return
            self.update()
        except Exception as exc:
            self._timer.stop()
            warn("3D Sketch: %s" % exc)

    def update(self):
        """Draw again when something changed (the view, a point, a value). Never raises."""
        try:
            obj = self.obj()
            wanted = obj is not None and (
                constrain.texts(obj) or getattr(obj, constrain.HANDLES, None) or self.near
            )
            if not wanted:
                self.clear()
                return
            if not self._timer.isActive():
                self._timer.start()
            key = self._key(obj)
            if key != self._drawn_as:
                self._draw(obj)
                self._drawn_as = key
        except Exception as exc:
            self._drawn_as = None
            warn("3D Sketch: %s" % exc)

    def _draw(self, obj):
        sketch = self.session.sketch
        place = sketch.getGlobalPlacement()
        self.transform.translation.setValue(*place.Base)
        self.transform.rotation.setValue(*place.Rotation.Q)
        self.content.removeAllChildren()
        self.spots, self.dots = [], []
        v = self._view()
        m = constrain.model(obj, sketch, sketch3d.resolved_points(obj, sketch))
        beside = {}
        colour = _dimension_rgb()
        from .sketch_right_angles import RightAngleMarks

        common = (RightAngleMarks._camera_key(self), colour, tuple(place.Base), place.Rotation.Q)
        formulas = {name for name, _text in obj.ExpressionEngine}
        content, kept, self._kept = self.content, self._kept, {}
        for c, number in zip(m.constraints, m.numbers):
            chosen = PICKED_RGB if number == self.picked else None
            if number in self.lit:
                chosen = (1.0, 0.55, 0.1)
            key = (
                common, c.text(), chosen, m.values.get(c.name), c.name in formulas,
                tuple(m.points[i] for ref in c.refs for i in m.points_in(ref)),
                tuple(repr(m.outside[ref]) for ref in c.refs if ref in m.outside),
                sketch_mode.option("dimensions" if c.is_dimension else "constraints"),
            )
            one = kept.get(number)
            if one is not None and one.key == key and beside.get(one.base, 0) == one.place:
                if one.base is not None:
                    beside[one.base] = one.place + 1
                content.addChild(one.node)
                self.spots += one.spots
                self._kept[number] = one
                continue
            one = _One(key, self.coin.SoSeparator())
            self.content = one.node  # (what is drawn for this one goes in its own node)
            spots = len(self.spots)
            try:
                if c.is_dimension:
                    if sketch_mode.option("dimensions"):
                        self._dimension(obj, m, c, number, chosen or colour, v)
                elif sketch_mode.option("constraints"):
                    one.base, one.place = self._sign(m, c, number, chosen, v, beside)
            except Exception as exc:
                warn("3D Sketch: %s: %s" % (c.text(), exc))
            finally:
                self.content = content
            content.addChild(one.node)
            one.spots = self.spots[spots:]
            self._kept[number] = one
        self._handles(obj, m.points)
        if not self.attached:
            self.session.view.getSceneGraph().addChild(self.root)
            self.attached = True

    def _lines(self, polylines, rgb, width=1.5):
        coin = self.coin
        sep = coin.SoSeparator()
        colour = coin.SoBaseColor()
        colour.rgb.setValue(*rgb)
        style = coin.SoDrawStyle()
        style.lineWidth = width
        coords = coin.SoCoordinate3()
        lines = coin.SoLineSet()
        points, counts = [], []
        for poly in polylines:
            points += [tuple(p) for p in poly]
            counts.append(len(poly))
        coords.point.setValues(0, len(points), points)
        lines.numVertices.setValues(0, len(counts), counts)
        for node in (colour, style, coords, lines):
            sep.addChild(node)
        self.content.addChild(sep)

    def _dimension(self, obj, m, c, number, rgb, v):
        coin = self.coin
        lines, at, _middle = solver.layout(m, c)
        self._lines(lines, rgb, 1.0)
        text = constrain.value_words(obj, c)
        if c.kind == solver.RADIUS:
            text = "R" + text
        elif c.kind == solver.DIAMETER:
            text = "\u2300" + text
        if c.name and c.name in dict(obj.ExpressionEngine):
            text = "fx: " + text
        if c.driven:
            text = "(%s)" % text
        half = max(12.0, len(text) * CHAR_PX / 2 + 4)
        at = self._beside(v, lines[0], at, half)
        sep = coin.SoSeparator()
        colour = coin.SoBaseColor()
        colour.rgb.setValue(*rgb)
        move = coin.SoTranslation()
        move.translation.setValue(*at)
        font = coin.SoFont()
        font.name = "sans"
        font.size = TEXT_PX * v.ratio
        words = coin.SoText2()
        words.string.setValue(text)
        words.justification = coin.SoText2.CENTER
        for node in (colour, move, font, words):
            sep.addChild(node)
        self.content.addChild(sep)
        self.spots.append((number, "text", at, half))

    def _beside(self, v, line, at, half):
        """The text's place beside its dimension line as seen, not across it."""
        right, up, mm = v.facing(at)
        along = core.sub(line[-1], line[0])
        dx, dy = core.dot(along, right) / mm, -core.dot(along, up) / mm
        n = math.hypot(dx, dy)
        if n < 1.0:
            return at
        nx, ny = -dy / n, dx / n  # square to the line on the screen (y down)
        if ny > 1e-6 or (abs(ny) <= 1e-6 and nx < 0):
            nx, ny = -nx, -ny  # above it, or to its right
        away = abs(nx) * half * 0.9 + abs(ny) * TEXT_PX * 0.55 + 2
        return core.add(at, core.add(core.mul(right, nx * away * mm), core.mul(up, -ny * away * mm)))

    def _sign(self, m, c, number, chosen, v, beside):
        from .sketch_right_angles import RightAngleMarks

        base = solver.sign_place(m, c)
        key = tuple(round(x, 4) for x in base)
        n = beside.get(key, 0)
        beside[key] = n + 1
        right, up, mm = v.facing(base)
        centre = core.add(
            base,
            core.add(core.mul(right, (GAP_PX + n * (SIGN_PX + 4)) * mm), core.mul(up, GAP_PX * mm)),
        )
        size = SIGN_PX * mm
        self._lines(
            [
                [
                    core.add(centre, core.add(core.mul(right, x * size), core.mul(up, y * size)))
                    for x, y in poly
                ]
                for poly in solver.SIGNS[c.kind]
            ],
            chosen or RightAngleMarks._colour(self),
        )
        self.spots.append((number, "sign", centre, SIGN_PX / 2 + 3))
        return key, n

    def _handles(self, obj, points):
        """The tangent handles: made ones always, those a picked spline could have in grey."""
        made = {(s, at): p for s, at, p in constrain.handles(obj)}
        wanted = {key: "made" for key in made}
        if self.near is not None:
            spline, place = self.near
            splines = list(obj.Splines)
            if spline < len(splines):
                count = len(core.parse_spline(splines[spline]))
                for at in range(count) if place is None else [place]:
                    if at < count:
                        wanted.setdefault((spline, at), "could be")  # no-tr
        for (spline, at), how in sorted(wanted.items()):
            idx = core.parse_spline(list(obj.Splines)[spline])
            if at >= len(idx):
                continue
            fit = points[idx[at]]
            if how == "made":
                end = points[made[(spline, at)]]
            else:
                end = constrain.natural_handle(obj, points, spline, at)
            other = core.sub(core.mul(fit, 2.0), end)
            rgb = HANDLE_RGB if how == "made" else QUIET_RGB
            self._lines([[other, end]], rgb)
            self._dot(end, rgb)
            self.dots.append((spline, at, made.get((spline, at)), end))

    def _dot(self, at, rgb):
        coin = self.coin
        sep = coin.SoSeparator()
        colour = coin.SoBaseColor()
        colour.rgb.setValue(*rgb)
        style = coin.SoDrawStyle()
        style.pointSize = 8.0
        coords = coin.SoCoordinate3()
        coords.point.setValue(*at)
        for node in (colour, style, coords, coin.SoPointSet()):
            sep.addChild(node)
        self.content.addChild(sep)

    # -- finding ------------------------------------------------------------------------------
    def at(self, pos):
        """(number, "text" | "sign") under widget pixel `pos`, or None."""
        v = self._view()
        best = None
        for number, kind, point, half in self.spots:
            x, y = v.screen(point)
            share = v.pixel_share(point)
            if kind == "text":
                y -= (TEXT_PX / 2.0 - 2) * share  # (the text stands on its point)
            dx, dy = abs(x - pos.x()), abs(y - pos.y())
            if dx <= half * share and dy <= max(9.0, SIGN_PX / 2 + 3) * share:
                if best is None or dx + dy < best[0]:
                    best = (dx + dy, number, kind)
        return best[1:] if best else None

    def dot_at(self, pos):
        """(spline, place, handle point or None, sketch point) of a handle's dot, or None."""
        v = self._view()
        best = None
        for dot in self.dots:
            x, y = v.screen(dot[3])
            d = math.hypot(x - pos.x(), y - pos.y())
            if d <= DOT_PICK_PX and (best is None or d < best[0]):
                best = (d, dot)
        return best[1] if best else None

    # -- picked, lit -------------------------------------------------------------------------------
    def pick(self, number):
        if number != self.picked:
            self.picked = number
            self.update()

    def show_near(self, near):
        if near != self.near:
            self.near = near
            self.update()

    def light(self, numbers):
        """The constraints in the way light up for a moment."""
        self.lit = set(numbers)
        self.update()
        if self.lit:
            self._unlight.start()

    def _dark(self):
        try:
            self.light(())
        except Exception as exc:
            warn("3D Sketch: %s" % exc)

    # -- a dimension's text dragged -------------------------------------------------------------------
    def press(self, number, pos):
        self.drag = {"number": number, "from": QtCore.QPointF(pos), "moved": False}

    def drag_to(self, pos):
        """True while a text is dragged (its undo step opens with the first real move)."""
        drag = self.drag
        if drag is None:
            return False
        if not drag["moved"] and (pos - drag["from"]).manhattanLength() <= 4:
            return True
        obj = self.obj()
        c = constrain.constraints(obj)[drag["number"]]
        if not c.is_dimension:
            return True
        if not drag["moved"]:
            self.session.doc.openTransaction(tr("Move Dimension"))
            drag["moved"] = True
        constrain.set_label(obj, drag["number"], label_for(self.session, obj, c, pos))
        self.update()
        return True

    def let_go(self, abort=False):
        drag, self.drag = self.drag, None
        if drag is not None and drag["moved"]:
            transactions.close(self.session.doc, abort=abort)

    # -- end ---------------------------------------------------------------------------------------------
    def clear(self):
        self._timer.stop()
        self.spots, self.dots = [], []
        self._drawn_as = None
        self._kept = {}
        if self.attached:
            try:
                self.session.view.getSceneGraph().removeChild(self.root)
            except Exception:
                pass
            self.attached = False

    def remove(self):
        try:
            self.let_go(abort=True)
            self._unlight.stop()
            self.clear()
        except Exception as exc:
            warn("3D Sketch: %s" % exc)


def label_for(session, obj, c, pos):
    """The label (offset of the text from the middle of what is measured) that puts the text
    under widget pixel `pos`, in the plane through that middle that faces the viewer."""
    from .sketch3d_ui import View3D

    m = constrain.model(obj, session.sketch, sketch3d.resolved_points(obj, session.sketch))
    m.outside.update(constrain._outside(obj, session.sketch, [c]))
    _lines, _at, middle = solver.layout(m, c)
    return offset_at(View3D(session), pos, middle)


def offset_at(v, pos, middle):
    origin, direction = v.ray(pos)
    t = core.dot(core.sub(middle, origin), direction) / core.dot(direction, direction)
    return core.sub(core.add(origin, core.mul(direction, t)), middle)


# -- the value box ---------------------------------------------------------------------------------------
class ValueEditor(sketch_mode.DimensionEditor):
    """The in-place box of a 3D dimension: the flat sketch's own box (its look and keys), with
    the value read and set on the 3D curves."""

    def __init__(self, session, number, pos, centred=False):
        self.curves = sketch3d.curves_of(session.sketch)
        self.text = constrain.texts(self.curves)[number]
        super().__init__(session, number, pos, centred)

    def owner(self):
        return None

    def _show_owner(self):
        pass

    def is_angle(self):
        c = solver.parse(self.text)
        return c is not None and c.kind == solver.ANGLE

    def _current_text(self):
        try:
            return constrain.value_text(self.curves, self.index)
        except Exception:
            return ""

    def _follow(self):
        """The dimension's number now (it may have moved in the list), or None when it is gone."""
        try:
            name = solver.parse(self.text).name
            for n, c in enumerate(constrain.constraints(self.curves)):
                if c is not None and c.name == name:
                    return n
        except Exception:
            pass
        return None

    def apply(self):
        number = self._follow()
        if number is None:
            log("dimension box closed: its dimension is gone")
            return True
        self.index = number
        text = self.edit.text().strip()
        if not text or text == self._current_text().strip():
            return True
        doc = self.sketch.Document
        doc.openTransaction(tr("Edit Dimension"))
        try:
            constrain.set_value(self.curves, number, text)
        except Exception as exc:
            transactions.close(doc, abort=True)
            self.curves.recompute()
            if not isinstance(exc, ValueError):
                warn("dimension box: %s" % exc)
            self._error(str(exc) if isinstance(exc, ValueError) else tr("Not a value: {typed}", typed=text))
            found = sketch3d_layer(self.session)
            if found is not None:
                found.marks.light(getattr(exc, "culprits", ()))
            return False
        transactions.close(doc)
        found = sketch3d_layer(self.session)
        if found is not None:
            found.changed()
        return True


def sketch3d_layer(session):
    from . import sketch3d_ui

    return sketch3d_ui.layer(session, create=False)


def open_editor(session, number):
    """The value box of dimension `number`, over its text."""
    session.close_editor(commit=True)
    found = sketch3d_layer(session)
    if found is None or session.gl is None:
        return None
    found.marks.update()
    pos = None
    for n, kind, point, _half in found.marks.spots:
        if n == number and kind == "text":
            x, y = found.marks._view().screen(point)
            pos = QtCore.QPoint(int(x), int(y) - TEXT_PX // 2)
    centred = pos is not None
    if pos is None:
        pos = session.last_press or QtCore.QPoint(40, 40)
    session.editor = ValueEditor(session, number, pos, centred)
    return session.editor
