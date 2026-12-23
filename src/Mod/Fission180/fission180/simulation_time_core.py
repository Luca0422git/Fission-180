# SPDX-License-Identifier: LGPL-2.1-or-later
"""Heat over time in a Thermal study: the rules, without FreeCAD and without Qt. How long, from
which temperature and at how many moments; times as texts; a temperature between two moments; when a
place reaches a temperature; whether it had settled at the end; the sentences.

The solver side is simulation_time.py, the window's simulation_time_ui.py. Spec:
docs/fission180/dev/briefs/track-e2.md, part 1.

Units: seconds, °C, W, J. A history is (times, values): the moments (the first is 0, the start) and
an array with a row per moment and a column per place."""

import math

from . import simulation_core as core

fmt = core.fmt

LEAST_MOMENTS, MOST_MOMENTS = 2, 100
SHORTEST, LONGEST = 0.01, 1e9  # s
# The study is solved twice, with this many steps from one moment to the next: the two together
# give a better value than either, and how much the steps matter (richardson)
STEPS = (4, 8)
STEPS_MATTER = 0.05  # (of the whole range of temperatures: said above this)
SETTLED = 0.01  # less change than this share of the range from one moment to the next
OVERSHOOT = 0.01  # colder or hotter than anything that heats or cools it by this share: said


def over_time(kind, opts):
    """Whether a study solves for the temperatures over time."""
    return kind == "thermal" and bool((opts or {}).get("over_time"))


def moments(opts):
    """The times (s) of the results: the start, then even steps to the end."""
    count = min(max(int(opts["moments"]), LEAST_MOMENTS), MOST_MOMENTS)
    return [opts["duration"] * k / count for k in range(count + 1)]


# -- times as texts --------------------------------------------------------------------------------
UNITS = (("s", 1.0), ("min", 60.0), ("h", 3600.0))


def unit_for(seconds):
    """(unit, seconds in one) a time is typed in: the largest in which it is a round number."""
    for name, size in reversed(UNITS):
        if seconds >= size and abs(seconds / size * 100.0 - round(seconds / size * 100.0)) < 1e-6:
            return name, size
    return UNITS[0]


def time_text(seconds):
    """ "0.25 s", "45 s", "2 min 10 s", "1 h 5 min", "3 days 4 h"."""
    s = max(float(seconds), 0.0)
    if s < 59.95:
        return "%s s" % fmt(s, 3)
    if s < 3599.5:
        whole = int(round(s))
        big, small, names = whole // 60, whole % 60, ("min", "s")
    elif s < 86400 - 30:
        whole = int(round(s / 60.0))
        big, small, names = whole // 60, whole % 60, ("h", "min")
    else:
        whole = int(round(s / 3600.0))
        big, small = whole // 24, whole % 24
        names = ("day" if big == 1 else "days", "h")
    text = "%d %s" % (big, names[0])
    return "%s %d %s" % (text, small, names[1]) if small else text


def moment_label(row):
    """A moment as the lists name it: "Start", "2 min 30 s"."""
    return "Start" if not row["seconds"] else time_text(row["seconds"])


def nearest(rows, seconds):
    """The moment (a row with "seconds") closest to a time."""
    return min(rows, key=lambda r: abs(r["seconds"] - seconds)) if rows else None


# -- two solves with different steps ---------------------------------------------------------------
def richardson(coarse, fine):
    """The value both solves point to: CalculiX goes from step to step with an error that halves
    when the steps do, so what is left of the finer one's is the difference of the two."""
    return 2.0 * fine - coarse


