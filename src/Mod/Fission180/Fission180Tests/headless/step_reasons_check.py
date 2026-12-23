# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the timeline says about a step that failed, or that does nothing any more, after an earlier step or a
size changed: each failure made by hand in real FreeCAD, with the words that name the cause and those that
say what to do (Fission180Tests/unit/test_step_reasons_freecad.py runs it). Until 2026-12-23 some said only
"This step could not be computed", some FreeCAD's own words, and three said nothing at all: a wall too
thick (the body was simply solid again), a cut that took the whole body away, a thread thicker than its rod.
Prints "step reasons BAD <what>" for each failed check and "step reasons done <n>" at the end."""

import traceback

import FreeCAD as App
import Part

from fission180 import timeline_ops
from Fission180Tests.headless import configurations_matrix_check as m

V = App.Vector
_count = [0]
SKETCH = "Sketcher::SketchObject"
TOP = {"type": "plane", "normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}
TOP_EDGES = {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4}
UPRIGHT = {"type": "line", "parallel": [0, 0, 1], "count": 4}
RIGHT = {"type": "plane", "normal": [1, 0, 0], "count": 1}


# -- small helpers --------------------------------------------------------------------------------
def check(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        print("step reasons BAD %s: %s" % (what, detail), flush=True)


def doc():
    return App.ActiveDocument


def newest():
    return [o for o in doc().Objects if o.isDerivedFrom("PartDesign::Feature")
            and not o.TypeId.endswith("Binder")][-1]  # fmt: skip


def bodies():
    return [o for o in doc().Objects if o.TypeId == "PartDesign::Body"]


def above(geometry, z, name):
    """A sketch z mm over the ground."""
    m.call("create_sketch", plane="XY", offset=z, geometry=geometry, name=name)
    return m.last(SKETCH)


def shift(sketch, x):
    doc().getObject(sketch).AttachmentOffset = App.Placement(V(x, 0, 0), App.Rotation())


def boss(size=(20, 10, 40, 30)):
    m.call("extrude", profile=above([{"rect": list(size)}], 20, "Boss Sketch"), distance=10, name="Boss")
    return newest().Name


def two_bodies():
    m.plate(40, 10)
    sketch = m.sketch([{"rect": [30, 0, 70, 40]}], "Tool Sketch")
    m.call("extrude", profile=sketch, distance=10, operation="new_body", name="Tool")
    return sketch


def combine(operation):
    target, tool = bodies()
    m.call("combine", target=target.Tip.Name, tools=[tool.Tip.Name], operation=operation)


# -- the failures: each returns (the step that must say it, words of the cause, words of the way out) ---------
def fillet_too_big():
    m.plate(60, 20)
    m.call("fillet", edges=UPRIGHT, radius=5)
    newest().Radius = 25
    return newest(), "too big", "smaller size"


def fillet_edge_gone():
    m.plate(60, 20)
    made = boss()
    m.call("fillet", edges=TOP_EDGES, radius=2)
    step = newest()
    timeline_ops.delete(doc(), [made])
    return step, "edges are gone", "pick them again"


def chamfer_after_thinner_plate():
    plate = m.plate(60, 20)
    m.call("chamfer", edges=TOP_EDGES, distance=8)
    doc().getObject(plate).Length = 5
    return newest(), "chamfer", "smaller size"


def wall_too_thick():
    m.plate(60, 20)
    m.call("shell", faces=TOP, thickness=2)
    newest().Value = 25
    return newest(), "too thick", "thinner wall"


def shell_face_gone():
    m.plate(60, 20)
    made = boss()
    m.call("shell", faces=TOP, thickness=2)
    step = newest()
    timeline_ops.delete(doc(), [made])
    return step, "face is gone", "pick it again"


def draft_too_steep():
    m.plate(60, 20)
    m.call("draft", plane="XY", faces=RIGHT, angle=5)
    newest().Angle = 88
    return newest(), "too steep", "smaller angle"


def hole_beside():
    m.plate()
    places = above([{"circle": [30, 20, 2]}], 10, "Places")
    m.call("hole", sketch=places, diameter=5, through_all=True)
    shift(places, 90)
    return newest(), "beside the part", "new place"


def hole_places_gone():
    m.plate()
    places = above([{"circle": [30, 20, 2]}], 10, "Places")
    m.call("hole", sketch=places, diameter=5, through_all=True)
    step = newest()
    timeline_ops.delete(doc(), [places])
    return step, "places is gone", "click its places"


def cut_beside():
    m.plate()
    outline = above([{"circle": [30, 20, 5]}], 10, "Cut Sketch")
    m.call("extrude", profile=outline, distance=100, direction="symmetric", operation="cut")
    shift(outline, 90)
    return newest(), "cuts nothing", "Edit it"


def cut_takes_all():
    m.plate()
    outline = above([{"rect": [20, 10, 40, 30]}], 10, "Cut Sketch")
    m.call("extrude", profile=outline, distance=100, direction="symmetric", operation="cut")
    sketch = doc().getObject(outline)
    sketch.deleteAllGeometry()
    corners = [V(-10, -10), V(100, -10), V(100, 100), V(-10, 100)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
    return newest(), "nothing is left", "smaller"


def extrude_open():
    m.plate()
    doc().getObject(m.last(SKETCH)).delGeometry(0)
    return newest(), "open curve", "pick the profiles"


def extrude_empty():
    m.plate()
    doc().getObject(m.last(SKETCH)).deleteAllGeometry()
    return newest(), "is empty", "Draw it again"


def extrude_nothing():
    m.plate()
    newest().Length = 0
    return newest(), "distance is 0", "give a distance"


def revolve_across_the_axis():
    ring = m.sketch([{"rect": [5, 0, 15, 20]}], "Ring Sketch")
    m.call("revolve", profile=ring, axis="Y", name="Ring")
    shift(ring, -10)
    return newest(), "both sides of the axis", "one side"


def sweep_path_empty():
    m.call("create_sketch", plane="XZ", geometry=[{"line": [0, 0, 0, 40]}], name="Path")
    path = m.last(SKETCH)
    section = m.sketch([{"circle": [0, 0, 5]}], "Section")
    m.call("sweep", profile=section, path=path, operation="new_body", name="Rod")
    doc().getObject(path).deleteAllGeometry()
    return newest(), "path is empty", "Draw it again"


def _loft():
    low = m.sketch([{"circle": [0, 0, 10]}], "Low")
    high = above([{"rect": [-5, -5, 5, 5]}], 30, "High")
    m.call("loft", profiles=[{"profile": low}, {"profile": high}], operation="new_body", name="Neck")
    return doc().getObject(high)


def loft_flat():
    _loft().AttachmentOffset = App.Placement()
    return newest(), "in the same place", "Move one"


def loft_section_empty():
    _loft().deleteAllGeometry()
    return newest(), "is empty", "draw it again"


def pattern_of_nothing():
    m.plate()
    m.call("hole", sketch=above([{"circle": [8, 8, 2]}], 10, "Places"), diameter=5, through_all=True)
    hole = newest().Name
    m.call("pattern", kind="rectangular", features=[hole], direction="X", count=3, spacing=15)
    step = newest()
    timeline_ops.delete(doc(), [hole])
    return step, "was deleted", "pick a feature again"


def combine_apart():
    tool = two_bodies()
    combine("intersect")
    shift(tool, 60)
    return doc().getObject("Combine"), "do not overlap", "Pick tool bodies"


def combine_covered():
    tool = two_bodies()
    combine("cut")
    shift(tool, -30)
    return doc().getObject("Combine"), "leave nothing", "other way round"


def split_beside():
    m.plate()
    m.call("construct_plane", type="offset", refs=["YZ"], offset=30, name="Cutter")
    plane = [o for o in doc().Objects if o.Label == "Cutter"][0]
    m.call("split_body", body=bodies()[0].Tip.Name, tools=[{"construct": plane.Name}])
    plane.AttachmentOffset = App.Placement(V(0, 0, 90), App.Rotation())
    return doc().getObject("SplitBody"), "does not cut", "crosses the body"


def thread_too_thick():
    rod = m.sketch([{"circle": [0, 0, 5]}], "Rod Sketch")
    m.call("extrude", profile=rod, distance=30, name="Rod")
    m.call("thread", faces={"type": "cylinder", "count": 1}, designation="M10x1.5", modeled=True)
    sketch = doc().getObject(rod)
    size = [i for i, c in enumerate(sketch.Constraints) if c.Type in ("Radius", "Diameter")][0]
    sketch.setDatum(size, App.Units.Quantity("2 mm"))
    return newest(), "thicker than the rod", "size that fits"


def thread_too_small():
    sleeve = m.sketch([{"circle": [0, 0, 24]}, {"circle": [0, 0, 16.5]}], "Sleeve Sketch")
    m.call("extrude", profile=sleeve, distance=20, name="Sleeve")
    m.call("thread", faces={"type": "cylinder", "radius": 16.5, "count": 1}, modeled=True)
    said = timeline_ops.problem(newest())  # (M33 in a bore of 33 mm, as it is offered)
    check(said[0] in ("", "ok"), "a thread of the hole's own size is no misfit", said)
    sketch = doc().getObject(sleeve)
    inner = [i for i, c in enumerate(sketch.Constraints) if c.Type in ("Radius", "Diameter") and c.Value in (16.5, 33.0)][0]
    sketch.setDatum(inner, App.Units.Quantity("%s mm" % (20 if sketch.Constraints[inner].Type == "Radius" else 40)))
    return newest(), "smaller than the hole", "size that fits"


FAILURES = (
    fillet_too_big, fillet_edge_gone, chamfer_after_thinner_plate, wall_too_thick, shell_face_gone,
    draft_too_steep, hole_beside, hole_places_gone, cut_beside, cut_takes_all, extrude_open, extrude_empty,
    extrude_nothing, revolve_across_the_axis, sweep_path_empty, loft_flat, loft_section_empty,
    pattern_of_nothing, combine_apart, combine_covered, split_beside, thread_too_thick,
    thread_too_small,
)  # fmt: skip


def healthy():
    """Steps that are as they should be say nothing."""
    m.new("Healthy")
    m.plate(60, 20)
    m.call("shell", faces=TOP, thickness=2)
    rod = m.sketch([{"circle": [100, 0, 5]}], "Rod Sketch")
    m.call("extrude", profile=rod, distance=30, operation="new_body", name="Rod")
    m.call("thread", faces={"type": "cylinder", "radius": 5, "count": 1}, designation="M10x1.5", modeled=True)
    doc().recompute()
    for step in doc().Objects:
        if step.isDerivedFrom("PartDesign::Feature"):
            said = timeline_ops.problem(step)
            check(said == ("", ""), "%s is fine" % step.Label, said)


def main():
    for failure in FAILURES:
        name = failure.__name__
        try:
            m.new(name)
            step, cause, way_out = failure()
            doc().recompute()
            kind, said = timeline_ops.problem(step)
            check(kind in ("error", "warning"), "%s is marked" % name, (kind, said))
            check(cause in said, "%s says why" % name, said)
            check(way_out in said, "%s says what to do" % name, said)
        except Exception:
            check(False, name, traceback.format_exc()[-600:].replace("\n", " / "))
    try:
        healthy()
    except Exception:
        check(False, "healthy", traceback.format_exc()[-600:].replace("\n", " / "))
    print("step reasons done %d" % _count[0], flush=True)


if __name__ == "__main__":
    main()
