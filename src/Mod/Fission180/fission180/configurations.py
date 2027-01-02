# SPDX-License-Identifier: LGPL-2.1-or-later
"""Configurations: one design in several variants, from a table (gap G-66, Fusion's CONFIGURE
panel). No Qt. How Fusion does each part, with the sources, and what is not confirmed:
docs/fission180/dev/hunt-reports/configurations.md.

The table (configurations_core.py) is kept as JSON on a hidden object of the design, so it is
saved with it and Ctrl+Z takes a change of the table and what it did to the design back
together. One configuration is active and the design IS that configuration: nothing is kept
twice. So the active row's values are read from the design (`load`), and what is changed
outside the table (Change Parameters, Suppress, an eye, Appearance) is the active
configuration's own, as in Fusion: "the value only changes for the active Configuration".
They are written down when another configuration becomes active, and when the design is saved.
"""

import json
import os
import re
import shutil
import tempfile

import FreeCAD as App

from . import appearance, bodies, body_visibility, busy, components, kept_shape, log, material, parameters
from . import configurations_core as core, configurations_more as more
from . import configurations_original as original
from . import parameters_core, parameters_text, primitive_sizes, taken_over, text_core
from . import design_save, timeline_ops, typed_number, warn
from .i18n import known_text, tfmt, tjoin, tr

STORE = "Fission180Configurations"  # the hidden object's name (saved in designs: keep it)
Error = core.ConfigurationError
ACTIVATING = set()  # the same, until the undo step is closed (configurations_rows.py)
SWITCHING = set()  # names of the designs that are changing to another configuration now


class ConfigurationsStore:
    """The hidden object that keeps the table. Saved as
    "fission180.configurations.ConfigurationsStore": keep the name."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure(obj)

    @staticmethod
    def ensure(obj):
        if "Table" not in obj.PropertiesList:
            # 4 | 16: hidden, and a change of it asks for no recompute
            obj.addProperty("App::PropertyString", "Table", "Fission180", "The table (JSON)", 20)
        bodies.hide_from_timeline(obj)

    def onDocumentRestored(self, obj):
        self.ensure(obj)

    def execute(self, obj):
        return None

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


# -- the table in the design -------------------------------------------------------------------
def store(doc):
    return doc.getObject(STORE) if doc is not None else None


def stored(doc):
    """The table as it was last written, or None (no configured design)."""
    obj = store(doc)
    if obj is None:
        return None
    try:
        table = core.unpack(json.loads(obj.Table))
    except Exception:
        table = None
    return core.check(table)


def _refuse_unreadable(doc):
    """A table that is there but cannot be read is left alone, never written over."""
    if store(doc) is not None and (store(doc).Table or "").strip() and stored(doc) is None:
        from . import configurations_repair

        try:
            newer = configurations_repair.look(doc).newer
        except Exception:
            newer = ""
        raise Error(
            tr("This design has a configuration table that cannot be read: {reason}. It is left as it is.", reason=newer)
            if newer
            else tr(
                "This design has a configuration table that cannot be read: it is damaged. "
                "CONFIGURE > Configuration Table shows what can be repaired."
            )
        )


def is_configured(doc):
    try:
        return stored(doc) is not None
    except Exception:
        return False


def load(doc):
    """The table as it is now: columns whose step, body or parameter was deleted are gone,
    and the active configuration has what the design has. Writes nothing. None when the
    design is not a configured one."""
    table = stored(doc)
    if table is None:
        return None
    core.drop_gone(table, lambda column: exists(doc, column))
    _take_live(doc, table)
    return table


def _take_live(doc, table):
    for _theme, column in core.places(table):
        if column["kind"] == "model" and exists(doc, column):
            column["path"] = _place(doc, column)[1]  # (renumbered, or the step's new kind)
            _note_side(doc, column)
    core.take_live(table, live(doc, table))


def _note_side(doc, column):
    """The column of a sketch dimension keeps the side it is measured to ("side": -1 to the left,
    down or clockwise). FreeCAD's minus is all that says so, and 0 has none: after a row with a
    0 the others came back on the other side (2026-12-23)."""
    if not column["path"].startswith(".Constraints["):
        return
    value = float(parameters._value_at(doc.getObject(column["object"]), column["path"]).Value)
    if value < -1e-9:
        column["side"] = -1
    elif value > 1e-9:
        column.pop("side", None)


def _lost_side(doc, column, text, obj, path):
    """`text` with the minus its column's side needs, when the dimension stands at 0 now."""
    if column.get("side") != -1 or parameters._leftward(obj, path):
        return text
    if _read(doc, text, obj, path).value <= 0:
        return text
    return "-%s" % text if parameters.is_plain_number(text) else "-(%s)" % text


def need(doc):
    table = load(doc)
    if table is None:
        _refuse_unreadable(doc)
        raise Error(
            tr("This design has no configurations yet: CONFIGURE > Create Configured Design makes its table.")
        )
    return table


def _write(doc, table):
    text = json.dumps(core.pack(table), sort_keys=True)
    obj = store(doc)
    if obj.Table != text:
        obj.Table = text
        obj.purgeTouched()  # (nothing is built from it, and the next Undo found the design not up to date)


def create(doc):
    """The design becomes a configured one: a table with one configuration, active, named after
    the design. One undo step. Returns the table."""
    if is_configured(doc):
        raise Error(tr("This design has a configuration table already."))
    _refuse_unreadable(doc)

    def change():
        obj = store(doc) or doc.addObject("App::FeaturePython", STORE)
        ConfigurationsStore(obj)
        obj.Label = "Configurations"
        try:
            if obj.ViewObject is not None:
                obj.ViewObject.ShowInTree = False
        except Exception:
            pass
        table = core.new_table(doc.Label or "Configuration 1")
        _write(doc, table)
        obj.purgeTouched()
        return table

    with timeline_ops.joined(doc, "Create Configured Design"):  # no-tr
        table = change()
    log("configurations: %s is a configured design" % doc.Label)
    return table


_EDITED = []  # [(design, the table its _edit works on and writes at the end)], the innermost last


def _edit(doc, title, change):
    """change(table) as one undo step; the table is written after it. Nothing changes when it
    raises."""
    table = need(doc)
    original.note(doc, table)
    _note_needs(doc, table)
    _EDITED.append((doc.Name, table))
    try:
        with timeline_ops.joined(doc, title):
            result = change(table)
            _write(doc, table)
    finally:
        _EDITED.pop()
    return result


def _inserts_ready(doc, table, now, then):
    """design_insert.made_ready for the inserted parts that change from `now` to `then`."""
    from . import design_insert

    wanted = [
        (doc.getObject(c["object"]), then[c["id"]])
        for _theme, c in core.places(table)
        if c["kind"] == "insert" and now.get(c["id"]) != then.get(c["id"])
    ]
    return design_insert.made_ready(wanted)


def _tried(table, write):
    """The active configuration's values as they are and as they are after write(table)."""
    trial = core.copied(table)
    now = core.resolve(trial, trial["active"])
    write(trial)
    return now, core.resolve(trial, trial["active"])


def one_step(doc, title):
    """`with one_step(doc, title):` several of this module's changes as one undo step."""
    return timeline_ops.joined(doc, title)


# -- what can be configured --------------------------------------------------------------------
def exists(doc, column):
    try:
        if column["kind"] == "parameter":
            return column["name"] in parameters.own_names(doc)
        if column["kind"] == "property" or not column.get("object"):
            return True  # (the configuration's own; the design's plastic rule)
        obj = doc.getObject(column["object"])
        if obj is None:
            return False
        if column["kind"] in more.KINDS:
            return more.there(doc, column)
        if column["kind"] == "insert":
            return _shown_row(obj) is not None  # (Break Link: a part of this design now)
        if column["kind"] == "model":
            return _place(doc, column) is not None
        return True
    except Exception:
        return False


