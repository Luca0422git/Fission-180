# SPDX-License-Identifier: LGPL-2.1-or-later
"""The headless AI calls of the study types besides Static Stress (runner.py runs SESSION after its
own): one steel bar of 200 x 20 x 10 mm as a Modal Frequencies, a Structural Buckling, a Thermal
and a Thermal Stress study, each against its formula, and what does not fit a type refused in a
sentence. The finer checks: sim_modes_check.py, sim_heat_check.py.

    freecadcmd -c "from Fission180Tests.headless import study_calls as c; c.main()"

runs these calls alone."""

import json
import math

LENGTH, WIDTH, HEIGHT = 200.0, 20.0, 10.0  # mm
SOFT = WIDTH * HEIGHT**3 / 12.0  # mm4, bending the thin way


def _numbers(answer):
    text = answer["text"]
    return json.loads(text[text.index("{") :])


def _off(what, formula, found, tolerance):
    if abs(found - formula) <= tolerance * abs(formula):
        return None
    return "%s is %s, the formula says %s" % (what, found, formula)


def _props(run):
    from fission180 import simulation

    study = simulation.studies(run.doc())[-1]
    return simulation.study_material(study, simulation.study_bodies(study)[0])[1]


def _modal(answer, run):
    data, props = _numbers(answer), _props(run)
    area, rho = WIDTH * HEIGHT, props["density"] * 1e-12
    swing = math.sqrt(props["youngs_mpa"] * SOFT / (rho * area))
    hz = 1.8751**2 / (2 * math.pi * LENGTH**2) * swing
    if [m["mode"] for m in data["modes"]] != [1, 2, 3, 4]:
        return "modes %s" % data["modes"]
    if any(m["moves_as_a_whole"] for m in data["modes"]) or "mode" not in data["results"]:
        return "modes %s, results %s" % (data["modes"], sorted(data["results"]))
    return _off("the lowest frequency (Hz)", hz, data["modes"][0]["hz"], 0.03)


def _buckling(answer, run):
    data, props = _numbers(answer), _props(run)
    # Euler, free at the loaded end: pi^2 E I / (2 L)^2, against 50 kN
    force = math.pi**2 * props["youngs_mpa"] * SOFT / (2 * LENGTH) ** 2
    if force < 50000.0 and "BUCKLES" not in data["verdict"]:
        return "verdict %s" % data["verdict"]
    return _off("the load factor", force / 50000.0, data["modes"][0]["load_factor"], 0.03)


def _thermal(answer, run):
    data, props = _numbers(answer), _props(run)
    # 10 W in at one end, out by air of 20 degrees at the other: h = 500 W/(m2 K)
    area = WIDTH * HEIGHT * 1e-6
    cold = 20.0 + 10.0 / (500.0 * area)
    hot = cold + 10.0 * LENGTH * 1e-3 / (props["conductivity"] * area)
    if not data["heat"]["adds_up"] or "safety" in data:
        return "heat %s" % data["heat"]
    wrong = _off("the cold end", cold, data["results"]["temperature"]["min"], 0.01)
    return wrong or _off("the hot end", hot, data["results"]["temperature"]["max"], 0.01)


def _swung(hz, own, rest):
    """A mass on a spring of the lowest vibration `own`, the others as at rest (a cantilever's 97 %
    of the end's give is its first shape: 12.36 / 3 against 4)."""
    r = hz / own
    first = 0.9707 * rest
    return abs(rest - first + first / (1 - r * r + 2j * 0.05 * r))


def _shaken(answer, run):
    data, props = _numbers(answer), _props(run)
    rest = 100.0 * LENGTH**3 / (3 * props["youngs_mpa"] * SOFT)
    wrong = _off("the end at rest", rest, data["shake"]["at_rest_mm"], 0.02)
    if wrong or data["shake"]["hz"] != 100 or data["results"]["displacement"]["unit"] != "mm":
        return wrong or "shake %s" % data["shake"]
    own = data["modes"][0]["hz"]
    for hz, found in [(100, data["shake"]["swings_mm"])] + [
        (row["hz"], row["most_mm"]) for row in data["swings"]
    ]:
        wrong = _off("the swing at %s Hz" % hz, _swung(hz, own, rest), found, 0.02)
        if wrong:
            return wrong
    return None


