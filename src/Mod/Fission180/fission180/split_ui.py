# SPDX-License-Identifier: LGPL-2.1-or-later
"""Split Body (Modify > Split Body) with Fusion's dialog: Body to Split, Splitting Tool(s),
Extend Splitting Tool.

The Body to Split box takes the first click on a body; then the Splitting Tool box waits:
click one of the three big origin planes, a construction plane, a face of any body (flat or
round; Extend Splitting Tool takes its whole plane or cylinder), or a body in the browser
(split along its faces). Fusion's box takes several tools: every further click adds one
(a click on a picked tool drops it; click the box to show the origin squares again), and
all of them split the body in one step. A body or face selected before the command is
taken at once. The
pieces are previewed live (each new body shows); OK / Enter keeps them (one undo step),
Cancel / Esc throws them away, the reason is said in the dialog when the tool does not cut
the body. The splitting tool is drawn in red, see-through, as Fusion does: with Extend
Splitting Tool its whole plane (or cylinder) across the body, so the person sees where the
cut goes; without it only the face itself (split.tool_preview). Double-click the Split Body
in the timeline to change it. Document side: split.py.
"""

import time

import FreeCAD as App

from . import bodies, commands, cut_preview, split, ui_icon_path, warn
from .bodies_panel import BodyPanel, edit as _edit, start as _start
from .i18n import tr, trn

OVERLAY_CLICK_S = 0.8


