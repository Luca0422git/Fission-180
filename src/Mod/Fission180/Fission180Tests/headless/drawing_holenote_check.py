# SPDX-License-Identifier: LGPL-2.1-or-later
"""Hole and Thread Notes in real FreeCAD, no window (known issue fixed 2026-12-18: drawings had
no Hole and Thread Note); run by Fission180Tests/unit/test_drawing_holenote_freecad.py.
Prints "hole note check BAD <what>" for every failed check and "hole note check done <n>" at
the end.

The design: a plate 80 x 50 x 10 in a component "Plate", with
  A  a Single Hole at (20, 15): 6.6 mm, through all;
  B  a Single Hole at (60, 35): 6.6 mm through, counterbored 11 x 6.5;
  C  a From Sketch hole at two points (40, 10) and (40, 40): tapped M6x1, 12 deep, the
     thread 8 deep;
  D  a round pocket (a cut, no Hole step) 8 mm across at (10, 40), 5 deep.
A drawing with a Top view of it at 1:1.

1 A note on each hole's circle says what the hole is: "⌀6.60 THRU"; "⌀6.60 THRU" and
  "⌴ ⌀11.00 ↧ 6.50"; "2x M6x1 - 6H ↧ 8.00" and "⌀5.00 ↧ 12.00" (on the drill's circle and
  on the thread's own: ISO draws a tapped hole's cosmetic thread as a 3/4 circle, ASME as a
  hidden circle); "⌀8.00 ↧ 5.00". A straight edge is refused with the reason.
2 The notes follow the design: A made 9 mm and moved to (25, 20): its note says ⌀9.00 and
  its arrow is on the moved circle; B's counterbore 8 deep; a third point added to C's
  sketch: "3x"; D's pocket 7 deep; the drawing's text in the DXF says the same.
3 Saved and opened again: the notes are there, and still follow (A back to 6.6).
"""

import os
import tempfile

import FreeCAD as App
import Part

from fission180 import components, drawing, drawing_annot, drawing_holenote, hole

_count = [0]
V = App.Vector
DIA, DEPTH, CBORE = "\u2300", "\u21a7", "\u2334"


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "hole note check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )


def _rect(sketch, x0, y0, x1, y1):
    pts = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))


def _on_plane(body, name, z=0.0):
    sketch = body.newObject("Sketcher::SketchObject", name)
    plane = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
    sketch.AttachmentSupport = [(plane, "")]
    sketch.MapMode = "FlatFace"
    sketch.AttachmentOffset = App.Placement(V(0, 0, z), App.Rotation())
    return sketch


def _top_face(feature):
    shape = feature.Shape
    for i, face in enumerate(shape.Faces, start=1):
        if abs(face.CenterOfMass.z - shape.BoundBox.ZMax) < 1e-6 and face.Area > 1000:
            return "Face%d" % i
    return None


def _design(doc):
    plate = components.new_component(doc, "Plate")
    body = components.new_body_in(doc, plate)
    sketch = _on_plane(body, "PlateSketch")
    _rect(sketch, 0, 0, 80, 50)
    pad = body.newObject("PartDesign::Pad", "PlatePad")
    pad.Profile = sketch
    pad.Length = 10
    body.Tip = pad
    doc.recompute()
    top = _top_face(pad)
    a = hole.make_single(body, pad, top, V(20, 15, 10), {"diameter": 6.6, "extent": "all"}, "HoleA")
    doc.recompute()
    b = hole.make_single(
        body,
        a,
        _top_face(a),
        V(60, 35, 10),
        {
            "diameter": 6.6,
            "extent": "all",
            "hole_type": "counterbore",
            "cbore_diameter": 11.0,
            "cbore_depth": 6.5,
        },
        "HoleB",
    )
    doc.recompute()
    points = _on_plane(body, "TapPoints", 10.0)
    points.addGeometry(Part.Point(V(40, 10, 0)))
    points.addGeometry(Part.Point(V(40, 40, 0)))
    doc.recompute()
    c = hole.make_from_sketch(
        body,
        points,
        [],
        {
            "extent": "distance",
            "depth": 12.0,
            "tap_type": "tapped",
            "standard": "iso",
            "size": "6",
            "designation": "M6x1",
            "thread_class": "6H",
            "full_tap": False,
            "tap_depth": 8.0,
        },
        "HoleC",
    )
    doc.recompute()
    circle = _on_plane(body, "PocketSketch", 10.0)
    circle.addGeometry(Part.Circle(V(10, 40, 0), V(0, 0, 1), 4.0))
    pocket = body.newObject("PartDesign::Pocket", "RoundCut")
    pocket.Profile = circle
    pocket.Length = 5
    body.Tip = pocket
    doc.recompute()
    return plate, body, (a, b, c, pocket, points)


