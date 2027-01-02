# SPDX-License-Identifier: LGPL-2.1-or-later
"""Export, 3D Print and Export Everything: the dialogs (Fusion's File > Export, Utilities >
Make > 3D Print, Save As Mesh). The file work is in export.py. Spec and sources:
docs/fission180/parity/insert-export.md."""

import os
import shutil
import sys
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies, busy, commands, export, log, os_files, slicer_core, ui_icon, ui_icon_path, warn
from .compat import QtCore, QtGui, QtWidgets
from .number_box import NumberBox
from .i18n import tr, trn

# Tests replace these: the folder opener, the slicer starter, the file / folder / program
# dialogs, and where 3D Print looks for slicers (SLICER_ENV: {"PATH": ..., "HOME": ...}).
OPEN_FOLDER = None
START_PROGRAM = None
SAVE_DIALOG = None
FOLDER_DIALOG = None
PROGRAM_DIALOG = None
SLICER_ENV = None
PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180"  # no-tr
NOTE_STYLE = "color: #9fb3c8;"
COUNT_TURN_S = 0.04  # so long the triangles of a big design are counted before the window gets its turn
# QUEST HOOK (fission180/quest_shell.py sets it False on the Quest; True on a PC): the Quest has no
# file browser to open and no slicer program to start. There the "Open the folder" boxes are
# unticked and hidden (the export's message says where the file is), open_folder only logs where
# the files are, 3D Print and Save As Mesh save a file only, and the Export dialog offers no DWG
# (it needs a converter program on a PC).
DESKTOP = True
# PHONE HOOK (fission180/quest_shell.py sets it to quest_shell_core.PHONE on a phone or tablet,
# flat mode; None on a PC): the Export dialog offers no DWG there either (a converter program on a
# PC writes it); the rest is as on a PC.
LEAVE_OUT = None


def open_folder(path):
    """Show the folder in the system's file browser (Fusion's 'open folder' after an export)."""
    try:
        if not DESKTOP or _on_the_quest():
            # VR is the only screen there: no file browser to show (Android would open one
            # outside VR, or nothing). The tell after an export already says where it went.
            from . import quest_shell_core

            log(quest_shell_core.saved_in_text(path))
            return
        if OPEN_FOLDER is not None:
            OPEN_FOLDER(path)
            return
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))
    except Exception as exc:
        warn("could not open the folder %s: %s" % (path, exc))


def _on_the_quest():
    try:
        from . import quest_mode

        return quest_mode.active()
    except Exception:
        return False


def _no_row(form, widget):
    """The Quest: a dialog's row taken out of sight (its label too, when it has one)."""
    try:
        form.setRowVisible(widget, False)
    except Exception:  # (a Qt before 6.4: the widget and its label hidden one by one)
        widget.setVisible(False)
        label = form.labelForField(widget)
        if label is not None:
            label.setVisible(False)


def start_program(command):
    """Start the slicer with the file (detached, so Fission 180 goes on)."""
    if START_PROGRAM is not None:
        return START_PROGRAM(command)
    program, args = command[0], [str(a) for a in command[1:]]
    if slicer_core.opened_by_windows(program, sys.platform):
        try:
            os.startfile(program, "open", slicer_core.windows_arguments(args))
        except OSError as exc:
            raise export.ExportError(
                tr(
                    "The slicer could not be started: {program} ({error})", program=program, error=str(exc)
                )
            )
        return True
    process = QtCore.QProcess()
    process.setProgram(program)
    process.setArguments(args)
    environment = QtCore.QProcessEnvironment()
    for name, value in os_files.program_environment(os.environ).items():
        environment.insert(name, value)
    process.setProcessEnvironment(environment)
    ok = process.startDetached()
    if isinstance(ok, tuple):  # some PySide versions also give the process id
        ok = ok[0]
    if not ok:
        raise export.ExportError(tr("The slicer could not be started: {program}", program=command[0]))
    return ok


def _save_dialog(title, start, filter_text):
    if SAVE_DIALOG is not None:
        return SAVE_DIALOG(title, start, filter_text)
    path, _ = QtWidgets.QFileDialog.getSaveFileName(Gui.getMainWindow(), title, start, filter_text)
    return path or None


def _folder_dialog(title, start):
    if FOLDER_DIALOG is not None:
        return FOLDER_DIALOG(title, start)
    path = QtWidgets.QFileDialog.getExistingDirectory(Gui.getMainWindow(), title, start)
    return path or None


def _home(doc):
    if doc is not None and doc.FileName:
        return os.path.dirname(doc.FileName)
    try:
        folder = App.ParamGet(PREFS).GetString("LastExportFolder", "")
        if folder and os.path.isdir(folder):
            return folder
    except Exception:
        pass
    try:  # (wave 7) then the folder open in the Data Panel or the project folder: it was
        # the home folder (book parity report: Save As DXF "opens in the home folder")
        from . import versions_ui

        return versions_ui.start_folder(doc)
    except Exception:
        return os.path.expanduser("~")


def _remember_folder(path):
    try:
        App.ParamGet(PREFS).SetString("LastExportFolder", os.path.dirname(path))
    except Exception:
        pass


def _start_at_design_unit(combo, doc):
    """Unit Type starts at the design's own unit (an inch design's mesh counts in inches), as
    the parity doc promises; it always started at Millimeter."""
    try:
        from . import design_units

        combo.setCurrentText(export.unit_name_for(design_units.length_unit(doc)))
    except Exception as exc:
        warn("Export: unit type: %s" % exc)


def _design_name(doc):
    if doc.FileName:
        return os.path.splitext(os.path.basename(doc.FileName))[0]
    return doc.Label


def files_label(written):
    """How an export's message names what it wrote: "two.stl", or "3 files" (One File Per
    Body). `written`: [(path, triangles or None)] or [path]."""
    paths = [w[0] if isinstance(w, (list, tuple)) else w for w in written or []]
    if len(paths) == 1:
        return os.path.basename(paths[0])
    return trn("{n} file", "{n} files", len(paths))


