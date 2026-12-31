# SPDX-License-Identifier: LGPL-2.1-or-later
"""Thicken's walls round several faces (thick_rim.py), and calls OpenCASCADE never comes back from. Run by
Fission180Tests/unit/test_thick_rim_freecad.py. Each check prints "thick rim OK|BAD <what>", the last line "thick rim
done <n> checks, <m> bad"."""

import contextlib
import itertools
import time

import FreeCAD as App
import Part

V = App.Vector
CHECKS = []


def _print(ok, what):
    CHECKS.append(bool(ok))
    print("\nthick rim %s %s" % ("OK" if ok else "BAD", what), flush=True)


@contextlib.contextmanager
def counted(module, name):
    calls, real = [], getattr(module, name)

    def count(*args, **kwargs):
        calls.append(args)
        return real(*args, **kwargs)

    setattr(module, name, count)
    try:
        yield calls
    finally:
        setattr(module, name, real)


def _clean(solid):
    """What is wrong with it, "" for nothing: also faces that run through each other, and corners beside their edges."""
    if len(solid.Solids) != 1 or not solid.isValid() or not solid.Shells[0].isClosed():
        return "not one closed solid"
    loose = max(corner.Tolerance for corner in solid.Vertexes)
    if loose > 1e-4:
        return "a corner with a tolerance of %.3g mm" % loose
    try:
        solid.Solids[0].check(True)
    except Exception as exc:
        return " ".join(str(exc).split())[:120]
    return ""


def _face(shape, *way):
    """The flat face farthest that way."""
    way = V(*way)
    flat = [f for f in shape.Faces if f.Surface.TypeId == "Part::GeomPlane" and f.normalAt(0, 0).dot(way) > 0.999]
    return max(flat, key=lambda f: f.CenterOfMass.dot(way))


def _slabs(faces, depth):
    """What sides that meet at outward corners become inwards: each pushed in, together."""
    slabs = [f.extrude(f.normalAt(0, 0) * depth) for f in faces]
    return slabs[0].fuse(slabs[1:]).Volume


def _hexagon(across=12.0, high=10.0):
    corners = [V(across, 0, 0)]
    turn = App.Rotation(V(0, 0, 1), 60)
    for _ in range(6):
        corners.append(turn.multVec(corners[-1]))
    corners[-1] = corners[0]
    return Part.Face(Part.makePolygon(corners)).extrude(V(0, 0, high)).Solids[0]


def _pebble(holed=False):
    """A plate 10 high with a free-form outline; `holed`: a hole across it through its free-form side."""
    curve = Part.BSplineCurve()
    curve.interpolate([V(20, 0, 0), V(8, 14, 0), V(-15, 10, 0), V(-18, -9, 0), V(6, -13, 0)], PeriodicFlag=True)
    plate = Part.Face(Part.Wire([curve.toShape()])).extrude(V(0, 0, 10))
    if holed:
        plate = plate.cut(Part.makeCylinder(3, 200, V(-100, 1, 5), V(1, 0, 0)))
    return plate.Solids[0]


def _round_it(plate):
    """Its top, its bottom and the free-form side."""
    side = [f for f in plate.Faces if f.Surface.TypeId not in ("Part::GeomPlane", "Part::GeomCylinder")]
    return side + [_face(plate, 0, 0, 1), _face(plate, 0, 0, -1)]


def three_sides():
    """Three sides of a plain box never came back 2, 3 or 4 mm inwards, or were refused, by the order of the picks."""
    from fission180 import surface_geom, thick_rim

    box = Part.makeBox(40, 24, 10)
    sides = [_face(box, -1, 0, 0), _face(box, 0, 0, -1), _face(box, 0, 0, 1)]
    with counted(thick_rim, "by_freecad") as theirs:
        for picks in itertools.permutations(sides):
            wrong = []
            for t in (-4, -3, -2, -1, 1, 2, 5):
                part = surface_geom.thicken(list(picks), t)
                outside, inside = (40 + max(t, 0)) * 24 * (10 + 2 * max(t, 0)), (40 + min(t, 0)) * 24 * (10 + 2 * min(t, 0))
                if abs(part.Volume - (outside - inside)) > 1e-6 or _clean(part):
                    wrong.append((t, part.Volume, _clean(part)))
            order = [sides.index(f) for f in picks]
            _print(not wrong, "three sides of a box, picked %s, thickened by 7 sizes %s" % (order, wrong or ""))
        both = surface_geom.thicken(sides, 3, "symmetric")
        want = 41.5 * 24 * 13 - 38.5 * 24 * 7
        _print(abs(both.Volume - want) < 1e-6 and not _clean(both), "and both ways (%.3f of %.3f)" % (both.Volume, want))
    _print(not theirs, "none of them left to OpenCASCADE's walls (%d)" % len(theirs))
    one = surface_geom.thicken(sides[:1], 2)
    _print(abs(one.Volume - 480) < 1e-6, "one side alone, as before")
    away = [_face(box, 0, 0, 1), _face(box, 1, 0, 0), _face(box, 0, 1, 0), _face(box, -1, 0, 0), _face(box, 0, -1, 0)]
    cap = surface_geom.thicken(away, 2, thicken_type="rounded")
    _print(not _clean(cap) and cap.Volume < 44 * 28 * 12 - 9600, "a cap, its corners rounded (%.2f)" % cap.Volume)


