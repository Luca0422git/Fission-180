# SPDX-License-Identifier: LGPL-2.1-or-later
"""Step Curve in the RESULTS tab: a study solved step by step (Nonlinear Static Stress, the event
studies) drawn over its steps: the result shown in the legend at points a person clicks, the force
that holds a constraint, or the energies of an event. The slider over the moments is simulation_time_ui.TimeBar; the rules are in
simulation_steps_core.py. Nothing here changes the document."""

import os

from PySide import QtWidgets

from . import log, simulation, warn
from . import simulation_nonlinear_core as nl
from . import simulation_results as results_data
from . import simulation_results_core as core
from . import simulation_results_panels as panels
from . import simulation_steps_core as steps_core
from . import simulation_time_ui as time_ui
from .i18n import tjoin, tr

CHART_MARGINS = (58, 24, 40, 40)  # (the unit stays clear of the topmost number)
AT_POINTS = ""  # what the curve shows: the result of the legend, or else a constraint's name
NOT_STEPPED = tr("This study has no steps to draw: solve a Nonlinear Static Stress study first.")


def _axis(kind, rows, now):
    return {
        "x": [r["seconds"] for r in rows],
        "x_text": steps_core.x_text(kind, rows),
        "x_unit": steps_core.x_unit(kind, rows),
        "band": None,
        "series": [],
        "line": None,
        "marks": [],
        "now": rows[now]["seconds"] if now is not None and now < len(rows) else None,
    }


def energy_curve(study, now=None, paper=False):
    """(chart data, [sentence]) of the energies of an event over the time."""
    kind, done = results_data.kind_of(study), simulation.summary(study)
    data = dict(_axis(kind, done["moments"], now), unit="mJ")
    data["x"] = steps_core.energy_times(done)
    data["series"] = [
        {"name": n, "colour": colour, "values": values}
        for (n, values), colour in zip(steps_core.energy_lines(done), time_ui.colours(paper))
    ]
    return data, [steps_core.energy_said(done)]


def reaction_curve(study, name, now=None, paper=False):
    """(chart data, [sentence]) of the force at a constraint over the steps."""
    kind, done = results_data.kind_of(study), simulation.summary(study)
    unit, per = results_data.force_unit(study.Document)
    rows = done["moments"]
    data = dict(_axis(kind, rows, now), unit=unit)
    data["x"] = [t for t, _f in steps_core.reaction_rows(done, name)]
    found = [[v / per for v in part] for part in steps_core.reaction_over(done, name)]
    data["series"] = [
        {"name": n, "colour": colour, "values": values}
        for (n, values), colour in zip(steps_core.reaction_lines(found), time_ui.colours(paper))
    ]
    size, when = steps_core.highest_force(done, name)
    return data, [steps_core.curve_highest(tr("The most"), [when], [size / per], unit, kind, rows)]


def result_curve(study, result, unit, session=None, now=None, paper=False):
    """(chart data, [sentence]) of a result over the steps: the whole part, and the probes of `session`
    when it is given."""
    import numpy as np

    kind = results_data.kind_of(study)
    rows = simulation.summary(study)["moments"]
    _times, fields = results_data.history(study, None, result)
    known = fields[:, np.isfinite(fields).all(axis=0)]  # (a rubber has no safety factor)
    data = dict(_axis(kind, rows, now), unit=unit)
    shown = lambda values: [core.convert(v, unit) for v in values]  # noqa: E731
    if not known.shape[1]:
        return data, [tr("The part has no {result}.", result=core.result_name(result))]
    lows, highs = shown(known.min(axis=1).tolist()), shown(known.max(axis=1).tolist())
    data["band"] = (lows, highs, tr("whole part"))
    if session is not None:
        for k, (name, where) in enumerate(time_ui.places_of(session)[: time_ui.MOST_CURVES]):
            values = results_data.history_at(study, session.data, where, result)
            if all(np.isfinite(values)):
                colour = time_ui.colours(paper)[k]
                data["series"].append({"name": name, "colour": colour, "values": shown(values)})
    most = steps_core.curve_highest(
        tr("The most of the whole part"), data["x"], highs, unit, kind, rows
    )
    return data, [most]


def _chart(data, parent=None, paper=False):
    chart = time_ui.CurveChart(data, parent, paper=paper)
    _room(chart, data)
    return chart


def _room(chart, data):
    """Room at the right for the longest name of a line (each is written at its line's end)."""
    names = [row["name"] for row in data["series"]]
    long = max((chart.fontMetrics().horizontalAdvance(n) for n in names), default=0)
    left, top, right, bottom = CHART_MARGINS
    chart.MARGINS = (left, top, min(max(right, long + 10), 100), bottom)


def curves(session, paper=False):
    """(chart data, [sentence]) of what a session's Step Curve shows."""
    study = session.study
    now = None if paper else time_ui.shown_number(session)
    if session.step_shown == steps_core.ENERGY:
        return energy_curve(study, now, paper)
    if session.step_shown in steps_core.reaction_names(simulation.summary(study)):
        return reaction_curve(study, session.step_shown, now, paper)
    return result_curve(study, session.result, session.unit(), session, now, paper)


