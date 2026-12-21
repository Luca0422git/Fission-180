# SPDX-License-Identifier: LGPL-2.1-or-later
"""An extrude keeps the profile it was built from when curves are added to its sketch later
(Fusion keeps the profiles picked). In real FreeCAD without a window; run by
Fission180Tests/unit/test_extrude_keeps_profile_freecad.py. Prints "keeps check BAD <what>"
for every failed check and "keeps check done <n>" at the end.

A  The AI's extrude of a sketch (step rules 5) still takes the whole sketch when it is built
   (the same faces and edges, in the same order: the AI's selectors and the documentation's
   answers are unchanged), with the areas it covers noted; once the sketch gets more curves
   it takes those areas, as the Extrude dialog takes a selected sketch. A line drawn beside
   it, a circle beside it, a line across it, a construction line: the part stays as it was
   (before: "Wire is not closed", or the new circle was extruded too). The AI hunt's case: lines and a face of the shaft projected
   into the keyway's sketch left the keyway cut as it was (it broke, then cut less).
   A Revolve of a sketch of two areas the same way.
B  A step list written before (no "rules": golden models, older designs) still extrudes the
   whole sketch, as it always did.
C  An extrude of one picked area (the dialog's way): a line across another area, and a line
   across the picked area itself, change nothing (before: the picked area was split and only
   one piece was kept, silently); a curve around it deleted: the step fails and the timeline
   says the profile is gone, in words.
D  Saved and opened again: the AI's extrude still keeps its areas; an old whole-sketch
   extrude builds the same as before.
E  A sketch drawn again (2026-12-21 report, issues 3 and 13): an AI Intersect extrude of a
   plan sketch whose curves were all deleted and drawn anew keeps the whole sketch (before:
   it became "Sketch2.InternalFace1"); a cut that took its areas (a line drawn beside) and
   whose rectangle was then drawn again elsewhere takes the whole sketch again (before: "a
   sketch profile it was made from is gone"; the line beside is open, so: the area the whole
   sketch covers now); an XZ sketch of two areas in another body,
   taken as its areas, leaves the new bodies where they were (before: turned 90 degrees
   about X and moved).
"""

import math
import os
import tempfile

import FreeCAD as App

_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("keeps check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def main():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    for case in (case_ai_sketch, case_ai_projected, case_ai_revolve, case_old_rules,
                 case_picked_area, case_reopened, case_redrawn_intersect, case_redrawn_cut,
                 case_other_body_areas):
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("keeps check done %d" % _count[0], flush=True)


_HOST = []


def call(tool, args=None):
    from fission180.ai import headless

    if not _HOST:
        _HOST.append(headless.HeadlessHost(allow_overwrite=True))
    answer = headless.call(tool, args or {}, _HOST[0])
    return answer["text"], bool(answer["is_error"])


def doc():
    return App.ActiveDocument


def body_volume(name="Body"):
    body = doc().getObject(name)
    return body.Shape.Volume if body is not None and not body.Shape.isNull() else 0.0


def failing():
    return [o.Name for o in doc().Objects if "Invalid" in o.State or "Error" in o.State]


def profile_subs(feature):
    link = feature.Profile
    subs = link[1] if link else []
    return [subs] if isinstance(subs, str) else list(subs)


def same(a, b, tol=1e-6):
    return abs(a - b) <= tol * max(1.0, abs(b))


def _unchanged(what, before, extra=""):
    got = body_volume()
    _print(same(got, before) and not failing(), "%s: the part is as it was (%.3f, was %.3f; failing %s) %s"
           % (what, got, before, failing(), extra))


