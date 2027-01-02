# SPDX-License-Identifier: LGPL-2.1-or-later
"""SOLID > CREATE > Code: the dialog of the Code step (code_step.py). Fission 180's own: Fusion has nothing like it.

The program on top (code_editor.py; "Larger Window" gives it a window of its own), under it a row for each value the
program asks for with param(), then Operation and the bodies it acts on, as in Pipe. While someone types, the program
runs in a process of its own (code_run.Job) and nothing waits for it: the part in the view follows a moment later, and
a mistake is said with its line. OK runs what is there now, with a progress window that Esc or Cancel stops."""

import html
import os

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies_row_ui, code_design, code_examples, code_programs, code_run, code_step, code_words, commands, components
from . import design_units, find_words, log, mirror, preview, primitive_bodies, primitives, ui_icon_path, warn
from .code_editor import Editor
from .compat import QtCore, QtWidgets
from .primitives_ui import OPERATION_LABELS, SelectionField, _plain, combo, safe, start
from .taskui import DistanceField, Panel
from .i18n import english, shown, tfmt, tjoin, tr, trn

TYPED_MS = 450  # the program runs when nothing was typed for this long
LOOK_MS = 25  # how often a run is looked at
SLOW_S = 0.6  # a run longer than this says that it runs
UNITS = {"length": "mm", "angle": "deg", "number": ""}
FIRST = tr("Start from an example...")
DROPPED = tr("The program you cancelled last")
HINT = tr("Ctrl+Space: the words that fit at this place")  # below the program, where there is nothing else to say
_LAST = {"dropped": ""}


def first_text(doc):
    """What a new step starts with. In an inch design the sizes are in inches."""
    if not design_units.design_is_inch(doc):
        return code_examples.BLANK
    return '''# A part as a short program. Change a number and look.
units("in")
width = param("width", 2.5, "in")
depth = param("depth", 1.5, "in")
height = param("height", 0.5, "in")

part = box(width, depth, height)
part = part.fillet(0.25, "upright")
part -= cylinder(0.375, height)

make(part)
'''


