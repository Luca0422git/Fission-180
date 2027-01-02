# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's message line, as plain data and arithmetic (vr_messages.py feeds it and draws it).

On the desktop Fission says why nothing happened in a small tip next to the mouse pointer
(commands.tell, "silence made it look like the keys and buttons were broken"), a sketch tool says
what it wants next beside the pointer (sketch_draw's Hint) and the selection read-out sits in the
3D view's corner. The headset shows none of them: VR leaves tooltip windows out, and it draws the
design itself, never the 3D view's own little widgets. So a refused tool looked as if it did
nothing (the Quest finish audit's blocker "a VR message line"). In VR they go to one short line
under the right controller's status display (the scale label):

- a message (a refusal, a problem, a note) shows for a while, longer for a longer text
  (show_seconds), then fades out; refusals and problems in the warning colour (WARN_KINDS);
- messages that come one after the other wait their turn; each is shown at least MIN_S before the
  next one takes its place (a burst keeps only the newest MAX_WAITING waiting: the ≡ menu's
  Messages page lists them all);
- the same text again (a refused tool clicked twice) starts it again instead of queueing a copy;
- with no message to show: the sketch tool's prompt, else the selection read-out. They are steady
  (no fade): they last as long as the tool runs or the selection holds.

A message is cut into lines of at most MAX_CHARS characters, at most MAX_LINES of them (wrap).

The ≡ menu's Messages page lists the last messages, newest first (History): Fission's own report
lines (fission180.RECENT, read with RecentReader) and what the line showed that the report does not
have (a tooltip's text, a step that failed in a recompute). The same text twice in a row is listed
once.

Times are seconds of a clock the caller gives (VR's frame time, which a test drives): nothing here
reads the time. No Qt, no FreeCAD, no Coin: unit tested in Fission180Tests/unit/
test_vr_messages_core.py.
"""

import html
import re
import unicodedata

from . import vr_math as vm
from . import vr_room_core
from .i18n import Text, pair, shown, tjoin, tr, trn

# what a message is
INFO = "info"  # a note
REFUSAL = "refusal"  # why nothing happened (commands.tell, a tooltip, a sketch tool's refusal)
WARNING = "warning"  # a warning of Fission's own (its report line said WARNING)
ERROR = "error"  # something failed (a step of the design in a recompute)
PROMPT = "prompt"  # the sketch tool's prompt (steady)
READOUT = "readout"  # the selection read-out (steady)
WARN_KINDS = (REFUSAL, WARNING, ERROR)  # shown in the warning colour (and a short buzz)
# What commands.tell says when something WAS done ("Saved Box (v1)"): most of what it says is why
# nothing happened, so everything else counts as a refusal
_DONE = re.compile(r"(Saved |Exported |Copied\b|Video saved|Flat pattern saved|Compute All: .*all computed"
                   r"|Project: |Intersect: |Base feature: )")


def tell_kind(text):
    """The kind of a commands.tell message: INFO for good news (a save looked like a warning, with
    its buzz), else REFUSAL."""
    return INFO if _DONE.match(text or "") else REFUSAL


_RANK = {INFO: 0, PROMPT: 0, READOUT: 0, REFUSAL: 1, WARNING: 2, ERROR: 3}

# how long a message shows (seconds): BASE_S and PER_CHAR_S a character (reading time), at least
# WARN_MIN_S for a refusal or a problem, never more than MAX_S; the last FADE_S of it fades out
BASE_S = 2.5
PER_CHAR_S = 0.06
WARN_MIN_S = 4.0
MAX_S = 8.0
FADE_S = 0.6
MIN_S = 1.5  # a message shows at least this long before a waiting one takes its place
MAX_WAITING = 3  # messages waiting behind the one shown (a burst: the oldest go first)

MAX_CHARS = 42  # characters a line of the message line holds (about 19 cm at its text size)
MAX_LINES = 3
ELLIPSIS = "…"

# the line's size (metres) and place: under the status display on the right controller, in its
# plane (vr_room_core.status_pose: facing you, leaned as the left controller's palette)
LINE_M = 0.013  # one line of text (the letters about 8 mm tall: as readable as the ≡ menu)
PAD_M = 0.004  # round the text
GAP_M = 0.004  # between the status display and the line

HISTORY_MAX = 100  # messages the Messages page keeps
DEDUPE_LAST = 5  # the same text among the last this many is not listed again


def clean(text):
    """A message as one plain line: a tooltip's rich text without its tags, entities read,
    spaces and line breaks made single spaces. "" for nothing."""
    if text is None:
        return ""
    if isinstance(text, Text):  # (its translation cleaned too)
        return pair(clean(text.english), clean(text.shown))
    text = str(text)
    if "<" in text and ">" in text:
        text = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>", " ", text)
        text = re.sub(r"<[^>]+>", "", text)
    if "&" in text:
        text = html.unescape(text)
    return " ".join(text.split())


def same(one, other):
    """The same message (one of them may be only its translation: Qt's tooltip gives back what it shows)."""
    return one == other or shown(one) == shown(other)


def rank(kind):
    """How serious a kind is (an unknown one: as a note)."""
    return _RANK.get(kind, 0)


def is_warning(kind):
    """Shown in the warning colour (refusals and problems)."""
    return kind in WARN_KINDS


def show_seconds(text, kind=INFO):
    """How long a message shows (seconds), its fade included."""
    seconds = BASE_S + PER_CHAR_S * len(text or "")
    if is_warning(kind):
        seconds = max(seconds, WARN_MIN_S)
    return min(seconds, MAX_S)


def line_letters(text, width):
    """How many of the text's characters a line with room for `width` letters holds (Chinese, Japanese and Korean
    ones are about twice as wide)."""
    wide = sum(1 for c in text or "" if unicodedata.east_asian_width(c) in "WF")
    return int(width) if not wide else int(width * len(text) / (len(text) + wide))


def wrap(text, width=MAX_CHARS, max_lines=MAX_LINES):
    """The text (as the window's language shows it) cut into lines of at most `width` characters, at word ends (a
    longer word is cut where the line ends); more than max_lines: the last one shown ends with an ellipsis."""
    text = shown(text)
    width = max(line_letters(text, width), 2)
    lines, line = [], ""
    for word in clean(text).split(" "):  # stays-english (shown already)
        if not word:
            continue
        while len(word) > width:  # (a path, a long name: cut)
            if line:
                lines.append(line)
                line = ""
            lines.append(word[:width])  # stays-english (shown already)
            word = word[width:]  # stays-english
        if not line:
            line = word
        elif len(line) + 1 + len(word) <= width:
            line += " " + word
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    if len(lines) > max_lines:
        last = lines[max_lines - 1]
        if len(last) + 1 > width:
            last = last[: width - 1].rstrip()
        lines = lines[: max_lines - 1] + [last + ELLIPSIS]
    return lines


def failed_text(failures):
    """The message for the steps that failed in one recompute: failures [(label, why)] in the
    design's order. The first one with its reason, and how many more failed."""
    failures = [(clean(label) or tr("A step"), clean(why)) for label, why in failures]
    if not failures:
        return ""
    label, why = failures[0]
    text = tr("{step} failed: {reason}.", step=label, reason=why.rstrip(".")) if why else tr("{step} failed.", step=label)
    more = len(failures) - 1
    if more:
        text = tjoin(" ", [text, trn("{n} more step failed too.", "{n} more steps failed too.", more)])
    return text


def block_height(lines):
    """The height of the line's picture (metres) for this many lines of text."""
    return max(int(lines), 1) * LINE_M + 2 * PAD_M


def line_pose(height_m):
    """Where the line's picture (height_m tall) sits on the right controller: just under the
    status display (the scale label), in its plane and turn; its top edge GAP_M below the
    label's bottom edge. (position, orientation) in the controller's grip space."""
    at, turn = vr_room_core.status_pose()
    down = vm.qrot(turn, (0.0, -1.0, 0.0))
    distance = vr_room_core.STATUS_HEIGHT / 2.0 + GAP_M + float(height_m) / 2.0
    return vm.add(at, vm.mul(down, distance)), turn


class Entry:
    """A message of the line: its text, kind, when it was first shown (None: not yet) and its
    number (each message added gets the next one: the drawing knows a new one came)."""

    __slots__ = ("text", "kind", "shown_at", "serial")

    def __init__(self, text, kind, serial):
        self.text, self.kind, self.shown_at, self.serial = text, kind, None, serial

    def __repr__(self):
        return "Entry(%r, %s)" % (self.text, self.kind)


class Line:
    """The message line's queue and timing (see the module's text). add() messages, set the
    steady texts (prompt, readout), ask current(now) each frame."""

    def __init__(self):
        self.queue = []  # the message shown (queue[0]) and those waiting, oldest first
        self.prompt = ""  # the sketch tool's prompt ("" none)
        self.readout = ""  # the selection read-out ("" none)
        self.serial = 0
        self.dropped = 0  # messages a burst pushed out before they were shown

    def add(self, text, kind=INFO):
        """A message for the line. False when there is nothing to show or the same text is
        already there (shown: it starts again, its kind the more serious of the two; waiting:
        it keeps its place)."""
        text = clean(text)
        if not text:
            return False
        for k, entry in enumerate(self.queue):
            if same(entry.text, text):
                if isinstance(text, Text):  # (this one has its translation)
                    entry.text = text
                if rank(kind) > rank(entry.kind):
                    entry.kind = kind
                if k == 0:
                    entry.shown_at = None  # (shown again from the next frame: its whole time)
                return False
        self.serial += 1
        self.queue.append(Entry(text, kind, self.serial))
        while len(self.queue) - 1 > MAX_WAITING:  # a burst: the oldest waiting note goes first
            waiting = self.queue[1:]
            notes = [e for e in waiting if not is_warning(e.kind)]
            self.queue.remove(notes[0] if notes else waiting[0])
            self.dropped += 1
        return True

    def set_steady(self, prompt=None, readout=None):
        """The steady texts: the sketch tool's prompt, the selection read-out (None: unchanged,
        "" none)."""
        if prompt is not None:
            self.prompt = clean(prompt)
        if readout is not None:
            self.readout = clean(readout)

    def current(self, now):
        """What the line shows at `now`: (text, kind, alpha 0..1, serial) or None. A message
        whose time is up (or that has been shown MIN_S while another waits) makes way."""
        now = float(now)
        while self.queue:
            head = self.queue[0]
            if head.shown_at is None or now < head.shown_at - 1.0:  # (not shown yet; a clock reset)
                head.shown_at = now
            elapsed = max(now - head.shown_at, 0.0)
            seconds = show_seconds(head.text, head.kind)
            waiting = len(self.queue) > 1
            if elapsed >= seconds - 1e-9 or (waiting and elapsed >= MIN_S - 1e-9):
                self.queue.pop(0)
                continue
            alpha = 1.0
            if not waiting and seconds - elapsed < FADE_S:
                alpha = max((seconds - elapsed) / FADE_S, 0.0)
            return head.text, head.kind, alpha, head.serial
        if self.prompt:
            return self.prompt, PROMPT, 1.0, 0
        if self.readout:
            return self.readout, READOUT, 1.0, 0
        return None


class History:
    """The Messages page's list: (time "HH:MM:SS", kind, text), oldest first, at most `size`."""

    def __init__(self, size=HISTORY_MAX, dedupe=DEDUPE_LAST):
        self.size = int(size)
        self.dedupe = int(dedupe)
        self.entries = []

    def add(self, stamp, kind, text):
        """True when listed; False for nothing, or the same text among the last few (it keeps
        the more serious kind: a refusal the report also has as a plain line stays a refusal)."""
        text = clean(text)
        if not text:
            return False
        for k in range(len(self.entries) - 1, max(len(self.entries) - 1 - self.dedupe, -1), -1):
            old_stamp, old_kind, old_text = self.entries[k]
            if same(old_text, text):
                if isinstance(text, Text):  # (the report's plain line came first: this one has its translation)
                    old_text = text
                self.entries[k] = (old_stamp, kind if rank(kind) > rank(old_kind) else old_kind, old_text)
                return False
        self.entries.append((str(stamp or ""), kind, text))
        del self.entries[:-self.size]
        return True

    def with_english(self, text):
        """`text` as one of the last few messages has it, when it is that message's translation; else itself."""
        for _stamp, _kind, old_text in reversed(self.entries[-self.dedupe:]):
            if isinstance(old_text, Text) and same(old_text, text):
                return old_text
        return text

    def newest(self, count=None):
        """The entries, newest first (count: at most that many)."""
        out = list(reversed(self.entries))
        return out if count is None else out[: max(int(count), 0)]


def parse_recent(line):
    """(time, kind, text) of a line of fission180.RECENT ("HH:MM:SS info text" or
    "HH:MM:SS WARNING text"). Anything else: ("", INFO, the line)."""
    line = str(line or "")
    parts = line.split(" ", 2)
    if len(parts) == 3 and len(parts[0]) == 8 and parts[0].count(":") == 2:
        return parts[0], (WARNING if parts[1] == "WARNING" else INFO), parts[2]
    return "", INFO, line


def is_chatter(text):
    """A report line the Messages page leaves out: VR's own status line every ten seconds (its
    frames per second), which would push everything else off the page."""
    text = str(text or "")
    return text.startswith("VR: ") and "frames per second" in text


class RecentReader:
    """Reads the lines added to fission180.RECENT since the last read (a list that only grows at
    its end and loses its oldest lines; each line is its own string object). The first read
    gives all of them."""

    def __init__(self):
        self.last = None  # the last line read (the object itself)

    def read(self, recent):
        if not recent:
            return []
        if self.last is not None and recent[-1] is self.last:  # (nothing new: one look)
            return []
        new = None
        if self.last is not None:
            for k in range(len(recent) - 1, -1, -1):
                if recent[k] is self.last:
                    new = list(recent[k + 1:])
                    break
        if new is None:  # (the first read, or more lines came than the list keeps)
            new = list(recent)
        self.last = recent[-1]
        return new
