# SPDX-License-Identifier: LGPL-2.1-or-later
"""Extrude command (E) with Fusion's dialog.

Profiles: click inside closed sketch areas (they are shaded blue and light up under
the mouse; a circle inside a rectangle gives the ring and the disc separately) or on
flat faces of the part. Click more areas to add them, click a picked one again to
drop it. What is selected before pressing E is taken at once: sketch areas clicked
after Finish Sketch or inside the open sketch, flat faces, a whole sketch (its areas);
with nothing selected, the one area of a sketch just finished.

The fields follow Fusion's Extrude: Start (Profile Plane / Offset / Object), Direction
(One Side / Two Sides / Symmetric), Extent (Distance / To Object / All), Taper Angle,
Operation (Join / Cut / Intersect / New Body). The blue arrows in the 3D view set the
distances (each with a value box next to it, to read or type the value), the blue disc
the taper angle. Dragging into the part switches to Cut, as Fusion does, unless you
picked the operation yourself; a cut shows in red while the dialog is open. A new
extrude starts at 0 and shows nothing until you drag or type; the profile's sketch stays
in view until OK. Problems are shown in the dialog, which then stays open.

With a profile picked, a click on a face out of the profile's plane ends the extrusion
there (Luca; Fusion): a parallel face, a corner or a parallel plane sets the distance, a
curved or tilted face is To Object; dragging the arrow over such a face or corner snaps to
it (extrude_to_face_core.py, extrude_to_face.py).

A taper angle (or a thin wall's thickness) dragged or typed past what the profile can take
stops at the steepest (thickest) one that works and the dialog says so (Luca, 2026-10-21;
Fusion refuses it: value_limits.py). A value from a formula is explained instead.
"""

import math
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, cut_preview, drag_guard, extrude, log, preview, profile_pick, taskui
from . import design_units
from . import bodies, bodies_row_ui, extrude_bodies, extrude_to_face, protractor, text, ui_icon_path, warn
from . import drag_snap, extrude_finish, live_shapes, proposed_operation, sketch_open_ends, value_limits
from . import extrude_bodies_core as bodies_core
from . import extrude_to_face_core as to_face
from . import plastic  # plastic rule defaults (plastic-1)
from .compat import QtCore, QtWidgets
from .taskui import ArrowDragger, BoxCarrier, DistanceField, Panel, ValueBoxes
from . import pointer
from .i18n import known_text, tfmt, tjoin, tr

ZERO_HINT = tr("Drag the arrow, type a distance, or click a face to extrude up to it.")
# Seconds after an arrow drag is let go during which a selection is the release's, no click.
RELEASE_IS_NO_CLICK = 0.4
SOLID_HINT = (
    tr("Click inside sketch areas (shaded blue) or on flat faces.\n"
    "Click a picked one again to drop it.")
)
THIN_HINT = (
    tr("Click sketch areas, flat faces or sketch curves (the wall follows a line or an arc).\n"
    "Click a picked one again to drop it.")
)

TYPE_LABELS = [(tr("Extrude"), "solid"), (tr("Thin Extrude"), "thin")]
WALL_LABELS = [(tr("Side 1"), "side1"), (tr("Center"), "center"), (tr("Side 2"), "side2")]
START_LABELS = [(tr("Profile Plane"), "profile"), (tr("Offset"), "offset"), (tr("Object"), "object")]
DIRECTION_LABELS = [
    (tr("One Side"), "one_side"),
    (tr("Two Sides"), "two_sides"),
    (tr("Symmetric"), "symmetric"),
]
EXTENT_LABELS = [
    (tr("Distance"), "distance"),
    (tr("To Object"), "to_object"),
    (tr("All", about="how far: through everything"), "all"),
]
MEASUREMENT_LABELS = [(tr("Half Length"), "half"), (tr("Whole Length"), "whole")]
# To Object's Extend choices (Fusion: a face is extended or followed onto its neighbours; a
# body is reached or gone through).
EXTEND_LABELS = {
    "face": tr("To Selected Face"),
    "adjacent": tr("To Adjacent Faces"),
    "body": tr("To Body"),
    "through": tr("Through Body"),
}
OPERATION_LABELS = [
    (tr("Join"), "join"),
    (tr("Cut"), "cut"),
    (tr("Intersect"), "intersect"),
    (tr("New Body"), "new_body"),
    (tr("New Component"), "new_component"),
]
ACTIVE_STYLE = "QPushButton { background: #1f6fbf; color: white; border: 1px solid #5aa0e6; }"  # no-tr
# An arrow drag rebuilds the preview many times a second: when testing the bodies in the
# way took longer than this (seconds; a detailed part), a drag reuses the last answer.
DRAG_TEST_BUDGET = 0.05


NO_PROFILE = tr("Pick a profile first: click inside a sketch area or on a flat face.")


def _combo(pairs, current):
    box = QtWidgets.QComboBox()
    for label, value in pairs:
        box.addItem(label, value)
    values = [v for _, v in pairs]
    box.setCurrentIndex(values.index(current) if current in values else 0)
    return box


def _set_combo(box, value):
    for i in range(box.count()):
        if box.itemData(i) == value:
            box.setCurrentIndex(i)
            return


class SelectionField:
    """Fusion's selection box: shows what is picked, is blue while it takes the clicks in
    the 3D view (click it to make it the one), and has an x to clear it."""

    def __init__(self, panel, name, empty):
        self.panel = panel
        self.name = name
        self.empty = empty
        self.widget = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(self.widget)
        row.setContentsMargins(0, 0, 0, 0)
        self.button = QtWidgets.QPushButton(empty)
        self.button.setCheckable(True)
        self.button.clicked.connect(self._clicked)
        self.clear = QtWidgets.QToolButton()
        self.clear.setText("✕")
        self.clear.setToolTip(tr("Clear", about="empty a selection box"))
        self.clear.clicked.connect(self._cleared)
        row.addWidget(self.button, 1)
        row.addWidget(self.clear)

    def _clicked(self, *_):
        try:
            self.panel.activate(self.name)
        except Exception as exc:
            warn("extrude field: %s" % exc)

    def _cleared(self, *_):
        try:
            self.panel.clear_field(self.name)
        except Exception as exc:
            warn("extrude field: %s" % exc)

    def set_active(self, active):
        self.button.setChecked(active)
        self.button.setStyleSheet(ACTIVE_STYLE if active else "")

    def set_text(self, text):
        self.button.setText(text or self.empty)


class AngleDragger(BoxCarrier):
    """Fusion's taper handle: a small white disc with a dark dot (handle_look) at the end of
    the extrusion, riding a thin light arc, that turns about the profile's edge (`pivot`,
    axis `axis`). At angle 0 it sits `radius` along `zero` (the extrusion direction);
    positive angles turn it to axis x zero, the outward side. The disc keeps its size on
    the screen whatever the part or the zoom; `width` is no longer used (it was the old
    band's width in mm). Watched with a Qt timer like taskui.ArrowDragger (Coin's dragger
    callbacks run Python without its lock and crashed FreeCAD). It can carry a value box
    (taskui.BoxCarrier): the box sits beside the disc."""

    POLL_MS = 30

    def __init__(self, pivot, axis, zero, angle, radius, width, on_drag=None, on_release=None):
        from pivy import coin

        from . import handle_look

        self.view = Gui.ActiveDocument.ActiveView
        self.pivot = App.Vector(pivot)
        self.axis = App.Vector(axis).normalize()
        self.zero = App.Vector(zero).normalize()
        self.radius = radius
        self.width = width
        place = coin.SoTransform()
        place.translation.setValue(pivot.x, pivot.y, pivot.z)
        x = self.zero
        z = self.axis
        y = z.cross(x)
        matrix = App.Matrix(x.x, y.x, z.x, 0, x.y, y.y, z.y, 0, x.z, y.z, z.z, 0, 0, 0, 0, 1)
        place.rotation.setValue(*App.Placement(matrix).Rotation.Q)
        # over the part and grabbable through it (in the 3D-annotation pass)
        self.root = handle_look.top_root(coin, place, pickable=True)
        self.dragger = coin.SoRotateDiscDragger()
        # the thin arc the disc rides on (it turns with the disc), never picked
        self.arc = handle_look.Line(coin)
        self._arc_span = None
        self.paints = []
        self.scales = []  # the drawn discs' (SoShapeScale: right on every frame)
        self.grabs = []  # what Coin picks: kept right by the poll (handle_look.PixelScale)
        for part, hot in (("rotator", False), ("rotatorActive", True)):
            sep = coin.SoSeparator()
            arc = coin.SoSeparator()
            unpickable = coin.SoPickStyle()
            unpickable.style = coin.SoPickStyle.UNPICKABLE
            arc.addChild(unpickable)
            arc.addChild(self.arc.node)
            sep.addChild(arc)
            move = coin.SoTranslation()
            move.translation.setValue(float(radius), 0.0, 0.0)
            sep.addChild(move)
            disc, paint = handle_look.disc_shape(coin)
            paint.set(hot)
            here = self.point_at(angle)
            scale = handle_look.PixelScale(
                coin, handle_look.unpickable(coin, disc), self.view, here
            )
            grab = handle_look.PixelScale(
                coin, handle_look.disc_grab(coin), self.view, here, plain=True
            )
            sep.addChild(scale.node)
            sep.addChild(grab.node)
            self.dragger.setPart(part, sep)
            self.paints.append(paint)
            self.scales.append(scale)
            self.grabs.append(grab)
        self.dragger.setPart("feedback", coin.SoSeparator())
        self.dragger.setPart("feedbackActive", coin.SoSeparator())
        self.root.addChild(self.dragger)
        self.set_angle(angle)
        self._shape_arc()
        self.on_drag = on_drag
        self.on_release = on_release
        # hold(angle): the angle the dialog holds a dragged one at (a limit it went past), or
        # None; a snap never pulls an angle that is held (see _snap)
        self.hold = None
        self._last = self.angle()
        self._was_active = False
        self._hover = False
        self._wheel = protractor.Wheel()  # shown while the disc is held
        self.view.getSceneGraph().addChild(self.root)
        self._timer = QtCore.QTimer()
        self._timer.setInterval(self.POLL_MS)
        self._timer.timeout.connect(self._poll)
        self._timer.start()
        # dragged: polled on every mouse move, so the dialog and the box take the angle at once
        self._move_poll = taskui.poll_on_move(self._poll)

    def _shape_arc(self):
        """The arc runs handle_look_core.ARC_REACH_PX on each side of the disc (redrawn
        when the zoom changes it by more than a little)."""
        from . import handle_look

        span = handle_look.core.arc_span(
            self.radius, handle_look.mm_per_px(self.view, self.point_at(self.angle()))
        )
        if self._arc_span is not None and abs(span - self._arc_span) < 0.02 * self._arc_span:
            return
        self._arc_span = span
        steps = 24
        r = float(self.radius)
        points = []
        for i in range(steps + 1):
            a = math.radians(-span + 2.0 * span * i / steps)
            points.append((r * math.cos(a), r * math.sin(a), 0.0))
        self.arc.set_points(points)

    def disc_mm(self):
        """The disc's drawn radius (its rim included) in mm at its place now."""
        from . import handle_look

        return handle_look.mm(
            self.view, self.point_at(self.angle()), handle_look.core.half_width_px("disc")
        )

    def point_at(self, degrees):
        """Where the disc's centre is at `degrees` (3D)."""
        out = self.zero.cross(self.axis) * -1.0  # local +Y: the outward side
        a = math.radians(degrees)
        return self.pivot + (self.zero * math.cos(a) + out * math.sin(a)) * self.radius

    def screen_points(self, degrees):
        """(where the handle is now, where it is at `degrees`) in 3D, for tests and hints."""
        return self.point_at(self.angle()), self.point_at(degrees)

    def box_geometry(self):
        """The disc as the box sees it: its centre and its width across the arc (the box
        goes beside it, along the extrusion)."""
        now = self.angle()
        anchor = self.point_at(now)
        out = self.zero.cross(self.axis) * -1.0
        a = math.radians(now)
        tangent = self.zero * -math.sin(a) + out * math.cos(a)
        r = self.disc_mm()
        return anchor, anchor - tangent * r, anchor + tangent * r, r

    def box_active(self):
        try:
            return bool(self.dragger.isActive.getValue())
        except Exception:
            return False

    def angle(self):
        q = self.dragger.rotation.getValue().getValue()  # (x, y, z, w) about local z
        value = math.degrees(2.0 * math.atan2(q[2], q[3]))
        if value > 180.0:
            value -= 360.0
        if value < -180.0:
            value += 360.0
        return value

    def set_angle(self, degrees):
        self._turn_to(degrees)
        # the angle as the disc reads it back (80 came back as 80.0000026): the poll must
        # not take that rounding for a turn (it dropped a formula typed in the box). Read
        # back next to `degrees`: a handle that counts past half a turn (the pattern's
        # Total Angle, pattern_ui._TurnDragger) unwraps from the last reading, and 270
        # reads back as -90 on the disc itself
        self._last = degrees
        self._last = self.angle()

    def _turn_to(self, degrees):
        from pivy import coin

        half = math.radians(degrees) / 2.0
        self.dragger.rotation.setValue(coin.SbRotation(0, 0, math.sin(half), math.cos(half)))

    def _snap(self, value, held=True):
        """While the disc is held (and at its release): 0 / 45 / 90... pull it (Ctrl: free;
        Incremental Move: its steps) and the protractor wheel shows it. The disc is turned
        onto the snapped angle; its next mouse move starts again from where the press began
        (Coin), so nothing adds up."""
        if held and not self._wheel.shown():
            self._wheel.show(self.view, self.pivot, self.axis, self.zero, self.radius)
        if held:  # the release keeps what Ctrl was while the disc was held
            self._free = protractor.ctrl_held()
        if self._held_past(value):
            # past the steepest angle that fits (Draft): the dialog holds it at the limit; a
            # snap here (0 deg is a few pixels from a limit of 1.5 deg) fought the hold on
            # every mouse move (review finding DRAFT-2-F7)
            self._wheel.update(value, None)
            return value
        snapped, mark = protractor.snap_angle(
            self.view,
            value,
            self.pivot,
            self.axis,
            self.zero,
            self.radius,
            free=getattr(self, "_free", False),
        )
        if abs(snapped - value) > 1e-6:
            self._turn_to(snapped)
            value = self.angle()
        self._wheel.update(value, mark)
        return value

    def _held_past(self, value):
        hold = self.hold
        if hold is None:
            return False
        try:
            held = hold(value)
        except Exception:
            return False
        return held is not None and abs(held - value) > 1e-6

    def _poll(self):
        try:
            active = drag_guard.guard_coin_dragger(self.dragger, self.root, self.view)
            value = self.angle()
            if (active or self._was_active) and abs(value - self._last) > 1e-6:
                # the release keeps the snap too; an angle the dialog put there (set_angle:
                # a limit it holds) is not snapped again (it did snap a held 1.5 deg to 0)
                value = self._snap(value, held=active)
            elif active and not self._wheel.shown():
                self._wheel.show(self.view, self.pivot, self.axis, self.zero, self.radius)
            if not active:
                self._wheel.hide()
            if abs(value - self._last) > 1e-6:
                self._last = value
                if self.on_drag:
                    self.on_drag(value)
            if self._was_active and not active:
                if self.on_release:
                    self.on_release(value)
                taskui.handle_released()  # the dialog's waiting rebuild now
            self._was_active = active
            self._look(active)
            self.follow_box()
        except Exception as exc:
            warn("taper drag: %s" % exc)

    def _look(self, active):
        """Lighter under the mouse (the held disc is the dragger's own lit part); the arc
        and, without SoShapeScale, the disc follow the zoom."""
        from . import handle_look

        point = self.point_at(self.angle())
        # while the VR laser is on this view, its last event is the mouse and its camera the
        # scale the disc is grabbed at (pointer.recent; nothing changes on the desktop)
        with pointer.as_seen(pointer.recent(self.view)):
            hover = not active and handle_look.hovered(self.view, point, point, "disc")
            for scale in self.scales + self.grabs:
                scale.update(self.view, point)
        if hover != self._hover:
            self._hover = hover
            self.paints[0].set(hover)
        self._shape_arc()

    def remove(self):
        try:
            self._timer.stop()
        except Exception:
            pass
        taskui.drop_poll_on_move(self)
        self._wheel.hide()
        try:
            drag_guard.before_remove(self.dragger, self.root, self.view)
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass
        self.drop_box()


class ViewProviderExtrude:
    """View provider of the Intersect extrude (a Fission 180 feature)."""

    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        return ui_icon_path("extrude")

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


def restore_view_providers(doc):
    for obj in doc.Objects:
        if extrude.is_intersect(obj) and obj.ViewObject is not None:
            if not isinstance(getattr(obj.ViewObject, "Proxy", None), ViewProviderExtrude):
                ViewProviderExtrude(obj.ViewObject)


class FollowerViewProvider:
    """View provider of a multi-body extrude's hidden step in another body
    (extrude_bodies.py): it is never in the timeline or the browser, and a double-click
    that reaches it anyway edits the extrude it follows. Saved in files as
    "fission180.extrude_ui.FollowerViewProvider": keep the name."""

    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        return ui_icon_path("extrude")

    def setEdit(self, vobj, mode=0):
        if mode != 0:
            return None
        self._edit(vobj.Object)
        return True

    def unsetEdit(self, vobj, mode=0):
        return None

    def doubleClicked(self, vobj):
        self._edit(vobj.Object)
        return True

    @staticmethod
    def _edit(obj):
        try:
            lead = extrude_bodies.lead_of(obj)
            if lead is not None:
                QtCore.QTimer.singleShot(0, lambda: edit(lead))
        except Exception as exc:
            warn("could not edit the extrude of %s: %s" % (obj.Label, exc))

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


# -- what is selected before the command starts ---------------------------------------------
def _used_profiles(body):
    """Names of sketches already used by an extrude (kept for older callers)."""
    return profile_pick.used_sketches(body.Document) if body is not None else set()


