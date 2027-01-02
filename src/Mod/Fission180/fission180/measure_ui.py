# SPDX-License-Identifier: LGPL-2.1-or-later
"""INSPECT > Measure (key I), Fusion-style.

Click one thing (a face, an edge, a corner, a body, a construction plane / axis / point) and
the dialog shows what it measures: area, length, volume, position... Click a second one and
it also shows the minimum distance between the two, the angle (when both have a direction)
and the X / Y / Z parts of the distance; a line with the distance is drawn between the two
nearest points. A third click starts a new measurement with it; clicking a picked item again
drops it. Selection Filter: faces / edges / corners, or whole bodies. Precision: the decimals
shown. Show Snap Points: the ends, middle and centres of the edge or face under the mouse
are drawn as dots to click (centre to centre of two holes). Click a value to copy it.
Values are in the design's units. Measure changes nothing in the design (no undo step).

In a sketch (Fusion's SKETCH tab has INSPECT > Measure too) the sketch stays open: Measure
shows at the top of the sketch's panel, measures the sketch's curves and points, and Close
or Esc ends Measure only. It also ends when the sketch is finished."""
import FreeCAD as App
import FreeCADGui as Gui

from . import busy, commands, handles3d, hole_common, log, marker_core, measure, pointer, preview, taskui
from . import neon_qss_panels, sketch_cursor, sketch_mode, sketch_panel_buttons, theme, ui_icon, ui_icon_path, warn
from .compat import QtCore, QtGui, QtWidgets
from .neon_scene_core import Live
from .i18n import shown, tr

FILTERS = [
    (tr("Face/Edge/Vertex"), "sub", True, ""),
    (tr("Body"), "body", True, ""),
    (tr("Component"), "component", True, tr("A click picks the whole component it lands on")),
]
# The measured distance and its points, drawn over the part: a deep red-orange, the points
# flat dots of one size on the screen with a light rim (marker_core; Luca 2026-11-20: they
# were pale yellow balls that grew with the zoom and hid the distance).
LINE = marker_core.MEASURE
DOT = marker_core.MEASURE
SNAP = Live((0.55, 0.85, 0.55), "snap")
# The dots at both ends of the distance, with their rim: what its label keeps clear of.
DOT_CLEAR_PX = marker_core.DOT_RADIUS_PX + marker_core.RIM_PX
GREEDY = 1
NORMAL = 0
# Results lists: light text on the dark panel like Fusion's (FreeCAD's task panel drew the
# items in a dark grey that could hardly be read there).
# no-tr: begin
RESULTS_STYLE = (
    ("QTreeWidget { color: #f5f5f5; background: #2f3540; }"
    " QTreeWidget::item { color: #f5f5f5; }"
    " QTreeWidget::item:selected { background: #56647a; color: #ffffff; }"
    " QHeaderView::section { color: #c3cad4; }")
)
# no-tr: end
IN_SKETCH_STYLE = """
#Fission180MeasureInSketch { background: #3b4453; border: 1px solid #56606f; border-radius: 2px; }
#Fission180MeasureInSketch QLabel[role="title"] { color: #f5f5f5; font-weight: bold;
    letter-spacing: 0.5px; padding: 6px 8px; background: #2f3643; }
"""


class _InSketchFrame(theme.OwnBackground, QtWidgets.QFrame):
    """Measure's box in the sketch's panel: paints its own background and stays opaque
    (in FreeCAD's floating Tasks panel a plain frame was see-through and click-through)."""


def editing_sketch():
    """The sketch open for editing in the active design, or None."""
    try:
        gdoc = Gui.ActiveDocument
        edit = gdoc.getInEdit() if gdoc is not None else None
        obj = edit.Object if edit is not None else None
        if obj is not None and obj.TypeId == "Sketcher::SketchObject":
            return obj
    except Exception:
        pass
    return None


