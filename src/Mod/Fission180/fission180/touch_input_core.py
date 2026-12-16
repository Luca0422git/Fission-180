# SPDX-License-Identifier: LGPL-2.1-or-later
"""Touch on a phone or tablet (flat mode: the Android app with no VR runtime), the part without
Qt or FreeCAD (unit tested: Fission180Tests/unit/test_touch_input_core.py). touch_input.py puts
it to work.

What the fingers do in the 3D view (touch_core.Tracker reads them; these are its limits for a
small, sharp screen, in millimetres of the glass rather than pixels):

  tap                         a click: selects what is under the finger
  one finger dragged          orbits the view; one that starts on a drag handle (Extrude's
                              arrow, a ball, the angle disc) drags the handle instead
  two fingers dragged         pans
  two fingers pinched/spread  zooms about the point between them
  double tap on empty space   fits the design in the view (Fusion's double click of the
                              middle button); on the model it is a double click
  finger held still ~0.5 s    a right click (the marking menu)

Panels and lists (the browser, the timeline, a command's panel, Change Parameters) scroll
under a finger (Qt's QScroller); a tap there still clicks. The pick radius gets bigger so a
finger can hit an edge or a point.

Sizes: Qt's positions are in logical pixels. A screen's physical dots per inch over its device
pixel ratio gives logical pixels per inch (a 420 dpi phone at ratio 2.625: 160, about 6.3 per
mm). FreeCAD's pick radius is in the view's own (device) pixels.
"""

import time

MM_PER_INCH = 25.4
FALLBACK_DPI = 160.0  # a screen that does not say (Android's baseline: 1 dp = 1 px)
DPI_RANGE = (72.0, 1000.0)  # anything outside is a screen that reported nonsense

# How far a finger may wander and still be a tap: Android's own touch slop is 8 dp (about
# 1.3 mm); a little more, so a tap meant to select never turns the view.
DRAG_MM = 1.6
DOUBLE_TAP_MM = 6.0  # a finger's second tap lands less precisely than a mouse's
PINCH_MM = 4.0  # a pinch starts when the fingers' distance changes by this much
JITTER_MM = 1.0  # ... and from then on ignores wobble this small
PICK_MM = 2.0  # FreeCAD's pick radius on a touch screen (a mouse's 5 px is about 1.3 mm)
PICK_RANGE = (5.0, 60.0)  # device pixels: never smaller than FreeCAD's default

LONG_PRESS_S = 0.5  # held still this long: a right click
DOUBLE_TAP_S = 0.4  # the second tap of a double tap comes within this
TWO_TAP_S = 0.3  # two fingers down and up within this: a right click

# The PC's pixel limits (touch_core), the least a phone gets (a coarse screen keeps them).
PC_DRAG_PX = 8.0
PC_PINCH_PX = 24.0
PC_JITTER_PX = 6.0

# Scroll areas that never get finger scrolling: the 3D view (a QGraphicsView: fingers orbit
# it), the area the 3D views sit in, a table's or tree's header (a finger there resizes a
# column) and text that is typed into (a finger there selects).
NEVER_SCROLLED = ("QGraphicsView", "QMdiArea", "QHeaderView")
TEXT_EDITORS = ("QPlainTextEdit", "QTextEdit")
ITEM_VIEWS = ("QAbstractItemView",)


class Clock:
    """The time the gestures are measured by: the real clock, or one a test drives."""

    def __init__(self, source=time.monotonic):
        self.source = source
        self.driven = None

    def now(self):
        if self.driven is not None:
            return self.driven
        return self.source()

    def drive(self, t=0.0):
        """From now on the time is `t` until advanced (tests)."""
        self.driven = float(t)

    def advance(self, seconds):
        if self.driven is None:
            self.driven = self.source()
        self.driven += float(seconds)
        return self.driven

    def release(self):
        """Back to the real clock."""
        self.driven = None


def screen_dpi(physical_dpi):
    """A screen's physical dots per inch, or FALLBACK_DPI when it reported nonsense."""
    try:
        dpi = float(physical_dpi)
    except (TypeError, ValueError):
        return FALLBACK_DPI
    if dpi != dpi or not DPI_RANGE[0] <= dpi <= DPI_RANGE[1]:  # (dpi != dpi: not a number)
        return FALLBACK_DPI
    return dpi


def _ratio(device_pixel_ratio):
    try:
        ratio = float(device_pixel_ratio)
    except (TypeError, ValueError):
        return 1.0
    return ratio if 0.5 <= ratio <= 8.0 else 1.0


def px_per_mm(physical_dpi, device_pixel_ratio=1.0):
    """Logical pixels (Qt's positions) per millimetre of the screen."""
    return screen_dpi(physical_dpi) / _ratio(device_pixel_ratio) / MM_PER_INCH


def mm_to_px(mm, physical_dpi, device_pixel_ratio=1.0):
    return float(mm) * px_per_mm(physical_dpi, device_pixel_ratio)


def limits(physical_dpi, device_pixel_ratio=1.0):
    """touch_core.Tracker's limits for this screen (never below the PC's)."""
    def px(mm, least):
        return max(least, mm_to_px(mm, physical_dpi, device_pixel_ratio))

    return {
        "drag_px": px(DRAG_MM, PC_DRAG_PX),
        "double_tap_px": px(DOUBLE_TAP_MM, PC_DRAG_PX),
        "pinch_px": px(PINCH_MM, PC_PINCH_PX),
        "jitter_px": px(JITTER_MM, PC_JITTER_PX),
        "long_press_s": LONG_PRESS_S,
        "double_tap_s": DOUBLE_TAP_S,
        "two_tap_s": TWO_TAP_S,
    }


def pick_radius(physical_dpi, mm=PICK_MM):
    """FreeCAD's PickRadius (the view's device pixels) for `mm` on this screen."""
    radius = float(mm) * screen_dpi(physical_dpi) / MM_PER_INCH
    return round(min(PICK_RANGE[1], max(PICK_RANGE[0], radius)), 1)


def coin_position(x, y, height, device_pixel_ratio=1.0):
    """A point of the 3D view's drawing area (logical pixels from the top left, Qt's) as
    FreeCAD's view callbacks and getObjectInfo give it (device pixels from the bottom left)."""
    ratio = _ratio(device_pixel_ratio)
    return (float(x) * ratio, (float(height) - float(y)) * ratio)


def one_finger_is_mouse(in_sketch, on_handle):
    """Whether one finger works like the mouse in this touch: in a sketch (drawing must not
    turn the view) or when it landed on a drag handle (the drag moves the handle). Otherwise a
    one-finger drag orbits, also while a command's panel is open."""
    return bool(in_sketch or on_handle)


def double_tap(on_model):
    """What a double tap does: "fit" on empty space, else "double_click" (as a mouse's)."""
    return "double_click" if on_model else "fit"


def wants_scroller(classes, editable=False):
    """Whether a scroll area (`classes`: its class and base classes' names, Qt's) scrolls
    under a finger. `editable`: a text editor that is typed into."""
    names = set(classes or ())
    if names & set(NEVER_SCROLLED):
        return False
    if names & set(TEXT_EDITORS) and editable:
        return False
    return "QAbstractScrollArea" in names


def is_item_view(classes):
    """Lists, trees and tables: they scroll by whole rows unless told to scroll by pixels
    (a finger needs pixels: the list follows it)."""
    return bool(set(classes or ()) & set(ITEM_VIEWS))
