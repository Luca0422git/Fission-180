# SPDX-License-Identifier: LGPL-2.1-or-later
"""The SETUP dialogs that pick on the model: Fusion's Structural Constraints and Structural
Loads (one dialog each, a Type drop-down, research 3.4 and 3.5), Edit Gravity, and Local Mesh
Control when the engine has it.

Picking works like in every Fission 180 command (pickpanel.PickPanel): a click on a face, edge or
corner of a body of the study adds it, a click on a picked one drops it, and only what the
chosen type can take lights up under the mouse (Pin: round faces; Frictionless and Pressure:
faces; Fixed and Force: faces, edges and corners). The glyphs of what the dialog would make are
drawn while picking (simulation_glyphs.preview). Types Fusion has that Fission 180 cannot solve
yet are listed greyed, with the reason. OK keeps the constraint or load as one undo step,
Cancel / Esc leave nothing, Ctrl+Z cancels the dialog.
"""

import FreeCADGui as Gui

from . import bodies, commands, hole_common, log, pickpanel, shape_box, warn
from . import simulation_core as core
from . import simulation_motion_core as motion
from . import simulation_setup_core as score
from . import simulation_steps_settings
from . import simulation_studies_core as rules
from .compat import QtCore, QtWidgets
from .i18n import tjoin, tr, trn

ERROR_STYLE = "color: #ff8a80;"
HINT_STYLE = "color: #b8c4d0;"


def _sim():
    from . import simulation

    return simulation


def _ui():
    from . import simulation_ui

    return simulation_ui


def _glyphs():
    from . import simulation_glyphs

    return simulation_glyphs


def _or_list(words):
    """"faces, edges or corners"."""
    words = list(words)
    if len(words) == 1:
        return words[0]
    return tr("{names} or {last}", names=tjoin(", ", words[:-1]), last=words[-1])


class _Gate:
    """FreeCAD names the top object and a path ("Body.Pad.Face6"): the panel is asked about
    the element itself."""

    def __init__(self, panel):
        self.panel = panel

    def allow(self, doc, obj, sub):
        try:
            panel = self.panel
            if panel is None or panel._closed or obj is None:
                return True
            from .construct_ui import _resolve_gate

            leaf, short = _resolve_gate(obj, sub)
            return bool(panel.allow(leaf, short))
        except Exception:
            return False


def element_kind(short):
    name = (short or "").split(".")[-1]
    for prefix, kind in (("Face", "faces"), ("Edge", "edges"), ("Vertex", "vertices")):
        if name.startswith(prefix):
            return kind
    return None


def surface_kind(obj, short):
    """ "plane" / "cylinder" / ... of a face (None when it is not one)."""
    try:
        face = obj.Shape.getElement(short)
        return face.Surface.TypeId.split("::")[-1].lower().replace("geom", "")
    except Exception:
        return None


def body_pick(obj, short):
    """(body, element name of the body's own shape) for what was clicked on `obj` (a step of
    the body, usually its Tip), or None."""
    body = bodies.body_of(obj)
    if body is None or not short:
        return None
    tip = getattr(body, "Tip", None)
    if obj is body or obj is tip:
        return body, short
    try:
        item = obj.Shape.getElement(short)
        shape = body.Shape
    except Exception:
        return None
    kind = element_kind(short)
    if kind == "faces":
        name = pickpanel.match_face(tip, obj, short) if tip is not None else None
        return (body, name) if name else None
    elements = shape.Edges if kind == "edges" else shape.Vertexes
    prefix = "Edge" if kind == "edges" else "Vertex"
    for i, other in enumerate(elements, 1):
        try:
            if other.isSame(item):
                return body, "%s%d" % (prefix, i)
            if kind == "vertices" and (other.Point - item.Point).Length < 1e-6:
                return body, "%s%d" % (prefix, i)
            if kind == "edges" and abs(other.Length - item.Length) < 1e-6:
                if (other.CenterOfMass - item.CenterOfMass).Length < 1e-6:
                    return body, "%s%d" % (prefix, i)
        except Exception:
            continue
    return None


def doc_units(doc):
    """{family: unit} the design's value fields show: Fusion's Simulation follows the
    document's units (N, MPa, mm in a metric design; lbf, psi, in in an inch design)."""
    try:
        from . import browser_ui

        return score.unit_set(browser_ui.units(doc))
    except Exception:
        return score.unit_set("mm")


def _digits(family, shown):
    """Significant figures a field shows: 6 in the engine's own unit, 4 once converted (22.48
    lbf, 0.126 in); the exact value is kept while the text is not changed (_value)."""
    return 6 if score.unit_factor(family, shown) == 1.0 else 4


def _number_field(name, value, family, tip="", shown=None):
    """A value field: `value` in the engine's unit, shown in `shown` (a unit typed with the
    number wins; a bare number is in the unit shown)."""
    field = QtWidgets.QLineEdit()
    field.setObjectName("Fission180Sim_" + name)
    field.setProperty("family", family)
    field.setProperty("shown", shown or "")
    _put(field, value)
    if tip:
        field.setToolTip(tip)
    return field


def _value(field):
    """A field's value in the engine's unit (SimulationError with a sentence when it is not).
    A text left as it was shown gives back the exact value (an OK without a change changes
    nothing, even when the field rounds a converted unit)."""
    exact = field.property("exact")
    if exact is not None and field.text() == field.property("exact_text"):
        return float(exact)
    return score.parse_quantity(
        field.text(), field.property("family") or "number", shown=field.property("shown") or None
    )


def _put(field, value, digits=None):
    """Show `value` (the engine's unit) in a field, in the unit the field shows."""
    family = field.property("family") or "number"
    shown = field.property("shown") or None
    text = score.format_quantity(
        value, family, digits if digits is not None else _digits(family, shown), shown
    )
    field.setText(text)
    try:
        field.setProperty("exact", float(value))
        field.setProperty("exact_text", text)
    except (TypeError, ValueError):
        field.setProperty("exact", None)


# An on / off button must look on when it is on (the theme draws push buttons alike either
# way): blue with white text, like Fusion's toggles. Written with the dark look's colours (the
# theme's style sheet hook swaps them in the light look).
TOGGLE_STYLE = (
    "QPushButton:checked { background: #2f7fd1; color: white; border: 1px solid #3fa9f5; }"  # no-tr
)


def _toggle(name, text, on, tip=""):
    button = QtWidgets.QPushButton(text)
    button.setObjectName("Fission180Sim_" + name)
    button.setCheckable(True)
    button.setChecked(bool(on))
    button.setStyleSheet(TOGGLE_STYLE)
    if tip:
        button.setToolTip(tip)
    return button


# Types Fusion lists that Fission 180 does not build (research 9.2): shown greyed in the Type list.
LATER = {"constraint": (), "load": ()}

TITLES = {
    "constraint": tr("Structural Constraints"),
    "load": tr("Structural Loads"),
    "mesh": tr("Local Mesh Control"),
}
ICONS = {"constraint": "sim_constraints", "load": "sim_loads", "mesh": "sim_local_mesh"}


THERMAL_TITLE, THERMAL_ICON = tr("Thermal Loads"), "sim_heat_flux"
# the item families whose kinds have this dialog to themselves: (title, icon)
FAMILY_DIALOGS = {"thermal": (THERMAL_TITLE, THERMAL_ICON), "cooling": (tr("Cooling"), "sim_cooling")}


