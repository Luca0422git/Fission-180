# SPDX-License-Identifier: LGPL-2.1-or-later
"""A pattern whose copies lie over each other, checked: OpenCASCADE at times leaves one of them out and calls the part
right (FreeCAD's own pattern of six counterbored holes that cut into one another: a third of one stayed full of material,
random parts, 2026-12-31). Looked at right after a pattern is computed, before the steps that stand on it are; the copies
that were left out are then made one more time, checked (boolean_guard.run). Copies that keep clear of each other, nearly
every pattern, are not looked at; but every pattern is made again when it left nothing of the part (FreeCAD's own
tolerance for fifteen copies was one that OpenCASCADE cannot do), a broken face (cut_guard.broken) or one where none can be
(cut_guard.misplaced: a piece of a drill's tip hung in the tunnel that the hole runs into). No Qt."""

import FreeCAD as App

from . import boolean_guard, cut_guard, inside_solid, log, shape_box, warn

KINDS = ("PartDesign::LinearPattern", "PartDesign::PolarPattern", "PartDesign::Mirrored")
MOST = 400  # copies: more than that are not looked at
POINTS = 8  # of each thing that is repeated, for each of its copies
BUDGET = 40000  # faces that points are held against (boolean_guard.BUDGET), a tenth of a second or so
SAME = 1e-4  # of the material that the copies add or take
_busy = set()


def settle(obj):
    """True when a copy was missing in FreeCAD's own pattern `obj`, and is made now."""
    if obj.TypeId not in KINDS or (obj.Document.Name, obj.Name) in _busy or "Invalid" in obj.State:
        return False
    if getattr(obj, "TransformMode", "Features") != "Features" or obj.Shape.isNull():
        return False
    from . import pattern

    base, originals = obj.BaseFeature, pattern.live_originals(obj)
    if pattern._suppressed(obj) or not originals:  # (switched off: it has no copies, and is to have none)
        return False
    if base is None or base.Shape.isNull() or not all(map(pattern.is_add_sub, originals)):
        return False
    kind, options = pattern.read(obj)
    work = [(tool, how) for one in originals for tool, how in pattern.feature_tools(one)]
    moves = pattern.placements(kind, options, work)
    if not _wrong(obj, base, originals, work, moves):
        return False
    right = made(base.Shape, work, moves, obj.Label, obj.Refine)
    key, before = (obj.Document.Name, obj.Name), obj.Shape
    _busy.add(key)
    try:
        obj.Shape = pattern._baked(right)
        if abs(obj.Shape.Volume - right.Volume) > 1e-6 * right.Volume or not _same_place(obj.Shape, right):
            obj.Shape = before
            return False
        obj.purgeTouched()
        return True
    finally:
        _busy.discard(key)


def _wrong(obj, base, originals, work, moves):
    if not obj.Shape.Solids:
        return bool(base.Shape.Solids)
    if cut_guard.broken(obj.Shape, base.Shape) or _misplaced(obj.Shape, base.Shape, work, moves):
        return True
    if not _over_each_other([shape_box.roomy(tool) for tool, _how in work], moves):
        return False
    return not _adds_up(obj, base, originals, len(moves)) and left_out(base.Shape, obj.Shape, work, moves)


def _misplaced(result, base, work, moves):
    """(Only where the copies all add or all take: what one adds, another may cut.)"""
    from . import pattern

    hows = {how for _tool, how in work}
    if len(hows) != 1 or len(moves) * len(work) > cut_guard.MOST_TOOLS:
        return False
    copies = [solid for tool, _how in work for move in moves for solid in pattern._moved(tool, move).Solids]
    return cut_guard.misplaced(result, base, copies, hows != {"add"})


def whole(base, result, tools, moves, title, refine):
    """`result` (pattern.combine: what is added first, then what is cut), or the part made once more when a copy is
    missing in it. Never raises."""
    try:
        if not _over_each_other([shape_box.roomy(tool) for tool, _how in tools], moves):
            return result
        work = sorted(tools, key=lambda one: one[1] != "add")
        if not left_out(base, result, work, moves):
            return result
        right = made(base, work, moves, title, refine)
        log("%s: a part of a copy was left out; made once more" % title)
        return right
    except Exception as exc:
        warn("the copies of %s were not looked at: %s" % (title, exc))
        return result


