# SPDX-License-Identifier: LGPL-2.1-or-later
"""SIMULATION > CONTACTS > Manual Contacts: two bodies picked in the 3D view and how they act on
each other. The Contact Manager lists the pair with the others; both write the same setting
(simulation.set_contact)."""

import FreeCADGui as Gui

from . import bodies, body_gap, commands, hole_common, log, pickpanel, warn
from . import simulation_core as core
from . import simulation_setup_core as score
from .compat import QtWidgets
from .simulation_panels import ERROR_STYLE, HINT_STYLE, _flush_picks, _Gate, doc_units
from .number_box import NumberBox
from .i18n import tr


class ManualContactPanel(pickpanel.PickPanel):
    """Fusion's Manual Contacts (research 3.6): Contact Type, the two sides, Penetration Type.
    A side is a whole body (a click on any of its faces): the contact acts where they meet."""

    simulation_dialog = True
    title = tr("Manual Contacts")
    icon = "sim_manual_contacts"
    last = None

    def __init__(self, doc, study):
        super().__init__(doc, "Manual Contacts")  # no-tr (the undo step)
        ManualContactPanel.last = self
        self.study = study
        self.picks = [None, None]
        self.spots = {}  # body name -> (object, face) clicked: what lights up
        self.active = 0
        self.names = {b.Name for b in _sim().study_bodies(study)}
        self.form.setObjectName("Fission180SimManualContact")
        from .simulation_dialogs import _contact_combo

        self.kind = _contact_combo("Fission180SimManualContactType", "bonded")
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.layout.addRow(tr("Contact Type"), self.kind)
        self.sides = []
        for index in (0, 1):
            side = hole_common.SelectionField(self, index, tr("Click a body"))
            side.button.setObjectName("Fission180SimManualContactBody%d" % (index + 1))
            self.layout.addRow(tr("Body {number}", number=index + 1), side.widget)
            self.sides.append(side)
        self.friction = NumberBox()
        self.friction.setObjectName("Fission180SimManualContactFriction")
        self.friction.setRange(0.0, 10.0)
        self.friction.setDecimals(2)
        self.friction.setSingleStep(0.05)
        self.layout.addRow(tr("Friction"), self.friction)
        self.penetration = QtWidgets.QComboBox()
        self.penetration.setObjectName("Fission180SimManualContactPenetration")
        for key, title in core.PENETRATION_TYPES:
            self.penetration.addItem(title, key)
        self.penetration.setToolTip(
            tr("Symmetric keeps either body out of the other (the default); Unsymmetric only the "
            "second out of the first (faster)")
        )
        self.layout.addRow(tr("Penetration Type"), self.penetration)
        self.about = QtWidgets.QLabel()
        self.about.setWordWrap(True)
        self.about.setStyleSheet(HINT_STYLE)
        self.layout.addRow(self.about)
        self.finish_layout()
        self.start_picking()
        self._kind_changed()
        self.activate(0)

    def start_picking(self):
        super().start_picking()
        try:
            if self.gate is not None:
                hole_common.remove_gate(self.gate)
            self.gate = _Gate(self)
            Gui.Selection.addSelectionGate(self.gate)
        except Exception as exc:
            warn("%s: selection filter unavailable: %s" % (self.title, exc))

    def _kind_changed(self, *_a):
        try:
            kind = self.kind.currentData()
            self.friction.setEnabled(kind == "separation")
            self.penetration.setEnabled(kind in ("separation", "rough"))
            self.about.setText(core.CONTACT_DESCRIPTIONS.get(kind, ""))
            self.schedule()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    # -- picking ---------------------------------------------------------------------------------
    def allow(self, obj, short):
        body = bodies.body_of(obj) if obj is not None and short else None
        return body is not None and body.Name in self.names

    def picks_changed(self, added, dropped):
        if added:
            obj, short, _point = added[-1]
            if not self.allow(obj, short):
                return False
            body = bodies.body_of(obj)
            if self.picks[1 - self.active] is not None and self.picks[1 - self.active] == body:
                self.picks[1 - self.active] = None  # (the same body cannot be both sides)
            self.picks[self.active] = body
            self.spots[body.Name] = (obj, short)
            if self.picks[1 - self.active] is None:
                self.activate(1 - self.active)
            self._texts()
            return True
        for obj, _short, _point in dropped:
            body = bodies.body_of(obj)
            if body is not None and body in self.picks:
                self.picks[self.picks.index(body)] = None
                self._texts()
                return True
        return False

    def shown(self):
        found = [self.spots.get(b.Name) for b in self.picks if b is not None]
        return [(obj, [short]) for obj, short in filter(None, found)]

    def activate(self, index):
        self.active = index
        for k, side in enumerate(self.sides):
            side.set_active(k == index)

    def clear_field(self, index):
        self.picks[index] = None
        self.activate(index)
        self._texts()
        self._sync()
        self.schedule()

    def _texts(self):
        from .simulation_dialogs import body_title

        for body, side in zip(self.picks, self.sides):
            side.set_text(None if body is None else body_title(body))

    # -- what is asked ---------------------------------------------------------------------------
    def problem(self):
        """Why the contact cannot be made as it stands, or None."""
        a, b = self.picks
        if a is None or b is None:
            return tr("Click the two bodies that meet.")
        return gap_problem(self.study, a, b, self.kind.currentData())

    def _preview(self):
        problem = self.problem()
        waiting = None in self.picks
        self.message.setStyleSheet(HINT_STYLE if waiting or not problem else ERROR_STYLE)
        self.message.setText(problem or "")

    def feature(self):
        return None

    def accept(self):
        if self._closed:
            return True
        _flush_picks(self)
        if not bodies.alive(self.study):
            self.message.setText(tr("The study is gone (undone or deleted)."))
            return False
        try:
            problem = self.problem()
            if problem:
                raise core.SimulationError(problem)
            a, b = self.picks
            kind = self.kind.currentData()
            _sim().set_contact(
                self.study, a, b, kind, self.friction.value(), self.penetration.currentData()
            )
        except Exception as exc:
            if not isinstance(exc, core.SimulationError):
                warn("%s: %s" % (self.title, exc))
            self.message.setStyleSheet(ERROR_STYLE)
            self.message.setText(str(exc))
            return False
        log("contact of %s and %s: %s" % (a.Label, b.Label, core.contact_title(kind)))
        self.finish_ok()
        _refresh()
        return True

    def reject(self):
        done = super().reject()
        _refresh()
        return done