def _table(category, family=None):
    """The types a dialog lists: a category's own, or its thermal loads (family "thermal")."""
    tables = getattr(core, "TABLES", None) or {"constraint": core.CONSTRAINTS, "load": core.LOADS}
    # (the global loads, point masses and connectors have dialogs of their own)
    return {k: info for k, info in tables[category].items() if info.get("family") == family}


def _global_size(study):
    """The study's average element size (mm), as its next mesh will use it."""
    try:
        sim = _sim()
        box = shape_box.exact_of(bodies.global_shape(b, copy=False) for b in sim.study_bodies(study))
        if box is None:
            return 1.0
        mesh = sim.settings(study)["mesh"]
        bbox = (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)
        try:
            return core.element_size(bbox, mesh["size_pct"], mesh.get("size_mm", 0.0))
        except TypeError:
            return core.element_size(bbox, mesh["size_pct"])
    except Exception:
        return 1.0


TOGGLE_TEXT = {
    "x": ("Ux", tr("Hold the movement along X")),
    "y": ("Uy", tr("Hold the movement along Y")),
    "z": ("Uz", tr("Hold the movement along Z")),
    "radial": (tr("Radial", about="direction: away from the axis of a hole"), tr("The hole keeps its size and place across the axis")),
    "axial": (tr("Axial"), tr("No sliding along the axis")),
    "tangential": (tr("Tangential"), tr("No turning about the axis (off: the part may turn)")),
    "rx": ("Rx", tr("Hold the turning about X")),
    "ry": ("Ry", tr("Hold the turning about Y")),
    "rz": ("Rz", tr("Hold the turning about Z")),
}
KIND_NOTES = {
    "remote": tr("Holds the faces from a point away from them, like a stiff arm to a wall that is not "
    "drawn: as a whole they do not move (U) or turn (R) about that point, but they can still "
    "change shape."),
    "frictionless": tr("The faces cannot move in or out, but they may slide: like a drawer in "
    "its rails, or the cut face of a symmetric part drawn as a half."),
    "pin": tr("Round faces only. Fusion's default holds Radial and Axial and lets the part turn "
    "(Tangential off)."),
    "fixed": tr("Faces, edges or corners. Untick directions to let it slide that way (a roller)."),
    "displacement": tr("Moves the picks by the given lengths (a direction left off is free)."),
    "force": tr("On several faces the force is shared by their area, unless Force Per Entity."),
    "pressure": tr("Always at right angles to the faces; positive pushes into them."),
    "moment": tr("Turns the picked faces about the axis (right-hand rule)."),
    "bearing": tr("Pushes on the round face like a shaft in a hole, only on the side it presses."),
    "remote_force": tr("A force acting at a point away from the model, carried to the faces."),
    "remote_moment": tr("A moment away from the model, carried to the faces. A pure moment turns the "
    "same wherever its axis stands, so there is no point to give."),
    "hydrostatic": tr("A fluid against the faces: the pressure grows with the depth below the "
    "surface and is nothing above it. The surface point starts at the top of the picked faces; "
    "Down is the way the fluid pulls."),
    "applied_temperature": tr("Keeps the picked faces, edges, corners or bodies at this temperature, "
    "however much heat that takes."),
    "heat_source": tr("Heat going into the picks. Total: shared by them, by area or length, unless "
    "Heat Per Entity."),
    "convection": tr("The air or liquid at the picked faces (a body: its whole outside but for the faces "
    "with a load of their own) takes heat away, more the hotter they are "
    "(or warms them when it is hotter)."),
    "radiation": tr("The picked faces (or a body's whole outside) glow heat away to what is around the part. "
    "It matters when they "
    "are hot, or in a vacuum. Heat glowing from one face of the part to another is not counted."),
    "internal_heat": tr("Heat made inside the bodies, evenly: a chip, a wire with a current. Several "
    "bodies share it by their volume, unless Heat Per Entity."),
    "local": tr("Smaller (or larger) elements on the picked faces, edges or bodies, blending into "
    "the study's size. The mesh is made again by Generate Mesh or the next solve."),
}


