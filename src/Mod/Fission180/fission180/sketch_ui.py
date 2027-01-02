# SPDX-License-Identifier: LGPL-2.1-or-later
"""Create Sketch like Fusion: the origin planes appear, you click one of them or a flat
face of the part, and the sketch opens on it. No attachment pop-ups.

FreeCAD 1.1 draws its origin planes small, at a fixed size, so Fission 180 draws its own
see-through squares for XY, XZ and YZ (coloured and labelled by origin_look); they light
up under the mouse and a click is matched to them geometrically (nearest square along the
mouse ray).

If a plane or flat face is already selected, the sketch opens on it at once.
Esc / Cancel leaves without creating anything.
"""

import contextlib
import functools
import re

import FreeCAD as App
import FreeCADGui as Gui

from . import body_visibility, busy, commands, flat_faces, log, pointer, taskui, ui_icon, warn
from . import transactions
from .compat import QtCore, QtWidgets
from .i18n import tr

PLANE_TYPES = ("App::Plane", "PartDesign::Plane")
# role -> (normal, in-plane u, in-plane v) in body coordinates
PLANES = {
    "XY_Plane": (App.Vector(0, 0, 1), App.Vector(1, 0, 0), App.Vector(0, 1, 0)),
    "XZ_Plane": (App.Vector(0, 1, 0), App.Vector(1, 0, 0), App.Vector(0, 0, 1)),
    "YZ_Plane": (App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)),
}


def origin_planes(body):
    """{role: plane object} for the body's origin planes."""
    found = {}
    for feature in body.Origin.OriginFeatures:
        role = getattr(feature, "Role", "") or feature.Name
        for key in PLANES:
            if role.startswith(key):
                found[key] = feature
    return found


def _same_place(a, b, tol=1e-6):
    """True if two origin features lie at the same place in the design."""
    pa, pb = a.getGlobalPlacement(), b.getGlobalPlacement()
    return (pa.Base - pb.Base).Length <= tol and pa.Rotation.isSame(pb.Rotation, tol)


def local_box(body, shapes=None):
    """(xmin, xmax, ymin, ymax, zmin, zmax) of `shapes` (default: the body's) in the body's
    own axes (its shape is placed in its parent's frame)."""
    inverse = body.Placement.inverse()
    low = high = None
    for shape in shapes or [body.Shape]:
        b = shape.BoundBox
        for x in (b.XMin, b.XMax):
            for y in (b.YMin, b.YMax):
                for z in (b.ZMin, b.ZMax):
                    p = inverse.multVec(App.Vector(x, y, z))
                    if low is None:
                        low, high = App.Vector(p), App.Vector(p)
                    low = App.Vector(min(low.x, p.x), min(low.y, p.y), min(low.z, p.z))
                    high = App.Vector(max(high.x, p.x), max(high.y, p.y), max(high.z, p.z))
    if low is None:
        return (0.0,) * 6
    return (low.x, high.x, low.y, high.y, low.z, high.z)


def design_box(body):
    """local_box of every visible body of the design, solid or surface (the other bodies hide
    the squares too: after a Split Body the piece split off stands where the squares were
    free; a surface body stands in front of them), in
    `body`'s axes; the body's own box when the design has nothing else."""
    from . import bodies

    inverse = body.getGlobalPlacement().inverse()
    low = high = None
    for obj in body.Document.Objects:
        try:
            if obj.TypeId != "PartDesign::Body" or not body_visibility.body_shown(obj):
                continue
            shape = obj.Shape
            if shape.isNull() or not (shape.Solids or shape.Faces):
                continue  # (a surface body hides the squares too)
            b = bodies.global_box(obj)
        except Exception:
            continue
        for x in (b.XMin, b.XMax):
            for y in (b.YMin, b.YMax):
                for z in (b.ZMin, b.ZMax):
                    p = inverse.multVec(App.Vector(x, y, z))
                    if low is None:
                        low, high = App.Vector(p), App.Vector(p)
                    low = App.Vector(min(low.x, p.x), min(low.y, p.y), min(low.z, p.z))
                    high = App.Vector(max(high.x, p.x), max(high.y, p.y), max(high.z, p.z))
    if low is None:
        return local_box(body)
    return (low.x, high.x, low.y, high.y, low.z, high.z)


