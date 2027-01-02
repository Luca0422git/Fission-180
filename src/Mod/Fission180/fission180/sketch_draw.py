# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's own sketch drawing handler: the base of the Fusion tools FreeCAD's Sketcher
does not have (Midpoint Line, 3-Point Rectangle, 2-Point / 2-Tangent / 3-Tangent Circle,
Tangent Arc, Edge Polygon, the slots, the conic; sketch_draw_tools.py), of Trim / Extend /
Break (sketch_modify_tools.py), the pick-two constraints (sketch_constrain_tools.py) and
Project to Surface (sketch_project_tool.py).

How a tool runs (the way FreeCAD's own tools feel, and Fusion's):

- The open sketch's view filter (sketch_mode._ViewFilter) gives every mouse event to the
  running tool first, its key filter every key. Moves go on to FreeCAD too (it lights up
  the point or curve under the pointer, as in its own tools); left presses and releases
  are the tool's (FreeCAD never selects or drags while a Fission 180 tool runs). Right
  click: the sketch's marking menu (OK / Cancel), middle button and wheel: the view.
- Where a click lands: on a sketch point (Coincident), the middle of a line (Symmetric,
  Fusion's midpoint), a curve (PointOnObject), a dashed guide from a hovered point
  (Horizontal / Vertical between the points) or the grid, like FreeCAD's own snapping
  and Fission 180's inference (sketch_infer_core); Ctrl: exactly where the pointer is,
  nothing added (Fusion).
- Value boxes beside the shape (length, angle, diameter, width, sides, rho): digits go
  into the current box, Tab moves on, Enter takes the values; a typed value holds while
  the pointer gives the rest, and becomes a dimension (Fusion).
- The shape and all its constraints are one undo step named after the tool. The tool
  then waits for the next shape (Fusion's tools repeat); Esc stops it, OK in the
  right-click menu or Enter with nothing typed ends it.
- The cursor is a cross while the tool runs (sketch_mode.SketchSession.tool_running
  reads it, as for FreeCAD's tools). A FreeCAD tool started meanwhile (its own cursor)
  ends the Fission 180 tool.

Never lets an exception out of an event handler or timer (warn() and carry on).
"""

import math

import FreeCAD as App
import FreeCADGui as Gui

from . import log, mirror, warn
from . import transactions
from . import sketch_infer_core as icore
from . import sketch_solved
from .compat import QtCore, QtGui, QtWidgets
from . import pointer
from . import typed_number
from .i18n import shown as as_shown
from .i18n import tfmt, tr

PRESSES = (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonDblClick)
VERTEX_POSITIONS = {
    "Part::GeomPoint": (1,),
    "Part::GeomLineSegment": (1, 2),
    "Part::GeomCircle": (3,),
    "Part::GeomEllipse": (3,),
    "Part::GeomArcOfCircle": (1, 2, 3),
    "Part::GeomArcOfEllipse": (1, 2, 3),
    "Part::GeomArcOfHyperbola": (1, 2, 3),
    "Part::GeomArcOfParabola": (1, 2, 3),
    "Part::GeomBSplineCurve": (1, 2),
}
CROSS = QtCore.Qt.CrossCursor
SAME_SPOT = 5  # pixels: Qt's own limit for the two presses of a double-click
LINE_TYPE = "Part::GeomLineSegment"


def _xy(v):
    return (v.x, v.y)


def _v(p):
    return App.Vector(p[0], p[1], p[2] if len(p) > 2 else 0)  # (3D Sketch)


def same_spot(a, b):
    """The two presses (widget positions) of a double-click are on one spot."""
    return (QtCore.QPointF(a) - QtCore.QPointF(b)).manhattanLength() <= SAME_SPOT


def _rgb(hex_color):
    value = int(hex_color.lstrip("#"), 16)
    return ((value >> 16) / 255.0, ((value >> 8) & 0xFF) / 255.0, (value & 0xFF) / 255.0)


# -- where the pointer is ----------------------------------------------------------------
class Snap:
    """Where a point goes and what it sits on.

    point   the sketch point (x, y)
    raw     the pointer itself
    key     (geo, pos) of the sketch point it sits on (Coincident), or None
    mid_of  a line whose middle it sits on (Symmetric), or None
    curve   a curve it sits on (PointOnObject; -1 / -2 the axes), or None
    curve2  a second curve it sits on (where two curves cross), or None
    target  the sketch_infer_core.SnapPoint it snapped to exactly (an end, middle, centre,
            quadrant or crossing: the glyph shown), or None
    result  sketch_infer_core.Result of a guide / direction, or None
    free    Ctrl: nothing snapped, nothing added
    """

    def __init__(
        self,
        point,
        raw=None,
        key=None,
        mid_of=None,
        curve=None,
        result=None,
        free=False,
        target=None,
        curve2=None,
    ):
        self.point = point
        self.raw = raw if raw is not None else point
        self.key = key
        self.mid_of = mid_of
        self.curve = curve
        self.curve2 = curve2
        self.target = target
        self.result = result
        self.free = free

    @property
    def kind(self):
        return self.result.kind if self.result is not None else None

    def __repr__(self):
        return "Snap(%r, key=%r, mid=%r, curve=%r, kind=%r)" % (  # no-tr
            self.point,
            self.key,
            self.mid_of,
            self.curve,
            self.kind,
        )


class Geometry:
    """The sketch's points and curves for snapping, rebuilt when the sketch changed."""

    def __init__(self, sketch):
        from .sketch_infer import _add_geometry, describe

        verts = [((-1, 1), (0.0, 0.0))]  # the origin
        curves = [("line", (0.0, 0.0), (1.0, 0.0)), ("line", (0.0, 0.0), (0.0, 1.0))]
        lines = []
        # (geo, curve) for "which curve is under the pointer" (axes -1, -2 first)
        self.hits = [(-1, curves[0]), (-2, curves[1])]
        items = [("point", -1, (0.0, 0.0))]  # snap point descriptions (sketch_infer_core)
        from . import sketch_helpers

        # helper curves that are not drawn (a polygon's corner circle, a fit point spline's
        # control circles, a pattern's spokes) are nothing to snap to or to pick
        hidden = sketch_helpers.hidden(sketch)
        # each curve's TypeId (own curves, helpers too; -1 - k: entry k of ExternalGeo, the
        # axes first), read once here: _type_of copies the whole sketch's list for each curve
        # asked, and the pick tools asked for every curve on every mouse move (efficiency
        # sweep S13-01). This object is made anew on every change of the sketch.
        self.types = {}
        for i, geo in enumerate(sketch.Geometry):
            try:
                self.types[i] = geo.TypeId
            except Exception:
                pass
            if i in hidden:
                continue
            try:
                construction = bool(sketch.getConstruction(i))
            except Exception:
                construction = False
            n = len(curves)
            _add_geometry(verts, curves, lines, i, geo, construction)
            for c in curves[n:]:
                self.hits.append((i, c))
            items.append(describe(i, geo))
        try:
            every_external = list(sketch.ExternalGeo)
        except Exception:
            every_external = []
        for k, geo in enumerate(every_external):
            try:
                self.types[-1 - k] = geo.TypeId
            except Exception:
                pass
        external = every_external[2:]
        for k, geo in enumerate(external):
            n = len(curves)
            _add_geometry(verts, curves, lines, -3 - k, geo, False)
            for c in curves[n:]:
                self.hits.append((-3 - k, c))
            items.append(describe(-3 - k, geo))
        # the ends, middles, centres and quadrants of the sketch's curves and of the
        # projected ones (Fusion: projected geometry snaps like sketch geometry)
        self.items = [item for item in items if item is not None]
        self.snaps = icore.snap_points(self.items)
        self.verts = verts
        self.curves = curves
        self.lines = lines
        self.keyed = dict(verts)
        self.sketch = sketch
        self._polylines = {}  # (geo, n) -> curve_points, made when first asked

    def type_of(self, geo):
        """_type_of(sketch, geo) as the sketch is (this object is made anew when it
        changes), without reading the sketch again."""
        return self.types.get(geo, "")

    def curve_at(self, raw, tol, kinds=None, own=False, only=None):
        """(geo, distance) of the curve nearest to raw within tol, or None. `kinds`:
        TypeIds the curve must have (None: any); `own`: only the sketch's own curves (a
        line lying on an axis is the line, not the axis); `only`: that curve alone."""
        best = None
        for geo, curve in self.hits:
            if only is not None and geo != only:
                continue
            if own and geo < 0:
                continue
            if kinds is not None and self.type_of(geo) not in kinds:
                continue
            if not icore.near_curve(raw, curve, tol):
                continue
            d = icore.curve_distance(raw, curve)
            if best is None or d < best[1]:
                best = (geo, d)
        return best

    def curve_points(self, geo, n=48):
        """curve_points(sketch, geo, n) of the sketch as it is, worked out once (a new
        list each time, so callers may change it)."""
        found = self._polylines.get((geo, n))
        if found is None:
            found = self._polylines[(geo, n)] = tuple(curve_points(self.sketch, geo, n))
        return list(found)

    def curves_under(self, raw, tol, kinds=None):
        """The curves within `tol` of `raw` (sketch coordinates) as geometry indices, best
        first, for the tools that pick curves (Sketch Dimension, the constraints): the
        nearest first, the sketch's own before a projected one, the sketch's two axes (over
        which the origin's planes lie edge-on) after every other curve there
        (sketch_infer_core.curves_under). `kinds`: TypeIds the curve must have (None: any)."""
        hits = self.hits
        if kinds is not None:
            hits = [(geo, c) for geo, c in hits if self.type_of(geo) in kinds]
        return icore.curves_under(raw, hits, tol)


def _type_of(sketch, geo):
    try:
        if geo >= 0:
            return sketch.Geometry[geo].TypeId
        return list(sketch.ExternalGeo)[-geo - 1].TypeId
    except Exception:
        return ""


def _on_arc_middle(snap, type_id):
    """Did the snap land on the middle of an arc of a circle (its triangle glyph)?"""
    target = getattr(snap, "target", None)
    return (
        target is not None
        and target.kind == icore.MIDDLE
        and target.geo == snap.curve
        and type_id == "Part::GeomArcOfCircle"
    )


def project_on(sketch, geo, raw):
    """The point of curve `geo` nearest to raw (sketch coordinates)."""
    if geo in (-1, -2):
        return (raw[0], 0.0) if geo == -1 else (0.0, raw[1])
    try:
        from .sketch_build import geometry

        g = geometry(sketch, geo)
        t = g.parameter(_v(raw))
        p = g.value(t)
        return (p.x, p.y)
    except Exception:
        return raw


def snap_pixels(ratio=1.0):
    """How close (screen pixels) the pointer must be to a snap point (sketch_infer)."""
    from . import sketch_infer

    return sketch_infer.snap_pixels(ratio)


def pick_pixels():
    try:
        return max(
            5.0,
            float(
                App.ParamGet("User parameter:BaseApp/Preferences/View").GetFloat("PickRadius", 5.0)
            ),
        )
    except Exception:
        return 5.0


# -- the preview ----------------------------------------------------------------------------
# (part, colour, line width, dash pattern): the shape being drawn (the colour of new
# curves), its construction parts, picked curves (a constraint's or a circle's lines),
# the piece Trim removes (red, as Fusion shows it), guides and marks.
PARTS = (
    ("curves", "BLUE", 2.0, None),
    ("construction", "ORANGE", 1.5, 0xF0F0),
    ("picked", "#ffd43b", 3.0, None),
    ("remove", "#ff5c5c", 3.0, None),
    ("guides", "GUIDE", 1.5, 0xF0F0),
    ("marks", "GUIDE", 2.0, None),
)
PART_NAMES = tuple(p[0] for p in PARTS)


class Preview:
    """The shape being drawn and its hints, drawn over the sketch (Coin nodes of our own
    under the view's root, never FreeCAD's edit nodes): solid curves in the colour of new
    curves (orange while new curves are construction), dashed construction parts, the
    picked curves of a pick step, dashed guides, marks and handle points."""

    def __init__(self, session):
        from pivy import coin

        from . import sketch_infer, sketch_mode

        self.session = session
        self.attached = False
        self.root = coin.SoAnnotation()
        self.root.setName("Fission180SketchTool")
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)
        self.transform = coin.SoTransform()
        self.root.addChild(self.transform)
        self.parts = {}
        for name, colour, width, pattern in PARTS:
            colour = {"BLUE": sketch_mode.BLUE, "ORANGE": sketch_mode.ORANGE}.get(colour, colour)
            colour = sketch_mode.look(colour)
            if colour == "GUIDE":
                colour = sketch_infer.GUIDE_COLOR
            sep = coin.SoSeparator()
            col = coin.SoBaseColor()
            col.rgb.setValue(*_rgb(colour))
            style = coin.SoDrawStyle()
            style.lineWidth = width
            if pattern:
                style.linePattern.setValue(pattern)
            coords = coin.SoCoordinate3()
            lines = coin.SoLineSet()
            for node in (col, style, coords, lines):
                sep.addChild(node)
            self.root.addChild(sep)
            self.parts[name] = (col, coords, lines)
        sep = coin.SoSeparator()
        col = coin.SoBaseColor()
        col.rgb.setValue(*_rgb(sketch_infer.GUIDE_COLOR))
        style = coin.SoDrawStyle()
        style.pointSize = 7.0
        self.point_coords = coin.SoCoordinate3()
        self.point_set = coin.SoPointSet()
        for node in (col, style, self.point_coords, self.point_set):
            sep.addChild(node)
        self.root.addChild(sep)
        self.dot = sketch_infer.SnapDot()  # where the point snaps (DrawTool.show_dot); on top
        self.root.addChild(self.dot.root)
        self._drawn = {}
        self.clear()

    def _attach(self):
        if self.attached:
            return
        self.session.view.getSceneGraph().addChild(self.root)
        self.attached = True

    def show(
        self, curves=(), construction=(), picked=(), guides=(), marks=(), points=(), remove=()
    ):
        """Polylines (lists of (x, y) sketch points) for each part; points: (x, y)."""
        from . import sketch_mode

        placement = self.session.sketch.getGlobalPlacement()
        self.transform.translation.setValue(*placement.Base)
        self.transform.rotation.setValue(*placement.Rotation.Q)
        colour = sketch_mode.ORANGE if sketch_mode.construction_mode() else sketch_mode.BLUE
        self.parts["curves"][0].rgb.setValue(*_rgb(sketch_mode.look(colour)))
        given = {
            "curves": curves,
            "construction": construction,
            "picked": picked,
            "remove": remove,
            "guides": guides,
            "marks": marks,
        }
        drawn = {name: [list(c) for c in given[name]] for name in PART_NAMES}
        drawn["points"] = list(points)
        for name in PART_NAMES:
            _col, coords, lines = self.parts[name]
            _set(coords, lines, drawn[name])
        self.point_coords.point.setNum(0)
        if drawn["points"]:
            pts = [(p[0], p[1], p[2] if len(p) > 2 else 0.0) for p in drawn["points"]]
            self.point_coords.point.setValues(0, len(pts), pts)
        self._drawn = drawn
        self._attach()

    def clear(self):
        for name in PART_NAMES:
            _col, coords, lines = self.parts[name]
            _set(coords, lines, [])
        self.point_coords.point.setNum(0)
        self.dot.clear()
        self._drawn = {}

    def show_dot(self, point, px, facing=None):
        """The snap dot at sketch point `point` (None: no dot); facing: SnapDot.show's (a
        3D Sketch point)."""
        if point is None:
            self.dot.clear()
            return
        placement = self.session.sketch.getGlobalPlacement()
        self.transform.translation.setValue(*placement.Base)
        self.transform.rotation.setValue(*placement.Rotation.Q)
        self.dot.show(point, px, facing=facing)
        self._attach()

    def drawn(self):
        out = {key: list(value) for key, value in self._drawn.items()}
        out["dot"] = [self.dot.point] if self.dot.point is not None else []
        return out

    def remove(self):
        try:
            if self.attached:
                self.session.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass
        self.attached = False


def _set(coords, lineset, polylines):
    points, counts = [], []
    for poly in polylines:
        if len(poly) < 2:
            continue
        points += [(p[0], p[1], p[2] if len(p) > 2 else 0.0) for p in poly]  # (3D Sketch)
        counts.append(len(poly))
    coords.point.setNum(0)
    lineset.numVertices.setNum(0)
    if points:
        coords.point.setValues(0, len(points), points)
        lineset.numVertices.setValues(0, len(counts), counts)


def circle_points(centre, radius, n=64):
    return [
        (
            centre[0] + radius * math.cos(2 * math.pi * i / n),
            centre[1] + radius * math.sin(2 * math.pi * i / n),
        )
        for i in range(n + 1)
    ]


def arc_points(centre, radius, a1, a2, n=48):
    step = (a2 - a1) / n
    return [
        (centre[0] + radius * math.cos(a1 + i * step), centre[1] + radius * math.sin(a1 + i * step))
        for i in range(n + 1)
    ]


def curve_points(sketch, geo, n=48):
    """A polyline along a sketch curve (for showing it picked)."""
    try:
        from .sketch_build import geometry

        if geo in (-1, -2):
            return []
        g = geometry(sketch, geo)
        if g.TypeId == "Part::GeomLineSegment":
            return [_xy(g.StartPoint), _xy(g.EndPoint)]
        return [_xy(p) for p in g.discretize(n)]
    except Exception:
        return []


# -- value boxes --------------------------------------------------------------------------
LENGTH, ANGLE, COUNT, RATIO = "length", "angle", "count", "ratio"


class Field:
    """One value a tool asks for while drawing (Fusion's value box)."""

    def __init__(self, name, kind, label="", low=None, high=None):
        self.name = name
        self.kind = kind
        self.label = label
        self.low = low
        self.high = high
        self.value = None  # what the pointer gives now (mm, radians, count, ratio)
        self.typed = None  # the value typed and taken (holds until the shape is made)
        self.formula = None  # the parameter / formula typed for it (FreeCAD's spelling)
        self.anchor = None  # sketch point the box sits beside

    def shown(self):
        value = self.typed if self.typed is not None else self.value
        if value is None:
            return ""
        if self.kind == LENGTH:  # in the design's units, like Fusion (mm: as before)
            return _length_text(value)
        if self.kind == ANGLE:
            return "%s deg" % _num(math.degrees(value))  # no-tr (typed on from here: shown())
        if self.kind == COUNT:
            return "%d" % int(value)
        return _num(value, 3)

    def parse(self, text):
        """The value typed (mm, radians, count or ratio); ValueError with the reason."""
        text = text.strip()
        if not text:
            raise ValueError(tr("Type a value."))
        if self.kind in (COUNT, RATIO):
            try:
                value = typed_number.plain(text)
            except ValueError:
                if text.strip("+- ").lower() in ("nan", "inf"):
                    raise ValueError(tr("Not a number: {typed}", typed=text))
                # "2*3", "1/3", a number parameter: read as every value box reads
                from . import parameters

                value = parameters.read(App.ActiveDocument, text, "number").value
            if math.isnan(value):
                raise ValueError(tr("Not a number: {typed}", typed=text))
            self._limits(value)  # (first: 1e999 is no whole number, int() raises on it)
            if self.kind == COUNT:
                value = int(round(value))
        else:
            # read the one way every value box reads (parameters.read, wave 7): a plain
            # number in the design's units, a parameter or a formula (Fusion's way:
            # "Head_Diam", "Support_Width / 2"; the dimension made from it then follows the
            # parameter, parameters.bind_typed in Tool.make), `Name = value` makes Name
            from . import parameters

            def limits(got):
                self._limits(math.radians(got.value) if self.kind == ANGLE else got.value)

            # (a value these limits refuse makes no parameter: `Len=0mm` left Len behind)
            got = parameters.read_typed(App.ActiveDocument, text, self.kind, check=limits)
            self.formula = None if got.plain else got.freecad
            value = math.radians(got.value) if self.kind == ANGLE else got.value
        self._limits(value)
        return value

    def _limits(self, value):
        """ValueError with the reason when the box cannot take `value` (mm, radians, a count
        or a ratio)."""
        if self.kind == LENGTH and value <= 1e-7:
            raise ValueError(tr("The value must be more than 0."))
        if self.low is not None and value < self.low:
            raise ValueError(tr("The value must be at least {least}.", least=_num(self.low)))
        if self.high is not None and value > self.high:
            raise ValueError(tr("The value must be at most {most}.", most=_num(self.high)))


def _length_text(mm):
    """A length as the box shows it: in the design's units ("25.4 mm", "1 in")."""
    try:
        from . import browser_core

        return browser_core.length_text(mm, App.ActiveDocument)
    except Exception:
        return "%s mm" % _num(mm)


def _plain_length(number):
    """A plain number typed in a length box, in mm: it is in the design's units ("2" in a
    design in inches is 2 in, as in Fusion; it was 2 mm, beta 3 VEX QA)."""
    try:
        from . import browser_core

        return browser_core.plain_length(number, App.ActiveDocument)
    except Exception:
        return float(number)


def _num(value, digits=2):
    text = ("%." + str(digits) + "f") % value
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text if text not in ("-0", "") else "0"


# no-tr: begin
BOX_STYLE = (
    "QLineEdit { background: #f5f5f5; color: #111111; border: 1px solid #9aa4b1;"
    " border-radius: 2px; padding: 1px 4px; }"
    ' QLineEdit[current="true"] { border: 2px solid #3fa9f5; background: #ffffff; }'
    ' QLineEdit[typed="true"] { font-weight: bold; }'
    ' QLineEdit[bad="true"] { border: 2px solid #d9480f; }'
)
# no-tr: end
BOX_NAME = "Fission180SketchValue"
CARET_COLOUR = "#111111"  # the box's text colour (BOX_STYLE)
# keys that move the caret in the box being typed into (Fusion; FreeCAD's 3D view pans
# with the arrow keys, which is where they went: Luca, 2026-11-02)
CARET_KEYS = (QtCore.Qt.Key_Left, QtCore.Qt.Key_Right, QtCore.Qt.Key_Home, QtCore.Qt.Key_End)
UP_DOWN = (QtCore.Qt.Key_Up, QtCore.Qt.Key_Down)
# signs that go into a box once something is typed: 3", 1' 6", 45\u00b0, 2^3, max(w; 5) (the "
# key did nothing: 3" typed in a millimetre design was 3 mm, 2026-12-21 hunt)
UNIT_SIGNS = "_;\"'\u00b0^%"


class ValueBox(QtWidgets.QLineEdit):
    """One value box. Read-only and never has the keyboard (keys come from the 3D view),
    so Qt draws no text cursor in it: the caret is drawn here, where the next key typed
    goes."""

    def __init__(self, parent):
        super().__init__(parent)
        self.caret = None  # character position of the caret in the box's text, or None

    def set_caret(self, position):
        # (setText puts Qt's cursor at the end: put it back at the caret each time)
        if position is not None and self.cursorPosition() != position:
            self.setCursorPosition(position)
        if position != self.caret:
            self.caret = position
            self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.caret is None:
            return
        try:
            rect = self.cursorRect()
            painter = QtGui.QPainter(self)
            painter.setPen(QtGui.QPen(QtGui.QColor(CARET_COLOUR), 1))
            x = rect.center().x()
            painter.drawLine(x, rect.top() + 1, x, rect.bottom() - 1)
            painter.end()
        except Exception:
            pass


class Boxes:
    """The value boxes of the step being drawn. They never take the keyboard: keys
    typed on the 3D view come here (DrawTool.key). While a value is typed, a caret shows
    where the next key goes; Left / Right / Home / End move it, Backspace / Delete take
    out the character before / after it (Fusion's value box; the arrow keys panned the
    view before)."""

    def __init__(self, tool):
        self.tool = tool
        self.fields = []
        self.current = 0
        self.typing = None  # text being typed into the current box (None: not typing)
        self.refused = False  # that text was just refused: the next character starts over
        self.caret = 0  # where in `typing` the next character goes
        self.widgets = {}
        self._names = []  # the parameter names offered under the box being typed in

    def set_fields(self, fields):
        """The boxes of a new step (the old ones go)."""
        self.discard()
        self.fields = list(fields)
        self.current = 0
        self.typing = None
        self.caret = 0
        gl = self.tool.session.gl
        for field in self.fields:
            box = ValueBox(gl)
            box.setObjectName(BOX_NAME)
            box.setFocusPolicy(QtCore.Qt.NoFocus)
            box.setReadOnly(True)
            # the pointer passes over a box to the view (the drawing goes on under it)
            box.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)
            box.setStyleSheet(BOX_STYLE)
            box.setProperty("field", field.name)
            box.hide()
            self.widgets[field.name] = box

    def field(self, name):
        for f in self.fields:
            if f.name == name:
                return f
        return None

    def typed(self, name):
        f = self.field(name)
        return f.typed if f is not None else None

    def refresh(self):
        """Put each box beside its anchor with its value (called after every move)."""
        session = self.tool.session
        gl = session.gl
        if gl is None:
            return
        placement = session.sketch.getGlobalPlacement()
        ratio = gl.devicePixelRatioF() or 1.0
        for i, field in enumerate(self.fields):
            box = self.widgets.get(field.name)
            if box is None:
                continue
            if field.anchor is None or (
                field.value is None and field.typed is None and self.typing is None
            ):
                box.hide()
                continue
            text = field.label + " " if field.label else ""
            caret = None
            if i == self.current and self.typing is not None:
                caret = len(as_shown(text)) + max(0, min(self.caret, len(self.typing)))
                text += self.typing
            else:
                text += field.shown()
            if box.text() != text:
                box.setText(text)
            if isinstance(box, ValueBox):
                box.set_caret(caret)
            for prop, value in (
                ("current", i == self.current),
                ("typed", field.typed is not None),
            ):
                if bool(box.property(prop)) != value:
                    box.setProperty(prop, value)
                    box.style().unpolish(box)
                    box.style().polish(box)
            width = box.fontMetrics().horizontalAdvance(text + "00") + 14
            if box.width() != max(64, width):
                box.setFixedWidth(max(64, width))
            try:
                x, y = session.view.getPointOnViewport(placement.multVec(_v(field.anchor)))
            except Exception:
                box.hide()
                continue
            px, py = int(x / ratio) + 14, int(gl.height() - y / ratio) + 10 + 26 * i
            px = max(2, min(px, gl.width() - box.width() - 2))
            py = max(2, min(py, gl.height() - box.height() - 2))
            box.move(px, py)
            if not box.isVisible():
                box.show()
                box.raise_()

    def key(self, event):
        """A key for the boxes; True when it was used."""
        if not self.fields:
            return False
        key = event.key()
        text = event.text()
        mods = event.modifiers() & ~(QtCore.Qt.KeypadModifier | QtCore.Qt.ShiftModifier)
        if mods == QtCore.Qt.ControlModifier and key == QtCore.Qt.Key_V:
            return self.paste()
        if mods != QtCore.Qt.NoModifier:
            return False
        refused, self.refused = self.refused, False
        if key == QtCore.Qt.Key_Tab or key == QtCore.Qt.Key_Backtab:
            if key == QtCore.Qt.Key_Tab and self.fill_name():
                return True  # (Tab filled the lit parameter name in: the box stays)
            self.close_names()
            if self.typing is not None and not self.take():
                return True
            step = -1 if key == QtCore.Qt.Key_Backtab else 1
            self.current = (self.current + step) % len(self.fields)
            self.refresh()
            return True
        if key == QtCore.Qt.Key_Backspace:
            if self.typing is not None and self.caret > 0:
                self.typing = self.typing[: self.caret - 1] + self.typing[self.caret :]
                self.caret -= 1
                self.refresh()
                self.offer_names()
            return True
        if key == QtCore.Qt.Key_Delete:
            if self.typing is None:
                return False  # the sketch's Delete
            if self.caret < len(self.typing):
                self.typing = self.typing[: self.caret] + self.typing[self.caret + 1 :]
                self.refresh()
            return True
        if key in CARET_KEYS:
            self.move_caret(key)
            return True
        if key in UP_DOWN:
            if self.typing is not None and self._names:
                from . import parameters_complete

                parameters_complete.step(1 if key == QtCore.Qt.Key_Down else -1)
            return self.typing is not None  # nothing to step through: kept off the view
        # A parameter name or a formula is typed like a number (wave 7, sketch-c: Head_Diam,
        # Support_Width / 2; "=" in front still works). A letter typed into an empty box
        # starts a name when a parameter of the design starts with it (Fusion: the keys go to
        # the value box while one is shown); any other letter is still its tool's shortcut
        # (L, C, X...). Once something is typed, letters and _ go into the box (a unit, a
        # name), ";" separates arguments.
        value_char = typed_number.begins_value(text, ".,-+*/()=")
        unit_char = text and (text.isalpha() or text in UNIT_SIGNS) and self.typing
        if not value_char and not unit_char and self.starts_name(text):
            unit_char = True
        if value_char or unit_char or (text == " " and self.typing):
            self._insert(text, over=bool(refused and value_char))
            return True
        return False

    def _insert(self, text, over=False):
        """`text` goes into the current box at the caret. `over`: instead of what is there (the
        value typed after a refused one is a new one: "0", "20" was 020 and "5 kg", "20" was
        "5 kg20", refused again and again)."""
        if self.typing is None or over:
            self.typing = ""
            self.caret = 0
        self.caret = max(0, min(self.caret, len(self.typing)))
        text = typed_number.western(text)
        self.typing = self.typing[: self.caret] + text + self.typing[self.caret :]
        self.caret += len(text)
        self._bad(False)
        self.refresh()
        self.offer_names()

    def pasted(self):
        """The copied text when it can go into the current box: anything on one line while a
        value is typed, else only what is a value for it (FreeCAD's copied curves and other
        text stay with the sketch's own Paste)."""
        if not self.fields:
            return ""
        text = QtWidgets.QApplication.clipboard().text().strip()
        if not text or len(text) > 200 or len(text.splitlines()) > 1:
            return ""
        if self.typing is not None:
            return text
        kind = self.fields[self.current].kind
        try:
            from . import parameters

            parameters.read(
                App.ActiveDocument, text, kind if kind in (LENGTH, ANGLE) else "number"
            )
            return text
        except Exception:
            return ""

    def paste(self):
        """Ctrl+V: the copied value goes into the box (it did nothing, 2026-12-21 hunt)."""
        text = self.pasted()
        if not text:
            return False
        self._insert(text)
        return True

    # -- parameter names while typing (the list of parameters_complete.py) -------------------
    def starts_name(self, text):
        """A letter typed into an empty box that starts a name: a parameter's, or a new
        one (`Width=5mm` makes the parameter). Fusion: while a value box is shown the keys
        go to it, letters too, whatever key they are elsewhere (Autodesk's own lesson
        "Create parameter based sketches": "Instead of entering a dimension, type a
        parameter name followed by the equals symbol and the value ... enter L1=20", L
        being Line's key). Before this (wave 7, replay-f) only a letter that starts an
        EXISTING parameter went into the box, so the first `Width=5mm` of a design ran
        Measure (i), Dimension (d), Trim (t) and Hole (h) one after the other."""
        if self.typing is not None or not self.fields or not text:
            return False
        if self.fields[self.current].kind in (COUNT, RATIO):
            return False
        from . import sketch_draw_core

        return sketch_draw_core.letter_starts_name(text)

    def offer_names(self):
        """The matching parameter names under the box being typed in."""
        try:
            from . import parameters_complete

            box = None
            if self.typing is not None and self.fields:
                field = self.fields[self.current]
                if field.kind not in (COUNT, RATIO):
                    box = self.widgets.get(field.name)
            if box is None or not box.isVisible():
                if self._names:
                    parameters_complete.hide()
                self._names = []
                return
            self._names = parameters_complete.offer(box, self.typing, self.caret)
        except Exception as exc:
            warn("parameter names: %s" % exc)

    def fill_name(self):
        """Enter / Tab while the list is open: the lit name goes into the box. False when
        there is nothing to fill in (no list, or the name is typed in full)."""
        if not self._names or self.typing is None:
            return False
        try:
            from . import parameters_complete

            name = parameters_complete.lit()
            if name is None:
                self._names = []
                return False
            _start, word = parameters_complete.fragment(self.typing, self.caret)
            if word == name:
                self.close_names()
                return False
            self.typing, self.caret = parameters_complete.complete(self.typing, self.caret, name)
            self.close_names()
            self.refresh()
            return True
        except Exception as exc:
            warn("parameter names: %s" % exc)
            return False

    def close_names(self):
        """Hide the list; True when it was open (Esc closes only the list)."""
        was = bool(self._names)
        self._names = []
        if was:
            try:
                from . import parameters_complete

                parameters_complete.hide()
            except Exception:
                pass
        return was

    def move_caret(self, key):
        """Left / Right / Home / End in the current box. A box showing the pointer's value
        is typed into from that value (Fusion edits the shown value), the caret at its end
        before the move."""
        if self.typing is None:
            shown = self.fields[self.current].shown()
            if not shown:
                return
            self.typing = shown
            self.caret = len(shown)
        if key == QtCore.Qt.Key_Left:
            self.caret = max(0, self.caret - 1)
        elif key == QtCore.Qt.Key_Right:
            self.caret = min(len(self.typing), self.caret + 1)
        elif key == QtCore.Qt.Key_Home:
            self.caret = 0
        elif key == QtCore.Qt.Key_End:
            self.caret = len(self.typing)
        self.refresh()

    def take(self):
        """Take what was typed into the current box. False (box marked) when it is not a
        value for that box."""
        if self.typing is None:
            return True
        field = self.fields[self.current]
        if not self.typing.strip():
            # everything typed was taken out again: the pointer gives the value, as before (an
            # empty box refused every click with "Type a value.")
            self.typing = field.typed = field.formula = None
            self.close_names()
            self._bad(False)
            self.refresh()
            return True
        try:
            value = field.parse(self.typing)
        except Exception as exc:
            # (an error of another kind must not get out: Enter then ended the tool and the
            # shape being drawn was gone)
            if not isinstance(exc, ValueError):
                warn("%s: %s" % (self.tool.title, exc))
            self._bad(True)
            self.refused = True
            self.tool.say(str(exc) if isinstance(exc, ValueError) else tr("That cannot be used."))
            return False
        field.typed = value
        self.typing = None
        self.close_names()
        self._bad(False)
        self.refresh()
        return True

    def _bad(self, on):
        try:
            box = self.widgets.get(self.fields[self.current].name)
            if box is not None and bool(box.property("bad")) != on:
                box.setProperty("bad", on)
                box.style().unpolish(box)
                box.style().polish(box)
        except Exception:
            pass

    def busy(self):
        """Something is typed or taken in this step."""
        return self.typing is not None or any(f.typed is not None for f in self.fields)

    def discard(self):
        for box in self.widgets.values():
            try:
                box.hide()
                box.setParent(None)
                box.deleteLater()
            except Exception:
                pass
        self.widgets = {}
        self.fields = []
        self.typing = None
        self.refused = False
        self.close_names()


def remove_stray_boxes(gl):
    """Value boxes and hints of an earlier tool left on the 3D view (they are children
    of it)."""
    try:
        for box in gl.findChildren(QtWidgets.QLineEdit, BOX_NAME):
            box.hide()
            box.deleteLater()
        for label in gl.findChildren(QtWidgets.QLabel, HINT_NAME):
            label.hide()
            label.deleteLater()
    except Exception:
        pass


HINT_NAME = "Fission180SketchHint"
# no-tr: begin
HINT_STYLE = (
    "QLabel { background: rgba(32, 36, 44, 220); color: #f0f0f0; border: 1px solid #56606f;"
    " border-radius: 2px; padding: 2px 6px; }"
    ' QLabel[warning="true"] { color: #ffb86b; }'
)
# no-tr: end


class Hint(QtWidgets.QLabel):
    """What the tool wants next, beside the pointer (Fusion shows its prompts there).
    A child of the 3D view that lets the mouse through, so it never blocks the drawing
    (a tooltip under the pointer took the mouse moves). A refusal shows for a moment in
    orange, then the prompt again."""

    def __init__(self, gl):
        super().__init__(gl)
        self.setObjectName(HINT_NAME)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)
        self.setStyleSheet(HINT_STYLE)
        self.prompt = ""
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._back)
        self.hide()

    def set_prompt(self, text):
        self.prompt = text
        if not self._timer.isActive():
            self._show(text, False)

    def warn_text(self, text):
        self._show(text, True)
        self._timer.start(2500)

    def calm(self):
        """A refusal is over (the next click was right): the prompt shows again."""
        if self._timer.isActive():
            self._timer.stop()
            self._show(self.prompt, False)

    def _back(self):
        try:
            self._show(self.prompt, False)
        except Exception:
            pass

    def _show(self, text, warning):
        self.setText(text)
        if bool(self.property("warning")) != warning:
            self.setProperty("warning", warning)
            self.style().unpolish(self)
            self.style().polish(self)
        self.adjustSize()
        self.follow()
        if text and not self.isVisible():
            self.show()
            self.raise_()

    def follow(self, pos=None):
        """Sit just above the pointer (the value boxes are below their points), to its
        right, or to its left in the right part of the view (FreeCAD's panels float over
        the view's right side)."""
        parent = self.parentWidget()
        if parent is None:
            return
        if pos is None:
            pos = parent.mapFromGlobal(pointer.global_pos())
        px, py = mirror.across(parent.width(), int(pos.x())), int(pos.y())
        right = self._right_limit(parent)
        if px + 18 + self.width() > right:
            x = px - self.width() - 18
        else:
            x = px + 18
        y = py - self.height() - 18
        x = mirror.across(parent.width(), max(2, min(x, right - self.width() - 2)), self.width())
        y = max(2, min(y, parent.height() - self.height() - 2))
        if self.pos() != QtCore.QPoint(x, y):
            self.move(x, y)

    @staticmethod
    def _right_limit(parent):
        """Where the view stops being visible on the right: the left edge of FreeCAD's
        panel floating over it (the sketch palette's), else the view's own edge."""
        limit = parent.width()
        try:
            main = Gui.getMainWindow()
            panel = main.findChild(QtWidgets.QFrame, "Fission180SketchPalette")
            if panel is not None and panel.isVisible():
                left = parent.mapFromGlobal(panel.mapToGlobal(QtCore.QPoint(0, 0))).x()
                left = mirror.across(parent.width(), left, panel.width())
                if 0 < left < limit:
                    limit = left
        except Exception:
            pass
        return limit

    def discard(self):
        try:
            self._timer.stop()
            self.hide()
            self.setParent(None)
            self.deleteLater()
        except RuntimeError:
            pass