# -- A ---------------------------------------------------------------------------------------------
def case_ai_sketch():
    call("new_design", {"name": "Plate"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 40, 20]}, {"circle": [10, 10, 4]}]})
    text, error = call("extrude", {"profile": "Sketch1", "distance": 5})
    _print(not error, "a plate with a hole: %s" % text[:120])
    feature = doc().getObject("Extrude1")
    _print(profile_subs(feature) in ([], [""]) and "Fission180WholeAreas" in feature.PropertiesList,
           "built, it still takes the whole sketch (the same faces, in the same order), its areas"
           " noted: %s" % profile_subs(feature))
    faces = len(doc().getObject("Body").Shape.Faces)
    before = body_volume()
    _print(same(before, 5 * (800 - 16 * math.pi)), "40 x 20 x 5 less the hole: %.3f" % before)
    call("add_to_sketch", {"sketch": "Sketch1", "curves": [{"line": [50, 0, 50, 30]}]})
    _unchanged("A line drawn beside it", before)
    subs = profile_subs(feature)
    _print(subs and all(x.startswith("InternalFace") for x in subs),
           "... from then on it takes the areas it covered, as the Extrude dialog does: %s" % subs)
    call("add_to_sketch", {"sketch": "Sketch1", "geometry": [{"circle": [70, 10, 5]}]})
    _unchanged("A circle drawn beside it (a new area nobody picked)", before)
    call("add_to_sketch", {"sketch": "Sketch1", "curves": [{"line": [30, -5, 30, 25]}]})
    solid = doc().getObject("Body").Shape
    _unchanged("A line across the plate", before,
               "(valid %s, %d faces)" % (solid.isValid(), len(solid.Faces)))
    _print(solid.isValid() and len(solid.Faces) == faces == 7,
           "... one clean solid, 7 faces as before: %d" % len(solid.Faces))
    call("add_to_sketch", {"sketch": "Sketch1", "curves": [{"line": [20, -5, 20, 25]}], "construction": True})
    _unchanged("A construction line across it", before)


