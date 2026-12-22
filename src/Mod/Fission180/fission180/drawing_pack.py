# SPDX-License-Identifier: LGPL-2.1-or-later
"""Views, their balloons and the parts list packed on one sheet (pure logic, no FreeCAD).

A small winch of six parts on an A4 came out at 1:4 in a corner of an empty sheet, though 1:2 fits
when the isometric view and the parts list go where there is paper (drawings through the AI
connector, 2026-12-22). Here the arrangement is tried before a smaller scale is: the base view with
its views in line anywhere on the sheet, the isometric ones in any free place, the parts list in any
corner, the balloons on the sides of their view where they have room.
"""

import math

from .drawing_core import BALLOON_ELBOW, BALLOON_GAP, BALLOON_SIZE, rects_overlap

RING = BALLOON_GAP + BALLOON_SIZE / 2.0 + 1.0  # mm of paper a row of balloons takes beside a view
GAPS = (25.0, 16.0, 10.0)  # mm of paper between views, the most comfortable first
KEEP = 4.0  # mm between a view and the parts list or the title block
NONE = (0.0, 0.0, 0.0, 0.0)
SIDES = {"Top": (0, 1), "Bottom": (0, -1), "Right": (1, 0), "Left": (-1, 0)}
# (left, bottom, right, top) of a view with balloons there
RINGS = ((1, 1, 1, 1), (1, 0, 1, 0), (0, 1, 0, 1), (1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0),
         (0, 0, 0, 1))  # fmt: skip


def rings(size, count):
    """The margins to try round a view of `size` (w, h) on the paper for `count` balloons."""
    if not count:
        return [NONE]
    out = []
    for sides in RINGS:
        high = size[1] + (sides[1] + sides[3]) * BALLOON_GAP
        room = (sides[0] + sides[2]) * (int(high / BALLOON_SIZE) + 1)
        room += (sides[1] + sides[3]) * (int(size[0] / (BALLOON_SIZE + 2 * BALLOON_ELBOW)) + 1)
        if room >= count:
            out.append(tuple(RING * s for s in sides))
    return out or [tuple(RING * s for s in RINGS[0])]


def _places(low, high, count):
    """Places from low to high, the middle first and then outwards."""
    if high < low - 1e-9:
        return []
    middle, reach = (low + high) / 2.0, max(0.0, high - low) / 2.0
    out = [middle]
    if reach > 1e-6:
        for i in range(1, count + 1):
            out += [middle - reach * i / count, middle + reach * i / count]
    return out


def _box(x, y, size, margin):
    w, h = size[0] / 2.0, size[1] / 2.0
    return x - w - margin[0], y - h - margin[1], x + w + margin[2], y + h + margin[3]


def _tables(whole, title, table):
    """Where the parts list may be: [rectangle] at the corners and over the title block, or
    [None] without one."""
    if not table:
        return [None]
    x0, y0, x1, y1 = whole
    w, h = table
    spots = [(x1 - w, y1 - h), (x0, y1 - h), (x0, y0), (x1 - w, y0)]
    if title:
        spots += [(x1 - w, title[3] + KEEP), (title[0] - KEEP - w, y0)]
    out = []
    for x, y in spots:
        rect = (x, y, x + w, y + h)
        inside = x >= x0 - 1e-6 and y >= y0 - 1e-6 and rect[2] <= x1 + 1e-6 and rect[3] <= y1 + 1e-6
        if inside and not (title and rects_overlap(rect, title, KEEP - 1e-6)):
            out.append(rect)
    return out


def _in_line(sizes, kinds, margins, projection, gap):
    """{index: (dx, dy)} of the views in line with the base view (index 0)."""
    flip = -1 if projection == "First angle" else 1
    out = {0: (0.0, 0.0)}
    for i, kind in enumerate(kinds):
        if i == 0 or kind not in SIDES:
            continue
        sx, sy = SIDES[kind][0] * flip, SIDES[kind][1] * flip
        k = 0 if sx else 1
        ahead = (sx or sy) > 0
        near, far = (
            (margins[0][k + 2], margins[i][k]) if ahead else (margins[0][k], margins[i][k + 2])
        )
        reach = sizes[0][k] / 2.0 + near + gap + far + sizes[i][k] / 2.0
        out[i] = (sx * reach, sy * reach)
    return out


def _free(size, margin, whole, taken, want, gap, count=14):
    """The place for a view of `size` nearest `want`, `gap` off every rectangle of `taken`."""
    x0, y0, x1, y1 = whole
    best = None
    ys = _places(y0 + size[1] / 2.0 + margin[1], y1 - size[1] / 2.0 - margin[3], count)
    for x in _places(x0 + size[0] / 2.0 + margin[0], x1 - size[0] / 2.0 - margin[2], count):
        for y in ys:
            away = math.hypot(x - want[0], y - want[1])
            if best is not None and away >= best[0]:
                continue
            box = _box(x, y, size, margin)
            if not any(rects_overlap(box, rect, space) for rect, space in taken):
                best = (away, (x, y))
    return best[1] if best else None


