# SPDX-License-Identifier: LGPL-2.1-or-later
"""The points of a spread() in a Partdown file: a grid inside a shape, with room to its edges.

Which points there are is decided once, when the file is read; they do not follow the params."""

import math

from . import shapes
from .evaluate import Points
from .grammar import Node, Statement
from .sketching import Sketch
from .text import Trouble
from .values import MAX_COUNT, length, plain, times
from ..i18n import tr, trn

ROOM = 1e-4  # mm: a point that lies this much too close to an edge still counts as far enough
MAX_TRIED = 100_000
STAGGERED = tr("Which rows of a spread() with stagger: are shifted is not written down: here every other one, not the middle one.")
NOT_WRITTEN = tr("jitter: of a spread() is not converted: the language does not say exactly where its points go.")


def points(reader, node):
    """The Points of the call spread(shape, step: ..., margin: ..., center: ...)."""
    options = reader.options(node, ["shape"], ["step", "margin", "center", "stagger", "jitter"])
    stagger = "stagger" in options and reader.read("yes", options["stagger"])
    if "jitter" in options and reader.number(options["jitter"]).value:
        raise Trouble(NOT_WRITTEN, node.line)
    step = reader.need(options, "step", node)
    steps = reader.pair(step) if step.kind == "list" else [step, step]
    steps = [reader.is_length(reader.number(n), n) for n in steps]
    if min(s.value for s in steps) <= 0:
        raise Trouble(tr("The step of a spread() has to be larger than 0."), node.line)
    if stagger:
        if step.kind != "list":  # (all neighbours equally far apart: the rows lie closer)
            steps[1] = times(steps[1], math.sqrt(3.0) / 2.0)
        reader.remark(node.line, STAGGERED)
    margin = reader.is_length(reader.number(options["margin"]), node) if "margin" in options else plain(0)
    center = reader.spot(options["center"], (2,)) if "center" in options else None
    drawn, follows = _drawn(reader, reader.need(options, "shape", node))
    try:
        whole = shapes.Area(drawn)
        found = _inside(reader, whole, [s.value for s in steps], margin.value, center, node, stagger)
    except Trouble as trouble:
        raise trouble.at(node.line)
    if not found:
        raise Trouble(tr("No point of this spread() lies in its shape, that far from its edges."), node.line)
    if follows or not all(q.fixed for q in steps + [margin] + list(center or [])):
        reader.remark(
            node.line,
            trn(
                "The {n} points of this spread() are worked out once: they stay when a param changes.",
                "The {n} points of this spread() are worked out once: they stay when a param changes.",
                len(found),
            ),
        )
    return Points(Points([length(x), length(y)]) for x, y in found)


def _drawn(reader, node):
    """(the shape as a sketch of its own, does a param move it?)"""
    around = reader.sketch
    statement = around.statement if around else Statement("sketch", node.line)
    if not around:
        statement.more["on"] = Node("name", node.line, 0, "xy")
    own = Sketch(reader, statement)
    if around:
        own.shapes, own.names, own.known = list(around.shapes), dict(around.names), dict(around.known)
        own.drawn = dict(around.drawn)
    own.prefix = "spread"
    tree = own.tree(node)
    own.many(tree)
    if around:
        around.used |= own.used  # (what only says where the points go is not drawn)
    out = {"shapes": own.shapes, "names": own.names, "area": tree, "line": node.line}
    return out, any(_follows(s) for s in _reached(out))


def _reached(step):
    """The shapes that a sketch's area really uses."""
    by_id, todo, seen = {s["id"]: s for s in step["shapes"]}, [step["area"]], set()
    while todo:
        tree = todo.pop()
        if isinstance(tree, dict):
            todo += [part for parts in tree.values() for part in parts]
        elif tree not in seen:
            seen.add(tree)
            todo += [step["names"][tree]] if tree in step["names"] else []
            if tree in by_id:
                yield by_id[tree]
                todo += [by_id[tree]["of"]] if "of" in by_id[tree] else []


def _follows(value):
    if isinstance(value, dict):
        return "formula" in value or any(_follows(v) for v in value.values())
    return isinstance(value, list) and any(_follows(v) for v in value)


def _inside(reader, whole, steps, margin, center, node, stagger=False):
    """The grid's points in the area, row by row from the bottom, each from the left."""
    box = whole.box()
    if box is None:
        return []
    middle = [q.value for q in center] if center else [(box[k] + box[k + 2]) / 2.0 for k in (0, 1)]
    lines = []
    for k in (0, 1):
        first = math.ceil((box[k] - middle[k] - ROOM) / steps[k])
        last = math.floor((box[k + 2] - middle[k] + ROOM) / steps[k])
        if last - first > MAX_TRIED:
            raise Trouble(tr("The step of this spread() is too small for its shape."))
        if stagger and not k:
            first -= 1  # (a shifted row may begin half a step further left)
        lines.append([(i, middle[k] + i * steps[k]) for i in range(first, last + 1)])
    many = len(lines[0]) * len(lines[1])
    if many > MAX_TRIED:
        raise Trouble(tr("The step of this spread() is too small for its shape."))
    reader.pay(many)
    room = whole.grown(ROOM - margin)
    out = []
    for row, y in lines[1]:
        aside = steps[0] / 2.0 if stagger and row % 2 else 0.0
        out += [(x + aside + 0.0, y + 0.0) for _i, x in lines[0] if room.inside(x + aside, y)]
    if len(out) > MAX_COUNT:
        raise Trouble(trn(
            "This spread() has {n} point; {most} is the most.",
            "This spread() has {n} points; {most} is the most.",
            len(out), most=MAX_COUNT,
        ))
    return out
