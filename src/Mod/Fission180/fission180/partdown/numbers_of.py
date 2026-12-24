# SPDX-License-Identifier: LGPL-2.1-or-later
"""The numbers of a planned Partdown sketch with the formulas they came from. Pure logic."""

from . import values

NEAR = 1e-7  # mm: the same place


def val(num):
    return float(values.number(num))


def said(num):
    return values.formula(num) if num is not None else None


def _made(value, text):
    return {"value": value, "formula": text} if text else value


def _text(num, unit):
    return said(num) or repr(val(num)) + unit


def add(a, b, unit=""):
    """a + b; `unit`: what stands behind a bare number of the two (" deg" for angles)."""
    if not said(a) and not said(b):
        return val(a) + val(b)
    return _made(val(a) + val(b), "(%s) + (%s)" % (_text(a, unit), _text(b, unit)))


def minus(a):
    return _made(-val(a), "-(%s)" % said(a)) if said(a) else -val(a)


def times(a, factor):
    return _made(val(a) * factor, "(%s) * %r" % (said(a), factor)) if said(a) else val(a) * factor


def same(a, b):
    """Two numbers of the text that say the same: the same formula, or the same bare number."""
    return abs(val(a) - val(b)) < NEAR and (said(a) or None) == (said(b) or None)


def any_of(corner):
    """Is a radius (one, or one for each corner) or an angle there at all?"""
    if corner is None:
        return False
    return any(any_of(c) for c in corner) if isinstance(corner, list) else bool(val(corner) or said(corner))


def flat(point):
    return val(point[0]), val(point[1])
