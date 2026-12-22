# SPDX-License-Identifier: LGPL-2.1-or-later
"""The browser's right-click commands added for parity (2026-12-22), in real FreeCAD without a
window: what each does to the design, its undo step and what its message says.

    freecadcmd -c "from Fission180Tests.headless import browser_commands_check as c; c.main()"

Prints "browser commands OK|BAD <check> <detail>" and "browser commands done <count>".
Fission180Tests/unit/test_browser_commands_freecad.py runs it."""

import os
import sys
import traceback

import FreeCAD as App
import Part

V = App.Vector
COUNT = [0]
SAID = []  # what commands.tell said


def check(name, ok, detail=""):
    COUNT[0] += 1
    print(
        "browser commands %s %s %s" % ("OK" if ok else "BAD", name, "" if ok else detail),
        flush=True,
    )


def said():
    text = " | ".join(SAID)
    del SAID[:]
    return text


def new_doc(name):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    App.setActiveDocument(doc.Name)
    return doc


def block(doc, name, container, at=(0, 0, 0), size=(20, 10), height=5):
    """A body with a sketched, padded block in `container` (None: the root)."""
    from fission180 import components

    body = components.new_body_in(doc, container, label=name)
    sketch = body.newObject("Sketcher::SketchObject", name + "Sketch")
    plane = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
    sketch.AttachmentSupport = [(plane, "")]
    sketch.MapMode = "FlatFace"
    x, y = size
    pts = [V(0, 0, 0), V(x, 0, 0), V(x, y, 0), V(0, y, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    pad = body.newObject("PartDesign::Pad", name + "Pad")
    pad.Profile = sketch
    pad.Length = height
    body.Tip = pad
    body.Placement.Base = V(*at)
    return body


def part(doc, name, parent=None):
    from fission180 import components

    return components.new_component(doc, name, parent)


def centre(obj):
    from fission180 import bodies

    return bodies.global_box(obj).Center


def close(a, b, tol=1e-6):
    return (a - b).Length < tol


# -- Cut, then Paste -------------------------------------------------------------------------------
def cut_and_paste():
    from fission180 import clipboard_ui, components, instances, joints

    doc = new_doc("CutPaste")
    doc.openTransaction("setup")
    left, right = part(doc, "Left"), part(doc, "Right")
    right.Placement = App.Placement(V(100, 0, 0), App.Rotation(V(0, 0, 1), 90))
    a = block(doc, "A", left)
    b = block(doc, "B", left, at=(40, 0, 0))
    c = block(doc, "C", right)
    doc.recompute()
    doc.commitTransaction()

    def side(owner, body, face):
        p = joints.resolve_selection(owner, "%s.%s.%s" % (body.Name, body.Tip.Name, face))
        return p, joints.snap_candidates(p)[0]

    doc.openTransaction("joint")
    joint = joints.create_joint(doc, "rigid", *side(left, a, "Face6"), *side(right, c, "Face5"))
    joint.Label = "Rigid 1"
    doc.recompute()
    doc.commitTransaction()
    steps = doc.UndoCount
    was = centre(b)
    said()

    check("cut: remembers one body", clipboard_ui.cut([b]) == 1)
    text = said()
    check("cut: ...and says what to do next", "Paste" in text and "B" in text, text)
    check("cut: nothing changes before Paste", components.container_of(b) is left)
    check("cut: ...and no undo step is made", doc.UndoCount == steps, doc.UndoCount)
    check("cut: Paste is offered, Paste New is not", clipboard_ui.is_cut(doc))
    made = clipboard_ui.paste(into=right)
    check("paste: B is in Right", components.container_of(b) is right and made == [b], made)
    check("paste: ...where it stood", close(centre(b), was), (centre(b), was))
    check("paste: ...with its sketch", b.Tip.Profile[0] in b.Group and b.Shape.Volume > 999)
    check("paste: one undo step", doc.UndoCount == steps + 1, doc.UndoNames[:3])
    check("paste: ...called Cut and Paste", doc.UndoNames[0] == "Cut and Paste", doc.UndoNames[:2])
    check("paste: the joint still holds", not joint.Suppressed and not said().count("Switched"))
    check("paste: a cut is used up", not clipboard_ui.has_anything(doc))
    doc.undo()
    check("undo: B is back in Left", components.container_of(b) is left and close(centre(b), was))
    doc.redo()
    check("redo: B is in Right", components.container_of(b) is right and close(centre(b), was))
    said()

    # the jointed body goes into the other side's component: the joint has nothing to join
    clipboard_ui.cut([c])
    clipboard_ui.paste(into=left)
    text = said()
    check("joint: C is in Left", components.container_of(c) is left)
    check("joint: ...the joint is switched off", joint.Suppressed)
    check("joint: ...and the message names it", "Rigid 1" in text, text)
    doc.undo()
    check("joint: undo switches it on again", not doc.getObject(joint.Name).Suppressed)

    # a component into another, to the root, never into itself
    clipboard_ui.cut([left])
    clipboard_ui.paste(into=left)
    check("itself: refused, with a reason", "itself" in said() and left.Group)
    check("itself: ...the cut is still there", clipboard_ui.is_cut(doc))
    clipboard_ui.paste(into=right)
    check("component: Left is in Right", components.container_of(left) is right)
    clipboard_ui.cut([left])
    clipboard_ui.paste(into=None)
    check("component: Left is at the top again", components.container_of(left) is None)

    # a linked copy: what is in it follows the original
    doc.openTransaction("copy")
    copy = instances.make_instance(left, None)
    doc.recompute()
    doc.commitTransaction()
    inside = [o for o in copy.Group if o.TypeId == "PartDesign::Body"]
    said()
    check("linked copy: its body is not cut", clipboard_ui.cut(inside[:1]) == 0)
    check("linked copy: ...with a reason", "original" in said())
    clipboard_ui.cut([c])
    clipboard_ui.paste(into=copy)
    check("linked copy: nothing is pasted into it", components.container_of(c) is right)
    check("linked copy: ...with a reason too", "original" in said())
    check(
        "linked copy: Move to Component does not list it",
        copy not in [t for _l, t in components.move_targets(doc, [c])],
    )

    # copy after a cut: a copy again
    clipboard_ui.copy([left])
    check("copy after cut: Paste copies again", not clipboard_ui.is_cut(doc))
    clipboard_ui.forget()
    App.closeDocument(doc.Name)


CASES = [cut_and_paste]


def main(only=None):
    from fission180 import commands

    commands.tell = SAID.append
    commands.finish_open_dialog = lambda: True  # (no window, so no dialog can be open)
    names = only or [a for a in sys.argv if a.startswith("case=")]
    names = [n.replace("case=", "") for n in names]
    for case in CASES:
        if names and case.__name__ not in names:
            continue
        try:
            case()
        except Exception:
            check(case.__name__ + ": ran to its end", False, traceback.format_exc())
    print("browser commands done %d" % COUNT[0], flush=True)
    os._exit(0)  # (what the modules posted to Qt has no window to run in)
