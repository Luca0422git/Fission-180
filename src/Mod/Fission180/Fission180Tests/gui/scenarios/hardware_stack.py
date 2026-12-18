# SPDX-License-Identifier: LGPL-2.1-or-later
"""INSERT > Hardware on a screw and on a sketch point, the part under the pointer before the
click, and Duplicate With Joints of a screw put in by Hardware: only real input in the
dialogs (known issues fixed in 0.1.0-beta.4.5.x; docs/fission180/parity/hardware.md).

Set-up (code): two plates as bodies, Top (z 0..5) on Bottom (z -3..0), 60 x 20, with three
3.4 mm holes through both at x = 10, 30, 50 (y = 10); an M3 x 12 socket head cap screw put
by Hardware on the first hole, with its rigid joint; a sketch on Top's face with a point at
(40, 14).

A  Hardware...: the pointer over Top's face shows a see-through screw standing there, which
   follows the pointer; over the second hole's rim it stands on the hole's axis (M3, the
   hole's size); off the plates it goes. Cancel: nothing made.
B  Hardware..., Washer, the pointer over the screw's head: the washer shows under the head; a
   click on the head puts an M3 washer there (z 5..5.5) and the screw moves out 0.5 mm (Fusion's
   top stack); On the screw > At the end takes it past the plates (z -3.5..-3), the screw back
   in. OK: jointed to the screw.
C  Hardware..., Nut, a click on the head: the nut goes against the washer (z -5.9..-3.5). OK.
   One Undo takes the nut away, Redo brings it back. Hardware..., Washer, a click on the head:
   a second washer under the head, the screw out again, the nut where it was. OK. Its
   component deleted in the browser (Delete key): the screw back in; one Undo brings both
   back, Redo takes both away, Undo again.
D  Hardware..., Screw, a click on the sketch point: the screw stands on it with its hole
   made, jointed to the point. OK.
E  The screw, its two washers and the nut picked in the browser, ASSEMBLE > Duplicate With
   Joints, a click beside the second hole: a copy of each, at the second hole as the originals
   at the first, a joint for each. OK.
F  Saved, closed and opened again: the parts and joints as they were.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import bodies_steps as bs
from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as tl
from Fission180Tests.gui import vex_steps as vx

V = App.Vector
S = {}
HOLES = (10.0, 30.0, 50.0)
POINT = V(40, 14, 5)
AIM = 6  # pixels around a point looked at for the element wanted


def panel():
    from fission180 import hardware_ui

    p = hardware_ui.HardwarePanel.last
    return p if p is not None and not p._closed else None


def dup_panel():
    from fission180 import duplicate_joints_ui

    p = duplicate_joints_ui.DuplicatePanel.last
    return None if p is None or p._closed else p


def steps_of(kind):
    from fission180 import hardware

    doc = App.ActiveDocument
    return [s for s in hardware.steps(doc) if hardware.load_meta(s)["options"]["kind"] == kind]


def zrange(step):
    from fission180 import hardware

    shape = step.Shape.copy()
    shape.transformShape(hardware.component_of(step).getGlobalPlacement().toMatrix())
    box = shape.BoundBox
    return [round(v, 4) for v in (box.Center.x, box.Center.y, box.ZMin, box.ZMax)]


def part_box(part):
    from fission180 import components

    box = None
    for body in components.bodies_in(part.Document, part):
        shape = body.Shape.copy()
        parent = body.getParentGeoFeatureGroup()
        if parent is not None:
            shape.transformShape(parent.getGlobalPlacement().toMatrix())
        if box is None:
            box = shape.BoundBox
        else:
            box.add(shape.BoundBox)
    return [round(v, 4) for v in (box.Center.x, box.Center.y, box.ZMin, box.ZMax)]


def shown():
    """(placement, options) of the part under the pointer, or None."""
    p = panel()
    pointer = p.pointer if p is not None else None
    if pointer is None or not pointer.visible():
        return None
    return pointer.shown[2], pointer.shown[3]


def aim(point, accept):
    """The pixel near `point` where the element FreeCAD finds is one `accept(info)` takes
    (a person aims until the edge or point lights up), or None."""
    h.uncover(point)
    widget = h.gl_widget()
    ratio = widget.devicePixelRatioF()
    centre = h.screen_point(point)
    for radius in range(0, AIM + 1):
        for dx in range(-radius, radius + 1):
            for dy in range(-radius, radius + 1):
                if max(abs(dx), abs(dy)) != radius:
                    continue
                qx, qy = centre.x() + dx, centre.y() + dy
                info = h.view().getObjectInfo((qx * ratio, (widget.height() - qy) * ratio))
                if info and accept(info):
                    return QtCore.QPoint(qx, qy)
    return None


def _owner(info):
    doc = App.ActiveDocument
    for key in ("Object", "ParentObject"):
        found = info.get(key)
        obj = doc.getObject(found) if isinstance(found, str) else found
        if obj is not None:
            return obj
    return None


def is_rim(info):
    from fission180 import bodies

    if not str(info.get("Component", "")).startswith("Edge"):
        return False
    obj = _owner(info)
    return obj is not None and (obj is S["top"] or bodies.body_of(obj) is S["top"])


def is_point(info):
    if not str(info.get("Component", "")).startswith("Vertex"):
        return False
    return "Sketch" in str(info.get("Object", "")) + str(info.get("SubName", ""))


# -- set-up ---------------------------------------------------------------------------------------
def _plate(doc, name, z, height):
    import Part

    body = doc.addObject("PartDesign::Body", name)
    shape = Part.makeBox(60, 20, height, V(0, 0, z))
    for x in HOLES:
        shape = shape.cut(Part.makeCylinder(1.7, height, V(x, 10, z)))
    source = doc.addObject("Part::Feature", name + "Shape")
    source.Shape = shape
    base = body.newObject("PartDesign::FeatureBase", "BaseFeature")
    base.BaseFeature = source
    source.Visibility = False
    return body, base


def setup():
    import Part
    import Sketcher

    from fission180 import hardware

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("HardwareStack")
    doc.openTransaction("Set-up")
    S["top"], base = _plate(doc, "Top", 0.0, 5.0)
    S["bottom"], _b = _plate(doc, "Bottom", -3.0, 3.0)
    doc.recompute()
    rim = None
    for i, edge in enumerate(base.Shape.Edges):
        curve = getattr(edge, "Curve", None)
        if curve is not None and curve.TypeId == "Part::GeomCircle":
            if (V(curve.Center) - V(10, 10, 5)).Length < 1e-6:
                rim = "Edge%d" % (i + 1)
    pick = (base, rim, V(10, 10, 5))
    options = hardware.fit_to_place(
        {"standard": "iso4762", "size": "3", "length": 12}, hardware.spot(*pick)
    )
    S["screw"] = hardware.make(doc, pick, options)
    doc.recompute()
    hardware.join(S["screw"])
    sketch = S["top"].newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = [(S["top"].Origin.OriginFeatures[3], "")]
    sketch.MapMode = "FlatFace"
    sketch.AttachmentOffset = App.Placement(V(0, 0, 5), App.Rotation())
    sketch.addGeometry(Part.Point(V(POINT.x, POINT.y, 0)))
    sketch.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, 0, 1, POINT.x))
    sketch.addConstraint(Sketcher.Constraint("DistanceY", -1, 1, 0, 1, POINT.y))
    S["sketch"] = sketch
    doc.commitTransaction()
    doc.recompute()
    sketch.ViewObject.Visibility = True
    S["top"].ViewObject.Visibility = True
    h.view().viewTop()
    vx.fit()
    h.check("the screw is in the first hole", zrange(S["screw"])[:2] == [10.0, 10.0])


def open_hardware():
    h.click_empty()
    bs.menu("INSERT", "Hardware...")


open_hardware.done = lambda: panel() is not None
open_hardware.done_what = "the Hardware dialog is open"


# -- A: the part under the pointer ----------------------------------------------------------------
def a_hover_face():
    p = panel()
    h.check("Hardware open, a screw first", p is not None and p.options["kind"] == "screw")
    h.check("nothing shown before the pointer comes", shown() is None)
    vx.hover(V(22, 4, 5))


def a_follows():
    s = shown()
    ok = s is not None and abs(s[0].Base.x - 22) < 0.6 and abs(s[0].Base.y - 4) < 0.6
    ok = ok and abs(s[0].Base.z - 5) < 1e-6
    h.check("a see-through screw stands under the pointer, on the face", ok, s and s[0])
    S["first"] = s[0] if s else None
    h.check("nothing was made for it", panel().target is None)
    vx.hover(V(45, 17, 5))


def a_followed():
    s = shown()
    ok = s is not None and abs(s[0].Base.x - 45) < 0.6 and abs(s[0].Base.y - 17) < 0.6
    h.check("it follows the pointer", ok, s and s[0])
    pixel = aim(V(30, 10 + 1.7, 5), is_rim)
    h.check("the second hole's rim found under the pointer", pixel is not None)
    if pixel is not None:
        vx.hover_pixel(pixel)


def a_on_hole():
    s = shown()
    ok = s is not None and (s[0].Base - V(30, 10, 5)).Length < 1e-6
    p = panel()
    why = (
        (p.pointer.why, h.under_mouse(V(30, 10 + 1.7, 5))) if p is not None and p.pointer else None
    )
    h.check("over a hole's rim it stands on the hole's axis", ok, s and s[0] or why)
    h.check("in the hole's size, M3", s is not None and s[1]["size"] == "3", s and s[1]["size"])
    vx.hover(V(85, 40, 5))


def a_off():
    h.check("off the plates it goes", shown() is None, shown())
    h.shot("A-preview")
    vx.cancel()


def a_cancelled():
    h.check("Cancel: no new part", panel() is None and len(steps_of("screw")) == 1)
    open_hardware()


# -- B, C: a washer and a nut onto the screw ------------------------------------------------------
def b_washer():
    p = panel()
    if p is not None:
        h.check("Washer", ui.choose(p.kind, "Washer"))


HEAD = V(12, 10, 5 + 3)  # the socket head's top face (M3: 5.5 wide, 3 high)


def b_hover():
    vx.hover(HEAD)


def b_shown():
    s = shown()
    ok = s is not None and (s[0].Base - V(10, 10, 5)).Length < 1e-6
    ok = ok and (s[0].Rotation.multVec(V(0, 0, 1)) - V(0, 0, 1)).Length < 1e-6
    h.check("over the screw's head: the washer shows under the head", ok, s and s[0])
    h.click(HEAD)


def screw_top():
    return zrange(S["screw"])[3]


def b_placed():
    p = panel()
    washers = steps_of("washer")
    h.check("a washer made at once", p is not None and len(washers) == 1, len(washers))
    if washers:
        h.check(
            "M3, under the head, on the plate (0.5 thick)",
            zrange(washers[0]) == [10, 10, 5.0, 5.5],
            zrange(washers[0]),
        )
        h.check("the screw moved out by the washer's thickness", screw_top() == 8.5, screw_top())
        h.check("no hole made", p is not None and not p.make_hole.isChecked())
        h.check(
            "Place on says the screw",
            p is not None and p._place_text().startswith("Screw"),
            p and p._place_text(),
        )
        h.check(
            "On the screw: Under the head",
            p is not None and p.side.isVisible() and p.side.currentData() == "head",
            p and (p.side.isVisible(), p.side.currentData()),
        )
        h.check("At the end", ui.choose(p.side, "At the end"))


def b_at_end():
    washers = steps_of("washer")
    h.check(
        "At the end: the washer against the bottom plate",
        bool(washers) and zrange(washers[0]) == [10, 10, -3.5, -3.0],
        washers and zrange(washers[0]),
    )
    h.check("the screw back in", screw_top() == 8.0, screw_top())
    h.shot("B-washer")
    vx.ok()


def b_joint():
    from fission180 import hardware, joints

    washers = steps_of("washer")
    found = []
    if washers:
        part = hardware.component_of(washers[0])
        screw = hardware.component_of(S["screw"])
        found = [
            j
            for j in joints.joints(App.ActiveDocument)
            if {joints.part1(j), joints.part2(j)} == {part, screw}
        ]
    h.check("OK: the washer is jointed to the screw", len(found) == 1, len(found))
    open_hardware()


def c_nut():
    p = panel()
    if p is not None:
        h.check("Nut", ui.choose(p.kind, "Nut"))


def c_click():
    h.click(HEAD)


def c_placed():
    nuts = steps_of("nut")
    h.check("a nut made", len(nuts) == 1, len(nuts))
    if nuts:
        h.check("against the washer", zrange(nuts[0]) == [10, 10, -5.9, -3.5], zrange(nuts[0]))
    vx.ok()


def c_undo():
    S["joints"] = len(vx.joints_list())
    vx.undo()


def c_undone():
    h.check(
        "one Undo: the nut and its joint are gone",
        not steps_of("nut") and len(vx.joints_list()) == S["joints"] - 1,
    )
    vx.redo()


def c_redone():
    nuts = steps_of("nut")
    h.check("Redo: the nut is back", len(nuts) == 1 and zrange(nuts[0]) == [10, 10, -5.9, -3.5])
    h.check("Redo: its joint too", len(vx.joints_list()) == S["joints"])
    open_hardware()


def c_washer_again():
    p = panel()
    if p is not None:
        h.check("Washer again", ui.choose(p.kind, "Washer"))


def c_head_click():
    h.click(HEAD)


def c_under_head():
    washers = steps_of("washer")
    top = [w for w in washers if zrange(w)[2] >= 5.0]
    h.check(
        "a second washer under the head",
        len(washers) == 2 and len(top) == 1,
        [zrange(w) for w in washers],
    )
    h.check("the screw moved out", screw_top() == 8.5, screw_top())
    h.check("the nut stays on the plates", zrange(steps_of("nut")[0]) == [10, 10, -5.9, -3.5])
    vx.ok()


def c_select_top():
    from fission180 import hardware

    top = [w for w in steps_of("washer") if zrange(w)[2] >= 5.0]
    S["top_washer"] = hardware.component_of(top[0]).Label if top else ""
    h.check("the washer under the head is in the browser", tl.click_row(S["top_washer"]))


def c_delete_top():
    from Fission180Tests.gui import widget_input as w

    w.key(tl.tree(), QtCore.Qt.Key_Delete)


def c_deleted_top():
    washers = steps_of("washer")
    h.check(
        "browser Delete: the washer under the head is gone, the screw back in",
        len(washers) == 1 and screw_top() == 8.0,
        ([zrange(x) for x in washers], screw_top()),
    )
    vx.undo()


def c_undone_top():
    h.check(
        "one Undo: the washer back under the head, the screw out again",
        len(steps_of("washer")) == 2 and screw_top() == 8.5,
        (len(steps_of("washer")), screw_top()),
    )
    vx.redo()


def c_redone_top():
    h.check(
        "Redo: gone again, the screw back in",
        len(steps_of("washer")) == 1 and screw_top() == 8.0,
        (len(steps_of("washer")), screw_top()),
    )
    vx.undo()


def c_kept_top():
    h.check("Undo again: the washer under the head for what follows", screw_top() == 8.5)


# -- D: a sketch point ----------------------------------------------------------------------------
def d_screw():
    p = panel()
    if p is not None:
        h.check("Screw", ui.choose(p.kind, "Screw"))


def d_hover():
    pixel = aim(POINT, is_point)
    h.check("the sketch point found under the pointer", pixel is not None)
    S["pixel"] = pixel
    if pixel is not None:
        widget = h.gl_widget()
        ratio = widget.devicePixelRatioF()
        S["aimed"] = h.view().getObjectInfo(
            (pixel.x() * ratio, (widget.height() - pixel.y()) * ratio)
        )
        vx.hover_pixel(pixel)


def d_click():
    s = shown()
    ok = s is not None and (s[0].Base - POINT).Length < 1e-6
    h.check("the screw shows on the sketch point", ok, s and s[0])
    if S.get("pixel") is not None:
        vx.click_pixel(S["pixel"])


def d_placed():
    from fission180 import hardware

    p = panel()
    target = p.target if p is not None else None
    h.check("a screw made on the point", target is not None, h.state.get("last_click"))
    if target is not None:
        at = hardware.component_of(target).getGlobalPlacement()
        h.check(
            "standing on the point, along the sketch's normal",
            (at.Base - POINT).Length < 1e-6
            and (at.Rotation.multVec(V(0, 0, 1)) - V(0, 0, 1)).Length < 1e-9,
            (at, p.picks, S.get("aimed")),
        )
        h.check("its hole made there", hardware.hole_of(target) is not None)
        h.check(
            "Place on says the sketch point",
            p._place_text().startswith("Sketch point"),
            (p._place_text(), p.picks),
        )
        S["on_point"] = target.Name
    h.shot("D-point")
    vx.ok()


def d_joint():
    from fission180 import hardware, joints

    step = App.ActiveDocument.getObject(S.get("on_point", ""))
    found = []
    if step is not None:
        part = hardware.component_of(step)
        found = [
            j
            for j in joints.joints(App.ActiveDocument)
            if part in (joints.part1(j), joints.part2(j))
        ]
    record = joints._json(found[0], joints.PROPS["snap2"]) if found else {}
    h.check(
        "OK: jointed to the sketch point",
        len(found) == 1 and record.get("kind") == "vertex",
        record,
    )


# -- E: Duplicate With Joints ---------------------------------------------------------------------
def e_pick():
    from fission180 import hardware

    Gui.Selection.clearSelection()
    steps = steps_of("screw")[:1] + steps_of("washer") + steps_of("nut")
    S["originals"] = [hardware.component_of(st) for st in steps]
    labels = [part.Label for part in S["originals"]]
    S["members"] = labels
    bs.click_browser_row(labels[0])
    for label in labels[1:]:
        bs.click_browser_row(label, QtCore.Qt.ControlModifier)


def e_open():
    vx.menu("ASSEMBLE", "Duplicate With Joints")


e_open.done = lambda: dup_panel() is not None
e_open.done_what = "Duplicate With Joints is open"


def e_ready():
    p = dup_panel()
    h.check("Duplicate With Joints open", p is not None)
    if p is None:
        return
    h.check(
        "the screw, its washers and nut picked",
        sorted(m.Label for m in p.members) == sorted(S["members"]),
        [m.Label for m in p.members],
    )
    h.check(
        "the screw's joint taken by itself, the position box waits",
        p.active == "position",
        (p.active, p.info.text()),
    )
    S["joints"] = len(vx.joints_list())
    vx.look_at(V(30, 10, 5), 30.0)
    vx.hover(V(30 + 3.2, 10, 5))


def e_click():
    vx.lit(
        getattr(dup_panel(), "hover", None),
        "beside the second hole",
        ("loop", "circle"),
        V(30, 10, 5),
    )
    h.click(V(30 + 3.2, 10, 5))


def e_copies():
    from fission180 import instances

    p = dup_panel()
    msg = p.info.text() if p is not None else ""
    for part in S["originals"]:
        first = part_box(part)
        want = [first[0] + 20, first[1], first[2], first[3]]
        boxes = [part_box(c) for c in instances.instances_of(part)]
        h.check("a copy of %s at the second hole" % part.Label, boxes == [want], (boxes, want, msg))
    n = len(S["originals"])
    h.check(
        "a joint made for each copy",
        len(vx.joints_list()) == S["joints"] + n,
        (len(vx.joints_list()), n, msg),
    )
    h.shot("E-duplicate")
    vx.ok()


def e_ok():
    h.check("OK closed the dialog", dup_panel() is None)


# -- F: saved and opened again --------------------------------------------------------------------
def f_save():
    doc = App.ActiveDocument
    S["before"] = sorted((s.Name, tuple(zrange(s))) for s in steps_of("washer") + steps_of("nut"))
    S["njoints"] = len(vx.joints_list())
    S["path"] = os.path.join(tempfile.mkdtemp(prefix="fission180-hwstack-"), "stack.FCStd")
    doc.saveAs(S["path"])
    App.closeDocument(doc.Name)


def f_reopen():
    App.openDocument(S["path"])
    QtWidgets.QApplication.processEvents()


def f_reopened():
    from fission180 import joints

    after = sorted((s.Name, tuple(zrange(s))) for s in steps_of("washer") + steps_of("nut"))
    h.check(
        "opened again: the washer and the nut where they were",
        after == S["before"],
        (after, S["before"]),
    )
    h.check(
        "opened again: every joint", len(vx.joints_list()) == S["njoints"], len(vx.joints_list())
    )
    h.check("opened again: all satisfied", all(joints.satisfied(j) for j in vx.joints_list()))


h.run(
    "hardware_stack",
    [
        setup,
        open_hardware,
        a_hover_face,
        a_follows,
        a_followed,
        a_on_hole,
        a_off,
        a_cancelled,
        b_washer,
        b_hover,
        b_shown,
        b_placed,
        b_at_end,
        b_joint,
        c_nut,
        c_click,
        c_placed,
        c_undo,
        c_undone,
        c_redone,
        c_washer_again,
        c_head_click,
        c_under_head,
        c_select_top,
        c_delete_top,
        c_deleted_top,
        c_undone_top,
        c_redone_top,
        c_kept_top,
        open_hardware,
        d_screw,
        d_hover,
        d_click,
        d_placed,
        d_joint,
        e_pick,
        e_open,
        e_ready,
        e_click,
        e_copies,
        e_ok,
        f_save,
        f_reopen,
        f_reopened,
    ],
    paced_by="state",
)