def corners():
    """Where two faces do not meet the rim squarely their moved edges end beside each other: OpenCASCADE put one corner
    between them, with a tolerance over the gap."""
    from fission180 import kernel_offset, surface_geom, thick_rim

    hexagon = _hexagon()
    side = max(hexagon.Faces, key=lambda f: f.CenterOfMass.y)
    for t in (-2.0, 1.0):
        picks = [side, _face(hexagon, 0, 0, -1)]
        shell = surface_geom.shells_or_faces(surface_geom.sew(picks))[0]
        moved = kernel_offset.sharp(shell, t)
        loose = max(v.Tolerance for v in moved.Vertexes)
        part = surface_geom.thicken(picks, t)
        _print(not _clean(part), "a hexagon's side and bottom by %g mm %s (their corner is %.2f mm wide)" % (t, _clean(part), loose))
        flat = all(f.Surface.TypeId == "Part::GeomPlane" for f in part.Faces)
        _print(flat, "%g mm: every face of it is flat, a sketch can be put on it" % t)
        # each face with its own walls, square to it: more than that only in the corner between them
        least = sum(f.Area for f in picks) * abs(t) - side.Length * t * t
        _print(least < part.Volume < least + side.Length * t * t * 2, "%g mm: %.2f mm3" % (t, part.Volume))
    # a rounded one: the shared edge is an arc
    rod = Part.makeCylinder(12, 10).cut(Part.makeBox(30, 30, 30, V(-15, 7, -1))).Solids[0]
    picks = [f for f in rod.Faces if f.Surface.TypeId == "Part::GeomCylinder"] + [_face(rod, 0, 0, 1)]
    part = surface_geom.thicken(picks, 2)
    _print(not _clean(part), "a rod with a flat, its round and its top %s" % _clean(part))
    _print(thick_rim.LOOSE >= max(v.Tolerance for v in part.Vertexes), "no corner of it is loose")


def over_each_other():
    """A side with a slot in it, the slot's own side and the top: two walls lie in one plane there."""
    from fission180 import surface_geom

    block = Part.makeBox(30, 20, 20).cut(Part.makeBox(30, 6, 15, V(0, 9, 5))).Solids[0]
    left = _face(block, -1, 0, 0)
    own = next(f for f in block.Faces if f.normalAt(0, 0).y > 0.999 and abs(f.CenterOfMass.y - 9) < 1e-6)
    top = min((f for f in block.Faces if f.normalAt(0, 0).z > 0.999 and f.CenterOfMass.z > 19), key=lambda f: f.CenterOfMass.y)
    part = surface_geom.thicken([top, left, own], -3)
    want = _slabs([top, left, own], -3)
    _print(not _clean(part), "a side with a slot, the slot's side and the top %s" % _clean(part))
    _print(abs(part.Volume - want) < 1e-6, "as thick as asked (%.3f of %.3f)" % (part.Volume, want))


