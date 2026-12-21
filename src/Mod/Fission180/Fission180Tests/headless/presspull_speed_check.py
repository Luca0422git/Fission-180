# SPDX-License-Identifier: LGPL-2.1-or-later
"""Press Pull's faster face bookkeeping gives the same answers as before (efficiency wave,
S10-04 Tangent Chain by edge hash codes, S10-11 surfaces compared as plain numbers, S10-12 the
clicked face read once). Real FreeCAD, no window; run by
Fission180Tests/unit/test_presspull_speed_freecad.py. The code as it was before those changes
is kept below (OLD_*) and both are run on the same parts: filleted plates with holes, every face
of them as the start of a Tangent Chain, every pair of faces compared, clicks on the preview of
a pull. Prints "presspull check BAD <what>" for every difference and "presspull check done <n>"
at the end; "presspull check time <what> old <ms> new <ms>" for the record."""

import math

import FreeCAD as App
import Part

from Fission180Tests.headless import work_clock
from fission180 import presspull_core as pp

V = App.Vector
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("presspull check %s %s" % ("ok" if ok else "BAD", what), flush=True)


# -- the code before the change (presspull_core.py at 84fcd3ad7e) ---------------------------------
def OLD_tangent_chain(shape, names):
    faces = shape.Faces
    index = {"Face%d" % i: face for i, face in enumerate(faces, start=1)}
    found = list(names)
    queue = list(names)
    while queue:
        name = queue.pop(0)
        face = index[name]
        for other_name, other in index.items():
            if other_name in found:
                continue
            for edge in face.Edges:
                if not any(edge.isSame(e) for e in other.Edges):
                    continue
                mid = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
                try:
                    a = pp._normal_near(face, mid)
                    b = pp._normal_near(other, mid)
                except Exception:
                    continue
                if a.getAngle(b) < math.radians(1.0):
                    found.append(other_name)
                    queue.append(other_name)
                    break
    return found


def OLD_surface_info(face):
    sa = face.Surface
    kind = type(sa).__name__
    if kind == "Plane":
        return (kind, sa.Axis, sa.Position, 0.0)
    if kind == "Cylinder":
        return (kind, sa.Axis, sa.Center, sa.Radius)
    if kind == "Sphere":
        return (kind, None, sa.Center, sa.Radius)
    return (kind, None, None, 0.0)


def OLD_same_info(ia, ib, tol=1e-6):
    kind = ia[0]
    if kind != ib[0]:
        return False
    if kind == "Plane":
        na, nb = ia[1], ib[1]
        if abs(abs(na.dot(nb)) - 1.0) > tol:
            return False
        return abs((ib[2] - ia[2]).dot(na)) < 1e-5
    if kind == "Cylinder":
        if abs(ia[3] - ib[3]) > 1e-5:
            return False
        if abs(abs(ia[1].dot(ib[1])) - 1.0) > tol:
            return False
        offset = ib[2] - ia[2]
        return (offset - ia[1] * offset.dot(ia[1])).Length < 1e-5
    if kind == "Sphere":
        return abs(ia[3] - ib[3]) < 1e-5 and (ib[2] - ia[2]).Length < 1e-5
    return False


def OLD_same_surface(a, b, tol=1e-6):
    return OLD_same_info(OLD_surface_info(a), OLD_surface_info(b), tol)


def OLD_same_face(a, b, tol=1e-6):
    if a.isSame(b):
        return True
    if type(a.Surface) is not type(b.Surface):
        return False
    if abs(a.Area - b.Area) > tol * max(1.0, a.Area):
        return False
    return (a.CenterOfMass - b.CenterOfMass).Length < 1e-5


def OLD_match_pick(base, picked, point, selected=(), distance=0.0):
    for i, face in enumerate(base.Faces, start=1):
        if OLD_same_face(face, picked):
            return "Face%d" % i
    candidates = []
    for i, face in enumerate(base.Faces, start=1):
        if OLD_same_surface(face, picked):
            candidates.append(("Face%d" % i, face))
    if point is not None:
        for name, face in candidates:
            if pp._on_face(face, point, 1e-4):
                return name
    if candidates:
        return candidates[0][0]
    for name in selected:
        try:
            moved = pp.moved_surface(base.getElement(name), distance)
        except Exception:
            moved = None
        if moved is not None and OLD_same_surface(moved, picked):
            return name
    return None


