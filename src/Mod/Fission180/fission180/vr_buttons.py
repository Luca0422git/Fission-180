# SPDX-License-Identifier: LGPL-2.1-or-later
"""The right controller's B in VR (Luca, 2026-12-14): a TAP is the Esc key; HELD while the
trigger or A clicks, the click carries Shift (vr_pointer and vr_panels add the Shift:
vr_input.shift). This layer of the VR app (contract C4, name "buttons") sends the Esc. (The VR
round 4 built B as Esc a second time, vr_keys; merged here: its step back out of VR's own panels
below, its left trigger held as Shift in vr_view and pointer.modifiers().)

A tap is B pressed and let go within Qt's double-click time (about 0.4 s) with no click in
between (vr_input.Tap): B held for a Shift-click never also sends Esc.

With one of VR's own left-hand panels open (ctx.open_panel: X, the Y palette and its pin menu,
the ≡ menu) a tap steps back out of it as the left trigger does (vr_app_core.b_press: a fanned-out
group folds back, the pin menu or a page of the ≡ menu closes first, else the panel closes) and
sends no Esc: on the desktop Esc with a menu open only closes the menu (the VR round 4's review:
B cancelled the tool running, or cleared the selection, through the menu). A Qt pop-up over the
panel (a row's right-click menu) is on top: the Esc goes to it.

Otherwise the Esc goes, just after the VR frame, where a real keyboard's Esc would go
(vr_app_core.escape_route):

- to the open pop-up menu, when one is open (it closes);
- to the field VR is typing into (the VR keyboard's or the number pad's: a dimension's box, a
  value or a name in a dialog): the field leaves, or its dialog's Esc does what it does;
- to the dialog waiting for an answer (a modal one: Esc is its Cancel), or the window in front
  when it is not the main one (Properties, the Material Browser);
- to the flat page in front (a schematic, a board, a drawing's sheet: vr_home.key_target): it ends or
  drops the tool there, as on the desktop;
- else to the 3D view: it ends a constraint tool, cancels a half-drawn line, and Fusion's "Esc
  cancels the command" (preview.EscapeCancels) cancels the open command. Not in the View
  workspace on a PC: Esc there ends VR (view_ui._escape), and a tap of B must never throw you out
  of VR (on the Quest VR stays on and Esc only leaves View, so it goes there).

And the way a real Esc arrives (send_escape): the target is asked first whether it keeps the key
for itself (Qt's ShortcutOverride: a value box, a sketch tool); if not, an Esc shortcut of its
window (or of the application) takes it; else the target gets the key press. Qt does this for a
real key only: a key event sent by code skips the shortcuts, and Fission's "Esc cancels the
command" is one.

On a PC with VR B was unused: the same rules there (the PC has a keyboard, B is one more Esc).
Never lets an exception out: one log line, VR goes on.
"""

from . import vr_app_core, vr_input, warn

ESC_TEXT = "\x1b"


def _qt():
    from .compat import QtCore, QtGui, QtWidgets

    return QtCore, QtGui, QtWidgets


def _alive(widget):
    if widget is None:
        return False
    try:
        widget.objectName()
        return True
    except RuntimeError:
        return False


def _slot(ctx, name):
    """The layer called `name` of the running VR session, or None."""
    for slot in getattr(ctx, "slots", None) or []:
        if getattr(slot, "name", None) == name:
            return getattr(slot, "layer", None)
    return None


def typed_field(ctx):
    """The widget VR types into now, or None: the VR keyboard's field (the Quest) or the number
    pad's (its key target: the field's own editor, or the 3D view for a value box over it)."""
    keyboard = _slot(ctx, "keyboard")
    try:
        if keyboard is not None and keyboard.visible() and _alive(keyboard.field):
            target = getattr(keyboard, "target", None)
            return target if _alive(target) else keyboard.field
    except Exception:
        pass
    pad = _slot(ctx, "keypad")
    try:
        if pad is not None and pad.visible() and _alive(pad.field) and _alive(pad.target):
            return pad.target
    except Exception:
        pass
    return None


