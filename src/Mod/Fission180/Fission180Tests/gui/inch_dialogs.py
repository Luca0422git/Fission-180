# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every command's dialog in a design in INCHES: no text in it says millimetres, and no value
box starts with a crooked number (1 mm shown as 0.04 in).

The part is a round number of inches everywhere (command_sweep, s["inch"]), so every length a
dialog shows must be one: a thousandth or a sixty-fourth of an inch.

run(name, tabs): the scenarios dialogs_inch_*.py. <name>-report.json has every text and every
value of every dialog (for a person to page through).

Each command is opened once, with the selection that makes its dialog show most (BEST, else the
scenario's first situation), and only in the scenario of the first tab that has it. By hand,
after work on many dialogs: FISSION180_INCH_EVERY=1 opens each with every situation of the
scenario and in every tab (for SOLID that took over 10 minutes on a busy machine)."""

import json
import os
import re

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import command_sweep as sweep
from Fission180Tests.gui import harness as h

s = sweep.s
report = []
METRIC = re.compile(
    r"(?<![A-Za-z+])(?:mm|cm|\u00b5m|\u03bcm|um|MPa|kPa|kg|N|Nm|N\u00b7m)(?![A-Za-z])"
)
IN = 25.4
EVERY = os.environ.get("FISSION180_INCH_EVERY") == "1"
# label -> the selection its dialog shows more with (the others show as much with nothing)
BEST = {
    "Boss": "face",
    "Boundary Fill": "face",
    "Circular Pattern": "face",
    "Flange": "edge",
    "Hardware...": "edge",
    "Hem": "edge",
    "Hole": "face",
    "Loft": "face",
    "Manual Explode": "component",
    "Measure": "face",
    "Mirror": "edge",
    "New Component": "body",
    "Offset Face": "edge",
    "Pattern on Path": "face",
    "Pipe": "edge",
    "Rectangular Pattern": "face",
    "Revolve": "edge",
    "Sweep": "edge",
    "Trim": "face",
}
FROM_THE_PART = ("Maximum Size",)  # (Select By Size starts with the diagonal of the body)
BOARD = 1.6  # mm: what a circuit board is made as everywhere, "0.063 in" to a person who thinks in inches


def a_board(case, row, mm):
    """Create PCB starts at the thickness boards are sold in, not at a rounded one nobody makes."""
    return row == "Thickness" and " PCB, " in case and mm == BOARD


def round_inches(mm):
    """A length a person in an inch design would type: thousandths or 1/64 in, and ten
    thousandths where it is smaller than those (a tolerance)."""
    value = abs(mm) / IN
    fine = (10000.0,) if value < 0.001 else ()
    return any(abs(value * n - round(value * n)) < 1e-6 for n in (1000.0, 64.0) + fine)


def without_names(text):
    """The text without the names of the rule libraries ("Steel (mm)", "ABS 2 mm") and of the test's own
    folder: mktemp made "tmp.Y5N96GU07k" of it once, and "5N" is no unit there."""
    from fission180 import plastic_core, sheetmetal_core

    text = re.sub(r"\btmp\.\w+", "", text)
    names = [r["name"] for r in list(sheetmetal_core.LIBRARY) + list(plastic_core.LIBRARY)]
    for rule in sorted(names, key=len, reverse=True):
        text = text.replace(rule, "")
    return text


def texts(widget):
    """[(what it is, its text)] of everything visible in a dialog."""
    found = []

    def put(kind, text):
        text = re.sub(r"<[^>]*>", "", text or "").strip()
        if text:
            found.append((kind, text))

    for w in [widget] + widget.findChildren(QtWidgets.QWidget):
        try:
            if not w.isVisible():
                continue
            if isinstance(w, QtWidgets.QLabel):
                put("label", w.text())
            elif isinstance(w, QtWidgets.QAbstractButton):
                put("button", w.text())
            elif isinstance(w, QtWidgets.QComboBox):
                for i in range(w.count()):
                    put("list", w.itemText(i))
            elif isinstance(w, QtWidgets.QGroupBox):
                put("group", w.title())
            elif isinstance(w, QtWidgets.QAbstractSpinBox):
                put("box", w.text())
            elif isinstance(w, QtWidgets.QLineEdit):
                put("line", w.text())
                put("line", w.placeholderText())
            elif isinstance(w, QtWidgets.QAbstractItemView) and w.model() is not None:
                model = w.model()
                top = QtCore.QModelIndex()
                try:
                    columns = model.columnCount(top)
                except TypeError:  # (a list model's is private in PySide)
                    columns = 1
                for r in range(min(200, model.rowCount(top))):
                    for c in range(columns):
                        put("table", str(model.index(r, c).data() or ""))
            put("tooltip", w.toolTip())
        except RuntimeError:
            continue
    return found


def boxes(widget):
    """[(the row's label, text, value in mm)] of the visible boxes that hold a length."""
    found = []
    for w in widget.findChildren(QtWidgets.QAbstractSpinBox):
        try:
            if not w.isVisible() or w.property("rawValue") is None:
                continue
            held = w.property("value")
            if held is None or str(held.Unit.Type if held.Unit.Type else "") != "Length":
                continue
            found.append((_row(w), w.text(), float(w.property("rawValue"))))
        except (RuntimeError, AttributeError):
            continue
    return found


def _row(widget):
    """The label left of a box, or its own name."""
    at = widget.mapToGlobal(QtCore.QPoint(0, widget.height() // 2))
    best, near = "", None
    for label in widget.window().findChildren(QtWidgets.QLabel):
        if not label.isVisible() or not label.text():
            continue
        p = label.mapToGlobal(QtCore.QPoint(label.width(), label.height() // 2))
        if abs(p.y() - at.y()) > 10 or p.x() > at.x() + 2:
            continue
        if near is None or p.x() > near:
            best, near = label.text(), p.x()
    return best or widget.objectName()


def in_the_view(form):
    """The value boxes floating in the 3D view."""
    main = Gui.getMainWindow()
    area = main.findChild(QtWidgets.QMdiArea)
    return [
        w
        for w in (area.findChildren(QtWidgets.QAbstractSpinBox) if area is not None else [])
        if w.isVisible() and not form.isAncestorOf(w)
    ]


def feeds(widget):
    """[(the row's label, text, in/min)] of the visible feedrates."""
    from fission180 import length_spin

    return [
        (_row(w), w.text(), w.value() / IN)
        for w in widget.findChildren(length_spin.InchFeedBox)
        if w.isVisible()
    ]


def look_at(form, case):
    """Look at a dialog, each of its tabs in turn (only what is in sight can be read)."""
    tabs = next((w for w in form.findChildren(QtWidgets.QTabWidget) if w.isVisible()), None)
    if tabs is None or tabs.count() < 2:
        return _look(form, case)
    wrong, first = [], tabs.currentIndex()
    for i in range(tabs.count()):
        if tabs.isTabEnabled(i):
            tabs.setCurrentIndex(i)
            wrong += _look(form, "%s, tab %s" % (case, tabs.tabText(i)))
    tabs.setCurrentIndex(first)
    return wrong


def _look(form, case):
    h.settle("the dialog to be laid out")
    entry = {"case": case, "texts": texts(form), "boxes": boxes(form), "wrong": []}
    entry["feeds"] = feeds(form)
    for w in in_the_view(form):
        entry["texts"].append(("in the view", w.text()))
    entry["wrong"] = [
        "%s says %r" % (kind, text[:110])
        for kind, text in entry["texts"]
        if METRIC.search(without_names(text))
    ]
    entry["wrong"] += [
        "%s starts at %s (%.4f mm, %.5f in)" % (row, text, mm, mm / IN)
        for row, text, mm in entry["boxes"]
        if row not in FROM_THE_PART and not round_inches(mm) and not a_board(case, row, mm)
    ]
    entry["wrong"] += [
        "%s starts at %s" % (row, text)
        for row, text, feed in entry["feeds"]
        if abs(feed - round(feed)) > 1e-6
    ]
    entry["wrong"] += [  # (0.0004 in is no "0.000 in")
        "%s shows %s for %.5f in" % (row, text, mm / IN)
        for row, text, mm in entry["boxes"]
        if abs(mm) > 1e-9 and not re.search(r"[1-9]", text)
    ]
    report.append(entry)
    return entry["wrong"]


def one(tab, label, resolved, what):
    from fission180 import ribbon_ui, taskui

    case = "%s > %s, %s selected" % (tab, label, what)
    if sweep.changed(s["base"], sweep.now()) or sweep.left_open():
        sweep.clean()
    sweep._main_window_active()
    sweep.select(what)
    h.settle("the selection")
    windows = []

    def in_modal():
        window = QtWidgets.QApplication.activeModalWidget()
        if window is not None:
            windows.append(look_at(window, case + " (window)"))
        h.close_menus()
        h.close_modals()

    with sweep.watched(in_modal, label):
        ribbon_ui.run(resolved, label)
        h.settle("%s to start" % label)
    panel = taskui.current()
    wrong = [x for found in windows for x in found]
    if panel is not None and getattr(panel, "form", None) is not None:
        form = panel.form if isinstance(panel.form, QtWidgets.QWidget) else panel.form[0]
        wrong += look_at(form, case)
        panel.reject()
        h.settle("%s to close" % label)
    else:
        own = sweep._window()
        if own is not None:
            wrong += look_at(own, case + " (window)")
    print("[Fission 180] inch dialog: %s -> %s" % (case, wrong or "ok"), flush=True)
    if wrong:
        h.check(case, False, wrong)
    h.close_popups()


def run(
    name, tabs, situations=("nothing", "face"), skip_groups=(), workspace=None, least=8, skip=()
):
    only = [x for x in (os.environ.get("SWEEP_ONLY") or "").split(",") if x]

    def setup():
        from fission180 import ribbon_config as cfg
        from fission180 import ribbon_ui

        Gui.activateWorkbench("Fission180Workbench")
        sweep.no_outside()
        s["inch"] = True
        s["workspace"] = workspace
        s["study"] = workspace == "simulation"
        sweep.build()
        available = set(Gui.listCommands())
        steps, seen = [], set()
        if not EVERY and workspace is None and "solid" not in tabs:
            # (Fillet, Appearance... are in several tabs: dialogs_inch_solid looks at them)
            solid = next(tab for tab in cfg.TABS if tab["id"] == "solid")
            for grp in solid["groups"]:
                for entry in cfg.iter_items(grp["items"]):
                    seen.add(ribbon_ui.resolve(entry["command"], available))
        for tab in cfg.TABS:
            if tab["id"] not in tabs:
                continue
            for grp in tab["groups"]:
                if grp["title"] in skip_groups:
                    continue
                for entry in cfg.iter_items(grp["items"]):
                    resolved = ribbon_ui.resolve(entry["command"], available)
                    if not resolved or resolved[0] == "__menu__" or resolved in seen:
                        continue
                    seen.add(resolved)
                    if entry["label"] in tuple(sweep.AT_ONCE) + tuple(skip):
                        continue
                    if only and entry["label"] not in only:
                        continue
                    steps.append(_step(tab["id"], entry["label"], resolved, situations))
        h.add_steps(steps + [write_report])

    def write_report():
        h.check("dialogs were looked at", len(report) >= (1 if only else least), len(report))
        with open(os.path.join(h.OUT_DIR, name + "-report.json"), "w") as f:
            json.dump(report, f, indent=1)

    h.run(name, [setup], paced_by="state")


def the_tabs_own_body(tab):
    """SHEET METAL works on a sheet metal body, MESH on a mesh body: one beside the block (made
    when its tab begins, picked from then on)."""
    if s.get("own") == tab:
        return
    s.setdefault("block", s["body"])
    s.update(own=tab, body=s["block"], names={})
    if tab not in ("sheet_metal", "mesh"):
        return
    doc = App.getDocument(s["doc"])
    if tab == "mesh":
        import Mesh

        made = doc.addObject("Mesh::Feature", "MeshBlock")
        made.Mesh = Mesh.createBox(2.3 * IN, 1.5 * IN, 0.5 * IN)
        made.Placement.Base = App.Vector(6 * IN, 0, 0)
        s["names"] = {"face": "", "edge": ""}
    else:
        from Fission180Tests.gui import smmore_steps
        from fission180 import sheetmetal_flange, sketch_ui

        home = smmore_steps.new_body()
        plate = sketch_ui.create_sketch(home, (sketch_ui.origin_planes(home)["XY_Plane"], ""))
        h.draw_rectangle(plate, 4 * IN, 0, 6 * IN, 1.5 * IN)
        doc.recompute()
        step = sheetmetal_flange.make(doc, "base", [(plate, "InternalFace1")])
        made = step.getParentGeoFeatureGroup()
        shape = made.Shape
        flat = max(range(len(shape.Faces)), key=lambda i: shape.Faces[i].CenterOfMass.z)
        top = shape.Faces[flat].CenterOfMass.z
        edge = next(
            i
            for i, e in enumerate(shape.Edges, 1)
            if abs(e.CenterOfMass.z - top) < 1e-6 and e.CenterOfMass.x > 5.9 * IN
        )
        s["names"] = {"face": "Face%d" % (flat + 1), "edge": "Edge%d" % edge}
    doc.recompute()
    s["body"] = made.Name
    h.fit()
    h.settle("the %s body" % tab)
    s["base"] = sweep.now()


def _step(tab, label, resolved, situations):
    def step():
        the_tabs_own_body(tab)
        best = "body" if tab == "mesh" else BEST.get(label, situations[0])
        for what in situations if EVERY else (best,):
            one(tab, label, resolved, what)

    step.__name__ = "%s > %s" % (tab, label)
    step.timeout_s = 60
    return step
