# SPDX-License-Identifier: LGPL-2.1-or-later
"""The pure logic of VR's number pad (spec 6.4; plan Task 4; round 2: W4).

Luca (2026-12-11): "the hard part is typing in exact numbers ... Where the text box would appear
... should have a "calculator"-like UI field that pops up". Round 2 (2026-12-12): it sits on the
left controller "in between the controller and the selection wheel of all the tools", the
operations are always shown, "-" works as the first key (negative numbers: "if I want to
extrude into a body"), "=" became Enter, and Next goes to the next value (Tab on the desktop):

    [ the field's text         ]
    [ (     )     ⌫     ÷      ]
    [ 7     8     9     ×      ]
    [ 4     5     6     −      ]
    [ 1     2     3     +      ]
    [ 0     .    unit  Next    ]
    [ ABC  |      Enter        ]

Its keys type into the desktop's own field with real key presses, so the field does what it
always does with them (25, 1 in, 10+5 ...). This file says which key is where, what a key types
(Typing.press) and where the pad goes (fit_scale, pad_pose): unit tested in
Fission180Tests/unit/test_vr_keypad_core.py.

- The first key after the pad opens replaces what the field holds (as a calculator does): a
  digit, the point, "−" (a negative number), "(" (a formula), a letter (a name). "+", "×", "÷" or
  "unit" first add to it instead ("× 2" doubles the value).
- Every later key first puts the field's caret back after what the pad typed: FreeCAD's sketch
  box selects its whole number again after each key while Fission is not the desktop's active
  window, and the next key then replaced it (Luca: "I can only say up to 9 millimeters"). A
  field that no longer shows exactly what the pad typed (a unit after it aside: caret_after)
  gets it typed again first.
- "unit" types mm; pressed again at once it becomes cm, m, in, ft, then mm again.
- Enter takes the value; Next is Tab: the next value (a rectangle's width after its height).

Its ABC page (Luca's swarm, 2026-12-14: the VR audit's "you can't type words"): a compact QWERTY
in the same place, for names (renaming in the browser, a parameter's name), SKETCH > Text, a
search, and a parameter's name in a formula (width / 2: the letters here, the rest on the
number page; switching pages keeps what was typed). A field that takes text opens the pad on it:

    [ the field's text                                ]
    [ q   w   e   r   t   y   u   i   o   p           ]
    [   a   s   d   f   g   h   j   k   l             ]
    [ ⇧    z   x   c   v   b   n   m    ⌫             ]
    [ 123   _   -   [    Space    ]   [  Enter  ]     ]

⇧ makes the next letter a capital; pressed again at once it locks capitals; a third time lets
go. Keyboard holds the page and Shift around Typing (what the keys type).
"""

import math
import re

from . import vr_math as m

BACKSPACE = "⌫"  # ⌫
ENTER = "Enter"
NEXT = "Next"
SHIFT = "⇧"  # ⇧
SPACE = "Space"
NUMBERS = "123"  # the pages (and the key on the ABC page that goes to the numbers)
LETTERS = "ABC"
ABC = LETTERS  # the key on the number page that goes to the letters
NUMBERS_KEY = NUMBERS
OPS = ("+", "−", "×", "÷")  # + − × ÷
# A row: its keys from the left, each a label (one key wide) or (label, keys wide); a None label
# is room left free (the ABC page's middle row sits half a key in, as on a real keyboard).
ROWS = (
    ("(", ")", BACKSPACE, "÷"),
    ("7", "8", "9", "×"),
    ("4", "5", "6", "−"),
    ("1", "2", "3", "+"),
    ("0", ".", "unit", NEXT),
    ((ABC, 1), (ENTER, 3)),
)
LETTER_ROWS = (
    tuple("qwertyuiop"),
    ((None, 0.5),) + tuple("asdfghjkl") + ((None, 0.5),),
    ((SHIFT, 1.5),) + tuple("zxcvbnm") + ((BACKSPACE, 1.5),),
    ((NUMBERS_KEY, 1.5), "_", "-", (SPACE, 4), (ENTER, 2.5)),
)
PAGES = {NUMBERS: (ROWS, 4), LETTERS: (LETTER_ROWS, 10)}  # page: (rows, keys across)
TYPED = {"−": "-", "×": "*", "÷": "/", SPACE: " "}
UNITS = ("mm", "cm", "m", "in", "ft")
CHARS = "0123456789.()"
TEXT_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_- \n")  # (the ABC page's)
ADDING_FIRST = {"+", "×", "÷"}  # a first key that adds to the field's value; any other replaces it
# what may start typing into a value box over the 3D view (Extrude's, a sketch tool's): the rest
# would be the 3D view's own keys there
VIEW_FIRST_KEYS = set("0123456789.") | {"−", ENTER, NEXT}

# The pad is laid out at true size (3 cm keys, spec 6.4) and shown scaled down to fit the hole
# of the Y palette's ring (fit_scale).
KEY_M = 0.03
GAP_M = 0.004
MARGIN_M = 0.005
DISPLAY_M = 0.022  # the line that shows the field's text

