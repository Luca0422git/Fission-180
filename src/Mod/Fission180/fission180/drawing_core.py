# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's DRAWING workspace as data and maths. Pure Python (no FreeCAD, no Qt), unit tested.

What Fusion does (sources in docs/fission180/parity/drawings.md):
  * File > New Drawing > From Design: Contents (the components / bodies), Template,
    Standard (ASME / ISO), Units (mm / in), Sheet Size (ISO A4..A0, ASME A..E).
  * ISO drawings use first angle projection, ASME drawings third angle.
  * Base View (orientation, style, scale), Projected Views placed by moving the mouse round
    the parent view (8 directions: 4 orthographic, 4 isometric corners), Section View (a cut
    line, a label A-A), Detail View (a circle, a label, a larger scale), Break View.
  * One Dimension command that picks the right kind from what is clicked.
  * A title block filled from the design; a parts list and balloons for assemblies.
  * Export PDF / DXF.

Here: sheets and scales, the original Fission 180 title block (an SVG template with
TechDraw's editable fields), where projected and section views go, dimension inference,
parts-list rows and their table, and a small DXF (R12) writer.

Page coordinates are millimetres with the origin at the sheet's bottom left corner and y
up (TechDraw's App side); SVG coordinates have y down and are converted here.
"""

import base64
import math
import re
import unicodedata
from xml.sax.saxutils import escape

from . import typed_number
from .i18n import tr

STANDARDS = ("ASME", "ISO")
UNITS = ("mm", "in")
MM_PER_IN = 25.4

# Fusion's sheet sizes (Autodesk "Create Drawing reference"): landscape, millimetres.
SHEETS = {
    "ISO": (
        ("A4", 297.0, 210.0),
        ("A3", 420.0, 297.0),
        ("A2", 594.0, 420.0),
        ("A1", 841.0, 594.0),
        ("A0", 1189.0, 841.0),
    ),
    "ASME": (
        ("A", 279.4, 215.9),
        ("B", 431.8, 279.4),
        ("C", 558.8, 431.8),
        ("D", 863.6, 558.8),
        ("E", 1117.6, 863.6),
    ),
}
DEFAULT_SHEET = {"ISO": "A3", "ASME": "B"}
PROJECTION = {"ISO": "First angle", "ASME": "Third angle"}  # no-tr

# Orientations of a base view (Fusion: the standard views and Home, an isometric view).
# name -> (direction towards the viewer, x direction on the paper), as in TechDraw.
ORIENTATIONS = (
    (tr("Front", about="view"), (0.0, -1.0, 0.0), (1.0, 0.0, 0.0)),
    (tr("Back", about="view"), (0.0, 1.0, 0.0), (-1.0, 0.0, 0.0)),
    (tr("Top", about="view"), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)),
    (tr("Bottom", about="view"), (0.0, 0.0, -1.0), (1.0, 0.0, 0.0)),
    (tr("Left", about="view"), (-1.0, 0.0, 0.0), (0.0, -1.0, 0.0)),
    (tr("Right", about="view"), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    (
        tr("Home", about="view"),
        (1.0 / math.sqrt(3), -1.0 / math.sqrt(3), 1.0 / math.sqrt(3)),
        (1.0 / math.sqrt(2), 1.0 / math.sqrt(2), 0.0),
    ),
)
ORIENTATION_NAMES = tuple(o[0] for o in ORIENTATIONS)

# Fusion's view styles. Shaded is drawn by TechDraw as faces filled with one colour.
STYLES = (
    tr("Visible Edges"),
    tr("Visible and Hidden Edges"),
    tr("Shaded"),
    tr("Shaded with Hidden Edges"),
)
TANGENT_EDGES = (tr("Full Length"), tr("Off", about="tangent edges: not drawn"))

# Standard drawing scales, largest first (ISO 5455 and the inch scales 1:4, 1:8).
SCALES = (
    (50, 1),
    (20, 1),
    (10, 1),
    (5, 1),
    (4, 1),
    (2, 1),
    (1, 1),
    (1, 2),
    (1, 4),
    (1, 5),
    (1, 8),
    (1, 10),
    (1, 20),
    (1, 50),
    (1, 100),
    (1, 200),
)
AUTOMATIC = "Automatic"

# Section and detail labels: letters that are not confused with digits or other marks
# (ASME Y14.3 leaves out I, O and Q; S, X and Z are often left out too).
LABEL_LETTERS = [c for c in "ABCDEFGHJKLMNPRTUVWY"]

DEFAULT_DETAIL_FACTOR = 2.0  # a detail view is drawn twice its parent's scale


# ------------------------------------------------------------------ sheets and scales
def sheet_names(standard):
    return [s[0] for s in SHEETS.get(standard, SHEETS["ISO"])]


def sheet_size(standard, name):
    """(width, height) in mm of a sheet (landscape); the standard's default sheet when the
    name is not one of its sizes."""
    sheets = SHEETS.get(standard, SHEETS["ISO"])
    for sheet, width, height in sheets:
        if sheet == name:
            return width, height
    default = DEFAULT_SHEET.get(standard, "A3")
    for sheet, width, height in sheets:
        if sheet == default:
            return width, height
    return sheets[0][1], sheets[0][2]


def default_standard(units):
    """Inch designs are usually drawn to ASME, millimetre designs to ISO."""
    return "ASME" if units == "in" else "ISO"


def projection_of(standard):
    return PROJECTION.get(standard, "First angle")  # no-tr


def same_size_in(standard, sheet, other):
    """The size of the standard `other` that stands where `sheet` of `standard` does in its
    list (A4 <-> A, A3 <-> B, A2 <-> C, A1 <-> D, A0 <-> E): a sheet whose standard is
    changed keeps about its size. The other standard's default when `sheet` is unknown."""
    names = sheet_names(standard)
    others = sheet_names(other)
    if sheet in others:
        return sheet
    if sheet in names and names.index(sheet) < len(others):
        return others[names.index(sheet)]
    return DEFAULT_SHEET.get(other, others[0])


def off_sheet(rects, standard, sheet, margin=0.0):
    """The indexes of the rectangles (x0, y0, x1, y1, page mm) not wholly inside a sheet's
    frame: what has to be moved after the sheet was made smaller."""
    left, bottom, right, top = frame_rect(standard, sheet)
    out = []
    for i, (x0, y0, x1, y1) in enumerate(rects):
        if x0 < left - margin or y0 < bottom - margin or x1 > right + margin or y1 > top + margin:
            out.append(i)
    return out


def format_scale(value):
    """0.5 -> "1:2", 2 -> "2:1", 1 -> "1:1", 0.4 -> "1:2.5"."""
    if value is None or value <= 0:
        return ""
    for a, b in SCALES:
        if abs(value - float(a) / b) < 1e-9:
            return "%d:%d" % (a, b)
    if value >= 1:
        return "%s:1" % _short(value)
    return "1:%s" % _short(1.0 / value)


def _short(x):
    text = ("%.4f" % x).rstrip("0").rstrip(".")
    return text or "0"


def parse_scale(text):
    """A scale typed by a person: "1:2", "2:1", "1/2", "0.5", "2" -> a number > 0, or None."""
    if text is None:
        return None
    s = typed_number.western(text).strip()
    if not s:
        return None
    try:
        match = re.match(r"^([0-9.,]+)\s*[:/]\s*([0-9.,]+)$", s)
        if match:
            a, b = (typed_number.plain(part) for part in match.groups())
            value = a / b if b > 0 else None
        else:
            value = typed_number.plain(s)
    except (ValueError, ZeroDivisionError):
        return None
    if value is None or not (1e-6 < value < 1e6) or math.isnan(value):
        return None
    return value


def turned(point, degrees):
    """A point turned counter-clockwise about the view's middle."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return point[0] * c - point[1] * s, point[0] * s + point[1] * c


def turned_info(info, degrees):
    """An element's description (drawing.edge_info) as it lies on the sheet in a view turned
    by `degrees`: a horizontal dimension is horizontal on the paper."""
    out = dict(info)
    for key in ("p1", "p2", "center", "point"):
        if key in out:
            out[key] = turned(out[key], degrees)
    return out


def at_new_scale(place, half, ratio):
    """Where a dimension's text at `place` (mm on the paper from its view's centre) goes when
    the view, `half` (width, height) / 2 on the paper, is drawn `ratio` times as big: as far
    outside the view as it was; inside it, on the same spot of the part."""
    out = []
    for v, h in zip(place, half):
        inside = min(abs(v), h)
        out.append(math.copysign(inside * ratio + abs(v) - inside, v))
    return tuple(out)


def angle_drawing(vertex, first, second, text_at):
    """How an angle dimension is drawn between the rays from `vertex` through `first` and
    `second`, its text at `text_at` (all page points): {"radius", "start", "end" (degrees, the
    arc runs counter-clockwise), "lines" [(a, b)] out to the arc where an edge ends before it,
    "arrows" [(tip, direction)]}, or None (no angle). A text on the other side of the corner
    takes the opposite angle; one beside the angle gets the arc drawn on to it."""
    vx, vy = vertex
    radius = math.hypot(text_at[0] - vx, text_at[1] - vy)
    rays = []
    for x, y in (first, second):
        far = math.hypot(x - vx, y - vy)
        if far < 1e-9:
            return None
        rays.append((math.degrees(math.atan2(y - vy, x - vx)) % 360.0, far))
    if radius < 1e-6:
        return None
    (a0, far0), (a1, far1) = rays
    if (a1 - a0) % 360.0 > 180.0:
        (a0, far0), (a1, far1) = (a1, far1), (a0, far0)
    sweep = (a1 - a0) % 360.0
    if sweep < 1e-6:
        return None
    at = math.degrees(math.atan2(text_at[1] - vy, text_at[0] - vx)) % 360.0
    if (at - a0 - 180.0) % 360.0 <= sweep:
        a0, a1, far0, far1 = (a0 + 180.0) % 360.0, (a1 + 180.0) % 360.0, 0.0, 0.0

    def on(angle, r):
        return (vx + r * math.cos(math.radians(angle)), vy + r * math.sin(math.radians(angle)))

    lines = [(on(a, far), on(a, radius)) for a, far in ((a0, far0), (a1, far1)) if far < radius]
    start, end = a0, a1
    beside = (at - a0) % 360.0
    if beside > sweep:
        if beside - sweep <= 360.0 - beside:
            end = at
        else:
            start = at
    arrows = []
    for angle, turn in ((a0, -1.0), (a1, 1.0)):
        r = math.radians(angle)
        arrows.append((on(angle, radius), (-math.sin(r) * turn, math.cos(r) * turn)))
    return {"radius": radius, "start": start, "end": end, "lines": lines, "arrows": arrows}


def scale_choices():
    return [format_scale(float(a) / b) for a, b in SCALES]


def fit_scale(content_w, content_h, area_w, area_h):
    """The largest standard scale at which content_w x content_h (mm at 1:1) fits into
    area_w x area_h; the smallest one when even that does not fit."""
    values = [float(a) / b for a, b in SCALES]
    if content_w <= 0 or content_h <= 0:
        return 1.0
    for value in values:
        if content_w * value <= area_w and content_h * value <= area_h:
            return value
    return values[-1]


AUTO_GAP = 25.0  # mm of paper between automatic views (room for dimensions and balloons)
AUTO_KINDS = ("Top", "Right", "FrontTopRight")  # the views Automatic adds to the base view


def automatic_layout(base, top, right, iso, area, projection, gap=AUTO_GAP, whole=None, title=None):
    """Fusion's Automatic views: where the base view, the view from above, the view from
    the right and an isometric view go, and at which scale, so that none overlaps another
    and all stay inside `area` (x0, y0, x1, y1 in page mm). base / top / right / iso are
    each view's (width, height) in mm at 1:1.

    Third angle: base bottom left, Top above it, Right beside it, the isometric view in the
    top right corner; first angle mirrors both ways. The scale is the largest standard one
    at which the block of four fits (the smallest one when even that does not fit).
    whole, title: the free paper down to the frame and the title block's rectangle. With them a
    bigger scale is taken when the three views fit beside the title block and the isometric one
    in any free place (a part stood at 1:4 on a sheet that was mostly empty).
    Returns {"scale", "views": {"Base" | "Top" | "Right" | "FrontTopRight": (x, y)},
    "rects": {the same: (x0, y0, x1, y1)}, "fits"}."""
    x0, y0, x1, y1 = area
    area_w, area_h = x1 - x0, y1 - y0
    col0 = max(base[0], top[0])  # the base view and the view above / below it
    col1 = max(right[0], iso[0])
    row0 = max(base[1], right[1])  # the base view and the view beside it
    row1 = max(top[1], iso[1])
    values = [float(a) / b for a, b in SCALES]
    scale, fits = values[-1], False
    for value in values:
        if (col0 + col1) * value + gap <= area_w and (row0 + row1) * value + gap <= area_h:
            scale, fits = value, True
            break
    block_w = (col0 + col1) * scale + gap
    block_h = (row0 + row1) * scale + gap
    left = (x0 + x1) / 2.0 - block_w / 2.0
    bottom = (y0 + y1) / 2.0 - block_h / 2.0
    # third angle places (x of each column's middle, y of each row's middle)
    xs = (left + col0 * scale / 2.0, left + col0 * scale + gap + col1 * scale / 2.0)
    ys = (bottom + row0 * scale / 2.0, bottom + row0 * scale + gap + row1 * scale / 2.0)
    if projection == "First angle":  # mirrored: the view from above goes below
        xs = (x0 + x1 - xs[0], x0 + x1 - xs[1])
        ys = (y0 + y1 - ys[0], y0 + y1 - ys[1])
    views = {
        "Base": (xs[0], ys[0]),
        "Top": (xs[0], ys[1]),
        "Right": (xs[1], ys[0]),
        "FrontTopRight": (xs[1], ys[1]),
    }
    sizes = {"Base": base, "Top": top, "Right": right, "FrontTopRight": iso}
    if whole is not None:
        for value in values:
            if fits and value <= scale:
                break
            found = _roomier(sizes, value, gap, projection, whole, title)
            if found:
                scale, fits, views = value, True, found
                break
    rects = {}
    for name, (x, y) in views.items():
        w, h = sizes[name][0] * scale, sizes[name][1] * scale
        rects[name] = (x - w / 2.0, y - h / 2.0, x + w / 2.0, y + h / 2.0)
    return {"scale": scale, "views": views, "rects": rects, "fits": fits}


def _round_spot(x, y, size):
    return x - size[0] / 2.0, y - size[1] / 2.0, x + size[0] / 2.0, y + size[1] / 2.0


def _steps(low, high, count):
    """Places from low to high, the middle first and then outwards."""
    if high < low:
        return []
    middle, reach = (low + high) / 2.0, (high - low) / 2.0
    out = [middle]
    for i in range(1, count + 1):
        out += [middle - reach * i / count, middle + reach * i / count]
    return out


def _roomier(sizes, scale, gap, projection, whole, title):
    """The places of automatic_layout's four views at `scale` on the paper `whole` beside the
    title block (rectangle or None), or None: the base, top and right views in line with each
    other, the isometric one where there is room, as near its corner as can be."""
    s = {k: (w * scale, h * scale) for k, (w, h) in sizes.items()}
    base, top, right, iso = (s[k] for k in ("Base", "Top", "Right", "FrontTopRight"))
    x0, y0, x1, y1 = whole
    flip = -1.0 if projection == "First angle" else 1.0
    dx = flip * (base[0] / 2.0 + gap + right[0] / 2.0)
    dy = flip * (base[1] / 2.0 + gap + top[1] / 2.0)
    three = [(0.0, 0.0, base), (0.0, dy, top), (dx, 0.0, right)]
    left = min(x - z[0] / 2.0 for x, _y, z in three)
    low = min(y - z[1] / 2.0 for _x, y, z in three)
    far = max(x + z[0] / 2.0 for x, _y, z in three)
    high = max(y + z[1] / 2.0 for _x, y, z in three)
    keep_off = [title] if title else []
    for by in _steps(y0 - low, y1 - high, 6):
        for bx in _steps(x0 - left, x1 - far, 6):
            rects = [_round_spot(bx + x, by + y, z) for x, y, z in three]
            if any(rects_overlap(r, k, gap / 2.0) for r in rects for k in keep_off):
                continue
            want = (bx + dx, by + dy)
            best = None
            for iy in _steps(y0 + iso[1] / 2.0, y1 - iso[1] / 2.0, 12):
                for ix in _steps(x0 + iso[0] / 2.0, x1 - iso[0] / 2.0, 12):
                    spot = _round_spot(ix, iy, iso)
                    if any(rects_overlap(spot, r, gap / 2.0) for r in rects + keep_off):
                        continue
                    away = math.hypot(ix - want[0], iy - want[1])
                    if best is None or away < best[0]:
                        best = (away, (ix, iy))
            if best:
                return {
                    "Base": (bx, by),
                    "Top": (bx, by + dy),
                    "Right": (bx + dx, by),
                    "FrontTopRight": best[1],
                }
    return None


def rects_overlap(a, b, margin=0.0):
    """True when two rectangles (x0, y0, x1, y1) overlap or come nearer than `margin`."""
    return not (
        a[2] + margin <= b[0]
        or b[2] + margin <= a[0]
        or a[3] + margin <= b[1]
        or b[3] + margin <= a[1]
    )


# ------------------------------------------------------------------ the title block
# (key, caption, x, y, width, height, value size); x, y = bottom left of the cell, inside
# the title block (its bottom left is 0, 0), millimetres. An original layout.
TITLE_W = 180.0
TITLE_ROW = 9.0
TITLE_H = 4 * TITLE_ROW
TITLE_CELLS = (
    ("Title", "TITLE", 0.0, 27.0, 120.0, 9.0, 4.0),
    ("PartNumber", "PART NUMBER", 120.0, 27.0, 60.0, 9.0, 3.5),
    ("Description", "DESCRIPTION", 0.0, 18.0, 120.0, 9.0, 3.5),
    ("Material", "MATERIAL", 120.0, 18.0, 60.0, 9.0, 3.5),
    ("DrawnBy", "DRAWN BY", 0.0, 9.0, 45.0, 9.0, 3.5),
    ("Date", "DATE", 45.0, 9.0, 35.0, 9.0, 3.5),
    ("CheckedBy", "CHECKED", 80.0, 9.0, 40.0, 9.0, 3.5),
    ("ApprovedBy", "APPROVED", 120.0, 9.0, 60.0, 9.0, 3.5),
    ("Scale", "SCALE", 0.0, 0.0, 30.0, 9.0, 3.5),
    ("Size", "SIZE", 30.0, 0.0, 20.0, 9.0, 3.5),
    ("Sheet", "SHEET", 50.0, 0.0, 25.0, 9.0, 3.5),
    ("Units", "UNITS", 75.0, 0.0, 20.0, 9.0, 3.5),
    ("Revision", "REV", 95.0, 0.0, 15.0, 9.0, 3.5),
)
TITLE_KEYS = tuple(c[0] for c in TITLE_CELLS)
# What the dialogs call the fields (the sheet itself says it in capitals, in English)
TITLE_CAPTIONS = {
    "Title": tr("Title"),
    "PartNumber": tr("Part Number"),
    "Description": tr("Description"),
    "Material": tr("Material"),
    "DrawnBy": tr("Drawn By"),
    "Date": tr("Date"),
    "CheckedBy": tr("Checked", about="title block: who checked the drawing"),
    "ApprovedBy": tr("Approved", about="title block: who approved the drawing"),
    "Scale": tr("Scale", about="of a drawing, like 1:2"),
    "Size": tr("Size"),
    "Sheet": tr("Sheet", about="of a drawing"),
    "Units": tr("Units"),
    "Revision": tr("Revision"),
}
# Cells that follow the design and the drawing by themselves until a person types into them.
AUTO_KEYS = ("Title", "PartNumber", "Scale", "Size", "Sheet", "Units", "Material")
PROJECTION_CELL = (110.0, 0.0, 30.0, 9.0)
BRAND_CELL = (140.0, 0.0, 40.0, 9.0)
CAPTION_SIZE = 1.8
# osifont, the lettering TechDraw writes dimensions in and brings along: one font on the sheet. A
# text's size here is the height of its capitals on the paper (ISO 3098; a DXF's too); an SVG wants
# the size of the whole letter, and osifont's capitals are 0.7373 of that (measured in the font
# file). Until 2026-12-22 the size was given to the SVG as it is: "3.5 mm" text was 2.55 mm high.
FONT = "osifont"
FONT_SIZE = 1.0 / 0.7373
# A title block layout a person edited (drawing_templates.py, the Title Block Layout dialog):
#     {"width": mm, "height": mm, "cells": [[key, caption, x, y, w, h, size], ...]}
# A cell keyed "@projection" holds the projection symbol, "@standard" the standard's name;
# any other key is a field typed in the title block (the AUTO_KEYS ones follow the design).
PROJECTION_KEY = "@projection"
STANDARD_KEY = "@standard"
# "@logo" holds the picture of the layout's "logo": {"data": a PNG or JPEG file in base64 as a
# data address, "w", "h": its size in pixels}
LOGO_KEY = "@logo"
LOGO_W = 34.0  # mm, the field a logo gets beside the title block's own
MOST_LOGO = 2_000_000  # letters of base64: about 1.5 MB of picture


def picture_size(raw):
    """(width, height) in pixels of a PNG or JPEG file's bytes, or None for any other file."""
    if raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) > 24:
        return int.from_bytes(raw[16:20], "big"), int.from_bytes(raw[20:24], "big")
    if raw[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 < len(raw):
        if raw[i] != 0xFF:
            return None
        mark, size = raw[i + 1], int.from_bytes(raw[i + 2 : i + 4], "big")
        if 0xC0 <= mark <= 0xCF and mark not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(raw[i + 7 : i + 9], "big"), int.from_bytes(
                raw[i + 5 : i + 7], "big"
            )
        i += 2 + size
    return None


def logo_of(raw):
    """A layout's "logo" from a PNG or JPEG file's bytes. Raises ValueError."""
    size = picture_size(raw)
    if not size or min(size) < 1:
        raise ValueError(tr("A logo is a PNG or JPEG picture."))
    data = base64.b64encode(raw).decode("ascii")
    if len(data) > MOST_LOGO:
        raise ValueError(tr("That picture is too big for a title block: use one under 1.5 MB."))
    kind = "png" if raw[:1] == b"\x89" else "jpeg"
    return {"data": "data:image/%s;base64,%s" % (kind, data), "w": size[0], "h": size[1]}


def with_logo(layout, logo):
    """A layout with this logo (None: without one). A title block that has no field for it gets
    one on its left, as high as the block; without a logo that field goes again."""
    layout = clean_layout(layout or default_layout())
    cells = [c for c in layout["cells"] if c[0] == LOGO_KEY]
    if logo is None:
        layout.pop("logo", None)
        for cell in cells:
            layout["cells"].remove(cell)
            if cell[2] == 0.0 and cell[4] == LOGO_W and cell[5] == layout["height"]:
                layout["width"] -= LOGO_W
                for other in layout["cells"]:
                    other[2] -= LOGO_W
        return clean_layout(layout)
    if not cells:
        layout["width"] += LOGO_W
        for other in layout["cells"]:
            other[2] += LOGO_W
        layout["cells"].append([LOGO_KEY, "", 0.0, 0.0, LOGO_W, layout["height"], 3.5])
    layout["logo"] = dict(logo)
    return clean_layout(layout)


def default_layout():
    """Fission 180's own title block as a layout (what a new drawing has)."""
    cells = [list(c) for c in TITLE_CELLS]
    cells.append(
        [PROJECTION_KEY, "", PROJECTION_CELL[0], PROJECTION_CELL[1]]
        + [PROJECTION_CELL[2], PROJECTION_CELL[3], 3.5]
    )
    cells.append(
        [STANDARD_KEY, "STANDARD", BRAND_CELL[0], BRAND_CELL[1]]
        + [BRAND_CELL[2], BRAND_CELL[3], 3.5]
    )
    return {"width": TITLE_W, "height": TITLE_H, "cells": cells}


def clean_layout(layout):
    """A layout made safe to draw: numbers as numbers, sizes at least 1 mm, keys unique
    (letters, digits and _ only; "@" keys kept), cells inside the block. Raises ValueError
    with what is wrong."""
    try:
        width = max(20.0, float(layout.get("width", TITLE_W)))
        height = max(5.0, float(layout.get("height", TITLE_H)))
    except (TypeError, ValueError):
        raise ValueError(tr("The title block's width and height are numbers of millimetres."))
    cells, keys = [], set()
    for cell in layout.get("cells") or []:
        if len(cell) != 7:
            raise ValueError(tr("A field needs a name, a caption, X, Y, width, height and text size."))
        key = str(cell[0]).strip()
        if not key:
            raise ValueError(tr("Every field needs a name."))
        if key not in (PROJECTION_KEY, STANDARD_KEY, LOGO_KEY) and not all(
            c.isalnum() or c == "_" for c in key
        ):
            raise ValueError(tr('A field\'s name has letters, digits and _ only: "{key}".', key=key))
        if key in keys:
            raise ValueError(tr('Two fields are named "{key}": give each its own name.', key=key))
        keys.add(key)
        try:
            x, y, w, h, size = (float(v) for v in cell[2:])
        except (TypeError, ValueError):
            raise ValueError(tr('The field "{key}" needs numbers for X, Y, width, height, size.', key=key))
        w, h = max(1.0, w), max(1.0, h)
        if x < -1e-6 or y < -1e-6 or x + w > width + 1e-6 or y + h > height + 1e-6:
            raise ValueError(
                tr('The field "{key}" reaches outside the title block ({width} x {height} mm).', key=key, width="%g" % width, height="%g" % height)
            )
        cells.append([key, str(cell[1]), x, y, w, h, max(1.0, size)])
    out = {"width": width, "height": height, "cells": cells}
    logo = layout.get("logo")
    if logo:
        data = str(logo.get("data", ""))
        if not re.fullmatch(r"data:image/(png|jpeg);base64,[A-Za-z0-9+/=]+", data):
            raise ValueError(tr("The logo is not a PNG or JPEG picture."))
        out["logo"] = {"data": data, "w": float(logo["w"]), "h": float(logo["h"])}
    return out


def layout_keys(layout):
    """The typed fields of a layout (not the symbol cells)."""
    return [c[0] for c in (layout or default_layout())["cells"] if not str(c[0]).startswith("@")]


def frame_margins(standard):
    """(left, bottom, right, top) between the sheet's edge and the drawing frame. ISO
    leaves a wider left edge for binding."""
    if standard == "ISO":
        return 20.0, 10.0, 10.0, 10.0
    return 10.0, 10.0, 10.0, 10.0


def frame_rect(standard, sheet):
    width, height = sheet_size(standard, sheet)
    left, bottom, right, top = frame_margins(standard)
    return left, bottom, width - right, height - top


def title_block_rect(standard, sheet, layout=None):
    """(x0, y0, x1, y1) of the title block in page mm: bottom right inside the frame (its
    size the layout's, when the sheet has one of its own)."""
    x0, y0, x1, _y1 = frame_rect(standard, sheet)
    full_w = TITLE_W if layout is None else float(layout["width"])
    full_h = TITLE_H if layout is None else float(layout["height"])
    width = min(full_w, x1 - x0)
    return x1 - width, y0, x1, y0 + full_h


def drawing_area(standard, sheet, margin=8.0, layout=None):
    """Where views go: the frame less a margin, above the title block."""
    x0, y0, x1, y1 = frame_rect(standard, sheet)
    _tx0, _ty0, _tx1, ty1 = title_block_rect(standard, sheet, layout)
    return x0 + margin, ty1 + margin, x1 - margin, y1 - margin


def zone_counts(standard, sheet):
    """(columns, rows) of the zone marks round the frame: about 50 mm per zone."""
    x0, y0, x1, y1 = frame_rect(standard, sheet)
    cols = max(2, int(round((x1 - x0) / 50.0)))
    rows = max(2, int(round((y1 - y0) / 50.0)))
    if cols % 2:
        cols += 1
    if rows % 2:
        rows += 1
    return cols, rows


def title_values(
    design="",
    author="",
    date="",
    scale="",
    standard="ISO",
    sheet="A3",
    sheet_number=1,
    sheet_count=1,
    units="mm",
    material="",
    part_number=None,
    description="",
):
    """The title block filled from the design (Fusion fills Part Name, Part Number,
    Created By, Created Date, Drawing Scale, Paper Size, Sheet Number, Material)."""
    return {
        "Title": design or "",
        "PartNumber": design if part_number is None else part_number,
        "Description": description or "",
        "Material": material or "",
        "DrawnBy": author or "",
        "Date": date or "",
        "CheckedBy": "",
        "ApprovedBy": "",
        "Scale": scale or "",
        "Size": sheet or "",
        "Sheet": "%d / %d" % (sheet_number, sheet_count),
        "Units": units or "",
        "Revision": "",
    }


def _svg_y(height, y):
    return height - y


def _text(x, y, size, value, editable=None, anchor="start", weight="normal"):
    attrs = 'x="%.3f" y="%.3f" font-family="%s" font-size="%.2f" font-weight="%s"' % (  # no-tr
        x,
        y,
        FONT,
        size * FONT_SIZE,
        weight,
    )
    if anchor != "start":
        attrs += ' text-anchor="%s"' % anchor
    if editable:
        attrs += ' freecad:editable="%s"' % editable
    return '<text %s fill="#000000"><tspan x="%.3f" y="%.3f">%s</tspan></text>' % (
        attrs,
        x,
        y,
        escape(value or ""),
    )


def _line(x1, y1, x2, y2, width=0.35):
    return (
        '<line x1="%.3f" y1="%.3f" x2="%.3f" y2="%.3f" stroke="#000000" '
        'stroke-width="%.2f" stroke-linecap="round"/>' % (x1, y1, x2, y2, width)
    )


def _rect(x, y, w, h, width=0.35):
    return (
        '<rect x="%.3f" y="%.3f" width="%.3f" height="%.3f" fill="none" stroke="#000000" '
        'stroke-width="%.2f"/>' % (x, y, w, h, width)
    )


def template_primitives(
    standard, sheet, values=None, title_block=True, layout=None, projection=None
):
    """Everything the sheet shows, as plain shapes in page mm (y up):
    [("line", x1, y1, x2, y2, width), ("text", x, y, size, text, key or None, anchor),
     ("circle", cx, cy, r, width), ("image", x, y, width, height, data)]. projection: the
    drawing's own (default: the standard's). The SVG template and the DXF export are drawn from
    this one list, so they always agree."""
    values = dict(values or {})
    projection = projection or projection_of(standard)
    width, height = sheet_size(standard, sheet)
    fx0, fy0, fx1, fy1 = frame_rect(standard, sheet)
    out = []

    def rect(x0, y0, x1, y1, w=0.35):
        out.append(("line", x0, y0, x1, y0, w))
        out.append(("line", x1, y0, x1, y1, w))
        out.append(("line", x1, y1, x0, y1, w))
        out.append(("line", x0, y1, x0, y0, w))

    rect(fx0, fy0, fx1, fy1, 0.7)  # the drawing frame
    # zone marks: ticks across the margin and letters / numbers between them
    cols, rows = zone_counts(standard, sheet)
    step_x = (fx1 - fx0) / cols
    step_y = (fy1 - fy0) / rows
    left, bottom, right, top = frame_margins(standard)
    tick = 5.0
    for i in range(1, cols):
        x = fx0 + i * step_x
        out.append(("line", x, fy1, x, fy1 + tick, 0.35))
        out.append(("line", x, fy0, x, fy0 - tick, 0.35))
    for i in range(1, rows):
        y = fy0 + i * step_y
        out.append(("line", fx0, y, fx0 - min(tick, left - 2), y, 0.35))
        out.append(("line", fx1, y, fx1 + tick, y, 0.35))
    for i in range(cols):
        x = fx0 + (i + 0.5) * step_x
        label = str(i + 1)
        out.append(("text", x, fy1 + top / 2.0 - 1.5, 3.0, label, None, "middle"))
        out.append(("text", x, fy0 - bottom / 2.0 - 1.5, 3.0, label, None, "middle"))
    for i in range(rows):
        y = fy0 + (i + 0.5) * step_y - 1.5
        label = LABEL_LETTERS[(rows - 1 - i) % len(LABEL_LETTERS)]
        out.append(("text", fx0 - left / 2.0, y, 3.0, label, None, "middle"))
        out.append(("text", fx1 + right / 2.0, y, 3.0, label, None, "middle"))
    if not title_block:
        return out
    if layout is not None:
        return out + _layout_primitives(standard, sheet, values, layout, projection)
    tx0, ty0, tx1, ty1 = title_block_rect(standard, sheet)
    scale_x = (tx1 - tx0) / TITLE_W
    rect(tx0, ty0, tx1, ty1, 0.7)
    for key, caption, x, y, w, h, size in TITLE_CELLS:
        cx0 = tx0 + x * scale_x
        cy0 = ty0 + y
        rect(cx0, cy0, cx0 + w * scale_x, cy0 + h, 0.25)
        out.append(("text", cx0 + 1.2, cy0 + h - 2.4, CAPTION_SIZE, caption, None, "start"))
        out.append(("text", cx0 + 1.5, cy0 + _foot(h, size), size, values.get(key, ""), key, "start"))
    # projection symbol (a truncated cone seen from the side and from its end)
    px, py, pw, ph = PROJECTION_CELL
    px0, py0 = tx0 + px * scale_x, ty0 + py
    rect(px0, py0, px0 + pw * scale_x, py0 + ph, 0.25)
    out.extend(projection_symbol(projection, px0 + pw * scale_x / 2.0, py0 + ph / 2.0))
    bx, by, bw, bh = BRAND_CELL
    bx0, by0 = tx0 + bx * scale_x, ty0 + by
    rect(bx0, by0, bx0 + bw * scale_x, by0 + bh, 0.25)
    out.append(("text", bx0 + 1.2, by0 + bh - 2.4, CAPTION_SIZE, "STANDARD", None, "start"))
    out.append(
        (
            "text",
            bx0 + 1.5,
            by0 + 1.8,
            3.5,
            "%s  %s" % (standard, "1st angle" if projection == "First angle" else "3rd angle"),  # no-tr
            None,
            "start",
        )
    )
    return out


def _foot(height, size, caption=True):
    """How high above a title block field's lower edge its text stands: 1.8 mm, less where a big
    text would run into the field's caption."""
    room = height - (2.4 if caption else 0.0) - 0.4 - size
    return max(0.6, min(1.8, room))


def _layout_primitives(standard, sheet, values, layout, projection):
    """A title block drawn from a layout a person edited (see default_layout)."""
    out = []

    def rect(x0, y0, x1, y1, w=0.35):
        out.append(("line", x0, y0, x1, y0, w))
        out.append(("line", x1, y0, x1, y1, w))
        out.append(("line", x1, y1, x0, y1, w))
        out.append(("line", x0, y1, x0, y0, w))

    tx0, ty0, tx1, ty1 = title_block_rect(standard, sheet, layout)
    scale_x = (tx1 - tx0) / float(layout["width"])
    rect(tx0, ty0, tx1, ty1, 0.7)
    for key, caption, x, y, w, h, size in layout["cells"]:
        cx0, cy0 = tx0 + x * scale_x, ty0 + y
        cx1 = cx0 + w * scale_x
        rect(cx0, cy0, cx1, cy0 + h, 0.25)
        if caption:
            out.append(("text", cx0 + 1.2, cy0 + h - 2.4, CAPTION_SIZE, caption, None, "start"))
        if key == PROJECTION_KEY:
            out.extend(projection_symbol(projection, (cx0 + cx1) / 2.0, cy0 + h / 2.0))
        elif key == STANDARD_KEY:
            text = "%s  %s" % (
                standard,
                "1st angle" if projection == "First angle" else "3rd angle",  # no-tr
            )
            out.append(("text", cx0 + 1.5, cy0 + 1.8, size, text, None, "start"))
        elif key == LOGO_KEY:
            logo = layout.get("logo")
            if logo:  # (as big as its field holds, its own proportions kept, in the middle)
                room_w, room_h = max(cx1 - cx0 - 2.0, 0.5), max(h - 2.0, 0.5)
                k = min(room_w / logo["w"], room_h / logo["h"])
                iw, ih = logo["w"] * k, logo["h"] * k
                at = ((cx0 + cx1 - iw) / 2.0, cy0 + (h - ih) / 2.0)
                out.append(("image", at[0], at[1], iw, ih, logo["data"]))
        else:
            foot = cy0 + _foot(h, size, caption)
            out.append(("text", cx0 + 1.5, foot, size, values.get(key, ""), key, "start"))
    return out


def projection_symbol(projection, cx, cy, size=6.0):
    """The projection-method symbol: a truncated cone seen from the side (a trapezoid) and
    from its end (two circles). First angle: circles on the right; third angle: on the left."""
    out = []
    small, big = size * 0.25, size * 0.5
    length = size * 1.1
    gap = size * 0.45
    total = length + gap + 2 * big
    left = cx - total / 2.0
    if projection == "First angle":
        tx0, ccx = left, left + length + gap + big
    else:
        ccx, tx0 = left + big, left + 2 * big + gap
    tx1 = tx0 + length
    out.append(("line", tx0, cy - small, tx1, cy - big, 0.25))
    out.append(("line", tx1, cy - big, tx1, cy + big, 0.25))
    out.append(("line", tx1, cy + big, tx0, cy + small, 0.25))
    out.append(("line", tx0, cy + small, tx0, cy - small, 0.25))
    out.append(("circle", ccx, cy, big, 0.25))
    out.append(("circle", ccx, cy, small, 0.25))
    return out


def template_svg(standard, sheet, values=None, title_block=True, layout=None, projection=None):
    """An original Fission 180 sheet as an SVG template for TechDraw: the frame, zone marks,
    the title block with editable fields (freecad:editable) and the projection symbol."""
    width, height = sheet_size(standard, sheet)
    body = []
    for prim in template_primitives(standard, sheet, values, title_block, layout, projection):
        if prim[0] == "line":
            _k, x1, y1, x2, y2, w = prim
            body.append(_line(x1, _svg_y(height, y1), x2, _svg_y(height, y2), w))
        elif prim[0] == "circle":
            _k, cx, cy, r, w = prim
            body.append(
                '<circle cx="%.3f" cy="%.3f" r="%.3f" fill="none" stroke="#000000" '
                'stroke-width="%.2f"/>' % (cx, _svg_y(height, cy), r, w)
            )
        elif prim[0] == "image":
            _k, x, y, w, h, data = prim
            body.append(
                '<image x="%.3f" y="%.3f" width="%.3f" height="%.3f" xlink:href="%s"/>'
                % (x, _svg_y(height, y + h), w, h, data)
            )
        else:
            _k, x, y, size, text, key, anchor = prim
            body.append(_text(x, _svg_y(height, y), size, text, key, anchor))
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" '
        'xmlns:xlink="http://www.w3.org/1999/xlink" '
        'xmlns:freecad="https://www.freecad.org/wiki/index.php?title=Svg_Namespace" '
        'version="1.1" width="%smm" height="%smm" viewBox="0 0 %s %s">\n'
        "<!-- Fission 180 drawing sheet %s %s (original artwork) -->\n"
        '<g id="fission180-sheet">\n%s\n</g>\n</svg>\n'
        % (
            _short(width),
            _short(height),
            _short(width),
            _short(height),
            standard,
            sheet,
            "\n".join(body),
        )
    )