class ItemPanel(pickpanel.PickPanel):
    """Fusion's Structural Constraints / Structural Loads dialog (and Edit of one)."""

    simulation_dialog = True
    last = None

    def __init__(self, doc, study, category, item=None, kind=None, initial=()):
        wanted = _sim().item_data(item)["kind"] if item is not None else kind
        self.family = None
        if category == "load" and wanted in core.LOADS:
            family = core.LOADS[wanted].get("family")
            self.family = family if family in FAMILY_DIALOGS else None
        self.title = TITLES.get(category, tr("Structural Loads"))
        self.icon = ICONS.get(category, "sim_loads")
        if self.family:
            self.title, self.icon = FAMILY_DIALOGS[self.family]
        transaction = (tr("Edit {item}", item=item.Label)) if item is not None else self.title
        super().__init__(doc, transaction)
        ItemPanel.last = self
        sim = _sim()
        self.study = study
        self.category = category
        self.item = item
        self.editing = item is not None
        self.made = None
        table = _table(category, self.family)
        self.reference = None  # Bearing Load, Direction Type Reference: (object, element name)
        self.active = 0  # the box that takes the clicks: 0 the targets, 1 the reference
        self.whole = False  # Local Mesh Control's Body Selection: a click picks the body
        self.angles = None  # Direction Type Angle: the turns about X, Y, Z (degrees)
        if item is not None:
            data = sim.item_data(item)
            self.kind = data["kind"]
            self.opts = core.options(category, self.kind, data["options"])
            self.picks = [(o, s) for o, s in sim._picks(item.References)]
            self.whole = any(not sub for _o, sub in self.picks)
            self._picks_as_now(item)
            self.angles = stored_angles(item, self.opts)
            if self.angles is not None:
                self.opts["direction"] = "angle"
            self.reference = sim.direction_reference(item, self.opts)
            if self.reference is not None:
                self.opts["direction"] = "reference"
                if sim.reference_direction(self.reference) is None:
                    self.reference = None  # (gone: picked again)
        else:
            built = [k for k, i in table.items() if i.get("built") and not self._refused(k, i)]
            self.kind = kind if kind in built else built[0]
            self.opts = core.options(category, self.kind)
            if category == "mesh":
                self.opts["size"] = round(_global_size(study), 3)
            self.picks = []
        self.study_names = {b.Name for b in sim.study_bodies(study)}
        self.units = doc_units(doc)
        self.form.setObjectName("Fission180SimItemPanel")
        rows = []
        refused = {k: self._refused(k, info) for k, info in table.items()}
        for key, info in table.items():
            tip = "" if info.get("built") else tr("{type} is not in Fission 180 yet.", type=info["title"])
            tip = tip or refused[key]
            rows.append((info["title"], key, not tip, tip))
        for title, key, tip in LATER.get(category, ()):
            if key not in table:  # Fusion lists them; greyed, with the reason (research 9.2)
                rows.append((title, key, False, tip))
        self.type_box = pickpanel.combo(rows, self.kind)
        self.type_box.setObjectName("Fission180SimItemType")
        self.type_box.setEnabled(not self.editing)
        if self.editing:
            self.type_box.setToolTip(
                tr("The type of an existing one stays; delete it and make a new one")
            )
        self.type_box.currentIndexChanged.connect(self._type_changed)
        self.layout.addRow(tr("Type"), self.type_box)
        self.select = hole_common.SelectionField(self, 0, tr("Select"))
        self.select.button.setObjectName("Fission180SimItemSelect")
        self.select.clear.setObjectName("Fission180SimItemClear")
        self.layout.addRow(tr("Targets"), self.select.widget)
        self.body_mode = None
        if any("bodies" in info["targets"] for info in table.values()):
            self.body_mode = QtWidgets.QPushButton(tr("Body Selection"))
            self.body_mode.setObjectName("Fission180Sim_body_selection")
            self.body_mode.setCheckable(True)
            self.body_mode.setChecked(self.whole)
            self.body_mode.setStyleSheet(TOGGLE_STYLE)
            self.body_mode.setToolTip(tr("On: a click picks a whole body; off: faces and edges"))
            self.body_mode.toggled.connect(self._body_mode)
            self.layout.addRow(self.body_mode)
        self.options_box = QtWidgets.QWidget()
        self.options_layout = QtWidgets.QFormLayout(self.options_box)
        self.options_layout.setContentsMargins(0, 0, 0, 0)
        self.layout.addRow(self.options_box)
        self.fields = {}
        self.curve = None  # how it comes on (simulation_steps_settings.CurveRows), in some studies
        self.finish_layout()
        self._offer_bodies()
        self._build_options()
        self.start_picking()
        self.select.set_active(True)
        for obj, short, _point in initial or ():
            if self.allow(obj, short):
                found = self._pick_of(obj, short)
                if found is not None and found not in self.picks:
                    self.picks.append(found)
        self._sync()
        self._update_text()
        self.schedule()

    # -- picking -------------------------------------------------------------------------------
    def start_picking(self):
        super().start_picking()
        try:
            if self.gate is not None:
                hole_common.remove_gate(self.gate)
            self.gate = _Gate(self)
            Gui.Selection.addSelectionGate(self.gate)
        except Exception as exc:
            warn("%s: selection filter unavailable: %s" % (self.title, exc))

    def _refused(self, key, info):
        """Why a type of the list cannot be in this type of study ("" when it can)."""
        study = _sim().study_data(self.study)["type"]
        return rules.refused_item(study, self.category, info.get("family"), key)

    def info(self):
        return core.kind_info(self.category, self.kind)

    def allow(self, obj, short):
        if obj is None or not short:
            return False
        body = bodies.body_of(obj)
        if body is None or body.Name not in self.study_names:
            return False
        if self._syncing:
            return True  # (a pick of this dialog lit again: it was allowed when it was clicked)
        if self.active == 1:
            return _sim().reference_direction((obj, short)) is not None
        if self.whole:
            return True  # Body Selection: any element stands for its body
        kind = element_kind(short)
        info = self.info()
        if kind is None or kind not in info["targets"]:
            return False
        if kind == "faces" and info.get("faces") in ("round", "flat"):
            want = "cylinder" if info["faces"] == "round" else "plane"
            if surface_kind(obj, short) != want:
                return False
        return True

    def _pick_of(self, obj, short):
        if self.whole:
            body = bodies.body_of(obj)
            return (body, "") if body is not None else None
        return body_pick(obj, short)

    def _offer_bodies(self):
        """Body Selection as the type can take it: a choice, always on (it takes only bodies),
        or not there."""
        if self.body_mode is None:
            return
        targets = self.info()["targets"]
        only = tuple(targets) == ("bodies",)
        self.whole = only or (self.whole and "bodies" in targets)
        self.body_mode.blockSignals(True)
        self.body_mode.setChecked(self.whole)
        self.body_mode.blockSignals(False)
        self.body_mode.setVisible("bodies" in targets)
        self.body_mode.setEnabled(not only)

    def _body_mode(self, on):
        try:
            self.whole = bool(on)
            self.picks = [p for p in self.picks if bool(p[1]) != self.whole]
            self._sync()
            self._update_text()
            self.schedule()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def _reference_changed(self, added, dropped):
        for obj, short, _point in added[-1:]:
            if self.allow(obj, short):
                self.reference = body_pick(obj, short) or (obj, short)
                self._update_text()
                return True
        for obj, short, _point in dropped:
            if self.reference is not None and body_pick(obj, short) == self.reference:
                self.reference = None
                self._update_text()
                return True
        return False

    def picks_changed(self, added, dropped):
        if self.active == 1:
            return self._reference_changed(added, dropped)
        changed = False
        for obj, short, _point in dropped:
            if self.whole and short:
                continue  # (a face's selection put back by the sync: not the body's pick)
            found = self._pick_of(obj, short)
            if found is not None and found in self.picks:
                self.picks.remove(found)
                changed = True
        for obj, short, _point in added:
            if not self.allow(obj, short):
                continue
            found = self._pick_of(obj, short)
            if found is None:
                continue
            if found in self.picks:
                self.picks.remove(found)
            else:
                self.picks.append(found)
            changed = True
        if changed:
            self.gone = 0  # (picked again)
            self._update_text()
        return changed

    def shown(self):
        grouped = {}
        order = []
        picks = list(self.picks)
        if self._vector_mode() == "reference" and self.reference not in [None] + picks:
            picks.append(self.reference)
        for body, sub in picks:
            if not bodies.alive(body):
                continue
            if not sub:
                grouped[body.Name] = (body, [])
                order.append(body.Name)
                continue
            target = getattr(body, "Tip", None) or body
            if target.Name not in grouped:
                grouped[target.Name] = (target, [])
                order.append(target.Name)
            grouped[target.Name][1].append(sub)
        return [grouped[n] for n in order]

    def activate(self, index):
        self.active = index
        self.select.set_active(index == 0)
        if "reference" in self.fields:
            self.fields["reference"].set_active(index == 1)

    def clear_field(self, index):
        try:
            if index == 1:
                self.reference = None
            else:
                self.picks = []
            self.activate(index)
            self._sync()
            self._update_text()
            self.schedule()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def _update_text(self):
        counts = {}
        for _body, sub in self.picks:
            kind = element_kind(sub) or ("bodies" if not sub else "faces")
            counts[kind] = counts.get(kind, 0) + 1
        if not counts:
            self.select.set_text(None)
        else:
            words = {
                "faces": lambda n: trn("{n} face", "{n} faces", n),
                "edges": lambda n: trn("{n} edge", "{n} edges", n),
                "vertices": lambda n: trn("{n} corner", "{n} corners", n),
                "bodies": lambda n: trn("{n} body", "{n} bodies", n),
            }
            self.select.set_text(tjoin(", ", [words[k](n) for k, n in counts.items()]))
        per = self.fields.get("per_entity")
        if per is not None:
            per.setEnabled(len(self.picks) > 1)
        if "reference" in self.fields:
            picked = self.reference
            if picked is None:
                said = None
            elif picked[1].startswith("Edge"):
                said = trn("{n} edge", "{n} edges", 1)
            else:
                said = trn("{n} face", "{n} faces", 1)
            self.fields["reference"].set_text(said)

    # -- the type and its options --------------------------------------------------------------
    def _type_changed(self, *_a):
        try:
            key = self.type_box.currentData()
            info = core.kind_info(self.category, key)
            if not info.get("built"):
                return
            self.kind = key
            self.opts = core.options(self.category, key)
            self._offer_bodies()
            # picks the new type cannot take are dropped (Fusion keeps what still fits)
            keep = []
            for body, sub in self.picks:
                if self.whole != (not sub):
                    continue
                if self.whole:
                    keep.append((body, sub))
                    continue
                tip = getattr(body, "Tip", None) or body
                if self.allow(tip, sub):
                    keep.append((body, sub))
            self.picks = keep
            self._build_options()
            self._sync()
            self._update_text()
            self.schedule()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def _clear_options(self):
        while self.options_layout.count():
            child = self.options_layout.takeAt(0)
            widget = child.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self.fields = {}
        self.rows = {}

    def _build_options(self):
        self._clear_options()
        opts = self.opts
        kind = self.kind
        form = self.options_layout
        unit_family = score.MAGNITUDE_FAMILY.get(kind, "force")
        fluid = kind == "hydrostatic"
        if self.category == "constraint":
            toggles = [k for k in ("x", "y", "z", "radial", "axial", "tangential") if k in opts]
            turns = [k for k in ("rx", "ry", "rz") if k in opts]
            if kind == "displacement":
                for axis in ("x", "y", "z"):
                    value = opts.get(axis)
                    tick = QtWidgets.QCheckBox("U%s" % axis)
                    tick.setObjectName("Fission180Sim_%s_on" % axis)
                    tick.setChecked(value is not None)
                    field = _number_field(
                        axis, value or 0.0, "length", shown=self.units.get("length")
                    )
                    field.setEnabled(value is not None)
                    tick.toggled.connect(lambda on, f=field: (f.setEnabled(on), self.schedule()))
                    field.editingFinished.connect(self._value_typed)
                    row = QtWidgets.QHBoxLayout()
                    row.addWidget(tick)
                    row.addWidget(field, 1)
                    holder = QtWidgets.QWidget()
                    holder.setLayout(row)
                    form.addRow(holder)
                    self.fields[axis] = (tick, field)
            elif toggles:
                title = {"fixed": tr("Directions"), "remote": tr("Movement", about="moving along the axes, beside turning")}.get(kind, tr("Hold"))
                self._toggle_row(form, title, toggles, opts)
                if turns:
                    self._toggle_row(form, tr("Turning"), turns, opts)
                    for axis, value in zip("xyz", opts["point"]):
                        field = _number_field(
                            "p" + axis, value, "length", shown=self.units.get("length")
                        )
                        field.editingFinished.connect(self._value_typed)
                        form.addRow(tr("Point {axis}", axis=axis.upper()), field)
                        self.fields["p" + axis] = field
        elif self.category == "mesh":
            size = float(opts.get("size", 1.0))
            self.global_size = max(_global_size(self.study), 0.05)
            slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
            slider.setObjectName("Fission180Sim_size_slider")
            slider.setRange(1, 20)
            slider.setValue(max(1, min(20, int(round(20.0 * size / self.global_size)))))
            slider.setToolTip(tr("Fine (left) to Coarse (right): the share of the study's size"))
            field = _number_field(
                "size", size, "length", tr("The element size on the picks"), self.units.get("length")
            )
            slider.valueChanged.connect(lambda v, f=field: self._slider_moved(v, f))
            field.editingFinished.connect(self._value_typed)
            holder = QtWidgets.QWidget()
            row = QtWidgets.QHBoxLayout(holder)
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(QtWidgets.QLabel(tr("Fine", about="small mesh elements")))
            row.addWidget(slider, 1)
            row.addWidget(QtWidgets.QLabel(tr("Coarse", about="large mesh elements")))
            form.addRow(holder)
            form.addRow(tr("Length"), field)
            self.fields["size"] = field
            self.fields["size_slider"] = slider
        elif self.family == "thermal":
            self._thermal_rows(form, opts)
        else:
            bearing = kind == "bearing"
            if "direction" in opts or bearing:
                box = QtWidgets.QComboBox()
                box.setObjectName("Fission180Sim_direction")
                if not bearing:
                    box.addItem(tr("Normal"), "normal")
                box.addItem(tr("Angle"), "angle")
                box.addItem(tr("Vector"), "vector")
                if bearing:
                    box.addItem(tr("Reference"), "reference")
                    opts.setdefault("direction", "vector")
                box.setItemData(
                    box.findData("angle"),
                    tr("Start across the hole and turn about the design's X, Y and Z axes")
                    if bearing
                    else tr("Start square to the first picked face and turn about the design's X, Y and Z axes"),
                    QtCore.Qt.ToolTipRole,
                )
                box.setCurrentIndex(max(0, box.findData(opts.get("direction"))))
                box.currentIndexChanged.connect(self._direction_changed)
                form.addRow(tr("Direction Type"), box)
                self.fields["direction"] = box
            self.rows = {}  # field key -> its row (shown or hidden with the direction type)
            if "magnitude" in opts:
                field = _number_field(
                    "magnitude",
                    opts.get("magnitude", 0.0),
                    unit_family,
                    (
                        tr("How heavy the fluid is: water {density}", density=score.format_quantity(1000.0, "density", 3, self.units.get("density")))
                        if fluid
                        else tr("The size of the load")
                    ),
                    self.units.get(unit_family),
                )
                field.editingFinished.connect(self._value_typed)
                self._row(form, "magnitude", tr("Fluid Density") if fluid else tr("Magnitude"), field)
            if bearing:
                side = hole_common.SelectionField(self, 1, tr("Select a flat face or straight edge"))
                side.button.setObjectName("Fission180SimItemReference")
                self._row(form, "reference", tr("Reference"), side.widget)
                self.fields["reference"] = side
            if "direction" in opts:
                # Fusion's Angle direction type: the face's normal turned about X, then Y, Z
                for axis, value in zip("xyz", self.angles or (0.0, 0.0, 0.0)):
                    field = _number_field(
                        "a" + axis,
                        value,
                        "angle",
                        tr("Turn the direction about the design's {axis} axis", axis=axis.upper()),
                    )
                    field.editingFinished.connect(self._value_typed)
                    self._row(form, "a" + axis, tr("About {axis}", axis=axis.upper()), field)
            if kind == "force" and "direction" in opts:
                # Fusion's Vector direction for a force: its X, Y and Z parts (N)
                parts = score.components_of(opts.get("magnitude", 100.0), opts.get("vector"))
                for axis, value in zip(("fx", "fy", "fz"), parts):
                    field = _number_field(
                        axis,
                        value,
                        "force",
                        tr("The force along {axis}", axis=axis[1].upper()),
                        self.units.get("force"),
                    )
                    field.editingFinished.connect(self._value_typed)
                    self._row(form, axis, "F%s" % axis[1], field)
            elif "vector" in opts:
                vector = opts.get("vector") or [0.0, 0.0, -1.0]
                for axis, value in zip(("x", "y", "z"), vector):
                    field = _number_field("v" + axis, value, "number")
                    field.editingFinished.connect(self._value_typed)
                    self._row(
                        form,
                        "v" + axis,
                        {"moment": tr("Axis %s"), "remote_moment": tr("Axis %s"), "hydrostatic": tr("Down %s")}.get(
                            kind, tr("Direction %s")
                        )
                        % axis.upper(),
                        field,
                    )
            self._show_direction_rows()
            if "limit" in opts:
                self._limit_rows(form, opts)
            elif "point" in opts:
                for axis, value in zip(("x", "y", "z"), opts.get("point") or [0, 0, 0]):
                    field = _number_field(
                        "p" + axis, value, "length", shown=self.units.get("length")
                    )
                    field.editingFinished.connect(self._value_typed)
                    form.addRow(
                        (tr("Surface Point %s") if fluid else tr("Point %s")) % axis.upper(), field
                    )
                    self.fields["p" + axis] = field
            if "flip" in opts:
                flip = _toggle(
                    "flip", tr("Flip Direction"), opts.get("flip"), tr("Turn the load the other way round")
                )
                flip.toggled.connect(lambda _on: self.schedule())
                form.addRow(flip)
                self.fields["flip"] = flip
            if "per_entity" in opts:
                per = QtWidgets.QCheckBox(
                    tr("Force Per Entity")
                    if kind == "force"
                    else tr("{load} Per Entity", load=self.info()["title"])
                )
                per.setObjectName("Fission180Sim_per_entity")
                per.setChecked(bool(opts.get("per_entity")))
                per.setToolTip(
                    tr("Off: the value is shared by the picks (by face area or edge length). On: "
                    "every pick gets the whole value (3 faces at 100 make 300).")
                )
                per.toggled.connect(lambda _on: self.schedule())
                form.addRow(per)
                self.fields["per_entity"] = per
        self.curve = simulation_steps_settings.item_rows(self, form)
        note = KIND_NOTES.get(kind)
        if note:
            label = QtWidgets.QLabel(note)
            label.setWordWrap(True)
            label.setStyleSheet(HINT_STYLE)
            form.addRow(label)
        self._update_text()

    def _thermal_rows(self, form, opts):
        """The values of a thermal load (simulation_setup_core.THERMAL_VALUES)."""
        if "spread" in opts:
            box = QtWidgets.QComboBox()
            box.setObjectName("Fission180Sim_spread")
            box.addItem(tr("Total heat"), "total")
            box.addItem(tr("Heat per area"), "area")
            box.setCurrentIndex(max(0, box.findData(opts["spread"])))
            box.setToolTip(tr("The heat as a whole (W), or as much on every square metre (W/m²)"))
            box.currentIndexChanged.connect(lambda _i: (self._show_heat_rows(), self.schedule()))
            form.addRow(tr("Given as"), box)
            self.fields["spread"] = box
        for key, label, family, tip in score.THERMAL_VALUES[self.kind]:
            field = _number_field(key, opts[key], family, tip, self.units.get(family))
            field.editingFinished.connect(self._value_typed)
            self._row(form, key, label, field)
        if "per_entity" in opts:
            per = QtWidgets.QCheckBox(tr("Heat Per Entity"))
            per.setObjectName("Fission180Sim_per_entity")
            per.setChecked(bool(opts["per_entity"]))
            per.setToolTip(
                tr("Off: the heat is shared by the picks. On: every pick gets the whole heat (3 at "
                "10 W make 30 W).")
            )
            per.toggled.connect(lambda _on: self.schedule())
            form.addRow(per)
            self.fields["per_entity"] = per
        self._show_heat_rows()

    def _show_heat_rows(self):
        box = self.fields.get("spread")
        if box is None:
            return
        area = box.currentData() == "area"
        self.rows["magnitude"].setVisible(not area)
        self.rows["flux"].setVisible(area)
        self.fields["per_entity"].setVisible(not area)

    def _toggle_row(self, form, title, keys, opts):
        holder = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        for key in keys:
            text, tip = TOGGLE_TEXT.get(key, (key.title(), ""))
            button = _toggle(key, text, opts.get(key), tip)
            button.toggled.connect(lambda _on: self.schedule())
            row.addWidget(button)
            self.fields[key] = button
        form.addRow(title, holder)

    def _limit_rows(self, form, opts):
        """Fusion's Limit Target: a tick, then the circle's radius and its middle on the face
        (for a force with a direction: Angle or Vector)."""
        on = float(opts.get("limit") or 0.0) > 0
        tick = QtWidgets.QCheckBox(tr("Limit Target"))
        tick.setObjectName("Fission180Sim_limit_on")
        tick.setChecked(on)
        tick.setToolTip(
            tr("Push only on a circle of the picked face (Direction Type Angle or Vector)")
        )
        form.addRow(tick)
        self.fields["limit_on"] = tick
        length = self.units.get("length")
        rows = [("limit", tr("Radius"), opts.get("limit") or 5.0)]
        rows += [
            ("p" + a, tr("Centre {axis}", axis=a.upper()), value)
            for a, value in zip("xyz", opts.get("point") or [0, 0, 0])
        ]
        for key, text, value in rows:
            field = _number_field(key, value, "length", shown=length)
            field.editingFinished.connect(self._value_typed)
            self._row(form, key, text, field)
        tick.toggled.connect(self._limit_toggled)
        self._show_direction_rows()

    def _limit_toggled(self, on):
        try:
            if on:
                self._put_point(_glyphs()._centroid(self.picks) if self.picks else None)
            self._show_direction_rows()
            self.schedule()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def _put_point(self, point):
        if point is not None:
            for axis, value in zip("xyz", point):
                _put(self.fields["p" + axis], value)

    def _surface_point(self):
        """A new Hydrostatic Pressure: the fluid stands at the highest point of the picked
        faces until a surface point is typed."""
        if self.kind != "hydrostatic" or not self.picks or self.editing or self._point_typed():
            return
        import FreeCAD as App

        down = App.Vector(*core.unit_vector([_value(self.fields["v" + a]) for a in "xyz"]))
        corners = []
        for obj, sub in self.picks:
            face = bodies.global_shape(obj, copy=False).getElement(sub.split(".")[-1])
            corners += [v.Point for v in face.Vertexes] + [face.CenterOfMass]
        self._auto_point = tuple(min(corners, key=lambda p: p.dot(down)))
        self._put_point(self._auto_point)

    def _point_typed(self):
        """Whether the point in the fields is one the person gave."""
        now = [_value(self.fields["p" + a]) for a in "xyz"]
        auto = getattr(self, "_auto_point", None) or (0.0, 0.0, 0.0)
        return any(abs(a - b) > 1e-6 for a, b in zip(now, auto))

    def _slider_moved(self, value, field):
        try:
            size = self.global_size * value / 20.0
            _put(field, size, 4)
            self.schedule()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def _row(self, form, key, text, field, width=70):
        """A row of a label and a field that can be hidden as a whole."""
        holder = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        label = QtWidgets.QLabel(text)
        label.setMinimumWidth(width)
        row.addWidget(label)
        row.addWidget(field, 1)
        form.addRow(holder)
        self.fields[key] = field
        self.rows[key] = holder

    def _vector_mode(self):
        box = self.fields.get("direction")
        if box is None:
            return "vector" if "vector" in self.opts else None
        return box.currentData()

    def _show_direction_rows(self):
        mode = self._vector_mode()
        components = all(k in self.rows for k in ("fx", "fy", "fz"))
        limit = self.fields.get("limit_on")
        if limit is not None:
            # (Fusion offers it for a direction only; ticked in an older design, it stays to be
            # unticked, and OK says what is wrong)
            limit.setVisible(mode != "normal" or limit.isChecked())
        for key, holder in getattr(self, "rows", {}).items():
            if key == "magnitude":
                holder.setVisible(not (components and mode == "vector"))
            elif key in ("fx", "fy", "fz"):
                holder.setVisible(mode == "vector")
            elif key in ("vx", "vy", "vz"):
                holder.setVisible(mode not in ("normal", "angle", "reference"))
            elif key == "reference":
                holder.setVisible(mode == "reference")
            elif key in ("ax", "ay", "az"):
                holder.setVisible(mode == "angle")
            elif key in ("limit", "px", "py", "pz") and "limit_on" in self.fields:
                holder.setVisible(limit.isChecked())

    def _angle_base(self):
        """Where the Angle direction starts (simulation.angle_base), or None without a face."""
        return _sim().angle_base(self.kind, self.picks)

    def _angles(self):
        """The turns about X, Y, Z typed for the Angle direction (degrees)."""
        return [_value(self.fields["a" + a]) for a in "xyz"]

    def _direction_of(self, mode):
        """The unit direction the fields give in `mode` (None when they give none: Normal or
        Angle without a picked face, a force of 0)."""
        try:
            if mode == "normal":
                return self._angle_base()
            if mode == "angle":
                base = self._angle_base()
                return None if base is None else score.turned(base, self._angles())
            if mode == "reference":
                return self.reference and _sim().reference_direction(self.reference)
            if all(k in self.fields for k in ("fx", "fy", "fz")):
                parts = [_value(self.fields[k]) for k in ("fx", "fy", "fz")]
                return score.force_from_components(*parts)[1]
            if all(("v" + a) in self.fields for a in "xyz"):
                return core.unit_vector([_value(self.fields["v" + a]) for a in "xyz"])
        except core.SimulationError:
            pass
        return None

    def _direction_changed(self, *_a):
        """Normal / Angle / Vector: the rows of the chosen one show, the direction carried over
        (a force typed as a size becomes its X, Y, Z parts along the direction, and back);
        Angle starts square to the first picked face (its turns at 0)."""
        try:
            mode = self._vector_mode()
            before = self.opts.get("direction")
            direction = self._direction_of(before)
            force = all(k in self.fields for k in ("fx", "fy", "fz", "magnitude"))
            if mode == "vector":
                vector = direction or self.opts.get("vector") or [0.0, 0.0, -1.0]
                if force:
                    size = _value(self.fields["magnitude"])
                    for key, value in zip(("fx", "fy", "fz"), score.components_of(size, vector)):
                        _put(self.fields[key], value)
                elif all(("v" + a) in self.fields for a in "xyz"):
                    for axis, value in zip("xyz", vector):
                        _put(self.fields["v" + axis], value)
            elif force and before == "vector":
                parts = [_value(self.fields[k]) for k in ("fx", "fy", "fz")]
                try:
                    size, _unit = score.force_from_components(*parts)
                    _put(self.fields["magnitude"], size)
                except core.SimulationError:
                    pass
            if mode == "angle" and before != "angle":
                for axis in "xyz":
                    _put(self.fields["a" + axis], 0.0)
            self.opts["direction"] = mode
            self._show_direction_rows()
            self.activate(1 if mode == "reference" and self.reference is None else 0)
            self._sync()
            self.schedule()
        except core.SimulationError as exc:
            self.say(str(exc), error=True)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def _value_typed(self):
        """A value was typed (Enter or Tab): the preview follows."""
        self.schedule()

    def read_options(self, lenient=False):
        """(options, sentence or None) from the fields. Direction Type Angle reaches the
        engine as the vector it gives (the angles are kept beside it: keep_angles)."""
        opts = dict(self.opts)
        try:
            if self.family == "thermal":
                spread = self.fields.get("spread")
                if spread is not None:
                    opts["spread"] = spread.currentData()
                unused = {"total": "flux", "area": "magnitude"}.get(opts.get("spread"))
                for key, _label, _family, _tip in score.THERMAL_VALUES[self.kind]:
                    if key != unused:  # (the value of the other choice stays as it was)
                        opts[key] = _value(self.fields[key])
            for key in ("x", "y", "z", "rx", "ry", "rz", "radial", "axial", "tangential"):
                widget = self.fields.get(key)
                if isinstance(widget, QtWidgets.QPushButton):
                    opts[key] = bool(widget.isChecked())
            if self.kind == "displacement":
                for axis in ("x", "y", "z"):
                    tick, field = self.fields[axis]
                    opts[axis] = _value(field) if tick.isChecked() else None
            box = self.fields.get("direction")
            if box is not None:
                opts["direction"] = box.currentData()
            components = all(k in self.fields for k in ("fx", "fy", "fz"))
            if components and opts.get("direction") == "vector":
                parts = [_value(self.fields[k]) for k in ("fx", "fy", "fz")]
                opts["magnitude"], opts["vector"] = score.force_from_components(*parts)
            elif "magnitude" in self.fields:
                opts["magnitude"] = _value(self.fields["magnitude"])
            if all(("v" + a) in self.fields for a in "xyz") and opts.get("direction") not in (
                "normal",
                "angle",
                "reference",
            ):
                opts["vector"] = [_value(self.fields["v" + a]) for a in "xyz"]
            if opts.get("direction") == "angle":
                opts["direction"] = "vector"
                base = self._angle_base()
                if base is None:
                    raise core.SimulationError(
                        tr("Angle turns the direction from the first picked face: pick a face "
                        "(or choose Normal or Vector).")
                    )
                opts["vector"] = score.turned(base, self._angles())
            if opts.get("direction") == "reference":
                opts["vector"] = self._direction_of("reference")
                if not opts["vector"]:
                    opts["vector"] = self.opts.get("vector")
                    raise core.SimulationError(
                        tr("Click the flat face or the straight edge that gives the direction.")
                    )
            limit = self.fields.get("limit_on")
            if limit is not None:
                opts["limit"] = _value(self.fields["limit"]) if limit.isChecked() else 0.0
            if all(("p" + a) in self.fields for a in "xyz") and (
                limit is None or limit.isChecked()
            ):
                opts["point"] = [_value(self.fields["p" + a]) for a in "xyz"]
            if "flip" in self.fields:
                opts["flip"] = bool(self.fields["flip"].isChecked())
            if "per_entity" in self.fields:
                opts["per_entity"] = bool(self.fields["per_entity"].isChecked())
            if "size" in self.fields:
                opts["size"] = _value(self.fields["size"])
        except core.SimulationError as exc:
            if opts.get("direction") == "angle":
                opts["direction"] = "vector"
            return opts, str(exc)
        return core.options(self.category, self.kind, opts), None

    # -- preview and checks --------------------------------------------------------------------
    def _picks_as_now(self, item):
        """Editing after the design changed: the picks as the design is now (a face found again
        by its shape under its new name), and the ones that are gone left out with a sentence
        (Fusion marks them; the person picks again)."""
        self.gone = 0
        try:
            resolved = _sim().resolve_picks(item)
            if len(resolved) != len(self.picks):
                return
            picks = []
            for obj, names, _moved in resolved:
                if not names:
                    self.gone += 1
                    continue
                picks += [(obj, name) for name in names]
            self.picks = picks
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def _bearing_across(self):
        """A Bearing Load presses across its hole: when the direction is still the default
        and runs along the picked hole's axis (a hole drilled along Z and the default -Z: no
        side would take the load), it is turned across the axis (-Z, else -Y, else -X made
        square to it). Returns a sentence when the direction runs along the axis."""
        if self.kind != "bearing" or not self.picks:
            return None
        try:
            if self._vector_mode() != "vector":
                direction = self._direction_of(self._vector_mode())
                axis = _sim().round_axis(self.picks)
                along = direction and axis and core.runs_along(direction, axis)
                return core.BEARING_ALONG if along else None
            found = _glyphs()._round_axis(self.picks)
            if found is None or not all(("v" + a) in self.fields for a in "xyz"):
                return None
            axis = found[1]
            axis.normalize()
            current = [_value(self.fields["v" + a]) for a in "xyz"]
            d = core.unit_vector(current)
            along = abs(d[0] * axis.x + d[1] * axis.y + d[2] * axis.z)
            default = core.options("load", "bearing").get("vector")
            if along > 0.95 and not self.editing and list(current) == list(default):
                across = core.across_axis((axis.x, axis.y, axis.z))
                for a, value in zip("xyz", across):
                    _put(self.fields["v" + a], round(value, 9))
                return None
            if along > 0.95:
                return core.BEARING_ALONG
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
        return None

    def _preview(self):
        across = self._bearing_across()
        try:
            self._surface_point()
        except Exception as exc:  # (a number half typed: read_options says so)
            log("Hydrostatic Pressure: %s" % exc)
        opts, problem = self.read_options(lenient=True)
        count = _glyphs().preview(self.doc, self.category, self.kind, opts, self.picks)
        problem = problem or across or self._curve()[1]
        if problem:
            self.say(problem, error=True)
            return
        problems = (
            core.check(self.category, self.kind, opts, _sim().describe_picks(self.picks))
            if self.picks
            else []
        )
        if problems:
            self.say(tjoin(" ", problems), error=True)
        elif getattr(self, "gone", 0):
            self.say(
                trn("{n} of what it was on is gone (the design changed): pick it again.", "{n} of what it was on are gone (the design changed): pick them again.", self.gone),
                error=True,
            )
        elif not self.picks:
            words = _or_list(
                {"faces": tr("faces"), "edges": tr("edges"), "vertices": tr("corners"), "bodies": tr("bodies")}[t]
                for t in self.info()["targets"]
            )
            self.say(tr("{type}: click the {targets}.", type=self.info()["title"], targets=words))
        else:
            from . import simulation_motion_ui

            wrong, note = simulation_motion_ui.on_rigid(
                self.study, self.category, self.kind, self.picks
            )
            self.say(wrong or note, error=bool(wrong))
        return count

    def _curve(self):
        """(the points of its own load curve or None, what is wrong with them or "")."""
        return self.curve.read() if self.curve is not None else (None, "")

    def say(self, text, error=False):
        try:
            self.message.setStyleSheet(ERROR_STYLE if error else HINT_STYLE)
            self.message.setText(text)
        except RuntimeError:
            pass

    def feature(self):
        return None

    # -- OK / Cancel ---------------------------------------------------------------------------
    def accept(self):
        if self._closed:
            return True
        _flush_picks(self)
        try:
            if not bodies.alive(self.study):
                self.say(tr("The study is gone (undone or deleted)."), error=True)
                return False
            opts, problem = self.read_options()
            curve, wrong = self._curve()
            problem = problem or wrong
            if problem:
                self.say(problem, error=True)
                return False
            sim = _sim()
            problems = core.check(self.category, self.kind, opts, sim.describe_picks(self.picks))
            across = self._bearing_across()
            if across:
                problems.append(across)
            from . import simulation_motion_ui

            wrong = simulation_motion_ui.on_rigid(
                self.study, self.category, self.kind, self.picks
            )[0]
            if wrong:
                problems.append(wrong)
            if problems:
                self.say(tjoin(" ", problems), error=True)
                return False
            if self.editing:
                if not bodies.alive(self.item):
                    self.say(tr("It is gone (undone or deleted)."), error=True)
                    return False
                sim.update_item(self.item, refs=list(self.picks), opts=opts)
                self.made = self.item
            else:
                self.made = sim.add_item(
                    self.study, self.category, self.kind, list(self.picks), opts
                )
            _keep_whole_bodies(self.made, self.picks)
            if self.curve is not None:
                simulation_steps_settings.keep_curve(self.made, curve)
            mode = self._vector_mode()
            if mode is not None:
                sim.keep_direction(
                    self.made,
                    self._angles() if mode == "angle" else None,
                    self.reference if mode == "reference" else None,
                )
        except core.SimulationError as exc:
            self.say(str(exc), error=True)
            return False
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
            self.say(tr("It could not be kept: {error}", error=exc), error=True)
            return False
        label = self.made.Label
        tell_next = not self.editing and self.category in ("constraint", "load")
        self.finish_ok()
        if tell_next:
            say_next(self.study, self.category)
        log("%s %s" % ("edited" if self.editing else "added", label))
        _ui().refresh()
        return True

    def reject(self):
        done = super().reject()
        _ui().refresh()
        return done

    def cleanup(self):
        try:
            _glyphs().clear_preview()
        except Exception:
            pass
        super().cleanup()


