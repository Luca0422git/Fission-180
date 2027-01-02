# SPDX-License-Identifier: LGPL-2.1-or-later
"""Quasi-Static Event Simulation and Event Simulation: the rules both share, without FreeCAD and without
Qt. Parts that move and meet: what drives them (Prescribed Translation and Rotation, a speed they start
with), when (curves over steps or over time), which bodies are rigid, and which can touch.

The solver side is simulation_motion.py; how a load comes on, what a material does and the sentences are
simulation_nonlinear_core.py's. Spec: docs/fission180/dev/briefs/track-h.md (H2, H3).

Units: mm, N, MPa, tonnes, seconds. In a Quasi-Static study "time" counts steps: step 1 runs from 0 to 1."""

import math

from . import simulation_core as core
from . import simulation_event_core as event
from . import simulation_nonlinear_core as nl
from .i18n import tfmt, tr

QUASI, EVENT = nl.QUASI, nl.EVENT
MOVING = (QUASI, EVENT)
MOTION = "motion"  # family of Prescribed Translation / Rotation (simulation_core.CONSTRAINTS)
MOVES = ("displacement", "prescribed_translation", "prescribed_rotation")  # constraints that move
START = "start"  # family of the speeds a body starts with (simulation_core.LOADS)
MOST_STEPS = 20  # steps of a Quasi-Static curve

FOR_MOVING = tr("%s is for the event studies: they follow parts that move and meet.")
FOR_EVENT = tr("%s is for Event Simulation: in the other studies nothing has a speed.")
ONLY_STEPS = (
    tr("In a Quasi-Static study a movement is a distance or an angle: speeds are for Event Simulation.")
)
USE_TRANSLATION = tr("Event studies use Prescribed Translation in place of Prescribed Displacement.")
NOT_THERE = tr("%s is not in the event studies: %s.")
_NOT = {
    "remote": tr("hold the face itself, or make the body rigid and hold that"),
    "remote_force": tr("put a Force on the face, or make the body rigid"),
    "remote_moment": tr("put a Moment on the face"),
    "rigid_connector": tr("make the two bodies one, or let them touch with a Bonded contact"),
    "bolt_connector": tr("draw the bolt as a body and let it touch"),
    "point_mass": tr("draw the mass as a body of its own"),
    "point_mass_auto": tr("keep the body in the study"),
}


def moving(kind):
    """Whether bodies move freely in a study of this type and touch when they meet."""
    return kind in MOVING


def refused_item(kind, item, title, family):
    """Why a constraint or load cannot be in a study of this type ("" when it can). item: its key in
    simulation_core.CONSTRAINTS or LOADS; title: its name there."""
    if family == MOTION and not moving(kind):
        return FOR_MOVING % title
    if family == START and kind != EVENT:
        return FOR_EVENT % title
    if moving(kind):
        if item == "displacement":
            return USE_TRANSLATION
        if item in _NOT:
            return NOT_THERE % (title, _NOT[item])
    return ""


# -- when: curves over steps or time ---------------------------------------------------------------
def last_step(curves):
    """How many steps a Quasi-Static study has: as many as its longest curve needs."""
    ends = [points[-1][0] for points in curves if points]
    return float(min(max([1] + [int(math.ceil(e - 1e-9)) for e in ends]), MOST_STEPS))


def default_curve(kind, end, how):
    """The curve of what has none of its own. how: "displacement" and "angle" go evenly to their end;
    "velocity" and "load" act whole from the start on in an Event study (Fusion's: a load that does not
    depend on the time is there at once), and come on evenly over step 1 in a Quasi-Static one."""
    if kind == QUASI:
        return nl.RAMP
    if how in ("displacement", "angle"):
        return ((0.0, 0.0), (float(end), 1.0))
    return ((0.0, 1.0), (float(end), 1.0))


def curve_problem(kind, points, end):
    """What is wrong with a curve typed as a table ("" when nothing is). end: the event's length; a
    Quasi-Static study is as long as its curves."""
    if kind == QUASI:
        wrong = nl.curve_problem(points, MOST_STEPS)
        if not wrong and points[-1][0] > MOST_STEPS:
            wrong = tr("A curve can have at most {most_steps} steps.", most_steps=MOST_STEPS)
        return wrong
    return nl.curve_problem(points, end)