# -- the bodies list ---------------------------------------------------------------------------
class BodyList(QtWidgets.QListWidget):
    """Fusion's Selection: the bodies to export, ticked. Pre-ticked from the selection, else
    all shown bodies."""

    def __init__(self, doc, on_change):
        super().__init__()
        self.doc = doc
        self.setMaximumHeight(110)
        selected = {sel.ObjectName for sel in Gui.Selection.getSelectionEx()}
        for sel in Gui.Selection.getSelectionEx():
            body = bodies.body_of(sel.Object)
            if body is not None:
                selected.add(body.Name)
        for body in export.exportable_bodies(doc, names={o.Name for o in doc.Objects}):
            item = QtWidgets.QListWidgetItem(body.Label)
            item.setData(QtCore.Qt.UserRole, body.Name)
            item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
            tick = body.Name in selected if selected else bodies.on_screen(body)
            item.setCheckState(QtCore.Qt.Checked if tick else QtCore.Qt.Unchecked)
            self.addItem(item)
        self.itemChanged.connect(lambda *_: on_change())

    def chosen(self):
        names = []
        for i in range(self.count()):
            item = self.item(i)
            if item.checkState() == QtCore.Qt.Checked:
                names.append(item.data(QtCore.Qt.UserRole))
        return [self.doc.getObject(n) for n in names if self.doc.getObject(n) is not None]

    def tick_all(self, on):
        for i in range(self.count()):
            self.item(i).setCheckState(QtCore.Qt.Checked if on else QtCore.Qt.Unchecked)

    def tick_shown(self):
        """The shown bodies ticked, the hidden ones (also in a hidden component) not: what
        Whole design exports."""
        for i in range(self.count()):
            obj = self.doc.getObject(self.item(i).data(QtCore.Qt.UserRole))
            on = obj is not None and bodies.on_screen(obj)
            self.item(i).setCheckState(QtCore.Qt.Checked if on else QtCore.Qt.Unchecked)


class _RefinementRows:
    """Refinement Low / Medium / High / Custom with Surface and Normal Deviation, and the
    Number of Triangles, as in Fusion's mesh dialogs."""

    def __init__(self, form, on_change):
        self.on_change = on_change
        self.level = QtWidgets.QComboBox()
        self.level.addItems(export.REFINEMENTS)
        self.level.setCurrentText(export.DEFAULT_REFINEMENT)
        self.level.currentIndexChanged.connect(lambda *_: self._level_changed())
        form.addRow(tr("Refinement"), self.level)
        # (wave 7) shown in the design's units (an inch design read " mm"); the values
        # this row gives out stay millimetres
        self.unit, self.per_unit = "mm", 1.0
        try:
            from . import browser_core, design_units

            self.unit = design_units.length_unit()
            self.per_unit = float(browser_core.MM_PER_UNIT.get(self.unit, 1.0))
        except Exception:
            self.unit, self.per_unit = "mm", 1.0
        self.surface = NumberBox()
        self.surface.setDecimals(4 if self.per_unit == 1.0 else 6)
        self.surface.setRange(0.0001 / self.per_unit, 100.0 / self.per_unit)
        self.surface.setSuffix(" " + self.unit)
        self.surface.setKeyboardTracking(False)
        self.normal = NumberBox()
        self.normal.setDecimals(1)
        self.normal.setRange(0.1, 90.0)
        self.normal.setSuffix(" °")
        self.normal.setKeyboardTracking(False)
        form.addRow(tr("Surface Deviation"), self.surface)
        form.addRow(tr("Normal Deviation"), self.normal)
        self.triangles = QtWidgets.QLabel("")
        form.addRow(tr("Number of Triangles"), self.triangles)
        self.surface.valueChanged.connect(lambda *_: self._custom_changed())
        self.normal.valueChanged.connect(lambda *_: self._custom_changed())
        self._level_changed()

    def _level_changed(self):
        level = self.level.currentText()
        custom = level == "Custom"
        if not custom:
            surface, normal = export.REFINEMENT[level]
            self.surface.blockSignals(True)
            self.normal.blockSignals(True)
            self.surface.setValue(surface / self.per_unit)
            self.normal.setValue(normal)
            self.surface.blockSignals(False)
            self.normal.blockSignals(False)
        self.surface.setEnabled(custom)
        self.normal.setEnabled(custom)
        self.on_change()

    def _custom_changed(self):
        if self.level.currentText() == "Custom":
            self.on_change()

    def values(self):
        return (
            self.level.currentText(),
            self.surface.value() * self.per_unit,
            self.normal.value(),
        )

    def set_triangles(self, count, more=False):
        """`more`: some bodies are not counted yet."""
        text = "" if count is None else "{:,}".format(count).replace(",", " ")
        self.triangles.setText(tr("{count} and counting", count=text) if more and text else text)


class _MeshDialog(QtWidgets.QDialog):
    """What the Export (mesh types) and 3D Print dialogs share."""

    last = None

    def __init__(self, doc, title, icon):
        super().__init__(Gui.getMainWindow())
        type(self).last = self
        self.doc = doc
        self.setWindowTitle(title)
        self.setWindowIcon(ui_icon(icon))
        self.setModal(False)
        self.form = QtWidgets.QFormLayout(self)
        self.message = QtWidgets.QLabel("")
        self.message.setWordWrap(True)
        self.message.setStyleSheet("color: #ff8a80;")
        self._count_timer = QtCore.QTimer(self)
        self._count_timer.setSingleShot(True)
        self._count_timer.setInterval(150)
        self._count_timer.timeout.connect(self._count)
        self._counting = None  # what is counted, body by body, in turns of COUNT_TURN_S
        export.MESHES.hold()  # (what was counted is what is written)
        self.finished.connect(self._no_more_counting)

    def _no_more_counting(self, *_result):
        self._count_timer.stop()
        self._counting = None
        export.MESHES.let_go()

    def say(self, text):
        self.message.setText(("⚠ " + text) if text else "")

    def schedule_count(self):
        self._count_timer.start()

    def _count(self):
        """The Number of Triangles at the current refinement: a big design's grows while its bodies are turned into
        triangles, a few at a time, and the window lives meanwhile."""
        self._counting = None
        try:
            if not hasattr(self, "refinement") or not self.isVisible():
                return
            if not self.is_mesh():
                self.refinement.set_triangles(None)
                return
            chosen = self.bodies.chosen()
            if not chosen:
                self.refinement.set_triangles(0)
                return
            self._counting = {"names": [b.Name for b in chosen], "values": self.refinement.values(), "count": 0}
            self._count_on(self._counting)
        except Exception as exc:
            warn("triangle count: %s" % exc)

    def _count_on(self, job):
        if job is not self._counting:
            return  # (another refinement or another tick meanwhile, or the dialog went)
        try:
            level, surface, normal = job["values"]
            until = time.monotonic() + COUNT_TURN_S
            while job["names"] and time.monotonic() < until:
                body = self.doc.getObject(job["names"].pop(0))
                if body is not None:
                    job["count"] += export.body_triangles([body], level, surface, normal)
            self.refinement.set_triangles(job["count"], bool(job["names"]))
            if job["names"]:
                QtCore.QTimer.singleShot(0, lambda: self._count_on(job))
            else:
                self._counting = None
        except export.ExportError as exc:
            self._counting = None
            self.refinement.set_triangles(None)
            self.say(str(exc))
        except Exception as exc:
            self._counting = None
            warn("triangle count: %s" % exc)

    def is_mesh(self):
        return True


