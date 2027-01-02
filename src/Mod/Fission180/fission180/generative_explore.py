# SPDX-License-Identifier: LGPL-2.1-or-later
"""The windows of the GENERATIVE DESIGN workspace: Generate (what is missing, the outcomes to work out and how far each one is,
Cancel for one or all) and Explore (pictures, table and chart of the outcomes, filters, the recommendation, up to four side by
side in the 3D view, and the chosen one into the design). Explore is docked under the 3D view, which stays free. The numbers and the words are generative_core's."""

import math

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies, commands, generative_view, layout_items, log, mirror, shape_study, theme, ui_icon, warn
from . import generative as gen
from . import generative_core as core
from . import shape_study_core
from . import simulation_setup_core as score
from .compat import QtCore, QtGui, QtWidgets
from .simulation_dialogs import ERROR_STYLE, FocusBack, _note, design_units, give_back_focus
from .i18n import tfmt, tjoin, tr, trn
from .saved_words import known_words

OPEN = {"generate": None, "explore": None}
DOCK = [None]
WAY_COLORS = {core.FREE: "#5aa9e6", core.PRINT: "#f2a541", core.MILL: "#57c084", core.CUT: "#c58af0"}
THUMB = (168, 122)
FORM_TIP = (
    tr("A form you can push and pull (Edit Form); it stays clear of the avoided bodies, and the kept ones stay as they are.\n"
    "Not every part gives one: about half of those tried so far did, and parts with thin or crowded ribs mostly do not. The solid is always there.")
)
HINT = tr("Click an outcome to see it in the 3D view; Ctrl+click up to four to compare them side by side.")


def _alive(widget):
    try:
        widget.isVisible()
        return True
    except (RuntimeError, AttributeError):
        return False


def window(name):
    """The window that is open ("generate", "explore"), or None."""
    found = OPEN[name]
    return found if found is not None and _alive(found) and found.isVisible() else None


def _ui():
    from . import generative_ui

    return generative_ui


class Say:
    """Masses, lengths and stresses in the design's units."""

    def __init__(self, doc):
        self.units = design_units(doc)
        self.text = shape_study.spoken(doc)  # a sentence with its lengths in the design's unit

    def mass(self, kg):
        if self.units["mass"] == "kg" and kg is not None and kg < 1.0:
            return "%s g" % core.fmt(1000.0 * kg, 3)
        return self._quantity(kg, "mass")

    def length(self, mm):
        return self._quantity(mm, "length")

    def stress(self, mpa):
        return self._quantity(mpa, "pressure")

    def _quantity(self, value, family):
        return "-" if value is None else score.format_quantity(value, family, 3, self.units[family])


def label_text(row, say):
    """An outcome's words over it in the 3D view."""
    lines = [row["title"], say.mass(row["mass"])]
    if row.get("safety"):
        lines.append(tr("SF {safety}", safety=core.safety_text(row)))
    if row.get("stale") or row["state"] != core.MEETS:
        lines.append(core.status(row).lower())
    if core.form_line(row):
        lines.append(core.form_line(row, True))
    return tjoin("\n", lines)


# -- Generate --------------------------------------------------------------------------------------
FORMS = tr("{done} of {count} outcomes are there and can be used: Explore shows them. Their editable forms are being made now, which can take "
           "longer than the outcomes did. Cancel All ends only the forms.")


