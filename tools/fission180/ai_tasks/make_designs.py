# SPDX-License-Identifier: LGPL-2.1-or-later
"""Makes the designs three tasks start from (data/*.FCStd), with Fission 180's own tools:

    freecadcmd -c "import sys; sys.path.insert(0, 'tools/fission180'); \
from ai_tasks import make_designs; make_designs.main()"

They are kept as files so that every version of Fission 180 starts from the same design."""

import os

import FreeCAD as App

os.environ["FISSION180_AI_NAMES"] = "off"

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
UP = {"type": "line", "parallel": [0, 0, 1], "on_faces": {"type": "plane"}}


def run(name, args):
    from fission180.ai import headless

    answer = headless.call(name, args)
    if answer["is_error"]:
        raise RuntimeError("%s: %s" % (name, answer["text"]))
    return answer["text"]


def mounting_block():
    """60 x 30 x 20, two 5.5 mm holes 10 mm from the ends, corners of 4 mm, a slot below. The
    holes are measured from the left end: the right one does not follow a longer block."""
    run("new_design", {"name": "Mounting block"})
    run(
        "create_sketch",
        {
            "plane": "XY",
            "geometry": [{"rect": [0, 0, 60, 30], "name": "block"}],
            "name": "Block outline",
        },
    )
    run("extrude", {"profile": "Sketch1", "distance": 20, "name": "Block"})
    run(
        "create_sketch",
        {
            "plane": "XY",
            "offset": 20,
            "name": "Hole centres",
            "geometry": [
                {"circle": [10, 15, 2.75], "name": "left"},
                {"circle": [50, 15, 2.75], "name": "right"},
            ],
        },
    )
    run("hole", {"sketch": "Sketch2", "diameter": 5.5, "through_all": True})
    run("fillet", {"edges": dict(UP, count=4), "radius": 4})
    run(
        "chamfer",
        {"edges": {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4}, "distance": 1},
    )


def stepped_plate():
    """100 x 60 x 12 with a step of 40 x 60 to 24 mm high, two 8 mm holes and a slot."""
    run("new_design", {"name": "Stepped plate"})
    run(
        "create_sketch",
        {
            "plane": "XZ",
            "name": "Side",
            "geometry": [{"polyline": [[0, 0], [100, 0], [100, 12], [40, 12], [40, 24], [0, 24]]}],
        },
    )
    run("extrude", {"profile": "Sketch1", "distance": 60, "name": "Plate"})
    run(
        "create_sketch",
        {
            "plane": "XY",
            "offset": 12,
            "name": "Hole centres",
            "geometry": [{"circle": [80, 15, 4]}, {"circle": [80, 45, 4]}],
        },
    )
    run("hole", {"sketch": "Sketch2", "diameter": 8, "through_all": True})


def cover_plate():
    """80 x 60 x 15 with corners of 25 mm and a hole in the middle, then made 40 wide by its
    sketch alone: 25 mm no longer fits, and the hole stands 10 mm off the middle."""
    run("new_design", {"name": "Cover plate"})
    run(
        "create_sketch",
        {
            "plane": "XY",
            "geometry": [{"rect": [0, 0, 80, 60], "name": "plate"}],
            "name": "Plate outline",
        },
    )
    run("extrude", {"profile": "Sketch1", "distance": 15, "name": "Plate"})
    run(
        "create_sketch",
        {
            "plane": "XY",
            "offset": 15,
            "name": "Hole centre",
            "geometry": [{"circle": [40, 30, 6], "name": "middle"}],
        },
    )
    run("hole", {"sketch": "Sketch2", "diameter": 12, "through_all": True})
    run("fillet", {"edges": dict(UP, count=4), "radius": 25})
    doc = App.ActiveDocument
    for sketch in doc.findObjects("Sketcher::SketchObject"):
        for index, c in enumerate(sketch.Constraints):
            if c.Type == "DistanceY" and abs(c.Value - 60) < 1e-6:
                sketch.setDatum(index, App.Units.Quantity("40 mm"))
    doc.recompute()


def main():
    os.makedirs(DATA, exist_ok=True)
    for make in (mounting_block, stepped_plate, cover_plate):
        make()
        doc = App.ActiveDocument
        path = os.path.join(DATA, doc.Label + ".FCStd")
        if os.path.exists(path):
            os.remove(path)
        doc.saveAs(path)
        print("[Fission 180] %s: %d bytes" % (path, os.path.getsize(path)))
        for obj in doc.Objects:
            if "Invalid" in obj.State or "Touched" in obj.State:
                print("[Fission 180]   %s (%s): %s" % (obj.Name, obj.Label, obj.State))
        print(run("get_timeline", {}))
        App.closeDocument(doc.Name)
