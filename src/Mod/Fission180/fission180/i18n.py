# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180 in other languages (docs/fission180/languages.md). Pure Python.

    tr("Pick a face of {body}.", body=name)              a whole sentence, with named places
    trn("{n} face picked", "{n} faces picked", n)        one or many of something
    tfmt("<b>{title}</b>", title=text)                    texts put together that hold no words of their own
    tjoin(", ", texts)                                   the same as ", ".join(texts)

What these give back IS the English text: a str that is equal to it, sorts, hashes, compares and is written to a
file as it. Its translation travels along in `.shown`, and only the places where a text reaches the screen ask
for it (i18n_qt.py teaches Qt's own widgets to). So nothing in the program ever works with a translated word:
designs, scripts, logs, the AI tools and every comparison (operation == "Join") hold English in every language,
and a design made in one language is the same file in any other. What goes wrong with a text's translation on its
way shows English, never a changed design.

In English these give back plain strings and i18n_qt changes nothing."""

import os
import re
import sys

from . import i18n_bidi

# code: (its name as its speakers write it, its English name, right to left)
LANGUAGES = {
    "en": ("English", "English", False),
    "es": ("Español", "Spanish", False),
    "pt-BR": ("Português (Brasil)", "Portuguese (Brazil)", False),
    "fr": ("Français", "French", False),
    "de": ("Deutsch", "German", False),
    "it": ("Italiano", "Italian", False),
    "zh-CN": ("简体中文", "Chinese (Simplified)", False),
    "ja": ("日本語", "Japanese", False),
    "ko": ("한국어", "Korean", False),
    "ru": ("Русский", "Russian", False),
    "hi": ("हिन्दी", "Hindi", False),
    "id": ("Bahasa Indonesia", "Indonesian", False),
    "ar": ("العربية", "Arabic", True),
}
# For tests: every text in accents, brackets and a third longer ("[Éxtrüdé···]"), so that a text nobody marked,
# one glued together and one cut off are seen at a glance; and the same from right to left.
PSEUDO = "xx"
PSEUDO_RTL = "xr"

_state = {"code": None, "catalog": None, "plurals": {}, "templates": None, "abouts": None, "round": 0, "bad": set()}


# -- which form a number takes ---------------------------------------------------------------------
def _ru(n):
    if n % 10 == 1 and n % 100 != 11:
        return 0
    return 1 if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else 2


def _ar(n):
    if n < 3:
        return n
    return 3 if 3 <= n % 100 <= 10 else (4 if n % 100 >= 11 else 5)


def _whole(n):
    """The number as a whole one, or None (1.5 faces take another form than 1)."""
    n = abs(float(n))
    return int(n) if n == int(n) else None


# code: (how many forms, which one n takes, the same as a .po file's header says it)
_ONE = (1, lambda n: 0, "nplurals=1; plural=0;")
_NOT_ONE = (2, lambda n: int(n != 1), "nplurals=2; plural=(n != 1);")
_OVER_ONE = (2, lambda n: int(n > 1), "nplurals=2; plural=(n > 1);")
PLURALS = {
    "es": _NOT_ONE,
    "de": _NOT_ONE,
    "it": _NOT_ONE,
    "pt-BR": _OVER_ONE,
    "fr": _OVER_ONE,
    "hi": _OVER_ONE,
    "zh-CN": _ONE,
    "ja": _ONE,
    "ko": _ONE,
    "id": _ONE,
    "ru": (
        3,
        _ru,
        "nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<12 || n%100>14) ? 1 : 2);",
    ),
    "ar": (
        6,
        _ar,
        "nplurals=6; plural=(n==0 ? 0 : n==1 ? 1 : n==2 ? 2 : n%100>=3 && n%100<=10 ? 3 : n%100>=11 ? 4 : 5);",
    ),
}
# the form of 1.5 (the others: that of the whole number in it, as in French "1,5 face")
_BROKEN = {"es": 1, "de": 1, "it": 1, "hi": 1, "ru": 1, "ar": 5}


def plural_form(code, n):
    """Which of a language's forms goes with n (0 when it cannot be told)."""
    forms, rule = PLURALS[code][:2]
    try:
        whole = _whole(n)
        if whole is None:
            return min(_BROKEN[code], forms - 1) if code in _BROKEN else rule(int(abs(float(n))))
        return rule(whole)
    except (TypeError, ValueError, OverflowError):
        return forms - 1  # (no number: "many", infinite: the last form is the one for many)


# -- the text --------------------------------------------------------------------------------------
_PLACE = re.compile(r"\{(\w+)\}")


def _filled(pattern, values, screen):
    if not values:
        return pattern
    if screen and right_to_left():  # (each filled-in piece keeps its own order: "20 mm", "-5", a path)
        return i18n_bidi.filled(pattern, {k: _both(v if isinstance(v, str) else str(v), True) for k, v in values.items()})

    def one(found):
        name = found.group(1)
        if name not in values:
            return found.group()
        value = values[name]
        if not isinstance(value, str):
            value = str(value)  # (an error whose words are a Text: that Text)
        if isinstance(value, Text):
            return value.shown if screen else value.english
        return value

    return _PLACE.sub(one, pattern)


def fill(pattern, values):
    """`pattern` with its {places} filled, as a plain string."""
    return _filled(pattern, values, True)


def _both(value, screen):
    """`value` with every Text in it as English or as shown (what a str method takes)."""
    if isinstance(value, Text):
        return value.shown if screen else value.english
    if isinstance(value, tuple):
        return tuple(_both(v, screen) for v in value)
    if isinstance(value, dict):
        return {k: _both(v, screen) for k, v in value.items()}
    return value


class Text(str):
    """An English text that knows how it reads in the language of the window."""

    __slots__ = ("_show", "_seen")

    def __new__(cls, english, show):
        self = str.__new__(cls, english)
        self._show = show  # what makes the translation, asked when it is needed: tables are read before a language is
        self._seen = None
        return self

    @property
    def english(self):
        return str.__str__(self)

    @property
    def shown(self):
        seen = self._seen
        if seen is None or seen[0] != _state["round"]:
            try:
                text = str(self._show())
            except Exception as exc:  # (a translation with a %s too few, ...: the English, never an error)
                _bad(self.english, exc)
                text = self.english
            language()
            seen = self._seen = (_state["round"], text)
        return seen[1]

    def __str__(self):  # (str(error) keeps the translation of the error's text)
        return self

    def __reduce_ex__(self, protocol):  # (anything written to a file or another program is the English)
        return (str, (self.english,))

    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self

    def __add__(self, other):
        if not isinstance(other, str):
            return NotImplemented
        return Text(self.english + _both(other, False), lambda: self.shown + _both(other, True))

    def __radd__(self, other):
        if not isinstance(other, str):
            return NotImplemented
        return Text(_both(other, False) + self.english, lambda: _both(other, True) + self.shown)

    def __mod__(self, values):
        return Text(
            self.english % _both(values, False), lambda: self.shown % _both(values, True)
        )

    def __rmod__(self, pattern):  # ("<b>%s</b>" % text; with several values: tfmt)
        if not isinstance(pattern, str):
            return NotImplemented
        return Text(_both(pattern, False) % self.english, lambda: _both(pattern, True) % self.shown)

    def __mul__(self, times):
        return Text(self.english * times, lambda: self.shown * times)

    __rmul__ = __mul__

    def __getitem__(self, part):
        """A cut that means the same in every language keeps the translation: the first letter, all but the first or
        the last one, the first 40 of a long text. Any other place in the text is the English's own: plain."""
        whole = self.english
        cut = whole[part]
        if part == 0 or isinstance(part, slice) and part.step is None:
            first, last = (0, 1) if part == 0 else (part.start or 0, part.stop)
            if first == 0 and (last is None or last >= len(whole)):
                return self
            if (first == 0 and (last in (1, -1) or last >= 20)) or (first == 1 and last in (None, -1)):
                return Text(cut, lambda: self.shown[part])
        return cut

    def join(self, texts):
        return tjoin(self, texts)

    def format_map(self, values):
        return self.format(**values)

    def _pieces(self, ours, method, args):
        """The parts a text is cut into, each with its translation when that falls into as many."""
        theirs = []

        def cut():
            if not theirs:
                theirs.append(getattr(self.shown, method)(*_both(args, True)))
            return theirs[0]

        def one(i, text):
            return Text(text, lambda: cut()[i] if len(cut()) == len(ours) else text)

        return type(ours)(one(i, text) for i, text in enumerate(ours))


def _same_on_both(name):
    plain = getattr(str, name)

    def method(self, *args, **kwargs):
        return Text(
            plain(self.english, *_both(args, False), **_both(kwargs, False)),
            lambda: plain(self.shown, *_both(args, True), **_both(kwargs, True)),
        )

    method.__name__ = name
    return method


def _cut_on_both(name):
    plain = getattr(str, name)

    def method(self, *args, **kwargs):
        args += tuple(kwargs[k] for k in ("sep", "maxsplit", "keepends") if k in kwargs)
        return self._pieces(plain(self.english, *_both(args, False)), name, args)

    method.__name__ = name
    return method


# What stays plain is what compares (casefold, find, startswith, ...) and what goes to a file (encode)
for _name in (
    "replace strip lstrip rstrip upper lower capitalize title swapcase expandtabs center ljust rjust "
    "removeprefix removesuffix translate format"
).split():
    setattr(Text, _name, _same_on_both(_name))
for _name in "split rsplit splitlines partition rpartition".split():
    setattr(Text, _name, _cut_on_both(_name))


def pair(english, shown):
    """A Text whose translation is known already."""
    return Text(english, lambda: shown)


def shown(text):
    """How a text reads on the screen: for the places that hand a text to something Fission 180 did not teach
    (a model's data(), FreeCAD's own C++ code). Lists and tuples too."""
    if isinstance(text, Text):
        return i18n_bidi.ordered(text.shown) if right_to_left() else text.shown
    if isinstance(text, (list, tuple)):
        return type(text)(shown(t) for t in text)
    return text


def english(text):
    """The English of a text, as a plain string."""
    return text.english if isinstance(text, Text) else text


# -- what the program calls ------------------------------------------------------------------------
def tr(text, /, about="", **values):
    """`text` (English, a whole sentence or a whole label) for a person to read. `values` fill its {places}.
    `about` tells two meanings of one English word apart ("Draft" the command, "Draft" the sketchy print)."""
    if language() == "en":
        return _filled(text, values, False)
    return Text(_filled(text, values, False), lambda: _filled(_found(text, about), values, True))


def trn(one, many, n, /, about="", **values):
    """The text for one of something, or for many: "{n} face", "{n} faces". Languages with more forms have them
    in their file."""
    values.setdefault("n", n)
    text = one if n == 1 else many
    if language() == "en":
        return _filled(text, values, False)
    return Text(
        _filled(text, values, False), lambda: _filled(_found_plural(one, many, n, about), values, True)
    )


def tfmt(pattern, /, **values):
    """Texts put into a pattern that has no words of its own ("<b>{title}</b>", "{name}: {value}")."""
    if language() == "en":
        return _filled(pattern, values, False)
    return Text(_filled(pattern, values, False), lambda: _filled(pattern, values, True))


def tjoin(separator, texts):
    """separator.join(texts), their translations kept."""
    texts = [t for t in texts]
    if language() == "en" or not any(isinstance(t, Text) for t in (separator, *texts)):
        return english(separator).join(texts)
    return Text(
        english(separator).join(english(t) for t in texts),
        lambda: shown(separator).join(i18n_bidi.piece(shown(t)) if right_to_left() else shown(t) for t in texts),
    )


def known_text(text):
    """A text that only its English is left of (read from a design's property, sent by another program) with its
    translation again, if there is one; `text` itself when there is none. Never for a name a person gave."""
    if language() == "en" or isinstance(text, Text) or not isinstance(text, str) or not text:
        return text
    if is_pseudo():
        return tr(text)
    about = _abouts().get(text)
    if about is not None:
        return tr(text, about=about)
    rows = _templates().get(text[:4], ())
    for i, source in enumerate(rows):
        if isinstance(source, str):  # (a pattern is made when it is first asked for: there are thousands)
            source = rows[i] = (_pattern(source), source)
        found = source[0].fullmatch(text)
        if found:
            return tr(source[1], about=_abouts().get(source[1]) or "", **found.groupdict())
    from . import saved_words

    return saved_words.counted(text) or text


# -- the languages' files --------------------------------------------------------------------------
def language():
    """The language of the window ("en", "de", ...), settled once per start."""
    if _state["code"] is None:
        use(_chosen())
    return _state["code"]


def _intern(text, intern=sys.intern):
    """sys.intern(), which refuses every kind of str but str itself (Python 3.11's pathlib calls it)."""
    return intern(text.english if isinstance(text, Text) else text)


def use(code):
    """Show the texts in this language from now on (the start, and tests). None: ask again."""
    known_code = code in LANGUAGES or code in (PSEUDO, PSEUDO_RTL)
    _state.update(
        code=code if known_code or code is None else "en",
        catalog=None, plurals={}, templates=None, abouts=None, round=_state["round"] + 1, bad=set(),
    )
    if _state["code"] not in (None, "en"):
        sys.intern = _intern


def is_pseudo():
    return language() in (PSEUDO, PSEUDO_RTL)


def right_to_left():
    code = language()
    return code == PSEUDO_RTL or LANGUAGES.get(code, ("", "", False))[2]


def match(name):
    """The language of ours for a system's or FreeCAD's name of one ("de_AT", "pt", "zh-Hans-CN"); "" for none."""
    parts = re.split(r"[-_.@]", str(name or ""))
    first = parts[0].lower()
    if first == "zh":  # (traditional Chinese is another language to read: not offered yet)
        rest = {p.lower() for p in parts[1:]}
        return "" if rest & {"tw", "hk", "mo", "hant"} else "zh-CN"
    if first == "pt":
        return "pt-BR"
    if first == "in":  # (Indonesian's old code)
        return "id"
    return first if first in LANGUAGES else ""


def _chosen():
    asked = os.environ.get("FISSION180_LANGUAGE")
    if asked:
        return asked
    try:
        from . import language_choice

        return language_choice.at_start()
    except Exception:  # (no FreeCAD here: a unit test, a program of its own)
        return "en"


def folder():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "languages")


