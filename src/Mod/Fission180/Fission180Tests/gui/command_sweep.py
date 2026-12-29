# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every command of a ribbon tab, started the way a careless beginner starts it: with nothing
or with the wrong thing selected, and ended at once with Esc (typed over the 3D view, and typed
where the keyboard focus is) or with Enter.

What must hold (Fusion: Esc takes a command back, whatever it was doing):
  * one Esc closes what the command opened (its dialog, its window, its menu);
  * after it the design is as it was: the same objects, the same undo steps, nothing hidden or
    shown that was not, the same active component;
  * Enter never raises an error, and one Undo at most per step takes back what it made;
  * no window nobody asked for, no error, nothing left waiting.

run(name, tabs, situations, ...) is called by the scenarios sweep_*.py, split so that each stays
well inside the 15 minutes run_tests.sh gives a scenario. The environment variable SWEEP_ONLY
(labels, separated by commas) runs only some commands. <name>-report.json has one line per case.
"""

import contextlib
import json
import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h

V = App.Vector

# Commands that do their work at once, with nothing to end: what they change stays after Esc.
AT_ONCE = {
    "Compute All",
    "Create Configured Design",  # (the design has a table from then on, and it opens)
    "Enable Contact Sets",
    "Enable All Contact",
    "Disable Contact",
    "Display Component Colors",
    "Component Color Swatch",
    "Capture Position",
    "Revert Position",
    "Create Base Feature",
    "Create Configured Design",  # the table is there at once; Undo takes it back
    "Finish Base Feature",
    "Create Configured Design",  # (the table is there at once; Esc closes its window)
    "Delete",  # what is selected goes at once (a sketch, a body)
    "Remove",
    "New Load Case",  # (there at once, as from the simulation browser's menu; one Undo takes it back)
    "Rebuild with Timeline (AI)...",  # (starts the AI on the body; Stop Rebuild ends it)
}
# A sketch is made at once with a plane or face selected, and Esc in a sketch never leaves it
# (Fusion does the same: a sketch ends with Finish Sketch).
OPENS_SKETCH = {"Create Sketch", "Text"}

report = []
s = {}


INCH_SCHEMA = 3  # FreeCAD's unit schema "Imperial decimal"
INCH_SCALE = 1.27  # 40 mm -> 2 in


# -- the design ---------------------------------------------------------------------------------
def build():
    """A block with a hole, a sketch nobody used yet, and a component with a block of its own.
    s["inch"]: a design in inches, a quarter larger: every size a round number of them (the
    block 2 x 1 1/2 x 1/2 in)."""
    from fission180 import commands, components, extrude, sketch_ui

    if s.get("doc") in App.listDocuments():
        App.closeDocument(s["doc"])
    if s.get("design") == "none":
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        s["doc"] = ""
        h.settle("no design open")
        s["base"] = now()
        return
    if s.get("design") == "empty":
        s["doc"] = App.newDocument("Sweep").Name
        h.settle("the new design")
        s["base"] = now()
        return
    doc = App.newDocument("Sweep")
    s["doc"] = doc.Name
    k = 1.0
    if s.get("inch"):
        from fission180 import design_units

        design_units.set_units(doc, INCH_SCHEMA)
        k = INCH_SCALE
    if s.get("design") == "empty top":  # (an assembly: the body at its top is empty, the block is in a component)
        commands.ensure_body()
        components.set_active(components.new_component(doc, "Base", None), doc)
    body = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    first = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    h.draw_rectangle(first, 0, 0, 40 * k, 30 * k)
    h.draw_circle(first, 12 * k, 15 * k, 5 * k)
    extrude.make(body, first, {"distance": 10.0 * k})
    loose = sketch_ui.create_sketch(body, (planes["XZ_Plane"], ""))
    h.draw_rectangle(loose, 60 * k, 0, 80 * k, 20 * k)
    part = components.new_component(doc, "Lid", None)
    components.set_active(part, doc)
    lid = commands.ensure_body()
    sk = sketch_ui.create_sketch(lid, (sketch_ui.origin_planes(lid)["XY_Plane"], ""))
    h.draw_rectangle(sk, 0, 50 * k, 40 * k, 70 * k)
    extrude.make(lid, sk, {"distance": 5.0 * k})
    components.set_active(None, doc)
    if s.get("study"):  # (the simulation's dialogs open in a study only)
        from fission180 import simulation

        simulation.create_study(doc)
    if s.get("workspace") == "generative":
        from fission180 import generative

        doc.recompute()  # (a kept body has to have its solid)
        generative.create_study(doc, keep=[lid])
    doc.recompute()
    s.update(body=body.Name, sketch=loose.Name, lid=lid.Name, part=part.Name)
    h.fit()
    h.settle("the sweep's design")
    doc.clearUndos()  # (half the design is not in undo steps: none of it is undone)
    if s.get("workspace"):
        from fission180 import ribbon_ui

        ribbon_ui.switch_workspace(s["workspace"])
        h.settle("the workspace")
    s["base"] = now()


def _shape_name(body, kind):
    """The top face / one of its edges / a corner of the block."""
    shape = body.Shape
    k = INCH_SCALE if s.get("inch") else 1.0
    if kind == "Face":
        for i, face in enumerate(shape.Faces, 1):
            box = face.BoundBox
            if box.ZLength < 1e-6 and abs(box.ZMin - 10 * k) < 1e-6:
                return "Face%d" % i
    if kind == "Edge":
        for i, edge in enumerate(shape.Edges, 1):
            box = edge.BoundBox
            if box.ZMin > 9.9 * k and abs(box.YMax) < 1e-6 and box.XLength > 39 * k:
                return "Edge%d" % i
    return "Vertex1"


def select(what):
    if what == "nothing":
        Gui.Selection.clearSelection()
        return
    doc = App.getDocument(s["doc"])
    Gui.Selection.clearSelection()
    body = doc.getObject(s["body"])
    if what in ("face", "edge", "vertex"):
        named = (s.get("names") or {}).get(what)
        Gui.Selection.addSelection(
            body, _shape_name(body, what.capitalize()) if named is None else named
        )
    elif what == "body":
        Gui.Selection.addSelection(body)
    elif what == "sketch":
        Gui.Selection.addSelection(doc.getObject(s["sketch"]))
    elif what == "component":
        Gui.Selection.addSelection(doc.getObject(s["part"]))
    elif what == "two bodies":
        Gui.Selection.addSelection(body)
        Gui.Selection.addSelection(doc.getObject(s["lid"]))


# -- what is compared ---------------------------------------------------------------------------
def now():
    from fission180 import components

    if not s["doc"]:
        return {"designs": []}  # (a command may make a design to work in)
    doc = App.getDocument(s["doc"])
    active = components.active_component(doc)
    return {
        "designs": sorted(App.listDocuments()),
        "objects": sorted(o.Name for o in doc.Objects),
        "hidden or shown": {
            o.Name: bool(o.ViewObject.Visibility) for o in doc.Objects if o.ViewObject is not None
        },
        "undo steps": doc.UndoCount,
        "active component": active.Name if active is not None else "",
        "invalid": sorted(o.Name for o in doc.Objects if "Invalid" in o.State),
    }


def esc_shortcuts():
    """The Esc shortcuts on the main window that are switched on: more than one, and Qt tells
    neither (an ambiguous shortcut): Esc does nothing."""
    found = Gui.getMainWindow().findChildren(QtGui.QShortcut)
    esc = QtGui.QKeySequence(QtCore.Qt.Key_Escape)
    return len([x for x in found if x.isEnabled() and x.key() == esc])


def changed(before, after):
    found = {}
    for key, old in before.items():
        new = after[key]
        if old == new:
            continue
        if isinstance(old, dict):
            diff = {k: new.get(k) for k in set(old) | set(new) if old.get(k) != new.get(k)}
            diff = {k: v for k, v in diff.items() if k in old and k in new}
            if diff:
                found[key] = diff
        elif isinstance(old, list):
            found[key] = ["+" + n for n in new if n not in old] + [
                "-" + n for n in old if n not in new
            ]
        else:
            found[key] = "%s -> %s" % (old, new)
    return found


def left_open():
    """What a command left on the screen."""
    from fission180 import taskui

    found = []
    if Gui.Control.activeDialog():
        panel = taskui.current()
        found.append("panel %s" % (getattr(panel, "title", None) or "of FreeCAD"))
    found += ["window %s" % p for p in h.popups()]
    menu = QtWidgets.QApplication.activePopupWidget()
    if menu is not None:
        found.append("menu %s" % h.describe(menu))
    edit = Gui.ActiveDocument.getInEdit() if Gui.ActiveDocument else None
    if edit is not None:
        found.append("editing %s" % edit.Object.Name)
    return found


def clean():
    """Back to the design as built, whatever happened (undo first, a new one if that fails)."""
    from fission180 import commands, taskui

    h.close_menus()
    h.close_popups()
    for _ in range(3):
        panel = taskui.current()
        if panel is not None:
            panel.reject()
        elif Gui.Control.activeDialog():
            Gui.Control.closeDialog()
        else:
            break
    commands.leave_edit()
    h.close_popups()
    Gui.Selection.clearSelection()
    if s["doc"] not in App.listDocuments():
        if App.listDocuments() or s["doc"]:
            build()
        return
    for name in list(App.listDocuments()):
        if name not in s["base"]["designs"]:
            App.closeDocument(name)
    App.setActiveDocument(s["doc"])
    doc = App.getDocument(s["doc"])
    h.settle("the command to be gone")
    for _ in range(12):
        if doc.UndoCount <= s["base"]["undo steps"]:
            break
        doc.undo()
    h.settle("the undo")
    if changed(s["base"], now()):
        build()


def _message(panel):
    """The red line of an open Fission 180 dialog."""
    label = getattr(panel, "message", None)
    if label is None or getattr(panel, "_closed", False):
        return ""
    try:
        return label.text()
    except (AttributeError, RuntimeError):
        return ""


# -- one case -----------------------------------------------------------------------------------
def tab_order(panel):
    """The Tab key pressed through a dialog, from its first field: where it runs against the eye
    (a field further down before one above it); [] when it is right. (The key itself, not
    QWidget.nextInFocusChain: PySide then drops FreeCAD's main window's Python object.)"""
    form = getattr(panel, "form", None)
    if not isinstance(form, QtWidgets.QWidget) or not form.isVisible():
        return []
    fields = [
        w
        for w in form.findChildren(QtWidgets.QWidget)
        if w.isVisibleTo(form) and w.isEnabled() and w.focusPolicy() & QtCore.Qt.TabFocus
    ]
    if len(fields) < 2:
        return []
    before = QtWidgets.QApplication.focusWidget()
    first = min(fields, key=lambda w: w.mapTo(form, QtCore.QPoint(0, 0)).y())
    first.setFocus(QtCore.Qt.TabFocusReason)
    at, seen, wrong = QtWidgets.QApplication.focusWidget(), [], []
    for _ in range(len(fields) + 2):
        if at is None or not form.isAncestorOf(at) or any(at is x for x in seen):
            break
        seen.append(at)
        QtTest.QTest.keyClick(at, QtCore.Qt.Key_Tab)
        to = QtWidgets.QApplication.focusWidget()
        if to is None or not form.isAncestorOf(to) or any(to is x for x in seen):
            break
        a = at.mapTo(form, QtCore.QPoint(0, 0)).y()
        b = to.mapTo(form, QtCore.QPoint(0, 0)).y()
        if b + to.height() <= a:
            wrong.append("%s then %s" % (h.describe(at), h.describe(to)))
        at = to
    if before is not None:
        before.setFocus(QtCore.Qt.OtherFocusReason)
    return wrong


def _window():
    """The window (not a panel) that is open beside the main one, or None."""
    for w in h.top_widgets():
        if isinstance(w, QtWidgets.QDialog) and w.isVisible():
            return w
    return None


def _modal():
    app = QtWidgets.QApplication
    return app.activeModalWidget() is not None or app.activePopupWidget() is not None


def no_outside():
    """A folder or a page opened in another program (Export shows its folder) is noted, not
    opened."""
    opened = s["outside"] = []
    QtGui.QDesktopServices.openUrl = lambda url: opened.append(url.toString()) or True


def _key(ending):
    if ending == "esc in the view" and not App.listDocuments():
        ending = "esc"  # (no design open: no 3D view)
    own = _window()
    if own is not None and ending != "esc in the view":
        # (the virtual screen has no window manager: a window opened beside the main one never
        # gets the keyboard there, as it does on a real desktop)
        QtTest.QTest.keyClick(
            own.focusWidget() or own,
            QtCore.Qt.Key_Escape if ending == "esc" else QtCore.Qt.Key_Return,
        )
        return
    if ending == "esc in the view":
        h.press(QtCore.Qt.Key_Escape)
    elif ending == "esc":
        h.keyboard(QtCore.Qt.Key_Escape)
    else:
        h.keyboard(QtCore.Qt.Key_Return)


def _main_window_active():
    """The virtual screen has no window manager: once a file window closes, no window is the
    active one and no shortcut works. A real desktop gives the main window back."""
    app = QtWidgets.QApplication
    if app.activeWindow() is None and app.activeModalWidget() is None:
        Gui.getMainWindow().activateWindow()
        h.wait_for(lambda: app.activeWindow() is not None, "the main window to be active again")


@contextlib.contextmanager
def watched(in_modal, label):
    """A window that holds the program (its own loop inside the command) is answered from
    inside it."""
    with each_time(_modal, in_modal, "the command %s" % label):
        yield


@contextlib.contextmanager
def each_time(condition, action, what):
    """action() every time condition() comes true while the block runs (h.when: once; a command
    can open one window after another)."""
    box = {"watch": None, "over": False}

    def arm():
        box["watch"] = h.when(condition, act, what, timeout_s=100)

    def act():
        action()
        if not box["over"]:
            arm()

    arm()
    try:
        yield
    finally:
        box["over"] = True
        box["watch"]["cancelled"] = True


def one(tab, label, resolved, what, ending):
    from fission180 import ribbon_ui, taskui

    case = "%s > %s, %s selected, %s" % (tab, label, what, ending)
    entry = {"case": case, "command": resolved[0]}
    report.append(entry)
    if changed(s["base"], now()) or left_open() or (not s["doc"] and App.listDocuments()):
        clean()
    _main_window_active()
    select(what)
    h.settle("the selection")
    h.new_errors()
    entry["windows"] = []

    def in_modal():
        # a window that holds the command: Esc and Enter go to it, as a person's would; a menu
        # (FreeCAD Tools) closes
        menu = QtWidgets.QApplication.activePopupWidget()
        if menu is not None:
            entry["menu"] = h.describe(menu)
            h.close_menus()
            return
        entry["windows"] += h.popups()
        window = QtWidgets.QApplication.activeModalWidget()
        entry["window focus"] = h.describe(QtWidgets.QApplication.focusWidget())
        if window is None:
            return
        h.settle("the window")
        # (on a busy machine Qt has not been told yet that the window has the keyboard: the 3D view
        # behind it is still the focus, and an Esc sent there is thrown away, as the window is modal)
        focus = QtWidgets.QApplication.focusWidget()
        target = focus if focus is not None and window.isAncestorOf(focus) else window
        QtTest.QTest.keyClick(target, QtCore.Qt.Key_Escape)
        if window.isVisible():
            entry["window stayed"] = window.windowTitle()
            h.close_modals()

    with watched(in_modal, label):
        ribbon_ui.run(resolved, label)
        h.settle("%s to start" % label)
    _main_window_active()
    opened = left_open()
    entry["opened"] = opened
    panel = taskui.current()
    entry["panel"] = type(panel).__name__ if panel is not None else ""
    entry["focus"] = h.describe(QtWidgets.QApplication.focusWidget())
    entry["message"] = _message(panel)
    entry["esc shortcuts"] = esc_shortcuts()
    entry["still selected"] = [
        "%s %s" % (x.ObjectName, list(x.SubElementNames)) for x in Gui.Selection.getSelectionEx()
    ]
    entry["tab order"] = tab_order(panel) if ending == "enter" else []
    with watched(in_modal, label):  # (Enter in 3D Print asks for the file's name)
        _key(ending)
        h.settle("%s to end" % label)
    entry["left"] = left_open()
    entry["form"] = _cancel_form(label)
    entry["changed"] = changed(s["base"], now())
    if entry["form"] and s["doc"]:
        # (Ctrl+Z after Cancel brings the form back: opening and cancelling are two undo steps)
        steps = s["base"]["undo steps"]
        if entry["changed"].get("undo steps") == "%s -> %s" % (steps, steps + 2):
            del entry["changed"]["undo steps"]
    entry["errors"] = h.new_errors()
    entry["esc shortcuts after"] = esc_shortcuts()
    if ending == "enter":
        entry["message after"] = _message(panel)
        if entry["left"]:
            _key("esc in the view")
            h.settle("%s to end after Enter" % label)
            entry["left after esc"] = left_open()
        entry["errors"] += h.new_errors()
    entry["wrong"] = judge(label, what, ending, entry)
    print("[Fission 180] sweep case: %s -> %s" % (case, entry["wrong"] or "ok"), flush=True)
    h.check(case, not entry["wrong"], entry["wrong"])


def _cancel_form(label):
    """Create Form opens the FORM workspace, which Esc does not leave (Finish Form or Cancel do, as
    with a sketch): its Cancel, after which the design must be as it was. True when one was open."""
    from fission180 import form_ui

    if not form_ui.is_open():
        return False
    Gui.runCommand("Fission180_FormCancel")
    h.settle("%s to be cancelled" % label)
    h.check("%s: Cancel leaves the FORM workspace" % label, not form_ui.is_open())
    return True


def judge(label, what, ending, entry):
    """What is wrong with the case, in words ([] = nothing)."""
    wrong = []
    if entry["errors"]:
        wrong.append("errors: %s" % entry["errors"])
    if entry.get("window stayed"):
        wrong.append("Esc did not close the window %s" % entry["window stayed"])
    if "Addon Manager Warning" in entry["windows"]:
        wrong.append("FreeCAD's own Addon Manager Warning")
    if entry["esc shortcuts"] > 1:
        wrong.append("%d Esc shortcuts at once: Esc does nothing" % entry["esc shortcuts"])
    if entry["tab order"]:
        wrong.append("Tab goes up: %s" % entry["tab order"])
    if ending != "enter" and not entry["left"] and entry["esc shortcuts after"]:
        wrong.append("an Esc shortcut stayed after the command")
    sketching = label in OPENS_SKETCH and any("editing" in x for x in entry["left"])
    if ending != "enter":
        left = [x for x in entry["left"] if not (sketching and ("editing" in x or "of FreeCAD" in x))]
        if ending == "esc in the view":
            # (a window beside the main one, Properties or 3D Print, is closed by an Esc typed
            # in it; the 3D view's Esc is not its)
            left = [x for x in left if not x.startswith("window ")]
        if left:
            wrong.append("one Esc left: %s" % ", ".join(left))
        if entry["changed"] and label not in AT_ONCE and not sketching:
            how = "Cancel in the FORM workspace" if entry.get("form") else "Esc"
            wrong.append("%s did not put back: %s" % (how, entry["changed"]))
    else:
        left = entry.get("left after esc") or []
        left = [x for x in left if not x.startswith("window ")]
        if left and not any("editing" in x for x in left):
            wrong.append("Enter, then Esc left: %s" % ", ".join(left))
        # (a dialog still open says why, over a preview that failed: Untrim on a solid's face)
        if entry["changed"].get("invalid") and not entry["left"]:
            wrong.append("Enter made a broken step: %s" % entry["changed"]["invalid"])
    return wrong


def run(name, tabs, situations, endings=("esc in the view", "esc", "enter"), groups=None,
        skip_groups=(), workspace=None, design=None):
    only = [x for x in (os.environ.get("SWEEP_ONLY") or "").split(",") if x]

    def setup():
        from fission180 import ribbon_config as cfg, ribbon_ui

        Gui.activateWorkbench("Fission180Workbench")
        no_outside()
        s["workspace"], s["design"] = workspace, design
        build()
        available = set(Gui.listCommands())
        steps, seen = [], set()
        for tab in cfg.TABS:
            if tab["id"] not in tabs:
                continue
            for grp in tab["groups"]:
                if (groups and grp["title"] not in groups) or grp["title"] in skip_groups:
                    continue
                for entry in cfg.iter_items(grp["items"]):
                    resolved = ribbon_ui.resolve(entry["command"], available)
                    if not resolved or resolved[0] == "__menu__" or resolved in seen:
                        continue
                    seen.add(resolved)
                    if only and entry["label"] not in only:
                        continue
                    steps.append(_step(tab["id"], entry["label"], resolved, situations, endings))
        h.check("There are commands to try", steps)
        h.add_steps(steps + [write_report])

    def write_report():
        with open(os.path.join(h.OUT_DIR, name + "-report.json"), "w") as f:
            json.dump(report, f, indent=1)

    h.run(name, [setup], paced_by="state")


def _step(tab, label, resolved, situations, endings):
    def step():
        for what in situations:
            for ending in endings:
                one(tab, label, resolved, what, ending)

    step.__name__ = "%s > %s" % (tab, label)
    step.timeout_s = 120
    return step