def selected_profiles(body):
    """Profiles from the selection: a sketch (whole sketch), a sketch area, or flat faces."""
    used = _used_profiles(body)
    found = []
    for obj, short in profile_pick.picks():
        if text.is_text(obj):  # a text is one profile, whichever letter was clicked
            if (obj, "") not in found:
                found.append((obj, ""))
            continue
        if extrude.is_sketch(obj):
            if short.startswith("InternalFace"):
                found.append((obj, short))
                continue
            if short.startswith(("Edge", "Vertex")):
                continue
            # A sketch already extruded and hidden is a leftover selection, not a pick.
            try:
                hidden = not obj.ViewObject.Visibility
            except Exception:
                hidden = False
            if obj.Name in used and hidden:
                continue
            # A selected sketch (the whole sketch, e.g. in the browser) is its profiles: one
            # area is that profile; with several, the sketch's areas as FreeCAD extrudes
            # the whole sketch (a plate keeps its holes). Each one can then be dropped, or
            # a hole's disc added, by clicking it.
            found.extend(profile_pick.whole_sketch(obj))
        elif short.startswith("Face"):
            try:
                face = obj.Shape.getElement(short)
            except Exception:
                continue
            if face.Surface.TypeId == "Part::GeomPlane":
                found.append((obj, short))
    return found


def selected_profile(body):
    """First-version name: the first selected profile, or None."""
    found = selected_profiles(body)
    return found[0] if found else None


def single_region(sketch):
    """[(sketch, area)] the sketch's areas Extrude takes by itself (its one area; with the
    face's edges projected, what was drawn: extrude.taken_by_itself), else []. A text
    counts as one profile (a sketch holding only a text gives the text)."""
    try:
        texts = text.texts_of(sketch)
        if texts:
            found = [(sketch, name) for name, _face in extrude.profile_regions(sketch)]
        else:
            return [(sketch, name) for name in extrude.taken_by_itself(sketch)]
    except Exception:
        return []
    found += [(obj, "") for obj in text.texts_of(sketch)]
    return found if len(found) == 1 else []


def newest_single_region(body):
    """The areas of the newest sketch no extrude uses yet when they are one profile
    (Fusion picks a sketch's single profile by itself; single_region), or []."""
    if body is None:
        return []
    used = _used_profiles(body)
    for obj in reversed(body.Group):
        if extrude.is_sketch(obj) and obj.Name not in used:
            if any(text.users(t) for t in text.texts_of(obj)):
                return []  # its text is extruded already: not a new sketch
            return single_region(obj)
    return []


