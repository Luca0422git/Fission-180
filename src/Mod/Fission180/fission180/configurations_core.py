# SPDX-License-Identifier: LGPL-2.1-or-later
"""The configuration table of a design as plain data (gap G-66). Pure Python, unit tested.

A table is a dictionary, saved as JSON in the design (configurations.py):

    {"active": row id, "next": number of the next id,
     "columns": [column], "rows": [{"id", "name", "cells": {column id: value}}],
     "themes": [{"id", "name", "kind", "columns": [column], "rows": [row]}]}

A column is one aspect of the design that differs between configurations: its "kind" is
"parameter" (a user parameter), "model" (a size of a step or sketch), "suppress", "visible",
"material", "appearance", "insert" (which configuration of its own design an inserted component
shows: the row's id there), "sheet_rule", "plastic_rule" (a rule's name) or "property" (the
Part Number or Description of the configuration itself: only the table has it). A top column of kind "theme" stands for a theme table: its cells
are the ids of that table's rows (Fusion: "Theme Tables display in the top table as columns").
Materials and appearances always live in a theme table of their own, as in Fusion.

The first row is the design as it was when it became configured: it is never deleted or
moved (Fusion: "It cannot be deleted or moved from the top row").
"""

import copy
from .i18n import tr, trn

VERSION = 1
ASPECTS = (
    "parameter",
    "model",
    "suppress",
    "visible",
    "material",
    "appearance",
    "insert",
    "sheet_rule",
    "plastic_rule",
    "property",
    # configurations_more.py: a joint's limits and where it stands, the size of a hole or a
    # thread, the words of a sketch's text
    "joint_limit",
    "joint_value",
    "hole_size",
    "thread_size",
    "text",
)
# Kinds that 0.1.0-beta.5.0 does not have. It took such a column for an appearance and wrote its active
# cell over with nothing, without a word. In a file they stand apart ("later", see pack): it carries that
# along as it is and goes on with the columns it knows.
LATER = ("joint_limit", "joint_value", "hole_size", "thread_size", "text")
FORMULAS = ("parameter", "model", "joint_limit", "text")  # a cell may name parameters
THEME = "theme"
# aspects that go into a theme table of their own by themselves, and what it is called
OWN_THEMES = {
    "material": tr("Material Theme"),
    "appearance": tr("Appearance Theme"),
    "sheet_rule": tr("Sheet Metal Rule Theme"),
    "plastic_rule": tr("Plastic Rule Theme"),
}
PROPERTIES = {"part_number": tr("Part Number"), "description": tr("Description")}
CUSTOM = "custom"
SWITCHES = {"suppress": (tr("Suppressed"), tr("Unsuppressed")), "visible": (tr("Shown"), tr("Hidden"))}


class ConfigurationError(ValueError):
    """What is asked cannot be done, in words for the person."""


# -- the table ---------------------------------------------------------------------------------
def new_table(name):
    table = {"version": VERSION, "next": 1, "columns": [], "rows": [], "themes": []}
    row = {"id": _id(table, "r"), "name": name, "cells": {}}
    table["rows"].append(row)
    table["active"] = row["id"]
    return table


def _id(table, letter):
    number = table["next"]
    table["next"] = number + 1
    return "%s%d" % (letter, number)


def _find(items, item_id):
    for item in items:
        if item["id"] == item_id:
            return item
    return None


def row(table, row_id):
    found = _find(table["rows"], row_id)
    if found is None:
        raise ConfigurationError(tr("That configuration is not in the table any more."))
    return found


def row_named(table, name):
    for item in table["rows"]:
        if item["name"] == name:
            return item
    folded = (name or "").strip().casefold()
    same = [item for item in table["rows"] if item["name"].casefold() == folded]
    if len(same) == 1:
        return same[0]
    raise ConfigurationError(
        tr(
            "There is no configuration '{name}'. The table has: {configurations}.",
            name=name,
            configurations=", ".join(names(table)),
        )
    )


def names(table):
    return [item["name"] for item in table["rows"]]


def active(table):
    return row(table, table["active"])


