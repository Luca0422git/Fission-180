# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is remembered about a shape is never given for another one (fission180/shape_id.py):
real FreeCAD, no window; run by Fission180Tests/unit/test_shape_id_freecad.py. Prints "shape id
check BAD <what>" for every failed check and "shape id check done <n>" at the end.

FreeCAD's Shape.hashCode() is the shape's address in memory. A shape made after another one
was freed often gets its address, and so its number: in a design without undo (as the AI works
without a window) most edits of a box give the number of the edit before. Each case makes a
shape, asks a part of Fission 180 that remembers its answer, frees the shape, makes a
different one until it has the same number, and asks again.
"""

import types

import FreeCAD as App
import Part

_count = [0]
V = App.Vector


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "\nshape id check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )


def _reuse(first, second, ask):
    """(ask of the shape first() makes, ask of the one second() makes once the first is freed
    and its number came back), or None when the number did not come back."""
    a = first()
    number = a.hashCode()
    answer = ask(a)
    del a
    others = []
    for _ in range(300):
        b = second()
        if b.hashCode() == number:
            return answer, ask(b)
        others.append(b)
    return None


def _case(what, first, second, ask):
    """`ask` must answer differently for the two shapes. When the first one's number does not
    come back, something holds the shape: then no other shape can be taken for it."""
    try:
        got = _reuse(first, second, ask)
        _print(got is None or got[0] != got[1], what, "the same answer for both: %r" % (got,))
    except Exception as exc:
        _print(False, what, "%s: %s" % (type(exc).__name__, exc))


def small():
    return Part.makeBox(10, 10, 10)


def big():
    return Part.makeBox(10, 10, 20)


def _numbers():
    """Without anything held the number does come back (what the other cases rest on)."""
    got = _reuse(small, big, lambda shape: shape.Volume)
    _print(got is not None, "a freed shape's number comes back", "it never did")


def _readout():
    from fission180 import properties_readout_ui as ui

    target = types.SimpleNamespace(Name="Body", Document=types.SimpleNamespace(Name="D"))
    _case(
        "the properties readout's volume",
        small,
        big,
        lambda shape: round(ui._body_item(target, shape)["volume"], 3),
    )


def _keys():
    """Parts that remember by a key or stamp: the two shapes' must differ."""
    from fission180 import extrude, hover_ghost, seam_edges, surface_analysis, value_limits

    doc = types.SimpleNamespace(Name="D")

    def owner(shape):
        return types.SimpleNamespace(
            Name="X",
            Document=doc,
            Shape=shape,
            Placement=App.Placement(),
            isDerivedFrom=lambda _kind: False,
            TypeId="Part::Feature",
            PropertiesList=["Shape"],
        )

    for what, key in (
        ("a value's limits (value_limits)", lambda s: value_limits.make_key(s)),
        ("a surface analysis's stamp", lambda s: surface_analysis.stamp(owner(s))[0]),
        ("a sketch's areas (extrude)", lambda s: extrude._stamp(owner(s))),
    ):
        _case(what, small, big, key)
    # (asked for the answer itself: a box has no seam, a cylinder has one)
    _case(
        "the hidden seams (seam_edges)",
        small,
        lambda: Part.makeCylinder(5, 10),
        lambda s: frozenset(seam_edges.hidden_of(owner(s))),
    )
    # (the seams' memory holds its shapes, so the number never comes back above: the same
    # object with another shape must get that shape's seams)
    one, other = small(), Part.makeCylinder(5, 10)
    seams = [len(seam_edges.hidden_of(owner(s))) for s in (one, other, one)]
    _print(
        seams == [0, 1, 0], "an object's seams follow its shape: a box, a cylinder, the box", seams
    )


def _shell():
    """Shell: "no thickness works here" said of one part is not said of the next."""
    from fission180 import shelling

    refused = []

    def walls(shape, *_rest):
        if shape.Volume < 1500:
            raise shelling.ShellError("cannot")
        return shape

    def ask(shape):
        try:
            shelling._no_thickness_works(
                shape, shape, [], ["Face1"], shelling.with_defaults({"inside": 1.0}), 0
            )
            return "fine"
        except shelling.ShellError as exc:
            refused.append(str(exc))
            return "refused"

    kept, shelling._walls = shelling._walls, walls
    try:
        _case("Shell's 'no thickness works'", small, big, ask)
    finally:
        shelling._walls = kept
    _print(bool(refused), "Shell's first part was refused (the case means something)")


def _drawing():
    """An auxiliary view's kept shift, and Auto project's "nothing changed" note."""
    from fission180 import drawing, sketch_auto_project

    def shift_key(shape):
        src = types.SimpleNamespace(Name="Body", Shape=shape, getGlobalPlacement=App.Placement)
        view = types.SimpleNamespace(Source=[src], Rotation=0.0)
        return drawing._shift_key(view, view, ((0, 0),))

    stand_ins = {
        "axes_of": lambda _v: ((1, 0, 0),),
        "scale_of": lambda _v: 1.0,
        "_value": lambda v: v,
        "alive": lambda _o: True,
    }
    kept = {name: getattr(drawing, name) for name in stand_ins}
    try:
        for name, fn in stand_ins.items():
            setattr(drawing, name, fn)
        one = small()
        _print(shift_key(one) is not None, "the auxiliary view's key is made (stand-ins fit)")
        del one
        _case("an auxiliary view's shift", small, big, shift_key)
    finally:
        for name, was in kept.items():
            setattr(drawing, name, was)
    sketch = types.SimpleNamespace(ExternalGeometry=[], Placement=App.Placement())
    _case(
        "Auto project's edges in order",
        small,
        big,
        lambda s: sketch_auto_project._state(sketch, types.SimpleNamespace(Name="Pad", Shape=s)),
    )


