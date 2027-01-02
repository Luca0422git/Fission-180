# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every main screen of the program, one after the other, in the language of FISSION180_LANGUAGE: a picture of each and
what text_room.py measures on it. Started by tools/fission180/language_pictures.sh (no scenario of its own: the tests do
not run it). Writes <screen>.png and result.json into FISSION180_SMOKE_OUT.

FISSION180_SCREENS: only the screens whose names have one of these words ("ribbon,dialog-solid"); "all": also every other
command's dialog. FISSION180_LOOK: dark (usual), light, neon."""

import json
import os
import re
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from Fission180Tests.gui import command_sweep as sweep
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import text_room

WORDS = [w for w in (os.environ.get("FISSION180_SCREENS") or "").split(",") if w and w != "all"]
ALL = "all" in (os.environ.get("FISSION180_SCREENS") or "").split(",")
SIZE = [int(v) for v in (os.environ.get("FISSION180_WINDOW") or "1600x1000").split("x")]
s = sweep.s
result = {"language": os.environ.get("FISSION180_LANGUAGE", "en"), "screens": [], "rows": [], "tofu": [], "plain": [], "failed": []}
_known = {"rows": set(), "tofu": set(), "plain": set()}

# (tab, command, what is selected): the dialogs of a usual day; "all" adds the rest of each tab
DIALOGS = {
    "solid": (
        ("Create Sketch", "nothing"), ("Extrude", "sketch"), ("Revolve", "sketch"), ("Sweep", "nothing"), ("Loft", "nothing"),
        ("Rib", "sketch"), ("Emboss", "sketch"), ("Hole", "face"), ("Thread", "nothing"), ("Box", "face"), ("Coil", "nothing"),
        ("Gear", "nothing"), ("Pipe", "nothing"), ("Code", "nothing"), ("Rectangular Pattern", "body"), ("Circular Pattern", "body"),
        ("Mirror", "body"), ("Thicken", "face"), ("Press Pull", "face"), ("Fillet", "edge"), ("Chamfer", "edge"), ("Shell", "face"),
        ("Draft", "face"), ("Scale", "body"), ("Combine", "two bodies"), ("Volumetric Lattice", "body"), ("Offset Face", "face"),
        ("Split Body", "body"), ("Move/Copy", "body"), ("Align", "nothing"), ("Physical Material", "body"), ("Appearance", "body"),
        ("Manage Materials", "nothing"), ("Change Parameters", "nothing"), ("New Component", "nothing"), ("Joint", "nothing"),
        ("As-built Joint", "nothing"), ("Offset Plane", "face"), ("Measure", "edge"),
        ("Interference", "two bodies"), ("Zebra Analysis", "body"), ("Section Analysis", "face"), ("Properties", "body"),
        ("Hardware...", "nothing"), ("Decal", "face"),
    ),
    "surface": (("Patch", "edge"), ("Ruled", "edge"), ("Trim", "nothing"), ("Extend", "nothing"), ("Stitch", "nothing")),
    "mesh": (("Tessellate", "body"), ("Repair", "mesh"), ("Remesh", "mesh"), ("Reduce", "mesh"), ("Plane Cut", "mesh"), ("Convert Mesh", "mesh")),
    "sheet_metal": (("Flange", "sketch"), ("Convert to Sheet Metal", "face"), ("Sheet Metal Rules", "nothing")),
    "plastic": (("Manage Plastic Rules", "nothing"), ("Boss", "face"), ("Snap Fit", "face"), ("Lip", "nothing"), ("Rest", "face")),
    "utilities": (
        ("3D Print", "body"), ("Export", "body"), ("Export Everything", "nothing"), ("Scripts and Add-Ins", "nothing"),
        ("Add an AI App", "nothing"), ("AI Chat", "nothing"), ("AI Activity", "nothing"), ("Project and Recovery Settings", "nothing"),
        ("Fission 180 Diagnostics", "nothing"),
        ("Report a Problem", "nothing"), ("Command Search", "nothing"),
    ),
}
SIMULATION = ("New Simulation Study", "Study Materials", "Structural Constraints", "Structural Loads", "Contact Manager",
              "Settings", "Local Mesh Control", "Pre-check", "Simplify")
