# SPDX-License-Identifier: LGPL-2.1-or-later
"""An AI app building assemblies and drawings (hunt-reports/ai-assembly.md): each case is a call
that went wrong, or said nothing of a wrong result, while five real mechanisms were built through
the connector. In real FreeCAD without a window; run by unit/test_ai_assembly_freecad.py. Prints
"ai assembly BAD <what>" for every failed check and "ai assembly done <n>" at the end."""

import json
import math
import os
import time

import FreeCAD as App

_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("ai assembly %s %s" % ("ok" if ok else "BAD", what), flush=True)


def main():
    os.environ["FISSION180_AI_NAMES"] = "off"
    for case in (
        case_nut_in_an_arm,
        case_nut_in_a_linkage,
        case_limits,
        case_joint_values_that_do_nothing,
        case_mirrored_finger,
        case_as_built_grows,
        case_turned_part,
        case_joint_answers,
        case_touching,
        case_hardware_rows,
        case_part_sheet,
        case_sheet_follows_its_part,
        case_gear_drawing,
    ):
        try:
            case()
        except Exception as exc:
            _print(False, "%s raised %r" % (case.__name__, exc))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("ai assembly done %d" % _count[0], flush=True)


class Session:
    def __init__(self, name):
        from fission180.ai import headless

        self.headless, self.host = headless, headless.HeadlessHost()
        self.call("new_design", name=name)

    def raw(self, tool, **args):
        return self.headless.call(tool, args, self.host)

    def call(self, tool, **args):
        answer = self.raw(tool, **args)
        if answer["is_error"]:
            raise RuntimeError("%s: %s" % (tool, answer["text"]))
        return answer["text"]

    def data(self, tool, **args):
        text = self.call(tool, **args)
        return json.loads(text[text.index("{") :])

    def made(self, tool, **args):
        text = self.call(tool, **args)
        return text.split("ts id is '")[1].split("'")[0]

    def part(self, label, geometry, distance, plane="XY", offset=0):
        self.call("new_component", label=label)
        sketch = self.made("create_sketch", plane=plane, offset=offset, geometry=geometry)
        return self.made("extrude", profile=sketch, distance=distance, name=label)


def _rim(component, radius, **at):
    where = [{"axis": a, "value": v} for a, v in at.items()]
    edge = {"type": "circle", "radius": radius, "count": 1}
    if where:
        edge["at"] = where
    return {"component": component, "edge": edge, "snap": "circle"}


def _place(label):
    from fission180 import joints

    doc = App.ActiveDocument
    part = next(o for o in doc.Objects if o.Label == label and joints.is_part(o))
    return joints.global_placement(part)


def _close(a, b, tol=1e-3):
    return abs(a - b) <= tol


# -- joints ----------------------------------------------------------------------------------------
def case_nut_in_an_arm():
    """A bolt and its nut in an arm that turns: both go along (as they did)."""
    s = Session("nut")
    s.part("Base", [{"rect": [-20, -20, 20, 20]}, {"circle": [0, 0, 3]}], 8)
    s.part("Arm", [{"rect": [-6, -6, 60, 6]}, {"circle": [0, 0, 3]}, {"circle": [50, 0, 3]}], 6, offset=8)
    s.call("ground", component="Component")
    joint = s.made(
        "as_built_joint",
        type="revolute",
        components=["Component001", "Component"],
        position=_rim("Component001", 3, x=0, z="max"),
    )
    s.call("activate", target="Component001")
    bolt = s.made(
        "insert_hardware",
        edge=_rim("Component001", 3, x=50, z="max")["edge"],
        standard="iso4017",
        size="6",
        length=20,
    )
    s.call("insert_hardware", onto=bolt, standard="iso4032")
    text = s.call("drive_joint", joint=joint, angle=90)
    _print("at angle 90 degrees" in text, "the arm turns with a nut on its bolt: %s" % text[:120])
    # (50, 0) turned 90 degrees about the origin: (0, 50)
    nut = _place("M6 Hex Nut").Base
    _print(_close(nut.x, 0) and _close(nut.y, 50), "the nut went along to (0, 50): %s" % nut)
    screw = _place("M6 x 20 Hex Head Screw").Base
    _print(_close(screw.x, 0) and _close(screw.y, 50), "and its bolt: %s" % screw)
    s.call("drive_joint", joint=joint, angle=0)
    nut = _place("M6 Hex Nut").Base
    _print(_close(nut.x, 50) and _close(nut.y, 0), "and back: %s" % nut)