# -- where it goes: in the hole of the Y palette's ring, on the left controller --------------------
RING_INNER_FALLBACK = 0.09  # the ring's inner radius before vr_menus_core says it (RING_INNER_M)
PAD_GAP = 0.02  # from the ring's centre (at the controller) to the pad's left edge
PAD_EDGE = 0.004  # kept free inside the ring's inner edge
PAD_LIFT = 0.006  # in front of the palette's picture (the laser meets the pad first)
NO_TURN = (0.0, 0.0, 0.0, 1.0)


def layout(page=NUMBERS):
    """(width, height, [(label, (x, y, w, h))]) of a page in metres (at true size) from the pad's
    top-left corner."""
    rows, columns = PAGES.get(page, PAGES[NUMBERS])
    width = 2 * MARGIN_M + columns * KEY_M + (columns - 1) * GAP_M
    keys = []
    y = MARGIN_M + DISPLAY_M + GAP_M
    for row in rows:
        at = 0.0  # keys from the left edge
        for entry in row:
            label, span = entry if isinstance(entry, tuple) else (entry, 1)
            if label is not None:
                keys.append((label, (MARGIN_M + at * (KEY_M + GAP_M), y, span * KEY_M + (span - 1) * GAP_M, KEY_M)))
            at += span
        y += KEY_M + GAP_M
    height = y - GAP_M + MARGIN_M
    return width, height, keys


def display_rect(page=NUMBERS):
    """(x, y, w, h) in metres of the line that shows the field's text."""
    width, _h, _k = layout(page)
    return (MARGIN_M, MARGIN_M, width - 2 * MARGIN_M, DISPLAY_M)


def key_at(keys, x, y):
    """The key under the point (metres from the top-left), or None (a gap, the display)."""
    for label, (kx, ky, kw, kh) in keys:
        if kx <= x <= kx + kw and ky <= y <= ky + kh:
            return label
    return None


def ring_inner(menus_core):
    """The Y palette's ring's inner radius (vr_menus_core.RING_INNER_M), or the fallback."""
    try:
        value = float(getattr(menus_core, "RING_INNER_M"))
        return value if value > 0.0 else RING_INNER_FALLBACK
    except Exception:
        return RING_INNER_FALLBACK


def fit_scale(radius, width, height, gap=PAD_GAP, edge=PAD_EDGE):
    """The largest scale (at most 1: never bigger than true size) at which a width x height pad,
    its left edge `gap` right of the ring's centre and its middle level with it, stays inside
    the ring's inner radius less `edge`: (gap + s w)^2 + (s h / 2)^2 <= (radius - edge)^2."""
    reach = float(radius) - edge
    a = width * width + (height / 2.0) ** 2
    b = 2.0 * gap * width
    c = gap * gap - reach * reach
    if reach <= gap or a <= 0.0:
        return 0.05
    s = (-b + math.sqrt(b * b - 4.0 * a * c)) / (2.0 * a)
    return max(min(s, 1.0), 0.05)


def pad_pose(frame, width_m, gap=PAD_GAP, lift=PAD_LIFT):
    """The pad's pose in the left controller's space: in the palette's plane `frame` (its
    centre at the controller, x to the right, the picture facing +z), its left edge `gap`
    right of the centre, its middle level with it, `lift` in front of the plane. It never
    turns to face the head (Luca: "static to wherever the controller is rotated")."""
    return m.pose_mul(frame, ((gap + width_m / 2.0, 0.0, lift), NO_TURN))


