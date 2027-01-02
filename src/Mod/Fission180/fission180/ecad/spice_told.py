# SPDX-License-Identifier: LGPL-2.1-or-later
"""A simulation's result told in few numbers, for the AI tools: the rest values, or for each curve its least, greatest and
last value, what repeats, and as many points as its shape needs (never the thousands the solver made).

    analysis = named(deck, "dc +5V 0 12 0.1")          a supply is called by its net
    told = tell(result, curves=["V(OUT)"], points=40)   -> {"at": [first, last], "curves": {...}}"""

# Only the AI's tools read these answers (ai/actions/electronics_actions.py): they stay English.
# no-tr: begin

import cmath
import math

from . import spice

SHOWN = 4  # curves whose points are told when nobody chose any


def short(value):
    """Four digits are what a simulation is good for."""
    if not math.isfinite(value):
        return None
    return float("%.4g" % value) if abs(value) > 1e-12 else 0.0


def named(deck, analysis):
    """The analysis with a net's name instead of the supply's that spice_design gave it ("dc +5V 0 12 1")."""
    words = analysis.strip().lstrip(".").split()
    if len(words) > 1 and words[0].lower() == "dc":
        nets = [net.strip("/").lower() for net in deck.supplies]
        if words[1].strip("/").lower() in nets:
            words[1] = "Vsupply%d" % (nets.index(words[1].strip("/").lower()) + 1)
    return " ".join(words)


def supply_of(deck, axis):
    """The other way round: the axis as the person knows it."""
    if axis.lower().startswith("vsupply") and axis[7:].isdigit() and 0 < int(axis[7:]) <= len(deck.supplies):
        return list(deck.supplies)[int(axis[7:]) - 1].strip("/")
    return axis


def with_supplies(deck, result):
    """The supplies' currents under their nets' names: "I(supply +5V)", below 0 when the supply gives (as in SPICE)."""
    for number, net in enumerate(deck.supplies, 1):
        curve = result.values.pop("I(Vsupply%d)" % number, None)
        if curve is not None:
            result.values["I(supply %s)" % net.strip("/")] = curve
    return result


def _find(result, name):
    """(its own name, the curve) of "V(OUT)", "OUT" or "I(R1)"."""
    asked = name.strip().lower().replace(" ", "")
    for own, curve in result.values.items():
        if asked in (own.lower(), own.lower().removeprefix("v(").removesuffix(")") if own.lower().startswith("v(") else own.lower()):
            return own, curve
    raise spice.Problem("There is no %s in this result; it has: %s." % (name, ", ".join(sorted(result.values)[:40])))


def tell(result, curves=None, points=40):
    chosen = [_find(result, name) for name in curves] if curves else sorted(result.values.items())
    if not result.axis:
        return {"rest": {name: short(curve[0]) for name, curve in chosen}}
    x = result.x
    if not curves:
        voltages = [one for one in chosen if one[0].startswith("V(")]
        chosen = voltages or chosen
    with_points = curves or len(chosen) <= SHOWN
    out = {"points_calculated": len(x), "from": short(x[0]), "to": short(x[-1]), "curves": {}}
    for name, curve in chosen:
        if result.axis == "frequency":
            told, line = _spectrum(x, curve)
            across = [math.log(max(v, 1e-30)) for v in x]
        else:
            line, across = [float(v.real) for v in curve], x
            told = {"min": short(min(line)), "max": short(max(line)), "last": short(line[-1])}
            if result.axis == "time":
                told.update(repeats(x, line))
        if with_points:
            keep = thinned(across, line, points)
            told["points"] = [[short(x[i]), short(line[i])] + ([short(math.degrees(cmath.phase(curve[i])))] if result.axis == "frequency" else [])
                              for i in keep]
        out["curves"][name] = told
    if result.axis == "frequency" and with_points:
        out["points_are"] = "[Hz, dB, degrees]"
    elif not with_points:
        out["for_points"] = "name up to a few curves"
    return out


def _spectrum(x, curve):
    line = [20 * math.log10(max(abs(v), 1e-15)) for v in curve]
    top = max(range(len(line)), key=line.__getitem__)
    corners = []
    for i in range(1, len(x)):
        a, b = line[i - 1] - line[top] + 3.0103, line[i] - line[top] + 3.0103
        if (a > 0) != (b > 0):
            corners.append(short(x[i - 1] * (x[i] / x[i - 1]) ** (a / (a - b))))
    out = {"max_db": short(line[top]), "at_hz": short(x[top]), "min_db": short(min(line))}
    if corners:
        out["3_db_below_max_at_hz"] = corners[:6]
    return out, line


def repeats(x, line):
    """{"period": s, "high": share} of a curve that swings to and fro (from its later half, when it has settled)."""
    low, high = min(line), max(line)
    if high - low < 1e-6 * max(1.0, abs(high)):
        return {}
    start = next((i for i, v in enumerate(x) if v >= x[0] + (x[-1] - x[0]) * 0.3), 0)
    low, high = min(line[start:]), max(line[start:])
    if high - low < 1e-3 * max(1e-3, abs(high), abs(low)):
        return {}
    up, down, state = [], [], None
    middle = (low + high) / 2
    for i in range(start + 1, len(x)):  # (it has to go through a band: a ripple at the middle is no swing)
        if line[i] > middle + 0.1 * (high - low) and state != 1:
            if state is not None:
                up.append(_crossing(x, line, i, middle))
            state = 1
        elif line[i] < middle - 0.1 * (high - low) and state != -1:
            if state is not None:
                down.append(_crossing(x, line, i, middle))
            state = -1
    if len(up) < 2:
        return {}
    period = (up[-1] - up[0]) / (len(up) - 1)
    out = {"period": short(period), "frequency": short(1 / period)}
    after = [d for d in down if up[0] < d < up[-1]]
    if len(after) == len(up) - 1:
        out["high_share"] = short(sum(d - u for u, d in zip(up, after)) / (up[-1] - up[0]))
    return out


def _crossing(x, line, i, middle):
    while i > 1 and (line[i] > middle) == (line[i - 1] > middle):
        i -= 1
    a, b = line[i - 1], line[i]
    return x[i - 1] + (x[i] - x[i - 1]) * ((middle - a) / (b - a) if a != b else 0.0)


def thinned(x, y, most):
    """The numbers of at most `most` points that show the curve's shape best: always the one farthest from the line through
    those taken already."""
    count = len(x)
    if count <= most:
        return list(range(count))
    if count > 800:  # (first the least and the greatest of 300 parts)
        few = {0, count - 1}
        for part in range(300):
            span = range(part * count // 300, (part + 1) * count // 300)
            few |= {min(span, key=y.__getitem__), max(span, key=y.__getitem__)}
        few = sorted(few)
        return [few[i] for i in thinned([x[i] for i in few], [y[i] for i in few], most)]

    def worst(a, b):
        best, where = -1.0, a
        slope = (y[b] - y[a]) / (x[b] - x[a]) if x[b] != x[a] else 0.0
        for i in range(a + 1, b):
            off = abs(y[i] - y[a] - slope * (x[i] - x[a]))
            if off > best:
                best, where = off, i
        return best, where, a, b

    spans, taken = [worst(0, count - 1)], {0, count - 1}
    least = max(1e-4 * (max(y) - min(y)), 1e-6 * max(abs(max(y)), abs(min(y))))  # (below: the solver's own noise)
    while len(taken) < most and spans:
        spans.sort(key=lambda one: one[0])
        off, where, a, b = spans.pop()
        if off <= least:
            break
        taken.add(where)
        spans += [worst(a, where), worst(where, b)]
    return sorted(taken)
# no-tr: end
