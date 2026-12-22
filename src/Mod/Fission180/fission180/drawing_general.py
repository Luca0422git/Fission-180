# SPDX-License-Identifier: LGPL-2.1-or-later
"""What holds for a whole sheet where nothing else is written: the general tolerance and the
surface finish, as a note over the title block (no Qt).

    GENERAL TOLERANCES ISO 2768-mK
    SURFACE FINISH Ra 3.2 UNLESS STATED

It is an ordinary text note: a person moves, edits and deletes it like any other. Fission 180 fills
in no values of its own: which tolerance a part needs is the person's to say.
"""

from . import drawing
from . import drawing_core as core

KEYS = ("general_tolerance", "surface_finish")
MARK = "Fission180GeneralNote"
HEADS = {"general_tolerance": "GENERAL TOLERANCES ", "surface_finish": "SURFACE FINISH "}
TAIL = " UNLESS STATED"  # (after the surface finish)


def line_of(key, value):
    return HEADS[key] + value + (TAIL if key == "surface_finish" else "")


def values_in(lines):
    """({key: value}, [the other lines]) of a note's text, as a person may have edited it."""
    values, other = dict.fromkeys(KEYS, ""), []
    for line in lines:
        key = next((k for k in KEYS if line.startswith(HEADS[k]) and not values[k]), None)
        if key is None:
            other.append(line)
            continue
        value = line[len(HEADS[key]) :]
        if key == "surface_finish" and value.endswith(TAIL):
            value = value[: -len(TAIL)]
        values[key] = value.strip()
    return values, other


def note_of(page):
    for obj in drawing.annotations(page):
        if obj.TypeId == drawing.ANNOTATION and MARK in obj.PropertiesList:
            return obj
    return None


def read(page):
    """{"general_tolerance", "surface_finish"} of a sheet's note ("": not given)."""
    note = note_of(page)
    return values_in(list(note.Text) if note is not None else [])[0]


def write(page, values):
    """Give a sheet's general tolerance and / or surface finish; "" takes one away, and the note
    with its last line. The note, or None."""
    note = note_of(page)
    now, other = values_in(list(note.Text) if note is not None else [])
    now.update({k: " ".join(str(v).split()) for k, v in values.items() if k in KEYS})
    text = [line_of(k, now[k]) for k in KEYS if now[k]] + [t for t in other if t.strip()]
    if not text:
        if note is not None:
            drawing.delete_objects(page.Document, [note])
        return None
    if note is None:
        note = drawing.add_text(page, text, (0.0, 0.0))
        note.X, note.Y = _place(page, note)
        note.Label = "General Notes"
        drawing._add(note, "App::PropertyBool", MARK, True)
    else:
        wide = _wide(note)  # (its left edge stays where it is)
        note.Text = text
        note.X = drawing._value(note.X) + (_wide(note) - wide) / 2.0
    return note


def _wide(note):
    size = drawing._value(note.TextSize)
    return max(drawing.text_width(line, size) for line in note.Text)


def _place(page, note):
    """The middle of the note: on the title block, from its left edge; the nearest free paper
    when something stands there."""
    from . import drawing_check, drawing_tools
    from .ai import drawing_core_ai

    standard, sheet = drawing.standard_of(page), drawing.sheet_of(page)
    frame = core.frame_rect(standard, sheet)
    size = drawing._value(note.TextSize)
    wide, high = _wide(note) + 2.0, size * drawing.NOTE_LINE * len(note.Text) + 1.0
    if drawing._get(page, "Fission180TitleBlock", False):
        block = core.title_block_rect(standard, sheet, drawing.layout_of(page))
    else:
        block = (frame[2] - wide - 3.0, frame[1], frame[2], frame[1])
    x = min(block[0] + 2.0 + wide / 2.0, frame[2] - 3.0 - wide / 2.0)
    first = (x, block[3] + 3.0 + high / 2.0)
    blocked = drawing_tools.taken(page) + drawing_check.note_rects(page, (note.Name,))
    area = (frame[0] + 3.0, frame[1] + 3.0, frame[2] - 3.0, frame[3] - 3.0)
    mine = (first[0] - wide / 2.0, first[1] - high / 2.0)
    mine += (first[0] + wide / 2.0, first[1] + high / 2.0)
    if not any(drawing_core_ai.overlaps(mine, b, 1.0) for b in blocked):
        return first
    spot = drawing_core_ai.free_spot(area, blocked, (wide, high), first, margin=2.0)
    return spot or first


def carry(page, new):
    """A sheet added to a drawing gets the note its first sheet has."""
    values = {k: v for k, v in read(page).items() if v}
    return write(new, values) if values and note_of(new) is None else None
