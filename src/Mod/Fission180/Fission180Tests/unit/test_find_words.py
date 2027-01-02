# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a person types finds a name in each of the 12 languages, and by its English (find_words, search_core): with the
real words of languages/glossary/<code>.csv."""

import csv
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import find_words, i18n, search_core  # noqa: E402

CODES = [code for code in i18n.LANGUAGES if code != "en"]


def glossary(code):
    """{English: translation}, the first meaning of each."""
    said = {}
    with open(os.path.join(ROOT, "languages", "glossary", code + ".csv"), encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            if row["translation"]:
                said.setdefault(row["english"], row["translation"])
    return said


def commands(code):
    return [
        {"name": "Fission180_C%d" % n, "text": i18n.pair(en, there), "shortcut": "", "ribbon": True}
        for n, (en, there) in enumerate(glossary(code).items())
    ]


def no_accents(text):
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))


def half_width(text):
    wide = {unicodedata.normalize("NFKC", chr(n)): chr(n) for n in range(0xFF66, 0xFF9E)}
    wide.update({"\u3099": "ﾞ", "\u309a": "ﾟ"})
    return "".join(wide.get(c, c) for c in unicodedata.normalize("NFD", text))


def hiragana(text):
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in text)


class EveryWordTests(unittest.TestCase):
    """Each term of the glossary is found by what is typed for it."""

    def check(self, code, *spellings):
        self.addCleanup(i18n.use, None)
        i18n.use(code)
        for english, there in glossary(code).items():
            text = i18n.pair(english, there)
            for spell in (str, str.upper, lambda t: " ".join(reversed(t.split())), *spellings):
                self.assertTrue(find_words.fits(spell(there), text), "%s: %r for %r" % (code, spell(there), there))
            self.assertTrue(find_words.fits(english.upper(), text), "%s: %r" % (code, english))

    def test_accents_may_be_left_out(self):
        for code in ("es", "pt-BR", "fr", "it", "id"):
            with self.subTest(code=code):
                self.check(code, no_accents)

    def test_german_umlauts(self):

        self.check("de", no_accents, _umlauts)

    def test_russian_yo(self):
        self.check("ru", lambda t: t.replace("ё", "е"))

    def test_hindi_dots(self):
        self.check(
            "hi",
            lambda t: unicodedata.normalize("NFD", t).replace("\u093c", ""),
            lambda t: t.replace("ँ", "ं"),
            lambda t: t.replace("न्द", "ंद").replace("म्प", "ंप"),
        )

    def test_arabic_spellings(self):
        self.check(
            "ar",
            lambda t: re.sub("[أإآ]", "ا", t).replace("ة", "ه").replace("ى", "ي"),
            lambda t: re.sub("[\u064b-\u0652]", "", t),
            lambda t: re.sub(r"(?<!\w)ال(?=\w{3})", "", t),
            lambda t: re.sub(r"(?<!\w)(?!ال)(?=[\u0621-\u064a]{3})", "ال", t),
        )

    def test_japanese_kana(self):
        self.check("ja", hiragana, half_width)

    def test_korean_together(self):
        self.check("ko", lambda t: t if t.isascii() else t.replace(" ", ""), lambda t: unicodedata.normalize("NFD", t))

    def test_chinese(self):
        self.check("zh-CN")


def _umlauts(text):
    for one, two in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("Ä", "Ae"), ("Ö", "Oe"), ("Ü", "Ue"), ("ß", "ss")):
        text = text.replace(one, two)
    return text


class SearchTests(unittest.TestCase):
    """The command search in each language: (what is typed, the English of a command that comes among the first three)."""

    TYPED = {
        "de": [("flache versetzen", "Offset Face"), ("flaeche vers", "Offset Face"), ("erstellen skizze", "Create Sketch"),
               ("körper teil", "Split Body"), ("koerper teilen", "Split Body"), ("offset face", "Offset Face")],
        "es": [("circulo 3", "3-Point Circle"), ("patron rect", "Rectangular Pattern"), ("parametros", "Change Parameters")],
        "fr": [("creer esquisse", "Create Sketch"), ("REPETITION rect", "Rectangular Pattern"), ("scinder", "Split Body")],
        "pt-BR": [("esboco criar", "Create Sketch"), ("padrao ret", "Rectangular Pattern")],
        "it": [("raccordo regola", "Rule Fillet"), ("cerchio 3 punti", "3-Point Circle"), ("dividi", "Split Body")],
        "id": [("sketsa buat", "Create Sketch"), ("belah", "Split Body")],
        "ru": [("ЭСКИЗ созд", "Create Sketch"), ("окружность 3", "3-Point Circle"), ("split body", "Split Body")],
        "hi": [("स्केच बनाएं", "Create Sketch"), ("रूल फिलेट", "Rule Fillet"), ("फेस ऑफसेट", "Offset Face")],
        "ar": [("انشاء اسكتش", "Create Sketch"), ("استداره", "Rule Fillet"), ("الشبكة", "Insert Mesh"), ("mesh ins", "Insert Mesh")],
        "ja": [("すけっち 作成", "Create Sketch"), ("ﾙｰﾙﾌｨﾚｯﾄ", "Rule Fillet"), ("ぱらめーた", "Change Parameters"),
               ("オフセット 面", "Offset Face"), ("rule fil", "Rule Fillet")],
        "ko": [("스케치만들기", "Create Sketch"), ("ㅅㅋㅊ ㅁㄷ", "Create Sketch"), ("규칙모", "Rule Fillet"), ("직사가", "Rectangular Pattern")],
        "zh-CN": [("草图", "Create Sketch"), ("圆角", "Rule Fillet"), ("阵列 矩形", "Rectangular Pattern"), ("split b", "Split Body")],
    }
    # only these, so that a glossary with more terms changes nothing here
    NAMES = ("New Component", "Create Sketch", "Rule Fillet", "3-Point Circle", "Rectangular Pattern", "Change Parameters",
             "Insert Mesh", "Offset Face", "Split Body")

    def entries(self, code):
        i18n.use(code)
        self.addCleanup(i18n.use, None)
        return [e for e in commands(code) if e["text"] in self.NAMES]

    def test_a_command_is_found(self):
        self.assertEqual(set(self.TYPED), set(CODES))
        for code, typed in self.TYPED.items():
            entries = self.entries(code)
            for text, wanted in typed:
                found = [str(e["text"].english) for e in search_core.rank(text, entries)]
                self.assertEqual(found[:1], [wanted], "%s: %s: %s" % (code, text, found))

    def test_the_whole_name_comes_first(self):
        for code in CODES:
            i18n.use(code)
            self.addCleanup(i18n.use, None)
            entries = commands(code)
            for entry in entries[::7]:
                for typed in (entry["text"].shown, entry["text"].english):
                    first = search_core.rank(typed, entries)[0]["text"]
                    same = {*find_words.ways(first), find_words.fold(first.english)}  # (Arabic: with or without the article)
                    self.assertIn(find_words.fold(typed), same, (code, typed))

    def test_the_english_beside_it_when_that_was_typed(self):
        entries = self.entries("de")
        for typed, beside in (("offset", "Offset Face"), ("fläche", ""), ("fl", ""), ("", ""), ("face versetzen", "Offset Face")):
            found = {e["text"].english: e["beside"] for e in search_core.places(search_core.rank(typed, entries))}
            self.assertEqual(found["Offset Face"], beside, typed)

    def test_two_commands_of_one_name(self):
        i18n.use("de")
        self.addCleanup(i18n.use, None)
        entries = [
            {"name": "A", "text": i18n.pair("Draft", "Schräge"), "shortcut": ""},
            {"name": "B", "text": i18n.pair("Taper", "Schräge"), "shortcut": "", "place": "SOLID > MODIFY"},
        ]
        rows = search_core.places(search_core.rank("schraege", entries))
        self.assertEqual({(e["beside"], e["where"]) for e in rows}, {("Draft", ""), ("Taper", "SOLID > MODIFY")})

    def test_english_has_nothing_beside(self):
        i18n.use("en")
        self.addCleanup(i18n.use, None)
        rows = search_core.rank("fillet", [{"name": "A", "text": "Fillet", "shortcut": ""}])
        self.assertEqual([e["beside"] for e in rows], [""])

    def test_the_words_for_what_it_does(self):
        i18n.use("de")
        self.addCleanup(i18n.use, None)
        entries = [
            {"name": "Fission180_Fillet", "text": i18n.pair("Fillet", "Abrundung"), "words": i18n.pair("round, soften", "rund, glätten")},
            {"name": "Fission180_Mirror", "text": i18n.pair("Mirror", "Spiegeln"), "words": "flip, reflect"},
        ]
        for typed, wanted in (("soften", "Fillet"), ("glatten", "Fillet"), ("flip", "Mirror")):
            self.assertEqual([str(e["text"].english) for e in search_core.rank(typed, entries)], [wanted], typed)


class FoldTests(unittest.TestCase):
    def test_spellings(self):
        for one, other in (
            ("Straße", "STRASSE"), ("cœur", "coeur"), ("Ёлка", "елка"), ("हिन्दी", "हिंदी"), ("फ़ाइल", "फाइल"), ("मुखपृष्ठ", "मुखपृष्ठ"),
            ("أَحْمَد", "احمد"), ("مدرسة", "مدرسه"), ("مستشفى", "مستشفي"), ("٣", "3"), ("ガイド", "ｶﾞｲﾄﾞ"), ("ガイド", "がいど"),
            ("コンピューター", "コンピュータ"), ("ＡＢＣ", "abc"), ("d’esquisse", "d'esquisse"),
        ):
            self.assertEqual(find_words.fold(one), find_words.fold(other), (one, other))

    def test_what_stays_apart(self):
        for one, other in (("ハス", "バス"), ("かき", "がき"), ("कि", "की"), ("кот", "код"), ("가", "까")):
            self.assertNotEqual(find_words.fold(one), find_words.fold(other), (one, other))

    def test_a_syllable_still_being_typed(self):
        for typed in ("ㅅ", "스", "슼", "스케", "스켗", "스케치", "ㅅㅋㅊ", "ㅅㅋ"):
            self.assertTrue(find_words.fits(typed, "스케치"), typed)
        self.assertFalse(find_words.fits("ㅊㅅ", "스케치"))

    def test_english_words_as_before(self):
        self.assertTrue(find_words.fits("anod RED", "Anodized", "Red"))
        self.assertTrue(find_words.fits("", "x"))
        self.assertFalse(find_words.fits("red blue", "Anodized Red"))
        self.assertEqual(find_words.fold("Fillet (Rule)"), "fillet (rule)")


# the lists of the program itself, in a start of its own in German: their tables are read once, in the start's language
LISTS = """
import json, sys
from fission180 import i18n
i18n.folder = lambda: sys.argv[1]
i18n.use(sys.argv[2])
from fission180 import appearance_library, hardware_core, home_core, my_library_core, scripts_core
part = my_library_core.Entry("k", "Bolt M5", "Springs", words="stiff")
print(json.dumps({
    "screws": [[text, sorted({r["standard"] for r in hardware_core.search(text)})] for text in json.loads(sys.argv[3])],
    "sizes": [len(hardware_core.search(text)) for text in ("m3x10 schraube", "М3х10", "Ｍ３ schraube", "m3 cap screw", "xyz")],
    "looks": [[look["label"] for look in appearance_library.search(text)][:40] for text in ("gebuerstet", "gebur alu", "brushed")],
    "library": [my_library_core.score(part, text) > 0 for text in ("federn", "springs", "BOLT federn", "schraube")],
    "names": [home_core.matches({"name": "Käfig 2", "rel": "Räder"}, text) for text in ("kafig", "kaefig rad", "cage")],
    "scripts": scripts_core.matches({"name": "Zähne"}, "zahn"),
}))
"""


class ListsTests(unittest.TestCase):
    def start(self, code, words, screws):
        from fission180 import i18n_po

        with tempfile.TemporaryDirectory() as folder:
            os.makedirs(os.path.join(folder, code))
            with open(os.path.join(folder, code, "a.po"), "w", encoding="utf-8") as stream:
                stream.write(i18n_po.write([i18n_po.Entry("")] + [i18n_po.Entry(k, said=v) for k, v in words.items()]))
            done = subprocess.run([sys.executable, "-c", LISTS, folder, code, json.dumps(screws)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        return json.loads(done.stdout)

    def test_german(self):
        from fission180 import appearance_library

        brushed = [look["label"] for look in appearance_library.search("brushed")]
        self.assertTrue(brushed)
        words = {name: "Gebürstet " + str(n) for n, name in enumerate(brushed)}
        words.update({
            "Socket Head Cap Screw": "Zylinderschraube mit Innensechskant", "Hex Nut": "Sechskantmutter", "Springs": "Federn",
        })
        got = self.start("de", words, ["zylinderschr", "schraube innensechs", "socket head cap", "mutter"])
        found = dict(got["screws"])
        self.assertEqual(found["zylinderschr"], ["asme_shcs", "iso4762"])
        self.assertEqual(found["schraube innensechs"], ["asme_shcs", "iso4762"])
        self.assertIn("iso4762", found["socket head cap"])
        self.assertIn("iso4032", found["mutter"])
        many, russian, wide, english, none = got["sizes"]
        self.assertTrue(many and russian and wide and english)
        self.assertEqual(none, 0)
        self.assertEqual(got["looks"][0], got["looks"][2])
        self.assertEqual(got["library"], [True, True, True, False])
        self.assertEqual(got["names"], [True, True, False])
        self.assertTrue(got["scripts"])

    def test_screws_in_other_languages(self):
        for code, screw, typed in (
            ("fr", "Vis à tête cylindrique", "vis tete"), ("es", "Tornillo de cabeza cilíndrica", "tornillo cilindr"),
            ("ru", "Винт с цилиндрической головкой", "М3 винт"), ("ja", "六角穴付きボルト", "M3ぼると"),
            ("ko", "육각 구멍붙이 볼트", "m3볼트"), ("zh-CN", "内六角圆柱头螺钉", "M3螺钉"), ("ar", "برغي برأس أسطواني", "البرغي اسطواني m3"),
        ):
            got = self.start(code, {"Socket Head Cap Screw": screw}, [typed])
            self.assertIn("iso4762", got["screws"][0][1], (code, typed))


if __name__ == "__main__":
    unittest.main()
