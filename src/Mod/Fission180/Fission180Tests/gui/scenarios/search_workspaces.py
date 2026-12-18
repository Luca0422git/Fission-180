# SPDX-License-Identifier: LGPL-2.1-or-later
"""The command search (S) in each workspace, with real keys (known issue: in Manufacture,
S > "Study Materials" was listed and did nothing, without a word).

Fusion's search lists the commands of the workspace shown; one that cannot run now is greyed
and does not run. Here: S, a command's name, Enter, in each workspace.

A  Design (a design of two components): "study materials" lists no Study Materials (a
   SIMULATION command) and "parts list" no Parts List (a drawing's). "center diameter circle"
   (a sketch tool, outside a sketch) is greyed with why; Enter on it: nothing starts, the
   popup stays and says why, and so does the status bar.
B  Manufacture: "study materials" lists no Study Materials (the reported case); "post
   process" is listed first and can run.
C  Simulation (its New Study made): "study materials" is listed and can run; "surface
   probes" (a results tool, nothing solved) is greyed with why; Enter: the results do not
   show, the popup says to solve first.
D  Animation: "post process" lists no Post Process; "restore home" is listed and can run.
E  A drawing (from Design): "parts list" finds Parts List (the drawing's Table under
   Fusion's name); "extrude" lists no Extrude.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import animation_steps as a
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as st
from Fission180Tests.gui import workspaces_steps as ws

DESIGN = "SearchWs"
s = {}


def popup():
    from fission180 import search_ui

    for widget in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(widget, search_ui.CommandSearchDialog) and widget.isVisible():
            return widget
    return None


def rows(box):
    """[(name shown, reason or "")] of the rows listed."""
    from fission180 import search_ui

    role = getattr(search_ui, "REASON", None)  # (none before greyed rows said why)
    out = []
    for k in range(box._list.count()):
        item = box._list.item(k)
        reason = (item.data(role) or "") if role is not None else ""
        out.append((item.text().split("\n")[0].split("    [")[0], reason))
    return out


def open_search():
    """S on the 3D view, as a person types it; on a drawing's sheet (no 3D view) on the sheet,
    which has the keyboard."""
    if ws.where() == "drawing":
        sheet = QtWidgets.QApplication.focusWidget() or Gui.getMainWindow()
        QtTest.QTest.keyClick(sheet, "s")
    else:
        h.press("s")


open_search.done = lambda: popup() is not None
open_search.done_what = "the command search"


def type_query(text):
    """The query typed into the open search, replacing what was there."""
    box = popup()
    box._edit.selectAll()
    QtTest.QTest.keyClicks(box._edit, text)
    QtWidgets.QApplication.processEvents()
    return rows(box)


def close_search():
    box = popup()
    if box is not None:
        QtTest.QTest.keyClick(box._edit, QtCore.Qt.Key_Escape)


close_search.done = lambda: popup() is None
close_search.done_what = "the command search to close"


def search(where, checks):
    """S, the checks (each types into the popup), Esc: three steps."""

    def step_open():
        open_search()

    step_open.__name__ = "open_search_%s" % where
    step_open.done = open_search.done
    step_open.done_what = open_search.done_what

    def step_checks():
        checks()

    step_checks.__name__ = "search_%s" % where

    def step_close():
        close_search()

    step_close.__name__ = "close_search_%s" % where
    step_close.done = close_search.done
    step_close.done_what = close_search.done_what
    return [step_open, step_checks, step_close]


def not_listed(where, query, name):
    found = type_query(query)
    h.check("%s: %r lists no %s" % (where, query, name), name not in [n for n, _ in found], found[:5])


def runs(where, query, name):
    found = type_query(query)
    first = found[0] if found else ("", "")
    h.check("%s: %r finds %s first" % (where, query, name), first[0] == name, found[:5])
    h.check("%s: ... and it can run (not greyed)" % where, first[1] == "", first)


def greyed(where, query, name, words):
    """The row of `name` is greyed with its reason; Enter on it: the popup stays and says why
    (and the status bar); nothing runs."""
    found = type_query(query)
    first = found[0] if found else ("", "")
    h.check("%s: %r finds %s first" % (where, query, name), first[0] == name, found[:5])
    h.check("%s: ... greyed, with why (%s)" % (where, words), words in first[1], first)
    box = popup()
    item = box._list.item(0)
    h.check("%s: ... its row says why" % where, words in item.text(), item.text())
    h.check(
        "%s: ... drawn greyed" % where,
        item.foreground().color().name() != box._list.palette().text().color().name(),
        item.foreground().color().name(),
    )
    QtTest.QTest.keyClick(box._edit, QtCore.Qt.Key_Return)
    QtWidgets.QApplication.processEvents()
    if not h.check("%s: Enter on it keeps the search open" % where, popup() is box):
        return
    shown = getattr(box, "_note", None)
    note = shown.text() if shown is not None and shown.isVisible() else ""
    h.check("%s: ... which says it cannot run now, and why" % where,
            "%s cannot run now" % name in note and words in note, note)
    status = Gui.getMainWindow().statusBar().currentMessage()
    h.check("%s: ... so does the status bar" % where, words in status, status)


# -- A: Design ----------------------------------------------------------------------------------
def a_checks():
    from fission180 import search_core

    not_listed("A Design", "study materials", "Study Materials")
    not_listed("A Design", "parts list", "Parts List")
    greyed("A Design", "center diameter circle", "Center Diameter Circle", search_core.SKETCH_ONLY)


def a_nothing_ran():
    gdoc = Gui.ActiveDocument
    h.check("A no sketch was started", gdoc is not None and gdoc.getInEdit() is None)
    h.check("A no command panel opened", not Gui.Control.activeDialog())


# -- B: Manufacture -----------------------------------------------------------------------------
def b_checks():
    not_listed("B Manufacture", "study materials", "Study Materials")
    runs("B Manufacture", "post process", "Post Process")


# -- C: Simulation ------------------------------------------------------------------------------
def make_study():
    """The first time Simulation shows, Fusion's New Study dialog opens by itself."""
    dialog = st.new_study_dialog()
    if h.check("C New Study opened by itself", dialog is not None):
        st.click_widget(dialog.create_button)


