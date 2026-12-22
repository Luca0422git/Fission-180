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

from . import appearance, bodies, body_visibility, components, log, material, parameters
from . import configurations_core as core
from . import parameters_core, timeline_ops, warn

STORE = "Fission180Configurations"  # the hidden object's name (saved in designs: keep it)
Error = core.ConfigurationError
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
        table = json.loads(obj.Table)
    except Exception:
        table = None
    return core.check(table)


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
    for _theme, column in core.places(table):
        if column["kind"] == "model":
            column["path"] = _place(doc, column)[1]  # (renumbered, or the step's new kind)
    core.take_live(table, live(doc, table))
    return table


def need(doc):
    table = load(doc)
    if table is None:
        raise Error(
            "This design has no configurations yet: CONFIGURE > Create Configured Design makes "
            "its table."
        )
    return table


def _write(doc, table):
    text = json.dumps(table, sort_keys=True)
    obj = store(doc)
    if obj.Table != text:
        obj.Table = text


def create(doc):
    """The design becomes a configured one: a table with one configuration, active, named after
    the design. One undo step. Returns the table."""
    if is_configured(doc):
        raise Error("This design has a configuration table already.")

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

    with timeline_ops.joined(doc, "Create Configured Design"):
        table = change()
    log("configurations: %s is a configured design" % doc.Label)
    return table


def _edit(doc, title, change):
    """change(table) as one undo step; the table is written after it. Nothing changes when it
    raises."""
    table = need(doc)
    with timeline_ops.joined(doc, title):
        result = change(table)
        _write(doc, table)
    return result


def one_step(doc, title):
    """`with one_step(doc, title):` several of this module's changes as one undo step."""
    return timeline_ops.joined(doc, title)


# -- what can be configured --------------------------------------------------------------------
def exists(doc, column):
    try:
        if column["kind"] == "parameter":
            return column["name"] in parameters.own_names(doc)
        obj = doc.getObject(column["object"])
        if obj is None:
            return False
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
    if path.startswith(parameters.COIL_PATH):
        return obj, path
    # another kind of the step (step_replaced) keeps the same size under another name
    same = [
        r["path"]
        for r in parameters._object_rows(obj, parameters.expressions_of(obj))
        if r["label"] == column.get("size")
    ]
    return (obj, same[0]) if len(same) == 1 else None


def aspects(doc):
    """[{"group", "label", "aspect"}] of everything a column can be made for, in the order the
    Configure dialog lists it: user parameters, then each step (suppress it, its sizes), then
    components and bodies (shown, material, appearance)."""
    found = []
    for name in parameters.own_names(doc):
        found.append(_aspect("Parameters", name, "parameter", name=name))
    steps = timeline_ops.steps(doc)
    shown = timeline_ops.display_names(doc, [obj for obj, _body in steps])
    names = {}
    for obj, _body in steps:
        if components.is_component(obj):
            continue
        names[obj.Name] = shown.get(obj.Name) or obj.Label
        if timeline_ops.can_suppress(obj):
            found.append(
                _aspect(names[obj.Name], "%s: Suppress" % names[obj.Name], "suppress", obj)
            )
    for item in parameters.model_parameters(doc):
        owner = names.get(item["object"])
        if owner is None:
            continue
        aspect = {"object": item["object"], "path": item["path"], "size": item["label"]}
        key = parameters._constraint_key(parameters.model_key(item))
        if key is not None:
            aspect["print"] = parameters._constraint_print(doc.getObject(key[0]), key[1])
        words = item.get("parameter") or item["label"]
        label = "%s %s" % (owner, words)
        if item.get("name") and item["name"] != words:
            label = "%s (%s)" % (item["name"], label)
        found.append(
            {"group": owner, "label": label, "aspect": dict(aspect, kind="model", label=label)}
        )
    for part in components.list_components(doc):
        found.append(_aspect(part.Label, "%s: Visibility" % part.Label, "visible", part))
        if timeline_ops.can_suppress(part):
            found.append(_aspect(part.Label, "%s: Suppress" % part.Label, "suppress", part))
    for body in bodies.present_bodies(doc):
        if not bodies.has_solid(body):
            continue
        name = bodies.shown_name(body)
        for kind, word in (
            ("visible", "Visibility"),
            ("material", "Physical Material"),
            ("appearance", "Appearance"),
        ):
            found.append(_aspect(name, "%s: %s" % (name, word), kind, body))
    return found


def _aspect(group, label, kind, obj=None, **more):
    aspect = dict(more, kind=kind, label=label)
    if obj is not None:
        aspect["object"] = obj.Name
    return {"group": group, "label": label, "aspect": aspect}