class StepCurvePanel(panels.ProbePanel):
    """Step Curve: click points of the part, the result shown in the legend is drawn over the steps; or
    choose a constraint to see the force that holds it."""

    title = tr("Step Curve")

    def __init__(self, session):
        self.chart = None
        super().__init__(session)
        self.form.setObjectName("Fission180SimStepCurve")
        self.form.setWindowTitle(self.title)
        box = self.form.layout()
        self.hint = self.form.findChildren(QtWidgets.QLabel)[0]
        self.what = QtWidgets.QComboBox()
        self.what.setObjectName("Fission180SimStepCurveShows")
        self.what.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.what.setMinimumContentsLength(14)
        self.what.addItem("", AT_POINTS)
        for name in steps_core.reaction_names(simulation.summary(session.study)):
            self.what.addItem(tr("Force of {constraint}", constraint=name), name)
        if steps_core.energy_rows(simulation.summary(session.study)):
            self.what.addItem(tr("Energy"), steps_core.ENERGY)
        self.what.setCurrentIndex(max(self.what.findData(session.step_shown), 0))
        self.what.currentIndexChanged.connect(self._chosen)
        box.insertWidget(0, self.what)
        self.listing.setMaximumHeight(84)
        self.chart = _chart(curves(session)[0], self.form)
        box.addWidget(self.chart, 1)
        self.answer = QtWidgets.QLabel("")
        self.answer.setObjectName("Fission180SimStepCurveAnswer")
        self.answer.setWordWrap(True)
        box.addWidget(self.answer)
        self.refresh()

    def _chosen(self, *_args):
        try:
            self.session.step_shown = self.what.currentData()
            self.refresh()
        except Exception as exc:
            warn("Step Curve: %s" % exc)

    def refresh(self):
        if self.chart is None:  # (the parent class' constructor)
            return
        session = self.session
        at_points = session.step_shown == AT_POINTS
        self.what.setItemText(0, core.result_name(session.result))
        self.hint.setText(
            tr("Click on the part: the result chosen in the legend is drawn over the time at each point. "
            "The grey area is the whole part, from its lowest to its highest value.")
            if at_points and session.kind == nl.EVENT
            else tr("Click on the part: the result chosen in the legend is drawn over the steps at each point. "
            "The grey area is the whole part, from its lowest to its highest value.")
            if at_points
            else (
                steps_core.ENERGY_NOTE
                if session.step_shown == steps_core.ENERGY
                else tr("The force with which this constraint holds or moves the part. One line when it acts along one "
                "axis, else its size and its shares along X, Y and Z.")
            )
        )
        data, said = curves(session)
        _room(self.chart, data)
        self.chart.set_data(data)
        self.answer.setText(tjoin("\n", said))
        for widget in (self.listing, self.remove_button, self.clear_button):
            widget.setVisible(at_points)
        if at_points:
            now, unit = time_ui.shown_number(session), session.unit()
            texts = []
            for name, where in time_ui.places_of(session):
                value = results_data.history_at(session.study, session.data, where, session.result)[
                    now
                ]
                texts.append("%s: %s" % (name, core.with_unit(core.convert(value, unit), unit)))
            time_ui.fill_listing(self, texts)

    remove = time_ui.CurvePanel.remove

    def clear(self):
        self.session.clear_points()
        super().clear()


def open_curve(session):
    from . import commands

    if not time_ui.rows_of(session):
        commands.tell(NOT_STEPPED)
        return None
    if not panels._finish_open():
        return None
    panel = StepCurvePanel(session)
    panels.Gui.Control.showDialog(panel)
    log("Step Curve opened")
    return panel


def curve_picture(session, study, folder, size):
    """[(caption, picture file)] of the report: the largest movement over the steps, and the force at
    every constraint (three at most)."""
    out = []
    try:
        own = study is session.study
        done = simulation.summary(study)
        event = results_data.kind_of(study) == nl.EVENT
        unit = session.unit("displacement")
        rows = [
            (
                tr("How far the part moves over the time (grey: from the place that moves least to the one "
                "that moves most)")
                if event
                else tr("How far the part moves over the steps (grey: from the place that moves least to the one "
                "that moves most)"),
                result_curve(study, "displacement", unit, session if own else None, None, True)[0],
            )
        ]
        for name in steps_core.reaction_names(done)[:3]:
            rows.append(
                (
                    tr("The force of {constraint} over the time", constraint=name)
                    if event
                    else tr("The force of {constraint} over the steps", constraint=name),
                    reaction_curve(study, name, None, True)[0],
                )
            )
        if steps_core.energy_rows(done):
            rows.append((tr("The energies over the time"), energy_curve(study, None, True)[0]))
        for k, (caption, data) in enumerate(rows):
            chart = _chart(data, paper=True)
            chart.resize(max(460, int(size[0] * 0.8)), max(250, int(size[1] * 0.5)))
            path = os.path.join(folder, "steps%d.png" % k)
            chart.grab().save(path)
            chart.deleteLater()
            out.append((caption, path))
    except Exception as exc:
        warn("report: the curves over the steps left out: %s" % exc)
    return out