make_study.ready = lambda: st.new_study_dialog() is not None
make_study.ready_what = "the New Study dialog"
make_study.done = lambda: st.new_study_dialog() is None and len(st.studies()) == 1
make_study.done_what = "the study is made"


def c_checks():
    from fission180 import search_core

    runs("C Simulation", "study materials", "Study Materials")
    greyed("C Simulation", "surface probes", "Surface Probes", search_core.RESULTS_ONLY)
    h.check("C the results do not show", not st.tab_visible("sim_results"))


# -- D: Animation -------------------------------------------------------------------------------
def d_checks():
    not_listed("D Animation", "post process", "Post Process")
    runs("D Animation", "restore home", "Restore Home")


# -- E: a drawing -------------------------------------------------------------------------------
def new_drawing():
    d.workspace("Drawing", "From Design...")


new_drawing.done = lambda: d.panel_of("CreateDrawingPanel") is not None
new_drawing.done_what = "the Create Drawing dialog is open"


def drawing_ok():
    d.ok()


drawing_ok.done = lambda: ws.where() == "drawing"
drawing_ok.done_what = "the drawing's tab is in front"


def e_checks():
    runs("E Drawing", "parts list", "Parts List")
    not_listed("E Drawing", "extrude", "Extrude")


def the_end():
    h.expect_no_errors("the command search in every workspace")


steps = [a.new_assembly(DESIGN)]
steps += search("design", a_checks) + [a_nothing_ran]
steps += ws.leg("menu_manufacture", lambda: ws.menu("manufacture"), "manufacture")
steps += search("manufacture", b_checks)
go, check = ws.leg("menu_simulation", lambda: ws.menu("simulation"), "simulation")
steps += [go, make_study, check]
steps += search("simulation", c_checks)
steps += ws.leg("menu_animation", lambda: ws.menu("animation"), "animation")
steps += search("animation", d_checks)
steps += ws.leg("menu_design", lambda: ws.menu("design"), "design")
steps += [new_drawing, drawing_ok]
steps += search("drawing", e_checks)
steps += [the_end]

h.run("search_workspaces", steps, paced_by="state")
