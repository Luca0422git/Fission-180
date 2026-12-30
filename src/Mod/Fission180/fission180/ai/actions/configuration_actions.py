# SPDX-License-Identifier: LGPL-2.1-or-later
"""The actions of the CONFIGURE panel for an AI (gap G-66; the catalogue is
fission180/ai/catalog/configuration_tools.py), with the same code as the Configuration Table
(fission180/configurations.py)."""

import contextlib
import os

from ..executor import UserError, _broken, bridge_core, json_result
from . import action


def _modules():
    from ... import configurations, configurations_core

    return configurations, configurations_core


def _row(doc, name):
    conf, core = _modules()
    try:
        return core.row_named(conf.need(doc), name)["id"]
    except core.ConfigurationError as exc:
        raise UserError(str(exc))


def _columns(doc, table):
    """[{"id", "kind", "name"}] of the aspects, as an AI names them."""
    conf, core = _modules()
    kinds = {
        "model": "size",
        "visible": "visibility",
        "sheet_rule": "sheet_metal_rule",
        "joint_value": "joint_position",
    }
    return [
        {
            "id": column["id"],
            "kind": (
                column["name"]
                if column["kind"] == "property"
                else kinds.get(column["kind"], column["kind"])
            ),
            "name": conf.column_label(doc, column),
            **({"target": column["object"]} if column.get("object") else {}),
        }
        for _theme, column in core.places(table)
    ]


def _column(doc, table, text):
    found = _columns(doc, table)
    for test in (
        lambda c: c["id"] == text,
        lambda c: c["name"] == text,
        lambda c: c["name"].lower() == text.lower(),
        lambda c: c["name"].startswith("%s (" % text),  # ("d1" of "d1 (Extrude 1 Distance)")
        lambda c: c["name"].startswith("%s: " % text),  # ("Hole 1" of "Hole 1: Suppress")
        lambda c: c.get("target") == text,
        # ("Code 1 width", or "width" alone, of "d1 (Code 1 width)")
        lambda c: c["name"].lower().endswith(("(%s)" % text.lower(), " %s)" % text.lower())),
    ):
        hits = [c for c in found if test(c)]
        if len(hits) == 1:
            return hits[0]["id"]
    raise UserError(
        "The table has no column %r. It has: %s."
        % (text, ", ".join("%s (%s)" % (c["id"], c["name"]) for c in found) or "none yet")
    )


def _value(doc, column, value):
    """A value as a cell takes it: a plain number is millimetres or degrees, whatever the
    design's units (as in every AI tool); a material or a look by its name."""
    from ... import appearance, material, parameters

    kind = column["kind"]
    if kind in ("suppress", "visible"):
        if not isinstance(value, bool):
            raise UserError("%s takes true or false, not %r." % (column.get("label"), value))
        return value
    if kind == "insert":
        for row_id, name in conf_rows(doc, column):
            if str(value).lower() == name.lower():
                return row_id
        raise UserError(
            "%s has no configuration %r (it has: %s)."
            % (column.get("label"), value, ", ".join(n for _i, n in conf_rows(doc, column)))
        )
    if kind in ("property", "sheet_rule", "plastic_rule", "hole_size", "thread_size", "text"):
        return str(value or "")
    if kind == "joint_limit" and value is None:
        return ""
    if kind == "material":
        for row in material.available():
            if str(value).lower() in (row["key"].lower(), row["label"].lower()):
                return row["key"]
        raise UserError("There is no material %r (physical_material lists them)." % value)
    if kind == "appearance":
        looks = [look for look, _users in appearance.looks_in_design(doc)]
        for look in looks + appearance.my_looks() + appearance.library():
            if str(value).lower() in (look["key"].lower(), look["label"].lower()):
                return look["key"]
        if value in ("", None):
            return ""
        raise UserError("There is no appearance %r (appearance lists them)." % value)
    if isinstance(value, bool):
        raise UserError("%s takes a size, not %r." % (column.get("label"), value))
    if isinstance(value, (int, float)):
        from ... import configurations_more as more

        if kind in more.SIZES:
            size = more.KINDS[kind].measure(column)
        elif kind == "parameter":
            size = parameters.kinds(doc).get(column["name"])
        else:
            size = parameters.kind_of_path(*_place(doc, column))
        return "%r%s" % (value, {"length": " mm", "angle": " deg"}.get(size, ""))
    return str(value)


