# SPDX-License-Identifier: LGPL-2.1-or-later
"""What VR shows while Fission works, and the selection box: the pure part (vr_feedback.py draws
it). The VR gap audit of 2026-12-14, items 9 and 10 (the VR round 4):

- THE WORKING NOTE ("Saving a version of Bracket…"): VR draws on the thread that computes, so a
  long save or recompute freezes the headset's picture. Just before one, VR shows one frame with
  the note in front of your eyes (note_place): the picture that stays up explains itself. Slow
  remembers how long a design's recomputes took: only one that was slow last time gets a note
  (a frame costs a headset frame's wait, too much for every preview of a quick design).
- THE SELECTION BOX: the desktop's box (selection_ui.RubberBand) is a widget over the 3D view.
  VR draws its outline on the plane through the laser's dot, square to the laser: each corner
  where the pointer camera's ray through that corner's pixel crosses it (on_plane), so one corner
  is always on the dot and the box covers what the release will take.

What the desktop says next to the mouse (commands.tell, the sketch tool's prompt) is said by VR's
one message line, vr_messages (on the right controller; the ≡ menu's Messages page lists it): the
round 4 built a second line under the laser's dot here, dropped in the merge (merge/vr-round4).

No Qt, no FreeCAD, no Coin: unit tested in Fission180Tests/unit/test_vr_feedback_core.py.
"""

import html
import math
import re

from . import vr_math as m
from .i18n import shown

WRAP_CHARS = 36  # characters a line of the working note (about 18 degrees wide): longer ones wrap ...
MAX_LINES = 3  # ... onto at most this many lines

# The working note: NOTE_M ahead of your eyes, NOTE_DOWN_DEG under where you look, NOTE_DEG a line.
NOTE_M = 0.8
NOTE_DEG = 2.0
NOTE_DOWN_DEG = 4.0
SLOW_S = 0.5  # a recompute that took this long gets a working note the next time

UP = (0.0, 1.0, 0.0)


# -- the words ----------------------------------------------------------------------------------------
def plain(text):
    """One line of plain text from a note (rich text allowed): tags dropped, entities read, every
    run of spaces and line breaks one space."""
    if not text:
        return ""
    text = re.sub(r"<[^>]*>", " ", str(text))
    text = html.unescape(text).replace(" ", " ")
    return " ".join(text.split())


def wrap(text, width=WRAP_CHARS, lines=MAX_LINES):
    """The note as at most `lines` lines of at most `width` characters, broken between words
    (a longer word is cut); what does not fit ends the last line with "…"."""
    from .vr_messages_core import line_letters

    text = plain(shown(text))
    width = max(line_letters(text, width), 2)
    words = text.split(" ")
    out = []
    current = ""
    for word in words:
        if not word:
            continue
        while len(word) > width:
            if current:
                out.append(current)
                current = ""
            out.append(word[:width])
            word = word[width:]
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= width:
            current += " " + word
        else:
            out.append(current)
            current = word
    if current:
        out.append(current)
    if len(out) > lines:
        out = out[:lines]
        last = out[-1]
        out[-1] = (last[: width - 1].rstrip() if len(last) >= width else last) + "…"
    return out


# -- where things sit ---------------------------------------------------------------------------------
def facing(eye, point, up=UP):
    """The turn that makes a flat thing at `point` face `eye` (its +Z towards the eye), level (its
    +X horizontal)."""
    back = m.normalized(m.sub(eye, point))
    side = m.cross(up, back)
    if m.length(side) < 1e-6:  # (straight above or below: any level side will do)
        side = (1.0, 0.0, 0.0)
    side = m.normalized(side)
    return m.from_axes(side, m.cross(back, side), back)


def _span(dist, deg):
    """How long something `deg` degrees of view is at `dist` (centred on the view's line)."""
    return 2.0 * dist * math.tan(math.radians(deg) / 2.0)


def _looking_down(head, deg):
    """Where the head looks, turned `deg` degrees down (towards the head's own down)."""
    pos, turn = head
    ahead = m.forward(turn)
    up = m.qrot(turn, (0.0, 1.0, 0.0))
    a = math.radians(deg)
    return tuple(pos), m.normalized(m.sub(m.mul(ahead, math.cos(a)), m.mul(up, math.sin(a))))


def note_place(head, lines=1):
    """(centre, turn, height) of the working note: in front of your eyes, a little down, facing
    you, NOTE_DEG a line."""
    eye, direction = _looking_down(head, NOTE_DOWN_DEG)
    centre = m.add(eye, m.mul(direction, NOTE_M))
    return centre, facing(eye, centre), _span(NOTE_M, NOTE_DEG * max(int(lines), 1))


# -- the selection box ----------------------------------------------------------------------------
def on_plane(rays, point, normal):
    """Where each ray (start, direction) crosses the plane through `point` square to `normal`: the
    corners of the box, or None when a ray runs along the plane or away from it."""
    if not rays:
        return None
    out = []
    for start, direction in rays:
        across = m.dot(direction, normal)
        if abs(across) < 1e-9:
            return None
        t = m.dot(m.sub(point, start), normal) / across
        if t < 0.0:
            return None
        out.append(m.add(start, m.mul(direction, t)))
    return out


# -- which recomputes get a working note -----------------------------------------------------------
class Slow:
    """How long each design's last recompute took (took(key, seconds)); due(key): it was slow
    (SLOW_S or more), so the next one gets a working note. A design never measured is quick."""

    KEEP = 64

    def __init__(self, slow_s=SLOW_S):
        self.slow_s = float(slow_s)
        self.last = {}

    def due(self, key):
        return self.last.get(key, 0.0) >= self.slow_s

    def took(self, key, seconds):
        self.last.pop(key, None)
        self.last[key] = max(float(seconds), 0.0)
        while len(self.last) > self.KEEP:
            self.last.pop(next(iter(self.last)))
