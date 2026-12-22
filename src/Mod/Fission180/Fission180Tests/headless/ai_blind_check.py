# SPDX-License-Identifier: LGPL-2.1-or-later
"""What misled the readers of the blind rounds (docs/fission180/dev/hunt-reports/
ai-blind-round-1.md), each as they met it: the AI's tools in real FreeCAD without a window. Run by
Fission180Tests/unit/test_ai_blind_freecad.py. Prints "ai blind check BAD <what>" for every failed
check and "ai blind check done <n>" at the end."""

import json
import os
import re
import traceback

import FreeCAD as App

from fission180.ai import executor, headless, naming, reply

_COUNT = [0]
_HOST = []


def _print(ok, what, got=""):
    _COUNT[0] += 1
    print(
        "ai blind check %s %s%s"
        % ("ok" if ok else "BAD", what, "" if ok else " | got: %s" % (got,)),
        flush=True,
    )


def call(tool, **args):
    """(ok, text) of a tool call."""
    answer = executor.run(tool, args, _HOST[0])
    return not answer.get("is_error"), answer["text"]


def data(text):
    """The JSON of an answer."""
    return json.loads(text[text.index("{") :])


def do(tool, **args):
    ok, text = call(tool, **args)
    if not ok:
        raise RuntimeError("%s %s: %s" % (tool, args, text))
    return text


def new():
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    do("new_design")


def plate(width=60, depth=15, radius=10):
    """A plate whose width is a parameter, its four corners rounded, and a second plate."""
    do("set_parameter", name="Width", value=width)
    do("create_sketch", plane="XY", name="Outline",
       geometry=[{"rect": [0, 0, 80, "Width"], "name": "plate"}])  # fmt: skip
    do("extrude", profile="Sketch1", distance=depth)
    do("fillet", edges={"parallel": "Z", "count": 4}, radius=radius)


# -- the cases --------------------------------------------------------------------------------
def out_of_date():
    """A red step: every tool that looks at the body says it is an old shape, and since when."""
    new()
    do("create_sketch", plane="XY", name="Link", geometry=[{"circle": [0, 0, 5], "name": "hole"}])
    found = data(call("check_design")[1])
    _print(
        found["ok"] and not found.get("warnings"), "a drawing alone is fine", found.get("warnings")
    )
    new()
    plate(radius=22)  # (four rounds of 22 fit in 60, not in 40)
    fillet = App.ActiveDocument.findObjects("PartDesign::Fillet")[0].Name
    body = App.ActiveDocument.findObjects("PartDesign::Body")[0].Name
    for tool, args in (("inspect_design", {}), ("physical_properties", {})):
        _print(
            "OUT OF DATE" not in call(tool, **args)[1], "%s: nothing old in a good design" % tool
        )
    call("set_parameter", name="Width", value=40)
    text = call("inspect_design")[1]
    size = data(text)["bodies"][0]["bbox_mm"]["size"]
    _print(size == [80, 40, 15] and "without that step" in text, "shown without its rounds", size)
    for tool, args in (
        ("inspect_design", {}),
        ("check_design", {}),
        ("physical_properties", {}),
        ("measure", {"a": {"body": body}}),
        ("query_geometry", {"faces": {"normal": [0, 0, 1]}}),
        ("render", {}),
        ("export", {"path": App.getTempPath() + "old.step", "format": "step"}),
    ):
        text = call(tool, **args)[1]
        first = text.split("\n")[0]
        _print("OUT OF DATE" in first and fillet in first, "%s says the shape is old" % tool, first)
    for tool in ("inspect_design", "check_design"):
        rows = data(call(tool)[1]).get("out_of_date")
        _print(
            rows == [{"body": body, "since": fillet}],
            "%s: which body, since which step" % tool,
            rows,
        )
    plan = call("plan_approach", request="make it 5 mm longer")[1]
    _print(
        "1 step is red" in plan and fillet in plan, "plan_approach names the red step", plan[:300]
    )
    # (the two rounds at an end meet at 20: the answer gives a size that fits, and it does)
    text = call("inspect_design")[1].split("\n")[0]
    found = re.search(r"radius: ([\d.]+) mm fits", text)
    _print(found and 15 <= float(found.group(1)) < 20.01, "the largest radius that fits", text)
    size = float(found.group(1)) if found else 10
    _print(
        data(call("get_step", step=fillet)[1]).get("largest_that_fits_mm") == size,
        "...get_step too",
    )
    text = do("edit_step", step=fillet, set={"radius": size})
    _print("4 edges, radius %g mm" % size in text, "edit_step says the new radius", text)
    text = call("inspect_design")[1]
    _print("OUT OF DATE" not in text and "out_of_date" not in text, "repaired: nothing is old")
    edges = data(text)["bodies"][0]["edges"]
    seen = data(do("query_geometry", element="edges"))["count"]
    _print(edges == seen, "the same number of edges in both answers", (edges, seen))
    # the reader's own design: the red step keeps the solid of before, 60 wide instead of 40
    here = os.path.dirname(os.path.realpath(__file__))
    path = os.path.normpath(
        os.path.join(here, *([".."] * 5), "tools/fission180/ai_tasks/data/Cover plate.FCStd")
    )
    if os.path.exists(path):  # (not in an installed Fission 180)
        do("open_design", path=path)
        text = call("inspect_design")[1]
        size = data(text)["bodies"][0]["bbox_mm"]["size"]
        _print(
            size == [80, 60, 15] and "the last good shape" in text,
            "the shape of before",
            text[:300],
        )