def _flush_picks(panel):
    """A click handled a moment later (pickpanel queues selection events for 30 ms) is taken
    now: OK pressed right after a click keeps that pick."""
    try:
        events = getattr(panel, "_events", None)
        if events is not None and events.isActive():
            events.stop()
            panel._process_selection()
    except Exception as exc:
        warn("%s: %s" % (panel.title, exc))


# Direction Type Angle and Reference: the engine keeps the direction they give (a vector); what
# it was counted from is kept beside it, so that Edit shows it again (simulation.keep_direction).
def say_next(study, category=None):
    """The next step of a first study, next to the mouse (simulation_core.next_step): when it
    was just made, or when its first constraint or load was."""
    sim = _sim()
    case = sim.active_case(study)
    held = [i for i in sim.items(study, "constraint", case) if sim.is_holding(i)]
    pushed = sim.items(study, "load", case)
    heated = [i for i in pushed if sim.is_thermal(i)]
    first = {"constraint": held, "load": pushed, None: sim.studies(study.Document)}[category]
    if len(first) == 1:
        kind = sim.study_data(study)["type"]
        forces = len(pushed) > len(heated) or sim.settings(study)["gravity"]["on"]
        commands.tell(rules.next_step(kind, held, forces, heated))


def keep_angles(item, angles):
    """Remember the Angle direction's turns of `item` (None: it has no Angle direction)."""
    _sim().keep_direction(item, angles)


