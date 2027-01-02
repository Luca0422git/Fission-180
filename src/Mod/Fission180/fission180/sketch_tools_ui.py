# SPDX-License-Identifier: LGPL-2.1-or-later
"""SKETCH tab commands that FreeCAD's Sketcher does not do the Fusion way.

- Finish Sketch: always closes the sketch, also with a drawing tool running.
- Circumscribed / Inscribed Polygon: 6 sides, no "how many sides?" pop-up; the
  number of sides is changed in the panel on the right (or U / J) while drawing.
- Include 3D Geometry: brings edges, corners and faces (their edges) of the part into the
  sketch as reference curves, at their place in space (Fusion): what lies in the sketch
  plane through FreeCAD's tool, as before (the sketch's own reference curves); a click on
  something that leaves the plane is taken before FreeCAD's tool sees it (it would flatten
  it) and kept where it is, in the sketch's Included Curves (_Include3DClicks,
  sketch_include3d.py). No 3D Sketch box needed; with it, 3D lines snap to their points.
  Origin and construction points and axes are included too (a click on one).
- Break Link (the sketch's right-click menu with projected or included curves selected):
  they become the sketch's own curves where they are (sketch_curve_picks.break_selected).
- Project, Include 3D Geometry and Intersect run FreeCAD's own tools; a small panel at the
  top of the sketch panel says what to click and has Done, which ends the tool (Luca,
  2026-11-10: "there should be a button to finish that operation"). Esc still ends it; the
  panel goes with FreeCAD's tool however it ends.

Every command explains next to the mouse when it cannot start (no sketch open).
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, log, sketch_mode, ui_icon_path, warn
from . import transactions
from .compat import QtCore, QtWidgets
from . import pointer
from .i18n import tfmt, tr, trn


def _in_sketch(title):
    sketch = sketch_mode.editing_sketch()
    if sketch is None:
        commands.tell(
            tr("{command} works inside a sketch: click Create Sketch (or edit a sketch) first.", command=title)
        )
    return sketch


class _SketchCommand:
    title = ""
    tip = ""
    icon = ""
    gives_way = True  # the running tool ends before this command (another tool replaces it)

    def GetResources(self):
        res = {"MenuText": self.title, "ToolTip": self.tip}
        if self.icon:
            res["Pixmap"] = ui_icon_path(self.icon)
        return res

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            session = sketch_mode.current()
            if session is not None and self.gives_way:
                session.give_way()  # the running tool ends, Fission 180's or FreeCAD's
            self.run()
        except Exception as exc:
            warn("%s failed: %s" % (self.title, exc))

    def run(self):
        raise NotImplementedError


class FinishSketch(_SketchCommand):
    title = tr("Finish Sketch")
    tip = tr("Close the sketch and go back to the 3D model (also with a drawing tool running)")
    icon = "finish_sketch"
    # finish_sketch ends the running tool itself, as OK: give_way would drop a spline
    # being drawn (Luca, 2026-11-04: it vanished and left its points behind)
    gives_way = False

    def run(self):
        if not sketch_mode.finish_sketch():
            commands.tell(tr("No sketch is open."))


class SketchLine(_SketchCommand):
    title = tr("Line")
    tip = (
        tr("Lines joined end to end: click point after point, or type the length, Tab, the "
        "angle, Enter. A click on the first point closes the shape; Esc stops (L)")
    )
    icon = "sk_line"

    def run(self):
        if _in_sketch(self.title) is None:
            return
        session = sketch_mode.current()
        if session is None:
            Gui.runCommand("Sketcher_CreateLine")
            return
        from . import sketch3d_ui

        if sketch3d_ui.is_on(session):  # 3D Sketch in the palette: a line in 3D
            sketch3d_ui.run_line(session)
            return
        # Fusion's Line keeps going from the last point and takes typed values: FreeCAD's
        # line tool (length/angle fields) joined end to end by sketch_line.LineChain.
        session.line.start()


class _Polygon(_SketchCommand):
    circumscribed = True

    def run(self):
        if _in_sketch(self.title) is None:
            return
        sketch_mode.start_polygon(self.circumscribed)
        log(
            "%s: click the centre, then %s (6 sides; change them in the panel or U / J)"
            % (self.title, "the middle of an edge" if self.circumscribed else "a corner")
        )


class PolygonCircumscribed(_Polygon):
    title = tr("Circumscribed Polygon")
    tip = (
        tr("Polygon around a circle: click the centre, then the middle of an edge. "
        "6 sides; change the number in the panel on the right or with U / J")
    )
    icon = "sk_poly_circ"
    circumscribed = True


class PolygonInscribed(_Polygon):
    title = tr("Inscribed Polygon")
    tip = (
        tr("Polygon inside a circle: click the centre, then a corner. "
        "6 sides; change the number in the panel on the right or with U / J")
    )
    icon = "sk_poly_insc"
    circumscribed = False


# -- Offset -------------------------------------------------------------------------
def selected_curves(sketch):
    """0-based indices of the sketch's own curves that are selected."""
    ids = []
    for sel in Gui.Selection.getSelectionEx():
        if sel.Object is not sketch:
            continue
        for name in sel.SubElementNames:
            short = name.rsplit(".", 1)[-1]
            if short.startswith("Edge"):
                try:
                    ids.append(int(short[4:]) - 1)
                except ValueError:
                    pass
    return ids


