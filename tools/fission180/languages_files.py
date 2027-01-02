# SPDX-License-Identifier: LGPL-2.1-or-later
"""The languages' .po files: kept up to date with the program, handed out for translation, taken back, checked.
Run through languages.py (its first lines list what there is), and for a round of translating:

    languages.py hand-out DIR CODE [--areas a,b] [--words N]   DIR/<code>/<n>.txt with what is not translated yet
    languages.py look FILE.txt                                 what is wrong with FILE.out, the translations of it
    languages.py take-in CODE DIR                              every DIR/<code>/*.out into the .po files
    languages.py carry FILE.json [CODES]                       English texts that were mended keep their translations (before `update`):
                                                               [[old about, old text, new about, new text]], a counted text as [one, many]"""

import csv
import glob
import json
import os
import re
import sys

import languages

sys.path.insert(0, languages.MODULE)
from fission180 import i18n, i18n_po, language_choice  # noqa: E402

FOLDER = os.path.join(languages.MODULE, "languages")
LABEL = language_choice.UNCHECKED  # (the program shows it as long as a file's header says it)
HEADER = """Project-Id-Version: Fission 180
Language: %s
MIME-Version: 1.0
Content-Type: text/plain; charset=UTF-8
Content-Transfer-Encoding: 8bit
Plural-Forms: %s
%s: %s
"""
CODES = [c for c in i18n.LANGUAGES if c != "en"]
_PLACE = re.compile(r"\{\w+\}")
_TAG = re.compile(r"</?[a-zA-Z][^<>]*>")


def area(places):
    """The file a text belongs into, from the first program file that says it."""
    name = places[0].replace("fission180/", "", 1)
    for pattern, where in languages.rules()["areas"]:
        if re.match(pattern, name):
            return where
    return "solid"


def path_of(code, where):
    return os.path.join(FOLDER, code, where + ".po")


def load(code):
    """{area: [entries]} of a language."""
    out = {}
    for path in sorted(glob.glob(os.path.join(FOLDER, code, "*.po"))):
        with open(path, encoding="utf-8-sig") as stream:
            out[os.path.basename(path)[:-3]] = [e for e in i18n_po.read(stream.read()) if e.source]
    return out


def save(code, areas):
    os.makedirs(os.path.join(FOLDER, code), exist_ok=True)
    forms = i18n.PLURALS[code][2]
    native, name, _rtl = i18n.LANGUAGES[code]
    for where, entries in areas.items():
        path = path_of(code, where)
        if not entries:
            if os.path.exists(path):
                os.remove(path)
            continue
        state = LABEL
        if os.path.exists(path):  # (what a native speaker wrote there after reading the file stays)
            state = i18n_po.header(path).get(language_choice.STATE_FIELD) or LABEL
        head = i18n_po.Entry("", said=HEADER % (code, forms, language_choice.STATE_FIELD, state))
        head.own = [
            "Fission 180 in %s (%s): %s." % (name, native, where),
            "How to correct a translation, without knowing how to code: docs/fission180/languages.md",
        ]
        text = i18n_po.write([head] + entries)
        old = None
        if os.path.exists(path):
            with open(path, encoding="utf-8") as stream:
                old = stream.read()
        if text != old:
            with open(path, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(text)


def update(codes, texts=None):
    """Every text of the program in every language's files: new ones empty, gone ones out."""
    texts = texts or languages.program_texts()
    for code in codes:
        have = {e.key: (where, e) for where, all_of in load(code).items() for e in all_of}
        areas = {where: [] for where, _e in have.values()}
        forms = i18n.PLURALS[code][0]
        for key, facts in texts.items():
            old = have.get(key, (None, None))[1]
            entry = i18n_po.Entry(key[1], facts["many"], key[0], places=facts["places"][:4])
            entry.said = [""] * forms if facts["many"] is not None else ""
            if old is not None:
                same_kind = isinstance(old.said, list) == (facts["many"] is not None)
                if same_kind and (facts["many"] is None or len(old.said) == forms):
                    entry.said, entry.flags = old.said, old.flags
                    if old.many != facts["many"] and "fuzzy" not in entry.flags and any(old.said):
                        entry.flags = entry.flags + ["fuzzy"]
                entry.own = old.own
            areas.setdefault(area(facts["places"]), []).append(entry)
        for entries in areas.values():
            entries.sort(key=lambda e: (e.places[0], e.source.lower(), e.about))
        save(code, areas)


# -- handing out and taking back -------------------------------------------------------------------
def _flat(text):
    return text.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t")


def _round(text):
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), text)


