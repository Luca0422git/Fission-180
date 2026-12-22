# SPDX-License-Identifier: LGPL-2.1-or-later
"""TABLES > Hole Table (drawing_holetable.py): click the view whose holes are listed (one that
looks straight into them), then the origin X and Y are measured from (a corner of the part,
or any point of the view), then where the table's top left corner goes. The tags appear on
the view beside the holes; OK keeps it (one undo step)."""

from . import drawing, drawing_annot, drawing_holetable, drawing_ui
from .drawing_ui import DrawingPanel, pick_at, view_at


class HoleTablePanel(DrawingPanel):
    title = "Hole Table"
    icon = "dw_table"

    def __init__(self, page):
        super().__init__(page, self.title)
        if not drawing.all_views(page):
            raise drawing.DrawingError("Place a view first: the hole table lists its holes.")
        self.view = None
        self.origin = None
        self.table = None
        self.finish_layout()
        self.say("Click the view whose holes the table lists (it looks straight into them).")

    def on_press(self, point, event):
        if self.table is not None:
            return True
        if self.view is None:
            view = view_at(self.page, point)
            if view is None:
                self.message.setText("Click on a view.")
                return True
            rows, _marks, _anchor = drawing_holetable.work_out(view, None)
            if not rows:
                self.message.setText(
                    "This view shows no hole end on: click a view that looks straight into "
                    "the holes."
                )
                return True
            self.view = view
            self.message.setText("")
            self.say("Click the origin: the corner X and Y are measured from.")
            return True
        if self.origin is None:
            view, name, local = pick_at(self.page, point, self.tolerance(), want_vertex=True)
            corner = None
            if not (name or "").startswith("Vertex"):  # (where a rounded corner would be)
                s = drawing.scale_of(self.view) or 1.0
                local_here = drawing.page_to_local(self.view, point)
                corner = drawing_holetable.corner_anchor(
                    self.view, local_here, 1.5 * self.tolerance() / s
                )
            if corner is not None:
                self.origin = corner
                self.message.setText("")
                self.say("Click where the table's top left corner goes.")
                return True
            if view is None or not drawing.same(view, self.view):
                self.message.setText("Click a corner (or any point) of the same view.")
                return True
            self.origin = drawing_annot.make_anchor(view, name if name else None, local)
            self.message.setText("")
            self.say("Click where the table's top left corner goes.")
            return True
        try:
            self.table = drawing_holetable.add_hole_table(self.page, self.view, self.origin, point)
        except drawing.DrawingError as exc:
            self.message.setText(str(exc))
            return True
        rows = drawing_holetable.rows_of(self.table)
        self.say(
            "Hole table with %d hole%s. OK to finish." % (len(rows), "" if len(rows) == 1 else "s")
        )
        self.schedule()
        return True

    def accept(self):
        if self.table is None:
            self.message.setText("Click the view, the origin and where the table goes first.")
            return False
        return super().accept()


class HoleTableCommand(drawing_ui._Base):
    title = "Hole Table"
    tip = "The holes of a view: tags, X and Y from an origin, size and thread"
    icon = "dw_table"

    def run(self):
        drawing_ui._start(HoleTablePanel)


COMMANDS = {"Fission180_DrawingHoleTable": HoleTableCommand}