def is_first(table, row_id):
    return table["rows"][0]["id"] == row_id


def theme(table, theme_id):
    found = _find(table["themes"], theme_id)
    if found is None:
        raise ConfigurationError(tr("That theme table is not there any more."))
    return found


def theme_name(holder):
    """A theme table's name as the window shows it: the one it was made with is kept in English."""
    own = OWN_THEMES.get(holder["kind"], "")
    return own if holder["name"] == own else holder["name"]


def theme_column(table, theme_id):
    for column in table["columns"]:
        if column["kind"] == THEME and column["theme"] == theme_id:
            return column
    raise ConfigurationError(tr("That theme table is not there any more."))


def places(table):
    """[(theme or None, column)] of every aspect column, the top table's first."""
    found = [(None, c) for c in table["columns"] if c["kind"] != THEME]
    for item in table["themes"]:
        found += [(item, c) for c in item["columns"]]
    return found


def place_of(table, column_id):
    for item, column in places(table):
        if column["id"] == column_id:
            return item, column
    for column in table["columns"]:
        if column["id"] == column_id:
            return None, column
    raise ConfigurationError(tr("That column is not in the table any more."))


def key_of(column):
    """What tells one aspect from another: two columns never hold the same one."""
    return (column["kind"], column.get("object", ""), column.get("path", ""), column.get("name", ""))


def has_aspect(table, column):
    return any(key_of(c) == key_of(column) for _theme, c in places(table))


# -- rows --------------------------------------------------------------------------------------
def check_name(rows, name, but=None, what="configuration"):
    """what: "configuration", "theme" or "table" (a theme table)."""
    name = (name or "").strip()
    if not name:
        raise ConfigurationError(
            {
                "configuration": tr("Give the configuration a name."),
                "theme": tr("Give the theme a name."),
                "table": tr("Give the theme table a name."),
            }[what]
        )
    for item in rows:
        if item["id"] != but and item["name"].casefold() == name.casefold():
            taken = item["name"]
            raise ConfigurationError(
                {
                    "configuration": tr(
                        "There is a configuration named '{name}' already; pick another name.", name=taken
                    ),
                    "theme": tr("There is a theme named '{name}' already; pick another name.", name=taken),
                    "table": tr("There is a theme table named '{name}' already; pick another name.", name=taken),
                }[what]
            )
    return name


def free_name(rows, base):
    """`base`, or `base (2)`, `base (3)`... when it is taken."""
    taken = {item["name"].casefold() for item in rows}
    if base.casefold() not in taken:
        return base
    number = 2
    while ("%s (%d)" % (base, number)).casefold() in taken:
        number += 1
    return "%s (%d)" % (base, number)


def _numbered(rows, word="Configuration"):
    taken = {item["name"].casefold() for item in rows}
    number = len(rows) + 1
    while ("%s %d" % (word, number)).casefold() in taken:
        number += 1
    return "%s %d" % (word, number)


def add_rows(table, count=1):
    """New configurations at the bottom, each a copy of the active one (Fusion)."""
    try:
        count = int(count)
    except (TypeError, ValueError):
        count = 0
    if not 1 <= count <= 100:
        raise ConfigurationError(tr("Add between 1 and 100 configurations at a time."))
    source = active(table)
    made = []
    for _n in range(count):
        item = {
            "id": _id(table, "r"),
            "name": _numbered(table["rows"]),
            "cells": dict(source["cells"]),
        }
        table["rows"].append(item)
        made.append(item["id"])
    return made


def append_row(table, name, cells):
    """A configuration `name` more at the bottom, with a copy of `cells`. Returns its id."""
    name = check_name(table["rows"], name)
    item = {"id": _id(table, "r"), "name": name, "cells": dict(cells)}
    table["rows"].append(item)
    return item["id"]


def copy_rows(table, row_ids):
    made = []
    for row_id in row_ids:
        source = row(table, row_id)
        item = {
            "id": _id(table, "r"),
            "name": free_name(table["rows"], source["name"]),
            "cells": dict(source["cells"]),
        }
        table["rows"].append(item)
        made.append(item["id"])
    return made