def hand_out(folder, code, only=None, words=9000, texts=None):
    """Files of about `words` words of what a language lacks. Each line: number, where, meaning, English."""
    texts = texts or languages.program_texts()
    done = {e.key for entries in load(code).values() for e in entries if e.done}
    rows = []
    for key, facts in texts.items():
        where = area(facts["places"])
        if key not in done and (not only or where in only):
            rows.append((where, facts["places"][0], key, facts["many"]))
    rows.sort(key=lambda r: (r[0], r[1]))
    target = os.path.join(folder, code)
    os.makedirs(target, exist_ok=True)
    total = sum(len(r[2][1].split()) + 2 for r in rows)
    parts = max(1, round(total / words))
    made, part, count, at = [], [], 0, len(glob.glob(os.path.join(target, "*.json")))
    for i, row in enumerate(rows):
        part.append(row)
        count += len(row[2][1].split()) + 2
        if count >= total / parts or i == len(rows) - 1:
            at += 1
            path = os.path.join(target, "%02d" % at)
            with open(path + ".json", "w", encoding="utf-8") as stream:
                json.dump([[r[2][0], r[2][1], r[3]] for r in part], stream, ensure_ascii=False)
            with open(path + ".txt", "w", encoding="utf-8") as stream:
                last = None
                for n, (_w, place, (about, source), many) in enumerate(part, 1):
                    if place != last:
                        stream.write("## %s\n" % place.replace("fission180/", ""))
                        last = place
                    extra = " [%s]" % about if about else ""
                    stream.write("%d%s\t%s\n" % (n, extra, _flat(source) + (" || " + _flat(many) if many else "")))
            made.append(path + ".txt")
            part, count = [], 0
    return made


def read_out(path, code):
    """({number: translation or its forms}, [what is wrong]) of a translator's file."""
    base = re.sub(r"\.(txt|out|json)$", "", path)
    with open(base + ".json", encoding="utf-8") as stream:
        rows = json.load(stream)
    said, wrong = {}, []
    if not os.path.exists(base + ".out"):
        return rows, {}, ["%s.out is not there" % base]
    with open(base + ".out", encoding="utf-8-sig") as stream:
        for line in stream.read().splitlines():
            if not line.strip() or line.startswith("##"):
                continue
            found = re.match(r"(\d+)(?: \[[^\]]*\])?\t(.*)$", line)
            if not found:
                wrong.append("not understood (number, tab, translation): %s" % line[:80])
                continue
            n = int(found.group(1))
            if not 1 <= n <= len(rows):
                wrong.append("%d: there is no such number" % n)
                continue
            text = found.group(2).strip("\r")
            many = rows[n - 1][2] is not None
            said[n] = [_round(f.strip()) for f in text.split("||")] if many else _round(text)
    forms = i18n.PLURALS[code][0]
    for n, (about, source, many) in enumerate(rows, 1):
        if n not in said:
            wrong.append("%d: missing: %s" % (n, source[:60]))
            continue
        for problem in problems(code, source, many, said[n], forms):
            wrong.append("%d: %s: %s => %s" % (n, problem, source[:70], str(said[n])[:90]))
    return rows, said, wrong


_SCRIPT = {
    "zh-CN": r"[\u4e00-\u9fff]",
    "ja": r"[\u3040-\u30ff\u4e00-\u9fff]",
    "ko": r"[\uac00-\ud7a3]",
    "ru": r"[\u0400-\u04ff]",
    "hi": r"[\u0900-\u097f]",
    "ar": r"[\u0600-\u06ff]",
}


def _keys(text):
    """How many "&" of a menu's letters (&File) a text has; not "&&", "&nbsp;" or "R&D"."""
    return len(re.findall(r"&(?=\w)", re.sub(r"&&|&#?\w+;|[A-Z]&(?=[A-Z])", "", text)))


