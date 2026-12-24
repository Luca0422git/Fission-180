# SPDX-License-Identifier: LGPL-2.1-or-later
"""The action of the AI tool `import_partdown` (fission180/ai/catalog/partdown_tools.py): the same reading and building
as in the window (fission180/partdown/intake.py), in one undo step; `update`: a changed text into the design that was
imported before."""


import FreeCAD as App

from ... import warn
from ...partdown import files, intake, telling
from .. import bridge_core, executor, progress
from ..executor import UserError, json_result
from . import action
from .document_actions import mark_modified

KEPT = 3  # sets of files kept for a next call
SHOWN = 40  # findings an answer lists
_batches = {}  # {id: files.Portions}, the oldest first
_count = {"made": 0}


def _keep(portions, ident=None):
    """The id under which a next call finds these files."""
    if ident is None:
        _count["made"] += 1
        ident = "b%d" % _count["made"]
    _batches.pop(ident, None)
    _batches[ident] = portions
    while len(_batches) > KEPT:
        _batches.pop(next(iter(_batches)))
    return ident


def _portions(args):
    ident = args.get("batch")
    if ident is not None and ident not in _batches:
        raise UserError("There are no files under the batch %r any more: send all of them again." % ident)
    portions = _batches[ident] if ident is not None else files.Portions()
    if "files" in args:
        portions.add(args["files"])
    return portions


def _taken(portions):
    rows = ["%s (%d lines)" % (name, text.count("\n") + 1) for name, text in sorted(portions.texts.items())]
    return "%s: %s" % (telling.counted(len(rows), "file"), ", ".join(rows))


def _rows(findings):
    out = []
    for one in findings[:SHOWN]:
        row = {"file": one["file"], "line": one["line"], "text": one["text"], "why": one["reason"]}
        out.append({k: v for k, v in row.items() if v})
    if len(findings) > SHOWN:
        out.append("... and %d more" % (len(findings) - SHOWN))
    return out


def _found(result):
    """What the plan says before anything is built."""
    out = {"cannot_be_converted": _rows(telling.cannot(result["findings"]))}
    notes = _rows(telling.notes(result["findings"]))
    if notes:
        out["notes"] = notes
    return out


def _plan_only(result, ident):
    out = {
        "design": telling.facts(result),
        "parts": [p["title"] for p in result["parts"] if p["role"] != "tool"],
        "parameters": [one["id"] for p in result["parts"] for one in p["params"] if not one["let"]],
    }
    out.update(_found(result))
    text = "Nothing was built. %s." % telling.sentence(result)
    if ident:
        text += " import_partdown with batch %r and no files builds it." % ident
    return json_result(out, text)


@action("import_partdown")
def import_partdown(ctx, args):
    ident = None
    try:
        if "path" in args:
            source = ctx.full_path(args["path"])
        else:
            portions = _portions(args)
            ident = _keep(portions, args.get("batch"))
            if args.get("more"):
                return bridge_core.result(
                    "Nothing was built yet. Taken so far: %s. Send the others with batch %r; leave more out with the "
                    "last ones." % (_taken(portions), ident)
                )
            source = portions.read()
        if "update" in args:
            return _update(ctx, args, source, ident)
        beside = ctx.full_path(args["step_path"]) if args.get("step_path") else None
        source, result = intake.look(source, args.get("main"), beside)
        if args.get("dry_run"):
            return _plan_only(result, ident)
        wanted = intake.expected(_expected(ctx, args.get("expected")))
        shapes = intake.solids(beside) if beside and not intake.is_part_of(source, beside) else None
    except (files.Refused, intake.Refused) as exc:
        raise UserError("Not done: %s" % exc)
    doc, report, made = _built(ctx, args, source, result, wanted, shapes)
    _batches.pop(ident, None)
    mark_modified(doc)
    return _answer(ctx, args, doc, result, report, made)


def _expected(ctx, told):
    """expected.json as it was given: its content (an object or a text) or a path."""
    if isinstance(told, str) and told.strip() and not told.lstrip().startswith("{"):
        return ctx.full_path(told)
    return told


def _built(ctx, args, source, result, wanted, shapes):
    from ... import components

    insert = bool(args.get("insert"))
    before = App.ActiveDocument
    if insert:
        doc = ctx.need_doc()
    else:
        doc = ctx.host.new_document(result["title"] or "Partdown design")
        ctx.host.ready(doc)
    parent = components.active_component(doc) if insert and App.GuiUp else None

    def tell(text, done, of):
        progress.step(text, done, of)  # (raises Stopped when the person or the AI app stops the call)
        return True

    try:
        report, made = ctx.change(
            lambda: intake.build(doc, source, result, insert, parent, tell, wanted, shapes)
        )
    except BaseException:
        if not insert:
            _close(ctx, doc, before)
        raise
    return doc, report, made


def _close(ctx, doc, before):
    """The new design of an import that failed or was stopped, gone again."""
    name = doc.Name
    try:
        if ctx.host.gui:
            import FreeCADGui as Gui

            Gui.getDocument(name).Modified = False
        App.closeDocument(name)
        executor.forget(name, closed=True)
        executor.MODIFIED.discard(name)
        if before is not None:
            ctx.host.show_document(before)
    except Exception as exc:
        warn("AI: the design of the import could not be closed: %s" % exc)


