# SPDX-License-Identifier: LGPL-2.1-or-later
"""The fonts of the window's language, in one place (docs/fission180/dev/languages-pictures.md, "Fonts").

Fission 180's own fonts (Chakra Petch, Orbitron) and the system's have Latin letters only, or not every script; Qt then
takes the first font it finds that has a character. For Chinese that is often a Japanese one, whose shapes of the same
characters are not the Chinese ones, and where no font has it a box is drawn. So every font name the program uses gets
the language's own list behind it (QFont.insertSubstitutions: it also counts for style sheets and painted text).

A computer without any font for the language (a bare Linux) gets a font we bring where it is small (Hindi, Russian,
Arabic). Chinese, Japanese and Korean fonts are 5 to 20 MB each: there the window stays English for this start and says
which package to install, as nobody could read boxes, nor find the setting to go back."""

import os

from . import ROOT, log, warn

# no-tr: begin
# what each computer has, best first: Windows, macOS, Linux (and Android)
LISTS = {
    "zh-CN": (
        "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Noto Sans SC", "Source Han Sans SC",
        "Source Han Sans CN", "WenQuanYi Micro Hei", "WenQuanYi Zen Hei", "SimHei", "SimSun", "Droid Sans Fallback",
    ),
    "ja": (
        "Yu Gothic UI", "Meiryo UI", "Yu Gothic", "Meiryo", "Hiragino Sans", "Noto Sans CJK JP", "Noto Sans JP",
        "Source Han Sans", "IPAexGothic", "IPAPGothic", "IPAGothic", "TakaoPGothic", "VL PGothic", "MS PGothic",
    ),
    "ko": (
        "Malgun Gothic", "Apple SD Gothic Neo", "Noto Sans CJK KR", "Noto Sans KR", "Source Han Sans K", "NanumGothic",
        "NanumBarunGothic", "UnDotum", "Baekmuk Dotum", "Gulim",
    ),
    "hi": ("Nirmala UI", "Mangal", "Kohinoor Devanagari", "Noto Sans Devanagari UI", "Noto Sans Devanagari", "Lohit Devanagari"),
    "ar": ("Segoe UI", "Tahoma", "Geeza Pro", "Noto Sans Arabic UI", "Noto Sans Arabic", "Noto Naskh Arabic", "DejaVu Sans"),
    "ru": ("Segoe UI", "Noto Sans", "DejaVu Sans", "Liberation Sans"),
}
LISTS["xr"] = LISTS["ar"]
# letters a font of the language must have
SAMPLES = {
    "zh-CN": "简体设计图边直骨", "ja": "日本語設計ひらカナ直", "ko": "한국어설계뷁", "hi": "हिन्दीडिज़ाइन", "ar": "العربيةتصميم", "ru": "Чертёжъ",
}
OURS = {"hi": "NotoSansDevanagari-Regular.ttf", "ar": "DejaVuSans.ttf", "ru": "DejaVuSans.ttf"}
FORGET = "ChakraPetch-Medium.ttf"  # (any small one)
PACKAGES = {"zh-CN": "fonts-noto-cjk", "ja": "fonts-noto-cjk", "ko": "fonts-noto-cjk", "hi": "fonts-noto-core", "ar": "fonts-noto-core", "ru": "fonts-dejavu"}
# every name the program's fonts are asked for by: our own, the systems' usual ones, the general ones
NAMES = (
    "Chakra Petch", "Orbitron", "Segoe UI", "MS Shell Dlg 2", "Sans Serif", "sans-serif", "Monospace", "monospace", "Consolas",
    "Courier New", "DejaVu Sans", "DejaVu Sans Mono", "Arial", "Helvetica", "Noto Sans", "Ubuntu", "Cantarell", "Inter", "Roboto",
    "osifont",  # (the lettering of a drawing's sheet)
)
# no-tr: end
_state = {"lacking": "", "ours": {}, "sheet": set()}


def apply(code):
    """The fonts for the window's language, before its first widget. False: this computer cannot show it."""
    if code not in LISTS:
        return True
    try:
        from .compat import QtGui, QtWidgets

        here = families(code)
        app = QtWidgets.QApplication.instance()
        used = [app.font().family()] if app is not None else []
        used += [QtGui.QFontInfo(QtGui.QFont()).family()]
        used += [QtGui.QFontDatabase.systemFont(kind).family() for kind in (QtGui.QFontDatabase.FixedFont, QtGui.QFontDatabase.TitleFont)]
        for name in dict.fromkeys(n for n in list(NAMES) + used if n):
            QtGui.QFont.insertSubstitutions(name, [n for n in here if n != name])
        _forget()
        if not drawable(SAMPLES.get(code, "")):
            _state["lacking"] = code
            warn("no font here has the letters of %s: install the package %s (or its like)" % (code, PACKAGES.get(code, "")))
            return False
        log("fonts for %s: %s" % (code, ", ".join(here[:3]) or "the system's"))
    except Exception as exc:
        warn("fonts for %s: %s" % (code, exc))
    return True


