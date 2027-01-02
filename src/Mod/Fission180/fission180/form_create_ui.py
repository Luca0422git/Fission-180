# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form > Create: placing a shape with the mouse. After the plane: a click for its middle, the size
follows the mouse, a click takes it (Fusion's way; a number typed in the dialog ends the placing). And
Face: its corners clicked one by one, on points of the form or beside it.

form_entries gives these to form_tools.Tool as `handles`; form_mouse sends the clicks (rays in the
form's own coordinates)."""

import FreeCAD as App
import numpy as np

from . import form_snap, taskui
from .form_entries import frame
from .form_ui import Handles
from .primitives_core import nice_floor, round_to
from .i18n import tr


def _point(vector):
    return np.array([vector.x, vector.y, vector.z], dtype=float)


def _hit(origin, way, matrix):
    """Where the sight line meets the plane of a 4 x 4 matrix, or None (seen from the side)."""
    normal, at, ray = matrix[:3, 2], _point(origin), _point(way)
    down = float(ray @ normal)
    if abs(down) < 1e-3:
        return None
    return at + ray * (float((matrix[:3, 3] - at) @ normal) / down)


def _step(session, point):
    """Round steps that suit the zoom."""
    there = session.placement.multVec(App.Vector(*map(float, point)))
    return nice_floor(6.0 * taskui.drawn_mm_per_pixel(session.view3d, there))


class Placing(Handles):
    """sizes: the rows the mouse sizes, along the plane's X and Y, or one that is a diameter."""

    WORDS = (tr("Click where its middle goes, or type its place and sizes."), tr("Click to take the size, or type it."))

    def __init__(self, panel, sizes):
        super().__init__(panel)
        self.sizes, self.stage, self.mine = sizes, 0, set()
        self.update()

    def _placing(self):
        typed = self.panel.touched - self.mine
        if self.stage < 2 and typed & {"x", "y", *self.sizes, "height"}:
            self.stage = 2
        return self.stage < 2 and bool(self.panel.boxes["plane"]["plane"])

    def _on_plane(self, origin, way):
        matrix = frame(self.panel.boxes["plane"])
        point = _hit(origin, way, matrix)
        if point is None:
            return None
        step = _step(self.panel.session, point)
        local = (point - matrix[:3, 3]) @ matrix[:3, :3]
        return [round_to(float(x), step) for x in local[:2]], step

    def _set(self, name, value):
        self.mine.add(name)
        self.panel.set_value(name, value)

    def clicked(self, origin, way):
        if not self._placing():
            return False
        found = self._on_plane(origin, way)
        if found is None:
            return True
        if self.stage == 0:
            for name, value in zip("xy", found[0]):
                self._set(name, value)
        else:
            self._size(found)
        self.stage += 1
        self.update()
        return True

    def moved(self, origin, way):
        if not self._placing():
            return False
        if self.stage == 1:
            found = self._on_plane(origin, way)
            if found is not None:
                self._size(found)
        return True

    def _size(self, found):
        (x, y), step = found
        away = [abs(x - self.panel.values["x"]), abs(y - self.panel.values["y"])]
        if len(self.sizes) == 1:
            away = [round_to(float(np.hypot(*away)), step)]
        if min(away) < max(step, 1e-3):
            return  # (still on the middle: it keeps its size)
        for name, value in zip(self.sizes, away):
            if abs(self.panel.values[name] - 2.0 * value) > 1e-9:
                self._set(name, 2.0 * value)

    def update(self):
        message = self.panel.message
        if self._placing():
            if not message.text() or message.text() in self.WORDS:
                message.setText(self.WORDS[self.stage])
        elif message.text() in self.WORDS:
            message.setText("")


class Corners(Handles):
    """Face: each click is a corner, a point of the form when one is under the mouse, else the place on
    the plane through the corners there are (at first the form's own XY, or the plane seen face on).
    Object Snap: the place on the body under the mouse, so a form can be drawn over a scan."""

    def __init__(self, panel):
        super().__init__(panel)
        self.corners, self.mode, self.targets = [], "Simple", None
        self.panel.boxes["placed"] = {"corners": self.corners}
        self.drawn = None
        self.update()

    def _plane(self, way):
        cage, spots = self.panel.session.cage, self._spots()
        out = np.eye(4)
        if len(spots) >= 3:
            normal = np.cross(spots[1] - spots[0], spots[2] - spots[0])
            if np.linalg.norm(normal) > 1e-9:
                out[:3, 2] = normal / np.linalg.norm(normal)
                out[:3, 3] = spots[0]
                return out
        look = np.abs(_point(way))
        axis = 2 if look[2] > 0.3 else int(np.argmax(look))
        out[:3, 2] = np.eye(3)[axis]
        edges = self.panel.picks()["edges"]
        if spots:
            out[:3, 3] = spots[0]
        elif edges and len(cage.points):
            out[:3, 3] = cage.points[edges[0][0]]
        return out

    def _spots(self):
        cage = self.panel.session.cage
        return [cage.points[c] if isinstance(c, int) else np.array(c) for c in self.corners]

    def _under(self, origin, way):
        """The point of the form nearest to the sight line, within a few pixels."""
        cage, session = self.panel.session.cage, self.panel.session
        if not len(cage.points):
            return None
        look = session.base.look
        places = look.points[look.verts] if look is not None and look.count else cage.points
        at, ray = _point(origin), _point(way)
        far = places - at
        gap = np.linalg.norm(far - np.outer(far @ ray, ray), axis=1)
        i = int(gap.argmin())
        there = session.placement.multVec(App.Vector(*map(float, places[i])))
        return i if gap[i] < 8.0 * taskui.drawn_mm_per_pixel(session.view3d, there) else None

    def _on_body(self, origin, way):
        """Object Snap: where the sight line meets the first body in sight, or None."""
        if not self.panel.values["object_snap"]:
            return None
        if self.targets is None:
            self.targets = form_snap.targets_in_sight(self.panel.session.context())
        at, ray = _point(origin), _point(way)
        hits = [form_snap.along(target.triangles, at, ray / np.linalg.norm(ray)) for target in self.targets]
        hits = [one[0] for one in hits if one is not None]
        return min(hits, key=lambda one: float((one - at) @ ray)) if hits else None

    def _need(self):
        values, picks = self.panel.values, self.panel.picks()
        if values["mode"] == "Edge":
            return 2
        if values["mode"] == "Chain":
            return len({p for e in picks["edges"] for p in e})
        return 4

    def clicked(self, origin, way):
        need = self.panel.need()
        if need is None or need.name != "points":  # (the Edge box: the form's own picking)
            return False
        if len(self.corners) >= self._need():
            return False
        i = self._under(origin, way)
        if i is None:
            point = self._on_body(origin, way)
            if point is not None:  # (as clicked: rounded it would leave the body)
                self.corners.append(tuple(float(x) for x in point))
            else:
                point = _hit(origin, way, self._plane(way))
                if point is None:
                    return True
                step = _step(self.panel.session, point)
                self.corners.append(tuple(round_to(float(x), step) for x in point))
        elif i in self.corners:
            if self.corners[-1] == i:
                self.corners.pop()  # (clicked again it goes)
        else:
            self.corners.append(i)
        self.panel.schedule()
        self.update()
        return True

    def update(self):
        from . import handles3d
        from .form_view import PICK

        session, mode = self.panel.session, self.panel.values["mode"]
        if mode != self.mode:  # (an edge is asked for first, then the corners)
            self.mode = mode
            self.panel.activate("points" if mode == "Simple" else "edges")
        elif mode == "Edge" and self.panel.active == "edges" and self.panel.picks()["edges"]:
            self.panel.activate("points")
        if self.drawn is None:
            self.drawn = handles3d.Overlay(session.view3d)
        self.drawn.clear()
        rows = [session.placement.multVec(App.Vector(*map(float, p))) for p in self._spots()]
        if len(rows) > 1:
            self.drawn.polyline(rows + (rows[:1] if len(rows) > 2 else []), PICK, 3.0)
        if self.panel.result is None and self.panel.active == "edges" and mode != "Simple":
            self.panel.message.setText(tr("Select an open edge of the form.") if mode == "Edge" else
                                       tr("Select open edges in a row, then click Corners."))  # fmt: skip
        elif len(self.corners) < self._need() and self.panel.result is None:
            self.panel.message.setText(tr("Click corner {number} of {count}.", number=len(self.corners) + 1, count=self._need()))

    def remove(self):
        if self.drawn is not None:
            self.drawn.remove()
            self.drawn = None
