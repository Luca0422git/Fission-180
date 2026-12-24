# SPDX-License-Identifier: LGPL-2.1-or-later
"""The study types an AI can make, in its own words: one row a type, for create_study's texts and
plan_approach's advice. Only the types Fission 180 can solve are shown
(simulation_core.STUDY_TYPES): switching one on there switches it on here. Then
tools/fission180/make_ai_docs.py writes the tool reference again. Pure Python."""

from .. import simulation_core as core
from .. import simulation_nonlinear_core as nl

STEPPED = nl.STEPPED  # (their results are moments of a movement)

# (type, its line in create_study's full text, in the list an AI reads first)
ROWS = (
    (
        "static_stress",
        "static_stress (default: how a part bends and where it is stressed)",
        "static_stress",
    ),
    (
        "modal",
        "modal (the frequencies it vibrates at; needs no load, may be free)",
        "modal (frequencies)",
    ),
    (
        "buckling",
        "buckling (how many times its loads make it suddenly give way)",
        "buckling",
    ),
    ("thermal", "thermal (how hot it gets, steady state)", "thermal"),
    (
        "thermal_stress",
        "thermal_stress (that, and the stress of it growing, with constraints and loads)",
        "thermal_stress",
    ),
    (
        nl.NONLINEAR,
        "nonlinear_static (static_stress followed step by step: large movements, metal and plastic "
        "that yields and stays bent, rubber, parts that open, close or slide a lot; slower)",
        "nonlinear_static (bends far, yields, rubber)",
    ),
    (
        nl.QUASI,
        "quasi_static (parts that move and meet, slowly: a snap fit pushed in, a pin pressed in, a clip; with "
        "the force it takes)",
        "quasi_static (snap or press fits)",
    ),
    (nl.EVENT, "event (a drop or an impact, over a very short time)", "event (drop, impact)"),
    (
        "shape_optimization",
        "shape_optimization (takes away the material a part does not need: hold and load it as in static_stress, "
        "study_settings shape for the weight wanted, symmetry and how it is made, preserve_region, solve_study (minutes), "
        "create_optimized_body; one body, one material)",
        "shape_optimization (a lighter part)",
    ),
    (
        "electronics_cooling",
        "electronics_cooling (how hot the chips in a case get with the air moving round them, by itself or with fans: "
        "add_load part_heat for each chip, fan and vent where the case has them, circuit_board; study_settings airflow)",
        "electronics_cooling (chips, fans, the air in a case)",
    ),
    (
        "injection_molding",
        "injection_molding (an ESTIMATE of how molten plastic fills one part: only add_load "
        "injection_location and study_settings molding; always pass on that it is an estimate)",
        "injection_molding (an estimate of how a mold fills)",
    ),
)


def kinds():
    """The types that can be made, in the order of the texts."""
    return tuple(kind for kind, _long, _short in ROWS if core.study_type_available(kind))


def _listed(column):
    texts = [row[column] for row in ROWS if core.study_type_available(row[0])]
    return "%s or %s" % (", ".join(texts[:-1]), texts[-1])


def long_text():
    return _listed(1)


def short_text():
    return _listed(2)


def names(join=" and "):
    """The types' names as the window has them: "Static Stress, Modal Frequencies and Thermal"."""
    titles = [core.study_type_title(kind) for kind in kinds()]
    return join.join([", ".join(titles[:-1]), titles[-1]])


def available(kind):
    return core.study_type_available(kind)


def moving():
    """The types whose bodies move and meet (simulation_motion_core.MOVING) that can be made."""
    return tuple(kind for kind in (nl.QUASI, nl.EVENT) if available(kind))


def when(kind, text):
    """A piece of a tool's text that is true only once a type can be made."""
    return text if available(kind) else ""


def beyond_static():
    """What Static Stress cannot say, for its texts: with the study that can, once there is one."""
    text = (
        "A static_stress study takes small movements and a material that springs back: once a part "
        "bends more than about a tenth of its length or half the thickness of a thin plate, or is "
        "stressed past its yield strength, its numbers are wrong"
    )
    if available(nl.NONLINEAR):
        text += ": make a nonlinear_static study then"
    if available(nl.QUASI):
        text += ". Parts that snap or press together: quasi_static"
    return text + "."
