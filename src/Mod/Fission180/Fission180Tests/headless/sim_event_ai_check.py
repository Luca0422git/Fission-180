# SPDX-License-Identifier: LGPL-2.1-or-later
"""An Event Simulation study made, solved, read and undone by the AI's tools (the calls run as in runner.py):
a steel bar dropped upright on a hard floor with the one tool drop_test (it touches for 2 L / c and gets
twice its mass times speed), and a body thrown up (v^2 / 2 g); what does not fit is refused in a sentence.
The finer checks of the solve itself: sim_event_check.py.

    freecadcmd -c "from Fission180Tests.headless import sim_event_ai_check as c; c.main()"

Prints "event ai BAD <call>: <what>" for what is wrong and "event ai done <n>". SHOW=1: every answer."""

import math
import os

from Fission180Tests.headless.study_calls import _numbers, _off

KIND = "event"
LENGTH, SIDE = 100.0, 10.0  # mm, the bar
FALL = 1000.0  # mm
G = 9806.65  # mm/s2
UP, FLIGHT = 980.665, 0.2  # mm/s, s: back where it started after 2 v / g


def _studies(run):
    from fission180 import simulation

    return simulation.studies(run.doc())


def _hit(youngs, density):
    """The bar's own numbers: a wave runs up it and back down, and it lets go."""
    speed = math.sqrt(2 * G * FALL)
    crossing = 2 * LENGTH / math.sqrt(youngs / (density * 1e-12))
    push = 2 * density * 1e-12 * SIDE * SIDE * LENGTH * speed

    def check(answer, run):
        data = _numbers(answer)
        if list(data["contact"]) != ["Floor"]:
            return "contact %s" % data["contact"]
        found, (force,) = data["contact"]["Floor"], data["forces"].values()
        if not found["ended"]:
            return "the bar has not let go: %s" % found
        rows = force["over_time"]
        got = sum((b[0] - a[0]) * (a[1] + b[1]) / 2 for a, b in zip([[0, 0]] + rows, rows))
        if max(r[1] for r in rows) > force["largest"] * 1.001:
            return "the largest force %s is less than one of %s" % (force["largest"], rows)
        for word in ("The highest force on", "Floor is touched"):
            if word not in data["verdict"]:
                return data["verdict"]
        # (a hard, flat touch read 32 % above rho c v in its first instant until the moments there lay close
        # enough; the answer warns of that, and only then. 19 % is left, at a third of the way through the hit)
        early = force["time"] - found["from"] <= 0.1 * found["touching"]
        if early != ("a third too high" in data["verdict"]):
            return "the highest force is at %s of %s: %s" % (force["time"], found, data["verdict"])
        level = push / crossing
        print("the highest force %.0f N, %.2f x rho c v" % (force["largest"], force["largest"] / level))
        if not level < force["largest"] < 1.25 * level:
            return "the highest force %s N for %s N" % (force["largest"], level)
        if abs(data["energy"]["off_by_percent"]) > 3 or "kinetic" not in data["energy"]:
            return "energy %s" % data["energy"]
        print(
            "hits at %.1f mm/s (%.1f), touches %.2f us (%.2f), push %.4f N s (%.4f)"
            % (data["moments"][0]["velocity"], speed, 1e6 * found["touching"], 1e6 * crossing, got, push)
        )
        # (5 %: the steps of time are 1/50 of the crossing, and a bar this thick is not a line)
        return (
            _off("the speed it hits with (mm/s)", speed, data["moments"][0]["velocity"], 0.001)
            or _off("how long it touches (s)", crossing, found["touching"], 0.05)
            or _off("what the floor gives it (N s)", push, got, 0.05)
        )

    return check


def _flown(answer, run):
    data = _numbers(answer)
    if data["contact"] or data["type"] != KIND:
        return "contact %s" % data["contact"]
    top = max(data["moments"], key=lambda r: r["displacement"])
    return _off("how high it flies (mm)", UP**2 / 2 / G, top["displacement"], 0.002) or _off(
        "when (s)", FLIGHT / 2, top["time"], 0.001
    )


def _at_the_top(answer, run):
    data = _numbers(answer)
    if data["moment"] != "0.1 s" or set(data["results"]) != {"velocity", "acceleration"}:
        return "%s: %s" % (data["moment"], list(data["results"]))
    return _off("the acceleration (mm/s2)", G, data["results"]["acceleration"]["max"], 0.002)


def _set(answer, run):
    data = _numbers(answer)
    wanted = {"event_duration": 0.0001, "event_intervals": 10, "event_damping": [0, 0], "friction": 0.2}
    wrong = {k: data.get(k) for k, v in wanted.items() if data.get(k) != v}
    return "settings %s" % wrong if wrong or "steps" in data or "step_intervals" in data else None