class PlanePicker:
    """The three origin squares; on_pick(plane object) when one is clicked. Each has the
    colour of the axis it faces (XY blue, XZ green, YZ red), a label, and lights up under
    the mouse (origin_look). Small like Fusion's: in the + quarter of its plane, about
    origin_look.SCREEN_SIDE pixels whatever the zoom (redrawn when the zoom changes), and
    they stay there like Fusion's, whatever the part (origin_look.square_corner): a square
    a part hides is picked in the browser. LIVE lists the pickers on show (tests aim at
    their squares)."""

    LIVE = []
    # True (Create Sketch): a square drawn over a curved face takes the click. No sketch goes
    # on a curved face, so the click can only mean the square: on a mug, whose squares are all
    # inside it, every click on one was answered "click a plane" (2026-12-21).
    through_curved = False

    def __init__(self, view, body, on_pick, on_face=None):
        from pivy import coin

        from . import origin_look

        self.view = view
        self.doc_name = body.Document.Name
        self.gl = taskui.view_widget()  # its window: gone when the view or design closes
        self.on_pick = on_pick
        self.on_face = on_face  # (feature, "FaceN"): a flat face behind a clicked edge
        self.placement = body.getGlobalPlacement()
        self.objects = origin_planes(body)
        self.center = None  # the part's centre: the labels go to the corners away from it
        self.box = design_box(body)  # the design's box in the body's axes (pick tolerances)
        # no solid in the whole design (design_box falls back on the body's own box then)
        empty = (body.Shape.isNull() or not body.Shape.Solids) and self.box == local_box(body)
        if empty:
            self.box = None
        else:
            x0, x1, y0, y1, z0, z1 = self.box
            self.center = self.placement.multVec(
                App.Vector((x0 + x1) / 2.0, (y0 + y1) / 2.0, (z0 + z1) / 2.0)
            )
        # what a pick "on the plane" is measured against (the part, not the small squares)
        self.slack_half = origin_look.part_size(self.box) / 2.0
        if empty:  # nothing to look at yet: the origin in view, like a new Fusion design
            view.viewIsometric()
            _show_round_origin(view, self.placement, origin_look.EMPTY_SIZE)
        self.size = self._screen_side()
        # drawn over the part, in the layer the drag arrows use (Luca 2026-10-19: the squares
        # z-fought with faces lying in their planes): never pickable, clicks go by where
        # the squares are on the screen (plane_at), the part under the mouse first
        from . import handle_look

        self.root = handle_look.top_root(coin)
        self.squares = coin.SoSeparator()
        self.root.addChild(self.squares)
        self.materials = {}
        self.looks = {}
        for role in self.objects:
            self.materials[role] = self._square(coin, role)
        self.hovered = None
        self.face_under = None  # (feature, "FaceN"): the flat face the last click was on, or None
        view.getSceneGraph().addChild(self.root)
        self.callbacks = [
            ("SoMouseButtonEvent", view.addEventCallback("SoMouseButtonEvent", self._button)),
            ("SoLocation2Event", view.addEventCallback("SoLocation2Event", self._moved)),
        ]
        PlanePicker.LIVE.append(self)
        # Fusion: an origin plane can also be picked in the browser (a part may hide its
        # square, the squares do not move)
        picker = self

        class _BrowserPick:
            def addSelection(self, doc, obj, sub, pnt):
                if not sub:
                    QtCore.QTimer.singleShot(0, lambda: picker._browser_pick(doc, obj))

        self.browser_pick = _BrowserPick()
        try:
            Gui.Selection.addObserver(self.browser_pick)
        except Exception as exc:
            self.browser_pick = None
            warn("origin planes: %s" % exc)
        self._zoom = None
        try:
            from .compat import QtCore

            self._zoom = QtCore.QTimer()
            self._zoom.setInterval(250)
            self._zoom.timeout.connect(self._follow_zoom)
            self._zoom.start()
        except Exception as exc:
            warn("origin planes: %s" % exc)

    def _frame(self, role):
        normal, u, v = PLANES[role]
        rot = self.placement.Rotation
        return self.placement.Base, rot.multVec(normal), rot.multVec(u), rot.multVec(v)

    def half_of(self, role):
        """Half the side of the square of `role` (mm)."""
        return self.size / 2.0

    def middle_of(self, role):
        """(u, v) of the middle of the square of `role` in its plane (mm from the origin)."""
        from . import origin_look

        u0, v0 = origin_look.square_corner(role, self.size)
        h = self.half_of(role)
        return u0 + h, v0 + h

    def spot(self, role, a, b):
        """The point of the square of `role` at (a, b) halves of its side from its middle
        along u and v (-1 .. 1 reach its edges)."""
        base, _normal, u, v = self._frame(role)
        mu, mv = self.middle_of(role)
        h = self.half_of(role)
        return base + u * (mu + a * h) + v * (mv + b * h)

    def on_square(self, role, local):
        """True if `local` (a point in the plane of `role`, less the origin) is on its square."""
        _base, _normal, u, v = self._frame(role)
        mu, mv = self.middle_of(role)
        h = self.half_of(role)
        return abs(local.dot(u) - mu) <= h and abs(local.dot(v) - mv) <= h

    def _square(self, coin, role):
        from . import origin_look

        signs = ((-1, -1), (1, -1), (1, 1), (-1, 1))
        corners = [self.spot(role, a, b) for a, b in signs]
        inset = origin_look.LABEL_INSET
        spots = [self.spot(role, a * inset, b * inset) for a, b in signs]
        corner = origin_look.label_corner(corners, self.center)
        look = origin_look.SquareLook(coin, self.squares, role, corners, spots[corner])
        self.looks[role] = look
        return look.material

    def resize(self, side):
        """Draw the squares `side` mm wide (the zoom changed)."""
        from pivy import coin

        lit = self.plane_lit()
        self.size = float(side)
        self.squares.removeAllChildren()
        self.hovered = None
        self.looks = {}
        self.materials = {role: self._square(coin, role) for role in self.objects}
        if lit is not None:
            self.light(lit)

    def plane_lit(self):
        """The role of the square lit under the mouse, or None."""
        for role, material in self.materials.items():
            if material is self.hovered:
                return role
        return None

    def _screen_side(self):
        """origin_look.SCREEN_SIDE pixels in mm, at the origin, at the present zoom (in VR as the
        headset sees them, ~10 degrees: the hidden desktop camera made them 0.65 mm)."""
        from . import origin_look

        side = self._vr_side()
        if side is not None:
            return side

        try:
            base = self.placement.Base
            x, y = self.view.getPointOnViewport(base)
            a = self.view.getPoint(int(x), int(y))
            b = self.view.getPoint(int(x) + 100, int(y))
            per_pixel = (b - a).Length / 100.0
            if per_pixel > 1e-9:
                return origin_look.SCREEN_SIDE * per_pixel
        except Exception:
            pass
        return origin_look.square_size(0.0, True)

    def _vr_side(self):
        from . import origin_look

        return pointer.drawn_side(self.view, self.placement.Base, origin_look.SCREEN_SIDE, *origin_look.VR_SIDE_M)

    def _camera_key(self):
        """Where the camera is and how it looks (changes with every zoom, pan or turn). In the
        headset "vr": the desktop's camera does not count (VR ends: another key, sized again)."""
        try:
            if self._vr_side() is not None:
                return "vr"
            cam = self.view.getCameraNode()
            parts = [cam.position.getValue().getValue(), cam.orientation.getValue().getValue()]
            for name in ("height", "heightAngle"):
                field = getattr(cam, name, None)
                if field is not None:
                    parts.append(round(float(field.getValue()), 9))
            parts.append(tuple(self.view.getSize()))
            return repr(parts)
        except Exception:
            return None

    def _follow_zoom(self):
        """Keep the squares their size on the screen when the view zooms (a timer)."""
        try:
            if not self.callbacks or not self._alive():
                return
            side = self._vr_side()
            if side is not None:
                self._camera = self._camera_key()
                # A square under the laser holds still: sized again there (the head came nearer) it
                # slipped out from under a resting laser, still lit, and the click went to the part
                # behind it (7 of 20 clicks). And a head never rests: no resize for a nod.
                if self.hovered is None and abs(side - self.size) > 0.25 * self.size:
                    self.resize(side)
                return
            camera = self._camera_key()
            if camera is not None and camera == getattr(self, "_camera", None):
                return  # the view has not moved
            self._camera = camera
            side = self._screen_side()
            if abs(side - self.size) > 0.08 * self.size:
                self.resize(side)
        except Exception as exc:
            warn("origin planes: %s" % exc)

    def light(self, role):
        """Light the square of `role` (None: none) and dim the one lit before."""
        material = self.materials.get(role)
        if material is self.hovered:
            return
        for look in self.looks.values():
            if look.material is self.hovered or look.material is material:
                look.paint(look.material is material)
        self.hovered = material

    def plane_at(self, position):
        """Role of the nearest origin square under the mouse, or None."""
        found = self._square_at(position)
        return found[0] if found else None

    def _square_at(self, position):
        """(role, distance along the mouse ray) of the nearest origin square, or None."""
        from .profile_pick import ray_plane

        best = None
        for role in self.objects:
            base, normal, u, v = self._frame(role)
            hit = ray_plane(self.view, position, base, normal)
            if hit is None:
                continue
            point, t = hit
            if self.on_square(role, point - base):
                if best is None or t < best[1]:
                    best = (role, t)
        return best

    def _geometry_at(self, position):
        """True if the part (not the empty background) is under the mouse, or a construction
        plane in front of the origin squares. A face of the part takes the click also where
        a see-through square is drawn in front of it: on a wide flat part the XZ square stood
        well above it and took every click on the front half of its top face
        (modeling2_bodies, patterns_circ). The squares move beside a part that would hide
        them (origin_look.square_corner), where they can be clicked."""
        info = self.view.getObjectInfo(tuple(position))
        if not (info and info.get("Object")):
            return False
        component = str(info.get("Component", ""))
        if component.startswith("Face"):
            if self.through_curved and self.flat_face_at(position) is None:
                return self._square_at(position) is None
            return True
        if component.startswith(("Edge", "Vertex")):
            # An edge or corner of the part hides the squares, as a face does: a click on
            # the edge of a 2 mm rim (lying on the XZ square) took the square and the
            # sketch landed on XZ (the Pi 5 case test). A sketch's curve or a construction
            # line only hides a square it lies in front of (a curve drawn on XY must not
            # keep XY from being clicked).
            try:
                obj = Gui.ActiveDocument.Document.getObject(str(info.get("Object")))
            except Exception:
                obj = None
            if obj is not None and not _curve_object(obj):
                # but only an edge on the square (the rim) or one with the part's face under
                # the mouse in front of the square: FreeCAD picks an edge up to a few pixels
                # away, and a loft's edge passing near the mouse, the plane under it, kept
                # XZ from being clicked (sweep_loft_loft, CI #141)
                return self._on_square(position, info) or self._face_in_front(position)
            return self._in_front(position, info)
        # A construction plane (an Offset Plane for a loft's next profile) is picked as a
        # whole object, not a face: the origin square behind it took the click and the
        # sketch landed on XZ (found by the sweep / loft QA, sweep_loft_qa_loft).
        try:
            doc = Gui.ActiveDocument.Document
            obj = doc.getObject(str(info.get("Object")))
            if obj is None or obj.TypeId not in ("PartDesign::Plane", "App::Plane"):
                return False
            from .profile_pick import mouse_ray

            start, direction = mouse_ray(self.view, position)
            spot = App.Vector(float(info["x"]), float(info["y"]), float(info["z"]))
            square = self._square_at(position)
            return square is None or (spot - start).dot(direction) <= square[1] + 1e-6
        except Exception:
            return False

    def square_for_click(self, position):
        """Role of the origin square a click at `position` takes, or None (the part takes it, or
        nothing is there). The part under the mouse wins over a square drawn over it, but only
        with a flat face: its curved side or its rim cannot take a sketch, and on a cylinder as
        big as furniture they took every click on the squares (Luca on the Quest, 2026-12-21:
        "the pointer was going straight thorugh the 3 plane selectors"). With VR's laser a
        square it meets first also wins over a flat face much bigger than the square (there is
        plenty of that face beside it); a small part's top face, which the square stands in front
        of from edge to edge, stays the face's."""
        square = self._square_at(position)
        if square is None:
            return None
        if not self._geometry_at(position):
            return square[0]
        under = self.view.getObjectInfo(tuple(position)) or {}
        if not str(under.get("Component", "")).startswith(("Face", "Edge", "Vertex")):
            return None  # (a construction plane in front of the square)
        face = self.flat_face_at(position)
        if face is None:
            return square[0]
        if pointer.in_event() and self._much_bigger(face):
            from .profile_pick import mouse_ray

            start, direction = mouse_ray(self.view, position)
            spot = App.Vector(float(under["x"]), float(under["y"]), float(under["z"]))
            if square[1] < (spot - start).dot(direction) - (1e-3 + 0.02 * self.slack_half):
                return square[0]
        return None

    def _much_bigger(self, face):
        """True when the flat face (feature, "FaceN") is over three squares across."""
        try:
            return face[0].Shape.getElement(face[1]).BoundBox.DiagonalLength > 3.0 * self.size
        except Exception:
            return False

    def _on_square(self, position, info, tolerance=1e-3):
        """True if the picked point of `info` lies in the plane of the origin square under
        the mouse (or there is no square there). (The point FreeCAD gives for an edge is the
        edge's point nearest the mouse ray, not where the ray meets the square.)"""
        try:
            square = self._square_at(position)
            if square is None:
                return True
            base, normal, _u, _v = self._frame(square[0])
            spot = App.Vector(float(info["x"]), float(info["y"]), float(info["z"]))
            return abs((spot - base).dot(normal)) <= tolerance + 0.02 * self.slack_half
        except Exception:
            return True

    def _face_in_front(self, position):
        """True if a face of the part is under the mouse before the origin square there."""
        try:
            from .profile_pick import mouse_ray

            square = self._square_at(position)
            infos = self.view.getObjectsInfo(tuple(position)) or []
            start, direction = mouse_ray(self.view, position)
            for info in infos:
                if not str(info.get("Component", "")).startswith("Face"):
                    continue
                if square is None:
                    return True
                spot = App.Vector(float(info["x"]), float(info["y"]), float(info["z"]))
                if (spot - start).dot(direction) < square[1] + 1e-3:
                    return True
            return False
        except Exception:
            return True

    def _not_behind(self, position, info, slack=1e-3):
        """True if the picked point of `info` lies before the origin square under the mouse
        or on its plane, or there is no square there. "On its plane" allows 2 % of the
        part's size (origin_look.part_size) measured square to the plane (not along the line of sight): a
        curved face touching the plane (a tube's side on YZ) is drawn as flat facets a
        little inside the true surface, and seen at a grazing angle that is far along the
        line of sight."""
        try:
            from .profile_pick import mouse_ray

            square = self._square_at(position)
            if square is None:
                return True
            role, depth = square
            spot = App.Vector(float(info["x"]), float(info["y"]), float(info["z"]))
            base, normal, _u, _v = self._frame(role)
            if abs((spot - base).dot(normal)) <= slack + 0.02 * self.slack_half:
                return True  # on the square's plane: the part keeps it
            start, direction = mouse_ray(self.view, position)
            return (spot - start).dot(direction) <= depth + slack + 1e-6 * abs(depth)
        except Exception:
            return True
        except Exception:
            return True

    def _in_front(self, position, info, slack=1e-3):
        """True if the picked point of `info` lies before the origin square under the mouse
        (or there is no square there)."""
        try:
            from .profile_pick import mouse_ray

            square = self._square_at(position)
            if square is None:
                return True
            start, direction = mouse_ray(self.view, position)
            spot = App.Vector(float(info["x"]), float(info["y"]), float(info["z"]))
            return (spot - start).dot(direction) < square[1] - slack
        except Exception:
            return True

    def flat_face_at(self, position):
        """(feature, "FaceN") of the frontmost face under the mouse if it is flat, else None.
        Create Sketch only takes planes and flat faces (Fusion), so a click on an edge goes
        to the face the mouse is over there, never to the edge."""
        try:
            infos = self.view.getObjectsInfo(tuple(position)) or []
        except Exception:
            return None
        doc = Gui.ActiveDocument.Document
        for info in infos:
            component = str(info.get("Component", ""))
            if not component.startswith("Face"):
                continue
            obj = doc.getObject(str(info.get("Object")))
            if obj is None:
                return None
            # the frontmost face decides: a curved one gives None
            return sketch_target([_Pick(obj, component)])
        return None

    def _moved(self, info):
        try:
            # the part under the mouse wins, also where a square is drawn over it (Luca
            # 2026-10-20: a face clicked through a square must be the face, like Fusion)
            self.light(self.square_for_click(info["Position"]))
        except Exception as exc:
            warn("plane hover: %s" % exc)

    def _button(self, info):
        try:
            if info.get("Button") != "BUTTON1" or info.get("State") != "DOWN":
                return
            role = self.square_for_click(info["Position"])
            self.face_under = self.flat_face_at(info["Position"]) if role is None else None
            if role is None and self._geometry_at(info["Position"]):
                under = self.view.getObjectInfo(tuple(info["Position"])) or {}
                if str(under.get("Component", "")).startswith(("Edge", "Vertex")):
                    face = self.flat_face_at(info["Position"])
                    if face is not None and self.on_face is not None:
                        self.on_face(face)
                return  # a face of the part: the selection observer takes it
            # (a square is drawn on top, never picked itself)
            if role is not None:
                from . import selection_ui

                selection_ui.press_used()
                plane = self.objects[role]
                QtCore.QTimer.singleShot(0, lambda: self._take_square(plane))
        except Exception as exc:
            warn("plane pick: %s" % exc)

    def _take_square(self, plane):
        """A square was clicked: its plane, not the face behind it that FreeCAD selected
        with the same click."""
        try:
            if not self.callbacks or not self._alive():
                return
            Gui.Selection.clearSelection()
            self.on_pick(plane)
        except Exception as exc:
            warn("plane pick: %s" % exc)

    def _alive(self):
        """False once the design or its 3D view has closed (the view must not be touched
        then: FreeCAD crashes); the squares are dropped then."""
        try:
            import shiboken6

            alive = self.doc_name in App.listDocuments() and (
                self.gl is None or shiboken6.isValid(self.gl)
            )
        except Exception:
            alive = False
        if not alive:
            self._drop()
        return alive

    def _drop(self):
        """Forget the squares without touching the (closed) view."""
        if self in PlanePicker.LIVE:
            PlanePicker.LIVE.remove(self)
        if getattr(self, "_zoom", None) is not None:
            try:
                self._zoom.stop()
            except Exception:
                pass
            self._zoom = None
        if getattr(self, "browser_pick", None) is not None:
            try:
                Gui.Selection.removeObserver(self.browser_pick)
            except Exception:
                pass
            self.browser_pick = None
        self.callbacks = []

    def _browser_pick(self, doc_name, obj_name):
        """An origin plane selected in the browser: as if its square were clicked. The
        browser shows the component's origin; the squares are the body's, at the same
        place (a plane there counts as the square's)."""
        try:
            if not self.callbacks or not self._alive():
                return  # gone meanwhile (the command took the selection itself)
            obj = App.getDocument(doc_name).getObject(obj_name)
            role = getattr(obj, "Role", "") or ""
            for key, plane in self.objects.items():
                if plane is obj:
                    self.on_pick(plane)
                    return
            for key, plane in self.objects.items():
                if role.startswith(key) and _same_place(obj, plane):
                    self.on_pick(plane)
                    return
        except Exception as exc:
            warn("plane pick: %s" % exc)

    def own_selection(self):
        """The command takes what is selected itself (a plane picked in the browser too):
        the squares leave the browser to it, or the plane was taken twice, which drops it
        again (Boundary Fill's Tools, Luca 2026-10-20)."""
        if getattr(self, "browser_pick", None) is not None:
            try:
                Gui.Selection.removeObserver(self.browser_pick)
            except Exception:
                pass
            self.browser_pick = None

    def remove(self):
        if not self._alive():
            return  # the view has closed: _alive dropped the squares without touching it
        if self in PlanePicker.LIVE:
            PlanePicker.LIVE.remove(self)
        if getattr(self, "browser_pick", None) is not None:
            try:
                Gui.Selection.removeObserver(self.browser_pick)
            except Exception:
                pass
            self.browser_pick = None
        if getattr(self, "_zoom", None) is not None:
            try:
                self._zoom.stop()
            except Exception:
                pass
            self._zoom = None
        for kind, callback in self.callbacks:
            try:
                self.view.removeEventCallback(kind, callback)
            except Exception:
                pass
        self.callbacks = []
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass


