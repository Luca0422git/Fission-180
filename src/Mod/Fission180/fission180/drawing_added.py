# SPDX-License-Identifier: LGPL-2.1-or-later
"""The lines added to a drawing view (centre marks, threads, hatching, centre lines), found by the name our lists keep.

TechDraw names an added line when it is made, and the view's lists note that name. It is in the file too, but when the file is
opened TechDraw gives each line a new one: the names in the lists fitted nothing any more. After the next change of the design
the old centre marks and hatching stayed on the sheet beside the new ones, and a centre line no longer followed its edges.
(The name of before stands in what TechDraw writes of the line, so each is found again; nothing is written into the design.)

Designs that were opened, changed and saved by a version that did not know this (until 0.1.0-beta.7.0.5) have the old lines in
the file. They go at the first change of such a view (_left_behind), where they are surely ours: out of the file, in none of the
view's lists, and either lying exactly on a line that a list has, or drawn as only Fission 180 draws and lying as it lays them (_as_ours).
Those that nothing tells from a line somebody drew (an axis, an edge extension, a trail, a thread from the side) stay."""


import io
import re
import zipfile

import FreeCAD as App

from . import change_log, log

EDGES, CENTRE_LINES = "CosmeticEdges", "CenterLines"
ARCS = "Fission180ThreadMarks"  # (the one list with arcs: drawing_holenote.THREAD_TAGS)

MARK, HATCH, OUTLINE = (4, 0.18), (1, 0.13), (1, 0.7)  # (line style, mm)
THREADS = ((1, 0.18), (2, 0.18))
NEAR = 2e-3  # mm: TechDraw keeps the ends in more digits than the lists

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
    there = [_as_drawn(lines[name], name) for name in listed]
    rest = {name: _as_drawn(lines[name], name) for name in new - listed}
    gone = {name for name, drawn in rest.items() if drawn in there}
    if _only_ours():
        gone |= _as_ours(view, rest, there)
    _KEPT.update(new - gone)
    if gone:
        log("%s: %d old centre marks, hatching or thread lines go (saved beside the new ones before)" % (view.Label, len(gone)))
        if not view.Document.HasPendingTransaction:  # (else the undo step has them)
            _GONE.setdefault((view.Document.Name, view.Name), []).append((view.Document.UndoCount, [rest[name] for name in gone]))
    return sorted(gone)


def _only_ours():
    """TechDraw's own lines cannot be as thin as ours: they are in its line groups 0.25 and 0.35 mm."""
    group = App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw")
    return group.GetGroup("Decorations").GetInt("LineGroup", 3) >= 2 and not group.GetGroup("Files").GetString("LineGroupFile", "")


def _as_drawn(line, name=""):
    """(its style, its width, its ends, (centre, radius) of a round one) of an added line."""
    look = line.Format
    ends = tuple(sorted((round(p.x, 4) + 0.0, round(p.y, 4) + 0.0) for p in (line.Start, line.End)))
    try:
        up = -1.0 if _BEFORE.get(name) == "" else 1.0  # (TechDraw tells an arc's centre upside down once it is out of a file)
        ring = (round(line.Center.x, 4) + 0.0, round(up * line.Center.y, 4) + 0.0), round(float(line.Radius), 4)
        ends = ()
    except Exception:
        ring = ()  # (a straight line)
    return int(look["style"]), round(float(look["weight"]), 3), ends, ring


