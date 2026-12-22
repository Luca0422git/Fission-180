# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE on a sketch: a small sign, the job a hobby router sees most.

A board 120 x 40 x 12 with a sketch on its top: the text "Ag8" and a rounded frame round it; the
sketch is hidden, as Extrude leaves one.
A  In MANUFACTURE the browser's Models > Sketches shows it by its eye (and not in the undo list).
B  2D > Engrave with a 90 degree chamfer mill of 6 mm: a click on a letter takes the whole text;
   V-Carve is ticked. OK: the V-carve is inside the letters, nothing outside.
C  2D > Trace with a 3 mm mill: a click on one line of the frame takes the whole frame.
D  Editing the text in the design makes the engraving out of date, not the frame's.
E  The Preset (Tool tab) fills the speeds for the wood and stays for the next tool; a Setup's
   Machine brings its limits, and the speeds of its tools stay inside them."""

import FreeCAD as App
import FreeCADGui as Gui
import Part
from Fission180Tests.gui import cam_steps as cam
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plastic2_steps as p2

METRIC = "Fission 180 Samples (Metric)"
V = App.Vector
state = {}


def new_sign():
    from fission180 import text

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("CamSign")
    body = doc.addObject("PartDesign::Body", "Body")
    body.Label = "Board"
    base = doc.addObject("Part::Feature", "Base")
    base.Shape = Part.makeBox(120, 40, 12)
    body.BaseFeature = base
    base.ViewObject.Visibility = False
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    sketch.Label = "Lettering"
    sketch.Placement = App.Placement(V(0, 0, 12), App.Rotation())
    frame = [(5, 5), (115, 5), (115, 35), (5, 35)]
    for a, b in zip(frame, frame[1:] + frame[:1]):
        sketch.addGeometry(Part.LineSegment(V(*a, 0), V(*b, 0)), False)
    doc.recompute()
    spec = text.default_spec()
    spec.update(text="Ag8", height=20.0, corner=(20.0, 8.0), width=80.0, frame_height=26.0)
    state["text"] = text.make(sketch, spec)
    doc.recompute()
    state["sketch"] = sketch
    sketch.ViewObject.Visibility = False
    state["text"].ViewObject.Visibility = False
    h.fit()


# -- A --------------------------------------------------------------------------------------------
def a_enter():
    cam.cam().create_setup(cam.doc(), {})
    h.check("Manufacture", cam.enter())
    Gui.ActiveDocument.ActiveView.viewTop()
    Gui.ActiveDocument.ActiveView.fitAll()


def a_eye():
    h.check("the sketch is hidden", not state["sketch"].ViewObject.Visibility)
    h.check("the eye of Models > Sketches > Lettering", p2.click_eye("Lettering"))


a_eye.done = lambda: state["sketch"].ViewObject.Visibility
a_eye.done_what = "the sketch is shown"


def a_shown():
    h.check("its text is shown with it", state["text"].ViewObject.Visibility)
    h.check("2D > Engrave", cam.menu_item("2D", "Engrave"))


a_shown.done = lambda: cam.panel() is not None
a_shown.done_what = "the Engrave dialog is open"


# -- B --------------------------------------------------------------------------------------------
def on_letter():
    """A point in the ink of the second letter."""
    from fission180 import manufacture_curves, manufacture_regions

    shape = manufacture_curves.global_shape(state["text"])
    return manufacture_regions._point_in(shape.Faces[1])


def b_tool():
    h.check("the 6 mm chamfer mill", cam.select_tool("6 mm chamfer mill", METRIC))
    cam.tab("Geometry")
    h.click(on_letter())


b_tool.done = lambda: len(cam.panel().box_picks[0]) == 1
b_tool.done_what = "the text is picked"


def b_picked():
    h.check("the whole text", cam.box_text("geometry") == "1 text", cam.box_text("geometry"))
    cam.tab("Tool")
    own = (cam.value("feed_spindle_speed"), cam.value("feed_cutting_feed"))
    cam.choose("preset", "Hardwood")
    cut = (cam.value("feed_spindle_speed"), cam.value("feed_cutting_feed"))
    h.check("Preset fills the speeds", cut != own and cut[0] == 18000, (own, cut))
    cam.choose("preset", "The tool's own")
    back = (cam.value("feed_spindle_speed"), cam.value("feed_cutting_feed"))
    h.check("and the tool's own come back", back == own, (own, back))
    cam.choose("preset", "Hardwood")
    h.shot("cam_sign_preset")
    cam.tab("Passes")
    h.check("V-Carve is on", cam.value("v_carve") is True)
    h.shot("cam_sign_engrave")
    cam.ok()


b_picked.done = lambda: cam.panel() is None and cam.generated()
b_picked.done_what = "the toolpath is made"


def b_carved():
    op = cam.op("Engrave1")
    h.check("Engrave1 has a toolpath", cam.state("Engrave1") == "valid", cam.cam().result(op))
    from fission180 import manufacture_curves

    placement = cam.cam().frame(cam.setup()).placement
    letters = manufacture_curves.global_shape(state["text"])
    outside, deepest = 0, 0.0
    for seg in cam.cam().segments(op):
        for x, y, z in seg["points"]:
            point = placement.multVec(V(x, y, z))
            if point.z < 12.0 - 1e-3:
                deepest = max(deepest, 12.0 - point.z)
                on = Part.Vertex(V(point.x, point.y, 12.0))
                outside += letters.distToShape(on)[0] > 0.01
    h.check("the tip stays in the letters", outside == 0, outside)
    h.check("and goes down in their middle", 0.8 < deepest <= 2.001, deepest)
    h.shot("cam_sign_carved")
    h.check("2D > Trace", cam.menu_item("2D", "Trace"))


b_carved.done = lambda: cam.panel() is not None
b_carved.done_what = "the Trace dialog is open"


# -- C --------------------------------------------------------------------------------------------
def c_tool():
    h.check("the 3 mm flat end mill", cam.select_tool("3 mm flat end mill", METRIC))
    h.check("the preset stays for this tool", cam.value("preset") == "hardwood")
    h.check(
        "with its own speeds", cam.value("stepdown") == 1.05 or "stepdown" not in cam.panel().inputs
    )
    cam.tab("Geometry")
    h.click_edge(V(60, 5, 12))


c_tool.done = lambda: len(cam.panel().box_picks[0]) == 4
c_tool.done_what = "the frame is picked, all four lines"


def c_ok():
    h.check("four curves", cam.box_text("geometry") == "4 edges", cam.box_text("geometry"))
    cam.ok()


c_ok.done = lambda: cam.panel() is None and cam.generated()
c_ok.done_what = "the toolpath is made"


def c_traced():
    h.check("Trace1 has a toolpath", cam.state("Trace1") == "valid")
    length = cam.stats("Trace1")["cut_length"]
    h.check("round the frame once: 280 mm and the way down", 280.0 <= length < 300.0, length)


# -- D --------------------------------------------------------------------------------------------
def d_edit():
    doc = cam.doc()
    doc.openTransaction("Edit Text")
    state["text"].Text = "Ag9"
    doc.recompute()
    doc.commitTransaction()


def d_stale():
    h.check("the engraving needs making again", cam.state("Engrave1") == "stale")
    h.check("the frame does not", cam.state("Trace1") == "valid", cam.state("Trace1"))
    h.check("SETUP > New Setup", cam.menu_item("SETUP", "New Setup"))


d_stale.done = lambda: cam.panel() is not None
d_stale.done_what = "the Setup dialog is open"


# -- E --------------------------------------------------------------------------------------------
def e_machine():
    cam.tab("Setup")
    h.check("no machine, no limits asked", not cam.field("max_spindle").isVisible())
    cam.choose("machine", "Small engraver")
    h.check("its limits are shown", cam.field("max_spindle").isVisible())
    h.check("10000 rpm", cam.value("max_spindle") == 10000, cam.value("max_spindle"))
    cam.type_number("max_feed", "800")


def e_fits():
    field = cam.field("orientation")
    h.check(
        "the rows keep their height",
        field.height() >= field.minimumSizeHint().height(),
        (field.height(), field.minimumSizeHint().height()),
    )
    h.shot("cam_sign_machine")
    cam.ok()


e_fits.done = lambda: cam.panel() is None and len(cam.setups()) == 2
e_fits.done_what = "the second setup is made"


def e_kept():
    machine = cam.cam().setup_options(cam.setup())["machine"]
    h.check(
        "the machine is kept",
        (machine["kind"], machine["max_feed"]) == ("engraver", 800.0),
        machine,
    )
    h.check("2D > Trace", cam.menu_item("2D", "Trace"))


e_kept.done = lambda: cam.panel() is not None
e_kept.done_what = "the Trace dialog is open"


def e_inside():
    h.check("the 3 mm flat end mill", cam.select_tool("3 mm flat end mill", METRIC))
    speed, feed = cam.value("feed_spindle_speed"), cam.value("feed_cutting_feed")
    h.check("the speeds stay in the machine's reach", speed <= 10000 and feed <= 800, (speed, feed))
    cam.cancel()


h.run(
    "cam_sign",
    [
        new_sign,
        a_enter,
        a_eye,
        a_shown,
        b_tool,
        b_picked,
        b_carved,
        c_tool,
        c_ok,
        c_traced,
        d_edit,
        d_stale,
        e_machine,
        e_fits,
        e_kept,
        e_inside,
    ],
    paced_by="state",
)