def aspect_for(doc, kind, obj=None, path=None, name=None):
    """The aspect of `aspects` for a step, body, component or parameter; raises Error."""
    for entry in aspects(doc):
        aspect = entry["aspect"]
        if aspect["kind"] != kind:
            continue
        if kind == "parameter" and aspect["name"] == name:
            return aspect
        if kind != "parameter" and obj is not None and aspect["object"] == obj.Name:
            if path is None or aspect.get("path") == path:
                return aspect
    what = name or (obj.Label if obj is not None else "that")
    raise Error("%s cannot be configured this way." % what)


# -- the design's own values -------------------------------------------------------------------
def live(doc, table):
    """{column id: what the design has now}. A value the table spells another way ("1 in" for
    25.4 mm) stays as it is spelled. A column that cannot be read now is left out."""
    now = core.resolve(table, table["active"])
    along = _suppressed_along(doc)
    found = {}
    for _theme, column in core.places(table):
        try:
            value = read_live(doc, column, now.get(column["id"]), along)
        except Exception as exc:
            warn("configurations: %s could not be read: %s" % (column.get("label"), exc))
            continue
        if value is not None:
            found[column["id"]] = value
    return found


def _suppressed_along(doc):
    """Names of the steps that are off only because a step they need is (timeline_ops
    .suppress takes them along): their own cell keeps what it says."""
    found = set()
    for obj in doc.Objects:
        info = getattr(obj, timeline_ops.SUPPRESS_INFO, "")
        if info and timeline_ops.is_suppressed(obj):
            try:
                found.update(json.loads(info).get("with", []))
            except (ValueError, AttributeError):
                pass
    return found


def read_live(doc, column, kept=None, along=()):
    """What the design has for `column`; `kept`: the cell's text, given back when it is the
    same value. None: it cannot be told now (the cell stays)."""
    kind = column["kind"]
    if kind == "parameter":
        prop = parameters_core.prop_name(column["name"])
        obj = parameters.container(doc)
        return _size_text(doc, obj, prop, kept, column["name"])
    if kind == "model":
        obj, path = _place(doc, column)
        return _size_text(doc, obj, path, kept)
    obj = doc.getObject(column["object"])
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
        return material.key_of(obj) or material.default_key()
    look = appearance.get(obj)["body"]
    return look["key"] if look else ""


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
    if kind in ("parameter", "model"):
        text = str(value if value is not None else "").strip()
        if not text:
            raise Error("Type a value or a formula.")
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
        # a number without a unit gets the one it was typed in: the design's units may change
        return number_text(got.value, unit) if got.plain and _BARE.match(text) else text
    if kind in core.SWITCHES:
        return bool(value)
    if kind == "material":
        if material.entry(value) is None:
            raise Error("There is no material '%s' in the libraries." % value)
        return value
    if value and find_look(doc, value) is None:
        raise Error("There is no appearance '%s' in the libraries or this design." % value)
    return value or ""


def find_look(doc, key):
    return appearance.design_look(doc, key) or appearance.find_any(key)


def value_words(doc, column, value):
    """A cell as the table shows it."""
    kind = column["kind"]
    if kind in core.SWITCHES:
        return core.SWITCHES[kind][0 if value else 1]
    if kind == "material":
        row = material.entry(value)
        return row["label"] if row else str(value)
    if kind == "appearance":
        look = find_look(doc, value) if value else None
        return look["label"] if look else ("From its material" if not value else str(value))
    return str(value)


def column_label(doc, column):
    """A column's name now (the step or body may have been renamed since)."""
    kind = column["kind"]
    if kind in ("parameter", "model", core.THEME):
        return column.get("label", "")
    obj = doc.getObject(column["object"])
    if obj is None:
        return column.get("label", "")
    if kind == "suppress" and not components.is_component(obj):
        return "%s: Suppress" % (timeline_ops.display_names(doc, [obj]).get(obj.Name) or obj.Label)
    name = bodies.shown_name(obj) if bodies.is_body(obj) else obj.Label
    word = {
        "suppress": "Suppress",
        "visible": "Visibility",
        "material": "Physical Material",
        "appearance": "Appearance",
    }[kind]
    return "%s: %s" % (name, word)


