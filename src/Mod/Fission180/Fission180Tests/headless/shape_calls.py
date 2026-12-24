# SPDX-License-Identifier: LGPL-2.1-or-later
"""The headless AI calls of Shape Optimization (runner.py runs SESSION after its own, so every tool of the catalogue is called):
a steel plate of 60 x 40 x 10 mm, held at one end and pressed down at the other, from which 40 % is taken away. What stays is
0.6 x 24000 = 14400 mm3. The finer checks: shape_study_check.py.

    freecadcmd -c "from Fission180Tests.headless import shape_calls as c; c.main()"

runs these calls alone."""

BY_HAND = 0.6 * 60 * 40 * 10


def _body(run):
    return next((o for o in run.doc().Objects if o.Label.endswith(", optimized") and o.isDerivedFrom("PartDesign::Body")), None)


def _made(answer, run):
    body = _body(run)
    if body is None:
        return "no new body: %s" % answer["text"][:300]
    if len(body.Shape.Solids) != 1 or not body.Shape.isValid():
        return "not one valid solid"
    off = body.Shape.Volume / BY_HAND - 1.0
    return None if abs(off) < 0.02 else "%.0f mm3, by hand %.0f" % (body.Shape.Volume, BY_HAND)


def _nothing(answer, run):
    return "a body was made all the same" if _body(run) else None


SESSION = [
    {"tool": "new_design", "args": {"name": "Shape"}},
    {"tool": "primitive", "args": {"kind": "box", "length": 60, "width": 40, "height": 10, "name": "Plate"}},
    {"tool": "create_study", "args": {"type": "shape_optimization"}},
    {"tool": "add_constraint", "args": {"kind": "fixed", "on": [{"face": {"normal": [-1, 0, 0], "count": 1}}]}},
    {"tool": "add_load", "args": {"kind": "force", "on": [{"face": {"normal": [1, 0, 0], "count": 1}}], "magnitude": 500,
                                  "direction": "vector", "vector": [0, 0, -1]}},
    {"tool": "study_settings", "args": {"shape": {"percent": 60, "cube": 2.5}}, "contains": ["60"]},
    {"tool": "preserve_region", "args": {"on": [{"face": {"normal": [0, 0, 1], "count": 1}}], "sizes": [1, 1, 1]}, "expect": "error"},
    {"tool": "preserve_region", "args": {"on": [{"face": {"normal": [1, 0, 0], "count": 1}}], "depth": 3}, "contains": ["3 mm deep"]},
    {"tool": "create_optimized_body", "args": {}, "expect": "error", "check": _nothing},  # (not solved yet)
    {"tool": "solve_study", "args": {}, "contains": ["safety factor"]},
    {"tool": "create_optimized_body", "args": {}, "contains": ["the original is hidden"], "check": _made},
    {"tool": "undo", "args": {}, "check": _nothing},
]


def main():
    import tempfile

    from Fission180Tests.headless import runner

    run = runner.Run(tempfile.mkdtemp(prefix="fission180-headless-"))
    runner.run_session(run, SESSION, "")
    for r in run.results:
        print("[Fission 180] shape calls", r["status"].upper(), r["label"], r["problems"])
    print("[Fission 180] shape calls done", len(run.results), flush=True)
