# SPDX-License-Identifier: LGPL-2.1-or-later
"""SIMULATION > SETUP > SIMPLIFY: leave small features, faces or whole bodies out of a study
without touching the design (the engine side: simulation_simplify.py). One dialog instead of
Fusion's Simplify tab: a list of the bodies, a list of the design's steps, picked faces, and
Find for the small round features. What goes is drawn red. OK is one undo step."""

import FreeCADGui as Gui

from . import bodies, commands, hole_common, log, pickpanel, warn
from . import simulation_core as core
from . import simulation_panels as panels
from . import simulation_simplify as simplify
from .compat import QtCore, QtWidgets
from .i18n import tjoin, tr, trn

ROWS = 7  # (rows a list shows before it scrolls)


class SimplifyPanel(pickpanel.PickPanel):
    simulation_dialog = True
    title = tr("Simplify")
    icon = "sim_simplify"
    last = None

    def __init__(self, doc, study):
        super().__init__(doc, self.title)
        SimplifyPanel.last = self
        sim = panels._sim()
        self.study = study
        self.form.setObjectName("Fission180SimSimplifyPanel")
        self.item = simplify.item_of(study)
        self.active = "faces"
        self.faces, self.gone, chosen = [], 0, []
        if self.item is not None:
            chosen, self.faces, self.gone = simplify.picks(self.item)
        inside = {b.Name for b in sim.chosen_bodies(study)}
        self.bodies = sim.design_bodies(doc)
        self.body_list = None
        if len(self.bodies) > 1:
            self.body_list = self._list("bodies", [(b.Label, b, b.Name in inside) for b in self.bodies])
            self.layout.addRow(tr("In Study"), self.body_list)
        steps = []
        for body in self.bodies:
            if body.Name not in inside:
                continue
            more = " (%s)" % body.Label if len(self.bodies) > 1 else ""
            steps += [(s.Label + more, s, s in chosen) for s in simplify.steps_of(body)]
        self.step_list = self._list("steps", steps)
        self.step_list.setToolTip(tr("Tick the steps the study does without"))
        self.layout.addRow(tr("Leave Out"), self.step_list)
        if not steps:
            self.step_list.setVisible(False)
            self.layout.labelForField(self.step_list).setVisible(False)
        self.field = hole_common.SelectionField(self, "faces", tr("Click faces to take off"))
        self.field.button.setObjectName("Fission180Sim_pick_faces")
        self.layout.addRow(tr("Faces"), self.field.widget)
        self.rows = simplify.rows_of(self.item)
        self.row_list = None
        if self.rows:  # (Replace with Primitives has a dialog of its own; here they go again)
            self.row_list = self._list(
                "replaced",
                [
                    (simplify.words_of(doc, r), doc.getObject(r["bodies"][0]), True)
                    for r in self.rows
                ],
            )
            self.row_list.setToolTip(tr("Untick one to have its bodies back in the study"))
            self.layout.addRow(tr("Replaced"), self.row_list)
        row = QtWidgets.QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        self.size = panels._number_field(
            "small", self._start_size(), "length",
            tr("Holes, bosses and rounds with a diameter up to this"), panels.doc_units(doc).get("length"),
        )
        self.find = QtWidgets.QPushButton(tr("Find"))
        self.find.setObjectName("Fission180Sim_find_small")
        self.find.setToolTip(tr("Add every small round feature of the study's bodies to Faces"))
        self.find.clicked.connect(self._find)
        row.addWidget(self.size)
        row.addWidget(self.find)
        self.layout.addRow(tr("Small Features up to"), row)
        note = QtWidgets.QLabel(tr("Only this study does without them: the design keeps them."))
        note.setWordWrap(True)
        note.setStyleSheet(panels.HINT_STYLE)
        self.layout.addRow(note)
        self.finish_layout()
        self.start_picking()
        self.field.set_active(True)
        self._sync()
        self._update_text()
        self.schedule()

    def _list(self, name, rows):
        widget = QtWidgets.QListWidget()
        widget.setObjectName("Fission180Sim_%s_list" % name)
        widget.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        for text, obj, on in rows:
            entry = QtWidgets.QListWidgetItem(text)
            entry.setFlags(QtCore.Qt.ItemIsUserCheckable | QtCore.Qt.ItemIsEnabled)
            entry.setCheckState(QtCore.Qt.Checked if on else QtCore.Qt.Unchecked)
            entry.setData(QtCore.Qt.UserRole, obj.Name)
            widget.addItem(entry)
        height = widget.sizeHintForRow(0) if rows else 0
        widget.setFixedHeight(height * min(len(rows), ROWS) + 2 * widget.frameWidth() + 2)
        widget.itemChanged.connect(self._ticked)
        return widget

    def _start_size(self):
        """5 % of the study's largest size, a round number."""
        largest = 0.0
        for body in self.bodies:
            box = body.Shape.BoundBox
            largest = max(largest, box.XLength, box.YLength, box.ZLength)
        return float("%.1g" % (largest * 0.05)) if largest else 1.0

    def _checked(self, widget):
        out = []
        for i in range(widget.count() if widget is not None else 0):
            entry = widget.item(i)
            obj = self.doc.getObject(entry.data(QtCore.Qt.UserRole))
            if entry.checkState() == QtCore.Qt.Checked and obj is not None:
                out.append(obj)
        return out

    def _ticked(self, _entry=None):
        self.gone = 0
        self.schedule()

    # -- picking faces ---------------------------------------------------------------------------
    def allow(self, obj, short):
        body = bodies.body_of(obj) if obj is not None else None
        return body is not None and body in self.bodies and str(short).startswith("Face")

    def picks_changed(self, added, dropped):
        changed = False
        for rows, new in ((dropped, False), (added, True)):
            for obj, short, _point in rows:
                if not short or not self.allow(obj, short):
                    continue
                pick = panels.body_pick(obj, short)
                if pick in self.faces:
                    self.faces.remove(pick)
                elif new:
                    self.faces.append(pick)
                else:
                    continue
                changed = True
        if changed:
            self.gone = 0
            self._update_text()
        return changed

    def shown(self):
        out = {}
        for body, name in self.faces:
            if bodies.alive(body):
                target = getattr(body, "Tip", None) or body
                out.setdefault(target.Name, (target, []))[1].append(name)
        return list(out.values())

    def activate(self, _role):
        self.field.set_active(True)

    def clear_field(self, _role):
        self.faces = []
        self.gone = 0
        self._sync()
        self._update_text()
        self.schedule()

    def _update_text(self):
        count = len(self.faces)
        self.field.set_text(trn("{n} face", "{n} faces", count) if count else None)

    def _find(self):
        try:
            size = panels._value(self.size)
            count = 0
            inside = self._bodies_in()
            for body in inside:
                for name in simplify.find_small(body, size):
                    if (body, name) not in self.faces:
                        self.faces.append((body, name))
                        count += 1
            self._sync()
            self._update_text()
            self._preview()
            if not count:
                self.say(tr("Nothing round and small enough was found."))
        except Exception as exc:
            warn("Simplify: %s" % exc)
            self.say(tr("It could not look for them: {error}", error=exc), True)

    # -- what it comes to ------------------------------------------------------------------------
    def _bodies_in(self):
        return self._checked(self.body_list) if self.body_list is not None else list(self.bodies)

    def refs(self):
        inside = self._bodies_in()
        steps = [s for s in self._checked(self.step_list) if bodies.body_of(s) in inside]
        return steps, [(b, n) for b, n in self.faces if b in inside]

    def replaced(self):
        """The replacements that stay ticked."""
        kept = {b.Name for b in self._checked(self.row_list)}
        return [r for r in self.rows if r["bodies"][0] in kept]

    def problem(self):
        if not self._bodies_in():
            return tr("Keep at least one body in the study.")
        steps, faces = self.refs()
        return tjoin(" ", [simplify.refusal(b, w) for b, w in simplify.failures(simplify.plan_of(steps, faces))])

    def _preview(self):
        steps, faces = self.refs()
        try:
            panels._glyphs().preview_removed(self.doc, simplify.plan_of(steps, faces))
        except Exception as exc:
            warn("Simplify: %s" % exc)
        found = self.problem()
        if found:
            self.say(found, True)
        elif self.gone:
            self.say(trn("{n} of the faces is no longer in the design.", "{n} of the faces are no longer in the design.", self.gone))
        else:
            total = sum(len(names) for _b, names, _g in simplify.plan_of(steps, faces).values())
            self.say(trn("{n} face taken off.", "{n} faces taken off.", total) if total else "")

    def say(self, text, error=False):
        try:
            self.message.setStyleSheet(panels.ERROR_STYLE if error else panels.HINT_STYLE)
            self.message.setText(text)
        except RuntimeError:
            pass

    def feature(self):
        return None

    def accept(self):
        if self._closed:
            return True
        panels._flush_picks(self)
        try:
            if not bodies.alive(self.study):
                self.say(tr("The study is gone (undone or deleted)."), True)
                return False
            found = self.problem()
            if found:
                self.say(found, True)
                return False
            sim = panels._sim()
            now = self._bodies_in()
            if {b.Name for b in now} != {b.Name for b in sim.chosen_bodies(self.study)}:
                self.study.SimBodies = sorted(now, key=lambda b: b.ID)
            steps, faces = self.refs()
            simplify.set_picks(self.study, [(s, "") for s in steps] + faces, self.replaced())
        except core.SimulationError as exc:
            self.say(str(exc), True)
            return False
        except Exception as exc:
            warn("Simplify: %s" % exc)
            self.say(tr("It could not be kept: {error}", error=exc), True)
            return False
        self.finish_ok()
        log("simulation: simplified %s: %s" % (self.study.Label, simplify.describe(self.study) or "nothing"))
        panels._ui().refresh()
        return True

    def reject(self):
        done = super().reject()
        panels._ui().refresh()
        return done

    def cleanup(self):
        try:
            panels._glyphs().clear_preview()
        except Exception:
            pass
        super().cleanup()


def open_simplify(study):
    """The Simplify dialog of a study."""
    from . import simulation_dialogs

    if not commands.finish_open_dialog() or simulation_dialogs._busy(study):
        return None
    try:
        panel = SimplifyPanel(study.Document, study)
    except Exception as exc:
        warn("Simplify: %s" % exc)
        return None
    Gui.Control.showDialog(panel)
    return panel
