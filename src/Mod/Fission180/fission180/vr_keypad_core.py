# SPDX-License-Identifier: LGPL-2.1-or-later
"""The pure logic of VR's number pad (spec 6.4; plan Task 4).

Luca (2026-12-11): "the hard part is typing in exact numbers ... Where the text box would appear
... should have a "calculator"-like UI field that pops up. the buttons would be decently big".
While a value field has the keyboard in VR, a pad of big keys (about 3 cm) floats beside it:

    [ the field's text           ]
    [ +    −    ×    ÷ ]   (only after "ops")
    [ 7    8    9    ⌫ ]
    [ 4    5    6  unit]
    [ 1    2    3   ops]
    [ .    0    (    ) ]
    [         =        ]

Its keys type into the desktop's own field with real key presses, so the field does what it
always does with them (25, 1 in, 10+5 ...). This file only says which key is where and what a
key types (Typing.press): unit tested in Fission180Tests/unit/test_vr_keypad_core.py.

- The first key after the pad opens replaces what the field holds (as a calculator does); an
  operator or "unit" first adds to it instead.
- "unit" types mm; pressed again at once it becomes cm, m, in, ft, then mm again.
- "ops" shows (or hides) the row + − × ÷; they type + - * / (what FreeCAD's fields understand).
- "=" is Enter: the field takes the value.
"""

BACKSPACE = "⌫"  # ⌫
ROWS = (
    ("7", "8", "9", BACKSPACE),
    ("4", "5", "6", "unit"),
    ("1", "2", "3", "ops"),
    (".", "0", "(", ")"),
    ("=",),
)
OPS = ("+", "−", "×", "÷")  # + − × ÷
TYPED = {"−": "-", "×": "*", "÷": "/"}
UNITS = ("mm", "cm", "m", "in", "ft")

KEY_M = 0.03  # a key is 3 cm square at true size (spec 6.4)
GAP_M = 0.004
MARGIN_M = 0.008
DISPLAY_M = 0.026  # the line that shows the field's text
COLUMNS = 4


def layout(ops_open):
    """(width, height, [(label, (x, y, w, h))]) in metres from the pad's top-left corner. The
    pad keeps one size; the operator row's place stays empty while it is closed."""
    width = 2 * MARGIN_M + COLUMNS * KEY_M + (COLUMNS - 1) * GAP_M
    keys = []
    y = MARGIN_M + DISPLAY_M + GAP_M
    rows = [OPS] + list(ROWS)
    for index, row in enumerate(rows):
        if index > 0 or ops_open:
            if len(row) == 1:
                keys.append((row[0], (MARGIN_M, y, width - 2 * MARGIN_M, KEY_M)))
            else:
                for column, label in enumerate(row):
                    keys.append((label, (MARGIN_M + column * (KEY_M + GAP_M), y, KEY_M, KEY_M)))
        y += KEY_M + GAP_M
    height = y - GAP_M + MARGIN_M
    return width, height, keys


def display_rect():
    """(x, y, w, h) in metres of the line that shows the field's text."""
    width, _h, _k = layout(False)
    return (MARGIN_M, MARGIN_M, width - 2 * MARGIN_M, DISPLAY_M)


def key_at(keys, x, y):
    """The key under the point (metres from the top-left), or None (a gap, the display)."""
    for label, (kx, ky, kw, kh) in keys:
        if kx <= x <= kx + kw and ky <= y <= ky + kh:
            return label
    return None


class Typing:
    """What each key types. press(label) -> actions, each one of
    ("select_all",)  ("end",)  ("type", text)  ("backspace", count)  ("enter",)."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.fresh = True  # the next key replaces what the field holds
        self.unit = None  # index in UNITS of the unit "unit" typed last (while it is the last key)
        self.ops_open = False

    def press(self, label):
        if label == "ops":
            self.ops_open = not self.ops_open
            self.unit = None
            return []
        if label == "=":
            self.reset()
            return [("enter",)]
        if label == "unit":
            if self.unit is not None:
                before = UNITS[self.unit]
                self.unit = (self.unit + 1) % len(UNITS)
                return [("backspace", len(before)), ("type", UNITS[self.unit])]
            actions = [("end",)] if self.fresh else []
            self.fresh = False
            self.unit = 0
            return actions + [("type", UNITS[0])]
        self.unit = None
        if label == BACKSPACE:
            actions = [("select_all",), ("backspace", 1)] if self.fresh else [("backspace", 1)]
        elif label in OPS:
            actions = ([("end",)] if self.fresh else []) + [("type", TYPED.get(label, label))]
        elif label in "0123456789.()" and len(label) == 1:
            actions = ([("select_all",)] if self.fresh else []) + [("type", label)]
        else:
            return []
        self.fresh = False
        return actions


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
}


def key_name(char):
    """The name of Qt's key code for a typed character (QtCore.Qt.<name>)."""
    if char in _KEY_NAMES:
        return _KEY_NAMES[char]
    return "Key_" + char.upper()
