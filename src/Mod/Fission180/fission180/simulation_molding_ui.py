# SPDX-License-Identifier: LGPL-2.1-or-later
"""The dialogs of an Injection Molding study: Injection Locations (all the places where the plastic comes
in, clicked on the part), Process Settings and Setup Summary. The rules are simulation_molding_core.py's,
the study's side is simulation_molding.py's."""

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies, commands, hole_common, layout_items, log, pickpanel, ui_icon, warn
from . import simulation_core as core
from . import simulation_dialogs as dialogs
from . import simulation_molding as engine
from . import simulation_molding_core as molding
from . import simulation_panels as panels
from . import simulation_results_core as rcore
from .compat import QtWidgets
from .i18n import tfmt, tjoin, tr, trn

TITLE = tr("Injection Locations")


def _sim():
    from . import simulation

    return simulation


def heat_unit(doc):
    return "°F" if panels.doc_units(doc).get("length") in ("in", "ft") else "°C"


def only_known_plastics(panel):
    """Study Materials of an Injection Molding study: what cannot be estimated is greyed, with why."""
    for combo in panel.combos:
        for k in range(1, combo.count()):
            if combo.itemData(k) not in molding.PLASTICS:
                item = combo.model().item(k)
                item.setEnabled(False)
                item.setToolTip(molding.no_data(combo.itemText(k)))
    panel.prints.hide()  # (a molded part is not 3D-printed)