class _EscCloses(QtCore.QObject):
    """Esc while Measure is open in a sketch ends Measure (the command in progress), not
    the sketch's drawing tool or its selection: Fusion's Esc ends the active command."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        QtWidgets.QApplication.instance().installEventFilter(self)

    def eventFilter(self, obj, event):
        try:
            if (
                self.panel is not None
                and event.type() == QtCore.QEvent.KeyPress
                and event.key() == QtCore.Qt.Key_Escape
                and not event.isAutoRepeat()
                and pointer.open_popup() is None
                and QtWidgets.QApplication.activeModalWidget() is None
            ):
                panel = self.panel
                self.panel = None
                QtCore.QTimer.singleShot(0, panel.close)
                return True
        except Exception:
            pass
        return False

    def remove(self):
        self.panel = None
        try:
            QtWidgets.QApplication.instance().removeEventFilter(self)
        except Exception:
            pass


def _hex(colour):
    """#rrggbb of an (r, g, b) in 0..1 (a Live colour: as the look in use has it)."""
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(float(c) * 255)))) for c in colour)


def _units(doc):
    try:
        from . import browser_ui

        return browser_ui.units(doc)
    except Exception:
        return "mm"


def _resolve(obj, sub):
    """(leaf object, element) of a gate question (FreeCAD names the Body and a path)."""
    leaf, short = obj, sub or ""
    if "." in short:
        path, short = short.rsplit(".", 1)
        try:
            inner = obj.getSubObject(path + ".", retType=1)
        except Exception:
            inner = None
        if inner is not None:
            leaf = inner
    if leaf is not None and leaf.TypeId == "PartDesign::Body" and short:
        leaf = leaf.Tip
    return leaf, short


class _Gate:
    def __init__(self, panel):
        self.panel = panel

    def allow(self, doc, obj, sub):
        try:
            panel = self.panel
            if panel is None or panel._closed or obj is None:
                return True
            leaf, short = _resolve(obj, sub)
            return bool(panel.allow(leaf, short))
        except Exception:
            return False


class _Observer:
    def __init__(self, panel):
        self.panel = panel

    def addSelection(self, doc, obj, sub, pnt):
        self.panel._clicked_at = (obj, sub, pnt)
        self.panel._selection_event(False)

    def removeSelection(self, doc, obj, sub):
        self.panel._selection_event(False)

    def setSelection(self, doc):
        self.panel._selection_event(False)

    def clearSelection(self, doc):
        self.panel._selection_event(True)


def _rows(e):
    """measure.properties(e), worked out once per pick and kept on it. A pick is measured as
    it was when picked (its shape is taken then), so its numbers do not change; it was
    measured again on every refresh: the second pick, each Precision change (only the
    writing of the numbers changes), a snap point. A free-form body's exact volume and area
    take 1-1.9 s (S08-07). After an undo the picks are made anew (_revalidate) and so
    measured again."""
    rows = getattr(e, "rows", None)
    if rows is None:
        rows = e.rows = measure.properties(e)
    return rows


