# SPDX-License-Identifier: LGPL-2.1-or-later
"""Document Settings of a drawing (Fusion: the browser's Document Settings; no Qt): what every
sheet of it shares: text height, decimals, zeros, units shown, the second unit, line widths and
the projection. The dialog is drawing_settings_ui.py.

They are kept on the drawing's first sheet (PROP, JSON). A drawing made before there were any has
none, and looks as it did: KEEP below. A dimension's own settings (drawing_dims_core) go before
these. What new drawings start with is a preference of the user (new_defaults).
"""

import json
import math

import FreeCAD as App

from . import drawing
from . import drawing_dims_core as dc
from . import log, warn
from .i18n import tjoin, tr

PROP = "Fission180DrawingSettings"
PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Drawing"  # no-tr
TEXT_HEIGHTS = (1.8, 2.5, 3.5, 5.0, 7.0)  # mm (ISO 3098; Fusion offers 1.8 to 7)
LINE_WIDTHS = (0.25, 0.35, 0.5, 0.7, 1.0)  # mm of a visible edge; thin lines are half (ISO 128)
PROJECTIONS = (tr("First angle"), tr("Third angle"))
BALLOON = 10.0 / 7.0  # an item number is written bigger than a dimension (ISO 6433): 5 to 3.5
LEVEL_ARROW = 5.0  # mm an arrow and its air take beside a number in its line (ASME)
DIGIT = 0.56  # a digit's width by its height in osifont
LOWEST, HIGHEST = 1.0, 25.0  # mm, a text height
LAYOUTS = ("", "Aligned", "Level")  # how dimensions are laid out ("": as the standard does)
STYLES = {"Aligned": "ISO Oriented", "Level": "ASME Inlined"}  # TechDraw's names
ROUND_STYLES = {"Aligned": "ISO Oriented", "Level": "ASME Referencing"}  # radius and diameter
DEFAULTS = dict(dc.DOCUMENT, text=3.5, line=0.5, projection="", layout="")
# (a drawing without settings: notes 3.5 mm as they were, dimensions and lines left alone)
KEEP = dict(DEFAULTS, text=None, line=None)


def _main(page):
    from . import drawing_sheets

    return drawing_sheets.main_page(page)


def clean(data):
    """Settings made safe: unknown keys dropped, every value one that can be drawn. Raises
    DrawingError with what is wrong."""
    out = dict(DEFAULTS)
    for key, value in (data or {}).items():
        if key in out:
            out[key] = value
    for key, low, high, no_number, not_between in (
        (
            "text",
            LOWEST,
            HIGHEST,
            tr("The text height is a number of millimetres."),
            tr("Choose a text height between {low} and {high} mm (it is measured on the paper).", low="%g" % LOWEST, high="%g" % HIGHEST),
        ),
        (
            "line",
            0.05,
            3.0,
            tr("The line width is a number of millimetres."),
            tr("Choose a line width between {low} and {high} mm (it is measured on the paper).", low="0.05", high="3"),
        ),
    ):
        if out[key] is None:
            continue
        try:
            out[key] = float(out[key])
        except (TypeError, ValueError):
            raise drawing.DrawingError(no_number)
        if not low <= out[key] <= high:
            raise drawing.DrawingError(not_between)
    for key in ("linear", "angular", "alt_precision"):
        if out[key] not in dc.PRECISIONS:
            raise drawing.DrawingError(
                tr("{given} is no precision: choose one of {precisions}.", given="%r" % (out[key],), precisions=tjoin(", ", dc.PRECISIONS))
            )
    for key in ("leading", "trailing", "units_shown", "alternate"):
        out[key] = bool(out[key])
    if out["fraction"] not in dc.FRACTIONS:
        raise drawing.DrawingError(
            tr("{given} is no fraction of an inch: choose one of {fractions}.", given="%r" % (out["fraction"],), fractions=", ".join(dc.FRACTIONS[1:]))
        )
    if out["layout"] not in LAYOUTS:
        raise drawing.DrawingError(tr("Lay dimensions out by the standard, Aligned or Level."))
    if out["projection"] not in ("",) + PROJECTIONS:
        raise drawing.DrawingError(tr("Choose first angle or third angle."))
    return out