# ============================================================================ Export
WHOLE = tr("Whole design")
SELECTED = tr("Selected bodies")
COMPONENT = tr("A component")
MESH_KINDS = ("stl", "stl_ascii", "3mf", "obj", "usdz", "usda", "fbx")


class ExportDialog(_MeshDialog):
    """Fusion's Export: Name, Type, Location (and, for mesh types, what Save As Mesh offers:
    Unit Type, Structure, Refinement). Exports the whole design (STEP keeps its components),
    the ticked bodies or one component; DXF / DWG take the sketch or flat face picked.
    `preset`: a body or component to export (Save As Mesh from the browser); `mesh`: start
    on a mesh type."""

    def __init__(self, doc, preset=None, mesh=False):
        super().__init__(doc, tr("Export"), "export")
        from . import components, exchange_core

        self.exchange_core = exchange_core
        form = self.form
        self.what = QtWidgets.QComboBox()
        self.what.addItems([WHOLE, SELECTED, COMPONENT])
        form.addRow(tr("Export"), self.what)
        self.bodies = BodyList(doc, self.schedule_count)
        form.addRow(tr("Bodies"), self.bodies)
        self.component = QtWidgets.QComboBox()
        self.component_list = components.list_components(doc)
        for comp in self.component_list:
            self.component.addItem(comp.Label, comp.Name)
        self.component.currentIndexChanged.connect(lambda *_: self.schedule_count())
        form.addRow(tr("Component"), self.component)
        self.flat = None
        try:
            from . import exchange_ui

            self.flat = exchange_ui.selected_flat()
        except Exception:
            self.flat = None
        flat_row = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(flat_row)
        row.setContentsMargins(0, 0, 0, 0)
        self.flat_label = QtWidgets.QLabel("")
        self.flat_label.setWordWrap(True)
        self.use_selection = QtWidgets.QPushButton(tr("Use Selection"))
        self.use_selection.setToolTip(
            tr("Pick a sketch (browser or window) or a flat face, then click")
        )
        self.use_selection.clicked.connect(lambda *_: self._take_selection())
        row.addWidget(self.flat_label, 1)
        row.addWidget(self.use_selection)
        self.flat_caption = QtWidgets.QLabel(tr("Sketch or face"))
        form.addRow(self.flat_caption, flat_row)
        preselected = bool(Gui.Selection.getSelectionEx())
        self.what.setCurrentText(SELECTED if preselected else WHOLE)
        self.type = QtWidgets.QComboBox()
        types = [entry[0] for entry in exchange_core.EXPORT_TYPES]
        if not DESKTOP:  # (the Quest: no DWG)
            from . import quest_shell_core

            types = quest_shell_core.export_types(types)
        if LEAVE_OUT is not None:  # (a phone or tablet: no DWG either)
            types = LEAVE_OUT.export_types(types)
        self.type.addItems(types)
        if self.flat is not None and self.flat[0].TypeId == "Sketcher::SketchObject":
            self.type.setCurrentText("DXF")
        form.addRow(tr("Type"), self.type)
        self.unit = QtWidgets.QComboBox()
        self.unit.addItems(export.UNIT_NAMES)
        _start_at_design_unit(self.unit, doc)
        form.addRow(tr("Unit Type"), self.unit)
        self.structure = QtWidgets.QComboBox()
        self.structure.addItems(export.STRUCTURES)
        form.addRow(tr("Structure"), self.structure)
        self.refinement = _RefinementRows(form, self.schedule_count)
        self.name = QtWidgets.QLineEdit(export.safe_name(_design_name(doc)))
        form.addRow(tr("Name"), self.name)
        location = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(location)
        row.setContentsMargins(0, 0, 0, 0)
        self.folder = QtWidgets.QLineEdit(_home(doc))
        browse = QtWidgets.QToolButton()
        browse.setText("…")
        browse.clicked.connect(self._browse)
        row.addWidget(self.folder, 1)
        row.addWidget(browse)
        form.addRow(tr("Location"), location)
        self.open_folder = QtWidgets.QCheckBox(tr("Open the folder afterwards"))
        self.open_folder.setChecked(DESKTOP)  # (the Quest: no folder window to open)
        form.addRow(self.open_folder)
        if not DESKTOP:
            _no_row(form, self.open_folder)
        self.note = QtWidgets.QLabel("")
        self.note.setWordWrap(True)
        self.note.setStyleSheet(NOTE_STYLE)
        form.addRow(self.note)
        self.get_dwg = QtWidgets.QPushButton(tr("Get a DWG Converter..."))
        self.get_dwg.setObjectName("Fission180GetDwg")
        self.get_dwg.setAutoDefault(False)
        self.get_dwg.clicked.connect(lambda *_: self._get_dwg())
        self.get_dwg.hide()
        form.addRow(self.get_dwg)
        form.addRow(self.message)
        buttons = QtWidgets.QDialogButtonBox()
        self.export_button = buttons.addButton(tr("Export"), QtWidgets.QDialogButtonBox.AcceptRole)
        buttons.addButton(QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.run)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        if preset is not None:
            self._preset(preset, mesh)
        self.what.currentIndexChanged.connect(lambda *_: self._what_changed())
        self.type.currentIndexChanged.connect(lambda *_: self._type_changed())
        self._show_flat()
        self._type_changed()
        if self.bodies.count() == 0:
            self.say(tr("There is no body with a solid to export yet."))

    def _preset(self, obj, mesh):
        from . import components

        if components.is_component(obj):
            index = self.component.findData(obj.Name)
            if index >= 0:
                self.component.setCurrentIndex(index)
            self.what.setCurrentText(COMPONENT)
        else:
            for i in range(self.bodies.count()):
                item = self.bodies.item(i)
                tick = item.data(QtCore.Qt.UserRole) == obj.Name
                item.setCheckState(QtCore.Qt.Checked if tick else QtCore.Qt.Unchecked)
            self.what.setCurrentText(SELECTED)
        self.name.setText(export.safe_name(obj.Label))
        if mesh:
            self.type.setCurrentText("3MF")

    def kind(self):
        return self.exchange_core.export_kind(self.type.currentText())

    def is_mesh(self):
        return self.kind() in MESH_KINDS

    def is_flat(self):
        return self.kind() in self.exchange_core.FLAT_KINDS

    def _take_selection(self):
        try:
            from . import exchange_ui

            found = exchange_ui.selected_flat()
            if found is None:
                self.say(tr("Pick a sketch (in the browser or the window) or a flat face first."))
            else:
                self.flat = found
                self.say("")
            self._show_flat()
        except Exception as exc:
            warn("export: %s" % exc)

    def _show_flat(self):
        if self.flat is None:
            self.flat_label.setText(tr("(pick a sketch or a flat face, then Use Selection)"))
        else:
            obj, sub = self.flat
            self.flat_label.setText(obj.Label + (" " + sub if sub else ""))

    def is_design(self):
        return self.kind() in self.exchange_core.DESIGN_KINDS

    def _what_changed(self):
        what = self.what.currentText()
        flat = self.is_flat() or self.is_design()  # (the design file: always all of it)
        self.what.setEnabled(not flat)
        self.bodies.setEnabled(what == SELECTED and not flat)
        self.component.setEnabled(what == COMPONENT and not flat)
        if what == WHOLE:
            self.bodies.tick_shown()  # (what Whole design exports: hidden bodies are not)
        if what == COMPONENT and not self.component_list:
            self.say(tr("The design has no components."))
        self.schedule_count()

    def _type_changed(self):
        mesh = self.is_mesh()
        flat = self.is_flat()
        for widget in (
            self.unit,
            self.structure,
            self.refinement.level,
            self.refinement.surface,
            self.refinement.normal,
            self.refinement.triangles,
        ):
            widget.setEnabled(
                mesh
                and (
                    widget is not self.refinement.surface
                    and widget is not self.refinement.normal
                    or self.refinement.level.currentText() == "Custom"
                )
            )
        self.flat_caption.setEnabled(flat)
        self.flat_label.setEnabled(flat)
        self.use_selection.setEnabled(flat)
        kind = self.kind()
        note = ""
        self.get_dwg.hide()
        if kind == "step":
            note = tr("STEP keeps the components, their names and colours.")
        elif kind == "iges":
            note = tr("IGES keeps the solids, not the components.")
        elif kind == "sat":
            note = (
                tr("SAT keeps the solids, not the components, and takes bodies with flat faces only "
                "(how curved ones are written is not published): for those export STEP.")
            )
        elif kind == "fbx":
            note = (
                tr("FBX (Blender, Unity, 3ds Max...): the bodies as meshes with their names and "
                "colours. The file says its unit and that Z is up.")
            )
        elif kind == "design":
            note = (
                tr("The whole design with its timeline, sketches, parameters and hidden bodies, "
                "as a file Fission 180 opens (like Fusion's archive).")
            )
        elif kind == "dwg":
            from . import exchange

            if exchange.dwg_converter() is None:
                note = self.exchange_core.DWG_NONE
                self.get_dwg.show()
        elif kind == "usdz":
            note = (
                tr("USDZ is for AR viewers (a phone's AR view): the bodies as meshes with their "
                "colours, in metres with Y up whatever the Unit Type.")
            )
        elif kind == "usda":
            note = (
                tr("USDA is USD as text (Blender, Omniverse...): the bodies as meshes with their "
                "names and colours, in metres with Y up whatever the Unit Type.")
            )
        elif flat:
            note = (
                tr("DXF writes the picked sketch's curves (or a flat face's edges) in 2D, in the "
                "design's units.")
            )
        self.note.setText(note)
        self._what_changed()

    def _get_dwg(self):
        try:
            from . import dwg_ui

            dwg_ui.ask(self._type_changed)
        except Exception as exc:
            warn("export: %s" % exc)

    def _browse(self):
        folder = _folder_dialog(tr("Export to"), self.folder.text() or _home(self.doc))
        if folder:
            self.folder.setText(folder)

    def chosen_component(self):
        name = self.component.currentData()
        return self.doc.getObject(name) if name else None

    def chosen_bodies(self):
        what = self.what.currentText()
        if what == WHOLE:
            return export.exportable_bodies(self.doc)
        if what == COMPONENT:
            from . import exchange

            return exchange.mesh_bodies_of(self.doc, self.chosen_component())
        return [b for b in self.bodies.chosen() if export.can_export(b)]

    def run(self, path=None):
        """Export (the button). `path` skips the Name / Location rows (tests)."""
        try:
            fmt = self.type.currentText()
            if path is None:
                folder = self.folder.text().strip() or _home(self.doc)
                name = export.safe_name(self.name.text(), "design")
                path = os.path.join(folder, name + self.exchange_core.export_extension(fmt))
            written = self.export_to(path, fmt)
            self.say("")
            _remember_folder(path)
            if self.open_folder.isChecked():
                open_folder(os.path.dirname(path))
            commands.tell(
                trn(
                    "Exported {n} file to {folder}",
                    "Exported {n} files to {folder}",
                    len(written),
                    folder=os.path.dirname(path),
                )
            )
            self.accept()
            self.report(written, fmt)
            return written
        except (export.ExportError, self.exchange_core.ExchangeError) as exc:
            self.say(str(exc))
        except Exception as exc:
            warn("Export failed: %s" % exc)
            self.say(tr("The export failed: {error}", error=str(exc)))
        return None

    def report(self, written, fmt):
        """Say what the file leaves out (export_report_ui: a short message over the view,
        nothing when nothing is lost). Never raises."""
        try:
            from . import export_report_ui

            kind = self.kind()
            what = self.what.currentText()
            options = {}
            if kind in self.exchange_core.DESIGN_KINDS:
                return  # the whole design: nothing is left out
            if kind in self.exchange_core.FLAT_KINDS:
                objects = self.flat
            elif what == COMPONENT:
                objects = self.chosen_component()
            elif what == SELECTED:
                objects = self.chosen_bodies()
            else:
                objects = None
            if kind in MESH_KINDS:
                level, surface, normal = self.refinement.values()
                options = {
                    "unit": self.unit.currentText(),
                    "per_body": self.structure.currentText() == "One File Per Body",
                    "level": level,
                    "surface": surface,
                    "normal": normal,
                }
            export_report_ui.report_losses(self.doc, objects, fmt, files_label(written), **options)
        except Exception as exc:
            warn("export report: %s" % exc)

    @busy.says(lambda self, path, *_, **__: tr("Exporting {path}", path=os.path.basename(path)))
    def export_to(self, path, fmt, chosen=None):
        from . import exchange

        core = self.exchange_core
        kind = core.export_kind(fmt)
        what = self.what.currentText()
        if kind in core.DESIGN_KINDS:
            return [(exchange.export_design(self.doc, path), None)]
        if kind in core.FLAT_KINDS:
            if self.flat is None:
                raise core.ExchangeError(
                    tr("DXF and DWG take a sketch or a flat face: pick one, then Use Selection.")
                )
            if kind == "dxf":
                return [(exchange.export_dxf(self.flat, path), None)]
            return [(exchange.export_dwg(self.flat, path), None)]
        component = self.chosen_component() if what == COMPONENT else None
        if what == COMPONENT and component is None:
            raise export.ExportError(tr("Pick the component to export."))
        if kind in core.CAD_KINDS:
            if what == SELECTED:
                picked = chosen if chosen is not None else self.chosen_bodies()
                if not picked:
                    raise export.ExportError(tr("Tick at least one body (or switch to Whole design)."))
                return [(exchange.export_cad(self.doc, kind, path, "bodies", chosen=picked), None)]
            scope = "component" if component is not None else "design"
            return [(exchange.export_cad(self.doc, kind, path, scope, target=component), None)]
        picked = chosen if chosen is not None else self.chosen_bodies()
        if not picked:
            raise export.ExportError(tr("Tick at least one body (or switch to Whole design)."))
        level, surface, normal = self.refinement.values()
        return export.export_mesh_files(
            self.doc,
            picked,
            fmt,
            path,
            level,
            surface,
            normal,
            unit=self.unit.currentText(),
            per_body=self.structure.currentText() == "One File Per Body",
            frame=exchange.component_frame(component) if component is not None else None,
        )