MANUFACTURE = ("New Setup", "2D Pocket", "2D Contour", "Adaptive Clearing", "Drill", "Tool Library")
OTHERS = {
    "animation": ("Transform Components", "Manual Explode", "Create Callout"),
    "render": ("Scene Settings", "Lamps", "Render", "Turntable"),
    "generative": ("New Study", "Study Settings", "Objective", "Ways of Making"),
}


# -- one screen -------------------------------------------------------------------------------------------------
def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def wanted(name):
    return not WORDS or any(w in name for w in WORDS)


def area_of(widgets):
    box = QtCore.QRect()
    for w in widgets:
        box = box.united(QtCore.QRect(w.mapToGlobal(QtCore.QPoint(0, 0)), w.size()))
    return box


def look(name, *widgets):
    """The screen `name`: a picture of these widgets (none: every window) and the measures of their texts."""
    if not wanted(name):
        return
    windows = [w for w in widgets if w is not None] or [w for w in h.top_widgets() if w.isVisible()]
    for w in windows:
        w.window().update()
    h.settle("%s to be drawn" % name)
    box = area_of(windows).adjusted(-6, -6, 6, 6)
    picture = QtWidgets.QApplication.primaryScreen().grabWindow(0)
    picture.copy(box.intersected(picture.rect())).save(os.path.join(h.OUT_DIR, name + ".png"))
    fonts = _fonts(windows)
    found = text_room.rows(windows)
    if main().width() > SIZE[0]:  # (something in it asks for more: on a smaller screen its right side is out of sight)
        found += text_room.grown(main(), SIZE[0])
    for row in found:
        _keep(name, row, fonts)
    for menu in [m for w in windows for m in [w] + w.findChildren(QtWidgets.QMenu) if isinstance(m, QtWidgets.QMenu)]:
        for action in menu.actions():  # (a menu is as wide as its words: only their characters count)
            _characters(name, str(getattr(action.text(), "shown", action.text())), menu.font())
    result["screens"].append(name)
    print("[Fission 180] language walk: %s" % name, flush=True)


def _fonts(windows):
    return windows[0].font() if windows else QtWidgets.QApplication.font()


def _characters(name, text, font):
    lacking = text_room.tofu(text, font)
    if lacking and text not in _known["tofu"]:
        _known["tofu"].add(text)
        result["tofu"].append({"screen": name, "text": text, "characters": lacking})


def _keep(name, row, font):
    text = row["text"]
    _characters(name, text, font)
    key = (row["kind"], re.sub(r"\d+", "", row["widget"]), re.sub(r"[\d.,]+", "0", text))
    if row["missing"] and key not in _known["rows"]:
        _known["rows"].add(key)
        result["rows"].append(dict(row, screen=name))
    if not row["english"] and re.search(r"[A-Za-z]{3}", text) and key not in _known["plain"]:
        _known["plain"].add(key)
        result["plain"].append({"screen": name, "widget": row["widget"], "text": text})


def screen(name, act):
    """A step of the walk: act() shows it and looks. What goes wrong is kept, and the walk goes on."""

    def step():
        t = time.monotonic()
        try:
            act()
        except h.WaitTimeout as exc:
            result["failed"].append({"screen": name, "why": "waited for %s" % exc})
            h.state.pop("stop", None)
        except Exception:
            result["failed"].append({"screen": name, "why": traceback.format_exc()[-1500:]})
        result.setdefault("seconds", {})[name] = round(time.monotonic() - t, 1)
        write()

    step.__name__ = slug(name).replace("-", "_")
    step.timeout_s = 90
    return step


def write():
    result["families"] = text_room.families()
    with open(os.path.join(h.OUT_DIR, "result.json"), "w", encoding="utf-8") as out:
        json.dump(result, out, indent=1, ensure_ascii=False)


