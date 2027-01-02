# SPDX-License-Identifier: LGPL-2.1-or-later
"""SOLID > MODIFY > Volumetric Lattice: the dialog (spec: docs/fission180/dev/briefs/track-c.md, the
step: lattice.py). While it is open the step is shown on a coarse grid (lattice.draft), so a change of
a value answers quickly; OK works it out at the picked refinement, with a progress window that Esc or
Cancel stops."""

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies, commands, lattice, mesh, mesh_ui, opacity, preview, taskui, warn
from .compat import QtCore, QtWidgets
from .lattice_core import SHAPES, is_walls
from .i18n import tfmt, tjoin, tr, trn

WAIT = tr("Click the solid body (or the closed mesh body) to fill with a lattice.")
SEE_THROUGH = 85  # percent: the body round the quick look of a lattice with a skin
QUICK = 4.0  # seconds: a quick look that takes longer waits until Preview is ticked
A_MESH = (
    tr("The result is a mesh body: it can be exported, 3D printed, moved, cut and combined with the MESH "
    "tools. Fillet, Shell, Press Pull and the other solid tools cannot work on it, so do those first.")
)
# (key, property, label, unit)
VALUES = (
    ("size", "CellSize", tr("Cell Size"), "mm"),
    ("size_x", "CellSizeX", tr("Cell Size X"), "mm"),
    ("size_y", "CellSizeY", tr("Cell Size Y"), "mm"),
    ("size_z", "CellSizeZ", tr("Cell Size Z"), "mm"),
    ("solidity", "Solidity", tr("Solidity (%)"), ""),
    ("thickness", "Thickness", tr("Thickness"), "mm"),
    ("end_solidity", "EndSolidity", tr("Solidity at the End (%)"), ""),
    ("end_thickness", "EndThickness", tr("Thickness at the End"), "mm"),
    ("length", "GradeLength", tr("Change Within"), "mm"),
    ("skin", "Skin", tr("Skin Thickness"), "mm"),
    ("blend", "Blend", tr("Blend Distance"), "mm"),
    ("drain_size", "DrainDiameter", tr("Hole Diameter"), "mm"),
    ("move_x", "MoveX", tr("Move X"), "mm"),
    ("move_y", "MoveY", tr("Move Y"), "mm"),
    ("move_z", "MoveZ", tr("Move Z"), "mm"),
    ("turn_x", "TurnX", tr("Turn about X"), "deg"),
    ("turn_y", "TurnY", tr("Turn about Y"), "deg"),
    ("turn_z", "TurnZ", tr("Turn about Z"), "deg"),
)
LINKS = (("start", "StartFaces"), ("end", "EndFaces"), ("open", "OpenFaces"), ("drain", "DrainFaces"))
NOTE_LINES, INFO_LINES = 4, 6
PLACE = tuple(key for key, _p, _l, _u in VALUES if key[:4] in ("move", "turn"))


TIPS = (
    ("shape", tr("Gyroid and the Schwarz cells are curved walls and print well without supports; the others "
              "are struts")),
    ("sizing", tr("Uniform: cells as wide as they are high. Non Uniform: a size for each direction")),
    ("density", tr("Solidity: how much of the inside is material. Thickness: how thick the walls or struts are")),
    ("grading", tr("Even, or denser at one end, at the skin or at the faces you click")),
    ("skin_on", tr("All Faces: closed all round. With Open Faces: you can look in where you click. "
                "None: the bare lattice")),
    ("refinement", tr("How fine the curves are. High makes a bigger file and takes longer")),
)