def _place(doc, column):
    """(object, path) of a "model" column. A sketch dimension is found again by what it is
    when constraints before it went (parameters._find_print, as a favourite's star)."""
    obj = doc.getObject(column["object"])
    path = column["path"]
    if obj is None:
        return None
    if path.startswith(".Constraints["):
        key = parameters._constraint_key("%s:%s" % (obj.Name, path))
        found = parameters._find_print(doc, key, column.get("print"))
        return None if found is None else (obj, found.split(":", 1)[1])
    if path in obj.PropertiesList or path == parameters.OFFSET_PATH:
        return obj, path
    if path.startswith((parameters.COIL_PATH, primitive_sizes.PATH)):
        return obj, path
    # another kind of the step (step_replaced) keeps the same size under another name
    same = [
        r["path"]
        for r in parameters._object_rows(obj, parameters.expressions_of(obj))
        if r["label"] == column.get("size")
    ]
    return (obj, same[0]) if len(same) == 1 else None


def aspects(doc, only=None):
    """[{"group", "label", "aspect"}] of everything a column can be made for, in the order the
    Configure dialog lists it: user parameters, then each step (suppress it, its sizes), then
    components and bodies (shown, material, appearance). only: names of objects, and what is there
    for these alone (the sizes of all steps take a second to read in a big design)."""
    found = []
    for name in parameters.own_names(doc) if only is None else ():
        found.append(_aspect(tr("Parameters"), name, "parameter", name=name))
    steps = timeline_ops.steps(doc)
    shown = timeline_ops.display_names(doc, [obj for obj, _body in steps])
    names = {}
    for obj, _body in steps:
        if components.is_component(obj):
            continue
        names[obj.Name] = shown.get(obj.Name) or obj.Label
        if (only is None or obj.Name in only) and timeline_ops.can_suppress(obj):
            found.append(
                _aspect(names[obj.Name], _titled(names[obj.Name], "suppress"), "suppress", obj)
            )
    sizes = only is None or any(name in names for name in only)
    for item in parameters.model_parameters(doc) if sizes else ():
        owner = names.get(item["object"])
        if owner is None or (only is not None and item["object"] not in only):
            continue
        aspect = {"object": item["object"], "path": item["path"], "size": item["label"]}
        key = parameters._constraint_key(parameters.model_key(item))
        if key is not None:
            aspect["print"] = parameters._constraint_print(doc.getObject(key[0]), key[1])
        words = item.get("parameter") or item["label"]
        label = tfmt("{step} {size}", step=owner, size=words)
        if item.get("name") and item["name"] != words:
            label = tfmt("{name} ({size})", name=item["name"], size=label)
        entry = {"group": owner, "label": label, "aspect": dict(aspect, kind="model", label=label)}
        entry["now"] = item.get("shown") or ""
        found.append(entry)
    found += _only(more.aspects(doc, names), only)
    for name, label in core.PROPERTIES.items() if only is None else ():
        found.append(_aspect(tr("This Configuration"), label, "property", name=name))
    for part in components.list_components(doc):
        if only is not None and part.Name not in only:
            continue
        if _shown_row(part) is not None:
            found.append(_aspect(part.Label, _titled(part.Label, "insert"), "insert", part))
        found.append(_aspect(part.Label, _titled(part.Label, "visible"), "visible", part))
        if timeline_ops.can_suppress(part):
            found.append(_aspect(part.Label, _titled(part.Label, "suppress"), "suppress", part))
        if _made_of(part):
            found.append(_aspect(part.Label, _titled(part.Label, "material"), "material", part))
    for body in bodies.present_bodies(doc):
        if (only is not None and body.Name not in only) or not bodies.has_solid(body):
            continue
        name = bodies.shown_name(body)
        for kind in ("visible", "material", "appearance"):
            found.append(_aspect(name, _titled(name, kind), kind, body))
    return found + _only(_rule_aspects(doc), only)


_WORDS = {
    "suppress": tr("Suppress"),
    "visible": tr("Visibility"),
    "material": tr("Physical Material"),
    "appearance": tr("Appearance"),
    "insert": tr("Insert", about="column of a table: which configuration of an inserted design"),
    "sheet_rule": tr("Sheet Metal Rule"),
    "plastic_rule": tr("Plastic Rule"),
}


def _titled(name, kind):
    return tfmt("{name}: {what}", name=name, what=_WORDS[kind])


def _only(entries, only):
    return entries if only is None else [e for e in entries if e["aspect"].get("object") in only]


def _made_of(obj):
    """The bodies a Physical Material column is for: the body, or every one in the component."""
    if not components.is_component(obj):
        return [obj]
    inside = components.present_bodies_in(obj.Document, obj, recursive=True)
    return [body for body in inside if bodies.has_solid(body)]


def _shown_row(component):
    """(row id, name) of the configuration an inserted component shows, or None."""
    from . import design_insert

    return design_insert.configuration_of(component)


def _rule_aspects(doc):
    """Fusion configures sheet metal and plastic rules, one column a component. Here a sheet
    metal rule belongs to a body, a plastic rule to a component or the design."""
    from . import plastic, sheetmetal

    found = []
    for body in sheetmetal.sheet_metal_bodies(doc):
        name = bodies.shown_name(body)
        found.append(_aspect(name, _titled(name, "sheet_rule"), "sheet_rule", body))
    for part, _rule in plastic.plastic_components(doc):
        name = part.Label if part is not None else doc.Label
        found.append(_aspect(name, _titled(name, "plastic_rule"), "plastic_rule", part))
    return found


def inserted_rows(component):
    """[(row id, name)] of the configurations of the design an inserted component comes from."""
    from . import design_insert

    table = stored(design_insert.whole_source(design_insert.source_path(component)))
    return [(r["id"], r["name"]) for r in table["rows"]] if table is not None else []


def rule_names(doc, kind):
    """The rules a cell can take: the design's, then the library's others."""
    if kind == "sheet_rule":
        from . import sheetmetal, sheetmetal_rules

        rows = sheetmetal.design_rules(doc) + sheetmetal_rules.library_rules()
    else:
        from . import plastic

        rows = plastic.design_rules(doc) + plastic.library_rules()
    names = []
    for row in rows:
        if row["name"] not in names:
            names.append(row["name"])
    return names


def _aspect(group, label, kind, obj=None, **more):
    aspect = dict(more, kind=kind, label=label)
    if obj is not None:
        aspect["object"] = obj.Name
    return {"group": group, "label": label, "aspect": aspect}


def aspect_for(doc, kind, obj=None, path=None, name=None):
    """The aspect of `aspects` for a step, body, component or parameter; raises Error."""
    for entry in aspects(doc, None if obj is None else {obj.Name}):
        aspect = entry["aspect"]
        if aspect["kind"] != kind:
            continue
        if kind in ("parameter", "property") and aspect["name"] == name:
            return aspect
        if kind == "plastic_rule" and obj is None and "object" not in aspect:
            return aspect
        if obj is not None and aspect.get("object") == obj.Name:
            if path is None or aspect.get("path") == path:
                return aspect
    what = name or (obj.Label if obj is not None else "")
    raise Error(
        tr("{what} cannot be configured this way.", what=what) if what else tr("that cannot be configured this way.")
    )


# -- the design's own values -------------------------------------------------------------------
def live(doc, table):
    """{column id: what the design has now}. A value the table spells another way ("1 in" for
    25.4 mm) stays as it is spelled. A column that cannot be read now is left out."""
    now = core.resolve(table, table["active"])
    # (off only because a step they need is: their own cell keeps what it says)
    along = timeline_ops.suppressed_along(doc)
    found = {}
    for _theme, column in core.places(table):
        if not exists(doc, column):
            continue  # (deleted, and the table not written since: write_live)
        if table.get("behind") and column["kind"] in core.LATER:
            continue  # (an older version went to another row: the design has the old one's here)
        try:
            value = read_live(doc, column, now.get(column["id"]), along)
        except Exception as exc:
            warn("configurations: %s could not be read: %s" % (column.get("label"), exc))
            continue
        if value is not None:
            found[column["id"]] = value
    return found


