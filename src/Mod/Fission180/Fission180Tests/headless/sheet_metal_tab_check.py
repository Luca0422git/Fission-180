# SPDX-License-Identifier: LGPL-2.1-or-later
"""The SHEET METAL tab used as a person builds, in real FreeCAD without a window
(Fission180Tests/unit/test_sheet_metal_tab_freecad.py runs it): every case builds its part with
the AI tools (the dialogs' own code) and compares it with sizes worked out here by hand, for
sheet 1 mm thick, bend radius 1 mm, K factor 0.44. FISSION180_SM_TAB_CASES runs some cases only.

Prints "sm tab OK|BAD <what>" and "sm tab done <n>"."""

import json
import math
import os
import tempfile
import traceback

os.environ.setdefault("FISSION180_AI_NAMES", "off")

BOTTOM = {"type": "plane", "normal": [0, 0, -1], "at": {"axis": "z", "value": "min"}, "count": 1}
_state = {"n": 0, "run": None, "text": ""}


def _print(ok, what):
    _state["n"] += 1
    print("sm tab %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _near(what, got, want, tol=2e-3):
    ok = got is not None and abs(got - want) <= tol
    _print(ok, "%s: %s (by hand %.4f)" % (what, got if got is None else round(got, 4), want))


def _call(tool, **args):
    """The id the tool made (True without one), None when it refused."""
    from fission180.ai import headless
    from Fission180Tests.headless import runner

    answer = headless.call(tool, args, _state["run"].host)
    _state["text"] = answer["text"]
    return None if answer["is_error"] else (runner._ids_from(answer) or True)


def _data():
    return json.loads(_state["text"][_state["text"].find("{"):])


def _doc():
    import FreeCAD as App

    return App.ActiveDocument


def _shape():
    """The solid of the design's first body."""
    return [o for o in _doc().Objects if o.TypeId == "PartDesign::Body"][0].Shape


def _errors():
    _doc().recompute()
    return ["%s: %s" % (o.Label, o.getStatusString()) for o in _doc().Objects
            if "Invalid" in o.State]


def _sketch(*geometry, **where):
    return _call("create_sketch", plane=where.get("plane", "XY"),
                 offset=where.get("offset", 0), geometry=list(geometry))


def _sheet(*points):
    return _call("flange", kind="base", profile=_sketch({"polyline": [list(p) for p in points]}))


def _plate():
    return _sheet((0, 0), (100, 0), (100, 60), (0, 60))


def _edge(*points, **options):
    """An edge flange on the edges nearest to `points`."""
    return _call("flange", kind="edge", edges=[[float(v) for v in p] for p in points], **options)


def _flat(face=BOTTOM):
    """The flat pattern made anew: (short side, long side, area, bends)."""
    from fission180 import flatpattern

    for old in flatpattern.all_of(_doc()):
        _doc().removeObject(old.Name)
    if _call("flat_pattern", face=face) is None:
        return None
    data = _data()
    return tuple(sorted(data["flat_size_mm"])) + (len(data["bends"]),)


def _ring(angle=90.0):
    """The cross section of a bend: a ring from radius 1 to 2."""
    return math.radians(angle) / 2.0 * 3.0


def _allowance(angle=90.0):
    return math.radians(angle) * 1.44


# -- Corner Closure ------------------------------------------------------------------------------
def corner_closure_picks():
    """Which of the two long edges of a flange's end was picked changed the part: an inside edge
    gave a sliver and a third bend, or a corner that could not be laid flat."""

    def end_edges(axis, value):
        """The long edges of a wall's end, the one nearest the plate first."""
        found = []
        for edge in _shape().Edges:
            ends = [getattr(v.Point, axis) for v in edge.Vertexes]
            if edge.Length > 10 and edge.CenterOfMass.z > 4 and max(abs(p - value) for p in ends) < 1e-3:
                found.append(edge.CenterOfMass)
        other = "x" if axis == "y" else "y"
        return [list(c) for c in sorted(found, key=lambda c: getattr(c, other))]

    for angle in (90, 60):
        found = set()
        for one, two in ((0, 0), (1, 0), (0, 1), (1, 1)):
            _call("new_design")
            _sheet((0, 0), (100, 0), (100, 55), (95, 55), (95, 60), (0, 60))
            _edge((100, 20, 1), height=20, angle=angle)
            _edge((50, 60, 1), height=20, angle=angle)
            if not _call("corner_closure", dominant=end_edges("y", 55)[one],
                         submissive=end_edges("x", 95)[two], alignment="overlap", gap=0.5, overlap=1):
                found.add(_state["text"][:200])
                continue
            volume = round(_shape().Volume, 3)
            flat = _flat()
            found.add((volume, flat[2] if flat else _state["text"][:200]))
        _print(len(found) == 1 and min(found)[1] == 2,
               "%d degrees: one corner, whichever edges are picked: %s" % (angle, sorted(found, key=str)))
        if angle == 90 and len(found) == 1:
            # the plate, two bends, two walls 19 high: one to the outside of the corner, the
            # other a sheet and the gap shorter
            _near("...its volume", min(found)[0], 98 * 58 + _ring() * 156 + 19 * (60 + 100 - 1.5))


CASES = [corner_closure_picks]


def main():
    from Fission180Tests.headless import runner

    _state["run"] = runner.Run(tempfile.mkdtemp(prefix="sm_tab_"))
    only = [n for n in os.environ.get("FISSION180_SM_TAB_CASES", "").split(",") if n]
    for case in CASES:
        if only and case.__name__ not in only:
            continue
        try:
            _call("new_design")
            case()
        except Exception:
            _print(False, "%s raised: %s" % (case.__name__, traceback.format_exc()[-600:]))
    print("sm tab done %d" % _state["n"], flush=True)
