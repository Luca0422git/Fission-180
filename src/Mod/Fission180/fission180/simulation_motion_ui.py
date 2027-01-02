# SPDX-License-Identifier: LGPL-2.1-or-later
"""The windows of Quasi-Static Event Simulation, most of them Event Simulation's too: Rigid Bodies,
Prescribed Translation and Rotation, the speeds a body starts with, Global Contacts, the Contact Manager's
pairs, and the rows of Study Settings. The words and rules without a window are in
simulation_motion_ui_core.py and simulation_motion_core.py, the engine is simulation_motion.py.

An event study's own additions hook in here: HOOKS["linear_velocity"](panel) adds rows to that dialog.
"""

import FreeCADGui as Gui

from . import bodies, commands, log, pickpanel, warn
from . import simulation_core as core
from . import simulation_dialogs as dialogs
from . import simulation_extras as extras
from . import simulation_extras_ui as extras_ui
from . import simulation_motion as engine
from . import simulation_motion_core as motion
from . import simulation_motion_ui_core as words
from . import simulation_panels as panels
from . import simulation_steps_settings as step_rows
from .compat import QtCore, QtWidgets
from .number_box import NumberBox
from .i18n import tfmt, tr

HOOKS = {}  # kind of item -> function(panel), called when its dialog has its rows
_BODY = ("body", tr("Rigid Bodies"), tr("Click a rigid body"))
_START = ("body", tr("Bodies"), tr("Click the bodies that start with it"))
_AXIS = ("axis", tr("About"), tr("Click an edge or a round face"))


def _sim():
    from . import simulation

    return simulation


def _kind(study):
    return _sim().study_data(study)["type"]


# -- constraints and loads on rigid bodies ---------------------------------------------------------
def on_rigid(study, category, kind, picks):
    """(what is wrong, what to know) of a Structural Constraint on these picks: a rigid body is held
    whole. ("", "") in the other studies."""
    if category != "constraint" or not motion.moving(_kind(study)):
        return "", ""
    rigid = engine.rigid_names(study)
    found = {}
    for obj, _sub in picks:
        body = bodies.body_of(obj) or obj
        found[body.Name] = body
    stiff = [b for n, b in found.items() if n in rigid]
    if not stiff:
        return "", ""
    title = core.kind_info(category, kind)["title"]
    if len(stiff) < len(found):
        return engine.BOTH % title, ""
    if kind != "fixed":
        return engine.NOT_FACES % title, ""
    return "", words.picked_whole(category, kind, [dialogs.body_title(b) for b in stiff])


