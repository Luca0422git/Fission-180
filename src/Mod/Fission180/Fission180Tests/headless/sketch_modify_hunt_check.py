# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the sketch MODIFY bug hunt found (2026-12-21), each case the steps that showed it, in
real FreeCAD without a window; run by Fission180Tests/unit/test_sketch_modify_hunt_freecad.py.
The sketches are drawn through the AI tool layer (fission180/ai/headless.py: the SKETCH tab's
own code, as the AI apps call it). Prints "sketch modify hunt BAD <what>" for every failed check
and "sketch modify hunt done <n>" at the end.

1. Trim of the end of a line whose length another dimension's formula uses: the trim dropped
   the length (right: Fusion does too), the formula broke and the sketch went invalid ("Not
   done: sketch_trim left 'Sketch1' invalid: []"; in the window the trim was done and then
   taken back). Trim now refuses it with the reason, as Delete does, and a used dimension
   FreeCAD moves onto what is left keeps its name.
2. Break and Trim of a conic changed its shape (up to 0.9 mm: FreeCAD's solver changes the
   weights of a rational spline's pieces), cut it at one of its two crossings, cut a bit of
   0.0001 mm off where its own guide line touches its end, and left the whole conic's three
   control circles and two guide lines lying there.
"""

import FreeCAD as App
import Part
import Sketcher

_count = [0]
V = App.Vector


def _print(ok, what):
    _count[0] += 1
    print("sketch modify hunt %s %s" % ("ok" if ok else "BAD", what), flush=True)
    return ok


def _host():
    from fission180.ai import headless

    return headless.HeadlessHost(allow_overwrite=False)


def _call(host, tool, args):
    from fission180.ai import executor

    return executor.run(tool, args, host)


def _sketch(name="Sketch1"):
    return App.ActiveDocument.getObject(name)


def _flagged(sk):
    sk.solve()
    return [
        list(getattr(sk, name, []) or [])
        for name in ("RedundantConstraints", "ConflictingConstraints", "MalformedConstraints")
    ]


def _new_design(host, name):
    _call(host, "new_design", {"name": name})
    return _call(host, "create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40]}]})


def _close():
    App.closeDocument(App.ActiveDocument.Name)


def _shape(sk):
    """The sketch's curves, rounded: compared before and after a step that must change
    nothing."""
    out = []
    for g in sk.Geometry:
        row = [g.TypeId]
        for name in ("StartPoint", "EndPoint", "Center"):
            p = getattr(g, name, None)
            if p is not None:
                row += [round(p.x, 6), round(p.y, 6)]
        out.append(tuple(row))
    return out, len(sk.Constraints)


# -- 1: Trim and a dimension a formula uses ---------------------------------------------------
def _used_line(sk):
    """A vertical line across the rectangle, 60 long ("tall"), and a circle whose diameter is
    tall / 6."""
    g = sk.addGeometry(Part.LineSegment(V(30, -10, 0), V(30, 50, 0)))
    i = sk.addConstraint(Sketcher.Constraint("DistanceY", g, 1, g, 2, 60.0))
    sk.renameConstraint(i, "tall")
    c = sk.addGeometry(Part.Circle(V(80, 20, 0), V(0, 0, 1), 5))
    j = sk.addConstraint(Sketcher.Constraint("Diameter", c, 10.0))
    sk.renameConstraint(j, "dia")
    sk.setExpression(".Constraints.dia", ".Constraints.tall / 6")
    App.ActiveDocument.recompute()
    return g


def case_trim_used_dimension():
    host = _host()
    _new_design(host, "HuntTrimUsed")
    sk = _sketch()
    _used_line(sk)
    _print("Invalid" not in sk.State, "the sketch with a formula on tall is valid: %s" % sk.State)
    before = _shape(sk)
    r = _call(host, "sketch_trim", {"sketch": "Sketch1", "points": [[30, 45]]})
    _print(
        r["is_error"] and "tall is used by" in r["text"],
        "Trim of the line's end (its length tall is used by a formula) is refused with the "
        "reason: %s" % r["text"][:300],
    )
    sk = _sketch()
    _print(_shape(sk) == before, "nothing changed")
    _print("Invalid" not in sk.State, "the sketch is valid: %s" % sk.State)
    # the middle piece: FreeCAD keeps the length on the two pieces left (60 from end to end),
    # the formula still names it
    r = _call(host, "sketch_trim", {"sketch": "Sketch1", "points": [[30, 20]]})
    _print(not r["is_error"], "Trim of the line's middle piece is done: %s" % r["text"][:300])
    sk = _sketch()
    names = {c.Name: c.Value for c in sk.Constraints if c.Name}
    _print(
        names.get("tall") == 60.0 and abs(names.get("dia", 0) - 10.0) < 1e-9,
        "tall (60) and dia (tall / 6) are still there: %s" % names,
    )
    _print("Invalid" not in sk.State, "the sketch is valid: %s" % sk.State)
    _print(_flagged(sk) == [[], [], []], "nothing flagged: %s" % _flagged(sk))
    _close()


# -- 2: Break and Trim of a conic -------------------------------------------------------------
def _worst(sk, whole, parts):
    """How far the curves `parts` of the sketch are from curve `whole` (mm)."""
    edge = whole.toShape()
    out = 0.0
    for i in parts:
        g = sk.Geometry[i]
        for k in range(21):
            p = g.value(g.FirstParameter + (g.LastParameter - g.FirstParameter) * k / 20.0)
            out = max(out, edge.distToShape(Part.Vertex(p))[0])
    return out


def _splines(sk):
    return [i for i, g in enumerate(sk.Geometry) if g.TypeId == "Part::GeomBSplineCurve"]


def _loose_helpers(sk):
    """Construction circles and lines that belong to no curve."""
    helpers = {c.First for c in sk.Constraints if c.Type == "InternalAlignment"}
    return [i for i in range(len(sk.Geometry)) if sk.getConstruction(i) and i not in helpers]


def _conic_design(host, name):
    _call(host, "new_design", {"name": name})
    _call(host, "create_sketch", {"plane": "XY", "geometry": [{"line": [-10, 5, 50, 5]}]})
    r = _call(
        host,
        "sketch_draw",
        {"sketch": "Sketch1", "kind": "conic", "points": [[0, 0], [40, 0], [20, 30]], "rho": 0.4},
    )
    _print(not r["is_error"], "a conic across a line is drawn: %s" % r["text"][:200])
    sk = _sketch()
    return sk.Geometry[_splines(sk)[0]].copy()


def case_conic_break_and_trim():
    for name, tool, args, count in (
        ("Break of the middle", "sketch_modify", {"kind": "break", "points": [[20, 11.98]]}, 3),
        ("Break near an end", "sketch_modify", {"kind": "break", "points": [[39.454, 0.7944]]}, 2),
        ("Trim of the middle", "sketch_trim", {"points": [[20, 11.98]]}, 2),
        ("Trim of an end", "sketch_trim", {"points": [[0.5458, 0.7944]]}, 1),
    ):
        host = _host()
        whole = _conic_design(host, "HuntConic")
        point = whole.value(whole.parameter(V(*args["points"][0])))
        args = dict(args, sketch="Sketch1", points=[[point.x, point.y]])
        r = _call(host, tool, args)
        sk = _sketch()
        parts = _splines(sk)
        _print(not r["is_error"], "%s of a conic is done: %s" % (name, r["text"][:300]))
        _print(len(parts) == count, "%s: %d piece(s): %s" % (name, count, parts))
        worst = _worst(sk, whole, parts)
        _print(worst < 1e-5, "%s: the pieces lie on the conic (%.6f mm off)" % (name, worst))
        _print(
            _loose_helpers(sk) == [],
            "%s: nothing of the whole conic is left lying there: %s" % (name, _loose_helpers(sk)),
        )
        _print(_flagged(sk) == [[], [], []], "%s: nothing flagged: %s" % (name, _flagged(sk)))
        # a line ending on a piece, then trimmed there: the pieces stay as they are
        r = _call(host, "sketch_trim", {"sketch": "Sketch1", "points": [[-5, 5]]})
        worst = _worst(_sketch(), whole, _splines(_sketch()))
        _print(
            not r["is_error"] and worst < 1e-5,
            "%s, then Trim of the line at a piece: the pieces stay (%.6f mm off) %s"
            % (name, worst, r["text"][:200]),
        )
        _close()


def main():
    import traceback

    for name, case in sorted(globals().items()):
        if name.startswith("case_") and callable(case):
            try:
                case()
            except Exception:
                _print(False, "%s raised: %s" % (name, traceback.format_exc()))
                for doc in list(App.listDocuments()):
                    try:
                        App.closeDocument(doc)
                    except Exception:
                        pass
    print("sketch modify hunt done %d" % _count[0], flush=True)
