# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the AI tools say of threads: the play a cut thread has, whether two of them screw together
and at which angle (thread_mate.py), what a Thread step is in one line, and which classes there
are. Needs FreeCAD; changes nothing."""

from . import progress


def _r(value, digits=2):
    return round(float(value), digits) + 0.0


# -- one Thread step --------------------------------------------------------------------------------
def play_words(step):
    """ " Play: 0.24 mm on each flank of the thread with a standard 6g bolt." or ""."""
    from .. import thread_mate

    said = []
    for internal, name, room in thread_mate.standard_play(step):
        text = "%.2f mm on each flank with a standard %s %s" % (
            room,
            name,
            "bolt in it" if internal else "nut on it",
        )
        if text not in said:
            said.append(text)
    return " Play: %s." % "; ".join(said) if said else ""


def line(step):
    """ "M64x4 6g, cut, left-hand, its faces moved -0.2 mm (clearance 0.2)" for a list of steps."""
    from .. import thread
    from .where_words import _n, _with_unit

    size = thread.computed(step).get("designation", "") or step.Designation
    text = ("%s %s" % (size, step.ThreadClass)).strip()
    text += ", cut" if step.Modeled else ", drawn only"
    if step.LeftHanded:
        text += ", left-hand"
    moved = thread.face_offset(step) if step.Modeled else 0.0
    if not moved:
        return text
    clearance = thread.clearance(step)
    if clearance is None and len(set(thread.offsets(step))) > 1:
        return text + ", some of its faces moved"  # (values(): which, and how far)
    text += ", its faces moved %s" % _with_unit(moved)
    return text + (" (clearance %s)" % _n(clearance) if clearance else "")


def values(step, sizes):
    """The numbers of a Thread step in a list of steps that line() does not say: the step's own
    `sizes` (Change Parameters') without a face offset that follows nothing, and which faces
    were moved when it was not all of them."""
    from .. import thread

    out = dict(sizes)
    moved = out.pop("Face Offset", None)
    if type(moved) is dict:
        out["Faces Moved"] = moved
    each = thread.offsets(step) if step.Modeled else ()
    if len(set(each)) > 1:
        out["Faces Moved Each"] = dict(zip(("crest", "root", "flank", "flank 2"), each))
    return out


# -- two bodies -------------------------------------------------------------------------------------
def pairs(bodies, asked):
    """[(i, j, Mate)] of the bodies whose threads are meant for each other. `asked`: the person
    named the bodies, so that a lid lying beside its jar counts too."""
    from .. import log, thread_mate

    threaded = []
    for i, body in enumerate(bodies):
        progress.step()
        try:
            if thread_mate.threads_of(body):
                threaded.append(i)
        except Exception:
            continue
    out = []
    for n, i in enumerate(threaded):
        for j in threaded[n + 1 :]:
            progress.step("looking at which threads fit each other")
            try:
                mate = thread_mate.of(bodies[i], bodies[j])
            except Exception as exc:
                log("AI: the threads of %s and %s: %s" % (bodies[i].Label, bodies[j].Label, exc))
                continue
            if mate is not None and (asked or mate.apart == 0.0):
                out.append((i, j, mate))
    return out


def move_call(body, mate):
    """The move_copy arguments that turn `body` (the second one) to where the threads mesh, or
    None for an axis that is none of X, Y, Z."""
    names = [n for n, v in zip("xyz", mate.axis) if abs(abs(v) - 1.0) < 1e-9]
    if not names:
        return None
    call = {"bodies": [body.Name], "r" + names[0]: _r(mate.turn, 1)}
    beside = [v for n, v in zip("xyz", mate.at) if n != names[0]]
    if any(abs(v) > 1e-6 for v in beside):
        call["pivot"] = [_r(v, 6) for v in mate.at]
    return call


def row(first, second, mate, rest=None):
    """{"bodies", "screws_on", "play_mm", "turn_deg", "move_copy"...} of a pair."""
    out = {"bodies": [first.Name, second.Name], "screws_on": not mate.why and not rest}
    if mate.why:
        out["why_not"] = mate.why
        return out
    out["play_mm"] = _r(mate.flank, 3)
    if mate.turn is not None:
        out["meshes_as_it_stands"] = mate.meshes
        if not mate.meshes:
            out["turn_deg"] = _r(mate.turn, 1)
            call = move_call(second, mate)
            if call:
                out["move_copy"] = call
            else:
                out["axis"] = {"through": [_r(v, 4) for v in mate.at],
                               "direction": [_r(v, 6) for v in mate.axis]}  # fmt: skip
    if rest is not None:
        out["overlap_there_mm3"] = _r(rest, 3)
    return out


def words(first, second, mate, rest=None):
    """One line: " Jar and Lid screw together (M64x4): 0.24 mm play on each flank. ..." """
    both = "%s and %s" % (first.Label, second.Label)
    if mate.why:
        return " The threads of %s do not go together: %s." % (both, mate.why)
    text = " The threads of %s fit (%s): %.2f mm play on each flank" % (
        both,
        mate.size(),
        mate.flank,
    )
    if mate.apart is None:
        return text + "; their axes are at an angle, so they cannot be screwed as they stand."
    if mate.turn is None:
        return text + "; their axes lie %.4g mm apart: put them in line first." % mate.apart
    if not mate.engaged:
        text += "; they do not reach each other along the axis yet"
    if mate.meshes:
        return text + ", and they mesh as they stand."
    call = move_call(second, mate)
    how = "%.1f deg about its axis" % mate.turn
    if call:
        turned = " ".join("%s %s" % (k, v) for k, v in call.items() if k != "bodies")
        how = "%.1f deg (move_copy %s)" % (mate.turn, turned)
    text += "; as they stand only the angle is wrong: %s turned %s meshes" % (second.Label, how)
    if rest is None:
        return text + "."
    if rest > 0:
        return text + ", but there other parts of them still overlap, %.4g mm3." % rest
    return text + ", and there nothing overlaps."


def overlap_when_meshed(shape, other, mate):
    """The mm3 the bodies (overlap_look.of_body) share once the second one is turned to the right angle."""
    from .. import analysis

    turned = other[0], mate.placement().multiply(other[1])
    return analysis.interference([("a", shape), ("b", turned)], threads={(0, 1): False})


# -- what may be asked ------------------------------------------------------------------------------
class NotOffered(ValueError):
    """A class, a direction or a clearance there is none of; the message names the ones there are."""


def checked(options, standard, modeled):
    """The thread options given by a call, spelled as Fission 180 has them. "loosest" was stored as
    a class and changed nothing, with "Done" (2026-12-22). Raises NotOffered."""
    from .. import thread_tables as tables

    out = dict(options)
    if "standard" in out and (str(out["standard"]), True) not in tables.CLASSES:
        known = sorted({name for name, _inside in tables.CLASSES})
        raise NotOffered("standard is %s, not %r." % (" or ".join(known), out["standard"]))
    if out.get("thread_class") and (standard, True) in tables.CLASSES:
        inside, outside = tables.classes(standard, True), tables.classes(standard, False)
        given = str(out["thread_class"]).strip()
        found = [name for name in inside + outside if name == given] or [
            name for name in inside + outside if name.lower() == given.lower()
        ]
        if not found:
            raise NotOffered(
                "there is no thread class %r. In a hole: %s; on a shaft: %s. For room in a "
                "printed thread give clearance (mm) instead."
                % (given, ", ".join(inside), ", ".join(outside))
            )
        out["thread_class"] = found[0]
    if out.get("direction") not in (None, "right", "left"):
        raise NotOffered("direction is right or left, not %r." % out["direction"])
    if out.get("clearance") and not modeled:
        raise NotOffered("clearance needs modeled: true (a drawn thread has no faces to move).")
    return out
