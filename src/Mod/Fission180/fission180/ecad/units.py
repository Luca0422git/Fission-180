# SPDX-License-Identifier: LGPL-2.1-or-later
"""Lengths of the ecad package: whole nanometres (int). 1 mm = 1 000 000 nm, 1 mil = 25 400 nm.

KiCad's files hold millimetres with six decimals, so nothing is lost on the way in and out."""

from ..i18n import tr

MM = 1_000_000
MIL = 25_400
INCH = 25_400_000
FAR = 2147  # mm: KiCad's own limit for a place or a size (whole nanometres in 32 bits); farther out nothing can be made


def nm(mm):
    """Millimetres (a number or its text) as whole nanometres, halves away from zero."""
    value = float(mm) * MM
    return int(value + 0.5) if value >= 0 else -int(-value + 0.5)


def typed(mm):
    """nm() of a length that somebody gives; ValueError for one that no board or sheet can have (1e12, nan)."""
    value = float(mm)
    if not abs(value) <= FAR:
        raise ValueError(tr("{value} mm is too far: a board and its drawing end at {far} mm", value="%g" % value, far=FAR))
    return nm(value)


def mil(value):
    return nm(float(value) * 0.0254)


def mm(length):
    """Nanometres as millimetres."""
    return length / MM


def mm_text(length):
    """Nanometres as the shortest millimetre text: 1500000 -> "1.5", -200 -> "-0.0002", 0 -> "0"."""
    length = int(length)
    sign = "-" if length < 0 else ""
    whole, rest = divmod(abs(length), MM)
    return sign + (("%d.%06d" % (whole, rest)).rstrip("0") if rest else "%d" % whole)


def angle(degrees):
    """An angle in the range [0, 360), whole numbers as int (90, not 90.0)."""
    degrees = round(float(degrees) % 360.0, 6) % 360.0
    return int(degrees) if degrees == int(degrees) else degrees
