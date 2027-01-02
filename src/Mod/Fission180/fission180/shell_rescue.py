# SPDX-License-Identifier: LGPL-2.1-or-later
"""A shell step made with FreeCAD's own Thickness that an edit of an earlier step broke is
switched to Fission 180's own shell step, which builds those walls (shelling.build: the
rounds a later-added fillet put at the opening, a wall now thicker than the rounds, a sharp
wall the kernel gives back unshelled).

FreeCAD's Thickness computes in C++ with OpenCASCADE alone: it ends in error, or silently gives
the part back unshelled or half shelled, or a shell whose faces cross each other (a boss moved to the
side of its box: "up to date", 2026-12-30), where Fission 180's shell builds the walls. Where that cannot
build them either, a step with crossing faces is red in the timeline (went_wrong). The dialog picks the right
step when the shell is made or edited (shelling.needs_own_feature), but an edit of an EARLIER
step (a fillet inserted before the shell by rolling the marker back, a fillet's radius changed,
the extrude made taller) only recomputes the shell. Fusion has one shell; so after such a
recompute the step is switched (shelling.update -> _replace: the same label, the same place in
the timeline, the later steps moved over to its faces).

Undo: in the window the switch is made in the transaction that is open (the dialog's), so one
Ctrl+Z takes the edit and the switch together; with none open (a script's recompute, a
marker drag already committed) it is its own step "Shell". Nothing is switched while Ctrl+Z
has stepped back (something to redo): Ctrl+Z after the switch gives the broken step back,
Ctrl+Y the switch.

FreeCAD's Fillet and Chamfer steps the same: one that an edit before it leaves in error, where Fission 180's own step
builds the blend by another route (fillet_robust: a boss made longer until its edge stands 0.1 mm past the part below it),
is switched to that step (fillet_sets.rescue). The dialog always did; a size changed before the blend left it red until
somebody opened its dialog and said OK (random parts, 2026-12-31).
"""

from . import in_pieces, log, picks, warn
from . import transactions
from .i18n import tr

_busy = set()  # document names being repaired (a repair recomputes)


# What the Thickness steps gave each time they were computed while their design is open:
# {(design, step): [[the shape (shape_id), what is wrong with it; None: not looked at yet], ...]}, the newest first.
_COMPUTED = {}
COMPUTED_KEPT = 6  # of each step: Undo and Redo go back to them
# (not shelling.too_thick: with the boss at the side of the box no wall fits, as thin as it may be. To find
# out takes up to three more tries; the dialog makes them.)
def broken_wall(wall, inside):
    wall = "%g" % wall
    if inside:
        return tr(
            "The shell is broken: something before it changed, and its {wall} mm inside wall no longer fits the part. "
            "Edit it: the dialog says what fits, or why no wall does.",
            wall=wall,
        )
    return tr(
        "The shell is broken: something before it changed, and its {wall} mm outside wall no longer fits the part. "
        "Edit it: the dialog says what fits, or why no wall does.",
        wall=wall,
    )


def computed(obj):
    """FreeCAD has computed the Thickness step `obj` (_Computed). Only noted: a dialog computes for every value."""
    import FreeCAD as App

    from . import shape_id

    still = App.listDocuments()
    for known in (_COMPUTED, _BLENDS):
        for key in [key for key in known if key[0] not in still]:
            del known[key]
    if obj.Shape.isNull():
        return
    kept = _COMPUTED.setdefault((obj.Document.Name, obj.Name), [])
    now = shape_id.of(obj.Shape)
    if not any(known == now for known, _said in kept):
        kept.insert(0, [now, None])
        del kept[COMPUTED_KEPT:]


def went_wrong(obj):
    """Why the wall of the Thickness step `obj` is broken, or "". Only for a shape computed since the design was
    opened, looked at once: the roundings of a saved file can make a sound part invalid (shelling._lasting), and a
    look at every shell of a design takes long."""
    from . import shape_id

    try:
        kept = _COMPUTED.get((obj.Document.Name, obj.Name))
        now = shape_id.of(obj.Shape) if kept else None
        for one in kept or ():
            if one[0] == now:
                if one[1] is None:
                    one[1] = _wrong_wall(obj)
                return one[1]
    except Exception as exc:
        warn("the wall of %s was not looked at: %s" % (getattr(obj, "Label", "a shell"), exc))
    return ""


def _wrong_wall(obj):
    from . import shelling

    base = getattr(obj, "BaseFeature", None)
    if base is None or base.Shape.isNull() or not base.Shape.Solids:
        return ""
    wall = obj.Value.Value
    if shelling._sound(obj.Shape, base.Shape, 0.0 if obj.Reversed else wall) or not base.Shape.isValid():
        return ""  # (the part before it is broken already: this step did not do it)
    return broken_wall(wall, bool(obj.Reversed))


