# SPDX-License-Identifier: LGPL-2.1-or-later
"""Undo keeps its fast path (fission180/undo_fast.py) in a design with a drawing whose
balloons, centre marks and leaders follow the design (known issue found 2026-12-17): real
FreeCAD, no window; run by Fission180Tests/unit/test_undo_drawing_freecad.py. Prints "undo
drawing check BAD <what>" for every failed check and "undo drawing check done <n>" at the
end, and "undo drawing check took <what> <seconds>" for the measurements.

The design: "Plate" (80 x 50 x 8 with a 10 mm hole through it) and "Post" (20 x 20 x 30)
standing on it, both components; a Full Assembly drawing (Top view) with a parts list, its
balloons, a centre mark on the hole and a leader on the Post's edge.

Each case is an edit in a transaction (the way a dialog's OK makes it: recomputed inside
it), the drawing brought up to date as the window does after a recompute (drawing.refresh,
outside any transaction: the arrows, the centre mark and the leader move), then Undo:
undo_fast must say no rebuild is needed (settle_without_rebuild), and the drawing put back
by refreshing it must be where it was before the edit. Then Redo the same way.

  1 the Post moved 15 mm (a component's placement: the balloons follow it);
  2 the Post made taller (a body edited: the view is drawn again);
  3 the Plate's hole moved 10 mm (the centre mark follows it).
"""

import time

import FreeCAD as App
import Part

from fission180 import components, doc_epoch, drawing, undo_fast

_count = [0]
V = App.Vector


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "undo drawing check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )


def _took(what, seconds):
    print("undo drawing check took %s %.3f" % (what, seconds), flush=True)


def _box(doc, part, name, x0, y0, x1, y1, height, hole=None):
    body = components.new_body_in(doc, part)
    sketch = body.newObject("Sketcher::SketchObject", name + "Sketch")
    plane = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
    sketch.AttachmentSupport = [(plane, "")]
    sketch.MapMode = "FlatFace"
    pts = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    if hole is not None:
        sketch.addGeometry(Part.Circle(V(hole[0], hole[1], 0), V(0, 0, 1), 5.0))
    pad = body.newObject("PartDesign::Pad", name + "Pad")
    pad.Profile = sketch
    pad.Length = height
    body.Tip = pad
    return body, pad, sketch


def _state(page):
    """What follows the design on the sheet: each balloon's arrow, the centre marks, the
    leaders' anchors (rounded)."""
    from fission180 import drawing_annot

    out = []
    for obj in drawing.annotations(page):
        if obj.TypeId == drawing.BALLOON:
            tip = drawing.balloon_page_points(obj)[0]
            out.append(("balloon", obj.Text, round(tip[0], 4), round(tip[1], 4)))
    for view in drawing.all_views(page):
        for mark in drawing.center_marks(view):
            out.append(("mark", round(mark["c"][0], 4), round(mark["c"][1], 4)))
    for obj in drawing_annot.annotations_of(page):
        anchor = drawing_annot.annotation_data(obj).get("anchor") or {}
        local = anchor.get("local") or [0, 0]
        out.append(("leader", round(local[0], 4), round(local[1], 4)))
    return sorted(out)


def _refresh(doc):
    for page in drawing.all_pages(doc):
        drawing.refresh(page)


def _edit(doc, page, name, change):
    """change() in a transaction recomputed inside it, then the drawing refreshed (outside
    it, as the window does). Returns the sheet's state before and after."""
    before = _state(page)
    doc.openTransaction(name)
    change()
    doc.recompute()
    doc.commitTransaction()
    _refresh(doc)
    after = _state(page)
    return before, after


def _undo_redo(doc, page, name, before, after):
    stats = dict(undo_fast.stats)
    start = time.time()
    doc.undo()
    fast = undo_fast.settle_without_rebuild(doc)
    if not fast:
        doc.recompute()
    _refresh(doc)
    _took("%s undo (%s)" % (name, "fast" if fast else "rebuilt"), time.time() - start)
    _print(fast, "%s: Undo needs no rebuild" % name, undo_fast.stats)
    _print(_state(page) == before, "%s: Undo puts the sheet back" % name, (_state(page), before))
    start = time.time()
    doc.redo()
    fast = undo_fast.settle_without_rebuild(doc)
    if not fast:
        doc.recompute()
    _refresh(doc)
    _took("%s redo (%s)" % (name, "fast" if fast else "rebuilt"), time.time() - start)
    _print(fast, "%s: Redo needs no rebuild" % name, undo_fast.stats)
    _print(_state(page) == after, "%s: Redo brings the edit back" % name, (_state(page), after))
    del stats