def last_offset():
    """The curves the last Offset worked on (tests and diagnostics). Offset is Fission 180's
    own tool now, with Fusion's OFFSET panel: sketch_offset_tool.py, command in
    sketch_offset_ui.py."""
    from . import sketch_offset_tool

    return sketch_offset_tool.last_offset()


def stop_waiting():
    """Esc, another tool or the sketch closing (sketch_mode, sketch_draw.run): the Done panel
    of FreeCAD's Project / Include / Intersect tool goes (Offset used to wait here)."""
    close_watched()


# -- Done for FreeCAD's own pick tools (Project, Include 3D Geometry, Intersect) ---------------
_WATCHED = {"tool": None}
WATCH_MS = 250  # how often the panel looks whether FreeCAD's tool still runs


class WatchedTool:
    """FreeCAD's own sketch tool seen as a tool with a Done panel (sketch_modify_tools'
    DonePanel): what to click, and Done, which ends FreeCAD's tool as OK in the right-click
    menu does (what was projected stays). The panel goes when FreeCAD's tool ends however it
    ends (Esc, Done, another tool: stop_waiting; a right-click or FreeCAD's own end: its
    pointer on the view changes, looked at every WATCH_MS)."""

    done_text = ""
    done = 0

    def __init__(self, session, title, panel_title, panel_text):
        self.session = session
        self.title = title
        self.panel_title = panel_title
        self.panel_text = panel_text
        self.active = False
        self.panel = None
        self.timer = None
        self.cursor = None
        self.tool_cursor = None  # FreeCAD's tool's own pointer (put back after a pick)
        self.refs = 0  # the sketch's reference curves (ExternalGeo) last seen
        self._took = False  # FreeCAD's tool took a pick since its pointer was last seen
        self._picks = None  # _PickWatch on the view while the panel is up

    def _refs(self):
        try:
            return len(self.session.sketch.ExternalGeo)
        except Exception:
            return self.refs

    def _keep_cursor(self, key):
        """FreeCAD's tool took a pick (a reference curve came in: its handler stays for the
        next one) and left the arrow on the view until the pointer is over something it can
        take: its pointer goes back and True (it still runs). Read as the tool's end, that
        arrow closed the panel and Include 3D Geometry's own clicks, so the next edge off the
        sketch plane went to FreeCAD's tool and came in flattened (found 2026-12-18)."""
        refs = self._refs()
        if refs > self.refs:
            self._took = True
        self.refs = refs
        if key == self.cursor:
            self._took = False
            return False
        if not self._took or key[0] != QtCore.Qt.ArrowCursor or self.tool_cursor is None:
            return False
        self._took = False
        self.session.gl.setCursor(self.tool_cursor)
        self.cursor = self._cursor_key()
        return True

    def _after_pick(self):
        """Just after a click FreeCAD's tool had (a Qt timer: nothing gets out)."""
        try:
            if self.active and not self.session.closed:
                self._keep_cursor(self._cursor_key())
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def _cursor_key(self):
        gl = self.session.gl
        cursor = gl.cursor()
        try:
            return (cursor.shape(), cursor.pixmap().cacheKey())
        except Exception:
            return (cursor.shape(), None)

    def start(self):
        """Shown when FreeCAD's tool runs (its pointer is on the view)."""
        from . import sketch_modify_tools

        if not self.session.tool_running():
            return False
        self.cursor = self._cursor_key()
        try:
            from .compat import QtGui

            self.tool_cursor = QtGui.QCursor(self.session.gl.cursor())
        except Exception:
            self.tool_cursor = None
        self.refs = self._refs()
        self.active = True
        if self.session.gl is not None:
            self._picks = _PickWatch(self.session.gl, self._after_pick)
        self.panel = sketch_modify_tools.done_panel(self)
        self.timer = QtCore.QTimer(self.panel)
        self.timer.setInterval(WATCH_MS)
        self.timer.timeout.connect(self._watch)
        self.timer.start()
        _WATCHED["tool"] = self
        log("%s: Done panel up" % self.title)
        return True

    def _watch(self):
        try:
            if not self.active:
                return
            session = self.session
            if session.closed or sketch_mode.current() is not session:
                self.stop()
                return
            if pointer.buttons() != QtCore.Qt.NoButton:
                return  # panning or orbiting: FreeCAD shows another pointer meanwhile
            key = self._cursor_key()
            if self._keep_cursor(key):
                return  # (FreeCAD's tool took a pick and still runs)
            if key[0] == QtCore.Qt.ForbiddenCursor:
                # (wave 7) FreeCAD's no-entry pointer after a click on something its tool
                # does not take (another body or component: sketch_project_across projects
                # that): the tool still runs
                return
            if not session.tool_running() or key != self.cursor:
                self.stop()  # FreeCAD's tool ended (or another one took the view)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
            self.stop()

    def accept(self):
        """Done: FreeCAD's tool ends; what it made stays."""
        if not self.active:
            return
        self.stop()
        try:
            session = self.session
            if not session.closed and session.tool_running():
                session.finish_tool()
            log("%s: done" % self.title)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def finish(self):
        self.accept()

    def stop(self):
        if not self.active:
            return
        self.active = False
        after, self.after = getattr(self, "after", None), None
        if after is not None:
            try:
                after()
            except Exception as exc:
                warn("%s: %s" % (self.title, exc))
        timer, self.timer = self.timer, None
        if timer is not None:
            try:
                timer.stop()
            except RuntimeError:
                pass
        picks, self._picks = self._picks, None
        if picks is not None:
            picks.stop()
        panel, self.panel = self.panel, None
        if panel is not None:
            panel.close_box()
        if _WATCHED["tool"] is self:
            _WATCHED["tool"] = None

    def say(self, text):
        commands.tell(text)


