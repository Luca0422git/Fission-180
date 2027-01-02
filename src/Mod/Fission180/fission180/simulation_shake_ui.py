# SPDX-License-Identifier: LGPL-2.1-or-later
"""How much a part shakes, in the window: the rows of a Modal Frequencies study's settings (Shake at a
Frequency) and Shake Curve in the RESULTS tab, how far picked points swing at every frequency. The
rules are in simulation_shake_core.py; the numbers simulation_results.swings()."""

from PySide import QtWidgets

from . import layout_items, log, simulation, warn
from . import simulation_core as sim
from . import simulation_results as results_data
from . import simulation_results_core as core
from . import simulation_results_panels as panels
from . import simulation_shake_core as shake_core
from . import simulation_studies_core as rules
from . import simulation_time_ui as time_ui
from .number_box import NumberBox
from .i18n import tjoin, tr

AXES = (("X", [1.0, 0.0, 0.0]), ("Y", [0.0, 1.0, 0.0]), ("Z", [0.0, 0.0, 1.0]))


class ShakeRows:
    """The rows in the settings form; values() gives the settings."""

    def __init__(self, form, base):
        from .simulation_dialogs import _spin

        self.base = base
        self.on = QtWidgets.QCheckBox(tr("Shake at a Frequency"))
        self.on.setObjectName("Fission180SimShake")
        self.on.setChecked(bool(base["shake"]))
        self.on.setToolTip(
            tr("Also work out how far the part swings, and its stress, when something shakes it at one "
            "frequency (a motor at 3000 turns a minute: 50 Hz)")
        )
        form.addRow(self.on)
        self.hz = _spin(
            "Fission180SimShakeHz", 0.01, 1e9, base["shake_hz"], 2, " Hz", 10.0,
            tr("How often a second it goes to and fro: turns a minute / 60"),
        )  # fmt: skip
        form.addRow(tr("Frequency"), self.hz)
        self.by = QtWidgets.QComboBox()
        self.by.setObjectName("Fission180SimShakeBy")
        for key, name in shake_core.BY:
            self.by.addItem(name, key)
        self.by.setCurrentIndex(max(self.by.findData(base["shake_by"]), 0))
        self.by.setToolTip(
            tr("The loads: their sizes are the largest of the swing, to both sides. What holds it: "
            "the constraints shake, as on a machine or in a car")
        )
        form.addRow(tr("What Shakes"), self.by)
        self.size = _spin(
            "Fission180SimShakeG", 0.0, 1e6, base["shake_g"], 2, " g", 0.5,
            tr("The largest acceleration of what holds it (1 g: 9.81 m/s²)"),
        )  # fmt: skip
        self.along = QtWidgets.QComboBox()
        self.along.setObjectName("Fission180SimShakeAlong")
        given = [float(c) for c in base["shake_direction"]]
        for name, vector in AXES:
            self.along.addItem(tr("along {axis}", axis=name), vector)
        found = [k for k, (_n, v) in enumerate(AXES) if v == given or v == [-c for c in given]]
        if not found:  # (a slanted one, from a script or the AI: kept)
            self.along.addItem(tr("along [{direction}]", direction=", ".join(sim.fmt(c, 3) for c in given)), given)
            found = [len(AXES)]
        self.along.setCurrentIndex(found[0])
        self._along_shown = found[0]
        row = QtWidgets.QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.size, 1)
        row.addWidget(self.along)
        self._holder = QtWidgets.QWidget()
        self._holder.setLayout(row)
        form.addRow(tr("How Hard"), self._holder)
        self.damping = _spin(
            "Fission180SimDamping", 0.01, 99.0, base["damping"], 2, " %", 0.5,
            tr("How fast a swing dies away. Rough values: one piece of metal 0.1 to 1 %, bolted or welded "
            "parts 2 to 4 %, plastics 2 to 6 %, rubber 5 to 20 %"),
        )  # fmt: skip
        form.addRow(tr("Damping"), self.damping)
        self.on.toggled.connect(self._follow)
        self.by.currentIndexChanged.connect(self._follow)
        self._follow()

    def _follow(self, *_args):
        on = self.on.isChecked()
        for widget in (self.hz, self.by, self.damping):
            widget.setEnabled(on)
        self._holder.setEnabled(on and self.by.currentData() == "holding")

    def values(self):
        out = {
            "shake": bool(self.on.isChecked()),
            "shake_hz": float(self.hz.value()),
            "shake_by": self.by.currentData(),
            "shake_g": float(self.size.value()),
            "damping": float(self.damping.value()),
        }
        if self.along.currentIndex() != self._along_shown:
            out["shake_direction"] = list(self.along.currentData())
        return out


