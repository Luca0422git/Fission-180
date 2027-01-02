# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compute All's summary without FreeCAD or Qt (unit tested); compute_ui.py runs it."""

from .i18n import tfmt, tjoin, trn


def counts(found):
    """(errors, warnings) of [(name, label, "error" | "warning", reason)]."""
    errors = sum(1 for f in found if f[2] == "error")
    warnings = sum(1 for f in found if f[2] == "warning")
    return errors, warnings


def summary_words(count, seconds, found):
    """ "Compute All: 12 steps in 0.3 s, all computed." or "...: 1 could not be computed, 2
    with warnings." (the words of the timeline's red and yellow steps)."""
    errors, warnings = counts(found)
    seconds = "%.1f" % seconds
    if not errors and not warnings:
        return trn(
            "Compute All: {n} step in {seconds} s, all computed.",
            "Compute All: {n} steps in {seconds} s, all computed.",
            count,
            seconds=seconds,
        )
    head = trn("Compute All: {n} step in {seconds} s", "Compute All: {n} steps in {seconds} s", count, seconds=seconds)
    parts = []
    if errors:
        parts.append(trn("{n} could not be computed", "{n} could not be computed", errors))
    if warnings:
        parts.append(trn("{n} with a warning", "{n} with warnings", warnings))
    return tfmt("{done}: {problems}.", done=head, problems=tjoin(", ", parts))


def ordered(found):
    """Errors first (they stop what comes after them), then warnings, each in timeline order."""
    return [f for f in found if f[2] == "error"] + [f for f in found if f[2] != "error"]