class _PickWatch(QtCore.QObject):
    """A left click's release on the 3D view (never eaten): `then` runs just after FreeCAD's
    tool has had it."""

    def __init__(self, gl, then):
        super().__init__()
        self.gl = gl
        self.then = then
        gl.installEventFilter(self)

    def stop(self):
        try:
            self.gl.removeEventFilter(self)
        except Exception:
            pass

    def eventFilter(self, obj, event):
        try:
            if (
                event.type() == QtCore.QEvent.MouseButtonRelease
                and event.button() == QtCore.Qt.LeftButton
            ):
                QtCore.QTimer.singleShot(0, self.then)
        except Exception as exc:
            warn("sketch tool panel: %s" % exc)
        return False


def close_watched():
    tool = _WATCHED["tool"]
    if tool is not None:
        try:
            tool.stop()
        except Exception as exc:
            warn("sketch tool panel: %s" % exc)


def watched_tool():
    """The FreeCAD tool with a Done panel up now (tests), or None."""
    tool = _WATCHED["tool"]
    return tool if tool is not None and tool.active else None


def show_done(title, panel_title, panel_text):
    """After FreeCAD's tool `title` was started: its Done panel (when it runs)."""
    try:
        close_watched()
        session = sketch_mode.current()
        if session is None or session.closed:
            return
        WatchedTool(session, title, panel_title, panel_text).start()
    except Exception as exc:
        warn("%s: %s" % (title, exc))


# -- Project / Include -----------------------------------------------------------------
class SketchProject(_SketchCommand):
    title = tr("Project", about="sketch: project geometry")
    tip = tr("Project edges or faces of the part onto the sketch: click them (P)")
    icon = "sk_project"

    def run(self):
        if _in_sketch(self.title) is None:
            return
        stop_waiting()
        Gui.runCommand("Sketcher_Projection")
        commands.tell(tr("Project: click edges or faces of the part. Done (or Esc) when finished."))
        show_done(
            self.title,
            tr("PROJECT", about="sketch: project geometry"),
            tr("Click edges or faces of the part: they are projected onto the sketch (purple, "
            "they follow the part)."),
        )
        from . import sketch_project_across  # (wave 7) other bodies and components too

        sketch_project_across.watch(self.title)
        _through_glyphs(True)


class SketchInclude3D(_SketchCommand):
    title = tr("Include 3D Geometry")
    tip = (
        tr("Bring edges, corners or faces of the part into the sketch as reference curves, "
        "where they are in space (they follow the part and make no profiles). With 3D Sketch "
        "on, 3D lines and splines snap to their points")
    )
    icon = "sk_project"

    def run(self):
        if _in_sketch(self.title) is None:
            return
        stop_waiting()
        path = sketch_mode.SKETCHER_GENERAL
        group = App.ParamGet(path)
        before = group.GetBool("AlwaysExtGeoReference", False)
        group.SetBool("AlwaysExtGeoReference", True)  # read once when the tool starts
        try:
            Gui.runCommand("Sketcher_Projection")
        finally:
            group.SetBool("AlwaysExtGeoReference", before)
        commands.tell(
            tr("Include 3D Geometry: click edges, corners or faces of the part. Done (or Esc) "
            "when finished.")
        )
        show_done(
            self.title,
            tr("INCLUDE 3D GEOMETRY"),
            tr("Click edges, corners or faces of the part: they come into the sketch as reference "
            "curves, where they are in space (purple, they follow the part)."),
        )
        from . import sketch_project_across  # (wave 7) other bodies and components too

        sketch_project_across.watch(self.title, defining=False)
        glyphs = _through_glyphs(False)
        tool = watched_tool()
        session = sketch_mode.current()
        if tool is not None and session is not None and session.gl is not None:
            # installed last, so it sees a click first (Qt asks the newest filter first)
            clicks = _Include3DClicks(session, self.title)

            def after():
                clicks.stop()
                if glyphs is not None:
                    glyphs.stop()

            tool.after = after


class SketchIntersect(_SketchCommand):
    """Project / Include > Intersect with its Done panel (FreeCAD's Sketcher_Intersection:
    the curves where the sketch's plane cuts the part's faces)."""

    title = tr("Intersect", about="sketch: the curves where the sketch plane cuts the part")
    tip = tr("Bring in the curves where the sketch's plane cuts faces of the part: click them")
    icon = "sk_intersect"

    def run(self):
        if _in_sketch(self.title) is None:
            return
        stop_waiting()
        Gui.runCommand("Sketcher_Intersection")
        commands.tell(tr("Intersect: click faces or edges of the part. Done (or Esc) when finished."))
        show_done(
            self.title,
            tr("INTERSECT"),
            tr("Click faces or edges of the part: where the sketch's plane cuts them comes into "
            "the sketch."),
        )
        tool = watched_tool()
        session = sketch_mode.current()
        if tool is not None and session is not None and session.gl is not None:
            tool.after = _PlaneClicks(session).stop