def case_nut_in_a_linkage():
    """Four links in a closed loop, a bolt with its nut in one of them: the nut's rigid joint to
    the bolt stood still while the solver moved the link round it, so nothing could move ("the
    other joints let it go no further than 0 degrees")."""
    s = Session("linkage")
    pins = {"A": (0, 0), "B": (60, 0), "C": (0, 40), "D": (60, 40)}

    def holes(names):
        return [{"circle": [pins[n][0], pins[n][1], 3]} for n in names]

    s.part("Base", [{"rect": [-10, -10, 70, 10]}] + holes("AB"), 8)
    s.part("Crank", [{"rect": [-6, -6, 6, 46]}] + holes("AC"), 6, offset=8)
    s.part("Rocker", [{"rect": [54, -6, 66, 46]}] + holes("BD"), 6, offset=8)
    s.part("Coupler", [{"rect": [-6, 34, 66, 46]}] + holes("CD"), 6, offset=14)
    s.call("ground", component="Component")
    made = []
    for one, other, pin in (("Crank", "Base", "A"), ("Rocker", "Base", "B"),
                            ("Coupler", "Crank", "C"), ("Coupler", "Rocker", "D")):
        x, y = pins[pin]
        made.append(s.made("as_built_joint", type="revolute", components=[one, other],
                           position=_rim(one, 3, x=x, y=y, z="max")))
    s.call("activate", target="Rocker")
    bolt = s.made("insert_hardware", edge=_rim("", 3, y=40, z="min")["edge"], standard="iso4017",
                  size="6", length=20)
    s.call("insert_hardware", onto=bolt, standard="iso4032")
    text = s.call("drive_joint", joint=made[0], angle=-30)
    _print("at angle -30 degrees" in text, "the linkage moves with a nut in it: %s" % text[:150])
    # a parallelogram: D goes to (60 + 40 sin 30, 40 cos 30)
    want = (80.0, 40 * math.cos(math.radians(30)))
    for label in ("M6 Hex Nut", "M6 x 20 Hex Head Screw"):
        base = _place(label).Base
        _print(_close(base.x, want[0]) and _close(base.y, want[1]), "%s with the rocker: %s" % (label, base))


def _slide(s, limits=None):
    s.part("Rail", [{"rect": [0, 0, 200, 20]}], 5)
    s.part("Cart", [{"rect": [0, 0, 40, 20]}], 5, offset=5)
    s.call("ground", component="Component")
    edge = {"type": "line", "parallel": [1, 0, 0], "count": 1}
    edge["at"] = [{"axis": "y", "value": "min"}, {"axis": "z", "value": "max"}]
    args = {"limits": limits} if limits else {}
    return s.made(
        "as_built_joint",
        type="slider",
        components=["Component001", "Component"],
        position={"component": "Component001", "edge": edge, "snap": "midpoint"},
        **args
    )


def case_limits():
    s = Session("limits")
    s.call("set_parameter", name="reach", value=120)
    joint = _slide(s, {"slide": {"min": 0, "max": "reach"}})
    text = s.call("drive_joint", joint=joint, slide=500)
    _print("at slide 120 mm" in text and "Maximum limit" in text, "stops at 120: %s" % text[:160])
    _print("angle" not in text, "a slider's answer has no angle")
    _print("Cart moved [120, 0, 0] mm" in text, "says what moved: %s" % text)
    s.call("set_parameter", name="reach", value=80)
    text = s.call("drive_joint", joint=joint, slide=500)
    _print("at slide 80 mm" in text, "the limit follows its parameter: %s" % text[:120])
    text = s.call("edit_joint", joint=joint, limits={"slide": {"max": 30}})
    _print("limits 0 to 30 mm" in text and "at slide 30 mm" in text, "a tighter limit brings it in, the other stays: %s" % text)
    text = s.call("edit_joint", joint=joint, limits={"slide": {"min": None}})
    _print("limits up to 30 mm" in text, "null switches one off: %s" % text)
    s.call("edit_joint", joint=joint, limits={"slide": {}})
    text = s.call("drive_joint", joint=joint, slide=150)
    _print("at slide 150 mm" in text, "no limits: it goes there: %s" % text[:100])
    answer = s.raw("edit_joint", joint=joint, limits={"angle": {"max": 10}})
    _print(answer["is_error"] and "no angle limits" in answer["text"], "a slider has no angle limit")
    answer = s.raw("edit_joint", joint=joint, limits={"slide": {"min": 5, "max": 1}})
    _print(answer["is_error"] and "above max" in answer["text"], "min above max is refused")
    answer = s.raw("edit_joint", joint=joint, offset=[0, 0, 1])
    _print(answer["is_error"] and "as-built" in answer["text"], "an as-built joint has no offset")
    s.call("undo")  # (the drive)
    s.call("undo")  # (the limits taken off, one step)
    row = s.data("get_design")["joints"][0]
    _print(row.get("limits") == {"slide": {"max": 30.0}}, "one undo brings the limits back: %s" % row)
    _print(row.get("components") == ["Component001", "Component"], "get_design says what it joins")


