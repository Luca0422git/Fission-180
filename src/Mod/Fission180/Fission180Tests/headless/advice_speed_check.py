# SPDX-License-Identifier: LGPL-2.1-or-later
"""Design Advice on big parts (PLASTIC > INSPECT), real FreeCAD without a window:
Fission180Tests/unit/test_plastic_advice_freecad.py runs it.

Two parts known-issues.md called slow: a 200 x 200 x 2 mm plate with 400 small holes (406
faces) and a 1.5 mm tray with 121 square holes (495 faces). For each:

* the check's results are the same as with the rays cast and the nearest faces found one at a
  time (the way before 0.1.0-beta.4.5.x: plastic_advice_core.RayGrid._first and nearest), to
  1e-9 mm;
* measuring the same body again with nothing changed does not check it again (the analysis of
  several bodies re-checks only the one that changed), and a changed one is checked.

The times are printed (not checked: a timed test fails on a busy machine). Prints
"advice check OK|BAD <what>", "advice check time <part> <seconds>" and "advice check done <n>".
"""

import json
import time

DONE = []


def _print(ok, what):
    DONE.append(ok)
    print("advice check %s %s" % ("OK" if ok else "BAD", what))


def _plate():
    import FreeCAD as App
    import Part

    plate = Part.makeBox(200, 200, 2)
    holes = []
    for i in range(20):
        for j in range(20):
            holes.append(
                Part.makeCylinder(1.5, 4, App.Vector(10 + i * 180.0 / 19, 10 + j * 180.0 / 19, -1))
            )
    return plate.cut(Part.makeCompound(holes))


def _tray():
    import FreeCAD as App
    import Part

    t = 1.5
    outer = Part.makeBox(200, 150, 20)
    inner = Part.makeBox(200 - 2 * t, 150 - 2 * t, 20, App.Vector(t, t, t))
    holes = [
        Part.makeBox(5, 5, 4, App.Vector(10 + i * 17, 10 + j * 12, -1))
        for i in range(11)
        for j in range(11)
    ]
    return outer.cut(inner).cut(Part.makeCompound(holes))


def _differences(a, b, path="", near=1e-9):
    if isinstance(a, dict):
        if set(a) != set(b):
            return ["%s: keys %s" % (path, sorted(set(a) ^ set(b))[:4])]
        out = []
        for k in a:
            out += _differences(a[k], b[k], path + "/" + k, near)
        return out
    if isinstance(a, list):
        if len(a) != len(b):
            return ["%s: %d vs %d items" % (path, len(a), len(b))]
        out = []
        for i, (x, y) in enumerate(zip(a, b)):
            out += _differences(x, y, "%s[%d]" % (path, i), near)
        return out
    if isinstance(a, float) and isinstance(b, float):
        return [] if abs(a - b) <= near else ["%s: %r vs %r" % (path, a, b)]
    return [] if a == b else ["%s: %r vs %r" % (path, a, b)]


def _one_at_a_time(core):
    """Swap the batched grid methods for the old one-ray / one-point ones (in place)."""
    grid = core.RayGrid
    saved = (grid.cast, grid.nearest_many)

    def cast(self, origins, directions, near=1e-6, index=False):
        np = self.np
        out = []
        nears = near if isinstance(near, (list, tuple)) else [near] * len(origins)
        for o, d, n in zip(origins, directions, nears):
            o2, d2 = np.asarray(o, dtype=float), np.asarray(d, dtype=float)
            length = float(np.sqrt((d2 * d2).sum()))
            if length < 1e-15:
                out.append((None, None) if index else None)
                continue
            t, k = self._first(o2, d2 / length, n * length)
            hit = (None, None) if t is None else (t / length, k)
            out.append(hit if index else hit[0])
        return out

    def nearest_many(self, points, radii):
        return [self.nearest(p, r) for p, r in zip(points, radii)]

    grid.cast, grid.nearest_many = cast, nearest_many
    return saved


def _coil():
    """A spring with a square wire: its long sides are free-form surfaces."""
    import FreeCAD as App
    import Part

    path = Part.makeHelix(2.0, 12.0, 6.0)
    wire = Part.makePolygon(
        [App.Vector(5.5, 0, z) for z in (-0.5,)] + [App.Vector(6.5, 0, -0.5), App.Vector(6.5, 0, 0.5)]
        + [App.Vector(5.5, 0, 0.5), App.Vector(5.5, 0, -0.5)]
    )
    return Part.Wire(path).makePipeShell([wire], True, True)