def read_live(doc, column, kept=None, along=()):
    """What the design has for `column`; `kept`: the cell's text, given back when it is the
    same value. None: it cannot be told now (the cell stays)."""
    kind = column["kind"]
    if _is_text(doc, column):
        return parameters_text.source(doc, column["name"])
    if kind == "parameter":
        prop = parameters_core.prop_name(column["name"])
        obj = parameters.container(doc)
        return _size_text(doc, obj, prop, kept, column["name"])
    if kind == "model":
        obj, path = _place(doc, column)
        return _size_text(doc, obj, path, kept)
    if kind == "property":
        return kept or ""
    if kind in more.KINDS:
        return more.live(doc, column, kept)
    obj = doc.getObject(column["object"]) if column.get("object") else None
    if kind == "insert":
        return _shown_row(obj)[0]
    if kind == "sheet_rule":
        from . import sheetmetal

        return sheetmetal.body_rule_name(obj)
    if kind == "plastic_rule":
        from . import plastic

        return plastic.assigned_rule_name(doc, obj)
    if kind == "suppress":
        off = timeline_ops.is_suppressed(obj)
        return None if off and obj.Name in along else off
    if kind == "visible":
        if (
            timeline_ops.hidden_by_marker(obj)
            or doc.Name in bodies.PAUSED
            or timeline_ops.is_suppressed(obj)
            or bodies.in_suppressed_component(obj)
            or obj.Name in bodies.consumed(doc)
        ):
            return None  # (hidden by the history marker, a step or a dialog, not by its eye)
        return body_visibility.drawn(obj)
    if kind == "material":
        now = [material.key_of(body) or material.default_key() for body in _made_of(obj)]
        if not now or kept in now:  # (a component: one body in it may have its own column)
            return kept if kept else material.default_key()
        return now[0]
    look = appearance.get(obj)["body"]
    return look["key"] if look else ""


def _is_text(doc, column):
    """A column of a parameter that holds a text (Unit "Text": 'Rev ' + Version)."""
    return column["kind"] == "parameter" and parameters_text.is_text(doc, column["name"])


def _size_text(doc, obj, path, kept, user=None):
    """A size as a cell spells it: its formula, else its number with its unit."""
    if user is not None:
        expr = dict(obj.ExpressionEngine).get(path, "")
        unit = parameters.unit_of_parameter(doc, user)
    else:
        expr = parameters.expressions_of(obj).get(path, "")
        kind = parameters.kind_of_path(obj, path)
        unit = {"length": parameters.design_unit(doc), "angle": "deg"}.get(kind, "")
    formula, value = _formula_and_value(obj, path, expr)
    if kept:
        try:
            got = _read(doc, kept, obj, path, user)
            if formula:
                same = not got.plain and got.freecad == _read(doc, formula, obj, path, user).freecad
            else:
                same = got.plain and abs(got.value - value) <= 1e-7 * max(1.0, abs(value))
            if same:
                return kept
        except Exception:
            pass
    return formula or number_text(value, unit)


def unit_of(doc, column):
    """The unit a number of a size column is in when none is typed with it ("" for a count)."""
    if column["kind"] == "parameter":
        return parameters.unit_of_parameter(doc, column["name"]) or ""
    if column["kind"] in more.SIZES:
        size = more.KINDS[column["kind"]].measure(column)
    else:
        size = parameters.kind_of_path(*_place(doc, column))
    return {"length": parameters.design_unit(doc), "angle": "deg"}.get(size, "")


def same_size(doc, column, one, other):
    """Whether two cells of a size column say the same ("3 in", "76.2 mm"; "a/2", "a / 2")."""
    if one == other:
        return True
    if column["kind"] in more.SIZES:
        kind = more.KINDS[column["kind"]].measure(column)
        read = lambda text: parameters.read(doc, text, kind)
        return _same_read(read, one, other)
    if column["kind"] == "parameter":
        user = column["name"]
        obj, path = parameters.container(doc), parameters_core.prop_name(user)
    else:
        (obj, path), user = _place(doc, column), None
    return _same_read(lambda text: _read(doc, text, obj, path, user), one, other)


def _same_read(read, one, other):
    try:
        a, b = read(str(one)), read(str(other))
    except Exception:
        return False
    if a.plain != b.plain:
        return False
    if a.plain:
        return abs(a.value - b.value) <= 1e-9 * max(1.0, abs(b.value))
    return a.freecad == b.freecad


def _formula_and_value(obj, path, expr):
    if path.startswith(".Constraints[") or path == parameters.OFFSET_PATH:
        value = parameters._value_at(obj, path)
        if not expr and path.startswith(".Constraints["):
            name = obj.Constraints[int(path[len(".Constraints[") : -1])].Name
            expr = parameters.expressions_of(obj).get(".Constraints.%s" % name, "") if name else ""
    else:
        holder = parameters.container(obj.Document)
        rows = {}
        if obj is not holder:
            rows = {r["path"]: r for r in parameters._object_rows(obj, parameters.expressions_of(obj))}
        if path in rows:
            return rows[path]["expression"], float(rows[path]["value"])
        value = getattr(obj, path)
    number = float(getattr(value, "Value", value))
    formula = parameters_core.from_freecad(expr, obj.Name) if expr else ""
    if parameters._leftward(obj, path):  # (its minus is a direction: _set keeps it)
        number, formula = abs(number), parameters_core.without_minus(formula)
    return formula, number


def number_text(value, unit):
    number = parameters.number_text(value / parameters_core.per_unit(unit), 10)
    return "%s %s" % (number, unit) if unit else number


def _read(doc, text, obj, path, user=None):
    if user is not None:
        kind = parameters_core.kind_of_type(obj.getTypeIdOfProperty(path))
        return parameters.read(
            doc, text, kind, unit=parameters.unit_of_parameter(doc, user), skip=user
        )
    return parameters.read(doc, text, parameters.kind_of_path(obj, path))


# -- a value typed or picked in a cell ---------------------------------------------------------
_BARE = re.compile(r"^[-+]?[\d.,\s]+$")


def checked_value(doc, column, value):
    """`value` as the cell keeps it, or Error with the reason."""
    kind = column["kind"]
    if _is_text(doc, column):
        try:
            return parameters_text.read(doc, value, column["name"])[0]
        except parameters_core.ParameterError as exc:
            raise Error(str(exc))
    if kind in ("parameter", "model"):
        text = typed_number.western(value).strip()
        if not text:
            raise Error(tr("Type a value or a formula."))
        if kind == "parameter":
            obj, path, user = (
                parameters.container(doc),
                parameters_core.prop_name(column["name"]),
                column["name"],
            )
            unit = parameters.unit_of_parameter(doc, user)
        else:
            (obj, path), user = _place(doc, column), None
            size = parameters.kind_of_path(obj, path)
            unit = {"length": parameters.design_unit(doc), "angle": "deg"}.get(size, "")
        try:
            got = _read(doc, text, obj, path, user)
        except parameters_core.ParameterError as exc:
            raise Error(str(exc))
        left = kind == "model" and (parameters._leftward(obj, path) or column.get("side") == -1)
        if left and got.value < 0:
            # (it is drawn to the left or down, and that side stays: the cell says "-60 mm" or
            # "-width / 2" for it, and typed again that was refused)
            text, got = _turned(doc, text, got, obj, path)
        if kind == "model":
            _refuse_size(obj, path, got)
        # a number without a unit gets the one it was typed in: the design's units may change
        return number_text(got.value, unit) if got.plain and _BARE.match(text) else text
    if kind in core.SWITCHES:
        return bool(value)
    if kind in more.KINDS:
        return more.checked(doc, column, value)
    if kind == "property":
        return str(value or "").strip()
    if kind == "insert":
        part = doc.getObject(column["object"])
        if value not in [row_id for row_id, _name in inserted_rows(part)]:
            raise Error(tr("The design of {part} has no such configuration.", part=part.Label))
        return value
    if kind in ("sheet_rule", "plastic_rule"):
        if value not in rule_names(doc, kind) and not (kind == "plastic_rule" and not value):
            raise Error(tr("There is no rule '{rule}' in this design or the library.", rule=value))
        return value or ""
    if kind == "material":
        if material.entry(value) is None:
            raise Error(tr("There is no material '{material}' in the libraries.", material=value))
        return value
    if value and find_look(doc, value) is None:
        raise Error(tr("There is no appearance '{appearance}' in the libraries or this design.", appearance=value))
    return value or ""


