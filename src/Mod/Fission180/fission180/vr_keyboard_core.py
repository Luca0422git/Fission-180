# SPDX-License-Identifier: LGPL-2.1-or-later
"""The pure logic of VR's text keyboard (fission180/vr_keyboard.py; the Quest-native plan's W5,
docs/fission180/quest-native/qt-on-quest.md section 11 row 8, first step): a keyboard panel for
the text fields the number pad does not serve (a name, a search, a sketch text, an API key), on
the LEFT controller like the pad and the dialogs, typing into the desktop's own field with real
key presses. Unit tested in Fission180Tests/unit/test_vr_keyboard_core.py.

    [ the field's text, the caret where it is                          ]
    [ 1 ][ 2 ][ 3 ][ 4 ][ 5 ][ 6 ][ 7 ][ 8 ][ 9 ][ 0 ][ ⌫ ]
    [ q ][ w ][ e ][ r ][ t ][ y ][ u ][ i ][ o ][ p ][ - ]
    [ a ][ s ][ d ][ f ][ g ][ h ][ j ][ k ][ l ][  Enter  ]
    [ ⇧ ][ z ][ x ][ c ][ v ][ b ][ n ][ m ][ , ][ . ][ _ ]
    [ ?123 ][Esc][ ← ][    space    ][ → ][ Next ][ Hide ]

?123 swaps the letters for a page of signs (@ # $ % & * + = ( ) / ...; abc goes back). ⇧ makes
the next letter a capital; pressed again it stays on (caps), a third time off. Enter takes the
text (in a one-line field the keyboard then steps aside until the field is clicked again; in a
text box it starts a new line), Next is Tab (the next field), Hide puts the keyboard away until
the field is clicked again, Esc is the Esc key (a value box keeps its old value, a dialog's Esc
button; the keyboard then steps aside as with Hide). A password field shows dots on the
keyboard's line, never its text.

Where it sits: in the plane of the left controller's panels (vr_panels.hand_frame), below the
controller, between the dialogs (on the left of the controller, vr_panels_core.left_stack) and
under the X panel (right of the controller, above it), and below the number pad (in the Y
palette's ring hole, right of the controller: vr_keypad_core.pad_pose): nothing of those is
covered. The pad and the keyboard are both on screen for a moment when the focus goes from a
text field to a number field or back (each stays GRACE_S after its field): place() keeps the
keyboard's top below the pad's bottom, from the two cores' own sizes.
"""

from . import vr_keypad_core
from . import vr_math as m
from .i18n import tr

BACKSPACE = "⌫"  # ⌫
SHIFT = "⇧"  # ⇧
ENTER = tr("Enter", about="a key")
NEXT = tr("Next", about="a key")
HIDE = tr("Hide", about="a key")
ESC = tr("Esc", about="a key")
SPACE = "space"
LEFT = "←"  # ←
RIGHT = "→"  # →
SYMBOLS = "?123"
LETTERS = "abc"
DEGREE = "°"  # °

LETTERS_PAGE = "letters"
SYMBOLS_PAGE = "symbols"

_DIGITS = tuple((d, 1.0) for d in "1234567890") + ((BACKSPACE, 1.0),)
_BOTTOM = ((ESC, 1.0), (LEFT, 1.0), (SPACE, 3.5), (RIGHT, 1.0), (NEXT, 1.5), (HIDE, 1.5))
# Each row: (label, width in key widths); every row is COLUMNS key widths wide.
PAGES = {
    LETTERS_PAGE: (
        _DIGITS,
        tuple((c, 1.0) for c in "qwertyuiop-"),
        tuple((c, 1.0) for c in "asdfghjkl") + ((ENTER, 2.0),),
        ((SHIFT, 1.0),) + tuple((c, 1.0) for c in "zxcvbnm,._"),
        ((SYMBOLS, 1.5),) + _BOTTOM,
    ),
    SYMBOLS_PAGE: (
        _DIGITS,
        tuple((c, 1.0) for c in "@#$%&*+=()/"),
        tuple((c, 1.0) for c in "!?:;'\"<>~") + ((ENTER, 2.0),),
        ((DEGREE, 1.0),) + tuple((c, 1.0) for c in "[]{}\\|^`,."),
        ((LETTERS, 1.5),) + _BOTTOM,
    ),
}
COLUMNS = 11

