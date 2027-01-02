# SPDX-License-Identifier: LGPL-2.1-or-later
"""SIMULATION > SETUP > SHAPE OPTIMIZATION: the dialogs Preserve Region, Symmetry and Shape Criteria, and Create Body.
The rules: shape_study_core.py; the study: shape_study.py; what is drawn: shape_study_view.py. Each dialog is one undo step."""

import FreeCADGui as Gui

from . import bodies, commands, hole_common, log, pickpanel, typed_number, warn
from . import shape_setup, shape_study
from . import shape_study_core as score
from . import simulation_core as core
from . import simulation_dialogs as dialogs
from . import simulation_panels as panels
from . import simulation_ui
from .compat import QtWidgets
from .i18n import tfmt, tjoin, tr, trn


def _combo(name, rows, value, changed=None):
    combo = QtWidgets.QComboBox()
    combo.setObjectName("Fission180Shape_" + name)
    combo.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)  # (the panel is narrow)
    combo.setMinimumContentsLength(8)
    for key, title in rows:
        combo.addItem(title, key)
    combo.setCurrentIndex(max(combo.findData(value), 0))
    if changed is not None:
        combo.currentIndexChanged.connect(changed)
    return combo


def _tick(name, text, on, tip="", changed=None):
    box = QtWidgets.QCheckBox(text)
    box.setObjectName("Fission180Shape_" + name)
    box.setChecked(bool(on))
    if tip:
        box.setToolTip(tip)
    if changed is not None:
        box.toggled.connect(changed)
    return box


def _field(name, value, family, tip="", shown=None, auto=tr("Automatic")):
    """A number; empty stands for 0 = `auto`."""
    field = panels._number_field(name, value or 0.0, family, tip, shown)
    field.setObjectName("Fission180Shape_" + name)
    field.setPlaceholderText(auto)
    if not value:
        field.clear()
    return field


def _read(field):
    return panels._value(field) if field.text().strip() else 0.0


def _row(layout, field, on):
    """Shows or hides a field with its label."""
    field.setVisible(on)
    label = layout.labelForField(field)
    if label is not None:
        label.setVisible(on)


# -- Shape Criteria --------------------------------------------------------------------------------------
GOALS = (("stiff", tr("Stiffest part at a weight")), ("light", tr("Lightest part that is strong enough")))
SIDE_WORDS = (("+z", tr("Z up")), ("-z", tr("Z down")), ("+y", tr("Y up")), ("-y", tr("Y down")), ("+x", tr("X up")), ("-x", tr("X down")))