def rename_row(table, row_id, name):
    item = row(table, row_id)
    item["name"] = check_name(table["rows"], name, but=row_id)


def delete_rows(table, row_ids):
    """The active one cannot go: the design shows it (configurations.py makes the first one
    active before it deletes the active one)."""
    for row_id in row_ids:
        item = row(table, row_id)
        if is_first(table, row_id):
            raise ConfigurationError(
                tr(
                    "'{configuration}' is the original configuration: it cannot be deleted. Rename it or change "
                    "its values instead.",
                    configuration=item["name"],
                )
            )
        if row_id == table["active"]:
            raise ConfigurationError(tr("'{configuration}' is the active configuration.", configuration=item["name"]))
    table["rows"] = [r for r in table["rows"] if r["id"] not in set(row_ids)]


def move_row(table, row_id, index):
    """To place `index` (counted from 0) of the list as it is after the move."""
    item = row(table, row_id)
    if is_first(table, row_id):
        raise ConfigurationError(
            tr("'{configuration}' is the original configuration: it stays at the top.", configuration=item["name"])
        )
    rest = [r for r in table["rows"] if r is not item]
    index = max(1, min(int(index), len(rest)))
    rest.insert(index, item)
    table["rows"] = rest


# -- columns -----------------------------------------------------------------------------------
def add_column(table, aspect, value):
    """A column for `aspect` ({"kind", "object" / "path" / "name", "label"}): every
    configuration starts with `value`, what the design has now. A material or an appearance
    goes into its theme table, made with it when there is none. Returns the column's id."""
    if aspect.get("kind") not in ASPECTS:
        raise ConfigurationError(tr("That cannot be configured."))
    if has_aspect(table, aspect):
        raise ConfigurationError(
            tr("{column} is in the table already.", column=aspect["label"])
            if "label" in aspect
            else tr("That is in the table already.")
        )
    column = dict(aspect, id=_id(table, "c"))
    kind = column["kind"]
    if kind in OWN_THEMES:
        holder = next((t for t in table["themes"] if t["kind"] == kind), None)
        if holder is None:
            holder = _new_theme(table, kind, OWN_THEMES[kind])
            table["columns"].append(
                {"id": _id(table, "c"), "kind": THEME, "theme": holder["id"]}
            )
            for item in table["rows"]:
                item["cells"][table["columns"][-1]["id"]] = holder["rows"][0]["id"]
        holder["columns"].append(column)
        rows = holder["rows"]
    else:
        table["columns"].append(column)
        rows = table["rows"]
    for item in rows:
        item["cells"][column["id"]] = value
    return column["id"]


def remove_column(table, column_id):
    """The aspect is the same in every configuration again: the design keeps what it has. A
    theme column takes its table along, a theme table goes with its last column."""
    holder, column = place_of(table, column_id)
    if column["kind"] == THEME:
        table["themes"] = [t for t in table["themes"] if t["id"] != column["theme"]]
        _drop(table, column_id)
        return
    if holder is None:
        _drop(table, column_id)
        return
    _drop(holder, column_id)
    if not holder["columns"]:
        remove_column(table, theme_column(table, holder["id"])["id"])


def _drop(holder, column_id):
    holder["columns"] = [c for c in holder["columns"] if c["id"] != column_id]
    for item in holder["rows"]:
        item["cells"].pop(column_id, None)


def move_column(table, column_id, index):
    holder, column = place_of(table, column_id)
    holder = holder or table
    rest = [c for c in holder["columns"] if c is not column]
    rest.insert(max(0, min(int(index), len(rest))), column)
    holder["columns"] = rest


# -- theme tables ------------------------------------------------------------------------------
def _new_theme(table, kind, name):
    made = {
        "id": _id(table, "t"),
        "name": free_name(table["themes"], name),
        "kind": kind,
        "columns": [],
        "rows": [],
    }
    made["rows"].append({"id": _id(table, "r"), "name": "Theme 1", "cells": {}})
    table["themes"].append(made)
    return made


