# SPDX-License-Identifier: LGPL-2.1-or-later
"""Gear (SOLID > CREATE > Gear): spur, internal (ring) and rack gears with a live preview.

Pick a plane or a flat face (the origin squares, or a face; a selected one is taken at
once); the gear's outline follows the mouse; click its centre (a rack: the middle of its
pitch line). The gear appears with a blue thickness arrow (drag it, or type in its box).
The fields are those of Fusion's Spur Gear sample (Standard, Pressure Angle, Module or
Diametral Pitch, Number of Teeth, Backlash, Root Fillet Radius, Thickness, Hole Diameter,
Pitch Diameter read-only) plus Type (Spur / Internal / Rack), Symmetric, an internal
gear's Rim Thickness and a rack's size and height. Every change redraws the gear at once;
a parameter typed in a field keeps driving it. OK keeps it as one timeline step "Gear"
(double-click it to edit), Cancel or Esc removes it. Operation Join / Cut / New Body (the
first choice, like Fusion's sample, which always makes a new component) / New Component.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui

from . import gear, gear_core, warn
from . import design_units
from .compat import QtWidgets
from .primitives_ui import PlacedPanel, combo, cross_points, safe, set_combo, start
from .i18n import tr

TYPE_LABELS = [(tr("Spur"), "spur"), (tr("Internal", about="gear with its teeth on the inside"), "internal"), (tr("Rack"), "rack")]
STANDARD_LABELS = [(tr("Metric"), "metric"), (tr("English", about="standard: in inches"), "english")]
ANGLE_LABELS = [("14.5 deg", 14.5), ("20 deg", 20.0), ("25 deg", 25.0)]
RACK_SIZE_LABELS = [(tr("Number of Teeth"), "teeth"), (tr("Length"), "length")]
# Values that stay as they were left for the next gear of this session (Fusion's sample
# remembers its last inputs); the place, operation and formulas never carry over.
LENGTHS = ("backlash", "fillet", "thickness", "hole", "rim", "rack_length", "rack_height")
REMEMBERED = (
    "type",
    "standard",
    "module",
    "diametral_pitch",
    "teeth",
    "pressure_angle",
    "backlash",
    "fillet",
    "thickness",
    "symmetric",
    "hole",
    "rim",
    "rack_size",
    "rack_length",
    "rack_height",
)


class GearPanel(PlacedPanel):
    BODIES_PROP = gear.META
    FORMULA_KEYS = gear_core.NUMBER_KEYS
    NO_LIMIT_KEYS = ("teeth",)  # a whole number: refused with the reason instead
    TYPE_ORDER = ()
    READY_KEY = "thickness"
    title = tr("Gear")
    icon = "gear"
    kind = "gear"
    clicks = 1
    last = None
    remembered = {}
    HINTS = (tr("Click the gear's centre on the plane (a rack: the middle of its pitch line)."),)

    def _defaults(self):
        """A gear in an inch design starts as an English one (a diametral pitch), as Fusion's
        Spur Gear sample does."""
        start = gear.with_defaults({})
        if design_units.design_is_inch(self.doc):
            start["standard"] = "english"
        return design_units.start_values(start, LENGTHS, self.doc, GearPanel.remembered)

    def _read(self, feature):
        return gear.read(feature)

    def _build(self):
        return gear.build(self.ref, self.options, feature=self.target)

    def _tool(self):
        """The gear's solid (design coordinates) for the operation proposed, or None."""
        try:
            return gear._tool_shape(self.ref, self.options)
        except Exception:
            return None

    def limit_check(self, options):
        gear.check(gear.with_defaults(options))

    # Started from the SpurGear entry of Scripts and Add-Ins: Fusion's sample always makes
    # a new component ("Spur Gear (20 teeth)"); the book's Gear Train counts on it (its
    # dialog has no Operation to choose). CREATE > Gear starts as a New Body, as before.
    as_sample = False

    def __init__(self, *args, **kwargs):
        self.from_sample = bool(GearPanel.as_sample)
        GearPanel.as_sample = False
        self.active_before = None
        if self.from_sample:
            # Fusion's sample adds its component to the design itself (rootComponent.
            # occurrences.addNewComponent), whatever is active, and activates nothing:
            # the second gear of the book's Gear Train went INSIDE the first one's
            # component, which the first OK had left active. The design is the active
            # component while the sample's dialog is open; what was active is active
            # again when it closes (wave 7, replay-f).
            self._sample_to_root(args[0] if args else kwargs.get("doc"))
        super().__init__(*args, **kwargs)

    def _defaults_for_new(self):
        """A new gear counts its thickness Fusion's way on the Front plane (+Y:
        gear.thickness_sign); one being edited keeps what it was made with."""
        self.options[gear.FRONT_KEY] = True

    def _sample_to_root(self, doc):
        try:
            from . import components

            self.active_before = components.active_component(doc)
            if self.active_before is not None:
                components.set_active(None, doc)
        except Exception as exc:
            warn("Gear from the sample: %s" % exc)

    def _restore_active(self):
        if not getattr(self, "from_sample", False):
            return
        try:
            from . import components

            before = self.active_before
            if before is not None and getattr(before, "Document", None) is None:
                before = None  # (it was deleted meanwhile)
            if components.active_component(self.doc) is not before:
                components.set_active(before, self.doc)
        except Exception as exc:
            warn("Gear from the sample: %s" % exc)

    def reject(self):
        done = super().reject()
        self._restore_active()
        return done

    def _auto(self, wanted):
        """A gear pushed mostly into a body cuts it (the rule every tool follows:
        extrude_bodies_core.operation_into; it stayed a New Body before 2026-12-17);
        otherwise it is a part of its own: New Body (never a Join guessed from what it
        touches). Started as Fusion's SpurGear sample: always a New Component."""
        if getattr(self, "from_sample", False):
            return "new_component"
        return "cut" if wanted == "cut" else "new_body"

    # -- form -------------------------------------------------------------------------------------
    def _build_form(self):
        self._outline_cache = (None, [])
        super()._build_form()
        index = self.operation.findData("intersect")
        if index >= 0:
            self.operation.removeItem(index)  # a Pad / Pocket: no Intersect
        set_combo(self.operation, self.options["operation"])

    def _build_fields(self, form):
        o = self.options
        self.type = combo(TYPE_LABELS, o["type"], "Fission180Gear_type")
        form.addRow(tr("Type"), self.type)
        self.standard = combo(STANDARD_LABELS, o["standard"], "Fission180Gear_standard")
        form.addRow(tr("Standard", about="a norm, like ISO or ASME"), self.standard)
        self.angle = combo(ANGLE_LABELS, float(o["pressure_angle"]), "Fission180Gear_angle")
        form.addRow(tr("Pressure Angle"), self.angle)
        self.module, self.module_label = self.distance_field(
            form, tr("Module", about="gear: the size of its teeth"), "module", name="Fission180Gear_module"
        )
        self.dp, self.dp_label = self.distance_field(
            form, tr("Diametral Pitch"), "diametral_pitch", unit="", name="Fission180Gear_dp"
        )
        self.dp.widget.setToolTip(tr("Teeth per inch of pitch diameter"))
        self.rack_size = combo(RACK_SIZE_LABELS, o["rack_size"], "Fission180Gear_rack_size")
        self.rack_size_label = QtWidgets.QLabel(tr("Rack Size"))
        form.addRow(self.rack_size_label, self.rack_size)
        self.teeth, self.teeth_label = self.distance_field(
            form, tr("Number of Teeth"), "teeth", unit="", name="Fission180Gear_teeth"
        )
        self.rack_length, self.rack_length_label = self.distance_field(
            form, tr("Rack Length"), "rack_length", name="Fission180Gear_rack_length"
        )
        self.backlash, _ = self.distance_field(
            form, tr("Backlash"), "backlash", name="Fission180Gear_backlash"
        )
        self.backlash.widget.setToolTip(tr("Each tooth is this much thinner at the pitch circle"))
        self.fillet, _ = self.distance_field(
            form, tr("Root Fillet Radius"), "fillet", name="Fission180Gear_fillet"
        )
        self.thickness, _ = self.distance_field(
            form, tr("Thickness"), "thickness", name="Fission180Gear_thickness"
        )
        self.symmetric = QtWidgets.QCheckBox(tr("Symmetric"))
        self.symmetric.setObjectName("Fission180Gear_symmetric")
        self.symmetric.setToolTip(tr("Half the thickness on each side of the plane"))
        form.addRow("", self.symmetric)
        self.hole, self.hole_label = self.distance_field(
            form, tr("Hole Diameter"), "hole", name="Fission180Gear_hole"
        )
        self.hole.widget.setToolTip(tr("Bore hole through the gear's centre (0 = none)"))
        self.rim, self.rim_label = self.distance_field(
            form, tr("Rim Thickness"), "rim", name="Fission180Gear_rim"
        )
        self.rim.widget.setToolTip(tr("The ring of material outside the teeth's roots"))
        self.rack_height, self.rack_height_label = self.distance_field(
            form, tr("Height"), "rack_height", name="Fission180Gear_rack_height"
        )
        self.rack_height.widget.setToolTip(tr("Material under the roots of the rack's teeth"))
        self.pitch_value = QtWidgets.QLineEdit()
        self.pitch_value.setReadOnly(True)
        self.pitch_value.setObjectName("Fission180Gear_pitch_diameter")
        self.pitch_label = QtWidgets.QLabel(tr("Pitch Diameter"))
        form.addRow(self.pitch_label, self.pitch_value)
        self.type.currentIndexChanged.connect(self._type_changed)
        self.standard.currentIndexChanged.connect(self._standard_changed)
        self.angle.currentIndexChanged.connect(self._choice)
        self.rack_size.currentIndexChanged.connect(self._rack_size_changed)
        self.symmetric.toggled.connect(self._choice)

    def _show_fields(self):
        o = self.options
        self._quiet = True
        try:
            set_combo(self.type, o["type"])
            set_combo(self.standard, o["standard"])
            set_combo(self.angle, float(o["pressure_angle"]))
            set_combo(self.rack_size, o["rack_size"])
            for key in gear_core.NUMBER_KEYS:
                field = self.fields.get(key)
                if field is not None:
                    field.set_value(float(o[key]))
            self.symmetric.setChecked(bool(o["symmetric"]))
            set_combo(self.operation, o["operation"])
        finally:
            self._quiet = False
        self._update_visibility()
        self.show_formulas()
        self._show_sizes()

    def _update_visibility(self):
        kind = self.type.currentData() or "spur"
        english = self.standard.currentData() == "english"
        by_length = kind == "rack" and self.rack_size.currentData() == "length"
        shown = {
            (self.module.widget, self.module_label): not english,
            (self.dp.widget, self.dp_label): english,
            (self.rack_size, self.rack_size_label): kind == "rack",
            (self.teeth.widget, self.teeth_label): not by_length,
            (self.rack_length.widget, self.rack_length_label): by_length,
            (self.hole.widget, self.hole_label): kind == "spur",
            (self.rim.widget, self.rim_label): kind == "internal",
            (self.rack_height.widget, self.rack_height_label): kind == "rack",
        }
        for widgets, visible in shown.items():
            for widget in widgets:
                widget.setVisible(visible)
        self.pitch_label.setText(tr("Pitch", about="distance between two teeth") if kind == "rack" else tr("Pitch Diameter"))

    def _show_sizes(self):
        """The read-only Pitch Diameter (a rack: its pitch, the distance between teeth)."""
        try:
            s = gear_core.sizes(self.options)
            value = s["pitch"] if self.options["type"] == "rack" else s["pitch_diameter"]
            text = design_units.length_text(value, self.doc)
        except Exception:
            text = ""
        if self.pitch_value.text() != text:
            self.pitch_value.setText(text)

    def _collect(self):
        o = self.options
        o["type"] = self.type.currentData()
        o["standard"] = self.standard.currentData()
        o["pressure_angle"] = float(self.angle.currentData())
        o["rack_size"] = self.rack_size.currentData()
        for key in gear_core.NUMBER_KEYS:
            field = self.fields.get(key)
            if field is None:
                continue
            value = field.value()
            if key == "thickness":
                o[key] = value
            elif key == "teeth":
                o[key] = int(round(value)) if abs(value - round(value)) < 1e-6 else value
            else:
                o[key] = abs(value)
        o["symmetric"] = self.symmetric.isChecked()

    def _changed(self, new_geometry=False):
        super()._changed(new_geometry)
        self._show_sizes()

    @safe
    def _type_changed(self, *_):
        if self._quiet:
            return
        self._collect()
        uses = gear_core.USES[self.options["type"]]
        for key in ("hole", "rim", "rack_length", "rack_height"):
            if key not in uses:
                self.drop_formula(key)  # a hidden field's formula no longer drives anything
        self._update_visibility()
        self._changed(new_geometry=True)

    @safe
    def _standard_changed(self, *_):
        """Metric <-> English: the other measure of the same tooth size (the gear keeps its
        size, as the Coil keeps its shape when its type changes)."""
        if self._quiet:
            return
        old = self.options.get("standard", "metric")
        new = self.standard.currentData()
        if new == old:
            return
        try:
            m = gear_core.module_of(self.options)
        except gear_core.GearError:
            m = float(gear_core.DEFAULTS["module"])
        if new == "english":
            self.options["diametral_pitch"] = round(gear_core.INCH / m, 4)
            self.drop_formula("module")
        else:
            self.options["module"] = round(m, 4)
            self.drop_formula("diametral_pitch")
        self.options["standard"] = new
        self._show_fields()
        self._changed(new_geometry=True)

    @safe
    def _rack_size_changed(self, *_):
        if self._quiet:
            return
        self._collect()
        try:
            if self.options["rack_size"] == "length":
                s = gear_core.sizes(dict(self.options, rack_size="teeth"))
                self.options["rack_length"] = round(s["rack_length"], 3)  # the same rack
                self.drop_formula("rack_length")
            else:
                s = gear_core.sizes(dict(self.options, rack_size="length"))
                self.options["teeth"] = max(1, s["rack_teeth"])  # the whole teeth it held
                self.drop_formula("teeth")
        except gear_core.GearError:
            pass  # a module of 0: the dialog says so
        self._show_fields()
        self._changed(new_geometry=True)

    # -- placing ----------------------------------------------------------------------------------
    def _local_outline(self):
        """The gear's outline around its own centre (cached: it changes only with the
        values, not with the mouse)."""
        key = tuple(
            (k, repr(v))
            for k, v in sorted(self.options.items())
            if k not in ("x", "y", "thickness", "symmetric", "operation", "expressions")
        )
        if self._outline_cache[0] != key:
            try:
                lines = gear_core.polylines(self.options)
            except Exception:
                lines = []
            turn = math.radians(float(self.options.get("rotation", 0.0)))
            if turn:  # (made turned by the AI tools)
                c, s = math.cos(turn), math.sin(turn)
                lines = [[(c * x - s * y, s * x + c * y) for x, y in line] for line in lines]
            self._outline_cache = (key, lines)
        return self._outline_cache[1]

    def _outline(self, points, mouse):
        x, y = mouse
        out = [[(x + px, y + py) for px, py in line] for line in self._local_outline()]
        return out + cross_points(x, y, self._mark())

    def _placed(self, points):
        x, y = points[0]
        self.options.update(x=x, y=y)

    # -- handles ----------------------------------------------------------------------------------
    def _handle_specs(self):
        o = self.options
        frame = gear.primitives.global_frame(self.ref)
        n = frame.Rotation.multVec(App.Vector(0, 0, gear.thickness_sign(self.ref, o)))
        center = frame.multVec(gear._offset(self.ref, o).Base)
        thickness = float(o["thickness"])
        scale = 1.0
        if o.get("symmetric"):  # half each way; below 0 is the same gear
            thickness, scale = abs(thickness), 0.5
        return [("thickness", center, n, thickness, scale, self._thickness_dragged)]

    def _lowest(self, name):
        """Symmetric goes the same way out on both sides: less than 0 means nothing there."""
        return 0.01 if name == "thickness" and self.options.get("symmetric") else None

    def _thickness_dragged(self, value):
        value = design_units.dragged(value, self.doc)
        if abs(value) < 0.01:
            value = 0.01 if value >= 0 else -0.01
        self.options["thickness"] = value
        self.set_field(self.thickness, value)

    # -- values that do not make a gear -----------------------------------------------------------
    def _apply_once(self):
        """The Operation picked stays picked while the values do not make a gear. (The
        shared code shows the operation of the last gear that worked instead: New Component
        picked while the root fillet did not fit went back to New Body without a word, and
        the gear was then made as a body. Book parity report, Gear Train.)"""
        wanted = self.options.get("operation")
        super()._apply_once()
        if self.error and wanted and self.options.get("operation") != wanted:
            self.options["operation"] = wanted
            self._quiet = True
            try:
                set_combo(self.operation, wanted)
            finally:
                self._quiet = False

    def accept(self):
        """OK with values that do not make a gear is refused, and says so next to the
        pointer too: the gear still shown is the last one that worked (with the values
        of the gear made before, when nothing else worked yet), which looked like OK had
        made a copy of the previous gear (book parity report, bug 19)."""
        done = super().accept()
        if done:
            self._restore_active()
        try:
            reason = self.error or self.formula_error
            if not done and reason and self.target is not None:
                from . import commands

                commands.tell(
                    tr("Gear not made: {reason} (the gear shown is the last one that worked)", reason=reason)
                )
        except Exception as exc:
            warn("Gear OK: %s" % exc)
        return done

    # -- OK ---------------------------------------------------------------------------------------
    def _finishing(self, feature):
        kept = {k: self.options[k] for k in REMEMBERED if k in self.options}
        GearPanel.remembered = design_units.remembering(kept, self.doc)
        self._name_component(feature)

    def _name_component(self, feature):
        """A gear made as a New Component: the component is named like Fusion's SpurGear
        sample names its component, "Spur Gear (20 teeth)" (a name the user gave stays)."""
        try:
            import re

            from . import components

            if self.options.get("operation") != "new_component":
                return
            body = gear.primitives.owner_body(feature)
            part = components.container_of(body) if body is not None else None
            if part is None or len(components_bodies(part)) != 1:
                return
            label = part.Label or ""
            if re.match(r"^Component\d*$", label) or gear_core.is_component_name(label):
                wanted = gear_core.component_name(self.options)
                if label != wanted:
                    part.Label = wanted
        except Exception as exc:
            warn("could not name the gear's component: %s" % exc)


