# SPDX-License-Identifier: LGPL-2.1-or-later
"""Everything the FORM workspace is asked for, each on its whole way through a design, in real FreeCAD
without a window (Fission180Tests/unit/test_form_visit_freecad.py runs it): box, plane, cylinder, sphere,
Edit Form, Insert Edge, Crease, Bridge, symmetry and Finish Form (a valid solid).

For each of them:
  * Create Form, the tools as their dialogs run them (form_tools.TOOLS, form_edit), one undo step each;
  * undo and redo of the last tool, the design saved, closed and opened in the middle of the form;
  * Finish Form: FreeCAD finds the shape sound, its size or volume is what geometry says;
  * undo (the form is open again) and redo, saved, closed, opened, worked out anew: the same shape;
  * Edit Feature: the cage that comes back is the one that was finished, and Cancel leaves all as it was;
  * the AI connector's create_form with the same edits in words gives the same cage; one undo takes it back.

Prints "form visit OK|BAD <what>" and "form visit done <n>"."""

import os
import tempfile

import FreeCAD as App
import numpy as np

DONE, HOST = [0], []


def check(what, good, note=""):
    DONE[0] += 1
    print("form visit %s %s%s" % ("OK" if good else "BAD", what, " (%s)" % (note,) if note else ""), flush=True)


def call(tool, **args):
    from fission180.ai import headless

    if not HOST:
        HOST.append(headless.HeadlessHost())
    answer = headless.call(tool, args, HOST[0])
    return answer["text"], bool(answer["is_error"])


# -------------------------------------------------------------------- what is done
def _plane(z=0.0):
    from fission180 import form_tools as ft

    stand = np.column_stack([(0.0, 0.0, z), np.eye(3)])
    return {"plane": [ft.Outside("plane", label="XY", frame=stand)]}


def near(cage, kind, *places):
    """The points, edges or faces that lie nearest to these places on the smooth surface, as a click."""
    from fission180 import form_script as fs

    found = fs.Places(cage)
    return [found.name(kind, int(np.argmin(np.linalg.norm(found.of(kind) - p, axis=1)))) for p in places]


def tool(key, picks=None, **values):
    """A step: a tool as its dialog runs it. picks: {kind: places} or a function of the cage."""

    def step(cage):
        from fission180 import form_tools as ft

        boxes = picks(cage) if callable(picks) else picks or _plane()
        return ft.TOOLS[key](cage, boxes, values)[0]

    return key, step


def edit_form(kind, places, pull=False, **moved):
    """A step: Edit Form as its dialog does it (the World's directions). move, turn, scale."""

    def step(cage):
        from fission180 import form_edit, form_script as fs

        picks = places(cage) if callable(places) else {kind: near(cage, kind, *places)}
        if pull:  # (Alt)
            cage, picks = form_edit.pull_out(cage, picks)
        here = fs.Places(cage).points
        values = dict(form_edit.NONE)
        for word, numbers in moved.items():
            values.update({(word, i): float(number) for i, number in enumerate(numbers)})
        frame = form_edit.frame(cage, picks, form_edit.WORLD, here)
        return form_edit.Move(cage, picks, frame, form_edit.WORLD, here).cage(values)

    return "EditForm", step


def _size(shape):
    box = shape.optimalBoundingBox(True)
    return np.array([box.XLength, box.YLength, box.ZLength])


def _is(got, want, share):
    return abs(got / want - 1) < share, "%.6g for %.6g" % (got, want)


def _sized(*want):
    return lambda shape: (np.abs(_size(shape) - want).max() < 0.01, _size(shape).round(4).tolist())


BOX = dict(length=60, width=40, height=20)
TWO = [tool("Box", **BOX), tool("Box", x=100, **BOX)]
FACING = {"side one": [[30, 5, 5], [30, -5, 5], [30, 5, 15], [30, -5, 15]],
          "side two": [[70, 5, 5], [70, -5, 5], [70, 5, 15], [70, -5, 15]]}  # fmt: skip


def _two_sides(cage):
    return {box: {"faces": near(cage, "faces", *places)} for box, places in FACING.items()}


def _alike(shape):
    """Both sides of the mirror x = 0 the same, and wider than the box was."""
    box = shape.optimalBoundingBox(True)
    return abs(box.XMin + box.XMax) < 1e-4 and box.XMax > 32, (round(box.XMin, 4), round(box.XMax, 4))


# The walk-through of docs/fission180/sculpting.md, step by step
MOUSE = dict(length=110, width=62, height=38, length_faces=4, width_faces=2, height_faces=2, length_symmetry=False,
             width_symmetry=True)  # fmt: skip


def _nose(cage):
    """A box drawn round the upper points at the right end, seen from the front."""
    from fission180 import form_script as fs

    at = fs.Places(cage).points
    return {"points": np.nonzero((at[:, 0] > 20) & (at[:, 2] > 25))[0].tolist()}