def _shaken_end(answer, run):
    row = _numbers(answer)["points"][0]
    return _off("the end's swing", row["values"]["displacement"], row["swings_mm"][0], 0.01)


def _soon(answer, run):
    """20 °C steel, one end put at 100 °C: before the far end feels it, a place x from the hot end
    has erfc(x / (2 sqrt(a t))) of the difference (the thick wall of every heat textbook)."""
    data, props = _numbers(answer), _props(run)
    spread = props["conductivity"] / (props["density"] * props["specific_heat"])
    rows = zip(data["times_s"], data["points"][0]["over_time"])
    for seconds, found in list(rows)[1:]:
        formula = 20.0 + 80.0 * math.erfc(0.02 / (2.0 * math.sqrt(spread * seconds)))
        if abs(found - formula) > 0.8:  # (1 % of the 80 degrees)
            return "%s s: %s °C, the formula says %.2f" % (seconds, found, formula)
    # 60 °C is half the difference: erfc(0.4769)
    when = (0.02 / (2 * 0.476936)) ** 2 / spread
    return _off("60 °C after (s)", when, data["points"][0]["reaches_after_s"], 0.03)


def _grown(answer, run):
    data, props = _numbers(answer), _props(run)
    # 75 degrees warmer than its stress-free 25, held at one end
    grow = props["expansion"] * 1e-6 * 75.0 * LENGTH
    if data["results"]["temperature"]["min"] < 99.999 or "von_mises" not in data["results"]:
        return "results %s" % sorted(data["results"])
    return _off("how far the free end moves", grow, data["results"]["dx"]["max"], 0.02)


def _shape(answer, run):
    values = _numbers(answer)["points"][0]["values"]
    return _off("how far the end moves in its shape", 1.0, values["mode"], 0.01)


def _printed(answer, run):
    """Pulled across its layers: 0.7 and 0.8 of the plastic's stiffness, a third of its strength."""
    data, props = _numbers(answer), _props(run)["printed"]["solid"]
    stress = 400.0 / (WIDTH * HEIGHT)
    grow = stress * LENGTH / (0.56 * props["youngs_mpa"])
    problem = _off("how far a print stretches", grow, data["results"]["dx"]["max"], 0.03)
    return problem or None if "ESTIMATE" in str(data) else "not said to be an estimate"


FOOT = [{"face": {"normal": [-1, 0, 0], "count": 1}}]
NEAR_FOOT = [20, WIDTH / 2, HEIGHT / 2]
END = [{"face": {"normal": [1, 0, 0], "count": 1}}]
PUSH = {
    "kind": "force",
    "on": END,
    "magnitude": 50000,
    "direction": "vector",
    "vector": [-1, 0, 0],
}

