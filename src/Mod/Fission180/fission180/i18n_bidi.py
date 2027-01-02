# SPDX-License-Identifier: LGPL-2.1-or-later
"""Names, numbers and keys inside a right-to-left text keep their own order (docs/fission180/languages.md). Pure Python.

In an Arabic window every line is laid out from the right. "20 mm" would read "mm 20" there, "-5" as "5-" and
"/home/part.step" with its slash at the wrong end. Unicode has signs that nobody sees for this: a piece between
U+2066 (or U+2068) and U+2069 is laid out by itself, and U+200F at a line's start says "this line runs from the right".

    filled(pattern, values)   a translation with its {places} filled, each one laid out by itself
    ordered(text)             a finished text as the screen gets it: numbers with their unit, keys, whole English lines
    plain(text)               without the signs: for a box people type in, a file's name

Only right-to-left languages come here, and only on the way to the screen: the English of a text never has the signs."""

import re

LRI, FSI, PDI, RLM = "\u2066", "\u2068", "\u2069", "\u200f"
SIGNS = re.compile("[\u200e\u200f\u2066-\u2069]")
# right-to-left letters (Hebrew, Arabic and their neighbours), and the signs that say so (also those of "xr")
_RIGHT = re.compile("[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufeff\u200f\u202b\u202e]")
_LETTER = re.compile(r"[^\W\d_]")
_WORDS = re.compile(r"\w")
_PLACE = re.compile(r"\{(\w+)\}")
_TAG = re.compile(r"<(?:/?[a-zA-Z][^<>]*|!--.*?--)>", re.S)
_COUNT = re.compile(r"\d[\d.,]*")  # (a number without sign or unit reads right by itself)
_ENTITY = re.compile(r"&#?\w+;")
_BLOCK = re.compile(r"</?(?:p|div|h[1-6]|li|ul|ol|table|thead|tbody|tr|td|th|pre|body|html|head|hr|center|dl|dt|dd)\b", re.I)
_MUTE = re.compile(r"<(/?)(?:pre|style|script|head|title)\b", re.I)  # (what is in them stays as it is)
_ISOLATE = re.compile("([\u2066-\u2068])|\u2069")

_ATOM = r"(?:\{\w+\}|[-+−±]?\d[\d.,]*)"
_UNIT = (
    r"(?:(?:mm|cm|dm|km|[µu]m|m|mil|in|ft|yd|deg|rad|ms|min|s|h|mg|kg|g|lbf|lb|kN|N|Nmm|Nm|[kMG]?Pa|psi|ksi|°[CF]|K|[mk]?W|"
    r"[mkµu]?[VA]|[kM]?Hz|rpm|px|dpi|fps|[kKMG]?B)(?:[²³]|\^\d)?(?:[/·](?:mm|cm|m|min|s|h|kg|K)[²³]?)*(?!\w)|°|%)"
)
_KEY = r"(?:Ctrl|Shift|Alt|Meta|Cmd)(?:\s?\+\s?(?:[A-Za-z]\w*|\d|[^\s\w<>&]))+"
_TOGETHER = re.compile(
    r"%s|(?<![\w{])%s(?:\s?[x×]\s?%s)*\s?%s|(?<![\w{])%s(?:\s?[x×/]\s?%s)+(?!\w)|(?<![\w.,])[-+−±]\d[\d.,]*(?!\w)"
    r"|(?<![\w.,{])\d[\d.,]*[A-Za-z]\w*|(?<!\S)[./~][\w~./-]*[A-Za-z]\w*"  # (3D, 100n; .step, /home/part.step)
    % (_KEY, _ATOM, _ATOM, _UNIT, _ATOM, _ATOM)
)


def runs_right(text):
    """There is something to be read from the right in it."""
    return bool(_RIGHT.search(text))


def starts_right(text):
    """What Qt's labels ask to choose a line's side: its first letter, those in a piece of its own not counted."""
    depth = 0
    for char in text:
        if char in "\u2066\u2067\u2068":
            depth += 1
        elif char == PDI:
            depth = max(0, depth - 1)
        elif depth == 0:
            if _RIGHT.match(char):
                return True
            if _LETTER.match(char):
                return False
    return False


def plain(text):
    return SIGNS.sub("", text)


