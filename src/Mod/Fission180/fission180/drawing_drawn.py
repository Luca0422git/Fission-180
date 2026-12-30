# SPDX-License-Identifier: LGPL-2.1-or-later
"""What TechDraw has drawn of a view, read once for each drawing of it (no Qt).

    drawn = drawing_drawn.of(view)          # None when it cannot be read so
    drawn.keep("circles", work)             # work(), kept until the view is drawn again

A view of a big design has thousands of lines, most of them hidden ones, and FreeCAD gives a line by its name ("Edge17")
as a copy it turns and scales each time: whoever looked through them all waited seconds, at every look at the sheet.
TechDraw hands out its own lines all at once in a moment (getVisibleEdges(False)), and they are the same shapes (isSame)
until the view is drawn again: that says whether what was read is still right."""

import collections
import contextlib
import math
import time

import FreeCAD as App

from . import change_log, shape_read, warn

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
    from . import drawing, drawing_late

    drawing_late.read(view)
    try:
        visible, hidden = view.getVisibleEdges(False), view.getHiddenEdges(False)
        corners = [[tuple(p) for p in some] for some in (view.getVisibleVertexes(False), view.getHiddenVertexes(False))]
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


class Mark:
    """Which drawing of a view this is: two are the same until TechDraw has drawn the view again, whether its lines came out
    otherwise or not (adding a line to it or taking one off is no new drawing)."""

    def __init__(self, view):
        self.lines = []
        for edges in (view.getVisibleEdges(False), view.getHiddenEdges(False)):
            self.lines.append((len(edges), edges[0] if edges else None))

    def __eq__(self, other):
        return isinstance(other, Mark) and all(
            (a is None) == (b is None) and (a is None or a.isSame(b))
            for (_many, a), (_more, b) in zip(self.lines, other.lines)
        )

    __hash__ = None


def mark(view):
    try:
        return Mark(view)
    except Exception:
        return None  # (nothing is drawn yet)


_TAKEN = {}  # (document, view) -> which drawing of it (Mark) added lines were taken off last


def taken_off(view):
    """Lines added to the view are taken off: TechDraw lists them until it has drawn the view again."""
    _TAKEN[view.Document.Name, view.Name] = mark(view)


def lists_taken_off(view):
    """Does what the view shows still have lines that were taken off it?"""
    key = view.Document.Name, view.Name
    if key in _TAKEN and _TAKEN[key] != mark(view):
        del _TAKEN[key]
    return key in _TAKEN


class _Held:
    """A closed design's lines go (change_log)."""

    def forget(self, doc_name=None, names=None):
        for held in (_KNOWN, _DRAWN, _DROPPED, _ASKED, _LOST, _TAKEN):
            for key in [k for k in held if doc_name in (None, k[0]) and (names is None or k[1] in names)]:
                held.pop(key)


change_log._KEEPERS.append(_Held())


# ------------------------------------------------------------------ does a view have a change to draw yet?
# FreeCAD's "Touched" does not say it: a note of Fission 180's on a view, or a line added to it (which shows at once), touches
# it as well, and a view drawn alone (view.recompute()) stays touched. So it is watched: a view is as drawn when it was seen
# being drawn, or up to date, and nothing of it has changed since. One that nothing is known of has a change to draw.
_DRAWN = {}  # (document, view) that are drawn as they ask to be
_DROPPED = {}  # changed while TechDraw was drawing: it drops the recompute that comes then
_ASKED = {}  # (document, view) -> which drawing of it (Mark) it showed when TechDraw set out to draw it, until that is there
_IDLE = [None]  # since when TechDraw's threads rest
_LOST = {}  # asked for while TechDraw still drew what was asked before, which it does not do then -> tries since
_BEGAN = {}  # (document, view) -> up to date when the look at it began
_OURS = ("CosmeticEdges",)  # (lines added show at once; draw_again is told of those taken off)
_WATCH = []


def _busy():
    if not App.GuiUp:
        return False
    from . import drawing_ui

    return drawing_ui.hlr_busy()


class _Watch:
    def slotChangedObject(self, obj, prop):
        try:
            if prop in _OURS and obj.Document.Transacting:
                taken_off(obj)  # (perhaps, by an undo)
            if prop in _OURS or prop.startswith("Fission180") or not obj.TypeId.startswith("TechDraw::DrawView"):
                return
            key = obj.Document.Name, obj.Name
            _DRAWN.pop(key, None)
            if _busy():
                _DROPPED[key] = True
        except Exception:
            _DRAWN.clear()  # (then nobody relies on it)

    def slotRecomputedObject(self, obj):
        from . import drawing_late

        try:
            if obj.TypeId.startswith(("TechDraw::DrawView", "TechDraw::DrawProjGroupItem", "TechDraw::DrawComplexSection")):
                key = obj.Document.Name, obj.Name
                if drawing_late.held():  # (nothing was drawn: it waits)
                    _DRAWN.pop(key, None)
                    return
                if not _DROPPED.pop(key, False) and obj.isValid():
                    _DRAWN[key] = True
                if App.GuiUp and obj.isDerivedFrom("TechDraw::DrawViewPart"):
                    _IDLE[0] = None
                    if _under_way(obj):
                        _LOST.setdefault(key, 0)
                    else:
                        _LOST.pop(key, None)
                        _ASKED[key] = mark(obj)
        except Exception:
            _DRAWN.clear()

    def slotDeletedObject(self, obj):
        self.slotChangedObject(obj, "")

    def slotUndoDocument(self, doc):
        from . import drawing_added

        try:
            drawing_added.undone(doc)
        except Exception as exc:
            warn("old lines of %s: %s" % (doc.Label, exc))


