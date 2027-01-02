# SPDX-License-Identifier: LGPL-2.1-or-later
"""INSPECT > Interference, Fusion-style.

Click two or more bodies (a click on a picked body drops it), tick Include Coincident Faces to
also list bodies that only touch, press Compute: every pair that overlaps is listed with the
volume they share, and the shared volume is shown in red (seen through the parts). OK keeps
the result in the browser's Analysis folder (eye to show / hide); it is computed again when
the model changes. Select it in the browser and run Interference again to change it. Cancel /
Esc leave nothing.
"""
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import analysis, bodypick, busy, commands, contact_progress, hole_common, log, measure, preview, warn
from . import ui_icon_path
from .compat import QtCore, QtWidgets
from .neon_scene_core import Live
from .i18n import tjoin, tr, trn

RED = Live((0.92, 0.20, 0.18), "cut")
CONTACT = (0.98, 0.65, 0.20)
AT_ONCE_S = 0.25  # so long an overlap is drawn before anything else goes on ...
SLICE_S = 0.08  # ... then in slices, with the window living between them
PAUSE_MS = 10
SHOW_S = 1.0  # what is ready appears so often


def _triangles(piece):
    """(points, triangles) of one overlap. (Shape.tessellate makes a hundred times as many of a thin curved face.)"""
    size = max(0.01, piece.BoundBox.DiagonalLength / 300.0)
    try:
        import MeshPart

        points, triangles = MeshPart.meshFromShape(
            Shape=piece, LinearDeflection=size, AngularDeflection=0.5, Relative=False
        ).Topology
        if triangles:
            return points, triangles
    except Exception:
        pass
    return piece.tessellate(size)


def _units(doc):
    try:
        from . import browser_ui

        return browser_ui.units(doc)
    except Exception:
        return "mm"


class ViewProviderInterference:
    """Draws the overlaps in red over the parts. Saved documents store
    "fission180.interference_ui.ViewProviderInterference"."""

    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        from pivy import coin

        self.Object = vobj.Object
        self.root = coin.SoSeparator()
        bodypick.on_top(self.root)
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)
        self.content = coin.SoSeparator()
        self.root.addChild(self.content)
        vobj.addDisplayMode(self.root, "Overlap")
        self._update(vobj.Object)

    def _update(self, obj):
        """Draw the overlaps: what a moment allows at once, the rest while the window lives. (A big design has
        thousands of pieces: the window stood still for minutes after the list was there, 2026-12-29.)"""
        self.drawing = None  # (an earlier drawing ends)
        try:
            self.content.removeAllChildren()
            shape = obj.Overlap
            if shape is None or shape.isNull():
                return
            pieces, look = (shape.Solids, (RED, 0.35)) if shape.Solids else (shape.Faces, (CONTACT, 0.2))
            self._material(*look)
            self.drawing = {"obj": obj, "pieces": iter(pieces), "ready": [], "shown": time.monotonic()}
            self._draw(self.drawing, AT_ONCE_S)
        except Exception as exc:
            self.drawing = None
            warn("Interference display: %s" % exc)

    def _draw(self, drawing, budget=SLICE_S):
        try:
            if self.drawing is not drawing or not hole_common.alive(drawing["obj"]):
                return  # (computed again, or gone: Cancel, Undo, a closed design)
            until, over = time.monotonic() + budget, False
            while not over and time.monotonic() < until:
                piece = next(drawing["pieces"], None)
                if piece is None:
                    over = True
                else:
                    drawing["ready"].append(_triangles(piece))
            now = time.monotonic()
            if over or budget == AT_ONCE_S or now - drawing["shown"] > SHOW_S:  # (each time draws the whole view)
                self._show(drawing["ready"])
                drawing["ready"], drawing["shown"] = [], now
            if over:
                self.drawing = None
            else:
                QtCore.QTimer.singleShot(PAUSE_MS, lambda: self._draw(drawing))
        except Exception as exc:
            self.drawing = None
            warn("Interference display: %s" % exc)

    def _material(self, color, transparency):
        from pivy import coin

        material = coin.SoMaterial()
        material.diffuseColor.setValue(*color)
        material.emissiveColor.setValue(*[c * 0.5 for c in color])
        material.transparency.setValue(transparency)
        hints = coin.SoShapeHints()
        hints.vertexOrdering = coin.SoShapeHints.UNKNOWN_ORDERING
        self.content.addChild(material)
        self.content.addChild(hints)

    def _show(self, meshes):
        """One node for all these pieces."""
        from pivy import coin

        points, index = [], []
        for corners, triangles in meshes:
            first = len(points)
            points += [(p.x, p.y, p.z) for p in corners]
            for a, b, c in triangles:
                index += [first + a, first + b, first + c, -1]
        if not index:
            return
        sep = coin.SoSeparator()
        coords = coin.SoCoordinate3()
        coords.point.setValues(0, len(points), points)
        faces = coin.SoIndexedFaceSet()
        faces.coordIndex.setValues(0, len(index), index)
        sep.addChild(coords)
        sep.addChild(faces)
        self.content.addChild(sep)

    def getDisplayModes(self, vobj):
        return ["Overlap"]

    def getDefaultDisplayMode(self):
        return "Overlap"

    def setDisplayMode(self, mode):
        return mode

    def updateData(self, obj, prop):
        if prop == "Overlap":
            self._update(obj)

    def onChanged(self, vobj, prop):
        pass

    def getIcon(self):
        return ui_icon_path("interference")

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def make_view(obj):
    if App.GuiUp and obj.ViewObject is not None:
        ViewProviderInterference(obj.ViewObject)


