# SPDX-License-Identifier: LGPL-2.1-or-later
"""timeline_jobs.py with one more fillet, "Round", of which one size counts as one that OpenCASCADE never comes back
from (pretended, by its radius and by what it stands on). Fission 180 holds such a step back from FreeCAD: it is
without its edges while it waits (fission180/blend_beside.py), and nobody may see it so, keep it so or put them back
wrong.

The settings of timeline_jobs.py, and PARAMETER=1: the radius is a parameter, changed as Change Parameters does it, at
times with a Stop; AT_ONCE=1: all that reads the design reads it right when the step is held, too."""

import builtins
import importlib.machinery
import os
import re


# A program with a window tells its observers before a recompute, FreeCAD without one does not: every doc.recompute() of
# the module says it itself here. (First of all, before the module is imported.)
def _recompute(doc, *more):
    from fission180 import blend_beside

    observer = blend_beside._watch["observer"]
    if observer is not None:
        observer.slotBeforeRecomputeDocument(doc)
    return doc.recompute(*more)


_get_code = importlib.machinery.SourceFileLoader.get_code
_CALL = re.compile(r"(?<![.\w])((?:self\.)?doc)\.recompute\((\))?")


def _told(loader, name):
    path = loader.get_filename(name)
    if "/fission180/" in path.replace(os.sep, "/") and "blend_beside" not in path:
        with open(path, encoding="utf-8") as source:
            text = source.read()
        if "doc.recompute(" in text:
            text = _CALL.sub(lambda call: "told_recompute(%s%s" % (call.group(1), call.group(2) or ", "), text)
            return compile(text, path, "exec")
    return _get_code(loader, name)


builtins.told_recompute = _recompute
importlib.machinery.SourceFileLoader.get_code = _told

import random  # noqa: E402

import block_designs as designs  # noqa: E402
import FreeCAD as App  # noqa: E402
import timeline_jobs as jobs  # noqa: E402

from fission180 import blend_beside, change_log, failed_steps, in_pieces, in_pieces_ui, model_names  # noqa: E402
from fission180 import parameters, picks, preview, shell_rescue, timeline_core, timeline_ops, undo_fast  # noqa: E402

PARAMETER, AT_ONCE = bool(os.environ.get("PARAMETER")), bool(os.environ.get("AT_ONCE"))
NEVER_ENDS = "NEVER ENDS (pretended)"
NO_EDGES = ("Fillet not possible on selected shapes", "No edges specified")
note, fault = designs.note, designs.fault


def never_ends(step):
    """At 3 mm, on a boss that stands 5 mm or more above the block."""
    source = step.Base[0] if step.Base else None
    if source is None or abs(blend_beside._now(step, "Radius") - 3.0) > 1e-9:
        return False
    return source.Shape.BoundBox.ZMax > 14.9


def _comes_back(step):
    if step.Name == "Round" and never_ends(step):
        note("held back")
        return NEVER_ENDS
    return ""


blend_beside.comes_back = _comes_back


# -- who reads the design while a step is held -------------------------------------------------------
def _readers(doc):
    """What the program's timers and queued calls ask, which may come between two steps of a recompute."""
    solids = [obj for obj in doc.Objects if obj.isDerivedFrom("PartDesign::Feature")]
    return (
        lambda: timeline_ops.timeline(doc, deps=False),
        lambda: timeline_ops.timeline(doc),
        lambda: timeline_ops.remember_references(doc),
        lambda: picks.remember_now(doc),
        lambda: failed_steps.remember(doc),
        lambda: model_names.keep_all(doc),
        lambda: shell_rescue.broken_native(doc),
        lambda: undo_fast.touched(doc),
        lambda: in_pieces.waiting(doc),
        lambda: [_said(obj) for obj in solids],
    )


def _said(obj):
    words = failed_steps.why(obj), timeline_ops.problem(obj), timeline_ops.passed_on(obj)
    return (obj.Name, *words, str(timeline_ops.uses(obj)))


