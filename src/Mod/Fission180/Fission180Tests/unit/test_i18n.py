# SPDX-License-Identifier: LGPL-2.1-or-later
"""Texts in other languages (fission180/i18n.py, i18n_po.py, i18n_qm.py): every text stays its English and carries its
translation, whatever is done to it on its way; numbers take the form their language wants; nothing in a language's
file can be so wrong that a text is not shown or the program stops."""

import copy
import html
import importlib
import json
import os
import pathlib
import pickle
import struct
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
if MODULE not in sys.path:
    sys.path.insert(0, MODULE)

from fission180 import config, i18n, i18n_po, i18n_qm, i18n_qt, qt_words  # noqa: E402
from fission180.i18n import Text, english, known_text, shown, tfmt, tjoin, tr, trn  # noqa: E402


def entry(source, said, many=None, about=""):
    return i18n_po.Entry(source, many, about, said)


class Files(unittest.TestCase):
    """A folder of languages of its own, and a person's own one."""

    def setUp(self):
        self.box = tempfile.TemporaryDirectory()
        self.addCleanup(self.box.cleanup)
        self.said = []
        for name, value in (("folder", self.place("ours")), ("own_folder", self.place("own"))):
            patch = mock.patch.object(i18n, name, lambda value=value: value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(i18n, "_log", self.said.append)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(i18n.use, None)

    def place(self, *names):
        path = os.path.join(self.box.name, *names)
        os.makedirs(path, exist_ok=True)
        return path

    def write(self, code, entries, place="ours", name="solid"):
        text = entries if isinstance(entries, str) else i18n_po.write([entry("", "Language: x\n")] + entries)
        with open(os.path.join(self.place(place, code), name + ".po"), "w", encoding="utf-8") as stream:
            stream.write(text)

    def use(self, code, entries):
        self.write(code, entries)
        i18n.use(code)


class InEnglish(unittest.TestCase):
    def setUp(self):
        i18n.use("en")
        self.addCleanup(i18n.use, None)

    def test_plain_strings(self):
        for text in (
            tr("Join"), tr("{n} of {m}", n=1, m=2), trn("{n} face", "{n} faces", 3), tfmt("<b>{t}</b>", t="x"),
            tjoin(", ", ["a", "b"]), known_text("Join"), shown("Join"), english("Join"),
        ):  # fmt: skip
            self.assertIs(type(text), str)
        self.assertEqual(tr("{n} of {m}", n=1, m=2), "1 of 2")
        self.assertEqual([trn("{n} face", "{n} faces", n) for n in (0, 1, 2)], ["0 faces", "1 face", "2 faces"])
        self.assertEqual(tr("{unknown} stays", other=1), "{unknown} stays")
        self.assertEqual(tr("Text {text} about {n}", text="x", n=2), "Text x about 2")

    def test_a_text_made_in_another_language(self):  # (tests change the language; a table was read before)
        i18n.use("xx")
        text, comma = tr("Join"), tr(", ")
        i18n.use("en")
        self.assertEqual(text.shown, "Join")
        self.assertEqual(tjoin(comma, [text, "b"]), "Join, b")


class TheText(Files):
    """Every method of str: English as a str has it, and the translation beside it where that has a meaning."""

    def setUp(self):
        super().setUp()
        self.use("de", [
            entry("New body", "Neuer Körper"), entry("  a b, c  ", "  x y, z  "), entry("%s of %s", "%s von %s"),
            entry("Radius %s", "Radius"), entry("one, two", "eins und zwei"), entry("{a}: {b}", "{a} = {b}"),
            entry("a long text of more than forty letters it is", "ein langer Text mit mehr als vierzig Buchstaben ist das"),
        ])  # fmt: skip
        self.t = tr("New body")

    def both(self, text, ours, theirs):
        self.assertIsInstance(text, Text)
        self.assertEqual((english(text), text.shown), (ours, theirs))
        self.assertEqual(text, ours)
        self.assertIs(type(english(text)), str)

    def test_it_is_the_english(self):
        t = self.t
        self.both(t, "New body", "Neuer Körper")
        self.assertTrue(t == "New body" and "New body" == t and not t != "New body")
        self.assertEqual(hash(t), hash("New body"))
        self.assertEqual({t: 1}["New body"], 1)
        self.assertEqual({"New body": 1}[t], 1)
        self.assertEqual(sorted([t, "A", "Z"]), ["A", "New body", "Z"])
        self.assertIn("body", t)
        self.assertEqual(len(t), 8)
        self.assertEqual("".join(c for c in t), "New body")
        self.assertIsInstance(t, str)

    def test_what_is_written_is_english(self):
        t = self.t
        self.assertEqual(json.loads(json.dumps({"kind": t, t: 1})), {"kind": "New body", "New body": 1})
        self.assertIs(type(pickle.loads(pickle.dumps(t))), str)
        self.assertEqual(pickle.loads(pickle.dumps(t)), "New body")
        self.assertEqual(t.encode("utf-8"), b"New body")
        self.assertEqual(os.path.join("folder", t), os.path.join("folder", "New body"))
        self.assertEqual(repr(t), "'New body'")
        with tempfile.TemporaryFile("w+") as stream:
            stream.write(t)
            print(t, file=stream)
            stream.seek(0)
            self.assertEqual(stream.read(), "New bodyNew body\n")

    def test_python_takes_it_as_a_name(self):  # (a design named by tr("Untitled") on its way to a file)
        path = pathlib.Path("folder") / self.t
        self.assertEqual((str(path), path.name), (os.path.join("folder", "New body"), "New body"))
        self.assertEqual(str(pathlib.PurePosixPath(self.t, self.t)), "New body/New body")
        self.assertIs(type(sys.intern(self.t)), str)
        thing = type("Thing", (), {})()
        setattr(thing, tr("x"), 3)
        self.assertEqual((getattr(thing, tr("x")), thing.x), (3, 3))

    def test_copies_and_errors_keep_the_translation(self):
        self.both(copy.copy(self.t), "New body", "Neuer Körper")
        self.both(copy.deepcopy([self.t])[0], "New body", "Neuer Körper")
        self.both(str(self.t), "New body", "Neuer Körper")
        self.both(str(ValueError(self.t)), "New body", "Neuer Körper")
        self.both(tr("{a}: {b}", a="x", b=ValueError(self.t)), "x: New body", "x = Neuer Körper")

    def test_put_together(self):
        t = self.t
        self.both(t + "!", "New body!", "Neuer Körper!")
        self.both("> " + t, "> New body", "> Neuer Körper")
        self.both(t + " / " + t, "New body / New body", "Neuer Körper / Neuer Körper")
        self.both("<b>%s</b>" % t, "<b>New body</b>", "<b>Neuer Körper</b>")
        self.both(tr("%s of %s") % (t, 3), "New body of 3", "Neuer Körper von 3")
        self.both(t * 2, "New bodyNew body", "Neuer KörperNeuer Körper")
        self.both(2 * t, "New bodyNew body", "Neuer KörperNeuer Körper")
        self.both(tr("{a}: {b}").format(a=t, b=1), "New body: 1", "Neuer Körper = 1")
        self.both(tr("{a}: {b}").format_map({"a": t, "b": 1}), "New body: 1", "Neuer Körper = 1")
        self.both(tfmt("{x} ({n})", x=t, n=2), "New body (2)", "Neuer Körper (2)")
        self.both(tjoin(", ", [t, "Bracket"]), "New body, Bracket", "Neuer Körper, Bracket")
        self.both(tr(", ").join([t, "Bracket"]), "New body, Bracket", "Neuer Körper, Bracket")
        self.assertIs(type(tjoin(", ", ["a", "b"])), str)
        with self.assertRaises(TypeError):
            t + 3
        with self.assertRaises(TypeError):
            3 % t

    def test_changed_the_same_way_on_both(self):
        t, p = self.t, tr("  a b, c  ")
        for name, args, ours, theirs in (
            ("upper", (), "NEW BODY", "NEUER KÖRPER"),
            ("lower", (), "new body", "neuer körper"),
            ("capitalize", (), "New body", "Neuer körper"),
            ("title", (), "New Body", "Neuer Körper"),
            ("swapcase", (), "nEW BODY", "nEUER kÖRPER"),
            ("replace", (" ", "_"), "New_body", "Neuer_Körper"),
            ("center", (12,), "  New body  ", "Neuer Körper"),
            ("ljust", (13, "."), "New body.....", "Neuer Körper."),
            ("rjust", (13, "."), ".....New body", ".Neuer Körper"),
            ("removeprefix", ("Ne",), "w body", "uer Körper"),
            ("removesuffix", ("r",), "New body", "Neuer Körpe"),
            ("translate", ({ord("N"): "n"},), "new body", "neuer Körper"),
            ("expandtabs", (), "New body", "Neuer Körper"),
        ):
            with self.subTest(name):
                self.both(getattr(t, name)(*args), ours, theirs)
        self.both(p.strip(), "a b, c", "x y, z")
        self.both(p.lstrip(), "a b, c  ", "x y, z  ")
        self.both(p.rstrip(), "  a b, c", "  x y, z")
        self.both(html.escape(t + " <1>"), "New body &lt;1&gt;", "Neuer Körper &lt;1&gt;")

    def test_cut_into_pieces(self):
        p = tr("  a b, c  ")
        for pieces in (p.split(", "), p.rsplit(", ", 1), p.split(sep=", ")):
            self.assertEqual(pieces, ["  a b", "c  "])
            self.assertEqual(shown(pieces), ["  x y", "z  "])
        self.assertEqual(shown(p.partition(", ")), ("  x y", ", ", "z  "))
        self.assertEqual(shown(p.rpartition(", ")), ("  x y", ", ", "z  "))
        self.assertEqual(shown((self.t + "\n" + p).splitlines()), ["Neuer Körper", "  x y, z  "])
        self.assertEqual(shown((self.t + "\n").splitlines(keepends=True)), ["Neuer Körper\n"])
        other = tr("one, two").split(", ")  # (falls into another number of pieces: English)
        self.assertEqual((other, shown(other)), (["one", "two"], ["one", "two"]))

    def test_cut_off(self):
        t = self.t
        self.both(t[:1].upper() + t[1:], "New body", "Neuer Körper")
        self.both(t[0], "N", "N")
        self.both(t[:-1], "New bod", "Neuer Körpe")
        self.both(t[1:-1], "ew bod", "euer Körpe")
        self.both(t[:200], "New body", "Neuer Körper")
        self.both(tr("a long text of more than forty letters it is")[:24], "a long text of more than", "ein langer Text mit mehr")
        for part in (t[4:], t[:3], t[-1], t[::-1], t[2:5]):  # (a place counted in the English)
            self.assertIs(type(part), str)
        with self.assertRaises(IndexError):
            tr("")[0]

    def test_every_other_method_is_plain_english(self):
        t = self.t
        self.assertEqual(
            (t.find("b"), t.index("b"), t.rfind("b"), t.rindex("b"), t.count("e"), t.casefold(), t.zfill(9)),
            (4, 4, 4, 4, 1, "new body", "0New body"),
        )
        self.assertTrue(t.startswith("New") and t.endswith("body") and not t.isupper() and not t.isdigit())
        done = set(
            "encode find index rfind rindex count casefold zfill startswith endswith maketrans join format format_map split "
            "rsplit splitlines partition rpartition center ljust rjust removeprefix removesuffix translate expandtabs upper "
            "lower capitalize title swapcase replace strip lstrip rstrip".split()
        )
        left = {n for n in dir(str) if not n.startswith("_") and not n.startswith("is")} - done
        self.assertEqual(left, set())

    def test_a_translation_that_cannot_be_filled_is_english(self):
        text = tr("Radius %s") % 5  # (the translation lost its %s: "not all arguments converted")
        self.assertEqual((text, text.shown), ("Radius 5", "Radius 5"))
        self.assertEqual(len(self.said), 1)

    def test_another_kind_of_text(self):  # (the ELECTRONICS workspace's Fact)
        from fission180.ecad.model import Fact, told

        fact = Fact(self.t)
        self.assertIsInstance(fact, Fact)
        self.both(fact, "New body", "Neuer Körper")
        self.both(told([fact, fact]), "New body New body", "Neuer Körper Neuer Körper")
        self.assertIsInstance(told([fact, fact]), Fact)
        self.assertNotIsInstance(told([fact, self.t]), Fact)
        self.assertIs(type(Fact("10 mm")), Fact)


class Languages(Files):
    def test_places_and_what_is_put_in_them(self):
        self.use("de", [
            entry("Pick a face of {body}.", "Wählen Sie an {body} eine Fläche."), entry("Body", "Körper"),
            entry("{file} could not be read.", "Die Datei ist nicht lesbar."), entry("{n} mm", "{m} mm"),
        ])  # fmt: skip
        text = tr("Pick a face of {body}.", body="Bracket {file}")
        self.assertEqual((text, text.shown), ("Pick a face of Bracket {file}.", "Wählen Sie an Bracket {file} eine Fläche."))
        self.assertEqual(tr("Pick a face of {body}.", body=tr("Body")).shown, "Wählen Sie an Körper eine Fläche.")
        # a translation without {file} would hide which file; one with a place that is unknown would show it
        self.assertEqual(tr("{file} could not be read.", file="a.step").shown, "a.step could not be read.")
        self.assertEqual(tr("{n} mm", n=3).shown, "3 mm")
        tr("{n} mm", n=3).shown
        self.assertEqual(len(self.said), 2)  # (said once each)

    def test_two_meanings(self):
        self.use("de", [
            entry("Draft", "Entwurf"), entry("Draft", "Formschräge", about="the command"), entry("Fit", "Passung", about="holes"),
        ])  # fmt: skip
        self.assertEqual(tr("Draft").shown, "Entwurf")
        self.assertEqual(tr("Draft", about="the command").shown, "Formschräge")
        self.assertEqual(tr("Draft", about="another").shown, "Entwurf")
        self.assertEqual(tr("Fit").shown, "Fit")

    def test_what_is_not_translated_is_english(self):
        self.use("fr", [entry("Join", ""), entry("Cut", "Découpe"), i18n_po.Entry("Hole", said="Trou", flags=["fuzzy"])])
        self.assertEqual([tr(t).shown for t in ("Join", "Cut", "Hole", "Never seen")], ["Join", "Découpe", "Hole", "Never seen"])
        i18n.use("ko")  # (no file at all)
        self.assertEqual(tr("Cut").shown, "Cut")
        self.assertEqual(trn("{n} face", "{n} faces", 2).shown, "2 faces")
        self.assertEqual(self.said, [])

    def test_an_unknown_language_is_english(self):
        i18n.use("tlh")
        self.assertEqual(i18n.language(), "en")
        with mock.patch.dict(os.environ, {"FISSION180_LANGUAGE": "de"}):
            i18n.use(None)
            self.assertEqual(i18n.language(), "de")

    def test_forms_of_a_number(self):
        for code, rows in {
            "es": {0: 1, 1: 0, 2: 1, 1.5: 1, 1000000: 1},
            "de": {0: 1, 1: 0, 2: 1, -1: 0, 0.5: 1},
            "it": {0: 1, 1: 0, 2: 1},
            "pt-BR": {0: 0, 1: 0, 2: 1, 1.5: 0},
            "fr": {0: 0, 1: 0, 2: 1, 1.5: 0, 2.5: 1},
            "hi": {0: 0, 1: 0, 2: 1, 1.5: 1},
            "zh-CN": {0: 0, 1: 0, 2: 0},
            "ja": {0: 0, 1: 0, 7: 0},
            "ko": {0: 0, 1: 0, 7: 0},
            "id": {0: 0, 1: 0, 7: 0},
            "ru": {
                1: 0, 21: 0, 101: 0, 1001: 0, 2: 1, 3: 1, 4: 1, 22: 1, 34: 1, 102: 1, 0: 2, 5: 2, 9: 2, 10: 2, 11: 2,
                12: 2, 13: 2, 14: 2, 19: 2, 20: 2, 25: 2, 111: 2, 112: 2, 114: 2, 1.5: 1,
            },
            "ar": {
                0: 0, 1: 1, 2: 2, 3: 3, 10: 3, 103: 3, 110: 3, 11: 4, 99: 4, 111: 4, 199: 4, 100: 5, 101: 5, 102: 5,
                200: 5, 1000: 5, 1.5: 5,
            },
        }.items():  # fmt: skip
            forms = i18n.PLURALS[code][0]
            self.use(code, [entry("{n} face", ["f%d {n}" % i for i in range(forms)], "{n} faces")])
            for n, form in rows.items():
                with self.subTest(code=code, n=n):
                    text = trn("{n} face", "{n} faces", n)
                    self.assertEqual(text, "%s face" % n if n == 1 else "%s faces" % n)
                    self.assertEqual(text.shown, "f%d %s" % (form, n))
        self.assertEqual(set(i18n.PLURALS), set(i18n.LANGUAGES) - {"en"})

    def test_numbers_that_are_none(self):
        self.use("ru", [entry("{n} face", ["{n} грань", "{n} грани", "{n} граней"], "{n} faces")])
        for n, said in (("5", "5 граней"), ("many", "many граней"), (float("inf"), "inf граней"), (None, "None граней")):
            self.assertEqual(trn("{n} face", "{n} faces", n).shown, said)

    def test_the_header_says_the_same_rule(self):
        """The rule in a file's header (Poedit goes by it) and the program's own agree."""
        for code, (forms, rule, header) in i18n.PLURALS.items():
            self.assertIn("nplurals=%d;" % forms, header)
            for n in list(range(0, 130)) + [200, 1000, 1001]:
                self.assertEqual(rule(n), _c_plural(header, n), (code, n))
                self.assertLess(rule(n), forms)

    def test_a_form_that_is_missing_or_says_no_number(self):
        self.use("ar", [
            entry("{n} hole", ["لا ثقوب", "ثقب واحد", "ثقبان", "{n} ثقوب", "{n} ثقبا", "{n} ثقب"], "{n} holes"),
            entry("{n} face of {body}", ["{body}"] * 5 + ["x"], "{n} faces of {body}"),
            entry("{n} edge", ["a {n}", "b {n}"], "{n} edges"),
        ])  # fmt: skip
        self.assertEqual([trn("{n} hole", "{n} holes", n).shown for n in (0, 1, 2, 3)], ["لا ثقوب", "ثقب واحد", "ثقبان", "3 ثقوب"])
        self.assertEqual(trn("{n} face of {body}", "{n} faces of {body}", 100, body="A").shown, "100 faces of A")
        self.assertEqual(trn("{n} edge", "{n} edges", 50).shown, "b 50")

    def test_one_text_with_and_without_forms(self):
        self.use("de", [entry("Face", "Fläche")])
        self.write("de", [entry("Face", ["Fläche (1)", "Flächen"], "Faces")], name="z")
        i18n.use("de")
        self.assertEqual(tr("Face").shown, "Fläche")
        self.assertEqual(trn("Face", "Faces", 2).shown, "Flächen")

    def test_a_persons_own_corrections_win(self):
        self.write("it", [entry("Join", "Unisci"), entry("Cut", "Taglia"), entry("{n} face", ["{n} faccia", "{n} facce"], "{n} faces")])
        self.write("it", [entry("Join", "Unione"), entry("{n} face", ["{n} lato", "{n} lati"], "{n} faces")], place="own", name="a")
        i18n.use("it")
        self.assertEqual((tr("Join").shown, tr("Cut").shown), ("Unione", "Taglia"))
        self.assertEqual(trn("{n} face", "{n} faces", 2).shown, "2 lati")

    def test_broken_files(self):
        self.write("de", [entry("Cut", "Schnitt")])
        self.write("de", 'msgid "Join"\nmsgstr "Verbinden"\n\nmsgid "Hole"\nmsgstr "Bohr\n\nmsgid "Rib"\nmsgstr "Rippe"\n', place="own", name="a")
        self.write("de", 'rubbish\n\nmsgid "Web"\nmsgstr "Steg"\n', place="own", name="b")
        with open(os.path.join(self.place("own", "de"), "c.po"), "wb") as stream:
            stream.write(b'msgid "Shell"\nmsgstr "\xff\xfe"\n')
        with open(os.path.join(self.place("own", "de"), "d.po"), "wb"):
            pass
        os.makedirs(os.path.join(self.place("own", "de"), "e.po"))
        i18n.use("de")
        said = [tr(t).shown for t in ("Cut", "Join", "Hole", "Rib", "Web", "Shell")]
        self.assertEqual(said, ["Schnitt", "Verbinden", "Hole", "Rippe", "Steg", "Shell"])
        self.assertEqual(len(self.said), 4, self.said)
        self.assertIn("line 5", self.said[0])

    def test_the_language_changes_and_texts_with_it(self):  # (tests; a table that was read before the choice)
        self.write("de", [entry("Join", "Verbinden")])
        self.write("fr", [entry("Join", "Joindre")])
        i18n.use("de")
        text = tr("Join")
        self.assertEqual(text.shown, "Verbinden")
        i18n.use("fr")
        self.assertEqual(text.shown, "Joindre")

    def test_known_texts(self):
        self.use("de", [
            entry("Solved", "Gelöst"), entry("Open", "Offen", about="state"), entry("{n} bodies", "{n} Körper"),
            entry("Error in {step}: {why}", "Fehler in {step}: {why}"), entry("Error in {step}: the face {why} is gone", "{why} fehlt in {step}"),
        ])  # fmt: skip
        self.assertEqual(shown(known_text("Solved")), "Gelöst")
        self.assertEqual(shown(known_text("Open")), "Offen")
        self.assertEqual(shown(known_text("Error in Extrude 1: too thin")), "Fehler in Extrude 1: too thin")
        self.assertEqual(shown(known_text("Error in Extrude 1: the face 3 is gone")), "3 fehlt in Extrude 1")
        self.assertIs(type(known_text("Bracket")), str)
        self.assertIs(type(known_text("Error")), str)
        for value in (None, 3, "", ["Solved"]):
            self.assertEqual(known_text(value), value)

    def test_names_of_languages(self):
        for name, code in {
            "de_AT": "de", "de-CH": "de", "pt": "pt-BR", "pt_PT": "pt-BR", "zh-Hans-CN": "zh-CN", "zh_TW": "", "zh-Hant-HK": "",
            "in_ID": "id", "id": "id", "es_MX.UTF-8": "es", "pl_PL": "", "C": "", "": "", None: "", "EN-us": "en",
        }.items():  # fmt: skip
            self.assertEqual(i18n.match(name), code, name)

    def test_the_made_up_language(self):
        i18n.use("xx")
        said = tr('<b>Open</b> "{file}" (*.step) &amp; https://example.org/a', file="a.step").shown
        self.assertTrue(said.startswith("[<b>Öpéñ</b>") and "a.step" in said, said)
        self.assertIn("(*.step) &amp; https://example.org/a", said)
        self.assertGreater(len(said), len("Open a.step"))
        self.assertFalse(i18n.right_to_left())
        i18n.use("xr")
        self.assertTrue(i18n.right_to_left())
        self.assertIn("\u202b", tr("Join").shown)
        i18n.use("ar")
        self.assertTrue(i18n.right_to_left())

    def test_the_made_up_language_read_back(self):
        i18n.use("xx")
        for text in ("Pick a face of {body}.", "<th>Moment</th>", "Aluminium [T2] · 10 mm"):
            self.assertEqual(i18n.unpseudo(tr(text).shown), text)
        self.assertEqual(i18n.unpseudo(tr("Study {n} - {kind}", n=1, kind=tr("Static Stress")).shown), "Study 1 - Static Stress")
        i18n.use("xr")
        self.assertEqual(i18n.unpseudo(tr("Join").shown), "Join")

    def test_pictures_of_lists(self):
        i18n.use("xx")
        rows = shown([tr("Join"), "Name", (tr("Cut"), 3)])
        self.assertTrue(rows[0].startswith("[") and rows[1] == "Name" and rows[2][0].startswith("[") and rows[2][1] == 3)


def _c_plural(header, n):
    """What a .po header's rule (written as in C) gives for n."""
    words = header.split("; plural=")[1].rstrip(";")

    def value(text):
        text = text.strip()
        while text.startswith("(") and text.endswith(")") and _closes(text):
            text = text[1:-1].strip()
        depth = 0
        for i, c in enumerate(text):
            depth += (c == "(") - (c == ")")
            if c == "?" and depth == 0:
                deep = 0
                for j in range(i + 1, len(text)):
                    deep += (text[j] == "?") - (text[j] == ":")
                    if deep < 0:
                        return value(text[i + 1 : j]) if value(text[:i]) else value(text[j + 1 :])
        return int(eval(text.replace("&&", " and ").replace("||", " or "), {"n": n}))

    return value(words)


def _closes(text):
    depth = 0
    for i, c in enumerate(text):
        depth += (c == "(") - (c == ")")
        if depth == 0:
            return i == len(text) - 1
    return False


class PoFiles(unittest.TestCase):
    ENTRIES = [
        i18n_po.Entry("", said="Language: de\nContent-Type: text/plain; charset=UTF-8\n"),
        i18n_po.Entry("Join", said="Verbinden", notes=["a button"], places=["solid.py:3"], own=["better?"]),
        i18n_po.Entry("Draft", about="the command", said="Formschräge"),
        i18n_po.Entry('Say "hi"\\\nand\tgo', said='Sag "hallo"\\\nund\tlos\n'),
        i18n_po.Entry("{n} face", "{n} faces", said=["{n} Fläche", "{n} Flächen"]),
        i18n_po.Entry("Web", said="Steg", flags=["fuzzy"]),
        i18n_po.Entry("Rib", said=""),
        i18n_po.Entry("{n} rib", "{n} ribs", said=["{n} Rippe", ""]),
    ]

    def test_there_and_back(self):
        text = i18n_po.write(self.ENTRIES)
        again = i18n_po.read(text)
        self.assertEqual(i18n_po.write(again), text)
        for a, b in zip(self.ENTRIES, again):
            for name in i18n_po.Entry.__slots__:
                self.assertEqual(getattr(a, name), getattr(b, name), name)

    def test_only_what_is_done_counts(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.po")
            for ends in ("\n", "\r\n"):  # (an editor on Windows)
                with open(path, "w", encoding="utf-8-sig", newline=ends) as stream:
                    stream.write(i18n_po.write(self.ENTRIES))
                found = i18n_po.texts(path)
                self.assertEqual(
                    {source for _about, source in found}, {"Join", "Draft", 'Say "hi"\\\nand\tgo', "{n} face"}
                )
                self.assertEqual(found[("the command", "Draft")], "Formschräge")
                self.assertEqual(found[("", 'Say "hi"\\\nand\tgo')], 'Sag "hallo"\\\nund\tlos\n')

    def test_a_line_that_is_none(self):
        text = 'msgid "A"\nmsgstr "a"\n\nmsgid "B"\nmsgstr "b"\n"more\n"x"\n\nmsgid "C"\nmsgstr "c"\n'
        with self.assertRaises(ValueError):
            i18n_po.read(text)
        broken = []
        self.assertEqual([e.source for e in i18n_po.read(text, broken)], ["A", "C"])
        self.assertEqual(len(broken), 1)
        self.assertIn("line 6", broken[0])


class QtFile(unittest.TestCase):
    def test_the_words_of_qt(self):
        """Every text is found again the way Qt looks for it: by its hash, then its context and text."""
        rows = [(c, english(t), "<%s>" % english(t)) for c, texts in qt_words.WORDS.items() for t in texts]
        data = i18n_qm.pack(rows)
        self.assertEqual(data[:4], b"\x3c\xb8\x64\x18")
        at, parts = 16, {}
        while at < len(data):
            tag, size = struct.unpack(">BI", data[at : at + 5])
            parts[tag] = data[at + 5 : at + 5 + size]
            at += 5 + size
        hashes = [struct.unpack(">II", parts[0x42][i : i + 8]) for i in range(0, len(parts[0x42]), 8)]
        self.assertEqual(hashes, sorted(hashes))
        for context, source, said in rows:
            found = []
            for h, at in hashes:
                if h == i18n_qm._hash(source.encode()):
                    fields = {}
                    while parts[0x69][at] != 1:
                        tag, size = struct.unpack(">BI", parts[0x69][at : at + 5])
                        fields[tag] = parts[0x69][at + 5 : at + 5 + size]
                        at += 5 + size
                    if (fields[7].decode(), fields[6].decode()) == (context, source):
                        found.append(fields[3].decode("utf-16-be"))
            self.assertIn(said, found)

    def rows(self, code, found):
        """What Qt is given when the program starts in this language, with these translations."""
        i18n.use(code)
        try:
            with mock.patch.object(i18n, "_found", found):
                importlib.reload(qt_words), importlib.reload(config)
                return i18n_qt._qt_rows()
        finally:
            i18n.use("en")
            importlib.reload(qt_words), importlib.reload(config)

    def test_what_has_no_translation_is_left_to_qt(self):
        """In Arabic a text without a translation still gets marks for its direction: it went to Qt as if it were translated,
        over Qt's own Arabic (the menu of a field: "&Undo")."""
        rows = self.rows("ar", lambda text, about: {"Cancel": "\u0625\u0644\u063a\u0627\u0621"}.get(text, text))
        self.assertEqual({(context, source) for context, source, _said in rows},
                         {("QPlatformTheme", "Cancel"), ("QProgressDialog", "Cancel"), ("QGnomeTheme", "&Cancel")})

    def test_freecads_menus_get_our_titles(self):
        """FreeCAD asks Qt for the titles of our workbench's menus ("Workbench"); given translated they came back garbled."""
        rows = {(context, source): said for context, source, said in self.rows("xx", i18n._found)}
        for group in config.GROUPS.values():
            self.assertTrue(rows["Workbench", english(group["title"])].startswith("["))


if __name__ == "__main__":
    unittest.main()
