# SPDX-License-Identifier: LGPL-2.1-or-later
"""CREATE > Create Flat Pattern of the SHEET METAL tab and the FLAT PATTERN environment
(Fusion's behaviour; flatpattern.py does the work).

Create Flat Pattern: pick the stationary face (a flat top or bottom face of a wall, never an
edge face); the dialog says the flat size or why the part cannot be laid flat. OK makes the
Flat Pattern (one per component, under it in the browser) and opens it: the design's tabs
give way to the FLAT PATTERN tab (Export DXF, Finish Flat Pattern), the folded part is hidden
and the flat part is shown from the top with its bend lines. Finish Flat Pattern goes back.
Double-click the Flat Pattern in the browser (or right-click > Open Flat Pattern) to open it
again; it follows edits of the folded part. Edit Flat Pattern (the browser's right-click menu,
or the FLAT PATTERN tab) lays it from another face: the same dialog, with the face it lies on
picked. Fusion's help only tells to delete the flat pattern and make it again, which also takes
the drawing views made of it away.

Export DXF: the outline, the holes, the bend centre lines (up / down) and extent lines and
bend notes, each on its own layer (flatpattern_dxf), with Fusion's options: Export bend
center lines, Export bend extent lines, Convert Splines to Polylines and its tolerance.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui
import Part

from . import bodies, commands, design_units, flatpattern, log, os_files, surface_pick
from . import taskui, transactions, ui_icon_path, warn
from . import flatpattern_dxf as fdxf
from . import sheetmetal_unfold as unfolder
from .compat import QtCore, QtWidgets
from .unfold_panel import SheetPanel, planar_face
from .i18n import tfmt, tr, trn

STATE = {"fp": None, "doc": None, "hidden": [], "camera": None, "shown": []}


def _later(fn, *args):
    """fn(*args) once the current event is over, never letting an error escape."""

    def run():
        try:
            fn(*args)
        except Exception as exc:
            warn("flat pattern: %s" % exc)

    QtCore.QTimer.singleShot(0, run)


# -- the environment ----------------------------------------------------------------------------
def _ribbon(on):
    try:
        from . import shell

        ribbon = shell.ribbon()
        if ribbon is not None and hasattr(ribbon, "set_flat_pattern_mode"):
            ribbon.set_flat_pattern_mode(on)
    except Exception as exc:
        warn("flat pattern tab: %s" % exc)


def active():
    """The flat pattern open now, or None."""
    fp = STATE["fp"]
    if fp is None:
        return None
    try:
        if not flatpattern.is_flat_pattern(fp):
            raise ValueError("gone")
    except Exception:
        STATE.update(fp=None, doc=None, hidden=[], camera=None)
        _ribbon(False)
        return None
    return fp


def enter(fp):
    """Open the flat pattern: only it is shown, from the top; the FLAT PATTERN tab."""
    try:
        if active() is fp:
            return True
        if active() is not None:
            leave()
        if not commands.finish_open_dialog():
            return False
        doc = fp.Document
        if doc.Name != getattr(App.ActiveDocument, "Name", None):
            App.setActiveDocument(doc.Name)
        gdoc = Gui.getDocument(doc.Name)
        hidden = []
        for obj in doc.Objects:
            if obj is fp or obj.TypeId in ("App::Part", "App::Origin"):
                continue
            if obj.TypeId.startswith("TechDraw::"):
                # (wave 8, ai-behaviour: a drawing page's Visibility is its tab: hiding and
                # showing it again at Finish closed the drawing and brought it back in front
                # of the 3D view, whose camera could then not be put back)
                continue
            vobj = getattr(obj, "ViewObject", None)
            try:
                if vobj is not None and vobj.Visibility:
                    vobj.Visibility = False
                    hidden.append(obj.Name)
            except Exception:
                continue
        camera = None
        try:
            camera = gdoc.ActiveView.getCamera()
        except Exception:
            pass
        STATE.update(fp=fp, doc=doc.Name, hidden=hidden, camera=camera, shown=_show_parents(fp))
        if "Invalid" in list(fp.State) or fp.Shape.isNull() or doc.isTouched():
            # the flat pattern is computed when it opens (after an undo / redo too)
            doc.recompute()
        if fp.ViewObject is not None:
            fp.ViewObject.Visibility = True
        _ribbon(True)
        try:
            gdoc.ActiveView.viewTop()
            gdoc.ActiveView.fitAll()
        except Exception:
            pass
        log("flat pattern %s open" % fp.Label)
        wrong = flatpattern.trouble(fp)
        if wrong:
            commands.tell(wrong)
        return True
    except Exception as exc:
        warn("flat pattern could not open: %s" % exc)
        return False


def _show_parents(fp):
    """The hidden components the flat pattern is in, shown (QA: a flat pattern opened from
    a hidden component showed an empty view); their names, to hide them again after."""
    shown = []
    try:
        from . import components

        parent = components.container_of(fp)
        while parent is not None:
            vobj = getattr(parent, "ViewObject", None)
            if vobj is not None and not vobj.Visibility:
                vobj.Visibility = True
                shown.append(parent.Name)
            parent = components.container_of(parent)
    except Exception as exc:
        warn("flat pattern: its component not shown: %s" % exc)
    return shown


def _hide_parents(doc, names, hidden=True):
    for name in names:
        obj = doc.getObject(name)
        if obj is not None and getattr(obj, "ViewObject", None) is not None:
            obj.ViewObject.Visibility = not hidden


def leave():
    """Finish Flat Pattern: back to the folded part as it was shown."""
    fp = STATE["fp"]
    doc = App.getDocument(STATE["doc"]) if STATE["doc"] in App.listDocuments() else None
    hidden = list(STATE["hidden"])
    camera = STATE["camera"]
    shown = list(STATE.get("shown") or [])
    STATE.update(fp=None, doc=None, hidden=[], camera=None, shown=[])
    _ribbon(False)
    if doc is None:
        return
    try:
        if fp is not None and flatpattern.is_flat_pattern(fp) and fp.ViewObject is not None:
            fp.ViewObject.Visibility = False
        _hide_parents(doc, shown)
        for name in hidden:
            obj = doc.getObject(name)
            if obj is not None and getattr(obj, "ViewObject", None) is not None:
                obj.ViewObject.Visibility = True
        if camera:
            Gui.getDocument(doc.Name).ActiveView.setCamera(camera)
        log("flat pattern closed")
    except Exception as exc:
        warn("finish flat pattern: %s" % exc)


def _show_folded(doc, folded):
    """The objects hidden for the open flat pattern shown again (folded=True), or hidden
    again with the flat shown; the environment's state stays as it is."""
    fp = STATE["fp"]
    _hide_parents(doc, STATE.get("shown") or [], folded)  # the file keeps them hidden
    for name in STATE["hidden"]:
        obj = doc.getObject(name)
        if obj is not None and getattr(obj, "ViewObject", None) is not None:
            obj.ViewObject.Visibility = folded
    if fp is not None and flatpattern.is_flat_pattern(fp) and fp.ViewObject is not None:
        fp.ViewObject.Visibility = not folded


