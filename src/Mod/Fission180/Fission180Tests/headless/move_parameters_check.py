# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Move's values are model parameters that take formulas, through the AI tools (AI report
2026-12-20, issues 6 and 12: set_model_parameter on a Move said "it has: none", edit_step took
only plain numbers and refused bodies). In real FreeCAD without a window; run by
Fission180Tests/unit/test_move_parameters_freecad.py. Prints "move params BAD <what>" for every
failed check and "move params done <n>" at the end.

Two 10 mm cubes (Body1 at x 0, Body2 at x 50). move_copy Body1 by X 5: list_parameters lists
the Move's X/Y/Z Distance and X/Y/Z Angle; X Distance set to "off * 2" (off = 7 mm) moves it
to 14, off = 3 to 6; edit_step dy "off + 1" follows off; a plain number set in
set_model_parameter moves it too; edit_step bodies points the Move at Body2. A Move of two
bodies: a value set on one of its steps is set on both. An older Move (its numbers in its
meta only) gets its model parameters when one is set.
"""

import json
import os

import FreeCAD as App

_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("move params %s %s" % ("ok" if ok else "BAD", what), flush=True)


def main():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    try:
        run()
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "raised %s: %s" % (type(exc).__name__, exc))
    print("move params done %d" % _count[0], flush=True)


def run():
    from fission180 import bodies, move
    from fission180.ai import headless

    host = headless.HeadlessHost()

    def call(tool, args):
        answer = headless.call(tool, args, host)
        if answer["is_error"]:
            _print(False, "%s %s: %s" % (tool, json.dumps(args), answer["text"][:300]))
        return answer

    call("new_design", {})
    cube = {"kind": "box", "plane": "XY", "length": 10, "width": 10, "height": 10}
    call("primitive", cube)
    call("primitive", dict(cube, x=50, operation="new_body"))
    doc = App.ActiveDocument
    one = bodies.body_of(doc.getObject("Primitive1"))
    two = bodies.body_of(doc.getObject("Primitive2"))

    def at(body):
        box = body.Shape.BoundBox
        return round(box.XMin, 6), round(box.YMin, 6)

    call("move_copy", {"bodies": ["Primitive1"], "move_type": "free", "dx": 5})
    step = [o for o in doc.Objects if move.is_move(o)][0].Name
    answer = call("list_parameters", {"step": step})  # (one step: rows, not a line)
    data = json.loads(answer["text"][answer["text"].index("{") :])
    labels = [r["label"] for r in data.get("model", []) if r["step"] == step]
    want = ["X Distance", "Y Distance", "Z Distance", "X Angle", "Y Angle", "Z Angle"]
    _print(labels == want, "the Move's model parameters: %s" % labels)

    call("set_parameter", {"name": "off", "value": "7 mm"})
    call("set_model_parameter", {"step": step, "label": "X Distance", "expression": "off * 2"})
    _print(at(one) == (14, 0), "X Distance = off * 2: at %s (14, 0)" % (at(one),))
    call("set_parameter", {"name": "off", "value": "3 mm"})
    _print(at(one) == (6, 0), "off = 3: at %s (6, 0)" % (at(one),))
    call("edit_step", {"step": step, "set": {"dy": "off + 1"}})
    _print(at(one) == (6, 4), "edit_step dy = off + 1: at %s (6, 4)" % (at(one),))
    call("set_parameter", {"name": "off", "value": "2 mm"})
    _print(at(one) == (4, 3), "off = 2: at %s (4, 3)" % (at(one),))
    options = move.read(doc.getObject(step))[0]
    _print(
        options["expressions"] == {"dx": "off * 2", "dy": "off + 1 mm"},
        "get_step's formulas: %s" % options["expressions"],
    )
    call("set_model_parameter", {"step": step, "label": "X Distance", "value": 1})
    _print(at(one) == (1, 3), "X Distance = 1 (a number): at %s (1, 3)" % (at(one),))
    call("edit_step", {"step": step, "set": {"bodies": ["Primitive2"]}})
    _print(
        at(one) == (0, 0) and at(two) == (51, 3),
        "edit_step bodies: Body1 at %s (0, 0), Body2 at %s (51, 3)" % (at(one), at(two)),
    )

    # a Move of both bodies: one value set, both follow
    steps = move.build({"bodies": [one, two], "move_type": "translate", "dz": 2.0})
    doc.recompute()
    call("set_model_parameter", {"step": steps[1].Name, "label": "Z Distance", "value": 9})
    _print(
        round(one.Shape.BoundBox.ZMin, 6) == 9 and round(two.Shape.BoundBox.ZMin, 6) == 9,
        "a Move of two bodies: Z Distance set on one step moves both: %.3f %.3f"
        % (one.Shape.BoundBox.ZMin, two.Shape.BoundBox.ZMin),
    )

    # an older Move: its numbers in its meta only (no properties)
    old = move.build({"bodies": [one], "move_type": "translate", "dy": 1.0})[0]
    for key, (prop, _kind) in move.FORMULA_PROPS.items():
        if prop in old.PropertiesList:
            old.removeProperty(prop)
    meta = bodies.load_meta(old, move.META)
    meta.pop("props", None)
    bodies.save_meta(old, move.META, meta)
    doc.recompute()
    before = one.Shape.BoundBox.YMin
    call("set_model_parameter", {"step": old.Name, "label": "Y Distance", "value": 4})
    _print(
        round(one.Shape.BoundBox.YMin - before, 6) == 3,
        "an older Move gets its model parameters: Y %.3f -> %.3f"
        % (before, one.Shape.BoundBox.YMin),
    )
    App.closeDocument(doc.Name)
