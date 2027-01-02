# SPDX-License-Identifier: LGPL-2.1-or-later
"""INSERT > Hardware...: put a standard part into the design (a screw, a set screw, a
shoulder screw, a nut, a washer, an O-ring, a ball bearing, a retaining ring, a pin, a key, a
standoff, a heat-set insert, a magnet), metric or inch, and make the hole it needs, in one
step (hardware.py does the work). It stands in for Fusion's Insert McMaster-Carr Component and
Insert Fastener with Fission 180's own offline parts.

1. Pick what: type words and a size into Search ("set screw m3", "6202", "o-ring 012",
   "1/4-20 pan") and click a result, or use Units, Type, Standard, Size and Length. Thread
   offers a size's fine pitch, Modeled threads cuts the real thread (off: a plain
   cylinder, like Fusion's cosmetic threads).
2. Place on: click a hole (its rim, its wall, its countersink or chamfer), a round edge, a
   shaft, a flat face or a sketch point (the part stands on it along the sketch's normal,
   jointed to the point); a nut or a washer also goes onto a screw put in by Hardware (on its
   axis, past the parts it holds and the washers already on it, jointed to the screw). A
   see-through copy of the part shows under the pointer where a click would put it
   (hardware_preview.py). On a hole the part goes on its axis and takes the hole's size by
   itself (Fusion's Size Automatic), a countersunk head seats in the countersink, a head in
   its counterbore; every other hole like it on that face is filled too (All holes like it:
   Fusion's Select Similar), each further hole clicked gets one more (a hole clicked again
   is emptied). A flat face: the part goes where it was clicked. Nothing clicked: OK puts
   the part at the origin and opens Move (as Fusion's Insert McMaster-Carr Component does).
3. "Make the hole too" (on for a flat face, off by itself on a hole that is there) drills
   the matching hole as a normal Hole step. Flip turns the part round, Offset slides it
   along its axis, "Rigid joint" holds it to the component it was put on.

OK keeps everything as one undo step, Cancel or Esc removes it, Enter is OK. Problems are
said in the dialog, which then stays open. Double-click the Hardware step in the timeline
to change it later (its holes follow).
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, components, failed_steps, hardware, hardware_place, hardware_preview, hole, log, preview
from . import hardware_core as core
from . import hole_common as common
from . import ui_icon_path, warn
from .compat import QtCore, QtWidgets
from .taskui import DistanceField, Panel
from .i18n import tfmt, tjoin, tr, trn


def _pairs(rows):
    """(label, value) pairs for a drop-down from hardware_core's (value, label) rows."""
    return [(label, value) for value, label in rows]


WAITING = hardware_place.WAITING
SKETCH_POINT_PX = 6  # a click this near the sketch point shown under the pointer takes it
AT_ORIGIN = tr("Nothing clicked yet: OK puts it at the origin and opens Move.")
# start fresh on every insert
NOT_KEPT = ("flip", "make_hole", "sink_head", "seat", "offset", "manual_sink", "stack")
SIDES = ((tr("Under the head"), "head"), (tr("At the end"), "tip"))  # a washer on a screw


def _safe(method):
    """Never let an exception out of a Qt signal handler."""

    def wrapper(self, *args):
        try:
            return method(self, *args)
        except Exception as exc:
            warn("Hardware: %s" % exc)
            try:
                self.message.setText("⚠ %s" % str(exc))
            except Exception:
                pass
        return None

    wrapper.__name__ = method.__name__
    return wrapper