def _turned(doc, text, got, obj, path):
    """(text, what it reads as) without the minus in front, when that is the minus of all of it."""
    bare = parameters_core.without_minus(text)
    if bare == text and text.startswith("-"):
        bare = text[1:].strip()
    try:
        other = _read(doc, bare, obj, path)
    except parameters_core.ParameterError:
        return text, got
    return (bare, other) if abs(other.value + got.value) < 1e-9 else (text, got)


def _refuse_size(obj, path, got):
    """Raises Error for a size of a step that can never stand in a row."""
    if path.startswith(".Constraints["):
        # (typed on a sketch dimension by hand, a minus turns it to the other side, and the
        # number typed next keeps that side: in a table a row's shape depended on the rows
        # shown before it)
        if got.value < 0:
            raise Error(
                tr(
                    "A size of a sketch cannot be less than 0 in a configuration: every row measures to "
                    "the side it is drawn on."
                )
            )
        return
    if path not in obj.PropertiesList:  # (a coil's or a box's size: its own check says no)
        return
    if got.plain and "Integer" in obj.getTypeIdOfProperty(path):
        from . import pattern_sizes

        whole = int(round(got.value))
        if abs(whole - got.value) > 1e-9:
            raise Error(
                tr("{number} is not a whole number: type one, for example {whole}.", number="%g" % got.value, whole=whole)
            )
        try:
            pattern_sizes.refuse_quantity(obj, path, whole)
        except parameters_core.ParameterError as exc:
            raise Error(str(exc))


def find_look(doc, key):
    return appearance.design_look(doc, key) or appearance.find_any(key)


def value_words(doc, column, value):
    """A cell as the table shows it."""
    kind = column["kind"]
    if kind in core.SWITCHES:
        return core.SWITCHES[kind][0 if value else 1]
    if kind in more.KINDS:
        return more.words(doc, column, value)
    if kind == "material":
        row = material.entry(value)
        return row["label"] if row else str(value)
    if kind == "insert":
        part = doc.getObject(column["object"])
        try:
            return dict(inserted_rows(part))[value]
        except (KeyError, ValueError):  # (its design is not found: the one it shows is known)
            now = _shown_row(part)
            return now[1] if now is not None and now[0] == value else tr("(not found)")
    if kind == "plastic_rule" and not value:
        return tr("None", about="no column, rule, symmetry, tolerance or material condition")
    if kind == "appearance":
        look = find_look(doc, value) if value else None
        return look["label"] if look else (tr("From its material") if not value else str(value))
    return str(value)


def cell_words(doc, table, row_id, column):
    """A configuration's value as a drawing's table says it: a formula worked out with that
    configuration's own values ("width / 2" is "15 mm" where width is 30 mm)."""
    value = core.resolve(table, row_id).get(column["id"])
    if _is_text(doc, column) or column["kind"] == "text":
        try:
            own = (column["name"],) if column["kind"] == "parameter" else ()
            return text_core.evaluate(value, _texts_of(doc, table, row_id, own))
        except (text_core.TextError, KeyError):
            return str(value)
    if column["kind"] not in ("parameter", "model", "joint_limit") or not value or parameters.is_plain_number(str(value)):
        return value_words(doc, column, value)
    try:
        if column["kind"] == "parameter":
            holder, user = parameters.container(doc), column["name"]
            kind = parameters_core.kind_of_type(
                holder.getTypeIdOfProperty(parameters_core.prop_name(user))
            )
            unit = parameters.unit_of_parameter(doc, user)
        elif column["kind"] == "joint_limit":
            kind, unit = more.KINDS["joint_limit"].measure(column), unit_of(doc, column)
        else:
            obj, path = _place(doc, column)
            kind = parameters.kind_of_path(obj, path)
            unit = {"length": parameters.design_unit(doc), "angle": "deg"}.get(kind, "")
        got = parameters.read(doc, _spelled_out(doc, table, row_id, str(value)), kind, unit=unit)
        return number_text(got.value, unit)
    except Exception:
        return str(value)


def _texts_of(doc, table, row_id, _open=()):
    """parameters_text.lookup with the values of configuration `row_id`."""
    now = parameters_text.lookup(doc)
    given = {
        c["name"]: core.resolve(table, row_id)[c["id"]]
        for _t, c in core.places(table)
        if c["kind"] == "parameter"
    }

    def find(name):
        short = name.split("Parameters.", 1)[-1]
        if parameters_text.is_text(doc, short):
            if short in _open:
                raise text_core.TextError(tr("'{parameter}' cannot be worked out from itself.", parameter=short))
            text = given.get(short, parameters_text.source(doc, short))
            return text_core.evaluate(text, _texts_of(doc, table, row_id, _open + (short,)))
        value = now(name)  # (KeyError: no parameter)
        unit = parameters.unit_of_parameter(doc, short)
        formula = _spelled_out(doc, table, row_id, short)
        got = parameters.read(doc, formula, parameters_core.PARAMETER_UNITS.get(unit), unit=unit or None)
        return App.Units.Quantity(got.value, value.Unit) if hasattr(value, "Unit") else got.value

    def test(condition):
        formula = _spelled_out(doc, table, row_id, "if(%s; 1; 0)" % condition)
        return parameters.read(doc, formula, "number", unit="mm").value != 0

    find.test = test
    return find


def _spelled_out(doc, table, row_id, text, depth=0):
    """A formula with each user parameter in it replaced by what it is in configuration
    `row_id`: its cell's value, else its own formula, spelled out the same way."""
    if depth > 20:
        raise Error(tr("The formula goes round in a circle."))
    values = core.resolve(table, row_id)
    given = {
        c["name"]: values[c["id"]] for _t, c in core.places(table) if c["kind"] == "parameter"
    }
    rows = {r["name"]: r["shown"] for r in parameters.user_rows(doc)}
    units = {r["name"]: r["unit"] for r in parameters.user_rows(doc)}

    def put(word):
        if word not in rows:
            return word
        shown = str(given.get(word, rows[word]))
        if parameters.is_plain_number(shown):
            return "(%s)" % shown
        inner = _spelled_out(doc, table, row_id, shown, depth + 1)
        kind = parameters_core.PARAMETER_UNITS.get(units[word])
        got = parameters.read(doc, inner, kind, unit=units[word] or None)
        return "(%s)" % number_text(got.value, units[word])

    return parameters_text.replace_names(text, put)


def off_along(doc, table):
    """{row id: {column id: name of the step that switches this one off}} for the Suppress cells that say
    Unsuppressed although their step is off in that row: a step it stands on is (Fusion names it in
    the cell's tip too)."""
    columns = [c for _theme, c in core.places(table) if c["kind"] == "suppress"]
    there = {c["object"]: c for c in columns if doc.getObject(c["object"]) is not None}
    if len(there) < 2:
        return {}
    try:
        stands = timeline_ops.StandsOn(doc, sorted(there), table.get("needs"))
        seen = table.get("along") or {}
        found = {}
        for row in table["rows"]:
            values = core.resolve(table, row["id"])
            off = {name for name, column in there.items() if values.get(column["id"])}
            why = seen.get(_off_key(off))
            if why is None:
                why = stands.off(off)
            told = {
                there[name]["id"]: _step_name(doc, there[by])
                for name, by in why.items()
                if name in there and name not in off and by in there
            }
            if told:
                found[row["id"]] = told
        return found
    except Exception as exc:
        warn("configurations: what each step stands on: %s" % exc)
        return {}


def _note_needs(doc, table):
    """What each step with a Suppress column stands on, noted while it is on."""
    names = {c["object"] for _t, c in core.places(table) if c["kind"] == "suppress"}
    needs = {n: v for n, v in (table.get("needs") or {}).items() if n in names}
    fresh = [
        n
        for n in (names if core.is_first(table, table["active"]) else names - set(needs))
        if doc.getObject(n) is not None and not timeline_ops.is_suppressed(doc.getObject(n))
    ]
    if fresh:
        found = timeline_ops.StandsOn(doc, sorted(n for n in names if doc.getObject(n) is not None))
        needs.update({n: sorted(found.needs.get(n, ())) for n in fresh})
    table.pop("needs", None)
    if needs:
        table["needs"] = needs