def never_ends():
    """A free-form plate with a hole across it, moved in by exactly half its height: OpenCASCADE goes round for ever."""
    from fission180 import kernel_offset, surface_geom, tries_outside
    from fission180.surface_core import SurfaceError

    _print(kernel_offset.flats(Part.makeBox(1, 2, 3)) == (), "a box is not asked about")
    plate = _pebble(True)
    picks = _round_it(plate)
    shell = surface_geom.shells_or_faces(surface_geom.sew(picks))[0]
    _print([round(d, 6) for d in kernel_offset.flats(shell)] == [10.0], "the two flat sides, 10 mm apart")
    if tries_outside.warm() is None:
        _print(False, "no command-line FreeCAD found beside this one")
        return
    soon, kernel_offset.SOON_S[0] = kernel_offset.SOON_S[0], 1.5
    try:

        def said(make, *args):
            try:
                return "made %.1f" % make(picks, *args).Area
            except SurfaceError as exc:
                return str(exc)

        asked = tries_outside.STATE["asked"]
        near = said(surface_geom.thicken, -1.0)
        _print(near.startswith("made") and tries_outside.STATE["asked"] == asked, "1 mm thick: %s, not asked about" % near)
        with tries_outside.no_wait() as waiting:
            first = said(surface_geom.offset_faces, -5.0)
        _print(len(waiting) == 1, "5 mm in a dialog's build: it does not stand still for it")
        key, question = waiting[-1]
        until = time.monotonic() + 600  # (against a hang of the check itself)
        while question.answer() is None and time.monotonic() < until:
            time.sleep(0.01)  # (the pace of looking, as the dialog's)
        _print(tries_outside.heard(key, question.answer()), "the program beside this one says what became of it")
        first = said(surface_geom.offset_faces, -5.0)
        _print("never ends" in first, "5 mm offset: %s" % first)
        asked = tries_outside.STATE["asked"]
        again = said(surface_geom.offset_faces, -5.0)
        _print(again == first and tries_outside.STATE["asked"] == asked, "once more: it is known")
        thick = said(surface_geom.thicken, -5.0)
        _print("never ends" in thick, "5 mm thick: %s" % thick)
        # (on a headset there is no other program)
        tries_outside._FATE.clear()
        tries_outside.close()
        tries_outside.FORCE[0] = False
        alone = said(surface_geom.offset_faces, -5.0)
        _print("never ends" in alone, "without a program beside this one it is refused at once")
    finally:
        tries_outside.FORCE[0] = None
        kernel_offset.SOON_S[0] = soon
        tries_outside._FATE.clear()


def saved():
    """A step of a design from before keeps the walls, and the names, it was made with, while that way ends."""
    from fission180 import bodies, kernel_offset, surface, thick_rim, tries_outside

    doc = App.newDocument("rim")
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 24, 10
        doc.recompute()
        names = ["Face%d" % (1 + i) for i, f in enumerate(box.Shape.Faces) if f.CenterOfMass.x < 1 or f.normalAt(0, 0).z]
        step = surface.build("thicken", {"refs": [(box, name) for name in names]}, {"thickness": -1.0, "operation": "new_body"})
        doc.recompute()
        _print(abs(step.Shape.Volume - 2112) < 1e-6, "a new step (%.3f)" % step.Shape.Volume)
        meta = bodies.load_meta(step, surface.META)
        _print(meta.get(surface.RIM) is True, "it knows that its walls are made here")
        faces = [f.CenterOfMass for f in step.Shape.Faces]
        with counted(thick_rim, "by_freecad") as theirs:
            step.touch()
            doc.recompute()
        _print(not theirs, "and stays so")
        bodies.save_meta(step, surface.META, {surface.RIM: None})  # (as an earlier version made it)
        with counted(thick_rim, "by_freecad") as theirs, counted(thick_rim, "solid") as own:
            step.touch()
            doc.recompute()
        _print((len(theirs), len(own)) == (1, 0) and step.isValid(), "a step from before: as it was made (%d, %d)" % (len(theirs), len(own)))
        now = [f.CenterOfMass for f in step.Shape.Faces]
        same = len(now) == len(faces) and all((a - b).Length < 1e-6 for a, b in zip(now, faces))
        _print(same, "its faces are the same ones, in the same order")
        if tries_outside.warm() is None:
            _print(False, "no command-line FreeCAD found beside this one")
            return
        soon, kernel_offset.SOON_S[0] = kernel_offset.SOON_S[0], 1.5
        try:
            setattr(step, surface.NUMBERS["thicken"]["thickness"], -2.0)
            doc.recompute()
            _print(step.isValid() and abs(step.Shape.Volume - 4128) < 1e-6, "2 mm, where that way never ends: made here (%.3f)" % step.Shape.Volume)
        finally:
            kernel_offset.SOON_S[0] = soon
    finally:
        App.closeDocument(doc.Name)


def main():
    for check in (three_sides, corners, over_each_other, never_ends, saved):
        try:
            check()
        except Exception as exc:
            import traceback

            _print(False, "%s: %r %s" % (check.__name__, exc, traceback.format_exc().splitlines()[-3:]))
    print("\nthick rim done %d checks, %d bad" % (len(CHECKS), CHECKS.count(False)), flush=True)