def new_sketch():
    """create_sketch: what holds the sketch is in its answer, a shared middle has one place, a
    face at the back is followed, and an offset that only names the face is no lost formula."""
    new()
    do("set_parameter", name="Hole", value=5)
    do("set_parameter", name="Thick", value=10)
    text = do("create_sketch", plane="XY", name="Link", geometry=[
        {"slot": [0, 0, 100, 0, 30], "name": "link"},
        {"circle": [0, 0, "Hole / 2"], "name": "left"},
        {"circle": [100, 0, 5], "name": "right"}])  # fmt: skip
    for words in ("link.width 30", "link.x2 100", "left.diameter 5 (= Hole)", "at 0: link.x",
                  "Fully locked", "right sits on the middle of link (link.x2, link.y2)"):  # fmt: skip
        _print(words in text, "the sketch's answer says %r" % words, text)
    do("set_sketch_dimension", sketch="Sketch1", name="link.x2", value=120)  # (name: as guessed)
    middles = [
        g["center"] for g in data(do("get_sketch", sketch="Sketch1"))["geometry"] if "center" in g
    ]
    _print(
        middles.count([120, 0]) == 2 and [100, 0] not in middles,
        "the hole goes with its end",
        middles,
    )
    text = do("add_to_sketch", sketch="Sketch1", geometry=[{"circle": [60, 0, 4], "name": "bore"}])
    _print("bore.diameter 8" in text and "link.width" not in text, "what was added, in sizes", text)
    text = do("create_sketch", plane="XY", name="Loose", dimensions="none",
              geometry=[{"polyline": [[0, 0], [50, 3], [40, 40]], "name": "loose"}])  # fmt: skip
    _print("Not locked: it can still move" in text, "a loose outline is said to be loose", text)
    do(
        "create_sketch",
        plane="XY",
        name="Base",
        geometry=[{"rect": [0, 0, 50, 20], "name": "base"}],
    )
    do("extrude", profile="Sketch3", distance="Thick")
    text = do("create_sketch", plane="XY", offset="Thick", face={"normal": [0, 0, 1]}, name="Top",
              geometry=[{"circle": [25, 5, 2], "name": "h"}])  # fmt: skip
    _print("NOT following" not in text and "It is on the face" in text, "it follows its face", text)
    text = do("create_sketch", plane="XZ", offset=20, face={"normal": [0, 1, 0]}, name="Back",
              geometry=[{"circle": [25, 5, 2], "name": "h"}])  # fmt: skip
    _print("does not follow" not in text, "a sketch on the face at the back follows it", text)
    _print("an extrude goes +Y, out of the part" in text, "...and plus is +Y, as on Front", text)
    text = do("extrude", profile="Sketch5", distance=5)
    _print("y 20 to 25" in text, "...so a boss on it stands out of the back", text)
    do("set_sketch_dimension", sketch="Sketch3", constraint="base.height", value=30)
    size = data(do("inspect_design"))["bodies"][0]["bbox_mm"]["size"]
    _print(size == [50, 35, 10], "...and goes with it", size)
    text = do("create_sketch", plane="XY", face={"normal": [0, 0, -1]}, name="Under",
              geometry=[{"circle": [25, 5, 2], "name": "h"}])  # fmt: skip
    _print("an extrude goes +Z, into the part" in text, "a face from below: said as it is", text)


def used_up_body():
    """A barrel made as its own body, then joined to the box by an extrude: the picture and a
    joint on the component take the one body there is, not the one the join used up."""
    from fission180 import bodies
    from fission180.ai.actions import verify_actions

    new()
    do("new_component", label="Box")
    do(
        "create_sketch",
        plane="XY",
        name="Floor",
        geometry=[{"rect": [0, 0, 60, 40], "name": "box"}],
    )
    do("extrude", profile="Sketch1", distance=20, operation="new_body", name="Box body")
    do("create_sketch", plane="YZ", name="Bar", geometry=[{"circle": [42, 18, 3], "name": "bar"}])
    do("extrude", profile="Sketch2", distance=20, operation="new_body", name="Barrel")
    do(
        "create_sketch",
        plane="YZ",
        name="Arm",
        geometry=[{"rect": [38, 15, 42, 20], "name": "arm"}],
    )
    do("extrude", profile="Sketch3", distance=20, operation="join", name="Arm")
    doc = App.ActiveDocument
    there = [b.Label for b in bodies.present_bodies(doc)]
    _print(len(there) == 1 and len(bodies.consumers(doc)) == 1, "the join used up a body", there)
    meshes, _lines = verify_actions.scene(None, doc, {"faces": set(), "edges": set()})
    _print(len(meshes) == 1, "the picture has one body, not both", len(meshes))
    do("new_component", label="Lid")
    do(
        "create_sketch",
        plane="XY",
        offset=20,
        name="Lid outline",
        geometry=[{"rect": [0, 0, 60, 30], "name": "lid"}],
    )
    do("extrude", profile="Sketch4", distance=2, operation="new_body", name="Lid body")
    end = {"type": "circle", "radius": 3, "near": [0, 44, 16], "count": 1}
    ok, text = call("as_built_joint", type="revolute", components=["Lid", "Box"],
                    position={"component": "Box", "edge": end, "snap": "circle"})  # fmt: skip
    _print(ok, "a joint finds the barrel's end on the component Box", text)


def steps_together():
    """run_steps: a view on a sheet moved in it, two renders give two pictures, what it refuses
    says why, and more changes than Undo keeps are said."""
    new()
    base = {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}], "name": "Base"}
    answer = executor.run("run_steps", {"steps": [
        {"tool": "create_sketch", "args": base},
        {"tool": "extrude", "args": {"profile": "$1", "distance": 10, "name": "Plate"}},
        {"tool": "render", "args": {"view": "top", "width": 200, "height": 150}},
        {"tool": "render", "args": {"view": "front", "width": 300, "height": 150}},
        {"tool": "create_drawing", "args": {}},
        {"tool": "add_drawing_view", "args": {"kind": "base", "orientation": "Front"}},
    ]}, _HOST[0])  # fmt: skip
    _print(not answer["is_error"], "a part, two pictures and a drawing in one call", answer["text"])
    earlier = answer.get("earlier_images") or []
    _print(
        len(earlier) == 1 and earlier[0] != answer["image_png_base64"], "both pictures come back"
    )
    view = App.ActiveDocument.findObjects("TechDraw::DrawViewPart")[0]
    ok, text = call(
        "run_steps",
        steps=[
            {
                "tool": "modify_drawing",
                "args": {"kind": "move", "items": [view.Name], "to": [120, 150]},
            }
        ],
    )
    _print(ok, "a view is moved in run_steps", text)
    ok, text = call("run_steps", steps=[
        {"tool": "modify_drawing", "args": {"kind": "delete", "items": [view.Name]}}])  # fmt: skip
    _print(not ok and "it deletes" in text, "...a delete is not, and the answer says why", text)
    ok, text = call(
        "run_steps",
        steps=[
            {"tool": "set_parameter", "args": {"name": "p%d" % i, "value": i + 1}}
            for i in range(24)
        ],
    )
    _print(ok and "One undo" not in text and "not reach" not in text, "24 changes: nothing lost", text)
    ok, text = call("undo")
    _print(ok and "(24 steps)" in text, "...one undo takes them all back", text)


