# SPDX-License-Identifier: LGPL-2.1-or-later
"""Offset Face and Press Pull on the faces of a modeled thread (the usual way to give a printed
thread its clearance: every face of it -0.2 mm). No Qt here.

The faces of a thread are not moved by the kernel: a slab between two helicoids that nearly
coincide kept OpenCASCADE busy for a quarter of an hour (the lid of a jar, M64x4). The Thread
step makes its thread again with the sides moved (thread_core.moved_profile), which takes as
long as the thread itself, also when other steps follow it: they are worked out again on the
new thread. So a pull of a thread's faces is a change of the Thread step (its FaceOffset), and
no step of its own in the timeline.

All the faces together, or some: only the flanks, the flanks and the crest... A side that lies
in several faces (one per turn in older designs) moves as a whole, and so do all the threads of
one Thread step.
"""

import json

from . import thread
from . import thread_core as core
from .i18n import tr

SIDE_WORDS = {"crest": "crest", "root": "root", "lower": "flank", "upper": "flank"}


class Found:
    """What find() found: the Thread `step`, the `sides` the picked faces are (in
    thread_core.SIDES' order; all of them when every side of the thread is picked)."""

    def __init__(self, step, sides, threads):
        self.step, self.sides, self.threads = step, sides, threads

    @property
    def whole(self):
        return self.sides == core.SIDES

    def words(self):
        return words(self.sides)


# what the dialog offers (one flank alone only when just that one was picked)
CHOICES = (
    core.SIDES,
    ("lower", "upper"),
    ("crest", "lower", "upper"),
    ("root", "lower", "upper"),
    ("crest",),
    ("root",),
)
ThreadError = thread.ThreadError


# (the crest, the root, how many flanks): (title, words)
_WORDS = {
    (True, True, 2): (tr("All faces"), tr("all its faces")),
    (True, True, 1): (tr("Crest and root and one flank"), tr("its crest and root and one flank")),
    (True, True, 0): (tr("Crest and root"), tr("its crest and root")),
    (True, False, 2): (tr("Crest and flanks"), tr("its crest and flanks")),
    (True, False, 1): (tr("Crest and one flank"), tr("its crest and one flank")),
    (True, False, 0): (tr("Crest"), tr("its crest")),
    (False, True, 2): (tr("Root and flanks"), tr("its root and flanks")),
    (False, True, 1): (tr("Root and one flank"), tr("its root and one flank")),
    (False, True, 0): (tr("Root"), tr("its root")),
    (False, False, 2): (tr("Flanks"), tr("its flanks")),
    (False, False, 1): (tr("One flank"), tr("its one flank")),
}


def _picked(sides):
    return "crest" in sides, "root" in sides, sum(1 for side in sides if SIDE_WORDS[side] == "flank")


def title(sides):
    """ "All faces", "Crest and flanks", "One flank": in a list to choose from."""
    return _WORDS[_picked(sides)][0]


def words(sides):
    """ "all its faces", "its flanks", "its crest and one flank"."""
    return _WORDS[_picked(sides)][1]


class MixedFaces(thread.ThreadError):
    """Faces of a thread picked together with others."""


def _modeled(tip):
    """[(modeled Thread step, where its coordinates lie in tip's)], from tip back."""
    from . import move

    found, seen, step, place = [], set(), tip, None
    while step is not None and step.Name not in seen:
        seen.add(step.Name)
        if thread.is_thread(step):
            if step.Modeled:
                found.append((step, place))
        elif move.is_move(step) and not move.is_copy(step):
            try:  # a Move of the body after the thread took the thread along
                options, _steps = move.read(step)
                frame = thread.owner_body(step).getGlobalPlacement()
                moved = move.local_movement(move.transform(options), frame)
                place = moved if place is None else place.multiply(moved)
            except Exception:
                return found
        step = getattr(step, "BaseFeature", None)
    return found


def _points(face):
    """Points of the face's surface, spread over it."""
    u0, u1, v0, v1 = face.ParameterRange
    return [
        face.valueAt(u0 + (u1 - u0) * a, v0 + (v1 - v0) * b)
        for a, b in ((0.5, 0.5), (0.27, 0.31), (0.71, 0.37), (0.33, 0.77), (0.64, 0.69))
    ]


def side_of(layouts, face, place=None):
    """The side (thread_core.SIDES) of one of the threads (thread.layouts) `face` is, or ""."""
    try:
        if face.Surface.__class__.__name__ == "Plane":
            return ""
        points = _points(face)
    except Exception:
        return ""
    if place is not None:
        back = place.inverse()
        points = [back.multVec(p) for p in points]
    for lay in layouts:
        sides = {lay.side_at(p) for p in points}
        if len(sides) == 1 and "" not in sides:
            return sides.pop()
    return ""