PIECES = 16  # straight pieces for one bent one of a speed's way


def way(points, end):
    """The curve of the way of a movement whose SPEED follows `points`: its integral, in seconds x the
    speed's share. Between two rows the speed changes evenly, so the way bends: it is drawn with
    PIECES straight pieces (each at most 1/(8 PIECES^2) of the piece's change off)."""
    times = sorted({0.0, float(end)} | {t for t, _m in points if 0.0 < t < end})
    out, total = [(0.0, 0.0)], 0.0
    for a, b in zip(times, times[1:]):
        # (a curve stays level outside its rows: a jump at its first row cannot be, share_at holds it)
        m0, m1 = nl.share_at(points, a), nl.share_at(points, b)
        pieces = 1 if abs(m1 - m0) < 1e-12 else PIECES
        for k in range(1, pieces + 1):
            s = (b - a) * k / pieces
            out.append((a + s, total + m0 * s + (m1 - m0) * s * s / (2.0 * (b - a))))
        total = out[-1][1]
    return tuple(out)


# -- values of the items ---------------------------------------------------------------------------
def check(kind, opts, title):
    """Problems of a motion item's or a starting speed's values."""
    ok, vector_ok, out = core._number_ok, core._vector_ok, []
    if kind == "prescribed_translation":
        if opts.get("by") not in ("displacement", "velocity"):
            out.append(tr("{title} goes by displacement or by velocity.", title=title))
        values = [opts.get(axis) for axis in ("x", "y", "z")]
        if all(v is None for v in values):
            out.append(tr("{title} needs a value in X, Y or Z (0 holds it there).", title=title))
        elif any(v is not None and not ok(v) for v in values):
            out.append(tr("{title} needs numbers, or nothing for a free direction.", title=title))
    if kind == "prescribed_rotation":
        if opts.get("by") not in ("angle", "velocity"):
            out.append(tr("{title} goes by angle or by velocity.", title=title))
        if opts.get("by") == "angle" and not ok(opts.get("angle")):
            out.append(tr("{title} needs an angle (degrees).", title=title))
        if opts.get("by") == "velocity" and not ok(opts.get("velocity")):
            out.append(tr("{title} needs a velocity (rad/s).", title=title))
    if kind == "linear_velocity":
        if not vector_ok(opts.get("vector")):
            out.append(tr("{title} needs a speed in X, Y or Z.", title=title))
        else:
            out.append(event.speed_problem(title, math.sqrt(sum(float(c) ** 2 for c in opts["vector"]))))
    if kind == "prescribed_translation" and opts.get("by") == "velocity":
        out += [event.speed_problem(title, opts[a]) for a in "xyz" if ok(opts.get(a))]
    if kind == "angular_velocity" and not (ok(opts.get("velocity")) and opts.get("velocity")):
        out.append(tr("{title} needs a velocity (rad/s) other than 0.", title=title))
    if kind in ("prescribed_rotation", "angular_velocity"):
        if not vector_ok(opts.get("axis")):
            out.append(tr("{title} needs the direction of its axis.", title=title))
        point = opts.get("point")
        if point and not (len(point) == 3 and all(map(ok, point))):
            out.append(tr("{title}: a point of the axis is three numbers (mm).", title=title))
    return [text for text in out if text]


def summary(kind, opts, title):
    """An item's short text for the browser: "Prescribed Translation (Z -10 mm)"."""
    fmt = core.fmt
    if kind == "prescribed_translation":
        unit = "mm/s" if opts["by"] == "velocity" else "mm"
        parts = [
            "%s %s %s" % (a.upper(), fmt(opts[a]), unit) for a in "xyz" if opts.get(a) is not None
        ]
        return tfmt("{title} ({parts})", title=title, parts=", ".join(parts))
    if kind == "prescribed_rotation":
        if opts["by"] == "velocity":
            return tfmt("{title} ({speed} rad/s)", title=title, speed=fmt(opts["velocity"]))
        return tfmt("{title} ({angle} deg)", title=title, angle=fmt(opts["angle"]))
    if kind == "linear_velocity":
        speed = math.sqrt(sum(float(c) ** 2 for c in opts["vector"]))
        return tfmt("{title} {speed} mm/s", title=title, speed=fmt(speed))
    if kind == "angular_velocity":
        return tfmt("{title} {speed} rad/s", title=title, speed=fmt(opts["velocity"]))
    return title


