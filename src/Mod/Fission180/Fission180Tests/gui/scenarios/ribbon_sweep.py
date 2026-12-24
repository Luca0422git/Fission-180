# SPDX-License-Identifier: LGPL-2.1-or-later
"""Press every command of the SOLID, SKETCH and UTILITIES tabs once, the way a curious user
would (nothing selected, a simple part on screen), and record what each does:
errors, pop-ups, a task panel. An error or a pop-up is a FAIL. Also writes
ribbon_sweep-report.json with one entry per command."""

import json
import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import harness as h

TABS = tuple((os.environ.get("SWEEP_TABS") or "solid,sketch,utilities").split(","))
# Dialogs that are the command itself (Fusion opens a window for these too).
INTENDED = {
    "VR (beta)": "VR",  # a full build on a machine without a headset: it says so
    "Insert SVG": "Insert SVG",  # the file picker (insert_ui.TITLES)
    "Insert DXF": "Insert DXF",
    "Insert Mesh": "Insert Mesh",
    "Insert STEP": "Insert STEP",
    "Canvas": "Insert Canvas",
    # Fusion saves the open design before inserting another one into it: an unsaved
    # design (the sweep's) gets the Save dialog first (versions_ui.save_design).
    "Insert Component": "Save",
    "My Library...": "My Library",  # (a window of its own: search, folders, pictures)
    "Change Parameters": "Parameters",
    "Manage Materials": "Material Browser",
    "Decal": "Insert Decal",  # the picture's file picker (decal_ui.pick_image)
    "Derive": "Save",  # Derive takes the saved design: an unsaved one is saved first
    "Insert Derive": "Save",  # the source is kept relative to this design: saved first
    "3D Print": "3D Print",
    "Create Configured Design": "Configuration Table: Sweep",
    "Configuration Table": "Configuration Table: Sweep",
    "Export Configurations": "Export Configurations",
    "Sheet Metal Rules": "Sheet Metal Rules",  # the rules window (sheetmetal_rules_ui)
    "Export": "Export",
    "Export Everything": "Export everything to",  # the folder picker
    "Scripts and Add-Ins": "Scripts and Add-Ins",
    # Fission 180's own question before the Add-on Manager's first start (never FreeCAD's
    # "Addon Manager Warning")
    "Add-on Manager": "Add-on Manager",
    "Add an AI App": "Add an AI app",
    "Preferences": "Preferences",
    "Project and Recovery Settings": "Project and Recovery Settings",
    "Save As": "Save As",
    "Fission 180 Diagnostics": "Fission 180 Diagnostics",
    "Report a Problem": "Report a Problem",
    "Command Search": "CommandSearchDialog",
    "Properties": "Properties",  # the floating list of mass, volume... (properties_ui, wave 7)
}
report = []
# Known problems that a feature branch is fixing right now: reported, not failed,
# so the quick update can still be packaged. Remove an entry when it is fixed.
KNOWN = {}


def setup():
    from fission180 import ribbon_config as cfg, ribbon_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("Sweep")
    _make_part()
    available = set(Gui.listCommands())
    seen = set()
    steps = []
    for tab in cfg.TABS:
        if tab["id"] not in TABS:
            continue
        for grp in tab["groups"]:
            for entry in cfg.iter_items(grp["items"]):
                resolved = ribbon_ui.resolve(entry["command"], available)
                if not resolved or resolved[0] == "__menu__":
                    continue
                if (tab["id"], resolved) in seen:
                    continue
                seen.add((tab["id"], resolved))
                steps.append(_step(tab["id"], grp["title"], entry["label"], resolved))
    steps.append(write_report)
    h.add_steps(steps)


def _make_part():
    from fission180 import commands, extrude, sketch_ui

    body = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    sk = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    h.draw_rectangle(sk, 0, 0, 40, 30)
    extrude.make(body, sk, {"distance": 10.0})
    App.ActiveDocument.recompute()
    h.fit()


def _cleanup():
    h.close_menus()
    h.close_popups()
    try:  # (Create Form stays open until its Finish or Cancel: every command after it was refused)
        from fission180 import form_ui

        if form_ui.is_open():
            Gui.runCommand("Fission180_FormCancel")
            h.settle("the form to be cancelled")
    except Exception:
        pass
    try:
        from fission180 import taskui

        current = taskui.current()
        if current is not None:
            current.reject()
    except Exception:
        pass
    try:
        if Gui.Control.activeDialog():
            Gui.Control.closeDialog()
    except Exception:
        pass
    try:
        from fission180 import commands

        commands.leave_edit()  # never resetEdit(): crashes with a sketch tool active
    except Exception:
        pass
    h.close_popups()


def _open_sketch():
    from fission180 import commands, sketch_ui

    body = commands.find_body()
    planes = sketch_ui.origin_planes(body)
    sk = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    Gui.ActiveDocument.setEdit(sk.Name)
    QtWidgets.QApplication.processEvents()


def _step(tab, group, label, resolved):
    def step():
        from fission180 import ribbon_ui

        entry = {"tab": tab, "group": group, "label": label, "command": resolved[0]}
        _cleanup()
        Gui.Selection.clearSelection()
        if tab == "sketch":
            _open_sketch()
        h.new_errors()

        looked = {"it": False}

        def look():  # runs even while a modal pop-up blocks the command
            looked["it"] = True
            entry["popups"] = [p for p in h.popups() if p != INTENDED.get(label)]
            entry["in_edit"] = str(Gui.ActiveDocument.getInEdit())
            entry["task_panel"] = bool(Gui.Control.activeDialog())
            report.append(entry)
            if label in KNOWN and entry["popups"]:
                print("[Fission 180] ribbon_sweep KNOWN: %s: %s" % (label, KNOWN[label]), flush=True)
                entry["popups"] = []
            h.check("No pop-up from %s > %s" % (tab, label), not entry["popups"], entry["popups"])
            if entry["popups"]:
                h.shot("popup-%s-%s" % (tab, label.replace(" ", "_").replace("/", "_")))
            _cleanup()

        # a pop-up (modal: it runs its own loop inside the command) is looked at from inside
        # it, a menu too (FreeCAD Tools: it stays until it is closed); with none, once the
        # command has settled
        def waits():
            return bool(h.popups()) or QtWidgets.QApplication.activePopupWidget() is not None

        watch = h.when(waits, look, "the command %s" % label)
        try:
            ribbon_ui.run(resolved, label)
            QtWidgets.QApplication.processEvents()
            if not looked["it"]:
                h.settle("%s to settle" % label)
        finally:
            watch["cancelled"] = True
        if not looked["it"]:
            look()

    step.__name__ = "%s: %s > %s" % (tab, group, label)
    step.known = label in KNOWN
    step.entry_label = label
    return step


def write_report():
    with open(os.path.join(h.OUT_DIR, "ribbon_sweep-report.json"), "w") as f:
        json.dump(report, f, indent=1)


h.run("ribbon_sweep", [setup], paced_by="state")
