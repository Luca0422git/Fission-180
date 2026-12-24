# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics Cooling for an AI: what catalog/simulate_tools.py says and checks about this study
type, its fans, vents and chips, and its airflow settings. Nothing is offered with READY
False (the study's card grey, simulation_core.STUDY_TYPES). The work is in ../actions/cooling_actions.py. Pure Python."""

import os

from . import brief

KIND = "electronics_cooling"  # (cooling_core.KIND; its tables are checked against cooling_core's by the tests)
# as the study's card in simulation_core.STUDY_TYPES (which the Claude extension's server does not carry); the checks of
# this study set the variable (Fission180Tests/headless/cooling_designs.switch_on), so they run while the card is grey
READY = False or bool(os.environ.get("FISSION180_TRY_COOLING"))
STUDY_KINDS = (KIND,) if READY else ()
OPTIONS = {
    "part_heat": ("power", "limited", "limit"),
    "fan": ("given", "flow", "free_flow", "stall", "flip"),
    "vent": ("free", "hole", "filter"),
    "circuit_board": ("layers", "copper", "coverage"),
    "temperature_limit": ("limit",),
    "surface_finish": ("emissivity",),
}
ALL_LOADS = tuple(OPTIONS)
LOADS = ALL_LOADS if READY else ()
STANDS = ("table", "free")
GRIDS = ("fast", "normal", "fine")

_CREATE = (
    "electronics_cooling: how hot the chips in a case get with the air moving round them, by itself or "
    "with fans: add_load part_heat for each chip, fan and vent where the case has them, circuit_board; "
    "study_settings airflow. "
)
_LOAD = (
    "electronics_cooling takes only these, all values in options: part_heat (on {body}: power W in it, "
    "limit °C: the most it may have, limited false: none), fan (on a hole's round wall, a flat face or a fan "
    "{body}: given flow with flow m³/h, or given curve with free_flow m³/h and stall Pa from its data "
    "sheet; it blows into the case, flip: out), vent (on a grille's face or holes: free % open and hole mm, one hole's width: "
    "leave both out where the holes are drawn, they are measured; filter Pa at 1 m/s; a plain hole needs none), circuit_board (on {body}: layers, copper µm, coverage %), "
    "temperature_limit (limit °C), surface_finish (emissivity). "
)
_PROBE = "A point in an electronics_cooling study's air answers its speed and temperature. "
_SHOW = "air: electronics_cooling's air on a cut and as lines. "
_SETTINGS = "airflow: an electronics_cooling study's room and grid (it has no mesh, gravity or contacts of its own). "
_RESULTS = (
    "electronics_cooling answers cooling: every part's hottest place against its limit, what fans and "
    "vents move, where the heat goes, how sure it is; settled false: the numbers are worth nothing. "
)
CREATE, LOAD, SETTINGS, PROBE, SHOW, RESULTS = (
    text if READY else "" for text in (_CREATE, _LOAD, _SETTINGS, _PROBE, _SHOW, _RESULTS)
)


if READY:  # (the short texts of the arguments only this study has)
    brief.ARGS.update({
        "study_settings.airflow": "electronics_cooling: {room °C, natural, down, stands: table | free, radiation, "
        "altitude m, grid: fast | normal | fine}",
        "show_study_results.air": "electronics_cooling: {cut: speed | temperature, axis: x | y | z, at mm, arrows, lines}",
    })
AIRFLOW_KEYS = ("room", "natural", "down", "stands", "radiation", "altitude", "grid")
AIR_KEYS = {"cut": ("speed", "temperature", "nothing"), "axis": ("x", "y", "z"), "at": None, "arrows": None, "lines": None}


def airflow():
    """study_settings' airflow (a property of its schema)."""
    return {
        "type": "object",
        "description": "electronics_cooling: the air around the case, what is given of room (°C, 25), natural (warm air "
        "rises: true), down ([0, 0, -1]), stands (%s: its lowest side gets no air | %s: air all around), radiation (true), "
        "altitude (m, 0), grid (%s: how fine it calculates, normal)" % (STANDS + (" | ".join(GRIDS),)),
    }


def air():
    """show_study_results' air (a property of its schema)."""
    return {
        "type": ["object", "null"],
        "description": "electronics_cooling: the air drawn: cut (%s: colours on a plane), axis (across %s), at (mm, "
        "through the middle), arrows, lines (the way of the air); null: none"
        % (" | ".join(AIR_KEYS["cut"]), " | ".join(AIR_KEYS["axis"])),
    }


def check_air(args, out):
    """show_study_results' air has keys and choices it knows."""
    asked = args.get("air")
    for key, value in asked.items() if isinstance(asked, dict) else ():
        if key not in AIR_KEYS:
            out.append("air takes %s, not %s" % (", ".join(AIR_KEYS), key))
        elif AIR_KEYS[key] and value not in AIR_KEYS[key]:
            out.append("air.%s is one of %s" % (key, ", ".join(AIR_KEYS[key])))
        elif key == "at" and (isinstance(value, bool) or not isinstance(value, (int, float))):
            out.append("air.at is a number (mm)")


AIRFLOW = {"airflow": airflow()} if READY else {}  # (study_settings')
AIR = {"air": air()} if READY else {}  # (show_study_results')


def problems(args, out):
    """add_load of one of LOADS: its values are in options."""
    kind = args["kind"]
    for key in ("vector", "point", "direction", "limit", "magnitude", "per_entity"):
        if key in args:
            out.append("%s: a %s takes its values in options (%s)"
                       % (key, kind, ", ".join(OPTIONS[kind])))
    given = args.get("options")
    for key, value in given.items() if isinstance(given, dict) else ():
        if key not in OPTIONS[kind]:
            out.append("a %s has no %s: its options are %s" % (kind, key, ", ".join(OPTIONS[kind])))
        elif key in ("limited", "flip"):
            if not isinstance(value, bool):
                out.append("options.%s is true or false" % key)
        elif key == "given":
            if value not in ("flow", "curve"):
                out.append("options.given is flow or curve")
        elif (isinstance(value, bool) or not isinstance(value, (int, float))) and not (key == "free" and value is None):
            out.append("options.%s is a number" % key)
