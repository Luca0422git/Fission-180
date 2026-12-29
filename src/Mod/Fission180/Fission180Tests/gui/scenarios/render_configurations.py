# SPDX-License-Identifier: LGPL-2.1-or-later
"""RENDER > Render for the configurations of a design, with real input (track/together, part 3).

A 40 x 20 x 10 block with the configurations Short (40 long, active), Long (60) and Gone (0 long: it
cannot be made).

A  Render has Configurations: "Active Only (Short)"; Size in the Pictures is greyed.
B  Choose...: the table with ticks; Gone unticked, OK: "2 of 3..."; the file names are said. OK makes two
   pictures of the front, at one scale: 40 and 60 mm are as 2 to 3 in pixels. The window shows the
   first; Configuration: Long shows the other. The design is still Short and has nothing to undo.
C  All (3), each filling its picture, the same file: two files are there already; OK again makes them;
   both blocks are as wide now; the window names Gone and why.
D  Stop in the middle of a big picture: said, the dialog stays; Esc in the middle: no program is left.
F  A Section Analysis: what it cuts away is cut away in the picture of every configuration.
E  A design without configurations has no such rows in the dialog.

Where no renderer is there, it says "skipped"."""

import glob
import os
import tempfile

import FreeCAD as App
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import blend_steps as bl
from Fission180Tests.gui import configurations_steps as cs
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as st
from Fission180Tests.gui import widget_input as w
from Fission180Tests.gui import workspaces_steps as ws

SIZE = (480, 240)
FOLDER = tempfile.mkdtemp(prefix="fission180-render-rows-scenario-")
OWN = tempfile.mkdtemp(prefix="fission180-render-rows-own-")
tempfile.tempdir = OWN  # (so that what is left behind is this program's)
s = {}


def rp():
    from fission180 import render_panels

    return render_panels


def rm():
    from fission180 import render

    return render


def panel():
    return rp().current_panel(rp().RenderPanel)


def field(name):
    return panel().form.findChild(QtWidgets.QWidget, rp().PREFIX + name)


def window():
    for widget in h.top_widgets():
        if widget.objectName() == "Fission180RenderPicture" and widget.isVisible():
            return widget
    return None


def state():
    from fission180 import configurations as conf

    doc = App.getDocument(s["doc"])
    return conf.load(doc)["active"], doc.UndoCount, sorted(App.listDocuments()), App.ActiveDocument.Name