class _DocWatch:
    """Close the environment when its document closes or an undo takes the flat away."""

    def slotDeletedDocument(self, doc):
        try:
            if STATE["doc"] == doc.Name:
                STATE.update(fp=None, doc=None, hidden=[], camera=None)
                _ribbon(False)
        except Exception as exc:
            warn("flat pattern watch: %s" % exc)

    def slotDeletedObject(self, obj):
        try:
            if STATE["fp"] is not None and obj is STATE["fp"]:
                _later(leave)
        except Exception as exc:
            warn("flat pattern watch: %s" % exc)

    def slotStartSaveDocument(self, doc, filename):
        """Saved while the flat pattern is open: the file keeps the folded part shown."""
        try:
            if STATE["doc"] == doc.Name:
                _show_folded(doc, True)
        except Exception as exc:
            warn("flat pattern save: %s" % exc)

    def slotFinishSaveDocument(self, doc, filename):
        try:
            if STATE["doc"] == doc.Name:
                _show_folded(doc, False)
        except Exception as exc:
            warn("flat pattern save: %s" % exc)

    def slotActivateDocument(self, doc):
        """Another design's tab: the open flat pattern is finished (its design keeps the
        folded part shown)."""
        try:
            if STATE["doc"] and doc is not None and doc.Name != STATE["doc"]:
                _later(leave)
        except Exception as exc:
            warn("flat pattern watch: %s" % exc)

    def slotUndoDocument(self, doc):
        self._check(doc)

    def slotRedoDocument(self, doc):
        self._check(doc)

    def _check(self, doc):
        try:
            if STATE["doc"] == doc.Name:
                _later(active)
        except Exception as exc:
            warn("flat pattern watch: %s" % exc)