def where_files_go():
    """save without a path names a place to give; print_part without one takes it."""
    import tempfile

    home, kept = tempfile.mkdtemp(), os.environ.get("HOME")
    os.mkdir(os.path.join(home, "Documents"))
    os.environ["HOME"] = home
    try:
        new()
        plate()
        ok, text = call("save")
        _print(not ok and os.path.join(home, "Documents") in text, "save names a place", text)
        ok, text = call("print_part")
        files = os.listdir(os.path.join(home, "Documents"))
        _print(ok and len(files) == 1 and files[0].endswith(".3mf"), "print_part takes it", text)
    finally:
        os.environ["HOME"] = kept or ""


def bought_part():
    """A STEP file of two parts (one with its hole in two halves, as many programs write it):
    no naming before going on, and a joint in the middle of the hole."""
    import tempfile

    import Import
    import Part

    folder = tempfile.mkdtemp(prefix="ai-blind-")
    path = os.path.join(folder, "Hinge.step")
    doc = App.newDocument("Made")
    whole = doc.addObject("App::Part", "Hinge")
    block = Part.makeBox(40, 20, 10, App.Vector(-20, -10, 0))
    halves = [
        Part.makeCylinder(3, 10, App.Vector(0, 0, 0), App.Vector(0, 0, 1), 180) for _ in range(2)
    ]
    halves[1].rotate(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 180)
    halved = block.cut(halves[0]).cut(halves[1])  # (its edges stay in two pieces)
    for name, shape in (
        ("Leaf", halved),
        ("Pin", Part.makeCylinder(3, 30, App.Vector(0, 0, 0))),
    ):
        part = doc.addObject("Part::Feature", "Piece")
        part.Label, part.Shape = name, shape
        whole.addObject(part)
    doc.recompute()
    Import.export([whole], path)
    new()
    naming.FORCE = True
    try:
        text = do("import_file", path=path)
        _print("Leaf: " in text and "Pin: " in text, "a bought part's bodies have its names", text)
        _print("Required next" not in text, "nothing to name after it", text)
        ok, text = call("ground", component="Leaf")
        _print(ok, "the next change goes through", text)
        rim = {"type": "circle", "radius": 3, "at": {"axis": "z", "value": 10}}
        side = {"component": "Leaf", "edge": rim, "snap": "center"}
        ok, text = call(
            "as_built_joint", type="revolute", components=["Pin", "Leaf"], position=side
        )
        _print(ok and "[0, 0, 10]" in text, "a joint in the middle of a hole in two halves", text)
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        do("new_component", label="Base plate")  # (it begins a design)
        do("create_sketch", plane="XY", name="Outline", geometry=[{"rect": [0, 0, 80, 50]}])
        text = do("extrude", profile="Sketch1", distance=8, name="Base plate")
        _print("Base plate: 32000" in text and "No new body" not in text, "the first name", text)
    finally:
        naming.FORCE = None


# -- blind round 2 ----------------------------------------------------------------------------
def box_and_lid():
    """A box and its lid as two components, sizes from parameters, hinged as built at the back."""
    new()
    do("set_parameter", parameters={"L": 60, "W": 40, "H": 20})
    do("new_component", label="Box")
    do("create_sketch", plane="XY", name="BO", geometry=[{"rect": [0, 0, "L", "W"]}])
    do("extrude", profile="BO", distance="H", operation="new_body", name="Box body")
    do("new_component", label="Lid")
    do("create_sketch", plane="XY", offset="H", name="LO", geometry=[{"rect": [0, 0, "L", "W"]}])
    do("extrude", profile="LO", distance=3, operation="new_body", name="Lid body")
    edge = {"parallel": [1, 0, 0], "count": 1,
            "at": [{"axis": "y", "value": "max"}, {"axis": "z", "value": "max"}]}  # fmt: skip
    return do("as_built_joint", type="revolute", components=["Lid", "Box"],
              position={"component": "Box", "edge": edge, "snap": "midpoint"})  # fmt: skip


def _lid():
    """The lowest corner of the lid's box, in the design."""
    part = [o for o in App.ActiveDocument.Objects if o.Label == "Lid"][0]
    from fission180 import joints

    box = joints.part_shape(part).BoundBox
    return [round(v, 2) + 0.0 for v in (box.XMin, box.YMin, box.ZMin)]


def open_lid():
    """A box made bigger with its lid open closes where it was modelled, and keeps its angle."""
    said = box_and_lid()
    _print("A positive angle turns Lid" in said, "which way a positive angle turns", said)
    do("drive_joint", joint="Joint", angle=90)
    do("set_parameter", parameters={"L": 100, "W": 70, "H": 35})
    row = data(do("get_step", step="Joint"))["definition"]
    _print(abs(row.get("angle", 0) - 90) < 0.01, "a resize leaves the lid's angle", row)
    do("drive_joint", joint="Joint", angle=0)
    _print(_lid() == [0, 0, 35], "the lid closes on the bigger box", _lid())


def as_built_flip():
    """What get_step offers of an as-built joint, edit_joint and edit_step take; what they do not
    take it does not offer. Flip: the parts stay, a positive angle goes the other way."""
    said = box_and_lid()
    up = "goes towards +Z" in said
    offered = data(do("get_step", step="Joint")).get("edit_step_sets")
    _print(offered == ["limits", "flip"], "what an as-built joint's edit takes", offered)
    ok, text = call("edit_step", step="Joint", set={"flip": True})
    _print(ok and _lid() == [0, 0, 20], "flip of an as-built joint, the lid stays", text)
    _print("towards %sZ" % ("-" if up else "+") in text, "it turns the other way then", text)
    do("drive_joint", joint="Joint", angle=30)
    low = _lid()[2]
    _print((low < 19) == up, "and it does turn the other way", low)
    ok, text = call("edit_joint", joint="Joint", offset=[0, 0, 5])
    _print(not ok and "no offset" in text, "an as-built joint has no offset", text)


