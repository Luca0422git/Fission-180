# SPDX-License-Identifier: LGPL-2.1-or-later
"""A copied step that is made from the same as its original keeps the shape it was copied with. No Qt.

FreeCAD copies a step's shape without the names of its faces and edges, so every step of a component pasted
as new was computed again for its names alone: the same cuts and rounds with the same result, half a minute for
a big component. Fission 180's FreeCAD can write the original's names on a copy, with the copies' numbers in them
(Part.copyElementNames, core patch 53). The copy is then what it would be after its design was saved and opened,
and an opened design is not computed either. On a FreeCAD without it everything is computed as before.

Computed as before too, with all that stands on it: a step whose names could not be written, one whose original
waits to be computed or is in error, and kinds that are not in the lists below.

A face or a sketch area taken as the profile of an Extrude is a step of its own, a copy of that face (BINDERS). It notes
where its component stands as it is computed, so it is computed, by itself; when that gives the shape and the names it
was copied with, what stands on it keeps its shape as well (follow)."""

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
BINDERS = ("PartDesign::SubShapeBinder", "PartDesign::ShapeBinder")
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


def _judged(pairs, named, computed=None):
    """{name of a copy: whether what it has is what computing it gives}. `pairs`: what is used before what uses it.
    computed(original, copy): asked for a binder, when all else about it is right."""
    first_of = {copy.Name: first for first, copy in pairs}
    known = {}
    for first, copy in pairs:
        known[copy.Name] = (
            copy.Name in named
            and (_known_kind(copy) or (computed is not None and copy.TypeId in BINDERS))
            and not WAITS & set(first.State)
            and first.isValid()
            and all(_as_there(used, first, first_of, known) for used in copy.OutList)
            and (_known_kind(copy) or computed(first, copy))
        )
    return known


def _as_there(used, first, first_of, known):
    """What a copy uses is what its original uses."""
    if used.Name in first_of:
        return known.get(used.Name, False)
    return used.Document is first.Document and not WAITS & set(used.State)


def _sizes(shape):
    """Where its corners, edges and faces are, and how big."""
    for one in shape.Vertexes:
        yield one.Point, 0.0
    for one in shape.Edges:
        yield one.CenterOfMass, one.Length
    for one in shape.Faces:
        yield one.CenterOfMass, one.Area


def _finds(shape, names):
    """Every name in `names` {name: element} is that element's in `shape`. (A corner may have two names: the list
    of them holds only one, and not always the same one, but both are found.)"""
    return names == shape.ElementMap or all(shape.getElementName(name) == what for name, what in names.items())


def _as_first(first, copy):
    """Computes the binder `copy`. True when it then has the shape of its original, which is what the steps that stand
    on it were copied with (FreeCAD brings a binder up to date as it copies it), and the names it was given."""
    from . import timeline_ops

    names, before = copy.Shape.ElementMap, first.Shape
    if not timeline_ops._computed_again(copy) or not copy.isValid():
        return False
    after = copy.Shape
    if any(len(getattr(before, kind)) != len(getattr(after, kind)) for kind in ("Vertexes", "Edges", "Faces")):
        return False
    return _finds(after, names) and all(
        a.isEqual(b, 1e-9) and abs(m - n) <= 1e-9 * max(1.0, m)
        for (a, m), (b, n) in zip(_sizes(before), _sizes(after))
    )


def _mark(pairs, known, already=()):
    """Those that need no computing count as computed (`already`: said before; one that was changed since is computed).
    Returns the names of all of them."""
    kept = {name for name, right in known.items() if right}
    for _first, copy in pairs:
        if copy.Name in kept and copy.Name not in already:
            copy.purgeTouched()
    STATE["kept"], STATE["computed"] = len(kept), len(pairs) - len(kept)
    return kept


def keep(pairs):
    """`pairs`: every (original, its copy) that were copied together, what is used before what uses it. Those
    that need no computing count as computed after it. Returns what follow asks for: the names of all that have the
    names of their originals' faces and edges, and of those that count as computed."""
    named = _names(pairs) if pairs else set()
    return named, _mark(pairs, _judged(pairs, named) if pairs else {})


def follow(pairs, named, kept):
    """The same for what stands on a binder, once the copy is in its place (just before it would be computed).
    `named`, `kept`: what keep returned."""
    if any(copy.Name in named and copy.TypeId in BINDERS for _first, copy in pairs):
        _mark(pairs, _judged(pairs, named, _as_first), kept)