def make_theme(table, column_ids, name="Custom Theme"):  # no-tr
    """The top table's columns `column_ids` moved into a new custom theme table. Every
    configuration keeps its values: configurations with the same values share a theme row."""
    columns = [_movable(table, column_id) for column_id in dict.fromkeys(column_ids)]
    if not columns:
        raise ConfigurationError(tr("Pick one or more columns for the theme table."))
    name = check_name(table["themes"], free_name(table["themes"], name), what="table")
    made = _new_theme(table, CUSTOM, name)
    made["rows"] = []
    head = {"id": _id(table, "c"), "kind": THEME, "theme": made["id"]}
    at = min(table["columns"].index(c) for c in columns)
    ids = [c["id"] for c in columns]
    for item in table["rows"]:
        values = {i: item["cells"].pop(i) for i in ids}
        item["cells"][head["id"]] = _theme_row_with(table, made, values)["id"]
    made["columns"] = columns
    table["columns"] = [c for c in table["columns"] if c["id"] not in ids]
    table["columns"].insert(at, head)
    return made["id"]


def _movable(table, column_id):
    holder, column = place_of(table, column_id)
    if column["kind"] == THEME:
        raise ConfigurationError(tr("A theme table cannot go into another theme table."))
    if holder is not None:
        raise ConfigurationError(tr("'{column}' is in a theme table already.", column=column.get("label", "")))
    return column


def _theme_row_with(table, holder, values):
    for item in holder["rows"]:
        if item["cells"] == values:
            return item
    made = {
        "id": _id(table, "r"),
        "name": _numbered(holder["rows"], "Theme"),
        "cells": dict(values),
    }
    holder["rows"].append(made)
    return made


def move_to_theme(table, column_id, theme_id):
    """A top column moved into an existing custom theme table: every configuration keeps its
    values, so a theme row whose configurations differ in it is split."""
    column = _movable(table, column_id)
    holder = theme(table, theme_id)
    if holder["kind"] != CUSTOM:
        raise ConfigurationError(tr("'{table}' holds only its own kind of column.", table=theme_name(holder)))
    head = theme_column(table, theme_id)["id"]
    users = {}
    for item in table["rows"]:
        users.setdefault(item["cells"][head], []).append(item)
    fallback = table["rows"][0]["cells"][column_id]
    for old in list(holder["rows"]):
        before = dict(old["cells"])
        first = True
        old["cells"][column_id] = fallback
        for item in users.get(old["id"], []):
            value = item["cells"][column_id]
            if first:
                old["cells"][column_id] = value
                first = False
            elif value != old["cells"][column_id]:
                item["cells"][head] = _theme_row_with(
                    table, holder, dict(before, **{column_id: value})
                )["id"]
    for item in table["rows"]:
        item["cells"].pop(column_id)
    table["columns"].remove(column)
    holder["columns"].append(column)


def move_to_top(table, column_id):
    """A custom theme table's column back into the top table, every value kept."""
    holder, column = place_of(table, column_id)
    if holder is None:
        raise ConfigurationError(tr("'{column}' is in the top table already.", column=column.get("label", "")))
    if holder["kind"] != CUSTOM:
        raise ConfigurationError(
            tr("{column} stays in its own theme table.", column=column["label"])
            if "label" in column
            else tr("This stays in its own theme table.")
        )
    head = theme_column(table, holder["id"])
    for item in table["rows"]:
        item["cells"][column_id] = _find(holder["rows"], item["cells"][head["id"]])["cells"][
            column_id
        ]
    table["columns"].insert(table["columns"].index(head) + 1, column)
    _drop(holder, column_id)
    if not holder["columns"]:
        remove_column(table, head["id"])


def add_theme_row(table, theme_id, source=None):
    """A theme more, a copy of `source` (the active configuration's one by default)."""
    holder = theme(table, theme_id)
    head = theme_column(table, theme_id)["id"]
    base = _find(holder["rows"], source or active(table)["cells"][head])
    made = {
        "id": _id(table, "r"),
        "name": _numbered(holder["rows"], "Theme"),
        "cells": dict(base["cells"]),
    }
    holder["rows"].append(made)
    return made["id"]