class InterferencePanel(bodypick.BodyPickPanel):
    title = tr("Interference")
    icon = "interference"
    last = None

    def __init__(self, doc, target=None, initial=()):
        name = (tr("Edit {name}", name=target.Label)) if target is not None else self.title
        super().__init__(doc, name)
        InterferencePanel.last = self
        self.target = target
        self.editing = target is not None
        self.unit = _units(doc)
        self.computed = target is not None
        if target is not None:
            self.picked = [o for o in target.Bodies if o is not None]
        else:
            for obj, _short, _point in initial:
                for body in bodypick.bodies_of_pick(obj):
                    if body not in self.picked:
                        self.picked.append(body)
        self.box = hole_common.SelectionField(self, 0, tr("Select"))
        self.box.button.setObjectName("Fission180Interference_bodies")
        self.box.button.setToolTip(tr("Click the bodies or components to compare (two bodies or more)"))
        self.box.clear.setObjectName("Fission180Interference_clear")
        self.layout.addRow(tr("Bodies"), self.box.widget)
        self.coincident = QtWidgets.QCheckBox(tr("Include Coincident Faces"))
        self.coincident.setObjectName("Fission180Interference_coincident")
        self.coincident.setChecked(bool(target.IncludeCoincident) if target is not None else False)
        self.coincident.toggled.connect(self._coincident_toggled)
        self.layout.addRow(self.coincident)
        self.compute = QtWidgets.QPushButton(tr("Compute"))
        self.compute.setObjectName("Fission180Interference_compute")
        self.compute.clicked.connect(self._compute_clicked)
        self.layout.addRow(self.compute)
        self.table = QtWidgets.QTreeWidget()
        self.table.setObjectName("Fission180Interference_results")
        from .measure_ui import RESULTS_STYLE

        self.table.setStyleSheet(RESULTS_STYLE)
        self.table.setColumnCount(5)
        self.table.setHeaderLabels(["#", tr("Body 1"), tr("Body 2"), tr("Volume"), tr("Create Body")])
        self.table.setRootIsDecorated(False)
        self.table.setMinimumHeight(140)
        self.table.itemChanged.connect(self._row_ticked)
        self.layout.addRow(self.table)
        # Fusion: the overlaps can be kept as bodies of their own (each row, or all)
        self.create_all = QtWidgets.QCheckBox(tr("Create Bodies From Interferences"))
        self.create_all.setObjectName("Fission180Interference_create_all")
        self.create_all.setToolTip(
            tr("On OK, each ticked overlap becomes a new body (a body without history)")
        )
        self.create_all.toggled.connect(self._create_all_toggled)
        self.layout.addRow(self.create_all)
        self._ticking = False
        self.finish_layout()
        self.start_picking()
        self.box.set_active(True)
        if target is not None:
            self.box.set_text(self.picked_text(tr("Select")))
            self._show_results()
        else:
            self.bodies_changed()

    def activate(self, _index):
        self.box.set_active(True)

    def clear_field(self, _index):
        try:
            self.picked = []
            self._sync()
            self.bodies_changed()
        except Exception as exc:
            warn("Interference: %s" % exc)

    def bodies_changed(self):
        self.box.set_text(self.picked_text(tr("Select")))
        self.computed = False
        self.table.clear()
        if len(self.picked) < 2:
            self.hint(tr("Click two or more bodies, then Compute."))
        else:
            self.hint(tr("Press Compute to look for overlaps."))

    def _coincident_toggled(self, _on):
        self.computed = False
        self.table.clear()
        if len(self.picked) >= 2:
            self.hint(tr("Press Compute to look for overlaps."))

    def _compute_clicked(self, *_):
        try:
            self.run()
        except Exception as exc:
            warn("Interference: %s" % exc)
            self.say("⚠ %s" % str(exc))

    @busy.says(tr("Looking for parts that overlap"))
    def run(self):
        """Compare the picked bodies (the Compute button)."""
        if len(self.picked) < 2:
            self.say(tr("Click two or more bodies, then Compute."))
            return False
        if self.target is None or not hole_common.alive(self.target):
            self.target = analysis.make_interference(
                self.doc, self.picked, self.coincident.isChecked()
            )
            make_view(self.target)
        else:
            analysis.set_bodies(self.target, self.picked)
            if bool(self.target.IncludeCoincident) != self.coincident.isChecked():
                self.target.IncludeCoincident = self.coincident.isChecked()
        with contact_progress.window(analysis.COMPARING):
            preview.recompute(self.doc)
        problem = analysis.problem(self.target) or preview.failure(self.target)
        if not problem and analysis.left_out(self.target):  # (never "no interference" without a comparison)
            red = analysis.with_red_steps(self.target)
            problem = (
                tr("The bodies were not compared. Mend the red step in {bodies} first.", bodies=", ".join(red))
                if red
                else tr("The bodies were not compared. Press Compute again.")
            )
        if problem:
            self.table.clear()
            self.say(problem)
            return False
        self.computed = True
        self._show_results()
        return True

    def _show_results(self):
        self._ticking = True
        try:
            self.table.clear()
            found = analysis.results(self.target) if self.target is not None else []
            for i, (a, b, volume) in enumerate(found, start=1):
                text = measure.fmt(volume, "volume", 3, self.unit) if volume > 0 else tr("touching", about="two bodies that touch without overlap")
                row = QtWidgets.QTreeWidgetItem(self.table, [str(i), a, b, text, ""])
                if volume > 0:  # a body can only be made of a shared volume
                    row.setFlags(row.flags() | QtCore.Qt.ItemIsUserCheckable)
                    on = self.create_all.isChecked()
                    row.setCheckState(4, QtCore.Qt.Checked if on else QtCore.Qt.Unchecked)
            for column in range(5):
                self.table.resizeColumnToContents(column)
        finally:
            self._ticking = False
        problem = analysis.problem(self.target) if self.target is not None else ""
        if problem:
            self.say(problem)
        else:
            self._show_results_hint()

    def rows(self):
        return [
            [self.table.topLevelItem(i).text(c) for c in range(4)]
            for i in range(self.table.topLevelItemCount())
        ]

    def _checkable(self):
        """The table rows that can become a body (the overlapping pairs), in order."""
        found = []
        for i in range(self.table.topLevelItemCount()):
            row = self.table.topLevelItem(i)
            if row.flags() & QtCore.Qt.ItemIsUserCheckable:
                found.append(row)
        return found

    def ticked(self):
        """Indices (among the overlapping pairs) of the rows ticked to become bodies."""
        return [
            n for n, row in enumerate(self._checkable()) if row.checkState(4) == QtCore.Qt.Checked
        ]

    def tick_row(self, index, on=True):
        """Tick the Create Body box of overlap `index` (the scenarios click like a person
        would through this)."""
        rows = self._checkable()
        if 0 <= index < len(rows):
            rows[index].setCheckState(4, QtCore.Qt.Checked if on else QtCore.Qt.Unchecked)

    def _row_ticked(self, item, column):
        if self._ticking or column != 4:
            return
        try:
            rows = self._checkable()
            every = bool(rows) and all(r.checkState(4) == QtCore.Qt.Checked for r in rows)
            if self.create_all.isChecked() != every:
                self._ticking = True
                try:
                    self.create_all.setChecked(every)
                finally:
                    self._ticking = False
            self._say_bodies()
        except Exception as exc:
            warn("Interference: %s" % exc)

    def _create_all_toggled(self, on):
        if self._ticking:
            return
        try:
            self._ticking = True
            try:
                for row in self._checkable():
                    row.setCheckState(4, QtCore.Qt.Checked if on else QtCore.Qt.Unchecked)
            finally:
                self._ticking = False
            self._say_bodies()
        except Exception as exc:
            warn("Interference: %s" % exc)

    def _say_bodies(self):
        count = len(self.ticked())
        if count:
            self.hint(
                trn("OK makes {n} body of the shared volume.", "OK makes {n} bodies of the shared volume.", count)
            )
        elif self.computed:
            self._show_results_hint()

    def _show_results_hint(self):
        found = analysis.results(self.target) if self.target is not None else []
        if found:
            text = trn("{n} interference found.", "{n} interferences found.", len(found))
        else:
            text = tr("No interference: the bodies do not overlap.")
        red = analysis.with_red_steps(self.target) if self.target is not None else []
        if red:
            but = (
                tr("But {body} has a red step: compared without that step.", body=red[0])
                if len(red) == 1
                else tr("But {bodies} have a red step: compared without that step.", bodies=", ".join(red))
            )
            self.say(tjoin(" ", [text, but]))
        else:
            self.hint(text)

    def schedule(self):
        pass  # nothing previews by itself: Compute does

    def accept(self):
        if self._closed:
            return True
        try:
            if not self.computed and len(self.picked) >= 2:
                if not self.run():
                    return False
            if self.target is None or not self.computed:
                self.say(tr("Click two or more bodies, then Compute."))
                return False
            label = self.target.Label
            rows = self.ticked()
            made = []
            if rows:
                try:
                    made = analysis.create_bodies(self.target, rows)
                except analysis.AnalysisError as exc:
                    self.say(str(exc))
                    return False
                preview.recompute(self.doc)
            done = self.finish_ok()
            if made:
                log(
                    "%s: %s made of the interference%s"
                    % (label, ", ".join(b.Label for b in made), "" if len(rows) == 1 else "s")
                )
            log("%s kept" % label)
            return done
        except Exception as exc:
            warn("Interference OK: %s" % exc)
            self.say("⚠ %s" % str(exc))
            return False


