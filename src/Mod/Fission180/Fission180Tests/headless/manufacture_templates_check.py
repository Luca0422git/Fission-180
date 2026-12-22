# SPDX-License-Identifier: LGPL-2.1-or-later
"""Presets of one's own and operation templates in real FreeCAD without a window (run by
Fission180Tests/unit/test_manufacture_templates_freecad.py), in a tool library of its own.
Prints "templates check BAD <what>" for every failed check and "templates check done <n>"."""

import os
import tempfile
import traceback

import FreeCAD as App

from Fission180Tests.headless.manufacture_hunt_check import faces, make_doc, part_shape, simulate

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "templates check %s %s%s"
        % ("ok" if ok else "BAD", what, (" (%s)" % (detail,)) if not ok and detail != "" else ""),
        flush=True,
    )


def refused(work, words):
    from fission180 import manufacture_core as core

    try:
        work()
    except core.CamError as exc:
        return words in str(exc)
    return False


def main():
    with tempfile.TemporaryDirectory() as folder:
        os.environ["FISSION180_TOOL_LIBRARY"] = folder
        for check in (check_presets, check_templates):
            try:
                check()
            except Exception as exc:
                traceback.print_exc()
                _print(False, "%s raised %s" % (check.__name__, exc))
            for doc in list(App.listDocuments()):
                App.closeDocument(doc)
    print("templates check done %d" % _count[0], flush=True)


def check_presets():
    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core
    from fission180 import manufacture_tools as lib

    cut = {"spindle_speed": 9000.0, "cutting_feed": 400.0, "plunge_feed": 80.0, "stepdown": 1.0}
    tool = lib.save_tool("local:Local", core.make_tool("flat", 6))
    doc, body = make_doc(part_shape(), "Presets")
    floor = faces(
        body.Shape, lambda f: abs(f.BoundBox.ZMin - 12) < 1e-6 and f.BoundBox.ZLength < 1e-6
    )
    setup = cam.create_setup(doc, {"stock": {"side": 3, "top": 1, "bottom": 0}})
    pocket = [(body, floor[0])]
    op = cam.add_operation(setup, "pocket2d", pocket, {"tool": tool})
    _print(cam.generate([op]) == {}, "a pocket")
    _print(cam.state(op) == "valid", "its toolpath is up to date", cam.state(op))

    made = core.add_preset(tool, "Birch", cut)
    _print(lib.keep_presets(made) == "Local", "the preset goes to the tool's library")
    kept = lib.find("local:Local", tool["id"])
    _print([r["name"] for r in kept["presets"]] == ["Birch"], "it is in the file", kept["presets"])
    _print(kept["cutting"] == tool["cutting"], "the tool's own data is as it was")
    options = cam.op_data(op)["options"]
    options["tool"] = made
    cam.update_operation(op, options=options)
    _print(cam.state(op) == "valid", "a preset more makes no toolpath old", cam.state(op))
    options["tool"] = core.with_preset(made, "own:Birch")
    cam.update_operation(op, options=options)
    _print(cam.state(op) == "stale", "another preset in use does", cam.state(op))
    _print(cam.generate([op]) == {}, "made with the preset")
    speeds = {round(s["feed"]) for s in cam.segments(op) if s["kind"] == "cut"}
    _print(400 in speeds, "it cuts at the preset's feed", speeds)
    text = cam.toolpath(op)
    _print(text and cam.op_data(op)["options"]["tool"]["preset"] == "own:Birch", "it is kept")

    # a sample tool: its library cannot be changed, the design's own list has the preset
    sample = lib.tools("sample:mm")[3]
    _print(lib.keep_presets(core.add_preset(sample, "Oak", cut)) == "", "a sample stays as it is")
    first = cam.add_operation(setup, "contour2d", [], {"tool": sample})
    second = cam.add_operation(setup, "contour2d", [], {"tool": core.add_preset(sample, "Oak", cut)})
    found = lib.find("document", sample["id"], doc)
    _print([r["name"] for r in found["presets"]] == ["Oak"], "in the design's list", found["presets"])
    _print(cam.op_data(first)["options"]["tool"]["presets"] == [], "the first is not changed")
    path = os.path.join(tempfile.gettempdir(), "presets_%d.FCStd" % os.getpid())
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    ops = cam.operations(cam.setups(doc)[0])
    _print(
        core.own_preset(cam.op_data(ops[0])["options"]["tool"], "own:Birch") is not None,
        "saved and opened again: still there",
    )
    _print(cam.state(ops[0]) == "valid", "and the toolpath is up to date", cam.state(ops[0]))
    _print(len(ops) == 3 and second is not None, "all operations", len(ops))
    os.remove(path)


