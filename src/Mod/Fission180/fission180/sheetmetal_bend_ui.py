# SPDX-License-Identifier: LGPL-2.1-or-later
"""SHEET METAL > CREATE > Bend, with Fusion's dialog (Fusion's Fold).

Click the Stationary Side (a top or bottom face of the sheet, on the side that stays), then
the Bend Lines (straight sketch lines drawn on that face; several can be picked). Angle,
Bend Line position Start / Center / End (where the line sits on the bend zone in the flat
sheet), Flip (bend down instead of up), Bend Relief / Corner Relief, and a Bend Radius
override. The sheet swings round live; the round handle on the bend drags the angle, with its
value box. Double-click the step in the timeline to edit. Geometry: sheetmetal_bend.py.
"""

import FreeCAD as App

from . import bodies, sheetmetal_bend as sb, sheetmetal_bend_core as core, ui_icon_path, warn
from . import sheetmetal_bend_panel as smp
from .i18n import tr

POSITION_ITEMS = [
    (core.POSITION_LABELS["start"], "start", True, tr("The line is where the bend starts (stationary side)")),
    (core.POSITION_LABELS["center"], "center", True, tr("The line is the middle of the bend")),
    (core.POSITION_LABELS["end"], "end", True, tr("The line is where the bend ends (moving side)")),
]
MIN_ANGLE = 1.0  # degrees: the flattest bend the handle gives


def _stationary_face(shape, short, thickness):
    """True when the face `short` of the sheet can stay put in a Bend: a flat top or bottom
    face (the sheet behind it, `thickness` away)."""
    face = shape.getElement(short)
    return sb.is_plane(face) and sb.face_thickness(shape, face, thickness)


