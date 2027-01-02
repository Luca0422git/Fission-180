# SPDX-License-Identifier: LGPL-2.1-or-later
"""The settings of the studies that follow a model step by step, in the window: the steps and the load
curve in Study Settings, a load's own curve in its dialog, and what a body's material does (Advanced
Properties in Study Materials). The rules are in simulation_steps_core.py."""

from PySide import QtCore, QtWidgets

from . import simulation_core as core
from . import simulation_nonlinear_core as nl
from . import simulation_steps_core as steps_core
from . import layout_items, warn
from .simulation_dialogs import ERROR_STYLE, NOTE_STYLE, _note, _spin
from .i18n import tfmt, tr

CHART_HEIGHT = 158
CHART_MARGINS = (58, 24, 40, 40)  # (room for "% of the load" above the topmost number)


def _combo(name, rows, chosen, tip=""):
    box = QtWidgets.QComboBox()
    box.setObjectName(name)
    # (as wide as its longest entry it ran out of the panel)
    box.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(14)
    for key, title in rows:
        box.addItem(title, key)
    box.setCurrentIndex(max(box.findData(chosen), 0))
    if tip:
        box.setToolTip(tip)
    return box


class TableEditor(QtWidgets.QWidget):
    """A small table of numbers: type in its cells, Add Row, Remove Row. columns as
    simulation_steps_core.CURVE_COLUMNS; a cell nobody typed in gives back its number exactly."""

    changed = QtCore.Signal()

    def __init__(self, name, columns, rows=(), next_row=steps_core.next_row, tip="", parent=None):
        super().__init__(parent)
        self.columns, self._next, self._filling = columns, next_row, False
        box = QtWidgets.QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        self.table = QtWidgets.QTableWidget(0, len(columns))
        self.table.setObjectName(name)
        self.table.setHorizontalHeaderLabels([c[0] for c in columns])
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        if tip:
            self.table.setToolTip(tip)
        self.table.itemChanged.connect(self._typed)
        box.addWidget(self.table)
        line = QtWidgets.QHBoxLayout()
        self.add = QtWidgets.QPushButton(tr("Add Row"))
        self.add.setObjectName(name + "Add")
        self.add.clicked.connect(self.add_row)
        self.drop = QtWidgets.QPushButton(tr("Remove Row"))
        self.drop.setObjectName(name + "Remove")
        self.drop.setToolTip(tr("Remove the row of the chosen cell (the last one when none is)"))
        self.drop.clicked.connect(self.remove_row)
        line.addWidget(self.add)
        line.addWidget(self.drop)
        layout_items.add_layout(box, line)
        self.fill(rows)

    def _put(self, at, values):
        self.table.insertRow(at)
        for c, (value, (_title, family, shown)) in enumerate(zip(values, self.columns)):
            typed = isinstance(value, str)  # (cells(): a text as it was typed)
            text = value if typed else steps_core.cell_text(value, family, shown)
            item = QtWidgets.QTableWidgetItem(text)
            if not typed:
                item.setData(QtCore.Qt.UserRole, [text, float(value)])
            self.table.setItem(at, c, item)

    def _fit(self):
        """As high as its rows, to six of them; more scroll."""
        count = min(max(self.table.rowCount(), 2), 6)
        high = self.table.verticalHeader().defaultSectionSize()
        self.table.setFixedHeight(self.table.horizontalHeader().sizeHint().height() + count * high + 6)
        self.drop.setEnabled(self.table.rowCount() > 0)

    def fill(self, rows):
        self._filling = True
        try:
            self.table.setRowCount(0)
            for k, row in enumerate(rows):
                self._put(k, row)
        finally:
            self._filling = False
        self._fit()

    def cells(self):
        """The cells: the texts typed, and the numbers of those nobody typed in."""
        texts = []
        for r in range(self.table.rowCount()):
            row = []
            for c in range(self.table.columnCount()):
                item = self.table.item(r, c)
                kept = item.data(QtCore.Qt.UserRole) if item is not None else None
                text = item.text() if item is not None else ""
                row.append(float(kept[1]) if kept and kept[0] == text else text)
            texts.append(row)
        return texts

    def read(self):
        """(rows of numbers in the engine's units, what is wrong or "")."""
        return steps_core.table_rows(self.cells(), self.columns)

    def _typed(self, _item):
        if not self._filling:
            self.changed.emit()

    def add_row(self):
        try:
            rows, _wrong = self.read()
            self._filling = True
            at = self.table.rowCount()
            self._put(at, self._next(rows))
            self._filling = False
            self._fit()
            self.table.setCurrentCell(at, 0)
            self.changed.emit()
        except Exception as exc:
            self._filling = False
            warn("table: %s" % exc)

    def remove_row(self):
        at = self.table.currentRow()
        self.table.removeRow(at if at >= 0 else self.table.rowCount() - 1)
        self._fit()
        self.changed.emit()