class GenerateDialog(FocusBack, QtWidgets.QDialog):
    """Before: what is missing and which outcomes there will be. While it works: how far each one is, and Cancel."""

    def __init__(self, study):
        super().__init__(Gui.getMainWindow())
        self.study, self.design = study, study.Document.Name
        self.run, self.say = gen.run_of(study), Say(study.Document)
        self.setObjectName("Fission180GenGenerate")
        self.setWindowTitle(tr("Generate: {study}", study=study.Label))
        layout = QtWidgets.QVBoxLayout(self)
        self.checks = QtWidgets.QListWidget()
        self.checks.setObjectName("Fission180GenChecks")
        self.checks.setWordWrap(True)
        self.checks.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        layout.addWidget(self.checks)
        self.head = QtWidgets.QLabel()
        self.head.setObjectName("Fission180GenHead")
        self.head.setWordWrap(True)
        layout.addWidget(self.head)
        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setObjectName("Fission180GenTasks")
        self.table.setHorizontalHeaderLabels([tr("Outcome"), tr("Material"), tr("Progress"), ""])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        layout.addWidget(self.table, 1)
        layout.addWidget(
            _note(
                tr("Worked out on this computer. The window stays usable: change the design, or close this and go on; the "
                "outcomes come into the study one by one. Every outcome is checked with a Static Stress study.")
            )
        )
        row = QtWidgets.QHBoxLayout()
        self.message = _note("", ERROR_STYLE)
        self.message.setObjectName("Fission180GenMessage")
        row.addWidget(self.message, 1)
        self.go = self._button(row, tr("Generate"), self._go)
        self.go.setDefault(True)
        self.stop = self._button(row, tr("Cancel All"), self._stop)
        self.explore = self._button(row, tr("Explore"), self._explore)
        self.shut = self._button(row, tr("Close"), self.reject)
        layout_items.add_layout(layout, row)
        self.bars, self.words = [], []
        self.resize(720, 440)
        self.fill()

    def _button(self, row, text, fn):
        button = QtWidgets.QPushButton(text)
        button.setObjectName("Fission180Gen_" + text.replace(" ", ""))
        _grey_words(button)
        button.clicked.connect(lambda *_a: self._guard(fn))
        row.addWidget(button)
        return button

    def _guard(self, fn):
        try:
            fn()
        except core.GenerativeError as exc:
            self.message.setText(self.say.text(str(exc)))
        except Exception as exc:
            warn("generate: %s" % exc)

    # -- what it shows
    def fill(self):
        """The checks and the outcomes to come, or the run's rows."""
        self.checks.clear()
        rows = [] if self.run is not None else gen.precheck(self.study)
        for level, text in rows:
            item = QtWidgets.QListWidgetItem(ui_icon("sim_precheck_error" if level == "error" else "sim_precheck_warn"), self.say.text(text))
            self.checks.addItem(item)
        self.checks.setVisible(bool(rows))
        self.checks.setMaximumHeight(34 * min(len(rows), 5) + 8)
        self.bad = any(level == "error" for level, _t in rows)
        if self.run is not None:
            wishes = [t.wish for t in self.run.tasks]
        else:
            wishes = core.plan(gen.settings(self.study), gen.materials(self.study))
        self.table.setRowCount(len(wishes))
        self.bars, self.words = [], []
        for i, wish in enumerate(wishes):
            goal = tr("light", about="an objective: a part of little weight") if wish["goal"]["goal"] == core.LIGHT else tr("the stiffest")
            self.table.setItem(i, 0, QtWidgets.QTableWidgetItem(tfmt("{way}, {goal}", way=core.way_text(wish["making"]), goal=goal)))
            self.table.setItem(i, 1, QtWidgets.QTableWidgetItem(known_words(wish["material"]["name"])))
            bar = QtWidgets.QProgressBar()
            bar.setStyleSheet(
                "QProgressBar { background: #2b313b; color: #e8ebf0; border: 1px solid #55606f; text-align: center; } "
                "QProgressBar::chunk { background: #2f6f9f; }"
            )
            bar.setRange(0, 1000)
            bar.setFormat("")
            bar.setTextVisible(True)
            self.table.setCellWidget(i, 2, bar)
            cancel = QtWidgets.QToolButton()
            cancel.setText("✕")
            cancel.setToolTip(tr("Cancel this outcome only"))
            cancel.setObjectName("Fission180GenCancel_%d" % i)
            cancel.clicked.connect(lambda _on=False, n=i: self._guard(lambda: self._cancel_one(n)))
            self.table.setCellWidget(i, 3, cancel)
            self.bars.append((bar, cancel))
        self.table.resizeColumnToContents(0)
        self.table.setColumnWidth(0, min(max(self.table.columnWidth(0), 180), 300))
        self.table.setColumnWidth(1, 130)
        self.table.setColumnWidth(3, 34)
        self.table.horizontalHeader().setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
        self.show_progress()

    def show_progress(self):
        run = self.run
        working = run is not None and run.state == gen.WORKING
        count = len(self.bars)
        if run is None:
            self.head.setText(
                tr("Cannot start yet: see above.")
                if self.bad
                else tjoin(" ", [trn("{n} outcome: one for each way of making, objective and material.", "{n} outcomes: one for each way of making, objective and material.", count), gen.how_long(self.study)])
            )
        else:
            done = sum(1 for t in run.tasks if t.state == gen.DONE or t.later)
            state = {gen.WORKING: tr("Working"), gen.DONE: tr("Finished"), "cancelled": tr("Cancelled"), "failed": tr("Failed")}.get(run.state, run.state.capitalize())
            only_forms = run.only_forms()
            self.head.setText(shape_study_core.fill(FORMS, done=done, count=count) if only_forms else tr("{state}: {done} of {count} outcomes are there.", state=state, done="%d" % (done,), count="%d" % (count,)))
            self.stop.setToolTip(tr("Ends only the editable forms. Every outcome stays.") if only_forms else "")
            for (bar, cancel), task in zip(self.bars, run.tasks):
                bar.setValue(int(1000 * (1.0 if task.state == gen.DONE and not task.later else task.share)))
                bar.setFormat(self.say.text(task.words))
                bar.setToolTip(self.say.text(task.words))
                cancel.setEnabled((task.state in (gen.WAITING, gen.WORKING) or bool(task.later)) and not task.stopped)
                cancel.setToolTip(tr("Leave out its editable form only") if task.later else tr("Cancel this outcome only"))
        for _bar, cancel in self.bars if run is None else ():
            cancel.setVisible(False)
        self.go.setVisible(not working)
        self.go.setEnabled(not self.bad and count > 0)
        self.go.setText(tr("Generate Again") if run is not None else tr("Generate {count}", count="%d" % (count),) if count > 1 else tr("Generate"))
        self.stop.setVisible(working)
        self.explore.setEnabled(bool(gen.outcomes(self.study)) if bodies.alive(self.study) else False)

    # -- its buttons
    def _go(self):
        self.message.setText("")
        self.run = None
        self.run = gen.generate(self.study)
        self.fill()
        _ui().follow_run()

    def _stop(self):
        if self.run is not None:
            self.run.cancel()

    def _cancel_one(self, number):
        if self.run is not None:
            self.run.cancel(self.run.tasks[number])

    def _explore(self):
        study = self.study
        self.accept()
        open_explore(study)

    def done(self, result):
        OPEN["generate"] = None
        super().done(result)