def wide(name):
    """How many pixels of the middle row the block covers."""
    import numpy as np
    from PySide import QtGui

    image = QtGui.QImage(os.path.join(FOLDER, name)).convertToFormat(QtGui.QImage.Format_RGBA8888)
    data = np.frombuffer(bytes(image.constBits()), dtype=np.uint8)
    alpha = data.reshape(image.height(), image.width(), 4)[..., 3] / 255.0
    h.check("%s: %d x %d pixels" % ((name,) + SIZE), (image.width(), image.height()) == SIZE,
            (image.width(), image.height()))  # fmt: skip
    rows = (alpha > 0.5).any(axis=1).nonzero()[0]
    return float(alpha[(rows[0] + rows[-1]) // 2].sum())


def left():
    return [j for j in rm()._LIVE if not getattr(j, "preview", False)] + glob.glob(
        os.path.join(OWN, "fission180-render-*")
    )


def setup():
    from fission180 import configurations as conf

    plain = App.newDocument("Plain")
    st.block(plain, "Block", (30, 20, 10), (0, 0, 0))
    plain.recompute()
    doc, ids = cs.bracket()
    (gone,) = conf.add_rows(doc)
    conf.rename_row(doc, gone, "Gone")
    conf.set_cell(doc, gone, ids["width"], "0 mm")
    # a body far away that the person has hidden with its eye: in no picture
    from fission180 import body_visibility

    far = st.block(doc, "Far", (30, 20, 10), (300, 0, 0))
    doc.recompute()
    body_visibility.set_shown(far if far is not None else doc.getObject("Far"), False)
    doc.clearUndos()
    s["doc"] = doc.Name
    h.view().setCameraType("Orthographic")
    h.view().viewFront()
    h.fit(iso=False)


def a_open():
    s["before"] = state()
    h.ribbon("Render")


a_open.done = lambda: panel() is not None
a_open.done_what = "the Render dialog"


def b_choose():
    box = field("configurations")
    names = [box.itemText(i) for i in range(box.count())]
    h.check("A: the active one, all, or some", names == ["Active Only (Short)", "All (3)", "Choose..."], names)
    h.check("A: the active one first", box.currentIndex() == 0)
    h.check("A: no scale for one picture", not field("scale").isEnabled())
    fill("rows.png")
    bl.choose(box, "Choose...")


b_choose.done = lambda: cs.select() is not None
b_choose.done_what = "the table to tick"


def b_untick():
    dialog = cs.select()
    row = [r for r in dialog.rows() if r.text(0) == "Gone"][0]
    rect = dialog.list.visualItemRect(row)
    w.click(dialog.list.viewport(), QtCore.QPoint(rect.left() + 9, rect.center().y()))
    h.check("B: Gone is unticked", len(dialog.picked()) == 2, dialog.picked())
    h.shot("B-choose")
    cs.ok(dialog)


b_untick.done = lambda: cs.select() is None and field("configurations").currentText() == "2 of 3..."
b_untick.done_what = "the dialog says 2 of 3"


def b_render():
    h.check("B: the scale can be chosen", field("scale").isEnabled())
    h.check("B: the same in all", field("scale").currentText() == "The Same in All", field("scale").currentText())
    said = panel().info.text()
    h.check("B: how many, and their names", said.startswith("2 pictures, rows-<configuration>.png"), said)
    h.shot("B-dialog")
    h.task_button("OK")


b_render.done = lambda: window() is not None and panel() is None
b_render.done_what = "the pictures' window, the dialog closed"


def b_look():
    names = sorted(os.listdir(FOLDER))
    h.check("B: a picture for each", names == ["rows-Long.png", "rows-Short.png"], names)
    h.check("B: one scale: 60 to 40", abs(wide("rows-Long.png") / wide("rows-Short.png") - 1.5) < 0.02,
            (wide("rows-Long.png"), wide("rows-Short.png")))  # fmt: skip
    shown = window()
    h.check("B: the first is shown", shown.path.endswith("rows-Short.png"), shown.path)
    h.check("B: nothing failed", not hasattr(shown, "failed"))
    bl.choose(shown.which, "Long")
    h.check("B: and the other", shown.path.endswith("rows-Long.png"), shown.path)
    h.check("B: its picture", shown.picture.pixmap().width() > 100)
    h.shot("B-window")
    h.check("B: the design is as it was", state() == s["before"], (state(), s["before"]))
    h.check("B: nothing is left", left() == [], left())
    shown.close()


b_look.done = lambda: window() is None
b_look.done_what = "the window closed"


def c_all():
    p = panel()
    h.check("C: the size of last time", (p.width.value(), p.height.value()) == SIZE, (p.width.value(), p.height.value()))
    fill("rows.png")
    bl.choose(field("configurations"), "All (3)")
    bl.choose(field("scale"), "Each Fills Its Picture")
    h.task_button("OK")
    p = panel()
    h.check("C: nothing is made yet", p is not None and p.job is None)
    h.check("C: two are there already", p.message.text().startswith("⚠ 2 files"), p.message.text())
    h.task_button("OK")


def c_all_done():
    s["said"] = s.get("said", []) + h.new_errors()  # (one is expected: the row that fails, c_look)
    return window() is not None and panel() is None


c_all.done = c_all_done
c_all.done_what = "the pictures' window"


def c_look():
    said = s["said"] + h.new_errors()
    h.check("C: the log names Gone and nothing else", said and all("Gone has a step that fails" in e for e in said), said)
    shown = window()
    h.check("C: each fills its picture", abs(wide("rows-Long.png") - wide("rows-Short.png")) < 2,
            (wide("rows-Long.png"), wide("rows-Short.png")))  # fmt: skip
    text = shown.failed.text() if hasattr(shown, "failed") else ""
    h.check("C: Gone is named, and why", "Not made: Gone has a step that fails" in text, text)
    h.shot("C-window")
    h.check("C: the design is as it was", state() == s["before"], (state(), s["before"]))
    shown.close()


c_look.done = lambda: window() is None
c_look.done_what = "the window closed"


def fill(name, size=SIZE, quality="Draft"):
    bl.choose(field("size"), "Custom")
    if field("lock").isChecked():
        field("lock").click()
    bl.type_into(field("width"), "%d\t" % size[0])
    bl.type_into(field("height"), "%d\t" % size[1])
    bl.choose(field("quality"), quality)
    if not field("transparent").isChecked():
        field("transparent").click()
    bl.type_into(field("path"), os.path.join(FOLDER, name))
    p = panel()
    h.check("the size typed", (p.width.value(), p.height.value()) == size, (p.width.value(), p.height.value()))


def d_big():
    fill("big.png", (3000, 2250), "Final")
    bl.choose(field("configurations"), "Choose...")


d_big.done = b_choose.done
d_big.done_what = b_choose.done_what


def d_start():
    h.task_button("OK")


def running():
    job = panel().job if panel() is not None else None
    return job is not None and job.stage == "render" and job._now is not None and job._now.job._process is not None


d_start.done = running
d_start.done_what = "the first big picture is being made"


def d_stop():
    said = panel().info.text()
    h.check("D: which one is being made", "Short: rendering" in said, said)
    h.shot("D-running")
    st.click_widget(field("stop"))
    p = panel()
    h.check("D: Stop: the dialog stays and says so", p is not None and p.job is None and "Stopped" in p.message.text(),
            p.message.text())  # fmt: skip
    h.wait_for(lambda: left() == [], "the stopped renderer to be gone")  # (the dialog does not wait for it)
    h.check("D: no file, no program", not glob.glob(os.path.join(FOLDER, "big*")) and left() == [], left())
    h.check("D: the choice stays", field("configurations").currentText() == "2 of 3..." and field("scale").isEnabled())
    h.task_button("OK")


d_stop.done = running
d_stop.done_what = "the renderer runs again"


def d_escape():
    h.press(QtCore.Qt.Key_Escape)


d_escape.done = lambda: panel() is None and left() == []
d_escape.done_what = "Esc closed the dialog"


def d_escaped():
    h.check("D: Esc: no file, no program", not glob.glob(os.path.join(FOLDER, "big*")) and left() == [], left())
    h.check("D: the design is as it was", state() == s["before"], (state(), s["before"]))
    # a Section Analysis that takes the first 10 mm away
    from fission180 import section, section_ui

    doc = App.getDocument(s["doc"])
    plane = next(o for o in doc.getObject("Body").Origin.OriginFeatures if o.Role == "YZ_Plane")
    one = section.make(doc, (plane, ""), {"distance": 10})
    doc.recompute()
    if section.normal_of(one.CutPlacement).x > 0:  # (that way it is cut away)
        section.update(one, (plane, ""), {"flip": True})
        doc.recompute()
    doc.clearUndos()
    s["before"] = state()
    h.check("F: the section shows", section_ui.visible_sections(doc) == [one])
    h.ribbon("Render")


d_escaped.done = lambda: panel() is not None
d_escaped.done_what = "the Render dialog"


def f_cut():
    fill("cut.png")
    bl.choose(field("configurations"), "Choose...")


f_cut.done = b_choose.done
f_cut.done_what = b_choose.done_what


def f_render():
    bl.choose(field("scale"), "The Same in All")
    h.task_button("OK")


f_render.done = b_render.done
f_render.done_what = b_render.done_what


def f_look():
    across = wide("cut-Long.png"), wide("cut-Short.png")
    h.check("F: what the section cuts away is in no picture: 50 to 30", abs(across[0] / across[1] - 5 / 3.0) < 0.02,
            across)  # fmt: skip
    h.shot("F-window")
    h.check("F: the design is as it was", state() == s["before"], (state(), s["before"]))
    window().close()


f_look.done = lambda: window() is None
f_look.done_what = "the window closed"


def to_plain():
    ws.tab("Plain")


to_plain.done = lambda: App.ActiveDocument.Name == "Plain"
to_plain.done_what = "the design without configurations"


def e_check():
    box = panel().form.findChild(QtWidgets.QComboBox, rp().PREFIX + "configurations")
    h.check("E: no Configurations in this dialog", box is None or not box.isVisible())
    h.shot("E-plain")
    h.task_button("Cancel")


e_check.done = lambda: panel() is None
e_check.done_what = "the dialog closed"


def end():
    import shutil

    tempfile.tempdir = None
    for folder in (FOLDER, OWN):
        shutil.rmtree(folder, ignore_errors=True)
    h.expect_no_errors("rendering configurations")


def skipped():
    h.note("skipped", "render_configurations: there is no renderer: %s" % rm().problem())


for slow in (b_render, c_all, d_start, d_stop, f_render):
    slow.timeout_s = 300  # (a picture: a busy machine without a graphics card)

if rm().problem() is None:
    steps = [setup]
    steps += ws.leg("menu_render", lambda: ws.menu("render"), "render")
    steps += [a_open, b_choose, b_untick, b_render, b_look, a_open, c_all, c_look]
    steps += [a_open, d_big, b_untick, d_start, d_stop, d_escape, d_escaped]
    steps += [f_cut, b_untick, f_render, f_look, to_plain]
    steps += ws.leg("menu_render_plain", lambda: ws.menu("render"), "render")
    steps += [a_open, e_check, end]
else:
    steps = [setup, skipped, end]

h.run("render_configurations", steps, paced_by="state")
