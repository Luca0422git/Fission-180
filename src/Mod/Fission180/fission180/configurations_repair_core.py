# SPDX-License-Identifier: LGPL-2.1-or-later
"""What can still be read of a damaged configuration table (track D2). Pure Python, unit tested.

`salvage(text)` gives a table of the right shape (configurations_core.py) from the text kept in the design,
and `lost`, what is not in it any more, in words for the person. Two kinds of damage: the text is no JSON
any more (cut off, or overwritten in the middle), then every whole configuration, column and theme table in
it is picked out, and of a broken line the cells that are whole; or it is JSON with pieces missing.
Nothing is guessed without a word: a cell that is lost is None in the table and named in `empty`; the
caller fills it."""

import json
import re

from . import configurations_core as core
from .i18n import tr


class Newer(ValueError):
    """The table is whole, but of a newer Fission 180: there is nothing to repair."""


class Salvage:
    """table: the table, or None when nothing of it can be read; lost: [words];
    empty: [(theme's id or None, row id, column id)] of the cells to fill; active: False when it is not
    known which configuration the design shows."""

    def __init__(self):
        self.table, self.lost, self.empty, self.active = None, [], [], True


_DECODER = json.JSONDecoder()
# (a text that lost its closing quote would go on into the next cell)
_CELL = re.compile(
    r'"(c\d+)":\s*("(?:(?!, "(?:c\d+|id|name)")(?:[^"\\]|\\.))*"|true|false)(?=\s*[,}])'
)


def salvage(text):
    """Raises Newer for a whole table of a newer version."""
    found = Salvage()
    try:
        data = core.unpack(json.loads(text))
    except ValueError:
        data = None
    if isinstance(data, dict) and data.get("rows"):
        _refuse_newer(data)
    else:
        found.lost.append(tr("The text of the table is damaged: only its whole pieces are read."))
        data = _pieces(text, found)
    found.table = _table(data, found)
    return found


def _refuse_newer(data):
    version = data.get("version", core.VERSION)
    if isinstance(version, int) and version > core.VERSION:
        raise Newer(tr("a newer Fission 180 made it"))
    columns = [c for c in _dicts(data.get("columns"))]
    for theme in _dicts(data.get("themes")):
        columns += _dicts(theme.get("columns"))
    for column in columns:
        kind = column.get("kind")
        if isinstance(kind, str) and kind and kind not in core.ASPECTS + (core.THEME,):
            raise Newer(tr("a newer Fission 180 made it: it has columns this one does not know ({kind})", kind=kind))


