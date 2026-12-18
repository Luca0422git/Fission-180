# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's "Pin to Shortcuts" (known issue: "Fusion's Pin to Shortcuts is not built").

Fusion: a command's three-dot menu in a toolbar drop-down has Pin to Toolbar, Pin to Shortcuts
and Change Keyboard Shortcut; the commands pinned to the shortcuts show in the box S opens.
Here: Pin to Shortcuts in a ribbon row's options (a right-click on the row) and in a
right-click on a row of the command search (S); the pinned commands are listed first, under
"Shortcuts", before anything is typed, those of the workspace shown; the same menus unpin.
Only real input: keys, right-clicks, menu clicks.

A  S in a new design: nothing pinned, no Shortcuts title. `create sketch` typed, a right-click
   on its row: Pin to Shortcuts; the query cleared: Shortcuts lists Create Sketch, first and
   current. Esc.
B  SOLID > MODIFY, a right-click on Fillet in the drop-down: Pin to Shortcuts. S: Shortcuts
   lists Create Sketch, then Fillet (the order they were pinned), then All commands.
C  S, `center diameter circle` (a sketch tool), a right-click: Pin to Shortcuts; the query
   cleared: it is third, greyed with why (works inside a sketch); Down, Down reaches it (the
   titles are skipped); Enter: it does not run, the box says why. Esc.
D  S, Enter at once: the first shortcut runs (Create Sketch waits for a plane); Esc.
E  Manufacture: S lists no Shortcuts (Design's are Design's); Post Process pinned there. Back in
   Design: Create Sketch, Fillet, Center Diameter Circle; no Post Process.
F  A right-click on Fillet under Shortcuts: Unpin from Shortcuts: Create Sketch and Center
   Diameter Circle left.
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


def shortcuts(box=None):
    """The words of the rows under Shortcuts (empty when the box shows no such title)."""
    from fission180 import search_ui

    found = rows(box)
    words = [w for w, _c, _r in found]
    if not found or words[0] != search_ui.SHORTCUTS:
        return []
    end = words.index(search_ui.ALL) if search_ui.ALL in words else len(words)
    return words[1:end]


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
    h.check("A nothing pinned: no Shortcuts title", shortcuts() == [], rows()[:3])
    query("create sketch")
    right_click_row("Create Sketch", "Pin to Shortcuts")


def a_pinned():
    box = popup()
    h.check("A the box stays open after the pin", box is not None)
    query("")
    got = shortcuts()
    h.check("A the query cleared: Shortcuts lists Create Sketch", got == ["Create Sketch"], got)
    item = box._list.currentItem()
    h.check(
        "A ...first and current (Enter runs it)",
        item is not None and item.text().split("    [")[0] == "Create Sketch",
        item and item.text(),
    )
    s["sketch_cmd"] = item.data(QtCore.Qt.UserRole) if item is not None else None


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
    h.check("B Shortcuts: Create Sketch, then Fillet", got == ["Create Sketch", "Fillet"], got)
    words = [w for w, _c, _r in rows()]
    h.check("B ...then All commands", len(words) > 4 and words[3] == "All commands", words[:6])


# == C ======================================================================================
def c_pin():
    query("center diameter circle")
    right_click_row("Center Diameter Circle", "Pin to Shortcuts")


def c_check():
    query("")
    got = rows()
    h.check(
        "C Center Diameter Circle is the third shortcut",
        [w for w, _c, _r in got[1:4]] == ["Create Sketch", "Fillet", "Center Diameter Circle"],
        got[:5],
    )
    reason = got[3][2] if len(got) > 3 else ""
    h.check("C ...greyed with why (inside a sketch)", "sketch" in reason.lower(), got[:5])
    box = popup()
    QtTest.QTest.keyClick(box._edit, QtCore.Qt.Key_Down)
    QtTest.QTest.keyClick(box._edit, QtCore.Qt.Key_Down)
    QtWidgets.QApplication.processEvents()
    item = box._list.currentItem()
    h.check(
        "C Down, Down: Center Diameter Circle is current",
        item is not None and item.text().startswith("Center Diameter Circle"),
        item and item.text(),
    )
    QtTest.QTest.keyClick(box._edit, QtCore.Qt.Key_Return)
    QtWidgets.QApplication.processEvents()


def c_refused():
    box = popup()
    h.check("C Enter on the greyed row keeps the box open", box is not None)
    note = box._note.text() if box is not None and box._note.isVisible() else ""
    h.check("C ...and says why", "Center Diameter Circle cannot run now" in note, note)
    h.check("C nothing started", not Gui.Control.activeDialog())


# == D ======================================================================================
def d_enter():
    QtTest.QTest.keyClick(popup()._edit, QtCore.Qt.Key_Return)


d_enter.done = lambda: popup() is None and bool(Gui.Control.activeDialog())
d_enter.done_what = "Create Sketch to wait for a plane"


def d_ran():
    from fission180 import recent

    last = recent.last()
    h.check(
        "D Enter ran the first shortcut, Create Sketch",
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
    h.check("E Manufacture: no Shortcuts (Design's stay in Design)", shortcuts() == [], rows()[:3])
    query("post process")
    right_click_row("Post Process", "Pin to Shortcuts")
    query("")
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
    right_click_row("Fillet", "Unpin from Shortcuts")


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
steps += [open_search, d_enter, d_ran, d_closed]
steps += ws.leg("menu_manufacture", lambda: ws.menu("manufacture"), "manufacture")
steps += search_steps("e_check", e_check)
steps += ws.leg("menu_design", lambda: ws.menu("design"), "design")
steps += search_steps("e_design", e_design)
steps += [open_search, f_unpin, f_check, close_search]
steps += [g_saved]

h.run("search_pin_shortcuts", steps, paced_by="state")
