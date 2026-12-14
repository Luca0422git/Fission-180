# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Line (L): lines joined end to end, with the length and angle typed while
drawing.

FreeCAD has two line tools: the old polyline (joins lines, but takes no typed values)
and the new line tool (on-screen Length and Angle fields: type 50, Tab, 30, Enter,
which also adds the dimension, like Fusion) that draws one line per two clicks. Fission 180
runs the new tool and joins the lines itself: when a line has been added, the next one
starts at its end (the end point is clicked for you, so FreeCAD makes the two ends
coincident as if you had clicked it).

Ending a chain, as in Fusion (Autodesk's sketch basics course and help, forum answers):
clicking the first point of the chain closes the shape; a line that ends on existing
geometry (a point or a curve, the origin or an axis) ends the chain too; a double-click
on the point the chain goes on from ends it (break_chain). In each case the Line tool
stays on, waiting for a new first point. Esc, Enter with nothing typed, and OK / Cancel
in the right-click menu stop the tool (sketch_mode.SketchSession.finish_tool / escape).

The click is sent from a Qt timer after FreeCAD has finished adding the line (never from
inside FreeCAD's own click handling).
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import log, warn
from .compat import QtCore, QtGui, QtWidgets
from . import pointer

COMMAND = "Sketcher_CreateLine"
TOLERANCE = 1e-6


class LineChain:
    """One per sketch session; active while Fission 180's Line tool runs."""

    def __init__(self, session):
        self.session = session
        self.active = False
        self.chain_start = None  # sketch point where the current chain began
        self.current = None  # sketch point the chain goes on from (the last line's end)
        self.seen = 0  # geometry count already looked at

    def start(self):
        sketch = self.session.sketch
        self.active = True
        self.chain_start = None
        self.current = None
        self.seen = sketch.GeometryCount
        if self.session.infer is not None:
            # L again halfway through a line: the old start must not pull the new one
            self.session.infer.reset()
        Gui.runCommand(COMMAND)

    def stop(self):
        self.active = False
        self.chain_start = None
        self.current = None

    def break_chain(self):
        """Fusion: a double-click on the end of the line being drawn ends the chain; the
        Line tool stays on, waiting for a new first point. FreeCAD's tool is stopped (it
        was waiting for the second point of a line from that end) and started afresh."""
        if not self.active or self.session.closed:
            return False
        self.chain_start = None
        self.current = None
        try:
            Gui.runCommand("Sketcher_StopOperation")
        except Exception as exc:
            warn("line: %s" % exc)
        try:
            self.seen = self.session.sketch.GeometryCount
            if self.session.infer is not None:
                self.session.infer.reset()  # the chain's record goes with it
            Gui.runCommand(COMMAND)
        except Exception as exc:
            warn("line: %s" % exc)
            self.active = False
            return False
        log("line: chain ended; the next click starts a new one")
        return True

    def at_current(self, pos, pixels=8):
        """True when the widget pixel `pos` is on the point the chain goes on from."""
        if not self.active or self.current is None:
            return False
        try:
            at = self._pixel(self.current)
            return at is not None and (at - QtCore.QPointF(pos)).manhattanLength() <= pixels
        except Exception:
            return False

    def _tool_running(self):
        """The line tool is still the active tool: it was the last command started and
        FreeCAD's drawing cursor is still on the 3D view."""
        from . import commands, recent

        last = recent.last()
        # (wave 7, replay-b) X (construction) inside the Line tool keeps it going, as in
        # Fusion: the book's Tensegrity draws its guides with L, X; the chain stopped after
        # the first line because X was the last command run
        if (
            last is not None
            and last[0] not in ("Fission180_SketchLine", COMMAND)
            and last[0] not in commands.KEEPS_SKETCH_TOOL
        ):
            return False
        try:
            return self.session.drawing_cursor()
        except Exception:
            return False

    def committed(self):
        """Something was committed in the sketch (FreeCAD's document signal): look at it
        later, from a timer. A click of the VR pointer committed it: the chain goes on as
        the pointer saw it (pointer.seen: its camera and spot), not on the desktop's
        picture, which may not even show the line's end."""
        if self.active:
            seen = pointer.seen()
            QtCore.QTimer.singleShot(0, lambda: self._continue(seen))

    def _continue(self, seen=None):
        if not self.active or self.session.closed:
            return
        try:
            sketch = self.session.sketch
            count = sketch.GeometryCount  # (the count alone: no copy of every curve)
            if count < self.seen:  # undone
                self.seen = count
                self.chain_start = None
                if self.session.infer is not None:
                    # FreeCAD's tool still holds the point it was started on (gone
                    # now): started again, else the next line is joined to itself
                    self.session.infer.line_undone()
                return
            if count == self.seen:
                return
            new = list(range(self.seen, count))
            self.seen = count
            if not self._tool_running():
                self.stop()
                return
            geometry = sketch.Geometry  # (read once: each read copies every curve)
            lines = [i for i in new if geometry[i].TypeId == "Part::GeomLineSegment"]
            if len(lines) != 1 or len(new) != 1:
                return  # not a single line from the tool (a pattern, a paste...)
            line = geometry[lines[0]]
            if self.chain_start is None:
                self.chain_start = App.Vector(line.StartPoint)
            end = App.Vector(line.EndPoint)
            if (end - self.chain_start).Length <= TOLERANCE:
                # back on the first point: the shape is closed; the next click starts anew
                self.chain_start = None
                self.current = None
                return
            if _ends_on_geometry(sketch, lines[0]):
                # Fusion: a line that ends on existing geometry (a point, a curve, the
                # origin or an axis) ends the chain; the next click starts a new one
                self.chain_start = None
                self.current = None
                log("line: ended on existing geometry; the next click starts a new chain")
                from . import commands

                # said, not silent: the rubber band is gone and the next click starts
                # a line somewhere else (the book parity report took it for a failure)
                commands.tell(
                    "Line: this chain ends on the geometry it met. Click to start the next line."
                )
                return
            # (the real mouse: seen is None and nothing changes)
            with pointer.as_seen(seen):
                clicked = self._click_at(end)
            if clicked:
                self.current = end
                if self.session.infer is not None:
                    # the chain's point, for a press-and-drag there before any move
                    # (FreeCAD previews nothing then): the tangent arc
                    self.session.infer.last_start = (end.x, end.y)
            else:
                self.chain_start = None
                self.current = None
                from . import commands

                commands.tell("Line: click the end of the last line to go on from it.")
        except Exception as exc:
            warn("line: %s" % exc)

    def _pixel(self, sketch_point):
        """The widget pixel (QPointF) of a sketch point, or None when it is off the view."""
        session = self.session
        gl = session.gl
        if gl is None:
            return None
        world = session.sketch.getGlobalPlacement().multVec(sketch_point)
        x, y = session.view.getPointOnViewport(world)
        ratio = gl.devicePixelRatioF()
        pos = QtCore.QPointF(round(x / ratio), round(gl.height() - y / ratio))
        if not (0 <= pos.x() < gl.width() and 0 <= pos.y() < gl.height()):
            return None
        return pos

    def _click_at(self, sketch_point):
        """Click the sketch point on the 3D view (and put the pointer back where the hand
        is). False when that point is not on the screen."""
        session = self.session
        gl = session.gl
        pos = self._pixel(sketch_point)
        if gl is None or pos is None:
            return False
        infer = self.session.infer
        if infer is not None:
            # the pixels tried and clicked here are this chain's own: the snapping must
            # not move them onto the point (on a tilted view the point's own pixel can
            # light up the line through it: _aim_at_vertex looks for one that lights the
            # point)
            infer.aiming = True
        try:
            return self._send_click(gl, pos)
        finally:
            if infer is not None:
                infer.aiming = False

    def _send_click(self, gl, pos):
        pos = self._aim_at_vertex(pos)
        hand = gl.mapFromGlobal(pointer.global_pos())
        left, none = QtCore.Qt.LeftButton, QtCore.Qt.NoButton
        mods = QtCore.Qt.NoModifier
        for kind, button, buttons, at in (
            (QtCore.QEvent.MouseMove, none, none, pos),
            (QtCore.QEvent.MouseButtonPress, left, left, pos),
            (QtCore.QEvent.MouseButtonRelease, left, none, pos),
        ):
            event = QtGui.QMouseEvent(
                kind, at, QtCore.QPointF(gl.mapToGlobal(at.toPoint())), button, buttons, mods
            )
            QtWidgets.QApplication.sendEvent(gl, event)
        if gl.rect().contains(hand) and (QtCore.QPointF(hand) - pos).manhattanLength() > 2:
            back = QtCore.QPointF(hand)
            event = QtGui.QMouseEvent(
                QtCore.QEvent.MouseMove,
                back,
                QtCore.QPointF(gl.mapToGlobal(hand)),
                none,
                none,
                mods,
            )
            QtWidgets.QApplication.sendEvent(gl, event)
        log("line: next line from the end of the last one")
        return True

    def _aim_at_vertex(self, pos):
        """FreeCAD's click takes what its last mouse move found under the pixel: on a
        tilted view (a sketch on a turned plane) the point's own pixel can find the
        line through it instead, and the next line then only sits on that line, a bit
        short of its end. The pointer is moved over the pixels around (within 3) until
        FreeCAD lights up a point; that pixel is clicked. Else the pixel itself."""
        session = self.session
        gl = session.gl
        sketch = session.sketch
        none = QtCore.Qt.NoButton

        def point_lit():
            pre = Gui.Selection.getPreselection()
            if getattr(pre, "Object", None) is not sketch:
                return False
            names = getattr(pre, "SubElementNames", None) or ()
            return any(n.rsplit(".", 1)[-1].startswith("Vertex") for n in names)

        try:
            for radius in range(0, 4):
                for dx in range(-radius, radius + 1):
                    for dy in range(-radius, radius + 1):
                        if max(abs(dx), abs(dy)) != radius:
                            continue
                        at = QtCore.QPointF(pos.x() + dx, pos.y() + dy)
                        event = QtGui.QMouseEvent(
                            QtCore.QEvent.MouseMove,
                            at,
                            QtCore.QPointF(gl.mapToGlobal(at.toPoint())),
                            none,
                            none,
                            QtCore.Qt.NoModifier,
                        )
                        QtWidgets.QApplication.sendEvent(gl, event)
                        if point_lit():
                            return at
        except Exception as exc:
            warn("line: %s" % exc)
        return pos


def _ends_on_geometry(sketch, index):
    """True when the end of line `index` landed on existing sketch geometry: FreeCAD then
    made it coincident with another curve's point or put it on a curve. The origin and the
    axes (FreeCAD's geometry -1 and -2) do not count: a line drawn along the X axis gets a
    point-on-object there and must still go on. A line of the chain joined to the previous
    one is coincident at its start, not its end, so a chain going on does not count.

    A line that ends ON the origin goes on whatever else sits there: the book's Tensegrity
    Tower draws its guides "from the top-left corner through the origin to the top-right
    corner" with the hexagon's centre on the origin (FreeCAD joined the end to that centre,
    not to the origin, and the chain ended: replay-b, wave 7)."""
    try:
        end = sketch.Geometry[index].EndPoint
        if abs(end.x) <= 1e-7 and abs(end.y) <= 1e-7:
            return False
        for c in sketch.Constraints:
            if c.Type not in ("Coincident", "PointOnObject"):
                continue
            if c.First == index and c.FirstPos == 2 and c.Second not in (index, -1, -2):
                return True
            if c.Second == index and c.SecondPos == 2 and c.First not in (index, -1, -2):
                return True
    except Exception:
        return False
    return False
