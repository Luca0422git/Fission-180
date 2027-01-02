# SPDX-License-Identifier: LGPL-2.1-or-later
"""The SETUP tab's dialogs that do not pick on the model (simulation_panels.py has those):
New Study (Fusion's study types, Static Stress available), Study Settings (General, Mesh,
Adaptive Mesh Refinement, Contacts), Study Materials (a row per body, "(Same as Model)", the
safety factor's basis, the properties used), Automatic Contacts and the Contact Manager (bodies
that touch are bonded), Load Case Attributes, the Pre-check list, gravity on / off, DOF View.

Every change is one undo step (the task panels open it, the New Study dialog opens its own);
Cancel and Esc leave nothing behind. Fusion's behaviour with sources:
docs/fission180/dev/research/fusion-simulation.md (sections 2, 3.3, 3.6, 3.9, 3.11).
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies, body_gap, contact_progress, log, theme, ui_icon, warn
from . import transactions
from . import simulation_core as core
from . import simulation_motion_core as motion
from . import simulation_nonlinear_core as nl
from . import simulation_print, simulation_print_ui
from . import simulation_print_core as print_core
from . import simulation_setup_core as score
from . import simulation_studies_core as rules
from . import wide_lists
from .compat import QtCore, QtGui, QtWidgets
from . import layout_items
from .taskui import Panel, dialog_button
from .number_box import NumberBox
from .i18n import tfmt, tjoin, tr, trn

OPEN = {"new_study": None, "dialogs": []}  # the open windows (tests, and to keep them alive)
NOTE_STYLE = "color: #9aa4b2;"
ERROR_STYLE = "color: #ff8a80;"


def _sim():
    from . import simulation

    return simulation


def _ui():
    from . import simulation_ui

    return simulation_ui


def _keep(dialog):
    OPEN["dialogs"] = [d for d in OPEN["dialogs"] if _alive(d)] + [dialog]
    return dialog


def _alive(widget):
    try:
        widget.isVisible()
        return True
    except RuntimeError:
        return False


def _of_design(doc, dialog):
    """Remember the design a window belongs to (it closes with it)."""
    try:
        dialog.design = doc.Name
    except Exception:
        pass
    return dialog


def _design_open(name):
    try:
        return bool(name) and name in App.listDocuments()
    except Exception:
        return False


def _design_of(dialog):
    """The name of the design a SIMULATION window works on, or None."""
    name = getattr(dialog, "design", None)
    if name:
        return name
    for attr in ("doc", "study"):
        obj = getattr(dialog, attr, None)
        if obj is None:
            continue
        try:
            return obj.Name if attr == "doc" else obj.Document.Name
        except Exception:
            return ""  # (deleted with its design)
    return None


def close_for_closed_designs():
    """A design closed: the SIMULATION windows of it (New Study, Pre-check, Load Case
    Attributes, Contact Manager...) close too: a click in them would work on nothing."""
    from . import simulation_solve_dialog

    windows = list(OPEN["dialogs"]) + [OPEN["new_study"]] + list(simulation_solve_dialog._KEPT)
    for dialog in windows:
        if dialog is None or not _alive(dialog) or not dialog.isVisible():
            continue
        name = _design_of(dialog)
        if name is not None and not _design_open(name):
            try:
                dialog.reject()
            except Exception:
                pass


def _transaction(doc, name, change):
    """Run `change()` as one undo step `name`; False (nothing kept) when it raises."""
    doc.openTransaction(name)
    try:
        change()
    except (Exception, body_gap.Stopped):
        transactions.close(doc, abort=True)
        _close_active()
        raise
    transactions.close(doc)
    _close_active()
    return True


def _close_active():
    try:
        App.closeActiveTransaction()
    except Exception:
        pass


def give_back_focus():
    """A Fission 180 window closed: the main window becomes the active one again, so its keys
    (Esc, Enter, Ctrl+Z over the 3D view) work at once (without a window manager, as on some
    Linux desktops and under xvfb, nobody else does it)."""

    def run():
        try:
            main = Gui.getMainWindow()
            if QtWidgets.QApplication.activeModalWidget() is None:
                main.activateWindow()
        except Exception:
            pass

    QtCore.QTimer.singleShot(0, run)


class FocusBack:
    """Mixin for Fission 180's dialogs: closing one gives the main window the keyboard back."""

    def hideEvent(self, event):
        give_back_focus()
        super().hideEvent(event)


def tick_style(table):
    """A table's tick boxes drawn like the theme's check boxes: on the dark panels an unticked
    one showed nothing at all (only a ticked one showed its tick). Written with the dark look's
    colours (the theme's style sheet hook swaps them in the light look)."""
    try:
        from . import ui_icon_path

        icon = ui_icon_path("palette_check").replace("\\", "/")
        table.setStyleSheet(
            "QTableView::indicator { width: 13px; height: 13px; border: 1px solid #8a94a3; "
            "border-radius: 2px; background: #2b313b; } "
            "QTableView::indicator:hover { border-color: #3fa9f5; } "
            "QTableView::indicator:checked { background: #3fa9f5; border-color: #3fa9f5; "
            "image: url(%s); }" % icon
        )
    except Exception as exc:
        log("simulation: tick boxes: %s" % exc)


def ok_when(problem):
    """The open task dialog's OK can be pressed only when nothing is wrong."""
    button = dialog_button("accept", enabled_only=False)
    if button is not None:
        button.setEnabled(not problem)


def _note(text, style=NOTE_STYLE, tall=False):
    """A wrapped text; tall: it keeps the height it needs when the rows above it come and go."""
    label = simulation_print_ui.TallLabel(text) if tall else QtWidgets.QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet(style)
    return label


class _SimPanel(Panel):
    """A SETUP task dialog: one undo step, Esc cancels, Enter is OK."""

    simulation_dialog = True

    def __init__(self, doc, transaction):
        super().__init__(doc, transaction)
        self._keys = []
        try:
            from . import preview

            self._keys = [preview.EscapeCancels(self), preview.EnterFinishes(self)]
        except Exception as exc:
            warn("%s: keys unavailable: %s" % (self.title, exc))

    def cleanup(self):
        for key in self._keys:
            try:
                key.remove()
            except Exception:
                pass
        self._keys = []
        super().cleanup()

    def accept(self):
        if getattr(self, "_closed", False):
            return True
        try:
            problem = self.apply()
        except core.SimulationError as exc:
            problem = str(exc)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
            problem = tr("This could not be kept: {error}", error=str(exc))
        if problem:
            self.message.setStyleSheet(ERROR_STYLE)
            self.message.setText(problem)
            return False
        done = super().accept()
        _ui().refresh()
        return done

    def reject(self):
        done = super().reject()
        _ui().refresh()
        return done

    def apply(self):
        """Make the change (inside the dialog's undo step); a sentence when it cannot."""
        return None


# -- New Study ----------------------------------------------------------------------------------
STUDY_ICONS = dict(score.STUDY_ICONS, static_stress="sim_static_stress")


def _study_icon(icon, available):
    """A study type's picture as the list shows it: the chosen one in its own colours (Qt tints it,
    which looked switched off), one that is not there yet faint."""
    size = QtCore.QSize(96, 96)
    plain = icon.pixmap(size)
    if available:
        out = QtGui.QIcon(plain)
        out.addPixmap(plain, QtGui.QIcon.Selected)
        return out
    faint = QtGui.QPixmap(plain.size())
    faint.setDevicePixelRatio(plain.devicePixelRatio())
    faint.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(faint)
    painter.setOpacity(0.35)
    painter.drawPixmap(0, 0, plain)
    painter.end()
    out = QtGui.QIcon(faint)
    out.addPixmap(faint, QtGui.QIcon.Disabled)
    return out