# -- between the moments ---------------------------------------------------------------------------
def _slopes(times, values):
    """The slope of a smooth curve through each column of `values` at each time, never making a
    bump the points have not (Fritsch and Carlson's monotone cubic)."""
    import numpy as np

    h = np.diff(times)[:, None]
    rise = np.diff(values, axis=0) / h
    out = np.zeros_like(values)
    if len(times) == 2:
        out[:] = rise[0]
        return out
    w1, w2 = 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
    same = rise[:-1] * rise[1:] > 0
    with np.errstate(divide="ignore", invalid="ignore"):
        middle = (w1 + w2) / (w1 / rise[:-1] + w2 / rise[1:])
    out[1:-1] = np.where(same, middle, 0.0)
    for end, a, b, h0, h1 in ((0, 0, 1, h[0], h[1]), (-1, -1, -2, h[-1], h[-2])):
        slope = ((2 * h0 + h1) * rise[a] - h0 * rise[b]) / (h0 + h1)
        slope = np.where(slope * rise[a] <= 0, 0.0, slope)
        wild = (rise[a] * rise[b] <= 0) & (np.abs(slope) > 3 * np.abs(rise[a]))
        out[end] = np.where(wild, 3 * rise[a], slope)
    return out


def _between(u, h, y0, y1, d0, d1):
    """The cubic at share u of an interval h long."""
    return (
        y0 * (1 + 2 * u) * (1 - u) ** 2
        + h * d0 * u * (1 - u) ** 2
        + y1 * u * u * (3 - 2 * u)
        + h * d1 * u * u * (u - 1)
    )


def at_time(times, values, seconds):
    """The values (one per column) at a time between the first and the last moment."""
    import numpy as np

    times, values = np.asarray(times, float), np.asarray(values, float)
    seconds = min(max(float(seconds), times[0]), times[-1])
    k = min(int(np.searchsorted(times, seconds, "right")) - 1, len(times) - 2)
    d, h = _slopes(times, values), times[k + 1] - times[k]
    return _between((seconds - times[k]) / h, h, values[k], values[k + 1], d[k], d[k + 1])


def reach_times(times, values, asked):
    """When each column first has the value `asked` (seconds; 0: from the start, nan: never)."""
    import numpy as np

    times, values = np.asarray(times, float), np.asarray(values, float)
    side = np.sign(values - asked)
    crossed = side != side[0]
    crossed |= side == 0
    first = crossed.argmax(axis=0)  # (the first moment on the other side)
    out = np.where(crossed.any(axis=0), 0.0, np.nan)
    d = _slopes(times, values)
    for k in range(1, len(times)):
        at = np.flatnonzero(crossed[k] & (first == k))
        if not len(at):
            continue
        h = times[k] - times[k - 1]
        low, high = np.zeros(len(at)), np.ones(len(at))
        for _round in range(40):
            mid = (low + high) / 2
            v = _between(
                mid, h, values[k - 1, at], values[k, at], d[k - 1, at], d[k, at]
            )
            before = np.sign(v - asked) == side[0, at]
            low, high = np.where(before, mid, low), np.where(before, high, mid)
        out[at] = times[k - 1] + h * high
    return out


def reached(times, values, asked):
    """{"first", "everywhere" (s or None), "rising", "most", "end"} of a whole part: when its first
    place and when its last one reached `asked`; most: the nearest any place came to it."""
    import numpy as np

    values = np.asarray(values, float)
    rising = bool(values[0].mean() < asked)
    when = reach_times(times, values, asked)
    beyond = values[0] >= asked if rising else values[0] <= asked
    when = np.where(beyond, 0.0, when)  # (a face kept hot is there from the start)
    known = when[~np.isnan(when)]
    return {
        "first": float(known.min()) if len(known) else None,
        "everywhere": float(known.max()) if len(known) and len(known) == len(when) else None,
        "rising": rising,
        "most": float(values.max() if rising else values.min()),
        "last": float(values[-1].min() if rising else values[-1].max()),
        "end": float(times[-1]),
    }


