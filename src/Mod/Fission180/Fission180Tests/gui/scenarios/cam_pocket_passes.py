# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE > 2D Pocket and 2D Contour: the finishing and rest options of their dialogs.

A plate with a pocket 40 x 30 (cam_steps).
A  2D Pocket with a 12 mm mill: Keep Tool Down is on and the way down a helix; a finishing pass
   asks for its stepover, and can be repeated.
B  2D Pocket again with a 3 mm mill, Rest Machining: the Tool Diameter before is filled in (12 mm)
   and the toolpath is only in the corners.
C  2D Contour: Roughing Passes, Use Even Stepdowns and Finish Only at Final Depth show the fields
   they need, and are kept in the operation."""

import FreeCAD as App
from Fission180Tests.gui import cam_steps as cam
from Fission180Tests.gui import harness as h

METRIC = "Fission 180 Samples (Metric)"


def a_enter():
    cam.cam().create_setup(cam.doc(), {})
    h.check("Manufacture", cam.enter())
    h.check("2D > 2D Pocket", cam.menu_item("2D", "2D Pocket"))


a_enter.done = lambda: cam.panel() is not None
a_enter.done_what = "the 2D Pocket dialog is open"


def a_tool():
    h.check("the 12 mm flat end mill", cam.select_tool("12 mm flat end mill", METRIC))
    cam.tab("Geometry")
    h.check("no tool before asked for", not cam.field("rest_diameter").isVisible())
    h.click(App.Vector(30, 30, 5))


a_tool.done = lambda: len(cam.panel().box_picks[0]) == 1
a_tool.done_what = "the pocket's floor is picked"


def a_passes():
    cam.tab("Linking")
    h.check("Keep Tool Down is on", cam.value("keep_down") is True)
    h.check("down on a helix", cam.value("ramp") == "helix", cam.value("ramp"))
    cam.tab("Passes")
    h.check("no finishing, no stepover for it", not cam.field("finishing_stepover").isVisible())
    cam.type_number("finishing_passes", "1")
    h.check("a finishing pass has its stepover", cam.field("finishing_stepover").isVisible())
    h.check("and can be repeated", cam.field("repeat_finish").isVisible())
    h.shot("cam_pocket_finishing")
    cam.ok()


a_passes.done = lambda: cam.panel() is None and cam.generated()
a_passes.done_what = "the toolpath is made"


def b_open():
    h.check("the pocket is made", cam.state("2D Pocket1") == "valid", cam.state("2D Pocket1"))
    h.check("2D > 2D Pocket", cam.menu_item("2D", "2D Pocket"))


b_open.done = lambda: cam.panel() is not None
b_open.done_what = "the 2D Pocket dialog is open"


def b_tool():
    h.check("the 3 mm flat end mill", cam.select_tool("3 mm flat end mill", METRIC))
    cam.tab("Geometry")
    h.click(App.Vector(30, 30, 5))


b_tool.done = lambda: len(cam.panel().box_picks[0]) == 1
b_tool.done_what = "the pocket's floor is picked"


def b_rest():
    cam.tick("rest")
    h.check("the tool before is asked for", cam.field("rest_diameter").isVisible())
    h.check("and known", abs(cam.value("rest_diameter") - 12.0) < 1e-6, cam.value("rest_diameter"))
    h.shot("cam_pocket_rest")
    cam.ok()


b_rest.done = lambda: cam.panel() is None and cam.generated()
b_rest.done_what = "the toolpath is made"


def b_corners():
    h.check("the rest is made", cam.state("2D Pocket2") == "valid", cam.state("2D Pocket2"))
    op = cam.op("2D Pocket2")
    middle = 0
    frame = cam.cam().frame(cam.setup()).placement
    for seg in cam.cam().segments(op):
        if seg["kind"] == "rapid":
            continue
        for x, y, z in seg["points"]:
            p = frame.multVec(App.Vector(x, y, z))
            middle += 25.0 < p.x < 35.0 or 25.0 < p.y < 35.0
    h.check("only the corners are cut", middle == 0, middle)
    h.shot("cam_pocket_corners")
    h.check("2D > 2D Contour", cam.menu_item("2D", "2D Contour"))


b_corners.done = lambda: cam.panel() is not None
b_corners.done_what = "the 2D Contour dialog is open"


def c_fields():
    h.check("the 6 mm flat end mill", cam.select_tool("6 mm flat end mill", METRIC))
    cam.tab("Passes")
    hidden = ("roughing_stepover", "roughing_count", "even_stepdowns", "finish_final")
    h.check("nothing asked yet", not any(cam.field(k).isVisible() for k in hidden))
    cam.tick("roughing_passes")
    cam.tick("multiple_depths")
    h.check("their fields are shown", all(cam.field(k).isVisible() for k in hidden))
    h.check("no finishing stepover yet", not cam.field("finishing_stepover").isVisible())
    cam.tick("finish_final")
    h.check("now what it leaves", cam.field("finishing_stepover").isVisible())
    cam.tick("even_stepdowns")
    cam.type_number("roughing_count", "2")
    h.shot("cam_contour_passes")
    cam.panel().accept()


def c_refused():
    h.check("no contour picked: it says so", cam.panel() is not None, cam.message())
    cam.tab("Geometry")
    h.click(App.Vector(55, 30, 10))


c_refused.done = lambda: len(cam.panel().box_picks[0]) == 1
c_refused.done_what = "the top is picked"


def c_ok():
    cam.ok()


c_ok.done = lambda: cam.panel() is None and cam.generated()
c_ok.done_what = "the toolpath is made"


def c_kept():
    h.check("the contour is made", cam.state("2D Contour1") == "valid", cam.state("2D Contour1"))
    passes = cam.cam().op_data(cam.op("2D Contour1"))["options"]["passes"]
    kept = [passes[k] for k in ("roughing_passes", "roughing_count", "finish_final")]
    h.check("its passes are kept", kept == [True, 2, True], kept)
    h.check("even stepdowns too", passes["even_stepdowns"] is True)


h.run(
    "cam_pocket_passes",
    [
        cam.new_plate("CamPocketPasses"),
        a_enter,
        a_tool,
        a_passes,
        b_open,
        b_tool,
        b_rest,
        b_corners,
        c_fields,
        c_refused,
        c_ok,
        c_kept,
    ],
    paced_by="state",
)
