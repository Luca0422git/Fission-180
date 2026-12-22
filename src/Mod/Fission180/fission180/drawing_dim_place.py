# SPDX-License-Identifier: LGPL-2.1-or-later
"""A dimension's text stays beside what it measures when the design changes (no Qt).

TechDraw keeps the text's place as a distance from the middle of its view. When a shaft got 20 mm
longer, its ends went 10 mm outwards each and the texts stayed: the diameter of the end stood on
the shaft, and "28" was no longer over its line (drawing workflows, 2026-12-22). Here a text moves
as far as the middle of what it measures did, so it keeps the place a person gave it beside the
part.

Known in memory only: where the text and that middle were at the last look. A text that is
somewhere else by now was moved by a person, turned or scaled with its view, or put back by Undo:
that is its place from there on, and nothing is moved for it.
"""

from . import drawing
from . import warn

_LAST = {}  # (design, dimension) -> (middle x, middle y, text X, text Y), mm on the sheet
LEAST = 1e-3


def middle_of(dim):
    """The middle of what a dimension measures, on the sheet from its view's middle (y up): of
    a length's two points, a circle's centre, an angle's corner. None: cannot be told."""
    view, _name = dim.References2D[0]
    if dim.Type in drawing.core.LINEAR_TYPES:
        p, q = dim.getLinearPoints()  # (y down)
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
    text = (drawing._value(dim.X), drawing._value(dim.Y))
    was = _LAST.get(key)
    moved = False
    if was is not None and max(abs(was[2] - text[0]), abs(was[3] - text[1])) < LEAST:
        dx, dy = middle[0] - was[0], middle[1] - was[1]
        if max(abs(dx), abs(dy)) < LEAST:
            return False
        text = (text[0] + dx, text[1] + dy)
        dim.X, dim.Y = text
        moved = True
    _LAST[key] = middle + text
    return moved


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