class SplitPanel(BodyPanel):
    title = tr("Split Body")
    icon = "split_body"
    needs_pick = (split.NeedsPick,)
    body_boxes = ("body",)  # Body to Split: the body under the pointer lights up whole

    def takes_body(self, body):
        return not self._made_by_preview(body)

    def has_body(self, body):
        return body is self.options["body"]

    def __init__(self, doc, feature=None):
        self.options = split.with_defaults({})
        if feature is not None:
            try:
                self.options.update(split.read(feature))
            except Exception as exc:
                warn("could not read %s: %s" % (feature.Label, exc))
        self.plane_picker = None
        self._planes_wanted = True
        self._overlay_time = 0.0
        self._outer = {}  # (step, face) -> _cannot_split_at's answer
        self.tool_view = None  # the red splitting tool (cut_preview.CutPreview)
        super().__init__(
            doc, tr("Split Body") if feature is None else tr("Edit Split Body"), feature is not None
        )
        self.target = feature
        self._show_picks()
        if feature is not None:
            self._go("tool")
            self._update_tool_preview()  # no recompute until a change: the tool shows now
            if self.options["tool"] is not None and split.tools_missing(feature):
                self._split_without_it()
        else:
            self._go("body")
            self.start_from_selection()
            self.dirty = True
            self._timer.stop()
            self._recompute()

    def _split_without_it(self):
        """One of the tools was deleted: the dialog shows, and OK keeps, what the others give."""
        self.dirty = True
        self._timer.stop()
        self._recompute()

    # -- form ----------------------------------------------------------------------------------------
    def build_form(self):
        self.selection_box("body", tr("Body to Split"))
        self.selection_box("tool", tr("Splitting Tool(s)"))
        self.extend, _ = self.check_box(
            tr("Extend Splitting Tool"),
            self.options["extend"],
            self._typed,
            tr("Take a face's whole plane (or cylinder), so it cuts right through the body"),
        )

    def _typed(self):
        self.options["extend"] = self.extend.isChecked()
        self.changed()

    def _show_picks(self):
        body = self.options["body"]
        self.fields["body"].set_text(body.Label if body is not None else "")
        tools = self.options.get("tools") or []
        if len(tools) > 1:
            self.fields["tool"].set_text(trn("{n} tool", "{n} tools", len(tools)))
        else:
            self.fields["tool"].set_text(_tool_text(self.options["tool"]))

    def _set_tools(self, tools):
        self.options["tools"] = list(tools)
        self.options["tool"] = tools[0] if tools else None

    def cleared(self, name):
        if name == "tool":
            self._set_tools([])
        else:
            self.options[name] = None
        self._show_picks()

    def activate(self, name):
        """A box clicked (or cleared) by the user: it takes the next click, the origin
        squares show for the tool box."""
        self._planes_wanted = True
        super().activate(name)

    def _go(self, name):
        """The dialog moves on to a box by itself: the squares show only while no tool is
        picked (they would cover the part)."""
        self._planes_wanted = self.options["tool"] is None
        BodyPanel.activate(self, name)

    def activated(self, name):
        self._update_planes()

    def _update_planes(self):
        """The three big origin squares while the Splitting Tool box waits for a tool
        (FreeCAD's own origin planes are small and hidden)."""
        wants = self.active == "tool" and self._planes_wanted and not self._closed
        body = self.options["body"] or bodies.find_body(self.doc)
        if wants and self.plane_picker is None and body is not None:
            try:
                from .pattern_ui import front_planes

                self.plane_picker = front_planes()(self.view, body, self._plane_clicked)
                self.plane_picker.yields = self._cannot_split_at
            except Exception as exc:
                warn("Split Body: origin planes unavailable: %s" % exc)
        elif not wants and self.plane_picker is not None:
            self.plane_picker.remove()
            self.plane_picker = None

    def _cannot_split_at(self, position):
        """True over a flat outer face of the body to split, with all of the body on one side of
        it: it can cut nothing, so an origin square drawn over it takes the click. (A pulley's XY
        square lay over its top face: the click took that face, "does not cut the body in two".)"""
        try:
            info = self.view.getObjectInfo(tuple(position)) or {}
            name = str(info.get("Component", "")).split(".")[-1]
            obj = self.doc.getObject(str(info.get("Object", "")))
            if obj is None or not name.startswith("Face"):
                return False
            if bodies.body_of(obj) is not self.options["body"]:
                return False
            key = (obj.Name, name)
            if key not in self._outer:
                self._outer[key] = split.all_on_one_side(obj.Shape, name)
            return self._outer[key]
        except Exception as exc:
            warn("Split Body: origin square: %s" % exc)
            return False

    def _plane_clicked(self, plane):
        """An origin square was pressed (inside FreeCAD's mouse handling: work comes later)."""
        self._overlay_time = time.time()
        from .compat import QtCore

        QtCore.QTimer.singleShot(0, lambda: self._take_tool((plane, "")))

    # -- clicks ----------------------------------------------------------------------------------
    def picked(self, obj, short, point):
        if time.time() - self._overlay_time < OVERLAY_CLICK_S:
            return  # the origin square drawn over the part took this click
        if self.active == "body":
            body = bodies.body_of(obj)
            if body is None or self._made_by_preview(body):
                return
            self.options["body"] = body
            kept = [t for t in self.options.get("tools") or [] if bodies.body_of(t[0]) is not body]
            if len(kept) != len(self.options.get("tools") or []):
                self._set_tools(kept)  # a tool on the body to split cannot split it
            self._show_picks()
            self._go("tool")
            self.changed()
            return
        if obj.TypeId in split.PLANE_TYPES:
            self._take_tool((obj, ""))
            return
        if obj.TypeId == "Sketcher::SketchObject" and short.startswith("Edge"):
            self._take_tool((obj, short))  # a sketch line or arc cuts straight through
            return
        if short.startswith("Face"):
            surface = self._surface_tool(obj)
            if surface is not None:
                self._take_tool((surface, ""))  # the whole surface body cuts (surface-4)
                return
            ref = self._face_ref(obj, short)
            if ref is not None:
                self._take_tool(ref)
            return
        body = bodies.body_of(obj)
        if body is not None and not short:
            if body is self.options["body"]:
                self.message.setText(
                    tr("A body cannot split itself. Pick a plane, a face or another body.")
                )
                return
            self._take_tool((body, ""))
            return
        self.message.setText(tr("Split with a plane, a face, a body or a sketch curve."))

    def _surface_tool(self, obj):
        """A face of a surface body (not the one to split) picks that whole body as the
        Splitting Tool, as Fusion does: the classic cut of a solid with a sculpted surface."""
        from . import surfmod

        body = bodies.body_of(obj)
        if body is None or body is self.options["body"] or self._made_by_preview(body):
            return None
        return body if surfmod.is_surface_body(body) else None

    def _face_ref(self, obj, short):
        """A face clicked on the preview (the split's own result) is the same face of the
        step before the split."""
        feature = self.target
        if feature is None or not bodies.alive(feature):
            return (obj, short)
        body = bodies.body_of(obj)
        if body is not bodies.body_of(feature) and not self._made_by_preview(body):
            return (obj, short)
        base = feature.BaseFeature
        from . import profile_pick

        global_face = profile_pick.global_face(obj, short)
        if global_face is None or base is None:
            return None
        name = profile_pick.face_name_in(base, global_face)
        if not name:
            # A face the split itself made (the cut): take its plane from the tool instead.
            self.message.setText(
                tr("That face was made by this split. Pick the splitting tool itself.")
            )
            return None
        return (base, name)

    def _take_tool(self, ref):
        if self._closed:
            return
        try:
            tools = list(self.options.get("tools") or [])
            if ref in tools:
                tools.remove(ref)  # a click on a picked tool drops it (Fusion)
            else:
                tools.append(ref)  # Splitting Tool(s): every click adds one
            self._set_tools(tools)
            self._show_picks()
            self.message.setText("")
            self._planes_wanted = False  # picked: the squares go (click the box to pick again)
            self._update_planes()
            self.changed()
        except Exception as exc:
            warn("Split Body pick: %s" % exc)

    def _made_by_preview(self, body):
        feature = self.target
        if feature is None or not bodies.alive(feature) or body is None:
            return False
        return body in split.piece_bodies(feature)

    # -- preview ------------------------------------------------------------------------------------
    def apply(self):
        if self.options["body"] is None or self.options["tool"] is None:
            if self.target is not None and not self.editing and bodies.alive(self.target):
                split.remove(self.target)
                self.target = None
            split.check(self.options)
        try:
            self.target = split.build(self.options, self.target)
        except split.SplitError:
            if self.target is not None and not self.editing and bodies.alive(self.target):
                split.remove(self.target)  # no half-made pieces stay behind
                self.target = None
            raise

    def after_recompute(self):
        self._outer = {}
        feature = self.target
        if feature is not None and bodies.alive(feature):
            bodies.show_tip(bodies.body_of(feature))
            for body in split.piece_bodies(feature):
                bodies.show_tip(body)
        count = (
            len(split.piece_bodies(feature)) + 1
            if feature is not None and bodies.alive(feature)
            else 0
        )
        self.note.setText(trn("{n} body", "{n} bodies", count) if count else "")
        self._update_tool_preview()

    def _update_tool_preview(self):
        """The splitting tool in red over the part (extended across the body with Extend
        Splitting Tool), redrawn after every change of the picks or the option; a picture
        only, clicks go through it."""
        if self._closed:
            return
        try:
            shape = split.tool_preview(self.options, self.target)
        except Exception as exc:
            warn("Split Body tool preview: %s" % exc)
            shape = None
        try:
            if shape is None:
                if self.tool_view is not None:
                    self.tool_view.clear()
                return
            if self.tool_view is None:
                self.tool_view = cut_preview.CutPreview(self.view)
            self.tool_view.show(shape)
        except Exception as exc:
            warn("Split Body tool preview: %s" % exc)

    def preview_steps(self):
        if self.target is None or not bodies.alive(self.target):
            return []
        return [self.target] + split.pieces_of(self.target)

    def can_finish(self):
        if self.target is None or not bodies.alive(self.target):
            try:
                split.check(self.options)
            except split.SplitError as exc:
                return str(exc)
            return self.error or tr("Pick the body to split and the splitting tool.")
        return ""

    def remove_handles(self):
        view, self.tool_view = self.tool_view, None
        if view is not None:
            try:
                view.clear()
            except Exception:
                pass
        if self.plane_picker is not None:
            try:
                self.plane_picker.remove()
            except Exception:
                pass
            self.plane_picker = None