TRIES = 3
LATEST_S = 1.0


def _under_way(view):
    """TechDraw draws the view, or has and did not hand it over yet: its lines are the ones before."""
    key = view.Document.Name, view.Name
    if key not in _ASKED:
        return False
    if _ASKED[key] == mark(view):
        return True
    del _ASKED[key]
    return False


def arriving(views):
    """Lines of the views are still to come. (A thread hands them over a moment after it has ended, through the event loop;
    a view that comes to nothing is waited for a second.)"""
    if _busy():
        _IDLE[0] = None
        return True
    if _IDLE[0] is None:
        _IDLE[0] = time.monotonic()
    return time.monotonic() - _IDLE[0] < LATEST_S and any(_under_way(view) for view in views)


def lost(view):
    """Whether TechDraw was asked to draw the view and did not: it leaves out what comes while it still draws the view (the
    detail of a section, asked for with its section and again once that is cut, stayed as it was)."""
    return (view.Document.Name, view.Name) in _LOST


def ask_again(views):
    """The lost ones among `views`, once TechDraw is idle. (One it cannot draw is asked for a few times only.)"""
    from . import drawing

    found = []
    for view in views:
        key = view.Document.Name, view.Name
        section = drawing._get(view, "BaseView", None) if view.TypeId == drawing.DETAIL else None
        if drawing.is_section(section) and (lost(section) or _under_way(section)):
            continue  # (TechDraw draws the detail when it has cut the section)
        if key in _LOST and _LOST[key] < TRIES:
            _LOST[key] += 1
            found.append(view)
    return found


def new_change(views):
    """The design changed: a view TechDraw could not draw as it was is worth its tries again."""
    for view in views:
        key = view.Document.Name, view.Name
        if key in _LOST:
            _LOST[key] = 0


def not_yet(view):
    """The view is to be drawn, but not now."""
    _LOST[(view.Document.Name, view.Name)] = 0


def _watch():
    if not _WATCH:
        watch = _Watch()
        try:
            App.addDocumentObserver(watch)
        except Exception as exc:
            warn("drawings: cannot watch the views: %s" % exc)
            return
        _WATCH.append(watch)


def _up_to_date(view):
    try:
        return "Touched" not in view.State
    except Exception:
        return False


@contextlib.contextmanager
def looked_at(views):
    """While views are looked at, and noted on: which of them were up to date when that began."""
    _watch()
    began = {}
    for view in views:
        try:
            key = view.Document.Name, view.Name
        except Exception:
            continue
        if key not in _BEGAN:
            began[key] = _up_to_date(view)
            if began[key] and key not in _DROPPED:
                _DRAWN[key] = True
    _BEGAN.update(began)
    try:
        yield
    finally:
        for key in began:
            _BEGAN.pop(key, None)


def waits(view):
    """Whether TechDraw has a change of the view to draw yet."""
    try:
        return (view.Document.Name, view.Name) not in _DRAWN
    except Exception:
        return True


def nothing_to_draw(view):
    """What was added to a view shows already: up to date when the look at it began, it stays so. (One that was touched
    before stays touched: what follows it may have to be drawn as well.)"""
    if _BEGAN.get((view.Document.Name, view.Name)):
        view.purgeTouched()


# ------------------------------------------------------------------ its lines by their names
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
    scale, turn, _corners = drawn.rest
    size, c, s = 1.0 / scale, math.cos(math.radians(turn)), math.sin(math.radians(turn))
    if not turn:
        return (lambda p: (p.x * size, -p.y * size + 0.0)), size

    def to_view(p):
        x, y = p.x * size, -p.y * size
        return x * c + y * s, y * c - x * s

    return to_view, size


def points(view, most=5000):
    """[(x, y)] of a view's corners by their numbers ("Vertex0" first), in its own coordinates."""
    drawn = of(view)
    found = drawn.keep("points", lambda: _points(view, drawn)) if drawn is not None else None
    if found is None:
        found = _one_by_one(view, most)
    return found[:most]


def _one_by_one(view, most):
    from . import drawing

    found = []
    while len(found) < most:
        try:
            vertex = drawing.view_vertex(view, "Vertex%d" % len(found))
        except Exception:
            break
        if vertex is None:
            break
        found.append((vertex.Point.x, vertex.Point.y))
    return found


def _points(view, drawn):
    """All at once. The hidden corners stand in one block somewhere among the visible ones: where the first and the last of
    them are says where all are. None: it is not so."""
    from . import drawing

    scale, turn, (visible, hidden) = drawn.rest
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))

    def there(p):
        x, y = p[0] / scale, -p[1] / scale + 0.0
        return (x * c + y * s, y * c - x * s) if turn else (x, y)

    def asked(i, wanted):
        try:
            p = drawing.view_vertex(view, "Vertex%d" % i).Point
        except Exception:
            return False
        return math.dist((p.x, p.y), there(wanted)) < 1e-6

    count = len(visible)
    if hidden:
        low = 0
        while low < count:  # (visible up to the first hidden one, then out of step)
            middle = (low + count) // 2
            if asked(middle, visible[middle]):
                low = middle + 1
            else:
                count = middle
    inside = visible[:count] + hidden + visible[count:]
    last = count + len(hidden) - 1
    for i in {0, count - 1, count, last, last + 1, len(inside) - 1, len(inside) // 3, len(inside) // 2}:
        if 0 <= i < len(inside) and not asked(i, inside[i]):
            return None
    return [there(p) for p in inside]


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
