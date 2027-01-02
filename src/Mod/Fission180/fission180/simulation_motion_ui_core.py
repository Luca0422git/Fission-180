# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the windows of Quasi-Static Event Simulation and Event Simulation say and how their fields read,
without FreeCAD and without Qt (the windows: simulation_motion_ui.py; the studies' own rules:
simulation_motion_core.py)."""

from . import simulation_core as core
from . import simulation_event_core as event
from . import simulation_motion_core as motion
from . import simulation_setup_core as score
from .i18n import tfmt, tjoin, tr

QUASI, EVENT = motion.QUASI, motion.EVENT

RIGID_NOTE = (
    tr("A rigid body moves and turns but does not bend: a tool, a table, a part far stiffer than the "
    "others. It still touches them, has no stress of its own, and solves faster.")
)
DROP_NOTE = (
    tr("Only the hit is followed, not the fall: every part of the study starts just above the floor with the "
    "speed of the fall. The floor is rigid and held. Turn the part in the design to drop it on an edge.")
)
RIGID_WHOLE = tr("%s is rigid: this holds the whole body, wherever you click it.")
RIGID_MOVED = tr("%s is rigid: the whole body moves, wherever you click it.")
NO_RIGID = tr("Only rigid bodies can be turned: make one rigid first (CONSTRAINTS > Rigid Bodies).")
SOFT = tr("%s bends: only rigid bodies can be turned (CONSTRAINTS > Rigid Bodies).")
CONTACTS_NOTE = (
    tr("Every two bodies can meet: they are kept out of each other from the start, there is nothing to "
    "generate. Contact Manager gives a pair its own friction, glues it, or leaves it out.")
)
MANAGER_NOTE = (
    tr("Global: they can meet, part and slide, with the friction for all pairs. Separation: the same with "
    "a friction of its own. Bonded: glued (only bodies that touch). Suppressed: they pass through each "
    "other, which solves faster when they never meet.")
)
NOT_TOUCHING = tr("These bodies do not touch: only bodies that touch can be glued.")
AUTOMATIC_CONTACTS = (
    tr("In this study every two bodies can meet. Their friction is in CONTACTS > Automatic Contacts; "
    "Contact Manager has the pairs")
)
NO_OFFSET = tr("Offset Bonded is not in this study: bodies with a gap between them can meet")
ONLY_EVENT = tr("Speeds are for Event Simulation: a Quasi-Static study has no time")

# What a pair of bodies can be in the Contact Manager: (key or None: the study's, title)
PAIR_TYPES = (
    (None, tr("Global")),
    ("separation", tr("Separation")),
    ("bonded", tr("Bonded")),
    ("no_contact", tr("Suppressed")),
)
AXES = ((tr("X, through the middle"), "x"), (tr("Y, through the middle"), "y"), (tr("Z, through the middle"), "z"))
PICKED = (tr("Edge or round face"), "pick")
_ALONG = {"x": [1.0, 0.0, 0.0], "y": [0.0, 1.0, 0.0], "z": [0.0, 0.0, 1.0]}


# -- curves ----------------------------------------------------------------------------------------
def follows(kind, how):
    """How something without a table of its own comes on, in words. how: simulation_motion_core
    .default_curve's."""
    if kind == QUASI:
        return tr("Evenly over step 1")
    if how in ("displacement", "angle"):
        return tr("Evenly to the end")
    return tr("The same from start to end")


def next_row(kind, end):
    """Add Row of a curve: the next step, or halfway on to the event's end."""

    def add(rows):
        if not rows:
            return [0.0, 0.0]
        time, share = rows[-1]
        if kind == QUASI:
            return [float(int(time + 1e-9) + 1), share]
        return [(time + end) / 2.0 if time < end * (1 - 1e-9) else 2.0 * time, share]

    return add


