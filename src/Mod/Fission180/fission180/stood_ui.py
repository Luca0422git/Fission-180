# SPDX-License-Identifier: LGPL-2.1-or-later
"""In the dialog of a step that takes something from a part that was moved after it (stood.py): which part that is, and
the button "Use where it stands now". Nothing of it is there when no part has moved. OK alone leaves the step as it is;
Cancel takes the button's work back with the rest of the undo step."""

from . import stood, warn
from .compat import QtWidgets
from .i18n import tjoin, tr, trn

BUTTON = tr("Use where it stands now")
MANY = tr("Use where they stand now")
WAY = tr("Go the way the arrows show")
WAYS = ("MoveFeature", "MoveFaceFeature")
FRAME = (
    "QFrame#Fission180Stood { border: 1px solid rgb(224, 160, 48); border-radius: 4px; "  # no-tr
    "background: rgba(224, 160, 48, 38); }"  # no-tr
)


def _names(parts):
    labels = [part.Label for part in parts]
    if len(labels) > 3:
        return tr("{names} and {count} more", names=tjoin(", ", labels[:2]), count=len(labels) - 2)
    return labels[0] if len(labels) == 1 else tr("{names} and {last}", names=tjoin(", ", labels[:-1]), last=labels[-1])


def words(parts, own_way=False):
    """What the dialog says of the parts that have moved since. own_way: a Move, whose own component is turned now."""
    if own_way:
        return (
            trn("{parts} was moved after this step. The body still goes the way it went then, not the way the arrows show now.",
                "{parts} were moved after this step. The body still goes the way it went then, not the way the arrows show now.", len(parts), parts=_names(parts))
        )
    if len(parts) == 1:
        return tr("{parts} was moved after this step. The step goes on using it where it stood.", parts=_names(parts))
    return tr("{parts} were moved after this step. The step goes on using them where they stood.", parts=_names(parts))


class Row(QtWidgets.QFrame):
    def __init__(self, panel, step, parts):
        super().__init__()
        self.setObjectName("Fission180Stood")
        self.setStyleSheet(FRAME)
        self.panel, self.step, self.parts = panel, step, parts
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(8, 6, 8, 6)
        own_way = type(getattr(step, "Proxy", None)).__name__ in WAYS and stood.goes_another_way(step)
        self.text = QtWidgets.QLabel(words(parts, own_way))
        self.text.setWordWrap(True)
        column.addWidget(self.text)
        self.button = QtWidgets.QPushButton(WAY if own_way else BUTTON if len(parts) == 1 else MANY)
        self.button.setToolTip(tr("The step is worked out again from where the part stands now. Cancel takes that back."))
        self.button.clicked.connect(self._pressed)
        column.addWidget(self.button)

    def _pressed(self):
        try:
            self.button.setEnabled(False)
            names, many = _names(self.parts), len(self.parts) > 1
            stood.use_now(self.step)
            self.text.setText(
                tr("The step uses {names} where they stand now.", names=names)
                if many
                else tr("The step uses {names} where it stands now.", names=names)
            )
            self.button.hide()
            again = getattr(self.panel, "place_changed", None)
            if again is not None:  # (a dialog that keeps what it worked out)
                again()
            self.panel.schedule()
        except Exception as exc:
            warn("where the part stands now: %s" % exc)


def offer(panel, step):
    """`panel`, a dialog that is being made, is to edit `step`: the row at its top, if a part has moved since."""
    if step is None:
        return None
    try:
        parts = stood.moved_parts(step)
        if not parts:
            return None
        row = Row(panel, step, parts)
        panel.layout.insertRow(0, row)
        panel.stood_row = row
        return row
    except Exception as exc:
        warn("the parts that were moved: %s" % exc)
        return None