def own_folder():
    """Where a person's own corrections lie (they win over the program's files), or ""."""
    try:
        import FreeCAD

        return os.path.join(FreeCAD.getUserAppDataDir(), "languages")
    except Exception:
        return ""


def files(code):
    """The .po files of a language, the ones that win last."""
    found = []
    for place in (folder(), own_folder()):
        where = os.path.join(place, code) if place else ""
        if where and os.path.isdir(where):
            found += [os.path.join(where, n) for n in sorted(os.listdir(where)) if n.endswith(".po")]
    return found


def _catalog():
    """{(about, English): translation} of the window's language; the texts for one or many: _state["plurals"]."""
    if _state["catalog"] is None:
        from . import i18n_po

        texts, plurals = {}, {}
        code = _state["code"]
        if code not in ("en", PSEUDO, PSEUDO_RTL):
            for path in files(code):
                try:
                    broken = []
                    for key, said in i18n_po.texts(path, broken).items():
                        (plurals if isinstance(said, list) else texts)[key] = said
                    if broken:
                        _log("languages: %s: %d texts skipped (%s)" % (path, len(broken), broken[0]))
                except Exception as exc:
                    _log("languages: %s could not be read: %s" % (path, exc))
        _state.update(catalog=texts, plurals=plurals)
    return _state["catalog"]


