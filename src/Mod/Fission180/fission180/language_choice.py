# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which language the window is in: Preferences > General > User Language, else the computer's (i18n.py has the texts).
The choice is Fission 180's own setting ("Language": a code such as "de", "" for the computer's); FreeCAD's windows get
the same language, where FreeCAD has it. Also here: whether a native speaker has looked a language over (its .po files
say so in their header), and a text in a language that the window is not in.

Before Fission 180 had other languages: a language chosen in FreeCAD's own Preferences (or in Fission 180's of then) is
kept, everybody else follows the computer, and Home says so once (language_ui.py). A language chosen in FreeCAD's own
Preferences later counts as well: FreeCAD's setting then differs from what Fission 180 last wrote there ("LanguageToldFreeCAD")."""

import os

from . import i18n, i18n_po

GROUP = "User parameter:BaseApp/Preferences/Mod/Fission180"  # no-tr
FREECAD_GROUP = "User parameter:BaseApp/Preferences/General"  # no-tr
# What a .po file's header says in the line X-Translation-State until somebody who grew up with the language has read
# the file and writes another state there. (language_ui.py shows it, in both languages.)
STATE_FIELD = "X-Translation-State"  # no-tr
UNCHECKED = "translated by AI, not yet checked by a native speaker"  # no-tr (language_ui.py marks it)
GUIDE = "https://github.com/Luca0422git/Fission-180/blob/develop/docs/fission180/languages.md"  # no-tr
# FreeCAD's own names of our languages (src/Gui/Language/Translator.cpp). It has no Hindi: its own windows stay English
# no-tr: begin
FREECAD_NAMES = {
    "en": "English",
    "es": "Spanish",
    "pt-BR": "Portuguese (Brazilian)",
    "fr": "French",
    "de": "German",
    "it": "Italian",
    "zh-CN": "Chinese (Simplified)",
    "ja": "Japanese",
    "ko": "Korean",
    "ru": "Russian",
    "hi": "English",
    "id": "Indonesian",
    "ar": "Arabic",
}
# no-tr: end


def _group(path):
    import FreeCAD

    return FreeCAD.ParamGet(path)


def _windows_name():
    """The language Windows shows its own windows in ("de_DE"), "" elsewhere. Asked directly: Qt puts the region
    format before it (QLocale::uiLanguages, qlocale.cpp: "put its name first"), so an English Windows with German
    dates and numbers would have started in German."""
    try:
        import ctypes
        import locale

        number = int(ctypes.windll.kernel32.GetUserDefaultUILanguage()) & 0xFFFF
        return from_windows(number, locale.windows_locale)
    except Exception:  # (not Windows: ctypes has no windll)
        return ""


def from_windows(number, table):
    """The name of a Windows language number, or of its language in the main country (0x580A, Latin American
    Spanish, is not in Python's table)."""
    return table.get(number) or table.get(0x0400 | (number & 0x03FF)) or ""


def _system_names():
    """The languages the person's computer is set to, the first one first."""
    name = _windows_name()
    if name:
        return [name]
    try:
        from PySide import QtCore

        names = [str(n) for n in QtCore.QLocale.system().uiLanguages()]
        if names:
            return names
    except Exception:
        pass
    return [os.environ.get(k, "") for k in ("LC_ALL", "LC_MESSAGES", "LANG")]


def _offered(names=None):
    """The language of ours for the computer's, "" when it is not offered."""
    names = _system_names() if names is None else names
    names = [n for n in names if n and n.split(".")[0] not in ("C", "POSIX")]
    return i18n.match(names[0]) if names else ""


def of_system(names=None):
    """The language of ours for the computer's: its first language decides (a person whose first one is not offered
    gets English, not the second of a list that Windows filled by itself). Another country's Spanish or Portuguese is
    read without trouble; Traditional Chinese gets English: its readers are not at home in Simplified characters nor
    in the mainland's technical words, and can still choose it in the list."""
    return _offered(names) or "en"


def chosen():
    """The code chosen in Preferences, "" when the computer's language is followed."""
    code = _group(GROUP).GetString("Language", "")
    return code if code in i18n.LANGUAGES else ""