def _outside(text, change):
    """change(part) for the pieces of `text` that lie neither in a tag nor in a piece of its own."""
    out, at, depth = [], 0, 0
    marks = sorted(
        [(m.start(), m.end(), 0) for m in _TAG.finditer(text)]
        + [(m.start(), m.end(), 1 if m.group(1) else -1) for m in _ISOLATE.finditer(text)]
    )
    for start, end, step in marks:
        if start < at:
            continue
        part = text[at:start]
        out += [change(part) if depth == 0 else part, text[start:end]]
        depth, at = max(0, depth + step), end
    rest = text[at:]
    out.append(change(rest) if depth == 0 else rest)
    return "".join(out)


def _numbers(text):
    return _outside(text, lambda part: _TOGETHER.sub(lambda m: LRI + m.group() + PDI, part))


def filled(pattern, values):
    """The pattern with its places filled; each value is laid out by itself, a number together with its unit."""

    translated = runs_right(pattern)
    # (nothing to be read from the right in it: the line is laid out from the left as a whole)
    right = translated or any(runs_right(v) for v in values.values())

    def put(text, alone):
        def one(found):
            name = found.group(1)
            if name not in values:
                return found.group()
            value = values[name]
            whole = alone or not right or not value or _COUNT.fullmatch(value) or "\n" in value or _BLOCK.search(value)
            return value if whole else FSI + value + PDI

        return _PLACE.sub(one, text)

    if "*." in pattern or ";;" in pattern or _PLACE.fullmatch(pattern):  # (the kinds of files of a file window)
        return put(pattern, True)
    if translated:
        pattern = _numbers(pattern)
    out, at = [], 0
    for tag in _TAG.finditer(pattern):  # (a place inside a tag is a colour or an address)
        out += [put(pattern[at : tag.start()], False), put(tag.group(), True)]
        at = tag.end()
    return "".join(out + [put(pattern[at:], False)])


def piece(text):
    """One of several things put side by side ("Body1, Body2")."""
    alone = runs_right(text) or "\n" in text or not _WORDS.search(text) or _BLOCK.search(text)
    return text if alone else FSI + text + PDI


def _line(text, side):
    core = text.strip().replace("▸", "◂")  # (what is folded together opens to the other side)
    if not core:
        return text
    if runs_right(core):
        core = _numbers(core)
        if not starts_right(core):
            core = RLM + core
    elif side and _WORDS.search(core):
        core = RLM + LRI + core + PDI
    elif _WORDS.search(core) and not (_LETTER.match(core[0]) and _WORDS.match(core[-1])):
        core = LRI + core + PDI
    start = len(text) - len(text.lstrip())
    return text[:start] + core + text[start + len(text.strip()) :]


def _html(text):
    """Each paragraph, list entry and table cell from its own side."""
    parts = re.split("(%s)" % _TAG.pattern, text, flags=re.S)
    block, mute = [], 0

    def close():
        said = [i for i in block if parts[i].strip()]
        del block[:]
        words = _ENTITY.sub(" ", "".join(parts[i] for i in said))
        if not _WORDS.search(words) or words.lstrip().startswith(RLM + LRI):  # (went through here)
            return
        first, last = said[0], said[-1]
        if runs_right(words):
            for i in said:
                parts[i] = _numbers(parts[i])
            if not starts_right(words):
                parts[first] = RLM + parts[first]
        else:
            parts[first] = RLM + LRI + parts[first]
            parts[last] += PDI

    for i, part in enumerate(parts):
        if i % 2 == 0:
            if not mute:
                block.append(i)
            continue
        if _BLOCK.match(part) or _MUTE.match(part):
            close()
        found = _MUTE.match(part)
        if found:
            mute = max(0, mute + (-1 if found.group(1) else 1))
    close()
    return "".join(parts)


def ordered(text, side=False):
    """`text` as a right-to-left window shows it. side: for a label, which chooses the side by the text: from the
    right, whatever is in it. The same text again when nothing is to be done, and for one that went through here."""
    if not text or text.startswith((RLM + LRI, LRI)):
        return text
    if "<" in text and _TAG.search(text):
        return _html(text)
    if "\n" in text or "\t" in text:
        return "".join(p if p in "\n\t" else _line(p, side) for p in re.split("([\n\t])", text))
    return _line(text, side)