def _as_ours(view, rest, there):
    """Which of the lines `rest` ({name: _as_drawn}) lie as Fission 180 lays them: a centre mark's two lines, a pattern's circle
    round one, a thread's circle round one or round a circle of the view, hatching at our angles and distances, and beside
    such hatching the closed outline of a part the section leaves whole."""
    from . import drawing

    has, found = set(view.PropertiesList), set()
    centres = set()
    if has & {"Fission180AutoTags", "Fission180CenterMarks", "Fission180MarkPatterns", "Fission180CarriedLines"}:
        crossing = {}
        for name, drawn in [*rest.items(), *((None, drawn) for drawn in there)]:
            if drawn[:2] == MARK and drawn[2]:
                (ax, ay), (bx, by) = drawn[2]
                flat = abs(by - ay) < NEAR
                if flat or abs(bx - ax) < NEAR:
                    at = round((ax + bx) / 2.0, 2) + 0.0, round((ay + by) / 2.0, 2) + 0.0, round(abs(bx - ax) + abs(by - ay), 2)
                    crossing.setdefault(at, ([], []))[flat].append(name)
        for at, (up, across) in crossing.items():
            if up and across:
                centres.add(at[:2])
                found.update(name for name in up + across if name)
        found.update(name for name, drawn in rest.items() if drawn[:2] == MARK and drawn[3] and _round(drawn[3][0]) in centres)
    if ARCS in has:
        circles = [(_round(centre), radius) for centre, radius in drawing.circles_of(view)]
        for name, drawn in rest.items():
            if drawn[:2] in THREADS and drawn[3]:
                (at, radius) = drawn[3]
                if _round(at) in centres or any(_round(at) == c and abs(radius - r) > NEAR for c, r in circles):
                    found.add(name)
    if has & {"Fission180CutTags", "Fission180BreakoutTags"}:
        hatching = _hatching({name: drawn[2] for name, drawn in rest.items() if drawn[:2] == HATCH and drawn[2]}, drawing.scale_of(view) or 1.0)
        found |= hatching
        if hatching:
            outlines = {name: drawn[2] for name, drawn in rest.items() if drawn[:2] == OUTLINE and drawn[2]}
            met = [end for ends in outlines.values() for end in ends]
            found.update(name for name, ends in outlines.items() if all(met.count(end) > 1 for end in ends))
    return found


def _round(point):
    return round(point[0], 2) + 0.0, round(point[1], 2) + 0.0


def _hatching(lines, scale):
    """The names of those of `lines` ({name: its ends}) that have others beside them at one of the hatchings' angles and distances."""
    import math

    from . import drawing, drawing_cut

    found = set()
    for angle, spacing in dict.fromkeys((*drawing_cut.STYLES, (45.0, drawing.HATCH_SPACING))):
        across, step = (-math.sin(math.radians(angle)), math.cos(math.radians(angle))), spacing / scale
        rows = []  # [(how far from the origin's line, [names])], those of one family together
        for name, ends in lines.items():
            one, other = (x * across[0] + y * across[1] for x, y in ends)
            if abs(one - other) > NEAR:
                continue
            for family in rows:
                off = (one - family[0][0]) / step
                if abs(off - round(off)) * step < NEAR:
                    family.append((one, name))
                    break
            else:
                rows.append([(one, name)])
        for family in rows:
            if len({round(at, 2) for at, _name in family}) > 1:
                found.update(name for _at, name in family)
    return found


_GONE = {}  # (document, view) -> [(its undo steps then, the lines (_as_drawn) that went)]


def undone(doc):
    """An Undo of the change that took old lines off brings them back, like all else the change did."""
    from . import drawing

    for key in [key for key in _GONE if key[0] == doc.Name]:
        view = doc.getObject(key[1])
        back = [lines for steps, lines in _GONE[key] if steps > doc.UndoCount]
        _GONE[key] = [entry for entry in _GONE[key] if entry[0] <= doc.UndoCount]
        for style, width, ends, ring in (drawn for lines in back if view is not None for drawn in lines):
            if ring:
                (x, y), radius = ring
                if style == 1:  # (a thread: three quarters of a circle)
                    drawing.cosmetic(style, view.makeCosmeticCircleArc, App.Vector(x, y, 0), radius, 90.0, 360.0, style, width)
                else:
                    drawing.cosmetic(style, view.makeCosmeticCircle, App.Vector(x, y, 0), radius, style, width)
            else:
                drawing.cosmetic_line(view, App.Vector(*ends[0], 0), App.Vector(*ends[1], 0), style, width)


class _Held:
    def forget(self, doc_name=None, names=None):
        for key in [k for k in _GONE if doc_name in (None, k[0]) and (names is None or k[1] in names)]:
            del _GONE[key]


change_log._KEEPERS.append(_Held())