def _read(doc):
    note("read meanwhile")
    for reader in _readers(doc):
        try:
            reader()
        except Exception as exc:
            fault("a reader raised", doc.Name, type(exc), str(exc)[:200])


class _Between:
    def slotRecomputedObject(self, obj):
        doc = obj.Document
        if doc.Name[0] == "A" and any(key[0] == doc.Name for key in blend_beside._watch["observer"].held):
            _read(doc)
        if obj.Name == "Round" and obj.Base and obj.Base[1] and never_ends(obj):
            if "Invalid" not in obj.State or obj.getStatusString() not in NO_EDGES:
                fault("FreeCAD was let compute it", doc.Name, obj.Radius, obj.State, obj.getStatusString())


_held_at = {}  # (design, step) -> the middle of its edge when it was held
_hold, _put_back = blend_beside._Watch.hold, blend_beside._Watch.put_back


def _middle(source, name):
    try:
        return source.Shape.getElement(name.lstrip("?")).CenterOfMass
    except Exception:
        return None


def _held(watch, step):
    source, names = step.Base[0], list(step.Base[1])
    _hold(watch, step)
    _held_at[(step.Document.Name, step.Name)] = _middle(source, names[0]) if names else None
    if AT_ONCE and step.Document.Name[0] == "A":
        _read(step.Document)


def _given_back(watch, key):
    _put_back(watch, key)
    was, doc = _held_at.pop(key, None), App.listDocuments().get(key[0])
    step = doc.getObject(key[1]) if doc is not None else None
    if was is None or step is None or not step.Base[1]:
        return
    now = _middle(step.Base[0], step.Base[1][0])  # (the boss may be higher or lower meanwhile, not beside)
    if now is None or abs(now.x - was.x) + abs(now.y - was.y) > 1e-3:
        fault("given back on another edge", key, step.Base[1], was, now)


blend_beside._Watch.hold, blend_beside._Watch.put_back = _held, _given_back


# -- the design with the fillet more -----------------------------------------------------------------
build, put, value, go = designs.build, designs.put, designs.value, designs.go


def _boss_top(shape, high):
    middle = App.Vector(33, 20, high)
    for number, edge in enumerate(shape.Edges, 1):
        if edge.Closed and edge.Curve.TypeId == "Part::GeomCircle" and (edge.CenterOfMass - middle).Length < 1e-6:
            return "Edge%d" % number
    raise ValueError("the boss has no upper rim")


def _build(kinds, start, name):
    doc = build(kinds, start, name)
    tip = doc.Body.Tip
    fillet = doc.Body.newObject("PartDesign::Fillet", "Round")
    fillet.Base, fillet.Radius = (tip, [_boss_top(tip.Shape, start["high"])]), start["round"]
    doc.Body.Tip = fillet
    if PARAMETER:
        parameters.add_user(doc, "Bend", "mm", "%g" % start["round"])
        fillet.setExpression("Radius", "%s.Bend" % parameters.container(doc).Name)
    timeline_ops.recompute(doc)
    timeline_ops.settle(doc)
    return doc


def _value():
    return dict(value(), round=designs.rnd.choice([1.0, 1.5, 3.0, 3.0]))


def _put(doc, new):
    fillet = doc.getObject("Round")
    if fillet is not None and PARAMETER:
        if abs(bend(doc) - new["round"]) > 1e-9:
            parameters.set_user(doc, "Bend", "%g mm" % new["round"])
    elif fillet is not None and abs(fillet.Radius.Value - new["round"]) > 1e-9:
        fillet.Radius = new["round"]
    put(doc, new)


# -- the radius by Change Parameters -----------------------------------------------------------------
_stops = random.Random(7 + designs.SEED)
_first = {"stopped": False}  # the last change of the design that goes first


def bend(doc):
    return parameters.container(doc).Bend.Value