def stored_angles(item, opts):
    """The turns (degrees) of an item made with Direction Type Angle, or None."""
    return _sim().direction_angles(item, opts)


def _keep_whole_bodies(item, picks):
    """A whole-body pick (Local Mesh Control's Body Selection) is kept as (body, ""): the
    engine's list of links dropped a body with no element (simulation._link_list), so the
    control lost what it was on. (Reported to sim-core; harmless once it keeps them.)"""
    if not any(not sub for _obj, sub in picks):
        return
    stored = [(o, s) for o, s in _sim()._picks(item.References)]
    if sorted((o.Name, s) for o, s in stored) == sorted((o.Name, s) for o, s in picks):
        return
    item.References = [(o, s) for o, s in picks]


def _initial_picks(doc):
    """What the person picked before the command: a new item's first picks (not the faces a
    click on another item's row in the browser lit up)."""
    try:
        from . import simulation_browser

        found = [p for p in hole_common.picks(doc) if p[1]]
        return [] if simulation_browser.only_highlight(doc, found) else found
    except Exception:
        return []


def open_item(study, category, item=None, kind=None):
    """Structural Constraints / Structural Loads / Thermal Loads (a thermal `kind`) for `study`
    (Edit when `item` is given)."""
    from . import simulation_dialogs

    doc = study.Document
    initial = _initial_picks(doc) if item is None else ()
    if not commands.finish_open_dialog() or simulation_dialogs._busy(study):
        return None
    try:
        panel = ItemPanel(doc, study, category, item=item, kind=kind, initial=initial)
    except Exception as exc:
        warn("%s: %s" % (category, exc))
        return None
    Gui.Control.showDialog(panel)
    return panel