def _set_up(answer, run):
    data = _numbers(answer)
    kinds = sorted(r["kind"] for r in data["items"])
    floor = next(r for r in data["materials"] if r["body"] == "Floor")["behaviour"]
    if kinds != ["fixed", "linear_velocity"] or floor["model"] != "rigid" or not data["gravity"]["on"]:
        return "set up with %s, floor %s, gravity %s" % (kinds, floor, data["gravity"])
    return None


def _one_floor(answer, run):
    from fission180 import simulation

    names = [b.Label for b in simulation.study_bodies(_studies(run)[-1])]
    return None if len(names) == 2 else "bodies %s" % names


def _gone(answer, run):
    left = [s.Label for s in _studies(run)]
    return "the studies left: %s" % left if left else None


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


def session(youngs, density):
    up = {"kind": "linear_velocity", "on": [{"body": "$bar"}], "vector": [0, 0, UP]}
    return [
        _call("new_design", name="Falls"),
        _box("bar", (SIDE, SIDE, LENGTH), (0, 0, 0)),
        _call("physical_material", body="$bar", material="steel"),
        _call("create_study", type="static_stress", label="Still"),
        _refused("add_load", up, "Event Simulation"),
        _refused("study_settings", {"event_duration": 0.001}, "Event Simulation study"),
        _refused("drop_test", {"height": FALL, "study": "Still"}, "needs an event study"),
        _call("undo"),
        # -- the drop, all in one call
        _refused("drop_test", {"height": 0}, "height"),
        _refused("drop_test", {"height": 2e6}, "height"),
        _call(
            "drop_test", ["new event study", "4.43 m/s", "rigid and held", "many minutes"], height=FALL
        ),
        _call("undo", check=_gone),
        _call("drop_test", height=500, event_duration=6e-5),
        _call("drop_test", check=_one_floor, height=FALL),
        _call("study_settings", "drop_test again", check=_set, event_duration=0.0001, event_intervals=10, friction=0.2),
        _refused("study_settings", {"steps": 5}, "event_intervals"),
        _refused("study_settings", {"event_duration": 60}, "event_duration"),
        _call("study_settings", event_duration=6e-5, event_intervals=20, mesh_size_mm=5),
        _call("drop_test", height=FALL),
        _call("set_study_material", "springs back", body="$bar", behaviour={"model": "elastic"}),
        _call("study_setup", "free to fly", check=_set_up),
        _call("precheck_study"),
        _call("solve_study", ["The highest force on", "Floor is touched"]),
        _call("study_results", check=_hit(youngs, density)),
        _refused("study_results", {"time": 1}, "60 µs"),
        _call("study_probe", "over_time", points=[[SIDE / 2, SIDE / 2, LENGTH]], results=["dz", "velocity"]),
        {"tool": "study_report", "args": {"path": "{tmp}/event.html"}},
        # -- thrown up, and back
        _call("create_study", "drop_test", type=KIND, label="Thrown", bodies=["$bar"]),
        _refused("add_load", dict(up, curve="ramp"), "no curve"),
        _refused("add_load", {"kind": "angular_velocity", "on": [{"body": "$bar"}]}, "velocity"),
        _call("add_load", "Initial Linear Velocity 980.7 mm/s", **up),
        _call(
            "study_settings", study="Thrown", gravity=True, event_duration=FLIGHT, event_intervals=10, mesh_size_mm=20
        ),
        _call("solve_study", study="Thrown"),
        _call("study_results", check=_flown, study="Thrown"),
        _call("study_results", check=_at_the_top, study="Thrown", time=0.1, results=["velocity", "acceleration"]),
    ]


def main():
    import tempfile

    from fission180 import simulation_core as core

    core.STUDY_TYPES = tuple((k, t, ok or k == KIND) for k, t, ok in core.STUDY_TYPES)
    from fission180 import material as materials
    from Fission180Tests.headless import runner

    run = runner.Run(tempfile.mkdtemp(prefix="fission180-event-"))
    steel = [materials.value_of("steel", *q) for q in (("YoungsModulus", "MPa"), ("Density", "kg/m^3"))]
    runner.run_session(run, session(*steel), "")
    for r in run.results:
        print("  %s %s (%.1f s)" % (r["status"], r["label"], r["seconds"]))
        if os.environ.get("SHOW"):
            print("    %s" % r["answer"])
        for problem in r["problems"]:
            print("\nevent ai BAD %s: %s" % (r["label"], problem), flush=True)
    print("\nevent ai done %d" % len(run.results), flush=True)
    os._exit(0)