# -- Prescribed Translation, Prescribed Rotation, starting speeds -----------------------------------
class MotionPanel(extras_ui.ExtraPanel):
    """The dialog of one of the four, new or Edit."""

    BOXES = {
        "prescribed_translation": [
            ("to", tr("Objects"), tr("Click faces, edges, corners or a rigid body"))
        ],
        "prescribed_rotation": [_BODY, _AXIS],
        "linear_velocity": [_START],
        "angular_velocity": [_START, _AXIS],
    }
    NOTES = {
        "prescribed_translation": tr("How far, or how fast, what you pick goes from where it is now. An axis that is on "
        "with 0 holds it there; an axis that is off leaves it free."),
        "prescribed_rotation": tr("The bodies turn about the axis by the right-hand rule: a value below 0 "
        "turns them the other way."),
        "linear_velocity": tr("The bodies have this speed when the event starts; nothing keeps it up."),
        "angular_velocity": tr("The bodies turn this fast when the event starts; nothing keeps it up."),
    }

    def __init__(self, doc, study, category, kind, item=None, initial=()):
        self.study_kind = _kind(study)
        self.rigid = set(engine.rigid_names(study))
        self.curve = None
        self.kept_axis = None  # (point, direction) of an axis picked before, in Edit
        super().__init__(doc, study, category, kind, item=item, initial=initial)

    def _roles_of(self, item):
        return [self.boxes[0][0]] * len(_sim()._picks(item.References))

    # -- the rows
    def _build_prescribed_translation(self):
        if not self.editing:  # (what is not typed is held: a part left free by mistake flies off)
            self.opts.update(x=0.0, y=0.0, z=0.0)
        self._box("to")
        self.whole = panels._toggle(
            "whole",
            tr("Body Selection"),
            False,
            tr("Pick whole bodies; a rigid body is always taken whole"),
        )
        self.whole.toggled.connect(lambda _on: self._sync())
        self.layout.addRow(self.whole)
        self._by_row(tr("Moves by"), ((tr("Displacement"), "displacement"), (tr("Velocity"), "velocity")))
        self.axes = {}
        for axis in "xyz":
            value = self.opts[axis]
            self.axes[axis] = self._axis_row(axis, value)
        self._curve_row()

    def _axis_row(self, axis, value):
        line = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(line)
        row.setContentsMargins(0, 0, 0, 0)
        on = panels._toggle(
            "on_" + axis, axis.upper(), value is not None,
            tr("On: moved by this value (0 holds it). Off: free along {axis}", axis=axis.upper()),
        )  # fmt: skip
        family = self._family()
        field = panels._number_field(axis, value or 0.0, family, "", self.units.get(family))
        field.setEnabled(value is not None)
        field.editingFinished.connect(self.schedule)
        on.toggled.connect(field.setEnabled)
        on.toggled.connect(lambda _on: self.schedule())
        row.addWidget(on)
        row.addWidget(field, 1)
        self.layout.addRow(tr("Along {axis}", axis=axis.upper()), line)
        self.fields[axis] = field
        return on

    def _build_prescribed_rotation(self):
        self._box("body")
        self._by_row(tr("Turns by"), ((tr("Angle"), "angle"), (tr("Rotational Velocity"), "velocity")))
        self._number(
            "angle", tr("Angle"), self.opts["angle"], "angle", tr("How far it has turned at the end")
        )
        self._number(
            "velocity", tr("Rotational Velocity"), self.opts["velocity"], "angular velocity",  # no-tr
            tr("rad/s, rpm or deg/s: 3000 rpm"),
        )  # fmt: skip
        self._axis_rows()
        self._curve_row()

    def _build_linear_velocity(self):
        self._box("body")
        for axis, value in zip("xyz", self.opts["vector"]):
            self._number("v" + axis, tr("Velocity {axis}", axis=axis.upper()), value, "speed")
        self._hook()

    def _build_angular_velocity(self):
        self._box("body")
        self._number(
            "velocity", tr("Velocity"), self.opts["velocity"], "angular velocity",  # no-tr
            tr("rad/s, rpm or deg/s: 3000 rpm"),
        )  # fmt: skip
        self._axis_rows()
        self._hook()

    def _hook(self):
        if self.kind in HOOKS:
            HOOKS[self.kind](self)

    def _by_row(self, title, rows):
        self._choice("by", title, rows, self.opts["by"])
        if self.study_kind != motion.EVENT:
            box = self.fields["by"]
            at = box.findData("velocity")
            box.model().item(at).setEnabled(False)
            box.setItemData(at, words.ONLY_EVENT, QtCore.Qt.ToolTipRole)
            box.setToolTip(words.ONLY_EVENT)

    def _axis_rows(self):
        choice = words.axis_choice(self.opts) if self.editing else "z"
        if choice == "pick":
            self.kept_axis = (self.opts["point"], self.opts["axis"])
        self._choice(
            "axis", tr("Axis"), words.AXES + (words.PICKED,), choice,
            tr("Through the middle of the bodies, or an edge or the axis of a round face you click"),
        )  # fmt: skip
        self._box("axis")

    def _curve_row(self):
        from . import simulation_nonlinear as steps

        points = steps.item_curve(self.item) if self.editing else None
        self.curve = step_rows.CurveRows(self.layout, points, self._look(), self.schedule)

    def _look(self):
        how = self.fields["by"].currentData()
        return words.curve_form(self.study_kind, engine.end_of(self.study), how)

    def _family(self):
        return "speed" if self.fields["by"].currentData() == "velocity" else "length"

    def _show_rows(self):
        super()._show_rows()
        fields = self.fields
        if "axis" in fields:
            picked = fields["axis"].currentData() == "pick"
            self._show(("pick", "axis"), picked)
            if self.kept_axis is not None:
                self.selects["axis"].empty = tr("As it was (click another edge or round face)")
        if self.kind == "prescribed_rotation":
            by = fields["by"].currentData()
            self._show("angle", by == "angle")
            self._show("velocity", by == "velocity")
        if self.kind == "prescribed_translation":
            family = self._family()
            for axis in "xyz":
                if fields[axis].property("family") != family:
                    try:
                        value = panels._value(fields[axis])
                    except core.SimulationError:  # (half typed)
                        value = 0.0
                    fields[axis].setProperty("family", family)
                    fields[axis].setProperty("shown", self.units.get(family) or "")
                    panels._put(fields[axis], value)

    def _changed(self, *args):
        super()._changed(*args)
        try:
            if self.curve is not None:
                self.curve.set_look(self._look())
            box = self.fields.get("axis")
            if box is not None:
                self.activate("axis" if box.currentData() == "pick" else self.boxes[0][0])
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    # -- picking
    def allow(self, obj, short):
        if obj is not None and not short:  # (a body taken whole lights up whole)
            return any(
                (body, "") == (obj, sub) for rows in self.picks.values() for body, sub in rows
            )
        return super().allow(obj, short)

    def _fits(self, role, obj, short):
        if role == "axis":
            try:
                return extras.element_axis(obj.Shape.getElement(short)) is not None
            except Exception:
                return False
        return not short or super()._fits(role, obj, short)

    def _pick_of(self, role, obj, short):
        if role == "to":
            body = bodies.body_of(obj)
            if body is not None and (body.Name in self.rigid or self.whole.isChecked()):
                return body, ""
        return super()._pick_of(role, obj, short)

    def _axis_picked(self):
        """(point, direction) of the axis clicked; in Edit the one it had."""
        if self.picks.get("axis"):
            return extras.element_axis(extras.pick_element(*self.picks["axis"][0]))
        return self.kept_axis

    def _waiting(self):
        out = [self.boxes[0]] if not self.picks[self.boxes[0][0]] else []
        box = self.fields.get("axis")
        if box is not None and box.currentData() == "pick" and self._axis_picked() is None:
            out.append(_AXIS)
        return out

    # -- reading
    def refs_and_roles(self):
        return list(self.picks[self.boxes[0][0]]), None

    def read_options(self):
        opts, fields = dict(self.opts), self.fields
        try:
            if "by" in fields:
                opts["by"] = fields["by"].currentData()
            if self.kind == "prescribed_translation":
                for axis in "xyz":
                    on = self.axes[axis].isChecked()
                    opts[axis] = panels._value(fields[axis]) if on else None
            if self.kind == "linear_velocity":
                opts["vector"] = [panels._value(fields["v" + a]) for a in "xyz"]
            if self.kind == "prescribed_rotation":
                used = "angle" if opts["by"] == "angle" else "velocity"
                opts[used] = panels._value(fields[used])
            if self.kind == "angular_velocity":
                opts["velocity"] = panels._value(fields["velocity"])
            if "axis" in fields:
                opts.update(words.axis_of(fields["axis"].currentData(), self._axis_picked()) or {})
        except core.SimulationError as exc:
            return opts, str(exc)
        return core.options(self.category, self.kind, opts), None

    def problems(self, opts):
        found = super().problems(opts)
        on = {b.Name: b for b, _s in self.picks[self.boxes[0][0]]}
        soft = [b for n, b in on.items() if n not in self.rigid]
        if self.kind == "prescribed_rotation" and soft:
            some = words.SOFT % dialogs.body_title(soft[0])
            found.append(some if self.rigid else words.NO_RIGID)
        if self.kind == "prescribed_translation" and soft and len(soft) < len(on):
            found.append(engine.BOTH % self.title)
        if self._waiting():
            found.append(tfmt("{title}: {what}.", title=_AXIS[1], what=core.after_colon(_AXIS[2])))
        wrong = self.curve.read()[1] if self.curve is not None else ""
        return found + [wrong] * bool(wrong)

    def _result(self, _opts):
        on = {b.Name: b for b, _s in self.picks[self.boxes[0][0]]}
        if self.kind != "prescribed_translation" or not on or not set(on) <= self.rigid:
            return ""
        return words.picked_whole(
            self.category, self.kind, [dialogs.body_title(b) for b in on.values()]
        )

    def _keep(self):
        if self.curve is not None:
            step_rows.keep_curve(self.made, self.curve.read()[0])