def _fits(said, places, more=()):
    """A translation has the places its English has: one without {file} would hide what the text is about."""
    return set(_PLACE.findall(said)) | set(more) == places | set(more)


def _bad(text, why):
    """Say once that a translation is not used."""
    if text not in _state["bad"]:
        _state["bad"].add(text)
        _log("languages: the translation of %r is not used: %s" % (text[:80], why))


def _found(text, about):
    if is_pseudo():
        return pseudo(text)
    for key in ((about, text), ("", text)):
        found = _catalog().get(key) or (_state["plurals"].get(key) or [""])[0]
        if found:
            if _fits(found, set(_PLACE.findall(text))):
                return found
            _bad(text, "other {places}")
            return text
    return text


def _found_plural(one, many, n, about):
    ours = one if n == 1 else many
    if is_pseudo():
        return pseudo(ours)
    _catalog()
    found = _state["plurals"].get((about, one)) or _state["plurals"].get(("", one))
    if found and language() in PLURALS:
        form = found[min(plural_form(language(), n), len(found) - 1)]
        # ("one face" may be said without the number)
        if form and _fits(form, set(_PLACE.findall(many)), ("n",)):
            return form
        _bad(one, "other {places}")
    return ours


def _abouts():
    """{English: its `about`} of the texts known: "" where there is one without."""
    if _state["abouts"] is None:
        found = {}
        for about, source in list(_catalog()) + list(_state["plurals"]):
            if not about or source not in found:
                found[source] = about
        _state["abouts"] = found
    return _state["abouts"]


