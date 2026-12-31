# SPDX-License-Identifier: LGPL-2.1-or-later
"""Solid parts made by an AI from a drawing, a picture, a sentence, an STL or a STEP file, and
then changed (ai-solid, 2026-12-22): what gave a wrong part and said "Done". In real FreeCAD
without a window; run by Fission180Tests/unit/test_ai_solid_freecad.py. Prints "ai solid check
BAD <what>" for every failed check and "ai solid check done <n>" at the end. Volumes are worked
out by hand.

first edit  a saved design opened and edited as the first thing of a session: most steps were
            not registered yet, every edit failed
holes       "make the holes fit M5": size "M5" alone was ignored, the hole stayed M6
patterns    distance is the whole row (extent) unless spacing is asked for: the copies ran into
            each other and nobody said so
selectors   on_faces and not_on_faces together (the edges round a face but not its holes')
cuts        a cut of a fixed length that no longer comes out once the wall is thicker
sketches    a dimension that moves something else of a free sketch
joins       a boss whose wall lies 4e-6 mm off the round end under it: the whole body was gone
meshes      an STL's reference has true round faces, its plan rebuilds it exactly
compare     a chamfered bore was "a rounded edge, radius about 13"; the same solid with other
            faces was never done; the base of a part with one odd face
pictures    render of the hidden reference, and cut open
plans       "make this part from the drawing" planned a drawing
"""

import json
import math
import os
import re
import tempfile

import FreeCAD as App
import Part

_count = [0]
_HOST = []


