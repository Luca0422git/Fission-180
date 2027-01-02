# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's ASSEMBLE joints: the dialogs and commands (the document side is joints.py, the
maths joints_core.py, the behaviour spec docs/fission180/parity/joints.md).

Joint (J): two clicks. Hover a component and its snap points light up (a face's centre, its
corners, its edges' midpoints and round edges' centres; an edge's ends and middle; a corner),
the nearest one carrying a small triad that shows where the joint origin would be and how it
points. The first click picks component 1 (it moves), the second component 2: component 1
flies onto component 2 (faces mate) and the motion is previewed. The Position tab holds the
Mode, Offset X / Y / Z, Angle and Flip; the Motion tab the Type (Rigid, Revolute, Slider,
Cylindrical, Pin-Slot, Planar, Ball), its axes, Animate and the limits. OK keeps it (one undo
step), Cancel / Esc puts everything back.

Also here: As-Built Joint, Joint Origin, Rigid Group, Drive Joints, Ground / Unground
(browser right-click), Capture Position / Revert, the view providers of the joint objects
and a document watch that removes a deleted component's joints.
"""

import math
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies_gui, commands, hole_common, joints, joints_core as core, joints_drag, log
from . import change_log, design_units, doc_epoch, moved_parts, preview, stood, turns, ui_icon_path, undo_fast, warn
from .bodies_panel import BodyPanel, edit as _edit, start as _start
from .compat import QtCore, QtGui, QtWidgets
from .taskui import DistanceField
from .neon_scene_core import Live
from . import pointer
from .i18n import tfmt, tjoin, tr

TYPES = [(core.TITLES[t], t) for t in core.JOINT_TYPES]
MODES = [tr("Simple"), tr("Between Two Faces"), tr("Two Edge Intersection")]
ICON_BY_TYPE = {
    "rigid": "joint",
    "revolute": "joint_revolute",
    "slider": "joint_slider",
    "cylindrical": "joint_cylindrical",
    "pinslot": "joint_pinslot",
    "planar": "joint_planar",
    "ball": "joint_ball",
}
SNAP = Live((0.55, 0.65, 0.78), "snap")  # a snap point that is not the nearest
SNAP_HOT = Live((0.30, 0.62, 0.95), "arrow")  # Fusion's manipulator blue: the snap the click would take
AXIS_COLORS = ((0.93, 0.33, 0.31), (0.36, 0.78, 0.40), (0.31, 0.66, 0.95))  # X red, Y green, Z blue
PICK_PIXELS = 14.0
HOVER_MS = 30
ANIMATION_MS = 40
ANIMATION_SECONDS = 1.8
STANDS_S = 0.5  # s: a picture that takes longer (contact in a big design, once) holds the playing up
AXIS_KEYS = {
    tr("Rotate", about="how a joint moves"): "rotate",
    tr("Slide", about="how a joint moves"): "slide",
    tr("Normal", about="direction: straight out of the surface"): "rotate",
}
# steps drawn with bodies_gui.StepViewProvider (icon, double-click edits)
STEP_TYPES = ("Position", "Tangent", "MotionLink", "ContactSet", "MotionStudy")


class NeedsPick(joints.JointError):
    """A hint shown in blue while the dialog waits for a click."""


def _selection_entries(doc):
    """[(root object, full sub path, picked point or None)] of the selection, unresolved
    (the body or component at the top of the path, as FreeCAD's tree has it)."""
    found = []
    try:
        selected = Gui.Selection.getSelectionEx("", 0)
    except Exception:
        selected = Gui.Selection.getSelectionEx()
    for sel in selected:
        try:
            if sel.Object.Document.Name != doc.Name:
                continue
        except Exception:
            continue
        points = list(getattr(sel, "PickedPoints", []) or [])
        subs = list(sel.SubElementNames) or [""]
        for i, sub in enumerate(subs):
            point = App.Vector(points[i]) if i < len(points) else None
            # (wave 7, bug 15) a nested component's browser row is that component
            from .components import whole_pick

            found.append(whole_pick(sel.Object, sub) + (point,))
    return found


def _label(pick, snap=None):
    text = pick.part.Label
    if pick.obj is not pick.part:
        text += " · " + pick.obj.Label
    if pick.element:
        text += " · " + pick.element
    if snap is not None and snap.get("kind") not in (None, "origin"):
        kind = {
            "centre": tr("centre"),
            "vertex": tr("corner"),
            "midpoint": tr("midpoint"),
            "circle": tr("circle centre"),
            "twofaces": tr("between two faces"),
            "twoedges": tr("edge intersection"),
        }.get(snap["kind"], snap["kind"])
        text = tfmt("{picked} ({point})", picked=text, point=kind)
    return text


class _Gate:
    """Only what the open dialog can take lights up under the mouse and can be clicked."""

    def __init__(self, panel):
        self.panel = panel

    def allow(self, doc, obj, sub):
        try:
            panel = self.panel
            if panel is None or panel._closed:
                return True
            return bool(panel.allow_raw(obj, sub or ""))
        except Exception:
            return False


# -- the snap hover --------------------------------------------------------------------------------
DRAWN_PIXELS = 90.0  # dots this near the pointer are drawn (plus the face's centre)
DRAWN_MAX = 24  # never more dots than this at once (a VEX plate has thousands)


def _owner(info):
    """The object FreeCAD's selection asks about a hit: the top object of its path."""
    top = info.get("ParentObject")
    if top is not None:
        return (info.get("Document"), getattr(top, "Name", top))
    return (info.get("Document"), info.get("Object"))


def object_info(view, position):
    """What a click at `position` selects, in view.getObjectInfo's form (None: nothing).
    FreeCAD's selection takes, of the hits along the ray on the first hit's object, an edge
    or a corner right at the face hit first (hole_snaps_core.choose_hit); getObjectInfo
    gives the first hit only, so on a hole's edge the dots would be the face's while the
    click takes the edge. The hover shows the dots of what the click takes."""
    from . import hole_snaps_core

    try:
        hits = view.getObjectsInfo(position)
    except Exception:
        return view.getObjectInfo(position)
    return hole_snaps_core.choose_hit(hits, _owner)


def _modifier(name):
    try:
        mods = QtWidgets.QApplication.keyboardModifiers()
        flag = QtCore.Qt.ControlModifier if name == "ctrl" else QtCore.Qt.ShiftModifier
        return bool(mods & flag)
    except Exception:
        return False


class SnapHover:
    """Fusion's snap points on the element under the mouse, the nearest highlighted with a
    triad showing the joint origin it would make. Drawn in Fission 180's own Coin nodes, never
    pickable (clicks go through to the element). `allow(pick)` says which components count.

    Fission 180's holes (hole_snaps): a hole's centre (square, hex, slot: any outline) lights up
    while the pointer is around the hole, on its edges or inside it (a pointer that goes into
    the hole keeps the hole's centre lit even where nothing is under it: a click there takes
    it). Ctrl held keeps the face under the mouse (Fusion's lock): its dots stay while the
    pointer goes onto an edge. Only the dots near the pointer are drawn."""

    reach = 1e9  # the nearest dot is lit however far (Align: a few pixels, else the centre)

    def __init__(self, view, allow):
        from pivy import coin

        self.coin = coin
        self.view = view
        self.allow = allow
        self.enabled = True
        self.position = None
        self._pressed = None  # where the left button last came down (viewport pixels)
        self._choices = 0  # selection_ui.listed_choices() then
        self._looked = None  # the pointer's place the lit dot was last chosen for
        self.key = None
        self.pick = None
        self.candidates = []
        self.hot = None
        self.locked = False  # Ctrl keeps the face (Fusion)
        self.holding = False  # the pointer went into a hole: its centre stays lit
        self.on_click = None  # the dialog's handler of a click into a hole (nothing hit)
        self.source = None  # the open dialog's own snap points for a pick (position modes)
        self._drawn = None
        self.root = coin.SoAnnotation()
        style = coin.SoPickStyle()
        style.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(style)
        self.switch = coin.SoSwitch()
        self.switch.whichChild = coin.SO_SWITCH_ALL
        self.root.addChild(self.switch)
        view.getSceneGraph().addChild(self.root)
        self.timer = QtCore.QTimer()
        self.timer.setSingleShot(True)
        self.timer.setInterval(HOVER_MS)
        self.timer.timeout.connect(self._update)
        self.callback = view.addEventCallback("SoLocation2Event", self._moved)
        self.button_callback = None
        try:
            self.button_callback = view.addEventCallback("SoMouseButtonEvent", self._button)
        except Exception:
            self.button_callback = None

    # -- events ------------------------------------------------------------------------------------
    def _moved(self, info):
        try:
            self.position = tuple(info["Position"])
            if self.enabled and not self.timer.isActive():
                self.timer.start()
        except Exception:
            pass

    def _button(self, info):
        """A click into a hole where nothing is under the pointer: no selection comes of it,
        so the hover hands the hole's centre to the dialog itself."""
        try:
            if info.get("Button") != "BUTTON1" or info.get("State") != "DOWN":
                return
            self._pressed = tuple(info.get("Position") or self.position or ()) or None
            self._choices = _listed_choices()
            if not (self.enabled and self.holding and self.on_click is not None):
                return
            position = tuple(info.get("Position") or self.position or ())
            if position and self.view.getObjectInfo(position):
                return  # something is hit: the selection brings the click
            held = self.held()
            if held is None:
                return
            QtCore.QTimer.singleShot(0, lambda: self._click_held(held))
        except Exception as exc:
            warn("joint snap hover: %s" % exc)

    def _click_held(self, held):
        try:
            if self.on_click is not None:
                self.on_click(*held)
        except Exception as exc:
            warn("joint snap hover: %s" % exc)

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        if not enabled:
            self.clear()

    def _update(self):
        try:
            if not self.enabled or self.position is None:
                return
            self.locked = bool(self.pick is not None and self.hot is not None and _modifier("ctrl"))
            if not self.locked and not self._follow():
                return
            if not self.candidates:
                self.clear(keep_key=True)
                return
            self._looked = self.position
            hot = self._choose()
            shown = self._visible(hot)
            if hot is not self.hot or shown != self._drawn or self.switch.getNumChildren() == 0:
                self.hot = hot
                self._drawn = shown
                self._draw()
        except Exception as exc:
            warn("joint snap hover: %s" % exc)

    def _follow(self):
        """Take the element under the pointer (False: nothing to show)."""
        pick = self._pick_at(self.position)
        if pick is not None and not self.allow(pick):
            pick = None
        if self._keep_hole(pick) or self._into_hole(pick):
            self.holding = True
            return True
        self.holding = False
        if pick is None:
            self.clear()
            return False
        key = self._key(pick)
        if key != self.key or self._stale(pick):
            self.key = key
            self.pick = pick
            self.candidates = self._candidates(pick)
            self.hot = None
        else:
            self.pick.point = pick.point
        return True

    def _pick_at(self, position):
        return self._pick_from(object_info(self.view, position))

    def _key(self, pick):
        # the part may have moved since (the joint itself moves it): its place is part of
        # the key, else the snaps would be drawn where it stood
        plc = pick.part.Placement
        return (pick.part.Name, pick.obj.Name, pick.element, tuple(plc.Base), plc.Rotation.Q)

    def _candidates(self, pick):
        return self.source(pick) if self.source is not None else joints.snap_candidates(pick)

    def _stale(self, pick):
        """A face with very many dots gave those around where the pointer was: far from
        there, look again."""
        found = self.candidates
        if not getattr(found, "partial", False) or pick.point is None or found.anchor is None:
            return False
        return (pick.point - found.anchor).Length > max(found.reach / 3.0, 1e-6)

    def _keep_hole(self, pick):
        """The pointer left the face for the inside of the hole whose centre is lit (nothing
        under it, or something behind the hole): keep the hole's centre."""
        hot, mine = self.hot, self.pick
        if mine is None or hot is None or not hot.get("radius"):
            return False
        if pick is not None and pick.obj is mine.obj and pick.element == mine.element:
            return False
        try:
            pixel = self.view.getPointOnViewport(hot["point"])
            zone = self._zone(hot)
            if math.hypot(pixel[0] - self.position[0], pixel[1] - self.position[1]) > zone:
                return False
        except Exception:
            return False
        if not self._through_opening(hot):
            return False
        if pick is None:
            return True
        if pick.point is None:
            return False
        if pick.obj is mine.obj and pick.element.startswith("Face"):
            # a wall of the same hole offers the hole itself (both ends, half-way): take it
            for c in self._candidates(pick):
                if c.get("radius") and (c["point"] - hot["point"]).Length < 1e-6:
                    return False
        try:
            look = App.Vector(self.view.getViewDirection())
            return (pick.point - hot["point"]).dot(look) > 1e-6
        except Exception:
            return False

    def _into_hole(self, pick):
        """The pointer left the face for the inside of one of that face's holes (nothing under
        it, or a part behind the hole): the hole is the one the click takes, though another
        dot of the face was lit (the pointer came from further away than the hole reaches).
        A screw put through a wall's hole is jointed to the wall, the first part the hole
        goes through (the nearest along the view), not to what is seen through it (replay
        13: Duplicate With Joints in the Steam Side Wall's hole took the gasket behind it,
        and its centre: the copy stood on the turbine's axis). False otherwise; when True
        the hole's centre is lit by _choose (the pointer is inside it)."""
        mine = self.pick
        if mine is None or not self.candidates:
            return False
        if pick is not None and pick.obj is mine.obj:
            return False  # (the same body: a wall of the hole offers the hole itself)
        try:
            look = App.Vector(self.view.getViewDirection())
        except Exception:
            return False
        for snap in self.candidates:
            if not snap.get("radius") or not self._through_opening(snap, strict=True):
                continue
            if pick is None or pick.point is None:
                return True
            if (pick.point - snap["point"]).dot(look) > 1e-6:
                return True  # (what is under the pointer lies behind the hole's opening)
        return False

    def _through_opening(self, hot, strict=False):
        """The pointer looks through the round opening itself: its ray crosses the circle's
        own plane inside the circle. On the screen a rim seen at a slant is an ellipse far
        narrower than its radius; a pointer beside it, on a part behind, is not "in the
        hole" (the book's Pizza Cutter: the pointer crossed the End Cap's rim on its way to
        the blade's bore, and the click on the blade took the End Cap's centre). True when
        it cannot be told (a rim seen edge-on), unless `strict`."""
        from . import hole_snaps_core

        try:
            radius = float(hot.get("radius") or 0.0)
            frame = hot.get("frame")
            if radius <= 0 or frame is None or self.position is None:
                return not strict
            normal = frame.Rotation.multVec(App.Vector(0, 0, 1))
            look = App.Vector(self.view.getViewDirection())
            along = normal.dot(look)
            if abs(along) < 1e-3:
                return not strict
            start = App.Vector(*self.view.getPoint(int(self.position[0]), int(self.position[1])))
            centre = App.Vector(hot["point"])
            crossing = start + look * ((centre - start).dot(normal) / along)
            # (a hole of a few pixels keeps the few pixels around its centre)
            reach = max(radius, hole_snaps_core.MIN_ZONE_PIXELS * self._scale(centre))
            return (crossing - centre).Length <= reach
        except Exception:
            return not strict

    def _scale(self, point):
        try:
            from .taskui import mm_per_pixel

            return max(mm_per_pixel(self.view, point), 1e-9)
        except Exception:
            return 0.1

    def _zone(self, snap, scale=None):
        from . import hole_snaps_core

        radius = float(snap.get("radius") or 0.0)
        if radius <= 0:
            return None
        scale = scale if scale is not None else self._scale(snap["point"])
        return hole_snaps_core.zone_pixels(radius / scale)

    def _pixels(self):
        out = []
        for snap in self.candidates:
            try:
                out.append(tuple(self.view.getPointOnViewport(snap["point"]))[:2])
            except Exception:
                out.append(None)
        return out

    def _choose(self):
        """The dot a click takes: one right under the pointer, else the hole the pointer is
        in or around, else the nearest (within `reach`), else the first."""
        from . import hole_snaps_core

        pixels = self._pixels()
        self._last_pixels = pixels
        scale = None
        rows = []
        for snap, pixel in zip(self.candidates, pixels):
            zone = None
            if snap.get("radius"):
                if scale is None:
                    scale = self._scale(snap["point"])
                zone = self._zone(snap, scale)
            rows.append((pixel, zone))
        index = hole_snaps_core.choose_hot(rows, self.position, self.reach)
        return self.candidates[index if index is not None else 0]

    def _visible(self, hot):
        """Indices of the dots drawn: the lit one, the first (the face's centre), the dots
        near the pointer; of the holes only the lit one's (or the nearest's)."""
        pixels = getattr(self, "_last_pixels", None) or self._pixels()
        near = []
        nearest_hole = None
        for i, (snap, pixel) in enumerate(zip(self.candidates, pixels)):
            if pixel is None:
                continue
            d = math.hypot(pixel[0] - self.position[0], pixel[1] - self.position[1])
            if snap.get("radius"):
                if nearest_hole is None or d < nearest_hole[0]:
                    nearest_hole = (d, i)
                continue
            if d <= DRAWN_PIXELS:
                near.append((d, i))
        near.sort()
        keep = {0}
        keep.update(i for _d, i in near[:DRAWN_MAX])
        if hot is not None and hot.get("radius"):
            keep.update(
                i for i, s in enumerate(self.candidates) if s.get("radius") and _same_hole(s, hot)
            )
        elif nearest_hole is not None:
            keep.add(nearest_hole[1])
        for i, snap in enumerate(self.candidates):
            if snap is hot:
                keep.add(i)
        return tuple(sorted(keep))

    def _pick_from(self, info):
        if not info or not info.get("Object"):
            return None
        doc = App.getDocument(info.get("Document")) if info.get("Document") else App.ActiveDocument
        if doc is None:
            return None
        root = info.get("ParentObject")
        sub = info.get("SubName") or ""
        if root is None:
            root = doc.getObject(info.get("Object"))
            sub = info.get("Component") or ""
        elif isinstance(root, str):
            root = doc.getObject(root)
        if root is None:
            return None
        point = App.Vector(info["x"], info["y"], info["z"])
        return joints.resolve_selection(root, sub, point)

    # -- results -----------------------------------------------------------------------------------
    def current(self):
        """(pick, hot snap) under the mouse now, or (None, None)."""
        if self.pick is None or self.hot is None:
            return None, None
        return self.pick, self.hot

    def held(self):
        """(pick, snap) a click takes whatever it lands on: the face Ctrl keeps, or the hole
        the pointer went into; None otherwise (and once the pointer left the 3D view: a
        click in the browser is the browser's)."""
        if (self.locked or self.holding) and self.pick is not None and self.hot is not None:
            if self._pointer_in_view():
                return self.pick, self.hot
        return None

    def _pointer_in_view(self):
        try:
            from .taskui import view_widget

            gl = view_widget()
            if gl is None:
                return True
            return gl.rect().contains(gl.mapFromGlobal(pointer.global_pos()))
        except Exception:
            return True

    def snap_for(self, pick, point):
        """The snap a click on `pick` takes: the highlighted one when the mouse is on that
        element (or Ctrl / a hole keeps it), else the one nearest the clicked point."""
        held = self.held()
        if held is not None:
            return held[1]
        if (
            self.pick is not None
            and self.hot is not None
            and self.pick.part is pick.part
            and self.pick.obj is pick.obj
            and (self.pick.element == pick.element or self._pressed_where_lit())
        ):
            return self.hot
        found = self._candidates(pick)
        return joints.nearest_snap(found, point)

    def _pressed_where_lit(self):
        """True when the click came down on the pixel the lit dot was chosen for. The dot
        that is lit is the dot a click takes: the hover looks a few pixels around the
        pointer for an edge, FreeCAD's own selection of the same click does not, so a click
        on a round wall next to its rim was the wall's while the rim's centre was lit, and
        took the dot nearest in space instead (the end of the arc: the book's Strandbeest,
        "Joint (J) to close the loop ... hovering picks the wrong one"; wave 7, replay-f)."""
        from . import hole_snaps_core

        if self._choices != _listed_choices():
            return False  # (the press opened the Select Other list: its row was chosen)
        return hole_snaps_core.same_pixel(self._pressed, self._looked)

    def pick_of(self, pick, snap):
        """The pick `snap` belongs to: the one its dot was lit on when it is the lit dot, not the
        element FreeCAD selected with the same click. Kept with the other element (the far rim
        of a hole seen at a slant, its near edge lit), the joint looked for "the centre" of that
        one from then on: its zero stood elsewhere, and the first limit moved the part there (the
        Tesla Turbine's side wall went 3.8 mm off after Flip and OK)."""
        if snap is not None and snap is self.hot and self.pick is not None:
            if self.pick.element != pick.element:
                return self.pick
        return pick

    # -- drawing -----------------------------------------------------------------------------------
    def _size(self):
        try:
            from .taskui import handle_size_at

            return handle_size_at(self.view, self.hot["point"], pixels=28, lo=0.5)
        except Exception:
            return 3.0

    def _draw(self):
        coin = self.coin
        self.switch.removeAllChildren()
        size = self._size()
        shown = self._drawn if self._drawn is not None else range(len(self.candidates))
        for i in shown:
            if i >= len(self.candidates):
                continue
            snap = self.candidates[i]
            hot = snap is self.hot
            sep = coin.SoSeparator()
            material = coin.SoMaterial()
            colour = SNAP_HOT if hot else SNAP
            material.diffuseColor.setValue(*colour)
            material.emissiveColor.setValue(*[c * 0.6 for c in colour])
            move = coin.SoTranslation()
            p = snap["point"]
            move.translation.setValue(p.x, p.y, p.z)
            ball = coin.SoSphere()
            ball.radius.setValue(size * (0.13 if hot else 0.08))
            sep.addChild(material)
            sep.addChild(move)
            sep.addChild(ball)
            self.switch.addChild(sep)
        if self.hot is not None:
            self.switch.addChild(self._triad(self.hot["frame"], size))

    def _triad(self, frame, size):
        coin = self.coin
        sep = coin.SoSeparator()
        style = coin.SoDrawStyle()
        style.lineWidth = 2.5
        sep.addChild(style)
        base = frame.Base
        for i, colour in enumerate(AXIS_COLORS):
            axis = frame.Rotation.multVec(App.Vector(*[1.0 if j == i else 0.0 for j in range(3)]))
            tip = base + axis * (size * (1.0 if i == 2 else 0.7))
            material = coin.SoMaterial()
            material.diffuseColor.setValue(*colour)
            material.emissiveColor.setValue(*colour)
            coords = coin.SoCoordinate3()
            coords.point.setValues(0, 2, [(base.x, base.y, base.z), (tip.x, tip.y, tip.z)])
            line = coin.SoLineSet()
            line.numVertices.setValue(2)
            sep.addChild(material)
            sep.addChild(coords)
            sep.addChild(line)
        return sep

    def clear(self, keep_key=False):
        if not keep_key:
            self.key = None
            self.pick = None
            self.candidates = []
        self.hot = None
        self.holding = False
        self._drawn = None
        try:
            self.switch.removeAllChildren()
        except Exception:
            pass

    def remove(self):
        try:
            self.timer.stop()
        except Exception:
            pass
        if self.callback is not None:
            try:
                self.view.removeEventCallback("SoLocation2Event", self.callback)
            except Exception:
                pass
            self.callback = None
        if self.button_callback is not None:
            try:
                self.view.removeEventCallback("SoMouseButtonEvent", self.button_callback)
            except Exception:
                pass
            self.button_callback = None
        self.on_click = None
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass


def _listed_choices():
    try:
        from . import selection_ui

        return selection_ui.listed_choices()
    except Exception:
        return 0


def _same_hole(a, b):
    """Two hole dots of one hole (its centre on each face, half-way): on one line along the
    hole."""
    try:
        if a is b:
            return True
        d = b["point"] - a["point"]
        if d.Length < 1e-9:
            return True
        axis = a.get("axis")
        if axis is None and a.get("frame") is not None:
            axis = a["frame"].Rotation.multVec(App.Vector(0, 0, 1))
        if axis is None or axis.Length < 1e-12:
            return False
        axis = App.Vector(axis).normalize()
        across = d - axis * d.dot(axis)
        return across.Length < 1e-6 * max(1.0, float(a.get("radius") or 1.0))
    except Exception:
        return False


class Marker:
    """The triad of a joint origin already picked (stays while the dialog waits for the
    second click), drawn like the hover's."""

    def __init__(self, view, frame, size):
        from pivy import coin

        self.view = view
        self.root = coin.SoAnnotation()
        style = coin.SoPickStyle()
        style.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(style)
        hover = SnapHover.__new__(SnapHover)
        hover.coin = coin
        self.root.addChild(hover._triad(frame, size))
        view.getSceneGraph().addChild(self.root)

    def remove(self):
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass


# -- animation -------------------------------------------------------------------------------------
class Animator:
    """Plays a joint through its freedom and back (Fusion's preview after the second pick,
    the Animate button, Animate Joint). Every frame starts from where the parts stood when
    the animation began, so nothing drifts; stop() puts them back exactly."""

    def __init__(self, joint, on_done=None, loop=False, alone=False, motions=None):
        """`alone`: only the joint's own component moves, as if nothing else held it (no
        other joint, no motion link, no contact: Fusion's Animate Joint and Preview Motion);
        else everything tied to it follows (Animate Joint Relationships). `motions`: the
        degrees of motion played ("angle", "slide"); None plays all the joint has."""
        self.joint = joint
        self.doc = joint.Document
        self.on_done = on_done
        self.loop = loop
        self.alone = bool(alone)
        self.motions = tuple(motions) if motions else None
        self.error = ""
        self.start_places = joints.placements(self.doc)
        self.angle0, self.slide0 = joints.value(joint)
        self.span = core.default_span(joints.part_size(joints.part1(joint)))
        self.path = None
        self.watch = None  # contact.Watcher of a Ball or Planar joint
        self.clock = time.perf_counter  # (a test plays it by a clock of its own)
        self.started = self.clock()
        self.timer = QtCore.QTimer()
        self.timer.setInterval(ANIMATION_MS)
        self.timer.timeout.connect(self._tick)
        self.running = False

    def start(self):
        """False when the joint cannot move (rigid, or both sides grounded: `error` says)."""
        self.error = ""
        if joints.fusion_type(self.joint) == "rigid":
            return False
        try:
            if not self.alone:
                joints.driven_part(self.joint)
        except Exception as exc:
            self.error = str(exc)
            return False
        self.running = True
        self.started = self.clock()
        doc_epoch.in_motion(self, True)
        self.timer.start()
        return True

    def _tick(self):
        from . import contact, contact_progress

        try:
            if not self.running or contact_progress.busy():
                return  # stopped: a tick that was already on its way moves nothing
            if self.joint.Document is None:
                self.stop()
                return
            elapsed = self.clock() - self.started
            phase = (elapsed / ANIMATION_SECONDS) % 1.0
            if elapsed >= ANIMATION_SECONDS and not self.loop:
                self.stop()
                return
            now = self.clock()
            joints.apply_placements(self.doc, self.start_places)
            kind = joints.fusion_type(self.joint)
            lim = joints.limits(self.joint) if self.alone else joints.reach_limits(self.joint)
            if kind in ("ball", "planar"):
                joints.wobble(self.joint, phase, self.span, alone=self.alone)
                if not self.alone:
                    joints.solve(self.doc)
                    self._stop_at_contact()
            else:
                angle = slide = None
                wanted = self.motions
                if kind in core.HAS_ANGLE and (wanted is None or "angle" in wanted):
                    a = lim["angle"]
                    angle = core.sweep(phase, self.angle0, a["min"], a["max"], 90.0)
                if kind in core.HAS_DISTANCE and (wanted is None or "slide" in wanted):
                    s = lim["slide"]
                    slide = core.sweep(phase, self.slide0, s["min"], s["max"], self.span)
                if self.alone:
                    joints.drive_alone(self.joint, angle=angle, slide=slide)
                else:
                    self._drive(angle, slide)
            if self.clock() - now > STANDS_S:  # (it goes on from here, not where it would be by now)
                self.started += self.clock() - now
        except contact.CalledOff:
            self.stop()
        except Exception as exc:
            warn("joint animation: %s" % exc)
            self.stop()

    def _drive(self, angle, slide):
        """The joint goes there with everything tied to it; with contact on (Fusion) only as far
        as the parts let it. A closed loop keeps to one way through all the frames."""
        if self.path is None:
            self.path = joints.loop_path(self.joint) or False
        if self.path:
            self.path.go(*joints.clamp_values(self.joint, angle, slide))
        else:
            joints.drive(self.joint, angle=angle, slide=slide)

    def _stop_at_contact(self):
        """A Ball or Planar joint's play with contact on: where parts would run into each other
        they wait at the last free place."""
        from . import contact

        if self.watch is None:
            pairs = contact.pairs_between(self.doc, contact.moved_by(self.joint))
            now = joints.placements(self.doc)
            joints.apply_placements(self.doc, self.start_places)
            self.watch = contact.Watcher(pairs)
            joints.apply_placements(self.doc, now)
            self.last_free = self.start_places
        if not self.watch:
            return
        if self.watch.blocked() is None:
            self.last_free = joints.placements(self.doc)
        else:
            joints.apply_placements(self.doc, self.last_free)

    def stop(self):
        was = self.running
        self.running = False
        doc_epoch.in_motion(self, False)
        try:
            self.timer.stop()
        except Exception:
            pass
        if was:
            try:
                if self.joint.Document is not None:
                    joints.apply_placements(self.doc, self.start_places)
                    joints.solve(self.doc)
            except Exception as exc:
                warn("joint animation: %s" % exc)
            if self.on_done is not None:
                try:
                    self.on_done()
                except Exception:
                    pass


_STANDALONE = {"animator": None, "shortcut": None}


def animate_relationships(joint, loop=True):
    """Fusion's Animate Joint Relationships (browser right-click): the joint plays with
    everything that affects its components: the other joints, motion links, grounds and
    contact sets. Until Esc or another command."""
    return animate(joint, loop, alone=False)


def animate(joint, loop=True, alone=True):
    """Fusion's Animate Joint (browser right-click): this joint alone, as if no other joint
    or relationship held its components (`alone`; Animate Joint Relationships passes
    False). Plays until Esc or another command; the components then stand where they
    were."""
    stop_animation()
    if not commands.finish_open_dialog():  # a command in progress ends (and its Esc with it)
        return None
    if joint is None or joints.fusion_type(joint) == "rigid":
        commands.tell(tr("A rigid joint has no motion to animate."))
        return None
    if joints.rolled_back(joint) or joints.lost_reference(joint):
        commands.tell(
            tr("{joint} cannot move now: the history marker stands before it.", joint=joint.Label)
            if joints.rolled_back(joint)
            else tr(
                "{joint} cannot move now: it lost the face or edge it was made on (Edit Joint, pick it again).",
                joint=joint.Label,
            )
        )
        return None
    if joints.is_locked(joint):
        commands.tell(joints.locked_text(joint))
        return None
    animator = Animator(joint, on_done=stop_animation, loop=loop, alone=alone)
    if not animator.start():
        if animator.error:
            commands.tell(animator.error)
        return None
    _STANDALONE["animator"] = animator
    try:
        shortcut = QtGui.QShortcut(QtGui.QKeySequence(QtCore.Qt.Key_Escape), Gui.getMainWindow())
        shortcut.activated.connect(lambda: QtCore.QTimer.singleShot(0, stop_animation))
        _STANDALONE["shortcut"] = shortcut
    except Exception:
        pass
    log(
        "animating %s %s (Esc stops it)"
        % (joint.Label, "alone" if alone else "with its relationships")
    )
    return animator


def stop_animation():
    animator, _STANDALONE["animator"] = _STANDALONE["animator"], None
    shortcut, _STANDALONE["shortcut"] = _STANDALONE["shortcut"], None
    if shortcut is not None:
        try:
            shortcut.setEnabled(False)
            shortcut.setParent(None)
            shortcut.deleteLater()
        except Exception:
            pass
    if animator is not None:
        animator.on_done = None
        animator.stop()


# -- a shared base for the joint dialogs -----------------------------------------------------------
class _JointsPanel(BodyPanel):
    """BodyPanel with raw (unresolved) picks, a selection gate and the snap hover."""

    hover_boxes = ()  # names of the selection boxes that take a snap point

    def __init__(self, doc, transaction, editing=False):
        self.hover = None
        self.gate = None
        self.markers = []
        self.animator = None
        self.notice = ""  # a refusal to show until the next good pick
        self.transaction_name = transaction
        self.changes = moved_parts.Step(doc)  # what the dialog changes: mostly only places and joints
        moved_parts.watch_history()
        super().__init__(doc, transaction, editing)
        stop_animation()
        try:
            self.gate = _Gate(self)
            Gui.Selection.addSelectionGate(self.gate, Gui.Selection.ResolveMode.NoResolve)
        except Exception as exc:
            warn("%s: selection filter unavailable: %s" % (self.title, exc))
            self.gate = None
        try:
            self.hover = SnapHover(self.view, self.allow_hover)
            self.hover.on_click = self._held_click
        except Exception as exc:
            warn("%s: snap points unavailable: %s" % (self.title, exc))
            self.hover = None

    # -- picks -------------------------------------------------------------------------------------
    def allow_raw(self, root, sub):
        pick = joints.resolve_selection(root, sub)
        if pick is None:
            return self.allow_object(root)
        return self.allow_click(pick)

    def allow_object(self, obj):
        """A whole object clicked in the browser (no element)."""
        return False

    def allow_pick(self, pick):
        """What the dialog takes (and lights up on hover)."""
        return True

    def allow_click(self, pick):
        """What the selection filter lets through; a dialog may take more than allow_pick so
        it can say why a click is refused."""
        return self.allow_pick(pick)

    def allow_hover(self, pick):
        return self.active in self.hover_boxes and self.allow_pick(pick)

    def restart(self):
        """Take back everything the dialog changed so far (a joint being made, the component
        it moved, the ground it added) and keep waiting in a fresh undo step."""
        self.stop_animation()
        try:
            preview.end_transaction(self.doc, abort=True)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
        self.doc.openTransaction(self.transaction_name)
        self.rebuild()

    def rebuild(self):
        """Nothing is computed when a component moves or a joint is made (moved_parts), as in
        Fusion: in a design of 90 components each step of Drive Joints' slider took a second."""
        if not self.changes.settle(more=True):
            super().rebuild()

    def refuse(self, text):
        """Show why a click was refused; it stays until the next good pick."""
        self.notice = text
        self.message.setText("⚠ " + text)

    def took(self):
        """A good pick: the refusal goes."""
        self.notice = ""
        self.message.setText("")

    def show_status(self):
        super().show_status()
        if self.notice and not self.error:
            self.message.setText("⚠ " + self.notice)

    def _selection_changed(self):
        if self._closed:
            return
        try:
            entries = _selection_entries(self.doc)
            if not entries:
                return
            self._syncing = True
            try:
                Gui.Selection.clearSelection()
            finally:
                self._syncing = False
            if time.time() < self._busy_until:
                return
            drag = getattr(self, "limit_drag", None)
            if drag is not None and drag.busy():
                # FreeCAD also takes the press on the limits' drag handle as a click on the
                # part behind it: not a new pick (it made the joint anew, back at 0)
                return
            held = self._held()
            if held is not None:  # Ctrl kept a face, or the pointer is in a hole
                self._take_held(*held)
                return
            for root, sub, point in entries:
                self.picked_raw(root, sub, point)
        except Exception as exc:
            warn("%s pick: %s" % (self.title, exc))

    def _held(self):
        """(pick, snap) the hover holds for the box waiting (Ctrl's face, the hole the
        pointer is in), or None."""
        hover = self.hover
        if hover is None or not hover.enabled or self.active not in self.hover_boxes:
            return None
        return hover.held()

    def _take_held(self, pick, snap):
        """A click while the hover holds a snap: it is taken on the element its dots belong
        to, whatever the click landed on (Fusion's Ctrl lock; Fission 180's hole centres)."""
        sub = pick.ref[1][0] if pick.ref and pick.ref[1] else pick.element
        self.picked_raw(pick.part, sub, App.Vector(snap["point"]))

    def _held_click(self, pick, snap):
        """A click into a hole where nothing is under the pointer (the hover's own click)."""
        if self._closed or self._held() is None:
            return
        try:
            self._take_held(pick, snap)
        except Exception as exc:
            warn("%s pick: %s" % (self.title, exc))

    def start_from_selection(self):
        entries = _selection_entries(self.doc)
        self._syncing = True
        try:
            Gui.Selection.clearSelection()
        finally:
            self._syncing = False
        for root, sub, point in entries:
            try:
                self.picked_raw(root, sub, point)
            except Exception as exc:
                warn("%s pick: %s" % (self.title, exc))
        return bool(entries)

    def picked_raw(self, root, sub, point):
        """A click: a part's element (Pick) or a whole object (browser row)."""

    def snap_for(self, pick, point):
        slot = self.slot_of(self.active) if self.active else None
        if self.hover is not None and (slot is None or slot.mode != "twofaces"):
            return self.hover.snap_for(pick, point)
        if slot is not None and slot.mode == "twofaces":
            if self.hover is not None and self.hover.source is not None:
                hot = self.hover.snap_for(pick, point)
                if hot is not None and hot.get("record"):
                    return hot
            return joints.nearest_snap(slot.candidates(pick), point)
        return joints.nearest_snap(joints.snap_candidates(pick), point)

    def pick_of(self, pick, snap):
        """The pick a snap belongs to (SnapHover.pick_of)."""
        return self.hover.pick_of(pick, snap) if self.hover is not None else pick

    def activated(self, name):
        if self.hover is not None:
            slot = self.slot_of(name)
            source = slot.candidates if slot is not None and slot.mode == "twofaces" else None
            self.hover.source = source
            self.hover.clear()  # a new box looks afresh (Ctrl's face was the last box's)
            self.hover.set_enabled(name in self.hover_boxes)

    def slot_of(self, box):
        """The PositionSlot a selection box belongs to, or None."""
        for slot in getattr(self, "slots", {}).values():
            if slot.owns(box):
                return slot
        return None

    def take_position(self, name, box, pick, point):
        """A click for position slot `name` in box `box`: (pick, snap) once the position is
        complete, else None (the next box waits, or a refusal says why)."""
        slot = self.slots[name]
        if box != name:
            why = slot.take(box, pick)
            if why:
                self.refuse(why)
                return None
            self.took()
            following = slot.next_box(box)
            if following is not None:
                self.activate(following)
                return None
            try:
                return slot.picks[0], slot.snap()
            except joints.JointError as exc:
                slot.clear(box)
                self.refuse(str(exc))
                return None
        snap = self.snap_for(pick, point)
        if snap is None:
            self.info.setText(tr("No snap point there; try a face, an edge or a corner."))
            return None
        pick = self.pick_of(pick, snap)
        if slot.mode == "twofaces":
            if not slot.ready():
                self.refuse(tr("Pick the two faces first (Plane 1 and Plane 2)."))
                self.activate(slot.first_box() if slot.picks[0] is None else name + "_b")
                return None
            if pick.obj is not slot.picks[0].obj:
                self.refuse(
                    tr("Pick the snap point on {body}, where the two faces are.", body=slot.picks[0].obj.Label)
                )
                return None
            try:
                snap = slot.snap(pick, snap)
            except joints.JointError as exc:
                self.refuse(str(exc))
                return None
        return pick, snap

    def slot_mode_changed(self, slot):
        """A slot's Mode changed: its picks go and its first box waits."""
        self.cleared(slot.name)
        self.activate(slot.first_box())
        self.changed()

    # -- markers -----------------------------------------------------------------------------------
    def show_marker(self, frame):
        try:
            from .taskui import handle_size_at

            size = handle_size_at(self.view, frame.Base, pixels=28, lo=0.5)
            self.markers.append(Marker(self.view, frame, size))
        except Exception as exc:
            warn("%s marker: %s" % (self.title, exc))

    def clear_markers(self):
        for marker in self.markers:
            marker.remove()
        self.markers = []

    # -- animation ---------------------------------------------------------------------------------
    def stop_animation(self):
        animator, self.animator = self.animator, None
        if animator is not None:
            animator.on_done = None
            animator.stop()
        for limits in (getattr(self, "angle_limits", None), getattr(self, "slide_limits", None)):
            if limits is not None:
                limits.stop_preview()

    def preview_motion(self, limits, on):
        """A limits group's Preview Motion button (Fusion): its motion plays between its
        limits, alone, or with all the joint's motions and what is tied to it when With All
        Limits is ticked. Pressed again (or Esc, OK, any change) it stops and the
        components stand where they were."""
        mine = self.animator is not None and getattr(self.animator, "limits", None) is limits
        if not on:
            if mine:
                self.stop_animation()
            return
        self.stop_animation()
        if self._closed:
            return
        if self.dirty:  # what was just typed goes onto the joint first
            self._timer.stop()
            self._recompute()
        joint = getattr(self, "joint", None)
        if joint is None or joints.fusion_type(joint) == "rigid" or self.error:
            limits.stop_preview()
            self.info.setText(tr("Pick the joint's components (and its position) first."))
            return
        everything = limits.all_limits.isChecked()
        motion = "angle" if limits.unit == "deg" else "slide"
        animator = Animator(
            joint,
            on_done=self._preview_done,
            loop=True,
            alone=not everything,
            motions=None if everything else (motion,),
        )
        animator.limits = limits
        self.animator = animator
        if not animator.start():
            self.animator = None
            limits.stop_preview()
            if animator.error:
                self.message.setText("⚠ " + animator.error)
            return
        limits.preview.blockSignals(True)
        limits.preview.setChecked(True)
        limits.preview.blockSignals(False)

    def _preview_done(self):
        self.animator = None
        for limits in (getattr(self, "angle_limits", None), getattr(self, "slide_limits", None)):
            if limits is not None:
                limits.stop_preview()

    def changed(self):
        self.stop_animation()
        super().changed()

    def accept(self):
        """OK. A refusal is said next to the mouse too (the book parity report: an OK the
        dialog refused in its message line went unnoticed, and the joint looked made)."""
        self.stop_animation()
        was_closed = self._closed
        done = super().accept()
        if not done and not was_closed and not getattr(self, "_finishing", False):
            said = self.message.text().lstrip("⚠ ").strip()
            if said:
                commands.tell(tr("{command} is not finished: {reason}", command=self.title, reason=said))
        return done

    def reject(self):
        self.stop_animation()
        return super().reject()

    def finish(self):
        """Another command starts: this one is kept if it is complete, else cancelled, and
        then it says so (it used to vanish without a word, with the type or the limits
        just chosen)."""
        if self._closed:
            return
        self._finishing = True
        try:
            done = self.accept()
        finally:
            self._finishing = False
        if done:
            return
        said = self.message.text().lstrip("⚠ ").strip()
        self.reject()
        commands.tell(
            tr("{command} was cancelled: {reason}", command=self.title, reason=said)
            if said
            else tr("{command} was cancelled (it was not finished).", command=self.title)
        )

    # -- OK of an edit: the later steps come back inside the edit's undo step ------------------
    def left_as_it_was(self):
        """OK of an edit that changed nothing, with the parts where the joints put them last and no Rest value
        to go to: its undo step is given up (edit_rollback) and nothing is computed or solved again. (Where the
        marker stayed when the dialog opened, nobody watched what changed: the step is kept.)"""
        try:
            from . import edit_rollback

            joint = getattr(self, "joint", None)
            if joint is not None and joints.has_rest(joint):
                return False
            if not joints.is_baseline(self.doc):
                return False  # (Revert goes to where they stand now: that is written down)
            edit_rollback.restore(self.doc)  # (something changed: the marker goes back, as roll_forward does it)
            return edit_rollback.given_up(self.doc)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
            return False

    def roll_forward(self):
        """OK while the history marker stood at the step being edited: the marker goes back
        where it was now, still inside this undo step; the joints after it find their parts
        again and take them along (a wheel held on a shaft whose joint was edited follows
        the shaft), and only then are the positions remembered. Left to the watch a moment
        after the dialog, that move was outside the undo step and the next joint command
        asked whether to capture it."""
        try:
            from . import edit_rollback

            edit_rollback.restore(self.doc, always=True)
            preview.catch_up(self.doc)
            joints.forget_marker(self.doc)
            joints.repair_references(self.doc)
            joints.note_lost(self.doc)
            with stood.caused_by(self.doc, getattr(self, "joint", None), joint=True):  # (what the edit takes along)
                joints.follow_geometry(self.doc)
                if joints.needs_solve(self.doc):
                    joints.solve(self.doc)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    # -- dragging the joint to set its limits (joints_limit_drag) ---------------------------------
    def _start_limit_drag(self):
        try:
            from . import joints_limit_drag

            self.limit_drag = joints_limit_drag.LimitDrag(self)
        except Exception as exc:
            warn("%s: limit drag unavailable: %s" % (self.title, exc))
            self.limit_drag = None

    def _update_limit_drag(self):
        drag = getattr(self, "limit_drag", None)
        if drag is not None:
            drag.update()

    # -- closing -----------------------------------------------------------------------------------
    def remove_handles(self):
        drag, self.limit_drag = getattr(self, "limit_drag", None), None
        if drag is not None:
            drag.close()
        self.stop_animation()
        self.clear_markers()
        if self.hover is not None:
            self.hover.remove()
            self.hover = None
        if self.gate is not None:
            self.gate.panel = None
            try:
                Gui.Selection.removeSelectionGate()
            except Exception:
                pass
            self.gate = None

    def after_close(self, ok):
        self.changes.drop()
        super().after_close(ok)
        try:
            attach_views(self.doc)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def solve_check(self, code):
        text = joints.solve_message(code)
        if text:
            raise joints.JointError(text)

    # -- form helpers ------------------------------------------------------------------------------
    def form_box(self, layout, name, label, empty=tr("Select")):
        field = hole_common.SelectionField(self, name, empty)
        caption = QtWidgets.QLabel(label)
        layout.addRow(caption, field.widget)
        self.fields[name] = field
        self.captions[name] = caption
        return field

    def form_field(self, layout, label, value, unit, on_change):
        field = DistanceField(value, unit=unit, on_change=on_change)
        caption = QtWidgets.QLabel(label)
        layout.addRow(caption, field.widget)
        return field, caption

    def form_combo(self, layout, label, pairs, current, on_change):
        box = hole_common.combo(pairs, current)
        box.currentIndexChanged.connect(lambda *_: self._guarded(on_change))
        caption = QtWidgets.QLabel(label)
        layout.addRow(caption, box)
        return box, caption


class _Limits:
    """Fusion's motion limits (Minimum / Maximum / Rest, each a check box and a value) for an
    angle or a slide."""

    def __init__(self, panel, layout, unit, on_change):
        self.panel = panel
        self.unit = unit
        self.on_change = on_change
        self.rows = {}
        self.caption = QtWidgets.QLabel(tr("Angle limits") if unit == "deg" else tr("Slide limits"))
        font = self.caption.font()
        font.setBold(True)
        self.caption.setFont(font)
        # Fusion: Flip swaps the minimum and maximum values (there when one of them is on)
        self.flip = QtWidgets.QPushButton(tr("Flip"))
        self.flip.setObjectName("Fission180Joint_%s_flip" % unit)
        self.flip.setToolTip(
            tr("Flip the limits to the other side of the joint's zero (Minimum and Maximum "
            "change places)")
        )
        self.flip.setEnabled(False)
        self.flip.clicked.connect(lambda *_: self._flip())
        layout.addRow(self.caption, self.flip)
        for key, label in self.NAMES.items():
            check = QtWidgets.QCheckBox(label)
            check.setObjectName("Fission180Joint_%s_%s" % (unit, key))
            field = DistanceField(0.0, unit=unit, on_change=lambda v: on_change())
            field.widget.setEnabled(False)
            check.toggled.connect(lambda on, k=key: self._toggled(k, on))
            layout.addRow(check, field.widget)
            self.rows[key] = (check, field)
            # a parameter or formula typed here: the limit follows it (joints.LIMIT_PROPS)
            preview.FormulaInput(self, key, field)
        # key -> (formula, the value it gave): a row set another way since (a drag of the
        # limit, Flip) shows another value and is a number again (formulas())
        self._formulas = {}
        self.formula_label = QtWidgets.QLabel("")
        self.formula_label.setObjectName("Fission180Joint_%s_formulas" % unit)
        self.formula_label.setWordWrap(True)
        self.formula_label.setVisible(False)
        layout.addRow(self.formula_label)
        # Fusion: Preview Motion plays this degree of motion alone, without the other
        # relationships; With All Limits plays the joint with all its motions and limits
        self.preview = QtWidgets.QPushButton(tr("Preview Motion"))
        self.preview.setObjectName("Fission180Joint_%s_preview" % unit)
        self.preview.setCheckable(True)
        self.preview.setToolTip(
            tr("Play this motion between its limits (press again or Esc to stop). Alone: "
            "nothing else holds the component back.")
        )
        self.preview.toggled.connect(lambda on: self._preview(on))
        self.all_limits = QtWidgets.QCheckBox(tr("With All Limits"))
        self.all_limits.setObjectName("Fission180Joint_%s_all" % unit)
        self.all_limits.setToolTip(
            tr("Play the joint with all its motions and limits, and everything tied to it")
        )
        self.all_limits.toggled.connect(lambda *_: self._preview(self.preview.isChecked()))
        layout.addRow(self.preview, self.all_limits)

    # -- formulas (preview.FormulaInput calls these; it sees this object as its panel) ---------
    @property
    def doc(self):
        return self.panel.doc

    @property
    def _closed(self):
        return getattr(self.panel, "_closed", True)

    NAMES = {
        "min": tr("Minimum"),
        "max": tr("Maximum"),
        "rest": tr("Rest", about="where a joint stands when nothing moves it"),
    }

    def formulas(self):
        """{key: formula} of the rows that are on and still show what their formula gave."""
        out = {}
        for key, (text, value) in list(self._formulas.items()):
            check, field = self.rows[key]
            if check.isChecked() and abs(field.value() - value) < 1e-6:
                out[key] = text
        return out

    def show_formulas(self):
        try:
            rows = [
                tfmt("{name} = {formula}", name=self.NAMES[k], formula=v)
                for k, v in sorted(self.formulas().items())
            ]
            self.formula_label.setText(tjoin("\n", rows))
            self.formula_label.setVisible(bool(rows) and self.caption.isVisible())
        except Exception as exc:
            warn("joint limits: %s" % exc)

    def formula_typed(self, key, text, value):
        if self._closed:
            return
        self._formulas[key] = (text, float(value))
        self.show_formulas()
        self.on_change()

    def formula_cleared(self, key):
        if self._closed:
            return
        if self._formulas.pop(key, None) is not None:
            self.show_formulas()
            self.on_change()

    def formula_failed(self, key, text):
        if self._closed:
            return
        self.panel.message.setText("⚠ %s" % text)

    def _flip(self):
        """Fusion's Flip: Minimum and Maximum change places, on the other side of the
        joint's zero. The limit values are measured along the joint's own direction, so a
        stop that turned out to be on the wrong side (the cap slides into the handle
        instead of out of it) goes to the other side with one click: Minimum 0 becomes
        Maximum 0, a range 0..60 becomes -60..0; a Rest goes with them."""
        try:
            panel = self.panel
            (cmin, fmin), (cmax, fmax) = self.rows["min"], self.rows["max"]
            crest, frest = self.rows["rest"]
            on_min, on_max = cmin.isChecked(), cmax.isChecked()
            low, high = fmin.value(), fmax.value()
            was, panel._quiet = panel._quiet, True
            try:
                cmin.setChecked(on_max)
                cmax.setChecked(on_min)
                if on_max:
                    fmin.set_value(-high)
                if on_min:
                    fmax.set_value(-low)
                fmin.widget.setEnabled(on_max)
                fmax.widget.setEnabled(on_min)
                if crest.isChecked():
                    frest.set_value(-frest.value())
            finally:
                panel._quiet = was
            self.on_change()
        except Exception as exc:
            warn("joint limits: %s" % exc)

    def _preview(self, on):
        try:
            self.panel.preview_motion(self, bool(on))
        except Exception as exc:
            warn("joint limits: %s" % exc)

    def stop_preview(self):
        """The preview stopped (by the panel): the button comes up without playing again."""
        try:
            if self.preview.isChecked():
                self.preview.blockSignals(True)
                self.preview.setChecked(False)
                self.preview.blockSignals(False)
        except Exception:
            pass

    def _toggled(self, key, on):
        """A limit switched on starts at the joint's value now, so switching it on moves
        nothing until a value is typed. (Where it stands, not where a preview that plays has it:
        ticked in the middle of a swing, Minimum took that place, and after OK the part stood
        there.)"""
        try:
            _check, field = self.rows[key]
            field.widget.setEnabled(on)
            self.flip.setEnabled(self.rows["min"][0].isChecked() or self.rows["max"][0].isChecked())
            if self.panel._quiet:
                return
            joint = getattr(self.panel, "joint", None)
            if on and joint is not None:
                self.panel.stop_animation()
                angle, slide = joints.value(joint)
                field.set_value(round(angle if self.unit == "deg" else slide, 6))
            self.on_change()
        except Exception as exc:
            warn("joint limits: %s" % exc)

    def set_visible(self, shown):
        self.caption.setVisible(shown)
        for check, field in self.rows.values():
            check.setVisible(shown)
            field.widget.setVisible(shown)
        for widget in (self.flip, self.preview, self.all_limits):
            widget.setVisible(shown)
        self.formula_label.setVisible(shown and bool(self.formulas()))

    def values(self):
        out = {}
        for key, (check, field) in self.rows.items():
            out[key] = field.value() if check.isChecked() else None
        return out

    def show(self, data, formulas=None):
        for key, (check, field) in self.rows.items():
            value = data.get(key)
            check.setChecked(value is not None)
            field.widget.setEnabled(value is not None)
            if value is not None:
                field.set_value(value)
        self.flip.setEnabled(data.get("min") is not None or data.get("max") is not None)
        self._formulas = {
            k: (text, float(data[k]))
            for k, text in (formulas or {}).items()
            if data.get(k) is not None
        }
        self.show_formulas()


# -- Joint (J) -------------------------------------------------------------------------------------
class PositionSlot:
    """One joint origin's place in a joint dialog: Fusion's Mode (Simple: a snap point;
    Between Two Faces: two flat faces, then a snap point brought onto the plane between
    them; Two Edge Intersection: two edges, where they meet when extended) with its
    selection boxes. `name` is the snap box ("comp1", "snap"...); the faces / edges go in
    `name`_a and `name`_b."""

    CAPTIONS = {
        "twofaces": (tr("Plane 1"), tr("Plane 2")),
        "twoedges": (tr("Edge 1"), tr("Edge 2")),
        "simple": ("", ""),
    }

    def __init__(self, panel, layout, name, caption, empty=tr("Select snap"), heading=None):
        self.panel = panel
        self.name = name
        self.mode = "simple"
        self.picks = [None, None]
        if heading:
            label = QtWidgets.QLabel(heading)
            font = label.font()
            font.setBold(True)
            label.setFont(font)
            layout.addRow(label)
        pairs = [(core.MODE_TITLES[m], m) for m in core.MODES]
        self.combo, self.combo_caption = panel.form_combo(
            layout, tr("Mode"), pairs, "simple", self._mode_changed
        )
        self.combo.setObjectName("Fission180JointMode_%s" % name)
        panel.form_box(layout, name + "_a", tr("Plane 1"), tr("Select"))
        panel.form_box(layout, name + "_b", tr("Plane 2"), tr("Select"))
        panel.form_box(layout, name, caption, empty)
        self.show()

    @property
    def boxes(self):
        if self.mode == "twofaces":
            return [self.name + "_a", self.name + "_b", self.name]
        if self.mode == "twoedges":
            return [self.name + "_a", self.name + "_b"]
        return [self.name]

    def owns(self, box):
        return box in (self.name, self.name + "_a", self.name + "_b")

    def first_box(self):
        return self.boxes[0]

    def next_box(self, box):
        boxes = self.boxes
        if box in boxes and boxes.index(box) + 1 < len(boxes):
            return boxes[boxes.index(box) + 1]
        return None

    def show(self):
        panel = self.panel
        a, b = self.CAPTIONS[self.mode]
        for suffix, text in (("_a", a), ("_b", b)):
            key = self.name + suffix
            shown = self.mode != "simple"
            panel.fields[key].widget.setVisible(shown)
            panel.captions[key].setVisible(shown)
            panel.captions[key].setText(text)
        shown = self.mode != "twoedges"
        panel.fields[self.name].widget.setVisible(shown)
        panel.captions[self.name].setVisible(shown)

    def set_mode(self, mode, quiet=False):
        self.mode = mode if mode in core.MODES else "simple"
        hole_common.set_combo(self.combo, self.mode)
        self.picks = [None, None]
        for suffix in ("_a", "_b"):
            self.panel.fields[self.name + suffix].set_text("")
        self.show()

    def _mode_changed(self):
        mode = self.combo.currentData()
        if mode == self.mode:
            return
        self.set_mode(mode)
        self.panel.slot_mode_changed(self)

    def take(self, box, pick):
        """A face / edge click for box `name`_a or `name`_b: '' when taken, else why not."""
        index = 0 if box.endswith("_a") else 1
        if self.mode == "twofaces":
            face = None
            try:
                if pick.element.startswith("Face"):
                    face = pick.obj.Shape.getElement(pick.element)
            except Exception:
                face = None
            if face is None or not joints.flat_faces.flat(face):
                return tr("Between Two Faces needs a flat face: click one.")
        elif not pick.element.startswith("Edge"):
            return tr("Two Edge Intersection needs an edge: click one.")
        other = self.picks[1 - index]
        if other is not None:
            if other.obj is not pick.obj:
                return tr("Pick both on {body}.", body=other.obj.Label)
            if other.element == pick.element:
                return (
                    tr("Pick a different face.") if self.mode == "twofaces" else tr("Pick a different edge.")
                )
        self.picks[index] = pick
        self.panel.fields[box].set_text(_label(pick))
        return ""

    def clear(self, box):
        if box.endswith("_a"):
            self.picks[0] = None
        elif box.endswith("_b"):
            self.picks[1] = None
        if self.panel.fields.get(box) is not None and box != self.name:
            self.panel.fields[box].set_text("")

    def ready(self):
        return all(p is not None for p in self.picks)

    def part(self):
        for p in self.picks:
            if p is not None:
                return p.part
        return None

    def candidates(self, pick):
        """The hover's snap points for the snap box of a Between Two Faces position."""
        if self.mode == "twofaces" and self.ready():
            return joints.mode_candidates(self.picks, pick)
        return joints.snap_candidates(pick)

    def snap(self, pick=None, snap=None):
        """The joint origin of a Between Two Faces / Two Edge Intersection position."""
        if self.mode == "twoedges":
            return joints.mode_snap("twoedges", self.picks)
        if snap is not None and snap.get("record"):
            return snap
        return joints.mode_snap("twofaces", self.picks, pick, snap)

    def read(self, joint_ref, record):
        """Show a stored position (editing): its mode and faces / edges."""
        mode = record.get("kind")
        if mode not in ("twofaces", "twoedges"):
            self.set_mode("simple")
            return
        self.set_mode(mode)
        obj = joints.shape_owner(joint_ref) or joint_ref[0]
        names = record.get("faces" if mode == "twofaces" else "edges") or []
        for index, element in enumerate(names[:2]):
            pick = joints.Pick(joint_ref[0], obj, element)
            self.picks[index] = pick
            self.panel.fields[self.name + ("_a", "_b")[index]].set_text(_label(pick))


class _OffsetFormulas:
    """Offset X / Y / Z and Angle take a parameter or a formula ("gap", "gap / 2"), as in
    Fusion, and the joint (or joint origin) follows it after OK (joints.OFFSET_FORMULAS).
    preview.FormulaInput calls formula_typed / formula_cleared / formula_failed."""

    FORMULA_NAMES = {
        "x": tr("Offset X"),
        "y": tr("Offset Y"),
        "z": tr("Offset Z"),
        "angle": tr("Angle"),
    }

    def _formula_inputs(self, layout):
        self._formulas = {}
        for key, field in list(self.offset_fields.items()) + [("angle", self.angle)]:
            preview.FormulaInput(self, key, field)
        self.formulas = QtWidgets.QLabel("")
        self.formulas.setObjectName("Fission180JointFormulas")
        self.formulas.setWordWrap(True)
        self.formulas.setVisible(False)
        layout.addRow(self.formulas)

    def _read_formulas(self, obj):
        self._formulas = joints.offset_formulas(obj)
        self.show_formulas()

    def show_formulas(self):
        label = getattr(self, "formulas", None)
        if label is None:
            return
        rows = [
            tfmt("{name} = {formula}", name=self.FORMULA_NAMES.get(k, k), formula=v)
            for k, v in sorted(self._formulas.items())
            if v
        ]
        label.setText(tjoin("\n", rows))
        label.setVisible(bool(rows))

    def formula_typed(self, key, text, value):
        if self._closed:
            return
        self._formulas[key] = text
        self.show_formulas()
        self._formula_value(key, value)

    def formula_cleared(self, key):
        if self._closed:
            return
        if self._formulas.pop(key, None) is not None:
            self.show_formulas()
            self.changed()  # the formula goes even when the number is the same

    def formula_failed(self, key, text):
        if self._closed:
            return
        self.message.setText("⚠ %s" % text)

    def _formula_value(self, key, value):
        self.changed()


class JointPanel(_OffsetFormulas, _JointsPanel):
    """Fusion's Joint dialog. Component 1 moves onto component 2."""

    title = tr("Joint")
    icon = "joint"
    needs_pick = (NeedsPick,)
    hover_boxes = ("comp1", "comp2")
    # Every box takes a snap on a part (a face, edge or corner, a joint origin): a
    # construction plane or axis drawn in front of a part lets the click and the hover
    # through to it (planes_aside.py; known issue "Construction geometry can be in the way":
    # J took the plane as the joint origin)
    planes_aside = True
    last = None

    def __init__(self, doc, feature=None, show_motion=False):
        self.joint = feature
        self.picks = {"comp1": None, "comp2": None}
        self.snaps = {"comp1": None, "comp2": None}
        self.first = feature is None
        self._announce = ""
        self._pending_animation = False
        self._realign = False  # a Position / type / axis change: the component goes to it
        self._rejoin = False
        self._repicked = set()  # the sides clicked again while editing
        super().__init__(doc, tr("Joint") if feature is None else tr("Edit Joint"), feature is not None)
        JointPanel.last = self
        self.target = feature
        if feature is not None:
            self._read(feature)
            self.activate(self.slots["comp1"].first_box())
            if show_motion:
                self.tabs.setCurrentIndex(1)
            self._ask_lost_side(feature)
        else:
            self.activate("comp1")
            Gui.Selection.clearSelection()  # Fusion's Joint starts with its own picks
        self._start_limit_drag()
        self.tabs.currentChanged.connect(lambda *_: self._guarded(self._update_limit_drag))
        self.dirty = True
        self._timer.stop()
        self._recompute()

    def _ask_lost_side(self, joint):
        """The joint lost the face or edge one side was made on: say which, and let that
        side's box wait for the click that picks it again."""
        try:
            lost = [n for n, i in (("comp1", 0), ("comp2", 1)) if joints.lost_side(joint, i)]
            if not lost:
                return
            self.tabs.setCurrentIndex(0)
            self.activate(self.slots[lost[0]].first_box())
            self.refuse(joints.lost_text(joint))
        except Exception as exc:
            warn("Joint: %s" % exc)

    # -- form --------------------------------------------------------------------------------------
    def build_form(self):
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setObjectName("Fission180JointTabs")
        position = QtWidgets.QWidget()
        motion = QtWidgets.QWidget()
        self.tabs.addTab(position, tr("Position"))
        self.tabs.addTab(motion, tr("Motion"))
        self.layout.addRow(self.tabs)
        pos = QtWidgets.QFormLayout(position)
        # Fusion: each component has its own Mode (Simple / Between Two Faces / Two Edge
        # Intersection) and snap
        self.slots = {
            "comp1": PositionSlot(self, pos, "comp1", tr("Snap", about="noun: the point a joint sits on"), heading=tr("Component 1")),
            "comp2": PositionSlot(self, pos, "comp2", tr("Snap", about="noun: the point a joint sits on"), heading=tr("Component 2")),
        }
        self.mode = self.slots["comp1"].combo  # the first Mode box (older tests look here)
        self.offset_fields = {}
        for key, label in (("x", tr("Offset X")), ("y", tr("Offset Y")), ("z", tr("Offset Z"))):
            field, _ = self.form_field(pos, label, 0.0, "mm", lambda v, k=key: self._offset(k, v))
            self.offset_fields[key] = field
        self.angle, _ = self.form_field(
            pos, tr("Angle"), 0.0, "deg", lambda v: self._offset("angle", v)
        )
        self._formula_inputs(pos)  # (a parameter or formula: the joint follows it)
        self.flip = QtWidgets.QPushButton(tr("Flip"))
        self.flip.setObjectName("Fission180Joint_flip")
        self.flip.setCheckable(True)
        self.flip.setToolTip(tr("Turn component 1 over the joint origin"))
        self.flip.toggled.connect(lambda on: self._guarded(lambda: self._offset("flip", on)))
        pos.addRow(QtWidgets.QLabel(""), self.flip)
        mot = QtWidgets.QFormLayout(motion)
        self.type_box, _ = self.form_combo(mot, tr("Type"), TYPES, "rigid", self._type_changed)
        self.axis_boxes = {}
        for label in AXIS_KEYS:
            pairs = [(core.AXIS_LABELS[a], a) for a in ("z", "x", "y")]
            box, caption = self.form_combo(mot, label, pairs, "z", self._axes_changed)
            self.axis_boxes[label] = (box, caption)
        self.animate = QtWidgets.QPushButton(tr("Animate"))
        self.animate.setObjectName("Fission180Joint_animate")
        self.animate.setCheckable(True)
        self.animate.setToolTip(tr("Play the joint's motion (press again or Esc to stop)"))
        self.animate.toggled.connect(lambda on: self._guarded(lambda: self._animate_toggled(on)))
        mot.addRow(QtWidgets.QLabel(""), self.animate)
        self.angle_limits = _Limits(self, mot, "deg", self._limits_changed)
        self.slide_limits = _Limits(self, mot, "mm", self._limits_changed)
        self._show_type_rows("rigid")

    def _show_type_rows(self, kind):
        wanted = {label: options for label, options in core.AXIS_CHOICES.get(kind, [])}
        for label, (box, caption) in self.axis_boxes.items():
            shown = label in wanted
            box.setVisible(shown)
            caption.setVisible(shown)
            if shown:
                self._quiet = True
                try:
                    current = box.currentData()
                    hole_common.fill_combo(
                        box,
                        [(core.AXIS_LABELS[a], a) for a in wanted[label]],
                        current if current in wanted[label] else wanted[label][0],
                    )
                finally:
                    self._quiet = False
        self.animate.setVisible(kind != "rigid")
        self.angle_limits.set_visible(kind in core.ANGLE_LIMITS)
        self.slide_limits.set_visible(kind in core.LENGTH_LIMITS)

    def _read(self, joint):
        """Show an existing joint's settings."""
        self._quiet = True
        try:
            kind = joints.fusion_type(joint)
            hole_common.set_combo(self.type_box, kind)
            self._show_type_rows(kind)
            data = joints.offsets(joint)
            for key, field in self.offset_fields.items():
                field.set_value(data[key])
            self.angle.set_value(data["angle"])
            self.flip.setChecked(bool(data["flip"]))
            self._read_formulas(joint)
            axes = joints._json(joint, joints.PROPS["axes"], joints.default_axes(kind))
            for label, (box, _c) in self.axis_boxes.items():
                hole_common.set_combo(box, axes.get(AXIS_KEYS[label], "z"))
            lim = joints.limits(joint)
            found = joints.limit_formulas(joint)
            self.angle_limits.show(lim["angle"], found["angle"])
            self.slide_limits.show(lim["slide"], found["slide"])
            for name, index in (("comp1", 0), ("comp2", 1)):
                ref = joint.Reference1 if index == 0 else joint.Reference2
                if ref:
                    obj = joints.shape_owner(ref) or ref[0]
                    record = joints._json(joint, joints.PROPS["snap1" if index == 0 else "snap2"])
                    element = record.get("element") or joints.element_name(ref[1][0])
                    pick = joints.Pick(ref[0], obj, element)
                    self.picks[name] = pick
                    self.snaps[name] = {"kind": record.get("kind"), "at": record.get("at", "")}
                    if record.get("kind") in ("twofaces", "twoedges"):
                        self.snaps[name]["record"] = dict(record)
                        self.snaps[name]["oriented"] = True
                    self.slots[name].read(ref, record)
                    self.fields[name].set_text(
                        _label(pick, self.snaps[name]) if record.get("kind") != "twoedges" else ""
                    )
        finally:
            self._quiet = False

    # -- picks -------------------------------------------------------------------------------------
    def _side(self, box):
        """The component side ("comp1" / "comp2") a selection box fills."""
        return "comp2" if (box or "").startswith("comp2") else "comp1"

    def _side_part(self, side):
        pick = self.picks[side]
        if pick is not None:
            return pick.part
        return self.slots[side].part()

    def allow_pick(self, pick):
        side = self._side(self.active)
        other = self._side_part("comp2" if side == "comp1" else "comp1")
        return other is None or pick.part is not other

    def allow_click(self, pick):
        return pick.part is not None  # the same component again is refused with a message

    def allow_object(self, obj):
        """A joint origin's row in the browser is a snap too (Fusion: pick it anywhere)."""
        return self.active in ("comp1", "comp2") and joints.is_joint_origin(obj)

    def picked_raw(self, root, sub, point):
        pick = joints.resolve_selection(root, sub, point)
        if pick is None:
            return
        if not pick.element and not pick.is_datum():
            self.info.setText(tr("Click a face, edge or corner of the component (a snap point)."))
            return
        box = self.active if self.active and self.slot_of(self.active) else "comp1"
        name = self._side(box)
        other = "comp2" if name == "comp1" else "comp1"
        other_part = self._side_part(other)
        if other_part is not None and other_part is pick.part:
            self.refuse(
                tr("Both picks are on {part}. Pick a point on another component.", part=pick.part.Label)
            )
            return
        slot = self.slots[name]
        if box != name:  # a face / edge of Between Two Faces / Two Edge Intersection
            why = slot.take(box, pick)
            if why:
                self.refuse(why)
                return
            self.took()
            following = slot.next_box(box)
            if following is not None:
                self.activate(following)
                return
            # Two Edge Intersection: both edges picked, the joint origin is where they meet
            try:
                snap = slot.snap()
            except joints.JointError as exc:
                slot.clear(box)
                self.refuse(str(exc))
                return
            self._took_side(name, slot.picks[0], snap)
            return
        snap = self.snap_for(pick, point)
        if snap is None:
            self.info.setText(tr("No snap point there; try a face, an edge or a corner."))
            return
        pick = self.pick_of(pick, snap)
        if slot.mode == "twofaces":
            if not slot.ready():
                self.refuse(tr("Pick the two faces first (Plane 1 and Plane 2)."))
                self.activate(slot.first_box() if slot.picks[0] is None else name + "_b")
                return
            if pick.obj is not slot.picks[0].obj:
                self.refuse(
                    tr("Pick the snap point on {body}, where the two faces are.", body=slot.picks[0].obj.Label)
                )
                return
            try:
                snap = slot.snap(pick, snap)
            except joints.JointError as exc:
                self.refuse(str(exc))
                return
        self._took_side(name, pick, snap)

    def _took_side(self, name, pick, snap):
        """One component's joint origin is known: show it, then wait for the other."""
        self.picks[name] = pick
        self.snaps[name] = snap
        self.fields[name].set_text(_label(pick, snap))
        self.took()
        if name == "comp1":
            self.clear_markers()
            self.show_marker(snap["frame"])
            if self.picks["comp2"] is None:
                self.activate(self.slots["comp2"].first_box())
        else:
            self.clear_markers()
        if self.joint is not None:
            self._rejoin = True
            self._repicked.add(name)
        self.changed()

    def cleared(self, name):
        side = self._side(name)
        slot = self.slots[side]
        if name != side:
            slot.clear(name)
        self.picks[side] = None
        self.snaps[side] = None
        self.fields[side].set_text("")
        self.clear_markers()
        self.stop_animation()
        if self.joint is not None and self.first:
            # the joint being made goes with its picks; the component comes back
            self.joint = None
            self.target = None
            self._announce = ""
            self.restart()

    # -- fields ------------------------------------------------------------------------------------
    def _formula_value(self, key, value):
        self._offset(key, value)

    def _offset(self, key, value):
        if self._quiet or self._closed:
            return
        if self.joint is not None:
            try:
                joints.set_offset(self.joint, **{key: value})
            except Exception as exc:
                self.message.setText("⚠ %s" % str(exc))
                return
        self._realign = True
        self.changed()

    def _type_changed(self):
        kind = self.type_box.currentData()
        self._show_type_rows(kind)
        # Fusion plays the new motion once as soon as the type is picked
        self._pending_animation = self.joint is not None and kind != "rigid"
        self._realign = True
        self.changed()

    def _axes_changed(self):
        self._realign = True
        self.changed()

    def _limits_changed(self):
        self.changed()
        self._update_limit_drag()

    def _animate_toggled(self, on):
        if not on:
            self.stop_animation()
            return
        if self.joint is None:
            self.animate.setChecked(False)
            return
        self._start_animation(loop=True)

    def _start_animation(self, loop=False):
        # the playing one stops; the Animate button keeps the state the person gave it
        _JointsPanel.stop_animation(self)
        if self._closed:
            # the preview a new type asked for, due after OK / Cancel came: it would play
            # outside the joint's undo step and leave the part turned (CI #295)
            return
        if self.joint is None or joints.fusion_type(self.joint) == "rigid":
            return
        self.animator = Animator(self.joint, on_done=self._animation_done, loop=loop)
        if not self.animator.start():
            if self.animator.error:
                self.message.setText("⚠ " + self.animator.error)
            self.animator = None

    def _animation_done(self):
        self.animator = None
        try:
            self.animate.setChecked(False)
        except Exception:
            pass

    def stop_animation(self):
        super().stop_animation()
        try:
            if self.animate.isChecked():
                self.animate.blockSignals(True)
                self.animate.setChecked(False)
                self.animate.blockSignals(False)
        except Exception:
            pass

    # -- the preview -------------------------------------------------------------------------------
    def _waiting(self, name):
        first = name == "comp1"
        slot = self.slots[name]
        if slot.mode == "twofaces":
            if slot.ready():
                return tr("Click a snap point: it is brought onto the plane between the two faces.")
            if first:
                return tr(
                    "Click two flat faces of the first component (the one that will move) (Plane 1, "
                    "Plane 2): the joint origin goes halfway between them."
                )
            return tr(
                "Click two flat faces of the second component (Plane 1, Plane 2): the joint origin goes "
                "halfway between them."
            )
        if slot.mode == "twoedges":
            if first:
                return tr(
                    "Click two edges of the first component (the one that will move): the joint origin "
                    "goes where they meet."
                )
            return tr("Click two edges of the second component: the joint origin goes where they meet.")
        if first:
            return tr("Click a snap point on the first component (the one that will move).")
        return tr("Click a snap point on the second component.")

    def apply(self):
        pick1, pick2 = self.picks["comp1"], self.picks["comp2"]
        kind = self.type_box.currentData()
        if pick1 is None:
            raise NeedsPick(self._waiting("comp1"))
        if pick2 is None:
            raise NeedsPick(self._waiting("comp2"))
        offset = {k: f.value() for k, f in self.offset_fields.items()}
        offset["angle"] = self.angle.value()
        offset["flip"] = self.flip.isChecked()
        axes = {}
        for label, (box, _c) in self.axis_boxes.items():
            if not box.isHidden():  # shown for this type (the Motion tab may be behind)
                axes[AXIS_KEYS[label]] = box.currentData()
        made = False
        if self.joint is None:
            freed = ""
            if self.first and joints.is_grounded(pick1.part):
                # Fusion: "if it is the first component that you select, it is automatically
                # ungrounded from parent" (the first component is the one that moves); the
                # second keeps its ground. Inside this undo step: Cancel grounds it again.
                joints.unground(pick1.part)
                freed = (
                    tr("{part} was grounded to its parent: it is ungrounded so that it can move onto "
                    "{target} (the first component picked is the one that moves).", part=pick1.part.Label, target=pick2.part.Label)
                )
                log(freed)
            self.joint = joints.create_joint(
                self.doc, kind, pick1, self.snaps["comp1"], pick2, self.snaps["comp2"], offset, axes
            )
            self.target = self.joint
            made = True
            self._announce = freed
        else:
            if self._rejoin:
                self._rejoin = False
                # only the side(s) clicked again get a new record: the other keeps what it
                # remembers of its face (where it is, its heading, its hole)
                again = self._repicked or {"comp1", "comp2"}
                for name, key, pick in (("comp1", "snap1", pick1), ("comp2", "snap2", pick2)):
                    if name in again:
                        joints._set_json(
                            self.joint,
                            joints.PROPS[key],
                            joints.snap_record(pick, self.snaps[name]),
                        )
                self._repicked = set()
                joints.set_references(self.joint, pick1, pick2)
                made = True
            joints.set_type(self.joint, kind, pick1, pick2)
            joints.set_offset(self.joint, **offset)
            if axes:
                joints.set_axes(self.joint, **axes)
        joints.set_offset_formulas(self.joint, self._formulas, offset)
        self._apply_limits()
        attach_views(self.doc)
        realign, self._realign = made or self._realign, False
        if realign:
            # the component goes where the picks, Offsets, Angle, Flip and type put it
            code = joints.align(self.joint, first=made)
            if made:
                self._pending_animation = True
        else:
            code = joints.solve(self.doc)  # only the limits changed: nothing else moves
        if code == 0:
            joints.keep_in_limits(self.joint)
        self.solve_check(code)

    def _apply_limits(self):
        if self.joint is None:
            return
        kind = joints.fusion_type(self.joint)
        angle = self.angle_limits.values() if kind in core.ANGLE_LIMITS else None
        slide = self.slide_limits.values() if kind in core.LENGTH_LIMITS else None
        joints.set_limits(self.joint, angle=angle, slide=slide)
        joints.set_limit_formulas(
            self.joint,
            angle=self.angle_limits.formulas() if angle is not None else {},
            slide=self.slide_limits.formulas() if slide is not None else {},
        )

    def after_recompute(self):
        if self.joint is None:
            self.note.setText("")
            return
        angle, slide = joints.value(self.joint)
        kind = joints.fusion_type(self.joint)
        parts = []
        if kind in core.HAS_ANGLE:
            parts.append(tr("angle {angle}°", angle="%.1f" % (angle),))
        if kind in core.HAS_DISTANCE:
            parts.append(design_units.in_design_units(tr("slide {slide} mm", slide="%.2f" % (slide),)))
        text = self._announce
        if parts:
            text = tjoin(" ", [t for t in (text, tr("Now: {values}.", values=tjoin(", ", parts))) if t])
        self.note.setText(text)
        if self._pending_animation:
            self._pending_animation = False
            QtCore.QTimer.singleShot(0, lambda: self._start_animation(loop=False))
        self._update_limit_drag()

    def preview_steps(self):
        return [self.joint] if self.joint is not None else []

    def can_finish(self):
        if self.joint is None:
            return tr("Pick a snap point on each of two components.")
        return ""

    def before_close(self, ok):
        self._pending_animation = False
        self.stop_animation()
        if ok and self.joint is not None and not self.left_as_it_was():
            try:
                self.roll_forward()
                joints.go_to_rest(self.joint)
                joints.save_baseline(self.doc)
            except Exception as exc:
                warn("Joint: %s" % exc)


# -- As-Built Joint --------------------------------------------------------------------------------
class AsBuiltPanel(_JointsPanel):
    """Fusion's As-Built Joint: two components where they stand, a type, and for every type
    but Rigid a Position (snap point) for the motion's axis."""

    title = tr("As-Built Joint")
    icon = "joint_asbuilt"
    needs_pick = (NeedsPick,)
    hover_boxes = ("position",)
    last = None

    def __init__(self, doc, feature=None):
        self.joint = feature
        self.parts = []
        self.position_pick = None
        self.position_snap = None
        self._remake = False  # the components, the type or the position changed
        super().__init__(
            doc, tr("As-Built Joint") if feature is None else tr("Edit As-Built Joint"), feature is not None
        )
        AsBuiltPanel.last = self
        self.target = feature
        if feature is not None:
            self._read(feature)
            self.activate(
                self.slots["position"].first_box()
                if joints.fusion_type(feature) != "rigid"
                else "components"
            )
            if joints.lost_reference(feature):
                self.refuse(joints.lost_text(feature, as_built=True))
        else:
            self.activate("components")
            self.start_from_selection()
        self._start_limit_drag()
        self.dirty = True
        self._timer.stop()
        self._recompute()

    def after_recompute(self):
        super().after_recompute()
        self._update_limit_drag()

    def build_form(self):
        self.form_box(self.layout, "components", tr("Components"), tr("Select"))
        self.type_box, _ = self.form_combo(self.layout, tr("Type"), TYPES, "rigid", self._type_changed)
        self.slots = {"position": PositionSlot(self, self.layout, "position", tr("Position"))}
        self.angle_limits = _Limits(self, self.layout, "deg", self.changed)
        self.slide_limits = _Limits(self, self.layout, "mm", self.changed)
        self._show_rows("rigid")

    def _show_rows(self, kind):
        shown = kind != "rigid"
        slot = self.slots["position"]
        slot.combo.setVisible(shown)
        slot.combo_caption.setVisible(shown)
        if shown:
            slot.show()
        else:
            for key in ("position", "position_a", "position_b"):
                self.fields[key].widget.setVisible(False)
                self.captions[key].setVisible(False)
        self.angle_limits.set_visible(kind in core.ANGLE_LIMITS)
        self.slide_limits.set_visible(kind in core.LENGTH_LIMITS)

    def _read(self, joint):
        self._quiet = True
        try:
            kind = joints.fusion_type(joint)
            hole_common.set_combo(self.type_box, kind)
            self._show_rows(kind)
            self.parts = [p for p in (joints.part1(joint), joints.part2(joint)) if p is not None]
            self.fields["components"].set_text(", ".join(p.Label for p in self.parts))
            lim = joints.limits(joint)
            found = joints.limit_formulas(joint)
            self.angle_limits.show(lim["angle"], found["angle"])
            self.slide_limits.show(lim["slide"], found["slide"])
            for index in (0, 1):
                record = joints._json(joint, joints.PROPS["snap1" if index == 0 else "snap2"])
                if record.get("kind") not in ("asbuilt", None):
                    ref = joint.Reference1 if index == 0 else joint.Reference2
                    obj = joints.shape_owner(ref) or ref[0]
                    element = record.get("element") or joints.element_name(ref[1][0])
                    self.position_pick = joints.Pick(ref[0], obj, element)
                    self.position_snap = {"kind": record.get("kind"), "at": record.get("at", "")}
                    if record.get("kind") in ("twofaces", "twoedges"):
                        self.position_snap["record"] = dict(record)
                        self.position_snap["oriented"] = True
                    self.slots["position"].read(ref, record)
                    if record.get("kind") != "twoedges":
                        self.fields["position"].set_text(
                            _label(self.position_pick, self.position_snap)
                        )
        finally:
            self._quiet = False

    def activated(self, name):
        super().activated(name)
        # (replay-g) While the Components box takes the clicks, a construction plane in
        # front of a part does not take them (it used to give its own component to the
        # joint); the Position box may take a plane, so there they can be clicked again.
        self.hold_planes(name == "components")

    def allow_object(self, obj):
        return self.active == "components" and joints.part_of(obj) is not None

    def allow_pick(self, pick):
        if self.slot_of(self.active) is not None:
            return self._chosen_part(pick) is not None if self.parts else True
        return True

    def _chosen_part(self, pick):
        """The chosen component `pick` lies on: its own part, or the chosen subassembly its
        part is inside (the position of a joint of a subassembly is picked on a part in
        it: a compound gear's hole is a hole of one of its two gears). Fusion takes the
        snap point on any geometry of the two components. None: on neither. Before (wave
        7, replay-f) only a body directly in a chosen component counted: "Pick the
        position on one of the two components" on a gear of the Compound Gear."""
        part = pick.part if pick is not None else None
        if part is None:
            return None
        if part in self.parts:
            return part
        for chosen in self.parts:
            if joints._inside(part, chosen):
                return chosen
        return None

    def allow_click(self, pick):
        return pick.part is not None

    def picked_raw(self, root, sub, point):
        pick = joints.resolve_selection(root, sub, point)
        part = pick.part if pick is not None else joints.part_of(root)
        if part is None:
            return
        slot_box = self.active if self.slot_of(self.active) is not None else None
        if slot_box and pick is not None and (pick.element or pick.is_datum()):
            owner = self._chosen_part(pick) if self.parts else part
            if self.parts and owner is None:
                self.refuse(tr("Pick the position on one of the two components."))
                return
            taken = self.take_position("position", slot_box, pick, point)
            if taken is None:
                return
            pick, snap = taken
            if owner is not pick.part:
                # (the place is on a part inside the chosen subassembly: the joint holds
                # the subassembly there)
                pick = joints.Pick(owner, pick.obj, pick.element, pick.point)
            self.position_pick, self.position_snap = pick, snap
            if self.slots["position"].mode != "twoedges":
                self.fields["position"].set_text(_label(pick, snap))
            self.clear_markers()
            self.show_marker(snap["frame"])
            self.took()
            self._remake = True
            self.changed()
            return
        if part in self.parts:
            self.parts.remove(part)  # a click on a picked component drops it
        elif len(self.parts) >= 2:
            self.refuse(tr("An as-built joint takes two components; clear one first."))
            return
        else:
            self.parts.append(part)
        self.fields["components"].set_text(", ".join(p.Label for p in self.parts))
        self.took()
        self._remake = True
        if len(self.parts) == 2 and self.type_box.currentData() != "rigid":
            self.activate(self.slots["position"].first_box())
        self.changed()

    def cleared(self, name):
        if name == "components":
            self.parts = []
            self.fields["components"].set_text("")
        else:
            if name != "position":
                self.slots["position"].clear(name)
            self.position_pick = self.position_snap = None
            self.fields["position"].set_text("")
            self.clear_markers()
        if self.joint is not None and not self.editing:
            self.joint = None
            self.target = None
            self.restart()  # the joint and the ground it added go

    def _type_changed(self):
        kind = self.type_box.currentData()
        self._show_rows(kind)
        self._remake = True
        if kind != "rigid" and len(self.parts) == 2 and self.position_pick is None:
            self.activate(self.slots["position"].first_box())
        self.changed()

    def apply(self):
        kind = self.type_box.currentData()
        if len(self.parts) < 2:
            raise NeedsPick(tr("Click two components (in the view or the browser)."))
        if kind != "rigid" and self.position_snap is None:
            if self.joint is not None and not self.editing:
                # the joint the preview made while the type was still Rigid goes: it stood
                # in the browser and the timeline as "Rigid N" and looked finished
                self.joint = None
                self.target = None
                self.restart()
                self._remake = True
            raise NeedsPick(
                tr("{joint} needs a position: click a snap point on one of the two components "
                "(the joint's axis goes through it).", joint=core.TITLES[kind])
            )
        position = (self.position_pick, self.position_snap) if kind != "rigid" else (None, None)
        if self.joint is None:
            self.joint = joints.create_as_built_joint(
                self.doc, kind, self.parts[0], self.parts[1], *position
            )
            self.target = self.joint
        elif self._remake:
            # the same joint, redefined (Edit keeps it in its place in the timeline)
            joints.set_as_built(self.joint, kind, self.parts[0], self.parts[1], *position)
        self._remake = False
        angle = self.angle_limits.values() if kind in core.ANGLE_LIMITS else None
        slide = self.slide_limits.values() if kind in core.LENGTH_LIMITS else None
        joints.set_limits(self.joint, angle=angle, slide=slide)
        joints.set_limit_formulas(
            self.joint,
            angle=self.angle_limits.formulas() if angle is not None else {},
            slide=self.slide_limits.formulas() if slide is not None else {},
        )
        attach_views(self.doc)
        code = joints.solve(self.doc)
        if code == 0:
            joints.keep_in_limits(self.joint)
        self.solve_check(code)

    def preview_steps(self):
        return [self.joint] if self.joint is not None else []

    def can_finish(self):
        return "" if self.joint is not None else tr("Pick two components.")

    def before_close(self, ok):
        self.stop_animation()
        if ok and self.joint is not None and not self.left_as_it_was():
            try:
                self.roll_forward()
                joints.go_to_rest(self.joint)
                joints.save_baseline(self.doc)
            except Exception as exc:
                warn("As-Built Joint: %s" % exc)


# -- Joint Origin ----------------------------------------------------------------------------------
class JointOriginPanel(_OffsetFormulas, _JointsPanel):
    """Fusion's Joint Origin: one snap point plus offsets, angle and flip."""

    title = tr("Joint Origin")
    icon = "joint_origin"
    needs_pick = (NeedsPick,)
    hover_boxes = ("snap",)
    planes_aside = True  # its snap is on a part too (see JointPanel)
    last = None

    def __init__(self, doc, feature=None):
        self.origin = feature
        self.pick = None
        self.snap = None
        try:  # (as Joint: a body left selected spoiled the first click on that part)
            Gui.Selection.clearSelection()
        except Exception:
            pass
        super().__init__(
            doc, tr("Joint Origin") if feature is None else tr("Edit Joint Origin"), feature is not None
        )
        JointOriginPanel.last = self
        self.target = feature
        if feature is not None:
            self._read(feature)
        self.activate("snap")
        self.dirty = True
        self._timer.stop()
        self._recompute()

    def build_form(self):
        self.slots = {"snap": PositionSlot(self, self.layout, "snap", tr("Snap", about="noun: the point a joint sits on"))}
        self.offset_fields = {}
        for key, label in (("x", tr("Offset X")), ("y", tr("Offset Y")), ("z", tr("Offset Z"))):
            field, _ = self.form_field(self.layout, label, 0.0, "mm", lambda v: self.changed())
            self.offset_fields[key] = field
        self.angle, _ = self.form_field(self.layout, tr("Angle"), 0.0, "deg", lambda v: self.changed())
        self._formula_inputs(self.layout)  # (a parameter or formula: the origin follows it)
        self.flip = QtWidgets.QPushButton(tr("Flip"))
        self.flip.setCheckable(True)
        self.flip.toggled.connect(lambda on: self._guarded(self.changed))
        self.layout.addRow(QtWidgets.QLabel(""), self.flip)

    def _read(self, origin):
        self._quiet = True
        try:
            data = dict(joints.default_offset(), **joints._json(origin, joints.PROPS["offset"]))
            for key, field in self.offset_fields.items():
                field.set_value(data[key])
            self.angle.set_value(data["angle"])
            self.flip.setChecked(bool(data["flip"]))
            self._read_formulas(origin)
            on = joints.joint_origin_owner(origin)
            if on is not None:
                part = joints.part_of(on) or on
                element = getattr(origin, "Fission180Element", "")
                self.pick = joints.Pick(part, on, element)
                record = joints._json(origin, joints.PROPS["snap1"])
                self.snap = {"kind": record.get("kind"), "at": record.get("at", "")}
                if record.get("kind") in ("twofaces", "twoedges"):
                    self.snap["record"] = dict(record)
                    self.snap["oriented"] = True
                ref = joints.reference(part, on, element or (record.get("edges") or [""])[0])
                self.slots["snap"].read(ref, record)
                if record.get("kind") != "twoedges":
                    self.fields["snap"].set_text(_label(self.pick, self.snap))
        finally:
            self._quiet = False

    def allow_pick(self, pick):
        return not pick.is_datum()

    def picked_raw(self, root, sub, point):
        pick = joints.resolve_selection(root, sub, point)
        if pick is None or not pick.element:
            return
        box = self.active if self.slot_of(self.active) else "snap"
        taken = self.take_position("snap", box, pick, point)
        if taken is None:
            return
        self.pick, self.snap = taken
        if self.slots["snap"].mode != "twoedges":
            self.fields["snap"].set_text(_label(self.pick, self.snap))
        self.message.setText("")
        self.took()
        self.changed()

    def cleared(self, name):
        if name != "snap":
            self.slots["snap"].clear(name)
        self.pick = self.snap = None
        self.fields["snap"].set_text("")
        if self.origin is not None and not self.editing:
            try:
                self.doc.removeObject(self.origin.Name)
            except Exception:
                pass
            self.origin = None
            self.target = None

    def apply(self):
        if self.pick is None:
            mode = self.slots["snap"].mode
            if mode == "twofaces":
                raise NeedsPick(
                    tr("Click two flat faces (Plane 1, Plane 2), then a snap point: the joint "
                    "origin goes between the faces.")
                )
            if mode == "twoedges":
                raise NeedsPick(tr("Click two edges: the joint origin goes where they meet."))
            raise NeedsPick(tr("Click a snap point on a component: the joint origin goes there."))
        offset = {k: f.value() for k, f in self.offset_fields.items()}
        offset["angle"] = self.angle.value()
        offset["flip"] = self.flip.isChecked()
        same = (
            self.origin is not None
            and getattr(self.origin, "Fission180On", "") == self.pick.obj.Name
        )
        if self.origin is not None and not same and not self.editing:
            self.doc.removeObject(self.origin.Name)
            self.origin = None
        if self.origin is None:
            self.origin = joints.create_joint_origin(self.doc, self.pick, self.snap, offset)
            self.target = self.origin
        else:
            joints._set_json(
                self.origin, joints.PROPS["snap1"], joints.snap_record(self.pick, self.snap)
            )
            self.origin.Fission180On = self.pick.obj.Name
            self.origin.Fission180Element = self.pick.element
            joints._set_json(
                self.origin, joints.PROPS["offset"], dict(joints.default_offset(), **offset)
            )
        joints.set_offset_formulas(self.origin, self._formulas, offset)
        joints.place_joint_origin(self.origin)

    def preview_steps(self):
        return [self.origin] if self.origin is not None else []

    def can_finish(self):
        return "" if self.origin is not None else tr("Pick a snap point.")


# -- Rigid Group -----------------------------------------------------------------------------------
class RigidGroupPanel(_JointsPanel):
    """Fusion's Rigid Group: two or more components locked together where they stand."""

    title = tr("Rigid Group")
    icon = "rigid_group"
    needs_pick = (NeedsPick,)
    hover_boxes = ()
    last = None

    def __init__(self, doc, feature=None):
        self.group = feature
        self.members = []
        super().__init__(
            doc, tr("Rigid Group") if feature is None else tr("Edit Rigid Group"), feature is not None
        )
        RigidGroupPanel.last = self
        self.target = feature
        if feature is not None:
            self.members = [m for m in feature.Members if m is not None]
            self.include.setChecked(bool(feature.IncludeChildren))
            self._show_members()
        self.activate("components")
        if feature is None:
            self.start_from_selection()
        self.dirty = True
        self._timer.stop()
        self._recompute()

    def build_form(self):
        self.form_box(self.layout, "components", tr("Components"), tr("Select"))
        self.include, _ = self.check_box(
            tr("Include Child Components"),
            True,
            self.changed,
            tr("Components inside the picked components are locked in too"),
        )

    def _show_members(self):
        self.fields["components"].set_text(", ".join(m.Label for m in self.members))

    def allow_object(self, obj):
        return joints.part_of(obj) is not None

    def allow_pick(self, pick):
        return True

    def picked_raw(self, root, sub, point):
        pick = joints.resolve_selection(root, sub, point)
        part = pick.part if pick is not None else joints.part_of(root)
        if part is None:
            return
        if part in self.members:
            self.members.remove(part)
        else:
            self.members.append(part)
        self._show_members()
        self.message.setText("")
        self.changed()

    def cleared(self, name):
        self.members = []
        self._show_members()
        self.changed()

    def apply(self):
        if len(self.members) < 2:
            if self.group is not None and not self.editing:
                self.group = None
                self.target = None
                self.restart()  # the group, its links and a ground it added all go
            raise NeedsPick(tr("Click two or more components (in the view or the browser)."))
        if self.group is None:
            self.group = joints.create_rigid_group(self.doc, self.members, self.include.isChecked())
            self.target = self.group
        else:
            self.group.Members = self.members
            self.group.IncludeChildren = self.include.isChecked()
            joints.rebuild_rigid_group(self.group)
        attach_views(self.doc)
        self.solve_check(joints.solve(self.doc))

    def preview_steps(self):
        return [self.group] if self.group is not None else []

    def can_finish(self):
        return "" if self.group is not None else tr("Pick two or more components.")

    def before_close(self, ok):
        if ok and not self.left_as_it_was():
            try:
                self.roll_forward()
                joints.save_baseline(self.doc)
            except Exception as exc:
                warn("Rigid Group: %s" % exc)


# -- Drive Joints ----------------------------------------------------------------------------------
class DrivePanel(_JointsPanel):
    """Fusion's Drive Joints: pick a joint, type or slide its value, Animate."""

    title = tr("Drive Joints")
    icon = "drive_joints"
    needs_pick = (NeedsPick,)
    hover_boxes = ()
    last = None

    def __init__(self, doc, joint=None):
        self.joint = None
        self._start = {}
        self.path = None  # joints_reach.LoopPath: the joint is in a closed loop
        self._in_slider = False
        self.contact = None
        super().__init__(doc, tr("Drive Joints"), False)
        DrivePanel.last = self
        self.activate("joint")
        if joint is not None:
            self._take_joint(joint)
        else:
            self.start_from_selection()
        self.dirty = True
        self._timer.stop()
        self._recompute()

    def build_form(self):
        self.form_box(self.layout, "joint", tr("Joint"), tr("Select"))
        self.angle, self.angle_caption = self.form_field(
            self.layout, tr("Rotation"), 0.0, "deg", lambda v: self._typed()
        )
        self.angle_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.angle_slider.setObjectName("Fission180Drive_angle")
        self.angle_slider.setRange(-1800, 1800)
        self.angle_slider.valueChanged.connect(
            lambda v: self._guarded(lambda: self._slid("angle", v))
        )
        self.layout.addRow(QtWidgets.QLabel(""), self.angle_slider)
        self.slide, self.slide_caption = self.form_field(
            self.layout, tr("Distance"), 0.0, "mm", lambda v: self._typed()
        )
        self.slide_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slide_slider.setObjectName("Fission180Drive_slide")
        self.slide_slider.setRange(-1000, 1000)
        self.slide_slider.valueChanged.connect(
            lambda v: self._guarded(lambda: self._slid("slide", v))
        )
        self.layout.addRow(QtWidgets.QLabel(""), self.slide_slider)
        self.animate = QtWidgets.QPushButton(tr("Animate"))
        self.animate.setObjectName("Fission180Drive_animate")
        self.animate.setCheckable(True)
        self.animate.toggled.connect(lambda on: self._guarded(lambda: self._animate_toggled(on)))
        self.layout.addRow(QtWidgets.QLabel(""), self.animate)
        self._show_rows(None)

    def _show_rows(self, joint):
        kind = joints.fusion_type(joint) if joint is not None else None
        has_angle = kind in core.HAS_ANGLE
        has_slide = kind in core.HAS_DISTANCE
        for widget in (self.angle.widget, self.angle_caption, self.angle_slider):
            widget.setVisible(has_angle)
        for widget in (self.slide.widget, self.slide_caption, self.slide_slider):
            widget.setVisible(has_slide)
        self.animate.setVisible(joint is not None and kind != "rigid")

    def allow_object(self, obj):
        return joints.is_joint(obj) or joints.part_of(obj) is not None

    def allow_pick(self, pick):
        return True

    def picked_raw(self, root, sub, point):
        joint = None
        if joints.is_joint(root):
            joint = root
        else:
            pick = joints.resolve_selection(root, sub, point)
            part = pick.part if pick is not None else joints.part_of(root)
            if part is not None:
                for j in joints.joints(self.doc):
                    if (
                        part in (joints.part1(j), joints.part2(j))
                        and joints.fusion_type(j) != "rigid"
                    ):
                        joint = j
                        break
                if joint is None:
                    self.refuse(tr("{part} has no joint with a motion to drive.", part=part.Label))
                    return
        if joint is not None:
            self._take_joint(joint)

    def _take_joint(self, joint):
        self.stop_animation()
        if joints.fusion_type(joint) == "rigid":
            self.refuse(tr("{joint} is rigid: it has no motion to drive.", joint=joint.Label))
            return
        if joints.is_locked(joint):
            self.refuse(joints.locked_text(joint))
            return
        self.joint = joint
        self.path = None
        self.fields["joint"].set_text(joint.Label)
        self._start = joints.placements(self.doc)
        angle, slide = joints.value(joint)
        lim = joints.reach_limits(joint)
        self._quiet = True
        try:
            self.angle.set_value(angle)
            self.slide.set_value(slide)
            a_lo = lim["angle"]["min"] if lim["angle"]["min"] is not None else -180.0
            a_hi = lim["angle"]["max"] if lim["angle"]["max"] is not None else 180.0
            self.angle_slider.setRange(int(round(a_lo * 10)), int(round(a_hi * 10)))
            self.angle_slider.setValue(int(round(angle * 10)))
            span = core.default_span(joints.part_size(joints.part1(joint))) * 2.0
            s_lo = lim["slide"]["min"] if lim["slide"]["min"] is not None else slide - span
            s_hi = lim["slide"]["max"] if lim["slide"]["max"] is not None else slide + span
            self.slide_slider.setRange(int(round(s_lo * 100)), int(round(s_hi * 100)))
            self.slide_slider.setValue(int(round(slide * 100)))
        finally:
            self._quiet = False
        self._show_rows(joint)
        self.took()
        self.changed()

    def cleared(self, name):
        self.stop_animation()
        if self.joint is not None:
            joints.apply_placements(self.doc, self._start)
            joints.solve(self.doc)
        self.joint = None
        self.fields["joint"].set_text("")
        self._show_rows(None)
        self.changed()

    def _typed(self):
        if self._quiet or self._closed:
            return
        self._quiet = True
        try:
            self._fit_slider(self.angle_slider, self.angle.value(), 10)
            self._fit_slider(self.slide_slider, self.slide.value(), 100)
        finally:
            self._quiet = False
        self.changed()

    def _slid(self, key, raw):
        if self._quiet or self._closed:
            return
        self._quiet = True
        try:
            if key == "angle":
                self.angle.set_value(raw / 10.0)
            else:
                self.slide.set_value(raw / 100.0)
        finally:
            self._quiet = False
        self.changed()

    def _animate_toggled(self, on):
        if not on:
            self.stop_animation()
            return
        if self.joint is None:
            self.animate.setChecked(False)
            return
        self.stop_animation()
        self.animator = Animator(self.joint, on_done=self._animation_done, loop=True)
        if not self.animator.start():
            self.animator = None
            self.animate.setChecked(False)

    def _animation_done(self):
        self.animator = None
        try:
            self.animate.setChecked(False)
        except Exception:
            pass

    def apply(self):
        if self.joint is None:
            raise NeedsPick(
                tr("Click a joint (in the browser or the timeline), or a jointed component.")
            )
        kind = joints.fusion_type(self.joint)
        angle = self.angle.value() if kind in core.HAS_ANGLE else None
        slide = self.slide.value() if kind in core.HAS_DISTANCE else None
        from . import contact

        # with contact sets on, the parts stop where they touch (Fusion)
        if self.path is None:
            self.path = joints.loop_path(self.joint)  # (a closed loop: one way there and back)
        called_off = ""
        try:
            got_angle, got_slide, hit = joints.drive_until_contact(
                self.joint, angle=angle, slide=slide, path=self.path
            )
        except contact.CalledOff as exc:  # (Cancel: the boxes show where the joint stands)
            (got_angle, got_slide), hit, called_off = joints.value(self.joint), None, str(exc)
            angle, slide = got_angle if angle is not None else None, got_slide if slide is not None else None
            self.angle.set_value(round(got_angle, 6))
            self.slide.set_value(round(got_slide, 6))
        self.contact = hit
        self._quiet = True
        try:
            if angle is not None and abs(got_angle - angle) > 1e-6:
                self.angle.set_value(round(got_angle, 6))  # clamped to a limit or a contact
                self._fit_slider(self.angle_slider, got_angle, 10)
            if slide is not None and abs(got_slide - slide) > 1e-6:
                self.slide.set_value(round(got_slide, 6))
                self._fit_slider(self.slide_slider, got_slide, 100)
            if angle is not None:
                self._fit_slider(self.angle_slider, angle if hit is None else got_angle, 10)
            if slide is not None:
                self._fit_slider(self.slide_slider, slide if hit is None else got_slide, 100)
        finally:
            self._quiet = False
        if hit is not None:
            self.note.setText(
                tr(
                    "{first} and {second} touch: the motion stops there (contact sets are on).",
                    first=hit[0].Label,
                    second=hit[1].Label,
                )
            )
        else:
            # (a value past a limit stops at it: the box shows the limit, this says why)
            got = (got_angle, got_slide)
            said = joints.past_limits(self.joint, angle, slide, got)
            mech = getattr(self.path, "mech", None)
            if not said and mech is not None:
                said = contact.ignored_text(mech.watch)
            self.note.setText(called_off or said)

    def _fit_slider(self, slider, value, scale):
        """The slider shows `value`, its range widened when the value goes past it (a joint
        turned more than half a turn)."""
        raw = int(round(value * scale))
        if raw > slider.maximum():
            slider.setMaximum(raw)
        if raw < slider.minimum():
            slider.setMinimum(raw)
        slider.setValue(raw)

    def can_finish(self):
        return "" if self.joint is not None else tr("Pick a joint to drive.")

    def before_close(self, ok):
        self.stop_animation()


# -- Ground, Capture Position, Revert --------------------------------------------------------------
def _close_step(doc, abort=False):
    """End the undo step a command without a dialog opened. FreeCAD's commitTransaction /
    abortTransaction leave the step's name pending when the step holds no change: the next
    change anywhere would open a step under that name and throw the Redo list away. The
    pending name is closed too (as preview.end_transaction does for the dialogs)."""
    try:
        if abort:
            doc.abortTransaction()
        else:
            doc.commitTransaction()
    finally:
        try:
            App.closeActiveTransaction(abort)
        except Exception:
            pass


def toggle_ground(obj):
    """Ground / Unground a component (browser right-click, the Ground command)."""
    part = joints.part_of(obj) if obj is not None else None
    if part is None:
        commands.tell(tr("Pick a body or component to ground."))
        return False
    if not commands.finish_open_dialog():
        return False
    doc = part.Document
    grounded = joints.is_grounded(part)
    doc.openTransaction(tr("Unground {part}", part=part.Label) if grounded else tr("Ground {part}", part=part.Label))
    try:
        with moved_parts.recomputed(doc):
            if grounded:
                joints.unground(part)
            else:
                joints.ground(part)
                attach_views(doc)
            joints.solve(doc)
    except Exception as exc:
        _close_step(doc, abort=True)
        warn("Ground: %s" % exc)
        commands.tell(str(exc))
        return False
    _close_step(doc)
    _refresh_browser()
    return True


def toggle_pin(obj):
    """Pin / Unpin a component (browser right-click, the Pin command): Fusion's old Ground."""
    part = joints.part_of(obj) if obj is not None else None
    if part is None:
        commands.tell(tr("Pick a body or component to pin."))
        return False
    if not commands.finish_open_dialog():
        return False
    stop_animation()
    doc = part.Document
    on = not joints.is_pinned(part)
    doc.openTransaction(tr("Pin {part}", part=part.Label) if on else tr("Unpin {part}", part=part.Label))
    try:
        with moved_parts.recomputed(doc):
            joints.pin(part, on)
            attach_views(doc)
            joints.solve(doc)
    except Exception as exc:
        _close_step(doc, abort=True)
        warn("Pin: %s" % exc)
        commands.tell(str(exc))
        return False
    _close_step(doc)
    _refresh_browser()
    return True


def toggle_lock(joint):
    """Lock / Unlock a joint where it stands (browser right-click, Fusion)."""
    if joint is None or not joints.is_joint(joint):
        return False
    if not commands.finish_open_dialog():
        return False
    stop_animation()
    doc = joint.Document
    on = not joints.is_locked(joint)
    doc.openTransaction(tr("Lock {joint}", joint=joint.Label) if on else tr("Unlock {joint}", joint=joint.Label))
    try:
        joints.set_locked(joint, on)
    except Exception as exc:
        _close_step(doc, abort=True)
        commands.tell(str(exc))
        return False
    _close_step(doc)
    _refresh_browser()
    return True


def _last_id(doc):
    try:
        from . import components

        return components.last_id(doc)
    except Exception:
        return None


def _claim_for_active(doc, since):
    """(assembly context) A step a command without a dialog made while a component is active
    is that component's, as the dialogs' are (taskui._claim_new_steps): Capture Position with
    a subassembly active put "Position 1" in the design's timeline only, so the active
    component's timeline showed nothing after the click."""
    try:
        from . import components

        components.claim_steps(doc, since, components.active_component(doc))
    except Exception as exc:
        warn("timeline owner of the new step: %s" % exc)


def capture_position(doc):
    if doc is None:
        commands.tell(tr("Open or start a design first."))
        return None
    if not commands.finish_open_dialog():
        return None
    doc.openTransaction(tr("Capture Position"))
    try:
        with moved_parts.recomputed(doc):
            since = _last_id(doc)
            obj = joints.capture_position(doc)
            attach_views(doc)
            _claim_for_active(doc, since)
    except Exception as exc:
        _close_step(doc, abort=True)
        commands.tell(str(exc))
        return None
    _close_step(doc)
    log("position captured as %s" % obj.Label)
    return obj


def revert_position(doc):
    if doc is None:
        commands.tell(tr("Open or start a design first."))
        return False
    if not commands.finish_open_dialog():
        return False
    doc.openTransaction(tr("Revert Position"))
    try:
        with moved_parts.recomputed(doc):
            joints.revert_position(doc)
    except Exception as exc:
        _close_step(doc, abort=True)
        commands.tell(str(exc))
        return False
    _close_step(doc)
    return True


PROMPT_NAME = "Fission180CapturePrompt"


def needs_capture(doc):
    """True when components were moved (dragged, driven) since the last captured position
    in a design that keeps its history: Fusion asks to capture or revert first."""
    try:
        if doc is None or joints.assembly(doc) is None or not joints.positions_dirty(doc):
            return False
        from . import direct

        return bool(direct.captures_history(doc))
    except Exception:
        return False


def position_prompt(doc, then):
    """Fusion's prompt before a command that depends on where components stand (Joint,
    As-built Joint, Joint Origin, Rigid Group): some components moved; Capture Position
    records where they stand (a Position step), Revert puts them back; Cancel starts
    nothing. `then()` runs after Capture or Revert. Without moved components it runs at
    once. Returns the message box (tests click it), or None."""
    if not needs_capture(doc):
        then()
        return None
    box = QtWidgets.QMessageBox(Gui.getMainWindow())
    box.setObjectName(PROMPT_NAME)
    box.setWindowTitle(tr("Components moved"))
    box.setIcon(QtWidgets.QMessageBox.Question)
    box.setText(
        tr("Some components were moved since the last captured position.\n\n"
        "Capture Position keeps them where they are (a Position step in the timeline); "
        "Revert puts them back where they were.")
    )
    capture = box.addButton(tr("Capture Position"), QtWidgets.QMessageBox.AcceptRole)
    revert = box.addButton(tr("Revert"), QtWidgets.QMessageBox.DestructiveRole)
    box.addButton(tr("Cancel"), QtWidgets.QMessageBox.RejectRole)
    box.setDefaultButton(capture)
    box.setAttribute(QtCore.Qt.WA_DeleteOnClose, False)

    def answered(button):
        try:
            if button is capture:
                if capture_position(doc) is not None:
                    QtCore.QTimer.singleShot(0, _safe(then))
            elif button is revert:
                if revert_position(doc):
                    QtCore.QTimer.singleShot(0, _safe(then))
        except Exception as exc:
            warn("Capture Position: %s" % exc)
        finally:
            _PROMPT["box"] = None
            box.hide()
            box.deleteLater()
            try:  # the keys (Esc...) go to the window again, as before the question
                main = Gui.getMainWindow()
                main.activateWindow()
                main.raise_()
            except Exception:
                pass

    box.buttonClicked.connect(answered)
    _PROMPT["box"] = box
    box.setModal(True)
    box.show()
    return box


_PROMPT = {"box": None}


def prompt():
    """The Capture Position prompt on screen (tests), or None."""
    return _PROMPT["box"]


def _safe(fn):
    def run():
        try:
            fn()
        except Exception as exc:
            warn("%s" % exc)

    return run


def _refresh_browser():
    try:
        from . import browser_ui

        tree = browser_ui.widget()
        if tree is not None:
            tree.refresh(force=True)
    except Exception:
        pass


# -- view providers --------------------------------------------------------------------------------
_VIEW_BASE = object
try:
    import JointObject as _JointObject

    _VIEW_BASE = _JointObject.ViewProviderJoint
except Exception as _exc:  # pragma: no cover
    warn("FreeCAD's joint view provider is not available: %s" % _exc)


class JointView(_VIEW_BASE):
    """FreeCAD's joint view provider (it draws the two joint origins) with Fission 180's icons
    and dialog. Saved as "fission180.joints_ui.JointView": keep the name."""

    def attach(self, vobj):
        from . import origin_marker

        if not origin_marker.attach(self, vobj):
            super().attach(vobj)

    def getIcon(self):
        try:
            return ui_icon_path(ICON_BY_TYPE.get(joints.fusion_type(self.app_obj), "joint"))
        except Exception:
            return ui_icon_path("joint")

    def getOverlayIcons(self):
        return {}

    def doubleClicked(self, vobj):
        bodies_gui._edit_later(vobj.Object)
        return True

    def setEdit(self, vobj, mode=0):
        if mode != 0:
            return None
        bodies_gui._edit_later(vobj.Object)
        return True

    def unsetEdit(self, vobj, mode=0):
        return None

    def canDelete(self, _obj):
        return True


class GroundView:
    """A grounded component: nothing in the 3D view (Fusion shows an anchor in the browser
    only). Saved as "fission180.joints_ui.GroundView": keep the name."""

    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        from pivy import coin

        self.Object = vobj.Object
        vobj.addDisplayMode(coin.SoSeparator(), "Default")

    def getDisplayModes(self, vobj):
        return ["Default"]

    def getDefaultDisplayMode(self):
        return "Default"

    def getIcon(self):
        return ui_icon_path("ground")

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def attach_views(doc):
    """Give every joint object without a view provider its Fission 180 one. (Joints, their
    helpers, grounds, rigid groups and steps are all App::FeaturePython: after each
    recompute only those are looked at, not a robot's 6000 objects.)"""
    if doc is None or not App.GuiUp:
        return
    for obj in joints._python_objects(doc):
        try:
            vobj = obj.ViewObject
            if vobj is None or getattr(vobj, "Proxy", None) is not None:
                continue
            if joints.is_joint(obj) or joints.is_helper(obj):
                JointView(vobj)
                if joints.is_helper(obj):
                    vobj.Visibility = False
            elif "ObjectToGround" in obj.PropertiesList:
                GroundView(vobj)
                vobj.Visibility = False
            elif joints.is_rigid_group(obj) or getattr(obj, joints.TYPE_PROP, "") in STEP_TYPES:
                bodies_gui.StepViewProvider(vobj)
        except Exception as exc:
            warn("joint view: %s" % exc)


# -- the document watch ----------------------------------------------------------------------------
class Watch:
    """Removes a deleted component's joints (Fusion deletes them with it) and keeps joint
    origins on their geometry, a moment after FreeCAD's own callbacks."""

    def __init__(self):
        self._tidy = set()
        self._rounds = {}  # document name -> how often in a row _follow had to compute
        self._following = None  # the design _follow computes at this moment

    def _later(self, doc, tidy=False):
        try:
            name = doc.Name
        except Exception:
            return
        if tidy:
            self._tidy.add(name)
        turns.soon(lambda: self._run(name), (self, name), doc=name)

    def slotDeletedObject(self, obj):
        try:
            doc = obj.Document
            if getattr(doc, "Transacting", False):
                return  # an undo / redo brings its joints back or takes them itself
            if joints.is_part(obj) or obj.TypeId in ("PartDesign::Body", "App::Part"):
                self._later(doc, tidy=True)
        except Exception:
            pass

    def slotRecomputedDocument(self, doc):
        try:
            if doc.Name != self._following:
                self._rounds.pop(doc.Name, None)
        except Exception:
            pass
        self._later(doc)

    def slotUndoDocument(self, doc):
        self._later(doc)

    def slotRedoDocument(self, doc):
        self._later(doc)

    def slotDeletedDocument(self, doc):
        try:
            self._tidy.discard(doc.Name)
            self._rounds.pop(doc.Name, None)
        except Exception:
            pass

    def _follow(self, doc, step):
        """joints.parts_follow. What it computes starts this watch again: a part joined to a copy of itself would
        run ahead of it for ever, so it stops after joints.ROUNDS times in a row."""
        name = doc.Name
        rounds = self._rounds.pop(name, 0)
        if rounds >= joints.ROUNDS:
            log("joints: a part goes on moving with its own copies; left where they are now")
            return
        self._following = name
        try:
            done = joints.parts_follow(doc, step, skip=_dialog_joint())
        finally:
            self._following = None
        if not done:
            self._rounds[name] = rounds + 1

    def _run(self, name):
        tidy, step = name in self._tidy, None
        self._tidy.discard(name)
        try:
            if name not in App.listDocuments():
                return
            doc = App.getDocument(name)
            if joints.assembly(doc) is None and not joints.joint_origins(doc):
                return
            if getattr(doc, "Recomputing", False):
                self._later(doc, tidy)
                return
            if undo_fast.unsettled(name):  # (first what the undo put back)
                if tidy:
                    self._tidy.add(name)
                QtCore.QTimer.singleShot(20, lambda: turns.soon(lambda: self._run(name), (self, name), doc=name))
                return
            attach_views(doc)
            # Never inside a dialog's undo step (opening a step would close the dialog's:
            # what a dialog deletes is its own business) nor while one is pending.
            if tidy and (
                getattr(doc, "HasPendingTransaction", False) or Gui.Control.activeDialog()
            ):
                tidy = False
            if tidy:
                doc.openTransaction(tr("Remove joints of deleted components"))
                removed = 0
                try:
                    removed = joints.tidy(doc)
                finally:  # (also when it fails: the step stayed open)
                    _close_step(doc, abort=not removed)
                if removed:
                    preview.recompute(doc)
            if not getattr(doc, "Transacting", False) and not getattr(doc, "HasPendingTransaction", False):
                moved_parts.ties_alone(doc)
            calm = (
                joints.assembly(doc) is not None
                and not getattr(doc, "Transacting", False)
                and joints_drag.active() is None
            )
            # (nothing a joint, a ground or a joint origin stands on changed since all this was
            # last done: a change of one part of an assembly has nothing to do with the others)
            if calm and _dialog_joint() is None:
                if not _IN_ORDER.due(doc, joints._python_objects(doc) + joints.joint_origins(doc)):
                    return
            else:
                _IN_ORDER.forget(doc.Name)
            for origin in joints.joint_origins(doc):
                if joints.joint_origin_owner(origin) is None:
                    continue
                joints.place_joint_origin(origin)
            # a later step on a jointed body numbered its faces anew (a fillet): the joints
            # find their faces again before anything is solved (joints.repair_references),
            # also while a dialog is open (its own joint is left to it); a joint whose face
            # is really gone says so on its step and next to the mouse, once
            if calm:
                step = moved_parts.Step(doc)
                waiting = {o.Name for o in joints._python_objects(doc) if "Touched" in o.State}
                fixed = joints.repair_references(doc, skip=_dialog_joint())
                _say_lost(doc, joints.note_lost(doc))
                if fixed and not _worked_out(fixed, waiting):
                    preview.recompute(doc)
            # a geometry change moved a joint origin (an edited face, a moved body): the
            # parts follow their joints, as in Fusion (FreeCAD's own solve on recompute is
            # off: see theme.VIEWER_SETTINGS), each joint keeping its value
            if calm:
                self._follow(doc, step)
        except Exception as exc:
            warn("joints watch: %s" % exc)
        finally:
            if step is not None:
                step.drop()


_WATCH = {"observer": None}
_IN_ORDER = change_log.Kept()  # the joints and joint origins Watch._run left in order
_LOST_SAID = {}  # document name -> names of the joints already said to be lost


def _worked_out(fixed, waiting):
    """The joints that found their references again (`fixed`) and their helpers are computed, and nothing else: True.
    No shape is built from a joint. The whole design was computed for them: its step in error was tried again and all
    behind it built a second time, outside the undo step, so the Undo built it once more (2026-12-29). False when
    something does read one (a formula), or one fails. `waiting`: the names of what was to be computed before: with a
    part of it that is to be computed too, it goes on waiting."""
    ours = list(fixed)
    for joint in fixed:
        ours += [helper for helper in joints.helpers_of(joint) if helper not in ours]
    for joint in ours:
        for user in joint.InList:
            ours_too = joints.is_joint(user) or joints.is_helper(user) or undo_fast.only_values(user)
            if user.ExpressionEngine or not ours_too:
                return False
    for joint in ours:
        if joint.Name in waiting and any("Touched" in used.State for used in joint.OutList):
            continue  # (it waits for a part as well)
        if "Touched" not in joint.State:
            continue
        joint.recompute()
        if "Invalid" in joint.State:
            return False
        joint.purgeTouched()  # (FreeCAD leaves the mark on what is computed by itself)
    return True


def _dialog_joint():
    """The joint the open joint dialog makes or edits, or None."""
    try:
        from . import taskui

        panel = taskui.current()
        joint = getattr(panel, "joint", None) if isinstance(panel, _JointsPanel) else None
        return joint if joint is not None and joint.Document is not None else None
    except Exception:
        return None


def _say_lost(doc, lost):
    """Say once, next to the mouse, that a joint lost what it was made on."""
    try:
        said = _LOST_SAID.setdefault(doc.Name, set())
        names = {j.Name for j in lost}
        fresh = [j for j in lost if j.Name not in said]
        said &= names  # found again: it may be said again another time
        said |= names
        if fresh:
            warn_text = joints.lost_text(fresh[0])
            log(warn_text)
            commands.tell(warn_text)
    except Exception as exc:
        warn("joints watch: %s" % exc)


def find_references_copied(doc, objs):
    if any(joints.is_joint(obj) for obj in objs):
        find_references_opened(doc)


def find_references_opened(doc):
    """The joints of an opened design find their faces again now, before the first step: found during
    it, the Undo of the step gave them the lost names back, they were found again after it, and that
    change from outside made every Ctrl+Z build the whole design again (2026-12-28). The design
    counts as saved as before."""
    from . import versions_ui

    if joints.assembly(doc) is None:
        return
    changed = versions_ui.is_modified(doc)
    before = {o.Name for o in doc.Objects if "Touched" in o.State}
    if not joints.repair_references(doc):
        return
    for obj in doc.Objects:
        if "Touched" in obj.State and obj.Name not in before:
            obj.purgeTouched()
    if not changed:
        versions_ui.set_modified(doc, False)


def look_again(doc):
    """Components moved without a recompute: the joint origins on them go along, a moment later."""
    if _WATCH["observer"] is not None:
        _WATCH["observer"]._later(doc)


def install():
    if _WATCH["observer"] is None:
        _WATCH["observer"] = Watch()
        App.addDocumentObserver(_WATCH["observer"])
        from . import doc_opened

        doc_opened.on_opened(find_references_opened)
        doc_opened.on_copied(find_references_copied)


# -- commands --------------------------------------------------------------------------------------
def has_parts(doc, at_least):
    """True when the design has at least `at_least` parts (joints.parts), counting only that
    far: the ASSEMBLE commands ask this to grey themselves when their menu opens, and the VR
    palette twice a second, and listing every part of a 6,000-object design took ~20 ms a
    command (S07-05). The answer is the same."""
    return joints.have_parts(doc, at_least)


class _Command:
    text = ""
    tip = ""
    icon = "joint"

    def GetResources(self):
        return {"MenuText": self.text, "ToolTip": self.tip, "Pixmap": ui_icon_path(self.icon)}

    def IsActive(self):
        return App.ActiveDocument is not None

    def run(self):
        pass

    def Activated(self):
        try:
            self.run()
        except Exception as exc:
            warn("%s could not start: %s" % (self.text, exc))


class JointCommand(_Command):
    text = tr("Joint")
    tip = (
        tr("Joint two components: click a snap point on each (J). Rigid, Revolute, Slider, "
        "Cylindrical, Pin-Slot, Planar or Ball, with offsets, limits and an animated preview.")
    )
    icon = "joint"

    def IsActive(self):
        return App.ActiveDocument is not None and has_parts(App.ActiveDocument, 2)

    def run(self):
        if App.ActiveDocument is not None and len(joints.parts(App.ActiveDocument)) < 2:
            commands.tell(tr("A joint needs two bodies or components in the design."))
            return
        if not commands.finish_open_dialog():
            return
        position_prompt(App.ActiveDocument, lambda: _start(JointPanel))


class AsBuiltJointCommand(JointCommand):
    text = tr("As-built Joint")
    tip = (
        tr("Joint two components where they stand (nothing moves): pick them, the type and, "
        "for a moving joint, the position of its axis.")
    )
    icon = "joint_asbuilt"

    def run(self):
        if App.ActiveDocument is not None and len(joints.parts(App.ActiveDocument)) < 2:
            commands.tell(tr("An as-built joint needs two bodies or components in the design."))
            return
        if not commands.finish_open_dialog():
            return
        position_prompt(App.ActiveDocument, lambda: _start(AsBuiltPanel))


class JointOriginCommand(_Command):
    text = tr("Joint Origin")
    tip = (
        tr("Put a joint origin on a component at a snap point, with offsets, angle and flip; "
        "joints can snap to it.")
    )
    icon = "joint_origin"

    def IsActive(self):
        return App.ActiveDocument is not None and has_parts(App.ActiveDocument, 1)

    def run(self):
        if App.ActiveDocument is None or not commands.finish_open_dialog():
            return
        position_prompt(App.ActiveDocument, lambda: _start(JointOriginPanel))


class RigidGroupCommand(JointCommand):
    text = tr("Rigid Group")
    tip = tr("Lock two or more components together where they stand.")
    icon = "rigid_group"

    def run(self):
        if App.ActiveDocument is not None and len(joints.parts(App.ActiveDocument)) < 2:
            commands.tell(tr("A rigid group needs two bodies or components in the design."))
            return
        if not commands.finish_open_dialog():
            return
        position_prompt(App.ActiveDocument, lambda: _start(RigidGroupPanel))


class DriveJointsCommand(_Command):
    text = tr("Drive Joints")
    tip = tr("Move a joint to an angle or a distance, with a slider and Animate.")
    icon = "drive_joints"

    def IsActive(self):
        doc = App.ActiveDocument
        return doc is not None and joints.have_motion(doc)

    def run(self):
        doc = App.ActiveDocument
        if doc is None or not joints.have_motion(doc):
            commands.tell(tr("Make a joint with a motion (Revolute, Slider...) first."))
            return
        _start(DrivePanel)


class GroundCommand(_Command):
    text = tr("Ground / Unground")
    tip = tr("Hold the selected body or component in place (or free it again).")
    icon = "ground"

    def run(self):
        doc = App.ActiveDocument
        if doc is None:
            commands.tell(tr("Open or start a design first."))
            return
        entries = _selection_entries(doc)
        if not entries:
            commands.tell(tr("Select a body or component first (click it, or its browser row)."))
            return
        toggle_ground(entries[0][0])


class PinCommand(_Command):
    text = tr("Pin / Unpin")
    tip = tr("Fix the selected component where it is in this design (or free it again).")
    icon = "pinned"

    def run(self):
        doc = App.ActiveDocument
        entries = _selection_entries(doc) if doc is not None else []
        if not entries:
            commands.tell(tr("Select a body or component first (click it, or its browser row)."))
            return
        toggle_pin(entries[0][0])


class CapturePositionCommand(_Command):
    text = tr("Capture Position")
    tip = tr("Record where the components stand now as a step in the timeline.")
    icon = "position"

    def IsActive(self):
        doc = App.ActiveDocument
        return doc is not None and joints.assembly(doc) is not None and joints.positions_dirty(doc)

    def run(self):
        doc = App.ActiveDocument
        if doc is None or joints.assembly(doc) is None:
            commands.tell(tr("Nothing to capture: there are no joints yet."))
            return
        if not joints.positions_dirty(doc):
            commands.tell(tr("Nothing moved since the last position: nothing to capture."))
            return
        capture_position(doc)


class RevertPositionCommand(CapturePositionCommand):
    text = tr("Revert Position")
    tip = tr("Put the components back where the last captured position (or the joints) left them.")
    icon = "position"

    def run(self):
        doc = App.ActiveDocument
        if doc is None or joints.assembly(doc) is None:
            commands.tell(tr("Nothing to revert: there are no joints yet."))
            return
        if not joints.positions_dirty(doc):
            commands.tell(tr("Nothing moved since the last position: nothing to revert."))
            return
        revert_position(doc)


def edit_joint(feature):
    _edit(JointPanel, feature)


def edit_joint_limits(feature):
    """Edit Joint Limits (browser right-click): the joint's dialog on its limits."""
    if getattr(feature, joints.TYPE_PROP, "") == "AsBuiltJoint":
        _edit(AsBuiltPanel, feature)  # its limits are in its one page
    else:
        _edit(JointPanel, feature, show_motion=True)


def edit_as_built(feature):
    _edit(AsBuiltPanel, feature)


def edit_joint_origin(feature):
    _edit(JointOriginPanel, feature)


def edit_rigid_group(feature):
    _edit(RigidGroupPanel, feature)


def edit_position(feature):
    """Double-click a captured position: the components go back to it."""
    doc = feature.Document
    if not commands.finish_open_dialog():
        return
    doc.openTransaction(tr("Go to {step}", step=feature.Label))
    try:
        with moved_parts.recomputed(doc):
            joints.apply_placements(doc, joints._json(feature, joints.PROPS["placements"]))
            joints.solve(doc)
    except Exception as exc:
        _close_step(doc, abort=True)
        warn("Position: %s" % exc)
        return
    _close_step(doc)


def drive(joint):
    """Drive Joints on one joint (browser right-click)."""
    if not commands.finish_open_dialog():
        return None
    try:
        from .bodies_panel import _open

        return _open(DrivePanel, joint.Document, joint=joint)
    except Exception as exc:
        warn("Drive Joints: %s" % exc)
        return None


COMMANDS = {
    "Fission180_Joint": JointCommand,
    "Fission180_AsBuiltJoint": AsBuiltJointCommand,
    "Fission180_JointOrigin": JointOriginCommand,
    "Fission180_RigidGroup": RigidGroupCommand,
    "Fission180_DriveJoints": DriveJointsCommand,
    "Fission180_Ground": GroundCommand,
    "Fission180_Pin": PinCommand,
    "Fission180_CapturePosition": CapturePositionCommand,
    "Fission180_RevertPosition": RevertPositionCommand,
}
EDITORS = {
    "Fission180::Joint": edit_joint,
    "Fission180::AsBuiltJoint": edit_as_built,
    "Fission180::JointOrigin": edit_joint_origin,
    "Fission180::RigidGroup": edit_rigid_group,
    "Fission180::Position": edit_position,
}

try:
    install()
except Exception as _exc:  # never let an import fail the commands
    warn("joints watch unavailable: %s" % _exc)
