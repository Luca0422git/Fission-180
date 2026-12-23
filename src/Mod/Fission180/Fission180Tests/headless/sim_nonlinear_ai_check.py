# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Nonlinear Static Stress study made, solved, read and undone by the AI's tools (the calls run as in
runner.py): a strip bent far (Bisshopp and Drucker 1945; Mattiasson 1981) and a bar pulled past its yield
point and let go (true stress over true strain), each against its formula; what does not fit is refused
in a sentence. The finer checks of the solve itself: sim_nonlinear_check.py.

    freecadcmd -c "from Fission180Tests.headless import sim_nonlinear_ai_check as c; c.main()"

Prints "nonlinear ai BAD <call>: <what>" for what is wrong and "nonlinear ai done <n>"."""

import math
import os

from Fission180Tests.headless.study_calls import _numbers, _off, _props

KIND = "nonlinear_static"
LENGTH, WIDTH, HEIGHT = 100.0, 2.0, 1.0  # mm, the strip
LONG, SIDE = 30.0, 10.0  # mm, the bar
FOOT = [{"face": {"normal": [-1, 0, 0], "count": 1}}]
END = [{"face": {"normal": [1, 0, 0], "count": 1}}]
TIP = [LENGTH, WIDTH / 2, HEIGHT / 2]
# how far the end of a strip goes down and in, a part of its length, under k E I / L^2
BENT = {1: (0.3017, 0.0564), 3: (0.6033, 0.2544), 5: (0.7138, 0.3876)}
SY, TANGENT, STRESS = 250.0, 2000.0, 300.0  # MPa: the bar yields, how it hardens, how far it is pulled


def _stays(youngs):
    """The bar's permanent (true) strain."""
    return SY / youngs + (STRESS - SY) / TANGENT - STRESS / youngs


def _studies(run):
    from fission180 import simulation

    return simulation.studies(run.doc())


def _all_of(*problems):
    return next((p for p in problems if p), None)


def _moments(answer, run):
    data = _numbers(answer)
    rows = data["moments"]
    if [r["is"] for r in rows][:3] != ["Start", "20 % of the load", "40 % of the load"]:
        return "moments %s" % [r["is"] for r in rows]
    if data["followed_to"] != 1 or data["yields_at"] is not None or data["time"] != 1:
        return "followed to %s, yields at %s, time %s" % (
            data["followed_to"], data["yields_at"], data["time"])
    if "plastic_strain" not in data["results"] or "exx" in data["results"]:
        return "results %s" % sorted(data["results"])
    if "large_displacement" in data["worth"] or "linear" in answer["text"].split("{")[0]:
        return "called a small movement study: %s" % answer["text"][:600]
    return _all_of(
        *[
            _off("load %d: how far the end goes" % k, math.hypot(*BENT[k]) * LENGTH, rows[k]["displacement"], 0.01)
            for k in BENT
        ],
        _off("what holds it (N)", _force(run), rows[5]["reactions"]["Fixed 1"][2], 0.002),
        _off("what holds it at 60 % (N)", 0.6 * _force(run), rows[3]["reactions"]["Fixed 1"][2], 0.002),
    )


def _force(run):
    return 5.0 * _props(run)["youngs_mpa"] * WIDTH * HEIGHT**3 / 12 / LENGTH**2


def _at_a_moment(answer, run):
    data = _numbers(answer)
    if data["moment"] != "60 % of the load" or sorted(data["results"]) != ["displacement", "dz"]:
        return "moment %s, results %s" % (data["moment"], sorted(data["results"]))
    return _off("the end at 60 %, down", -BENT[3][0] * LENGTH, data["results"]["dz"]["min"], 0.01)


def _tip(answer, run):
    data = _numbers(answer)
    row = data["points"][0]
    if data["times"] != [0, 0.2, 0.4, 0.6, 0.8, 1]:
        return "times %s" % data["times"]
    return _all_of(
        *[
            _off("the tip, load %d: %s" % (k, key), -BENT[k][n] * LENGTH, row["over_time"][key][k], 0.01)
            for k in BENT
            for n, key in enumerate(("dz", "dx"))
        ],
        _off("the tip at the end", row["over_time"]["dz"][5], row["values"]["dz"], 1e-4),
    )


