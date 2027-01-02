# SPDX-License-Identifier: LGPL-2.1-or-later
"""Coil (SOLID > CREATE > Coil) with Fusion's dialog.

Pick a plane or a flat face (the origin squares, or a face; a selected one is taken at
once), click the centre, then a point on the circle (the coil's diameter). The coil
appears with a blue diameter arrow and a height arrow. Fusion's fields: Type (Revolution
and Height / Revolution and Pitch / Height and Pitch / Spiral), Diameter, Rotation
(Clockwise / Counterclockwise), Revolutions, Height, Pitch, Angle, Section (Circular,
Square, Triangular (External), Triangular (Internal)), Section Position (Inside, On
Center, Outside), Section Size, Operation. A coil running into the part becomes a Cut
(a thread groove), like Fusion, unless you picked the operation.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies, change_log, coil, components, extrude_bodies, primitive_bodies, primitives, warn
from . import design_units
from .compat import QtCore, QtWidgets
from .primitives_ui import POSITION_LABELS, PlacedPanel, combo, safe, set_combo, start
from .i18n import tr

TYPE_LABELS = [
    (tr("Revolution and Height"), "rev_height"),
    (tr("Revolution and Pitch"), "rev_pitch"),
    (tr("Height and Pitch"), "height_pitch"),
    (tr("Spiral"), "spiral"),
]
SECTION_LABELS = [
    (tr("Circular"), "circular"),
    (tr("Square"), "square"),
    (tr("Triangular (External)"), "tri_ext"),
    (tr("Triangular (Internal)"), "tri_int"),
]


class CoilPanel(PlacedPanel):
    COUNTS_FRONT = True  # (a positive Height goes to +Y on the Front plane, like Fusion)
    BODIES_PROP = coil.META
    FORMULA_KEYS = ("diameter", "revolutions", "height", "pitch", "angle", "section_size")
    TYPE_ORDER = ("diameter",)
    READY_KEY = "height"
    CIRCLE_KEY = "diameter"
    _told = None  # ((the design's number, what was asked), what coil.auto_into said to it)
    title = tr("Coil")
    icon = "coil"
    kind = "coil"
    clicks = 2
    last = None
    HINTS = (
        tr("Click the centre on the plane."),
        tr("Click a point on the circle, or type the Diameter and press Enter."),
    )

    def _defaults(self):
        lengths = ("diameter", "height", "pitch", "section_size")
        return design_units.start_values(coil.with_defaults({}), lengths, self.doc)

    def _read(self, feature):
        return coil.read(feature)

    def _build(self):
        return coil.build(self.ref, self.options, feature=self.target)

    def _tool(self):
        return None

    def limit_check(self, options):
        coil.check(coil.with_defaults(options))

    def _into(self):
        """Asked twice for each change, for the operation proposed and for the bodies: worked out once (every
        point of the coil's middle is looked for in every body around it)."""
        shape = {k: v for k, v in self.options.items() if k not in ("operation", "into", primitive_bodies.KEY)}
        active = components.active_component(self.doc)
        question = (
            self.target.Name if self.target is not None else "",
            active.Name if active is not None else "",
            self.ref[0].Name if self.ref else "",
            repr((self.ref[1:] if self.ref else None, sorted(shape.items()))),
        )
        number = change_log.number(self.doc)
        if number is None or self._told is None or self._told[0] != (number, question):
            found = yield from coil.auto_into_in_steps(self.doc, self.ref, self.options, self.target)
            self._told = (number, question), found  # (the design changed meanwhile: its number is another one)
        return self._told[1]

    def _start_bodies_row(self):
        """Editing: the row shows the bodies the step was saved with, and asks which ones are in the coil's way
        when the dialog stands there (a change made before that asks by itself)."""
        self._show_bodies_row()
        QtCore.QTimer.singleShot(0, self._ask_bodies)

    @safe
    def _ask_bodies(self):
        if not self._closed and self.bodies_row.stored is not None:
            super()._start_bodies_row()

    def _test_bodies(self):
        """Bodies to Cut from the points along the coil's middle (coil.auto_into), as its
        operation is: its swept solid is slow to build at every change."""
        if self.options.get("operation") not in primitive_bodies.OPERATIONS:
            return
        try:
            found = extrude_bodies.at_once(self._into())
        except Exception:
            found = None
        if found is None:
            self.bodies_row.way = None
            return
        _operation, into, joinable = found
        older = lambda found: sorted(found, key=lambda b: b.ID)  # noqa: E731
        self.bodies_row.set_way(older(into), older(joinable), meets=self._meets)

    def _meets(self, body):
        shape = None if bodies.solid_hidden(body) else extrude_bodies.before_shape(body, self.target)
        return shape is not None and bool(shape.Solids) and coil.meets(shape, self.ref, self.options)

    # -- form -----------------------------------------------------------------------------------------
    def _build_fields(self, form):
        self.type = combo(TYPE_LABELS, self.options["type"], "Fission180Coil_type")
        form.addRow(tr("Type"), self.type)
        self.diameter, _ = self.distance_field(
            form, tr("Diameter"), "diameter", name="Fission180Coil_diameter"
        )
        self.rotation = QtWidgets.QPushButton()
        self.rotation.setCheckable(True)
        self.rotation.setObjectName("Fission180Coil_rotation")
        self.rotation.setToolTip(tr("Click to turn the coil the other way"))
        form.addRow(tr("Rotation"), self.rotation)
        self.revolutions, self.revolutions_label = self.distance_field(
            form, tr("Revolutions"), "revolutions", unit="", name="Fission180Coil_revolutions"
        )
        self.height, self.height_label = self.distance_field(
            form, tr("Height"), "height", name="Fission180Coil_height"
        )
        self.pitch, self.pitch_label = self.distance_field(
            form, tr("Pitch"), "pitch", name="Fission180Coil_pitch"
        )
        self.angle, self.angle_label = self.distance_field(
            form, tr("Angle"), "angle", unit="deg", name="Fission180Coil_angle"
        )
        self.section = combo(SECTION_LABELS, self.options["section"], "Fission180Coil_section")
        form.addRow(tr("Section"), self.section)
        self.section_position = combo(
            POSITION_LABELS, self.options["section_position"], "Fission180Coil_position"
        )
        form.addRow(tr("Section Position"), self.section_position)
        self.section_size, _ = self.distance_field(
            form, tr("Section Size"), "section_size", name="Fission180Coil_section_size"
        )
        self.type.currentIndexChanged.connect(self._type_changed)
        self.section.currentIndexChanged.connect(self._choice)
        self.section_position.currentIndexChanged.connect(self._choice)
        self.rotation.clicked.connect(self._rotation_clicked)

    def _show_fields(self):
        o = self.options
        self._quiet = True
        try:
            set_combo(self.type, o["type"])
            self.diameter.set_value(o["diameter"])
            self.rotation.setChecked(not bool(o["clockwise"]))
            self.revolutions.set_value(float(o["revolutions"]))
            self.height.set_value(o["height"])
            self.pitch.set_value(o["pitch"])
            self.angle.set_value(o["angle"])
            set_combo(self.section, o["section"])
            set_combo(self.section_position, o["section_position"])
            self.section_size.set_value(o["section_size"])
            set_combo(self.operation, o["operation"])
        finally:
            self._quiet = False
        self._update_visibility()
        self.show_formulas()

    def _update_visibility(self):
        uses = coil.USES[self.type.currentData() or "rev_height"]
        self.rotation.setText(tr("Counterclockwise") if self.rotation.isChecked() else tr("Clockwise"))
        for widgets, key in (
            ((self.revolutions.widget, self.revolutions_label), "revolutions"),
            ((self.height.widget, self.height_label), "height"),
            ((self.pitch.widget, self.pitch_label), "pitch"),
            ((self.angle.widget, self.angle_label), "angle"),
        ):
            for widget in widgets:
                widget.setVisible(key in uses)

    def _size_of(self, key, field):
        """A size without its sign; a formula's stays (refused: the step would keep the
        formula, whose value it cannot be)."""
        value = field.value()
        return value if self.options.get("expressions", {}).get(key) else abs(value)

    def _collect(self):
        o = self.options
        o["type"] = self.type.currentData()
        o["diameter"] = self._size_of("diameter", self.diameter)
        o["clockwise"] = not self.rotation.isChecked()
        o["revolutions"] = self.revolutions.value()
        o["height"] = self.height.value()
        o["pitch"] = self._size_of("pitch", self.pitch)
        o["angle"] = self.angle.value()
        o["section"] = self.section.currentData()
        o["section_position"] = self.section_position.currentData()
        o["section_size"] = self._size_of("section_size", self.section_size)

    @safe
    def _type_changed(self, *_):
        """Another type: the values it now takes are filled from the coil as it is, so the
        coil keeps its shape (Fusion shows the same coil described another way)."""
        if self._quiet:
            return
        old = dict(self.options)
        new_type = self.type.currentData()
        try:
            turns, height, pitch = coil.resolved(old)
        except Exception:
            turns, height, pitch = old["revolutions"], old["height"], old["pitch"]
        if new_type == "spiral":
            pitch = max(pitch, design_units.nice(sum(coil.section_extent(old)[:2]) * 1.5))
        elif abs(height) < 1e-9:  # from a flat spiral: rise one pitch per turn
            height = float(old.get("height") or 0.0) or pitch * turns
        self.options.update(revolutions=round(turns, 4), height=height, pitch=pitch)
        self.options["type"] = new_type
        uses = coil.USES[new_type]
        for key in ("revolutions", "height", "pitch", "angle"):
            if key not in uses:  # a hidden field's formula no longer drives anything
                self.drop_formula(key)
        self._show_fields()
        self._changed(new_geometry=True)

    @safe
    def _rotation_clicked(self, *_):
        self._update_visibility()
        self._changed(new_geometry=True)

    # -- placing ----------------------------------------------------------------------------------------
    def _outline(self, points, mouse):
        return self._circle_outline(points, mouse)

    def _live(self, points, mouse):
        self._live_diameter(points, mouse, self.diameter)

    def _placed(self, points):
        (cx, cy), (px, py) = points
        diameter = 2.0 * math.hypot(px - cx, py - cy)
        size = design_units.nice(diameter / 10.0)
        height = design_units.nice(diameter)
        revolutions = 5.0
        self.options.update(
            x=cx,
            y=cy,
            diameter=diameter,
            section_size=size,
            height=height,
            revolutions=revolutions,
            pitch=height / revolutions,
        )

    # -- handles ------------------------------------------------------------------------------------------
    def _handle_specs(self):
        o = self.options
        frame = primitives.global_frame(self.ref, self.options)
        u = frame.Rotation.multVec(App.Vector(1, 0, 0))
        n = frame.Rotation.multVec(App.Vector(0, 0, 1))
        center = frame.multVec(App.Vector(float(o["x"]), float(o["y"]), 0))
        specs = [
            (
                "diameter",
                center,
                u * -1.0,
                float(o["diameter"]),
                0.5,
                lambda v: self._size_value("diameter", self.diameter, v),
            )
        ]
        if "height" in coil.USES[o["type"]]:
            specs.append(("height", center, n, float(o["height"]), 1.0, self._height_dragged))
        return specs

    def _height_dragged(self, value):
        self._height_value(self.height, value)


def edit(feature):
    """Open the Coil dialog on an existing coil (timeline double-click)."""
    from . import commands

    try:
        if Gui.Control.activeDialog() and not commands.finish_open_dialog():
            return
        if not coil.is_ours(feature):
            Gui.ActiveDocument.setEdit(feature.Name)
            return
        Gui.Control.showDialog(CoilPanel(feature.Document, feature=feature))
    except Exception as exc:
        warn("could not edit %s: %s" % (feature.Label, exc))


class CoilCommand:
    def GetResources(self):
        from . import ui_icon_path

        return {
            "MenuText": tr("Coil"),
            "ToolTip": tr("Coil: pick a plane or flat face, click the centre and the diameter; "
            "revolutions, height, pitch, angle, section shape and size"),
            "Pixmap": ui_icon_path("coil"),
        }

    def IsActive(self):
        return True

    def Activated(self):
        try:
            start(CoilPanel)
        except Exception as exc:
            warn("Coil failed to start: %s" % exc)


COMMANDS = {"Fission180_Coil": CoilCommand}
EDITORS = {"Fission180::" + coil.KIND: edit}
