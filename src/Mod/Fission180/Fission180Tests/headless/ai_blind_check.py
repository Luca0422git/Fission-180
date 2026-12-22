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

from fission180.ai import executor, headless, naming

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


CASES = (out_of_date, new_sketch, used_up_body, steps_together, where_files_go, bought_part)


def main():
    _HOST.append(headless.HeadlessHost())
    for case in CASES:
        try:
            case()
        except Exception:
            _print(False, "%s raised" % case.__name__, traceback.format_exc().replace("\n", " / "))
    print("ai blind check done %d" % _COUNT[0], flush=True)