def on_the_way():
    """Two parts clear at both ends of a move and through each other in the middle."""
    new()
    for label, rect in (("Post", [20, -2, 24, 2]), ("Arm", [0, -2, 30, 2])):
        do("new_component", label=label)
        do("create_sketch", plane="XY", name=label + "S", geometry=[{"rect": rect}])
        do("extrude", profile=label + "S", distance=5, operation="new_body", name=label + " body")
    do("as_built_joint", type="revolute", components=["Arm", "Post"], position={
        "component": "Arm", "snap": "midpoint", "edge": {"parallel": [0, 0, 1], "count": 1, "at": [
            {"axis": "x", "value": "min"}, {"axis": "y", "value": "min"}]}})  # fmt: skip
    do("drive_joint", joint="Joint", angle=-90)
    said = do("drive_joint", joint="Joint", angle=90, interference=True)
    _print("Warning: on the way" in said and "Post" in said, "the middle of the way", said)


def takes_what_it_offers():
    """Every name get_step says edit_step sets, edit_step knows."""
    from fission180.ai.actions import timeline_actions

    new()
    plate()
    do("create_sketch", plane="XY", name="Round", geometry=[{"circle": [40, 30, 5], "name": "c"}])
    do("extrude", profile="Round", distance=30, operation="cut", name="Bore")
    doc, seen = App.ActiveDocument, 0
    for row in data(do("get_timeline"))["steps"]:
        info = data(do("get_step", step=row["id"]))
        for key in info.get("edit_step_sets") or []:
            seen += 1
            obj = doc.getObject(row["id"])
            try:
                timeline_actions._checked_changes(obj, info["kind"], {key: 1})
            except Exception as exc:
                _print("does not" not in str(exc), "%s: %s is taken" % (info["kind"], key), exc)
    _print(seen > 10, "steps say what edit_step sets", seen)
    do("extrude", profile="Outline", distance=5, operation="new_body", name="Second")
    second = [o.Name for o in doc.Objects if o.Label == "Second"][0]
    ok, text = call("edit_step", step="Extrude2", set={"bodies": [second]})
    _print(ok, "edit_step takes an extrude's bodies", text)
    new_id = re.search(r"its id is now '(\w+)'", text)
    _print(new_id, "and says the id it has now", text)
    got = data(do("get_step", step=new_id.group(1)))["definition"]["options"]["bodies"]
    _print(got == [second], "and the cut goes into that one", got)


def start_offset():
    """An extrude's start offset follows its parameter, made and edited so."""
    new()
    do("set_parameter", name="gap", value=7)
    do("create_sketch", plane="XY", name="A", geometry=[{"rect": [0, 0, 20, 20]}])
    said = do("extrude", profile="A", distance=5, start="offset", start_offset="gap * 2")
    _print("NOT following" not in said, "a start offset with a formula", said)
    said = do("set_parameter", name="gap", value=9)
    _print("from (0, 0, 18)" in said, "it follows its parameter", said)
    said = do("edit_step", step="Extrude1", set={"start_offset": "gap * 3"})
    said = do("set_parameter", name="gap", value=4)
    _print("from (0, 0, 12)" in said, "and an edited one", said)
    do("edit_step", step="Extrude1", set={"start_offset": 6})
    said = do("set_parameter", name="gap", value=5)
    row = data(do("get_step", step="Extrude1"))["definition"]["options"]
    _print(row["start_offset"] == 6, "a plain number does not follow any more", row)


def cut_through_two():
    """A cut that goes into a second body says so."""
    new()
    do("create_sketch", plane="XY", name="Low", geometry=[{"rect": [0, 0, 20, 20]}])
    do("extrude", profile="Low", distance=10, name="Base")
    do("create_sketch", plane="XY", offset=10, name="Up", geometry=[{"rect": [0, 0, 20, 20]}])
    do("extrude", profile="Up", distance=5, operation="new_body", name="Top")
    do("create_sketch", plane="XY", name="H", geometry=[{"circle": [10, 10, 3]}])
    said = do("extrude", profile="H", distance=20, operation="cut", name="Bore")
    told = re.search(r"It also cut (\w+)", said)
    _print(told and told.group(1) in ("Base", "Top"), "a cut that also cut a second body", said)


def moved_inside():
    """A hole moved with a number of its sketch: the answer says it moved."""
    new()
    do("create_sketch", plane="XY", name="O", geometry=[{"rect": [0, 0, 60, 40]}])
    do("extrude", profile="O", distance=10, name="Plate")
    do("create_sketch", plane="XY", name="H", geometry=[{"circle": [30, 30, 4], "name": "middle"}])
    do("extrude", profile="H", distance=10, operation="cut", name="Bore")
    said = do("set_model_parameter", step="Sketch2", label="middle.y", value=20)
    _print("Bore moved [0, -10, 0] mm" in said, "a hole moved: set_model_parameter", said)
    said = do("set_sketch_dimension", sketch="Sketch2", constraint="middle.x", value=20)
    _print("Bore moved [-10, 0, 0] mm" in said, "a hole moved: set_sketch_dimension", said)
    said = do("set_sketch_dimension", sketch="Sketch2", constraint="middle.x", value=20)
    _print("moved" not in said, "the same number again moves nothing", said)
    said = do("query_geometry", of="Plate", refs=False, select={"type": "cylinder"})
    _print("use ref" not in said, "no refs asked, none spoken of", said)


def current_step():
    """The step before a failed one is current: no banner on a query about it."""
    new()
    plate()
    do("create_sketch", plane="XY", name="H", geometry=[{"circle": [40, 30, 4], "name": "m"}])
    do("extrude", profile="H", distance=15, operation="cut", name="Bore")
    do("set_parameter", name="Width", value=15)  # (its corners of 10 mm no longer fit)
    red = [r for r in data(do("get_timeline"))["steps"] if r.get("status") == "error"]
    _print(red and red[0]["id"] == "Fillet1", "the fillet failed", red)
    said = do("query_geometry", of="Extrude1", select={"type": "plane"})
    _print("OUT OF DATE" not in said, "the step before the failed one is current", said[:200])
    said = do("query_geometry", select={"type": "plane"})
    _print("OUT OF DATE" in said, "the body is not", said[:200])


