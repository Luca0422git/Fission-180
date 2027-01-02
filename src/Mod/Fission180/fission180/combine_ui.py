# SPDX-License-Identifier: LGPL-2.1-or-later
"""Combine (Modify > Combine) with Fusion's dialog: Target Body, Tool Bodies, Operation
(Join / Cut / Intersect), New Body, Keep Tools.

Click a body (anywhere on it, or in the browser) to pick it: the Target Body box takes the
first click, then the Tool Bodies box takes every further one (a click on a picked tool
drops it). Bodies selected before the command are taken at once (the first is the target).
The result is previewed live; while the dialog is open the tool bodies stay visible, see-
through, so they can be clicked again. OK / Enter keeps it (one undo step), Cancel / Esc
throws it away. Double-click the Combine in the timeline to change it. The document side
is combine.py.
"""

import FreeCAD as App

from . import bodies, bodies_gui, combine, commands, in_pieces, opacity, piecewise, rest_in_turns, turns, ui_icon_path
from . import warn
from .bodies_panel import BodyPanel, edit as _edit, start as _start
from .proposed_operation import STOPPED, PreviewInTurns
from .i18n import tfmt, tr, trn

OPERATIONS = [(tr("Join"), "join"), (tr("Cut"), "cut"), (tr("Intersect"), "intersect")]
SEE_THROUGH = 70  # transparency (%) of the tool bodies while the dialog is open
AT_ONCE = 0.1  # seconds: what takes no longer is done in one turn