# -- Injection Locations ---------------------------------------------------------------------------------
class LocationsPanel(pickpanel.PickPanel):
    """Every place of the active load case: a click on the part adds one, Delete takes the one of the list
    out, X / Y / Z put it exactly somewhere (the nearest point of the part). OK is one undo step."""

    simulation_dialog = True
    title = TITLE
    icon = "sim_injection"
    last = None

    def __init__(self, doc, study, item=None):
        super().__init__(doc, TITLE)
        LocationsPanel.last = self
        self.study = study
        sim = _sim()
        self.study_names = {b.Name for b in sim.chosen_bodies(study)}
        self.places = (
            []
        )  # {"item": the load it is or None, "pick": (body, element name), "at": shares}
        self.lost = 0
        self.current = 0
        for old in self._stored():
            at = core.options("load", molding.LOCATION, sim.item_data(old)["options"])["at"]
            pick = next(((o, names[0]) for o, names, _m in sim.resolve_picks(old) if names), None)
            if pick is None:
                self.lost += 1
            elif old is item:
                self.current = len(self.places)
            self.places.append({"item": old, "pick": pick, "at": at})
        self.form.setObjectName("Fission180SimInjectionLocations")
        self.list = QtWidgets.QListWidget()
        self.list.setObjectName("Fission180Sim_locations")
        self.list.setMaximumHeight(120)
        self.list.currentRowChanged.connect(self._row_changed)
        self.layout.addRow(self.list)
        self.remove = QtWidgets.QPushButton(tr("Delete"))
        self.remove.setObjectName("Fission180Sim_location_delete")
        self.remove.setToolTip(tr("Take the location marked in the list out"))
        self.remove.clicked.connect(self._delete)
        self.layout.addRow(self.remove)
        self.fields = {}
        unit = panels.doc_units(doc).get("length")
        for axis in "xyz":
            field = panels._number_field(
                "p" + axis,
                0.0,
                "length",
                tr("Where the marked location is. It moves to the nearest point of the part"),
                unit,
            )
            field.editingFinished.connect(self._typed)
            self.fields[axis] = field
            self.layout.addRow(axis.upper(), field)
        note = QtWidgets.QLabel(
            tr("Good places: in the middle of the part, so that every way is short; on a thick wall; not on a "
            "face people look at.")
        )
        note.setWordWrap(True)
        note.setStyleSheet(panels.HINT_STYLE)
        self.layout.addRow(note)
        self.finish_layout()
        self.start_picking()
        self._show()
        self.schedule()

    def _stored(self):
        """All of them, those that are suppressed too (they stay as they are)."""
        sim = _sim()
        case = sim.active_case(self.study)
        return [
            i
            for i in sim.items(self.study, "load", case)
            if sim.item_data(i)["kind"] == molding.LOCATION
        ]

    # -- the list --------------------------------------------------------------------------------------
    def _point(self, row):
        if row["pick"] is None:
            return None
        try:
            return engine.place_on(row["pick"][0], row["pick"][1], row["at"])
        except Exception:
            return None

    def _text(self, number, row):
        point = self._point(row)
        if point is None:
            return tr("{number}: what it was on is gone", number=number)
        unit = panels.doc_units(self.doc).get("length")
        where = ", ".join(
            panels.score.format_quantity(round(v, 6), "length", 4, unit)
            for v in (point.x, point.y, point.z)
        )
        if row["item"] is not None and row["item"].Suppressed:
            return tr("{number}: {place} (suppressed)", number=number, place=where)
        return "%d: %s" % (number, where)

    def _show(self):
        """The list, the numbers and the buttons as the places are now."""
        self.current = min(max(self.current, 0), max(len(self.places) - 1, 0))
        self.list.blockSignals(True)
        try:
            self.list.clear()
            for number, row in enumerate(self.places, 1):
                self.list.addItem(self._text(number, row))
            if self.places:
                self.list.setCurrentRow(self.current)
        finally:
            self.list.blockSignals(False)
        self._show_numbers()

    def _show_numbers(self):
        point = self._point(self.places[self.current]) if self.places else None
        self.remove.setEnabled(bool(self.places))
        for axis, field in self.fields.items():
            field.setEnabled(point is not None)
            if point is None:
                field.clear()
            else:
                panels._put(field, round(getattr(point, axis), 6))

    def _row_changed(self, row):
        try:
            if row >= 0:
                self.current = row
                self._show_numbers()
                self.schedule()
        except Exception as exc:
            warn("%s: %s" % (TITLE, exc))

    def _delete(self, *_a):
        try:
            if self.places:
                del self.places[self.current]
                self._show()
                self.schedule()
        except Exception as exc:
            warn("%s: %s" % (TITLE, exc))

    def _typed(self):
        """X, Y or Z was typed: the location goes to the nearest point of its body."""
        try:
            if self._closed or not self.places or self.places[self.current]["pick"] is None:
                return
            row = self.places[self.current]
            now = self._point(row)
            try:
                want = App.Vector(*[panels._value(self.fields[a]) for a in "xyz"])
            except core.SimulationError as exc:
                self.say(str(exc), error=True)
                return
            if now is None or (want - now).Length < 1e-6:
                return
            row["pick"], row["at"] = engine.nearest(row["pick"][0], want)
            self._show()
            self.schedule()
        except Exception as exc:
            warn("%s: %s" % (TITLE, exc))

    # -- picking ---------------------------------------------------------------------------------------
    def start_picking(self):
        super().start_picking()
        try:
            if self.gate is not None:
                hole_common.remove_gate(self.gate)
            self.gate = panels._Gate(self)
            Gui.Selection.addSelectionGate(self.gate)
        except Exception as exc:
            warn("%s: selection filter unavailable: %s" % (TITLE, exc))

    def allow(self, obj, short):
        if obj is None or panels.element_kind(short) != "faces":
            return False
        body = bodies.body_of(obj)
        return body is not None and body.Name in self.study_names

    def picks_changed(self, added, dropped):
        changed = False
        for obj, short, point in added:
            changed = self.add(obj, short, point) or changed
        return changed

    def add(self, obj, short, point):
        """A new location where the person clicked."""
        if not self.allow(obj, short):
            return False
        pick = panels.body_pick(obj, short)
        if pick is None:
            return False
        at = engine.at_of(pick[0], pick[1], App.Vector(point)) if point is not None else None
        self.places.append({"item": None, "pick": pick, "at": at})
        self.current = len(self.places) - 1
        self._show()
        return True

    def shown(self):
        return (
            []
        )  # (the places are marked by their glyphs, so a second click on a face is a second place)

    # -- preview, OK -----------------------------------------------------------------------------------
    def _preview(self):
        rows = [(r["pick"], r["at"]) for r in self.places if r["pick"] is not None]
        panels._glyphs().preview_locations(self.doc, rows)
        problem = self._problem()
        if problem and self.places:
            self.say(problem, error=True)
        elif not self.places:
            self.say(tr("Click on the part where the plastic comes in."))
        else:
            self.say(tr("Click for one more, or press OK."))

    def _problem(self):
        gone = sum(1 for r in self.places if r["pick"] is None)
        if gone:
            return trn(
                "What one location was on is gone (the design changed): delete it and click again.",
                "What {n} locations were on is gone (the design changed): delete them and click again.",
                gone,
            )
        return ""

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
        self._typed()
        try:
            if not bodies.alive(self.study):
                self.say(tr("The study is gone (undone or deleted)."), error=True)
                return False
            problem = self._problem()
            if problem:
                self.say(problem, error=True)
                return False
            first = not self._stored()
            self.made = self._keep()
        except core.SimulationError as exc:
            self.say(str(exc), error=True)
            return False
        except Exception as exc:
            warn("%s: %s" % (TITLE, exc))
            self.say(tr("It could not be kept: {error}", error=str(exc)), error=True)
            return False
        self.finish_ok()
        if first and self.made:
            commands.tell(molding.NEXT_READY)
        log("injection locations of %s: %d" % (self.study.Label, len(self.made)))
        panels._ui().refresh()
        return True

    def _keep(self):
        """The study's loads become the places of the list; only what changed is touched."""
        sim = _sim()
        kept = {r["item"].Name for r in self.places if r["item"] is not None}
        for old in self._stored():
            if old.Name not in kept:
                sim.delete_item(old)
        out = []
        for row in self.places:
            item, opts = row["item"], {"at": row["at"]}
            if item is None:
                item = sim.add_item(self.study, "load", molding.LOCATION, [row["pick"]], opts)
            else:
                now = core.options("load", molding.LOCATION, sim.item_data(item)["options"])["at"]
                if [row["pick"]] != sim._picks(item.References) or row["at"] != now:
                    sim.update_item(item, refs=[row["pick"]], opts=opts)
            out.append(item)
        return out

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