# -- the dialog -------------------------------------------------------------------------------
class ExtrudePanel(
    proposed_operation.Proposes,
    extrude_finish.SaysWhy,
    Panel,
    value_limits.LimitedValues,
    live_shapes.LivePanel,
):
    title = tr("Extrude")
    icon = "extrude"
    last = None
    # While a distance arrow or the taper disc is dragged the extrusion follows it as a
    # picture (live_shapes.ExtrudePicture) and the exact one is built once the mouse rests or
    # is let go (taskui.Panel.schedule(settle))
    LIVE_NAME = "Extrude live picture"  # no-tr (the log)
    auto_pick = True  # take the single area of a sketch just finished, like Fusion

    def __init__(self, doc, feature=None, profiles=None, sketch=None):
        # Editing: the profile's sketch shows while the dialog is open (Fusion), shown here
        # before the dialog's undo step opens and hidden again after it closed (_close), so
        # the step holds only the edit and Undo after OK never shows or hides the sketch.
        self._shown_sketches = _show_profile_sketches(feature) if feature is not None else []
        super().__init__(doc, "Extrude" if feature is None else "Edit Extrude")  # no-tr (the undo step)
        ExtrudePanel.last = self
        # The sketch that was open when E was pressed: its areas are the profiles, also
        # when an extrude already uses it (Fusion extrudes the sketch you are in).
        self.from_sketch = sketch
        self.escape = preview.EscapeCancels(self)
        self.undo_guard = preview.UndoCancels(self)
        self.enter = preview.EnterFinishes(self)
        self.target = feature
        self.editing = feature is not None
        self.body = commands.find_body() if feature is None else extrude.owner_body(feature)
        self.profiles = []
        walls = ("wall_thickness", "wall_thickness2")
        self.options = design_units.start_values(extrude.DEFAULTS, walls, doc)
        self.options["measurement"] = "half"  # Fusion's default for Symmetric
        self.options["signed_sides"] = True  # each side's arrow and number have their own way
        if feature is None:
            # Fusion's Extrude starts at 0: nothing pops out before you drag the arrow or
            # type a distance (Luca, R5). extrude.DEFAULTS keeps 10 for scripts.
            self.options["distance"] = 0.0
            self.options["distance2"] = 0.0
            # plastic-1: a thin extrude in a component with a plastic rule
            plastic.apply_defaults(self.options, self.body, "extrude")
        self.user_picked_operation = feature is not None
        self.error = ""
        self.waiting = ""  # the selection box that waits for a click, said as a hint
        self.formula_error = ""  # a formula typed in a field that is no value
        self.options["expressions"] = {}  # formulas typed in value fields (FormulaInput)
        self.limit_init()  # a taper / wall past what the profile takes stops at the limit
        self._limit_seen = {}  # value name -> the value _collect() read last
        self._limit_source = {}  # value name -> "dragged" for the next _collect()
        self._limit_restore_to = None  # (profiles, options) the limit search puts back
        self.dirty = False
        self._geometry_changed = False
        self.active = "profiles"
        self.draggers = {}
        self.dragger = None  # the distance arrow (tests and older callers)
        self.picker = None
        self.observer = None
        self._quiet = False
        # The value box next to each handle (distance, side two, offset, taper); a number
        # typed over the view goes to the handle used last, else to the distance.
        self.value_boxes = ValueBoxes(self, default="distance")
        self.cut_view = None  # the red cut preview (cut_preview.CutPreview)
        self.bodies_view = None  # the listed bodies in blue while the row is active
        # A click on a face elsewhere ends the extrusion there (Fusion; Luca): what the
        # dialog says about it (key, value, words), where the mouse is over the 3D view (a
        # dragged arrow snaps to the face or point under it) and the mark on that face.
        self.note = None
        self._mouse = None
        self._mouse_filter = None
        self.snap_mark = None
        self._init_bodies()
        if feature is not None:
            try:
                self.profiles, read = extrude.read(feature)
                self._read_bodies(read)
                self.options.update(extrude.signed_sides(read))
                # A whole-sketch profile shows as its areas, each one can be dropped.
                self.profiles = extrude.expand_whole(self.profiles)
            except Exception as exc:
                warn("could not read %s: %s" % (feature.Label, exc))
        self._build_form()
        self._show_options()
        self._watch()
        if feature is not None:
            self._refresh_profiles()
            self._make_draggers()
            self._update_bodies_row(compute=True)  # the bodies it was saved with
            # A cut being edited shows in red at once (R7), not only after the first change.
            self._update_cut_preview()
        else:
            self._start(profiles)

    # -- form -----------------------------------------------------------------------------
    def _build_form(self):
        form = self.layout
        self.fields = {
            "profiles": SelectionField(self, "profiles", tr("Select profiles")),
            "start_object": SelectionField(self, "start_object", tr("Select start face")),
            "extent_object": SelectionField(self, "extent_object", tr("Select object")),
            "extent_object2": SelectionField(self, "extent_object2", tr("Select object (side 2)")),
        }
        # Fusion's Type: a solid extrude, or a thin wall along the profile (Thin Extrude).
        self.kind = _combo(TYPE_LABELS, "thin" if self.options.get("thin") else "solid")
        self.kind.setToolTip(
            tr("Thin Extrude: a wall of the Wall Thickness along the profile's outline, or along "
            "open sketch curves")
        )
        form.addRow(tr("Type"), self.kind)
        self.profile_hint = QtWidgets.QLabel(SOLID_HINT)
        self.profile_hint.setWordWrap(True)
        form.addRow(tr("Profiles"), self.fields["profiles"].widget)
        form.addRow(self.profile_hint)
        self.profile = QtWidgets.QLabel("")  # what is picked, in words
        form.addRow(self.profile)
        self.start = _combo(START_LABELS, self.options["start"])
        form.addRow(tr("Start"), self.start)
        self.start_offset = DistanceField(
            self.options["start_offset"], on_change=self._offset_typed
        )
        self.start_offset_label = QtWidgets.QLabel(tr("Offset"))
        form.addRow(self.start_offset_label, self.start_offset.widget)
        self.start_object_label = QtWidgets.QLabel(tr("Object"))
        form.addRow(self.start_object_label, self.fields["start_object"].widget)
        self.direction = _combo(DIRECTION_LABELS, self.options["direction"])
        form.addRow(tr("Direction"), self.direction)
        self.side1_label = QtWidgets.QLabel(tr("<b>Side One</b>"))
        form.addRow(self.side1_label)
        self.extent = _combo(EXTENT_LABELS, self.options["extent"])
        form.addRow(tr("Extent Type"), self.extent)
        self.distance = DistanceField(self.options["distance"], on_change=self._distance_typed)
        self.distance_label = QtWidgets.QLabel(tr("Distance"))
        form.addRow(self.distance_label, self.distance.widget)
        self.extent_object_label = QtWidgets.QLabel(tr("Object"))
        form.addRow(self.extent_object_label, self.fields["extent_object"].widget)
        self.extend = QtWidgets.QComboBox()
        self.extend.setToolTip(
            tr("To Selected Face: the face's surface, extended. To Adjacent Faces: the face and "
            "the faces next to it, as they are. To Body / Through Body: where the extrusion "
            "meets the body, or where it leaves it.")
        )
        self.extend_label = QtWidgets.QLabel(tr("Extend"))
        form.addRow(self.extend_label, self.extend)
        self.object_offset = DistanceField(
            self.options.get("object_offset", 0.0), on_change=self._typed
        )
        self.object_offset.widget.setToolTip(
            tr("How far past the object the extrusion ends (negative: short of it)")
        )
        self.object_offset_label = QtWidgets.QLabel(tr("Offset"))
        form.addRow(self.object_offset_label, self.object_offset.widget)
        self.flip = QtWidgets.QPushButton(tr("Flip"))
        self.flip.setCheckable(True)
        self.flip.setToolTip(tr("Go the other way"))
        self.flip.clicked.connect(self._flipped)
        self.flip_label = QtWidgets.QLabel(tr("Direction"))
        form.addRow(self.flip_label, self.flip)
        self.measurement = _combo(MEASUREMENT_LABELS, self.options["measurement"])
        self.measurement_label = QtWidgets.QLabel(tr("Measurement"))
        form.addRow(self.measurement_label, self.measurement)
        self.taper = DistanceField(self.options["taper"], unit="deg", on_change=self._taper_typed)
        form.addRow(tr("Taper Angle"), self.taper.widget)
        self.wall_location = _combo(WALL_LABELS, self.options["wall_location"])
        self.wall_location_label = QtWidgets.QLabel(tr("Wall Location"))
        form.addRow(self.wall_location_label, self.wall_location)
        self.wall_thickness = DistanceField(self.options["wall_thickness"], on_change=self._typed)
        self.wall_thickness_label = QtWidgets.QLabel(tr("Wall Thickness"))
        form.addRow(self.wall_thickness_label, self.wall_thickness.widget)
        self.side2_label = QtWidgets.QLabel(tr("<b>Side Two</b>"))
        form.addRow(self.side2_label)
        self.extent2 = _combo(EXTENT_LABELS, self.options["extent2"])
        self.extent2_label = QtWidgets.QLabel(tr("Extent Type"))
        form.addRow(self.extent2_label, self.extent2)
        self.distance2 = DistanceField(self.options["distance2"], on_change=self._distance2_typed)
        self.distance2_label = QtWidgets.QLabel(tr("Distance"))
        form.addRow(self.distance2_label, self.distance2.widget)
        self.extent_object2_label = QtWidgets.QLabel(tr("Object"))
        form.addRow(self.extent_object2_label, self.fields["extent_object2"].widget)
        self.extend2 = QtWidgets.QComboBox()
        self.extend2.setToolTip(self.extend.toolTip())
        self.extend2_label = QtWidgets.QLabel(tr("Extend"))
        form.addRow(self.extend2_label, self.extend2)
        self.object_offset2 = DistanceField(
            self.options.get("object_offset2", 0.0), on_change=self._typed
        )
        self.object_offset2.widget.setToolTip(self.object_offset.widget.toolTip())
        self.object_offset2_label = QtWidgets.QLabel(tr("Offset"))
        form.addRow(self.object_offset2_label, self.object_offset2.widget)
        self.taper2 = DistanceField(self.options["taper2"], unit="deg", on_change=self._typed)
        self.taper2_label = QtWidgets.QLabel(tr("Taper Angle"))
        form.addRow(self.taper2_label, self.taper2.widget)
        self.wall_location2 = _combo(WALL_LABELS, self.options["wall_location2"])
        self.wall_location2_label = QtWidgets.QLabel(tr("Wall Location"))
        form.addRow(self.wall_location2_label, self.wall_location2)
        self.wall_thickness2 = DistanceField(self.options["wall_thickness2"], on_change=self._typed)
        self.wall_thickness2_label = QtWidgets.QLabel(tr("Wall Thickness"))
        form.addRow(self.wall_thickness2_label, self.wall_thickness2.widget)
        self.operation = _combo(OPERATION_LABELS, self.options["operation"])
        form.addRow(tr("Operation"), self.operation)
        self._build_bodies_row(form)
        self.info = QtWidgets.QLabel("")  # what the dialog waits for (not a problem)
        self.info.setWordWrap(True)
        self.info.setStyleSheet("color: #8cc4ff;")
        form.addRow(self.info)
        self.formulas = QtWidgets.QLabel("")  # values that follow a parameter
        self.formulas.setWordWrap(True)
        self.formulas.setStyleSheet("color: #b8c7d9;")
        form.addRow(self.formulas)
        self.finish_layout()
        self.limit_label = value_limits.note_label()  # "Largest that fits here: ..."
        form.addRow(self.limit_label)
        self.formula_inputs = [
            preview.FormulaInput(self, key, field)
            for key, field in (
                ("start_offset", self.start_offset),
                ("distance", self.distance),
                ("distance2", self.distance2),
                ("taper", self.taper),
                ("taper2", self.taper2),
                ("wall_thickness", self.wall_thickness),
                ("wall_thickness2", self.wall_thickness2),
                ("object_offset", self.object_offset),
                ("object_offset2", self.object_offset2),
            )
        ]
        for box in (
            self.start,
            self.direction,
            self.extent,
            self.extent2,
            self.measurement,
            self.wall_location,
            self.wall_location2,
            self.extend,
            self.extend2,
        ):
            box.currentIndexChanged.connect(self._typed)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.operation.activated.connect(self._operation_picked)
        # The row's label follows the operation, also when it changes by itself.
        self.operation.currentIndexChanged.connect(lambda _i: self._update_bodies_row())
        if self.editing:
            self.active = "profiles"
        self._show_active()

    def _show_options(self):
        """Put self.options into the widgets (without reacting to it)."""
        self._quiet = True
        try:
            _set_combo(self.start, self.options["start"])
            _set_combo(self.direction, self.options["direction"])
            _set_combo(self.extent, self.options["extent"])
            _set_combo(self.extent2, self.options["extent2"])
            _set_combo(self.measurement, self.options["measurement"])
            _set_combo(self.operation, self.options["operation"])
            self.start_offset.set_value(self.options["start_offset"])
            self.distance.set_value(self.options["distance"])
            self.distance2.set_value(self.options["distance2"])
            self.taper.set_value(self.options["taper"])
            self.taper2.set_value(self.options["taper2"])
            _set_combo(self.kind, "thin" if self.options.get("thin") else "solid")
            _set_combo(self.wall_location, self.options["wall_location"])
            _set_combo(self.wall_location2, self.options["wall_location2"])
            self.wall_thickness.set_value(self.options["wall_thickness"])
            self.wall_thickness2.set_value(self.options["wall_thickness2"])
            self.object_offset.set_value(self.options.get("object_offset", 0.0))
            self.object_offset2.set_value(self.options.get("object_offset2", 0.0))
            self._refresh_extend()
            self.flip.setChecked(bool(self.options.get("flip")))
            for name in ("start_object", "extent_object", "extent_object2"):
                self.fields[name].set_text(_ref_text(self.options.get(name)))
        finally:
            self._quiet = False
        self._update_visibility()
        self.show_formulas()

    def _update_visibility(self):
        start = self.start.currentData()
        direction = self.direction.currentData()
        extent = self.extent.currentData()
        extent2 = self.extent2.currentData()
        two = direction == "two_sides"
        symmetric = direction == "symmetric"
        thin = self.kind.currentData() == "thin"
        self.profile_hint.setText(THIN_HINT if thin else SOLID_HINT)
        for widget, show in (
            (self.wall_location, thin),
            (self.wall_location_label, thin),
            (self.wall_thickness.widget, thin),
            (self.wall_thickness_label, thin),
            (self.wall_location2, thin and two),
            (self.wall_location2_label, thin and two),
            (self.wall_thickness2.widget, thin and two),
            (self.wall_thickness2_label, thin and two),
            (self.start_offset.widget, start == "offset"),
            (self.start_offset_label, start == "offset"),
            (self.fields["start_object"].widget, start == "object"),
            (self.start_object_label, start == "object"),
            (self.side1_label, two),
            (self.distance.widget, extent == "distance"),
            (self.distance_label, extent == "distance"),
            (self.fields["extent_object"].widget, extent == "to_object"),
            (self.extent_object_label, extent == "to_object"),
            (self.flip, extent == "all" and not symmetric),
            (self.flip_label, extent == "all" and not symmetric),
            (self.measurement, symmetric),
            (self.measurement_label, symmetric),
            (self.side2_label, two),
            (self.extent2, two),
            (self.extent2_label, two),
            (self.distance2.widget, two and extent2 == "distance"),
            (self.distance2_label, two and extent2 == "distance"),
            (self.fields["extent_object2"].widget, two and extent2 == "to_object"),
            (self.extent_object2_label, two and extent2 == "to_object"),
            (self.taper2.widget, two),
            (self.taper2_label, two),
            (self.object_offset.widget, extent == "to_object"),
            (self.object_offset_label, extent == "to_object"),
            (self.object_offset2.widget, two and extent2 == "to_object"),
            (self.object_offset2_label, two and extent2 == "to_object"),
        ):
            widget.setVisible(show)
        self._refresh_extend()
        for box, label, shown in (
            (self.extend, self.extend_label, extent == "to_object"),
            (self.extend2, self.extend2_label, two and extent2 == "to_object"),
        ):
            visible = shown and box.count() > 0
            box.setVisible(visible)
            label.setVisible(visible)
        # Fusion: a symmetric extrude goes a distance or through all, never to an object.
        model = self.extent.model()
        to_object = self.extent.findData("to_object")
        if to_object >= 0 and hasattr(model, "item"):
            model.item(to_object).setEnabled(not symmetric)
        # Every extent takes a taper, like Fusion (what PartDesign cannot taper, Fission 180's
        # own extrude feature builds).
        for field in (self.taper, self.taper2):
            field.widget.setEnabled(True)
        self._update_bodies_row()

    def _collect(self):
        self.options["start"] = self.start.currentData()
        self.options["start_offset"] = self.start_offset.value()
        self.options["direction"] = self.direction.currentData()
        self.options["extent"] = self.extent.currentData()
        self.options["distance"] = self.distance.value()
        self.options["measurement"] = self.measurement.currentData()
        self.options["taper"] = self.taper.value()
        self.options["extent2"] = self.extent2.currentData()
        self.options["distance2"] = self.distance2.value()
        self.options["taper2"] = self.taper2.value()
        self.options["operation"] = self.operation.currentData()
        self.options["flip"] = self.flip.isChecked()
        self.options["thin"] = self.kind.currentData() == "thin"
        self.options["wall_location"] = self.wall_location.currentData()
        self.options["wall_location2"] = self.wall_location2.currentData()
        self.options["wall_thickness"] = self.wall_thickness.value()
        self.options["wall_thickness2"] = self.wall_thickness2.value()
        self.options["object_offset"] = self.object_offset.value()
        self.options["object_offset2"] = self.object_offset2.value()
        if self.extend.count():
            self.options["extend"] = self.extend.currentData() or ""
        if self.extend2.count():
            self.options["extend2"] = self.extend2.currentData() or ""
        if self.options["direction"] == "symmetric" and self.options["extent"] == "to_object":
            self.options["extent"] = "distance"
            self._quiet = True
            _set_combo(self.extent, "distance")
            self._quiet = False
        self._hold_limited()

    # -- a taper or wall past what fits (value_limits.LimitedValues) -------------------------------
    LIMITED = {
        "taper": "taper",
        "taper2": "taper2",
        "wall_thickness": "wall_thickness",
        "wall_thickness2": "wall_thickness2",
    }

    def _limit_field(self, key):
        return getattr(self, key, None)

    def _hold_limited(self):
        """A taper or wall thickness that changed is held at the limit known for it (the
        note says so); one that did not stays held where it was. Never a formula's."""
        expressions = self.options.get("expressions", {})
        two = self.options.get("direction") == "two_sides"
        thin = bool(self.options.get("thin"))
        for key in self.LIMITED:
            if key not in self.options:
                continue
            if (key.endswith("2") and not two) or (key.startswith("wall") and not thin):
                continue  # not in use: never "the value just edited"
            value = float(self.options[key])
            seen = self._limit_seen.get(key)
            if seen is None:
                self._limit_seen[key] = value  # what the dialog started with
                continue
            if abs(seen - value) > 1e-12:
                source = self._limit_source.pop(key, "typed")
                if expressions.get(key):
                    source = "formula"
                held = self.limit_edit(key, value, source)
            else:
                held = value if expressions.get(key) else self.limit_held(key, value)
            self._limit_seen[key] = value
            if held != value:
                self.options[key] = held
                field = self._limit_field(key)
                if field is not None and field._typed is None:
                    self._limit_seen[key] = held
                value_limits.show_held(self.limit_shower, key, field, value, held)
                disc = self.draggers.get(key)
                if disc is not None and hasattr(disc, "set_angle"):
                    disc.set_angle(held)  # the taper disc stops at the limit

    def limit_unit(self, what):
        return "deg" if what.startswith("taper") else "mm"

    def limit_name(self, what):
        """What the note calls a value held when it names it (several held at once)."""
        return self.FORMULA_NAMES.get(what, what)

    def limit_in_use(self, what):
        """Side two's taper and wall count only in a two-sided extrude, the walls only in a
        thin one: a value edited before the Direction or the Type changed is never held."""
        if what not in self.LIMITED:
            return False
        if what.endswith("2") and self.options.get("direction") != "two_sides":
            return False
        return not (what.startswith("wall") and not self.options.get("thin"))

    def limit_start(self, what, value):
        step = value_limits.step_for(self.limit_unit(what))
        return step if value > 0 else -step

    def limit_key(self, what):
        options = {
            k: v
            for k, v in self.options.items()
            if k != what and k not in ("bodies", "expressions")
        }
        return value_limits.make_key("extrude", list(self.profiles), options, what)

    def limit_works(self, what):
        """works(value): the extrude built in the document with that value does not fail
        (its own feature or FreeCAD's Pad / Pocket: the taper is theirs to refuse)."""
        options = self._build_options()
        if options is None or options is not self.options:
            return lambda value: False  # one side at 0: not searched
        options = dict(options)
        profiles = list(self.profiles)

        def works(value):
            trial = dict(options)
            trial[what] = value
            if self._limit_restore_to is None:
                self._limit_restore_to = (profiles, options)  # what limit_search puts back
            self.target = extrude.build(profiles, trial, feature=self.target, hide=False)
            preview.recompute(self.doc)
            if preview.failure(self.target):
                raise extrude.ExtrudeError("refused")
            return True

        return works

    def limit_search(self, what, value, others=None):
        """The search builds its trials in the extrude itself: the dialog's own values are put
        back afterwards, so no trial value is left in the document (a taper changed nobody
        asked for, made by OK). `others`: other values the trials take instead of the
        dialog's (the dialog's own are put back all the same)."""
        self._limit_restore_to = None
        own = self._build_options()
        own = dict(own) if own is not None else None
        try:
            return value_limits.LimitedValues.limit_search(self, what, value, others)
        finally:
            restore, self._limit_restore_to = self._limit_restore_to, None
            if restore is not None and self.target is not None:
                try:
                    self.target = extrude.build(
                        restore[0],
                        own if own is not None else restore[1],
                        feature=self.target,
                        hide=False,
                    )
                    preview.recompute(self.doc)
                except Exception as exc:
                    warn("extrude limit: %s" % exc)

    def limit_value(self, what):
        return float(self.options.get(what, 0.0))

    def limit_set(self, what, value):
        self.options[what] = value
        self._limit_seen[what] = value
        field = self._limit_field(what)
        if field is not None:
            value_limits.show_held(self.limit_shower, what, field, field.value(), value)
        disc = self.draggers.get(what)
        if disc is not None and hasattr(disc, "set_angle"):
            disc.set_angle(value)

    def _settle_limits(self):
        """After a rebuild: a value just typed or dragged that the extrude refused is held
        at the limit and built again; a good one is remembered. One value is held per
        refusal; while the build of it is refused too (both tapers typed past what fits
        before the preview caught up), the next value edited is held."""
        try:
            for _ in range(len(self.LIMITED) + 1):
                if self.formula_error or self.waiting:
                    return
                text = self.error or _plain(preview.failure(self.target))
                if text and self.limit_refused(text):
                    self._apply()
                    preview.recompute(self.doc)
                    continue
                if not text and self.target is not None:
                    self.limit_good()
                return
        except Exception as exc:
            warn("extrude limit: %s" % exc)

    def _refresh_extend(self):
        """Each side's Extend choices follow what its object is (a face or a body; a plane
        has none), keeping the choice made when it still applies."""
        for box, key, ref_key in (
            (self.extend, "extend", "extent_object"),
            (self.extend2, "extend2", "extent_object2"),
        ):
            choices = extrude.extend_choices(self.options.get(ref_key))
            have = [box.itemData(i) for i in range(box.count())]
            wanted = self.options.get(key) or ""
            if wanted not in choices:
                wanted = choices[0] if choices else ""
            if have == choices:
                continue  # the same object kind: the choice shown stays (the user's)
            box.blockSignals(True)
            try:
                box.clear()
                for choice in choices:
                    box.addItem(EXTEND_LABELS[choice], choice)
                if choices:
                    _set_combo(box, wanted)
            finally:
                box.blockSignals(False)

    # -- formulas ----------------------------------------------------------------------------
    FORMULA_NAMES = {
        "distance": tr("Distance"),
        "distance2": tr("Distance (side two)"),
        "taper": tr("Taper Angle"),
        "taper2": tr("Taper Angle (side two)"),
        "wall_thickness": tr("Wall Thickness"),
        "wall_thickness2": tr("Wall Thickness (side two)"),
        "object_offset": tr("Offset"),
        "object_offset2": tr("Offset (side two)"),
        "start_offset": tr("Start Offset"),
    }

    def show_formulas(self):
        """Fusion shows the formula in the field; FreeCAD's number field cannot, so the values
        that follow a parameter are listed under the fields."""
        rows = [
            tfmt("{name} = {formula}", name=self.FORMULA_NAMES[k], formula=v)
            for k, v in sorted(self.options.get("expressions", {}).items())
            if v
        ]
        self.formulas.setText(tjoin("\n", rows))

    def drop_formula(self, key):
        """A plain number typed or a handle dragged: the value no longer follows a formula."""
        self.formula_error = ""
        if self.options.get("expressions", {}).pop(key, None) is not None:
            self.show_formulas()
            self._changed()

    # preview.FormulaInput calls these three.
    def formula_typed(self, key, text, value):
        self.formula_error = ""
        self.options["expressions"][key] = text
        handler = {
            "distance": self._distance_typed,
            "distance2": self._distance2_typed,
            "taper": self._taper_typed,
            "start_offset": self._offset_typed,
        }.get(key, self._typed)
        handler(value)
        self.show_formulas()

    def formula_cleared(self, key):
        self.drop_formula(key)

    def formula_failed(self, key, text):
        # Kept until the field gets a value again (a preview rebuild must not wipe it).
        self.formula_error = text
        self.message.setText("⚠ " + text)

    # -- selection fields ------------------------------------------------------------------
    def activate(self, name):
        """Make this selection box the one that takes clicks in the 3D view."""
        self.active = name
        self._show_active()
        self._update_bodies_row()  # its hint says what a click on a body does

    def _show_active(self):
        for name, field in self.fields.items():
            field.set_active(name == self.active)

    def clear_field(self, name):
        if name == "profiles":
            self.profiles = []
            self._profiles_changed()
        elif name == "bodies":
            self._clear_bodies()
        else:
            self.options[name] = None
            self.fields[name].set_text("")
            self._changed()
        self.activate(name)

    # -- start ----------------------------------------------------------------------------
    def _start(self, given=None):
        if commands.nothing_to_use():
            self.message.setText(tr("Create a sketch first (Create Sketch)."))
            return
        by_itself = False  # the areas were not chosen by the person
        if given:
            picked = list(given)
        elif self.from_sketch is not None:
            # Never "the newest unused sketch" instead: with several areas, the user
            # clicks the ones wanted in this sketch.
            picked = single_region(self.from_sketch)
            by_itself = True
        else:
            picked = selected_profiles(self.body)
        if not picked and self.auto_pick and self.from_sketch is None:
            by_itself = True
            picked = newest_single_region(self.body)
            if not picked:
                # Fusion's rule: the one profile that is in view, whichever body or
                # component its sketch is in
                picked = profile_pick.only_visible_profiles(self.body)
        try:
            Gui.Selection.clearSelection()
        except Exception:
            pass
        picked = [self._original(ref) for ref in picked]
        self._tell_lost_areas(picked)
        # the pieces of a shape drawn over a projected edge, taken by the dialog: a click
        # on one of them starts the person's own choice (extrude_pick_core.toggled)
        self._auto_pieces = {extrude.key(p) for p in picked} if by_itself else set()
        if picked:
            self.profiles = picked
            self._profiles_changed()
            # Started from a selection: the preview is there when the dialog appears (this
            # runs in the command itself, not inside FreeCAD's click handling).
            self._timer.stop()
            self._recompute()
        else:
            self._refresh_profiles()
            why = self._why_nothing()
            if why:
                self.message.setText("⚠ " + why)

    def _tell_lost_areas(self, picked):
        """Say so when FreeCAD could not make an area the sketch shows (extrude.lost_area):
        it cannot be picked here, and nothing else would tell why."""
        try:
            sketch = self.from_sketch
            if sketch is None and picked and extrude.is_sketch(picked[0][0]):
                sketch = picked[0][0]
            if sketch is None:
                return
            lost = extrude.lost_area(sketch)
            if lost > 0.0:
                text = (
                    tr("Extrude: FreeCAD could not make an area of {sketch} ({area} mm2): a curve "
                    "meets an arc tangent in the middle of a line (often a line drawn over "
                    "a projected rounded edge). Pick the projected outline's own areas "
                    "instead, or keep the drawn line off the rounded edge.", sketch=sketch.Label, area="%.1f" % lost)
                )
                log(text)
                commands.tell(text)
        except Exception as exc:
            warn("extrude: %s" % exc)

    def _watch(self):
        """Wait for clicks: inside a shaded sketch area, on a face, plane or body. Work is
        deferred to a Qt timer so nothing runs inside FreeCAD's click handling."""
        panel = self

        class Observer:
            def addSelection(self, doc, obj, sub, pnt):
                QtCore.QTimer.singleShot(30, panel._selection_changed)

        self.observer = Observer()
        Gui.Selection.addObserver(self.observer)
        self._make_picker()
        self._track_mouse()

    def _track_mouse(self):
        """Remember where the mouse is over the 3D view: a dragged arrow snaps to the face or
        point under it (Fusion). An event filter on the view's widget that only reads the
        position (the event goes on to FreeCAD unchanged)."""
        try:
            gl = taskui.view_widget()
            if gl is not None:
                self._mouse_filter = (gl, _MouseFilter(self))
                gl.installEventFilter(self._mouse_filter[1])
        except Exception as exc:
            warn("extrude: mouse tracking unavailable: %s" % exc)

    def _make_picker(self):
        """The shaded sketch areas to click (and, for a thin extrude, the sketch curves)."""
        if self.picker is not None:
            self.picker.remove()
            self.picker = None
        extra = [obj for obj, _ in self.profiles if extrude.is_sketch(obj)]
        if self.from_sketch is not None:
            extra.append(self.from_sketch)
        thin = self.kind.currentData() == "thin" if hasattr(self, "kind") else False
        try:
            sketches = profile_pick.candidate_sketches(self.body, extra)
            self.picker = profile_pick.ProfilePicker(
                Gui.ActiveDocument.ActiveView,
                sketches,
                lambda sketch, sub: QtCore.QTimer.singleShot(
                    0, lambda: self._region_clicked(sketch, sub)
                ),
                occluder=self._occluder,
                clicks_through=True,  # the sketch stays in view: its arrows stay grabbable
                through=True,  # a shown sketch's profile wins over the body in front of it
                on_curve=(
                    (
                        lambda sketch, sub: QtCore.QTimer.singleShot(
                            0, lambda: self._curve_clicked(sketch, sub)
                        )
                    )
                    if thin
                    else None
                ),
                open_ends=[] if thin else self._offered_sketches(sketches),
            )
        except Exception as exc:
            warn("profile shading unavailable: %s" % exc)

    def _offered_sketches(self, sketches=None):
        """The sketches a new extrude is meant for: the one E was pressed in, else the shown
        ones no step uses yet."""
        if self.from_sketch is not None:
            return [self.from_sketch]
        if sketches is None:
            sketches = profile_pick.candidate_sketches(self.body)
        return sketch_open_ends.unused(sketches)

    def _why_nothing(self):
        """Why there is no area to pick (an open outline...), or ""."""
        if self.editing or self.kind.currentData() == "thin":
            return ""
        return sketch_open_ends.why_nothing(self._offered_sketches(), thin=True)

    def _occluder(self):
        """The part as it was before this extrude (global): what is in front of a region
        (a picked region behind it gives the click to the face). None while its body is
        hidden."""
        return profile_pick.shown_part(self._base_feature(), extrude._to_global)

    def _unwatch(self):
        self._pause_body_sync(False)
        if self.observer is not None:
            Gui.Selection.removeObserver(self.observer)
            self.observer = None
        if self.picker is not None:
            self.picker.remove()
            self.picker = None
        tracked, self._mouse_filter = self._mouse_filter, None
        if tracked is not None:
            try:
                tracked[0].removeEventFilter(tracked[1])
            except Exception:
                pass  # the view closed with its document
            tracked[1].panel = None
        self._clear_snap_mark()

    # -- picks ------------------------------------------------------------------------------
    def _region_clicked(self, sketch, sub):
        if self._closed:
            return
        try:
            if self.active != "profiles" or taskui.box_click_taken():
                return  # (the click that left an arrow's value box: not a pick)
            self._toggle((sketch, sub))
        except Exception as exc:
            warn("extrude pick: %s" % exc)

    def _curve_clicked(self, sketch, sub):
        """Thin extrude: a click on a sketch curve picks the curves connected to it (Fusion's
        open profile); a click on a picked one drops them."""
        if self._closed:
            return
        try:
            if self.active != "profiles" or taskui.box_click_taken():
                return
            from . import curves

            chain = [(sketch, name) for name in curves.chain(sketch, sub, tangent=False)]
            keys = {extrude.key(p) for p in self.profiles}
            if all(extrude.key(c) in keys for c in chain):
                drop = {extrude.key(c) for c in chain}
                self.profiles = [p for p in self.profiles if extrude.key(p) not in drop]
            else:
                self.profiles = self.profiles + [c for c in chain if extrude.key(c) not in keys]
            self._profiles_changed()
        except Exception as exc:
            warn("extrude curve pick: %s" % exc)

    def _kind_changed(self, *_):
        """Extrude <-> Thin Extrude: the curves become clickable (or not); curves already
        picked are no profile of a solid extrude, so they go when Thin is turned off."""
        if self._quiet:
            return
        try:
            thin = self.kind.currentData() == "thin"
            dropped = False
            if not thin:
                if any(extrude.is_curve(p) for p in self.profiles):
                    self.profiles = [p for p in self.profiles if not extrude.is_curve(p)]
                    dropped = True
            self._make_picker()
            self._update_visibility()  # the wall fields come and go with the type
            self._collect()
            self._profiles_changed()
            if dropped:
                # Kept until the next pick builds something (shown by show_status).
                self.error = (
                    tr("Sketch curves are profiles of a thin extrude only, so they were "
                    "dropped. Pick an area or a face, or choose Thin Extrude again.")
                )
                self.message.setText("⚠ " + self.error)
            elif not self.profiles:
                self._changed(new_geometry=True)
        except Exception as exc:
            warn("extrude type: %s" % exc)

    def _selection_changed(self):
        if self._closed:
            return
        try:
            # Only this design's objects: a click in another open document is not a pick.
            picks = [pk for pk in _picks_with_points() if pk[0].Document.Name == self.doc.Name]
            if not picks:
                return
            Gui.Selection.clearSelection()
            if taskui.box_click_taken():
                return  # the click that left an arrow's value box: not a pick
            recent = self.picker is not None and self.picker.clicked_region_recently()
            # (a window selection brings a face together with its edges: only a single
            # click on an edge can stand for the face next to it)
            self._one_pick = len(picks) == 1
            for obj, short, point in picks:
                taken = recent or (self.picker is not None and self.picker.clicked_region_at(point))
                self._picked(obj, short, taken, point)
        except Exception as exc:
            warn("extrude pick: %s" % exc)

    def _picked(self, obj, short, region_clicked, point=None):
        if self.active == "bodies":
            self._body_picked(obj)
            return
        if self.active == "profiles":
            if text.is_text(obj):  # a letter clicked: the whole text is the profile
                if not region_clicked:
                    self._toggle((obj, ""))
                return
            if extrude.is_sketch(obj):
                if short.startswith("InternalFace") and not region_clicked:
                    self._toggle((obj, short))
                return  # sketch lines: the shaded areas are the profiles
            if region_clicked:
                return
            # Fusion: the profiles lie in one plane, so with one picked, a click on a face
            # elsewhere (a vertex, a plane) says where the extrusion ends (Luca's request).
            # A face in a profile's plane is a profile pick, as before.
            if self.profiles and not getattr(self, "_one_pick", True):
                # One of several things a selection window took: with Select Through on
                # (Fusion's default) also faces hidden behind the one the person sees,
                # which comes first (selection_ui._shown_faces_first). Only a face in the
                # profiles' plane is a profile; a window never says where the extrusion
                # ends (wave 7, fix-6: the window round a box's top face ended the
                # extrusion at a hidden side face).
                if self._window_off_plane(obj, short, point):
                    return
            elif self.profiles and self._end_at(obj, short, point):
                return
            if profile_pick.is_glyph(obj):
                # An origin or construction plane the extrusion cannot end on: the click
                # was meant for the face behind its square (the book's rocket: the offset
                # plane's square took the clicks meant for the face behind it).
                found = self._behind_glyph()
                if found is None:
                    if not self.profiles:
                        self.message.setText(
                            tr("{object} is no profile. Click inside a sketch area or on a flat face "
                            "(hide the plane if it is in the way).", object=obj.Label)
                        )
                    return
                obj, short, point = found
                if self.profiles and self._end_at(obj, short, point):
                    return
            if short.startswith("Edge"):
                # A small face in a fitted view (the rocket's top, 10 pixels wide) is mostly
                # edge under the mouse: an edge with one flat face toward the viewer is a
                # click on that face.
                if not getattr(self, "_one_pick", True):
                    return  # one of the edges a selection window took along with a face
                face = self._face_at_edge(obj, short)
                if face is None:
                    if not self.profiles:
                        self.message.setText(
                            tr("That is an edge. Click inside a flat face or a sketch area "
                            "(zoom in when the face is small).")
                        )
                    return
                short = face
            if not short.startswith("Face"):
                return
            ref = self._base_face(obj, short)
            if ref is None and self._ours(obj):
                # A face of the part that the preview changed (a Join next to it): where it
                # was clicked it is still that face of the part.
                ref = extrude_to_face.base_face_at(self._base_feature(), point)
            if ref is None:
                picked = self._picked_face_moved(obj, short, point)
                if picked is not None:
                    self._toggle(picked)  # the end of the preview: the face it came from
                    return
                self.message.setText(tr("That face belongs to this extrude itself."))
                return
            face = ref[0].Shape.getElement(ref[1])
            if face.Surface.TypeId != "Part::GeomPlane":
                self.message.setText(tr("Only flat faces can be extruded. Pick a flat face."))
                return
            self._toggle(ref)
            return
        ref = self._object_ref(obj, short)
        if ref is None:
            return
        self.options[self.active] = ref
        self.fields[self.active].set_text(_ref_text(ref))
        self.activate("profiles")
        self._changed()

    def _behind_glyph(self):
        """(object, element, point) of the face behind the origin / construction plane or
        axis that took the last click; None when there is none."""
        try:
            gl = taskui.view_widget()
            view = self._view()
            if gl is None or view is None or self._mouse is None:
                return None
            pixel = profile_pick.coin_pixel(gl, self._mouse)
            return profile_pick.behind_glyphs(
                view,
                pixel,
                lambda obj, short: short.startswith("Face") and not extrude.is_sketch(obj),
            )
        except Exception as exc:
            warn("extrude pick: %s" % exc)
            return None

    def _face_at_edge(self, obj, short):
        """ "FaceN": the one flat face next to the edge `short` of `obj` that looks toward
        the viewer; None when there is none or more than one (a box's edge between two
        faces one sees: which was meant cannot be told)."""
        try:
            shape = obj.Shape
            edge = shape.getElement(short)
            toward = self._view().getViewDirection()
            body = extrude.owner_body(obj)
            if body is not None and body is not obj:
                toward = body.getGlobalPlacement().Rotation.inverted().multVec(toward)
            found = []
            for i, face in enumerate(shape.Faces, start=1):
                if face.Surface.TypeId != "Part::GeomPlane":
                    continue
                if not any(e.isSame(edge) for e in face.Edges):
                    continue
                if extrude.face_normal(face).dot(toward) < -1e-6:
                    found.append("Face%d" % i)
            return found[0] if len(found) == 1 else None
        except Exception:
            return None

    def _object_ref(self, obj, short):
        """A pick for Start / To Object: a plane, a face or a whole body."""
        if obj.TypeId in extrude.PLANE_TYPES:
            return (obj, "")
        if short.startswith("Vertex") and self.active != "start_object":
            # Fusion's To Object takes a vertex: a corner, a sketch point, a 3D line's end
            if self._ours(obj) and not self._base_has_vertex(obj, short):
                self.message.setText(tr("That corner belongs to this extrude itself."))
                return None
            return (obj, short)
        if extrude.is_sketch(obj):
            self.message.setText(tr("Pick a face, a plane, a point or a body."))
            return None
        if short.startswith("Face"):
            ref = self._base_face(obj, short)
            if ref is None:
                self.message.setText(tr("That face belongs to this extrude itself."))
                return None
            if self.active == "start_object":
                face = ref[0].Shape.getElement(ref[1])
                if face.Surface.TypeId != "Part::GeomPlane":
                    self.message.setText(tr("The extrude can start from a flat face or a plane."))
                    return None
            return ref
        if self.active == "start_object":
            self.message.setText(tr("Pick a flat face or a plane to start from."))
            return None
        body = extrude.owner_body(obj)
        if short == "" and body is not None:
            if body is extrude.owner_body(self.target) or body is self._source_body():
                self.message.setText(tr("Pick a face of this body, a plane, or another body."))
                return None
            return (body.Tip, "") if body.Tip is not None else None
        self.message.setText(tr("Pick a face, a plane, a point or a body."))
        return None

    def _base_face(self, obj, short):
        """(feature, "FaceN") as it was before this extrude: a face clicked on the preview
        is looked up on the part before the extrude. None if only the extrude has it."""
        if extrude_bodies.is_follower(obj):
            return self._follower_face(obj, short)
        base = self._base_feature()
        body = extrude.owner_body(obj)
        ours = self.target is not None and (obj is self.target or extrude.is_helper(obj))
        later = base is not None and body is extrude.owner_body(base) and obj is not base
        if not ours and not later:
            return (obj, short)
        face = profile_pick.global_face(obj, short)
        if face is None or base is None:
            return None
        name = profile_pick.face_name_in(base, face)
        return (base, name) if name else None

    def _picked_face_moved(self, obj, short, clicked=None):
        """The picked profile (a face or a sketch area) whose extruded end was clicked: the
        preview covers the profile, so clicking "it" again lands on the end of the preview
        (Fusion's preview cannot be picked; the click goes to the profile). `clicked`: the
        point clicked on that face (else a point inside it): an end that merged with a face
        of the part (a Join flush with it) is the profile's only where it covers it."""
        face = profile_pick.global_face(obj, short)
        if face is None or face.Surface.TypeId != "Part::GeomPlane":
            return None
        normal = extrude.face_normal(face)
        point = extrude.interior_point(face)
        if clicked is not None:
            on_face = App.Vector(clicked)
            on_face = on_face - normal * (on_face - point).dot(normal)  # onto the plane
            point = on_face
        for ref in self.profiles:
            try:
                starts = extrude.global_faces([ref])
            except Exception:
                continue
            for start in starts:
                axis = extrude.face_normal(start)
                if abs(abs(normal.dot(axis)) - 1.0) > 1e-6:
                    continue
                shift = (point - start.CenterOfMass).dot(axis)
                if abs(shift) < 1e-6:
                    continue
                if profile_pick.inside(start, point - axis * shift):
                    return ref
        return None

    # -- a click on a face elsewhere: the extrusion ends there ---------------------------------
    # Luca: "when extruding, clicking on a face should bring that extrusion to the same height
    # as that face". Fusion's profiles lie in one plane, so once one is picked a click on a
    # face out of that plane is no profile: a flat face parallel to the profile (or a vertex,
    # or a parallel plane) sets the distance to the exact number that ends the extrusion
    # there, Extent staying Distance (Fusion: not parametric); a curved or tilted face is To
    # Object with that face. Dragging an arrow over a parallel face or a vertex snaps to it.
    # The rules and words are in extrude_to_face_core.py (parity/extrude-presspull.md).
    def _end_at(self, obj, short, point=None):
        """A click with a profile picked: True when it set where the extrusion ends (or said
        why it cannot end there); False when it is a profile pick as before (a face in a
        profile's plane, the preview's own end) or nothing at all (an edge, a body)."""
        if time.time() - getattr(self, "_released_at", 0.0) < RELEASE_IS_NO_CLICK:
            # A selection made by the release of an arrow drag over a face is no click: the
            # drag itself already snapped (or not) to what was under the mouse.
            return True
        try:
            found = self._end_target(obj, short, point)
        except extrude.ExtrudeError:
            return False
        if found is None:
            return False
        target, level, kind, what, ref = found
        decision = to_face.plan(kind, level, self.options, what)
        action = decision["action"]
        if action == "refuse":
            self.message.setText("⚠ " + decision["message"])
            return True
        if action == "distance":
            self._end_distance(decision["key"], decision["value"], decision["note"])
        else:
            self._end_object(decision["side"], ref, decision["note"])
        return True

    def _window_off_plane(self, obj, short, point=None):
        """True for a face, plane or point a selection window brought that lies off the
        picked profiles' plane (a click there would say where the extrusion ends): it is
        no profile, and a window sets no end."""
        try:
            return self._end_target(obj, short, point) is not None
        except extrude.ExtrudeError:
            return False

    def _ours(self, obj):
        """True for the extrude's own preview (its feature, helpers and followers)."""
        if extrude_bodies.is_follower(obj) or extrude.is_helper(obj):
            return True
        return self.target is not None and obj is self.target

    def _end_target(self, obj, short, point=None):
        """(target, level, kind, what, reference) for something clicked or under the mouse
        once a profile is picked, or None when the extrusion is not to end there: a face or
        point in a profile's plane (a profile pick, as before), the preview's own faces and
        corners, an edge, a body, a sketch. `level` is the target's signed height from where
        the extrusion starts, along the profile's normal (extrude_to_face_core.plan)."""
        if obj is None or extrude.is_sketch(obj) or text.is_text(obj):
            return None
        if obj.TypeId in extrude.PLANE_TYPES:
            ref = (obj, "")
        elif short.startswith("Face"):
            ref = self._base_face(obj, short)
            if ref is None and self._ours(obj):
                # A face of the preview that merged with the part's (a Join flush with it):
                # where it was clicked, it is still that face of the part.
                ref = extrude_to_face.base_face_at(self._base_feature(), point)
            if ref is None:
                return None
        elif short.startswith("Vertex"):
            if self._ours(obj) and not self._base_has_vertex(obj, short):
                return None  # a corner of the preview itself
            ref = (obj, short)
        else:
            return None
        target = extrude_to_face.target(ref[0], ref[1], point)
        if target is None:
            return None
        normal, first, levels = self._profile_frame()
        kind = to_face.kind_of(target["shape"], target["normal"], normal)
        here = to_face.height(target["point"], first, normal)
        if kind == "height" and to_face.in_profile_plane(here, levels):
            return None  # in a profile's plane: a profile pick (a face), or nothing
        level = here - self._start_level()
        return target, level, kind, to_face.what_of(target["shape"], kind), ref

    def _profile_frame(self):
        """(normal, a point inside the first profile, the height of each profile's plane),
        kept for the picked profiles: a dragged arrow asks at every step, and finding a point
        inside a ring-shaped profile takes a while."""
        key = tuple(extrude.key(p) for p in self.profiles)
        cached = getattr(self, "_frame_cache", None)
        if cached is not None and cached[0] == key:
            return cached[1]
        normal = extrude.profile_normal(self.profiles)
        first = extrude.profile_point(self.profiles)
        levels = []
        for profile in self.profiles:
            try:
                levels.append(to_face.height(extrude.profile_point([profile]), first, normal))
            except extrude.ExtrudeError:
                continue
        self._frame_cache = (key, (normal, first, levels))
        return normal, first, levels

    def _base_has_vertex(self, obj, short):
        """True when the vertex of the preview is also a corner of the part before it."""
        point = extrude_to_face.vertex_point(obj, short)
        base = self._base_feature()
        if point is None or base is None or base.Shape.isNull():
            return False
        shape = extrude._to_global(base.Shape, base)
        return any((App.Vector(v.Point) - point).Length < 1e-6 for v in shape.Vertexes)

    def _start_level(self):
        """Where the extrusion starts, above the profile's plane (a start offset or object)."""
        if self.options.get("start", "profile") == "profile":
            return 0.0
        try:
            return float(extrude.start_offset_of(self.profiles, self.options))
        except extrude.ExtrudeError:
            return 0.0

    def _end_distance(self, key, value, note):
        """Set a side's distance so the extrusion ends at the clicked face (the exact number,
        Extent Distance), the arrow with it, and say so in the dialog."""
        field = self.distance if key == "distance" else self.distance2
        combo = self.extent if key == "distance" else self.extent2
        self.drop_formula(key)
        new_extent = combo.currentData() != "distance"
        self._quiet = True
        try:
            if new_extent:
                _set_combo(combo, "distance")
            field.set_value(value)
        finally:
            self._quiet = False
        arrow = self.draggers.get(key)
        if arrow is not None and not _is_dragging(arrow):
            arrow.set_distance(self._arrow_value(value) if key == "distance" else value)
        self.note = (key, float(value), note)
        log("extrude: %s" % note)
        self._changed(new_geometry=new_extent)
        self.info.setText(note)  # at once; show_status says it again after the rebuild

    def _end_object(self, side, ref, note):
        """End a side on the clicked face with Fusion's To Object (a curved or tilted face, or
        a new object for a side that is To Object already)."""
        suffix = "" if side == 1 else "2"
        combo = self.extent if side == 1 else self.extent2
        self._quiet = True
        try:
            _set_combo(combo, "to_object")
        finally:
            self._quiet = False
        self.options["extent_object" + suffix] = ref
        self.fields["extent_object" + suffix].set_text(_ref_text(ref))
        self.note = ("extent_object" + suffix, ref, note)
        log("extrude: %s" % note)
        self._changed(new_geometry=True)
        self.info.setText(note)

    def _note_text(self):
        """What the last click on a face did, while it still holds (a value typed or dragged
        since, or another extent chosen, drops it)."""
        note = self.note
        if not note:
            return ""
        key, value, words = note
        side_two = key in ("distance2", "extent_object2")
        extent = self.options.get("extent2" if side_two else "extent")
        if side_two and self.options.get("direction") != "two_sides":
            holds = False
        elif key in ("distance", "distance2"):
            holds = extent == "distance" and abs(float(self.options.get(key, 0.0)) - value) < 1e-9
        else:
            have = self.options.get(key)
            holds = (
                extent == "to_object"
                and have is not None
                and extrude.key(have) == extrude.key(value)
            )
        if not holds:
            self.note = None
            return ""
        return words

    # -- a dragged arrow snaps to a face or point under the mouse --------------------------------
    def _drag_snap(self, key):
        """(dialog value, words) the arrow `key` snaps to while it is dragged with the mouse
        over a flat face parallel to the profile or a vertex (Fusion), or None. The face (or
        point) shows marked while the button is held; letting go there keeps the value. A
        press on the arrow let go without moving it is no drag: it snaps to nothing."""
        arrow = self.draggers.get(key)
        held = arrow is not None and arrow.box_active()
        letting_go = arrow is not None and not held and getattr(arrow, "_was_active", False)
        moved = getattr(self, "_drag_moved", None)
        if moved is None:
            moved = self._drag_moved = set()
        if letting_go:
            # The release runs the arrow's on_drag and on_release in one go: one answer.
            cached = getattr(self, "_release_snap", None)
            if cached is not None and cached[0] == key and time.time() - cached[1] < 0.1:
                return cached[2]
            self._released_at = time.time()
            was_moved = key in moved
            moved.discard(key)
            result = self._snap_now(key, held=False) if was_moved else None
            self._clear_snap_mark()
            self._release_snap = (key, time.time(), result)
            return result
        if not held:
            self._clear_snap_mark()
            return None
        moved.add(key)
        return self._snap_now(key, held=True)

    def _snap_now(self, key, held):
        # (Ctrl held: the arrow goes free, as the angle handles do)
        if self._mouse is None or not self.profiles or protractor.ctrl_held():
            self._clear_snap_mark()
            return None
        try:
            found = self._snap_under_mouse(key)
        except extrude.ExtrudeError:
            found = None  # (the profile is being changed: no height to snap to now)
        except Exception as exc:
            warn("extrude snap: %s" % exc)
            found = None
        if found is None:
            self._clear_snap_mark()
            return None
        value, words, mark_key, mark = found
        if held:
            self._show_snap_mark(mark_key, mark)
        return value, words

    def _snap_under_mouse(self, key):
        # The look under the mouse runs after the event (the arrow's poll): a VR pointer
        # event's position means something only with the camera it was seen with.
        with pointer.looking_as(getattr(self, "_mouse_spot", None)):
            return self._snap_under(key)

    def _snap_under(self, key):
        gl = taskui.view_widget()
        view = self._view()
        if gl is None or view is None:
            return None
        ratio = gl.devicePixelRatioF() or 1.0
        pixel = (self._mouse.x() * ratio, (gl.height() - self._mouse.y()) * ratio)
        try:
            near = view.getPoint(int(pixel[0]), int(pixel[1]))
            scale = taskui.mm_per_pixel(view, near)
        except Exception:
            scale = 0.1
        hits = extrude_to_face.hits_at(view, pixel, scale, sketches=True)
        # At the front-most spot, a corner first (Fusion snaps to points too), then an edge,
        # else the face.
        near = drag_snap.nearer(view, pixel)
        for obj, short, point in drag_snap.ordered(hits):
            if short.startswith("Edge") or extrude.is_sketch(obj):
                found = self._snap_line(obj, short, point, near)
            else:
                found = self._snap_end(obj, short, point)
            if found is None:
                continue
            level, what, ref, mark = found
            direction = self.direction.currentData()
            measurement = self.measurement.currentData()
            value = to_face.drag_value(key, level, direction, measurement)
            if value is None:
                continue
            words = to_face.snap_note(key, value, direction, measurement, what)
            mark = drag_snap.mark_shape(what, mark, scale)
            return value, words, (extrude.key(ref), round(value, 6)), mark
        return None

    def _snap_end(self, obj, short, point):
        """(level, what, reference, thing to mark) of a parallel face or a corner, or None."""
        found = self._end_target(obj, short, point)
        if found is None:
            return None
        target, level, kind, what, ref = found
        if kind != "height" or target["shape"] not in ("flat", "vertex"):
            return None  # only a parallel face or a point gives the arrow a height
        thing = target["point"] if target["shape"] == "vertex" else target["shape_obj"]
        return level, what, ref, thing

    def _snap_line(self, obj, short, point, near):
        """The same for an edge at one height, the middle of a slanted edge, or a point or
        line of a shown sketch (G-19). What lies in a profile's plane gives no height."""
        normal, first, levels = self._profile_frame()
        measure = drag_snap.Along(first, normal)
        if extrude.is_sketch(obj) or not self._ours(obj):
            found = drag_snap.level_of(obj, short, measure, near)
        else:  # the preview: only an edge the part had before it
            base = self._base_feature()
            if base is None or base.Shape.isNull():
                return None
            shape = extrude._to_global(base.Shape, base)
            edge = drag_snap.own_element(shape, obj, short, point)
            found = None if edge is None else drag_snap.shape_level(edge, short, measure, near)
        if found is None:
            return None
        here = drag_snap.core.clean(found[0])
        if to_face.in_profile_plane(here, levels):
            return None
        return here - self._start_level(), found[1], (obj, short), found[2]

    def _show_snap_mark(self, key, shape):
        if self.snap_mark is None:
            self.snap_mark = extrude_to_face.SnapHighlight(self._view())
        self.snap_mark.show(key, shape)

    def _clear_snap_mark(self):
        mark = getattr(self, "snap_mark", None)
        if mark is not None:
            mark.clear()

    def _source_body(self):
        if self.profiles:
            body = extrude.owner_body(self.profiles[0][0])
            if body is not None:
                return body
        return self.body

    def _base_feature(self):
        """The body's solid feature just before this extrude."""
        if self.target is not None:
            body = extrude.owner_body(self.target)
            if body is self._source_body():
                return self.target.BaseFeature
        body = self._source_body()
        if body is None:
            return None
        tip = body.Tip
        if tip is not None and tip is self.target:
            return tip.BaseFeature
        return tip

    def _toggle(self, ref):
        from . import extrude_pick_core

        ref = self._original(ref)
        if any(sub == "" and obj is ref[0] for obj, sub in self.profiles):
            self.profiles = extrude.expand_whole(self.profiles)  # whole sketch -> its areas
        by_key = {extrude.key(p): p for p in self.profiles + [ref]}
        keys, self._auto_pieces = extrude_pick_core.toggled(
            [extrude.key(p) for p in self.profiles],
            extrude.key(ref),
            getattr(self, "_auto_pieces", ()),
        )
        self.profiles = [by_key[k] for k in keys]
        self._profiles_changed()

    def _original(self, ref):
        """A face of a linked copy of the active component: the same face of the original
        (instances.original); any other profile as it is."""
        from . import components, instances

        if not str(ref[1]).startswith("Face"):
            return ref
        found = instances.original(ref[0], ref[1], components.active_component(self.doc))
        if found[0] is ref[0]:
            return ref
        instances.tell_original(ref[0])
        return found

    def _refresh_profiles(self):
        """Show the picked profiles (field text, blue areas, highlighted faces)."""
        count = len(self.profiles)
        self.fields["profiles"].set_text(tr("{count} selected", count=count) if count else "")
        self.profile.setText(extrude.profile_label(self.profiles) if count else "")
        if self.picker is not None:
            self.picker.set_selected(
                [
                    extrude.key(p)
                    for p in self.profiles
                    if extrude.is_sketch(p[0]) or text.is_text(p[0])
                ]
            )
            self.picker.show_curves({extrude.key(p) for p in self.profiles if extrude.is_curve(p)})
            faces = []
            for obj, sub in self.profiles:
                if not extrude.is_sketch(obj) and not text.is_text(obj):
                    face = profile_pick.global_face(obj, sub)
                    if face is not None:
                        faces.append(face)
            self.picker.show_faces(faces)

    def _profiles_changed(self):
        if not self.editing:
            # A sketch on the Front plane used for the first time: plus is away from the
            # front from now on, like Fusion's (extrude.adopt_fusion_side).
            for obj in {id(o): o for o, _sub in self.profiles}.values():
                if extrude.adopt_fusion_side(obj, lead=self.target):
                    log("extrude: %s goes Fusion's way on the Front plane" % obj.Label)
        self._refresh_profiles()
        if not self.profiles:
            if not self.editing:
                if self.target is not None:
                    extrude.remove(self.target)
                    self.target = None
                    self.schedule()
                # The arrows (and their value boxes) go with the last profile, also before
                # any distance was given (no preview yet at 0).
                self._remove_draggers()
            why = self._why_nothing()
            self.message.setText(
                tr("Pick at least one profile.") if self.editing else "⚠ " + why if why else ""
            )
            self.error = tr("Pick at least one profile.") if self.editing else ""
            self.waiting = ""
            self.info.setText("")
            return
        try:
            extrude.check_profiles(self.profiles, thin=self.kind.currentData() == "thin")
        except extrude.ExtrudeError as exc:
            self.error = str(exc)
            self.message.setText("⚠ " + self.error)
            return
        self._changed(new_geometry=True)

    # -- changes ----------------------------------------------------------------------------
    def _typed(self, *_):
        if not self._quiet:
            self._changed()

    def _offset_typed(self, *_):
        if not self._quiet:
            self._changed(new_geometry=True)  # the arrows start at the new offset

    def _distance_typed(self, value):
        if self._quiet:
            return
        arrow = self.draggers.get("distance")
        if arrow is not None:
            arrow.set_distance(self._arrow_value(value))
        self._changed()

    def _distance2_typed(self, value):
        if self._quiet:
            return
        arrow = self.draggers.get("distance2")
        if arrow is not None:
            arrow.set_distance(value)
        self._changed()

    def _taper_typed(self, value):
        if self._quiet:
            return
        disc = self.draggers.get("taper")
        if disc is not None:
            disc.set_angle(value)
        self._changed()

    def _flipped(self, *_):
        self._changed(new_geometry=True)

    def _operation_picked(self, _index):
        self.user_picked_operation = True
        self._changed()

    def _lowest_distance(self):
        """Symmetric goes the same way out on both sides, so less than 0 means nothing there:
        the arrow stops at the profile (it used to count up again behind it)."""
        return 0.0 if self.direction.currentData() == "symmetric" else None

    def _arrow_value(self, distance):
        """Where the arrow sits for a distance: Symmetric's stands at the size in front of the
        profile (also of a distance typed below 0), and its whole length is split."""
        if self.direction.currentData() != "symmetric":
            return distance
        return abs(distance) / 2.0 if self.measurement.currentData() == "whole" else abs(distance)

    def _again(self, key, value, released):
        """True when an arrow is let go at the value of its last drag step: that step
        rebuilt it (or its rebuild runs now, taskui.handle_released); rebuilding it again
        froze a heavy part a second time (review finding DRAFT-2-F6)."""
        last = self.__dict__.setdefault("_drag_last", {})
        raw = round(float(value), 6)
        again = released and last.get(key) == raw
        last[key] = None if released else raw
        return again

    def _dragged(self, value, released=False):
        again = self._again("distance", value, released)
        self.drop_formula("distance")
        snap = self._drag_snap("distance")  # over a parallel face or a point: its height
        if snap is not None and value <= 0.0 and self._lowest_distance() is not None:
            snap = None  # (at its stop the arrow takes no height from behind the profile)
            self._clear_snap_mark()
        if snap is not None:
            value = snap[0]
        else:
            value = design_units.dragged(value, self.doc)
            if self.direction.currentData() == "symmetric":
                value = max(value, 0.0)
                if self.measurement.currentData() == "whole":
                    value *= 2.0
        if self._snapped("distance", self.distance, value, snap) and not again:
            self._changed(live=True)
        elif again and not self._timer.isActive():
            self.show_status()  # let go: what is said once the arrow is let go (a limit)
        self._show_note()

    def _dragged2(self, value, released=False):
        again = self._again("distance2", value, released)
        self.drop_formula("distance2")
        snap = self._drag_snap("distance2")
        value = (
            snap[0] if snap is not None else design_units.dragged(value, self.doc)
        )  # (below 0: side one's way)
        if self._snapped("distance2", self.distance2, value, snap) and not again:
            self._changed(live=True)
        elif again and not self._timer.isActive():
            self.show_status()  # let go: what is said once the arrow is let go (a limit)
        self._show_note()

    def _show_note(self):
        """The words of a snap at once (show_status says them again after the rebuild,
        which takes a while on a detailed part or when the extrude turns into a cut)."""
        if not getattr(self, "waiting", ""):
            self.info.setText(self._note_text())

    def _snapped(self, key, field, value, snap):
        """Put a dragged value into its field. A snap's words show while it holds, and once
        the arrow is let go on a face it is put where the extrusion ends (while the button
        is held it follows the mouse: Coin's own drag). False when nothing changed (the
        mouse moving on over the face it snapped to: no preview to rebuild)."""
        arrow = self.draggers.get(key)
        held = arrow is not None and arrow.box_active()
        same = abs(field.value() - value) < 1e-12
        self._quiet = True
        try:
            field.set_value(value)
        finally:
            self._quiet = False
        if snap is not None:
            self.note = (key, float(value), snap[1])
            if arrow is not None and not held:
                arrow.set_distance(self._arrow_value(value) if key == "distance" else value)
                log("extrude: %s" % snap[1])
        return not (same and held and snap is not None)

    def _offset_dragged(self, value):
        self.drop_formula("start_offset")
        self._quiet = True
        try:
            self.start_offset.set_value(design_units.dragged(value, self.doc))
        finally:
            self._quiet = False
        self._changed()

    def _offset_released(self, value):
        self._offset_dragged(value)
        self._changed(new_geometry=True)

    def _taper_dragged(self, value):
        self.drop_formula("taper")
        value = max(-60.0, min(60.0, round(value, 1)))
        self._limit_source["taper"] = "dragged"
        self._quiet = True
        try:
            self.taper.set_value(value)
        finally:
            self._quiet = False
        self._changed(live=True)

    def _proposal(self):
        """The operation shown until the person picks one (parity/extrude-presspull.md, "The
        Operation rule"; extrude_bodies_core.auto_operation). Once the person picked an
        operation in the list it never changes by itself. Asked in steps
        (proposed_operation.py), and with it which bodies the operation changes: the preview
        needs them (_bodies_for_build). None: nothing to propose."""
        wanted = None
        if not self.profiles:
            return None
        if not self.user_picked_operation:
            wanted = yield from self._auto_operation()
        operation = wanted or self.options.get("operation")
        if operation in ("join", "cut", "intersect") and self._build_options() is not None:
            way = self._in_the_way()
            if way is not None:
                yield from way.asking(1 if operation == "join" else 0)
        return wanted

    def _auto_operation(self):
        try:
            # What the preview builds (Two Sides with side one still at 0: side two alone).
            options = extrude.options_with_defaults(self._build_options() or self.options)
            key = self._way_signature()
        except Exception:
            return None
        cached = getattr(self, "_auto_cache", None)
        if cached is not None and cached[0] == key:
            return cached[1]
        inside, direct = self._auto_scope()
        into, on = yield from self._start_state_in_steps(options)
        way = self._in_the_way()
        if way is not None:
            for which in (2, 1):
                yield from way.asking(which)
            overlaps, touches = bodies_core.scope(inside, direct, way[2], way[1])
        else:
            overlaps, touches = False, self._base_joinable()
        # Pushed into the part of another component: a Cut too, with that part under
        # Bodies to Cut (Fusion: "mostly inside another visible body")
        others = False
        if way is not None and not into and inside is not None:
            yield from way.asking(0)
            reached = [n for n in way[0] if n not in inside]
            others = bool(reached) and bool(
                (
                    yield from extrude_bodies.inside_others_in_steps(
                        self.profiles, options, lead=self.target, own=inside, names=reached
                    )
                )
            )
        wanted = bodies_core.auto_operation(
            into, touches, starts_on=on, overlaps=overlaps, inside_others=others
        )
        self._auto_cache = (key, wanted)
        # A Cut because the extrusion reaches into a body further on (it does not start
        # in one): a drag on the same side keeps it (_live_operation).
        self._auto_reach = (
            self._way_signature(side_only=True) if wanted == "cut" and not into else None
        )
        return wanted

    def _made_of(self):
        """What the question is asked for (proposed_operation.py)."""
        picked = self.options.get("operation") if self.user_picked_operation else None
        return self._way_signature(), frozenset(self._zero_sides()), picked

    def _proposed(self, wanted):
        if wanted is not None:
            self._show_operation(wanted)

    def _auto_scope(self):
        """The bodies that decide the automatic operation (extrude_bodies.auto_scope), read
        once: the active component does not change while the dialog is open."""
        found = getattr(self, "_scope", None)
        if found is None:
            found = self._scope = extrude_bodies.auto_scope(self.doc)
        return found

    def _show_operation(self, wanted):
        if wanted != self.options["operation"]:
            self.options["operation"] = wanted
            self._quiet = True
            try:
                _set_combo(self.operation, wanted)
            finally:
                self._quiet = False

    def _changed(self, new_geometry=False, live=False):
        """Something changed: rebuild the preview shortly (coalesces drags). `live`: a handle
        dragged: the live picture shows it at once and the exact extrusion waits for the
        mouse to rest (when there is a picture for these options)."""
        self._update_visibility()
        self._collect()
        # Fusion: choosing "To Object" or "Start: Object" makes that selection box active.
        for name, wanted in (
            ("start_object", self.options["start"] == "object"),
            ("extent_object", self.options["extent"] == "to_object"),
            (
                "extent_object2",
                self.options["direction"] == "two_sides" and self.options["extent2"] == "to_object",
            ),
        ):
            if wanted and self.options.get(name) is None and self.active != name:
                self.activate(name)
                new_geometry = True
        # The automatic operation tests every body in the way: it is decided when the
        # preview is rebuilt (60 ms after the last change), so the digits of a typed
        # value and the mouse moves of a drag are not each waiting for it.
        self._propose_anew()
        self.dirty = True
        if new_geometry:
            self._geometry_changed = True
        if live and not new_geometry:
            self._live_operation()
        if live and not new_geometry and self.live_show():
            self._hide_cut_view()
            if self.picker is not None:
                try:  # a cut: the picked profile's blue faded, as under the still red
                    self.picker.dim_picked(self.options.get("operation") == "cut")
                except Exception as exc:
                    warn("extrude: %s" % exc)
            self.schedule(settle=True)
            return
        self.schedule()

    def _live_operation(self):
        """While an arrow is dragged: the automatic Cut at once. Its quick test depends only
        on which way the extrusion goes (cached per side), so the live picture turns into
        the red of a cut as soon as the arrow goes into the part; it stayed a Join, hidden
        inside the part, until the mouse rested (Luca, 2026-11-10: "i have to stop dragging
        for fission to catch up for me to see the live view"). Join or New Body, and a Cut
        that only reaches a body further on, are told apart when the mouse rests
        (_proposal), as before."""
        if self.user_picked_operation or not self.profiles:
            return
        try:
            options = extrude.options_with_defaults(self._build_options() or self.options)
            into = self._starts_inside(options)
            side = self._way_signature(side_only=True)
        except Exception:
            return
        current = self.options.get("operation")
        if into:
            wanted = "cut"
        elif current == "cut":
            if getattr(self, "_auto_reach", None) == side:
                return  # it reached into a body on this side when the mouse last rested
            way = self._way
            _inside, direct = self._auto_scope()
            if way is not None:
                touches = bodies_core.scope(None, direct, [], way[1])[1]
            else:
                touches = self._base_joinable()
            wanted = "join" if touches else "new_body"
        else:
            return
        self._show_operation(wanted)

    # -- the live picture (live_shapes.ExtrudePicture) --------------------------------------------
    def _live_options(self):
        """The options the preview is built with, when the picture can show them (distances;
        a thin wall the same on both sides; no taper on a thin wall along open curves, which
        leans sideways instead of growing), else None. What the picture cannot show exactly
        for some values (a taper on an outline with a sharp corner at a curve, past where a
        piece of it shrinks to nothing) it says itself (live_shapes.ExtrudePicture.fits).
        Until 0.1.0-beta.4.5.0 a negative taper had no picture and a positive one was drawn
        narrowing (Luca, 2026-12-17: "The live view of dragging the angle on an extrude is
        reversed to the actual end product")."""
        if not self.profiles or self._closed:
            return None
        if self.formula_error:
            return None
        built = self._build_options()
        if built is None:
            return None
        o = extrude.options_with_defaults(built)
        two = o["direction"] == "two_sides"
        if o["extent"] != "distance" or (two and o["extent2"] != "distance"):
            return None
        if o["thin"] and two:
            first = (o["wall_location"], float(o["wall_thickness"]))
            if first != (o["wall_location2"], float(o["wall_thickness2"])):
                return None  # (the picture draws side one's wall on both sides)
        tapers = [float(o["taper"])] + ([float(o["taper2"])] if two else [])
        if o["thin"] and any(abs(t) > 1e-12 for t in tapers):
            if any(extrude.is_curve(p) for p in extrude.normalize(self.profiles)):
                return None
        if o["start"] == "object" and not o.get("start_object"):
            return None
        if extrude.side_two_within(o):
            return None  # (both sides go the same way: the extrusion itself follows)
        return o

    def live_key(self):
        o = self._live_options()
        if o is None:
            return None
        profiles = extrude.normalize(self.profiles)
        sign = extrude._sign1(profiles, o)
        key = value_limits.make_key(
            "extrude-live",
            [(obj.Name, sub, obj.Shape) for obj, sub in profiles],
            o["direction"],
            sign,
            bool(o["thin"]),
            [o.get(k) for k in ("wall_location", "wall_thickness")],
            o["operation"] == "cut",
            extrude.hole_mode(o),
        )
        if self._live_merges(o) and self._live_pieces(key, profiles, o) > 1:
            key = key + ("merged",)  # (live_make: profiles that touch, as one outline)
        return key

    @staticmethod
    def _live_merges(o):
        """True when profiles that touch are tapered as one outline (extrude.tapers_as_one):
        a taper, no thin wall."""
        if o["thin"]:
            return False
        tapers = [o["taper"]] + ([o["taper2"]] if o["direction"] == "two_sides" else [])
        return any(abs(float(t)) > 1e-12 for t in tapers)

    def _live_pieces(self, key, profiles, o):
        """How many faces the profile has (kept per key: asked on every mouse move)."""
        kept = self.__dict__.get("_live_pieces_of")
        if kept is None or kept[0] != key:
            kept = self._live_pieces_of = (key, len(extrude.section_faces(profiles, o)))
        return kept[1]

    def live_make(self):
        o = self._live_options()
        return [live_shapes.extrude_picture(self.profiles, o, self._live_merges(o))[0]]

    def live_values(self):
        o = self._live_options()
        if o is None:
            return {}
        return live_shapes.extrude_picture_values(self.profiles, o)

    def live_hide_objects(self):
        return [self.target] if self.target is not None else []

    def live_ghost_objects(self):
        if self.options.get("operation") == "cut":
            return []  # (a cut: the part as it is, its red over it: live_solid_objects)
        base = getattr(self.target, "BaseFeature", None) if self.target is not None else None
        return [base] if base is not None else []

    def live_solid_objects(self):
        if self.options.get("operation") != "cut":
            return []
        base = getattr(self.target, "BaseFeature", None) if self.target is not None else None
        return [base] if base is not None else []

    def live_colors(self):
        if self.options.get("operation") == "cut":
            return live_shapes.CUT_COLOR, live_shapes.CUT_LINE
        if self.target is not None:
            return live_shapes.colors(self.target)
        return None, None

    def _hide_cut_view(self):
        if self.cut_view is not None:
            try:
                self.cut_view.clear()  # the red of the last exact value: back with the next
            except Exception:
                pass

    def _recompute(self):
        """Apply the dialog's values to the document and rebuild the preview; the live
        picture goes (the exact extrusion is there, or the value was refused)."""
        if self.dirty and not self._closed and not getattr(self, "_rebuilding", False):
            if self._proposal_waits():
                return  # (it comes back in the next turn; the live picture stays until then)
        try:
            self._recompute_exact()
        finally:
            if self._others is None:  # (else the design is computed in a later turn: the picture stays until then)
                self.live_hide()
                if not self._closed:
                    self.live_soon()

    def _recompute_exact(self):
        if self._closed:
            return  # a change that arrived as the dialog closed
        if getattr(self, "_rebuilding", False):
            # FreeCAD lets the window work while it rebuilds a detailed part, so a change
            # (an arrow let go) can come in the middle: it is applied right after.
            self.schedule()
            return
        self._rebuilding = True
        try:
            if self.dirty:
                self.dirty = False
                self._apply()
            if self._others_wait():
                return
            preview.recompute(self.doc)
            if self._closed:
                return  # closed (Esc) while the part was rebuilt
            self._settle_limits()
            self._bodies_built()  # a cut that takes a whole body is known only now
            self.show_status()
            if self._geometry_changed or self._handles_moved():
                self._geometry_changed = False
                self._make_draggers()
        except Exception as exc:
            try:
                if not self._closed:
                    self.message.setText("⚠ %s" % str(exc))
            except RuntimeError:
                pass  # the dialog's widgets went with it
        finally:
            self._rebuilding = False
        self._update_cut_preview()

    # -- a distance of 0 -------------------------------------------------------------------
    def _zero_sides(self):
        """The sides whose distance is still 0: {1}, {2}, {1, 2} or an empty set."""
        options = self.options
        zero = set()
        if options["extent"] == "distance" and abs(float(options["distance"])) < 1e-6:
            zero.add(1)
        if (
            options["direction"] == "two_sides"
            and options["extent2"] == "distance"
            and abs(float(options["distance2"])) < 1e-6
        ):
            zero.add(2)
        return zero

    def _build_options(self):
        """The options the preview is built with, or None when there is nothing to build
        yet. A new extrude starts at 0 (Fusion): a side still at 0 is left out of the
        preview, so dragging one side of Two Sides already shows it. Editing an existing
        extrude builds what the dialog says (a 0 there is an error, the step stays)."""
        options = self.options
        zero = self._zero_sides()
        if not zero or self.editing:
            return options
        if options["direction"] != "two_sides" or zero == {1, 2}:
            return None
        if zero == {2}:
            return dict(options, direction="one_side")
        # Side one is at 0: side two alone, as a one-sided extrude the other way.
        alone = dict(
            options,
            direction="one_side",
            extent=options["extent2"],
            taper=options["taper2"],
            extent_object=options.get("extent_object2"),
            extend=options.get("extend2", ""),
            object_offset=options.get("object_offset2", 0.0),
            flip=False,
            wall_location=options["wall_location2"],
            wall_thickness=options["wall_thickness2"],
        )
        if options["extent2"] == "distance":
            alone["distance"] = -float(options["distance2"])
        elif options["extent2"] == "all":
            alone["distance"] = -1.0  # All keeps the side its distance is on
        return alone

    def _zero_message(self):
        if self._zero_sides() == {2}:
            return tr("The distance of side two must not be zero: drag its arrow or type a distance.")
        return tr("The distance must not be zero: drag the arrow or type a distance.")

    def _apply(self):
        if not self.profiles:
            return
        self._to_propose = True  # (also for a value held at its limit)
        self._propose()
        self.waiting = ""
        options = self._build_options()
        if options is None:
            # Nothing to show at 0: no preview (an old one would stay as if it were still
            # there), the arrows stay to be dragged, and the dialog says what to do.
            if self.target is not None and not self.editing:
                extrude.remove(self.target)
                self.target = None
            self.error = ""
            self.waiting = ZERO_HINT
            return
        try:
            before = self.target
            bodies_wanted = self._bodies_for_build()
            self.options["bodies"] = bodies_wanted
            if options is not self.options:
                options = dict(options, bodies=bodies_wanted)  # one side left out at 0
            # hide=False: the profile's sketch stays in view until OK (Fusion; Luca R6).
            self.target = extrude.build(self.profiles, options, feature=self.target, hide=False)
            self._bodies_built()
            self.error = ""
            if before is None or self.target is not before:
                self._geometry_changed = True
        except extrude.NeedsPick as exc:
            # A selection box waits for its click: the last preview stays, no warning.
            self.error = self.waiting = str(exc)
        except extrude.ExtrudeError as exc:
            self.error = str(exc)
        except Exception as exc:
            self.error = tr("This extrude cannot be built: {error}", error=str(exc))
        if (
            self.error
            and not self.user_picked_operation
            and self.options["operation"] != self._feature_operation()
        ):
            # Show the operation that is really in place. Never over the person's own
            # choice: that stays as picked, with the reason it cannot be built beside it
            # (an edit to Cut that failed showed Join again and OK then kept the Join:
            # the book report's Hot End flats).
            self._show_operation(self._feature_operation())

    def _feature_operation(self):
        if self.target is None:
            return self.options["operation"]
        try:
            return extrude.read(self.target)[1]["operation"]
        except Exception:
            return self.options["operation"]

    def picks_sketch_areas(self):
        """Sketch areas (profiles) can be clicked while the Profiles box takes the clicks; otherwise
        a click goes through them to what is behind (sketch_area_pick)."""
        return not self._closed and self.active == "profiles"

    def feature(self):
        return self.target

    def show_status(self):
        self._show_status()
        try:
            text = self.message.text()
            if text.startswith("⚠ ") and not self.formula_error and not self._arrow_held():
                # A formula, or a value that stopped fitting because another one changed (the
                # distance dragged under a taper) is not held: say the limit. Not on every step
                # of a drag (each distance has its own limit): once the arrow is let go.
                said = text.replace("⚠ ", "", 1)
                hinted = self.limit_hint(said)
                if hinted != said:
                    self.message.setText("⚠ " + hinted)
            value_limits.show_note(self.limit_label, "" if text else self.limits.note)
            self.limit_ok_state()  # OK greyed while a refusal no value can cure stays
        except Exception as exc:
            warn("extrude note: %s" % exc)

    def _arrow_held(self):
        """True while an arrow or disc of the dialog is being dragged."""
        for dragger in list(self.draggers.values()):
            try:
                held = dragger.dragging if hasattr(dragger, "dragging") else dragger.box_active
                if held():  # box_active of an arrow is also True while the pointer is over it
                    return True
            except Exception:
                pass
        return False

    def _show_status(self):
        self._update_bodies_row()
        waiting = getattr(self, "waiting", "")
        self.info.setText(waiting or self._note_text())
        if self.formula_error:
            self.message.setText("⚠ " + self.formula_error)
            return
        if waiting:
            self.message.setText("")
            return
        if self.error:
            self.message.setText("⚠ " + self.error)
            return
        text = _plain(preview.failure(self.target)) or self._followers_failure()
        text = text or self._bodies_problem
        if not text and not self.profiles and not self.editing:
            text = self._why_nothing()  # (a distance typed first does not close the gap)
        self.message.setText("⚠ " + text if text else "")

    # -- several bodies: the "Bodies to Cut" row (R8) ------------------------------------------
    # Fusion's Extrude acts on every body in its way and lists them in the dialog; a click on
    # a body (with the row active) leaves it out or takes it back. The document side is
    # extrude_bodies.py, the wording and rules extrude_bodies_core.py.
    def _init_bodies(self):
        self._excluded = set()  # (excluded)
        self._saved = None  # editing (extrude_bodies.Saved): what the extrude left out, not worked out yet
        self._listed = None  # the bodies told when the row was drawn last (Saved.listed)
        self._stored_bodies = None  # editing: the names the extrude was saved with
        self._way = None  # extrude_bodies.Names (bodies it cuts through, touches, overlaps), or None
        self._way_key = None
        self._way_cost = 0.0  # seconds it took to get to the last _way (and _way.spent since)
        self._way_side = None  # _way_signature(side_only=True) of that test
        self._auto_cache = None  # (signature, automatic operation) of the last decision
        self._auto_reach = None  # the side on which the automatic Cut reached into a body
        self._scope = None  # (bodies inside, bodies of) the active component: _auto_scope
        self._inside_cache = None  # (signature by side, starts inside a body) of the last test
        self._sync_paused = False
        self._bodies_problem = ""  # e.g. a cut that goes through no body (OK refused)
        self._hidden_left_out = []  # hidden bodies in the way, no shown one (names)
        self._hidden_cache = (None, [])  # (_way_key, names) of the last hidden_reached

    @property
    def excluded(self):
        """The names of the bodies in the way that the person clicked away."""
        if self._saved is not None:
            saved, self._saved = self._saved, None
            try:
                self._excluded = saved.left_out()
            except Exception as exc:
                warn("extrude bodies left out: %s" % exc)
        return self._excluded

    @excluded.setter
    def excluded(self, names):
        self._saved = None
        self._excluded = set(names)

    def _read_bodies(self, read):
        stored = read.pop("bodies", None)
        if stored is not None:
            self._stored_bodies = [b.Name for b in stored]
        else:
            # Made before extrudes acted on several bodies: it acts on its own body only.
            body = extrude.owner_body(self.target) if self.target is not None else None
            self._stored_bodies = [body.Name] if body is not None else None

    def _build_bodies_row(self, form):
        self.fields["bodies"] = SelectionField(self, "bodies", tr("No bodies"))
        self.fields["bodies"].button.setToolTip(
            tr("The bodies this extrude changes. Click here, then click a body in the view to "
            "leave it out or take it back.")
        )
        self.bodies_label = QtWidgets.QLabel(bodies_core.row_label("cut"))
        form.addRow(self.bodies_label, self.fields["bodies"].widget)
        self.bodies_names = QtWidgets.QLabel("")  # which bodies, by name
        self.bodies_names.setWordWrap(True)
        form.addRow(self.bodies_names)
        # Fusion's Objects To Cut list: one check box for each body in the way; clearing
        # one leaves that body out (what a click on the body does with the row active)
        self.bodies_checks = QtWidgets.QWidget()
        self.bodies_checks.setObjectName("Fission180ExtrudeBodies")
        layout = QtWidgets.QVBoxLayout(self.bodies_checks)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self._body_checks = {}  # body name -> its check box
        self._body_checks_shown = None
        form.addRow(self.bodies_checks)

    def _way_signature(self, side_only=False):
        """What the extrusion's solid depends on (the cache key of the bodies in its way).
        side_only: the distances by their sign only (where the extrusion starts and which
        way it goes, all the automatic Cut test needs)."""
        keys = (
            "start",
            "start_offset",
            "direction",
            "extent",
            "distance",
            "extent2",
            "distance2",
            "taper",
            "taper2",
            "measurement",
            "flip",
            "thin",
            "wall_location",
            "wall_thickness",
            "wall_location2",
            "wall_thickness2",
            "extend",
            "extend2",
            "object_offset",
            "object_offset2",
        )
        picked = [self.options.get(k) for k in ("start_object", "extent_object", "extent_object2")]
        refs = tuple((ref[0].Name, ref[1]) if ref else None for ref in picked)
        values = []
        for k in keys:
            value = self.options.get(k)
            if side_only and k in ("distance", "distance2"):
                try:
                    value = float(value) >= 0
                except Exception:
                    pass
            values.append(repr(value))
        return (
            tuple(extrude.key(p) for p in self.profiles),
            tuple(values),
            refs,
            self.target.Name if self.target is not None else None,
        )

    def _start_state_in_steps(self, options):
        """(starts inside a body, starts on a body's face): extrude_bodies.start_state. It
        depends only on where the extrusion starts and which way it goes: typing 5 then 6
        tests once."""
        try:
            # Which sides the preview leaves out at 0 counts too: Two Sides with side one
            # still at 0 is built as side two alone, the other way (review finding).
            zero = None if self.editing else frozenset(self._zero_sides())
            key = (self._way_signature(side_only=True), zero)
        except Exception:
            key = None
        cached = getattr(self, "_inside_cache", None)
        if key is not None and cached is not None and cached[0] == key:
            return cached[1]
        inside, direct = self._auto_scope()
        state = yield from extrude_bodies.start_state_in_steps(
            self.profiles, options, lead=self.target, inside=inside, on=direct
        )
        self._inside_cache = (key, state)
        return state

    def _starts_inside(self, options):
        """Fusion's automatic Cut test (the extrusion starts inside a body)."""
        return extrude_bodies.at_once(self._start_state_in_steps(options))[0]

    def _in_the_way(self):
        """(names it cuts through, names it touches) for the extrusion as it is set now
        (cached until the profiles or the values change); None when it cannot be told."""
        if not self.profiles:
            return ([], [], [])
        try:
            key = self._way_signature()
            if key == self._way_key:
                return self._way
            side = self._way_signature(side_only=True)
            if (
                self._way_key is not None
                and self._way_cost + getattr(self._way, "spent", 0.0) > DRAG_TEST_BUDGET
                and side == self._way_side
                and any(_is_dragging(handle) for handle in self.draggers.values())
            ):
                # An arrow drag on a detailed part: the bodies in the way are tested again
                # when the arrow is let go (its release rebuilds the preview once more), or
                # when it crosses to the other side of the profile.
                return self._way
            options = extrude.options_with_defaults(self._build_options() or self.options)
            started = time.monotonic()
            found = extrude_bodies.in_the_way(self.profiles, options, lead=self.target)
            self._way_cost = time.monotonic() - started
            self._way_side = side
        except Exception as exc:
            warn("extrude bodies: %s" % exc)
            key, found = None, None
        self._way = None if found is None else extrude_bodies.Names(found)
        self._way_key = key
        if self._way is not None and self._stored_bodies is not None:
            # Editing: start from the saved list (bodies clicked away stay away).
            self._saved = extrude_bodies.Saved(self._way, self.options["operation"], self._stored_bodies)
            self._stored_bodies = None
            if not self._saved.advance(bodies_row_ui.OPENING):
                QtCore.QTimer.singleShot(0, self._ask_on_bodies)
        return self._way

    def _ask_on_bodies(self):
        """The dialog is open: the bodies not told yet, one after the other between what the person does."""
        try:
            if self._closed or self._saved is None:
                return
            if not self._saved.advance(0.0):
                QtCore.QTimer.singleShot(0, self._ask_on_bodies)
            elif self._saved.listed() != self._listed:  # (once, at the end: drawing the row takes longer than asking)
                self._update_bodies_row()
        except Exception as exc:
            warn("extrude bodies: %s" % exc)

    def _in_way(self):
        """[(name, is it changed)] of the bodies in the way as last tested, as far as they are told; None: not known.
        (_touched_names and excluded: all, exactly)"""
        operation = self.options.get("operation")
        saved = self._saved
        if saved is not None and saved.names is self._way and saved.which == (operation == "join"):
            return [(name, name in saved.stored) for name in saved.listed()]
        touched = self._touched_names(compute=False)
        if touched is None:
            return None
        return [(name, name not in self.excluded) for name in touched]

    def _touched_names(self, compute=True):
        """The bodies in the way for the operation (names). compute=False: as last tested
        (the row is redrawn on every keystroke; the test runs with the preview)."""
        way = self._in_the_way() if compute else self._way
        if way is None:
            return None
        return way[1] if self.options.get("operation") == "join" else way[0]

    def _participant_names(self, compute=True):
        touched = self._touched_names(compute)
        if touched is None:
            return None
        return bodies_core.participants(touched, self.excluded)

    def _base_has_solid(self):
        base = self._base_feature()
        return base is not None and not base.Shape.isNull() and bool(base.Shape.Solids)

    def _src_hidden(self):
        """The profile's body holds a solid the person hid (a sketch of it shows on its own):
        a new extrude leaves it alone, as Fusion leaves every hidden body (wave 7, fix-9).
        An edit keeps acting on the body it was made in."""
        if self.editing:
            return False
        body = self._source_body()
        return body is not None and bodies.solid_hidden(body)

    def _base_joinable(self):
        """What stands in for "touches a body" while the bodies in the way cannot be told
        (no distance yet): the profile's own body has a solid and belongs to the active
        component (a face of another component's body is no reason to show Join)."""
        if not self._base_has_solid() or self._src_hidden():
            return False  # (wave 7, fix-9) a hidden body is no reason to show Join
        _inside, direct = self._auto_scope()
        body = self._source_body()
        return direct is None or (body is not None and body.Name in direct)

    def _bodies_for_build(self):
        """options["bodies"] for extrude.build: the bodies in the way minus those clicked
        away; None when it cannot be told (the profile's body only, as before)."""
        self._bodies_problem = ""
        self._hidden_left_out = []
        operation = self.options.get("operation")
        if operation not in ("join", "cut", "intersect"):
            return None
        touched = self._touched_names()
        if touched is None:
            return None
        if not touched and operation == "join":
            # a Join that touches no shown body makes a new body (extrude.build)
            self._hidden_left_out = self._hidden_reached()
        elif not touched:
            # Nothing in the way: the preview stays a cut of the profile's own body (it
            # removes nothing), the operation stays as picked (the next change, a Flip,
            # may reach a body), and the dialog says why OK is refused.
            hidden = self._hidden_left_out = self._hidden_reached()
            self._bodies_problem = extrude_bodies.nothing_touched(
                {"operation": operation}, hidden=hidden
            )
            if self._src_hidden() or (hidden and not self.editing):
                # (wave 7, fix-9) never a preview inside a hidden body: it was drawn being
                # cut, red, and then kept in Bodies to Cut. (fix-10) Nor a cut of the
                # profile's own body when only hidden bodies are in the way (a sketch drawn
                # on an origin plane while the body was hidden is in an empty body beside
                # it). Nothing is built; the reason shows.
                raise extrude.ExtrudeError(self._bodies_problem)
            return None
        names = bodies_core.participants(touched, self.excluded)
        if touched and not names:
            raise extrude.ExtrudeError(
                tr("{row} is empty. Tick a body in its list, or click the row and then a body, to "
                "take it back.", row=bodies_core.row_label(operation))
            )
        found = [self.doc.getObject(n) for n in names]
        return [b for b in found if b is not None]

    def _hidden_reached(self):
        """The hidden bodies the extrusion as it is set now passes through or touches (left
        out of the bodies to change: hidden_note names them); tested once per setting."""
        key = self._way_key
        if key is not None and self._hidden_cache[0] == key:
            return self._hidden_cache[1]
        try:
            options = extrude.options_with_defaults(self._build_options() or self.options)
            profiles = self.profiles
            found = extrude_bodies.hidden_reached(
                self.doc,
                lambda reach: extrude_bodies.tool_prism(profiles, options, reach),
                lead=self.target,
            )
        except Exception as exc:
            warn("extrude hidden bodies: %s" % exc)
            found = []
        self._hidden_cache = (key, found)
        return found

    def _bodies_built(self):
        """After a build: a Join that merges bodies, or a cut that takes all of one, keeps
        them shown while the dialog is open (the used-up body would vanish from under the
        next click)."""
        if self.target is None:
            return
        followers = extrude_bodies.followers_of(self.target)
        merging = any(extrude_bodies.is_merge(f) for f in followers)
        # A body the cut takes completely is used up too: it stays shown (and clickable, to
        # leave it out) until OK.
        self._pause_body_sync(merging or bool(extrude_bodies.used_up_by(self.target)))

    def _own_steps(self):
        """The extrude and the hidden steps it drives in other bodies (its Join's merges, a
        cut that takes all of a body): the bodies they use up stay listed while it is open."""
        if self.target is None:
            return []
        return [self.target] + extrude_bodies.followers_of(self.target)

    def _pause_body_sync(self, on):
        try:
            if on and not self._sync_paused:
                bodies.pause(self.doc, own=self._own_steps)
                self._sync_paused = True
            elif not on and self._sync_paused:
                bodies.resume(self.doc)
                self._sync_paused = False
        except Exception as exc:
            warn("extrude bodies: %s" % exc)

    def _update_bodies_row(self, compute=False):
        """The row shows the bodies the extrude acts on: "2 bodies" and their names."""
        if not hasattr(self, "bodies_names"):
            return
        try:
            self._show_bodies_row(compute)
        except Exception as exc:
            warn("extrude bodies row: %s" % exc)

    def _show_bodies_row(self, compute):
        if compute:
            self._in_the_way()
        operation = self.operation.currentData()
        label = bodies_core.row_label(operation)
        show = bool(label) and bool(self.profiles)
        for widget in (self.bodies_label, self.fields["bodies"].widget, self.bodies_names):
            widget.setVisible(show)
        self._show_body_checks(show)
        if not show:
            self._highlight_bodies([])
            if self.active == "bodies":
                self.activate("profiles")
            return
        self.bodies_label.setText(label)
        found = self._in_way()
        self._listed = self._saved.listed() if self._saved is not None else None
        names = [name for name, on in found if on] if found is not None else None
        if names is None:
            body = self._source_body()
            names = [body.Name] if body is not None and not self._src_hidden() else []
        self._highlight_bodies(names if self.active == "bodies" else [])
        # (two bodies of one name, each its component's first: "Body1 (Bracket)")
        found = [self.doc.getObject(name) for name in names]
        if all(obj is not None for obj in found):
            labels = bodies.list_names(found)
        else:
            labels = [obj.Label if obj is not None else n for n, obj in zip(names, found)]
        self.fields["bodies"].set_text(bodies_core.count_text(len(labels)))
        elsewhere = ""
        if operation == "join" and self._way is not None:  # the picked face's body, left out for its component
            elsewhere = extrude_bodies.left_in_component(self._source_body(), self._meets, self.target)
        hidden = bool(self._hidden_left_out)  # (wave 7, fix-10) it reaches hidden bodies: say so
        passes = tr("The extrusion goes through no shown body.") if hidden else tr("The extrusion goes through no body.")
        text = extrude_bodies.row_text(labels, operation, passes, elsewhere, hidden=hidden)
        if not labels:
            if hidden:
                if operation == "join":  # (a refused Cut says it in the dialog's message)
                    text += "\n" + extrude_bodies.hidden_note(self._hidden_left_out, operation)
        gone = self._used_up_labels()
        if gone:
            text += "\n" + bodies_core.used_up_text(gone)
        if self.active == "bodies":
            text += "\n" + tr("Click a body to leave it out or take it back.")
        self.bodies_names.setText(text)
        # the tick boxes below already name each body: the line only shows when it says more
        # than the names (Luca's screenshot: "Body1" once as text, then again as a tick box)
        names_only = labels and text == bodies_core.names_text(labels)
        self.bodies_names.setVisible(not (names_only and not self.bodies_checks.isHidden()))

    def _meets(self, body):
        """Does the extrusion touch the body the profile belongs to? One that starts at a face of it does."""
        profile = self.profiles[0][0]
        if self.options["start"] == "profile" and not extrude.is_sketch(profile) and not self._src_hidden():
            return True
        return self._way.meets(body)

    def _show_body_checks(self, show):
        """The check boxes of the bodies in the way (ticked: the extrude acts on it)."""
        try:
            self._fill_body_checks(show)
        except Exception as exc:
            warn("extrude bodies list: %s" % exc)

    def _fill_body_checks(self, show):
        ticks = dict((self._in_way() or []) if show else [])
        found = [self.doc.getObject(name) for name in ticks]
        found = [obj for obj in found if obj is not None]
        # Cut and Intersect: Fusion's Objects To Cut list, also for one body. Join: only
        # when there is a choice (the row above names the one body)
        cuts = self.options.get("operation") in ("cut", "intersect")
        if len(found) < (1 if cuts else 2):
            found = []
        wanted = [(b.Name, shown) for b, shown in zip(found, bodies.list_names(found))]
        state = [(name, shown, ticks[name]) for name, shown in wanted]
        self.bodies_checks.setVisible(bool(wanted))
        if state == self._body_checks_shown:
            return
        self._body_checks_shown = state
        layout = self.bodies_checks.layout()
        if [n for n, _t in wanted] != list(self._body_checks):
            while layout.count():
                item = layout.takeAt(0)
                if item.widget() is not None:
                    item.widget().setParent(None)
                    item.widget().deleteLater()
            self._body_checks = {}
            for name, shown in wanted:
                box = QtWidgets.QCheckBox(shown)
                box.setObjectName("Fission180ExtrudeBody_" + name)
                box.toggled.connect(lambda on, n=name: self._body_check_toggled(n, on))
                layout.addWidget(box)
                self._body_checks[name] = box
        for name, shown, ticked in state:
            box = self._body_checks[name]
            box.blockSignals(True)
            try:
                box.setText(shown)
                box.setChecked(ticked)
            finally:
                box.blockSignals(False)

    def _body_check_toggled(self, name, ticked):
        """A check box of the list was clicked: the body is left out or taken back."""
        try:
            excluded = set(self.excluded)
            if ticked:
                excluded.discard(name)
            else:
                excluded.add(name)
            if excluded == set(self.excluded):
                return
            self.excluded = excluded
            self.message.setText("")
            obj = self.doc.getObject(name)
            log(
                "extrude: %s %s"
                % (
                    bodies.clear_name(obj) if obj is not None else name,
                    "taken back" if ticked else "left out",
                )
            )
            self._changed()
        except Exception as exc:
            warn("extrude bodies list: %s" % exc)

    def _highlight_bodies(self, names):
        """While the row takes the clicks, the bodies it lists show as see-through blue
        copies (as they were before this extrude), so the person sees which bodies the
        extrude changes; a body clicked away loses its blue. A picture only
        (cut_preview.BodyHighlight): clicks go through it, and it goes with the dialog."""
        if self._closed:
            return
        try:
            if not names:
                if self.bodies_view is not None:
                    self.bodies_view.clear()
                return
            shapes = []
            for name in names:
                body = self.doc.getObject(name)
                if body is None:
                    continue
                try:
                    shape = extrude_bodies.before_shape(body, self.target, shown=True)
                except Exception:
                    shape = None
                if shape is None or shape.isNull() or not shape.Solids:
                    shape = bodies.global_shape(body)
                shapes.append(shape)
            if self.bodies_view is None:
                self.bodies_view = cut_preview.BodyHighlight(self._view())
            self.bodies_view.show(shapes)
        except Exception as exc:
            warn("bodies highlight: %s" % exc)

    def _remove_bodies_highlight(self):
        view, self.bodies_view = self.bodies_view, None
        if view is not None:
            view.clear()

    def _used_up_labels(self):
        """Labels of the bodies the cut takes completely (they go when OK is pressed)."""
        try:
            if self.target is None or self.operation.currentData() != "cut":
                return []
            return [b.Label for b in extrude_bodies.used_up_by(self.target)]
        except Exception:
            return []

    def _body_picked(self, obj):
        """A click on a body with the row active: leave it out, or take it back."""
        body = bodies.body_of(obj)
        solid = bodies.is_body(obj) or "BaseFeature" in obj.PropertiesList
        if body is None or not solid:  # a sketch or a plane is no body
            self.message.setText(tr("Click a body to leave it out or take it back."))
            return
        touched = self._touched_names() or []
        excluded, what = bodies_core.toggle(touched, self.excluded, body.Name)
        if what == "not_in_way":
            self.message.setText(
                tr("{body} is not in the extrusion's way, so the extrude cannot change it.", body=body.Label)
            )
            return
        self.excluded = excluded
        self.message.setText("")
        log("extrude: %s %s" % (body.Label, "left out" if what == "dropped" else "taken back"))
        self._changed()

    def _clear_bodies(self):
        """The row's x: every body left out (the dialog then asks for one)."""
        self.excluded = set(self._touched_names() or [])
        self._changed()

    def _followers_failure(self):
        try:
            kind, reason = extrude_bodies.follower_problem(self.target)
        except Exception:
            return ""
        return reason if kind == "error" else ""

    def _follower_face(self, obj, short):
        """A face clicked on the preview of another body: the same face before the extrude
        changed that body (None if only the extrude made it)."""
        if extrude_bodies.is_merge(obj):
            return None
        base = obj.BaseFeature
        face = profile_pick.global_face(obj, short)
        if face is None or base is None:
            return None
        name = profile_pick.face_name_in(base, face)
        return (base, name) if name else None

    # -- handles in the 3D view -----------------------------------------------------------------
    def _remove_draggers(self):
        for handle in self.draggers.values():
            try:
                handle.remove()
            except Exception:
                pass
        self.draggers = {}
        self.dragger = None

    def _handles_moved(self):
        """True when the handles no longer match the values (the taper arrow sits at the
        end of the extrusion; the second arrow and the taper come and go with options)."""
        if any(_is_dragging(h) for h in self.draggers.values()):
            return False
        wanted = set()
        if self.profiles:  # also with no preview yet: the arrows start at 0 (R5)
            if self.options["start"] == "offset":
                wanted.add("offset")
            if self.options["extent"] == "distance":
                wanted.update(("distance", "taper"))
            if self.options["direction"] == "two_sides" and self.options["extent2"] == "distance":
                wanted.add("distance2")
        if wanted != set(self.draggers):
            return True
        taper = self.draggers.get("taper")
        if taper is not None:
            length = self._arrow_value(self.options["distance"])
            sign = 1.0 if length >= 0 else -1.0
            moved = abs(taper.radius - max(abs(length), 1.0)) > 1e-6
            return moved or getattr(taper, "sign", sign) != sign
        return False

    def _make_draggers(self):
        """Blue arrows for the distances (and the start offset), a curved one for the taper."""
        if self._closed:
            return
        active = [h for h in self.draggers.values() if _is_dragging(h)]
        if active:
            # never pull a handle from under the mouse: the arrows are made again once the
            # drag is over (its on_release asks for one more preview)
            self._geometry_changed = True
            return
        self._remove_draggers()
        if not self.profiles:
            return
        try:
            point, normal = extrude.profile_frame(self.profiles)
            # The profile's areas and faces, and a thin extrude's curves (edges, a box).
            faces = extrude.global_faces(self.profiles) + extrude.global_wires(self.profiles)
            box = faces[0].BoundBox
            for face in faces[1:]:
                box.add(face.BoundBox)
            size = max(4.0, min(box.DiagonalLength * 0.15, 30.0))
            options = self.options
            offset = 0.0
            if options["start"] != "profile":
                try:
                    offset = extrude.start_offset_of(self.profiles, options)
                except extrude.ExtrudeError:
                    offset = 0.0
            start = point + normal * offset
            if options["start"] == "offset":
                self.draggers["offset"] = ArrowDragger(
                    point,
                    normal,
                    options["start_offset"],
                    size * 0.7,
                    on_drag=self._offset_dragged,
                    on_release=self._offset_released,
                )
                self._attach_box("offset")
            if options["extent"] == "distance":
                self.dragger = self.draggers["distance"] = ArrowDragger(
                    start,
                    normal,
                    self._arrow_value(options["distance"]),
                    size,
                    on_drag=self._dragged,
                    on_release=lambda v: self._dragged(v, True),
                    lowest=self._lowest_distance,
                )
                self._attach_box("distance")
            if options["direction"] == "two_sides" and options["extent2"] == "distance":
                self.draggers["distance2"] = ArrowDragger(
                    start,
                    normal * -1.0,
                    options["distance2"],
                    size,
                    on_drag=self._dragged2,
                    on_release=lambda v: self._dragged2(v, True),
                )
                self._attach_box("distance2")
            self._make_taper_handle(faces, start, normal, size)
            # The value boxes keep off the areas that can still be clicked (the book's
            # thruster: the box sat on the circle's other half and took the click meant
            # for it).
            keep_off = self._areas_to_keep_free(start)
            if keep_off:
                for handle in self.draggers.values():
                    handle.box_avoid = lambda parts=keep_off: parts
        except Exception as exc:
            warn("extrude handles unavailable: %s" % exc)

    KEEP_FREE = 6  # so many of the nearest areas not picked yet

    def _areas_to_keep_free(self, anchor):
        """[(anchor, tail, tip, radius)] (3D, as BoxCarrier.box_avoid): a disc on each of the
        nearest offered areas that is not picked, for the value boxes to stay clear of."""
        import math

        picker = self.picker
        if picker is None:
            return []
        picked = {extrude.key(p) for p in self.profiles}
        found = []
        for sketch, sub, face, _material in picker.regions:
            if (sketch.Name, sub) in picked:
                continue
            try:
                centre = App.Vector(face.CenterOfMass)
                radius = 0.8 * math.sqrt(max(float(face.Area), 0.0) / math.pi)
            except Exception:
                continue
            found.append(((centre - anchor).Length, centre, radius))
        found.sort(key=lambda item: item[0])
        return [(c, c, c, r) for _d, c, r in found[: self.KEEP_FREE]]

    # -- the value boxes next to the handles --------------------------------------------------
    BOX_FIELDS = {
        "distance": "distance",
        "distance2": "distance2",
        "offset": "start_offset",
        "taper": "taper",
    }

    def _attach_box(self, key):
        """Give the handle `key` its value box: it shows the matching dialog field's text and
        takes a value or formula typed in it. The boxes are made once and kept by the dialog
        (self.value_boxes): the handles are rebuilt often, and what is being typed must
        survive that."""
        handle = self.draggers.get(key)
        field = getattr(self, self.BOX_FIELDS[key])
        return self.value_boxes.attach(
            handle,
            key,
            lambda: field.widget.text(),
            lambda text: self._box_typed(key, text),
            # At 0 the distance arrow sits on the offset arrow, and side two's on side
            # one's: their boxes start elsewhere (side two's on the other side, the
            # offset's past its tip), so none covers another.
            other_side=key == "distance2",
            past_tip=key == "offset",
        )

    def _value_box(self, key):
        """The value box of the handle `key` (made if needed), or None."""
        field = getattr(self, self.BOX_FIELDS[key])
        return self.value_boxes.box(
            key,
            lambda: field.widget.text(),
            lambda text: self._box_typed(key, text),
            other_side=key == "distance2",
            past_tip=key == "offset",
        )

    def _box_typed(self, key, text):
        """A value typed in the box next to an arrow: taken like the same text typed in the
        dialog's field (numbers with units, parameters, formulas)."""
        if self._closed:
            return
        key = self.BOX_FIELDS.get(key, key)
        for formula in self.formula_inputs:
            if formula.key == key:
                formula.take(text)

    def _discard_value_boxes(self):
        self.value_boxes.discard()

    # -- the red cut preview -------------------------------------------------------------------
    def _update_cut_preview(self):
        """Fusion shows a cut in red while the dialog is open: the volume the extrude takes
        away, drawn over the part (a picture only; the features keep their colours)."""
        if self._closed:
            return
        shape = None
        try:
            if (
                self.options.get("operation") == "cut"
                and self.target is not None
                and not self.error
                and not preview.failure(self.target)
            ):
                shape = extrude.tool_shape(self.target)
        except Exception:
            shape = None
        try:
            if shape is None:
                if self.cut_view is not None:
                    self.cut_view.clear()
            else:
                if self.cut_view is None:
                    self.cut_view = cut_preview.CutPreview(self._view())
                self.cut_view.show(shape)
            if self.picker is not None:
                self.picker.dim_picked(shape is not None)
        except Exception as exc:
            warn("cut preview: %s" % exc)

    def _view(self):
        try:
            return Gui.getDocument(self.doc.Name).ActiveView
        except Exception:
            return Gui.ActiveDocument.ActiveView

    def _remove_cut_preview(self):
        view, self.cut_view = self.cut_view, None
        if view is not None:
            view.clear()

    def _taper_pivot(self, faces, start, outward, normal, radius):
        """(pivot, outward) of the taper disc: on the profile's edge on the screen's right,
        unless an area that can still be clicked lies under the disc there: then on the
        profile's other edge (the book's donut bite and thruster: the disc sat on the next
        area to pick and took the click meant for it). Both taken: the right as before."""
        first = None
        free = self._unpicked_faces()
        for direction in (outward, outward * -1.0):
            reach = 0.0
            for face in faces:
                for edge in face.Edges:
                    for p in edge.discretize(24):
                        reach = max(reach, (p - start).dot(direction))
            if reach <= 0:
                reach = faces[0].BoundBox.DiagonalLength / 2.0
            pivot = start + direction * reach
            if first is None:
                first = (pivot, direction)
            if not free or not self._covers_free_area(pivot, direction, normal, radius, free):
                return pivot, direction
        return first

    def _unpicked_faces(self):
        """The offered areas that are not picked (their faces, design coordinates)."""
        picker = self.picker
        if picker is None:
            return []
        picked = {extrude.key(p) for p in self.profiles}
        return [
            face
            for sketch, sub, face, _material in picker.regions
            if (sketch.Name, sub) not in picked
        ]

    @staticmethod
    def _covers_free_area(pivot, direction, normal, radius, free):
        """Whether a disc of `radius` at `pivot` (on a profile's edge, `direction` pointing
        away from the profile) lies on one of the `free` faces: its middle, its far side or
        its two sides along the edge."""
        side = normal.cross(direction)
        if side.Length > 1e-9:
            side.normalize()
        spots = (
            pivot,
            pivot + direction * radius,
            pivot + direction * (radius * 0.5),
            pivot + side * (radius * 0.7),
            pivot - side * (radius * 0.7),
        )
        for face in free:
            try:
                tolerance = max(radius * 0.05, 1e-4)
                if any(face.isInside(spot, tolerance, True) for spot in spots):
                    return True
            except Exception:
                continue
        return False

    def _make_taper_handle(self, faces, start, normal, size):
        """The taper disc sits on the profile's edge, turning outward from the normal."""
        if self.options["extent"] != "distance":
            return
        view = Gui.ActiveDocument.ActiveView
        look = App.Vector(view.getViewDirection())
        outward = look.cross(normal)
        if outward.Length < 1e-6:
            outward = normal.cross(App.Vector(1, 0, 0))
            if outward.Length < 1e-6:
                outward = normal.cross(App.Vector(0, 1, 0))
        outward.normalize()
        pivot, outward = self._taper_pivot(faces, start, outward, normal, size * 0.3)
        length = self._arrow_value(self.options["distance"])
        sign = 1.0 if length >= 0 else -1.0
        along = normal * sign
        self.taper_length = abs(length)
        self.draggers["taper"] = AngleDragger(
            pivot,
            along.cross(outward),
            along,
            self.options["taper"],
            max(abs(length), 1.0),
            size * 0.3,
            on_drag=self._taper_dragged,
            on_release=self._taper_dragged,
        )
        self.draggers["taper"].sign = sign
        self._attach_box("taper")  # the angle, next to the curved handle

    # -- OK / Cancel ----------------------------------------------------------------------------
    def accept(self):
        if not self.profiles:
            return self.refuse(self._why_nothing() or NO_PROFILE)
        if self.formula_error:  # Enter right after a typo: Fusion keeps the dialog open
            return self.refuse(self.formula_error)
        self._timer.stop()
        if self.dirty:  # a value typed and Enter at once: build it before deciding
            self.dirty = False
            self._apply()
        if not self.editing and self._zero_sides():
            # Fusion makes nothing of a 0 distance: the dialog stays open and says why. A
            # preview the 0 just took away goes from the view too (its red cut included).
            try:
                preview.recompute(self.doc)
                self._update_cut_preview()
            except Exception as exc:
                warn("extrude preview: %s" % exc)
            self.info.setText(ZERO_HINT)
            return self.refuse(self._zero_message())
        if self.error:
            self.info.setText("")
            return self.refuse(self.error)
        if self.target is None:
            return self.refuse(NO_PROFILE)
        if not self._others_now(tr("Computing the extrusion")):
            return self.refuse(proposed_operation.STOPPED)
        preview.recompute(self.doc)
        self._settle_limits()
        text = _plain(preview.failure(self.target)) or self._followers_failure()
        text = text or self._bodies_problem
        if text:
            return self.refuse(self.limit_hint(text))  # with the limit, if known
        feature = self.target
        # separate areas: a body each, made now in this undo step (not during the preview)
        extrude._sync_pieces(feature, self.options)
        preview.recompute(self.doc)
        plastic.remember_links(feature, "extrude", self.body)  # plastic-1: rule links
        # Fusion hides the profile's sketch once the extrude is made (inside this step:
        # Undo shows it again). A sketch shown for the edit is hidden again after the step
        # (_close), not in it.
        shown = [obj.Name for obj in self._shown_sketches]
        extrude.hide_sketches([p for p in self.profiles if p[0].Name not in shown])
        self.cleanup()
        preview.end_transaction(self.doc)
        self._close()
        new_body = extrude.owner_body(feature)
        if new_body is not None and new_body is not self.body:
            # its (new) body and component; never another component's body a Cut changed
            extrude_finish.activate_result(new_body, self.options.get("operation"))
        log("%s done" % self.title)
        return True

    def worth_saying(self):
        """A command started while this dialog could not finish: worth a word when there is
        something to lose (an edit, or a new extrude that was given a distance)."""
        return bool(self.profiles) and (self.editing or not self._zero_sides())

    def reject(self):
        self._timer.stop()
        self.cleanup()
        preview.end_transaction(self.doc, abort=True)
        preview.recompute_changed(self.doc)
        self._close()
        return True

    def _close(self):
        _hide_again(self._shown_sketches)  # after the undo step: never part of it
        self._shown_sketches = []
        super()._close()

    def cleanup(self):
        self.live_drop()
        self._unwatch()
        self.escape.remove()
        self.undo_guard.remove()
        self.enter.remove()
        self._remove_draggers()
        self._discard_value_boxes()
        try:
            self._remove_cut_preview()
            self._remove_bodies_highlight()
        except Exception as exc:
            warn("cut preview: %s" % exc)
        super().cleanup()