# -- the design takes the values of a configuration --------------------------------------------
def _apply(doc, table, values):
    """The design takes `values` ({column id: value}, only what differs). Inside an undo step.
    Raises Error when a value cannot be set at all: the caller's step takes it all back."""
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
    _set_sizes(doc, by_kind.get("parameter", []) + by_kind.get("model", []))
    if on:
        timeline_ops.unsuppress(doc, on)
    wanted = {}
    for _theme, column in core.places(table):
        if column["kind"] == "suppress":
            wanted[column["object"]] = values.get(
                column["id"], core.resolve(table, table["active"]).get(column["id"])
            )
    again = [n for n, v in wanted.items() if v and not timeline_ops.is_suppressed(doc.getObject(n))]
    if again:
        timeline_ops.suppress(doc, again)
    for column, value in by_kind.get("material", []):
        try:
            material.assign(doc.getObject(column["object"]), value)
        except material.MaterialError as exc:
            raise Error(str(exc))
    for column, value in by_kind.get("appearance", []):
        _set_look(doc, doc.getObject(column["object"]), value)
    for column, value in by_kind.get("visible", []):
        set_shown(doc.getObject(column["object"]), value)


def _set_look(doc, body, key):
    old = appearance.get(body)["body"]
    if old is not None and appearance.find(old["key"]) is None:
        appearance.keep_look(doc, old)  # (a look of this design only: the other rows need it)
    look = find_look(doc, key) if key else None
    if key and look is None:
        raise Error("The appearance '%s' is not in this design any more." % key)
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
                    parameters.set_model(
                        doc, {"object": obj.Name, "path": path}, text, parameters.design_unit(doc)
                    )
            except Exception as exc:  # (a sketch that cannot take one size before another)
                reason = "%s = %s: %s" % (column.get("label", ""), text, exc)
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
    if row_id == table["active"]:
        return ""
    before = parameters.broken_problems(doc)

    def change(table):
        _switch(doc, table, row_id)

    _edit(doc, "Activate Configuration", change)
    log("configurations: %s is active" % item["name"])
    return _broken_words(doc, item["name"], before)


def _switch(doc, table, row_id):
    now = core.resolve(table, table["active"])
    then = core.resolve(table, row_id)
    SWITCHING.add(doc.Name)  # (a drawing of the old one must not take the new one's solids)
    try:
        _apply(doc, table, {k: v for k, v in then.items() if now.get(k) != v})
    finally:
        SWITCHING.discard(doc.Name)
    table["active"] = row_id


def _broken_words(doc, name, before):
    from . import instances

    # (the copies of a component that is off are empty on purpose: no step of theirs fails)
    instances.follow_suppressed(doc)
    empty = {
        step.Name
        for body in bodies.list_bodies(doc)
        if instances.emptied(body)
        for step in [body] + list(body.Group)
    }
    after = {k: v for k, v in parameters.broken_problems(doc).items() if k not in empty}
    labels = parameters._step_names(doc)
    parts = []
    for step, found in after.items():
        fresh = [why for key, why in found.items() if key not in before.get(step, {})]
        if fresh and not timeline_ops.is_suppressed(doc.getObject(step)):
            parts.append("%s: %s" % (labels.get(step) or doc.getObject(step).Label, fresh[0]))
    if not parts:
        return ""
    words = "%s has a step that fails. %s" % (name, "; ".join(parts))
    warn("configurations: %s" % words)
    return words


# -- changing the table ------------------------------------------------------------------------
def add_columns(doc, wanted):
    """Columns for `wanted` aspects (aspects / aspect_for), one undo step. Returns their ids."""
    return configure(doc, wanted, [])


def configure(doc, wanted, unwanted):
    """The Configure dialog's OK: columns for the `wanted` aspects, the columns `unwanted` (ids)
    gone, one undo step. Returns the new columns' ids."""

    def change(table):
        made = []
        for column_id in unwanted:
            core.remove_column(table, column_id)
        for aspect in wanted:
            if aspect["kind"] in ("material", "appearance"):
                body = doc.getObject(aspect["object"])
                if aspect["kind"] == "material" and not _known_material(body):
                    raise Error(
                        "%s has the material %s, which is not in Fission 180's libraries: give "
                        "it another one first." % (body.Label, bodies.material_name(body))
                    )
            made.append(core.add_column(table, aspect, read_live(doc, aspect)))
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


def _write_and_follow(doc, write):
    def change(table):
        now = core.resolve(table, table["active"])
        write(table)
        then = core.resolve(table, table["active"])
        values = {k: v for k, v in then.items() if now.get(k) != v}
        if values:
            before = parameters.broken_problems(doc)
            _apply(doc, table, values)
            broken = _broken_words(doc, core.active(table)["name"], before)
            if broken:
                raise Error(broken)

    _edit(doc, "Edit Configuration Table", change)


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
    return _edit(doc, "Add Configurations", lambda t: core.add_rows(t, count))


def copy_rows(doc, row_ids):
    return _edit(doc, "Duplicate Configuration", lambda t: core.copy_rows(t, row_ids))


def rename_row(doc, row_id, name):
    _edit(doc, "Rename Configuration", lambda t: core.rename_row(t, row_id, name))