def _off_key(names):
    return "|".join(sorted(names))


def _step_name(doc, column):
    label = column_label(doc, column)
    return label.replace(tfmt(": {what}", what=_WORDS["suppress"]), "") if label.endswith(": Suppress") else label


def _note_along(doc, table, row):
    """Which steps went off along in the row the design has now: the table's cells say it, also
    for the rows with the same steps off, without working it out."""
    columns = [c["object"] for _t, c in core.places(table) if c["kind"] == "suppress"]
    if len(columns) < 2:
        table.pop("along", None)
        return

    def key(row_id):
        values = core.resolve(table, row_id)
        return _off_key(
            c["object"]
            for _t, c in core.places(table)
            if c["kind"] == "suppress" and values.get(c["id"])
        )

    along = timeline_ops.suppressed_along(doc)
    seen = {k: v for k, v in (table.get("along") or {}).items() if k in {key(r["id"]) for r in table["rows"]}}
    seen[key(row)] = {n: sorted(by)[0] for n, by in along.items() if n in columns}
    table["along"] = seen


def column_label(doc, column):
    """A column's name now (the step or body may have been renamed since)."""
    kind = column["kind"]
    if kind == "property":  # (kept in the design in English)
        return core.PROPERTIES.get(column.get("name")) or column.get("label", "")
    if kind == "model":
        before, size, after = column.get("label", "").rpartition(column.get("size") or "\0")
        return before + known_text(size) + after
    if kind in ("parameter", core.THEME):
        return column.get("label", "")
    obj = doc.getObject(column["object"]) if column.get("object") else None
    if kind == "plastic_rule" and obj is None:
        return _titled(doc.Label, kind)
    if obj is None:
        return column.get("label", "")
    if kind in more.KINDS:
        steps = lambda: timeline_ops.display_names(doc, [step for step, _body in timeline_ops.steps(doc)])
        return more.title(doc, column, steps)
    if kind == "suppress" and not components.is_component(obj):
        # (every step is asked for: they are numbered per kind)
        steps = [step for step, _body in timeline_ops.steps(doc)]
        return _titled(timeline_ops.display_names(doc, steps).get(obj.Name) or obj.Label, kind)
    return _titled(bodies.shown_name(obj) if bodies.is_body(obj) else obj.Label, kind)


# -- the design takes the values of a configuration --------------------------------------------
def _apply(doc, table, values, row=None, stood=None):
    """The design takes `values` ({column id: value}, only what differs). Inside an undo step.
    Raises Error when a value cannot be set at all: the caller's step takes it all back."""
    if stood is None:
        stood = original.before(doc, table)
    by_kind = {}
    for _theme, column in core.places(table):
        if column["id"] in values:
            by_kind.setdefault(column["kind"], []).append((column, values[column["id"]]))
    switches = by_kind.get("suppress", [])
    off = [column["object"] for column, value in switches if value]
    on = [column["object"] for column, value in switches if not value]
    # a step that goes off goes first (the new sizes may not fit it), one that comes back
    # comes last (the old ones may not); what comes back with it but should stay off goes again
    if off:
        timeline_ops.suppress(doc, off)
    for column, value in by_kind.get("insert", []):
        from . import design_insert

        try:
            design_insert.switch_configuration(doc.getObject(column["object"]), value)
        except ValueError as exc:
            raise Error(str(exc))
    _set_rules(doc, by_kind)
    resting = more.resting_holes(doc, table) if on else []
    sizes = by_kind.get("parameter", []) + by_kind.get("model", [])
    if more.apply_first(doc, by_kind) and not sizes:
        original.fit_frames(doc, table)
        timeline_ops.recompute_kept(doc)
    _set_sizes(doc, sizes)
    if sizes and original.fit_frames(doc, table):
        timeline_ops.recompute_kept(doc)
    if on:
        timeline_ops.unsuppress(doc, on, hold=True)
    wanted = {}
    for _theme, column in core.places(table):
        if column["kind"] == "suppress":
            wanted[column["object"]] = values.get(
                column["id"], core.resolve(table, table["active"]).get(column["id"])
            )
    again = [n for n, v in wanted.items() if v and not timeline_ops.is_suppressed(doc.getObject(n))]
    if again:
        timeline_ops.suppress(doc, again)
    timeline_ops.suppress_on_their_own(doc, [n for n, v in wanted.items() if v])
    more.finish_holes(doc, resting)
    # (a component's first: a body in it with a column of its own keeps that one)
    whole = lambda item: not components.is_component(doc.getObject(item[0]["object"]))
    for column, value in sorted(_with_bodies_inside(doc, table, by_kind.get("material", [])), key=whole):
        try:
            for body in _made_of(doc.getObject(column["object"])):
                material.assign(body, value)
        except material.MaterialError as exc:
            raise Error(str(exc))
    for column, value in by_kind.get("appearance", []):
        _set_look(doc, doc.getObject(column["object"]), value)
    # (in this undo step, and before anybody reads the design: the hidden copy an export, an
    # insert and a drawing are made from left a part where it was jointed in another row)
    original.settle(doc, table, row or table["active"], stood)
    if by_kind.get("visible"):
        # FreeCAD opens an undo step at the first change made in it, and without a window an eye
        # does not count as one: Undo gave the other row back and left the body hidden
        # (2026-12-23). The table is written after this anyway.
        store(doc).Table += " "
    for column, value in by_kind.get("visible", []):
        set_shown(doc.getObject(column["object"]), value)
    if switches:
        # (a joint that rested took neither: it came back where it was let go, and the cell followed it)
        for column, value in _joint_cells(table, row or table["active"]):
            if column["id"] not in values and value is not None:
                by_kind.setdefault(column["kind"], []).append((column, value))
    more.apply_joints(doc, table, by_kind)
    if switches:
        _note_along(doc, table, row or table["active"])


def _joint_cells(table, row_id):
    cells = core.resolve(table, row_id)
    kinds = ("joint_limit", "joint_value")
    return [(c, cells.get(c["id"])) for _theme, c in core.places(table) if c["kind"] in kinds]


def _with_bodies_inside(doc, table, wanted):
    """`wanted` ([(material column, value)]) and, for a component in it, the columns of the bodies
    in it too: their value may be the same in both rows, and the component's just went over it."""
    ids = {column["id"] for column, _value in wanted}
    parts = [doc.getObject(column["object"]) for column, _value in wanted]
    inside = {b.Name for p in parts if components.is_component(p) for b in _made_of(p)}
    row = core.resolve(table, table["active"]) if inside else {}
    more = [
        (column, row[column["id"]])
        for _theme, column in core.places(table)
        if column["kind"] == "material"
        and column["object"] in inside
        and column["id"] not in ids
        and column["id"] in row
    ]
    return wanted + more


def _set_rules(doc, by_kind):
    """(Before the sizes: a flange's own value may be a formula on its rule's thickness.)"""
    try:
        for column, value in by_kind.get("sheet_rule", []):
            from . import sheetmetal_rules

            sheetmetal_rules.set_body_rule(doc.getObject(column["object"]), value)
        for column, value in by_kind.get("plastic_rule", []):
            from . import plastic

            part = doc.getObject(column["object"]) if column.get("object") else None
            plastic.assign_rule(doc, value, part)
    except ValueError as exc:
        raise Error(str(exc))
    if by_kind.get("sheet_rule") or by_kind.get("plastic_rule"):
        timeline_ops.recompute_kept(doc)


def _set_look(doc, body, key):
    old = appearance.get(body)["body"]
    if old is not None and appearance.find(old["key"]) is None:
        appearance.keep_look(doc, old)  # (a look of this design only: the other rows need it)
    look = find_look(doc, key) if key else None
    if key and look is None:
        raise Error(tr("The appearance '{appearance}' is not in this design any more.", appearance=key))
    appearance.set_body(body, look, keep_faces=True)
    if App.GuiUp:
        appearance.apply(body)


