# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Bend Table and the Bend Notes of a flat pattern drawing (FreeCAD, no Qt).

Fusion: Tables > Bend Table, then a flat pattern view: a table of the bends (identifier,
direction, angle, radius) is placed and every bend gets its identifier on the view. Here the
identifiers are balloons on the bend centre lines (B1, B2 ... left to right), the table is
drawn like the parts list (drawing_core.table_layout with its own columns).

    flat_views(page)                   the views of the page that show a flat pattern
    bend_rows(fp, units)               the table's rows, in identifier order
    add_bend_table(page, view, top_left)   -> (table, balloons)
    bend_at(view, local, reach)        the bend whose centre line passes a view point
    add_bend_note(page, view, index)   Fusion's Bend Note: the bend's direction, angle and
                                       radius written along its centre line

Both follow later edits of the design (refresh, called by drawing.refresh_page).
"""

import json
import math

import FreeCAD as App

from . import drawing, drawing_settings, drawing_tools, flatpattern
from . import drawing_core as core
from .i18n import tr

TYPE = "BendTable"
NOTE_TYPE = "BendNote"
NOTE_SIZE = 3.5  # mm on the paper, like the drawing's other text
COLUMNS = (
    ("Item", "BEND ID", 16.0),
    ("Direction", "DIRECTION", 22.0),
    ("Angle", "ANGLE", 18.0),
    ("Radius", "RADIUS", 18.0),
    ("KFactor", "K-FACTOR", 18.0),
)


def flat_of(view):
    """The flat pattern a view shows (its only source), or None."""
    sources = [s for s in getattr(view, "Source", []) or [] if drawing.alive(s)]
    if len(sources) == 1 and flatpattern.is_flat_pattern(sources[0]):
        return sources[0]
    return None


def flat_views(page):
    return [v for v in drawing.all_views(page) if flat_of(v) is not None]


def _ordered(fp):
    bends = flatpattern.bends(fp)

    def mid(bend):
        (x1, y1), (x2, y2) = bend["centre"]
        return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)

    return sorted(bends, key=lambda b: (round(mid(b)[0], 6), round(mid(b)[1], 6)))


def folded_bodies(page):
    """The bodies a drawing of flat patterns shows folded (the parts they were made from)."""
    made_from = []
    for source in getattr(page, "Fission180Sources", []) or []:
        body = getattr(source, "Body", None) if flatpattern.is_flat_pattern(source) else source
        if drawing.alive(body) and not any(drawing.same(body, b) for b in made_from):
            made_from.append(body)
    return made_from or drawing.design_bodies(page.Document)


def show_flat(view, fp):
    """A new base view shows the flat pattern `fp`, from the top (Fusion's Representation:
    Flat Pattern)."""
    view.Source = [fp]
    drawing.set_base_orientation(view, "Top")


def show_folded(view, page):
    """A new base view of a flat pattern shows the folded part (Representation: Model)."""
    view.Source = folded_bodies(page)


def radius_text(mm, units="mm"):
    """An inside radius in the drawing's units: "1.52", or "0.060" on a drawing in inches (it
    said 1.52 there too, 25 times too big for the person at the brake)."""
    return "%.3f" % (mm / 25.4) if units == "in" else "%.2f" % mm


def bend_rows(fp, units="mm"):
    rows = []
    for i, bend in enumerate(_ordered(fp), start=1):
        rows.append(
            {
                "Item": "B%d" % i,
                "Direction": "UP" if bend.get("up") else "DOWN",
                "Angle": ("%.2f" % bend["angle"]).rstrip("0").rstrip(".") + "°",
                "Radius": radius_text(bend["radius"], units),
                "KFactor": "%.2f" % float(fp.KFactor),
            }
        )
    return rows


def bend_table_of(page):
    for obj in drawing.annotations(page):
        if drawing.kind(obj) == TYPE:
            return obj
    return None


def _page_point(view, point):
    """A model point as add_balloon takes it: the view's position + the point's offset in
    the view's own (unscaled) coordinates, as TechDraw keeps a balloon's origin."""
    axes = drawing.axes_of(view)
    centre = drawing.centre_of(view)
    u, v = core.to_view(axes, centre, (point.x, point.y, point.z))
    x, y = drawing.view_position(view)
    return x + u, y + v


def bend_anchors(view, fp):
    """Page points at the middle of each bend centre line (identifier order)."""
    place = fp.getGlobalPlacement()
    out = []
    for bend in _ordered(fp):
        (x1, y1), (x2, y2) = bend["centre"]
        point = place.multVec(App.Vector((x1 + x2) / 2.0, (y1 + y2) / 2.0, 0.0))
        out.append(_page_point(view, point))
    return out


def layout_of(table):
    """A bend table's lines and texts as it is drawn (drawing_core.table_layout)."""
    high = drawing_settings.table_text(table)
    return core.table_layout(json.loads(table.Fission180Rows), columns=COLUMNS, text=high)