def components_bodies(part):
    """The bodies directly in a component (a gear's own component holds only the gear)."""
    return [o for o in part.Group if o.TypeId == "PartDesign::Body"]


def edit(feature):
    """Open the Gear dialog on an existing gear (timeline double-click)."""
    from . import commands

    try:
        if Gui.Control.activeDialog() and not commands.finish_open_dialog():
            return
        if not gear.is_ours(feature):
            Gui.ActiveDocument.setEdit(feature.Name)
            return
        Gui.Control.showDialog(GearPanel(feature.Document, feature=feature))
    except Exception as exc:
        warn("could not edit %s: %s" % (feature.Label, exc))


class GearCommand:
    def GetResources(self):
        from . import ui_icon_path

        return {
            "MenuText": tr("Gear"),
            "ToolTip": tr("Gear: spur, internal (ring) or rack. Pick a plane or flat face and "
            "click the centre; module or diametral pitch, teeth, pressure angle, backlash, "
            "root fillet, thickness and bore hole, with a live preview"),
            "Pixmap": ui_icon_path("gear"),
        }

    def IsActive(self):
        return True

    def Activated(self):
        try:
            start(GearPanel)
        except Exception as exc:
            warn("Gear failed to start: %s" % exc)


COMMANDS = {"Fission180_Gear": GearCommand}
EDITORS = {"Fission180::" + gear.KIND: edit}
