# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where the mouse pointer is, and which of its buttons are held: the one place Fission's own
code asks (the VR port's contract C6, design section 8b).

On the desktop these are simply Qt's answers (QCursor.pos(), QApplication.mouseButtons()).
In VR the right controller's laser is a second mouse: vr_pointer sends the 3D view mouse
events at a spot of the view while the view's camera looks down the laser. While such an
event is being handled, global_pos() answers that spot (so a tool that asks "where is the
mouse?" gets the same answer as the event it is handling), and while the VR trigger or B is
held, buttons() includes that button (so a drag is not taken for a lost release).

Fission's code asks global_pos() instead of QCursor.pos() and buttons() instead of
QApplication.mouseButtons(); with VR off nothing changes. modifiers() is
QApplication.keyboardModifiers() plus Shift while VR's left trigger is held as Shift (vr_view:
the VR pointer's events carry it, so a click adds to the selection as with Shift held). Qt is imported only when asked, so
this module loads without Qt (the VR layer's unit tests).

A tool that keeps an event's position and looks under it LATER (after the event, from a timer:
Extrude's arrow snapping to the face under the mouse, Select Other's long press) keeps spot()
with it and looks inside looking_as(spot): for a VR event that puts the view's camera the event
was seen with back for the look; for the real mouse it does nothing. A tool that also needs
"where the mouse is" later (the Line tool's chain clicking the last line's end, then putting
the mouse back where the hand is) keeps seen() and works inside as_seen(seen).

A drag handle that looks at the mouse on its own timer (Coin's arrows: lit under the mouse,
grabbed at the size the zoom gives them) asks recent(view): the VR pointer's last event in that
view while the laser is on it, or None (VR off, the laser elsewhere: the desktop mouse), and
works inside as_seen(recent(view)). In VR a handle is drawn at the headset's size, not the
pointer camera's: pixel_mm(view, point) says how big one of its pixels is there
(handle_look.mm_per_px asks it; vr_scene answers).
"""

import contextlib

_STATE = {
    "pos": None,  # global QPoint of the VR pointer event being handled now, or None
    "spot": None,  # for that event: a function() -> context manager that shows its camera again
    "buttons": None,  # Qt mouse buttons the VR pointer holds down, or None
    "recent": None,  # (view, seen()) of the VR pointer's last event while it is in a view, or None
    "pixel": None,  # VR: function(view, point) -> mm one handle pixel covers there as VR draws it
    "flat": None,  # VR: function(view, point, pixels, lo_m, hi_m) -> mm (set_flat_side)
    "axes": None,  # VR: function(view, point) -> (right, up) as the headset sees them (set_axes)
    "grid": None,  # VR: the spacing (mm) of the open sketch's adaptive grid as VR draws it (vr_grid)
    "last": None,  # as "recent", kept while the laser is on a panel (last_spot)
    "shift": False,  # VR: the left trigger held as Shift (vr_view, vr_app_core.shift_held)
}


def global_pos():
    """The pointer's global position (QPoint): during a VR pointer event the spot it was sent
    to, otherwise the real mouse (QCursor.pos())."""
    pos = _STATE["pos"]
    from .compat import QtCore, QtGui

    if pos is not None:
        return QtCore.QPoint(pos)
    return QtGui.QCursor.pos()


@contextlib.contextmanager
def at(global_point, spot=None):
    """While this block runs, global_pos() answers global_point (a QPoint) and spot() answers
    spot (a function() -> context manager that puts the event's camera back): vr_pointer wraps
    every event it sends with it. Nested blocks restore the outer ones."""
    from .compat import QtCore

    before = _STATE["pos"], _STATE["spot"]
    _STATE["pos"] = QtCore.QPoint(global_point)
    _STATE["spot"] = spot
    try:
        yield
    finally:
        _STATE["pos"], _STATE["spot"] = before


def spot():
    """What the position of the event being handled was seen with: None for the real mouse;
    during a VR pointer event, something looking_as() can show again later."""
    return _STATE["spot"]


@contextlib.contextmanager
def looking_as(seen):
    """While this block runs, the 3D view looks as it did for the event `seen` was taken in
    (spot()): a VR pointer event's camera is put back for the block, and taken away again after
    it, whatever the block raises. For the real mouse (None) nothing changes."""
    if seen is None:
        yield
        return
    with seen():
        yield


def seen():
    """What a tool keeps of the event it is handling to act on it later as the pointer saw it:
    None for the real mouse; during a VR pointer event, its (global position, spot())."""
    if _STATE["pos"] is None:
        return None
    from .compat import QtCore

    return (QtCore.QPoint(_STATE["pos"]), _STATE["spot"])


@contextlib.contextmanager
def as_seen(event_seen):
    """While this block runs, it is as when the event `event_seen` (seen()) was handled:
    global_pos() answers its position and the 3D view looks as it did (looking_as). For the
    real mouse (None) nothing changes."""
    if event_seen is None:
        yield
        return
    pos, spot_ = event_seen
    with at(pos, spot_):
        with looking_as(spot_):
            yield


def note_recent(view, event_seen):
    """vr_pointer: the VR pointer's last event in `view` (seen() of it), or None when the
    laser left the view or VR ended."""
    _STATE["recent"] = (view, event_seen) if event_seen is not None else None
    if event_seen is not None:
        _STATE["last"] = _STATE["recent"]


def last_spot():
    """spot() of the VR pointer's last event in a 3D view, also once the laser went on to a panel (the number
    pad: vr_keypad); None: none since VR began, or VR is off."""
    last = _STATE["last"]
    return last[1][1] if last is not None else None


def forget_last():
    """VR ends, or the view it was in is gone (vr_pointer)."""
    _STATE["last"] = None


def recent(view):
    """The VR pointer's last event in the 3D view `view` (as seen() gave it) while the laser
    is on that view; None otherwise (VR off, the laser on a panel or another view)."""
    last = _STATE["recent"]
    if last is None or view is None:
        return None
    other, event_seen = last
    try:
        same = other is view or bool(other == view)
    except Exception:
        same = False
    return event_seen if same else None


def in_event():
    """True while a VR pointer event is being handled."""
    return _STATE["pos"] is not None


def set_pixel_size(fn):
    """vr_scene: fn(view, point) -> the millimetres one handle pixel covers at the 3D point as VR
    draws handles (None: not known), or None when VR is off."""
    _STATE["pixel"] = fn


def pixel_mm(view, point):
    """While a VR pointer event is handled (and inside as_seen of one): the millimetres one handle
    pixel covers at `point` of `view` as VR draws handles there (a handle is grabbed where it is
    drawn, not at the pointer camera's pixel); None otherwise (the view's own camera says: the
    desktop, a pointer without VR)."""
    fn = _STATE["pixel"]
    if fn is None or _STATE["pos"] is None:
        return None
    try:
        value = fn(view, point)
    except Exception:
        return None
    return value if value else None


def drawn_pixel_mm(view, point):
    """The millimetres one handle pixel covers at `point` while the headset shows `view`, in a
    pointer event or not: for what is drawn at a size worked out in millimetres (the hidden
    desktop camera's zoom says nothing in VR). None on the desktop."""
    return _asked("pixel", view, point)


def set_flat_side(fn):
    """vr_scene: fn(view, point, pixels, lo_m, hi_m) (vr_scene_core.flat_side), None: VR is off."""
    _STATE["flat"] = fn


def drawn_side(view, point, pixels, lo_m, hi_m):
    """The side (mm) of something flat `pixels` handle pixels across at `point` in the headset,
    between lo_m and hi_m metres of the room. None on the desktop."""
    return _asked("flat", view, point, pixels, lo_m, hi_m)


def set_axes(fn):
    """vr_scene: fn(view, point) (vr_scene_core.seen_axes, in the design), None: VR is off."""
    _STATE["axes"] = fn


def drawn_axes(view, point):
    """(right, up) as unit vectors (x, y, z) of the design, as whoever wears the headset sees
    `point`: for what stands beside a point on the screen. None on the desktop."""
    return _asked("axes", view, point)


def _asked(name, *args):
    fn = _STATE.get(name)
    if fn is None:
        return None
    try:
        return fn(*args) or None
    except Exception:
        return None


def open_popup():
    """The pop-up window open now (a menu, the marking menu, a drop-down list), or None: Qt's
    activePopupWidget(), which on the Quest never says (vr_pointer.open_popup)."""
    from .compat import QtWidgets

    popup = QtWidgets.QApplication.activePopupWidget()
    if popup is not None:
        return popup
    from . import quest_mode

    if not quest_mode.active():
        return None
    from . import vr_pointer

    return vr_pointer.open_popup()


def set_grid_step(step):
    """vr_grid: the spacing (mm) of the open sketch's adaptive grid as VR draws it, or None."""
    _STATE["grid"] = step


def grid_step():
    """The spacing (mm) of the open sketch's adaptive grid while VR draws it, else None (FreeCAD's
    own, worked out from the 3D view's camera)."""
    return _STATE["grid"]


def buttons():
    """The mouse buttons held: Qt's (QApplication.mouseButtons()) and the VR pointer's."""
    from .compat import QtWidgets

    held = QtWidgets.QApplication.mouseButtons()
    extra = _STATE["buttons"]
    if extra is not None:
        held = held | extra
    return held


def set_held(qt_buttons):
    """vr_pointer: the buttons the VR pointer holds now (Qt flags, or None for none)."""
    _STATE["buttons"] = qt_buttons


def vr_held():
    """True while the VR pointer holds a mouse button down."""
    return _STATE["buttons"] is not None


def drags_work():
    """False while VR's laser is a mouse of the windows (on the Quest always; on a PC while VR
    runs): a Qt drag (QDrag) runs an event loop of its own that a real mouse ends, and the place
    to drop on (the 3D view) is not under the laser. Lists that drag things (Appearance's looks,
    Material's library) then only click. Loads no VR module; never raises."""
    import sys

    try:
        quest = sys.modules.get(__package__ + ".quest_mode")
        if quest is not None and quest.active():
            return False
        vr_view = sys.modules.get(__package__ + ".vr_view")
        return not (vr_view is not None and vr_view.running())
    except Exception:
        return True


def drags_follow_vr(view):
    """Before a press on an item view that drags (Appearance's looks, Material's library):
    dragging on as the desktop has it, off while drags_work() says no. Clicking is not touched.
    Never raises."""
    try:
        wanted = drags_work()
        if view.dragEnabled() != wanted:
            view.setDragEnabled(wanted)
    except Exception:
        pass


def modifiers():
    """The keyboard modifiers held: Qt's (QApplication.keyboardModifiers()), and Shift while VR's
    left trigger is held as Shift (vr_view sets it each frame:
    vr_app_core.shift_held). B held as Shift goes into the VR events themselves (vr_pointer,
    vr_panels)."""
    from .compat import QtCore, QtWidgets

    held = QtWidgets.QApplication.keyboardModifiers()
    if _STATE["shift"]:
        held = held | QtCore.Qt.ShiftModifier
    return held


@contextlib.contextmanager
def keys_let_go():
    """Round key events sent by code: Qt takes the Ctrl or Shift of the last key press it handled
    for held (keyboardModifiers()). The desk's next mouse move puts that right; VR's events carry
    what Qt says is held, so a Ctrl + Enter sent for a typed rectangle stayed down: no snap, no
    guide and no grid for whatever was drawn next. After the block, what was held before it."""
    from .compat import QtWidgets

    before = QtWidgets.QApplication.keyboardModifiers()
    try:
        yield
    finally:
        hold_only(before)


def hold_only(modifiers):
    """Qt takes exactly these keyboard modifiers for held: a press of no key, with them, for a
    widget made for it (only a key press tells Qt, never a release)."""
    from .compat import QtCore, QtGui, QtWidgets

    if QtWidgets.QApplication.keyboardModifiers() != modifiers:
        nobody = QtWidgets.QWidget()
        QtWidgets.QApplication.sendEvent(
            nobody, QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_unknown, modifiers))


def set_vr_shift(on):
    """vr_view: VR's left trigger is held as Shift (True) or not (False; VR ended)."""
    _STATE["shift"] = bool(on)


def vr_shift():
    """True while VR's left trigger is held as Shift."""
    return bool(_STATE["shift"])