_WATCH = {"obj": None}


def _install_watch():
    try:
        if _WATCH["obj"] is None:
            _WATCH["obj"] = _DocWatch()
            App.addDocumentObserver(_WATCH["obj"])
    except Exception as exc:
        warn("flat pattern watch: %s" % exc)


_install_watch()


# -- the browser node ---------------------------------------------------------------------------
class ViewProviderFlatPattern:
    """Saved files store "fission180.flatpattern_ui.ViewProviderFlatPattern": never rename."""

    OUTLINE = (0.1, 0.1, 0.12)
    UP = (0.85, 0.15, 0.15)  # bend centre lines folding up (Fusion's help shows them red)
    DOWN = (0.15, 0.35, 0.85)
    EXTENT = (0.45, 0.45, 0.5)

    def __init__(self, vobj):
        vobj.Proxy = self
        try:
            vobj.Visibility = False
        except Exception:
            pass

    def attach(self, vobj):
        self.Object = vobj.Object

    def updateData(self, obj, prop):
        """Bend centre lines red (up) / blue (down), extent lines grey, outline dark."""
        if prop != "Shape":
            return
        try:
            vobj = obj.ViewObject
            if vobj is None or "LineColorArray" not in vobj.PropertiesList:
                return
            kinds = flatpattern.line_kinds(obj)
            edges = obj.Shape.countElement("Edge")  # (counted, not listed)
            colors = [self.OUTLINE] * max(0, edges - len(kinds))
            look = {"up": self.UP, "down": self.DOWN, "extent": self.EXTENT}
            colors += [look[k] for k in kinds]
            if len(colors) == edges and colors:
                vobj.LineColorArray = colors
        except Exception as exc:
            warn("flat pattern colours: %s" % exc)

    def getIcon(self):
        return ui_icon_path("flat_pattern")

    def setEdit(self, vobj, mode=0):
        if mode != 0:
            return None
        _later(enter, vobj.Object)
        return True

    def unsetEdit(self, vobj, mode=0):
        return None

    def doubleClicked(self, vobj):
        _later(enter, vobj.Object)
        return True

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def edit_flat_pattern(fp):
    enter(fp)


def toggle(fp, prop):
    """Browser > Show/Hide Bend Lines or Bend Extents (one undo step)."""
    try:
        if not commands.finish_open_dialog():
            return
        doc = fp.Document
        doc.openTransaction("Show/Hide Bend Lines")  # no-tr
        try:
            setattr(fp, prop, not getattr(fp, prop))
            doc.recompute()
        finally:
            transactions.close(doc)  # the undo step closed even when the recompute failed
    except Exception as exc:
        warn("flat pattern %s: %s" % (prop, exc))