PLANE_TYPES = ("PartDesign::Plane", "Part::DatumPlane", "App::Plane")


def _through_glyphs(defining):
    """While Project (P) or Include 3D Geometry runs: a click on an origin or construction
    plane or axis drawn over the part reaches the face, edge or corner behind it
    (_GlyphClicks). Returns it (None when no tool runs)."""
    tool = watched_tool()
    session = sketch_mode.current()
    if tool is not None and session is not None and session.gl is not None:
        glyphs = _GlyphClicks(session, defining)
        tool.after = glyphs.stop
        return glyphs
    return None


class _Include3DClicks(QtCore.QObject):
    """While Include 3D Geometry runs: a click on an edge, corner or face of the design that
    leaves the sketch plane brings it in at its place in space (sketch_include3d.include:
    the sketch's Included Curves), as Fusion's Include 3D Geometry does. FreeCAD's tool
    would flatten it onto the plane, so the click is taken before FreeCAD's tool sees it (a
    double-click too). A click on something in the plane goes on to FreeCAD's tool as
    before. Qt's own events only (an event filter on the 3D view's widget)."""

    DRAG_PIXELS = 4

    def __init__(self, session, title):
        super().__init__()
        self.session = session
        self.title = title
        self.gl = session.gl
        self.press = None
        self.count = 0  # edges and corners brought in (tests)
        self.gl.installEventFilter(self)

    def stop(self):
        try:
            self.gl.removeEventFilter(self)
        except Exception:
            pass

    OWN = "own"  # a click on the sketch's own 3D curves or included curves
    WORK = "work"  # (WORK, object): a click on an origin or construction point or axis

    def _work_at(self, pos):
        """An origin or construction point or axis under widget pixel `pos` (Fusion's Include
        3D Geometry takes work points and axes; the other Project / Include clicks look
        through axes to what is behind), or None. Planes are looked through (**Guess**: a
        plane brings nothing in)."""
        from . import sketch_include3d

        ratio = self.gl.devicePixelRatioF() or 1.0
        spot = (pos.x() * ratio, (self.gl.height() - pos.y()) * ratio)
        try:
            infos = self.session.view.getObjectsInfo(spot) or []
        except Exception:
            return None
        for info in infos:
            try:
                doc = App.getDocument(str(info["Document"]))
                obj = doc.getObject(str(info.get("Object", "")))
                parent = info.get("ParentObject")
                path = str(info.get("SubName", "") or "")
                if parent is not None and "." in path:
                    inner = parent.getSubObject(path.rsplit(".", 1)[0] + ".", retType=1)
                    if inner is not None:
                        obj = inner
            except Exception:
                return None
            if obj is None:
                return None
            if sketch_include3d.is_work_geometry(obj):
                return obj
            if getattr(obj, "TypeId", "") not in sketch_include3d.PLANE_TYPES + ("App::Origin",):
                return None  # something in front of any axis or point
        return None

    def _off_plane(self, pos):
        """(object, element) under the widget pixel `pos` when it leaves the sketch plane;
        (WORK, object) for an origin or construction point or axis (in the plane or not);
        OWN on a curve the sketch keeps beside it (its 3D, included or projected curves: in
        the sketch already; FreeCAD's tool refuses them and Project's watch would flatten
        them); else None (nothing there, the sketch's own curves, or it lies in the plane:
        FreeCAD's tool takes it)."""
        from . import sketch_companions, sketch_include3d, sketch_project_across

        work = self._work_at(pos)
        if work is not None:
            return (self.WORK, work)
        found = sketch_project_across.element_at(self.session.view, self.gl, pos)
        if found is None:
            return None
        obj, sub = found
        sketch = self.session.sketch
        if obj is sketch:
            return None
        if sketch_companions.owner(obj) is sketch:
            return self.OWN
        if sketch_include3d.leaves_plane(sketch, obj, sub) is not True:
            return None
        return found

    def _runs(self):
        """Include 3D Geometry (FreeCAD's tool under it) still runs: not after Esc or Done,
        nor under another tool started meanwhile (the Done panel notices a moment later)."""
        session = self.session
        if session.closed or sketch_mode.current() is not session:
            return False
        tool = watched_tool()
        if tool is None or tool.title != self.title:
            return False
        own = getattr(session, "tool", None)
        line = getattr(session, "line", None)
        if (own is not None and own.active) or (line is not None and line.active):
            return False
        return bool(session.drawing_cursor())

    def eventFilter(self, obj, event):
        try:
            kind = event.type()
            presses = (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonDblClick)
            if kind not in presses and kind != QtCore.QEvent.MouseButtonRelease:
                return False
            if event.button() != QtCore.Qt.LeftButton:
                return False
            if kind in presses:
                if not self._runs():
                    self.press = None
                    return False
                found = self._off_plane(event.pos())
                self.press = (QtCore.QPoint(event.pos()), found) if found is not None else None
                return found is not None
            if self.press is not None:
                (at, found), self.press = self.press, None
                if (event.pos() - at).manhattanLength() <= self.DRAG_PIXELS:
                    QtCore.QTimer.singleShot(0, lambda: self._include(found))
                return True
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
        return False

    def _include(self, found):
        """Bring the clicked element in (from a Qt timer: nothing gets out). One undo step."""
        session = self.session
        try:
            if session.closed or sketch_mode.current() is not session:
                return
            if found == self.OWN:
                commands.tell(tr("{tool}: that is in the sketch already.", tool=self.title))
                return
            from . import sketch_external, sketch_include3d, sketch_project_across

            obj, sub = found
            if obj == self.WORK:
                obj, sub = sub, ""
            doc = session.sketch.Document
            doc.openTransaction(self.title)
            try:
                flat = sub == "" and sketch_include3d.leaves_plane(session.sketch, obj, "") is False
                if flat and not sketch_external.needs_reference(session.sketch, obj):
                    # a point or an axis in the sketch plane: the sketch's own reference
                    # curve, as other geometry in the plane (FreeCAD's tool looks through it)
                    added = _include_flat_work(session.sketch, obj)
                else:
                    added = sketch_include3d.include(session.sketch, obj, sub)
            except ValueError as exc:
                sketch_project_across._close(doc, abort=True)
                commands.tell(tfmt("{tool}: {error}", tool=self.title, error=str(exc)))
                return
            except Exception:
                sketch_project_across._close(doc, abort=True)
                raise
            # (no clearSelection: the click never reached FreeCAD, so nothing is selected,
            # and clearing it puts the arrow on the view: the Done panel took that for the
            # end of FreeCAD's tool)
            sketch_project_across._close(doc, abort=not added)
            self.count += added
            try:
                session.display.apply()  # (Show Projected Geometries off: hidden at once)
            except Exception:
                pass
            if added:
                names = {"tool": self.title, "part": obj.Label}
                if sub == "" and not sketch_include3d.is_point(obj):
                    said = trn(
                        "{tool}: {n} axis of {part}, where it is in space. Click more, or Done.",
                        "{tool}: {n} axes of {part}, where they are in space. Click more, or Done.",
                        added,
                        **names,
                    )
                elif sub == "":
                    said = trn(
                        "{tool}: {n} point of {part}, where it is in space. Click more, or Done.",
                        "{tool}: {n} points of {part}, where they are in space. Click more, or Done.",
                        added,
                        **names,
                    )
                elif sub.startswith("Vertex"):
                    said = trn(
                        "{tool}: {n} corner of {part}, where it is in space. Click more, or Done.",
                        "{tool}: {n} corners of {part}, where they are in space. Click more, or Done.",
                        added,
                        **names,
                    )
                else:
                    said = trn(
                        "{tool}: {n} curve of {part}, where it is in space. Click more, or Done.",
                        "{tool}: {n} curves of {part}, where they are in space. Click more, or Done.",
                        added,
                        **names,
                    )
                commands.tell(said)
            else:
                commands.tell(tr("{tool}: that is in the sketch already.", tool=self.title))
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))