def _tool_text(tool):
    if not tool:
        return ""
    obj, sub = tool
    if obj.TypeId in split.PLANE_TYPES:
        return obj.Label
    if bodies.is_body(obj):
        return obj.Label
    body = bodies.body_of(obj)
    where = body.Label if body is not None else obj.Label
    if obj.TypeId == "Sketcher::SketchObject":
        return tr("Curve of {sketch}", sketch=obj.Label)
    if sub:
        kinds = {
            "Face": tr("Face of {name}", name=where),
            "Edge": tr("Edge of {name}", name=where),
            "Vertex": tr("Vertex of {name}", name=where),
        }
        kind = sub.rstrip("0123456789")
        return kinds.get(kind) or "%s of %s" % (kind, where)  # no-tr
    return where


class SplitBodyCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Split Body"),
            "ToolTip": tr("Split a body in two (or more) with a plane, a face or another body; "
            "every piece becomes a body"),
            "Pixmap": ui_icon_path("split_body"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            commands.start_after_positions(_start, SplitPanel)
        except Exception as exc:
            warn("Split Body could not start: %s" % exc)


def edit(feature):
    _edit(SplitPanel, feature)


COMMANDS = {"Fission180_SplitBody": SplitBodyCommand}
EDITORS = {"Fission180::SplitBody": edit}
