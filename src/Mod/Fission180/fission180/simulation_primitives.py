# SPDX-License-Identifier: LGPL-2.1-or-later
"""SIMPLIFY > Replace with Primitives: a study has a plain box, cylinder or sphere where the
design has a complicated body (or several: a bolt with its nut and washers). The design stays.

A replacement is kept in the study's Simplify item (simulation_simplify): the bodies are among
its References with "" for an element, options["primitives"] has for each replacement
{"bodies": [names], "shape": "box" | "cylinder" | "sphere", "axis": "auto" | "x" | "y" | "z",
"size": [mm or None]}. None: as big as it takes to hold the bodies, worked out again when the
design changes. The first body stands for them all in the study: the primitive has its study
material; the others leave the study."""

import math

from . import shape_id
from . import simulation_primitives_core as pcore
from .i18n import tr

SHAPES = (("box", tr("Box")), ("cylinder", tr("Cylinder")), ("sphere", tr("Sphere")))
AXES = (("auto", tr("Best fit")), ("x", "X"), ("y", "Y"), ("z", "Z"))
SIZES = {
    "box": (tr("Length (X)"), tr("Width (Y)"), tr("Height (Z)")),
    "cylinder": (tr("Diameter"), tr("Height")),
    "sphere": (tr("Diameter"),),
}
MIN_SIZE = 1e-3  # mm
_FITS = {}  # {key: fit} the last ones


def clean(rows):
    """The replacements of an item's options, whatever was typed into them."""
    out = []
    for row in rows or []:
        shape = row.get("shape")
        names = [str(n) for n in row.get("bodies") or []]
        if shape not in SIZES or not names:
            continue
        sizes = list(row.get("size") or [])[: len(SIZES[shape])]
        sizes += [None] * (len(SIZES[shape]) - len(sizes))
        sizes = [float(s) if s else None for s in sizes]
        axis = row.get("axis") if row.get("axis") in dict(AXES) else "auto"
        out.append({"bodies": names, "shape": shape, "axis": axis, "size": sizes})
    return out


def _axes(shapes, wanted):
    named = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}
    if wanted in named:
        return [named[wanted]]
    out = [named["z"], named["x"], named["y"]]
    turned = []
    for shape in shapes:  # (a bolt that stands at an angle)
        for face in shape.Faces:
            axis = getattr(face.Surface, "Axis", None)
            if axis is not None and "Cylinder" in face.Surface.TypeId:
                turned.append((face.Area, (axis.x, axis.y, axis.z)))
    for _area, axis in sorted(turned, reverse=True)[:6]:
        if all(abs(sum(a * b for a, b in zip(axis, o))) < 1 - 1e-9 for o in out):
            out.append(axis)
    return out


def fit(shapes, kind, axis="auto"):
    """The smallest primitive that holds `shapes` (design coordinates): {"shape", "center",
    "axis", "size"}. A box stands along X, Y, Z."""
    key = (tuple(shape_id.of(s) for s in shapes), kind, axis)
    box = shapes[0].BoundBox
    for shape in shapes[1:]:
        box.add(shape.BoundBox)
    key += (tuple(round(v, 6) for v in (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)),)
    if key in _FITS:
        return _FITS[key]
    if kind == "box":
        lows, highs = [math.inf] * 3, [-math.inf] * 3
        for shape in shapes:
            one = shape.optimalBoundingBox(False)  # (BoundBox is a little too big on curves)
            for i, (low, high) in enumerate(
                ((one.XMin, one.XMax), (one.YMin, one.YMax), (one.ZMin, one.ZMax))
            ):
                lows[i], highs[i] = min(lows[i], low), max(highs[i], high)
        found = {
            "center": [(a + b) / 2.0 for a, b in zip(lows, highs)],
            "axis": [0.0, 0.0, 1.0],
            "size": [b - a for a, b in zip(lows, highs)],
        }
    else:
        tol = max(box.DiagonalLength * 2e-4, 1e-3)
        points = [(p.x, p.y, p.z) for s in shapes for p in s.tessellate(tol)[0]]
        if kind == "cylinder":
            found = pcore.cylinder(points, _axes(shapes, axis))
        else:
            found = pcore.sphere(points)
    found["shape"] = kind
    if len(_FITS) >= 16:
        _FITS.pop(next(iter(_FITS)))
    _FITS[key] = found
    return found


def make(spec):
    """The solid of a fit() (its size maybe typed over): about its centre."""
    import FreeCAD as App
    import Part

    center = App.Vector(*spec["center"])
    size = spec["size"]
    if spec["shape"] == "box":
        return Part.makeBox(*size, center - App.Vector(*size) * 0.5)
    if spec["shape"] == "sphere":
        return Part.makeSphere(size[0] / 2.0, center)
    axis = App.Vector(*spec["axis"]).normalize()
    return Part.makeCylinder(size[0] / 2.0, size[1], center - axis * (size[1] / 2.0), axis)


def solid(shapes, row):
    """The primitive of a replacement: fitted, with the sizes that were typed."""
    found = fit(shapes, row["shape"], row["axis"])
    size = [typed or fitted for typed, fitted in zip(row["size"], found["size"])]
    return make(dict(found, size=size))


def describe(labels, row):
    first = labels[0] if labels else "?"
    more = len(labels) - 1
    if row["shape"] == "box":
        return tr("{body} as a box", body=first) if more < 1 else tr("{body} and {count} more as a box", body=first, count=more)
    if row["shape"] == "cylinder":
        return (
            tr("{body} as a cylinder", body=first)
            if more < 1
            else tr("{body} and {count} more as a cylinder", body=first, count=more)
        )
    return (
        tr("{body} as a sphere", body=first)
        if more < 1
        else tr("{body} and {count} more as a sphere", body=first, count=more)
    )
