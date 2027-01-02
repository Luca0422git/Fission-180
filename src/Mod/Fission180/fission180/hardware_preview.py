# SPDX-License-Identifier: LGPL-2.1-or-later
"""INSERT > Hardware...: a see-through copy of the part under the pointer, where a click
would put it, before the click (Fusion's Insert Fastener shows the fastener on the hole
under the pointer). Window side only; the Hardware dialog (hardware_ui.py) starts it.

Cheap by design: the part's solid is built and meshed once per set of options (a
see-through Coin node, never pickable: clicks go through to what is under it) and only its
transform follows the pointer. Where it goes comes from the same rules as a click
(hardware_place.spot, hardware.fit_to_place: a hole's size and seat, a screw's stack, a
sketch point's normal); what a place reads is kept per face or edge (a flat face's place
is worked out from the face kept, at the pointer). Nothing in the design changes, nothing
goes into the undo history. Hidden while the pointer is on nothing the dialog takes, on the
part itself, or outside the 3D view. Never raises.
"""

import json

import FreeCAD as App

from . import hardware, hardware_place, warn
from . import hardware_core as core
from .compat import QtCore

HOVER_MS = 30  # the pointer's moves are looked at this often at most
COLOUR = (0.55, 0.72, 0.95)
TRANSPARENCY = 0.55
_NODES_KEPT = 8
FAR = 1.0e6  # mm: "beyond the end of the axis" for any part


def start(panel):
    """A PointerPreview for the dialog's design in its 3D view, or None (no window, no 3D
    view)."""
    try:
        if not App.GuiUp:
            return None
        import FreeCADGui as Gui

        gdoc = Gui.getDocument(panel.doc.Name)
        view = gdoc.ActiveView if gdoc is not None else None
        if view is None or not hasattr(view, "getSceneGraph"):
            return None
        return PointerPreview(panel, view)
    except Exception as exc:
        warn("Hardware preview: %s" % exc)
        return None


def stop(preview):
    if preview is None:
        return
    try:
        preview.close()
    except Exception as exc:
        warn("Hardware preview: %s" % exc)


