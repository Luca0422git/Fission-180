# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draft's fixed plane can be any plane (Luca, 2026-12-17: "If I select the XY plane instead of
a face ... it refuses to draft"). Real FreeCAD, no window; run by
Fission180Tests/unit/test_draft_fixed_plane_freecad.py. Prints "draft plane check BAD <what>"
for every failed check and "draft plane check done <n>" at the end.

The part of Luca's screenshots: a D-shaped base (half a disc, radius 20, 3 thick) and a tall
prism (60) standing on it, its 3 sides drafted 1 degree. The prism touches the base's rim in
three ways (its tip on the round rim; a side in line with the flat side, one face with it; a
corner on the base's corner) and once not at all (in the middle). Each is drafted about:

  XY            the origin plane under the base: the sides turn about where they meet z = 0
  bottom        the base's bottom face, the pull flipped: the same plane, the same solid
  top           the base's top face (what worked before): about the prism's bottom edges
  offset -2     a construction plane 2 under the part (CONSTRUCT > Offset Plane from XY)
  offset top    a construction plane on the base's top face: the same solid as "top"
  across        a construction plane at z = 30, through the prism's sides

Checked each time: the step is made and recomputes, its volume is the one worked out by hand
(the triangle shrinks about its incentre by (z - hinge) tan(angle) at height z), the same
plane gives the same solid whatever picks it, the step's own solid equals what the dialog's
steepest-angle search builds for it (drafting.trial), the angle handle turns about the line
where the face meets the plane (extended), and an angle past the steepest one is refused
with words the search knows (a limit), the same in the step and in the search.

Also: the same part lying along -Y drafted about the XZ plane, and along X about the YZ plane
(the same volume); the part in a body moved and turned; and a box's front face drafted about a
plane through its middle (as much goes as comes: the volume is the same, it is drafted all the
same, not refused as "could not be tilted").
"""

import math

import FreeCAD as App

V = App.Vector
_count = [0]
TAN1 = math.tan(math.radians(1.0))
R, T, H = 20.0, 3.0, 60.0
BASE = math.pi * R * R / 2 * T


def _print(ok, what):
    _count[0] += 1
    print("draft plane check %s %s" % ("ok" if ok else "BAD", what), flush=True)
    return ok


def _close(a, b, rel=1e-6):
    return a is not None and b is not None and abs(a - b) <= rel * max(1.0, abs(b))


def prism_volume(tri, lo, hi, hinge, angle=1.0):
    """The drafted prism on the triangle `tri` from height lo to hi, its sides turning about
    the height `hinge`: at height z each side lies d = (z - hinge) tan(angle) inside, so the
    triangle shrinks about its incentre to the inradius r - d, its area by (1 - d / r)^2."""
    (x0, y0), (x1, y1), (x2, y2) = tri
    area = abs((x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)) / 2.0
    sides = (
        math.hypot(x1 - x0, y1 - y0) + math.hypot(x2 - x1, y2 - y1) + math.hypot(x0 - x2, y0 - y2)
    )
    a = math.tan(math.radians(angle)) / (2.0 * area / sides)

    def f(z):
        return -((1 - a * (z - hinge)) ** 3) / (3 * a)

    return area * (f(hi) - f(lo))


def flat_side_removed(hinge, angle=1.0, n=2000):
    """What the base loses when its flat side (y = 0, z 0..3) turns about the line y = 0,
    z = hinge: at height z the side lies c = (z - hinge) tan(angle) inside (Simpson)."""
    tan_a = math.tan(math.radians(angle))
    total = 0.0
    step = T / n
    for i in range(n + 1):
        c = (i * step - hinge) * tan_a
        g = c * math.sqrt(R * R - c * c) + R * R * math.asin(c / R)
        total += (1 if i in (0, n) else (4 if i % 2 else 2)) * g
    return total * step / 3


PARTS = {
    "tip on the rim": [[-3, 14], [3, 14], [0, 20]],
    "side in line": [[-20, 0], [-14, 0], [-17, 6]],
    "corner on the corner": [[-20, 0], [-14, 0.001], [-17, 6]],
    "in the middle": [[-3, 6], [3, 6], [0, 12]],
}


def _build(name, tri, plane="XY", placement=None):
    from fission180.ai.ops.core import Builder

    import fission180.ai.ops  # noqa: F401  (registers the steps)

    doc = App.newDocument(name)
    b = Builder(doc)
    if placement is not None:
        b.body.Placement = placement
    steps = [
        {
            "op": "sketch",
            "id": "s1",
            "plane": plane,
            "geometry": [{"segments": [{"arc": [0, 0, R, 0, 180]}, {"line": [-R, 0, R, 0]}]}],
        },
        {"op": "extrude", "id": "e1", "profile": "s1", "distance": T},
        {"op": "sketch", "id": "s2", "plane": plane, "offset": T, "geometry": [{"polyline": tri}]},
        {"op": "extrude", "id": "e2", "profile": "s2", "distance": H},
    ]
    for step in steps:
        b.run(step)
    doc.recompute()
    return doc, b


def _faces(shape, test):
    return ["Face%d" % i for i, f in enumerate(shape.Faces, 1) if test(f)]


def _prism_sides(shape, along):
    """The prism's sides: flat, along the pull, reaching the prism's top."""
    top = max(v.Point.dot(along) for v in shape.Vertexes)

    def test(f):
        if f.Surface.__class__.__name__ != "Plane":
            return False
        if abs(f.normalAt(0, 0).dot(along)) > 1e-6:
            return False
        return max(v.Point.dot(along) for v in f.Vertexes) > top - 1e-6

    return _faces(shape, test)


def _flat_at(shape, along, height, outward):
    def test(f):
        if f.Surface.__class__.__name__ != "Plane":
            return False
        if abs(f.normalAt(0, 0).dot(along) - outward) > 1e-6:
            return False
        return all(abs(v.Point.dot(along) - height) < 1e-6 for v in f.Vertexes)

    found = _faces(shape, test)
    return found[0] if len(found) == 1 else None


def _draft(b, ref, names, angle=1.0, flip=False):
    """(feature, volume or None, the step's error, the search's volume or its refusal)."""
    from fission180 import drafting

    base = b.body.Tip
    options = drafting.default_options()
    options["angle"] = angle
    options["flip"] = flip
    feature = drafting.make(b.body, base, ref, names, options, name="Draft")
    b.doc.recompute()
    state = list(feature.State)
    volume = error = None
    if "Invalid" in state or feature.Shape.isNull():
        error = feature.getStatusString() or ""
    elif not feature.Shape.isValid():
        error = ""  # (the dialog refuses a broken solid with friendly(""))
    else:
        volume = feature.Shape.Volume
    try:
        searched = drafting.trial(base.Shape, ref, names, options, base).Volume
    except drafting.DraftError as exc:
        searched = str(exc)
    own = drafting.is_own(feature)
    drafting.remove(feature)
    b.body.Tip = base
    b.doc.recompute()
    return own, volume, error, searched


def _plane(b, key_ref, distance):
    from fission180 import construct

    tip = b.body.Tip
    datum = construct.make(b.body, "OffsetPlane", [key_ref], {"distance": distance})
    b.doc.recompute()
    b.body.Tip = tip
    return datum


def check_part(label, tri):
    from fission180 import drafting, value_limits

    doc, b = _build("DraftPlane", tri)
    up = V(0, 0, 1)
    try:
        base = b.body.Tip
        shape = base.Shape
        names = _prism_sides(shape, up)
        _print(len(names) == 3, "%s: the prism's 3 sides found (%s)" % (label, names))
        bottom = _flat_at(shape, up, 0.0, -1.0)
        top = _flat_at(shape, up, T, 1.0)
        _print(bottom is not None and top is not None, "%s: the base's faces found" % label)
        xy = b._origin("XY_Plane")
        under = _plane(b, (xy, ""), -2.0)
        on_top = _plane(b, (base, top), 0.0)
        across = _plane(b, (xy, ""), 30.0)
        removed = flat_side_removed if label == "side in line" else (lambda hinge: 0.0)
        cases = [
            ("XY", (xy, ""), False, 0.0),
            ("bottom", (base, bottom), True, 0.0),
            ("top", (base, top), False, T),
            ("offset -2", (under, ""), False, -2.0),
            ("offset top", (on_top, ""), False, T),
            ("across", (across, ""), False, 30.0),
        ]
        got = {}
        for name, ref, flip, hinge in cases:
            what = "%s, %s" % (label, name)
            own, volume, error, searched = _draft(b, ref, names, flip=flip)
            want = BASE - removed(hinge) + prism_volume(tri, T, T + H, hinge)
            got[name] = volume
            _print(volume is not None, "%s: drafted (%s)" % (what, error))
            _print(
                _close(volume, want),
                "%s: the volume worked out by hand (%s, %s)" % (what, volume, want),
            )
            _print(
                _close(searched, volume, 1e-9),
                "%s: the steepest-angle search builds the same solid (%s)" % (what, searched),
            )
            if label == "in the middle" or name in ("top", "offset top"):
                # no corner leaves another face's edge: FreeCAD's own Draft, as before
                _print(not own, "%s: FreeCAD's own Draft (no second try needed)" % what)
            if name == "XY" and label != "in the middle":
                _print(own, "%s: Fission 180's own draft (OpenCASCADE alone cannot)" % what)
        _print(_close(got["XY"], got["bottom"], 1e-9), "%s: XY = the bottom face flipped" % label)
        _print(_close(got["top"], got["offset top"], 1e-9), "%s: top face = plane on it" % label)

        # the angle handle: about the line where the first side meets z = 0, extended
        options = drafting.default_options()
        frame = drafting.handle_frame(shape, (xy, ""), names, options)
        ok = frame is not None and abs(frame[0].z) < 1e-9 and abs(frame[1].z) < 1e-9
        if ok:
            face = shape.getElement(names[0])
            u, v = face.Surface.parameter(frame[0])
            ok = (face.Surface.value(u, v) - frame[0]).Length < 1e-6
        _print(ok, "%s: the angle handle turns on the side's line at z = 0 (%s)" % (label, frame))

        # past the steepest angle (the top vanishes at (63) tan(a) = inradius: 1.686 deg)
        own, volume, error, searched = _draft(b, (xy, ""), names, angle=1.8)
        _print(
            volume is None and value_limits.is_limit_error(drafting.friendly(error)),
            "%s: 1.8 deg is refused as too steep (%s)" % (label, error),
        )
        _print(
            isinstance(searched, str) and value_limits.is_limit_error(searched),
            "%s: and the search refuses it the same way (%s)" % (label, searched),
        )
        own, volume, error, searched = _draft(b, (xy, ""), names, angle=1.6)
        _print(
            volume is not None and _close(searched, volume, 1e-9),
            "%s: 1.6 deg fits (%s, %s)" % (label, volume, error),
        )
    finally:
        App.closeDocument(doc.Name)


def check_turned():
    """The same part along -Y (sketched on XZ: its normal is -Y) drafted about the XZ plane, and
    along X (YZ) about the YZ plane; and in a body moved and turned, about its XY plane."""
    from fission180 import drafting

    tri = PARTS["tip on the rim"]
    want = BASE + prism_volume(tri, T, T + H, 0.0)
    for plane, role, along in (("XZ", "XZ_Plane", V(0, -1, 0)), ("YZ", "YZ_Plane", V(1, 0, 0))):
        doc, b = _build("DraftTurned", tri, plane=plane)
        try:
            names = _prism_sides(b.body.Tip.Shape, along)
            own, volume, error, searched = _draft(b, (b._origin(role), ""), names)
            _print(
                _close(volume, want), "%s plane: the same volume (%s, %s)" % (plane, volume, error)
            )
            _print(_close(searched, volume, 1e-9), "%s plane: the search agrees" % plane)
        finally:
            App.closeDocument(doc.Name)
    moved = App.Placement(V(15, -40, 7), App.Rotation(V(1, 2, 3), 35))
    doc, b = _build("DraftMoved", tri, placement=moved)
    try:
        names = _prism_sides(b.body.Tip.Shape, V(0, 0, 1))
        own, volume, error, searched = _draft(b, (b._origin("XY_Plane"), ""), names)
        _print(_close(volume, want), "a moved body: the same volume (%s, %s)" % (volume, error))
    finally:
        App.closeDocument(doc.Name)


def check_middle_plane():
    """A box's front face drafted about a plane through its middle: the volume stays the same
    (as much material goes above as comes below), and it is drafted, not refused."""
    from fission180 import drafting

    from fission180.ai.ops.core import Builder

    import fission180.ai.ops  # noqa: F401

    doc = App.newDocument("DraftMiddle")
    try:
        b = Builder(doc)
        b.run({"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 40, 30]}]})
        b.run({"op": "extrude", "id": "e1", "profile": "s1", "distance": 10})
        doc.recompute()
        base = b.body.Tip
        middle = _plane(b, (b._origin("XY_Plane"), ""), 5.0)
        b.body.Tip = base
        names = _faces(base.Shape, lambda f: (f.normalAt(0, 0) - V(0, -1, 0)).Length < 1e-9)
        options = drafting.default_options()
        options["angle"] = 3.0
        spec = drafting.build_spec((middle, ""), options, base)
        try:
            shape = drafting.draft_shape(base.Shape, names, spec)
            ok = _close(shape.Volume, 12000.0, 1e-9) and not drafting.undrafted(
                base.Shape, shape, names
            )
            detail = shape.Volume
        except drafting.DraftError as exc:
            ok, detail = False, exc
        _print(ok, "a plane through the middle of the face: drafted, the same volume (%s)" % detail)
        own, volume, error, searched = _draft(b, (middle, ""), names, angle=3.0)
        _print(_close(volume, 12000.0, 1e-9), "and as a step (%s, %s)" % (volume, error))
        _print(_close(searched, volume, 1e-9), "and the search agrees (%s)" % searched)
    finally:
        App.closeDocument(doc.Name)


def check_messages():
    """OpenCASCADE's own exception names never reach the dialog."""
    from fission180 import drafting

    for text in ("NCollection_Sequence::Value", "Standard_OutOfRange", "StdFail_NotDone"):
        _print("cannot be tilted" in drafting.friendly(text), "no kernel words: %s" % text)


def main():
    for label, tri in PARTS.items():
        try:
            check_part(label, tri)
        except Exception as exc:
            _print(False, "%s: %s" % (label, exc))
    for check in (check_turned, check_middle_plane, check_messages):
        try:
            check()
        except Exception as exc:
            _print(False, "%s: %s" % (check.__name__, exc))
    print("draft plane check done %d" % _count[0], flush=True)


if __name__ == "__main__":
    main()