def _include_flat_work(sketch, obj):
    """A point or an axis lying in the sketch plane, included: the sketch's own reference
    curve (FreeCAD's external geometry, no profile). Returns the curves it added (0: in
    already). No undo step of its own."""
    from . import sketch_external

    for linked, subs in sketch.ExternalGeometry or []:
        if linked is obj and "" in ([subs] if isinstance(subs, str) else list(subs)):
            return 0
    if sketch_external.later(sketch, obj):
        raise sketch_external.NotYet(
            tr("{part} is made after this sketch in the timeline, so it does not exist yet where "
            "the sketch is.", part=obj.Label)
        )
    before = len(sketch.ExternalGeo)
    sketch.addExternal(obj.Name, "", False, False)
    sketch.recompute()
    return len(sketch.ExternalGeo) - before


# -- Break Link (the sketch's right-click menu) ----------------------------------------------
class SketchBreakLink(_SketchCommand):
    """Fusion's right-click > Break Link on projected or included geometry: the selected
    curves become the sketch's own where they are (sketch_curve_picks.break_selected)."""

    title = tr("Break Link")
    tip = (
        tr("Make the selected projected or included curves the sketch's own: they stay where "
        "they are and no longer follow the part")
    )
    icon = "sk_project"
    gives_way = False  # (the selection is what it works on)

    def run(self):
        sketch = _in_sketch(self.title)
        if sketch is None:
            return
        from . import sketch_curve_picks

        made = sketch_curve_picks.break_selected(sketch)
        if made:
            commands.tell(
                trn("Break Link: {n} curve is now the sketch's own: it stays where it is and no longer "
                "follows the part.", "Break Link: {n} curves are now the sketch's own: they stay where they are and no longer "
                "follow the part.", made)
            )
            log("Break Link: %d included curve(s) of %s" % (made, sketch.Label))
        else:
            commands.tell(
                tr("Break Link: select projected or included (purple) curves of the sketch first, "
                "then Break Link.")
            )