def settings(page):
    """The settings of the drawing a sheet belongs to."""
    if page is None:
        return dict(KEEP)
    text = drawing._get(_main(page), PROP, "")
    if not text:
        return dict(KEEP)
    try:
        return clean(json.loads(text))
    except Exception as exc:
        warn("settings of drawing %s cannot be read: %s" % (page.Label, exc))
        return dict(KEEP)


def text_height(page):
    """How high the drawing's notes and symbols are written (mm)."""
    return settings(page)["text"] or DEFAULTS["text"]


def table_text(obj):
    """How high the text of a table (or of the tables of a sheet) is written (mm): as the notes;
    3 mm in a drawing made before it had settings, as it was."""
    return settings(drawing.page_of(obj))["text"] or drawing.core.TABLE_TEXT


def _table_corners(page):
    """{table: its top left corner on the sheet}"""
    from . import drawing_tools

    found = {}
    for obj in drawing.annotations(page):
        if drawing_tools._is_table(obj):
            x0, _y0, _x1, y1 = drawing_tools.table_rect(obj)
            found[obj.Name] = (x0, y1)
    return found


def _draw_tables(page, corners):
    """The tables again, their text as high as the settings say, their top left where it was (a
    revision table its top right)."""
    from . import drawing_configtable, drawing_holetable, drawing_revisions, flatpattern_drawing

    ways = {
        "PartsList": drawing.table_layout_of,
        "HoleTable": drawing_holetable.layout_of,
        "RevisionTable": drawing_revisions.layout_of,
        "ConfigurationTable": drawing_configtable.layout_of,
    }
    for name, corner in corners.items():
        table = page.Document.getObject(name)
        way = ways.get(drawing.kind(table))
        if way is not None:
            layout, corner = way(table)
        else:
            layout = flatpattern_drawing.layout_of(table)
        table.Symbol = drawing.core.table_svg(layout)
        table.X = corner[0] + layout["width"] / 2.0
        table.Y = corner[1] - layout["height"] / 2.0


def level(page):
    """Dimension texts are level, in their lines (ASME Y14.5), not along them (ISO 129-1). A
    drawing made before it had settings keeps the ISO way it was drawn in."""
    now = settings(page)
    if now["layout"]:
        return now["layout"] == "Level"
    return now["text"] is not None and drawing.standard_of(page) == "ASME"


def projection_for(page, standard):
    """The projection a sheet of a standard has in this drawing."""
    return settings(page)["projection"] or drawing.core.projection_of(standard)


def store(page, data):
    drawing._add(_main(page), "App::PropertyString", PROP, json.dumps(clean(data), sort_keys=True))


def set_settings(page, data):
    """New settings for a drawing: every sheet shows them. Text a person gave another height of
    its own keeps it."""
    from . import drawing_annot, drawing_sheets

    before = text_height(page)
    data = clean(dict(settings(page), **data))
    corners = [_table_corners(sheet) for sheet in drawing_sheets.sheets(page)]
    tables = table_text(page)
    store(page, data)
    now = text_height(page)
    for sheet, tops in zip(drawing_sheets.sheets(page), corners):
        if table_text(page) != tables:
            _draw_tables(sheet, tops)
        drawing_sheets.set_projection(sheet, projection_for(sheet, drawing.standard_of(sheet)))
        for obj in drawing.annotations(sheet):
            if obj.TypeId == drawing.ANNOTATION and now != before:
                if abs(drawing._value(obj.TextSize) - before) < 1e-6:
                    obj.TextSize = now
            elif drawing_annot.is_annotation(obj):
                drawing_annot.render(obj)
        drawing.refresh_dimensions(sheet)
        apply_looks(sheet)
    log("settings of drawing %s: %s" % (_main(page).Label, json.dumps(data, sort_keys=True)))
    return data


def size_of(obj):
    """How high a dimension's or balloon's text is on the sheet (mm)."""
    try:
        return float(drawing._value(obj.ViewObject.Fontsize))
    except Exception:
        high = text_height(drawing.page_of(obj))
        return high * BALLOON if obj.TypeId == drawing.BALLOON else high


