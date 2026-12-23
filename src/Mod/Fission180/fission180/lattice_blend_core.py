# SPDX-License-Identifier: LGPL-2.1-or-later
"""The blend of a lattice into the skin round it: walls and struts run into it with a round instead of a
sharp corner (Fusion: Blend Distance). Numpy alone; lattice_core.make and fill_hollows use it.

The empty space next to the skin is where two lengths are both more than 0: `a`, how much deeper than the
skin a point is, and `b`, how far outside the wall or strut. A ball of radius r that lies against both
has its middle where a = r and b = r, and what it cannot reach in the corner is filled. How far a point
is from that middle follows from a, b and the angle between the two surfaces (c: the cosine between
the ways a and b grow): it is d with d . na = r - a and d . nb = r - b, so
|d|^2 = ((r-a)^2 + (r-b)^2 - 2 c (r-a) (r-b)) / (1 - c^2), and the round is where |d| = r. It counts between
the two places where the ball touches; beyond them the surfaces are as they were.

In a hollow (Fill: Closed Hollow) the lattice is cut off by the hollow's own faces, which must stay as
they are: there the formula must not come near 0 on the bare wall. So below the wall, and beyond the
place where the ball touches it, it is how far a point is from that place, along the wall."""

import numpy as np

SHARPEST = 0.8  # the cosine of the sharpest corner (37 degrees) that gets the whole radius: in sharper
# ones, up to a wall that runs along the skin, the ball would fill every gap it does not fit in
FLATTEST = 0.98


class Blend:
    """`radius` in mm, `step`: the grid's; `hollow`: see above."""

    def __init__(self, radius, step, hollow=False):
        self.radius, self.step, self.hollow = float(radius), float(step), bool(hollow)

    @staticmethod
    def reach_of(radius, step):
        """How much deeper than the skin the depth must be right (Depth's `reach`)."""
        return radius * (1.0 + SHARPEST) + 1.5 * step

    def layers(self, source):
        """`source`: (a, [b of each empty space], or None: nothing here) for each layer of the grid, bottom to
        top; this: the formulas [f of each empty space] (or a alone, where nothing is) for each, one layer later."""
        before = here = None
        for after in source:
            if here is not None:
                yield self._layer(before, here, after)
            before, here = here, after
        if here is not None:
            yield self._layer(before, here, None)

    def _layer(self, before, here, after):
        a, spaces = here
        if spaces is None:
            return a
        under = before if before is not None and before[1] is not None else here
        over = after if after is not None and after[1] is not None else here
        high = max(1, (under is not here) + (over is not here))
        a = np.asarray(a)
        ny, nx = a.shape
        near, far = -2.0 * self.step, self.radius * (1.0 + SHARPEST)
        close = (a > near) & (a < far)
        out = []
        for i, b in enumerate(spaces):
            b = np.broadcast_to(b, a.shape)
            f = b.copy() if self.hollow else np.minimum(a, b)
            at = np.flatnonzero(close & (b > near) & (b < far))
            if len(at):
                x, y = at % nx, at // nx
                sides = (at - (x > 0), at + (x < nx - 1)), (at - nx * (y > 0), at + nx * (y < ny - 1))
                c = self._cosine(a, b, under[0], over[0], np.broadcast_to(under[1][i], a.shape),
                                 np.broadcast_to(over[1][i], a.shape), at, sides, high)
                here_a, here_b = a.reshape(-1)[at].astype(float), b.reshape(-1)[at].astype(float)
                f.reshape(-1)[at] = self._round(here_a, here_b, c)
            out.append(f)
        return out

    @staticmethod
    def _cosine(a, b, a_under, a_over, b_under, b_over, at, sides, high):
        """The cosine between the ways a and b grow, at the points `at`, from the grid's points beside them."""
        dot = one = two = 0.0
        flat_a, flat_b = np.ravel(a), np.ravel(b)
        for low, up in sides:
            wide = np.maximum(((up - at) != 0).astype(int) + ((at - low) != 0), 1)
            ga, gb = (flat_a[up] - flat_a[low]) / wide, (flat_b[up] - flat_b[low]) / wide
            dot, one, two = dot + ga * gb, one + ga * ga, two + gb * gb
        ga = (np.ravel(a_over)[at] - np.ravel(a_under)[at]) / high
        gb = (np.ravel(b_over)[at] - np.ravel(b_under)[at]) / high
        dot, one, two = dot + ga * gb, one + ga * ga, two + gb * gb
        return np.clip(dot / np.sqrt(np.maximum(one * two, 1e-30)), -SHARPEST, FLATTEST).astype(float)

    def _round(self, a, b, c):
        r, square = self.radius, 1.0 - c * c
        da, db = r - a, r - b
        ball = r - np.sqrt(np.maximum(da * da + db * db - 2.0 * c * da * db, 0.0) / square)
        by_a, by_b = da - c * db >= 0, db - c * da >= 0  # (between the two places where it touches)
        if not self.hollow:
            return np.where(by_a & by_b, ball, np.minimum(a, b))
        along = (b - c * a - r * (1.0 - c)) / np.sqrt(square)
        f = np.where(by_a, np.where(by_b, ball, np.hypot(along, a)), b)
        return np.where(a <= 0, along, f)