def reached_sentence(found, asked, unit="°C", what="The part"):
    """found: reached()."""
    from . import simulation_studies_core as rules

    said = rules.degrees(asked, unit)
    if found["first"] is None:
        return "%s does not reach %s in %s: the %s it gets is %s." % (
            what,
            said,
            time_text(found["end"]),
            "hottest" if found["rising"] else "coldest",
            rules.degrees(found["most"], unit),
        )
    first = _when(found["first"])
    if found["everywhere"] is None:
        return "The first place reaches %s %s, but not all of it does in %s: the %s place is at %s then." % (
            said,
            first,
            time_text(found["end"]),
            "coldest" if found["rising"] else "hottest",
            rules.degrees(found["last"], unit),
        )
    if found["everywhere"] - found["first"] < 1e-3 * found["end"]:
        return "%s reaches %s %s." % (what, said, first)
    return "The first place reaches %s %s, all of it %s." % (
        said,
        first,
        _when(found["everywhere"]),
    )


def point_sentence(name, seconds, asked, values, end, unit="°C"):
    """When one picked place reaches a temperature. values: its temperatures."""
    from . import simulation_studies_core as rules

    said = rules.degrees(asked, unit)
    if seconds is None or seconds != seconds:
        most = max(values) if values[0] < asked else min(values)
        return "%s does not reach %s in %s (it gets to %s)." % (
            name,
            said,
            time_text(end),
            rules.degrees(most, unit),
        )
    return "%s reaches %s %s." % (name, said, _when(seconds))


def _when(seconds):
    return "after %s" % time_text(seconds) if seconds > 0 else "at once"


# -- at the end ------------------------------------------------------------------------------------
def settling(times, values):
    """{"settled", "after" (s, None: not known), "rate" (°C a second at the end)} of a history:
    whether the temperatures had stopped changing at the end, and if they slow down evenly, when
    they will have (to SETTLED of the whole change)."""
    import numpy as np

    values = np.asarray(values, float)
    span = float(values.max() - values.min())
    step = times[-1] - times[-2]
    last = values[-1] - values[-2]
    change = float(np.abs(last).max())
    out = {"after": None, "rate": float(last[np.abs(last).argmax()]) / step}
    # (what is still to come, when each step makes the same share of the one before it)
    before = float(np.abs(values[-2] - values[-3]).max()) if len(times) > 2 else 0.0
    r = change / before if before > 0 else 1.0
    rest = change * r / (1.0 - r) if r < 0.97 else None
    out["settled"] = change <= 1e-4 * span or (rest is not None and rest <= SETTLED * span)
    if out["settled"]:
        off = np.abs(values - values[-1]).max(axis=1) > SETTLED * span
        k = int(np.flatnonzero(off).max()) + 1 if off.any() else 0
        out["after"] = float(times[k])
    elif rest is not None:
        out["after"] = float(times[-1] + step * math.log(SETTLED * (span + rest) / rest) / math.log(r))
    return out


def inside(field, low, high):
    """Temperatures a little beyond what heats and cools the part (rounding, a coarse mesh) at that
    limit; more than a little stays, and outside() says it."""
    import numpy as np

    near = OVERSHOOT * (high - low)
    field = np.where((field < low) & (field > low - near), low, field)
    return np.where((field > high) & (field < high + near), high, field)


def outside(fields, low, high, times):
    """(how far °C, until when s) temperatures lie beyond what heats and cools the part, which
    cannot be: the mesh is too coarse for the first moments. (0, 0) when it is little."""
    span = high - low
    worst, until = 0.0, 0.0
    for t, field in zip(times, fields):
        off = max(low - float(field.min()), float(field.max()) - high)
        if span > 0 and off > OVERSHOOT * span:
            worst, until = max(worst, off), t
    return worst, until


# -- the sentences ---------------------------------------------------------------------------------
NEEDS_LOADS = (
    "Nothing heats or cools the model: add a load (LOADS > Thermal Loads), or it stays at its start "
    "temperature."
)
SAME_AS_START = (
    "Everything around the model is at %s, its start temperature, and nothing adds heat: nothing "
    "will change. Change the Start Temperature in Study Settings, or a load."
)
STEPS_COARSE = (
    "The temperatures change fast compared with the time between two moments: they can be off by "
    "about %s. Ask for more moments or a shorter time (Study Settings)."
)
MESH_COARSE = (
    "Up to %s some places are %s beyond what heats or cools the model, which cannot be: the mesh is "
    "too coarse for such a sudden start. Make the Average Element Size smaller if the first "
    "moments matter."
)
LIMITS = (
    "Heat over time: loads that stay the same from the start on, and values of the materials that do not "
    "change with temperature. Parts that touch pass heat freely. Results are a guide, not a "
    "guarantee."
)