def _curve_chart(parent=None):
    """A small picture of a load curve."""
    from . import simulation_time_ui

    chart = simulation_time_ui.CurveChart(chart_data(nl.RAMP), parent)
    chart.setObjectName("Fission180SimLoadCurveChart")
    chart.MARGINS = CHART_MARGINS
    chart.setMinimumSize(200, CHART_HEIGHT)
    chart.setMaximumHeight(CHART_HEIGHT)
    return chart


def chart_data(points, end=1.0, axis=tr("Time"), unit=tr("% of the load")):
    """What the picture draws: the share of the load from the start to the end of the study."""
    from . import simulation_time_ui

    times = sorted({0.0, float(end)} | {float(t) for t, _m in points if 0 <= t <= end})
    return {
        "x": times,
        "x_text": lambda t: tr("At {time}", time=core.fmt(t)),
        "x_unit": (axis, 1.0),
        "unit": unit,
        "band": None,
        "series": [
            {
                "name": "",
                "colour": simulation_time_ui.colours()[0],
                "values": [100.0 * nl.share_at(points, t) for t in times],
            }
        ],
    }


class StepRows:
    """Study Settings > General: how many steps are kept and how the loads come on. changed(problem) is
    called when what is wrong with it changes."""

    def __init__(self, form, base, changed):
        self.base, self._changed = base, changed
        self.count = _spin(
            "Fission180SimSteps", nl.LEAST_RESULTS, nl.MOST_RESULTS, base["steps"], 0, "", 1.0,
            tr("At how many steps, evenly spread, the results are kept: more make the curves finer and the "
            "file larger. The solver takes smaller steps in between where it needs them"),
        )  # fmt: skip
        form.addRow(tr("Number of Steps"), self.count)
        self.curve = _combo(
            "Fission180SimLoadCurve",
            [(key, title) for key, title, _p in nl.CURVES],
            base["load_curve"],
            tr("How the loads come on. A load or a Prescribed Displacement can have a table of its own in "
            "its dialog"),
        )
        form.addRow(tr("Load Curve"), self.curve)
        self.chart = _curve_chart()
        form.addRow(self.chart)
        self.table = TableEditor(
            "Fission180SimLoadTable",
            steps_core.CURVE_COLUMNS,
            base["load_table"],
            tip=tr("Time: 0 is the start of the study, 1 its end. Share: 1 is the whole load, 0.5 half of "
            "it, -1 the whole load the other way"),
        )
        form.addRow(self.table)
        self.wrong = _note("", ERROR_STYLE, tall=True)
        self.wrong.setObjectName("Fission180SimLoadTableProblem")
        form.addRow(self.wrong)
        self.curve.currentIndexChanged.connect(self._follow)
        self.table.changed.connect(self._follow)
        self._follow()

    def problem(self):
        """What is wrong with the table, when it is the one used."""
        if self.curve.currentData() != "table":
            return ""
        rows, wrong = self.table.read()
        return wrong or nl.curve_problem(rows)

    def _follow(self, *_args):
        try:
            name = self.curve.currentData()
            wrong = self.problem()
            self.table.setVisible(name == "table")
            self.wrong.setText(wrong)
            self.wrong.setVisible(bool(wrong))
            if not wrong:
                self.chart.set_data(chart_data(nl.curve_points(name, self.table.read()[0])))
            self.chart.setVisible(not wrong)
            self._changed(wrong)
        except Exception as exc:
            warn("load curve: %s" % exc)

    def values(self):
        out = {"steps": int(self.count.value()), "load_curve": self.curve.currentData()}
        rows, wrong = self.table.read()
        if not (wrong or nl.curve_problem(rows)):
            out["load_table"] = rows
        return out


