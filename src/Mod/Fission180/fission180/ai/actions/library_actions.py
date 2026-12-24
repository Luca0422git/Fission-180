# SPDX-License-Identifier: LGPL-2.1-or-later
"""The action of the AI tool `my_library` (fission180/ai/catalog/library_tools.py), on the steps the window My Library uses
(fission180/my_library.py). Needs no window."""

import os

from ..executor import UserError, bridge_core, json_result
from . import action

MOST = 40
SAID = ("supplier", "number", "link", "license", "source")


@action("my_library")
def my_library(ctx, args):
    from ...my_library_core import LibraryError

    try:
        return {"search": _search, "insert": _insert, "add": _add, "edit": _edit}[args["action"]](ctx, args)
    except LibraryError as exc:
        raise UserError("Not done: %s" % exc)


def _look():
    """Every provider as its files are now."""
    from ... import my_library_core as core

    for provider in core.providers():
        look = getattr(provider, "refresh", None)
        if look is not None:
            look()
    return core


def _row(entry):
    row = {"key": entry.key, "name": entry.name, "category": entry.category, "kind": entry.kind}
    row.update({name: getattr(entry, name) for name in SAID if getattr(entry, name)})
    if entry.origin == "fission":
        row.pop("source", None)
    if entry.kind != "mechanical":
        row["insert_with"] = "electronics_schematic"
    elif entry.origin == "fission":
        row["insert_with"] = "insert_hardware"
    if entry.note:
        row["note"] = entry.note
    return row


def _search(ctx, args):
    core = _look()
    found = core.search(args.get("search", ""), args.get("category", ""), None, MOST + 1)
    out = {"parts": [_row(e) for e in found[:MOST]]}
    if len(found) > MOST:
        out["more"] = "only the first %d: search with more words" % MOST
    mine = sum(e.origin == core.MINE for e in found[:MOST])
    return json_result(out, "%d found, %d of them the person's own." % (len(out["parts"]), mine))


def _the_part(core, wanted):
    """The entry of a key, a name or a part number: exactly one."""
    from ...ecad import script

    found = [e for e in core.search("", "", "mechanical", 5000) if e.origin != "fission"]
    found += [e for e in core.search(wanted, "", "electronic", 200) if e.origin != "fission"]
    for same in (
        lambda e: e.key == wanted,
        lambda e: e.name.lower() == wanted.lower(),
        lambda e: e.number and e.number.lower() == wanted.lower(),
    ):
        fits = [e for e in found if same(e)]
        if len(fits) == 1:
            return fits[0]
        if fits:
            raise UserError("Not done: %d parts are called %r: give the key, one of %s." % (len(fits), wanted, ", ".join(e.key for e in fits[:6])))
    raise UserError("Not done: My Library has no %r%s. my_library (search) lists what it has." % (wanted, script.near(wanted, [e.name for e in found])))


def _insert(ctx, args):
    import FreeCAD as App

    from ... import components, my_library as library

    core = _look()
    entry = _the_part(core, args["part"])
    if entry.kind != "mechanical":
        raise UserError("Not done: %s is an electronic part: it goes on a schematic (electronics_schematic, place)." % entry.name)
    if entry.note:
        raise UserError("Not done: %s: %s" % (entry.name, entry.note))
    doc = ctx.need_doc(create=True)

    def work():
        body = ctx.host.find_body(doc)
        parent = components.container_of(body) if body is not None else None
        comp = library.bring(entry, doc, parent)
        if args.get("at"):
            comp.Placement = App.Placement(App.Vector(*args["at"]), comp.Placement.Rotation)
        return comp

    comp = ctx.change(work)
    if ctx.host.gui:
        from ... import my_library_ui

        my_library_ui._show_looks(comp)
    box = comp_box(comp)
    return bridge_core.result("Inserted %s from My Library as component %r (id %r)%s." % (entry.name, comp.Label, comp.Name, box))


def comp_box(comp):
    from ... import bodies, components

    boxes = [bodies.global_shape(b).BoundBox for b in components.present_bodies_in(comp.Document, comp, recursive=True) if bodies.has_solid(b)]
    if not boxes:
        return ""
    whole = boxes[0]
    for one in boxes[1:]:
        whole.add(one)
    numbers = (whole.XMin, whole.YMin, whole.ZMin, whole.XMax, whole.YMax, whole.ZMax)
    return ", in the design from [%s] to [%s]" % tuple(", ".join("%g" % (round(v, 3) + 0.0) for v in part) for part in (numbers[:3], numbers[3:]))


def _edit(ctx, args):
    """Another name, category or facts, as the window's Edit does it."""
    from ... import my_library as library

    entry = _the_part(_look(), args["part"])
    facts = {name: args[name] for name in ("supplier", "number", "link", "license", "words") if name in args}
    now = library.change(entry, args.get("name"), args.get("category"), **facts)
    library.changed()
    return json_result(_row(now), "%s in My Library is changed (key %s). The designs that use it stay as they are." % (now.name, now.key))


def _add(ctx, args):
    from ... import my_library as library

    facts = {name: args[name] for name in ("supplier", "number", "link", "license", "words") if args.get(name)}
    name, category = args.get("name"), args.get("category") or "Other"
    if args.get("path"):
        path = ctx.full_path(args["path"])
        if not os.path.isfile(path):
            raise UserError("There is no file %s." % path)
        if not library.PROVIDER.can_take(path):
            raise UserError("Not done: My Library takes STEP, IGES and FCStd files here.")
        add = library.add_design if path.lower().endswith(".fcstd") else library.add_step
        entry, notes = add(path, name, category, **facts)
    else:
        entry, notes = library.add_component(_component(ctx, args["component"]), name, category, **facts)
    text = "%s is in My Library (key %s). The design is not changed." % (entry.name, entry.key)
    return json_result(_row(entry), " ".join([text] + notes))


def _component(ctx, ident):
    from ... import components

    doc = ctx.need_doc()
    for comp in components.list_components(doc):
        if ident in (comp.Name, comp.Label):
            return comp
    return ctx.body_of(ident)