def _forget():
    """Qt keeps what it found for a font that was used before (by FreeCAD's start picture for one) until the program's
    fonts change."""
    from .compat import QtGui

    QtGui.QFontDatabase.removeApplicationFont(QtGui.QFontDatabase.addApplicationFont(os.path.join(ROOT, "fonts", FORGET)))


def families(code):
    """The fonts for a language that this computer has, best first; where it has none, the one we bring."""
    from .compat import QtGui

    have = set(QtGui.QFontDatabase.families())
    here = [n for n in LISTS.get(code, ()) if n in have]
    if not here and code in OURS:
        if code not in _state["ours"]:
            ident = QtGui.QFontDatabase.addApplicationFont(os.path.join(ROOT, "fonts", OURS[code]))
            _state["ours"][code] = list(QtGui.QFontDatabase.applicationFontFamilies(ident)) if ident >= 0 else []
        here = list(_state["ours"][code])
    return here


def codes_of(text, window="en"):
    """The languages whose fonts a text needs, the likeliest first ([]: Latin, Greek, Cyrillic letters only). Chinese
    characters alone do not say whose they are: the window's language does, else Chinese."""
    han = kana = hangul = False
    found = []
    for char in text:
        n = ord(char)
        if n < 0x0590:
            continue
        if 0x0590 <= n < 0x0780 or 0xFB50 <= n < 0xFE00 or 0xFE70 <= n < 0xFEFF:
            found.append("ar")
        elif 0x0900 <= n < 0x0980 or 0xA8E0 <= n < 0xA900:
            found.append("hi")
        elif 0x3040 <= n < 0x3100 or 0x31F0 <= n < 0x3200 or 0xFF66 <= n < 0xFFA0:
            kana = True
        elif 0x1100 <= n < 0x1200 or 0x3130 <= n < 0x3190 or 0xAC00 <= n < 0xD7B0:
            hangul = True
        elif 0x2E80 <= n < 0x3040 or 0x3200 <= n < 0xA000 or 0xF900 <= n < 0xFB00 or 0xFF00 <= n < 0xFFF0 or n >= 0x20000:
            han = True
    if han or kana or hangul:
        east = ["ja"] if kana else ["ko"] if hangul else [window] if window in ("zh-CN", "ja", "ko") else []
        found += east + [c for c in ("zh-CN", "ja", "ko") if c not in east]
    return list(dict.fromkeys(found))


def behind_sheet(code):
    """The language's fonts behind a drawing's lettering, whatever the window's language: for letters typed on a sheet on
    a computer that has no font for them but ours."""
    from .compat import QtGui

    if code not in OURS or code in _state["sheet"]:
        return
    _state["sheet"].add(code)
    if not any(n in set(QtGui.QFontDatabase.families()) for n in LISTS[code]):
        QtGui.QFont.insertSubstitutions("osifont", families(code))
    if code == "hi":
        # TechDraw ends a note with a space in the program's own font: it was a black square. ("Sans Serif" is no font
        # but a name for one. That one stays the first, or every text of the window would be in the Hindi font)
        usual = QtGui.QFont()
        real = QtGui.QFontInfo(usual).family()
        QtGui.QFont.insertSubstitutions(usual.family(), [n for n in (real,) if n != usual.family()] + families(code))
    _forget()


def drawable(text, font=None):
    """Whether Qt draws every letter of `text`, from whatever font it finds."""
    from .compat import QtGui

    if not text:
        return True
    layout = QtGui.QTextLayout(text, font or QtGui.QFont())
    layout.beginLayout()
    layout.createLine()
    layout.endLayout()
    runs = layout.glyphRuns()
    return bool(runs) and not any(boxes(run) for run in runs)


def boxes(run):
    """A glyph run with a box in it: a letter its font does not have, or no font at all (Qt then draws every letter as
    a box of its own; asking such a "font" for its name crashes Qt 6.8)."""
    return 0 in run.glyphIndexes() or not run.rawFont().fontTable("cmap").size()


def stay_english():
    """This start is in English, FreeCAD's own windows too. The person's choice stays kept: with a font it counts."""
    from . import i18n

    i18n.use("en")
    try:
        import FreeCADGui as Gui

        Gui.setLocale("English")
    except Exception as exc:
        warn("FreeCAD's windows in English: %s" % exc)


def lacking():
    """What Home says when the chosen language could not be shown for want of a font, or "". In English, as the window."""
    code = _state["lacking"]
    if not code:
        return ""
    from . import i18n

    return "This computer has no font for %s, so Fission 180 stays in English. Install the package %s and start it again." % (  # no-tr
        i18n.LANGUAGES.get(code, ("", code))[1],
        PACKAGES.get(code, ""),
    )