class CurveRows:
    """The row of a dialog for when its load or movement acts: as `look` says it does by itself, or
    along a table of its own. look: simulation_steps_core.curve_form or simulation_motion_ui_core
    .curve_form."""

    def __init__(self, form, points, look, changed):
        self.look = look
        self.choice = _combo(
            "Fission180SimItemCurve",
            ((steps_core.FOLLOWS, look["follows"]), (steps_core.OWN, tr("Own table"))),
            steps_core.OWN if points else steps_core.FOLLOWS,
            look["tip"],
        )
        form.addRow(look["title"], self.choice)
        self.chart = None
        if look.get("axis"):
            self.chart = _curve_chart()
            form.addRow(self.chart)
        self.table = TableEditor(
            "Fission180SimItemCurveTable",
            look["columns"],
            points or look["starting"],
            look["next_row"],
            look["table_tip"],
        )
        form.addRow(self.table)
        for signal in (self.choice.currentIndexChanged, self.table.changed):
            signal.connect(self._follow)
            signal.connect(lambda *_a: changed())
        self._follow()

    def set_look(self, look):
        """What it does by itself is another now (a movement by velocity in place of a distance)."""
        self.look = look
        self.choice.setItemText(0, look["follows"])
        if self.choice.currentData() != steps_core.OWN:
            self.table.fill(look["starting"])
        self._follow()

    def _follow(self, *_args):
        try:
            own = self.choice.currentData() == steps_core.OWN
            self.table.setVisible(own)
            if self.chart is None:
                return
            rows, wrong = self.read()
            self.chart.setVisible(own and not wrong)
            if own and not wrong:
                self.chart.set_data(
                    chart_data(rows, self.look["end"](rows), self.look["axis"], tr("% of the value"))
                )
        except Exception as exc:
            warn("curve: %s" % exc)

    def read(self):
        """(points or None for what it does by itself, what is wrong or "")."""
        if self.choice.currentData() != steps_core.OWN:
            return None, ""
        rows, wrong = self.table.read()
        return rows, wrong or self.look["problem"](rows)


def item_rows(panel, form):
    """The row for an item's dialog (simulation_panels.ItemPanel), None where it has no curve."""
    from . import simulation
    from . import simulation_motion, simulation_motion_core, simulation_motion_ui_core
    from . import simulation_nonlinear as steps

    kind = simulation.study_data(panel.study)["type"]
    if not nl.stepped(kind) or not steps_core.own_curve(panel.category, panel.kind):
        return None
    points = steps.item_curve(panel.item) if panel.item is not None else None
    if simulation_motion_core.moving(kind):
        end = simulation_motion.end_of(panel.study)
        look = simulation_motion_ui_core.curve_form(kind, end, "load")
    else:
        look = steps_core.curve_form(steps.study_curve(panel.study), panel.category == "constraint")
    return CurveRows(form, points, look, panel.schedule)


def keep_curve(item, points):
    """(in the dialog's undo step) an item's own curve, None: the study's."""
    from . import simulation_nonlinear as steps

    if [list(p) for p in steps.item_curve(item) or ()] != [list(p) for p in points or ()]:
        steps.set_item_curve(item, points)


def no_prints(prints, form):
    """These studies take solid material only: 3D-printed (simulation_print_ui.PrintRows) is grey with
    the reason, and its rows hidden; a body that is set so already can be unticked."""
    printed = any(prints.all.values())
    prints.on.setEnabled(printed)
    prints.on.setToolTip(tr("This study takes solid material only, not printed layers and infill"))
    if printed:
        return
    for field in (prints.infill, prints.walls.parentWidget(), prints.layers.parentWidget(), prints.along):
        field.hide()
        label = form.labelForField(field)
        if label is not None:
            label.hide()