def _print(ok, what):
    _count[0] += 1
    print("ai solid check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def call(tool, args=None):
    from fission180.ai import headless

    if not _HOST:
        _HOST.append(headless.HeadlessHost())
    answer = headless.call(tool, args or {}, _HOST[0])
    return answer["text"], bool(answer["is_error"])


def do(tool, args=None):
    text, error = call(tool, args)
    _print(not error, "%s works: %s" % (tool, text[:200].replace("\n", " ")))
    return text


def data(tool, args=None):
    text, _error = call(tool, args)
    try:
        return json.loads(text[text.index("{") :])
    except ValueError:
        return {}


def volume():
    """The active body's volume (the only solid of the cases that ask)."""
    found = [o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Body"]
    found = [o for o in found if not o.Shape.isNull() and o.Shape.Solids]
    return found[-1].Shape.Volume if found else -1.0


def near(want, what, slack=0.01):
    got = volume()
    _print(abs(got - want) <= slack, "%s: %.3f mm3, by hand %.3f" % (what, got, want))


def plate(x, y, z, extra=()):
    do("new_design", {"name": "Plate"})
    do(
        "create_sketch",
        {
            "plane": "XY",
            "name": "Outline",
            "geometry": [{"rect": [0, 0, x, y], "name": "base"}, *extra],
        },
    )
    do("extrude", {"profile": "Outline", "distance": z, "name": "Plate"})


def main():
    os.environ.pop("FISSION180_AI_NAMES", None)  # (every sketch must be named, as for an AI app)
    only = os.environ.get("AI_SOLID_CASE", "")
    for case in (
        case_first_edit,
        case_holes,
        case_patterns,
        case_selectors,
        case_faces,
        case_cuts_left_alone,
        case_cuts,
        case_harder,
        case_habits,
        case_front,
        case_plan_on_sides,
        case_sketches,
        case_outlines,
        case_open_again,
        case_one_change,
        case_left_behind,
        case_other_peoples_designs,
        case_red_steps,
        case_keep_through,
        case_stayed_near,
        case_driven,
        case_joins,
        case_meshes,
        case_compare,
        case_pictures,
        case_plans,
        case_curve_picks,
        case_thread_rows,
        case_ring_corners,
        case_check_print,
        case_bevel,
        case_bridges,
        case_same_name,
        case_plane_offset,
        case_end_of_a_run,
        case_gears_mesh,
    ):
        if only and only not in case.__name__:
            continue
        try:
            case()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("ai solid check done %d" % _count[0], flush=True)


def case_first_edit():
    """(first of all: nothing of the AI's step code is loaded yet)"""
    doc = App.newDocument("Saved")
    body = doc.addObject("PartDesign::Body", "Body")
    box = doc.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(box)
    box.Length, box.Width, box.Height = 20, 20, 10
    doc.recompute()
    fillet = doc.addObject("PartDesign::Fillet", "Fillet")
    body.addObject(fillet)
    edge = [
        "Edge%d" % i
        for i, e in enumerate(box.Shape.Edges, 1)
        if e.BoundBox.XMax < 1e-6 and e.BoundBox.YMax < 1e-6
    ]
    fillet.Base = (box, edge)
    fillet.Radius = 2
    doc.recompute()
    path = os.path.join(tempfile.mkdtemp(), "saved.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    do("open_design", {"path": path})
    do("edit_step", {"step": "Fillet", "set": {"radius": 4}})
    near(4000 - (1 - math.pi / 4) * 16 * 10, "one 4 mm round on a 10 high corner")


def _hole(diameter, depth=10.0):
    return math.pi / 4 * diameter**2 * depth


def case_holes():
    plate(40, 40, 10)
    do(
        "create_sketch",
        {"plane": "XY", "offset": 10, "name": "Centre", "geometry": [{"circle": [20, 20, 1]}]},
    )
    do("hole", {"sketch": "Centre", "diameter": 6, "through_all": True})
    near(16000 - _hole(6), "a 6 mm hole")
    # ISO 273: M5 close 5.3, normal 5.5, loose 5.8
    text = do("edit_step", {"step": "Hole1", "set": {"tap_type": "clearance", "size": "M5"}})
    near(16000 - _hole(5.5), "make the hole fit M5")
    _print("M5" in text and "5.5 mm across" in text, "the answer says the size it got: %s" % text)
    do("edit_step", {"step": "Hole1", "set": {"size": "4"}})  # ISO 273: M4 normal 4.5
    near(16000 - _hole(4.5), "then M4, by its number")
    text = do("edit_step", {"step": "Hole1", "set": {"tap_type": "tapped", "designation": "M5"}})
    _print("drilled 4.2 mm" in text, "tapped M5: drilled 4.2 (5 - 0.8): %s" % text)
    text, error = call("edit_step", {"step": "Hole1", "set": {"diameter": 9}})
    _print(error and "comes from that size" in text, "a tapped hole's diameter: %s" % text)
    do("edit_step", {"step": "Hole1", "set": {"tap_type": "simple", "diameter": 7}})
    near(16000 - _hole(7), "a plain 7 mm hole again")
    text, error = call("edit_step", {"step": "Hole1", "set": {"size": "M5"}})
    _print(error and "tap_type clearance" in text, "a size on a plain hole: %s" % text)
    text, error = call(
        "edit_step", {"step": "Hole1", "set": {"tap_type": "clearance", "size": "banana"}}
    )
    _print(error and "unknown size" in text, "a size there is not: %s" % text)
    near(16000 - _hole(7), "and nothing was changed")


def case_patterns():
    plate(60, 20, 5)
    do("create_sketch", {"plane": "XY", "name": "Slot", "geometry": [{"rect": [2, 5, 4, 15]}]})
    do("extrude", {"profile": "Slot", "through_all": True, "operation": "cut"})
    row = {"features": ["Extrude2"], "direction": "X", "quantity": 6, "distance": 5.5}
    text = do("rectangular_pattern", row)
    _print("1.1 mm apart" in text and "overlap" in text, "6 slots in 5.5 mm: %s" % text)
    near(6000 - (2 + 5 * 1.1) * 10 * 5, "one opening 7.5 long")
    text = do("edit_step", {"step": "Pattern1", "set": {"distribution": "spacing"}})
    _print("5.5 mm apart" in text and "overlap" not in text, "5.5 mm between them: %s" % text)
    near(6000 - 6 * 2 * 10 * 5, "six slots")


def case_selectors():
    plate(40, 30, 10, [{"circle": [20, 15, 5]}])
    rim = {
        "on_faces": {"normal": [0, 0, 1], "count": 1},
        "not_on_faces": {"type": "cylinder", "count": 1},
        "count": 4,
    }
    do("chamfer", {"edges": rim, "distance": 1})
    # each side 0.5 x its length, less what neighbours share at the 4 corners (1/3 each)
    near((1200 - 25 * math.pi) * 10 - (0.5 * 140 - 4 / 3), "the outside bevelled, not the hole")


def case_faces():
    """Holes sketched on the tops of two posts follow them when the posts grow."""
    plate(40, 20, 5)
    posts = [{"circle": [10, 10, 4]}, {"circle": [30, 10, 4]}]
    up = {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}}
    on_top = {"face": dict(up, count=1), "plane": "XY", "offset": 5, "name": "Posts"}
    do("create_sketch", dict(on_top, geometry=posts))
    do("extrude", {"profile": "Posts", "distance": 10})
    tops = {"face": dict(up, count=2), "plane": "XY", "offset": 15, "name": "Screws"}
    screws = [{"circle": [10, 10, 1]}, {"circle": [30, 10, 1]}]
    text = do("create_sketch", dict(tops, geometry=screws))
    _print("does not follow" not in text, "it follows the post tops: %s" % text)
    do("hole", {"sketch": "Screws", "diameter": 3, "depth": 8})
    do("edit_step", {"step": "Extrude2", "set": {"distance": 12}})
    near(4000 + 2 * math.pi * (16 * 12 - 2.25 * 8), "longer posts, the holes 8 deep from the top")
    text = do("create_sketch", dict(tops, offset=9, name="Elsewhere", geometry=screws))
    _print("does not follow" in text, "a face not in that plane is said: %s" % text)


def ends_measured(call_it):
    """(what `call_it` says, how many ends of cuts were measured for it)"""
    from fission180.ai import change_notes

    was, count = change_notes.End._count, []
    change_notes.End._count = lambda end: count.append(1) or was(end)
    try:
        return call_it(), len(count)
    finally:
        change_notes.End._count = was


def case_cuts_left_alone():
    """Only the cuts that a change made others are measured, those of the other bodies never are."""
    from fission180.ai import change_notes

    do("new_design", {"name": "Two"})
    for name, x in (("One", 0), ("Other", 100)):
        do("create_sketch", {"plane": "XY", "name": name + "Lines", "geometry": [{"rect": [x, 0, x + 40, 30]}]})
        made = {"profile": name + "Lines", "distance": 8, "name": name, "operation": "new_body"}
        do("extrude", made)
        do("create_sketch", {"plane": "XY", "name": name + "Round", "geometry": [{"circle": [x + 20, 15, 5]}]})
        do("extrude", {"profile": name + "Round", "distance": 8, "operation": "cut", "name": name + "Cut"})
    change_notes._ENDS.clear()  # (as right after opening the design)
    text, count = ends_measured(lambda: do("rename", {"target": "Extrude1", "name": "First"}))
    _print(count == 0, "a new name measures no cut: %d" % count)
    text, count = ends_measured(lambda: do("edit_step", {"step": "Extrude1", "set": {"distance": 7}}))
    _print(count == 2 and "went through" not in text, "one cut, then and now: %d, %s" % (count, text))
    text, count = ends_measured(lambda: do("edit_step", {"step": "Extrude1", "set": {"distance": 9}}))
    _print(count == 1 and "went through the part and now stops" in text, "how it was is known: %d, %s" % (count, text))
    text, count = ends_measured(lambda: do("edit_step", {"step": "Extrude3", "set": {"distance": 9}}))
    _print(count == 2 and "went through the part and now stops" in text, "the other one: %d, %s" % (count, text))


def case_cuts():
    do("new_design", {"name": "Wall"})
    do("set_parameter", {"name": "thick", "value": 7})
    do("create_sketch", {"plane": "XY", "name": "Outline", "geometry": [{"rect": [0, 0, 40, 30]}]})
    do("extrude", {"profile": "Outline", "distance": "thick", "name": "Wall"})
    do("create_sketch", {"plane": "XY", "name": "Opening", "geometry": [{"circle": [20, 15, 5]}]})
    do("extrude", {"profile": "Opening", "distance": 8, "operation": "cut"})
    text = do("set_parameter", {"name": "thick", "value": 7.5})
    _print("went through" not in text, "still through at 7.5: %s" % text)
    text = do("set_parameter", {"name": "thick", "value": 9})
    _print("went through the part and now stop" in text, "blind at 9: %s" % text)
    near(40 * 30 * 9 - 25 * math.pi * 8, "a 1 mm floor is left")
    text = do("edit_step", {"step": "Extrude2", "set": {"through_all": True}})
    near((40 * 30 - 25 * math.pi) * 9, "through again")
    _print("went through" not in text, "and nothing to say: %s" % text)


def case_harder():
    """What five harder parts from drawings ran into (a compound angle, a dial with text and
    slots on an arc, a fork)."""
    # a selector's own filters count beside any_of (they were left out without a word)
    plate(40, 30, 10, [])
    said = data("query_geometry", {"element": "edges", "select": {
        "parallel": [0, 0, 1], "any_of": [{"at": {"axis": "x", "value": "min"}}]}})  # fmt: skip
    found = said.get("edges") or said.get("items") or []
    _print(
        said.get("count", len(found)) == 2,
        "2 upright edges at the left, not 4: %s" % said.get("count"),
    )

    # a top that leans two ways: a plane at an angle through a sketch line, extrude to it
    do("new_design", {"name": "Wedge"})
    lean = {"line": [0, 30, 60, 30 - 60 * math.tan(math.radians(7))]}
    do("create_sketch", {"plane": "XZ", "offset": 20, "name": "Lean", "geometry": [lean]})
    plane = {"preset": "PlaneAtAngle", "refs": [{"sketch": "Lean", "curve": 0}], "angle": 82}
    text = do("construct_plane", plane)
    _print("facing (0.1207, -0.1392, 0.9829)" in text, "which way it leans is said: %s" % text)
    do("create_sketch", {"plane": "XY", "name": "Block", "geometry": [{"rect": [0, 0, 60, 40]}]})
    do("extrude", {"profile": "Block", "to": {"construct": "Plane"}, "name": "Wedge"})
    near(60 * 40 * (30 - 30 * math.tan(math.radians(7))), "the leaning block", 0.05)
    at = {"preset": "PlaneThreePoints", "refs": [
        {"sketch": "Block", "at": [0, 0]}, {"sketch": "Block", "at": [60, 0]},
        {"sketch": "Lean", "at": [0, 30]}]}  # fmt: skip
    text, error = call("construct_plane", at)
    _print(not error, "a plane through sketch corners: %s" % text)
    at["refs"][0]["at"] = [1, 1]
    text, error = call("construct_plane", at)
    _print(error and "Block" in text, "no corner there: %s" % text)

    # an angle means that angle
    do("new_design", {"name": "Dial"})
    do("create_sketch", {"plane": "XY", "name": "Disc", "geometry": [{"circle": [0, 0, 40]}]})
    do("extrude", {"profile": "Disc", "distance": 5, "name": "Dial"})
    do("create_sketch", {"plane": "XY", "name": "Pin", "geometry": [{"circle": [30, 0, 2]}]})
    do("extrude", {"profile": "Pin", "through_all": True, "operation": "cut"})
    row = {"features": ["Extrude2"], "axis": "Z", "quantity": 4, "angle": 90}
    do("circular_pattern", row)
    part = next(b.Shape for b in App.ActiveDocument.Objects if b.TypeId == "PartDesign::Body")
    far = [f.Surface.Center for f in part.Faces if f.Surface.TypeId == "Part::GeomCylinder"
           and abs(f.Surface.Radius - 2) < 1e-6]  # fmt: skip
    _print(len(far) == 4 and min(c.x for c in far) > -1e-6, "4 pins in a quarter: %s" % far)
    text, error = call("circular_pattern", dict(row, type="full"))
    _print(error and "takes no angle" in text, "full and an angle: %s" % text)

    # a sketch with nothing but text: made empty, written in, extruded as it is
    empty = {"plane": "XY", "offset": 5, "name": "Lettering", "geometry": []}
    do("create_sketch", empty)
    text = do(
        "sketch_text", {"sketch": "Lettering", "text": "LEVEL 9", "height": 6, "corner": [-10, 4]}
    )
    lie = [float(v) for v in re.findall(r"-?[\d.]+", text.split("letters lie from")[1])[:4]]
    _print(
        lie[1] >= 4 and lie[0] >= -10 and lie[3] < 13, "where the letters lie is said: %s" % text
    )
    was = volume()
    do("extrude", {"profile": "Lettering", "distance": 0.5, "operation": "cut", "flip": True})
    _print(0 < was - volume() < 60, "the text is engraved: %.2f" % (was - volume()))
    ring = {"plane": "XY", "offset": 5, "name": "Ring text", "dimensions": "none", "geometry": [
        {"segments": [{"arc": [0, 0, 20, 30, 150]}, {"line": [-17.3205, 10, 17.3205, 10]}]}]}  # fmt: skip
    do("create_sketch", ring)
    along = {"sketch": "Ring text", "text": "ABC DEF", "height": 5, "h_align": "center"}
    text = do("sketch_text", dict(along, path={"curve": 0}))
    lie = [float(v) for v in re.findall(r"-?[\d.]+", text.split("letters lie from")[1])[:4]]
    _print(
        lie[3] > 20 and lie[1] > 10 and abs(lie[0] + lie[2]) < 2.5, "text along the arc: %s" % text
    )
    text, error = call("sketch_text", dict(along, path={"curve": 9}))
    _print(error and "no curve 9" in text, "no such curve: %s" % text)


def case_habits():
    """What an AI does wrong by habit is refused or said: the wrong "top", a sketch side it
    imagines, a cut the wrong way, inches given as plain numbers."""
    plate(60, 40, 10, [])
    post = {"plane": "XY", "offset": 10, "name": "Post", "geometry": [{"rect": [0, 0, 10, 40]}]}
    do("create_sketch", post)
    text = do("extrude", {"profile": "Post", "distance": 20})
    _print("adds x 0 to 10, y 0 to 40, z 10 to 30." in text, "where it went: %s" % text)
    was = volume()

    # the wrong top
    drill = {"at": [30, 20, 10], "diameter": 5, "through_all": True}
    wrong = {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}}
    text, error = call("hole", dict(drill, face=wrong))
    ok = error and "is not on the face picked" in text and abs(volume() - was) < 1e-6
    _print(ok, "a hole beside the face it is asked on: %s" % text)
    text, error = call("hole", dict(drill, face={"normal": [0, 0, 1]}))
    _print(error and "it picks 2" in text and "z 10" in text, "two tops: %s" % text)
    text = do("hole", dict(drill, face={"normal": [0, 0, 1], "at": {"axis": "z", "value": 10}}))
    _print("takes away x 27.5 to 32.5, y 17.5 to 22.5, z 0 to 10." in text, "the hole: %s" % text)
    text = do(
        "create_sketch", {"face": wrong, "name": "On top", "geometry": [{"circle": [5, 5, 2]}]}
    )
    ok = "z 30, facing +Z" in text and "not the biggest one" in text and "z 10" in text
    _print(ok, "which top the sketch is on: %s" % text)
    text = do("fillet", {"edges": {"at": {"axis": "z", "value": "max"}}, "radius": 1})
    _print("4 edges, radius 1 mm, at x 0 to 10, y 0 to 40, z 30." in text, "which top edges: %s" % text)

    # sides and ways on Front, Right and a face
    for plane, words in (
        ("XZ", "x goes +X, y goes +Z; an extrude goes +Y."),
        ("YZ", "x goes +Y, y goes +Z; an extrude goes +X."),
    ):
        side = {"plane": plane, "name": "Side " + plane, "geometry": [{"rect": [12, 2, 18, 8]}]}
        text = do("create_sketch", side)
        _print(words in text, "%s: %s" % (plane, text))
    text, error = call("extrude", {"profile": "Side XZ", "distance": -5, "operation": "cut"})
    _print(error and "does not go through any body" in text, "a cut away from the part: %s" % text)
    text = do("extrude", {"profile": "Side XZ", "distance": 5, "operation": "cut"})
    _print("takes away x 12 to 18, y 0 to 5, z 2 to 8." in text, "a cut from the front: %s" % text)
    front = {"normal": [0, -1, 0], "at": {"axis": "y", "value": "min"}, "count": 1}
    text = do(
        "create_sketch", {"face": front, "name": "On front", "geometry": [{"rect": [40, 2, 50, 8]}]}
    )
    ok = (
        "facing -Y" in text and "an extrude goes -Y, out of the part: a cut needs flip true" in text
    )
    _print(ok, "a sketch on the front face: %s" % text)
    text = do("extrude", {"profile": "On front", "distance": 3})
    _print("y -3 to 0" in text, "it comes out of the front: %s" % text)
    high = {"plane": "XY", "offset": 25, "name": "High", "geometry": [{"rect": [0, 10, 60, 20]}]}
    do("create_sketch", high)
    text = do("extrude", {"profile": "High", "distance": 3, "operation": "cut"})
    _print("takes away x 0 to 10, y 10 to 20, z 25 to 28." in text, "only what is there: %s" % text)

    # inches
    for size, thick, small in (
        ([3, 2], 0.25, True),
        ([76.2, 50.8], 6.35, False),
        ([20, 10], 1, False),
    ):
        do("new_design", {"name": "Inches"})
        flat = {"plane": "XY", "name": "Flat", "geometry": [{"rect": [0, 0] + size}]}
        do("create_sketch", flat)
        text = do("extrude", {"profile": "Flat", "distance": thick, "name": "Flat plate"})
        _print(("if inches were meant" in text) == small, "%s x %s: %s" % (size, thick, text))
    do("new_design", {"name": "Units"})
    flat = {"plane": "XY", "name": "Flat", "geometry": [{"rect": [0, 0, "3 in", "2 in"]}]}
    do("create_sketch", flat)
    text = do("extrude", {"profile": "Flat", "distance": "1/4 in", "name": "Flat plate"})
    near(3 * 2 * 0.25 * 25.4**3, "3 x 2 x 1/4 in", 0.01)
    for words, inches in (
        ("a plate 3 x 2 inches, 1/4 in thick", True),
        ('a 1/2" spacer, 2" long', True),
        ("a plate 60 x 40 mm with 4 holes, 5 in it", False),
        ("drill 4 in the top", False),
    ):
        notes = " ".join(data("plan_approach", {"request": words}).get("notes") or [])
        _print(("sizes are in inches" in notes) == inches, "%s: %s" % (words, notes[:60]))


def case_front():
    """A part begun on the Front plane: its later steps' own shapes are turned, and what is
    said of its holes and copies was read beside the part."""
    call("new_design", {"name": "Bearing"})
    for tool, args in _bearing():
        call(tool, args)
    wall = {
        "plane": "XY",
        "offset": 9,
        "name": "Bolts",
        "geometry": [{"circle": [40, 14, 3], "name": "b"}],
    }
    do("create_sketch", wall)
    do("hole", {"sketch": "Bolts", "diameter": 6, "through_all": True})
    row = {"features": ["Hole1"], "direction": "Y", "quantity": 2, "distance": 4}
    text = do("rectangular_pattern", row)
    _print("overlap" in text, "copies that overlap on a part drawn from the front: %s" % text)
    text = do("edit_step", {"step": "Pattern1", "set": {"distance": 8}})
    _print("overlap" not in text, "8 apart they do not: %s" % text)
    text = do("set_sketch_dimension", {"sketch": "Block", "constraint": "block.h1", "value": 12})
    _print("went through the part and now stop" in text, "its hole is buried under 3 mm: %s" % text)


def case_plan_on_sides():
    """A bearing block from a STEP file, its holes starting on the tops of its feet (sides of
    the outline drawn from the front): the plan's sketch is on those faces, so a thicker foot
    keeps its holes open."""
    call("new_design", {"name": "Source"})
    for tool, args in _bearing():
        call(tool, args)
    holes = [{"circle": [x, 14, 3.5]} for x in (-43, 43)]
    face = {"normal": [0, 0, 1], "at": {"axis": "z", "value": 9}}
    do(
        "create_sketch",
        {"face": face, "plane": "XY", "offset": 9, "name": "Bolts", "geometry": holes},
    )
    do("hole", {"sketch": "Bolts", "diameter": 7, "through_all": True})
    path = os.path.join(tempfile.mkdtemp(prefix="ai_solid_"), "bearing.step")
    do("export", {"format": "step", "path": path})
    do("new_design", {"name": "Bearing"})
    text = do("import_file", {"path": path, "name": "Bearing"})
    do("start_rebuild", {"body": re.search(r"Its id is '(\w+)'", text).group(1)})
    _text, found, refused = _plan_run()
    _print(not refused, "every step of the plan works: %s" % refused)
    sketches = [p["args"] for p in found["plan"] if p["tool"] == "create_sketch"]
    bolts = [a for a in sketches if a["plane"] == "XY"]
    _print(bolts and all("face" in a for a in bolts), "the holes are on the feet: %s" % bolts)
    do("finish_rebuild", {})
    side = next(o for o in App.ActiveDocument.Objects if o.TypeId == "Sketcher::SketchObject")
    height = next(c.Name for c in side.Constraints if c.Name and abs(c.Value - 9) < 1e-6)
    was = volume()
    text = do("set_sketch_dimension", {"sketch": side.Name, "constraint": height, "value": 11})
    more = 2 * 28 * (107 - 42) - 2 * 2 * math.pi * 3.5**2
    _print(
        abs(volume() - was - more) < 0.01,
        "2 thicker, the holes open: %.2f, %s" % (volume() - was - more, text),
    )


def case_sketches():
    do("new_design", {"name": "Free"})
    outline = [[0, 0], [60, 0], [60, 10], [20, 10], [20, 40], [0, 40]]
    do(
        "create_sketch",
        {
            "plane": "XY",
            "name": "Outline",
            "dimensions": "none",
            "geometry": [{"polyline": outline}],
        },
    )
    text = do(
        "sketch_dimension",
        {
            "sketch": "Outline",
            "kind": "distance_y",
            "value": 12,
            "items": [{"curve": 1}],
            "name": "foot",
        },
    )
    points = {tuple(p) for p in outline}
    now = data("get_sketch", {"sketch": "Outline"})["geometry"]
    moved = {(round(c["start"][0], 3), round(c["start"][1], 3)) for c in now} - points
    expected = {(60.0, 12.0), (20.0, 12.0)}  # what the dimension is about: nothing else
    _print(
        ("more moved than" in text) == bool(moved - expected),
        "what else moved is said (%s): %s" % (sorted(moved), text),
    )
    do("new_design", {"name": "Block"})
    side = [
        {"line": [-50, 0, 50, 0]},
        {"line": [50, 0, 50, 9]},
        {"line": [50, 9, 20, 9]},
        {"line": [20, 9, 20, 34]},
        {"arc": [0, 34, 20, 0, 180]},
        {"line": [-20, 34, -20, 9]},
        {"line": [-20, 9, -50, 9]},
        {"line": [-50, 9, -50, 0]},
    ]
    do(
        "create_sketch",
        {"plane": "XZ", "name": "Side", "dimensions": "none", "geometry": [{"segments": side}]},
    )
    text = do(
        "sketch_dimension",
        {
            "sketch": "Side",
            "kind": "distance_y",
            "value": 13,
            "items": [{"curve": 1}],
            "name": "foot",
        },
    )
    curves = data("get_sketch", {"sketch": "Side"})["geometry"]
    floor = curves[0]["start"][1]
    _print(
        ("more moved than" in text) == (abs(floor) > 1e-4 or abs(curves[2]["end"][1] - 9) > 1e-4),
        "a foot 9 -> 13 that moves the floor to %.3f says so: %s" % (floor, text),
    )


EYE = [57.84210902502154, 7.955555236866466, 1.4736799737011554, 13.922221751323432]


def _sketch(label):
    return [o for o in App.ActiveDocument.Objects if o.Label == label][-1]


def _defined(label, what):
    """The sketch has no degree of freedom left, by FreeCAD's own solver."""
    sketch = _sketch(label)
    ok = (
        sketch.solve() == 0
        and not sketch.RedundantConstraints
        and not sketch.ConflictingConstraints
    )
    left = data("get_sketch", {"sketch": label}).get("degrees_of_freedom")
    _print(ok and left == 0, "%s: fully defined (%s left)" % (what, left))
    return sketch


def _drawn(label, points):
    """The outline's corners lie where they were asked for."""
    got = [
        (g.StartPoint.x, g.StartPoint.y)
        for g in _sketch(label).Geometry
        if hasattr(g, "StartPoint")
    ]
    ok = all(min(math.dist(p, q) for q in got) < 1e-6 for p in points)
    _print(ok, "%s: nothing moved" % label)


def case_outlines():
    """Outlines come fully defined; "2 mm thicker" is one change."""
    do("new_design", {"name": "Outlines"})
    ell = [[0, 0], [61, 0], [61, 7], [7, 7], [7, 45], [0, 45]]
    text = do(
        "create_sketch", {"plane": "XY", "name": "L", "geometry": [{"polyline": ell, "name": "el"}]}
    )
    for word in ("el.width 61", "el.height 45", "el.w1 7"):
        _print(word in text, "the answer says %s: %s" % (word, text))
    _defined("L", "an L")
    _drawn("L", ell)
    do("extrude", {"profile": "L", "distance": 10, "name": "Part"})
    near((61 * 7 + 38 * 7) * 10, "the L")
    do("set_sketch_dimension", {"sketch": "L", "constraint": "el.w1", "value": 9})
    near((61 * 9 + 36 * 9) * 10, "2 mm thicker, both legs, in one call")
    do("set_sketch_dimension", {"sketch": "L", "constraint": "el.width", "value": 71})
    near((71 * 9 + 36 * 9) * 10, "10 longer")
    # symmetric about the middle: it grows both ways
    channel = [[-30, 0], [30, 0], [30, 20], [25, 20], [25, 5], [-25, 5], [-25, 20], [-30, 20]]
    do("new_design", {"name": "Channel"})
    do(
        "create_sketch",
        {"plane": "XZ", "name": "U", "geometry": [{"polyline": channel, "name": "u"}]},
    )
    _defined("U", "a channel")
    do("set_sketch_dimension", {"sketch": "U", "constraint": "u.width", "value": 80})
    ends = sorted(g.StartPoint.x for g in _sketch("U").Geometry)
    _print(abs(ends[0] + 40) < 1e-6 and abs(ends[-1] - 40) < 1e-6, "wider both ways: %s" % ends)
    # lines and arcs, an arc's end rounded the way a person writes it
    x = 3 * math.cos(math.radians(30))
    flat = [{"arc": [0, 0, 3, 150, 390]}, {"line": [2.598, 1.5, -2.598, 1.5]}]
    text = do(
        "create_sketch", {"plane": "XY", "name": "D", "geometry": [{"segments": flat, "name": "d"}]}
    )
    _print("do not close" not in text and "d.flat 1.5" in text, "a D shaft: %s" % text)
    sketch = _defined("D", "a D shaft")
    _print(abs(sketch.Geometry[1].StartPoint.x - x) < 1e-3, "its flat ends on the round")
    do("set_sketch_dimension", {"sketch": "D", "constraint": "d.r", "value": 4})
    area = data("get_sketch", {"sketch": "D"})["closed_areas"][0]["area_mm2"]
    half = math.acos(1.5 / 4)
    want = math.pi * 16 - (16 * half - 1.5 * 4 * math.sin(half))
    _print(abs(area - want) < 1e-3, "an 8 mm D shaft: %.4f, by hand %.4f" % (area, want))
    # a path for a pipe; the lever, tangent all round
    path = [
        {"line": [0, 0, 0, 19]},
        {"arc": [10, 19, 10, 90, 180]},
        {"line": [10, 29, 88, 29]},
        {"arc": [88, 19, 10, 0, 90]},
        {"line": [98, 19, 98, 0]},
    ]
    do("create_curve_sketch", {"plane": "XZ", "curves": path, "name": "Bar"})
    _defined("Bar", "a handle's path")
    x1, y1, x2, y2 = EYE
    eyes = [
        {"line": [x1, y1, x2, y2]},
        {"arc": [0, 0, 14, 83.957676671, 276.042323329]},
        {"line": [x2, -y2, x1, -y1]},
        {"arc": [57, 0, 8, -83.957673296, 83.957673296]},
    ]
    text = do(
        "create_sketch",
        {"plane": "XY", "name": "Eyes", "geometry": [{"segments": eyes, "name": "eyes"}]},
    )
    _defined("Eyes", "a lever")
    _print("eyes.r1 14, eyes.r2 8, eyes.w1 57" in text, "radii and the distance: %s" % text)
    # square but turned; a polygon, an ellipse, splines
    c, s = math.cos(0.3), math.sin(0.3)
    turned = [
        [5 + c * u - s * v, 3 + s * u + c * v] for u, v in ((0, 0), (40, 0), (40, 20), (0, 20))
    ]
    more = {
        "Turned": {"polyline": turned},
        "Hexagon": {"polygon": {"center": [3, 4], "radius": 10, "sides": 6, "rotation": 10}},
        "Ellipse": {"ellipse": [3, 4, 10, 6]},
        "Loop": {"spline_loop": [[0, 0], [10, 3], [8, 12], [-2, 8]]},
        "Sail": {
            "segments": [
                {"line": [0, 0, 10, 0]},
                {"spline": [[10, 0], [6, 6], [0, 8]]},
                {"line": [0, 8, 0, 0]},
            ]
        },
    }
    for label, item in more.items():
        do("create_sketch", {"plane": "XY", "name": label, "geometry": [item]})
        _defined(label, label)
    _drawn("Turned", turned)


def _bracket(t=7, long=61):
    foot = [[0, 0], [long, 0], [long, t], [t, t], [t, 45], [0, 45]]
    return [
        ("create_sketch", {"plane": "XZ", "name": "Side", "geometry": [
            {"polyline": foot, "name": "side"}]}),
        ("extrude", {"profile": "Side", "distance": 50, "name": "Part"}),
    ]  # fmt: skip


def _pulley(web=8, rim=37):
    half = [[6.5, 0], [rim, 0], [rim - 7, 6], [rim - 7, 8], [rim, 14], [24, 14], [24, web],
            [16, web], [16, 22], [6.5, 22]]  # fmt: skip
    return [
        ("create_sketch", {"plane": "XZ", "name": "Half", "dimensions": "origin", "geometry": [
            {"polyline": half, "name": "half"}]}),
        ("revolve", {"profile": "Half", "axis": "Z", "name": "Part"}),
    ]  # fmt: skip


def _hook(t=7, reach=30):
    arm = [
        [0, 14],
        [-reach, 14],
        [-reach, 35],
        [t - reach, 35],
        [t - reach, 14 + t],
        [0, 14 + t],
    ]
    return [
        ("create_sketch", {"plane": "YZ", "name": "Arm", "geometry": [
            {"polyline": arm, "name": "arm"}]}),
        ("extrude", {"profile": "Arm", "distance": 12, "direction": "symmetric", "name": "Part"}),
    ]  # fmt: skip


def _bearing(foot=9, long=107):
    x = long / 2
    side = [{"line": [-x, 0, x, 0]}, {"line": [x, 0, x, foot]}, {"line": [x, foot, 21, foot]},
            {"line": [21, foot, 21, 34]}, {"arc": [0, 34, 21, 0, 180]},
            {"line": [-21, 34, -21, foot]}, {"line": [-21, foot, -x, foot]},
            {"line": [-x, foot, -x, 0]}]  # fmt: skip
    return [
        ("create_sketch", {"plane": "XZ", "name": "Block", "geometry": [
            {"segments": side, "name": "block"}, {"circle": [0, 34, 13], "name": "bore"}]}),
        ("extrude", {"profile": "Block", "distance": 28, "name": "Part"}),
    ]  # fmt: skip


def _lever_part(long=57, r=14):
    a = math.asin((r - 8) / long)
    c, s, d = math.cos(a), math.sin(a), math.degrees(a)
    eyes = [{"line": [long + 8 * s, 8 * c, r * s, r * c]}, {"arc": [0, 0, r, 90 - d, 270 + d]},
            {"line": [r * s, -r * c, long + 8 * s, -8 * c]},
            {"arc": [long, 0, 8, d - 90, 90 - d]}]  # fmt: skip
    return [
        ("create_sketch", {"plane": "XY", "name": "Eyes", "geometry": [
            {"segments": eyes, "name": "eyes"}]}),
        ("extrude", {"profile": "Eyes", "distance": 11, "name": "Part"}),
    ]  # fmt: skip


def _handle(high=29, wide=98):
    path = [{"line": [0, 0, 0, high - 10]}, {"arc": [10, high - 10, 10, 90, 180]},
            {"line": [10, high, wide - 10, high]}, {"arc": [wide - 10, high - 10, 10, 0, 90]},
            {"line": [wide, high - 10, wide, 0]}]  # fmt: skip
    return [
        ("create_curve_sketch", {"plane": "XZ", "name": "Bar", "curves": path}),
        ("pipe", {"path": {"sketch": "Bar", "curve": 0}, "section_size": 10, "name": "Part"}),
    ]


# (a part, what a beginner asks for, the one dimension that does it, the part drawn like that)
ONE_CHANGE = (
    (_bracket, "2 mm thicker", "Side", "side.w1", 9, {"t": 9}),
    (_bracket, "10 longer", "Side", "side.width", 71, {"long": 71}),
    (_pulley, "the web 2 mm thicker", "Half", "half.y3", 10, {"web": 10}),
    (_hook, "2 mm thicker", "Arm", "arm.w1", 9, {"t": 9}),
    (_hook, "10 longer", "Arm", "arm.width", 40, {"reach": 40}),
    (_bearing, "the foot 2 mm thicker", "Block", "block.h1", 11, {"foot": 11}),
    (_bearing, "10 longer", "Block", "block.width", 117, {"long": 117}),
    (_lever_part, "10 longer", "Eyes", "eyes.w1", 67, {"long": 67}),
    (_lever_part, "the big eye 4 wider", "Eyes", "eyes.r1", 16, {"r": 16}),
    (_handle, "20 wider", "Bar", "path.width", 118, {"wide": 118}),
    (_handle, "10 higher", "Bar", "path.height", 39, {"high": 39}),
)


def case_open_again():
    """A rebuilt part opened again: the design's first, still empty body was taken for it
    ("there is no solid yet to pick edges or faces from")."""
    call("new_design", {"name": "Again"})
    call("rename", {"target": App.ActiveDocument.Objects[0].Name, "name": "Start"})
    text, error = call("new_body", {"label": "Plate"})
    _print(not error, "a second body: %s" % text)
    call("create_sketch", {"plane": "XY", "name": "Base", "geometry": [{"rect": [0, 0, 20, 10]}]})
    call("extrude", {"profile": "Base", "distance": 4})
    path = os.path.join(tempfile.mkdtemp(prefix="ai_solid_"), "again.FCStd")
    call("save_as", {"path": path})
    call("close_design", {})
    call("open_design", {"path": path})
    text, error = call("fillet", {"edges": {"parallel": [0, 0, 1], "count": 4}, "radius": 2})
    _print(not error, "the part is the active body after opening: %s" % text)


def case_one_change():
    """What a beginner asks of a part drawn with plain numbers is one dimension, and gives the
    part drawn with the new number from the start."""
    for build, words, sketch, name, value, options in ONE_CHANGE:
        for args in (options, {}):
            call("new_design", {"name": "Change"})
            for tool, given in build(**args):
                text, error = call(tool, given)
                if error:
                    _print(False, "%s %s: %s" % (build.__name__, tool, text))
            if args:
                want = volume()
        text, error = call(
            "set_sketch_dimension", {"sketch": sketch, "constraint": name, "value": value}
        )
        ok = not error and abs(volume() - want) < 0.05
        what = "%s, %s by %s: %.2f, drawn so %.2f"
        _print(
            ok, what % (build.__name__[1:], words, name, volume(), want) + (text if error else "")
        )


def case_left_behind():
    """A dimension moves its own sketch only: a hole drawn at the same place in another sketch
    stays, and the answer names it with the dimension that moves it (a longer handle left its
    foot and its screw hole behind, "Done"). A sketch that is fully defined is not "free"."""
    call("new_design", {"name": "Grip"})
    for tool, args in _handle():
        call(tool, args)
    call("create_sketch", {"plane": "XY", "name": "Feet", "geometry": [
        {"circle": [0, 0, 9], "name": "f1"}, {"circle": [98, 0, 9], "name": "f2"}]})  # fmt: skip
    call("extrude", {"profile": "Feet", "distance": 4, "operation": "join"})
    longer = {"sketch": "Bar", "constraint": "path.width", "value": 118}
    text, error = call("set_sketch_dimension", longer)
    said = "Feet" in text and "f2.x" in text and "(98, 0)" in text and "(118, 0)" in text
    _print(not error and said and "f1" not in text, "the foot left behind is named: %s" % text)
    _print("was free" not in text, "a defined path is not called free")
    text, error = call(
        "set_sketch_dimension", {"sketch": "Feet", "constraint": "f2.x", "value": 118}
    )
    _print(not error and "stay" not in text, "the foot follows, nothing is behind: %s" % text)
    text, error = call(
        "set_sketch_dimension", {"sketch": "Feet", "constraint": "f2.diameter", "value": 20}
    )
    _print(not error and "Look" not in text, "a size moves nothing: %s" % text)

    # a hole that follows by itself (a parameter in both) is not named
    call("new_design", {"name": "Arm"})
    call("set_parameter", {"name": "reach", "value": 40})
    call("create_sketch", {"plane": "XY", "name": "Plate", "geometry": [
        {"slot": [0, 0, "reach", 0, 16], "name": "plate"}]})  # fmt: skip
    call("extrude", {"profile": "Plate", "distance": 6, "name": "Arm"})
    call("create_sketch", {"plane": "XY", "offset": 6, "name": "Eyes", "geometry": [
        {"circle": ["reach", 0, 3], "name": "far"}, {"circle": [0, 0, 3], "name": "near"}]})  # fmt: skip
    call("extrude", {"profile": "Eyes", "through_all": True, "operation": "cut"})
    text, error = call("set_parameter", {"name": "reach", "value": 50})
    _print(not error and "Look" not in text, "what follows is not named: %s" % text)
    call("create_sketch", {"plane": "XY", "offset": 6, "name": "Pin", "geometry": [
        {"circle": [50, 0, 5], "name": "pin"}]})  # fmt: skip
    text, error = call("set_parameter", {"name": "reach", "value": 60})
    _print("Pin" in text and "pin.x" in text and "Eyes" not in text, "a parameter too: %s" % text)

    # a rectangle about its middle grows both ways: that is what it is
    call("new_design", {"name": "Box"})
    call("create_sketch", {"plane": "XY", "name": "Outline", "geometry": [
        {"center_rect": [0, 0, 77, 67], "name": "box"}]})  # fmt: skip
    text, error = call(
        "set_sketch_dimension", {"sketch": "Outline", "constraint": "box.width", "value": 87}
    )
    _print(not error and "free" not in text, "a centred box is not called free: %s" % text)


def _free_design():
    """A part as people make them: default names, no dimensions, holes as circles."""
    do("new_design", {"name": "Untidy"})
    loose = {"plane": "XY", "dimensions": "none"}
    ell = [[0, 0], [60, 0], [60, 8], [8, 8], [8, 40], [0, 40]]
    do(
        "create_sketch",
        {"plane": "XZ", "dimensions": "none", "name": "S1", "geometry": [{"polyline": ell}]},
    )
    do("extrude", {"profile": "S1", "distance": 30, "name": "Part"})
    top = {"normal": [0, 0, 1], "at": {"axis": "z", "value": 8}, "count": 1}
    for i, x in enumerate((20, 45)):
        hole = [{"circle": [x, 15, 3]}]
        do("create_sketch", dict(loose, face=top, offset=8, name="S%d" % (i + 2), geometry=hole))
        do("extrude", {"profile": "S%d" % (i + 2), "distance": -8, "operation": "cut"})


def case_other_peoples_designs():
    """Changes to a part somebody else made: where each step is, a side moved with its
    neighbours, one edit for several steps."""
    _free_design()
    rows = {r["id"]: r.get("where") for r in data("get_timeline", {})["steps"]}
    _print(rows["Extrude3"] == "6 across at x 45, y 15, z 0 to 8", "which hole is which: %s" % rows)
    _print(rows["Extrude1"] == "x 0 to 60, y 0 to 30, z 0 to 40", "the base: %s" % rows["Extrude1"])
    _print(rows["Sketch1"] is None, "a sketch says nothing")
    again = {r["id"]: r.get("where") for r in data("inspect_design", {})["timeline"]}
    _print(again == rows, "inspect_design says the same")

    # the end (curve 1) 10 out: its neighbours follow, the outline stays whole
    solid = (
        lambda long, thick: ((long * thick) + thick * (40 - thick)) * 30 - 2 * math.pi * 9 * 8
    )  # noqa: E731
    side = {"sketch": "S1", "kind": "move_copy", "curves": [1], "dx": 10, "dy": 0}
    text = do("sketch_pattern", side)
    near(solid(70, 8), "10 longer")
    _print("dropped" not in text and "fail" not in text, "nothing came loose: %s" % text)
    do("undo", {})
    # (a move askew: the neighbours slant, and the answer says what no longer holds)
    text = do("sketch_pattern", dict(side, dy=4))
    _print("Horizontal" in text and "fail" not in text, "askew: %s" % text)
    do("undo", {})
    # a side whose dimension follows a parameter is not moved over its head
    do("set_parameter", {"name": "long", "value": 60})
    span = {"sketch": "S1", "kind": "distance_x", "items": [{"curve": 0}], "expression": "long"}
    do("sketch_dimension", span)
    text, error = call("sketch_pattern", side)
    _print(error and "follows a formula" in text, "a formula holds it: %s" % text)
    near(solid(60, 8), "and nothing moved")

    # thicker: the holes stop inside, one call opens them all
    text = do(
        "sketch_pattern", {"sketch": "S1", "kind": "move_copy", "curves": [2], "dx": 0, "dy": 2}
    )
    _print("Extrude2, Extrude3 went through the part" in text, "the holes are blind: %s" % text)
    open_all = {"step": "Extrude2", "also": ["Extrude3"], "set": {"through_all": True}}
    do("edit_step", open_all)
    near((60 * 10 + 8 * 30) * 30 - 2 * math.pi * 9 * 10, "both go through again")
    text = do("edit_step", open_all)
    _print(text.startswith("No change"), "twice: %s" % text)
    do("undo", {})
    near((60 * 10 + 8 * 30) * 30 - 2 * math.pi * 9 * 8, "one undo takes both back")
    text, error = call("edit_step", dict(open_all, also=["Extrude3", "Nothing"]))
    _print(error, "a step that is not there: %s" % text)
    near((60 * 10 + 8 * 30) * 30 - 2 * math.pi * 9 * 8, "then none is changed")


def case_keep_through():
    """Thicker, and the holes still go through: one call, one undo, three ways to ask."""
    _free_design()
    solid = lambda thick: ((60 * thick) + 8 * (40 - thick)) * 30  # noqa: E731
    pins = 2 * math.pi * 9
    outline = {
        "sketch": "S1",
        "kind": "distance_y",
        "items": [{"curve": 1}],
        "value": 8,
        "name": "foot",
    }
    do("sketch_dimension", outline)
    up = {"sketch": "S1", "constraint": "foot", "value": 11}
    text = do("set_sketch_dimension", dict(up, keep_through=True))
    near(solid(11) - pins * 11, "by a dimension")
    _print("stop inside" not in text, "nothing left to say: %s" % text)
    do("undo", {})
    near(solid(8) - pins * 8, "one undo takes all of it back")

    do("new_design", {"name": "Lid"})
    do("set_parameter", {"name": "thick", "value": 6})
    do("create_sketch", {"plane": "XY", "name": "Lid", "geometry": [{"rect": [0, 0, 40, 30]}]})
    do("extrude", {"profile": "Lid", "distance": "thick", "name": "Lid"})
    spot = {"at": [10, 10, 6], "diameter": 4, "depth": 6, "drill_point": "flat"}
    do("hole", dict(spot, face={"normal": [0, 0, 1], "count": 1}))
    do("create_sketch", {"plane": "XY", "name": "Dent", "geometry": [{"circle": [30, 20, 3]}]})
    do("extrude", {"profile": "Dent", "distance": 2, "operation": "cut"})
    do("set_parameter", {"name": "thick", "value": 9, "keep_through": True})
    near(1200 * 9 - math.pi * 4 * 9 - math.pi * 9 * 2, "by a parameter; the dent stays a dent")
    do("undo", {})
    near(1200 * 6 - math.pi * 4 * 6 - math.pi * 9 * 2, "one undo here too")

    plate(40, 30, 5)
    do("create_sketch", {"plane": "XY", "name": "Pin", "geometry": [{"circle": [20, 15, 3]}]})
    do("extrude", {"profile": "Pin", "distance": 5, "operation": "cut"})
    thicker = {"step": "Extrude1", "set": {"distance": 8}, "keep_through": True}
    do("edit_step", thicker)
    near(1200 * 8 - math.pi * 9 * 8, "by editing the step")


def _saved_again(name):
    """The design as somebody opens it: nothing solved yet, only what the file says."""
    path = os.path.join(tempfile.mkdtemp(prefix="ai_solid_"), name + ".FCStd")
    App.ActiveDocument.recompute()
    do("save_as", {"path": path})
    do("close_design", {})
    do("open_design", {"path": path})


def _red():
    """{step: message} of the steps in error, as inspect_design tells them."""
    rows = data("inspect_design", {})["timeline"]
    return {r["id"]: r["message"] for r in rows if r.get("status") == "error"}


def case_red_steps():
    """A design somebody else broke: the message names the cause, and one call mends it."""
    import Sketcher

    line = lambda *p: Part.LineSegment(App.Vector(*p[0], 0), App.Vector(*p[1], 0))  # noqa: E731
    obj = lambda name: App.ActiveDocument.getObject(name)  # noqa: E731
    upright = {"parallel": [0, 0, 1]}

    # a corner cut off before the fillet that rounded it
    plate(80, 50, 10)
    do("fillet", {"edges": dict(upright, count=4), "radius": 5})
    sketch, ends = obj("Sketch1"), [(0, 0), (80, 0), (80, 50), (40, 50), (0, 20)]
    sketch.deleteAllGeometry()
    sketch.addGeometry([line(ends[i], ends[(i + 1) % 5]) for i in range(5)])
    for i in range(5):
        sketch.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 5, 1))
    _saved_again("corner")
    rows = data("inspect_design", {})["timeline"]
    said = next(r.get("message", "") for r in rows if r["id"] == "Fillet1")
    _print(
        "1 of its 4 edges is no longer there (last at (0, 50, 5))" in said, "which edge: %s" % said
    )
    do("edit_step", {"step": "Fillet1", "add_edges": dict(upright, count=5)})
    _print(not _red(), "picked again: %s" % _red())

    # a dimension that fights another, read from the file
    plate(80, 50, 10)
    obj("Sketch1").addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 95.0))
    _saved_again("fight")
    said = _red().get("Sketch1", "")
    last = obj("Sketch1").ConstraintCount - 1
    ok = "constraints conflict" in said and "and %d)" % last in said and "Remove at" not in said
    _print(ok, "which constraints, counted as get_sketch does: %s" % said)
    do("sketch_delete", {"sketch": "Sketch1", "constraints": [last]})
    _print(not _red(), "it solves again: %s" % _red())

    # a side of the outline deleted
    plate(80, 50, 10)
    obj("Sketch1").delGeometry(1)
    _saved_again("open")
    said = _red().get("Extrude1", "")
    _print("open curve at (80, 0) and (80, 50)" in said, "where it is open: %s" % said)
    do("add_to_sketch", {"sketch": "Sketch1", "geometry": [{"line": [80, 0, 80, 50]}]})
    near(40000, "closed again")
    _print(not _red(), "nothing red: %s" % _red())

    # a hole without its circle, a loft without its end
    plate(80, 50, 10)
    spot = {"plane": "XY", "offset": 10, "name": "Spot", "geometry": [{"circle": [20, 25, 3]}]}
    do("create_sketch", spot)
    do("hole", {"sketch": "Spot", "diameter": 6, "through_all": True})
    obj("Sketch2").deleteAllGeometry()
    _saved_again("empty")
    said = _red().get("Hole1", "")
    _print("Its sketch Spot is empty" in said, "the hole's sketch: %s" % said)
    do("add_to_sketch", {"sketch": "Sketch2", "geometry": [{"circle": [20, 25, 3]}]})
    near(40000 - 90 * math.pi, "the hole is back")
    do("new_design", {"name": "Neck"})
    do("create_sketch", {"plane": "XY", "name": "Low", "geometry": [{"rect": [0, 0, 40, 30]}]})
    high = {"plane": "XY", "offset": 30, "name": "High", "geometry": [{"circle": [20, 15, 8]}]}
    do("create_sketch", high)
    do("loft", {"profiles": [{"profile": "Low"}, {"profile": "High"}], "name": "Neck"})
    obj("Sketch2").deleteAllGeometry()
    _saved_again("loft")
    _print("section High is empty" in _red().get("Loft1", ""), "the loft's end: %s" % _red())

    # a shell thicker than the part: nothing is red, the solid is wrong
    plate(80, 50, 20)
    up = {"normal": [0, 0, 1], "count": 1}
    do("shell", {"faces": up, "thickness": 3})
    obj("Shell1").Value = 45
    App.ActiveDocument.recompute()
    said = " ".join(data("check_design", {})["problems"])
    _print("not a valid solid since step Shell1" in said, "which step spoiled it: %s" % said)

    # a pattern whose hole was deleted: its copies stay, and it says so
    plate(80, 50, 10)
    do("create_sketch", dict(spot, geometry=[{"circle": [10, 10, 3]}]))
    do("extrude", {"profile": "Spot", "distance": -10, "operation": "cut"})
    row = {"features": ["Extrude2"], "direction": "X", "quantity": 4, "distance": 60}
    do("rectangular_pattern", row)
    _print(not data("check_design", {})["warnings"], "a whole pattern: nothing to say")
    obj("Body").removeObject(obj("Extrude2"))
    App.ActiveDocument.removeObject("Extrude2")
    App.ActiveDocument.recompute()
    said = " ".join(data("check_design", {})["warnings"])
    _print("What it repeated was deleted" in said, "a pattern of nothing: %s" % said)

    # a formula that names a parameter that is gone
    do("new_design", {"name": "Formula"})
    do("set_parameter", {"name": "thick", "value": 12})
    do("create_sketch", {"plane": "XY", "name": "Flat", "geometry": [{"rect": [0, 0, 80, 50]}]})
    do("extrude", {"profile": "Flat", "distance": "thick", "name": "Flat"})
    next(o for o in App.ActiveDocument.Objects if "thick" in o.PropertiesList).removeProperty(
        "thick"
    )
    obj("Extrude1").touch()
    _saved_again("formula")
    said = _red().get("Extrude1", "")
    _print(
        "Its Distance follows thick, and there is no parameter" in said, "the formula: %s" % said
    )
    do("set_parameter", {"name": "thick", "value": 9})
    near(36000, "it follows again")

    # a pipe whose path was drawn again
    do("new_design", {"name": "Bar"})
    way = [{"line": [0, 0, 0, 40]}]
    do("create_curve_sketch", {"plane": "XZ", "name": "Way", "curves": way, "dimensions": "none"})
    do("pipe", {"path": {"sketch": "Way", "curve": 0}, "section_size": 10, "name": "Bar"})
    obj("Sketch1").deleteAllGeometry()
    _saved_again("pipe")
    _print("path" in _red().get("Pipe1", ""), "the pipe: %s" % _red())
    do("add_to_sketch", {"sketch": "Sketch1", "curves": [{"line": [0, 0, 0, 60]}]})
    near(math.pi * 25 * 60, "drawn again, the pipe is back", 0.05)
    other = [{"line": [0, 0, 90, 0]}]
    do("create_curve_sketch", {"plane": "XZ", "name": "Other way", "curves": other})
    do("edit_step", {"step": "Pipe1", "set": {"path": {"sketch": "Other way"}}})
    near(math.pi * 25 * 90, "another path", 0.05)
    _print(not _red(), "nothing red: %s" % _red())


