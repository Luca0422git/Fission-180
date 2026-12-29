# SPDX-License-Identifier: LGPL-2.1-or-later
"""A drawing in a file that was opened follows the design like one that was never closed (drawing_added.py), in real FreeCAD
without a window: run by Fission180Tests/unit/test_drawing_opened_freecad.py. Prints "opened ok|BAD <what>", last
"opened done <n> checks, <m> bad".

TechDraw gives the lines added to a view (centre marks, threads, hatching, centre lines) new names when the file is opened: the
next change of the design left the old ones on the sheet beside the new ones, and a centre line stood still."""

import os
import tempfile

import FreeCAD as App
import Part

from fission180 import drawing, drawing_added, drawing_holenote

V = App.Vector
HOLE, WIDE = [4.0, 6.0, 5.0], [40.0, 44.0, 40.0]  # (as drawn, after the first change, after the second)
_count, _bad = [0], [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    _bad[0] += not ok
    print("\nopened %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _shapes(i):
    plate = Part.makeBox(WIDE[i], 30, 6).cut(Part.makeCylinder(HOLE[i], 6, V(12, 15, 0)))
    plate = plate.cut(Part.makeCylinder(2 + 0.1 * i, 6, V(30 - i, 15, 0))).cut(Part.makeCylinder(1.5 + 0.1 * i, 6, V(30 - i, 25, 0)))
    return {"Plate": plate, "Cover": Part.makeBox(WIDE[i], 30, 4, V(0, 0, -4))}


def _threads(view):
    """A cosmetic thread round the big hole, as wide as the hole makes it (after the second change the hole is as wide as the first thread)."""
    if drawing.is_section(view):
        return []
    hole = max(e.Curve.Radius for e in view.Source[0].Shape.Edges if hasattr(e.Curve, "Radius"))
    box = view.Source[0].Shape.BoundBox
    return [(12.0 - box.Center.x, 0.0, hole + 1.0, True)]


def _straight(view):
    """The names of the two long edges across the view."""
    rows = [(e.BoundBox, "Edge%d" % i) for i, e in enumerate(view.getVisibleEdges(False)) if drawing.cosmetic_of(view, "Edge%d" % i) is None]
    flat = sorted((b.YMin, n) for b, n in rows if b.YLength < 1e-6 and b.XLength > 30)
    return flat[0][1], flat[-1][1]


def _round(view):
    edges = enumerate(view.getVisibleEdges(False))
    return [("Edge%d" % i, e.Curve.Radius) for i, e in edges if type(e.Curve).__name__ == "Circle" and drawing.cosmetic_of(view, "Edge%d" % i) is None]


def _design():
    doc = App.newDocument("Opened")
    bodies = []
    for name, shape in _shapes(0).items():
        body = doc.addObject("PartDesign::Body", name)
        base = body.newObject("PartDesign::Feature", name + "Base")
        base.Shape = shape
        body.Tip = base
        bodies.append(body)
    doc.recompute()
    page = drawing.create_drawing(doc, bodies, label="Sheet")
    top = drawing.add_base_view(page, bodies, 100, 180, orientation="Top", scale=1.0)
    doc.recompute()
    for name in [n for n, r in _round(top) if r < 3]:
        drawing.add_center_mark(top, name)
    drawing.set_auto_marks(top, {"holes": True, "cuts": True})
    drawing.add_centerline(top, *_straight(top))
    drawing.add_section(top, (-30.0, 0.0), (30.0, 0.0), (0.0, -80.0), (100.0, 100.0))
    _drawn(doc, page)
    return doc, page


def _drawn(doc, page):
    for _ in range(2):
        doc.recompute()
        drawing.refresh(page)
    drawing.wait_for_detail_cuts()


def _change(doc, page, i):
    for name, shape in _shapes(i).items():
        doc.getObject(name + "Base").Shape = shape
    _drawn(doc, page)


def _picture(page):
    got = {}
    for view in drawing.all_views(page):
        boxes = [e.BoundBox for e in view.getVisibleEdges(False)]
        lines = sorted(tuple(round(c, 3) + 0.0 for c in (b.XMin, b.YMin, b.XMax, b.YMax)) for b in boxes)
        got[view.Label] = (len(view.CosmeticEdges), len(view.CenterLines), lines)
    return got


def _unlike(one, other):
    return [(k, one[k][:2], other[k][:2], sorted(set(one[k][2]) ^ set(other[k][2]))[:6]) for k in one if one[k] != other[k]]


def _drawn_by_hand(view):
    """Lines somebody drew with TechDraw's own tools, most of them in its line group of 0.25 mm: as thin as ours."""
    hole = V(12 - WIDE[1] / 2, 0, 0)
    drawn = [(V(-9, 3, 0), V(7, 12, 0), 4, 0.5), (V(-9, 2, 0), V(7, 11, 0), 1, 0.18), (V(-9, 1, 0), V(7, 10, 0), 2, 0.18)]
    drawn += [(hole - V(8, 0, 0), hole + V(8, 0, 0), 4, 0.18), (V(1, 1.3, 0), V(3, 3.3, 0), 1, 0.13), (V(-9, -9, 0), V(9, -9, 0), 1, 0.7)]
    return [_place(view.getCosmeticEdge(view.makeCosmeticLine(*line))) for line in drawn]


def _saved_with_doubled_lines(path, again, third):
    """A design that a version until 0.1.0-beta.7.0.5 opened, changed and saved: it found no line again by its name."""
    doc = App.openDocument(path)
    page = drawing.all_pages(doc)[0]
    found, drawing_added.names_now = drawing_added.names_now, lambda view, tags, prop=drawing_added.EDGES: list(tags or ())
    try:
        _change(doc, page, 1)
        own = {view.Label: _drawn_by_hand(view) for view in drawing.all_views(page)}
    finally:
        drawing_added.names_now = found
    many = {v.Label: len(v.CosmeticEdges) for v in drawing.all_views(page)}
    places = {v.Label: {str(_place(line)) for line in v.CosmeticEdges} for v in drawing.all_views(page)}
    doc.saveAs(again)
    App.closeDocument(doc.Name)
    right = {label: row[0] + len(own[label]) for label, row in third.items()}
    groups = App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations")
    for fine in (True, False):
        if fine:
            groups.SetInt("LineGroup", 0)
        try:
            doc = App.openDocument(again)
            page = drawing.all_pages(doc)[0]
            doc.UndoMode = 1
            doc.openTransaction("Change")
            for name, shape in _shapes(2).items():
                doc.getObject(name + "Base").Shape = shape
            doc.recompute()
            doc.commitTransaction()
            _drawn(doc, page)
        finally:
            groups.RemInt("LineGroup")
        got = {v.Label: len(v.CosmeticEdges) for v in drawing.all_views(page)}
        there = {v.Label: [_place(line) for line in v.CosmeticEdges] for v in drawing.all_views(page)}
        _print(all(one in there[label] for label in own for one in own[label]), "lines that somebody drew stay (%s)" % ("a fine group" if fine else "ours"), (own, there))
        if fine:
            _print(all(got[label] > right[label] for label in right), "TechDraw set to lines as thin as ours: the old ones stay", (many, got, right))
        else:
            _print(got == right, "saved with the old lines beside the new ones: they go at the next change", (many, got, right))
            doc.undo()
            _drawn(doc, page)
            back = {v.Label: {str(_place(line)) for line in v.CosmeticEdges} for v in drawing.all_views(page)}
            wrong = [(label, sorted(places[label] ^ back[label])) for label in places if places[label] != back[label]]
            _print(not wrong, "Undo of that change brings them back", wrong)
        App.closeDocument(doc.Name)


def _place(line):
    return sorted((round(p.x, 3), round(p.y, 3)) for p in (line.Start, line.End))


def main():
    whole, drawing_holenote.thread_circles = drawing_holenote.thread_circles, _threads
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-opened-"), "opened.FCStd")
    again = path.replace("opened.", "again.")
    try:
        doc, page = _design()
        first = _picture(page)
        kinds = [len(v.CosmeticEdges) for v in drawing.all_views(page)] + [len(v.CenterLines) for v in drawing.all_views(page)]
        _print(len(kinds) == 4 and kinds[0] >= 5 and kinds[1] > 5 and kinds[2] == 1, "marks, a thread, hatching and a centre line", kinds)
        doc.saveAs(path)
        _change(doc, page, 1)
        changed = _picture(page)
        _change(doc, page, 2)
        third = _picture(page)
        _print(first != changed != third, "the changes show on the sheet")
        many = [[p["Base View"][0] for p in (first, changed, third)], [p["Base View"][1] for p in (first, changed, third)]]
        _print(many == [[11] * 3, [1] * 3], "the marks of three holes (two by hand too) and a thread each time, also with the hole where the first thread was", many)
        App.closeDocument(doc.Name)

        doc = App.openDocument(path)
        page = doc.getObject("Drawing") or drawing.all_pages(doc)[0]
        wrong = _unlike(first, _picture(page))
        _print(not wrong, "opened: the sheet of before", wrong)
        for view in drawing.all_views(page):
            for name in ("Fission180AutoTags", drawing_holenote.THREAD_TAGS, "Fission180CutTags"):
                tags = list(drawing._get(view, name, []) or [])
                now = drawing_added.names_now(view, tags)
                _print(None not in now and len(set(now)) == len(tags), "%s of %s: each line is found" % (name, view.Label), (tags, now))
        marks = [mark["tags"] for v in drawing.all_views(page) for mark in drawing.center_marks(v)]
        _print(len(marks) == 2, "two centre marks made by hand", marks)
        line = next(row for v in drawing.all_views(page) for row in drawing.centerlines_of(v))
        top = next(v for v in drawing.all_views(page) if drawing.centerlines_of(v))
        _print(drawing_added.centre_line(top, line["tag"]) is not None, "the centre line is found")
        _change(doc, page, 1)
        wrong = _unlike(changed, _picture(page))
        _print(not wrong, "opened and changed: the sheet of a design that was never closed", wrong)
        doc.saveAs(again)
        App.closeDocument(doc.Name)

        doc = App.openDocument(again)
        page = drawing.all_pages(doc)[0]
        _change(doc, page, 2)
        wrong = _unlike(third, _picture(page))
        _print(not wrong, "saved, opened and changed once more: the same", wrong)
        App.closeDocument(doc.Name)
        _saved_with_doubled_lines(path, again, third)
    finally:
        drawing_holenote.thread_circles = whole
    print("\nopened done %d checks, %d bad" % (_count[0], _bad[0]), flush=True)
