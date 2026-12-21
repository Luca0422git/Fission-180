# SPDX-License-Identifier: LGPL-2.1-or-later
"""The countersink / counterbore of a tapped hole after a design is saved and opened again
(fission180/hole_heads.py), in real FreeCAD without a window: run by
Fission180Tests/unit/test_hole_heads_freecad.py.

FreeCAD 1.1.4 opened a 1/4-20 tapped hole with a 6.35 mm countersink of 90 degrees as 12.07 mm
of 82 degrees, and the next recompute cut that into the part (found 2026-12-21). Each design is
saved, opened, one property of the hole touched, recomputed: the part must be the one saved.

Prints "hole heads OK|BAD <what>" per check, "hole heads done <n>"."""

import os
import shutil
import tempfile

import FreeCAD as App
import Part

V = App.Vector
_checks = {"n": 0}
QUARTER = {
    "standard": "ansi",
    "size": "1/4",
    "designation": "1/4-20 UNC",
    "thread_class": "2B",
    "tap_type": "tapped",
}
M8 = {"size": "8", "designation": "M8x1.25", "tap_type": "tapped"}


def _print(ok, what):
    _checks["n"] += 1
    print("hole heads %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _sink(diameter, angle=90.0):
    return {"hole_type": "countersink", "csink_diameter": diameter, "csink_angle": angle}


def _bore(diameter, depth):
    return {"hole_type": "counterbore", "cbore_diameter": diameter, "cbore_depth": depth}


CASES = [
    ("1/4-20, countersink 6.35", dict(QUARTER, **_sink(6.35)), True),
    ("1/4-20, countersink 6.35, modeled", dict(QUARTER, modeled=True, **_sink(6.35)), True),
    ("1/4-20, countersink 5.5 of 60", dict(QUARTER, **_sink(5.5, 60.0)), True),
    ("1/4-20, counterbore 6.3 x 2", dict(QUARTER, **_bore(6.3, 2.0)), True),
    ("M8, countersink 8", dict(M8, **_sink(8.0)), True),
    ("M8, countersink 11 (FreeCAD keeps it)", dict(M8, **_sink(11.0)), False),
    ("M8, no head", dict(M8), False),
    ("6 mm, countersink 6.2", dict(diameter=6.0, **_sink(6.2)), False),
]


def _made(options, place=None):
    from fission180 import hole

    doc = App.newDocument("HoleHeads")
    part = doc.addObject("Part::Feature", "Block")
    part.Shape = Part.makeBox(30, 30, 20)
    body = doc.addObject("PartDesign::Body", "Body")
    if place is not None:
        body.Placement = place
    body.BaseFeature = part
    doc.recompute()
    faces = body.Tip.Shape.Faces
    top = [i for i, f in enumerate(faces, 1) if abs(f.CenterOfMass.z - 20) < 1e-6][0]
    at = body.Placement.multVec(V(15, 15, 20))
    made = hole.make_single(body, body.Tip, "Face%d" % top, at, dict(options, depth=12.0))
    doc.recompute()
    return doc, made


def _head(hole):
    names = ("HoleCutDiameter", "HoleCutCountersinkAngle", "HoleCutDepth")
    return [round(getattr(hole, name).Value, 5) for name in names]


def _opened(doc, name, folder):
    path = os.path.join(folder, "design.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    return doc, doc.getObject(name)


def case_saved(folder):
    place = App.Placement(V(7, -3, 11), App.Rotation(V(1, 2, 3), 40))
    for title, options, changed in CASES:
        for where in (None, place) if changed else (None,):
            doc, made = _made(options, where)
            head, volume = _head(made), made.Shape.Volume
            doc, made = _opened(doc, made.Name, folder)
            named = "%s%s" % (title, "" if where is None else ", the body moved and turned")
            _print(_head(made) == head, "%s: opened as saved %s %s" % (named, _head(made), head))
            _print("Touched" not in made.State, "%s: nothing to compute" % named)
            made.touch()
            doc.recompute()
            same = abs(made.Shape.Volume - volume) < 1e-6 * volume
            _print(same, "%s: the same part after a recompute" % named)
            App.closeDocument(doc.Name)


def case_changed_by_hand(folder):
    """A head changed after the opening, before any recompute, is the person's."""
    doc, made = _made(CASES[0][1])
    doc, made = _opened(doc, made.Name, folder)
    made.HoleCutDiameter = 9.0
    doc.recompute()
    wide = made.AddSubShape.BoundBox.XLength
    _print(abs(wide - 9.0) < 1e-6, "changed to 9 mm after the opening: cut 9 mm (%.3f)" % wide)
    made.HoleCutDiameter = 10.0
    doc.recompute()
    wide = made.AddSubShape.BoundBox.XLength
    _print(abs(wide - 10.0) < 1e-6, "and to 10 mm later: cut 10 mm (%.3f)" % wide)
    App.closeDocument(doc.Name)


def main():
    from fission180 import hole_heads

    hole_heads.install()
    folder = tempfile.mkdtemp(prefix="f180-heads-")
    try:
        for case in (case_saved, case_changed_by_hand):
            try:
                case(folder)
            except Exception as exc:
                _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    print("hole heads done %d" % _checks["n"], flush=True)
