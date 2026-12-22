# SPDX-License-Identifier: LGPL-2.1-or-later
"""run_steps: several tool calls in one, one Undo step for all of them (catalog/batch_tools.py).
Each step is a normal call (executor.run): the same checks, the same step in the timeline."""

import re

import FreeCAD as App

from ... import undo_depth, undo_groups, warn
from .. import approach_core, bridge_core, catalog, executor, naming, progress
from ..catalog import batch_tools
from . import action

_NOT_DONE = re.compile(r"^Not done(?: \([^)]*\))?: ")
_MADE = re.compile(r"^Done: AI: (.*?)\. Its id is '([^']+)'(?: \(shown as '([^']+)'\))?")

# (a joint, a new component, a rigid group ... say their id in words of their own: "$4" for a
# joint "made nothing to use", blind round 3)
_MADE_SO = re.compile(r"\b[Ii]ts id is '([^']+)'|\(id '([^']+)'[,):]")


def _filled_in(value, made):
    """The arguments with "$2" replaced by the id of what step 2 made."""
    if isinstance(value, dict):
        return {k: _filled_in(v, made) for k, v in value.items()}
    if isinstance(value, list):
        return [_filled_in(v, made) for v in value]
    found = batch_tools.REFERENCE.match(value) if isinstance(value, str) else None
    if found is None:
        return value
    n = int(found.group(1))
    if made.get(n) is None:
        raise executor.UserError("step %d made nothing to use as $%d" % (n, n))
    return made[n]


def _row(text):
    """(a step's answer in one line, the id it made): the bodies are told once, at the end."""
    text = re.sub(r"(?<=[.)])  +", " ", str(text or "").strip())  # (no summary in between)
    found = _MADE.match(text)
    if found is None:
        text = text[len("Done: ") :] if text.startswith("Done: ") else text
        ident = _MADE_SO.search(text)
        return (
            text[len("AI: ") :] if text.startswith("AI: ") else text,
            (ident.group(1) or ident.group(2)) if ident else None,
        )
    title, ident, shown = found.groups()
    name = "%s (%s)" % (ident, shown) if shown else ident
    return "%s = %s%s" % (name, title, text[found.end() :].rstrip()), ident


_LOCKED = " Fully locked: nothing can be dragged."
_PLANE = re.compile(r" Its x goes [^.;]*; an extrude goes [^.;]*\.")


def _said_once(rows):
    """The rows without what each sketch's row says again: that it is locked (said once, at the
    end) and which way its plane's x and y go (a third of a hinge's answer: blind round 2)."""
    sketches = [r for r in rows if " = Sketch on " in r]
    locked = [r for r in sketches if r.endswith(_LOCKED)]
    seen, out = set(), []
    for row in rows:
        if len(locked) > 1 and row.endswith(_LOCKED):
            row = row[: -len(_LOCKED)]
        found = _PLANE.search(row)
        plane = re.search(r" = Sketch on (XY|XZ|YZ)\b", row)
        if found and plane:
            key = (plane.group(1), found.group(0))
            row = row.replace(found.group(0), "") if key in seen else row
            seen.add(key)
        out.append(row)
    if len(locked) > 1:
        out.append(
            "%s fully locked: nothing in %s can be dragged."
            % (("Every sketch is", "them") if len(locked) == len(sketches)
               else ("%d of the %d sketches are" % (len(locked), len(sketches)), "those"))
        )  # fmt: skip
    return out


def _take_back(done, count):
    """Every design as it was before the run, as far as Undo reaches."""
    from .document_actions import _settle_after_undo

    for name, before in done.items():
        doc = App.listDocuments().get(name)
        if doc is None:
            continue
        names = list(doc.UndoNames)
        added = max(len(progress.added_steps(names, before)), min(count.get(name, 0), len(names)))
        for _i in range(added):
            doc.undo()
        _settle_after_undo(doc)


def _out_of_reach(count, kept):
    """The sentence for steps Undo no longer reaches ("" for none)."""
    if count <= 0:
        return ""
    return (
        " One undo takes back the last %d changes, not the first %d change%s: fewer steps in one "
        "call to have all of it in one undo." % (kept, count, "" if count == 1 else "s")
    )


def _added(tool, now, before):
    """How many Undo steps a call added. In a full list of steps of one name ("AI: Box", again
    and again) one more changes nothing to see: a call that changes the design counts as one."""
    added = len(progress.added_steps(now, before))
    if not added and now and len(now) == len(before) and len(now) >= undo_depth.FREECADS:
        return 0 if catalog.is_read_only(tool) or now != before else 1
    return added


def _undo_lists():
    return {name: list(doc.UndoNames) for name, doc in App.listDocuments().items()}


