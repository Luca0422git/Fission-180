# SPDX-License-Identifier: LGPL-2.1-or-later
"""What was measured of a face, kept for that face through the steps after it (no Qt; needs FreeCAD's Part).

A hole in a finished form changes three of its 42 patches; all the others come out of the kernel as they went in, to
the last digit. But a body's Shape is copied by FreeCAD, so the copy's faces are other objects, and every step measured
all of them again: exact boxes, areas and volumes, seconds on a knob (2026-12-23). Here a face is known by its
geometry: the surface's own numbers, and for each edge round it, in order, the curve's, where on it it begins and ends and which way
it runs (`print_of`, half a millisecond). Tolerances are left out: a boolean widens those of edges far from the
cut, and no number kept here asks for them. Two faces with the same print are the same piece of the same surface at
the same place, to a billionth of a mm; anything else is another face and is measured anew. Kinds whose numbers are not
read here have no print, and nothing is kept of them.

    kept(face, what, work)  -> work(), or what it gave for this face before"""

import collections
import hashlib

import numpy as np

KEEP = 6000  # faces
_FACTS = collections.OrderedDict()  # print -> {what: value}, the newest last
_PRINTS = collections.OrderedDict()  # hash code -> [(face, print)]: the same object asked again
STATS = {"kept": 0, "new": 0}  # (tests)


def _numbers(rows):
    """To a billionth of a mm: a body's copy of its step's shape went through a placement, and is 2e-15 off."""
    return (np.round(np.array(rows, dtype=float), 9) + 0.0).tobytes()


def _points(rows):
    return _numbers([tuple(p) for p in rows])


def _surface(surface):
    kind = type(surface).__name__
    if kind == "BSplineSurface":
        numbers = [_points(p for row in surface.getPoles() for p in row)]
        numbers += [_numbers(x) for x in (
            surface.getUKnots(), surface.getVKnots(), surface.getUMultiplicities(), surface.getVMultiplicities(),
            (surface.UDegree, surface.VDegree, surface.isUPeriodic(), surface.isVPeriodic()))]  # fmt: skip
        if surface.isURational() or surface.isVRational():
            numbers.append(_numbers(surface.getWeights()))
        return [b"B", *numbers]
    if kind == "Plane":
        return [b"P", _points([surface.value(0, 0), surface.value(1, 0), surface.value(0, 1)])]
    if kind == "Cylinder":
        return [b"C", _points([surface.value(0, 0), surface.value(1.5, 0), surface.value(3, 0), surface.value(0, 1)]),
                _numbers(surface.Radius)]  # fmt: skip
    if kind == "Cone":
        return [b"K", _points([surface.value(0, 0), surface.value(1.5, 0), surface.value(3, 0), surface.value(0, 1)]),
                _numbers((surface.Radius, surface.SemiAngle))]  # fmt: skip
    if kind == "Sphere":
        return [b"S", _points([surface.Center, surface.value(0, 0), surface.value(1.5, 0), surface.value(0, 1)]),
                _numbers(surface.Radius)]  # fmt: skip
    if kind == "Toroid":
        return [b"T", _points([surface.Center, surface.value(0, 0), surface.value(1.5, 0), surface.value(0, 1)]),
                _numbers((surface.MajorRadius, surface.MinorRadius))]  # fmt: skip
    if kind == "OffsetSurface":
        return [b"O", _numbers(surface.OffsetValue), *_surface(surface.BasisSurface)]
    if kind == "SurfaceOfExtrusion":  # (the wall of a sketch's spline: FreeCAD keeps the curve and the way it went)
        curve = surface.BasisCurve
        return [b"E", _points([surface.Direction]), *_curve(curve, curve.FirstParameter, curve.LastParameter)]
    raise ValueError(kind)


def _curve(curve, first, last):
    kind = type(curve).__name__
    if kind == "BSplineCurve":
        numbers = [_points(curve.getPoles())]
        numbers += [_numbers(x) for x in (
            curve.getKnots(), curve.getMultiplicities(), (curve.Degree, curve.isPeriodic()))]  # fmt: skip
        if curve.isRational():
            numbers.append(_numbers(curve.getWeights()))
        return [b"b", *numbers]
    if kind in ("Line", "LineSegment"):
        return [b"l", _points([curve.value(first), curve.value(last)])]
    if kind in ("Circle", "Ellipse"):  # (three places and the ends of the stretch tell it)
        return [kind.encode(), _points(curve.value(t) for t in (0.0, 2.0, 4.0)), _numbers(
            (curve.MajorRadius, curve.MinorRadius) if kind == "Ellipse" else curve.Radius)]  # fmt: skip
    raise ValueError(kind)


def print_of(face):
    """The face's print, or None when it has a kind of surface or curve that is not read."""
    code = face.hashCode()
    for known, name in _PRINTS.get(code, ()):
        if known.isSame(face) and known.Orientation == face.Orientation:
            return name
    try:
        parts = [*_surface(face.Surface), face.Orientation.encode()]
        for wire in face.Wires:
            parts.append(b"wire")
            for edge in wire.Edges:
                parts.append(edge.Orientation.encode())
                first, last = edge.ParameterRange
                parts.append(_numbers((first, last, float(edge.Degenerated))))
                if not edge.Degenerated:
                    parts += _curve(edge.Curve, first, last)
                elif len(face.Wires) > 1 or len(wire.Edges) < 2:
                    raise ValueError("a point for an edge")  # no-tr
        digest = hashlib.blake2b(digest_size=20)
        for part in parts:
            digest.update(b"%d:" % len(part))
            digest.update(part)
        name = digest.digest()
    except Exception:
        name = None
    _PRINTS.setdefault(code, []).append((face, name))
    _PRINTS.move_to_end(code)
    while len(_PRINTS) > KEEP:
        _PRINTS.popitem(last=False)
    return name


def kept(face, what, work):
    """work(), or what it gave before for a face with these numbers. (Shared: do not change it.)"""
    name = print_of(face)
    if name is None:
        return work()
    facts = _FACTS.get(name)
    if facts is None:
        facts = _FACTS[name] = {}
        while len(_FACTS) > KEEP:
            _FACTS.popitem(last=False)
    else:
        _FACTS.move_to_end(name)
    if what in facts:
        STATS["kept"] += 1
        return facts[what]
    STATS["new"] += 1
    value = facts[what] = work()
    return value


def put(face, what, value):
    """Keep a value found on the way."""
    name = print_of(face)
    if name is not None:
        _FACTS.setdefault(name, {})[what] = value


def known(face, what):
    """What is kept of the face under this name, or None."""
    name = print_of(face)
    return _FACTS.get(name, {}).get(what) if name is not None else None


def forget():
    _FACTS.clear()
    _PRINTS.clear()
