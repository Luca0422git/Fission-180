# SPDX-License-Identifier: LGPL-2.1-or-later
"""How long a hit lasts and how its force goes, from the force on what was hit over the time of an Event
Simulation: [[seconds, fx, fy, fz], ...] (simulation_event's "forces"). Pure Python."""

import math

from ..simulation_event_core import hit  # noqa: F401  (the engine's own: how long parts touch)

MOST_ROWS = 40  # of a force over time in one answer


def sizes(rows):
    """[(seconds, size of the force)]."""
    return [(float(r[0]), math.sqrt(sum(float(c) ** 2 for c in r[1:4]))) for r in rows]


def said(label, found, time_text):
    """The hit in a sentence. time_text: writes a time."""
    if found["ended"]:
        if found["times"] == 1:
            return "%s is touched for %s (from %s to %s)." % (
                label,
                time_text(found["touching"]),
                time_text(found["from"]),
                time_text(found["to"]),
            )
        return "%s is touched %d times between %s and %s, %s in all." % (
            label,
            found["times"],
            time_text(found["from"]),
            time_text(found["to"]),
            time_text(found["touching"]),
        )
    return (
        "%s is still pushed on when the event ends (touched first at %s): how long the hit lasts is not "
        "known, and the highest force may come later. Follow it longer (event_duration)."
        % (label, time_text(found["from"]))
    )


# (measured on a bar that flies flat against a wall: docs/fission180/dev/research/calculix-dynamics.md)
SHARP = (
    "The highest force is in the first instant of the hit, where a hard, flat touch reads up to a third too "
    "high: judge by the force that follows (forces over_time)."
)


def sharp(found, peak):
    """Whether the highest force (at `peak` s) belongs to the first tenth of the hit."""
    if found is None or peak is None:
        return False
    return 0 <= peak - found["from"] <= 0.1 * found["touching"]


def fewer(rows, most=MOST_ROWS):
    """At most `most` of [(seconds, size)]: the first, the last, the largest and others evenly between."""
    if len(rows) <= most:
        return list(rows)
    top = max(range(len(rows)), key=lambda k: rows[k][1])
    chosen = {int(round(k * (len(rows) - 1) / (most - 2))) for k in range(most - 1)} | {top}
    return [rows[k] for k in sorted(chosen)]
