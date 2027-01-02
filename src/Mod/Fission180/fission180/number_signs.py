# SPDX-License-Identifier: LGPL-2.1-or-later
"""How numbers look and are typed, whatever the language and the computer's settings (typed_number.py has the rule).

Shown: always a point, never a sign between the thousands, always western digits. With a German computer "1,000 mm"
(one, in a box with three decimals) was refused when typed again, an Arabic one wrote other digits, and the labels beside
the boxes, exports and programs have the point anyway. Qt and FreeCAD take the look from one place, Qt's default locale:
keep() sets it, and sets it again when FreeCAD's own preference changed it.

Typed: Fission 180's boxes read everything themselves (number_box, taskui). FreeCAD's and Qt's own do not: there Qt takes the
sign it does not expect as one between thousands ("2,5" was 25, without a word) and knows no digits but one set. guard()
puts Signs before the reading of any number box that gets the keyboard, once, so no window has to be changed for it."""

import os
import re

from . import typed_number, warn
from .compat import QtCore, QtGui, QtWidgets
from .i18n import tr

_state = {"on": False}
_NUMBER = re.compile(r"[\d.,]+")


def plain_locale():
    """A point for the decimals, nothing between the thousands, western digits."""
    locale = QtCore.QLocale.c()
    locale.setNumberOptions(QtCore.QLocale.OmitGroupSeparator | QtCore.QLocale.RejectGroupSeparator)
    return locale


def keep():
    """Qt's default locale is the plain one, for the windows that are open too."""
    if QtCore.QLocale().name() == "C":
        return
    locale = plain_locale()
    QtCore.QLocale.setDefault(locale)
    for window in QtWidgets.QApplication.topLevelWidgets():
        window.setLocale(locale)


def _put_in(text, before):
    """What a change put in `before` to make it `text`: one sign for a key, more for a paste."""
    start = len(os.path.commonprefix((text, before)))
    end = len(os.path.commonprefix((text[start:][::-1], before[start:][::-1])))
    return text[start : len(text) - end]


def with_point(text, before=""):
    """(what stands in FreeCAD's or Qt's own number box after a change, "") or (None, why not). `before`: what stood there.
    A comma just typed is the decimal point: it is seen as one at once, so "1,000" reads "1.000" on the screen. A number
    pasted whole is read by typed_number's rule."""
    if re.search(r"\w\s*\(", text) or not re.search(r"[.,]", text):
        return text, ""  # (between the values of a function FreeCAD has its own rule for a comma)
    if len(_put_in(text, before)) > 1:
        try:
            return typed_number.with_dots(text), ""
        except ValueError as exc:
            return None, str(exc)

    def one(found):
        typed = found.group().replace(",", ".")
        if typed.count(".") > 1:  # ("1.000," and "1,000.": the first sign stood between thousands)
            whole, share = typed.rsplit(".", 1)
            if typed_number._groups(whole, "."):
                return whole.replace(".", "") + "." + share
        return typed

    return _NUMBER.sub(one, text), ""


class Signs(QtGui.QValidator):
    """Stands before a line edit's own validator (`old`, or None) and hands it the text with the plain signs. `whole`:
    the box takes no decimals; `ours`: Fission 180 reads the commas itself."""

    def __init__(self, edit, old, ours, whole=False):
        super().__init__(edit)
        self.edit, self.old, self.ours, self.whole = edit, old, ours, whole
        self.before = edit.text()

    def validate(self, text, pos):
        try:
            plain = western = typed_number.western(text)
            if not self.ours:
                plain, why = with_point(western, self.before)
                if plain is None:
                    _say(why)
                    return QtGui.QValidator.Invalid, text, pos
            if plain != text:
                left = len(typed_number.western(text[:pos])) + len(plain) - len(western)
                pos = max(0, min(len(plain), left))
            state = QtGui.QValidator.Acceptable
            if self.old is not None:
                state, plain, pos = self.old.validate(plain, pos)
            if state == QtGui.QValidator.Invalid and self.whole and re.fullmatch(r"\D*\d*\.\d*\D*", plain):
                # (the point left out made "2.5" 25: it stays, and the box goes back to its number at the end)
                _say(tr("This box takes a whole number."))
                state = QtGui.QValidator.Intermediate
            if state != QtGui.QValidator.Invalid:
                self.before = plain
            return state, plain, pos
        except RuntimeError:  # (the box is going: its own validator went first, a circle's size at the pointer)
            self.old = None
            return QtGui.QValidator.Acceptable, text, pos
        except Exception as exc:
            warn("number signs: %s" % exc)
            return QtGui.QValidator.Acceptable, text, pos

    def fixup(self, text):
        try:
            fixed = self.old.fixup(text) if self.old is not None else None
            return text if fixed is None else fixed
        except Exception:
            return text


def _say(why):
    try:
        from . import commands

        commands.tell(why)
    except Exception as exc:
        warn("number signs: %s" % exc)


def guard(widget):
    """Signs before the reading of `widget` when a number is typed in it. Returns its line edit, or None."""
    spin = widget if isinstance(widget, QtWidgets.QAbstractSpinBox) else None
    if spin is None and isinstance(widget, QtWidgets.QLineEdit):
        parent = widget.parentWidget()
        spin = parent if isinstance(parent, QtWidgets.QAbstractSpinBox) else None
    if spin is not None:
        if isinstance(spin, QtWidgets.QDateTimeEdit):
            return None
        edit = spin.findChild(QtWidgets.QLineEdit)
        ours = type(spin).__module__.startswith("fission180") or bool(spin.property("fission180_formula"))
    elif isinstance(widget, QtWidgets.QLineEdit):
        from . import parameters_complete

        edit = widget
        ours = parameters_complete.is_value_box(widget)
        numbers = isinstance(widget.validator(), QtGui.QDoubleValidator) or widget.inherits("Gui::InputField")
        if not ours and not numbers:
            return None
    else:
        return None
    if edit is None:
        return None
    if not isinstance(edit.validator(), Signs):
        whole = not ours and isinstance(spin, QtWidgets.QSpinBox)
        edit.setValidator(Signs(edit, edit.validator(), ours, whole))
    else:
        edit.validator().before = edit.text()
    return edit


def _focus_changed(_old, new):
    try:
        if new is None:
            return
        keep()
        guard(new)
    except RuntimeError:
        pass  # (the box went meanwhile)
    except Exception as exc:
        warn("number signs: %s" % exc)


def install():
    """Once, at the start of the window."""
    app = QtWidgets.QApplication.instance()
    if app is None or _state["on"]:
        return
    _state["on"] = True
    keep()
    app.focusChanged.connect(_focus_changed)