def case_joint_values_that_do_nothing():
    s = Session("values")
    joint = _slide(s)
    answer = s.raw("set_model_parameter", step=joint, label="Length Max", value=10)
    _print(
        answer["is_error"] and "edit_joint" in answer["text"],
        "a limit that is off takes no number: %s" % answer["text"][:120],
    )
    rows = s.data("get_step", step=joint)
    _print("values" not in rows and rows["kind"] == "joint", "get_step lists none that are off")
    rows = s.data("list_parameters")["model"]
    steps = list(rows) if isinstance(rows, dict) else [r["step"] for r in rows]
    _print(joint not in steps, "nor does list_parameters")
    answer = s.raw("edit_step", step=joint, set={"max": 1})
    _print(not answer["is_error"] and "limits up to 1 mm" in answer["text"], "edit_step sets them too: %s" % answer["text"])


def case_mirrored_finger():
    """A finger, its mirror image made a component (inside the finger's, as in Fusion), each on
    its own hinge, tied 1 : -1. The mirrored one was carried along by the first and put back at
    any angle."""
    s = Session("fingers")
    s.part("Palm", [{"rect": [-40, -10, 40, 10]}], 5)
    s.part("Left", [{"rect": [-25, -5, -15, 60]}, {"circle": [-20, 0, 2]}], 5, offset=5)
    text = s.call("mirror", body=True, plane="YZ", operation="new_body")
    _print("New bodies: Body003" in text, "a mirror names the body it made: %s" % text[-220:])
    text = s.call("components_from_bodies", bodies=["Mirror1"], label="Right")
    _print("inside the component Left" in text, "and the component says where it is: %s" % text[-200:])
    s.call("ground", component="Component")
    left = s.made("as_built_joint", type="revolute", components=["Left", "Palm"],
                  position=_rim("Component001", 2, z="max"))
    right = s.made("as_built_joint", type="revolute", components=["Right", "Palm"],
                   position=_rim("Component002", 2, z="max"))
    s.call("motion_link", joints=[left, right], values=[1, -1])
    s.call("drive_joint", joint=left, angle=30)
    # the tip (20, 60) of the right finger about (20, 0) by -30 degrees: (20 + 60 sin 30, 60 cos 30)
    tip = _place("Right").multVec(App.Vector(20, 60, 5))
    _print(_close(tip.x, 50) and _close(tip.y, 60 * math.cos(math.radians(30))),
           "the right finger opens the other way about its own hinge: %s" % tip)
    tip = _place("Left").multVec(App.Vector(-20, 60, 5))
    _print(_close(tip.x, -50), "as the left one does: %s" % tip)


def case_as_built_grows():
    """Both parts of a slide made longer by a parameter: they stay flush at 0."""
    s = Session("grow")
    s.call("set_parameter", name="len", value=300)
    for i, label in enumerate(("Outer", "Inner")):
        s.call("new_component", label=label)
        sketch = s.made("create_sketch", plane="YZ", geometry=[{"rect": [0, 10 * i, 20, 10 * i + 10]}])
        s.call("extrude", profile=sketch, distance="len", name=label)
    s.call("ground", component="Component")
    edge = {"type": "line", "parallel": [1, 0, 0], "count": 1}
    edge["at"] = [{"axis": "y", "value": "min"}, {"axis": "z", "value": "max"}]
    joint = s.made("as_built_joint", type="slider", components=["Component001", "Component"],
                   position={"component": "Component001", "edge": edge, "snap": "midpoint"})
    s.call("set_parameter", name="len", value=400)
    s.call("drive_joint", joint=joint, slide=0)
    _print(_close(_place("Inner").Base.x, 0), "flush after 300 -> 400: %s" % _place("Inner").Base)
    s.call("drive_joint", joint=joint, slide=50)
    s.call("set_parameter", name="len", value=200)
    _print(_close(_place("Inner").Base.x, 50), "50 out stays 50 out: %s" % _place("Inner").Base)


