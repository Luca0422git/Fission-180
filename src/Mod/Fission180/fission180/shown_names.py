# SPDX-License-Identifier: LGPL-2.1-or-later
"""Names as buttons, menus and tabs show them (no Qt: unit tested). taskui.set_names puts
them on a button."""

from .i18n import tr


def shown_name(text):
    """A name as a button, a check box, a tab or a menu entry must be given it: Qt reads "&"
    there as the mark of a keyboard letter and drops it ("Nut & Bolt" showed as "Nut  Bolt")."""
    return str(text).replace("&", "&&")


def fit_names(text, width, measure, separator=", "):
    """`text` (names joined by ", ") shortened to `width` pixels: the first names that fit and
    how many more ("Arm, Base + 5 more"), one name too long cut with "…". measure(text) gives
    a text's width in pixels."""
    text = str(text)
    if width <= 0 or measure(text) <= width:
        return text
    names = text.split(separator)
    if len(names) > 1:
        # The shortened text is the first names plus " + k more", so it can only fit when the
        # first names alone fit: find the most names that fit alone (halving the range, as
        # more names are never narrower) and try counts from there down, as before
        low, high = 0, len(names) - 1
        while low < high:
            middle = (low + high + 1) // 2
            if measure(separator.join(names[:middle])) <= width:
                low = middle
            else:
                high = middle - 1
        for count in range(low, 0, -1):
            short = tr("{names} + {count} more", names=separator.join(names[:count]), count=len(names) - count)
            if measure(short) <= width:
                return short
        tail = tr(" + {count} more", count=len(names) - 1)
        head = names[0]
    else:
        tail, head = "", text
    while len(head) > 1 and measure(head + "…" + tail) > width:
        head = head[:-1]
    return head.rstrip() + "…" + tail
