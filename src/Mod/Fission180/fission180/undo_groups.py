# SPDX-License-Identifier: LGPL-2.1-or-later
"""Several Undo steps that belong together (2026-12-22): what an AI built in one call
(run_steps) is taken back by one Ctrl+Z, as every command of Fission 180 is one Undo step.

FreeCAD cannot join undo steps from Python, so each step keeps its own and the ones of one
call are remembered here, by design: `note` after the call, `size` how many go together at
the top of the Undo (or Redo) list now, `moved` once they went. The Undo of the AI tools
(document_actions), of the AI panel (ai_ui) and of the person (sketch_mode's observer, which
already takes FreeCAD's own split steps together) all ask here. A group counts only while its
names still stand together at the top, so a list FreeCAD shortened, or a step undone by itself
in between, never takes back more than is there. Pure Python; tested in Fission180Tests/unit."""

_GROUPS = {}  # design name -> [{"names": oldest first, "undone": bool, "title"}], oldest first
KEPT = 50  # groups remembered per design
_busy = {"on": False}
_COMING = set()  # designs of which one Ctrl+Z is not finished: its other steps go a moment later


def more_coming(doc_name, on=True):
    """The other steps of this Undo (Redo) go once FreeCAD is out of the first one (on), or have gone."""
    (_COMING.add if on else _COMING.discard)(doc_name)


def unfinished(doc_name):
    """True between the steps of one Ctrl+Z. Who builds the design again after an Undo waits for the
    last one: FreeCAD deletes no object while it builds, so the undone step stayed in the design,
    red (2026-12-24: the timeline was told of an Undo before sketch_mode, which goes on with it)."""
    return doc_name in _COMING


def note(doc_name, names, title):
    """The undo steps `names` (oldest first) were made by one call called `title`."""
    if len(names) < 2:
        return
    groups = _GROUPS.setdefault(doc_name, [])
    groups[:] = [g for g in groups if not g["undone"]][-KEPT + 1 :]  # (a new step ends Redo)
    groups.append({"names": list(names), "undone": False, "title": title})


def forget(doc_name):
    _GROUPS.pop(doc_name, None)


def _top(doc_name, names, undone):
    """(group, how many of `names`, newest first / next to redo first, are the group's)."""
    for group in reversed(_GROUPS.get(doc_name, [])):
        if group["undone"] != undone:
            continue
        want = group["names"] if undone else group["names"][::-1]
        n = min(len(want), len(names))
        if n and list(names[:n]) == want[:n] and (n == len(want) or not undone):
            return group, n
    return None, 1


def size(doc_name, names, undone=False):
    """How many steps one Undo takes back now (`names`: the design's UndoNames, newest first),
    or one Redo brings back (undone=True, `names`: RedoNames); 1 for a step by itself."""
    return _top(doc_name, names, undone)[1]


def title(doc_name, names, undone=False):
    """What the steps at the top were made by ("AI: Bracket"), or None."""
    group, _n = _top(doc_name, names, undone)
    return group["title"] if group else None


def busy():
    return _busy["on"]


def step(doc, undo):
    """Undo (or redo) once: a group as one. Returns (its title, how many steps)."""
    names = list(doc.UndoNames if undo else doc.RedoNames)
    if not names:
        return None, 0
    group, count = _top(doc.Name, names, not undo)
    _busy["on"] = True
    try:
        for _i in range(count):
            doc.undo() if undo else doc.redo()
    finally:
        _busy["on"] = False
    if group is not None:
        group["undone"] = undo
        return group["title"], count
    return names[0], 1


def rest(doc, undone_one):
    """After one step was undone (or redone) by itself, by FreeCAD's own Undo command: how
    many more of its group go with it. The group counts as gone (or back) from here on."""
    if _busy["on"] or not _GROUPS.get(doc.Name):
        return 0
    if undone_one:
        before = list(doc.RedoNames[:1]) + list(doc.UndoNames)
    else:
        before = list(doc.UndoNames[:1]) + list(doc.RedoNames)
    group, count = _top(doc.Name, before, not undone_one)
    if group is None:
        return 0
    group["undone"] = undone_one
    return count - 1


def run_rest(doc, undone_one, count):
    """The other steps of that group. (Not a group's first step: they are only counted.)"""
    _busy["on"] = True
    try:
        for _i in range(count):
            if undone_one and doc.UndoNames:
                doc.undo()
            elif not undone_one and doc.RedoNames:
                doc.redo()
    finally:
        _busy["on"] = False