# -- Create Flat Pattern, Edit Flat Pattern -----------------------------------------------------
class CreateFlatPatternPanel(SheetPanel):
    title = tr("Create Flat Pattern")
    icon = "sm_flat_pattern"
    SLOTS = (("face", tr("Stationary Face"), planar_face, False),)
    ASK = tr("Pick a flat top or bottom face of a wall: it lies on XY.")
    square = True

    def __init__(self, doc):
        self.made = None
        self.overlay = None
        super().__init__(doc, self.title)

    def build_fields(self):
        self.add_slot_rows()
        self.info = QtWidgets.QLabel(self.ASK)
        self.info.setWordWrap(True)
        self.layout.addRow(self.info)

    def update(self):
        try:
            self._update()
        except Exception as exc:
            self.say("⚠ %s" % str(exc))

    def _update(self):
        result = self._laid_flat()
        self._picture(result)
        if result is None:
            self.info.setText(self.ASK)
            return
        flat = result.shape.copy()
        flat.transformShape(unfolder.flat_frame(result, self.square))
        bb = flat.BoundBox
        self.say("")
        self.info.setText(
            tr(
                "Flat: {size}, {bends}, thickness {thickness}.",
                size=design_units.size_text(bb.XLength, bb.YLength),
                bends=_bends_text(result.bends),
                thickness=design_units.in_design_units("%.2f mm" % result.thickness),
            )
        )

    def _laid_flat(self):
        """The part laid flat from the picked face, or None (the dialog says why)."""
        face = self.pick("face")
        if not face:
            self.say("")
            return None
        other = self._other_flat()
        if other is not None:
            self.say(
                tr("⚠ This component already has a flat pattern (Fusion keeps one per component): "
                "double-click it in the browser to open it, or right-click it > Edit Flat Pattern "
                "to lay it from another face.")
            )
            return None
        try:
            flatpattern.check_folded(self.body)
            return flatpattern.unfolded(self.body, face, self.base.Shape)[1]
        except (unfolder.UnfoldError, flatpattern.FlatPatternError) as exc:
            self.say("⚠ %s" % str(exc))
            return None

    def _other_flat(self):
        return flatpattern.of_component(self.doc, _container(self.body))

    def _picture(self, result):
        """The flat piece where the part is, spread out from the picked face, see-through with
        its outline and its bend lines; a picture only, clicks go through it."""
        try:
            if self.overlay is not None:
                self.overlay.remove()
                self.overlay = None
            if result is None or self.view is None:
                return
            place = self.body.getGlobalPlacement().toMatrix()
            piece = result.shape.copy()
            piece.transformShape(place, True)
            lines = [Part.makeLine(*[place.multVec(p) for p in b.centre]) for b in result.bends]
            self.overlay = surface_pick.ShapeOverlay(self.view)
            self.overlay.show("piece", [piece], transparency=0.6)
            self.overlay.show("outline", piece.Edges, width=2.0)
            self.overlay.show("bends", lines, color=ViewProviderFlatPattern.UP, width=2.0)
        except Exception as exc:
            warn("flat pattern preview: %s" % exc)

    def cleanup(self):
        self._picture(None)
        super().cleanup()

    def ready(self):
        face = self.pick("face")
        if not face:
            return tr("Pick the stationary face first.")
        try:
            self.made = self.make(face)
        except flatpattern.FlatPatternError as exc:
            return str(exc)
        return None

    def make(self, face):
        return flatpattern.create(self.body, face)

    def feature(self):
        return self.made

    def accept(self):
        ok = super().accept()
        if ok and self.made is not None:
            self.open_flat(self.made)
        return ok

    def open_flat(self, fp):
        if not getattr(self, "_ending_for_another", False):
            _later(_enter_if_free, fp)


def _bends_text(bends):
    """'no bends', '1 bend up', '3 bends (2 up, 1 down)': what another stationary face changes."""
    up = sum(1 for b in bends if b.up)
    down = len(bends) - up
    if up and down:
        return trn(
            "{n} bend ({up} up, {down} down)", "{n} bends ({up} up, {down} down)", len(bends), up=up, down=down
        )
    if up:
        return trn("{n} bend up", "{n} bends up", up)
    return trn("{n} bend down", "{n} bends down", down) if down else unfolder.bends_text(0)


def _enter_if_free(fp):
    """Opened after its dialog closed, but not when another command ended that dialog: opening
    the flat pattern would end that command's own."""
    if not Gui.Control.activeDialog():
        enter(fp)


