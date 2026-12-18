# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawings bug hunt, round 2 (2026-12-18), in real FreeCAD without a window; run by
Fission180Tests/unit/test_drawing_hunt2_freecad.py. Prints "drawing hunt2 check BAD <what>"
for every failed check and "drawing hunt2 check done <n>" at the end.

1 A detail view in the DXF: its boundary circle is the asked size (8 at 1:1 is 8), and its
  lines stop there; the cut's rim is no element of the view (a centre mark of 8.08 was put
  on it, a dimension measured it). TechDraw cuts 1% beyond the circle (and hides that rim under the white
  matting on the sheet): the DXF had the rim, 8.08, and no circle of 8.
2 The DXF header gives the drawing's extents and the sheet ($EXTMIN / $EXTMAX / $LIMMIN /
  $LIMMAX) and, in a comment, its units; FreeCAD's own DXF importer still reads it.
3 Scale and style of a projected view set on itself: the views made from it follow, its
  parent does not, and a later change of the parent's leaves it (Fusion's overrides). A
  broken view's scale is its original's too: the views projected from that follow.
4 An empty text note is refused with the reason (the dialog asks for text; the API made an
  invisible note).
5 A centre line (Centerline) stays between its edges after a design change (TechDraw keeps
  the edges' names, and a change renumbers them), reaches 3 mm past them like the centre
  marks, and is a centre line in the DXF; an edge extension is written once in the DXF.
6 Auxiliary view: square to a slanted edge it shows the slanted face's true size, lined up
  with its parent; it follows the parent's scale and moves, a design change, save and
  reopen; deleting the parent takes it along. The AI's add_drawing_view makes one too.
"""

import math
import os
import tempfile

import FreeCAD as App

from Fission180Tests.gui import drawing_fixtures as fx
from fission180 import drawing, drawing_annot, drawing_core

V = App.Vector
_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "drawing hunt2 check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )


def _dxf_text(page):
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_hunt2_"), "hunt2.dxf")
    drawing.export_dxf(page, path)
    with open(path, encoding="utf-8", errors="replace") as handle:
        return path, handle.read()


def _header(text):
    lines = [line.strip() for line in text.splitlines()]
    pairs = []
    for i in range(0, len(lines) - 1, 2):
        try:
            pairs.append((int(lines[i]), lines[i + 1]))
        except ValueError:
            continue
    found, name, inside = {}, None, False
    for code, value in pairs:
        if (code, value) == (2, "HEADER"):
            inside = True
        elif inside and (code, value) == (0, "ENDSEC"):
            break
        elif inside and code == 9:
            name = value
            found[name] = []
        elif inside and name:
            found[name].append(float(value) if code in (10, 20, 30) else value)
    return found


def _lengths(view):
    """The lengths of a view's lines at 1:1 (TechDraw gives them scaled)."""
    s = drawing.scale_of(view) or 1.0
    return sorted(round(e.Length / s, 3) for e in view.getVisibleEdges(True))


def check_detail(doc, page, view):
    detail = drawing.add_detail(view, (-12.0, -10.0), 8.0, (300.0, 170.0), scale=1.0)
    doc.recompute()
    _path, text = _dxf_text(page)
    ents = drawing_core.read_dxf_entities(text)
    cx, cy = drawing.view_position(detail)
    near = []
    for kind, codes in ents:
        if kind not in ("CIRCLE", "ARC", "LINE"):
            continue
        x, y = float(codes[10][0]), float(codes[20][0])
        if math.hypot(x - cx, y - cy) < 12.0:
            near.append((kind, codes))
    circles = [
        round(float(c[40][0]), 4)
        for k, c in near
        if k == "CIRCLE"
        and math.hypot(float(c[10][0]) - cx, float(c[20][0]) - cy) < 1e-6
    ]
    rims = [
        round(float(c[40][0]), 4)
        for k, c in near
        if k in ("CIRCLE", "ARC") and abs(float(c[40][0]) - 8.08) < 1e-3
    ]
    _print(circles == [8.0], "the detail's boundary circle is the asked 8 mm", circles)
    _print(not rims, "no rim 1% beyond it (8.08)", rims)
    far = []
    for kind, codes in near:
        points = [(float(codes[10][0]), float(codes[20][0]))]
        if kind == "LINE":
            points.append((float(codes[11][0]), float(codes[21][0])))
        elif kind == "ARC":
            r = float(codes[40][0])
            for a in (float(codes[50][0]), float(codes[51][0])):
                points.append(
                    (points[0][0] + r * math.cos(math.radians(a)),
                     points[0][1] + r * math.sin(math.radians(a)))
                )
            points = points[1:]
        else:
            continue
        far += [round(math.hypot(x - cx, y - cy), 4) for x, y in points]
    _print(
        far and max(far) <= 8.0 + 1e-4,
        "the detail's lines stop at its boundary",
        sorted(far)[-3:],
    )
    rims = [
        (name, round(info["radius"], 4))
        for name, info in drawing_annot.elements(detail)
        if info["kind"] in ("circle", "arc") and abs(info["radius"] - 8.08) < 1e-3
    ]
    rims += [c for c in drawing.circles_of(detail) if abs(c[1] - 8.08) < 1e-3]
    _print(
        not rims,
        "the cut's rim (8.08, under the matting) is no line to click, dimension or centre-mark",
        rims,
    )
    # (made and deleted at once: without a window TechDraw cut it a second time in a thread,
    # and deleting it while that ran ended FreeCAD)
    fresh = drawing.add_detail(view, (-20.0, -10.0), 8.0, (300.0, 100.0), scale=1.0)
    doc.recompute()
    drawing.delete_objects(doc, [detail, fresh])
    doc.recompute()
    _print(not [o for o in doc.Objects if o.TypeId == drawing.DETAIL],
           "detail views deleted right after they are made: FreeCAD carries on")


def check_header(page):
    path, text = _dxf_text(page)
    header = _header(text)
    ents = drawing_core.read_dxf_entities(text)
    xs, ys = [], []
    for kind, codes in ents:
        if kind == "LINE":
            xs += [float(codes[10][0]), float(codes[11][0])]
            ys += [float(codes[20][0]), float(codes[21][0])]
    w, h = drawing_core.sheet_size(drawing.standard_of(page), drawing.sheet_of(page))
    ext_min, ext_max = header.get("$EXTMIN", []), header.get("$EXTMAX", [])
    _print(
        len(ext_min) == 3 and len(ext_max) == 3
        and ext_min[0] <= min(xs) + 1e-6 and ext_min[1] <= min(ys) + 1e-6
        and ext_max[0] >= max(xs) - 1e-6 and ext_max[1] >= max(ys) - 1e-6
        and 0.0 <= ext_min[0] and ext_max[0] <= w and ext_max[1] <= h,
        "the header's extents hold the drawing, on the sheet",
        (ext_min, ext_max, (min(xs), min(ys), max(xs), max(ys))),
    )
    _print(
        header.get("$LIMMIN") == [0.0, 0.0] and header.get("$LIMMAX") == [w, h],
        "the header's limits are the sheet",
        (header.get("$LIMMIN"), header.get("$LIMMAX"), (w, h)),
    )
    _print(
        "millimetres" in text.split("SECTION", 1)[0] and "$MEASUREMENT" not in header,
        "the units are said in a comment (R12 has no variable for them)",
        text[:200],
    )
    try:
        import Import

        other = App.newDocument("Hunt2Dxf")
        Import.readDXF(path, other.Name)
        other.recompute()
        count = len(other.Objects)
        App.closeDocument(other.Name)
    except Exception as exc:
        count = "failed: %s" % exc
    _print(isinstance(count, int) and count > 50, "FreeCAD's DXF importer reads it", count)


def check_scale(doc, page, body):
    base = drawing.add_base_view(page, [body], 100.0, 100.0, orientation="Front", scale=1.0)
    top = drawing.add_projected(base, "Top", 100.0, 160.0)
    side = drawing.add_projected(base, "Right", 180.0, 100.0)
    iso = drawing.add_projected(top, "FrontTopRight", 180.0, 160.0)
    doc.recompute()
    drawing.set_scale(top, 2.0)  # (the Edit View dialog's Scale)
    _print(
        (top.Scale, iso.Scale, base.Scale, side.Scale) == (2.0, 2.0, 1.0, 1.0),
        "a projected view's scale: the view made from it follows, its parent does not",
        (top.Scale, iso.Scale, base.Scale, side.Scale),
    )
    drawing.set_scale(base, 0.5)
    _print(
        (base.Scale, side.Scale, top.Scale, iso.Scale) == (0.5, 0.5, 2.0, 2.0),
        "the parent's new scale leaves the projected view's own (Fusion: an override stays)",
        (base.Scale, side.Scale, top.Scale, iso.Scale),
    )
    drawing.set_view_style(side, "Visible and Hidden Edges")
    drawing.set_view_style(base, "Visible Edges")
    _print(
        side.HardHidden and drawing.style_of(side) == "Visible and Hidden Edges",
        "and so does a style set on the projected view",
        drawing.style_of(side),
    )
    broken = drawing.add_break(base, (-20.0, 0.0), (20.0, 0.0))
    doc.recompute()
    drawing.set_scale(broken, 0.25)
    _print(
        (broken.Scale, base.Scale, side.Scale) == (0.25, 0.25, 0.25),
        "a broken view's scale is its original's: the views projected from that follow",
        (broken.Scale, base.Scale, side.Scale),
    )
    drawing.delete_objects(doc, [broken])
    drawing.delete_objects(doc, [base])
    doc.recompute()


def check_centerline(doc, page, body):
    """A centre line between a hole's two sides (Front view, hidden lines) follows the hole
    after a design change, reaches 3 mm past them, is a centre line in the DXF; an edge
    extension is written once."""
    top = drawing.add_base_view(page, [body], 120.0, 230.0, orientation="Top", scale=1.0)
    doc.recompute()
    front = drawing.add_projected(top, "Bottom", 120.0, 160.0)
    front.HardHidden = True
    doc.recompute()
    sides = {
        round(info["p1"][0], 3): name
        for name, info in drawing_annot.elements(front)
        if info["kind"] == "line" and abs(info["p1"][0] - info["p2"][0]) < 1e-6
    }
    drawing.add_centerline(front, sides[-25.0], sides[-15.0])
    lines = [(n, i) for n, i in drawing_annot.elements(top) if i["kind"] == "line"]
    top_edge = [n for n, i in lines if abs(i["p1"][1] - 25) < 1e-6 and abs(i["p2"][1] - 25) < 1e-6]
    right_edge = [n for n, i in lines if abs(i["p1"][0] - 40) < 1e-6 and abs(i["p2"][0] - 40) < 1e-6]
    drawing.add_edge_extension(top, top_edge[0], right_edge[0])
    doc.recompute()

    def axis():
        found = []
        for e in front.getVisibleEdges(True):
            p, q = e.Vertexes[0].Point, e.Vertexes[-1].Point
            if abs(p.x - q.x) < 1e-6 and abs(p.x) < 30 and abs(abs(p.y - q.y) - 10) > 0.5:
                found.append((round(p.x, 3), round(min(p.y, q.y), 3), round(max(p.y, q.y), 3)))
        return found

    _print(axis() == [(-20.0, -8.0, 8.0)], "a centre line on hole 1's axis, 3 mm past it", axis())
    _path, text = _dxf_text(page)
    ents = drawing_core.read_dxf_entities(text)
    fx0, fy0 = drawing.view_position(front)
    on_axis = [
        c[8][0]
        for k, c in ents
        if k == "LINE"
        and abs(float(c[10][0]) - (fx0 - 20.0)) < 1e-3
        and abs(float(c[11][0]) - (fx0 - 20.0)) < 1e-3
    ]
    _print(on_axis == ["CENTER"], "in the DXF it is one centre line (it was a solid VISIBLE one)", on_axis)
    tx0, ty0 = drawing.view_position(top)
    ext = [
        c[8][0]
        for k, c in ents
        if k == "LINE"
        and sorted(
            [(round(float(c[10][0]), 3), round(float(c[20][0]), 3)),
             (round(float(c[11][0]), 3), round(float(c[21][0]), 3))]
        ) == [(round(tx0 + 32.0, 3), round(ty0 + 25.0, 3)), (round(tx0 + 40.0, 3), round(ty0 + 25.0, 3))]
    ]
    _print(len(ext) == 1, "an edge extension's line is written once (it was twice)", ext)
    # a dashed cosmetic circle (a hidden thread's, drawing_holenote) and a dash-dot cosmetic
    # line (a centre mark pattern's, drawing_tools): on HIDDEN and CENTER
    top.makeCosmeticCircle(V(0.0, 0.0, 0), 3.0, drawing.LINE_DASHED, 0.13)
    top.makeCosmeticLine(V(-10.0, 20.0, 0), V(10.0, 20.0, 0), drawing.LINE_DASHDOT, 0.18)
    doc.recompute()
    _path, text = _dxf_text(page)
    ents = drawing_core.read_dxf_entities(text)
    circle = [
        c[8][0]
        for k, c in ents
        if k == "CIRCLE"
        and abs(float(c[10][0]) - tx0) < 1e-3
        and abs(float(c[20][0]) - ty0) < 1e-3
        and abs(float(c[40][0]) - 3.0) < 1e-3
    ]
    dashdot = [
        c[8][0]
        for k, c in ents
        if k == "LINE"
        and abs(float(c[20][0]) - (ty0 + 20.0)) < 1e-3
        and abs(float(c[21][0]) - (ty0 + 20.0)) < 1e-3
    ]
    _print(
        circle == ["HIDDEN"] and dashdot == ["CENTER"],
        "dashed and dash-dot cosmetic lines are on HIDDEN and CENTER (they were solid VISIBLE)",
        (circle, dashdot),
    )
    doc.getObject("Hole1").Placement.Base = V(24.0, 15.0, 0)
    doc.getObject("Box").Height = 12.0
    doc.recompute()
    drawing.refresh(page)
    doc.recompute()
    _print(
        axis() == [(-16.0, -9.0, 7.0)],
        "the design changed: it is on the hole's axis again (it went between two other edges)",
        axis(),
    )
    drawing.delete_objects(doc, [top])
    doc.getObject("Hole1").Placement.Base = V(20.0, 15.0, 0)
    doc.getObject("Box").Height = 10.0
    doc.recompute()


def check_text(doc, page):
    before = len(doc.Objects)
    refused = []
    for lines in ([""], [" ", ""], []):
        try:
            drawing.add_text(page, lines, (60.0, 60.0))
        except drawing.DrawingError as exc:
            refused.append(str(exc))
    _print(
        len(refused) == 3 and all("Type some text" in r for r in refused),
        "an empty text note is refused with the reason",
        refused,
    )
    _print(len(doc.Objects) == before, "and nothing is left behind", len(doc.Objects) - before)
    note = drawing.add_text(page, ["NOTE 1"], (60.0, 60.0))
    _print(list(note.Text) == ["NOTE 1"], "a note with text is made", list(note.Text))
    drawing.delete_objects(doc, [note])


def check_auxiliary(doc, page, body, chamfer, folder):
    view = drawing.add_base_view(page, [body], 120.0, 180.0, orientation="Top", scale=1.0)
    doc.recompute()
    slanted = [
        info
        for _name, info in drawing_annot.elements(view)
        if info["kind"] == "line"
        and abs(info["p1"][0] - info["p2"][0]) > 1
        and abs(info["p1"][1] - info["p2"][1]) > 1
    ]
    if not _print_ok(len(slanted) >= 1, "the Top view shows the chamfer's slanted edge", slanted):
        return
    p1, p2 = slanted[0]["p1"], slanted[0]["p2"]
    mid = ((p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0)
    aux = drawing.add_auxiliary(
        view, p1, p2, drawing.local_to_page(view, (mid[0] + 30.0, mid[1] + 30.0))
    )
    doc.recompute()
    lengths = _lengths(aux)
    _print(
        "Invalid" not in aux.State and 28.284 in lengths and 8.0 in lengths,
        "the auxiliary view shows the slanted face's true size (28.28 x 8)",
        (aux.State, lengths),
    )
    _print(drawing.is_auxiliary(aux) and not drawing.is_isometric(aux),
           "it is an auxiliary view, a true view (it can be dimensioned)", aux.Direction)

    def along(v, page_point, t):
        return page_point[0] * t[0] + page_point[1] * t[1]

    t = (p2[0] - p1[0], p2[1] - p1[1])
    length = math.hypot(*t)
    t = (t[0] / length, t[1] / length)

    def lined_up():
        x, y = drawing.view_position(aux)
        parent_ends = sorted(
            round(along(view, drawing.local_to_page(view, p), t), 3) for p in (p1, p2)
        )
        aux_points = {
            round(along(aux, (x + p.Point.x, y + p.Point.y), t), 3)
            for e in aux.getVisibleEdges(True)
            for p in e.Vertexes
        }
        return all(any(abs(a - b) < 2e-3 for b in aux_points) for a in parent_ends), (
            parent_ends,
            sorted(aux_points),
        )

    ok, detail = lined_up()
    _print(ok, "it is lined up with its parent square to the edge", detail)
    drawing.set_scale(view, 0.5)
    view.X = 140.0
    doc.recompute()
    drawing.keep_aligned(page)
    doc.recompute()
    ok, detail = lined_up()
    _print(aux.Scale == 0.5 and ok, "it follows its parent's scale and moves", (aux.Scale, detail))
    chamfer.Size = 25.0
    doc.recompute()
    drawing.keep_aligned(page)
    doc.recompute()
    lengths = _lengths(aux)
    _print(35.355 in lengths, "a design change: the face is 35.36 now (25 mm chamfer)", lengths)
    path = os.path.join(folder, "aux.FCStd")
    doc.saveAs(path)
    name = doc.Name
    App.closeDocument(name)
    doc = App.openDocument(path)
    doc.recompute()
    aux = [o for o in doc.Objects if drawing.is_auxiliary(o)]
    _print(
        len(aux) == 1 and 35.355 in _lengths(aux[0]) and drawing.parent_of(aux[0]) is not None,
        "saved and reopened, it is still there, with its parent",
        [o.Label for o in aux],
    )
    if aux:
        parent = drawing.parent_of(aux[0])
        drawing.delete_objects(doc, [parent])
        doc.recompute()
        left = [o.Label for o in doc.Objects if drawing.is_auxiliary(o)]
        _print(not left, "deleting its parent takes it along", left)
    return doc


def check_ai_auxiliary():
    """The AI's add_drawing_view kind auxiliary: the view on the side the slanted face
    faces, clear of its parent; a line of more than two points is refused."""
    from fission180.ai import headless

    doc = App.newDocument("DrawingHunt2Ai")
    App.setActiveDocument(doc.Name)
    wedge, _chamfer = fx.wedge(doc)
    page = drawing.create_drawing(doc, [wedge], label="AiAux")
    view = drawing.add_base_view(page, [wedge], 120.0, 180.0, orientation="Top", scale=1.0)
    doc.recompute()
    host = headless.HeadlessHost()
    answer = headless.call(
        "add_drawing_view",
        {"kind": "auxiliary", "parent": view.Name, "line": [[35, 0], [15, 20]]},
        host,
    )
    aux = [o for o in doc.Objects if drawing.is_auxiliary(o)]
    ok = not answer["is_error"] and len(aux) == 1
    if ok:
        a, b = drawing.view_rect(view), drawing.view_rect(aux[0])
        apart = b[0] > a[2] or b[1] > a[3]
        outward = drawing.view_position(aux[0])[0] > drawing.view_position(view)[0]
        ok = apart and outward and 28.284 in _lengths(aux[0])
    _print(ok, "the AI adds an auxiliary view, beside the slanted face, clear of its parent",
           (answer["text"][:200], [drawing.view_rect(o) for o in aux]))
    answer = headless.call(
        "add_drawing_view",
        {"kind": "auxiliary", "parent": view.Name, "line": [[35, 0], [15, 20], [0, 0]]},
        host,
    )
    _print(answer["is_error"] and "straight edge" in answer["text"],
           "a line of three points is refused", answer["text"][:200])
    App.closeDocument(doc.Name)


def _print_ok(ok, what, detail=""):
    _print(ok, what, detail)
    return ok


def main():
    folder = tempfile.mkdtemp(prefix="fission180_hunt2_")
    doc = App.newDocument("DrawingHunt2")
    body = fx.plate(doc)
    doc.recompute()
    page = drawing.create_drawing(doc, [body], label="Hunt2")
    view = drawing.add_base_view(page, [body], 150.0, 170.0, orientation="Top", scale=1.0)
    doc.recompute()
    for step in (
        lambda: check_detail(doc, page, view),
        lambda: check_header(page),
        lambda: check_text(doc, page),
    ):
        try:
            step()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "a check ran through", exc)
    drawing.delete_objects(doc, [view])
    doc.recompute()
    try:
        check_centerline(doc, page, body)
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "the centre line checks ran through", exc)
    try:
        check_scale(doc, page, body)
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "the scale checks ran through", exc)
    App.closeDocument(doc.Name)
    doc = App.newDocument("DrawingHunt2Aux")
    wedge, chamfer = fx.wedge(doc)
    page = drawing.create_drawing(doc, [wedge], label="Aux")
    try:
        doc = check_auxiliary(doc, page, wedge, chamfer, folder) or doc
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "the auxiliary view checks ran through", exc)
    try:
        check_ai_auxiliary()
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "the AI auxiliary view checks ran through", exc)
    print("drawing hunt2 check done %d" % _count[0], flush=True)
