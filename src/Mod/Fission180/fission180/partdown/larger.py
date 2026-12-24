# SPDX-License-Identifier: LGPL-2.1-or-later
"""A part with every face moved outward by a gap, written as lines of its own (no Qt, no FreeCAD).

`cut(import: "lid.part", gap: 0.2)` needs the lid 0.2 mm larger all round, its corners sharp. Offset Face does that for
flat and round walls. FreeCAD cannot move many curved walls at once (minutes, then nothing). But a solid made of
outlines pushed along and cut by each other becomes larger when each outline and each length does: what adds or keeps
material grows by the gap, what takes it away shrinks. So the larger part is the same timeline with other numbers.

plan(part, gap) gives that part, or None when it has a line for which this is not so simple (a fillet, a hole)."""

import copy
import re

from . import sketches, values

SKIP = ("frame", "datum", "tolerance")


def plan(part, gap):
    """`gap`: a number, or one with a formula in the part's own names (renamed() makes one). Below 0: smaller."""
    if part.get("stop_at") is not None:
        return None
    sketches_, out = {s["id"]: s for s in part["steps"] if s["op"] == "sketch"}, []
    drawn = {}
    for step in part["steps"]:
        if step["op"] in SKIP or step["op"] == "sketch" or step.get("off"):
            continue
        made = _step(step, sketches_, gap)
        if made is None:
            return None
        new, by = made
        if by is not None:
            name = step["sketch"]
            if drawn.setdefault(name, by) != by:
                return None  # (one outline that adds here and takes away there)
            if not any(s["id"] == name for s in out):
                out.append(_outline(sketches_[name], by))
        out.append(new)
    for step in out:
        step.pop("note", None)
        step["key"] = "%s#larger.%s" % (part["id"], step["id"])
    return dict(copy.deepcopy(part), steps=out, params=[], uses=[], findings=[]) if out else None


def _step(step, drawn, gap):
    """(the step for the larger part, by how much its outline grows or None), or None: not this way."""
    new, op = copy.deepcopy(step), step["op"]
    if op == "import" or (op == "cut" and step.get("import")):
        told = new.get("import")
        if not isinstance(told, dict):
            return None
        grows = op == "import" or bool(step.get("outside"))
        had = told.pop("gap", None) or new.pop("gap", None) or 0.0
        by = sketches.add(had, gap if grows else sketches.minus(gap))
        if op == "import":
            new["gap"] = by
        else:
            told["gap"] = by
        return new, None
    if op not in ("extrude", "cut") or not step.get("sketch") or step.get("axis"):
        return None
    if any(step.get(word) for word in ("to", "wrap", "upright", "draft", "above", "below")):
        return None
    grows = op == "extrude" or bool(step.get("outside"))
    size = "height" if op == "extrude" else "depth"
    on_face = drawn[step["sketch"]]["plane"]["on"] == "face"
    if step.get(size) is not None and not on_face:  # (a sketch on a face goes along with it)
        if grows or step.get("both"):
            new[size] = sketches.add(step[size], sketches.times(gap, 2.0 if grows else -2.0))
        if not step.get("both"):  # (a pocket: its mouth has to reach the face that moved, its floor comes nearer)
            new["from"] = sketches.add(step.get("from") or 0.0, sketches.minus(gap))
    return new, gap if grows else sketches.minus(gap)


def _outline(step, by):
    """The sketch with its area `by` larger. What two shapes have in common grows with both of them, and what one leaves
    of another with the one while the other shrinks; anything else is an offset of the whole, its corners sharp."""
    new = copy.deepcopy(step)
    shapes, names = {s["id"]: s for s in new["shapes"]}, new.get("names") or {}
    taken = set(shapes) | set(names)

    def add(shape):
        name, n = "larger", 1
        while name in taken:
            n += 1
            name = "larger_%d" % n
        taken.add(name)
        new["shapes"].append(dict(shape, id=name))
        return name

    def grown(tree, by):
        if isinstance(tree, dict):
            ((sign, parts),) = tree.items()
            if sign == "&":
                return {sign: [grown(p, by) for p in parts]}
            if sign == "-":
                return {sign: [grown(p, by if not i else sketches.minus(by)) for i, p in enumerate(parts)]}
        elif tree in names:
            return grown(names[tree], by)
        elif shapes[tree]["kind"] == "offset":
            had = shapes[tree]["by"]
            if sketches.val(had) * (sketches.val(had) + sketches.val(by)) > 0:
                return add(dict(shapes[tree], by=sketches.add(had, by)))  # (the same outline a little further out)
        return add({"kind": "offset", "of": tree, "by": by, "sharp": True})

    new["area"], new["keeps"] = grown(new["area"], by), []
    return new


def renamed(num, before="gap_of_"):
    """({new name: old name}, the number with other names in its formula), so that it can stand in a part that has
    names of its own."""
    if not values.formula(num):
        return {}, num
    names = sorted(values.names_in(num), key=len, reverse=True)
    new = {n: before + re.sub(r"\W", "_", n) for n in names}
    text = re.sub(
        r"(?<![\w.])(%s)(?![\w.])" % "|".join(re.escape(n) for n in names), lambda m: new[m.group(1)], values.formula(num)
    )
    return {v: k for k, v in new.items()}, dict(num, formula=text)