def add_bend_table(page, view, top_left):
    """The bend table of the flat pattern `view` shows, its top left corner at `top_left`
    (None: on empty paper; it lay on the view), and the bend identifiers beside the view.
    Raises drawing.DrawingError."""
    fp = flat_of(view)
    if fp is None:
        raise drawing.DrawingError(tr("Pick a view of a flat pattern (it shows its bends)."))
    if bend_table_of(page) is not None:
        raise drawing.DrawingError(tr("This drawing already has a bend table."))
    rows = bend_rows(fp, drawing.units_of(page))
    if not rows:
        raise drawing.DrawingError(tr("That flat pattern has no bends."))
    doc = page.Document
    table = doc.addObject(drawing.SYMBOL, "BendTable")
    drawing._mark(table, TYPE)
    drawing._add(table, "App::PropertyLink", "Fission180View", view)
    table.Label = "Bend Table"
    drawing._add_to_page(page, table)
    drawing._add(table, "App::PropertyString", "Fission180Rows", json.dumps(rows))
    layout = layout_of(table)
    table.Symbol = core.table_svg(layout)
    if top_left is None:
        top_left = drawing_tools.free_corner(
            page,
            (layout["width"], layout["height"]),
            skip=(table.Name,),
            margin=core.BALLOON_GAP + core.BALLOON_SIZE + 2.0,  # (room for the identifiers)
        )
    table.X = top_left[0] + layout["width"] / 2.0
    table.Y = top_left[1] - layout["height"] / 2.0
    # each identifier beside the flat, on the side nearest its bend, none on another and no two
    # leaders crossing (as the parts list's balloons: they stood in one row above the flat, their
    # leaders over one another)
    anchors = [
        drawing.local_to_page(view, _middle(_centre_local(view, fp, bend))) for bend in _ordered(fp)
    ]
    area = core.frame_rect(drawing.standard_of(page), drawing.sheet_of(page))
    blocked = drawing_tools.taken(page, skip=(view.Name,))
    sides = ("top", "bottom", "left", "right")
    runs = drawing.runs_at(view, anchors)
    box = drawing.balloon_box(view)
    spots = core.balloon_layout(box, anchors, blocked, area, order=sides, runs=runs)
    x, y = drawing.view_position(view)
    scale = drawing.scale_of(view) or 1.0
    balloons = [
        # (offsets in the view's own units)
        drawing.add_balloon(
            view, anchor, (x + (spot[0] - x) / scale, y + (spot[1] - y) / scale), row["Item"]
        )
        for row, anchor, spot in zip(rows, bend_anchors(view, fp), spots)
    ]
    return table, balloons


def note_text(bend, units="mm"):
    """What a bend note says: direction, angle and inside radius ("UP 90° R 1.00")."""
    angle = ("%.2f" % bend["angle"]).rstrip("0").rstrip(".")
    way = "UP" if bend.get("up") else "DOWN"
    return "%s %s\u00b0 R %s" % (way, angle, radius_text(bend["radius"], units))


def _centre_local(view, fp, bend):
    """The bend's centre line in the view's own (unscaled) coordinates: two (u, v)."""
    axes = drawing.axes_of(view)
    centre = drawing.centre_of(view)
    place = fp.getGlobalPlacement()
    out = []
    for x, y in bend["centre"]:
        p = place.multVec(App.Vector(x, y, 0.0))
        out.append(core.to_view(axes, centre, (p.x, p.y, p.z)))
    return out


