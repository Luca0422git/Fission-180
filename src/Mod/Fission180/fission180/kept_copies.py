# SPDX-License-Identifier: LGPL-2.1-or-later
"""A copied step that is made from the same as its original keeps the shape it was copied with. No Qt.

FreeCAD copies a step's shape without the names of its faces and edges, so every step of a component pasted
as new was computed again for its names alone: the same cuts and rounds with the same result, half a minute for
a big component. Fission 180's FreeCAD can write the original's names on a copy, with the copies' numbers in them
(Part.copyElementNames, core patch 53). The copy is then what it would be after its design was saved and opened,
and an opened design is not computed either. On a FreeCAD without it everything is computed as before.

Computed as before too, with all that stands on it: a step whose names could not be written, one whose original
waits to be computed or is in error, and kinds that are not in the lists below."""

from . import log

WAITS = {"Touched", "Invalid", "Error"}
#: what works its shape out from its own values and what it is linked to
KINDS = (
    "PartDesign::Feature",
    "PartDesign::Body",
    "Sketcher::SketchObject",
    "App::Part",
    "App::Origin",
    "App::OriginFeature",
    "App::DatumElement",
    "App::VarSet",
    "Part::Datum",
    "Part::Part2DObject",
)
#: ... Fission 180's own of them that FreeCAD knows as no more than an object with a shape: a moved copy of a
#: body, a pattern of bodies and its copies
PROXIES = ("CopyFeature", "BodyPatternFeature", "BodyCopyFeature")
SOLID = "Part::Feature"  # (exactly this: an imported solid, nothing computes it)
STATE = {"kept": 0, "computed": 0}  # (tests)


def _has_shape(obj):
    return "Shape" in obj.PropertiesList and not obj.Shape.isNull()


def _names(pairs):
    """The names of the copies that have all names of their originals now (what has no shape needs none)."""
    try:
        import Part

        write = getattr(Part, "copyElementNames", None)
        if write is None:
            return set()
        done = write(list(pairs))
    except Exception as exc:
        log("a copy is computed anew: %s" % exc)
        return set()
    return {copy.Name for (first, copy), ok in zip(pairs, done) if ok or not _has_shape(first)}


def _known_kind(obj):
    if obj.TypeId == SOLID or any(obj.isDerivedFrom(kind) for kind in KINDS):
        return True
    return type(getattr(obj, "Proxy", None)).__name__ in PROXIES


def _judged(pairs, named):
    """{name of a copy: whether what it has is what computing it gives}. `pairs`: what is used before what uses it."""
    first_of = {copy.Name: first for first, copy in pairs}
    known = {}
    for first, copy in pairs:
        known[copy.Name] = (
            copy.Name in named
            and _known_kind(copy)
            and not WAITS & set(first.State)
            and first.isValid()
            and all(_as_there(used, first, first_of, known) for used in copy.OutList)
        )
    return known


def _as_there(used, first, first_of, known):
    """What a copy uses is what its original uses."""
    if used.Name in first_of:
        return known.get(used.Name, False)
    return used.Document is first.Document and not WAITS & set(used.State)


def keep(pairs):
    """`pairs`: every (original, its copy) that were copied together, what is used before what uses it. Those
    that need no computing count as computed after it. Returns their names."""
    known = _judged(pairs, _names(pairs)) if pairs else {}
    kept = {name for name, right in known.items() if right}
    for _first, copy in pairs:
        if copy.Name in kept:
            copy.purgeTouched()
    STATE["kept"], STATE["computed"] = len(kept), len(pairs) - len(kept)
    return kept