def open_locations(study, item=None):
    if not commands.finish_open_dialog() or dialogs._busy(study):
        return None
    try:
        panel = LocationsPanel(study.Document, study, item)
    except Exception as exc:
        warn("%s: %s" % (TITLE, exc))
        return None
    return dialogs._show_panel(panel)


# -- Process Settings ------------------------------------------------------------------------------------
class ProcessPanel(dialogs._SimPanel):
    """How the machine works: a value that is not typed is the plastic's own, or the solver's."""

    title = tr("Process Settings")
    icon = "sim_process"
    last = None

    def __init__(self, doc, study):
        super().__init__(doc, "Process Settings")  # no-tr (the undo step)
        ProcessPanel.last = self
        self.study = study
        sim = _sim()
        self.base = sim.settings(study)["molding"]
        self.plastic = None
        for body in sim.study_bodies(study):
            self.plastic = engine.plastic_of(study, body)[1]
        known = self.plastic or molding.PLASTICS[molding.DEFAULT_PLASTIC]
        self.heat = heat_unit(doc)
        self.form.setObjectName("Fission180SimProcessSettings")
        self.time = QtWidgets.QComboBox()
        self.time.setObjectName("Fission180SimInjectionTime")
        self.time.addItem(tr("Automatic"), "automatic")
        self.time.addItem(tr("Specified"), "specified")
        self.time.setToolTip(tr("Automatic: the time that needs the least pressure"))
        self.layout.addRow(tr("Injection Time"), self.time)
        typed = self.base["injection_time"]
        self.seconds = dialogs._spin(
            "Fission180SimInjectionSeconds",
            molding.SHORTEST,
            molding.LONGEST,
            typed or 1.0,
            2,
            " s",
            0.1,
            tr("From the moment the melt comes in until the part is full"),
        )
        self.layout.addRow(tr("Time"), self.seconds)
        self.time.setCurrentIndex(1 if typed else 0)
        self.time.currentIndexChanged.connect(self._time_changed)
        self.temperatures = {}
        for key, words, span, tip in (
            (
                "melt_temperature",
                tr("Melt Temperature"),
                known["melt"],
                tr("Of the plastic as it comes in"),
            ),
            (
                "mold_temperature",
                tr("Mold Surface Temperature"),
                known["mold"],
                tr("Of the steel the plastic touches"),
            ),
        ):
            self._temperature(key, words, span, tip, known["name"])
        self.pressure_unit = panels.doc_units(doc).get("pressure", "MPa")
        self.factor = panels.score.unit_factor("pressure", self.pressure_unit) or 1.0
        self.pressure = dialogs._spin(
            "Fission180SimMaxPressure",
            1.0 / self.factor,
            molding.MOST_PRESSURE / self.factor,
            self.base["max_pressure"] / self.factor,
            0,
            " " + self.pressure_unit,
            10.0 / self.factor if self.factor > 0.5 else 1000.0,
            tr("What the machine can push with at most. Ask your molder; 180 MPa is usual"),
        )
        self._pressure_shown = self.pressure.value()
        self.layout.addRow(tr("Maximum Injection Pressure"), self.pressure)
        self.opening = QtWidgets.QComboBox()
        self.opening.setObjectName("Fission180SimMoldOpening")
        for key, words in molding.OPENINGS:
            self.opening.addItem(words, key)
        self.opening.setCurrentIndex(max(self.opening.findData(self.base["opening"]), 0))
        self.opening.setToolTip(
            tr("The way the two halves of the mold come apart: for the force that holds them shut and for where "
            "air can get out. Automatic: X, Y or Z, where the part is seen largest; a component that is turned: "
            "square to its largest flat side")
        )
        self.layout.addRow(tr("Mold Opens Along"), self.opening)
        for words, name in (
            (tr("Packing"), "Fission180SimPacking"),
            (tr("Warping"), "Fission180SimWarping"),
        ):
            title, grey = dialogs._note(words), dialogs._note(tr("Not estimated"))
            grey.setObjectName(name)
            for label in (title, grey):
                label.setToolTip(molding.NO_WARP)
            self.layout.addRow(title, grey)
        self.reset = QtWidgets.QPushButton(tr("Reset to Default"))
        self.reset.setObjectName("Fission180SimProcessReset")
        self.reset.clicked.connect(self._reset)
        self.layout.addRow(self.reset)
        self.layout.addRow(dialogs._note(molding.LEFT_OUT))
        self.finish_layout()
        self._time_changed()

    def _shown(self, celsius):
        return rcore.convert(celsius, self.heat)

    def _temperature(self, key, words, span, tip, name):
        own = molding.middle(span)
        box = dialogs._spin(
            "Fission180Sim_" + key,
            self._shown(0.0),
            self._shown(500.0),
            self._shown(self.base[key] or own),
            0,
            " " + self.heat,
            5.0,
            tfmt(
                "{tip}. {usual}",
                tip=tip,
                usual=tr(
                    "Usual for {plastic}: {least} to {most} {unit}",
                    plastic=name,
                    least=core.fmt(self._shown(span[0])),
                    most=core.fmt(self._shown(span[1])),
                    unit=self.heat,
                ),
            ),
        )
        self.temperatures[key] = (box, box.value(), own)
        self.layout.addRow(words, box)

    def _time_changed(self, *_a):
        self.seconds.setEnabled(self.time.currentData() == "specified")

    def _reset(self, *_a):
        try:
            self.time.setCurrentIndex(0)
            for box, _shown, own in self.temperatures.values():
                box.setValue(self._shown(own))
            self.pressure.setValue(molding.SETTINGS["max_pressure"] / self.factor)
            self.opening.setCurrentIndex(0)
        except Exception as exc:
            warn("Process Settings: %s" % exc)

    def values(self):
        out = dict(self.base)
        fixed = self.time.currentData() == "specified"
        out["injection_time"] = float(self.seconds.value()) if fixed else 0.0
        for key, (box, shown, own) in self.temperatures.items():
            half = 0.51 * 10 ** -box.decimals()
            if abs(box.value() - self._shown(own)) <= half:
                out[key] = 0.0  # (the plastic's own, whatever plastic it is)
            elif box.value() != shown:
                out[key] = rcore.to_base(box.value(), self.heat)
        if self.pressure.value() != self._pressure_shown:
            out["max_pressure"] = float(self.pressure.value()) * self.factor
        out["opening"] = self.opening.currentData()
        return out

    def apply(self):
        if not bodies.alive(self.study):
            return tr("The study is gone (undone or deleted).")
        _sim().set_settings(self.study, {"molding": self.values()})
        log("process settings of %s changed" % self.study.Label)
        return None