# -- picks and answers -----------------------------------------------------------------------------
def _hinged(s, **more):
    s.part("Post", [{"rect": [-10, -4, 10, 4]}], 60)
    s.call("hole", face={"normal": [0, -1, 0], "count": 1}, at=[0, -4, 50], diameter=5.5, through_all=True)
    s.part("Arm", [{"rect": [-9, -9, 100, 9]}, {"circle": [0, 0, 2.75]}], 6, plane="XZ")
    s.call("ground", component="Component")
    return s.call("joint", type="revolute", first=_rim("Component001", 2.75, y="min"),
                  second=_rim("Component", 2.75, y="min"), **more)


def case_turned_part():
    """The arm is turned over by its joint; "the lowest y" is the design's, where the head goes."""
    s = Session("turned")
    text = _hinged(s)
    _print("turned 180 degrees" in text, "the arm was turned over: %s" % text[:200])
    s.call("activate", target="Component001")
    text = s.call("insert_hardware", edge=_rim("Component001", 2.75, y="min")["edge"],
                  standard="iso7380", size="5", length=20, name="Pivot screw")
    # the arm is 6 mm thick on the post's face at y = -4: its outer rim is at y = -10
    _print("at [0, -10, 50]" in text and "outer side along [0, -1, 0]" in text,
           "the screw stands on the outer side: %s" % text[-330:])
    _print("overlap" not in text, "and goes through the post without touching it")
    _print("M5 x 20 Button Head Screw" in text and "inside the component Arm" in text,
           "the answer names it and what holds it")
    box = [b for b in s.data("get_design")["bodies"] if b["label"] == "Pivot screw"][0]["bbox_mm"]
    _print(box[1] < -10 and _close(box[4], 10, 0.01), "get_design's box is where it stands: %s" % box)


def case_joint_answers():
    s = Session("answers")
    text = _hinged(s, flip=True)
    _print("Warning: Post and Arm overlap" in text or "Warning: Arm and Post overlap" in text,
           "a joint that puts a part into the other says so: %s" % text[-260:])
    first = "Joint"
    text = s.call("as_built_joint", type="revolute", components=["Arm", "Post"],
                  position=_rim("Component", 2.75, y="min"))
    _print("already joins" in text and first in text, "a second joint between two is named: %s" % text[-300:])
    text = s.call("check_design")
    _print("hold each other still" in text, "and check_design warns")
    s = Session("two bodies")
    s.part("Base", [{"rect": [-50, -50, 50, 50]}], 5)
    s.part("One", [{"circle": [-20, 0, 5]}], 10, offset=5)
    s.call("new_body", name="Two")
    sketch = s.made("create_sketch", plane="XY", offset=5, geometry=[{"circle": [20, 0, 5]}])
    s.call("extrude", profile=sketch, distance=10, name="Two", operation="new_body")
    body = [b["id"] for b in s.data("get_design")["bodies"]][-1]
    text = s.call("as_built_joint", type="revolute", components=[body, "Base"],
                  position=_rim(body, 5, z="max"))
    _print("moves all of it (One too)" in text, "a body in a shared component: %s" % text[-330:])


def case_touching():
    """Two parts 0.0005 mm into each other touch; 0.5 mm is an overlap: 0.5 x 10 x 10 = 50 mm3."""
    s = Session("touch")
    s.part("A", [{"rect": [0, 0, 10, 10]}], 10)
    s.part("B", [{"rect": [9.9995, 0, 20, 10]}], 10)
    text = s.call("interference")
    _print(text.startswith("No bodies overlap.") and "Only touching" in text, "0.0005 mm: %s" % text[:120])
    _print("Design check: OK" in s.call("check_design"), "and the design is OK")
    s.part("C", [{"rect": [0, 9.5, 10, 20]}], 10)
    text = s.call("interference", bodies=["Extrude1", "Extrude3"])
    _print("1 pair(s) overlap, 50 mm3" in text, "0.5 mm: %s" % text[:80])


# -- drawings --------------------------------------------------------------------------------------
def case_hardware_rows():
    s = Session("rows")
    holes = [{"circle": [x, 0, 3]} for x in (20, 50, 80)]
    s.part("Plate", [{"rect": [0, -15, 100, 15]}] + holes, 8)
    for x in (20, 50, 80):
        s.call("activate", target="Component")
        s.call("insert_hardware", edge=_rim("", 3, x=x, z="max")["edge"], standard="iso4017",
               size="6", length=20)
    text = s.call("create_drawing", base_view="Top", projected=["Right"], parts_list=True)
    _print("2 rows" in text and "M6 x 20 Hex Head Screw x3" in text, "three equal screws, one row: %s" % text[-260:])
    _print("covers" not in text, "the parts list has its own place")