def _set_sizes(doc, items):
    if not items:
        return
    holder = parameters.container(doc)
    sizes = []
    for column, text in items:
        if column["kind"] == "parameter":
            obj, path, user = holder, parameters_core.prop_name(column["name"]), column["name"]
        else:
            (obj, path), user = _place(doc, column), None
        sizes.append((column, text, obj, path, user))
    # numbers before formulas, and the old formulas let go first: "a = b * 2" with "b = 5"
    # becomes "b = a / 2" with "a = 10" without going round in a circle on the way
    for _column, _text, obj, path, user in sizes:
        if user is not None and dict(obj.ExpressionEngine).get(path):
            now = getattr(obj, path)
            parameters.set_expression(obj, path, None)
            setattr(obj, path, now)
    waiting = sorted(sizes, key=lambda s: not parameters.is_plain_number(s[1]))
    reason = ""
    for _round in range(len(waiting) + 1):
        left = []
        for size in waiting:
            column, text, obj, path, user = size
            try:
                if user is not None:
                    parameters.set_user(doc, user, text)
                else:
                    text = _lost_side(doc, column, text, obj, path)
                    parameters.set_model(
                        doc, {"object": obj.Name, "path": path}, text, parameters.design_unit(doc)
                    )
            except Exception as exc:  # (a sketch that cannot take one size before another)
                reason = tfmt("{size} = {value}: {error}", size=column.get("label", ""), value=text, error=str(exc))
                left.append(size)
        timeline_ops.recompute_kept(doc)
        if not left:
            return
        if len(left) == len(waiting):
            break
        waiting = left
    raise Error(reason)


def set_shown(obj, shown):
    """An eye of the browser: a component hides with what is in it, and shows again what was
    shown inside (browser_ui._component_eye, eye_memory)."""
    if not components.is_component(obj):
        body_visibility.set_shown(obj, shown)
        return
    from . import eye_memory

    inside = [
        o
        for o in obj.Document.Objects
        if (bodies.is_body(o) or components.is_component(o) or o.TypeId == body_visibility.SKETCH)
        and components.is_inside(o, obj)
        and o is not obj
    ]
    if shown:
        names = eye_memory.recall(obj)
        body_visibility._set(obj, True)
        for item in inside:
            if (names is None and item.TypeId != body_visibility.SKETCH) or (
                names is not None and item.Name in names
            ):
                body_visibility.set_shown(item, True)
        eye_memory.forget(obj)
        return
    if not body_visibility.drawn(obj):
        return
    eye_memory.remember(obj, {o.Name for o in inside if body_visibility.drawn(o)} | {obj.Name})
    for item in inside:
        body_visibility.set_shown(item, False)
    body_visibility._set(obj, False)


# -- switching ---------------------------------------------------------------------------------
def activate(doc, row_id):
    """The design becomes configuration `row_id`, one undo step. Returns "" or what is broken
    in it (Fusion makes it active all the same and marks the steps, so that it can be put
    right). Raises Error, with nothing changed, when it cannot be made at all."""
    table = need(doc)
    item = core.row(table, row_id)
    if row_id == table["active"] and not table.get("behind"):
        return problems(doc)

    def change(table):
        _switch(doc, table, row_id)

    now, then = core.resolve(table, table["active"]), core.resolve(table, row_id)
    ACTIVATING.add(doc.Name)
    try:
        with _inserts_ready(doc, table, now, then):
            _edit(doc, "Activate Configuration", change)  # no-tr
    except ValueError as exc:
        raise Error(str(exc))
    finally:
        ACTIVATING.discard(doc.Name)
    log("configurations: %s is active" % item["name"])
    return problems(doc)


def _switch(doc, table, row_id):
    now = core.resolve(table, table["active"])
    then = core.resolve(table, row_id)
    SWITCHING.add(doc.Name)  # (a drawing of the old one must not take the new one's solids)
    try:
        late = {c["id"] for _t, c in core.places(table) if c["kind"] in core.LATER and exists(doc, c)}
        late = late if table.pop("behind", None) else ()
        _apply(doc, table, {k: v for k, v in then.items() if now.get(k) != v or k in late}, row_id)
    finally:
        SWITCHING.discard(doc.Name)
    table["active"] = row_id


def behind_words(table):
    """"" or, after an older Fission 180 switched the design, which columns it could not take along."""
    if not table.get("behind"):
        return ""
    names = [c.get("label", "") for _t, c in core.places(table) if c["kind"] in core.LATER]
    old = [r["name"] for r in table["rows"] if r["id"] == table["behind"]]
    now, columns = core.active(table)["name"], ", ".join(names)
    if not old:
        return tr(
            "An older Fission 180 made {configuration} the active configuration. It does not know the columns {columns}: "
            "the design has them still as in another one. Click in front of {configuration} to bring them along.",
            configuration=now,
            columns=columns,
        )
    return tr(
        "An older Fission 180 made {configuration} the active configuration. It does not know the columns {columns}: "
        "the design has them still as in {other}. Click in front of {configuration} to bring them along.",
        configuration=now,
        columns=columns,
        other=old[0],
    )


def problems(doc):
    """"" or what fails in the active configuration, in words for the person."""
    table = stored(doc)
    if table is None:
        return ""
    return _broken_words(doc, core.active(table)["name"], signs=original.signs(doc, table))


_EMPTY = kept_shape.Kept(lambda shape: parameters._solid_empty(shape))


def _empty(obj, shape):
    """parameters' look whether a solid step has nothing solid left, kept until the step has another shape.
    (It takes the volume of every step of the design, seconds in a big one, and most of them are what they
    were in the configuration before.)"""
    if shape is None:
        return False
    found = _EMPTY.of(obj)
    return True if found is None else found


def look_ahead(doc):
    """A generator that looks at one solid step after the other, so that activate() finds the answers there:
    the table asks for some whenever the person does nothing (configurations_ui)."""
    for name in [obj.Name for obj in doc.Objects if _is_solid_step(obj)]:
        obj = doc.getObject(name)
        if obj is not None:
            _empty(obj, getattr(obj, "Shape", None))
        yield


def _is_solid_step(obj):
    kind = obj.TypeId
    return kind.startswith("PartDesign::") and kind not in parameters.SKIP_TYPES + parameters.NOT_SOLID_STEPS


def _broken_words(doc, name, before=None, signs=None):
    """What fails in configuration `name`, the active one: everything, or, with `before`
    (parameters.broken_problems), what did not fail then."""
    from . import instances

    # (the copies of a component that is off are empty on purpose: no step of theirs fails)
    instances.follow_suppressed(doc)
    empty = {
        step.Name
        for body in bodies.list_bodies(doc)
        if instances.emptied(body)
        for step in [body] + list(body.Group)
    }
    labels = parameters._step_names(doc)
    parts = []
    busy.step(tr("looking whether every step still works"))
    problems_now = parameters.broken_problems(doc, signs, empty=_empty)
    for failed, found in problems_now.items():
        fresh = [why for key, why in found.items() if key not in (before or {}).get(failed, {})]
        if failed in empty or not fresh:
            continue
        for step in _told_at(doc, doc.getObject(failed), before is None):
            if _only_its_sketch(step, set(problems_now) - empty):
                continue  # (the sketch it was made from says what to do)
            why = fresh[0]
            if step.Name != failed:  # (a Hole's own sketch: the Hole says it)
                why = timeline_ops.problem(step)[1] or why
            if parts and why == timeline_ops.NOTHING_BEFORE:
                continue  # (the step before it says what to do)
            line = tfmt("{step}: {why}", step=labels.get(step.Name) or step.Label, why=why)
            if line not in parts:
                parts.append(line)
    if not parts:
        return ""
    words = tr("{configuration} has a step that fails. {steps}", configuration=name, steps=tjoin("; ", parts))
    warn("configurations: %s" % words)
    return words


def _only_its_sketch(step, failed):
    """Whether `step` fails because the sketch it is made from does ("a curve was deleted" was said of an
    Extrude whose sketch had a size of 0)."""
    profile = getattr(step, "Profile", None)
    sketch = profile[0] if isinstance(profile, (tuple, list)) and profile else profile
    seen = 0
    while sketch is not None and seen < 4:  # (an Extrude's own profile helper stands in between)
        if sketch.Name in failed and sketch.isDerivedFrom("Sketcher::SketchObject"):
            return not timeline_ops.is_helper(sketch)
        inner = [o for o in sketch.OutList if o.isDerivedFrom("Sketcher::SketchObject")]
        sketch, seen = (inner[0] if inner else None), seen + 1
    return False