def case_ai_projected():
    call("new_design", {"name": "Shaft"})
    call("create_sketch", {"plane": "XZ", "geometry": [
        {"polyline": [[0, 0], [10, 0], [10, 40], [7.5, 40], [7.5, 60], [0, 60]]}]})
    call("revolve", {"profile": "Sketch1", "axis": "Z"})
    call("create_sketch", {"plane": "YZ", "offset": 10, "geometry": [{"rect": [-2.5, 10, 2.5, 30]}]})
    text, error = call("extrude", {"profile": "Sketch2", "distance": 3.5, "operation": "cut", "flip": True})
    _print(not error, "a keyway cut: %s" % text[:120])
    before = body_volume()
    text, error = call("sketch_project", {"sketch": "Sketch2", "kind": "project", "edges": {"type": "line"}})
    _print(not error and "now fail" not in text, "the shaft's lines projected into the keyway's sketch: %s" % text[:200])
    _unchanged("A ... the keyway", before)
    text, error = call("sketch_project", {"sketch": "Sketch2", "kind": "project", "faces": {
        "type": "plane", "count": 1, "normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}}})
    _unchanged("A the shaft's end face projected too", before)


def case_ai_revolve():
    call("new_design", {"name": "Rings"})
    call("create_sketch", {"plane": "XZ", "geometry": [{"rect": [10, 0, 14, 5]}, {"rect": [20, 0, 24, 5]}]})
    text, error = call("revolve", {"profile": "Sketch1", "axis": "Z"})
    _print(not error, "two rings revolved: %s" % text[:120])
    feature = doc().getObject("Revolve1")
    subs = profile_subs(feature) if "Profile" in feature.PropertiesList else []
    before = body_volume()
    call("add_to_sketch", {"sketch": "Sketch1", "curves": [{"line": [12, -5, 12, 10]}]})
    call("add_to_sketch", {"sketch": "Sketch1", "geometry": [{"circle": [40, 20, 2]}]})
    _unchanged("A the revolve (areas %s), with a line across one ring and a circle beside" % subs, before)


# -- B ---------------------------------------------------------------------------------------------
def case_old_rules():
    from fission180.ai.ops.core import Builder

    App.newDocument("Old")
    builder = Builder(doc())
    builder.run({"op": "sketch", "id": "s1", "plane": "XY",
                 "geometry": [{"rect": [0, 0, 40, 20]}, {"circle": [10, 10, 4]}]})
    builder.run({"op": "extrude", "id": "e1", "profile": "s1", "distance": 5})
    doc().recompute()
    feature = builder.objects["e1"]
    _print(profile_subs(feature) in ([], [""]),
           "B a step list written before extrudes the whole sketch, as always: %s" % profile_subs(feature))


# -- C ---------------------------------------------------------------------------------------------
def _plates():
    from fission180 import extrude
    from fission180.ai.ops.core import Builder

    builder = Builder(doc())
    builder.run({"op": "sketch", "id": "s1", "plane": "XY",
                 "geometry": [{"rect": [0, 0, 40, 30]}, {"rect": [60, 0, 100, 30]}]})
    sketch = builder.objects["s1"]
    left = [sub for sub, face in extrude.regions(sketch) if face.isInside(App.Vector(10, 10, 0), 1e-6, True)]
    feature = extrude.make(builder.body, [(sketch, left[0])], {"distance": 10.0})
    doc().recompute()
    return builder, sketch, feature


def _line(sketch, x0, y0, x1, y1):
    import Part

    sketch.addGeometry(Part.LineSegment(App.Vector(x0, y0, 0), App.Vector(x1, y1, 0)))
    doc().recompute()


def case_picked_area():
    from fission180 import timeline_ops

    App.newDocument("Picked")
    _builder, sketch, feature = _plates()
    before = body_volume()
    _print(same(before, 12000.0), "C one plate of two extruded (the left one): %.1f" % before)
    _line(sketch, 80, -10, 80, 40)
    _unchanged("C a line across the other plate's area", before)
    _line(sketch, 20, -10, 20, 40)
    _unchanged("C a line across the picked area itself", before,
               "(was: only one piece kept; profile %s)" % profile_subs(feature))
    _print(len(profile_subs(feature)) == 2, "... the extrude takes both pieces: %s" % profile_subs(feature))
    # a curve around it deleted: the step fails, and says so in words
    left_side = [i for i, g in enumerate(sketch.Geometry)
                 if type(g).__name__ == "LineSegment" and abs(g.StartPoint.x) < 1e-9 and abs(g.EndPoint.x) < 1e-9]
    sketch.delGeometry(left_side[0])
    doc().recompute()
    status, why = timeline_ops.problem(feature)
    _print(status == "error" and "profile it was made from is gone" in why,
           "C a curve around the picked area deleted: the step fails, in words: %s / %s" % (status, why))


# -- D ---------------------------------------------------------------------------------------------
def case_reopened():
    folder = tempfile.mkdtemp(prefix="fission180-keeps-")
    call("new_design", {"name": "Kept"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 40, 20]}, {"circle": [10, 10, 4]}]})
    call("extrude", {"profile": "Sketch1", "distance": 5})
    before = body_volume()
    path = os.path.join(folder, "kept.FCStd")
    doc().saveAs(path)
    App.closeDocument(doc().Name)
    App.openDocument(path)
    doc().recompute()
    _unchanged("D opened again", before)
    sketch = doc().getObject("Sketch1")
    _line(sketch, 30, -5, 30, 25)
    _unchanged("D ... a line across it after opening", before)
    import Part

    sketch.addGeometry(Part.Circle(App.Vector(70, 10, 0), App.Vector(0, 0, 1), 5))
    doc().recompute()
    _unchanged("D ... and a circle beside it", before)
    App.closeDocument(doc().Name)
    # an old whole-sketch extrude (a step list without rules) builds the same after opening
    App.newDocument("OldKept")
    from fission180.ai.ops.core import Builder

    builder = Builder(doc())
    builder.run({"op": "sketch", "id": "s1", "plane": "XY",
                 "geometry": [{"rect": [0, 0, 40, 20]}, {"circle": [10, 10, 4]}]})
    builder.run({"op": "extrude", "id": "e1", "profile": "s1", "distance": 5})
    doc().recompute()
    old = body_volume()
    path = os.path.join(folder, "old.FCStd")
    doc().saveAs(path)
    App.closeDocument(doc().Name)
    App.openDocument(path)
    for obj in doc().Objects:
        obj.touch()
    doc().recompute()
    feature = [o for o in doc().Objects if o.Name.startswith("e1")][0]
    _print(same(body_volume(), old) and not failing() and profile_subs(feature) in ([], [""]),
           "D an old whole-sketch extrude opens and rebuilds the same (%.3f, was %.3f; profile %s)"
           % (body_volume(), old, profile_subs(feature)))


# -- E ---------------------------------------------------------------------------------------------
def _box(name="Body"):
    box = doc().getObject(name).Shape.BoundBox
    return tuple(round(v, 6) for v in (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax))