def conf_rows(doc, column):
    conf, _core = _modules()
    return conf.inserted_rows(doc.getObject(column["object"]))


def _place(doc, column):
    conf, _core = _modules()
    return conf._place(doc, column)


def _values(doc, values):
    conf, core = _modules()
    table = conf.need(doc)
    found = {}
    for name, value in (values or {}).items():
        column_id = _column(doc, table, name)
        found[column_id] = _value(doc, core.place_of(table, column_id)[1], value)
    return found


def _described(doc):
    conf, core = _modules()
    from ... import design_insert

    table = conf.load(doc)
    data = {"configured": table is not None}
    if table is not None:
        columns = _columns(doc, table)
        data["columns"] = columns
        if conf.behind_words(table):
            data["note"] = conf.behind_words(table) + " (action activate)"
        data["configurations"] = []
        for item in table["rows"]:
            values = core.resolve(table, item["id"])
            data["configurations"].append(
                {
                    "name": item["name"],
                    "active": item["id"] == table["active"],
                    "values": {
                        shown["name"]: (
                            conf.value_words(doc, column, values[column["id"]])
                            if column["kind"] == "insert"
                            else values[column["id"]]
                        )
                        for shown, (_theme, column) in zip(columns, core.places(table))
                    },
                }
            )
        along, titles = conf.off_along(doc, table), {c["id"]: c["name"] for c in columns}
        for told, item in zip(data["configurations"], table["rows"]):
            if item["id"] in along:  # (its value says false, and it is off all the same)
                told["off_with"] = {titles[c]: by for c, by in along[item["id"]].items()}
        if table["themes"]:
            data["theme_tables"] = [_theme_described(doc, table, t, columns) for t in table["themes"]]
    shown = [
        {"component": c.Name, "name": c.Label, "configuration": design_insert.configuration_of(c)[1]}
        for c in design_insert.linked_components(doc)
        if design_insert.configuration_of(c) is not None
    ]
    if shown:
        data["inserted"] = shown
    return data


def _theme_described(doc, table, holder, columns):
    conf, core = _modules()
    head = core.theme_column(table, holder["id"])["id"]
    names = {c["id"]: c["name"] for c in columns}
    return {
        "id": holder["id"],
        "name": holder["name"],
        "columns": [c["id"] for c in holder["columns"]],
        "themes": [
            {
                "name": item["name"],
                "values": {
                    names[c["id"]]: (
                        conf.value_words(doc, c, item["cells"][c["id"]])
                        if c["kind"] == "insert"
                        else item["cells"][c["id"]]
                    )
                    for c in holder["columns"]
                },
                "used_by": [r["name"] for r in table["rows"] if r["cells"].get(head) == item["id"]],
            }
            for item in holder["rows"]
        ],
    }


@action("list_configurations")
def list_configurations(ctx, args):
    return json_result(_described(ctx.need_doc()))


