# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's sketch inference on top of FreeCAD's own drawing tools, in Python.

What it does while a sketch tool draws:

- Ctrl held: no snapping and no automatic constraints at all (Fusion's meaning; in
  FreeCAD Ctrl turns on 5-degree angle steps). For each mouse event FreeCAD handles
  while Ctrl is down, Fission 180 switches FreeCAD's snapping ("Snap") and the sketch's
  "Autoconstraints" off and puts them back right after. A click with Ctrl that
  finishes a shape turns the automatic constraints back on as soon as FreeCAD has
  added the shape, so the constraints of points placed earlier (the start of the
  line, where it joins the previous one) are kept; only the Ctrl point stays free.
- Alignment guides, in every drawing tool (line, rectangles, circles, arcs, polygons,
  slot): the last 3 points the pointer hovered, and the points of the shapes drawn
  since the tool started, are remembered. When the point being placed lines up with
  one of them (straight above/below or level, within a few pixels) a dashed guide is
  drawn from that point to the pointer and the point snaps onto it. After the click
  the alignment becomes a constraint (Vertical/Horizontal between the two points;
  Fusion's behaviour on click is unconfirmed, parameter GuideConstraint). A point
  that is not a vertex of the shape (a circle's rim point) is only snapped.
- Line and slot, perpendicular: a line (a slot's centre line) starting from, or
  ending on, another line at about 90 degrees snaps to exactly 90 degrees, a small
  right-angle mark shows at the corner, and a Perpendicular constraint is added after
  the click.
- Line and slot, level/upright: within 4 degrees (FreeCAD alone: 2) the line snaps
  level or upright with a small level / upright mark beside it while drawing; the
  Horizontal/Vertical constraint is added after the click (FreeCAD adds it itself
  within its own 2 degrees).
- Line, parallel to a hovered line: off by default (Fusion unconfirmed), parameter
  Parallel.
- Line, tangent arc (Fusion's Line tool): press on the start of the line being drawn
  (the end of the last one) and drag: an arc tangent to the last curve follows the
  pointer; release places its end, and the chain goes on from there. A plain click
  without a drag still places a straight line's end. The arc, its tangency and the
  constraints of its end are one undo step ("Tangent arc").
- With the VR laser a snap holds (2026-12-21, Luca on the Quest: "any slight movement of the
  pointer makes it twitch around"): once the point is on an end, middle, centre, quadrant or
  crossing, or a free point is on a grid line, it stays there until the laser is clearly away
  (1.8 times the reach: sketch_infer_core.sticky_snap, grid_held), so a shaking hand does not
  make it flip on and off. A click starts the next point afresh; a laser swept across a snap
  does not stick to it (sketch_infer_core.moving_on). Not for the mouse (it does not shake,
  and a click 7 pixels beside a line's middle must land there: book_sketch_c_grid B2).

How: FreeCAD decides the snapped point in C++ from the mouse position. The sketch's
view filter (sketch_mode._ViewFilter) gives every mouse event to Inference.mouse()
first. When the point should go somewhere else, the event is swallowed and a copy is
sent to the 3D view with the position moved to the screen pixel nearest to the wanted
point, so FreeCAD's own tool draws the preview and places the point there (its grid
snap is off for that one event; the free coordinate is grid-snapped here instead). A
pixel is coarse (about 0.1-0.3 mm), so after the click the new point is moved exactly
onto the guide and the constraint is added, in one undo step glued to FreeCAD's
("Inferred Constraints"). Which tool draws comes from the last command Fission 180 ran
(recent.py); what it has placed so far is read from FreeCAD's preview (the edit curve)
and counted from the clicks.

Never lets an exception out of an event handler or timer (warn() and carry on).
"""

import contextlib
import math

import FreeCAD as App
import FreeCADGui as Gui

from . import log, warn
from . import transactions
from . import pointer
from . import sketch_explain as explain
from . import sketch_infer_core as core
from . import sketch_solved
from .compat import QtCore, QtGui, QtWidgets
from .i18n import tr

PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180/SketchInference"  # no-tr
SNAP = "User parameter:BaseApp/Preferences/Mod/Sketcher/Snap"  # no-tr
SKETCHER_GENERAL = "User parameter:BaseApp/Preferences/Mod/Sketcher/General"  # no-tr
VIEW = "User parameter:BaseApp/Preferences/View"  # no-tr
INFER_STEP = tr("Inferred Constraints")  # the same as sketch_mode.INFER_STEP (glued in undo)
ARC_STEP = tr("Tangent arc")  # the arc, its tangency and its end's constraints: one step
GUIDE_COLOR = "#7ee0ff"  # Fission 180's own: a light cyan, apart from the blue curves
LINE_COMMANDS = ("Fission180_SketchLine", "Sketcher_CreateLine")

# name: (kind, default), stored under PARAMS (FreeCAD's parameter editor; no dialog yet).
DEFAULTS = {
    "Enabled": ("Bool", True),  # guides, perpendicular, wider level/upright snap
    "CtrlFree": ("Bool", True),  # Ctrl = no snaps, no automatic constraints
    "GuideConstraint": ("Bool", True),  # a click on a guide adds the alignment constraint
    "GuidePixels": ("Float", 6.0),
    "MaxHovered": ("Int", 3),  # Fusion keeps the last 3 hovered points
    "HVDegrees": ("Float", 4.0),  # FreeCAD alone: 2
    "PerpendicularDegrees": ("Float", 4.0),
    "Parallel": ("Bool", False),  # Fusion: unconfirmed
    "ParallelDegrees": ("Float", 3.0),
    # a line within this angle of 45, 135, 225 or 315 degrees snaps there while it is
    # drawn (beyond Fusion, which infers level and upright only: Luca's wish); 0: off
    "DiagonalDegrees": ("Float", 4.0),
    # ...and what the click leaves behind. Off (wave 7, the book parity report): nothing,
    # as every snap in Fusion that is no constraint of its own. On, the line got a driving
    # 45 degree Angle nobody asked for: the next dimension came out driven "(13 mm)" and a
    # Parallel on that line was refused as redundant
    "DiagonalConstraint": ("Bool", False),
    "TangentArc": ("Bool", True),  # press-and-drag from the line's start makes an arc
    "DragPixels": ("Float", 6.0),  # a press that moves less is a click
    # how close (screen pixels) the pointer must be to an end, middle, centre, quadrant
    # or crossing for the point to land exactly on it (never less than FreeCAD's own
    # pick radius, which counts device pixels on a scaled screen)
    "SnapPixels": ("Float", 8.0),
    # how close (screen pixels) the pointer must be to a grid line for the coordinate to
    # land on it, whatever the spacing (FreeCAD alone: a fifth of the spacing, which on a
    # coarse grid is dozens of pixels); 0: FreeCAD's rule alone
    "GridSnapPixels": ("Float", 8.0),
    # Fusion's Snap (wave 7, sketch-c): with Snap on, every free point lands on the nearest
    # crossing of the grid lines drawn (the minor grid), whatever the distance; what the
    # pointer infers (an end, a middle, a guide) and typed values come first. Off: the
    # screen reach above (sketch-a's rule; the scenarios written before run with it)
    "GridSnapFull": ("Bool", True),
}
SNAP_OFF_MARK = "SnapSwitchedOff"  # set while FreeCAD's Snap is off for a Ctrl event

KINDS = (
    QtCore.QEvent.MouseMove,
    QtCore.QEvent.MouseButtonPress,
    QtCore.QEvent.MouseButtonRelease,
    QtCore.QEvent.MouseButtonDblClick,
)
PRESSES = (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonDblClick)
SWALLOW = "swallow"  # _plan: the event is ours (the tangent-arc drag), FreeCAD never sees it
NOT_A_CLICK = object()  # _release_of_click: the event is no release of a click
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


def setting(name):
    kind, default = DEFAULTS[name]
    try:
        return getattr(App.ParamGet(PARAMS), "Get" + kind)(name, default)
    except Exception:
        return default


def repair_snap():
    """If FreeCAD stopped while Ctrl had snapping switched off (a crash in that very
    moment), snapping would stay off for good: put it back."""
    try:
        group = App.ParamGet(PARAMS)
        if group.GetBool(SNAP_OFF_MARK, False):
            App.ParamGet(SNAP).SetBool("Snap", True)
            group.RemBool(SNAP_OFF_MARK)
            log("sketch: snapping switched back on (left off by an earlier session)")
    except Exception as exc:
        warn("sketch snapping: %s" % exc)


def _rgb(hex_color):
    value = int(hex_color.lstrip("#"), 16)
    return ((value >> 16) / 255.0, ((value >> 8) & 0xFF) / 255.0, (value & 0xFF) / 255.0)


def _xy(vector):
    return (vector.x, vector.y)


def vertex_point(geo, pos):
    """The point `pos` (1 start, 2 end, 3 centre) of a geometry, or None."""
    try:
        if pos == 3:
            return _xy(geo.Center)
        if geo.TypeId == "Part::GeomPoint":
            return (geo.X, geo.Y)
        return _xy(geo.StartPoint if pos == 1 else geo.EndPoint)
    except Exception:
        return None


class Inference:
    _arc_middles = ()  # ((geo, pos), arc): points snapped onto an arc's middle (_transaction)
    """One per sketch session (sketch_mode.SketchSession.infer)."""

    def __init__(self, session):
        self.session = session
        self.busy = False  # our own copy of an event is being handled
        self.acquired = []  # vertex keys (geo, pos), newest last
        self.hovered_lines = []  # geometry indices of hovered lines (parallel)
        self.tool_points = []  # vertex keys of the shapes this tool run drew
        self.tool_on = False
        # a commit came while the tool ran (tool_on), since the last _apply: the new curves
        # are its shape (only those give up a stretch they share with a line: _absorb_twins)
        self.tool_commit = False
        self.kind = None  # the shape the tool draws ("line", "rect"...), core.TOOLS
        self.tool_base = session.sketch.GeometryCount  # curves before this tool run
        self.placed = []  # points of the clicks since the shape began (about, see _plan)
        self.current = {"points": []}  # (Result, px) per click of the shape being drawn
        self.loose = None  # the last click of a tool the guides do not know (sketch_mode.note_click)
        self.pending = []  # records of finished shapes, applied from a timer
        self.seen = session.sketch.GeometryCount
        self.last = None  # last Result (for tests and diagnostics)
        self.last_px = None
        self.last_step = None  # which click `last` was computed for
        # (Result, px, step) of the last pointer MOVE, kept when `last` is dropped because a
        # typed value put the point elsewhere (_check_preview) or the pointer left the view:
        # which way a line went before its length was typed (commit_signal; fix-2)
        self.last_move = None
        self.last_start = None  # the line's first point as last previewed
        self._cache = None
        self._curve_geos = []  # the sketch curve of each curve of the cache (-1 / -2 the axes)
        self.aiming = False  # Fission 180's Line chain clicks a point itself: no snapping
        self._items = []  # the curves as sketch_infer_core descriptions (snap points)
        self._snaps = []  # their snap points (sketch_infer_core.SnapPoint)
        self._flip = False  # Autoconstraints back on at the next commit (Ctrl click)
        self._press = None  # (where, plan) of the last press: its release goes there too
        self._applying = False
        self._queued = False
        # the snap point and the grid lines the point sat on at the event before: with the VR
        # laser they hold against a small wobble (sketch_infer_core.sticky_snap, grid_held;
        # Luca on the Quest); never for the mouse (pointer.in_event)
        self._held_snap = None
        self._held_grid = None
        self._held_result = None  # the guide or direction it was on (sketch_infer_core.Options.held)
        self._held_curve = None  # the curve it was on (_on_held_curve)
        self._hold = False  # this event may keep them (the VR laser, not swept on: _plan)
        self._last_raw = None  # the pointer at the event before (sketch mm)
        self.overlay = Overlay(session)
        self.arc = TangentArc(self)

    # -- bookkeeping -------------------------------------------------------------------
    def invalidate(self):
        """The sketch's geometry changed: rebuild the point/curve lists when needed."""
        self._cache = None

    def reset(self):
        """The tool stopped or started afresh (Esc, another tool, L again): forget
        everything of this command; the next mouse event begins a new tool run (its
        curves count from now)."""
        self.tool_on = False
        self.loose = None
        try:
            self.tool_base = self.session.sketch.GeometryCount
        except Exception:
            pass
        self.acquired = []
        self.hovered_lines = []
        self.tool_points = []
        self.placed = []
        self.current = {"points": []}
        self.last = None
        self.last_step = None
        self.last_move = None
        self.last_start = None
        self._let_go()
        self._last_raw = None
        self.arc.reset()
        self.overlay.clear()

    def _let_go(self):
        """Nothing holds the pointer any more: the next point is caught afresh."""
        self._held_snap = self._held_grid = self._held_result = self._held_curve = None

    def close(self):
        self.reset()
        self.overlay.remove()

    def leave(self):
        """The pointer left the 3D view: no guide or mark stays behind (an arc being
        dragged keeps the button held, so no Leave comes while it runs)."""
        try:
            self._let_go()
            self.overlay.clear()
            self.last = None
        except Exception as exc:
            warn("sketch inference: %s" % exc)

    # -- the mouse ---------------------------------------------------------------------
    def mouse(self, obj, event):
        """Called first for every mouse event of the 3D view while the sketch is open.
        True when the event was replaced by a copy, or taken by the tangent-arc drag
        (the caller then swallows it)."""
        if self.busy or event.type() not in KINDS:
            return False
        try:
            plan = self._release_of_click(event)
            if plan is NOT_A_CLICK:
                plan = self._plan(obj, event)
            if event.type() in PRESSES:
                self._press = (QtCore.QPointF(event.position()), plan)
            elif event.type() == QtCore.QEvent.MouseButtonRelease:
                # the click placed its point (where the press went, held or not): the next
                # point is caught afresh, never held on the one just placed
                self._let_go()
        except Exception as exc:
            warn("sketch inference: %s" % exc)
            self.overlay.clear()
            return False
        if plan is None:
            return False
        if plan == SWALLOW:
            return True
        pos, free, nogrid, result, px = plan
        try:
            self._forward(obj, event, pos, free, nogrid)
        except Exception as exc:
            warn("sketch inference: %s" % exc)
        if self.kind == "spline" and event.type() == QtCore.QEvent.MouseButtonRelease:
            QtCore.QTimer.singleShot(0, self._spline_exact)
        if result is not None and event.type() == QtCore.QEvent.MouseMove:
            try:
                self._check_preview(result, px)
            except Exception as exc:
                warn("sketch inference: %s" % exc)
        return True

    def _release_of_click(self, event):
        """The plan of a click's release: where its press went (NOT_A_CLICK for any other
        event, a drag, or a press the tangent arc took). The press and the release of one
        click are one point: worked out again for the release, a pointer half way between
        two grid crossings went to one at the press and to the other at the release (the
        press had become the shape's first point by then), and FreeCAD's circle tool made a
        circle 0.05 mm across round a plate's middle (sketch_draw with full grid snap on, a
        new user's setting since wave 7: builder regress)."""
        if event.type() != QtCore.QEvent.MouseButtonRelease:
            return NOT_A_CLICK
        press, self._press = self._press, None
        if press is None or press[1] == SWALLOW:
            return NOT_A_CLICK
        at, plan = press
        moved = (event.position() - at).manhattanLength()
        if moved > QtWidgets.QApplication.startDragDistance():
            return NOT_A_CLICK
        return plan

    def _plan(self, obj, event):
        """(position, free, nogrid, result, px) for the copy FreeCAD gets, SWALLOW for an
        event of ours, or None to leave the event alone."""
        session = self.session
        if session.closed or session.gl is None:
            return None
        kind = event.type()
        buttons = event.buttons()
        left = QtCore.Qt.LeftButton
        if kind == QtCore.QEvent.MouseMove:
            if buttons not in (QtCore.Qt.NoButton, left):
                self.overlay.clear()  # panning or orbiting
                return None
        elif event.button() != left:
            return None
        if not self._drawing():
            if self.tool_on:
                self.tool_on = False
                self.reset()
            return None
        recorded = self._tool()
        polylines = self._polylines() if recorded is not None else []
        tool = core.tool_kind(recorded, polylines)
        if tool != self.kind or (tool is not None and not self.tool_on):
            self.reset()
            self.tool_on = tool is not None
            self.kind = tool
            self.seen = self.tool_base = session.sketch.GeometryCount
        ctrl = bool(event.modifiers() & QtCore.Qt.ControlModifier)
        start = self._start_point(polylines)
        if start is not None:
            self.last_start = start
        elif not polylines and tool == "line" and self.last_start is not None:
            # with the pointer on the line's own start FreeCAD previews nothing (a line
            # of no length): the start is where it was at the last move. Only there:
            # anywhere else an empty preview means the tool waits for its first click
            view = _ViewMap(session, obj, event.position())
            if (
                view.ok
                and core.dist(view.raw, self.last_start) <= _pick_pixels(view.ratio) * view.px
            ):
                start = self.last_start
        if tool == "line" and self.arc.handle(obj, event, ctrl, start):
            return SWALLOW
        step = self._step(start) if tool is not None else None
        if ctrl and setting("CtrlFree"):
            self._let_go()
            self.overlay.clear()
            self.last = None
            self.last_move = None  # Ctrl: no inference, also not for a typed length
            if kind in PRESSES and tool is not None:
                view = _ViewMap(session, obj, event.position())
                self._remember_press(None, None, step, view if view.ok else None, True)
            return (event.position(), True, False, None, None)
        if tool is None or not setting("Enabled"):
            # (a tool the guides do not know is left alone altogether: it may be no
            # drawing tool at all. FreeCAD's Dimension tool got its placement click as a
            # copy moved by the grid's reach and went on waiting for one)
            self.overlay.clear()
            return None
        if step is None:  # the tool asks for a size now (a radius, a width): no guides
            self._let_go()
            self.overlay.clear()
            self.last, self.last_step = None, None
            return self._grid_plan(obj, event)
        view = _ViewMap(session, obj, event.position())
        if not view.ok:
            return None
        # what held at the event before holds now only for the VR laser (a mouse does not
        # shake) and only while it rests: swept across a snap it lets go at once
        reach = snap_pixels(view.ratio) * view.px
        self._hold = pointer.in_event() and not core.moving_on(view.raw, self._last_raw, reach)
        self._last_raw = view.raw
        at, view = self._on_held_curve(obj, view)
        result, grid = self._infer(view, start)
        if (
            result is None
            and kind == QtCore.QEvent.MouseButtonPress
            and tool != "spline"
            and self._freecad_snap(view) is None
        ):
            # Fusion's "Auto project edges on reference": the click is on an edge or corner
            # of the model that is not in the sketch: it is projected (purple) and the
            # point lands on it like on any sketch curve (sketch_reference.py)
            from . import sketch_reference

            if sketch_reference.project_under(session, event.position(), "Sketch"):
                result, grid = self._infer(view, start)
                if result is None:
                    result = self._on_projected(view)
        beside = False
        if result is None and tool != "spline":
            # on a line or arc, near its middle but not on it: FreeCAD's own snap would
            # take the middle all the same (_beside_middle)
            result = self._beside_middle(view)
            beside = result is not None
        if result is None and tool != "spline":
            # a free point: the grid alone places it, within a reach on the screen. (Not
            # a spline's points: FreeCAD's spline tool keeps each clicked point loose until
            # the spline is made, and a point moved after its click left the spline's
            # helpers with constraints on the wrong curves, "Sketcher constraint number 15
            # is malformed": sketch_spline_luca A. They keep FreeCAD's own grid rule.)
            result = self._curve_before_grid(view, grid, start)
            result = result or self._grid_only(view, grid, hold=self._hold)
            result = result or self._grid_on_axis(view, grid, step, start)
        result = self._landed_on_snap(result, view, start)
        result = self._apart_from_start(result, view, grid, step, start)
        if (step and kind in PRESSES and self.kind not in ("line", "spline")
                and self._no_size(result, view, grid)):
            return SWALLOW
        self._held_grid, self._held_result = self._grid_lines(result, view, grid), result
        self.last, self.last_px, self.last_step = result, view.px, step
        if kind == QtCore.QEvent.MouseMove:
            self.last_move = (result, view.px, step)
        if kind in PRESSES:
            self._remember_press(result, view.px, step, view, False)
        if result is None:
            self.overlay.clear()
            spot = self._freecad_snap(view)
            if spot is not None:
                self.overlay.show_dot(spot, view.px)
            return (at, False, False, None, view.px) if at is not None else None
        pos = view.pixel_for(result.point)
        if pos is None:
            self.overlay.clear()
            return None
        self.overlay.show(result, view.px)
        nogrid = core.grid_off(result, grid, view.px)
        # (beside a middle: FreeCAD's snapping is off for this event, the point is kept on
        # the curve by the constraint added after the click)
        return (pos, beside, nogrid, result, view.px)

    # FreeCAD's own snap (SnapManager::snapToLineMiddle) takes a line's middle whenever the
    # point is within a twentieth of the line's LENGTH of it: a model distance that grows
    # with the line, as its grid rule did (on a 54 mm line: 2.7 mm, 18 pixels), and its
    # automatic constraint then holds the point on the middle (Symmetric). The book parity
    # report, Drone: "the construction line's end snapped to the MIDPOINT of the arm line
    # (midpoint constraint) which later fights the arm length". A little more than its zone:
    FREECAD_MIDDLE = 0.06

    # shapes made of no size when their next click is level with the first one
    FLAT_KINDS = ("rect", "rect_center")

    def _apart_from_start(self, result, view, grid, step, start):
        """A free point that the grid would put on the point the shape started from (a
        circle's centre, a line's start, a rectangle's first corner; for a rectangle also
        level with it) goes to the nearest grid crossing that gives the shape a size.

        Fusion's full grid snap (GridSnapFull, wave 7 sketch-c) takes every free point to
        its nearest crossing: on a coarse grid (10 mm, the step FreeCAD's adaptive grid
        jumps to when the view is a little further out) a 5 mm circle's rim landed on its
        centre, FreeCAD made no circle and nothing was said (builder regress: the sketch on
        an offset plane drew nothing; 0.1.0-beta.3.3.10 drew the circle). The pointer right
        on that point, a snap, a guide or a point on a curve are left as they are."""
        try:
            if not step or not grid:
                return result
            if result is not None and (
                result.snap is not None
                or result.guides
                or result.on_line
                or getattr(result, "on_curve_geo", None) is not None
            ):
                return result
            previous = start if start is not None else (self.placed[-1] if self.placed else None)
            if previous is None:
                return result
            flat = self.kind in self.FLAT_KINDS
            if result is not None:
                point = result.point
            else:  # FreeCAD's own rule (a fifth of the spacing) places the point
                point = (core.grid_snap(view.raw[0], grid), core.grid_snap(view.raw[1], grid))
            if not core.flat_with(point, previous, flat):
                return result
            if core.dist(view.raw, previous) <= _pick_pixels(view.ratio) * view.px:
                return result  # the pointer is on that point: meant (FreeCAD says no)
            crossing = core.crossing_apart(view.raw, grid, previous, flat)
            if crossing is None:
                return result
            # (a crossing: FreeCAD's own grid snap stays on and puts the pixel's point
            # exactly on it, as for any free point on a crossing)
            return core.Result(crossing)
        except Exception as exc:
            warn("sketch inference: %s" % exc)
            return result

    def _no_size(self, result, view, grid):
        """True, and said, when a click would put a shape's next point on the one before it: with
        a mouse FreeCAD gets the very same pixel and makes nothing, but the VR laser's points are
        a hair apart and it made a circle of no size. The tool goes on waiting."""
        if not self.placed:
            return False
        at = result.point if result is not None else self._freecad_snap(view)
        if at is None:  # (FreeCAD's own grid rule places it)
            at = (core.grid_snap(view.raw[0], grid), core.grid_snap(view.raw[1], grid))
        if core.dist(at, self.placed[-1]) >= 1e-6:
            return False
        from . import commands

        commands.tell(tr("That is where the shape starts: click further away for its size."))
        return True

    def _landed_on_snap(self, result, view, start):
        """A point a guide or the grid puts exactly on an existing point (an end, a centre,
        a middle) IS that point (Fusion): the result snaps to it, so the click joins it
        (Coincident). The pointer itself was too far from that point for its snap: the
        book's Saturn V fin, closed with a click 2 mm beside its first corner, which the
        grid put on the corner, got a line ending there unjoined, and no profile (wave 7
        replay)."""
        try:
            if result is None or result.snap is not None:
                return result
            if getattr(result, "on_curve_geo", None) is not None or result.on_line:
                return result
            snap = self._snap_at(result.point, 0.25 * view.px, start)
            if snap is None:
                return result
            result.point = snap.point
            result.snap = snap
            return result
        except Exception as exc:
            warn("sketch inference: %s" % exc)
            return result

    def _beside_middle(self, view):
        """The Result for a point on a line or arc that FreeCAD's own snap would pull onto
        the curve's middle although the pointer is outside the middle's reach on the screen
        (nearest_snap: about 5 pixels): the point stays on the curve where it was aimed.
        None anywhere else (FreeCAD places the point itself)."""
        _verts, curves, _lines, _keyed = self._geometry()
        geos = self._curve_geos
        pick = _pick_pixels(view.ratio) * view.px
        best = None
        for i, curve in enumerate(curves):
            if i >= len(geos) or geos[i] is None or geos[i] in (-1, -2):
                continue
            if not core.near_curve(view.raw, curve, pick):
                continue
            q = core.nearest_on_curve(view.raw, curve)
            if q is not None and (best is None or core.dist(q, view.raw) < best[0]):
                best = (core.dist(q, view.raw), q, i)
        if best is None:
            return None
        _gap, q, i = best
        geo = geos[i]
        sketch = self.session.sketch
        try:
            g = sketch.Geometry[geo] if geo >= 0 else sketch.ExternalGeo[-geo - 1]
            if g.TypeId == "Part::GeomLineSegment":
                mid = (g.StartPoint + g.EndPoint) * 0.5
            elif g.TypeId == "Part::GeomArcOfCircle":
                mid = g.value((g.FirstParameter + g.LastParameter) / 2.0)
            else:
                return None
            length = float(g.length())
        except Exception:
            return None
        if core.dist(q, (mid.x, mid.y)) >= self.FREECAD_MIDDLE * length:
            return None
        result = core.Result(q)
        result.on_curve = i
        result.on_curve_geo = geo
        return result

    def _on_projected(self, view):
        """The Result for a point on the projected curve under the pointer (just
        projected: FreeCAD has not lit it yet, so its own tool would leave the point free):
        the point goes onto the curve and is kept on it after the click."""
        _verts, curves, _lines, _keyed = self._geometry()
        geos = self._curve_geos
        pick = max(_pick_pixels(view.ratio), 6.0) * view.px
        best = None
        for i, curve in enumerate(curves):
            if i >= len(geos) or geos[i] is None or geos[i] > -3:
                continue
            if not core.near_curve(view.raw, curve, pick):
                continue
            q = core.nearest_on_curve(view.raw, curve)
            if q is not None and (best is None or core.dist(q, view.raw) < best[0]):
                best = (core.dist(q, view.raw), q, i)
        if best is None:
            return None
        result = core.Result(best[1])
        result.on_curve = best[2]
        result.on_curve_geo = geos[best[2]]
        return result

    def _grid_only(self, view, grid, hold=False):
        """The Result for a free point where FreeCAD's grid rule (a fifth of the spacing)
        reaches further than GridSnapPixels on the screen and would put this point
        somewhere else; None where both agree, or where FreeCAD snaps the point onto a
        curve or point under the pointer anyway. hold: the grid lines the point sat on at
        the event before hold it against a small wobble (sketch_infer_core.grid_held)."""
        reach = grid_reach(view.px)
        result = None
        if hold:
            margin = core.grid_hold_margin(grid, reach, snap_pixels(view.ratio) * view.px)
            result = core.grid_held(view.raw, self._held_grid, grid, reach, margin)
        if result is None:
            result = core.grid_capped(view.raw, grid, reach)
        if result is None or self._freecad_snap(view) is not None:
            return None
        return result

    def _curve_before_grid(self, view, grid, start):
        """The Result for a free point just out of a curve's reach whose grid crossing is
        farther away than that curve: on the curve (core.curve_before_grid). None: the grid
        has it."""
        reach = grid_reach(view.px)
        if not grid or reach != core.FULL or self._freecad_snap(view) is not None:
            return None
        _verts, curves, _lines, _keyed = self._geometry()
        hits = list(zip(self._curve_geos, curves))
        found = core.curve_before_grid(
            view.raw, hits, grid, _pick_pixels(view.ratio) * view.px, start
        )
        if found is None:
            return None
        geo, point = found
        result = core.Result(point)
        result.start = start
        result.on_curve = self._curve_geos.index(geo)
        result.on_curve_geo = geo
        result.grid = []  # (FreeCAD's own grid must not pull it off again: grid_off)
        return result

    def _grid_on_axis(self, view, grid, step, start):
        """The Result for a point on one of the sketch's axes: at the grid line that crosses
        the axis there, as the grid places every other free point (FreeCAD's own rule, a fifth
        of the spacing, left a bottle's bottom line 33.73 long where the next click beside the
        axis gave 40: the stranger's test, 2026-12-22). None on anything else: a curve of the
        sketch has priority over the grid (Fusion), and a point the grid would put back on the
        one the shape starts from stays where it was clicked (a 5 mm circle's edge on a 10 mm
        grid went to its centre and the click was lost: replay_14_strandbeest)."""
        verts, curves, _lines, _keyed = self._geometry()
        raw, pick = view.raw, _pick_pixels(view.ratio) * view.px
        reach = grid_reach(view.px)
        if not grid or reach != core.FULL or core.nearest_vertex(raw, verts, pick) is not None:
            return None
        under = [
            geo
            for geo, curve in zip(self._curve_geos, curves)
            if core.near_curve(raw, curve, pick)
        ]
        if len(under) != 1 or under[0] not in core.AXES:
            return None
        axis = 0 if under[0] == -1 else 1
        margin = core.grid_hold_margin(grid, reach, snap_pixels(view.ratio) * view.px)
        at = core.held_line(raw[axis], axis, self._held_grid if self._hold else None, grid, reach, margin)
        at = core.grid_snap(raw[axis], grid, reach) if at is None else at
        point = (at, 0.0) if axis == 0 else (0.0, at)
        previous = start if start is not None else (self.placed[-1] if self.placed else None)
        if step and previous is not None and core.dist(point, previous) <= 1e-6 * grid:
            return None
        if any(
            geo not in core.AXES and core.near_curve(point, curve, 0.25 * view.px)
            for geo, curve in zip(self._curve_geos, curves)
        ):
            # (a coarse grid took a hole's edge, 3 mm from its middle, to the plate's side 10 mm
            # on and tied it to that side's middle: replay_13_tesla_turbine)
            return None
        result = core.Result(point)
        result.grid = [(axis, at)]
        return result

    def _grid_lines(self, result, view, grid):
        """The grid lines ([(axis, value)]) a free point placed by the grid alone sits on
        (held at the next event: _grid_only), or None (no grid, or the point is something
        else's: a snap, a guide, a curve)."""
        try:
            if not grid:
                return None
            if result is not None:
                return list(result.grid or result.beside_grid or ()) or None
            if self._freecad_snap(view) is not None:
                return None
            # (FreeCAD's own grid rule places it: the same as ours where grid_capped said None)
            reach = grid_reach(view.px)
            mine = (core.grid_snap(view.raw[0], grid, reach), core.grid_snap(view.raw[1], grid, reach))
            return [(axis, mine[axis]) for axis in (0, 1) if mine[axis] != view.raw[axis]] or None
        except Exception as exc:
            warn("sketch inference: %s" % exc)
            return None

    def _grid_plan(self, obj, event):
        """The plan (see _plan) for an event of a tool, or of a step, that has no guides:
        only the grid's reach on the screen is kept (the point is placed to the pixel:
        it is no vertex whose place could be made exact after the click, a radius or a
        width comes from it). None: FreeCAD's own snap does the same."""
        try:
            session = self.session
            if self.kind == "spline":
                return None  # (a spline's points keep FreeCAD's own grid rule: _plan)
            grid = _grid_size(session)
            if not grid:
                return None
            view = _ViewMap(session, obj, event.position())
            if not view.ok:
                return None
            result = self._grid_only(view, grid)
            # a size nearer to nothing than to the first grid line (a circle's rim 4 mm from its centre
            # on a 10 mm grid) is the smallest the grid has, as for the other shapes; a click on the
            # centre itself is no size: the tool goes on waiting (in VR a circle of no size was made)
            result = self._apart_from_start(result, view, grid, 1, None)
            if event.type() in PRESSES and self._no_size(result, view, grid):
                return SWALLOW
            if result is None:
                return None
            pos = view.pixel_for(result.point)
            if pos is None:
                return None
            return (pos, False, True, None, None)
        except Exception as exc:
            warn("sketch inference: %s" % exc)
            return None

    def _drawing(self):
        """A sketch tool is drawing (FreeCAD's drawing cursor is on the view; while a
        button is held the view shows its own cursor: SketchSession.drawing_cursor)."""
        try:
            return self.session.drawing_cursor()
        except Exception:
            return False

    def _tool(self):
        """The shape the running tool draws (core.TOOLS), or None for a tool the guides
        do not know (a point, an ellipse, a spline: Ctrl still works there)."""
        from . import recent

        last = recent.last()
        kind = core.TOOLS.get(last[0]) if last is not None else None
        if kind is None:
            try:
                # a spline started some other way (the command search, FreeCAD's own
                # menus): FreeCAD's spline panel says it is drawing
                if self.session._spline_panel_shown():
                    return "spline"
            except Exception:
                pass
        if kind is not None or last is not None:
            return kind
        return "line" if self.session.line.active else None

    def _polylines(self):
        """FreeCAD's preview of the shape being drawn (its edit curve) as polylines of
        sketch points. Looked up fresh every time: FreeCAD deletes its edit nodes when
        the sketch closes."""
        from .sketch_mode import find_node

        root = self.session.view.getSceneGraph()
        coords, _parent = find_node(root, "EditCurvesCoordinate")
        lineset, _parent = find_node(root, "EditCurveLineSet")
        if coords is None or lineset is None:
            return []
        points = [v.getValue() for v in coords.point.getValues(0)]
        counts = list(lineset.numVertices.getValues(0))
        out, i = [], 0
        for n in counts:
            if n > 0:  # an emptied preview keeps one entry of no points
                out.append([(float(p[0]), float(p[1])) for p in points[i : i + n]])
            i += n
        return out

    def _start_point(self, polylines=None):
        """The point the new direction starts from (a line's first point, a slot's first
        centre), exactly as FreeCAD previews it, or None (before the first click, or a
        shape without a direction)."""
        if self.kind not in core.DIRECTION:
            return None
        if polylines is None:
            polylines = self._polylines()
        return core.preview_anchor(self.kind, polylines)

    def _step(self, start):
        """Which click of the shape is being placed (0-based), or None when the tool
        asks for a size now. The line's state comes from its preview (`start`: FreeCAD
        refuses a zero-length second click, so counting clicks could drift); the others
        count their clicks since the shape began."""
        if self.kind == "line":
            if start is None and len(self.current.get("points") or ()) == 1:
                # the line's first point is clicked and nothing was committed since: this
                # click is its end, also when FreeCAD's preview could not be read (seen
                # on the book's Saturn V fin: the end click started a new record, so the
                # first point was never made exact, sat 0.09 mm off its grid crossing,
                # and the closing click of the outline then missed it, wave 7 replay)
                return 1
            return 0 if start is None else 1
        n = len(self.placed)
        return n if n < core.POINTS.get(self.kind, 0) else None

    def _check_preview(self, result, px):
        """Never show a guide or mark the shape does not follow: a value typed into
        FreeCAD's field puts the point elsewhere (the click then adds nothing either)."""
        polylines = self._polylines()
        if not polylines:
            return
        if self.kind in core.DIRECTION and result.start is not None:
            pointer = core.preview_pointer(self.kind, polylines, result.point)
            start = core.preview_anchor(self.kind, polylines)
            if pointer is None:
                return
            if start is None or core.exact_point(result, pointer, px, start) is None:
                self.overlay.clear()
                self.last = None
            return
        # the point must lie on the preview (curves are drawn in 50 straight pieces,
        # so a little slack: the pieces cut the corners)
        gap = min(core.curve_distance(result.point, ("poly", poly)) for poly in polylines)
        if gap > 3.0 * px:
            self.overlay.clear()
            self.last = None

    def _infer(self, view, start):
        verts, curves, lines, keyed = self._geometry()
        raw = view.raw
        pick = _pick_pixels(view.ratio)
        reach = snap_pixels(view.ratio) * view.px
        opt = core.Options(
            guide_px=setting("GuidePixels"),
            pick_px=pick,
            hv_deg=setting("HVDegrees"),
            perp_deg=setting("PerpendicularDegrees"),
            parallel=setting("Parallel"),
            parallel_deg=setting("ParallelDegrees"),
            diag_deg=setting("DiagonalDegrees"),
            grid=_grid_size(self.session),
            grid_reach=grid_reach(view.px),
        )
        if self._hold:  # (the VR laser at rest: a guide or a direction holds as a snap point does)
            opt.held, opt.held_grid = self._held_result, self._held_grid
            opt.held_margin = core.grid_hold_margin(opt.grid, opt.grid_reach, reach)
        # hovering a point acquires it (Fusion keeps the last 3), a line likewise
        keep = max(0, int(setting("MaxHovered")))
        hit = core.nearest_vertex(raw, verts, reach)
        if hit is not None:
            self.acquired = core.remember(self.acquired, hit[0], keep)
        line = core.nearest_line(raw, lines, pick * view.px)
        if line is not None:
            self.hovered_lines = core.remember(self.hovered_lines, line[0], keep)
        # an end, middle, centre, quadrant or crossing within reach: exactly there (the
        # pointer FreeCAD gets is moved onto it, so a point it lights up gets FreeCAD's
        # own Coincident; the rest is made exact after the click: _snap_constraints)
        held = self._held_snap if self._hold else None  # (the VR laser's only: _plan)
        snap = self._snap_at(raw, reach, start, held=held) if not self.aiming else None
        self._held_snap = snap
        if snap is not None:
            return core.snap_result(snap, start), opt.grid
        keys = list(self.tool_points) + [k for k in self.acquired if k not in self.tool_points]
        acquired = [(k, keyed[k]) for k in keys if k in keyed]
        by_geo = {geo: (geo, a, b) for geo, a, b in lines}
        parallel = [by_geo[g] for g in self.hovered_lines if g in by_geo]
        result = core.infer(
            raw, start, acquired, lines, verts, curves, view.px, opt, parallel, self.placed
        )
        if result is not None and result.on_curve is not None:
            # which sketch curve the line ends on (kept on it after the click)
            geos = self._curve_geos
            result.on_curve_geo = geos[result.on_curve] if result.on_curve < len(geos) else None
        return result, opt.grid

    def _on_held_curve(self, obj, view):
        """(where the pointer is taken to be, or None: where it is; the view there): the VR laser at
        rest, just out of reach of the curve it was on at the event before, is still on it (up to
        RELEASE times the reach: a trembling hand flipped the point between the curve and the
        grid). FreeCAD then puts the point on the curve as if the laser had not moved off it."""
        held, self._held_curve = self._held_curve if self._hold else None, None
        try:
            _verts, curves, _lines, _keyed = self._geometry()
            hits = [(g, c) for g, c in zip(self._curve_geos, curves) if g not in (None, -1, -2)]
            pick = _pick_pixels(view.ratio) * view.px
            under = [(core.curve_distance(view.raw, c), g) for g, c in hits if core.near_curve(view.raw, c, pick)]
            if under:
                self._held_curve = min(under)[1]
                return None, view
            curve = next((c for g, c in hits if g == held), None) if held is not None else None
            if curve is None or not core.near_curve(view.raw, curve, pick * core.RELEASE):
                return None, view
            point = core.nearest_on_curve(view.raw, curve)
            at = view.pixel_for(point) if point is not None else None
            there = _ViewMap(self.session, obj, at) if at is not None else None
            if there is None or not there.ok:
                return None, view
            self._held_curve = held
            return at, there
        except Exception as exc:
            warn("sketch inference: %s" % exc)
            return None, view

    def _freecad_snap(self, view):
        """Where FreeCAD's own snapping puts the point when Fission 180 leaves it alone: a
        sketch point under the pointer, else the nearest point of a curve under it (within
        FreeCAD's pick radius), or None."""
        verts, curves, _lines, _keyed = self._geometry()
        pick = _pick_pixels(view.ratio) * view.px
        hit = core.nearest_vertex(view.raw, verts, pick)
        if hit is not None:
            return hit[1]
        best = None
        for curve in curves:
            if not core.near_curve(view.raw, curve, pick):
                continue
            q = core.nearest_on_curve(view.raw, curve)
            if q is not None and (
                best is None or core.dist(q, view.raw) < core.dist(best, view.raw)
            ):
                best = q
        return best

    def _geometry(self):
        """(vertices, curves, lines, {key: point}) of the sketch, rebuilt when it
        changed. Keys are FreeCAD's (geometry index, point position) pairs."""
        if self._cache is not None:
            return self._cache
        sketch = self.session.sketch
        # sketch.Geometry hands out a new copy of every curve at each read: read it once
        geometry = sketch.Geometry
        verts = [((-1, 1), (0.0, 0.0))]  # the origin
        curves = [("line", (0.0, 0.0), (1.0, 0.0)), ("line", (0.0, 0.0), (0.0, 1.0))]
        curve_geos = [-1, -2]  # the sketch curve of each entry of `curves` (the axes)
        lines = []
        # a spline's control-point circles (FreeCAD's helpers, InternalAlignment) are no
        # curves to snap to: their rims, quadrants and crossings mean nothing (Fusion's
        # spline has none); a point snapped onto one broke FreeCAD's next spline
        helpers = set()
        for c in sketch.Constraints:
            try:
                if c.Type == "InternalAlignment" and c.First >= 0:
                    helpers.add(c.First)
            except Exception:
                continue
        helper_circles = {
            i for i in helpers if i < len(geometry) and geometry[i].TypeId == "Part::GeomCircle"
        }
        from . import sketch_helpers

        # helper curves that are not drawn are never snapped to (a circular pattern's
        # spokes, a polygon's corner circle and spoke, a fit point spline's control circles)
        helper_circles |= sketch_helpers.hidden(sketch)
        for i, geo in enumerate(geometry):
            if i in helper_circles:
                continue
            try:
                construction = bool(sketch.getConstruction(i))
            except Exception:
                construction = False
            _add_geometry(verts, curves, lines, i, geo, construction)
            curve_geos += [i] * (len(curves) - len(curve_geos))
        try:
            external = list(sketch.ExternalGeo)[2:]  # the first two are the axes
        except Exception:
            external = []
        for k, geo in enumerate(external):
            _add_geometry(verts, curves, lines, -3 - k, geo, False)
            curve_geos += [-3 - k] * (len(curves) - len(curve_geos))
        self._curve_geos = curve_geos
        keyed = dict(verts)
        self._cache = (verts, curves, lines, keyed)
        items = [("point", -1, (0.0, 0.0))]  # the origin (FreeCAD's point -1, 1)
        for i, geo in enumerate(geometry):
            if i not in helper_circles:
                items.append(describe(i, geo))
        for k, geo in enumerate(external):
            items.append(describe(-3 - k, geo))
        self._items = [item for item in items if item is not None]
        self._snaps = core.snap_points(self._items)
        return self._cache

    def _snap_at(self, raw, tol, start=None, held=None):
        """The snap point (an end, middle, centre, quadrant or crossing of the sketch's
        curves or of the projected ones) within tol of raw, or None. Never the start of
        the line being drawn (a line of no length). held: the snap point the pointer sat on
        at the event before, which holds against a small wobble (sketch_infer_core.
        sticky_snap: up to RELEASE times tol away)."""
        self._geometry()
        wide = tol * core.RELEASE if held is not None else tol
        points = self._snaps + core.crossings(raw, self._items, wide)
        if start is not None:
            eps = 1e-6 * max(1.0, tol)
            points = [p for p in points if core.dist(p.point, start) > eps]
        found = core.nearest_snap(raw, points, tol)
        return core.sticky_snap(raw, held, found, points, tol) if held is not None else found

    def _remember_press(self, result, px, step, view, ctrl):
        """A click of the tool: the first one of a shape starts a new record, the next
        ones add to it (applied after FreeCAD has added the shape). The point FreeCAD
        gets is remembered (about: what it snaps to on a curve is not computed) so the
        shape's own points make no guides."""
        if self.kind is None:
            return
        if step == 0:
            self.current = {"points": []}
            if self.kind in ("line", "circle"):  # (_spurious_ties: only these tools)
                self.current["before"] = _snapshot(self.session.sketch)
            self.placed = []
        if self.kind == "spline":
            # FreeCAD adds the point (or control circle) at the click and makes the curve
            # only at the end: the point is made exact right after the click instead
            if result is not None and not ctrl:
                self._spline_pending = (result, self.session.sketch.GeometryCount, px)
                QtCore.QTimer.singleShot(0, self._spline_exact)
        point = None
        sure = True  # (point is where FreeCAD puts it, not only near there)
        if result is not None:
            point = result.point
        elif view is not None:
            point = view.raw
            sure = False
            if not ctrl:
                verts = self._geometry()[0]
                hit = core.nearest_vertex(view.raw, verts, snap_pixels(view.ratio) * view.px)
                if hit is not None:
                    point, sure = hit[1], True
                else:
                    # FreeCAD's own grid rule places it (the same as ours, or the point would
                    # have a result: _grid_only)
                    grid, reach = _grid_size(self.session), grid_reach(view.px)
                    if grid and self._freecad_snap(view) is None:
                        point = tuple(core.grid_snap(c, grid, reach) for c in point)
                        sure = True
        if self.kind != "spline" and step is not None:
            self.current["points"].append((result, px))
            # where the click put the point (_spurious_ties)
            self.current.setdefault("at", []).append(point)
            self.current.setdefault("sure", []).append(sure)
        if point is not None:
            self.placed.append(point)

    def _forward(self, obj, event, pos, free, nogrid):
        """Send FreeCAD a copy of the event at `pos`; with `free` (Ctrl) snapping and
        automatic constraints are off while FreeCAD handles it, with `nogrid` only the
        grid snap (the point is already where it should be)."""
        saved = {}
        sketch_vp = self.session.sketch.ViewObject
        snap = App.ParamGet(SNAP)
        viewer = None
        try:
            if free:
                if snap.GetBool("Snap", True):
                    App.ParamGet(PARAMS).SetBool(SNAP_OFF_MARK, True)
                    snap.SetBool("Snap", False)
                    saved["Snap"] = True
                # FreeCAD's click also jumps to a point marker within the pick radius
                # (ViewProviderSketch::mouseButtonPressed, before any snapping): with
                # a tiny radius nothing is picked, and nothing lights up either
                viewer = self.session.view.getViewer()
                saved["radius"] = viewer.getPickRadius()
                viewer.setPickRadius(0.01)
                if sketch_vp.Autoconstraints:
                    sketch_vp.Autoconstraints = False
                    saved["auto"] = True
                    # a click that finishes the shape: back on at FreeCAD's commit, so
                    # the earlier points keep their constraints (commit_signal)
                    self._flip = event.type() in PRESSES
            elif nogrid and snap.GetBool("SnapToGrid", False):
                snap.SetBool("SnapToGrid", False)
                saved["SnapToGrid"] = True
            global_pos = obj.mapToGlobal(pos)
            copy = QtGui.QMouseEvent(
                event.type(),
                pos,
                QtCore.QPointF(global_pos),
                event.button(),
                event.buttons(),
                event.modifiers(),
            )
            self.busy = True
            try:
                with _nudged(self.session.view, pos):
                    QtWidgets.QApplication.sendEvent(obj, copy)
            finally:
                self.busy = False
        finally:
            self._flip = False
            if viewer is not None and saved.get("radius"):
                viewer.setPickRadius(saved["radius"])
            if saved.get("Snap"):
                snap.SetBool("Snap", True)
                App.ParamGet(PARAMS).RemBool(SNAP_OFF_MARK)
            if saved.get("SnapToGrid"):
                snap.SetBool("SnapToGrid", True)
            if saved.get("auto") and not sketch_vp.Autoconstraints:
                sketch_vp.Autoconstraints = True

    def _spline_exact(self):
        """The spline point just placed (FreeCAD's construction point, or the centre of
        its control circle) goes exactly where it snapped (the pixel FreeCAD got is about
        0.1 mm coarse). Only moved: FreeCAD ties it itself to the point or curve it lit up
        under that pixel, when it makes the spline (a tie of ours too would be the same
        constraint twice: "Unexpected Redundancy/Conflicting constraint"). In the
        spline's own undo step (sketch_mode.open_spline_step). Runs after the press and
        after the release (the point is added by one of them)."""
        pending = getattr(self, "_spline_pending", None)
        if pending is None:
            return
        session = self.session
        try:
            if session.closed:
                self._spline_pending = None
                return
            result, before, px = pending
            sketch = session.sketch
            count = sketch.GeometryCount
            if count <= before:
                return  # not added yet (the release adds it): tried again then
            self._spline_pending = None
            i = count - 1
            g = sketch.Geometry[i]
            if not sketch.getConstruction(i) or g.TypeId not in (
                "Part::GeomPoint",
                "Part::GeomCircle",
            ):
                return
            pos = 1 if g.TypeId == "Part::GeomPoint" else 3
            at = (g.X, g.Y) if pos == 1 else (g.Center.x, g.Center.y)
            target = result.point
            if px and core.dist(at, target) > 3.0 * px:
                return  # FreeCAD put it somewhere else (its own snap): left as it is
            if core.dist(at, target) > 1e-9:
                # FreeCAD's tool does not solve after the second and later points, and
                # moveGeometry writes back the curves as they were at the last solve: the
                # point just clicked was not among them and went (a spline clicked onto an
                # arc's end lost that point, or could not be made at all)
                sketch.solve()
                sketch.moveGeometry(i, pos, App.Vector(target[0], target[1], 0), False)
                sketch.solve()
            if result.snap is not None:
                # remembered for the spline's ends once it is made (_spline_ties)
                snaps = getattr(self, "_spline_snaps", None) or []
                snaps.append((target, result.snap))
                self._spline_snaps = snaps[-200:]
            self.invalidate()
        except Exception as exc:
            self._spline_pending = None
            warn("sketch inference: spline point: %s" % exc)

    # -- after a click -----------------------------------------------------------------
    def commit_signal(self, kind):
        """FreeCAD committed / undid something in the sketch (document signal: only
        flags and timers here, plus the Ctrl switch-back, which must happen right now)."""
        if kind in ("undo", "redo"):
            self.current = {"points": []}
            self.placed = []
            self.pending = []
            self.last_start = None
            self.tool_commit = False
            QtCore.QTimer.singleShot(0, self._resync)
            QtCore.QTimer.singleShot(0, self.line_undone)
            return
        if kind != "commit":
            return
        if self._flip:
            self._flip = False
            try:
                self.session.sketch.ViewObject.Autoconstraints = True
            except Exception:
                pass
        if self._applying:
            return
        if self.tool_on:
            # committed while the drawing tool runs: its shape (FreeCAD's tool commits on
            # its last click, after it has put its cursor away: the cursor cannot tell)
            self.tool_commit = True
        points = self.current["points"]
        wanted = core.POINTS.get(self.kind, 0)
        last, last_px, last_step = self.last, self.last_px, self.last_step
        if last is None and self.kind == "line" and self.last_move is not None:
            # a value typed into FreeCAD's field put the end off what the pointer showed,
            # and a pointer event after it dropped `last` (_check_preview, a Leave): which
            # way the line went is still the last move's (fix-2: on GitHub's slower machine
            # a typed vertical 12 came out 0.03 mm off upright, sketch_qa_keys R2)
            last, last_px, last_step = self.last_move
        if self.tool_on and last is not None and 0 < len(points) < wanted:
            # no click for the last point: a shape finished with Enter after a typed
            # value takes what the pointer showed last (FreeCAD drops its own
            # level/upright then)
            if last_step == len(points):
                points.append((last, last_px))
                self.current["typed"] = len(points) - 1  # (_apply_shape: _typed_direction)
        if any(r is not None for r, _px in points) or (
            self.kind in ("circle", "line") and len(points) == 2
        ):
            # (a circle and a line always: FreeCAD's Tangent on it is looked at,
            # _spurious_tangent, _tangent_as_clicked)
            self.pending.append(self.current)
        self.current = {"points": []}
        self.last_move = None
        self.placed = []
        self.last_start = None  # the shape is done: the next one starts afresh
        if not self._queued:
            self._queued = True
            QtCore.QTimer.singleShot(0, self._apply)

    def _resync(self):
        """After undo/redo: count the sketch's curves again."""
        try:
            if not self.session.closed:
                self.seen = self.session.sketch.GeometryCount
                self.tool_points = [k for k in self.tool_points if k[0] < self.seen]
        except Exception as exc:
            warn("sketch inference: %s" % exc)

    def line_restarted(self):
        """Fission 180 started FreeCAD's Line tool again (TangentArc._go_on: the chain goes
        on from the tangent arc's free end): the line FreeCAD was drawing from the joint
        (only its first click made) went with it, so its record goes too and the next
        click starts a new one, as after any finished shape. The arc's own step commits
        while _applying, so commit_signal never closed that record: the line from the
        arc's end was read as clicked from the joint before the arc, and _spurious_ties
        left out FreeCAD's Coincident of the line with the arc's end and moved the line
        onto the old joint (CI 2026-12-18: replay_05_carabiner's path left with 2 DoF and
        227 mm round, vr_pointer's line after the arc not joined to it)."""
        self.current = {"points": []}
        self.placed = []
        self.last_move = None

    def line_undone(self, go_on=True):
        """Undo or redo while the line tool is drawing: FreeCAD's tool keeps the sketch
        point it was started on (the end of a curve that may be gone now), and would
        join the next line to itself ("Both points are equal", the solver fails from
        then on). The tool is stopped and started again, then the chain goes on from
        the end of the newest curve this run drew (`go_on`), or waits for a click."""
        session = self.session
        try:
            if session.closed or not self._drawing() or self._tool() != "line":
                return
            own = getattr(session, "tool", None)
            if own is not None and own.active:
                return  # (the 3D Line: FreeCAD's flat one took its place at every undo)
            from . import commands

            sketch = session.sketch
            count = sketch.GeometryCount
            Gui.runCommand("Sketcher_StopOperation")
            Gui.runCommand("Sketcher_CreateLine")
            self.seen = count
            self.last_start = None
            self.current = {"points": []}
            self.placed = []
            self.arc.reset()
            self.overlay.clear()
            line = session.line
            line.seen = count  # the chain counts from here too
            end = self._chain_end(sketch, count) if go_on and count > self.tool_base else None
            if end is not None and line._click_at(App.Vector(end[0], end[1], 0)):
                self.last_start = end
                log("sketch: line tool started again from the end of curve %d" % count)
            else:
                line.chain_start = None
                commands.tell(tr("Line: click where to start."))
        except Exception as exc:
            warn("sketch inference: %s" % exc)

    def _chain_end(self, sketch, count):
        """The free end of the newest curve (the end the chain would go on from): a
        line's end; an arc's end that does not touch the curve before it."""
        geo = sketch.Geometry[count - 1]
        if geo.TypeId == "Part::GeomLineSegment":
            return _xy(geo.EndPoint)
        if geo.TypeId != "Part::GeomArcOfCircle":
            return None
        ends = [_xy(geo.StartPoint), _xy(geo.EndPoint)]
        if count >= 2:
            before = sketch.Geometry[count - 2]
            touched = [vertex_point(before, pos) for pos in VERTEX_POSITIONS.get(before.TypeId, ())]
            free = [e for e in ends if not any(p and core.dist(e, p) < 1e-6 for p in touched)]
            if len(free) == 1:
                return free[0]
        return ends[1]

    def _apply(self):
        self._queued = False
        drawn, self.tool_commit = self.tool_commit, False
        session = self.session
        if session.closed:
            return
        try:
            sketch = session.sketch
            count = sketch.GeometryCount
            pending, self.pending = self.pending, []
            if count < self.seen:  # undone
                self.seen = count
                return
            new = list(range(self.seen, count))
            self.seen = count
            self._repair_self_joins(sketch)
            if not new:
                return
            geos = sketch.Geometry
            if self.tool_on:
                for i in new:
                    for pos in VERTEX_POSITIONS.get(geos[i].TypeId, ()):
                        self.tool_points.append((i, pos))
            if getattr(self, "_spline_snaps", None):
                self._spline_ties(new, geos)
            if pending:
                self._apply_shape(new, geos, pending[-1])
            if drawn:
                self._absorb_twins(new)
        except Exception as exc:
            warn("sketch inference: %s" % exc)

    def _absorb_twins(self, new):
        """A side of FreeCAD's rectangle, or a line, drawn along a line already there gives
        up the stretch they share: lying wholly on it, it goes (that line is the side); running
        on past it, it stops at that line's end (no second line on top of it, which Trim and
        the profiles then trip over: Luca's sketch, 2026-12-15; sketch_used_up.merge). In a
        step glued to the shape's; taken back when it would leave the sketch worse.

        Only for what the drawing tool itself committed (tool_commit). The last command run
        (recent.last(), which _tool reads) stays Line long after the tool has ended, so a
        copy that Ctrl+V put on top of its original, an AI call or a script in the open sketch
        were taken for a line drawn there and went at once (2026-12-16, sketch_qa E: Ctrl+C,
        Ctrl+V of a line added nothing). Paste always adds, as in Fusion."""
        from . import sketch_used_up

        tool = self._tool()
        if tool not in ("line", "rect", "rect_center"):
            return
        sketch = self.session.sketch
        guides_too = tool != "line"  # (a rectangle's construction side on an edge goes too)
        if not sketch_used_up.alongside(sketch, new, guides_too):
            return
        geos = sketch.Geometry
        drawn_end = None  # where the Line tool's line ended: its chain goes on from there
        if tool == "line" and len(new) == 1 and geos[new[0]].TypeId == "Part::GeomLineSegment":
            drawn_end = App.Vector(geos[new[0]].EndPoint)
        count_before = sketch.GeometryCount
        doc = self.session.doc
        self._applying = True
        doc.openTransaction(INFER_STEP)
        try:
            follow, words = sketch_used_up.merge(sketch, new, guides_too)
            sketch.solve()
        except sketch_used_up.MergeRefused as exc:
            transactions.close(doc, abort=True)
            self._applying = False
            sketch.solve()
            log("sketch: the new line stays as drawn along the line there (%s)" % exc)
            return
        except Exception:
            transactions.close(doc, abort=True)
            self._applying = False
            raise
        transactions.close(doc)
        self._applying = False
        self.seen = sketch.GeometryCount
        if words:  # the points the guides remember, renumbered
            for name in ("tool_points", "acquired"):
                moved = [follow(g, pos) for g, pos in getattr(self, name)]
                kept = [p for n, p in enumerate(moved) if p is not None and p not in moved[:n]]
                setattr(self, name, kept)
        if drawn_end is not None and sketch.GeometryCount != count_before:
            self._chain_after_merge(sketch, count_before, drawn_end)

    def _chain_after_merge(self, sketch, count_before, drawn_end):
        """The Line tool's chain (sketch_line.LineChain) after merge changed how many curves
        there are: it goes on from the line's end when the last curve still ends there (a
        line split round an edge: its piece past the edge); else (the line lay on the edge and
        went) it ends there, as a line ending on geometry does."""
        line = getattr(self.session, "line", None)
        if line is None or not line.active:
            return
        count = sketch.GeometryCount
        last = sketch.Geometry[count - 1] if count else None
        if (
            count >= count_before  # (the last curve is a piece of the new line)
            and last is not None
            and last.TypeId == "Part::GeomLineSegment"
            and (last.EndPoint - drawn_end).Length <= 1e-7
        ):
            line.seen = count - 1  # (its _continue takes the last curve as the line just drawn)
            return
        line.seen = count
        line.chain_start = None
        line.current = None

    def _spline_ties(self, new, geos):
        """A spline was made (by FreeCAD's tool, or by Fission 180 from its points:
        sketch_spline.build): each end of it that was snapped onto something is joined to
        it as the other tools' points are (_snap_constraints): onto a sketch point,
        Coincident (FreeCAD may have put a PointOnObject on a line through the point
        instead, or nothing); onto a line's middle, Symmetric; onto a curve, PointOnObject.
        Glued to the spline's undo step (INFER_STEP)."""
        spline = None
        for i in reversed(new):
            if geos[i].TypeId == "Part::GeomBSplineCurve":
                spline = i
                break
        if spline is None:
            return
        snaps, self._spline_snaps = self._spline_snaps, []
        g = geos[spline]
        constraints, drops = [], set()
        self._arc_middles = []
        sketch = self.session.sketch
        # the spline's own helpers at its ends (its first / last control circle's centre,
        # its end knot points): FreeCAD joins those to what was clicked
        ends_of = {}
        for c in sketch.Constraints:
            if c.Type != "InternalAlignment" or c.Second != spline or c.First < 0:
                continue
            h = geos[c.First]
            key = (c.First, 3) if h.TypeId == "Part::GeomCircle" else (c.First, 1)
            at = _xy(h.Center) if h.TypeId == "Part::GeomCircle" else (h.X, h.Y)
            ends_of.setdefault(at, []).append(key)
        for pos, p in ((1, g.StartPoint), (2, g.EndPoint)):
            end = (p.x, p.y)
            for target, snap in reversed(snaps):
                if core.dist(end, target) > 1e-6:
                    continue
                keys = [(spline, pos)] + [
                    k for at, ks in ends_of.items() if core.dist(at, end) < 1e-6 for k in ks
                ]
                results = [self._snap_constraints(k, snap, new) for k in keys]
                if any(not add and not drop for add, drop in results):
                    break  # joined there already (by FreeCAD, often through a helper)
                add, drop = results[0]
                constraints += [c for c in add if c is not None]
                drops |= drop
                break
        middles, self._arc_middles = list(self._arc_middles), []
        if not constraints and not drops and not middles:
            return
        names = self._transaction(INFER_STEP, [], constraints, (), drops, middles)
        if names:
            log("sketch: %s added to the spline's ends (snapped)" % ", ".join(names))

    def _repair_self_joins(self, sketch):
        """A Coincident between two points of the same curve (FreeCAD's line tool after
        an undo joined a line's start to its own end: "Both points are equal") makes
        every solve fail: taken out, in a step glued to the one before."""
        bad = [
            i
            for i, c in enumerate(sketch.Constraints)
            if c.Type == "Coincident" and c.First == c.Second and c.First >= 0
        ]
        if not bad:
            return
        doc = self.session.doc
        self._applying = True
        doc.openTransaction(INFER_STEP)
        try:
            sketch_solved.take_out(sketch, bad)
            sketch.solve()
        except Exception:
            transactions.close(doc, abort=True)
            self._applying = False
            raise
        transactions.close(doc)
        self._applying = False
        log(
            "sketch: removed %d constraint(s) joining a point of a curve to itself (curve %s)"
            % (len(bad), ", ".join(str(sketch.Constraints[i].First + 1) for i in bad[:1]))
        )

    def _apply_shape(self, new, geos, record):
        """Put the new shape's points exactly where the guides/inference said and add
        the constraints, in one undo step. Each clicked point is matched to the vertex
        of the new shape that FreeCAD placed there (a rectangle corner, a circle's
        centre...); a point that is no vertex (a circle's rim point) is left as the
        preview placed it."""
        import Sketcher

        sketch = self.session.sketch
        self._stays = set()
        drops, moves, geos, spurious, restore = self._spurious_ties(new, geos, record)
        verts = []
        for i in new:
            for pos in VERTEX_POSITIONS.get(geos[i].TypeId, ()):
                point = vertex_point(geos[i], pos)
                if point is not None:
                    verts.append(((i, pos), point))
        constraints = list(spurious)
        self._arc_middles = []
        # the curves the clicks snapped to (or the circle touches): they stay put meanwhile
        held = set(self._stays)
        # every point clicked, those already in place too: moving one takes the others along
        exact, moved = [], False
        rims = []  # a circle's edge goes through the point its click was caught by
        start_exact = None  # the direction's start after its own exact move
        at = record.get("at") or []
        for step, (result, px) in enumerate(record["points"]):
            if result is None and px and step < len(at) and at[step] is not None:
                # FreeCAD placed this one itself (its grid): it stays there (12 pixels: more
                # than a fifth of the grid's spacing never lies between click and point)
                hit = core.nearest_vertex(at[step], verts, 12.0 * px)
                if hit is not None:
                    placed = hit[1]
                    off = core.dist(at[step], placed)
                    if step == 0 and (record.get("sure") or [False])[0] and 1e-4 < off <= 1.5 * px:
                        # FreeCAD's solver, given its own Vertical on the new line, once in a
                        # while moves the line's start (and the line before) to its end: a
                        # corner on a grid crossing ended a hair beside it (2026-12-22). A
                        # point stays where it was clicked; the end follows.
                        placed = start_exact = at[step]
                        moved = True
                    exact.append((hit[0], placed))
                elif step == 1 and self.kind == "circle":
                    # its edge too, should the centre be put exactly on its own point: the
                    # radius was measured from the pixel (14.09 between two crossings
                    # 14.14 apart: replay_01_donut)
                    rim = self._rim(new, geos, at[step], px)
                    if rim is not None:
                        rims.append((rim, at[step]))
            if result is None or not px:
                continue
            hit = core.nearest_vertex(result.point, verts, 1.5 * px)
            if hit is None:
                if step == record.get("typed"):
                    # its end is where the typed length put it, off the pointer: the
                    # level / upright the pointer showed is decided from the line itself
                    self._typed_direction(new, geos, result, px, constraints, drops)
                elif step == 1 and self.kind == "circle":
                    rim = self._rim(new, geos, result.point, px)
                    if rim is not None:
                        rims.append((rim, result.point))
                        moved = True
                continue
            key, placed = hit
            directed = result.kind is not None or result.on_line
            start = None
            if directed:
                # the direction's start as the shape has it (the preview's start is
                # single precision: a millionth off, enough to nudge a joined line)
                start = start_exact
                if start is None and result.start is not None:
                    anchor = core.nearest_vertex(result.start, verts, 1.5 * px)
                    start = anchor[1] if anchor is not None else None
            target = core.exact_point(result, placed, px, start)
            if target is None:
                continue
            exact.append((key, target))
            moved = moved or core.dist(target, placed) > 1e-9
            if step == 0:
                start_exact = target
            if result.snap is not None:
                add, drop = self._snap_constraints(key, result.snap, new)
                constraints += add
                drops |= drop
                if add:
                    more, gone = _guide_now_the_line(sketch, key, result.snap, new)
                    constraints += more
                    drops |= gone
                snap = result.snap
                held |= {
                    g
                    for g in (snap.key[0] if snap.key else None, snap.geo, snap.other)
                    if g is not None and g >= 0
                }
            for guide in result.guides:
                constraints.append(self._alignment(key, guide, new))
            curve = getattr(result, "on_curve_geo", None)
            if curve is not None and curve not in new:
                # a line that keeps its direction up to a curve stays on that curve
                # (FreeCAD usually adds it: the pointer it got was on the curve)
                if curve >= 0:
                    held.add(curve)
                if not _point_on(sketch, key, curve):
                    constraints.append(Sketcher.Constraint("PointOnObject", key[0], key[1], curve))
            if directed:
                line = self._direction_line(new, geos, result)
                if line is None:
                    continue
                if result.kind in (core.HORIZONTAL, core.VERTICAL):
                    name = "Horizontal" if result.kind == core.HORIZONTAL else "Vertical"
                    if not _has(sketch, name, line):
                        constraints.append(Sketcher.Constraint(name, line))
                elif result.kind == core.PERPENDICULAR and result.other is not None:
                    constraints.append(Sketcher.Constraint("Perpendicular", line, result.other))
                elif result.kind == core.PARALLEL and result.other is not None:
                    constraints.append(Sketcher.Constraint("Parallel", line, result.other))
                elif result.kind == core.DIAGONAL and setting("DiagonalConstraint"):
                    constraints.append(diagonal_constraint(geos[line], line))
        constraints = [c for c in constraints if c is not None]
        middles, self._arc_middles = list(self._arc_middles), []
        if moved:
            moves += exact
            moves += [((circle, 0), point) for circle, point in rims]
        if not moves and not constraints and not drops and not middles and not restore:
            return
        # the curves our constraints refer to (a hovered line's point, the line a slot
        # stands on) stay put while the shape is made exact
        pinned = held | {c.Second for c in constraints if c.Second >= 0}
        pinned |= {c.First for c in constraints if c.First not in new and c.First >= 0}
        names = self._transaction(
            INFER_STEP, moves, constraints, pinned - set(new), drops, middles, restore
        )
        if names:
            log(
                "sketch: %s added to %s (inferred)"
                % (", ".join(names), ", ".join("curve %d" % (i + 1) for i in new))
            )

    def _spurious_ties(self, new, geos, record):
        """FreeCAD's own constraints on the ends of a new line (FreeCAD's Line tool) that tie
        an end to a curve its click was not on, nor the line tangent to. Seen in FreeCAD
        1.1.4 (2026-12-18): a line started on a solid arc got its far end put on that arc
        too, wherever the second click was (the line shrank to a chord of it), or turned
        tangent to it so that the sketch could not be solved. (drops, moves, geos,
        constraints): FreeCAD's constraints to delete, both ends put back where they were
        clicked, the line as clicked (for the matching of the clicks that follows), a
        point-on-curve in place of an end tangency whose point was right."""
        import math

        import Part
        import Sketcher

        from . import sketch_build as build

        none = (set(), [], geos, [], [])
        if self.kind == "circle":
            return self._spurious_tangent(new, geos, record) or none
        try:
            if self.kind != "line" or len(new) != 1 or record.get("typed") is not None:
                return none  # (a typed length puts the end off the pointer)
            line = new[0]
            if geos[line].TypeId != "Part::GeomLineSegment":
                return none
            at = record.get("at") or []
            points = record.get("points") or []
            if len(at) < 2 or len(points) < 2 or at[0] is None or at[-1] is None:
                return none
            px = max([p for _r, p in (points[0], points[-1]) if p] or [0.0])
            if not px:
                return none
            reach = 1.5 * snap_pixels() * px
            # the line's first click and the click that ended it: a click FreeCAD made
            # nothing of in between (on the line's own start: a line of no length) is no
            # end of it (read as the end, the line was put back onto its start: "Both
            # points are equal", sketch_tangent_arc F)
            clicks = {1: at[0], 2: at[-1]}
            sketch = self.session.sketch
            drops, keep = set(), []

            def far(point, other, other_pos=0):
                """Is the click further than `reach` from the point (other, other_pos), or
                from the whole line / circle `other` lies on (FreeCAD's PointOnObject: the
                axes and a line's extension count, a circle's whole round)?"""
                where = App.Vector(point[0], point[1], 0)
                if other_pos:
                    return (sketch.getPoint(other, other_pos) - where).Length > reach
                if other == -1:
                    return abs(point[1]) > reach
                if other == -2:
                    return abs(point[0]) > reach
                g = build.geometry(sketch, other)
                if g.TypeId == "Part::GeomLineSegment":
                    d = g.EndPoint - g.StartPoint
                    if d.Length < 1e-12:
                        return (where - g.StartPoint).Length > reach
                    return (where - g.StartPoint).cross(d).Length / d.Length > reach
                if hasattr(g, "Center") and hasattr(g, "Radius"):
                    c = App.Vector(g.Center.x, g.Center.y, 0)
                    return abs((where - c).Length - g.Radius) > reach
                return g.toShape().distToShape(Part.Vertex(where))[0] > reach

            def tangent(other):
                g = build.geometry(sketch, other)
                if not hasattr(g, "Center") or not hasattr(g, "Radius"):
                    return True  # (only circles and arcs are judged)
                d = core.sub(clicks[2], clicks[1])
                n = math.hypot(d[0], d[1])
                if n < 1e-9:
                    return True
                c = (g.Center.x - clicks[1][0], g.Center.y - clicks[1][1])
                return abs(abs(c[0] * d[1] - c[1] * d[0]) / n - g.Radius) <= reach

            tied = set()  # the curves FreeCAD tied the line to wrongly
            touching = []  # the circles and arcs it is tangent to as clicked
            for i, c in enumerate(sketch.Constraints):
                if c.Type not in ("PointOnObject", "Tangent", "Coincident"):
                    continue
                if c.First == line:
                    pos, other, other_pos = int(c.FirstPos), c.Second, int(c.SecondPos)
                elif c.Second == line and c.Type != "PointOnObject":
                    pos, other, other_pos = int(c.SecondPos), c.First, int(c.FirstPos)
                else:
                    continue
                if other in new or other == -2000:
                    continue
                if c.Type == "Tangent":
                    if tangent(other):
                        touching.append((i, other, other_pos))
                        continue
                    drops.add(i)
                    tied.add(other)
                    if pos in clicks and not far(clicks[pos], other):
                        keep.append(Sketcher.Constraint("PointOnObject", line, pos, other))
                    continue
                if pos not in clicks:
                    continue
                if far(clicks[pos], other, other_pos if c.Type == "Coincident" else 0):
                    drops.add(i)
                    tied.add(other)
            if not drops:
                return self._tangent_as_clicked(line, clicks, touching, reach, geos, record) or none
            v = App.Vector
            moves = [((line, pos), clicks[pos]) for pos in (1, 2)]
            geos = list(geos)
            geos[line] = Part.LineSegment(
                v(clicks[1][0], clicks[1][1], 0), v(clicks[2][0], clicks[2][1], 0)
            )
            # FreeCAD solved with them (and the solver's state still holds them): the next
            # solve shrank the free arc it had tied the line to. Those curves are put back
            # where they were before the clicks, after that solve (_transaction)
            restore = _restore_moves(sketch, record.get("before"), set(new), tied)
            log(
                "sketch: %d constraint(s) FreeCAD put on the new line's ends where they were "
                "not clicked left out (%d curve point(s) put back)" % (len(drops), len(restore))
            )
            return drops, moves, geos, keep, restore
        except Exception as exc:
            warn("sketch inference: %s" % exc)
            return none

    def _tangent_as_clicked(self, line, clicks, touching, reach, geos, record):
        """A new line that starts (or ends) on a circle and is tangent to it, as clicked near
        enough: the end that is not on that circle stays where it was clicked and the one on
        it slides round to where the line touches. FreeCAD's solver shared the way out: the
        far end of a cam's flank landed 25 pixels beside its click, on nothing, or the small
        circle it ended on moved (the stranger's cam, 2026-12-22). (drops, moves, geos, constraints, restore) as _spurious_ties, or
        None when there is nothing to do."""
        import Part
        import Sketcher

        from . import sketch_build as build

        if len(touching) != 1:
            return None
        index, other, other_pos = touching[0]
        if other_pos:
            return None  # (it goes on from an arc's end: that end is where the line starts)
        sketch = self.session.sketch
        g = build.geometry(sketch, other)
        if not hasattr(g, "Center") or not hasattr(g, "Radius"):
            return None
        centre, radius = _xy(g.Center), g.Radius
        near = [pos for pos in (1, 2) if abs(core.dist(clicks[pos], centre) - radius) <= reach]
        if len(near) != 1:
            return None
        on, away = near[0], 3 - near[0]
        if any(
            c.Type == "Coincident" and (line, on) in ((c.First, c.FirstPos), (c.Second, c.SecondPos))
            for c in sketch.Constraints
        ):
            return None
        restore = _restore_moves(sketch, record.get("before"), {line})
        # where the other end belongs: its click, on the curve that click was on
        target, was = clicks[away], dict(restore)
        for c in sketch.Constraints:
            if c.Type != "PointOnObject" or (c.First, c.FirstPos) != (line, away) or c.Second < 0:
                continue
            end_on = build.geometry(sketch, c.Second)
            if end_on.TypeId in ("Part::GeomCircle", "Part::GeomArcOfCircle"):
                middle = was.get((c.Second, 3), _xy(end_on.Center))
                target = core.nearest_on_curve(target, ("circle", middle, end_on.Radius)) or target
        now = _xy(sketch.getPoint(line, away))
        if not restore and core.dist(now, target) <= reach / 1.5:
            return None  # (it stayed within the snap's reach and moved nothing else)
        centre = was.get((other, 3), centre)
        touch = core.tangent_point(target, centre, radius, clicks[on])
        if touch is None:
            return None
        drops, keep = set(), []
        if g.TypeId != "Part::GeomCircle":
            where = Part.Vertex(App.Vector(touch[0], touch[1], 0))
            if g.toShape().distToShape(where)[0] > 1e-6:
                # the arc does not reach round to there: a line from where it was clicked
                touch = clicks[on]
                drops.add(index)
                keep.append(Sketcher.Constraint("PointOnObject", line, on, other))
        ends = {on: touch, away: target}
        geos = list(geos)
        geos[line] = Part.LineSegment(
            App.Vector(ends[1][0], ends[1][1], 0), App.Vector(ends[2][0], ends[2][1], 0)
        )
        moves = [((line, away), ends[away]), ((line, on), ends[on])]
        return drops, moves, geos, keep, restore

    def _spurious_tangent(self, new, geos, record):
        """_spurious_ties for FreeCAD's Center Diameter Circle: it makes the circle tangent to
        any curve its second click lands on. Clicked on the side of a rectangle that is not
        beside the centre, the centre jumped away to make that true, or the rectangle got
        another size. Tangent only where the circle as clicked touches the curve (within the
        snap's reach); else the Tangent goes, and everything is put back as it was clicked.
        None: nothing to do."""
        import math

        import Part

        from . import sketch_build as build

        try:
            at, points = record.get("at") or [], record.get("points") or []
            if len(new) != 1 or record.get("typed") is not None or len(at) < 2 or len(points) < 2:
                return None
            circle, px = new[0], points[1][1]
            if geos[circle].TypeId != "Part::GeomCircle" or not px or None in (at[0], at[1]):
                return None
            centre, rim = at[0], at[1]
            radius = core.dist(centre, rim)
            reach = snap_pixels() * px
            sketch = self.session.sketch
            before = record.get("before")
            drops, tied, tangent_to = set(), set(), set()
            for i, c in enumerate(sketch.Constraints):
                if c.Type != "Tangent" or circle not in (c.First, c.Second):
                    continue
                other = c.Second if c.First == circle else c.First
                if other >= 0:
                    tangent_to.add(other)
                away = self._out_of_touch(build.geometry(sketch, other), other, before, centre, radius)
                if away is not None and away > reach:
                    drops.add(i)
                    tied.add(other)
            if not math.isfinite(radius) or radius < 1e-7:
                return None
            v = App.Vector
            geos = list(geos)
            if not drops:
                slack = 1e-7 if (record.get("sure") or [False])[0] else 1.5 * px
                if not tangent_to or core.dist(_xy(geos[circle].Center), centre) <= slack:
                    return None
                # tangent as clicked, near enough: the centre stays where it was clicked, the
                # size gives way (FreeCAD moved the centre a little)
                geos[circle] = Part.Circle(v(centre[0], centre[1], 0), v(0, 0, 1), radius)
                self._stays = tangent_to
                restore = _restore_moves(sketch, before, set(new))
                return set(), [((circle, 3), centre)], geos, [], restore
            geos[circle] = Part.Circle(v(centre[0], centre[1], 0), v(0, 0, 1), radius)
            restore = _restore_moves(sketch, before, set(new), tied)
            named = {key for key, _point in restore}
            restore += [m for m in _restore_moves(sketch, before, set(new)) if m[0] not in named]
            log("sketch: the circle was not clicked tangent to that curve: FreeCAD's Tangent left out")
            return drops, [((circle, 3), centre), ((circle, 0), rim)], geos, [], restore
        except Exception as exc:
            warn("sketch inference: %s" % exc)
            return None

    def _out_of_touch(self, g, geo, before, centre, radius):
        """How far a circle is from touching curve `g` (geo; where it was `before` the click):
        0 when tangent to it. None for a curve that is no line, circle or arc."""
        facade_id = None
        try:
            if geo >= 0:
                facade_id = self.session.sketch.GeometryFacadeList[geo].Id
        except Exception:
            pass
        old = dict((before or {}).get(facade_id, (None, []))[1])
        if g.TypeId == "Part::GeomLineSegment":
            a, b = old.get(1, _xy(g.StartPoint)), old.get(2, _xy(g.EndPoint))
            if geo == -1:
                a, b = (0.0, 0.0), (1.0, 0.0)
            elif geo == -2:
                a, b = (0.0, 0.0), (0.0, 1.0)
            length = core.dist(a, b)
            if length < 1e-12:
                return None
            across = (b[0] - a[0]) * (centre[1] - a[1]) - (b[1] - a[1]) * (centre[0] - a[0])
            return abs(abs(across) / length - radius)
        if g.TypeId in ("Part::GeomCircle", "Part::GeomArcOfCircle"):
            c = old.get(3, _xy(g.Center))
            on = old.get(0) or old.get(1)
            r = core.dist(c, on) if on is not None else g.Radius
            d = core.dist(c, centre)
            return min(abs(d - r - radius), abs(d - abs(r - radius)))
        return None

    def _typed_direction(self, new, geos, result, px, constraints, drops):
        """A line finished with a typed length while the pointer was on a level / upright
        guide: Horizontal / Vertical when the line FreeCAD made runs within the guide's
        angle of that axis (core.typed_axis), whatever came between the typed value and
        the commit (fix-2: a typed vertical 12 came out 0.03 mm off upright on GitHub).
        FreeCAD makes that line from its on-screen angle field as it stands, read off the
        pointer's pixel: exactly 90 degrees on one screen (its own Vertical), 89.856 on
        another (an Angle, or nothing). An Angle that is only that pixel off the axis
        (core.pointer_angle) gives way to the Horizontal / Vertical."""
        import Sketcher

        if result.kind not in (core.HORIZONTAL, core.VERTICAL):
            return
        line = self._direction_line(new, geos, result)
        if line is None:
            return
        g = geos[line]
        start = _xy(g.StartPoint)
        name = core.typed_axis(result.kind, start, _xy(g.EndPoint), setting("HVDegrees"))
        sketch = self.session.sketch
        if name is None or _has(sketch, name, line):
            return
        for i, c in enumerate(sketch.Constraints):
            if c.Type != "Angle" or c.First != -1 or c.Second != line:
                continue
            if not core.pointer_angle(result.kind, c.Value, start, result.point, px):
                return  # an angle the person typed: kept, no level / upright
            drops.add(i)
        constraints.append(Sketcher.Constraint(name, line))

    def _direction_line(self, new, geos, result):
        """The line of the new shape that runs along the inferred direction (the line
        itself; a slot's first side). The shape is where the pixel put it, so a few
        degrees of slack."""
        d = result.direction
        for i in new:
            if geos[i].TypeId != "Part::GeomLineSegment":
                continue
            if d is None:
                return i
            u = core.unit(core.sub(_xy(geos[i].EndPoint), _xy(geos[i].StartPoint)))
            if u is not None and abs(u[0] * d[1] - u[1] * d[0]) < 0.1:
                return i
        return None

    def _rim(self, new, geos, point, px):
        """The circle just drawn whose edge should go through `point` (a grid crossing or a
        snap point the second click was caught by) and is only as near as FreeCAD's pixel: a
        circle over four 10 mm squares of the grid was 79.8 across, not 80."""
        for i in new:
            g = geos[i]
            if g.TypeId != "Part::GeomCircle":
                continue
            away = abs(core.dist(_xy(g.Center), point) - g.Radius)
            return i if 1e-9 < away <= 1.5 * px else None
        return None

    def _hold_exact(self, sketch, moves):
        """A move takes the shape's other points a little along: a polygon's centre was
        0.05 mm off its grid crossing once its corner was put on its own (a rectangle 79.93
        wide between two crossings 80 apart). Where that happened, each point is moved again
        with the ones before it held (two dimensions for the duration). Comes right after a move (a
        move starts from the solver's own copy of the sketch) and leaves the sketch unsolved: each
        solve of a sketch with many curves takes long, and the caller solves it anyway."""
        import Sketcher

        moves = [item for item in moves if item[0][1]]  # (not a circle's edge)

        def off(item, by=1e-7):
            return core.dist(_xy(sketch.getPoint(*item[0])), item[1]) > by

        if len(moves) < 2 or not any(off(item) for item in moves):
            return
        first = len(sketch.Constraints)
        try:
            for item in moves:
                (geo, pos), point = item
                sketch.moveGeometry(geo, pos, App.Vector(point[0], point[1], 0), False)
                if item is moves[-1] and not off(item, 1e-9):
                    break  # (the last one stands exactly: nothing comes that it must be held for)
                sketch.addConstraint(
                    [
                        Sketcher.Constraint("DistanceX", geo, pos, point[0]),
                        Sketcher.Constraint("DistanceY", geo, pos, point[1]),
                    ]
                )
                if sketch.solve() != 0:
                    break  # (the shape cannot have them all there: as near as it came)
        finally:
            sketch_solved.take_out(sketch, range(first, len(sketch.Constraints)))

    def _transaction(self, name, moves, constraints, pinned=(), drops=(), middles=(), restore=()):
        """Moves and constraints in one undo step; constraints that turn out redundant
        or conflicting are dropped. The `pinned` curves are held still meanwhile (a
        Block constraint for the duration): a move solves the sketch, and a free line
        the shape touches would otherwise drift by a micron or two as the solver
        spreads the half-pixel correction. `drops`: indices of constraints FreeCAD added
        that ours replace (a point put on a line where it belongs on the line's end).
        `middles`: ((geo, pos), arc) points held at an arc's middle (sketch_arc_middle),
        after everything else. `restore`: ((geo, pos), point) moves that put curves back
        where they were (right after the drops, before anything is pinned). Returns the
        names of the constraints kept.
        """
        import Sketcher

        sketch = self.session.sketch
        doc = self.session.doc
        names = []
        self._applying = True
        doc.openTransaction(name)
        try:
            sketch_solved.take_out(sketch, drops)
            if restore or (drops and moves and not pinned):  # (a move starts from the solver's own copy)
                sketch.solve()
                for (geo, pos), point in restore:
                    sketch.moveGeometry(geo, pos, App.Vector(point[0], point[1], 0), False)
                sketch.solve()
            pins = 0
            first = len(sketch.Constraints)
            blocks = [Sketcher.Constraint("Block", g) for g in sorted(pinned)]
            if blocks:
                sketch.addConstraint(blocks)
                sketch.solve()
                if sketch.ConflictingConstraints:  # a pin fights the sketch: do without
                    sketch_solved.take_out(sketch, range(first, len(sketch.Constraints)))
                    sketch.solve()
                else:
                    pins = len(blocks)
            for (geo, pos), point in moves:
                sketch.moveGeometry(geo, pos, App.Vector(point[0], point[1], 0), False)
            self._hold_exact(sketch, moves)
            # all at once; if some do not fit, one by one, strongest first (sketch_explain)
            names = [c.Type for c in explain.add_checked(sketch, constraints)]
            # (by sketch_solved: the next dimension or constraint need not solve the same sketch first)
            if not pins and all(c is None for c in constraints):
                sketch_solved.solve(sketch)  # (add_checked leaves the sketch solved)
            if pins:  # they go again
                sketch_solved.take_out(sketch, range(first, first + pins))
                sketch_solved.solve(sketch)
            if middles:
                from . import sketch_arc_middle

                for key, arc in middles:
                    if sketch_arc_middle.hold(sketch, key, arc, move=False):
                        names.append("Midpoint")
        except Exception:
            transactions.close(doc, abort=True)
            self._applying = False
            raise
        transactions.close(doc)
        self._applying = False
        return names

    def _alignment(self, key, guide, new):
        """The constraint that keeps a point on a guide (None with GuideConstraint off:
        the point is only moved onto it)."""
        if not setting("GuideConstraint"):
            return None
        import Sketcher

        name = "Vertical" if guide.axis == core.SAME_X else "Horizontal"
        geo, other_pos = guide.key
        if geo in new:
            return None
        return Sketcher.Constraint(name, key[0], key[1], geo, other_pos)

    def _snap_constraints(self, key, snap, new):
        """(constraints to add, indices of FreeCAD's constraints they replace) that tie
        the new point `key` (geo, pos), placed exactly on `snap`, to what it snapped to.

        FreeCAD's tool gets the pointer right on the snap point and adds its own
        constraint when it lit the point or curve up: a Coincident on an end or centre, a
        Symmetric on a line's middle, a PointOnObject on a curve. Where it did not (the
        pixel found the line through the corner instead: a PointOnObject on that line, the
        line ending a hair off the corner; Luca: "lines are often not connected because
        it's slightly off the corner"), Fission 180 adds the right one and drops FreeCAD's.
        A quadrant and a crossing have no FreeCAD constraint of their own: the point is
        put exactly there and kept on its curve(s). An arc's middle is kept on the arc
        and held at its middle afterwards (sketch_arc_middle, via _transaction)."""
        import Sketcher

        sketch = self.session.sketch
        mine = [
            (i, c)
            for i, c in enumerate(sketch.Constraints)
            if (c.First, c.FirstPos) == key
            or (c.Second, c.SecondPos) == key
            or (c.Type == "Symmetric" and (c.Third, c.ThirdPos) == key)
        ]

        def on(curve):
            return [
                i
                for i, c in mine
                if c.Type == "PointOnObject" and (c.First, c.FirstPos) == key and c.Second == curve
            ]

        if snap.kind in core.VERTEX_KINDS and snap.key is not None:
            if snap.key[0] in new:
                return [], set()
            for _i, c in mine:
                if c.Type not in ("Coincident", "Tangent"):
                    continue
                other = (
                    (c.Second, c.SecondPos)
                    if (c.First, c.FirstPos) == key
                    else (c.First, c.FirstPos)
                )
                if other == snap.key or _point_at(sketch, other, snap.point):
                    return [], set()  # FreeCAD joined it there itself
            drop = {
                i for i, c in mine if c.Type == "PointOnObject" and (c.First, c.FirstPos) == key
            }
            return [
                Sketcher.Constraint("Coincident", key[0], key[1], snap.key[0], snap.key[1])
            ], drop
        if snap.kind == core.MIDDLE and _type_of(sketch, snap.geo) == "Part::GeomLineSegment":
            if any(c.Type == "Symmetric" and c.First == snap.geo for _i, c in mine):
                return [], set()
            line = snap.geo
            return [Sketcher.Constraint("Symmetric", line, 1, line, 2, key[0], key[1])], set(
                on(line)
            )
        if (
            snap.kind == core.MIDDLE
            and snap.other is None
            and snap.geo not in new
            and key[0] != snap.geo
            and _type_of(sketch, snap.geo) == "Part::GeomArcOfCircle"
        ):
            # Fusion's Midpoint on an arc: held there after the rest (_transaction)
            if isinstance(self._arc_middles, list):
                self._arc_middles.append((key, snap.geo))
        add = []
        for curve in (snap.geo, snap.other):
            if curve is None or curve in new or on(curve):
                continue
            add.append(Sketcher.Constraint("PointOnObject", key[0], key[1], curve))
        return add, set()

    # -- for tests and diagnostics ------------------------------------------------------
    def state(self):
        return {
            "last": self.last,
            "kind": self.kind,
            "step": self.last_step,
            "acquired": list(self.acquired),
            "tool_points": list(self.tool_points),
            "placed": list(self.placed),
            "overlay": self.overlay.drawn(),
            "arc": self.arc.state,
        }


class TangentArc:
    """Fusion's Line tool gesture: press on the start of the line being drawn (the end
    of the last curve) and drag: an arc tangent to that curve follows the pointer;
    release places its end and the chain goes on from there. A press that moves less
    than DragPixels is a click, which FreeCAD alone ignores at that spot too (a line of
    zero length). FreeCAD never sees the press, the drag or the release: its own line
    preview stays at the start, and the line tool is restarted from the arc's end."""

    def __init__(self, infer):
        self.infer = infer
        self.state = None  # None, "armed" (pressed on the start), "dragging"
        self.press = None  # widget position of the press
        self.start = None  # the joint (sketch point)
        self.tangent = None  # unit direction the chain leaves the joint in
        self.prev = None  # (geo, pos) of the previous curve's end at the joint
        self.arc = None  # core.Arc being previewed
        self.end = None  # where its free end is
        self.end_key = None  # a sketch vertex the free end snapped to
        self.guides = []
        self.last_raw = None  # the pointer at the event before
        self.held = (None, None, None)  # what its end sat on there: point, Result, grid lines

    def reset(self):
        was = self.state
        self.state = None
        self.press = self.start = self.tangent = self.prev = None
        self.arc = self.end = self.end_key = self.last_raw = None
        self.guides = []
        self.held = (None, None, None)
        if was is not None:
            self.infer.overlay.clear()

    def handle(self, obj, event, ctrl, start):
        """True when the event belongs to the gesture (swallowed). `start` is the
        first point of the line being drawn (None before the first click)."""
        kind = event.type()
        infer = self.infer
        if self.state is None:
            if kind not in PRESSES or start is None or not setting("TangentArc"):
                return False
            view = _ViewMap(infer.session, obj, event.position())
            if not view.ok or core.dist(view.raw, start) > snap_pixels(view.ratio) * view.px:
                return False
            # the preview's start is single precision: take the sketch point it is on
            verts = infer._geometry()[0]
            hit = core.nearest_vertex(start, verts, max(1e-6, 0.05 * view.px))
            if hit is None:
                return False  # no curve ends here: nothing to be tangent to
            start = hit[1]
            chain = self._chain(start, max(1e-6, 0.05 * view.px))
            if chain is None:
                return False
            self.tangent, self.prev = chain
            self.state, self.press, self.start = "armed", event.position(), start
            return True
        if kind == QtCore.QEvent.MouseMove:
            if not (event.buttons() & QtCore.Qt.LeftButton):
                self.reset()  # the button went up elsewhere
                return False
            if self.state == "armed":
                if (event.position() - self.press).manhattanLength() < setting("DragPixels"):
                    return True
                self.state = "dragging"
            try:
                self._preview(obj, event, ctrl)
            except Exception as exc:
                warn("tangent arc: %s" % exc)
            return True
        if kind == QtCore.QEvent.MouseButtonRelease:
            dragging = self.state == "dragging"
            if dragging:
                try:
                    self._preview(obj, event, ctrl)
                except Exception as exc:
                    warn("tangent arc: %s" % exc)
            arc, prev, end_key, guides = self.arc, self.prev, self.end_key, self.guides
            self.reset()
            if dragging and arc is not None:
                try:
                    self._place(arc, prev, end_key, guides)
                except Exception as exc:
                    warn("tangent arc: %s" % exc)
            return True
        return kind in PRESSES  # another press while armed: ours too

    def _chain(self, start, eps):
        """(unit tangent, (geo, pos)) of the curve the chain arrived at `start` by."""
        sketch = self.infer.session.sketch
        curves = []
        for i, geo in reversed(list(enumerate(sketch.Geometry))):
            if geo.TypeId == "Part::GeomLineSegment":
                curves.append(("line", i, _xy(geo.StartPoint), _xy(geo.EndPoint)))
            elif geo.TypeId == "Part::GeomArcOfCircle":
                curves.append(("arc", i, _xy(geo.Center), _xy(geo.StartPoint), _xy(geo.EndPoint)))
        return core.chain_tangent(start, curves, eps)

    def _preview(self, obj, event, ctrl):
        infer = self.infer
        view = _ViewMap(infer.session, obj, event.position())
        if not view.ok:
            return
        self.end, self.end_key, self.guides = self._end(view, ctrl)
        opt_min = core.Options().min_len_px * view.px
        self.arc = core.tangent_arc(self.start, self.tangent, self.end, opt_min)
        marks, guides = [], [(g.anchor, self.end) for g in self.guides]
        if self.arc is not None:
            away = core.unit(core.sub(self.start, self.arc.centre))
            marks += core.tangent_mark(self.start, self.tangent, away, 6 * view.px)
        infer.overlay.show_arc(self.arc, guides, marks)

    def _end(self, view, ctrl):
        """Where the arc's free end goes: the pointer (Ctrl), a sketch point under it,
        a guide crossing, or the grid."""
        infer = self.infer
        raw = view.raw
        pick = snap_pixels(view.ratio) * view.px
        # (the VR laser at rest holds what the end sat on, as every other point does: _plan)
        hold = pointer.in_event() and not core.moving_on(raw, self.last_raw, pick)
        held_key, held_result, held_grid = self.held if hold else (None, None, None)
        self.last_raw, self.held = raw, (None, None, None)
        if ctrl and setting("CtrlFree"):
            return raw, None, []
        verts, _curves, _lines, keyed = infer._geometry()
        hit = core.nearest_vertex(raw, verts, pick)
        if hit is None and held_key in keyed:
            if core.dist(raw, keyed[held_key]) <= core.RELEASE * pick:
                hit = (held_key, keyed[held_key])
        if hit is not None and core.dist(hit[1], self.start) > pick:
            self.held = (hit[0], None, None)
            return hit[1], hit[0], []
        opt = core.Options(
            guide_px=setting("GuidePixels"),
            pick_px=_pick_pixels(view.ratio),
            grid=_grid_size(infer.session),
            grid_reach=grid_reach(view.px),
        )
        reach = opt.grid_reach
        margin = core.grid_hold_margin(opt.grid, reach, pick)
        opt.held, opt.held_grid, opt.held_margin = held_result, held_grid, margin
        keys = list(infer.tool_points) + [k for k in infer.acquired if k not in infer.tool_points]
        acquired = [(k, keyed[k]) for k in keys if k in keyed]
        result = core.infer(raw, None, acquired, [], [], [], view.px, opt, (), [self.start])
        if result is not None and result.guides:
            self.held = (None, result, infer._grid_lines(result, view, opt.grid))
            return result.point, None, list(result.guides)
        free = core.grid_held(raw, held_grid, opt.grid, reach, margin)
        if free is None:
            at = [core.grid_snap(raw[i], opt.grid, reach) for i in (0, 1)]
            free = core.Result(tuple(at))
            free.grid = [(i, at[i]) for i in (0, 1) if at[i] != raw[i]]
        self.held = (None, None, free.grid)
        return free.point, None, []

    def _place(self, arc, prev, end_key, guides):
        """Add the arc with its tangency (and the constraints of its free end) in one
        undo step, then go on drawing lines from its free end."""
        import Part
        import Sketcher

        from . import sketch_mode

        infer = self.infer
        session = infer.session
        sketch = session.sketch
        circle = Part.Circle(
            App.Vector(arc.centre[0], arc.centre[1], 0), App.Vector(0, 0, 1), arc.radius
        )
        geo = Part.ArcOfCircle(circle, arc.a1, arc.a2)
        doc = session.doc
        infer._applying = True
        doc.openTransaction(ARC_STEP)
        try:
            index = sketch.addGeometry(geo, sketch_mode.construction_mode())
            # tangent end to end: FreeCAD's tangency at a joint also joins the points
            constraints = [Sketcher.Constraint("Tangent", prev[0], prev[1], index, arc.joint_pos)]
            if end_key is not None:
                constraints.append(
                    Sketcher.Constraint("Coincident", index, arc.free_pos, end_key[0], end_key[1])
                )
            for guide in guides:
                c = infer._alignment((index, arc.free_pos), guide, [index])
                if c is not None:
                    constraints.append(c)
            names = [c.Type for c in explain.add_checked(sketch, constraints)]
        except Exception:
            transactions.close(doc, abort=True)
            infer._applying = False
            raise
        transactions.close(doc)
        infer._applying = False
        infer.seen = sketch.GeometryCount
        infer.invalidate()
        for pos in (1, 2, 3):
            infer.tool_points.append((index, pos))
        log(
            "sketch: tangent arc %d (%s) from the end of curve %d"
            % (index + 1, ", ".join(names), prev[0] + 1)
        )
        free = vertex_point(sketch.Geometry[index], arc.free_pos)
        # a VR pointer's release: the arc's end is clicked later as the laser saw it, not on
        # the desktop's picture (which may not show it); the real mouse: None, nothing changes
        seen = pointer.seen()
        QtCore.QTimer.singleShot(0, lambda: self._go_on(free, seen))

    def _go_on(self, point, seen=None):
        """The line tool starts again from the arc's free end (FreeCAD's line tool is
        still waiting for the old line's end: restarting it clears that)."""
        session = self.infer.session
        try:
            if session.closed or point is None:
                return
            Gui.runCommand("Sketcher_CreateLine")
            self.infer.line_restarted()
            with pointer.as_seen(seen):
                clicked = session.line._click_at(App.Vector(point[0], point[1], 0))
            if clicked:
                # the chain's point, for a press there before any move (no preview then)
                self.infer.last_start = (point[0], point[1])
                if session.line.active:
                    # ...and the point Fission 180's chain goes on from: a double-click
                    # there ends the chain, the floating check stands beside it (it was
                    # left on the end of the line before the arc)
                    session.line.current = App.Vector(point[0], point[1], 0)
            else:
                from . import commands

                commands.tell(tr("Line: click the end of the arc to go on from it."))
        except Exception as exc:
            warn("tangent arc: %s" % exc)


def diagonal_constraint(geo, index):
    """The Angle constraint that holds line `index` (its geometry `geo`) at the multiple
    of 45 degrees it was drawn at, measured from the sketch's X axis (FreeCAD's angle of
    a single line), or None."""
    import Sketcher

    try:
        d = core.sub(_xy(geo.EndPoint), _xy(geo.StartPoint))
        return Sketcher.Constraint("Angle", index, core.diagonal_angle(d))
    except Exception:
        return None


def describe(i, geo):
    """A sketch curve as sketch_infer_core.snap_points takes it ((kind, geo, ...)), or None
    for a curve without snap points."""
    kind = geo.TypeId
    try:
        if kind == "Part::GeomPoint":
            return ("point", i, (geo.X, geo.Y))
        if kind == "Part::GeomLineSegment":
            return ("line", i, _xy(geo.StartPoint), _xy(geo.EndPoint))
        if kind == "Part::GeomCircle":
            return ("circle", i, _xy(geo.Center), geo.Radius)
        if kind == "Part::GeomArcOfCircle":
            mid = geo.value(0.5 * (geo.FirstParameter + geo.LastParameter))
            return (
                "arc",
                i,
                _xy(geo.Center),
                geo.Radius,
                _xy(geo.StartPoint),
                _xy(geo.EndPoint),
                _xy(mid),
            )
        if kind == "Part::GeomEllipse":
            return ("ellipse", i, _xy(geo.Center))
        if kind in (
            "Part::GeomArcOfEllipse",
            "Part::GeomArcOfHyperbola",
            "Part::GeomArcOfParabola",
        ):
            return ("conic_arc", i, _xy(geo.Center), _xy(geo.StartPoint), _xy(geo.EndPoint))
        if kind == "Part::GeomBSplineCurve":
            return ("spline", i, _xy(geo.StartPoint), _xy(geo.EndPoint))
    except Exception:
        return None
    return None


def _type_of(sketch, geo):
    """The TypeId of sketch curve `geo` (projected ones from -3), or ""."""
    try:
        if geo >= 0:
            return sketch.Geometry[geo].TypeId
        return list(sketch.ExternalGeo)[-geo - 1].TypeId
    except Exception:
        return ""


def _point_at(sketch, key, point, eps=1e-6):
    """Sketch point `key` (geo, pos) lies at `point`."""
    try:
        p = sketch.getPoint(key[0], key[1])
        return core.dist((p.x, p.y), point) <= eps
    except Exception:
        return False


def _point_on(sketch, key, curve):
    """The point `key` (geo, pos) is already kept on `curve` (a PointOnObject)."""
    return any(
        c.Type == "PointOnObject" and (c.First, c.FirstPos) == tuple(key) and c.Second == curve
        for c in sketch.Constraints
    )


def _guide_now_the_line(sketch, key, snap, new):
    """(constraints to add, indices to drop) when the end `key` (geo, pos) of a new line is
    joined to the point `snap`, and an older guide constraint already holds the line's
    other end level or upright with that point (a point placed on a guide from the
    chain's first point: Vertical between the two). With the line between them that
    guide is the line's own Horizontal / Vertical: kept as both, the closing Coincident
    is redundant and was dropped, and the outline stayed open (the book's Saturn V fin,
    wave 7 replay). The point-to-point guide goes; the line gets the same constraint."""
    import Sketcher

    try:
        geo, pos = key
        if geo not in new or snap.key is None:
            return [], set()
        g = sketch.Geometry[geo]
        if g.TypeId != "Part::GeomLineSegment":
            return [], set()
        other = (geo, 1 if pos == 2 else 2)
        cons = sketch.Constraints
        # the points the line's other end is joined to (the previous line's end)
        ends = {other}
        for c in cons:
            if c.Type != "Coincident":
                continue
            a, b = (c.First, c.FirstPos), (c.Second, c.SecondPos)
            if a == other:
                ends.add(b)
            elif b == other:
                ends.add(a)
        drops, adds = set(), []
        for i, c in enumerate(cons):
            if c.Type not in ("Horizontal", "Vertical") or c.Second < 0 or c.SecondPos == 0:
                continue
            pair = {(c.First, c.FirstPos), (c.Second, c.SecondPos)}
            if snap.key in pair and pair & ends and len(pair) == 2:
                drops.add(i)
                if not _has(sketch, c.Type, geo):
                    adds.append(Sketcher.Constraint(c.Type, geo))
        return adds, drops
    except Exception as exc:
        warn("sketch inference: %s" % exc)
        return [], set()


def _has(sketch, name, index):
    return any(c.Type == name and c.First == index and c.Second < -1999 for c in sketch.Constraints)


def _add_geometry(verts, curves, lines, i, geo, construction):
    """Points and curves of one sketch geometry for the snapping lists."""
    kind = geo.TypeId
    if kind == "Part::GeomLineSegment":
        a, b = _xy(geo.StartPoint), _xy(geo.EndPoint)
        verts += [((i, 1), a), ((i, 2), b)]
        curves.append(("seg", a, b))
        if not construction:
            lines.append((i, a, b))
    elif kind == "Part::GeomPoint":
        verts.append(((i, 1), (geo.X, geo.Y)))
    elif kind == "Part::GeomCircle":
        verts.append(((i, 3), _xy(geo.Center)))
        curves.append(("circle", _xy(geo.Center), geo.Radius))
    else:
        if hasattr(geo, "StartPoint") and kind != "Part::GeomEllipse":
            verts += [((i, 1), _xy(geo.StartPoint)), ((i, 2), _xy(geo.EndPoint))]
        if hasattr(geo, "Center"):
            verts.append(((i, 3), _xy(geo.Center)))
        circle = None
        if kind == "Part::GeomArcOfCircle":
            circle = ("circle", _xy(geo.Center), geo.Radius)
        try:
            curves.append(core.poly([_xy(p) for p in geo.discretize(48)], circle))
        except Exception:
            pass


def _pick_pixels(ratio=1.0):
    """How far (screen pixels) FreeCAD's own pick reaches: its PickRadius counts device
    pixels, so on a screen scaled to 150 % its 5 pixels are 3.3 of the pixels Qt reports
    (Fission 180 took 5 and left the snap to FreeCAD between the two: a line ended a hair
    off the corner)."""
    try:
        radius = max(5.0, float(App.ParamGet(VIEW).GetFloat("PickRadius", 5.0)))
    except Exception:
        radius = 5.0
    return radius / ratio if ratio and ratio > 0 else radius


def snap_pixels(ratio=1.0):
    """How close (screen pixels) the pointer must be to a snap point: SnapPixels, and never
    less than FreeCAD's own reach (_pick_pixels)."""
    try:
        wanted = float(setting("SnapPixels"))
    except Exception:
        wanted = 8.0
    return max(wanted, _pick_pixels(ratio))


def grid_reach(px):
    """How far (mm) a grid line pulls a coordinate onto it at `px` mm per screen pixel:
    GridSnapPixels on the screen; None for FreeCAD's rule alone (a fifth of the
    spacing)."""
    try:
        if setting("GridSnapFull"):
            return core.FULL
    except Exception:
        pass
    try:
        pixels = float(setting("GridSnapPixels"))
    except Exception:
        pixels = 8.0
    if pixels <= 0 or not px:
        return None
    return pixels * px


def _grid_size(session):
    """FreeCAD's grid spacing (mm) when its grid snap is on, else None. FreeCAD keeps
    the spacing it uses in C++; this is the same sum (ViewProviderGridExtension:
    computeGridSize: the adaptive grid grows by 10 as the view zooms out)."""
    import math

    try:
        snap = App.ParamGet(SNAP)
        if not (snap.GetBool("Snap", True) and snap.GetBool("SnapToGrid", False)):
            return None
        vp = session.sketch.ViewObject
        size = float(vp.GridSize.Value) if hasattr(vp.GridSize, "Value") else float(vp.GridSize)
        if size <= 0:
            return None
        if not vp.GridAuto:
            return size
        drawn = pointer.grid_step()
        if drawn:  # (VR: the lines drawn; the view's camera is the laser's now, vr_grid.py)
            return drawn
        view = session.view
        width_px, height_px = view.getSize()
        if width_px <= 0 or height_px <= 0:
            return size
        camera = view.getCameraNode()
        if view.getCameraType() == "Orthographic":
            height = camera.height.getValue()
        else:
            height = math.tan(camera.heightAngle.getValue() / 2.0) * 2.0
            height *= camera.focalDistance.getValue()
        width = height
        aspect = float(width_px) / float(height_px)
        if aspect > 1.0:
            width *= aspect
        else:
            height *= aspect
        general = App.ParamGet(SKETCHER_GENERAL)
        threshold = max(1, general.GetInt("GridSizePixelThreshold", 15))
        sub = general.GetInt("GridNumberSubdivision", 10)
        sub = 10 if sub <= 1 else sub
        count = int(max(width_px, height_px) / threshold)
        if count <= 0:
            return size
        exponent = 1 + math.floor(math.log(max(width, height) / count / size) / math.log(sub))
        return size * sub**exponent
    except Exception:
        return None


def _snapshot(sketch):
    """{geometry id: (type, points)} of the sketch's curves (_restore_moves)."""
    out = {}
    try:
        for facade in sketch.GeometryFacadeList:
            out[facade.Id] = _points_of(facade.Geometry)
    except Exception:
        return {}
    return out


def _points_of(g):
    """(type, [(pos, (x, y))]) of a line's ends, an arc's centre and ends, a circle's centre
    and a point on its rim (pos 0: the rim)."""
    t = g.TypeId
    if t == "Part::GeomLineSegment":
        return t, [(1, _xy(g.StartPoint)), (2, _xy(g.EndPoint))]
    if t == "Part::GeomArcOfCircle":
        return t, [(3, _xy(g.Center)), (1, _xy(g.StartPoint)), (2, _xy(g.EndPoint))]
    if t == "Part::GeomCircle":
        return t, [(3, _xy(g.Center)), (0, (g.Center.x + g.Radius, g.Center.y))]
    if t == "Part::GeomPoint":
        return t, [(1, (g.X, g.Y))]
    return t, []


def _restore_moves(sketch, before, skip, only=None):
    """((geo, pos), point) moves that put curves back where they were in `before`
    (_snapshot): the `only` ones (whether they moved yet or not), else those that moved;
    never the `skip` ones nor unseen helpers."""
    if not before:
        return []
    from . import sketch_helpers

    hidden = sketch_helpers.hidden(sketch)
    moves = []
    try:
        for i, facade in enumerate(sketch.GeometryFacadeList):
            if i in skip or i in hidden or facade.Id not in before:
                continue
            if only is not None and i not in only:
                continue
            kind, old = before[facade.Id]
            now_kind, now = _points_of(facade.Geometry)
            if kind != now_kind or not old:
                continue
            if only is None and all(core.dist(a[1], b[1]) <= 1e-9 for a, b in zip(old, now)):
                continue
            moves += [((i, pos), point) for pos, point in old]
    except Exception:
        return []
    return moves


class _ViewMap:
    """Screen pixel <-> sketch point near the pointer, computed the way FreeCAD's mouse
    handling does it (Quarter: y from the bottom, minus one; times the pixel ratio)."""

    def __init__(self, session, gl, position):
        from .profile_pick import ray_plane

        self.ok = False
        self.gl = gl
        self.ratio = gl.devicePixelRatioF()
        self.height = gl.height()
        sketch = session.sketch
        placement = sketch.getGlobalPlacement()
        self.inverse = placement.inverse()
        self.base = placement.Base
        self.normal = placement.Rotation.multVec(App.Vector(0, 0, 1))
        self.view = session.view
        self._ray_plane = ray_plane
        x, y = round(position.x()), round(position.y())
        self.coin = self._coin(x, y)
        p0 = self._to_sketch(self.coin)
        px = self._to_sketch((self.coin[0] + 1, self.coin[1]))
        py = self._to_sketch((self.coin[0], self.coin[1] + 1))
        if p0 is None or px is None or py is None:
            return
        self.p0 = p0
        self.ex = core.sub(px, p0)  # sketch step for one device pixel right
        self.ey = core.sub(py, p0)  # ... and one device pixel up
        self.px = core.length(self.ex) * self.ratio  # mm per screen (logical) pixel
        self.raw = p0
        self.ok = self.px > 0

    def _coin(self, x, y):
        return (int(x * self.ratio), int((self.height - y - 1) * self.ratio))

    def _to_sketch(self, coin):
        hit = self._ray_plane(self.view, coin, self.base, self.normal)
        if hit is None:
            return None
        local = self.inverse.multVec(hit[0])
        return (local.x, local.y)

    def _from_coin(self, coin):
        du, dv = coin[0] - self.coin[0], coin[1] - self.coin[1]
        return core.add(self.p0, core.add(core.mul(self.ex, du), core.mul(self.ey, dv)))

    def pixel_for(self, point):
        """The widget pixel (QPointF) whose FreeCAD point is nearest to `point`, or
        None when it is off the view."""
        import math

        a, b = self.ex, self.ey
        det = a[0] * b[1] - a[1] * b[0]
        if abs(det) < 1e-18:
            return None
        r = core.sub(point, self.p0)
        du = (r[0] * b[1] - r[1] * b[0]) / det
        dv = (a[0] * r[1] - a[1] * r[0]) / det
        cx, cy = self.coin[0] + du, self.coin[1] + dv
        x = cx / self.ratio
        y = self.height - 1 - cy / self.ratio
        best = None
        for qx in (math.floor(x), math.ceil(x)):
            for qy in (math.floor(y), math.ceil(y)):
                err = core.dist(self._from_coin(self._coin(qx, qy)), point)
                if best is None or err < best[0]:
                    best = (err, qx, qy)
        _err, qx, qy = best
        if not (0 <= qx < self.gl.width() and 0 <= qy < self.height):
            return None
        spot = _Spot(qx, qy)
        if pointer.in_event():
            off = core.sub(point, self._from_coin(self._coin(qx, qy)))
            spot.nudge = self.inverse.inverse().Rotation.multVec(App.Vector(off[0], off[1], 0.0))
        return spot


class _Spot(QtCore.QPointF):
    """A widget pixel, and for the VR laser how far (design mm, a vector) the point meant is off
    what the pixel shows. A pixel of the laser's camera is over a millimetre at true size: a circle
    on the 30 mm grid line got a radius of 29.39. The camera is moved by that much while FreeCAD
    handles the event (_nudged), so the pixel shows the point meant exactly."""

    nudge = None


@contextlib.contextmanager
def _nudged(view, pos):
    """While the block runs, the VR laser's camera shows the exact point meant at `pos` (_Spot).
    The mouse's pixels are left alone. (vr_pointer holds the camera's notifications during its
    events: nothing redraws, and it puts the camera back.)"""
    nudge = getattr(pos, "nudge", None)
    if nudge is None or not pointer.in_event():
        yield
        return
    node = view.getCameraNode()
    before = node.position.getValue().getValue()
    node.position.setValue(*(b + n for b, n in zip(before, tuple(nudge))))
    try:
        yield
    finally:
        node.position.setValue(*before)


DOT_RIM = "#15181d"  # the snap dot: a white disc with a dark rim (seen on any background)
DOT_FILL = "#ffffff"
DOT_PIXELS = (5.5, 3.5)  # their radii, in screen pixels
# Inside a snap glyph (the middle's triangle, an end's square, a centre's circle) the dot is
# small enough to leave the glyph whole (Luca, 2026-11-09: "the big white dot that you made
# covers the center triangle. Maybe make the white dot a bit smaller")
DOT_PIXELS_IN_GLYPH = (2.4, 1.4)


def _facing_disc(point, radius, facing, n=20):
    """A round dot at the 3D point in the plane of the screen (right, up)."""
    (rx, ry, rz), (ux, uy, uz) = facing
    x0, y0, z0 = point
    out = []
    for i in range(n):
        c, s = math.cos(2 * math.pi * i / n) * radius, math.sin(2 * math.pi * i / n) * radius
        out.append((x0 + c * rx + s * ux, y0 + c * ry + s * uy, z0 + c * rz + s * uz))
    return out


class SnapDot:
    """A dot where the point being placed snaps to something (an end, a middle, a centre,
    a crossing, a curve, a corner): a white disc with a dark rim, a few screen pixels wide
    at any zoom (Luca, 2026-11-02: "there should be a dot at the end of the snap point to
    signify that its snapping"). Coin nodes of our own, in sketch coordinates; the parent
    places them on the sketch and draws them on top."""

    def __init__(self):
        from pivy import coin

        self.root = coin.SoSeparator()
        self.root.setName("Fission180SnapDot")
        model = coin.SoLightModel()
        model.model = coin.SoLightModel.BASE_COLOR
        self.root.addChild(model)
        self.parts = []
        for colour in (DOT_RIM, DOT_FILL):
            sep = coin.SoSeparator()
            col = coin.SoBaseColor()
            col.rgb.setValue(*_rgb(colour))
            coords = coin.SoCoordinate3()
            faces = coin.SoFaceSet()
            for node in (col, coords, faces):
                sep.addChild(node)
            self.root.addChild(sep)
            self.parts.append((coords, faces))
        self.point = None
        self.clear()

    def show(self, point, px, in_glyph=False, facing=None):
        """The dot at sketch point `point`; px: mm per screen pixel there. in_glyph: a snap
        glyph is drawn round the point: the small dot. facing: (right, up), the screen's
        directions in sketch coordinates: a dot at a 3D point (x, y, z) that faces the
        viewer (3D Sketch)."""
        self.small = bool(in_glyph)
        for (coords, faces), radius in zip(
            self.parts, DOT_PIXELS_IN_GLYPH if in_glyph else DOT_PIXELS
        ):
            if facing is None:
                pts = [(x, y, 0.0) for x, y in core.disc(point, radius * px)]
            else:
                pts = _facing_disc(point, radius * px, facing)
            coords.point.setNum(0)
            coords.point.setValues(0, len(pts), pts)
            faces.numVertices.setValues(0, 1, [len(pts)])
        self.point = tuple(point)

    def clear(self):
        for coords, faces in self.parts:
            coords.point.setNum(0)
            faces.numVertices.setNum(0)
        self.point = None


class Overlay:
    """Fission 180's dashed guides, inference marks and the tangent-arc preview, drawn
    over the sketch (Coin nodes of our own under the view's root; never FreeCAD's edit
    nodes)."""

    def __init__(self, session):
        from pivy import coin

        from . import sketch_mode

        self.session = session
        self.attached = False
        self._drawn = {"guides": [], "marks": [], "preview": [], "dot": []}
        self.root = coin.SoAnnotation()  # on top of everything, like Fusion's guides
        self.root.setName("Fission180SketchInference")
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)
        self.transform = coin.SoTransform()
        self.root.addChild(self.transform)
        # the arc being dragged: solid, in the colour of the curves being drawn
        preview = coin.SoSeparator()
        preview_color = coin.SoBaseColor()
        preview_color.rgb.setValue(*_rgb(sketch_mode.look(sketch_mode.BLUE)))
        preview_style = coin.SoDrawStyle()
        preview_style.lineWidth = 2.0
        self.preview_coords = coin.SoCoordinate3()
        self.preview_lines = coin.SoLineSet()
        for node in (preview_color, preview_style, self.preview_coords, self.preview_lines):
            preview.addChild(node)
        self.root.addChild(preview)
        color = coin.SoBaseColor()
        color.rgb.setValue(*_rgb(GUIDE_COLOR))
        self.root.addChild(color)
        dashed = coin.SoSeparator()
        style = coin.SoDrawStyle()
        style.lineWidth = 1.5
        style.linePattern.setValue(0xF0F0)
        self.guide_coords = coin.SoCoordinate3()
        self.guide_lines = coin.SoLineSet()
        for node in (style, self.guide_coords, self.guide_lines):
            dashed.addChild(node)
        self.root.addChild(dashed)
        solid = coin.SoSeparator()
        mark_style = coin.SoDrawStyle()
        mark_style.lineWidth = 2.0
        self.mark_coords = coin.SoCoordinate3()
        self.mark_lines = coin.SoLineSet()
        for node in (mark_style, self.mark_coords, self.mark_lines):
            solid.addChild(node)
        self.root.addChild(solid)
        self.dot = SnapDot()  # last: on top of the marks
        self.root.addChild(self.dot.root)
        self.clear()

    def _attach(self):
        if self.attached:
            return
        self.session.view.getSceneGraph().addChild(self.root)
        self.attached = True

    def show(self, result, px):
        guides = [(g.anchor, result.point) for g in result.guides]
        marks = []
        if result.kind == core.PERPENDICULAR and result.corner and result.along:
            d = result.direction
            u = d if not result.on_line else (-d[0], -d[1])
            marks.append(core.right_angle_mark(result.corner, u, result.along, 10 * px))
        elif result.kind == core.PARALLEL and result.start is not None:
            marks += core.parallel_mark(result.start, result.point, 6 * px)
        elif result.kind == core.HORIZONTAL and result.start is not None:
            marks += core.level_mark(result.start, result.point, 6 * px)
        elif result.kind == core.VERTICAL and result.start is not None:
            marks += core.upright_mark(result.start, result.point, 6 * px)
        elif result.kind == core.DIAGONAL and result.start is not None:
            marks += core.diagonal_mark(result.start, result.point, 6 * px)
        if result.snap is not None:
            # what the point sits on: an end (square), a middle (triangle), a centre
            # (circle and dot), a quadrant (diamond), a crossing (X)
            marks += core.snap_mark(result.snap, 6 * px)
        self._draw(guides, marks, [])
        if result.snap is not None or result.on_line or result.on_curve is not None:
            self._dot(result.point, px, in_glyph=result.snap is not None)

    def show_dot(self, point, px):
        """Only the snap dot: FreeCAD snaps the point itself (onto a curve or a point
        under the pointer), Fission 180 shows where."""
        self._draw([], [], [])
        self._dot(point, px)

    def _dot(self, point, px, in_glyph=False):
        self.dot.show(point, px, in_glyph)
        self._drawn["dot"] = [tuple(point)]

    def show_arc(self, arc, guides, marks):
        """The tangent arc being dragged (None: no arc, the pointer is straight ahead),
        with the guides and marks of its free end."""
        preview = [arc.points()] if arc is not None else []
        self._draw(guides, marks, preview)

    def _draw(self, guides, marks, preview):
        placement = self.session.sketch.getGlobalPlacement()
        self.transform.translation.setValue(*placement.Base)
        self.transform.rotation.setValue(*placement.Rotation.Q)
        self._set(self.guide_coords, self.guide_lines, guides)
        self._set(self.mark_coords, self.mark_lines, marks)
        self._set(self.preview_coords, self.preview_lines, preview)
        self.dot.clear()
        self._drawn = {"guides": guides, "marks": marks, "preview": preview, "dot": []}
        self._attach()

    def _set(self, coords, lineset, polylines):
        points, counts = [], []
        for poly in polylines:
            points += [(p[0], p[1], 0.0) for p in poly]
            counts.append(len(poly))
        coords.point.setNum(0)
        lineset.numVertices.setNum(0)
        if points:
            coords.point.setValues(0, len(points), points)
            lineset.numVertices.setValues(0, len(counts), counts)

    def clear(self):
        if not any(self._drawn.values()) and self.attached:
            return
        self._set(self.guide_coords, self.guide_lines, [])
        self._set(self.mark_coords, self.mark_lines, [])
        self._set(self.preview_coords, self.preview_lines, [])
        self.dot.clear()
        self._drawn = {"guides": [], "marks": [], "preview": [], "dot": []}

    def drawn(self):
        return {key: list(value) for key, value in self._drawn.items()}

    def remove(self):
        try:
            if self.attached:
                self.session.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass
        self.attached = False