class CombinePanel(PreviewInTurns, BodyPanel):
    title = tr("Combine")
    icon = "combine"
    needs_pick = (combine.NeedsPick,)
    body_boxes = ("target", "tools")  # the body under the pointer lights up whole (body_hover)
    _work = None  # the preview being worked out (_in_turns), a little in each turn of the event loop
    _bodies = iter(())  # its first part, the bodies combined (combine.ahead)

    def __init__(self, doc, feature=None):
        self.options = combine.with_defaults({})
        self.feature_ = feature
        if feature is not None:
            try:
                self.options.update(combine.read(feature))
            except Exception as exc:
                warn("could not read %s: %s" % (feature.Label, exc))
        self._looks = {}  # body name -> transparency before it was made see-through
        super().__init__(doc, tr("Combine") if feature is None else tr("Edit Combine"), feature is not None)
        self.target = feature
        if feature is not None:
            self._show_picks()
            self.activate("tools")
            # The used-up tools show (see-through) while the Combine is edited, as in Fusion,
            # where editing rolls the design back to before the Combine: they can be clicked.
            self.after_recompute()
        else:
            self.activate("target")
            self.start_from_selection()
            self.dirty = True
            if self.options["target"] is not None and self.options["tools"]:
                # the dialog is on the screen first: on a big part the preview takes a second or
                # more, and nothing was seen of the click on Combine until then (2026-12-30)
                self.schedule()
            else:
                self._timer.stop()
                self._recompute()  # the hint is there when the dialog appears

    # -- form ----------------------------------------------------------------------------------
    def build_form(self):
        self.selection_box("target", tr("Target Body"))
        self.selection_box("tools", tr("Tool Bodies"))
        self.operation, _ = self.combo(
            tr("Operation"), OPERATIONS, self.options["operation"], self._typed
        )
        # The New Body box shows the user's own choice; New Component (Fusion's) makes the
        # new body by itself and greys the box (unticking it again joins the target)
        self.new_body, _ = self.check_box(
            tr("New Body"),
            self.options["new_body"] and not self.options.get("new_component"),
            self._typed,
            tr("Put the result in a new body (the target body is used up like the tools)"),
        )
        self.new_component, _ = self.check_box(
            tr("New Component"),
            self.options.get("new_component", False),
            self._typed,
            tr("Put the result in a new component (a new body inside it; the target body is used "
            "up like the tools)"),
        )
        self.new_body.setEnabled(not self.options.get("new_component"))
        self.keep_tools, _ = self.check_box(
            tr("Keep Tools"),
            self.options["keep_tools"],
            self._typed,
            tr("Keep the tool bodies in the design after combining"),
        )

    def _typed(self):
        self.options["operation"] = self.operation.currentData()
        self.options["new_component"] = self.new_component.isChecked()
        # New Component puts the result in a new body too (inside the new component)
        self.options["new_body"] = self.new_body.isChecked() or self.options["new_component"]
        self.new_body.setEnabled(not self.options["new_component"])
        self.options["keep_tools"] = self.keep_tools.isChecked()
        self.changed()

    def _show_picks(self):
        target = self.options["target"]
        if target is not None:
            # (extrude-2) with its component when several bodies have this name
            text = bodies.shown_name(target)
        elif self.options.get("frozen_target") and self.options["new_body"]:
            text = tr("Deleted body (kept as it was)")
        else:
            text = ""
        self.fields["target"].set_text(text)
        tools = self.options["tools"]
        text = bodies_gui.body_text(tools) if tools else ""
        kept = self.options.get("frozen") or 0
        if kept:
            # tool bodies deleted since: the Combine keeps them as they were
            more = trn("{n} deleted body", "{n} deleted bodies", kept)
            text = tfmt("{bodies} + {more}", bodies=text, more=more) if text else more
        self.fields["tools"].set_text(text)

    def cleared(self, name):
        if name == "target":
            self.options["target"] = None
            self.options["frozen_target"] = False
        else:
            self.options["tools"] = []
            self.options["frozen"] = 0  # tool bodies deleted since go too
        self._show_picks()

    # -- clicks -----------------------------------------------------------------------------------
    def picked(self, obj, short, point):
        body = self._really_clicked(bodies.body_of(obj), point)
        if body is None or self._made_by_preview(body):
            return
        if self.active == "target":
            if body in self.options["tools"]:
                self.options["tools"].remove(body)
            self.options["target"] = body
            self._show_picks()
            self.activate("tools")
        else:
            if body is self.options["target"]:
                self.message.setText(tr("That is the target body. Click another body as a tool."))
                return
            if body in self.options["tools"]:
                self.options["tools"].remove(body)
            else:
                self.options["tools"].append(body)
            self._show_picks()
        self.changed()

    def takes_body(self, body):
        """The body would be taken by a click now (it lights up whole under the pointer)."""
        if self._made_by_preview(body):
            return False
        return self.active == "target" or body is not self.options["target"]

    def hover_body(self, body, point):
        """The body the pointer means: the preview covers the see-through tools, so the
        pointer on it over a tool means that tool, as a click there does (_really_clicked).
        The answer for the last spot is kept: the pointer resting on the part asks again at
        every small move."""
        feature = self.target
        if body is None or point is None or feature is None or not bodies.alive(feature):
            return body
        on_target = body is self.options["target"] and not feature.NewBody
        if not on_target and not self._made_by_preview(body):
            return body  # not on the preview: the body itself (no solid test)
        key = (body.Name, round(point.x, 2), round(point.y, 2), round(point.z, 2))
        memo = getattr(self, "_hover_memo", None)
        if memo is not None and memo[0] == key:
            return memo[1]
        meant = self._really_clicked(body, point)
        self._hover_memo = (key, meant)
        return meant

    def has_body(self, body):
        """Picked already: a box drawn round it again keeps it (and passes over the target
        while the tools are picked, without a word)."""
        if body is self.options["target"]:
            return True
        return self.active == "tools" and any(body is b for b in self.options["tools"])

    def _made_by_preview(self, body):
        feature = self.target
        return (
            feature is not None and bodies.alive(feature) and combine.created_body(feature) is body
        )

    def _really_clicked(self, body, point):
        """The body a click means. The preview (the target's combined result, or the New
        Body) is drawn where the see-through tools are, so a click on a tool usually lands on
        the preview: the body really there under the pointer is the one meant (Fusion's
        preview cannot be clicked; its bodies can)."""
        feature = self.target
        if body is None or point is None or feature is None or not bodies.alive(feature):
            return body
        new_body = self._made_by_preview(body)
        on_target = body is self.options["target"] and not feature.NewBody
        if not new_body and not on_target:
            return body
        try:
            target = self.options["target"]
            before = feature.BaseFeature if on_target else target
            if target is not None and _touches(before, point):
                return target
            for tool in self.options["tools"]:
                if bodies.alive(tool) and _touches(tool, point):
                    return tool
        except Exception as exc:
            warn("Combine pick: %s" % exc)
        return None if new_body else body

    # -- preview ---------------------------------------------------------------------------------
    def changed(self):
        self._drop()  # (it was for what stood here before)
        super().changed()

    def _drop(self):
        self._work, self._bodies = None, iter(())
        combine.forget_ahead()
        self._whole_ends(shown=False)  # (the bodies keep their picture until the next preview is whole)

    def _recompute(self):
        """The preview, a little in each turn of the event loop (_in_turns); at the end the design is computed, which
        finds most of it done."""
        if self._closed or getattr(self.doc, "Recomputing", False):
            super()._recompute()
        elif not self._work_goes_on():
            super()._recompute()
            combine.forget_ahead()
            self._whole_ends()

    def _in_turns(self):
        """All of the preview but the recompute at its end: the bodies combined, before the design is touched; the step;
        then what hangs on it, a few steps at a time (rest_in_turns.py)."""
        self._bodies = combine.ahead(self.options, self.target)
        for _piece in self._bodies:  # (not "yield from": OK goes on with it where this generator is dropped)
            yield
        target = self.options["target"]
        if target is None or not self.options["tools"]:
            return  # (the hint)
        yield
        self._picture_stays()
        if bodies.alive(target):  # (its new last step shows nothing until it is computed)
            self._one_preview.picture.hold(self.doc, [target.Name])
        self._whole_begins()
        self.dirty = False
        self._apply()
        if self.error or self.waiting or self.target is None:
            return
        yield
        if (yield from rest_in_turns.alone(self.doc, self.target)):
            yield
            yield from rest_in_turns.ahead(self.doc, self._one_preview, self.target)

    def _work_goes_on(self):
        """Works on for one turn; True when there is more to do: it comes back in the next one."""
        if self._work is None and not self.dirty:
            return False
        try:
            if self._work is None:
                self._work = piecewise.in_turns(self._in_turns(), first=AT_ONCE)
            next(self._work)
        except StopIteration:
            self._work = None
            return False
        except Exception as exc:  # (the design is computed all the same, at once)
            warn("Combine, in turns: %s" % exc)
            self._work = None
            return False
        turns.soon(self._goes_on, key=(self, "preview"), first=True, shows=True, doc=self.doc.Name)
        return True

    def _preview_goes_on(self):
        return self._work is not None

    def _goes_on(self):
        if not self._closed and self._work is not None and not self._timer.isActive():  # (else a change came)
            self._tick()

    def accept(self):
        """OK before the preview is whole: what is left of it is computed now, much of it in pieces with a small window
        (_built_at_ok)."""
        if not self._closed and (self.dirty or self._work is not None or self._steps_wait()):
            self._timer.stop()
            self._work = None
            if self.dirty:
                self.dirty = False
                self._apply()
            try:
                if not (self.error or self.waiting or self.target is None) and not self._rest_is_built():
                    self.message.setText("⚠ " + STOPPED)
                    return False
            except Exception as exc:  # (it is computed all the same, at once)
                warn("Combine, in pieces: %s" % exc)
            finally:
                self._whole_ends()
        if not super().accept():
            return False
        combine.forget_ahead()
        return True

    def _rest_is_built(self):
        """False: the person stopped it."""
        if not in_pieces.many(self.doc):  # (all in one go: the step finds its bodies combined as far as they are)
            piecewise.finish(self._bodies)
        return self._built_at_ok(tr("Combining the bodies"), self._before_the_steps())

    def _before_the_steps(self):
        yield from self._bodies
        yield from rest_in_turns.alone(self.doc, self.target)

    def cleanup(self):
        self._drop()
        super().cleanup()

    def apply(self):
        if self.options["target"] is None or not self.options["tools"]:
            # Nothing to preview yet: an earlier preview goes.
            if self.target is not None and not self.editing and bodies.alive(self.target):
                combine.remove(self.target)
                self.target = None
            combine.check(self.options)  # raises NeedsPick with the hint
        self.target = combine.build(self.options, self.target)

    def after_recompute(self):
        self._see_through()
        target = self.options["target"]
        if target is not None:
            bodies.show_tip(target)
        if self.target is not None and bodies.alive(self.target):
            bodies.show_tip(bodies.body_of(self.target))
            if self.options["new_body"] and target is not None:
                bodies.set_shown(target, False)
            elif target is not None:
                bodies.set_shown(target, True)
        for body in self.options["tools"]:
            bodies.set_shown(body, True)

    def preview_steps(self):
        return [self.target] if self.target is not None else []

    def can_finish(self):
        if self.target is None or not bodies.alive(self.target):
            try:
                combine.check(self.options)
            except combine.CombineError as exc:
                return str(exc)
            return tr("Pick the target body and the tool bodies.")
        return ""

    # -- see-through tools -----------------------------------------------------------------------
    def _see_through(self):
        """Tools stay visible and see-through while the dialog is open (they are clicked to
        drop them); their own look comes back when it closes."""
        if not App.GuiUp:
            return
        wanted = {b.Name for b in self.options["tools"] if bodies.alive(b)}
        for name in list(self._looks):
            if name not in wanted:
                self._restore(name)
        for body in self.options["tools"]:
            if body.Name in self._looks or body.ViewObject is None:
                continue
            try:
                self._looks[body.Name] = int(body.ViewObject.Transparency)
                opacity.HOLD.add((self.doc.Name, body.Name))  # (its Opacity Control waits)
                body.ViewObject.Transparency = SEE_THROUGH
            except Exception:
                pass

    def _restore(self, name):
        before = self._looks.pop(name, None)
        opacity.HOLD.discard((self.doc.Name, name))
        body = self.doc.getObject(name)
        if body is None or before is None or body.ViewObject is None:
            return
        try:
            body.ViewObject.Transparency = before
        except Exception:
            pass

    def restore_view(self):
        for name in list(self._looks):
            self._restore(name)
        try:
            from . import appearance

            for body in self.options["tools"]:
                if bodies.alive(body):
                    appearance.apply(body)
        except Exception:
            pass

    def after_close(self, ok):
        super().after_close(ok)
        try:
            used = bodies.consumed(self.doc)
            for body in self.options["tools"] + [self.options["target"]]:
                if body is not None and bodies.alive(body) and body.Name in used:
                    bodies.set_shown(body, False)  # shown while the dialog was open
        except Exception:
            pass
        feature = self.target
        if ok and feature is not None and bodies.alive(feature) and feature.NewBody:
            bodies.set_active_body(bodies.body_of(feature))


def _touches(obj, point, tol=1e-3):
    """True when `point` (design coordinates) is in or on the solid of `obj` (a body or a
    step)."""
    if obj is None or not bodies.alive(obj):
        return False
    shape = bodies.global_shape(obj)
    if shape.isNull() or not shape.Solids:
        return False
    box = shape.BoundBox
    box.enlarge(tol)
    if not box.isInside(point):
        return False  # (quick: the hover asks this at every move over the preview)
    return any(solid.isInside(point, tol, True) for solid in shape.Solids)


class CombineCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Combine"),
            "ToolTip": tr("Join, cut or intersect bodies: pick the target body, then the tool "
            "bodies (Keep Tools, New Body), with a live preview"),
            "Pixmap": ui_icon_path("combine"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            commands.start_after_positions(_start, CombinePanel)
        except Exception as exc:
            warn("Combine could not start: %s" % exc)


def edit(feature):
    _edit(CombinePanel, feature)


COMMANDS = {"Fission180_Combine": CombineCommand}
EDITORS = {"Fission180::Combine": edit}

try:
    bodies_gui.install()
except Exception as _exc:  # never let an import fail the commands
    warn("body tools watch unavailable: %s" % _exc)