class BehaviourRows:
    """Study Materials: Advanced Properties of the body chosen in the table. They hold every body's
    choice until OK. material(body): (name, props) as the dialog has them now."""

    def __init__(self, form, study, all_bodies, unit, material, changed):
        from . import simulation_nonlinear as steps

        self.all = {b.Name: steps.choice_of(study, b) for b in all_bodies}
        self.bodies = {b.Name: b for b in all_bodies}
        self.unit, self._material, self._changed = unit, material, changed
        self.name, self._filling = None, False
        self.model = _combo("Fission180SimBehaviour", nl.MODELS, "auto")
        for k, (key, _title) in enumerate(nl.MODELS):
            self.model.setItemData(k, steps_core.MODEL_TIPS[key], QtCore.Qt.ToolTipRole)
        form.addRow(tr("Advanced Properties"), self.model)
        self.fields = {}  # key -> (its row's label, the field)
        for model in nl.NUMBERS:
            for field in steps_core.number_fields(model, unit):
                if field[0] not in self.fields:
                    self.fields[field[0]] = self._number(form, field)
        self.table = TableEditor(
            "Fission180SimStressTable",
            steps_core.stress_columns(unit),
            (),
            steps_core.next_stress_row,
            tr("True stress: the force over the area as it is now. Plastic strain: what stays after the "
            "stress is gone (0.01 is 1 %). The first row is where yielding begins, at plastic strain 0"),
        )
        form.addRow(self.table)
        self.said = _note("", NOTE_STYLE, tall=True)
        self.said.setObjectName("Fission180SimBehaviourSaid")
        form.addRow(self.said)
        self.model.currentIndexChanged.connect(self._chosen)
        self.table.changed.connect(self._table_typed)

    def _number(self, form, field):
        key, title, _family, shown = field
        label = QtWidgets.QLabel(tfmt("{number} ({unit})", number=title, unit=shown))
        edit = QtWidgets.QLineEdit()
        edit.setObjectName("Fission180SimBehaviour_%s" % key)
        edit.setToolTip(steps_core.NUMBER_TIPS[key])
        edit.textEdited.connect(lambda _t, f=field: self._number_typed(f))
        form.addRow(label, edit)
        return label, edit

    def _named(self, body):
        """(the name a person knows its material by, its props)"""
        from . import simulation

        name, props = self._material(body)
        return simulation.material_label(name), props

    # -- what the rows hold
    def choice(self, name=None):
        return self.all.get(name or self.name) or {}

    def _wrong_text(self, name):
        """What was typed for a body and is no number."""
        typed = self.choice(name).get("typed") or {}  # {field: (as typed, what is wrong)}
        return next((wrong for _text, wrong in typed.values()), "")

    def problem(self, name):
        """What is wrong with a body's choice."""
        choice = self.choice(name)
        if not choice:
            return ""
        title, props = self._named(self.bodies[name])
        return self._wrong_text(name) or steps_core.said(title, props, choice, self.unit)[1]

    def clean(self, name):
        """A body's choice as the study keeps it ({}: from its material)."""
        return {k: v for k, v in self.choice(name).items() if k != "typed"}

    def keep(self, study, ticked):
        """(in the dialog's undo step) the study takes the choices of its bodies."""
        from . import simulation_nonlinear as steps

        for body in ticked:
            if self.clean(body.Name) != steps.choice_of(study, body):
                steps.set_choice(study, body, self.clean(body.Name))

    # -- typing
    def _chosen(self, *_args):
        if self._filling or self.name is None:
            return
        model = self.model.currentData()
        before = self.choice()
        choice = {"model": model} if model != "auto" else {}
        if model == "curve":
            _title, props = self._named(self.bodies[self.name])
            choice["table"] = before.get("table") or steps_core.starting_table(props)
        self.all[self.name] = choice
        self.show(self.bodies[self.name])
        self._changed()

    def _number_typed(self, field):
        if self._filling or self.name is None:
            return
        choice = dict(self.choice())
        value, wrong = steps_core.read_number(self.fields[field[0]][1].text(), field)
        numbers = dict(choice.get("numbers") or {})
        numbers.pop(field[0], None)
        if value is not None:
            numbers[field[0]] = value
        choice["numbers"] = numbers
        typed = dict(choice.get("typed") or {})
        typed.pop(field[0], None)
        if wrong:
            typed[field[0]] = (self.fields[field[0]][1].text(), wrong)
        choice["typed"] = typed
        self.all[self.name] = choice
        self._say()
        self._changed()

    def _table_typed(self):
        if self._filling or self.name is None:
            return
        rows, wrong = self.table.read()
        typed = {"table": (self.table.cells(), wrong)} if wrong else {}
        self.all[self.name] = {"model": "curve", "table": rows, "typed": typed}
        self._say()
        self._changed()

    # -- showing
    def show(self, body):
        """The choice of this body in the rows."""
        self.name = body.Name
        choice = self.choice()
        model = choice.get("model", "auto")
        self._filling = True
        try:
            self.model.setCurrentIndex(max(self.model.findData(model), 0))
            _title, props = self._named(body)
            given, typed = choice.get("numbers") or {}, choice.get("typed") or {}
            known = steps_core.from_material(model, props) if model in nl.NUMBERS else {}
            fields = {f[0]: f for f in steps_core.number_fields(model, self.unit)}
            for key, (label, edit) in self.fields.items():
                field = fields.get(key)
                label.setVisible(field is not None)
                edit.setVisible(field is not None)
                if field is None:
                    continue
                text = steps_core.number_text(given[key], field) if key in given else ""
                edit.setText(typed[key][0] if key in typed else text)
                edit.setPlaceholderText(
                    tr("{number}, from the material", number=steps_core.number_text(known[key], field, 4))
                    if key in known
                    else ""
                )
            self.table.setVisible(model == "curve")
            if model == "curve":
                rows = typed["table"][0] if "table" in typed else choice.get("table")
                self.table.fill(rows or ())
        finally:
            self._filling = False
        self._say()

    def _say(self):
        title, props = self._named(self.bodies[self.name])
        words, wrong = steps_core.said(title, props, self.clean(self.name), self.unit)
        wrong = self._wrong_text(self.name) or wrong
        self.said.setStyleSheet(ERROR_STYLE if wrong else NOTE_STYLE)
        self.said.setText(wrong or words)
