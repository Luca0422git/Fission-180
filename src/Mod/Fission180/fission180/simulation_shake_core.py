# SPDX-License-Identifier: LGPL-2.1-or-later
"""How much a part shakes at a frequency (a Modal Frequencies study with Shake at a Frequency): the
rules, without FreeCAD and without Qt. The steady swinging is the modes added up, each answering as a
mass on a spring with a damper, and what the modes left out would add at rest.

The solver side is simulation_shake.py, the window's simulation_shake_ui.py. Spec:
docs/fission180/dev/briefs/track-e2.md, part 3.

Units: mm, N, MPa, tonnes, seconds; shapes with a mass of 1 (as CalculiX writes them)."""

import math

from . import simulation_core as core
from .i18n import tjoin, tr

fmt = core.fmt

BY = (
    ("loads", tr("The loads swing to and fro")),
    ("holding", tr("What holds it shakes")),
)
REACH = 2.0  # modes are looked for up to this many times the frequency asked for
NEAR = 0.2  # this close to a vibration (share) the damping decides
PHASES = 36  # places in half a swing where the stress is looked at


def shakes(kind, opts):
    """Whether a study works out how much the part shakes."""
    return kind == "modal" and bool((opts or {}).get("shake"))


def acceleration(opts):
    """[x, y, z] mm/s2 of the holding's shaking (its largest)."""
    size = float(opts["shake_g"]) * core.GRAVITY
    return [size * c for c in core.unit_vector(opts["shake_direction"])]


def answers(hz, modes_hz, damping):
    """Each mode's answer (complex, s2) to a force of 1 swinging at `hz`; damping: a share (0.02).
    0 Hz: at rest, 1 / w^2."""
    import numpy as np

    w = 2.0 * math.pi * np.asarray(modes_hz, float)
    at = 2.0 * math.pi * float(hz)
    return 1.0 / (w * w - at * at + 2j * damping * w * at)


def swing(fields, pushes, rest, hz, modes_hz, damping):
    """The swinging (complex, the shape of `rest`) of a quantity: fields: its value in each mode's
    shape (modes, ...); pushes: force x shape of each mode; rest: its value under the same force
    at rest."""
    import numpy as np

    pushes = np.asarray(pushes, float)
    share = pushes * (answers(hz, modes_hz, damping) - answers(0.0, modes_hz, damping))
    return rest + np.tensordot(share, fields, axes=(0, 0))


def reach(u):
    """How far each place swings from its rest (mm): u: (places, 3) complex. The longest half axis of
    the ellipse it runs round."""
    import numpy as np

    size = (np.abs(u) ** 2).sum(axis=1)
    return np.sqrt((size + np.abs((u * u).sum(axis=1))) / 2.0)


def moment_of(u):
    """The shape (places, 3) at the moment the place that swings the most is farthest out."""
    import numpy as np

    top = u[int(reach(u).argmax())]
    turn = np.exp(-0.5j * np.angle((top * top).sum()))
    return (u * turn).real


def highest_stress(s):
    """The highest von Mises stress of each place in a swing; s: (places, 6) complex: XX, YY, ZZ, XY,
    YZ, ZX."""
    import numpy as np

    best = np.zeros(len(s))
    for k in range(PHASES):
        x, y, z, xy, yz, zx = (s * np.exp(1j * math.pi * k / PHASES)).real.T
        found = 0.5 * ((x - y) ** 2 + (y - z) ** 2 + (z - x) ** 2)
        found += 3.0 * (xy * xy + yz * yz + zx * zx)
        best = np.maximum(best, found)
    return np.sqrt(best)


def curve_places(modes_hz, hz, damping):
    """The frequencies (Hz) a curve is drawn through: evenly up to the last mode, and close together
    where a mode answers the most."""
    top = max(max(modes_hz), 1.2 * hz)
    found = {top * k / 160.0 for k in range(161)} | {hz}
    for f in modes_hz:
        for k in (0, 0.3, 0.6, 1, 1.6, 2.5, 4, 7, 12):
            found |= {f * (1 - k * damping), f * (1 + k * damping)}
    return sorted(f for f in found if 0 <= f <= top)


# -- the sentences ---------------------------------------------------------------------------------
NOTHING_SHAKES = (
    tr("Shake at a Frequency is on, but nothing pushes: add the load that swings, or let what holds the "
    "part shake (Study Settings).")
)
REST_OR_SWING = (
    tr("With Compute Preloaded Modes the loads stand still on the part, so they cannot swing too: choose "
    "What holds it shakes in Study Settings, or switch one of the two off.")
)
GRAVITY_RESTS = tr("Gravity does not swing: it is left out of the shaking (add its stress yourself).")
RANGE_LEFT_OUT = (
    tr("The frequency range is left out: the shaking needs every vibration up to twice its frequency.")
)