def _aspect(ctx, doc, wanted):
    conf, _core = _modules()
    from ... import bodies, components, parameters

    kind, target = wanted["kind"], wanted.get("target")
    if kind in ("part_number", "description"):
        return conf.aspect_for(doc, "property", name=kind)
    if kind == "plastic_rule" and target is None:
        return conf.aspect_for(doc, "plastic_rule")
    if kind == "parameter":
        if target in {r["name"] for r in parameters.user_rows(doc)}:
            return conf.aspect_for(doc, "parameter", name=target)
        # (a value of a Code step, a size of any step: a parameter to whoever made it)
        rows = parameters.model_parameters(doc)
        called = [r for r in rows if target in (r["label"], r.get("name"))]
        if len(called) != 1:
            raise UserError(
                "There is no user parameter %r%s. Kind size takes a step's size: target the step, "
                "size its label (list_parameters)." % (
                    target, ", and %d steps have a size of that name" % len(called) if called else "")
            )
        return conf.aspect_for(doc, "model", doc.getObject(called[0]["object"]), called[0]["path"])
    obj = ctx.resolve(target, "step, body or component")
    if kind in ("joint_limit", "joint_position"):
        own = {"joint_position": "joint_value"}.get(kind, kind)
        rows = [e["aspect"] for e in conf.aspects(doc) if e["aspect"]["kind"] == own]
        rows = [a for a in rows if a["object"] == obj.Name]
        hits = [a for a in rows if a["path"] == wanted["size"]]
        if not hits:
            raise UserError(
                "%s has no %r (it has: %s)."
                % (obj.Label, wanted["size"], ", ".join(a["path"] for a in rows) or "none")
            )
        return hits[0]
    if kind == "text":
        from ... import text

        texts = [obj] if text.is_text(obj) else text.texts_of(obj)
        if len(texts) != 1:
            raise UserError(
                "%s has %d texts: name the text itself (%s)."
                % (obj.Label, len(texts), ", ".join(t.Name for t in texts) or "none")
            )
        obj = texts[0]
    if kind == "size":
        rows = [r for r in parameters.model_parameters(doc) if r["object"] == obj.Name]
        label = wanted["size"].lower()
        hits = [r for r in rows if label in (r["label"].lower(), str(r.get("name", "")).lower())]
        if len(hits) != 1:
            raise UserError(
                "%s has no size %r (it has: %s)."
                % (obj.Label, wanted["size"], ", ".join(r["label"] for r in rows) or "none")
            )
        return conf.aspect_for(doc, "model", obj, hits[0]["path"])
    if kind in ("material", "appearance") or (
        kind == "visibility" and not components.is_component(obj)
    ):
        obj = bodies.body_of(obj) or obj
    if kind == "sheet_metal_rule":
        obj = bodies.body_of(obj) or obj
    own = {"visibility": "visible", "sheet_metal_rule": "sheet_rule"}
    return conf.aspect_for(doc, own.get(kind, kind), obj)


def _add_columns(ctx, doc, columns):
    conf, _core = _modules()
    made = conf.add_columns(doc, [_aspect(ctx, doc, c) for c in columns])
    names = {c["id"]: c["name"] for c in _described(doc)["columns"]}
    return "Added the columns %s." % ", ".join("%r" % names.get(i, i) for i in made)


