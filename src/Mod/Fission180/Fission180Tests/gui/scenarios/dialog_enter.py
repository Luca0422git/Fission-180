# SPDX-License-Identifier: LGPL-2.1-or-later
"""Enter in Fission's other dialogs presses their own Enter button, whatever order the platform
puts a dialog's buttons in (save_enter checks the Save windows; this one the rest).

A dialog's Enter button is its default push button. Qt records it only when setDefault(True)
finds the dialog: one set while its button box was not in the dialog yet is never recorded, and
a dialog with none recorded picks one when it shows, its first auto-default button in the tab
order (dialog_enter.enter_button). Each platform's order is played with Qt's style sheet
property button-layout (versions_input.use_button_layout); Enter is a real key press.

For each order (Windows, macOS, KDE, GNOME, Android):
D1 Connect a cloud or NAS: Connect is the Enter button (it was Browse..., in every order: Connect
   was made the default before its button box was in the dialog); a folder and a name typed,
   Enter in the name: the place is connected.
D2 Closing an older version opened read-only and changed (no Save there): Cancel is the
   question's Enter button, never Don't Save (it was Don't Save in every order: Qt's pick, the
   first button; Enter threw the changes away); Enter: the question closes, the design stays
   open with its change.
D3 Preferences: OK is the Enter button, never Restore Defaults (the first button in its row);
   Enter in the page list: the dialog closes as OK.
D4 The other dialogs that name an Enter button keep it: Changed since you opened it (Keep
   both), Open on another computer (Open read-only), Change Keyboard Shortcut (OK), Report a
   Problem (Open on GitHub), New Study (Create Study), Solve (Solve), Select Tool (Select), Do Not
   Capture Design History (Remove History), an older version's Save (Save As Latest).
"""

import os
import tempfile
import time

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import polish2_steps as p2
from Fission180Tests.gui import versions_input as vi

s = {"layout": None}


def ui():
    from fission180 import versions_ui

    return versions_ui


def places():
    from fission180 import locations_ui

    return locations_ui


def older():
    """The design's v1, opened read-only (D2), or None."""
    name = s.get("older")
    return App.getDocument(name) if name and name in App.listDocuments() else None


def layout(value):
    """Dialogs made from now on lay their buttons out in this order (the style sheet is
    changed only when the order changes: every change restyles the whole window)."""
    if s["layout"] != value:
        vi.use_button_layout(value)
        s["layout"] = value


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    s["project"] = tempfile.mkdtemp(prefix="fission180-dialog-enter-")
    s["places"] = tempfile.mkdtemp(prefix="fission180-dialog-enter-places-")
    p2.set_project(s["project"])
    places().DETECT = lambda: []  # no cloud app on this computer: the wizard starts on a NAS
    # Browse... chooses nothing and says it was pressed (a wrong Enter opened a file dialog)
    s["browsed"] = []
    places().BROWSE_PICKER = lambda: s["browsed"].append(True) or ""
    h.check("Qt's button orders are the numbers played here", vi.layout_values() == [v for _n, v in vi.LAYOUTS],
            vi.layout_values())
    document = App.newDocument("EnterOlder")
    p2.make_box(document, "Body", 10, 10, 10)
    s["path"] = os.path.join(s["project"], "enter-older.FCStd")
    p2.save_new(document, s["path"])


setup.done = lambda: bool(ui().store_of(s["path"]).versions())
setup.done_what = "the design saved, its v1 recorded"


def open_v1():
    if "EnterOlder" in App.listDocuments():
        App.closeDocument("EnterOlder")
    document = ui().open_version(s["path"], ui().store_of(s["path"]).versions()[0])
    s["older"] = document.Name if document is not None else None


open_v1.done = lambda: older() is not None and ui().version_of(older()) is not None
open_v1.done_what = "v1 open read-only"