class CodePanel(Panel):
    title = tr("Code")
    icon = "code"
    DESIGN_UNIT_TEXTS = False  # (what a program says is in the program's own unit)
    last = None

    def __init__(self, doc, feature=None):
        super().__init__(doc, "Code" if feature is None else tr("Edit Code"))
        CodePanel.last = self
        self.escape = preview.EscapeCancels(self)
        self.undo_guard = preview.UndoCancels(self)
        self.enter = preview.EnterFinishes(self)
        self.target, self.editing = feature, feature is not None
        self.body = commands.find_body() if feature is None else code_step.owner_body(feature)
        self.values, self.formulas = {}, {}
        self.options = dict(code_step.DEFAULTS)
        text = first_text(doc)
        if feature is not None:
            code_design.follow_names(feature)
            now = code_step.read(feature)
            text, self.values, self.formulas = now["code"], now["values"], now["formulas"]
            self.options["operation"] = now["operation"]
        self.start_text = text
        self.result = None  # the last run that gave a part
        self.ran = None  # (text, values) the result is of
        self.wrong = None  # the last run, when it gave none
        self.error = ""  # why the part could not be made a step
        self.formula_errors = {}
        self.job = None
        self.rows = {}  # name -> (param, field or box)
        self.row_key = None
        self.dirty = False
        self._quiet = False
        self.window = self.words = self.missing = self.observer = None
        self._build_form(text)
        if feature is not None:
            try:
                self.bodies_row.read(primitive_bodies.stored(feature, code_step.META), feature)
            except Exception as exc:
                warn("Code bodies: %s" % exc)
            self._show_params(code_step.params_of(feature))
        self._typed_timer = QtCore.QTimer(self.form)
        self._typed_timer.setSingleShot(True)
        self._typed_timer.timeout.connect(self._run)
        self._look_timer = QtCore.QTimer(self.form)
        self._look_timer.setInterval(LOOK_MS)
        self._look_timer.timeout.connect(self._look)
        self._watch()
        self._run()

    # -- the form -----------------------------------------------------------------------
    def _build_form(self, text):
        form = self.layout
        self.examples = QtWidgets.QComboBox()
        self.examples.setObjectName("Fission180Code_examples")
        self._fill_examples()
        self.examples.setToolTip(tr("Puts another program in the box. Ctrl+Z in the box brings yours back."))
        self.examples.activated.connect(self._example)
        self.files = QtWidgets.QToolButton()
        self.files.setObjectName("Fission180Code_files")
        self.files.setText(tr("Programs"))
        self.files.setToolTip(tr("Save this program under a name, delete one of yours; import and export as a text file; read an "
                              "OpenSCAD file"))
        self.files.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        menu = QtWidgets.QMenu(self.files)
        for title, how in ((tr("Save as..."), self._save_as), (tr("Delete One of Yours..."), self._delete_own), (None, None),
                           (tr("Import (also OpenSCAD)..."), self._import), (tr("Export as a Text File..."), self._export)):
            if title is None:
                menu.addSeparator()
            else:
                menu.addAction(title).triggered.connect(how)
        self.files.setMenu(menu)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.examples, 1)
        row.addWidget(self.files)
        form.addRow(row)
        self.editor = Editor(text)
        if Gui.getMainWindow().height() < 820:  # (a laptop: the values below it come into sight)
            self.editor.setMinimumHeight(self.editor.fontMetrics().lineSpacing() * 8 + 12)
        self.editor.textChanged.connect(self._typed)
        self.editor.left.connect(self._leave_editor)
        self.editor.names = {kind: lambda k=kind: self._view().names(k) for kind in code_design.KINDS}
        self.about = QtWidgets.QLabel(HINT)
        self.about.setObjectName("Fission180Code_about")
        self.about.setWordWrap(True)
        self.about.setTextFormat(QtCore.Qt.RichText)  # (the table's own words and the program's names, escaped)
        self.about.setAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop)
        self.about.setFixedHeight(self.about.fontMetrics().lineSpacing() * 4 + 2)  # (it stays: nothing below it jumps)
        self.editor.told.connect(self._about)
        self.box = QtWidgets.QWidget()
        inside = QtWidgets.QVBoxLayout(self.box)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.addWidget(self.editor, 1)
        inside.addWidget(self.about)
        self.place = QtWidgets.QVBoxLayout()
        self.place.setContentsMargins(0, 0, 0, 0)
        self.place.addWidget(self.box)
        form.addRow(self.place)
        buttons = QtWidgets.QHBoxLayout()
        self.larger = QtWidgets.QPushButton(tr("Larger Window"))
        self.larger.setObjectName("Fission180Code_larger")
        self.larger.setToolTip(tr("The program in a window of its own, beside the model"))
        self.larger.clicked.connect(self._larger)
        self.help = QtWidgets.QPushButton(tr("Words"))
        self.help.setObjectName("Fission180Code_words")
        self.help.setToolTip(tr("Every word the language has, with what it takes"))
        self.help.clicked.connect(self._help)
        for button in (self.larger, self.help):
            button.setAutoDefault(False)
            buttons.addWidget(button)
        form.addRow(buttons)
        self.printed = QtWidgets.QLabel("")
        self.printed.setObjectName("Fission180Code_printed")
        self.printed.setWordWrap(True)
        self.printed.setTextFormat(QtCore.Qt.PlainText)
        form.addRow(self.printed)
        self.params = QtWidgets.QWidget()
        self.params_form = QtWidgets.QFormLayout(self.params)
        self.params_form.setContentsMargins(0, 0, 0, 0)
        form.addRow(self.params)
        self.back = QtWidgets.QPushButton(tr("Values from the Code"))
        self.back.setObjectName("Fission180Code_back")
        self.back.setAutoDefault(False)
        self.back.setToolTip(tr("Every value as the program says it"))
        self.back.clicked.connect(self._values_back)
        form.addRow(self.back)
        self.operation = combo(OPERATION_LABELS, self.options["operation"], "Fission180Operation")
        form.addRow(tr("Operation"), self.operation)
        self.operation.activated.connect(self._operation_picked)
        self.bodies_active = False
        self.bodies_field = SelectionField(self, "bodies", tr("No bodies"))
        self.bodies_row = bodies_row_ui.BodiesRow(self, form, self.bodies_field, "part")
        self._show_bodies_row()
        self.info = QtWidgets.QLabel("")
        self.info.setObjectName("Fission180Code_info")
        self.info.setWordWrap(True)
        self.info.setTextFormat(QtCore.Qt.PlainText)  # (it may say what a body is called)
        self.info.setStyleSheet("color: #8cc4ff;")
        form.addRow(self.info)
        self.message.setTextFormat(QtCore.Qt.PlainText)  # (it may say what a stranger's program says)
        self.finish_layout()
        # What is wrong is said right under the program: at the dialog's end nobody saw it on a low
        # window. Room for one line from the start, so nothing jumps while typing.
        form.takeRow(self.message)
        form.insertRow(2, self.message)
        self.message.setMinimumHeight(self.message.fontMetrics().lineSpacing())
        self._show_overridden()

    def _fill_examples(self):
        """The person's own programs first, then the examples; each row knows which it is."""
        self.examples.clear()
        self.examples.addItem(FIRST)
        for name in code_programs.names():
            self.examples.addItem(name, "own")
            self.examples.setItemData(self.examples.count() - 1, shown(tr("Your own program")), QtCore.Qt.ToolTipRole)
        if self.examples.count() > 1:
            self.examples.insertSeparator(self.examples.count())
        for title, what, _text in code_examples.EXAMPLES:
            self.examples.addItem(title, "example")
            self.examples.setItemData(self.examples.count() - 1, shown(what), QtCore.Qt.ToolTipRole)
        if _LAST["dropped"]:
            self.examples.addItem(DROPPED, "dropped")

    @safe
    def _example(self, index):
        title, kind = self.examples.itemText(index), self.examples.itemData(index)
        self.examples.setCurrentIndex(0)
        if not kind:
            return
        if kind == "own":
            try:
                text = code_programs.load(title)
            except code_programs.ProgramError as exc:
                self._say(str(exc))
                self._fill_examples()
                return
        else:
            text = _LAST["dropped"] if kind == "dropped" else code_examples.text_of(title)
        self._start_with(text)

    def _start_with(self, text):
        """Another program in the box, with its own values."""
        self.values, self.formulas, self.formula_errors = {}, {}, {}
        self.row_key = None
        self.editor.replace_all(text)
        self._run()

    # -- the person's own programs --
    def _say(self, text):
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Information, tr("Code"), text, parent=Gui.getMainWindow())
        box.setTextFormat(QtCore.Qt.PlainText)  # (it may say what stands in a stranger's file)
        box.exec()

    def _tried(self, how, *args):
        """Does it, or says why not. None when it could not be done."""
        try:
            return how(*args)
        except code_programs.ProgramError as exc:
            self._say(str(exc))
            return None

    @safe
    def _save_as(self, *_):
        name, good = QtWidgets.QInputDialog.getText(Gui.getMainWindow(), tr("Save Program"), tr("Name:"))
        if not good or self._closed:
            return
        name = self._tried(code_programs.checked, name)
        if name is None or name in code_programs.names() and not self._sure(
                tr("There is a program of yours called {name} already. Replace it?", name=name)):
            return
        self.save_as(name)

    @staticmethod
    def _sure(question):
        yes, no = QtWidgets.QMessageBox.Yes, QtWidgets.QMessageBox.No
        return QtWidgets.QMessageBox.question(Gui.getMainWindow(), tr("Code"), question, yes | no, no) == yes

    def save_as(self, name):
        if self._tried(code_programs.save, name, self.editor.toPlainText()) is not None:
            self._fill_examples()
            self.info.setText(tr("Saved as {name}. It is in the list \"Start from an example...\" now.", name=name))

    @safe
    def _delete_own(self, *_):
        own = code_programs.names()
        if not own:
            self._say(tr("There is no program of yours yet. Save as... keeps the one in the box under a name."))
            return
        name, good = QtWidgets.QInputDialog.getItem(Gui.getMainWindow(), tr("Delete Program"), tr("Delete for good:"), own, 0, False)
        if good and not self._closed:
            self._tried(code_programs.remove, name)
            self._fill_examples()

    @safe
    def _import(self, *_):
        path, _kind = QtWidgets.QFileDialog.getOpenFileName(
            Gui.getMainWindow(), tr("Import a Program"), "",
            tr("Programs (*{suffix} *.scad *.txt);;OpenSCAD (*.scad);;All files (*)", suffix=code_programs.SUFFIX))
        if path and not self._closed:
            self.import_file(path)

    def import_file(self, path):
        found = self._tried(code_programs.read, path)
        if found is None:
            return
        text, translation = found
        self._start_with(text)
        rows = code_programs.told(translation) if translation is not None else []
        if self.missing is not None:
            self.missing.close()
            self.missing = None
        if rows:
            self.missing = _Missing(translation)
            self.missing.show()

    @safe
    def _export(self, *_):
        path, _kind = QtWidgets.QFileDialog.getSaveFileName(
            Gui.getMainWindow(), tr("Export the Program"), "program" + code_programs.SUFFIX,
            tr("Programs (*{suffix});;Text (*.txt)", suffix=code_programs.SUFFIX))
        if path and not self._closed:
            self.export_file(path)

    def export_file(self, path):
        if not os.path.splitext(path)[1]:
            path += code_programs.SUFFIX
        self._tried(code_programs.write, path, self.editor.toPlainText())

    @safe
    def _about(self, said):
        self.about.setText(said or HINT)
        self.about.setToolTip(said)  # (whole there when it does not fit)

    @safe
    def _leave_editor(self):
        """Esc in the box: the dialog has the keyboard, so the next Esc cancels it. One Esc too many does not
        throw a program away."""
        self.operation.setFocus()

    @safe
    def _larger(self, *_):
        if self.window is not None:
            self.window.close()
            return
        self.window = _Window(self)
        self.window.layout().addWidget(self.box)
        self.larger.setText(tr("Back into the Panel"))
        _beside(self.window, self.form, "right")
        self.window.show()
        self.editor.setFocus()

    def window_closed(self):
        window, self.window = self.window, None
        if window is None:
            return
        if not self._closed:
            self.place.addWidget(self.box)
            self.box.show()
            self.larger.setText(tr("Larger Window"))
        window.deleteLater()

    @safe
    def _help(self, *_):
        if self.words is None:
            self.words = _Words(self)
            _beside(self.words, self.form, "left")
        self.words.show()
        self.words.raise_()

    # -- the program runs ----------------------------------------------------------------
    @safe
    def _typed(self):
        if self._closed:
            return
        self.editor.set_wrong(0)
        self._typed_timer.start(TYPED_MS)

    def _wanted(self):
        return self.editor.toPlainText(), dict(self.values)

    @safe
    def _run(self):
        """Starts a run of what is there now; one that still runs is stopped first (its end starts the new one)."""
        if self._closed:
            return
        self._typed_timer.stop()
        if self.job is not None:
            if (self.job.text, self.job.values) != self._wanted():
                self.job.cancel()
            return
        if self.ran == self._wanted():
            self._good()
            return
        self.job = code_run.Job(*self._wanted(), design=self._view())
        self._look_timer.start()
        self._look()

    def _view(self):
        """What the program may look at: the design as it is before this step."""
        from .code_design import View

        home = code_step.owner_body(self.target) if self.target is not None else self.body
        component = components.container_of(home) if home is not None else components.active_component(self.doc)
        records = code_design.records_of(self.target) if self.target is not None else ()
        return View(self.doc, self._where(), self.target, component, records)

    @safe
    def _look(self):
        if self._closed or self.job is None:
            self._look_timer.stop()
            return
        result = self.job.poll()
        if result is None:
            if self.job.asked is None and self.job.age() > SLOW_S:
                line = self.job.line()
                self.info.setText(tr("Working (line {line})...", line=line) if line else tr("Working..."))
            return
        pushed = self.job.displaced and result.shape is None
        if pushed and code_run.busy():
            return  # (another run, an AI's or a rebuild's, has the program: this one begins again after it)
        self._look_timer.stop()
        job, self.job = self.job, None
        if (job.text, job.values) != self._wanted() or pushed:
            if not self._typed_timer.isActive():
                self._run()
            return
        self._ended(result, (job.text, job.values))

    def _ended(self, result, what):
        """A run of what is there now ended."""
        self.printed.setText(tjoin(
            "\n", [tr("line {line}: {message}", line=line, message=said) for line, said in result.printed[-12:]]))
        self.printed.setVisible(bool(result.printed))
        if result.shape is None:
            self.wrong = result
            self.editor.set_wrong(result.error["line"])
            if result.params or not self.rows:
                self._show_params(result.params)
            self.show_status()
            return
        self.result, self.ran, self.wrong = result, what, None
        self.editor.set_wrong(0)
        self._show_params(result.params)
        self._good()

    def _good(self):
        self.wrong = None
        self.dirty = True
        self.schedule()

    # -- the values -----------------------------------------------------------------------
    def _show_params(self, params):
        """A row for each value the program asks for; the rows stay while only a number in the program changes."""
        key = [(p["name"], p["kind"], p["unit"], str(p.get("choices")), p.get("note")) for p in params]
        if key != self.row_key:
            self._make_rows(params)
            self.row_key = key
        self._quiet = True
        try:
            for p in params:
                _old, field = self.rows[p["name"]]
                self.rows[p["name"]] = (p, field)
                self._put_value(field, p, self.values.get(p["name"], p["start"]))
        finally:
            self._quiet = False
        self._show_overridden()

    def _make_rows(self, params):
        had = QtWidgets.QApplication.focusWidget()
        while self.params_form.rowCount():
            self.params_form.removeRow(0)
        self.rows = {}
        for number, p in enumerate(params):
            name, kind = p["name"], p["kind"]
            if p.get("choices"):
                field = widget = QtWidgets.QComboBox()
                for choice in p["choices"]:
                    widget.addItem(_choice_text(choice, p, self.doc), choice)
                widget.activated.connect(lambda _i, n=name, w=widget: self._value_typed(n, w.currentData()))
            elif kind == "truth":
                field = widget = QtWidgets.QCheckBox()
                widget.toggled.connect(lambda on, n=name: self._value_typed(n, bool(on)))
            elif kind == "text":
                field = widget = QtWidgets.QLineEdit()
                widget.textEdited.connect(lambda said, n=name: self._value_typed(n, str(said)))
            else:
                field = DistanceField(p["start"], unit=UNITS[kind], on_change=lambda *a, n=name: self._number(n))
                widget = field.widget
                field.input = preview.FormulaInput(self, name, field)
            widget.setObjectName("Fission180Code_value_%d" % number)
            if p.get("note"):
                widget.setToolTip("<p>%s</p>" % html.escape(p["note"]))  # (a stranger's text: never read as HTML)
            label = QtWidgets.QLabel(name)
            label.setTextFormat(QtCore.Qt.PlainText)
            self.params_form.addRow(label, widget)
            self.rows[name] = (p, field)
        self.params.setVisible(bool(params))
        for name in [n for n in self.formulas if n not in self.rows]:
            self.formulas.pop(name)
        if had is self.editor:
            self.editor.setFocus()

    @staticmethod
    def _put_value(field, p, value):
        if isinstance(field, QtWidgets.QComboBox):
            for i in range(field.count()):
                if field.itemData(i) == value:
                    field.setCurrentIndex(i)
        elif isinstance(field, QtWidgets.QCheckBox):
            field.setChecked(bool(value))
        elif isinstance(field, QtWidgets.QLineEdit):
            if field.text() != value:
                field.setText(value)
        elif abs(field.value() - value) > 1e-9 and not field.being_typed():
            field.set_value(value)

    @safe
    def _number(self, name):
        if not self._quiet and name in self.rows:
            self._value_typed(name, float(self.rows[name][1].value()))

    @safe
    def _value_typed(self, name, value):
        if self._quiet or self._closed or name not in self.rows:
            return
        self.formula_errors.pop(name, None)
        start = self.rows[name][0]["start"]
        if name not in self.formulas and code_step.same(value, start):
            self.values.pop(name, None)  # (as the program says it: it follows the program)
        else:
            self.values[name] = value
        self._show_overridden()
        self._run()

    @safe
    def _values_back(self, *_):
        self.values, self.formulas, self.formula_errors = {}, {}, {}
        self._show_params([p for p, _field in self.rows.values()])
        self._run()

    def _show_overridden(self):
        """The button that puts the program's own values back, while one is another."""
        others = [n for n in self.values if n in self.rows]
        self.back.setVisible(bool(others))
        self.back.setToolTip(tr("Every value as the program says it. Not so now: {names}", names=", ".join(others)))

    # (preview.FormulaInput calls these)
    def formula_typed(self, key, text, value):
        self.formula_errors.pop(key, None)
        self.formulas[key], self.values[key] = text, float(value)
        self._show_overridden()
        self._run()
        self._again()

    def formula_cleared(self, key):
        self.formula_errors.pop(key, None)
        if self.formulas.pop(key, None) is not None:
            self._number(key)
            self._again()

    def formula_failed(self, key, text):
        self.formula_errors[key] = text
        self.show_status()

    def _again(self):
        """The step is written again (a formula came or went, the value may be the same)."""
        self.dirty = True
        self.schedule()

    # -- operation and bodies ----------------------------------------------------------------
    @safe
    def _operation_picked(self, *_):
        self.options["operation"] = self.operation.currentData()
        self._show_bodies_row()
        self._again()

    def _show_bodies_row(self):
        self.bodies_row.show(self.options.get("operation"), self.bodies_active, self.result is not None)

    def activate(self, name):
        self.bodies_active = name == "bodies" and not self.bodies_active
        self.bodies_field.set_active(self.bodies_active)
        self._show_bodies_row()

    def clear_field(self, _name):
        self.bodies_row.clear_all(self.options.get("operation"))
        self.bodies_active = False
        self.activate("bodies")
        self._again()

    def _watch(self):
        panel = self

        class Observer:
            def addSelection(self, doc, obj, sub, pnt):
                QtCore.QTimer.singleShot(30, panel._selection_changed)

        self.observer = Observer()
        Gui.Selection.addObserver(self.observer)

    @safe
    def _selection_changed(self):
        if self._closed:
            return
        picked = Gui.Selection.getSelection()
        if not picked:
            return
        Gui.Selection.clearSelection()
        if self.bodies_active:
            said = self.bodies_row.picked(picked[-1], self.options.get("operation"))
            self.message.setText("⚠ " + said if said else "")
            if not said:
                self._again()

    # -- the step -------------------------------------------------------------------------------
    def _where(self):
        home = code_step.owner_body(self.target) if self.target is not None else self.body
        if home is None:
            return code_step.where_new(self.doc)
        place = home.getGlobalPlacement()
        return place.multiply(self.target.Place) if self.target is not None else place

    def _tool(self):
        return code_step.in_design(self.result.shape, self._where())

    def _recompute(self):
        if self._closed:
            return
        try:
            if self.doc.Recomputing:
                self._timer.start()
                return
            if self.dirty and self.result is not None:
                self.dirty = False
                self._apply()
            preview.recompute(self.doc)
        except Exception as exc:
            self.error = tr("This part cannot be made: {error}", error=str(exc))
        self.show_status()

    def _apply(self):
        operation = self.options["operation"]
        self.hidden_note = ""
        try:
            if operation in primitive_bodies.OPERATIONS:
                self.bodies_row.update(self._tool, self.target)
            built, refusal, self.hidden_note = bodies_row_ui.hidden_work_body(
                self, self.body, operation, self._tool)
            if refusal:
                raise code_step.CodeStepError(refusal)
            options = dict(self.options, operation=built)
            found = self.bodies_row.for_build(operation)
            if built == operation and found is not None:
                options[primitive_bodies.KEY] = found
            formulas = {n: f for n, f in self.formulas.items() if n in self.rows}
            self.target = code_step.build(
                self.doc, self.ran[0], self.ran[1], formulas, options, self.target, self.result)
            self.error = ""
        except (primitives.PrimitiveError, ValueError) as exc:
            self.error = str(exc)
        self.bodies_row.built(self.target)
        self.bodies_row.show_cut(operation, bool(self.error))
        self._show_bodies_row()

    def feature(self):
        return self.target

    def show_status(self):
        if self._closed:
            return
        said = self._problem()
        self.message.setText("⚠ " + said if said else "")
        lines = [self.hidden_note] if getattr(self, "hidden_note", "") else []
        if self.wrong is not None and self.target is not None:
            lines.append(tr("The view shows the last program that worked."))
        elif not said and self.result is not None:
            box = self.result.shape.optimalBoundingBox(False, False)
            lines.append("%s x %s x %s" % tuple(
                design_units.length_text(v, self.doc) for v in (box.XLength, box.YLength, box.ZLength)))
        self.info.setText(tjoin("\n", lines))

    def _problem(self):
        if self.formula_errors:
            name, error = next(iter(self.formula_errors.items()))
            return tfmt("{name}: {error}", name=name, error=error)
        if self.wrong is not None:
            return self.wrong.message
        if self.error:
            return self.error
        if self.target is None:
            return ""
        return _plain(preview.failure(self.target)) or code_step.problem(self.target)

    # -- the end ----------------------------------------------------------------------------------
    def accept(self):
        try:
            return self._accept()
        except Exception as exc:
            warn("Code OK: %s" % exc)
            self.message.setText("⚠ " + str(exc))
            return False

    def _accept(self):
        self._timer.stop()
        self._typed_timer.stop()
        if self.formula_errors:
            self.show_status()
            return False
        wanted = self._wanted()
        if self.ran != wanted:
            if self.job is not None:
                self._look_timer.stop()
                self.job.cancel(wait=True)
                self.job = None
            self._ended(code_run.run(*wanted, design=self._view()), wanted)
            self._timer.stop()
        if self.wrong is not None:
            self.show_status()
            if self.wrong.error["line"]:
                self.editor.show_line(self.wrong.error["line"])
            return False
        if self.dirty or self.target is None:
            self.dirty = False
            self._apply()
        preview.recompute(self.doc)
        if self._problem() or self.target is None:
            self.show_status()
            return False
        step, self.start_text = self.target, self.editor.toPlainText()
        self.cleanup()
        preview.end_transaction(self.doc)
        self._close()
        body = code_step.owner_body(step)
        if body is not None and body is not commands.active_body():
            try:
                from . import components

                components.activate_result(body, step)
            except Exception as exc:
                warn("could not activate %s: %s" % (body.Label, exc))
        log("Code done")
        return True

    def reject(self):
        try:
            self._timer.stop()
            self.cleanup()
            preview.end_transaction(self.doc, abort=True)
            preview.recompute_changed(self.doc)
        except Exception as exc:
            warn("Code Cancel: %s" % exc)
        try:
            self._close()
        except Exception as exc:
            warn("Code Cancel: %s" % exc)
        return True

    def cleanup(self):
        text = self.editor.toPlainText()
        if text != self.start_text and text.strip():
            _LAST["dropped"] = text  # (Start from: a program lost by Cancel can be had back)
        self._typed_timer.stop()
        self._look_timer.stop()
        if self.job is not None:
            self.job.cancel()
            self.job = None
        if self.observer is not None:
            Gui.Selection.removeObserver(self.observer)
            self.observer = None
        for guard in (self.escape, self.undo_guard, self.enter):
            guard.remove()
        try:
            self.bodies_row.cleanup()
        except Exception as exc:
            warn("Code bodies: %s" % exc)
        super().cleanup()
        for window in (self.window, self.words, self.missing):
            if window is not None:
                window.close()


