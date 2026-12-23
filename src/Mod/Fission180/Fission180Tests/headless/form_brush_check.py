# SPDX-License-Identifier: LGPL-2.1-or-later
"""Clay shaped by the Sculpt brushes becomes sound solids, in real FreeCAD without a window.

Strokes made up at random (seeded: brush, size, strength, line), several on each of five shapes, two of them with a
symmetry: the cage has to stay sound, and the finished body has to be one closed, valid solid whose volume is
that of the surface's small faces. A form that then crosses itself has to say so. One is saved, opened again and edited.

    freecadcmd -c "from Fission180Tests.headless import form_brush_check as c; c.main()"

prints "form brush OK|BAD <what>" and "form brush done <n>"."""

import os
import tempfile

import numpy as np

SEEDS = 5  # for each shape
STROKES = 6
DONE = [0]


def check(what, good, note=""):
    DONE[0] += 1
    if not good or DONE[0] % 5 == 0:
        print("form brush %s %s (%s)" % ("OK" if good else "BAD", what, note), flush=True)


SHAPES = {
    "box": {"do": "box", "length": 60, "width": 40, "height": 30, "length_faces": 6, "width_faces": 4, "height_faces": 3},
    "mirrored box": {"do": "box", "length": 60, "width": 40, "height": 30, "length_faces": 6, "width_faces": 4,
                     "height_faces": 3, "symmetry": "mirror", "length_symmetry": False, "width_symmetry": True},
    "ball": {"do": "quadball", "diameter": 50, "span_faces": 5},
    "ring": {"do": "torus", "diameter_1": 60, "diameter_2": 24},
    "ball with poles": {"do": "sphere", "diameter": 50, "symmetry": "circular"},
}  # fmt: skip


def strokes(cage, random):
    from fission180 import form_brush as br

    for _ in range(STROKES):
        clay = br.Clay(cage)
        kind = br.KINDS[random.integers(len(br.KINDS))]
        start = clay.surface[random.integers(len(clay.surface))]
        size = float(random.uniform(1.05, 2.0) * 2 * max(clay.wide(f) for f in range(len(cage.faces))))
        path, by = [start], None
        if kind == br.GRAB:
            by = random.normal(size=3) * 0.1 * size
        else:
            near = np.nonzero(np.linalg.norm(clay.surface - start, axis=1) < size)[0]
            path += [clay.surface[i] for i in random.choice(near, 2)]
        cage = br.run(cage, kind, path, size, float(random.uniform(20, 100)), by, bool(random.integers(2)))[0]
        if cage.problems():
            return cage
    return cage


def main():
    import FreeCAD as App

    from fission180 import form, form_cage, form_check, form_script, form_subdiv, volume_exact

    crossed = 0
    for name, first in SHAPES.items():
        start = form_script.run(form_cage.Cage([], []), [first])[0]
        for seed in range(SEEDS):
            what = "%s, seed %d" % (name, seed)
            cage = strokes(start, np.random.default_rng(100 + seed))
            check(what + ": a sound cage", not cage.problems(), cage.problems())
            doc = App.newDocument("Brushed")
            step = form.make(doc, [("Body1", None, cage)])[0]
            doc.recompute()
            shape = step.Shape
            if form_check.note(cage):
                crossed += 1
                check(what + ": crosses itself, and says so", bool(form.problem(step)) and not shape.Solids)
            else:
                rough, fine = (form_subdiv.Refined(cage, k).volume() for k in (3, 4))
                want = (4 * fine - rough) / 3
                got = volume_exact.volume(shape) if shape.Solids else 0.0
                check(what + ": a sound solid", shape.isValid() and len(shape.Solids) == 1 and shape.isClosed(),
                      form.problem(step))  # fmt: skip
                check(what + ": its volume", abs(got - want) < 2e-3 * want, (got, want))
            if seed == 0:
                kept(doc, step, cage, what)
            else:
                App.closeDocument(doc.Name)
    check("few cross themselves", crossed <= SEEDS, crossed)
    print("form brush done %d" % DONE[0], flush=True)


def kept(doc, step, cage, what):
    """Saved, opened, one more stroke through the step, undone."""
    import FreeCAD as App

    from fission180 import form, form_brush, transactions

    path = os.path.join(tempfile.mkdtemp(prefix="fission180-brush-"), "brushed.FCStd")
    doc.UndoMode = 1
    doc.saveAs(path)
    name = step.Name
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    step = doc.getObject(name)
    now = form.cage_of(step)
    check(what + ": opened again", now.faces == cage.faces and abs(now.points - cage.points).max() < 1e-9)
    doc.UndoMode = 1
    text, big = step.Cage, 3 * max(form_brush.Clay(now).wide(f) for f in range(len(now.faces)))
    more = form_brush.run(now, "smooth", [now.points[0]], big)[0]
    transactions.step(doc, "Sculpt: Smooth", lambda: (setattr(step, "Cage", more.to_text()), doc.recompute()))
    changed = step.Cage != text
    doc.undo()
    check(what + ": undone", changed and step.Cage == text)
    App.closeDocument(doc.Name)
    os.remove(path)