def case_part_sheet():
    """A 100 x 40 x 8 plate, holes of 6 at (10, 10) and (90, 10), one of 10 at (50, 30)."""
    s = Session("sheet")
    s.part("Plate", [{"rect": [0, 0, 100, 40]}, {"circle": [10, 10, 3]}, {"circle": [90, 10, 3]},
                     {"circle": [50, 30, 5]}], 8, plane="XZ")
    s.call("create_drawing", base_view="Front")
    text = s.call("drawing_sheet", action="add", name="Plate sheet", bodies=["Extrude1"], dimensions=True)
    _print("sheet 'Plate sheet'" in text, "the sheet has its name: %s" % text[:90])
    from fission180 import drawing

    doc = App.ActiveDocument
    page = next(p for p in drawing.all_pages(doc) if p.Name == "Drawing001")
    dims = [d for d in drawing.annotations(page) if d.TypeId == drawing.DIMENSION]
    shown = sorted(drawing.dimension_text(d) for d in dims)
    wanted = sorted(["10", "50", "90", "100", "10", "30", "40", "2x \u23006 THRU", "\u230010 THRU", "8"])
    _print(shown == wanted, "every size once: %s" % shown)
    views = {drawing._get(v, "Fission180Kind", ""): v for v in drawing.all_views(page)}
    x0, y0, x1, y1 = drawing.view_rect(views[""])
    out = [d for d in dims if d.Type == "DistanceX"]
    _print(all(drawing.view_position(views[""])[1] + d.Y.Value > y1 for d in out), "widths stand above the view")
    s.call("undo")
    _print(not doc.getObject("Drawing001"), "one undo takes the sheet away")


def case_sheet_follows_its_part():
    """The arm's sheet shows the arm level, however it stands in the assembly."""
    s = Session("level")
    _hinged(s)
    s.call("create_drawing", base_view="Front")
    s.call("drive_joint", joint="Joint", angle=35)
    text = s.call("drawing_sheet", action="add", name="Arm", bodies=["Body002"], dimensions=True)
    # 109 long, its hole 9 from the end and from the side, 18 wide
    _print("9, 109, 9, 18" in text, "its own sizes at 35 degrees: %s" % text[-330:-60])
    from fission180 import drawing

    doc = App.ActiveDocument
    view = next(v for v in drawing.all_views(doc.getObject("Drawing001")) if drawing.kind(v) == "BaseView")
    s.call("drive_joint", joint="Joint", angle=-50)
    s.call("get_drawing")
    half = drawing.view_extent(view)
    scale = drawing.scale_of(view)
    _print(_close(half[0] / scale, 54.5, 0.01) and _close(half[1] / scale, 9, 0.01),
           "still level after the arm moved on: %s" % (half,))


def case_gear_drawing():
    """An isometric view of a gear is drawn the quick way (seconds, not minutes)."""
    s = Session("gear")
    s.call("gear", module=2, teeth=48, thickness=10, operation="new_body", name="Wheel")
    start = time.process_time()
    s.call("create_drawing", base_view="Top", projected=["FrontTopRight"])
    from fission180 import drawing

    views = drawing.all_views(App.ActiveDocument.getObject("Drawing"))
    counts = {drawing._get(v, "Fission180Kind", ""): v.ScrubCount for v in views}
    _print(counts == {"": 1, "FrontTopRight": 0}, "only the isometric view: %s" % counts)
    print("ai assembly note: %.1f s of work" % (time.process_time() - start), flush=True)
    # A sight line up through the web of the 10 thick wheel, 15 from its middle: it passes the
    # two flat faces and no tooth. (Measured against the whole gear: half a second a line.)
    import Part

    wheel = next(o for o in App.ActiveDocument.Objects if o.Label == "Wheel").Shape
    a, b = App.Vector(15, 0, 1e4), App.Vector(15, 0, -1e4)
    dist, pairs, near = drawing._nearest_to_line(wheel, Part.makeLine(a, b), a, b, 0.05)
    heights = sorted({round(p.z, 3) for p, _q in pairs})
    middle = wheel.BoundBox.Center.z
    _print(dist < 1e-6 and heights == [round(middle - 5, 3), round(middle + 5, 3)],
           "the sight line meets both sides: %s" % heights)
    _print(len(near.Faces) < 10 < len(wheel.Faces), "a few faces measured: %d of %d" % (len(near.Faces), len(wheel.Faces)))