def _show_round_origin(view, placement, size):
    """Frame the view (as it looks now) on the room round the origin a new design starts
    with: the space the old `size` mm squares centred on the origin filled (the zoom a new
    design always had; only the squares are small now). An invisible cube of that size is
    fitted and taken away again."""
    try:
        from pivy import coin

        temp = coin.SoSeparator()
        style = coin.SoDrawStyle()
        style.style = coin.SoDrawStyle.INVISIBLE
        move = coin.SoTransform()
        base = placement.Base
        move.translation.setValue(base.x, base.y, base.z)
        cube = coin.SoCube()
        for field in (cube.width, cube.height, cube.depth):
            field.setValue(float(size))
        for node in (style, move, cube):
            temp.addChild(node)
        root = view.getSceneGraph()
        root.addChild(temp)
        try:
            view.fitAll()
        finally:
            root.removeChild(temp)
    except Exception as exc:
        warn("origin planes: the view was not set: %s" % exc)


def _curve_object(obj):
    """Sketches and construction lines / points: they lie on planes, they are not the part."""
    type_id = getattr(obj, "TypeId", "")
    return (
        type_id.startswith("Sketcher::")
        or type_id in ("PartDesign::Line", "PartDesign::Point", "App::Line", "App::Point")
        or obj.isDerivedFrom("Part::Part2DObject")
    )