def rename_theme_row(table, theme_id, row_id, name):
    holder = theme(table, theme_id)
    item = _theme_row(holder, row_id)
    item["name"] = check_name(holder["rows"], name, but=row_id, what="theme")


def rename_theme(table, theme_id, name):
    holder = theme(table, theme_id)
    holder["name"] = check_name(table["themes"], name, but=theme_id, what="table")


def _theme_row(holder, row_id):
    item = _find(holder["rows"], row_id)
    if item is None:
        raise ConfigurationError(tr("That theme is not in the table any more."))
    return item


def delete_theme_row(table, theme_id, row_id):
    holder = theme(table, theme_id)
    item = _theme_row(holder, row_id)
    head = theme_column(table, theme_id)["id"]
    users = [r["name"] for r in table["rows"] if r["cells"].get(head) == row_id]
    if users:
        raise ConfigurationError(
            trn(
                "The theme '{theme}' is used by {configurations}: give it another one first.",
                "The theme '{theme}' is used by {configurations}: give them another one first.",
                len(users),
                theme=item["name"],
                configurations=", ".join(users),
            )
        )
    holder["rows"].remove(item)


# -- cells -------------------------------------------------------------------------------------
def rows_of(table, column_id):
    """The rows a column's cells are in: the top table's, or its theme table's."""
    holder, _column = place_of(table, column_id)
    return (holder or table)["rows"]


def cell(table, row_id, column_id):
    item = _find(rows_of(table, column_id), row_id)
    if item is None:
        raise ConfigurationError(tr("That row is not in the table any more."))
    return item["cells"].get(column_id)


def set_cell(table, row_id, column_id, value):
    holder, column = place_of(table, column_id)
    item = _find((holder or table)["rows"], row_id)
    if item is None:
        raise ConfigurationError(tr("That row is not in the table any more."))
    if column["kind"] == THEME:
        _theme_row(theme(table, column["theme"]), value)
    item["cells"][column_id] = value


def shown_by(table, row_id, column_id):
    """True when the cell is one the active configuration takes its values from: a change of
    it changes the design at once."""
    holder, _column = place_of(table, column_id)
    if holder is None:
        return row_id == table["active"]
    head = theme_column(table, holder["id"])["id"]
    return active(table)["cells"].get(head) == row_id


def resolve(table, row_id):
    """{column id: value} of every aspect, as configuration `row_id` has it."""
    item = row(table, row_id)
    found = {}
    for holder, column in places(table):
        if holder is None:
            found[column["id"]] = item["cells"].get(column["id"])
        else:
            chosen = _find(
                holder["rows"], item["cells"].get(theme_column(table, holder["id"])["id"])
            )
            found[column["id"]] = (chosen or holder["rows"][0])["cells"].get(column["id"])
    return found


def take_live(table, live):
    """The active configuration takes what the design has now, `live` ({column id: value}):
    what is changed outside the table changes the active configuration only (Fusion).
    Returns True on a change."""
    return give(table, table["active"], live)


def give(table, row_id, values):
    """Configuration `row_id`, and no other, gets `values` ({column id: value}). In a theme
    table that means a theme with these values: one there is already, else the one in use when
    no other configuration uses it, else a new one. Returns True on a change."""
    now = resolve(table, row_id)
    changed = {k: v for k, v in values.items() if k in now and now[k] != v}
    if not changed:
        return False
    item = row(table, row_id)
    for column in table["columns"]:
        if column["id"] in changed:
            item["cells"][column["id"]] = changed[column["id"]]
    for holder in table["themes"]:
        mine = {c["id"]: changed[c["id"]] for c in holder["columns"] if c["id"] in changed}
        if not mine:
            continue
        head = theme_column(table, holder["id"])["id"]
        current = _find(holder["rows"], item["cells"][head]) or holder["rows"][0]
        wanted = dict(current["cells"], **mine)
        same = [r for r in holder["rows"] if r["cells"] == wanted]
        shared = [r for r in table["rows"] if r is not item and r["cells"][head] == current["id"]]
        if same:
            item["cells"][head] = same[0]["id"]
        elif not shared:
            current["cells"] = wanted
        else:
            item["cells"][head] = _theme_row_with(table, holder, wanted)["id"]
    return True