class _GlyphClicks(QtCore.QObject):
    """Fusion's Project takes edges, faces and points: a construction or origin plane in
    front of the part is not picked, the click goes on to the face behind it. FreeCAD's tool
    took the plane (the book's Tensegrity: the Origin is shown for the holes' Mirror, and
    "P, click the front face" then took the YZ plane: replay-b, wave 7). Here such a click
    is taken before FreeCAD's tool sees it and the element behind is projected (as P does:
    defining; Include 3D Geometry: reference curves). Qt's own events only."""

    DRAG_PIXELS = 4

    def __init__(self, session, defining):
        super().__init__()
        self.session = session
        self.defining = defining
        self.gl = session.gl
        self.press = None
        self.gl.installEventFilter(self)

    def stop(self):
        try:
            self.gl.removeEventFilter(self)
        except Exception:
            pass

    def _behind(self, pos):
        """(object, element) behind a glyph under the widget pixel `pos`, or None (also when
        nothing of a glyph is in front)."""
        from . import profile_pick, sketch_project_across

        ratio = self.gl.devicePixelRatioF() or 1.0
        spot = (pos.x() * ratio, (self.gl.height() - pos.y()) * ratio)
        try:
            first = self.session.view.getObjectInfo(spot)
            doc = App.getDocument(str(first["Document"])) if first else None
            obj = doc.getObject(str(first["Object"])) if doc is not None else None
            if obj is None or not profile_pick.is_glyph(obj):
                return None
        except Exception:
            return None
        found = sketch_project_across.element_at(self.session.view, self.gl, pos)
        if found is None or found[0] is self.session.sketch:
            return None
        if getattr(found[0], "TypeId", "") == "Sketcher::SketchObject":
            return None
        return found

    def eventFilter(self, obj, event):
        try:
            kind = event.type()
            if kind not in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonRelease):
                return False
            if event.button() != QtCore.Qt.LeftButton:
                return False
            if kind == QtCore.QEvent.MouseButtonPress:
                found = self._behind(event.pos())
                self.press = (QtCore.QPoint(event.pos()), found) if found is not None else None
                return found is not None
            if self.press is not None:
                (at, found), self.press = self.press, None
                if (event.pos() - at).manhattanLength() <= self.DRAG_PIXELS:
                    QtCore.QTimer.singleShot(0, lambda: self._project(found))
                return True
        except Exception as exc:
            warn("Project: %s" % exc)
        return False

    def _project(self, found):
        session = self.session
        try:
            if session.closed or sketch_mode.current() is not session:
                return
            from . import sketch_external

            obj, sub = found
            sketch = session.sketch
            doc = sketch.Document
            count = len(sketch.ExternalGeo)
            doc.openTransaction("Project")
            try:
                if sketch_external.needs_reference(sketch, obj):
                    sketch_external.project_across(sketch, obj, sub, defining=self.defining)
                else:
                    sketch.addExternal(obj.Name, sub, self.defining, False)
                doc.recompute()
                made = len(sketch.ExternalGeo) > count
            except Exception:
                made = False
            if made:
                transactions.close(doc)
            else:
                transactions.close(doc, abort=True)
                commands.tell(tr("Project: {edge} could not be projected onto the sketch.", edge=sub))
        except Exception as exc:
            warn("Project: %s" % exc)


class _PlaneClicks(QtCore.QObject):
    """A click on a construction or origin plane while FreeCAD's Intersection tool runs.

    FreeCAD's tool takes the click and then fails: "Not able to add external shape element
    Plane", with a traceback in the Report view and nothing in the sketch (the book's
    surfboard: four offset planes cross the board in the front view, each a yellow line;
    replay-b, wave 7). Here the click is taken before FreeCAD's tool sees it: a plane that
    stands square to the sketch gives the line where the two planes cut (FreeCAD can project
    such a plane, and for it the projection is that line); any other plane is refused with
    the reason. Qt's own events only (an event filter on the 3D view's widget)."""

    DRAG_PIXELS = 4

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.gl = session.gl
        self.press = None
        self.gl.installEventFilter(self)

    def stop(self):
        try:
            self.gl.removeEventFilter(self)
        except Exception:
            pass

    def _plane_at(self, pos):
        ratio = self.gl.devicePixelRatioF() or 1.0
        try:
            spot = (pos.x() * ratio, (self.gl.height() - pos.y()) * ratio)
            info = self.session.view.getObjectInfo(spot)
            if not info:
                return None
            obj = App.getDocument(str(info["Document"])).getObject(str(info["Object"]))
            return obj if obj is not None and obj.TypeId in PLANE_TYPES else None
        except Exception:
            return None

    def eventFilter(self, obj, event):
        try:
            kind = event.type()
            left = kind in (
                QtCore.QEvent.MouseButtonPress,
                QtCore.QEvent.MouseButtonRelease,
            ) and (event.button() == QtCore.Qt.LeftButton)
            if left and kind == QtCore.QEvent.MouseButtonPress:
                plane = self._plane_at(event.pos())
                self.press = (QtCore.QPoint(event.pos()), plane) if plane is not None else None
                return plane is not None
            if left and self.press is not None:
                (at, plane), self.press = self.press, None
                if (event.pos() - at).manhattanLength() <= self.DRAG_PIXELS:
                    QtCore.QTimer.singleShot(0, lambda: self._clicked(plane))
                return True
        except Exception as exc:
            warn("Intersect: %s" % exc)
        return False

    def _clicked(self, plane):
        session = self.session
        try:
            if session.closed or sketch_mode.current() is not session:
                return
            from . import timeline_ops

            sketch = session.sketch
            doc = sketch.Document
            name = timeline_ops.shown_label(plane)
            count = len(sketch.ExternalGeo)
            doc.openTransaction("Intersect")
            try:
                sketch.addExternal(plane.Name, "", True, False)
                doc.recompute()
                made = len(sketch.ExternalGeo) > count
            except Exception:
                made = False
            if made:
                transactions.close(doc)
                commands.tell(tr("Intersect: the line where {plane} cuts the sketch's plane.", plane=name))
            else:
                transactions.close(doc, abort=True)
                commands.tell(
                    tr("Intersect: {plane} does not stand square to the sketch, so its line cannot "
                    "be brought in. Click a face or an edge of the part.", plane=name)
                )
        except Exception as exc:
            warn("Intersect: %s" % exc)


