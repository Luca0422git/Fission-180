# SPDX-License-Identifier: LGPL-2.1-or-later
"""Hover texts that hold words from a design (a step's name, a program's own message): shown as they are written.

Qt reads a hover text whose first line has a tag in it as a page: <img src="..."> in a step's name of a stranger's design
then opened that file, or on Windows a folder of another computer (which is told the person's log-in name)."""

import html


def plain(text):
    """The text as Qt shows it letter by letter."""
    if "<" not in text and "&" not in text:
        return text
    return "<p>%s</p>" % html.escape(text).replace("\n", "<br>")
