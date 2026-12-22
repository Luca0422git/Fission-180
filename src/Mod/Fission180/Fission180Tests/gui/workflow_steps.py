# SPDX-License-Identifier: LGPL-2.1-or-later
"""A drawing made the way a small workshop makes one (hunt report drawing-workflows, 2026-12-22):
a Job lists what a person does; every action is done with the real mouse and keys, and its clicks
(mouse clicks and key presses, a typed word as one) and the app's time are counted.

    job = Job("shaft")
    job.new("A3"); job.base("Front", (160, 215), "1:1"); job.dims([([(0, 15), (0, -15)], (60, 215))])
    h.run("...", job.steps, paced_by="state")

Points of a view are its own coordinates (mm of the part, from the view's middle, y up); places are
mm on the sheet. Kept outside scenarios/ because every file there is a scenario."""

import time

import FreeCAD as App
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as wi

EMPTY = (28.0, 280.0)  # empty paper: a click there gives the sheet the keyboard


class Job:
    def __init__(self, name):
        self.name, self.steps, self.clicks, self.views = name, [], 0, {}
        self.began, self.notes, self.tasks = None, [], []

    # -- the script ------------------------------------------------------------------------
    def step(self, label, fn, clicks=0, until=None):
        def run():
            if self.began is None:
                self.began = time.monotonic()
            self.clicks += clicks
            fn()

        run.__name__ = "%s_%d_%s" % (self.name, len(self.steps), label)
        if until is not None:
            run.done, run.done_what = until, label
        self.steps.append(run)
        return run

    def note(self, text):
        self.notes.append(text)
        App.Console.PrintMessage("[Fission 180] workflow %s: %s\n" % (self.name, text))

    def mark(self, what):
        """A task ends here: its clicks and seconds."""

        def end():
            done = sum(t[1] for t in self.tasks)
            spent = sum(t[2] for t in self.tasks)
            seconds = time.monotonic() - self.began if self.began else 0.0
            self.tasks.append((what, self.clicks - done, round(seconds - spent, 1)))
            self.note("TASK %s: %d clicks, %.1f s" % self.tasks[-1])

        self.step("mark", end)

    def menu(self, group, label):
        self.step("menu_" + label.replace(" ", ""), lambda: d.group_menu(group, label), 2)

    def expect(self, panel):
        self.step(
            "dialog_" + panel, lambda: h.check(panel, d.panel_of(panel) is not None, d.panel())
        )

    def ok(self):
        self.step("ok", d.ok, 1)

    def click(self, view, u, v, clicks=1):
        def go():
            d.click_at(*d.to_page(self.view(view), (u, v)))

        self.step("click", go, clicks)

    def place(self, x, y, clicks=1):
        def go():
            d.move_to(x + 4.0, y + 3.0)
            d.move_to(x, y)

        self.step("move", go)
        self.step("place", lambda: d.click_at(x, y), clicks)

    def key(self, key, clicks=1):
        self.step("key", lambda: d.key(key), clicks)

    def set(self, panel, field, value):
        """A drop-down's choice, a typed text or a ticked box of a dialog."""

        def go():
            p = d.panel_of(panel)
            widget = getattr(p, field) if isinstance(field, str) else field(p)
            if isinstance(widget, QtWidgets.QComboBox) and not widget.isEditable():
                d.choose(widget, value)
            elif isinstance(widget, QtWidgets.QComboBox):
                d.set_combo_text(widget, value)
            elif isinstance(widget, QtWidgets.QCheckBox):
                if widget.isChecked() != value:
                    wi.click(widget, QtCore.QPoint(8, widget.height() // 2))
            elif isinstance(widget, QtWidgets.QPlainTextEdit):
                widget.setFocus()
                widget.setPlainText(value)
            elif not value.isascii():  # (Qt's test keyboard types ASCII only: pasted)
                widget.setFocus()
                widget.selectAll()
                widget.insert(value)
                widget.textEdited.emit(value)
            else:
                d.type_into(widget, value)

        self.step("set", go, 2)

    # -- what is on the sheet ---------------------------------------------------------------
    def view(self, key):
        found = App.ActiveDocument.getObject(self.views[key])
        return found

    def keep(self, key):
        """The view made last is called `key` from now on."""

        def go():
            known = set(self.views.values())
            fresh = [v for v in d.views() if v.Name not in known]
            if h.check("%s: view %s" % (self.name, key), bool(fresh), [v.Label for v in d.views()]):
                self.views[key] = sorted(fresh, key=lambda v: v.ID)[-1].Name

        self.step("keep_" + key, go)

    # -- the tasks ----------------------------------------------------------------------------
    def new(self, sheet=None, standard=None, units=None, tick=None, views=None):
        """File > New Drawing."""
        self.step("new", lambda: d.file_menu("New Drawing"), 2)
        self.expect("CreateDrawingPanel")
        if tick:

            def choose():
                p = d.panel_of("CreateDrawingPanel")
                d.choose(p.contents, "Select")
                for i in range(p.bodies.count()):
                    item = p.bodies.item(i)
                    if (item.checkState() == QtCore.Qt.Checked) != (tick in item.text()):
                        rect = p.bodies.visualItemRect(item)
                        spot = QtCore.QPoint(rect.left() + 8, rect.center().y())
                        wi.click(p.bodies.viewport(), spot)

            self.step("contents", choose, 4)
        for field, value in (
            ("standard", standard),
            ("units", units),
            ("sheet", sheet),
            ("views", views),
        ):
            if value:
                self.set("CreateDrawingPanel", field, value)
        self.ok()

    def base(self, orientation, at, scale, style="Visible Edges", key="base", marks=False):
        self.expect("BaseViewPanel")
        self.set("BaseViewPanel", "orientation", orientation)
        self.set("BaseViewPanel", "scale", scale)
        self.set("BaseViewPanel", "style", style)
        self.place(*at)
        if marks:
            self.set("BaseViewPanel", lambda p: p.auto_boxes["holes"], True)
        self.ok()
        self.keep(key)

    def projected(self, parent, places):
        """[(key, x, y)]"""
        self.menu("CREATE", "Projected View")
        self.click(parent, 0.0, 0.0)
        for key, x, y in places:
            self.place(x, y)
            self.keep(key)
        self.key(QtCore.Qt.Key_Return)

    def section(self, parent, points, at, key="section", **options):
        self.menu("CREATE", "Section View")
        self.click(parent, 0.0, 0.0)
        for u, v in points:
            self.click(parent, u, v)
        if len(points) > 2:
            self.key(QtCore.Qt.Key_Return)
        self.place(*at)
        for field, value in options.items():
            self.set("SectionPanel", field, value)
        self.ok()
        self.keep(key)

    def detail(self, parent, centre, radius, at, scale, key="detail"):
        self.menu("CREATE", "Detail View")
        self.click(parent, 0.0, 0.0)
        self.click(parent, *centre)
        self.click(parent, centre[0] + radius, centre[1])
        self.place(*at)
        self.set("DetailPanel", "scale", scale)
        self.ok()
        self.keep(key)

    def dims(self, view, wanted):
        """Dimension (D), [(points to click, where its text goes)], Esc."""
        self.step("focus", lambda: d.click_at(*EMPTY), 1)
        self.key("d")
        for points, at in wanted:
            for u, v in points:
                self.click(view, u, v)
            self.place(*at)
        before = []
        self.steps[-1].__name__ += "_last"
        self.key(QtCore.Qt.Key_Escape)
        del before

    def dim_dialog(self, at, **options):
        """Double-click a dimension's text and set its dialog's fields."""
        self.step("edit_dim", lambda: d.double_click_at(*at), 2)
        self.expect("DimensionEditPanel")
        for field, value in options.items():
            self.set("DimensionEditPanel", field, value)
        self.ok()

    def hole_note(self, view, on, at):
        self.menu("TEXT", "Hole and Thread Note")
        self.click(view, *on)
        self.place(*at)
        self.step(
            "noted",
            lambda: h.check(
                "%s: hole note made" % self.name,
                getattr(d.panel(), "made", 0) == 1,
                (d.panel() and d.panel().message.text(), on),
            ),
        )
        self.step("end_note", lambda: d.panel() and d.key(QtCore.Qt.Key_Escape), 1)

    def centerline(self, view, first, second):
        self.menu("GEOMETRY", "Centerline")
        self.click(view, *first)
        self.click(view, *second)
        self.step("end_line", lambda: d.panel() and d.key(QtCore.Qt.Key_Escape), 1)

    def hole_table(self, view, corner, at):
        self.menu("TABLES", "Hole Table")
        self.click(view, 0.0, 0.0)
        self.click(view, *corner)
        self.place(*at)
        self.step("end_table", lambda: d.panel() and d.ok(), 1)

    def parts_list(self, view, at):
        self.menu("TABLES", "Parts List")
        if view is not None:
            self.step("which", lambda: d.panel().view is None and self._press(view), 1)
        self.place(*at)
        self.step("end_table", lambda: d.panel() and d.ok(), 1)

    def _press(self, view):
        d.click_at(*d.to_page(self.view(view), (0.0, 0.0)))

    def more_base(self, orientation, at, scale, style="Visible Edges", key="more", menu="Base View"):
        self.menu("CREATE", menu)
        self.base(orientation, at, scale, style, key)

    def sheet(self, add=True):
        """The sheet bar's + (a new sheet), then its place is empty."""

        def go():
            from fission180 import drawing_sheets_ui

            wi.click(drawing_sheets_ui.bar_of(d.page()).sheet_bar.plus)

        self.step("new_sheet", go, 1)

    def text(self, a, b, words):
        self.menu("TEXT", "Text")
        self.step("corner", lambda: d.click_at(*a), 1)
        self.step("corner2", lambda: d.click_at(*b), 1)
        self.set("TextPanel", "text", words)
        self.ok()

    def title(self, **fields):
        self.menu("MODIFY", "Title Block")
        for key, value in fields.items():
            self.set("TitleBlockPanel", lambda p, k=key: p.fields[k], value)
        self.ok()

    def save_pdf(self, folder, suffix=""):
        def go():
            from fission180 import drawing_sheets

            path = "%s/%s%s.pdf" % (folder, self.name, suffix)
            drawing_sheets.export_pdf(d.page(), path)

        self.step("pdf", go)

    def change(self, label, fn):
        """The design changed (by script: the drawing is the subject), the drawing looked at."""

        def go():
            fn(App.ActiveDocument)
            App.ActiveDocument.recompute()

        self.step("change_" + label, go)

    def total(self):
        self.step(
            "total",
            lambda: self.note(
                "TOTAL %d clicks, %.0f s" % (self.clicks, time.monotonic() - self.began)
            ),
        )
