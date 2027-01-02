# SPDX-License-Identifier: LGPL-2.1-or-later
"""Is a sketch's area still the one a step was made from?

A line drawn beside the areas an Extrude uses changes the sketch, not the Extrude; FreeCAD builds it again
all the same, and every step after it. sketch_put_back asks here, for each step made from an open sketch.

A step counts only when it takes nothing from the sketch but closed areas (and the sketch's own axes, which
stand where the sketch stands): an Extrude (not a thin one: it is made of curves), a Cut, a Revolve, and the
hidden copy that takes an area into another body. One that takes the whole sketch, an edge of it, a value of
one of its dimensions, or uses it in any other way does not, nor does anything else made from a sketch.

An area is the same when its face, edges and corners have the names they had (later steps find their edges
and faces by names made from these), and every corner and curve is the same to the last digit: a difference
allowed here would add up over many changes. Only where every curve that was in the sketch before is still
exactly what it was (curves_kept) may the last digits differ: the areas of a design read from its file were
worked out by another computer, or were written with fewer digits, and they are the same areas. That cannot
add up: it is the sketch's own curves that are compared to the last digit then. Not compared: how FreeCAD writes the
area down, which changes with every line drawn elsewhere (the origin of its plane, the order of its edges).

The areas Fission 180 makes itself where FreeCAD makes none, or leaves one out (sketch_area_fill), have no names. What
is made from such an area is named by the numbers its edges and corners have in the whole of the areas ("Edge7"), so
a number takes the place of a name that is not there. A sketch with a line through a circle had every step on it
built at each Finish Sketch.

No Qt."""

import re

# What a step takes its areas with
PROFILE = {
    "PartDesign::Pad": "Profile",
    "PartDesign::Pocket": "Profile",
    "PartDesign::Revolution": "Profile",
    "PartDesign::Groove": "Profile",
    "PartDesign::SubShapeBinder": "Support",
}
AXES = ("H_Axis", "V_Axis", "N_Axis")
AREA = re.compile(r"InternalFace(\d+)$")
# A corner as FreeCAD names it: "#4:1;:Hf9b,V" the first time the sketch is computed with it, "#4;:Hf9b,V" ever
# after. #4 is the whole text "g1v1;SKT" and the number a slip of FreeCAD's (StringHasher::getID); compared, it had
# every step built again at the first change of a sketch. Of a line, "#b:4", it is the line's own number (#b is only
# "g;SKT"), so it is left out for corners only, and only where the text itself ends in a number.
CORNER = re.compile(r"#([0-9a-f]+):[0-9a-f]+(;:H[^;]*)$")


def _uses(value, sketch):
    """The sub-elements of `sketch` a link names: [] for none, [""] for all of it."""
    if value is sketch:
        return [""]
    if isinstance(value, tuple) and len(value) == 2 and hasattr(value[0], "TypeId"):
        subs = [value[1]] if isinstance(value[1], str) else list(value[1] or ())
        return (subs or [""]) if value[0] is sketch else []
    if isinstance(value, (list, tuple)):
        return [sub for one in value for sub in _uses(one, sketch)]
    return []


def profile(step):
    """The property `step` takes its areas with, None for one that is not known here."""
    if getattr(step, "Fission180Type", "") == "Extrude" and not getattr(step, "Thin", True):
        return "Profiles"
    return PROFILE.get(step.TypeId)


def areas(step, sketch):
    """The areas of `sketch` that `step` is made from, None when it takes anything else from it."""
    takes = profile(step)
    if takes is None:
        return None
    for _prop, formula in step.ExpressionEngine:
        if "Constraints" in formula or sketch.Name in formula or sketch.Label in formula:
            return None
    found = None
    for prop in step.PropertiesList:
        if "Link" not in step.getTypeIdOfProperty(prop):
            continue
        subs = _uses(getattr(step, prop), sketch)
        if prop == takes and subs and all(AREA.match(sub) for sub in subs):
            found = tuple(subs)
        elif subs and not (prop == "ReferenceAxis" and all(sub in AXES for sub in subs)):
            return None
    return found