def _told_at(doc, obj, steps_only):
    """The steps a failure of `obj` is told at: itself, or the steps a hidden helper belongs to.
    None of them when it is off."""
    if timeline_ops.is_suppressed(obj):
        return []
    if timeline_ops.is_helper(obj):
        return [
            user
            for user in obj.InList
            if timeline_ops._is_step(user) and not timeline_ops.is_suppressed(user)
        ]
    if steps_only and not timeline_ops._is_step(obj) and obj.TypeId != "App::VarSet":
        return []  # (a drawing's view, say: no step of the design)
    return [obj]


# -- changing the table ------------------------------------------------------------------------
def add_columns(doc, wanted):
    """Columns for `wanted` aspects (aspects / aspect_for), one undo step. Returns their ids."""
    return configure(doc, wanted, [])


def configure(doc, wanted, unwanted):
    """The Configure dialog's OK: columns for the `wanted` aspects, the columns `unwanted` (ids)
    gone, one undo step. Returns the new columns' ids."""

    def change(table):
        made, along = [], timeline_ops.suppressed_along(doc)
        for column_id in unwanted:
            core.remove_column(table, column_id)
        for aspect in wanted:
            if aspect["kind"] in ("material", "appearance"):
                made_of = _made_of(doc.getObject(aspect["object"]))
                for body in made_of if aspect["kind"] == "material" else ():
                    if not _known_material(body):
                        raise Error(
                            tr(
                                "{body} has the material {material}, which is not in Fission 180's libraries: give "
                                "it another one first.",
                                body=body.Label,
                                material=bodies.material_name(body),
                            )
                        )
            value = read_live(doc, aspect, along=along)
            if value is None and aspect["kind"] == "suppress":
                value = False  # (off with the step it stands on, in this row: by itself it is on)
            elif value is None and aspect["kind"] == "visible":
                value = True  # (not to be seen now for another reason than its eye)
            made.append(core.add_column(table, aspect, value))
        return made

    return _edit(doc, "Configure", change)


def _known_material(body):
    if material.key_of(body):
        return True
    return material.effective(body)[0].endswith("(default)")


def set_cell(doc, row_id, column_id, value):
    """A value typed or picked in the table, one undo step. On the active configuration the
    design follows at once, and a size that would break it is refused with the reason
    (parameters.change_checked), nothing changed."""
    set_cells(doc, [(row_id, column_id, value)])


def set_cells(doc, changes):
    def write(table):
        for row_id, column_id, value in changes:
            _holder, column = core.place_of(table, column_id)
            if column["kind"] != core.THEME:
                value = checked_value(doc, column, value)
            core.set_cell(table, row_id, column_id, value)

    _write_and_follow(doc, write)


def set_values(doc, row_id, values):
    """Configuration `row_id`, and no other, gets `values` ({column id: value}), also those in
    a theme table (core.give). Otherwise as set_cell."""

    def write(table):
        checked = {
            column_id: checked_value(doc, core.place_of(table, column_id)[1], value)
            for column_id, value in values.items()
        }
        core.give(table, row_id, checked)

    _write_and_follow(doc, write)


def rewrite(doc, title, write, gone=()):
    """write(table) changes the table as it likes (a file read into it, many rows at once), one undo
    step; it may be called twice, on copies. The design follows its active configuration, which may be
    another one after it. gone: ids of the configurations it deletes. Raises Error, with nothing
    changed, when the active one cannot be built with it."""
    from . import animation

    _write_and_follow(doc, write, title, lambda: animation.forget_configurations(doc, gone))


def _write_and_follow(doc, write, title="Edit Configuration Table", after=None):  # no-tr
    def change(table):
        now, shown = core.resolve(table, table["active"]), table["active"]
        stood = original.before(doc, table)
        write(table)
        then = core.resolve(table, table["active"])
        values = {k: v for k, v in then.items() if k not in now or now[k] != v}
        if values:
            signs = original.signs(doc, table)
            before = parameters.broken_problems(doc, signs, empty=_empty)
            if table["active"] != shown:
                SWITCHING.add(doc.Name)  # (as in _switch)
            try:
                _apply(doc, table, values, stood=stood)
            finally:
                SWITCHING.discard(doc.Name)
            broken = _broken_words(doc, core.active(table)["name"], before, signs)
            if broken:
                raise Error(broken)
        if after is not None:
            after()

    table = need(doc)
    try:
        with _inserts_ready(doc, table, *_tried(table, write)):
            _edit(doc, title, change)
    except ValueError as exc:
        raise Error(str(exc))


def set_column(doc, column_id, action):
    """A column's right-click entry for a switch: "on", "off" or "invert" in every row
    (Suppress All / Show All, Unsuppress All / Hide All, Invert)."""
    table = need(doc)
    rows = core.rows_of(table, column_id)
    set_cells(
        doc,
        [
            (
                r["id"],
                column_id,
                {"on": True, "off": False}.get(action, not r["cells"].get(column_id)),
            )
            for r in rows
        ],
    )


def add_rows(doc, count=1):
    return _edit(doc, "Add Configurations", lambda t: core.add_rows(t, count))  # no-tr


def copy_rows(doc, row_ids):
    return _edit(doc, "Duplicate Configuration", lambda t: core.copy_rows(t, row_ids))  # no-tr


def property_of(doc, row_id, name):
    """The Part Number or Description ("part_number", "description") configuration `row_id`
    (None: the active one) has in its table, "" when it has none."""
    table = stored(doc)
    if table is None:
        return ""
    for holder, column in core.places(table):
        if column["kind"] == "property" and column["name"] == name:
            try:
                return core.resolve(table, row_id or table["active"]).get(column["id"]) or ""
            except core.ConfigurationError:
                return ""
    return ""


def rename_row(doc, row_id, name):
    _edit(doc, "Rename Configuration", lambda t: core.rename_row(t, row_id, name))  # no-tr


def move_row(doc, row_id, index):
    _edit(doc, "Move Configuration", lambda t: core.move_row(t, row_id, index))  # no-tr


def delete_rows(doc, row_ids):
    """Deleting the active configuration makes the original one active first (Fission 180's
    choice: how Fusion does it is not confirmed)."""
    from . import animation

    table = need(doc)
    first = table["rows"][0]["id"]
    leaves = table["active"] in row_ids and first not in row_ids

    def change(table):
        if leaves:
            _switch(doc, table, first)
        core.delete_rows(table, row_ids)
        animation.forget_configurations(doc, row_ids)

    now = core.resolve(table, table["active"])
    then = core.resolve(table, first) if leaves else now
    try:
        with _inserts_ready(doc, table, now, then):
            _edit(doc, "Delete Configuration", change)  # no-tr
    except ValueError as exc:
        raise Error(str(exc))


def remove_column(doc, column_id):
    _edit(doc, "Remove Column", lambda t: core.remove_column(t, column_id))  # no-tr


def move_column(doc, column_id, index):
    _edit(doc, "Move Column", lambda t: core.move_column(t, column_id, index))  # no-tr


# -- theme tables ------------------------------------------------------------------------------
def make_theme(doc, column_ids, name="Custom Theme"):  # no-tr
    return _edit(doc, "Create Theme Table", lambda t: core.make_theme(t, column_ids, name))  # no-tr


def move_to_theme(doc, column_id, theme_id):
    _edit(doc, "Move to Theme Table", lambda t: core.move_to_theme(t, column_id, theme_id))  # no-tr


def move_to_top(doc, column_id):
    _edit(doc, "Move to Top Table", lambda t: core.move_to_top(t, column_id))  # no-tr


def add_theme_row(doc, theme_id, source=None):
    return _edit(doc, "Add Theme", lambda t: core.add_theme_row(t, theme_id, source))  # no-tr


def rename_theme_row(doc, theme_id, row_id, name):
    _edit(doc, "Rename Theme", lambda t: core.rename_theme_row(t, theme_id, row_id, name))  # no-tr