class _MouseFilter(QtCore.QObject):
    """ExtrudePanel._track_mouse's event filter: notes where the mouse is over the 3D view.
    A class made once, with its panel as an attribute: a Qt class made in a function whose
    method uses the function's names is a reference loop PySide never frees (E8-01; the
    panel's _unwatch broke that loop already)."""

    KINDS = (
        QtCore.QEvent.MouseMove,
        QtCore.QEvent.MouseButtonPress,
        QtCore.QEvent.MouseButtonRelease,
    )

    def __init__(self, panel):
        super().__init__()
        self.panel = panel  # None once removed

    def eventFilter(self, obj, event):
        try:
            panel = self.panel
            if panel is not None and event.type() in self.KINDS:
                where = event.position() if hasattr(event, "position") else event.pos()
                panel._mouse = QtCore.QPoint(int(where.x()), int(where.y()))
                # what the position was seen with (the VR pointer's camera)
                panel._mouse_spot = pointer.spot()
        except Exception:
            pass
        return False


def _show_profile_sketches(feature):
    """Show the hidden sketches an existing extrude is made from, for the time it is edited
    (Fusion shows the profile while you edit). Returns the sketches shown here, to hide
    again afterwards. Called with no undo step open: FreeCAD then records no change."""
    shown = []
    try:
        profiles, _options = extrude.read(feature)
    except Exception as exc:
        warn("could not read the profiles of %s: %s" % (feature.Label, exc))
        return shown
    for obj, _sub in profiles:
        obj = text.sketch_of(obj) or obj  # a text shows with its sketch
        try:
            if extrude.is_sketch(obj) and obj.ViewObject is not None:
                if not obj.ViewObject.Visibility and not any(o is obj for o in shown):
                    obj.ViewObject.Visibility = True
                    shown.append(obj)
        except Exception:
            pass
    return shown


