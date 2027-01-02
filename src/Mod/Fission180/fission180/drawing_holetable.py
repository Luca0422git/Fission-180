# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Hole Table (TABLES > Hole Table): every hole a view shows end on, with a tag on
the view beside it (A1, A2 for one size, B1 for the next), and a table of the tags with
each hole's X and Y from an origin picked on the view and what the hole is (the Hole and
Thread Note's words: "⌀6.60 THRU", "M6x1 - 6H ↧ 8.00 ⌀5.00 ↧ 12.00"). No Qt.

    table   TechDraw symbol (Fission180Type "HoleTable"): Fission180View (the view),
            Fission180Origin (JSON: an anchor on the view, drawing_annot.make_anchor),
            Fission180Corner (its top left corner on the sheet), Fission180Rows (JSON)
    tags    a drawing_annot annotation of kind "holetags" linked to the table: the tags'
            texts beside their holes, on the view

The table follows the design (drawing.refresh): holes added, moved, resized or taken away
change its rows and tags; the origin follows its corner of the part. Export CSV, Move,
Delete, the DXF (layer TABLE) and the PDF's searchable text take it like the parts list.
"""

import json
import math

from . import drawing, drawing_settings, log
from . import drawing_core as core
from .i18n import tr

TYPE = "HoleTable"
COLUMNS = core.HOLE_COLUMNS
TAG_SIZE = 2.5  # mm on the paper: a tag's text


class HoleTableError(drawing.DrawingError):
    pass


def tables_of(page):
    return [o for o in drawing.annotations(page) if drawing.kind(o) == TYPE]


def view_of(table):
    view = drawing._get(table, "Fission180View", None)
    return view if drawing.alive(view) else None


def origin_of(table):
    try:
        return json.loads(drawing._get(table, "Fission180Origin", "") or "{}")
    except ValueError:
        return {}


def rows_of(table):
    try:
        return json.loads(table.Fission180Rows)
    except Exception:
        return []


def layout_of(table):
    """(layout, top left corner) of a hole table on its sheet (page mm)."""
    layout = core.table_layout(
        rows_of(table), columns=COLUMNS, text=drawing_settings.table_text(table)
    )
    corner = list(drawing._get(table, "Fission180Corner", []) or [0.0, 0.0])[:2]
    return layout, (corner[0], corner[1])


def rect_of(table):
    layout, (x0, top) = layout_of(table)
    return x0, top - layout["height"], x0 + layout["width"], top


# ------------------------------------------------------------------ the holes of a view
def holes_of(view, elems=None):
    """[(u, v, radius, size)] of the holes `view` shows end on, one per hole (a counterbore's
    two circles are one hole), in the view's own unscaled coordinates."""
    from . import drawing_annot, drawing_holenote
    from . import drawing_holenote_core as hc

    elems = elems if elems is not None else drawing_annot.elements(view)
    middle = drawing.centre_of(view)
    fmt, standard = drawing_holenote._fmt_for(view)
    found = []
    for _name, info in elems:
        if info.get("kind") != "circle":
            continue
        c, r = info["center"], info["radius"]
        known = [h for h in found if math.hypot(h[0] - c[0], h[1] - c[1]) < 1e-3]
        if known:
            if r > known[0][2]:  # (its outer circle: the tag stood on the counterbore's)
                found[found.index(known[0])] = (known[0][0], known[0][1], r, known[0][3])
            continue
        hole, _ident = drawing_holenote.find(view, c, r, middle)
        if hole is None:
            continue
        lines = hc.note_lines(dict(hole, count=1), fmt, standard)
        found.append((c[0], c[1], r, "  ".join(hc.plain(lines))))
    return found


def corner_anchor(view, point, reach=None, elems=None):
    """An origin on the corner of the view's outline nearest `point` (unscaled view
    coordinates; within `reach`, None: any): the vertex there, or, where the corner is rounded
    or bevelled, the sharp corner its upright and its level edge would make. A person measures
    from there, and a click on it was a loose point that did not follow the part. None when
    the outline has no such edges."""
    from . import drawing_annot

    elems = elems if elems is not None else drawing_annot.elements(view)
    lines = [(n, i) for n, i in elems if i.get("kind") == "line"]
    xs = [p[0] for _n, i in lines for p in (i["p1"], i["p2"])]
    ys = [p[1] for _n, i in lines for p in (i["p1"], i["p2"])]
    for _n, i in elems:
        if i.get("kind") in ("circle", "arc"):  # (an arc's box is at most this)
            c, r = i["center"], i["radius"]
            if i["kind"] == "circle":
                xs += [c[0] - r, c[0] + r]
                ys += [c[1] - r, c[1] + r]
    if not xs:
        return None
    x = min((min(xs), max(xs)), key=lambda v: abs(v - point[0]))
    y = min((min(ys), max(ys)), key=lambda v: abs(v - point[1]))
    if reach is not None and math.hypot(x - point[0], y - point[1]) > reach:
        return None
    for name, info in elems:
        if info.get("kind") == "vertex":
            p = info["point"]
            if math.hypot(p[0] - x, p[1] - y) < 1e-3:
                return drawing_annot.make_anchor(view, name, p)

    def edge(axis, at):
        found = [
            (math.hypot(i["p2"][0] - i["p1"][0], i["p2"][1] - i["p1"][1]), n, i)
            for n, i in lines
            if abs(i["p1"][axis] - at) < 1e-3 and abs(i["p2"][axis] - at) < 1e-3
        ]
        if not found:
            return None
        _length, name, info = max(found, key=lambda f: f[0])
        return drawing_annot.make_anchor(view, name, info["p1"])

    upright, level = edge(0, x), edge(1, y)
    if upright is None or level is None:
        return None
    return {"kind": "corner", "x": upright, "y": level, "local": [x, y]}


