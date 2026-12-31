# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is typed while the window of a long job is up (progress_window.py) works when the job is done.

Before that window shows, keys wait in the system's queue and work afterwards. The window is modal, so from then on it
got them: E for Extrude, pressed right after Finish Sketch, was lost, and Enter or Space pressed its Cancel button. They
are kept here and given to Fission 180 after the job:

  * keys only, no clicks: something else may lie under the pointer when the job is done;
  * when nothing is computed and nothing waits for its turn any more (turns.py), one key in each turn of the event loop:
    of E, 5, Enter the 5 finds the box that E opened. What is typed meanwhile is put behind them;
  * not after a job that was stopped, and not when a question has come up: it was typed without knowing of it. An AI's
    call refuses keys by itself (ai/alive.py);
  * Esc stays the window's, and a key held down counts once.

A key event sent by a program reaches no shortcut, Qt looks for them with a real one only. _press goes the way Qt goes:
the widget with the keyboard may keep the key for itself, else a shortcut or an action of its window takes it, else the
widget gets it."""

import collections
import functools

from . import held_key, log, warn

AGAIN_MS = 20  # until it is asked again whether the job is over
TRIES = 250  # so many times (what hangs on longer than this is not the job)
_keys = collections.deque()  # (key, modifiers, text) in the order they were typed
_dialogs = []  # the windows of the jobs going on
_state = {"filter": None, "tries": 0, "given": False, "due": False, "quit": False}


def _qt():
    from .compat import QtCore, QtGui, QtWidgets

    return QtCore, QtGui, QtWidgets


def begin(dialog):
    """A long job begins; `dialog` is its window, which may show later or never."""
    QtCore, _QtGui, QtWidgets = _qt()
    app = QtWidgets.QApplication.instance()
    if not _state["quit"]:
        app.aboutToQuit.connect(_drop)
        _state["quit"] = True
    _dialogs.append(dialog)
    if _state["filter"] is None:
        _state["filter"] = _filter_class()()
        app.installEventFilter(_state["filter"])


def over(dialog, stopped):
    """Its window closes."""
    if dialog not in _dialogs:
        return
    _dialogs.remove(dialog)
    if stopped:
        _keys.clear()
    if _dialogs:
        return
    if not _keys:
        _drop()
        return
    _state.update(tries=0, given=False)
    _next_turn(0)


def waiting():
    """What is typed and not given yet (tests)."""
    return [text or key for key, _modifiers, text in _keys]


def _drop():
    _keys.clear()
    there, _state["filter"] = _state["filter"], None
    if there is not None:
        _qt()[2].QApplication.instance().removeEventFilter(there)


def _next_turn(ms):
    if not _state["due"]:
        _state["due"] = True
        _qt()[0].QTimer.singleShot(ms, _give)


# -- keeping them ----------------------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def _filter_class():
    from .compat import QtCore

    class Keys(QtCore.QObject):
        def __init__(self):
            super().__init__()
            K = QtCore.Qt
            self.hold = held_key.Hold()
            self.asked = None  # the press that came as Qt's question before it (ShortcutOverride)
            self.question, self.up = QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyRelease
            self.kinds = (self.question, QtCore.QEvent.KeyPress, self.up)
            self.escape = K.Key_Escape
            self.alone = {K.Key_Shift, K.Key_Control, K.Key_Alt, K.Key_AltGr, K.Key_Meta, K.Key_Super_L,
                          K.Key_Super_R, K.Key_CapsLock, K.Key_NumLock, K.Key_ScrollLock, K.Key_unknown, 0}  # fmt: skip

        def eventFilter(self, _obj, event):
            try:
                kind = event.type()
                if kind not in self.kinds or not event.spontaneous() or not _ours():
                    return False
                key, at = event.key(), event.timestamp()
                if kind == self.up:
                    self.hold.released(key, at)
                    return False
                if key == self.escape and _dialogs:
                    return False
                first = kind == self.question or self.asked != (key, at)  # (else the press that was asked about)
                self.asked = (key, at) if kind == self.question else None
                if first and not self.hold.pressed(key, at, event.isAutoRepeat()) and key not in self.alone:
                    _keys.append((key, event.modifiers(), event.text()))
                event.accept()  # (no shortcut takes it now)
                return True
            except Exception as exc:
                warn("a key during a long job: %s" % exc)
                return False

    return Keys


def _ours():
    """True while keys go into the line: the job's window is up, or it was and what was typed is not all given yet."""
    from .ai import progress

    if progress.working():
        return False
    _QtCore, _QtGui, QtWidgets = _qt()
    if QtWidgets.QApplication.activePopupWidget() is not None:
        return False
    asks = QtWidgets.QApplication.activeModalWidget()
    return bool(_keys) if asks is None else asks in _dialogs


# -- giving them -----------------------------------------------------------------------------------------
def _not_yet():
    import FreeCAD as App

    from . import busy, in_pieces, progress_window, turns

    if progress_window.working() or in_pieces.going():
        return True
    if any(doc.Recomputing or doc.Transacting for doc in App.listDocuments().values()):
        return True
    if _qt()[2].QApplication.activeModalWidget() is not None:
        return False  # (the one before opened it: its command goes on until it is closed)
    return bool(busy.jobs()) or turns.waiting()


