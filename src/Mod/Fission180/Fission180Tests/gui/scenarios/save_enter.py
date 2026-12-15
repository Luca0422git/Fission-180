# SPDX-License-Identifier: LGPL-2.1-or-later
"""Enter in Fission's Save windows saves, exactly as their Save button does, whatever order the
platform puts a dialog's buttons in (Luca on the Quest 3, 2026-12-15: "When I'm saving something
and I press enter, it does not save. It just closes the save menu and it doesn't save it").

Qt lays a dialog's buttons out the platform's way: Windows and KDE put Save before Cancel;
Android (the phone, the Quest), macOS and GNOME put Cancel (and Don't Save, Delete) first. A
window whose own default Qt never recorded takes, when it shows, the first button of that order
as its Enter button: Cancel on Android (versions_ui._enter_button). Each order is played here
with Qt's style sheet property button-layout (versions_input.use_button_layout), and every key is
a real key press (Qt's test events, as a person's keyboard).

For each order (Windows, macOS, KDE, GNOME, Android):
S1 Ctrl+S on a new design: the Save window; Save is its Enter button, alone; a name typed, Enter
   in the name: the design is saved under that name (Android, macOS, GNOME: the window closed and
   nothing was saved, Enter was Cancel).
S2 Ctrl+S again: the Version Description; Save is its Enter button; a description typed, Enter
   with Milestone in focus: v2 with that description.
S3 Save As: Save is its Enter button; a new name typed, the number pad's Enter in the Location
   field: the design is a new design there, and open as it.
S4 Data Panel > Copy... on it: Copy is the Move/Copy window's Enter button; Enter in the folder
   list makes the copy.
S5 Closing a design never saved: Enter on the question (its Enter button "Save...") opens the
   Save window; a name, Enter in it: saved and closed.
S6 Closing the saved design changed (Automatic version on close off): Save is the question's
   Enter button (macOS and GNOME: Don't Save; Android: Cancel); a description, Enter: a version
   with it, and the design closed.
S7 The Recover window: Recover is its Enter button (macOS and GNOME: Delete; Android: Later).
Then, on Android's order only:
S8 Qt's own file dialog saving a file (Save a Copy, Export's "...": Quest and flat mode use Qt's
   own): Enter in its file name takes that name.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import polish2_steps as p2
from Fission180Tests.gui import versions_input as vi

s = {}


def ui():
    from fission180 import versions_ui

    return versions_ui


def doc():
    return App.getDocument(s["doc"]) if s.get("doc") in App.listDocuments() else None


def designs():
    return sorted(n for n in os.listdir(s["project"]) if n.endswith(".FCStd"))


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    s["project"] = tempfile.mkdtemp(prefix="fission180-save-enter-")
    p2.set_project(s["project"])
    App.ParamGet(p2.PREFS).SetBool("VersionOnClose", False)  # (S6: the question, not a version at once)
    h.check("Qt's button orders are the numbers played here", vi.layout_values() == [v for _n, v in vi.LAYOUTS],
            vi.layout_values())
    Gui.runCommand("Fission180_DataPanel")


setup.done = lambda: ui().panel() is not None
setup.done_what = "the Data Panel open"


def steps_for(label, value):
    """S1-S6 with the buttons in `label`'s order."""
    name = "enter-" + label.lower()

    # -- S1 --
    def s1_save():
        vi.use_button_layout(value)
        document = App.newDocument("Enter" + label)
        s["doc"] = document.Name
        s["body"] = p2.make_box(document, "Body", 10, 10, 10)
        h.press(QtCore.Qt.Key_S, QtCore.Qt.ControlModifier)

    s1_save.done = lambda: vi.save_dialog() is not None
    s1_save.done_what = "the Save window"

    def s1_enter():
        d = vi.save_dialog()
        h.note("save_enter", "%s: the Save window's buttons %s, Enter button %s"
               % (label, vi.button_order(d), vi.enter_buttons(d)))
        h.check("%s S1 Save is the Save window's Enter button" % label, vi.enter_buttons(d) == ["Save"],
                (vi.button_order(d), vi.enter_buttons(d)))
        field = vi.child(d, "Fission180SaveName")
        vi.type_into(field, name)
        vi.enter(field)

    s1_enter.done = lambda: vi.save_dialog() is None or bool(vi.save_dialog().message.text())
    s1_enter.done_what = "the Save window closed (or saying why not)"

    def s1_saved():
        path = os.path.join(s["project"], name + ".FCStd")
        d = doc()
        h.check("%s S1 Enter in the name saved the design under that name" % label,
                d is not None and os.path.isfile(path) and os.path.normcase(d.FileName) == os.path.normcase(path),
                (vi.save_dialog() is not None, d.FileName if d is not None else None, designs()))
        s["path"] = path

    # -- S2 --
    def s2_save_again():
        s["body"].Group[0].Height = 20
        doc().recompute()
        h.press(QtCore.Qt.Key_S, QtCore.Qt.ControlModifier)

    s2_save_again.ready = lambda: doc() is not None and bool(doc().FileName)
    s2_save_again.ready_what = "the design saved (S1)"
    s2_save_again.done = lambda: vi.version_dialog() is not None
    s2_save_again.done_what = "the Version Description"

    def s2_enter():
        d = vi.version_dialog()
        h.check("%s S2 Save is the Version Description's Enter button" % label, vi.enter_buttons(d) == ["Save"],
                (vi.button_order(d), vi.enter_buttons(d)))
        vi.type_into(vi.child(d, "Fission180VersionDescription"), "taller by Enter")
        milestone = vi.child(d, "Fission180VersionMilestone")
        vi.enter(milestone if milestone is not None else vi.child(d, "Fission180VersionDescription"))

    s2_enter.done = lambda: vi.version_dialog() is None
    s2_enter.done_what = "the Version Description closed"

    def s2_saved():
        listed = ui().store_of(s["path"]).versions()
        h.check("%s S2 Enter saved v2 with the description typed" % label,
                [v.description for v in listed][-1:] == ["taller by Enter"] and len(listed) == 2,
                [(v.number, v.description) for v in listed])

    # -- S3 --
    def s3_save_as():
        Gui.runCommand("Fission180_SaveAs")

    s3_save_as.done = lambda: vi.save_dialog() is not None
    s3_save_as.done_what = "the Save As window"

    def s3_enter():
        d = vi.save_dialog()
        h.check("%s S3 Save is the Save As window's Enter button" % label, vi.enter_buttons(d) == ["Save"],
                (vi.button_order(d), vi.enter_buttons(d)))
        vi.type_into(vi.child(d, "Fission180SaveName"), name + "-as")
        vi.enter(vi.child(d, "Fission180SaveLocation"), keypad=True)

    s3_enter.done = lambda: vi.save_dialog() is None or bool(vi.save_dialog().message.text())
    s3_enter.done_what = "the Save As window closed (or saying why not)"

    def s3_saved():
        path = os.path.join(s["project"], name + "-as.FCStd")
        d = doc()
        h.check("%s S3 the number pad's Enter in the Location saved the design as a new design, open as it" % label,
                d is not None and os.path.isfile(path) and os.path.normcase(d.FileName) == os.path.normcase(path),
                (vi.save_dialog() is not None, d.FileName if d is not None else None, designs()))
        s["as"] = path
        s["before_copy"] = designs()

    # -- S4 --
    def s4_copy():
        p2.panel_menu(name + "-as", "Copy...")

    s4_copy.ready = lambda: p2.panel_item(name + "-as")[1] is not None
    s4_copy.ready_what = "the Data Panel shows the design saved as"
    s4_copy.done = lambda: p2.dialog("Fission180MoveCopyDialog") is not None
    s4_copy.done_what = "the Copy window"

    def s4_enter():
        d = p2.dialog("Fission180MoveCopyDialog")
        h.check("%s S4 Copy is the Copy window's Enter button" % label, vi.enter_buttons(d) == ["Copy"],
                (vi.button_order(d), vi.enter_buttons(d)))
        vi.enter(vi.child(d, "Fission180MoveCopyFolders"))

    s4_enter.done = lambda: p2.dialog("Fission180MoveCopyDialog") is None
    s4_enter.done_what = "the Copy window closed"

    def s4_copied():
        new = [n for n in designs() if n not in s["before_copy"]]
        h.check("%s S4 Enter in the folder list made the copy" % label,
                len(new) == 1 and new[0].startswith(name + "-as"), (new, designs()))

    # -- S5 --
    def s5_close_new():
        document = App.newDocument("Unsaved" + label)
        s["unsaved"] = document.Name
        p2.make_box(document, "Body", 5, 5, 5)
        p2.close_tab(document)

    s5_close_new.done = lambda: p2.dialog("Fission180CloseDialog") is not None
    s5_close_new.done_what = "the question before closing a design never saved"

    def s5_enter():
        d = p2.dialog("Fission180CloseDialog")
        h.check("%s S5 \"Save...\" is the close question's Enter button" % label,
                vi.enter_buttons(d) == ["Save..."], (vi.button_order(d), vi.enter_buttons(d)))
        vi.enter(d.focusWidget() or d)

    s5_enter.done = lambda: p2.dialog("Fission180CloseDialog") is None and (
        vi.save_dialog() is not None or s["unsaved"] not in App.listDocuments())
    s5_enter.done_what = "the close question answered"

    def s5_name():
        d = vi.save_dialog()
        h.check("%s S5 Enter on the close question opened the Save window" % label, d is not None,
                (list(App.listDocuments()), vi.popups_except(())))
        if d is None:
            return
        field = vi.child(d, "Fission180SaveName")
        vi.type_into(field, name + "-closed")
        vi.enter(field)

    s5_name.done = lambda: vi.save_dialog() is None and s["unsaved"] not in App.listDocuments()
    s5_name.done_what = "saved and closed"

    def s5_saved():
        h.check("%s S5 Enter saved the design and it closed" % label,
                os.path.isfile(os.path.join(s["project"], name + "-closed.FCStd"))
                and s["unsaved"] not in App.listDocuments(), (designs(), list(App.listDocuments())))

    # -- S6 --
    def s6_close_saved():
        s["body"].Group[0].Height = 30
        doc().recompute()
        p2.close_tab(doc())

    s6_close_saved.ready = lambda: doc() is not None and bool(doc().FileName)
    s6_close_saved.ready_what = "the design saved as (S3) open"
    s6_close_saved.done = lambda: p2.dialog("Fission180CloseDialog") is not None
    s6_close_saved.done_what = "the question before closing a changed design"

    def s6_enter():
        d = p2.dialog("Fission180CloseDialog")
        h.check("%s S6 Save is the close question's Enter button" % label, vi.enter_buttons(d) == ["Save"],
                (vi.button_order(d), vi.enter_buttons(d)))
        field = vi.child(d, "Fission180CloseDescription")
        vi.type_into(field, "closed by Enter")
        vi.enter(field)

    s6_enter.done = lambda: p2.dialog("Fission180CloseDialog") is None and doc() is None
    s6_enter.done_what = "saved and closed"

    def s6_saved():
        listed = ui().store_of(s["as"]).versions()
        h.check("%s S6 Enter saved a version with the description and closed the design" % label,
                doc() is None and [v.description for v in listed][-1:] == ["closed by Enter"],
                [(v.number, v.description) for v in listed])

    # -- S7 --
    def s7_recover():
        d = ui().RecoverDialog([])
        d.open()
        h.check("%s S7 Recover is the Recover window's Enter button" % label, vi.enter_buttons(d) == ["Recover"],
                (vi.button_order(d), vi.enter_buttons(d)))
        d.reject()
        d.deleteLater()

    return [s1_save, s1_enter, s1_saved, s2_save_again, s2_enter, s2_saved, s3_save_as, s3_enter, s3_saved,
            s4_copy, s4_enter, s4_copied, s5_close_new, s5_enter, s5_name, s5_saved, s6_close_saved, s6_enter,
            s6_saved, s7_recover]