SESSION = [
    {"tool": "new_design", "args": {"name": "StudyTypes"}},
    {
        "tool": "primitive",
        "args": {
            "kind": "box",
            "plane": "XY",
            "length": LENGTH,
            "width": WIDTH,
            "height": HEIGHT,
        },
        "save": "types_bar",
    },
    # -- Modal Frequencies
    {
        "tool": "create_study",
        "args": {"type": "modal", "label": "Hum"},
        "contains": ["Modal Frequencies"],
    },
    {"tool": "set_study_material", "args": {"body": "$types_bar", "material": "steel"}},
    {"tool": "add_constraint", "args": {"kind": "fixed", "on": FOOT}},
    {
        "tool": "study_settings",
        "args": {"modes": 4},
        "check": lambda a, r: None if _numbers(a)["modes"] == 4 else "modes %s" % _numbers(a),
    },
    {
        "tool": "study_settings",
        "args": {"stress_free_temperature": 20},
        "expect": "error",
        "contains": ["Thermal Stress"],
    },
    {
        "tool": "add_load",
        "args": {"kind": "heat_source", "on": END, "magnitude": 5},
        "expect": "error",
        "contains": ["Thermal"],
    },
    {"tool": "solve_study", "args": {}, "contains": ["Hz"]},
    {"tool": "study_results", "args": {}, "check": _modal},
    {"tool": "study_results", "args": {"mode": 9}, "expect": "error", "contains": ["no mode 9"]},
    {
        "tool": "study_probe",
        "args": {"mode": 1, "points": [[LENGTH, WIDTH / 2, HEIGHT / 2]]},
        "check": _shape,
    },
    # -- ... and how much it shakes: 100 N up and down at half its lowest frequency
    {
        "tool": "add_load",
        "args": {"kind": "force", "on": END, "magnitude": 100, "direction": "vector", "vector": [0, 0, 1]},
    },
    {
        "tool": "study_settings",
        "args": {"study": "Hum", "shake": {"hz": 100, "damping": 5}},
        "contains": ["damping"],
    },
    {"tool": "solve_study", "args": {"study": "Hum"}, "contains": ["At 100 Hz the part swings"]},
    {"tool": "study_results", "args": {"study": "Hum", "at_hz": [1, 150]}, "check": _shaken},
    {
        "tool": "study_probe",
        "args": {"study": "Hum", "points": [[200, 10, 5]], "at_hz": [100]},
        "check": _shaken_end,
    },
    {"tool": "study_results", "args": {"study": "Hum", "mode": 2}, "contains": ["shape has no size"]},
    # -- Structural Buckling
    {"tool": "create_study", "args": {"type": "buckling", "label": "Column"}},
    {"tool": "set_study_material", "args": {"body": "$types_bar", "material": "steel"}},
    {"tool": "add_constraint", "args": {"kind": "fixed", "on": FOOT}},
    {"tool": "add_load", "args": PUSH},
    {"tool": "solve_study", "args": {"study": "Column"}, "contains": ["BUCKLES"]},
    {"tool": "study_results", "args": {"study": "Column"}, "check": _buckling},
    # -- Thermal
    {"tool": "create_study", "args": {"type": "thermal", "label": "Warm"}},
    {"tool": "set_study_material", "args": {"body": "$types_bar", "material": "steel"}},
    {"tool": "add_load", "args": PUSH, "expect": "error", "contains": ["Only heat moves"]},
    {
        "tool": "solve_study",
        "args": {"study": "Warm"},
        "expect": "error",
        "contains": ["Convection"],
    },
    {"tool": "add_load", "args": {"kind": "heat_source", "on": FOOT, "magnitude": 4}},
    {
        "tool": "add_load",
        "args": {"kind": "convection", "on": END, "options": {"film": 500, "ambient": 20}},
        "contains": ["Convection"],
    },
    {
        "tool": "edit_study_item",
        "args": {"study": "Warm", "item": "Heat Source 1", "magnitude": 10},
    },
    {"tool": "solve_study", "args": {"study": "Warm"}, "contains": ["temperatures go from"]},
    {"tool": "study_results", "args": {"study": "Warm"}, "check": _thermal},
    # -- Thermal, over time
    {
        "tool": "study_results",
        "args": {"study": "Warm", "reaches": 40},
        "expect": "error",
        "contains": ["Heat over Time"],
    },
    {"tool": "create_study", "args": {"type": "thermal", "label": "Soon"}},
    {"tool": "set_study_material", "args": {"body": "$types_bar", "material": "steel"}},
    {
        "tool": "add_load",
        "args": {"kind": "applied_temperature", "on": FOOT, "options": {"temperature": 100}},
    },
    {
        "tool": "study_settings",
        "args": {
            "study": "Soon",
            "heat_over_time": {"start_temperature": 20, "duration": 60, "moments": 6},
            "mesh_size_mm": 6,
        },
        "contains": ["duration", "60"],
    },
    {"tool": "solve_study", "args": {"study": "Soon"}, "contains": ["After 1 min"]},
    {
        "tool": "study_probe",
        "args": {
            "study": "Soon",
            "points": [NEAR_FOOT],
            "reaches": 60,
            "results": ["temperature"],
        },
        "check": _soon,
    },
    {
        "tool": "study_results",
        "args": {"study": "Soon", "time": 20, "reaches": 60},
        "contains": ["After 20 s", "at once", "not all of it"],
    },
    {
        "tool": "study_results",
        "args": {"study": "Soon", "time": 90},
        "expect": "error",
        "contains": ["1 min only"],
    },
    {
        "tool": "study_settings",
        "args": {"study": "Hum", "heat_over_time": True},
        "expect": "error",
        "contains": ["Thermal"],
    },
    # -- Thermal Stress
    {"tool": "create_study", "args": {"type": "thermal_stress", "label": "Grown"}},
    {"tool": "set_study_material", "args": {"body": "$types_bar", "material": "steel"}},
    {"tool": "add_constraint", "args": {"kind": "frictionless", "on": FOOT}},
    {
        "tool": "add_constraint",
        "args": {"kind": "frictionless", "on": [{"face": {"normal": [0, -1, 0], "count": 1}}]},
    },
    {
        "tool": "add_constraint",
        "args": {"kind": "frictionless", "on": [{"face": {"normal": [0, 0, -1], "count": 1}}]},
    },
    {
        "tool": "add_load",
        "args": {
            "kind": "applied_temperature",
            "on": [{"body": "$types_bar"}],
            "options": {"temperature": 100},
        },
    },
    {"tool": "solve_study", "args": {"study": "Grown"}, "contains": ["100 °C", "von Mises"]},
    {"tool": "study_results", "args": {"study": "Grown"}, "check": _grown},
    # -- a 3D-printed bar pulled across its layers
    {"tool": "create_study", "args": {"type": "static_stress", "label": "Printed"}},
    {
        "tool": "set_study_material",
        "args": {
            "body": "$types_bar",
            "material": "pla",
            "printed": {"infill": 100, "direction": [1, 0, 0]},
        },
        "contains": ["estimate", "across_layers", "Prusament"],
    },
    {"tool": "add_constraint", "args": {"kind": "fixed", "on": FOOT}},
    {"tool": "add_load", "args": dict(PUSH, magnitude=400, vector=[1, 0, 0])},
    {"tool": "solve_study", "args": {"study": "Printed"}, "contains": ["ESTIMATE"]},
    {"tool": "study_results", "args": {"study": "Printed"}, "check": _printed},
    {
        "tool": "set_study_material",
        "args": {"body": "$types_bar", "printed": {"on": False}},
        "contains": ["Done"],
    },
    {
        "tool": "set_study_material",
        "args": {"body": "$types_bar"},
        "expect": "error",
        "contains": ["Say what to change"],
    },
    # -- Event Simulation: a fall set up, not solved (minutes: sim_event_check.py); last, since it adds a floor
    {
        "tool": "drop_test",
        "args": {"study": "Warm", "height": 1000},
        "expect": "error",
        "contains": ["needs an event study"],
    },
    {
        "tool": "drop_test",
        "args": {"height": 1000},
        "contains": ["new event study", "4.43 m/s", "a new body of the design"],
    },
]


def main():
    import tempfile

    from Fission180Tests.headless import runner

    run = runner.Run(tempfile.mkdtemp(prefix="fission180-headless-"))
    runner.run_session(run, SESSION, "")
    for r in run.results:
        print("[Fission 180] study calls", r["status"].upper(), r["label"], r["problems"])
    print("study calls done %d" % len(run.results), flush=True)