def escape_target(ctx):
    """Where B's Esc goes (see the module's text; the order: vr_app_core.escape_route), or None
    (nothing to send it to)."""
    _QtCore, _QtGui, QtWidgets = _qt()
    popup = _popup()
    field = typed_field(ctx) if popup is None else None
    modal = _dialog() if popup is None and field is None else None
    route = vr_app_core.escape_route(popup is not None, field is not None, modal is not None,
                                     _in_view_workspace(), _on_the_quest())
    if route == "popup":
        return popup
    if route == "field":
        return field
    if route == "dialog":
        focus = modal.focusWidget()
        return focus if focus is not None else modal
    view = getattr(ctx, "view", None)
    if view is None:
        from . import vr_home

        return vr_home.key_target()  # (None: no page either)
    if route != "view":
        return None
    try:
        viewer = view.graphicsView()  # (where a real keyboard sends its keys in the 3D view)
    except Exception:
        return None
    return _command_panel(viewer) or viewer


def _dialog():
    """The dialog a real Esc would go to: the modal one, or the window in front when it is not the
    main one (Properties, the Material Browser: B did nothing there), or None."""
    _QtCore, _QtGui, QtWidgets = _qt()
    modal = QtWidgets.QApplication.activeModalWidget()
    if modal is not None:
        return modal
    from . import main_window

    front = QtWidgets.QApplication.activeWindow()
    return front if front is not None and front is not main_window() else None


def _command_panel(viewer):
    """The task panel of an open command whose Esc only works there: no Esc shortcut of its own
    takes the key in the 3D view (New Component), and no sketch is open (its Esc is the tool's).
    FreeCAD's panel then presses its Cancel. None: the 3D view gets the Esc."""
    try:
        from . import sketch_mode, vr_windows

        if escape_shortcut(viewer) or sketch_mode.current() is not None:
            return None
        return vr_windows.task_view(0.0)
    except Exception:
        return None


def _popup():
    """The pop-up open now (a menu, the marking menu, Select Other, a drop-down list), or None: on
    the Quest too, where Qt does not say (vr_pointer.open_popup). Never raises."""
    from . import vr_pointer

    return vr_pointer.open_popup()


def _popup_open():
    """True while a pop-up is open."""
    return _popup() is not None


def _in_view_workspace():
    """True while the View workspace shows (view_ui): Esc there leaves it and ends VR."""
    import sys

    view_ui = sys.modules.get(__package__ + ".view_ui")
    try:
        return bool(view_ui is not None and view_ui.STATE.get("on"))
    except Exception:
        return False


def _on_the_quest():
    try:
        from . import quest_mode

        return bool(quest_mode.active())
    except Exception:
        return False


def _contains(widget, child):
    """True when `child` is `widget` or inside it (across windows too)."""
    while child is not None:
        if child is widget:
            return True
        child = child.parentWidget()
    return False


def escape_shortcut(target):
    """The enabled Esc shortcuts a real Esc on `target` could set off, by Qt's rules for a
    shortcut's context (its window's, the application's, a widget's that holds the target): a
    list, empty when there is none (send_escape sets off the only one; of several, the first
    "ambiguously", as Qt does)."""
    QtCore, QtGui, _QtWidgets = _qt()
    esc = QtGui.QKeySequence(QtCore.Qt.Key_Escape)
    window = target.window()
    found = []
    for shortcut in window.findChildren(QtGui.QShortcut):
        try:
            if not shortcut.isEnabled() or not any(key == esc for key in shortcut.keys()):
                continue
            owner = shortcut.parent()
            if owner is None or not owner.isWidgetType() or not owner.isVisible():
                continue
            context = shortcut.context()
            if context == QtCore.Qt.WidgetShortcut:
                fits = owner is target
            elif context == QtCore.Qt.WidgetWithChildrenShortcut:
                fits = _contains(owner, target)
            else:  # WindowShortcut, ApplicationShortcut
                fits = owner.window() is window or context == QtCore.Qt.ApplicationShortcut
            if fits:
                found.append(shortcut)
        except RuntimeError:
            continue
    return found


