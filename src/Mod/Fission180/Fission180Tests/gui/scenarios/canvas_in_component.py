# SPDX-License-Identifier: LGPL-2.1-or-later
"""Canvas on a face of a body inside a moved and turned component (insert / export hunt,
2026-12-18), only real input after the set-up. The canvas's plane was worked out from the
face in its body's own coordinates, so it stood where the face would be with the component
at the origin: here 85 mm away from the part, in the air. And it stood at the design's root:
moving the component left it behind (Fusion keeps a canvas in its component's Canvases
folder, and it moves with the component).

Set-up (script): a component "Holder" placed at (100, 0, 0), turned 90 degrees about Z,
holding a box 0..40 x 0..30 x 10 in its own coordinates: in the design its top face is the
rectangle 70..100 x 0..40 at z 10, its middle (85, 20, 10).

A  INSERT > Canvas with the picture, click the box's top face: the canvas lies on that face,
   centred on its middle (85, 20, 10), facing up.
B  X Distance 5: it moves 5 mm along the face (it stays at z 10). OK: kept.
C  Double-click the canvas in the browser (Edit Canvas): it is where B left it. Cancel.
D  The canvas belongs to Holder (in its Canvases folder). Holder's row, M, X Distance 50,
   OK: the canvas moved 50 in X with it, still on the face.
"""

import FreeCAD as App

from Fission180Tests.gui import book_components_steps as bc
from Fission180Tests.gui import component2_steps as c2
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import timeline_input as tl

V = App.Vector
FACE_MIDDLE = V(85, 20, 10)
state = {}


def canvas():
    found = i.canvases()
    return found[0] if found else None


def where(obj):
    """The canvas's place in the design (it sits in its component)."""
    return obj.getGlobalPlacement()


def setup():
    comp = bc.new_component("Holder")
    comp.Placement = App.Placement(V(100, 0, 0), App.Rotation(V(0, 0, 1), 90))
    bc.add_box(comp, (0, 0, 40, 30), 10)
    App.ActiveDocument.recompute()
    h.fit()


# -- A --------------------------------------------------------------------------------------------
def a_open():
    i.use_file(i.fixture("canvas.png"))
    h.fit()
    h.ribbon("Canvas")


a_open.done = lambda: i.panel() is not None
a_open.done_what = "the Canvas dialog"


def a_click_face():
    h.click(V(80, 25, 10))


a_click_face.done = lambda: canvas() is not None
a_click_face.done_what = "a canvas"


def a_check():
    c = canvas()
    h.check(
        "A centred on the face's middle (85, 20, 10)",
        (where(c).Base - FACE_MIDDLE).Length < 1e-6,
        where(c).Base,
    )
    normal = where(c).Rotation.multVec(V(0, 0, 1))
    h.check("A lying on the face, facing up", abs(normal.z - 1) < 1e-9, normal)
    h.shot("A-canvas")


# -- B --------------------------------------------------------------------------------------------
def b_offset():
    i.type_value(i.panel().dx, "5")


def b_check():
    c = canvas()
    base = where(c).Base
    h.check(
        "B X Distance 5: 5 mm along the face, still on it",
        abs((base - FACE_MIDDLE).Length - 5) < 1e-6 and abs(base.z - 10) < 1e-6,
        base,
    )
    state["base"] = V(base)
    h.task_button("OK")


b_check.done = lambda: i.panel() is None
b_check.done_what = "the dialog closed"


# -- C --------------------------------------------------------------------------------------------
def c_edit():
    h.check("the browser has the canvas", tl.double_click_row(canvas().Label))


c_edit.done = lambda: i.panel() is not None
c_edit.done_what = "Edit Canvas"


def c_check():
    c = canvas()
    h.check(
        "C Edit Canvas: where B left it",
        (where(c).Base - state["base"]).Length < 1e-6,
        (where(c).Base, state["base"]),
    )
    h.task_button("Cancel")


c_check.done = lambda: i.panel() is None
c_check.done_what = "the dialog closed"


def c_after():
    c = canvas()
    h.check("C Cancel: unchanged", (where(c).Base - state["base"]).Length < 1e-6, where(c).Base)


# -- D --------------------------------------------------------------------------------------------
def holder():
    from fission180 import components

    found = [x for x in components.list_components(App.ActiveDocument) if x.Label == "Holder"]
    return found[0] if found else None


def d_belongs():
    from fission180 import components

    c = canvas()
    owner = components.component_of(c)
    h.check("D the canvas belongs to Holder", owner is holder(), owner and owner.Label)
    h.click_empty()
    tl.click_row("Holder")
    h.press("m")


d_belongs.done = lambda: c2.component_panel() is not None
d_belongs.done_what = "the Move dialog on Holder"


def d_move():
    c2.type_value(c2.component_panel(), "dx", "50")


def d_ok():
    h.task_button("OK")


d_ok.done = lambda: i.panel() is None
d_ok.done_what = "the dialog closed"


def d_check():
    c = canvas()
    want = state["base"] + V(50, 0, 0)
    h.check(
        "D the canvas moved 50 in X with Holder",
        (where(c).Base - want).Length < 1e-6,
        (where(c).Base, want),
    )
    h.shot("end")


h.run(
    "canvas_in_component",
    [i.new_design("CanvasInComponent"), setup]
    + [a_open, a_click_face, a_check, b_offset, b_check, c_edit, c_check, c_after]
    + [d_belongs, d_move, d_ok, d_check],
    paced_by="state",
)