def answers_say():
    """What the answers say of what they did (the readers worked it out by hand)."""
    new()
    text = do("create_sketch", plane="XY", name="Outline", geometry=[
        {"rect": [0, 0, 60, 40]}, {"circle": [20, 20, 2]}, {"circle": [40, 20, 2]}])  # fmt: skip
    _print("(shown as 'Outline')" in text, "a given name stands beside the id", text)
    do("extrude", profile="Outline", distance=5, name="Leaf")
    pressed = {"type": "cylinder", "count": 2}
    text = do("press_pull", faces=pressed, distance=-0.5)
    _print("2 round holes are 5 mm across now (before: 4)" in text, "a minus widens holes", text)
    text = do("press_pull", faces=pressed, distance=0.5)
    _print("2 round holes are 4 mm across now (before: 5)" in text, "a plus narrows them", text)
    do("set_parameter", name="Wall", value=1)
    text = do("shell", faces={"normal": [0, 0, 1], "count": 1}, thickness="Wall")
    _print("It follows: thickness = Wall" in text, "a size given as a parameter", text)
    text = do("physical_properties")
    _print("Nobody chose a material" in text and "pla" in text, "the default material", text)
    new()
    do("create_sketch", plane="XY", name="Round", geometry=[{"circle": [0, 0, 5]}])
    do("extrude", profile="Round", distance=20, name="Pin")
    text = do("press_pull", faces={"type": "cylinder", "count": 1}, distance=1)
    _print("The round side is 12 mm across now (before: 10)" in text, "a pin's side", text)


def short_answers():
    """Long lists say their keys once, and lose nothing a call needs (round 2's largest)."""
    new()
    for name in "abcdefghijklm":
        do("set_parameter", name="size_" + name, value=3)
    circles = [{"circle": [10 * x + 5, 10 * y + 5, "size_a"]} for x in range(5) for y in range(3)]
    do("create_sketch", plane="XY", name="Outline",
       geometry=[{"rect": [0, 0, 50, 30], "name": "plate"}] + circles)  # fmt: skip
    do("extrude", profile="Outline", distance="size_b", name="Sieve")
    found = data(do("query_geometry", of="Sieve", element="faces", refs=False))
    rows = reply.rows_of(found["elements"], "type")
    round_ = [r for r in rows if r["type"] == "cylinder"]
    _print(
        isinstance(found["elements"], dict) and len(rows) == found["count"] == 21
        and len(round_) == 15 and all(r["radius_mm"] == 3 for r in round_),
        "21 faces in a table, with their sizes", found,
    )  # fmt: skip
    listed = data(do("list_parameters"))
    _print(
        listed["user"]["size_a"] == 3 and "= size_b" in listed["model"]["Extrude1"]
        and "plate.width 50" in listed["model"]["Sketch1"],
        "every size of a step in one line", listed,
    )  # fmt: skip
    text = do("run_steps", name="Rounds", steps=[
        {"tool": "create_sketch", "args": {"plane": "YZ", "offset": 5 * i, "name": "Round %d" % i,
                                           "geometry": [{"circle": [100, 50, 5 + i]}]}}
        for i in range(3)])  # fmt: skip
    _print(
        text.count("an extrude goes") == 1 and text.count("dragged") == 1
        and "Every sketch is fully locked" in text and "Sketch4 (Round 2)" in text,
        "three sketches: what is true of all is said once", text,
    )  # fmt: skip
    do("undo")
    text = do("inspect_design")
    seen = data(text)
    row = [r for r in seen["timeline"] if r["id"] == "Extrude1"][0]
    _print("= size_b" in row["values"] and "kind" not in row, "a step's row in few words", row)
    _print(len(text) < 2600, "inspect_design is short", len(text))
    do("create_drawing", contents="full_assembly", sheet="A4", base_view="Top", scale=1)
    view = data(do("get_drawing", edges=True))["drawings"][0]["views"][0]
    _print(
        len(view["elements"]["circle"]) == 15 and len(view["elements"]["line"]) == 4,
        "a view's lines and circles by kind", view.get("elements"),
    )  # fmt: skip
    spot = view["elements"]["circle"][0][:2]
    text = do("add_drawing_dimension", view=view["id"], picks=[{"kind": "circle", "near": spot}])
    _print("6" in text, "and a pick made from them takes the circle", text)
    new()
    do("primitive", kind="sphere", diameter=10)
    seen = data(do("inspect_design"))["bodies"][0]
    found = data(do("query_geometry", element="edges", refs=False))
    _print(
        seen["edges"] == found["count"] == 0,
        "a ball has no edge, wherever it is counted", (seen, found["count"]),
    )  # fmt: skip


# -- round 3 ----------------------------------------------------------------------------------
def offset_follows():
    """A sketch off its plane by a formula follows it, and every answer says so ("fixed 40.2 mm
    off XY": four of six readers looked for what was wrong)."""
    for units, says in (("mm", "25 mm"), ("in", "2 in")):
        new()
        if units == "in":
            do("new_design", units="in")
        do("set_parameter", name="thick", value="25" if units == "mm" else "2 in")
        for plane, name in (("XY", "Sketch1"), ("XZ", "Sketch2"), ("YZ", "Sketch3")):
            step = {"plane": plane, "offset": "thick", "geometry": [{"circle": [0, 0, 5]}]}
            text = do("create_sketch", **step) if plane != "XZ" else do(
                "run_steps", steps=[{"tool": "create_sketch", "args": step}])  # fmt: skip
            _print("Offset %s = thick." % says in text, "%s in %s: the answer" % (plane, units), text)
            where = data(do("get_step", step=name)).get("where", "")
            _print(
                "%s off %s = thick" % (says, plane) in where and "fixed" not in where,
                "%s in %s: get_step" % (plane, units), where,
            )  # fmt: skip
        was = [App.ActiveDocument.getObject("Sketch%d" % i).Placement.Base for i in (1, 2, 3)]
        do("set_parameter", name="thick", value=10)
        now = [App.ActiveDocument.getObject("Sketch%d" % i).Placement.Base for i in (1, 2, 3)]
        size = 10 if units == "mm" else 10 * 25.4 if abs(now[0].z - 254) < 1 else 10
        _print(
            [round(v, 3) for v in (now[0].z, now[1].y, now[2].x)] == [size] * 3 and was[0].z != size,
            "... and all three follow it", (was, now),
        )  # fmt: skip
    new()
    do("create_sketch", plane="XY", offset=4, geometry=[{"circle": [0, 0, 5]}])
    where = data(do("get_step", step="Sketch1")).get("where", "")
    _print("fixed 4 mm off XY" in where, "a plain number is fixed", where)
    do("set_parameter", name="gap", value=6)
    text = do("edit_step", step="Sketch1", set={"offset": "gap * 2"})
    _print("It is 12 mm off XY = gap * 2 now (was fixed 4 mm off XY)" in text, "an edit", text)
    text = do("edit_step", step="Sketch1", set={"offset": 0})
    sketch = App.ActiveDocument.Sketch1
    _print(
        abs(sketch.Placement.Base.z) < 1e-6 and not sketch.ExpressionEngine and "on XY now" in text,
        "a number lets go of the formula", (text, sketch.Placement.Base, sketch.ExpressionEngine),
    )  # fmt: skip


