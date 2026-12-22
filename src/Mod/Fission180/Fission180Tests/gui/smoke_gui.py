# SPDX-License-Identifier: LGPL-2.1-or-later
"""GUI smoke test for the Fission 180 interface, run inside a real FreeCAD GUI.

Run it by passing this file to the FreeCAD GUI executable (CI uses a virtual
screen via xvfb-run):

    FISSION180_SMOKE_OUT=/some/dir FreeCAD smoke_gui.py

It switches to Fission 180, checks the ribbon, theme, shortcuts and timeline,
builds a small part, opens a sketch (the SKETCH tab must appear and the ribbon
must stay), leaves Fission 180 (FreeCAD must be restored), saves screenshots and
writes smoke-result.json into FISSION180_SMOKE_OUT (the harness's result). FreeCAD's own exit
code is not reliable for this, so the runner script reads that file to decide pass/fail.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h

OUT_DIR = os.environ.get("FISSION180_SMOKE_OUT") or App.getUserAppDataDir()
EXPECTED_SHORTCUTS = {
    "Fission180_CommandSearch": "S",
    "Fission180_Extrude": "E",
    "Fission180_SketchLine": "L",  # Fusion's chained line (FreeCAD's polyline tool)
}

errors = []  # every [Fission 180] error printed to the console
state = {}


class _ErrorCatcher:
    """Collects console errors so a swallowed exception still fails the test."""

    def __init__(self):
        self._real = App.Console.PrintError

    def __call__(self, msg):
        if "[Fission 180]" in msg:
            errors.append(msg.strip())
        self._real(msg)


check = h.check


def shot(name):
    """Screenshot of the whole virtual screen (includes open menus)."""
    path = os.path.join(OUT_DIR, name)
    screen = QtWidgets.QApplication.primaryScreen()
    ok = screen.grabWindow(0).save(path)
    check("Screenshot %s" % name, ok, path)


def visible_toolbars():
    main = Gui.getMainWindow()
    return [t.objectName() for t in main.findChildren(QtWidgets.QToolBar) if t.isVisible()]


def _build_part():
    import Part

    from fission180 import commands

    Gui.runCommand("Fission180_NewDesign")
    body = commands.active_body()
    check("New Design creates an active body", body is not None)
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = (body.Origin.OriginFeatures[3], [""])  # XY plane
    sketch.MapMode = "FlatFace"
    v = App.Vector
    corners = [v(0, 0, 0), v(40, 0, 0), v(40, 20, 0), v(0, 20, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 10
    App.ActiveDocument.recompute()
    check("Pad volume is 8000 mm^3", abs(pad.Shape.Volume - 8000.0) < 1e-6, pad.Shape.Volume)
    state["sketch"] = sketch


def _preferences():
    """The preferences Fission 180 changes: {(group, name): value or None if unset}."""
    from fission180 import theme

    snapshot = {}
    for path, kind, name, _ in theme.VIEWER_SETTINGS:
        group = App.ParamGet(path)
        exists = name in getattr(group, "Get" + kind + "s")()
        snapshot[(path, name)] = getattr(group, "Get" + kind)(name) if exists else None
    return snapshot


def step_activate():
    state["prefs_before"] = _preferences()
    state["qss_before"] = QtWidgets.QApplication.instance().styleSheet()
    state["toolbars_before"] = visible_toolbars()
    Gui.activateWorkbench("Fission180Workbench")


def step_ribbon():
    from fission180 import registry, ribbon_ui, shell

    check("Workbench activates", Gui.activeWorkbench().name() == "Fission180Workbench")
    from fission180 import gc_main_thread

    # (a worker thread's garbage collection deadlocked FreeCAD with Qt: CI 2026-12-18)
    check("Garbage is collected on the window's thread only", gc_main_thread.installed())
    check(
        "All configured commands exist",
        not sorted(set(registry.MISSING)),
        sorted(set(registry.MISSING)),
    )
    ribbon = shell.ribbon()
    check("Ribbon visible", ribbon is not None and ribbon.isVisible())
    check(
        "Only the ribbon toolbar is visible",
        visible_toolbars() == ["Fission180RibbonBar"],
        visible_toolbars(),
    )
    check("Menu bar hidden like Fusion", not Gui.getMainWindow().menuBar().isVisible())
    check("SOLID tab selected", ribbon.current_tab() == "solid", ribbon.current_tab())
    check("SKETCH tab hidden outside sketches", not ribbon.tab_buttons["sketch"].isVisible())
    groups = ribbon.findChildren(ribbon_ui.GroupWidget)
    solid_titles = [g.group["title"] for g in groups if g.isVisible()]
    check(
        "SOLID groups in Fusion's order",
        # (wave 7) ASSEMBLE stands right after MODIFY, as in Fusion
        solid_titles[:5] == ["CREATE", "MODIFY", "ASSEMBLE", "CONFIGURE", "CONSTRUCT"],
        solid_titles,
    )
    check("Dark theme applied", "Fission180Ribbon" in QtWidgets.QApplication.instance().styleSheet())
    from fission180 import shortcuts

    for name, key in EXPECTED_SHORTCUTS.items():
        got = shortcuts.bound_keys().get(key)
        check("Key %s bound to %s" % (key, name), got == name, got)
    distx = Gui.Command.get("Sketcher_ConstrainDistanceX")
    check(
        "Clashing FreeCAD key parked (L)",
        distx is None or distx.getShortcut() == "",
        distx and distx.getShortcut(),
    )
    _build_part()
    Gui.SendMsgToActiveView("ViewFit")


def step_timeline():
    from fission180 import shell, timeline_ui

    widget = timeline_ui._dock.widget() if timeline_ui._dock else None
    titles = widget.titles() if widget else []
    check("Timeline shows Sketch 1, Extrude 1", titles == ["Sketch 1", "Extrude 1"], titles)
    _check_browser()
    shot("screenshot.png")
    press("S")


def _browser_labels():
    from fission180 import browser_ui

    tree = browser_ui.widget()
    labels = []
    it = QtWidgets.QTreeWidgetItemIterator(tree)
    while it.value():
        labels.append(it.value().text(1))
        it += 1
    return tree, labels


def _check_browser():
    from fission180 import browser_ui

    tree, labels = _browser_labels()
    dock = Gui.getMainWindow().findChild(QtWidgets.QDockWidget, "Model")
    check(
        "Browser replaces the tree inside FreeCAD's dock",
        dock is not None and dock.widget() is tree and dock.windowTitle() == "BROWSER",
    )
    for folder in ("Document Settings", "Named Views", "Origin", "Bodies", "Sketches"):
        check("Browser shows %s" % folder, folder in labels, labels)
    check("Browser hides features (they are in the timeline)", "Pad" not in labels, labels)
    # Click the eye of the sketch: it must show/hide the sketch in the 3D view.
    tree.refresh()
    # The sketch is called what the timeline calls it (Fusion shows one name).
    check("Browser names the sketch like the timeline", "Sketch 1" in tree.labels(), tree.labels())
    item = [
        i for i in tree.findItems("Sketch 1", QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive, 1)
    ][0]
    sketch = App.ActiveDocument.getObject("Sketch")
    before = sketch.ViewObject.Visibility
    tree._clicked(item, 0)
    check("Browser eye toggles visibility", sketch.ViewObject.Visibility != before)
    sketch.ViewObject.Visibility = before


def view_widget():
    area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    return (
        area.activeSubWindow().widget() if area and area.activeSubWindow() else Gui.getMainWindow()
    )


def press(key):
    """A real key press on the 3D view, as the user would type it."""
    widget = view_widget()
    widget.setFocus()
    QtTest.QTest.keyClick(widget, key)


def step_search_open():
    from fission180 import search_ui

    popups = [
        w
        for w in QtWidgets.QApplication.topLevelWidgets()
        if isinstance(w, search_ui.CommandSearchDialog) and w.isVisible()
    ]
    check("Pressing S opens command search", bool(popups))
    for w in popups:
        w.close()


def step_open_menu():
    from fission180 import shell

    # Open the CREATE menu without blocking, for a screenshot of a drop-down.
    group = [
        g
        for g in shell.ribbon().findChildren(__import__("fission180.ribbon_ui").ribbon_ui.GroupWidget)
        if g.isVisible()
    ][0]
    group.menu.popup(group.label.mapToGlobal(QtCore.QPoint(0, group.label.height())))
    state["menu"] = group.menu


def step_menu_shot():
    shot("screenshot-menu.png")
    state["menu"].hide()
    Gui.ActiveDocument.setEdit(state["sketch"].Name)


def step_sketch():
    from fission180 import shell

    ribbon = shell.ribbon()
    check("Editing a sketch keeps the Fission 180 interface", shell.is_on())
    check(
        "SKETCH tab shown while sketching",
        ribbon.current_tab() == "sketch" and ribbon.tab_buttons["sketch"].isVisible(),
        ribbon.current_tab(),
    )
    check(
        "Sketcher toolbars stay hidden",
        visible_toolbars() == ["Fission180RibbonBar"],
        visible_toolbars(),
    )
    shot("screenshot-sketch.png")
    Gui.ActiveDocument.resetEdit()


def step_after_sketch():
    from fission180 import shell

    check(
        "Back to SOLID after the sketch",
        shell.ribbon().current_tab() == "solid",
        shell.ribbon().current_tab(),
    )
    check(
        "FreeCAD toolbars stay hidden after the sketch",
        visible_toolbars() == ["Fission180RibbonBar"],
        visible_toolbars(),
    )


def _top_face_name(obj):
    shape = obj.Shape
    best = max(range(len(shape.Faces)), key=lambda i: shape.Faces[i].CenterOfMass.z)
    return "Face%d" % (best + 1)


def step_presspull():
    """Q with the top face selected, type 5, OK: the box grows to 40x20x15."""
    from fission180 import commands

    body = commands.active_body()
    tip = body.Tip
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(App.ActiveDocument.Name, tip.Name, _top_face_name(tip))
    press("Q")
    panel = Gui.Control.activeDialog() and _active_panel()
    check("Pressing Q opens Press Pull", panel is not None)
    check("Press Pull dialog opens with the face", panel is not None and panel.target is not None)
    check("Press Pull arrow shown in the 3D view", panel is not None and panel.dragger is not None)
    panel.field.widget.setProperty("rawValue", 5.0)
    state["panel"] = panel


def _active_panel():
    from fission180 import presspull_ui

    return presspull_ui.PressPullPanel.last


def step_presspull_ok():
    from fission180 import commands, timeline_ui

    state["panel"].accept()
    body = commands.active_body()
    check(
        "Press Pull +5 gives 12000 mm^3", abs(body.Shape.Volume - 12000.0) < 1e-6, body.Shape.Volume
    )
    timeline_ui._dock.widget().refresh()
    titles = timeline_ui._dock.widget().titles()
    check("Timeline shows Press Pull 1", "Press Pull 1" in titles, titles)
    shot("screenshot-presspull.png")
    # Cancel must leave the model untouched.
    tip = body.Tip
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(App.ActiveDocument.Name, tip.Name, _top_face_name(tip))
    Gui.runCommand("Fission180_PressPull")
    panel = _active_panel()
    panel.field.widget.setProperty("rawValue", -3.0)
    state["panel"] = panel


def step_presspull_cancel():
    from fission180 import commands

    state["panel"].reject()
    body = commands.active_body()
    check(
        "Cancel leaves the part unchanged",
        abs(body.Shape.Volume - 12000.0) < 1e-6,
        body.Shape.Volume,
    )
    check(
        "Cancel removes the unfinished feature",
        len([o for o in body.Group if getattr(o, "Fission180Type", "") == "PressPull"]) == 1,
    )


def step_extrude():
    """A circle sketch on top, E, distance -5: Fusion switches to Cut by itself."""
    import Part

    from fission180 import commands, extrude_ui

    body = commands.active_body()
    top = body.Shape.BoundBox.ZMax
    sketch = body.newObject("Sketcher::SketchObject", "HoleSketch")
    sketch.AttachmentSupport = (body.Origin.OriginFeatures[3], [""])
    sketch.MapMode = "FlatFace"
    sketch.AttachmentOffset = App.Placement(App.Vector(0, 0, top), App.Rotation())
    sketch.addGeometry(Part.Circle(App.Vector(20, 10, 0), App.Vector(0, 0, 1), 4))
    App.ActiveDocument.recompute()
    state["volume_before"] = body.Shape.Volume
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(App.ActiveDocument.Name, sketch.Name)
    press("E")
    panel = extrude_ui.ExtrudePanel.last
    # The dialog starts at 0 (Fusion): the sketch is picked, nothing is built until a distance.
    check(
        "Pressing E opens Extrude with the sketch",
        panel is not None and len(panel.profiles) == 1 and panel.distance.value() == 0.0,
        panel and (panel.profiles, panel.distance.value()),
    )
    panel.distance.widget.setProperty("rawValue", -5.0)
    state["panel"] = panel


def step_extrude_ok():
    import math

    from fission180 import commands, timeline_ui

    panel = state["panel"]
    check(
        "Dragging into the part switches to Cut",
        panel.operation.currentData() == "cut",
        panel.operation.currentData(),
    )
    shot("screenshot-extrude.png")
    panel.accept()
    body = commands.active_body()
    expected = state["volume_before"] - math.pi * 16 * 5
    check(
        "Extrude cut removes pi*4^2*5",
        abs(body.Shape.Volume - expected) < 1e-6,
        (body.Shape.Volume, expected),
    )
    timeline_ui._dock.widget().refresh()
    titles = timeline_ui._dock.widget().titles()
    check("Timeline calls the cut Extrude 2", "Extrude 2" in titles, titles)
    # A short right click on the 3D view opens the marking menu.
    gl = [
        w
        for w in view_widget().findChildren(QtWidgets.QWidget)
        if w.metaObject().className() == "QOpenGLWidget"
    ][0]
    QtTest.QTest.mouseClick(
        gl, QtCore.Qt.RightButton, QtCore.Qt.NoModifier, QtCore.QPoint(300, 300)
    )


def step_marking_menu():
    from fission180 import marking_menu

    menu = marking_menu._last_menu["widget"]
    visible = menu is not None and menu.isVisible()
    check("Right click opens the marking menu", visible)
    if visible:
        check("Marking menu has 8 slots", len(menu.slots) == 8, len(menu.slots))
        check(
            "Slot 1 repeats the last command",
            menu.slots[0].text().startswith("Repeat ") and menu.slots[0].isEnabled(),
            menu.slots[0].text(),
        )
        shot("screenshot-marking-menu.png")
        menu.close()
    menus = [
        w
        for w in QtWidgets.QApplication.topLevelWidgets()
        if isinstance(w, QtWidgets.QMenu) and w.isVisible()
    ]
    check("FreeCAD's own context menu did not open", not menus)


def step_parameters():
    """Change Parameters: add 'wall', drive the Press Pull distance with it."""
    from fission180 import commands, parameters_ui

    Gui.runCommand("Fission180_ChangeParameters")
    dialog = parameters_ui.ParametersDialog.last
    check("Change Parameters opens", dialog is not None and dialog.isVisible())
    dialog.add_parameter("wall", "mm", "5")
    dialog.reload()
    rows = [dialog.model.topLevelItem(i) for i in range(dialog.model.topLevelItemCount())]
    owners = [r.text(0) for r in rows]
    check("Model parameters list the features", "Pad" in owners and "PressPull" in owners, owners)
    press = [r for r in rows if r.text(0) == "PressPull"][0].child(0)
    press.setText(2, "wall * 2")  # Fusion-style: just the parameter name
    App.ActiveDocument.recompute()
    body = commands.active_body()
    pp = [o for o in body.Group if getattr(o, "Fission180Type", "") == "PressPull"][0]
    check("Press Pull follows the parameter", abs(pp.Distance.Value - 10.0) < 1e-9, pp.Distance)
    shot("screenshot-parameters.png")
    dialog.accept()


def step_construct():
    """Construct > Offset Plane on the top face: a datum plane 10 mm above it."""
    from fission180 import commands, construct_ui

    body = commands.active_body()
    tip = body.Tip
    top = tip.Shape.BoundBox.ZMax
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(App.ActiveDocument.Name, tip.Name, _top_face_name(tip))
    Gui.runCommand("Fission180_Construct_OffsetPlane")
    panel = construct_ui.ConstructPanel.last
    check(
        "Offset Plane created from the selected face", panel is not None and panel.datum is not None
    )
    panel.accept()
    App.ActiveDocument.recompute()
    plane = panel.datum
    check(
        "Offset Plane sits 10 mm above the face",
        abs(plane.Placement.Base.z - (top + 10)) < 1e-6,
        plane.Placement.Base.z,
    )


def step_marker():
    """Drag the history marker to the start: an empty design, like Fusion."""
    from fission180 import commands, timeline_ui

    widget = timeline_ui._dock.widget()
    widget.refresh()
    marker = [
        w for w in widget._inner.findChildren(QtWidgets.QFrame) if w.property("role") == "marker"
    ][0]
    first = widget._buttons[0]
    target = marker.mapFromGlobal(first.mapToGlobal(first.rect().center()) - QtCore.QPoint(20, 0))
    QtTest.QTest.mousePress(marker, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, QtCore.QPoint(2, 5))
    QtTest.QTest.mouseMove(marker, target)
    QtTest.QTest.mouseRelease(marker, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, target)
    body = commands.active_body()
    check(
        "Dragging the marker to the start rolls back to an empty design",
        body.Tip is None and body.Shape.isNull(),
        body.Tip and body.Tip.Name,
    )
    widget.refresh()
    widget.step("end")
    check(
        "Go to end rolls forward again",
        body.Tip is not None and body.Tip.Name != "Pad",
        body.Tip and body.Tip.Name,
    )


def step_print():
    """Utilities > 3D Print: a 3MF a slicer can read, with the body's volume."""
    import Mesh

    from fission180 import commands, export_ui

    Gui.runCommand("Fission180_3DPrint")
    dialog = export_ui.PrintDialog.last
    dialog.open_folder.setChecked(False)
    dialog.set_target("file")  # Save file only
    path = os.path.join(OUT_DIR, "print-test.3mf")
    ok = dialog.save(path)
    body = commands.active_body()
    mesh = Mesh.Mesh(path) if ok and os.path.exists(path) else None
    check("3D Print writes a 3MF", mesh is not None and mesh.CountFacets > 0)
    if mesh is not None:
        error = abs(mesh.Volume - body.Shape.Volume) / body.Shape.Volume
        check("3MF volume within 1% of the body", error < 0.01, (mesh.Volume, body.Shape.Volume))
    Gui.activateWorkbench("PartDesignWorkbench")


