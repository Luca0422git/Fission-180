# SPDX-License-Identifier: LGPL-2.1-or-later
"""The lines added to a drawing view (centre marks, threads, hatching, centre lines), found by the name our lists keep.

TechDraw names an added line when it is made, and the view's lists note that name. It is in the file too, but when the file is
opened TechDraw gives each line a new one: the names in the lists fitted nothing any more. After the next change of the design
the old centre marks and hatching stayed on the sheet beside the new ones, and a centre line no longer followed its edges.
(The name of before stands in what TechDraw writes of the line, so each is found again; nothing is written into the design.)"""

import io
import re
import zipfile

EDGES, CENTRE_LINES = "CosmeticEdges", "CenterLines"
ARCS = "Fission180ThreadMarks"  # (the one list with arcs: drawing_holenote.THREAD_TAGS)

_MADE = re.compile(r'<CosmeticTag value="([^"]*)"')
_NAMES = {}  # the names a view's lines have now -> {the name a list has: its name now}


def _names(view, prop):
    """{the name a list of ours has: the name TechDraw has now} of a view's added lines."""
    now = tuple(str(line.Tag) for line in getattr(view, prop, None) or ())
    if not now:
        return {}
    found = _NAMES.get(now)
    if found is None:
        with zipfile.ZipFile(io.BytesIO(bytes(view.dumpPropertyContent(prop)))) as written:
            made = _MADE.findall("".join(written.read(n).decode("utf-8", "replace") for n in written.namelist()))
        if len(made) != len(now):
            made = now
        found = {name: name for name in now}
        found.update((old, name) for old, name in zip(made, now) if old)
        # (an arc is written without its name. A view's thread marks are drawn together, the last ones last)
        nameless = [name for old, name in zip(made, now) if not old]
        if nameless and prop == EDGES:
            missing = [tag for tag in getattr(view, ARCS, None) or () if tag not in found]
            found.update(zip(reversed(missing), reversed(nameless)))
        if len(_NAMES) > 200:
            _NAMES.clear()
        _NAMES[now] = found
    return found


def names_now(view, tags, prop=EDGES):
    """The names TechDraw has now for the lines a list of ours names; None for one that is gone."""
    tags = list(tags or ())
    if not tags:
        return []
    now = {str(line.Tag) for line in getattr(view, prop, None) or ()}
    if now.issuperset(tags):
        return tags
    found = _names(view, prop)
    return [found.get(tag) for tag in tags]


def centre_line(view, tag):
    """TechDraw's centre line that a list of ours names, or None."""
    name = names_now(view, [tag], CENTRE_LINES)[0] if tag else None
    return view.getCenterLine(name) if name else None


def erase(view, tags, prop=EDGES):
    """Take the lines a list names off the view. True when it named any."""
    from . import drawing_drawn

    remove = view.removeCosmeticEdge if prop == EDGES else view.removeCenterLine
    if tags:
        drawing_drawn.taken_off(view)
    for name in names_now(view, [t for t in tags or () if t], prop):
        if name:
            try:
                remove(name)
            except Exception:
                pass  # (the view does not let it go: it is drawn anew with the others)
    return bool(tags)