def one_flip():
    """extrude's flip and edit_step's mean the same: true against the profile's normal."""
    new()
    do("create_sketch", plane="XY", geometry=[{"rect": [0, 0, 20, 10]}])
    do("extrude", profile="Sketch1", distance=5, flip=True)

    def low():
        return round(App.ActiveDocument.Extrude1.Shape.BoundBox.ZMin, 4)

    _print(low() == -5, "flip true goes down", low())
    ok, text = call("edit_step", step="Extrude1", set={"flip": True})
    _print(low() == -5 and "already" in text, "flip true again changes nothing", (low(), text))
    row = data(do("get_step", step="Extrude1"))["definition"]
    _print(
        row["options"]["flip"] is True and row["options"]["distance"] == 5 and row["goes"] == "-Z",
        "get_step says so", row,
    )  # fmt: skip
    text = do("edit_step", step="Extrude1", set={"flip": False, "distance": 8})
    _print(
        low() == 0 and "Distance 5 mm -> 8 mm" in text and "goes +Z now (was -Z)" in text,
        "flip false goes up, and the answer says what changed", (low(), text),
    )  # fmt: skip
    text = do("edit_step", step="Extrude1", set={"distance": -8})
    _print(low() == -8 and "goes -Z now" in text, "a minus distance goes down", (low(), text))


def copies_follow():
    """A copy pasted a parameter away, and a joint's offset, follow it (a winch's second upright
    stayed behind); "$4" is the joint step 4 made."""
    new()
    text = do("run_steps", steps=[
        {"tool": "set_parameter", "args": {"parameters": {"span": 40}}},
        {"tool": "new_component", "args": {"name": "Up"}},
        {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 10, 10]}]}},
        {"tool": "extrude", "args": {"profile": "$3", "distance": 20}},
        {"tool": "ground", "args": {"component": "$2"}},
        {"tool": "copy_component", "args": {"component": "$2", "dx": "span", "dy": 3}},
        {"tool": "copy_component", "args": {"component": "$2", "dy": 70}},
        {"tool": "joint", "args": {
            "type": "slider", "flip": True, "offset": ["span + 30", 0, 0],
            "first": {"component": "$7", "face": {"normal": "-Z"}},
            "second": {"component": "$2", "face": {"normal": "-Z"}}}},
        {"tool": "edit_joint", "args": {"joint": "$8", "limits": {"slide": {"min": 0, "max": 9}}}},
    ])  # fmt: skip
    _print("It follows: dx = span." in text and "NOT following" not in text, "it says so", text)

    def places():
        found = [App.ActiveDocument.getObject(n) for n in ("Component001", "Component002")]
        return [[round(c, 3) + 0.0 for c in p.Placement.Base] for p in found]

    was = places()
    text = do("set_parameter", name="span", value=60)
    _print(
        was == [[40, 3, 0], [70, 0, 0]] and places() == [[60, 3, 0], [90, 0, 0]],
        "a new span moves both", (was, places()),
    )  # fmt: skip
    _print("span = 60 mm (was 40 mm)" in text, "a parameter's old value", text)
    do("undo")
    _print(places() == was, "one undo takes both back", places())


def corner_kept():
    """A joint made on a corner keeps it when the part grows; one that is lost is said at once."""
    new()
    do("run_steps", steps=[
        {"tool": "set_parameter", "args": {"parameters": {"span": 80}}},
        {"tool": "new_component", "args": {"name": "Base"}},
        {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, "span", 10]}]}},
        {"tool": "extrude", "args": {"profile": "$3", "distance": 5}},
        {"tool": "new_component", "args": {"name": "Up"}},
        {"tool": "create_sketch", "args": {"plane": "XY", "offset": 5,
                                           "geometry": [{"rect": [74, 0, 80, 10]}]}},
        {"tool": "extrude", "args": {"profile": "$6", "distance": 20}},
        {"tool": "ground", "args": {"component": "$2"}},
        {"tool": "joint", "args": {"first": {"component": "$5", "vertex": [80, 0, 5]},
                                   "second": {"component": "$2", "vertex": [80, 0, 5]}}},
    ])  # fmt: skip
    do("set_parameter", name="span", value=120)
    up = App.ActiveDocument.Component001.Placement.Base.x
    _print(abs(up - 40) < 1e-6, "the upright goes along with the corner", up)
    text = do("fillet", edges={"parallel": "Z", "near": [120, 0, 2]}, radius=3)
    _print("lost the face or edge" in text, "a corner rounded away: said at once", text)


def edits_say():
    """What an edit changed: old -> new."""
    new()
    do("create_sketch", plane="XY", geometry=[{"rect": [0, 0, 20, 10], "name": "p"}])
    do("extrude", profile="Sketch1", distance=5)
    text = do("set_sketch_dimension", sketch="Sketch1", constraint="p.width", value=25)
    _print("(was 20" in text, "a dimension", text)
    text = do("set_model_parameter", step="Extrude1", label="Distance", value=6)
    _print("(was 5" in text, "a step's size", text)
    do("fillet", edges={"parallel": "Z", "count": 4}, radius=2)
    text = do("edit_step", step="Fillet1", set={"radius": 3})
    _print("Radius 2 mm -> 3 mm" in text, "a fillet", text)