# -- the screens ------------------------------------------------------------------------------------------------
def lib(name):
    return __import__("fission180." + name, fromlist=["x"])


def main():
    return Gui.getMainWindow()


def ribbon():
    return lib("shell").ribbon()


def command(tab, label):
    """The ribbon's command called `label` (English) in `tab`: (name, index)."""
    cfg, ui = lib("ribbon_config"), lib("ribbon_ui")
    for one in cfg.TABS:
        if one["id"] == tab:
            for group in one["groups"]:
                for entry in cfg.iter_items(group["items"]):
                    if entry["label"] == label:
                        return ui.resolve(entry["command"], set(Gui.listCommands()))
    return None


def opened():
    """What a command opened: its panel, its window or its menu."""
    popup = QtWidgets.QApplication.activePopupWidget() or QtWidgets.QApplication.activeModalWidget()
    if popup is not None:
        return popup
    panel = lib("taskui").current()
    form = getattr(panel, "form", None)
    if isinstance(form, (list, tuple)):
        form = form[0]
    if isinstance(form, QtWidgets.QWidget) and form.isVisible():
        at = form
        while at.parentWidget() is not None and not isinstance(at, QtWidgets.QDockWidget):
            at = at.parentWidget()
        return at
    for w in h.top_widgets():
        if w is not main() and w.isVisible() and isinstance(w, QtWidgets.QDialog):
            return w
    new = [d for d in docks() if d not in s.get("docks", [])]
    return new[0] if new else (_tasks() if Gui.Control.activeDialog() else None)


def docks():
    return [d for d in main().findChildren(QtWidgets.QDockWidget) if d.isVisible() and not d.visibleRegion().isEmpty()]


def _tasks():
    return next((d for d in docks() if d.objectName() == "Tasks"), None)


def dialog(tab, label, what="nothing", name=""):
    name = name or "dialog-%s-%s" % (tab.replace("_", "-"), slug(label))
    if not wanted(name):
        return []

    def act():
        if sweep.left_open() or sweep.changed(s["base"], sweep.now()):
            sweep.clean()
        sweep._main_window_active()
        if what == "mesh":
            mesh_body()
        else:
            sweep.select(what)
        resolved = command(tab, label)
        if not resolved:
            raise RuntimeError("no command %s in %s" % (label, tab))
        shown, s["docks"] = [], docks()

        def in_modal():  # (the command holds the program until its window closes)
            window = opened()
            if window is not None and not shown:
                shown.append(1)
                look(name, window)
            h.close_menus()
            h.close_modals()

        with sweep.watched(in_modal, label):
            lib("ribbon_ui").run(resolved, label)
            h.settle("%s to start" % label)
        window = opened()
        if window is not None:
            tabs = window.findChildren(QtWidgets.QTabBar)
            look(name, window)
            _other_tabs(name, window, [t for t in tabs if t.isVisible()])
        elif not shown:  # (a line at the pointer that says why, a page beside the 3D view)
            look(name)
            print("[Fission 180] language walk: %s opened no window" % name, flush=True)
        for dock in docks():
            if dock not in s["docks"]:
                dock.close()
        h.close_popups()
        sweep.clean()

    return [screen(name, act)]


def mesh_body():
    """A mesh body in the design (Tessellate's, made once), selected."""
    doc = App.getDocument(s["doc"])
    if doc.getObject(s.get("mesh") or "") is None:
        before = {o.Name for o in doc.Objects}
        sweep.select("body")
        lib("ribbon_ui").run(command("mesh", "Tessellate"), "Tessellate")
        h.wait_for(lambda: lib("taskui").current() is not None, "Tessellate")
        lib("taskui").current().accept()
        h.settle("the mesh body")
        doc.clearUndos()
        s["mesh"] = next((o.Name for o in doc.Objects if o.Name not in before and o.ViewObject is not None and lib("mesh").is_mesh(o)), "")
        s["base"] = sweep.now()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.getObject(s["mesh"]))