def apply_looks(page):
    """Text heights of dimensions and balloons, line widths of views: they are kept by the
    window's side of FreeCAD (nothing to do without it)."""
    if not App.GuiUp:
        return
    now = settings(page)
    for obj in drawing.annotations(page):
        if now["text"] and obj.TypeId in (drawing.DIMENSION, drawing.BALLOON):
            if obj.TypeId == drawing.DIMENSION:
                _lay_out(obj, "Level" if level(page) else "Aligned")
            size = now["text"] * (BALLOON if obj.TypeId == drawing.BALLOON else 1.0)
            _set(obj, "Fontsize", size)
    for view in drawing.all_views(page):
        apply_line_widths(view, now)


def apply_line_widths(view, now):
    if now["line"]:
        _set(view, "LineWidth", now["line"])
        for prop in ("HiddenWidth", "IsoWidth"):
            _set(view, prop, now["line"] / 2.0)


def _beside(dim):
    """The level text of this linear dimension has no room in its line: it goes beside it (a
    0.5 in step had its line through the number)."""
    if dim.Type not in drawing.core.LINEAR_TYPES:
        return False
    try:
        p, q = dim.getLinearPoints()  # (mm on the sheet from the view's middle, y down)
        way = {"DistanceX": (1.0, 0.0), "DistanceY": (0.0, 1.0)}.get(dim.Type)
        if way is None:
            far = math.hypot(q.x - p.x, q.y - p.y) or 1.0
            way = ((q.x - p.x) / far, (p.y - q.y) / far)
        ends = [e.x * way[0] - e.y * way[1] for e in (p, q)]
        at = drawing._value(dim.X) * way[0] + drawing._value(dim.Y) * way[1]
        high = size_of(dim)
        wide = high * DIGIT * max(len(line) for line in drawing.dimension_text(dim).split("\n"))
        arrow = float(drawing._value(dim.ViewObject.Arrowsize))
        length, off = abs(ends[0] - ends[1]), at - sum(ends) / 2.0
        return not dc.text_fits_line(length, off, way, wide, high, arrow)
    except Exception:
        return False  # (not drawn yet: the next look)


def _lay_out(dim, way):
    round_one = dim.Type in ("Radius", "Diameter") or (way == "Level" and _beside(dim))
    styles = ROUND_STYLES if round_one else STYLES
    vo = getattr(dim, "ViewObject", None)
    if vo is not None and "StandardAndStyle" in vo.PropertiesList:
        if vo.StandardAndStyle != styles[way]:
            vo.StandardAndStyle = styles[way]


def _set(obj, prop, value):
    vo = getattr(obj, "ViewObject", None)
    if vo is None or prop not in vo.PropertiesList:
        return
    if abs(float(drawing._value(getattr(vo, prop))) - value) > 1e-6:
        setattr(vo, prop, value)


# ------------------------------------------------------------------ what new drawings start with
def new_defaults():
    """{"standard", "sheet"} a person chose for new drawings (missing: by the design's units),
    and the settings of a new drawing."""
    text = App.ParamGet(PREFS).GetString("NewDrawings", "")
    try:
        data = json.loads(text) if text else {}
        out = clean(data)
    except Exception as exc:
        warn("the settings kept for new drawings cannot be read: %s" % exc)
        data, out = {}, dict(DEFAULTS)
    standard = data.get("standard")
    if standard in drawing.core.STANDARDS:
        out["standard"] = standard
        if data.get("sheet") in drawing.core.sheet_names(standard):
            out["sheet"] = data["sheet"]
    return out


def keep_for_new(page):
    """New drawings start with this drawing's settings, standard and sheet size."""
    data = settings(page)
    data = {k: (DEFAULTS[k] if v is None else v) for k, v in data.items()}
    data["standard"], data["sheet"] = drawing.standard_of(page), drawing.sheet_of(page)
    App.ParamGet(PREFS).SetString("NewDrawings", json.dumps(data, sort_keys=True))


def forget_for_new():
    App.ParamGet(PREFS).RemString("NewDrawings")