def broken_native(doc):
    """FreeCAD Thickness steps of `doc` that do not shell their part: in error, or the part
    given back unshelled, or half of its inside left solid, or walls that cross each other."""
    from . import shelling

    found = []
    for obj in list(getattr(doc, "Objects", [])):
        try:
            if getattr(obj, "TypeId", "") != shelling.NATIVE:
                continue
            if shelling.owner_body(obj) is None:
                continue
            if getattr(obj, "Suppressed", False):
                continue  # (a suppressed step passes the part on unshelled on purpose)
            state = list(getattr(obj, "State", []))
            if "Invalid" in state or "Error" in state:
                found.append(obj)
                continue
            base = obj.BaseFeature
            shape = obj.Shape
            if base is not None and not shape.isNull() and not base.Shape.isNull():
                if shelling._unchanged(shelling.solid_of(base.Shape), shape):
                    found.append(obj)
                elif went_wrong(obj) or _half_made(obj, base.Shape, shape):
                    found.append(obj)
        except Exception:
            continue
    return found


_MEASURED = []  # [(part, shell, answer)]: the last few _half_made() looked at


def _half_made(obj, part, shape):
    """True when the Thickness step's result is sound but not the shell of `part`: a part of
    the inside left solid (a flat cut on the upper half of a post before its shell: solid
    above; the hollow that ends at the foot of a post, nothing said). Measured once for each result."""
    from . import shelling

    for known, made, answer in _MEASURED:
        if known.isSame(part) and made.isSame(shape):
            return answer
    answer = False
    base, names, options, _formulas = shelling.read(obj)
    solid = shelling.solid_of(part)
    faces = [part.getElement(n.lstrip("?")) for n in names]
    inside, outside = shelling.thicknesses(options)
    offset = -inside if inside > 0 else outside
    if not shelling.known_sound(part, inside, outside, shape.Volume):
        if shelling._corner_faces(part):
            answer = shelling.misplaced(solid, shelling._kept(solid, faces), shape, offset, False, faces) is not None
        answer = answer or shelling._stops_half_way(solid, faces, shape, options, shelling._join(options))
    _MEASURED.insert(0, (part, shape, answer))
    del _MEASURED[16:]
    return answer


_BLENDS = {}  # {(design, step in error): what it was tried with}: once is enough
ROUNDS = 12  # a blend put right may leave the next one in error, which was not computed before


def _blend_key(obj):
    from . import shape_id

    sizes = [getattr(obj, prop, None) for prop in ("Radius", "Size", "Size2", "Angle", "ChamferType", "FlipDirection")]
    return shape_id.of(obj.Base[0].Shape), tuple(obj.Base[1]), tuple(str(size) for size in sizes)


def broken_blends(doc):
    """FreeCAD's Fillet and Chamfer steps of `doc` in error that Fission 180's own were not tried for yet."""
    from . import blend_beside

    found = []
    for type_id in blend_beside.STEPS:
        for obj in doc.findObjects(type_id):
            try:
                if "Invalid" not in obj.State or getattr(obj, "Suppressed", False) or not obj.Base or not obj.Base[1]:
                    continue
                if "Invalid" in obj.Base[0].State or _BLENDS.get((doc.Name, obj.Name)) == _blend_key(obj):
                    continue
                found.append(obj)
            except Exception:
                continue
    return found


def broken(doc):
    """All that repair() would look at."""
    return broken_native(doc) or broken_blends(doc)


def _repair_blends(doc, told):
    from . import fillet_sets

    done = []
    for _round in range(ROUNDS):
        fresh = []
        for obj in broken_blends(doc):
            if _in_blend_dialog(obj):
                continue
            name, label = obj.Name, obj.Label
            _BLENDS[(doc.Name, name)] = _blend_key(obj)
            try:
                new = fillet_sets.rescue(obj)
            except Exception as exc:
                warn("%s could not be switched to Fission 180's own step: %s" % (label, exc))
                continue
            if new is None:
                continue
            fresh.append(new)
            if told is not None:
                told(name, new)
            log("%s: FreeCAD's step could not build it after an earlier step changed; it is now Fission 180's own" % label)
        if not fresh:
            break
        done += fresh
        doc.recompute()
    return done