def problems(code, source, many, said, forms):
    """What a machine can see to be wrong with a translation."""
    out = []
    all_said = said if isinstance(said, list) else [said]
    if (many is not None) != isinstance(said, list):
        return ["a plural in the wrong shape"]
    if many is not None and len(said) != forms:
        out.append("%d forms, this language has %d" % (len(said), forms))
    wanted = set(_PLACE.findall(source)) | set(_PLACE.findall(many or ""))
    for text in all_said:
        if not text.strip():
            out.append("empty")
            continue
        have = set(_PLACE.findall(text))
        missing = wanted - have - ({"{n}"} if many is not None else set())
        if missing:
            out.append("%s is lost" % ", ".join(sorted(missing)))
        if have - wanted:
            out.append("%s does not exist here" % ", ".join(sorted(have - wanted)))
        if sorted(t.lower() for t in _TAG.findall(source)) != sorted(t.lower() for t in _TAG.findall(text)):
            out.append("the <tags> differ")
        if source.count("\n") != text.count("\n") or source.count("\t") != text.count("\t"):
            out.append("the line breaks (\\n) or tabs (\\t) differ")
        if _keys(source) != _keys(text):
            out.append("the & of the menu's letter")
        if source.count(";;") != text.count(";;") or (
            "(*." in source and sorted(re.findall(r"\*\.\w+", source)) != sorted(re.findall(r"\*\.\w+", text))
        ):
            out.append("a file window's list must keep its ;; and (*.xyz)")
        if (source[:1] == " ") != (text[:1] == " ") and code not in ("zh-CN", "ja"):
            out.append("the space at the beginning")
        if (source[-1:] == " ") != (text[-1:] == " ") and code not in ("zh-CN", "ja"):
            out.append("the space at the end")
        if "\ufffd" in text:
            out.append("a broken character")
        script = _SCRIPT.get(code)
        words = re.findall(r"[a-z]{3,}", _TAG.sub("", _PLACE.sub("", source)))
        if script and len(words) >= 3 and not re.search(script, text):
            out.append("not translated")
        if not script and len(words) >= 5 and text == source:
            out.append("not translated")
    return out


def _nameless(text):
    return _PLACE.sub("{}", text)


def _renamed(text, old, new):
    """A translation of `old` as one of `new`, the same English with other names in its {places}."""
    names = dict(zip(_PLACE.findall(old), _PLACE.findall(new)))
    return _PLACE.sub(lambda m: names.get(m.group(0), m.group(0)), text)


def take_in(code, folder):
    """Every finished file of a language into its .po files. What a machine sees to be wrong stays out. A text whose
    {places} were renamed since it was handed out is found again; one that was given a meaning since is not."""
    areas = load(code)
    entries = {e.key: e for all_of in areas.values() for e in all_of}
    nameless = {(e.about, _nameless(e.source), _nameless(e.many or "")): e for e in entries.values()}
    forms, taken, refused = i18n.PLURALS[code][0], 0, []
    for path in sorted(glob.glob(os.path.join(folder, code, "*.out"))):
        rows, said, _wrong = read_out(path, code)
        for n, text in said.items():
            about, source, many = rows[n - 1]
            entry = entries.get((about, source))
            if entry is None or entry.many != many:
                entry = nameless.get((about, _nameless(source), _nameless(many or "")))
                if entry is None or (entry.done and "fuzzy" not in entry.flags):
                    continue
                old, new = source + (many or ""), entry.source + (entry.many or "")
                text = [_renamed(t, old, new) for t in text] if isinstance(text, list) else _renamed(text, old, new)
                source, many = entry.source, entry.many
            bad = problems(code, source, many, text, forms)
            if bad:
                refused.append("%s %d: %s: %s" % (os.path.basename(path), n, bad[0], source[:60]))
                continue
            entry.said, entry.flags = text, [f for f in entry.flags if f != "fuzzy"]
            taken += 1
    save(code, areas)
    return taken, refused


# -- looking over ----------------------------------------------------------------------------------
def carry(code, rows):
    """The translations of mended English texts go to the new ones, as far as those have none. How many."""
    areas, n = load(code), 0
    known = {e.key: (where, e) for where, entries in areas.items() for e in entries}
    pair = lambda text: tuple(text) if isinstance(text, list) else (text, None)  # noqa: E731
    for old_about, old, about, new in rows:
        (old, old_many), (new, many) = pair(old), pair(new)
        where, entry = known.get((old_about, old), (None, None))
        there = known.get((about, new), (None, None))[1]
        if entry is None or not any(entry.said) or there is not None and any(there.said):
            continue
        names = (old + (old_many or ""), new + (many or ""))  # (a {place} with another name)
        said = [_renamed(v, *names) for v in entry.said] if isinstance(entry.said, list) else _renamed(entry.said, *names)
        if there is None:
            there = i18n_po.Entry(new, many, about, places=entry.places)
            areas[where].append(there)
            known[(about, new)] = (where, there)
        there.said = said
        n += 1
    save(code, areas)
    return n


