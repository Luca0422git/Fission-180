# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the project_* scenarios share: a whole project in the window, from an empty design to its files, as a
person makes it (beginner_input: the X server's own mouse and keyboard for the part; the tables and dialogs by
the helpers of their own scenarios). Each step waits for what the screen shows. Not a scenario itself."""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import configurations_steps as cs
from Fission180Tests.gui import dialog_input as di
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as w

s = b.s


def step(function, done=None, what="", seconds=None):
    """A named step with what has to show when it is done."""
    if done is not None:
        function.done, function.done_what = done, what
    if seconds is not None:
        function.timeout_s = seconds
    return function


def out(name):
    return os.path.join(s["folder"], name)


# -- Change Parameters ----------------------------------------------------------------------------
def parameters():
    from fission180 import parameters_ui

    p = parameters_ui.ParametersDialog.last
    return p if p is not None and p.isVisible() else None


def _adder():
    a = parameters().adder if parameters() is not None else None
    return a if a is not None and a.isVisible() else None


def _press(owner, text):
    found = [x for x in owner.findChildren(QtWidgets.QPushButton) if x.text().replace("&", "") == text]
    if h.check("a button %s" % text, bool(found)):
        w.click(found[0])


def new_parameters(*rows):
    """Steps: MODIFY > Change Parameters, a user parameter for each (name, unit, text), OK."""

    def open_it():
        si.menu_item("MODIFY", "Change Parameters")

    steps = [step(open_it, lambda: parameters() is not None, "Change Parameters is open")]
    for name, unit, text in rows:

        def add():
            w.click(parameters().add_button)

        def fill(name=name, unit=unit, text=text):
            a = _adder()
            si.type_into(a.name, name, enter=False)
            di.choose(a.unit, unit)
            si.type_into(a.expression, text, enter=False)
            w.click(a.buttons.button(QtWidgets.QDialogButtonBox.Ok))

        steps += [step(add, lambda: _adder() is not None, "Add User Parameter is open"),
                  step(fill, lambda: _adder() is None, "%s is added" % name)]  # fmt: skip

    def close():
        box = parameters().findChild(QtWidgets.QDialogButtonBox)
        w.click(box.button(QtWidgets.QDialogButtonBox.Ok))

    return steps + [step(close, lambda: parameters() is None, "Change Parameters closed")]


def change_parameter(name, text):
    """Steps: Change Parameters, the Expression of `name` typed over, OK."""

    def open_it():
        si.menu_item("MODIFY", "Change Parameters")

    def type_over():
        table = parameters().user
        rows = [r for r in range(table.rowCount()) if table.item(r, 0).data(QtCore.Qt.UserRole) == name]
        if not h.check("%s is in the list" % name, bool(rows)):
            return
        w.double_click(table.viewport(), table.visualItemRect(table.item(rows[0], 2)).center())
        editor = [e for e in table.findChildren(QtWidgets.QLineEdit) if e.isVisible()][0]
        QtTest.QTest.keyClick(editor, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
        QtTest.QTest.keyClicks(editor, text)
        QtTest.QTest.keyClick(editor, QtCore.Qt.Key_Return)

    def close():
        box = parameters().findChild(QtWidgets.QDialogButtonBox)
        w.click(box.button(QtWidgets.QDialogButtonBox.Ok))

    return [step(open_it, lambda: parameters() is not None, "Change Parameters is open"), type_over,
            step(close, lambda: parameters() is None, "Change Parameters closed", 120)]  # fmt: skip


# -- configurations ---------------------------------------------------------------------------------
def _configure():
    from fission180 import configurations_ui

    dialog = configurations_ui._open["configure"]
    return dialog if dialog is not None and dialog.isVisible() else None


def _cell(r, c):
    grid = cs.table().top
    row = grid.item(r, 0)
    return grid.item(r, c) if row is not None else None


def _spot(r, c):
    cs.front(cs.table())
    grid = cs.table().top
    grid.scrollToItem(_cell(r, c))
    return grid.visualItemRect(_cell(r, c)).center()


def configured(wanted, rows, first=None):
    """Steps: Create Configured Design, Configure... with the aspects whose text `wanted(aspect)` says yes to,
    a row for each {column number: text} of `rows` (0: its name; `first`: the name of the one there is)."""

    def create():
        si.menu_item("CONFIGURE", "Create Configured Design")

    def open_it():
        cs.front(cs.table())
        w.click(cs.table().findChild(QtWidgets.QPushButton, "Fission180ConfigurationConfigure"))

    def tick():
        from fission180 import configurations_ui as cu

        dialog, ticked = _configure(), 0
        for item in list(dialog.items()):
            if not wanted(item.data(0, cu.ROW)):
                continue
            item.parent().setExpanded(True)
            dialog.tree.scrollToItem(item)
            QtWidgets.QApplication.processEvents()
            rect = dialog.tree.visualItemRect(item)
            w.click(dialog.tree.viewport(), QtCore.QPoint(rect.left() + 9, rect.center().y()))
            ticked += item.checkState(0) == QtCore.Qt.Checked
        h.check("what differs is ticked", ticked >= 1, ticked)
        h.shot("configure")
        w.click(dialog.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok))

    steps = [
        step(create, lambda: cs.table() is not None, "the Configuration Table is open"),
        step(open_it, lambda: _configure() is not None, "the Configure dialog is open"),
        step(tick, lambda: _configure() is None and cs.table() is not None, "the Configure dialog closed"),
    ]
    def type_in(number, column, text):
        w.double_click(cs.table().top.viewport(), _spot(number, column + 1))
        editors = [e for e in cs.table().top.findChildren(QtWidgets.QLineEdit) if e.isVisible()]
        if h.check("an editor opened in the cell", bool(editors)):
            QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
            QtTest.QTest.keyClicks(editors[0], text)
            QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_Return)
            h.settle()

    if first:

        def name_first():
            type_in(0, 0, first)

        steps.append(name_first)
    for number, row in enumerate(rows, 1):

        def add():
            cs.front(cs.table())
            w.click(cs.table().findChild(QtWidgets.QPushButton, "Fission180ConfigurationAddConfigurations"))

        def fill(number=number, row=row):
            for column, text in row.items():
                type_in(number, column, text)

        steps += [step(add, lambda n=number: cs.table().top.rowCount() == n + 1, "a row more"), fill]
    return steps


def table_open():
    si.menu_item("CONFIGURE", "Configuration Table")


step(table_open, lambda: cs.table() is not None, "the Configuration Table is open")


def activate(number, check):
    """Steps: a click in front of row `number` of the open table, then check()."""
    from fission180 import configurations

    def click():
        w.click(cs.table().top.viewport(), _spot(number, 0))

    def active():
        table = configurations.load(App.ActiveDocument)
        return table["active"] == table["rows"][number]["id"]

    return [step(click, active, "row %d is active" % (number + 1), 120), check]


def table_close():
    cs.table().close()


step(table_close, lambda: cs.table() is None, "the table closed")


def export_configurations(kind, folder):
    """Steps: CONFIGURE > Export Configurations, all of them, as `kind` into `folder`."""

    def open_it():
        si.menu_item("CONFIGURE", "Export Configurations")

    def go():
        os.makedirs(out(folder), exist_ok=True)
        dialog = cs.select()
        d.type_into(dialog.folder, out(folder))
        d.choose(dialog.type, kind)
        cs.ok(dialog)

    return [step(open_it, lambda: cs.select() is not None, "Export Configurations is open"),
            step(go, lambda: cs.select() is None, "the files are written", 300)]  # fmt: skip


# -- drawing, picture ------------------------------------------------------------------------------
def drawing(prefix, check, orientation="Top", sheet="A4", scale="1:1"):
    """Steps: File > New Drawing, one base view, check(view), then back to the design's tab."""

    def looked():
        d.wait_geometry()
        h.shot("drawing")
        check(d.bases()[-1])

    def back():
        bar = h.document_tabs()
        names = [bar.tabText(i) for i in range(bar.count())]
        at = next((i for i, n in enumerate(names) if "rawing" not in n and n != "Home"), 0)
        b.click_widget(bar, bar.tabRect(at).center())

    steps = d.drawing_steps(prefix, views="Manual (place the base view)", sheet=sheet, base_at=(120, 120), scale=scale,
                            orientation=orientation)  # fmt: skip
    for one in steps:  # (the lines of two sculpted shells, hidden ones too, take a while)
        one.timeout_s = max(240, getattr(one, "timeout_s", 0))
    return steps + [step(looked, seconds=120), step(back, lambda: d.current_tab() != "drawing", "the design's tab")]


