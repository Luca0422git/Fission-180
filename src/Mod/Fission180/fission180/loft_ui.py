# SPDX-License-Identifier: LGPL-2.1-or-later
"""Loft command with Fusion's dialog.

Profiles: click them in the order the loft goes through: inside closed sketch areas (shaded
blue), flat faces of the part, or a sketch point (only first or last: a dome or a cone). They
are listed in that order; move one up or down or take it out with the buttons next to the
list, or click it again in the 3D view. Guide Type Rails: click the Rails box, then curves
the side must run along; Centerline: one curve the profiles stay square to. Closed lofts the
last profile back to the first. Tangent Edges Merge lofts profile curves joined smoothly
into one side face. First Profile / Last Profile set how the loft leaves the first profile and
meets the last (Fusion's end conditions): a sketch profile Connected or Direction (Takeoff
Weight, Takeoff Angle), a face of the part Connected (G0), Tangent (G1) or Curvature (G2), a
point Sharp or Point Tangent (a dome), with a Tangency Weight; with rails or a centerline too
(they bend the loft near its ends), and on a closed loft at the first profile (Direction: the
loop passes through it that way). A ball on every closed profile is where its outline starts:
the balls loft to each other, and dragging one along its outline untwists a loft (Fusion's
points). Rails may be sketch curves or edges of any body. Lofting
into material switches to Cut, unless you picked the operation yourself. Problems are shown
in the dialog, which then stays open.
"""

import time

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies_row_ui, commands, curve_pick, curves, extrude, extrude_finish, log
from . import extrude_bodies, loft, loft_dots_ui, loft_ends_core
from . import preview, profile_pick, taskui, ui_icon_path, warn
from . import proposed_operation
from .compat import QtCore, QtGui, QtWidgets
from . import layout_items
from .hole_common import SelectionField
from .taskui import DistanceField, Panel
from . import pointer
from .i18n import known_text, tfmt, tr

safe = curve_pick.safe("loft")

GUIDE_LABELS = [(tr("Rails"), "rails"), (tr("Centerline"), "centerline")]
OPERATION_LABELS = [
    (tr("Join"), "join"),
    (tr("Cut"), "cut"),
    (tr("Intersect"), "intersect"),
    (tr("New Body"), "new_body"),
    (tr("New Component"), "new_component"),
]
END_TITLES = (("start", tr("First Profile")), ("end", tr("Last Profile")))
MERGE_TIP = (
    tr("Profile curves joined smoothly (a slot's lines and arcs) loft into one smooth side face; "
    "off: one face per curve. Inspect's volume of a merged spline side can be a few % off "
    "(OpenCASCADE's measurement).")
)


END_PROPS = {
    "start_weight": "StartWeight",
    "start_angle": "StartAngle",
    "end_weight": "EndWeight",
    "end_angle": "EndAngle",
}


def shown_label(obj):
    """The name the browser and the timeline show for `obj` (timeline_ops.shown_label)."""
    from . import timeline_ops

    return timeline_ops.shown_label(obj)


def profile_text(index, profile):
    obj, sub = profile
    name = shown_label(obj)
    if loft.is_point_object(obj):
        what = tr("{name} (point)", name=name)
    elif sub.startswith("Vertex"):
        what = tr("point of {name}", name=name)
    elif extrude.is_sketch(obj):
        what = tr("{name} (area)", name=name) if sub else tr("{name} (whole sketch)", name=name)
    else:
        what = tr("face of {name}", name=name)
    return tfmt("{number}   {profile}", number=index + 1, profile=what)


def selected():
    """Profiles from the selection, in the order they were selected (Fusion keeps it)."""
    found = []
    for obj, short in profile_pick.picks():
        if extrude.is_sketch(obj) and short.startswith("InternalFace"):
            found.append((obj, short))
        elif extrude.is_sketch(obj) and not short:
            found += profile_pick.whole_sketch(obj)[:1]  # picked in the browser: its one area
        elif loft.is_point_object(obj):
            found.append((obj, ""))
        elif short.startswith("Vertex"):
            found.append((obj, short))
        elif short.startswith("Face") and not extrude.is_sketch(obj):
            try:
                face = obj.Shape.getElement(short)
            except Exception:
                continue
            if face.Surface.TypeId == "Part::GeomPlane":
                found.append((obj, short))
    return loft.normalize(found)


def _picked_points():
    """{(object name, short element name): the clicked 3D point} of the current selection."""
    points = {}
    try:
        for sel in Gui.Selection.getSelectionEx():
            for name, point in zip(sel.SubElementNames, sel.PickedPoints):
                obj, short = profile_pick.resolve(sel.Object, name)
                if obj is not None:
                    points[(obj.Name, short)] = point
    except Exception:
        pass
    return points