def selected_analysis():
    for sel in Gui.Selection.getSelectionEx():
        if analysis.is_kind(sel.Object, analysis.INTERFERENCE_KIND):
            return sel.Object
    return None


def start():
    chosen = selected_analysis()
    picks = hole_common.picks()
    if not commands.finish_open_dialog():
        return None
    if App.ActiveDocument is None:
        commands.tell(tr("Open or start a design first."))
        return None
    if chosen is not None:
        return edit(chosen)
    panel = InterferencePanel(App.ActiveDocument, initial=picks)
    Gui.Control.showDialog(panel)
    log("Interference started")
    return panel


def edit(target):
    """Open a stored Interference again (browser double-click, EDITORS). Never raises."""
    try:
        if not commands.finish_open_dialog():
            return None
        panel = InterferencePanel(target.Document, target=target)
        Gui.Control.showDialog(panel)
        return panel
    except Exception as exc:
        warn("Interference could not open: %s" % exc)
        return None


class InterferenceCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Interference"),
            "ToolTip": tr("Find where the bodies you pick overlap"),
            "Pixmap": ui_icon_path("interference"),
        }

    def IsActive(self):
        return True

    def Activated(self):
        try:
            start()
        except Exception as exc:
            warn("Interference failed to start: %s" % exc)


COMMANDS = {"Fission180_Interference": InterferenceCommand}
EDITORS = {"Fission180::" + analysis.INTERFERENCE_KIND: edit}