def _hide_again(sketches):
    for obj in sketches:
        try:
            if obj.Document.getObject(obj.Name) is not None and obj.ViewObject is not None:
                obj.ViewObject.Visibility = False
        except Exception:
            pass


# FreeCAD's failure texts that talk about FreeCAD, said the way a Fusion user needs them.
PLAIN = (
    (
        "multiple solids",  # no-tr
        tr("This would make separate solids, and a body holds one solid. Pick profiles that "
        "touch the part (or each other), or extrude them one at a time."),
    ),
    (
        "parallel to extrusion",  # no-tr
        tr("The object is parallel to the extrusion, so it cannot end there. Pick another face "
        "or plane."),
    ),
    (
        "Unable to reach",  # no-tr
        tr("The extrusion does not reach that object in this direction. Pick another object or "
        "flip the direction."),
    ),
    (
        "not a solid",  # no-tr
        tr("Nothing is left: the extrusion does not touch the body here."),
    ),
    (
        "No face selected",  # no-tr
        tr("The face, plane or body the extrusion ends on is gone. Pick another one, or use Distance."),
    ),
    (
        "No faces found in this direction",  # no-tr
        tr("The part does not go on past the profile this way, so All reaches nothing. Flip the "
        "direction or use Distance."),
    ),
)


def _plain(text):
    for needle, said in PLAIN:
        if needle.lower() in (text or "").lower():
            return said
    return known_text(text)