# ============================================================================ 3D Print
def _runnable(path):
    """A program that can be started: a file (executable outside Windows) or a macOS .app."""
    try:
        if not path:
            return False
        if os.path.isdir(path):
            return path.lower().endswith(".app")
        if not os.path.isfile(path):
            return False
        return sys.platform.startswith("win") or os.access(path, os.X_OK)
    except Exception:
        return False


def found_slicers():
    """[(id, name, program)] of the slicers on this computer (slicer_core's rules: the usual
    install folders and the PATH; nothing is started). Tests set SLICER_ENV to look in a
    folder of their own instead of the machine's."""
    try:
        if not DESKTOP:  # (the Quest: no slicer programs; 3D Print saves a file)
            return []
        if SLICER_ENV is not None:
            env, home = dict(SLICER_ENV), SLICER_ENV.get("HOME", "")
        else:
            env, home = dict(os.environ), os.path.expanduser("~")
        return slicer_core.find_slicers(
            sys.platform, env, _runnable, os.path.isdir, os.listdir, home
        )
    except Exception as exc:
        warn("3D Print: looking for slicers failed (%s)" % exc)
        return []


def print_folder():
    """The temporary folder the file for the slicer is written to (old files cleaned up)."""
    folder = os.path.join(App.getUserCachePath(), "Fission180", "print")
    os.makedirs(folder, exist_ok=True)
    try:
        entries = []
        for name in os.listdir(folder):
            full = os.path.join(folder, name)
            if os.path.isfile(full):
                entries.append((name, os.path.getmtime(full)))
        for name in slicer_core.stale_files(entries, time.time()):
            try:
                os.remove(os.path.join(folder, name))
            except OSError:
                pass  # still open in a slicer: next time
    except Exception as exc:
        warn("3D Print: old print files not cleaned up (%s)" % exc)
    return folder


