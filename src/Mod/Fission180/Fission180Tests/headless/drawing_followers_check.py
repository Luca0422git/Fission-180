# SPDX-License-Identifier: LGPL-2.1-or-later
"""A drawing's parts list and balloons follow the design (known issues fixed 2026-12-17):
real FreeCAD, no window; run by Fission180Tests/unit/test_drawing_followers_freecad.py.
Prints "drawing followers check BAD <what>" for every failed check and "drawing followers
check done <n>" at the end.

The design: "Bracket" (a 20 x 10 x 5 block at x 10..30), "Post" (a 10 x 10 x 30 block at
x 40..50), both components; Bracket mirrored across the YZ plane ("Bracket (Mirror)").

1 Mirrored part numbers: the parts list of a Full Assembly drawing has Bracket, Post and
  Bracket (Mirror), one of each (it had Bracket x2: the mirror counted as its original); a
  second Mirror of the Bracket (across XZ) is the same part: Bracket (Mirror) x2; Part
  Number BRK-100 typed on the Bracket: BRK-100 and BRK-100 (Mirror) x2; one typed on a
  mirror is its own; Properties (properties_ui) shows and stores the mirror's own; Export
  CSV says the same; saved and opened again: the same rows.
2 Balloons follow their parts: a parts list with balloons on a Front view, each arrow on
  its own part (the part under its tip, measured on the geometry, not read back from the
  balloon's own memory) and on one of the view's lines. Then, after each change, every
  arrow is still on its own part's line: the Post moved 15 mm along X; the Bracket made
  12 mm longer (the view is centred again); a component added to the Full Assembly drawing
  (the view takes it in and is centred again). An arrow dragged by hand stays where it was
  dragged and follows its part from there. Saved and opened again: still following.
"""

import csv
import io
import os
import tempfile

import FreeCAD as App
import Part

from fission180 import component_pattern, components, drawing, instances, pattern

_count = [0]
V = App.Vector
NUMBER = "Fission180PartNumber"  # (properties_ui.NUMBER_PROP: typed in Properties)


def _typed(part):
    return (getattr(part, NUMBER, "") or "").strip()


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "drawing followers check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )


def _block(doc, name, container, x0, x1, y1, height):
    body = components.new_body_in(doc, container)
    sketch = body.newObject("Sketcher::SketchObject", name + "Sketch")
    plane = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
    sketch.AttachmentSupport = [(plane, "")]
    sketch.MapMode = "FlatFace"
    pts = [V(x0, 0, 0), V(x1, 0, 0), V(x1, y1, 0), V(x0, y1, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    pad = body.newObject("PartDesign::Pad", name + "Pad")
    pad.Profile = sketch
    pad.Length = height
    body.Tip = pad
    return body, pad, sketch


def _mirror(doc, part, plane_part, role):
    plane = [f for f in plane_part.Origin.OriginFeatures if f.Role == role][0]
    options = pattern.with_defaults(
        {"pattern_type": "components", "objects": [(part, "")], "plane": (plane, "")}
    )
    step = component_pattern.build("mirror", options)
    doc.recompute()
    return component_pattern.copies(step)[0]


def _redraw(sketch, x0, x1, y1):
    """The sketch's rectangle drawn again from x0 to x1 (0 to y1 across)."""
    sketch.deleteAllGeometry()
    pts = [V(x0, 0, 0), V(x1, 0, 0), V(x1, y1, 0), V(x0, y1, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))


def _post_top(view, length):
    """The middle of the highest level line of the view that is `length` long on the
    paper (the Post's top), in page mm from the view's position."""
    found = []
    for edge in view.getVisibleEdges(True):
        box = edge.BoundBox
        if box.YLength < 1e-6 and abs(edge.Length - length) < 1e-3:
            found.append(edge)
    if not found:
        return None
    edge = max(found, key=lambda e: e.BoundBox.YMax)
    mid = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
    return mid.x, mid.y


def _rows(page):
    table = drawing.parts_list_of(page)
    if table is None:
        rows = drawing.parts_rows_for(drawing.base_views(page)[0])
    else:
        drawing.refresh(page)
        rows = drawing.table_rows(table)
    return sorted((str(r["PartNumber"]), int(r["Qty"])) for r in rows)


def _refresh(doc):
    doc.recompute()
    for page in drawing.all_pages(doc):
        drawing.refresh(page)
    doc.recompute()


# -- the arrows, measured on the geometry --------------------------------------------------------
def _balloons(page):
    return [o for o in drawing.annotations(page) if o.TypeId == drawing.BALLOON]


def _row_component(page, balloon):
    """The component label the balloon's parts-list row names (by its bodies)."""
    table = drawing.parts_list_of(page)
    for row in drawing.table_rows(table):
        if str(row["Item"]) == str(balloon.Text):
            body = page.Document.getObject(row["bodies"][0])
            comp = components.component_of(body)
            return comp.Label if comp is not None else body.Label
    return None


def _pointed_at(balloon):
    """The component under the balloon's arrow tip (the part in front, a hair round the
    tip: on an outline the sight line only touches)."""
    view = balloon.SourceView
    tip, _spot = drawing.balloon_page_points(balloon)
    body = drawing.component_near(view, drawing.page_to_local(view, tip), 0.3)
    comp = components.component_of(body) if body is not None else None
    return comp.Label if comp is not None else None


def _off_line(balloon):
    """How far (mm on the paper) the arrow tip is from the nearest line of its view."""
    view = balloon.SourceView
    tip, _spot = drawing.balloon_page_points(balloon)
    x, y = drawing.view_position(view)
    vertex = Part.Vertex(V(tip[0] - x, tip[1] - y, 0))
    best = None
    for edge in view.getVisibleEdges(True):
        d = edge.distToShape(vertex)[0]
        best = d if best is None or d < best else best
    return best


def _arrows_on_parts(page, when):
    bad = []
    for balloon in _balloons(page):
        want = _row_component(page, balloon)
        got = _pointed_at(balloon)
        off = _off_line(balloon)
        if got != want or off is None or off > 0.01:
            bad.append(
                "balloon %s: on %s (its row: %s), %s mm off a line"
                % (balloon.Text, got, want, None if off is None else round(off, 4))
            )
    _print(not bad and _balloons(page), "%s: every arrow on its own part's line" % when, bad)


def _tips(page):
    return {b.Name: drawing.balloon_page_points(b)[0] for b in _balloons(page)}


def main():
    doc = App.newDocument("DrawingFollowers")
    bracket = components.new_component(doc, "Bracket")
    _bb, bracket_pad, bracket_sketch = _block(doc, "Bracket", bracket, 10, 30, 10, 5)
    post = components.new_component(doc, "Post")
    _pb, _post_pad, _ps = _block(doc, "Post", post, 40, 50, 10, 30)
    doc.recompute()

    # 1 mirrored part numbers
    mirror = _mirror(doc, bracket, post, "YZ_Plane")
    _print(instances.is_mirrored(mirror), "the Bracket mirrored", mirror.Label)
    page = drawing.create_drawing(
        doc, drawing.design_bodies(doc), contents="Full Assembly", label="Parts"
    )
    view = drawing.add_base_view(page, drawing.design_bodies(doc), 150.0, 170.0, scale=1.0)
    doc.recompute()
    rows = _rows(page)
    _print(
        rows == [("Bracket", 1), ("Bracket (Mirror)", 1), ("Post", 1)],
        "the mirror is a part number of its own",
        rows,
    )
    second = _mirror(doc, bracket, post, "XZ_Plane")
    _refresh(doc)
    rows = _rows(page)
    _print(
        rows == [("Bracket", 1), ("Bracket (Mirror)", 2), ("Post", 1)],
        "two mirrors of the Bracket: one part number, Qty 2",
        (second.Label, rows),
    )
    bracket.addProperty("App::PropertyString", NUMBER, "Fission180", "", 4)
    setattr(bracket, NUMBER, "BRK-100")
    _refresh(doc)
    rows = _rows(page)
    _print(
        rows == [("BRK-100", 1), ("BRK-100 (Mirror)", 2), ("Post", 1)],
        "a part number typed on the Bracket carries over to its mirrors",
        rows,
    )
    try:
        from fission180 import properties_ui

        subject = properties_ui.subject_of(second)
        _print(subject is second, "Properties of a mirror: the mirror itself", subject.Label)
        shown = properties_ui.general_of(second)["number"]
        _print(shown == "BRK-100 (Mirror)", "Properties shows the mirror's number", shown)
        properties_ui.set_general(second, "number", "BRK-101")
        _print(
            _typed(second) == "BRK-101" and _typed(bracket) == "BRK-100",
            "typed on the mirror: stored on the mirror, the Bracket keeps its own",
            (_typed(second), _typed(bracket)),
        )
        _refresh(doc)
        rows = _rows(page)
        _print(
            rows == [("BRK-100", 1), ("BRK-100 (Mirror)", 1), ("BRK-101", 1), ("Post", 1)],
            "the mirror's own number in the parts list",
            rows,
        )
        properties_ui.set_general(second, "number", "BRK-100 (Mirror)")
        _print(
            _typed(second) == "",
            "its derived number typed again: back to following the Bracket",
            _typed(second),
        )
        properties_ui.set_general(second, "number", "BRK-101")
        subject = properties_ui.subject_of(instances.make_instance(post))
        _print(subject is post, "Properties of an occurrence: still its original", subject.Label)
    except Exception as exc:
        _print(False, "Properties of a mirror", repr(exc))
    _refresh(doc)
    table, _made = drawing.add_parts_list(page, view, (20.0, 120.0), balloons=False)
    from fission180 import drawing_export

    out = tempfile.mkdtemp(prefix="fission180_followers_")
    path = drawing_export.export_csv(table, os.path.join(out, "parts.csv"))
    with open(path, encoding="utf-8-sig") as handle:
        cells = list(csv.reader(io.StringIO(handle.read())))
    numbers = sorted(r[2] for r in cells[1:])
    _print(
        numbers == ["BRK-100", "BRK-100 (Mirror)", "BRK-101", "Post"],
        "Export CSV lists the mirrors' own part numbers",
        numbers,
    )
    rows_before = _rows(page)
    path = os.path.join(out, "followers.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.recompute()
    page = [p for p in drawing.all_pages(doc) if p.Label == "Parts"][0]
    rows = _rows(page)
    _print(rows == rows_before, "saved and opened again: the same rows", (rows, rows_before))
    App.closeDocument(doc.Name)

    # 2 balloons follow their parts
    doc = App.newDocument("BalloonsFollow")
    bracket = components.new_component(doc, "Bracket")
    _bb, bracket_pad, bracket_sketch = _block(doc, "Bracket", bracket, 10, 30, 10, 5)
    post = components.new_component(doc, "Post")
    _pb, _post_pad, _ps = _block(doc, "Post", post, 40, 50, 10, 30)
    doc.recompute()
    page = drawing.create_drawing(
        doc, drawing.design_bodies(doc), contents="Full Assembly", label="Balloons"
    )
    view = drawing.add_base_view(page, drawing.design_bodies(doc), 150.0, 170.0, scale=2.0)
    doc.recompute()
    _table, made = drawing.add_parts_list(page, view, (20.0, 100.0))
    _refresh(doc)
    _print(len(made) == 2, "two balloons", [b.Text for b in made])
    _arrows_on_parts(page, "placed")
    start = _tips(page)

    post.Placement = App.Placement(V(15, 0, 0), App.Rotation())
    _refresh(doc)
    _arrows_on_parts(page, "the Post moved 15 mm")
    tips = _tips(page)
    moved = [n for n in tips if abs(tips[n][0] - start[n][0]) > 1.0]
    _print(len(moved) == 2, "both arrows moved (the view is centred again)", (start, tips))

    _redraw(bracket_sketch, -2, 30, 10)
    _refresh(doc)
    box = bracket_pad.Shape.BoundBox
    _print(abs(box.XMin + 2) < 1e-6, "the Bracket made 12 mm longer", box)
    _arrows_on_parts(page, "the Bracket longer")

    pin = components.new_component(doc, "Pin")
    _block(doc, "Pin", pin, 70, 74, 4, 40)
    _refresh(doc)
    _arrows_on_parts(page, "a Pin added to the Full Assembly drawing")

    # an arrow dragged by hand: stays where it was put, follows from there
    post_balloon = [b for b in _balloons(page) if _row_component(page, b) == "Post"][0]
    tip = drawing.balloon_page_points(post_balloon)[0]
    s = drawing.scale_of(view)
    top = _post_top(view, 10.0 * s)
    post_balloon.OriginX = top[0] / s
    post_balloon.OriginY = top[1] / s
    dragged = drawing.balloon_page_points(post_balloon)[0]
    _refresh(doc)
    now = drawing.balloon_page_points(post_balloon)[0]
    _print(
        abs(now[0] - dragged[0]) < 1e-6 and abs(now[1] - dragged[1]) < 1e-6,
        "an arrow dragged onto the Post's top stays there",
        (tip, dragged, now),
    )
    _print(_pointed_at(post_balloon) == "Post", "it is on the Post", _pointed_at(post_balloon))
    post.Placement = App.Placement(V(15, 0, 5), App.Rotation())
    _refresh(doc)
    now = drawing.balloon_page_points(post_balloon)[0]
    top = _post_top(view, 10.0 * s)
    x, y = drawing.view_position(view)
    _print(
        top is not None
        and abs(now[0] - (x + top[0])) < 1e-3
        and abs(now[1] - (y + top[1])) < 1e-3
        and now[1] > dragged[1] + 1.0,
        "the Post raised 5 mm: the dragged arrow goes up with the middle of its top",
        (dragged, now, top),
    )
    _arrows_on_parts(page, "the Post raised")

    path = os.path.join(tempfile.mkdtemp(prefix="fission180_followers_"), "balloons.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    _refresh(doc)
    page = [p for p in drawing.all_pages(doc) if p.Label == "Balloons"][0]
    _arrows_on_parts(page, "opened again")
    post = [c for c in components.list_components(doc) if c.Label == "Post"][0]
    post.Placement = App.Placement(V(-5, 0, 0), App.Rotation())
    _refresh(doc)
    _arrows_on_parts(page, "opened again, the Post moved")
    App.closeDocument(doc.Name)
    print("drawing followers check done %d" % _count[0], flush=True)


if __name__ == "__main__":
    main()