def _choice_text(choice, p, doc):
    if p["kind"] == "length":
        return design_units.length_text(choice, doc)
    return "%g" % choice if isinstance(choice, float) else str(choice)


def _beside(window, form, side):
    """A new window at the left edge of the main window, or beside the dialog: the list of words does not cover the
    program it puts words into."""
    main = Gui.getMainWindow()
    corner = main.mapToGlobal(QtCore.QPoint(0, 0))
    x = 12
    if side == "right":
        left = form.mapToGlobal(QtCore.QPoint(0, 0)).x() - corner.x()
        x = max(x, mirror.across(main.width(), left, form.width()) - window.width() - 24)
    x = mirror.across(main.width(), x, window.width())
    window.move(corner.x() + x, corner.y() + max(0, min(150, main.height() - window.height())))


class _Window(QtWidgets.QDialog):
    """The program in a window of its own; closing it puts the box back into the panel."""

    def __init__(self, panel):
        super().__init__(Gui.getMainWindow())
        self.panel = panel
        self.setObjectName("Fission180CodeWindow")
        self.setWindowTitle(tr("Code"))
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.Tool)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        self.resize(760, 640)

    def reject(self):  # (Esc)
        self.close()

    def closeEvent(self, event):
        super().closeEvent(event)
        try:
            self.panel.window_closed()
        except Exception as exc:
            warn("Code window: %s" % exc)


