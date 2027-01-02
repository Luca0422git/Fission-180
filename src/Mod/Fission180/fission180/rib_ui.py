# SPDX-License-Identifier: LGPL-2.1-or-later
"""Rib and Web commands with Fusion's dialogs (one dialog class for both).

Rib: click an open sketch curve (Chain Selection takes the curves joined smoothly to it).
The rib is the Thickness thick across the sketch plane (Symmetric, or One Side with Flip
Side) and fills, in the sketch plane, from the curve to the part (Depth Options To Next) or
the Depth. Web: click open sketch curves (a network); each is the Thickness thick in the
sketch plane and grows down to the next faces or the Depth; Extend Curves carries free ends
on to the part. Flip Direction turns the growing side round. The blue arrows set the
thickness and (with Depth) the depth by dragging. Draft Angle tilts the sides along the
Pull Direction (a plane or flat face clicked in its box; empty: from the part to the curve),
Thickness At says where the Thickness is measured, Fillet Radius rounds where the rib
meets the part. Problems are shown in the dialog.
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, curve_pick, curves, extrude, log, preview, profile_pick, rib
from . import design_units
from . import ui_icon_path, warn
from . import plastic  # plastic rule defaults (plastic-1)
from .compat import QtCore, QtWidgets
from .hole_common import SelectionField
from .taskui import ArrowDragger, DistanceField, Panel, ValueBoxes
from .i18n import known_text, tfmt, tjoin, tr

safe = curve_pick.safe("rib")

SIDE_LABELS = [(tr("Symmetric"), "symmetric"), (tr("One Side"), "one_side")]
DEPTH_LABELS = [(tr("To Next"), "to_next"), (tr("Depth"), "depth")]
AT_LABELS = [(tr("Bottom"), "bottom"), (tr("Top"), "top")]
MIN_DRAG = 0.1  # mm: the thinnest (shallowest) an arrow gives


def _face_before(feature, short):
    """The same flat face on the part before the rib (the step's own faces show the part
    with the rib, and a step cannot depend on itself): (base feature, face name) or
    (None, "")."""
    base = feature.BaseFeature
    try:
        face = feature.Shape.getElement(short)
        if base is None or face.Surface.__class__.__name__ != "Plane":
            return None, ""
        normal = face.normalAt(*face.Surface.parameter(face.CenterOfMass))
        point = face.CenterOfMass
        for i, other in enumerate(base.Shape.Faces):
            if other.Surface.__class__.__name__ != "Plane":
                continue
            n = other.normalAt(*other.Surface.parameter(other.CenterOfMass))
            if n.getAngle(normal) < 1e-6 and abs((point - other.CenterOfMass).dot(n)) < 1e-6:
                return base, "Face%d" % (i + 1)
    except Exception:
        pass
    return None, ""


def _pull_text(ref):
    if not ref or ref[0] is None:
        return ""
    obj, sub = ref
    return "%s (%s)" % (sub, obj.Label) if sub else obj.Label


def selected():
    """Sketch curves selected before the command starts."""
    found = []
    for obj, short in profile_pick.picks():
        if not extrude.is_sketch(obj):
            continue
        if short.startswith("Edge"):
            found.append((obj, short))
        elif not short:
            try:
                if not extrude.regions(obj) and obj.Shape.Edges:
                    found += [(obj, "Edge%d" % (i + 1)) for i in range(len(obj.Shape.Edges))]
            except Exception:
                pass
    return curves.normalize(found)


# Value box -> the property of the rib / web its formula drives
FORMULA_PROPS = {
    "thickness": "Thickness",
    "depth": "Depth",
    "draft": "DraftAngle",
    "fillet": "FilletRadius",
}


class RibPanel(Panel):
    last = None

    def __init__(self, doc, kind="rib", feature=None):
        self.kind = kind
        self.title = tr("Web") if kind == "web" else tr("Rib")
        self.icon = "web" if kind == "web" else "rib"
        editing = tr("Edit Web") if kind == "web" else tr("Edit Rib")
        super().__init__(doc, self.title if feature is None else editing)
        RibPanel.last = self
        self.escape = preview.EscapeCancels(self)
        self.undo_guard = preview.UndoCancels(self)
        self.enter = preview.EnterFinishes(self)
        self.target = feature
        self.editing = feature is not None
        self.body = commands.find_body() if feature is None else rib.owner_body(feature)
        self.refs = []
        self.formulas = {}  # a parameter or formula typed in a value box: {box: text}
        self.options = design_units.start_values(rib.DEFAULTS, ("thickness", "depth"), doc)
        self.options["kind"] = kind
        if feature is None:
            # plastic-1: a component with a plastic rule: 0.6 x its wall
            plastic.apply_defaults(self.options, self.body, "rib")
        self.error = ""
        self.dirty = False
        self.arrows = {}
        # The value box next to each arrow; a number typed over the view goes to the arrow
        # used last, else to the thickness.
        self.value_boxes = ValueBoxes(self, default="thickness")
        self.overlay = None
        self.observer = None
        self._quiet = False
        self._shown = []
        self.active = "curves"
        if feature is not None:
            try:
                self.refs, read = rib.read(feature)
                self.options.update(read)
                self.formulas = {
                    key: preview.formula_of(feature, prop) for key, prop in FORMULA_PROPS.items()
                }
            except Exception as exc:
                warn("could not read %s: %s" % (feature.Label, exc))
            self._show_sketches()
        self._build_form()
        self._show_options()
        self._watch()
        if feature is not None:
            self._refresh_picks()
            self._make_arrows()
        else:
            self._start()

    def _show_sketches(self):
        for obj, _ in self.refs:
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

    # -- form ----------------------------------------------------------------------------------------
    def _build_form(self):
        form = self.layout
        word = tr("Curves") if self.kind == "web" else tr("Curve")
        self.field = SelectionField(
            self, "curves", tr("Select curves") if self.kind == "web" else tr("Select curve")
        )
        self.field.button.setObjectName("Fission180Rib_curves")
        self.field.clear.setObjectName("Fission180Rib_clear_curves")
        self.field.set_active(True)
        form.addRow(word, self.field.widget)
        self.chain = curve_pick.checkbox(tr("Chain Selection"), self.options["chain"])
        self.chain.setObjectName("Fission180Rib_chain")
        form.addRow("", self.chain)
        self.hint = QtWidgets.QLabel(
            tr("Click open sketch lines or arcs for the web.")
            if self.kind == "web"
            else tr("Click an open sketch line or arc for the rib.")
        )
        self.hint.setWordWrap(True)
        form.addRow(self.hint)
        self.side = curve_pick.combo(SIDE_LABELS, self.options["thickness_side"])
        self.side.setObjectName("Fission180Rib_side")
        form.addRow(tr("Thickness Options"), self.side)
        self.flip_side = curve_pick.checkbox(tr("Flip Side"), self.options["flip_side"])
        self.flip_side.setObjectName("Fission180Rib_flip_side")
        form.addRow("", self.flip_side)
        self.thickness = DistanceField(self.options["thickness"], on_change=self._value_typed)
        self.thickness.widget.setObjectName("Fission180Rib_thickness")
        form.addRow(tr("Thickness"), self.thickness.widget)
        self.depth_type = curve_pick.combo(DEPTH_LABELS, self.options["depth_type"])
        self.depth_type.setObjectName("Fission180Rib_depth_type")
        form.addRow(tr("Depth Options"), self.depth_type)
        self.depth = DistanceField(self.options["depth"], on_change=self._value_typed)
        self.depth.widget.setObjectName("Fission180Rib_depth")
        self.depth_label = QtWidgets.QLabel(tr("Depth"))
        form.addRow(self.depth_label, self.depth.widget)
        self.flip = curve_pick.checkbox(tr("Flip Direction"), self.options["flip"])
        self.flip.setObjectName("Fission180Rib_flip")
        form.addRow("", self.flip)
        self.extend = curve_pick.checkbox(tr("Extend Curves"), self.options["extend"])
        self.extend.setObjectName("Fission180Rib_extend")
        self.extend.setToolTip(tr("Carry the free ends of the curves on until they meet the part"))
        form.addRow("", self.extend)
        # plastic: draft and base fillet (Fusion's Rib / Web with the plastic tools)
        self.draft = DistanceField(self.options["draft_angle"], unit="deg", on_change=self._value_typed)
        self.draft.widget.setObjectName("Fission180Rib_draft")
        form.addRow(tr("Draft Angle"), self.draft.widget)
        self.pull = SelectionField(self, "pull", tr("From the part to the curve"))
        self.pull.button.setObjectName("Fission180Rib_pull")
        self.pull.clear.setObjectName("Fission180Rib_clear_pull")
        self.pull.button.setToolTip(
            tr("The way the mould comes off: click this box, then a plane or a flat face")
        )
        self.pull_label = QtWidgets.QLabel(tr("Pull Direction"))
        form.addRow(self.pull_label, self.pull.widget)
        self.flip_pull = curve_pick.checkbox(tr("Flip Pull"), self.options["flip_pull"])
        self.flip_pull.setObjectName("Fission180Rib_flip_pull")
        form.addRow("", self.flip_pull)
        self.thickness_at = curve_pick.combo(AT_LABELS, self.options["thickness_at"])
        self.thickness_at.setObjectName("Fission180Rib_thickness_at")
        self.thickness_at.setToolTip(
            tr("Where the Thickness is measured: at the bottom (where it meets the part) or the top")
        )
        self.at_label = QtWidgets.QLabel(tr("Thickness At"))
        form.addRow(self.at_label, self.thickness_at)
        self.fillet = DistanceField(self.options["fillet"], on_change=self._value_typed)
        self.fillet.widget.setObjectName("Fission180Rib_fillet")
        form.addRow(tr("Fillet Radius"), self.fillet.widget)
        self.formula_label = QtWidgets.QLabel("")  # values that follow a parameter
        self.formula_label.setWordWrap(True)
        self.formula_label.setStyleSheet("color: #b8c7d9;")
        form.addRow(self.formula_label)
        self.finish_layout()
        # Fusion takes a parameter or a formula in every value field; the rib then follows it.
        self.formula_inputs = {
            key: preview.FormulaInput(self, key, getattr(self, key)) for key in FORMULA_PROPS
        }
        lines = self.message.fontMetrics().lineSpacing()
        self.message.setMinimumHeight(lines * 3 + 4)
        self.side.currentIndexChanged.connect(self._value_typed)
        self.depth_type.currentIndexChanged.connect(self._value_typed)
        self.thickness_at.currentIndexChanged.connect(self._value_typed)
        for box in (self.flip_side, self.flip, self.extend, self.flip_pull):
            box.toggled.connect(self._value_typed)

    def _show_options(self):
        self._quiet = True
        try:
            curve_pick.set_combo(self.side, self.options["thickness_side"])
            curve_pick.set_combo(self.depth_type, self.options["depth_type"])
            self.thickness.set_value(self.options["thickness"])
            self.depth.set_value(self.options["depth"])
            self.flip_side.setChecked(self.options["flip_side"])
            self.flip.setChecked(self.options["flip"])
            self.extend.setChecked(self.options["extend"])
            self.chain.setChecked(self.options["chain"])
            self.draft.set_value(self.options["draft_angle"])
            self.flip_pull.setChecked(self.options["flip_pull"])
            curve_pick.set_combo(self.thickness_at, self.options["thickness_at"])
            self.fillet.set_value(self.options["fillet"])
            self.pull.set_text(_pull_text(self.options.get("pull")))
        finally:
            self._quiet = False
        self._update_visibility()
        self._show_formulas()

    # -- formulas (preview.FormulaInput calls these) ---------------------------------------------
    def formula_typed(self, key, text, value):
        self.formulas[key] = text
        self._show_formulas()
        self._changed(new_geometry=True)

    def formula_cleared(self, key):
        self._drop_formula(key)

    def formula_failed(self, key, text):
        self.message.setText("⚠ " + text)

    def _drop_formula(self, key):
        """A plain number typed or an arrow dragged: the value follows no formula any more."""
        if self.formulas.pop(key, ""):
            self._show_formulas()
            self._changed(new_geometry=True)

    def _show_formulas(self):
        names = {
            "thickness": tr("Thickness"),
            "depth": tr("Depth"),
            "draft": tr("Draft Angle"),
            "fillet": tr("Fillet Radius"),
        }
        self.formula_label.setText(
            tjoin(
                "\n",
                [
                    tfmt("{name} = {formula}", name=names[k], formula=self.formulas[k])
                    for k in names
                    if self.formulas.get(k)
                ],
            )
        )

    def _apply_formulas(self):
        for key, prop in FORMULA_PROPS.items():
            preview.set_formula(self.target, prop, self.formulas.get(key, ""))

    def _update_visibility(self):
        depth = self.depth_type.currentData() == "depth"
        drafted = float(self.draft.value()) > 0
        for widget, show in (
            (self.flip_side, self.side.currentData() == "one_side"),
            (self.depth_label, depth),
            (self.depth.widget, depth),
            (self.extend, self.kind == "web"),
            (self.pull_label, drafted),
            (self.pull.widget, drafted),
            (self.flip_pull, drafted),
            (self.at_label, drafted),
            (self.thickness_at, drafted),
        ):
            widget.setVisible(show)

    def _collect(self):
        self.options["thickness_side"] = self.side.currentData()
        self.options["flip_side"] = bool(self.flip_side.isChecked())
        self.options["thickness"] = float(self.thickness.value())
        self.options["depth_type"] = self.depth_type.currentData()
        self.options["depth"] = float(self.depth.value())
        self.options["flip"] = bool(self.flip.isChecked())
        self.options["extend"] = bool(self.extend.isChecked())
        self.options["chain"] = bool(self.chain.isChecked())
        self.options["kind"] = self.kind
        self.options["draft_angle"] = float(self.draft.value())
        self.options["flip_pull"] = bool(self.flip_pull.isChecked())
        self.options["thickness_at"] = self.thickness_at.currentData()
        self.options["fillet"] = float(self.fillet.value())

    # -- the selection box -------------------------------------------------------------------------
    def activate(self, name):
        self.active = name
        self.field.set_active(name == "curves")
        self.pull.set_active(name == "pull")

    def clear_field(self, name):
        if name == "pull":
            self.options["pull"] = None
            self.pull.set_text("")
            self.activate("curves")
            self._changed(new_geometry=True)
            return
        self.refs = []
        self._picks_changed()

    def _pull_picked(self, obj, short):
        """A click while the Pull Direction box takes them: a plane, or a flat face."""
        from . import drafting

        if short and not short.startswith("Face"):
            return
        if short and self.target is not None and obj is self.target:
            obj, short = _face_before(self.target, short)
            if obj is None:
                self.message.setText(tr("⚠ Pull direction: pick a flat face of the part, or a plane."))
                return
        try:
            drafting.plane_frame((obj, short))
        except drafting.DraftError as exc:
            self.message.setText(tr("⚠ Pull direction: {error}", error=str(exc)))
            return
        self.options["pull"] = (obj, short)
        self.pull.set_text(_pull_text(self.options["pull"]))
        self.activate("curves")
        self._changed(new_geometry=True)

    # -- start --------------------------------------------------------------------------------------------
    def _start(self):
        if commands.nothing_to_use():
            self.message.setText(tr("Create a sketch first (Create Sketch)."))
            return
        self.refs = selected()
        try:
            Gui.Selection.clearSelection()
        except Exception:
            pass
        self._refresh_picks()
        self._collect()
        if self.refs:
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
        try:
            self.overlay = curve_pick.CurveOverlay(Gui.ActiveDocument.ActiveView)
        except Exception as exc:
            warn("%s: curve highlight unavailable: %s" % (self.title, exc))

    def _unwatch(self):
        if self.observer is not None:
            Gui.Selection.removeObserver(self.observer)
            self.observer = None
        if self.overlay is not None:
            self.overlay.remove()
            self.overlay = None

    def _selection_changed(self):
        if self._closed:
            return
        try:
            picks = [(o, s) for o, s in profile_pick.picks() if o.Document is self.doc]
            if not picks:
                return
            Gui.Selection.clearSelection()
            if any(_dragging(a) for a in self.arrows.values()):
                return
            for obj, short in picks:
                if self.active == "pull":
                    self._pull_picked(obj, short)
                    break
                self._picked(obj, short)
        except Exception as exc:
            warn("%s pick: %s" % (self.title, exc))

    def _picked(self, obj, short):
        if not short.startswith("Edge"):
            return  # faces of the part are not curves: the click does nothing (Fusion)
        if not extrude.is_sketch(obj):
            self.message.setText(
                tr("⚠ A web is drawn as a sketch curve. Click a line or arc of a sketch.")
                if self.kind == "web"
                else tr("⚠ A rib is drawn as a sketch curve. Click a line or arc of a sketch.")
            )
            return
        if self.refs and self.refs[0][0] is not obj:
            self.message.setText(
                tr("⚠ The curves must lie in one sketch. Clear the box to start with another one.")
            )
            return
        names = curves.chain(obj, short) if self.chain.isChecked() else [short]
        keys = {(o.Name, s) for o, s in self.refs}
        if (obj.Name, short) in keys:
            drop = {(obj.Name, n) for n in names}
            self.refs = [r for r in self.refs if (r[0].Name, r[1]) not in drop]
        else:
            self.refs = self.refs + [(obj, n) for n in names if (obj.Name, n) not in keys]
        self._picks_changed()

    def _refresh_picks(self):
        self.field.set_text(curves.label(self.refs))
        if self.overlay is not None:
            try:
                edges = curves.refs_edges(self.refs)
            except curves.CurveError:
                edges = []
            self.overlay.show("curves", edges, curve_pick.PATH_COLOR)

    def _picks_changed(self):
        self._refresh_picks()
        if not self.refs:
            if self.target is not None and not self.editing:
                rib.remove(self.target)
                self.target = None
                self.schedule()
            self._remove_arrows()
            text = tr("Pick the web's curve.") if self.kind == "web" else tr("Pick the rib's curve.")
            self.error = text if self.editing else ""
            self.message.setText(("⚠ " + text) if self.editing else "")
            return
        if not self.editing:
            # A sketch on the Front plane used for the first time: One Side goes away from
            # the front from now on, like an extrude of such a sketch (Fusion's Front plane
            # looks the other way than FreeCAD's; extrude.adopt_fusion_side).
            try:
                if extrude.adopt_fusion_side(self.refs[0][0], lead=self.target):
                    log("%s: its sketch goes Fusion's way on the Front plane" % self.title)
            except Exception as exc:
                warn("%s side: %s" % (self.title, exc))
        self._changed(new_geometry=True)

    # -- changes ------------------------------------------------------------------------------------
    @safe
    def _value_typed(self, *_):
        if self._quiet:
            return
        self._changed(new_geometry=True)

    def _changed(self, new_geometry=False):
        self._update_visibility()
        self._collect()
        self.dirty = True
        self._arrows_due = new_geometry or getattr(self, "_arrows_due", False)
        self.schedule()

    def _recompute(self):
        if self._closed:
            return
        try:
            if self.dirty:
                self.dirty = False
                self._apply()
            preview.recompute(self.doc)
            self.show_status()
            if getattr(self, "_arrows_due", False) and not any(
                _dragging(a) for a in self.arrows.values()
            ):
                self._arrows_due = False
                self._make_arrows()
        except Exception as exc:
            self.message.setText("⚠ %s" % str(exc))

    def _apply(self):
        if not self.refs:
            return
        try:
            self.target = rib.build(self.refs, self.options, feature=self.target, hide=False)
            self._apply_formulas()
            self.error = ""
        except (rib.RibError, curves.CurveError) as exc:
            self.error = str(exc)
        except Exception as exc:
            if self.kind == "web":
                self.error = tr("This web cannot be built: {error}", error=str(exc))
            else:
                self.error = tr("This rib cannot be built: {error}", error=str(exc))

    def feature(self):
        return self.target

    def show_status(self):
        if self.error:
            self.message.setText("⚠ " + self.error)
            return
        text = known_text(preview.failure(self.target))
        self.message.setText("⚠ " + text if text else "")

    # -- the blue arrows ------------------------------------------------------------------------------
    def _remove_arrows(self):
        for arrow in self.arrows.values():
            try:
                arrow.remove()
            except Exception:
                pass
        self.arrows = {}

    def _frame(self):
        """(a point on the curve, growing direction, thickness direction, size), global."""
        sketch = rib.sketch_of(self.refs)
        _origin, normal = rib.plane_of(sketch)
        edges = curves.refs_edges(self.refs)
        edge = edges[0]
        mid = edge.valueAt(edge.FirstParameter + (edge.LastParameter - edge.FirstParameter) / 2)
        tangent = App.Vector(
            edge.tangentAt(edge.FirstParameter + (edge.LastParameter - edge.FirstParameter) / 2)
        )
        tangent.normalize()
        base = self._base_shape()
        reach = 200.0
        if self.kind == "web":
            grow = rib._toward_part(base, mid, normal * -1.0, reach)
            across = normal.cross(tangent)
        else:
            path = curves.Path(edges)
            chord = path.end - path.start
            chord.normalize()
            side = normal.cross(chord)
            side.normalize()
            mid = path.point_at(path.length / 2.0)
            grow = rib._toward_part(base, mid, side, reach)
            across = App.Vector(normal)
        if self.options["flip"]:
            grow = grow * -1.0
        across.normalize()
        if self.options["thickness_side"] == "one_side" and self.options["flip_side"]:
            across = across * -1.0
        size = 4.0
        try:
            size = max(2.5, min(8.0, sum(e.Length for e in edges) * 0.15))
        except Exception:
            pass
        return mid, grow, across, size

    def _base_shape(self):
        if self.target is not None:
            base = self.target.BaseFeature
        else:
            base = self.body.Tip if self.body is not None else None
        if base is None or base.Shape.isNull() or not base.Shape.Solids:
            return None
        return curves.to_global(base.Shape, base)

    def _make_arrows(self):
        if self._closed:
            return
        self._remove_arrows()
        if not self.refs or self.target is None or self.error:
            return
        try:
            mid, grow, across, size = self._frame()
            t = self.options["thickness"]
            half = t / 2.0 if self.options["thickness_side"] == "symmetric" else t
            gap = 0.4 * size
            # Both arrows sit just outside the rib / web: an arrow inside the part cannot be
            # grabbed (the part's face in front takes the click).
            self.arrows["thickness"] = ArrowDragger(
                mid - grow * gap,
                across,
                half,
                size,
                on_drag=self._thickness_dragged,
                on_release=self._thickness_dragged,
                lowest=MIN_DRAG / 2.0 if self.options["thickness_side"] == "symmetric" else MIN_DRAG,
            )
            self._attach_box("thickness")
            if self.options["depth_type"] == "depth":
                self.arrows["depth"] = ArrowDragger(
                    mid + across * (half + gap),
                    grow,
                    self.options["depth"],
                    size,
                    on_drag=self._depth_dragged,
                    on_release=self._depth_dragged,
                    lowest=MIN_DRAG,
                )
                self._attach_box("depth")
        except Exception as exc:
            warn("%s arrows unavailable: %s" % (self.title, exc))

    def _attach_box(self, key):
        """The value box next to the arrow `key`: the field's text, and a value typed in it
        goes to that field."""
        field = getattr(self, key)
        return self.value_boxes.attach(
            self.arrows.get(key),
            key,
            lambda: field.widget.text(),
            lambda text: self._box_typed(key, text),
        )

    def _box_typed(self, key, text):
        if self._closed:
            return
        self.formula_inputs[key].take(text)

    @safe
    def _thickness_dragged(self, distance):
        distance = design_units.dragged(distance, self.doc)
        value = distance * 2.0 if self.options["thickness_side"] == "symmetric" else distance
        value = max(MIN_DRAG, value)  # (the other side is Flip Side's, not the arrow's)
        self._drop_formula("thickness")
        self._quiet = True
        try:
            self.thickness.set_value(value)
        finally:
            self._quiet = False
        self._changed()

    @safe
    def _depth_dragged(self, distance):
        value = max(MIN_DRAG, design_units.dragged(distance, self.doc))
        self._drop_formula("depth")
        self._quiet = True
        try:
            self.depth.set_value(value)
        finally:
            self._quiet = False
        self._changed()

    # -- OK / Cancel -----------------------------------------------------------------------------------
    def accept(self):
        if self._closed:
            return True
        try:
            return self._accept()
        except Exception as exc:
            warn("%s OK: %s" % (self.title, exc))
            self.message.setText("⚠ %s" % str(exc))
            return False

    def _accept(self):
        if not self.refs:
            self.message.setText(
                tr("⚠ Pick the web's curve first.")
                if self.kind == "web"
                else tr("⚠ Pick the rib's curve first.")
            )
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
            self.message.setText(
                tr("⚠ This web cannot be built.")
                if self.kind == "web"
                else tr("⚠ This rib cannot be built.")
            )
            return False
        preview.recompute(self.doc)
        text = known_text(preview.failure(self.target))
        if text:
            self.message.setText("⚠ " + text)
            return False
        feature = self.target
        plastic.remember_links(feature, "rib", self.body)  # plastic-1: rule links
        rib.hide_sketches(self.refs)
        self._shown = []
        self.cleanup()
        preview.end_transaction(self.doc)
        self._close()
        extrude.show_tip(rib.owner_body(feature))
        log("%s done" % self.title)
        return True

    def reject(self):
        if self._closed:
            return True
        try:
            self._timer.stop()
            body = self.body
            self.cleanup()
            preview.end_transaction(self.doc, abort=True)
            preview.recompute_changed(self.doc)
            if body is not None and curves.owner_body(body) is not None:
                extrude.show_tip(body)
        except Exception as exc:
            warn("%s Cancel: %s" % (self.title, exc))
        try:
            self._close()
        except Exception as exc:
            warn("%s Cancel: %s" % (self.title, exc))
        return True

    def cleanup(self):
        self._closed = True
        self._unwatch()
        for guard in (self.escape, self.undo_guard, self.enter):
            try:
                guard.remove()
            except Exception:
                pass
        self._remove_arrows()
        self.value_boxes.discard()
        self._hide_shown()
        super().cleanup()


def _dragging(arrow):
    try:
        return bool(arrow.dragger.isActive.getValue())
    except Exception:
        return False


class ViewProviderRib:
    """View provider of Fission 180's Rib / Web feature."""

    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        kind = getattr(getattr(self, "Object", None), "Fission180Type", "Rib")
        return ui_icon_path("web" if kind == "Web" else "rib")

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