# ------------------------------------------------------------------ labels
def next_label(used):
    """The next free section / detail letter: A, B, C... then AA, AB..."""
    taken = {str(u).strip().upper() for u in used if u}
    for letter in LABEL_LETTERS:
        if letter not in taken:
            return letter
    for first in LABEL_LETTERS:
        for second in LABEL_LETTERS:
            if first + second not in taken:
                return first + second
    return "?"


# ------------------------------------------------------------------ projected views
# The 8 places round a parent view, counter-clockwise from the right, and the view each one
# shows in third angle projection (ASME). First angle (ISO) mirrors them.
_THIRD_ANGLE_SECTORS = (
    "Right",
    "FrontTopRight",
    "Top",
    "FrontTopLeft",
    "Left",
    "FrontBottomLeft",
    "Bottom",
    "FrontBottomRight",
)
ISOMETRIC_KINDS = ("FrontTopRight", "FrontTopLeft", "FrontBottomLeft", "FrontBottomRight")


def projected_kind(dx, dy, projection, half_w=0.0, half_h=0.0):
    """Which projected view a mouse offset (dx, dy) from the parent view's centre makes
    (page mm, y up). Third angle: up shows the Top view; first angle: up shows the Bottom.

    The direction is measured from the parent view's box (half_w x half_h round its
    centre), not from its centre: straight beside the box is an orthographic view, beyond
    one of its corners the 45 degree sectors decide. Measured from the centre, the corner
    of a long flat view (a 200 x 7 mm drumstick) lay at 18 degrees and counted as "Right":
    a click there made nothing (book parity report, projects 21 + 22)."""
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return None
    ex = max(0.0, abs(dx) - max(0.0, half_w))
    ey = max(0.0, abs(dy) - max(0.0, half_h))
    if ex < 1e-9 and ey < 1e-9:
        ex, ey = abs(dx), abs(dy)  # over the box: the plain direction from its centre
    ex = ex if dx >= 0 else -ex
    ey = ey if dy >= 0 else -ey
    if projection == "First angle":
        ex, ey = -ex, -ey
    angle = math.degrees(math.atan2(ey, ex)) % 360.0
    sector = int(((angle + 22.5) % 360.0) // 45.0)
    return _THIRD_ANGLE_SECTORS[sector]


def projected_place(kind, projection):
    """The side of its parent a projected view of the kind `kind` stands on: (sx, sy), each
    -1, 0 or 1 (third angle: the Top view above, (0, 1); first angle: below)."""
    index = _THIRD_ANGLE_SECTORS.index(kind)
    angle = math.radians(index * 45.0)
    sx, sy = int(round(math.cos(angle))), int(round(math.sin(angle)))
    if projection == "First angle":
        sx, sy = -sx, -sy
    return sx, sy


def projected_offset(kind, dx, dy):
    """Where a projected view goes: orthographic views stay lined up with their parent
    (only the distance changes), isometric ones go where the mouse is."""
    if kind in ("Right", "Left"):
        return dx, 0.0
    if kind in ("Top", "Bottom"):
        return 0.0, dy
    return dx, dy


# The side of the paper each orthographic view is seen from, in its parent's paper axes.
_LOOK = {"Right": (1.0, 0.0), "Top": (0.0, 1.0), "Left": (-1.0, 0.0), "Bottom": (0.0, -1.0)}
_ISO = {
    "FrontTopRight": (1.0, 1.0),
    "FrontTopLeft": (-1.0, 1.0),
    "FrontBottomRight": (1.0, -1.0),
    "FrontBottomLeft": (-1.0, -1.0),
}


def projected_axes(parent_axes, kind):
    """TechDraw Direction and XDirection of a projected view of the kind `kind` (Right,
    Top, Left, Bottom or an isometric corner) made from a parent view with axes (X, Y, D)."""
    x, y, d = parent_axes
    if kind in _LOOK:
        look = _LOOK[kind]
        line = {"t": (-look[1], look[0]), "look": look}
        direction, xdir, _normal = section_axes(parent_axes, line)
        return direction, xdir
    sx, sy = _ISO.get(kind, (1.0, 1.0))
    direction = v_unit(v_add(v_add(v_mul(x, sx), v_mul(y, sy)), d))
    xdir = v_unit(v_add(v_mul(x, 1.0), v_mul(d, -sx)))
    return direction, xdir


def is_iso_kind(kind):
    """True for the projected views at the parent's corners (isometric)."""
    return kind in _ISO


def polygon_area(points):
    """Signed area of a closed polygon (counter-clockwise positive)."""
    area = 0.0
    for (x1, y1), (x2, y2) in zip(points, list(points[1:]) + list(points[:1])):
        area += x1 * y2 - x2 * y1
    return area / 2.0


def point_in_polygon(points, p):
    """True when the point p lies inside the closed polygon `points` (even-odd rule)."""
    x, y = p
    found = False
    for (x1, y1), (x2, y2) in zip(points, list(points[1:]) + list(points[:1])):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            found = not found
    return found


def outside(dx, dy, half_w, half_h, margin=2.0):
    """The mouse is out of the parent view's box (Fusion shows no projection over it)."""
    return abs(dx) > half_w + margin or abs(dy) > half_h + margin


# ------------------------------------------------------------------ vectors (3D tuples)
def v_add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def v_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def v_cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def v_unit(a):
    length = math.sqrt(v_dot(a, a))
    if length < 1e-12:
        return (0.0, 0.0, 0.0)
    return (a[0] / length, a[1] / length, a[2] / length)


def view_axes(direction, xdirection):
    """(X, Y, D) of a view: X across the paper, Y up the paper, D towards the viewer
    (TechDraw's Direction). X is made square to D."""
    d = v_unit(direction)
    x = v_sub(xdirection, v_mul(d, v_dot(xdirection, d)))
    x = v_unit(x)
    if x == (0.0, 0.0, 0.0):
        x = v_unit(v_cross((0.0, 0.0, 1.0), d)) or (1.0, 0.0, 0.0)
    y = v_cross(d, x)
    return x, y, d


def to_model(axes, centre, u, v):
    """A point of a view (unscaled, relative to the view's centre) in the model."""
    x, y, _d = axes
    return v_add(centre, v_add(v_mul(x, u), v_mul(y, v)))


def to_view(axes, centre, point):
    """A model point in a view's own coordinates (unscaled, from its centre)."""
    x, y, _d = axes
    rel = v_sub(point, centre)
    return v_dot(rel, x), v_dot(rel, y)


def hatch_lines(box, spacing, angle_deg=45.0):
    """Parallel lines at `angle_deg`, `spacing` apart (measured square to them), through
    the origin's family, long enough to cross the box (umin, vmin, umax, vmax): the
    hatching of a section's cut faces before it is trimmed to them."""
    umin, vmin, umax, vmax = box
    if spacing <= 0 or umax < umin or vmax < vmin:
        return []
    a = math.radians(angle_deg)
    d = (math.cos(a), math.sin(a))  # along the lines
    n = (-d[1], d[0])  # square to them
    corners = [(umin, vmin), (umin, vmax), (umax, vmin), (umax, vmax)]
    offsets = [c[0] * n[0] + c[1] * n[1] for c in corners]
    along = [c[0] * d[0] + c[1] * d[1] for c in corners]
    t0, t1 = min(along) - spacing, max(along) + spacing
    first = math.floor(min(offsets) / spacing)
    last = math.ceil(max(offsets) / spacing)
    lines = []
    for k in range(int(first), int(last) + 1):
        o = k * spacing
        base = (n[0] * o, n[1] * o)
        lines.append(
            (
                (base[0] + d[0] * t0, base[1] + d[1] * t0),
                (base[0] + d[0] * t1, base[1] + d[1] * t1),
            )
        )
    return lines


# ------------------------------------------------------------------ section views
def section_line(p1, p2, side, projection):
    """A section line from p1 to p2 (parent view coordinates, 2D) with the view to be
    placed on the side of the point `side`.

    Returns {"t": along the line, "n": towards where the view goes, "look": towards the
    viewer of the section (the arrows point the other way), "mid": the line's middle} or
    None when the line has no length. Third angle: the viewer stands on the side where the
    view goes (like a projected view); first angle: on the other side."""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    length = math.hypot(dx, dy)
    if length < 1e-9:
        return None
    t = (dx / length, dy / length)
    n = (-t[1], t[0])
    mid = ((p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0)
    if (side[0] - mid[0]) * n[0] + (side[1] - mid[1]) * n[1] < 0:
        n = (-n[0], -n[1])
    look = n if projection != "First angle" else (-n[0], -n[1])
    return {"t": t, "n": n, "look": look, "mid": mid, "length": length}


def simplify_line(points, tolerance_deg=0.5):
    """A cut line without the points in the middle of a straight run (a click on the way
    along a segment is no bend)."""
    pts = [tuple(p) for p in points]
    out = pts[:1]
    for i in range(1, len(pts)):
        if i + 1 < len(pts):
            a, b, c = out[-1], pts[i], pts[i + 1]
            d1 = math.atan2(b[1] - a[1], b[0] - a[0])
            d2 = math.atan2(c[1] - b[1], c[0] - b[0])
            diff = abs((d2 - d1 + math.pi) % (2 * math.pi) - math.pi)
            if diff < math.radians(tolerance_deg) and math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-9:
                continue
        out.append(pts[i])
    return out


def section_kind(points, tolerance_deg=1.0):
    """Fusion's section type from the cut line's points (parent view coordinates): Full
    (one straight segment), Half (two segments at a right angle), Offset (more segments,
    each square or parallel to the first), Aligned (a segment at another angle). None
    when two points coincide."""
    if len(points) < 2:
        return None
    points = simplify_line(points)
    dirs = []
    for a, b in zip(points, points[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        if math.hypot(dx, dy) < 1e-9:
            return None
        dirs.append(math.atan2(dy, dx))
    if len(dirs) == 1:
        return "Full"
    tol = math.radians(tolerance_deg)
    for angle in dirs[1:]:
        diff = (angle - dirs[0]) % (math.pi / 2.0)
        if min(diff, math.pi / 2.0 - diff) > tol:
            return "Aligned"
    return "Half" if len(dirs) == 2 else "Offset"


def section_axes(parent_axes, line):
    """TechDraw Direction and XDirection of a section view cut along `line`
    (section_line) through a parent view with axes (X, Y, D).

    The section view is a projected view turned about the cut line: on the paper the
    line keeps its own direction, and the side towards the viewer of the section shows
    what lies behind the parent view (-D)."""
    x, y, d = parent_axes
    t2, look = line["t"], line["look"]
    big_t = v_add(v_mul(x, t2[0]), v_mul(y, t2[1]))
    behind = v_mul(d, -1.0)
    # (t, look) is an orthonormal pair on the paper: paper x = t.x * t + look.x * look and
    # paper y = t.y * t + look.y * look; t stands for T in the model, look for behind.
    xdir = v_unit(v_add(v_mul(big_t, t2[0]), v_mul(behind, look[0])))
    ydir = v_unit(v_add(v_mul(big_t, t2[1]), v_mul(behind, look[1])))
    direction = v_unit(v_cross(xdir, ydir))
    normal = v_unit(v_add(v_mul(x, look[0]), v_mul(y, look[1])))
    return direction, xdir, normal


def section_offset(line, dx, dy):
    """A section view moves along its viewing side only, lined up with the parent."""
    n = line["n"]
    along = dx * n[0] + dy * n[1]
    return n[0] * along, n[1] * along


def section_position(parent_at, line, point):
    """Where a section view goes while it follows the pointer: under the pointer along its
    viewing side, lined up with the parent view's middle across it. (Measured from the cut
    line's middle instead, a cut near one end of a long part put the view that far beside
    the pointer: on top of its parent.)"""
    ox, oy = section_offset(line, point[0] - parent_at[0], point[1] - parent_at[1])
    return parent_at[0] + ox, parent_at[1] + oy


# ------------------------------------------------------------------ dimensions
LINEAR_TYPES = ("Distance", "DistanceX", "DistanceY")
_PARALLEL = math.radians(1.0)
_AXIS = math.radians(0.5)


def _direction(pick):
    (x1, y1), (x2, y2) = pick["p1"], pick["p2"]
    return x2 - x1, y2 - y1


def _is_horizontal(dx, dy):
    return (
        abs(math.atan2(dy, dx)) % math.pi < _AXIS or abs(abs(math.atan2(dy, dx)) - math.pi) < _AXIS
    )


def _is_vertical(dx, dy):
    return abs(abs(math.atan2(dy, dx)) - math.pi / 2.0) < _AXIS


def _span_type(p1, p2, place):
    """Two points: horizontal, vertical or aligned, as the place chosen for the text says
    (Fusion: move the mouse above or beside them)."""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    if abs(dy) < 1e-6:
        return "DistanceX"
    if abs(dx) < 1e-6:
        return "DistanceY"
    if place is None:
        return "Distance"
    x0, x1 = sorted((p1[0], p2[0]))
    y0, y1 = sorted((p1[1], p2[1]))
    px, py = place
    if x0 <= px <= x1 and not (y0 <= py <= y1):
        return "DistanceX"
    if y0 <= py <= y1 and not (x0 <= px <= x1):
        return "DistanceY"
    return "Distance"


def infer_dimension(picks, place=None):
    """The dimension Fusion's single Dimension command makes from what was clicked.

    picks: up to two dicts {"kind": "line" | "circle" | "arc" | "vertex" | "curve",
    "p1", "p2" (lines), "center", "radius" (circles and arcs), "point" (vertices)}.
    Returns {"type": TechDraw type, "use_centers": [index...]} (circles to be taken by
    their centre point), {"need": "more"} when one more pick is needed, or {"error": text}.
    """
    kinds = [p.get("kind") for p in picks]
    if not picks:
        return {"need": "more"}
    if len(picks) == 1:
        kind = kinds[0]
        if kind == "circle":
            return {"type": "Diameter", "use_centers": []}
        if kind == "arc":
            return {"type": "Radius", "use_centers": []}
        if kind == "line":
            dx, dy = _direction(picks[0])
            if _is_horizontal(dx, dy):
                return {"type": "DistanceX", "use_centers": []}
            if _is_vertical(dx, dy):
                return {"type": "DistanceY", "use_centers": []}
            return {"type": _span_type(picks[0]["p1"], picks[0]["p2"], place), "use_centers": []}
        if kind == "vertex":
            return {"need": "more"}
        return {"error": tr("This curve has no simple size: pick its end points instead.")}
    if len(picks) > 2:
        return {"error": tr("Pick one or two things for a dimension.")}
    a, b = picks
    ka, kb = kinds
    if ka == "line" and kb == "line":
        da, db = _direction(a), _direction(b)
        cross = da[0] * db[1] - da[1] * db[0]
        norms = math.hypot(*da) * math.hypot(*db)
        if norms < 1e-12:
            return {"error": tr("One of the lines has no length.")}
        angle = math.asin(max(-1.0, min(1.0, cross / norms)))
        if abs(angle) < _PARALLEL:
            if _is_horizontal(*da):
                return {"type": "DistanceY", "use_centers": []}
            if _is_vertical(*da):
                return {"type": "DistanceX", "use_centers": []}
            return {"type": "Distance", "use_centers": []}
        return {"type": "Angle", "use_centers": []}
    points = []
    centers = []
    for i, pick in enumerate(picks):
        kind = pick.get("kind")
        if kind == "vertex":
            points.append(pick["point"])
        elif kind in ("circle", "arc"):
            points.append(pick["center"])
            centers.append(i)
        elif kind == "line":
            points.append(None)
        else:
            return {"error": tr("This curve has no simple size: pick its end points instead.")}
    if None in points:
        line = picks[points.index(None)]
        dx, dy = _direction(line)
        if _is_horizontal(dx, dy):
            kind = "DistanceY"
        elif _is_vertical(dx, dy):
            kind = "DistanceX"
        else:
            kind = "Distance"
        return {"type": kind, "use_centers": centers}
    if math.hypot(points[1][0] - points[0][0], points[1][1] - points[0][1]) < 1e-6:
        return {"error": tr("Both picks are at the same point: pick two different places.")}
    return {"type": _span_type(points[0], points[1], place), "use_centers": centers}


DIAMETER_SIGN = "\u2300"  # the diameter sign drawn before a diameter's value


def dimension_format(units, standard, dim_type="Distance"):
    """TechDraw's FormatSpec: up to 2 decimals in mm, 3 in inches, no trailing zeros; a
    diameter starts with the diameter sign and a radius with R (Fusion: "\u230012", "R5")."""
    spec = "%.3w" if units == "in" else "%.2w"
    if dim_type == "Diameter":
        return DIAMETER_SIGN + spec
    if dim_type == "Radius":
        return "R" + spec
    return spec


def format_value(value_mm, units):
    """A length as the drawing shows it ("60", "12.5", "2.362")."""
    if units == "in":
        text = "%.3f" % (value_mm / MM_PER_IN)
    else:
        text = "%.2f" % value_mm
    text = text.rstrip("0").rstrip(".")
    if text in ("-0", ""):
        text = "0"
    return text


# ------------------------------------------------------------------ parts list
PARTS_COLUMNS = (
    ("Item", "ITEM", 12.0),
    ("Qty", "QTY", 12.0),
    ("PartNumber", "PART NUMBER", 46.0),
    ("Description", "DESCRIPTION", 46.0),
    ("Material", "MATERIAL", 34.0),
)
ROW_H = 7.0
TABLE_TEXT = 3.0


def parts_rows(components):
    """Parts-list rows from the components of a design, in their order: [{"name",
    "description", "material"}]. Same part numbers are one row with their count (Qty)."""
    rows = []
    by_name = {}
    for comp in components:
        name = comp.get("name") or ""
        if name in by_name:
            by_name[name]["Qty"] += 1
            by_name[name]["members"].append(comp.get("key", name))
            continue
        row = {
            "Item": len(rows) + 1,
            "Qty": 1,
            "PartNumber": name,
            "Description": comp.get("description") or "",
            "Material": comp.get("material") or "",
            "members": [comp.get("key", name)],
        }
        by_name[name] = row
        rows.append(row)
    return rows


# A Hole Table's columns (drawing_holetable.py): each hole's tag, its place from the table's
# origin and what it is (the Hole and Thread Note's words on one line).
HOLE_COLUMNS = (
    ("Tag", "TAG", 12.0),
    ("X", "X", 20.0),
    ("Y", "Y", 20.0),
    ("Size", "SIZE", 50.0),
)


def hole_tags(holes):
    """[(tag, u, v, size)] for holes [(u, v, size)] of a view: the same size the same letter
    (A, B ... in the order the sizes first come, reading the view from the top left), the
    holes of one size numbered in that order (A1, A2 ...)."""
    order = sorted(holes, key=lambda h: (-round(h[1], 3), round(h[0], 3)))
    letters = {}
    counts = {}
    out = []
    for u, v, size in order:
        if size not in letters:
            letters[size] = _column_letters(len(letters))
        counts[size] = counts.get(size, 0) + 1
        out.append(("%s%d" % (letters[size], counts[size]), u, v, size))
    return out


def _column_letters(index):
    """A, B ... Z, AA, AB ... (spreadsheet columns)."""
    text = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        text = chr(ord("A") + rest) + text
    return text


def hole_rows(tags, origin, fmt):
    """The Hole Table's rows from hole_tags, X and Y measured from `origin` (u, v)."""
    return [
        {"Tag": tag, "X": fmt(u - origin[0]), "Y": fmt(v - origin[1]), "Size": size}
        for tag, u, v, size in tags
    ]


# A revision table's columns (drawing_revisions.py) and revision letters: A, B, C ... without
# I, O, Q, S, X and Z (they read like numbers; ASME Y14.35), then AA, AB ...
REVISION_COLUMNS = (
    ("Rev", "REV", 12.0),
    ("Description", "DESCRIPTION", 70.0),
    ("Date", "DATE", 24.0),
    ("By", "BY", 20.0),
)
REVISION_LETTERS = [c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if c not in "IOQSXZ"]


def next_revision(revs):
    """The revision after the latest of `revs` (none: "A"): B after A, H after G (no I), AA
    after Y, AB after AA; numbered revisions count on (3 after 2)."""
    letters = REVISION_LETTERS
    revs = [str(r or "").strip().upper() for r in revs or []]
    revs = [r for r in revs if r]
    if not revs:
        return letters[0]
    if all(r.isdigit() for r in revs):
        return str(max(int(r) for r in revs) + 1)
    lettered = [r for r in revs if all(c in letters for c in r)]
    if not lettered:
        return letters[0]
    latest = max(lettered, key=lambda r: (len(r), r))
    digits = [letters.index(c) for c in latest]
    i = len(digits) - 1
    while i >= 0:
        if digits[i] + 1 < len(letters):
            digits[i] += 1
            return "".join(letters[d] for d in digits)
        digits[i] = 0
        i -= 1
    return letters[0] + "".join(letters[d] for d in digits)


TABLE_CHAR = 0.66  # a letter's width, as a share of the text height (osifont: 0.62, capitals 0.72)


def letter_count(text):
    """How many letters of ordinary width a text is: a Chinese, Japanese or Korean one counts as two (it is
    as wide as the font is high), the signs over and under Hindi and Arabic letters as none."""
    text = str(text)
    if not foreign(text):
        return len(text)
    return sum(2 if wide(c) else 0 if _sign(c) else 1 for c in text)


def foreign(text):
    """Chinese, Japanese, Korean, Hindi, Arabic... is in it: letters osifont has none of."""
    return any(ord(c) >= 0x0590 and (ord(c) < 0x1E00 or wide(c) or 0xFB1D <= ord(c) < 0xFF00) for c in text)


TURNED = "\u202b", "\u202c"  # (Unicode: what is between the two reads from right to left)


def note_line(line):
    """A note's line as TechDraw shall draw it: it takes every line as one from left to right, and the "M8" at
    the end of an Arabic sentence stood at its beginning."""
    line = said_line(line)
    first = next((unicodedata.bidirectional(c) for c in line if unicodedata.bidirectional(c) in ("L", "R", "AL")), "")
    return TURNED[0] + line + TURNED[1] if first in ("R", "AL") else line


def said_line(line):
    """The line as the person typed it."""
    line = str(line)
    return line[1:-1] if line[:1] == TURNED[0] and line[-1:] == TURNED[1] else line


def wide(char):
    return ord(char) >= 0x1100 and unicodedata.east_asian_width(char) in "WF"


def _sign(char):
    return ord(char) >= 0x0590 and unicodedata.category(char) in ("Mn", "Me", "Cf")


def fitted_columns(rows, columns=PARTS_COLUMNS, text=TABLE_TEXT):
    """The columns with each width grown to fit its longest text (and 1.5 mm each side) and
    its caption ("K-FACTOR" ran over its column)."""
    out = []
    for key, caption, width in columns:
        longest = max([letter_count(row.get(key, "")) for row in rows] + [0])
        need = max(
            longest * text * TABLE_CHAR + 3.0, letter_count(caption) * text * TABLE_CHAR + 3.0
        )
        out.append((key, caption, max(width, round(need, 1))))
    return tuple(out)


def table_layout(rows, columns=PARTS_COLUMNS, header_at_bottom=False, text=TABLE_TEXT):
    """Lines and texts of the parts-list table, origin at its top left corner, y up
    (everything below 0). Fusion flips the header to the bottom when the table sits in
    the lower half of the sheet; the items then count upwards from the header. A column is
    as wide as its widest text needs (a hardware part's "M3 x 10 Socket Head Cap Screw" ran
    over the DESCRIPTION column), never narrower than its standard width. text: its height."""
    columns = fitted_columns(rows, columns, text)
    row_h = max(ROW_H, 2.0 * text)
    foot = (row_h - text) / 2.0  # (the text in the middle of its row)
    width = sum(c[2] for c in columns)
    count = len(rows) + 1
    height = count * row_h
    lines = []
    texts = []
    for i in range(count + 1):
        y = -i * row_h
        lines.append((0.0, y, width, y, 0.5 if i in (0, count) else 0.25))
    x = 0.0
    for _key, _caption, w in columns:
        if x > 0.0:
            lines.append((x, 0.0, x, -height, 0.25))
        x += w
    lines.append((0.0, 0.0, 0.0, -height, 0.5))
    lines.append((width, 0.0, width, -height, 0.5))
    if header_at_bottom:
        header_slot = count - 1
        data_slots = list(range(count - 2, -1, -1))
    else:
        header_slot = 0
        data_slots = list(range(1, count))
    for slot, row in zip(data_slots, rows):
        x = 0.0
        y = -(slot + 1) * row_h + foot
        for key, _caption, w in columns:
            anchor = "middle" if key in ("Item", "Qty") else "start"
            tx = x + w / 2.0 if anchor == "middle" else x + 1.5
            texts.append((tx, y, text, str(row.get(key, "")), anchor))
            x += w
    x = 0.0
    y = -(header_slot + 1) * row_h + foot
    for _key, caption, w in columns:
        texts.append((x + w / 2.0, y, text, caption, "middle"))
        x += w
    return {"width": width, "height": height, "lines": lines, "texts": texts}


def corner_inside(frame, corner, size):
    """Where the top left corner of a table of `size` (w, h) clicked at `corner` goes so that
    the table lies inside `frame` (x0, y0, x1, y1): the click, unless the table would hang
    off the sheet there. A table bigger than the frame keeps its top left corner in sight."""
    x0, y0, x1, y1 = frame
    x = max(x0, min(corner[0], x1 - size[0]))
    y = min(y1, max(corner[1], y0 + size[1]))
    return x, y


def table_svg(layout):
    """The table as an SVG symbol (TechDraw DrawViewSymbol), its top left at (0, 0)."""
    width, height = layout["width"], layout["height"]
    body = []
    for x1, y1, x2, y2, w in layout["lines"]:
        body.append(_line(x1, -y1, x2, -y2, w))
    for x, y, size, text, anchor in layout["texts"]:
        body.append(
            '<text x="%.3f" y="%.3f" font-family="%s" font-size="%.2f" fill="#000000"%s>%s</text>'
            % (
                x,
                -y,
                FONT,
                size * FONT_SIZE,
                ' text-anchor="middle"' if anchor == "middle" else "",
                escape(text),
            )
        )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" version="1.1" width="%smm" height="%smm" '
        'viewBox="0 0 %s %s">\n%s\n</svg>\n'
        % (_short(width), _short(height), _short(width), _short(height), "\n".join(body))
    )


def balloon_spot(view_center, anchor, half_w, half_h, index, gap=12.0):
    """Where a balloon goes for a component shown at `anchor` (page mm): out of the view's
    box, away from its centre, staggered by index so balloons do not sit on each other."""
    dx, dy = anchor[0] - view_center[0], anchor[1] - view_center[1]
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        dx, dy = 1.0, 1.0
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    # leave the box along (ux, uy)
    tx = (half_w + gap) / abs(ux) if abs(ux) > 1e-9 else float("inf")
    ty = (half_h + gap) / abs(uy) if abs(uy) > 1e-9 else float("inf")
    reach = min(tx, ty)
    x = view_center[0] + ux * reach
    y = view_center[1] + uy * reach + (index % 3) * 2.0
    return x, y


BALLOON_SIZE = 18.0  # mm from one balloon to the next (TechDraw draws a 13.4 mm circle)
BALLOON_GAP = 12.0  # mm from the view's box to the middle of its balloons


def spread(values, lo, hi, step):
    """Places along a line for the sorted wanted places `values` so that neighbours are at
    least `step` apart, each as near its wanted place as that allows; inside lo..hi when
    they fit (centred on lo..hi when there are too many)."""
    if not values:
        return []
    out = [float(v) for v in values]
    for _ in range(200):
        moved = False
        for i in range(len(out) - 1):
            short = step - (out[i + 1] - out[i])
            if short > 1e-9:
                out[i] -= short / 2.0
                out[i + 1] += short / 2.0
                moved = True
        if not moved:
            break
    for i in range(1, len(out)):  # (whatever the relaxation left: never overlapping)
        out[i] = max(out[i], out[i - 1] + step)
    if out[-1] - out[0] > hi - lo:
        shift = (lo + hi) / 2.0 - (out[0] + out[-1]) / 2.0
    else:
        shift = max(0.0, lo - out[0]) - max(0.0, out[-1] - hi)
    return [v + shift for v in out]


def box_gap(box, point):
    """How far a point (x, y) is from a box (x0, y0, x1, y1) at least (0 inside it): the
    nearest edges of a view are looked for among the edges whose box is near, without
    measuring every edge (a balloon's arrow finding its part's edge again)."""
    x0, y0, x1, y1 = box
    dx = max(x0 - point[0], 0.0, point[0] - x1)
    dy = max(y0 - point[1], 0.0, point[1] - y1)
    return math.hypot(dx, dy)


def nearest_first(boxes, point, measure, count=8):
    """The `count` nearest items to `point` as [(distance, item)], nearest first:
    ``boxes`` is [(box, item)], ``measure(item)`` the exact distance (never less than its
    box's gap). Items whose box is further than the count-th nearest found are not
    measured."""
    order = sorted(((box_gap(box, point), i) for i, (box, _item) in enumerate(boxes)))
    found = []
    for gap, i in order:
        if len(found) >= count and gap > found[count - 1][0]:
            break
        item = boxes[i][1]
        found.append((measure(item), i, item))
        found.sort(key=lambda f: (f[0], f[1]))
    return [(d, item) for d, _i, item in found[:count]]


def moved_by_hand(written, now, tol=1e-6):
    """True when a balloon's arrow is no longer where Fission 180 last put it (``written``
    and ``now``: (x, y) in the view's units): a person dragged it, and it is attached where
    it points now instead of being put back."""
    if not written or now is None:
        return False
    return abs(written[0] - now[0]) > tol or abs(written[1] - now[1]) > tol


# TechDraw's leader leaves a balloon at its left or right with an elbow of 5 mm: two balloons side
# by side need room for both, or their leaders cross there (a welded frame, 2026-12-22)
BALLOON_ELBOW = 5.0
BALLOON_ROUND = 6.7  # mm, a balloon's radius
BALLOON_SIDES = ("left", "right", "bottom", "top")  # of two sides as near, the first


def balloon_layout(
    box,
    anchors,
    blocked=(),
    area=None,
    gap=BALLOON_GAP,
    size=BALLOON_SIZE,
    order=BALLOON_SIDES,
    runs=(),
):
    """Where the balloons of one view go so that none sits on another: a list of (x, y),
    one per anchor (page mm; `anchors` are the points the arrows start at, on the view).

    Each balloon goes out of the view's `box` (x0, y0, x1, y1) on the side nearest its
    anchor that has room: a side is passed over when another view (`blocked`, rectangles)
    or the edge of `area` is nearer than a balloon needs, or when it is full (twelve balloons of
    a small view ran off the sheet on one side): a side reaches past the view's ends as far as
    nothing is in the way. Along a side the balloons keep
    the order of their anchors (so the leaders do not cross) and at least `size` between
    their middles. With no free side at all the nearest side is used all the same. Two leaders
    that would still cross (of different sides) change places. `runs`: for each anchor "level"
    or "upright" when its edge runs so (else None): a leader that would lie along its edge comes
    from further on instead (nobody saw which line it pointed at)."""
    x0, y0, x1, y1 = box
    need = gap + size / 2.0 + 1.0
    strips = {
        "left": (x0 - need, y0, x0, y1),
        "right": (x1, y0, x1 + need, y1),
        "bottom": (x0, y0 - need, x1, y0),
        "top": (x0, y1, x1, y1 + need),
    }

    def free(side):
        strip = strips[side]
        if area is not None and (
            strip[0] < area[0] or strip[1] < area[1] or strip[2] > area[2] or strip[3] > area[3]
        ):
            return False
        return not any(rects_overlap(strip, other) for other in blocked)

    usable = [side for side in order if free(side)] or list(order)

    def reach(side):
        """From where to where balloons can stand along a side: its own length and on to the
        first thing in the way, or the area's edge."""
        upright = side in ("left", "right")
        k = 1 if upright else 0
        lo, hi = box[k], box[k + 2]
        if area is None:
            return lo, hi
        lane = strips[side]
        low, high = min(area[k] + size / 2.0, lo), max(area[k + 2] - size / 2.0, hi)
        for other in blocked:
            across = 1 - k
            if other[across] < lane[across + 2] and other[across + 2] > lane[across]:
                if other[k] >= hi - 1e-9:
                    high = max(hi, min(high, other[k] - size / 2.0))
                elif other[k + 2] <= lo + 1e-9:
                    low = min(lo, max(low, other[k + 2] + size / 2.0))
        if not upright:  # (not into the corners the balloons at the left and right may take)
            low = x0 - gap + size if "left" in usable else low
            high = x1 + gap - size if "right" in usable else high
        return low, high

    ways = {side: reach(side) for side in order}
    pitch = {s: size if s in ("left", "right") else size + 2.0 * BALLOON_ELBOW for s in order}
    room = {s: int(max(0.0, ways[s][1] - ways[s][0]) / pitch[s] + 1e-6) + 1 for s in order}
    wishes = []
    for i, (ax, ay) in enumerate(anchors):
        distance = {"left": ax - x0, "right": x1 - ax, "bottom": ay - y0, "top": y1 - ay}
        near = sorted(usable, key=lambda side: (round(distance[side], 3), order.index(side)))
        wishes.append((round(distance[near[0]], 3), i, near))
    if area is None:
        room = dict.fromkeys(order, len(anchors))  # (no paper to run off)
    chosen = [None] * len(anchors)
    for _near, i, near in sorted(wishes):  # (the nearest of all have the first choice)
        side = next((s for s in near if room[s] > 0), near[0])
        chosen[i] = side
        room[side] -= 1
    spots = [None] * len(anchors)
    for side in sorted(order, key=lambda s: s not in ("left", "right")):
        members = [i for i in range(len(anchors)) if chosen[i] == side]
        if not members:
            continue
        upright = side in ("left", "right")  # the balloons stand above one another
        along = 1 if upright else 0
        members.sort(key=lambda i: (anchors[i][along], i))
        lo, hi = (y0, y1) if upright else (x0, x1)
        step = size if upright else size + 2.0 * BALLOON_ELBOW
        wanted = {i: anchors[i][along] for i in members}
        for i in members:
            if i < len(runs) and runs[i] == ("level" if upright else "upright"):
                aside = size if upright else size + 2.0 * BALLOON_ELBOW
                wanted[i] += aside if wanted[i] < (lo + hi) / 2.0 else -aside
        members.sort(key=lambda i: (wanted[i], i))
        line = {"left": x0 - gap, "right": x1 + gap, "bottom": y0 - gap, "top": y1 + gap}[side]
        if (len(members) - 1) * step > hi - lo:
            lo, hi = ways[side]
        if not upright:  # (an upright row that reaches past the corner stands in the way there)
            beside = [s[0] for s in spots if s and abs(s[1] - line) < size]
            lo = max([lo] + [x + size for x in beside if x < x0])
            hi = min([hi] + [x - size for x in beside if x > x1])
        places = spread([wanted[i] for i in members], lo, hi, step)
        places = _off_the_rest(places, line, upright, step, blocked, area)
        for i, value in zip(members, places):
            spots[i] = (line, value) if upright else (value, line)
    return _uncrossed(anchors, spots)


def _cross(a, b, c, d):
    """The lines a-b and c-d cross (between their ends)."""

    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def _uncrossed(anchors, spots):
    """The same spots, given out so that no two leaders cross. Two crossing lines that swap
    their ends get shorter together, so this comes to an end. Then the bends TechDraw draws beside
    the balloons: a swap that leaves fewer real crossings, and none of the straight lines."""
    spots = list(spots)
    count = len(spots)
    pairs = [(i, j) for i in range(count) for j in range(i + 1, count)]
    for _ in range(count * count + 1):
        moved = False
        for i, j in pairs:
            if _cross(anchors[i], spots[i], anchors[j], spots[j]):
                spots[i], spots[j] = spots[j], spots[i]
                moved = True
        if not moved:
            break

    def lines(i, given):
        side = 1.0 if anchors[i][0] >= given[i][0] else -1.0
        bend = (given[i][0] + side * (BALLOON_ROUND + BALLOON_ELBOW), given[i][1])
        return (anchors[i], bend), (bend, given[i])

    def crossings(given):
        bent = straight = 0
        for i, j in pairs:
            straight += _cross(anchors[i], given[i], anchors[j], given[j])
            bent += any(_cross(*p, *q) for p in lines(i, given) for q in lines(j, given))
        return bent, straight

    bent, straight = crossings(spots) if count <= 20 else (0, 0)  # (more would take long)
    while bent:
        for i, j in pairs:
            other = list(spots)
            other[i], other[j] = other[j], other[i]
            now = crossings(other)
            if now[0] < bent and now[1] <= straight:
                spots, bent, straight = other, now[0], now[1]
                break
        else:
            break
    return spots


def _off_the_rest(places, line, upright, size, blocked, area):
    """A row of balloons longer than its side of the view runs on past the view's corner, there
    onto a parts list or another view: the whole row moves along, the shortest way, to where it
    covers nothing. (No such place: as it was.)"""
    half = size / 2.0

    def clear(shift):
        ends = (min(places) - half + shift, max(places) + half + shift)
        rect = (
            (line - half, ends[0], line + half, ends[1])
            if upright
            else (ends[0], line - half, ends[1], line + half)
        )
        if area is not None and (
            rect[0] < area[0] or rect[1] < area[1] or rect[2] > area[2] or rect[3] > area[3]
        ):
            return False
        return not any(rects_overlap(rect, other) for other in blocked)

    for step in range(0, 40):
        for shift in (2.0 * step, -2.0 * step):
            if clear(shift):
                return [p + shift for p in places]
    return places


# ------------------------------------------------------------------ DXF (R12) writer
# The signs every CAD program knows by a code of its own in a DXF's texts.
DXF_SIGNS = (("\u2300", "%%c"), ("\u00b0", "%%d"), ("\u00b1", "%%p"))


# the fonts of Windows a DXF names for texts its readers' own stroke font has no letters for
DXF_FONTS = {"zh-CN": "simsun.ttc", "ja": "msgothic.ttc", "ko": "malgun.ttf", "hi": "nirmala.ttf", "ar": "arial.ttf"}


def dxf_string(text):
    """A text as an R12 DXF holds it: plain ASCII, on one line. (The file says no code page and
    each program assumes its own: UTF-8 letters came out as strange signs, "\u230010" too.)"""
    out = "".join(c if c.isprintable() else " " for c in str(text))
    for sign, code in DXF_SIGNS:
        out = out.replace(sign, code)
    return "".join(
        c if ord(c) < 128 else "".join("\\U+%04X" % unit for unit in _utf16(c)) for c in out
    )


def _utf16(char):
    data = char.encode("utf-16-be")
    return [data[i] * 256 + data[i + 1] for i in range(0, len(data), 2)]


def dxf_words(text):
    """What a DXF's text says (dxf_string() read back)."""

    def letters(match):
        units = [int(u, 16) for u in re.findall(r"\\U\+([0-9A-Fa-f]{4})", match.group(0))]
        data = b"".join(bytes((u >> 8, u & 255)) for u in units)
        return data.decode("utf-16-be", "replace")

    out = re.sub(r"(?:\\U\+[0-9A-Fa-f]{4})+", letters, text)
    for sign, code in DXF_SIGNS:
        out = out.replace(code, sign)
    return out


class DxfWriter:
    """A small DXF writer (AutoCAD R12 / AC1009: no handles, read by every CAD program).
    Everything is given in millimetres; the file's numbers are in `unit` ("mm", "in"...)."""

    LINETYPES = {  # no-tr: begin
        "CONTINUOUS": ("Solid line", []),
        "HIDDEN": ("Hidden __ __ __", [3.0, -1.5]),
        "CENTER": ("Center ____ _ ____", [12.0, -3.0, 2.0, -3.0]),
    }  # no-tr: end

    # R12 has no header variable for units ($MEASUREMENT and $INSUNITS came with AutoCAD
    # 2000, AC1015): a comment says it for people and for Fission 180's own Insert DXF
    UNITS_COMMENT = "Fission 180 DXF: units %s (1 drawing unit = 1 %s)"  # no-tr
    UNITS = {
        "mm": ("millimetres", 1.0),
        "cm": ("centimetres", 10.0),
        "m": ("metres", 1000.0),
        "in": ("inches", 25.4),
        "ft": ("feet", 304.8),
    }

    def __init__(self, limits=None, unit="mm"):
        self.unit = unit if unit in self.UNITS else "mm"
        self.layers = {}
        self.styles = {}  # a text style -> its font (DXF_FONTS)
        self.entities = []
        self.limits = limits  # (width, height) of the sheet: $LIMMIN / $LIMMAX

    def layer(self, name, color=7, linetype="CONTINUOUS"):
        self.layers.setdefault(name, (color, linetype))
        return name

    def line(self, x1, y1, x2, y2, layer="0"):
        self.layer(layer)
        self.entities.append(
            ("LINE", [(8, layer), (10, x1), (20, y1), (30, 0.0), (11, x2), (21, y2), (31, 0.0)])
        )

    def circle(self, cx, cy, r, layer="0"):
        self.layer(layer)
        self.entities.append(("CIRCLE", [(8, layer), (10, cx), (20, cy), (30, 0.0), (40, r)]))

    def arc(self, cx, cy, r, start_deg, end_deg, layer="0"):
        """Counter-clockwise from start to end (degrees)."""
        self.layer(layer)
        self.entities.append(
            (
                "ARC",
                [
                    (8, layer),
                    (10, cx),
                    (20, cy),
                    (30, 0.0),
                    (40, r),
                    (50, start_deg % 360.0),
                    (51, end_deg % 360.0),
                ],
            )
        )

    def text(self, x, y, height, value, layer="0", align="left", rotation=0.0):
        self.layer(layer)
        style = self._style_for(value)
        value = dxf_string(value)
        codes = [(8, layer), (10, x), (20, y), (30, 0.0), (40, height), (1, value)]
        if style:
            codes.append((7, style))
        if rotation:
            codes.append((50, rotation))
        if align in ("center", "middle"):
            codes += [(72, 1), (11, x), (21, y), (31, 0.0)]
        elif align == "right":
            codes += [(72, 2), (11, x), (21, y), (31, 0.0)]
        self.entities.append(("TEXT", codes))

    def _style_for(self, value):
        """The text style of a Chinese, Arabic... text ("" for others: they name none). Without one
        AutoCAD writes them in its stroke font, which has Latin letters only: a row of "?"."""
        if not foreign(str(value)):
            return ""
        from . import language_fonts

        code = (language_fonts.codes_of(str(value)) or [""])[0]
        if code not in DXF_FONTS:
            return ""
        name = "FONT_" + code.replace("-", "_").upper()
        self.styles[name] = DXF_FONTS[code]
        return name

    def solid(self, points, layer="0"):
        """A filled triangle or quad (arrow heads)."""
        self.layer(layer)
        pts = list(points)
        if len(pts) == 3:
            pts.append(pts[2])
        codes = [(8, layer)]
        for i, (x, y) in enumerate(pts[:4]):
            codes += [(10 + i, x), (20 + i, y), (30 + i, 0.0)]
        self.entities.append(("SOLID", codes))

    def polyline(self, points, layer="0", closed=False):
        """As separate LINE entities (every reader takes them)."""
        pts = list(points)
        for a, b in zip(pts, pts[1:]):
            self.line(a[0], a[1], b[0], b[1], layer)
        if closed and len(pts) > 2:
            self.line(pts[-1][0], pts[-1][1], pts[0][0], pts[0][1], layer)

    @staticmethod
    def _pair(code, value):
        if isinstance(value, float):
            value = ("%.6f" % value).rstrip("0").rstrip(".") if value == value else "0"
            if value in ("-0", ""):
                value = "0"
        return "%3d\n%s\n" % (code, value)

    def extents(self):
        """(xmin, ymin, xmax, ymax) in mm of what the entities draw, or None when there are
        none (a text counts by its insertion point)."""
        xs, ys = [], []
        for kind, codes in self.entities:
            values = {}
            for code, value in codes:
                values.setdefault(code, []).append(value)
            try:
                if kind in ("CIRCLE", "ARC"):
                    cx, cy, r = float(values[10][0]), float(values[20][0]), float(values[40][0])
                    if kind == "CIRCLE":
                        xs += [cx - r, cx + r]
                        ys += [cy - r, cy + r]
                        continue
                    a, b = float(values[50][0]) % 360.0, float(values[51][0]) % 360.0
                    sweep = (b - a) % 360.0 or 360.0
                    angles = [a, a + sweep] + [
                        q for q in (0.0, 90.0, 180.0, 270.0, 360.0, 450.0, 540.0, 630.0)
                        if a < q < a + sweep
                    ]
                    for angle in angles:
                        xs.append(cx + r * math.cos(math.radians(angle)))
                        ys.append(cy + r * math.sin(math.radians(angle)))
                    continue
                for xc in (10, 11, 12, 13):
                    for x, y in zip(values.get(xc, []), values.get(xc + 10, [])):
                        xs.append(float(x))
                        ys.append(float(y))
            except (KeyError, IndexError, TypeError, ValueError):
                continue
        if not xs:
            return None
        return min(xs), min(ys), max(xs), max(ys)

    def to_text(self):
        out = []
        p = out.append
        words, per = self.UNITS[self.unit]

        def size(code, value):
            """A length, in the file's unit."""
            return self._pair(code, float(value) / per)

        p(self._pair(999, self.UNITS_COMMENT % (words, self.unit)))
        p(self._pair(0, "SECTION") + self._pair(2, "HEADER"))
        p(self._pair(9, "$ACADVER") + self._pair(1, "AC1009"))
        p(self._pair(9, "$INSBASE"))
        p(self._pair(10, 0.0) + self._pair(20, 0.0) + self._pair(30, 0.0))
        box = self.extents()
        if box is not None:
            p(self._pair(9, "$EXTMIN"))
            p(size(10, box[0]) + size(20, box[1]) + self._pair(30, 0.0))
            p(self._pair(9, "$EXTMAX"))
            p(size(10, box[2]) + size(20, box[3]) + self._pair(30, 0.0))
        if self.limits:
            p(self._pair(9, "$LIMMIN") + self._pair(10, 0.0) + self._pair(20, 0.0))
            p(self._pair(9, "$LIMMAX"))
            p(size(10, self.limits[0]) + size(20, self.limits[1]))
        p(self._pair(0, "ENDSEC"))
        p(self._pair(0, "SECTION") + self._pair(2, "TABLES"))
        p(self._pair(0, "TABLE") + self._pair(2, "LTYPE") + self._pair(70, len(self.LINETYPES)))
        for name, (desc, pattern) in self.LINETYPES.items():
            p(self._pair(0, "LTYPE") + self._pair(2, name) + self._pair(70, 0))
            p(self._pair(3, desc) + self._pair(72, 65) + self._pair(73, len(pattern)))
            p(size(40, sum(abs(x) for x in pattern)))
            for item in pattern:
                p(size(49, item))
        p(self._pair(0, "ENDTAB"))
        layers = dict(self.layers)
        layers.setdefault("0", (7, "CONTINUOUS"))
        p(self._pair(0, "TABLE") + self._pair(2, "LAYER") + self._pair(70, len(layers)))
        for name, (color, linetype) in layers.items():
            p(self._pair(0, "LAYER") + self._pair(2, name) + self._pair(70, 0))
            p(self._pair(62, color) + self._pair(6, linetype))
        p(self._pair(0, "ENDTAB"))
        if self.styles:
            p(self._pair(0, "TABLE") + self._pair(2, "STYLE") + self._pair(70, len(self.styles)))
            for name, file in self.styles.items():
                p(self._pair(0, "STYLE") + self._pair(2, name) + self._pair(70, 0) + self._pair(40, 0.0))
                p(self._pair(41, 1.0) + self._pair(50, 0.0) + self._pair(71, 0) + self._pair(42, 2.5))
                p(self._pair(3, file) + self._pair(4, ""))
            p(self._pair(0, "ENDTAB"))
        p(self._pair(0, "ENDSEC"))
        p(self._pair(0, "SECTION") + self._pair(2, "ENTITIES"))
        for kind, codes in self.entities:
            p(self._pair(0, kind))
            for code, value in codes:
                # (10 to 39 places, 40 a radius or a text's height, but a spline's knots)
                length = 10 <= code < 40 or (code == 40 and kind != "SPLINE")
                p(size(code, value) if length else self._pair(code, value))
        p(self._pair(0, "ENDSEC") + self._pair(0, "EOF"))
        return "".join(out)


def read_dxf_entities(text):
    """[(kind, {code: [values]})] of a DXF's ENTITIES section (for tests and checks)."""
    lines = [line.strip() for line in text.splitlines()]
    pairs = []
    for i in range(0, len(lines) - 1, 2):
        try:
            pairs.append((int(lines[i]), lines[i + 1]))
        except ValueError:
            continue
    entities = []
    inside = False
    current = None
    for idx, (code, value) in enumerate(pairs):
        if code == 2 and value == "ENTITIES" and idx and pairs[idx - 1] == (0, "SECTION"):
            inside = True
            continue
        if not inside:
            continue
        if code == 0:
            if current is not None:
                entities.append(current)
                current = None
            if value in ("ENDSEC", "EOF"):
                inside = False
                continue
            current = (value, {})
        elif current is not None:
            current[1].setdefault(code, []).append(dxf_words(value) if code == 1 else value)
    if current is not None:
        entities.append(current)
    return entities


# ------------------------------------------------------------------ centre mark patterns
def pattern_shape(points, tolerance=1e-3):
    """What the centres of a pattern of holes lie on: ("line", a, b) for two or more on one
    straight line (a, b: its outermost centres), ("circle", centre, radius) for three or
    more on one circle (a bolt circle), None when they are neither (or fewer than two)."""
    pts = []
    for p in points:
        q = (float(p[0]), float(p[1]))
        if all(math.hypot(q[0] - o[0], q[1] - o[1]) > tolerance for o in pts):
            pts.append(q)
    if len(pts) < 2:
        return None
    a = pts[0]
    b = max(pts, key=lambda p: math.hypot(p[0] - a[0], p[1] - a[1]))
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    off = [abs((p[0] - a[0]) * uy - (p[1] - a[1]) * ux) for p in pts]
    if max(off) <= tolerance:
        along = sorted(pts, key=lambda p: (p[0] - a[0]) * ux + (p[1] - a[1]) * uy)
        return ("line", along[0], along[-1])
    if len(pts) < 3:
        return None
    # the circle through the first centre, the one farthest from it and the one farthest
    # from the line between those two
    c = pts[off.index(max(off))]
    d = 2.0 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
    if abs(d) < 1e-12:
        return None
    aa, bb, cc = a[0] ** 2 + a[1] ** 2, b[0] ** 2 + b[1] ** 2, c[0] ** 2 + c[1] ** 2
    cx = (aa * (b[1] - c[1]) + bb * (c[1] - a[1]) + cc * (a[1] - b[1])) / d
    cy = (aa * (c[0] - b[0]) + bb * (a[0] - c[0]) + cc * (b[0] - a[0])) / d
    radius = math.hypot(a[0] - cx, a[1] - cy)
    if any(abs(math.hypot(p[0] - cx, p[1] - cy) - radius) > tolerance for p in pts):
        return None
    return ("circle", (cx, cy), radius)


# ------------------------------------------------------------------ balloons: renumber, align
def renumbered(items, old, new):
    """Item numbers after the row numbered `old` is given `new`: the row that had `new`
    takes `old` (numbers stay one of a kind). items: {key: number}; a copy is returned."""
    out = dict(items)
    first = [k for k, v in out.items() if v == old]
    second = [k for k, v in out.items() if v == new]
    if not first or old == new:
        return out
    out[first[0]] = new
    if second:
        out[second[0]] = old
    return out


def aligned(spots, line_at):
    """Balloon places lined up: on a level line through y = line_at[1] when they are spread
    more sideways than upwards, on an upright line through x = line_at[0] otherwise. Each
    keeps its other coordinate. Returns (the new places, "horizontal" | "vertical")."""
    if not spots:
        return [], "horizontal"
    xs = [p[0] for p in spots]
    ys = [p[1] for p in spots]
    if max(xs) - min(xs) >= max(ys) - min(ys):
        return [(x, line_at[1]) for x, _y in spots], "horizontal"
    return [(line_at[0], y) for _x, y in spots], "vertical"


# ------------------------------------------------------------------ a table as CSV
def csv_text(cells):
    """Rows of text as CSV (commas; a cell with a comma, a quote or a line break in
    quotes), lines ending CR LF as spreadsheets write them."""
    import csv
    import io

    handle = io.StringIO()
    writer = csv.writer(handle, lineterminator="\r\n")
    for row in cells:
        writer.writerow(["" if cell is None else str(cell) for cell in row])
    return handle.getvalue()


def same_color(a, b):
    """True when colours a and b are one colour as FreeCAD keeps it: 0-255 a channel (a colour
    saved as 0.13 comes back 33/255 = 0.1294). Only the channels both have are compared (an
    (r, g, b) and an (r, g, b, a)); None or junk: False."""
    try:
        a, b = tuple(a), tuple(b)
        n = min(len(a), len(b))
        return n >= 3 and all(int(round(float(x) * 255)) == int(round(float(y) * 255)) for x, y in zip(a[:n], b[:n]))
    except (TypeError, ValueError):
        return False
