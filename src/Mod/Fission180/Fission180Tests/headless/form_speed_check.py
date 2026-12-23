# SPDX-License-Identifier: LGPL-2.1-or-later
"""How long Finish Form and one picture of a drag take with about 100, 500, 1,000 and 2,000 faces, in real
FreeCAD without a window. Not only boxes: the shape has a waist, a dent, two pulled-out horns with a bridge
between them (star points), a crease and a mirror, so nothing is flat but its foot.

    freecadcmd -c "from Fission180Tests.headless import form_speed_check as c; c.main()"

Prints "form speed <faces> faces: ..." with the processor's own time beside the clock's (other programs on the
machine slow the clock only), "form speed OK|BAD <what>" against what docs/fission180/dev/briefs/form.md asks for
(100 faces below 1 s, 1,000 below 5 s, 2,000 faces dragged 30 times a second on one core) and "form speed
done <n>". The limits are held against the processor's time."""

import time

import numpy as np

SIZES = ((6, 4, 3), (12, 8, 7), (18, 12, 10), (24, 18, 14))  # faces along a box: 108, 472, 1032, 2040
DONE = [0]


def check(what, good, note=""):
    DONE[0] += 1
    print("form speed %s %s (%s)" % ("OK" if good else "BAD", what, note), flush=True)


def shape(n):
    from fission180 import form_script as fs, form_cage as fc

    a, b, c = n
    edits = [
        {"do": "box", "length": 100, "width": 60, "height": 40, "length_faces": a, "width_faces": b,
         "height_faces": c, "symmetry": "mirror", "length_symmetry": False, "width_symmetry": True},
        {"do": "crease", "pick": {"edges": {"around": {"facing": [0, 0, -1], "within": 30}}}},
        {"do": "pull_out", "pick": {"faces": [[-25, 0.1, 40], [-25, -0.1, 40]]}, "by": [0, 0, 15]},
        {"do": "pull_out", "pick": {"faces": [[25, 0.1, 40], [25, -0.1, 40]]}, "by": [0, 0, 15]},
    ]  # fmt: skip
    cage = fs.run(fc.Cage([], []), edits)[0]
    p = cage.points.copy()
    p[:, 1] *= 1 - 0.25 * np.cos(p[:, 0] / 50 * np.pi / 2) ** 2
    p[:, 2] += np.where(p[:, 2] > 5, 0.002 * p[:, 0] ** 2, 0)
    return cage.copy(p)


def stars(n):
    """An egg of n triangles, each cut into three four-sided faces: the slowest there is, for every face lies
    at a star point and none can be made one with its neighbours."""
    from scipy.spatial import ConvexHull

    from fission180 import form_cage as fc

    k = np.arange(n // 2 + 2) + 0.5
    up, round_ = np.arccos(1 - 2 * k / len(k)), np.pi * (1 + 5**0.5) * k
    ball = np.stack([np.cos(round_) * np.sin(up), np.sin(round_) * np.sin(up), np.cos(up)], 1)
    places = [tuple(p) for p in (ball * (50, 30, 20)).tolist()]
    middles, faces = {}, []

    def middle(a, b):
        if (min(a, b), max(a, b)) not in middles:
            middles[min(a, b), max(a, b)] = len(places)
            places.append(tuple((np.array(places[a]) + places[b]) / 2))
        return middles[min(a, b), max(a, b)]

    for a, b, c in ConvexHull(ball).simplices.tolist():
        if np.cross(ball[b] - ball[a], ball[c] - ball[a]) @ ball[a] < 0:
            b, c = c, b
        ab, bc, ca = middle(a, b), middle(b, c), middle(c, a)
        heart = len(places)
        places.append(tuple((np.array(places[a]) + places[b] + places[c]) / 3))
        faces += [(a, ab, heart, ca), (b, bc, heart, ab), (c, ca, heart, bc)]
    return fc.Cage(places, faces)


def _took(work, times=1):
    """(the clock's seconds, the processor's) of the quickest of some runs."""
    best = None
    for _ in range(times):
        wall, own = time.perf_counter(), time.process_time()
        work()
        now = time.perf_counter() - wall, time.process_time() - own
        best = now if best is None or now[1] < best[1] else best
    return best


def finish(cage):
    """(the step's work as Finish Form does it, its parts, the solid)."""
    import FreeCAD as App

    from fission180 import form, form_brep, form_check

    doc = App.newDocument("FormSpeed")
    held = []

    def work():
        held[:] = form.make(doc, [("Body1", None, cage)])
        doc.recompute()

    whole = _took(work)
    shape = held[0].Shape
    good = shape.isValid() and len(shape.Solids) == 1 and not form.problem(held[0])
    made = []
    parts = {"solid": _took(lambda: made.append(form_brep.build(cage))), "crossing": _took(lambda: form_check.note(cage)),
             "sound": _took(lambda: made[0].shape.isValid())}  # fmt: skip
    App.closeDocument(doc.Name)
    return whole, parts, good, len(shape.Faces)


def drag(cage, many=30):
    """One picture while a point is dragged: where the points are, the surface, its lines and lights."""
    from fission180 import form_edit, form_look

    top = int(np.argmin(np.linalg.norm(cage.points - (0, 0, 40), axis=1)))
    picks = {"points": [top]}
    look = form_look.Look(cage)
    frame = form_edit.frame(cage, picks, form_edit.WORLD, look.points[look.verts])
    out = {}
    for soft in (None, {"extent": "Distance", "transition": "Smooth", "reach": 30.0}):
        mover = form_edit.Move(cage, picks, frame, form_edit.WORLD, look.points[look.verts], soft)
        values = dict(form_edit.NONE)

        def work():
            for k in range(many):
                values["move", 2] = 0.1 * k
                look.move(mover.points(values))
                look.normals()

        work()  # (the first one makes ready)
        out["soft" if soft else "one point"] = tuple(s / many for s in _took(work, 3))
    return out


def main():
    for n in SIZES:
        cage = shape(n)
        count = len(cage.faces)
        whole, parts, good, faces = finish(cage)
        moves = drag(cage)
        print("form speed %d faces: Finish Form %.2f s (processor %.2f; %s), %d faces on the solid; a picture while "
              "dragging %s" % (count, *whole, ", ".join("%s %.2f" % (k, v[1]) for k, v in parts.items()), faces,
                               ", ".join("%s %.1f ms (processor %.1f)" % (k, *(1e3 * s for s in v))
                                         for k, v in moves.items())), flush=True)  # fmt: skip
        check("%d faces: a sound solid" % count, good)
        limit = 1.0 if count < 200 else 5.0 if count < 1100 else 10.0
        check("%d faces: Finish Form below %g s" % (count, limit), whole[1] < limit, "%.2f" % whole[1])
        check("%d faces: 30 pictures a second" % count, max(v[1] for v in moves.values()) < 1 / 30,
              {k: round(1 / v[1]) for k, v in moves.items()})  # fmt: skip
    cage = stars(320)
    whole, parts, good, faces = finish(cage)
    print("form speed %d faces, each at a star point: Finish Form %.2f s (processor %.2f), %d faces on the solid"
          % (len(cage.faces), *whole, faces), flush=True)  # fmt: skip
    check("%d faces at star points: a sound solid" % len(cage.faces), good)
    check("%d faces at star points: Finish Form below 10 s" % len(cage.faces), whole[1] < 10, "%.2f" % whole[1])
    print("form speed done %d" % DONE[0], flush=True)