def open_generate(study):
    if study is None:
        return None
    old = window("generate")
    if old is not None:
        if old.study is study:
            old.raise_()
            return old
        old.reject()
    dialog = GenerateDialog(study)
    OPEN["generate"] = dialog
    dialog.show()
    return dialog


def open_precheck(study):
    """What is missing, on top of the outcomes there will be."""
    return open_generate(study)


def show_run():
    dialog = window("generate")
    if dialog is not None:
        if not bodies.alive(dialog.study):
            dialog.reject()
        elif dialog.run is not None:
            dialog.show_progress()


def run_ended(run):
    """Said once, wherever the person is by then."""
    done = sum(1 for t in run.tasks if t.state == gen.DONE)
    if run.state == "cancelled" and not done:
        commands.tell(tr("{run}: cancelled.", run=run.label))
        return
    failed = sum(1 for t in run.tasks if t.state == "failed")
    if failed:
        commands.tell(trn("{run}: {n} outcome worked out, {failed} could not be. Explore compares them.",
                          "{run}: {n} outcomes worked out, {failed} could not be. Explore compares them.", done, run=run.label, failed=failed))
    else:
        commands.tell(trn("{run}: {n} outcome worked out. Explore compares them.", "{run}: {n} outcomes worked out. Explore compares them.", done, run=run.label))


# -- the chart -------------------------------------------------------------------------------------
def nice_steps(low, high, count=5):
    """Round numbers from low to high for an axis."""
    if not high > low:
        high = low + (abs(low) or 1.0)
    rough = (high - low) / count
    size = 10 ** math.floor(math.log10(rough))
    step = next(size * k for k in (1, 2, 2.5, 5, 10) if size * k >= rough * 0.999)
    first = math.ceil(low / step - 1e-9)
    return [round(first * step + i * step, 12) for i in range(int((high - first * step) / step + 1e-6) + 1)]