def curve_form(kind, end, how):
    """What the Multiplier Curve row of a dialog shows (simulation_steps_settings.CurveRows)."""
    first = tr("Step", about="one step of a solution, in which the load changes") if kind == QUASI else tr("Time (s)")
    tip = (
        tr("Step: 0 is the start, 1 the end of step 1, 2 the end of step 2. The study has as many steps "
        "as its longest curve. Multiplier: 1 is the whole value, 0.5 half of it, 0 none")
        if kind == QUASI
        else tr("Time: 0 is the start of the event, {end} s its end. Multiplier: 1 is the whole value, 0.5 half of "
                "it, 0 none", end=core.fmt(end))
    )
    return {
        "title": tr("Multiplier Curve"),
        "follows": follows(kind, how),
        "tip": tr("When it acts: evenly, or along a table of its own"),
        "columns": ((first, "number", None), (tr("Multiplier"), "number", None)),
        "table_tip": tip,
        "starting": motion.default_curve(kind, end, how),
        "next_row": next_row(kind, end),
        "problem": lambda rows: motion.curve_problem(kind, rows, end),
        "axis": first,
        "end": lambda rows: max(end, rows[-1][0]) if kind == QUASI else end,
    }


# -- Drop Test --------------------------------------------------------------------------------------
def drop_said(height, g):
    """How fast something hits after such a fall."""
    return tr("The parts hit the floor at {speed}.", speed=event.speed_text(motion.drop(height, g)))


def duration_problem(seconds):
    """What is wrong with the length of an event ("" when nothing is)."""
    return event.duration_problem(seconds)


# -- the axis of a turn ----------------------------------------------------------------------------
def axis_choice(opts):
    """Which entry of the Axis list a Prescribed Rotation's (or a starting turn's) options are."""
    if not opts.get("point"):
        for key, axis in _ALONG.items():
            if list(opts.get("axis") or ()) == axis:
                return key
    return "pick"


def axis_of(choice, picked):
    """{"axis", "point"} of an entry of the Axis list; picked: (point, direction) of what was clicked,
    None: nothing yet (None comes back)."""
    if choice in _ALONG:
        return {"axis": list(_ALONG[choice]), "point": []}
    if not picked:
        return None
    point, axis = picked
    # (an item kept without a point turns about the body's middle)
    return {"axis": [float(c) for c in axis], "point": [float(c) for c in point or ()]}


# -- what stands in the browser --------------------------------------------------------------------
def describe(kind, opts, units):
    """An item's short text with its values in the design's units ("Prescribed Translation (Z -0.4
    in)"), None for other items."""
    info = core.CONSTRAINTS.get(kind) or core.LOADS.get(kind) or {}
    title = info.get("title", kind)
    if kind == "prescribed_translation":
        family = "speed" if opts["by"] == "velocity" else "length"
        parts = [
            "%s %s" % (axis.upper(), score.format_quantity(opts[axis], family, 4, units.get(family)))
            for axis in "xyz"
            if opts.get(axis) is not None
        ]
        return tfmt("{title} ({parts})", title=title, parts=", ".join(parts))
    if kind == "linear_velocity":
        speed = sum(float(c) ** 2 for c in opts["vector"]) ** 0.5
        return tfmt("{title} {speed}", title=title, speed=score.format_quantity(speed, "speed", 4, units.get("speed")))
    return None


def contacts_text(count, friction):
    """The tip of the browser's Contacts row."""
    if count < 2:
        return tr("One body: nothing to meet")
    return tr("Every two bodies can meet, friction {friction} (Contact Manager: a pair of its own)", friction=core.fmt(
        friction
    ))


def pair_text(opts):
    """What a pair of bodies does, for the Global Contacts table: (contact, friction)."""
    title = dict((k, t) for k, t in PAIR_TYPES if k)[opts["type"]]
    return title, core.fmt(opts["friction"]) if opts["type"] == "separation" else ""


def picked_whole(category, kind, labels):
    """What a dialog says when it is on rigid bodies ("" when on none)."""
    if not labels:
        return ""
    return (RIGID_MOVED if kind == "prescribed_translation" else RIGID_WHOLE) % tjoin(", ", labels)