def steps_for(label, value):
    """D1-D4 with the buttons in `label`'s order."""

    # -- D1 --
    def d1_connect():
        layout(value)
        places().connect_place()

    d1_connect.done = lambda: vi.dialog("Fission180ConnectDialog") is not None
    d1_connect.done_what = "the Connect window"

    def d1_enter():
        d = vi.dialog("Fission180ConnectDialog")
        h.note("dialog_enter", "%s: Connect's buttons %s, Enter button %s"
               % (label, vi.button_order(d), vi.enter_buttons(d)))
        h.check("%s D1 Connect is the Connect window's Enter button" % label, vi.enter_buttons(d) == ["Connect"],
                (vi.button_order(d), vi.enter_buttons(d)))
        vi.type_into(vi.child(d, "Fission180ConnectFolder"), os.path.join(s["places"], label.lower()))
        field = vi.child(d, "Fission180ConnectName")
        vi.type_into(field, "NAS " + label)
        del s["browsed"][:]
        vi.enter(field)

    d1_enter.done = lambda: s["browsed"] or vi.dialog("Fission180ConnectDialog") is None or bool(
        vi.child(vi.dialog("Fission180ConnectDialog"), "Fission180ConnectError").text())
    d1_enter.done_what = "the Connect window closed (or saying why not)"

    def d1_connected():
        kept = places().kept()
        d = vi.dialog("Fission180ConnectDialog")
        h.check("%s D1 Enter in the name connected the place" % label,
                d is None and ("NAS " + label) in [p["name"] for p in kept] and not s["browsed"],
                ("Browse... pressed" if s["browsed"] else "",
                 vi.child(d, "Fission180ConnectError").text() if d is not None else "closed",
                 vi.popups_except(()), [p["name"] for p in kept]))
        if d is not None:
            d.reject()

    # -- D2 --
    height = 11.0 + value  # (a change of its own in each order)

    def d2_change_close():
        older().getObject("Body").Group[0].Height = height
        older().recompute()
        p2.close_tab(older())

    d2_change_close.ready = lambda: older() is not None
    d2_change_close.ready_what = "v1 open read-only"
    d2_change_close.done = lambda: p2.dialog("Fission180CloseDialog") is not None
    d2_change_close.done_what = "the question before closing the changed older version"

    def d2_enter():
        d = p2.dialog("Fission180CloseDialog")
        h.check("%s D2 Cancel is the older version's close question's Enter button, not Don't Save" % label,
                vi.enter_buttons(d) == ["Cancel"], (vi.button_order(d), vi.enter_buttons(d)))
        vi.enter(d.focusWidget() or d)

    d2_enter.done = lambda: p2.dialog("Fission180CloseDialog") is None
    d2_enter.done_what = "the close question closed"

    def d2_kept():
        document = older()
        h.check("%s D2 Enter kept the older version open with its change (Cancel)" % label,
                document is not None and Gui.getDocument(document.Name).Modified
                and abs(document.getObject("Body").Group[0].Height.Value - height) < 1e-6,
                (list(App.listDocuments()), vi.popups_except(())))
        if document is None:  # (Enter threw it away: v1 again for the next order)
            open_v1()

    d2_kept.done = open_v1.done
    d2_kept.done_what = open_v1.done_what

    # -- D3 --
    def d3_preferences():
        layout(value)
        from fission180 import preferences_ui

        s["prefs"] = preferences_ui.PreferencesDialog()
        s["prefs"].show()

    d3_preferences.done = lambda: s["prefs"].isVisible()
    d3_preferences.done_what = "Preferences"

    def d3_enter():
        d = s["prefs"]
        h.check("%s D3 OK is Preferences' Enter button, not Restore Defaults" % label,
                vi.enter_buttons(d) == ["OK"], vi.enter_buttons(d))
        vi.enter(vi.child(d, "Fission180PreferencesPages"))

    d3_enter.done = lambda: not s["prefs"].isVisible()
    d3_enter.done_what = "Preferences closed"

    def d3_ok():
        h.check("%s D3 Enter closed Preferences as OK" % label, s["prefs"].result() == QtWidgets.QDialog.Accepted,
                s["prefs"].result())
        s["prefs"].deleteLater()
        s.pop("prefs")

    steps = [d1_connect, d1_enter, d1_connected, d2_change_close, d2_enter, d2_kept,
             d3_preferences, d3_enter, d3_ok]

    # -- D4 --
    for title, make, want in others():
        def d4_open(make=make):
            layout(value)
            s["d"] = make()
            s["d"].show()

        d4_open.done = lambda: s["d"].isVisible()
        d4_open.done_what = "the dialog"

        def d4_check(title=title, want=want):
            d = s.pop("d")
            h.check("%s D4 %s is the Enter button of %s" % (label, want, title), vi.enter_buttons(d) == [want],
                    (vi.button_order(d), vi.enter_buttons(d)))
            d.reject()
            d.deleteLater()

        safe = "".join(c if c.isalnum() else "_" for c in title).strip("_")
        d4_open.__name__ = "d4_%s_open" % safe
        d4_check.__name__ = "d4_%s_check" % safe
        steps += [d4_open, d4_check]
    for step in steps:
        step.__name__ = "%s_%s" % (label.lower(), step.__name__)
    return steps


def others():
    """(title, a function making the dialog, its Enter button's text) of D4."""
    from fission180 import (command_options, direct_ui, locations_ui, manufacture_tools_ui, report_ui,
                            simulation_dialogs, simulation_solve_dialog)

    def doc():
        return older()

    when = time.time()
    return [
        ("Changed since you opened it", lambda: locations_ui.ChangedDialog(s["path"], when), "Keep both"),
        ("Open on another computer",
         lambda: locations_ui.OpenElsewhereDialog(s["path"], {"computer": "OTHER-PC", "since": when}),
         "Open read-only"),
        ("Change Keyboard Shortcut", lambda: command_options.KeyDialog("Line", "Sketcher_CreateLine"), "OK"),
        ("Report a Problem", lambda: report_ui.ReportDialog(Gui.getMainWindow()), "Open on GitHub"),
        ("New Study", lambda: simulation_dialogs.NewStudyDialog(doc()), "Create Study"),
        ("Solve", lambda: simulation_solve_dialog.SolveDialog(doc()), "Solve"),
        ("Select Tool", lambda: manufacture_tools_ui.LibraryDialog(doc(), on_select=lambda *_a: None), "Select"),
        ("Do Not Capture Design History", lambda: direct_ui.HistoryOffDialog(doc()), "Remove History"),
        ("an older version's Save", lambda: ui().OlderVersionDialog(doc(), s["path"], 1), "Save As Latest"),
    ]


def finish():
    vi.use_button_layout(None)
    for place in places().kept():
        places().disconnect(place["id"])
    places().DETECT = None
    places().BROWSE_PICKER = None
    document = older()
    if document is not None:
        Gui.getDocument(document.Name).Modified = False
        App.closeDocument(document.Name)
    h.check("the places were disconnected and v1 closed", not places().kept() and older() is None,
            (places().kept(), list(App.listDocuments())))


STEPS = [setup, open_v1]
for _label, _value in vi.LAYOUTS:
    STEPS += steps_for(_label, _value)
STEPS += [finish]

h.run("dialog_enter", STEPS, paced_by="state")
