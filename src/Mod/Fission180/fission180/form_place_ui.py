# SPDX-License-Identifier: LGPL-2.1-or-later
"""FORM > CREATE with the mouse, as Fusion does it: after the plane, a click sets the middle of a Box,
Plane, Cylinder, Sphere, Torus or Quadball and the next one its size on the plane (a Torus: a third one
the tube); its height is an arrow. Face: a click for each corner, on a point of the form or beside it.

A value typed in the dialog, or OK, ends the placing: the dialog's numbers count then. The places snap
to round numbers that fit the zoom."""

import math

import FreeCAD as App
import numpy as np

from . import form_tools as ft
from .form_ui import Handles

V = App.Vector
# what the second and third click set: the names of the options, and what is drawn meanwhile
SIZES = {
    "Box": (("length", "width"),),
    "Plane": (("length", "width"),),
    "Cylinder": (("diameter",),),
    "Sphere": (("diameter",),),
    "Quadball": (("diameter",),),
    "Torus": (("diameter 1",), ("diameter 2",)),
}


def round_step(mm_per_pixel, pixels=6.0):
    """1, 2 or 5 times a power of ten: the smallest such step of at least `pixels` on the screen."""
    want = max(mm_per_pixel * pixels, 1e-9)
    ten = 10.0 ** math.floor(math.log10(want))
    return next(ten * k for k in (1, 2, 5, 10) if ten * k >= want * (1 - 1e-9))


def snapped(value, step):
    return round(round(value / step) * step, 9)


def meet(origin, way, spot, normal):
    """Where the sight line meets a plane (numpy, or None when it runs along it)."""
    origin, way = np.array(tuple(origin)), np.array(tuple(way))
    across = float(way @ normal)
    if abs(across) < 0.02:
        return None
    return origin + way * (float((np.asarray(spot) - origin) @ normal) / across)


class _Drawn(Handles):
    """What both share: an overlay in the form's coordinates and the zoom's round step."""

    def __init__(self, panel):
        from . import handles3d

        super().__init__(panel)
        self.session = panel.session
        self.over = handles3d.Overlay(self.session.view3d)

    def _global(self, p):
        return self.session.placement.multVec(V(*map(float, p)))

    def _step(self, at):
        from . import handle_look

        return round_step(handle_look.mm_per_px(self.session.view3d, self._global(at)))

    def _line(self, rows, closed=False, dashed=False):
        from .form_view import PICK

        rows = [self._global(p) for p in rows]
        self.over.polyline(rows + rows[:1] if closed else rows, PICK, 2.5)

    def remove(self):
        self.over.remove()


class Place(_Drawn):
    def __init__(self, panel):
        super().__init__(panel)
        self.sizes, self.stage, self.middle, self.done = SIZES[panel.key], 0, None, False
        self.update()

    # -- while it goes on nothing is made (ToolPanel asks) ------------------------------------------------
    def busy(self):
        return not self.done and bool(self.panel.picks()["plane"])

    def prompt(self):
        if self.stage == 0:
            return "Click where its middle goes."
        return "Click to set its size." if self.stage == 1 else "Click to set the tube's size."

    def finish(self):
        """The dialog's numbers count from now."""
        if not self.done:
            self.done = True
            self.over.clear()

    def _plane(self):
        found = self.panel.picks()["plane"]
        return np.asarray(found[0].frame, dtype=float) if found else None

    def _on(self, origin, way):
        """(x, y) on the picked plane under the pointer, snapped, or None."""
        stand = self._plane()
        if stand is None:
            return None
        at = meet(origin, way, stand[:, 0], stand[:, 3])
        if at is None:
            return None
        step = self._step(at)
        x, y = (at - stand[:, 0]) @ stand[:, 1], (at - stand[:, 0]) @ stand[:, 2]
        return snapped(x, step), snapped(y, step)

    def _values(self, x, y):
        """The option values the pointer at (x, y) stands for at this stage."""
        names = self.sizes[self.stage - 1]
        dx, dy = x - self.middle[0], y - self.middle[1]
        if len(names) == 2:
            return {names[0]: 2 * abs(dx), names[1]: 2 * abs(dy)}
        far = math.hypot(dx, dy)
        if self.stage == 2:  # (the tube: its wall under the pointer)
            return {names[0]: 2 * abs(far - self.panel.values[self.sizes[0][0]] / 2)}
        step = self._step(self._place(x, y))
        return {names[0]: 2 * snapped(far, step)}

    def _place(self, x, y):
        stand = self._plane()
        return stand[:, 0] + stand[:, 1] * x + stand[:, 2] * y

    def _circle(self, radius):
        a = np.linspace(0, 2 * math.pi, 73)
        return [self._place(self.middle[0] + radius * c, self.middle[1] + radius * s)
                for c, s in zip(np.cos(a), np.sin(a))]  # fmt: skip

    def _outline(self, values):
        names = self.sizes[self.stage - 1]
        (cx, cy) = self.middle
        if len(names) == 2:
            a, b = (values[n] / 2 for n in names)
            self._line([self._place(cx + x, cy + y) for x, y in ((-a, -b), (a, -b), (a, b), (-a, b))], True)
        elif self.stage == 2:
            ring = self.panel.values[self.sizes[0][0]] / 2
            for r in (ring - values[names[0]] / 2, ring + values[names[0]] / 2):
                self._line(self._circle(max(r, 0.0)))
        else:
            self._line(self._circle(values[names[0]] / 2))

    def moved(self, origin, way):
        if not self.busy():
            return False
        at = self._on(origin, way)
        self.over.clear()
        if at is None:
            return True
        if self.stage == 0:
            size = self._step(self._place(*at)) * 2
            self._line([self._place(at[0] - size, at[1]), self._place(at[0] + size, at[1])])
            self._line([self._place(at[0], at[1] - size), self._place(at[0], at[1] + size)])
            return True
        self._line([self._place(self.middle[0], self.middle[1]), self._place(*at)])
        self._outline(self._values(*at))
        return True

    def clicked(self, origin, way):
        if not self.busy():
            return False
        at = self._on(origin, way)
        if at is None:
            return True
        panel = self.panel
        if self.stage == 0:
            self.middle = at
            panel._write("x", at[0])
            panel._write("y", at[1])
        else:
            values = self._values(*at)
            if min(values.values()) <= 0:
                return True  # (no size yet: a double click)
            for name, value in values.items():
                panel._write(name, value)
        self.stage += 1
        if self.stage > len(self.sizes):
            self.finish()
        panel.touched.update(("x", "y"))
        panel._recompute()
        self.moved(origin, way)
        return True