@action("edit_configurations")
def edit_configurations(ctx, args):
    conf, core = _modules()
    from ... import design_insert, timeline_ops

    doc = ctx.need_doc()
    what = args["action"]
    before = _broken(doc)
    row_id = None
    if "configuration" in args and what != "switch":
        row_id = _row(doc, args["configuration"])
    text = "Done."
    try:
        # (one undo step for those that do several things; the others are one already, and an
        # inserted part's design must be read before the step opens: design_insert.made_ready)
        several = what in ("create", "add", "duplicate")
        whole = conf.one_step(doc, ctx.title) if several else contextlib.nullcontext()
        with timeline_ops.undo_title(ctx.title), whole:
            if what == "create":
                conf.create(doc)
                if args.get("name"):
                    conf.rename_row(doc, conf.load(doc)["rows"][0]["id"], args["name"])
                text = "The design is a configured one; its configuration is %r." % (
                    conf.load(doc)["rows"][0]["name"]
                )
                if args.get("columns"):
                    text += " " + _add_columns(ctx, doc, args["columns"])
            elif what == "add_columns":
                text = _add_columns(ctx, doc, args["columns"])
            elif what == "remove_column":
                conf.remove_column(doc, _column(doc, conf.need(doc), args["column"]))
            elif what == "move_column":
                conf.move_column(doc, _column(doc, conf.need(doc), args["column"]), args["position"] - 1)
            elif what in ("add", "duplicate"):
                conf.need(doc)
                values = _values(doc, args.get("values"))
                (row_id,) = (
                    conf.add_rows(doc) if what == "add" else conf.copy_rows(doc, [row_id])
                )
                if args.get("name"):
                    conf.rename_row(doc, row_id, args["name"])
                if values:
                    conf.set_values(doc, row_id, values)
                text = "Added the configuration %r." % core.row(conf.load(doc), row_id)["name"]
            elif what == "set":
                conf.set_values(doc, row_id, _values(doc, args["values"]))
            elif what == "activate":
                broken = conf.activate(doc, row_id)
                text = "%s is the active configuration." % args["configuration"]
                if broken:
                    text += " But %s" % broken
            elif what == "rename":
                conf.rename_row(doc, row_id, args["name"])
            elif what == "move":
                conf.move_row(doc, row_id, args["position"])
            elif what == "delete":
                conf.delete_rows(doc, [row_id])
            elif what == "switch":
                comp = ctx.resolve(args["component"], "component")
                if design_insert.configuration_of(comp) is None:
                    raise UserError("%s shows no configuration of another design." % comp.Label)
                other = design_insert.whole_source(design_insert.source_path(comp))
                design_insert.switch_configuration(comp, _row(other, args["configuration"]))
                text = "%s shows %s." % (comp.Name, args["configuration"])
    except core.ConfigurationError as exc:
        raise UserError(str(exc))
    except ValueError as exc:
        raise UserError(str(exc))
    ctx.host.after_change(doc)
    return ctx.done(text, doc, before)


def _named(items, text, what, where):
    """The one of `items` ({"id", "name"}) called `text`."""
    for test in (
        lambda i: i["name"] == text,
        lambda i: i["name"].lower() == str(text).lower(),
        lambda i: i["id"] == text,
    ):
        hits = [i for i in items if test(i)]
        if len(hits) == 1:
            return hits[0]
    raise UserError(
        "%s has no %s %r. It has: %s."
        % (where, what, text, ", ".join(repr(i["name"]) for i in items) or "none yet")
    )


@action("edit_theme_tables")
def edit_theme_tables(ctx, args):
    conf, core = _modules()
    from ... import timeline_ops

    doc = ctx.need_doc()
    what = args["action"]
    before = _broken(doc)
    text = "Done."
    try:
        table = conf.need(doc)
        holder = item = None
        if "theme_table" in args and what != "make":
            holder = _named(table["themes"], args["theme_table"], "theme table", "The table")
        if "theme" in args and holder is not None:
            item = _named(holder["rows"], args["theme"], "theme", holder["name"])
        values = _values(doc, args["values"]) if args.get("values") else {}
        for column_id in values:
            if holder is not None and core.place_of(table, column_id)[0] is not holder:
                label = conf.column_label(doc, core.place_of(table, column_id)[1])
                raise UserError("%s is not in the theme table %s." % (label, holder["name"]))
        # (add_theme does several things; for the others see edit_configurations)
        whole = conf.one_step(doc, ctx.title) if what == "add_theme" else contextlib.nullcontext()
        with timeline_ops.undo_title(ctx.title), whole:
            if what == "make":
                columns = [_column(doc, table, c) for c in args["columns"]]
                made = conf.make_theme(doc, columns, args.get("name") or "Custom Theme")
                text = "The theme table %r is made." % core.theme(conf.load(doc), made)["name"]
            elif what == "move_in":
                conf.move_to_theme(doc, _column(doc, table, args["column"]), holder["id"])
            elif what == "move_out":
                conf.move_to_top(doc, _column(doc, table, args["column"]))
            elif what == "rename":
                conf.rename_theme(doc, holder["id"], args["name"])
            elif what == "remove":
                conf.remove_column(doc, core.theme_column(table, holder["id"])["id"])
            elif what == "add_theme":
                like = None
                if args.get("like"):
                    like = _named(holder["rows"], args["like"], "theme", holder["name"])["id"]
                made = conf.add_theme_row(doc, holder["id"], like)
                if args.get("name"):
                    conf.rename_theme_row(doc, holder["id"], made, args["name"])
                if values:
                    conf.set_cells(doc, [(made, c, v) for c, v in values.items()])
                rows = core.theme(conf.load(doc), holder["id"])["rows"]
                text = "Added the theme %r." % next(r["name"] for r in rows if r["id"] == made)
            elif what == "set_theme":
                conf.set_cells(doc, [(item["id"], c, v) for c, v in values.items()])
            elif what == "rename_theme":
                conf.rename_theme_row(doc, holder["id"], item["id"], args["name"])
            elif what == "delete_theme":
                conf.delete_theme_row(doc, holder["id"], item["id"])
            elif what == "use":
                row_id = _row(doc, args["configuration"])
                conf.set_cell(doc, row_id, core.theme_column(table, holder["id"])["id"], item["id"])
    except ValueError as exc:  # (core.ConfigurationError is one)
        raise UserError(str(exc))
    ctx.host.after_change(doc)
    return ctx.done(text, doc, before)