def repair(doc, told=None):
    """Switch every broken Thickness step of `doc` that Fission 180's shell builds, and every Fillet and Chamfer in error
    that its own step builds. Returns the new steps; told(name of the old one, the new one) is called for each. Never
    raises."""
    from . import shelling

    name = getattr(doc, "Name", None)
    if name is None or name in _busy:
        return []
    done = []
    _busy.add(name)
    try:
        for obj in broken_native(doc):
            if _in_dialog(obj):
                continue  # (the Shell dialog switches its own step: it holds it)
            try:
                link = obj.Base
                if any(str(sub).startswith("?") for sub in (link[1] if link else [])):
                    continue  # a face FreeCAD lost track of: not guessed (the step says why)
                base, names, options, formulas = shelling.read(obj)
                if base is None or not names:
                    continue
                shelling.trial(base.Shape, names, options)  # (raises: it cannot be built)
                if went_wrong(obj) and not shelling.needs_own_feature(names, options, base.Shape):
                    continue  # (it would be FreeCAD's step again, as broken, at each recompute another one)
            except Exception:
                continue
            label, was = obj.Label, obj.Name
            try:
                new = shelling._replace(obj, base, names, options, formulas)
            except Exception as exc:
                warn("%s could not be switched to Fission 180's shell: %s" % (label, exc))
                continue
            done.append(new)
            if told is not None:
                told(was, new)
            log(
                "%s: FreeCAD's shell could not build it after an earlier step changed; "
                "it is now Fission 180's shell step" % label
            )
        if done:
            doc.recompute()
        done += _repair_blends(doc, told)
    except Exception as exc:
        warn("the steps an earlier one broke were not looked at: %s" % exc)
    finally:
        _busy.discard(name)
    return done


def _in_dialog(obj):
    """True when an open Shell dialog makes or edits `obj`. Switched under it, the dialog's
    OK then read the step that was gone ("Cannot access attribute 'TypeId' of deleted
    object") and stayed open (units hunt). Its own update switches the step."""
    try:
        from . import shell_ui

        panel = shell_ui.ShellPanel.last
        if panel is None or getattr(panel, "_closed", True):
            return False
        held = [panel.target] + [m.target for m in getattr(panel, "members", [])]
        return any(t is not None and t is obj for t in held)
    except Exception:
        return False


def _in_blend_dialog(obj):
    """True when an open Fillet / Chamfer dialog makes or edits `obj`: it switches its own step."""
    import sys

    dialogs = sys.modules.get("fission180.fillet_ui")
    panel = dialogs.BlendPanel.last if dialogs is not None else None
    return panel is not None and not getattr(panel, "_closed", True) and getattr(panel, "target", None) is obj


# -- in the window: after every recompute -----------------------------------------------------
class _Computed:
    """Notes what each Thickness step gave (computed)."""

    def slotRecomputedObject(self, obj):
        try:
            if obj.TypeId == "PartDesign::Thickness":
                computed(obj)
        except Exception as exc:
            warn("a shell that was computed was not noted: %s" % exc)


class _Observer:
    def slotRecomputedDocument(self, doc):
        try:
            name = doc.Name
            if name in _busy or _in_history(doc) or in_pieces.unfinished(doc):
                return
            if picks.operating(doc):
                return  # (a step is on another face for a moment: after_operation)
            if not broken(doc):
                return
            if _pending(doc):
                # a dialog's transaction is open (its OK recomputes, then commits): switched
                # in it, so one Ctrl+Z takes the edit and the switch together
                repair(doc)
                return
            from PySide import QtCore

            if QtCore.QCoreApplication.instance() is None:
                return  # (no window, no later: ai/headless.py's changes are all made in a transaction)
            QtCore.QTimer.singleShot(0, lambda: _later(name))
        except Exception as exc:
            warn("shell check after recompute failed: %s" % exc)


def after_operation(doc):
    """A timeline operation has settled which faces its steps rest on (timeline_ops.
    recompute_kept, in its undo step): a shell that is still broken is switched now."""
    if _observer is not None and not _in_history(doc) and broken(doc):
        repair(doc)


def _pending(doc):
    try:
        return bool(doc.HasPendingTransaction)
    except Exception:
        return False


def _in_history(doc):
    """True while Ctrl+Z has stepped back (there is something to redo): the design is shown
    as it was then, a broken step included; nothing is switched."""
    try:
        return int(doc.RedoCount) > 0
    except Exception:
        return False


def _later(name):
    import FreeCAD as App

    try:
        doc = App.getDocument(name)
    except Exception:
        return
    if _in_history(doc) or doc.Recomputing or in_pieces.unfinished(doc) or picks.operating(doc):
        return  # (Qt may run this between two steps of a recompute: the end of that looks again)
    try:
        if _pending(doc):
            repair(doc)  # (joins the dialog's transaction: one Ctrl+Z)
            return
        doc.openTransaction("Shell")
        done = []
        try:
            done = repair(doc)
        finally:
            if done:
                transactions.close(doc)
            else:
                transactions.close(doc, abort=True)
    except Exception as exc:
        warn("shell switch failed: %s" % exc)


_observer = None
_noting = None


def watch():
    """Note what is computed (once): all that went_wrong() needs, also without a window. Never raises."""
    global _noting
    if _noting is not None:
        return
    try:
        import FreeCAD as App

        _noting = _Computed()
        App.addDocumentObserver(_noting)
    except Exception as exc:
        warn("the shells that are computed are not noted: %s" % exc)


def install():
    """Watch every document (once). Never raises."""
    global _observer
    watch()
    if _observer is not None:
        return
    try:
        import FreeCAD as App

        _observer = _Observer()
        App.addDocumentObserver(_observer)
    except Exception as exc:
        warn("shell watch not installed: %s" % exc)
