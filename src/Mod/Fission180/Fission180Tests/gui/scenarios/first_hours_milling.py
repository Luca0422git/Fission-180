# SPDX-License-Identifier: LGPL-2.1-or-later
"""A first-time person mills a plate (walk of 2026-12-22). Real mouse and keyboard, a new
install's settings; the clicks are counted.

A  New Setup, OK. Face: OK too early says what is missing; Select..., a tool, OK.
   The whole operation dialog is in the window, its five tabs too (it ran off the right edge).
B  2D Pocket: Select... opens the library the last tool was from, on that tool (it opened on the
   one tool the design used already); the pocket's floor, OK. While its dialog is open the
   part is in sight: no toolpath of Face and, but on the Heights tab, no height planes over it.
C  Drill: a spot drill is refused with what to pick instead ("a longer spot drill" before); a
   drill, the three holes, OK.
D  Simulate to the end: nothing hit. Post Process: the program is written and checked; the
   dialog grows for what it says (its fields were squeezed to half their height).
E  The speeds kept as a preset; the pocket kept as a template and used in the setup again.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from fission180 import i18n
from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import cam_steps as cam
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import looks_steps as looks
from Fission180Tests.gui import x_input as x

b.beginner()
s = b.s
METRIC = "Fission 180 Samples (Metric)"
MOST_CLICKS = 34  # New Setup to the program: 24 straight on, 10 for what goes wrong here


def _counted(real):
    def click(*args, **more):
        s["clicks"] = s.get("clicks", 0) + 1
        return real(*args, **more)

    return click


b.click_widget, x.click = _counted(b.click_widget), _counted(x.click)


def fits(where):
    """The open dialog lies in the window, its last tab too (in a language with longer words: or arrows lead to it)."""
    window = Gui.getMainWindow()
    form, bar = cam.panel().form, cam.panel().tabs.tabBar()
    edge = window.mapToGlobal(QtCore.QPoint(window.width(), 0)).x()

    def right():
        return form.mapToGlobal(QtCore.QPoint(form.width(), 0)).x()

    h.wait_for(lambda: right() <= edge, "%s: the dialog lies in the window" % where)  # (it moves in when it grew)
    last = bar.tabRect(bar.count() - 1).right()
    arrows = [b for b in bar.findChildren(QtWidgets.QToolButton) if b.isVisible()]
    longer = i18n.language() != "en"
    h.check("%s: all five tabs show" % where, last <= bar.width() or (longer and arrows), (last, bar.width()))


def tab(title):
    bar = cam.panel().tabs.tabBar()
    index = next(i for i in range(bar.count()) if bar.tabText(i) == title)
    b.click_widget(bar, bar.tabRect(index).center())
    h.settle()


def pick_tool(name):
    """Select... in the dialog's Tool tab, a double-click on the tool."""
    b.click_widget(cam.panel().tool_button)
    h.wait_for(lambda: cam.library() is not None, "the Tool Library")
    h.settle()
    dialog = cam.library()
    if not h.check("%s is offered" % name, name in dialog.tool_names(), dialog.tool_names()):
        return
    item = dialog.table.item(dialog.tool_names().index(name), 1)
    dialog.table.scrollToItem(item)
    h.settle()
    b.click_widget(dialog.table.viewport(), dialog.table.visualItemRect(item).center(), twice=True)
    h.wait_for(lambda: cam.library() is None, "the Tool Library to close")
    h.settle()


def made(label):
    h.check("%s has a toolpath" % label, cam.state(label) == "valid", cam.cam().result(cam.op(label)))


def ok():
    b.button("OK")


ok.done = lambda: cam.panel() is None and cam.generated()
ok.done_what = "the dialog closed and the toolpath was made"
ok.timeout_s = 120


def a_part():
    b.start("milling")
    Gui.activateWorkbench("Fission180Workbench")
    cam.plate(App.newDocument("Plate"))
    h.fit()
    cam.enter()


def a_setup():
    b.ribbon("New Setup")
    h.settle()
    h.check("A the setup says its stock", "Stock 102 x 62 x 11 mm" in b.said(), b.said())
    b.button("OK")
    h.settle()