class _Pick:
    """A selection entry made by hand (sketch_target reads Object and SubElementNames)."""

    def __init__(self, obj, name):
        self.Object = obj
        self.SubElementNames = [name]


def _resolve(sel_obj, name):
    """(object, short element name) for a selection entry, through "Body.Pad.Face6" paths."""
    obj, short = sel_obj, name
    if "." in name:
        path, short = name.rsplit(".", 1)
        inner = sel_obj.getSubObject(path + ".", retType=1)
        obj = inner if inner is not None else obj
    if obj is not None and obj.TypeId == "PartDesign::Body" and short.startswith("Face"):
        obj = obj.Tip
    return obj, short


def sketch_target(selection=None):
    """What a sketch can be put on from the selection: (plane, "") or (feature, "FaceN")
    for a flat face. None if nothing suitable is selected."""
    if selection is None:
        selection = Gui.Selection.getSelectionEx()
    for sel in selection:
        names = list(sel.SubElementNames) or [""]
        for name in names:
            obj, short = _resolve(sel.Object, name)
            if obj is None:
                continue
            if obj.TypeId in PLANE_TYPES:
                return (obj, "")
            if short.startswith("Face"):
                try:
                    face = obj.Shape.getElement(short)
                except Exception:
                    continue
                if flat_faces.flat(face):  # (a tapered extrude's B-spline wall too)
                    return (obj, short)
    return None


@busy.says(tr("Creating the sketch"))
def create_sketch(body, target):
    """New sketch in `body` attached flat to `target` = (plane or feature, "" or "FaceN").

    A face or plane of another body of the ACTIVE component puts the sketch in that body
    and makes it the active body (FreeCAD keeps a sketch inside one body; Extrude then
    joins the body that was clicked, as in Fusion).

    A face or plane of ANOTHER component leaves the sketch in `body`, the active
    component's body, and the active component as it is (book parity report, bug 5: with
    PTFE Tube active, a sketch on the Nozzle's face made the Nozzle active and everything
    drawn went into the Nozzle). Fusion: a new sketch is "nested within the active
    component", whatever face it is put on. The sketch then hangs on a hidden reference to
    the face (components.reference_binder), which follows that part's changes."""
    from . import components, instances, sketch_auto_project, timeline_ops

    found = instances.original(target[0], target[1], components.component_of(body))
    if found[0] is not target[0]:
        instances.tell_original(target[0])
        target = found
    owner = timeline_ops.body_of(target[0])
    across = False
    # A face of a surface body (SURFACE tools, surface.py) hosts the sketch but not its
    # solid features: the sketch stays in `body`, attached across to the face.
    if owner is not None and owner is not body and not _surface_body(owner):
        if components.host_body(owner, body) is owner:
            body = owner
            try:
                components.activate_body(body)  # a body of the same (active) component
            except Exception as exc:
                warn("could not activate %s: %s" % (body.Label, exc))
        else:
            across = True
    if target[0].TypeId in PLANE_TYPES and not target[1]:
        # A component's own origin plane (clicked in the browser) lies where the body's
        # plane of the same role lies: the sketch hangs on the body's, inside the body.
        if components.is_component(components.origin_owner(target[0])):
            target = (components.same_role_plane(body, target[0]), "")
            across = False
    point = _face_point(target)
    target, shown = _earliest_both(target, point)
    doc = body.Document
    current = _up_to_date(doc)
    doc.openTransaction(tr("Create Sketch"))
    try:
        if _for_a_sketch_body(body, target):
            body, target = _sketch_body(body, target)
        if across:  # (the reference first: it stands before the sketch in the body)
            target, shown, point = _across(body, target, shown)
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        sketch.AttachmentSupport = [target]
        sketch.MapMode = "FlatFace"
        # (each part of it with what it stands on; the design once, at the end: a step in error, or
        # any other that waits, was built again up to four times for one new sketch)
        compute = functools.partial(doc.recompute, [sketch])
        compute()
        if target[1]:
            _set_upright(sketch, body, compute)
        if sketch_auto_project.enabled():
            sketch_auto_project.auto_project(sketch, shown, at=point, compute=compute)
        if "Touched" in sketch.State:  # (the edges Auto project took)
            compute()
        _holders_rest(sketch, current)
        doc.recompute()
    except Exception:
        transactions.close(doc, abort=True)
        raise
    transactions.close(doc)
    return sketch


def _up_to_date(doc):
    """Names of the design's objects that have nothing to compute."""
    from . import sketch_put_back

    return sketch_put_back.up_to_date(doc)


def _holders(sketch):
    """The body `sketch` is in and the components round it."""
    out, holder = [], sketch.getParentGeoFeatureGroup()
    while holder is not None and holder not in out:
        out.append(holder)
        holder = holder.getParentGeoFeatureGroup()
    return out


def _holders_rest(sketch, current):
    """What holds `sketch` has nothing to compute for it: a body has the shape of its last step. FreeCAD
    marks it all the same, and copied the body's shape again and moved every joint on it for each new
    sketch (1 to 2 s on a detailed part). `current`: what was up to date before."""
    for holder in _holders(sketch):
        if holder.Name in current and "Invalid" not in holder.State:
            holder.purgeTouched()