def _under(cage):
    """A double click on an edge of each side of the underside's rim, Ctrl held."""
    from fission180 import form_pick

    clicked = near(cage, "edges", [-15, -31, 0], [-15, 31, 0], [-55, 15, 0], [55, 15, 0])
    return {"edges": sorted({e for one in clicked for e in form_pick.loop(cage, one)})}


def _stands(shape):
    """It stands flat, is as long and wide as asked, and both sides are the same."""
    foot = [f for f in shape.Faces if type(f.Surface).__name__ == "Plane" and abs(f.CenterOfMass.z) < 1e-9]
    size, middle = _size(shape), shape.optimalBoundingBox(True).Center
    good = len(foot) == 1 and foot[0].Area > 5000 and abs(middle.y) < 1e-4 and abs(size[0] - 110) < 0.01
    return good, ([f.Area for f in foot], size.round(3).tolist(), middle.y)


def features():
    """name: (steps as the dialogs do them, the same in words, is the finished shape right, solid?)"""
    box = dict(BOX, do="box")
    ball = 4 / 3 * np.pi * 20**3
    exact = [None]

    def same_volume(shape):  # (Insert Edge, Exact: the surface stays)
        from fission180 import form_brep, form_cage as fc
        from Fission180Tests.headless.form_solid_measure import exact_volume

        if exact[0] is None:
            exact[0] = exact_volume(form_brep.build(tool("Box", **BOX)[1](fc.Cage([], []))).shape)
        return _is(exact_volume(shape), exact[0], 1e-6)

    return {
        "box": ([tool("Box", **BOX)], [box], _sized(60, 40, 20), True),
        "plane": ([tool("Plane", length=60, width=40)], [{"do": "plane", "length": 60, "width": 40}],
                  _sized(60, 40, 0), False),
        "cylinder": ([tool("Cylinder", diameter=40, height=30)],
                     [{"do": "cylinder", "diameter": 40, "height": 30}],
                     lambda s: _is(s.Area, np.pi * 40 * 30, 0.005), False),
        "sphere": ([tool("Sphere", diameter=40)], [{"do": "sphere", "diameter": 40}],
                   lambda s: _is(s.Volume, ball, 0.01), True),
        "edit form: move, turn, scale, pull out": (
            [tool("Box", **BOX), edit_form("faces", [[15, 10, 20]], move=(0, 0, 8)),
             edit_form("faces", [[-15, 10, 20]], turn=(0, 0, 20), scale=(0.8, 0.8, 1)),
             edit_form("faces", [[30, 10, 5]], pull=True, move=(15, 0, 0))],
            [box, {"do": "move", "pick": {"faces": [[15, 10, 20]]}, "by": [0, 0, 8]},
             {"do": "move", "pick": {"faces": [[-15, 10, 20]]}, "turn": [0, 0, 20], "scale": [0.8, 0.8, 1]},
             {"do": "pull_out", "pick": {"faces": [[30, 10, 5]]}, "by": [15, 0, 0]}],
            lambda s: (s.BoundBox.XMax > 38 and s.BoundBox.ZMax > 21, s.BoundBox), True),
        "insert edge": ([tool("Box", **BOX), tool("InsertEdge", lambda c: {"edges": near(c, "edges", [15, 0, 20])},
                                                  mode="Exact", at=0.5)],
                        [box, {"do": "insert_edge", "pick": {"edges": [[15, 0, 20]]}, "mode": "exact",
                               "at": 0.5}], same_volume, True),
        "crease": ([tool("Box", **BOX), tool("Crease", lambda c: {"edges": list(c.edges())})],
                   [box, {"do": "crease", "pick": {"edges": "all"}}],
                   lambda s: _is(s.Volume, 60 * 40 * 20, 1e-9), True),
        "bridge": ([*TWO, tool("Bridge", _two_sides, faces=2)],
                   [box, dict(box, x=100), {"do": "bridge", "faces": 2, "side_one": {"faces": FACING["side one"]},
                                            "side_two": {"faces": FACING["side two"]}}],
                   lambda s: (abs(_size(s)[0] - 160) < 2, _size(s).round(3).tolist()), True),
        "symmetry": ([tool("Box", symmetry="Mirror", **BOX), edit_form("faces", [[30, 10, 5]], move=(9, 0, 0))],
                     [dict(box, symmetry="mirror"), {"do": "move", "pick": {"faces": [[30, 10, 5]]}, "by": [9, 0, 0]}],
                     _alike, True),
        "the mouse of the sculpting page": (
            [tool("Box", symmetry="Mirror", **MOUSE), edit_form("points", _nose, move=(0, 0, -14)),
             edit_form("points", [[0, -31, 19]], move=(0, 5, 0)), tool("Crease", _under)],
            [dict(MOUSE, do="box", symmetry="mirror"),
             {"do": "move", "pick": {"points": {"box": [20, -40, 25, 60, 40, 40]}}, "by": [0, 0, -14]},
             {"do": "move", "pick": {"points": [[0, -31, 19]]}, "by": [0, 5, 0]},
             {"do": "crease", "pick": {"edges": {"around": {"facing": [0, 0, -1], "within": 50}}}}],
            _stands, True),
    }  # fmt: skip


