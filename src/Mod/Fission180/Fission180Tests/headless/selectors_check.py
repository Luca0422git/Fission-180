# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI selectors' "on_faces" / "not_on_faces" (fission180/ai/ops/selectors.py) against the
plain rule they stand for, in real FreeCAD without a window: an edge is on the picked faces when
edge.isSame(face_edge) for one of their edges. selectors.py looks the face edges up in the
shape's own edge map (findSubShape) instead of comparing every edge with every face edge; the
two must pick the same edges, in the same order, on shapes with seams, poles, placements,
fusions, compounds and on a plate with 256 holes (degenerated edges, the poles, are never
picked: fission180/edge_kind.py; a seam line nobody sees, seam_edges.py, only when nothing else
matches). Fission180Tests/unit/test_selectors_freecad.py
runs it. Prints "selectors check OK|BAD <what>" per case and "selectors check done <n>".
"""


def _by_is_same(shape, face_names, items):
    face_edges = [e for name in face_names for e in shape.getElement(name).Edges]
    return [i for i, e in items if any(e.isSame(fe) for fe in face_edges)]


def _shown(shape, numbers):
    """The numbers without the lines nobody sees, unless nothing else is left."""
    from fission180 import seam_edges

    hidden = seam_edges.hidden(shape)
    return [i for i in numbers if i not in hidden] or numbers


def _number(name):
    return int(name[4:])


def _check(label, shape, selectors):
    ok = True
    # (a degenerated edge, a sphere's pole, is a point: no selector picks it, edge_kind.py)
    items = [(i, e) for i, e in enumerate(shape.Edges, start=1) if not e.Degenerated]
    faces = ["Face%d" % k for k in range(1, len(shape.Faces) + 1)]
    for names in [[f] for f in faces] + [faces]:  # each face alone, then all of them
        want = _by_is_same(shape, names, items)
        on = [_number(n) for n in _select_on(shape, names, selectors)]
        off = [_number(n) for n in _select_off(shape, names, selectors)]
        rest = _shown(shape, [i for i, _ in items if i not in set(want)])
        want = _shown(shape, want)
        if on != want or off != rest:
            ok = False
            print("selectors check BAD %s %s: on %s want %s" % (label, names, on, want))
            break
    print("selectors check %s %s (%d faces, %d edges)" % (
        "OK" if ok else "BAD", label, len(shape.Faces), len(shape.Edges)))
    return ok


def _select_on(shape, names, selectors):
    # The faces are named directly through the selectors' own face filter: a stand-in
    # select() for the inner selector keeps the outer on_faces code path exactly as used.
    return _with_faces(shape, names, selectors, "on_faces")


def _select_off(shape, names, selectors):
    return _with_faces(shape, names, selectors, "not_on_faces")


def _with_faces(shape, names, selectors, key):
    real = selectors.select

    def select(s, spec, element="edges"):
        if spec == {"_faces": names}:
            return list(names)
        return real(s, spec, element)

    selectors.select = select
    try:
        return real(shape, {key: {"_faces": names}})
    finally:
        selectors.select = real


def main():
    import FreeCAD as App
    import Part

    from fission180.ai.ops import selectors

    V = App.Vector
    cases = []
    cyl = Part.makeCylinder(5, 10)
    cases.append(("cylinder (seam edge)", cyl))
    moved = cyl.copy()
    moved.Placement = App.Placement(V(3, 4, 5), App.Rotation(V(1, 1, 0), 33))
    cases.append(("cylinder with a placement", moved))
    cases.append(("sphere (degenerated edges)", Part.makeSphere(4)))
    cases.append(("torus", Part.makeTorus(10, 2)))
    fused = Part.makeBox(10, 10, 10).fuse(Part.makeCylinder(3, 15, V(5, 5, 0))).removeSplitter()
    cases.append(("box fused with a cylinder", fused))
    comp = Part.makeCompound([Part.makeBox(1, 1, 1), Part.makeBox(1, 1, 1, V(3, 0, 0))])
    cases.append(("compound of two boxes", comp))
    disc = Part.Face(Part.Wire(Part.makeCircle(2, V(0, 0, 0), V(0, 0, 1))))
    cases.append(("revolved disc", disc.revolve(V(5, 0, 0), V(0, 1, 0), 360)))
    plate = Part.makeBox(40, 40, 5)
    holes = [Part.makeCylinder(1, 5, V(4 + 4.5 * (i % 8), 4 + 4.5 * (i // 8), 0)) for i in range(64)]
    cases.append(("plate with 64 holes", plate.cut(Part.makeCompound(holes))))
    done = 0
    for label, shape in cases:
        try:
            _check(label, shape, selectors)
            done += 1
        except Exception as exc:
            print("selectors check BAD %s: %s" % (label, exc))
    # The documented selector on a holed plate: the top face's edges, and the circles off it.
    try:
        big = Part.makeBox(100, 100, 5).cut(Part.makeCompound(
            [Part.makeCylinder(1.5, 5, V(6 + 5.5 * (i % 16), 6 + 5.5 * (i // 16), 0))
             for i in range(256)]))
        top = {"type": "plane", "normal": [0, 0, 1]}
        on = selectors.select(big, {"on_faces": top})
        off = selectors.select(big, {"type": "circle", "not_on_faces": top})
        items = list(enumerate(big.Edges, start=1))
        want = ["Edge%d" % i for i in _by_is_same(big, selectors.select(big, top, "faces"), items)]
        circles = [i for i, e in items if selectors.edge_type(e) == "circle"]
        want_off = ["Edge%d" % i for i in circles if "Edge%d" % i not in set(want)]
        good = on == want and off == want_off and len(on) == 260 and len(off) == 256
        print("selectors check %s holed plate: %d on the top face, %d circles off it" % (
            "OK" if good else "BAD", len(on), len(off)))
        done += 1
    except Exception as exc:
        print("selectors check BAD holed plate: %s" % exc)
    print("selectors check done %d" % done)