class PointerPreview:
    def __init__(self, panel, view):
        from pivy import coin

        self.panel = panel
        self.view = view
        self.position = None
        self.shown = None  # (object name, element, placement of the part) while shown
        self.why = ""  # why nothing is shown (tests)
        self.places = {}  # (object name, element) -> place, or a flat face kept
        self.nodes = {}  # options key -> Coin node of the part's solid
        self.root = coin.SoSeparator()
        self.root.setName("Fission180HardwarePreview")
        style = coin.SoPickStyle()
        style.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(style)
        self.transform = coin.SoTransform()
        self.root.addChild(self.transform)
        self.switch = coin.SoSwitch()
        self.switch.whichChild = coin.SO_SWITCH_NONE
        self.root.addChild(self.switch)
        view.getSceneGraph().addChild(self.root)
        self.timer = QtCore.QTimer()
        self.timer.setSingleShot(True)
        self.timer.setInterval(HOVER_MS)
        self.timer.timeout.connect(self._update)
        self.callback = view.addEventCallback("SoLocation2Event", self._moved)

    # -- events ------------------------------------------------------------------------------------
    def _moved(self, info):
        try:
            self.position = tuple(info["Position"])
            if not self.timer.isActive():
                self.timer.start()
        except Exception:
            pass

    def _update(self):
        try:
            self.show_at(self.position)
        except Exception as exc:
            warn("Hardware preview: %s" % exc)
            self.hide()

    # -- what is under the pointer ------------------------------------------------------------------
    def _under(self, position):
        """(object, element, point) of what a click at `position` would select: the nearest
        pick, else (refused: a round edge's seam corner, a hole's wall behind) the nearest
        one the dialog takes, as Fission 180's selection falls through; or None."""
        from . import joints_ui

        first = self._resolve(joints_ui.object_info(self.view, position))
        if first is not None and self.panel.allow(first[0], first[1]):
            return first
        try:
            hits = list(self.view.getObjectsInfo(position) or [])
        except Exception:
            hits = []
        for info in hits:
            found = self._resolve(info)
            if found is not None and self.panel.allow(found[0], found[1]):
                return found
        return first

    def _resolve(self, info):
        from . import hole_common

        if not info or not info.get("Object"):
            return None
        doc = App.getDocument(info["Document"]) if info.get("Document") else self.panel.doc
        root = info.get("ParentObject")
        sub = info.get("SubName") or ""
        if root is None:
            root = doc.getObject(info.get("Object"))
            sub = info.get("Component") or ""
        elif isinstance(root, str):
            root = doc.getObject(root)
        if root is None or doc is not self.panel.doc:
            return None
        obj, short = hole_common.resolve(root, sub)
        if obj is None:
            return None
        return obj, short, App.Vector(info["x"], info["y"], info["z"])

    def _place(self, obj, short, point):
        """Where a click on (obj, short) at point puts the part (hardware_place.spot), with
        what a place reads kept per face or edge."""
        key = (obj.Name, short)
        kept = self.places.get(key)
        if kept is None:
            kept = self._read(obj, short, point)
            self.places[key] = kept
        if kept[0] == "flat":
            face = kept[1]
            from . import hole

            at = hole.snap_to_face(face, point)
            return dict(kept[2], center=App.Vector(at), face_point=App.Vector(at))
        if kept[0] == "round":
            # a hole's wall or a shaft's side: the opening or end nearer the pointer along
            # the axis (what a click takes); both were read once
            axis = kept[2]
            return min(kept[1], key=lambda p: abs((point - p["center"]).dot(axis)))
        return kept[1]

    def _read(self, obj, short, point):
        """What a place on (obj, short) needs, read once: a flat face (the place follows the
        pointer on it); a hole's wall or a shaft's side (its place at each of its two
        openings or ends: reading a hole on a part with hundreds of them takes a while, and
        the pointer moves every few milliseconds); anything else (a round edge, a screw, a
        sketch point) is one place."""
        ends = hardware_place.hole_ends(obj, short) if short.startswith("Face") else []
        if ends:  # a hole's wall: read once for its two openings
            return ("round", ends, App.Vector(ends[0]["normal"]))
        place = hardware.spot(obj, short, point, skip=self.panel._own_parts())
        if short.startswith("Face") and not place.get("rim") and not place.get("sketch"):
            face = hardware_place.global_shape(obj).getElement(short)
            return ("flat", face, place)
        if short.startswith("Face") and place.get("rim") and not place.get("fastener"):
            return ("round", self._ends(obj, short, place), App.Vector(place["normal"]))
        return ("fixed", place, None)

    def _ends(self, obj, short, place):
        """The places of a hole's wall (or a shaft's side) at its two openings (ends): the
        one read, and the other read once with the pointer far beyond the other end of the
        axis (a hole's place faces out of its opening: the other one lies behind it)."""
        axis = App.Vector(place["normal"])
        centre = App.Vector(place["center"])
        if place.get("is_hole"):
            found = hardware_place.hole_ends(obj, short)  # the hole read once for both
            if found:
                return found
        ends = [place]
        for sign in (-1.0, 1.0):
            try:
                other = hardware.spot(
                    obj, short, centre + axis * (sign * FAR), skip=self.panel._own_parts()
                )
            except core.HardwareError:
                continue
            if (other["center"] - centre).Length > 1e-9:
                ends.append(other)
                break
        return ends

    def options_for(self, place):
        """The options the part would have at `place` (what a click there would set)."""
        o = core.with_defaults(dict(self.panel.options))
        o["modeled"] = False  # a cosmetic thread is enough for a preview
        if place.get("rim"):
            o = hardware.fit_to_place(o, place)
        elif place.get("face_point") is None:
            o["make_hole"] = False
        return core.check(o)

    def show_at(self, position):
        """Show the part where a click at `position` (viewport pixels) would put it; hide it
        when nothing there takes it. Returns True when shown."""
        panel = self.panel
        if position is None or panel._closed:
            return self._nothing("no pointer")  # no-tr (what the tests read)
        under = self._under(position)
        if under is None:
            return self._nothing("nothing under the pointer")  # no-tr
        obj, short, point = under
        if not panel.allow(obj, short) or panel._own_index(obj) is not None:
            return self._nothing("not taken: %s %s" % (obj.Name, short))  # no-tr
        try:
            place = self._place(obj, short, point)
            options = self.options_for(place)
        except core.HardwareError as exc:
            return self._nothing("%s %s: %s" % (obj.Name, short, exc))
        node = self._node(options)
        if node is None:
            return self._nothing("no solid")  # no-tr
        plc = hardware.frame(place)
        self.transform.translation.setValue(plc.Base.x, plc.Base.y, plc.Base.z)
        self.transform.rotation.setValue(*plc.Rotation.Q)
        if self.switch.getNumChildren() == 0 or self.switch.getChild(0) is not node:
            self.switch.removeAllChildren()
            self.switch.addChild(node)
        from pivy import coin

        self.switch.whichChild = coin.SO_SWITCH_ALL
        self.shown = (obj.Name, short, plc, options)
        self.why = ""
        return True

    def _nothing(self, why):
        self.hide()
        self.why = why
        return False

    def _node(self, options):
        key = json.dumps(options, sort_keys=True)
        node = self.nodes.get(key)
        if node is not None:
            return node
        from . import hover_ghost

        shape = hardware.solid(options)
        node = hover_ghost.build([shape], COLOUR, TRANSPARENCY)
        if node is None:
            return None
        node.ref()
        while len(self.nodes) >= _NODES_KEPT:
            old = self.nodes.pop(next(iter(self.nodes)))
            try:
                old.unref()
            except Exception:
                pass
        self.nodes[key] = node
        return node

    def visible(self):
        from pivy import coin

        return self.shown is not None and self.switch.whichChild.getValue() == coin.SO_SWITCH_ALL

    def hide(self):
        try:
            from pivy import coin

            self.switch.whichChild = coin.SO_SWITCH_NONE
        except Exception:
            pass
        self.shown = None

    def forget(self):
        """The design changed (a click placed the part, a hole was made): read places
        again."""
        self.places = {}

    def close(self):
        self.timer.stop()
        try:
            self.view.removeEventCallback("SoLocation2Event", self.callback)
        except Exception:
            pass
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass
        for node in self.nodes.values():
            try:
                node.unref()
            except Exception:
                pass
        self.nodes = {}
        self.places = {}
        self.shown = None