class _SearchKeys(QtCore.QObject):
    """Enter in the Search box takes the first result (FreeCAD would press OK), Down goes
    into the list."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel

    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.KeyPress:
                key = event.key()
                if key in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                    self.panel._search_enter()
                    return True
                if key == QtCore.Qt.Key_Down and self.panel.results.count():
                    self.panel.results.setFocus()
                    self.panel.results.setCurrentRow(0)
                    return True
        except Exception as exc:
            warn("Hardware search: %s" % exc)
        return False


def design_is_inch(doc):
    """True for a design whose units are inches or feet (the dialog then starts in Inch)."""
    try:
        from . import browser_core

        return browser_core.doc_length_unit(doc) in ("in", "ft")
    except Exception:
        return False


class _Gate(common.Gate):
    """hole_common's gate, which also reads a selection path down to its object: a sketch's
    point inside a body comes as the body and "Sketch.Vertex1"."""

    def allow(self, doc, obj, sub):
        try:
            panel = self.panel
            if panel is None or panel._closed or obj is None:
                return True
            inner, short = common.resolve(obj, sub or "")
            if hardware_place.is_sketch_point(inner, short):
                return True
            return bool(panel.allow(obj, (sub or "").split(".")[-1]))
        except Exception:
            return False


def _install_gate(panel):
    try:
        gate = _Gate(panel)
        Gui.Selection.addSelectionGate(gate)
        return gate
    except Exception as exc:
        warn("Hardware: selection filter unavailable: %s" % exc)
        return None


class HardwarePanel(Panel):
    title = tr("Hardware")
    icon = "hardware"
    last = None
    remembered = {}  # the next insert of this session starts with the last one's choices

    def __init__(self, doc, feature=None, selection=None):
        super().__init__(doc, tr("Insert Hardware") if feature is None else tr("Edit Hardware"))
        HardwarePanel.last = self
        self.escape = preview.EscapeCancels(self)
        self.undo_guard = preview.UndoCancels(self)
        self.enter = preview.EnterFinishes(self)
        self.target = feature
        self.editing = feature is not None
        self.picks = []  # (object, sub, point): the first place, then the further ones
        self.place0 = None  # what the first place is (hardware_place.spot)
        self.manual_sink = False
        self.hole_wanted = True  # "Make the hole too" as the person left it (not a click)
        self.note = ""
        self.user_system = None  # the Units the person chose by hand in this dialog
        self.last_click = None
        self.error = ""
        self.found = []
        self._quiet = False
        self.observer = None
        self.gate = None
        self.pointer = None  # the see-through part under the pointer (hardware_preview)
        if feature is not None:
            try:
                Gui.Selection.clearSelection()
            except Exception:
                pass
            pick, self.options = hardware.read(feature)
            if pick is not None:
                self.picks = [pick] + hardware.more_of(feature)
                try:
                    self.place0 = hardware.spot(*pick, skip=hardware.occurrences(feature))
                except Exception:
                    self.place0 = None
            # Head sunk in set by hand stays the person's; else the hole keeps setting the seat
            self.manual_sink = bool(self.options.get("manual_sink"))
            self.hole_wanted = bool(self.options["make_hole"])
        else:
            self.options = core.with_defaults(dict(HardwarePanel.remembered))
            if not HardwarePanel.remembered and design_is_inch(doc):
                self.options = core.change_standard(self.options, "asme_shcs")
        self._build_form()
        self._show_options()
        self._watch()
        self.pointer = hardware_preview.start(self)
        if feature is None:
            self._start(selection)
        else:
            self._show_status_text()

    # -- form -----------------------------------------------------------------------------------
    def _build_form(self):
        form = self.layout
        self.search = QtWidgets.QLineEdit()
        self.search.setObjectName("Fission180Hardware_search")
        self.search.setPlaceholderText(tr("set screw m3, 6202, o-ring 012, 1/4-20 pan ..."))
        self.search.setToolTip(
            tr("Words and a size: the kind of part, then M3, 1/4-20, #10, a bearing's number, "
            "an O-ring's dash number; a length as x20 or 3/4\"")
        )
        self.search.setClearButtonEnabled(True)
        self._search_keys = _SearchKeys(self)
        self.search.installEventFilter(self._search_keys)
        form.addRow(tr("Search"), self.search)
        self.results = QtWidgets.QListWidget()
        self.results.setObjectName("Fission180Hardware_results")
        self.results.setMaximumHeight(130)
        self.results.setVisible(False)
        form.addRow(self.results)
        self.system = QtWidgets.QComboBox()
        self.system.setObjectName("Fission180Hardware_units")
        form.addRow(tr("Units"), self.system)
        self.kind = common.combo(_pairs(core.KINDS), self.options["kind"])
        self.kind.setObjectName("Fission180Hardware_type")
        form.addRow(tr("Type"), self.kind)
        self.standard = QtWidgets.QComboBox()
        self.standard.setObjectName("Fission180Hardware_standard")
        form.addRow(tr("Standard", about="a norm, like ISO or ASME"), self.standard)
        self.size = QtWidgets.QComboBox()
        self.size.setObjectName("Fission180Hardware_size")
        form.addRow(tr("Size", about="of a standard part or a thread: M3, M4"), self.size)
        self.thread = QtWidgets.QComboBox()
        self.thread.setObjectName("Fission180Hardware_thread")
        self.thread_label = QtWidgets.QLabel(tr("Thread"))
        form.addRow(self.thread_label, self.thread)
        self.length = QtWidgets.QComboBox()
        self.length.setObjectName("Fission180Hardware_length")
        self.length_label = QtWidgets.QLabel(tr("Length"))
        form.addRow(self.length_label, self.length)
        self.variant = common.combo(_pairs(core.VARIANTS), self.options["variant"])
        self.variant.setObjectName("Fission180Hardware_variant")
        self.variant_label = QtWidgets.QLabel(tr("Seals"))
        form.addRow(self.variant_label, self.variant)
        self.modeled = QtWidgets.QCheckBox(tr("Modeled threads"))
        self.modeled.setObjectName("Fission180Hardware_modeled")
        self.modeled.setToolTip(
            tr("Cut the real thread (slower). Off: a plain cylinder at the thread's size, like "
            "a cosmetic thread")
        )
        form.addRow("", self.modeled)
        self.place = common.SelectionField(self, "place", tr("Select a hole, an edge or a face"))
        self.place.button.setToolTip(WAITING)
        form.addRow(tr("Place on"), self.place.widget)
        self.hint = QtWidgets.QLabel(AT_ORIGIN)
        self.hint.setObjectName("Fission180Hardware_hint")
        self.hint.setWordWrap(True)
        self.hint.setStyleSheet("color: #9aa4b2;")
        form.addRow("", self.hint)
        self.similar = QtWidgets.QCheckBox(tr("All holes like it"))
        self.similar.setObjectName("Fission180Hardware_similar")
        self.similar.setToolTip(tr("Fill every hole of the same size that opens on the same face"))
        form.addRow("", self.similar)
        self.side = common.combo(SIDES, "tip")
        self.side.setObjectName("Fission180Hardware_side")
        self.side.setToolTip(
            tr("Where on the screw the washer goes: under its head (the screw moves out by the "
            "washer's thickness) or at its end, past the parts it holds")
        )
        self.side_label = QtWidgets.QLabel(tr("On the screw"))
        form.addRow(self.side_label, self.side)
        self.flip = QtWidgets.QCheckBox(tr("Flip"))
        self.flip.setObjectName("Fission180Hardware_flip")
        self.flip.setToolTip(tr("Turn the part round on its axis"))
        form.addRow("", self.flip)
        self.offset = DistanceField(self.options["offset"], on_change=self._value_typed)
        self.offset.widget.setObjectName("Fission180Hardware_offset")
        self.offset.widget.setToolTip(
            tr("Slide the part along its axis: out of the part is plus (an O-ring down into "
            "its groove: minus)")
        )
        form.addRow(tr("Offset"), self.offset.widget)
        self.make_hole = QtWidgets.QCheckBox(tr("Make the hole too"))
        self.make_hole.setObjectName("Fission180Hardware_make_hole")
        self.make_hole.setToolTip(
            tr("Drill the hole this part needs as a Hole step in the part you clicked")
        )
        form.addRow("", self.make_hole)
        self.sink = QtWidgets.QCheckBox(tr("Head sunk in"))
        self.sink.setObjectName("Fission180Hardware_sink")
        self.sink.setToolTip(
            tr("The head goes into a counterbore (socket, button, pan and hexagon heads) or a "
            "countersink (countersunk heads)")
        )
        form.addRow("", self.sink)
        self.fit = common.combo(_pairs(core.FITS), self.options["fit"])
        self.fit.setObjectName("Fission180Hardware_fit")
        self.fit_label = QtWidgets.QLabel(tr("Fit", about="fit of a hole and a shaft"))
        form.addRow(self.fit_label, self.fit)
        self.hole_depth = common.combo(_pairs(core.HOLE_DEPTHS), self.options["hole_depth"])
        self.hole_depth.setObjectName("Fission180Hardware_hole_depth")
        self.hole_depth_label = QtWidgets.QLabel(tr("Hole depth"))
        form.addRow(self.hole_depth_label, self.hole_depth)
        self.clearance = DistanceField(self.options["clearance"], on_change=self._value_typed)
        self.clearance.widget.setObjectName("Fission180Hardware_clearance")
        self.clearance.widget.setToolTip(tr("How much wider than the magnet its pocket is"))
        self.clearance_label = QtWidgets.QLabel(tr("Clearance", about="free room between two parts that fit together"))
        form.addRow(self.clearance_label, self.clearance.widget)
        self.joint = QtWidgets.QCheckBox(tr("Rigid joint to what it is placed on"))
        self.joint.setObjectName("Fission180Hardware_joint")
        self.joint.setToolTip(
            tr("Hold the part to the component it was put on, so it moves with it (an "
            "as-built rigid joint)")
        )
        form.addRow("", self.joint)
        self.hole_info = QtWidgets.QLabel("")
        self.hole_info.setObjectName("Fission180Hardware_hole_info")
        self.hole_info.setWordWrap(True)
        form.addRow(tr("Hole"), self.hole_info)
        self.name = QtWidgets.QLineEdit()
        self.name.setReadOnly(True)
        self.name.setObjectName("Fission180Hardware_name")
        form.addRow(tr("Name"), self.name)
        self.finish_layout()
        self.search.textChanged.connect(self._search_typed)
        self.results.itemClicked.connect(self._result_clicked)
        self.results.itemActivated.connect(self._result_clicked)
        self.system.currentIndexChanged.connect(self._system_changed)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.standard.currentIndexChanged.connect(self._standard_changed)
        self.size.currentIndexChanged.connect(self._size_changed)
        for box in (self.thread, self.length, self.variant, self.fit, self.hole_depth):
            box.currentIndexChanged.connect(self._changed)
        for box in (self.flip, self.modeled, self.joint):
            box.toggled.connect(self._changed)
        self.make_hole.toggled.connect(self._hole_toggled)
        self.side.currentIndexChanged.connect(self._side_changed)
        self.sink.toggled.connect(self._sink_toggled)
        self.similar.toggled.connect(self._similar_toggled)

    def _show_options(self):
        """Put self.options into the fields (no signals)."""
        o = self.options
        std = o["standard"]
        self._quiet = True
        try:
            system = core.system_of(std)
            have = core.systems(o["kind"])
            common.fill_combo(self.system, [(lb, s) for s, lb in core.SYSTEMS if s in have], system)
            common.set_combo(self.kind, o["kind"])
            common.fill_combo(self.standard, _pairs(core.standards(o["kind"], system)), std)
            common.fill_combo(
                self.size, [(core.size_label(std, s), s) for s in core.sizes(std)], o["size"]
            )
            threads = core.designations(std, o["size"])
            chosen = core.designation(o)
            common.fill_combo(
                self.thread,
                [(d.label, d.label) for d in threads],
                chosen.label if chosen is not None else None,
            )
            lengths = core.lengths(std, o["size"])
            current = None
            for v in lengths:  # (an inch length: the list's own number for it)
                if abs(v - float(o.get("length") or 0.0)) < 1e-6:
                    current = v
            common.fill_combo(
                self.length, [(core.length_label(std, v), v) for v in lengths], current
            )
            common.set_combo(self.variant, o["variant"])
            self.modeled.setChecked(bool(o["modeled"]))
            self.similar.setChecked(bool(o["similar"]))
            self.flip.setChecked(bool(o["flip"]))
            self.offset.set_value(float(o["offset"]))
            self.make_hole.setChecked(bool(o["make_hole"]))
            self.sink.setChecked(bool(o["sink_head"]))
            common.set_combo(self.fit, o["fit"])
            common.set_combo(self.hole_depth, o["hole_depth"])
            self.clearance.set_value(float(o["clearance"]))
            self.joint.setChecked(bool(o["joint"]))
            common.set_combo(self.side, "head" if o["stack"] == "head" else "tip")
        finally:
            self._quiet = False
        self._update_visibility()
        self._show_names()

    def _update_visibility(self):
        o = self.options
        kind = o["kind"]
        screw = kind == "screw"
        can_hole = kind in core.HOLE_KINDS
        hole_on = bool(o["make_hole"]) and can_hole
        shown = {
            (self.thread, self.thread_label): self.thread.count() > 1 and kind != "insert",
            (self.length, self.length_label): core.has_length(o["standard"]),
            (self.variant, self.variant_label): kind == "bearing",
            (self.modeled,): hardware.hardware_shapes.can_thread(o),
            (self.make_hole,): can_hole,
            (self.sink,): screw,
            (self.fit, self.fit_label): hole_on and kind in ("screw", "nut", "washer"),
            (self.hole_depth, self.hole_depth_label): hole_on and screw,
            (self.clearance.widget, self.clearance_label): hole_on and kind == "magnet",
            (self.hint,): not self.picks and not self.editing,
            (self.side, self.side_label): kind == "washer" and self._on_screw(),
        }
        for widgets, visible in shown.items():
            for widget in widgets:
                widget.setVisible(visible)

    def _show_names(self):
        try:
            self.name.setText(core.name(self.options))
            self.name.setToolTip(self.name.text())  # (longer than the box in some languages)
        except Exception:
            self.name.setText("")
        self.hole_info.setText(self._hole_text())

    def _hole_text(self):
        try:
            want = core.hole_options(self.options)
        except core.HardwareError as exc:
            return str(exc)
        if want is None:
            return tr("None")
        depth = "%g" % want["depth"]
        if want["tap_type"] == "tapped":
            return tr("Tapped {thread}, {depth} mm deep", thread=core.thread_name(self.options), depth=depth)
        if want["tap_type"] == "clearance":
            parts = [tr("Clearance {diameter} mm", diameter="%g" % core.clearance(self.options))]
            if want["hole_type"] == "counterbore":
                parts.append(
                    tr(
                        "counterbore {diameter} x {depth} mm",
                        diameter="%g" % want["cbore_diameter"],
                        depth="%g" % want["cbore_depth"],
                    )
                )
            elif want["hole_type"] == "countersink":
                parts.append(
                    tr(
                        "countersink {diameter} mm x {angle}°",
                        diameter="%g" % want["csink_diameter"],
                        angle="%g" % want["csink_angle"],
                    )
                )
            through = want["extent"] == "all"
            parts.append(tr("through all") if through else tr("{depth} mm deep", depth=depth))
            return tjoin(", ", parts)
        return tr(
            "{diameter} mm, {depth} mm deep, flat bottom", diameter="%g" % want["diameter"], depth=depth
        )

    def _collect(self):
        o = self.options
        o["kind"] = self.kind.currentData()
        o["standard"] = self.standard.currentData() or o["standard"]
        o["size"] = self.size.currentData() or o["size"]
        threads = core.designations(o["standard"], o["size"])
        picked = self.thread.currentData()
        o["thread"] = picked if threads and picked and picked != threads[0].label else ""
        if core.has_length(o["standard"]) and self.length.currentData() is not None:
            o["length"] = float(self.length.currentData())
        o["variant"] = self.variant.currentData()
        o["modeled"] = self.modeled.isChecked()
        o["similar"] = self.similar.isChecked()
        o["flip"] = self.flip.isChecked()
        o["offset"] = float(self.offset.value())
        o["make_hole"] = self.make_hole.isChecked() and o["kind"] in core.HOLE_KINDS
        o["sink_head"] = self.sink.isChecked()
        o["fit"] = self.fit.currentData()
        o["hole_depth"] = self.hole_depth.currentData()
        o["clearance"] = abs(float(self.clearance.value()))
        o["joint"] = self.joint.isChecked()
        o["manual_sink"] = bool(self.manual_sink)

    # -- search ---------------------------------------------------------------------------------
    @_safe
    def _search_typed(self, text):
        self.found = core.search(text)
        self.results.clear()
        for result in self.found:
            self.results.addItem(result["label"])
        self.results.setVisible(bool(self.found))
        if text.strip() and not self.found:
            self.message.setText(
                tr(
                    "Nothing found for “{search}”. Try the kind of part and a size: set screw m3, "
                    "bearing 608, o-ring 012.",
                    search=text.strip(),
                )
            )
        elif self.message.text().startswith("Nothing found"):
            self.message.setText("")

    @_safe
    def _result_clicked(self, item):
        row = self.results.row(item)
        if 0 <= row < len(self.found):
            self._take_result(self.found[row])

    def _search_enter(self):
        if self.found:
            row = max(0, self.results.currentRow())
            self._take_result(self.found[row])

    @_safe
    def _take_result(self, result):
        o = core.change_standard(self.options, result["standard"])
        o["size"] = result["size"]
        for key in ("length", "thread", "variant"):
            if key in result:
                o[key] = result[key]
        if "length" not in result and core.has_length(o["standard"]):
            o["length"] = core.fit_length(o["standard"], o["size"], o.get("length"))
        self.options = core.with_defaults(o)
        self.manual_sink = False
        self._reseat()  # (the size asked for stays, whatever hole was clicked)
        self._show_options()
        self._rebuild()

    # -- choices --------------------------------------------------------------------------------
    def _switch(self, standard):
        self.options = core.change_standard(self.options, standard)
        self.manual_sink = False
        on_hole = self.place0 is not None and self.place0["rim"]
        if self.options["kind"] in core.HOLE_KINDS and not on_hole:
            # (an O-ring in between gets no hole: the screw chosen after it does again)
            self.options["make_hole"] = self.hole_wanted
        self._refit()
        self._show_options()
        self._rebuild()

    @_safe
    def _system_changed(self, *_):
        if self._quiet:
            return
        system = self.system.currentData()
        self.user_system = system
        now = core.std(self.options["standard"])
        found = core.standards(now["kind"], system)
        if not found:
            return
        same = [k for k, _label in found if core.std(k)["noun"] == now["noun"]]
        self._switch(same[0] if same else found[0][0])

    @_safe
    def _kind_changed(self, *_):
        if self._quiet:
            return
        # another kind of part comes in the units the person chose in Units, else in the
        # design's units (an inch O-ring looked up in a metric design does not turn the
        # bearings that follow into inch ones)
        kind = self.kind.currentData()
        system = self.user_system or ("inch" if design_is_inch(self.doc) else "metric")
        found = core.standards(kind, system) or core.standards(kind)
        self._switch(found[0][0])

    @_safe
    def _standard_changed(self, *_):
        if self._quiet:
            return
        self._switch(self.standard.currentData())

    @_safe
    def _size_changed(self, *_):
        if self._quiet:
            return
        o = self.options
        o["size"] = self.size.currentData()
        o["thread"] = ""
        if core.has_length(o["standard"]):
            o["length"] = core.fit_length(o["standard"], o["size"], o.get("length"))
        self._reseat()
        self._show_options()
        self._rebuild()

    @_safe
    def _changed(self, *_):
        if self._quiet:
            return
        self._collect()
        self._reseat()
        self._update_visibility()
        self._rebuild()

    @_safe
    def _hole_toggled(self, on):
        if self._quiet:
            return
        self.hole_wanted = bool(on)  # the person's own choice: kept for the next flat face
        self._changed()

    @_safe
    def _sink_toggled(self, *_):
        if self._quiet:
            return
        self.manual_sink = True  # the person decides: the hole no longer sets the seat
        self._collect()
        self.options["seat"] = None
        self._update_visibility()
        self._rebuild()

    @_safe
    def _similar_toggled(self, on):
        if self._quiet:
            return
        self._collect()
        if on and self.picks and self.place0 is not None:
            self._add_similar(self.picks[0][0], self.place0)
        elif not on and len(self.picks) > 1:
            self.picks = self.picks[:1]  # only the one clicked
        self._rebuild()

    def _on_screw(self):
        return self.place0 is not None and bool(self.place0.get("fastener"))

    @_safe
    def _side_changed(self, *_):
        if self._quiet:
            return
        self.options["stack"] = self.side.currentData()
        if self.options["stack"] == "head" and self._on_screw():
            problem = core.under_head_problem(self.place0["fastener"])
            if problem:
                self.options["stack"] = "tip"
                self.note = problem
                self._show_options()
        self._rebuild()

    @_safe
    def _value_typed(self, _value):
        if self._quiet:
            return
        self._collect()
        self._rebuild()

    # -- placing --------------------------------------------------------------------------------
    def activate(self, name):
        self.place.set_active(True)

    def clear_field(self, name):
        """The x of Place on: the part goes away until a new place is clicked."""
        if self.editing:
            self.message.setText(tr("Click a new place for it (a hole, an edge or a face)."))
            return
        if self.target is not None:
            try:
                hardware.remove(self.target)
            except Exception as exc:
                warn("Hardware: %s" % exc)
            self.target = None
            self.schedule()
        self.picks = []
        self.place0 = None
        self.options["seat"] = None
        self.place.set_text("")
        self.message.setText("")
        self._update_visibility()

    def _own_parts(self):
        return hardware.occurrences(self.target) if self.target is not None else []

    def allow(self, obj, name):
        """What lights up and can be clicked: faces and edges of the parts' solids and sketch
        points, never the hardware itself; a nut or a washer also a screw put in by
        Hardware (it goes onto it)."""
        if hardware_place.is_sketch_point(obj, name):
            return True
        if not name.startswith(("Face", "Edge")):
            return False
        body = components.body_of(obj)
        if body is None:
            return False
        try:
            if components.container_of(body) in self._own_parts():
                # this part's own screws: one of several can be clicked away again
                return len(self.picks) > 1
            if hardware_place.fastener_at(obj) is not None:
                return self.options["kind"] in core.STACK_KINDS and hardware_place.is_shank(obj)
        except Exception:
            return False
        return True

    def _own_index(self, obj):
        """Which of this part's places a clicked object stands on (it is one of the
        preview's own screws), or None."""
        try:
            body = components.body_of(obj)
            part = components.container_of(body) if body is not None else None
            parts = self._own_parts()
            if part is not None and part in parts:
                return parts.index(part)
        except Exception:
            pass
        return None

    def _watch(self):
        panel = self

        class Observer:
            def addSelection(self, doc, obj, sub, pnt):
                # Deferred: nothing is built inside FreeCAD's click handling.
                QtCore.QTimer.singleShot(30, panel._selection_changed)

        self.observer = Observer()
        Gui.Selection.addObserver(self.observer)
        self.gate = _install_gate(self)

    def _unwatch(self):
        if self.observer is not None:
            try:
                Gui.Selection.removeObserver(self.observer)
            except Exception:
                pass
            self.observer = None
        common.remove_gate(self.gate)
        self.gate = None

    def _start(self, selection=None):
        self.activate("place")
        found = list(selection) if selection is not None else []
        try:
            Gui.Selection.clearSelection()
        except Exception:
            pass
        for obj, short, point in found:
            if short.startswith(("Face", "Edge", "Vertex")) and self.allow(obj, short):
                self._clicked(obj, short, point)
                break
        if self.target is not None:
            self._timer.stop()
            self._recompute()

    @_safe
    def _selection_changed(self):
        if self._closed:
            return
        found = common.picks(self.doc)
        if not found:
            return
        Gui.Selection.clearSelection()
        for obj, short, point in found:
            if short.startswith(("Face", "Edge", "Vertex")):
                self._clicked(obj, short, point)
                break

    def _own_holes(self):
        return hardware.holes_of(self.target) if self.target is not None else []

    def _clicked(self, obj, short, point):
        if not self.allow(obj, short):
            return
        obj, short, point = self._as_shown(obj, short, point)
        index = self._own_index(obj)
        if index is not None:
            # a click on one of the screws of this insert takes that one away again
            if len(self.picks) > 1 and index < len(self.picks):
                first = index == 0
                del self.picks[index]
                if first:
                    self.place0 = hardware.spot(*self.picks[0], skip=self._own_parts())
                self.note = ""
                self._update_visibility()
                self._rebuild()
            return
        own = [h for h in self._own_holes() if h is obj]
        try:
            place = hardware.spot(obj, short, point, skip=self._own_parts())
        except core.HardwareError as exc:
            self.message.setText("⚠ %s" % str(exc))
            return
        self.manual_sink = False
        self.note = ""
        self.last_click = (obj.Name, short)  # what the click hit (said in the tests' notes)
        if own:
            # A click on this part's own hole (the preview): the same face of the part
            # before that hole, at the place clicked (its rim: the hole's axis).
            base = own[0].BaseFeature
            body = place["body"]
            if place["face_point"] is None:
                return
            local = hole.to_local(body, place["face_point"])
            rotation = body.getGlobalPlacement().Rotation.inverted()
            name = hole.base_face_at(base, local, rotation.multVec(place["normal"]))
            if name is None:
                return
            self.picks = [(base, name, App.Vector(place["center"]))]
            self.place0 = dict(place, rim=False, is_hole=False, cone=None, cbore_depth=None)
            self.options["seat"] = None
        elif place["rim"]:
            pick = (obj, place["face"] or short, App.Vector(place["center"]))
            same = [p for p in self.picks if self._same_place(p, pick)]
            holes = bool(self.picks) and self.place0 is not None and self.place0["rim"]
            if same and len(self.picks) > 1:
                was_first = self._same_place(self.picks[0], pick)
                self.picks = [p for p in self.picks if p not in same]  # clicked again: emptied
                if was_first:
                    self.place0 = hardware.spot(*self.picks[0], skip=self._own_parts())
            elif same:
                pass
            elif holes and place["is_hole"] and self.place0["is_hole"]:
                self.picks.append(pick)  # one more hole
                if self.similar.isChecked():
                    self._add_similar(obj, place)
            else:
                self.picks = [pick]
                self.place0 = place
                self._fit_existing(place)
                if self.similar.isChecked():
                    self._add_similar(obj, place)
        elif len(self.picks) > 1:
            # several holes are filled: a stray click on a face must not throw them away
            self.note = trn(
                "{n} hole is filled. Click a hole to fill it too, one of the parts to take "
                "it away, or the x beside Place on to start over.",
                "{n} holes are filled. Click a hole to fill it too, one of the parts to take "
                "it away, or the x beside Place on to start over.",
                len(self.picks),
            )
            self._show_status_text()
            return
        else:
            if place.get("sketch"):
                point = place["center"]  # the point itself, wherever on its dot it was hit
            self.picks = [(obj, short, App.Vector(point) if point is not None else None)]
            self.place0 = place
            self.options["seat"] = None
            wants = self.hole_wanted and self.options["kind"] in core.HOLE_KINDS
            if place.get("face_point") is None:
                # a sketch point off the part's faces: nothing to drill (not the person's
                # choice: hole_wanted stays)
                if self.options["make_hole"]:
                    self.options["make_hole"] = False
                    self._show_options()
            elif wants and not self.options["make_hole"]:
                # a flat face has no hole yet: the part's hole is made again (a click on a
                # hole before had switched it off)
                self.options["make_hole"] = True
                self.options["sink_head"] = core.default_sink(self.options["standard"])
                self._show_options()
        self._update_visibility()
        self._rebuild()

    def _as_shown(self, obj, short, point):
        """A sketch's point on a face is as near the eye as the face: FreeCAD's pick can find
        the face first (its depth rounded differently). A click right on the sketch point the
        part is shown on (hardware_preview) takes that point, as Fusion's does."""
        pointer = self.pointer
        try:
            if pointer is None or not pointer.visible() or point is None:
                return obj, short, point
            sketch = self.doc.getObject(pointer.shown[0])
            sub = pointer.shown[1]
            if sketch is obj or not hardware_place.is_sketch_point(sketch, sub):
                return obj, short, point
            at = pointer.shown[2].Base
            a = pointer.view.getPointOnViewport(at)
            b = pointer.view.getPointOnViewport(App.Vector(point))
            if abs(a[0] - b[0]) <= SKETCH_POINT_PX and abs(a[1] - b[1]) <= SKETCH_POINT_PX:
                return sketch, sub, App.Vector(at)
        except Exception as exc:
            warn("Hardware: %s" % exc)
        return obj, short, point

    @staticmethod
    def _same_place(a, b):
        return (
            a[0] is b[0] and a[2] is not None and b[2] is not None and (a[2] - b[2]).Length < 1e-5
        )

    def _add_similar(self, obj, place):
        """Fusion's Select Similar: the other holes like this one on the same face; on a
        screw, every other screw of that insert (Fusion's fastener group)."""
        try:
            if place.get("fastener"):
                for pick in hardware_place.similar_screws(obj, place):
                    if not any(self._same_place(p, pick) for p in self.picks):
                        self.picks.append(pick)
                return
            for sub, centre in hardware_place.similar(obj, place):
                pick = (obj, sub, App.Vector(centre))
                if not any(self._same_place(p, pick) for p in self.picks):
                    self.picks.append(pick)
        except Exception as exc:
            warn("Hardware: %s" % exc)

    def _fit_existing(self, place):
        """A hole (or a shaft) that is already there: no second hole, and the part takes its
        size (Fusion's Size: Automatic); a retaining ring turns into the kind that fits (a
        shaft's or a bore's)."""
        o = self.options
        if place.get("fastener"):
            # onto a screw: its size and units, no hole, nothing sunk
            self.note = ""
            try:
                self.options = core.fit_to_fastener(o, place["fastener"])
                # the click decides (on the head: under it); the choice can change it after
                side = core.stack_side(dict(self.options, stack="auto"), place.get("side"))
                problem = core.under_head_problem(place["fastener"]) if side == "head" else ""
                if problem:
                    side, self.note = "tip", problem
                self.options["stack"] = side
            except core.HardwareError as exc:
                self.note = str(exc)
            if place.get("too_short"):
                self.note = tr("The screw is too short for the parts it holds: it ends before this.")
            self._show_options()
            return
        standard = core.standard_for_place(o["standard"], place["is_hole"])
        if standard != o["standard"]:
            o = self.options = core.change_standard(o, standard)
        size = None
        threaded = hardware_place.thread_of_hole(place) if place["is_hole"] else None
        if threaded is not None and threaded[0] == core.thread_standard(o["standard"]):
            if threaded[1] in core.sizes(o["standard"]):
                size = threaded[1]  # the hole's thread: what goes in it (Thread step)
        if size is None:
            size = core.size_for_place(o["standard"], place, o["size"])
        self.note = ""
        if size is None and o["kind"] != "key":
            part = core.std(o["standard"])["noun"].lower()
            diameter = "%g" % round(place["hole_diameter"] or 0.0, 3)
            stays = core.size_label(o["standard"], o["size"])
            self.note = (
                tr(
                    "No {part} size fits this {diameter} mm hole: the size stays {size}. Pick the size.",
                    part=part,
                    diameter=diameter,
                    size=stays,
                )
                if place["is_hole"]
                else tr(
                    "No {part} size fits this {diameter} mm shaft: the size stays {size}. Pick the size.",
                    part=part,
                    diameter=diameter,
                    size=stays,
                )
            )
        elif size is not None and size != o["size"]:
            o["size"] = size
            o["thread"] = ""
            if core.has_length(o["standard"]):
                o["length"] = core.fit_length(o["standard"], size, o.get("length"))
        o["make_hole"] = False  # (not the person's choice: hole_wanted stays)
        self._reseat()
        self._show_options()

    def _refit(self):
        """After another kind of part was chosen: it takes the clicked hole's size again."""
        if self.place0 is not None and self.place0["rim"] and not self.editing:
            self._fit_existing(self.place0)

    def _reseat(self):
        """How deep the head sits in the hole that was clicked (its counterbore, its
        countersink), unless the person set Head sunk in by hand or a new hole is made."""
        o = self.options
        place = self.place0
        if place is None or not place["rim"] or o["make_hole"] or self.manual_sink:
            if not self.manual_sink:
                o["seat"] = None
            return
        o["sink_head"], o["seat"] = core.seat_for_hole(
            o,
            {
                "is_hole": place["is_hole"],
                "diameter": place["diameter"],
                "hole_diameter": place["hole_diameter"],
                "cbore_depth": place["cbore_depth"],
                "cone": place["cone"],
                "shoulder": place.get("shoulder", False),
            },
        )

    # -- building -------------------------------------------------------------------------------
    def _rebuild(self):
        """Make or change the part (and its holes) for the options and places now."""
        if self.pointer is not None:
            self.pointer.forget()  # holes come and go: what is under the pointer is read again
        self._show_names()
        if not self.picks and self.target is None:
            return
        try:
            on_screw = self.place0 is not None and self.place0.get("fastener")
            if on_screw and self.options["kind"] not in core.STACK_KINDS:
                raise core.HardwareError(
                    tr("Only a nut or a washer goes onto a screw: pick Nut or Washer, or click "
                    "another place.")
                )
            first = self.picks[0] if self.picks else None
            if self.target is None:
                self.target = hardware.make(self.doc, first, self.options, more=self.picks[1:])
            else:
                hardware.update(self.target, pick=first, options=self.options, more=self.picks[1:])
            self.error = ""
        except core.HardwareError as exc:
            self.error = str(exc)
        except Exception as exc:
            self.error = tr("The part cannot go there: {error}", error=str(exc))
        self._show_status_text()
        self.schedule()

    def _place_text(self):
        if not self.picks:
            return ""
        obj, short, _point = self.picks[0]
        owner = hole.owner_body(obj) if obj.TypeId != "PartDesign::Body" else obj
        where = owner.Label if owner is not None else obj.Label
        if len(self.picks) > 1 and self._on_screw():
            return trn("{n} screw", "{n} screws", len(self.picks))
        if len(self.picks) > 1:
            return trn("{n} hole ({body})", "{n} holes ({body})", len(self.picks), body=where)
        if self.place0 is not None and self.place0.get("fastener"):
            part = components.container_of(self.place0["body"])
            return tr("Screw ({component})", component=part.Label if part is not None else where)
        if self.place0 is not None and self.place0.get("sketch"):
            return tr("Sketch point ({sketch})", sketch=obj.Label)
        if self.place0 is not None and self.place0["rim"]:
            if self.place0["is_hole"]:
                return tr("Hole ({body})", body=where)
            return tr("Round edge ({body})", body=where)
        return "%s (%s)" % (short, where)

    def _show_status_text(self):
        if self.error:
            self.message.setText("⚠ " + self.error)
        elif getattr(self, "note", ""):
            self.message.setText(self.note)
        else:
            self.message.setText("")
        if self.picks:
            self.place.set_text(self._place_text())

    def _recompute(self):
        if self._closed:
            return
        try:
            preview.recompute(self.doc)
            text = self.problem()
            if text:
                self.message.setText("⚠ " + text)
            else:
                self._show_status_text()
        except Exception as exc:
            try:
                self.message.setText(str(exc))
            except RuntimeError:
                pass

    def problem(self):
        if self.error:
            return self.error
        for obj in [self.target] + self._own_holes():
            if obj is None:
                continue
            state = list(getattr(obj, "State", []))
            if "Invalid" in state or "Error" in state:
                return tfmt("{step}: {why}", step=obj.Label, why=failed_steps.why(obj))
        for own in self._own_holes():
            if hole.misses(own):
                return tr("The hole misses the part: click a face of the part.")
        return ""

    def feature(self):
        return self.target

    # -- OK / Cancel ----------------------------------------------------------------------------
    def accept(self):
        if self._closed:
            return True
        at_origin = False
        if self.target is None:
            # Nothing clicked: the part comes in at the origin, then Move places it (as
            # Fusion's Insert McMaster-Carr Component ends).
            try:
                self._collect()
                self.target = hardware.make(self.doc, None, self.options)
                at_origin = True
            except Exception as exc:
                self.message.setText("⚠ %s" % str(exc))
                return False
        self._timer.stop()
        try:
            preview.recompute(self.doc)
        except Exception as exc:
            warn("Hardware: %s" % exc)
        text = self.problem()
        if text:
            self.message.setText("⚠ " + text)
            return False
        try:
            hardware.join(self.target)
        except Exception as exc:
            log("hardware: no joint (%s)" % exc)
        # The next insert starts with this part's choices; what a click decided by itself
        # (no second hole on a rim, the head's seat), Flip and Offset start fresh.
        HardwarePanel.remembered = {k: v for k, v in self.options.items() if k not in NOT_KEPT}
        doc_name = self.doc.Name
        part = hardware.component_of(self.target)
        part_name = part.Name if part is not None else ""
        self.cleanup()
        preview.end_transaction(self.doc)
        self._close()
        log("%s done" % self.title)
        if at_origin and part_name:
            try:
                from . import exchange_ui

                exchange_ui.place_after(doc_name, part_name)
            except Exception as exc:
                warn("Hardware: the move could not start: %s" % exc)
        return True

    def reject(self):
        if self._closed:
            return True
        self._timer.stop()
        body = self.picks[0][0] if self.picks else None
        self.cleanup()
        preview.end_transaction(self.doc, abort=True)
        try:
            preview.recompute_changed(self.doc)
            if body is not None:
                hole.show_tip(hole.owner_body(body))
        except Exception:
            pass
        self._close()
        return True

    def cleanup(self):
        hardware_preview.stop(self.pointer)
        self.pointer = None
        self._unwatch()
        try:
            self.search.removeEventFilter(self._search_keys)
        except Exception:
            pass
        for guard in (self.escape, self.undo_guard, self.enter):
            try:
                guard.remove()
            except Exception:
                pass
        super().cleanup()


class HardwareCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Hardware..."),
            "ToolTip": tr("Insert a standard part as its own component: screws, set screws, "
            "nuts, washers, O-rings, ball bearings, retaining rings, pins, keys, standoffs, "
            "heat-set inserts and magnets, metric or inch, on a hole, a shaft or a face, "
            "with the hole it needs"),
            "Pixmap": ui_icon_path("hardware"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            found = common.picks(App.ActiveDocument)  # a rim or face picked first
            if not commands.finish_open_dialog():
                return
            Gui.Control.showDialog(HardwarePanel(App.ActiveDocument, selection=found))
            log("hardware started")
        except Exception as exc:
            warn("Hardware failed to start: %s" % exc)


def edit(feature):
    """Open the Hardware dialog on an existing part (timeline double-click)."""
    try:
        if Gui.Control.activeDialog() and not commands.finish_open_dialog():
            return
        _keep_part_active(feature)
        Gui.Control.showDialog(HardwarePanel(feature.Document, feature=feature))
    except Exception as exc:
        warn("could not edit %s: %s" % (feature.Label, exc))


def _keep_part_active(feature):
    """The timeline makes the component of a step being edited the active one; for a
    hardware part that would leave its component active afterwards (new sketches would go
    into the screw). The part it was put into stays the active one (Guess)."""
    try:
        from . import bodies

        pick = hardware.pick_of(feature)
        body = bodies.body_of(pick[0]) if pick is not None else None
        if body is not None:
            components.activate_body(body)
    except Exception as exc:
        warn("Hardware: %s" % exc)


COMMANDS = {"Fission180_Hardware": HardwareCommand}
EDITORS = {"Fission180::" + hardware.KIND: edit}