def case_stayed_near():
    """A side that moves away from posts or a groove near it: said, with both distances."""
    do("new_design", {"name": "Box"})
    box = [{"center_rect": [0, 0, 77, 67], "name": "box"}]
    do("create_sketch", {"plane": "XY", "name": "Outline", "geometry": box})
    do("extrude", {"profile": "Outline", "distance": 5, "name": "Box"})
    posts = [{"circle": [x, y, 4]} for x in (-30.5, 30.5) for y in (-25.5, 25.5)]
    posts.append({"circle": [0, 0, 3]})  # (in the middle: near no side)
    do("create_sketch", {"plane": "XY", "offset": 5, "name": "Posts", "geometry": posts})
    do("extrude", {"profile": "Posts", "distance": 10})
    wider = {"sketch": "Outline", "constraint": "box.width"}
    text = do("set_sketch_dimension", dict(wider, value=87))
    _print(
        "4 centres of Posts stay: 8 from the moved side before, 13 now" in text,
        "the posts: %s" % text,
    )
    text = do(
        "set_sketch_dimension", {"sketch": "Outline", "constraint": "box.height", "value": 67}
    )
    _print("stay" not in text, "nothing moved, nothing said: %s" % text)

    do("new_design", {"name": "Pulley"})
    for tool, args in _pulley():
        do(tool, args)
    names = [
        c.Name
        for c in App.ActiveDocument.getObject("Sketch1").Constraints
        if c.Name and abs(c.Value - 37) < 1e-6
    ]
    text = do("set_sketch_dimension", {"sketch": "Half", "constraint": names[0], "value": 42})
    _print("7 from the moved side before, 12 now" in text, "the groove gets deeper: %s" % text)
    text = do("set_sketch_dimension", {"sketch": "Half", "constraint": "half.y3", "value": 10})
    _print("moved side" not in text, "the web alone: %s" % text)

    do("new_design", {"name": "Bracket"})
    for tool, args in _bracket():
        do(tool, args)
    text = do("set_sketch_dimension", {"sketch": "Side", "constraint": "side.w1", "value": 9})
    _print("moved side" not in text, "a thicker wall is what was asked: %s" % text)

    # a thread says whether it is cut
    do("new_design", {"name": "Bolt"})
    do("create_sketch", {"plane": "XY", "name": "Rod", "geometry": [{"circle": [0, 0, 4]}]})
    do("extrude", {"profile": "Rod", "distance": 12, "name": "Rod"})
    turn = {"faces": {"type": "cylinder", "count": 1}, "designation": "M8x1.25"}
    was = volume()
    text = do("thread", turn)
    _print("not cut" in text and abs(volume() - was) < 1e-6, "a cosmetic thread: %s" % text)
    do("undo", {})
    text = do("thread", dict(turn, modeled=True))
    # (the basic profile: 0.75 P wide on the mean of the groove, 5/8 H deep, at its middle radius)
    deep = 0.541266 * 1.25
    want = (0.875 + 0.25) / 2 * 1.25 * deep * 2 * math.pi * (3.934 - deep * 0.42) * 12 / 1.25
    want += math.pi * (16 - 3.934**2) * 12  # (turned to the middle of class 6g first)
    _print(
        "not cut" not in text and abs(was - volume() - want) < 0.1 * want,
        "a real one: %.1f, about %.1f" % (was - volume(), want),
    )