def _middle(ends):
    (x1, y1), (x2, y2) = ends
    return (x1 + x2) / 2.0, (y1 + y2) / 2.0


def _to_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    t = 0.0 if n < 1e-18 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n))
    return math.hypot(p[0] - a[0] - dx * t, p[1] - a[1] - dy * t)


def bend_at(view, local, reach):
    """Index (identifier order) of the bend whose centre line passes within `reach` of the
    view point `local` (unscaled view coordinates), or None."""
    fp = flat_of(view)
    if fp is None:
        return None
    best = None
    for i, bend in enumerate(_ordered(fp)):
        a, b = _centre_local(view, fp, bend)
        d = _to_segment(local, a, b)
        if d <= reach and (best is None or d < best[0]):
            best = (d, i)
    return None if best is None else best[1]


def note_place(view, fp, bend):
    """(x, y, rotation) of a bend's note on the paper: along its centre line, beside it, the
    text reading left to right or upwards."""
    a, b = [drawing.local_to_page(view, p) for p in _centre_local(view, fp, bend)]
    angle = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
    if angle <= -90.0 + 1e-6:
        angle += 180.0
    elif angle > 90.0 + 1e-6:
        angle -= 180.0
    rad = math.radians(angle)
    side = NOTE_SIZE * 0.9  # beside the line (to its left as the text reads), not on it
    x = (a[0] + b[0]) / 2.0 - math.sin(rad) * side
    y = (a[1] + b[1]) / 2.0 + math.cos(rad) * side
    return x, y, angle


def bend_notes_of(page, view=None):
    out = []
    for obj in drawing.annotations(page):
        if drawing.kind(obj) != NOTE_TYPE:
            continue
        if view is None or drawing.same(getattr(obj, "Fission180View", None), view):
            out.append(obj)
    return out


def add_bend_note(page, view, index):
    """Fusion's Bend Note on the bend `index` (identifier order) of the flat pattern view.
    Raises drawing.DrawingError."""
    fp = flat_of(view)
    if fp is None:
        raise drawing.DrawingError(tr("Click a bend centre line of a flat pattern view."))
    bends = _ordered(fp)
    if not 0 <= index < len(bends):
        raise drawing.DrawingError(tr("That flat pattern has no such bend."))
    for note in bend_notes_of(page, view):
        if int(getattr(note, "Fission180Bend", -1)) == index:
            raise drawing.DrawingError(tr("That bend has its note already."))
    bend = bends[index]
    x, y, angle = note_place(view, fp, bend)
    note = drawing.add_text(page, [note_text(bend, drawing.units_of(page))], (x, y), size=NOTE_SIZE)
    drawing._mark(note, NOTE_TYPE)
    note.Label = "Bend Note"
    drawing._add(note, "App::PropertyLink", "Fission180View", view)
    drawing._add(note, "App::PropertyInteger", "Fission180Bend", index)
    note.Rotation = angle
    return note


def _refresh_notes(page):
    changed = False
    for note in bend_notes_of(page):
        view = getattr(note, "Fission180View", None)
        fp = flat_of(view) if drawing.alive(view) else None
        if fp is None:
            continue
        bends = _ordered(fp)
        index = int(getattr(note, "Fission180Bend", -1))
        if not 0 <= index < len(bends):
            continue
        bend = bends[index]
        text = [note_text(bend, drawing.units_of(page))]
        if list(note.Text) != text:
            note.Text = text
            changed = True
        x, y, angle = note_place(view, fp, bend)
        old = (note.X.Value, note.Y.Value, note.Rotation.Value)
        if max(abs(old[0] - x), abs(old[1] - y), abs(old[2] - angle)) > 1e-6:
            note.X, note.Y, note.Rotation = x, y, angle
            changed = True
    return changed


def refresh(page):
    """After the design changed: the bend table's rows, its identifiers and the bend notes
    follow the flat pattern (another K-factor, a bend moved). True when anything changed."""
    changed = _refresh_notes(page)
    return _refresh_table(page) or changed