def a_face():
    b.ribbon("Face")
    h.settle()
    fits("A Face")
    b.button("OK")
    h.settle()
    h.check("A told to pick a tool, the dialog stays", "Pick a tool" in cam.message(), cam.message())
    pick_tool("50 mm face mill")
    h.check("A nothing is missing", cam.message() == "", cam.message())


def b_pocket():
    made("Face1")
    h.check("B Face's toolpath shows", cam.view_counts().get("paths", 0) > 0, cam.view_counts())
    b.ribbon("2D Pocket")
    h.settle()
    fits("B 2D Pocket")
    h.wait_for(lambda: not cam.view_counts().get("paths"), "Face's toolpath to go out of the way")
    h.check("B no height planes over the part", "planes" not in cam.view_counts(), cam.view_counts())
    h.check("B asked for the pocket's floor", "floor of the pocket" in cam.message() or "Pick a tool" in cam.message(),
            cam.message())


def b_tool():
    pick_tool("6 mm flat end mill")
    h.check("B asked for the pocket's floor", "floor of the pocket" in cam.message(), cam.message())
    x.click(h.screen_point(App.Vector(25, 38, 5)))
    h.settle()
    h.check("B the floor is picked", cam.box_text("geometry") == "1 face", cam.box_text("geometry"))
    tab("Heights")
    h.wait_for(lambda: cam.view_counts().get("planes") == 5, "the height planes on the Heights tab")
    h.shot("heights")
    tab("Geometry")
    h.wait_for(lambda: "planes" not in cam.view_counts(), "the height planes to go with their tab")
    h.shot("pocket")


def b_again():
    made("2D Pocket1")
    b.ribbon("2D Pocket")
    h.settle()
    tab("Tool")
    b.click_widget(cam.panel().tool_button)
    h.wait_for(lambda: cam.library() is not None, "the Tool Library")
    h.settle()
    dialog = cam.library()
    h.check("B the library the last tool was from", dialog.libraries.currentItem().text() == METRIC,
            dialog.libraries.currentItem().text())
    tool = dialog.current_tool()
    h.check("B on the tool in use", tool is not None and tool["name"] == "6 mm flat end mill", tool)
    h.shot("library")
    b.button("Cancel")
    h.wait_for(lambda: cam.library() is None, "the Tool Library to close")
    b.button("Cancel")
    h.wait_for(lambda: cam.panel() is None, "the dialog to close")
    h.settle()
    h.check("B Cancel leaves nothing behind", [o.Label for o in cam.operations()] == ["Face1", "2D Pocket1"],
            [o.Label for o in cam.operations()])
    h.wait_for(lambda: cam.view_counts().get("paths", 0) > 0, "the toolpaths to show again")


