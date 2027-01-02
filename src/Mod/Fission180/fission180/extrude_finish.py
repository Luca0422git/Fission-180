# SPDX-License-Identifier: LGPL-2.1-or-later
"""A dialog that cannot finish says so where the person is looking.

The book parity report's first pattern (about 40 entries): "Extrude OK doing nothing after an
option change", "feature edits that end with a warning were silently not saved". Two things
happened. OK on a dialog whose preview has a problem keeps the dialog open (like Fusion's),
but the warning was already in the dialog, so the click changed nothing on the screen. And a
command started while the dialog was open finishes the dialog first (taskui.Panel.finish: OK,
or Cancel when OK is refused): the edit was dropped without a word.

`SaysWhy` is mixed into the feature dialogs of Extrude, Revolve, Sweep, Loft and the
primitives (Box, Cylinder, Sphere, Torus, Coil); `speaking` wraps the accept() of the ones
with many ways out:

  refuse(text)   OK was pressed and the dialog stays open: the reason in the dialog and next
                 to the mouse (commands.tell), so the click is answered
  finish()       another command starts: OK if possible; else Cancel, saying next to the
                 mouse that the edit was not kept and why
"""

from . import log, warn
from .i18n import known_text, tr


def plain(text):
    """A dialog message without its warning sign."""
    text = (text or "").strip()
    return text.replace("⚠", "", 1).strip() if text.startswith("⚠") else text


def not_finished(title, reason):
    """What is said next to the mouse when OK is refused."""
    reason = plain(reason)
    return tr("{title} is not finished: {reason}", title=title, reason=reason) if reason else tr("{title} is not finished.", title=title)


def dropped(title, reason, editing=False):
    """What is said when another command ended the dialog and its work could not be kept."""
    reason = plain(reason)
    if editing and reason:
        return tr("The change to {title} was not kept: {reason}", title=title, reason=reason)
    if editing:
        return tr("The change to {title} was not kept.", title=title)
    if reason:
        return tr("{title} was not made: {reason}", title=title, reason=reason)
    return tr("{title} was not made.", title=title)


def activate_result(body, operation):
    """After OK: make the body the step's result is in the active one, with its component,
    when the step made that body (New Body, New Component) or when it belongs to the active
    component anyway. A Cut, Join or Intersect that changed a body of ANOTHER component
    leaves the active component as it is, like Fusion: cutting the Nozzle from a sketch of
    the active Axle made the Nozzle the active component, and the next sketch and extrude
    went into the Nozzle. True when the body was activated."""
    from . import components

    try:
        if body is None:
            return False
        if operation not in ("new_body", "new_component"):
            if components.container_of(body) is not components.active_component(body.Document):
                return False
        components.activate_body(body)
        return True
    except Exception as exc:
        warn("could not activate %s: %s" % (getattr(body, "Label", "?"), exc))
        return False


def typed_again():
    """OK was refused with the keyboard in a value field: what stands there is selected, so the
    number typed next replaces it ("abc" refused, then 10 typed gave "abc10"; a refused 0, then
    -5 gave "0-5"; 2026-12-21)."""
    from .compat import QtCore, QtWidgets

    def select():
        try:
            field = QtWidgets.QApplication.focusWidget()
            if isinstance(field, QtWidgets.QAbstractSpinBox):
                field.selectAll()
            elif isinstance(field, QtWidgets.QLineEdit):
                field.selectAll()
        except Exception:
            pass

    QtCore.QTimer.singleShot(0, select)


def speaking(accept):
    """Decorator for a dialog's accept(): when OK is refused (accept returns False) the
    reason the dialog shows is also said next to the mouse, so the click is answered. For
    the dialogs whose accept() has many ways out (Revolve, Sweep, Loft, the primitives)."""

    def wrapped(self, *args, **kwargs):
        result = accept(self, *args, **kwargs)
        if result is False and not getattr(self, "_closed", False):
            try:
                self._say(not_finished(self._what(), self.message.text()))
            except Exception:
                pass
            typed_again()
        return result

    wrapped.__name__ = getattr(accept, "__name__", "accept")
    wrapped.__doc__ = accept.__doc__
    return wrapped


class SaysWhy:
    """Mixin for a taskui.Panel (before Panel in the bases)."""

    def refuse(self, text):
        """OK cannot finish: say why in the dialog and next to the mouse. Returns False (what
        accept() returns to keep the dialog open)."""
        try:
            self.message.setText("⚠ " + plain(text))
        except Exception:
            pass
        self._say(not_finished(self._what(), text))
        if not getattr(self, "_ending_for_another", False):
            typed_again()
        return False

    def worth_saying(self):
        """True when the dialog holds work that a silent Cancel would lose: a step being
        edited, or one with a preview (override for more)."""
        if getattr(self, "editing", False):
            return True
        try:
            return self.feature() is not None
        except Exception:
            return False

    def finish(self):
        """Another command is starting: keep this edit if it is valid; else drop it and say
        so (it was dropped without a word)."""
        self._ending_for_another = True
        try:
            if self.accept():
                return
        finally:
            self._ending_for_another = False
        reason, say = "", False
        try:
            reason = self.message.text()
            say = bool(self.worth_saying())
        except Exception:
            pass
        self.reject()
        if say:
            self._say(dropped(self._what(), reason, bool(getattr(self, "editing", False))))

    def _what(self):
        title = getattr(self, "title", "") or tr("The command")
        return known_text(title[5:]) if title.startswith("Edit ") else title  # stays-english

    def _say(self, text):
        if getattr(self, "_ending_for_another", False):
            return  # (finish() says it once, after the dialog closed)
        import time

        last = getattr(self, "_said", None)
        now = time.monotonic()
        if last is not None and last[0] == text and now - last[1] < 0.5:
            return  # (refuse() and the accept wrapper both speak: once is enough)
        self._said = (text, now)
        try:
            from . import commands

            commands.tell(text)
        except Exception as exc:
            warn("could not say %r: %s" % (text, exc))
            log(text)
