# SPDX-License-Identifier: LGPL-2.1-or-later
"""A body taken over from another design (Derive, a linked component): its faces, edges and corners are
called after what made them there, so that what is built on them here stays on them.

FreeCAD writes the names of a shape's elements in codes of its own design ("#16e:4"), and hands the
codes over with the shape. In this design they are other names, or none: a pick on a taken-over face
was told by a curve of some sketch here, and after the other design was changed FreeCAD followed it
to any face that had got the code. A pin jumped from the top of its hole to the bottom, silently
(2026-12-23). So the shape gets names of its own (put): a face is called after what drew it in the
other design (lineage.origin there), an edge after the two faces it lies between, a corner after the
faces that meet in it. What two elements would share is no name; those go by number, and picks.py
looks after them by place. No GUI code."""

import collections
import hashlib
import re
import time

from . import bodies, log

MADE_BY = "Fission180MadeBy"  # on the solid taken over: the origin of each of its faces over there
FACE, EDGE, CORNER = "tF", "tE", "tV"  # what the names begin with
SECONDS = 5.0  # at most, to read one body's faces; those left have no name
KEPT = 60  # bodies whose origins are remembered
_ORIGINS = []  # [(shape, [origin of each face])] of the bodies read, the newest last


def is_one(obj):
    return MADE_BY in obj.PropertiesList


def origins(body):
    """[origin of each face of `body` in its design] with the design they are of: the same names in
    another file are not the same sketches. [] when they cannot be told. Never raises."""
    from . import lineage

    try:
        owner, shape = body.Tip, body.Shape
        for kept, found in _ORIGINS:
            if kept.isEqual(shape):
                return list(found)
        count = shape.countElement("Face")
        if owner is None or owner.Shape.countElement("Face") != count:
            return []
        design = body.Document.Uid[:8]
        found = [
            "|".join("%s:%s" % (design, one) for one in lineage.either(made))
            for made in lineage.all_of(owner, time.monotonic() + SECONDS)
        ]
        _ORIGINS.append((shape, found))
        del _ORIGINS[:-KEPT]
        return list(found)
    except Exception as exc:
        log("%s: what made its faces is not known: %s" % (getattr(body, "Label", "?"), exc))
        return []


def put(holder, shape, made):
    """`shape` as the shape of `holder`, its elements called after `made` (origins)."""
    made = list(made or ())
    bodies.add_prop(
        holder, "App::PropertyStringList", MADE_BY, "Linked", "What made its faces", True  # no-tr
    )
    shape = _nameless(shape)
    try:
        names = {} if shape.isNull() else _names(shape, made)
        if names:
            shape.ElementMap = names
    except Exception as exc:  # (they go by number then, as those of an imported file)
        log("%s: its faces have no names: %s" % (holder.Label, exc))
    if getattr(holder, MADE_BY) != made:
        setattr(holder, MADE_BY, made)
    holder.Shape = shape


def knows(shape, name):
    """True when element `name` is called after what made it in the other design: FreeCAD follows it
    to that very element, whatever stands where it was."""
    text = shape.getElementMappedName(name)
    return isinstance(text, str) and text.startswith((FACE, EDGE, CORNER))


def origin(doc, steps, name):
    """The origin of the face that was called `name` when it was taken over (lineage.origin)."""
    from . import lineage

    tags = {tag for tag, _did, _kind in steps[-2:] if tag}  # (the first may be without one)
    holder = next((o for o in doc.Objects if o.ID in tags and is_one(o)), None)
    if holder is None:
        return ""
    text = next((text for text in getattr(holder, MADE_BY) if text and _is_called(name, text)), "")
    return "|".join("%s:%s" % (holder.Name, one) for one in lineage.either(text))


def extruded_way(doc, name):
    """1 or -1, the way the extrude of a sketch in the other design goes ("Holder:design:Sketch1"), told by the
    way its flat ends look here; 0 when they do not tell it."""
    from . import lineage

    holder, _colon, there = name.partition(":")
    holder = doc.getObject(holder)
    ways = set()
    for i, text in enumerate(getattr(holder, MADE_BY, None) or ()):
        ends = [one for one in lineage.either(text) if lineage.an_end(one) and lineage.sketch(one) == there]
        if not ends or i >= len(holder.Shape.Faces):
            continue
        face = holder.Shape.Faces[i]
        if face.Surface.TypeId != "Part::GeomPlane":
            return 0
        out = face.normalAt(*face.ParameterRange[::2])
        side = next((1 if value > 0 else -1 for value in out if abs(value) > 1e-6), 0)
        for one in ends:  # (an extrude's start looks back)
            ways.add(side if one.partition("/")[2].startswith("FAC/G0XTR") else -side)
    return ways.pop() if len(ways) == 1 else 0


def _nameless(shape):
    """A copy without FreeCAD's names (ElementMap = {} leaves every element an empty one)."""
    import Part

    if shape.isNull():
        return shape
    if shape.ShapeType == "Solid":
        return Part.Solid(shape)
    solids = shape.Solids
    if solids and sum(len(one.Faces) for one in solids) == len(shape.Faces):
        return Part.Compound([Part.Solid(one) for one in solids])
    bare = Part.Shape()  # (a surface body: written out and read again, as from a file)
    bare.importBrepFromString(shape.exportBrepToString())
    return bare


def _call(kind, text):
    """The name of an element. FreeCAD takes the digits a name ends with for a number and keeps them apart: of
    "tFd3943497681862" it had another number afterwards, and of "...a07" a 7. What had made that face was not
    known any more (one design in a hundred or so, by the id it had got): a sketch whose face was gone went on
    to the face beside it without a word (2027-01-02). Such a name ends with a letter."""
    name = _called(kind, text)
    return name + "h" if _MIXED_UP.search(name) else name


_MIXED_UP = re.compile(r"(?<!\d)(0\d+|\d{10,})$")


def _called(kind, text):
    return kind + hashlib.sha1(text.encode()).hexdigest()[:14]


def _is_called(name, text):
    """True when the face `text` is called `name`, now or by a Fission 180 before 0.1.0-beta.9."""
    if name == _call(FACE, text):
        return True
    was = _called(FACE, text)
    return name in (was, re.sub(r"(?<!\d)0+(?=\d+$)", "", was))


def _names(shape, made):
    """{name: element} of the elements that can be told apart."""
    faces = shape.Faces
    if len(made) != len(faces):
        return {}
    often = collections.Counter(made)
    known = [text if often[text] == 1 else "" for text in made]
    names = {_call(FACE, text): "Face%d" % i for i, text in enumerate(known, 1) if text}
    for kind, parts, letter in (("Edge", "Edges", EDGE), ("Vertex", "Vertexes", CORNER)):
        beside = {}  # an element -> the faces around it
        for i, face in enumerate(faces):
            for part in getattr(face, parts):
                beside.setdefault(part.hashCode(), []).append((part, i))
        called = {}
        for number, one in enumerate(getattr(shape, parts), 1):
            around = {i for part, i in beside.get(one.hashCode(), ()) if part.isSame(one)}
            if around and all(known[i] for i in around):
                text = "&".join(sorted(known[i] for i in around))
                called.setdefault(_call(letter, text), []).append("%s%d" % (kind, number))
        names.update({name: found[0] for name, found in called.items() if len(found) == 1})
    return names