def _go(doc, new):
    """The radius last and as the dialog of the parameters does it: in pieces in the first design, at times with a Stop
    (the value stands then, unchecked). A radius that is refused in the second one only is taken back in the first."""
    if not PARAMETER or doc.getObject("Round") is None:
        go(doc, new)
        return
    was, first = bend(doc), doc.Name[0] == "A"
    go(doc, dict(new, round=was))
    designs.settled(doc)
    if abs(was - new["round"]) > 1e-9:
        if first or not _first["stopped"]:
            _change_parameter(doc, "%g mm" % new["round"], first)
        else:
            go(doc, new)
    other = App.listDocuments().get("A" + doc.Name[1:])
    if first or other is None or other.getObject("Round") is None:
        return
    if abs(bend(other) - bend(doc)) > 1e-9:
        note("refused after the Stop")
        go(other, dict(new, round=bend(doc)))
        designs.settled(other)


def _change_parameter(doc, text, first):
    window = jobs.window
    window.made = window.runs = window.asked_for = 0
    window.end_asked = None
    window.end_at = (1, 1) if first and _stops.random() < 0.4 else None
    del window.at[:]
    in_pieces.FEWEST = 1 if first else 10**9
    refused = []
    note("parameter changed")

    def work():
        change = lambda: parameters.set_user(doc, "Bend", text)  # noqa: E731
        why = parameters.change_checked(doc, parameters.container(doc), "Bend", change, "Bend = " + text)
        if why:
            refused.append(why)

    preview.dialog_opened(doc)
    doc.openTransaction("Change Parameters")
    try:
        in_pieces_ui.operate(doc, "x", work, lambda: None)
    finally:
        in_pieces.FEWEST, window.end_at = 1, None
    if first:
        _first["stopped"] = in_pieces.stopped(doc) and not refused
    if refused:
        note("parameter refused")
        doc.abortTransaction()
    else:
        doc.commitTransaction()
    if first and in_pieces.stopped(doc):
        note("parameter stopped")
        timeline_ops.recompute(doc)


# -- what is looked at in every comparison -----------------------------------------------------------
def kept_right(label, a, _b, info):
    """What the readers of before keep of the design is what they find when they look at all of it again."""

    def rows():
        solids = [obj for obj in a.Objects if obj.isDerivedFrom("PartDesign::Feature")]
        signature = timeline_core.signature(timeline_ops.timeline(a, deps=False), (a.Name, None))
        return str(signature), [_said(obj) for obj in solids]

    before = rows()
    change_log.everything(a)
    now = rows()
    if before != now:
        fault("an old answer was kept", label, info, [pair for pair in zip(before[1], now[1]) if pair[0] != pair[1]])
    for (step, prop), (key, elements) in timeline_ops._REFS.get(a.Name, {}).items():
        if not key[1] or not elements:
            fault("kept without its edges", label, step, prop, key, info)


def fillet_right(label, a, b, info):
    for doc in (a, b):
        fillet = doc.getObject("Round")
        if fillet is None or picks._off(fillet):
            continue
        if not fillet.Base or not fillet.Base[1]:
            fault("left without its edges", label, doc.Name, fillet.State, info)
        elif "Invalid" not in fillet.State:
            if never_ends(fillet):
                fault("made, though it never ends", label, doc.Name, info)
        elif not never_ends(fillet) and _alone_in_error(doc, fillet):
            source, names = fillet.Base
            try:
                source.Shape.makeFillet(fillet.Radius.Value, [source.Shape.getElement(name) for name in names])
            except Exception:
                continue
            fault("in error without a cause", label, doc.Name, failed_steps.why(fillet)[:80], fillet.Radius, info)


def _alone_in_error(doc, fillet):
    lost = any(name.startswith("?") for name in fillet.Base[1])
    before = any("Invalid" in obj.State for obj in fillet.OutListRecursive)
    return not lost and not before and doc.getObject("Pad") is not None and not in_pieces.stopped(doc)


def main():
    designs.build, designs.put, designs.value, designs.go = _build, _put, _value, _go
    designs.checks += [kept_right, fillet_right]
    between = _Between()
    App.addDocumentObserver(between)
    jobs.main()


if __name__ == "__main__":
    designs.leave(main)