def compute_alone(sketch, rest_waits=False):
    """Compute `sketch` and nothing else: True when it is all that waits in the design and no step is made
    from it. `rest_waits` (an Undo in the open sketch): also when steps are made from it, which are
    computed as Finish Sketch closes it, as after anything drawn in it; each Ctrl+Z built all of them
    again from the half finished sketch (half a minute under the first sketch of a big design)."""
    from . import sketch_put_back, sketch_tolerance, timeline_ops

    doc = sketch.Document
    current = _up_to_date(doc)
    waiting = {o.Name for o in doc.Objects if "Touched" in o.State}
    holders = {o.Name for o in _holders(sketch)}
    alone = waiting == {sketch.Name} and holders <= current and not {o.Name for o in sketch.InList} - holders
    if not alone and not rest_waits:
        return False
    # (the timeline settles the design after a recompute: it takes a step that waits for one FreeCAD left
    # out behind a step in error, and builds it. It does so when the sketch closes)
    held = not alone and doc.Name not in timeline_ops._settling
    if held:
        timeline_ops._settling.add(doc.Name)
    try:
        with sketch_tolerance.alone(sketch):
            doc.recompute([sketch])
    finally:
        if held:
            timeline_ops._settling.discard(doc.Name)
    _holders_rest(sketch, current)
    if not alone:
        sketch_put_back.settle(sketch)  # (as it was when it opened: nothing has to wait)
    return True


def _set_upright(sketch, body, compute=None):
    """A new sketch on a face opens the right way up: on a wall its Y points up, on a level
    face its X is the design's X. FreeCAD turns it as the face's surface was made: on parts
    extruded from XY, boxes and cylinders it is so already (nothing changes there), but on one
    drawn on the Front or Right plane, or turned, the sketch opened sideways or upside down
    (a knob's top: the ViewCube's TOP on its head, and text came out on its head too;
    2026-12-21). `compute`: instead of the recompute of the design."""
    try:
        from . import sketch_upright

        frame = body.getGlobalPlacement().Rotation.inverted()
        rotation = frame.multiply(sketch.getGlobalPlacement().Rotation)
        if sketch_upright.turn(rotation) == 0.0:
            return
        sketch.AttachmentOffset = sketch_upright.offset(rotation)
        (compute or sketch.Document.recompute)()
    except Exception as exc:
        warn("sketch: could not turn it upright: %s" % exc)


ORIGIN_ROLES = tuple(PLANES)


def _for_a_sketch_body(body, target):
    """True when a sketch on `target` must not go into `body`: the body holds a solid the
    person hid and the sketch goes on an origin plane (wave 7, fix-9).

    Fusion keeps a sketch in the component, never in a body, so hiding a body never hides a
    sketch and the next Extrude of it starts as New Body. FreeCAD keeps a sketch inside a
    body and draws it through that body: Luca's Sketch 2, drawn on the XY plane after he
    hid Body1, went into Body1 (the active body), did not show after Finish Sketch, and its
    Extrude proposed cutting the hidden Body1. Such a sketch now goes into a body of its
    own, empty, in the same component: the kind of body Create Sketch makes for a new
    design's first sketch (no row in the browser until something solid is made in it;
    the sketch shows in Sketches as any other). Hiding or deleting Body1 then leaves the
    sketch alone, and its Extrude's New Body fills that body (Body2), as in Fusion."""
    try:
        from . import bodies

        plane, sub = target
        if sub or plane.TypeId not in PLANE_TYPES:
            return False
        if getattr(plane, "Role", "") not in ORIGIN_ROLES:
            return False
        return bodies.solid_hidden(body)
    except Exception as exc:
        warn("Create Sketch: %s" % exc)
        return False


def _sketch_body(body, target):
    """(new empty body beside `body`, its own origin plane in the role of `target`'s plane).
    Made inside the Create Sketch undo step; the new body becomes the active one (new work
    goes where the newest sketch is, as after any Create Sketch)."""
    from . import components

    new = components.body_beside(body)
    plane = components.same_role_plane(new, target[0])
    log("Create Sketch: %s is hidden, the sketch goes into a body of its own" % body.Label)
    return new, (plane, "")


def _across(body, target, shown):
    """(target, shown, point) for a sketch of `body` put on a face or plane of another
    component: a hidden reference inside `body` stands in for it. A flat face: a copy of
    the face that follows it (the sketch hangs on the copy's Face1, Auto project shows the
    copy's edges). A plane: a hidden plane in `body` that lies on it."""
    from . import components

    obj, name = target
    doc = body.Document
    if name.startswith("Face"):
        binder = components.reference_binder(body, obj, [name])
        doc.recompute([binder])
        if binder.Shape.isNull() or not binder.Shape.Faces:
            raise RuntimeError(tr("the face of {step} could not be referenced", step=obj.Label))
        seen = (binder, "Face1")
        if shown != target:  # the face as a later step left it (a Draft, a fillet round it)
            other = components.reference_binder(body, shown[0], [shown[1]])
            doc.recompute([other])
            if not other.Shape.isNull() and other.Shape.Faces:
                seen = (other, "Face1")
        return (binder, "Face1"), seen, None
    from . import construct, timeline_ops

    plane = construct.make(body, "OffsetPlane", [(obj, "")], {"distance": 0.0})
    owner = components.component_of(obj)
    plane.Label = "Reference to %s" % (owner.Label if owner is not None else obj.Label)
    if timeline_ops.ROLE not in plane.PropertiesList:
        plane.addProperty("App::PropertyString", timeline_ops.ROLE, "Fission180", "Helper of", 0)
        plane.setEditorMode(timeline_ops.ROLE, 2)
    setattr(plane, timeline_ops.ROLE, components.REF_ROLE)
    try:
        plane.ViewObject.Visibility = False
    except Exception:
        pass
    doc.recompute([plane])
    return (plane, ""), (plane, ""), None


def _surface_body(body):
    try:
        from . import surface

        return surface.is_surface_body(body)
    except Exception:
        return False


def _earliest(target, point=None, same_outline=False):
    """A flat face clicked on the part belongs to the step that made it, not to the last
    step that touched the part: a sketch on the top of a block with a hole drilled in it, or
    with a fillet round it, hangs on the block, so suppressing or deleting the hole or the
    fillet leaves the sketch (and what is built on it) alone, as in Fusion (found by the
    hole QA). Only the reference goes back: while the sketch is open the design is drawn as
    it is now (show_design_at), and what is made from the sketch builds on the body's newest
    step. same_outline: the earliest step whose face has the same outline, the face Auto
    project shows (a face a later Draft or fillet reshaped is projected as it is now, Luca,
    2026-10-23; sketch_auto_project.follow keeps it so)."""
    obj, name = target
    if point is None:
        point = _face_point(target)
    if not name.startswith("Face") or point is None:
        return target
    try:
        from . import hole

        return hole.earliest_face(obj, name, point, same_outline=same_outline)
    except Exception:
        return target


def _earliest_both(target, point):
    """(_earliest(target), _earliest(target, same_outline=True)), the history read once."""
    obj, name = target
    if not name.startswith("Face") or point is None:
        return target, target
    try:
        from . import hole

        return hole.earliest_faces(obj, name, point)
    except Exception:
        return target, target


def _face_point(target):
    """A point of the clicked flat face (body coordinates), or None."""
    obj, name = target
    if not name.startswith("Face"):
        return None
    try:
        face = obj.Shape.getElement(name)
        if not flat_faces.flat(face):
            return None
        return _point_on(face)
    except Exception:
        return None


def _point_on(face):
    """A point that lies on the face (its centre can be in a hole of it)."""
    centre = face.CenterOfMass
    if face.isInside(centre, 1e-6, True):
        return centre
    u0, u1, v0, v1 = face.ParameterRange
    for i in range(1, 8):
        for j in range(1, 8):
            point = face.valueAt(u0 + (u1 - u0) * i / 8.0, v0 + (v1 - v0) * j / 8.0)
            if face.isInside(point, 1e-6, True):
                return point
    return None