def edit_item(item):
    """Edit a constraint or load (browser: double-click or Edit)."""
    sim = _sim()
    study = sim.study_of(item)
    if study is None:
        return None
    data = sim.item_data(item)
    info = core.kind_info(data["category"], data["kind"])
    if not info.get("built"):
        commands.tell(tr("{type} is not in Fission 180 yet: suppress or delete it.", type=info["title"]))
        return None
    if info.get("family") == "molding":
        from . import simulation_molding_ui

        return simulation_molding_ui.open_locations(study, item)
    if data["category"] == "simplify":
        from . import simulation_simplify_ui

        return simulation_simplify_ui.open_simplify(study)
    if info.get("family") == "cooling":
        from . import cooling_ui

        return cooling_ui.open_cooling(study, item=item)
    if data["category"] == "preserve":
        from . import shape_study_ui

        return shape_study_ui.open_region(study, item)
    if info.get("family") in (motion.MOTION, motion.START):
        from . import simulation_motion_ui

        return simulation_motion_ui.open_item(study, data["category"], data["kind"], item=item)
    if info.get("family") and info["family"] != "thermal":
        from . import simulation_extras_ui

        return simulation_extras_ui.open_extra(study, data["category"], data["kind"], item=item)
    return open_item(study, data["category"], item=item)