def in_inches():
    """A design in inches answers in inches, fractions as they were given."""
    new()
    do("new_design", units="in")
    steps = [
        {"tool": "set_parameter", "args": {"unit": "in", "parameters": {
            "L": 4, "T": "3/8 in", "D": "17/64 in"}}},
        {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [
            {"rect": [0, 0, "L", "2 1/2 in"], "name": "plate"}]}},
        {"tool": "extrude", "args": {"profile": "$2", "distance": "T"}},
        {"tool": "fillet", "args": {"edges": {"parallel": "Z", "count": 4}, "radius": "1/2 in"}},
        {"tool": "create_sketch", "args": {"plane": "XY", "offset": "T", "geometry": [
            {"circle": ["1/2 in", "3/4 in", "D / 2"], "name": "h"}]}},
        {"tool": "hole", "args": {"sketch": "$5", "diameter": "D", "through_all": True}},
    ]  # fmt: skip
    text = do("run_steps", steps=steps)
    for said in (
        "4 x 2.5 x 3/8 in from (0, 0, 0) in", "D = 17/64 in (6.74687 mm)", "Extrude 3/8 in",
        "radius 0.5 in, at x 0 to 4, y 0 to 2.5, z 0 to 3/8 in", "17/64 in across, through",
        "h.diameter 17/64 in (= D), h.x 0.5 in, h.y 0.75 in", "Offset 3/8 in = T.",
    ):  # fmt: skip
        _print(said in text, said, text)
    _print(
        " mm" not in re.sub(r"\([\d.]+ mm\)", "", text), "no mm but beside a parameter's inches", text
    )
    rows = reply.rows_of(data(do("list_parameters"))["user"], "name")
    shown = {r["name"]: r.get("shown") for r in rows}
    _print(shown == {"L": "4 in", "T": "3/8 in", "D": "17/64 in"}, "list_parameters", shown)
    text = do("set_sketch_dimension", sketch="Sketch1", constraint="plate.height", value="2 5/8 in")
    _print("= 2 5/8 in (was 2.5 in)" in text, "a dimension's old and new", text)
    text = do("edit_step", step="Extrude1", set={"distance": "7/16 in"})
    _print("Distance 3/8 in -> 7/16 in" in text, "a step's old and new", text)


def formulas_everywhere():
    """A value given as a formula is taken and followed wherever a number is: an arc, a circle of a
    curve sketch, every corner of an outline, a thread's faces, an extrude's start."""
    new()
    do("set_parameter", parameters={"r": 10, "h": 30, "play": 0.1})
    text = do("run_steps", steps=[{"tool": "create_sketch", "args": {"plane": "XY", "geometry": [
        {"polyline": [["r", "r"], ["r * 3", "r"], ["r * 3", "h"], ["r", "h"]]}]}}])  # fmt: skip
    _print("g0.x1 10 (= r)" in text, "an outline with a formula for every coordinate", text)
    text = do("create_sketch", plane="YZ", geometry=[{"segments": [
        {"line": ["-r", 0, "r", 0]}, {"line": ["r", 0, "r", "h"]}, {"arc": [0, "h", "r", 0, 180]},
        {"line": ["-r", "h", "-r", 0]}]}])  # fmt: skip
    _print("NOT following" not in text and "(= h)" in text, "an arch by formulas", text)
    text = do("create_curve_sketch", plane="XY", curves=[{"circle": [0, 0, "r / 2"]}])
    _print("diameter 10 (= 2 * (r / 2))" in text, "a circle of a curve sketch", text)
    arch, curve = App.ActiveDocument.Sketch2, App.ActiveDocument.Sketch3
    do("set_parameter", name="r", value=12)
    got = arch.Geometry[1].StartPoint.x, arch.Geometry[2].Radius, curve.Geometry[0].Radius
    _print(max(abs(a - b) for a, b in zip(got, (12, 12, 6))) < 1e-6, "all of them follow", got)
    text = do("extrude", profile="Sketch2", distance=5, start_offset="r / 2")
    body = App.ActiveDocument.findObjects("PartDesign::Body")[0]
    low = body.Shape.BoundBox.XMin
    _print(abs(low - 6) < 1e-6, "start_offset alone starts there", (low, text))
    do("set_parameter", name="r", value=14)
    low = body.Shape.BoundBox.XMin
    _print(abs(low - 7) < 1e-6 and "start_offset = r / 2" in text, "and follows", (low, text))
    new()
    do("set_parameter", name="play", value=0.1)
    do("create_sketch", plane="XY", geometry=[{"circle": [0, 0, 5]}])
    do("extrude", profile="Sketch1", distance=6)
    do("thread", faces={"type": "cylinder", "count": 1}, designation="M10x1.5", modeled=True)
    text = do("press_pull", faces={"type": "bspline"}, distance="-play")
    do("set_parameter", name="play", value=0.15)
    moved = App.ActiveDocument.Thread1.FaceOffset.Value
    _print(abs(moved + 0.15) < 1e-6 and "NOT" not in text, "a thread's faces", (moved, text))
    ok, text = call("edit_step", step="Thread1", set={"thread_class": "loosest"})
    _print(not ok and "6g" in text and "6H" in text, "a class there is not: refused", text)
    ok, text = call("edit_step", step="Extrude1", set={"operation": "glue"})
    _print(not ok and "new_body" in text, "a word an option does not know: refused", text)
    row = [r for r in data(do("get_timeline"))["steps"] if r["id"] == "Thread1"][0]
    said = str(row)
    _print("faces moved -0.15 mm" in said and "Offset" not in said, "a thread in the list", said)
    text = do("check_print")
    _print("upright thread need none" in text and "needs support" not in text, "its print", text)
    _print("no wall under 0.8 mm" in text, "walls that are thick enough are said", text)