def open_item(study, category, kind, item=None):
    """The dialog of a Prescribed Translation or Rotation or a starting speed (Edit with `item`)."""
    doc = study.Document
    initial = panels._initial_picks(doc) if item is None else ()
    if not commands.finish_open_dialog() or dialogs._busy(study):
        return None
    try:
        panel = MotionPanel(doc, study, category, kind, item=item, initial=initial)
    except Exception as exc:
        warn("%s: %s" % (kind, exc))
        return None
    Gui.Control.showDialog(panel)
    return panel


# -- Rigid Bodies ----------------------------------------------------------------------------------
class RigidPanel(pickpanel.PickPanel):
    """Which bodies of the study do not bend: ticked in the list, or clicked in the 3D view."""

    simulation_dialog = True
    title = tr("Rigid Bodies")
    icon = "sim_rigid_bodies"
    last = None

    def __init__(self, doc, study):
        super().__init__(doc, self.title)
        RigidPanel.last = self
        self.study = study
        self.form.setObjectName("Fission180SimRigid")
        self.all = {b.Name: b for b in _sim().study_bodies(study)}
        chosen = engine.rigid_names(study)
        self.list = QtWidgets.QListWidget()
        self.list.setObjectName("Fission180SimRigidList")
        self.list.setMinimumHeight(120)
        for name, body in self.all.items():
            row = QtWidgets.QListWidgetItem(dialogs.body_title(body), self.list)
            row.setData(QtCore.Qt.UserRole, name)
            row.setFlags(row.flags() | QtCore.Qt.ItemIsUserCheckable)
            row.setCheckState(QtCore.Qt.Checked if name in chosen else QtCore.Qt.Unchecked)
        self.list.itemChanged.connect(self._ticked)
        self.layout.addRow(self.list)
        self.layout.addRow(dialogs._note(words.RIGID_NOTE))
        self.finish_layout()
        self.start_picking()
        self._ticked()

    def _rows(self):
        return [self.list.item(k) for k in range(self.list.count())]

    def chosen(self):
        """The bodies ticked."""
        names = [
            r.data(QtCore.Qt.UserRole) for r in self._rows() if r.checkState() == QtCore.Qt.Checked
        ]
        return [self.all[n] for n in names if bodies.alive(self.all[n])]

    def _ticked(self, *_args):
        try:
            self._sync()
            count = len(self.chosen())
            self.message.setStyleSheet(panels.HINT_STYLE)
            self.message.setText(
                tr("Click the bodies that do not bend.") if not count else tr("{count} rigid.", count=count)
            )
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def allow(self, obj, short):
        body = bodies.body_of(obj) if obj is not None else None
        return body is not None and body.Name in self.all

    def picks_changed(self, added, dropped):
        clicked = {}
        for obj, short, _point in added:
            if self.allow(obj, short):
                body = bodies.body_of(obj)
                clicked[body.Name] = body
        for row in self._rows():
            if row.data(QtCore.Qt.UserRole) in clicked:
                on = row.checkState() == QtCore.Qt.Checked
                row.setCheckState(QtCore.Qt.Unchecked if on else QtCore.Qt.Checked)
        return bool(clicked)

    def shown(self):
        return [(body, []) for body in self.chosen()]

    def _preview(self):
        pass

    def feature(self):
        return None

    def accept(self):
        if self._closed:
            return True
        panels._flush_picks(self)
        if not bodies.alive(self.study):
            self.message.setText(tr("The study is gone (undone or deleted)."))
            return False
        try:
            chosen = self.chosen()
            engine.set_rigid(self.study, chosen)
        except Exception as exc:
            if not isinstance(exc, core.SimulationError):
                warn("%s: %s" % (self.title, exc))
            self.message.setStyleSheet(panels.ERROR_STYLE)
            self.message.setText(str(exc))
            return False
        log("rigid bodies: %s" % (", ".join(b.Label for b in chosen) or "none"))
        self.finish_ok()
        dialogs._ui().refresh()
        return True

    def reject(self):
        done = super().reject()
        dialogs._ui().refresh()
        return done