def _give():
    _state["due"] = False
    if not _keys or _dialogs:  # (another job began: it goes on when that is over)
        return
    try:
        app = _qt()[2].QApplication
        if not _state["given"] and (app.activeModalWidget() is not None or app.activePopupWidget() is not None):
            log("%d keys typed during a long job are not used: a question came up" % len(_keys))
            _drop()
            return
        if _not_yet():
            _state["tries"] += 1
            if _state["tries"] > TRIES:
                log("%d keys typed during a long job are not used: something else goes on" % len(_keys))
                _drop()
            else:
                _next_turn(AGAIN_MS)
            return
        _state["given"] = True
        typed = _keys.popleft()
        if _keys:
            _next_turn(0)  # (before it is given: it may open a dialog that runs a loop of its own)
        else:
            _drop()
        _press(*typed)
    except Exception as exc:
        warn("a key typed during a long job: %s" % exc)


def _target():
    import FreeCADGui as Gui

    app = _qt()[2].QApplication
    popup = app.activePopupWidget()
    if popup is not None:
        return popup.focusWidget() or popup
    window = app.activeModalWidget() or app.activeWindow() or Gui.getMainWindow()
    return app.focusWidget() or window.focusWidget() or window


def _press(key, modifiers, text):
    import shiboken6

    from . import pointer

    QtCore, QtGui, QtWidgets = _qt()
    E, app = QtCore.QEvent, QtWidgets.QApplication
    held_key.stop()  # (another key was held before: this is a press of its own)
    target = _target()
    asked = QtGui.QKeyEvent(E.ShortcutOverride, key, modifiers, text)
    asked.ignore()  # (as Qt sends it: accepted only by who wants the key)
    app.sendEvent(target, asked)
    found = () if asked.isAccepted() or not shiboken6.isValid(target) else shortcuts(target, key, modifiers)
    if len(found) > 1:  # (Qt runs neither of two)
        if isinstance(found[0], QtGui.QShortcut):
            found[0].activatedAmbiguously.emit()
        return
    if found:
        (found[0].activated.emit if isinstance(found[0], QtGui.QShortcut) else found[0].trigger)()
        return
    for kind in (E.KeyPress, E.KeyRelease):
        if shiboken6.isValid(target):
            app.sendEvent(target, QtGui.QKeyEvent(kind, key, modifiers, text))
    pointer.hold_only(app.queryKeyboardModifiers())  # (Qt takes the Shift of a capital letter for held)


def shortcuts(target, key, modifiers):
    """What a real key on the widget `target` would set off: the shortcuts (Fission 180's keys) and the actions
    (FreeCAD's) of its window that have this key, by Qt's rules of where one holds."""
    QtCore, QtGui, _QtWidgets = _qt()
    K = QtCore.Qt
    shift, plain = K.KeyboardModifier.ShiftModifier, modifiers & ~K.KeyboardModifier.KeypadModifier
    ways = [plain]
    if plain & shift and not K.Key_A <= key <= K.Key_Z:
        ways.append(plain & ~shift)  # ("+" and "?" need Shift on many keyboards)
    wanted = [QtGui.QKeySequence(QtCore.QKeyCombination(way, K.Key(key))) for way in ways]
    window = target.window()
    while window.windowType() == K.WindowType.Tool and window.parentWidget() is not None:
        window = window.parentWidget().window()  # (a floating panel: the main window's shortcuts work in it)

    def right(keys):
        return any(its in wanted for its in keys)

    found = []
    for shortcut in window.findChildren(QtGui.QShortcut):
        if shortcut.isEnabled() and right(shortcut.keys()):
            if _holds(shortcut.parent(), shortcut.context(), target, window):
                found.append(shortcut)
    for action in window.findChildren(QtGui.QAction):
        if right(action.shortcuts()) and _action_holds(action, action.shortcutContext(), target, window):
            found.append(action)
    return found


def _holds(owner, where, target, window):
    """A key of the widget `owner` holds while `target` has the keyboard."""
    QtCore, _QtGui, QtWidgets = _qt()
    K = QtCore.Qt
    if not isinstance(owner, QtWidgets.QWidget) or not owner.isVisible() or not owner.isEnabled():
        return False
    if where == K.WidgetShortcut:
        return owner is target
    if where == K.WidgetWithChildrenShortcut:
        return owner is target or owner.isAncestorOf(target)
    if where == K.ApplicationShortcut:
        return True
    tab = owner  # (a key of one design's tab holds in that tab)
    while tab is not None and not tab.isWindow():
        if tab.windowType() == K.WindowType.SubWindow:
            return tab is target or tab.isAncestorOf(target)
        tab = tab.parentWidget()
    return owner.window() is window


def _action_holds(action, where, target, window):
    """It can be used, and a bar or widget that is there has it, by itself or in a menu."""
    if not action.isEnabled() or not action.isVisible():
        return False
    QtWidgets = _qt()[2]
    for owner in action.associatedObjects():
        if isinstance(owner, QtWidgets.QMenu):
            if _action_holds(owner.menuAction(), where, target, window):
                return True
        elif _holds(owner, where, target, window):
            return True
    return False