def case_driven():
    """Corners given as a parameter follow it; what is asked for goes before the outline's own."""
    do("new_design", {"name": "Driven"})
    do("set_parameter", {"name": "t", "value": 7})
    do("set_parameter", {"name": "long", "value": 61})
    ell = [[0, 0], ["long", 0], ["long", "t"], ["t", "t"], ["t", 45], [0, 45]]
    text = do("create_sketch", {"plane": "XY", "name": "L", "geometry": [{"polyline": ell}]})
    _print("NOT following" not in text, "every corner follows: %s" % text)
    _defined("L", "an L on parameters")
    do("extrude", {"profile": "L", "distance": 10, "name": "Part"})
    do("set_parameter", {"name": "t", "value": 9})
    do("set_parameter", {"name": "long", "value": 71})
    near((71 * 9 + 36 * 9) * 10, "thicker and longer by its parameters")
    text = do(
        "create_curve_sketch",
        {
            "plane": "XZ",
            "name": "Path",
            "curves": [{"line": [0, 0, 0, "long"]}, {"line": [0, "long", 20, "long"]}],
        },
    )
    _print("NOT following" not in text, "a path's corner follows: %s" % text)
    # an outline drawn with numbers, then "this side is t"
    do("new_design", {"name": "Asked"})
    do("set_parameter", {"name": "t", "value": 7})
    plain = [[0, 0], [61, 0], [61, 7], [7, 7], [7, 45], [0, 45]]
    do(
        "create_sketch",
        {"plane": "XY", "name": "L", "geometry": [{"polyline": plain, "name": "el"}]},
    )
    side = {"sketch": "L", "kind": "distance", "items": [{"curve": 1}], "expression": "t"}
    text = do("sketch_dimension", side)
    _print("takes the place of the outline's own el.w1" in text, "its own gives way: %s" % text)
    text = do("sketch_dimension", dict(side, items=[{"curve": 4}]))
    _print(text.startswith("Done already"), "the other leg is equal: %s" % text)
    do("extrude", {"profile": "L", "distance": 10, "name": "Part"})
    do("set_parameter", {"name": "t", "value": 9})
    near((61 * 9 + 36 * 9) * 10, "both legs follow")
    text = do(
        "create_sketch",
        {"plane": "XZ", "name": "Free", "dimensions": "none", "geometry": [{"polyline": plain}]},
    )
    left = data("get_sketch", {"sketch": "Free"})["degrees_of_freedom"]
    _print(left == 4 and "Dimensions" not in text, "left free when asked: %s" % left)
    text = do(
        "create_sketch",
        {
            "plane": "XZ",
            "name": "Turn",
            "dimensions": "origin",
            "geometry": [
                {"polyline": [[6, 0], [30, 0], [30, 8], [12, 8], [12, 20], [6, 20]], "name": "p"}
            ],
        },
    )
    _print("p.x1 6," in text and "p.x3 30," in text, "a profile's radii: %s" % text)
    _defined("Turn", "a profile to revolve")