# -- Shake Curve -----------------------------------------------------------------------------------
def curves(session, asked=None, paper=False):
    """(chart data, [sentences]) of a session's probes; asked: the frequency (Hz) asked about."""
    study, data = session.study, session.data
    case = rules.load_case_of(data.case or simulation.shown_case(study))
    found = results_data.swings(study, case)
    unit = session.unit("displacement")
    shown = lambda v: core.convert(v, unit)  # noqa: E731
    xs = shake_core.curve_places(found.modes_hz, found.hz, found.damping)
    whole = [shown(found.at(x)) for x in xs]
    series, marks, said = [], [], []
    if asked is not None:
        most = found.at(asked)
        said.append(
            tr("At {frequency} the part swings up to {size}.", frequency=rules.hz_text(asked), size=core.with_unit(shown(most), unit, 3))
        )
    for k, (name, where) in enumerate(time_ui.places_of(session)):
        nodes, weights = ([where], None)
        if not isinstance(where, int):
            nodes, weights = data.straight()[where[0]], where[1]
        if k < time_ui.MOST_CURVES:
            values = [shown(float(found.at(x, nodes, weights)[0])) for x in xs]
            series.append({"name": name, "colour": time_ui.colours(paper)[k], "values": values})
        if asked is not None:
            size = float(found.at(asked, nodes, weights)[0])
            said.append(tr("{probe} swings {size}.", probe=name, size=core.with_unit(shown(size), unit, 3)))
            if k < time_ui.MOST_CURVES:
                marks.append((asked, shown(size)))
    low = min([v for v in whole if v > 0] or [1.0])
    for s in series:
        low = min([low] + [v for v in s["values"] if v > 0])
    return (
        {
            "x": xs,
            "x_text": rules.hz_text,
            "x_unit": ("Hz", 1.0),
            "unit": unit,
            "log": True,
            "band": ([low] * len(xs), whole, tr("the most of the whole part")),
            "series": series,
            "line": None,
            "marks": marks,
            "now": asked,
        },
        said,
    )


def has_curve(session):
    """Whether the study a session shows knows how much the part shakes."""
    try:
        study = session.study
        return any(
            rules.shown_kind("", i) == rules.SHAKE for i in simulation.solved_cases(study)
        )
    except Exception:
        return False


class ShakeCurvePanel(panels.ProbePanel):
    """Shake Curve: click points of the part, how far each swings is drawn over the frequency; type a
    frequency to read how far they and the whole part swing there."""

    title = tr("Shake Curve")

    def __init__(self, session):
        self.chart = None
        super().__init__(session)
        self.form.setObjectName("Fission180SimShakeCurve")
        self.form.setWindowTitle(self.title)
        box = self.form.layout()
        self.form.findChildren(QtWidgets.QLabel)[0].setText(
            tr("Click on the part: how far each point swings to each side is drawn over the frequency. "
            "The peaks are its own vibrations: keep motors away from them. The grey area reaches up "
            "to the place that swings the most.")
        )
        self.listing.setMaximumHeight(84)
        asked = session.shake_asked or results_data.swings(session.study).hz
        self.chart = time_ui.CurveChart(curves(session, asked)[0], self.form)
        box.addWidget(self.chart, 1)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel(tr("How far at", about="stands before a field for a frequency")))
        self.asked = NumberBox()
        self.asked.setObjectName("Fission180SimShakeAsked")
        self.asked.setRange(0.0, 1e9)
        self.asked.setDecimals(2)
        self.asked.setSingleStep(5.0)
        self.asked.setSuffix(" Hz")
        self.asked.setKeyboardTracking(False)
        self.asked.setValue(asked)
        self.asked.valueChanged.connect(lambda _v: self.refresh())
        row.addWidget(self.asked, 1)
        layout_items.add_layout(box, row)
        self.answer = QtWidgets.QLabel("")
        self.answer.setObjectName("Fission180SimShakeAnswer")
        self.answer.setWordWrap(True)
        box.addWidget(self.answer)
        self.refresh()

    def refresh(self):
        if self.chart is None:  # (the parent class' constructor)
            return
        session = self.session
        session.shake_asked = float(self.asked.value())
        data, said = curves(session, session.shake_asked)
        self.chart.set_data(data)
        self.answer.setText(tjoin("\n", said[:1]))
        time_ui.fill_listing(self, [text.rstrip(".") for text in said[1:]])

    remove = time_ui.CurvePanel.remove

    def clear(self):
        self.session.clear_points()
        super().clear()


def open_curve(session):
    from . import commands

    if not has_curve(session):
        commands.tell(results_data.NO_SWINGS)
        return None
    if not panels._finish_open():
        return None
    panel = ShakeCurvePanel(session)
    panels.Gui.Control.showDialog(panel)
    log("Shake Curve opened")
    return panel


def curve_picture(session, study, folder, size):
    """[(caption, picture file)] of the report: how far the part swings over the frequency."""
    import os

    try:
        if study is not session.study or not has_curve(session):
            return []
        chart = time_ui.CurveChart(curves(session, None, paper=True)[0], paper=True)
        chart.resize(max(460, int(size[0] * 0.8)), max(250, int(size[1] * 0.5)))
        path = os.path.join(folder, "shake_curve.png")
        chart.grab().save(path)
        chart.deleteLater()
        return [(tr("How far it swings over the frequency (grey: the place that swings the most)"), path)]
    except Exception as exc:
        warn("report: the shake curve left out: %s" % exc)
        return []