@action("export_configurations")
def export_configurations(ctx, args):
    conf, core = _modules()
    from ... import configurations_export as ce
    from .document_actions import _check_overwrite

    doc = ctx.need_doc()
    try:
        table = conf.need(doc)
        rows = [_row(doc, name) for name in args.get("configurations") or core.names(table)]
        folder = ctx.full_path(args["folder"])
        fmt = args.get("format", "STEP")
        old = ce.replaced(doc, rows, folder, fmt)
        if old:
            _check_overwrite(ctx, old)
        done = ce.export_configurations(doc, rows, folder, fmt)
    except core.ConfigurationError as exc:
        raise UserError(str(exc))
    return json_result(
        {
            "files": [{"file": p, "bytes": os.path.getsize(p)} for p in done["files"]],
            "not_done": [{"configuration": n, "reason": why} for n, why in done["failed"]],
            **({"not_watertight": [{"configuration": n, "body": b, "where": w} for n, b, w in done["gaps"]]} if done["gaps"] else {}),
        }
    )


@action("export_configuration_table")
def export_configuration_table(ctx, args):
    from ... import configurations_sheet as cs
    from .document_actions import _check_overwrite

    doc = ctx.need_doc()
    path = ctx.full_path(args["path"])
    if not path.lower().endswith((".xlsx", ".csv")):
        raise UserError("The path must end in .xlsx or .csv.")
    _check_overwrite(ctx, path)
    try:
        done = cs.export_table(doc, path)
    except ValueError as exc:
        raise UserError(str(exc))
    done["bytes"] = os.path.getsize(path)
    return json_result(done)


def _planned(made, delete_missing):
    """What reading a sheet does, as an AI reads it."""
    from ... import configurations_sheet as cs

    data = {
        "summary": cs.words(made, delete_missing),
        "changes": [{k: c[k] for k in ("configuration", "column", "old", "new")} for c in made.changes],
        "new": [{"configuration": n["name"], "values": n["words"]} for n in made.new],
        "renamed": [{"old": r["old"], "new": r["new"]} for r in made.renamed],
        "not_in_the_file": [m["name"] for m in made.missing],
        "not_read": made.unread,
    }
    return {k: v for k, v in data.items() if v}


@action("import_configuration_table")
def import_configuration_table(ctx, args):
    from ... import configurations_sheet as cs, timeline_ops

    doc = ctx.need_doc()
    delete = bool(args.get("delete_missing"))
    before = _broken(doc)
    try:
        made = cs.plan(doc, cs.read_file(ctx.full_path(args["path"])))
        told = _planned(made, delete)
        if args.get("preview"):
            return json_result(dict(told, done=False))
        if made.anything(delete):
            with timeline_ops.undo_title(ctx.title):
                cs.apply(doc, made, delete)
    except ValueError as exc:
        raise UserError(str(exc))
    ctx.host.after_change(doc)
    return ctx.done(bridge_core.compact_json(told) + "\n", doc, before)


