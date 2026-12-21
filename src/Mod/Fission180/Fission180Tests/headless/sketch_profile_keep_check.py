# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sweep / loft of a sketch's only area, built by FreeCAD's own Pipe / Loft, when more is
drawn in that sketch later (sketch_profile_keep.py): it keeps the area that was picked, its name,
its place in the timeline and what is built on it. Real FreeCAD, no window; run by
Fission180Tests/unit/test_sketch_profile_keep_freecad.py. Prints "keep check BAD <what>" for every
failed check and "keep check done <n>" at the end.

The profile is 4 x 5 mm, swept or lofted 20 mm up: 400 mm3, with a 0.5 mm chamfer on one edge of
its top (0.625 mm3 less).
"""

import os
import tempfile
import traceback

import FreeCAD as App
import Part
import Sketcher

from .sketch_profiles_check import V, circle, line, rect

_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("keep check %s %s" % ("ok" if ok else "BAD", what), flush=True)


class Part180:
    """A body with the swept (lofted) profile and a chamfer on it."""

    def __init__(self, kind, operation="new_body"):
        from fission180 import loft, sweep

        self.core = sweep if kind == "sweep" else loft
        self.doc = App.newDocument("keep")
        self.doc.UndoMode = 1
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        plane = {getattr(o, "Role", ""): o for o in self.body.Origin.OutList}
        self.sketch = self._sketch(plane["XY_Plane"], rect(10, 0, 14, 5))
        for a, b in ((0, 1), (1, 2), (2, 3), (3, 0)):
            self.sketch.addConstraint(Sketcher.Constraint("Coincident", a, 2, b, 1))
        if operation == "cut":
            box = self.body.newObject("PartDesign::AdditiveBox", "Box")
            box.Length, box.Width, box.Height = 40, 40, 30
            box.Placement.Base = V(-5, -15, -2)
        other = self._sketch(
            plane["XZ_Plane" if kind == "sweep" else "XY_Plane"],
            line(12, 0, 12, 20) if kind == "sweep" else rect(10, 0, 14, 5),
            0 if kind == "sweep" else 20,
        )
        self.doc.recompute()
        options = {"operation": operation}
        self.picks = [(self.sketch, "InternalFace1")]
        if kind == "sweep":
            self.rest = ([(other, "Edge1")], [])
        else:
            self.picks.append((other, "InternalFace1"))
            self.rest = ([], [])
        self.doc.openTransaction("Step")
        self.step = self.core.build(self.picks, *self.rest, options)
        self.doc.recompute()
        self.doc.commitTransaction()
        self.chamfer = self.body.newObject("PartDesign::Chamfer", "Chamfer")
        self.chamfer.Base = (self.step, [self._edge()])
        self.chamfer.Size = 0.5
        self.doc.recompute()
        self.names = [self.doc.Name, self.step.Name]
        self.start = (self.step.Shape.Volume, self.chamfer.Shape.Volume)

    def _sketch(self, plane, geometry, height=0):
        sketch = self.body.newObject("Sketcher::SketchObject", "Sketch")
        sketch.AttachmentSupport = [(plane, "")]
        sketch.MapMode = "FlatFace"
        sketch.AttachmentOffset = App.Placement(V(0, 0, height), App.Rotation())
        sketch.addGeometry(geometry, False)
        return sketch

    def _edge(self):
        for i, edge in enumerate(self.step.Shape.Edges, start=1):
            if (edge.CenterOfMass - V(14, 2.5, 20)).Length < 1e-6:
                return "Edge%d" % i
        raise ValueError("the edge of the chamfer")

    def reopened(self, folder, old=False):
        """Saved and opened again; `old`: as saved before the notes existed."""
        names = [o.Name for o in (self.body, self.sketch, self.step, self.chamfer)]
        if old:
            self.step.removeProperty("Fission180WholeAreas")
        path = os.path.join(folder, "keep.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        self.body, self.sketch, self.step, self.chamfer = [self.doc.getObject(n) for n in names]

    def wider(self):
        self.sketch.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 5.0))

    def check(self, what, grown, chamfered=0.625):
        """The step grew by `grown` mm3 (a cut: shrank), nothing else changed."""
        from fission180 import timeline_ops

        self.doc.recompute()
        volumes = (self.step.Shape.Volume, self.chamfer.Shape.Volume)
        problems = [timeline_ops.problem(o) for o in (self.step, self.chamfer)]
        touched = [o.Name for o in self.doc.Objects if "Touched" in o.State]
        ok = (
            abs(volumes[0] - self.start[0] - grown) < 0.02
            and abs(volumes[1] - self.start[1] - grown) < 0.2
            and problems == [("", ""), ("", "")]
            and not touched
            and self.step.Name == self.names[1]
            and self.step.TypeId.endswith(("Pipe", "Loft"))
            and timeline_ops.profile_sketch(self.step) is self.sketch
        )
        _print(ok, "%s, %s: %.3f and %.3f, expected %+.3f of %.3f and %.3f (%s %s)"
               % (self.step.Label, what, *volumes, grown, *self.start, problems, touched))  # fmt: skip

    def steps(self):
        from fission180 import timeline_ops

        return [o.Name for o, _body in timeline_ops.steps(self.doc)]

    def hidden(self):
        from fission180 import sketch_profile_keep

        return [o.Name for o in self.doc.Objects if sketch_profile_keep.is_carrier(o)]

    def close(self):
        App.closeDocument(self.doc.Name)


def drawn_later(kind):
    """What a person draws in the profile's sketch once the step is there."""
    tube = -3.14159265 * 20 if kind == "sweep" else 0.0  # (a hole in what is swept, as in an
    # extrude; a loft's other section has no hole, so it stays full)
    grow = 50.0 if kind == "sweep" else 25.0  # (the sketch made 1 mm wider: one end of a loft)
    for what, draw, grown in (
        ("a circle beside it", lambda p: p.sketch.addGeometry(circle(60, 0, 3)), 0.0),
        ("a circle beside it, made wider in the same edit",
         lambda p: (p.sketch.addGeometry(circle(60, 0, 3)), p.wider()), grow),
        ("a loose line", lambda p: p.sketch.addGeometry(line(30, 0, 30, 9)), 0.0),
        ("a line across it", lambda p: p.sketch.addGeometry(line(12, -3, 12, 9)), 0.0),
        ("a circle inside it", lambda p: p.sketch.addGeometry(circle(12, 2.5, 1)), tube),
    ):  # fmt: skip
        part = Part180(kind)
        steps = part.steps()
        draw(part)
        part.check(what, grown)
        _print(part.steps() == steps, "%s, %s: the timeline is the same" % (kind, what))
        _print(len(part.hidden()) == 1, "%s, %s: one hidden profile" % (kind, what))
        part.close()