def step_left():
    from fission180 import shell

    check("Leaving Fission 180 turns the interface off", not shell.is_on())
    check(
        "Stylesheet restored", QtWidgets.QApplication.instance().styleSheet() == state["qss_before"]
    )
    check("Menu bar back", Gui.getMainWindow().menuBar().isVisible())
    after = _preferences()
    changed = {
        k: (state["prefs_before"][k], after[k])
        for k in after
        if after[k] != state["prefs_before"][k]
    }
    check("FreeCAD preferences exactly as before Fission 180", not changed, changed)
    dock = Gui.getMainWindow().findChild(QtWidgets.QDockWidget, "Model")
    from fission180 import browser_ui

    check(
        "FreeCAD's tree is back in its dock",
        dock is not None and dock.isVisible() and dock.widget() is not browser_ui.widget(),
        dock and dock.windowTitle(),
    )
    check("FreeCAD toolbars back", len(visible_toolbars()) > 3, visible_toolbars())
    from fission180 import shortcuts

    check("Keys released after leaving", shortcuts.bound_keys() == {}, shortcuts.bound_keys())
    distx = Gui.Command.get("Sketcher_ConstrainDistanceX")
    check("FreeCAD's own L key given back", distx.getShortcut() == "L", distx.getShortcut())


def step_console_clean():
    check("No [Fission 180] errors on the console", not errors, errors)


