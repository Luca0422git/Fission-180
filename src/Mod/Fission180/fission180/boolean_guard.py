# SPDX-License-Identifier: LGPL-2.1-or-later
"""Booleans that check what they give back (Combine, and an extrude's cut / intersect).

OpenCASCADE can answer a boolean with a result that is plainly wrong and still "valid": a
Join of six copies of a body moved +-0.2 mm that left two of them out, and a Cut of six such
copies, whose faces lay exactly on faces earlier copies had cut, that made the body bigger
(15,536 -> 16,702 mm3) and broke it into 128 solids (AI report, 2026-12-20, issues 10 and 11).
Fission 180 reported both as done.

run() does the boolean and checks the answer against what any correct one must be:

- a cut never adds material, and takes away no more than its tools hold;
- a join is never smaller than its biggest input, never bigger than all of them together,
  never in more pieces than its inputs, and keeps every input (an input that reaches past the
  result's box is checked for real: what of it lies outside the result);
- an intersect is never bigger than its smallest input;
- a cut that falls into many more pieces than it had is suspect (it is tried again; when no
  way gives an answer without that, the pieces are real: the answer in the fewest is kept).

A wrong answer is tried again: with a fuzzy value (OpenCASCADE then treats faces closer than
it as one: near-coincident faces), then one tool at a time, then both. The first answer that
passes is used (said in the log); when none does, BooleanRefused says why in plain words
instead of a wrong body being reported as done.

No Qt; logs are prefixed "[Fission 180]".
"""

import FreeCAD as App

OPERATIONS = ("join", "cut", "intersect")
FUZZY = (1e-5, 1e-4)  # mm: near-coincident faces (a move's rounding) are taken as one
REL = 1e-4  # volumes agree when within this share of the biggest one (OpenCASCADE's
# volume of a curved body is an integration: never trusted to the last digits)
PIECES = 4  # a cut into more than this many times its inputs' pieces is suspect...
MIN_PIECES = 8  # ...and into more than this many

_COUNTS = {"retried": 0, "refused": 0}  # (tests read them)


class BooleanRefused(ValueError):
    """No way of doing the boolean gave a correct answer; the message says what was wrong."""


def _log(text):
    try:
        App.Console.PrintLog("[Fission 180] boolean: %s\n" % text)
    except Exception:
        pass


def _solids(shape):
    try:
        return list(shape.Solids)
    except Exception:
        return []


def _volume(shape):
    """The volume of the shape's solids (each counted on its own, unsigned)."""
    total = 0.0
    for solid in _solids(shape):
        try:
            total += abs(solid.Volume)
        except Exception:
            pass
    return total


class _Facts:
    """What the inputs hold, measured once."""

    def __init__(self, base, tools):
        self.base = base
        self.tools = list(tools)
        self.vb = _volume(base)
        self.vt = [_volume(t) for t in self.tools]
        self.pieces = len(_solids(base)) + sum(max(1, len(_solids(t))) for t in self.tools)
        self.eps = max(1e-6, REL * max([self.vb] + self.vt + [sum(self.vt)]))


def _do(base, tools, operation, fuzzy=0.0, one_by_one=False):
    """One way of doing the boolean -> its shape (raises what OpenCASCADE raises)."""
    if operation == "intersect":
        result = base
        for tool in tools:  # the volume the base shares with every tool
            result = result.common(tool, fuzzy) if fuzzy else result.common(tool)
        return result
    method = "fuse" if operation == "join" else "cut"
    if one_by_one or len(tools) == 1:
        result = base
        for tool in tools:
            call = getattr(result, method)
            result = call(tool, fuzzy) if fuzzy else call(tool)
        return result
    call = getattr(base, method)
    return call(tools, fuzzy) if fuzzy else call(tools)


def _short_of(result, shape, tol):
    """True when `shape`'s box reaches past `result`'s by more than tol on some side."""
    try:
        a, b = result.BoundBox, shape.BoundBox
    except Exception:
        return False
    return (
        b.XMin < a.XMin - tol
        or b.YMin < a.YMin - tol
        or b.ZMin < a.ZMin - tol
        or b.XMax > a.XMax + tol
        or b.YMax > a.YMax + tol
        or b.ZMax > a.ZMax + tol
    )


def _lost(result, shape):
    """The volume of `shape` that lies outside `result` (0 when it is all inside)."""
    try:
        return _volume(shape.cut(result))
    except Exception:
        return 0.0  # cannot tell: not taken as lost