class CriteriaPanel(dialogs._SimPanel):
    title = tr("Shape Criteria")
    icon = "sim_shape_criteria"
    last = None

    def __init__(self, doc, study):
        super().__init__(doc, tr("Shape Criteria"))
        CriteriaPanel.last = self
        self.study = study
        self.form.setObjectName("Fission180ShapeCriteria")
        units = panels.doc_units(doc)
        length, self.imperial = units.get("length"), units.get("mass") == "lb"
        self.part_mass = self.shape = None
        try:
            body = shape_study.the_body(study)
            _name, props, _source = panels._sim().study_material(study, body)
            self.shape = bodies.global_shape(body, copy=False)
            self.part_mass = self.shape.Volume * float(props.get("density") or 0.0) * 1e-9
        except Exception as exc:
            log("shape criteria: %s" % exc)  # (which body it is is not known before it is held)
        now = shape_study.criteria(study)
        add = self.layout.addRow
        self.goal = _combo("goal", GOALS, now["goal"], self._changed)
        add(tr("Goal"), self.goal)
        self.target = _combo("target", (("percent", tr("% of the part")), ("mass", tr("Weight"))), now["target"], self._changed)
        add(tr("Target", about="what a study aims at"), self.target)
        self.percent = panels._number_field("percent", now["percent"], "percent", tr("How much of the part's weight stays"))
        self.percent.setObjectName("Fission180Shape_percent")
        add(tr("Keep", about="how much of the part's weight stays"), self.percent)
        self.mass = _field("mass", now["mass"], "mass", tr("What the new part may weigh"), self._mass_unit(), "")
        add(tr("New weight"), self.mass)
        self.weighs = dialogs._note("")
        add("", self.weighs)
        self.safety = panels._number_field("safety", now["safety"], "number", tr("The check of the new part must reach this"))
        self.safety.setObjectName("Fission180Shape_safety")
        add(tr("Safety factor"), self.safety)
        self.movement = _field("movement", now["movement"], "length", tr("No loaded place may move further"), length, tr("No limit"))
        add(tr("May move"), self.movement)
        self.thinnest = _field("thinnest", now["thinnest"], "length", tr("No rib or wall gets thinner than this"), length)
        add(tr("Thinnest rib"), self.thinnest)
        self.detail = _combo("detail", [(k, {"coarse": tr("Coarse (quick)"), "medium": tr("Medium"), "fine": tr("Fine (slow)")}[k])
                                        for k in score.DETAILS], now["detail"], self._changed)
        add(tr("Detail"), self.detail)
        self.cubes = dialogs._note("")
        add("", self.cubes)
        self.make = _combo("make", list(score.MAKE_WORDS.items()), now["make"], self._changed)
        add(tr("Made", about="how the part is made"), self.make)
        self.up = _combo("up", SIDE_WORDS, now["up"])
        self.up.setToolTip(tr("Which side of the part looks up in the printer"))
        add(tr("Printed with"), self.up)
        self.overhang = panels._number_field("overhang", now["overhang"], "angle", tr("The flattest underside your printer makes without support"))
        self.overhang.setObjectName("Fission180Shape_overhang")
        add(tr("Steepest overhang"), self.overhang)
        self.ways = QtWidgets.QWidget()
        grid = QtWidgets.QGridLayout(self.ways)
        grid.setContentsMargins(0, 0, 0, 0)
        self.sides = {}
        for i, side in enumerate(score.SIDES):
            tick = _tick("way_" + side, side.upper(), side in now["ways"], tr("The cutter can come from this side"), self._changed)
            grid.addWidget(tick, i // 2, i % 2)
            self.sides[side] = tick
        add(tr("Milled from"), self.ways)
        self.tool = _field("tool", now["tool"], "length", tr("The cutter's diameter"), length, tr("Any", about="a cutter of any size"))
        add(tr("Cutter", about="the milling tool itself"), self.tool)
        self.along = _combo("along", (("x", "X"), ("y", "Y"), ("z", "Z")), now["along"])
        add(tr("Cut along"), self.along)
        self.keep = _tick("keep_loaded", tr("Keep what is held or loaded"), now["keep_loaded"],
                          tr("The faces of the constraints and loads stay as they are"), self._changed)
        add(self.keep)
        self.depth = _field("depth", now["depth"], "length", tr("How deep under those faces the material stays"), length)
        add(tr("How deep"), self.depth)
        self.finish_layout()
        for field in (self.percent, self.mass, self.thinnest):
            field.textChanged.connect(self._changed)
        self._changed()

    def _mass_unit(self):
        return score.weight_unit(self.part_mass or 0.01, self.imperial)

    def values(self):
        out = {k: getattr(self, k).currentData() for k in ("goal", "target", "detail", "make", "up", "along")}
        for key in ("percent", "safety", "overhang"):
            out[key] = panels._value(getattr(self, key))
        for key in ("mass", "movement", "thinnest", "tool", "depth"):
            out[key] = _read(getattr(self, key))
        out["ways"] = [side for side, tick in self.sides.items() if tick.isChecked()]
        out["keep_loaded"] = self.keep.isChecked()
        return out

    def _changed(self, *_args):
        try:
            stiff = self.goal.currentData() == "stiff"
            percent = self.target.currentData() == "percent"
            make = self.make.currentData()
            for field, on in ((self.target, stiff), (self.percent, stiff and percent), (self.mass, stiff and not percent),
                              (self.up, make == "print"), (self.overhang, make == "print"),
                              (self.ways, make == "mill"), (self.tool, make == "mill"), (self.along, make == "cut"),
                              (self.depth, self.keep.isChecked())):
                _row(self.layout, field, on)
            self._say()
        except Exception as exc:
            warn("Shape Criteria: %s" % exc)

    def _say(self):
        text, cubes = "", ""
        try:
            values = score.options(dict(shape_study.criteria(self.study), **self.values()))
        except core.SimulationError:
            values = None
        if self.part_mass:
            text = tr("The part weighs {weight} now.", weight=score.weight_text(self.part_mass, self.imperial))
            if values and values["goal"] == "stiff":
                share = score.share(values, self.part_mass)
                text = tr("The part weighs {weight} now; the new one {new} ({percent} %).", weight=score.weight_text(self.part_mass, self.imperial),
                          new=score.weight_text(self.part_mass * share, self.imperial), percent=core.fmt(share * 100, 3))
        if self.shape is not None and values:
            box = self.shape.BoundBox
            h = score.cube_size(self.shape.Volume, (box.XLength, box.YLength, box.ZLength), values)
            count = float("%.2g" % (self.shape.Volume / h**3))
            unit = panels.doc_units(self.doc)["length"]
            cubes = trn(
                "About {n} cube of {size}; thinnest rib {thickness}.",
                "About {n} cubes of {size}; thinnest rib {thickness}.",
                count, n=typed_number.counted(count), size=panels.score.format_quantity(h, "length", 2, unit), thickness=panels.score.format_quantity(max(score.LEAST_ACROSS * h, values["thinnest"]), "length", 2, unit),
            )
        self.weighs.setText(text)
        self.weighs.setVisible(bool(text))
        self.cubes.setText(cubes)
        self.cubes.setVisible(bool(cubes))

    def apply(self):
        if not bodies.alive(self.study):
            return tr("The study is gone (undone or deleted).")
        values = self.values()
        if values["make"] == "mill" and not values["ways"]:
            return tr("Tick at least one side the cutter comes from.")
        low, high = 1.0, 100.0
        if values["goal"] == "stiff" and values["target"] == "percent" and not low <= values["percent"] <= high:
            return tr("Keep between 1 and 100 % of the part.")
        if not 0 < values["safety"] <= core.SAFETY_CAP:
            return score.SAFETY_WISH
        found = score.problems(score.options(values), self.part_mass, self.imperial)
        if found:
            return found[0]
        shape_study.set_criteria(self.study, values)
        log("shape criteria of %s: %s" % (self.study.Label, score.words(shape_study.criteria(self.study))))
        return None


# -- Symmetry ---------------------------------------------------------------------------------------------
class SymmetryPanel(dialogs._SimPanel):
    title = tr("Symmetry")
    icon = "sim_shape_symmetry"
    last = None

    def __init__(self, doc, study):
        super().__init__(doc, tr("Shape Symmetry"))
        SymmetryPanel.last = self
        self.study, self.drawn, self.shape = study, None, None
        self.form.setObjectName("Fission180ShapeSymmetry")
        self.layout.addRow(dialogs._note(tr("Both sides of a middle plane become the same. Choose up to three.")))
        now = shape_study.criteria(study)["mirror"]
        self.ticks = []
        for axis, text in zip("xyz", (tr("Left and right (X)"), tr("Front and back (Y)"), tr("Top and bottom (Z)"))):
            tick = _tick("mirror_" + axis, text, now["xyz".index(axis)], changed=self._draw)
            self.layout.addRow(tick)
            self.ticks.append(tick)
        self.finish_layout()
        try:
            from . import shape_study_view as view

            self.shape = bodies.global_shape(shape_study.the_body(study), copy=False)
            self.frame = shape_setup.frame_of(self.shape)
            self.drawn = view.Drawn(doc)
        except Exception as exc:
            log("symmetry planes not drawn: %s" % exc)
        self._draw()

    def _draw(self, *_args):
        try:
            if self.drawn is not None:
                from . import shape_study_view as view

                self.drawn.show(view.symmetry_nodes(self.shape, self.frame, [t.isChecked() for t in self.ticks]))
        except Exception as exc:
            warn("Symmetry: %s" % exc)

    def apply(self):
        if not bodies.alive(self.study):
            return tr("The study is gone (undone or deleted).")
        shape_study.set_criteria(self.study, {"mirror": [t.isChecked() for t in self.ticks]})
        return None

    def cleanup(self):
        if self.drawn is not None:
            self.drawn.remove()
            self.drawn = None
        super().cleanup()


# -- Preserve Region ----------------------------------------------------------------------------------------
SHAPES = (("faces", tr("Faces, some depth")), ("box", tr("Box")), ("cylinder", tr("Cylinder")), ("sphere", tr("Sphere")))


class RegionPanel(pickpanel.PickPanel):
    simulation_dialog = True
    title = tr("Preserve Region")
    icon = "sim_preserve"
    last = None

    def __init__(self, doc, study, item=None, initial=()):
        super().__init__(doc, self.title)
        RegionPanel.last = self
        sim = panels._sim()
        self.study, self.item, self.drawn = study, item, None
        self.form.setObjectName("Fission180ShapeRegion")
        self.known = {b.Name for b in sim.study_bodies(study)}
        opts = core.options("preserve", "region", sim.item_data(item)["options"] if item is not None else {})
        self.picks, self.gone = [], 0  # (as the design is now: a face with another name after an edit is found by its shape)
        for obj, names, _moved in sim.resolve_picks(item) if item is not None else ():
            self.picks += [(obj, name) for name in names if name]
            self.gone += not names
        if item is None and initial and any(panels.element_kind(s) != "faces" for _o, s in initial):
            opts["shape"] = "cylinder"
        self.shape = _combo("shape", SHAPES, opts["shape"], self._changed)
        self.layout.addRow(tr("Shape"), self.shape)
        self.field = hole_common.SelectionField(self, "picks", tr("Click what must stay"))
        self.field.button.setObjectName("Fission180Shape_pick")
        self.layout.addRow(tr("On", about="the faces something lies on"), self.field.widget)
        unit = panels.doc_units(doc).get("length")
        self.numbers = {}
        rows = [("depth", tr("Depth"), tr("How deep under the faces the material stays"), tr("Two cubes")),
                ("radius", tr("Radius"), "", tr("From the pick")), ("length", tr("Length"), "", tr("From the pick"))]
        for key, label, tip, auto in rows:
            self.numbers[key] = _field("region_" + key, opts[key], "length", tip, unit, auto)
            self.layout.addRow(label, self.numbers[key])
        for i, axis in enumerate("XYZ"):
            self.numbers[axis] = _field("region_" + axis, opts["sizes"][i], "length", tr("The box's size along {axis}", axis=axis), unit, tr("From the pick"))
            self.layout.addRow(axis, self.numbers[axis])
        for one in self.numbers.values():
            one.textChanged.connect(lambda _t: self.schedule())
        self.finish_layout()
        try:
            from . import shape_study_view as view

            self.drawn = view.Drawn(doc)
        except Exception as exc:
            log("preserve region not drawn: %s" % exc)
        for obj, short in initial:
            self._take(obj, short)
        self.start_picking()
        self.field.set_active(True)
        self._changed()

    # -- picking
    def allow(self, obj, short):
        kind = panels.element_kind(short)
        if obj is None or kind is None or (self.shape.currentData() == "faces" and kind != "faces"):
            return False
        body = bodies.body_of(obj)
        return body is not None and body.Name in self.known

    def _take(self, obj, short):
        if not self.allow(obj, short):
            return False
        found = panels.body_pick(obj, short)
        if found is None:
            return False
        if found in self.picks:
            self.picks.remove(found)
        elif self.shape.currentData() == "faces":
            self.picks.append(found)
        else:
            self.picks = [found]  # (a box, cylinder or sphere stands on one)
        return True

    def picks_changed(self, added, dropped):
        changed = False
        for obj, short, _point in dropped:
            found = panels.body_pick(obj, short) if short else None
            if found in self.picks:
                self.picks.remove(found)
                changed = True
        for obj, short, _point in added:
            changed = self._take(obj, short) or changed
        if changed:
            self._sync()
            self._changed()
        return changed

    def shown(self):
        return [((getattr(b, "Tip", None) or b), [s]) for b, s in self.picks if bodies.alive(b)]

    def activate(self, _role):
        self.field.set_active(True)

    def clear_field(self, _role):
        self.picks = []
        self._sync()
        self._changed()

    # -- what it comes to
    def options(self):
        out = {"shape": self.shape.currentData(), "sizes": [_read(self.numbers[a]) for a in "XYZ"]}
        out.update((k, _read(self.numbers[k])) for k in ("depth", "radius", "length"))
        return out

    def _changed(self, *_args):
        try:
            shape = self.shape.currentData()
            if shape == "faces":
                left = [p for p in self.picks if panels.element_kind(p[1]) == "faces"]
            else:
                left = self.picks[-1:]
            if left != self.picks:
                self.picks = left
                self._sync()
            wanted = {"faces": ("depth",), "box": tuple("XYZ"), "cylinder": ("radius", "length"), "sphere": ("radius",)}[shape]
            for key, field in self.numbers.items():
                _row(self.layout, field, key in wanted)
            words = [tfmt("{body} {face}", body=b.Label, face=s) for b, s in self.picks]
            self.field.set_text(tjoin(", ", words) if len(words) < 3 else trn("{n} face", "{n} faces", len(words)) if words else None)
            self.schedule()
        except Exception as exc:
            warn("Preserve Region: %s" % exc)

    def problem(self):
        if not self.picks:
            if self.gone:
                return tr("What this region was on is gone from the design: click what must stay.")
            return tr("Click the faces that must stay.") if self.shape.currentData() == "faces" else tr("Click a hole, a face, an edge or a corner.")
        found = core.check("preserve", "region", self.options(), panels._sim().describe_picks(self.picks))
        return found[0] if found else ""

    def _preview(self):
        try:
            why = self.problem()
            self.say(why, bool(why and (self.picks or self.gone)))
            if self.drawn is None:
                return
            if why:
                self.drawn.show()
                return
            from . import shape_study_view as view

            elements = [bodies.global_shape(b, copy=False).getElement(s) for b, s in self.picks]
            self.drawn.show(view.region_nodes(self.study, self.options(), elements))
        except core.SimulationError as exc:
            self.say(str(exc), True)
        except Exception as exc:
            warn("Preserve Region: %s" % exc)
            self.say(tr("This region cannot be drawn: {error}", error=exc), True)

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
        sim = panels._sim()
        try:
            if not bodies.alive(self.study):
                self.say(tr("The study is gone (undone or deleted)."), True)
                return False
            why = self.problem()
            if why:
                self.say(why, True)
                return False
            if self.item is None:
                made = sim.add_item(self.study, "preserve", "region", self.picks, self.options())
            else:
                made = self.item
                sim.update_item(made, self.picks, self.options())
        except core.SimulationError as exc:
            self.say(str(exc), True)
            return False
        except Exception as exc:
            warn("Preserve Region: %s" % exc)
            self.say(tr("It could not be kept: {error}", error=exc), True)
            return False
        self.finish_ok()
        log("%s: %s" % (made.Label, core.describe("preserve", "region", self.options())))
        simulation_ui.refresh()
        return True

    def reject(self):
        done = super().reject()
        simulation_ui.refresh()
        return done

    def cleanup(self):
        if self.drawn is not None:
            self.drawn.remove()
            self.drawn = None
        super().cleanup()


# -- opening them ---------------------------------------------------------------------------------------------
def _open(make, study, *args):
    if not commands.finish_open_dialog() or dialogs._busy(study):
        return None
    try:
        panel = make(study.Document, study, *args)
    except Exception as exc:
        warn("%s: %s" % (make.title, exc))
        return None
    Gui.Control.showDialog(panel)
    return panel


def open_criteria(study):
    return _open(CriteriaPanel, study)


def open_symmetry(study):
    return _open(SymmetryPanel, study)


def open_region(study, item=None):
    initial = panels._initial_picks(study.Document) if item is None else ()
    return _open(RegionPanel, study, item, initial)


def try_again(study, percent, detail=None):
    """The button under a weak result: the stiffest part at this weight (or the same on finer cubes), solved at once."""
    from . import simulation_solve_dialog

    new = {"detail": detail} if detail else {"goal": "stiff", "target": "percent", "percent": float(percent)}
    dialogs._transaction(study.Document, tr("Shape Criteria"), lambda: shape_study.set_criteria(study, new))
    simulation_solve_dialog.start([study])


def create_body(study, kind="solid"):
    """Create Body: the step in the design, and the solve of the study that checks it."""
    from . import shape_study_body, simulation, simulation_solve_dialog

    if simulation.out_of_date(study):
        commands.tell(tr("The design or the study changed after the solve: solve again first."))
        return None
    body, checked = shape_study_body.create(study, kind)
    if checked is not None:
        simulation_solve_dialog.start([checked])
    commands.tell(tr("{body} is in the design; the original is hidden.", body=body.Label))
    return body


# -- commands (in simulation_ui.COMMANDS) ----------------------------------------------------------------------
class _ShapeCommand(simulation_ui._SetupCommand):
    def run(self):
        study = simulation_ui.require_study()
        if study is not None:
            self.open(study)


class RegionCommand(_ShapeCommand):
    TEXT, ICON = tr("Preserve Region"), "sim_preserve"
    TIP = tr("An area of the part that must stay: picked faces, or a box, cylinder or sphere about a hole")
    open = staticmethod(open_region)


class SymmetryCommand(_ShapeCommand):
    TEXT, ICON = tr("Symmetry"), "sim_shape_symmetry"
    TIP = tr("The new shape is the same on both sides of one, two or three middle planes")
    open = staticmethod(open_symmetry)


class CriteriaCommand(_ShapeCommand):
    TEXT, ICON = tr("Shape Criteria"), "sim_shape_criteria"
    TIP = tr("The weight you want, how strong it must be, how fine it is worked out and how the part will be made")
    open = staticmethod(open_criteria)


class CreateCommand(_ShapeCommand):
    TEXT, ICON = tr("Create Body"), "sim_shape_create"
    TIP = tr("Put the new shape in the design as a body, with the Static Stress study that checked it")
    KIND = "solid"

    def IsActive(self):
        if not super().IsActive():
            return False
        study = simulation_ui.active_study()
        return study is not None and shape_study.is_shape(study) and bool(shape_study.found(study))

    def open(self, study):
        create_body(study, self.KIND)


class CreateMeshCommand(CreateCommand):
    TEXT = tr("Create Mesh Body")
    TIP = tr("The fine smooth surface as a mesh body, for a 3D printer")
    KIND = "mesh"


COMMANDS = {
    "Fission180_SimPreserveRegion": RegionCommand,
    "Fission180_SimShapeSymmetry": SymmetryCommand,
    "Fission180_SimShapeCriteria": CriteriaCommand,
    "Fission180_SimShapeCreate": CreateCommand,
    "Fission180_SimShapeCreateMesh": CreateMeshCommand,
}
for _name, _command in COMMANDS.items():
    _command.NAME = _name
simulation_ui.COMMANDS.update(COMMANDS)
