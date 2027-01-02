# SPDX-License-Identifier: LGPL-2.1-or-later
"""Texture Map Controls (Modify > Texture Map Controls), after Fusion's command of that name:
how the pattern of a body's textured look (wood grain, leather, carbon weave...) lies on it.

  Body        click the body (one selected before the command is taken)
  Projection  Automatic (flat faces flat, cylinders round their axis, the rest like Box),
              Box, Planar, Cylindrical, Spherical
  Axis        X / Y / Z: the direction Planar projects along, or the axis Cylindrical and
              Spherical wrap round (Automatic and Box need none)
  Offset U, Offset V   the pattern slid along its own directions, in the design's units
  Rotation    the pattern turned, on top of the look's own Rotation (a grain ring in Fusion)
  Scale       the pattern's size on this body, in per cent, times the look's own Scale
  Reset       back to Automatic, no offset, no turn, 100 %

Handles in the 3D view, as in Fusion, where the pattern is (appearance_mapping.handle_frame):
two arrows slide it along U and along V, a ring turns it, a diagonal arrow sizes it. Each
carries a value box (type a number over the view); the pattern follows while it is dragged
and the fields with it; the handles go to the pattern's new place when it is let go.

Every change shows at once. OK keeps it (one undo step), Cancel / Esc puts the old map
back. The map belongs to the body (saved with the design) and applies to every textured
look on it and on its faces. A body whose look has no pattern says so: there is nothing to
see (and no handle) until it gets one. The arithmetic is appearance_mapping.py, the drawing
appearance_draw.py.
"""

import math
import re

import FreeCAD as App

from . import appearance, bodies, bodies_gui, taskui, ui_icon_path, warn
from . import appearance_mapping as mapping
from . import appearance_textures as textures
from .bodies_panel import BodyPanel, start as _start
from .compat import QtCore, QtWidgets
from .number_box import NumberBox
from . import typed_number
from .i18n import tfmt, tr

AXES = [("X", "x"), ("Y", "y"), ("Z", "z")]


def has_pattern(body):
    """True when a look on the body (or on one of its faces) has a pattern to map."""
    return pattern_look(body) is not None


def pattern_look(body):
    """The textured look the handles are measured with: the body's own, else the first face's
    that has a pattern; None when nothing on the body has one."""
    data = appearance.get(body)
    looks = [appearance.shown_look(body)] + [f.get("look") for f in data["faces"]]
    for look in looks:
        if look and look.get("texture") and textures.exists(look["texture"]):
            return look
    return None


def handle_places(body, options):
    """Where the handles stand for `options` on `body`, in the design's coordinates:
    appearance_mapping.handle_frame's dict with App.Vectors, or None (no solid, no pattern)."""
    from . import appearance_draw

    look = pattern_look(body)
    tip = getattr(body, "Tip", None)
    if look is None or tip is None or tip.Shape.isNull():
        return None
    middle, _reach, extent = appearance_draw.body_box(tip.Shape)
    options = mapping.with_defaults(options)
    size = mapping.repeat_mm(
        textures.tile_mm(look["texture"]), look.get("scale", 100.0) or 100.0, options["scale"]
    )
    solid = None
    if options["projection"] == "automatic" and textures.is_solid(look["texture"]):
        solid = mapping.solid_axes(extent)
    here = mapping.handle_frame(options, middle, extent, size, solid)
    place = body.getGlobalPlacement()
    turn = place.Rotation
    return {
        "anchor": place.multVec(App.Vector(*here["anchor"])),
        "u": turn.multVec(App.Vector(*here["u"])),
        "v": turn.multVec(App.Vector(*here["v"])),
        "turn": turn.multVec(App.Vector(*here["turn"])),
        "radius": here["radius"],
    }


def _number(text):
    """The number in what was typed in a value box ("12.5 mm" -> 12.5); ValueError with what to
    type instead."""
    return typed_number.plain(re.sub(r"\s*(?:mm|in|deg|°|%|x)\s*$", "", str(text or "")))


