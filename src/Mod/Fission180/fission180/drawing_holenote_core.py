# SPDX-License-Identifier: LGPL-2.1-or-later
"""Hole and Thread Notes on a drawing (Fusion: TEXT > Hole and Thread Note): the note's
lines worked out from what is known about a hole or a thread, and drawn as plain shapes.
Pure Python (no FreeCAD, no Qt), unit tested (Fission180Tests/unit/test_drawing_holenote.py).
drawing_holenote.py finds the hole behind a circle of a view; drawing_annot.py keeps the
note on the sheet (kind "holenote") and brings it up to date when the hole changes.

What a note says (the usual drafting notation, ASME Y14.5 / ISO 129 symbols):

    simple hole             4X ⌀6.60 THRU            ⌀5.00 ↧ 10.00
    counterbore             ⌀6.60 THRU               (second line) ⌴ ⌀11.00 ↧ 6.50
    countersink             ⌀6.60 THRU               (second line) ⌵ ⌀12.00 X 90°
    tapped hole             M6x1 - 6H ↧ 8.00         (second line) ⌀5.00 ↧ 10.00
                            M6x1 - 6H THRU           (a thread the whole way through)
    thread on a shaft       M8x1.25 - 6g             M8x1.25 - 6g ↧ 12.00 (not the whole face)
    a left-hand thread      ... LH

"4X" is the number of holes the same Hole step made (ISO drawings: "4x"). The symbols are
drawn from lines (as drawing_annot_core draws its GD&T symbols), so they look the same on
every computer and in the DXF; their characters (⌀ ↧ ⌴ ⌵) are the note's searchable text.

A hole is described by a dict ("info"):

    {"count": 4, "diameter": 6.6, "through": True, "depth": None,
     "hole_type": "simple" | "counterbore" | "countersink",
     "cbore_diameter", "cbore_depth", "csink_diameter", "csink_angle",
     "thread": None | {"designation": "M6x1", "class": "6H", "depth": 8.0 (None: as deep as
                       the hole, or the whole face), "left": False, "internal": True}}
"""

from . import drawing_annot_core as ac

DIA = "\u2300"  # ⌀
DEPTH = "\u21a7"  # ↧ (depth / deep)
CBORE = "\u2334"  # ⌴ (counterbore / spotface)
CSINK = "\u2335"  # ⌵ (countersink)
CHARS = {"dia": DIA, "depth": DEPTH, "cbore": CBORE, "csink": CSINK}


def default_format(value):
    return "%.2f" % value


def count_text(count, standard="ISO"):
    """ "4X " (ASME) or "4x " (ISO) for more than one hole, "" for one."""
    if not count or count < 2:
        return ""
    return "%d%s " % (count, "X" if standard == "ASME" else "x")


def _extent(runs, through, depth, fmt):
    if through:
        runs.append(("t", " THRU"))
    elif depth is not None and depth > 0:
        runs.append(("t", " "))
        runs.append(("depth",))
        runs.append(("t", " " + fmt(depth)))


def note_lines(info, fmt=default_format, standard="ISO"):
    """The note's lines, each a list of runs: ("t", text) or a symbol ("dia",), ("depth",),
    ("cbore",), ("csink",)."""
    lines = []
    count = count_text(info.get("count", 1), standard)
    thread = info.get("thread")
    if thread:
        first = [("t", count + _thread_text(thread))]
        if thread.get("internal", True):
            thread_through = info.get("through") and thread.get("depth") is None
            _extent(first, thread_through, thread.get("depth"), fmt)
        elif thread.get("depth") is not None:
            _extent(first, False, thread.get("depth"), fmt)
        lines.append(first)
        if not thread.get("internal", True) or not info.get("diameter"):
            return lines
        drill = [("dia",), ("t", fmt(info["diameter"]))]
        _extent(drill, info.get("through"), info.get("depth"), fmt)
        lines.append(drill)
    else:
        first = []
        if count:
            first.append(("t", count))
        first += [("dia",), ("t", fmt(info.get("diameter", 0.0)))]
        _extent(first, info.get("through"), info.get("depth"), fmt)
        lines.append(first)
    kind = info.get("hole_type", "simple")
    if kind == "counterbore" and info.get("cbore_diameter"):
        line = [("cbore",), ("t", " "), ("dia",), ("t", fmt(info["cbore_diameter"]))]
        _extent(line, False, info.get("cbore_depth"), fmt)
        lines.append(line)
    elif kind == "countersink" and info.get("csink_diameter"):
        angle = info.get("csink_angle") or 90.0
        line = [("csink",), ("t", " "), ("dia",), ("t", fmt(info["csink_diameter"]))]
        line.append(("t", " X %s\u00b0" % ("%g" % round(angle, 2))))
        lines.append(line)
    return [_joined(runs) for runs in lines]