def open_rigid(study):
    if not commands.finish_open_dialog() or dialogs._busy(study):
        return None
    return dialogs._show_panel(RigidPanel(study.Document, study))


# -- contacts --------------------------------------------------------------------------------------
def _friction(name, value, tip=""):
    box = NumberBox()
    box.setObjectName(name)
    box.setRange(0.0, 10.0)
    box.setDecimals(2)
    box.setSingleStep(0.05)
    box.setValue(value)
    box.setToolTip(tip or tr("How much the faces resist sliding while they press (0: none)"))
    return box


def _table(name, headers, rows):
    table = QtWidgets.QTableWidget(len(rows), len(headers))
    table.setObjectName(name)
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            table.setItem(r, c, QtWidgets.QTableWidgetItem(text))
    return table


class GlobalContactsPanel(dialogs._SimPanel):
    """CONTACTS > Automatic Contacts of an event study: one friction for all, and who can meet whom."""

    title = tr("Global Contacts")
    icon = "sim_contacts"
    last = None

    def __init__(self, doc, study):
        super().__init__(doc, self.title)
        GlobalContactsPanel.last = self
        self.study = study
        self.form.setObjectName("Fission180SimGlobalContacts")
        self.friction = _friction("Fission180SimGlobalFriction", _sim().settings(study)["friction"])
        self.friction.valueChanged.connect(self._fill)
        self.layout.addRow(tr("Friction"), self.friction)
        self.pairs = engine.pairs(study)
        self.table = _table(
            "Fission180SimGlobalContactsTable", [tr("Body 1"), tr("Body 2"), tr("Contact"), tr("Friction")],
            [(dialogs.body_title(a), dialogs.body_title(b), "", "") for a, b, _o in self.pairs],
        )  # fmt: skip
        self.table.setMinimumHeight(120)
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.layout.addRow(self.table)
        self.layout.addRow(dialogs._note(words.CONTACTS_NOTE))
        self.finish_layout()
        self.own = (_sim().study_data(study).get("contacts")) or {}
        self._fill()

    def _fill(self, *_args):
        try:
            for row, (a, b, opts) in enumerate(self.pairs):
                own = self.own.get(core.contact_key(a.Name, b.Name)) or {}
                if opts["type"] == "separation" and own.get("type") != "separation":
                    opts = dict(opts, friction=self.friction.value())
                for col, text in enumerate(words.pair_text(opts)):
                    self.table.item(row, 2 + col).setText(text)
        except Exception as exc:
            warn("global contacts: %s" % exc)

    def apply(self):
        if not bodies.alive(self.study):
            return tr("The study is gone (undone or deleted).")
        _sim().set_settings(self.study, {"friction": float(self.friction.value())})
        return None