@busy.says(lambda sketch: tr("Opening {sketch}", sketch=sketch.Label))
def open_sketch(sketch):
    Gui.Selection.clearSelection()
    try:  # (FreeCAD hides the sketch while it is open: sketch_mode._show_finished)
        key = (sketch.Document.Name, sketch.Name)
        _SHOWN_BEFORE[key] = bool(sketch.ViewObject is not None and sketch.ViewObject.Visibility)
        _HIDDEN_AT_OPEN[key] = _body_hidden(sketch)  # (before FreeCAD's edit shows anything)
    except Exception as exc:
        warn("sketch: %s" % exc)
    _remember_saved(sketch)  # (before FreeCAD's edit marks the design as changed)
    from . import sketch_put_back

    _no_support_shown(sketch)
    was = _computed_content(sketch)
    with only_shown(sketch.Document):
        _solved_as_it_opens(sketch, was)
        show_design_at(sketch)  # (sketch_mode does it for sketches opened elsewhere)
    if was is not None:
        sketch_put_back.watch(sketch)
    log("sketch %s opened" % sketch.Label)


def _solved_as_it_opens(sketch, was):
    """FreeCAD opens the sketch and solves it: no change when its curves are where they were. Not for Undo
    either: a look at a sketch, and Ctrl+Z of the step before it built the whole design again."""
    from . import undo_fast

    if was is None:
        _set_edit(sketch)
        return
    with undo_fast.uncounted(sketch):
        _set_edit(sketch)
    if not _as_it_was(sketch, was) and "Touched" in sketch.State:
        undo_fast.ledger(sketch.Document.Name).outside_change()


def _set_edit(sketch):
    """FreeCAD's edit of the sketch, where the sketch stands. Told only the sketch, FreeCAD
    edits it in its body's own axes: in a component (or body) moved or turned away from the
    design's origin the sketch opened back at that origin, off the part, the camera looking
    the wrong way and every click landing somewhere else. It is told the way through the
    component then."""
    top, path = _way_to(sketch)
    if top is not None:
        Gui.ActiveDocument.setEdit(top, 0, path)
    else:
        Gui.ActiveDocument.setEdit(sketch.Name)


def _way_to(sketch):
    """(outermost container, "Body.Sketch.") of a sketch whose containers are moved, else
    (None, "")."""
    top, path = None, sketch.Name + "."
    try:
        parent = sketch.getParentGeoFeatureGroup()
        if parent is None or parent.getGlobalPlacement().isIdentity():
            return None, ""
        while parent is not None:
            if top is not None:
                path = "%s.%s" % (top.Name, path)
            top, parent = parent, parent.getParentGeoFeatureGroup()
        if top.getSubObject(path, retType=1) is not sketch:
            return None, ""
    except Exception as exc:
        warn("sketch: %s" % exc)
        return None, ""
    return top, path


def _no_support_shown(sketch):
    """FreeCAD shows the step a sketch is attached to while it is open ("Show support"), and
    a PartDesign body shows one step at a time: a sketch on a face an early step made
    (_earliest) showed the part as it was before every later edit (Luca: "sketching on an
    edited object will revert it to a previous state"). Fusion never shows another state
    of the design than the one at the sketch's place (show_design_at)."""
    try:
        vp = sketch.ViewObject
        if vp is not None and getattr(vp, "ShowSupport", False):
            vp.ShowSupport = False
    except Exception as exc:
        warn("sketch: %s" % exc)


def design_step(sketch):
    """(body, step): the sketch's body and the step whose solid it shows while the sketch is
    open (sketch_external.design_step: the design as it is at the sketch's place in the
    timeline)."""
    from . import sketch_external

    return sketch_external.design_step(sketch)


@contextlib.contextmanager
def only_shown(doc):
    """In this block things are only shown and hidden. FreeCAD counts that as a change of the
    components they are in, and built every copy of those again, twice, at each Finish Sketch: a
    component that waited for nothing before waits for nothing after."""
    waited = {o.Name for o in doc.Objects if "Touched" in o.State} if doc.isTouched() else ()
    try:
        yield
    finally:
        try:
            for obj in doc.Objects if doc.isTouched() else ():
                if obj.Name in waited or "Touched" not in obj.State:
                    continue
                if obj.hasExtension("App::GroupExtension"):
                    obj.purgeTouched()
        except Exception as exc:
            warn("sketch: %s" % exc)


def _put_back_only_shown(tv, doc):
    """The same when Finish Sketch puts back what was shown before (FreeCAD calls tv.restore)."""
    if "restore" in vars(tv):
        return
    put_back = tv.restore

    def restore(*args, **kwargs):
        vars(tv).pop("restore", None)
        _no_step_for_a_look()
        with only_shown(doc):
            put_back(*args, **kwargs)

    tv.restore = restore


def _no_step_for_a_look():
    """FreeCAD closes a sketch in an undo step of its own ("Sketch recompute"), which begins with the first value that
    changes. Where nothing had to be computed that is an eye put back as it was: the step undoes nothing, but it
    emptied the Redo list (Ctrl+Z, a look at another sketch, Finish Sketch, and Ctrl+Y brought nothing back). Its name
    is taken away then, before the eyes; a step that has begun has something to undo and stays."""
    try:
        named = App.getActiveTransaction()
        if named and named[0] == _CLOSING_RECOMPUTE and not any(d.HasPendingTransaction for d in App.listDocuments().values()):
            App.closeActiveTransaction(True)  # (FreeCAD leaves the name open until its command ends otherwise)
    except Exception as exc:
        warn("sketch: %s" % exc)


def design_shown(sketch):
    """True when show_design_at has done its work for this opening of the sketch (noted on the
    TempoVis, which FreeCAD makes anew each time a sketch opens)."""
    vp = sketch.ViewObject
    tv = getattr(vp, "TempoVis", None) if vp is not None else None
    return getattr(tv, "fission180_design_shown", False)


def show_design_at(sketch):
    """While a sketch is open the design shows as it is at the sketch's place in the
    timeline, as Fusion does: a new sketch shows every edit made so far (also when it hangs
    on a face an earlier step made); a sketch edited from the timeline shows the steps
    before it (FreeCAD already hides the steps that use the sketch), in its own body and in
    every other one, and what was made after it (bodies, components, sketches, construction
    geometry) is not there (sketch_external.rolled_away). The sketch's own 3D, included and
    Project to Surface curves are drawn (sketch_companions.show_while_open). Done through
    the sketch's TempoVis, so Finish Sketch puts everything back as it was shown before."""
    from . import sketch_external

    try:
        vp = sketch.ViewObject
        tv = getattr(vp, "TempoVis", None) if vp is not None else None
        if tv is None:
            return  # FreeCAD changed nothing either (its Show module is missing)
        _put_back_only_shown(tv, sketch.Document)
        place = sketch_external.Place(sketch)  # (the timeline, read once)
        body = _show_own_body_at(sketch, tv, place)
        show, hide = sketch_external.rolled_away(sketch, skip=body, place=place)
        if show:
            tv.show(show)
        if hide:
            tv.hide(hide)
        from . import sketch_companions

        # its 3D, included and Project to Surface curves are part of it: drawn while it is
        # open (FreeCAD's edit hid them with everything that depends on the sketch)
        sketch_companions.show_while_open(sketch, tv)
        if show or hide:
            log(
                "sketch %s: the design as it is at the sketch in the timeline (%d shown, "
                "%d hidden until it closes)" % (sketch.Label, len(show), len(hide))
            )
        tv.fission180_design_shown = True
    except Exception as exc:
        warn("sketch: could not show the design at the sketch: %s" % exc)


