# SPDX-License-Identifier: LGPL-2.1-or-later
"""A drawing's revision table (TABLES > Revision Table): the changes made to the drawing,
one row each (REV, DESCRIPTION, DATE, BY), typed by the person and kept with the drawing.
No Qt (the dialog is drawing_revisions_ui.py).

The table is a TechDraw symbol (Fission180Type "RevisionTable") drawn like the parts list
(drawing_core.table_layout / table_svg), its rows kept as JSON (Fission180Rows, so Export CSV,
Move and Delete take it like any table) and its top right corner in Fission180Corner: a new
table stands in the sheet's top right corner, inside the frame (where a revision block
usually goes); Move takes it elsewhere. The newest revision goes into the title block's REV
field. The DXF (layer TABLE) and the PDF (searchable text) carry it like the parts list.

Revision letters follow the usual drawing rule (ASME Y14.35): A, B, C ... without I, O, Q,
S, X and Z (they read like numbers), then AA, AB ...

Fusion's own revision table was not found in its documentation or menus (its title block has
a revision field): this follows common drafting practice.
"""

import datetime
import json

from . import drawing, drawing_settings, log
from . import drawing_core as core
from .i18n import tr

TYPE = "RevisionTable"
COLUMNS = core.REVISION_COLUMNS
FIRST_DESCRIPTION = "First release"  # no-tr
next_revision = core.next_revision


class RevisionError(drawing.DrawingError):
    pass


def clean_rows(rows):
    """Rows as the table keeps them: the four columns, as text."""
    out = []
    for row in rows or []:
        out.append({key: str(row.get(key, "") or "").strip() for key, _c, _w in COLUMNS})
    return out


# ------------------------------------------------------------------ the table on a sheet
def revision_table_of(page):
    for obj in drawing.annotations(page):
        if drawing.kind(obj) == TYPE:
            return obj
    return None


def rows_of(table):
    try:
        return clean_rows(json.loads(table.Fission180Rows))
    except Exception:
        return []


def layout_of(table):
    """(layout, top left corner) of a revision table on its sheet (page mm)."""
    layout = core.table_layout(
        rows_of(table), columns=COLUMNS, text=drawing_settings.table_text(table)
    )
    right, top = list(drawing._get(table, "Fission180Corner", []) or [0.0, 0.0])[:2]
    return layout, (right - layout["width"], top)


def rect_of(table):
    layout, (x0, top) = layout_of(table)
    return x0, top - layout["height"], x0 + layout["width"], top


def default_corner(page):
    """The top right corner of the sheet's frame (a revision table hangs from it)."""
    _x0, _y0, x1, y1 = core.frame_rect(drawing.standard_of(page), drawing.sheet_of(page))
    return x1, y1


def _draw(table, rows):
    layout = core.table_layout(rows, columns=COLUMNS, text=drawing_settings.table_text(table))
    right, top = list(drawing._get(table, "Fission180Corner", []) or [0.0, 0.0])[:2]
    table.Symbol = core.table_svg(layout)
    table.X = right - layout["width"] / 2.0
    table.Y = top - layout["height"] / 2.0
    text = json.dumps(rows)
    drawing._add(table, "App::PropertyString", "Fission180Rows")
    if table.Fission180Rows != text:
        table.Fission180Rows = text


def _today():
    return datetime.date.today().isoformat()


def _author():
    try:
        return drawing._author()
    except Exception:
        return ""


def add_revision_table(page, corner=None, first=True):
    """A revision table on `page` hanging from its top right `corner` (page mm; default the
    frame's top right corner), with a first row (A, "First release", today, the user) unless
    `first` is False. One per sheet."""
    if revision_table_of(page) is not None:
        raise RevisionError(tr("This sheet already has a revision table: double-click it to edit."))
    doc = page.Document
    table = doc.addObject(drawing.SYMBOL, "RevisionTable")
    drawing._mark(table, TYPE)
    corner = corner or default_corner(page)
    drawing._add(table, "App::PropertyFloatList", "Fission180Corner", [corner[0], corner[1]])
    table.Label = "Revision Table"
    rows = []
    if first:
        rows = [{"Rev": "A", "Description": FIRST_DESCRIPTION, "Date": _today(), "By": _author()}]
    drawing._add_to_page(page, table)
    _draw(table, clean_rows(rows))
    _follow_title(page, rows)
    log("revision table on %s" % page.Label)
    return table


def set_rows(table, rows):
    """The table's rows as typed (the dialog); the newest revision goes into the title
    block's REV field."""
    rows = clean_rows(rows)
    _draw(table, rows)
    _follow_title(drawing.page_of(table), rows)
    return rows


def add_revision(table, description, by=None, date=None):
    """A new row: the next revision letter, `description`, `date` (today), `by` (the user)."""
    rows = rows_of(table)
    row = {
        "Rev": next_revision([r["Rev"] for r in rows]),
        "Description": description,
        "Date": date or _today(),
        "By": _author() if by is None else by,
    }
    return set_rows(table, rows + [row])


def latest(rows):
    revs = [r.get("Rev", "") for r in rows if r.get("Rev")]
    if not revs:
        return ""
    return max(revs, key=lambda r: (len(r), r))


def _follow_title(page, rows):
    """The title block's REV says the newest revision (unless a person typed it there)."""
    if page is None:
        return
    edits = set(drawing._get(page, "Fission180TitleEdits", []) or [])
    if "Revision" in edits:
        return
    rev = latest(rows)
    if drawing.title(page).get("Revision", "") != rev:
        drawing.set_title(page, {"Revision": rev}, by_hand=False)


def move_corner(table, dx, dy):
    corner = list(drawing._get(table, "Fission180Corner", []) or [0.0, 0.0])
    table.Fission180Corner = [corner[0] + dx, corner[1] + dy]
    _draw(table, rows_of(table))