def _refresh_table(page):
    table = bend_table_of(page)
    if table is None:
        return False
    view = getattr(table, "Fission180View", None)
    fp = flat_of(view) if drawing.alive(view) else None
    if fp is None:
        return False
    rows = bend_rows(fp, drawing.units_of(page))
    changed = False
    if json.dumps(rows) != getattr(table, "Fission180Rows", ""):
        high = drawing_settings.table_text(table)
        layout = core.table_layout(rows, columns=COLUMNS, text=high)
        x = table.X.Value - _old_width(table) / 2.0
        y = table.Y.Value + _old_height(table) / 2.0
        table.Symbol = core.table_svg(layout)
        table.X = x + layout["width"] / 2.0
        table.Y = y - layout["height"] / 2.0
        table.Fission180Rows = json.dumps(rows)
        changed = True
    by_text = {}
    for obj in getattr(view, "InList", []):
        if obj.TypeId == drawing.BALLOON and getattr(obj, "SourceView", None) is view:
            by_text[obj.Text] = obj
    changed |= _make_room(view, table, by_text.values())
    x, y = drawing.view_position(view)
    for row, anchor in zip(rows, bend_anchors(view, fp)):
        balloon = by_text.get(row["Item"])
        if balloon is None:
            continue
        ox, oy = anchor[0] - x, anchor[1] - y
        if abs(balloon.OriginX.Value - ox) > 1e-6 or abs(balloon.OriginY.Value - oy) > 1e-6:
            aside = balloon.X.Value - balloon.OriginX.Value
            above = balloon.Y.Value - balloon.OriginY.Value
            balloon.OriginX = ox
            balloon.OriginY = oy
            if abs(above) >= abs(aside):  # (it stays beside the flat, along with its bend)
                balloon.X = ox + aside
            else:
                balloon.Y = oy + above
            changed = True
    _note_room(view, table, by_text.values())
    return changed


# (design, bend table) -> (the flat's half width and height, {identifier: (its place, its place
# without the sheet's frame)}) at the last look, in the view's own units
_ROOM = {}


def _half(view):
    scale = drawing.scale_of(view) or 1.0
    return tuple(half / scale for half in drawing.view_extent(view))


def _place(balloon):
    return balloon.X.Value, balloon.Y.Value


def _near(a, b):
    return max(abs(p - q) for p, q in zip(a, b)) < 1e-3


def _note_room(view, table, balloons):
    if not drawing.has_geometry(view):
        return
    key = (table.Document.Name, table.Name)
    known = _ROOM.get(key, (None, {}))[1]
    places = {}
    for balloon in balloons:
        at = _place(balloon)
        was = known.get(balloon.Name)
        places[balloon.Name] = was if was is not None and _near(was[0], at) else (at, at)
    _ROOM[key] = (_half(view), places)


def _make_room(view, table, balloons):
    """A flat that grew pushes its identifiers out as far (a flange made 10 mm higher lay under
    them) but not over the sheet's frame; one that shrank takes them back. One that is not where
    it was at the last look (a person moved it, Undo put it back) stays. True when any moved."""
    known = _ROOM.get((table.Document.Name, table.Name))
    if known is None or not drawing.has_geometry(view):
        return False
    from . import drawing_dim_place

    was, places = known
    now = _half(view)
    scale = drawing.scale_of(view) or 1.0
    changed = False
    for balloon in balloons:
        at = _place(balloon)
        noted = places.get(balloon.Name)
        if noted is None or not _near(noted[0], at):
            continue
        free = tuple(
            place + (new - old) * (1.0 if place > 0 else -1.0) if abs(place) > old else place
            for place, old, new in zip(noted[1], was, now)
        )
        spot = drawing_dim_place.on_sheet(
            view, [c * scale for c in at], [c * scale for c in free], core.BALLOON_SIZE / 2.0
        )
        spot = tuple(c / scale for c in spot)
        if not _near(spot, at):
            balloon.X, balloon.Y = spot
            changed = True
        places[balloon.Name] = (spot, free)
    return changed


def _old_width(table):
    try:
        return layout_of(table)["width"]
    except Exception:
        return 0.0


def _old_height(table):
    try:
        return layout_of(table)["height"]
    except Exception:
        return 0.0