def _program_dialog(start):
    if PROGRAM_DIALOG is not None:
        return PROGRAM_DIALOG(start)
    if sys.platform.startswith("win"):
        filter_text = tr("Programs (*.exe *.lnk *.bat *.cmd);;All files (*)")
    else:
        filter_text = tr("All files (*)")
    path, _ = QtWidgets.QFileDialog.getOpenFileName(
        Gui.getMainWindow(), tr("Your slicer program"), start, filter_text
    )
    return path or None


class PrintDialog(_MeshDialog):
    """Fusion's 3D Print (Utilities > Make): Selection, where the design goes (Fusion's Print
    Utility list of the utilities it found, with Custom; or Export = a file only), Format,
    Unit Type, Refinement with its options, Number of Triangles. Sending writes a temporary
    file and starts the slicer with it; Save file only asks where to save and opens the
    folder. The choices are remembered (Preferences > 3D Print)."""

    def __init__(self, doc, parent=None):
        super().__init__(doc, tr("3D Print"), "print_3d")
        form = self.form
        self.last_file = None
        self.last_copy = None
        self._picking = False
        self.found = found_slicers()
        self.bodies = BodyList(doc, self.schedule_count)
        form.addRow(tr("Selection"), self.bodies)
        self.send_to = QtWidgets.QComboBox()
        for key, label in slicer_core.send_to_entries(self.found):
            self.send_to.addItem(label, key)
        form.addRow(tr("Send to"), self.send_to)
        program_row = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(program_row)
        row.setContentsMargins(0, 0, 0, 0)
        self.other_program = export.slicer_program()
        self.program = QtWidgets.QLineEdit()
        self.program.setPlaceholderText(tr("Your slicer's program (.exe, shortcut or AppImage)"))
        self.program.setToolTip(tr("Your slicer's program (.exe, shortcut or AppImage)"))  # (longer than its box)
        self.program.textEdited.connect(lambda *_: self._program_typed())
        self.browse = QtWidgets.QToolButton()
        self.browse.setText("…")
        self.browse.setToolTip(tr("Pick your slicer's program"))
        self.browse.clicked.connect(lambda *_: self._browse_program())
        row.addWidget(self.program, 1)
        row.addWidget(self.browse)
        self.program_caption = QtWidgets.QLabel(tr("Program"))
        form.addRow(self.program_caption, program_row)
        self.found_note = QtWidgets.QLabel("")
        self.found_note.setWordWrap(True)
        self.found_note.setStyleSheet(NOTE_STYLE)
        form.addRow(self.found_note)
        self.format = QtWidgets.QComboBox()
        self.format.addItems(export.PRINT_FORMATS)
        self.format.setCurrentText(export.print_format())
        self.format.currentIndexChanged.connect(lambda *_: self.schedule_count())
        form.addRow(tr("Format"), self.format)
        self.unit = QtWidgets.QComboBox()
        self.unit.addItems(export.UNIT_NAMES)
        form.addRow(tr("Unit Type"), self.unit)
        self.refinement = _RefinementRows(form, self.schedule_count)
        self.save_copy = QtWidgets.QCheckBox(tr("Also save a copy next to the design"))
        self.save_copy.setChecked(export.print_save_copy())
        form.addRow(self.save_copy)
        self.open_folder = QtWidgets.QCheckBox(tr("Open the folder after saving"))
        self.open_folder.setChecked(True)
        form.addRow(self.open_folder)
        form.addRow(self.message)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        start = slicer_core.default_target(self.found, export.print_send_to(), self.other_program)
        if not DESKTOP:  # (the Quest: a file only)
            start = slicer_core.FILE_ONLY
        self.send_to.setCurrentIndex(max(0, self.send_to.findData(start)))
        self.send_to.currentIndexChanged.connect(lambda *_: self._send_to_changed(True))
        self._send_to_changed(False)
        if not DESKTOP:
            self._file_only()
        if self.bodies.count() == 0:
            self.say(tr("There is no body to print yet."))
        self.schedule_count()

    def _file_only(self):
        """The Quest: 3D Print saves a file only (no slicer program to send it to, no folder
        window to open): the slicer's rows and the "Open the folder" box are out of sight and
        unticked; OK asks where to save (the message then says where it went)."""
        self.open_folder.setChecked(False)
        self.save_copy.setChecked(False)
        for widget in (self.send_to, self.program_caption, self.found_note, self.save_copy, self.open_folder):
            _no_row(self.form, widget)

    # -- Send to ------------------------------------------------------------------------
    def target(self):
        return self.send_to.currentData() or slicer_core.FILE_ONLY

    def set_target(self, key):
        """Choose a Send to entry by its key (a slicer id, OTHER, FILE_ONLY)."""
        index = self.send_to.findData(key)
        if index >= 0:
            self.send_to.setCurrentIndex(index)
        return index >= 0

    def sending(self):
        return self.target() != slicer_core.FILE_ONLY

    def current_program(self):
        if self.target() == slicer_core.OTHER:
            return self.program.text().strip()
        return slicer_core.program_for(self.target(), self.found)

    def _send_to_changed(self, picked):
        try:
            target = self.target()
            other = target == slicer_core.OTHER
            sending = self.sending()
            self.program.setText(
                self.other_program if other else slicer_core.program_for(target, self.found)
            )
            self.program.setEnabled(other)
            self.browse.setEnabled(other)
            self.program_caption.setEnabled(sending)
            self.save_copy.setEnabled(sending)
            self.open_folder.setEnabled(not sending)
            # slicers get millimetres (an STL has no unit); a saved file keeps the Unit Type
            self.unit.setEnabled(not sending)
            self.unit.setToolTip(
                tr("A slicer always gets millimetres.") if sending else tr("The unit the file counts in.")
            )
            if sending:
                self.unit.setCurrentText("Millimeter")
            if not self.found:
                self.found_note.setText(slicer_core.NONE_FOUND)
            else:
                self.found_note.setText(
                    tr("Found on this computer: {names}.", names=", ".join(n for _i, n, _p in self.found))
                )
            self.say("")
            if other and picked and not self.program.text().strip():
                self._browse_program()  # Fusion's Custom: point it at the program
        except Exception as exc:
            warn("3D Print: %s" % exc)

    def _program_typed(self):
        if self.target() == slicer_core.OTHER:
            self.other_program = self.program.text().strip()

    def _browse_program(self):
        if self._picking:
            return
        self._picking = True
        try:
            start = self.program.text().strip() or os.path.expanduser("~")
            path = _program_dialog(start)
            if path:
                self.other_program = path
                if self.target() != slicer_core.OTHER:
                    self.set_target(slicer_core.OTHER)
                self.program.setText(path)
                self.say("")
        except Exception as exc:
            warn("3D Print: %s" % exc)
        finally:
            self._picking = False

    # -- OK -------------------------------------------------------------------------------
    save_title = tr("Save for 3D printing")

    def per_body(self):
        """One file per body (Save As Mesh's Structure); 3D Print always writes one file."""
        return False

    def frame(self):
        """The placement whose coordinates the file is in (Save As Mesh of a component)."""
        return None

    def default_path(self):
        chosen = self.bodies.chosen()
        name = slicer_core.print_name(_design_name(self.doc), [b.Label for b in chosen])
        return os.path.join(_home(self.doc), name + export.extension_of(self.format.currentText()))

    def _remember(self, target):
        export.set_print_send_to(target)
        export.set_print_format(self.format.currentText())
        if target == slicer_core.OTHER:
            export.set_slicer_program(self.program.text().strip())
        if self.sending():
            export.set_print_save_copy(self.save_copy.isChecked())

    def _temp_path(self, fmt):
        path = os.path.join(print_folder(), os.path.basename(self.default_path()))
        if os.path.exists(path):
            try:
                os.remove(path)  # our own file from last time
            except OSError:  # still open in the slicer (Windows locks it)
                path = slicer_core.free_path(path, os.path.exists)
        return path

    def save(self, path=None):
        """OK: hand the file to the slicer (written to a temporary folder, a copy beside the
        design when asked), or write it where the save dialog says (unless `path` is given)
        and open the folder. Returns True when done."""
        try:
            chosen = [b for b in self.bodies.chosen() if export.can_export(b)]
            if not chosen:
                raise export.ExportError(tr("Tick at least one body to print."))
            fmt = self.format.currentText()
            target = self.target()
            sending = self.sending()
            program = ""
            if sending:
                program = self.current_program()
                problem = slicer_core.check_program(program, _runnable, os.path.isdir)
                if problem:
                    if not self.found and not program:
                        problem = slicer_core.NONE_FOUND
                    raise export.ExportError(problem)
            if path is None:
                if sending:
                    path = self._temp_path(fmt)
                else:
                    path = _save_dialog(
                        self.save_title,
                        self.default_path(),
                        "%s (*%s)" % (fmt, export.extension_of(fmt)),
                    )
                    if not path:
                        return False
            self._remember(target)
            level, surface, normal = self.refinement.values()
            unit = slicer_core.send_unit(self.unit.currentText(), sending)
            written = export.export_mesh_files(
                self.doc,
                chosen,
                fmt,
                path,
                level,
                surface,
                normal,
                unit=unit,
                per_body=self.per_body() and not sending,
                frame=self.frame(),
            )
            file_path, count = written[0]
            self.last_file = file_path
            self.last_copy = None
            log("3D print: %s (%d triangles, %s)" % (file_path, count, unit))
            if sending:
                name = slicer_core.slicer_name(target, self.found, program)
                if self.save_copy.isChecked():
                    folder = slicer_core.copy_folder(self.doc.FileName, _home(self.doc))
                    copy = slicer_core.free_path(
                        os.path.join(folder, os.path.basename(file_path)), os.path.exists
                    )
                    shutil.copyfile(file_path, copy)
                    self.last_copy = copy
                    log("3D print: a copy saved as %s" % copy)
                exe, args = slicer_core.launch_command(
                    program, [os.path.normpath(file_path)], sys.platform
                )
                start_program([exe] + args)
                log("3D print: sent to %s (%s)" % (name, program))
                commands.tell(
                    tr("Sent to {program}: {file}", program=name, file=os.path.basename(file_path))
                )
            else:
                _remember_folder(file_path)
                if self.open_folder.isChecked():
                    open_folder(os.path.dirname(file_path))
                commands.tell(tr("Saved {file}", file=file_path))
            self.accept()
            try:  # what the print file leaves out (colours, bodies merged...), if anything
                from . import export_report_ui

                export_report_ui.report_losses(
                    self.doc,
                    chosen,
                    fmt,
                    os.path.basename(file_path),
                    purpose="print",
                    verb="Sent" if sending else "Saved",
                    unit=unit,
                    level=level,
                    surface=surface,
                    normal=normal,
                )
            except Exception as exc:
                warn("3D Print report: %s" % exc)
            return True
        except export.ExportError as exc:
            self.say(str(exc))
        except Exception as exc:
            warn("3D Print failed: %s" % exc)
            self.say(tr("The export failed: {error}", error=str(exc)))
        return False


