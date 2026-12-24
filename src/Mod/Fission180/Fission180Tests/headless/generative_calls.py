# SPDX-License-Identifier: LGPL-2.1-or-later
"""The headless AI calls of the GENERATIVE DESIGN workspace (runner.py runs SESSION after its own): two small aluminium
bosses joined by the program itself, with a tool's room between them that stays free. The finer checks: generative_check.py
(quick stand-ins) and generative_real_check.py.

    freecadcmd -c "from Fission180Tests.headless import generative_calls as c; c.main()"

runs these calls alone."""

import json


def _numbers(answer):
    text = answer["text"]
    return json.loads(text[text.index("{") :])


def _one(answer, run):
    from fission180 import generative as gen

    data = _numbers(answer)
    (row,) = data["outcomes"]
    study = gen.studies(run.doc())[-1]
    solid = gen.solid_of(gen.outcomes(study)[0])
    space = gen.Space(study, gen.rows(study)[0]["making"])
    if not solid.isValid() or len(solid.Solids) != 1:
        return "not one valid solid"
    if sum(s.common(solid).Volume for s in space.taken) > 1e-3:
        return "it runs into the avoided body"
    if not row["safety_factor"] or not row["mass_kg"]:
        return "the row has no numbers: %s" % row
    grams = 1e3 * row["mass_kg"]
    weight = 1e3 * solid.Volume * 1e-9 * 2700.0
    return None if abs(grams - weight) < 0.01 * weight else "%.3g g, the solid weighs %.3g g" % (grams, weight)


def _coarse(answer, run):
    """Fewer cubes for the one part that is worked out here: two minutes instead of five."""
    from fission180 import generative_core as core

    core.DETAILS["draft"], _coarse.was = 1500, core.DETAILS["draft"]


def _as_before(answer, run):
    from fission180 import generative_core as core

    core.DETAILS["draft"] = getattr(_coarse, "was", core.DETAILS["draft"])


def _made(answer, run):
    data = _numbers(answer)
    body = run.doc().getObject(data["id"])
    if body is None or len(body.Shape.Solids) != 1:
        return "no single solid"
    return None


def _formed(answer, run):
    """The editable form: one solid that keeps out of the avoided body, and the answer says to check it after a change."""
    from fission180 import bodies, generative as gen

    data = _numbers(answer)
    body = run.doc().getObject(data["id"])
    if body is None or not body.Shape.isValid() or len(body.Shape.Solids) != 1:
        return "no single valid solid"
    if any(bodies.global_shape(b).common(body.Shape).Volume > 1e-3 for b in gen.avoided(gen.studies(run.doc())[-1])):
        return "it runs into the avoided body"
    return None if "check it with a Static Stress study" in answer["text"] else "nothing about checking it again"


SESSION = [
    {"tool": "new_design", "args": {"name": "Joined"}},
    {"tool": "list_outcomes", "args": {}, "expect": "error", "contains": ["no generative study yet"]},
    {"tool": "primitive", "args": {"kind": "box", "plane": "XY", "x": -8, "y": -8, "length": 16, "width": 16, "height": 8,
                                   "operation": "new_body"}, "save": "gen_left"},
    {"tool": "primitive", "args": {"kind": "box", "plane": "XY", "x": 32, "y": -8, "length": 16, "width": 16, "height": 8,
                                   "operation": "new_body"}, "save": "gen_right"},
    {"tool": "primitive", "args": {"kind": "box", "plane": "XY", "x": 16, "y": -4, "length": 8, "width": 8, "height": 20,
                                   "operation": "new_body"}, "save": "gen_tool"},
    {"tool": "generative_study", "args": {"keep": ["$gen_left"], "avoid": ["$gen_left"]}, "expect": "error"},
    {
        "tool": "generative_study",
        "args": {"name": "Link", "keep": ["$gen_left", "$gen_right"], "avoid": ["$gen_tool"], "materials": ["Aluminium 6061"],
                 "lightest": {"on": False}, "stiffest": {"on": True, "mass": 0.02}, "detail": "draft"},
        "contains": ["Link", "Still missing", "Nothing holds"],
    },
    {"tool": "generate_outcomes", "args": {}, "expect": "error", "contains": ["Nothing holds"]},
    {"tool": "add_constraint", "args": {"study": "Link", "kind": "fixed", "on": [{"of": "$gen_left", "face": {"normal": [-1, 0, 0], "at": {"axis": "x", "value": "min"}, "count": 1}}]}},
    {  # (far from the limit: near it a form's strength is a matter of luck, and one mesh is enough)
        "tool": "add_load",
        "args": {"study": "Link", "kind": "force", "on": [{"of": "$gen_right", "face": {"normal": [1, 0, 0], "at": {"axis": "x", "value": "max"}, "count": 1}}],
                 "magnitude": 80, "direction": "vector", "vector": [0, 0, -1]},
    },
    {"tool": "generate_outcomes", "args": {"check": True}, "contains": ["ready, 1 to work out"], "check": _coarse},
    {"tool": "generate_outcomes", "args": {"study": "Link"}, "contains": ["Done in", "its solid can be used", "Outcome 1"]},
    {"tool": "list_outcomes", "args": {"study": "Link"}, "check": _one},
    {"tool": "list_outcomes", "args": {"way": "mill"}, "contains": ["0 outcomes"]},
    {"tool": "make_outcome", "args": {"outcome": "Outcome 9"}, "expect": "error", "contains": ["Outcome 1"]},
    {"tool": "make_outcome", "args": {"outcome": "Outcome 1"}, "check": _made, "save": "gen_made"},
    {"tool": "list_outcomes", "args": {"study": "Link", "wait": 900}, "contains": ["editable_form"]},
    {"tool": "make_outcome", "args": {"outcome": "Outcome 1", "as": "form"}, "check": _formed},
    {"tool": "generative_study", "args": {"study": "Link", "clearance": 1}},
    {"tool": "list_outcomes", "args": {}, "contains": ["out_of_date"]},
    {"tool": "make_outcome", "args": {"outcome": "Outcome 1", "as": "form"}, "check": _formed, "contains": ["out of date"]},
    {"tool": "delete_study", "args": {"study": "Link"}, "contains": ["deleted"], "check": _as_before},
]  # fmt: skip


def main():
    import tempfile

    from fission180.ai.actions import generative_actions
    from Fission180Tests.headless import runner

    generative_actions.switch_on()
    run = runner.Run(tempfile.mkdtemp(prefix="fission180-headless-"))
    runner.run_session(run, SESSION, "")
    for r in run.results:
        print("[Fission 180] generative calls", r["status"].upper(), r["label"], r["problems"])
    print("generative calls done %d" % len(run.results), flush=True)