def _dicts(items):
    return [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []


# -- a text that is no JSON any more -----------------------------------------------------------
def _pieces(text, found):
    """{"columns", "rows", "themes", "active"} of the whole pieces. The table is written with its keys
    in the order of the alphabet: active, columns, next, pushed, rows, themes, version."""
    later, at = None, text.find('"later": ')
    if at >= 0:  # (the columns older versions do not know, core.pack: whole, or picked apart like the rest)
        try:
            later, end = _DECODER.raw_decode(text, at + 9)
            text = text[:at] + text[end:].lstrip(", ")
        except ValueError:
            pass
    themes_at = _section(text, "themes", 0)
    columns_at = _section(text, "columns", 0)
    before = themes_at if themes_at is not None else len(text)
    rows_at = _section(text, "rows", 0)
    if columns_at is not None and columns_at > before:
        columns_at = None  # (a theme table's)
    if rows_at is not None and rows_at > before:
        rows_at = None
    data = {"columns": [], "rows": [], "themes": []}
    if columns_at is not None:
        end = rows_at if rows_at is not None and rows_at > columns_at else before
        whole, broken = _objects(text[columns_at:end], ("id", "kind"))
        data["columns"] = whole
        if any('"kind"' in piece or '"id"' in piece for _at, piece in broken):
            found.lost.append(tr("One or more columns cannot be read."))
    if rows_at is not None:
        whole, broken = _objects(text[rows_at:before], ("id", "cells"))
        data["rows"] = whole
        for at, piece in broken:
            row = _broken_row(piece)
            if row is not None:
                data["rows"].insert(min(at, len(data["rows"])), row)
        own = {c["id"] for c in data["columns"]}
        if themes_at is None and own:  # (where the theme tables begin is lost: their lines are none of these)
            data["rows"] = [r for r in data["rows"] if not r["cells"] or own & set(r["cells"])]
    if themes_at is not None:
        whole, broken = _objects(text[themes_at:], ("id", "columns", "rows"))
        data["themes"] = whole
        for _at, piece in broken:
            name = re.search(r'"name":\s*"((?:[^"\\]|\\.)*)"', piece)
            if '"columns"' in piece or '"rows"' in piece:
                found.lost.append(
                    tr("A theme table cannot be read (it has the name {name}).", name=name.group(1))
                    if name
                    else tr("A theme table cannot be read.")
                )
    active = re.search(r'"active":\s*"(r\d+)"', text)
    if active:
        data["active"] = active.group(1)
    if later is not None and "active" in data:
        data = core.unpack(dict(data, later=later))
        data.pop("behind", None)
        data["columns"] = [c for c in data["columns"] if c.get("kind") != "?"]
    return data


def _section(text, key, start):
    found = re.compile(r'"%s":\s*\[' % key).search(text, start)
    return found.end() if found else None


def _objects(text, keys):
    """([every whole object with `keys`], [(how many whole ones before it, a broken piece)])."""
    whole, broken, at, from_ = [], [], 0, 0
    while True:
        at = text.find("{", at)
        if at < 0:
            break
        try:
            item, end = _DECODER.raw_decode(text, at)
        except ValueError:
            item = None
        if isinstance(item, dict) and all(k in item for k in keys):
            _note(broken, len(whole), text[from_:at])
            whole.append(item)
            at = from_ = end
        else:
            at += 1
    _note(broken, len(whole), text[from_:])
    return whole, broken


def _note(broken, count, piece):
    if re.search(r'"\w+"', piece) and "{" in piece:
        broken.append((count, piece))


def _value(text):
    """A text or a switch as it was written, None when it is not whole itself."""
    try:
        return json.loads(text)
    except ValueError:
        return None


def _broken_row(piece):
    """A configuration of which a part is overwritten: its whole cells, its name, its id."""
    cells = {key: _value(value) for key, value in _CELL.findall(piece)}
    row_id = re.search(r'"id":\s*"(r\d+)"', piece)
    name = re.search(r'"name":\s*("(?:[^"\\]|\\.)*")', piece)
    if not cells and name is None:
        return None
    return {
        "id": row_id.group(1) if row_id else None,
        "name": _value(name.group(1)) if name else None,
        "cells": cells,
    }


# -- a table of the right shape ----------------------------------------------------------------
class _Ids:
    def __init__(self, data):
        text = json.dumps(data)
        self.next = max([int(n) for n in re.findall(r'"[crt](\d+)"', text)] or [0]) + 1
        self.taken = set()

    def of(self, item, letter):
        """The id of `item`, a new one when it has none or another has it."""
        own = item.get("id")
        if not isinstance(own, str) or not re.fullmatch(r"[crt]\d+", own) or own in self.taken:
            own = "%s%d" % (letter, self.next)
            self.next += 1
        self.taken.add(own)
        return own


def _table(data, found):
    ids = _Ids(data)
    table = {"version": core.VERSION, "columns": [], "rows": [], "themes": []}
    themes = {}
    for item in _dicts(data.get("themes")):
        name = _word(item.get("name")) or "Theme Table"  # no-tr
        columns = _columns(item.get("columns"), ids, found, name, False)
        rows = _rows(item.get("rows"), ids, found, "Theme", name)
        if not columns or not rows:
            found.lost.append(tr("The theme table {name} has nothing whole in it.", name=name))
            continue
        kind = item.get("kind") if item.get("kind") in core.OWN_THEMES else core.CUSTOM
        made = {
            "id": ids.of(item, "t"),
            "name": core.free_name(table["themes"], name),
            "kind": kind,
            "columns": columns,
            "rows": rows,
        }
        table["themes"].append(made)
        themes[made["id"]] = made
    table["rows"] = _rows(data.get("rows"), ids, found, "Configuration", tr("the table", about="the main configuration table, in: a column of the table"))
    table["columns"] = _columns(data.get("columns"), ids, found, tr("the table", about="the main configuration table, in: a column of the table"), True)
    _join_themes(table, themes, ids, found)
    _same_only_once(table, found)
    if not table["rows"]:
        if not core.places(table):
            return None
        found.lost.append(tr("No configuration can be read: only the columns are left."))
        table["rows"] = [{"id": ids.of({}, "r"), "name": "Configuration 1", "cells": {}}]
    active = data.get("active")
    found.active = any(r["id"] == active for r in table["rows"])
    table["active"] = active if found.active else table["rows"][0]["id"]
    for holder in [table] + table["themes"]:
        _cells(table, holder, found)
    table["next"] = ids.next
    return table


def _word(value):
    return value.strip() if isinstance(value, str) else ""


def _columns(items, ids, found, where, top):
    columns = []
    for item in _dicts(items):
        kind = item.get("kind")
        whole = isinstance(kind, str) and (kind in core.ASPECTS or (top and kind == core.THEME))
        needs = core.NEEDS.get(kind, ("object",)) if whole else ()
        if not whole or any(not _word(item.get(k)) for k in needs):
            found.lost.append(
                tr(
                    "A column of {table} cannot be read ({column}).",
                    table=where,
                    column=_word(item.get("label")) or _word(kind) or tr("no name"),
                )
            )
            continue
        old = item.get("id")
        column = dict(item, id=ids.of(item, "c"))
        if kind != core.THEME:
            column["label"] = _word(item.get("label")) or _word(item.get("name")) or kind
        if column["id"] != old:
            found.lost.append(tr("The values of the column {column} cannot be told.", column=column.get("label", kind)))
        columns.append(column)
    return columns


def _rows(items, ids, found, word, where):
    rows = []
    for item in _dicts(items):
        cells = item.get("cells") if isinstance(item.get("cells"), dict) else {}
        name = _word(item.get("name"))
        if not name:
            name = "%s %d" % (word, len(rows) + 1)
            found.lost.append(tr("The name of a line of {table} is lost: it is called {name}.", table=where, name=name))
        rows.append({"id": ids.of(item, "r"), "name": core.free_name(rows, name), "cells": dict(cells)})
    return rows


def _join_themes(table, themes, ids, found):
    """Every theme table has its column and the other way round."""
    heads, kept = set(), []
    for column in table["columns"]:
        if column["kind"] == core.THEME:
            if column["theme"] not in themes or column["theme"] in heads:
                found.lost.append(tr("A theme table is lost, with its columns."))
                continue
            heads.add(column["theme"])
        kept.append(column)
    for theme_id, theme in themes.items():
        if theme_id not in heads:
            kept.append({"id": ids.of({}, "c"), "kind": core.THEME, "theme": theme_id})
            found.lost.append(tr("Which theme of {table} each configuration uses is lost.", table=theme["name"]))
    table["columns"] = kept


def _same_only_once(table, found):
    seen = set()
    for holder in [table] + table["themes"]:
        for column in list(holder["columns"]):
            if column["kind"] == core.THEME:
                continue
            key = core.key_of(column)
            if key in seen:
                holder["columns"].remove(column)
                found.lost.append(tr("The column {column} was there twice.", column=column["label"]))
            seen.add(key)
    for theme in [t for t in table["themes"] if not t["columns"]]:
        table["themes"].remove(theme)
        table["columns"] = [c for c in table["columns"] if c.get("theme") != theme["id"]]


def _cells(table, holder, found):
    """Every row has a cell for every column, and no other; None where it is lost."""
    themes = {t["id"]: t for t in table["themes"]}
    theme_id = holder["id"] if holder is not table else None
    for row in holder["rows"]:
        cells = {}
        for column in holder["columns"]:
            value = row["cells"].get(column["id"])
            kind = column["kind"]
            if kind == core.THEME:
                rows = themes[column["theme"]]["rows"]
                good = any(r["id"] == value for r in rows)
                if not good:
                    found.lost.append(
                        tr(
                            "{configuration}: its theme of {table} is lost, it has {theme} now.",
                            configuration=row["name"],
                            table=themes[column["theme"]]["name"],
                            theme=rows[0]["name"],
                        )
                    )
                    value = rows[0]["id"]
            else:
                good = isinstance(value, bool) if kind in core.SWITCHES else isinstance(value, str)
                if not good:
                    found.empty.append((theme_id, row["id"], column["id"]))
                    value = None
            cells[column["id"]] = value
        row["cells"] = cells
