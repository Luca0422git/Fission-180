# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's "Pin to Shortcuts" (known issue: "Fusion's Pin to Shortcuts is not built").

Fusion: a command's three-dot menu in a toolbar drop-down has Pin to Toolbar, Pin to Shortcuts
and Change Keyboard Shortcut; the commands pinned to the shortcuts show in the box S opens.
Here: Pin to Shortcuts in a ribbon row's options (a right-click on the row) and in a
right-click on a row of the command search (S); as in Fusion the pinned commands are icons in
the box's top row (the tooltip names each), those of the workspace shown; a right-click on an
icon unpins it. Only real input: keys, clicks, right-clicks, menu clicks.

A  S in a new design: nothing pinned, no icon row. `create sketch` typed, a right-click on its
   row: Pin to Shortcuts: the box stays open, Create Sketch's icon in its top row (its picture,
   its name as the tooltip), above the search field. Esc.
B  SOLID > MODIFY, a right-click on Fillet in the drop-down: Pin to Shortcuts. S: the icons are
   Create Sketch, then Fillet (the order they were pinned).
C  S, `center diameter circle` (a sketch tool), a right-click: Pin to Shortcuts: its icon is
   third, greyed, its tooltip says why (works inside a sketch); clicked: it does not run, the
   box says why. Esc.
D  S, a click on Create Sketch's icon: it runs (waits for a plane); Esc.
E  Manufacture: S shows no icons (Design's are Design's); Post Process pinned there. Back in
   Design: Create Sketch, Fillet, Center Diameter Circle; no Post Process.
F  A right-click on Fillet's icon: Unpin from Shortcuts: Create Sketch and Center Diameter
   Circle left.
G  Kept in the user's settings: Mod/Fission180/Search/Shortcuts holds both workspaces' pins.
"""

import json

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import animation_steps as an
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import workspaces_steps as ws

s = {}


def popup():
    from fission180 import search_ui

    for widget in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(widget, search_ui.CommandSearchDialog) and widget.isVisible():
            return widget
    return None


def rows(box=None):
    """[(words, command, reason)] of the box's rows; a section's title has no command."""
    from fission180 import search_ui

    box = box or popup()
    out = []
    for k in range(box._list.count()):
        item = box._list.item(k)
        out.append(
            (
                item.text().split("\n")[0].split("    [")[0],
                item.data(QtCore.Qt.UserRole) or "",
                item.data(search_ui.REASON) or "",
            )
        )
    return out


def icons(box=None):
    """The icons of the box's top row, left to right (none when nothing is pinned)."""
    box = box or popup()
    if box is None or not box._pins.isVisible():
        return []
    return box.shortcut_buttons()


def name_of(button):
    return button.toolTip().split("\n")[0].split("    [")[0]


def shortcuts(box=None):
    """The names of the icons of the box's top row, left to right."""
    return [name_of(b) for b in icons(box)]


def icon_named(words):
    found = [b for b in icons() if name_of(b) == words]
    return found[0] if found else None


def open_search():
    h.press("s")


open_search.done = lambda: popup() is not None
open_search.done_what = "the command search"


def query(text):
    box = popup()
    box._edit.selectAll()
    if text:
        QtTest.QTest.keyClicks(box._edit, text)
    else:
        QtTest.QTest.keyClick(box._edit, QtCore.Qt.Key_Backspace)
    QtWidgets.QApplication.processEvents()


def close_search():
    box = popup()
    if box is not None:
        QtTest.QTest.keyClick(box._edit, QtCore.Qt.Key_Escape)


close_search.done = lambda: popup() is None
close_search.done_what = "the command search to close"


def right_click_icon(words, option):
    """A right-click on the top row's icon `words`, then `option` in its menu."""
    button = icon_named(words)
    if not h.check("the top row has %s's icon" % words, button is not None, shortcuts()):
        return False
    pos = button.rect().center()

    def open_it():
        event = QtGui.QContextMenuEvent(
            QtGui.QContextMenuEvent.Mouse, pos, button.mapToGlobal(pos), QtCore.Qt.NoModifier
        )
        QtWidgets.QApplication.sendEvent(button, event)

    ok = h.choose_from(open_it, [option], "the right-click menu of %s's icon" % words)
    h.check("a right-click on %s's icon > %s" % (words, option), ok)
    QtWidgets.QApplication.processEvents()
    return ok