def _show_own_body_at(sketch, tv, place=None):
    """The sketch's own body shows the step at the sketch's place (show_design_at).
    Returns the body (None: not in a body FreeCAD draws through a solid step)."""
    from . import sketch_external

    body, step = sketch_external.design_step(sketch, place=place)
    if body is None:
        return None
    solids = [
        o for o in body.Group if o.isDerivedFrom("PartDesign::Feature") and o.ViewObject is not None
    ]
    hidden = _HIDDEN_AT_OPEN.get((sketch.Document.Name, sketch.Name))
    if hidden is None:  # (opened by FreeCAD's own commands: as it is now)
        hidden = not body_visibility.body_shown(body)
    if hidden and step is not None and sketch_external.freed(sketch, body, place):
        # used up by a step after the sketch (a later Combine took it): there at the sketch
        hidden = False
        if body.ViewObject is not None and not body.ViewObject.Visibility:
            tv.show([body])
    if hidden:
        # (wave 7, fix-9) the person hid the body (a sketch of it shows on its own):
        # editing the sketch leaves its solid hidden, as in Fusion. FreeCAD's edit
        # shows the objects the sketch projects from (Show links: Auto project put the
        # face's edges in): their step goes again, in the same TempoVis (put back as
        # it was by Finish Sketch).
        on = [o for o in solids if o.ViewObject.Visibility]
        if on:
            tv.hide(on)
        return body
    if step is not None and step.ViewObject is not None and not step.ViewObject.Visibility:
        tv.show([step])  # PartDesign hides the step shown before (TempoVis notes it)
    others = [o for o in solids if o is not step and o.ViewObject.Visibility]
    if others:
        tv.hide(others)
    return body


def used_by_feature(sketch):
    """A feature is built on the sketch (Extrude, Revolve, a hole's points...): Fusion hides
    a sketch once one is. The sketch's own curve objects (sketch_companions), its body and
    component, and other sketches that only project from it do not count."""
    try:
        from . import sketch_companions

        for obj in sketch.InList:
            if sketch_companions.is_companion(obj):
                continue
            if obj.TypeId in CONTAINERS or obj.TypeId == "Sketcher::SketchObject":
                continue
            return True
    except Exception as exc:
        warn("sketch: %s" % exc)
        return True  # (unknown: leave the sketch as it is shown)
    return False


CONTAINERS = ("PartDesign::Body", "App::Part", "App::DocumentObjectGroup", "App::Origin")
_SHOWN_BEFORE = {}  # (design, sketch name): the sketch was shown when it was opened
_HIDDEN_AT_OPEN = {}  # (design, sketch name): its body's solid was hidden when it was opened


def _body_hidden(sketch):
    """True when the body a sketch is in holds a solid the person hid (fix-9)."""
    try:
        from . import bodies

        body = sketch.getParentGeoFeatureGroup()
        return body is not None and bodies.solid_hidden(body)
    except Exception:
        return False


_SAVED_AT_OPEN = {}  # (design, sketch name): _design_state when it opened with nothing unsaved
# what the person makes a sketch of: a look at it leaves all of it as it was
_SKETCH_CONTENT = (
    "Geometry",
    "Constraints",
    "ExternalGeometry",
    "Placement",
    "AttachmentSupport",
    "MapMode",
    "AttachmentOffset",
    "ExpressionEngine",
    "Label",
)
_CLOSING_RECOMPUTE = "Sketch recompute"  # no-tr (the undo step FreeCAD records as a sketch closes)


def _design_state(sketch):
    """What a sketch only looked at leaves as it was: when the design was saved (by a script while the
    sketch is open, and what was drawn is undone: the file has it), its undo steps (but FreeCAD's
    recompute as the sketch closes), its name and notes (named views, the ViewCube's Home and
    Front: no undo step has them), its objects with their names and eyes, bodies' tips, the
    sketch's curves, dimensions, place and eye."""
    from . import sketch_dimension_names

    doc = sketch.Document
    vp = sketch.ViewObject
    return (
        doc.LastModifiedDate,
        tuple(n for n in doc.UndoNames if n != _CLOSING_RECOMPUTE),
        doc.Label,
        # (the highest d-number given out is Fission 180's own note, as the kept names are)
        sorted((k, v) for k, v in doc.Meta.items() if k != sketch_dimension_names.COUNTER),
        tuple((o.Name, o.Label, bool(o.Visibility)) for o in doc.Objects),
        tuple(
            (o.Name, getattr(o.Tip, "Name", ""))
            for o in doc.Objects
            if o.TypeId == "PartDesign::Body"
        ),
        bool(vp is not None and vp.Visibility),
        tuple(_content(sketch, prop) for prop in _SKETCH_CONTENT if prop in sketch.PropertiesList),
    )


def _computed_content(sketch):
    """What the sketch about to open is made of; None when it waits to be computed anyway."""
    try:
        if "Touched" in sketch.State or not sketch.isValid():
            return None
        return [_content(sketch, prop) for prop in _SOLVED if prop in sketch.PropertiesList]
    except Exception as exc:
        warn("sketch: %s" % exc)
        return None


# what FreeCAD's solve of the sketch as it opens writes again
_SOLVED = ("Geometry", "Constraints", "ExternalGeometry", "ExternalGeo", "Placement")


def _as_it_was(sketch, was):
    """FreeCAD solves a sketch as it opens and writes its curves again, so it counted as changed
    before the person touched it: Finish Sketch then built everything after it again (98 steps
    of a big design, half a minute, for a look at an early sketch). A sketch whose curves the
    solve left where they were does not count as changed; any change after this does. `was`:
    _computed_content before it opened. True when the mark was taken off."""
    try:
        if was is None or "Touched" not in sketch.State or not sketch.isValid():
            return False
        now = [_content(sketch, prop) for prop in _SOLVED if prop in sketch.PropertiesList]
        if len(now) != len(was) or not all(_same_but_noise(a, b) for a, b in zip(was, now)):
            return False
        sketch.purgeTouched()
        return True
    except Exception as exc:
        warn("sketch: %s" % exc)
        return False


# the drawing layer FreeCAD's window notes on every curve the first time a sketch opens
_DRAWN = re.compile(rb'\s*<GeoExtension type="SketcherGui::[^>]*/>|(?<=<GeoExtensions) count="\d+"')
_NUMBER = re.compile(rb"(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)")


def _rounded(x, y):
    """The rule for two numbers of a sketch that are one but for rounding: they are no more than 1e-9 apart (mm for a
    place or a length), or above 1000 no more than a millionth of a millionth of the number itself. The solver and
    FreeCAD's files move the 15th digit or so, 1e-12 mm a metre away; the kernel tells 1e-7 mm apart."""
    return x == y or abs(x - y) <= max(1e-9, 1e-12 * abs(x))


def _same_but_noise(a, b):
    """Two saved forms with the same words (but for how the curves are drawn), and the same
    numbers but for rounding (_rounded)."""
    if a == b:
        return True
    one, two = (_NUMBER.split(_DRAWN.sub(b"", text)) for text in (a, b))
    if len(one) != len(two) or one[::2] != two[::2]:
        return False
    return all(x == y or _rounded(float(x), float(y)) for x, y in zip(one[1::2], two[1::2]))


def _content(obj, prop):
    """The property's saved form (FreeCAD's dump is a zip file whose time changes)."""
    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(bytes(obj.dumpPropertyContent(prop, Compression=0)))) as z:
        return b"".join(z.read(n) for n in sorted(z.namelist()))


def _remember_saved(sketch, only_new=False):
    """Before FreeCAD opens the sketch (open_sketch; sketch_mode when FreeCAD's own commands
    open it: `only_new`, open_sketch may have noted it already): a design with nothing
    unsaved notes how it is (still_saved)."""
    try:
        key = (sketch.Document.Name, sketch.Name)
        if only_new and key in _SAVED_AT_OPEN:
            return
        _SAVED_AT_OPEN.pop(key, None)
        gdoc = Gui.getDocument(sketch.Document.Name)
        if gdoc is not None and not gdoc.Modified:
            _SAVED_AT_OPEN[key] = _design_state(sketch)
    except Exception as exc:
        warn("sketch: %s" % exc)


def remember_saved(sketch):
    """A sketch is about to open by any command (sketch_mode's window observer): notes the
    design as it is, unless open_sketch did."""
    _remember_saved(sketch, only_new=True)


def forget_design(doc_name):
    """The design `doc_name` closed: what was noted of its sketches goes."""
    for key in [k for k in _SAVED_AT_OPEN if k[0] == doc_name]:
        _SAVED_AT_OPEN.pop(key, None)


