# SPDX-License-Identifier: LGPL-2.1-or-later
"""SIMULATION > SETUP > SIMPLIFY > Replace with Primitives: a box, cylinder or sphere stands in
for the clicked bodies in this study (the engine side: simulation_primitives.py). The sizes come
from the bodies; one that is typed stays. OK is one undo step; the Simplify dialog lists the
replacements and takes them out again."""

import FreeCADGui as Gui

from . import bodies, commands, hole_common, log, pickpanel, warn
from . import simulation_core as core
from . import simulation_panels as panels
from . import simulation_primitives as primitives
from . import simulation_simplify as simplify
from .compat import QtWidgets
from .i18n import tr, trn


class ReplacePanel(pickpanel.PickPanel):
    simulation_dialog = True
    title = tr("Replace with Primitives")
    icon = "sim_primitives"
    last = None

    def __init__(self, doc, study, start=()):
        super().__init__(doc, self.title)
        ReplacePanel.last = self
        sim = panels._sim()
        self.study = study
        self.form.setObjectName("Fission180SimReplacePanel")
        self.known = {b.Name for b in sim.chosen_bodies(study)}
        self.old = None  # the replacement being edited (its bodies' names)
        self.picks = []
        self.field = hole_common.SelectionField(self, "bodies", tr("Click bodies to replace"))
        self.field.button.setObjectName("Fission180Sim_pick_bodies")
        self.layout.addRow(tr("Bodies"), self.field.widget)
        self.shape = self._combo("shape", primitives.SHAPES)
        self.layout.addRow(tr("Shape"), self.shape)
        self.axis = self._combo("axis", primitives.AXES)
        self.axis.setToolTip(tr("Which way the cylinder stands"))
        self.layout.addRow(tr("Axis"), self.axis)
        unit = panels.doc_units(doc).get("length")
        self.sizes = []
        for i in range(3):
            one = panels._number_field("size%d" % (i + 1), 1.0, "length", "", unit)
            one.setToolTip(tr("As big as the bodies until you type another size"))
            one.textChanged.connect(self.schedule)
            self.layout.addRow(tr("Size"), one)
            self.sizes.append(one)
        self.reset = QtWidgets.QPushButton(tr("Fit to Bodies"))
        self.reset.setObjectName("Fission180Sim_fit")
        self.reset.setToolTip(tr("The sizes from the bodies again"))
        self.reset.clicked.connect(self._fit_again)
        self.layout.addRow("", self.reset)
        note = QtWidgets.QLabel(tr("Only this study has it: the design keeps the bodies."))
        note.setWordWrap(True)
        note.setStyleSheet(panels.HINT_STYLE)
        self.layout.addRow(note)
        self.finish_layout()
        for body in start:
            self._take(body)
        self.start_picking()
        self.field.set_active(True)
        self._changed()

    def _combo(self, name, rows):
        combo = QtWidgets.QComboBox()
        combo.setObjectName("Fission180Sim_" + name)
        for key, title in rows:
            combo.addItem(title, key)
        combo.currentIndexChanged.connect(self._changed)
        return combo

    # -- picking bodies --------------------------------------------------------------------------
    def allow(self, obj, _short):
        body = self._body(obj)
        return body is not None and body.Name in self.known

    def _body(self, obj):
        if obj is None:
            return None
        return obj if bodies.is_body(obj) else bodies.body_of(obj)

    def _take(self, body):
        """A body clicked: in, or out when it was. The first one that is in a replacement
        already brings that replacement to edit."""
        if body in self.picks:
            self.picks.remove(body)
            return
        row = simplify.replacement_of(self.study, body)
        if row is not None and not self.picks and self.old is None:
            self.old = list(row["bodies"])
            self.picks = [self.doc.getObject(n) for n in row["bodies"]]
            for combo, value in ((self.shape, row["shape"]), (self.axis, row["axis"])):
                combo.blockSignals(True)
                combo.setCurrentIndex(combo.findData(value))
                combo.blockSignals(False)
            self._show_sizes(row["size"])
            return
        self.picks.append(body)

    def picks_changed(self, added, dropped):
        changed = False
        for rows, new in ((dropped, False), (added, True)):
            for obj, short, _point in rows:
                body = self._body(obj)
                if body is None or body.Name not in self.known:
                    continue
                if not new and (short or body not in self.picks):
                    continue  # (a face's selection put back by the sync)
                self._take(body)
                changed = True
        if changed:
            self._changed()
        return changed

    def shown(self):
        return [(b, []) for b in self.picks if bodies.alive(b)]

    def activate(self, _role):
        self.field.set_active(True)

    def clear_field(self, _role):
        self.picks = []
        self._sync()
        self._changed()

    # -- the sizes -------------------------------------------------------------------------------
    def _kind(self):
        return self.shape.currentData()

    def _fit(self):
        shapes = [bodies.global_shape(b, copy=False) for b in self.picks]
        return primitives.fit(shapes, self._kind(), self.axis.currentData()) if shapes else None

    def _typed(self):
        """[mm or None]: None where a field shows the bodies' own size."""
        out = []
        for one in self.sizes[: len(primitives.SIZES[self._kind()])]:
            if one.property("fitted") == one.text():
                out.append(None)
                continue
            value = panels._value(one)
            if value < primitives.MIN_SIZE:
                raise core.SimulationError(tr("The sizes must be more than 0."))
            out.append(value)
        return out

    def _show_sizes(self, typed):
        """The typed sizes, the bodies' own where none is."""
        found = self._fit()
        for i, one in enumerate(self.sizes[: len(primitives.SIZES[self._kind()])]):
            one.blockSignals(True)
            value = typed[i] if i < len(typed) and typed[i] else None
            if found is not None:
                panels._put(one, found["size"][i])
            if found is not None or value is None:
                one.setProperty("fitted", one.text())
            one.setEnabled(found is not None)  # (nothing to size before a body is picked)
            if value is not None:
                panels._put(one, value)
            one.blockSignals(False)

    def _fit_again(self):
        self._show_sizes([])
        self.schedule()

    def _changed(self, *_args):
        """Other bodies, shape or axis: the sizes that were not typed follow."""
        try:
            kind = self._kind()
            words = primitives.SIZES[kind]
            same = getattr(self, "_shown_kind", None) == kind
            try:
                typed = self._typed() if same else []
            except core.SimulationError:
                typed = []
            self._shown_kind = kind
            for i, one in enumerate(self.sizes):
                label = self.layout.labelForField(one)
                one.setVisible(i < len(words))
                label.setVisible(i < len(words))
                if i < len(words):
                    label.setText(words[i])
            self.axis.setVisible(kind == "cylinder")
            self.layout.labelForField(self.axis).setVisible(kind == "cylinder")
            self._show_sizes(typed)
            names = [b.Label for b in self.picks]
            self.field.set_text(", ".join(names) if names else None)
            self.schedule()
        except Exception as exc:
            warn("Replace with Primitives: %s" % exc)

    # -- what it comes to ------------------------------------------------------------------------
    def row(self):
        if not self.picks:
            return None
        return {
            "bodies": [b.Name for b in self.picks],
            "shape": self._kind(),
            "axis": self.axis.currentData(),
            "size": self._typed(),
        }

    def _others(self):
        """The study's other replacements."""
        mine = {b.Name for b in self.picks} | set(self.old or [])
        out = []
        for row in simplify.rows_of(simplify.item_of(self.study)):
            left = [n for n in row["bodies"] if n not in mine]
            if left:
                out.append(dict(row, bodies=left))
        return out

    def problem(self):
        if not self.picks:
            return "" if self.old else tr("Click a body to replace.")
        try:
            self._typed()
        except core.SimulationError as exc:
            return str(exc)
        return ""

    def _preview(self):
        try:
            found = self.problem()
            row = self.row() if not found else None
            panels._glyphs().preview_primitive(self.doc, row)
            if found:
                self.say(found, bool(self.picks))
                return
            if row is None:
                self.say(tr("OK takes the replacement out again."))
                return
            before = sum(b.Shape.Volume for b in self.picks)
            after = simplify.primitive(self.doc, row).Volume
            times = core.fmt(after / before, 3)
            count = len(self.picks)
            if row["shape"] == "box":
                said = trn(
                    "The box has {times} times the volume of the body: in the study it weighs {times} times as much.",
                    "The box has {times} times the volume of the bodies: in the study it weighs {times} times as much.",
                    count, times=times,
                )  # fmt: skip
            elif row["shape"] == "cylinder":
                said = trn(
                    "The cylinder has {times} times the volume of the body: in the study it weighs {times} times as much.",
                    "The cylinder has {times} times the volume of the bodies: in the study it weighs {times} times as much.",
                    count, times=times,
                )  # fmt: skip
            else:
                said = trn(
                    "The sphere has {times} times the volume of the body: in the study it weighs {times} times as much.",
                    "The sphere has {times} times the volume of the bodies: in the study it weighs {times} times as much.",
                    count, times=times,
                )  # fmt: skip
            self.say(said)
        except Exception as exc:
            warn("Replace with Primitives: %s" % exc)
            self.say(tr("This shape cannot be made: {error}", error=exc), True)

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
            row = self.row()
            refs = simplify.picked(simplify.item_of(self.study))
            simplify.set_picks(self.study, refs, self._others() + ([row] if row else []))
        except core.SimulationError as exc:
            self.say(str(exc), True)
            return False
        except Exception as exc:
            warn("Replace with Primitives: %s" % exc)
            self.say(tr("It could not be kept: {error}", error=exc), True)
            return False
        self.finish_ok()
        said = simplify.words_of(self.doc, row) if row else "a replacement taken out"  # no-tr
        log("simulation: %s: %s" % (self.study.Label, said))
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


def open_replace(study):
    """The Replace with Primitives dialog; bodies selected before are taken."""
    from . import simulation_dialogs

    picked = []
    for chosen in Gui.Selection.getSelectionEx("", 0):
        obj = chosen.Object
        body = obj if bodies.is_body(obj) else bodies.body_of(obj)
        if body is not None and body not in picked and bodies.has_solid(body):
            picked.append(body)
    if not commands.finish_open_dialog() or simulation_dialogs._busy(study):
        return None
    known = {b.Name for b in panels._sim().chosen_bodies(study)}
    try:
        panel = ReplacePanel(study.Document, study, [b for b in picked if b.Name in known])
    except Exception as exc:
        warn("Replace with Primitives: %s" % exc)
        return None
    Gui.Control.showDialog(panel)
    return panel