def give_many(table, wanted):
    """give() for several rows, {row id: {column id: value}}. A theme all of whose configurations
    get the same new values is changed itself, instead of a new one made beside it."""
    wanted = {row_id: dict(values) for row_id, values in wanted.items()}
    for holder in table["themes"]:
        head = theme_column(table, holder["id"])["id"]
        ids = [c["id"] for c in holder["columns"]]
        for theme_row in holder["rows"]:
            users = [r["id"] for r in table["rows"] if r["cells"].get(head) == theme_row["id"]]
            cells = [
                {i: wanted.get(u, {}).get(i, theme_row["cells"].get(i)) for i in ids} for u in users
            ]
            if not cells or cells[0] == theme_row["cells"] or any(c != cells[0] for c in cells):
                continue
            theme_row["cells"] = dict(cells[0])
    for row_id, values in wanted.items():
        give(table, row_id, values)


# -- the design changed under the table --------------------------------------------------------
def drop_gone(table, exists):
    """Columns whose step, body or parameter is gone go too. exists(column) -> bool."""
    gone = [c["id"] for _theme, c in places(table) if not exists(c)]
    for column_id in gone:
        try:
            remove_column(table, column_id)
        except ConfigurationError:
            pass
    return gone


def _holds_words(column, texts):
    return column["kind"] == "text" or column.get("name") in texts


def rename_parameter(table, old, new, replace, texts=()):
    """A parameter is called `new` now: its column and every formula follow.
    replace(text, fn): parameters_core._replace; replace(text, fn, True) for a cell of a
    parameter that holds a text, one of `texts` (their names now)."""
    for holder, column in places(table):
        if column["kind"] == "parameter" and column["name"] == old:
            column["name"] = column["label"] = new
        if column["kind"] in FORMULAS:
            for item in (holder or table)["rows"]:
                text = item["cells"].get(column["id"])
                if isinstance(text, str):
                    swap = lambda w: new if w == old else w
                    words = (True,) if _holds_words(column, texts) else ()
                    item["cells"][column["id"]] = replace(text, swap, *words)


def uses_parameter(table, name, replace, texts=()):
    """Names of the configurations (or themes) with a formula that names the parameter
    (replace, texts: as in rename_parameter)."""
    found = []
    for holder, column in places(table):
        if column["kind"] not in FORMULAS:
            continue
        for item in (holder or table)["rows"]:
            seen = []
            words = (True,) if _holds_words(column, texts) else ()
            replace(str(item["cells"].get(column["id"]) or ""), lambda w: seen.append(w) or w, *words)
            if name in seen and item["name"] not in found:
                found.append(item["name"])
    return found


# -- in a file, for older versions too -----------------------------------------------------------
def pack(table):
    """`table` as it is written: the columns of LATER, with their cells, under "later":
    {"active": the row whose values the design has in them, "at": [{"holder": theme's id or None,
    "index", "column"}], "cells": {row id: {column id: value}}}."""
    if not any(c["kind"] in LATER for _theme, c in places(table)):
        packed = dict(table)
        packed.pop("behind", None)
        return packed
    table = copied(table)
    later = {"active": table.pop("behind", None) or table["active"], "at": [], "cells": {}}
    for holder in [table] + table["themes"]:
        gone = set()
        for index, column in enumerate(holder["columns"]):
            if column["kind"] in LATER:
                where = None if holder is table else holder["id"]
                later["at"].append({"holder": where, "index": index, "column": column})
                gone.add(column["id"])
        holder["columns"] = [c for c in holder["columns"] if c["id"] not in gone]
        for item in holder["rows"]:
            cells = {i: item["cells"].pop(i) for i in list(item["cells"]) if i in gone}
            if cells:
                later["cells"][item["id"]] = cells
    table["later"] = later
    return table