def _pulled(answer, run):
    data, props = _numbers(answer), _props(run)
    rows, stays = data["moments"], _stays(props["youngs_mpa"])
    full = next(r for r in rows if r["share"] == 1)
    if rows[-1]["is"] != "Load off" or data["yields_at"] is None or data["bodies"][list(data["bodies"])[0]]["model"] != "plastic":
        return "last %s, yields at %s" % (rows[-1], data["yields_at"])
    return _all_of(
        _off("the true stress (MPa)", STRESS, full["von_mises"], 0.005),
        _off("the permanent strain", stays, data["results"]["plastic_strain"]["max"], 0.01),
        _off("what stays of the movement", LONG * (math.exp(stays) - 1), data["results"]["dx"]["max"], 0.01),
        None if "of the movement stays" in data["verdict"] else data["verdict"],
    )


def _gone(answer, run):
    left = [s.Label for s in _studies(run)]
    return None if left == ["Bend"] else "the studies left: %s" % left


def _curve_of(item, wanted):
    def check(answer, run):
        row = next(r for r in _numbers(answer)["items"] if r["label"] == item)
        found = row["options"].get("curve")
        return None if found == wanted else "%s's curve is %s" % (item, found)

    return check


def _settings(answer, run):
    data = _numbers(answer)
    return None if data["steps"] == 5 and data["load_curve"] == "ramp" else "settings %s" % data


def _yielding(answer, run):
    row = _numbers(answer)["behaviour"]
    right = row["model"] == "plastic" and row["yield"] == SY and row["tangent"] == TANGENT
    return None if right and "yields at 250 MPa" in row["means"] else "behaviour %s" % row


def _box(length, width, height, save):
    size = {"length": length, "width": width, "height": height, "operation": "new_body"}
    return {"tool": "primitive", "args": dict(size, kind="box", plane="XY"), "save": save}


def _refused(tool, args, *words):
    return {"tool": tool, "args": args, "expect": "error", "contains": list(words)}


