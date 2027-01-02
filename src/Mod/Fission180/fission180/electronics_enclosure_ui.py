# SPDX-License-Identifier: LGPL-2.1-or-later
"""Create Enclosure from Board: the dialog of electronics_enclosure.py. The box is there while the values are typed; Cancel
takes it away. With a part of an enclosure picked the dialog edits that one."""

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, electronics_board3d_ui, electronics_ui, parameters, taskui, warn
from . import electronics_enclosure as case
from .compat import QtCore, QtWidgets
from .electronics_board3d import Stopped
from .i18n import tjoin, tr

ROWS = (
    ("Wall", tr("Wall")),
    ("Clearance", tr("Board to wall")),
    ("Radius", tr("Corner radius")),
    ("Floor", tr("Floor", about="of an enclosure: the bottom plate")),
    ("Lid", tr("Lid", about="of an enclosure")),
    ("Below", tr("Room below")),
    ("Above", tr("Room above")),
    ("Split", tr("Lid begins at")),
    ("Standoff", tr("Standoff diameter")),
    ("Screw", tr("Screw hole")),
    ("Opening", tr("Cut-out gap")),
)
WORDS = {name: words for name, words, _value in case.VALUES}


class EnclosurePanel(taskui.Panel):
    title = tr("Create Enclosure from Board")
    icon = "elec_enclosure"
    last = None

    def __init__(self, doc, obj, part=None):
        super().__init__(doc, tr("Edit Enclosure") if part is not None else tr("Create Enclosure"))
        EnclosurePanel.last = self
        self.obj = obj
        self.new = part is None
        self.part = part
        self.fields = {}
        self.said = []
        try:
            if part is None:
                with case.progress():
                    self.part = case.make(obj)
        except Stopped:
            self.cleanup()
            taskui._end_transaction(doc, abort=True)
            raise  # (the command says it; no dialog)
        except ValueError as exc:
            self.said = [str(exc)]
        for name, label in ROWS:
            field = taskui.DistanceField(self._value(name), "mm", lambda _value: self.schedule())
            field.widget.setObjectName("Fission180Case" + name)
            field.widget.setToolTip(tr("{what} (the parameter {name})", what=WORDS[name], name=self._full(name)))
            self.layout.addRow(label, field.widget)
            self.fields[name] = field
        self.holes = QtWidgets.QListWidget()
        self.holes.setObjectName("Fission180CaseOpenings")
        self.holes.setToolTip(tr("The parts near the board's edge. A checked one gets a cut-out in the wall, which follows it."))
        chosen = case._load(self.part).get("chosen") or {} if self.part is not None else {}
        for uid, name, wanted in case.openings(obj) if self.part is not None else ():
            row = QtWidgets.QListWidgetItem(name, self.holes)
            row.setData(QtCore.Qt.UserRole, uid)
            row.setFlags(row.flags() | QtCore.Qt.ItemIsUserCheckable)
            row.setCheckState(QtCore.Qt.Checked if chosen.get(uid, wanted) else QtCore.Qt.Unchecked)
        self.holes.setMaximumHeight(max(48, min(160, 24 * self.holes.count() + 8)))
        self.holes.itemChanged.connect(lambda _row: self.schedule())
        self.layout.addRow(tr("Cut-outs", about="openings in the wall of an enclosure"), self.holes)
        self.finish_layout()
        self._say(self.said or self._words())

    def _full(self, name):
        return case._names(case._load(self.part)["prefix"])[name] if self.part is not None else name

    def _value(self, name):
        if self.part is None:
            return next(value for one, _words, value in case.VALUES if one == name) or 1.0
        return parameters.value_of(self.doc, self._full(name))

    def _words(self):
        return case.words(self.part)

    def _say(self, words):
        self.message.setText(tjoin(" ", words))

    def feature(self):
        return None

    def chosen(self):
        rows = [self.holes.item(n) for n in range(self.holes.count())]
        return {row.data(QtCore.Qt.UserRole): row.checkState() == QtCore.Qt.Checked for row in rows}

    def _tick(self):
        try:
            self._put()
        except Exception as exc:
            warn("enclosure: %s" % exc)

    def _put(self):
        if self.part is None:
            return False
        try:
            for name, field in self.fields.items():
                if abs(field.value() - self._value(name)) > 1e-6:
                    parameters.set_user(self.doc, self._full(name), "%.6g mm" % field.value())
            with case.progress():
                words = case.choose(self.part, self.chosen())
        except Stopped as exc:  # (half of it is changed in the dialog's own undo step: all of that goes)
            self.reject()
            commands.tell(str(exc))
            return False
        except ValueError as exc:
            self._say(["⚠ %s" % str(exc)])
            return False
        self._say(words)
        return True

    def accept(self):
        self._timer.stop()
        if not self._put():
            return False
        self.cleanup()
        taskui._end_transaction(self.doc)
        self._close()
        return True


def _picked_case(obj):
    for sel in Gui.Selection.getSelectionEx(obj.Document.Name, 0):
        for one in electronics_board3d_ui._along(sel):
            for part in case.enclosures(obj):
                if one is part or one in part.OutListRecursive:
                    return part
    return None


class EnclosureCommand(electronics_ui.Command):
    label = tr("Create Enclosure from Board")
    tip = tr("A box with a lid around the board: standoffs under its mounting holes, and cut-outs that follow the connectors at its edge")
    icon = "elec_enclosure"

    def why(self):
        return electronics_board3d_ui._no_board()

    def run(self):
        obj = electronics_board3d_ui._design()
        electronics_board3d_ui._dialog(lambda: EnclosurePanel(App.ActiveDocument, obj, _picked_case(obj)))


COMMANDS = {"Fission180_ElecEnclosure": EnclosureCommand}
