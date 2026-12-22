# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every entry of the right-click menu of every kind of row in the browser, and of every kind of
step in the timeline: chosen with the mouse, then Esc, then Undo until the design is as it was.

What must hold: no error, no window of FreeCAD's own; one Esc closes what the entry opened; the
design has no broken step after it; Undo brings back exactly the objects there were.
Run by the scenarios sweep_menu_*.py. SWEEP_ONLY picks rows ("Post,Extrude 1")."""

import json
import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import command_sweep as sweep
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.gui import widget_input as w

s = sweep.s
report = []
SUBMENUS = ("Move to Component", "Opacity Control", "Display Detail Control")
# entries that open a file window of the system or a workspace of its own (drawing_new,
# exchange2_*, cloud_* try those)
LEFT_OUT = ("Create Drawing", "Rebuild with Timeline (AI)...")


def build():
    """Two bodies at the root (one with a fillet), a component with a body, a construction
    plane, an axis and a point, a loose sketch, a joint, a joint origin, a rigid group, a
    section analysis, a named view, a selection set and a group in the timeline."""
    from fission180 import blend, components, construct, joints, section, selection_sets
    from fission180 import sketch_ui, timeline_ops

    if s.get("doc") in App.listDocuments():
        App.closeDocument(s["doc"])
    doc = App.newDocument("MenuSweep")
    s["doc"] = doc.Name
    base = k.add_box(None, (0, 0, 40, 30), 10)
    base.Label = "Base"
    k.add_box(None, (0, 50, 20, 70), 5).Label = "Loose"
    arm = k.new_component("Arm")
    k.add_box(arm, (60, 0, 80, 30), 10)
    post = k.new_component("Post")
    k.add_box(post, (60, 0, 80, 30), 5)
    third = k.new_component("Third")
    k.add_box(third, (100, 0, 120, 30), 5)
    planes = sketch_ui.origin_planes(base)
    construct.make(base, "OffsetPlane", [(planes["XY_Plane"], "")], {"distance": 25.0})
    blend.make_best(base, base.Tip, ["Edge1"], "fillet", {"radius": 2.0})
    doc.recompute()
    loose = sketch_ui.create_sketch(base, (sketch_ui.origin_planes(base)["XZ_Plane"], ""))
    h.draw_rectangle(loose, 60, 0, 80, 20)
    joints.create_as_built_joint(doc, "rigid", arm, post)
    joints.create_rigid_group(doc, [post, third])
    section.make(doc, (sketch_ui.origin_planes(base)["XZ_Plane"], ""))
    selection_sets.create(doc, [(base, "")], label="Picks")
    k.settle_design()
    components.set_active(None, doc)
    Gui.Selection.clearSelection()
    t.tl()
    steps = [i.name for i in t.tl().items()]
    timeline_ops.group(doc, steps[2:4])  # (the Loose body: every kind is also outside it)
    doc.recompute()
    h.settle("the sweep's design")
    tree = t.tree()
    tree.expandAll()
    t.tl().refresh(True)
    doc.clearUndos()
    s["base"] = sweep.now()


def restore():
    from fission180 import taskui

    h.close_menus()
    h.close_popups()
    if taskui.current() is not None:
        taskui.current().reject()
    if s["doc"] in App.listDocuments():
        from fission180 import commands

        commands.leave_edit()
        h.settle("the entry to be gone")
        if not sweep.changed(s["base"], sweep.now()):
            for tree in (t.tree(),):
                tree.expandAll()
            return
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    build()


# -- where a menu opens -----------------------------------------------------------------------
def browser_rows():
    """{(kind): label path} one row of every kind (every folder of its own)."""
    from fission180 import browser_core, browser_ui

    found = []
    seen = set()
    for item in browser_core.tree_items(t.tree()):
        node = item.data(1, browser_ui.ROLE_NODE)
        key = node["kind"] if node["kind"] != "folder" else "folder %s" % node["label"]
        if key in seen:
            continue
        seen.add(key)
        found.append((key, node["key"], node["label"]))
    return found


def timeline_steps():
    found, seen = [], set()
    for item in t.tl().items():
        if item.kind not in seen:
            seen.add(item.kind)
            found.append((item.kind, item.name, item.display))
    return found


def _browser_spot(key):
    from fission180 import browser_core, browser_ui

    tree = t.tree()
    for item in browser_core.tree_items(tree):
        if item.data(1, browser_ui.ROLE_NODE)["key"] == key:
            tree.scrollToItem(item)
            return tree.viewport(), tree.label_point(item)
    return None, None


def _timeline_spot(name):
    for button in t.tl()._buttons:
        if getattr(button.item, "name", None) == name:
            return button, w.center(button)
    return None, None


SPOTS = {"browser": _browser_spot, "timeline": _timeline_spot}


def one(where, kind, key, label, entry, sub=None):
    case = "%s > %s (%s) > %s%s" % (where, label, kind, entry, " > " + sub if sub else "")
    line = {"case": case}
    report.append(line)
    if sweep.changed(s["base"], sweep.now()) or sweep.left_open():
        restore()
    sweep._main_window_active()
    Gui.Selection.clearSelection()
    h.settle("before the menu")
    widget, pos = SPOTS[where](key)
    if widget is None:
        h.check("%s: its row is there" % case, False)
        return
    h.new_errors()
    line["windows"] = []

    def in_modal():
        window = QtWidgets.QApplication.activeModalWidget()
        if window is None:
            return
        line["windows"] += h.popups()
        h.settle("the window")
        sweep.QtTest.QTest.keyClick(window.focusWidget() or window, QtCore.Qt.Key_Escape)
        if window.isVisible():
            line["window stayed"] = window.windowTitle()
            h.close_modals()

    watch = h.when(
        lambda: QtWidgets.QApplication.activeModalWidget() is not None,
        in_modal,
        "the entry %s" % entry,
        timeout_s=100,
    )
    try:
        if sub:
            ok = w.right_click_sub(widget, pos, entry, sub)["ok"]
        else:
            ok = w.right_click(widget, pos, entry)
        h.settle("%s to start" % case)
    finally:
        watch["cancelled"] = True
    if not ok:
        line["greyed"] = True
        return
    sweep._main_window_active()
    line["opened"] = sweep.left_open()
    line["focus"] = h.describe(QtWidgets.QApplication.focusWidget())
    line["esc shortcuts"] = sweep.esc_shortcuts()
    sweep._key("esc")
    h.settle("%s to end" % case)
    line["left"] = sweep.left_open()
    doc = App.getDocument(s["doc"]) if s["doc"] in App.listDocuments() else None
    line["changed"] = sweep.changed(s["base"], sweep.now()) if doc is not None else "closed"
    line["errors"] = h.new_errors()
    wrong = []
    if line["errors"]:
        wrong.append("errors: %s" % line["errors"])
    if line.get("window stayed"):
        wrong.append("Esc did not close the window %s" % line["window stayed"])
    if line["esc shortcuts"] > 1:
        wrong.append("%d Esc shortcuts at once" % line["esc shortcuts"])
    left = [x for x in line["left"] if not x.startswith("editing")]
    if left and not entry.startswith(("Edit Sketch", "Create Sketch", "Edit Profile")):
        wrong.append("one Esc left: %s" % ", ".join(left))
    if doc is not None:
        # (what is built on a step that is deleted or suppressed says so: its row is yellow)
        if line["changed"].get("invalid") and entry not in ("Delete", "Suppress Features"):
            wrong.append("a broken step: %s" % line["changed"]["invalid"])
        undone(doc, entry, line, wrong)
    line["wrong"] = wrong
    print("[Fission 180] sweep case: %s -> %s" % (case, wrong or "ok"), flush=True)
    h.check(case, not wrong, wrong)


def undone(doc, entry, line, wrong):
    from fission180 import commands, taskui

    if taskui.current() is not None:
        taskui.current().reject()
    if h.in_sketch() is not None:
        h.ribbon("Finish Sketch")
        h.settle("the sketch to be finished")
    commands.leave_edit()
    h.settle("before the undo")
    line["undo names"] = list(doc.UndoNames)[:4]
    steps = doc.UndoCount - s["base"]["undo steps"]
    line["steps"] = steps
    if steps <= 0:
        return
    if steps > 1:
        wrong.append("%d undo steps for one entry" % steps)
    for _ in range(steps):
        Gui.runCommand("Std_Undo")
        h.settle("the undo")
    after = sweep.changed(s["base"], sweep.now())
    line["after undo"] = after
    if entry.startswith(("Edit Sketch", "Edit Profile")):
        # (FreeCAD's "Sketch recompute" step is undone together with the one before it:
        # sketch_mode.GLUED_STEPS)
        after.pop("undo steps", None)
    if after:
        wrong.append("Undo (%s) did not bring it all back: %s" % (line["undo names"], after))
    errors = h.new_errors()
    if errors:
        wrong.append("errors at the undo: %s" % errors)


def _step(where, kind, key, label):
    def step():
        if sweep.changed(s["base"], sweep.now()) or sweep.left_open():
            restore()
        widget, pos = SPOTS[where](key)
        texts = w.menu_texts(widget, pos) if widget is not None else []
        h.settle("the menu to be closed")
        names = [x[0] for x in texts]
        print("[Fission 180] menu of %s (%s): %s" % (label, kind, names), flush=True)
        for entry in names:
            if not entry or entry in LEFT_OUT:
                continue
            if entry in SUBMENUS:
                got = w.right_click_sub(*(SPOTS[where](key) + (entry, None)))
                h.settle("the submenu to be closed")
                for sub, _on in got.get("texts", []):
                    if sub:
                        one(where, kind, key, label, entry, sub)
                continue
            one(where, kind, key, label, entry)

    step.__name__ = "%s: %s (%s)" % (where, label, kind)
    step.timeout_s = 200
    return step


def run(name, where):
    only = [x for x in (os.environ.get("SWEEP_ONLY") or "").split(",") if x]

    def setup():
        Gui.activateWorkbench("Fission180Workbench")
        sweep.no_outside()
        build()

    def look():
        places = browser_rows() if where == "browser" else timeline_steps()
        print("[Fission 180] %s rows: %s" % (where, places), flush=True)
        steps = [
            _step(where, kind, key, label)
            for kind, key, label in places
            if not only or label in only or kind in only
        ]
        h.check("There are rows to try", steps)
        h.add_steps(steps + [write_report])

    def write_report():
        with open(os.path.join(h.OUT_DIR, name + "-report.json"), "w") as f:
            json.dump(report, f, indent=1)

    h.run(name, [setup, look], paced_by="state")