class _SameNumber:
    """A shape whose number is one another shape had (the kernel gives it back when it likes)."""

    def __init__(self, shape):
        self.shape = shape
        self.Faces = shape.Faces

    def hashCode(self):
        return 7

    def isSame(self, other):
        return self is other

    def tessellate(self, tolerance):
        return self.shape.tessellate(tolerance)


class _Reborn(_SameNumber):
    """The same, with all else a shape has."""

    def __getattr__(self, name):
        return getattr(self.shape, name)


def _pattern():
    """The faces a pattern's dialog lights up for a picked body, and its light preview's."""
    from fission180 import pattern_light, pattern_ui

    panel = types.SimpleNamespace(MAX_LIT_FACES=400, body=None, base=None)

    def lit(shape):
        body = types.SimpleNamespace(TypeId="PartDesign::Body", Name="Body", Shape=shape)
        faces = pattern_ui.PatternPanel._picked_faces(panel, body)
        return round(sum(f.Area for f in faces), 3)

    got = [lit(_SameNumber(small())), lit(_SameNumber(big()))]
    _print(got == [600.0, 1000.0], "a picked body's faces are its own", repr(got))
    ghosts = types.SimpleNamespace(_cache={})

    def reach(size):
        face = _SameNumber(Part.makePlane(size, size))
        points, _triangles = pattern_light.Ghosts._mesh_of(ghosts, face)
        return max(p.x for p in points)

    got = [reach(10), reach(30)]
    _print(got == [10.0, 30.0], "the light preview's faces are their own", repr(got))


def _undo_off():
    """A design as the AI without a window has it (undo off): the readout after each edit."""
    from fission180 import properties_readout_ui as ui

    doc = App.newDocument("ShapeId")
    try:
        doc.UndoMode = 0
        box = doc.addObject("Part::Box", "Box")
        wrong = 0
        for i in range(60):
            box.Height = 10 + i
            doc.recompute()
            shown = ui._body_item(box, box.Shape)["volume"]
            wrong += abs(shown - 100.0 * (10 + i)) > 1e-3
        _print(not wrong, "the readout follows every edit", "%d of 60 edits not seen" % wrong)
    finally:
        App.closeDocument(doc.Name)


def _simulation():
    """What Simulation remembers of the bodies: contacts, walls, stand-ins, local shapes. Both shapes have the
    same number, the same outer size and what else the key compares: only the shape tells them apart."""
    from fission180 import simulation as sim
    from fission180 import simulation_primitives as stand_ins

    def holes(off):
        out = Part.makeBox(100, 100, 10)
        for side in (-off, off):
            out = out.cut(Part.makeCylinder(5, 10, V(50 + side, 50, 0)))
        return out

    def corners():  # (no corner is left at the box's; the volume of `hollow`)
        out = small()
        for x in (0, 8):
            for y in (0, 8):
                for z in (0, 8):
                    out = out.cut(Part.makeBox(2, 2, 2, V(x, y, z)))
        return out

    def hollow():
        return small().cut(Part.makeBox(4, 4, 4, V(3, 3, 3)))

    def body(shape):
        return types.SimpleNamespace(
            Name="X", Document=types.SimpleNamespace(Name="D"), Shape=shape, getParentGeoFeatureGroup=lambda: None
        )

    for what, one, other, ask in (
        ("a study's contacts", lambda: holes(10), lambda: holes(38), lambda s: sim._geometry_key([body(s)], 0.0)),
        ("a body's walls", lambda: Part.makeBox(20, 10, 1), lambda: Part.makeBox(20, 380 / 44.0, 2),
         lambda s: [round(row[0], 3) for row in sim._walls(s, [])]),
        ("a stand-in's size", corners, hollow, lambda s: round(stand_ins.fit([s], "sphere")["size"][0], 6)),
        ("a pick's local shape", lambda: holes(10), lambda: holes(38),
         lambda s: tuple(round(e.CenterOfMass.x, 3) for e in sim._local_shape(body(s)).Edges)),
    ):
        first, second = _Reborn(one()), _Reborn(other())
        got = [ask(first), ask(second), ask(first)]
        _print(got[0] != got[1] and got[0] == got[2], what, repr(got)[:300])


def _held():
    """ShapeId itself: the same shape is equal (and finds a dict entry), a copy or a moved
    one is not, nothing else is, and a shape that cannot be asked gives None."""
    from fission180 import shape_id

    a = small()
    one, two = shape_id.of(a), shape_id.of(a)
    moved = a.copy(False)
    moved.Placement = App.Placement(V(5, 0, 0), App.Rotation())
    _print(one == two and {one: 1}.get(two) == 1, "the same shape is the same")
    _print(one != shape_id.of(small()), "a like shape is another one")
    _print(one != shape_id.of(moved), "the shape somewhere else is another one")
    _print(one != a.hashCode() and one is not None, "a number is not a shape")
    _print(shape_id.of(None) is None, "no shape: None")


def main():
    for case in (_numbers, _readout, _keys, _shell, _drawing, _pattern, _undo_off, _simulation, _held):
        try:
            case()
        except Exception as exc:
            _print(False, case.__name__, "%s: %s" % (type(exc).__name__, exc))
    print("\nshape id check done %d" % _count[0], flush=True)