class EditFlatPatternPanel(CreateFlatPatternPanel):
    """The flat pattern laid from another face of the part, one undo step; everything made of
    it (drawing views, dimensions, its name) stays."""

    title = tr("Edit Flat Pattern")

    def __init__(self, fp, opened=False, shown=()):
        self.flat = fp
        self.square = getattr(fp, flatpattern.SQUARE, False)
        self.opened = opened  # the flat pattern was open: back to it after Cancel too
        self.unhidden = list(shown)  # shown to pick on: hidden again when the dialog closes
        super().__init__(fp.Document)

    def start_from(self):
        body = self.flat.Body
        if not bodies.alive(body) or body.Tip is None:
            return None, None
        return body, body.Tip

    def no_body_text(self):
        return tr("⚠ The part of this flat pattern is gone.")

    def build_fields(self):
        super().build_fields()
        if self.base is not None:
            try:
                self.picks["face"] = [flatpattern.current_face(self.flat)]
            except flatpattern.FlatPatternError:
                pass  # the face is gone: the box waits for another

    def _other_flat(self):
        return None

    def _other_body(self, obj):
        return None  # a flat pattern stays the flat of its own part

    def make(self, face):
        if flatpattern.is_flat_pattern(self.flat) and not flatpattern.lies_on(self.flat, face):
            flatpattern.set_face(self.flat, face)
        return self.flat

    def accept(self):
        ok = super().accept()
        if ok:
            self._hide_again()
        return ok

    def reject(self):
        done = super().reject()
        self._hide_again()
        if self.opened:
            self.open_flat(self.flat)
        return done

    def _hide_again(self):
        names, self.unhidden = self.unhidden, []
        _hide_parents(self.doc, names)


def edit_dialog(fp=None):
    """Edit Flat Pattern of fp, or of the open one."""
    try:
        opened = active()
        fp = fp or opened
        if fp is None:
            commands.tell(tr("Open a flat pattern first: double-click it in the browser."))
            return
        if not commands.finish_open_dialog():
            return
        opened = active()  # (an ended command may have closed it)
        if opened is not None:
            leave()  # the folded part is what is picked on
        doc = fp.Document
        if doc.Name != getattr(App.ActiveDocument, "Name", None):
            App.setActiveDocument(doc.Name)
        shown = _show_parents(fp)
        body = fp.Body
        if bodies.alive(body) and not body.ViewObject.Visibility:
            body.ViewObject.Visibility = True
            shown.append(body.Name)
        Gui.Control.showDialog(EditFlatPatternPanel(fp, opened is fp, shown))
        log("edit flat pattern started")
    except Exception as exc:
        warn("Edit Flat Pattern failed to start: %s" % exc)


def _container(body):
    from . import components

    return components.container_of(body)


# -- Export DXF ---------------------------------------------------------------------------------
def default_path(fp):
    doc = fp.Document
    folder = os.path.dirname(doc.FileName) if doc.FileName else os.path.expanduser("~")
    body = fp.Body.Label if fp.Body is not None else "part"
    return os.path.join(folder, "%s flat pattern.dxf" % body)


