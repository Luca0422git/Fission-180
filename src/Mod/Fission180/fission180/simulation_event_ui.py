# SPDX-License-Identifier: LGPL-2.1-or-later
"""LOADS > Drop Test of an Event Simulation: how high, on what, and how long to follow the hit. The
engine (simulation_event.drop_test) makes the speed, the gravity and the floor from it; the rest of an
event's windows are simulation_motion_ui.py's."""

import FreeCADGui as Gui

from . import bodies, commands, log, pickpanel, taskui, warn
from . import simulation_core as core
from . import simulation_dialogs as dialogs
from . import simulation_event as engine
from . import simulation_event_core as event
from . import simulation_motion_ui_core as words
from . import simulation_panels as panels
from .compat import QtCore, QtWidgets
from .i18n import tr

USUAL_HEIGHT = 1000.0  # mm


def _sim():
    from . import simulation

    return simulation


class DropPanel(pickpanel.PickPanel):
    """Drop Test: the height, the floor (a new plate, or a body clicked), the length of the event."""

    simulation_dialog = True
    title = tr("Drop Test")
    icon = "sim_drop_test"
    last = None

    def __init__(self, doc, study):
        super().__init__(doc, self.title)
        DropPanel.last = self
        self.study = study
        self.form.setObjectName("Fission180SimDrop")
        before = engine.drop_of(study)
        opts = _sim().settings(study)
        self.g = float(opts["gravity"]["g"])
        self.units = panels.doc_units(doc)
        self.height = panels._number_field(
            "drop_height", before.get("height") or USUAL_HEIGHT, "length",
            tr("How far the parts fall before they hit the floor. Another unit can be typed with the "
            "number: 1.5 m"), self.units.get("length"),
        )  # fmt: skip
        self.layout.addRow(tr("Height"), self.height)
        self.floor = QtWidgets.QComboBox()
        self.floor.setObjectName("Fission180Sim_drop_floor")
        self.floor.setToolTip(tr("Click a body in the 3D view, or let a stiff plate be made"))
        self.floor.addItem(tr("A new plate under the parts"), "")
        self.all = {
            b.Name: b
            for b in _sim().study_bodies(study)
            if not (before.get("own") and b.Name == before.get("floor"))
        }
        for name, body in self.all.items():
            self.floor.addItem(dialogs.body_title(body), name)
        if not before.get("own"):
            self.floor.setCurrentIndex(max(self.floor.findData(before.get("floor") or ""), 0))
        self.floor.currentIndexChanged.connect(self._changed)
        self.layout.addRow(tr("Floor"), self.floor)
        self.duration = panels._number_field(
            "drop_duration", opts["event_duration"], "time",
            tr("How long the hit is followed, from just before the parts touch the floor. Another unit can be "
            "typed with the number: 2 ms"), "s",
        )  # fmt: skip
        self.layout.addRow(tr("Total Event Duration"), self.duration)
        self.layout.addRow(dialogs._note(words.DROP_NOTE))
        for field in (self.height, self.duration):
            field.textChanged.connect(self._changed)
        self.finish_layout()
        self.start_picking()
        self._changed()

    def values(self):
        """(height mm, the floor's body or None, duration s); SimulationError with what is wrong."""
        height, duration = panels._value(self.height), panels._value(self.duration)
        wrong = event.drop_problem(height) or words.duration_problem(duration)
        floor = self.all.get(self.floor.currentData())
        if not wrong and floor is not None and len(self.all) < 2:
            wrong = event.DROP_NOTHING
        if wrong:
            raise core.SimulationError(wrong)
        return height, floor, duration

    def _changed(self, *_args):
        try:
            self._sync()
            try:
                height, _floor, _duration = self.values()
            except core.SimulationError as exc:
                self._say(str(exc), panels.ERROR_STYLE)
                return
            self._say(words.drop_said(height, self.g), panels.HINT_STYLE)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def _say(self, text, style):
        self.message.setStyleSheet(style)
        self.message.setText(text)

    # -- a body clicked is the floor; the same one again: a new plate
    def allow(self, obj, short):
        body = bodies.body_of(obj) if obj is not None else None
        return body is not None and body.Name in self.all

    def picks_changed(self, added, dropped):
        for obj, short, _point in added:
            if self.allow(obj, short):
                name = bodies.body_of(obj).Name
                again = self.floor.currentData() == name
                self.floor.setCurrentIndex(0 if again else self.floor.findData(name))
                return True
        return False

    def shown(self):
        floor = self.all.get(self.floor.currentData())
        return [(floor, [])] if floor is not None else []

    def _preview(self):
        pass

    def feature(self):
        return None

    def accept(self):
        if self._closed:
            return True
        panels._flush_picks(self)
        if not bodies.alive(self.study):
            self._say(tr("The study is gone (undone or deleted)."), panels.ERROR_STYLE)
            return False
        try:
            height, floor, duration = self.values()
            _sim().set_settings(self.study, {"event_duration": duration})
            made = engine.drop_test(self.study, height, floor)
        except Exception as exc:
            if not isinstance(exc, core.SimulationError):
                warn("%s: %s" % (self.title, exc))
            self._take_back()
            self._say(str(exc), panels.ERROR_STYLE)
            return False
        log("drop test: from %s mm on %s" % (core.fmt(height), made.Label))
        self.finish_ok()
        dialogs._ui().refresh()
        return True

    def _take_back(self):
        """What a refused OK had made already (a floor) goes; the dialog stays, with its undo step."""
        try:
            taskui._end_transaction(self.doc, abort=True)
            self.doc.openTransaction(self.title)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def reject(self):
        done = super().reject()
        dialogs._ui().refresh()
        return done


def open_drop(study):
    if not commands.finish_open_dialog() or dialogs._busy(study):
        return None
    return dialogs._show_panel(DropPanel(study.Document, study))