def session(youngs, poisson):
    force = 5.0 * youngs * WIDTH * HEIGHT**3 / 12 / LENGTH**2
    # (thinner by the time it is pulled so far: the force that makes 300 MPa of true stress)
    thinner = math.exp(-2 * (poisson * STRESS / youngs + 0.5 * _stays(youngs)))
    pull = STRESS * SIDE * SIDE * thinner
    set_up = [  # each one undo step
        {"tool": "create_study", "args": {"type": KIND, "label": "Pulled", "bodies": ["$bar"]}},
        {
            "tool": "set_study_material",
            "args": {
                "study": "Pulled",
                "body": "$bar",
                "material": "steel",
                "behaviour": {"model": "plastic", "yield": SY, "tangent": TANGENT},
            },
            "check": _yielding,
        },
        *[
            {"tool": "add_constraint", "args": {"study": "Pulled", "kind": "frictionless", "on": [pick]}}
            for pick in (
                {"face": {"normal": [-1, 0, 0], "count": 1}, "of": "$bar"},
                {"face": {"normal": [0, -1, 0], "count": 1}, "of": "$bar"},
                {"face": {"normal": [0, 0, -1], "count": 1}, "of": "$bar"},
            )
        ],
        {
            "tool": "add_load",
            "args": {
                "study": "Pulled",
                "kind": "force",
                "on": [dict(END[0], of="$bar")],
                "magnitude": pull,
                "direction": "vector",
                "vector": [1, 0, 0],
            },
        },
        {
            "tool": "study_settings",
            # (many steps: a permanent strain taken in one stride comes out up to half of itself too small. The
            # movement that stays: 1.5 % off with 4 steps, 1.0 % with 20, 0.4 % with 80)
            "args": {"study": "Pulled", "steps": 80, "load_curve": "unload", "mesh_size_mm": 5},
            "contains": ['"load_curve": "unload"'],
        },
    ]
    return [
        {"tool": "new_design", "args": {"name": "Nonlinear"}},
        _box(LENGTH, WIDTH, HEIGHT, "strip"),
        {"tool": "create_study", "args": {"type": "static_stress", "label": "Small"}},
        _refused("study_settings", {"steps": 5}, "Nonlinear Static Stress"),
        _refused("set_study_material", {"body": "$strip", "behaviour": {"model": "elastic"}}, "spring back"),
        _refused(
            "add_load",
            {"kind": "force", "on": END, "magnitude": 1, "curve": "unload"},
            "Nonlinear Static Stress",
        ),
        {"tool": "undo", "args": {}},
        # -- a strip bent far
        {
            "tool": "create_study",
            "args": {"type": KIND, "label": "Bend"},
            "contains": ["Nonlinear Static Stress", "behaviour"],
        },
        _refused("set_study_material", {"body": "$strip", "printed": {}}, "solid material only"),
        _refused(
            "set_study_material", {"body": "$strip", "behaviour": {"model": "plastic", "tangent": 1e9}}, "slope"
        ),
        _refused(
            "set_study_material", {"body": "$strip", "behaviour": {"model": "plastic", "c10": 1}}, "yield, tangent"
        ),
        {
            "tool": "set_study_material",
            "args": {"body": "$strip", "material": "steel", "behaviour": {"model": "elastic"}},
            "contains": ["springs back"],
        },
        _refused("add_constraint", {"kind": "fixed", "on": FOOT, "curve": "unload"}, "prescribed movement"),
        {"tool": "add_constraint", "args": {"kind": "fixed", "on": FOOT}},
        _refused("add_load", {"kind": "linear_global", "curve": "unload"}, "load_curve"),
        {
            "tool": "add_load",
            "args": {
                "kind": "force",
                "on": END,
                "magnitude": force,
                "direction": "vector",
                "vector": [0, 0, -1],
                "curve": [[0, 0], [0.5, 1], [1, 0]],
            },
            "contains": ["curve of its own"],
        },
        {"tool": "study_setup", "args": {}, "check": _curve_of("Force 1", [[0, 0], [0.5, 1], [1, 0]])},
        {"tool": "edit_study_item", "args": {"item": "Force 1", "curve": None}},
        {"tool": "study_setup", "args": {}, "check": _curve_of("Force 1", "study")},
        _refused("edit_study_item", {"item": "Fixed 1", "curve": "unload"}, "only holds"),
        _refused("study_settings", {"load_curve": [[0, 0], [0, 1]]}, "go up"),
        {"tool": "study_settings", "args": {"steps": 5, "mesh_size_mm": 1.6}, "check": _settings},
        {"tool": "precheck_study", "args": {}},
        _refused("study_results", {}, "not been solved"),
        {"tool": "solve_study", "args": {}, "contains": ["step by step", "6 moments"]},
        {"tool": "study_results", "args": {}, "check": _moments},
        {
            "tool": "study_results",
            "args": {"time": 0.6, "results": ["dz", "displacement"]},
            "check": _at_a_moment,
        },
        _refused("study_results", {"time": 30}, "from 0 to 1"),
        _refused("study_results", {"reaches": 30}, "over_time"),
        _refused("study_results", {"mode": 1}, "no modes"),
        _refused("study_probe", {"points": [TIP], "results": ["exx"]}, "equivalent strain"),
        {
            "tool": "study_probe",
            "args": {"points": [TIP], "results": ["dz", "dx", "von_mises"]},
            "check": _tip,
        },
        # -- a bar pulled past its yield point and let go, then the study undone
        _box(LONG, SIDE, SIDE, "bar"),
        *set_up,
        {"tool": "solve_study", "args": {"study": "Pulled"}, "contains": ["It yields"]},
        {"tool": "study_results", "args": {"study": "Pulled"}, "check": _pulled},
        *[{"tool": "undo", "args": {}} for _k in set_up[1:]],
        {"tool": "undo", "args": {}, "check": _gone},
        {"tool": "redo", "args": {}, "contains": []},
    ]


def main():
    import tempfile

    from fission180 import material as materials
    from fission180 import simulation_core as core

    core.STUDY_TYPES = tuple((k, t, ok or k == KIND) for k, t, ok in core.STUDY_TYPES)
    from Fission180Tests.headless import runner

    steel = [materials.value_of("steel", *what) for what in (("YoungsModulus", "MPa"), ("PoissonRatio", ""))]
    run = runner.Run(tempfile.mkdtemp(prefix="fission180-nonlinear-"))
    runner.run_session(run, session(*steel), "")
    for r in run.results:
        print("  %s %s (%.1f s)" % (r["status"], r["label"], r["seconds"]))
        if os.environ.get("SHOW"):
            print("    %s" % r["answer"])
        for problem in r["problems"]:
            print("\nnonlinear ai BAD %s: %s" % (r["label"], problem), flush=True)
    print("\nnonlinear ai done %d" % len(run.results), flush=True)
    os._exit(0)
