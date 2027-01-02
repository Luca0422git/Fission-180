# SPDX-License-Identifier: LGPL-2.1-or-later
"""PLASTIC > CREATE > Rest: Fusion's flat landing on a curved wall (plastic_rest.py does the
geometry).

Click a closed sketch profile drawn on a plane that cuts the part. The rest makes the
profile a flat face on that plane, backed by a wall Thickness thick: the material that
bulges past the plane is cut away, a pedestal fills where the part lies below it (its side
walls drafted by the Draft Angle). Flip turns the inside round. Thickness and Draft Angle
come from the plastic rule until you type over them; the blue arrow drags the thickness.
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, components, curve_pick, curves, extrude, log, plastic, plastic_rest as pr
from . import design_units
from . import plastic_core, preview, profile_pick, ui_icon_path, value_limits, warn
from .compat import QtCore, QtWidgets
from .hole_common import SelectionField
from .taskui import ArrowDragger, DistanceField, Panel, ValueBoxes
from .i18n import tr, trn

MIN_DRAG = 0.1  # mm: the thinnest wall the arrow gives

safe = curve_pick.safe("rest")


class RestPanel(Panel):
    title = tr("Rest")
    icon = "pl_rest"
    last = None

    def picks_bodies(self):
        """The Body box: the body under the pointer lights up whole (body_hover.py)."""
        return getattr(self, "active_box", None) == "body"

    def __init__(self, doc, feature=None):
        super().__init__(doc, "Rest" if feature is None else "Edit Rest")  # no-tr (the undo step)
        RestPanel.last = self
        self.escape = preview.EscapeCancels(self)
        self.undo_guard = preview.UndoCancels(self)
        self.enter = preview.EnterFinishes(self)
        self.editing = feature is not None
        self.target = feature
        self.refs = []
        self.error = ""
        self.dirty = False
        self.arrow = None
        self.picker = None
        self.observer = None
        self._quiet = False
        self.value_boxes = ValueBoxes(self, default="thickness")
        self.active_box = "profile"  # the selection box that takes the clicks
        self.picked_body = None  # the body picked in the Body box (else found)
        self.body = commands.find_body() if feature is None else curves.owner_body(feature)
        rule = plastic.rule_for_body(self.body)
        self.rule_body = self.body  # the body whose rule the linked values come from
        self.options = pr.default_options(rule)
        if feature is not None:
            try:
                self.refs, read = pr.read(feature)
                self.options.update(read)
                # the values still linked to the rule show what the rest is built with now
                # (the rule may have changed since the rest was made); without a rule the
                # stored values are what it is built with
                assigned = plastic.rule_for_body(self.body, fallback=False)
                if assigned is not None:
                    self.options = pr.apply_rule(self.options, assigned)
            except Exception as exc:
                warn("could not read %s: %s" % (feature.Label, exc))
        self._build_form()
        self._show_options()
        self._watch()
        if feature is not None:
            self._refresh_picks()
            self._make_arrow()
        else:
            self._start()

    def _build_form(self):
        form = self.layout
        self.field = SelectionField(self, "profile", tr("Select profile"))
        self.field.button.setObjectName("Fission180Rest_profile")
        self.field.clear.setObjectName("Fission180Rest_clear_profile")
        self.field.set_active(True)
        form.addRow(tr("Profile"), self.field.widget)
        # Fusion's Rest takes a body too: found by itself (the body the profile lies over),
        # or picked (click the box, then the body)
        self.body_field = SelectionField(self, "body", tr("Auto"))
        self.body_field.button.setObjectName("Fission180Rest_pick_body")
        self.body_field.clear.setObjectName("Fission180Rest_clear_body")
        form.addRow(tr("Body"), self.body_field.widget)
        self.body_label = QtWidgets.QLabel("")
        self.body_label.setObjectName("Fission180Rest_body")
        form.addRow(tr("Builds in"), self.body_label)
        self.thickness = DistanceField(
            self.options["thickness"], on_change=lambda v: self._typed("thickness")
        )
        self.thickness.widget.setObjectName("Fission180Rest_thickness")
        form.addRow(tr("Thickness"), self.thickness.widget)
        self.draft = DistanceField(
            self.options["draft"], unit="deg", on_change=lambda v: self._typed("draft")
        )
        self.draft.widget.setObjectName("Fission180Rest_draft")
        form.addRow(tr("Draft Angle"), self.draft.widget)
        self.flip = curve_pick.checkbox(tr("Flip"), self.options.get("flip", False))
        self.flip.setObjectName("Fission180Rest_flip")
        self.flip.setToolTip(tr("The other side of the sketch plane is the inside of the part"))
        self.flip.toggled.connect(lambda *_a: self._typed("flip"))
        form.addRow("", self.flip)
        self.rule_label = QtWidgets.QLabel("")
        self.rule_label.setObjectName("Fission180Rest_rule")
        self.rule_label.setWordWrap(True)
        form.addRow(self.rule_label)
        # a thickness held at the largest the profile takes says so (value_limits' notes)
        self.limit_note = value_limits.note_label()
        form.addRow(self.limit_note)
        self.limit_shower = value_limits.ShowWhenLeft()
        self._thickness_edit = None  # "typed" / "dragged": the thickness changed last
        self.finish_layout()
        lines = self.message.fontMetrics().lineSpacing()
        self.message.setMinimumHeight(lines * 3 + 4)

    def _show_options(self):
        self._quiet = True
        try:
            self.thickness.set_value(float(self.options["thickness"]))
            self.draft.set_value(float(self.options["draft"]))
            self.flip.setChecked(bool(self.options.get("flip")))
        finally:
            self._quiet = False
        self._show_rule()

    def _show_rule(self):
        """Which plastic rule the thickness and draft come from (the library's default
        when the body's component has none, said so)."""
        try:
            component = plastic.components.container_of(self.rule_body) if self.rule_body else None
            name = plastic.assigned_rule_name(self.doc, component)
            rule = plastic_core.rule_label(name or plastic.default_rule_name(self.doc))
            if not name:
                rule = tr("{rule} (default; no rule assigned)", rule=rule)
            self.rule_label.setText(tr("Plastic rule: {rule}", rule=rule))
        except Exception:
            self.rule_label.setText("")

    def _follow_body_rule(self, body):
        """The rest builds in `body`: its values still linked to the rule come from that
        body's rule (the dialog opened with the active body's)."""
        if body is None or body is self.rule_body:
            return
        self.rule_body = body
        self.options = pr.apply_rule(self.options, plastic.rule_for_body(body))
        self._show_options()

    @safe
    def _typed(self, key):
        if self._quiet:
            return
        links = self.options.setdefault("links", {})
        if key == "thickness":
            self.options["thickness"] = float(self.thickness.value())
            links["thickness"] = False
            self._thickness_edit = "typed"
        elif key == "draft":
            self.options["draft"] = float(self.draft.value())
            links["draft"] = False
        else:
            self.options["flip"] = bool(self.flip.isChecked())
        self._changed(arrow=True)

    def _changed(self, arrow=False):
        self.dirty = True
        self._arrow_due = arrow or getattr(self, "_arrow_due", False)
        self.schedule()

    # -- picking -----------------------------------------------------------------------------------
    def activate(self, name):
        self.active_box = name
        self.field.set_active(name == "profile")
        self.body_field.set_active(name == "body")
        if self.picker is not None:
            self.picker.paused = name != "profile"
        if name == "body":
            self.message.setText(tr("Click the body the rest goes on."))

    def clear_field(self, name):
        if name == "body":
            self.picked_body = None
            self.body_field.set_text("")
            self.activate("profile")
            self._changed(arrow=True)
            return
        self.refs = []
        self._picks_changed()

    def _start(self):
        for obj, short in profile_pick.picks():
            if extrude.is_sketch(obj) and short.startswith("Internal"):
                self.refs.append((obj, short))
        try:
            Gui.Selection.clearSelection()
        except Exception:
            pass
        self._refresh_picks()
        if self.refs:
            self._picks_changed()

    def _watch(self):
        panel = self

        class Observer:
            def addSelection(self, doc, obj, sub, pnt):
                QtCore.QTimer.singleShot(30, panel._selection_changed)

        self.observer = Observer()
        Gui.Selection.addObserver(self.observer)
        try:
            # (asked for one body: with its own first, every shown sketch of the design is among them. Asked
            # for each body, a big design was read once for each: seconds before the dialog opened)
            some = pr.bodies.list_bodies(self.doc)[:1]
            sketches = profile_pick.candidate_sketches(some[0]) if some else []
            extra = [o for o, _ in self.refs if extrude.is_sketch(o)]
            seen, unique = set(), []
            for s in sketches + extra:
                if s.Name not in seen:
                    seen.add(s.Name)
                    unique.append(s)
            self.picker = profile_pick.ProfilePicker(
                Gui.ActiveDocument.ActiveView,
                unique,
                lambda obj, sub: QtCore.QTimer.singleShot(0, lambda: self._region(obj, sub)),
                occluder=None,
                clicks_through=True,
            )
            self.picker.set_selected({(o.Name, s) for o, s in self.refs})
        except Exception as exc:
            warn("Rest: profile shading unavailable: %s" % exc)

    def _unwatch(self):
        if self.observer is not None:
            try:
                Gui.Selection.removeObserver(self.observer)
            except Exception:
                pass
            self.observer = None
        if self.picker is not None:
            try:
                self.picker.remove()
            except Exception:
                pass
            self.picker = None

    def _selection_changed(self):
        if self._closed:
            return
        try:
            picks = [(o, s) for o, s in profile_pick.picks() if o.Document is self.doc]
            Gui.Selection.clearSelection()
            if self.active_box == "body" and picks:
                obj = picks[0][0]
                body = obj if pr.bodies.is_body(obj) else pr.bodies.body_of(obj)
                if body is None or not pr.bodies.has_solid(body):
                    self.message.setText(tr("⚠ Click a solid body for the rest."))
                    return
                self.picked_body = body
                self.body_field.set_text(body.Label)
                self.activate("profile")
                self.message.setText("")
                self._changed(arrow=True)
                return
            for obj, short in picks:
                if extrude.is_sketch(obj) and short.startswith("Internal"):
                    self._region(obj, short)
        except Exception as exc:
            warn("rest pick: %s" % exc)

    @safe
    def _region(self, obj, sub):
        if self._closed:
            return
        if self.arrow is not None and _dragging(self.arrow):
            return
        if not extrude.is_sketch(obj):
            self.message.setText(tr("⚠ A rest needs a closed sketch profile."))
            return
        if self.refs and self.refs[0][0] is not obj:
            self.message.setText(
                tr("⚠ The profiles must be in one sketch. Clear the box to start with another one.")
            )
            return
        key = (obj.Name, sub)
        if key in {(o.Name, s) for o, s in self.refs}:
            self.refs = [r for r in self.refs if (r[0].Name, r[1]) != key]
        else:
            self.refs.append((obj, sub))
        self._picks_changed()

    def _refresh_picks(self):
        n = len(self.refs)
        self.field.set_text(trn("{n} profile", "{n} profiles", n) if n else "")
        if self.picker is not None:
            try:
                self.picker.set_selected({(o.Name, s) for o, s in self.refs})
            except Exception:
                pass

    def _picks_changed(self):
        self._refresh_picks()
        if not self.refs:
            if self.target is not None and not self.editing:
                pr.bodies.remove_step(self.target)
                self.target = None
                self.schedule()
            self._remove_arrow()
            self.error = tr("Pick the rest's profile.") if self.editing else ""
            self.message.setText(("⚠ " + self.error) if self.error else "")
            return
        self._changed(arrow=True)

    # -- preview -----------------------------------------------------------------------------------
    def _recompute(self):
        if self._closed:
            return
        try:
            if self.dirty:
                self.dirty = False
                self._apply()
            preview.recompute(self.doc)
            self.show_status()
            if getattr(self, "_arrow_due", False) and not (
                self.arrow is not None and _dragging(self.arrow)
            ):
                self._arrow_due = False
                self._make_arrow()
        except Exception as exc:
            self.message.setText("⚠ %s" % str(exc))

    def _apply(self):
        if not self.refs:
            return
        try:
            body = curves.owner_body(self.target) if self.target is not None else None
            if self.picked_body is not None and body is not self.picked_body:
                if self.target is not None and not self.editing:
                    pr.bodies.remove_step(self.target)  # the preview moves to that body
                    self.target = None
                    body = None
                elif self.target is None:
                    body = None
                else:
                    raise pr.RestError(
                        tr("An existing rest stays in its body: clear the Body box, or make a "
                        "new rest.")
                    )
            if body is None:
                body = self.picked_body or pr.body_under(self.doc, self.refs) or self.body
            if body is None:
                raise pr.RestError(tr("The profile does not lie over a body."))
            self.body_label.setText(components.home_text(body, self.doc))
            self.elsewhere = components.outside_note(
                body, tr("rest", about="the step the Rest tool makes, inside a sentence"), self.doc
            )
            self._follow_body_rule(body)
            self.target = pr.make(body, self.refs, self.options, feature=self.target)
            self.error = ""
        except pr.RestError as exc:
            self.error = str(exc)
        except Exception as exc:
            self.error = tr("This rest cannot be built: {error}", error=str(exc))

    def feature(self):
        return self.target

    # -- a thickness past what the profile takes stops at the largest that fits -----------------
    TOO_THICK = "too small for this thickness"  # no-tr (looked for in the English of a refusal)

    def _thickness_limit(self):
        """The largest thickness (mm) whose walls still leave room inside the profile (the
        walls of a rest in a shelled part: plastic_rest.rest_shape offsets each profile face
        in by the thickness), tidied to the box's precision; None when there is none."""
        try:
            faces = pr.profile_faces(self.refs)
        except Exception:
            return None

        def fits(t):
            for face in faces:
                try:
                    inner = face.makeOffset2D(-t, 2)
                except Exception:
                    return False
                if inner.isNull() or not inner.Faces or inner.Area < 1e-6:
                    return False
            return True

        step = value_limits.step_for("mm")
        hi = float(self.options["thickness"])
        if fits(hi) or not fits(step):
            return None
        lo = step
        for _ in range(30):
            mid = 0.5 * (lo + hi)
            if fits(mid):
                lo = mid
            else:
                hi = mid
        limit = value_limits.tidy(lo, step, 0.0)
        while limit >= step and not fits(limit):
            limit = round(limit - step, 6)
        return limit if limit >= step else None

    def _hold_thickness(self, text):
        """A thickness the profile cannot take (its walls would leave no room inside: the
        rest is refused) is held at the largest that fits, like every Fission 180 value past
        what fits (value_limits; Luca, 2026-10-21): the arrow stops there, a typed number is
        set to it, the note says so, and the preview is made again. True when held."""
        how, self._thickness_edit = self._thickness_edit, None
        if how is None or self.TOO_THICK not in (text or ""):
            return False
        typed = float(self.options["thickness"])
        limit = self._thickness_limit()
        if limit is None or limit >= typed:
            return False
        self.options["thickness"] = limit
        if how == "typed":
            note = value_limits.note_typed(typed, limit)
            value_limits.show_held(self.limit_shower, "thickness", self.thickness, typed, limit)
        else:
            note = value_limits.note_reached(limit, "hi")
            self._quiet = True
            try:
                self.thickness.set_value(limit)
            finally:
                self._quiet = False
        value_limits.show_note(self.limit_note, note)
        self._held_thickness = limit
        self._changed(arrow=how == "typed")
        return True

    def show_status(self):
        failed = self.error or preview.failure(self.target)
        if failed and self._hold_thickness(failed):
            self.message.setText("")
            return
        held = getattr(self, "_held_thickness", None)
        if held is None or abs(float(self.options["thickness"]) - held) > 1e-9:
            self._held_thickness = None
            value_limits.show_note(self.limit_note, "")  # (another value since: no note)
        if self.error:
            self.message.setText("⚠ " + self.error)
            return
        text = preview.failure(self.target)
        # (wave 7) a rest built in a body of another component than the active one says so
        self.message.setText("⚠ " + text if text else getattr(self, "elsewhere", ""))

    # -- the thickness arrow -----------------------------------------------------------------------
    def _remove_arrow(self):
        if self.arrow is not None:
            try:
                self.arrow.remove()
            except Exception:
                pass
            self.arrow = None

    def _make_arrow(self):
        if self._closed:
            return
        self._remove_arrow()
        if not self.refs or self.target is None or self.error:
            return
        try:
            faces = pr.profile_faces(self.refs)
            _sketch, origin, normal = pr.profile_plane(self.refs)
            base = self.target.BaseFeature
            shape = curves.to_global(base.Shape, base)
            inward = pr.inward_direction(shape, origin, normal, bool(self.options.get("flip")))
            centre = faces[0].CenterOfMass
            size = max(3.0, min(10.0, faces[0].BoundBox.DiagonalLength * 0.3))
            # the arrow stands on the flat face, as long as the wall is thick: pulling it out
            # thickens the wall, pushing it in thins it
            self.arrow = ArrowDragger(
                centre,
                inward * -1.0,
                float(self.options["thickness"]),
                size,
                on_drag=self._dragged,
                on_release=self._dragged,
                lowest=MIN_DRAG,
            )
            self.value_boxes.attach(
                self.arrow,
                "thickness",
                lambda: self.thickness.widget.text(),
                lambda text: self._box_typed(text),
            )
        except Exception as exc:
            warn("rest arrow unavailable: %s" % exc)

    def _box_typed(self, text):
        if self._closed:
            return
        try:
            value = self.thickness.parse(text.strip().lstrip("="))
        except ValueError as exc:
            self.message.setText("⚠ " + str(exc))
            return
        self.thickness.take(value)

    @safe
    def _dragged(self, distance):
        value = max(MIN_DRAG, design_units.dragged(distance, self.doc))
        self._quiet = True
        try:
            self.thickness.set_value(value)
        finally:
            self._quiet = False
        self.options["thickness"] = value
        self.options.setdefault("links", {})["thickness"] = False
        self._thickness_edit = "dragged"
        self._changed()

    # -- OK / Cancel -------------------------------------------------------------------------------
    def accept(self):
        if self._closed:
            return True
        try:
            return self._accept()
        except Exception as exc:
            warn("Rest OK: %s" % exc)
            self.message.setText("⚠ %s" % str(exc))
            return False

    def _accept(self):
        self.limit_shower.show_now()  # (a number typed and held: the box shows the value used)
        if not self.refs:
            self.message.setText(tr("⚠ Pick a closed sketch profile first."))
            return False
        self._timer.stop()
        if self.dirty or self.target is None:
            self.dirty = False
            self._apply()
        if self.error:
            self.message.setText("⚠ " + self.error)
            return False
        preview.recompute(self.doc)
        text = preview.failure(self.target)
        if text:
            self.message.setText("⚠ " + text)
            return False
        feature = self.target
        for obj, _ in self.refs[:1]:
            try:
                obj.ViewObject.Visibility = False
            except Exception:
                pass
        self.cleanup()
        preview.end_transaction(self.doc)
        self._close()
        extrude.show_tip(curves.owner_body(feature))
        log("Rest done")
        return True

    def reject(self):
        if self._closed:
            return True
        try:
            self._timer.stop()
            self.cleanup()
            preview.end_transaction(self.doc, abort=True)
            preview.recompute_changed(self.doc)
            for body in pr.bodies.list_bodies(self.doc):
                extrude.show_tip(body)
        except Exception as exc:
            warn("Rest Cancel: %s" % exc)
        try:
            self._close()
        except Exception as exc:
            warn("Rest Cancel: %s" % exc)
        return True

    def cleanup(self):
        self._closed = True
        self._unwatch()
        for guard in (self.escape, self.undo_guard, self.enter):
            try:
                guard.remove()
            except Exception:
                pass
        self._remove_arrow()
        self.value_boxes.discard()
        super().cleanup()


def _dragging(arrow):
    try:
        return bool(arrow.dragger.isActive.getValue())
    except Exception:
        return False


class ViewProviderRest:
    """View provider of the Rest step (saved as "fission180.plastic_rest_ui.ViewProviderRest":
    never rename)."""

    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        return ui_icon_path("pl_rest")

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


def _start():
    try:
        if not commands.finish_open_dialog():
            return
        if App.ActiveDocument is None:
            commands.tell(tr("Open or create a design first."))
            return
        if not pr.bodies.solid_bodies(App.ActiveDocument):
            commands.tell(tr("Rest needs a part: make the part first, then sketch the profile."))
            return
        Gui.Control.showDialog(RestPanel(App.ActiveDocument))
        log("rest started")
    except Exception as exc:
        warn("Rest failed to start: %s" % exc)


class RestCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Rest"),
            "ToolTip": tr("A flat landing on a curved wall from a closed sketch profile: cuts "
            "where the part bulges past the plane, fills where it lies below"),
            "Pixmap": ui_icon_path("pl_rest"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        _start()


def edit(feature):
    try:
        if Gui.Control.activeDialog():
            if not commands.finish_open_dialog():
                return
        Gui.Control.showDialog(RestPanel(feature.Document, feature=feature))
    except Exception as exc:
        warn("could not edit %s: %s" % (feature.Label, exc))


COMMANDS = {"Fission180_Rest": RestCommand}
EDITORS = {"Fission180::Rest": edit}
