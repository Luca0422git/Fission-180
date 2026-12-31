# SPDX-License-Identifier: LGPL-2.1-or-later
"""The timeline's own jobs computed in pieces: suppress, unsuppress, delete, move, the marker, compute all; run through,
cancelled, with a stopped dialog before them, with Undo and Redo; always against the same job in one go. Then the step
on again, and more changes.

WAYS="cancel through": only these ways, JOBS="delete move": only these jobs, MORE=3: so many changes more at the end,
ON_AGAIN=1: at the end all that is off is switched on again, and one more change."""

import json
import os

import block_designs as designs
import computing_in_pieces as pieces

from fission180 import in_pieces, in_pieces_ui, picks, shell_rescue, timeline_ops
from Fission180Tests.headless import operation_pieces_check as operations

shell_rescue.install()
timeline_ops.install_guard()
window = in_pieces_ui._window = operations.Job  # (in place of the window: it can press Cancel after a piece)
WAYS = "through cancel through_undo_redo cancel_twice stop_first stop_first_cancel stop_first_undo".split()
WAYS = os.environ.get("WAYS", " ".join(WAYS)).split()
JOBS = os.environ.get("JOBS", "suppress unsuppress delete move marker all").split()
MORE = int(os.environ.get("MORE") or 0)
ON_AGAIN = bool(os.environ.get("ON_AGAIN"))
rnd = designs.rnd
settled = designs.settled


def operate(doc, work, cancel_at=None, in_parts=True):
    """A job as the timeline does it. What it answers, "cancelled" or "refused"."""
    window.made = window.runs = window.asked_for = 0
    window.end_at, window.end_asked = cancel_at, None
    del window.at[:]
    in_pieces.FEWEST = 1 if in_parts else 10**9
    try:
        answer = in_pieces_ui.operate(doc, "x", work, button="Cancel", cancelled="cancelled")
    except timeline_ops.TimelineError:
        answer = "refused"
    finally:
        in_pieces.FEWEST = 1
    pieces.made[0] += window.made
    if not in_pieces.stopped(doc):
        settled(doc)
    pieces.tell("job: %s" % (answer,), doc)
    return answer


def job(doc, kind, name, behind):
    def compute_all():
        for obj in doc.Objects:
            obj.touch()
        timeline_ops.recompute(doc)

    return {
        "suppress": lambda: timeline_ops.toggle_suppress(doc, name),
        "unsuppress": lambda: timeline_ops.toggle_suppress(doc, name),
        "delete": lambda: timeline_ops.delete(doc, [name]),
        "move": lambda: timeline_ops.move(doc, name, operations._slot_after(doc, behind)),
        "marker": lambda: timeline_ops.roll_to_end(doc),
        "all": compute_all,
    }[kind]


def changed(doc, new):
    designs.go(doc, new)
    settled(doc)


def memory(label, a, b, info):
    """What a step remembers its picks by is what it has."""
    for doc in (a, b):
        for obj in doc.Objects:
            kept = picks.curves.MEMORY if picks.curves.MEMORY in obj.PropertiesList else picks.PICKS
            if kept not in obj.PropertiesList or obj.Name in ("Pocket", "Pad", "Peg", "Far", designs.real("Pattern")):
                continue
            for prop, rows in json.loads(getattr(obj, kept) or "{}").items():
                now = [sub.lstrip("?") for _source, sub in picks._picks(obj, prop)]
                if [row[1] for row in rows] != now and "" not in now:
                    fault = "other names remembered"
                    designs.fault(fault, label, doc.Name, obj.Name, prop, [row[1] for row in rows], now, info)


def compare(what, a, b, info):
    settled(a)
    settled(b)
    designs.compare(what, a, b, info)


def cancelled(doc, work, before, way, stops, info):
    """The job with Cancel after a piece (twice in "cancel_twice"). Its answer, and was it done?"""
    answer = operate(doc, work, (1, stops[0]))
    if answer != "cancelled":
        return answer, True
    now, waits = designs.state(doc), in_pieces.waiting(doc)
    others = [name for name in before if now[name] != before[name]]
    if others and all(now[name][1:] == before[name][1:] and name in waits for name in others):
        designs.note("in error until the next recompute")  # (it waits since a Stop, and its picks are right)
    else:
        designs.unchanged("cancelled job", doc, before, info)
    if way == "cancel_twice":
        answer = operate(doc, work, (1, stops[1]))
        return answer, answer != "cancelled"
    return answer, False