class _Missing(QtWidgets.QDialog):
    """What of an OpenSCAD file is not in the program, or is another way there."""

    def __init__(self, translation):
        super().__init__(Gui.getMainWindow())
        self.setObjectName("Fission180CodeMissing")
        self.setWindowTitle(tr("The OpenSCAD file"))
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.Tool)
        layout = QtWidgets.QVBoxLayout(self)
        count = len(translation.missing)
        top = QtWidgets.QLabel(
            trn("{n} thing of the file could not be read. The part is made without it; the lines are those of the file. In "
                "the program each has a comment: not read.",
                "{n} things of the file could not be read. The part is made without them; the lines are those of the file. In "
                "the program each has a comment: not read.", count)
            if count else tr("Everything in the file was read. This is a little different here:"))
        top.setWordWrap(True)
        layout.addWidget(top)
        self.rows = QtWidgets.QPlainTextEdit(tjoin("\n", code_programs.told(translation)))
        self.rows.setReadOnly(True)
        layout.addWidget(self.rows)
        self.resize(560, 300)


class _Words(QtWidgets.QDialog):
    """Every word of the language, from the table the interpreter itself uses. A double click puts one in."""

    def __init__(self, panel):
        super().__init__(Gui.getMainWindow())
        self.panel = panel
        self.setObjectName("Fission180CodeWords")
        self.setWindowTitle(tr("The words of the Code step"))
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.Tool)
        layout = QtWidgets.QVBoxLayout(self)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText(tr("Look for a word (round, hole, wall...)"))
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setWordWrap(True)
        self.tree.setIndentation(14)
        layout.addWidget(self.tree, 3)
        self.said = QtWidgets.QLabel("")
        self.said.setWordWrap(True)
        self.said.setTextFormat(QtCore.Qt.PlainText)
        self.said.setMinimumHeight(self.fontMetrics().lineSpacing() * 7)
        self.said.setAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop)
        layout.addWidget(self.said)
        self._fill()
        self.tree.currentItemChanged.connect(self._told)
        self.tree.itemDoubleClicked.connect(self._insert)
        self.resize(520, 640)

    def _fill(self):
        for title, words in [(tr("How it works"), None)] + code_words.groups() + [(tr("Which edges, which faces"), None)]:
            top = QtWidgets.QTreeWidgetItem([title])
            self.tree.addTopLevelItem(top)
            if words is not None:
                rows = [(w.signature(), w.help, w.call()) for w in words]
            elif title.startswith("How"):
                rows = [(rule, "", "") for rule in code_words.RULES]
            else:
                rows = [(tfmt("{words}: {meaning}", words=words_, meaning=meaning), code_words.EDGE_RULE, "")
                        for words_, meaning in code_words.EDGE_WORDS]
            for said, told, put in rows:
                item = QtWidgets.QTreeWidgetItem([said])
                item.setToolTip(0, told or said)
                # (as it is read, and what to look in: the English too, the language's own words are English)
                item.setData(0, QtCore.Qt.UserRole, (
                    shown(said), shown(told), put, "\n".join(one(t) for t in (said, told) for one in (shown, english))))
                top.addChild(item)
        self.tree.topLevelItem(1).setExpanded(True)
        self.tree.topLevelItem(2).setExpanded(True)

    def _filter(self, text):
        try:
            wanted = find_words.words(text)
            for i in range(self.tree.topLevelItemCount()):
                top = self.tree.topLevelItem(i)
                seen = 0
                for j in range(top.childCount()):
                    item = top.child(j)
                    fits = find_words.fits(wanted, *item.data(0, QtCore.Qt.UserRole)[2:])
                    item.setHidden(not fits)
                    seen += fits
                top.setHidden(not seen)
                if wanted:
                    top.setExpanded(True)
        except Exception as exc:
            warn("Code words: %s" % exc)

    def _told(self, item, _before=None):
        try:
            row = item.data(0, QtCore.Qt.UserRole) if item is not None else None
            self.said.setText("%s\n%s" % (row[0], row[1]) if row else "")
        except Exception as exc:
            warn("Code words: %s" % exc)

    def _insert(self, item, _column=0):
        try:
            row = item.data(0, QtCore.Qt.UserRole)
            if row and row[2] and not self.panel._closed:
                self.panel.editor.insert_word(row[2])
        except Exception as exc:
            warn("Code words: %s" % exc)


def edit(step):
    """Open the dialog on a step (timeline double-click)."""
    try:
        if Gui.Control.activeDialog() and not commands.finish_open_dialog():
            return
        if not code_step.is_code(step):
            Gui.ActiveDocument.setEdit(step.Name)
            return
        Gui.Control.showDialog(CodePanel(step.Document, feature=step))
    except Exception as exc:
        warn("could not edit %s: %s" % (step.Label, exc))


class CodeCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Code"),
            "ToolTip": tr("Code: write a part as a short program; its numbers can be changed later and other steps go on "
            "from it (Fission 180's own)"),
            "Pixmap": ui_icon_path("code"),
        }

    def IsActive(self):
        return True

    def Activated(self):
        try:
            start(CodePanel)
        except Exception as exc:
            warn("Code failed to start: %s" % exc)


COMMANDS = {"Fission180_Code": CodeCommand}
EDITORS = {"Fission180::" + code_step.KIND: edit}