def OLD_step_faces(base, moved, slabs, result):
    unmoved = [f for f in base.Faces if not any(f.isSame(m) or OLD_same_face(f, m) for m in moved)]
    unmoved_info = [OLD_surface_info(u) for u in unmoved]
    sides = []
    for face, solid in zip(moved, slabs):
        for side in solid.Faces:
            if pp._parallel_surface(side, face):
                continue
            sides.append(side)
    side_info = [OLD_surface_info(side) for side in sides]
    steps = []
    for candidate in result.Faces:
        info = OLD_surface_info(candidate)
        if any(OLD_same_info(info, u) for u in unmoved_info):
            continue
        point = pp._inner_point(candidate)
        for side, si in zip(sides, side_info):
            if OLD_same_info(info, si) and pp._on_face(side, point):
                steps.append(candidate)
                break
    return steps


# -- parts -----------------------------------------------------------------------------------
def filleted_plate(holes):
    """A 120 x 80 x 10 plate with `holes` round holes, its outer edges filleted (a long
    tangent run around the outside, single-face chains in the holes)."""
    box = Part.makeBox(120, 80, 10)
    for i in range(holes):
        box = box.cut(Part.makeCylinder(3, 10, V(10 + (i % 10) * 10, 10 + (i // 10) * 10, 0)))
    outer = []
    for e in box.Edges:
        bb = e.BoundBox
        if bb.XMin < 1e-6 or bb.XMax > 120 - 1e-6 or bb.YMin < 1e-6 or bb.YMax > 80 - 1e-6:
            outer.append(e)
    return box.makeFillet(2.0, outer)


def stepped_block():
    """A block with a raised boss and a slanted side: planes, cylinders and a sphere."""
    block = Part.makeBox(60, 40, 20)
    block = block.fuse(Part.makeBox(20, 20, 10, V(10, 10, 20)))
    block = block.cut(Part.makeCylinder(5, 30, V(45, 20, 0)))
    block = block.fuse(Part.makeSphere(6, V(45, 20, 30)))
    corner = Part.makePolygon([V(50, 0, 20), V(60, 0, 20), V(60, 0, 10), V(50, 0, 20)])
    slope = Part.Face(corner).extrude(V(0, 40, 0))  # the slanted side
    return block.cut(slope).removeSplitter()


def _ms(fn, runs=3):
    best = None
    for _ in range(runs):
        start = work_clock.start()
        fn()
        took = work_clock.since(start) * 1000.0
        best = took if best is None else min(best, took)
    return best


def check_tangent_chain():
    for holes in (0, 20):
        shape = filleted_plate(holes)
        names = ["Face%d" % i for i in range(1, len(shape.Faces) + 1)]
        bad = [n for n in names if OLD_tangent_chain(shape, [n]) != pp.tangent_chain(shape, [n])]
        _print(
            not bad,
            "tangent chain from each of the %d faces (%d holes)%s"
            % (len(names), holes, (": differs from " + ", ".join(bad[:5])) if bad else ""),
        )
        longest = max(names, key=lambda n: len(pp.tangent_chain(shape, [n])))
        _print(len(pp.tangent_chain(shape, [longest])) > 4, "a long tangent run was tried")
        pair = [names[0], longest]
        _print(OLD_tangent_chain(shape, pair) == pp.tangent_chain(shape, pair), "two start faces")
        print(
            "presspull check time tangent chain %d faces old %.1f new %.1f"
            % (
                len(names),
                _ms(lambda: OLD_tangent_chain(shape, [longest])),
                _ms(lambda: pp.tangent_chain(shape, [longest])),
            ),
            flush=True,
        )


def check_same_surfaces():
    shapes = [filleted_plate(20), stepped_block()]
    faces = []
    for shape in shapes:
        faces += shape.Faces
    # a pulled copy too: faces on the same surfaces as the originals, and offset ones
    block = shapes[1]
    top = max(block.Faces, key=lambda f: f.CenterOfMass.z)
    pulled = pp.press_pull(block, [top], 3.0)
    faces += pulled.Faces
    faces += Part.makeCylinder(5, 10, V(45, 20, -5)).Faces + Part.makeSphere(6, V(45, 20, 30)).Faces
    old = [OLD_surface_info(f) for f in faces]
    new = [pp._surface_info(f) for f in faces]
    differ = 0
    hits = 0
    for i in range(len(faces)):
        for j in range(len(faces)):
            a = OLD_same_info(old[i], old[j])
            b = pp._same_info(new[i], new[j])
            hits += bool(b)
            if a != b:
                differ += 1
    _print(
        differ == 0,
        "same surface, every pair of %d faces (%d alike): %d differ" % (len(faces), hits, differ),
    )
    _print(hits > len(faces), "faces on one surface were found too")


def check_steps_and_picks():
    block = stepped_block()
    cases = []
    for face in block.Faces:
        if type(face.Surface).__name__ in ("Plane", "Cylinder"):
            cases.append([face])
    planes = [f for f in block.Faces if type(f.Surface).__name__ == "Plane"]
    cases.append(planes[:2])
    differ = []
    tried = 0
    for faces in cases:
        for distance in (2.0, -1.0):
            try:
                slabs = [pp.slab(f, distance) for f in faces]
                tool = slabs[0] if len(slabs) == 1 else slabs[0].multiFuse(slabs[1:])
                result = block.fuse(tool) if distance > 0 else block.cut(tool)
                result = result.removeSplitter()
            except Exception:
                continue
            tried += 1
            old = OLD_step_faces(block, faces, slabs, result)
            new = pp.step_faces(block, faces, slabs, result)
            if len(old) != len(new) or not all(a.isSame(b) for a, b in zip(old, new)):
                differ.append(distance)
            # a click on every face of the preview: which face of the part it means
            names = [pp.face_names(block, faces)[0]] if faces else []
            for face in result.Faces:
                point = face.CenterOfMass
                if OLD_match_pick(block, face, point, names, distance) != pp.match_pick(
                    block, face, point, names, distance
                ):
                    differ.append("pick")
    _print(tried > 10, "press pull previews tried: %d" % tried)
    _print(not differ, "step faces and clicks on the preview: %d differ" % len(differ))
    plate = filleted_plate(60)
    picks = plate.Faces[:40]
    moved = pp.press_pull(plate, [max(plate.Faces, key=lambda f: f.Area)], 2.0)
    same = all(
        OLD_match_pick(plate, f, f.CenterOfMass) == pp.match_pick(plate, f, f.CenterOfMass)
        for f in picks + moved.Faces[:40]
    )
    _print(same, "clicks on a %d-face plate and on its pulled preview" % len(plate.Faces))
    face = max(moved.Faces, key=lambda f: f.CenterOfMass.z)  # the pulled top: no face of the plate
    print(
        "presspull check time match pick %d faces old %.1f new %.1f"
        % (
            len(plate.Faces),
            _ms(lambda: OLD_match_pick(plate, face, face.CenterOfMass)),
            _ms(lambda: pp.match_pick(plate, face, face.CenterOfMass)),
        ),
        flush=True,
    )


def time_step_search():
    """The part of a preview S10-11 changed: every face of the result against every face that
    stays (the surfaces read once in both)."""
    plate = filleted_plate(60)
    top = max(plate.Faces, key=lambda f: f.Area)
    result = pp.press_pull(plate, [top], 2.0)
    stays = [f for f in plate.Faces if not f.isSame(top)]
    old_stays = [OLD_surface_info(f) for f in stays]
    new_stays = [pp._surface_info(f) for f in stays]
    old_result = [OLD_surface_info(f) for f in result.Faces]
    new_result = [pp._surface_info(f) for f in result.Faces]

    def old():
        return [any(OLD_same_info(i, u) for u in old_stays) for i in old_result]

    def new():
        by_kind = {}
        for u in new_stays:
            by_kind.setdefault(u[0], []).append(u)
        return [any(pp._same_info(i, u) for u in by_kind.get(i[0], ())) for i in new_result]

    _print(old() == new(), "step search answers on a %d-face plate" % len(plate.Faces))
    print(
        "presspull check time step search %d x %d faces old %.1f new %.1f"
        % (len(result.Faces), len(stays), _ms(old, 5), _ms(new, 5)),
        flush=True,
    )


def main():
    for check in (
        check_tangent_chain,
        check_same_surfaces,
        check_steps_and_picks,
        time_step_search,
    ):
        try:
            check()
        except Exception as exc:
            _print(False, "%s raised %s" % (check.__name__, exc))
    print("presspull check done %d" % _count[0], flush=True)