def _drawn_colours():
    """The triangles the analyses and the component colours are drawn on (surface_analysis.face_mesh):
    each point's place on a free-form surface was looked for over the whole surface, and the
    coils were meshed forty times finer than they are drawn: minutes for a few springs."""
    import math

    import FreeCAD as App
    import MeshPart

    from fission180 import surface_analysis as sa

    coil = _coil()
    box = coil.BoundBox
    tolerance = (box.XLength + box.YLength + box.ZLength) / 300.0 * 0.2
    twin = coil.copy(True, False)
    MeshPart.meshFromShape(
        Shape=twin, LinearDeflection=tolerance, AngularDeflection=0.5, Relative=False
    )
    drawn = sum(len(f.getUVNodes()) for f in twin.Faces)
    searched, plain = [], App.Vector

    def counted(*point):
        searched.append(point)
        return plain(*point)

    points, off, free = 0, 0.0, 0
    sa.V = counted
    try:
        meshes = [(f, sa.face_mesh(f, tolerance, box.DiagonalLength / 40.0)) for f in coil.Faces]
    finally:
        sa.V = plain
    for face, (places, _triangles, normals, _bends) in meshes:
        if type(face.Surface).__name__ in ("Plane", "Cylinder"):
            continue
        free += 1
        points += len(places)
        for i in range(0, len(places), max(1, len(places) // 40)):
            n = face.normalAt(*face.Surface.parameter(plain(*places[i])))
            off = max(off, math.degrees(n.getAngle(plain(*normals[i]))))
    _print(free >= 2 and points > 300, "a coil has free-form sides (%d, %d points)" % (free, points))
    _print(len(searched) < points / 10.0, "few points are looked for (%d of %d)" % (len(searched), points))
    _print(off < 2.0, "the coil's normals are right (%.2f degrees)" % off)
    left = sum(len(f.getUVNodes()) for f in coil.Faces)
    _print(left <= 2 * drawn, "the coil is not meshed finer than it is drawn (%d, %d)" % (left, drawn))


def _window_lives(pa, kernel_limit, asked, checks):
    """The window is there, alive, while it is looked which bodies changed, and its Cancel works then too."""

    class Window:
        pumps, closed, stop = 0, 0, 99

        def pump(self):
            self.pumps += 1

        def cancelled(self):
            return self.pumps >= self.stop

        def close(self):
            self.closed += 1

    real, made = kernel_limit.window, []
    kernel_limit.window = lambda words: made.append(Window()) or made[-1]
    try:
        pa._outside(asked, checks)
        _print(made[0].pumps >= len(asked) and made[0].closed == 1, "the window lives while bodies are looked at")
        Window.stop = 2
        try:
            pa._outside(asked, checks)
            _print(False, "Cancel works then")
        except pa.AdviceError:
            _print(made[1].pumps == 2 and made[1].closed == 1, "Cancel works then")
    finally:
        kernel_limit.window = real
    body = asked[0][0].Document.addObject("Part::Feature", "Sized")
    body.Shape = asked[0][1]
    first, kept = pa._sizes(body), pa._SIZES[pa._where(body)]
    _print(pa._sizes(body) == first and pa._SIZES[pa._where(body)] is kept, "a body's sizes are worked out once")
    body.Shape = asked[1][1]
    _print(pa._sizes(body) != first and pa._sizes(body)[0] == body.Shape.Volume, "...and anew when it changed")


def _outside(pa, rule, pull, checks):
    """Several bodies, checked by other programs while the window lives: the same results, one body of two that are alike
    given out; Cancel says so; a program that gives no answer: checked here."""
    import FreeCAD as App

    from fission180 import kernel_limit

    doc = App.newDocument("advice_outside")
    parts = [_plate(), _tray(), _tray()]
    parts[2].translate(App.Vector(300, 0, 0))
    asked = [(doc.addObject("PartDesign::Body", "Body"), shape, rule, pull) for shape in parts]
    here, calls = pa.measure_shape, []
    real, most = kernel_limit.run_all, pa.OUTSIDE[0]
    pa.OUTSIDE[0] = 0
    pa.measure_shape = lambda *args: calls.append(1) or here(*args)
    try:
        runs = kernel_limit.STATE["runs"]
        known = pa._outside(asked, checks)
        programs = kernel_limit.STATE["runs"] - runs
        _print(len(known) == 2 and 1 <= programs <= 2, "two of three bodies checked outside (%d programs)" % programs)
        got = [pa.measure_cached(*one[:4], checks, known) for one in asked]
        _print(not calls, "none of them checked in the window's program too")
        want = [json.loads(json.dumps(here(shape, rule, pull, checks))) for shape in parts[:2]]
        diff = _differences(want, json.loads(json.dumps(got[:2])))
        _print(not diff, "the same results as here %s" % diff[:3])
        _print(pa._outside(asked, checks) == {}, "nothing given out when nothing changed")
        pa.forget(doc)

        def cancel(*_args, **_kw):
            raise kernel_limit.Cancelled()

        kernel_limit.run_all = cancel
        try:
            pa._outside(asked, checks)
            _print(False, "Cancel says that nothing was checked")
        except pa.AdviceError as exc:
            _print("Cancelled" in str(exc), "Cancel says that nothing was checked")
        kernel_limit.run_all = lambda *_args, **_kw: None
        _print(pa._outside(asked, checks) == {}, "no other program: checked here")
        _window_lives(pa, kernel_limit, asked, checks)
        pa._KEYS[0] = {}  # (as in measure())
        try:
            one = parts[0]
            _print(pa.alike_key(one) is pa.alike_key(one) and pa.shape_key(one) is pa.shape_key(one),
                   "what a body is like is read once in a measure")
        finally:
            pa._KEYS[0] = None
        _print(pa.alike_key(one) is not pa.alike_key(one), "...and anew for the next one")
    finally:
        pa.OUTSIDE[0], pa.measure_shape, kernel_limit.run_all = most, here, real
        pa.forget(doc)
        App.closeDocument(doc.Name)


def main():
    import FreeCAD as App

    from fission180 import plastic_advice as pa
    from fission180 import plastic_advice_core as core
    from fission180 import plastic_core as pc

    rule = pc.evaluated(pc.library_rule(pc.DEFAULT_RULE))
    checks = ("thickness", "variation", "draft", "knife", "undercut")
    pull = App.Vector(0, 0, 1)
    for name, make in (("plate with 400 holes", _plate), ("tray with 121 holes", _tray)):
        shape = make()
        start = time.time()
        now = pa.measure_shape(shape, rule, pull, checks)
        print("advice check time %s %.2f s (%d faces)" % (name, time.time() - start, len(shape.Faces)))
        saved = _one_at_a_time(core)
        try:
            start = time.time()
            old = pa.measure_shape(shape, rule, pull, checks)
            print("advice check time %s one ray at a time %.2f s" % (name, time.time() - start))
        finally:
            core.RayGrid.cast, core.RayGrid.nearest_many = saved
        diff = _differences(json.loads(json.dumps(old)), json.loads(json.dumps(now)))
        _print(not diff, "%s: the same results as one ray at a time %s" % (name, diff[:3]))
        _print(len(now["faces"]) > 100, "%s: %d faces measured" % (name, len(now["faces"])))

    _drawn_colours()

    # only what changed is checked again
    doc = App.newDocument("advice_check")
    body = doc.addObject("PartDesign::Body", "Body")
    calls = []
    real = pa.measure_shape

    def counted(*args, **kw):
        calls.append(1)
        return real(*args, **kw)

    pa.measure_shape = counted
    try:
        shape = _tray()
        first = pa.measure_cached(body, shape, rule, pull, checks)
        again = pa.measure_cached(body, shape.copy(), rule, pull, checks)
        _print(len(calls) == 1 and first == again, "an unchanged body is not checked again")
        moved = shape.copy()
        moved.translate(App.Vector(0, 0, 5))
        pa.measure_cached(body, moved, rule, pull, checks)
        _print(len(calls) == 2, "a moved body is checked again")
        thin = dict(rule, minimum_thickness=1.6)
        pa.measure_cached(body, moved, thin, pull, checks)
        _print(len(calls) == 3, "a changed rule checks the body again")
        pa.measure_cached(body, moved, thin, pull, checks[:2])
        _print(len(calls) == 4, "other checks check the body again")
        # one of several equal bodies is measured, the others take its results moved along
        del calls[:]
        known = {}
        pa.measure_like(shape, rule, pull, checks, known)
        aside = shape.copy()
        aside.translate(App.Vector(130.7, -41.3, 12.9))
        took = pa.measure_like(aside, rule, pull, checks, known)
        _print(len(calls) == 1, "a body like one before it is not measured again")
        itself = json.loads(json.dumps(real(aside, rule, pull, checks)))
        ends = _differences(itself["faces"]["Face1"], took["faces"]["Face1"], near=1.01e-4)
        for data in (itself, took):  # (where a big face is read hangs on its triangles, which
            for entry in data["faces"].values():  # turn out otherwise at another place)
                entry.pop("samples")
        diff = ends + _differences(itself, took, near=1e-3)
        _print(not diff, "...and has the results it would have had itself %s" % diff[:3])
        turned = shape.copy()
        turned.rotate(App.Vector(), App.Vector(1, 0, 0), 90)
        pa.measure_like(turned, rule, pull, checks, known)
        _print(len(calls) == 2, "a turned one is measured itself")
        pa.measure_like(aside, thin, pull, checks, known)
        _print(len(calls) == 3, "one with another rule is measured itself")
    finally:
        pa.measure_shape = real
        pa.forget(doc)
        App.closeDocument(doc.Name)
    _outside(pa, rule, pull, checks)
    print("advice check done %d" % len(DONE))