def _picks_with_points():
    """[(object, short element name, clicked point or None)] of the current selection, like
    profile_pick.picks() (a face picked on a Body is its Tip's), with the 3D point each
    element was clicked at (design coordinates)."""
    found = []
    for sel in Gui.Selection.getSelectionEx():
        names = list(sel.SubElementNames) or [""]
        try:
            points = list(sel.PickedPoints or [])
        except Exception:
            points = []
        for i, name in enumerate(names):
            obj, short = profile_pick.resolve(sel.Object, name)
            if obj is not None:
                point = App.Vector(points[i]) if i < len(points) and name else None
                if point is not None and point.Length == 0.0:
                    point = None  # FreeCAD's "no point" (picked in the browser, a box)
                found.append((obj, short, point))
    return found


def _is_dragging(handle):
    """True while the handle is dragged, and just after the release until the handle's own
    timer has noticed it and run its end-of-drag work (on_release): an arrow removed in
    between never took the final value."""
    try:
        if handle.dragger.isActive.getValue():
            return True
    except Exception:
        return False
    return bool(getattr(handle, "_was_active", False))


def _ref_text(ref):
    if not ref:
        return ""
    obj, sub = ref
    if obj.TypeId in extrude.PLANE_TYPES:
        return obj.Label
    if sub.startswith("Vertex"):
        return tr("Point of {object}", object=obj.Label)
    if sub:
        if sub.startswith("Face"):
            return tr("Face of {object}", object=obj.Label)
        if sub.startswith("Edge"):
            return tr("Edge of {object}", object=obj.Label)
        return tr("{element} of {body}", element=known_text(sub.rstrip("0123456789") or sub), body=obj.Label)
    body = extrude.owner_body(obj)
    return body.Label if body is not None else obj.Label


class ExtrudeCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Extrude"),
            "ToolTip": tr("Extrude sketch areas or flat faces: join, cut, intersect or new body, "
            "one side, two sides or symmetric, with a live preview (E)"),
            "Pixmap": ui_icon_path("extrude"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            sketch = _sketch_in_edit()  # E pressed in a sketch: extrude that sketch
            picked = sketch_areas_picked(sketch)  # areas clicked in it (read before it closes)
            if not commands.finish_open_dialog():
                return
            if sketch is not None:
                # FreeCAD keeps the undo step of leaving the sketch (which also shows the
                # sketch again) open until this command returns; a dialog opened now
                # worked inside it, and its Cancel undid that too and hid the sketch. It
                # opens right after instead, in a step of its own (as after Finish Sketch),
                # on the areas picked in the sketch (read above, before it closed).
                doc = App.ActiveDocument
                QtCore.QTimer.singleShot(0, lambda: _open_dialog(doc, sketch, picked))
                return
            _open_dialog(App.ActiveDocument, None)
        except Exception as exc:
            warn("Extrude failed to start: %s" % exc)


def _open_dialog(doc, sketch, picked=None):
    try:
        if doc is None or doc.Name not in App.listDocuments():
            return
        if Gui.Control.activeDialog() and not commands.finish_open_dialog():
            return
        profiles = sketch_areas_profiles(sketch, picked)
        Gui.Control.showDialog(ExtrudePanel(doc, sketch=sketch, profiles=profiles or None))
        log("extrude started" + (" on %d picked area(s)" % len(profiles) if profiles else ""))
    except Exception as exc:
        warn("Extrude failed to start: %s" % exc)


def sketch_areas_picked(sketch):
    """Areas picked inside the open sketch (Fusion: click a profile, then E or Q)."""
    if sketch is None:
        return []
    try:
        from . import sketch_mode

        return sketch_mode.picked_areas(sketch)
    except Exception as exc:
        warn("picked sketch areas: %s" % exc)
        return []


def sketch_areas_profiles(sketch, picked):
    """The closed sketch's areas ("InternalFaceN") for the points picked while it was
    open; [] if none."""
    if sketch is None or not picked:
        return []
    try:
        from . import sketch_areas

        return sketch_areas.profiles(sketch, picked)
    except Exception as exc:
        warn("picked sketch areas: %s" % exc)
        return []


def _sketch_in_edit():
    try:
        edit = Gui.ActiveDocument.getInEdit() if Gui.ActiveDocument is not None else None
        obj = edit.Object if edit is not None else None
    except Exception:
        return None
    return obj if obj is not None and extrude.is_sketch(obj) else None


def edit(feature):
    """Open the Extrude dialog on an existing extrude (timeline double-click)."""
    try:
        if Gui.Control.activeDialog():
            if not commands.finish_open_dialog():
                return
        Gui.Control.showDialog(ExtrudePanel(feature.Document, feature=feature))
    except Exception as exc:
        warn("could not edit %s: %s" % (feature.Label, exc))


COMMANDS = {}  # Fission180_Extrude is registered by commands.py
EDITORS = {"PartDesign::Pad": edit, "PartDesign::Pocket": edit, "Fission180::Extrude": edit}