def _same_place(one, other):
    """(Not by their boxes: that of a part drawn already is a little smaller.)"""
    return (one.CenterOfGravity - other.CenterOfGravity).Length < 1e-4 * (1.0 + other.BoundBox.DiagonalLength)


def _place(move, point):
    if isinstance(move, tuple):  # (a mirror)
        _tag, on, normal = move
        way = App.Vector(normal).normalize()
        return point - way * (2.0 * (point - on).dot(way))
    return move.multVec(point)


def _over_each_other(boxes, moves):
    """Do the boxes of any two copies, the original with them, meet?"""
    if not 0 < len(moves) <= MOST:
        return False
    all_of_them = []
    for box in boxes:
        corners = [box.getPoint(i) for i in range(8)]
        for number, move in enumerate([None] + list(moves)):
            now = corners if move is None else [_place(move, corner) for corner in corners]
            low = [min(p[k] for p in now) + 1e-6 for k in range(3)]
            all_of_them.append((low, [max(p[k] for p in now) - 1e-6 for k in range(3)], number))
    all_of_them.sort(key=lambda one: one[0][0])
    for i, (low, high, number) in enumerate(all_of_them):
        for low2, high2, number2 in all_of_them[i + 1 :]:
            if low2[0] >= high[0]:
                break
            if number != number2 and all(low2[k] < high[k] and low[k] < high2[k] for k in (1, 2)):
                return True
    return False


def _adds_up(obj, base, originals, copies):
    """Did each copy add or take what the thing it repeats did? Then none is missing."""
    once = 0.0
    for one in originals:
        before = getattr(one, "BaseFeature", None)
        once += one.Shape.Volume - (0.0 if before is None or before.Shape.isNull() else before.Shape.Volume)
    return abs(obj.Shape.Volume - base.Shape.Volume - copies * once) <= SAME * abs(once)


def left_out(base, result, work, moves):
    """Is a copy, or a part of one, missing in `result`? `work`: [(solid, "add" | "cut")], done one after the other."""
    budget = boolean_guard._Budget(BUDGET)
    points = [boolean_guard.probes(tool, POINTS) for tool, _how in work]
    inside = [[inside_solid.Inside(solid) for solid in tool.Solids] for tool, _how in work]

    def undone_later(number, point):
        """Does a later thing of the other kind lie there?"""
        for (_tool, how), solids in list(zip(work, inside))[number + 1 :]:
            if how != work[number][1]:
                for move in [None] + list(moves):
                    there = point if move is None else _back(move, point)
                    if any(solid.holds(there, boolean_guard.NEAR, True) for solid in solids):
                        return True
        return False

    for k in range(max(map(len, points), default=0)):
        for number, (_tool, how) in enumerate(work):
            if k >= len(points[number]):
                continue
            for move in moves:
                point = _place(move, points[number][k])
                if how == "add":
                    wrong = boolean_guard._holds(result, point, budget) is False
                else:
                    wrong = boolean_guard._deep_in(base, point, budget) and boolean_guard._holds(result, point, budget)
                if wrong and not undone_later(number, point):
                    return True
            if budget.left <= 0:
                return False
    return False


def _back(move, point):
    return _place(move, point) if isinstance(move, tuple) else move.inverse().multVec(point)


def made(base, work, moves, title, refine):
    """The part with every copy. Raises boolean_guard.BooleanRefused when no way gives it."""
    from . import merge_faces, pattern

    result = base.copy()
    for tool, how in work:
        copies, before = [pattern._moved(tool, move) for move in moves], result
        solids, refusal = [solid for copy in copies for solid in copy.Solids], None
        try:
            result = boolean_guard.run(before, copies, "join" if how == "add" else "cut", what=title, pieces=False,
                                       budget=boolean_guard.BUDGET // 2)
        except boolean_guard.BooleanRefused as exc:
            result, refusal = None, exc
        if refusal or cut_guard.broken(result, before) or cut_guard.misplaced(result, before, solids, how != "add"):
            result = cut_guard.repaired(before, solids, how != "add", title)[1] or result
        if result is None:
            raise refusal
    if refine:
        result = merge_faces.refined(result)
    solids = result.Solids
    return solids[0] if len(solids) == 1 else result