def joules(value, unit="°C"):
    """Heat (J) as a text; in BTU in a design whose temperatures are in °F."""
    if unit == "°F":
        return "%s BTU" % fmt(value / 1055.05585, 3)
    size = abs(value)
    if size >= 1e6:
        return "%s MJ" % fmt(value / 1e6, 3)
    if size >= 1000.0:
        return "%s kJ" % fmt(value / 1000.0, 3)
    return "%s J" % fmt(value, 3)


def sentences(done, unit="°C"):
    """What the temperatures over time mean; done: the study's summary (of the moment shown)."""
    from . import simulation_studies_core as rules

    rows = done.get("moments") or []
    if not rows:
        return []
    last, out = rows[-1], []
    span = (done.get("stats") or {}).get("temperature") or {}
    shown = next((r for r in rows if r["number"] == done.get("moment")), last)
    if span.get("min") is not None:
        head = "At the start" if not shown["seconds"] else "After %s" % time_text(shown["seconds"])
        if span["max"] - span["min"] < 0.005:
            out.append("%s the whole model is at %s." % (head, rules.degrees(span["max"], unit)))
        else:
            out.append(
                "%s the temperatures go from %s to %s."
                % (head, rules.degrees(span["min"], unit), rules.degrees(span["max"], unit))
            )
    hottest = max(rows, key=lambda r: r["max"])
    if hottest["max"] > rules.HOTTEST:
        out.append(rules.TOO_HOT % rules.degrees(hottest["max"], unit))
    settle = done.get("settling") or {}
    if settle.get("settled"):
        if settle.get("after") is not None and settle["after"] < last["seconds"]:
            out.append("It has settled after about %s." % time_text(settle["after"]))
        else:
            out.append("It has settled at the end.")
    elif settle:
        rate = settle["rate"] * 60.0
        text = "It is still %s at the end (%s a minute)" % (
            "warming up" if rate > 0 else "cooling down",
            _change(abs(rate), unit),
        )
        if settle.get("after") is not None:
            text += "; it settles after about %s" % time_text(settle["after"])
        out.append(text + ".")
    heat = shown.get("energy") or 0.0
    if abs(heat) > 1e-9 and shown["seconds"]:
        out.append(
            "Since the start it has %s %s of heat."
            % ("taken up" if heat > 0 else "given off", joules(abs(heat), unit))
        )
    return out


def _change(value, unit):
    """A difference of temperatures (°C) in `unit`."""
    return "%s %s" % (fmt(value * (1.8 if unit == "°F" else 1.0), 3), unit)


def change_text(value, unit="°C"):
    return _change(value, unit)


def short(done, unit="°C"):
    """A few words for the legend: the moment shown and its hottest place."""
    from . import simulation_studies_core as rules

    span = (done.get("stats") or {}).get("temperature") or {}
    rows = done.get("moments") or []
    shown = next((r for r in rows if r["number"] == done.get("moment")), None)
    if shown is None or span.get("max") is None:
        return ""
    return "%s: %s to %s" % (
        moment_label(shown),
        rules.degrees(span["min"], unit),
        rules.degrees(span["max"], unit),
    )


def setting_rows(opts, degrees):
    """[(name, value)] for the report; degrees: a function °C -> text."""
    return [
        ("Heat over time", "Yes"),
        ("Start temperature", degrees(opts["start_temperature"])),
        ("Duration", time_text(opts["duration"])),
        ("Moments", str(int(opts["moments"]))),
    ]


def moment_rows(rows, degrees):
    """[[text]] of the list of moments; header first."""
    out = [["Moment", "Lowest", "Highest"]]
    for r in rows:
        out.append([moment_label(r), degrees(r["min"]), degrees(r["max"])])
    return out
