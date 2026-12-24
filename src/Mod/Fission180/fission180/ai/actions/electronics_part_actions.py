# SPDX-License-Identifier: LGPL-2.1-or-later
"""The actions of the Library editor's AI tools (catalog/electronics_tools.py: electronics_part, electronics_library_files), on the
steps the editor uses (ecad/lib_ops.py, electronics_library.py). Needs no window."""

import os

from ...ecad import lib_ops, script, script_part
from ..executor import UserError, bridge_core, json_result
from . import action
from .document_actions import _check_overwrite
from .electronics_actions import _elec, the_design

MOST = 60


def _library():
    from ... import electronics_library

    return electronics_library


def _shapes(ctx, obj, ops):
    """The files' and bodies' shapes, read before the undo step opens: {number of the operation: (shape, colours, name, where from)}."""
    out = {}
    for n, op in enumerate(ops):
        if op.get("do") != "model":
            continue
        try:
            if "file" in op:
                path = ctx.full_path(op["file"])
                out[id(op)] = _library().read_step(path) + (os.path.basename(path), "from a STEP file")
            elif "body" in op:
                found = _library().bodies_of(obj.Document)
                body = next((one for label, one in found if op["body"] in (label, one.Name)), None)
                if body is None:
                    raise UserError("Not done: ops[%d] (model): there is no body %r%s. Nothing was changed." % (n, op["body"], script.near(op["body"], [label for label, _o in found])))
                out[id(op)] = _library().shape_of_body(body) + (body.Label, "a body of this design, as it was then")
        except lib_ops.NotPossible as exc:
            raise UserError("Not done: ops[%d] (model): %s. Nothing was changed." % (n, str(exc).rstrip(".")))
    return out


@action("electronics_part")
def electronics_part(ctx, args):
    obj, electronics = the_design(ctx, args.get("design")), _elec()
    ops = args["ops"]
    shapes = _shapes(ctx, obj, ops)
    # (read before the step: what the libraries on this computer have now, as Update Design from All Libraries does it)
    loans = _mine().renewals(electronics.read(obj)) if any(op.get("do") == "update" and not op.get("parts") for op in ops) else {}

    def models(design, name, op):
        return _library().put_shape(obj, design, name, *shapes[id(op)])

    def work():
        try:
            with electronics.edit(obj, ctx.title) as design:
                done = script_part.run(design, ops, models, loans)
                _library().clear_unused(obj, design)
                return done.report()
        except script.Refused as exc:
            where = "ops[%d] (%s): " % (exc.at, ops[exc.at].get("do")) if exc.at is not None else ""
            raise UserError("Not done: %s%s. Nothing was changed." % (where, str(exc).rstrip(".")))
        except electronics.ElectronicsError as exc:
            raise UserError("Not done: %s" % exc)

    report = ctx.change(work)
    return json_result(report, "%s: its library is changed (one undo step)." % obj.Label)


@action("electronics_library_files")
def electronics_library_files(ctx, args):
    what = args["action"]
    return {"export": _export, "look": _look, "import": _import, "keep": _keep, "libraries": _libraries}[what](ctx, args)


def _mine():
    from ... import electronics_my_library

    return electronics_my_library


def _keep(ctx, args):
    """Copy to My Library: parts of the design."""
    obj = the_design(ctx, args.get("design"))
    if not args.get("names"):
        raise UserError("Say in names which parts of the design go into My Library.")
    facts = {key: args[key] for key in ("license", "source", "category", "supplier", "number") if args.get(key)}
    try:
        entries, notes = _mine().keep(obj, args["names"], bool(args.get("replace")), **facts)
    except ValueError as exc:
        raise UserError("Not done: %s" % exc)
    return json_result({"parts": [one.name for one in entries], "notes": notes}, "In My Library: every design can place them now. This design was not changed.")


def _libraries(ctx, args):
    """Which libraries on this computer are searched; one is added, taken off the list, or switched."""
    mine = _mine()
    try:
        if args.get("path"):
            path = os.path.abspath(ctx.full_path(args["path"]))
            place = next((one for one in mine.places() if str(one.path) == path), None)
            if args.get("forget"):
                mine.drop_place(place.key if place is not None else path)
            elif place is None:
                place = mine.add_place(path)
            if place is not None and "on" in args and not args.get("forget"):
                mine.switch(place.key, bool(args["on"]))
        mine.refresh()
    except ValueError as exc:
        raise UserError("Not done: %s" % exc)
    rows = [{"library": one.title, "path": str(one.path), "searched": one.on, "parts": len(one.rows), "read_only": not one.own, "problems": one.problems[:5]} for one in mine.places()]
    return json_result([{k: v for k, v in row.items() if v not in ("", [], None)} for row in rows], "electronics_library search finds their parts; a part that is placed is copied into the design.")