def case_joins():
    do("new_design", {"name": "Lever"})
    x1, y1, x2, y2 = EYE
    outline = [
        {"line": [x1, y1, x2, y2]},
        {"arc": [0, 0, 14, 83.957676671, 276.042323329]},
        {"line": [x2, -y2, x1, -y1]},
        {"arc": [57, 0, 8, -83.957673296, 83.957673296]},
    ]
    do("create_sketch", {"plane": "XY", "name": "Web", "geometry": [{"segments": outline}]})
    do("extrude", {"profile": "Web", "distance": 11, "name": "Lever"})
    # two tangents between circles of 14 and 8, 57 apart: sin a = 6 / 57
    a = math.asin(6 / 57)
    length = 57 * math.cos(a)
    area = 14**2 * (math.pi / 2 + a) + 8**2 * (math.pi / 2 - a) + length * (14 + 8)
    near(area * 11, "the web", 0.1)
    boss = {"plane": "XY", "offset": 11, "name": "Boss", "geometry": [{"circle": [0, 0, 14]}]}
    do("create_sketch", boss)
    do("extrude", {"profile": "Boss", "distance": 6})
    near(area * 11 + math.pi * 196 * 6, "the boss on it, the body still there", 0.1)
    do("edit_step", {"step": "Extrude2", "set": {"distance": 8}})
    near(area * 11 + math.pi * 196 * 8, "and it can be changed", 0.1)
    # a boss that grows into that place by its sketch's size: refused, never an empty body
    do("undo", {})
    do("undo", {})
    do("undo", {})
    small = dict(boss, geometry=[{"circle": [0, 0, 13], "name": "boss"}], name="Small boss")
    do("create_sketch", small)
    do("extrude", {"profile": "Small boss", "distance": 6})
    near(area * 11 + math.pi * 169 * 6, "a boss of 13", 0.1)
    grow = {"sketch": "Small boss", "constraint": "boss.diameter", "value": 28}
    text, error = call("set_sketch_dimension", grow)
    want = area * 11 + math.pi * (169 if error else 196) * 6
    near(want, "grown to 14, or refused and left alone: %s" % text[:160], 0.1)


