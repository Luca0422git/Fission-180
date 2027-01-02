# SPDX-License-Identifier: LGPL-2.1-or-later
"""Finding a name by what a person types, in every language. Pure Python, no FreeCAD/Qt.

    fits("abrundung innen", label, group)      every word typed is in one of the texts, in any order
    fold("Ünïçode")                            a text as it is compared

A text is found by its translation and by its English (i18n.Text). Case and accents do not count, nor does what a
keyboard makes easy to leave out: ü is found as u and as ue, ß as ss, ё as е; Hindi without its dots (फ़ फ, हिन्दी हिंदी);
Arabic without vowel signs and hamzas, ة as ه, with or without the article ال; hiragana for katakana, full width for
half width; Korean by the syllable still being typed, by its first letters alone (ㅅㅋㅊ for 스케치) and whatever is
written together or apart."""

import re
import unicodedata
from functools import lru_cache

from .i18n import Text, english, known_text, language

# accents (Latin, Cyrillic), Arabic's vowel signs and hamzas on a letter, Hindi's nukta; signs that show nothing
_MARKS = re.compile(
    "[\u0300-\u036f\u0610-\u061a\u0621\u0640\u064b-\u065f\u0670\u06d6-\u06ed\u093c\u200b-\u200f\u202a-\u202e\u2060-\u2069]"
)
_LETTERS = {
    **dict(zip("øđłıæœ’‘ʼ", ("o", "d", "l", "i", "ae", "oe", "'", "'", "'"))),
    **{"ٱ": "ا", "ى": "ي", "ة": "ه", "ی": "ي", "ک": "ك", "ँ": "ं"},
    **{chr(first + n): str(n) for first in (0x0660, 0x06F0, 0x0966) for n in range(10)},  # Arabic, Hindi digits
    **{chr(n): chr(n - 0x60) for n in range(0x30A1, 0x30F7)},  # katakana: hiragana
}
# the last letters of Korean syllables, as first letters: 솔 is found in 소리 while the ㅣ is still to come
_FIRST = "ᄀ ᄁ ᄀᄉ ᄂ ᄂᄌ ᄂᄒ ᄃ ᄅ ᄅᄀ ᄅᄆ ᄅᄇ ᄅᄉ ᄅᄐ ᄅᄑ ᄅᄒ ᄆ ᄇ ᄇᄉ ᄉ ᄊ ᄋ ᄌ ᄎ ᄏ ᄐ ᄑ ᄒ".split()
_LETTERS.update({chr(0x11A8 + n): first for n, first in enumerate(_FIRST)})
_TABLE = str.maketrans(_LETTERS)
# the nasal of a consonant's own row, written with a halant or as a dot
_NASAL = re.compile("ङ्(?=[क-घ])|ञ्(?=[च-झ])|ण्(?=[ट-ढ])|न्(?=[त-ध])|म्(?=[प-भ])")
_LONG_END = re.compile("(?<=[ぁ-ゖー][ぁ-ゖ])ー(?![ぁ-ゖー])")  # コンピューター, コンピュータ
_KATAKANA = re.compile(r"(?<=[^ァ-ヶー\s])(?=[ァ-ヶ])|(?<=[ァ-ヶー])(?=[^ァ-ヶー\s])")  # 面をオフセット: a word begins at オ
_ASIAN = re.compile("[\u1100-\u11ff\u3040-\u30ff\u3400-\u9fff]")
_UMLAUT = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue"})


@lru_cache(maxsize=30000)
def fold(text):
    """`text` (a plain string) as it is compared."""
    if text.isascii():
        return text.lower()
    text = _MARKS.sub("", unicodedata.normalize("NFKD", text.casefold()).lower())
    if "\u3099" in text or "\u309a" in text:  # (the dots of が are no accent)
        text = unicodedata.normalize("NFC", text)
    return _LONG_END.sub("", _NASAL.sub("ं", text.translate(_TABLE)))


@lru_cache(maxsize=30000)
def _ways(text):
    first = fold(text)
    if text.isascii():
        return (first,)
    ways = [first]
    small = unicodedata.normalize("NFC", text).lower()
    if any(c in small for c in "äöü"):
        ways.append(fold(small.translate(_UMLAUT)))
    if any("\u0621" <= c <= "\u064a" for c in first):
        bare = re.sub(r"(?<!\w)ال(?=\w{2})", "", text)  # (before the hamzas go: إلغاء has no article)
        ways += [fold(bare), fold(re.sub(r"(?<!\w)(?=[\u0621-\u064a]{2})", "ال", bare))]
    if _ASIAN.search(first):
        ways += [re.sub(r"\s+", "", first), fold(_KATAKANA.sub(" ", text))]
        if any("\u1100" <= c <= "\u1112" for c in first):
            ways.append(fold(_firsts(text)))
    return tuple(dict.fromkeys(ways))


def _firsts(text):
    """Korean syllables as their first letters: 스케치 ᄉᄏᄎ."""
    text = unicodedata.normalize("NFC", text)
    return "".join(chr(0x1100 + (ord(c) - 0xAC00) // 588) if "가" <= c <= "힣" else c for c in text)


def ways(text):
    """How the text on the screen may be typed, folded, the usual way first."""
    return _ways(str.__str__(text.shown) if isinstance(text, Text) else str(text or ""))


def words(typed):
    """The words a person typed, folded."""
    return fold(str(typed or "")).split()


@lru_cache(maxsize=30000)
def _hay(texts):
    return "\n".join(dict.fromkeys(way for text in texts for way in _ways(text)))


def hay(*texts):
    """All that can be typed to find something with these texts, as one string."""
    said = []
    for text in texts:
        if isinstance(text, Text):
            said += [english(text), str.__str__(text.shown)]
        elif text:
            said.append(str(text))
    return _hay(tuple(said))


@lru_cache(maxsize=5000)
def _known(text, _code):
    return known_text(text)


def known(text):
    """known_text(), kept: for lists whose texts come out of a design as plain English."""
    return _known(text, language()) if type(text) is str else text


def fits(typed, *texts):
    """Every word typed is somewhere in the texts, in English or as shown; True when nothing is typed. `typed`: the
    text, or its words() when many things are looked through."""
    typed = words(typed) if isinstance(typed, str) else typed
    if not typed:
        return True
    where = hay(*texts)
    return all(word in where for word in typed)


def starts_word(text, index):
    """Whether a word of a folded text begins there. Chinese writes no spaces: each of its characters may."""
    if index == 0:
        return True
    before = text[index - 1]
    if before.isalnum() or unicodedata.category(before)[0] == "M":  # (Hindi's vowel signs are marks)
        return "\u3400" <= text[index : index + 1] <= "\u9fff"
    return True


def sort_key(text):
    """For a list a person reads: in the order of what it shows."""
    return ways(text)[0] if language() != "en" else text.lower()
