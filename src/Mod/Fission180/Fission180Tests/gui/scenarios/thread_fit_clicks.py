# SPDX-License-Identifier: LGPL-2.1-or-later
"""Room for a printed thread, as a person does it in Fusion (the blind reader's jar lid,
2026-12-22: the program stood still for a quarter of an hour): the four faces of a modeled
M64x4 thread are picked one by one (Ctrl), Q, -0.2, OK, Ctrl+Z.

Then: only the two flanks picked, other faces chosen in the dialog (the distance typed stays),
Cancel leaves the thread as it was; a face of the thread picked with the end of the part is
answered in words; and on a thread that came in as a plain shape (no Thread step, so the kernel
has to move the faces) the small progress window's Cancel stops the job, with the dialog still
there and nothing changed after its Cancel.
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h

V = App.Vector
CTRL = __import__("PySide").QtCore.Qt.ControlModifier
S = {}
STEPS = (
    {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"circle": [0, 0, 32]}]},
    {"op": "extrude", "id": "e1", "profile": "s1", "distance": 16},
    {
        "op": "thread",
        "id": "t1",
        "faces": {"type": "cylinder", "radius": 32, "count": 1},
        "designation": "M64x4",
        "modeled": True,
    },
)
HEAVY_S = 120


def vol():
    return h.solid_volume()


def panel():
    return b.active_panel()


def the_thread():
    from fission180 import thread

    return [o for o in App.ActiveDocument.Objects if thread.is_thread(o)][0]


def side_names():
    from fission180 import thread, thread_pull

    step, found = the_thread(), {}
    layouts = thread.layouts(step)
    for i, face in enumerate(step.Shape.Faces, 1):
        side = thread_pull.side_of(layouts, face)
        if side:
            found.setdefault(side, []).append("Face%d" % i)
    return found


def closer():
    """The view from the side, zoomed in on the thread (its crest is half a millimetre wide:
    seen whole, a click there lies on an edge)."""
    h.view().viewFront()
    h.fit(iso=False)
    camera = h.view().getCameraNode()
    camera.height.setValue(12.0)
    h.view_still("the 3D view to stop changing after the zoom")


def spot_on(names):
    """A point in the middle of one of these faces that lies in front in the view."""
    shape, spots = h.body().Shape, []
    for name in names:
        face = shape.getElement(name)
        u0, u1, v0, v1 = face.ParameterRange
        um, vm = (u0 + u1) / 2.0, (v0 + v1) / 2.0
        for i in range(1, 240):
            for u, v in ((u0 + (u1 - u0) * i / 240.0, vm), (um, v0 + (v1 - v0) * i / 240.0)):
                p = face.valueAt(u, v)
                if p.y < -15 and 4 < p.z < 13 and face.isInside(p, 1e-4, True):
                    spots.append((abs(p.x) + abs(p.z - 8.0), name, p))
    for _far, name, p in sorted(spots, key=lambda spot: spot[0]):
        under = h.under_mouse(p)
        if under and str(under[1]).split(".")[-1] == name:
            return p
    return None


def pick(sides):
    """Click the faces of these sides, as a hand does: the first plain, the others with Ctrl."""
    Gui.Selection.clearSelection()
    names = side_names()
    for i, side in enumerate(sides):
        spot = spot_on(names[side])
        if not h.check("the %s can be seen from the side" % side, spot is not None, names[side]):
            return
        if i:
            h.click(spot, CTRL)
        else:
            h.click(spot)
        h.wait_for(lambda: len(picked()) == i + 1, "the %s to be selected" % side)


def picked():
    return [n for s in Gui.Selection.getSelectionEx() for n in s.SubElementNames]


def setup():
    from Fission180Tests.golden.builder import Builder

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Jar")
    builder = Builder(doc)
    for step in STEPS:
        builder.run(step)
        doc.recompute()
    closer()


setup.timeout_s = HEAVY_S


def pick_all():
    S["v0"], S["steps"] = vol(), b.timeline_titles()
    S["area"] = sum(
        h.body().Shape.getElement(n).Area for names in side_names().values() for n in names
    )
    pick(("crest", "root", "lower", "upper"))
    h.check("four faces are selected", len(picked()) == 4, picked())
    h.press("q")


pick_all.timeout_s = HEAVY_S


def type_it():
    p = panel()
    if not h.check("Q opens Press Pull", p is not None and p.title == "Press Pull", p):
        return
    h.check("on the thread itself", p.target is the_thread(), p.mode)
    h.check("Thread Faces: all of them", p.thread_faces.currentText() == "All faces")
    h.check("and that is shown", p.thread_faces.isVisible())
    b.type_into(p.field.widget, "-0.2")
    h.caught_up(p)


type_it.timeout_s = HEAVY_S


def ok():
    p = panel()
    gone = S["v0"] - vol()
    h.check(
        "the preview: 0.2 mm off every face",
        0.95 * 0.2 * S["area"] < gone < 1.02 * 0.2 * S["area"],
        (gone, 0.2 * S["area"]),
    )
    h.check("no message of a problem", "⚠" not in p.message.text(), p.message.text())
    h.shot("all_faces")
    h.task_button("OK")


ok.timeout_s = HEAVY_S


def kept():
    from fission180 import thread

    h.check("the dialog is closed", panel() is None)
    h.check("the thread holds -0.2", abs(thread.face_offset(the_thread()) + 0.2) < 1e-9)
    h.check("no step was added", b.timeline_titles() == S["steps"], b.timeline_titles())
    shape = h.body().Shape
    h.check("one valid solid", shape.isValid() and len(shape.Solids) == 1)
    h.press("z", CTRL)


kept.timeout_s = HEAVY_S


def undone():
    h.check("one Ctrl+Z: the thread as it was", abs(vol() - S["v0"]) < 1e-6, vol() - S["v0"])
    pick(("lower", "upper"))
    h.press("q")


undone.timeout_s = HEAVY_S


def flanks():
    p = panel()
    if not h.check("Q on the two flanks", p is not None and p.target is the_thread(), p):
        return
    h.check("Thread Faces: Flanks", p.thread_faces.currentText() == "Flanks")
    b.type_into(p.field.widget, "-0.1")
    h.caught_up(p)
    S["flanks"] = S["v0"] - vol()
    h.check("the flanks alone moved", S["flanks"] > 50.0, S["flanks"])
    b.choose(p.thread_faces, "Crest and flanks")
    h.caught_up(p)


flanks.timeout_s = HEAVY_S


def more_faces():
    p = panel()
    if p is None:
        h.check("Press Pull is open", False)
        return
    h.check("the distance typed stays", abs(p.field.value() + 0.1) < 1e-9, p.field.value())
    gone = S["v0"] - vol()
    h.check("the crest came along", gone > S["flanks"] + 10.0, (S["flanks"], gone))
    h.check("the dialog says which", "crest and flanks" in p.what.text(), p.what.text())
    h.shot("crest_and_flanks")
    h.task_button("Cancel")


more_faces.timeout_s = HEAVY_S


def nothing_left():
    from fission180 import thread

    step = the_thread()
    h.check("Cancel: the solid as it was", abs(vol() - S["v0"]) < 1e-6, vol() - S["v0"])
    h.check(
        "and the Thread step",
        (thread.face_offset(step), step.OffsetSides, step.SideOffsets) == (0.0, "", ""),
        (thread.face_offset(step), step.OffsetSides, step.SideOffsets),
    )
    h.fit()  # from above at an angle: the end of the part and the thread both
    Gui.Selection.clearSelection()
    h.click(V(5, -5, 16))
    names = [n for some in side_names().values() for n in some]
    spot = spot_on(names)
    if h.check("a face of the thread in this view", spot is not None):
        h.click(spot, CTRL)
        h.wait_for(lambda: len(picked()) == 2, "both faces to be selected")
    h.press("q")


nothing_left.timeout_s = HEAVY_S


def mixed():
    p = panel()
    if not h.check("Q on the thread and the end", p is not None, p):
        return
    text = p.message.text()
    h.check("said in the dialog", "thread" in text and "are not" in text, text)
    h.shot("mixed")
    h.task_button("Cancel")


mixed.timeout_s = HEAVY_S


def plain_shape():
    """The same part as a plain shape (as from a STEP file): no Thread step to change."""
    shape = h.body().Shape.copy()
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    doc = App.newDocument("Imported")
    body = doc.addObject("PartDesign::Body", "Body")
    base = body.newObject("PartDesign::Feature", "Base")
    base.Shape = shape
    doc.recompute()
    Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", body)
    closer()
    S["v0"], S["count"] = vol(), len(doc.Objects)
    names = ["Face%d" % i for i, f in enumerate(shape.Faces, 1) if "BSpline" in f.Surface.TypeId]
    spot = spot_on(names)
    if h.check("a face of the plain thread", spot is not None, names):
        h.click(spot)
        h.wait_for(picked, "the face to be selected")
    h.press("q")


plain_shape.timeout_s = HEAVY_S


def stop_it():
    from fission180 import kernel_limit

    p = panel()
    if not h.check("Q on it", p is not None, p):
        return
    h.check("no Thread Faces there", not p.thread_faces.isVisible())

    def window():
        w = kernel_limit.STATE["open"]
        dialog = getattr(w, "dialog", None)
        return dialog if dialog is not None and dialog.isVisible() else None

    def press_cancel():
        from PySide import QtWidgets

        h.shot("progress")
        buttons = [x for x in window().findChildren(QtWidgets.QPushButton) if x.isVisible()]
        if h.check("the progress window has Cancel", len(buttons) == 1, buttons):
            S["pressed"] = True
            b.click_widget(buttons[0])

    h.when(window, press_cancel, "the progress window", 60)
    b.type_into(p.field.widget, "-0.2")
    h.wait_for(lambda: kernel_limit.STATE["cancelled"] == 1, "the job to be cancelled", 60)
    h.caught_up(p)


stop_it.timeout_s = HEAVY_S


def stopped():
    p = panel()
    if not h.check("the dialog is still there", p is not None and S.get("pressed"), p):
        return
    h.check("and says so", "Cancelled" in p.message.text(), p.message.text())
    h.shot("cancelled")
    h.task_button("Cancel")


stopped.timeout_s = HEAVY_S


def left_alone():
    h.check("the dialog is closed", panel() is None)
    h.check("nothing changed", abs(vol() - S["v0"]) < 1e-6, vol() - S["v0"])
    count = len(App.ActiveDocument.Objects)
    h.check("and nothing was left behind", count == S["count"], count)


left_alone.timeout_s = HEAVY_S

h.run(
    "thread_fit_clicks",
    [
        setup,
        pick_all,
        type_it,
        ok,
        kept,
        undone,
        flanks,
        more_faces,
        nothing_left,
        mixed,
        plain_shape,
        stop_it,
        stopped,
        left_alone,
    ],
    paced_by="state",
)