# ============================================================================ Save As Mesh
class SaveAsMeshDialog(PrintDialog):
    """Fusion's Save As Mesh (right-click a body or a component in the browser): Format,
    Unit Type, Structure, Refinement with the Number of Triangles, and Send to 3D Print
    Utility: ticked, the mesh goes straight to the slicer chosen under Print Utility (what
    3D Print does) instead of a file. (It was the general Export dialog with 3MF chosen and
    no way to send: book parity report, Finger Surfboard.)"""

    save_title = tr("Save As Mesh")

    def __init__(self, doc, obj):
        super().__init__(doc)
        from . import components, exchange

        self.setWindowTitle(tr("Save As Mesh"))
        self.setObjectName("Fission180SaveAsMesh")
        self.obj = obj
        self.component = obj if components.is_component(obj) else None
        wanted = (
            {b.Name for b in exchange.mesh_bodies_of(doc, obj)}
            if self.component is not None
            else {obj.Name}
        )
        for i in range(self.bodies.count()):
            item = self.bodies.item(i)
            tick = item.data(QtCore.Qt.UserRole) in wanted
            item.setCheckState(QtCore.Qt.Checked if tick else QtCore.Qt.Unchecked)
        form = self.form
        self.format.setCurrentText("3MF")  # Fusion's default; 3D Print's own choice is its own
        row = form.getWidgetPosition(self.send_to)[0]
        self.send_box = QtWidgets.QCheckBox(tr("Send to 3D Print Utility"))
        self.send_box.setObjectName("Fission180SaveAsMeshSend")
        self.send_box.setToolTip(
            tr("Hand the mesh to your slicer instead of saving a file (what 3D Print does)")
        )
        form.insertRow(row, self.send_box)
        if not DESKTOP:  # (the Quest: no slicer, so nothing to send to)
            _no_row(form, self.send_box)
        label = form.labelForField(self.send_to)
        if label is not None:
            label.setText(tr("Print Utility"))
        self.structure = QtWidgets.QComboBox()
        self.structure.setObjectName("Fission180SaveAsMeshStructure")
        self.structure.addItems(export.STRUCTURES)
        form.insertRow(form.getWidgetPosition(self.unit)[0] + 1, tr("Structure"), self.structure)
        # only slicers under Print Utility: "a file only" is the box left unticked
        index = self.send_to.findData(slicer_core.FILE_ONLY)
        self._slicer = self.target() if self.sending() else None
        if index >= 0:
            self.send_to.blockSignals(True)
            self.send_to.removeItem(index)
            self.send_to.blockSignals(False)
        if self._slicer is not None:
            self.set_target(self._slicer)
        self.send_box.toggled.connect(lambda *_: self._send_toggled())
        self._send_toggled()
        if self.bodies.count() and not self.bodies.chosen():
            self.say(tr("{body} has no solid to save as a mesh yet.", body=obj.Label))
        self.schedule_count()

    def target(self):
        box = getattr(self, "send_box", None)
        if box is not None and not box.isChecked():
            return slicer_core.FILE_ONLY
        return self.send_to.currentData() or slicer_core.FILE_ONLY

    def per_body(self):
        return self.structure.currentText() == "One File Per Body"

    def frame(self):
        if self.component is None:
            return None
        from . import exchange

        return exchange.component_frame(self.component)

    def default_path(self):
        name = export.safe_name(self.obj.Label, "mesh")
        return os.path.join(_home(self.doc), name + export.extension_of(self.format.currentText()))

    def _remember(self, target):
        """Save As Mesh keeps 3D Print's remembered choices as they are (only a program
        picked for "Other" is kept: it is the same slicer)."""
        if target == slicer_core.OTHER:
            export.set_slicer_program(self.program.text().strip())

    def _send_toggled(self):
        try:
            self.send_to.setEnabled(self.send_box.isChecked())
            self.structure.setEnabled(not self.send_box.isChecked())
            self._send_to_changed(False)
            self.send_to.setEnabled(self.send_box.isChecked())
        except Exception as exc:
            warn("Save As Mesh: %s" % exc)


