# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the desktop says next to the mouse, said in VR too: the pure part (vr_feedback.py draws it).
The VR gap audit of 2026-12-14, items 3, 9 and 10:

- THE MESSAGE LINE. On the desktop Fission says why something did not happen next to the mouse:
  commands.tell (a tooltip), other tooltips (the timeline's "can't move the marker there"), and the
  sketch tool's prompt beside the pointer (sketch_draw.Hint, a refusal in orange). VR skips
  tooltip windows and draws no widget that sits over the 3D view, so in the headset the tool just
  seemed to do nothing. MessageLine keeps the one message VR shows: a new one replaces the old,
  it shows SHOW_S seconds of the VR frame's time (a clock the tests drive), then fades out in
  FADE_S. A tooltip is said once when it appears (one that stays up on the desktop is not said
  again); the tool's prompt only when it changes (the tool says it again on every move).
- WHERE IT SITS: just under the laser's dot, facing you, level, LINE_DEG of your view a line
  however far the dot is. Not on the right controller's status display: that faces you only when
  you turn your hand to read it, and a reason has to be where your eyes already are when the
  click did nothing: on the dot you clicked with. With no laser (the right controller not seen),
  ahead of you and a little down.
- THE WORKING NOTE ("Saving a version of Bracket…"): VR draws on the thread that computes, so a
  long save or recompute freezes the headset's picture. Just before one, VR shows one frame with
  the note in front of your eyes (note_place): the picture that stays up explains itself. Slow
  remembers how long a design's recomputes took: only one that was slow last time gets a note
  (a frame costs a headset frame's wait, too much for every preview of a quick design).
- THE SELECTION BOX: the desktop's box (selection_ui.RubberBand) is a widget over the 3D view.
  VR draws its outline on the plane through the laser's dot, square to the laser: each corner
  where the pointer camera's ray through that corner's pixel crosses it (on_plane), so one corner
  is always on the dot and the box covers what the release will take.

No Qt, no FreeCAD, no Coin: unit tested in Fission180Tests/unit/test_vr_feedback_core.py.
"""

import html
import math
import re

from . import vr_math as m

SHOW_S = 4.0  # a message stays this long (seconds of the VR frame's time) ...
FADE_S = 0.6  # ... then fades out in this long
KINDS = ("note", "prompt", "refusal")  # a tooltip / the sketch tool's prompt / a refusal (orange)

# The line's size and place: a line of text (with its backing) is LINE_DEG of your view high; its
# top edge BELOW_DEG under the laser's dot; drawn PULL of the way from your eyes to the dot (in
# front of the panel or the face the dot is on).
LINE_DEG = 1.4
BELOW_DEG = 1.0
PULL = 0.9
WRAP_CHARS = 36  # characters a line (about 18 degrees wide): longer messages wrap ...
MAX_LINES = 3  # ... onto at most this many lines
NO_LASER_M = 1.0  # no laser: the line is under a point this far ahead of you ...
NO_LASER_DOWN_DEG = 10.0  # ... this far under where you look

# The working note: NOTE_M ahead of your eyes, NOTE_DOWN_DEG under where you look, NOTE_DEG a line.
NOTE_M = 0.8
NOTE_DEG = 2.0
NOTE_DOWN_DEG = 4.0
SLOW_S = 0.5  # a recompute that took this long gets a working note the next time

UP = (0.0, 1.0, 0.0)


# -- the words ----------------------------------------------------------------------------------------
def plain(text):
    """One line of plain text from a message (a tooltip may be rich text): tags dropped, entities
    read, every run of spaces and line breaks one space."""
    if not text:
        return ""
    text = re.sub(r"<[^>]*>", " ", str(text))
    text = html.unescape(text).replace(" ", " ")
    return " ".join(text.split())


def wrap(text, width=WRAP_CHARS, lines=MAX_LINES):
    """The message as at most `lines` lines of at most `width` characters, broken between words
    (a longer word is cut); what does not fit ends the last line with "…"."""
    words = plain(text).split(" ")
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


# -- the message line -------------------------------------------------------------------------------
class MessageLine:
    """The one message VR shows (see the module's text). say / prompt / tooltip give it a message;
    shown(now) says what to draw at the VR frame's time `now`: (text, kind, alpha) or None."""

    def __init__(self, show_s=SHOW_S, fade_s=FADE_S):
        self.show_s = float(show_s)
        self.fade_s = float(fade_s)
        self.text = None
        self.kind = None
        self.since = None  # the frame time it was first shown (None: not yet)
        self.from_prompt = False  # it is the sketch tool's prompt (or its refusal)
        self._prompt = None  # (text, warning) the tool gave last
        self._tip = None  # the tooltip seen last (None: none up)

    def say(self, text, kind="note"):
        """A message (commands.tell: "refusal"; a tooltip: "note"): shown from the next frame on,
        in place of what was shown. True when there was something to say."""
        text = plain(text)
        if not text:
            return False
        self.text = text
        self.kind = kind if kind in KINDS else "note"
        self.since = None
        self.from_prompt = False
        return True

    def prompt(self, text, warning=False):
        """The sketch tool's prompt beside the pointer (warning: its refusal, in orange); None or
        "": the tool ended (its prompt goes). Shown only when it changed. True when shown."""
        text = plain(text)
        if not text:
            self._prompt = None
            if self.from_prompt:
                self.clear()
            return False
        key = (text, bool(warning))
        if key == self._prompt:
            return False
        self._prompt = key
        self.say(text, "refusal" if warning else "prompt")
        self.from_prompt = True
        return True

    def tooltip(self, text):
        """The tooltip up on the desktop now (None: none). Said once when it appears, unless it is
        what the line says already (commands.tell's own tooltip: the refusal stays orange)."""
        text = plain(text)
        if not text:
            self._tip = None
            return False
        if text == self._tip:
            return False
        self._tip = text
        if text == self.text:
            return False
        return self.say(text, "note")

    def clear(self):
        self.text = self.kind = self.since = None
        self.from_prompt = False

    def shown(self, now):
        """(text, kind, alpha 0..1) to draw at the frame time `now`, or None (nothing, or it has
        faded out). Its time starts at the first frame that shows it."""
        if not self.text:
            return None
        now = float(now)
        if self.since is None or now < self.since:  # (a clock that went back: a new session)
            self.since = now
        age = now - self.since
        if age >= self.show_s + self.fade_s - 1e-9:  # (frame times are sums of floats)
            self.clear()
            return None
        alpha = 1.0 if age <= self.show_s else max(0.0, 1.0 - (age - self.show_s) / self.fade_s)
        return (self.text, self.kind, alpha)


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


def line_place(eye, dot, lines=1):
    """(centre, turn, height) of the message line for the laser's dot at `dot` (room metres) seen
    from `eye`: under the dot, facing you, level, LINE_DEG of your view a line. None when the dot
    is at your eye."""
    to = m.sub(dot, eye)
    d = m.length(to)
    if d < 1e-6:
        return None
    dist = d * PULL
    height = _span(dist, LINE_DEG * max(int(lines), 1))
    turn = facing(eye, dot)
    up = m.qrot(turn, (0.0, 1.0, 0.0))
    ahead = m.mul(to, 1.0 / d)
    # the top edge BELOW_DEG under the dot (as you see it), the middle half the height under that
    top = m.add(eye, m.mul(m.normalized(m.sub(m.mul(ahead, math.cos(math.radians(BELOW_DEG))),
                                              m.mul(up, math.sin(math.radians(BELOW_DEG))))), dist))
    centre = m.sub(top, m.mul(up, height / 2.0))
    return centre, turn, height


def _looking_down(head, deg):
    """Where the head looks, turned `deg` degrees down (towards the head's own down)."""
    pos, turn = head
    ahead = m.forward(turn)
    up = m.qrot(turn, (0.0, 1.0, 0.0))
    a = math.radians(deg)
    return tuple(pos), m.normalized(m.sub(m.mul(ahead, math.cos(a)), m.mul(up, math.sin(a))))


def no_laser_dot(head):
    """With no laser: the point the line sits under (NO_LASER_M ahead of you, a little down)."""
    eye, direction = _looking_down(head, NO_LASER_DOWN_DEG)
    return m.add(eye, m.mul(direction, NO_LASER_M))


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
