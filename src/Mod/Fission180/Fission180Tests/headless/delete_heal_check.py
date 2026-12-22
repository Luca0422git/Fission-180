# SPDX-License-Identifier: LGPL-2.1-or-later
"""Delete Face heals the solid once (efficiency wave, S04-01): the check made before the step is
added (delete.heal) keeps its solid, and the step's build takes it instead of healing the same
shape and faces again (delete._heal_for_step). Real FreeCAD, no window; run by
Fission180Tests/unit/test_delete_heal_freecad.py. Prints "heal check BAD <what>" for every failed
check, "heal check done <n>" at the end and "heal check time ..." for the record."""


import FreeCAD as App
import Part

from Fission180Tests.headless import work_clock
from fission180 import delete

V = App.Vector
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("heal check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def plate(holes):
    shape = Part.makeBox(200, 200, 10)
    for i in range(holes):
        shape = shape.cut(Part.makeCylinder(3, 10, V(15 + (i % 12) * 15, 15 + (i // 12) * 15, 0)))
    return shape


def hole_wall(shape):
    """The name of a hole's wall (a cylinder face)."""
    for i, face in enumerate(shape.Faces, start=1):
        if type(face.Surface).__name__ == "Cylinder":
            return "Face%d" % i
    return None


class Counted:
    """Counts the real heals (OpenCASCADE's defeaturing) while a check runs."""

    def __init__(self):
        self.calls = 0
        self.heal = delete._heal

    def __enter__(self):
        def heal(shape, faces, refine=True):
            self.calls += 1
            return self.heal(shape, faces, refine)

        delete._heal = heal
        return self

    def __exit__(self, *_exc):
        delete._heal = self.heal


def check_memo():
    del delete._CHECKED[:]
    shape = plate(4)
    name = hole_wall(shape)
    faces = [shape.getElement(name)]
    with Counted() as counted:
        checked = delete.heal(shape, faces)
        built = delete._heal_for_step(shape, [shape.getElement(name)], True)
        _print(built is checked, "the step's build takes the checked solid")
        _print(counted.calls == 1, "one heal for check and build (%d)" % counted.calls)
        _print(not delete._CHECKED, "...and it is let go once taken")
        fresh = delete._heal(shape, faces, True)
        _print(
            len(fresh.Faces) == len(built.Faces) and abs(fresh.Volume - built.Volume) < 1e-9,
            "a fresh heal: the same faces and volume (%d faces)" % len(built.Faces),
        )
        delete.heal(shape, faces)
        delete._heal_for_step(shape, faces, False)
        _print(counted.calls == 4, "Refine off: healed again, not the checked solid")
        other = plate(4)
        delete._heal_for_step(other, [other.getElement(name)], True)
        _print(counted.calls == 5, "another shape alike: healed again")
        for _ in range(12):
            delete.heal(shape, faces)
        _print(
            len(delete._CHECKED) <= delete._MOST_CHECKED, "at most %d kept" % delete._MOST_CHECKED
        )
        refused = False
        try:
            delete.heal(shape, shape.Faces)
        except delete.DeleteError:
            refused = True
        _print(refused, "a refusal is still a refusal")
    del delete._CHECKED[:]


def check_run():
    doc = App.newDocument("HealCheck")
    try:
        obj = doc.addObject("Part::Feature", "Plate")
        obj.Shape = plate(6)
        doc.recompute()
        name = hole_wall(obj.Shape)
        volume = obj.Shape.Volume
        with Counted() as counted:
            made = delete.run(doc, delete.plan([(obj, name)]))
        step = made[0] if made else None
        _print(step is not None and "Invalid" not in step.State, "Delete Face made its step")
        _print(counted.calls == 1, "one heal for a Delete Face (%d)" % counted.calls)
        _print(step is not None and step.Shape.Volume > volume, "the hole is closed")
        _print(not delete._CHECKED, "nothing kept after the command")
        doc.recompute()
        _print("Invalid" not in step.State, "a later recompute builds it again")
    finally:
        App.closeDocument(doc.Name)


def time_them():
    def one(holes, memo):
        doc = App.newDocument("HealTime")
        try:
            obj = doc.addObject("Part::Feature", "Plate")
            obj.Shape = plate(holes)
            doc.recompute()
            name = hole_wall(obj.Shape)
            faces = obj.Shape.countElement("Face")
            kept = delete._heal_for_step
            if not memo:
                delete._heal_for_step = lambda shape, faces, refine: delete._heal(
                    shape, faces, refine
                )
            try:
                start = work_clock.start()
                delete.run(doc, delete.plan([(obj, name)]))
                return faces, work_clock.since(start) * 1000.0
            finally:
                delete._heal_for_step = kept
        finally:
            App.closeDocument(doc.Name)

    for holes in (50, 110):
        before = [one(holes, False)[1] for _ in range(3)]
        faces, _t = one(holes, True)
        after = [one(holes, True)[1] for _ in range(3)]
        print(
            "heal check time Delete Face on a %d-face plate: before %.0f..%.0f ms, now %.0f..%.0f ms"
            % (faces, min(before), max(before), min(after), max(after)),
            flush=True,
        )


def check_half():
    """A hole and a face that cannot go, deleted together: refused, not half done."""
    arm = Part.makeBox(80, 30, 6).fuse(Part.makeBox(6, 30, 30, V(74, 0, 6))).removeSplitter()
    arm = arm.cut(Part.makeCylinder(4, 6, V(10, 8, 0))).cut(Part.makeCylinder(4, 6, V(10, 22, 0)))
    walls = [f for f in arm.Faces if "Cylinder" in f.Surface.TypeId]
    top = [f for f in arm.Faces if abs(f.CenterOfMass.z - 36) < 1e-6]
    _print(len(delete.heal(arm, walls).Faces) == 8, "two holes go together")
    try:
        delete.heal(arm, walls + top)
        refused = False
    except delete.DeleteError:
        refused = True
    _print(refused, "two holes and the arm's end face: refused")


def main(timing=False):
    for check in (check_memo, check_run, check_half) + ((time_them,) if timing else ()):
        try:
            check()
        except Exception as exc:
            _print(False, "%s raised %s" % (check.__name__, exc))
    print("heal check done %d" % _count[0], flush=True)