class Typing:
    """What each key types. press(label, current) -> actions, each one of ("select_all",)
    ("end",) ("caret", text) ("type", chars) ("backspace", count) ("enter",) ("tab",);
    current: what the field shows now (a key that adds to the value needs it). text: the
    field's text after the pad's keys (None until a key typed).

    ("caret", text) comes before each later key: the field should start with `text` (what the
    pad typed so far) and the key goes right after it. When the field does not (the app wrote
    its own: FreeCAD's sketch box, emptied, shows the pointer's value again), `text` is put back
    first; an empty `text` selects all (the key replaces what is there)."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.fresh = True  # the next key replaces what the field holds
        self.text = None
        self.unit = None  # index in UNITS of the unit "unit" typed last (while it is the last key)

    def press(self, label, current=""):
        if label == ENTER:
            self.reset()
            return [("enter",)]
        if label == NEXT:
            self.reset()
            return [("tab",)]
        current = current or ""
        if label == "unit":
            if self.unit is not None and self.text is not None:
                before = UNITS[self.unit]
                self.unit = (self.unit + 1) % len(UNITS)
                return self._erase(len(before)) + self._add(UNITS[self.unit])
            if self.fresh:
                self.text = current
            self.fresh = False
            self.unit = 0
            return self._add(UNITS[0])
        self.unit = None
        if label == BACKSPACE:
            if self.fresh:
                self.fresh = False
                self.text = ""
                return [("select_all",), ("backspace", 1)]
            return self._erase(1)
        char = TYPED.get(label, label)
        if label not in OPS and not (len(char) == 1 and (char in CHARS or char in TEXT_CHARS)):
            return []
        if self.fresh:
            self.fresh = False
            if label not in ADDING_FIRST:
                self.text = char
                return [("select_all",), ("type", char)]
            self.text = current  # (+ × ÷ first: on the value the field holds)
        return self._add(char)

    def _add(self, chars):
        """Each character, after ("caret", what the pad typed so far): the field may have
        selected its number again, or the app put its own text in (see Typing)."""
        actions = []
        for char in chars:
            actions += [("caret", self.text), ("type", char)]
            self.text += char
        return actions

    def _erase(self, count):
        actions = []
        for _ in range(count):
            if not self.text:
                break
            actions += [("caret", self.text), ("backspace", 1)]
            self.text = self.text[:-1]
        return actions


PAGE_KEYS = (ABC, NUMBERS_KEY, SHIFT)  # keys that change the pad, not the field


class Keyboard:
    """The whole pad: its page (NUMBERS or LETTERS), Shift (0 off, 1 the next letter, 2 locked)
    and Typing. press(label, current, multiline) -> Typing's actions; a page or Shift key
    changes the pad and types nothing. Only the keys of the page shown are keys. multiline:
    the field holds lines (SKETCH > Text): Enter types a new line and the typing goes on."""

    def __init__(self):
        self.typing = Typing()
        self.page = NUMBERS
        self.shift = 0

    def start(self, page):
        """A new field: its page, Shift off, the next key replaces its value."""
        self.page = page if page in PAGES else NUMBERS
        self.shift = 0
        self.typing.reset()

    def labels(self, page=None):
        rows, _columns = PAGES[page or self.page]
        return {entry[0] if isinstance(entry, tuple) else entry for row in rows for entry in row} - {None}

    def shown(self, label):
        """The label as the key shows it now (a capital while Shift is on)."""
        if self.shift and len(label) == 1 and label.isalpha():
            return label.upper()
        return label

    def press(self, label, current="", multiline=False):
        if label not in self.labels():
            return []
        if label == ABC:
            self.page = LETTERS
            return []
        if label == NUMBERS_KEY:
            self.page = NUMBERS
            return []
        if label == SHIFT:
            self.shift = (self.shift + 1) % 3
            return []
        if label == ENTER and multiline:
            label = "\n"
        elif len(label) == 1 and label.isalpha() and self.shift:
            label = label.upper()
            if self.shift == 1:
                self.shift = 0
        return self.typing.press(label, current)


def view_allows(label, typing):
    """On the 3D view (a value box beside the shape: Extrude's, a sketch tool's) the keys go to
    the view, which takes a letter or a space as its own shortcut until a value is being typed
    (sketch_draw.Boxes): those wait until the pad typed something. A page key is always fine."""
    if label in PAGE_KEYS:
        return True
    char = TYPED.get(label, label)
    if len(char) == 1 and (char.isalpha() or char in " _"):
        return bool(typing.text)
    if typing.fresh:
        return label in VIEW_FIRST_KEYS
    return True


# A unit a field shows after its number ("12 mm", "12mm", "45 °", "3 in", "2 mm^2", "5 mm/s"):
# letters (no digits, but a power), or a degree, inch or foot sign; spaces before it.
UNIT_TAIL = re.compile(r"\s*(?:[^\W\d_]+(?:/[^\W\d_]+)?(?:\^-?\d+|[\u00b2\u00b3])?|\u00b0|\"|')\Z")


def caret_after(current, typed, unit=True):
    """Where the pad's next key goes in the field's text `current` (what it shows now): right
    after `typed` (what the pad typed so far) when the field shows exactly that, or that and a
    unit after it (a spin box's "12 mm" after 1 2); None when it shows anything else (the app
    wrote its own text: "13.27 mm" is not the pad's "1", nor is "12.00 mm" its "12"). The pad
    then types its text again first (vr_keypad._restore). unit False (a name): no unit after
    it either (letters after "Ar" are the app's own: a completion to "Arial")."""
    current = current or ""
    if not typed or not current.startswith(typed):
        return None
    rest = current[len(typed):]
    if not rest or (unit and UNIT_TAIL.match(rest)):
        return len(typed)
    return None


_KEY_NAMES = {
    ".": "Key_Period",
    ",": "Key_Comma",
    "(": "Key_ParenLeft",
    ")": "Key_ParenRight",
    "+": "Key_Plus",
    "-": "Key_Minus",
    "*": "Key_Asterisk",
    "/": "Key_Slash",
    " ": "Key_Space",
    "_": "Key_Underscore",
    "\n": "Key_Return",
}


def key_name(char):
    """The name of Qt's key code for a typed character (QtCore.Qt.<name>)."""
    if char in _KEY_NAMES:
        return _KEY_NAMES[char]
    return "Key_" + char.upper()