def _opened(ctx, args):
    path = ctx.full_path(args["path"])
    try:
        library, notes = _library().open_files(path)
    except lib_ops.NotPossible as exc:
        raise UserError("Not done: %s" % exc)
    return path, library, notes


def _look(ctx, args):
    path, library, notes = _opened(ctx, args)
    license_, source = lib_ops.said_origin(library)
    out = {
        "symbols": [one.name for one in library.symbols[:MOST]], "footprints": [one.name for one in library.footprints[:MOST]],
        "of": {"symbols": len(library.symbols), "footprints": len(library.footprints)}, "license": license_, "source": source, "notes": notes,
    }
    said = "" if license_ else "; it does not say its license: ask the person, never guess"
    if not license_ and lib_ops.stated(library):
        out["licenses"] = lib_ops.stated(library)
        said = "; its things state different licenses and keep them%s" % (
            ": ask the person about the ones that state none" if "" in out["licenses"] else "")
    return json_result({k: v for k, v in out.items() if v}, "%s was only looked at%s." % (os.path.basename(path), said))


def _import(ctx, args):
    mine = args.get("into") == "my_library"  # (needs no electronics design)
    obj, electronics = None if mine else the_design(ctx, args.get("design")), _elec()
    path, library, notes = _opened(ctx, args)
    ids = None
    if args.get("names"):
        many, ids = list(library.symbols) + list(library.footprints), set()
        for name in args["names"]:
            found = {one.id for one in many if name in (one.name, one.id)}
            if not found:
                raise UserError("Not done: %s has no %r%s." % (os.path.basename(path), name, script.near(name, [one.name for one in many])))
            ids |= found
    if mine:
        facts = {key: args[key] for key in ("license", "source", "category", "supplier", "number") if args.get(key)}
        try:
            entries, more = _mine().add_library(library, os.path.splitext(os.path.basename(path))[0], ids, bool(args.get("replace")), **facts)
        except ValueError as exc:
            raise UserError("Not done: %s" % exc)
        out = {"parts": [one.name for one in entries][:MOST], "of": len(entries), "notes": (notes + more)[:40]}
        return json_result({k: v for k, v in out.items() if v}, "Taken into My Library: every design can place them.")
    notes = notes + _library().read_chosen(library, ids)

    def work():
        try:
            with electronics.edit(obj, ctx.title, ["library"]) as design:
                return lib_ops.take_in(design, library, ids, args.get("license", ""), args.get("source", ""), bool(args.get("replace")))
        except (lib_ops.NotPossible, electronics.ElectronicsError) as exc:
            raise UserError("Not done: %s" % exc)

    did = ctx.change(work)
    names = [one.name for one in did.added if type(one).__name__ == "Part"]
    out = {"parts": names[:MOST], "of": len(names), "notes": (notes + did.notes)[:40]}
    return json_result({k: v for k, v in out.items() if v}, "Taken into the library of %s." % obj.Label)


def _export(ctx, args):
    obj = the_design(ctx, args.get("design"))
    design = _elec().read(obj)
    names = args.get("names") or [one.name for one in design.library.parts if lib_ops.is_own(design, one)]
    if not names:
        raise UserError("The design has no parts of its own yet: say in names which ones of Fission 180's.")
    folder, title = ctx.full_path(args["path"]), args.get("name") or obj.Label
    if os.path.exists(folder) and not os.path.isdir(folder):
        raise UserError("%s is a file, not a folder." % folder)
    from ...ecad.kicad import project

    nickname = project.safe_name(title)
    _check_overwrite(ctx, [os.path.join(folder, nickname + end) for end in (".kicad_sym", ".pretty", ".3dshapes")])
    try:
        files, notes = _library().export(obj, names, folder, nickname)
    except lib_ops.NotPossible as exc:
        raise UserError("Not done: %s" % exc)
    except OSError as exc:
        raise UserError("The files could not be written into %s: %s" % (folder, exc))
    return bridge_core.result("%d files are in %s:\n%s%s" % (
        len(files), folder, "\n".join(os.path.relpath(one, folder) for one in files[:MOST]), "\n" + "\n".join(notes) if notes else ""))