def right_click_row(words, option):
    """A right-click on the box's row `words`, then `option` in its menu."""
    box = popup()
    found = [k for k, (w, c, _r) in enumerate(rows(box)) if w == words and c]
    if not h.check("the box lists %s" % words, bool(found), rows(box)[:8]):
        return False
    item = box._list.item(found[0])
    box._list.scrollToItem(item)
    pos = box._list.visualItemRect(item).center()
    seen = {}

    def open_it():
        view = box._list.viewport()
        event = QtGui.QContextMenuEvent(
            QtGui.QContextMenuEvent.Mouse, pos, view.mapToGlobal(pos), QtCore.Qt.NoModifier
        )
        QtWidgets.QApplication.sendEvent(view, event)

    def read(menu):
        seen["options"] = [a.text().replace("&", "") for a in menu.actions()]

    ok = h.choose_from(open_it, [option], "the right-click menu of %s" % words, read=read)
    h.check("a right-click on %s > %s" % (words, option), ok, seen)
    QtWidgets.QApplication.processEvents()
    return ok


# -- a ribbon drop-down row's right-click (as ribbon_customize C) --------------------------------
def _menu_popup():
    return QtWidgets.QApplication.activePopupWidget()


def _click_menu_action(menu, text):
    for action in menu.actions():
        if action.text().replace("&", "").split("\t")[0] == text:
            h.light_entry(menu, action)
            rect = menu.actionGeometry(action)
            QtCore.QTimer.singleShot(
                0,
                lambda: QtTest.QTest.mouseClick(
                    menu, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, rect.center()
                ),
            )
            return True
    return False


def _later(steps, done, i=0):
    if i >= len(steps):
        done["ok"] = True
        return
    did = {"it": False}

    def attempt():
        if not did["it"]:
            try:
                did["it"] = bool(steps[i]())
            except Exception as exc:
                done["error"] = str(exc)
                return True
        return did["it"]

    def next_one():
        if "error" not in done:
            _later(steps, done, i + 1)

    h.when(attempt, next_one, "the menu to allow step %d of %d" % (i + 1, len(steps)))


def ribbon_row_option(title, label, option):
    g = si._group_widget(title)
    if not h.check("group %s shown" % title, g is not None):
        return False
    done, state = {}, {}

    def right():
        menu = _menu_popup()
        if menu is not g.menu:
            return False
        path = si._find(menu, label)
        rect = menu.actionGeometry(path[0][1])
        h.pointer_to(menu, rect.center())
        event = QtGui.QContextMenuEvent(
            QtGui.QContextMenuEvent.Mouse, rect.center(), menu.mapToGlobal(rect.center())
        )
        QtWidgets.QApplication.postEvent(menu, event)
        return True

    def choose():
        menu = _menu_popup()
        if menu is None or menu.objectName() != "Fission180CommandOptions":
            return False
        state["options"] = [a.text().replace("&", "") for a in menu.actions()]
        return _click_menu_action(menu, option)

    _later([right, choose], done)
    g.open_menu()
    QtWidgets.QApplication.processEvents()
    s["ribbon_options"] = state.get("options")
    return h.check(
        "%s > right-click on %s > %s" % (title, label, option), done.get("ok"), (done, state)
    )


# == A ======================================================================================
def a_check():
    box = popup()
    h.check("A nothing pinned: no icon row", not box._pins.isVisible() and icons() == [])
    query("create sketch")
    right_click_row("Create Sketch", "Pin to Shortcuts")


def a_pinned():
    box = popup()
    h.check("A the box stays open after the pin", box is not None)
    got = shortcuts()
    h.check("A Create Sketch's icon in the box's top row", got == ["Create Sketch"], got)
    button = icon_named("Create Sketch")
    h.check("A ...with its picture", button is not None and not button.icon().isNull(), button)
    h.check(
        "A ...above the search field",
        button is not None
        and button.mapToGlobal(QtCore.QPoint(0, 0)).y()
        < box._edit.mapToGlobal(QtCore.QPoint(0, 0)).y(),
    )
    s["sketch_cmd"] = button.property("command") if button is not None else None


# == B ======================================================================================
def b_ribbon():
    ribbon_row_option("MODIFY", "Fillet", "Pin to Shortcuts")
    options = s.get("ribbon_options") or []
    h.check(
        "B the row's options: Pin to Toolbar, Pin to Shortcuts, Change Keyboard Shortcut...",
        "Pin to Shortcuts" in options and "Change Keyboard Shortcut..." in options,
        options,
    )


def b_check():
    got = shortcuts()
    h.check("B the icons: Create Sketch, then Fillet", got == ["Create Sketch", "Fillet"], got)


