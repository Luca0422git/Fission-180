# SPDX-License-Identifier: LGPL-2.1-or-later
"""Delete took away something a later step is made from: one sentence says which step cannot be
built now, and that Ctrl+Z brings it back. (The sketch of an Extrude deleted: the whole part was
gone from the window, with one small red step in the timeline and not a word.)

`with watch(doc):` around the deletion, whoever asks for it (the Delete command, the timeline,
the browser)."""

import contextlib

from . import warn
from .i18n import tjoin, tr, trn


def sentence(names, steps):
    """What to say when `steps` cannot be built since `names` went (as the timeline calls
    them), or ""."""
    if not steps:
        return ""
    gone = names[0] if len(names) == 1 else tr("what was deleted")
    if len(steps) == 1:
        said = tr("{step} cannot be built without {gone} (red in the timeline).", step=steps[0], gone=gone)
    elif len(steps) == 2:
        said = tr(
            "{step} and {other} cannot be built without {gone} (red in the timeline).",
            step=steps[0],
            other=steps[1],
            gone=gone,
        )
    else:
        said = trn(
            "{step} and {n} more step cannot be built without {gone} (red in the timeline).",
            "{step} and {n} more steps cannot be built without {gone} (red in the timeline).",
            len(steps) - 1,
            step=steps[0],
            gone=gone,
        )
    back = tr("Ctrl+Z brings it back.") if len(names) == 1 else tr("Ctrl+Z brings everything back.")
    return tjoin(" ", [said, back])


def _steps(doc):
    """{name: (shown name, cannot be built)} of the timeline's steps."""
    from . import timeline_ops

    # (as the timeline under the view reads it: what it read last is still there, and it shows what is read here)
    return {i.name: (i.display, i.status == "error") for i in timeline_ops.timeline(doc, deps=False).items}


@contextlib.contextmanager
def watch(doc):
    try:
        before = _steps(doc)
    except Exception as exc:
        warn("what a deletion leaves: %s" % exc)
        before = None
    yield
    if before is None:
        return
    try:
        after = _steps(doc)
        broken = [shown for name, (shown, bad) in after.items() if bad and not before.get(name, ("", True))[1]]
        gone = [shown for name, (shown, _bad) in before.items() if name not in after]
        text = sentence(gone, broken)
        if text:
            from . import commands

            commands.tell(text)
    except Exception as exc:
        warn("what a deletion leaves: %s" % exc)