def _holes_thread(tip, faces):
    """The tapped Hole step (PartDesign::Hole, its thread modeled) that made one of these
    faces, or None. Its thread is FreeCAD's own: no step here can move its sides."""
    import Part

    from . import kernel_limit

    faces = [face for face in faces if kernel_limit.winds(face)]
    seen, step = set(), tip
    while faces and step is not None and step.Name not in seen:
        seen.add(step.Name)
        base = getattr(step, "BaseFeature", None)
        if step.TypeId == "PartDesign::Hole" and step.Threaded and step.ModelThread:
            sides = [face for face in step.Shape.Faces if kernel_limit.winds(face)]
            for face in faces:
                spot = Part.Vertex(_points(face)[0])
                if any(side.distToShape(spot)[0] < 1e-5 for side in sides):
                    if base is None or base.Shape.distToShape(spot)[0] < 1e-9:  # (cut there)
                        return step
        step = base
    return None


def find(tip, faces):
    """The Found thread whose faces `faces` are (faces of the shape of `tip`, the thread or a
    step after it), or None when they are no thread's. Raises MixedFaces when only some are."""
    for step, place in _modeled(tip):
        try:
            layouts = thread.layouts(step)
        except Exception:
            continue
        sides = [side_of(layouts, face, place) for face in faces]
        if not any(sides):
            continue
        if not all(sides):
            raise MixedFaces(
                tr("Some of these faces are the thread of {step} and some are not: move the thread's "
                "faces on their own, and the others in a step of their own.", step=step.Label)
            )
        picked = {side for side in sides if side}
        if len(picked) < len(core.SIDES):
            there = {side_of(layouts, face, place) for face in tip.Shape.Faces}
            if picked >= there - {""}:  # (a sharp thread has no crest or root to pick)
                picked = set(core.SIDES)
        return Found(step, tuple(s for s in core.SIDES if s in picked), len(layouts))
    hole = _holes_thread(tip, faces)
    if hole is not None:
        raise thread.ThreadError(
            tr("These faces are the thread {step} cuts itself, which cannot be moved. Turn off Modeled "
            "in that hole, put a Thread (Modeled) on its wall, and move the faces of that "
            "thread.", step=hole.Label)
        )
    return None


def aim(step, sides):
    """Make FaceOffset the distance of these sides: what it was for other ones is kept in
    SideOffsets. Returns the distance they are moved by now."""
    sides = tuple(s for s in core.SIDES if s in sides)
    if thread.offset_sides(step) != sides:
        now = dict(zip(core.SIDES, thread.offsets(step)))
        if step.ExpressionEngine:
            step.setExpression("FaceOffset", None)
        together = {round(now[s], 9) for s in sides}
        shared = now[sides[0]] if len(together) == 1 else 0.0  # (moved alike: one number again)
        kept = {s: now[s] - (shared if s in sides else 0.0) for s in core.SIDES}
        kept = {s: value for s, value in kept.items() if abs(value) > 1e-12}
        step.SideOffsets = json.dumps(kept, sort_keys=True) if kept else ""
        step.OffsetSides = "" if sides == core.SIDES else ",".join(sides)
        step.FaceOffset = shared
    return thread.face_offset(step)


def state(step):
    """What aim() and pull() change of a Thread step, for put_back()."""
    formula = [text for path, text in step.ExpressionEngine if path == "FaceOffset"]
    return (
        step.OffsetSides,
        step.SideOffsets,
        step.FaceOffset.Value,
        formula[0] if formula else None,
    )


def put_back(step, was):
    step.OffsetSides, step.SideOffsets = was[0], was[1]
    step.setExpression("FaceOffset", was[3])
    if was[3] is None:
        step.FaceOffset = was[2]


def pull(found, distance):
    """Move the sides found by `distance` more (positive: out of the material), as Press Pull
    moves faces from where they are. The caller recomputes."""
    step, now = found.step, aim(found.step, found.sides)
    followed = [text for path, text in step.ExpressionEngine if path == "FaceOffset"]
    LAST.update(step=step.Name, before=now, formula=followed[0] if followed else "")
    if followed:  # (it goes on following its parameter)
        step.setExpression("FaceOffset", "(%s) + (%r mm)" % (followed[0], float(distance)))
    else:
        step.FaceOffset = now + float(distance)
    return step


LAST = {}  # the last pull(): where the faces were, for follow()


def follow(step, formula):
    """The distance of the last pull() of this step was a formula (FreeCAD's spelling): its faces
    follow the formula from now on. False when it was another step's."""
    if LAST.get("step") != step.Name:
        return False
    before = LAST["formula"] or ("%r mm" % LAST["before"] if abs(LAST["before"]) > 1e-12 else "")
    step.setExpression("FaceOffset", "(%s) + (%s)" % (before, formula) if before else formula)
    LAST.clear()
    return True
