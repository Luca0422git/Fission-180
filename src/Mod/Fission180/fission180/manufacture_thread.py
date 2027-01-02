# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE > 2D > Thread: which thread a hole or a boss takes and how deep the thread mill
goes (no FreeCAD; unit tested in test_manufacture_thread.py). The moves are FreeCAD's
(Path.Op.ThreadMilling: half turns that rise one pitch a turn, passes that each take the same
area), driven by numbers worked out here.

The basic 60 degree profile (ISO 68-1, ASME B1.1), H = sqrt(3) / 2 x pitch:
- in a hole the groove's sharp corner is H / 8 outside the major radius;
- on a boss it is H / 4 inside the minor radius (major radius - 5 / 8 H).
A cutter with a flat tip `w` wide cuts the same flanks when it stops w x sqrt(3) / 2 short of
that corner. FreeCAD 1.1.4 goes that much too far instead on an outside thread
(ThreadMilling.threadRadii subtracts the crest on both sides), so it is given a sharp tool and
the diameters that make it stop where it should (freecad_diameters)."""

import math

from . import thread_tables as tables
from .i18n import tr, trn

HALF_SQRT3 = math.sqrt(3.0) / 2.0
MAX_PASSES = 20
MAX_STARTS = 8  # threads side by side in one hole (Do Multiple Threads)
AUTO, CUSTOM = "auto", "custom"
HANDS = (("right", tr("Right hand")), ("left", tr("Left hand")))


class ThreadError(ValueError):
    """The sentence for the person."""


def _parallel():
    return [d for d in tables.all_designations() if d.standard in ("iso", "ansi")]


def choices():
    """[(key, title)] of the dialog's Thread list."""
    named = sorted(_parallel(), key=lambda d: (d.standard != "iso", d.diameter, -d.pitch))
    return [(AUTO, tr("From the hole or boss")), (CUSTOM, tr("Custom", about="a thread with its own sizes"))] + [
        (d.label, d.label) for d in named
    ]


def named(label):
    for d in _parallel():
        if d.label == label:
            return d
    return None


def detect(diameter, internal):
    """The standard thread a face of this diameter is ready for, or None: a hole at the
    thread's tap drill or minor diameter (within a tenth of its pitch), a boss at its major
    diameter (up to 0.15 pitch thinner). The nearest; ISO coarse first among equals."""
    best = None
    for d in _parallel():
        if internal:
            gap = min(abs(diameter - d.drill), abs(diameter - d.minor()))
            fits = gap <= 0.1 * d.pitch + 1e-6
        else:
            gap = abs(diameter - d.diameter)
            fits = -0.15 * d.pitch - 1e-6 <= diameter - d.diameter <= 0.02 * d.pitch + 1e-6
        if not fits:
            continue
        if d.standard != "iso" and gap > 0.03:
            continue  # (an inch thread only where the size is its own: no surprise in mm)
        order = tables.SERIES[d.standard].index(d.series)
        rank = (round(gap / 0.03), d.standard != "iso", order, gap)
        if best is None or rank < best[0]:
            best = (rank, d)
    return best[1] if best else None


def cut(passes, diameter, internal, tip_width=0.0):
    """What the options ask for on a hole (internal) or boss of `diameter`: {"label", "pitch",
    "depth": how far the tip goes into the face, "internal", "left"}; ThreadError with why."""
    wanted = passes.get("thread") or AUTO
    left = passes.get("hand") == "left"
    if wanted == CUSTOM:
        pitch = float(passes.get("thread_pitch") or 0.0)
        offset = float(passes.get("pitch_diameter_offset") or 0.0)
        if pitch <= 0.0:
            raise ThreadError(tr("The Thread Pitch must be more than 0."))
        if offset <= 0.0:
            raise ThreadError(tr("The Pitch Diameter Offset must be more than 0."))
        depth = offset / 2.0
        if tip_width >= pitch:
            raise ThreadError(
                tr("The thread mill's tip is wider than the pitch: pick a finer one.")
            )
        return {"label": "", "pitch": pitch, "depth": depth, "internal": internal, "left": left}
    d = detect(diameter, internal) if wanted == AUTO else named(wanted)
    if d is None:
        if wanted != AUTO:
            raise ThreadError(tr("Fission 180 knows no thread called {name}.", name=wanted))
        raise ThreadError(
            tr(
                "The {diameter} mm hole is ready for no standard thread: drill it to a thread's tap "
                "drill size. Or choose the thread, or Custom, on the Passes tab.",
                diameter=_fmt(diameter),
            )
            if internal
            else tr(
                "The {diameter} mm boss is ready for no standard thread: a boss has the thread's own "
                "diameter. Or choose the thread, or Custom, on the Passes tab.",
                diameter=_fmt(diameter),
            )
        )
    height = HALF_SQRT3 * d.pitch
    widest = d.pitch / (8.0 if internal else 4.0)
    if tip_width > widest + 1e-9:
        raise ThreadError(
            tr(
                "The thread mill's tip is {width} mm wide: {thread} needs one of at most {most} mm.",
                width=_fmt(tip_width),
                thread=d.label,
                most=_fmt(widest),
            )
        )
    flat = tip_width * HALF_SQRT3
    if internal:
        depth = d.diameter / 2.0 + height / 8.0 - flat - diameter / 2.0
        if diameter < d.minor() - 0.05 * d.pitch or diameter > d.diameter - 0.05 * d.pitch:
            raise ThreadError(
                tr(
                    "{thread} needs a hole of {drill} mm (its tap drill); the picked one is {diameter} mm.",
                    thread=d.label,
                    drill=_fmt(d.drill),
                    diameter=_fmt(diameter),
                )
            )
    else:
        depth = diameter / 2.0 - (d.minor() / 2.0 - height / 4.0 + flat)
        if not d.minor() + 0.05 * d.pitch <= diameter <= d.diameter + 0.02 * d.pitch:
            raise ThreadError(
                tr(
                    "{thread} needs a boss of {wanted} mm; the picked one is {diameter} mm.",
                    thread=d.label,
                    wanted=_fmt(d.diameter),
                    diameter=_fmt(diameter),
                )
            )
    return {
        "label": d.label,
        "pitch": d.pitch,
        "depth": depth,
        "internal": internal,
        "left": left,
    }