def _start(kind):
    try:
        if not commands.finish_open_dialog():
            return
        Gui.Control.showDialog(RibPanel(App.ActiveDocument, kind))
        log("%s started" % kind)
    except Exception as exc:
        warn("%s failed to start: %s" % (kind.capitalize(), exc))


class RibCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Rib"),
            "ToolTip": tr("A thin support from an open sketch curve: grows in the sketch plane "
            "to the next faces or a depth"),
            "Pixmap": ui_icon_path("rib"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        _start("rib")


class WebCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Web"),
            "ToolTip": tr("Thin supports from a network of open sketch curves: grow down to the "
            "next faces or a depth"),
            "Pixmap": ui_icon_path("web"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        _start("web")


def edit(feature):
    """Open the Rib / Web dialog on an existing one (timeline double-click)."""
    try:
        if Gui.Control.activeDialog():
            if not commands.finish_open_dialog():
                return
        kind = "web" if getattr(feature, "Fission180Type", "") == "Web" else "rib"
        Gui.Control.showDialog(RibPanel(feature.Document, kind, feature=feature))
    except Exception as exc:
        warn("could not edit %s: %s" % (feature.Label, exc))


COMMANDS = {"Fission180_Rib": RibCommand, "Fission180_Web": WebCommand}
EDITORS = {"Fission180::Rib": edit, "Fission180::Web": edit}