def pack(sizes, kinds, scales, projection, whole, title=None, table=None, margins=None,
         balloons=None, blocked=(), gaps=GAPS):  # fmt: skip
    """sizes: [(w, h)] of the views at 1:1, the base view first; kinds: each one's ("" for the
    base view, Top, Right..., an isometric one's); scales: to try, the first that fits is taken;
    whole: the paper; title: the title block's rectangle; table: the parts list's (w, h);
    margins: {index: (left, bottom, right, top)} mm of paper a view's dimensions need;
    balloons: (index, how many); blocked: other rectangles to stay off.
    {"scale", "places": [(x, y)], "table": its top left corner or None}, or None."""
    wide, high = whole[2] - whole[0], whole[3] - whole[1]
    margins = margins or {}
    on, count = balloons or (0, 0)
    tables = _tables(whole, title, table)
    for scale in scales:
        real = [(w * scale, h * scale) for w, h in sizes]
        ink = sum(w * h for w, h in real) + (table[0] * table[1] if table else 0.0)
        if ink > wide * high or any(w > wide or h > high for w, h in real):
            continue
        for gap in gaps:
            for ring in rings(real[on], count):
                around = [margins.get(i, NONE) for i in range(len(real))]
                around[on] = tuple(a + b for a, b in zip(around[on], ring))
                for rect in tables:
                    keep = [(r, KEEP) for r in (title, rect) if r] + [(r, KEEP) for r in blocked]
                    places = _arranged(real, kinds, around, projection, whole, keep, gap)
                    if places:
                        corner = (rect[0], rect[3]) if rect else None
                        return {"scale": scale, "places": places, "table": corner}
    return None


def shift(moving, fixed, whole, most=150.0, step=5.0):
    """The shortest (dx, dy) that takes the rectangles `moving` together into the paper `whole` and
    off the `fixed` ones, or None: a section that found no place beside its view had one as soon
    as the views stood a little further down."""
    left, low = min(r[0] for r in moving), min(r[1] for r in moving)
    far, high = max(r[2] for r in moving), max(r[3] for r in moving)
    count = int(most / step)
    tries = sorted(
        ((i * step, j * step) for i in range(-count, count + 1) for j in range(-count, count + 1)),
        key=lambda d: (math.hypot(*d), d),
    )
    for dx, dy in tries:
        if left + dx < whole[0] or low + dy < whole[1] or far + dx > whole[2] or high + dy > whole[3]:
            continue
        moved = [(r[0] + dx, r[1] + dy, r[2] + dx, r[3] + dy) for r in moving]
        if not any(rects_overlap(m, f, KEEP / 2.0) for m in moved for f in fixed):
            return dx, dy
    return None


def _arranged(real, kinds, around, projection, whole, keep, gap):
    line = _in_line(real, kinds, around, projection, gap)
    rel = {i: _box(dx, dy, real[i], around[i]) for i, (dx, dy) in line.items()}
    left, low = min(r[0] for r in rel.values()), min(r[1] for r in rel.values())
    far, high = max(r[2] for r in rel.values()), max(r[3] for r in rel.values())
    loose = [i for i in range(len(real)) if i not in line]
    flip = -1.0 if projection == "First angle" else 1.0
    for by in _places(whole[1] - low, whole[3] - high, 6):
        for bx in _places(whole[0] - left, whole[2] - far, 6):
            boxes = [(r[0] + bx, r[1] + by, r[2] + bx, r[3] + by) for r in rel.values()]
            if any(rects_overlap(b, r, space) for b in boxes for r, space in keep):
                continue
            places = {i: (bx + dx, by + dy) for i, (dx, dy) in line.items()}
            taken = keep + [(b, gap / 2.0) for b in boxes]
            for i in loose:
                sx = -1.0 if "Left" in kinds[i] else 1.0
                sy = -1.0 if "Bottom" in kinds[i] else 1.0
                want = (bx + flip * sx * wide_of(rel), by + flip * sy * high_of(rel))
                spot = _free(real[i], around[i], whole, taken, want, gap)
                if spot is None:
                    break
                places[i] = spot
                taken = taken + [(_box(spot[0], spot[1], real[i], around[i]), gap / 2.0)]
            else:
                return [places[i] for i in range(len(real))]
    return None


def wide_of(rel):
    return max(max(abs(r[0]), abs(r[2])) for r in rel.values())


def high_of(rel):
    return max(max(abs(r[1]), abs(r[3])) for r in rel.values())