def starts(passes):
    """How many threads lie side by side (Do Multiple Threads): 1 for the usual one."""
    return int(passes.get("thread_starts") or 1) if passes.get("multiple_threads") else 1


def pass_depths(passes, depth):
    """How far the tip goes into the face on each time round: "every pass takes the same
    amount" (no stepover: FreeCAD's rule, depth x sqrt(k / n)), or each `thread_stepover` less
    deep than the next; the last once more with Repeat Finishing Pass."""
    count = max(1, int(passes.get("thread_passes") or 1))
    step = float(passes.get("thread_stepover") or 0.0)
    if step > 0.0 and count > 1:
        if (count - 1) * step >= depth - 1e-9:
            raise ThreadError(
                trn(
                    "{n} pass {step} mm apart starts outside the face: the thread is only {depth} mm deep. Use fewer passes or a smaller Stepover.",
                    "{n} passes {step} mm apart start outside the face: the thread is only {depth} mm deep. Use fewer passes or a smaller Stepover.",
                    count, step=_fmt(step), depth=_fmt(depth),
                )
            )
        depths = [depth - step * (count - 1 - k) for k in range(count)]
    else:
        depths = [depth * math.sqrt((k + 1.0) / count) for k in range(count)]
    if passes.get("repeat_finish"):
        depths.append(depths[-1])
    return depths


def problems(found, tool, diameter, length):
    """Why this thread mill cannot cut it: [sentences]. `length`: how long the thread is."""
    out = []
    size = float(tool["diameter"])
    neck = float(tool.get("neck_diameter") or 0.0)
    own = float(tool.get("pitch") or 0.0)
    if found["internal"] and size >= diameter - 1e-6:
        out.append(
            tr(
                "The thread mill ({size} mm) does not fit into the {diameter} mm hole: pick a smaller one.",
                size=_fmt(size),
                diameter=_fmt(diameter),
            )
        )
        return out
    if own > 0.0 and abs(own - found["pitch"]) > 1e-3:
        out.append(
            tr(
                "This thread mill cuts a pitch of {pitch} mm only, the thread has {wanted} mm: pick another one.",
                pitch=_fmt(own),
                wanted=_fmt(found["pitch"]),
            )
        )
    if neck > 0.0 and (size - neck) / 2.0 < found["depth"] - 1e-6:
        out.append(
            tr(
                "The thread is {depth} mm deep, but the thread mill's teeth stand out only {teeth} mm from its "
                "neck: pick one with a thinner neck.",
                depth=_fmt(found["depth"]),
                teeth=_fmt((size - neck) / 2.0),
            )
        )
    shaft = float(tool.get("shaft_diameter") or 0.0)
    room = size - 2.0 * found["depth"]  # (the shank as far from the face as it may be)
    if shaft > room + 1e-6 and length > float(tool["shoulder_length"]) + 1e-6:
        out.append(
            tr(
                "The thread is {length} mm long, but the thread mill's neck reaches only {reach} mm: its shank "
                "would hit the part.",
                length=_fmt(length),
                reach=_fmt(tool["shoulder_length"]),
            )
        )
    return out


def freecad_diameters(diameter, depth, internal):
    """(MajorDiameter, MinorDiameter) that make FreeCAD's ThreadMilling start at the face and
    stop with a sharp tool's tip `depth` into it. Its height is H = 0.8 (major - minor); it
    goes to major / 2 + H / 8 in a hole, to minor / 2 - H / 4 on a boss."""
    face = diameter / 2.0
    if internal:
        return ((face + depth) + 0.1 * diameter) / 0.6, diameter
    return diameter, ((face - depth) + 0.2 * diameter) / 0.7


def _fmt(value):
    return ("%.3f" % float(value)).rstrip("0").rstrip(".")