def open_process(study):
    if not commands.finish_open_dialog() or dialogs._busy(study):
        return None
    return dialogs._show_panel(ProcessPanel(study.Document, study))


# -- Setup Summary ---------------------------------------------------------------------------------------
def summary_rows(study):
    """[(title, text, what its Edit opens or None, "ok" / "error" / "warning", the sentence why)] of what the
    study will be solved with."""
    sim = _sim()
    doc = study.Document
    found = sim.study_bodies(study)
    case = sim.active_case(study)
    places = engine.locations(study, case)
    heat = heat_unit(doc)
    warm = lambda t: "%s %s" % (core.fmt(rcore.convert(t, heat)), heat)  # noqa: E731
    now = engine.process(study)
    plastic = engine.plastic_of(study, found[0])[1] if found else None
    said = {"body": [], "plastic": [], "places": [], "melt": [], "mold": []}
    for level, text in engine.checks(study, case):
        key = "plastic"
        for word, where in (
            (molding.NO_LOCATION, "places"),
            ("is for one part", "body"),  # no-tr
            ("Melt Temperature", "melt"),  # no-tr
            ("Mold Surface Temperature", "mold"),  # no-tr
            ("The mold is at", "mold"),  # no-tr
        ):
            if word in text:
                key = where
        said[key].append((level, text))
    lost = sum(1 for item in places if engine.place_of(item) is None)
    if lost:
        said["places"].append(("error", tr("What a location was on is gone: edit it and click again.")))
    own = sim.settings(study)["molding"]
    rows = [
        (tr("Target Body"), ", ".join(b.Label for b in found) or tr("None"), None, "body"),
        (tr("Material"), plastic["name"] if plastic else tr("No flow data"), "materials", "plastic"),
        (tr("Injection Locations"), str(len(places)) if places else tr("None"), "locations", "places"),
        (
            tr("Injection Time"),
            molding.seconds(own["injection_time"]) if own["injection_time"] else tr("Automatic"),
            "process",
            None,
        ),
        (tr("Melt Temperature"), warm(now["melt"]) if now else "", "process", "melt"),
        (tr("Mold Surface Temperature"), warm(now["mold"]) if now else "", "process", "mold"),
    ]
    out = []
    for title, text, opens, key in rows:
        problems = said.get(key, [])
        level = "ok"
        if problems:
            level = "error" if any(p[0] == "error" for p in problems) else "warning"
        out.append((title, text, opens, level, tjoin(" ", [p[1] for p in problems])))
    return out


