# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Split Body that cannot be computed: its pieces stay as they were (found 2026-12-30: with the body it was cut with
deleted, the first piece became the whole body again and lay over the others), in real FreeCAD without a window.

    freecadcmd -c "from Fission180Tests.headless import split_tool_gone_check as c; c.main()"

  deleted      what it was split with is deleted (a body, its last step, a plane, a sketch), or one of two planes: the
               step is in error and says so, each piece stays, steps made on the pieces too; Undo, Redo, Compute All,
               the design saved and opened, the component moved meanwhile, and a new tool picked
  off          the tool suppressed, or behind the history marker: the split goes with it, the body is whole, no pieces
  misses       the tool moved beside the body, and back
  silhouette   the same for a Silhouette Split whose view direction is deleted

Prints "split gone BAD <what>" for each failed check and "split gone done <n>" at the end.
"""

import os
import shutil
import tempfile

import FreeCAD as App
import Part

from . import paste_new_check as made_up

V = App.Vector
_count = [0]


def check(ok, what, more=""):
    _count[0] += 1
    print("split gone %s %s %s" % ("ok" if ok else "BAD", what, more if not ok else ""), flush=True)


def _origin(body, role):
    return [o for o in body.Origin.OriginFeatures if o.Role == role][0]


def _plane(body, at):
    plane = body.newObject("PartDesign::Plane", "Cutter")
    plane.AttachmentSupport, plane.MapMode = [(_origin(body, "YZ_Plane"), "")], "FlatFace"
    plane.AttachmentOffset.Base = V(0, 0, at)
    return plane


def _line(body, at):
    sketch = body.newObject("Sketcher::SketchObject", "Cutter")
    sketch.AttachmentSupport, sketch.MapMode = [(_origin(body, "XY_Plane"), "")], "FlatFace"
    sketch.addGeometry(Part.LineSegment(V(at, 0, 0), V(at, 40, 0)), False)
    return sketch


class World:
    """Rod, a bar in the component Holder, split by something of Knife, a body across it in the component Rack. A boss
    stands on each piece."""

    def __init__(self, kind):
        from fission180 import components, silhouette, split

        self.doc = doc = App.newDocument("Gone")
        doc.UndoMode = 1
        components.keep_root_origin(doc)
        self.holder, self.rack = components.new_component(doc, "Holder"), components.new_component(doc, "Rack")
        self.rod = made_up._box(doc, self.holder, "Rod", (100, 10, 10), (0, 0, 0))
        self.knife = made_up._box(doc, self.rack, "Knife", (10, 40, 40), (45, -15, -15))
        self.cutters = {
            "a body": lambda: [self.knife], "a face": lambda: [self.knife.Tip],
            "a plane": lambda: [_plane(self.knife, 5)], "a sketch": lambda: [_line(self.knife, 5)],
            "two planes": lambda: [_plane(self.knife, 0), _plane(self.knife, 30)],
            "a view direction": lambda: [_plane(self.knife, 0)],
        }[kind]()  # fmt: skip
        doc.recompute()
        if kind == "a view direction":
            rod = self.rod.newObject("PartDesign::AdditiveCylinder", "Round")
            rod.Radius, rod.Height, rod.Placement.Base = 5, 20, V(50, 5, 0)
            doc.recompute()
            self.split = silhouette.build({
                "direction": (self.cutters[0], ""), "body": self.rod, "operation": "body"})  # fmt: skip
        else:
            subs = {"a face": "Face1", "a sketch": "Edge1"}
            self.split = split.build({"body": self.rod, "tools": [(c, subs.get(kind, "")) for c in self.cutters]})
        self.compute(False)
        self.bodies = [self.rod] + split.piece_bodies(self.split)
        self.names = [body.Name for body in self.bodies]
        for body in self.bodies:
            boss = body.newObject("PartDesign::AdditiveBox", "Boss")
            box = body.Shape.BoundBox
            boss.Length, boss.Width, boss.Height = 2, 2, 3
            boss.Placement.Base = V(box.XMin + 1, box.YMin + 1, box.ZMax)
        self.compute(False)

    def compute(self, all_of_it=True):
        from fission180 import joints, timeline_ops

        for obj in self.doc.Objects if all_of_it else ():
            obj.touch()
        self.doc.recompute()
        joints.after_rebuild(self.doc)
        timeline_ops.settle(self.doc)

    def look(self):
        """Volume and place, in its own coordinates, of what each body shows; None: it is not there."""
        from fission180 import bodies, split

        off, found = split.not_there(self.split, bodies.is_active_step(self.split)), []
        for body in self.bodies:
            if self.doc.getObject(self.names[self.bodies.index(body)]) is None:
                continue
            shape = body.Tip.Shape if body.Tip is not None else Part.Shape()
            if body in off or shape.isNull():
                found.append(None)
                continue
            box = shape.BoundBox
            found.append([round(x, 3) + 0.0 for x in (shape.Volume, box.XMin, box.XMax, box.ZMin, box.ZMax)])
        return found

    def says(self):
        from fission180 import timeline_ops

        return timeline_ops.problem(self.split)

    def close(self):
        App.closeDocument(self.doc.Name)


def _others_right(w):
    return [obj.Label for obj in w.doc.Objects if not obj.isValid() and obj is not w.split]


class Counted:
    """The names of what is computed in this block."""

    def __enter__(self):
        self.names = []
        App.addDocumentObserver(self)
        return self.names

    def __exit__(self, *_what):
        App.removeDocumentObserver(self)

    def slotRecomputedObject(self, obj):
        self.names.append(obj.Name)


def _steps_round_it(w, wanted):
    """With the split in error a step before it and one after it are changed, and changed back."""
    bar, boss = w.rod.Group[0], w.rod.Tip
    for wide, high in ((12, 5), (10, 3)):
        bar.Width, boss.Height = wide, high
        w.compute(False)
        now = w.look()
        check(now[1:] == wanted[1:], "... a step before it changed: the other pieces stay", (wanted, now))
        same = abs(now[0][0] - wanted[0][0] - 4 * (high - 3)) < 1e-3
        check(same, "... a step on the first piece changed: worked out on that piece", (wanted, now))
        with Counted() as again:
            w.compute(False)
        check(w.look() == now and not again, "... and nothing is left to compute", again)


def deleted():
    from fission180 import split, timeline_ops

    for kind in ("a body", "a face", "a plane", "a sketch", "two planes"):
        w = World(kind)
        wanted, name = w.look(), w.split.Name
        check(len(wanted) > 1 and w.says() == ("", ""), "%s splits it" % kind, (wanted, w.says()))
        if kind == "a body":
            timeline_ops.delete_bodies(w.doc, [w.knife.Name])
        else:
            timeline_ops.delete(w.doc, [w.cutters[0].Name])
        level, words = w.says()
        begins = "One of its splitting tools" if kind == "two planes" else "What it was split with"
        said = level == "error" and words.startswith(begins + " is gone")
        check(said, "%s is deleted: the split says so" % kind, words)
        check(w.look() == wanted, "... and its pieces stay as they were", (wanted, w.look()))
        check(not _others_right(w), "... and what was made on them", _others_right(w))
        w.compute()
        check(w.look() == wanted, "... Compute All", (wanted, w.look()))
        w.doc.undo()
        w.compute()
        check(w.look() == wanted and w.says() == ("", ""), "... Undo", (wanted, w.look(), w.says()))
        w.doc.redo()
        w.compute()
        check(w.look() == wanted and w.says()[0] == "error", "... Redo", (wanted, w.look(), w.says()))
        _steps_round_it(w, wanted)
        w.doc.openTransaction("Move")
        w.holder.Placement = App.Placement(V(7, 30, 5), App.Rotation(V(0, 0, 1), 30))
        w.doc.commitTransaction()
        w.compute()
        check(w.look() == wanted, "... its component moved and turned", (wanted, w.look()))
        folder = tempfile.mkdtemp(prefix="gone")
        try:
            path = os.path.join(folder, "Gone.FCStd")
            w.doc.saveAs(path)
            w.close()
            w.doc = App.openDocument(path)
            w.split, w.bodies = w.doc.getObject(name), [w.doc.getObject(n) for n in w.names]
            w.compute()
            check(w.look() == wanted and w.says()[0] == "error", "... saved and opened", (wanted, w.look(), w.says()))
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        options = split.read(w.split)
        if kind != "two planes":
            across = _plane(w.bodies[0], 60)
            w.compute(False)
            options["tools"] = [(across, "")]
        split.build(options, w.split)
        w.compute()
        now = [one for one in w.look() if one is not None]
        check(w.says() == ("", "") and len(now) == 2, "... and with another tool it splits again", (now, w.says()))
        whole = sum(one[0] for one in now)
        check(abs(whole - 10000 - 2 * 12) < 1e-3, "... in two pieces that are the whole body", now)
        w.close()


def off():
    from fission180 import timeline_ops

    for kind in ("a body", "a plane"):
        for how in ("suppressed", "behind the marker"):
            w = World(kind)
            wanted = w.look()
            if how == "suppressed":
                name = w.knife.Tip.Name if kind == "a body" else w.cutters[0].Name
                timeline_ops.suppress(w.doc, [name])
            else:
                timeline_ops.roll(w.doc, {w.rod.Name: w.rod.Group[0].Name})
            check(w.look()[1:] == [None] * (len(wanted) - 1), "%s %s: there are no pieces" % (kind, how), w.look())
            check(abs(w.look()[0][0] - 10000) < 20, "... the body is whole", w.look())
            if how == "suppressed":
                timeline_ops.unsuppress(w.doc, [name])
            else:
                timeline_ops.roll_to_end(w.doc)
            check(w.look() == wanted and w.says() == ("", ""), "... and back", (wanted, w.look(), w.says()))
            w.close()


def misses():
    w = World("a body")
    wanted, knife = w.look(), w.knife.Tip
    stood = App.Placement(knife.Placement)
    knife.Placement = App.Placement(V(0, 100, 0), App.Rotation()).multiply(stood)
    w.compute()
    check(w.says()[0] == "error" and w.look() == wanted, "the tool moved beside the body", (w.says(), wanted, w.look()))
    knife.Placement = stood
    w.compute()
    check(w.says() == ("", "") and w.look() == wanted, "... and back", (w.says(), wanted, w.look()))
    w.rack.Placement = App.Placement(V(0, 100, 0), App.Rotation())
    w.compute()
    check(w.says() == ("", "") and w.look() == wanted, "its component moved: the split goes on (stood.py)", w.says())
    w.close()


def silhouette():
    from fission180 import timeline_ops

    w = World("a view direction")
    wanted = w.look()
    timeline_ops.delete(w.doc, [w.cutters[0].Name])
    w.compute()
    check(w.says()[0] == "error" and "view direction is gone" in w.says()[1], "a view direction is deleted", w.says())
    check(len(wanted) > 1 and w.look() == wanted, "... the pieces stay as they were", (wanted, w.look()))
    w.doc.undo()
    w.compute()
    check(w.says() == ("", "") and w.look() == wanted, "... Undo", (w.says(), wanted, w.look()))
    w.close()


PARTS = "deleted off misses silhouette".split()


def main(*only):
    for part in only or PARTS:
        try:
            globals()[part]()
        except Exception as exc:
            import traceback

            check(False, "%s did not get through" % part, "%s %s" % (exc, traceback.format_exc()[-900:]))
    print("split gone done %d" % _count[0], flush=True)