def _series(doc, wanted):
    """[(column, values)] and the notes for the argument `series` of add_configuration_series."""
    from ... import configurations_series as cs

    conf, core = _modules()
    table = conf.need(doc)
    by_id = {c.id: c for c in cs.fields(doc, table)}
    found, notes = [], []
    for item in wanted:
        column = by_id[_column(doc, table, item["column"])]
        if "values" in item:
            texts = [_value(doc, column.column, value) for value in item["values"]]
            if not column.size and not column.is_text and column.kind != "property":
                checked = [conf.checked_value(doc, column.column, text) for text in texts]
                found.append((column, list(dict.fromkeys(checked))))
            else:
                found.append((column, cs.listed(column, texts)))
            continue
        if not column.size:
            raise UserError("%s is no size: give its values." % column.label)
        ends = [_value(doc, column.column, item[key]) for key in ("from", "to", "step")]
        values, note = cs.ranged(column, *ends)
        found.append((column, values))
        notes.append(note)
    return found, notes


@action("add_configuration_series")
def add_configuration_series(ctx, args):
    from ... import configurations_series as cs, timeline_ops

    doc = ctx.need_doc()
    before = _broken(doc)
    try:
        found, notes = _series(doc, args["series"])
        made = cs.plan(doc, found, args.get("name", ""), notes)
        told = {
            "summary": made.words(),
            "new": [
                {"configuration": r["name"], "values": dict(zip([c.label for c in made.columns], r["words"]))}
                for r in made.rows
            ],
        }
        if args.get("preview") or not made.rows:
            return json_result(dict(told, done=False))
        with timeline_ops.undo_title(ctx.title):
            names = cs.make(doc, made)
    except ValueError as exc:
        raise UserError(str(exc))
    ctx.host.after_change(doc)
    return ctx.done("%s They are: %s." % (made.words(), ", ".join(names)), doc, before)


@action("check_configurations")
def check_configurations(ctx, args):
    import time

    from ... import configurations_rows as cr
    from .. import progress

    doc = ctx.need_doc()
    wanted = args.get("configurations")
    rows = [_row(doc, name) for name in wanted] if wanted else None
    try:
        one = cr.Check(doc, rows)
    except ValueError as exc:
        raise UserError(str(exc))
    try:
        while one.poll():
            progress.step("building each configuration", len(one.results), len(one.rows))
            time.sleep(0.02)  # on purpose: the pace of looking whether the other program is done
    finally:
        one.stop()  # (stopped by the person: nothing is left running)
    if one.error:
        raise UserError(one.words())
    found = []
    for row_id in one.rows:
        got = one.results[row_id]
        item = {"configuration": one.names[row_id], "can_be_built": got["ok"]}
        if got["ok"]:
            item.update(
                volume_mm3=round(got["volume"], 4),
                mass_g=None if got["mass"] is None else round(got["mass"] * 1000, 4),
                size_mm=[round(v, 4) for v in got["size"]],
                bodies=got["bodies"],
            )
        else:
            item["why"] = got["why"]
        found.append(item)
    return json_result({"summary": one.words(), "configurations": found})


@action("repair_configuration_table")
def repair_configuration_table(ctx, args):
    from ... import configurations_repair as repair, timeline_ops

    doc = ctx.need_doc()
    before = _broken(doc)
    try:
        found = repair.look(doc)
        if found is not None and not found.newer and args.get("preview"):
            return json_result({"done": False, "kept": found.kept, "lost": found.lost})
        with timeline_ops.undo_title(ctx.title):
            found = repair.repair(doc)
    except ValueError as exc:
        raise UserError(str(exc))
    ctx.host.after_change(doc)
    told = bridge_core.compact_json({"kept": found.kept, "lost": found.lost})
    return ctx.done("The table is repaired. " + told + "\n", doc, before)