def judge(result, facts, operation, pieces=True):
    """(hard, soft) lists of what is wrong with `result`; hard: no correct boolean gives
    that; soft: suspect (tried again; kept when every way agrees)."""
    hard, soft = [], []
    if result is None:
        return ["it gave no shape"], soft
    v = _volume(result)
    n = len(_solids(result))
    eps = facts.eps
    if operation == "cut":
        if v > facts.vb + eps:
            hard.append("the cut added material (%.1f mm3 before, %.1f mm3 after)" % (facts.vb, v))
        if v < facts.vb - sum(facts.vt) - eps:
            hard.append(
                "the cut took away more than the tool bodies hold (%.1f mm3 before, %.1f mm3 "
                "after, the tools %.1f mm3)" % (facts.vb, v, sum(facts.vt))
            )
        limit = max(MIN_PIECES, PIECES * facts.pieces)
        if pieces and n > limit:
            soft.append("the result fell into %d separate solids" % n)
    elif operation == "join":
        biggest = max([facts.vb] + facts.vt)
        if v < biggest - eps:
            hard.append(
                "the join came out smaller (%.1f mm3) than its biggest body (%.1f mm3)"
                % (v, biggest)
            )
        if v > facts.vb + sum(facts.vt) + eps:
            hard.append(
                "the join came out bigger (%.1f mm3) than all its bodies together (%.1f mm3)"
                % (v, facts.vb + sum(facts.vt))
            )
        if n > facts.pieces:
            hard.append("the join came out in %d solids, more than its bodies had" % n)
        if not hard:
            try:
                tol = max(1e-4, 1e-6 * result.BoundBox.DiagonalLength)
            except Exception:
                tol = 1e-4
            shapes = [("the target body", facts.base, facts.vb)]
            shapes += [
                ("tool body %d" % (i + 1), t, vt)
                for i, (t, vt) in enumerate(zip(facts.tools, facts.vt))
            ]
            lost = []
            for what, shape, volume in shapes:
                if not _short_of(result, shape, tol):
                    continue
                outside = _lost(result, shape)
                if outside > max(eps, REL * volume):
                    lost.append("%s (%.2f mm3 of it)" % (what, outside))
            if lost:
                hard.append("the join left out part of %s" % ", ".join(lost))
    else:
        smallest = min([facts.vb] + facts.vt)
        if v > smallest + eps:
            hard.append(
                "the intersection came out bigger (%.1f mm3) than its smallest body (%.1f mm3)"
                % (v, smallest)
            )
    return hard, soft


def _ways(operation, count):
    """(how, fuzzy value, one tool at a time) in the order they are tried."""
    ways = [("at once", 0.0, False), ("with a fuzzy value of %g mm" % FUZZY[0], FUZZY[0], False)]
    if count > 1 and operation != "intersect":
        ways.append(("one tool at a time", 0.0, True))
        ways.append(("one tool at a time with a fuzzy value of %g mm" % FUZZY[1], FUZZY[1], True))
    else:
        ways.append(("with a fuzzy value of %g mm" % FUZZY[1], FUZZY[1], False))
    return ways


def run(base, tools, operation, what="", check=True, pieces=True):
    """`base` combined with `tools` (operation join | cut | intersect) -> the result shape,
    checked (module doc). Raises BooleanRefused when no way gives a correct answer, or the
    error of the first way when every way raised. pieces=False: a cut into many pieces is
    not suspect (an extrude's one tool)."""
    if operation not in OPERATIONS:
        raise ValueError("Unknown operation %r." % operation)
    tools = list(tools)
    if not check:
        return _do(base, tools, operation)
    facts = _Facts(base, tools)
    first = None
    first_error = None
    first_problems = None
    seen = []
    for how, fuzzy, one_by_one in _ways(operation, len(tools)):
        try:
            result = _do(base, tools, operation, fuzzy, one_by_one)
        except Exception as exc:
            if first_error is None:
                first_error = exc
            seen.append((how, None, ["it failed: %s" % exc], []))
            continue
        hard, soft = judge(result, facts, operation, pieces)
        if not hard and not soft:
            if seen:
                _COUNTS["retried"] += 1
                _log(
                    "%s%s: done %s; before: %s"
                    % (operation, _of(what), how, "; ".join(_said(s) for s in seen))
                )
            return result
        seen.append((how, result, hard, soft))
        if first is None:
            first, first_problems = result, (hard, soft)
    # Every way found something. Only suspect (many pieces) and no way wrong: the pieces are
    # real; the answer in the fewest pieces is kept.
    kept = [s for s in seen if s[1] is not None and not s[2]]
    if kept:
        best = min(kept, key=lambda s: len(_solids(s[1])))
        _log("%s%s: %s (%s): kept" % (operation, _of(what), best[3][0], best[0]))
        return best[1]
    if first is None and first_error is not None:
        raise first_error
    _COUNTS["refused"] += 1
    problems = first_problems[0] or first_problems[1]
    _log("%s%s refused: %s" % (operation, _of(what), "; ".join(_said(s) for s in seen)))
    raise BooleanRefused(
        "OpenCASCADE gave a wrong result, so nothing was changed: %s (tried again with a fuzzy "
        "value and one tool at a time; every way went wrong). Bodies whose faces lie almost "
        "exactly on each other cause this: move a tool body a little (0.01 mm), or join the "
        "tool bodies first and use the one body." % problems[0]
    )


def _of(what):
    return " (%s)" % what if what else ""


def _said(seen):
    how, _result, hard, soft = seen
    return "%s: %s" % (how, ", ".join(hard + soft) or "fine")
