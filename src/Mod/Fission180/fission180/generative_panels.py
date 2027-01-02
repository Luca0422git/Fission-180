# SPDX-License-Identifier: LGPL-2.1-or-later
"""The dialogs of the GENERATIVE DESIGN workspace: Design Space (the bodies to keep and avoid, the starting shape), Symmetry,
Objective, Ways of Making, Materials and Settings. Each is one undo step; what is typed goes through generative_core.settings.
The Generate and Explore windows are generative_explore.py."""

import FreeCADGui as Gui

from . import bodies, commands, log, pickpanel, warn
from . import generative as gen
from . import generative_core as core
from .compat import QtCore, QtWidgets
from .hole_common import SelectionField
from .simulation_dialogs import ERROR_STYLE, LengthSpin, _note, _SimPanel, _spin, design_units
from .find_words import fits
from .i18n import tr

PREFIX = "Fission180Gen"
SIDE_NAMES = {"+x": "+X", "-x": "-X", "+y": "+Y", "-y": "-Y", "+z": tr("+Z (up)"), "-z": "-Z"}


def _ui():
    from . import generative_ui

    return generative_ui


def _open(panel_class, study, *args):
    """The dialog on the screen, or None (another dialog could not be finished)."""
    if study is None or not commands.finish_open_dialog():
        return None
    try:
        panel = panel_class(study, *args)
    except Exception as exc:
        warn("%s could not open: %s" % (panel_class.title, exc))
        return None
    Gui.Control.showDialog(panel)
    return panel


# -- Design Space ----------------------------------------------------------------------------------
class SpacePanel(pickpanel.PickPanel):
    """Which bodies the part must have, which it must stay out of, and what it starts from. A click on a body puts it into the
    box that is blue, or takes it out again."""

    title = tr("Design Space")
    icon = "gen_keep"
    generative_dialog = True
    last = None
    FIELDS = (
        ("keep", tr("Keep"), tr("Click the bodies the part must have")),
        ("avoid", tr("Avoid"), tr("Click the bodies it must stay out of")),
        ("start", tr("Starting Shape"), tr("Optional: click a body to start from")),
    )

    def __init__(self, study, field="keep"):
        super().__init__(study.Document, tr("Design Space"))
        SpacePanel.last = self
        self.study = study
        self.form.setObjectName(PREFIX + "Space")
        self.chosen = {
            "keep": gen.kept(study),
            "avoid": gen.avoided(study),
            "start": [b for b in [gen.starting(study)] if b is not None],
        }
        self.fields = {}
        for name, title, empty in self.FIELDS:
            self.fields[name] = SelectionField(self, name, empty)
            self.fields[name].button.setObjectName(PREFIX + "Pick_" + name)
            self.layout.addRow(title, self.fields[name].widget)
        self.layout.addRow(
            _note(
                tr("Keep: what must be there, such as the bosses round its bolts (green). Avoid: other parts, tools, the room a "
                "screwdriver needs (red). Without a starting shape the part may use a box round the kept bodies.")
            )
        )
        self.finish_layout()
        self.activate(field)
        self.start_picking()
        self._show()

    # -- the boxes
    def activate(self, name):
        self.active = name
        for key, field in self.fields.items():
            field.set_active(key == name)

    def clear_field(self, name):
        self.chosen[name] = []
        self.activate(name)
        self._changed()

    # -- picking
    def allow(self, obj, short):
        body = obj if bodies.is_body(obj) else bodies.body_of(obj)
        return body is not None and bodies.has_solid(body)

    def shown(self):
        return []  # (the coats show them)

    def picks_changed(self, added, dropped):
        for obj, _short, _point in added:
            body = obj if bodies.is_body(obj) else bodies.body_of(obj)
            if body is not None and bodies.has_solid(body):
                self.toggle(body)
        return bool(added)

    def toggle(self, body, name=None):
        name = name or self.active
        there = any(b is body for b in self.chosen[name])
        for key in self.chosen:
            self.chosen[key] = [b for b in self.chosen[key] if b is not body]
        if not there:
            self.chosen[name] = [body] if name == "start" else self.chosen[name] + [body]
        self._changed()

    def _changed(self):
        try:
            start = self.chosen["start"][0] if self.chosen["start"] else None
            gen.set_space(self.study, self.chosen["keep"], self.chosen["avoid"], start)
            self.say("")
        except core.GenerativeError as exc:
            self.say(str(exc))
        self._show()

    def _show(self):
        for name, field in self.fields.items():
            field.set_text(", ".join(b.Label for b in self.chosen[name]))
        _ui().redraw()

    # -- OK, Cancel
    def _preview(self):
        pass

    def accept(self):
        if self._closed:
            return True
        if not self.chosen["keep"]:
            self.message.setStyleSheet(ERROR_STYLE)
            self.say(tr("Choose at least one body to keep: what the part must have."))
            return False
        log("%s: %d kept, %d avoided" % (self.study.Label, len(self.chosen["keep"]), len(self.chosen["avoid"])))
        done = self.finish_ok()
        _ui().refresh()
        return done

    def reject(self):
        done = super().reject()
        _ui().refresh()
        return done


