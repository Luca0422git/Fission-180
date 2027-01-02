# SPDX-License-Identifier: LGPL-2.1-or-later
"""Move/Copy (M) with Move Object "Components": Fusion's dialog for moving whole components.

  Move Object       Components (Bodies switches to the bodies dialog, move_ui.py)
  Objects           click a component: in the 3D view (anything of it; the component just
                    below the active one is taken, as in Fusion) or its browser row; a
                    component selected before M is taken at once
  Move Type         Free Move (arrows, turn handles, X/Y/Z Distance and Angle, Set Pivot),
                    Translate, Rotate (about an axis), Point to Point, Point to Position
  Create Copy       the component stays; a linked copy ("Name:2", instances.py) is moved
  Capture Position  record the move in the timeline as a Move step (edit it, suppress it,
                    roll the marker back before it); off, the component just stands there
                    (Fusion's position pending)

The component itself moves (its Placement), with everything in it. Grounded components and
the copies a pattern placed are refused with the reason. Live preview; OK / Enter keeps it
as one undo step, Cancel / Esc puts everything back. The document side is
component_move.py.

While a handle is dragged only the picture moves (move_live.py, as for bodies): each
component is drawn where the handle puts it by its view's transform, and its Placement is set
(and the design recomputed) once, when the handle is let go. Create Copy rebuilds as before.
"""

import FreeCAD as App

from . import bodies, component_move, components, log, move, warn
from . import components_core as core
from .bodies_panel import edit as _edit
from .move_ui import OVERLAY_CLICK_S, MovePanel, _ref_text, _snap
from .i18n import known_text, tr, trn


def component_shapes(doc, part):
    """The solids of a component (its bodies, nested ones too), design coordinates."""
    shapes = []
    for body in components.present_bodies_in(doc, part, recursive=True):
        try:
            if bodies.has_solid(body):
                shapes.append(bodies.global_shape(body))
        except Exception:
            continue
    return [s for s in shapes if not s.isNull()]