def step_started():
    """A fresh profile opens straight in Fission 180, without FreeCAD's Start page (Luca,
    2026-10-16); the Preferences option gives FreeCAD's own start back."""
    from fission180 import preferences_ui, shell, start_in

    wb = Gui.activeWorkbench()
    check("FreeCAD opens in Fission 180", wb is not None and wb.name() == "Fission180Workbench")
    check("Fission 180's interface is on at start", shell.is_on())
    ribbon = shell.ribbon()
    check("Ribbon shown at start", ribbon is not None and ribbon.isVisible())
    check("FreeCAD toolbars hidden at start", len(visible_toolbars()) <= 3, visible_toolbars())
    area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    titles = [w.windowTitle() for w in area.subWindowList()] if area is not None else []
    check("No Start page", not any("Start" in t for t in titles), titles)
    # The splash, Help > About and the installer show this module's VERSION, also on a patch
    # release's program, which was compiled with an earlier number (0.1.0-beta.4.0.1's splash
    # said 0.1.0-beta.3.3: fission180/program_version.py). Stock FreeCAD with the add-on has
    # no compiled Fission 180 version and keeps FreeCAD's.
    from fission180 import __version__, program_version

    built = program_version.built_version(App.ConfigGet)
    shown = {key: App.ConfigGet(key) for key in program_version.SHOWN_KEYS}
    check(
        "The splash and About show this version",
        not built or all(value == __version__ for value in shown.values()),
        {"version": __version__, "built": built, "shown": shown},
    )
    general = App.ParamGet(start_in.GENERAL)
    check(
        "AutoloadModule is Fission 180",
        general.GetString("AutoloadModule") == "Fission180Workbench",
        general.GetString("AutoloadModule"),
    )
    preferences_ui.save({"start_in_fission180": False})
    check(
        "Option off: FreeCAD's own start workbench back",
        general.GetString("AutoloadModule") != "Fission180Workbench"
        and not App.ParamGet(start_in.BACKUP).GetStrings(),
        general.GetString("AutoloadModule"),
    )
    preferences_ui.save({"start_in_fission180": True})
    check("Option on again: opens in Fission 180", start_in.is_set())
    # the rest of this test starts from FreeCAD's own interface, as before
    Gui.activateWorkbench("PartDesignWorkbench")


App.Console.PrintError = _ErrorCatcher()
# The harness runs the steps (since 2026-10-30, the GUI test rework): each starts once the app has
# settled after the one before (FreeCAD started first), no fixed delays; the result is
# smoke-result.json.
STEPS = [
    step_started,
    step_activate,
    step_ribbon,
    step_timeline,
    step_search_open,
    step_open_menu,
    step_menu_shot,
    step_sketch,
    step_after_sketch,
    step_presspull,
    step_presspull_ok,
    step_presspull_cancel,
    step_extrude,
    step_extrude_ok,
    step_marking_menu,
    step_parameters,
    step_construct,
    step_marker,
    step_print,
    step_left,
    step_console_clean,
]
h.run("smoke", STEPS, paced_by="state", check_errors_each_step=False)
