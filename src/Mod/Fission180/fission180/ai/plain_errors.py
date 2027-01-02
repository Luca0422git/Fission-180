# SPDX-License-Identifier: LGPL-2.1-or-later
"""The words of FreeCAD, OpenCASCADE and Python in an AI tool's error, said plainly
(executor.py). A tool looks at its arguments first and says what is wrong with them; what
still slips through reached the AI as "Geom_TrimmedCurve::U1 == U2" or "'NoneType' object is
not iterable" (the AI sketch hunt, 2026-12-21), which says nothing about what to change.
Pure Python, unit tested."""

import re
# no-tr: begin (an AI reads what follows, always in English)

KNOWN = (
    (
        re.compile(r"both points are equal", re.I),
        "two of the points are in the same place, so a line would have no length. Give points "
        "that differ",
    ),
    (
        re.compile(r"Geom_TrimmedCurve|U1 == U2", re.I),
        "an arc or curve would start and end at the same place, with no length. Give it a "
        "start and an end that differ",
    ),
    (
        re.compile(r"Duplicate constraint not allowed", re.I),
        "a dimension has that name in the sketch already. Give another name",
    ),
    (
        re.compile(r"Radius value is negative|gce_\w+|Radius must be", re.I),
        "a radius must be above 0",
    ),
    (
        re.compile(
            r"^(Standard_\w+|StdFail_\w+|BSplCLib\S*|Geom\w*_\S*|GC\w*_\S*|gp_\S*|"
            r"TopoDS\S*|Part\.OCCError|OCCError)\b",
        ),
        "these points and sizes make no such shape. Look for points given twice, points all on "
        "one line and sizes of 0",
    ),
)
# Python's own errors: always a fault of the tool, never an answer meant for the AI
FAULTS = (
    AttributeError,
    TypeError,
    IndexError,
    NameError,
    ZeroDivisionError,
    AssertionError,
    ImportError,
    RecursionError,
)
_VALUE_FAULT = re.compile(
    r"values to unpack|could not convert string|invalid literal|math domain|"
    r"is not in list|cannot convert float"
)
FAULT = (
    "Fission 180 did not expect these arguments (the details are in its log). Check the ids, "
    "indexes and points with get_design and get_sketch, then try again in smaller steps"
)


def plain(exc, text):
    """`text` (an exception's own words) for the AI: the same, or what it means in plain words
    when it is FreeCAD's or Python's own."""
    for pattern, words in KNOWN:
        if pattern.search(text):
            return words + "."
    if isinstance(exc, FAULTS) or (isinstance(exc, ValueError) and _VALUE_FAULT.search(text)):
        return FAULT + "."
    return text
