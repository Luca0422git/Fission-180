# SPDX-License-Identifier: LGPL-2.1-or-later
"""Finds what is near a place: a grid of square cells over the board, each knowing what touches it."""


class Grid:
    """`add(key, bounds)`, `remove(key)`, `near(bounds)`. A key is anything that can be in a set; bounds are
    (x1, y1, x2, y2) in whole nanometres. What covers very many cells is kept apart and looked at every time."""

    MOST = 400  # cells of one thing

    def __init__(self, cell=1_000_000):
        self.cell = max(1, int(cell))
        self._cells = {}
        self._where = {}  # key -> bounds
        self._big = {}

    def __len__(self):
        return len(self._where)

    def __contains__(self, key):
        return key in self._where

    def __iter__(self):
        return iter(self._where)

    def bounds(self, key):
        return self._where[key]

    def add(self, key, bounds):
        """Puts it in, or moves it there when it is in already."""
        if key in self._where:
            self.remove(key)
        x1, y1, x2, y2 = bounds
        self._where[key] = bounds
        cell = self.cell
        c1, r1, c2, r2 = x1 // cell, y1 // cell, x2 // cell, y2 // cell
        if (c2 - c1 + 1) * (r2 - r1 + 1) > self.MOST:
            self._big[key] = True
            return
        cells = self._cells
        for c in range(c1, c2 + 1):
            for r in range(r1, r2 + 1):
                there = cells.get((c, r))
                if there is None:
                    cells[c, r] = [key]
                else:
                    there.append(key)

    def remove(self, key):
        bounds = self._where.pop(key, None)
        if bounds is None:
            return
        if self._big.pop(key, None):
            return
        x1, y1, x2, y2 = bounds
        cell, cells = self.cell, self._cells
        for c in range(x1 // cell, x2 // cell + 1):
            for r in range(y1 // cell, y2 // cell + 1):
                there = cells[c, r]
                there.remove(key)
                if not there:
                    del cells[c, r]

    def near(self, bounds, margin=0):
        """The set of the keys whose bounds touch `bounds` made bigger by `margin`."""
        x1, y1, x2, y2 = bounds
        x1, y1, x2, y2 = x1 - margin, y1 - margin, x2 + margin, y2 + margin
        cell, cells, where = self.cell, self._cells, self._where
        c1, r1, c2, r2 = x1 // cell, y1 // cell, x2 // cell, y2 // cell
        keys = set(self._big)
        if (c2 - c1 + 1) * (r2 - r1 + 1) > len(cells):
            if len(where) < 3 * len(cells):
                keys = where
            else:
                for (c, r), there in cells.items():
                    if c1 <= c <= c2 and r1 <= r <= r2:
                        keys.update(there)
        else:
            for c in range(c1, c2 + 1):
                for r in range(r1, r2 + 1):
                    there = cells.get((c, r))
                    if there:
                        keys.update(there)
        found = set()
        for key in keys:
            a1, b1, a2, b2 = where[key]
            if a1 <= x2 and a2 >= x1 and b1 <= y2 and b2 >= y1:
                found.add(key)
        return found

    def pairs(self, margin=0):
        """Every two keys whose bounds are within `margin` of each other, each pair once."""
        order = {key: number for number, key in enumerate(self._where)}
        for key, bounds in list(self._where.items()):
            mine = order[key]
            for other in self.near(bounds, margin):
                if order[other] > mine:
                    yield key, other