class ExportPanel(taskui.Panel):
    """Export Flat Pattern as DXF (the file name, the options, OK writes it)."""

    title = tr("Export DXF")
    icon = "fp_export_dxf"
    last = None

    def __init__(self, fp):
        super().__init__(fp.Document, "Export DXF")
        ExportPanel.last = self
        self.fp = fp
        self.written = None
        self._replace = None  # the existing file OK was pressed for once (OK again replaces)
        row = QtWidgets.QHBoxLayout()
        self.path = QtWidgets.QLineEdit(default_path(fp))
        self.path.setObjectName("Fission180DxfPath")
        browse = QtWidgets.QPushButton("…")
        browse.clicked.connect(self._browse)
        row.addWidget(self.path, 1)
        row.addWidget(browse)
        self.layout.addRow(tr("File"), row)
        opts = fdxf.DEFAULT_OPTIONS
        self.centre = QtWidgets.QCheckBox(tr("Export bend center lines"))
        self.centre.setChecked(opts["center_lines"])
        self.extent = QtWidgets.QCheckBox(tr("Export bend extent lines"))
        self.extent.setChecked(opts["extent_lines"])
        self.polylines = QtWidgets.QCheckBox(tr("Convert Splines to Polylines"))
        self.polylines.setChecked(opts["splines_to_polylines"])
        self.tolerance = taskui.DistanceField(opts["tolerance"])
        for box in (self.centre, self.extent, self.polylines):
            self.layout.addRow(box)
        self.layout.addRow(tr("Tolerance"), self.tolerance.widget)
        self.polylines.toggled.connect(self.tolerance.widget.setEnabled)
        self.tolerance.widget.setEnabled(self.polylines.isChecked())
        self.finish_layout()

    def _browse(self):
        try:
            path, _f = QtWidgets.QFileDialog.getSaveFileName(
                Gui.getMainWindow(), tr("Export DXF"), self.path.text(), tr("DXF (*.dxf)")
            )
            if path:
                self.path.setText(path)
                # the file dialog already asked before replacing a file
                self._replace = path if path.lower().endswith(".dxf") else path + ".dxf"
        except Exception as exc:
            warn("Export DXF browse: %s" % exc)

    def options(self):
        return {
            "center_lines": self.centre.isChecked(),
            "extent_lines": self.extent.isChecked(),
            "splines_to_polylines": self.polylines.isChecked(),
            "tolerance": self.tolerance.value(),
        }

    def accept(self):
        path = self.path.text().strip()
        if not path:
            self.message.setText(tr("⚠ Give the file a name."))
            return False
        target = path if path.lower().endswith(".dxf") else path + ".dxf"
        if os.path.exists(target) and self._replace != target:
            # QA: a name typed in the box replaced an existing file without a word
            self._replace = target
            self.message.setText(tr("⚠ {file} exists: OK again replaces it.", file=os.path.basename(target)))
            return False
        try:
            self.written = flatpattern.export_dxf(self.fp, path, self.options())
        except Exception as exc:
            self.message.setText(tr("⚠ The DXF could not be written: {error}", error=os_files.problem(exc)))
            return False
        said = tr("Flat pattern saved as {file}", file=os.path.basename(self.written))
        wrong = flatpattern.trouble(self.fp)
        commands.tell(tfmt("{said}. {wrong}", said=said, wrong=wrong) if wrong else said)
        return super().accept()


class ExportStepPanel(taskui.Panel):
    """Export the flat pattern as STEP (the file name; OK writes it)."""

    title = tr("Export STEP")
    icon = "fp_export_step"
    last = None

    def __init__(self, fp):
        super().__init__(fp.Document, "Export STEP")
        ExportStepPanel.last = self
        self.fp = fp
        self.written = None
        self._replace = None
        row = QtWidgets.QHBoxLayout()
        self.path = QtWidgets.QLineEdit(os.path.splitext(default_path(fp))[0] + ".step")
        self.path.setObjectName("Fission180StepPath")
        browse = QtWidgets.QPushButton("…")
        browse.clicked.connect(self._browse)
        row.addWidget(self.path, 1)
        row.addWidget(browse)
        self.layout.addRow(tr("File"), row)
        note = QtWidgets.QLabel(tr("The flat solid at full size, for CAM or a cutting shop's CAD."))
        note.setWordWrap(True)
        self.layout.addRow(note)
        self.finish_layout()

    def _browse(self):
        try:
            path, _f = QtWidgets.QFileDialog.getSaveFileName(
                Gui.getMainWindow(), tr("Export STEP"), self.path.text(), tr("STEP (*.step *.stp)")
            )
            if path:
                self.path.setText(path)
                self._replace = _with_step_suffix(path)
        except Exception as exc:
            warn("Export STEP browse: %s" % exc)

    def accept(self):
        path = self.path.text().strip()
        if not path:
            self.message.setText(tr("⚠ Give the file a name."))
            return False
        target = _with_step_suffix(path)
        if os.path.exists(target) and self._replace != target:
            self._replace = target
            self.message.setText(tr("⚠ {file} exists: OK again replaces it.", file=os.path.basename(target)))
            return False
        try:
            self.written = flatpattern.export_step(self.fp, target)
        except Exception as exc:
            self.message.setText(tr("⚠ The STEP file could not be written: {error}", error=os_files.problem(exc)))
            return False
        said = tr("Flat pattern saved as {file}", file=os.path.basename(self.written))
        wrong = flatpattern.trouble(self.fp)
        commands.tell(tfmt("{said}. {wrong}", said=said, wrong=wrong) if wrong else said)
        return super().accept()