def _origin_point(view, anchor, elems):
    """The origin's anchor and point now: on the part's corner it was put on, also when the
    part moved (drawing_track, as the dimensions); else the most alike element."""
    from . import drawing_annot, drawing_track

    if anchor.get("kind") == "corner":
        upright, on_x = _origin_point(view, anchor["x"], elems)
        level, on_y = _origin_point(view, anchor["y"], elems)
        point = (on_x[0], on_y[1])
        return dict(anchor, x=upright, y=level, local=list(point)), point
    if anchor.get("ref"):
        followed = drawing_track.follow_anchor(view, anchor, elems)
        if followed is not None:
            anchor = followed
        else:
            anchor, _moved = drawing_annot.resolve_anchor(anchor, elems)
    point = drawing_annot.anchor_point(anchor) if anchor else None
    return anchor, (point if point is not None else (0.0, 0.0))


def _format(view):
    from . import drawing_holenote

    fmt, _standard = drawing_holenote._fmt_for(view)
    return fmt


def work_out(view, anchor, elems=None):
    """(rows, tags [[tag, u, v, r]], origin anchor) of a hole table of `view`."""
    from . import drawing_annot

    elems = elems if elems is not None else drawing_annot.elements(view)
    anchor, origin = _origin_point(view, anchor or {}, elems)
    holes = holes_of(view, elems)
    radius = {(round(u, 6), round(v, 6)): r for u, v, r, _s in holes}
    tags = core.hole_tags([(u, v, size) for u, v, _r, size in holes])
    rows = core.hole_rows(tags, origin, _format(view))
    marks = [[t, u, v, radius[(round(u, 6), round(v, 6))]] for t, u, v, _s in tags]
    return rows, marks, anchor


# ------------------------------------------------------------------ on the sheet
def _draw(table, rows):
    layout = core.table_layout(rows, columns=COLUMNS, text=drawing_settings.table_text(table))
    x0, top = list(drawing._get(table, "Fission180Corner", []) or [0.0, 0.0])[:2]
    table.Symbol = core.table_svg(layout)
    table.X = x0 + layout["width"] / 2.0
    table.Y = top - layout["height"] / 2.0
    text = json.dumps(rows)
    drawing._add(table, "App::PropertyString", "Fission180Rows")
    if table.Fission180Rows != text:
        table.Fission180Rows = text


def tags_of(table):
    from . import drawing_annot

    for user in getattr(table, "InList", []):
        if drawing_annot.is_annotation(user) and drawing_annot.annotation_kind(user) == "holetags":
            return user
    return None


def add_hole_table(page, view, origin_anchor, corner):
    """Fusion's Hole Table of `view` (its holes seen end on), X and Y from `origin_anchor`
    (drawing_annot.make_anchor of a view's vertex or point), its top left corner at the page
    point `corner`, and the tags on the view. Raises HoleTableError when the view shows no
    hole end on."""
    from . import drawing_annot

    rows, marks, anchor = work_out(view, origin_anchor)
    if not rows:
        raise HoleTableError(
            tr("This view shows no hole end on: use a view that looks straight into the holes "
            "(the Top view of a plate).")
        )
    doc = page.Document
    table = doc.addObject(drawing.SYMBOL, "HoleTable")
    drawing._mark(table, TYPE)
    drawing._add(table, "App::PropertyLink", "Fission180View", view)
    drawing._add(table, "App::PropertyString", "Fission180Origin", json.dumps(anchor))
    drawing._add(table, "App::PropertyFloatList", "Fission180Corner", [corner[0], corner[1]])
    table.Label = "Hole Table"
    drawing._add_to_page(page, table)
    _draw(table, rows)
    data = {"kind": "holetags", "tags": marks, "off": [0.0, 0.0]}
    tags = drawing_annot.add_annotation(page, data, view)
    drawing._add(tags, "App::PropertyLink", "Fission180Table", table)
    tags.Label = "Hole Tags"
    log("hole table of %s: %d holes" % (view.Label, len(rows)))
    return table


def size_for(page, view, origin_anchor):
    """(w, h) of the table the holes of `view` would get (before it is placed)."""
    rows = work_out(view, origin_anchor)[0]
    layout = core.table_layout(rows, columns=COLUMNS, text=drawing_settings.table_text(page))
    return layout["width"], layout["height"]


def refresh(page):
    """Every hole table of a sheet follows the design: its rows and its tags (holes added,
    moved, resized, taken away; the origin on its corner). True when one changed."""
    from . import drawing_annot

    changed = False
    for table in tables_of(page):
        view = view_of(table)
        if view is None or not drawing.has_geometry(view):
            continue
        rows, marks, anchor = work_out(view, origin_of(table))
        if rows != rows_of(table):
            _draw(table, rows)
            changed = True
        text = json.dumps(anchor)
        if drawing._get(table, "Fission180Origin", "") != text:
            table.Fission180Origin = text
        tags = tags_of(table)
        if tags is not None:
            data = drawing_annot.annotation_data(tags)
            if data.get("tags") != marks:
                data["tags"] = marks
                drawing_annot.update_annotation(tags, data)
                changed = True
    return changed


def tag_prims(view, data):
    """The tags' texts on the sheet (drawing_annot primitives): each up and right of its
    hole, clear of its circle."""
    out = []
    for tag, u, v, r in data.get("tags") or []:
        x, y = drawing.local_to_page(view, (u, v))
        reach = r * (drawing.scale_of(view) or 1.0) * 0.75 + 0.8
        out.append(("text", x + reach, y + reach, TAG_SIZE, str(tag), "start", 0.0))
    return out