def and_then(kind):
    """The step goes on: sizes change, more is drawn, the step is edited, all is undone."""
    grow = 50.0 if kind == "sweep" else 25.0
    part = Part180(kind)
    part.sketch.addGeometry(circle(60, 0, 3))
    part.check("a circle", 0.0)
    part.wider()
    part.check("then wider", grow)
    part.sketch.addGeometry(rect(30, 0, 35, 5))
    part.sketch.addGeometry(line(12, -3, 12, 9))
    part.check("then more areas and a line across", grow)
    hidden = part.hidden()
    # edited in its dialog, all areas but its own deleted: the sketch itself again
    for index in reversed(range(4, part.sketch.GeometryCount)):
        part.sketch.delGeometry(index)
    part.check("then all of that deleted", grow)
    profiles, *_rest = part.core.read(part.step)
    _print([sub for obj, sub in profiles if obj is part.sketch] == ["InternalFace1"],
           "%s: its dialog shows its area (%s)" % (kind, [(o.Name, s) for o, s in profiles]))
    same = part.core.build(profiles, *part.rest, {"operation": "new_body"}, feature=part.step)
    part.doc.recompute()
    _print(same is part.step and part.step.Profile[0] is part.sketch and not part.hidden()
           and len(hidden) == 1, "%s edited: linked to its sketch again (%s)"
           % (kind, part.hidden()))  # fmt: skip
    part.sketch.addGeometry(circle(60, 0, 3))
    part.check("then a circle once more", grow)
    from fission180 import timeline_ops

    timeline_ops.delete(part.doc, [part.chamfer.Name, part.step.Name])
    _print(not part.hidden(), "%s deleted: its hidden profile too" % kind)
    part.close()


def undone(kind):
    part = Part180(kind)
    part.doc.openTransaction("Circle")
    part.sketch.addGeometry(circle(60, 0, 3))
    part.doc.recompute()
    part.doc.commitTransaction()
    part.check("a circle", 0.0)
    for times in range(2):
        part.doc.undo()
        part.sketch.touch()
        part.check("undone", 0.0)
        part.doc.redo()
        part.sketch.touch()
        part.check("done again", 0.0)
    part.close()


def files(kind):
    """Saved with its hidden profile, and a design made before the notes."""
    grow = 50.0 if kind == "sweep" else 25.0
    with tempfile.TemporaryDirectory() as folder:
        part = Part180(kind)
        part.sketch.addGeometry(circle(60, 0, 3))
        part.check("a circle", 0.0)
        part.reopened(folder)
        part.sketch.addGeometry(line(12, -3, 12, 9))
        part.wider()
        part.check("saved, opened, a line across and wider", grow)
        part.close()
        part = Part180(kind, "cut")
        part.reopened(folder, old=True)
        _print("Fission180WholeAreas" not in part.step.PropertiesList, "%s: an old design" % kind)
        part.sketch.addGeometry(circle(60, 0, 3))
        part.wider()
        part.check("an old design, a circle and wider", -grow)
        part.close()


def still_plain(kind):
    """One plain outline stays the sketch itself: nothing is put in between."""
    part = Part180(kind)
    part.sketch.addGeometry(Part.LineSegment(V(0, -5, 0), V(40, -5, 0)), True)  # construction
    part.wider()
    part.check("wider, with a construction line", 50.0 if kind == "sweep" else 25.0)
    _print(not part.hidden() and part.step.Profile[0] is part.sketch,
           "%s: still the sketch itself" % kind)  # fmt: skip
    part.close()


def by_an_ai(kind):
    """The AI tools give the whole sketch: its areas are noted by the step's rules (5 on)."""
    from fission180.ai.ops import step_rules

    part = Part180(kind)
    part.picks[0] = (part.sketch, "")
    part.step = part.core.build(part.picks, *part.rest, {"operation": "new_body"}, feature=part.step)
    step_rules.keep_whole({"rules": step_rules.RULES}, part.step)
    part.sketch.addGeometry(circle(60, 0, 3))
    part.sketch.addGeometry(line(30, 0, 30, 9))
    part.check("of a whole sketch (AI), more drawn", 0.0)
    part.close()


def main():
    from fission180 import sketch_area_fill

    sketch_area_fill.install()  # (as at start-up)
    for case in (drawn_later, and_then, undone, files, still_plain, by_an_ai):
        for kind in ("sweep", "loft"):
            try:
                case(kind)
            except Exception as exc:
                traceback.print_exc()
                _print(False, "%s %s raised %s: %s" % (case.__name__, kind, type(exc).__name__, exc))
                for name in list(App.listDocuments()):
                    App.closeDocument(name)
    print("keep check done %d" % _count[0], flush=True)