# -- Sketch Dimension ----------------------------------------------------------------
class SketchDimension(_SketchCommand):
    """Fusion's Sketch Dimension (D): Fission 180's own tool (sketch_dimension_tool.py).
    Until wave 7 FreeCAD's Sketcher_Dimension, whose placing click was a pick whenever it
    landed on a line or an axis."""

    title = tr("Sketch Dimension")
    tip = (
        tr("Dimension the sketch: click a line, circle or arc, or two points or lines, then "
        "click where the dimension goes and type its value (D)")
    )
    icon = "sk_dimension"
    gives_way = False  # sketch_draw.run ends the running tool itself

    def run(self):
        if _in_sketch(self.title) is None:
            return
        from . import sketch_dimension_tool, sketch_draw

        sketch_draw.run(sketch_dimension_tool.Dimension)


class _DimensionOrientation(_SketchCommand):
    """Fusion's right-click menu while a dimension is being placed: Aligned, Horizontal or
    Vertical. The length that follows the pointer keeps that orientation until it is placed
    (sketch_dimension_tool.Dimension.force)."""

    orientation = ""
    icon = "sk_dimension"
    gives_way = False

    def run(self):
        if _in_sketch(self.title) is None:
            return
        from . import sketch_dimension_tool, sketch_mode

        session = sketch_mode.current()
        tool = getattr(session, "tool", None) if session is not None else None
        if getattr(tool, "active", False) and hasattr(tool, "force"):
            tool.force(self.orientation)  # (the 3D curves' tool too: sketch3d_tools)
            return
        if not isinstance(tool, sketch_dimension_tool.Dimension) or not tool.active:
            commands.tell(
                tr("{command}: start Sketch Dimension (D) and pick a line or two points first; then "
                "right-click and choose it before you click to place the dimension.", command=self.orientation)
            )
            return
        tool.force(self.orientation)


def _orientation(key, name, title, tip):
    return type(
        "SketchDimension%s" % key,
        (_DimensionOrientation,),
        {
            "orientation": name,
            "title": title,
            "tip": tip,
        },
    )


class SketchToggleDriven(_SketchCommand):
    """Fusion's Toggle Driven (the right-click menu on a dimension): a driving dimension
    becomes a driven one (in brackets: it shows the size) and back."""

    title = tr("Toggle Driven")
    tip = (
        tr("Make the selected dimension driven (it only shows the size, in brackets) or "
        "driving again")
    )
    icon = "sk_dimension"
    gives_way = False

    def run(self):
        sketch = _in_sketch(self.title)
        if sketch is None:
            return
        from . import sketch_dimension_tool as tool

        if self._in_3d():
            return
        indices = tool.dimensions_at_hand(sketch) or tool.remembered(sketch)
        if not indices:
            commands.tell(tr("Toggle Driven: click a dimension first (its value), then choose it."))
            return
        text = tool.toggle_driven(sketch, indices)
        if text:
            commands.tell(text)
        try:
            Gui.Selection.clearSelection()
        except Exception:
            pass


    @staticmethod
    def _in_3d():
        """The picked dimension of the 3D curves is switched. True when one was picked."""
        from . import sketch3d_constrain, sketch3d_ui

        session = sketch_mode.current()
        layer = sketch3d_ui.layer(session, create=False) if session is not None else None
        number = layer.dimension_at_hand() if layer is not None else None
        if number is None:
            return False
        doc = session.doc
        doc.openTransaction(tr("Toggle Driven"))
        try:
            sketch3d_constrain.toggle_driven(layer.curves(), number)
        except ValueError as exc:
            transactions.close(doc, abort=True)
            commands.tell(str(exc))
        else:
            transactions.close(doc)
        layer.changed()
        return True


# -- constraints ---------------------------------------------------------------------
class _Constraint(_SketchCommand):
    """A CONSTRAINTS tool the Fusion way, on Fission 180's own pick tools
    (sketch_constrain_tools.py): with fitting things selected it applies at once; else the
    tool starts and waits for picks. A click or selection that does not fit, and a
    constraint the sketch cannot take, say why next to the mouse. (Until wave 7 these ran
    FreeCAD's own commands: on a selection that did not fit they did nothing, Tangent on
    joined curves showed FreeCAD's modal "Sketcher Constraint Substitution" box, Coincident
    took a click on a line as its midpoint, and Symmetry knew only two points.)"""

    tool = ""  # the command name of the tool in sketch_constrain_tools.TOOLS
    gives_way = False  # sketch_draw.run ends the running tool itself (and keeps the selection)

    def run(self):
        if _in_sketch(self.title) is None:
            return
        from . import sketch_constrain_tools, sketch_draw

        sketch_draw.run(sketch_constrain_tools.TOOLS[self.tool])