# ============================================================================ everything
@busy.says(tr("Exporting everything"))
def export_everything(doc, folder=None, open_after=True):
    """The whole design to open formats in one go (STEP, STL, 3MF, OBJ, a picture and a
    README) in a folder beside the design file, then that folder is opened."""
    if folder is None:
        if doc.FileName:
            folder = export.export_folder_for(doc.FileName, _home(doc))
        else:
            folder = _folder_dialog(tr("Export everything to"), _home(doc))
            if not folder:
                return None
            folder = os.path.join(folder, export.safe_name(doc.Label) + export.EXPORT_FOLDER_SUFFIX)
    chosen = export.exportable_bodies(doc)
    if not chosen:
        raise export.ExportError(tr("There is no solid body or mesh body to export yet."))

    def screenshot(path):
        view = Gui.ActiveDocument.ActiveView if Gui.ActiveDocument else None
        if view is None or not hasattr(view, "saveImage"):
            return
        from . import neon_view  # Neon Lights: exports are in the normal look (design 3)

        with neon_view.normal_look(doc):
            view.saveImage(path, 1600, 1200, "Current")

    written = export.export_everything(doc, folder, chosen, screenshot, _design_name(doc))
    if open_after:
        open_folder(folder)
    report_everything(doc, chosen, written)
    return written