# -- which bodies can meet -------------------------------------------------------------------------
ACTING = ("separation", "bonded", "no_contact")  # what a pair of an event study can be
DEFAULT_FRICTION = 0.1


def pair_type(saved, friction, touch):
    """{"type", "friction"} of a pair of bodies. saved: its own choice in the Contact Manager (or None);
    friction: the study's, for all; touch: whether they touch at the start (only then can they be
    glued)."""
    kind = (saved or {}).get("type")
    if kind == "no_contact" or (kind == "bonded" and touch):
        return {"type": kind, "friction": 0.0}
    own = (saved or {}).get("friction")
    given = kind == "separation" and core._number_ok(own)
    return {"type": "separation", "friction": float(own if given else friction)}


def swept(box, ways, room):
    """A box (x0, y0, z0, x1, y1, z1) grown by where its body goes: ways [(least, most) per axis] and
    `room` mm all round."""
    return tuple(box[k] + ways[k][0] - room for k in range(3)) + tuple(
        box[k + 3] + ways[k][1] + room for k in range(3)
    )


def boxes_meet(a, b):
    return all(a[k] <= b[k + 3] and b[k] <= a[k + 3] for k in range(3))


def drop(height, g=9806.65):
    """The speed (mm/s) of something that fell `height` mm from rest: sqrt(2 g h)."""
    return math.sqrt(2.0 * g * max(float(height), 0.0))


# -- the solver's contact cards --------------------------------------------------------------------
STIFF = {QUASI: 5.0, EVENT: 5.0}  # contact stiffness: so many times Young's modulus / element size
# The solver's second number of a linear contact (MPa): how much two sides pull before they part. A hook's
# first touch stopped 3 of 6 solves with 0.01 and none with a tenth of it, on three meshes.
PULL = {QUASI: 0.001, EVENT: core.CONTACT_PULL}
# The stiffness along the faces before they slide, as a share of the one across (an event has its own for each
# way of solving: simulation_event_core.sticking)
STICK = 0.1


def contact_cards(number, sides, youngs, sizes, friction, rigid, kind, targets=None):
    """CalculiX's lines for two sides that can meet. sides: ([(volume, face number)], ...); youngs: MPa
    of the bodies that bend; sizes: mm, of each side's elements; rigid: which side does not bend.

    One side's nodes ("slave") are kept out of the other's faces ("master"): the finer side of the two,
    and never the rigid one; a second line looks at the same contact the other way round. targets: the
    faces of each side the other's nodes are kept out of, where that is not all of them."""
    slave = 0 if sizes[0] <= sizes[1] else 1
    if rigid[slave]:
        slave = 1 - slave
    stiff = STIFF[kind] * min(youngs) / sizes[slave]
    lines = ["** contact %d" % number]  # no-tr
    surfaces = [("SFM", sides[1 - slave]), ("SFS", sides[slave])]
    if targets:
        surfaces += [("SFMT", targets[1 - slave]), ("SFST", targets[slave])]
    for name, faces in surfaces:
        lines.append("*SURFACE,NAME=%s%d,TYPE=ELEMENT" % (name, number))
        lines += ["%d,S%d" % row for row in faces]
    lines += ["*SURFACE INTERACTION,NAME=SFMEET%d" % number]
    lines += ["*SURFACE BEHAVIOR,PRESSURE-OVERCLOSURE=LINEAR", "%.6g,%.6g" % (stiff, PULL[kind])]
    if friction > 0:
        lines += ["*FRICTION", "%.6g,%.6g" % (friction, STICK * stiff)]
    way = CONTACT_TYPE[kind]
    lines += ["*CONTACT PAIR,INTERACTION=SFMEET%d,TYPE=%s" % (number, way)]
    end = "T" if targets else ""
    lines += ["SFS%d,SFM%s%d" % (number, end, number)]
    # (and the other way round: an edge of the coarser or rigid side does not sink in between the nodes)
    lines += ["SFM%d,SFS%s%d" % (number, end, number)]
    return lines


CONTACT_TYPE = {QUASI: "NODE TO SURFACE", EVENT: "NODE TO SURFACE"}