def case(number):
    kinds = designs.some(designs.KINDS[:-1] + ["far"], 0.65) + (["bad"] if rnd.random() < 0.25 else [])
    start = designs.value()
    first = designs.near(start)
    designs.near(first)  # (drawn for the seeds of before)
    last = designs.near(start)
    stops = rnd.randint(1, 9), rnd.randint(1, 6)
    way, kind = WAYS[number % len(WAYS)], rnd.choice(JOBS)
    steps = ["Pocket", "Pad"] + [
        kind.capitalize() for kind in ("pattern", "chamfer", "rim", "fillet") if kind in kinds
    ]
    name, behind = rnd.choice(steps), rnd.choice(steps)
    info = number, kind, name, behind, way, kinds, start, first, last, stops
    a = designs.made(kinds, start, "A%d" % number)
    if a is None:
        return
    b = designs.build(kinds, start, "B%d" % number)
    name, behind = designs.real(name), designs.real(behind)
    for doc in (a, b):
        timeline_ops.remember_references(doc)
        if kind == "unsuppress":
            operate(doc, job(doc, "suppress", name, behind), in_parts=False)
        if kind == "marker":
            operate(doc, lambda doc=doc: designs.marker_at(doc, name), in_parts=False)
    stopped = way.startswith("stop_first")
    if kind == "marker" or stopped:  # a change before the job, that a Stop left half computed
        for doc in (a, b):
            doc.openTransaction("One")
            designs.put(doc, first)
            if doc is a and stopped:
                pieces.compute(a, stops[1])
            else:
                timeline_ops.recompute(doc)
            doc.commitTransaction()
            if not in_pieces.stopped(doc):
                settled(doc)
    before, work, done = designs.state(a), job(a, kind, name, behind), True
    if way in ("cancel", "cancel_twice", "stop_first_cancel"):
        answer, done = cancelled(a, work, before, way, stops, info)
    else:
        answer = operate(a, work)
    if done:
        other = operate(b, job(b, kind, name, behind), in_parts=False)
        if (answer == "refused") != (other == "refused"):
            designs.fault("refused in one of them only", info, answer, other)
            return
        if kind == "suppress" and answer != other and stopped:
            designs.note("other steps go off along")  # (a step in error behind the Stop: no fair comparison)
            return
    if answer != "refused" and way in ("through_undo_redo", "stop_first_undo"):
        for doc in (a, b):
            pieces.redone(doc, "undo")
            if way == "through_undo_redo":
                pieces.redone(doc, "redo")
    if in_pieces.stopped(a):
        timeline_ops.recompute(a)
    label = "%s %s" % (way, kind)
    compare(label, a, b, info)
    if kind == "suppress" and number % 2:
        for doc in (a, b):
            operate(doc, job(doc, "suppress", name, behind), in_parts=doc is a)
        compare(label + ", on again", a, b, info)
    _afterwards(a, b, last, label, info)


def _afterwards(a, b, last, label, info):
    for doc in (a, b):
        changed(doc, last)
    compare(label + ", next change", a, b, info)
    for _ in range(MORE):
        last = designs.near(last)
        for doc in (a, b):
            changed(doc, last)
        compare(label + ", more changes", a, b, info + (last,))
    if ON_AGAIN:
        for doc in (a, b):
            for obj in list(doc.Objects):
                if picks._off(obj):
                    operate(doc, job(doc, "suppress", obj.Name, None), in_parts=doc is a)
        compare(label + ", all on at last", a, b, info)
        last = designs.near(last)
        for doc in (a, b):
            changed(doc, last)
        compare(label + ", all on, next change", a, b, info + (last,))


def main():
    designs.redrawn[0] = False
    designs.checks.append(memory)
    designs.each_case(case)
    designs.say(pieces.made[0], "computations were in pieces")


if __name__ == "__main__":
    designs.leave(main)