def _found_once(doc, page):
    """What an Undo cannot put back is looked for among all objects once, and again when one came or went."""
    asked, real = [], undo_fast._computes_outside_properties
    names = [o.Name for o in doc.Objects]

    def right(when, most):
        asked.clear()
        found = [o.Name for o in undo_fast.stale_dependents(doc, names)]
        now = [o.Name for o in doc.Objects if real(o) and any(dep.Name in names for dep in o.OutListRecursive)]
        _print(found == now and found, "%s: the drawing's views" % when, (found, now))
        _print(len(asked) <= most, "... %d objects asked" % most, len(asked))

    undo_fast._computes_outside_properties = lambda obj: asked.append(obj.Name) or real(obj)
    try:
        right("at first", len(names))
        doc.getObject(names[-1]).Label = "Called so"
        right("a new name", 0)
        view = drawing.add_base_view(page, drawing.design_bodies(doc), 60.0, 60.0, orientation="Front", scale=1.0)
        _print(view.Name in [o.Name for o in undo_fast.stale_dependents(doc, names)], "one more view: it is found")
        doc.recompute()
        right("one more view", 0)
        doc.removeObject(view.Name)
        right("and gone", len(names))
    finally:
        undo_fast._computes_outside_properties = real


def main():
    undo_fast.install()
    doc_epoch.install()
    doc = App.newDocument("UndoDrawing")
    doc.UndoMode = 1
    plate = components.new_component(doc, "Plate")
    _pb, _plate_pad, plate_sketch = _box(doc, plate, "Plate", 0, 0, 80, 50, 8, hole=(15, 25))
    post = components.new_component(doc, "Post")
    _qb, post_pad, _ps = _box(doc, post, "Post", 40, 15, 60, 35, 30)
    doc.recompute()
    page = drawing.create_drawing(
        doc, drawing.design_bodies(doc), contents="Full Assembly", label="Undo"
    )
    view = drawing.add_base_view(
        page, drawing.design_bodies(doc), 150.0, 170.0, orientation="Top", scale=1.0
    )
    doc.recompute()
    drawing.add_parts_list(page, view, (20.0, 120.0))
    circle = [n for n, e in _edges(view) if e.get("kind") == "circle"]
    if circle:
        drawing.add_center_mark(view, circle[0])
    from fission180 import drawing_annot

    edge = _post_edge(view)
    if edge is not None:
        anchor = drawing_annot.make_anchor(view, edge, drawing.edge_info(view, edge)["p1"])
        data = {"kind": "leader", "anchor": anchor, "off": [70.0, 40.0], "lines": ["POST"]}
        drawing_annot.add_annotation(page, data, view)
    doc.recompute()
    _refresh(doc)
    doc.recompute()
    _refresh(doc)
    _print(len(_state(page)) >= 4, "balloons, a centre mark and a leader", _state(page))

    before, after = _edit(
        doc,
        page,
        "Move",
        lambda: setattr(post, "Placement", App.Placement(V(15, 0, 0), App.Rotation())),
    )
    _print(before != after, "1 the Post moved: the sheet follows", (before, after))
    _undo_redo(doc, page, "1 the Post moved", before, after)

    before, after = _edit(doc, page, "Taller", lambda: setattr(post_pad, "Length", 45))
    _undo_redo(doc, page, "2 the Post taller", before, after)

    def move_hole():
        plate_sketch.delGeometry(4)
        plate_sketch.addGeometry(Part.Circle(V(25, 25, 0), V(0, 0, 1), 5.0))

    before, after = _edit(doc, page, "Hole", move_hole)
    _print(before != after, "3 the hole moved: its centre mark follows", (before, after))
    _undo_redo(doc, page, "3 the hole moved", before, after)
    _found_once(doc, page)
    App.closeDocument(doc.Name)
    print("undo drawing check done %d" % _count[0], flush=True)


def _edges(view):
    out = []
    i = 0
    while i < 500:
        name = "Edge%d" % i
        info = drawing.edge_info(view, name)
        if info is None:
            try:
                if view.getEdgeBySelection(name) is None:
                    break
            except Exception:
                break
            i += 1
            continue
        out.append((name, info))
        i += 1
    return out


def _post_edge(view):
    """A straight edge of the Post's outline in the view (the longest line right of x 0)."""
    best = None
    for name, info in _edges(view):
        if info.get("kind") != "line":
            continue
        (x1, y1), (x2, y2) = info["p1"], info["p2"]
        if min(x1, x2) < 1.0:
            continue
        length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        if best is None or length > best[0]:
            best = (length, name)
    return best[1] if best else None


if __name__ == "__main__":
    main()