class Areas:
    """The areas of a sketch's InternalShape as it is now."""

    def __init__(self, sketch):
        self.shape = sketch.InternalShape
        self._names = None
        self._made = {}

    def _name(self, kind, element):
        if self._names is None:
            self._names = {}
            for of, all_ in (("Edge", self.shape.Edges), ("Vertex", self.shape.Vertexes)):
                for i, one in enumerate(all_, 1):
                    self._names.setdefault((of, one.hashCode()), []).append((one, "%s%d" % (of, i)))
        for one, indexed in self._names.get((kind, element.hashCode()), ()):
            if one.isSame(element):
                name = self.shape.getElementMappedName(indexed)
                return self._corner(name) if name and kind == "Vertex" else name or indexed
        raise ValueError("no name for %s" % kind)  # no-tr (only code sees it)

    def _corner(self, name):
        found = CORNER.match(name)
        if found is None:
            return name
        text = self.shape.Hasher.getID(int(found.group(1), 16)).Data
        return "#%s%s" % found.groups() if text.split(";")[0][-1:].isdigit() else name

    def of(self, sub):
        """What one area is made of, with names, and where all of it lies."""
        if sub not in self._made:
            self._made[sub] = self._read("Face%s" % AREA.match(sub).group(1))
        return self._made[sub]

    def _read(self, indexed):
        face = self.shape.getElement(indexed)
        name = self.shape.getElementMappedName(indexed)
        plane = face.Surface
        if plane.TypeId != "Part::GeomPlane":
            raise ValueError("a flat area is expected")  # no-tr
        up = plane.Axis if face.Orientation == "Forward" else plane.Axis.negative()
        outline = face.OuterWire
        edges = []
        for wire in face.Wires:
            for edge in wire.Edges:
                corners = edge.Vertexes
                names = (self._name("Edge", edge),) + tuple(self._name("Vertex", v) for v in corners)
                curve = edge.Curve
                drawn = "" if curve.TypeId == "Part::GeomLine" else curve.Content
                places = tuple(tuple(v.Point) for v in corners) + (tuple(edge.ParameterRange), edge.Length)
                edges.append((names, wire.isSame(outline), curve.TypeId, drawn, places))
        return name or indexed, len(face.Wires), tuple(up), sorted(edges)


_CURVE = re.compile(rb"<Geometry\s.*?</Geometry>", re.S)
_ID = re.compile(rb'<GeoExtension type="Sketcher::SketchGeometryExtension"[^>]*? id="(-?\d+)"')


def _curves(content):
    """{number of a curve: its saved form}, None where two have the same number or one has none."""
    from .sketch_ui import _DRAWN

    curves = _CURVE.findall(content)
    numbers = {found.group(1): _DRAWN.sub(b"", one) for one in curves for found in [_ID.search(one)] if found}
    return numbers if len(numbers) == len(curves) else None


def curves_kept(before, now):
    """True when every curve in both saved forms of a sketch's Geometry (or ExternalGeo) is exactly the same in
    them: curves were drawn or deleted, none was changed."""
    was, are = _curves(before), _curves(now)
    return was is not None and are is not None and all(are[one] == was[one] for one in was.keys() & are.keys())


def _nearly(a, b):
    """The same names, and the same numbers but for rounding (sketch_ui._rounded: 1e-9 mm)."""
    from .sketch_ui import _rounded, _same_but_noise

    if isinstance(a, float):
        return _rounded(a, b)
    if isinstance(a, (tuple, list)):
        return len(a) == len(b) and all(_nearly(x, y) for x, y in zip(a, b))
    # (a curve that is no line comes as its saved form, "<Circle CenterX=...")
    return a == b or (isinstance(a, str) and "<" in a and _same_but_noise(a.encode(), b.encode()))


def same(before, subs_before, now, subs_now, rounded=False):
    """True when each area of `subs_now` in `now` is the one of `subs_before` in `before` (two Areas).
    `rounded`: the last digits may differ (curves_kept)."""
    if not subs_before or not subs_now or len(subs_before) != len(subs_now):
        return False
    try:
        pairs = [(before.of(a), now.of(b)) for a, b in zip(subs_before, subs_now)]
        return all(a == b or (rounded and _nearly(a, b)) for a, b in pairs)
    except Exception:
        return False  # (an area that is gone, one without names: the step is computed)