def _sim():
    from . import simulation

    return simulation


def _refresh():
    from . import simulation_ui

    simulation_ui.refresh()


def gap_problem(study, a, b, kind):
    """Why contact `kind` would do nothing between two bodies that stand apart, or None. A
    contact that joins nothing is worse than a refusal: the study would solve without it."""
    settings = _sim().settings(study)
    near, far = float(settings["contact_tolerance"]), float(settings["offset_search"])
    gap = body_gap.distance(*(body_gap.Measured(bodies.global_shape(x)) for x in (a, b)))
    if gap <= near or kind == "no_contact":
        return None
    unit = doc_units(study.Document)["length"]
    say = lambda mm: score.format_quantity(mm, "length", 3, unit)  # noqa: E731
    if kind not in core.GAP_CONTACT_TYPES:
        return (
            tr("{body} and {other} are {gap} apart, so {contact} does nothing between them. Choose Offset Bonded to "
            "glue them across the gap, or raise the Contact Detection Tolerance.", body=a.Label, other=b.Label, gap=say(gap), contact=core.contact_title(kind))
        )
    if gap > far:
        return (
            tr("{body} and {other} are {gap} apart; Offset Bonded reaches {far}. Raise its search distance in "
            "Settings > Contacts.", body=a.Label, other=b.Label, gap=say(gap), far=say(far))
        )
    return None


def open_manual(study):
    from . import simulation_dialogs

    if not commands.finish_open_dialog() or simulation_dialogs._busy(study):
        return None
    if len(_sim().study_bodies(study)) < 2:
        commands.tell(tr("A contact needs two bodies: this study has one."))
        return None
    panel = ManualContactPanel(study.Document, study)
    Gui.Control.showDialog(panel)
    return panel
