# SPDX-License-Identifier: LGPL-2.1-or-later
"""A dimension's text stays beside what it measures when the design changes (no Qt).

TechDraw keeps the text's place as a distance from the middle of its view. When a shaft got 20 mm
longer, its ends went 10 mm outwards each and the texts stayed: the diameter of the end stood on
the shaft, and "28" was no longer over its line (drawing workflows, 2026-12-22). Here a text moves
as far as the middle of what it measures did, so it keeps the place a person gave it beside the
part.

Known in memory only: where the text and that middle were at the last look. A text that is
somewhere else by now was moved by a person, turned or scaled with its view, or put back by Undo:
that is its place from there on, and nothing is moved for it. A text is never carried over the
sheet's frame: it stops there, and goes back from where it would have been.
"""

from . import drawing
from . import warn

# (design, dimension) -> (the middle, the text, the text without the frame), each (x, y) in mm on
# the sheet from the middle of the view
_LAST = {}
LEAST = 1e-3
INSIDE = 6.0  # mm a carried text's middle stays from the frame


def middle_of(dim):
    """The middle of what a dimension measures, on the sheet from its view's middle (y up): of
    a length's two points, a circle's centre, an angle's corner. None: cannot be told."""
    view, _name = dim.References2D[0]
    if dim.Type in drawing.core.LINEAR_TYPES:
        p, q = dim.getLinearPoints()  # (y down)
        if (p - q).Length < 1e-9:
            return None  # (just opened: drawn, not measured yet; its number was carried off)
        return (p.x + q.x) / 2.0, -(p.y + q.y) / 2.0
    names = [n for _v, subs in dim.References2D for n in ([subs] if isinstance(subs, str) else subs)]
    infos = [drawing.edge_info(view, n) for n in names]
    if not infos or None in infos:
        return None
    if "center" in infos[0]:
        spot = infos[0]["center"]
    elif len(infos) == 2 and all(i["kind"] == "line" for i in infos):
        spot = drawing._intersection(*[(i["p1"], i["p2"]) for i in infos])
    else:
        return None
    if spot is None:
        return None
    x, y = drawing.local_to_page(view, spot)
    x0, y0 = drawing.view_position(view)
    return x - x0, y - y0


def follow(dim):
    """True when the text went along with what the dimension measures."""
    key = (dim.Document.Name, dim.Name)
    if not dim.References2D:
        _LAST.pop(key, None)  # (put aside: what it measured is gone)
        return False
    try:
        middle = middle_of(dim)
    except Exception:
        middle = None  # (TechDraw has not measured it yet)
    if middle is None:
        return False
    text = free = (drawing._value(dim.X), drawing._value(dim.Y))
    was = _LAST.get(key)
    moved = False
    if was is not None and _near(was[1], text):
        if _near(was[0], middle):
            return False
        free = tuple(f + m - w for f, m, w in zip(was[2], middle, was[0]))
        spot = on_sheet(dim.References2D[0][0], text, free)
        if not _near(spot, text):
            text = spot
            dim.X, dim.Y = text
            moved = True
    _LAST[key] = (middle, text, free)
    return moved


def beside(dim):
    """Where the number of a dimension too short for it goes (12.7 of 0.5 in lay over both extension
    lines): [(x, y)] on the sheet, the nearer first; [] when it has room, is an upright one laid out
    level (ASME: drawing_settings puts it beside the line), or is not measured yet."""
    from . import drawing_dims_core, drawing_settings

    if dim.Type not in drawing.core.LINEAR_TYPES or not dim.References2D:
        return []
    level = drawing_settings.level(drawing.page_of(dim))
    p, q = dim.getLinearPoints()  # (from the view's middle, y down)
    way = {"DistanceX": (1.0, 0.0), "DistanceY": (0.0, 1.0)}.get(dim.Type)
    far = (p - q).Length
    if far < 1e-9:
        return []
    if way is None:
        way = ((q.x - p.x) / far, (p.y - q.y) / far)
    if level and abs(way[1]) > 1e-6:
        return []
    at = (drawing._value(dim.X), drawing._value(dim.Y))
    along = at[0] * way[0] + at[1] * way[1]
    wide = drawing.text_width(drawing.dimension_text(dim), drawing_settings.size_of(dim))
    if level:  # (in its line, between the arrows)
        wide += 2.0 * drawing_settings.LEVEL_ARROW
    ends = [e.x * way[0] - e.y * way[1] for e in (p, q)]
    x, y = drawing.view_position(dim.References2D[0][0])
    return [
        (x + at[0] + way[0] * (spot - along), y + at[1] + way[1] * (spot - along))
        for spot in drawing_dims_core.beside(ends, along, wide) or []
    ]


def set_beside(dim):
    """Put the number of a short dimension beside it when it lies over its extension lines.
    True when it moved."""
    spots = beside(dim)
    if spots:
        drawing.place_dimension(dim, spots[0])
    return bool(spots)


def forget(doc_name):
    """A design was closed: another of its name starts without its places."""
    for key in [k for k in _LAST if k[0] == doc_name]:
        del _LAST[key]


def _near(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1])) < LEAST


def on_sheet(view, text, free, inside=INSIDE):
    """The place `free` (mm on the sheet from the view's middle) for what is at `text` now,
    stopped `inside` the frame when it was within that."""
    page = drawing.page_of(view)
    x, y = drawing.view_position(view)
    frame = drawing.core.frame_rect(drawing.standard_of(page), drawing.sheet_of(page))
    out = []
    for now, to, base, low, high in ((text[0], free[0], x, 0, 2), (text[1], free[1], y, 1, 3)):
        low, high = frame[low] + inside - base, frame[high] - inside - base
        if low <= now <= high:
            to = max(low, min(high, to))
        out.append(to)
    return tuple(out)


def follow_page(page):
    """follow for every dimension of a sheet. True when one moved. Never raises."""
    changed = False
    for obj in drawing.annotations(page):
        if obj.TypeId != drawing.DIMENSION:
            continue
        try:
            if all(drawing.has_geometry(v) for v, _s in obj.References2D):
                changed |= follow(obj)
        except Exception as exc:
            warn("place of dimension %s: %s" % (getattr(obj, "Label", "?"), exc))
    return changed