def rename_theme(doc, theme_id, name):
    _edit(doc, "Rename Theme Table", lambda t: core.rename_theme(t, theme_id, name))  # no-tr


def delete_theme_row(doc, theme_id, row_id):
    _edit(doc, "Delete Theme", lambda t: core.delete_theme_row(t, theme_id, row_id))  # no-tr


# -- another configuration than the active one, the design left alone ---------------------------
class Variants:
    """A hidden copy of a design that can be switched to any of its configurations: for a
    linked component, an export and a drawing of one that is not active. The design itself
    (open or not, in its own tab) is not touched. Use with `with`; `path` a saved design, or
    `doc` an open one as it is now (saved or not)."""

    def __init__(self, path=None, doc=None):
        self.path = path or (doc.FileName if doc is not None else "")
        self.source = doc if path is None else None
        self.doc = None
        self._copy = None

    def __enter__(self):
        from . import derive

        try:
            copy = _open_copy(self.source) if self.source is not None else derive._Copy(self.path)
            self._copy = copy
            self.doc = self._copy.__enter__()
        except derive.DeriveError as exc:
            raise Error(str(exc))
        if not is_configured(self.doc):
            self.__exit__(None, None, None)
            raise Error(tr("This design has no configurations."))
        for page in self.doc.findObjects("TechDraw::DrawPage"):
            page.KeepUpdated = False  # (nobody sees its drawings: they need not be drawn)
        return self

    def __exit__(self, *exc):
        copy, self._copy = self._copy, None
        if copy is not None:
            copy.__exit__(*exc)
        return False

    def use(self, row_id):
        """The copy becomes configuration `row_id`. Raises Error with what fails in it: nobody
        sees the copy, so a file, a part or a view made of it would be wrong without a word."""
        # (FreeCAD gives the active design an undo step of its own, "-> Activate Configuration",
        # when another design opens one: the copy is the active one until this one is done)
        if App.ActiveDocument is not self.doc:
            App.setActiveDocument(self.doc.Name)
        broken = activate(self.doc, row_id)
        if broken:
            raise Error(broken)

    def table(self):
        return load(self.doc)

    def parts(self, row_id):
        """[{"name", "label", "shape", "look", "material"}] of the bodies configuration
        `row_id` has: those with a solid that its table does not hide. "shape" is in the
        design's own coordinates; "local" in those of the component the body is in, "inside" the
        components around it, the outermost first: [(name, label, placement)]."""
        from . import design_insert

        self.use(row_id)
        off = hidden_by_table(self.doc)
        found = []
        for body in design_insert.source_bodies(self.doc):
            if body.Name in off or bodies.in_suppressed_component(body):
                continue
            found.append(
                {
                    "name": body.Name,
                    "label": body.Label,
                    "shape": bodies.global_shape(body).copy(),
                    "local": bodies.baked(body.Shape).copy(),
                    "made_by": taken_over.origins(body),
                    "inside": [
                        (c.Name, c.Label, App.Placement(c.Placement))
                        for c in design_insert._chain(body)
                    ],
                    "look": getattr(body, appearance.PROP, ""),
                    "material": material.key_of(body),
                }
            )
        return found


def in_a_copy(doc):
    """True for the hidden copy of a design that Variants works in."""
    return os.path.basename(doc.FileName or "").startswith(".fission180-")


def _open_copy(doc):
    """derive._Copy of a design that is open: a copy of what is in memory now, saved or not.
    Beside the design's own file when it has one: the designs it links are found from there."""
    from . import derive

    class OpenCopy(derive._Copy):
        def _write(self, target):
            try:
                design_save.save_copy(doc, target)
            except Exception as exc:  # (a folder that cannot be written: derive's own way out)
                raise OSError(str(exc))
            if not os.path.isfile(target):
                raise OSError("not written")  # no-tr

        def __enter__(self):
            self.place = None
            if not self.path or not os.path.isfile(self.path):
                self.place = tempfile.mkdtemp(prefix="fission180-configurations-")
                self.path = os.path.join(self.place, "design.FCStd")
                open(self.path, "w").close()
            try:
                return super().__enter__()
            except BaseException:
                self._tidy()
                raise

        def __exit__(self, *exc):
            try:
                return super().__exit__(*exc)
            finally:
                self._tidy()

        def _tidy(self):
            if self.place:
                shutil.rmtree(self.place, ignore_errors=True)

    return OpenCopy(doc.FileName)


def hidden_by_table(doc):
    """{names} of the bodies the active configuration's Visibility columns hide, on their own
    or with a component around them."""
    table = load(doc)
    if table is None:
        return set()
    values = core.resolve(table, table["active"])
    off = [
        doc.getObject(c["object"])
        for _theme, c in core.places(table)
        if c["kind"] == "visible" and values.get(c["id"]) is False
    ]
    found = set()
    for obj in off:
        if bodies.is_body(obj):
            found.add(obj.Name)
        elif obj is not None:
            found |= {b.Name for b in bodies.list_bodies(doc) if components.is_inside(b, obj)}
    return found


# -- the rest of the program tells the table ---------------------------------------------------
def parameter_renamed(doc, old, new):
    """parameters.rename_user, inside its undo step."""
    table = stored(doc)
    if table is None:
        return
    core.rename_parameter(table, old, new, parameters_text.replace_names, parameters_text.names(doc))
    _write(doc, table)


def parameter_users(doc, name):
    """The configurations whose formulas name the parameter (it cannot be deleted then)."""
    table = stored(doc)
    if table is None:
        return []
    return [
        tr("the configuration table ({configuration})", configuration=n)
        for n in core.uses_parameter(table, name, parameters_text.replace_names, parameters_text.names(doc))
    ]


def write_live(doc):
    """What the design has now goes into the active configuration's cells (before a save: the
    file is read by designs that insert a configuration of this one). In no undo step, so a
    column whose step is gone stays written: Undo may bring the step back, and its column with
    every configuration's values with it (lost after a save, 2026-12-23)."""
    table = stored(doc)
    if table is not None:
        _take_live(doc, table)
        original.note(doc, table)
        _write(doc, table)


def forget_deleted(doc):
    """Steps, bodies, components or parameters were deleted (inside that undo step): their
    columns go now. Left in the table, they were the columns of the next step that FreeCAD
    gave the same name ("Fillet001"), with values the person never gave it. Never raises."""
    try:
        table = stored(doc)
        if table is None:
            return
        names = set(parameters.own_names(doc))

        def there(column):
            if column["kind"] == "parameter":
                return column["name"] in names
            return not column.get("object") or doc.getObject(column["object"]) is not None

        if core.drop_gone(table, there):
            _write(doc, table)
    except Exception as exc:
        warn("configurations: the columns of what was deleted were not removed: %s" % exc)


def step_replaced(old, new):
    """An edit made `new` in the place of the step `old` (another kind of extrude, a fillet
    made a set...), before `old` goes and inside the edit's undo step: the columns of `old` are
    `new`'s, with every configuration's values. Never raises."""
    try:
        doc = new.Document
        table = stored(doc)
        if table is None:
            return
        # (also in the table that is being edited, and written after this: the chamfer that the sizes of a row broke
        # was made another way while that row was switched to, and its column went on naming the step that was gone)
        for one in [table] + [edited for name, edited in _EDITED if name == doc.Name]:
            mine = [c for _theme, c in core.places(one) if c.get("object") == old.Name]
            for column in mine:
                column["object"] = new.Name
            one.pop("along", None)  # (they name the old step)
            one.pop("needs", None)
            if mine and one is table:
                _write(doc, table)
    except Exception as exc:
        warn("configurations: the columns of %s were not kept: %s" % (old.Label, exc))


class _Watch:
    def slotStartSaveDocument(self, doc, _name):
        try:
            write_live(doc)
        except Exception as exc:
            warn("configurations: the table was saved as it was last written: %s" % exc)


_WATCH = {"observer": None}


def watch():
    if _WATCH["observer"] is None:
        _WATCH["observer"] = _Watch()
        App.addDocumentObserver(_WATCH["observer"])


try:  # (a design with a table loads this module as it opens: its hidden object's class)
    watch()
except Exception as _exc:
    warn("configurations: not watching saves: %s" % _exc)