class PairManager(dialogs.ContactManager):
    """The Contact Manager of an event study: every two bodies, and what they do when they meet."""

    last = None

    def __init__(self, study):
        QtWidgets.QDialog.__init__(self, Gui.getMainWindow())
        PairManager.last = dialogs.ContactManager.last = self
        self.study = study
        self.setObjectName("Fission180SimContactManager")
        self.setWindowTitle(tr("Contact Manager"))
        layout = QtWidgets.QVBoxLayout(self)
        self.pairs = [(a, b, 0.0) for a, b, _opts in engine.pairs(study)]
        saved = _sim().study_data(study).get("contacts") or {}
        self.common = _sim().settings(study)["friction"]
        touch = {frozenset((a.Name, b.Name)) for a, b, _k in _sim()._contact_data(study)[0]}
        self.table = _table(
            "Fission180SimContactManagerTable", [tr("Body 1"), tr("Body 2"), tr("Contact"), tr("Friction")],
            [(dialogs.body_title(a), dialogs.body_title(b)) for a, b, _g in self.pairs],
        )  # fmt: skip
        self.kinds, self.frictions, self.start = [], [], []
        for row, (a, b, _gap) in enumerate(self.pairs):
            own = saved.get(core.contact_key(a.Name, b.Name)) or {}
            near = frozenset((a.Name, b.Name)) in touch
            self._row(row, own, near)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table)
        note = words.MANAGER_NOTE if self.pairs else tr("This study has one body: nothing to meet.")
        layout.addWidget(dialogs._note(note))
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(self._ok)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(560, 300)

    def _row(self, row, own, near):
        kind = QtWidgets.QComboBox()
        kind.setObjectName("Fission180SimContactManagerType%d" % row)
        for key, title in words.PAIR_TYPES:
            kind.addItem(title, key)
        if not near:
            at = kind.findData("bonded")
            kind.model().item(at).setEnabled(False)
            kind.setItemData(at, words.NOT_TOUCHING, QtCore.Qt.ToolTipRole)
        chosen = own.get("type")
        if chosen == "bonded" and not near:
            chosen = None
        kind.setCurrentIndex(max(kind.findData(chosen), 0))
        value = own.get("friction") if chosen == "separation" else None
        friction = _friction(
            "Fission180SimContactManagerFriction%d" % row, self.common if value is None else value
        )
        self.kinds.append(kind)
        self.frictions.append(friction)
        self.start.append((kind.currentData(), friction.value()))
        self.table.setCellWidget(row, 2, kind)
        self.table.setCellWidget(row, 3, friction)
        kind.currentIndexChanged.connect(lambda _i, r=row: self._kind_changed(r))
        self._kind_changed(row)

    def _kind_changed(self, row):
        try:
            key = self.kinds[row].currentData()
            self.frictions[row].setEnabled(key == "separation")
            if key is None:
                self.frictions[row].setValue(self.common)
        except Exception as exc:
            warn("contact manager: %s" % exc)

    def changes(self):
        out = []
        for row, (a, b, _gap) in enumerate(self.pairs):
            key, friction = self.kinds[row].currentData(), float(self.frictions[row].value())
            was, was_friction = self.start[row]
            if key != was or (key == "separation" and abs(friction - was_friction) > 1e-12):
                out.append((a, b, key, friction if key == "separation" else None, None))
        return out


