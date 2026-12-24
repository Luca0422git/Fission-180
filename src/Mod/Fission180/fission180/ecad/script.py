# SPDX-License-Identifier: LGPL-2.1-or-later
"""What script_sch.py and script_board.py share: a list of operations with names and millimetres, as an AI (or a test, or a
macro) gives it. All of them or none: the caller works on a copy or inside electronics.edit(), which takes all back when
Refused is raised; its text says which operation, why, and what to do."""

import difflib

from . import units

MM = units.MM


class Refused(ValueError):
    """The operation number `at` (None: the end) cannot be done."""

    def __init__(self, text, at=None):
        super().__init__(text)
        self.at = at


nm = units.typed


def mm(value):
    """A number for an answer: 12.7, not 12.700000001."""
    out = round(value / MM, 4)
    return int(out) if out == int(out) else out


def near(name, names, most=5):
    """", there is R1, R2" for a name that is not there."""
    names = [str(one) for one in names]
    if not names:
        return ""
    found = names if len(names) <= 12 else difflib.get_close_matches(str(name), names, most, 0.5) or names[:12]
    more = "..." if len(names) > len(found) else ""
    return " (there is %s%s)" % (", ".join(found), more)


SHAPES = ("line", "rect", "circle", "arc", "poly")


def shape(op):
    """(kind, points as given) of an operation that draws: its points are as many as the shape needs."""
    kind, points = op["shape"], [tuple(p) for p in op["points"]]
    need = {"rect": (2, "two opposite corners"), "circle": (2, "its middle and a point on it"), "arc": (3, "its start, a point on it and its end")}.get(kind)
    if need and len(points) != need[0]:
        raise Refused("%s needs %d points: %s" % (kind, *need))
    if kind == "poly" and len(points) < 3:
        raise Refused("poly needs three corners or more")
    if len(set(points)) < min(len(points), 3 if kind in ("poly", "arc") else 2):
        raise Refused("the points of %s are all at one place" % kind if len(set(points)) == 1 else "two points of %s are at one place" % kind)
    return kind, points


def run(steps, ops):
    """Calls steps[op["do"]](op) for each; a refusal gets the operation's number."""
    for index, op in enumerate(ops):
        try:
            step = steps.get(op.get("do"))
            if step is None:
                raise Refused("there is no operation %s" % op.get("do"))
            step(op)
        except Refused as exc:
            if exc.at is None:
                exc.at = index
            raise
        except ValueError as exc:  # (NotPossible, BoardError: sentences for the person)
            raise Refused(str(exc), index) from exc