def _lever():
    """The reference lever (Part only): web 11 thick, boss 17, bores 18 and 10, a pocket."""
    import Part

    x1, y1, x2, y2 = EYE
    corners = [(x1, y1), (x2, y2), (x2, -y2), (x1, -y1), (x1, y1)]
    web = Part.Face(Part.makePolygon([App.Vector(x, y, 0) for x, y in corners]))
    web = web.extrude(App.Vector(0, 0, 11))
    at = lambda x, z: App.Vector(x, 0, z)  # noqa: E731
    solid = web.fuse([Part.makeCylinder(14, 17), Part.makeCylinder(8, 11, at(57, 0))])
    solid = solid.removeSplitter()
    solid = solid.cut(Part.makeCylinder(9, 19, at(0, -1))).cut(Part.makeCylinder(5, 13, at(57, -1)))
    solid = solid.cut(Part.makeBox(17, 6, 9, App.Vector(23, -3, 8)))
    for x in (23, 40):
        solid = solid.cut(Part.makeCylinder(3, 9, at(x, 8)))
    return solid.removeSplitter()


def _plan_run():
    """describe_reference's plan sent as it is; (its text, its JSON, the refusals)."""
    text, _error = call("describe_reference", {})
    found = json.loads(text[text.index("{") :])
    refused = []
    for step in found["plan"]:
        said, error = call(step["tool"], step["args"])
        if error:
            refused.append("%s: %s" % (step["tool"], said[:200]))
    return text, found, refused