def glossary(code):
    """[(English, translation, meaning, note)]"""
    with open(os.path.join(FOLDER, "glossary", code + ".csv"), encoding="utf-8-sig", newline="") as stream:
        return [tuple((row + [""] * 4)[:4]) for row in csv.reader(stream)][1:]


def mistakes(code):
    """What is wrong in a language's files, as a machine sees it: [a line for each]. The unit test wants none."""
    out, seen = [], {}
    forms = i18n.PLURALS[code][0]
    for path in sorted(glob.glob(os.path.join(FOLDER, code, "*.po"))):
        where = os.path.basename(path)[:-3]
        try:
            with open(path, encoding="utf-8-sig") as stream:
                entries = i18n_po.read(stream.read())
        except (ValueError, OSError) as exc:
            out.append("%s: cannot be read: %s" % (where, exc))
            continue
        head = entries[0].said if entries and not entries[0].source else ""
        if i18n.PLURALS[code][2].replace(" ", "") not in str(head).replace(" ", ""):
            out.append("%s: the line Plural-Forms at the top is not this language's: %s" % (where, i18n.PLURALS[code][2]))
        for e in entries:
            if not e.source:
                continue
            if e.key in seen:
                out.append("%s: is also in %s.po, only one of them counts: %s" % (where, seen[e.key], e.source[:90]))
            seen[e.key] = where
            if isinstance(e.said, list) and any(e.said) and not all(e.said):
                out.append("%s: a form is still empty (this language has %d): %s" % (where, forms, e.source[:90]))
            elif e.done:
                out += ["%s: %s: %s" % (where, p, e.source[:90]) for p in problems(code, e.source, e.many, e.said, forms)]
    return out


def other_words(code):
    """Texts that say a word of the glossary in another way: to look at, a person may know better."""
    terms, out = {}, []
    for english, said, _meaning, _note in glossary(code):
        terms.setdefault(english.strip().lower(), set()).add(said.strip().lower())
    for where, entries in load(code).items():
        for e in entries:
            wanted = terms.get(e.source.strip().lower().rstrip(":."))
            if wanted and e.done and isinstance(e.said, str) and not e.about:
                got = e.said.strip().lower().rstrip(":.\uff1a\u3002 ")
                if got not in wanted:
                    out.append("%s: the glossary says %s: %s => %s" % (where, "/".join(sorted(wanted)), e.source, e.said))
    return out


def stats():
    texts = languages.program_texts()
    print("%d texts, %d words" % (len(texts), sum(len(k[1].split()) for k in texts)))
    for code in CODES:
        done = {e.key for entries in load(code).values() for e in entries if e.done}
        n = sum(1 for k in texts if k in done)
        print("%-6s %6d translated, %6d not yet (%.1f %%)" % (code, n, len(texts) - n, 100.0 * n / max(1, len(texts))))


def main(what, rest):
    if what == "update":
        update(rest or CODES)
    elif what == "stats":
        stats()
    elif what == "lint":
        bad = 0
        for code in rest or CODES:
            rows = mistakes(code)
            bad += len(rows)
            for row in rows + other_words(code):
                print("%s: %s" % (code, row))
        return 1 if bad else 0
    elif what == "hand-out":
        only = rest[rest.index("--areas") + 1].split(",") if "--areas" in rest else None
        words = int(rest[rest.index("--words") + 1]) if "--words" in rest else 9000
        print("\n".join(hand_out(rest[0], rest[1], only, words)))
    elif what == "look":
        code = os.path.basename(os.path.dirname(os.path.abspath(rest[0])))
        rows, said, wrong = read_out(rest[0], code)
        print("%d of %d there" % (len(said), len(rows)))
        print("\n".join(wrong[:80]) or "nothing a machine can see is wrong")
        return 1 if wrong else 0
    elif what == "take-in":
        taken, refused = take_in(rest[0], rest[1])
        print("%s: %d taken in, %d refused" % (rest[0], taken, len(refused)))
        print("\n".join(refused[:40]))
    elif what == "carry":
        with open(rest[0], encoding="utf-8") as stream:
            rows = json.load(stream)
        for code in rest[1:] or CODES:
            print("%s: %d carried over" % (code, carry(code, rows)))
    else:
        print(languages.__doc__)
        return 2
    return 0
