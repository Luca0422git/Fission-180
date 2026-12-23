# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Quasi-Static Event Simulation study made, solved, read and undone by the AI's tools (the calls run as in
runner.py): a rigid pin that meets a springy post, bends it and goes back (F = 3 E I d / L^3), and a
block pressed on a floor and dragged along it (friction times the press); what does not fit is refused in a
sentence. The finer checks of the solve itself: sim_quasi_check.py.

    freecadcmd -c "from Fission180Tests.headless import sim_quasi_ai_check as c; c.main()"

Prints "quasi ai BAD <call>: <what>" for what is wrong and "quasi ai done <n>". SHOW=1: every answer."""

import os

from Fission180Tests.headless.study_calls import _numbers, _off

KIND = "quasi_static"
HIGH, DEEP, THICK = 90.0, 10.0, 4.0  # mm: where the pin meets the post, the post's depth and thickness
BENT = 2.0  # mm: how far the pin bends it
PRESS, FRICTION = 1000.0, 0.3  # N, on the dragged block


def _top(body):
    return {"face": {"normal": [0, 0, 1], "count": 1}, "of": body}


def _foot(body):
    return {"face": {"normal": [0, 0, -1], "count": 1}, "of": body}


def _studies(run):
    from fission180 import simulation

    return simulation.studies(run.doc())


def _bent(youngs):
    def check(answer, run):
        data = _numbers(answer)
        rows, push = data["moments"], data["forces"]["Push"]
        if [r["is"] for r in rows][:5] != ["Start", "Step 0.333", "Step 0.667", "Step 1", "Step 1.33"]:
            return "moments %s" % [r["is"] for r in rows]
        if push["at"] != "Step 1" or push["time"] != 1 or "share" in rows[1] or data["followed_to"] != 1:
            return "largest at %s, followed to %s, row %s" % (push["at"], data["followed_to"], rows[1])
        if push["over_the_moments"][1] > 1e-3 or push["over_the_moments"][-1] > 0.1:
            return "a force before they meet or after they part: %s" % push["over_the_moments"]
        if "The largest force it takes: " not in data["verdict"]:
            return data["verdict"]
        if rows[-1]["von_mises"] > 0.1:
            return "the pin went back and the post stays at %s MPa: %s" % (
                rows[-1]["von_mises"],
                [(r["is"], r["von_mises"]) for r in rows],
            )
        # (the bending stress at the foot, F L / W, and what the pin presses: nowhere near three times it)
        most = 3.0 * 1.5 * youngs * THICK * BENT / HIGH**2
        if max(r["von_mises"] for r in rows) > most:
            return "a stress of %s MPa in a post bent by 2 mm" % max(r["von_mises"] for r in rows)
        force = 3.0 * youngs * DEEP * THICK**3 / 12.0 * BENT / HIGH**3
        # (3 %: the post is not a line, sim_quasi_check.pin_pushes)
        return _off("the force that bends the post (N)", force, push["largest"], 0.03)

    return check


def _dragged(answer, run):
    data = _numbers(answer)
    drag, floor = data["forces"]["Drag"], data["forces"]["Floor"]
    return _off("the drag (N)", FRICTION * PRESS, abs(drag["xyz"][0]), 0.01) or _off(
        "what the floor carries (N)", PRESS, abs(floor["xyz"][2]), 0.01
    )


def _half_way(answer, run):
    data = _numbers(answer)
    if data["moment"] != "Step 0.667" or data["time"] != 0.666667 and abs(data["time"] - 2 / 3) > 1e-4:
        return "the moment at %s is %s" % (data["time"], data["moment"])
    return None if list(data["results"]) == ["displacement"] else "results %s" % list(data["results"])


def _meet(answer, run):
    data = _numbers(answer)
    rows = data["contacts"]
    if len(rows) != 1 or rows[0]["type"] != "separation" or rows[0]["friction"] != 0:
        return "pairs %s" % rows
    if data["friction"] != 0 or data["step_intervals"] != 3 or "contact_type" in data or "steps" in data:
        return "settings %s" % data
    return None


def _set_up(answer, run):
    data = _numbers(answer)
    push = next(r for r in data["items"] if r["label"] == "Push")["options"]
    if [push[a] for a in "xyz"] != [3, 0, 0] or push["curve"] != [[0, 0], [1, 1], [2, 0]]:
        return "Push is %s" % push
    pin = next(r for r in data["materials"] if r["body"] == "Pin")["behaviour"]
    if pin["model"] != "rigid" or "does not bend" not in pin["means"]:
        return "the pin is %s" % pin
    return None if data["free_motions"] == [] else "free motions %s" % data["free_motions"]


def _gone(answer, run):
    left = [s.Label for s in _studies(run)]
    return None if left == ["Post"] else "the studies left: %s" % left


def _box(name, size, at):
    args = dict(zip(("length", "width", "height"), size), kind="box", plane="XY", x=at[0], y=at[1])
    return {"tool": "primitive", "args": dict(args, offset=at[2], operation="new_body"), "save": name}


def _call(tool, contains=(), check=None, **args):
    step = {"tool": tool, "args": args}
    if contains:
        step["contains"] = [contains] if isinstance(contains, str) else list(contains)
    if check:
        step["check"] = check
    return step


def _refused(tool, args, *words):
    return {"tool": tool, "args": args, "expect": "error", "contains": list(words)}


def session(youngs):
    move = {"kind": "prescribed_translation", "on": [{"body": "$pin"}], "x": 3, "y": 0, "z": 0}
    drag = [  # each one undo step
        _call("create_study", type=KIND, label="Dragged", bodies=["$floor", "$slider"]),
        _call("set_study_material", "is rigid", study="Dragged", body="$floor", behaviour={"model": "rigid"}),
        _call("add_constraint", study="Dragged", kind="fixed", on=[_top("$floor")], label="Floor"),
        _call(
            "add_load",
            study="Dragged",
            kind="pressure",
            on=[_top("$slider")],
            magnitude=PRESS / 100.0,
            curve=[[0, 0], [1, 1]],
        ),
        _call(
            "add_constraint",
            study="Dragged",
            kind="prescribed_translation",
            on=[_top("$slider")],
            x=8,
            y=0,
            curve=[[0, 0], [1, 0], [2, 1]],
            label="Drag",
        ),
        _call("study_settings", study="Dragged", friction=FRICTION, step_intervals=5, mesh_size_mm=5),
    ]
    return [
        _call("new_design", name="Quasi"),
        _box("post", (THICK, DEEP, 95), (0, -DEEP / 2, 0)),
        {
            "tool": "primitive",
            "args": {
                "kind": "cylinder",
                "plane": "XZ",
                "x": -4,
                "y": HIGH,
                "offset": -7,
                "diameter": 6,
                "height": 14,
                "operation": "new_body",
                "name": "Pin",
            },
            "save": "pin",
        },
        _call("create_study", type="static_stress", label="Still"),
        _refused("add_constraint", move, "event studies", "use kind displacement"),
        _refused("study_settings", {"friction": 0.2}, "event studies", "contacts sets"),
        _refused("set_study_material", {"body": "$pin", "behaviour": {"model": "rigid"}}, "Static Stress"),
        _call("undo"),
        # -- a pin that meets a post, bends it and goes back
        _call("create_study", ["Quasi-Static Event Simulation", "rigid", "every body"], type=KIND, label="Post"),
        _refused("study_settings", {"steps": 5}, "step_intervals"),
        _refused("study_settings", {"contact_type": "separation"}, "every two bodies can meet"),
        _refused(
            "study_settings", {"contacts": [{"bodies": ["$post", "$pin"], "type": "bonded"}]}, "do not touch"
        ),
        _refused(
            "study_settings", {"contacts": [{"bodies": ["$post", "$pin"], "type": "rough"}]}, "separation"
        ),
        _call("study_settings", check=_meet, friction=0, step_intervals=3, mesh_size_mm=4),
        _call("set_study_material", "springs back", body="$post", behaviour={"model": "elastic"}),
        _call(
            "add_constraint",
            "NOT TURNING YET",
            kind="prescribed_rotation",
            on=[{"body": "$pin"}],
            options={"angle": 10, "axis": [0, 1, 0]},
        ),
        _call("undo"),
        _call("set_study_material", "is rigid", body="$pin", behaviour={"model": "rigid"}),
        _refused("add_constraint", dict(move, options={"by": "velocity"}), "Event Simulation"),
        _refused("add_constraint", {"kind": "displacement", "on": [_foot("$post")], "x": 1}, "Translation"),
        _call("precheck_study", "Nothing holds"),
        _call("add_constraint", kind="fixed", on=[_foot("$post")]),
        _call("add_constraint", "curve of its own", **dict(move, x=1, curve="unload", label="Push")),
        _call("edit_study_item", "X 3 mm", item="Push", x=3),
        _call("study_setup", check=_set_up),
        _call("precheck_study"),
        _call("solve_study", ["step by step", "The largest force it takes", "told to stay elastic"]),
        _call("study_results", check=_bent(youngs)),
        _call("study_results", check=_half_way, time=0.7, results=["displacement"]),
        _refused("study_results", {"time": 5}, "2 steps"),
        _refused("study_probe", {"points": [[0, 0, 5]], "results": ["exx"]}, "equivalent strain"),
        _call("study_probe", "over_time", points=[[THICK / 2, 0, HIGH]], results=["dx", "von_mises"]),
        {"tool": "study_report", "args": {"path": "{tmp}/quasi.html"}},
        # -- a block dragged along a floor, then the study undone
        _box("floor", (40, 20, 4), (100, 0, -4)),
        _box("slider", (10, 10, 10), (105, 5, 0)),
        *drag,
        _call("solve_study", study="Dragged"),
        _call("study_results", check=_dragged, study="Dragged"),
        *[_call("undo") for _k in drag[1:]],
        _call("undo", check=_gone),
    ]


def main():
    import tempfile

    from fission180 import material as materials
    from fission180 import simulation_core as core

    core.STUDY_TYPES = tuple((k, t, ok or k == KIND) for k, t, ok in core.STUDY_TYPES)
    from Fission180Tests.headless import runner

    run = runner.Run(tempfile.mkdtemp(prefix="fission180-quasi-"))
    runner.run_session(run, session(materials.value_of("steel", "YoungsModulus", "MPa")), "")
    for r in run.results:
        print("  %s %s (%.1f s)" % (r["status"], r["label"], r["seconds"]))
        if os.environ.get("SHOW"):
            print("    %s" % r["answer"])
        for problem in r["problems"]:
            print("\nquasi ai BAD %s: %s" % (r["label"], problem), flush=True)
    print("\nquasi ai done %d" % len(run.results), flush=True)
    os._exit(0)
