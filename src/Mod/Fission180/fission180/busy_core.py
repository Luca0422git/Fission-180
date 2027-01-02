# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the window and the small program beside it (busy_box.py) tell each other, and when the
"it is working" line is due (busy.py has the whole story). No FreeCAD, no Qt: unit tested.

The two share one small piece of memory. The window writes, the other program only reads (but for
one number that says it is there); nobody ever waits for the other:

    bytes 0-8    BEAT   when the window's thread last came round (time.monotonic())
    bytes 8-16   THERE  when the other program last looked
    bytes 16-24  the number and the length of the words
    from 24      the words: a small JSON

time.monotonic() counts from the start of the computer on Windows and on Linux, so both programs
read the same clock."""

import json
import struct

from .i18n import shown, tfmt, tr

SIZE = 8192
BEAT, THERE, HEAD, WORDS = 0, 8, 16, 24

SHOW_S = 0.7  # work shorter than this shows nothing
UNSAID_S = 1.5  # a freeze nobody announced: a slow drawing of a big design is no news. Nor is a command
#                 of which only the name is known: "Appearance (0 s)" flashed up as its dialog opened
GO_ON_S = 0.3  # ... but when it goes on right after such a line, the line is back sooner
GO_ON_WITHIN_S = 1.0  # "right after"
CALM_S = 0.4  # the window lives again for this long: the line goes (it does not flicker
#                between two pieces of the same work)
ASLEEP_S = 2.0  # this program itself did not run for so long (the computer slept): count again
BAR_LATE_S = 1.0  # the AI's own line in the window stands still for this long: drawn over it

THEN_S = 1.5  # nothing new was said for so long: the words for what comes after that ("then")

WORKING = tr("Fission 180 is working")


# -- the shared memory -------------------------------------------------------------------------
def put_beat(memory, now):
    memory[BEAT:BEAT + 8] = struct.pack("d", now)


def put_there(memory, now):
    memory[THERE:THERE + 8] = struct.pack("d", now)


def beat(memory):
    return struct.unpack("d", memory[BEAT:BEAT + 8])[0]


def there(memory):
    return struct.unpack("d", memory[THERE:THERE + 8])[0]


def put(memory, facts, number):
    """The words, whole or not at all: an odd number says they are being written."""
    data = json.dumps({k: shown(v) for k, v in facts.items()}).encode("utf-8")  # (in the window's language)
    if len(data) > SIZE - WORDS:
        return False
    memory[HEAD:HEAD + 8] = struct.pack("II", 2 * number + 1, len(data))
    memory[WORDS:WORDS + len(data)] = data
    memory[HEAD:HEAD + 8] = struct.pack("II", 2 * number + 2, len(data))
    return True


def get(memory, seen=0):
    """(number, facts), None when nothing new is there (or it is just being written)."""
    number, length = struct.unpack("II", memory[HEAD:HEAD + 8])
    if number == seen or number % 2 or not 0 < length <= SIZE - WORDS:
        return None
    data = bytes(memory[WORDS:WORDS + length])
    if struct.unpack("II", memory[HEAD:HEAD + 8]) != (number, length):
        return None
    try:
        return number, json.loads(data.decode("utf-8"))
    except ValueError:
        return None


# -- words -------------------------------------------------------------------------------------
def seconds_words(seconds):
    """'12 s', '3 min 40 s' (as the AI's line: ai/progress.py)."""
    seconds = max(0, int(seconds))
    if seconds < 60:
        return tr("{seconds} s", seconds=seconds)
    minutes, rest = divmod(seconds, 60)
    return tr("{minutes} min {seconds} s", minutes=minutes, seconds=rest) if rest else tr("{minutes} min", minutes=minutes)


def line(text, seconds, detail=""):
    """'Opening Drone (12 s): reading the file, 40 %'."""
    pattern = "{text} ({time}): {detail}" if detail else "{text} ({time})"
    return tfmt(pattern, text=text, time=seconds_words(seconds), detail=detail)


def words_of(jobs):
    """(text, detail, since) of what is going on. `jobs` from the outermost in, each a dict with
    text, detail, since; weak: a command's name, given up for better words from inside; quiet_name:
    a rebuild or a save, which says its own name only when nothing outside it says more."""
    if not jobs:
        return "", "", 0.0
    named = next((j for j in jobs if not j.get("weak") and not j.get("quiet_name")), jobs[0])
    inside = jobs[next(i for i, j in enumerate(jobs) if j is named) + 1:]
    last = next((j for j in reversed(inside) if not j.get("weak")), None)
    if last is None:
        return named["text"], named["detail"], jobs[0]["since"]
    detail = last["detail"]
    if not last.get("quiet_name") and not last["text"].startswith(named["text"]):  # (not said twice)
        detail = tfmt("{text}, {detail}", text=last["text"], detail=detail) if detail else last["text"]
    if not detail:  # (a rebuild inside that has nothing to say yet)
        detail = next((j["detail"] for j in reversed(inside) if j["detail"]), named["detail"])
    return named["text"], detail, jobs[0]["since"]


def only_a_command(jobs):
    """Nothing is known of what goes on but the name of the command it began with."""
    return bool(jobs) and all(j.get("weak") for j in jobs)


def said_since(jobs):
    """When the first work that says itself what it is began (0.0: none did)."""
    return next((j["since"] for j in jobs if not j.get("weak")), 0.0)


def long_enough(facts, now):
    """The work has taken long enough to be said; a command's bare name, later (UNSAID_S)."""
    own = facts.get("own_since") or 0.0
    if facts.get("command") and not (own and now - own > SHOW_S):
        return now - facts["since"] > UNSAID_S
    return now - facts["since"] > SHOW_S


# -- when --------------------------------------------------------------------------------------
class Watch:
    """Looked at a few times a second. look() -> None, or (words' text, detail, seconds, on_bar):
    what the line has to say now. on_bar: drawn over the AI's own line, which stands still."""

    def __init__(self):
        self.last_look = None
        self.shown = None  # (text, detail, since) while the line is up
        self.gone_at = None  # when it last went
        self.was = None  # what it said then
        self.alive_since = None  # the window lives (again) since
        self.slept_at = 0.0

    def look(self, now, beat_at, facts):
        slept = self.last_look is not None and now - self.last_look > ASLEEP_S
        self.last_look = now
        if slept or not beat_at:
            self._gone(now)
            self.was = None
            self.slept_at = now
            return None
        still = now - max(beat_at, self.slept_at)  # the window's thread is away for so long
        text, detail, since = facts.get("text", ""), facts.get("detail", ""), facts.get("since", 0.0)
        if facts.get("then") and now - facts.get("said", now) > THEN_S:
            detail = facts["then"]
        due = SHOW_S if text or facts.get("hint") else UNSAID_S
        if facts.get("command"):
            due = UNSAID_S
        elif self._just_now(now):
            due = GO_ON_S
        if facts.get("off") or facts.get("window"):  # (another window says it, or a question is open)
            self._gone(now)
            return None
        bar = facts.get("bar")
        if bar:
            if still > BAR_LATE_S:
                return text, detail, now - since, True
            self._gone(now)
            return None
        # (a job counts by itself too: FreeCAD lets the window live for a moment between two steps)
        said = text and not facts.get("asks")
        working = still > due or (said and (now - since > due or long_enough(dict(facts, since=since), now)))
        if working:
            self.alive_since = None
            if text:
                self.shown = (text, detail, since)
            elif self.shown is None:
                go_on = self._just_now(now) and self.was
                self.shown = (go_on[0], "", go_on[2]) if go_on else (facts.get("hint") or WORKING, "", now - still)
        elif self.shown is not None:
            if self.alive_since is None:
                self.alive_since = now
            if now - self.alive_since >= CALM_S or facts.get("asks"):
                self._gone(now)
        if self.shown is None:
            return None
        return self.shown[0], self.shown[1], now - self.shown[2], False

    def _just_now(self, now):
        return self.gone_at is not None and now - self.gone_at < GO_ON_WITHIN_S

    def _gone(self, now):
        if self.shown is not None:
            self.was, self.gone_at = self.shown, now
        self.shown = self.alive_since = None