def _answer(ctx, args, doc, result, report, made):
    if ctx.host.gui:
        try:
            import FreeCADGui as Gui

            Gui.SendMsgToActiveView("ViewFit")
        except Exception:
            pass
    text = "%s, in the design %r (id %r)." % (telling.done(report), doc.Label, doc.Name)
    if args.get("insert") and made:
        text += " Its id is %r." % made[0]
    unfinished = telling.unfinished(report)
    if report["ok"] and not unfinished:
        text += " Every part was built to its end."
    rows = report["checked"]
    if rows:
        good = sum(1 for r in rows if r["ok"])
        text += " Compared with the original: %d of %d parts agree." % (good, len(rows))
    out = _found(result)
    known = {(f.get("file"), f.get("line"), f["reason"]) for f in result["findings"]}
    fresh = [f for f in report["findings"] if (f.get("file"), f.get("line"), f["reason"]) not in known]
    out["could_not_be_built"] = _rows(telling.cannot(fresh))
    out["notes"] = out.get("notes", []) + _rows(telling.notes(fresh))
    out["unfinished"] = ["%s: %d of %d steps" % (p["title"], p["steps"], p["of"]) for p in unfinished]
    out["failed_steps"] = report["failed"]
    out["differs"] = [r["say"] for r in rows if not r["ok"]]
    out = {k: v for k, v in out.items() if v}
    if out:
        text += " Tell the person about the lines below."
        return ctx.done(text + "\n" + bridge_core.compact_json(out) + "\n", doc)
    return ctx.done(text, doc)


# ---- a changed text into the design that was imported before


def _update(ctx, args, source, ident):
    doc = ctx.need_doc()
    whose = args["update"]
    at = ctx.resolve(whose, "component") if whose != "design" else None
    read = source if isinstance(source, dict) else files.read(source)
    read = intake.with_step(read, ctx.full_path(args["step_path"]) if args.get("step_path") else None)
    found = intake.compare(doc, read, at, lambda text: progress.step("Compares %s" % text, 0, 1))
    choices = args.get("choices") or {}
    told = _changes(found["changes"])
    if found["notes"]:
        told["notes"] = found["notes"]
    told.update(_found(found["result"]))
    told = {k: v for k, v in told.items() if v}
    again = "import_partdown with update %r%s" % (whose, " and batch %r" % ident if ident else ", the same path")
    if args.get("dry_run"):
        text = telling.nothing(found) or "Nothing was changed yet. %s." % telling.update_sentence(found)
        if "asked" in told:
            text += " Ask the person about each line of asked: %s and choices {id: \"file\" or \"mine\"} does it." % again
        elif not telling.nothing(found):
            text += " %s does it." % again
        return json_result(told, text)
    if telling.nothing(found) and not choices:
        _batches.pop(ident, None)
        return json_result(told, telling.nothing(found)) if told else bridge_core.result(telling.nothing(found))
    try:
        report = ctx.change(lambda: intake.bring_up(doc, found, choices, lambda *a: progress.step(*a) is None))
    except intake.Refused as exc:
        raise UserError("Not done: %s" % exc)
    mark_modified(doc)
    left = [c for c in report["changes"] if c["done"] is None]
    if not left:
        _batches.pop(ident, None)
    out = _changes([c for c in report["changes"] if c["done"] is not False])
    out["not_brought_in"] = _said([telling.why_not(c) for c in report["changes"] if c["done"] is False])
    out["failed_steps"] = report["failed"]
    out["made_again"] = report["again"]
    known = {(f.get("file"), f.get("line"), f["reason"]) for f in found["result"]["findings"]}
    fresh = [f for f in report["findings"] if (f.get("file"), f.get("line"), f["reason"]) not in known]
    out["could_not_be_built"] = _rows(telling.cannot(fresh))
    out["notes"] = found["notes"] + _rows(telling.notes(fresh))
    out = {k: v for k, v in out.items() if v}
    text = "%s, in the design %r." % (telling.updated(report), doc.Label)
    if left:
        text += (" The lines of asked stayed as the person made them: ask, and call %s and choices {id: \"file\"} for "
                 "what is to be the file's." % again)  # fmt: skip
    if out.keys() & {"not_brought_in", "failed_steps", "could_not_be_built"}:
        text += " Tell the person what was not brought in."
    return ctx.done(text + "\n" + bridge_core.compact_json(out) + "\n", doc)


def _changes(changes):
    """What changes, by what it means. asked: what the person and the file both changed, with both values."""
    asked = [{"id": telling.ident(c), "what": c["say"], "mine": c["held"], "file": c["says"]}
             for c in changes if c["do"] == "conflict" and c.get("done") is not True]  # fmt: skip
    said = {kind: [c["say"] for c in rows] for kind, _head, rows in telling.changes({"changes": changes})}
    return {"asked": asked, "changes": _said(said.get("set", [])), "stays": _said(said.get("keep", [])),
            "cannot": _said(said.get("blocked", []))}  # fmt: skip


def _said(lines):
    return lines[:SHOWN] + (["... and %d more" % (len(lines) - SHOWN)] if len(lines) > SHOWN else [])