def from_freecad():
    """The language of ours chosen in FreeCAD's own Preferences, "" when what stands there is Fission 180's own doing,
    nothing, or a language Fission 180 does not have (FreeCAD's windows then keep it)."""
    name = _group(FREECAD_GROUP).GetString("Language", "")
    if not name or name == _group(GROUP).GetString("LanguageToldFreeCAD", ""):
        return ""
    for code, theirs in FREECAD_NAMES.items():
        if name == theirs:  # ("English" is the first: a choice of Hindi is never read back from it)
            return code
    return "es" if name.startswith("Spanish") else "pt-BR" if name == "Portuguese" else ""


def now():
    """The language a start would take: the newest choice, else the computer's."""
    return from_freecad() or chosen() or of_system()


def choose(code):
    """Keep a person's choice (from the next start on). "": the computer's language, whatever it is then."""
    _keep(code)
    _tell_or_leave(code, True)
    _group(GROUP).SetString("LanguageSaid", code or of_system())  # (they know: nothing to say at the next start)


def _keep(code):
    group = _group(GROUP)
    if code:
        group.SetString("Language", code)
    else:
        group.RemString("Language")


def _tell_or_leave(code, chosen_now=False):
    """FreeCAD's windows: the choice `code`, or with "" the computer's language. A computer in a language that only
    FreeCAD has (Polish) keeps FreeCAD's windows in it."""
    group, theirs = _group(GROUP), _group(FREECAD_GROUP)
    name = theirs.GetString("Language", "")
    if not chosen_now and name and name != group.GetString("LanguageToldFreeCAD", ""):
        return  # (chosen in FreeCAD, and not one of ours)
    if code or _offered():
        tell_freecad(code or _offered())
    elif name:
        theirs.RemString("Language")
        group.RemString("LanguageToldFreeCAD")


def tell_freecad(code):
    """FreeCAD's own windows in the same language."""
    group, name = _group(FREECAD_GROUP), FREECAD_NAMES.get(code, "English")
    if group.GetString("Language", "") != name:
        group.SetString("Language", name)
    _group(GROUP).SetString("LanguageToldFreeCAD", name)


def at_start():
    """The language of this start (Init.py asks, before FreeCAD reads its own). Without a window (scripts, the AI
    connector's own FreeCAD, tests): English, which every text is in inside the program anyway."""
    import FreeCAD

    if FreeCAD.ConfigGet("RunMode") != "Gui":
        return "en"
    code = now()
    if from_freecad():
        _keep(code)
        tell_freecad(code)
    else:
        _tell_or_leave(chosen())  # (the computer's language may be another one than at the last start)
    return code


# -- what Home says at the first start in another language ------------------------------------------
def to_say():
    """The code of this start's language when nobody has said yet that Fission 180 is in it, else ""."""
    code = i18n.language()
    if code == "en" or code not in i18n.LANGUAGES or not i18n.files(code):
        return ""
    return "" if _group(GROUP).GetString("LanguageSaid", "") == code else code


def said():
    _group(GROUP).SetString("LanguageSaid", i18n.language())


# -- the languages' files ---------------------------------------------------------------------------
def unchecked(code):
    """True while a file of this language has not been read by a native speaker (a file that does not say: not)."""
    where = os.path.join(i18n.folder(), code)
    if code == "en" or not os.path.isdir(where):
        return False
    for name in sorted(os.listdir(where)):
        if name.endswith(".po"):
            try:
                if i18n_po.header(os.path.join(where, name)).get(STATE_FIELD, UNCHECKED) == UNCHECKED:
                    return True
            except Exception:
                return True
    return False


_other = {"code": None, "texts": {}}


def said_in(code, text, **values):
    """How `text` (English) reads in a language that the window need not be in, "" when it is not translated."""
    if code == "en":
        return i18n.fill(text, values)
    if _other["code"] != code:
        texts = {}
        for path in i18n.files(code):
            try:
                texts.update(i18n_po.texts(path))
            except Exception:
                pass  # (i18n says it, when that language is the window's)
        _other.update(code=code, texts=texts)
    found = _other["texts"].get(("", text))
    return i18n.fill(found, values) if isinstance(found, str) else ""


def name_of(code):
    """How the list calls a language: "Deutsch (German)", "English"."""
    own, name, _rtl = i18n.LANGUAGES[code]
    return own if own == name else "%s (%s)" % (own, name)