class SummaryDialog(dialogs.FocusBack, QtWidgets.QDialog):
    """What the study will be solved with, a mark on each row, a button to change it."""

    def __init__(self, study):
        super().__init__(Gui.getMainWindow())
        self.study = study
        self.setObjectName("Fission180SimSetupSummary")
        self.setWindowTitle(tr("Setup Summary"))
        outer = QtWidgets.QVBoxLayout(self)
        outer.addWidget(QtWidgets.QLabel(study.Label))
        grid = QtWidgets.QGridLayout()
        layout_items.add_layout(outer, grid)
        self.buttons, self.rows = {}, summary_rows(study)
        for k, (title, text, opens, level, why) in enumerate(self.rows):
            mark = QtWidgets.QLabel()
            name = {"ok": "ok", "error": "error", "warning": "warn"}[level]
            mark.setPixmap(ui_icon("sim_precheck_" + name).pixmap(18, 18))
            grid.addWidget(mark, 2 * k, 0)
            grid.addWidget(QtWidgets.QLabel(title), 2 * k, 1)
            grid.addWidget(QtWidgets.QLabel(text), 2 * k, 2)
            if opens:
                button = QtWidgets.QPushButton(tr("Edit"))
                button.setObjectName("Fission180SimSummary_" + title.replace(" ", ""))
                button.setAutoDefault(False)
                button.clicked.connect(lambda _on=False, what=opens: self._open(what))
                grid.addWidget(button, 2 * k, 3)
                self.buttons[title] = button
            if why:
                grid.addWidget(
                    dialogs._note(
                        why, dialogs.ERROR_STYLE if level == "error" else dialogs.NOTE_STYLE
                    ),
                    2 * k + 1,
                    1,
                    1,
                    3,
                )
        grid.setColumnStretch(2, 1)
        outer.addWidget(dialogs._note(molding.LIMITS))
        box = QtWidgets.QHBoxLayout()
        box.addStretch(1)
        self.solve = QtWidgets.QPushButton(tr("Solve"))
        self.solve.setObjectName("Fission180SimSummarySolve")
        ready = all(r[3] != "error" for r in self.rows)
        self.solve.setEnabled(ready)
        self.solve.setAutoDefault(ready)  # (greyed, it does not look like the one to press)
        self.solve.clicked.connect(lambda: self._open("solve"))
        close = QtWidgets.QPushButton(tr("Close"))
        close.setObjectName("Fission180SimSummaryClose")
        close.clicked.connect(self.reject)
        box.addWidget(self.solve)
        box.addWidget(close)
        layout_items.add_layout(outer, box)
        self.setMinimumWidth(460)

    def _open(self, what):
        try:
            self.accept()
            if not bodies.alive(self.study):
                commands.tell(tr("The study is gone (undone or deleted)."))
            elif what == "materials":
                dialogs.open_materials(self.study)
            elif what == "locations":
                open_locations(self.study)
            elif what == "process":
                open_process(self.study)
            else:
                Gui.runCommand("Fission180_SimSolve")
        except Exception as exc:
            warn("Setup Summary: %s" % exc)


def open_summary(study):
    if not commands.finish_open_dialog():
        return None
    old = summary_dialog()
    if old is not None:
        old.reject()
    dialog = SummaryDialog(study)
    dialog.show()
    return dialogs._keep(dialog)


def summary_dialog():
    """The Setup Summary that is open, or None (tests)."""
    for dialog in dialogs.OPEN["dialogs"]:
        if dialogs._alive(dialog) and isinstance(dialog, SummaryDialog) and dialog.isVisible():
            return dialog
    return None