class BendPanel(smp.SmPanel):
    title = tr("Bend")
    edit_title = tr("Edit Bend")
    icon = "sm_bend"
    SKETCH_BOXES = ("lines",)
    BOXES = [
        ("stationary", tr("Stationary Side"), tr("Select a face"), False),
        ("lines", tr("Bend Lines"), tr("Select lines"), True),
    ]
    last = None

    def default_options(self):
        opts = sb.default_options()
        try:
            opts["radius"] = sb.rule_values(self.body)[1]
        except Exception:
            opts["radius"] = 1.0
        return opts

    def build_fields(self):
        self.common = {k: self.options.get(k) for k in sb.LINE_KEYS}
        self.line_settings = dict(self.options.get("lines") or {})
        self._loading = False
        self.add_combo(
            "line",
            tr("Values For"),
            [(tr("All lines"), "")],
            tr("Fusion's row per bend line: pick a line here to give it its own angle, "
            "position, flip and Bend Relief"),
        )
        self.add_angle("angle", tr("Angle"), tr("How far the sheet is bent (90° = square)"))
        self.add_combo(
            "position",
            tr("Bend Line"),
            POSITION_ITEMS,
            tr("Where the sketch line sits on the bend zone in the flat sheet"),
        )
        self.add_check("flip", tr("Flip"), tr("Bend the other way (down instead of up)"))
        self.add_check(
            "bend_relief",
            tr("Bend Relief"),
            tr("Cut the rule's bend relief where a bend ends beside sheet that stays (a tab)"),
        )
        self.add_check(
            "corner_relief",
            tr("Corner Relief"),
            tr("Not available yet in Fission 180: bend lines whose bend zones meet are refused "
            "(use Bend Line Start or End). docs/fission180/parity/sheet-metal-more.md"),
        )
        # shown greyed (as Fusion's row is there) rather than a box that changes nothing
        self.fields["corner_relief"].setEnabled(False)
        self.add_check(
            "override_radius",
            tr("Override Bend Radius"),
            tr("Use this radius instead of the sheet metal rule's"),
        )
        self.add_length("radius", tr("Bend Radius"), tr("Inner bend radius"))
        self.fields_changed("override_radius")

    def fields_changed(self, key):
        self.show_row("radius", bool(self.value("override_radius")))
        if getattr(self, "_loading", False):
            return
        if key == "line":
            self._load_line()
        elif key in sb.LINE_KEYS:
            chosen = self.value("line")
            values = {k: self.value(k) for k in sb.LINE_KEYS}
            if chosen:
                self.line_settings[chosen] = values
                box = self.fields["line"]
                text = box.currentText()
                if not text.endswith(" *"):
                    box.setItemText(box.currentIndex(), text + " *")  # has its own values
            else:
                self.common.update(values)
        if key in ("angle", "flip", "position", "bend_relief", "line"):
            self.after_preview()

    def _load_line(self):
        """Show the chosen line's own values (or the common ones)."""
        chosen = self.value("line")
        values = dict(self.common)
        if chosen:
            values.update(self.line_settings.get(chosen, {}))
        self._loading = True
        try:
            for k in sb.LINE_KEYS:
                if values.get(k) is not None:
                    self.set_value(k, values[k])
        finally:
            self._loading = False

    def _line_items(self):
        """The Values For list: All lines, then each picked line."""
        box = self.fields.get("line")
        if box is None:
            return
        keys = [sb.line_key(o, s) for o, s, _p in self.picks["lines"]]
        current = box.currentData()
        self._loading = True
        try:
            box.clear()
            box.addItem(tr("All lines"), "")
            for i, key in enumerate(keys, start=1):
                mark = " *" if key in self.line_settings else ""
                box.addItem(tr("Line {number}", number=i) + mark, key)
            index = box.findData(current if current in keys else "")
            box.setCurrentIndex(max(0, index))
        finally:
            self._loading = False
        self._load_line()

    def _picks_updated(self, schedule=True):
        try:
            self._line_items()
        except Exception as exc:
            warn("Bend lines list: %s" % exc)
        super()._picks_updated(schedule)

    def hint(self):
        if not self.picks["stationary"]:
            return tr("Click the face that stays where it is (top or bottom of the sheet).")
        if not self.picks["lines"]:
            return tr("Click the sketch lines to bend along (draw them on that face first).")
        return tr("Click more lines, or a picked one to drop it. Drag the round handle for the angle.")

    def accept_pick(self, box, obj, short):
        if box == "stationary":
            if obj is not self.base or not short.startswith("Face"):
                return False
            thickness = sb.rule_values(self.body)[0]
            return self.measured(_stationary_face, self.base.Shape, short, thickness)
        if box == "lines":
            if obj.TypeId != "Sketcher::SketchObject" or not short.startswith("Edge"):
                return False
            import Part

            edge = obj.Shape.getElement(short)
            return isinstance(edge.Curve, (Part.Line, Part.LineSegment))
        return False

    def _local_point(self):
        obj, short, point = self.picks["stationary"][0]
        place = self.body.getGlobalPlacement()
        if point is None:
            return obj.Shape.getElement(short).CenterOfMass
        return place.inverse().multVec(point)

    def _lines(self):
        grouped = []
        for obj, short, _p in self.picks["lines"]:
            for entry in grouped:
                if entry[0] is obj:
                    entry[1].append(short)
                    break
            else:
                grouped.append((obj, [short]))
        return grouped

    def collect(self):
        opts = super().collect()
        opts["radius"] = float(self.value("radius"))
        opts.update(getattr(self, "common", {}))
        keys = set(sb.line_key(o, s) for o, s, _p in self.picks["lines"])
        opts["lines"] = {k: v for k, v in getattr(self, "line_settings", {}).items() if k in keys}
        opts.pop("line", None)
        return opts

    def check(self, options):
        for values in [options] + list(options.get("lines", {}).values()):
            problems = core.check_bend(float(values.get("angle", options["angle"])), 1.0, 1.0)
            if problems:
                raise sb.SheetMetalError(problems[0])

    def make_feature(self, options):
        face = self.picks["stationary"][0][1]
        return sb.make(
            self.body, self.base, face, self._local_point(), self._lines(), options, hide=False
        )

    def finished(self, obj):
        sb.hide_sketches(obj)

    def apply_feature(self, options):
        face = self.picks["stationary"][0][1]
        sb.apply(self.target, self.base, face, self._local_point(), self._lines(), options)
        self.target.touch()

    def read_feature(self, feature):
        base, face, point, lines, options = sb.read(feature)
        place = bodies.body_of(feature).getGlobalPlacement()
        if face:
            self.picks["stationary"] = [(base, face, place.multVec(point))]
        self.picks["lines"] = [(o, s, None) for o, subs in lines for s in subs]
        self.active = "lines"
        return options

    # -- the angle handle ----------------------------------------------------------------
    def after_preview(self):
        try:
            self._make_handle()
        except Exception as exc:
            warn("Bend handle unavailable: %s" % exc)

    def _make_handle(self):
        from . import revolve_ui

        if self._closed:
            return
        handle = self.handles.get("angle")
        if handle is not None:
            try:
                if handle.dragging():
                    return
            except Exception:
                pass
            handle.remove()
            self.handles.pop("angle", None)
        if not self.ready() or self.target is None:
            return
        opts = self.collect()
        lines = self._lines()
        chosen = self.value("line") if "line" in self.fields else ""
        if chosen:  # the handle sits on the line whose values are shown
            for obj, short, _p in self.picks["lines"]:
                if sb.line_key(obj, short) == chosen:
                    lines = [(obj, [short])]
                    opts.update(opts.get("lines", {}).get(chosen, {}))
        frame = bend_frame(
            self.base, self.picks["stationary"][0][1], self._local_point(), lines, opts
        )
        if frame is None:
            return
        place = self.body.getGlobalPlacement()
        centre, axis, zero, size = frame
        centre = place.multVec(centre)
        axis = place.Rotation.multVec(axis)
        zero = place.Rotation.multVec(zero)
        self.handles["angle"] = revolve_ui.AngleHandle(
            centre,
            axis,
            zero,
            size,
            float(opts["angle"]),
            size * 0.3,
            on_drag=self._dragged,
            on_release=self._dragged,
            lowest=MIN_ANGLE,
        )
        field = self.fields["angle"]
        self.value_boxes.attach(
            self.handles["angle"], "angle", lambda: field.widget.text(), self._typed_angle
        )

    def _dragged(self, angle):
        if self._closed:
            return
        # turned back through flat it stops there (Flip bends the other way)
        value = max(MIN_ANGLE, min(180.0, round(float(angle), 1)))
        self.set_value("angle", value)
        self.schedule()

    def _typed_angle(self, text):
        if self._closed:
            return
        field = self.fields["angle"]
        try:
            field.take(field.parse(text))
        except Exception:
            pass
        self.schedule()