def case_meshes():
    import MeshPart

    path = os.path.join(tempfile.mkdtemp(), "lever.stl")
    shape = _lever()
    MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.02, AngularDeflection=0.15).write(path)
    do("new_design", {"name": "Lever"})
    do("import_file", {"path": path})
    text = do("start_rebuild", {"body": "MeshBody"})
    _print("true round faces" in text, "the reference is fitted: %s" % text[:300])
    _text, found, refused = _plan_run()
    kinds = {f["kind"] for f in found["features"]}
    _print("chamfer" not in kinds, "no invented chamfers: %s" % sorted(kinds))
    _print(len(found["plan"]) >= 8 and not refused, "every step of the plan works: %s" % refused)
    text = do("compare_to_reference", {})
    _print(text.startswith("Done:"), "the plan rebuilds it: %s" % text[:200])
    do("finish_rebuild", {})
    near(shape.Volume, "the lever's volume", 0.5)
    _print(abs(shape.BoundBox.XMax - 65) < 1e-6, "(the lever is 57 + 8 long)")
    # a plate with 3 mm rounds, finely meshed: the first strips of a round lie within a
    # thousandth of its flat side, which stays where it is (it came out 59.998 long)
    import Mesh
    import Part

    plate = Part.makeBox(60, 40, 10)
    upright = [e for e in plate.Edges if abs(e.BoundBox.ZLength - 10) < 1e-6]
    path = os.path.join(os.path.dirname(path), "plate.stl")
    Mesh.Mesh(plate.makeFillet(3, upright).tessellate(0.005)).write(path)
    do("new_design", {"name": "Plate"})
    do("import_file", {"path": path})
    do("convert_mesh", {"name": "Plate"})
    near(24000 - (36 - 9 * math.pi) * 10, "the plate", 0.01)
    body = [o for o in App.ActiveDocument.Objects if o.Label == "Plate" and hasattr(o, "Tip")][0]
    box = body.Shape.optimalBoundingBox(False, False)
    ok = abs(box.XLength - 60) < 1e-5 and abs(box.YLength - 40) < 1e-5
    _print(ok, "60 x 40: %.6f x %.6f" % (box.XLength, box.YLength))


def _block():
    """A bearing block: 40 wide, 20 deep, 18 high with a round top of 20 on it, a bore of 16 in
    the middle of the round, both rims bevelled 1 mm. (OpenCASCADE writes some of the bevels'
    faces as B-splines: the bore's rim is in two pieces.)"""
    import Part

    along = App.Vector(0, 1, 0)
    solid = Part.makeBox(40, 20, 18, App.Vector(-20, 0, 0))
    solid = solid.fuse(Part.makeCylinder(20, 20, App.Vector(0, 0, 18), along))
    solid = solid.cut(Part.makeBox(60, 30, 10, App.Vector(-30, -5, -10)))
    solid = solid.cut(Part.makeCylinder(8, 22, App.Vector(0, -1, 18), along)).removeSplitter()
    rims = [
        e
        for e in solid.Edges
        if e.Curve.TypeId == "Part::GeomCircle"
        and abs(e.Curve.Radius - 8) < 1e-6
        and e.BoundBox.YLength < 1e-3
    ]
    return solid.makeChamfer(1, rims)


BLOCK = 40 * 20 * 18 + math.pi * 400 / 2 * 20 - math.pi * 64 * 20
BEVELS = 2 * 0.5 * 2 * math.pi * (8 + 1 / 3)  # two triangles 1 x 1 round the bore


def case_compare():
    path = os.path.join(tempfile.mkdtemp(), "block.step")
    shape = _block()
    shape.exportStep(path)
    _print(abs(shape.Volume - (BLOCK - BEVELS)) < 0.01, "(the block is what it should be)")
    do("new_design", {"name": "Block"})
    text = do("import_file", {"path": path, "name": "Block"})
    do("start_rebuild", {"body": re.search(r"Its id is '(\w+)'", text).group(1)})
    _text, found, refused = _plan_run()
    _print(found["base"]["kind"] == "extrude", "the base is read: %s" % found["base"].get("kind"))
    _print(not refused, "every step of the plan works: %s" % refused)
    text, _error = call("compare_to_reference", {})
    result = json.loads(text[text.index("{") :])
    if not result["done"]:  # (the bevels are not in the plan: compare gives the call)
        group = result["groups"][0]
        _print(group["kind"] == "chamfer", "a bevelled rim is a chamfer: %s" % group["says"])
        fix = group.get("fix") or {}
        right = fix.get("tool") == "chamfer" and fix["args"]["distance"] == 1.0
        _print(right, "with the call that makes it: %s" % fix)
        do(fix["tool"], fix["args"])
    text = do("compare_to_reference", {})
    _print(text.startswith("Done:"), "the same solid is done: %s" % text[:200])
    do("finish_rebuild", {})
    near(BLOCK - BEVELS, "the block", 0.05)


def case_pictures():
    plate(40, 30, 10, [{"circle": [20, 15, 5]}])
    do("start_rebuild", {"body": "Body"})
    text, error = call("render", {})
    _print(error and "of draws" in text, "nothing shown: %s" % text)
    text = do("render", {"of": "RebuildReference"})
    text = do("query_geometry", {"of": "RebuildReference"})
    _print(text.startswith("7 faces"), "the reference's faces: %s" % text[:60])
    cut = {"plane": "XZ", "offset": 15}
    text = do("render", {"of": "RebuildReference", "view": "front", "section": cut})
    _print("cut open at y = 15 mm" in text, "a section picture: %s" % text)
    from fission180.ai.actions import verify_actions

    solid = App.ActiveDocument.getObject("Body").Shape
    half = verify_actions._cut_open(solid, cut, (0, -1, 0))
    want = 40 * 15 * 10 - 12.5 * math.pi * 10
    _print(abs(half.Volume - want) < 0.01, "the half away from the camera: %.2f" % half.Volume)
    red = [f for f in half.Faces if verify_actions._on_cut(f, cut)]
    _print(abs(sum(f.Area for f in red) - 300) < 0.01, "cut faces: 2 x 15 x 10")
    text, error = call("render", {"section": {"plane": "XY", "offset": 50}, "view": "bottom"})
    _print(error, "a plane past the part: %s" % text)


FROM_SOURCE = (
    "Make this part from the drawing: an L bracket 61 x 50 x 45, 7 thick, two 5.5 holes",
    "here is a photo of a broken knob, can you make me a new one? it is 34 mm across",
    "I have a drawing of a cupboard handle: a 10 mm bar bent into a U, please model it",
    "build this electronics box from the drawing: 77 x 67 x 30, wall 2.5",
)
FROM_A_DRAWING = (  # (request, a tool its route has, one it has not)
    ("spindle from the drawing: M16 thread on the left, two grooves, a 7 mm bore", "revolve", ""),
    (
        "cast housing from the drawing: flange 85 x 58 x 6, a tapered hollow body, walls 5",
        "shell",
        "revolve",
    ),
    (
        "a dial plate from the drawing: 65 mm radius, 4 thick, LEVEL 9 engraved 0.5 deep",
        "extrude",
        "",
    ),
    ("fork from the drawing: two arms, base 14 mm with a 14 mm hole", "extrude", ""),
)
A_DRAWING = (
    "make a drawing of this part",
    "make a drawing from this part for the shop",
    "I need a dimensioned drawing as PDF",
)


def case_plans():
    for words in FROM_SOURCE:
        plan = data("plan_approach", {"request": words})
        goals = [g["id"] for g in plan["goals"]]
        tools = [s["tool"] for s in plan["route"]]
        ok = goals == ["new_part"] and "render" in tools and "create_drawing" not in tools
        _print(ok, "%s -> %s" % (words[:40], goals))
    for words, has, lacks in FROM_A_DRAWING:
        plan = data("plan_approach", {"request": words})
        tools = [s["tool"] for s in plan["route"]]
        ok = [g["id"] for g in plan["goals"]] == ["new_part"] and lacks not in tools
        ok = ok and (has in tools or "revolve" in tools and has == "extrude")
        _print(ok, "%s -> %s" % (words[:40], tools))
    for words in A_DRAWING:
        goals = [g["id"] for g in data("plan_approach", {"request": words})["goals"]]
        _print("drawing" in goals, "%s -> %s" % (words, goals))
    plan = data(
        "plan_approach", {"request": "I need a wall hook, plate 32 mm wide, two screw holes"}
    )
    tools = [s["tool"] for s in plan["route"]]
    ok = "extrude" in tools and "insert_hardware" not in tools
    _print(ok, "screw holes are holes, not a screw: %s" % tools)


