# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's keys: what the desktop's keyboard does that a VR controller does instead (the audit of
2026-12-14, items 4 and 7).

- B on the right controller (vr_input.ESCAPE) is Esc: a constraint tool waiting for more picks
  stops, a half-placed rectangle is cancelled, a value box closes, Select Other or a menu closes,
  a tool's dialog is cancelled. Esc goes where the desktop's keyboard sends it
  (vr_app_core.escape_route): an open pop-up, else a modal dialog, else the value box that has the
  keyboard in Fission's window, else the 3D view; and the way the keyboard sends it: the widget is
  asked first whether it keeps Esc (Qt's ShortcutOverride: a value box does), else an Esc shortcut
  of the window takes it (preview.EscapeCancels: "Esc cancels the command in progress, wherever the
  mouse is"), else the key goes to the widget and on up to its parents (the sketch's keys, the
  selection's). This works whether or not Fission is the desktop's active window (in VR it often
  is not: Qt's own shortcut map would then ignore Esc). In the View workspace B does nothing: Esc
  there leaves View and ends VR. Handed over just after the VR frame, like the number pad's keys.
  With one of VR's own left-hand panels open (ctx.open_panel: X, the Y palette and its pin menu,
  the ≡ menu) B steps back out of it as the left trigger does (OpenPanel.back: a fanned-out group
  folds back, the pin menu or a page of the ≡ menu closes first, else the panel closes) and sends
  no Esc (vr_app_core.b_press): on the desktop Esc with a menu open only closes the menu (the
  review of round 4: B cancelled the tool running, or cleared the selection, through the menu).
  A Qt pop-up over the panel (a row's right-click menu) is on top: Esc closes it first.
- The LEFT trigger held while no left-hand panel is open (ctx.shift: vr_app_core.shift_held,
  worked out by vr_view before the panel buttons) is Shift: the VR pointer's events carry it
  (pointer.modifiers()), so the right trigger's clicks on the design add to the selection
  (selection_core.click_plan, sketch_select_core.click_plan). The status display on the right
  controller shows "+" meanwhile (vr_room). VR ending lets it go.

Layer is the VR app's layer (contract C4, name "keys"); it runs before the pointer's, so a click
in the frame Shift went down already carries it. It never lets an exception out: one log line, VR
goes on.
"""

from . import pointer as shared
from . import vr_app_core, vr_input
from . import log, warn


# -- Esc, as the keyboard delivers it -----------------------------------------------------------------
def _view_widget(view):
    """The 3D view's drawing widget (where its mouse and keys go), or None."""
    try:
        return view.graphicsView().viewport() if view is not None else None
    except Exception:
        return None


def _main_window():
    try:
        import FreeCADGui as Gui

        return Gui.getMainWindow()
    except Exception:
        return None


def _in_view_workspace():
    try:
        from . import view_ui

        return bool(view_ui.active())
    except Exception:
        return False


def typing(widget):
    """True when `widget` is a value box that takes typing (a one-line field or a spin box, not
    read-only, shown). The Python console and the report view (several lines) are not: Esc meant
    for the design must not go there because the desktop's keyboard was last used in them."""
    from .compat import QtWidgets

    if widget is None:
        return False
    try:
        if not widget.isVisible():
            return False
        if isinstance(widget, (QtWidgets.QLineEdit, QtWidgets.QAbstractSpinBox)):
            return not widget.isReadOnly()
    except RuntimeError:
        return False
    return False


def escape_shortcuts(window, focus):
    """The Esc shortcuts of `window` (QShortcut) that the keyboard's Esc would set off now: enabled,
    their widget shown and enabled, in their context (a widget's own: it has the keyboard)."""
    from .compat import QtCore, QtGui, QtWidgets

    if window is None:
        return []
    want = QtGui.QKeySequence(QtCore.Qt.Key_Escape)
    found = []
    for shortcut in window.findChildren(QtGui.QShortcut):
        try:
            if not shortcut.isEnabled() or not any(key == want for key in shortcut.keys()):
                continue
            owner = shortcut.parent()
            if not isinstance(owner, QtWidgets.QWidget) or not owner.isVisible() or not owner.isEnabled():
                continue
            context = shortcut.context()
            if context == QtCore.Qt.WidgetShortcut and owner is not focus:
                continue
            if context == QtCore.Qt.WidgetWithChildrenShortcut and not (
                focus is not None and (focus is owner or owner.isAncestorOf(focus))
            ):
                continue
            found.append(shortcut)
        except RuntimeError:
            continue  # (gone meanwhile)
    return found


def deliver_escape(target, window, focus=None):
    """Esc to `target` (a widget of `window`) as Qt delivers the keyboard's: ShortcutOverride first
    (the widget, or a filter on its way up, keeps the key by accepting it), else the window's Esc
    shortcut (one: it fires; more than one: ambiguous, nothing fires, as in Qt), else KeyPress and
    KeyRelease to the widget, passed on up to its parents while nobody takes them. Answers what
    took it: "key", "shortcut" or "ambiguous"."""
    from .compat import QtCore, QtGui, QtWidgets

    send = QtWidgets.QApplication.sendEvent
    override = QtGui.QKeyEvent(QtCore.QEvent.ShortcutOverride, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier)
    override.ignore()  # (Qt's starts ignored: accepting it keeps the key from the shortcuts)
    send(target, override)
    if not override.isAccepted():
        shortcuts = escape_shortcuts(window, focus if focus is not None else target)
        if len(shortcuts) == 1:
            shortcuts[0].activated.emit()
            return "shortcut"
        if len(shortcuts) > 1:
            for shortcut in shortcuts:
                shortcut.activatedAmbiguously.emit()
            log("VR: Esc (B) is claimed by %d shortcuts: none of them runs (as on the desktop)" % len(shortcuts))
            return "ambiguous"
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        send(target, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
    return "key"


def press_escape(view):
    """B: Esc where the desktop's keyboard would send it (vr_app_core.escape_route) for the 3D view
    `view`. Answers the route taken ("popup", "dialog", "field", "view") or None (nothing sent: the
    View workspace, no window)."""
    from .compat import QtWidgets

    app = QtWidgets.QApplication.instance()
    if app is None:
        return None
    popup = app.activePopupWidget()
    modal = app.activeModalWidget()
    gl = _view_widget(view)
    window = gl.window() if gl is not None else _main_window()
    focus = window.focusWidget() if window is not None else None
    route = vr_app_core.escape_route(popup is not None, modal is not None, _in_view_workspace(), typing(focus))
    if route == "popup":
        target, window, focus = popup.focusWidget() or popup, popup, None
    elif route == "dialog":
        target, window, focus = modal.focusWidget() or modal, modal, modal.focusWidget()
    elif route == "field":
        target = focus
    elif route == "view":
        target = gl
    else:
        return None
    if target is None:
        return None
    deliver_escape(target, window, focus)
    return route


def popup_open():
    """True while a Qt pop-up is open (a menu, the marking menu, Select Other, a drop-down list)."""
    try:
        from .compat import QtWidgets

        app = QtWidgets.QApplication.instance()
        return app is not None and app.activePopupWidget() is not None
    except Exception:
        return False


def _later(fn):
    """fn() from the event loop just after this VR frame (a key's handler may open a window with
    an event loop of its own; VR keeps drawing meanwhile)."""
    from .compat import QtCore

    QtCore.QTimer.singleShot(0, fn)


# -- the VR app's layer ------------------------------------------------------------------------------
class Layer:
    """The VR app's keys layer (contract C4): B is Esc, ctx.shift is Shift."""

    name = "keys"

    def __init__(self, escape=None, later=None, popup=None):
        self._escape = escape or press_escape  # (view) -> Esc pressed for that 3D view
        self._later = later or _later  # (fn) -> fn run just after the VR frame
        self._popup = popup or popup_open  # () -> a Qt pop-up is open
        self._error = None

    def _warn(self, text):
        if text != self._error:  # once, not once a frame
            self._error = text
            warn(text)

    def update(self, ctx):
        try:
            shared.set_vr_shift(bool(getattr(ctx, "shift", False)))
        except Exception as exc:
            self._warn("VR keys: Shift: %s" % exc)
        try:
            frame = getattr(ctx, "frame", None)
            right = frame.hands[1] if frame is not None else None
            if right is not None and right.source == "controller" and right.pressed(vr_input.ESCAPE):
                if self._panel_back(ctx):
                    return  # (a VR panel was open: B stepped back out of it, no Esc)
                view = getattr(ctx, "view", None)
                self._later(lambda: self._escape_now(view))
        except Exception as exc:
            self._warn("VR keys: B: %s" % exc)

    def _panel_back(self, ctx):
        """B with a left-hand panel open (ctx.open_panel: vr_view.OpenPanel, or a plain name) and
        no Qt pop-up over it: one step back out of it, as the left trigger does
        (vr_app_core.b_press). True when it stepped back (then no Esc goes out)."""
        panel = getattr(ctx, "open_panel", None)
        name = getattr(panel, "name", panel)
        if name is None:
            return False
        after, escape = vr_app_core.b_press(name, getattr(panel, "back", None), popup=bool(self._popup()))
        if escape:
            return False
        if hasattr(panel, "name"):
            panel.name = after
        else:
            ctx.open_panel = after
        return True

    def _escape_now(self, view):
        try:
            self._escape(view)
        except Exception as exc:
            self._warn("VR keys: Esc (B): %s" % exc)

    def close(self):
        """VR ends: Shift is let go."""
        try:
            shared.set_vr_shift(False)
        except Exception as exc:
            warn("VR keys: closing: %s" % exc)


def layer(ctx):
    """The keys' layer, for vr_view (it loads every VR module by its layer(ctx), contract C4)."""
    return Layer()
