# SPDX-License-Identifier: LGPL-2.1-or-later
"""What TechDraw has drawn of a view, read once for each drawing of it (no Qt).

    drawn = drawing_drawn.of(view)          # None when it cannot be read so
    drawn.keep("circles", work)             # work(), kept until the view is drawn again

A view of a big design has thousands of lines, most of them hidden ones, and FreeCAD gives a line by its name ("Edge17")
as a copy it turns and scales each time: whoever looked through them all waited seconds, at every look at the sheet.
TechDraw hands out its own lines all at once in a moment (getVisibleEdges(False)), and they are the same shapes (isSame)
until the view is drawn again: that says whether what was read is still right."""

import collections

import FreeCAD as App

from . import change_log, shape_read

MOST = 60  # views whose lines are held
_KNOWN = collections.OrderedDict()  # (document, view) -> Drawn


class Drawn:
    def __init__(self, visible, hidden, rest):
        self.visible, self.hidden, self.rest = visible, hidden, rest
        self._answers = {}

    def keep(self, what, work):
        if what not in self._answers:
            self._answers[what] = work()
        return self._answers[what]


def _same(some, others):
    return len(some) == len(others) and all(map(shape_read.of("isSame"), some, others))


def of(view):
    """The lines a view shows now, as TechDraw keeps them (scaled, y down): the same Drawn while they are."""
    from . import drawing

    try:
        visible, hidden = view.getVisibleEdges(False), view.getHiddenEdges(False)
        corners = [tuple(p) for p in view.getVisibleVertexes(False) + view.getHiddenVertexes(False)]
        rest = drawing.scale_of(view) or 1.0, drawing.rotation_of(view), corners
        key = view.Document.Name, view.Name
    except Exception:
        return None  # (a stand-in in a test, or nothing is drawn yet)
    known = _KNOWN.get(key)
    if known is None or known.rest != rest or not (_same(known.visible, visible) and _same(known.hidden, hidden)):
        known = _KNOWN[key] = Drawn(visible, hidden, rest)
        while len(_KNOWN) > MOST:
            _KNOWN.popitem(last=False)
    return known


class _Held:
    """A closed design's lines go (change_log)."""

    def forget(self, doc_name=None, names=None):
        for key in [k for k in _KNOWN if doc_name in (None, k[0]) and (names is None or k[1] in names)]:
            del _KNOWN[key]


change_log._KEEPERS.append(_Held())


def _in_order(view, drawn):
    """The lines as their names count them (the visible ones, the hidden ones, then what was added to the view,
    which is visible too), or None when that is not how it is."""
    from . import drawing

    visible, hidden = drawn.visible, drawn.hidden
    if not hidden:
        return visible
    count, last = len(visible), len(visible) + len(hidden) - 1
    while count > 0 and _added(view, "Edge%d" % (last - len(visible) + count)):
        count -= 1
    lines = visible[:count] + hidden + visible[count:]
    for i in {0, count - 1, count, count + len(hidden) - 1, min(count + len(hidden), last), last}:
        if i >= 0 and not _alike(drawing.view_edge(view, "Edge%d" % i), lines[i], drawn):
            return None
    return lines


def _added(view, name):
    for ask in (view.getCosmeticEdgeBySelection, view.getCenterLineBySelection):
        try:
            if ask(name) is not None:
                return True
        except Exception:
            pass
    return False


def _alike(edge, raw, drawn):
    to_view, size = seen(drawn)
    ends = [to_view(v.Point) for v in raw.Vertexes]
    near = all(abs(a - b) < 1e-7 for p, v in zip(ends, edge.Vertexes) for a, b in zip(p, v.Point))
    return near and len(ends) == len(edge.Vertexes) and abs(raw.Length * size - edge.Length) < 1e-6 * max(1.0, edge.Length)


def lines(view, drawn):
    """[raw line] by number, kept, or None."""
    return drawn.keep("lines", lambda: _in_order(view, drawn))


def seen(drawn):
    """(point of a raw line -> (x, y) in the view's own coordinates: unscaled, y up, not turned; the size of 1 mm there)."""
    import math

    scale, turn, _corners = drawn.rest
    size, c, s = 1.0 / scale, math.cos(math.radians(turn)), math.sin(math.radians(turn))
    if not turn:
        return (lambda p: (p.x * size, -p.y * size + 0.0)), size

    def to_view(p):
        x, y = p.x * size, -p.y * size
        return x * c + y * s, y * c - x * s

    return to_view, size


def edges(view):
    """[(name, edge)] of a view, as drawing.view_edge gives them one by one, kept; None when they have to be asked so."""
    drawn = of(view)
    if drawn is None:
        return None

    def work():
        import Part

        raw = lines(view, drawn)
        if not raw or drawn.rest[1]:
            return None
        size = 1.0 / drawn.rest[0]
        there = App.Matrix(size, 0, 0, 0, 0, -size, 0, 0, 0, 0, size, 0, 0, 0, 0, 1)
        found = Part.makeCompound(raw).transformed(there, True).SubShapes
        return [("Edge%d" % i, edge) for i, edge in enumerate(found)] if len(found) == len(raw) else None

    found = drawn.keep("edges", work)
    return None if found is None else list(found)
