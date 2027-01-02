# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's tangent handles in the open sketch (the model: sketch_spline_handle.py; the
design: docs/fission180/parity/sketch.md, "Spline tangent handles").

- A fit point spline selected: a handle shows at each of its fit points (a line along the
  curve's tangent with a dot at each end, over the part). The handles already made are the
  sketch's own construction lines; they get the dots too.
- A press on a dot and a drag: the handle is made if it was not (the knot raised, the line
  joined to the poles), and its end follows the pointer; the curve turns and stretches with
  it, the fit points stay where they are (held while dragging, as in Fusion). One undo step
  "Tangent Handle".
- Right-click a fit point (or with it selected) > Tangent Handle: the handle is made, to be
  dimensioned or constrained like any sketch line.

Never lets an exception out (warn() and carry on).
"""

import math

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, handle_look, log, pointer, sketch_at_hand, ui_icon_path, warn
from . import sketch_solved, transactions
from . import sketch_spline_handle as model
from .compat import QtCore
from .i18n import tr

DOT_PICK_PX = 9  # a press this near a handle's dot takes it
HANDLE_PX = 45  # an inactive handle reaches this far on each side of its fit point (pixels)
SAME_SPOT = 1e-5  # mm: sketch points this close lie on one spot
HANDLE_RGB = (0.20, 0.55, 0.95)
_AT_HAND = {"sketch": None, "found": None}  # "sketch": its sketch_at_hand.mark


# -- what the menu means --------------------------------------------------------------------
def _session():
    try:
        from . import sketch_mode

        return sketch_mode.current()
    except Exception:
        return None


def _view(session):
    from .sketch3d_ui import View3D

    return View3D(session)


def _plane_point(session, pos):
    """The sketch point (x, y) under widget pixel `pos`."""
    origin, d = _view(session).ray(pos)
    if abs(d[2]) < 1e-12:
        return None
    t = -origin[2] / d[2]
    return (origin[0] + d[0] * t, origin[1] + d[1] * t)


def _fit_points_all(sketch):
    """[(spline, point geo, (x, y))] of every fit point spline's fit points."""
    out = []
    for i, g in enumerate(sketch.Geometry):
        if g.TypeId == model.BSPLINE:
            for geo, p in model.fit_points(sketch, i):
                out.append((i, geo, p))
    return out


def _selected_point(sketch):
    """(spline, (x, y)) of the fit point selected, or None. At a spline's end several sketch
    points lie on one spot (the fit point, the curve's own end, its first pole, the end of a
    curve joined there) and a click selects any of them: each means the fit point there."""
    for sel in Gui.Selection.getSelectionEx():
        if sel.Object is not sketch:
            continue
        for name in sel.SubElementNames:
            short = name.rsplit(".", 1)[-1]
            if short.startswith("Vertex"):
                try:
                    geo, pos = sketch.getGeoVertexIndex(int(short[6:]) - 1)
                    at = sketch.getPoint(geo, pos)
                except Exception:
                    continue
                there = [
                    (spline, p)
                    for spline, _geo, p in _fit_points_all(sketch)
                    if math.hypot(p[0] - at.x, p[1] - at.y) < SAME_SPOT
                ]
                own = (geo, model.spline_of_point(sketch, geo))
                there.sort(key=lambda found: found[0] not in own)  # (two splines joined there)
                if there:
                    return there[0]
    return None


def remember_at_hand(session, global_pos=None):
    """The right-click menu opens: the fit point selected, or under the pointer, is the one
    Tangent Handle means. Returns (spline, (x, y)) or None."""
    found = None
    try:
        sketch = session.sketch
        found = _selected_point(sketch)
        if found is None and global_pos is not None and session.gl is not None:
            pos = session.gl.mapFromGlobal(global_pos)
            v = _view(session)
            best = None
            for spline, _geo, p in _fit_points_all(sketch):
                s = v.screen((p[0], p[1], 0.0))
                d = math.hypot(s[0] - pos.x(), s[1] - pos.y())
                if d <= DOT_PICK_PX and (best is None or d < best[0]):
                    best = (d, spline, p)
            if best is not None:
                found = (best[1], best[2])
        _AT_HAND.update(sketch=sketch_at_hand.mark(sketch) if found else None, found=found)
    except Exception as exc:
        warn("Tangent Handle: %s" % exc)
    return found


def at_hand(sketch):
    if not sketch_at_hand.holds(_AT_HAND["sketch"], sketch):
        return None
    return _AT_HAND["found"]


def marking_entries(center=None):
    """Tangent Handle while a fit point is selected or under the pointer."""
    try:
        session = _session()
        if session is None or session.tool_running():
            return []
        if remember_at_hand(session, center) is None:
            return []
        from .ribbon_config import item

        return [item(tr("Tangent Handle"), "Fission180_SketchTangentHandle", "sk_spline")]
    except Exception as exc:
        warn("Tangent Handle: %s" % exc)
        return []


def make_handle(sketch, spline, point, title=tr("Tangent Handle")):
    """The handle at a fit point, in one undo step. Returns its line geo or None (said)."""
    doc = sketch.Document
    doc.openTransaction(title)
    try:
        line, spline = model.activate(sketch, spline, point)
        sketch.solve()
    except Exception as exc:
        transactions.close(doc, abort=True)
        commands.tell(tr("Tangent Handle: {error}.", error=str(exc)))
        return None
    transactions.close(doc)
    return line


class SketchTangentHandle:
    """Right-click a fit point of a fit point spline > Tangent Handle."""

    title = tr("Tangent Handle")

    def GetResources(self):
        return {
            "MenuText": self.title,
            "ToolTip": tr("Give a fit point of a spline a tangent handle: drag its ends to turn "
            "and stretch the curve there, or dimension and constrain it like a line"),
            "Pixmap": ui_icon_path("sk_spline"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            from . import sketch_mode

            sketch = sketch_mode.editing_sketch()
            if sketch is None:
                commands.tell(tr("Tangent Handle works inside a sketch: open the sketch first."))
                return
            found = at_hand(sketch) or _selected_point(sketch)
            _AT_HAND.update(sketch=None, found=None)
            if found is None:
                commands.tell(tr("Tangent Handle: right-click a fit point of a spline."))
                return
            if make_handle(sketch, found[0], found[1]) is not None:
                refresh_soon()
        except Exception as exc:
            warn("%s failed: %s" % (self.title, exc))


COMMANDS = {"Fission180_SketchTangentHandle": SketchTangentHandle}


# -- the handles shown and dragged -----------------------------------------------------------
class Handles(QtCore.QObject):
    """The handles of the selected splines in one open sketch, and their drag."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.root = None
        self.shown = []  # [(spline, (x, y) fit point, (a, b) ends, line geo or None)]
        self.drag = None
        self._watching = []
        for widget in (session.gl,):
            if widget is not None:
                widget.installEventFilter(self)
                self._watching.append(widget)

    # what to show
    def selected_splines(self):
        sketch = self.session.sketch
        out, curves = [], None  # (read once: every read of Geometry copies all the curves)
        for sel in Gui.Selection.getSelectionEx():
            if sel.Object is not sketch:
                continue
            for name in sel.SubElementNames:
                short = name.rsplit(".", 1)[-1]
                if short.startswith("Edge"):
                    try:
                        i = int(short[4:]) - 1
                    except ValueError:
                        continue
                    if curves is None:
                        curves = sketch.Geometry
                    if 0 <= i < len(curves) and curves[i].TypeId == model.BSPLINE:
                        out.append(i)
        return out

    def compute(self, splines):
        sketch = self.session.sketch
        v = _view(self.session)
        out = []
        for spline in splines:
            for _geo, p in model.fit_points(sketch, spline):
                line = model.handle_of(sketch, spline, p)
                if line is not None:
                    g = sketch.Geometry[line]
                    ends = ((g.StartPoint.x, g.StartPoint.y), (g.EndPoint.x, g.EndPoint.y))
                else:
                    deg = model.tangent_degrees(sketch, spline, p)
                    mm = HANDLE_PX * v.mm_per_px((p[0], p[1], 0.0))
                    dx, dy = math.cos(math.radians(deg)) * mm, math.sin(math.radians(deg)) * mm
                    ends = ((p[0] - dx, p[1] - dy), (p[0] + dx, p[1] + dy))
                out.append((spline, p, ends, line))
        return out

    def refresh(self):
        try:
            if self.drag is not None:
                return
            splines = self.selected_splines()
            self.shown = self.compute(splines) if splines else []
            self.draw()
        except Exception as exc:
            warn("tangent handles: %s" % exc)

    def draw(self):
        from pivy import coin

        self.undraw()
        if not self.shown:
            return
        root = handle_look.top_root(coin)
        root.setName("Fission180TangentHandles")
        place = self.session.sketch.getGlobalPlacement()
        t = coin.SoTransform()
        t.translation.setValue(*place.Base)
        t.rotation.setValue(*place.Rotation.Q)
        root.addChild(t)
        colour = coin.SoBaseColor()
        colour.rgb.setValue(*HANDLE_RGB)
        root.addChild(colour)
        style = coin.SoDrawStyle()
        style.lineWidth = 1.5
        style.pointSize = 7.0
        root.addChild(style)
        pts = []
        for _s, _p, (a, b), _l in self.shown:
            pts += [(a[0], a[1], 0.0), (b[0], b[1], 0.0)]
        coords = coin.SoCoordinate3()
        coords.point.setValues(0, len(pts), pts)
        root.addChild(coords)
        lines = coin.SoLineSet()
        lines.numVertices.setValues(0, len(self.shown), [2] * len(self.shown))
        root.addChild(lines)
        root.addChild(coin.SoPointSet())
        self.session.view.getSceneGraph().addChild(root)
        self.root = root

    def undraw(self):
        root, self.root = self.root, None
        if root is not None:
            try:
                self.session.view.getSceneGraph().removeChild(root)
            except Exception:
                pass

    def dot_at(self, pos):
        """(index into shown, 1 | 2) of the handle dot under widget pixel pos, or None."""
        v = _view(self.session)
        best = None
        for k, (_s, _p, ends, _l) in enumerate(self.shown):
            for end, e in ((1, ends[0]), (2, ends[1])):
                s = v.screen((e[0], e[1], 0.0))
                d = math.hypot(s[0] - pos.x(), s[1] - pos.y())
                if d <= DOT_PICK_PX and (best is None or d < best[0]):
                    best = (d, k, end)
        return (best[1], best[2]) if best else None

    # the drag
    def _idle(self):
        try:
            tool = getattr(self.session, "tool", None)
            if tool is not None and getattr(tool, "active", False):
                return False
            return not self.session.tool_running() and self.session.editor is None
        except Exception:
            return False

    def eventFilter(self, obj, event):
        try:
            if self.session.closed:
                self.undraw()
                return False
            if not self.shown and self.drag is None:
                return False
            kind = event.type()
            if kind == QtCore.QEvent.MouseButtonPress and event.button() == QtCore.Qt.LeftButton:
                if not self._idle():
                    return False
                hit = self.dot_at(event.position())
                if hit is None:
                    return False
                self.start(hit)
                return True
            if self.drag is not None:
                if kind == QtCore.QEvent.MouseMove:
                    if not event.buttons() & QtCore.Qt.LeftButton:
                        if pointer.buttons() & QtCore.Qt.LeftButton:
                            return True  # (a move Qt made up: the button is still down)
                        self.finish()  # the release went elsewhere (a dialog took the mouse)
                        return False
                    self.follow(event.position())
                    return True
                if (
                    kind == QtCore.QEvent.MouseButtonRelease
                    and event.button() == QtCore.Qt.LeftButton
                ):
                    self.finish()
                    return True
        except Exception as exc:
            warn("tangent handle drag: %s" % exc)
            self.abort()
        return False

    def start(self, hit):
        import Sketcher

        k, end = hit
        spline, point, _ends, line = self.shown[k]
        sketch = self.session.sketch
        doc = sketch.Document
        doc.openTransaction(tr("Tangent Handle"))
        try:
            if line is None:
                line, spline = model.activate(sketch, spline, point)
            # Fusion: the fit points stay where they are while a handle is dragged
            first = len(sketch.Constraints)
            sketch.addConstraint([Sketcher.Constraint("Block", geo) for geo, _p in model.fit_points(sketch, spline)])
            held = list(range(first, len(sketch.Constraints)))
            sketch.solve()
        except Exception:
            transactions.close(doc, abort=True)  # (no drag yet: abort() would not see it)
            raise
        self.drag = {"line": line, "end": end, "held": held, "spline": spline, "moved": False}
        log("tangent handle %d: drag" % line)

    def follow(self, pos):
        p = _plane_point(self.session, pos)
        if p is None:
            return
        sketch = self.session.sketch
        sketch.moveGeometry(self.drag["line"], self.drag["end"], App.Vector(p[0], p[1], 0))
        self.drag["moved"] = True
        self.shown = self.compute([self.drag["spline"]])
        self.draw()

    def finish(self):
        drag, self.drag = self.drag, None
        sketch = self.session.sketch
        doc = sketch.Document
        try:
            sketch_solved.take_out(sketch, drag["held"])
            sketch.solve()
        except Exception as exc:
            warn("tangent handle drag: %s" % exc)
        transactions.close(doc)
        log("tangent handle %d: dragged" % drag["line"])
        self.refresh()

    def abort(self):
        drag, self.drag = self.drag, None
        if drag is not None:
            try:
                transactions.close(self.session.sketch.Document, abort=True)
            except Exception:
                pass

    def remove(self):
        if self.drag is not None:  # the sketch closed in the middle of a drag
            self.abort()
        self.undraw()
        for widget in self._watching:
            try:
                widget.removeEventFilter(self)
            except Exception:
                pass
        self._watching = []


def handles(session, create=True):
    found = getattr(session, "_tangent_handles", None)
    if found is None and create and session is not None:
        found = Handles(session)
        session._tangent_handles = found
    return found


_waiting = [False]


def refresh_soon():
    """Once for all the curves a box takes in one go (400 lines of a DXF: three seconds)."""
    if not _waiting[0]:
        _waiting[0] = True
        QtCore.QTimer.singleShot(0, _refresh)


def _refresh():
    _waiting[0] = False
    try:
        session = _session()
        if session is None or session.closed:
            return
        h = handles(session, create=True)
        if h is not None:
            h.refresh()
    except Exception as exc:
        warn("tangent handles: %s" % exc)


class _SelectionWatch:
    """The selection changed: the handles of the selected splines show (from a timer)."""

    def addSelection(self, *_args):
        refresh_soon()

    def removeSelection(self, *_args):
        refresh_soon()

    def setSelection(self, *_args):
        refresh_soon()

    def clearSelection(self, *_args):
        refresh_soon()


_WATCH = {"observer": None}


def enable():
    if _WATCH["observer"] is not None:
        return
    try:
        observer = _SelectionWatch()
        Gui.Selection.addObserver(observer)
        _WATCH["observer"] = observer
    except Exception as exc:
        warn("tangent handles: cannot follow the selection: %s" % exc)


enable()