def _circle(view, point, radius):
    """The name of the view's circle around the design point `point` with `radius`."""
    u, v = drawing.core.to_view(
        drawing.axes_of(view), drawing.centre_of(view), (point[0], point[1], point[2])
    )
    best = None
    for name, info in drawing_annot.elements(view):
        if info["kind"] not in ("circle", "arc"):
            continue
        c = info["center"]
        d = ((c[0] - u) ** 2 + (c[1] - v) ** 2) ** 0.5 + abs(info["radius"] - radius)
        if d < 1e-3 and (best is None or d < best[0]):
            best = (d, name, info)
    return best


def _note(page, view, point, radius, at):
    found = _circle(view, point, radius)
    if found is None:
        return None, "no circle of radius %g at %s" % (radius, point)
    _d, name, info = found
    c = info["center"]
    anchor = drawing_annot.make_anchor(view, name, (c[0] + radius, c[1] + radius))
    try:
        return drawing_holenote.add_note(page, view, anchor, at), ""
    except drawing.DrawingError as exc:
        return None, str(exc)


def _threads(view, point):
    """[(kind, radius)] of the view's thread marks (not the drill: radius 2.5) around the
    design point."""
    u, v = drawing.core.to_view(
        drawing.axes_of(view), drawing.centre_of(view), (point[0], point[1], point[2])
    )
    out = []
    for _name, info in drawing_annot.elements(view):
        if info["kind"] not in ("circle", "arc") or abs(info["radius"] - 3.0) > 1e-3:
            continue
        c = info["center"]
        if ((c[0] - u) ** 2 + (c[1] - v) ** 2) ** 0.5 < 1e-3:
            out.append((info["kind"], info["radius"]))
    return out


def _text(obj):
    return drawing_annot.describe(obj).split("\n") if obj is not None else None


def _refresh(doc):
    doc.recompute()
    for page in drawing.all_pages(doc):
        drawing.refresh(page)
    doc.recompute()


def _on_circle(obj, view, point, radius):
    """The note's arrow is on the view's circle of the hole at `point`."""
    data = drawing_annot.annotation_data(obj)
    tip = drawing_annot.page_point(view, data.get("anchor"))
    u, v = drawing.core.to_view(
        drawing.axes_of(view), drawing.centre_of(view), (point[0], point[1], point[2])
    )
    centre = drawing.local_to_page(view, (u, v))
    s = drawing.scale_of(view)
    gap = ((tip[0] - centre[0]) ** 2 + (tip[1] - centre[1]) ** 2) ** 0.5 if tip else None
    return gap is not None and abs(gap - radius * s) < 1e-3, (tip, centre, gap)