class TextureMapPanel(BodyPanel):
    title = tr("Texture Map Controls")
    icon = "appearance"
    needs_pick = ()

    def picks_bodies(self):
        return True

    def __init__(self, doc):
        self.body = None
        self._loading = False
        self.handles = []
        self.handle_by = {}
        self._drag_start = None
        self._handles_due = False
        self.value_boxes = None
        self._shown = None  # (body, its pattern) the handles were made for
        self._doc_watch = None
        super().__init__(doc, tr("Texture Map Controls"))
        self.value_boxes = taskui.ValueBoxes(self, default="u")
        self._watch_design()
        for obj, _short, _point in bodies_gui.selection_entries():
            body = bodies.body_of(obj)
            if obj.Document is doc and body is not None:
                self._take(body)
                break
        bodies_gui.clear_selection()
        if self.body is None:
            self.info.setText(tr("Click the body whose pattern to place."))
        self._handles_later()

    # -- form --------------------------------------------------------------------------------------
    def build_form(self):
        self.body_label = QtWidgets.QLabel(tr("Select"))
        self.body_label.setObjectName("Fission180MapBody")
        self.layout.addRow(tr("Body"), self.body_label)
        pairs = [(mapping.PROJECTION_LABELS[name], name) for name in mapping.PROJECTIONS]
        self.projection, _ = self.combo(tr("Projection"), pairs, "automatic", self._changed)
        self.axis, self.axis_caption = self.combo(tr("Axis"), AXES, "z", self._changed)
        self.offset_u = self._spin(-100000.0, 100000.0, 2, "")
        self.layout.addRow(tr("Offset U"), self.offset_u)
        self.offset_v = self._spin(-100000.0, 100000.0, 2, "")
        self.layout.addRow(tr("Offset V"), self.offset_v)
        self.rotation = self._spin(-360.0, 360.0, 1, " °")
        self.layout.addRow(tr("Rotation"), self.rotation)
        self.scale = self._spin(1.0, 10000.0, 1, " %")
        self.scale.setValue(100.0)
        self.layout.addRow(tr("Scale", about="how large the picture on a surface is"), self.scale)
        self.reset = QtWidgets.QPushButton(tr("Reset"))
        self.reset.setObjectName("Fission180MapReset")
        self.reset.setToolTip(tr("Automatic, no offset, no turn, 100 %"))
        self.reset.clicked.connect(lambda *_: self._guarded(self._reset))
        self.layout.addRow("", self.reset)
        self._show_axis()

    def _spin(self, low, high, decimals, suffix):
        box = NumberBox()
        box.setRange(low, high)
        box.setDecimals(decimals)
        box.setSuffix(suffix)
        box.setKeyboardTracking(False)
        box.valueChanged.connect(lambda *_: self._guarded(self._changed))
        return box

    def _unit_factor(self):
        try:
            from . import browser_core

            unit = browser_core.doc_length_unit(self.doc)
            return browser_core.MM_PER_UNIT.get(unit, 1.0), unit
        except Exception:
            return 1.0, "mm"

    def _show_axis(self):
        needs = self.projection.currentData() in ("planar", "cylindrical", "spherical")
        self.axis.setEnabled(needs)
        self.axis.setToolTip(
            "" if needs else tr("Automatic and Box work out the direction of each face themselves")
        )

    # -- the body ----------------------------------------------------------------------------------
    def _take(self, body):
        self.body = body
        self._drag_start = None
        from . import material

        self.body_label.setText(material.body_name(body))
        options = appearance.get_map(body)
        if appearance.legacy(appearance.get(body)):
            # an old design's body: shown in today's arithmetic, placed where its pattern
            # is drawn now, so the first change moves nothing else
            options = appearance.converted_map(body) or options
        self._load(mapping.with_defaults(options))
        if has_pattern(body):
            self.info.setText("")
            self.message.setText("")
        else:
            self.info.setText(
                tr("{body}'s look has no pattern, so there is nothing to see yet. Give it a textured "
                "look first (Appearance: a wood, leather, brushed metal, carbon fibre...).", body=body.Label)
            )
        self._handles_later()

    def _load(self, options):
        from . import hole_common

        factor, unit = self._unit_factor()
        self._loading = True
        try:
            hole_common.set_combo(self.projection, options["projection"])
            hole_common.set_combo(self.axis, options["axis"])
            for box, key in ((self.offset_u, "offset_u"), (self.offset_v, "offset_v")):
                box.setSuffix(" " + unit)
                box.setValue(float(options[key]) / factor)
            self.rotation.setValue(float(options["rotation"]))
            self.scale.setValue(float(options["scale"]))
        finally:
            self._loading = False
        self._show_axis()

    def options(self):
        factor, _unit = self._unit_factor()
        return {
            "projection": self.projection.currentData(),
            "axis": self.axis.currentData(),
            "offset_u": round(self.offset_u.value() * factor, 6),
            "offset_v": round(self.offset_v.value() * factor, 6),
            "rotation": round(self.rotation.value(), 3),
            "scale": round(self.scale.value(), 3),
        }

    def _changed(self):
        if self._loading:
            return
        self._show_axis()
        if self.body is None:
            self.message.setText(tr("Click the body first."))
            return
        options = self.options()
        appearance.set_map(self.body, {} if mapping.is_default(options) else options)
        appearance.share(self.body)
        appearance.apply(self.body)
        self.note.setText(
            tfmt("{body}: {projection}", body=self.body.Label, projection=mapping.PROJECTION_LABELS[options["projection"]])
        )
        if self._drag_start is None:  # (typed: the handles go where the pattern went)
            self._handles_later()

    def _reset(self):
        self._load(dict(mapping.DEFAULTS))
        self._changed()

    # -- handles in the 3D view ----------------------------------------------------------------
    def _handles_later(self):
        """Rebuild the handles a moment later (never inside a handle's own poll)."""
        if self._handles_due or getattr(self, "_closed", False):
            return
        self._handles_due = True

        def run():
            self._handles_due = False
            self._guarded(self._make_handles)

        QtCore.QTimer.singleShot(0, run)

    # -- the body or its looks changed under the dialog (the AI, a script, a deleted body) ------
    def _watch_design(self):
        panel = self

        class Watch:
            def slotChangedObject(self, obj, prop):
                try:
                    if obj is panel.body and prop in (appearance.PROP, "Tip", "Visibility"):
                        panel._recheck_later()
                except Exception:
                    pass

            def slotDeletedObject(self, obj):
                try:
                    if obj is panel.body:
                        panel._recheck_later()
                except Exception:
                    pass

        try:
            self._doc_watch = Watch()
            App.addDocumentObserver(self._doc_watch)
        except Exception as exc:
            self._doc_watch = None
            warn("texture map: %s" % exc)

    def _unwatch_design(self):
        if self._doc_watch is not None:
            try:
                App.removeDocumentObserver(self._doc_watch)
            except Exception:
                pass
            self._doc_watch = None

    def _recheck_later(self):
        if getattr(self, "_recheck_due", False) or getattr(self, "_closed", False):
            return
        self._recheck_due = True

        def run():
            self._recheck_due = False
            self._guarded(self._recheck)

        QtCore.QTimer.singleShot(0, run)

    def _recheck(self):
        """The body gone: the handles go and the dialog asks for a body. Its pattern gone (or
        another one now): the handles go (or move to it) and the dialog says so."""
        if self._drag_start is not None:
            return  # (our own drag writes the map: nothing to look at)
        body = self.body
        if body is not None and not bodies.alive(body):
            self.body = None
            self._shown = None
            self._remove_handles()
            self.body_label.setText(tr("Select"))
            self.info.setText(tr("The body is gone. Click the body whose pattern to place."))
            return
        if body is None:
            return
        if self._pattern_key() == self._shown:
            return
        if has_pattern(body):
            self.info.setText("")
        else:
            self.info.setText(
                tr("{body}'s look has no pattern any more, so there is nothing to place.", body=body.Label)
            )
        self._handles_later()

    def _pattern_key(self):
        look = pattern_look(self.body) if self.body is not None else None
        return (self.body.Name, look.get("key"), look.get("texture")) if look else None

    def _make_handles(self):
        self._remove_handles()
        self._shown = self._pattern_key() if self.body is not None and bodies.alive(self.body) else None
        if getattr(self, "_closed", False) or self.body is None or self.view is None:
            return
        if not bodies.alive(self.body):
            return
        places = handle_places(self.body, self.options())
        if places is None:
            return
        from . import extrude_ui

        anchor, u, v, radius = places["anchor"], places["u"], places["v"], places["radius"]
        size = taskui.handle_size_at(self.view, anchor)
        out = -(u + v)
        out.normalize()

        def drag(kind):
            return lambda value: self._guarded(lambda: self._dragged(kind, value))

        def release(_value):
            self._guarded(self._released)

        try:
            move_u = taskui.ArrowDragger(anchor, u, 0.0, size, drag("u"), release)
            move_v = taskui.ArrowDragger(anchor, v, 0.0, size, drag("v"), release)
            grow = taskui.ArrowDragger(anchor + out * radius, out, 0.0, size, drag("scale"), release)
            turn = extrude_ui.AngleDragger(  # (its disc starts opposite the U arrow)
                anchor,
                places["turn"],
                -u,
                float(self.rotation.value()),
                radius,
                size * 0.35,
                drag("turn"),
                release,
            )
        except Exception as exc:
            warn("texture map handles: %s" % exc)
            return
        self.handles = [move_u, move_v, grow, turn]
        self.handle_by = {"u": move_u, "v": move_v, "scale": grow, "turn": turn}
        self.radius = radius
        boxes = self.value_boxes
        if boxes is not None:
            for key, box in (
                ("u", self.offset_u),
                ("v", self.offset_v),
                ("turn", self.rotation),
                ("scale", self.scale),
            ):
                boxes.attach(
                    self.handle_by[key], key, (lambda b=box: b.text()), self._typed(box)
                )

    def _typed(self, box):
        def commit(text):
            value = _number(text)  # (the handle's box says why when it is none)
            self._guarded(lambda: box.setValue(value))

        return commit

    def _dragged(self, kind, value):
        """A handle moved: the fields (and so the pattern) follow it."""
        if getattr(self, "_closed", False) or self.body is None:
            return
        self.busy()  # (FreeCAD takes the press and release as a click on the body)
        if self._drag_start is None:
            self._drag_start = {
                "u": self.offset_u.value(),
                "v": self.offset_v.value(),
                "turn": self.rotation.value(),
                "scale": self.scale.value(),
            }
        start = self._drag_start
        factor, _unit = self._unit_factor()
        self._loading = True
        try:
            if kind == "u":
                self.offset_u.setValue(start["u"] + value / factor)
            elif kind == "v":
                self.offset_v.setValue(start["v"] + value / factor)
            elif kind == "turn":
                turned = math.fmod(float(value), 360.0)
                if turned > 180.0:
                    turned -= 360.0
                elif turned <= -180.0:
                    turned += 360.0
                self.rotation.setValue(turned)
            elif kind == "scale":
                radius = max(1e-6, getattr(self, "radius", 1.0))
                grown = start["scale"] * max(0.01, (radius + float(value)) / radius)
                self.scale.setValue(max(1.0, min(10000.0, grown)))
        finally:
            self._loading = False
        self._changed()

    def _released(self):
        self.busy()
        self._drag_start = None
        self._handles_later()  # the handles go to where the pattern is now

    def _remove_handles(self):
        handles, self.handles = self.handles, []
        self.handle_by = {}
        for handle in handles:
            try:
                handle.remove()
            except Exception:
                pass

    def remove_handles(self):
        self._remove_handles()

    # -- clicks ------------------------------------------------------------------------------------
    def picked(self, obj, short, point):
        body = bodies.body_of(obj)
        if body is None:
            self.message.setText(tr("⚠ That is not a body: click a body."))
            return
        self.message.setText("")
        self._take(body)

    def can_finish(self):
        for box in (self.offset_u, self.offset_v, self.rotation, self.scale):
            box.interpretText()  # a number typed and not yet confirmed counts
        if self.body is None:
            return tr("Click the body whose pattern to place (or Cancel).")
        return ""

    def cleanup(self):
        self._unwatch_design()
        self._remove_handles()
        try:
            if self.value_boxes is not None:
                self.value_boxes.discard()
        except Exception:
            pass
        super().cleanup()

    def after_close(self, ok):
        super().after_close(ok)
        try:
            appearance.sync(self.doc)
        except Exception as exc:
            warn("texture map: %s" % exc)


class TextureMapCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Texture Map Controls"),
            "ToolTip": tr("Place the pattern of a textured look on a body: projection, axis, "
            "offset, rotation and scale"),
            "Pixmap": ui_icon_path("appearance"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            _start(TextureMapPanel)
        except Exception as exc:
            warn("Texture Map Controls could not start: %s" % exc)


COMMANDS = {"Fission180_TextureMapControls": TextureMapCommand}