def report_everything(doc, chosen, written):
    """One message for the files Export Everything wrote (what each leaves out, the
    formats named when not all of them lose it). Never raises."""
    try:
        from . import export_report, export_report_ui

        reports = []
        for key, fmt in (("step", "STEP"), ("stl", "STL (Binary)"), ("3mf", "3MF"), ("obj", "OBJ")):
            if key in written:
                entries = export_report.safe_losses(doc, chosen, fmt, whole=True)
                reports.append((export_report.core.format_name(fmt), entries))
        keys = ("step", "stl", "3mf", "obj")
        names = [os.path.basename(written[k]) for k in keys if k in written]
        export_report_ui.report_combined(", ".join(names), reports)
    except Exception as exc:
        warn("Export Everything report: %s" % exc)


# ============================================================================ commands
class _Command:
    text = ""
    tip = ""
    icon = "export"

    def GetResources(self):
        return {"MenuText": self.text, "ToolTip": self.tip, "Pixmap": ui_icon_path(self.icon)}

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            if App.ActiveDocument is None:
                commands.tell(tr("Open or start a design first."))
                return
            if not commands.finish_open_dialog():
                return
            self.run(App.ActiveDocument)
        except export.ExportError as exc:
            commands.tell(str(exc))
        except Exception as exc:
            warn("%s failed: %s" % (self.text, exc))
            commands.tell(tr("{command} could not be done: {error}", command=self.text, error=str(exc)))

    def run(self, doc):
        pass


class ExportCommand(_Command):
    text = tr("Export")
    tip = tr("STEP (with its components), IGES, STL, 3MF, OBJ, or a sketch as DXF")
    icon = "export"

    def run(self, doc):
        ExportDialog(doc).show()


class PrintCommand(_Command):
    text = tr("3D Print")
    tip = tr("Send the bodies to your slicer (PrusaSlicer, Bambu Studio, OrcaSlicer, Cura...)")
    icon = "print_3d"

    def run(self, doc):
        PrintDialog(doc).show()


class ExportEverythingCommand(_Command):
    text = tr("Export Everything")
    tip = tr("The whole design as STEP + STL + 3MF + OBJ + a picture, in a folder beside it")
    icon = "export_all"

    def run(self, doc):
        written = export_everything(doc)
        if written:
            commands.tell(
                trn(
                    "{n} file written to {folder}",
                    "{n} files written to {folder}",
                    len(written), folder=os.path.dirname(written["readme"]),
                )
            )


COMMANDS = {
    "Fission180_Export": ExportCommand,
    "Fission180_3DPrint": PrintCommand,
    "Fission180_ExportEverything": ExportEverythingCommand,
}
