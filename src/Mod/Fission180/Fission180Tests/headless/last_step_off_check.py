# SPDX-License-Identifier: LGPL-2.1-or-later
"""The last step of every golden model, taken off and put on again: with it off (suppressed, or the
history marker before it) the design must have the bodies it had before that step was made, and with it on again those it has with it.
A body that is one too many (a Split Body's other piece stood over the whole one, 2026-12-23), one
that went, or one of another size is a silent wrong part: nothing is red. Real FreeCAD, no window:

    freecadcmd -c "from Fission180Tests.headless import last_step_off_check as c; c.main()"

FISSION180_LAST_MODELS=bodies_,pattern_ : only models whose name begins so. FISSION180_LAST_PART=2/3: a
share of them. Prints "last step BAD <model>: ..." and "last step done <n>"."""

import os
import traceback

import FreeCAD as App

SKIP = ("check", "reopen", "age")
OFF, ON, BACK, FORTH = "suppressed", "on again", "the marker before it", "the marker at the end"


def sizes(doc):
    """[(volume, area, middle)] of the bodies the design has, sorted."""
    from fission180 import bodies, timeline_ops

    found = []
    for body in timeline_ops.bodies_at_marker(doc, bodies.present_bodies(doc)):
        shape = body.Shape
        if shape.isNull() or not shape.Faces:
            continue
        box = shape.BoundBox
        found.append(
            (
                shape.Volume,
                shape.Area,
                box.XMin + box.XMax,
                box.YMin + box.YMax,
                box.ZMin + box.ZMax,
            )
        )
    return sorted(found)


def other(now, want):
    """What is not the same, as text."""
    if len(now) != len(want):
        return "%d bodies, not %d" % (len(now), len(want))
    for a, b in zip(now, want):
        if any(abs(x - y) > 1e-4 * max(1.0, abs(y)) for x, y in zip(a, b)):
            return "%s, not %s" % ([round(x, 3) for x in a], [round(x, 3) for x in b])
    return ""


def told(doc):
    """What the timeline says of the design's steps ("" when it says nothing)."""
    from fission180 import timeline_ops

    said = []
    for obj in doc.Objects:
        if timeline_ops.can_suppress(obj) and not timeline_ops.is_suppressed(obj):
            kind, text = timeline_ops.problem(obj)
            if kind:
                said.append("%s: %s" % (obj.Label, text))
    return "; ".join(said)


def one(model):
    """None when the model has no last step to take off, else [what is wrong]."""
    from Fission180Tests.golden.builder import Builder
    from fission180 import timeline_ops

    rules = {"rules": model["rules"]} if "rules" in model else {}  # (as runner.run_model)
    steps = [dict(rules, **s) for s in model["steps"] if s["op"] not in SKIP]
    if len(steps) < 2:
        return None
    builder = Builder(App.newDocument("last"))
    try:
        for step in steps[:-1]:
            builder.run(step)
        before, there = sizes(builder.doc), {o.Name for o in builder.doc.Objects}
        builder.run(steps[-1])
        builder.doc.recompute()
        after = sizes(builder.doc)
        made = builder.objects.get(steps[-1].get("id"))
        if made is None or made.Name in there or not timeline_ops.can_suppress(made):
            return None
        if made.Name not in timeline_ops.timeline(builder.doc).names():
            return None  # (a flat pattern: no step of the timeline)
        bad = []
        for what, want in ((OFF, before), (ON, after), (BACK, before), (FORTH, after)):
            if what == OFF:
                timeline_ops.suppress(builder.doc, [made.Name])
            elif what == ON:
                timeline_ops.unsuppress(builder.doc, [made.Name])
            elif what == BACK:
                builder.run({"op": "roll", "before": steps[-1]["id"]})
            else:
                builder.run({"op": "roll", "end": True})
            wrong = other(sizes(builder.doc), want)
            if wrong:
                bad.append("%s: %s [%s] %s" % (what, wrong, steps[-1]["op"], told(builder.doc)))
        return bad
    finally:
        App.closeDocument(builder.doc.Name)


def main():
    from Fission180Tests.golden import runner
    from fission180 import picks
    from fission180.ai import ops  # noqa: F401  (every step kind registered)

    picks.install()
    starts = tuple(t for t in os.environ.get("FISSION180_LAST_MODELS", "").split(",") if t)
    part, parts = (int(n) for n in os.environ.get("FISSION180_LAST_PART", "1/1").split("/"))
    models = [m for m in runner.load_models() if not starts or m["id"].startswith(starts)]
    done = 0
    for model in models[part - 1 :: parts]:
        if model.get("xfail"):
            continue
        try:
            bad = one(model)
        except Exception as exc:
            print("last step ERROR %s: %s" % (model["id"], exc), flush=True)
            traceback.print_exc()
            continue
        if bad is None:
            continue
        done += 1
        for text in bad:
            print("last step BAD %s: %s" % (model["id"], text), flush=True)
    print("last step done %d" % done, flush=True)