class MeasurePanel:
    """The Measure dialog (a task panel with Close only: nothing to keep or undo)."""

    title = tr("Measure")
    last = None

    def __init__(self, doc, initial=(), sketch=None):
        self.doc = doc
        self._closed = False
        self.sketch = sketch  # the sketch open for editing Measure runs in, or None
        self.frame = None
        self._esc = None
        self._poll = None
        MeasurePanel.last = self
        self.entities = []
        self.relation = None
        self.unit = _units(doc)
        self._shown = []  # selection keys put into FreeCAD's selection by _sync
        self._cleared = False
        self._syncing = False
        self._held = []
        self._style = None
        self._hover_pos = None
        self._hover_key = None
        self.dots = None
        self.snaps = []
        self.com_dots = None
        self.view = Gui.ActiveDocument.ActiveView
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle(self.title)
        self.form.setWindowIcon(ui_icon("measure"))
        self._build()
        self.overlay = handles3d.Overlay(self.view)
        self._events = QtCore.QTimer()
        self._events.setSingleShot(True)
        self._events.setInterval(30)
        self._events.timeout.connect(self._process_selection)
        self._hover = QtCore.QTimer()
        self._hover.setSingleShot(True)
        self._hover.setInterval(60)
        self._hover.timeout.connect(self._update_snaps)
        Gui.Selection.clearSelection()
        for obj, short, point in initial:
            self._add(obj, short, point, quiet=True)
        self.observer = _Observer(self)
        Gui.Selection.addObserver(self.observer)
        self.gate = None
        if sketch is None:
            # In a sketch the sketch editor does its own picking: no gate, its own style.
            self.gate = _Gate(self)
            try:
                Gui.Selection.addSelectionGate(self.gate)
            except Exception as exc:
                warn("Measure: selection filter unavailable: %s" % exc)
                self.gate = None
            try:
                self._style = NORMAL
                Gui.Selection.setSelectionStyle(GREEDY)
            except Exception:
                self._style = None
            self._hold_delete(True)
        self.callbacks = []
        try:
            self.callbacks.append(
                ("SoLocation2Event", self.view.addEventCallback("SoLocation2Event", self._moved))
            )
        except Exception as exc:
            warn("Measure: snap points unavailable: %s" % exc)
        self._guards = []
        try:
            if sketch is None:
                self._guards = [preview.EscapeCancels(self), preview.EnterFinishes(self)]
            else:
                self._esc = _EscCloses(self)
        except Exception as exc:
            warn("Measure: keys unavailable: %s" % exc)
        self.watch = None
        try:
            self.watch = hole_common.DocumentWatch(self)
        except Exception:
            self.watch = None
        self.pointer = None
        try:
            widget = sketch_mode.view_widget()
            if widget is not None:
                self.pointer = sketch_cursor.ArrowPointer("Fission180_Measure", widget)
        except Exception as exc:
            warn("Measure: pointer: %s" % exc)
        self._sync()
        self._refresh()
        self._show_com_dots()
        if sketch is None:
            taskui.set_current(self)
        else:
            self._embed()

    # -- in a sketch ---------------------------------------------------------------------------
    def _embed(self):
        """Show the dialog at the top of the open sketch's panel (above the sketch palette),
        with its own Close button; the sketch's panel stays as it is below it."""
        from . import sketch_palette

        host = sketch_palette.sketch_panel()
        if host is None:
            self.cleanup()
            raise RuntimeError(tr("the sketch's panel is not there"))
        frame = _InSketchFrame()  # opaque in FreeCAD's floating Tasks panel
        frame.setObjectName("Fission180MeasureInSketch")
        neon_qss_panels.style(frame, IN_SKETCH_STYLE, "measure_in_sketch")
        box = QtWidgets.QVBoxLayout(frame)
        box.setContentsMargins(0, 0, 0, 6)
        box.setSpacing(4)
        title = QtWidgets.QLabel(tr("MEASURE"))
        title.setProperty("role", "title")
        box.addWidget(title)
        box.addWidget(self.form)
        close = QtWidgets.QPushButton(tr("Close"))
        close.setObjectName("Fission180Measure_close")
        close.setToolTip(tr("End Measure (Esc); the sketch stays open"))
        close.clicked.connect(self.close)
        buttons = sketch_panel_buttons.box(close)
        box.addWidget(buttons)
        host.layout().insertWidget(0, frame)
        # Close above the Tasks panel's scroll area, always in sight (a phone's window)
        sketch_panel_buttons.float_buttons(frame, buttons)
        self.frame = frame
        self._poll = QtCore.QTimer()
        self._poll.setInterval(250)
        self._poll.timeout.connect(self._still_in_sketch)
        self._poll.start()

    def _still_in_sketch(self):
        """Measure ends with the sketch it was started in (Finish Sketch, undo...)."""
        try:
            if self._closed:
                return
            gone = editing_sketch() is not self.sketch
            if not gone:
                try:
                    gone = self.frame is None or not self.frame.isVisible()
                except RuntimeError:
                    gone = True  # the sketch's panel went, and the dialog with it
            if gone:
                self.close()
        except Exception as exc:
            warn("Measure: %s" % exc)

    def entity(self, obj, short, point=None, whole_body=False):
        """measure.Entity of a pick; picks in the sketch being edited are named by the
        sketch editor (measure.sketch_entity)."""
        if self.sketch is not None and obj is self.sketch and not whole_body:
            return measure.sketch_entity(obj, short, point)
        return measure.entity(obj, short, point, whole_body=whole_body)

    # -- the dialog --------------------------------------------------------------------------
    def _build(self):
        layout = QtWidgets.QFormLayout(self.form)
        self.filter = QtWidgets.QComboBox()
        self.filter.setObjectName("Fission180Measure_filter")
        for label, value, enabled, tip in FILTERS:
            self.filter.addItem(label, value)
            index = self.filter.count() - 1
            if tip:
                self.filter.setItemData(index, shown(tip), QtCore.Qt.ToolTipRole)
            if not enabled:
                item = self.filter.model().item(index)
                if item is not None:
                    item.setEnabled(False)
        self.filter.currentIndexChanged.connect(self._filter_changed)
        layout.addRow(tr("Selection Filter"), self.filter)
        self.precision = QtWidgets.QComboBox()
        self.precision.setObjectName("Fission180Measure_precision")
        for text in measure.PRECISIONS:
            self.precision.addItem(text)
        self.precision.setCurrentIndex(measure.DEFAULT_PRECISION)
        self.precision.currentIndexChanged.connect(self._precision_changed)
        layout.addRow(tr("Precision"), self.precision)
        self.snap = QtWidgets.QCheckBox(tr("Show Snap Points"))
        self.snap.setObjectName("Fission180Measure_snap")
        self.snap.toggled.connect(self._snap_toggled)
        layout.addRow(self.snap)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setObjectName("Fission180Measure_results")
        neon_qss_panels.style(self.tree, RESULTS_STYLE, "measure_results")
        self.tree.setColumnCount(2)
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False)
        self.tree.setMinimumHeight(260)
        self.tree.setToolTip(tr("Click a value to copy it"))
        self.tree.itemClicked.connect(self._copy)
        layout.addRow(self.tree)
        self.restart = QtWidgets.QPushButton(tr("Restart Selection"))
        self.restart.setObjectName("Fission180Measure_restart")
        self.restart.clicked.connect(self._restart)
        layout.addRow(self.restart)
        self.message = QtWidgets.QLabel("")
        self.message.setWordWrap(True)
        self.message.setObjectName("Fission180Measure_message")
        layout.addRow(self.message)

    def decimals(self):
        return max(0, self.precision.currentIndex())

    def mode(self):
        return self.filter.currentData() or "sub"

    def text(self, value, quantity):
        return measure.fmt(value, quantity, self.decimals(), self.unit)

    def say(self, text):
        self.message.setText(text)

    def values(self):
        """{section: {name: text}} as shown (the scenarios read it)."""
        out = {}
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            rows = {}
            for j in range(top.childCount()):
                child = top.child(j)
                rows[child.text(0)] = child.text(1)
            out[top.text(0)] = rows
        return out

    @busy.says(tr("Measuring"))
    def _refresh(self):
        """Fill the results and draw the measured distance."""
        self.tree.clear()
        self.overlay.clear()
        self.relation = None
        try:
            for i, e in enumerate(self.entities):
                top = QtWidgets.QTreeWidgetItem([tr("Selection {number}", number=i + 1), e.label])
                self.tree.addTopLevelItem(top)
                for name, value, quantity in _rows(e):
                    QtWidgets.QTreeWidgetItem(top, [name, self.text(value, quantity)])
                if e.kind == "point":
                    self.overlay.marker(e.point, DOT, marker_core.DOT_RADIUS_PX)
            if len(self.entities) == 2:
                rows, relation = measure.results(self.entities[0], self.entities[1])
                self.relation = relation
                top = QtWidgets.QTreeWidgetItem([tr("Results"), ""])
                self.tree.addTopLevelItem(top)
                for name, value, quantity in rows:
                    QtWidgets.QTreeWidgetItem(top, [name, self.text(value, quantity)])
                a, b = relation["points"]
                self.overlay.line(a, b, LINE, 2.0)
                self.overlay.marker(a, DOT, marker_core.DOT_RADIUS_PX)
                self.overlay.marker(b, DOT, marker_core.DOT_RADIUS_PX)
                self.overlay.label(
                    a,
                    b,
                    self.text(relation["distance"], "length"),
                    DOT_CLEAR_PX,
                    marker_core.label_colours(theme.palette(), _hex(DOT)),
                )
            self.tree.expandAll()
            self.tree.resizeColumnToContents(0)
            if not self.entities:
                self.say(tr("Click a face, an edge, a corner or a body to measure."))
            elif len(self.entities) == 1:
                self.say(tr("Click a second item to measure between the two."))
            else:
                self.say("")
        except measure.MeasureError as exc:
            self.say(str(exc))
        except Exception as exc:
            warn("Measure: %s" % exc)
            self.say("⚠ %s" % str(exc))

    def _copy(self, item, column):
        try:
            if item.childCount() or not item.text(1):
                return
            QtWidgets.QApplication.clipboard().setText(item.text(1))
            commands.tell(tr("Copied {value}", value=item.text(1)))
        except Exception as exc:
            warn("Measure copy: %s" % exc)

    def _filter_changed(self, *_):
        try:
            if self.mode() == "component" and self.sketch is not None:
                hole_common.set_combo(self.filter, "sub")  # a sketch has no components
                self.say(tr("Inside a sketch Measure picks its curves and points."))
                return
            self._restart()
            self._snap_toggled(self.snap.isChecked())
        except Exception as exc:
            warn("Measure filter: %s" % exc)

    def _precision_changed(self, *_):
        self._refresh()

    def _restart(self, *_):
        try:
            self.entities = []
            self._sync()
            self._refresh()
        except Exception as exc:
            warn("Measure restart: %s" % exc)

    # -- picks -------------------------------------------------------------------------------
    def allow(self, obj, short):
        if obj is None:
            return False
        key = (obj.Name, short)
        if key in self._shown:
            return True
        if self.mode() == "component":
            # a click anywhere on a component's bodies picks the component (its planes,
            # sketches and axes are no part of it to measure)
            if obj.TypeId in measure.PLANE_TYPES + measure.LINE_TYPES + measure.POINT_TYPES:
                return False
            return obj.TypeId == "App::Part" or measure.body_of(obj) is not None
        if measure.is_mesh(obj):
            return True  # a corner of it, or (Body) the whole mesh
        if measure.body_of(obj) is not None and obj.TypeId == "PartDesign::Body" and not short:
            return self.mode() == "body"
        if obj.TypeId in measure.PLANE_TYPES + measure.LINE_TYPES + measure.POINT_TYPES:
            return self.mode() == "sub"
        if short.startswith(("Face", "Edge", "Vertex")):
            if self.mode() == "body":
                return measure.body_of(obj) is not None or obj.TypeId != "Sketcher::SketchObject"
            return True
        if not short:  # a loose solid (not in a body)
            return self.mode() == "body"
        return False

    def _drop_whole(self, obj, short, _point):
        """A click on a whole body or component that is picked already drops it, like a
        picked edge clicked again: FreeCAD selects the face the click landed on beside the
        picked body, so it looked like a new pick and nothing happened. True when dropped."""
        if self.mode() == "component":
            whole = measure.component_of(obj)
        elif self.mode() == "body":
            whole = measure.body_of(obj) or obj
        else:
            return False
        kept = [e for e in self.entities if whole is None or e.obj is not whole or e.sub]
        dropped = len(kept) != len(self.entities)
        self.entities = kept
        return dropped

    def _add(self, obj, short, point, quiet=False):
        if self.sketch is not None and str(short).startswith("Constraint"):
            return False  # a sketch dimension or constraint symbol: nothing to measure
        try:
            if self.mode() == "component":
                component = measure.component_of(obj)
                if component is None:
                    raise measure.MeasureError(
                        tr("{body} is not in a component (it is at the top of the design): pick a "
                        "component's body, or use the Body filter.", body=getattr(measure.body_of(obj), "Label", None) or obj.Label)
                    )
                e = measure.component_entity(component)
            else:
                e = self.entity(obj, short, point, whole_body=self.mode() == "body")
        except measure.MeasureError as exc:
            if not quiet:
                self.say(str(exc))
            return False
        for old in self.entities:
            if old.key() == e.key():
                return False
        if len(self.entities) >= 2:
            self.entities = []  # Fusion: a third pick starts a new measurement
        self.entities.append(e)
        return True

    def add_snap(self, point):
        e = measure.snap_entity(point, tr("Snap point"))
        if len(self.entities) >= 2:
            self.entities = []
        self.entities.append(e)
        self._sync()
        self._refresh()

    def _selection_event(self, cleared):
        if self._syncing or self._closed:
            return
        self._cleared = self._cleared or cleared
        self._events.start()

    def _process_selection(self):
        try:
            if self._closed:
                return
            cleared, self._cleared = self._cleared, False
            for dots in (self.dots, self.com_dots):
                if dots is not None and dots.clicked_recently():
                    self._sync()  # the dot took that click, not what is behind it
                    return
            now = [
                (obj, short, point)
                for obj, short, point in hole_common.picks()
                if obj.Document.Name == self.doc.Name
            ]
            keys = [(obj.Name, short) for obj, short, _p in now]
            changed = False
            if not cleared:
                gone = [k for k in self._shown if k not in keys]
                if gone:
                    before = len(self.entities)
                    self.entities = [e for e in self.entities if self._selection_key(e) not in gone]
                    changed = len(self.entities) != before
            new = [pick for pick, key in zip(now, keys) if key not in self._shown]
            if len(new) == 1 and self._drop_whole(*new[0]):
                changed = True
                new = []
            for obj, short, point in new:
                if point is None and measure.is_mesh(obj):
                    point = self._mesh_click(obj)
                if self._add(obj, short, point):
                    changed = True
            self._sync()
            if changed:
                self._refresh()
        except Exception as exc:
            warn("Measure pick: %s" % exc)

    def _mesh_click(self, obj):
        """Where a mesh body was clicked: FreeCAD's selection keeps the place only for faces,
        edges and corners of a part, the event itself says it. None for a pick without one."""
        name, sub, point = getattr(self, "_clicked_at", None) or ("", "", (0, 0, 0))
        tail = [part for part in str(sub).split(".") if part]
        if name != obj.Name and obj.Name not in tail:
            return None
        return App.Vector(*point) if any(point) else None

    def _selection_key(self, e):
        if e.obj is None:
            return None
        return (e.obj.Name, e.sub)

    def _sync(self):
        """FreeCAD's selection shows exactly the picked items (whole bodies in Body mode)."""
        self._syncing = True
        try:
            Gui.Selection.clearSelection()
            for e in self.entities:
                if e.obj is None or not hole_common.alive(e.obj):
                    continue
                if measure.is_mesh(e.obj) and e.kind == "point":
                    continue  # a corner of a mesh: its own dot shows it, not the whole mesh
                try:
                    if e.sub:
                        Gui.Selection.addSelection(e.obj, [e.sub])
                    else:
                        Gui.Selection.addSelection(e.obj)
                except Exception:
                    continue
            self._shown = [
                (obj.Name, short)
                for obj, short, _p in hole_common.picks()
                if obj.Document.Name == self.doc.Name
            ]
        finally:
            self._syncing = False

    def _hold_delete(self, hold):
        """The picks are a real selection: Delete must not delete the part they are on."""
        try:
            if hold:
                from . import shortcuts

                for key in ("Del", "Backspace"):
                    entry = shortcuts._bound.get(shortcuts.normalise(key))
                    if entry is not None and entry[1].isEnabled():
                        entry[1].setEnabled(False)
                        self._held.append(entry[1])
            else:
                for shortcut in self._held:
                    shortcut.setEnabled(True)
                self._held = []
        except Exception as exc:
            warn("Measure: Delete key: %s" % exc)

    # -- snap points ---------------------------------------------------------------------------
    def _snap_toggled(self, on):
        try:
            if not on or self.mode() != "sub":
                self._drop_dots()
                self._hover_key = None
        except Exception as exc:
            warn("Measure snap: %s" % exc)

    def _moved(self, info):
        try:
            if self._closed or not self.snap.isChecked():
                return
            self._hover_pos = tuple(info["Position"])
            self._hover.start()
        except Exception:
            pass

    def _update_snaps(self):
        """Dots on the ends, middle and centres of the edge or face under the mouse."""
        try:
            if self._closed or not self.snap.isChecked() or self.mode() != "sub":
                return
            if self._hover_pos is None:
                return
            if self.dots is not None and self.dots.dot_at(self._hover_pos) is not None:
                return  # the mouse is on a dot: keep them
            from . import joints_ui

            info = joints_ui.object_info(self.view, self._hover_pos)  # (as the click takes it, also in an inside corner)
            if not info or not info.get("Object"):
                return
            obj = self.doc.getObject(info["Object"])
            short = str(info.get("Component", ""))
            if obj is None or not short.startswith(("Edge", "Face")):
                return
            key = (obj.Name, short)
            if key == self._hover_key:
                return
            self._hover_key = key
            try:
                e = self.entity(obj, short)
            except measure.MeasureError:
                return
            self.snaps = measure.snap_points(e)
            self._drop_dots()
            if self.snaps:
                dots = [(i, p, SNAP) for i, (_n, p) in enumerate(self.snaps)]
                self.dots = handles3d.PointDots(
                    self.view, dots, self._snap_picked, pixels=marker_core.SNAP_RADIUS_PX, flat=True
                )
        except Exception as exc:
            warn("Measure snap: %s" % exc)

    def _snap_picked(self, index):
        try:
            if self._closed or index >= len(self.snaps):
                return
            self.add_snap(self.snaps[index][1])
        except Exception as exc:
            warn("Measure snap: %s" % exc)

    # -- Center of Mass markers -----------------------------------------------------------------
    def _show_com_dots(self):
        """The centre of a Center of Mass analysis can be clicked like a corner (Fusion
        measures from its centre-of-mass sign): a dot at each shown marker."""
        self._drop_com_dots()
        try:
            from . import analysis

            dots = []
            for obj in analysis.of_kind(self.doc, analysis.COM_KIND):
                vobj = obj.ViewObject
                if analysis.problem(obj) or vobj is None or not vobj.Visibility:
                    continue
                dots.append((obj.Name, App.Vector(obj.Position), DOT))
            if dots:
                self.com_dots = handles3d.PointDots(
                    self.view, dots, self._com_picked, pixels=marker_core.COM_RADIUS_PX, flat=True
                )
        except Exception as exc:
            warn("Measure: centre of mass: %s" % exc)

    def _com_picked(self, name):
        try:
            obj = self.doc.getObject(name)
            if self._closed or obj is None:
                return
            e = measure.snap_entity(obj.Position, obj.Label)
            if len(self.entities) >= 2:
                self.entities = []
            self.entities.append(e)
            self._sync()
            self._refresh()
        except Exception as exc:
            warn("Measure: centre of mass: %s" % exc)

    def _drop_com_dots(self):
        if self.com_dots is not None:
            try:
                self.com_dots.remove()
            except Exception:
                pass
            self.com_dots = None

    def _drop_dots(self):
        if self.dots is not None:
            try:
                self.dots.remove()
            except Exception:
                pass
            self.dots = None

    # -- the document changed under the dialog ------------------------------------------------
    def document_event(self, closing):
        if closing:
            if self.sketch is not None:
                self.close()
            else:
                hole_common.abandon(self)
            return
        QtCore.QTimer.singleShot(0, self._revalidate)

    def _revalidate(self):
        """After an undo the picked items may be gone or moved: measure them again."""
        try:
            if self._closed:
                return
            fresh = []
            for e in self.entities:
                if e.obj is None:
                    fresh.append(e)
                    continue
                if not hole_common.alive(e.obj):
                    continue
                try:
                    if e.kind == "component":
                        fresh.append(measure.component_entity(e.obj))
                        continue
                    fresh.append(self.entity(e.obj, e.sub, e.point, whole_body=e.kind == "body"))
                except measure.MeasureError:
                    continue
            self.entities = fresh
            self._sync()
            self._refresh()
            self._show_com_dots()
        except Exception as exc:
            warn("Measure: %s" % exc)

    # -- task dialog API ---------------------------------------------------------------------
    def getStandardButtons(self):
        buttons = QtWidgets.QDialogButtonBox.Close
        return getattr(buttons, "value", buttons)

    def accept(self):
        return self.close()

    def reject(self):
        return self.close()

    def finish(self):
        self.close()

    def close(self):
        if self._closed:
            return True
        self.cleanup()
        if self.sketch is not None:
            self._unembed()
            try:
                Gui.Selection.clearSelection()
            except Exception:
                pass
            log("Measure closed (the sketch stays open)")
            return True
        if taskui.current() is self:
            taskui.set_current(None)
        try:
            Gui.Control.closeDialog()
        except Exception:
            pass
        try:
            Gui.Selection.clearSelection()
        except Exception:
            pass
        log("Measure closed")
        return True

    def _unembed(self):
        frame, self.frame = self.frame, None
        if frame is None:
            return
        try:
            frame.hide()
            frame.setParent(None)
            frame.deleteLater()
        except RuntimeError:
            pass  # already gone with the sketch's panel

    def cleanup(self):
        self._closed = True
        if self.pointer is not None:
            self.pointer.stop()
            self.pointer = None
        if self._esc is not None:
            self._esc.remove()
            self._esc = None
        for timer in (self._events, self._hover, self._poll):
            if timer is None:
                continue
            try:
                timer.stop()
            except Exception:
                pass
        for guard in self._guards:
            try:
                guard.remove()
            except Exception:
                pass
        self._guards = []
        if self.watch is not None:
            self.watch.remove()
            self.watch = None
        for kind, callback in self.callbacks:
            try:
                self.view.removeEventCallback(kind, callback)
            except Exception:
                pass
        self.callbacks = []
        if self.observer is not None:
            try:
                Gui.Selection.removeObserver(self.observer)
            except Exception:
                pass
            self.observer = None
        if self.gate is not None:
            hole_common.remove_gate(self.gate)
            self.gate = None
        if self._style is not None:
            try:
                Gui.Selection.setSelectionStyle(self._style)
            except Exception:
                pass
            self._style = None
        self._hold_delete(False)
        self._drop_dots()
        self._drop_com_dots()
        try:
            self.overlay.remove()
        except Exception:
            pass