# Sizes at true size (metres): 2 cm keys (the pad's are about 2.3 cm as shown), so the whole
# keyboard is 26 x 14.5 cm, about a small tablet's.
KEY_M = 0.020
GAP_M = 0.003
MARGIN_M = 0.005
DISPLAY_M = 0.020

# -- where it goes, in the left controller's panel plane (x to the controller's right, y up the
# plane, z towards the eyes): its top-left corner KEYBOARD_LEFT right of and KEYBOARD_TOP below
# the controller, LIFT in front of the plane (the laser meets it before anything behind).
# The dialogs' right edges are at -vr_panels_core.LEFT_GAP (-0.05) and the X panel starts
# vr_panels_core.X_ABOVE (0.03) up the plane: the keyboard keeps clear of both.
# It also stays PAD_CLEARANCE below the number pad (pad_rect: the pad's own layout, scaled into
# the ring's hole as vr_keypad does), so the two never overlap: the top is
# min(KEYBOARD_TOP, the pad's bottom - PAD_CLEARANCE) wherever they would share a column.
KEYBOARD_LEFT = -0.035
KEYBOARD_TOP = -0.035
PAD_CLEARANCE = 0.006
LIFT = 0.008
NO_TURN = (0.0, 0.0, 0.0, 1.0)

# What each kind of key does when pressed (Typing.press): the action names
TEXT, KEY, DONE = "text", "key", "done"


def key_width(units, key=KEY_M, gap=GAP_M):
    """A key `units` key widths wide: the gaps it spans are part of it."""
    return units * key + (units - 1.0) * gap


def size():
    """(width, height) of the keyboard in metres."""
    width = 2 * MARGIN_M + COLUMNS * KEY_M + (COLUMNS - 1) * GAP_M
    rows = len(PAGES[LETTERS_PAGE])
    height = 2 * MARGIN_M + DISPLAY_M + GAP_M + rows * KEY_M + (rows - 1) * GAP_M
    return width, height


def layout(page=LETTERS_PAGE):
    """[(label, (x, y, w, h))] in metres from the keyboard's top-left corner, for a page."""
    keys = []
    y = MARGIN_M + DISPLAY_M + GAP_M
    for row in PAGES[page]:
        x = MARGIN_M
        for label, units in row:
            w = key_width(units)
            keys.append((label, (x, y, w, KEY_M)))
            x += w + GAP_M
        y += KEY_M + GAP_M
    return keys


def display_rect():
    """(x, y, w, h) in metres of the line that shows the field's text."""
    width, _height = size()
    return (MARGIN_M, MARGIN_M, width - 2 * MARGIN_M, DISPLAY_M)


def key_at(keys, x, y):
    """The key under the point (metres from the top-left), or None (a gap, the display)."""
    for label, (kx, ky, kw, kh) in keys:
        if kx <= x <= kx + kw and ky <= y <= ky + kh:
            return label
    return None


def pad_rect(menus_core=None):
    """The number pad's rectangle (x0, y0, x1, y1) in the panels' plane (x right, y up, metres;
    the controller at 0, 0), as vr_keypad places it: its own layout scaled to fit the Y palette's
    ring hole (vr_keypad_core.fit_scale with the ring's inner radius), its left edge PAD_GAP right
    of the controller, its middle level with it (vr_keypad_core.pad_pose)."""
    if menus_core is None:
        from . import vr_menus_core as menus_core
    ring = vr_keypad_core.ring_inner(menus_core)
    known = _PAD_RECTS.get(ring)
    if known is not None:
        return known  # (asked every frame the keyboard shows: worked out once per ring size)
    width, height, _keys = vr_keypad_core.layout()
    scale = vr_keypad_core.fit_scale(ring, width, height)
    w, h = width * scale, height * scale
    x0 = vr_keypad_core.PAD_GAP
    _PAD_RECTS[ring] = (x0, -h / 2.0, x0 + w, h / 2.0)
    return _PAD_RECTS[ring]