def case_curve_picks():
    """The end of a sketch line, picked where only a curve is of use, is that line."""
    do("new_design", {"name": "Picks"})
    do("create_sketch", dict(plane="XZ", name="Rail", geometry=[{"line": [0, 0, 0, 40]}]))
    end = {"sketch": "Rail", "at": [0, 0]}
    text = do(
        "construct_plane", dict(preset="PlaneAlongPath", refs=[end], fraction=0.5, name="Half")
    )
    _print("20" in text, "a plane half way along a line picked at its end: %s" % text[:120])
    text = do("construct_axis", dict(preset="AxisEdge", refs=[end], name="Along"))
    _print("Along" in text, "an axis along a line picked at its end: %s" % text[:120])
    text = do("construct_point", dict(preset="PointVertex", refs=[end], name="Corner"))
    _print("Corner" in text, "a point there is still the corner: %s" % text[:120])
    lines = [{"line": [0, 0, 30, 0]}, {"line": [30, 0, 30, 20]}]
    do("create_sketch", dict(plane="XY", name="Elbow", geometry=lines))
    corner = {"sketch": "Elbow", "at": [30, 0]}
    text = call("construct_plane", dict(preset="PlaneAlongPath", refs=[corner], fraction=0.5))[0]
    _print("more than one curve" in text, "where two lines meet it asks which: %s" % text[:200])


def case_thread_rows():
    """A screw's thread in its hole's wall: said in one line, no places to move."""
    do("new_design", {"name": "Picks"})
    do("primitive", dict(kind="box", length=20, width=20, height=20, name="Block"))
    top = {"normal": [0, 0, 1], "count": 1}
    do("hole", dict(face=top, at=[10, 10, 20], diameter=2.5, depth=15))
    rim = {"type": "circle", "radius": 1.25, "near": [10, 10, 20], "count": 1}
    do("insert_hardware", dict(standard="iso4762", size="3", length=10, edge=rim, name="Screw"))
    rows = data("check_design")["interference"]
    good = len(rows) == 1 and rows[0].get("thread") and "places" not in rows[0]
    _print(good, "a thread's overlap in few words: %s" % str(rows)[:200])


def case_ring_corners():
    """All eight corners of a ring rounded at once: what is cut outside is added inside, the
    solid stays as big as it was, and the step is made all the same."""
    do("new_design", {"name": "Ring"})
    rects = [{"center_rect": [0, 0, 60, 40]}, {"center_rect": [0, 0, 56, 36]}]
    do("create_sketch", {"plane": "XY", "name": "Rim", "geometry": rects})
    do("extrude", {"profile": "Rim", "distance": 5, "name": "Rim"})
    corners = {"type": "line", "parallel": [0, 0, 1], "count": 8}
    _print("8 edges" in do("fillet", {"edges": corners, "radius": 1.8}), "all of them rounded")


def case_check_print():
    """check_print sees what a printer has to hold up, and the way up that needs none."""
    do("new_design", {"name": "Hook"})
    foot = {"kind": "box", "length": 30, "width": 30, "height": 5, "x": -15, "y": -15}
    do("primitive", dict(foot, name="Hook"))
    do(
        "create_sketch",
        {"plane": "XY", "offset": 5, "name": "Stem", "geometry": [{"circle": [0, 0, 5]}]},
    )
    do("extrude", {"profile": "Stem", "distance": 35})
    do(
        "create_sketch",
        {"plane": "XY", "offset": 40, "name": "Head", "geometry": [{"circle": [0, 0, 16]}]},
    )
    do("extrude", {"profile": "Head", "distance": 5})
    row = data("check_print")["bodies"][0]
    under = math.pi * (16**2 - 5**2)
    _print(abs(row["supports_mm2"] - under) < 10, "the ledge under the head: %s" % row)
    face = {"normal": [0, 0, 1], "at": {"axis": "z", "value": 5}, "count": 1}
    hole = {"face": face, "at": [11, 11, 5], "diameter": 4, "through_all": True}
    do("hole", hole)
    turned = data("check_print", {"up": [1, 0, 0]})["bodies"][0]
    holes = [r for r in turned.get("overhangs", []) if "'radius': 2" in str(r)]
    _print(not holes, "a small hole on its side needs none: %s" % holes)
    # a lid lies on its flat side: turned over it needs nothing
    do("new_design", {"name": "Lid"})
    lid = {"kind": "box", "length": 40, "width": 40, "height": 6, "name": "Lid"}
    do("primitive", lid)
    do("shell", {"faces": {"normal": [0, 0, -1], "count": 1}, "thickness": 0.6})
    row = data("check_print")["bodies"][0]
    ok = (
        row["better"] == {"up": "-Z", "supports_mm2": 0}
        and abs(row["thin_wall"]["mm"] - 0.6) < 0.01
    )
    _print(ok, "a lid is printed upside down, and its wall is thin: %s" % row)


def case_same_name():
    do("new_design", {"name": "Tin"})
    do("primitive", {"kind": "box", "length": 9, "width": 9, "height": 9, "name": "Tin"})
    do("new_body", {"label": "Lid"})
    lid = {"plane": "XY", "offset": 20, "name": "Lid outline", "geometry": [{"rect": [0, 0, 9, 9]}]}
    do("create_sketch", lid)
    text = do("extrude", {"profile": "Lid outline", "distance": 2, "name": "Lid"})
    _print("was not used" not in text, "the new body is called that already: %s" % text[-120:])


def case_bridges():
    """A slot's roof held on both sides is a bridge up to 15 mm; a wide one and a ledge are not."""
    for wide, bridged in ((12, True), (22, False)):
        do("new_design", {"name": "Gate"})
        do("primitive", {"kind": "box", "length": 60, "width": 20, "height": 30, "name": "Gate"})
        slot = [{"rect": [30 - wide / 2, 0, 30 + wide / 2, 15]}]
        do("create_sketch", {"plane": "XZ", "name": "Slot", "geometry": slot})
        cut = {"profile": "Slot", "distance": 60, "direction": "symmetric", "operation": "cut"}
        do("extrude", cut)
        row = data("check_print")["bodies"][0]
        ok = row["supports_mm2"] == (0 if bridged else wide * 20) and ("bridges" in row) == bridged
        _print(ok, "a roof %d wide: %s" % (wide, row))


def case_plane_offset():
    """A sketch's height over its plane is moved with edit_step, as get_step names it."""
    do("new_design", {"name": "Steps"})
    top = {"plane": "XY", "offset": 10, "name": "Top", "geometry": [{"rect": [0, 0, 9, 9]}]}
    do("create_sketch", top)
    do("extrude", {"profile": "Top", "distance": 4, "name": "Steps"})
    text = do("edit_step", {"step": "Top", "set": {"offset": 5}})
    _print("from (0, 0, 5)" in text, "5 mm over XY now: %s" % text[:160])
    text = do("edit_step", {"step": "Top", "set": {"plane": "XZ", "offset": 7}})
    where = data("get_step", {"step": "Top"})["where"]
    _print("fixed 7 mm off XZ" in where and "from (0, 3, 0)" in text, "%s; %s" % (where, text[:160]))


def case_bevel():
    """Which of two distances goes which way is told; a name the body has already is no news."""
    do("new_design", {"name": "Post"})
    do("primitive", {"kind": "cylinder", "diameter": 10, "height": 40, "name": "Post"})
    disc = {"plane": "XY", "offset": 40, "name": "Disc", "geometry": [{"circle": [0, 0, 16]}]}
    do("create_sketch", disc)
    do("extrude", {"profile": "Disc", "distance": 5})
    ring = {"type": "circle", "radius": 5, "at": {"axis": "z", "value": 40}, "count": 1}
    text = do("chamfer", {"edges": ring, "distance": 12, "distance2": 11})
    _print("1 edge" in text and "z 28 to 40" in text, "where a bevel lies: %s" % text[-200:])
    row = data("check_print")["bodies"][0]
    _print(row["supports_mm2"] == 0, "a cone steeper than 45 needs no support: %s" % row)


def case_end_of_a_run():
    """What a run of steps did to other steps is told once, as things stand at its end."""
    do("new_design", {"name": "Foot"})
    do("primitive", {"kind": "box", "length": 60, "width": 40, "height": 10, "name": "Foot"})
    block = {"plane": "XY", "offset": 10, "name": "Block", "geometry": [{"rect": [20, 10, 45, 30]}]}
    do("create_sketch", block)
    do("extrude", {"profile": "Block", "distance": 20})
    pocket = {"plane": "XY", "offset": 30, "name": "Bore", "geometry": [{"circle": [32, 20, 6]}]}
    do("create_sketch", pocket)
    do("extrude", {"profile": "Bore", "distance": 12, "operation": "cut", "flip": True})
    steps = [
        {"tool": "edit_step", "args": {"step": "Extrude1", "set": {"distance": 8}}},
        {"tool": "edit_step", "args": {"step": "Primitive1", "set": {"height": 5}}},
    ]
    text = do("run_steps", {"steps": steps})
    first = text.split("\n")[0]
    ok = (
        "fell into 2 pieces" in first and "cuts nothing now" in first and "went through" not in text
    )
    _print(ok, "a block left in the air, a pocket left beside it: %s" % first)
    listed = data("inspect_design")["timeline"]
    where = {row["id"]: row.get("where", "") for row in listed}
    _print("fixed 10 mm off XY" in where["Sketch1"], "the sketch says why: %s" % where)
    do("create_sketch", {"plane": "XY", "name": "Left", "geometry": [{"circle": [-7, 3, 1]}]})
    text = do("set_model_parameter", {"step": "Left", "label": "g0.x", "value": 9})
    _print("at -9" in text, "a size measured to the minus side says so: %s" % text[:120])


def case_gears_mesh():
    do("new_design", {"name": "Gears"})
    do("gear", {"module": 1.5, "teeth": 20, "thickness": 8, "hole": 5, "name": "Drive"})
    second = {"module": 1.5, "teeth": 40, "thickness": 8, "hole": 5, "x": 45, "name": "Driven"}
    text = do("gear", second)
    _print("45 mm apart" in text and "4.5 degrees" in text, "how two gears mesh: %s" % text[-160:])
    turn = {"bodies": ["Driven"], "move_type": "rotate", "axis": "Z", "angle": 4.5}
    do("move_copy", dict(turn, pivot=[45, 0, 0]))
    _print("No bodies overlap" in do("interference"), "and turned like that they do")