def _joined(runs):
    """Texts next to each other as one ("6.60" and " THRU": one text in the DXF too)."""
    out = []
    for run in runs:
        if run[0] == "t" and out and out[-1][0] == "t":
            out[-1] = ("t", out[-1][1] + run[1])
        else:
            out.append(run)
    return out


def _thread_text(thread):
    text = str(thread.get("designation") or "")
    cls = str(thread.get("class") or "")
    if cls:
        text += " - " + cls
    if thread.get("left"):
        text += " LH"
    return text


def plain(lines):
    """The note as text, with the symbols' characters ("4x ⌀6.60 THRU")."""
    out = []
    for runs in lines:
        out.append("".join(CHARS.get(r[0], "") if r[0] != "t" else r[1] for r in runs))
    return out


# ------------------------------------------------------------------ drawing it
SYMBOL_W = 1.0  # a symbol's width, as a share of the text height


def _symbol(kind, x, cy, s):
    """A drawn symbol whose box starts at x, centred on cy (height s)."""
    if kind == "dia":
        return ac.diameter_symbol(x + s * 0.5, cy, s)
    h = s * 0.7
    w = ac.LINE
    if kind == "depth":  # a down arrow to a bar
        mx = x + s * 0.5
        top, bottom = cy + h / 2.0, cy - h / 2.0
        return [
            ("line", mx, top, mx, bottom, w),
            ("line", mx - s * 0.25, bottom + s * 0.25, mx, bottom, w),
            ("line", mx + s * 0.25, bottom + s * 0.25, mx, bottom, w),
            ("line", mx - s * 0.32, bottom, mx + s * 0.32, bottom, w),
        ]
    if kind == "cbore":  # an open-topped box
        x0, x1 = x + s * 0.12, x + s * 0.88
        top, bottom = cy + h / 2.0, cy - h / 2.0
        return [
            ("line", x0, top, x0, bottom, w),
            ("line", x0, bottom, x1, bottom, w),
            ("line", x1, bottom, x1, top, w),
        ]
    if kind == "csink":  # a V
        top, bottom = cy + h / 2.0, cy - h / 2.0
        mx = x + s * 0.5
        return [
            ("line", x + s * 0.1, top, mx, bottom, w),
            ("line", mx, bottom, x + s * 0.9, top, w),
        ]
    return []


def runs_width(runs, s=ac.TEXT):
    width = 0.0
    for run in runs:
        width += s * SYMBOL_W if run[0] != "t" else ac.text_width(run[1], s)
    return width


def draw_line(runs, x, cy, s=ac.TEXT, spoken=False):
    """One line of the note from x (its left end), its middle at cy. spoken=True: the
    symbols also as their characters, joined to the text after them (a PDF's searchable
    text: "⌀6.60")."""
    out = []
    pending = ""
    start = None
    for run in runs:
        if run[0] == "t":
            if spoken and pending:
                out.append(("text", start, cy - s * 0.35, s, pending + run[1], "start", 0.0))
                pending = ""
            else:
                out.append(("text", x, cy - s * 0.35, s, run[1], "start", 0.0))
            x += ac.text_width(run[1], s)
        else:
            out += _symbol(run[0], x, cy, s)
            if pending == "":
                start = x
            pending += CHARS.get(run[0], "")
            x += s * SYMBOL_W
    if spoken and pending:
        out.append(("text", start, cy - s * 0.35, s, pending, "start", 0.0))
    return out


def note(anchor, place, lines, s=ac.TEXT, spoken=False):
    """The note on the sheet: an arrow on the hole's edge (`anchor`), a line to `place`, a
    short landing and the lines beside it (left of it when placed left of the hole)."""
    lines = lines or [[("t", "")]]
    right = place[0] >= anchor[0]
    landing = 3.0 if right else -3.0
    end = (place[0] + landing, place[1])
    out = [("line", anchor[0], anchor[1], place[0], place[1], ac.LINE)]
    out.append(("line", place[0], place[1], end[0], end[1], ac.LINE))
    out.append(ac.arrow(anchor, (anchor[0] - place[0], anchor[1] - place[1])))
    for i, runs in enumerate(lines):
        cy = end[1] - i * s * 1.5
        width = runs_width(runs, s)
        x = end[0] + 1.0 if right else end[0] - 1.0 - width
        out += draw_line(runs, x, cy, s, spoken)
    return out