# -------------------------------------------------------------------- the whole way
def _reopened(doc, path):
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.UndoMode = 1  # (the window does it)
    return doc


def _forms(doc):
    from fission180 import form

    return [o for o in doc.Objects if form.is_form(o)]


def _same(one, two):
    return (one.faces == two.faces and one.creases == two.creases and one.tees == two.tees
            and len(one.points) == len(two.points) and abs(one.points - two.points).max() < 1e-9)  # fmt: skip


def one(name, steps, words, right, solid):
    from fission180 import form, form_draft as fd, transactions

    path = os.path.join(tempfile.mkdtemp(), "visit.FCStd")
    doc = App.newDocument("FormVisit")
    doc.UndoMode = 1
    draft = fd.start(doc)
    texts = [draft.Visit]
    for title, step in steps:
        visit = fd.visit_of(draft)
        cage = step(visit.cage)
        if cage.problems():
            check("%s: %s gives a sound cage" % (name, title), False, cage.problems()[0])
        with transactions.undo_step(doc, title):
            fd.write(draft, visit.with_cage(cage, fd.next_name(draft)))
        texts.append(draft.Visit)
    undone = []
    for text in texts[-2::-1]:
        doc.undo()
        undone.append(fd.of(doc) is not None and fd.of(doc).Visit == text)
    for _ in steps:
        doc.redo()
    check("%s: each tool one undo step, and redo" % name, all(undone) and fd.of(doc).Visit == texts[-1], undone)
    doc = _reopened(doc, path)
    draft = fd.of(doc)
    check("%s: saved and opened in the middle of the form" % name, draft is not None and draft.Visit == texts[-1])

    cage = fd.visit_of(draft).cage
    made = fd.finish(draft)
    check("%s: one body, one step" % name, len(made) == 1 and fd.of(doc) is None, len(made))
    step, shape = made[0], made[0].Shape
    kind = "a solid" if solid else "a surface"
    sound = shape.isValid() and not form.problem(step) and (
        len(shape.Solids) == 1 and shape.isClosed() and shape.Volume > 0 if solid else not shape.Solids)  # fmt: skip
    try:
        shape.check(True)
    except Exception as exc:
        sound = str(exc)
    check("%s: %s FreeCAD's checks pass" % (name, kind), sound is True, sound)
    good, note = right(shape)
    check("%s: its measure" % name, good, note)
    size = shape.Volume if solid else shape.Area
    doc.undo()
    check("%s: undo opens the form again" % name, fd.of(doc) is not None and not _forms(doc))
    doc.redo()
    check("%s: redo finishes it" % name, fd.of(doc) is None and len(_forms(doc)) == 1)
    doc = _reopened(doc, path)
    step = _forms(doc)[0]
    step.touch()
    doc.recompute()
    now = step.Shape.Volume if solid else step.Shape.Area
    check("%s: the same shape from the file, worked out anew" % name, abs(now / size - 1) < 1e-9, (now, size))
    draft = fd.open_step(step)
    check("%s: Edit Feature brings the cage back" % name, _same(fd.visit_of(draft).cage, cage)
          and fd.visit_of(draft).cage.symmetry == cage.symmetry)  # fmt: skip
    fd.cancel(draft)
    now = step.Shape.Volume if solid else step.Shape.Area
    check("%s: Cancel leaves it" % name, fd.of(doc) is None and abs(now / size - 1) < 1e-9)
    App.closeDocument(doc.Name)

    call("new_design", name="Words")
    text, bad = call("create_form", name="Same", edits=words)
    doc = App.ActiveDocument
    found = _forms(doc)
    check("%s: the AI connector makes the same" % name, not bad and len(found) == 1
          and _same(form.cage_of(found[0]), cage), text[:300] if bad else "")  # fmt: skip
    call("undo")
    check("%s: and one undo takes it back" % name, not _forms(doc))
    App.closeDocument(doc.Name)


def main():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    from fission180 import form_tools

    form_tools.load()
    for name, given in features().items():
        try:
            one(name, *given)
        except Exception as exc:
            import traceback

            traceback.print_exc()
            check(name, False, repr(exc))
        for doc in list(App.listDocuments()):
            App.closeDocument(doc)
    print("form visit done %d" % DONE[0], flush=True)
