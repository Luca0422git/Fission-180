# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which areas of a sketch each step was built from, as they were then.

After an Undo or a Redo a sketch may have to be computed again (undo_fast._sketches_first), and a step on it need
not be when its areas come out as those it was built from. FreeCAD keeps the shape of the step, and the areas of
the sketch as they are now, but not which of them belong together: a sketch open for editing is computed again and
again while its steps wait, and an Undo puts back older ones of either.

So the two are noted together at the moment they part: just before the areas of a sketch (or the place it lies in)
change, a step on it that nothing is noted of was built from the areas there are still, for it was built since they
changed last. What is noted first about a shape of a step holds for good. A step nothing is known of is computed.

No Qt."""

from types import SimpleNamespace

from . import sketch_same_areas

KEPT = 8  # so many of the latest shapes of a step (FreeCAD keeps the same ones for its Undo: they cost nothing more)
CURVES = ("Geometry", "ExternalGeo")
AREAS = ("InternalShape", "Placement")

_notes = {}  # design -> {(step, sketch): [(shape of the step, areas it takes, (areas, place, curves) of the sketch)]}
_curves = {}  # design -> {sketch: the saved form of the curves its areas are made from, once it has other ones}
_put_back = {}  # design -> the steps whose shape an Undo / Redo put back that is not settled
_missed = set()  # designs with a change that could not be noted: nothing is known of them any more


def forget(doc_name):
    for kept in (_notes, _curves, _put_back):
        kept.pop(doc_name, None)
    _missed.discard(doc_name)


# -- noting (undo_fast's observer) ------------------------------------------------------------
def before_change(sketch, prop):
    """`prop` of the sketch is about to change. Never raises."""
    try:
        if prop in CURVES:  # (at every step of a drag: read once for the areas it has, and only when it is of use)
            noted = _curves.setdefault(sketch.Document.Name, {})
            if sketch.Name not in noted:
                noted[sketch.Name] = _curves_of(sketch) if any(_new_steps(sketch)) else None
        elif prop in AREAS:
            _note(sketch)
    except Exception as exc:
        from . import warn

        _missed.add(sketch.Document.Name)
        warn("Undo: what is built on %s could not be noted: %s" % (sketch.Label, exc))


def changed(sketch, prop):
    if prop == "InternalShape":  # (made from the curves there are now)
        _curves.get(sketch.Document.Name, {}).pop(sketch.Name, None)


def put_back(doc_name, name):
    """The running Undo / Redo put back the shape of the step `name`: the sketch may be another one still."""
    _put_back.setdefault(doc_name, set()).add(name)


def computed(doc_name, name):
    _put_back.get(doc_name, set()).discard(name)


def settled(doc_name):
    """All shapes in the design belong together again."""
    _put_back.pop(doc_name, None)


def _curves_of(sketch):
    from .sketch_ui import _content

    return [_content(sketch, prop) for prop in CURVES]


def _find(step, sketch):
    now = step.Shape
    notes = _notes.get(step.Document.Name, {}).get((step.Name, sketch.Name), ())
    return next((note for note in notes if note[0].isSame(now)), None)


def _new_steps(sketch):
    """(step, areas it takes) for each step on the sketch with a shape nothing is noted of."""
    for step in sketch.InList:
        takes = sketch_same_areas.profile(step) if step.Document is sketch.Document else None
        subs = sketch_same_areas._uses(getattr(step, takes), sketch) if takes else None
        if subs and not step.Shape.isNull() and _find(step, sketch) is None:
            yield step, tuple(subs)


def _note(sketch):
    name, was = sketch.Document.Name, None
    for step, subs in _new_steps(sketch):
        if not step.isValid() or step.Name in _put_back.get(name, ()):
            subs = None  # (nobody can tell, and later it would look as if one could)
        elif was is None:
            curves = _curves.get(name, {})
            was = sketch.InternalShape, sketch.Placement, curves.get(sketch.Name) or (
                None if sketch.Name in curves else _curves_of(sketch)
            )
        notes = _notes.setdefault(name, {}).setdefault((step.Name, sketch.Name), [])
        notes.append((step.Shape, subs, was))
        del notes[:-KEPT]


# -- asking -----------------------------------------------------------------------------------
def lost_its_area(step, sketch):
    """True when FreeCAD no longer finds an area of `sketch` the step is made from."""
    takes = sketch_same_areas.profile(step)
    return bool(takes) and any(sub.startswith("?") for sub in sketch_same_areas._uses(getattr(step, takes), sketch))


def same(step, sketch, seen=None):
    """True when `step` as it is now was built from just the areas of `sketch` it takes now. `seen`: a dict to keep
    what was read of the sketch in, for the next step on it."""
    seen = {} if seen is None else seen
    takes, noted = sketch_same_areas.areas(step, sketch), _find(step, sketch)
    if not takes or noted is None or noted[1] is None or sketch.Document.Name in _missed:
        return False
    _shape, subs, (shape, place, curves) = noted
    if place.toMatrix().A != sketch.Placement.toMatrix().A:
        return False
    if "now" not in seen:
        seen["now"], seen["curves"] = sketch_same_areas.Areas(sketch), _curves_of(sketch)
    if id(shape) not in seen:
        kept = curves and all(sketch_same_areas.curves_kept(a, b) for a, b in zip(curves, seen["curves"]))
        seen[id(shape)] = sketch_same_areas.Areas(SimpleNamespace(InternalShape=shape)), bool(kept)
    before, kept = seen[id(shape)]
    return sketch_same_areas.same(before, subs, seen["now"], takes, rounded=kept)