def _with_step_suffix(path):
    return path if path.lower().endswith((".step", ".stp")) else path + ".step"


def export_step_dialog(fp=None):
    try:
        fp = fp or active()
        if fp is None:
            commands.tell(tr("Open a flat pattern first (double-click it in the browser)."))
            return
        if not commands.finish_open_dialog():
            return
        Gui.Control.showDialog(ExportStepPanel(fp))
    except Exception as exc:
        warn("Export STEP failed to start: %s" % exc)


def export_dialog(fp=None):
    try:
        fp = fp or active()
        if fp is None:
            commands.tell(tr("Open a flat pattern first (double-click it in the browser)."))
            return
        if not commands.finish_open_dialog():
            return
        Gui.Control.showDialog(ExportPanel(fp))
    except Exception as exc:
        warn("Export DXF failed to start: %s" % exc)


# -- commands -----------------------------------------------------------------------------------
def _start_create():
    try:
        if not commands.finish_open_dialog():
            return
        doc = App.ActiveDocument
        if doc is None:
            return
        from . import sheetmetal

        if not sheetmetal.sheet_metal_bodies(doc):
            commands.tell(
                tr("A flat pattern is made of a sheet metal body: make a Flange or use Convert "
                "to Sheet Metal first.")
            )
            return
        Gui.Control.showDialog(CreateFlatPatternPanel(doc))
        log("create flat pattern started")
    except Exception as exc:
        warn("Create Flat Pattern failed to start: %s" % exc)


class CreateFlatPatternCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Create Flat Pattern"),
            "ToolTip": tr("Lay the sheet metal part flat from a top or bottom face"),
            "Pixmap": ui_icon_path("sm_flat_pattern"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        _start_create()


class EditFlatPatternCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Edit Flat Pattern"),
            "ToolTip": tr("Lay the open flat pattern from another top or bottom face"),
            "Pixmap": ui_icon_path("sm_flat_pattern"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        edit_dialog()


class ExportDxfCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Export DXF"),
            "ToolTip": tr("The open flat pattern as DXF, bend lines on their own layers"),
            "Pixmap": ui_icon_path("fp_export_dxf"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        export_dialog()


class ExportStepCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Export STEP"),
            "ToolTip": tr("The open flat pattern as a STEP solid, at full size"),
            "Pixmap": ui_icon_path("fp_export_step"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        export_step_dialog()


class FinishFlatPatternCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Finish Flat Pattern"),
            "ToolTip": tr("Back to the folded part"),
            "Pixmap": ui_icon_path("fp_finish"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            if not commands.finish_open_dialog():
                return
            leave()
        except Exception as exc:
            warn("Finish Flat Pattern: %s" % exc)


COMMANDS = {
    "Fission180_CreateFlatPattern": CreateFlatPatternCommand,
    "Fission180_EditFlatPattern": EditFlatPatternCommand,
    "Fission180_FlatPatternExportDXF": ExportDxfCommand,
    "Fission180_FlatPatternExportSTEP": ExportStepCommand,
    "Fission180_FinishFlatPattern": FinishFlatPatternCommand,
}
EDITORS = {"Fission180::FlatPattern": edit_flat_pattern}
