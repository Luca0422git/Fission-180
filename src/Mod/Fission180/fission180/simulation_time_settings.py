# SPDX-License-Identifier: LGPL-2.1-or-later
"""Study Settings of a Thermal study: Heat over Time (on or off, the start temperature, how long, how
many moments). The rules are in simulation_time_core.py."""

from PySide import QtWidgets

from . import simulation_core as core
from . import simulation_results_core as rcore
from . import simulation_time_core as time_core
from .i18n import tr


class TimeRows:
    """The rows in a form; values() gives the settings."""

    def __init__(self, form, base, heat_unit="°C"):
        from .simulation_dialogs import _note, _spin

        self.base, self.heat_unit = base, heat_unit
        self.on = QtWidgets.QCheckBox(tr("Heat over Time"))
        self.on.setObjectName("Fission180SimOverTime")
        self.on.setChecked(bool(base["over_time"]))
        self.on.setToolTip(
            tr("Off: the temperatures after a very long time. On: how they change from the start on, "
            "with a time slider and a curve in the results (solves many times longer)")
        )
        form.addRow(self.on)
        self.start = _spin(
            "Fission180SimStartTemperature",
            rcore.convert(core.ABSOLUTE_ZERO, heat_unit),
            1e5,
            rcore.convert(base["start_temperature"], heat_unit),
            1,
            " " + heat_unit,
            5.0,
            tr("The whole model has this temperature when the time starts"),
        )
        self._start_shown = self.start.value()
        form.addRow(tr("Start Temperature"), self.start)
        name, size = time_core.unit_for(base["duration"])
        self.duration = _spin(
            "Fission180SimDuration",
            time_core.SHORTEST,
            time_core.LONGEST,
            base["duration"] / size,
            2,
            "",
            1.0,
            tr("How long to follow the temperatures"),
        )
        self.unit = QtWidgets.QComboBox()
        self.unit.setObjectName("Fission180SimDurationUnit")
        for text, seconds in time_core.UNITS:
            self.unit.addItem(text, seconds)
        self.unit.setCurrentIndex(self.unit.findText(name))
        self._duration_shown = (self.duration.value(), size)
        row = QtWidgets.QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.duration, 1)
        row.addWidget(self.unit)
        self._holder = QtWidgets.QWidget()
        self._holder.setLayout(row)
        form.addRow(tr("Duration"), self._holder)
        self.moments = _spin(
            "Fission180SimMoments",
            time_core.LEAST_MOMENTS,
            time_core.MOST_MOMENTS,
            base["moments"],
            0,
            "",
            1.0,
            tr("At how many times, evenly spread over the duration, the temperatures are kept: more "
            "make the curve finer and the file larger"),
        )
        form.addRow(tr("Number of Moments"), self.moments)
        self.note = _note(
            tr("Fusion's Thermal study has no time: this is Fission 180's own.")
        )
        form.addRow(self.note)
        self.on.toggled.connect(self._toggled)
        self._toggled(self.on.isChecked())

    def follow(self, limits):
        """The sentence on what the study leaves out (a label) says what counts for the choice."""
        steady = limits.text()
        self.on.toggled.connect(lambda on: limits.setText(time_core.LIMITS if on else steady))
        if self.on.isChecked():
            limits.setText(time_core.LIMITS)

    def _toggled(self, on):
        for widget in (self.start, self.duration, self.unit, self.moments):
            widget.setEnabled(bool(on))

    def values(self):
        out = {"over_time": bool(self.on.isChecked()), "moments": int(self.moments.value())}
        if self.start.value() != self._start_shown:
            out["start_temperature"] = rcore.to_base(self.start.value(), self.heat_unit)
        now = (self.duration.value(), self.unit.currentData())
        if now != self._duration_shown:  # (else exactly as it was)
            out["duration"] = now[0] * now[1]
        return out