# -- what is typed ---------------------------------------------------------------------------------
class _Panel(_SimPanel):
    """A dialog of settings: changes() gives what generative.change_settings takes."""

    generative_dialog = True
    last = None

    def __init__(self, study):
        super().__init__(study.Document, self.title)
        type(self).last = self
        self.study = study
        self.now = gen.settings(study)
        self.units = design_units(study.Document)
        self.form.setObjectName(PREFIX + type(self).__name__)
        self.rows()
        self.finish_layout()
        self.follow()

    def rows(self):
        pass

    def follow(self, *_args):
        """What is ticked decides what can be typed."""

    def changes(self):
        return {}

    def apply(self):
        if not bodies.alive(self.study):
            return tr("The study is gone (undone or deleted).")
        try:
            new = core.settings(self.now, self.changes())
            lacks = self.lacks(new)
            if lacks:
                return lacks
            gen.change_settings(self.study, self.changes())
        except core.GenerativeError as exc:
            return str(exc)
        log("%s: %s changed" % (self.study.Label, self.title.lower()))
        return None

    def lacks(self, new):
        return None

    def accept(self):
        done = super().accept()
        if getattr(self, "_closed", False):
            _ui().refresh()
        return done

    def reject(self):
        done = super().reject()
        _ui().refresh()
        return done

    # -- little helpers
    def tick(self, name, text, on, tip=""):
        box = QtWidgets.QCheckBox(text)
        box.setObjectName(PREFIX + name)
        box.setChecked(bool(on))
        box.setToolTip(tip)
        box.toggled.connect(self.follow)
        return box

    def length(self, name, low, high, value, step=1.0, tip=""):
        return LengthSpin(PREFIX + name, low, high, value, self.units.get("length", "mm"), step, tip)

    def ticks(self, name, choices, on, columns=3):
        """({key: tick box}, the widget they are in)"""
        box = QtWidgets.QWidget()
        grid = QtWidgets.QGridLayout(box)
        grid.setContentsMargins(0, 0, 0, 0)
        out = {}
        for i, (key, text) in enumerate(choices):
            out[key] = self.tick("%s_%s" % (name, key), text, key in on)
            grid.addWidget(out[key], i // columns, i % columns)
        return out, box


class SymmetryPanel(_Panel):
    """The part made the same on both sides of one to three planes."""

    title = tr("Symmetry")
    icon = "gen_symmetry"

    def rows(self):
        self.on, self.middle, self.place = [], [], []
        box = None
        try:
            box = gen._box_of([bodies.global_shape(b, copy=False) for b in gen.kept(self.study)])
        except Exception:
            pass
        for axis, letter in enumerate("XYZ"):
            others = "XYZ".replace(letter, "")
            on = self.tick("Mirror" + letter, tr("The same on both sides across {letter} ({others} plane)", letter=letter, others=others), self.now["mirror"][axis])
            at = self.now["planes"][axis]
            middle = 0.5 * (box[axis] + box[axis + 3]) if box and box[0] < box[3] else 0.0
            centred = self.tick("Middle" + letter, tr("Through the middle of the kept bodies"), at is None)
            place = self.length("Plane" + letter, -1e6, 1e6, middle if at is None else at, tip=tr("Where the plane is, along {letter}", letter=letter))
            self.on.append(on)
            self.middle.append(centred)
            self.place.append(place)
            self.layout.addRow(on)
            self.layout.addRow("", centred)
            self.layout.addRow(tr("Plane at {letter}", letter=letter), place)
        self.layout.addRow(_note(tr("The loads may be different on the two sides: the part is made strong enough for both and then is the same on both.")))

    def follow(self, *_args):
        for on, centred, place in zip(self.on, self.middle, self.place):
            centred.setEnabled(on.isChecked())
            place.setEnabled(on.isChecked() and not centred.isChecked())

    def changes(self):
        return {
            "mirror": [b.isChecked() for b in self.on],
            "planes": [None if m.isChecked() else p.mm() for m, p in zip(self.middle, self.place)],
        }


class ObjectivePanel(_Panel):
    """What the best part is: the lightest that holds, or the stiffest. The safety factor holds for both."""

    title = tr("Objective")
    icon = "gen_objective"

    def rows(self):
        light, stiff = self.now["light"], self.now["stiff"]
        self.light = self.tick("Light", tr("A light part that is strong enough"), light["on"])
        self.safety = _spin(PREFIX + "Safety", 1.0, core.MOST_SAFE, light["safety"], 2, step=0.25,
                            tip=tr("How many times the load it must carry before it bends for good (its yield strength over the highest stress)"))
        self.limit = self.tick("LimitMovement", tr("It may move at most"), light["movement"] is not None)
        self.movement = self.length("Movement", 0.0001, 1e4, light["movement"] or 0.5, 0.1, tr("The largest movement of any point under the loads"))
        self.layout.addRow(tr("Safety Factor"), self.safety)
        self.layout.addRow(self.light)
        self.layout.addRow(self.limit, self.movement)
        self.stiff = self.tick("Stiff", tr("The stiffest part"), stiff["on"])
        self.weigh = self.tick("TargetMass", tr("Target mass"), stiff["mass"] is not None,
                               tr("Not ticked: 30 % of the space is filled, and more where that is too weak for the safety factor"))
        self.mass_unit = self.units.get("mass", "kg")
        self.factor = {"kg": 1.0, "lb": 0.45359237, "g": 0.001}.get(self.mass_unit, 1.0)
        self.mass = _spin(PREFIX + "Mass", 0.0001, 1e5, (stiff["mass"] or 0.5) / self.factor, 4, " " + self.mass_unit, 0.05)
        self._mass_shown = self.mass.value()
        self.layout.addRow(self.stiff)
        self.layout.addRow(self.weigh, self.mass)
        self.layout.addRow(_note(tr("Both ticked: outcomes of both kinds. Each outcome is checked with a Static Stress study at the end, whatever is asked here.")))

    def follow(self, *_args):
        self.limit.setEnabled(self.light.isChecked())
        self.movement.setEnabled(self.light.isChecked() and self.limit.isChecked())
        self.weigh.setEnabled(self.stiff.isChecked())
        self.mass.setEnabled(self.stiff.isChecked() and self.weigh.isChecked())

    def changes(self):
        mass = self.mass.value() * self.factor
        if self.now["stiff"]["mass"] and abs(self.mass.value() - self._mass_shown) < 1e-12:
            mass = self.now["stiff"]["mass"]  # (left alone: not rounded through the unit)
        return {
            "light": {
                "on": self.light.isChecked(),
                "safety": self.safety.value(),
                "movement": self.movement.mm() if self.limit.isChecked() else None,
            },
            "stiff": {"on": self.stiff.isChecked(), "mass": mass if self.weigh.isChecked() else None},
        }

    def lacks(self, new):
        if not (new["light"]["on"] or new["stiff"]["on"]):
            return tr("Tick at least one: a light part, the stiffest part, or both.")
        return None


class WaysPanel(_Panel):
    """How the part may be made: each way ticked gives outcomes of its own."""

    title = tr("Ways of Making")
    icon = "gen_ways"

    def rows(self):
        ways = self.now["ways"]
        sides = [(k, SIDE_NAMES[k]) for k in core.SIDES]
        self.free = self.tick("Free", tr("Unrestricted: any shape"), ways[core.FREE]["on"])
        self.layout.addRow(self.free)

        mine = ways[core.PRINT]
        self.print = self.tick("Print", tr("3D print"), mine["on"], tr("The part grows so that it needs few or no supports"))
        self.up, box = self.ticks("Up", sides, mine["up"])
        self.angle = _spin(PREFIX + "Angle", *core.ANGLES, mine["angle"], 0, " deg", 5.0,
                           tr("Faces that hang over flatter than this need supports (45 for most printers)"))
        self.layout.addRow(self.print)
        self.layout.addRow(tr("Build Direction"), box)
        self.layout.addRow(tr("Overhang Angle"), self.angle)
        self.print_rows = [box, self.angle]

        mine = ways[core.MILL]
        self.mill = self.tick("Mill", tr("Milling"), mine["on"], tr("Every place can be reached by the cutter from one of the directions"))
        self.from_, box = self.ticks("From", sides, mine["ways"])
        self.tool = self.length("Tool", 0.1, 1000.0, mine["tool"], 1.0, tr("The diameter of the cutter: inside corners get at least its radius"))
        self.reach = self.tick("Reach", tr("The cutter reaches"), mine["depth"] is not None, tr("Not ticked: as deep as needed"))
        self.depth = self.length("Depth", 0.1, 1e5, mine["depth"] or 50.0, 5.0, tr("How deep the cutter gets into the part"))
        self.layout.addRow(self.mill)
        self.layout.addRow(tr("Tool Comes From"), box)
        self.layout.addRow(tr("Tool Diameter"), self.tool)
        self.layout.addRow(self.reach, self.depth)
        self.mill_rows = [box, self.tool, self.reach]

        mine = ways[core.CUT]
        self.cut = self.tick("Cut", tr("Cutting (laser, waterjet)"), mine["on"], tr("One outline all the way through a plate"))
        self.along, box = self.ticks("Along", [(a, a.upper()) for a in core.AXES], mine["along"])
        self.layout.addRow(self.cut)
        self.layout.addRow(tr("Cut Along"), box)
        self.cut_rows = [box]
        self.layout.addRow(_note(tr("Each build direction and each cutting direction gives an outcome of its own; the ticked milling directions work together.")))

    def follow(self, *_args):
        for tick, rows in ((self.print, self.print_rows), (self.mill, self.mill_rows), (self.cut, self.cut_rows)):
            for row in rows:
                row.setEnabled(tick.isChecked())
        self.depth.setEnabled(self.mill.isChecked() and self.reach.isChecked())

    def changes(self):
        def on(boxes):
            return [k for k, b in boxes.items() if b.isChecked()]

        return {
            "ways": {
                core.FREE: {"on": self.free.isChecked()},
                core.PRINT: {"on": self.print.isChecked(), "up": on(self.up), "angle": self.angle.value()},
                core.MILL: {
                    "on": self.mill.isChecked(),
                    "ways": on(self.from_),
                    "tool": self.tool.mm(),
                    "depth": self.depth.mm() if self.reach.isChecked() else None,
                },
                core.CUT: {"on": self.cut.isChecked(), "along": on(self.along)},
            }
        }

    def lacks(self, new):
        found = [t for t in core.missing(new) if not t.startswith("Choose an objective")]
        return found[0] if found else None


class MaterialsPanel(_Panel):
    """What the part may be made of: each material ticked gives outcomes of its own."""

    title = tr("Study Materials")
    icon = "sim_materials"

    def rows(self):
        from .simulation_dialogs import _material_rows, tick_style

        self.own = self.tick("OwnMaterial", tr("The kept bodies' own material"), not self.now["materials"])
        self.layout.addRow(self.own)
        self.find = QtWidgets.QLineEdit()
        self.find.setObjectName(PREFIX + "FindMaterial")
        self.find.setPlaceholderText(tr("Find a material"))
        self.find.setClearButtonEnabled(True)
        self.find.textChanged.connect(self._filter)
        self.layout.addRow(self.find)
        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setObjectName(PREFIX + "MaterialsTable")
        stress = self.units.get("pressure", "MPa")
        self.table.setHorizontalHeaderLabels([tr("Material"), tr("Yield\n({stress})", stress=stress), tr("Density\n(g/cm3)"), tr("Strong for\nits Weight")])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        tick_style(self.table)
        from .simulation_setup_core import unit_factor

        factor = unit_factor("pressure", stress) or 1.0
        rows = []
        for label, key in _material_rows():
            try:
                rows.append((label, key, gen._material(key)))
            except Exception:
                continue
        best = max([(m["yield_mpa"] or 0) / (m["density"] or 1e9) for _l, _k, m in rows] or [1.0]) or 1.0
        self.table.setRowCount(len(rows))
        self.keys = []
        for i, (label, key, m) in enumerate(rows):
            name = QtWidgets.QTableWidgetItem(label)
            name.setFlags(QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsUserCheckable)
            name.setCheckState(QtCore.Qt.Checked if key in self.now["materials"] else QtCore.Qt.Unchecked)
            self.table.setItem(i, 0, name)
            strong = (m["yield_mpa"] or 0) / (m["density"] or 1e9) / best
            cells = [
                core.fmt(m["yield_mpa"] / factor, 3) if m["yield_mpa"] else tr("not known"),
                core.fmt((m["density"] or 0) / 1000.0, 3),
                "%d %%" % round(100 * strong),
            ]
            for column, text in enumerate(cells, 1):
                item = QtWidgets.QTableWidgetItem(text)
                item.setTextAlignment(int(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter))
                self.table.setItem(i, column, item)
            self.keys.append(key)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        self.table.setMinimumHeight(330)
        self.table.itemChanged.connect(self._ticked)
        self.layout.addRow(self.table)

    def _filter(self, text):
        for i in range(self.table.rowCount()):
            self.table.setRowHidden(i, not fits(text, self.table.item(i, 0).text()))

    def _ticked(self, item):
        if item.column() == 0 and item.checkState() == QtCore.Qt.Checked and self.own.isChecked():
            self.own.setChecked(False)

    def picked(self):
        return [k for i, k in enumerate(self.keys) if self.table.item(i, 0).checkState() == QtCore.Qt.Checked]

    def follow(self, *_args):
        if self.own.isChecked() and hasattr(self, "table"):
            blocked = self.table.blockSignals(True)
            for i in range(self.table.rowCount()):
                self.table.item(i, 0).setCheckState(QtCore.Qt.Unchecked)
            self.table.blockSignals(blocked)

    def changes(self):
        return {"materials": [] if self.own.isChecked() else self.picked()}

    def lacks(self, new):
        if not self.own.isChecked() and not self.picked():
            return tr("Tick at least one material, or the kept bodies' own.")
        return None


class SettingsPanel(_Panel):
    """The room and the detail."""

    title = tr("Study Settings")
    icon = "sim_settings"

    def rows(self):
        now = self.now
        self.name = QtWidgets.QLineEdit(self.study.Label)
        self.name.setObjectName(PREFIX + "Name")
        self.layout.addRow(tr("Name"), self.name)
        self.detail = QtWidgets.QComboBox()
        self.detail.setObjectName(PREFIX + "Detail")
        for key, words in (
            ("draft", tr("Draft (quick)")),
            ("standard", tr("Standard")),
            ("fine", tr("Fine (slow)")),
        ):
            self.detail.addItem(words, key)
        self.detail.setCurrentIndex(self.detail.findData(now["detail"]))
        self.detail.setToolTip(tr("Draft is a quick first look; Fine finds thinner ribs and takes several times longer"))
        self.layout.addRow(tr("Detail"), self.detail)
        self.auto = self.tick("AutoMargin", tr("Work out the room round the kept bodies"), now["margin"] is None,
                              tr("Without a starting shape the part may use a box round the kept bodies"))
        self.margin = self.length("Margin", 0.0, 1e5, now["margin"] if now["margin"] is not None else 20.0, 5.0)
        self.layout.addRow(self.auto)
        self.layout.addRow(tr("Room Round Them"), self.margin)
        self.clearance = self.length("Clearance", 0.0, 1e4, now["clearance"], 1.0, tr("Also free round every avoided body"))
        self.layout.addRow(tr("Clearance", about="free room round a body"), self.clearance)
        self.holes = self.tick("Holes", tr("Round holes of kept bodies stay open"), now["holes"],
                               tr("Nothing grows in front of a hole or where a bolt's head sits, so the bolt or pin still goes in"))
        self.layout.addRow(self.holes)
        self.limit = self.tick("Thin", tr("No wall thinner than"), now["thinnest"] is not None)
        self.thinnest = self.length("Thinnest", 0.01, 1e4, now["thinnest"] or 3.0, 0.5)
        self.layout.addRow(self.limit, self.thinnest)

    def follow(self, *_args):
        self.margin.setEnabled(not self.auto.isChecked() and gen.starting(self.study) is None)
        self.auto.setEnabled(gen.starting(self.study) is None)
        self.thinnest.setEnabled(self.limit.isChecked())

    def changes(self):
        return {
            "detail": self.detail.currentData(),
            "margin": None if self.auto.isChecked() else self.margin.mm(),
            "clearance": self.clearance.mm(),
            "holes": self.holes.isChecked(),
            "thinnest": self.thinnest.mm() if self.limit.isChecked() else None,
        }

    def apply(self):
        name = self.name.text().strip()
        if not name:
            return tr("Give the study a name.")
        problem = super().apply()
        if problem is None and name != self.study.Label:
            self.study.Label = name
        return problem


def open_space(study, field="keep"):
    return _open(SpacePanel, study, field)


def open_symmetry(study):
    return _open(SymmetryPanel, study)


def open_objective(study):
    return _open(ObjectivePanel, study)


def open_ways(study):
    return _open(WaysPanel, study)


def open_materials(study):
    return _open(MaterialsPanel, study)


def open_settings(study):
    return _open(SettingsPanel, study)