def height(cage, picks, values, context):
    """The Height's arrow: out of the middle of the shape, along the plane's normal."""
    if values.get("direction") == "Symmetric":
        return None
    stand = np.asarray(picks["plane"][0].frame, dtype=float)
    return stand[:, 0] + stand[:, 1] * values["x"] + stand[:, 2] * values["y"], stand[:, 3]


class Corners(_Drawn):
    """Face: the corners clicked, in the dialog's box "placed" (form_entries._face)."""

    def __init__(self, panel):
        super().__init__(panel)
        self.corners, self.mode = [], panel.values["mode"]
        self.update()

    def busy(self):
        return False

    def update(self):
        if self.panel.values["mode"] != self.mode:
            self.mode, self.corners = self.panel.values["mode"], []
            self.panel.boxes.pop("placed", None)
        self._draw()

    def _wanted(self):
        """How many corners this mode takes in all."""
        if self.mode == "Simple":
            return 4
        edges = self.panel.boxes["edges"]["edges"]
        return 0 if not edges else 2 if self.mode == "Edge" else len(edges) + 1

    def _spot(self, corner):
        look = self.session.base.look
        return look.points[look.verts[corner]] if isinstance(corner, int) else np.array(corner)

    def _at(self, origin, way):
        """A point of the form's number, or a place on the plane that faces the eye most, through
        the last corner."""
        mouse = self.session.mouse
        found = mouse.under(mouse.at, ("points",))
        if found is not None:
            return int(found[1])
        through = np.zeros(3)
        if self.corners:
            through = self._spot(self.corners[-1])
        elif self.panel.boxes["edges"]["edges"]:
            through = self.session.cage.points[self.panel.boxes["edges"]["edges"][-1][0]]
        normal = np.eye(3)[int(np.argmax(np.abs(np.array(tuple(way)) + (0, 0, 1e-6))))]
        if abs(way.z) > 0.35:  # (seen from a slant: the level plane, as a sketch on XY)
            normal = np.array((0.0, 0.0, 1.0))
        at = meet(origin, way, through, normal)
        if at is None:
            return None
        step = self._step(at)
        flat = np.abs(normal) < 0.5
        at[flat] = [snapped(v, step) for v in at[flat]]
        return tuple(float(v) for v in at)

    def clicked(self, origin, way):
        wanted = self._wanted()
        if not wanted or (self.mode != "Simple" and self.panel.active != "points"
                          and self.session.mouse.under(self.session.mouse.at) is not None):  # fmt: skip
            return False  # (the edges come first)
        if len(self.corners) >= wanted:
            return True
        at = self._at(origin, way)
        if at is None or at in self.corners:
            return True
        self.corners.append(at)
        self.panel.boxes["placed"] = dict(ft.empty_picks(), corners=list(self.corners))
        self.panel._recompute()
        return True

    def moved(self, origin, way):
        wanted = self._wanted()
        if not wanted or len(self.corners) >= wanted:
            return False
        at = self._at(origin, way)
        self._draw(at)
        return False

    def _draw(self, more=None):
        from .form_view import PICK

        self.over.clear()
        spots = [self._spot(c) for c in self.corners] + ([self._spot(more)] if more is not None else [])
        if len(spots) > 1:
            self._line(spots, closed=len(spots) > 2)
        for spot in spots:
            self.over.marker(self._global(spot), PICK)

    def undo_inside(self):
        """Ctrl+Z takes the last corner back."""
        if not self.corners:
            return False
        self.corners.pop()
        self.panel.boxes["placed"] = dict(ft.empty_picks(), corners=list(self.corners))
        self.panel._recompute()
        return True

    def prompt(self):
        wanted = self._wanted()
        if len(self.corners) < wanted:
            return "Click corner %d of %d: a point of the form, or a place beside it." % (
                len(self.corners) + 1, wanted)  # fmt: skip
        return ""


def handles_for(key):
    """The class that places this tool's shape, or None."""
    return Corners if key == "Face" else Place if key in SIZES else None


def arrow_for(key, option):
    return height if key in SIZES and option.name == "height" else option.handle
