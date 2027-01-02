# SPDX-License-Identifier: LGPL-2.1-or-later
"""A damaged configuration table put right from inside the program (track D2). No Qt. What is whole in it
is kept (configurations_repair_core.py), what is not is said, and nothing is written before the person has
seen both. The damaged text stays in the design too (DamagedTable), so that nothing is thrown away."""

from . import configurations as conf, log
from . import configurations_core as core
from . import configurations_repair_core as rc
from .i18n import tr, trn

KEPT = "DamagedTable"  # the hidden property with the text as it was


class Repair:
    """What a repair would give. table: the table; lost: [words]; newer: why there is nothing to
    repair (""), kept: words."""

    def __init__(self):
        self.table, self.lost, self.newer = None, [], ""

    @property
    def kept(self):
        if self.table is None:
            return tr("Nothing.")
        return tr(
            "{configurations}, {columns}: {names}.",
            configurations=trn("{n} configuration", "{n} configurations", len(self.table["rows"])),
            columns=trn("{n} column", "{n} columns", len(core.places(self.table))),
            names=", ".join(core.names(self.table)),
        )


def is_damaged(doc):
    """There is a table that cannot be read (a newer Fission 180's too)."""
    try:
        store = conf.store(doc)
        return store is not None and bool((store.Table or "").strip()) and conf.stored(doc) is None
    except Exception:
        return False


def look(doc):
    """The Repair for the design's table, None when nothing is wrong with it. Changes nothing."""
    if not is_damaged(doc):
        return None
    found = Repair()
    try:
        got = rc.salvage(conf.store(doc).Table)
    except rc.Newer as exc:
        found.newer = str(exc)
        return found
    found.lost = list(got.lost)
    if got.table is None:
        found.table = core.new_table(doc.Label or "Configuration 1")
        found.lost.append(tr("No configuration and no column can be read: a new table with the design as it is now."))
        return found
    table = got.table
    _drop_gone(doc, table, found)
    now = _live(doc, table)
    _fill(doc, table, got, now, found)
    if not got.active:
        _find_active(doc, table, now, found)
    if core.check(table) is None:  # (never written when it could not be read again)
        raise conf.Error(tr("The table cannot be repaired. An older version of the design may have it whole."))
    found.table = table
    return found


def _drop_gone(doc, table, found):
    labels = {c["id"]: c.get("label", "") for _t, c in core.places(table)}
    for column_id in core.drop_gone(table, lambda column: conf.exists(doc, column)):
        found.lost.append(tr("The column {column}: what it was for is not in the design.", column=labels[column_id]))


def _live(doc, table):
    """{column id: what the design has now}; a column that cannot be read now is left out."""
    along = conf.timeline_ops.suppressed_along(doc)
    values = {}
    for _theme, column in core.places(table):
        try:
            value = conf.read_live(doc, column, None, along)
        except Exception:
            value = None
        if value is not None:
            values[column["id"]] = value
    return values


def _fill(doc, table, got, now, found):
    """The cells that are lost, and those that hold nonsense, take what the design has now."""
    empty = set(got.empty)
    for holder in [None] + table["themes"]:
        for row in (holder or table)["rows"]:
            for column in (holder or table)["columns"]:
                if column["kind"] == core.THEME:
                    continue
                place = (holder["id"] if holder else None, row["id"], column["id"])
                value = row["cells"].get(column["id"])
                if place not in empty and value is not None:
                    try:
                        conf.checked_value(doc, column, value)
                        continue
                    except Exception:
                        was = str(value)[:40]
                else:
                    was = None
                new = now.get(column["id"], False if column["kind"] in core.SWITCHES else "")
                row["cells"][column["id"]] = new
                found.lost.append(_lost_words(row["name"], conf.column_label(doc, column), was, conf.value_words(doc, column, new)))


def _lost_words(row, column, was, new):
    """What happened to a lost cell; was: the nonsense in it, None for nothing."""
    values = {"configuration": row, "column": column}
    if was is None:
        if not new:
            return tr("{configuration}, {column}: lost, it has nothing now, as the design.", **values)
        return tr("{configuration}, {column}: lost, it has {value} now, as the design.", value=new, **values)
    if not new:
        return tr("{configuration}, {column} ('{old}'): lost, it has nothing now, as the design.", old=was, **values)
    return tr(
        "{configuration}, {column} ('{old}'): lost, it has {value} now, as the design.", old=was, value=new, **values
    )


def _find_active(doc, table, now, found):
    """Which configuration the design shows is lost: the one whose values it has. When it has those of
    none, it becomes one of its own: the active one takes what the design has, and that would go over the
    values of another."""

    def alike(row):
        values = core.resolve(table, row["id"])
        kinds = {c["id"]: c for _t, c in core.places(table)}
        for column_id, value in now.items():
            column, other = kinds[column_id], values.get(column_id)
            if column["kind"] == "property" or value == other:
                continue
            if column["kind"] in ("parameter", "model") + conf.more.SIZES and conf.same_size(doc, column, value, other):
                continue
            return False
        return True

    for row in table["rows"]:
        if alike(row):
            table["active"] = row["id"]
            return
    row_id = core.append_row(
        table, core.free_name(table["rows"], "Design as it was"), dict(table["rows"][0]["cells"])  # no-tr
    )
    core.give(table, row_id, now)
    table["active"] = row_id
    found.lost.append(
        tr(
            "Which configuration the design shows is lost, and it is like none of them: it is a new one, {configuration}.",
            configuration=core.row(table, row_id)["name"],
        )
    )


def repair(doc):
    """Does it, one undo step. Returns the Repair. Raises Error when there is nothing to repair."""
    found = look(doc)
    if found is None:
        raise conf.Error(tr("Nothing is wrong with the configuration table of this design."))
    if found.newer:
        raise conf.Error(
            tr(
                "The table is not damaged: {reason}. Update Fission 180 to use it; it is left as it is.",
                reason=found.newer,
            )
        )
    with conf.one_step(doc, "Repair Configuration Table"):  # no-tr
        store = conf.store(doc)
        if KEPT not in store.PropertiesList:
            store.addProperty("App::PropertyString", KEPT, "Fission180", "The table before its repair", 20)
        setattr(store, KEPT, store.Table)
        conf._write(doc, found.table)
    log("configurations: the table is repaired: kept %s Lost: %s" % (found.kept, " ".join(found.lost) or "nothing."))
    return found
