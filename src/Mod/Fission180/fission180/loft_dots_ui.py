# SPDX-License-Identifier: LGPL-2.1-or-later
"""The start points of a loft's closed profiles: a ball on every outline, in the solid and the
surface Loft dialog. The balls loft to each other; drag one along its outline to untwist (or
twist) the loft, as Fusion's points are dragged. A ball comes to rest on the outline's corners
and on the middle of its sides when it is brought near them."""

import math

from . import curve_pick, warn
from . import loft_skin

SNAP_PIXELS = 9.0
STEPS = 120  # points of a round outline


class StartDot(curve_pick.PathHandle):
    """A ball that slides all the way round a closed outline."""

    def __init__(self, samples, value, snaps, on_drag=None, on_release=None):
        self.snaps = snaps
        super().__init__(samples, value, 1.0, on_drag=on_drag, on_release=on_release)

    def _nearest(self, position):
        value = super()._nearest(position)
        best = None
        for snap in self.snaps:
            x, y = self._screen(self.point_at(snap))
            d = math.hypot(float(position[0]) - x, float(position[1]) - y)
            if d <= SNAP_PIXELS and (best is None or d < best[0]):
                best = (d, snap)
        return best[1] if best is not None else value


class Dots:
    """The balls of one dialog. moved(key, [curve number, share]) is called while one is
    dragged and when it is let go."""

    def __init__(self, moved):
        self.moved = moved
        self.dots = {}
        self.shapes = {}
        self.keys = {}
        self.stood = {}  # key -> where its ball was before it was dragged

    def show(self, places):
        """places: [(key, loft_skin.Profile, point)]; the others go. One being dragged stays."""
        wanted = {key for key, _shape, _point in places}
        for key in list(self.dots):
            if key not in wanted and not self.dots[key].dragging():
                self._drop(key)
        for key, shape, point in places:
            path = shape.path
            value = path.length_at(point) / path.length
            geometry = (round(path.length, 6),) + tuple(
                round(c, 5) for p in (path.point_at(0.0), path.point_at(path.length * 0.37)) for c in p
            )
            dot = self.dots.get(key)
            self.shapes[key] = shape
            if dot is not None and (dot.moving() or self.keys.get(key) == geometry):
                if not dot.moving():
                    if abs(dot.value() - value) > 1e-9:
                        dot.set_value(value)
                    self.stood[key] = dot.value()
                continue
            self._drop(key)
            self.shapes[key] = shape
            try:
                self.dots[key] = StartDot(
                    _samples(path),
                    value,
                    _snaps(path),
                    on_drag=lambda v, k=key: self._dragged(k, v),
                    on_release=lambda v, k=key: self._dragged(k, v),
                )
                self.keys[key] = geometry
                self.stood[key] = value
            except Exception as exc:
                warn("loft start point: %s" % exc)

    def _dragged(self, key, value):
        try:
            shape = self.shapes[key]
            self.moved(key, loft_skin.start_at(shape, shape.at(value)[0]))
        except Exception as exc:
            warn("loft start point: %s" % exc)

    def starts(self):
        """{key: the start point where every ball was before one was dragged}. (Where it is now, the first move of a
        ball was compared with itself: dragged so quickly that there was only one, nothing changed.)"""
        found = {}
        for key, dot in self.dots.items():
            shape = self.shapes[key]
            found[key] = loft_skin.start_at(shape, shape.at(self.stood.get(key, dot.value()))[0])
        return found

    def at(self, position):
        """True when the screen place (Coin's) is on a ball."""
        return any(dot.hit(position) for dot in self.dots.values())

    def busy(self):
        return any(dot.busy() for dot in self.dots.values())

    def dragging(self):
        return any(dot.dragging() for dot in self.dots.values())

    def _drop(self, key):
        dot = self.dots.pop(key, None)
        self.keys.pop(key, None)
        self.shapes.pop(key, None)
        self.stood.pop(key, None)
        if dot is not None:
            try:
                dot.remove()
            except Exception:
                pass

    def remove(self):
        for key in list(self.dots):
            self._drop(key)


def _samples(path):
    found = []
    for edge, start, length in zip(path.edges, path.starts, path.lengths):
        straight = edge.Curve.TypeId in ("Part::GeomLine", "Part::GeomLineSegment")
        count = 1 if straight else max(8, int(STEPS * length / path.length))
        for k in range(count):
            s = start + length * k / float(count)
            found.append((s / path.length, path.point_at(s)))
    found.append((1.0, path.point_at(path.length)))
    return found


def _snaps(path):
    found = []
    for start, length in zip(path.starts, path.lengths):
        found += [start / path.length, (start + length / 2.0) / path.length]
    return found