# == C ======================================================================================
def c_pin():
    query("center diameter circle")
    right_click_row("Center Diameter Circle", "Pin to Shortcuts")


def c_check():
    got = shortcuts()
    h.check(
        "C Center Diameter Circle's icon is third",
        got == ["Create Sketch", "Fillet", "Center Diameter Circle"],
        got,
    )
    button = icon_named("Center Diameter Circle")
    reason = str(button.property("reason") or "") if button is not None else ""
    tip = button.toolTip() if button is not None else ""
    h.check("C ...greyed, with why (inside a sketch)", "sketch" in reason.lower(), reason)
    h.check("C ...its tooltip says why", "sketch" in tip.lower(), tip)
    if button is not None:
        QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)
    QtWidgets.QApplication.processEvents()


def c_refused():
    box = popup()
    h.check("C a click on the greyed icon keeps the box open", box is not None)
    note = box._note.text() if box is not None and box._note.isVisible() else ""
    h.check("C ...and says why", "Center Diameter Circle cannot run now" in note, note)
    h.check("C nothing started", not Gui.Control.activeDialog())


# == D ======================================================================================
def d_click():
    button = icon_named("Create Sketch")
    if h.check("D Create Sketch's icon", button is not None, shortcuts()):
        QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)


d_click.done = lambda: popup() is None and bool(Gui.Control.activeDialog())
d_click.done_what = "Create Sketch to wait for a plane"


def d_ran():
    from fission180 import recent

    last = recent.last()
    h.check(
        "D a click on its icon ran Create Sketch",
        bool(last) and last[0] == s["sketch_cmd"],
        last,
    )
    si.key(QtCore.Qt.Key_Escape)


d_ran.done = lambda: not Gui.Control.activeDialog()
d_ran.done_what = "Esc to cancel Create Sketch"


def d_closed():
    made = [o for o in App.ActiveDocument.Objects if o.TypeId == "Sketcher::SketchObject"]
    h.check("D Esc: no sketch made", not made, made)


# == E ======================================================================================
def e_check():
    h.check("E Manufacture: no icons (Design's stay in Design)", shortcuts() == [], shortcuts())
    query("post process")
    right_click_row("Post Process", "Pin to Shortcuts")
    got = shortcuts()
    h.check("E Post Process pinned in Manufacture", got == ["Post Process"], got)


def e_design():
    got = shortcuts()
    h.check(
        "E back in Design: its own shortcuts, no Post Process",
        got == ["Create Sketch", "Fillet", "Center Diameter Circle"],
        got,
    )


# == F ======================================================================================
def f_unpin():
    right_click_icon("Fillet", "Unpin from Shortcuts")


def f_check():
    got = shortcuts()
    h.check(
        "F Fillet unpinned: Create Sketch, Center Diameter Circle",
        got == ["Create Sketch", "Center Diameter Circle"],
        got,
    )


# == G ======================================================================================
def g_saved():
    from fission180 import shortcut_pins

    text = App.ParamGet(shortcut_pins.PARAMS).GetString(shortcut_pins.KEY, "")
    try:
        stored = json.loads(text)
    except ValueError:
        stored = {}
    h.check(
        "G kept in the user's settings: Design's two, Manufacture's one",
        len(stored.get("design", [])) == 2
        and stored["design"][0] == s.get("sketch_cmd")
        and len(stored.get("manufacture", [])) == 1,
        stored,
    )


def search_steps(name, check):
    """S, the checks, Esc."""

    def go():
        open_search()

    go.__name__ = "open_" + name
    go.done = open_search.done
    go.done_what = open_search.done_what

    def stop():
        close_search()

    stop.__name__ = "close_" + name
    stop.done = close_search.done
    stop.done_what = close_search.done_what
    check.__name__ = name
    return [go, check, stop]


steps = [an.new_assembly("PinShortcuts")]
steps += [open_search, a_check, a_pinned, close_search]
steps += [b_ribbon] + search_steps("b_check", b_check)
steps += [open_search, c_pin, c_check, c_refused, close_search]
steps += [open_search, d_click, d_ran, d_closed]
steps += ws.leg("menu_manufacture", lambda: ws.menu("manufacture"), "manufacture")
steps += search_steps("e_check", e_check)
steps += ws.leg("menu_design", lambda: ws.menu("design"), "design")
steps += search_steps("e_design", e_design)
steps += [open_search, f_unpin, f_check, close_search]
steps += [g_saved]

h.run("search_pin_shortcuts", steps, paced_by="state")