class LatticePanel(mesh_ui.MeshPanel):
    """Fusion's Volumetric Lattice: the body, the cell's shape, size and place, how solid it is (the
    same everywhere or changing), and our own skin round it."""

    title = tr("Volumetric Lattice")
    icon = "lattice"
    step_kind = lattice.KIND
    solid_source = True
    wait_text = WAIT

    # -- the rows -----------------------------------------------------------------------
    def build(self):
        from . import design_units

        start = design_units.start_values(lattice.DEFAULTS, lattice.LENGTHS, self.doc)
        for axis in "XYZ":
            start["CellSize" + axis] = start["CellSize"]
        self.numbers, self.formulas, self.formula_errors = {}, {}, {}
        self._hollow = (None, False)
        self._note_fits = True
        self._look_down = False  # the text at the end comes into sight after the next quick look
        self._looks = {}  # body -> its Transparency before the quick look
        self.links = {"start": [], "end": [], "open": [], "drain": []}
        self.drain_near = []  # where the drain faces were clicked, in the component
        self.fill = self.combo(tr("Fill"), lattice.FILLS, lattice.WHOLE, self.changed)
        self.shape = self.combo(tr("Cell Shape"), SHAPES, start["CellShape"], self.changed)
        self.sizing = self.combo(tr("Cell Size Type"), lattice.SIZINGS, lattice.SIZINGS[0], self.changed)
        self._values(start, "size", "size_x", "size_y", "size_z")
        self.density = self.combo(
            tr("Density by"), lattice.DENSITIES, lattice.DENSITIES[0], self.changed)
        self.grading = self.combo(tr("Distribution"), lattice.GRADINGS, lattice.EVEN, self.changed)
        self._values(start, "solidity", "thickness", "end_solidity", "end_thickness")
        self.direction = self.combo(tr("Direction"), lattice.DIRECTIONS, "Z", self.changed)
        self.add_field("start", tr("Start Faces"), tr("Select faces"))
        self.add_field("end", tr("End Faces"), tr("Select faces"))
        self._values(start, "length")
        self.skin_on = self.combo(tr("Skin"), lattice.SKINS, lattice.CLOSED, self.changed)
        self.add_field("open", tr("Open Faces"), tr("Select faces"))
        self._values(start, "skin", "blend")
        self.drain = self.check(tr("Drain Holes"), False, self._drain_ticked)
        self._values(start, "drain_size")
        self.add_field("drain", tr("Drain Faces"), tr("Lowest places"))
        self.place = self.check(tr("Move or Turn the Cells"), False, self.changed)
        self._values(start, *PLACE)
        self.refinement = self.combo(
            tr("Refinement"), lattice.REFINEMENTS, start["Refinement"], self.changed)
        for box, tip in TIPS:
            getattr(self, box).setToolTip(tip)
        self.formula_label = QtWidgets.QLabel("")
        self.formula_label.setWordWrap(True)
        self.layout.addRow(self.formula_label)
        self.note = QtWidgets.QLabel(A_MESH)
        self.note.setWordWrap(True)
        self.layout.addRow(self.note)
        self.formula_inputs = [
            preview.FormulaInput(self, key, field) for key, field in self.numbers.items()]
        self._rows()

    def finish_layout(self):
        """Room for the longest texts from the start (as pickpanel does it): a text that gets longer while
        the dialog is open is cut off at the bottom."""
        super().finish_layout()
        for label, lines in ((self.note, NOTE_LINES), (self.info, INFO_LINES)):
            label.setMinimumHeight(label.fontMetrics().lineSpacing() * lines + 4)
            label.setAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop)
        # why it cannot be done stands where the note is, not under everything: with all rows on show
        # the dialog is taller than a small window, and the last lines are out of sight
        self.layout.removeWidget(self.message)
        self.layout.insertRow(self.layout.getWidgetPosition(self.note)[0], self.message)
        self.message.setMinimumHeight(self.note.minimumHeight())
        self.message.setText = self._refuse
        self._refuse(self.message.text())

    def _refuse(self, text):
        """The warning, in the note's place."""
        QtWidgets.QLabel.setText(self.message, text)
        self.message.setVisible(bool(text))
        self.note.setVisible(not text and self._note_fits)

    def _values(self, start, *keys):
        for key, prop, label, unit in VALUES:
            if key in keys:
                self.numbers[key] = self.number(label, start.get(prop, 0.0), unit, self.changed)

    def _row(self, widget, on):
        label = self.layout.labelForField(widget)
        for w in (widget, label):
            if w is not None:
                w.setVisible(bool(on))

    def _rows(self):
        """Only the rows that have a part in what is asked."""
        uniform = self.sizing.currentText() == lattice.SIZINGS[0]
        thick = self.density.currentText() == "Thickness"
        grading = self.grading.currentText()
        hollow = self.fill.currentText() == lattice.HOLLOW
        skin_on = self.skin_on.currentText()
        self._row(self.fill, hollow or self._has_hollow())
        self._row(self.skin_on, not hollow)
        walled = hollow or skin_on != lattice.BARE
        self._row(self.drain, walled)
        self._row(self.fields["drain"].widget, walled and self.drain.isChecked())
        # (room for the drain holes' rows, so that what is said below them stays in sight)
        self._note_fits = not (self.editing or walled and self.drain.isChecked())
        self.note.setVisible(self._note_fits and not self.message.text())
        shown = {
            "size": uniform, "size_x": not uniform, "size_y": not uniform, "size_z": not uniform,
            "solidity": not thick, "thickness": thick,
            "end_solidity": not thick and grading != lattice.EVEN,
            "end_thickness": thick and grading != lattice.EVEN,
            "length": grading == lattice.INWARD,
            "skin": skin_on != lattice.BARE and not hollow,
            "blend": walled, "drain_size": walled and self.drain.isChecked(),
        }
        for key in PLACE:
            shown[key] = self.place.isChecked()
        for key, on in shown.items():
            self._row(self.numbers[key].widget, on)
        self._row(self.direction, grading == lattice.ALONG)
        for name in ("start", "end"):
            self._row(self.fields[name].widget, grading == lattice.FACES)
        self._row(self.fields["open"].widget, skin_on == lattice.OPEN and not hollow)
        walls = is_walls(self.shape.currentText())
        self.layout.labelForField(self.numbers["thickness"].widget).setText(
            tr("Wall Thickness") if walls else tr("Strut Thickness"))

    def _has_hollow(self):
        """Whether the body has a closed hollow (looked at once for each state of it)."""
        if self.body is None or not bodies.alive(self.body):
            return False
        key = self.body.Name, lattice._stamp(self.body)
        if self._hollow[0] != key:
            self._hollow = key, lattice.hollow_volume(self.body)[0] > 0
        return self._hollow[1]

    # -- values --------------------------------------------------------------------------
    def write(self, step):
        step.CellShape = self.shape.currentText()
        step.CellSizing = self.sizing.currentText()
        step.DensityBy = self.density.currentText()
        step.Grading = self.grading.currentText()
        step.GradeDirection = self.direction.currentText()
        step.Refinement = self.refinement.currentText()
        step.Fill = self.fill.currentText()
        step.SkinOn = self.skin_on.currentText()
        step.Drain = self.drain.isChecked()
        step.DrainNear = list(self.drain_near)
        for key, prop, _label, unit in VALUES:
            value = float(self.numbers[key].value())
            if key in PLACE and not self.place.isChecked():
                value = 0.0
            formula = self.formulas.get(key, "") if key not in PLACE or self.place.isChecked() else ""
            try:
                preview.set_formula(step, prop, formula)
            except Exception as exc:
                warn("%s formula: %s" % (self.title, exc))
            if not formula:
                if unit == "mm" and key[:4] != "move":
                    value = max(value, 0.0)
                setattr(step, prop, value)
        for name, prop in LINKS:
            setattr(step, prop, list(self.links[name]))

    def load(self, feature):
        self._quiet = True
        try:
            for box, prop in ((self.shape, "CellShape"), (self.sizing, "CellSizing"),
                              (self.density, "DensityBy"), (self.grading, "Grading"),
                              (self.direction, "GradeDirection"), (self.refinement, "Refinement"),
                              (self.skin_on, "SkinOn"), (self.fill, "Fill")):
                box.setCurrentText(getattr(feature, prop))
            for key, prop, _label, _unit in VALUES:
                self.numbers[key].set_value(float(getattr(feature, prop)))
                formula = preview.formula_of(feature, prop)
                if formula:
                    self.formulas[key] = formula
            self.place.setChecked(any(
                key in self.formulas or abs(self.numbers[key].value()) > 1e-12 for key in PLACE))
            self.drain.setChecked(bool(feature.Drain))
            self.drain_near = [App.Vector(q) for q in feature.DrainNear]
            for name, prop in LINKS:
                self.links[name] = [(o, list(subs)) for o, subs in getattr(feature, prop) or []]
        finally:
            self._quiet = False
        self._show_links()
        self._show_formulas()
        self._rows()
        self._quick(feature)

    def _quick(self, step):
        """The quick look, unless it would take long (then Preview is for ticking)."""
        lattice.draft(step, True)
        found = lattice.estimate(step)
        if self.preview is not None:
            self._quiet = True
            try:
                self.preview.setChecked(found is not None and found[1] <= QUICK)
            finally:
                self._quiet = False

    def changed(self):
        self._rows()
        if self.formula_errors:
            return
        super().changed()

    def _drain_ticked(self):
        self._look_down = self.drain.isChecked()  # (it says how many holes, and what stays closed)
        self.changed()

    def _show_end(self):
        """The text under the rows scrolled into sight (a small window has no room for all of the dialog)."""
        try:
            area = self.info.parentWidget()
            while area is not None and not isinstance(area, QtWidgets.QScrollArea):
                area = area.parentWidget()
            if area is not None:
                area.ensureWidgetVisible(self.info, 0, 4)
        except Exception as exc:  # (the dialog may be gone by now)
            warn("%s: %s" % (self.title, exc))

    def formula_typed(self, key, text, _value):
        self.formula_errors.pop(key, None)
        self.formulas[key] = text
        self._show_formulas()
        self.changed()

    def formula_cleared(self, key):
        self.formula_errors.pop(key, None)
        if self.formulas.pop(key, None) is not None:
            self._show_formulas()
        self.changed()

    def formula_failed(self, key, text):
        self.formula_errors[key] = text
        self.message.setText("⚠ " + text)

    def _show_formulas(self):
        labels = {key: label for key, _prop, label, _unit in VALUES}
        lines = [tfmt("{name} = {formula}", name=labels[key], formula=text) for key, text in self.formulas.items() if text]
        self.formula_label.setText(tjoin("\n", lines))
        self.formula_label.setVisible(bool(lines))

    # -- picking --------------------------------------------------------------------------
    def pick_body(self, obj):
        if obj in self.own_objects():
            return
        body = bodies.body_of(obj)
        if body is not None and bodies.has_solid(body):
            obj = body
        elif not mesh_ui.body_end(obj):
            commands.tell(tr("That has no inside to fill: click a solid body or a closed mesh body."))
            return
        if obj is self.body:
            self.set_active(self.first_waiting())
            return
        self.set_body(obj)

    def set_body(self, obj):
        super().set_body(obj)
        self._rows()
        self._quick(self.step)
        self._hold_by_preview()
        self.step.touch()

    def set_active(self, name):
        super().set_active(name)
        self._show_preview_objects()

    def _picking(self):
        """Whether faces of the body are being picked: then it is on show as it is."""
        return self.active in self.links

    def _inside(self):
        """Whether the quick look shows the lattice in the see-through body."""
        return (self.step is not None and lattice.is_draft(self.step) and self._preview_on()
                and not mesh.problem(self.step)
                and (self.step.SkinOn != lattice.BARE or lattice.fills_hollow(self.step)
                     or bool((lattice.facts_of(self.step) or {}).get("slice"))))

    def kept_sources(self):
        on = self.step is not None and (self._picking() or self._inside())
        return [self.step.Source] if on else []

    def _show_preview_objects(self):
        super()._show_preview_objects()
        kept = self.kept_sources()
        self._see_through(kept[0] if kept and not self._picking() else None)
        if kept:
            bodies.sync_consumed(self.doc)  # (hides the used-up body now, not a moment after this)
            self._show(kept[0], True)
            self._show(self.step, not self._picking())

    def _see_through(self, body):
        """This body, and no other, is see-through; None: none is."""
        if not App.GuiUp:
            return
        for obj in [o for o in self._looks if o is not body]:
            before = self._looks.pop(obj)
            if bodies.alive(obj):
                opacity.HOLD.discard((self.doc.Name, obj.Name))
                self._transparency(obj, before)
        if body is not None and body not in self._looks and bodies.alive(body):
            self._looks[body] = int(body.ViewObject.Transparency)
            opacity.HOLD.add((self.doc.Name, body.Name))  # (its Opacity Control waits)
            self._transparency(body, SEE_THROUGH)

    def _transparency(self, obj, value):
        try:
            obj.ViewObject.Transparency = value
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def pick_other(self, name, obj, sub, point):
        """Start, End, Open and Drain Faces: a click takes a face, the same again lets it go."""
        if name not in self.links:
            return
        short = (sub or "").split(".")[-1]
        body = bodies.body_of(obj)
        if body is None or not short.startswith("Face"):
            commands.tell(tr("Click a face of a solid body."))
            return
        links = {o: list(subs) for o, subs in self.links[name]}
        subs = links.setdefault(body, [])
        subs.remove(short) if short in subs else subs.append(short)
        self.links[name] = [(o, s) for o, s in links.items() if s]
        if name == "drain":  # (the holes go near to where the face was clicked)
            self.drain_near = []
            if short in subs and point is not None and self.step is not None:
                self.drain_near = [mesh.container_placement(self.step).inverse().multVec(App.Vector(point))]
        self._show_links()
        self.changed()

    def cleared(self, name):
        if name in self.links:
            self.links[name] = []
            if name == "drain":
                self.drain_near = []
            self._show_links()
            self.set_active(name)
            self.changed()

    def _show_links(self):
        for name, links in self.links.items():
            count = sum(len(subs) for _o, subs in links)
            self.fields[name].set_text(trn("{n} face", "{n} faces", count) if count else "")

    # -- what it says ---------------------------------------------------------------------
    def report(self):
        super().report()
        if self.step is not None and bodies.alive(self.step):
            self._show_preview_objects()  # (what shows depends on how the quick look went)
        if self.step is None or mesh.problem(self.step):
            return
        found = lattice.estimate(self.step, self.refinement.currentText())
        if found is None:
            return
        lines = [self.info.text()] if self.info.text() else []
        said = lattice.too_big(self.step, self.refinement.currentText())
        if said:
            self.message.setText("⚠ " + said)
            return
        lines.append(tr("OK makes about {count} triangles.", count=rounded(found[0])))
        if found[1] > 5.0:
            lines[-1] += " " + tr("That takes some time; Esc stops it.")
        self.say(tjoin("\n", lines))
        if self._look_down:
            self._look_down = False
            QtCore.QTimer.singleShot(0, self._show_end)  # (when the new rows have their places)

    def result_health(self):
        return ""  # (the quick look is not the result)

    # -- the end --------------------------------------------------------------------------
    def _accept(self):
        if self.formula_errors:
            self.message.setText("⚠ " + list(self.formula_errors.values())[0])
            return False
        if self.active in self.links:  # (the lattice shows again, not the body it is picked on)
            self.set_active(None)
        self._see_through(None)
        if self.step is not None and bodies.alive(self.step):
            lattice.draft(self.step, False)
            self._show_preview_objects()
        ok = super()._accept()
        if not ok:
            if self.step is not None and bodies.alive(self.step):
                lattice.draft(self.step, True)
                self._show_preview_objects()
            return False
        try:
            bodies.leave_used_up(self.doc)
        except Exception:
            pass
        return ok

    def reject(self):
        self._no_draft()
        return super().reject()

    def _drop_step(self):
        self._no_draft()
        super()._drop_step()

    def _no_draft(self):
        self._see_through(None)
        try:
            if self.step is not None and bodies.alive(self.step):
                lattice.draft(self.step, False)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def cleanup(self):
        self._no_draft()
        super().cleanup()


