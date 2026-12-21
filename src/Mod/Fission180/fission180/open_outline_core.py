# SPDX-License-Identifier: LGPL-2.1-or-later
"""Why a sketch has no closed area, in a beginner's words (no Qt, no FreeCAD: unit tested)."""


def open_ends(curves, tol=1e-5):
    """The points where the outline is open: ends of `curves` ([(start, end)], points as
    (x, y, z); a closed curve has the same start and end) that touch no other end."""
    ends = [p for a, b in curves if not _near(a, b, tol) for p in (a, b)]
    return [
        p for i, p in enumerate(ends) if not any(_near(p, q, tol) for j, q in enumerate(ends) if j != i)
    ]


def _near(p, q, tol):
    return distance(p, q) <= tol


def distance(p, q):
    return sum((a - b) ** 2 for a, b in zip(p, q)) ** 0.5


def words(name, drawn, construction, ends, length_text):
    """The hint for the sketch called `name`: `drawn` solid curves, `construction` dashed ones,
    the `ends` of open_ends(). length_text(mm) says a length in the design's units."""
    edit = "Double-click %s in the timeline to go back into it" % name
    if not drawn:
        if construction:
            return (
                "%s has only construction (dashed) lines, which bound no area. %s, select them "
                "and press X." % (name, edit)
            )
        return "%s is empty. %s and draw a closed shape." % (name, edit)
    if len(ends) == 2:
        gap = length_text(distance(*ends))
        return (
            "The shape in %s is not closed: its two ends are %s apart. %s and join them with a "
            "line." % (name, gap, edit)
        )
    if ends:
        return (
            "The shape in %s is not closed: %d line ends touch nothing. %s and join them up."
            % (name, len(ends), edit)
        )
    return "%s has no closed area. %s and draw a closed shape." % (name, edit)
