# SPDX-License-Identifier: LGPL-2.1-or-later
"""The languages' files (languages/<code>/<area>.po): the translators' common format, which Poedit and GitHub's own
pencil can edit. Read and written here. Pure Python."""

import re

_LINE = re.compile(r'(msgctxt|msgid_plural|msgid|msgstr(?:\[(\d+)\])?)?\s*(".*")\s*$')
_ESCAPES = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\t": "\\t", "\r": "\\r"}
_BACK = re.compile(r"\\(.)")
_MEANS = {"n": "\n", "t": "\t", "r": "\r"}


def _meant(found):
    return _MEANS.get(found.group(1), found.group(1))


def _said(quoted):
    text = quoted[1:-1]
    return _BACK.sub(_meant, text) if "\\" in text else text


def quoted(text):
    return '"%s"' % re.sub(r'[\\"\n\t\r]', lambda m: _ESCAPES[m.group()], text)


class Entry:
    """One text: `source` (English), `many` (its English plural, or None), `about` (which meaning), `said` (the
    translation, a list for a plural), `notes` (#. lines), `places` (#: lines), `flags` (#, fuzzy), `own` (#
    lines a translator wrote)."""

    __slots__ = ("source", "many", "about", "said", "notes", "places", "flags", "own")

    def __init__(self, source="", many=None, about="", said="", notes=(), places=(), flags=(), own=()):
        self.source, self.many, self.about, self.said = source, many, about, said
        self.notes, self.places, self.flags, self.own = list(notes), list(places), list(flags), list(own)

    @property
    def key(self):
        return (self.about, self.source)

    @property
    def done(self):
        whole = bool(self.said) and (all(self.said) if isinstance(self.said, list) else True)
        return whole and "fuzzy" not in self.flags


def read(text, broken=None):
    """[Entry] of a .po file's text; the first one (an empty source) is the file's header. A line that is no .po line
    is an error; with a list `broken` it is written into that, and only the text it belongs to is left out."""
    entries = []
    entry, field, index, begun = Entry(), None, None, False
    spoilt = False

    def close():
        nonlocal entry, field, index, begun, spoilt
        if begun and not spoilt:
            entries.append(entry)
        entry, field, index, begun, spoilt = Entry(), None, None, False, False

    for number, line in enumerate(text.split("\n"), 1):
        line = line.strip()
        if not line:
            close()
            continue
        if line.startswith("#"):
            if begun:
                close()
            kind, rest = line[1:2], line[2:].strip()
            if kind == ".":
                entry.notes.append(rest)
            elif kind == ":":
                entry.places += rest.split()
            elif kind == ",":
                entry.flags += [f.strip() for f in rest.split(",") if f.strip()]
            elif kind not in ("~", "|"):
                entry.own.append(line[1:].strip())
            continue
        found = _LINE.match(line)
        if not found or not found.group(1) and not begun:
            why = "line %d is not understood: %s" % (number, line[:80])
            if broken is None:
                raise ValueError(why)
            broken.append(why)
            begun = spoilt = True
            continue
        word, form, part = found.groups()
        part = _said(part)
        if word:
            if begun and (word == "msgctxt" or word == "msgid" and field != "msgctxt"):
                close()
            begun, field = True, word.split("[")[0]
            index = int(form) if form is not None else None
        if field == "msgctxt":
            entry.about += part
        elif field == "msgid":
            entry.source += part
        elif field == "msgid_plural":
            entry.many = (entry.many or "") + part
        elif index is None:
            entry.said += part
        else:
            if not isinstance(entry.said, list):
                entry.said = []
            while len(entry.said) <= index:
                entry.said.append("")
            entry.said[index] += part
    close()
    return entries


def _field(word, text):
    if "\n" not in text.rstrip("\n"):
        return ["%s %s" % (word, quoted(text))]
    lines = text.splitlines(True)
    return ['%s ""' % word] + [quoted(line) for line in lines]


def write(entries):
    out = []
    for e in entries:
        out += [("# " + line).rstrip() for line in e.own]
        out += ["#. " + line for line in e.notes]
        out += ["#: " + place for place in e.places]
        if e.flags:
            out.append("#, " + ", ".join(e.flags))
        if e.about:
            out += _field("msgctxt", e.about)
        out += _field("msgid", e.source)
        if e.many is not None:
            out += _field("msgid_plural", e.many)
            for i, said in enumerate(e.said if isinstance(e.said, list) else [e.said]):
                out += _field("msgstr[%d]" % i, said)
        else:
            out += _field("msgstr", e.said)
        out.append("")
    return "\n".join(out)


# One text as nearly all are written: notes, then each field on one line of its own, and no flag (#, fuzzy)
_PLAIN = re.compile(r'(?:#(?!,).*\n)*(?:msgctxt "(.*)"\n)?msgid "(.+)"\nmsgstr "(.*)"\n?')


def texts(path, broken=None):
    """{(about, English): translation, or its forms} of the texts of a file that are translated (`broken`: read()).
    A start reads all 27,000 of a language: the plain ones by one pattern each (a third of read()'s time)."""
    with open(path, encoding="utf-8-sig") as stream:
        text = stream.read()
    found, others = {}, []
    for block in text.split("\n\n"):
        plain = _PLAIN.fullmatch(block)
        if plain is None:
            others.append(block)
            continue
        about, source, said = plain.groups()
        if said:
            if "\\" in block:
                about, source, said = (_BACK.sub(_meant, t) if t else t for t in (about, source, said))
            found[(about or "", source)] = said
    entries = read("\n\n".join(others), broken)
    if broken:  # (once more, as a whole: the numbers of the lines are those of the file)
        broken.clear()
        entries = read(text, broken)
    found.update({e.key: e.said for e in entries if e.source and e.done})
    return found


def header(path):
    """What the file's header says: {"Language": "de", ...}. Only the file's beginning is read."""
    first = []
    with open(path, encoding="utf-8-sig") as stream:
        for line in stream:
            if not line.strip():
                break
            first.append(line)
    entries = read("".join(first))
    if not entries or entries[0].source:
        return {}
    rows = [line.partition(":") for line in entries[0].said.split("\n")]
    return {name.strip(): value.strip() for name, colon, value in rows if colon}