class ComponentMovePanel(MovePanel):
    title = "Move/Copy"
    object_type = "components"
    last = None

    def __init__(self, doc, feature=None, carry=None, picks=None):
        self._befores = {}  # component name -> its own Placement when the dialog took it
        self._copies = {}  # component name -> the copy Create Copy made of it
        self._applied = App.Placement()  # the movement the preview shows now
        super().__init__(doc, feature, carry, picks)
        ComponentMovePanel.last = self
        if feature is not None:
            for step in self.steps:
                part = step.Component
                if part is not None:
                    self._befores[part.Name] = App.Placement(part.Placement)
            try:
                self._applied = move.transform(self.options)
            except move.MoveError:
                self._applied = App.Placement()

    def read_feature(self, feature):
        options, steps = component_move.read(feature)
        options["bodies"] = []
        return options, steps

    # -- form ----------------------------------------------------------------------------------
    def build_form(self):
        self.options.setdefault("components", [])
        self.options.setdefault("capture", False)
        super().build_form()
        self.capture, _ = self.check_box(
            tr("Capture Position"),
            self.options["capture"],
            self._capture_toggled,
            tr("Record the move in the timeline (a Move step you can edit and roll back); off, "
            "the component just stands where you put it"),
        )
        if self.editing:
            self.capture.setEnabled(False)  # a Move step is a captured move
            self.copy.setEnabled(False)

    def _capture_toggled(self):
        self.options["capture"] = self.capture.isChecked()
        self.show_formulas()

    def show_formulas(self):
        """A parameter or formula in a value is followed only by a captured move, a step in
        the timeline that keeps it (component_move.record). Without Capture Position (and
        for Create Copy) the component just stands where the values put it now, as in
        Fusion, where a position not captured is no timeline feature either: the formula list
        is not shown then, so it does not promise what will not happen."""
        label = getattr(self, "formulas", None)
        if label is None:
            return
        kept = self.editing or (self.options.get("capture") and not self.options.get("copy"))
        if not kept:
            label.setText("")
            label.setVisible(False)
            return
        super().show_formulas()

    def _copy_toggled(self):
        super()._copy_toggled()
        self.show_formulas()

    def _show_picks(self):
        parts = self.options.get("components") or []
        if not parts:
            text = ""
        elif len(parts) == 1:
            text = parts[0].Label
        else:
            text = trn("{n} component", "{n} components", len(parts))
        self.fields["objects"].set_text(text)
        self.fields["axis"].set_text(self.options["axis_label"] if self.options["axis_dir"] else "")
        self.fields["from_point"].set_text(
            self.options["from_label"] if self.options["from_point"] else ""
        )
        self.fields["to_point"].set_text(
            self.options["to_label"] if self.options["to_point"] else ""
        )
        self.fields["dir"].set_text(self.options["dir_label"] if self.options["dir_vec"] else "")

    def _moving(self):
        return self.options.get("components") or []

    def _axis_frame(self):
        return component_move.frame_object(self.doc)

    def cleared(self, name):
        if name == "objects":
            self._finish_pivot()
            self.options["components"] = []
            self._show_picks()
            self._make_handles()
            return
        super().cleared(name)

    # -- clicks ------------------------------------------------------------------------------------
    def picked(self, obj, short, point):
        now = self.pick_time()
        if self._handles_busy(now) or now - self._overlay_time < OVERLAY_CLICK_S:
            return
        if self.setting_pivot:
            self._pivot_picked(obj, short, point)
            return
        if self.active == "objects":
            self._component_picked(obj)
            return
        if self.active == "dir":
            self._direction_picked(obj, short, self._back(obj))
            return
        if self.active == "axis":
            found = move.axis_of(obj, short)
            back = self._back(obj)
            if found is not None and back is not None:
                found = (back.multVec(found[0]), back.Rotation.multVec(found[1]))
            if found is None:
                self.message.setText(
                    tr("Pick an axis: an origin axis, a straight edge or a round edge or face.")
                )
                return
            self._set_axis(found, _ref_text(obj, short))
            return
        if self.active in ("from_point", "to_point"):
            found = _snap(obj, short, point)
            if found is None:
                found = move.point_of(obj, short)
            if found is None:
                self.message.setText(tr("Pick a point: a corner, an edge or a round edge's centre."))
                return
            back = self._back(obj)
            if back is not None:
                found = back.multVec(found)
            found = App.Vector(*[round(c, 9) + 0.0 for c in found])
            self.options[self.active] = list(found)
            self.options[self.active.replace("point", "label")] = _ref_text(obj, short)
            self._show_picks()
            self.message.setText("")
            if self.options["move_type"] == "point_to_position" and self.active == "from_point":
                self._start_position(found)
            elif self.active == "from_point" and self.options["to_point"] is None:
                self.activate("to_point")
            self.changed()

    def _component_picked(self, obj):
        part = self._component_for(obj)
        if part is None:
            self.message.setText(
                tr("That body is in no component. Pick a component, or set Move Object to Bodies "
                "to move the body.")
            )
            return
        if part in self._copies.values():
            return  # a copy this dialog made (Create Copy)
        why = component_move.refusal(part)
        if why:
            self.message.setText(why)
            return
        self.message.setText("")
        parts = self.options["components"]
        first = not parts
        if part in parts:
            parts.remove(part)
        else:
            parts.append(part)
            self._befores.setdefault(part.Name, App.Placement(part.Placement))
        self._new_pivot()
        self._show_picks()
        if first and self._next_box():
            self.activate(self._next_box())
        self._make_handles()
        self.changed()

    def _component_for(self, obj):
        """The component a click on `obj` picks (components_core.component_to_pick)."""
        if components.is_component(obj):
            return obj
        chain = components.ancestors(obj)
        active = components.active_component(self.doc)
        name = core.component_to_pick(
            [c.Name for c in chain], active.Name if active is not None else None
        )
        return self.doc.getObject(name) if name else None

    def _back(self, obj):
        """For a click on something this dialog moves: the movement back to where it was
        (axes and points are taken before the move, like the bodies dialog does)."""
        moving = list(self._moving()) + list(self._copies.values())
        for part in moving:
            if components.is_inside(obj, part):
                return self._applied.inverse()
        return None

    # -- the pivot, the size of the manipulator ------------------------------------------------
    def _new_pivot(self):
        """The manipulator starts on the ORIGIN of the first component picked, so a typed
        angle turns the component about its own origin, as in Fusion (book parity report,
        Drone: a pasted motor turned 180 degrees about the middle of its solids landed
        6.4 mm off; the Gear Train's gear). Set Pivot moves it for this command."""
        if getattr(self, "_pivot_user", False) and self.options["pivot"] is not None:
            return  # a pivot set with Set Pivot stays
        parts = list(self._moving())
        if not parts:
            return
        part = parts[0]
        try:
            outer = component_move.container_placement(part)
            before = outer.multiply(App.Placement(self._befores.get(part.Name, part.Placement)))
            self.options["pivot"] = list(before.Base)
        except Exception as exc:
            warn("Move: the component's origin: %s" % exc)
            super()._new_pivot()

    def _unmoved(self):
        """The components' solids as they were when the dialog took them."""
        found = []
        for part in self._moving():
            try:
                now = part.getGlobalPlacement()
                outer = component_move.container_placement(part)
                before = outer.multiply(self._befores.get(part.Name, part.Placement))
                back = before.multiply(now.inverse())
            except Exception:
                back = App.Placement()
            for shape in component_shapes(self.doc, part):
                if not back.isIdentity():
                    shape.transformShape(back.toMatrix(), True)
                found.append(shape)
        return found

    # -- preview ------------------------------------------------------------------------------
    def apply(self):
        parts = list(self._moving())
        if not parts:
            self._restore_all()
            raise move.NeedsPick(tr("Select the components to move."))
        try:
            movement = move.transform(self.options)
        except move.NeedsPick:
            self._restore_all()
            raise
        self._applied = movement
        if self.editing:
            self._apply_edit(movement)
            return
        wanted = {p.Name for p in parts}
        for name, before in self._befores.items():
            part = self.doc.getObject(name)
            if part is not None and name not in wanted:
                component_move.place(part, before)
        if self.options["copy"]:
            for part in parts:
                before = self._befores.get(part.Name, part.Placement)
                component_move.place(part, before)
                copy = self._copies.get(part.Name)
                if copy is None or not components.alive(copy):
                    from . import instances

                    copy = instances.make_instance(part)
                    self._copies[part.Name] = copy
                component_move.place(copy, component_move.moved(part, before, movement))
            for name in [n for n in self._copies if n not in wanted]:
                self._remove_copy(name)
        else:
            for name in list(self._copies):
                self._remove_copy(name)
            for part in parts:
                before = self._befores.get(part.Name, part.Placement)
                component_move.place(part, component_move.moved(part, before, movement))

    def _apply_edit(self, movement):
        meta = component_move._meta(self.options)
        names = []
        for step in self.steps:
            if not bodies.alive(step):
                continue
            if not step.Movement.isSame(movement, 1e-12):
                step.Movement = movement
            bodies.save_meta(step, component_move.META, meta)
            move._bind_formulas(step, self.options)  # a parameter typed: it follows it
            if step.Component is not None:
                names.append(step.Component.Name)
        component_move.apply_history(self.doc, only=set(names))

    def _remove_copy(self, name):
        copy = self._copies.pop(name, None)
        if copy is not None and components.alive(copy):
            components.remove(self.doc, copy, _top=False)

    def _restore_all(self):
        if self.editing:
            return
        for name, before in self._befores.items():
            part = self.doc.getObject(name)
            if part is not None:
                component_move.place(part, before)
        for name in list(self._copies):
            self._remove_copy(name)

    def after_recompute(self):
        self.live.reset()  # the components stand where the preview put them now
        self._place_handles()

    def _live_items(self):
        """(component, the movement its Placement has now) for each component moved, or
        None when the picture cannot simply be moved (Create Copy makes and places copies;
        a rebuild is due)."""
        if self.setting_pivot or self._timer.isActive() or self.options.get("copy"):
            return None
        parts = [p for p in self._moving() if components.alive(p)]
        if not parts:
            return None
        return [(part, App.Placement(self._applied)) for part in parts]

    def preview_steps(self):
        return []

    def can_finish(self):
        if not self._moving():
            return tr("Select the components to move.")
        try:
            move.transform(self.options)
        except move.MoveError as exc:
            return str(exc)
        return ""

    def before_close(self, ok):
        if not ok or self.editing:
            return
        try:
            if self.options.get("capture") and not self.options["copy"]:
                component_move.record(self.options, self._befores)
                self.doc.recompute()
            self._joints_follow()
        except Exception as exc:
            warn("Move: could not capture the position: %s" % exc)

    def _joints_follow(self):
        """A captured move is where the component belongs now: Revert must not take it
        back. A move that is not captured leaves the position pending (joints' Capture
        Position / Revert), but for the first one of a pasted component. Only the moved
        components: one dragged before stays pending."""
        if not self.options.get("capture"):
            pasted = getattr(self, "pasted", None)
            if pasted and not self.options.get("copy"):
                # placing what was just pasted is part of the Paste (a step of the timeline): the
                # next command does not ask whether to keep it there
                from . import joints

                parts = [self.doc.getObject(n) for n in pasted[1]]
                moved = [
                    p
                    for p in parts
                    if p is not None
                    and p.Name in self._befores
                    and not joints.same_place(p.Placement, self._befores[p.Name], 1e-9)
                ]  # (OK without a move adds no undo step)
                joints.accept_places(self.doc, moved)
            return
        try:
            from . import joints

            joints.accept_places(self.doc, self._moving())
        except Exception as exc:
            warn("Move: %s" % exc)

    def _cancel_paste(self):
        """(wave 7, components-2) Cancel or Esc in the Move that opened after a Paste takes
        the pasted copy away again: in Fusion, cancelling cancels the Paste, not only the
        Move (Autodesk community manager, forum "Comportement of the C/P Cancel button").
        Before, the copy stayed, standing exactly on the one it was copied from, where
        nobody sees it. ``self.pasted``: (the paste's undo step, the pasted names), set by
        clipboard_ui."""
        pasted = getattr(self, "pasted", None)
        if not pasted:
            return
        self.pasted = None
        step, names = pasted
        try:
            doc = self.doc
            if not any(doc.getObject(n) is not None for n in names):
                return
            if list(doc.UndoNames or [])[:1] != [step]:
                return  # something else was done since: the paste stays (Undo takes it)
            doc.undo()
            doc.recompute()
            from . import commands

            commands.tell(tr("{step} cancelled: the copy was removed.", step=known_text(step)))
        except Exception as exc:
            warn("could not take the pasted copy away: %s" % exc)

    def after_close(self, ok):
        super().after_close(ok)
        if not ok:
            self._cancel_paste()
        if ok:
            log(
                "%s moved%s"
                % (
                    ", ".join(p.Label for p in self._moving()),
                    " (position captured)" if self.options.get("capture") else "",
                )
            )
        try:
            from . import browser_ui

            tree = browser_ui.widget()
            if tree is not None:
                tree.refresh(force=True)
        except Exception:
            pass


def edit(feature):
    """Double-click a captured Move of a component in the timeline."""
    _edit(ComponentMovePanel, feature)


def start(picks=None):
    """The component Move dialog, with `picks` (components) already picked: what was just pasted or inserted. That gets
    its looks before the dialog opens: written a moment later they were the first change in the dialog's undo step, and
    after an OK that moved nothing the first Ctrl+Z took back nothing one could see."""
    from . import bodies_gui, commands
    from .bodies_panel import start as _start

    if picks:
        if not commands.finish_open_dialog():
            return None
        bodies_gui.sync(picks[0].Document, changed=True)
    return _start(ComponentMovePanel, picks=picks)


EDITORS = {"Fission180::ComponentMove": edit}
COMMANDS = {}  # reached through Move (M): its Move Object switches to this dialog