def _templates():
    """{the first 4 letters: [the text, or (its pattern, the text)]} of every text with places, for known_text()."""
    if _state["templates"] is None:
        rows = {}
        for source in sorted(_abouts(), key=lambda text: -len(text)):
            places = _PLACE.findall(source)
            if not places or len(source.split("{", 1)[0]) < 4 or len(set(places)) != len(places):
                continue
            rows.setdefault(source[:4], []).append(source)
        _state["templates"] = rows
    return _state["templates"]


def _pattern(source):
    pattern, at = "", 0
    for found in _PLACE.finditer(source):
        pattern += re.escape(source[at : found.start()]) + "(?P<%s>.+?)" % found.group(1)
        at = found.end()
    return re.compile(pattern + re.escape(source[at:]), re.S)


def _log(text):
    try:
        import FreeCAD

        FreeCAD.Console.PrintWarning("[Fission 180] %s\n" % text)
    except Exception:
        pass


# -- the language for tests ------------------------------------------------------------------------
_ACCENTS = str.maketrans("AEIOUYCNaeiouycn", "ÅÉÎÖÛÝÇÑåéîöûýçñ")
_KEEP = re.compile(r"\{\w+\}|<[^<>]*>|&[a-zA-Z]+;|&#\d+;|\*\.\w+|\([^()]*\*\.[^()]*\)|https?://\S+")


def pseudo(text):
    out, at = [], 0
    for found in _KEEP.finditer(text):
        out += [text[at : found.start()].translate(_ACCENTS), found.group()]
        at = found.end()
    out.append(text[at:].translate(_ACCENTS))
    words = "".join(out)
    if language() == PSEUDO_RTL:
        return "\u200f[\u202b%s\u202c%s]\u200f" % (words, "·" * max(1, len(text) // 3))
    return "[%s%s]" % (words, "·" * max(1, len(text) // 3))


def unpseudo(text):
    """The English of a file written for people in the language for tests (the tests read it)."""
    out, opened = [], []
    for letter in text:
        if letter == "]" and opened:
            at = opened.pop()
            if out[-1] == "·":
                while out[-1] == "·":
                    out.pop()
                out[at] = ""
                continue
        elif letter == "[":
            opened.append(len(out))
        out.append(letter)
    back = {theirs: ours for ours, theirs in _ACCENTS.items()}
    return re.sub("[\u202a-\u202e]", "", i18n_bidi.plain("".join(out).translate(back)))