def send_escape(target):
    """Esc on `target` as a real keyboard's arrives (see the module's text). Answers how it went:
    "closed" (a menu, on the Quest), "kept" (the target took the key), "shortcut" (an Esc shortcut took it), "key" (the target got
    the key press), or "gone" (the target went meanwhile)."""
    QtCore, QtGui, QtWidgets = _qt()
    if not _alive(target):
        return "gone"
    if target is _popup() and QtWidgets.QApplication.activePopupWidget() is None:
        # (the Quest: Qt does not know this menu is open, so the key went on to the main window's Esc
        # shortcut: Measure was cancelled and the menu stayed. As A does it:)
        target.close()
        return "closed"
    override = QtGui.QKeyEvent(QtCore.QEvent.ShortcutOverride, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier, ESC_TEXT)
    override.ignore()  # (as Qt sends it: accepted only by a widget that wants the key)
    QtWidgets.QApplication.sendEvent(target, override)
    how = "kept" if override.isAccepted() else "key"
    if how == "key" and _alive(target):
        shortcuts = escape_shortcut(target)
        if len(shortcuts) == 1:
            shortcuts[0].activated.emit()
            return "shortcut"
        if shortcuts:
            shortcuts[0].activatedAmbiguously.emit()
            return "shortcut"
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        if not _alive(target):
            return "gone"
        QtWidgets.QApplication.sendEvent(target, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier,
                                                                  ESC_TEXT))
    return how


class Layer:
    """The buttons layer (contract C4, name "buttons"): B tapped sends Esc."""

    name = "buttons"

    def __init__(self, ctx=None):
        self.tap = vr_input.Tap()
        self.sent = []  # (the target's class name, how it went) of every Esc sent (tests)
        self.taps = 0  # B's taps seen (tests)
        self._warned = set()

    def _warn_once(self, what, exc):
        text = "VR buttons: %s: %s" % (what, exc)  # no-tr
        if text not in self._warned:
            self._warned.add(text)
            warn(text)

    def update(self, ctx):
        try:
            frame = getattr(ctx, "frame", None)
            right = frame.hands[1] if frame is not None else None
            if self.tap.update(right, vr_input.tap_s()):
                self.taps += 1
                if self.panel_back(ctx):
                    self.sent.append(("panel", "back"))
                    return  # (one of VR's own panels was open: B stepped back out of it, no Esc)
                self.escape(ctx)
        except Exception as exc:
            self._warn_once("B", exc)

    def panel_back(self, ctx):
        """A tap of B with a left-hand panel open (ctx.open_panel: vr_view.OpenPanel, or a plain
        name) and no Qt pop-up over it: one step back out of it, as the left trigger does
        (vr_app_core.b_press). True when it stepped back (then no Esc goes out)."""
        panel = getattr(ctx, "open_panel", None)
        name = getattr(panel, "name", panel)
        if name is None:
            return False
        after, escape = vr_app_core.b_press(name, getattr(panel, "back", None), popup=_popup_open())
        if escape:
            return False
        if hasattr(panel, "name"):
            panel.name = after
        else:
            ctx.open_panel = after
        return True

    def escape(self, ctx):
        """Esc where it goes (escape_target), just after the VR frame (what it does may open or
        close a window: that runs outside the frame)."""
        target = escape_target(ctx)
        if target is None:
            self.sent.append((None, "nothing"))
            return
        from . import vr_panels

        def send():
            try:
                self.sent.append((type(target).__name__, send_escape(target)))
            except Exception as exc:
                self._warn_once("Esc", exc)

        vr_panels.call_later(send)

    def close(self):
        self.tap = vr_input.Tap()


def layer(ctx):
    """The buttons layer for the VR app (vr_view loads it by name)."""
    return Layer(ctx)