# -- S8 (Android's order) --
def s8_file_dialog():
    vi.use_button_layout(vi.ANDROID)
    d = QtWidgets.QFileDialog(Gui.getMainWindow(), "Save a Copy", s["project"], "FreeCAD design (*.FCStd)")
    d.setOption(QtWidgets.QFileDialog.DontUseNativeDialog, True)
    d.setAcceptMode(QtWidgets.QFileDialog.AcceptSave)
    d.setDefaultSuffix("FCStd")
    s["chosen"] = []
    d.fileSelected.connect(s["chosen"].append)
    d.open()
    s["file_dialog"] = d


s8_file_dialog.done = lambda: s["file_dialog"].isVisible()
s8_file_dialog.done_what = "Qt's file dialog (saving)"


def s8_enter():
    d = s["file_dialog"]
    h.note("save_enter", "Android: Qt's file dialog's buttons %s, Enter button %s"
           % (vi.button_order(d), vi.enter_buttons(d)))
    field = d.findChild(QtWidgets.QLineEdit, "fileNameEdit")
    vi.type_into(field, "a-copy")
    vi.enter(field)


s8_enter.done = lambda: not s["file_dialog"].isVisible()
s8_enter.done_what = "Qt's file dialog closed"


def s8_chosen():
    want = os.path.join(s["project"], "a-copy.FCStd")
    h.check("S8 Android: Enter in Qt's file dialog's name took that file",
            [os.path.normcase(p) for p in s["chosen"]] == [os.path.normcase(want)], s["chosen"])
    s["file_dialog"].deleteLater()
    vi.use_button_layout(None)


STEPS = [setup]
for _label, _value in vi.LAYOUTS:
    STEPS += steps_for(_label, _value)
STEPS += [s8_file_dialog, s8_enter, s8_chosen]

h.run("save_enter", STEPS, paced_by="state")