def gaps_and_saving():
    """The play between parts, what is not saved, a hole's real place, two faces measured."""
    new()
    for name, rect in (("A", [0, 0, 40, 30]), ("B", [40.2, 0, 60, 30]), ("C", [0, 30, 40, 50])):
        do("create_sketch", plane="XY", name=name + "s", geometry=[{"rect": rect}])
        do("extrude", profile=name + "s", distance=20, operation="new_body", name=name)
    for tool in ("interference", "check_design"):
        text = do(tool)
        _print("0.2 mm (at" in text and "Touching: " in text, "%s: the gaps" % tool, text[:400])
    _print("Not saved yet: save (path " in text and "Untitled.FCStd" in text, "not saved", text[:400])
    new()
    do("create_sketch", plane="XY", geometry=[{"polyline": [
        [0, 0], [150, 0], [150, 2], [2, 2], [2, 60], [0, 60]]}])  # fmt: skip
    do("extrude", profile="Sketch1", distance=100)
    wall = {"normal": [1, 0, 0], "at": {"axis": "x", "value": 2}, "count": 1}
    do("hole", face=wall, at=[2, 30, 50], diameter=5, through_all=True)
    where = data(do("get_timeline"))["steps"][-1]["where"]
    _print("x 0 to 2" in where, "a hole through one wall, in the list", where)
    text = do("measure", a={"face": {"normal": [1, 0, 0], "count": 2}})
    _print("distance 148 mm" in text, "two faces of one selector", text)
    ok, text = call("measure", a={"face": {"normal": [1, 0, 0]}}, b={"plane": "XY"})
    _print(not ok and "it picks 2: x " in text, "one that must be one says which", text)
    text = do("query_geometry", select={"type": "plane", "along": [1, 0, 0]}, refs=False)
    _print("They run along [1, 0, 0]; those that face it: normal" in text, "along", text[:200])
    new()
    for label in ("Box", "Lid"):
        do("new_component", label=label)
        do("create_sketch", plane="XY", name=label + " s", geometry=[{"rect": [0, 0, 40, 30]}])
        do("flange", kind="base", profile=label + " s", name=label)
        do("flat_pattern", face={"normal": [0, 0, 1], "count": 1})
    names = [o.Label for o in App.ActiveDocument.Objects if o.Label.startswith("Flat Pattern")]
    _print("Flat Pattern of Lid" in names, "the second flat pattern says whose it is", names)


def joints_say():
    """A hinge from a file: its parts and round faces at once, where the joint belongs, which way
    it was driven, how the person moves it."""
    new()
    parts = (
        ("Leaf A", [{"rect": [-4, -4, 30, 4]}, {"circle": [0, 0, 3]}], 0, 25),
        ("Leaf B", [{"rect": [-30, -4, 4, 4]}, {"circle": [0, 0, 3]}], 26, 25),
        ("Pin", [{"circle": [0, 0, 2.9]}], 0, 51),
    )
    for label, shapes, start, long in parts:
        do("new_component", label=label)
        do("create_sketch", plane="XZ", offset=start, name=label + " s", geometry=shapes)
        do("extrude", profile=label + " s", distance=long, operation="new_body", name=label)
    path = os.path.join(App.getTempPath(), "fission180-hinge-%d.step" % os.getpid())
    do("export", path=path, format="step", overwrite=True)
    do("new_design")
    text = do("import_file", path=path)
    os.remove(path)
    _print("1 hole 6 mm across along Y" in text and "1 pin 5.8 mm" in text, "a file's parts", text)
    ids = dict(re.findall(r"(Leaf A|Leaf B|Pin) \(id '(\w+)'", text))
    _print(len(ids) == 3, "and their ids", text)
    do("ground", component=ids["Leaf A"])
    pin = {"component": ids["Pin"], "face": {"type": "cylinder", "count": 1}}
    both = {"type": "revolute", "limits": {"angle": {"min": 0, "max": 180}}}
    both["components"] = [ids["Leaf B"], ids["Leaf A"]]
    ok, text = call("as_built_joint", position=pin, **both)
    fix = re.search(r"position (\{.*\})\.", text)
    _print(not ok and fix, "a position on the pin names the bore about the same axis", text)
    text = do("as_built_joint", position=json.loads(fix.group(1)), **both)
    _print("can drag Leaf B in the view; it stops at its limits" in text, "how to move it", text)
    axis = re.search(r"Its axis is along (\[[^]]*\])", text).group(1)
    _print("turns Leaf B about %s:" % axis in text, "right hand round the axis it gives", text)
    others = dict(both, components=both["components"][::-1])  # (the part that stays first)
    do("undo")
    said = do("as_built_joint", position=json.loads(fix.group(1)), **others)
    axis = re.search(r"Its axis is along (\[[^]]*\])", said).group(1)
    _print("turns Leaf B about %s:" % axis in said, "in the other order too", said)
    do("undo")
    do("as_built_joint", position=json.loads(fix.group(1)), **both)
    there = do("drive_joint", joint="Joint", angle=180)
    back = do("drive_joint", joint="Joint", angle=0)
    _print("(was 0)" in there and "turned 180 degrees" in there, "there", there)
    _print("(was 180)" in back and "turned -180 degrees" in back, "and back again", back)
    got = data(do("query_geometry", of=ids["Leaf B"], refs=False))
    _print("is moved" not in got["note"], "back at 0 it is not moved", got["note"])
    row = [r for r in data(do("get_timeline"))["steps"] if r["id"] == "Joint"][0]
    _print("limits 0 to 180 degrees" in str(row.get("values")), "a joint in the list", row)


CASES = (
    out_of_date, new_sketch, used_up_body, steps_together, where_files_go, bought_part,
    open_lid, as_built_flip, on_the_way, takes_what_it_offers, start_offset, cut_through_two,
    moved_inside, current_step, answers_say, short_answers, offset_follows, one_flip,
    copies_follow, corner_kept, edits_say, in_inches,
    formulas_everywhere, gaps_and_saving, joints_say,
)  # fmt: skip


def main():
    _HOST.append(headless.HeadlessHost())
    for case in CASES:
        try:
            case()
        except Exception:
            _print(False, "%s raised" % case.__name__, traceback.format_exc().replace("\n", " / "))
    print("ai blind check done %d" % _COUNT[0], flush=True)
