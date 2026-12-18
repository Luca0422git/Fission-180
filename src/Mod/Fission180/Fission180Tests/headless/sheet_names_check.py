# SPDX-License-Identifier: LGPL-2.1-or-later
"""Element names of sheet metal steps whose corners are cut with throw-away tools stay the
same when the step is computed again (FreeCAD freecadcmd, no window).

An edge flange with the rule's Round relief cut into its mitred corner, a Linear Weld corner
and a Corner Closure: each recomputed with nothing changed must give the same element names
(before 2026-12-18 the relief and weld cuts named faces after their tools, 43 of a flange's
132 names changed at every recompute and a sketch on a closed wall lost its projected edges
after a rule edit, journey_sheetmetal). Prints "names check OK/BAD ..." and "names check done N".
"""


def _print(ok, text):
    print("names check %s %s" % ("OK" if ok else "BAD", text))
    return ok


def _steps(corner=None):
    options = {"height": 10}
    if corner:
        options.update({"override_corner_relief": True, "corner_shape": corner})
    return [
        {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 50, 30]}]},
        {"op": "sf_flange", "id": "f1", "kind": "base", "profile": "s1"},
        {"op": "sf_flange", "id": "f2", "kind": "edge", "edges": [[50, 15, 1], [25, 30, 1]], "options": options},
    ]


def _same_after_recompute(doc, obj):
    before = dict(obj.Shape.ElementMap)
    faces = len(obj.Shape.Faces)
    obj.touch()
    doc.recompute()
    after = dict(obj.Shape.ElementMap)
    changed = len(set(before) ^ set(after))
    return changed, len(before), faces, len(obj.Shape.Faces)


def main():
    import FreeCAD as App

    from Fission180Tests.golden.builder import Builder

    import json
    import os

    models = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "golden", "models")
    with open(os.path.join(models, "sheetmetal_smm_corner_closure_round.json")) as handle:
        closure_steps = json.load(handle)["steps"]
    done = 0
    for label, steps, last in (
        ("Round relief (the rule's)", _steps(), "f2"),
        ("Linear Weld", _steps("linear_weld"), "f2"),
        ("Corner Closure with a Round relief", closure_steps, closure_steps[-1]["id"]),
    ):
        doc = App.newDocument("names")
        try:
            b = Builder(doc)
            for step in steps:
                if step.get("op") != "check":
                    b.run(step)
            obj = b.objects[last]
            changed, names, faces, faces_after = _same_after_recompute(doc, obj)
            done += 1
            _print(
                changed == 0 and faces == faces_after,
                "%s: %d of %d names changed after a recompute (%d faces)"
                % (label, changed, names, faces),
            )
        except Exception as exc:
            _print(False, "%s: %s" % (label, exc))
        finally:
            App.closeDocument(doc.Name)
    print("names check done %d" % done)