_PAD_RECTS = {}


def rect(width_m, height_m, left, top):
    """(x0, y0, x1, y1) of a panel whose top-left corner is at (left, top) in the plane."""
    return (left, top - height_m, left + width_m, top)


def overlap(a, b):
    """True when two rectangles (x0, y0, x1, y1) share an area (touching edges do not)."""
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def place(width_m, height_m, pad=None, left=KEYBOARD_LEFT, top=KEYBOARD_TOP, clearance=PAD_CLEARANCE):
    """(left, top) of the keyboard's top-left corner in the panels' plane: at (left, top), lowered
    to `clearance` below the number pad (pad: its rectangle, default pad_rect()) when the two
    would share a column. They are on screen together for a moment when the focus moves between
    a text field and a number field (each stays its GRACE_S): never one over the other."""
    pad = pad_rect() if pad is None else pad
    if min(left + width_m, pad[2]) > max(left, pad[0]):  # (a column in common)
        top = min(top, pad[1] - clearance)
    return left, top


def keyboard_pose(frame, width_m, height_m, left=None, top=None, lift=LIFT):
    """The keyboard's pose (its middle) in the left controller's space: in the panels' plane
    `frame` (vr_panels.hand_frame), its top-left corner at (left, top) in that plane (default:
    place(): below the controller and the number pad), `lift` in front of it. Static to the
    controller: it never turns to face the head (Luca's rule for everything on the left hand)."""
    if left is None or top is None:
        at = place(width_m, height_m)
        left = at[0] if left is None else left
        top = at[1] if top is None else top
    middle = (left + width_m / 2.0, top - height_m / 2.0, lift)
    return m.pose_mul(frame, (middle, NO_TURN))


def corners(width_m, height_m, left=None, top=None):
    """The keyboard's four corners (x, y) in the panels' plane (default: where place() puts it)."""
    if left is None or top is None:
        at = place(width_m, height_m)
        left = at[0] if left is None else left
        top = at[1] if top is None else top
    return [(left, top), (left + width_m, top), (left, top - height_m), (left + width_m, top - height_m)]


def is_letter(label):
    return len(label) == 1 and label.isalpha()


def is_char(label):
    """A key that types itself (a letter, a digit, a sign)."""
    return len(label) == 1 and label not in (BACKSPACE, SHIFT, LEFT, RIGHT)