def end_in_sketch():
    """Another tool of the sketch starts: Measure ends, as every command does."""
    last = MeasurePanel.last
    if last is not None and not last._closed and last.sketch is not None:
        last.close()


def start_in_sketch(sketch):
    """Measure in the sketch being edited, which stays open (see the module text)."""
    last = MeasurePanel.last
    if last is not None and not last._closed and last.sketch is sketch:
        last._restart()  # I again: a new measurement
        return last
    picks = [p for p in hole_common.picks(sketch.Document) if p[0] is sketch]
    panel = MeasurePanel(sketch.Document, initial=picks, sketch=sketch)
    log("Measure started in %s" % sketch.Label)
    return panel


def start():
    sketch = editing_sketch()
    if sketch is not None:
        try:
            return start_in_sketch(sketch)
        except Exception as exc:
            warn("Measure in the sketch: %s" % exc)
            return None
    picks = hole_common.picks()
    if not commands.finish_open_dialog():
        return None
    if App.ActiveDocument is None:
        commands.tell(tr("Open or start a design to measure it."))
        return None
    panel = MeasurePanel(App.ActiveDocument, initial=picks)
    Gui.Control.showDialog(panel)
    log("Measure started")
    return panel


class MeasureCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Measure"),
            "ToolTip": tr("Measure lengths, areas, volumes, distances and angles (I)"),
            "Pixmap": ui_icon_path("measure"),
        }

    def IsActive(self):
        return True

    def Activated(self):
        try:
            start()
        except Exception as exc:
            warn("Measure failed to start: %s" % exc)


COMMANDS = {"Fission180_Measure": MeasureCommand}