class NewStudyDialog(FocusBack, QtWidgets.QDialog):
    """Fusion's New Study: the study types as pictures, the one picked described in big on the
    right with a Settings gear, Create Study. A type Fission 180 cannot solve is shown greyed with
    "Not in Fission 180 yet" (research 2.1, 2.2)."""

    def __init__(self, doc):
        super().__init__(Gui.getMainWindow())
        self.doc = doc
        self.study = None
        self.settings = core.settings()  # what the gear changed before the study exists
        self.setObjectName("Fission180SimNewStudy")
        self.setWindowTitle(tr("New Study"))
        self.setWindowModality(QtCore.Qt.ApplicationModal)
        outer = QtWidgets.QVBoxLayout(self)
        row = QtWidgets.QHBoxLayout()
        layout_items.add_layout(outer, row, 1)
        self.types = QtWidgets.QListWidget()
        self.types.setObjectName("Fission180SimStudyTypes")
        self.types.setViewMode(QtWidgets.QListView.IconMode)
        self.types.setIconSize(QtCore.QSize(48, 48))
        self.types.setGridSize(QtCore.QSize(124, 96))
        self.types.setMovement(QtWidgets.QListView.Static)
        self.types.setResizeMode(QtWidgets.QListView.Adjust)
        self.types.setWordWrap(True)
        self.types.setMinimumSize(400, 330)
        self.types.setViewportMargins(0, 8, 0, 0)
        for key, title, available, text in score.study_rows():
            item = QtWidgets.QListWidgetItem(
                _study_icon(ui_icon(STUDY_ICONS.get(key, "sim_study_other")), available), title
            )
            item.setData(QtCore.Qt.UserRole, key)
            item.setToolTip(text)
            if not available:
                item.setFlags(item.flags() & ~QtCore.Qt.ItemIsEnabled & ~QtCore.Qt.ItemIsSelectable)
                item.setForeground(QtGui.QColor(theme.TEXT_DIM))
            self.types.addItem(item)
        self.types.currentItemChanged.connect(lambda *_a: self._picked())
        self.types.itemDoubleClicked.connect(lambda *_a: self.create())
        row.addWidget(self.types, 1)
        side = QtWidgets.QVBoxLayout()
        head = QtWidgets.QHBoxLayout()
        self.picture = QtWidgets.QLabel()
        self.picture.setFixedSize(96, 96)
        head.addWidget(self.picture)
        head.addStretch(1)
        self.gear = QtWidgets.QToolButton()
        self.gear.setObjectName("Fission180SimNewStudySettings")
        self.gear.setIcon(ui_icon("sim_settings"))
        self.gear.setIconSize(QtCore.QSize(20, 20))
        self.gear.setToolTip(tr("Study Settings (mesh, contacts) for the new study"))
        self.gear.clicked.connect(self._settings)
        head.addWidget(self.gear, 0, QtCore.Qt.AlignTop)
        layout_items.add_layout(side, head)
        self.title = QtWidgets.QLabel()
        self.title.setStyleSheet("font-size: 15px; font-weight: bold;")
        side.addWidget(self.title)
        self.text = QtWidgets.QLabel()
        self.text.setWordWrap(True)
        side.addWidget(self.text)
        self.limits = _note(score.LIMITS)
        side.addWidget(self.limits)
        side.addStretch(1)
        layout_items.add_layout(row, side, 1)
        buttons = QtWidgets.QHBoxLayout()
        self.message = _note("", ERROR_STYLE)
        buttons.addWidget(self.message, 1)
        self.create_button = QtWidgets.QPushButton(tr("Create Study"))
        self.create_button.setObjectName("Fission180SimCreateStudy")
        self.create_button.setDefault(True)
        self.create_button.clicked.connect(self.create)
        cancel = QtWidgets.QPushButton(tr("Cancel"))
        cancel.setObjectName("Fission180SimNewStudyCancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(self.create_button)
        buttons.addWidget(cancel)
        layout_items.add_layout(outer, buttons)
        self.resize(760, 480)  # (all rows, no scroll bar)
        self.types.setCurrentRow(0)
        self._picked()

    def kind(self):
        item = self.types.currentItem()
        return item.data(QtCore.Qt.UserRole) if item is not None else None

    def _picked(self):
        try:
            item = self.types.currentItem()
            if item is None:
                return
            key = item.data(QtCore.Qt.UserRole)
            rows = {r[0]: r for r in score.study_rows()}
            _key, title, available, text = rows.get(key, (key, key, False, ""))
            self.title.setText(title)
            self.text.setText(text)
            self.limits.setText(score.limits(key))
            self.picture.setPixmap(ui_icon(STUDY_ICONS.get(key, "sim_study_other")).pixmap(96, 96))
            self.create_button.setEnabled(bool(available))
            self.gear.setEnabled(bool(available))
        except Exception as exc:
            warn("new study: %s" % exc)

    def _settings(self):
        try:
            dialog = SettingsDialog(
                self, self.settings, design_units(self.doc)["length"], self.kind()
            )
            if dialog.exec_() == QtWidgets.QDialog.Accepted:
                self.settings = dialog.values()
        except Exception as exc:
            warn("study settings: %s" % exc)

    def create(self):
        try:
            kind = self.kind()
            if kind is None or not core.study_type_available(kind):
                self.message.setText(core.not_available_text(kind))
                return
            doc = self.doc
            if not _design_open(_design_of(self)):
                from . import commands

                self.reject()
                commands.tell(tr("The design was closed: open New Study in the design in front."))
                return
            made = {}

            def change():
                made["study"] = _sim().create_study(doc, kind)
                _sim().set_settings(made["study"], self.settings)
                with contact_progress.window():  # (asked for next: Cancel leaves no study behind)
                    _sim().contacts(made["study"])

            _transaction(doc, "New Simulation Study", change)  # no-tr
            self.study = made["study"]
            log("new study: %s" % self.study.Label)
            self.accept()
            _ui().set_active_study(self.study)
            if kind == rules.MOLDING:
                from . import simulation_molding_ui

                simulation_molding_ui.open_summary(self.study)
                return
            from . import simulation_panels

            simulation_panels.say_next(self.study)
        except body_gap.Stopped:
            self.message.setText(tr("Stopped before every part was looked at: no study was made."))
        except core.SimulationError as exc:
            self.message.setText(str(exc))
        except Exception as exc:
            warn("new study: %s" % exc)
            self.message.setText(tr("The study could not be made: {error}", error=str(exc)))

    def done(self, result):
        OPEN["new_study"] = None
        super().done(result)


def open_new_study():
    """Fusion's New Study dialog for the active design."""
    from . import commands

    doc = App.ActiveDocument
    if doc is None:
        commands.tell(tr("Open a design first."))
        return None
    if not commands.finish_open_dialog():
        return None
    current = OPEN["new_study"]
    if current is not None and _alive(current) and current.isVisible():
        if current.doc is doc:
            current.raise_()
            return current
        current.reject()  # (another design's: this one gets its own)
    dialog = NewStudyDialog(doc)
    OPEN["new_study"] = dialog
    dialog.show()
    return dialog


def new_study_dialog():
    """The New Study dialog that is open, or None (tests)."""
    dialog = OPEN["new_study"]
    return dialog if dialog is not None and _alive(dialog) and dialog.isVisible() else None


# -- Study Settings -----------------------------------------------------------------------------
def _spin(name, low, high, value, decimals=1, suffix="", step=1.0, tip=""):
    box = NumberBox()
    box.setObjectName(name)
    box.setRange(low, high)
    box.setDecimals(decimals)
    box.setSingleStep(step)
    if suffix:
        box.setSuffix(suffix)
    box.setValue(float(value))
    if tip:
        box.setToolTip(tip)
    return box


def design_units(doc):
    """{family: unit} the design shows (Fusion's Simulation follows the document's units)."""
    from . import simulation_panels

    return simulation_panels.doc_units(doc)


class LengthSpin(NumberBox):
    """A length in the design's unit (the engine keeps mm); left untouched it gives back the
    exact value it was given (no rounding through the unit)."""

    def __init__(self, name, low_mm, high_mm, value_mm, unit="mm", step_mm=1.0, tip=""):
        super().__init__()
        import math

        self.setObjectName(name)
        self.factor = score.unit_factor("length", unit) or 1.0  # mm per unit shown
        decimals = 2 + max(0, int(round(math.log10(self.factor)))) if self.factor > 1 else 2
        self.setDecimals(decimals + (1 if low_mm < 0.1 else 0))
        self.setRange(low_mm / self.factor, high_mm / self.factor)
        self.setSingleStep(step_mm / self.factor)
        self.setSuffix(" " + unit)
        self.set_mm(value_mm)
        if tip:
            self.setToolTip(tip)

    def set_mm(self, value_mm):
        self._exact = float(value_mm)
        self.setValue(self._exact / self.factor)
        self._shown = self.value()

    def mm(self):
        if abs(self.value() - self._shown) < 1e-12:
            return self._exact
        return float(self.value()) * self.factor


# Adaptive refinement is wired in the engine when simulation_core says so (sim-core).
def _adaptive_built():
    """True once the engine runs adaptive refinement (sim-core's Job._adapt)."""
    try:
        return hasattr(_sim().Job, "_adapt") and hasattr(core, "adaptive_plan")
    except Exception:
        return False


class SettingsForm(QtWidgets.QTabWidget):
    """Fusion's Study Settings tabs (research 2.3): General, Mesh, Adaptive Mesh Refinement,
    Contacts. What Fission 180's mesher or solver cannot do is shown greyed with the reason."""

    judged = QtCore.Signal(str)  # what is wrong with what was typed ("": nothing)

    def __init__(self, settings, parent=None, length_unit="mm", kind="static_stress"):
        super().__init__(parent)
        self.setObjectName("Fission180SimSettingsTabs")
        self.length_unit = length_unit or "mm"
        self.kind = kind or "static_stress"
        self.base = core.settings(settings)
        mesh = self.base["mesh"]
        # General
        general = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(general)
        self._own_rows(form)
        self.rigid = QtWidgets.QCheckBox(tr("Remove rigid body modes"))
        self.rigid.setObjectName("Fission180SimRigidModes")
        self.rigid.setChecked(bool(self.base.get("remove_rigid", False)))
        self.rigid.setEnabled("remove_rigid" in core.DEFAULT_SETTINGS)
        self.rigid.setToolTip(
            tr("Only for a model held by nothing whose loads balance exactly (they sum to zero): "
            "Fission 180 then holds each free piece just enough. With constraints, leave it off.")
        )
        if rules.no_rigid(self.kind):
            self.rigid.setEnabled(False)
            self.rigid.setToolTip(rules.no_rigid(self.kind))
        form.addRow(self.rigid)
        self.keep = QtWidgets.QCheckBox(tr("Keep the results in the design file"))
        self.keep.setObjectName("Fission180SimKeepResults")
        self.keep.setChecked(bool(self.base.get("keep_results", True)))
        self.keep.setEnabled("keep_results" in core.DEFAULT_SETTINGS)
        self.keep.setToolTip(
            tr("Off: only the summary is saved and the coloured results need a new solve after "
            "the design is opened again (a fine mesh can add many MB to the file)")
        )
        form.addRow(self.keep)
        limits = _note(score.limits(self.kind))
        form.addRow(limits)
        if self.time is not None:
            self.time.follow(limits)
        self.addTab(general, tr("General"))
        # Mesh
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        self.size_kind = QtWidgets.QComboBox()
        self.size_kind.setObjectName("Fission180SimMeshSizeKind")
        self.size_kind.addItem(tr("Model based (% of model size)"), "pct")
        self.size_kind.addItem(tr("Absolute value ({unit})", unit=self.length_unit), "mm")
        self.size_kind.setCurrentIndex(1 if float(mesh.get("size_mm") or 0) > 0 else 0)
        self.size_kind.currentIndexChanged.connect(self._size_kind_changed)
        form.addRow(tr("Average Element Size"), self.size_kind)
        self.size = _spin(
            "Fission180SimMeshSize",
            0.5,
            50.0,
            mesh["size_pct"],
            1,
            " %",
            tip=tr("The average element length as a share of the model's size (its diagonal)"),
        )
        form.addRow(tr("Size (% of model size)"), self.size)
        self.size_mm = LengthSpin(
            "Fission180SimMeshSizeMM",
            0.05,
            10000.0,
            float(mesh.get("size_mm") or 0) or 2.0,
            self.length_unit,
            0.5,
            tr("The average element length"),
        )
        form.addRow(tr("Size ({unit})", unit=self.length_unit), self.size_mm)
        self.per_part = QtWidgets.QCheckBox(tr("Scale Mesh Size Per Part"))
        self.per_part.setObjectName("Fission180SimMeshPerPart")
        self.per_part.setChecked(bool(mesh.get("scale_per_part")))
        self.per_part.setToolTip(tr("Each body's elements sized from its own size, not the model's"))
        form.addRow(self.per_part)
        self.thin_walls = QtWidgets.QCheckBox(tr("Size elements to thin walls"))
        self.thin_walls.setObjectName("Fission180SimMeshThinWalls")
        self.thin_walls.setChecked(bool(mesh.get("thin_walls", True)))
        self.thin_walls.setToolTip(
            tr("A body whose walls are much thinner than its elements gets elements about twice "
            "as big as its walls are thick (a thin wall meshed coarsely comes out too stiff)")
        )
        form.addRow(self.thin_walls)
        self.order = QtWidgets.QComboBox()
        self.order.setObjectName("Fission180SimMeshOrder")
        self.order.addItem(tr("Parabolic"), "parabolic")
        self.order.addItem(tr("Linear", about="elements with straight sides"), "linear")
        self.order.setCurrentIndex(0 if mesh["order"] == "parabolic" else 1)
        self.order.currentIndexChanged.connect(self._order_changed)
        form.addRow(tr("Element Order"), self.order)
        self.curved = QtWidgets.QCheckBox(tr("Create Curved Mesh Elements"))
        self.curved.setObjectName("Fission180SimMeshCurved")
        self.curved.setChecked(bool(mesh["curved"]))
        form.addRow(self.curved)
        self.turn = _spin("Fission180SimMeshTurn", 5.0, 90.0, mesh["max_turn"], 0, " deg")
        form.addRow(tr("Max. Turn Angle on Curves"), self.turn)
        self.ratio = _spin(
            "Fission180SimMeshRatio",
            1.05,
            10.0,
            mesh.get("adjacent_ratio", 1.5),
            2,
            step=0.1,
            tip=tr("How fast the elements may grow from small (local controls) to large"),
        )
        form.addRow(tr("Max. Adjacent Mesh Size Ratio"), self.ratio)
        self.aspect = _spin(
            "Fission180SimMeshAspect",
            1.5,
            1000.0,
            mesh.get("aspect_ratio", 10.0),
            1,
            tip=tr("Elements stretched more than this are counted in the mesh statistics"),
        )
        form.addRow(tr("Max. Aspect Ratio"), self.aspect)
        self.minimum = _spin("Fission180SimMeshMin", 1.0, 100.0, mesh["min_pct"], 0, " %")
        form.addRow(tr("Minimum Element Size (% of average size)"), self.minimum)
        self.addTab(page, tr("Mesh"))
        self._order_changed()
        self._size_kind_changed()
        # Adaptive Mesh Refinement
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        self.adaptive = QtWidgets.QComboBox()
        self.adaptive.setObjectName("Fission180SimAdaptive")
        for label, key in (
            (tr("None"), "none"),
            (tr("Low"), "low"),
            (tr("Medium"), "medium"),
            (tr("High"), "high"),
            (tr("Custom"), "custom"),
        ):
            self.adaptive.addItem(label, key)
        adaptive = self.base.get("adaptive") or {}
        index = self.adaptive.findData(adaptive.get("level", "none"))
        self.adaptive.setCurrentIndex(max(index, 0))
        self.no_adaptive = rules.no_adaptive(self.kind)
        if self.no_adaptive:
            self.adaptive.setCurrentIndex(0)
        self.adaptive.setEnabled(_adaptive_built() and not self.no_adaptive)
        self.adaptive.currentIndexChanged.connect(self._adaptive_changed)
        form.addRow(tr("Refinement"), self.adaptive)
        self.passes = _spin(
            "Fission180SimAdaptivePasses",
            1,
            10,
            adaptive.get("passes", 4),
            0,
            tip=tr("The most solves, the first one included"),
        )
        form.addRow(tr("Number of refinements"), self.passes)
        self.converge = _spin(
            "Fission180SimAdaptiveTolerance",
            0.1,
            50.0,
            adaptive.get("tolerance", 5.0),
            1,
            " %",
            tip=tr("It stops when the result changes by less than this between two solves"),
        )
        form.addRow(tr("Results convergence tolerance"), self.converge)
        self.portion = _spin(
            "Fission180SimAdaptivePortion",
            1.0,
            100.0,
            adaptive.get("portion", 10.0),
            0,
            " %",
            tip=tr("The share of the elements made smaller at each pass"),
        )
        form.addRow(tr("Portion of elements to refine"), self.portion)
        self.judge = QtWidgets.QComboBox()
        self.judge.setObjectName("Fission180SimAdaptiveResult")
        for key, label in rules.adaptive_results(self.kind):
            self.judge.addItem(label, key)
        index = self.judge.findData(rules.adaptive_result(self.kind, adaptive.get("result")))
        self.judge.setCurrentIndex(max(index, 0))
        form.addRow(tr("Result to watch"), self.judge)
        self._adaptive_changed()
        if self.no_adaptive:
            form.addRow(_note(self.no_adaptive))
        if not _adaptive_built():
            form.addRow(
                _note(
                    tr("Not in Fission 180 yet: make the Average Element Size smaller, or use Local "
                    "Mesh Control where the stress matters.")
                )
            )
        self.addTab(page, tr("Adaptive Mesh Refinement"))
        # Contacts
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        kind = QtWidgets.QComboBox()
        kind.setObjectName("Fission180SimContactType")
        types = getattr(core, "CONTACT_TYPES", None) or (
            ("bonded", tr("Bonded"), True),
            ("separation", tr("Separation"), False),
            ("sliding", tr("Sliding"), False),
            ("rough", tr("Rough"), False),
            ("offset_bonded", tr("Offset Bonded"), False),
        )
        refused = getattr(
            core, "CONTACT_NOT_AVAILABLE", tr("Not in Fission 180 yet: bodies that touch are bonded")
        )
        for key, title, available in types:
            kind.addItem(title, key)
            item = kind.model().item(kind.count() - 1)
            if not available:
                item.setEnabled(False)
                item.setToolTip(refused)
            else:
                item.setToolTip(core.CONTACT_DESCRIPTIONS.get(key, ""))
        index = kind.findData(self.base.get("contacts", "bonded"))
        kind.setCurrentIndex(max(index, 0))
        self.contact_kind = kind
        if rules.contact_note(self.kind):
            kind.setToolTip(rules.contact_note(self.kind))
        form.addRow(tr("Automatic Contacts"), kind)
        self.tolerance = LengthSpin(
            "Fission180SimContactTolerance",
            0.0,
            10.0,
            self.base["contact_tolerance"],
            self.length_unit,
            0.05,
        )
        form.addRow(tr("Contact Detection Tolerance"), self.tolerance)
        self.search = LengthSpin(
            "Fission180SimOffsetSearch",
            0.0,
            100.0,
            self.base.get("offset_search", 1.0),
            self.length_unit,
            0.1,
        )
        self.search.setToolTip(
            tr("Offset Bonded: bodies farther apart than the tolerance but within this distance "
            "can be glued across their gap")
        )
        form.addRow(tr("Offset Bonded Search Distance"), self.search)
        if motion.moving(self.kind):
            from . import simulation_motion_ui

            simulation_motion_ui.grey_contacts(self)
        self.addTab(page, tr("Contacts"))
        if rules.own_solver(self.kind):  # (no mesh and no contacts of this kind to set)
            for n in (1, 2, 3):
                self.setTabVisible(n, False)
        self._fit_narrow()

    def _own_rows(self, form):
        """The settings only this type of study has, at the top of General."""
        self.modes = self.low = self.high = self.preload = self.free = self.shake = None
        self.steps = None
        kind = self.kind
        if motion.moving(kind):
            from . import simulation_motion_ui

            self.steps = simulation_motion_ui.MotionRows(form, kind, self.base, self.judged.emit)
        elif nl.stepped(kind):
            from . import simulation_steps_settings

            self.steps = simulation_steps_settings.StepRows(form, self.base, self.judged.emit)
        if rules.has_modes(kind):
            self.modes = _spin(
                "Fission180SimModes",
                1,
                rules.MOST_MODES,
                rules.mode_count(kind, self.base),
                0,
                tip=(
                    tr("How many modes to find, the lowest first. A free part's movements as a "
                    "whole (0 Hz) come on top of these.")
                    if kind == "modal"
                    else tr("How many ways of giving way to find, the lowest load first. The first one "
                    "decides.")
                ),
            )
            form.addRow(tr("Number of Modes"), self.modes)
        if kind == "modal":
            tip = tr("Only frequencies from the lowest to the highest are kept (0: no limit)")
            self.low = _spin(
                "Fission180SimFrequencyMin",
                0.0,
                1e9,
                self.base["frequency_min"],
                1,
                " Hz",
                10.0,
                tip,
            )
            self.high = _spin(
                "Fission180SimFrequencyMax",
                0.0,
                1e9,
                self.base["frequency_max"],
                1,
                " Hz",
                10.0,
                tip,
            )
            form.addRow(tr("Lowest Frequency"), self.low)
            form.addRow(tr("Highest Frequency (0: any)"), self.high)
            self.preload = QtWidgets.QCheckBox(tr("Compute Preloaded Modes"))
            self.preload.setObjectName("Fission180SimPreload")
            self.preload.setChecked(bool(self.base["preload"]))
            self.preload.setToolTip(
                tr("The loads press or pull on the part while it vibrates: pulling raises the "
                "frequencies (a guitar string), pressing lowers them. The part must be held.")
            )
            form.addRow(self.preload)
            from . import simulation_shake_ui

            self.shake = simulation_shake_ui.ShakeRows(form, self.base)
        if kind == "thermal_stress":
            from . import simulation_results_core as rcore

            self.heat_unit = "°F" if self.length_unit in ("in", "ft") else "°C"
            self.free = _spin(
                "Fission180SimStressFree",
                rcore.convert(core.ABSOLUTE_ZERO, self.heat_unit),
                1e5,
                rcore.convert(self.base["stress_free"], self.heat_unit),
                1,
                " " + self.heat_unit,
                5.0,
                tr("The temperature the parts were made and put together at: they are free of stress "
                "there, and stretch or shrink from it"),
            )
            self._free_shown = self.free.value()
            form.addRow(tr("Stress-free Temperature"), self.free)
        if kind == rules.MOLDING:
            from .simulation_molding_core import SETTINGS_ELSEWHERE

            form.addRow(_note(SETTINGS_ELSEWHERE))
        self.time = None
        if kind == "thermal":
            from . import simulation_time_settings

            unit = "°F" if self.length_unit in ("in", "ft") else "°C"
            self.time = simulation_time_settings.TimeRows(form, self.base, unit)

    def _own_values(self, out):
        if self.modes is not None:
            count = int(self.modes.value())
            if count != rules.mode_count(self.kind, self.base):
                out["modes"] = count
        if self.low is not None:
            out["frequency_min"] = float(self.low.value())
            out["frequency_max"] = float(self.high.value())
            out["preload"] = bool(self.preload.isChecked())
        if self.free is not None and self.free.value() != self._free_shown:
            from . import simulation_results_core as rcore

            out["stress_free"] = rcore.to_base(self.free.value(), self.heat_unit)
        for rows in (self.time, self.shake, self.steps):
            if rows is not None:
                out.update(rows.values())

    def problem(self):
        """What is wrong with what was typed ("": nothing): OK waits for it."""
        return self.steps.problem() if self.steps is not None else ""

    def _fit_narrow(self):
        """Fit the task panel's width (the four tab names and the long Mesh labels pushed it
        past the window's edge): the tab names scroll, a long label puts its field on the next
        line, and a list box no longer asks for its longest entry's width."""
        self.setUsesScrollButtons(True)
        self.setElideMode(QtCore.Qt.ElideNone)
        for form in self.findChildren(QtWidgets.QFormLayout):
            form.setRowWrapPolicy(QtWidgets.QFormLayout.WrapLongRows)
        for box in self.findChildren(QtWidgets.QComboBox):
            box.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(12)
            wide_lists.tip(box)

    def _order_changed(self, *_a):
        self.curved.setEnabled(self.order.currentData() == "parabolic")

    def _adaptive_changed(self, *_a):
        """Fusion: the numbers are typed for Custom; a named level brings its own."""
        level = self.adaptive.currentData()
        built = _adaptive_built() and not self.no_adaptive
        custom = built and level == "custom"
        for widget in (self.passes, self.converge, self.portion):
            widget.setEnabled(custom)
        self.judge.setEnabled(built and level != "none")
        plan = None
        try:
            if built and level not in ("none", "custom"):
                plan = core.adaptive_plan({"level": level})
        except Exception:
            plan = None
        if plan is not None:
            for widget, value in zip((self.passes, self.converge, self.portion), plan):
                widget.setValue(float(value))

    def _size_kind_changed(self, *_a):
        absolute = self.size_kind.currentData() == "mm"
        self.size.setEnabled(not absolute)
        self.size_mm.setEnabled(absolute)

    def values(self):
        out = core.settings(self.base)
        self._own_values(out)
        absolute = self.size_kind.currentData() == "mm"
        out["mesh"].update(
            {
                "size_pct": float(self.size.value()),
                "order": self.order.currentData(),
                "curved": bool(self.curved.isChecked()),
                "max_turn": float(self.turn.value()),
                "min_pct": float(self.minimum.value()),
                "scale_per_part": bool(self.per_part.isChecked()),
            }
        )
        if "thin_walls" in out["mesh"]:
            out["mesh"]["thin_walls"] = bool(self.thin_walls.isChecked())
        if "size_mm" in out["mesh"]:
            out["mesh"]["size_mm"] = self.size_mm.mm() if absolute else 0.0
        if "adjacent_ratio" in out["mesh"]:
            out["mesh"]["adjacent_ratio"] = float(self.ratio.value())
        if "aspect_ratio" in out["mesh"]:
            out["mesh"]["aspect_ratio"] = float(self.aspect.value())
        out["contact_tolerance"] = self.tolerance.mm()
        if "offset_search" in out:
            out["offset_search"] = self.search.mm()
        if "contacts" in out and core.contact_type_available(self.contact_kind.currentData()):
            out["contacts"] = self.contact_kind.currentData()
        if "remove_rigid" in out:
            out["remove_rigid"] = bool(self.rigid.isChecked())
        if "keep_results" in out:
            out["keep_results"] = bool(self.keep.isChecked())
        built = _adaptive_built() and not self.no_adaptive  # (else as it was)
        if built and isinstance(out.get("adaptive"), dict):
            out["adaptive"]["level"] = self.adaptive.currentData()
            out["adaptive"]["result"] = self.judge.currentData()
            if self.adaptive.currentData() == "custom":
                out["adaptive"]["passes"] = int(self.passes.value())
                out["adaptive"]["tolerance"] = float(self.converge.value())
                out["adaptive"]["portion"] = float(self.portion.value())
        return out


class SettingsDialog(FocusBack, QtWidgets.QDialog):
    """Study Settings opened from the New Study dialog's gear (before the study exists)."""

    def __init__(self, parent, settings, length_unit="mm", kind="static_stress"):
        super().__init__(parent)
        self.setObjectName("Fission180SimSettingsDialog")
        self.setWindowTitle(tr("Study Settings"))
        layout = QtWidgets.QVBoxLayout(self)
        self.form = SettingsForm(settings, self, length_unit, kind)
        layout.addWidget(self.form)
        box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        layout.addWidget(box)
        ok = box.button(QtWidgets.QDialogButtonBox.Ok)
        ok.setEnabled(not self.form.problem())
        self.form.judged.connect(lambda wrong: ok.setEnabled(not wrong))

    def values(self):
        return self.form.values()


class SettingsPanel(_SimPanel):
    title = tr("Study Settings")
    icon = "sim_settings"
    last = None

    def __init__(self, doc, study):
        super().__init__(doc, "Study Settings")  # no-tr
        SettingsPanel.last = self
        self.study = study
        self.form.setObjectName("Fission180SimSettings")
        self.tabs = SettingsForm(
            _sim().settings(study),
            length_unit=design_units(doc)["length"],
            kind=_sim().study_data(study)["type"],
        )
        self.tabs.judged.connect(ok_when)
        self.layout.addRow(QtWidgets.QLabel(study.Label))
        self.layout.addRow(self.tabs)
        self.finish_layout()

    def apply(self):
        if not bodies.alive(self.study):
            return tr("The study is gone (undone or deleted).")
        if self.tabs.problem():
            return self.tabs.problem()
        _sim().set_settings(self.study, self.tabs.values())
        log("study settings of %s changed" % self.study.Label)
        return None


def _show_panel(panel):
    Gui.Control.showDialog(panel)
    return panel


def open_settings(study):
    from . import commands

    if not commands.finish_open_dialog() or _busy(study):
        return None
    return _show_panel(SettingsPanel(study.Document, study))


def _busy(study):
    """True (and the person told) while `study` is being solved: its setup waits."""
    try:
        from . import commands, simulation_solve_dialog

        if simulation_solve_dialog.solving(study):
            commands.tell(
                tr("{study} is being solved: wait for the solve to end (or cancel it) before changing "
                "its setup.", study=study.Label)
            )
            return True
    except Exception:
        pass
    return False


# -- Study Materials ----------------------------------------------------------------------------
SAME = tr("(Same as Model)")


def _material_rows():
    """[(label, key)] of the materials a study can use: Fission 180's library and the user's."""
    from . import material

    rows = []
    try:
        for entry in material.entries():
            rows.append((entry["label"], entry["key"]))
        for entry in material.user_entries():
            rows.append((entry["label"], entry["key"]))
    except Exception as exc:
        warn("materials: %s" % exc)
    return rows


# kg/m^3 in the density unit of an inch or foot design
DENSITY_UNITS = {"in": ("lb/in^3", 3.61273e-5), "ft": ("lb/ft^3", 0.0624280)}


def _props_text(name, props, basis, units=None, kind="static_stress"):
    """Lines of the properties a study of this type uses, saying which ones Fission 180 filled in
    (in the design's units: MPa or psi)."""
    units = units or score.unit_set("mm")
    filled = set(props.get("filled") or [])
    lines = [tr("Material: {name}", name=name)]
    stress = units.get("pressure", "MPa")
    density_unit, density_factor = DENSITY_UNITS.get(units.get("length"), ("kg/m^3", 1.0))
    rows = (
        ("youngs_mpa", tr("Young's Modulus"), "pressure"),
        ("poisson", tr("Poisson's Ratio"), ""),
        ("density", tr("Density"), "density"),
        ("yield_mpa", tr("Yield Strength"), "pressure"),
        ("ultimate_mpa", tr("Ultimate Tensile Strength"), "pressure"),
    )
    if kind == "modal":
        rows = rows[:3]
    elif kind == "buckling" and not core.breaks_first(props):
        rows = rows[:4]
    elif kind in rules.HEAT_ONLY:
        rows = ()
    if rules.has_heat(kind):
        rows += (("conductivity", tr("Thermal Conductivity"), "conductivity"),)
    if kind == "thermal_stress":
        rows += (("expansion", tr("Thermal Expansion"), "expansion"),)
    for key, label, family in rows:
        value = props.get(key)
        if value is None or value != value:
            text = tr("{property}: none", property=label)
        elif family == "pressure":
            text = tfmt("{name}: {value}", name=label, value=score.format_quantity(value, "pressure", 4, stress))
        elif family in ("conductivity", "expansion"):
            unit = {"conductivity": "W/(m K)", "expansion": "um/(m K)"}[family]
            text = tfmt("{name}: {value}", name=label, value="%s %s" % (core.fmt(value), unit))
        elif family == "density":
            text = tfmt("{name}: {value}", name=label, value="%s %s" % (core.fmt(value * density_factor), density_unit))
        else:
            text = tfmt("{name}: {value}", name=label, value=core.fmt(value))
        if key in filled:
            text += tr("  (a typical value: this material came without one)")
        lines.append(text)
    if rules.has_safety(kind) and core.strength(props, basis) is None:
        lines.append(
            tr("No yield strength: the safety factor cannot be shown for this body.")
            if basis == "yield"
            else tr("No ultimate tensile strength: the safety factor cannot be shown for this body.")
        )
    if core.breaks_first(props) and (
        kind == "buckling" or (rules.has_safety(kind) and basis == "yield")
    ):
        what = tr("The safety factor") if rules.has_safety(kind) else tr("The study")
        lines.append(core.BREAKS_FIRST % (name, what))
    lines += simulation_print_ui.words(props)
    return tjoin("\n", lines)


def body_title(body):
    """A body's name in Study Materials: inside a component, "<component> / <body>". A design
    of inserted parts has a "Body1" in every component (VEX journey: 18 rows of "Body1", no
    way to tell rail 1 from a screw); Fusion lists the bodies under their components."""
    try:
        from . import components

        part = components.container_of(body)
        if part is not None:
            return "%s / %s" % (part.Label, body.Label)
    except Exception as exc:
        warn("study materials: %s" % exc)
    return body.Label


def _basis_combo(name):
    box = QtWidgets.QComboBox()
    box.setObjectName(name)
    box.addItem(tr("Yield Strength"), "yield")
    box.addItem(tr("Ultimate Tensile Strength"), "ultimate")
    box.setToolTip(
        tr("Yield strength / von Mises stress (Fusion's default), or ultimate tensile strength / "
        "1st principal stress")
    )
    return box


class MaterialsPanel(_SimPanel):
    """Fusion's Study Materials (research 3.3): one row per body, the study material
    "(Same as Model)" by default (the body's own physical material) or another one for this
    study only, the safety factor's basis, and the properties the solve uses."""

    title = tr("Study Materials")
    icon = "sim_materials"
    last = None

    def __init__(self, doc, study):
        super().__init__(doc, "Study Materials")  # no-tr
        MaterialsPanel.last = self
        self.study = study
        self.form.setObjectName("Fission180SimMaterials")
        sim = _sim()
        self.bodies = sim.lattices.solid_bodies(doc)
        chosen = {b.Name for b in sim.study_bodies(study)}
        self.choices = _material_rows()
        self.table = QtWidgets.QTableWidget(len(self.bodies), 5)
        self.table.setObjectName("Fission180SimMaterialsTable")
        self.table.setHorizontalHeaderLabels(
            [tr("Body"), tr("In Study"), tr("Model Material"), tr("Study Material"), tr("Safety Factor")]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.combos = []
        self.bases = []
        self.ticks = []
        data = sim.study_data(study)
        for row, body in enumerate(self.bodies):
            item = QtWidgets.QTableWidgetItem(body_title(body))
            item.setFlags(item.flags() & ~QtCore.Qt.ItemIsEditable)
            self.table.setItem(row, 0, item)
            tick = QtWidgets.QCheckBox()
            tick.setObjectName("Fission180SimInStudy_%s" % body.Name)
            tick.setChecked(body.Name in chosen)
            tick.setToolTip(tr("Untick to leave this body out of the study"))
            tick.toggled.connect(lambda _on, r=row: self._row_changed(r))
            self.table.setCellWidget(row, 1, tick)
            self.ticks.append(tick)
            name, _props = sim.model_material(body)
            model = QtWidgets.QTableWidgetItem(sim.material_label(name))
            model.setFlags(model.flags() & ~QtCore.Qt.ItemIsEditable)
            self.table.setItem(row, 2, model)
            combo = QtWidgets.QComboBox()
            combo.setObjectName("Fission180SimStudyMaterial_%s" % body.Name)
            # (as wide as its longest material it ran out of the panel)
            combo.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(14)
            combo.addItem(SAME, None)
            for label, key in self.choices:
                combo.addItem(label, key)
            key = data["materials"].get(body.Name)
            index = combo.findData(key) if key else 0
            combo.setCurrentIndex(max(index, 0))
            combo.currentIndexChanged.connect(lambda _i, r=row: self._row_changed(r))
            self.table.setCellWidget(row, 3, combo)
            self.combos.append(combo)
            basis = _basis_combo("Fission180SimSafetyBasis_%s" % body.Name)
            basis.setCurrentIndex(basis.findData(sim.body_basis(study, body, data)))
            basis.currentIndexChanged.connect(lambda _i, r=row: self._basis_changed(r))
            self.table.setCellWidget(row, 4, basis)
            self.bases.append(basis)
        alone = len(self.bodies) == 1
        self.kind = data["type"]
        judged = rules.has_safety(self.kind)
        self.table.setColumnHidden(4, not judged)
        if alone:  # (it cannot be left out, and the box under the table is its safety factor)
            self.table.setColumnHidden(1, True)
            self.table.setColumnHidden(4, True)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setStretchLastSection(True)  # (no blank header end)
        self.table.setMinimumHeight(60 + 28 * min(len(self.bodies), 6))
        if len(self.bodies) <= 6:  # (no empty rows: the print settings are below it)
            self.table.setMaximumHeight(self.table.minimumHeight() + 12)
        self.table.currentCellChanged.connect(lambda r, *_a: self._show_props(r))
        self.table.cellDoubleClicked.connect(lambda r, *_a: self._show_props(r))
        self.layout.addRow(self.table)
        # every row at once (a body's own choice is in its row)
        self.basis = _basis_combo("Fission180SimSafetyBasis")
        self._show_shared_basis(data["settings"]["safety_basis"])
        self.basis.currentIndexChanged.connect(lambda *_a: self._basis_for_all())
        if judged:
            self.layout.addRow(tr("Safety Factor") if alone else tr("Safety Factor, All"), self.basis)
        else:
            self.basis.setParent(self.form)
            self.basis.hide()
        self.prints = simulation_print_ui.PrintRows(
            self.layout, study, self.bodies, lambda: self._show_props(self._row())
        )
        if self.kind == rules.MOLDING:
            from . import simulation_molding_ui

            simulation_molding_ui.only_known_plastics(self)
        self.behaviour = None
        if nl.stepped(self.kind):
            from . import simulation_steps_settings

            simulation_steps_settings.no_prints(self.prints, self.layout)
            self.behaviour = simulation_steps_settings.BehaviourRows(
                self.layout,
                study,
                self.bodies,
                design_units(doc)["pressure"],
                lambda b: self._material(self.bodies.index(b)),
                self._behaviour_changed,
            )
        self.props = simulation_print_ui.TallLabel()
        self.props.setObjectName("Fission180SimMaterialProps")
        self.props.setWordWrap(True)
        self.props.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self.layout.addRow(self.props)
        note = _note(
            tjoin(" ", [
                tr("A study material is for this study only: the body's own material in the design does not change."),
                score.limits(self.kind),
            ]),
            tall=nl.stepped(self.kind),
        )
        self.layout.addRow(note)
        self.finish_layout()
        if self.bodies:
            self.table.selectRow(0)
            self._show_props(0)
        else:
            from . import simulation_lattice

            said = [tr("The design has no solid body to simulate."), simulation_lattice.refused(self.study.Document)]
            self.message.setText(tjoin(" ", [s for s in said if s]))

    def _row(self):
        row = self.table.currentRow()
        return row if row >= 0 else 0

    def _key(self, row):
        return self.combos[row].currentData()

    def _row_changed(self, row):
        self.table.selectRow(row)
        self._show_props(row)

    def _show_shared_basis(self, default="yield"):
        """The box for every row: the basis they share, blank when they differ."""
        found = {b.currentData() for b in self.bases} or {default}
        blocked = self.basis.blockSignals(True)
        self.basis.setCurrentIndex(self.basis.findData(found.pop()) if len(found) == 1 else -1)
        self.basis.blockSignals(blocked)

    def _basis_changed(self, row):
        self._show_shared_basis()
        self._row_changed(row)

    def _basis_for_all(self):
        if self.basis.currentIndex() < 0:
            return
        for box in self.bases:
            blocked = box.blockSignals(True)
            box.setCurrentIndex(self.basis.currentIndex())
            box.blockSignals(blocked)
        self._show_props(self._row())

    def _show_props(self, row):
        try:
            if row is None or row < 0 or row >= len(self.bodies):
                return
            body = self.bodies[row]
            sim = _sim()
            if self.kind == rules.MOLDING:
                from . import simulation_molding

                self.props.setText(simulation_molding.material_text(self.doc, body, self._key(row)))
                return
            if self.prints.name != body.Name:
                self.prints.show(body)
            name, props = self._material(row)
            if self.behaviour is not None:
                self.behaviour.show(body)
            self._show_layers()
            text = _props_text(
                sim.material_label(name),
                props,
                self.bases[row].currentData(),
                design_units(self.doc),
                self.kind,
            )
            if not self.ticks[row].isChecked():
                text = tr("{body} is left out of this study.", body=body_title(body)) + "\n" + text
            self.props.setText(text)
            self._behaviour_changed()
        except Exception as exc:
            self.props.setText("")
            warn("study materials: %s" % exc)

    def _material(self, row):
        """(name, props) of a body's study material as the dialog has it now."""
        body, key, sim = self.bodies[row], self._key(row), _sim()
        heat = "strain" if nl.stepped(self.kind) else rules.has_heat(self.kind)
        if key:
            from . import material

            name, props = sim.card(material.material_of(material.entry(key)), heat)
        else:
            name, props = sim.model_material(body, heat)
        opts = self.prints.opts(body)
        if opts:
            share = simulation_print.rough_share(body, opts)
            name, props = print_core.effective(name, props, opts, share)
        return name, props

    def _behaviour_problem(self):
        """What is wrong with the Advanced Properties of the bodies in the study."""
        if self.behaviour is None:
            return ""
        rows = [b for b, tick in zip(self.bodies, self.ticks) if tick.isChecked()]
        return next((p for p in (self.behaviour.problem(b.Name) for b in rows) if p), "")

    def _behaviour_changed(self):
        if self.behaviour is not None:
            ok_when(self._behaviour_problem())

    def cleanup(self):
        try:
            from . import simulation_glyphs

            simulation_glyphs.clear_preview()
        except Exception as exc:
            warn("study materials: %s" % exc)
        super().cleanup()

    def _show_layers(self):
        """The layers of the printed bodies, drawn on them as the dialog has them now."""
        from . import simulation_glyphs

        rows = [(b, self.prints.opts(b)) for b, t in zip(self.bodies, self.ticks) if t.isChecked()]
        simulation_glyphs.preview_layers(self.doc, [row for row in rows if row[1]])

    def apply(self):
        if not bodies.alive(self.study):
            return tr("The study is gone (undone or deleted).")
        ticked = [b for b, t in zip(self.bodies, self.ticks) if t.isChecked()]
        if self.bodies and not ticked:
            return tr("Keep at least one body in the study.")
        if self._behaviour_problem():
            return self._behaviour_problem()
        sim = _sim()
        for body, combo in zip(self.bodies, self.combos):
            sim.set_study_material(self.study, body, combo.currentData())
            if self.prints.opts(body) != simulation_print.options(self.study, body):
                simulation_print.set_options(self.study, body, self.prints.opts(body))
        if self.behaviour is not None:
            self.behaviour.keep(self.study, ticked)
        every = {b.Name for b in sim.design_bodies(self.doc)}
        names = {b.Name for b in ticked}
        current = list(getattr(self.study, "SimBodies", None) or [])
        if not current and names == every:
            pass  # every body, shown or hidden: the study keeps following the design (empty list)
        elif [b.Name for b in current] != [b.Name for b in ticked]:
            self.study.SimBodies = ticked
        chosen = {b.currentData() for b in self.bases}
        if len(chosen) == 1:
            sim.set_settings(self.study, {"safety_basis": chosen.pop()})
        else:
            for body, box in zip(self.bodies, self.bases):
                sim.set_body_basis(self.study, body, box.currentData())
        log("study materials of %s changed" % self.study.Label)
        return None


def open_materials(study):
    from . import commands

    if not commands.finish_open_dialog() or _busy(study):
        return None
    return _show_panel(MaterialsPanel(study.Document, study))


# -- gravity ------------------------------------------------------------------------------------
def toggle_gravity(study):
    """Fusion's Toggle Gravity On / Off (gravity is off in a new study, research 3.5)."""
    from . import commands

    if not commands.finish_open_dialog() or _busy(study):
        return None
    sim = _sim()
    on = not sim.settings(study)["gravity"]["on"]
    _transaction(
        study.Document,
        "Gravity %s" % ("On" if on else "Off"),  # no-tr
        lambda: sim.set_settings(study, {"gravity": {"on": on}}),
    )
    commands.tell(
        tr("Gravity on for {study}.", study=study.Label) if on else tr("Gravity off for {study}.", study=study.Label)
    )
    _ui().refresh()
    return on


# -- contacts -----------------------------------------------------------------------------------
def contact_pairs(study, tolerance=None):
    """[(body, body, gap mm)] of the study's bodies that touch (within `tolerance`, the study's
    contact tolerance by default): Fusion makes them bonded contacts at solve time."""
    sim = _sim()
    if tolerance is None:
        tolerance = float(sim.settings(study)["contact_tolerance"])
    found = sim.study_bodies(study)
    shapes = []
    for body in found:
        try:
            shapes.append((body, bodies.global_shape(body, copy=False)))
        except Exception:
            continue
    near = body_gap.close_pairs([body_gap.Measured(s) for _b, s in shapes], tolerance)
    return [(shapes[i][0], shapes[j][0], gap) for i, j, gap in near]


class ContactsPanel(_SimPanel):
    """Fusion's Automatic Contacts (research 3.6): the Contact Detection Tolerance and
    Generate, which lists the bodies close enough to be bonded."""

    title = tr("Automatic Contacts")
    icon = "sim_contacts"
    last = None

    def __init__(self, doc, study):
        super().__init__(doc, "Automatic Contacts")  # no-tr
        ContactsPanel.last = self
        self.study = study
        self.form.setObjectName("Fission180SimContacts")
        settings = _sim().settings(study)
        self.units = design_units(doc)
        self.tolerance = LengthSpin(
            "Fission180SimContactsTolerance",
            0.0,
            10.0,
            float(settings["contact_tolerance"]),
            self.units["length"],
            0.05,
        )
        self.layout.addRow(tr("Contact Detection Tolerance"), self.tolerance)
        kind = _contact_combo("Fission180SimContactsType", settings["contacts"])
        self.kind = kind
        self.layout.addRow(tr("Contact Type"), kind)
        self.generate = QtWidgets.QPushButton(tr("Generate"))
        self.generate.setObjectName("Fission180SimContactsGenerate")
        self.generate.clicked.connect(self._generate)
        self.layout.addRow(self.generate)
        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setObjectName("Fission180SimContactsTable")
        self.table.setHorizontalHeaderLabels([tr("Body 1"), tr("Body 2"), tr("Gap", about="distance between two bodies that touch or nearly touch"), tr("Type")])
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(120)
        self.layout.addRow(self.table)
        self.layout.addRow(
            _note(
                tr("Bodies closer than the tolerance get this contact type when the study solves "
                "(Bonded: glued together); bodies farther apart are not joined. Contact Manager "
                "gives a pair a type of its own.")
            )
        )
        self.finish_layout()
        self.pairs = []

    def _generate(self):
        try:
            with contact_progress.window():
                self.pairs = contact_pairs(self.study, self.tolerance.mm())
            self.table.setRowCount(len(self.pairs))
            sim = _sim()
            automatic = self.kind.currentData()
            data = sim.study_data(self.study)
            kinds = []
            for row, (a, b, gap) in enumerate(self.pairs):
                gap_text = score.format_quantity(gap, "length", 3, self.units["length"])
                saved = data.get("contacts", {}).get(core.contact_key(a.Name, b.Name))
                kind = core.contact_options(saved, automatic)["type"]
                kinds.append(kind)
                for col, text in enumerate((a.Label, b.Label, gap_text, core.contact_title(kind))):
                    item = QtWidgets.QTableWidgetItem(text)
                    item.setFlags(item.flags() & ~QtCore.Qt.ItemIsEditable)
                    self.table.setItem(row, col, item)
            self.message.setStyleSheet(NOTE_STYLE)
            if not self.pairs:
                self.message.setText(tr("No bodies touch within this tolerance."))
            elif len(set(kinds)) == 1:
                self.message.setText(_contacts_of_one_type(kinds[0], len(self.pairs)))
            else:
                self.message.setText(trn("{n} contact.", "{n} contacts.", len(self.pairs)))
        except body_gap.Stopped:
            self.message.setText("%s." % contact_progress.STOPPED)
        except Exception as exc:
            warn("automatic contacts: %s" % exc)

    def apply(self):
        if not bodies.alive(self.study):
            return tr("The study is gone (undone or deleted).")
        _sim().set_settings(
            self.study,
            {"contact_tolerance": self.tolerance.mm(), "contacts": self.kind.currentData()},
        )
        return None


def _contacts_of_one_type(kind, count):
    return {
        "bonded": trn("{n} bonded contact.", "{n} bonded contacts.", count),
        "offset_bonded": trn("{n} offset bonded contact.", "{n} offset bonded contacts.", count),
        "separation": trn("{n} separation contact.", "{n} separation contacts.", count),
        "sliding": trn("{n} sliding contact.", "{n} sliding contacts.", count),
        "rough": trn("{n} rough contact.", "{n} rough contacts.", count),
    }.get(kind) or trn("{n} pair set to no contact.", "{n} pairs set to no contact.", count)


def _contact_combo(name, current, with_automatic=False):
    """A list of Fusion's contact types (the ones not built greyed, with why), `current`
    chosen; with_automatic: a first entry "Automatic" (the study's automatic type)."""
    kind = QtWidgets.QComboBox()
    kind.setObjectName(name)
    if with_automatic:
        kind.addItem(tr("Automatic"), None)
    for key, title, available in core.CONTACT_TYPES:
        kind.addItem(title, key)
        item = kind.model().item(kind.count() - 1)
        if available:
            item.setToolTip(core.CONTACT_DESCRIPTIONS.get(key, ""))
        else:
            item.setEnabled(False)
            item.setToolTip(core.CONTACT_NOT_AVAILABLE)
    kind.setCurrentIndex(max(kind.findData(current), 0))
    return kind


def open_contacts(study):
    from . import commands

    if motion.moving(_sim().study_data(study)["type"]):
        from . import simulation_motion_ui

        return simulation_motion_ui.open_contacts(study)
    if not commands.finish_open_dialog() or _busy(study):
        return None
    return _show_panel(ContactsPanel(study.Document, study))


class _TableDialog(FocusBack, QtWidgets.QDialog):
    pass


def _table_dialog(name, title, headers, rows, note=""):
    dialog = _TableDialog(Gui.getMainWindow())
    dialog.setObjectName(name)
    dialog.setWindowTitle(title)
    layout = QtWidgets.QVBoxLayout(dialog)
    table = QtWidgets.QTableWidget(len(rows), len(headers))
    table.setObjectName(name + "Table")
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            table.setItem(r, c, QtWidgets.QTableWidgetItem(str(text)))
    table.resizeColumnsToContents()
    table.horizontalHeader().setStretchLastSection(True)
    layout.addWidget(table)
    if note:
        layout.addWidget(_note(note))
    close = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
    close.rejected.connect(dialog.reject)
    layout.addWidget(close)
    dialog.resize(560, 300)
    dialog.show()
    return _keep(dialog)


class ContactManager(FocusBack, QtWidgets.QDialog):
    """Fusion's Contact Manager (research 3.6): every pair of the study's bodies that touch,
    with its contact type, which can be changed per pair (Separation also takes a friction
    coefficient). OK changes the study (one undo step), Cancel / Esc nothing."""

    last = None

    def __init__(self, study):
        super().__init__(Gui.getMainWindow())
        ContactManager.last = self
        self.study = study
        sim = _sim()
        self.setObjectName("Fission180SimContactManager")
        self.setWindowTitle(tr("Contact Manager"))
        layout = QtWidgets.QVBoxLayout(self)
        length = design_units(study.Document)["length"]
        self.pairs = contact_pairs(study)
        # (then the pairs with a gap within Offset Bonded's search distance: they do not
        # touch, only Offset Bonded glues them)
        self.gap_rows = set()
        try:
            for a, b, gap in sim.near_pairs(study):
                self.gap_rows.add(len(self.pairs))
                self.pairs.append((a, b, gap))
        except Exception as exc:
            warn("contact manager: the pairs with a gap: %s" % exc)
        self.table = QtWidgets.QTableWidget(len(self.pairs), 6)
        self.table.setObjectName("Fission180SimContactManagerTable")
        self.table.setHorizontalHeaderLabels(
            [tr("Body 1"), tr("Body 2"), tr("Type"), tr("Friction"), tr("Penetration"), tr("Gap", about="distance between two bodies that touch or nearly touch")]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.kinds, self.frictions, self.penetrations, self.start = [], [], [], []
        automatic = sim.settings(study)["contacts"]
        saved = sim.study_data(study).get("contacts", {})
        for row, (a, b, gap) in enumerate(self.pairs):
            own = saved.get(core.contact_key(a.Name, b.Name))
            opts = core.contact_options(own, automatic)
            self.start.append(
                (
                    own["type"] if isinstance(own, dict) else None,
                    opts["friction"],
                    opts.get("penetration", "symmetric"),
                )
            )
            texts = (
                a.Label,
                b.Label,
                core.contact_title(opts["type"]),
                "",
                "",
                score.format_quantity(gap, "length", 3, length),
            )
            for col, text in enumerate(texts):
                self.table.setItem(row, col, QtWidgets.QTableWidgetItem(text))
            kind = _contact_combo(
                "Fission180SimContactManagerType%d" % row,
                opts["type"] if isinstance(own, dict) else None,
                with_automatic=True,
            )
            kind.setItemText(0, tr("Automatic ({type})", type=core.contact_title(automatic)))
            if row in self.gap_rows:
                if automatic not in core.GAP_CONTACT_TYPES:
                    kind.setItemText(0, tr("Automatic (none: a gap)"))
                for i in range(1, kind.count()):
                    if kind.itemData(i) not in core.GAP_CONTACT_TYPES:
                        item = kind.model().item(i)
                        item.setEnabled(False)
                        item.setToolTip(
                            tr("These bodies do not touch (a gap): only Offset Bonded acts "
                            "across it.")
                        )
            friction = NumberBox()
            friction.setObjectName("Fission180SimContactManagerFriction%d" % row)
            friction.setRange(0.0, 10.0)
            friction.setDecimals(2)
            friction.setSingleStep(0.05)
            friction.setValue(opts["friction"])
            friction.setToolTip(
                tr("Separation only: how much the faces resist sliding while they press "
                "(0 = no friction)")
            )
            penetration = QtWidgets.QComboBox()
            penetration.setObjectName("Fission180SimContactManagerPenetration%d" % row)
            for key, title in core.PENETRATION_TYPES:
                penetration.addItem(title, key)
            penetration.setCurrentIndex(
                max(penetration.findData(opts.get("penetration", "symmetric")), 0)
            )
            penetration.setToolTip(
                tr("Separation and Rough: Symmetric keeps either body out of the other (the "
                "default); Unsymmetric only the second out of the first (faster)")
            )
            self.table.setCellWidget(row, 2, kind)
            self.table.setCellWidget(row, 3, friction)
            self.table.setCellWidget(row, 4, penetration)
            self.penetrations.append(penetration)
            kind.currentIndexChanged.connect(lambda _i, r=row: self._kind_changed(r))
            self.kinds.append(kind)
            self.frictions.append(friction)
        for row in range(len(self.pairs)):
            self._kind_changed(row)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table)
        layout.addWidget(
            _note(
                tjoin(" ", [
                    tr("Bonded: glued. Separation: may open and slide. Sliding: slides but never "
                       "opens. Rough: may open but never slides. No Contact: no force between them. "
                       "Offset Bonded: glued across a gap (bodies within the search distance, Study "
                       "Settings > Contacts). Separation and Rough take longer to solve (in steps)."),
                ] + ([] if self.pairs else [tr("No bodies of this study touch.")]))
            )
        )
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(self._ok)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(640, 320)

    def _kind(self, row):
        """The type chosen for row `row` (the study's automatic one for "Automatic")."""
        key = self.kinds[row].currentData()
        return key if key else _sim().settings(self.study)["contacts"]

    def _kind_changed(self, row):
        try:
            kind = self._kind(row)
            self.frictions[row].setEnabled(kind == "separation")
            if row < len(self.penetrations):
                self.penetrations[row].setEnabled(kind in core.CONTACT_NONLINEAR)
            item = self.table.item(row, 2)
            if item is not None:
                gap = row in self.gap_rows and kind not in core.GAP_CONTACT_TYPES
                item.setText(tr("None (a gap)") if gap else core.contact_title(kind))
        except Exception as exc:
            warn("contact manager: %s" % exc)

    def changes(self):
        """[(body, body, type or None, friction, penetration)] of the rows changed since it
        opened."""
        out = []
        for row, (a, b, _gap) in enumerate(self.pairs):
            key = self.kinds[row].currentData()
            friction = float(self.frictions[row].value())
            penetration = self.penetrations[row].currentData()
            was_key, was_friction, was_penetration = self.start[row]
            if (
                key != was_key
                or (key == "separation" and abs(friction - was_friction) > 1e-12)
                or (key in core.CONTACT_NONLINEAR and penetration != was_penetration)
            ):
                out.append((a, b, key, friction, penetration))
        return out

    def _ok(self):
        try:
            changed = self.changes()
            if changed and bodies.alive(self.study):
                doc = self.study.Document
                doc.openTransaction("Contact Manager")  # no-tr
                try:
                    for a, b, key, friction, penetration in changed:
                        _sim().set_contact(self.study, a, b, key, friction, penetration)
                finally:
                    transactions.close(doc)
                _refresh(self.study)
        except Exception as exc:
            warn("contact manager: %s" % exc)
        self.accept()


def _refresh(study):
    """The SIMULATION browser and pre-check after a change made outside a task panel."""
    try:
        from . import simulation_ui

        simulation_ui.refresh()
    except Exception as exc:
        warn("simulation refresh: %s" % exc)


def open_contact_manager(study):
    """Fusion's Contact Manager (research 3.6): the pairs by bodies, a type per pair."""
    try:
        kind = ContactManager
        if motion.moving(_sim().study_data(study)["type"]):
            from . import simulation_motion_ui

            kind = simulation_motion_ui.PairManager
        with contact_progress.window():
            dialog = kind(study)
    except body_gap.Stopped:
        return None
    dialog.show()
    return _of_design(study.Document, _keep(dialog))


# -- Load Case Attributes ------------------------------------------------------------------------
def _where(item):
    sim = _sim()
    data = sim.item_data(item)
    if core.kind_info(data["category"], data["kind"]).get("family") == "global":
        return tr("Every body")
    counts = {}
    for obj, sub in sim._picks(item.References):
        name = sub.split(".")[-1]
        key = (obj.Label, name[:4])
        counts[key] = counts.get(key, 0) + 1
    parts = []
    for (label, kind), n in counts.items():
        parts.append(
            {
                "Face": trn("{body}: {n} face", "{body}: {n} faces", n, body=label),
                "Edge": trn("{body}: {n} edge", "{body}: {n} edges", n, body=label),
                "Vert": trn("{body}: {n} corner", "{body}: {n} corners", n, body=label),
            }.get(kind) or trn("{body}: {n} whole body", "{body}: {n} whole bodies", n, body=label)
        )
    return tjoin("; ", parts) or tr("nothing")


def _direction_text(data, item=None):
    kept = core.options(data["category"], data["kind"], data["options"])
    try:
        opts = kept if item is None else _sim().current_options(item)
    except core.SimulationError as exc:
        return str(exc)
    if data["category"] != "load" or core.kind_info("load", data["kind"]).get("roles"):
        return ""
    if core.kind_info("load", data["kind"]).get("family") in ("thermal", "cooling"):
        return "-"  # (heat has none)
    if data["kind"] == "point_mass":
        return tr("At ({point}) mm", point=", ".join(core.fmt(c) for c in opts["point"]))
    if core.kind_info("load", data["kind"]).get("family") == "global" and item is not None:
        try:
            from . import simulation_extras

            point, d = simulation_extras.reference(item)
            text = "(%s)" % ", ".join(core.fmt(c, 3) for c in d)
            if data["kind"] == "angular_global":
                text = tr(
                    "About {axis} through ({point}) mm",
                    axis=text,
                    point=", ".join(core.fmt(c) for c in point),
                )
            return text
        except core.SimulationError as exc:
            return str(exc)
    if opts.get("direction") == "normal":
        return tr("Normal to the faces (flipped)") if opts.get("flip") else tr("Normal to the faces")
    vector = opts.get("vector")
    if vector:
        try:
            v = core.unit_vector(vector)
            if opts.get("flip"):
                v = [-c for c in v]
            text = "(%s)" % ", ".join(core.fmt(c, 3) for c in v)
            angles = None
            if item is not None:
                angles = _sim().direction_angles(item, kept)
                if _sim().direction_reference(item, kept) is not None:
                    text = tr("Along the picked face or edge: {direction}", direction=text)
            if angles:
                turns = ", ".join(
                    "%s %s deg" % (a, core.fmt(d, 4)) for a, d in zip("XYZ", angles) if d
                )
                text = (
                    tr("Angle from the face ({angles}): {direction}", angles=turns, direction=text)
                    if turns
                    else tr("Angle from the face: {direction}", direction=text)
                )
            return text
        except Exception:
            return ""
    return tr("Into the faces") if not opts.get("flip") else tr("Out of the faces")


def attribute_rows(study):
    """[(name, type, location, size, direction, status)] of every constraint and load."""
    sim = _sim()
    units = design_units(study.Document)
    lost = {i.Name for i in sim.lost_items(study)}
    rows = []
    for item in sim.items(study, case="active"):
        data = sim.item_data(item)
        if data["category"] not in ("constraint", "load"):
            continue  # (local mesh controls are not in the load case)
        try:
            info = core.kind_info(data["category"], data["kind"])
            title = info["title"]
            size = score.describe(data["category"], data["kind"], data["options"], units)
        except Exception:
            title, size = data["kind"], ""
        status = (
            tr("Suppressed") if item.Suppressed else (tr("Lost its faces") if item.Name in lost else tr("OK"))
        )
        rows.append(
            (
                item.Label,
                title,
                _where(item),
                size if data["category"] == "load" else size.replace(title, "").strip(" ()") or "-",
                _direction_text(data, item),
                status,
            )
        )
    gravity = sim.settings(study)["gravity"]
    if gravity.get("on"):
        rows.append(
            (
                tr("Gravity"),
                tr("Gravity"),
                tr("Every body"),
                score.format_quantity(gravity["g"], "acceleration", 4, units["acceleration"]),
                "(%s)" % ", ".join(core.fmt(c, 3) for c in gravity["direction"]),
                tr("OK"),
            )
        )
    return rows


def open_attributes(study):
    """Fusion's Load Case Attributes (research 3.11): every load and constraint with where
    it is, its size, its direction and whether it is placed correctly."""
    return _of_design(
        study.Document,
        _table_dialog(
            "Fission180SimAttributes",
            tr("Load Case Attributes: {study}, {case}", study=study.Label, case=_sim().case_label(study, _sim().active_case(study))),
            [tr("Name"), tr("Type"), tr("Location", about="where on the part"), tr("Magnitude"), tr("Direction"), tr("Status")],
            attribute_rows(study),
        ),
    )


# -- Pre-check ----------------------------------------------------------------------------------
class PrecheckDialog(FocusBack, QtWidgets.QDialog):
    """Fusion's Pre-check list (research 3.9): the traffic light and what may be missing."""

    def __init__(self, study):
        super().__init__(Gui.getMainWindow())
        self.study = study
        self.setObjectName("Fission180SimPrecheck")
        self.setWindowTitle(tr("Pre-check: {study}", study=study.Label))
        layout = QtWidgets.QVBoxLayout(self)
        state, checks = _ui().precheck_state(study)
        self.state = state
        self.checks = checks
        head = QtWidgets.QHBoxLayout()
        picture = QtWidgets.QLabel()
        picture.setPixmap(ui_icon(score.light_icon(state)).pixmap(32, 32))
        head.addWidget(picture)
        title = QtWidgets.QLabel(score.light_text(state))
        title.setObjectName("Fission180SimPrecheckTitle")
        title.setStyleSheet("font-weight: bold;")
        head.addWidget(title, 1)
        layout_items.add_layout(layout, head)
        self.list = QtWidgets.QListWidget()
        self.list.setObjectName("Fission180SimPrecheckList")
        for level, text in checks:
            item = QtWidgets.QListWidgetItem(
                ui_icon("sim_precheck_error" if level == "error" else "sim_precheck_warn"), text
            )
            item.setToolTip(text)
            self.list.addItem(item)
        self.list.setWordWrap(True)
        if not checks:
            self.list.addItem(tr("Nothing is missing."))
        layout.addWidget(self.list)
        buttons = QtWidgets.QHBoxLayout()
        buttons.addStretch(1)
        self.repair = None
        if state == "red" and self._repair_opens() != "precheck":
            # Fusion's Repair, as in the Solve dialog: to the first thing to fix
            self.repair = QtWidgets.QPushButton(tr("Repair"))
            self.repair.setObjectName("Fission180SimPrecheckRepair")
            self.repair.setToolTip(tr("Take me to what stops it from solving"))
            self.repair.clicked.connect(self._repair)
            buttons.addWidget(self.repair)
        self.solve = QtWidgets.QPushButton(tr("Solve"))
        self.solve.setObjectName("Fission180SimPrecheckSolve")
        self.solve.setEnabled(state != "red")
        self.solve.clicked.connect(self._solve)
        close = QtWidgets.QPushButton(tr("Close"))
        close.setObjectName("Fission180SimPrecheckClose")
        close.clicked.connect(self.reject)
        buttons.addWidget(self.solve)
        buttons.addWidget(close)
        layout_items.add_layout(layout, buttons)
        # as tall as its list (one line when nothing is missing)
        self.resize(520, 130 + 34 * min(max(len(checks), 1), 8))

    def _solve(self):
        try:
            self.accept()
            from . import simulation_solve_dialog

            simulation_solve_dialog.open_solve()
        except Exception as exc:
            warn("pre-check: %s" % exc)

    def _repair_opens(self):
        try:
            from . import simulation_solve_dialog

            info = simulation_solve_dialog.repair_info(self.study)
            return score.repair_step(info)[0]
        except Exception as exc:
            log("pre-check: what Repair would open is not known (%s)" % exc)
            return "precheck"

    def _repair(self):
        try:
            self.accept()
            from . import simulation_solve_dialog

            simulation_solve_dialog.repair(self.study)
        except Exception as exc:
            warn("pre-check: %s" % exc)


def open_precheck(study):
    try:
        with contact_progress.window():
            dialog = PrecheckDialog(study)
    except body_gap.Stopped:
        return None
    dialog.show()
    log("pre-check of %s: %s" % (study.Label, dialog.state))
    return _keep(dialog)


# -- DOF View -----------------------------------------------------------------------------------
AXES = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def free_bodies(study):
    """Bodies of the study that nothing holds: no constraint on them, and not touching a held
    body (through other bodies) (Fusion's DOF View shows these, research 3.8)."""
    return list(_sim().loose_bodies(study))


def _box_centre(found):
    box = None
    for body in found:
        bb = bodies.global_shape(body, copy=False).BoundBox
        if box is None:
            box = bb
        else:
            box.add(bb)
    if box is None:
        return None, 1.0
    return (box.Center.x, box.Center.y, box.Center.z), max(box.DiagonalLength, 1.0)


def free_motions(study):
    """[(bodies, centre (x, y, z), [(kind "slide" / "turn", direction, point on the axis)])] of
    the study's pieces (bodies glued together move as one) that can still move: every way for
    a piece nothing holds, the ways its constraints leave free for a piece held in part (the
    engine's not-held analysis)."""
    sim = _sim()
    try:
        return sim.free_motions(study)
    except Exception as exc:
        log("DOF View: the bodies held by nothing only (%s)" % exc)
    out = []
    for body in free_bodies(study):
        centre, _size = _box_centre([body])
        if centre is not None:
            modes = [("slide", list(a), None) for a in AXES]
            modes += [("turn", list(a), list(centre)) for a in AXES]
            out.append(([body], centre, modes))
    return out


def describe_motion(mode, size=1.0):
    """A free movement in words ("turn about an axis along X through (5, 0, 0)"), the
    rounding noise taken away (simulation_core.describe_free_mode)."""
    return core.describe_free_mode(mode, size)


def dof_view(study):
    """Fusion's DOF View, a toggle (research 3.8): on, arrows show how the study's bodies can
    still move (every way for a body nothing holds; the slides and turns its constraints leave
    free for one held in part), those bodies are selected and named; off, the arrows go."""
    from . import commands, simulation_glyphs

    ui = _ui()
    on = not ui.STATE.get("dof")
    ui.STATE["dof"] = on
    simulation_glyphs.set_dof(on)
    if not on:
        ui.refresh()
        commands.tell(tr("DOF View off."))
        return []
    if not _sim().study_bodies(study):
        ui.refresh()
        from . import simulation_lattice

        said = [
            tr("DOF View: {study} has no solid body to show.", study=study.Label),
            simulation_lattice.refused(study.Document),
        ]
        commands.tell(tjoin(" ", [s for s in said if s]))
        return []
    motions = free_motions(study)
    free = [body for piece, _centre, _modes in motions for body in piece]
    try:
        Gui.Selection.clearSelection()
        for body in free:
            Gui.Selection.addSelection(body.Document.Name, body.Name)
    except Exception:
        pass
    ui.refresh()
    if motions:
        parts = []
        for piece, _centre, modes in motions:
            names = ", ".join(b.Label for b in piece)
            if len(modes) >= 6:
                parts.append(tr("{bodies}: held by nothing", bodies=names))
            else:
                _c, size = _box_centre(piece)
                parts.append(
                    tr("{bodies}: can still {motions}", bodies=names, motions=tjoin("; ", [describe_motion(m, size) for m in modes]))
                )
        commands.tell(
            tr("DOF View: not held yet (selected; the arrows show how they can move): {motions}. Add "
            "constraints, or let them touch a held body, until nothing can move.", motions=tjoin(". ", parts))
        )
    else:
        commands.tell(tr("DOF View: every body of {study} is held.", study=study.Label))
    return free