def _other_tabs(name, window, bars):
    for bar in bars[:1]:
        for i in range(1, bar.count()):
            if bar.isTabVisible(i) and bar.isTabEnabled(i):
                bar.setCurrentIndex(i)
                h.settle("the tab")
                look("%s-tab%d" % (name, i + 1), window)


def home():
    from fission180 import home_ui

    def act():
        if not home_ui.is_active():
            home_ui.show()
            h.settle("Home")
        look("home")

    return [screen("home", act)]


def ribbon_tabs(prefix, tabs, force=False):
    steps = []
    for tab in tabs:
        name = "ribbon-%s-%s" % (prefix, tab.replace("_", "-"))
        if wanted(name):
            steps.append(screen(name, lambda t=tab, n=name: _ribbon_tab(n, t, force)))
    return steps


def _ribbon_tab(name, tab, force):
    bar = ribbon()
    was, hidden = bar.current_tab(), bar.tab_buttons[tab].isHidden()
    if hidden and force:
        bar.tab_buttons[tab].setVisible(True)
    bar.select_tab(tab)
    h.settle("the tab %s" % tab)
    look(name, *([] if not force else [bar]))
    if hidden and force:
        bar.tab_buttons[tab].setVisible(False)
        bar.select_tab(was)


def menus():
    """The drop-downs of the SOLID tab's groups, the File menu, the workspace menu."""
    bar = ribbon()

    def act():
        bar.select_tab("solid")
        for group in bar.page_groups["solid"]:
            name = "menu-solid-" + slug(group.group["title"])
            if wanted(name):
                group.menu.popup(group.label.mapToGlobal(QtCore.QPoint(0, group.label.height())))
                h.settle("the menu")
                look(name, group.menu)
                h.close_menus()
        for name, open_it in (
            ("menu-workspace", lambda: bar._workspace_menu(bar.workspace)),
            ("menu-app", lambda: bar._show_app_menu(bar.workspace)),
        ):
            if wanted(name):
                with sweep.watched(lambda n=name: (look(n, opened()), h.close_menus()), name):
                    open_it()

    return [screen("menu", act)] if any(wanted("menu-" + n) for n in ("solid", "workspace", "app")) else []


def design():
    def act():
        sweep.no_outside()
        s["workspace"], s["design"] = None, None
        h.close_popups()
        sweep.build()
        look("design")

    return [screen("design", act)]


def browser():
    """The browser with its folders open, and a right-click menu of it and of the timeline."""

    def act():
        from Fission180Tests.gui import menu_sweep, timeline_input

        timeline_input.tree().expandAll()
        look("browser", timeline_input.tree().window())
        for where, spot in (("browser", _body_row), ("timeline", _step)):
            view, at = spot(menu_sweep)
            if view is None:
                continue
            event = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, at, view.mapToGlobal(at))
            with sweep.watched(lambda n=where: (look("menu-%s-row" % n, opened()), h.close_menus()), where):
                QtWidgets.QApplication.sendEvent(view, event)
                h.settle("the menu")

    return [screen("browser", act)] if wanted("browser") else []


def _body_row(menu_sweep):
    for kind, key, _label in menu_sweep.browser_rows():
        if kind == "body":
            return menu_sweep._browser_spot(key)
    return None, None


def _step(menu_sweep):
    spot = getattr(menu_sweep, "_timeline_spot", None)
    for _kind, name, _label in menu_sweep.timeline_steps():
        if spot is not None:
            return spot(name)
    return None, None


def sketch():
    def act():
        doc = App.getDocument(s["doc"])
        Gui.activeDocument().setEdit(doc.getObject(s["sketch"]).Name)
        h.wait_for(lambda: h.in_sketch() is not None, "the sketch to open")
        h.settle("the sketch")
        if wanted("sketch"):
            look("sketch")
        for label in ("Fillet", "Offset", "Rectangular Pattern", "Text", "Sketch Dimension", "Project"):
            name = "sketch-" + slug(label)
            if not wanted(name):
                continue
            with sweep.watched(lambda n=name: (look(n, opened()), h.close_menus(), h.close_modals()), label):
                lib("ribbon_ui").run(command("sketch", label), label)
                h.settle("%s to start" % label)
            look(name)
            h.press(QtCore.Qt.Key_Escape)
            h.settle("%s to end" % label)
        lib("commands").leave_edit()
        sweep.clean()

    return [screen("sketch", act)] if "sketch" in "".join(WORDS) or not WORDS else []