def bend_frame(base, face_name, point, lines, options):
    """(centre, axis, zero, size) of the angle handle for the first bend line (body-local):
    on the bend's axis, turning the way the bend does, from the flat moving side."""
    try:
        shape = base.Shape
        face = shape.getElement(face_name)
        flat = sb.bend_lines_on(face, sb.line_points(lines))
    except Exception:
        return None
    if not flat:
        return None
    normal = sb.plane_normal(face)
    a, b = flat[0][0], flat[0][1]
    along = sb.unit(b - a)
    across = normal.cross(along)
    if (point - a).dot(across) > 0:
        along = along * -1.0
        across = across * -1.0
    up = not bool(options.get("flip"))
    mid = (a + b) * 0.5
    size = max(4.0, min(shape.BoundBox.DiagonalLength * 0.15, 25.0))
    axis = along if up else along * -1.0
    return mid, axis, across, size


class ViewProviderBend(smp.StepViewProvider):
    ICON = "sm_bend"

    def edit(self, obj):
        edit(obj)


def edit(obj):
    smp.edit(BendPanel, obj)


class BendCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Bend"),
            "ToolTip": tr("Bend a flat sheet metal body along sketch lines: pick the face that "
            "stays, then the lines; angle, bend line position and flip"),
            "Pixmap": ui_icon_path("sm_bend"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        smp.start(BendPanel)


COMMANDS = {"Fission180_SheetMetalBend": BendCommand}
EDITORS = {"Fission180::" + sb.KIND: edit}
smp.register_kinds({sb.KIND: ("Bend", "sm_bend")}, {sb.KIND: [("Angle", "Angle")]})
