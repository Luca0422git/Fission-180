# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sign in a design file on the drawings that were not drawn yet when it was written (drawing_late.py). No FreeCAD, no Qt.

Whoever opens the file with Fission 180 never sees it: the sheet is brought up to date when it is looked at. FreeCAD alone,
or an older Fission 180, draws the views from the parts as they are, but the numbers we write out as text (a tolerance, a
hole table) are the old ones: "80 ±0.1" beside an edge that is 90 long. And a dimension whose edge has another number now
reads 0.00. So each view of such a sheet says so in its caption, which TechDraw shows and prints.

It is put into the file that was written (design_save.pack), never into the open design. put() and off() undo each other exactly."""

import re

# no-tr: begin (written in the design's file, looked for there)
SIGN = "Not up to date: open this design in Fission 180"
BETWEEN = " | "  # (then what the caption said)
NOTE = "; Fission 180, views with a sign: "  # at the end of the file (design_save.add_note): the names of the views


def on(caption):
    return SIGN + (BETWEEN + caption if caption else "")


def off(caption):
    """The caption without the sign, or None when it has none."""
    if not caption.startswith(SIGN):
        return None
    rest = caption[len(SIGN) :]
    return rest[len(BETWEEN) :] if rest.startswith(BETWEEN) else rest


def views_of(note):
    """The names of the views that get the sign, from the words at the end of a file."""
    return [name for name in note.partition(NOTE)[2].split(";")[0].split(",") if name]


def put(document, names):
    """Document.xml (bytes) with the sign on the views `names`. Raises ValueError when one is not found."""
    at = here = document.find(b"<ObjectData")
    if at < 0:
        raise ValueError("no objects")
    signs = {}
    for name in names:
        begin = b'<Object name="%s"' % name.encode()
        start = document.find(begin, here)  # (views stand there as they were made: a big design is gone through once)
        if start < 0:
            start = document.find(begin, at, here)
        end = document.find(b"</Object>", start)
        found = _CAPTION.search(document, start, end) if 0 <= start < end else None
        if found is None:
            raise ValueError("no caption of %s" % name)
        here = start
        if not found.group(2).startswith(SIGN.encode()):
            signs[found.start(2)] = (SIGN + (BETWEEN if found.group(2) else "")).encode()
    pieces, done = [], 0
    for place in sorted(signs):
        pieces += [document[done:place], signs[place]]
        done = place
    return b"".join([*pieces, document[done:]])


_CAPTION = re.compile(rb'<Property name="Caption"[^>]*>(\s*<String value=")([^"]*)"')
# no-tr: end