def unpack(table):
    """The other way, also after an older version changed the rest: a row it made has the values of the
    row it copied, a theme table it deleted takes its columns along. When it made another row the active
    one, the design still has the old row's values in these columns: table["behind"] is that row."""
    if not isinstance(table, dict) or "later" not in table:
        return table
    table = copied(table)
    later = table.pop("later")
    try:
        holders = {None: table}
        holders.update({t["id"]: t for t in table["themes"]})
        for entry in later["at"]:
            holder, column = holders.get(entry["holder"]), entry["column"]
            if holder is None:
                continue
            holder["columns"].insert(entry["index"], column)
            known = [later["cells"][r["id"]] for r in holder["rows"] if r["id"] in later["cells"]]
            like = later["cells"].get(later["active"]) or (known[0] if known else {})
            for item in holder["rows"]:
                cells = later["cells"].get(item["id"], {})
                item["cells"][column["id"]] = cells.get(column["id"], like.get(column["id"], ""))
        if later["at"] and later["active"] != table["active"]:
            table["behind"] = later["active"]
    except (KeyError, TypeError, AttributeError):
        table["columns"].append({"id": "?", "kind": "?"})  # (damaged: check() says so)
    return table


def copied(table):
    return copy.deepcopy(table)


# what a column of a kind cannot do without; the others: "object"
NEEDS = {
    THEME: ("theme",),
    "parameter": ("name",),
    "property": ("name",),
    "plastic_rule": (),
    "model": ("object", "path"),
    "joint_limit": ("object", "path"),
    "joint_value": ("object", "path"),
}
# what the program remembers beside the rows; the table is whole without it
REMEMBERED = ("signs", "home", "frames", "held", "put", "own", "along", "needs", "pushed")


def _is_words(value):
    return isinstance(value, str) and bool(value.strip())


def _whole(holder):
    """The columns and rows of the table, or of a theme table, are what the program writes: one letter
    changed in a file made a name a number, and every command answered with an error of its own."""
    ids = [item["id"] for item in holder["columns"] + holder["rows"]]
    if len(set(ids)) < len(ids) or not all(_is_words(i) for i in ids):
        return False
    for column in holder["columns"]:
        if not all(_is_words(column.get(key)) for key in NEEDS.get(column["kind"], ("object",))):
            return False
        if column["kind"] != THEME and not isinstance(column["label"], str):
            return False
    for item in holder["rows"]:
        if not _is_words(item["name"]):
            return False
        for column in holder["columns"]:
            value = item["cells"].get(column["id"])  # (None: there was nothing to read)
            if value is not None and not isinstance(value, bool if column["kind"] in SWITCHES else str):
                return False
    return True


def check(table):
    """`table` read from a file, or None when it is not one this version can use."""
    try:
        if table.get("version", VERSION) > VERSION:
            return None  # (a newer Fission 180's: what it means cannot be known here)
        if not table["rows"] or _find(table["rows"], table["active"]) is None:
            return None
        if any(column["kind"] not in ASPECTS for _theme, column in places(table)):
            return None
        for column in table["columns"]:
            if column["kind"] == THEME:
                theme(table, column["theme"])
        if type(table["next"]) is not int or not all(map(_whole, [table] + table["themes"])):
            return None
        if not all(item["rows"] and _is_words(item["name"]) for item in table["themes"]):
            return None
        for item in table["rows"]:
            resolve(table, item["id"])
        used = [i for h in [table] + table["themes"] for i in [h.get("id", "")] + [x["id"] for x in h["rows"] + h["columns"]]]
        table["next"] = max([table["next"]] + [int(i[1:]) + 1 for i in used if i[1:].isdigit()])
        for key in REMEMBERED:
            value = table.get(key, {})
            if not isinstance(value, dict) or not all(isinstance(v, (dict, list)) for v in value.values()):
                del table[key]
        return table
    except (AttributeError, KeyError, TypeError, IndexError, ConfigurationError):
        return None