def move_row(doc, row_id, index):
    _edit(doc, "Move Configuration", lambda t: core.move_row(t, row_id, index))


def delete_rows(doc, row_ids):
    """Deleting the active configuration makes the original one active first (Fission 180's
    choice: how Fusion does it is not confirmed)."""

    def change(table):
        first = table["rows"][0]["id"]
        if table["active"] in row_ids and first not in row_ids:
            _switch(doc, table, first)
        core.delete_rows(table, row_ids)

    _edit(doc, "Delete Configuration", change)


def remove_column(doc, column_id):
    _edit(doc, "Remove Column", lambda t: core.remove_column(t, column_id))


def move_column(doc, column_id, index):
    _edit(doc, "Move Column", lambda t: core.move_column(t, column_id, index))


# -- theme tables ------------------------------------------------------------------------------
def make_theme(doc, column_ids, name="Custom Theme"):
    return _edit(doc, "Create Theme Table", lambda t: core.make_theme(t, column_ids, name))


def move_to_theme(doc, column_id, theme_id):
    _edit(doc, "Move to Theme Table", lambda t: core.move_to_theme(t, column_id, theme_id))


def move_to_top(doc, column_id):
    _edit(doc, "Move to Top Table", lambda t: core.move_to_top(t, column_id))


def add_theme_row(doc, theme_id, source=None):
    return _edit(doc, "Add Theme", lambda t: core.add_theme_row(t, theme_id, source))


def rename_theme_row(doc, theme_id, row_id, name):
    _edit(doc, "Rename Theme", lambda t: core.rename_theme_row(t, theme_id, row_id, name))


def rename_theme(doc, theme_id, name):
    _edit(doc, "Rename Theme Table", lambda t: core.rename_theme(t, theme_id, name))


def delete_theme_row(doc, theme_id, row_id):
    _edit(doc, "Delete Theme", lambda t: core.delete_theme_row(t, theme_id, row_id))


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
            raise Error("This design has no configurations.")
        for page in self.doc.findObjects("TechDraw::DrawPage"):
            page.KeepUpdated = False  # (nobody sees its drawings: they need not be drawn)
        return self

    def __exit__(self, *exc):
        copy, self._copy = self._copy, None
        if copy is not None:
            copy.__exit__(*exc)
        return False

    def use(self, row_id):
        """The copy becomes configuration `row_id`. Returns "" or what is broken in it."""
        return activate(self.doc, row_id)

    def table(self):
        return load(self.doc)

    def parts(self, row_id):
        """[{"name", "label", "shape", "look", "material"}] of the bodies configuration
        `row_id` has: those with a solid that its table does not hide. In the design's own
        coordinates."""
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
                    "look": getattr(body, appearance.PROP, ""),
                    "material": material.key_of(body),
                }
            )
        return found


def in_a_copy(doc):
    """True for the hidden copy of a design that Variants works in."""
    return os.path.basename(doc.FileName or "").startswith(".fission180-")


def _open_copy(doc):
    """derive._Copy of a design that is open: a copy of what is in memory now, saved or not."""
    from . import derive

    class OpenCopy(derive._Copy):
        def __enter__(self):
            self.saved = tempfile.mkdtemp(prefix="fission180-configurations-")
            self.path = os.path.join(self.saved, "design.FCStd")
            try:
                doc.saveCopy(self.path)
                return super().__enter__()
            except BaseException:
                shutil.rmtree(self.saved, ignore_errors=True)
                raise

        def __exit__(self, *exc):
            try:
                return super().__exit__(*exc)
            finally:
                shutil.rmtree(self.saved, ignore_errors=True)

    return OpenCopy("")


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
    core.rename_parameter(table, old, new, parameters_core._replace)
    _write(doc, table)


def parameter_users(doc, name):
    """The configurations whose formulas name the parameter (it cannot be deleted then)."""
    table = stored(doc)
    if table is None:
        return []
    return [
        "the configuration table (%s)" % n
        for n in core.uses_parameter(table, name, parameters_core._replace)
    ]


def write_live(doc):
    """What the design has now goes into the active configuration's cells (before a save: the
    file is read by designs that insert a configuration of this one)."""
    table = load(doc)
    if table is not None:
        _write(doc, table)


def step_replaced(old, new):
    """An edit made `new` in the place of the step `old` (another kind of extrude, a fillet
    made a set...), before `old` goes and inside the edit's undo step: the columns of `old` are
    `new`'s, with every configuration's values. Never raises."""
    try:
        doc = new.Document
        table = stored(doc)
        if table is None:
            return
        mine = [c for _theme, c in core.places(table) if c.get("object") == old.Name]
        for column in mine:
            column["object"] = new.Name
        if mine:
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