def check_templates():
    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core
    from fission180 import manufacture_templates as templates

    doc, body = make_doc(part_shape(), "Templates")
    floor = faces(
        body.Shape, lambda f: abs(f.BoundBox.ZMin - 12) < 1e-6 and f.BoundBox.ZLength < 1e-6
    )
    setup = cam.create_setup(doc, {"stock": {"side": 3, "top": 1, "bottom": 0}})
    rough = cam.add_operation(
        setup,
        "pocket2d",
        [(body, floor[0])],
        {
            "tool": core.make_tool("flat", 8, number=7),
            "passes": {"multiple_depths": True, "stepdown": 1.5, "stepover": 3.0},
            "linking": {"ramp": "helix", "ramp_angle": 4.0},
            "feeds": {"cutting_feed": 321.0},
        },
        label="Rough it",
    )
    outline = cam.add_operation(
        setup,
        "contour2d",
        [],
        {
            "tool": core.make_tool("flat", 6),
            "geometry": {"tabs": {"on": True, "positioning": "points", "points": [[1.0, 2.0]]}},
            "linking": {"entry_points": [[3.0, 4.0]]},
        },
    )
    _print(templates.names() == [], "no template yet", templates.names())
    rows = templates.of_operations([rough, outline])
    _print(templates.save(" Wooden box ", rows) == "Wooden box", "kept under its name")
    _print(templates.names() == ["Wooden box"], "it is in the list", templates.names())
    _print(refused(lambda: templates.save("Wooden box", rows), "already"), "no name twice")
    _print(templates.save("Wooden box", rows, replace=True) == "Wooden box", "replaced when asked")
    _print(refused(lambda: templates.save(" ", rows), "name"), "a name is needed")
    _print(refused(lambda: templates.save("Empty", []), "operations"), "operations are needed")
    kept = templates.load("Wooden box")
    _print([r["kind"] for r in kept] == ["pocket2d", "contour2d"], "both operations")
    _print(kept[1]["options"]["geometry"]["tabs"]["points"] == [], "no places of this part")
    _print(kept[1]["options"]["geometry"]["tabs"]["on"] is True, "its tabs stay on")
    _print(kept[1]["options"]["linking"]["entry_points"] == [], "no entry points of this part")
    said = templates.describe(kept)
    _print(said[0].startswith("Rough it: #7"), "a line for each", said)

    # another part, thicker; the template's operations there in one step
    import Part

    block = Part.makeBox(60, 50, 30).cut(Part.makeBox(40, 30, 9, App.Vector(10, 10, 21)))
    other, plate = make_doc(block, "Other")
    other.UndoMode = 1
    there = cam.create_setup(other, {"stock": {"side": 2, "top": 1, "bottom": 0}})
    other.openTransaction("New from Template")
    made = templates.use("Wooden box", there)
    other.commitTransaction()
    _print([o.Label for o in cam.operations(there)][:1] == ["Pocket1"] or len(made) == 2, "made")
    data = cam.op_data(made[0])
    _print(
        data["options"]["passes"] == cam.op_data(rough)["options"]["passes"]
        and data["options"]["linking"] == cam.op_data(rough)["options"]["linking"]
        and data["options"]["feeds"] == cam.op_data(rough)["options"]["feeds"]
        and data["options"]["tool"] == cam.op_data(rough)["options"]["tool"],
        "every setting is the template's",
    )
    _print(cam.op_picks(made[0]) == [], "nothing is picked yet")
    errors = cam.generate([made[0]])
    _print("Nothing is selected" in str(errors), "it asks for its geometry", errors)
    floor = faces(
        plate.Shape, lambda f: abs(f.BoundBox.ZMin - 21) < 1e-6 and f.BoundBox.ZLength < 1e-6
    )
    cam.update_operation(made[0], refs=[(plate, floor[0])])
    _print(cam.generate([made[0]]) == {}, "with a face picked it cuts")
    stats, play, compared = simulate(cam, there, [made[0]])
    _print(stats["collisions"] == 0, "no quick move through material", play.collisions[:2])
    _print(compared["gouges"]["cells"] == 0, "nothing cut into the part", compared["gouges"])
    other.undo()
    _print(cam.operations(cam.setups(other)[0]) == [], "one Undo takes them all away")

    _print(templates.rename("Wooden box", "Tray") == "Tray", "renamed")
    templates.save("Box", rows)
    _print(refused(lambda: templates.rename("Tray", "Box"), "already"), "not onto another")
    _print(templates.names() == ["Box", "Tray"], "both", templates.names())
    templates.delete("Box")
    _print(templates.names() == ["Tray"], "one deleted", templates.names())
    with open(os.path.join(templates.folder(), "Broken.json"), "w") as handle:
        handle.write("{")
    _print(refused(lambda: templates.load("Broken"), "could not be read"), "a broken file says so")
    _print(refused(lambda: templates.load("Nothing"), "could not be read"), "so does none")

    from fission180.ai.ops import manufacture_ops as ops

    ops._ways("pocket2d", {"passes": {"direction": "conventional"}})
    try:
        ops._ways("adaptive2d", {"passes": {"direction": "conventional"}})
        said = ""
    except ops.BuildError as exc:
        said = str(exc)
    _print("always climb mills" in said, "an AI that asks an Adaptive for the other way is told", said)
