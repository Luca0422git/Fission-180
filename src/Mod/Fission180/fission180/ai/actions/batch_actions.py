# SPDX-License-Identifier: LGPL-2.1-or-later
"""run_steps: several tool calls in one, one Undo step for all of them (catalog/batch_tools.py).
Each step is a normal call (executor.run): the same checks, the same step in the timeline."""

import re

import FreeCAD as App

from ... import undo_groups, warn
from .. import approach_core, bridge_core, catalog, executor, naming, progress
from ..catalog import batch_tools
from . import action

_NOT_DONE = re.compile(r"^Not done(?: \([^)]*\))?: ")
_MADE = re.compile(r"^Done: AI: (.*?)\. Its id is '([^']+)'(?: \(shown as '([^']+)'\))?")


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
        return (text[len("AI: ") :] if text.startswith("AI: ") else text), None
    title, ident, shown = found.groups()
    name = "%s (%s)" % (ident, shown) if shown else ident
    return "%s = %s%s" % (name, title, text[found.end() :].rstrip()), ident


def _take_back(done):
    """Every design as it was before the run."""
    from .document_actions import _settle_after_undo

    for name, before in done.items():
        doc = App.listDocuments().get(name)
        if doc is None:
            continue
        for _i in progress.added_steps(list(doc.UndoNames), before):
            doc.undo()
        _settle_after_undo(doc)


def _undo_lists():
    return {name: list(doc.UndoNames) for name, doc in App.listDocuments().items()}


@action("run_steps")
def run_steps(ctx, args):
    steps = args["steps"]
    total = len(steps)
    before = _undo_lists()
    made, rows, picture, failed = {}, [], None, None
    watch, hint = approach_core.RepeatWatch(), ""
    ctx.began_design = False
    try:
        with naming.held(), executor.told_at_the_end():
            for i, step in enumerate(steps, 1):
                tool = step["tool"]
                progress.step("step %d of %d: %s" % (i, total, tool), i - 1, total)
                try:
                    given = _filled_in(step.get("args", {}), made)
                    answer = executor.run(tool, given, ctx.host)
                except executor.UserError as exc:
                    answer = bridge_core.error_result(str(exc))
                if answer.get("is_error"):
                    failed = (i, tool, str(answer.get("text", "")).strip())
                    break
                row, made[i] = _row(answer.get("text"))
                rows.append("%d. %s" % (i, row))
                picture = answer.get("image_png_base64") or picture
                ctx.began_design = ctx.began_design or tool == "new_design"
                if not catalog.is_read_only(tool):
                    hint = watch.note(tool, given, True, True) or hint
                for name, names in _undo_lists().items():
                    before.setdefault(name, names if tool == "open_design" else [])
        if failed and args.get("on_error") == "undo":
            _take_back(before)
    finally:  # (also when the run was stopped in the middle: what stands is one Undo step)
        for name, doc in App.listDocuments().items():
            try:
                new = progress.added_steps(list(doc.UndoNames), before.get(name, []))
                undo_groups.note(name, new, ctx.title)
            except Exception as exc:
                warn("AI: the undo of a run of steps: %s" % exc)
    return _answer(ctx, args, rows, picture, failed, total, hint)


def _answer(ctx, args, rows, picture, failed, total, hint):
    doc = App.ActiveDocument
    now = executor.summary(doc) if doc is not None else ""
    if failed is None:
        text = "Done: all %d steps. %s\n%s%s" % (total, now, "\n".join(rows), hint)
        return bridge_core.result(text, picture)
    i, tool, why = failed
    why = _NOT_DONE.sub("", why)
    head = "Stopped at step %d of %d (%s): %s" % (i, total, tool, why)
    if args.get("on_error") == "undo":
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
                now,
                "\n".join(rows),
            )
        )
    return dict(bridge_core.error_result(text), image_png_base64=picture)