class Chart(QtWidgets.QWidget):
    """Each outcome a dot: its mass across, its safety factor or movement up. Filled: it meets the limits."""

    picked = QtCore.Signal(str, bool)

    def __init__(self):
        super().__init__()
        mirror.keep(self)  # (numbers run from left to right in every language)
        self.setObjectName("Fission180GenChart")
        self.setMouseTracking(True)
        self.setMinimumSize(360, 260)
        self.rows, self.chosen, self.dots = [], [], []
        self.what, self.say, self.asked = "safety", None, None

    def show_rows(self, rows, chosen, what, say):
        rows = [dict(t, title=tr("{outcome} (form)", outcome=r["title"])) if t and t["take"] == core.FORM else r for r in rows for t in [core.taken(r)]]
        self.rows = [r for r in rows if r.get("mass") and r.get(what) is not None]
        self.chosen, self.what, self.say = list(chosen), what, say
        asked = {r["goal"].get("safety" if what == "safety" else "movement") for r in rows}
        self.asked = asked.pop() if len(asked) == 1 else None
        self.update()

    def _values(self):
        """(x, y) in the design's units, and the axes' titles."""
        units = self.say.units
        mass, name = score.unit_factor("mass", units["mass"]), units["mass"]
        if name == "kg" and max(r["mass"] for r in self.rows) < 1.0:
            mass, name = 0.001, "g"
        up = 1.0 if self.what == "safety" else score.unit_factor("length", units["length"])
        titles = (tr("Mass ({unit})", unit=name), tr("Safety Factor") if self.what == "safety" else tr("Largest Movement ({unit})", unit=units["length"]))
        return [(r["mass"] / mass, r[self.what] / up) for r in self.rows], titles, up

    def paintEvent(self, _event):
        painter = QtGui.QPainter(self)
        try:
            self._paint(painter)
        except Exception as exc:
            warn("generative chart: %s" % exc)
        finally:
            painter.end()

    def _paint(self, painter):
        self.dots = []
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        ink, dim = QtGui.QColor(theme.TEXT), QtGui.QColor(theme.TEXT_DIM)
        if not self.rows:
            painter.setPen(dim)
            painter.drawText(self.rect(), int(QtCore.Qt.AlignCenter), tr("No checked outcome to show"))
            return
        values, titles, up = self._values()
        xs, ys = [v[0] for v in values], [v[1] for v in values]
        limit = self.asked / up if self.asked else None
        ys_all = ys + ([limit] if limit else [])
        x0, x1 = 0.0, max(xs) * 1.12
        y0, y1 = 0.0, max(ys_all) * 1.15
        metrics = painter.fontMetrics()
        left, bottom, top, right = 58, 44, 14, 16
        w, h = self.width() - left - right, self.height() - top - bottom

        def px(x):
            return left + w * (x - x0) / (x1 - x0)

        def py(y):
            return top + h * (1 - (y - y0) / (y1 - y0))

        grid = QtGui.QColor(dim)
        grid.setAlpha(60)
        for x in nice_steps(x0, x1):
            painter.setPen(grid)
            painter.drawLine(QtCore.QPointF(px(x), top), QtCore.QPointF(px(x), top + h))
            painter.setPen(dim)
            painter.drawText(QtCore.QRectF(px(x) - 40, top + h + 3, 80, 18), int(QtCore.Qt.AlignCenter), core.fmt(x, 3))
        for y in nice_steps(y0, y1):
            painter.setPen(grid)
            painter.drawLine(QtCore.QPointF(left, py(y)), QtCore.QPointF(left + w, py(y)))
            painter.setPen(dim)
            painter.drawText(QtCore.QRectF(0, py(y) - 9, left - 8, 18), int(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter), core.fmt(y, 3))
        painter.setPen(ink)
        painter.drawText(QtCore.QRectF(left, top + h + 22, w, 18), int(QtCore.Qt.AlignCenter), titles[0])
        painter.save()
        painter.translate(12, top + h / 2)
        painter.rotate(-90)
        painter.drawText(QtCore.QRectF(-h / 2, -9, h, 18), int(QtCore.Qt.AlignCenter), titles[1])
        painter.restore()
        if limit:
            pen = QtGui.QPen(QtGui.QColor("#e5584b"), 1.4, QtCore.Qt.DashLine)
            painter.setPen(pen)
            painter.drawLine(QtCore.QPointF(left, py(limit)), QtCore.QPointF(left + w, py(limit)))
            painter.drawText(QtCore.QRectF(left + 6, py(limit) - 18, w, 16), int(QtCore.Qt.AlignLeft), tr("asked: {limit}", limit=core.fmt(limit, 3)))
        placed = []
        for row, (x, y) in zip(self.rows, values):
            at = QtCore.QPointF(px(x), py(y))
            color = QtGui.QColor(WAY_COLORS[row["making"]["way"]])
            on = row["name"] in self.chosen
            radius = 8.0 if on else 6.0
            painter.setPen(QtGui.QPen(ink if on else color, 2.4))
            painter.setBrush(color if row["state"] == core.MEETS and not row["stale"] else QtGui.QBrush(QtCore.Qt.NoBrush))
            painter.drawEllipse(at, radius, radius)
            painter.setPen(ink)
            words = tr("{outcome}, close to the limit", outcome=row["title"]) if row["state"] == core.UNCHECKED and core.close_words(row.get("why")) else row["title"]
            wide = metrics.horizontalAdvance(words)
            box = QtCore.QRectF(at.x() + 11, at.y() - 9, wide, 18)
            if box.right() > self.width() - 4:
                box.moveRight(at.x() - 11)
            for other in placed:  # (two dots near each other: the words one below the other)
                if box.intersects(other):
                    box.moveTop(other.bottom() + 1)
            placed.append(box)
            painter.drawText(box, int(QtCore.Qt.AlignVCenter), words)
            self.dots.append((at, row))

    def at(self, place):
        near = [(math.hypot(p.x() - place.x(), p.y() - place.y()), r) for p, r in self.dots]
        near = [n for n in near if n[0] <= 14]
        return min(near, key=lambda n: n[0])[1] if near else None

    def mouseMoveEvent(self, event):
        try:
            row = self.at(event.position() if hasattr(event, "position") else event.pos())
            self.setToolTip(facts(row.get("whole", row), self.say) if row is not None else "")
        except Exception as exc:
            warn("generative chart: %s" % exc)

    def mousePressEvent(self, event):
        try:
            row = self.at(event.position() if hasattr(event, "position") else event.pos())
            if row is not None:
                self.picked.emit(row["name"], bool(event.modifiers() & QtCore.Qt.ControlModifier))
        except Exception as exc:
            warn("generative chart: %s" % exc)


def facts(row, say):
    """All there is to say about one outcome."""
    lines = [
        core.heading(row),
        tfmt("{way}, {material}", way=core.way_text(row["making"]), material=known_words(row["material"])),
        tr("Mass {mass}", mass=say.mass(row["mass"])),
    ]
    if row.get("safety") is not None:
        lines.append(tr("Safety factor {safety}, largest movement {movement}, highest stress {stress} (Static Stress study)",
            safety=core.safety_text(row), movement=say.length(row["movement"]), stress=say.stress(row["stress"])))
    if len(row.get("cases") or []) > 1:
        lines += ["  " + tr("{case}: safety factor {safety}, movement {movement}", case=c["label"], safety=core.safety_text(dict(row, safety=c["safety"])), movement=say.length(c["movement"])) for c in row["cases"]]
    if row.get("why"):
        lines.append(say.text(row["why"]))
    lines.append(say.text(row["make"]["words"]))
    if row["stale"]:
        lines.append(say.text(row["stale_why"]))
    lines += [core.form_text(row, say.length, say.mass)] if row.get("form") else []
    lines += [say.text(n) for n in row.get("notes") or []]
    return tjoin("\n", lines)


