# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where an AI's sketches and solids can start, how far Undo goes back without a window, and
that reading a design changes nothing (2026-12-22), through the same tools an AI app calls.

curves      create_curve_sketch on a face, a construction plane (by id and by its shown name)
            and a face in a plane's axes; it follows them; refused when two places are given
starts      primitive above and below its plane on the three origin planes, on a face and on a
            construction plane; changed later; a parameter drives it; saved and opened again
undo        thirty changes in a run and one undo; what is said when Undo keeps fewer
reading     get_design and get_sketch of an opened design leave nothing to build again; an
            undo puts the shapes back without building them again; what it leaves is right
shell       a shell is worked out once for a change, not three times
said        an answer says each fact once: a body's size, where a sketch lies, a step's edges
once        a change to one body has only that one looked at again for the answer
"""

import json
import os
import tempfile

import FreeCAD as App

_count = [0]
_HOST = []


def check(ok, what):
    _count[0] += 1
    print("ai places check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def call(tool, args=None):
    from fission180.ai import headless

    if not _HOST:
        _HOST.append(headless.HeadlessHost())
    answer = headless.call(tool, args or {}, _HOST[0])
    return answer["text"], bool(answer["is_error"])


def do(tool, args=None):
    text, error = call(tool, args)
    if error:
        check(False, "%s works: %s" % (tool, text[:300].replace("\n", " ")))
    return text


def steps(*rows):
    """run_steps of (tool, args) rows."""
    return do("run_steps", {"steps": [{"tool": t, "args": a} for t, a in rows]})


def obj(name):
    found = App.ActiveDocument.getObject(name)
    return found if found is not None else App.ActiveDocument.getObjectsByLabel(name)[0]


def tip(name):
    """The id of the last step of the body called `name`."""
    return obj(name).Tip.Name


def box(name=None):
    """(xmin, ymin, zmin, xmax, ymax, zmax) of a step, or of the design's bodies together."""
    if name:
        shape = obj(name).Shape
        shape = shape.copy()
    else:
        import Part

        found = [o.Shape for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Body"]
        shape = Part.Compound([s for s in found if not s.isNull() and s.Solids])
    b = shape.BoundBox
    return tuple(round(v, 4) + 0.0 for v in (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax))


def volume():
    found = [o.Shape for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Body"]
    return sum(s.Volume for s in found if not s.isNull() and s.Solids)


def same(got, want, what):
    ok = len(got) == len(want) and all(abs(a - b) < 1e-3 for a, b in zip(got, want))
    check(ok, "%s: %s" % (what, got if ok else "%s, not %s" % (got, want)))


BLOCK = {"kind": "box", "length": 40, "width": 30, "height": 10, "name": "Block"}
TOP = {"normal": [0, 0, 1], "at": "top", "count": 1}


def curves():
    do("new_design", {"name": "Curves"})
    steps(
        ("primitive", BLOCK),
        ("construct_plane", {"kind": "offset", "refs": [{"plane": "XY"}], "distance": 25}),
    )
    line = [{"line": [0, 0, 10, 0]}, {"point": [5, 5]}]
    do("create_curve_sketch", {"face": TOP, "curves": line, "name": "OnTop"})
    check(abs(obj("OnTop").Placement.Base.z - 10) < 1e-6, "a curve sketch on a face lies on it")
    plane = [o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Plane"][0]
    do("create_curve_sketch", {"on": plane.Name, "curves": line, "name": "OnPlane"})
    check(abs(obj("OnPlane").Placement.Base.z - 25) < 1e-6, "... on a construction plane, by id")
    plane.Label = "Halfway"
    do("create_curve_sketch", {"plane": "Halfway", "curves": line, "name": "Named"})
    check(abs(obj("Named").Placement.Base.z - 25) < 1e-6, "... and by the name it is shown with")
    text, error = call("create_curve_sketch", {"plane": "XY", "on": plane.Name, "curves": line})
    check(error and "either plane" in text, "two places are refused: %s" % text[:120])
    text, error = call("create_curve_sketch", {"on": "Nowhere", "curves": line})
    check(error and "Nowhere" in text, "a plane there is not: %s" % text[:120])
    both = {"plane": "XY", "offset": 10, "face": TOP, "curves": [{"line": [3, 4, 9, 4]}]}
    do("create_curve_sketch", dict(both, name="Axes"))
    start = obj("Axes").Shape.Vertexes[0].Point
    check((start - App.Vector(3, 4, 10)).Length < 1e-6, "a face in the plane's axes: %s" % start)
    do("edit_step", {"step": tip("Block"), "set": {"height": 14}})
    check(abs(obj("OnTop").Placement.Base.z - 14) < 1e-6, "the sketch follows its face")
    do("undo")
    check(abs(obj("OnTop").Placement.Base.z - 10) < 1e-6, "... and undo takes it back")
    # what it is for: a sweep along a path that starts on the face
    ring = {"plane": "XY", "offset": 10, "geometry": [{"circle": [20, 15, 2]}], "name": "Ring"}
    path = [{"line": [20, 10, 20, 30]}]
    before = volume()
    do("create_sketch", ring)
    do("construct_plane", {"kind": "offset", "refs": [{"plane": "XZ"}], "distance": 15})
    middle = [o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Plane"][-1].Name
    do("create_curve_sketch", {"on": middle, "curves": path, "name": "Path"})
    do(
        "sweep",
        {"profile": "Ring", "path": {"sketch": "Path", "at": [20, 10]}, "operation": "join"},
    )
    grown = volume() - before
    check(abs(grown - 3.14159265 * 4 * 20) < 0.5, "a sweep along it: %.2f mm3 more" % grown)


def starts():
    do("new_design", {"name": "Starts"})
    size = {"kind": "box", "length": 10, "width": 20, "height": 5, "operation": "new_body"}
    want = {
        "XY": (0, 0, 30, 10, 20, 35),
        "XZ": (0, 30, 0, 10, 35, 20),  # (a plus on XZ goes to +Y, as in the dialogs)
        "YZ": (30, 0, 0, 35, 10, 20),
    }
    for plane, there in want.items():
        do("primitive", dict(size, plane=plane, offset=30, name="On" + plane))
        same(box("On" + plane), there, "a box 30 mm above %s" % plane)
    do("primitive", dict(size, plane="XZ", offset=-8, height=-5, name="Behind"))
    same(box("Behind"), (0, -13, 0, 10, -8, 20), "a box below XZ, going down")
    do("new_design", {"name": "Starts2"})
    steps(
        ("set_parameter", {"name": "lift", "value": "12 mm"}),
        ("primitive", BLOCK),
        ("construct_plane", {"kind": "offset", "refs": [{"plane": "XY"}], "distance": 25}),
    )
    plane = [o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Plane"][0]
    rod = {"kind": "cylinder", "x": 5, "y": 5, "diameter": 4, "height": 6, "operation": "new_body"}
    do("primitive", dict(rod, plane={"face": TOP}, offset=3, name="Over"))
    same(box("Over")[2:3], (13,), "a cylinder 3 mm above a face")
    do("primitive", dict(rod, plane={"construct": plane.Name}, name="Rod"))
    same(box("Rod"), (3, 3, 25, 7, 7, 31), "a cylinder on a construction plane")
    plane.Label = "Halfway"
    ball = {"kind": "sphere", "x": 20, "y": 15, "diameter": 8, "operation": "new_body"}
    do("primitive", dict(ball, plane="Halfway", offset=2, name="Ball"))
    same(box("Ball"), (16, 11, 23, 24, 19, 31), "a sphere 2 mm above it, by its shown name")
    # a parameter drives it, and it can be changed later
    do("primitive", dict(size, x=60, offset="lift", name="Tied"))
    same(box("Tied")[2::3], (12, 17), "a box that starts at the parameter lift")
    do("set_parameter", {"name": "lift", "value": "20 mm"})
    same(box("Tied")[2::3], (20, 25), "... follows it")
    do("primitive", dict(size, x=80, plane="XZ", offset="lift", height="-lift / 2", name="Down"))
    same(box("Down")[1::3], (10, 20), "a box on XZ that starts at lift and goes back half of it")
    do("set_parameter", {"name": "lift", "value": "8 mm"})
    same(box("Down")[1::3], (4, 8), "... follows it, corner and all")
    text = do("edit_step", {"step": tip("Tied"), "set": {"offset": 40}})
    same(box("Tied")[2::3], (40, 45), "edit_step changes it: %s" % text[:60])
    do("set_parameter", {"name": "lift", "value": "9 mm"})
    same(box("Tied")[2::3], (40, 45), "... and the number typed over the parameter stays")
    do("undo"), do("undo")
    same(box("Tied")[2::3], (8, 13), "undo gives the parameter back")
    path = os.path.join(tempfile.mkdtemp(), "starts.FCStd")
    do("save", {"path": path})
    before = (box(), round(volume(), 4))
    do("close_design", {"discard_changes": True})
    do("open_design", {"path": path})
    do("set_parameter", {"name": "lift", "value": "10 mm"})
    same(box("Tied")[2::3], (10, 15), "saved and opened again it still follows")
    do("undo")
    check((box(), round(volume(), 4)) == before, "... and the design is as it was saved")
    do("edit_step", {"step": tip("Rod"), "set": {"diameter": 6}})
    same(box("Rod"), (2, 2, 25, 8, 8, 31), "a step on a construction plane is changed")
    text, error = call("primitive", dict(ball, plane={"construct": "Nowhere"}))
    check(error and "Nowhere" in text, "a plane there is not: %s" % text[:120])


def undo():
    from fission180 import undo_depth

    do("new_design", {"name": "Undo"})
    doc = App.ActiveDocument
    check(undo_depth.of(doc) == undo_depth.STEPS == 100, "Undo keeps %d steps" % undo_depth.of(doc))
    small = {"kind": "box", "length": 1, "width": 1, "height": 1, "operation": "new_body"}
    rows = [("primitive", dict(small, x=3 * i, name="B%d" % i)) for i in range(30)]
    text = steps(*rows)
    check("does not reach" not in text, "a run of 30 changes: nothing is out of reach")
    text = do("undo")
    check("(30 steps)" in text and not len(box()) == 0, "one undo takes all 30: %s" % text[:80])
    check(abs(volume()) < 1e-9, "... and nothing is left")
    check(undo_depth.give(doc, 20), "a design that keeps 20, as FreeCAD's own")
    text = steps(*rows[:23])
    check("the first 3 changes" in text and "the last 20" in text, "what Undo cannot reach is said")


def _rebuilt(fn):
    """The names of the steps that were computed while fn() ran."""
    seen = []

    class Watch:
        def slotRecomputedObject(self, one):
            seen.append(one.Name)

    watch = Watch()
    App.addDocumentObserver(watch)
    try:
        fn()
    finally:
        App.removeDocumentObserver(watch)
    return seen


def reading():
    do("new_design", {"name": "Reading"})
    case = {"kind": "box", "length": 60, "width": 40, "height": 20}
    points = [{"point": [10, 10]}, {"point": [50, 30]}]
    steps(
        ("primitive", case),
        ("shell", {"faces": TOP, "thickness": 2}),
        ("create_curve_sketch", {"plane": "XY", "offset": 2, "curves": points, "name": "Spots"}),
        ("hole", {"sketch": "Spots", "diameter": 4, "through_all": True, "name": "Holes"}),
    )
    path = os.path.join(tempfile.mkdtemp(), "reading.FCStd")
    do("save", {"path": path})
    do("close_design", {"discard_changes": True})
    do("open_design", {"path": path})
    doc = App.ActiveDocument
    seen = _rebuilt(lambda: (do("get_design"), do("get_sketch", {"sketch": "Spots"})))
    touched = [o.Name for o in doc.Objects if "Touched" in o.State]
    check(not seen and not touched, "reading a design builds nothing: %s %s" % (seen, touched))
    text = do("get_sketch", {"sketch": "Spots"})
    check(json.loads(text[text.index("{") :])["closed_areas"] == [], "points close no area")
    before = (box(), round(volume(), 4))
    do("edit_step", {"step": "Primitive1", "set": {"height": 26}})
    do("edit_step", {"step": "Shell1", "set": {"thickness": 3}})
    seen = _rebuilt(lambda: (do("undo"), do("undo")))
    check(not seen, "undo puts the shapes back, nothing is built again: %s" % seen)
    check((box(), round(volume(), 4)) == before, "... the design is as it was")
    for one in doc.Objects:  # (what a full build of the restored values gives)
        one.touch()
    doc.recompute()
    check((box(), round(volume(), 4)) == before, "... and as a full build makes it")
    do("redo")
    same(box()[5:], (26,), "redo gives the change back")


def shell():
    from fission180 import shelling

    do("new_design", {"name": "Shell"})
    case = {"kind": "box", "length": 60, "width": 40, "height": 20}
    walls = {"body": True, "thickness": 2}  # (closed: Fission 180's own shell step)
    steps(("primitive", case), ("shell", walls))
    built, real = [], shelling._walls

    def counted(*args, **kwargs):
        built.append(1)
        return real(*args, **kwargs)

    shelling._walls = counted
    try:
        do("edit_step", {"step": "Shell1", "set": {"thickness": 3}})
        check(len(built) <= 1, "a shell is worked out once for a change (%d)" % len(built))
        check(abs(volume() - (48000 - 54 * 34 * 14)) < 1e-3, "... with its new walls")
        do("edit_step", {"step": "Primitive1", "set": {"height": 26}})
        check(abs(volume() - (62400 - 54 * 34 * 20)) < 1e-3, "... and again when the part changes")
    finally:
        shelling._walls = real


def said():
    do("new_design", {"name": "Said"})
    plate = {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40]}]}
    do("create_sketch", plate)
    text = do("extrude", {"profile": "Sketch1", "distance": 10, "operation": "new_body"})
    check(
        "60 x 40 x 10 mm" in text and "It adds" not in text, "a body's size is said once: %s" % text
    )
    text = do("create_sketch", {"face": TOP, "geometry": [{"circle": [15, 20, 5]}]})
    check(
        "The body's size and place are as before." in text and "mm3" not in text,
        "... not with a sketch: %s" % text,
    )
    check("Its x, y are the body's" in text, "a face's sketch says how it lies")
    text = do("extrude", {"profile": "Sketch2", "distance": 8, "operation": "join"})
    check("It adds x 10 to 20, y 15 to 25, z 10 to 18." in text, "what a second one adds is said")
    text = do("chamfer", {"edges": {"at": "top", "type": "circle"}, "distance": 1})
    check(text.count("1 edge") == 1 and "z 18" in text, "a chamfer's edges once: %s" % text)
    text = do("edit_step", {"step": "Chamfer1", "set": {"distance": 2}})
    check(
        "1 edge, 2 mm, at x 10 to 20, y 15 to 25, z 18" in text, "... and where, after an edit: %s" % text
    )
    far = {"kind": "box", "x": 100, "length": 5, "width": 5, "height": 5, "operation": "new_body"}
    do("primitive", far)
    text = do("undo")
    check(
        "as before" not in text and "mm3" in text, "a body that went is no 'as before': %s" % text
    )


def once():
    """What each answer looks up of the bodies and the steps' values is kept until a change reaches it."""
    from fission180 import doc_epoch
    from fission180.ai import change_notes
    from fission180.ai.actions import timeline_actions

    doc_epoch.install()
    do("new_design", {"name": "Once"})
    for k in range(4):
        block = {"kind": "box", "x": 40 * k, "length": 20, "width": 20, "height": 10}
        do("primitive", dict(block, operation="new_body", name="Block%d" % k))
        do("create_sketch", {"plane": "XY", "geometry": [{"circle": [40 * k, 0, 3]}]})
        do("extrude", {"profile": "Sketch%d" % (k + 1), "distance": 4, "operation": "cut", "name": "Pocket%d" % k})
    doc = App.ActiveDocument
    blocks = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
    read, values = [], []
    was, were = change_notes._tools_at, timeline_actions._read_values
    change_notes._tools_at = lambda body: read.append(body.Name) or was(body)
    timeline_actions._read_values = lambda one: values.append(1) or were(one)

    def told(what, bodies, times, tool, args=None):
        del read[:], values[:]
        text = do(tool, args)
        check(len(set(read)) == len(read) == bodies, "%s: %d bodies looked at %s" % (what, bodies, read))
        check(len(values) <= times, "%s: the values read %d times, at most %d" % (what, len(values), times))
        right = [change_notes.tools_at(b) == was(b) for b in blocks] + [timeline_actions._values_of(doc) == were(doc)]
        check(all(right), "%s: what is kept is what there is %s" % (what, right))
        return text

    try:
        do("rename", {"target": blocks[0].Name, "name": "First"})
        told("a step read", 0, 1, "get_step", {"step": "Pocket1"})
        told("the timeline", 0, 0, "get_timeline")
        text = told("one cut deeper", 1, 2, "edit_step", {"step": "Pocket2", "set": {"distance": 6}})
        check("mm3" in text, "... and that is said: %s" % text)
        told("undone", 1, 2, "undo")
        told("a block moved", 1, 2, "move_copy", {"bodies": [blocks[3].Name], "dy": 30, "copy": False})
        told("a step switched off", 1, 2, "suppress_step", {"steps": ["Pocket0"]})
        told("... and on", 1, 2, "suppress_step", {"steps": ["Pocket0"], "suppress": False})
    finally:
        change_notes._tools_at, timeline_actions._read_values = was, were


CASES = (curves, starts, undo, reading, shell, said, once)


def main():
    for case in CASES:
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            check(False, "%s raised %s" % (case.__name__, exc))
    print("ai places check done %d" % _count[0], flush=True)
