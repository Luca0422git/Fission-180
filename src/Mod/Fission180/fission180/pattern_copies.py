# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which copy of a pattern a picked face, edge or corner belongs to, and where that copy is now.

A step built on a pattern's third copy (a fillet, a sketch, an axis) belongs to that copy. When
the count went from 4 to 2, FreeCAD handed the picked name on to another copy (it numbers the
copies' faces anew), or the finding again (refind.py) took what stood nearest or in the same
place: the step jumped to another copy without a word, and to a third one when the count went
back to 4 (hunt 2026-12-21). Fusion keeps the step with its copy, and says that its reference is
gone when that copy is.

So the memory of a pick (curves.remember, picks.py) says which copy it was on:
rec["p"] = [[pattern's name, the copy, how it stood there], ...], the last pattern first. The copy
is counted along each direction from the original ([2, 0]: the third along direction 1; the
other way on a symmetric pattern: [-1, 0]), so it stays that copy when the count changes.
follow() then answers for a pick after a recompute: its element is on its copy still, is
called something else now, or went with its copy. The last of those entries also says where in the
thing that is repeated the pick was (a fourth item: _part_of): pins that stand on a plate made
thicker went up with it, and the lower rim of a pin is then nearer to where the upper one was.

No GUI code. Logs are prefixed "[Fission 180]" by the callers.
"""

import FreeCAD as App

from . import log, shape_id

NEAR = 1e-4  # mm: a point this near to what the pattern repeats is on it
KEPT = 8  # patterns whose copies are kept worked out
HEAVY = 200  # faces: what is repeated is looked at by its box alone from here on

GONE = "gone"
_COPIES = []  # [(pattern's document and name, its shape, _Copies)] the newest last


class _Copies:
    """What one pattern repeats (tools: solids where the original is) and where its copies
    stand (moves: {copy: placement}, the original at the identity)."""

    def __init__(self, tools, moves):
        self.tools = tools
        self.boxes = []
        for tool in tools:
            box = tool.BoundBox
            box.enlarge(NEAR)
            self.boxes.append(box)
        self.moves = moves
        self._exact = sum(tool.countElement("Face") for tool in tools) <= HEAVY
        self._back = [(copy, move.inverse()) for copy, move in moves.items()]

    def holding(self, points):
        """The one copy all `points` lie on, or None (none, or no telling which)."""
        found = []
        for copy, back in self._back:
            first = back.multVec(points[0])
            if not any(box.isInside(first) for box in self.boxes):
                continue
            if all(self._holds(back.multVec(p)) for p in points):
                found.append(copy)
                if len(found) > 1:
                    return None
        return found[0] if found else None

    def _holds(self, point):
        return any(
            box.isInside(point) and (not self._exact or tool.isInside(point, NEAR, True))
            for tool, box in zip(self.tools, self.boxes)
        )


def _steps(quantity, kind):
    """The copies along one direction, in pattern_core.linear_offsets' order."""
    quantity = max(1, int(quantity))
    back = [-k for k in range(quantity - 1, 0, -1)] if kind == "symmetric" else []
    return list(range(quantity)) + back


def _worked_out(step):
    from . import pattern

    if pattern.orphaned(step):  # (nothing left to repeat: it adds nothing)
        return _Copies([], {(0, 0): App.Placement()})
    kind, options = pattern.read(step)
    if options["pattern_type"] == "bodies":
        base = step.BaseFeature.Shape
        parts = [(base, "add")]
    elif options["pattern_type"] == "faces":
        parts = pattern.engine_tools(step, options, step.BaseFeature)
    else:
        parts = []
        for feature in step.Originals:
            if pattern.alive(feature) and not pattern._suppressed(feature):
                parts += pattern.feature_tools(feature)
    tools = [solid for part, _how in parts for solid in part.Solids]
    if kind == "circular":
        first, second = _steps(options["quantity"], options["circular_type"]), [0]
    else:
        first, second = _steps(options["quantity"], options["direction_type"]), [0]
        if kind == "rectangular" and options["direction2"] is not None:
            second = _steps(options["quantity2"], options["direction_type2"])
    names = [(a, b) for a in first for b in second]
    center = pattern.objects_center(options)[0] if kind == "path" else None
    moves = [App.Placement()] + pattern.all_placements(kind, options, parts, center)
    left_out = {i + 1 for i in pattern.left_out(kind, options)}
    if len(names) != len(moves):
        return _Copies(tools, {})
    return _Copies(tools, {n: m for i, (n, m) in enumerate(zip(names, moves)) if i not in left_out})


def _of(step):
    """The _Copies of a pattern step, worked out once while its shape is the same."""
    key = (step.Document.Name, step.Name)
    shape = shape_id.of(step.Shape)
    for i, (kept, was, copies) in enumerate(_COPIES):
        if kept == key:
            if was == shape:
                return copies
            del _COPIES[i]
            break
    try:
        copies = _worked_out(step)
    except Exception:
        copies = _Copies([], {})  # (its own error is the timeline's to tell)
    _COPIES.append((key, shape, copies))
    del _COPIES[:-KEPT]
    return copies


def forget(doc_name):
    """A design closed."""
    _COPIES[:] = [kept for kept in _COPIES if kept[0][0] != doc_name]
    _BEHIND[0] = None
    _LOOKED.discard(doc_name)
    for key in [k for k in _PICKED_AGAIN if k[0] == doc_name]:
        del _PICKED_AGAIN[key]


# -- which memory is of which pick ------------------------------------------------------------------
# FreeCAD points a pick at another element while the shape it is on changes (the copy went: at
# the same face of another copy), with nothing marked lost. The memory of the picks is then
# still the one of the picks as they were, in the same order. A pick changed at any other time
# was picked again (a dialog's OK, the timeline): what is remembered is no longer about it.
_CHANGING = []  # (document, object) whose shape is being replaced now
_PICKED_AGAIN = {}  # since the step was last remembered: {(document, step, property): by the person? (or by us)}
_OWN = [0]  # > 0 while Fission 180 points a pick at its element itself


class own_change:
    """Context manager: the pick set here is the same pick, under its element's name."""

    def __enter__(self):
        _OWN[0] += 1
        return self

    def __exit__(self, *exc):
        _OWN[0] -= 1
        return False


def shape_changes(obj):
    name = obj.Document.Name
    if name not in _LOOKED:
        _LOOKED.add(name)
        _as_saved(obj.Document)
    _CHANGING.append((name, obj.Name))


def shape_changed(obj):
    key = (obj.Document.Name, obj.Name)
    if key in _CHANGING:
        del _CHANGING[_CHANGING.index(key) :]


def settled(doc_name):
    """A recompute is over (a shape whose change broke off is not being replaced any more)."""
    _CHANGING[:] = [key for key in _CHANGING if key[0] != doc_name]


def pick_changed(obj, prop, by_person=True):
    """The picks of `prop` were changed (picks.Keeper)."""
    if not _CHANGING and not _OWN[0] and not obj.Document.Transacting:
        _PICKED_AGAIN[(obj.Document.Name, obj.Name, prop)] = by_person


def picked_again(doc_name):
    """The names of the steps of a design that the person picked again and that were not computed well since."""
    return {key[1] for key, by_person in _PICKED_AGAIN.items() if by_person and key[0] == doc_name}


# A file has the picks and their memory in it, and they belong together: a design that was opened follows its
# copies like one that was drawn just now. (Each pick that was read counted as picked again: after an opening,
# steps on a pattern's copies went to other copies without a word when its count or its spacing changed.) Only
# a step that failed since it was picked again was saved with the memory of the picks before: told by the names.
_LOOKED = set()  # names of the designs whose picks were compared with what is remembered of them


def being_read(doc_name):
    """Objects are read into this design (a file is opened, copies are pasted)."""
    _LOOKED.discard(doc_name)


def taken_back(doc_name):
    """Undo, Redo or Cancel: the picks and what is remembered of them went back together. (Each pick a dialog's
    preview had changed counted as picked again after Cancel, and after Undo: it did not follow its copy the next
    time.)"""
    _LOOKED.discard(doc_name)
    for key in [k for k in _PICKED_AGAIN if k[0] == doc_name]:
        del _PICKED_AGAIN[key]


def _as_saved(doc):
    """Before the first shape changes in a design: which picks are not the ones that are remembered."""
    import json

    from . import curves, picks

    for step in doc.Objects:
        for memory in (picks.PICKS, curves.MEMORY):
            text = getattr(step, memory, None)
            if not text or '"p":' not in text:
                continue
            try:
                for prop, rows in json.loads(text).items():
                    named = [
                        [linked.Name, curves._element(sub)]
                        for linked, subs in curves._items(getattr(step, prop, None))
                        for sub in subs
                        if linked is not None and not curves.is_sketch(linked) and curves._element(sub)
                    ]
                    if named != [row[:2] for row in rows]:
                        _PICKED_AGAIN[(doc.Name, step.Name, prop)] = True
            except Exception as exc:
                log("%s: what it remembers of its picks cannot be read: %s" % (step.Label, exc))


def told(step):
    """The picks of `step` were remembered as they are now."""
    here = (step.Document.Name, step.Name)
    for key in [k for k in _PICKED_AGAIN if k[:2] == here]:
        del _PICKED_AGAIN[key]


def remembered(step, prop, entries, rows):
    """{(entry, place in it): its row of the memory} for the picks of `prop` that were on a
    pattern's copy (`entries`, `rows`: curves.refind's)."""
    from . import curves

    if not any("p" in row[2] for row in rows):
        return {}
    if (step.Document.Name, step.Name, prop) in _PICKED_AGAIN:
        return {}
    picks = [
        (e, k, linked)
        for e, (linked, subs) in enumerate(entries)
        for k, sub in enumerate(subs)
        if linked is not None and not curves.is_sketch(linked) and curves._element(sub)
    ]
    if len(picks) != len(rows) or any(p[2].Name != row[0] for p, row in zip(picks, rows)):
        return {}
    return {(e, k): row for (e, k, _linked), row in zip(picks, rows) if "p" in row[2]}


# -- the copies ----------------------------------------------------------------------------------
def repeats(step):
    """True for a pattern step (no mirror: its copy never goes)."""
    from . import pattern

    kind = pattern.kind_of(step)
    return kind is not None and kind != "mirror" and hasattr(step, "BaseFeature")


def _patterns(linked):
    """The pattern steps the shape of `linked` (a body, a step) went through, the last first."""
    from . import pattern

    step = linked
    if linked.TypeId == "PartDesign::Body":
        step = linked.Tip
    found = []
    seen = set()
    while step is not None and step.Name not in seen:
        seen.add(step.Name)
        if repeats(step) and not pattern._suppressed(step):
            found.append(step)
        step = getattr(step, "BaseFeature", None)
    return found


def _points(element):
    """Points all over an element: its corners and its middle."""
    points = [v.Point for v in element.Vertexes]
    kind = element.ShapeType
    if kind == "Edge":
        points.append(element.valueAt(0.5 * (element.FirstParameter + element.LastParameter)))
    elif kind == "Face":
        u0, u1, v0, v1 = element.ParameterRange
        points.append(element.valueAt(0.5 * (u0 + u1), 0.5 * (v0 + v1)))
    return points


def _home(linked):
    """Where the coordinates of the shape of `linked` have their origin in its body: a body's
    own shape stands where the body does, a step's is in the body's coordinates."""
    return linked.Placement if linked.TypeId == "PartDesign::Body" else App.Placement()


def _where(linked, patterns, element, original=None):
    """[(pattern, copy, placement)] of the element, for the patterns it was repeated by. `original`:
    a list that gets its points as they are on what is repeated."""
    if not patterns:
        return []
    home = _home(linked).inverse()
    points = [home.multVec(p) for p in _points(element)]
    found = []
    for step in patterns:
        copies = _of(step)
        copy = copies.holding(points) if points else None
        if copy is None:
            continue
        move = copies.moves[copy]
        found.append((step, copy, move))
        back = move.inverse()
        points = [back.multVec(p) for p in points]  # (on the original: an earlier pattern's)
    if original is not None:
        original += points
    return found


def _box_of(tool):
    box = tool.BoundBox
    return [box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax]


def _part_of(step, points):
    """[which of the solids that `step` repeats the points are on, of how many, its box], or None."""
    copies = _of(step)
    on = [
        i
        for i, (tool, box) in enumerate(zip(copies.tools, copies.boxes))
        if all(box.isInside(p) for p in points)
        and (not copies._exact or all(tool.isInside(p, NEAR, True) for p in points))
    ]
    return [on[0], len(copies.tools), _box_of(copies.tools[on[0]])] if len(on) == 1 else None


def _went_along(step, kept, at):
    """(where a point `at` on what `step` repeats is now, did that keep its size) from where it was
    in the box of its solid (`kept`: _part_of() then), or None."""
    tools = _of(step).tools
    if len(tools) != kept[1]:
        return None
    was, now = kept[2], _box_of(tools[kept[0]])
    out, same = [], True
    for k, x in enumerate(at):
        size, size_now = was[k + 3] - was[k], now[k + 3] - now[k]
        same = same and abs(size - size_now) <= NEAR
        share = (x - was[k]) / size if size > NEAR else 0.5
        out.append(now[k] + share * size_now)
    return App.Vector(*out), same


_BEHIND = [None]  # ((the body's shape, its last step's), the answer) of behind()


def behind(linked):
    """True while a body still shows the shape from before its steps were computed: a
    construction on the body is computed once before the body is, and again after it."""
    tip = linked.Tip if linked.TypeId == "PartDesign::Body" else None
    if tip is None:
        return False
    key = (shape_id.of(linked.Shape), shape_id.of(tip.Shape))
    if _BEHIND[0] is None or _BEHIND[0][0] != key:
        ours, last = _spread(linked.Shape, linked.Placement), _spread(tip.Shape, App.Placement())
        same = ours[0] == last[0] and all(
            abs(x - y) <= 1e-6 * max(1.0, abs(x)) for x, y in zip(ours[1], last[1])
        )
        _BEHIND[0] = (key, not same)
    return _BEHIND[0][1]


def _spread(shape, place):
    """(how many faces, edges and corners, sums over the corners' places): the same for the
    same part, whichever step's copy of it this is."""
    back = place.inverse()
    points = [back.multVec(v.Point) for v in shape.Vertexes]
    counts = [shape.countElement(kind) for kind in ("Face", "Edge", "Vertex")]
    sums = [sum(p.x for p in points), sum(p.y for p in points), sum(p.z for p in points)]
    return counts, sums + [sum(p.x * p.x + 2.0 * p.y * p.y + 3.0 * p.z * p.z for p in points)]


def mark(linked, name, rec):
    """Add to the memory `rec` of element `name` of `linked` which copies it is on."""
    try:
        patterns = _patterns(linked)
        if not patterns:
            return
        points = []
        rows = _where(linked, patterns, linked.Shape.getElement(name), points)
        if rows:
            stood = _home(linked).toMatrix()
            rec["p"] = []
            for step, copy, move in rows:
                stood = stood * move.toMatrix()
                rec["p"].append([step.Name, list(copy), list(stood.A)])
            part = _part_of(rows[-1][0], points)
            if part is not None:
                rec["p"][-1].append(part)
    except Exception:
        pass


def follow(linked, name, rec):
    """What became of the pick `rec` remembers, called `name` now ("Face9", "?Face9"): GONE (its
    copy is no longer made), the name of its element, or None: nothing known (it was on no
    copy, its pattern is gone, or there is no telling)."""
    kept = rec.get("p") if rec else None
    if not kept or behind(linked):
        return None
    try:
        patterns = {step.Name: step for step in _patterns(linked)}
        now = _home(linked).toMatrix()
        wanted = []
        for step_name, copy, *_stood in kept:
            step = patterns.get(step_name)
            if step is None:
                return GONE if any(copy) and _switched_off(linked, step_name) else None
            moves = _of(step).moves
            if not moves:
                return None  # (it could not be worked out)
            move = moves.get(tuple(copy))
            if move is None:
                return GONE
            wanted.append((step_name, tuple(copy)))
            now = now * move.toMatrix()
        back = App.Matrix(*kept[-1][2]).inverse()
        at = same = None
        if len(kept[-1]) > 3:  # (where it was on what is repeated, and is now)
            went = _went_along(
                patterns[kept[-1][0]], kept[-1][3], back.multVec(App.Vector(*rec["c"]))
            )
            at, same = (now.multVec(went[0]), went[1]) if went else (None, None)
        steps = list(patterns.values())
        return _on_copy(linked, name, rec, wanted, now * back, steps, at, same)
    except Exception:
        return None


def on_its_copy(linked, name, rec):
    """False when element `name` is on another copy than the pick that `rec` remembers, or there is no telling."""
    kept = rec.get("p")
    if not kept:
        return True
    try:
        rows = _where(linked, _patterns(linked), linked.Shape.getElement(name))
        return [(step.Name, tuple(copy)) for step, copy, _move in rows] == [(one[0], tuple(one[1])) for one in kept]
    except Exception:
        return False


def find_again(linked, pool, rec, taken):
    """refind.find_again(), and where that cannot tell which of several alike it is: the one made by the same
    sketch curves that is on the copy `rec` was on. (Of six pins' rims the last one was given up when the five
    others were found: FreeCAD names the copies alike, and "one of several is left" is no answer.)
    """
    from . import curves, refind

    found = refind.find_again(pool, rec, taken)
    if not rec or not rec.get("p"):
        return found
    if found.name is not None:  # (one of several alike: it can be on another copy)
        name = follow(linked, found.name, rec)
        if name == GONE:
            return refind.Found(None, curves.COPY_GONE)
        return found if name is None or name in taken else refind.Found(name, found.why, found.alike)
    if not refind.origins_of(rec):
        return found
    name = follow(linked, "?%s0" % rec["k"], rec)
    if name in (None, GONE) or name in taken:
        return found
    if name not in ["%s%d" % (rec["k"], i) for i in pool.made_by(rec["k"], rec)]:
        return found
    return refind.Found(name, refind.MADE, 1)


def _switched_off(linked, step_name):
    from . import pattern

    step = linked.Document.getObject(step_name)
    return step is not None and pattern._suppressed(step)


def _on_copy(linked, name, rec, wanted, move, patterns, at=None, same=None):
    """The name of the element on the copies `wanted`, moved from where `rec` had it. `at`: where it
    is when it went with what is repeated, which kept its size (`same`) or not."""
    from . import refind

    pool = refind.pool_of(linked.Shape)
    moved = _moved(rec, move)
    if at is not None and same:
        moved["c"] = list(at)
    kind = rec["k"]
    scale = refind._scale(pool.box())
    here = int(name[len(kind) :]) if not name.startswith("?") else 0
    if here and refind._same_place(moved, pool.place_rec(kind, here), scale):
        if refind._shape_alike(moved, pool.shape_rec(kind, here)):
            return name  # (its own element, where its copy stands: nearly always)
    alike = pool.alike(kind, moved)

    def right(index):
        rows = _where(linked, patterns, pool.element(kind, index))
        return [(step.Name, copy) for step, copy, _move in rows] == wanted

    def order_from(point):
        def off(index):
            return (App.Vector(*pool.place_rec(kind, index)["c"]) - point).Length

        return sorted((off(i), i) for i in alike)

    order = order_from(App.Vector(*moved["c"]))
    exact = [i for gap, i in order if gap <= 1e-6 * scale]
    if at is not None and not same:  # (what is repeated has another size: here, or still there)
        grown = order_from(at)
        there = [i for gap, i in grown if gap <= 1e-6 * scale]
        order, exact = (grown, there) if not exact else (order, sorted(set(exact + there)))
    if here in exact or (not exact and here in alike and right(here)):
        return name  # (what is repeated was made bigger, moved...)
    if exact:
        return "%s%d" % (kind, exact[0]) if len(exact) == 1 else None
    near = [(gap, i) for gap, i in order if right(i)]
    best = refind.clear_best(near)
    return "%s%d" % (kind, best) if best is not None else None


def _moved(rec, move):
    """`rec` as it is where `move` takes it."""
    turn = App.Matrix(move)
    turn.A14 = turn.A24 = turn.A34 = 0.0

    def way(d):
        return list(turn.multVec(App.Vector(*d))) if d else d

    new = dict(rec, c=list(move.multVec(App.Vector(*rec["c"]))))
    if "d" in rec:
        new["d"] = way(rec["d"])
    if rec.get("n"):
        new["n"] = [[t, way(d)] for t, d in rec["n"]]
    return new


def renamed(old, new):
    """The pattern `old` was rebuilt as the step `new` (another kind of feature): the picks
    remembered on its copies are on the copies of `new`."""
    from . import curves, picks

    was, now = '["%s", [' % old.Name, '["%s", [' % new.Name
    for user in old.Document.Objects:
        for prop in (curves.MEMORY, picks.PICKS):
            try:
                text = getattr(user, prop, "")
                if text and was in text:
                    setattr(user, prop, text.replace(was, now))
            except Exception:
                continue