class LoftPanel(proposed_operation.Proposes, extrude_finish.SaysWhy, Panel):
    title = tr("Loft")
    icon = "loft"
    last = None

    def __init__(self, doc, feature=None):
        extra = []
        if feature is not None:
            try:
                extra = [o for o, _ in loft.read(feature)[0] if extrude.is_sketch(o)]
            except Exception:
                extra = []
        body = commands.find_body() if feature is None else loft.owner_body(feature)
        curve_pick.prepare_regions(body, extra)  # before the undo step opens
        super().__init__(doc, tr("Loft") if feature is None else tr("Edit Loft"))
        LoftPanel.last = self
        self.escape = preview.EscapeCancels(self)
        self.undo_guard = preview.UndoCancels(self)
        self.enter = preview.EnterFinishes(self)
        self.target = feature
        self.editing = feature is not None
        self.body = commands.find_body() if feature is None else loft.owner_body(feature)
        self.profiles = []
        self.rails = []
        self.centerline = []
        self.options = dict(loft.DEFAULTS)
        self.formulas = {}  # end value -> the formula typed for it
        self.starts = {}  # profile key -> its start point, once one was dragged
        self.dots = loft_dots_ui.Dots(self._start_moved)
        self.user_picked_operation = feature is not None
        self.error = ""
        self.dirty = False
        self._solid = proposed_operation.TestSolid()  # what the change is tested with
        self.active = "profiles"
        self.picker = None
        self.overlay = None
        self.observer = None
        self._quiet = False
        self._shown = []
        stored = None
        if feature is not None:
            try:
                self.profiles, self.rails, self.centerline, read = loft.read(feature)
                stored = read.pop("bodies", None)
                self.options.update(read)
                spots = read.get("start_points") or []
                if len(spots) == len(self.profiles):
                    self.starts = {
                        loft.key(p): s for p, s in zip(self.profiles, spots) if s is not None
                    }
                for key, prop in END_PROPS.items():
                    text = preview.formula_of(feature, prop)
                    if text:
                        self.formulas[key] = text
            except Exception as exc:
                warn("could not read %s: %s" % (feature.Label, exc))
            self._show_sketches()
        self.options["bodies"] = None  # the Objects To Cut row says it at each build
        self._build_form()
        if feature is not None:
            self.bodies_row.read(stored, feature)
        self._show_options()
        self._watch()
        if feature is not None:
            self._refresh_picks()
            self._test_bodies()  # the row starts from the bodies it was saved with
            self._show_bodies_row()
            self._collect()  # (the start points as they were saved)
            self._sync_dots()
        else:
            self._start()

    # -- sketches shown while editing -------------------------------------------------------------
    def _show_sketches(self):
        for obj, _ in self.profiles + self.rails + self.centerline:
            if not extrude.is_sketch(obj):
                continue
            try:
                if obj.ViewObject is not None and not obj.ViewObject.Visibility:
                    obj.ViewObject.Visibility = True
                    self._shown.append(obj)
            except Exception:
                pass

    def _hide_shown(self):
        for obj in self._shown:
            try:
                obj.ViewObject.Visibility = False
            except Exception:
                pass
        self._shown = []

    # -- form ---------------------------------------------------------------------------------------
    def _build_form(self):
        form = self.layout
        self.fields = {
            "profiles": SelectionField(self, "profiles", tr("Select profiles")),
            "rails": SelectionField(self, "rails", tr("Select rails")),
            "centerline": SelectionField(self, "centerline", tr("Select centerline")),
        }
        for name, field in self.fields.items():
            field.button.setObjectName("Fission180Loft_" + name)
            field.clear.setObjectName("Fission180Loft_clear_" + name)
        form.addRow(tr("Profiles"), self.fields["profiles"].widget)
        row = QtWidgets.QWidget()
        box = QtWidgets.QHBoxLayout(row)
        box.setContentsMargins(0, 0, 0, 0)
        self.list = QtWidgets.QListWidget()
        self.list.setObjectName("Fission180Loft_list")
        self.list.setMinimumHeight(90)
        self.list.setMaximumHeight(130)
        box.addWidget(self.list, 1)
        buttons = QtWidgets.QVBoxLayout()
        self.up = QtWidgets.QToolButton()
        self.up.setText("▲")
        self.up.setToolTip(tr("Move the profile earlier in the loft"))
        self.up.setObjectName("Fission180Loft_up")
        self.down = QtWidgets.QToolButton()
        self.down.setText("▼")
        self.down.setToolTip(tr("Move the profile later in the loft"))
        self.down.setObjectName("Fission180Loft_down")
        self.remove = QtWidgets.QToolButton()
        self.remove.setText("✕")
        self.remove.setToolTip(tr("Take the profile out of the loft"))
        self.remove.setObjectName("Fission180Loft_remove")
        for widget in (self.up, self.down, self.remove):
            buttons.addWidget(widget)
        buttons.addStretch(1)
        layout_items.add_layout(box, buttons)
        form.addRow(row)
        self.guide = curve_pick.combo(GUIDE_LABELS, self.options["guide"])
        self.guide.setObjectName("Fission180Loft_guide")
        form.addRow(tr("Guide Type"), self.guide)
        self.rails_label = QtWidgets.QLabel(tr("Rails"))
        form.addRow(self.rails_label, self.fields["rails"].widget)
        self.centerline_label = QtWidgets.QLabel(tr("Centerline"))
        form.addRow(self.centerline_label, self.fields["centerline"].widget)
        self.chain = curve_pick.checkbox(tr("Chain Selection"), self.options["chain"])
        self.chain.setObjectName("Fission180Loft_chain")
        form.addRow("", self.chain)
        self.hint = QtWidgets.QLabel(
            tr("Click the profiles in loft order: sketch areas (shaded blue), flat faces or a "
            "sketch point at an end.")
        )
        self.hint.setWordWrap(True)
        form.addRow(self.hint)
        self.closed = curve_pick.checkbox(tr("Closed"), self.options["closed"])
        self.closed.setObjectName("Fission180Loft_closed")
        form.addRow("", self.closed)
        self.merge = curve_pick.checkbox(tr("Tangent Edges Merge"), self.options.get("merge", False))
        self.merge.setObjectName("Fission180Loft_merge")
        self.merge.setToolTip(MERGE_TIP)
        form.addRow("", self.merge)
        self.reset_starts = QtWidgets.QPushButton(tr("Reset Start Points"))
        self.reset_starts.setObjectName("Fission180Loft_reset_starts")
        self.reset_starts.setToolTip(
            tr("Every profile starts where Fission 180 puts it again. (Drag the balls on the "
            "profiles to choose which places loft to each other.)")
        )
        self.reset_starts.clicked.connect(self._reset_starts)
        form.addRow("", self.reset_starts)
        self.ends = {}
        self.formula_inputs = {}
        for end, title in END_TITLES:
            row = {"kind": None}
            row["combo"] = QtWidgets.QComboBox()
            row["combo"].setObjectName("Fission180Loft_%s_condition" % end)
            row["label"] = QtWidgets.QLabel(title)
            row["weight"] = DistanceField(
                self.options[end + "_weight"], unit="", on_change=self._end_value_changed
            )
            row["weight"].widget.setObjectName("Fission180Loft_%s_weight" % end)
            row["weight_label"] = QtWidgets.QLabel(tr("Takeoff Weight"))
            row["angle"] = DistanceField(
                self.options[end + "_angle"], unit="deg", on_change=self._end_value_changed
            )
            row["angle"].widget.setObjectName("Fission180Loft_%s_angle" % end)
            row["angle_label"] = QtWidgets.QLabel(tr("Takeoff Angle"))
            form.addRow(row["label"], row["combo"])
            form.addRow(row["weight_label"], row["weight"].widget)
            form.addRow(row["angle_label"], row["angle"].widget)
            row["combo"].activated.connect(self._end_picked)
            self.ends[end] = row
            # Fusion's value fields take a parameter or a formula ("w * 2"): the loft then
            # follows the parameter (an expression on the loft's property)
            for name in ("weight", "angle"):
                key = "%s_%s" % (end, name)
                self.formula_inputs[key] = preview.FormulaInput(self, key, row[name])
        self.operation = curve_pick.combo(OPERATION_LABELS, self.options["operation"])
        self.operation.setObjectName("Fission180Loft_operation")
        form.addRow(tr("Operation"), self.operation)
        # Fusion's Objects To Cut: the bodies a Join / Cut / Intersect acts on
        self.fields["bodies"] = SelectionField(self, "bodies", tr("No bodies"))
        self.fields["bodies"].button.setObjectName("Fission180Loft_bodies")
        self.fields["bodies"].clear.setObjectName("Fission180Loft_clear_bodies")
        self.bodies_row = bodies_row_ui.BodiesRow(self, form, self.fields["bodies"], "loft")
        self.finish_layout()
        lines = self.message.fontMetrics().lineSpacing()
        self.message.setMinimumHeight(lines * 3 + 4)
        self.guide.currentIndexChanged.connect(self._guide_changed)
        self.closed.toggled.connect(self._value_changed)
        self.merge.toggled.connect(self._value_changed)
        self.operation.activated.connect(self._operation_picked)
        self.up.clicked.connect(lambda *_: self._move(-1))
        self.down.clicked.connect(lambda *_: self._move(1))
        self.remove.clicked.connect(self._remove_row)

    def _show_options(self):
        self._quiet = True
        try:
            curve_pick.set_combo(self.guide, self.options["guide"])
            curve_pick.set_combo(self.operation, self.options["operation"])
            self.closed.setChecked(self.options["closed"])
            self.merge.setChecked(bool(self.options.get("merge")))
            self.chain.setChecked(self.options["chain"])
            for end, row in self.ends.items():
                row["weight"].set_value(self.options[end + "_weight"])
                row["angle"].set_value(self.options[end + "_angle"])
        finally:
            self._quiet = False
        self._update_visibility()

    def _update_visibility(self):
        rails = self.guide.currentData() == "rails"
        for widget, show in (
            (self.rails_label, rails),
            (self.fields["rails"].widget, rails),
            (self.centerline_label, not rails),
            (self.fields["centerline"].widget, not rails),
        ):
            widget.setVisible(show)
        self.reset_starts.setVisible(bool(self.starts))
        self._update_ends()

    # -- end conditions (first / last profile) ------------------------------------------------
    def _end_kind(self, end):
        if len(self.profiles) < 2:
            return None
        obj, sub = self.profiles[0] if end == "start" else self.profiles[-1]
        if loft.is_point((obj, sub)):
            return "point"
        return "sketch" if extrude.is_sketch(obj) else "face"

    def _ends_possible(self, end):
        """Every end takes a condition, except the last profile of a closed loft (the loop
        goes on from it back to the first)."""
        return not (self.closed.isChecked() and end == "end")

    def _end_choices(self, end, kind):
        # Every choice of the profile stays offered (a closed loft refuses the ones it cannot
        # take, with the reason): ticking Closed and back keeps what was chosen.
        return list(loft_ends_core.LABELS.get(kind, []))

    def _update_ends(self):
        """Each end's choices follow its profile (sketch / face / point); the weight and the
        angle show for the conditions that use them."""
        for end, row in self.ends.items():
            kind = self._end_kind(end)
            combo = row["combo"]
            choices = self._end_choices(end, kind)
            keys = [key for _label, key in choices]
            if keys != [combo.itemData(i) for i in range(combo.count())]:
                row["kind"] = kind
                self._quiet = True
                try:
                    combo.clear()
                    for label, key in choices:
                        combo.addItem(label, key)
                finally:
                    self._quiet = False
            wanted = self.options.get(end + "_condition", "free")
            if kind is None or wanted not in keys:
                wanted = "free"
                self.options[end + "_condition"] = "free"
            self._quiet = True
            try:
                curve_pick.set_combo(combo, wanted)
            finally:
                self._quiet = False
            possible = self._ends_possible(end)
            shown = kind is not None and possible
            row["label"].setVisible(shown)
            combo.setVisible(shown)
            condition = combo.currentData() if possible else "free"
            row["weight_label"].setText(
                tr("Takeoff Weight") if condition == "direction" else tr("Tangency Weight")
            )
            for widget in (row["weight_label"], row["weight"].widget):
                widget.setVisible(shown and condition not in (None, "free"))
            for widget in (row["angle_label"], row["angle"].widget):
                widget.setVisible(shown and condition == "direction")

    @safe
    def _end_picked(self, _index):
        if self._quiet:
            return
        for end, row in self.ends.items():
            self.options[end + "_condition"] = row["combo"].currentData() or "free"
        self._changed()

    @safe
    def _end_value_changed(self, _value):
        if self._quiet:
            return
        self._changed()

    # preview.FormulaInput calls these for the weight and angle fields
    def formula_typed(self, key, text, value):
        self.formulas[key] = text
        log("loft: %s = %s" % (key.replace("_", " "), text))
        self._changed()

    def formula_cleared(self, key):
        if self.formulas.pop(key, None) is not None:
            self._changed()

    def formula_failed(self, key, message):
        log("loft: %s: %s" % (key.replace("_", " "), message))
        self.message.setText("⚠ " + message)

    def _apply_formulas(self):
        """The formulas typed for the end values, as expressions on the loft (Fission 180's own
        loft only: FreeCAD's has no end conditions)."""
        if self.target is None or not loft.is_own(self.target):
            return
        for key, prop in END_PROPS.items():
            text = self.formulas.get(key, "")
            if self.options.get(key.split("_")[0] + "_condition", "free") == "free":
                text = ""
            try:
                preview.set_formula(self.target, prop, text)
            except Exception as exc:
                warn("loft formula: %s" % exc)

    # -- start points ----------------------------------------------------------------------------
    def _start_moved(self, key, start):
        if self._closed:
            return
        if not self.starts:
            self.starts = self.dots.starts()  # the others stay where they are shown
        if self.starts.get(key) == start:
            return
        self.starts[key] = start
        self._changed()

    @safe
    def _reset_starts(self, *_):
        self.starts = {}
        self._changed()

    def _sync_dots(self):
        """The balls at the start points, while the Profiles box takes the clicks (rails run
        through the corners the balls stand on)."""
        places = []
        if not self._closed and self.active == "profiles" and len(self.profiles) >= 2:
            if self.dots.dragging():
                return
            try:
                places = [
                    (loft.key(profile), shape, point)
                    for profile, shape, point in loft.start_places(self.profiles, self.options)
                ]
            except Exception:
                places = []  # (the profiles do not loft: the dialog says why)
        self.dots.show(places if len(places) >= 2 else [])

    def _collect(self):
        self.options["guide"] = self.guide.currentData()
        self.options["closed"] = bool(self.closed.isChecked())
        if not self.options["closed"]:
            self.options["smooth_close"] = True  # (an old closed loft keeps its corner)
        spots = [self.starts.get(loft.key(p)) for p in self.profiles]
        self.options["start_points"] = spots if any(s is not None for s in spots) else None
        self.options["operation"] = self.operation.currentData()
        self.options["chain"] = bool(self.chain.isChecked())
        self.options["merge"] = bool(self.merge.isChecked())
        for end, row in self.ends.items():
            condition = row["combo"].currentData() if row["kind"] is not None else None
            self.options[end + "_condition"] = condition or "free"
            self.options[end + "_weight"] = float(row["weight"].value())
            self.options[end + "_angle"] = float(row["angle"].value())

    # -- selection boxes -------------------------------------------------------------------------
    def activate(self, name):
        self.active = name
        for key, field in self.fields.items():
            field.set_active(key == name)
        self._show_bodies_row()
        self._sync_dots()

    def _picks(self):
        return list(self.profiles), list(self.rails), self.centerline

    def _tool(self):
        return self._solid.of(
            self._made_of(),
            lambda: loft.tool_shape(self.profiles, self.rails, self.centerline, self.options),
        )

    def _test_bodies(self):
        """The Objects To Cut row: which bodies the loft's solid is in."""
        if self.options.get("operation") in ("join", "cut", "intersect"):
            self.bodies_row.update(self._tool, self.target)

    def _show_bodies_row(self):
        if getattr(self, "bodies_row", None) is None:
            return
        self.bodies_row.show(
            self.options.get("operation"), self.active == "bodies", len(self.profiles) >= 2
        )

    def clear_field(self, name):
        if name == "bodies":
            self.bodies_row.clear_all(self.options.get("operation"))
            self.activate("bodies")
            self._changed()
            return
        if name == "profiles":
            self.profiles = []
        elif name == "rails":
            self.rails = []
        else:
            self.centerline = []
        self._picks_changed()
        self.activate(name)

    def _guide_box(self):
        return "rails" if self.guide.currentData() == "rails" else "centerline"

    # -- start -----------------------------------------------------------------------------------------
    def _start(self):
        if commands.nothing_to_use():
            self.message.setText(tr("Create a sketch first (Create Sketch)."))
            return
        self.profiles = selected()
        try:
            Gui.Selection.clearSelection()
        except Exception:
            pass
        self.activate("profiles")
        self._refresh_picks()
        self._collect()
        if len(self.profiles) < 2:
            self._propose_anew()  # (else the preview asks, right below)
            self._propose()
        if len(self.profiles) >= 2:
            self._picks_changed()
            self._timer.stop()
            self._recompute()

    def _watch(self):
        panel = self

        class Observer:
            def addSelection(self, doc, obj, sub, pnt):
                QtCore.QTimer.singleShot(30, panel._selection_changed)

        self.observer = Observer()
        Gui.Selection.addObserver(self.observer)
        view = Gui.ActiveDocument.ActiveView
        extra = [obj for obj, _ in self.profiles if extrude.is_sketch(obj)]
        sketches = profile_pick.candidate_sketches(self.body, extra)
        try:
            self.overlay = curve_pick.CurveOverlay(view)
        except Exception as exc:
            warn("loft: curve highlight unavailable: %s" % exc)
        try:
            self.picker = curve_pick.RegionPicker(
                view,
                sketches,
                lambda sketch, sub: QtCore.QTimer.singleShot(
                    0, lambda: self._region_clicked(sketch, sub)
                ),
                occluder=self._occluder,
                skip=lambda position: self.active == "bodies"
                or self._origin_dot(position) is not None
                or self.dots.at(position)
                or curve_pick.line_meant(
                    self.doc, position, self.picker, self.profiles, self.active == "profiles"
                ),
            )
            # a shown sketch's profile wins over the body in front of it (Fusion)
            self.picker.set_through()
        except Exception as exc:
            warn("loft: profile shading unavailable: %s" % exc)
        try:
            self._press_callback = view.addEventCallback("SoMouseButtonEvent", self._pressed)
            self._press_view = view
        except Exception as exc:
            warn("loft: origin pick unavailable: %s" % exc)

    def _origin_dot(self, position):
        """The origin point when the press at the Coin `position` is on the origin's dot
        and the Profiles box is the one filling (profile_pick.origin_dot_point)."""
        if self.active != "profiles" or position is None:
            return None
        try:
            view = Gui.ActiveDocument.ActiveView
            if profile_pick.handle_at(view, tuple(position)):
                return None
            return profile_pick.origin_dot_point(view, tuple(position), self.body)
        except Exception:
            return None

    def _pressed(self, info):
        """A press on the origin's dot is a pick of the origin point (the dot shows while
        the Origin folder is hidden, and a plane's square over it would take the click)."""
        try:
            if self._closed or info.get("Button") != "BUTTON1" or info.get("State") != "DOWN":
                return
            point = self._origin_dot(info.get("Position"))
            if point is None:
                return
            self._origin_press = time.time()
            QtCore.QTimer.singleShot(0, lambda: self._origin_clicked(point))
        except Exception as exc:
            warn("loft pick: %s" % exc)

    def _origin_clicked(self, point):
        if self._closed:
            return
        try:
            Gui.Selection.clearSelection()
            self._toggle_profile((point, ""))
        except Exception as exc:
            warn("loft pick: %s" % exc)

    def _occluder(self):
        """The part before this step; None while its body is hidden."""
        return profile_pick.shown_part(self._base_feature(), curves.to_global)

    def _unwatch(self):
        if self.observer is not None:
            Gui.Selection.removeObserver(self.observer)
            self.observer = None
        if getattr(self, "_press_callback", None) is not None:
            try:
                self._press_view.removeEventCallback("SoMouseButtonEvent", self._press_callback)
            except Exception:
                pass
            self._press_callback = None
        if self.picker is not None:
            self.picker.remove()
            self.picker = None
        if self.overlay is not None:
            self.overlay.remove()
            self.overlay = None

    # -- picks -------------------------------------------------------------------------------------------
    def _region_clicked(self, sketch, sub):
        if self._closed:
            return
        try:
            self._toggle_profile((sketch, sub))
        except Exception as exc:
            warn("loft pick: %s" % exc)

    def _selection_changed(self):
        if self._closed:
            return
        try:
            picks = [(o, s) for o, s in profile_pick.picks() if o.Document is self.doc]
            if not picks:
                return
            self._points = _picked_points()
            self._clicked_at = pointer.global_pos()  # (where the click was, for _behind)
            region = self.picker is not None and self.picker.took_the_click()
            Gui.Selection.clearSelection()
            if region:
                return
            if self.dots.busy():
                return  # a start point was taken hold of
            if time.time() - getattr(self, "_origin_press", 0.0) < 0.6:
                return  # the click was on the origin's dot: taken as the origin point
            if self.active == "bodies":
                said = self.bodies_row.picked(picks[-1][0], self.options.get("operation"))
                self.message.setText(said)
                if not said:
                    self._changed()
                return
            for obj, short in picks:
                self._picked(obj, short)
        except Exception as exc:
            warn("loft pick: %s" % exc)

    def _picked(self, obj, short):
        base = self._base_feature()
        if loft.is_point_object(obj):
            # the origin point or a construction point: a point to loft to (Fusion)
            if self.active in ("rails", "centerline"):
                self.message.setText(tr("⚠ A rail or centerline is a curve. Click a line or an edge."))
                return
            self._toggle_profile((obj, ""))
            return
        if profile_pick.is_glyph(obj):
            # An origin or construction plane / axis is no profile: the click was meant
            # for what is behind its square (a sketch point at the origin, a face).
            found = self._behind(obj)
            if found is None:
                self.message.setText(
                    tr("⚠ {name} is no profile. Click a sketch area, a flat face or a point; hide "
                    "the plane if it is in the way.", name=shown_label(obj))
                )
                return
            obj, short = found
        if short.startswith("Edge"):
            ref = (obj, short)
            if not extrude.is_sketch(obj) and self._own_body(obj):
                # an edge of the loft's own body: as it is before the loft
                ref = curve_pick.base_element(base, obj, short)
                if ref is None:
                    self.message.setText(tr("⚠ That edge is made by this loft. Pick another one."))
                    return
            box = self.active if self.active in ("rails", "centerline") else self._guide_box()
            self._toggle_curve(box, ref)
            return
        if short.startswith("Vertex"):
            self._toggle_profile((obj, short))
            return
        if extrude.is_sketch(obj):
            if short.startswith("InternalFace"):
                self._toggle_profile((obj, short))
            return
        if short.startswith("Face"):
            if self.active in ("rails", "centerline"):
                # a rail is an edge: a click on a face a hair from one of its edges takes the
                # edge (an edge lying on another body's face, as a prism's edge touching the
                # slot's round end, is drawn at the same depth and the face took the click)
                point = getattr(self, "_points", {}).get((obj.Name, short))
                ref = (obj, short)
                if self._own_body(obj):  # as the body is before the loft
                    ref = curve_pick.base_element(base, obj, short)
                edge = self._edge_beside(ref[0], ref[1], point) if ref else None
                if edge is not None:
                    self._toggle_curve(self.active, (ref[0], edge))
                    return
            ref = curve_pick.base_element(base, obj, short)
            if ref is None:
                self.message.setText(tr("⚠ That face belongs to this loft itself."))
                return
            face = ref[0].Shape.getElement(ref[1])
            if face.Surface.TypeId != "Part::GeomPlane":
                self.message.setText(tr("⚠ Only flat faces can be lofted. Pick a flat face."))
                return
            self._toggle_profile(ref)

    def _behind(self, glyph):
        """(object, element) of what lies behind the origin / construction plane or axis
        that took the last click, when this dialog can use it (a point, a face, an edge, a
        sketch area); None when nothing usable is there."""
        try:
            widget = taskui.view_widget()
            at = getattr(self, "_clicked_at", None)
            if widget is None or at is None:
                return None
            pos = widget.mapFromGlobal(at)
            view = Gui.ActiveDocument.ActiveView

            def usable(obj, short):
                if profile_pick.is_glyph(obj):
                    return False
                if loft.is_point_object(obj):
                    return True
                return short.startswith(("Vertex", "Face", "Edge", "InternalFace"))

            found = profile_pick.behind_glyphs(view, profile_pick.coin_pixel(widget, pos), usable)
            if found is None:
                # a point is small: look a few pixels around the click too
                near = [
                    hit
                    for hit in profile_pick.under(view, profile_pick.coin_pixel(widget, pos), 6)
                    if loft.is_point_object(hit[0]) or hit[1].startswith("Vertex")
                ]
                found = near[0] if near else None
            if found is None:
                return None
            obj, short = found[0], found[1]
            return (obj, "") if loft.is_point_object(obj) else (obj, short)
        except Exception as exc:
            warn("loft pick: %s" % exc)
            return None

    def _edge_beside(self, obj, short, point):
        """The name of the edge of face `short` of `obj` within 6 pixels of the clicked
        `point`, or None."""
        import Part

        from . import edge_faces

        if point is None:
            return None
        view = Gui.ActiveDocument.ActiveView
        try:
            x, y = view.getPointOnViewport(point)
            reach = (view.getPointOnFocalPlane(x, y) - view.getPointOnFocalPlane(x + 6, y)).Length
        except Exception:
            reach = 0.5
        face = obj.Shape.getElement(short)
        best, near = None, reach
        for edge in face.Edges:
            d = extrude._to_global(edge, obj).distToShape(Part.Vertex(point))[0]
            if d <= near:
                number = edge_faces.edge_number(obj.Shape, edge)
                if number is not None:
                    best, near = "Edge%d" % number, d
        return best

    def _own_body(self, obj):
        """True for an object of the body the loft is built in (or its preview body)."""
        body = loft.owner_body(obj)
        if body is None:
            return False
        if body is self._source_body():
            return True
        target = self.target
        return target is not None and loft.owner_body(target) is body

    def _toggle_profile(self, ref):
        keys = [loft.key(p) for p in self.profiles]
        if loft.key(ref) in keys:
            self.profiles = [p for p in self.profiles if loft.key(p) != loft.key(ref)]
        else:
            self.profiles = self.profiles + [ref]
        self.activate("profiles")
        self._picks_changed()

    def _toggle_curve(self, box, ref):
        refs = list(self.rails if box == "rails" else self.centerline)
        names = curves.chain(ref[0], ref[1]) if self.chain.isChecked() else [ref[1]]
        keys = {(o.Name, s) for o, s in refs}
        if (ref[0].Name, ref[1]) in keys:
            drop = {(ref[0].Name, n) for n in names}
            refs = [r for r in refs if (r[0].Name, r[1]) not in drop]
        elif box == "centerline":
            refs = [(ref[0], n) for n in names]  # one centerline: a new click replaces it
        else:
            refs += [(ref[0], n) for n in names if (ref[0].Name, n) not in keys]
        if box == "rails":
            self.rails = refs
        else:
            self.centerline = refs
        self.activate(box)
        self._picks_changed()

    # -- the profile list ------------------------------------------------------------------------------
    @safe
    def _move(self, step):
        row = self.list.currentRow()
        if row < 0 or not 0 <= row + step < len(self.profiles):
            return
        items = list(self.profiles)
        items[row], items[row + step] = items[row + step], items[row]
        self.profiles = items
        self._picks_changed()
        self.list.setCurrentRow(row + step)

    @safe
    def _remove_row(self, *_):
        row = self.list.currentRow()
        if row < 0 or row >= len(self.profiles):
            return
        self.profiles = self.profiles[:row] + self.profiles[row + 1 :]
        self._picks_changed()
        if self.profiles:
            self.list.setCurrentRow(min(row, len(self.profiles) - 1))

    def _refresh_picks(self):
        current = self.list.currentRow()
        self.list.blockSignals(True)
        try:
            self.list.clear()
            for i, profile in enumerate(self.profiles):
                self.list.addItem(profile_text(i, profile))
            if 0 <= current < self.list.count():
                self.list.setCurrentRow(current)
        finally:
            self.list.blockSignals(False)
        count = len(self.profiles)
        self.fields["profiles"].set_text(tr("{count} selected", count="%d" % (count),) if count else "")
        self.fields["rails"].set_text(curves.label(self.rails))
        self.fields["centerline"].set_text(curves.label(self.centerline))
        if self.picker is not None:
            self.picker.set_selected(
                [
                    extrude.key(p)
                    for p in self.profiles
                    if extrude.is_sketch(p[0]) and "Face" in p[1]
                ]
            )
            faces = []
            for obj, sub in self.profiles:
                if not extrude.is_sketch(obj) and sub.startswith("Face"):
                    face = profile_pick.global_face(obj, sub)
                    if face is not None:
                        faces.append(face)
            self.picker.show_faces(faces)
        if self.overlay is not None:
            rails = self.rails if self.guide.currentData() == "rails" else []
            line = self.centerline if self.guide.currentData() == "centerline" else []
            for name, refs, color in (
                ("rails", rails, curve_pick.RAIL_COLOR),
                ("centerline", line, curve_pick.PATH_COLOR),
            ):
                try:
                    edges = curves.refs_edges(refs)
                except curves.CurveError:
                    edges = []
                self.overlay.show(name, edges, color)
        for key, field in self.fields.items():
            field.set_active(key == self.active)

    def _base_feature(self):
        body = self._source_body()
        if self.target is not None and loft.owner_body(self.target) is body:
            return self.target.BaseFeature
        if body is None:
            return None
        tip = body.Tip
        if tip is not None and tip is self.target:
            return tip.BaseFeature
        return tip

    def _source_body(self):
        for obj, _ in self.profiles:
            body = loft.owner_body(obj)
            if body is not None:
                return body
        return self.body

    def _waiting_for(self):
        if len(self.profiles) < 2:
            return tr("Pick at least two profiles, in the order the loft goes through them.")
        return ""

    def _picks_changed(self):
        self._refresh_picks()
        self._update_visibility()
        waiting = self._waiting_for()
        if waiting:
            self._sync_dots()
            if self.target is not None and not self.editing:
                loft.remove(self.target)
                self.target = None
                self.schedule()
            self.error = waiting if self.editing else ""
            self.message.setText(("⚠ " + waiting) if self.editing else "")
            return
        self._changed()

    # -- changes ------------------------------------------------------------------------------------
    @safe
    def _guide_changed(self, *_):
        if self._quiet:
            return
        if self.active in ("rails", "centerline"):
            self.activate(self._guide_box())
        self._picks_changed()

    @safe
    def _value_changed(self, *_):
        if self._quiet:
            return
        self._changed()

    @safe
    def _operation_picked(self, _index):
        self.user_picked_operation = True
        self._changed()

    def _proposal(self):
        """Fusion: lofting into material becomes a cut, out of it a join, a new body when
        there is no solid yet. Every shown body counts, of any component
        (extrude_bodies.auto_into): a loft pushed into another body cuts it, which the
        Bodies to Cut row then lists (only the profile's own body counted before
        2026-12-17). A hidden body never counts (wave 7, fix-9).
        Asked in steps (proposed_operation.py); None: nothing to propose."""
        if self.user_picked_operation:
            return None
        if not extrude_bodies.any_solid(self.doc, self.target):
            return "new_body"  # Fusion shows it from the start when there is no solid yet
        if len(self.profiles) < 2:
            return None
        try:
            tool = self._tool()
        except Exception:
            return None
        return (yield from extrude_bodies.auto_into_in_steps(self.doc, tool, self.target))[0]

    def _proposed(self, wanted):
        if wanted is not None and wanted != self.options["operation"]:
            self.options["operation"] = wanted
            self._quiet = True
            curve_pick.set_combo(self.operation, wanted)
            self._quiet = False

    def _changed(self):
        self._update_visibility()
        self._collect()
        # (the operation proposed asks every body in the way: decided when the preview is rebuilt, so the digits of
        # a typed value and the moves of a drag do not each wait for it)
        self._propose_anew()
        self.dirty = True
        self.schedule()

    def _recompute(self):
        if self._closed:
            return
        try:
            if self.dirty:
                if self._proposal_waits():
                    return  # (it comes back in the next turn)
                self.dirty = False
                self._apply()
            if self._others_wait():
                return
            preview.recompute(self.doc)
            self._sync_dots()
            self.show_status()
        except Exception as exc:
            self.message.setText("⚠ " + str(exc))

    def _apply(self):
        """The change worked in: the operation proposed for it, then the step."""
        with self._solid:
            self._propose()
            self._apply_now()

    def _apply_now(self):
        if self._waiting_for():
            return
        try:
            operation = self.options["operation"]
            self._test_bodies()
            options = dict(self.options, bodies=self.bodies_row.for_build(operation))
            if self.target is not None:
                # first: a formula replaced by a typed number lets go of its property (the
                # build then sets the number), a new one drives it
                self._apply_formulas()
            self.target = loft.build(
                self.profiles,
                self.rails,
                self.centerline,
                options,
                feature=self.target,
                hide=False,
            )
            self._apply_formulas()
            self.error = self._misses()
        except (loft.LoftError, curves.CurveError, ValueError) as exc:
            self.error = str(exc)
        except Exception as exc:
            self.error = tr("This loft cannot be built: {error}", error=exc)
        self.bodies_row.built(self.target)
        self.bodies_row.show_cut(self.options["operation"], bool(self.error))
        self._show_bodies_row()
        if self.error and self.target is not None:
            try:
                actual = loft.read(self.target)[3]["operation"]
            except Exception:
                actual = self.options["operation"]
            if actual != self.options["operation"]:
                self.options["operation"] = actual
                self._quiet = True
                curve_pick.set_combo(self.operation, actual)
                self._quiet = False

    def _misses(self):
        """Fusion refuses a Cut or Intersect that does not reach into the part (FreeCAD's own
        loft would just leave the part as it was); the reason, or ''."""
        if self.options["operation"] not in ("cut", "intersect"):
            return ""
        if self.bodies_row.touched(self.options["operation"]):
            return ""  # it goes through bodies (Objects To Cut lists them)
        if self.bodies_row.problem:
            return self.bodies_row.problem
        base = self._base_feature()
        if base is None or base.Shape.isNull() or not base.Shape.Solids:
            if self.options["operation"] == "cut":
                return tr("There is no part to cut yet.")
            return tr("There is no part to intersect yet.")
        try:
            tool = self._tool()
            inside = curves.to_global(base.Shape, base).common(tool).Volume
        except Exception:
            return ""
        if inside < 1e-6:
            if self.options["operation"] == "cut":
                return tr("The loft does not reach into the part, so Cut would change nothing. Move the "
                          "profiles or use Join.")
            return tr("The loft does not reach into the part, so Intersect would change nothing. Move the "
                      "profiles or use Join.")
        return ""

    def picks_sketch_areas(self):
        """Sketch areas (profiles) can be clicked while the Profiles box takes the clicks; otherwise
        a click goes through them to what is behind (sketch_area_pick)."""
        return not self._closed and self.active == "profiles"

    def feature(self):
        return self.target

    def show_status(self):
        if self.error:
            self.message.setText("⚠ " + self.error)
            return
        text = _plain(preview.failure(self.target))
        self.message.setText("⚠ " + text if text else "")

    # -- OK / Cancel ------------------------------------------------------------------------------------
    @extrude_finish.speaking
    def accept(self):
        if self._closed:
            return True
        try:
            return self._accept()
        except Exception as exc:
            warn("Loft OK: %s" % exc)
            self.message.setText("⚠ " + str(exc))
            return False

    def _accept(self):
        waiting = self._waiting_for()
        if waiting:
            self.message.setText("⚠ " + waiting)
            return False
        self._timer.stop()
        self._collect()
        if self.dirty or self.target is None:
            self.dirty = False
            self._apply()
        if self.error:
            self.message.setText("⚠ " + self.error)
            return False
        if self.target is None:
            self.message.setText(tr("⚠ This loft cannot be built."))
            return False
        if not self._others_now(tr("Computing the loft")):
            self.message.setText("⚠ " + proposed_operation.STOPPED)
            return False
        preview.recompute(self.doc)
        text = _plain(preview.failure(self.target))
        if text:
            self.message.setText("⚠ " + text)
            return False
        feature = self.target
        loft.hide_sketches(self.profiles, self.rails, self.centerline)
        self._shown = []
        self.cleanup()
        preview.end_transaction(self.doc)
        self._close()
        body = loft.owner_body(feature)
        if body is not None:
            extrude.show_tip(body)
            if body is not self.body:
                # its (new) body and component; never another component's body a Cut changed
                extrude_finish.activate_result(body, self.options.get("operation"))
        log("%s done" % self.title)
        return True

    def reject(self):
        if self._closed:
            return True
        try:
            self._timer.stop()
            body = self._source_body()
            self.cleanup()
            preview.end_transaction(self.doc, abort=True)
            preview.recompute_changed(self.doc)
            if body is not None and curves.owner_body(body) is not None:
                extrude.show_tip(body)
        except Exception as exc:
            warn("Loft Cancel: %s" % exc)
        try:
            self._close()
        except Exception as exc:
            warn("Loft Cancel: %s" % exc)
        return True

    def cleanup(self):
        self._closed = True
        self.dots.remove()
        self._unwatch()
        self.bodies_row.cleanup()
        for guard in (self.escape, self.undo_guard, self.enter):
            try:
                guard.remove()
            except Exception:
                pass
        self._hide_shown()
        super().cleanup()


