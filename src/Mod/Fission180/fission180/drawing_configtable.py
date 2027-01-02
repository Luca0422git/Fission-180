# SPDX-License-Identifier: LGPL-2.1-or-later
"""TABLES > Configuration Table on a drawing: a row for each configuration of the design, a
column for each configured aspect picked (Fusion's tabulated drawing: "choose which configured
aspects appear as columns and adjust their order"). No Qt.

    table   TechDraw symbol (Fission180Type "ConfigurationTable"): Fission180Corner (its top
            left corner on the sheet), Fission180Columns (JSON: [column id, ...] in order),
            Fission180Rows (JSON: the rows as drawn), Fission180Captions (JSON)

It follows the design's configuration table (drawing.refresh). A size typed as a formula shows
its value in that configuration (configurations.size_words)."""

import json

from . import configurations as conf
from . import configurations_core
from . import drawing, drawing_settings, log
from . import drawing_core as core
from .i18n import tr

TYPE = "ConfigurationTable"
NAME = "Name"


def tables_of(page):
    return [o for o in drawing.annotations(page) if drawing.kind(o) == TYPE]


def choices(doc):
    """[(column id, caption)] of what the table can show, in the design table's order."""
    table = conf.load(doc)
    if table is None:
        raise drawing.DrawingError(
            tr("This design has no configurations: CONFIGURE > Create Configured Design makes them.")
        )
    return [(c["id"], conf.column_label(doc, c)) for _t, c in configurations_core.places(table)]


def _chosen(table):
    try:
        return json.loads(table.Fission180Columns)
    except Exception:
        return []


def _work_out(doc, chosen):
    """(captions, rows) as the table shows them now; a column gone from the design is left out."""
    data = conf.load(doc)
    if data is None:
        return None
    captions = dict(choices(doc))
    chosen = [c for c in chosen if c in captions]
    columns = [configurations_core.place_of(data, c)[1] for c in chosen]
    rows = []
    for item in data["rows"]:
        row = {NAME: item["name"]}
        for column in columns:
            row[column["id"]] = conf.cell_words(doc, data, item["id"], column)
        rows.append(row)
    return [[NAME, "CONFIGURATION"]] + [[c, captions[c].upper()] for c in chosen], rows


def columns_of(table, text=None):
    """((key, caption, width), ...) of a table as it is drawn, its text `text` mm high."""
    text = text or drawing_settings.table_text(table)
    try:
        captions = json.loads(table.Fission180Captions)
    except Exception:
        captions = [[NAME, "CONFIGURATION"]]
    return tuple(
        (key, caption, max(20.0, round(core.letter_count(caption) * text * core.TABLE_CHAR + 3.0, 1)))
        for key, caption in captions
    )


def layout_of(table):
    """(layout, top left corner) on its sheet (page mm)."""
    layout = core.table_layout(
        drawing.table_rows(table),
        columns=columns_of(table),
        text=drawing_settings.table_text(table),
    )
    corner = list(drawing._get(table, "Fission180Corner", []) or [0.0, 0.0])[:2]
    return layout, (corner[0], corner[1])


def rect_of(table):
    layout, (x0, top) = layout_of(table)
    return x0, top - layout["height"], x0 + layout["width"], top


def size_for(doc, chosen, page=None):
    """(width, height) the table will have (the dialog's outline under the mouse)."""
    captions, rows = _work_out(doc, chosen)
    high = drawing_settings.table_text(page) if page is not None else core.TABLE_TEXT

    class Shown:
        Fission180Captions = json.dumps(captions)

    layout = core.table_layout(rows, columns=columns_of(Shown, high), text=high)
    return layout["width"], layout["height"]


def _draw(table):
    worked = _work_out(table.Document, _chosen(table))
    if worked is None:
        return False
    captions, rows = worked
    texts = (json.dumps(captions), json.dumps(rows))
    if texts == (table.Fission180Captions, table.Fission180Rows):
        return False
    table.Fission180Captions, table.Fission180Rows = texts
    layout, (x0, top) = layout_of(table)
    table.Symbol = core.table_svg(layout)
    table.X = x0 + layout["width"] / 2.0
    table.Y = top - layout["height"] / 2.0
    return True


def add(page, chosen, corner):
    """The table with the columns `chosen` (ids), its top left corner at `corner`."""
    captions = dict(choices(page.Document))
    unknown = [c for c in chosen if c not in captions]
    if unknown:
        raise drawing.DrawingError(tr("The design has no configured column {columns}.", columns=", ".join(unknown)))
    table = page.Document.addObject(drawing.SYMBOL, "ConfigurationTable")
    drawing._mark(table, TYPE)
    drawing._add(table, "App::PropertyFloatList", "Fission180Corner", [corner[0], corner[1]])
    drawing._add(table, "App::PropertyString", "Fission180Columns", json.dumps(list(chosen)))
    drawing._add(table, "App::PropertyString", "Fission180Captions", "")
    drawing._add(table, "App::PropertyString", "Fission180Rows", "")
    table.Label = "Configuration Table"
    drawing._add_to_page(page, table)
    _draw(table)
    log("configuration table on %s: %d columns" % (page.Label, len(chosen)))
    return table


def set_columns(table, chosen):
    """Other columns, or another order (the dialog opened again)."""
    table.Fission180Columns = json.dumps(list(chosen))
    return _draw(table)


def refresh(page):
    changed = False
    for table in tables_of(page):
        changed |= _draw(table)
    return changed