# -- Explore ---------------------------------------------------------------------------------------
class _Number(QtWidgets.QTableWidgetItem):
    """A cell that sorts by its number."""

    def __init__(self, text, value):
        super().__init__(text)
        self.number = value if value is not None else math.inf
        self.setTextAlignment(int(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter))

    def __lt__(self, other):
        return self.number < getattr(other, "number", 0.0)


class ExplorePanel(QtWidgets.QWidget):
    """The study's outcomes, under the 3D view. What is selected (up to four) shows in the 3D view, side by side."""

    COLUMNS = (tr("Outcome"), tr("Way of Making"), tr("Material"), tr("Mass"), tr("Safety Factor"), tr("Movement"), tr("Makeable"),
               tr("Check", about="a table column: what the check of an outcome found"))

    def __init__(self, study, chosen=None):
        super().__init__()
        self.study, self.design = study, study.Document.Name
        self.say = Say(study.Document)
        self.chosen, self.rows, self.key = [chosen] if chosen else [], [], None
        self.busy, self.best = False, None
        self.setObjectName("Fission180GenExplore")
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 8)
        layout.setSpacing(6)
        row = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel(tr("EXPLORE: {study}", study=study.Label))
        title.setObjectName("Fission180GenExploreTitle")
        row.addWidget(title)
        row.addSpacing(18)
        self.way = self._combo(row, tr("Way of Making"), "Way")
        self.material = self._combo(row, tr("Material"), "Material")
        self.meets = QtWidgets.QCheckBox(tr("Only what meets the limits"))
        self.meets.setObjectName("Fission180GenMeets")
        self.meets.toggled.connect(_guarded(lambda *_a: self.fill()))
        row.addWidget(self.meets)
        row.addStretch(1)
        self.make_body = self._button(row, tr("Make a Body of It"), lambda: self._make("solid"), tr("A solid body in the design; its faces can be changed like any body's"))
        self.make_form = self._button(row, tr("Make an Editable Form of It"), lambda: self._make("form"), FORM_TIP)
        self.drop = self._button(row, tr("Delete"), self._delete, tr("Take the selected outcomes out of the study"))
        self.again = self._button(row, tr("Generate"), self._generate, tr("Work the outcomes out again"))
        self._button(row, tr("Close"), self.reject, tr("Back to the design (Esc)"))
        layout_items.add_layout(layout, row)
        self.advice = QtWidgets.QLabel()
        self.advice.setObjectName("Fission180GenAdvice")
        self.advice.setWordWrap(True)
        self.advice.setStyleSheet("background: #2b313b; border-radius: 4px; padding: 6px;")
        layout.addWidget(self.advice)
        middle = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setObjectName("Fission180GenTabs")
        self.pictures = QtWidgets.QListWidget()
        self.pictures.setObjectName("Fission180GenPictures")
        self.pictures.setViewMode(QtWidgets.QListView.IconMode)
        self.pictures.setIconSize(QtCore.QSize(*THUMB))
        self.pictures.setGridSize(QtCore.QSize(THUMB[0] + 18, THUMB[1] + 92))
        self.pictures.setResizeMode(QtWidgets.QListView.Adjust)
        self.pictures.setMovement(QtWidgets.QListView.Static)
        self.pictures.setWordWrap(True)
        self.pictures.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.pictures.itemSelectionChanged.connect(lambda: self._selected(self._of_pictures))
        self.tabs.addTab(self.pictures, tr("Pictures"))
        self.table = QtWidgets.QTableWidget(0, len(self.COLUMNS))
        self.table.setObjectName("Fission180GenTable")
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.table.itemSelectionChanged.connect(lambda: self._selected(self._of_table))
        self.tabs.addTab(self.table, tr("Table"))
        page = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(page)
        bar = QtWidgets.QHBoxLayout()
        bar.addWidget(QtWidgets.QLabel(tr("Mass against")))
        self.up = QtWidgets.QComboBox()
        self.up.setObjectName("Fission180GenUp")
        self.up.addItem(tr("Safety Factor"), "safety")
        self.up.addItem(tr("Largest Movement"), "movement")
        self.up.currentIndexChanged.connect(_guarded(lambda *_a: self._chart()))
        bar.addWidget(self.up)
        bar.addStretch(1)
        self.legend = QtWidgets.QLabel()
        bar.addWidget(self.legend)
        layout_items.add_layout(column, bar)
        self.chart = Chart()
        self.chart.picked.connect(_guarded(self._chart_picked))
        column.addWidget(self.chart, 1)
        self.tabs.addTab(page, tr("Chart"))
        middle.addWidget(self.tabs)
        self.details = QtWidgets.QLabel()
        self.details.setObjectName("Fission180GenDetails")
        self.details.setWordWrap(True)
        self.details.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self.details.setAlignment(QtCore.Qt.AlignTop | QtCore.Qt.AlignLeft)
        scroll = QtWidgets.QScrollArea()
        scroll.setObjectName("Fission180GenDetailsArea")
        scroll.setStyleSheet(
            "#Fission180GenDetailsArea, #Fission180GenDetailsArea > QWidget, "
            "#Fission180GenDetailsArea > QWidget > QWidget { background: transparent; border: none; }"
        )
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.details)
        scroll.setMinimumWidth(260)
        middle.addWidget(scroll)
        middle.setStretchFactor(0, 3)
        middle.setStretchFactor(1, 1)
        middle.setSizes([1000, 380])
        layout.addWidget(middle, 1)
        self.fill()

    def _combo(self, row, title, name):
        row.addWidget(QtWidgets.QLabel(title))
        box = QtWidgets.QComboBox()
        box.setObjectName("Fission180GenFilter" + name)
        box.currentIndexChanged.connect(_guarded(lambda *_a: self.fill() if not self.busy else None))
        row.addWidget(box)
        return box

    def _button(self, row, text, fn, tip=""):
        button = QtWidgets.QPushButton(text)
        button.setObjectName("Fission180Gen_" + text.replace(" ", ""))
        _grey_words(button)
        button.setToolTip(tip)
        button.setAutoDefault(False)

        def run(*_a):
            try:
                fn()
            except core.GenerativeError as exc:
                commands.tell(str(exc))
            except Exception as exc:
                warn("explore: %s" % exc)

        button.clicked.connect(run)
        row.addWidget(button)
        return button

    # -- filling
    def _choices(self, box, rows, every):
        """The filter's choices, the chosen one kept."""
        now = box.currentData()
        box.clear()
        box.addItem(every, None)
        for key, text in rows:
            box.addItem(text, key)
        box.setCurrentIndex(max(box.findData(now), 0) if now is not None else 0)

    def fill(self):
        every = gen.rows(self.study)
        self.key = _key(every)
        self.busy = True
        try:
            ways = list(dict.fromkeys(r["making"]["way"] for r in every))
            self._choices(self.way, [(w, core.WAY_TITLES[w]) for w in ways], tr("All", about="every way of making or material"))
            self._choices(self.material, [(m, known_words(m)) for m in dict.fromkeys(r["material"] for r in every)], tr("All", about="every way of making or material"))
            way, material = self.way.currentData(), self.material.currentData()
            self.rows = core.filtered(core.ordered(every), [way] if way else None, [material] if material else None, self.meets.isChecked())
            best, why = core.reasons(self.rows, self.say.mass, self.say.length)
            if not self.rows:
                why = core.all_hidden(every, core.filtered(every, [way] if way else None, [material] if material else None))
            self.best = best["name"] if best is not None else None
            self.advice.setText(tr("Recommended: {reason}", reason=self.say.text(why)) if best is not None else self.say.text(why))
            there = {r["name"] for r in self.rows}
            self.chosen = [n for n in self.chosen if n in there] or ([self.best] if self.best else [self.rows[0]["name"]] if self.rows else [])
            self._fill_pictures()
            self._fill_table()
            legend = [tfmt('<span style="color: {color}">●</span> {way}', color=WAY_COLORS[w], way=core.WAY_TITLES[w]) for w in ways]
            self.legend.setText(tjoin("&nbsp;&nbsp;", legend + ["○ " + tr("below or close to the limits, not checked, or out of date")]))  # no-tr
        finally:
            self.busy = False
        self._show_chosen()

    def _fill_pictures(self):
        self.pictures.clear()
        doc = self.study.Document
        for r in self.rows:
            found = tr("SF {safety}", safety=core.safety_text(r)) if r.get("safety") else tr("not checked")
            lines = [("★ " if r["name"] == self.best else "") + r["title"], tfmt("{mass}, {safety}", mass=self.say.mass(r["mass"]), safety=found)]
            if r["stale"] or r["state"] != core.MEETS:
                lines.append(core.status(r).lower())
            if core.form_line(r):
                lines.append(core.form_line(r, True))
            item = QtWidgets.QListWidgetItem(tjoin("\n", lines))
            item.setData(QtCore.Qt.UserRole, r["name"])
            item.setToolTip(facts(r, self.say))
            try:
                png = generative_view.thumbnail(doc.getObject(r["name"]), *THUMB)
                picture = QtGui.QPixmap()
                if png and picture.loadFromData(png):
                    icon = QtGui.QIcon(picture)
                    icon.addPixmap(picture, QtGui.QIcon.Selected)  # (not tinted when selected)
                    item.setIcon(icon)
            except Exception as exc:
                warn("explore, picture: %s" % exc)
            self.pictures.addItem(item)
            item.setSelected(r["name"] in self.chosen)

    def _fill_table(self):
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            title = QtWidgets.QTableWidgetItem(("★ " if r["name"] == self.best else "") + r["title"])
            title.setData(QtCore.Qt.UserRole, r["name"])
            cells = [
                title,
                QtWidgets.QTableWidgetItem(core.way_text(r["making"])),
                QtWidgets.QTableWidgetItem(known_words(r["material"])),
                _Number(self.say.mass(r["mass"]), r["mass"]),
                _Number(core.safety_text(r), r.get("safety")),
                _Number(self.say.length(r.get("movement")), r.get("movement")),
                _Number({0: tr("yes"), 1: tr("with some help"), 2: tr("hard", about="not easy to make")}[r["make"]["level"]], r["make"]["share"]),
                QtWidgets.QTableWidgetItem(tjoin(". ", [x for x in (core.status(r), core.form_head(r)) if x])),
            ]
            for column, cell in enumerate(cells):
                cell.setToolTip(facts(r, self.say))
                self.table.setItem(i, column, cell)
        self.table.horizontalHeader().setSortIndicator(-1, QtCore.Qt.AscendingOrder)  # (the best first, until a head is clicked)
        self.table.setSortingEnabled(True)
        self.table.resizeColumnsToContents()
        for column in range(len(cells) if self.rows else 0):  # (some looks draw wider than the words measure)
            self.table.setColumnWidth(column, self.table.columnWidth(column) + 14)
        self.table.horizontalHeader().setStretchLastSection(True)
        self._mark_table()

    def _mark_table(self):
        self.table.clearSelection()
        model = self.table.selectionModel()
        for i in range(self.table.rowCount()):
            if self.table.item(i, 0).data(QtCore.Qt.UserRole) in self.chosen:
                index = self.table.model().index(i, 0)
                model.select(index, QtCore.QItemSelectionModel.Select | QtCore.QItemSelectionModel.Rows)

    # -- selecting
    def _of_pictures(self):
        return [i.data(QtCore.Qt.UserRole) for i in self.pictures.selectedItems()]

    def _of_table(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return [self.table.item(r, 0).data(QtCore.Qt.UserRole) for r in rows]

    def _chart_picked(self, name, more):
        now = list(self.chosen) if more else []
        self.choose([n for n in now if n != name] if name in now else now + [name])

    def _selected(self, read):
        if self.busy:
            return
        try:
            found = read()
            now = [n for n in self.chosen if n in found]  # (in the order they were clicked)
            self.choose(now + [n for n in found if n not in now])
        except Exception as exc:
            warn("explore: %s" % exc)

    def choose(self, names):
        """These outcomes, the last four at most."""
        if len(names) > generative_view.MOST:
            commands.tell(tr("Four at a time can be compared: the first one was put back."))
            names = names[-generative_view.MOST :]
        self.chosen = names
        self.busy = True
        try:
            for i in range(self.pictures.count()):
                item = self.pictures.item(i)
                item.setSelected(item.data(QtCore.Qt.UserRole) in names)
            self._mark_table()
        finally:
            self.busy = False
        self._show_chosen()

    def _chart(self):
        self.chart.show_rows(self.rows, self.chosen, self.up.currentData(), self.say)

    def _show_chosen(self):
        rows = {r["name"]: r for r in self.rows}
        found = [rows[n] for n in self.chosen if n in rows]
        self.details.setText(tjoin("\n\n", [facts(r, self.say) for r in found] + [HINT]))
        self._chart()
        one = len(found) == 1
        self.make_body.setEnabled(one)
        lacks = gen.no_form(self.study.Document.getObject(found[0]["name"])) if one else ""
        self.make_form.setEnabled(one and not lacks)
        self.make_form.setToolTip(lacks or tjoin("\n", [x for x in (FORM_TIP, core.form_text(found[0], self.say.length, self.say.mass) if one else "") if x]))
        take = (core.taken(found[0]) or {}).get("take") if one else None
        for button, kind in ((self.make_body, core.SOLID), (self.make_form, core.FORM)):  # (the one that keeps the limits stands out)
            _grey_words(button, take == kind)
        self.drop.setEnabled(bool(found))
        if _ui().active():
            before = len(generative_view.shown())
            generative_view.show_outcomes(self.study.Document, [r["name"] for r in found], lambda r: label_text(r, self.say),
                                          fit=len(found) != before)  # fmt: skip
            _ui().redraw()

    # -- its buttons
    def _make(self, kind):
        obj = self.study.Document.getObject(self.chosen[0])
        if make(obj, kind) is not None:
            self.reject()

    def _delete(self):
        from . import generative_browser

        doc = self.study.Document
        generative_browser.delete_objects(doc, [doc.getObject(n) for n in self.chosen])
        _ui().refresh()

    def _generate(self):
        study = self.study
        self.reject()
        open_generate(study)

    def keyPressEvent(self, event):
        if event.key() == QtCore.Qt.Key_Escape:
            event.accept()
            self.reject()
        else:
            super().keyPressEvent(event)

    def reject(self):
        """The design again, seen as before."""
        if OPEN["explore"] is not self:
            return
        OPEN["explore"] = None
        _put_away(self)
        try:
            if _ui().active():
                generative_view.show_outcomes(App.getDocument(self.design), [])
                generative_view.camera(self.camera)
                _ui().redraw(True)
        except Exception as exc:
            warn("explore: %s" % exc)
        give_back_focus()


def _key(rows):
    """What the window shows of these outcomes: another key, and it is drawn anew."""
    return repr([(r["name"], r["title"], r["state"], r["stale"], r["mass"], r["goal"], r["why"], r.get("no_form"), core.form_line(r)) for r in rows])


def _guarded(fn):
    """fn for a signal: what it raises is logged and goes no further (the study may be gone since the last look: Undo)."""

    def run(*args):
        try:
            fn(*args)
        except Exception as exc:
            warn("explore: %s: %s" % (type(exc).__name__, exc))

    return run


def _grey_words(button, first=False):
    """The dark and the light look grey only a push button's icon: its words too, so that it is seen it cannot be used. first: the one to
    use, with a blue edge."""
    from .value_limits import _disabled_color

    button.setStyleSheet("QPushButton:disabled { color: %s; }%s" % (_disabled_color(), " QPushButton { border: 2px solid #3d8bd9; font-weight: bold; }" if first else ""))


def _put_away(panel):
    """The dock gone, and the room at the bottom as it was: the window gives a dock shown there next (the timeline) the
    height the last one had."""
    dock = DOCK[0]
    dock.setWidget(QtWidgets.QWidget())
    panel.deleteLater()
    Gui.getMainWindow().resizeDocks([dock], [_BOTTOM[0]], QtCore.Qt.Vertical)
    dock.hide()


def _bottom_height():
    from . import timeline_ui

    timeline = timeline_ui.widget()
    return min(max(timeline.height() if timeline is not None else 60, 30), 200)


_BOTTOM = [60]  # the height at the bottom before Explore opened


def _dock():
    if DOCK[0] is None or not _alive(DOCK[0]):
        main = Gui.getMainWindow()
        dock = QtWidgets.QDockWidget(tr("Explore"), main)
        dock.setObjectName("Fission180ExploreDock")
        dock.setTitleBarWidget(QtWidgets.QWidget())  # (its first row has the title and Close)
        dock.setFeatures(QtWidgets.QDockWidget.NoDockWidgetFeatures)
        main.addDockWidget(QtCore.Qt.BottomDockWidgetArea, dock)
        dock.hide()
        DOCK[0] = dock
    return DOCK[0]


def open_explore(study, chosen=None):
    if study is None:
        return None
    if not gen.outcomes(study):
        commands.tell(tr("There is no outcome yet: Generate makes them."))
        return None
    old = window("explore")
    if old is not None:
        if old.study is study:
            if chosen:
                old.choose([chosen])
            return old
        old.reject()
    camera = generative_view.camera()
    panel = ExplorePanel(study, chosen)
    panel.camera = camera
    dock = _dock()
    _BOTTOM[0] = _bottom_height()
    if dock.widget() is not None:
        dock.widget().deleteLater()
    dock.setWidget(panel)
    OPEN["explore"] = panel
    dock.show()
    main = Gui.getMainWindow()
    main.resizeDocks([dock], [max(300, int(0.42 * main.height()))], QtCore.Qt.Vertical)
    QtCore.QTimer.singleShot(0, generative_view.fit_view)  # (once the 3D view has its new size)
    return panel


def close_explore():
    for name in ("explore", "generate"):
        found = window(name)
        if found is not None:
            found.reject()


def follow():
    """The study changed (a new outcome, an edit, Undo): the window shows it."""
    dialog = window("explore")
    if dialog is not None:
        if not bodies.alive(dialog.study) or not gen.outcomes(dialog.study):
            dialog.reject()
        else:
            rows = gen.rows(dialog.study)
            if _key(rows) != dialog.key:
                dialog.fill()
    dialog = window("generate")
    if dialog is not None and dialog.run is None:
        if not bodies.alive(dialog.study):
            dialog.reject()
        else:
            dialog.fill()


def show_outcome(obj):
    """One outcome in the 3D view (its row in the browser was double-clicked); the same again: the design."""
    if obj is None:
        return
    dialog = window("explore")
    if dialog is not None and dialog.study is getattr(obj, gen.STUDY_LINK):
        dialog.choose([obj.Name])
        return
    say = Say(obj.Document)
    names = [] if generative_view.shown() == [obj.Name] else [obj.Name]
    generative_view.show_outcomes(obj.Document, names, lambda r: label_text(r, say))
    _ui().redraw()


def make(obj, kind="solid"):
    """The outcome as a body of the design (one undo step); the body, or None after saying why not."""
    if obj is None or not commands.finish_open_dialog():
        return None
    from . import electronics_files

    try:
        row = gen.row_of(obj)
        work = gen.cut_ahead(obj) if kind == "form" else None
        if work is not None:
            electronics_files.beside(tr("Making a form of {outcome}", outcome=obj.Label), work, anywhere=False)
            if not bodies.alive(obj):
                return None
        body = gen.create(obj, kind)
    except electronics_files.Stopped:
        return None
    except core.GenerativeError as exc:
        commands.tell(str(exc))
        return None
    generative_view.show_outcomes(obj.Document, [])
    commands.tell(tjoin(" ", [x for x in (tr("{body} is in the design now.", body=body.Label), gen.warning(row, Say(obj.Document).text, kind) if row else "") if x]))
    log("%s made from %s" % (body.Label, obj.Label))
    _ui().refresh()
    return body