# -- Edit Gravity -------------------------------------------------------------------------------
class GravityPanel(pickpanel.PickPanel):
    """Fusion's Edit Gravity (research 3.5): on or off, the direction by Normal (a picked flat
    face or straight edge, Flip) or by Vector, and the magnitude (standard gravity)."""

    simulation_dialog = True
    title = tr("Edit Gravity")
    icon = "sim_gravity"
    last = None

    def __init__(self, doc, study):
        super().__init__(doc, tr("Edit Gravity"))
        GravityPanel.last = self
        self.study = study
        sim = _sim()
        gravity = sim.settings(study)["gravity"]
        self.direction = list(gravity.get("direction") or [0.0, 0.0, -1.0])
        self.pick = None  # (obj, short) of the face or edge giving the direction
        self.study_names = {b.Name for b in sim.study_bodies(study)}
        self.form.setObjectName("Fission180SimGravity")
        self.on = QtWidgets.QCheckBox(tr("Gravity"))
        self.on.setObjectName("Fission180Sim_gravity_on")
        self.on.setChecked(bool(gravity.get("on")))
        self.layout.addRow(self.on)
        self.kind = QtWidgets.QComboBox()
        self.kind.setObjectName("Fission180Sim_gravity_direction")
        self.kind.addItem(tr("Vector"), "vector")
        self.kind.addItem(tr("Normal"), "normal")
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.layout.addRow(tr("Direction Type"), self.kind)
        self.select = hole_common.SelectionField(self, 0, tr("Select a flat face or straight edge"))
        self.select.button.setObjectName("Fission180SimGravitySelect")
        self.layout.addRow(tr("Direction"), self.select.widget)
        self.fields = {}
        for axis, value in zip("xyz", self.direction):
            field = _number_field("g" + axis, value, "number")
            field.editingFinished.connect(lambda: self.schedule())
            self.layout.addRow(axis.upper(), field)
            self.fields[axis] = field
        self.flip = _toggle("gravity_flip", tr("Flip Direction"), False)
        self.flip.toggled.connect(lambda _on: self.schedule())
        self.layout.addRow(self.flip)
        self.magnitude = _number_field(
            "g", gravity.get("g", 9806.65), "acceleration", shown=doc_units(doc)["acceleration"]
        )
        self.layout.addRow(tr("Magnitude"), self.magnitude)
        note = QtWidgets.QLabel(
            tr("Every body of the study weighs on the model (its material's density).")
        )
        note.setWordWrap(True)
        note.setStyleSheet(HINT_STYLE)
        self.layout.addRow(note)
        self.finish_layout()
        self.start_picking()
        self._kind_changed()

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
        normal = self.kind.currentData() == "normal"
        self.select.widget.setEnabled(normal)
        self.select.set_active(normal)
        for field in self.fields.values():
            field.setEnabled(not normal)
        self.schedule()

    def allow(self, obj, short):
        if self.kind.currentData() != "normal" or obj is None or not short:
            return False
        body = bodies.body_of(obj)
        if body is None:
            return False
        kind = element_kind(short)
        if kind == "faces":
            return surface_kind(obj, short) == "plane"
        if kind == "edges":
            try:
                return "Line" in obj.Shape.getElement(short).Curve.TypeId
            except Exception:
                return False
        return False

    def picks_changed(self, added, dropped):
        if added:
            obj, short, _point = added[-1]
            if self.allow(obj, short):
                self.pick = (obj, short)
                self.select.set_text("%s %s" % (obj.Label, short))
                return True
        if dropped and self.pick is not None:
            for obj, short, _p in dropped:
                if (obj, short) == self.pick:
                    self.pick = None
                    self.select.set_text(None)
                    return True
        return False

    def shown(self):
        if self.pick is None:
            return []
        return [(self.pick[0], [self.pick[1]])]

    def activate(self, _index):
        self.select.set_active(True)

    def clear_field(self, _index):
        self.pick = None
        self.select.set_text(None)
        self._sync()
        self.schedule()

    def read(self):
        """(settings for "gravity", sentence or None)."""
        try:
            if self.kind.currentData() == "normal":
                if self.pick is None:
                    return None, tr("Pick a flat face or a straight edge for the direction.")
                obj, short = self.pick
                element = bodies.global_shape(obj, copy=False).getElement(short)
                if short.startswith("Face"):
                    u0, u1, v0, v1 = element.ParameterRange
                    d = element.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0) * -1.0
                else:
                    a, b = element.Vertexes[0].Point, element.Vertexes[-1].Point
                    d = b - a
                direction = [d.x, d.y, d.z]
            else:
                direction = [_value(self.fields[a]) for a in "xyz"]
            direction = core.unit_vector(direction)
            if self.flip.isChecked():
                direction = [-c for c in direction]
            g = _value(self.magnitude)  # (mm/s^2; a bare number is in the unit shown)
            if g <= 0:
                return None, tr("Gravity needs a magnitude above 0.")
            return {"on": bool(self.on.isChecked()), "direction": direction, "g": g}, None
        except core.SimulationError as exc:
            return None, str(exc)

    def _preview(self):
        values, problem = self.read()
        self.message.setStyleSheet(ERROR_STYLE if problem else HINT_STYLE)
        self.message.setText(problem or "")

    def feature(self):
        return None

    def accept(self):
        if self._closed:
            return True
        _flush_picks(self)
        values, problem = self.read()
        if problem:
            self.message.setStyleSheet(ERROR_STYLE)
            self.message.setText(problem)
            return False
        if not bodies.alive(self.study):
            self.message.setText(tr("The study is gone (undone or deleted)."))
            return False
        try:
            _sim().set_settings(self.study, {"gravity": values})
        except core.SimulationError as exc:
            self.message.setStyleSheet(ERROR_STYLE)
            self.message.setText(str(exc))
            return False
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
            self.message.setStyleSheet(ERROR_STYLE)
            self.message.setText(tr("It could not be kept: {error}", error=exc))
            return False
        self.finish_ok()
        _ui().refresh()
        return True

    def reject(self):
        done = super().reject()
        _ui().refresh()
        return done


def open_gravity(study):
    from . import simulation_dialogs

    if not commands.finish_open_dialog() or simulation_dialogs._busy(study):
        return None
    panel = GravityPanel(study.Document, study)
    Gui.Control.showDialog(panel)
    return panel


# -- Local Mesh Control -------------------------------------------------------------------------
def open_local_mesh(study, item=None):
    """Fusion's Local Mesh Control (research 3.7): smaller elements on picked faces, edges or
    whole bodies (one size per control), blending into the study's size."""
    if "mesh" not in getattr(core, "TABLES", {}):
        commands.tell(
            tr("Local Mesh Control is not in Fission 180 yet: make the Average Element Size smaller "
            "in Settings > Mesh.")
        )
        return None
    return open_item(study, "mesh", item=item, kind="local")