def preferences():
    def act():
        ui = lib("preferences_ui")
        for page, _title, _parent in lib("prefs_core").pages():
            if wanted("preferences-" + page):
                window = ui.show(page)
                h.settle("Preferences")
                look("preferences-" + slug(page), window)
        ui.show().reject()

    return [screen("preferences", act)] if any(wanted("preferences-" + p) for p, _t, _x in lib("prefs_core").pages()) else []


def messages():
    """Boxes with a long question, and a file window (Qt's own)."""

    def act():
        from fission180.i18n import tr

        box = QtWidgets.QMessageBox(main())
        box.setWindowTitle(tr("Preferences"))
        box.setText(tr("No recent designs yet. Click New design to start one, or Open... to open a design. The designs you open and save show here."))
        for button in (QtWidgets.QMessageBox.Save, QtWidgets.QMessageBox.Discard, QtWidgets.QMessageBox.Cancel):
            box.addButton(button)
        box.open()
        h.settle("the box")
        look("message", box)
        box.reject()

    return [screen("message", act)] if wanted("message") else []


def workspace(name, tabs, dialogs=(), prepare=None):
    steps = []
    names = ["ribbon-%s-%s" % (name, t.replace("_", "-")) for t in tabs] + ["dialog-%s-%s" % (t.replace("_", "-"), slug(d)) for t in tabs for d in dialogs]
    if not any(wanted(n) for n in names) and not ALL:
        return []

    def enter():
        sweep.clean()
        s["workspace"], s["study"] = name, name == "simulation"
        sweep.build()
        if prepare is not None:
            prepare()
        s["base"] = sweep.now()

    steps.append(screen("workspace-" + name, enter))
    steps += ribbon_tabs(name, tabs)
    for tab in tabs:
        have = {e["label"] for t in lib("ribbon_config").TABS if t["id"] == tab for g in t["groups"] for e in lib("ribbon_config").iter_items(g["items"])}
        for label in dialogs:
            if label in have:
                steps += dialog(tab, label)
        if ALL:
            steps += rest(tab, dialogs)

    def leave():
        sweep.clean()
        s["workspace"], s["study"] = None, None
        lib("ribbon_ui").switch_workspace("design")
        h.settle("the design")
        sweep.build()

    return steps + [screen("workspace-%s-left" % name, leave)]


def rest(tab, done):
    cfg, steps, seen = lib("ribbon_config"), [], set(done)
    for one in cfg.TABS:
        if one["id"] != tab:
            continue
        for group in one["groups"]:
            if group["title"] in ("SELECT",) or (tab not in ("solid", "rnd_render") and group["title"] in ("INSPECT", "INSERT", "ASSEMBLE", "CONSTRUCT", "CONFIGURE")):
                continue
            for entry in cfg.iter_items(group["items"]):
                if entry["label"] not in seen and entry["label"] not in sweep.AT_ONCE and command(tab, entry["label"]):
                    seen.add(entry["label"])
                    steps += dialog(tab, entry["label"], "face")
    return steps


