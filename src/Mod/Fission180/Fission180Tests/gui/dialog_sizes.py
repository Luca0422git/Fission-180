# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every command's dialog on a small window (1024 x 640), in each look: OK and Cancel in sight,
nothing wider than the panel, no text cut off, no button without a readable face.

run(name, tabs, look): the scenarios dialogs_small_*.py. A picture of every dialog goes to
<name>-dialogs/ (for a person to page through); <name>-report.json lists what is wrong."""

import json
import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import command_sweep as sweep
from Fission180Tests.gui import harness as h

SIZE = (1024, 640)
s = sweep.s
report = []


def cut_texts(form):
    """Texts wider than what shows them: [description]."""
    found = []
    kinds = (QtWidgets.QLabel, QtWidgets.QAbstractButton, QtWidgets.QComboBox)
    for w in form.findChildren(QtWidgets.QWidget):
        try:
            if not isinstance(w, kinds) or not w.isVisible() or w.width() < 2:
                continue
            if isinstance(w, QtWidgets.QLabel):
                text = w.text()
                if not text or w.wordWrap() or "<" in text or not w.pixmap().isNull():
                    continue
                room = w.contentsRect().width()
            elif isinstance(w, QtWidgets.QComboBox):
                text, room = w.currentText(), w.width() - 18
            else:
                text = w.text().replace("&", "")
                room = w.width() - (w.iconSize().width() if not w.icon().isNull() else 0)
                if isinstance(w, QtWidgets.QToolButton):
                    if w.toolButtonStyle() == QtCore.Qt.ToolButtonIconOnly and not w.icon().isNull():
                        continue
                if "\u2026" in text and w.toolTip():
                    continue  # shortened on purpose, whole in its tooltip
            need = max(w.fontMetrics().horizontalAdvance(line) for line in text.split("\n") or [""])
            if need > room + 1:
                found.append("%s %r cut (%d of %d px)" % (type(w).__name__, text[:60], room, need))
        except RuntimeError:
            continue
    return found


def past_the_window(form):
    """How many pixels of the dialog lie past the main window's right edge (FreeCAD widens its
    panel for a dialog that needs more, without a scroll bar: Boss' X buttons were out there)."""
    main = Gui.getMainWindow()
    right = form.mapToGlobal(QtCore.QPoint(form.width(), 0)).x()
    return right - main.mapToGlobal(QtCore.QPoint(main.width(), 0)).x()


def buttons():
    main = Gui.getMainWindow()
    return [
        b
        for b in main.findChildren(QtWidgets.QPushButton)
        if b.isVisible() and b.text().replace("&", "").strip() in ("OK", "Cancel", "Close")
    ]


def look_at(panel, case):
    form = panel.form if isinstance(panel.form, QtWidgets.QWidget) else panel.form[0]
    wrong = []
    # (FreeCAD's panel squeezes a dialog's rows for a moment while it opens)
    h.wait_for(
        lambda: form.height() >= form.minimumSizeHint().height(), "%s to be laid out" % case
    )
    h.settle("the dialog to be laid out")
    shown = buttons()
    if not shown:
        wrong.append("no OK or Cancel")
    for _ in range(5):  # (the panel is still being laid out as the command settles)
        if all(h.on_screen(b) for b in shown):
            break
        h.settle("the dialog to be laid out")
        shown = buttons()
    for b in shown:
        if not h.on_screen(b):
            at = QtWidgets.QApplication.widgetAt(b.mapToGlobal(b.rect().center()))
            wrong.append("%s is not in sight (over it: %s)" % (b.text(), h.describe(at)))
    area = form.parentWidget()
    while area is not None and not isinstance(area, QtWidgets.QScrollArea):
        area = area.parentWidget()
    if area is not None and area.horizontalScrollBar().maximum() > 0:
        wrong.append("%d px wider than the panel" % area.horizontalScrollBar().maximum())
    over = past_the_window(form)
    if over > 0:
        wrong.append("%d px of it outside the window" % over)
    wrong += cut_texts(form)
    wrong += ["blank button %s" % b for b in h.blank_buttons(form)]
    folder = os.path.join(h.OUT_DIR, h.state["name"] + "-dialogs")
    os.makedirs(folder, exist_ok=True)
    form.grab().save(os.path.join(folder, case.replace("/", "-").replace(" ", "_") + ".png"))
    return wrong


def one(tab, label, resolved, what):
    from fission180 import ribbon_ui, taskui

    case = "%s > %s, %s selected" % (tab, label, what)
    if sweep.changed(s["base"], sweep.now()) or sweep.left_open():
        sweep.clean()
    sweep._main_window_active()
    sweep.select(what)
    h.settle("the selection")

    def in_modal():
        h.close_menus()
        h.close_modals()

    with sweep.watched(in_modal, label):
        ribbon_ui.run(resolved, label)
        h.settle("%s to start" % label)
    panel = taskui.current()
    if panel is not None and getattr(panel, "form", None) is not None:
        wrong = look_at(panel, "%s-%s" % (label, what))
        report.append({"case": case, "wrong": wrong})
        print("[Fission 180] small dialog: %s -> %s" % (case, wrong or "ok"), flush=True)
        if not h.check(case, not wrong, wrong):
            h.shot(case)
        panel.reject()
        h.settle("%s to close" % label)
    h.close_popups()


def run(name, tabs, look, situations=("nothing", "face"), skip_groups=()):
    only = [x for x in (os.environ.get("SWEEP_ONLY") or "").split(",") if x]

    def setup():
        from fission180 import ribbon_config as cfg, ribbon_ui, theme

        Gui.activateWorkbench("Fission180Workbench")
        sweep.no_outside()
        if look != "dark":
            theme.set_theme(look)
        main = Gui.getMainWindow()
        main.showNormal()
        main.resize(*SIZE)
        sweep.build()
        h.check(
            "the window is small", main.width() <= SIZE[0] and main.height() <= SIZE[1],
            (main.width(), main.height()),
        )
        available = set(Gui.listCommands())
        steps, seen = [], set()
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
                    if entry["label"] in sweep.AT_ONCE or (only and entry["label"] not in only):
                        continue
                    steps.append(_step(tab["id"], entry["label"], resolved, situations))
        h.add_steps(steps + [write_report])

    def write_report():
        h.check("dialogs were looked at", len(report) > (0 if only else 10), len(report))
        with open(os.path.join(h.OUT_DIR, name + "-report.json"), "w") as f:
            json.dump(report, f, indent=1)

    h.run(name, [setup], paced_by="state")


def _step(tab, label, resolved, situations):
    def step():
        for what in situations:
            one(tab, label, resolved, what)

    step.__name__ = "%s > %s" % (tab, label)
    step.timeout_s = 60
    return step