def still_saved(doc_name, name):
    """After Finish Sketch (sketch_mode._show_finished): a sketch only looked at leaves the
    design as it was saved, as in Fusion. FreeCAD counts opening a sketch as a change (it
    turns its own display settings: the plane, the grid, what is hidden while it is open),
    so closing the design asked to save a design nobody changed. The mark is taken off when
    the design had nothing unsaved as the sketch opened and nothing of it changed since
    (the kept dimension names, Fission 180's own note, do not count: they are worked out
    the same way again). True when it was. Never raises."""
    state = _SAVED_AT_OPEN.pop((doc_name, name), None)
    if state is None:
        return False
    try:
        doc = App.getDocument(doc_name) if doc_name in App.listDocuments() else None
        sketch = doc.getObject(name) if doc is not None else None
        gdoc = Gui.getDocument(doc_name) if doc is not None else None
        if sketch is None or gdoc is None or not gdoc.Modified or gdoc.getInEdit() is not None:
            return False
        if _design_state(sketch) != state:
            return False
        gdoc.Modified = False
        log("sketch %s only looked at: the design stays as it was saved" % sketch.Label)
        return True
    except Exception as exc:
        warn("sketch: %s" % exc)
        return False


def shown_before_edit(doc_name, name):
    """The sketch was shown when Fission 180 opened it (open_sketch); None when it was
    opened some other way. Asked once (at Finish Sketch)."""
    _HIDDEN_AT_OPEN.pop((doc_name, name), None)  # (the edit is over)
    return _SHOWN_BEFORE.pop((doc_name, name), None)


@busy.says(lambda sketch: tr("Opening {sketch}", sketch=sketch.Label))
def edit_sketch(sketch):
    """Fusion: double-click a sketch in the browser or timeline to edit it. Its body is
    made active first (a sketch of another body would otherwise open in the wrong one)."""
    body = sketch.getParentGeoFeatureGroup()
    if body is not None and body.TypeId == "PartDesign::Body":
        try:
            from . import components

            components.activate_body(body)  # and its component
        except Exception as exc:
            warn("could not activate %s: %s" % (body.Label, exc))
    open_sketch(sketch)


# Timeline / browser double-click (taskui.edit_object).
EDITORS = {"Sketcher::SketchObject": edit_sketch}


class _EscFilter(QtCore.QObject):
    """Esc on the 3D view cancels Create Sketch while it waits (Fusion does)."""

    def __init__(self, on_escape):
        super().__init__()
        self.on_escape = on_escape

    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.KeyPress and event.key() == QtCore.Qt.Key_Escape:
                self.on_escape()
                return True
        except Exception as exc:
            warn("Create Sketch Esc: %s" % exc)
        return False


class SketchPicker:
    """The waiting state of Create Sketch (a task dialog with only Cancel). `then(sketch)`
    runs once the sketch is open (SOLID > CREATE > Text opens the Text dialog there)."""

    def __init__(self, body, then=None, title=tr("Create Sketch")):
        self.body = body
        self.then = then
        self.doc = body.Document
        self._closed = False
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle(title)
        self.form.setWindowIcon(ui_icon("sketch_create"))
        layout = QtWidgets.QVBoxLayout(self.form)
        self.label = QtWidgets.QLabel(tr("Click a plane or a flat face to sketch on."))
        self.label.setWordWrap(True)
        layout.addWidget(self.label)
        self.planes = None
        try:
            self.planes = PlanePicker(
                Gui.ActiveDocument.ActiveView,
                body,
                lambda plane: QtCore.QTimer.singleShot(0, lambda: self._picked((plane, ""))),
                on_face=lambda face: QtCore.QTimer.singleShot(0, lambda: self._picked(face)),
            )
            self.planes.through_curved = True
        except Exception as exc:
            warn("origin planes unavailable: %s" % exc)
        self.observer = None
        panel = self
        # Nothing selected before can be sketched on (it would have opened the sketch), and a
        # body or component left selected (its browser row) spoiled the first click: FreeCAD
        # then takes a click on that part for its parent, the whole component, and the flat
        # face was refused ("A sketch goes on a flat face or a plane").
        Gui.Selection.clearSelection()

        class Observer:
            def addSelection(self, doc, obj, sub, pnt):
                QtCore.QTimer.singleShot(30, panel._selection_changed)

        self.observer = Observer()
        Gui.Selection.addObserver(self.observer)
        self.esc = _EscFilter(lambda: QtCore.QTimer.singleShot(0, self.reject))
        self.view_widget = None
        try:
            from . import sketch_mode

            self.view_widget = sketch_mode.view_widget()  # where the keyboard goes
            if self.view_widget is not None:
                self.view_widget.installEventFilter(self.esc)
        except Exception as exc:
            warn("Create Sketch: Esc unavailable: %s" % exc)
        taskui.set_current(self)

    def _selection_changed(self):
        if self._closed:
            return
        target = sketch_target()
        if target is not None:
            self._picked(target)
        elif Gui.Selection.getSelectionEx():
            # Fusion only offers flat faces and planes; a curved face or an edge is not
            # taken (and does not stay selected), with the reason next to the mouse.
            Gui.Selection.clearSelection()
            face = self.planes.face_under if self.planes is not None else None
            if face is not None:
                # the click was on a flat face, a hair from its edge: FreeCAD selects the edge
                # there (it reaches further for one), and the click was refused
                self._picked(face)
                return
            commands.tell(tr("A sketch goes on a flat face or a plane: click one of those."))

    def _picked(self, target):
        if self._closed:
            return
        self._cleanup()
        Gui.Control.closeDialog()
        Gui.Selection.clearSelection()  # an edge clicked on the way to its face stays out
        QtCore.QTimer.singleShot(0, lambda: self._create(target))

    def _create(self, target):
        try:
            sketch = create_sketch(self.body, target)
            commands.keep_made_body(sketch.Document)
            open_sketch(sketch)
            _then(self.then, sketch)
        except Exception as exc:
            commands.drop_made_body()  # (wave 7, components-2) no sketch: no body for it
            warn("Create Sketch failed: %s" % exc)
            commands.tell(tr("The sketch could not be made here: {error}. Try another face or plane.", error=str(exc)))

    def _cleanup(self):
        self._closed = True
        if self.view_widget is not None:
            try:
                self.view_widget.removeEventFilter(self.esc)
            except Exception:
                pass
            self.view_widget = None
        if self.observer is not None:
            Gui.Selection.removeObserver(self.observer)
            self.observer = None
        if self.planes is not None:
            self.planes.remove()
            self.planes = None

    # -- task dialog API ------------------------------------------------------
    def getStandardButtons(self):
        buttons = QtWidgets.QDialogButtonBox.Cancel
        return getattr(buttons, "value", buttons)

    def reject(self):
        if self._closed:
            return True
        self._cleanup()
        Gui.Control.closeDialog()
        # (wave 7, components-2) the body Create Sketch made to show its planes, and the
        # undo step FreeCAD left open for it, go when no sketch was made
        commands.drop_made_body(getattr(self.body, "Document", None))
        log("Create Sketch cancelled")
        return True

    def accept(self):
        return self.reject()

    def finish(self):
        self.reject()


def _then(then, sketch):
    if then is None:
        return
    try:
        then(sketch)
    except Exception as exc:
        warn("after Create Sketch: %s" % exc)


@busy.says(tr("Create Sketch"))
def start(then=None, title=tr("Create Sketch")):
    """Create Sketch: on the selected plane/face at once, else let the user click one.
    `then(sketch)` runs once the sketch is open."""
    body = commands.ensure_body()
    if body is None:
        warn("Create Sketch: could not create a body")
        return None
    target = sketch_target()
    if target is not None:
        sketch = create_sketch(body, target)
        commands.keep_made_body(sketch.Document)
        open_sketch(sketch)
        _then(then, sketch)
        return sketch
    picker = SketchPicker(body, then, title)
    Gui.Control.showDialog(picker)
    log("create sketch: waiting for a plane or face")
    return picker
