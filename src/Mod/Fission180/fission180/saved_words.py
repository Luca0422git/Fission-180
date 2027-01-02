# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sentences that come back in English (a result's notes kept in the design, what a solver in its own program says) in
the window's language again. i18n.known_text knows one text that starts with its own words; here a text may also start
with a name ("{fan} has no area.") and be several sentences one after the other. Pure Python."""

import re

from . import i18n, i18n_po

_known = {"key": None, "patterns": None, "counted": {}, "texts": {}}
_SENTENCES = re.compile(r"(?<=[.!?])\s+(?=\S)")
_FEWEST = 6  # letters of its own that a text with places must have, or it would fit anything


def known_words(text):
    """`text` with its translation, as much of it as is known; `text` itself in English."""
    if not isinstance(text, str) or not text.strip() or isinstance(text, i18n.Text) or i18n.language() == "en":
        return text
    if i18n.is_pseudo():
        return i18n.known_text(text)
    catalog = i18n._catalog()
    found = _known["texts"].get(text) if _known["key"] is catalog else None
    if found is None:
        found = _look(text)
        _known["texts"][text] = found
    return found


def counted(text):
    """A text with a number in it ("3 faces lost their fillet.") with its translation, or None: for i18n.known_text()."""
    if not any(c.isdigit() for c in text):
        return None
    _patterns()
    by_end = _known["counted"]
    for own, source, about, both in by_end.get(text[-2:], []) + by_end.get("", []):
        if text.startswith(own[0]) and text.endswith(own[-1]) and all(piece in text for piece in own):
            found = _pattern(source).fullmatch(text)
            if found and found.groupdict().get("n", "").isdigit():
                return i18n.trn(both[0], both[1], int(found.group("n")), about=about, **found.groupdict())  # no-tr
    return None


def known_all(texts):
    return [known_words(text) for text in texts or ()]


def _look(text):
    whole = _one(text)
    if whole is not None:
        return whole
    parts = _SENTENCES.split(text)
    for n in range(len(parts) - 1, 0, -1):
        first = _one(" ".join(parts[:n]))
        if first is not None or n == 1:
            return i18n.tjoin(" ", [parts[0] if first is None else first, _look(" ".join(parts[n:]))])
    return text


def _one(text):
    """One marked text, or None."""
    if ("", text) in i18n._catalog():
        return i18n.tr(text)  # no-tr
    for own, source, about, both in _patterns():
        if all(piece in text for piece in own) and text.startswith(own[0]) and text.endswith(own[-1]):
            found = _pattern(source).fullmatch(text)
            if found:
                # (a place may hold a sentence itself; one or two words may be a name somebody gave)
                values = {k: _look(v) if v.count(" ") > 1 else v for k, v in found.groupdict().items()}
                if both:
                    count = found.groupdict().get("n", "")
                    n = int(count) if count.isdigit() else (1 if source == both[0] else 2)
                    return i18n.trn(both[0], both[1], n, about=about, **values)  # no-tr
                return i18n.tr(source, about=about, **values)  # no-tr
    return None


def _patterns():
    """[(its own pieces of text between the places, the text, its about, for a counted one: its two texts)], the ones with most
    words of their own first."""
    if _known["key"] is not i18n._catalog():
        _known.update(key=i18n._catalog(), patterns=None, texts={})
    if _known["patterns"] is None:
        counted = {(about, one): many for about, one, many in _plurals()}  # (in the catalog by their text for one)
        rows, texts = [], [(about, source, None) for about, source in i18n._catalog() if (about, source) not in counted]
        for (about, one), many in counted.items():
            texts += [(about, one, (one, many)), (about, many, (one, many))]
        for about, source, both in texts:
            own = i18n._PLACE.split(source)
            places, own = own[1::2], own[0::2]
            if places and len(set(places)) == len(places) and sum(len(re.sub(r"\W", "", o)) for o in own) >= _FEWEST:
                rows.append((own, source, about, both))
        rows.sort(key=lambda row: -sum(len(o) for o in row[0]))
        _known["patterns"], by_end = rows, {}
        for row in rows:
            if row[3]:  # (by its last two letters; "": it ends with a place, or nearly)
                by_end.setdefault(row[0][-1][-2:] if len(row[0][-1]) > 1 else "", []).append(row)
        _known["counted"] = by_end
    return _known["patterns"]


def _plurals():
    """(about, one, many) of the counted texts: the catalog has them by their text for one only."""
    for path in i18n.files(i18n.language()):
        try:
            with open(path, encoding="utf-8-sig") as stream:
                yield from [(e.about, e.source, e.many) for e in i18n_po.read(stream.read()) if e.many and e.done]
        except (OSError, ValueError):
            pass


def _pattern(source):
    pattern, at = "", 0
    for found in i18n._PLACE.finditer(source):
        # (a place never runs over the end of a sentence: what follows is a text of its own)
        pattern += re.escape(source[at : found.start()]) + r"(?P<%s>(?:(?!\. [A-Z]).)*?)" % found.group(1)
        at = found.end()
    return re.compile(pattern + re.escape(source[at:]), re.S)
