# SPDX-License-Identifier: LGPL-2.1-or-later
"""The lines added to a drawing view (centre marks, threads, hatching, centre lines), found by the name our lists keep.

TechDraw names an added line when it is made, and the view's lists note that name. It is in the file too, but when the file is
opened TechDraw gives each line a new one: the names in the lists fitted nothing any more. After the next change of the design
the old centre marks and hatching stayed on the sheet beside the new ones, and a centre line no longer followed its edges.
(The name of before stands in what TechDraw writes of the line, so each is found again; nothing is written into the design.)

Designs that were opened, changed and saved by a version that did not know this (until 0.1.0-beta.7.0.5) have the old lines in
the file. They go at the first change of such a view (_left_behind): a line in a style that only Fission 180 draws in, or lying on
one that a list names, and in none of the view's lists."""

import io
import re
import zipfile

from . import log

EDGES, CENTRE_LINES = "CosmeticEdges", "CenterLines"
ARCS = "Fission180ThreadMarks"  # (the one list with arcs: drawing_holenote.THREAD_TAGS)

# (line style, mm) of centre marks, patterns and automatic centre lines; dashed threads and trails; thin threads; hatching and edge
# extensions. TechDraw's own tools draw 0.35 mm and wider.
OURS = {(4, 0.18), (2, 0.18), (1, 0.18), (1, 0.13)}
OURS_TOO = {(1, 0.7), (1, 0.35)}  # the parts a section leaves whole, a thread's outside: only where one of the others is left too

_NAME = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_MADE = re.compile(r'<CosmeticTag value="([^"]*)"')
_BEFORE = {}  # the name of a line now -> its name in the file ("" of an arc, which is written without)
_KEPT = set()  # the names of lines out of a file that were looked at and stay


def _now(view, prop):
    return [str(line.Tag) for line in getattr(view, prop, None) or ()]


def _read(view, prop, now):
    """Which name each of the view's lines has in the file."""
    with zipfile.ZipFile(io.BytesIO(bytes(view.dumpPropertyContent(prop)))) as written:
        made = _MADE.findall("".join(written.read(n).decode("utf-8", "replace") for n in written.namelist()))
    if len(_BEFORE) > 100000:
        _BEFORE.clear()
    _BEFORE.update(zip(now, made if len(made) == len(now) else now))


def names_now(view, tags, prop=EDGES):
    """The names TechDraw has now for the lines a list of ours names; None for one that is gone."""
    tags = list(tags or ())
    now = _now(view, prop) if tags else []
    if set(now).issuperset(tags):
        return tags
    found = _by_list(view, prop, now)
    if any(tag not in found for tag in tags) and any(name not in _BEFORE for name in now):
        _read(view, prop, now)
        found = _by_list(view, prop, now)
    return [found.get(tag) for tag in tags]


def _by_list(view, prop, now):
    """{the name a list of ours has: the name TechDraw has now}."""
    found = {_BEFORE[name]: name for name in now if _BEFORE.get(name)}
    found.update((name, name) for name in now)
    # (a view's thread marks are drawn together, the last ones last)
    nameless = [name for name in now if _BEFORE.get(name) == ""]
    if nameless and prop == EDGES:
        missing = [tag for tag in getattr(view, ARCS, None) or () if tag not in found]
        found.update(zip(reversed(missing), reversed(nameless)))
    return found


def centre_line(view, tag):
    """TechDraw's centre line that a list of ours names, or None."""
    name = names_now(view, [tag], CENTRE_LINES)[0] if tag else None
    return view.getCenterLine(name) if name else None


def erase(view, tags, prop=EDGES):
    """Take the lines a list names off the view. True when it named any."""
    from . import drawing_drawn

    remove = view.removeCosmeticEdge if prop == EDGES else view.removeCenterLine
    tags = [t for t in tags or () if t]
    names = names_now(view, tags, prop)
    if tags:
        drawing_drawn.taken_off(view)
        if prop == EDGES and names != tags:  # (the design was opened)
            try:
                names = names + _left_behind(view)
            except Exception as exc:
                log("old lines of %s: %s" % (view.Label, exc))
    for name in names:
        if name:
            try:
                remove(name)
            except Exception:
                pass  # (the view does not let it go: it is drawn anew with the others)
    return bool(tags)


def _left_behind(view):
    """The names of the lines Fission 180 added to a view, before the file was written, that none of its lists has."""
    now = _now(view, EDGES)
    new = {name for name in now if _BEFORE.get(name, name) != name and name not in _KEPT}
    if not new:
        return []
    lines = dict(zip(now, view.CosmeticEdges))
    texts = [getattr(view, p) for p in view.PropertiesList if p.startswith("Fission180")]
    listed = {tag for text in texts for tag in _NAME.findall(text if isinstance(text, str) else repr(text))}
    listed = {name for name in names_now(view, sorted(listed)) if name}
    there = {_as_drawn(lines[name]) for name in listed}
    rest = {name: _as_drawn(lines[name]) for name in new - listed}
    ours = OURS | OURS_TOO if any(drawn[:2] in OURS for drawn in rest.values()) else OURS
    gone = [name for name, drawn in rest.items() if drawn[:2] in ours or drawn in there]
    _KEPT.update(new.difference(gone))
    return gone


def _as_drawn(line):
    """(its style, its width, where it lies) of an added line."""
    style, width = line.Format["style"], line.Format["weight"]
    ends = [(round(p.x, 4) + 0.0, round(p.y, 4) + 0.0) for p in (line.Start, line.End)]
    try:
        round_one = (round(float(line.Radius), 4), round(line.Center.x, 4) + 0.0, round(line.Center.y, 4) + 0.0)
    except Exception:
        round_one = ()  # (a straight line)
    return (int(style), round(float(width), 3), tuple(sorted(ends)), round_one)