def main():
    doc = App.newDocument("HoleNotes")
    _plate, body, (a, b, c, pocket, points) = _design(doc)
    bad = [o.Label for o in (a, b, c, pocket) if not o.isValid()]
    _print(not bad, "the holes are built", bad)
    page = drawing.create_drawing(doc, [body], label="Holes")
    view = drawing.add_base_view(page, [body], 150.0, 150.0, orientation="Top", scale=1.0)
    _refresh(doc)

    # 0 the tapped holes' cosmetic threads have a circle of their own (2026-12-18)
    arcs = _threads(view, (40, 10, 10)) + _threads(view, (40, 40, 10))
    _print(
        [kind for kind, _r in arcs] == ["arc", "arc"]
        and all(abs(r - 3.0) < 1e-6 for _k, r in arcs),
        "ISO: each tapped hole's thread is a 3/4 circle of 6 mm",
        arcs,
    )

    # 1 what the notes say
    note_a, why = _note(page, view, (20, 15, 10), 3.3, (110, 200))
    _print(_text(note_a) == [DIA + "6.60 THRU"], "A: simple through", (_text(note_a), why))
    note_b, why = _note(page, view, (60, 35, 10), 5.5, (230, 200))
    want = [DIA + "6.60 THRU", CBORE + " " + DIA + "11.00 " + DEPTH + " 6.50"]
    _print(_text(note_b) == want, "B: counterbore (on its big circle)", (_text(note_b), why))
    want_c = ["2x M6x1 - 6H " + DEPTH + " 8.00", DIA + "5.00 " + DEPTH + " 12.00"]
    note_c, why = _note(page, view, (40, 40, 10), 2.5, (230, 100))
    _print(_text(note_c) == want_c, "C: tapped, two holes (on the drill)", (_text(note_c), why))
    note_t, why = _note(page, view, (40, 10, 10), 3.0, (230, 80))
    _print(_text(note_t) == want_c, "C: on the thread's own circle", (_text(note_t), why))
    note_d, why = _note(page, view, (10, 40, 10), 4.0, (80, 200))
    want_d = [DIA + "8.00 " + DEPTH + " 5.00"]
    _print(_text(note_d) == want_d, "D: a round cut", (_text(note_d), why))
    line = [n for n, i in drawing_annot.elements(view) if i["kind"] == "line"][0]
    anchor = drawing_annot.make_anchor(view, line, (0.0, 0.0))
    try:
        drawing_holenote.add_note(page, view, anchor, (100, 100))
        refused = ""
    except drawing.DrawingError as exc:
        refused = str(exc)
    _print("no hole" in refused, "a straight edge is refused with the reason", refused)

    # 2 the notes follow the design
    a.Diameter = 9.0
    hole.move_to(a, (25.0, 20.0))
    b.HoleCutDepth = 8.0
    points.addGeometry(Part.Point(V(40, 25, 0)))
    pocket.Length = 7
    _refresh(doc)
    _print(_text(note_a) == [DIA + "9.00 THRU"], "A made 9 mm: its note says so", _text(note_a))
    ok, detail = _on_circle(note_a, view, (25, 20, 10), 4.5)
    _print(ok, "A moved: the arrow is on its new circle", detail)
    want = [DIA + "6.60 THRU", CBORE + " " + DIA + "11.00 " + DEPTH + " 8.00"]
    _print(_text(note_b) == want, "B's counterbore 8 deep", _text(note_b))
    _print(_text(note_c)[0].startswith("3x M6x1"), "a third point in C's sketch: 3x", _text(note_c))
    want_d = [DIA + "8.00 " + DEPTH + " 7.00"]
    _print(_text(note_d) == want_d, "D's pocket 7 deep", _text(note_d))
    folder = tempfile.mkdtemp(prefix="fission180_holenotes_")
    dxf = os.path.join(folder, "holes.dxf")
    drawing.export_dxf(page, dxf)
    with open(dxf, encoding="utf-8", errors="replace") as handle:
        text = handle.read()
    _print(
        "9.00 THRU" in text and "M6x1 - 6H" in text and "11.00" in text,
        "the DXF has the notes' text",
        [t for t in ("9.00 THRU", "M6x1 - 6H", "11.00") if t not in text],
    )
    spoken = " ".join(p[4] for p in drawing_annot.prims_of(note_a, spoken=True) if p[0] == "text")
    _print(DIA + "9.00" in spoken, "the PDF's searchable text has the symbol", spoken)

    from fission180 import drawing_sheets

    drawing_sheets.set_sheet_settings(page, standard="ASME")
    _refresh(doc)
    arcs = _threads(view, (40, 10, 10))
    _print(
        [kind for kind, _r in arcs] == ["circle"],
        "ASME: the thread is a whole (hidden) circle",
        arcs,
    )
    ok, detail = _on_circle(note_t, view, (40, 10, 10), 3.0)
    _print(ok, "the note on the thread stays on it", detail)

    # 3 saved and opened again
    path = os.path.join(folder, "holes.FCStd")
    names = (note_a.Name, a.Name)
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    _refresh(doc)
    note_a, a = (doc.getObject(n) for n in names)
    _print(_text(note_a) == [DIA + "9.00 THRU"], "reopened: the note is there", _text(note_a))
    a.Diameter = 6.6
    _refresh(doc)
    _print(_text(note_a) == [DIA + "6.60 THRU"], "reopened: it still follows", _text(note_a))
    App.closeDocument(doc.Name)
    print("hole note check done %d" % _count[0], flush=True)


if __name__ == "__main__":
    main()