# -- Study Settings --------------------------------------------------------------------------------
class MotionRows:
    """Study Settings > General of the event studies: how many moments are kept, and in Event Simulation
    how long it takes and its damping. changed(problem) is called when what is wrong with it changes.
    """

    def __init__(self, form, kind, base, changed):
        self.kind, self.base, self._changed = kind, base, changed
        self.duration = self.damping = None
        if kind == motion.QUASI:
            self.count = dialogs._spin(
                "Fission180SimStepIntervals", 1, 100, base["step_intervals"], 0,
                tip=tr("At how many moments of each step the results are kept. The study has as many steps "
                "as its longest Multiplier Curve"),
            )  # fmt: skip
            form.addRow(tr("Number of Result Intervals per Step"), self.count)
        else:
            self._event_rows(form)
        self.wrong = dialogs._note("", dialogs.ERROR_STYLE, tall=True)
        self.wrong.setObjectName("Fission180SimEventProblem")
        form.addRow(self.wrong)
        self._follow()

    def _event_rows(self, form):
        base = self.base
        self.duration = panels._number_field(
            "event_duration", base["event_duration"], "time",
            tr("How long the event is followed. Another unit can be typed with the number: 2 ms"), "s",
        )  # fmt: skip
        self.duration.textChanged.connect(self._follow)
        form.addRow(tr("Total Event Duration"), self.duration)
        self.count = dialogs._spin(
            "Fission180SimEventIntervals", 1, 100, base["event_intervals"], 0,
            tip=tr("At how many moments, evenly spread over the event, the results are kept"),
        )  # fmt: skip
        form.addRow(tr("Number of Result Intervals"), self.count)
        self.damping = QtWidgets.QCheckBox(tr("Rayleigh Damping"))
        self.damping.setObjectName("Fission180SimRayleigh")
        self.damping.setChecked(bool(base["rayleigh"]))
        self.damping.setToolTip(tr("Lets the shaking of the parts die out"))
        form.addRow(self.damping)
        self.alpha = _coefficient(
            "rayleigh_alpha", base, tr("1/s: calms slow movements of whole parts")
        )
        self.beta = _coefficient("rayleigh_beta", base, tr("s: calms fast shaking; it slows the solve"))
        form.addRow(tr("Alpha (mass)"), self.alpha)
        form.addRow(tr("Beta (stiffness)"), self.beta)
        for signal in (self.damping.toggled, self.alpha.textChanged, self.beta.textChanged):
            signal.connect(self._follow)

    def _read(self):
        out = {}
        if self.kind == motion.QUASI:
            out["step_intervals"] = int(self.count.value())
            return out
        out["event_intervals"] = int(self.count.value())
        out["event_duration"] = panels._value(self.duration)
        wrong = words.duration_problem(out["event_duration"])
        if wrong:
            raise core.SimulationError(wrong)
        out["rayleigh"] = bool(self.damping.isChecked())
        for key, field in (("rayleigh_alpha", self.alpha), ("rayleigh_beta", self.beta)):
            if out["rayleigh"]:
                out[key] = panels._value(field)
                if out[key] < 0:
                    raise core.SimulationError(tr("Damping is a number of 0 or more."))
        return out

    def problem(self):
        try:
            self._read()
        except core.SimulationError as exc:
            return str(exc)
        return ""

    def _follow(self, *_args):
        try:
            wrong = self.problem()
            self.wrong.setText(wrong)
            self.wrong.setVisible(bool(wrong))
            if self.damping is not None:
                for field in (self.alpha, self.beta):
                    field.setEnabled(self.damping.isChecked())
            self._changed(wrong)
        except Exception as exc:
            warn("event settings: %s" % exc)

    def values(self):
        try:
            return self._read()
        except core.SimulationError:
            return {}


def _coefficient(key, base, tip):
    return panels._number_field(key, base[key], "number", tip)


def grey_contacts(form):
    """Study Settings > Contacts in an event study (simulation_dialogs.SettingsForm): what every pair
    does is not chosen there."""
    for widget, why in (
        (form.contact_kind, words.AUTOMATIC_CONTACTS),
        (form.search, words.NO_OFFSET),
    ):
        widget.setEnabled(False)
        widget.setToolTip(why)


def open_contacts(study):
    """CONTACTS > Automatic Contacts in an event study."""
    if not commands.finish_open_dialog() or dialogs._busy(study):
        return None
    return dialogs._show_panel(GlobalContactsPanel(study.Document, study))