class Typing:
    """What each key does. press(label, multiline=False) -> actions, each one of
    ("text", chars)  type these characters
    ("key", name)    a key without text: "Backspace", "Left", "Right", "Return", "Tab", "Escape"
    ("done",)        the keyboard steps aside until the field is clicked again
    The page (letters or signs) and the shift state change here too (no action)."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.page = LETTERS_PAGE
        self.shift = False  # the next letter is a capital
        self.caps = False  # every letter is a capital (⇧ pressed twice)

    def shown(self, label):
        """The label as drawn: letters in capitals while ⇧ or caps is on."""
        if is_letter(label) and self.page == LETTERS_PAGE and (self.shift or self.caps):
            return label.upper()
        return label

    def press(self, label, multiline=False):
        if label == SHIFT:
            if self.caps:
                self.caps = self.shift = False
            elif self.shift:
                self.caps, self.shift = True, False
            else:
                self.shift = True
            return []
        if label == SYMBOLS:
            self.page = SYMBOLS_PAGE
            return []
        if label == LETTERS:
            self.page = LETTERS_PAGE
            return []
        if label == SPACE:
            return [(TEXT, " ")]
        if label == BACKSPACE:
            return [(KEY, "Backspace")]
        if label == LEFT:
            return [(KEY, "Left")]
        if label == RIGHT:
            return [(KEY, "Right")]
        if label == ENTER:
            if multiline:
                return [(KEY, "Return")]
            self.shift = False
            return [(KEY, "Return"), (DONE,)]
        if label == NEXT:
            self.shift = False
            return [(KEY, "Tab")]
        if label == HIDE:
            self.shift = False
            return [(DONE,)]
        if label == ESC:
            self.shift = False
            return [(KEY, "Escape"), (DONE,)]
        if not is_char(label):
            return []
        char = self.shown(label)
        if is_letter(label):
            self.shift = False  # (one capital; caps stays)
        return [(TEXT, char)]


def mask(text, password=False):
    """What the keyboard's line may show of a field's text: dots for a password."""
    text = text or ""
    return "•" * len(text) if password else text


def current_line(text, cursor):
    """(the line of `text` the caret is on, the caret's column in it): a text box shows only
    that line on the keyboard."""
    text = text or ""
    cursor = max(0, min(int(cursor if cursor is not None else len(text)), len(text)))
    start = text.rfind("\n", 0, cursor) + 1
    end = text.find("\n", cursor)
    if end < 0:
        end = len(text)
    return text[start:end], cursor - start


def display(text, cursor=None, password=False, multiline=False, limit=60):
    """(before, after): the keyboard line's text either side of the caret (a password as dots,
    a text box's current line only), at most `limit` characters in all, kept round the caret."""
    text = text or ""
    if multiline:
        text, cursor = current_line(text, cursor)
    cursor = len(text) if cursor is None else max(0, min(int(cursor), len(text)))
    shown = mask(text, password)
    before, after = shown[:cursor], shown[cursor:]
    limit = max(int(limit), 1)
    if len(before) + len(after) > limit:
        keep_after = min(len(after), limit // 3)
        keep_before = limit - keep_after
        before = before[-keep_before:] if keep_before > 0 else ""
        after = after[:keep_after]
    return before, after


_KEY_NAMES = {
    " ": "Key_Space", "-": "Key_Minus", "_": "Key_Underscore", ".": "Key_Period", ",": "Key_Comma",
    "/": "Key_Slash", "'": "Key_Apostrophe", '"': "Key_QuoteDbl", "@": "Key_At", "#": "Key_NumberSign",
    "$": "Key_Dollar", "%": "Key_Percent", "&": "Key_Ampersand", "*": "Key_Asterisk", "+": "Key_Plus",
    "=": "Key_Equal", "(": "Key_ParenLeft", ")": "Key_ParenRight", "!": "Key_Exclam", "?": "Key_Question",
    ":": "Key_Colon", ";": "Key_Semicolon", "<": "Key_Less", ">": "Key_Greater", "~": "Key_AsciiTilde",
    "[": "Key_BracketLeft", "]": "Key_BracketRight", "{": "Key_BraceLeft", "}": "Key_BraceRight",
    "\\": "Key_Backslash", "|": "Key_Bar", "^": "Key_AsciiCircum", "`": "Key_QuoteLeft", DEGREE: "Key_degree",
}
_NAMED_KEYS = {"Backspace": "Key_Backspace", "Left": "Key_Left", "Right": "Key_Right", "Return": "Key_Return",
               "Tab": "Key_Tab", "Escape": "Key_Escape"}


def key_name(char_or_name):
    """The name of Qt's key code (QtCore.Qt.<name>) for a typed character or a key name of a
    ("key", name) action."""
    if char_or_name in _NAMED_KEYS:
        return _NAMED_KEYS[char_or_name]
    if char_or_name in _KEY_NAMES:
        return _KEY_NAMES[char_or_name]
    if len(char_or_name) == 1 and char_or_name.isalnum() and char_or_name.isascii():
        return "Key_" + char_or_name.upper()
    return "Key_unknown"


def key_text(name):
    """The text a ("key", name) press carries in Qt (what a real keyboard's press has)."""
    return {"Backspace": "\b", "Return": "\r", "Tab": "\t", "Escape": "\x1b"}.get(name, "")