def no_point(snap):
    """True when `snap` sits on no point of the sketch (it may be on a curve)."""
    return snap is not None and snap.key is None and snap.mid_of is None and snap.target is None


def unsnapped(snap):
    """True when `snap` sits on nothing of the sketch (no point, curve or crossing)."""
    return (
        snap is not None
        and snap.key is None
        and snap.curve is None
        and snap.mid_of is None
        and snap.target is None
    )


# -- the tool ------------------------------------------------------------------------------
class DrawTool:
    """Base of Fission 180's own sketch tools. A subclass sets `title` and implements
    prompt(), fields(), moved(snap) / clicked(snap) and, for drawing tools, build()."""

    title = ""
    command = ""
    repeat = True  # Fusion: the tool stays on for the next shape
    # a new line along a line already there gives up the stretch they share (lying wholly on
    # it, it goes: that line is the side; no twin on top of it; sketch_used_up.merge): the
    # 3-Point Rectangle, the Midpoint Line, the Edge Polygon; `absorbs_guides`: a construction
    # side the edge holds whole goes too (the rectangle)
    absorbs_twins = False
    absorbs_guides = False
    direction_steps = ()  # steps whose point is the end of a direction from the last point
    pick_steps = ()  # steps that pick a curve (no point snapping)
    # a click on an edge or corner of the model projects it into the sketch (Fusion's "Auto
    # project edges on reference", sketch_reference.py): the drawing and constraint tools
    references_model = False
    # the second press of a double-click is no second click (the tools that draw a shape: a
    # double-click by a hand not quite still made a circle of 0.3 mm that nobody sees)
    one_click = False

    def __init__(self, session):
        self.session = session
        self.sketch = session.sketch
        self.doc = session.doc
        self.active = False
        self.step = 0
        self.snaps = []  # the Snap of each click of the shape being drawn
        self.picks = []  # curves picked (pick steps)
        self.last = None  # Snap at the last move
        self.boxes = Boxes(self)
        self.preview = Preview(session)
        self.acquired = []  # hovered sketch points (guides), newest last
        self._geometry = None
        self._pressed = None
        self._double = False  # the press being followed was a double-click's second one
        self.press_pos = None  # widget position of the last left press
        self.drag_pixels = 0  # how far the pointer went since the press (pixels)
        self._busy = False
        self._applying = False
        self.hint = None  # the prompt beside the pointer (Hint)
        # the snap point and the grid lines the point sat on at the event before: with the VR
        # laser they hold against a small wobble (sketch_infer_core.sticky_snap, grid_held;
        # Luca on the Quest); never for the mouse (pointer.in_event)
        self._held_snap = None
        self._held_grid = None
        self._held_result = None  # the guide or direction it was on (sketch_infer_core.Options.held)
        self._held_curve = None  # the curve it was on

    # -- life cycle --------------------------------------------------------------------------
    def start(self):
        session = self.session
        old = getattr(session, "tool", None)
        if old is not None and old is not self:
            old.stop()
        session.tool = self
        self.active = True
        self._enter_step(0)
        gl = session.gl
        if gl is not None:
            remove_stray_boxes(gl)
            try:
                self.hint = Hint(gl)
            except Exception as exc:
                warn("%s: %s" % (self.title, exc))
        self._set_cursor()
        try:
            if session.viewer is not None:
                session.viewer.setFocus()
        except Exception:
            pass
        self._tell()
        log("%s: %s" % (self.title, self.prompt()))

    def _cursor_widget(self):
        """The widget FreeCAD's tools put their cursor on (the 3D viewer; its drawing
        area inherits it, and SketchSession.tool_running reads it there)."""
        session = self.session
        return session.viewer if session.viewer is not None else session.gl

    def _own_cursor(self, widget):
        """This tool's pointer: the crosshair with its picture (sketch_cursor.py)."""
        from . import sketch_cursor

        ratio = widget.devicePixelRatioF()
        held = getattr(self, "_cursor_held", None)  # (set on every mouse move: kept)
        if held is None or held[0] != ratio:
            held = self._cursor_held = (ratio, sketch_cursor.cursor_for(self.command, widget))
        return held[1]

    def _set_cursor(self):
        widget = self._cursor_widget()
        try:
            if widget is None:
                return
            cursor = self._own_cursor(widget)
            current = widget.cursor()
            if (
                current.shape() != cursor.shape()
                or current.pixmap().cacheKey() != cursor.pixmap().cacheKey()
            ):
                widget.setCursor(cursor)
        except Exception:
            try:
                if widget is not None and widget.cursor().shape() != CROSS:
                    widget.setCursor(QtGui.QCursor(CROSS))
            except Exception:
                pass

    def _taken_over(self):
        """A FreeCAD tool started while this one ran (L, C, D... go straight to FreeCAD's
        tools): its own picture cursor is on the view. (Panning and orbiting show
        FreeCAD's picture cursors too, but only while a mouse button is held.)"""
        from . import sketch_cursor

        widget = self._cursor_widget()
        try:
            if pointer.buttons() != QtCore.Qt.NoButton:
                return False
            if widget is None:
                return False
            cursor = widget.cursor()
            return cursor.shape() == QtCore.Qt.BitmapCursor and not sketch_cursor.is_own(cursor)
        except Exception:
            return False

    def _take_keys(self):
        """The pointer is over the 3D view: typed values go to the tool's boxes, as with
        FreeCAD's tools (they give their value field the keyboard). Never taken from a
        field the user is typing in."""
        viewer = self.session.viewer
        try:
            focus = QtWidgets.QApplication.focusWidget()
            if viewer is None or focus is viewer:
                return
            if isinstance(
                focus, (QtWidgets.QLineEdit, QtWidgets.QAbstractSpinBox, QtWidgets.QTextEdit)
            ):
                return
            viewer.setFocus()
        except Exception:
            pass

    def stop(self):
        """End the tool (Esc, OK, another tool, the sketch closing)."""
        if not self.active:
            return
        self.active = False
        session = self.session
        if getattr(session, "tool", None) is self:
            session.tool = None
        self.boxes.discard()
        self.preview.clear()
        self.preview.remove()
        if self.hint is not None:
            self.hint.discard()
            self.hint = None
        widget = self._cursor_widget()
        try:
            from . import sketch_cursor
            from .sketch_mode import _is_valid

            if widget is not None and _is_valid(widget) and sketch_cursor.is_own(widget.cursor()):
                widget.setCursor(QtGui.QCursor(QtCore.Qt.ArrowCursor))
        except Exception:
            pass
        log("%s: ended" % self.title)

    def finish(self):
        """OK / Enter with nothing typed: what can be kept is made, then the tool ends."""
        try:
            self.on_finish()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
        self.stop()

    def on_finish(self):
        """A tool whose last step only adjusts a value (the conic's rho) makes the shape."""

    def changed(self):
        """The sketch changed (a commit, undo...): snapping lists are rebuilt."""
        self._geometry = None

    def undone(self):
        """Undo / redo while the tool runs: the half-drawn shape may refer to curves that
        are gone; it starts afresh."""
        self._geometry = None
        if self.step:
            self._enter_step(0)
            self.preview.clear()
            self._tell()  # (the prompt still asked for the next point of the shape dropped)

    # -- steps ---------------------------------------------------------------------------------
    def _enter_step(self, step):
        self.step = step
        if step == 0:
            self.snaps = []
            self.picks = []
        self.boxes.set_fields(self.fields())

    def next_step(self):
        """The click of this step is done: on to the next one (or make the shape)."""
        self._calm()
        if self.step + 1 >= self.steps():
            self.make()
            return
        self._enter_step(self.step + 1)
        self._tell()

    def steps(self):
        return 2

    def prompt(self):
        return "click"

    def fields(self):
        return []

    def _tell(self):
        """Show what the tool wants next beside the pointer."""
        try:
            if self.hint is not None:
                self.hint.set_prompt(tfmt("{tool}: {message}", tool=self.title, message=self.prompt()))
        except Exception:
            pass

    def _calm(self):
        """The refusal beside the pointer goes: what it was about is done right now."""
        try:
            if self.hint is not None:
                self.hint.calm()
        except Exception:
            pass

    def say(self, text):
        """A refusal or note beside the pointer for a moment (and in the log)."""
        text = (
            text
            if text.startswith(self.title)
            else tfmt("{tool}: {message}", tool=self.title, message=text)
        )
        log(text)
        try:
            if self.hint is not None:
                self.hint.warn_text(text)
            else:
                from . import commands

                commands.tell(text)
        except Exception:
            pass

    def hint_text(self):
        """The text beside the pointer now (tests)."""
        try:
            return self.hint.text() if self.hint is not None and self.hint.isVisible() else ""
        except RuntimeError:
            return ""

    # -- the mouse ---------------------------------------------------------------------------
    def mouse(self, obj, event):
        """True when the event is the tool's (the caller swallows it)."""
        if not self.active or self._busy:
            return False
        try:
            return self._mouse(obj, event)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
            return False

    def _mouse(self, obj, event):
        session = self.session
        gl = session.gl
        if session.closed or gl is None:
            self.stop()
            return False
        kind = event.type()
        if kind == QtCore.QEvent.MouseMove:
            buttons = event.buttons()
            if buttons not in (QtCore.Qt.NoButton, QtCore.Qt.LeftButton):
                return False  # panning / orbiting (FreeCAD shows its own cursor meanwhile)
            if buttons == QtCore.Qt.NoButton and self._taken_over():
                # a FreeCAD tool started meanwhile (its own cursor): it has the view now
                self.stop()
                return False
            self._set_cursor()  # FreeCAD puts its idle cursor back after a pan or orbit
            self._take_keys()
            if self.hint is not None:
                self.hint.follow(event.position())
            view = self._view(obj, event)
            if view is None:
                return False
            snap = self.snap_for(view, event)
            self.last = snap
            if buttons == QtCore.Qt.LeftButton and self._pressed is not None:
                self.drag_pixels = (event.position() - self._pressed[0]).manhattanLength()
                self.dragged(snap, view)
                return True
            self.moved(snap)
            self.show_dot(snap)
            self.boxes.refresh()
            return False  # FreeCAD lights up what is under the pointer
        if kind in PRESSES:
            if event.button() != QtCore.Qt.LeftButton:
                return False
            if (
                kind == QtCore.QEvent.MouseButtonDblClick
                and self.one_click
                and self.press_pos is not None
                and same_spot(event.position(), self.press_pos)
            ):
                self._pressed = None  # (its release is no click either)
                return True
            view = self._view(obj, event)
            self.press_pos = event.position()
            if view is None:
                return True
            snap = self.snap_for(view, event)
            if (
                self.references_model
                and not snap.free
                and (unsnapped(snap) or (self.snap_dot and no_point(snap)))
            ):
                # Fusion's "Auto project edges on reference": a click on an edge or corner
                # of the model that is not in the sketch projects it (purple), and the
                # point or pick lands on it (sketch_reference.py). A point being placed
                # that is only on a sketch curve there (an axis) still takes a corner of
                # the model; a pick tool that hit a sketch curve has what it wants.
                from . import sketch_reference

                if sketch_reference.project_under(
                    session, event.position(), self.title, corners_only=not unsnapped(snap)
                ):
                    self._geometry = None
                    snap = self.snap_for(view, event)
            self.last = snap
            self._pressed = (event.position(), snap)
            self._double = kind == QtCore.QEvent.MouseButtonDblClick
            self.drag_pixels = 0
            self.pressed(snap, view)
            return True
        if kind == QtCore.QEvent.MouseButtonRelease:
            if event.button() != QtCore.Qt.LeftButton:
                return False
            pressed, self._pressed = self._pressed, None
            double, self._double = self._double, False
            if pressed is None:
                return True
            view = self._view(obj, event)
            snap = self.snap_for(view, event) if view is not None else pressed[1]
            # (the click is placed: the next point is caught afresh, never held on this one)
            self._held_snap = self._held_grid = self._held_result = self._held_curve = None
            moved = (event.position() - pressed[0]).manhattanLength() if view is not None else 0
            if double and moved <= 4 and self.chain_double_click():
                return True
            self.released(pressed[1], snap, moved)
            return True
        return False

    def chain_double_click(self):
        """A double-click on a curve while the tool's Objects selection is on: Fusion takes
        the whole chain of curves joined to it, as it does outside a command (parity/
        selection.md; the book's "double-click a line of the triangle" in Circular
        Pattern). True when this was one (the release is then no second click).

        For the tools that keep their curves in `objects`, add or drop one with
        toggle(geo) and note the curve under a press in `_press_hit` (the patterns, Mirror,
        Move/Copy, Scale). Before, the second click of the double-click was a click like
        the first: the curve was picked and dropped again."""
        try:
            objects = getattr(self, "objects", None)
            hit = getattr(self, "_press_hit", None)
            toggle = getattr(self, "toggle", None)
            if getattr(self, "field", None) != "objects" or not isinstance(objects, list):
                return False
            if isinstance(hit, bool) or not isinstance(hit, int) or toggle is None:
                return False
            from . import sketch_select, sketch_select_core

            chain = sketch_select_core.chain(sketch_select.curves_of(self.sketch), hit)
            self._press_hit = None
            if getattr(self, "_box", None) is not None:
                self._box = None
            added = 0
            for geo in chain:
                if geo not in self.objects:
                    toggle(geo)
                    added += 1
            log("%s: double-click took a chain of %d curve(s)" % (self.title, len(chain)))
            return True
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
            return False

    def pressed(self, snap, view):
        """A left press (the click happens at the release, as in FreeCAD's tools)."""

    def dragged(self, snap, view):
        """The pointer moved with the button held (Trim's drag)."""
        self.moved(snap)
        self.boxes.refresh()

    def released(self, press_snap, snap, moved):
        """The click: the press's snap is where it happened."""
        self._click(press_snap)

    def _click(self, snap):
        """One click of the shape (Enter makes one too, at the pointer)."""
        if self.step in self.pick_steps:
            self.pick(snap)
            return
        if not self.boxes.take():
            return
        snap = self.adjust(snap) or snap
        if not self.accept(snap):
            return
        self.snaps.append(snap)
        if snap.key is not None and snap.key not in self.acquired:
            self.acquired.append(snap.key)
        self.next_step()

    def accept(self, snap):
        """False when a click cannot be taken (the shape would have no size)."""
        return True

    def adjust(self, snap):
        """The snap with the typed values applied (a typed length moves the point)."""
        return snap

    def pick(self, snap):
        """A click in a pick step (a curve to work on)."""

    def use_selection(self, selection):
        """What was selected when the tool started ([(geo, pos)], pos 0 for a curve): a
        tool that picks curves first can take them (Fusion takes a selection made before
        the command)."""

    def moved(self, snap):
        """The pointer moved: update the preview and the boxes' values."""

    # -- where the pointer goes -----------------------------------------------------------
    def _view(self, obj, event):
        from .sketch_infer import _ViewMap

        view = _ViewMap(self.session, obj, event.position())
        return view if view.ok else None

    def geometry(self):
        if self._geometry is None:
            self._geometry = Geometry(self.sketch)
        return self._geometry

    def type_of(self, geo):
        """The TypeId of curve `geo` (_type_of), from the tool's snapping lists: no copy of
        the sketch's curves per question (they are rebuilt on every change). A tool made
        without being started (the AI's sketch actions make them so) reads the sketch."""
        if not hasattr(self, "_geometry"):
            return _type_of(self.sketch, geo)
        return self.geometry().type_of(geo)

    def curve_points(self, geo, n=48):
        """curve_points(self.sketch, geo, n), kept with the snapping lists (rebuilt on every
        change of the sketch): the previews asked for the same curves on every mouse move,
        each time copying the whole sketch (efficiency sweep S13-05). A tool made without
        being started reads the sketch."""
        if not hasattr(self, "_geometry"):
            return curve_points(self.sketch, geo, n)
        return self.geometry().curve_points(geo, n)

    def start_point(self):
        """The point a direction step starts from (the last click), or None."""
        if self.step in self.direction_steps and self.snaps:
            return self.snaps[-1].point
        return None

    def snap_for(self, view, event):
        ctrl = bool(event.modifiers() & QtCore.Qt.ControlModifier)
        self._ratio = view.ratio
        return self.snap(view.raw, view.px, ctrl, self.start_point())

    def snap(self, raw, px, ctrl=False, start=None):
        """Where a point at `raw` goes (Snap)."""
        from . import sketch_infer

        held_snap = held_grid = held_result = held_curve = None
        reach = snap_pixels(getattr(self, "_ratio", 1.0)) * px
        moving = icore.moving_on(raw, getattr(self, "_last_raw", None), reach)
        self._last_raw = raw
        if pointer.in_event() and not moving:  # (the VR laser at rest: sketch_infer's hold)
            held_snap, held_grid = getattr(self, "_held_snap", None), getattr(self, "_held_grid", None)
            held_result, held_curve = getattr(self, "_held_result", None), getattr(self, "_held_curve", None)
        self._held_snap = self._held_grid = self._held_result = self._held_curve = None
        if ctrl and sketch_infer.setting("CtrlFree"):
            return Snap(raw, raw, free=True)
        geo = self.geometry()
        pick = pick_pixels() * px
        hit = self._held_snap = self.snap_point(raw, px, held=held_snap)
        if hit is not None:
            if hit.kind in icore.VERTEX_KINDS:
                self._acquire(hit.key)
                return Snap(hit.point, raw, key=hit.key, target=hit)
            if hit.kind == icore.MIDDLE and geo.type_of(hit.geo) == LINE_TYPE:
                return Snap(hit.point, raw, mid_of=hit.geo, target=hit)
            return Snap(hit.point, raw, curve=hit.geo, curve2=hit.other, target=hit)
        opt = icore.Options(
            guide_px=sketch_infer.setting("GuidePixels"),
            pick_px=pick_pixels(),
            hv_deg=sketch_infer.setting("HVDegrees"),
            perp_deg=sketch_infer.setting("PerpendicularDegrees"),
            diag_deg=sketch_infer.setting("DiagonalDegrees"),
            parallel=False,
            grid=sketch_infer._grid_size(self.session),
            grid_reach=sketch_infer.grid_reach(px),
            held=held_result,
            held_grid=held_grid,
        )
        opt.held_margin = icore.grid_hold_margin(opt.grid, opt.grid_reach, reach)
        enabled = sketch_infer.setting("Enabled")
        on_curve, aimed = geo.curve_at(raw, pick), raw
        if on_curve is None and held_curve is not None:
            # just out of reach of the curve it was on: still on it (a trembling hand)
            wide = geo.curve_at(raw, pick * icore.RELEASE, only=held_curve)
            if wide is not None:
                on_curve, raw = wide, project_on(self.sketch, held_curve, raw)
        if on_curve is not None:
            self._held_curve = on_curve[0]
            if start is not None and enabled:
                result = icore._ends_on_line(raw, start, geo.lines, pick, px, opt)
                curve = on_curve[0]
                met = None
                if icore.dist(raw, start) >= opt.min_len_px * px:
                    # the direction it snaps to in free space, kept up to the curve
                    hits = [c for _g, c in geo.hits]
                    met = icore.direction_meets_curve(raw, start, geo.lines, (), hits, px, opt)
                if met is not None and (
                    result is None or icore.dist(met.point, raw) < icore.dist(result.point, raw)
                ):
                    result, curve = met, geo.hits[met.on_curve][0]
                if result is not None:
                    result.start = start
                    self._held_result = result
                    return Snap(result.point, aimed, curve=curve, result=result)
            point = project_on(self.sketch, on_curve[0], raw)
            point = self._grid_along(on_curve[0], point, opt)
            return Snap(point, aimed, curve=on_curve[0])
        if enabled:
            keys = [k for k in self.acquired if k in geo.keyed]
            anchors = [s.point for s in self.snaps]
            acquired = [(k, geo.keyed[k]) for k in keys]
            result = icore.infer(raw, start, acquired, geo.lines, [], [], px, opt, (), anchors)
            if result is not None:
                self._held_result, self._held_grid = result, result.beside_grid
                return Snap(result.point, raw, result=result)
        grid, reach = opt.grid, opt.grid_reach
        if grid and reach == icore.FULL:
            beside = icore.curve_before_grid(raw, geo.hits, grid, pick, start)
            if beside is not None:
                return Snap(beside[1], raw, curve=beside[0])
        point = (icore.grid_snap(raw[0], grid, reach), icore.grid_snap(raw[1], grid, reach))
        held = icore.grid_held(raw, held_grid, grid, reach, opt.held_margin)
        if held is not None:
            point = held.point
        self._held_grid = [(axis, point[axis]) for axis in (0, 1) if point[axis] != raw[axis]] or None
        return Snap(point, raw)

    def _grid_along(self, geo, point, opt):
        """A point on an axis or a level / upright line, at the grid line that crosses it
        there (within the grid's reach), as FreeCAD's own tools put it: a circle from -20 to
        20 on the X axis was 40.09 across. Any other curve: the point as it is."""
        grid, reach = opt.grid, opt.grid_reach
        if not grid:
            return point
        for g, curve in self.geometry().hits:
            if g != geo or curve[0] != "line":
                continue
            a, b = curve[1], curve[2]
            for axis in (0, 1):
                other = 1 - axis
                if abs(a[other] - b[other]) > 1e-9:
                    continue
                at = icore.held_line(point[axis], axis, opt.held_grid, grid, reach, opt.held_margin)
                at = icore.grid_snap(point[axis], grid, reach) if at is None else at
                if geo not in (-1, -2) and not min(a[axis], b[axis]) <= at <= max(a[axis], b[axis]):
                    return point
                self._held_grid = [(axis, at)]
                return (at, point[1]) if axis == 0 else (point[0], at)
        return point

    def snap_point(self, raw, px, held=None):
        """The end, middle, centre, quadrant or crossing (sketch or projected curves) the
        pointer is on, within the snap radius (sketch_infer_core.SnapPoint), or None. held:
        the one it sat on at the event before, which holds against a small wobble
        (sketch_infer_core.sticky_snap)."""
        geo = self.geometry()
        tol = snap_pixels(getattr(self, "_ratio", 1.0)) * px
        wide = tol * icore.RELEASE if held is not None else tol
        points = geo.snaps + icore.crossings(raw, geo.items, wide)
        found = icore.nearest_snap(raw, points, tol)
        return icore.sticky_snap(raw, held, found, points, tol) if held is not None else found

    def _acquire(self, key):
        """Hovering a point acquires it for guides (Fusion keeps the last 3)."""
        from . import sketch_infer

        keep = max(0, int(sketch_infer.setting("MaxHovered")))
        self.acquired = icore.remember(self.acquired, key, keep + len(self.snaps))

    # -- keys ------------------------------------------------------------------------------
    def key(self, obj, event):
        """A key on the 3D view while the tool runs; True when it was the tool's."""
        if not self.active:
            return False
        try:
            if isinstance(obj, QtWidgets.QAbstractSpinBox):
                return False  # FreeCAD's own value fields are its tools'
            if self._taken_over():
                self.stop()
                return False
            kind = event.type()
            if kind == QtCore.QEvent.ShortcutOverride:
                if self._wants_key(event):
                    event.accept()
                    return True
                return False
            if kind != QtCore.QEvent.KeyPress:
                return False
            if event.key() == QtCore.Qt.Key_Escape and self.boxes.close_names():
                return True  # (Esc closed only the list of parameter names)
            if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                if event.isAutoRepeat():
                    return True
                if self.boxes.fill_name():
                    return True  # (Enter filled the lit parameter name in)
                self.boxes.close_names()
                return self.enter()
            if self.extra_key(event):
                return True
            return self.boxes.key(event)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
            return False

    def _wants_key(self, event):
        key = event.key()
        if key == QtCore.Qt.Key_Escape:
            return bool(self.boxes._names)  # (Esc closes the list of parameter names first)
        if key in (QtCore.Qt.Key_Tab, QtCore.Qt.Key_Backtab, QtCore.Qt.Key_Backspace):
            return bool(self.boxes.fields)
        if key in CARET_KEYS:
            return bool(self.boxes.fields)
        if key in UP_DOWN or key == QtCore.Qt.Key_Delete:
            return self.boxes.typing is not None
        text = event.text()
        mods = event.modifiers() & ~(QtCore.Qt.KeypadModifier | QtCore.Qt.ShiftModifier)
        if mods == QtCore.Qt.ControlModifier and key == QtCore.Qt.Key_V:
            return bool(self.boxes.pasted())
        if mods != QtCore.Qt.NoModifier or not text:
            return False
        if typed_number.begins_value(text, ".,-+*/()="):
            return bool(self.boxes.fields)
        if (text.isalpha() or text in UNIT_SIGNS + " ") and self.boxes.typing:
            return True  # a unit after a typed value ("12 mm"), a name after "="
        if self.wants_letter(text):
            return True
        return self.boxes.starts_name(text)  # the first letter of a parameter's name

    def wants_letter(self, text):
        return False

    def extra_key(self, event):
        """Keys of the tool itself (the polygon's U / J)."""
        return False

    def enter(self):
        """Enter: take the typed values and place the point at the pointer (Fusion);
        with nothing typed in this step it completes the tool (returns False: the
        sketch's Enter handling ends it)."""
        if not self.boxes.busy():
            return self.enter_without_values()
        if not self.boxes.take():
            return True
        snap = self.last
        if snap is None:
            return True
        self._click(snap)
        return True

    def enter_without_values(self):
        return False

    # -- making the shape ---------------------------------------------------------------------
    def make(self):
        """All clicks are in: add the shape (one undo step), then wait for the next one."""
        self._calm()
        construction = False
        try:
            from . import sketch_mode

            construction = sketch_mode.construction_mode()
        except Exception:
            pass
        doc = self.doc
        sketch = self.sketch
        self._applying = True
        doc.openTransaction(self.title)
        try:
            first = len(sketch.Constraints)
            count = len(sketch.Geometry)
            self._arc_middles = []
            ours = self.build(construction) or []
            kept = self._add_checked(ours)
            self.hold_arc_middles()
            try:  # a parameter or formula typed in a value box drives its dimension
                from . import parameters

                if parameters.bind_typed(sketch, first, self.boxes.fields):
                    sketch.recompute()
            except Exception as exc:
                warn("%s: the typed formula was not kept: %s" % (self.title, exc))
            sketch_solved.solve(sketch)
            from . import sketch_twice

            twice = not self.absorbs_twins and sketch_twice.drawn_twice(sketch, count, 1e-6)
        except Exception as exc:
            transactions.close(doc, abort=True)
            self._applying = False
            try:
                sketch.solve()
            except Exception:
                pass
            warn("%s: could not add the shape: %s" % (self.title, exc))
            self._enter_step(0)
            self.preview.clear()
            self._tell()
            self.say(tr("that shape could not be made. Nothing was added: try other points."))
            return
        if twice:
            transactions.close(doc, abort=True)
            self._applying = False
            sketch.solve()
            self._enter_step(0)
            self.preview.clear()
            self._tell()
            self.say(sketch_twice.SAID)
            return
        transactions.close(doc)
        self._applying = False
        log(
            "%s: added (%s)"
            % (
                self.title,
                ", ".join(c.Type for c in sketch.Constraints[first:]) or "no constraints",
            )
        )
        if self.absorbs_twins:
            self._merge_twins(list(range(count, len(sketch.Geometry))))
        self.after_make(kept)
        self._geometry = None
        self.preview.clear()
        if self.repeat:
            self._enter_step(0)
            self._tell()
        else:
            self.stop()

    def build(self, construction):
        """Add the geometry (and the constraints that make the shape); return the extra
        constraints (snaps, dimensions) to add if they fit (_add_checked)."""
        return []

    def _merge_twins(self, new):
        """A new line along a line already there gives up the stretch they share (lying
        wholly on it, it goes: that line is the side; sketch_used_up.merge), in a step glued
        to the shape's (one Ctrl+Z takes both back). Taken back, and the shape left as drawn,
        when it would leave the sketch worse."""
        from . import sketch_mode, sketch_used_up

        sketch = self.sketch
        guides_too = self.absorbs_guides
        try:
            if not sketch_used_up.alongside(sketch, new, guides_too):
                return
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
            return
        doc = self.doc
        self._applying = True
        doc.openTransaction(sketch_mode.INFER_STEP)
        try:
            sketch_used_up.merge(sketch, new, guides_too)
            sketch.solve()
        except Exception as exc:
            transactions.close(doc, abort=True)
            self._applying = False
            try:
                sketch.solve()
            except Exception:
                pass
            log("%s: the shape stays as drawn along the line there (%s)" % (self.title, exc))
            return
        transactions.close(doc)
        self._applying = False

    def after_make(self, kept):
        pass

    _arc_middles = ()  # ((geo, pos), arc): points snapped to an arc's middle (make)

    def hold_arc_middles(self):
        """The points snap_constraints put on an arc's middle are held there (Fusion's
        Midpoint on an arc, sketch_arc_middle), inside the shape's undo step. A point the
        shape's own constraints already place elsewhere stays only on the arc."""
        pending, self._arc_middles = list(self._arc_middles or ()), []
        if not pending:
            return
        from . import sketch_arc_middle

        for point, arc in pending:
            sketch_arc_middle.hold(self.sketch, point, arc, move=False)

    def _add_checked(self, constraints):
        """Add constraints; those that turn out redundant or conflicting are dropped (a
        snap that repeats what the shape already says). When some do not fit, the rest
        are tried one by one, strongest first (sketch_explain.add_checked), so a snapped
        corner is never pushed out by a weaker guess. Returns the ones kept."""
        from . import sketch_explain

        return sketch_explain.add_checked(self.sketch, constraints)

    # -- constraints for a placed point -----------------------------------------------------
    def snap_constraints(self, anchor, snap, line=None):
        """The constraints that tie the new point `anchor` (geo, pos) to what its click
        snapped to; `line` is the new line that runs along the snap's direction (level,
        upright, perpendicular)."""
        import Sketcher

        if snap is None or snap.free or anchor is None:
            return []
        geo, pos = anchor
        out = []
        if snap.key is not None:
            out.append(Sketcher.Constraint("Coincident", geo, pos, snap.key[0], snap.key[1]))
        elif snap.mid_of is not None:
            out.append(Sketcher.Constraint("Symmetric", snap.mid_of, 1, snap.mid_of, 2, geo, pos))
        elif snap.curve is not None:
            out.append(Sketcher.Constraint("PointOnObject", geo, pos, snap.curve))
            if snap.curve2 is not None:
                out.append(Sketcher.Constraint("PointOnObject", geo, pos, snap.curve2))
            elif _on_arc_middle(snap, self.type_of(snap.curve)):
                # an arc's middle: held there once the shape is in (make: arc_middles)
                pending = self.__dict__.get("_arc_middles")
                if isinstance(pending, list):
                    pending.append(((geo, pos), snap.curve))
        result = snap.result
        if result is not None:
            from . import sketch_infer

            if sketch_infer.setting("GuideConstraint"):
                for guide in result.guides:
                    name = "Vertical" if guide.axis == icore.SAME_X else "Horizontal"
                    out.append(Sketcher.Constraint(name, geo, pos, guide.key[0], guide.key[1]))
            if line is not None:
                if result.kind == icore.HORIZONTAL:
                    out.append(Sketcher.Constraint("Horizontal", line))
                elif result.kind == icore.VERTICAL:
                    out.append(Sketcher.Constraint("Vertical", line))
                elif result.kind == icore.PERPENDICULAR and result.other is not None:
                    out.append(Sketcher.Constraint("Perpendicular", line, result.other))
                elif result.kind == icore.DIAGONAL and sketch_infer.setting("DiagonalConstraint"):
                    try:
                        geo = self.sketch.Geometry[line]
                        out.append(sketch_infer.diagonal_constraint(geo, line))
                    except Exception:
                        pass
        return out

    # -- shared preview hints ----------------------------------------------------------------
    snap_dot = True  # a dot where the point being placed snaps (tools that pick curves: off)

    def snapped_to(self, snap):
        """The sketch point the snap sits on something at (a point, a middle, a curve, a
        crossing...), or None. In a step that picks curves, only a point counts (a corner
        to fillet or chamfer)."""
        if not isinstance(snap, Snap) or snap.free:
            return None  # (a 3D Sketch tool's own snap: no flat dot)
        if self.step in self.pick_steps:
            return snap.point if snap.key is not None else None
        result = snap.result
        on = (
            snap.key is not None
            or snap.mid_of is not None
            or snap.curve is not None
            or snap.target is not None
            or (result is not None and (result.on_line or result.on_curve is not None))
        )
        return snap.point if on else None

    def show_dot(self, snap):
        """After each move: the snap dot (Luca, 2026-11-02: snapping had no real feedback)."""
        try:
            point = self.snapped_to(snap) if self.snap_dot else None
            self.preview.show_dot(point, self._px() if point is not None else None)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def hint_marks(self, snap):
        """(guides, marks, points) the snap shows: dashed guides, the level / upright
        mark, a dot where the point lands on something."""
        guides, marks, points = [], [], []
        if snap is None:
            return guides, marks, points
        px = 0.25
        try:
            px = self._px()
        except Exception:
            pass
        result = snap.result
        if result is not None:
            guides = [(g.anchor, result.point) for g in result.guides]
            if result.start is not None:
                if result.kind == icore.HORIZONTAL:
                    marks += icore.level_mark(result.start, result.point, 6 * px)
                elif result.kind == icore.VERTICAL:
                    marks += icore.upright_mark(result.start, result.point, 6 * px)
                elif result.kind == icore.PERPENDICULAR and result.corner and result.along:
                    d = result.direction
                    u = d if not result.on_line else (-d[0], -d[1])
                    marks.append(icore.right_angle_mark(result.corner, u, result.along, 10 * px))
                elif result.kind == icore.DIAGONAL:
                    marks += icore.diagonal_mark(result.start, result.point, 6 * px)
        if snap.target is not None:
            # what the point sits on, as in FreeCAD's tools (sketch_infer.Overlay)
            marks += icore.snap_mark(snap.target, 6 * px)
        elif snap.key is not None or snap.mid_of is not None or snap.curve is not None:
            points.append(snap.point)
        return guides, marks, points

    def _px(self):
        """mm per screen pixel near the sketch (for mark sizes)."""
        view = self.session.view
        gl = self.session.gl
        a = view.getPointOnViewport(self.sketch.getGlobalPlacement().multVec(App.Vector(0, 0, 0)))
        b = view.getPointOnViewport(self.sketch.getGlobalPlacement().multVec(App.Vector(10, 0, 0)))
        ratio = gl.devicePixelRatioF() or 1.0
        d = math.hypot(a[0] - b[0], a[1] - b[1]) / ratio
        return 10.0 / d if d > 1e-9 else 0.25

    # -- for tests and diagnostics ------------------------------------------------------------
    def state(self):
        return {
            "title": self.title,
            "step": self.step,
            "snaps": list(self.snaps),
            "picks": list(self.picks),
            "last": self.last,
            "fields": {f.name: (f.value, f.typed) for f in self.boxes.fields},
            "typing": self.boxes.typing,
            "caret": self.boxes.caret,
            "preview": self.preview.drawn(),
        }