def _all_curves(sketch):
    return list(range(len(doc().getObject(sketch).Geometry)))


def case_redrawn_intersect():
    call("new_design", {"name": "Envelope"})
    call("create_sketch", {"plane": "XZ", "geometry": [{"rect": [0, 0, 40, 20]}]})
    call("extrude", {"profile": "Sketch1", "distance": 30, "operation": "new_body"})
    call("create_sketch", {"plane": "XY", "geometry": [{"polyline": [[5, 5], [35, 5], [35, 25], [5, 25]]}]})
    text, error = call("extrude", {"profile": "Sketch2", "distance": 50, "operation": "intersect",
                                   "direction": "symmetric"})
    _print(not error and same(body_volume(), 12000.0), "E an Intersect of a plan sketch: %s" % text[:100])
    call("sketch_delete", {"sketch": "Sketch2", "curves": _all_curves("Sketch2")})
    call("add_to_sketch", {"sketch": "Sketch2", "geometry": [
        {"polyline": [[10, 2], [30, 2], [30, 28], [10, 28]]}]})
    feature = doc().getObject("Extrude2")
    subs = [s for _o, sub in feature.Profiles for s in (sub or [""])]
    _print(subs == [""], "E ... its curves deleted and drawn anew: it keeps the whole sketch: %s" % subs)
    _print(not failing() and _box() == (10, 2, 0, 30, 28, 20) and same(body_volume(), 10400.0),
           "E ... and takes the new outline, in place: %s %.1f (failing %s)"
           % (_box(), body_volume(), failing()))


def case_redrawn_cut():
    call("new_design", {"name": "Cut"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 40, 20]}]})
    call("extrude", {"profile": "Sketch1", "distance": 10})
    call("create_sketch", {"plane": "XY", "offset": 10, "geometry": [{"rect": [5, 5, 15, 15]}]})
    text, error = call("extrude", {"profile": "Sketch2", "distance": 4, "operation": "cut", "flip": True})
    _print(not error and same(body_volume(), 8000.0 - 400.0), "E a pocket cut: %s" % text[:100])
    call("add_to_sketch", {"sketch": "Sketch2", "curves": [{"line": [30, 0, 30, 20]}]})
    feature = doc().getObject("Extrude2")
    _print(profile_subs(feature) not in ([], [""]) and same(body_volume(), 7600.0),
           "E ... a line drawn beside: it takes its area (%s)" % profile_subs(feature))
    rect = [i for i, g in enumerate(doc().getObject("Sketch2").Geometry) if abs(g.StartPoint.x - 30) > 1e-6]
    call("sketch_delete", {"sketch": "Sketch2", "curves": rect})
    call("add_to_sketch", {"sketch": "Sketch2", "geometry": [{"rect": [22, 5, 28, 15]}]})
    _print(not failing() and len(profile_subs(feature)) == 1,
           "E ... the pocket drawn again elsewhere: the cut takes what the whole sketch covers"
           " again (the line beside is open: its area): %s (failing %s)" % (profile_subs(feature), failing()))
    _print(same(body_volume(), 8000.0 - 240.0), "E ... and cuts the new pocket: %.1f" % body_volume())


def case_other_body_areas():
    call("new_design", {"name": "Pods"})
    call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 5, 5]}]})
    call("extrude", {"profile": "Sketch1", "distance": 5, "operation": "new_body"})
    call("create_sketch", {"plane": "XZ", "offset": -10, "geometry": [
        {"rect": [0, 0, 40, 20]}, {"rect": [50, 0, 60, 20]}]})
    call("extrude", {"profile": "Sketch2", "distance": 30, "operation": "new_body"})
    made = [o.Name for o in doc().Objects if o.TypeId == "PartDesign::Body"][1:]
    before = [_box(name) for name in made]
    call("add_to_sketch", {"sketch": "Sketch2", "curves": [{"line": [70, 0, 70, 30]}]})
    after = [_box(name) for name in made]
    _print(len(made) == 2 and after == before and not failing(),
           "E two areas of another body's XZ sketch: the new bodies stay where they were: %s (was %s)"
           % (after, before))