def turning_left_out(load):
    return tr("{load} does not swing: it is left out of the shaking.", load=load)


BUCKLED = (
    tr("The model buckles under its loads, so it cannot swing about its place: how much it shakes was "
    "not worked out.")
)
FATIGUE = (
    tr("A stress that comes back millions of times breaks a part far below its yield strength (fatigue): "
    "keep the safety factor at 3 or more.")
)
LIMITS = (
    tr("Steady shaking after the start has died away: small movements, the same damping for every "
    "vibration. Close to a vibration the damping you typed decides the size. Results are a guide, not "
    "a guarantee.")
)


def label(number, hz):
    from . import simulation_studies_core as rules

    return tr("Shaking at {frequency}", frequency=rules.hz_text(hz)) if number else tr("The same at rest")


def sentences(done, length="mm", per=1.0, stress="MPa", stress_per=1.0):
    """What the shaking means. done: the "shake" of a summary; per, stress_per: how many of the units
    shown make 1 mm and 1 MPa."""
    from . import simulation_studies_core as rules

    hz, most, rest = done["hz"], done["most"], done["rest"]
    said = {"frequency": rules.hz_text(hz), "size": "%s %s" % (fmt(most * per, 3), length)}
    if rest > 0:
        said["times"] = fmt(most / rest, 3)
    if done.get("against_holding"):
        first = (
            tr("At {frequency} the part swings up to {size} to each side, {times} times as far as under the same push "
            "at rest (against what holds it).", **said)
            if rest > 0
            else tr("At {frequency} the part swings up to {size} to each side (against what holds it).", **said)
        )
    elif rest > 0:
        first = tr("At {frequency} the part swings up to {size} to each side, {times} times as far as under the same push "
        "at rest.", **said)
    else:
        first = tr("At {frequency} the part swings up to {size} to each side.", **said)
    out = [first]
    vm = done.get("stress")
    if vm:
        said = {"stress": "%s %s" % (fmt(vm * stress_per, 3), stress)}
        if done.get("safety") is None:
            text = tr("Its highest stress is {stress}.", **said)
        elif done.get("breaks_first"):
            text = tr("Its highest stress is {stress}, {times} times below the ultimate tensile strength.",
                      times=fmt(done["safety"], 3), **said)  # fmt: skip
        else:
            text = tr("Its highest stress is {stress}, {times} times below the yield strength.",
                      times=fmt(done["safety"], 3), **said)  # fmt: skip
        out.append(tjoin(" ", [text, FATIGUE]))
    short_of = done.get("looked_to")
    if short_of:
        out.append(
            tr("TAKE CARE: its vibrations were looked for only up to {highest} (the first {count}). There can be others near "
            "{frequency}, and then it swings farther and is stressed more than shown here.",
            highest=rules.hz_text(short_of), count=done["modes"], frequency=rules.hz_text(hz))
        )
    near = done.get("nearest")
    if near:
        off = abs(near - hz) / near
        if off <= NEAR:
            out.append(
                tr("TAKE CARE: it vibrates by itself at {frequency}, so close that the damping ({damping} %) decides how far it "
                "swings. Move the two apart: stiffen the part, or change the speed.", frequency=rules.hz_text(near), damping=fmt(100.0 * done["damping"]))
            )
        elif not short_of:
            out.append(
                tr("The nearest vibration of its own is at {frequency}, {percent} % away.", frequency=rules.hz_text(near), percent=fmt(100.0 * off, 2))
            )
    return out


def state(done):
    """simulation_results_core.verdict's state of a shaking part."""
    near = done.get("nearest")
    safety = done.get("safety")
    if safety is not None and safety < 1.0:
        return "below"
    if done.get("looked_to") or (near and abs(near - done["hz"]) / near <= NEAR) or (safety is not None and safety < 3.0):
        return "meets"
    return "above"


def short(done, length="mm", per=1.0):
    from . import simulation_studies_core as rules

    return tr("Swings {size} at {frequency}", size="%s %s" % (fmt(done["most"] * per, 3), length), frequency=rules.hz_text(done["hz"]))


def setting_rows(opts):
    """[(name, value)] for the report."""
    from . import simulation_studies_core as rules

    rows = [
        (tr("Shaking at"), rules.hz_text(opts["shake_hz"])),
        (tr("Damping"), "%s %%" % fmt(opts["damping"])),
        (tr("What shakes"), dict(BY)[opts["shake_by"]]),
    ]
    if opts["shake_by"] == "holding":
        rows.append(
            (tr("How hard"), tr("{acceleration} g along {direction}", acceleration=fmt(opts["shake_g"]), direction=list(opts["shake_direction"])))
        )
    return rows