def extent(view):
    """(width, height) in mm of the part of what a drawing's view shows."""
    boxes = [e.optimalBoundingBox(False, False) for e in view.getVisibleEdges()]
    if not boxes:
        return 0.0, 0.0
    return tuple(
        (max(getattr(x, a + "Max") for x in boxes) - min(getattr(x, a + "Min") for x in boxes)) / float(view.Scale)
        for a in "XY"
    )


def _render_panel():
    from fission180 import render_panels

    return render_panels.current_panel()


def _picture():
    for widget in h.top_widgets():
        if widget.objectName() == "Fission180RenderPicture" and widget.isVisible():
            return widget
    return None


def picture(name):
    """Steps: the RENDER workspace, Render, a small Draft picture written to `name`, and back to DESIGN. Without a
    renderer: none (the photo is not what such a scenario is about; render_workspace is)."""
    from fission180 import render

    if not render.program():
        print("[Fission 180] project: no renderer here, so no picture", flush=True)
        return []

    def go():
        d.workspace("Render")

    def open_it():
        Gui.ActiveDocument.ActiveView.viewIsometric()
        h.fit(iso=False)
        h.ribbon("Render")

    def fill():
        from fission180 import render_panels

        def field(key):
            return _render_panel().form.findChild(QtWidgets.QWidget, render_panels.PREFIX + key)

        di.choose(field("size"), "Custom")
        if field("lock").isChecked():
            field("lock").click()
        di.type_into(field("width"), "480\t")
        di.type_into(field("height"), "360\t")
        di.choose(field("quality"), "Draft")
        di.type_into(field("path"), out(name))
        h.task_button("OK")

    def look():
        from PySide import QtGui

        image = QtGui.QImage(out(name))
        middle = image.pixelColor(240, 180)
        h.check("the picture is there, with the part in its middle",
                (image.width(), image.height()) == (480, 360) and middle != image.pixelColor(2, 2),
                (image.width(), image.height(), middle.name()))  # fmt: skip
        h.shot("picture")
        for button in _picture().findChildren(QtWidgets.QPushButton):
            if button.text() == "Close":
                button.click()
        d.workspace("Design")

    return [go, step(open_it, lambda: _render_panel() is not None, "the Render dialog"),
            step(fill, lambda: _picture() is not None and _render_panel() is None, "the picture's window", 600),
            step(look, lambda: _picture() is None, "the picture's window closed")]  # fmt: skip


# -- files -------------------------------------------------------------------------------------------
def step_volumes(path):
    import Part

    shape = Part.Shape()
    shape.read(path)
    return sorted(round(x.Volume, 3) for x in shape.Solids)


def print_volumes(path):
    """The volume of every object of a 3MF, read by the tests' own reader; each has to be closed."""
    from Fission180Tests.headless import print_files_check as files

    found = []
    for name, triangles in files.read(path)[0]:
        h.check("%s in %s is closed" % (name, os.path.basename(path)), files.open_edges(triangles) == 0)
        found.append(files.volume(triangles))
    return sorted(found)


def reopened(name):
    """Steps: Ctrl+S, the tab's x, the design opened again from Home."""

    def save():
        b.key("s", "ctrl")
        h.wait_for(lambda: b.dialog() is not None, "the Save window that asks what changed")
        h.settle()  # (a window just shown may not have the keyboard yet)
        b.type_text("\n")
        h.wait_for(lambda: b.dialog() is None, "the Save window to close")
        h.settle()
        h.check("%s is saved" % name, os.path.isfile(out(name + ".FCStd")))
        b.close_front()

    def open_it():
        b.open_from_home(name)
        s["volume before"] = s.get("volume now")

    return [save, open_it]