def _constraint(title, command, icon, tip):
    return type(
        "Constraint_" + command.rsplit("_", 1)[-1],
        (_Constraint,),
        {"title": title, "tool": command, "icon": icon, "tip": tip},
    )


CONSTRAINTS = {
    name: _constraint(title, name, icon, tip)
    for name, title, icon, tip in (
        (
            "Fission180_SketchCoincident",
            tr("Coincident"),
            "c_coincident",
            tr("Make two points meet, or put a point on a curve: click them (or select them first)"),
        ),
        (
            "Fission180_SketchFix",
            tr("Fix/Unfix"),
            "c_fix",
            tr("Fix curves or points where they are: click them (or select them first). A click "
            "on a fixed one frees it"),
        ),
        (
            "Fission180_SketchParallel",
            tr("Parallel"),
            "c_parallel",
            tr("Make lines parallel: click them (or select them first)"),
        ),
        (
            "Fission180_SketchPerpendicular",
            tr("Perpendicular"),
            "c_perpendicular",
            tr("Make two lines, or a line and a curve, perpendicular: click them"),
        ),
        (
            "Fission180_SketchHorizontalVertical",
            tr("Horizontal/Vertical"),
            "c_horizontal",
            tr("Make a line, or two points, horizontal or vertical, whichever is nearest: click "
            "the line, or one point and then the other"),
        ),
        (
            "Fission180_SketchTangent",
            tr("Tangent"),
            "c_tangent",
            tr("Make two curves tangent: click them (or select them first)"),
        ),
        (
            "Fission180_SketchEqual",
            tr("Equal"),
            "c_equal",
            tr("Make lines the same length, or circles and arcs the same size: click them"),
        ),
        (
            "Fission180_SketchSymmetry",
            tr("Symmetry"),
            "c_symmetric",
            tr("Make two points, lines, circles or arcs mirror each other: click the two, then "
            "the line to mirror about"),
        ),
    )
}


COMMANDS = {
    "Fission180_SketchCoincident": CONSTRAINTS["Fission180_SketchCoincident"],
    "Fission180_SketchFix": CONSTRAINTS["Fission180_SketchFix"],
    "Fission180_SketchParallel": CONSTRAINTS["Fission180_SketchParallel"],
    "Fission180_SketchPerpendicular": CONSTRAINTS["Fission180_SketchPerpendicular"],
    "Fission180_SketchHorizontalVertical": CONSTRAINTS["Fission180_SketchHorizontalVertical"],
    "Fission180_SketchTangent": CONSTRAINTS["Fission180_SketchTangent"],
    "Fission180_SketchEqual": CONSTRAINTS["Fission180_SketchEqual"],
    "Fission180_SketchSymmetry": CONSTRAINTS["Fission180_SketchSymmetry"],
    "Fission180_SketchDimension": SketchDimension,
    "Fission180_SketchToggleDriven": SketchToggleDriven,
    "Fission180_SketchDimensionAligned": _orientation(
        "Aligned",
        tr("Aligned"),
        tr("Aligned Dimension"),
        tr("While a sketch dimension follows the pointer: make it aligned, wherever you "
        "then click to place it"),
    ),
    "Fission180_SketchDimensionHorizontal": _orientation(
        "Horizontal",
        tr("Horizontal"),
        tr("Horizontal Dimension"),
        tr("While a sketch dimension follows the pointer: make it horizontal, wherever you "
        "then click to place it"),
    ),
    "Fission180_SketchDimensionVertical": _orientation(
        "Vertical",
        tr("Vertical"),
        tr("Vertical Dimension"),
        tr("While a sketch dimension follows the pointer: make it vertical, wherever you "
        "then click to place it"),
    ),
    "Fission180_Sketch3DDimensionX": _orientation(
        "AlongX",
        tr("Along X"),
        tr("Along X Dimension"),
        tr("While a sketch dimension follows the pointer: make it along X, wherever you "
        "then click to place it"),
    ),
    "Fission180_Sketch3DDimensionY": _orientation(
        "AlongY",
        tr("Along Y"),
        tr("Along Y Dimension"),
        tr("While a sketch dimension follows the pointer: make it along Y, wherever you "
        "then click to place it"),
    ),
    "Fission180_Sketch3DDimensionZ": _orientation(
        "AlongZ",
        tr("Along Z"),
        tr("Along Z Dimension"),
        tr("While a sketch dimension follows the pointer: make it along Z, wherever you "
        "then click to place it"),
    ),
    "Fission180_FinishSketch": FinishSketch,
    "Fission180_SketchLine": SketchLine,
    "Fission180_PolygonCircumscribed": PolygonCircumscribed,
    "Fission180_PolygonInscribed": PolygonInscribed,
    "Fission180_SketchProject": SketchProject,
    "Fission180_SketchInclude3D": SketchInclude3D,
    "Fission180_SketchBreakLink": SketchBreakLink,
    "Fission180_SketchIntersect": SketchIntersect,
}