def drawing():
    if not any(wanted(n) for n in ("drawing", "dialog-drawing", "ribbon-drawing")):
        return []

    def act():
        sweep.clean()
        lib("ribbon_ui").switch_workspace("design")
        h.settle("the design")
        s["docks"] = docks()
        Gui.Selection.clearSelection()
        Gui.runCommand("Fission180_NewDrawing")
        h.wait_for(lambda: opened() is not None, "Create Drawing")
        look("dialog-drawing-create-drawing", opened())
        lib("taskui").current().accept()
        h.wait_for(lambda: lib("drawing_ui").is_on(), "the drawing", 60)
        h.settle("the drawing", 60)
        look("dialog-drawing-base-view", opened())
        panel = lib("taskui").current()
        if panel is not None:
            panel.accept()
        h.settle("the drawing", 60)
        look("ribbon-drawing-drawing")
        s["docks"] = docks()
        for label in ("Projected View", "Section View", "Dimension", "Text", "Title Block", "Document Settings", "Table", "Feature Control Frame",
                      "Surface Texture", "Export PDF"):
            name = "dialog-drawing-" + slug(label)
            if not wanted(name):
                continue
            with sweep.watched(lambda n=name: (look(n, opened()), h.close_menus(), h.close_modals()), label):
                lib("ribbon_ui").run(command("drawing", label), label)
                h.settle("%s to start" % label, 60)
            if opened() is not None:
                look(name, opened())
            panel = lib("taskui").current()
            if panel is not None:
                panel.reject()
            h.close_popups()
            h.settle("%s to close" % label, 60)
        lib("ribbon_ui").switch_workspace("design")
        h.settle("the design")
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        sweep.build()

    step = screen("drawing", act)
    step.timeout_s = 180
    return [step]


def electronics():
    names = ("ribbon-electronics-schematic", "ribbon-electronics-board", "ribbon-electronics-3d")
    if not any(wanted(n) for n in names):
        return []

    def act():
        from Fission180Tests import ecad_lamp
        from fission180 import electronics as design_of, electronics_ui as ui

        sweep.clean()
        lamp = design_of.create(App.getDocument(s["doc"]), "Lamp", design=ecad_lamp.lamp())
        for kind, name in (("elec_schematic", names[0]), ("elec_pcb", names[1]), ("elec_library", "ribbon-electronics-library")):
            ui.open_editor(kind, lamp)
            h.wait_for(lambda k=kind: ui.editor_in_front() == k or k == "elec_library", name)
            h.settle(name)
            look(name)
        ui.show_board3d(lamp)
        h.settle("the board in 3D")
        look(names[2])
        lib("ribbon_ui").switch_workspace("design")
        h.settle("the design")
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        sweep.build()

    step = screen("electronics", act)
    step.timeout_s = 180
    return [step]


# -- the walk ---------------------------------------------------------------------------------------------------
def setup():
    theme = lib("theme")
    for module in ("render", "render_ui"):  # (its windows show without the renderer, which no test computer has)
        lib(module).problem = lambda *_a, **_k: None
    text_room.listen()
    Gui.activateWorkbench("Fission180Workbench")
    if os.environ.get("FISSION180_LOOK", "dark") != "dark":
        theme.set_theme(os.environ["FISSION180_LOOK"])
    main().showNormal()
    main().move(0, 0)
    main().resize(*SIZE)
    h.settle("the window")
    steps = home() + design()
    for tab in ("solid", "surface", "mesh", "sheet_metal", "plastic", "utilities"):
        steps += ribbon_tabs("design", (tab,))
    steps += ribbon_tabs("other", ("form", "mesh_direct", "flat_pattern", "sketch"), force=True)
    steps += menus() + browser() + messages() + preferences() + sketch()
    for tab, dialogs in DIALOGS.items():
        for label, what in dialogs:
            steps += dialog(tab, label, what)
        if ALL:
            steps += rest(tab, [label for label, _what in dialogs])
    steps += workspace("simulation", ("sim_setup", "sim_results"), SIMULATION)
    steps += workspace("manufacture", ("cam_milling",), MANUFACTURE)
    steps += workspace("animation", ("anim_animation",), OTHERS["animation"])
    steps += workspace("render", ("rnd_render",), OTHERS["render"])
    steps += workspace("generative", ("gen_design",), OTHERS["generative"])
    steps += drawing() + electronics()
    h.add_steps(steps + [end])


def end():
    result["whole"] = True
    write()
    for name in list(App.listDocuments()):
        App.closeDocument(name)


if __name__ == "__main__":
    os.environ.setdefault("FISSION180_GENERATIVE", "1")
    h.run("language_walk", [setup], check_errors_each_step=False, paced_by="state")