@action("run_steps")
def run_steps(ctx, args):
    steps = args["steps"]
    total = len(steps)
    before = _undo_lists()
    made, rows, pictures, failed = {}, [], [], None
    watch, hint = approach_core.RepeatWatch(), ""
    count = {}  # design -> the changes of this call (Undo may keep fewer)
    ctx.began_design = False
    open_before = set(App.listDocuments())
    active = App.ActiveDocument.Name if App.ActiveDocument is not None else None
    try:
        with naming.held(), executor.told_at_the_end():
            for i, step in enumerate(steps, 1):
                tool = step["tool"]
                last = _undo_lists()
                progress.step("step %d of %d: %s" % (i, total, tool), i - 1, total)
                try:
                    given = _filled_in(step.get("args", {}), made)
                    answer = executor.run(tool, given, ctx.host)
                except executor.UserError as exc:
                    answer = bridge_core.error_result(str(exc))
                if answer.get("is_error"):
                    failed = (i, tool, str(answer.get("text", "")).strip())
                    break
                for name, names in _undo_lists().items():
                    added = 0 if tool == "open_design" else _added(tool, names, last.get(name, []))
                    count[name] = count.get(name, 0) + added
                row, made[i] = _row(answer.get("text"))
                rows.append("%d. %s" % (i, row))
                if answer.get("image_png_base64"):
                    pictures.append(answer["image_png_base64"])
                ctx.began_design = ctx.began_design or tool == "new_design"
                if not catalog.is_read_only(tool):
                    hint = watch.note(tool, given, True, True) or hint
                for name, names in _undo_lists().items():
                    before.setdefault(name, names if tool == "open_design" else [])
        doc = App.ActiveDocument
        lost = count.get(doc.Name, 0) - len(doc.UndoNames) if doc is not None else 0
        kept = undo_depth.of(doc) if doc is not None else undo_depth.STEPS
        if failed and args.get("on_error") == "undo":
            _take_back(before, count)
    except progress.Stopped:  # (nothing of it stays, as with any other call that is stopped)
        _take_back(before, count)
        for name in [n for n in App.listDocuments() if n not in open_before]:
            App.closeDocument(name)
        if active is not None and active in App.listDocuments():
            App.setActiveDocument(active)
        count.clear()
        raise
    finally:  # (also when the run was stopped in the middle: what stands is one Undo step)
        for name, doc in App.listDocuments().items():
            try:
                names = list(doc.UndoNames)
                new = progress.added_steps(names, before.get(name, []))
                if len(new) < min(count.get(name, 0), len(names)):  # (_added: a full list)
                    new = names[: count[name]][::-1]
                undo_groups.note(name, new, ctx.title)
            except Exception as exc:
                warn("AI: the undo of a run of steps: %s" % exc)
    return _answer(
        args,
        rows,
        pictures[-batch_tools.PICTURES :],
        failed,
        total,
        hint,
        _out_of_reach(lost, kept),
    )


def _unused(doc, rows):
    """The rows with "Nothing uses X yet" said once, for what nothing uses in the end (ten
    parameters set again said it ten times)."""
    from ... import parameters
    from ..ops import core

    def still(name):
        return doc is None or not parameters.users_of(doc, name)

    try:
        return core.unused_once(rows, still)
    except Exception as exc:
        warn("AI: the parameters of a run of steps: %s" % exc)
        return rows, ""


def _answer(args, rows, pictures, failed, total, hint, lost):
    picture, earlier = (pictures[-1], pictures[:-1]) if pictures else (None, None)
    rows = _said_once(rows)
    doc = App.ActiveDocument
    now = executor.summary(doc) + executor.looks(doc) if doc is not None else ""
    rows, unused = _unused(doc, rows)
    if unused:
        rows.append(unused)
    if failed is None:
        text = "Done: all %d steps. %s%s\n%s%s" % (total, now, lost, "\n".join(rows), hint)
        return bridge_core.result(text, picture, earlier_images=earlier)
    i, tool, why = failed
    why = _NOT_DONE.sub("", why)
    head = "Stopped at step %d of %d (%s): %s" % (i, total, tool, why)
    if args.get("on_error") == "undo" and lost:
        text = "%s\nWhat could be was taken back.%s %s" % (head, lost, now)
    elif args.get("on_error") == "undo":
        text = "%s\nEverything was taken back: nothing changed. %s" % (head, now)
    elif i == 1:
        text = "%s\nNothing was changed. Correct it and give all the steps again." % head
    else:
        text = (
            "%s\nThe step%s before it stand%s (one undo takes them back). Correct step %d and give "
            "only steps %s again. %s\n%s"
            % (
                head,
                "" if i == 2 else "s",
                "s" if i == 2 else "",
                i,
                "%d to %d" % (i, total) if i < total else "%d" % i,
                now + lost,
                "\n".join(rows),
            )
        )
    return bridge_core.result(text, picture, True, earlier)