def rounded(count):
    """12,345 as "12,000", 1,234,567 as "1.2 million"."""
    if count >= 1e6:
        return tr("{number} million", number="%.1f" % (count / 1e6))
    digits = 10 ** max(0, len(str(int(count))) - 2)
    return format(int(round(count / digits)) * digits, ",")


class LatticeCommand(mesh_ui._MeshCommand):
    text = tr("Volumetric Lattice")
    tip = tr("Fills a body with a lattice inside a solid skin")
    icon = "lattice"
    panel = LatticePanel

    def preselected(self, doc):
        for sel in Gui.Selection.getSelectionEx():
            body = bodies.body_of(sel.Object)
            if body is not None and bodies.has_solid(body):
                return body
        return super().preselected(doc)

    def run(self):
        doc = App.ActiveDocument
        if doc is None:
            commands.tell(tr("Open or start a design first."))
            return
        body = self.preselected(doc)
        if body is None and not bodies.solid_bodies(doc) and not mesh.mesh_bodies(doc):
            commands.tell(tr("There is no body to fill with a lattice yet."))
            return
        mesh_ui._open(LatticePanel, body)


COMMANDS = {"Fission180_VolumetricLattice": LatticeCommand}
EDITORS = {"Fission180::" + lattice.KIND: mesh_ui._editor(LatticePanel)}