def c_drill():
    b.ribbon("Drill")
    h.settle()
    pick_tool("6 mm spot drill")
    x.click(h.screen_point(cam.hole_point(cam.body(), cam.hole_faces()[0])))
    h.settle()
    h.check("C a spot drill: told to pick a drill", "pick a drill" in cam.message(), cam.message())
    pick_tool("6 mm drill")
    h.check("C a drill is fine", cam.message() == "", cam.message())
    tab("Geometry")
    b.click_widget(cam.field("same_diameter"), QtCore.QPoint(8, cam.field("same_diameter").height() // 2))
    h.settle()


def d_simulate():
    made("Drill1")
    h.check("C all three holes", cam.stats("Drill1").get("holes", 3) == 3, cam.stats("Drill1"))
    b.ribbon("Simulate")
    h.wait_for(lambda: cam.player() is not None, "Simulate")
    h.settle()
    b.button("To End")


def d_simulated():
    said = cam.player().collisions.text()
    h.check("D nothing was hit", said.startswith("No rapid move went into the stock"), said)
    h.shot("simulated")
    b.button("Close")
    h.wait_for(lambda: cam.player() is None, "Simulate to close")


d_simulated.ready = lambda: cam.player() is not None and cam.player().playback.done()
d_simulated.ready_what = "the simulation is at its end"
d_simulated.while_busy = True
d_simulated.timeout_s = 120


def d_post():
    b.ribbon("Post Process")
    h.wait_for(lambda: cam.post_dialog() is not None, "Post Process")
    h.settle()
    browse = cam.post_widget("browse", QtWidgets.QPushButton)
    option = QtWidgets.QStyleOptionButton()
    browse.initStyleOption(option)
    room = browse.style().subElementRect(QtWidgets.QStyle.SE_PushButtonContents, option, browse).width()
    h.check("D the browse button shows its three dots", room >= browse.fontMetrics().horizontalAdvance("..."), room)
    folder = cam.post_widget("folder", QtWidgets.QLineEdit)
    b.field(folder, cam.out_dir())
    cam.post_widget("open", QtWidgets.QCheckBox) and cam.post_widget("open", QtWidgets.QCheckBox).setChecked(False)
    b.button("Post")


def d_posted():
    files = [f for f in os.listdir(cam.out_dir()) if f.endswith(".nc")]
    fields = [cam.post_widget(k) for k in ("post", "folder", "program", "units")]
    low = [(f.objectName(), f.height(), f.minimumSizeHint().height()) for f in fields
           if f.height() < f.minimumSizeHint().height()]
    h.check("D no field is squeezed by the result", not low, low)
    h.check("D the result is in words", "passes." not in cam.post_widget("result").text(),
            cam.post_widget("result").text())
    h.check("D the program is written", files == ["1001.nc"], (files, b.dialog()))
    print("[Fission 180] first_hours_milling: %d clicks from New Setup to the program" % s["clicks"], flush=True)
    h.check("D in %d clicks at most" % MOST_CLICKS, s["clicks"] <= MOST_CLICKS, s["clicks"])
    h.shot("posted")
    b.button("Close")
    h.wait_for(lambda: cam.post_dialog() is None, "Post Process to close")


d_posted.ready = lambda: any(f.endswith(".nc") for f in os.listdir(cam.out_dir()))
d_posted.ready_what = "the program was written"
d_posted.while_busy = True
d_posted.timeout_s = 120


def named(name, opens):
    """opens() asks for a name in a window of its own: typed there, then Enter."""

    def asked():
        top = QtWidgets.QApplication.activeModalWidget()
        return isinstance(top, QtWidgets.QInputDialog) and QtWidgets.QApplication.activeWindow() is top

    def typed():
        b.key("a", "ctrl")
        b.type_text(name + "\n")

    h.when(asked, typed, "the window that asks for a name")
    opens()
    h.settle()


def e_preset():
    cam.double_click_row("[T6] 2D Pocket1")
    h.wait_for(lambda: cam.panel() is not None, "the pocket's dialog")
    h.settle()
    tab("Tool")
    b.field(cam.field("feed_cutting_feed").findChild(QtWidgets.QLineEdit), "700")
    b.key("tab")
    named("Pine", lambda: b.click_widget(cam.field("preset_save")))
    h.check("E the preset is picked", cam.field("preset", QtWidgets.QComboBox).currentText() == "Pine",
            cam.field("preset", QtWidgets.QComboBox).currentText())
    h.check("E with the feed typed", cam.value("feed_cutting_feed") == 700, cam.value("feed_cutting_feed"))
    fits("E with a preset")
    h.shot("preset")


def e_template():
    made("2D Pocket1")
    named("Tray", lambda: cam.right_click_row("[T6] 2D Pocket1", "Save as Template..."))
    cam.right_click_row("Setup1", "New from Template...")
    h.wait_for(lambda: b.dialog() is not None, "New from Template")
    h.settle()
    h.shot("template")
    b.button("Add to Setup1")
    h.wait_for(lambda: b.dialog() is None, "New from Template to close")
    h.settle()


def e_used():
    ops = cam.operations()
    h.check("E the template's pocket is in the setup", [o.Label for o in ops][-1] == "2D Pocket2" and len(ops) == 4,
            [o.Label for o in ops])
    options = cam.cam().op_data(ops[-1])["options"]
    h.check("E with its feed", options["feeds"].get("cutting_feed") == 700, options["feeds"])
    b.undo()
    h.check("E one undo step", len(cam.operations()) == 3, [o.Label for o in cam.operations()])


h.run(
    "first_hours_milling",
    [a_part, a_setup, a_face, ok, b_pocket, b_tool, ok, b_again, c_drill, ok, d_simulate, d_simulated,
     d_post, d_posted, e_preset, ok, e_template, e_used],
    paced_by="state",
)
