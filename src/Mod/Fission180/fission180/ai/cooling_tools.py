# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics Cooling for an AI: what catalog/simulate_tools.py says and checks about this study
type, its fans, vents and chips, and its airflow settings. Nothing is offered while the study's card
is grey (simulation_core.STUDY_TYPES). The work is in actions/cooling_actions.py. Pure Python."""

from .. import cooling_core, simulation_core
from .catalog import kit

KIND = cooling_core.KIND
READY = dict((row[0], row[2]) for row in simulation_core.STUDY_TYPES)[KIND]
STUDY_KINDS = (KIND,) if READY else ()
ALL_LOADS = tuple(cooling_core.KINDS)
LOADS = ALL_LOADS if READY else ()

_CREATE = (
    "electronics_cooling: how hot the chips in a case get with the air moving round them, by itself or "
    "with fans: add_load part_heat for each chip, fan and vent where the case has them, circuit_board; "
    "study_settings airflow. "
)
_LOAD = (
    "electronics_cooling takes only these, all values in options: part_heat (on {body}: power W in it, "
    "limited true with limit °C: the most it may have), fan (on a hole's round wall, a flat face or a fan "
    "{body}: given flow with flow m³/h, or given curve with free_flow m³/h and stall Pa from its data "
    "sheet; it blows into the case, flip: out), vent (on a grille's face or holes: free % open, filter Pa "
    "at 1 m/s; a plain hole needs none), circuit_board (on {body}: layers, copper µm, coverage %), "
    "temperature_limit (limit °C), surface_finish (emissivity). "
)
_PROBE = "electronics_cooling: a point in the air answers the air's speed, direction and temperature. "
_SHOW = "air: electronics_cooling's air on a cut and as lines. "
_SETTINGS = "airflow: an electronics_cooling study's room and grid (it has no mesh, gravity or contacts of its own). "
_RESULTS = (
    "electronics_cooling answers cooling: every part's hottest place against its limit, what fans and "
    "vents move, where the heat goes, how sure it is; settled false: the numbers are worth nothing. "
)
CREATE, LOAD, SETTINGS, PROBE, SHOW, RESULTS = (
    text if READY else "" for text in (_CREATE, _LOAD, _SETTINGS, _PROBE, _SHOW, _RESULTS)
)


def airflow():
    """study_settings' airflow (a property of its schema)."""
    return {
        "type": "object",
        "description": "electronics_cooling: the air around the case, with what is given of these",
        "properties": {
            "room": {"type": "number", "minimum": -100, "maximum": 500, "description": "°C (25)"},
            "natural": {"type": "boolean", "description": "warm air rises by itself (true)"},
            "down": dict(kit.vector3("which way is down ([0, 0, -1])")),
            "stands": {
                "type": "string",
                "enum": [row[0] for row in cooling_core.STANDS],
                "description": "table: its lowest side gets no air (default); free: air all around",
            },
            "radiation": {"type": "boolean", "description": "surfaces radiate to the room (true)"},
            "altitude": {"type": "number", "minimum": -500, "maximum": 11000, "description": "m above the sea (0)"},
            "grid": {
                "type": "string",
                "enum": [row[0] for row in cooling_core.GRIDS],
                "description": "how fine it calculates (normal)",
            },
        },
    }


def air():
    """show_study_results' air (a property of its schema)."""
    return {
        "type": ["object", "null"],
        "description": "electronics_cooling: the air drawn, null: none",
        "properties": {
            "cut": {"type": "string", "enum": ["speed", "temperature", "nothing"], "description": "colours on a cut"},
            "axis": {"type": "string", "enum": ["x", "y", "z"], "description": "across which axis (y)"},
            "at": {"type": "number", "description": "where, mm (through the middle)"},
            "arrows": {"type": "boolean", "description": "which way it moves, on the cut"},
            "lines": {"type": "boolean", "description": "the way of the air as lines"},
        },
    }


AIRFLOW = {"airflow": airflow()} if READY else {}  # (study_settings')
AIR = {"air": air()} if READY else {}  # (show_study_results')


def problems(args, out):
    """add_load of one of LOADS: its values are in options."""
    kind = args["kind"]
    for key in ("vector", "point", "direction", "limit", "magnitude", "per_entity"):
        if key in args:
            out.append("%s: a %s takes its values in options (%s)"
                       % (key, kind, ", ".join(cooling_core.KINDS[kind]["options"])))