PLAIN = (
    (
        "multiple solids",  # no-tr
        tr("This would make separate solids. Loft profiles that touch the part, or use New Body."),
    ),
    (
        "At least one section",  # no-tr
        tr("Pick at least two profiles."),
    ),
    (
        "same amount of wires",  # no-tr
        tr("Every profile needs the same number of holes."),
    ),
    (
        "not a solid",  # no-tr
        tr("Nothing is left: the loft does not touch the body here."),
    ),
)


def _plain(text):
    for needle, said in PLAIN:
        if needle.lower() in (text or "").lower():
            return said
    return known_text(text)


class ViewProviderLoft:
    """View provider of Fission 180's own loft feature."""

    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        return ui_icon_path("loft")

    def setEdit(self, vobj, mode=0):
        if mode != 0:
            return None
        edit(vobj.Object)
        return True

    def unsetEdit(self, vobj, mode=0):
        return None

    def doubleClicked(self, vobj):
        edit(vobj.Object)
        return True

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


class LoftCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Loft"),
            "ToolTip": tr("Blend through profiles in order (with rails or a centerline); join, "
            "cut, intersect or new body"),
            "Pixmap": ui_icon_path("loft"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            if not commands.finish_open_dialog():
                return
            Gui.Control.showDialog(LoftPanel(App.ActiveDocument))
            log("loft started")
        except Exception as exc:
            warn("Loft failed to start: %s" % exc)


def edit(feature):
    """Open the Loft dialog on an existing loft (timeline double-click)."""
    try:
        if Gui.Control.activeDialog():
            if not commands.finish_open_dialog():
                return
        Gui.Control.showDialog(LoftPanel(feature.Document, feature=feature))
    except Exception as exc:
        warn("could not edit %s: %s" % (feature.Label, exc))


COMMANDS = {"Fission180_Loft": LoftCommand}
EDITORS = {
    "PartDesign::AdditiveLoft": edit,
    "PartDesign::SubtractiveLoft": edit,
    "Fission180::Loft": edit,
}