def current_tool():
    """The Fission 180 tool running in the open sketch, or None."""
    try:
        from . import sketch_mode

        session = sketch_mode.current()
        tool = getattr(session, "tool", None) if session is not None else None
        return tool if tool is not None and tool.active else None
    except Exception:
        return None


def run(tool_class, *args):
    """Start a Fission 180 tool in the open sketch (the command's job): FreeCAD's running
    tool and Fission 180's line chain stop first."""
    from . import commands, sketch_mode

    sketch = sketch_mode.editing_sketch()
    if sketch is None:
        commands.tell(
            tr(
                "{tool} works inside a sketch: click Create Sketch (or edit a sketch) first.",
                tool=tool_class.title,
            )
        )
        return None
    session = sketch_mode.current()
    if session is None or session.sketch is not sketch:
        commands.tell(tr("{tool}: the sketch is not ready yet, try again.", tool=tool_class.title))
        return None
    old = getattr(session, "tool", None)
    if old is not None:
        old.stop()
    session.line.stop()
    if session.infer is not None:
        session.infer.reset()
    try:
        from . import sketch_pick_ui, sketch_tools_ui

        sketch_tools_ui.stop_waiting()
        sketch_pick_ui.stop_waiting()
    except Exception:
        pass
    selection = selected_elements(sketch)
    try:
        # FreeCAD's spline tool goes on after a spline is made (for the next one); its
        # panel tells it still runs even when its pointer is not on the view (Luca,
        # 2026-11-05: after the spline's green check Trim would not start)
        if session.tool_running() or session._spline_panel_shown():
            spline = session.spline_drawn()
            Gui.runCommand("Sketcher_StopOperation")
            if spline:
                session._drop_spline()  # a half-drawn spline goes, as with Esc
    except Exception as exc:
        warn("%s: %s" % (tool_class.title, exc))
    before = []
    if not args:
        # D, a constraint or Fillet in a sketch with 3D curves, 3D Sketch on: the tool that
        # picks in space (sketch3d_tools)
        try:
            from . import sketch3d_tools

            in_space = sketch3d_tools.instead(session, tool_class, selection)
            if in_space is not None:
                before = sketch3d_tools.picked_before(session)
                tool_class = in_space
        except Exception as exc:
            warn("%s: %s" % (tool_class.title, exc))
    tool = tool_class(session, *args)
    tool.preselected = selection
    tool.start()
    try:
        if before:
            tool.start_with(before)
        tool.use_selection(selection)
    except Exception as exc:
        warn("%s: %s" % (tool_class.title, exc))
    return tool


def selected_elements(sketch):
    """What is selected in the open sketch: [(geo, pos)] (pos 0 for a whole curve;
    the axes -1 / -2, the origin (-1, 1), projected curves from -3)."""
    out = []
    try:
        for sel in Gui.Selection.getSelectionEx():
            if sel.Object is not sketch:
                continue
            for name in sel.SubElementNames:
                item = element(sketch, name.rsplit(".", 1)[-1])
                if item is not None and item not in out:
                    out.append(item)
    except Exception:
        pass
    return out


def element(sketch, short):
    """A sketch sub-element name ("Edge3", "Vertex5", "RootPoint", "H_Axis",
    "ExternalEdge2") as (geo, pos), or None."""
    try:
        if short.startswith("Edge"):
            return (int(short[4:]) - 1, 0)
        if short.startswith("ExternalEdge"):
            return (-int(short[12:]) - 2, 0)
        if short.startswith("Vertex"):
            geo, pos = sketch.getGeoVertexIndex(int(short[6:]) - 1)
            return (geo, int(pos))
        if short == "RootPoint":
            return (-1, 1)
        if short == "H_Axis":
            return (-1, 0)
        if short == "V_Axis":
            return (-2, 0)
    except Exception:
        return None
    return None
