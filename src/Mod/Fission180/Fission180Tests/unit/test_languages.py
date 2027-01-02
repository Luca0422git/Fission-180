# SPDX-License-Identifier: LGPL-2.1-or-later
"""The program's texts and their translations (docs/fission180/languages.md): every text a person sees goes through tr()
in a way that can be translated, its translation reaches the window, and every .po file fits the texts it translates.
tools/fission180/languages.py does the looking; here also that it sees what it must and nothing else."""

import os
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", ".."))
TOOLS = os.path.join(ROOT, "tools", "fission180")
if not os.path.isfile(os.path.join(TOOLS, "languages.py")):
    raise unittest.SkipTest("tools/ is not here (an installed Fission 180)")
sys.path.insert(0, TOOLS)

import languages  # noqa: E402
import languages_files  # noqa: E402
import languages_lost  # noqa: E402

MARK = (
    'Write each of these texts as tr("The whole sentence with {places}.") or trn("{n} face", "{n} faces", n) from '
    "fission180/i18n.py (nobody ever sees it? put # no-tr at the end of its line), then run "
    "`python3 tools/fission180/languages.py check` and `... update`."
)
LOST = (
    "Put these together with tfmt() or tjoin() from fission180/i18n.py, or the translation is lost and people see English "
    "(English is wanted there? put # stays-english at the end of the line); `python3 tools/fission180/languages.py lost` "
    "lists them."
)
MEND = (
    "Mend these lines in src/Mod/Fission180/languages/<language>/<file>.po: keep {places}, <tags>, line breaks and & as the "
    "English has them (docs/fission180/languages.md); `python3 tools/fission180/languages.py lint` lists them."
)


class Told(unittest.TestCase):
    def nothing_in(self, rows, what_to_do):
        if rows:
            more = "\n... and %d more" % (len(rows) - 60) if len(rows) > 60 else ""
            self.fail("%d of them.\n%s\n\n%s%s" % (len(rows), what_to_do, "\n".join(rows[:60]), more))


class TheProgram(Told):
    @classmethod
    def setUpClass(cls):
        cls.marks, cls.lost = languages.survey()

    def test_every_text_can_be_translated(self):
        self.nothing_in(languages.told(self.marks), MARK)

    def test_no_translation_is_lost_on_its_way(self):
        self.nothing_in(languages.told(self.lost), LOST)


class TheTranslations(Told):
    def test_they_fit_the_texts(self):
        rows = ["%s/%s" % (code, row) for code in languages_files.CODES for row in languages_files.mistakes(code)]
        self.nothing_in(rows, MEND)


def looked_at(code):
    """What check says of a small program."""
    source = languages.Source(os.path.join(languages.MODULE, "fission180", "example.py"), textwrap.dedent(code))
    return [(line, why) for line, why, _text in languages.findings(source)]


def lost_in(code, **others):
    """The lines of a small program where a translation is lost; `others`: more files of fission180, by their names."""
    texts = dict(others, example=code)
    modules = {"fission180." + name for name in texts} | {"fission180.i18n"}
    files = {}
    for name, text in texts.items():
        source = languages.Source(os.path.join(languages.MODULE, "fission180", name + ".py"), textwrap.dedent(text))
        files[name] = languages_lost.read(source, modules)
    return [line for line, _what, _code in languages_lost.decide(files).get("example", ())]


class WhatCheckSees(unittest.TestCase):
    def assertSees(self, code, words):
        found = looked_at(code)
        self.assertEqual(len(found), 1, (code, found))
        self.assertIn(words, found[0][1], code)

    def test_an_unmarked_text(self):
        for code in (
            'box.setText("Pick a face")',
            'button = QPushButton("Cancel")',
            'raise ValueError("%s has no faces" % name)',
            'text = f"{count} faces"',
            'text = "%s of %s" % (a, b)',
            'words = " ".join(["Strong enough, but heavy."])',
            'name = getattr(body, "Label", "the body")',
            'count("How many faces lie there")',  # (a function of ours, not "..".count)
            'tr("{what} is gone.", what="The body")',
        ):
            self.assertSees(code, "not marked")

    def test_what_nobody_sees_is_left_alone(self):
        for code in (
            'log("could not read the file")',
            'thing.setObjectName("Fission180 Box")',
            'if mode == "Two sides": pass',
            'path = os.path.join(folder, "My designs here")',
            'x = "a sentence that says so"  # no-tr',
            '# no-tr: begin\nx = "a whole block of it"\n# no-tr: end',
            'label.setStyleSheet("color: red; border: none")',
            'box.setSuffix(" mm")',
            'box.addItem("%.4g x %.4g mm" % size)',
            'action.setToolTip("Ctrl+Shift+F")',
            '"""What the file is about."""',
        ):
            self.assertEqual(looked_at(code), [], code)

    def test_a_mark_that_cannot_work(self):
        for code, words in (
            ("tr(name)", "needs the text itself"),
            ('tr("Pick " + what)', "needs the text itself"),
            ('tr("Pick a %s" % what)', "needs the text itself"),
            ('tr("Pick a %s") % what', "% after tr()"),
            ('tr("Pick a {body}.", face=1)', "no {face}"),
            ('tr("{body} and {face}", body=1)', "nothing is given for {face}"),
            ('tr("Put it in {}")', "without a name"),
            ('tr("{value} is gone.", value=1)', "says nothing to a translator"),
            ('tr("{words}: not found", words=1)', "says nothing to a translator"),
            ('tr("Found {list}", list=1)', "says nothing to a translator"),
            ('tr("From {x1}", x1=1)', "says nothing to a translator"),
            ('tr("{count} faces picked", count=1)', "trn("),
            ('tr("Pick a face") + tr(" of the body")', "a piece of a sentence"),
            ('tr("The part is {how}", how="thicker" if up else "thinner")', "an English word"),
            ('tfmt("{a} is not a face", a=1)', "words in it"),
            ('" and ".join(names)', "an English word between"),
            ('x = "" if n == 1 else "s"', "a plural made by hand"),
        ):
            found = looked_at(code)
            self.assertTrue(any(words in why for _line, why in found), (code, found))

    def test_a_mark_as_it_should_be(self):
        for code in (
            'tr("Pick a face of {body}.", body=name)',
            'tr("Open", about="state: not closed")',
            'trn("{n} face", "{n} faces", len(faces))',
            'tr("At most {count} faces.", count=9)',
            'tr("At {x}, {y}", x=1, y=2)',
            'tr("{value} MB", value=3)',
            'text = tr("Not on this device: {reason}").replace("{reason}", why)',
            'tfmt("<b>{title}</b>: {size} mm", title=a, size=b)',
            'tjoin(", ", names)',
            "view.tr(point)",
        ):
            self.assertEqual(looked_at(code), [], code)


class WhatLostSees(unittest.TestCase):
    def test_the_ways_to_lose_one(self):
        for code in (
            '"%s: %s" % (tr("Radius"), 5)',
            'f"{tr(\'Radius\')} 5"',
            '"{}: {}".format(tr("Radius"), 5)',
            '", ".join([tr("Radius"), "x"])',
            '", ".join(tr("Radius") for a in b)',
            'textwrap.fill(tr("Radius"))',
            'name = tr("Radius"); y = "%s %s" % (name, 5)',
            'rows = []; rows.append(tr("Radius")); y = " ".join(rows)',
            'T = {"r": tr("Radius")}; y = "%s %s" % (T[k], 5)',
            'T = [("r", tr("Radius"))]; y = ["%s %s" % (b, 5) for a, b in T]',
        ):
            self.assertEqual(lost_in(code), [1], code)

    def test_through_functions_fields_and_other_files(self):
        code = """
            from . import words
            from .words import title
            class Box:
                def __init__(self):
                    self.name = words.NAME
                def text(self):
                    return title()
                def both(self):
                    return "%s: %s" % (self.name, 1), "%s: %s" % (self.text(), 2)
            """
        other = 'NAME = tr("Radius")\ndef title():\n    return tr("Depth") if x else ""\n'
        self.assertEqual(lost_in(code, words=other), [10, 10])
        self.assertEqual(lost_in(code, words='NAME = "Radius"\ndef title():\n    return "Depth"\n'), [])

    def test_where_nothing_is_lost(self):
        for code in (
            'tfmt("{name}: {size}", name=tr("Radius"), size=5)',
            'tjoin(", ", [tr("Radius"), "x"])',
            '"<b>%s</b>" % tr("Radius")',
            'tr("Radius") + ": 5"',
            'tr("Radius").strip()',
            'log("%s: %s" % (tr("Radius"), 5))',
            'obj.Label = "%s %s" % (tr("Radius"), 5)',
            '"%s: %s" % (tr("Radius"), 5)  # stays-english',
            '"%s: %s" % (english(tr("Radius")), 5)',
            'T = {"r": tr("Radius"), "size": 5}; y = "%s %s" % (T["size"], 5)',
            'T = [("r", tr("Radius"))]; y = ["%s %s" % (a, 5) for a, b in T]',
            'os.path.join(folder, tr("Radius"))',
        ):
            self.assertEqual(lost_in(code), [], code)


class WhatLintSees(unittest.TestCase):
    def wrong(self, source, text, code="de", many=None):
        return languages_files.problems(code, source, many, text, languages_files.i18n.PLURALS[code][0])

    def test_a_translation_that_does_not_fit(self):
        for source, text, words in (
            ("Pick {body}.", "Auswählen.", "{body} is lost"),
            ("Pick {body}.", "{Körper} auswählen.", "{body} is lost"),
            ("One\nTwo", "Eins Zwei", "line breaks"),
            ("&File", "Datei", "the &"),
            ("Save", "S&ichern", "the &"),
            ("<b>Big</b> one", "Großes", "tags"),
            ("STEP (*.step);;STL (*.stl)", "STEP (*.step)", "list"),
        ):
            found = self.wrong(source, text)
            self.assertTrue(any(words in why for why in found), (text, found))
        self.assertTrue(self.wrong("{n} face", ["{n} Fläche"], many="{n} faces"))

    def test_one_that_fits(self):
        for source, text, code in (
            ("Pick {body}.", "{body} auswählen.", "de"),
            ("&File", "&Datei", "de"),
            ("&File", "文件(&F)", "zh-CN"),
            ("Search & replace", "Suchen & ersetzen", "de"),
            ("R&D", "F&E", "de"),
            ("a&nbsp;b", "a b", "de"),
        ):
            self.assertEqual(self.wrong(source, text, code), [], text)
        self.assertEqual(self.wrong("{n} face", ["Eine Fläche", "{n} Flächen"], many="{n} faces"), [])

    def test_a_whole_file(self):
        head = 'msgid ""\nmsgstr "Plural-Forms: nplurals=2; plural=(n != 1);\\n"\n\n'
        good = 'msgid "Pick {body}."\nmsgstr "{body} auswählen."\n\n'
        half = 'msgid "{n} face"\nmsgid_plural "{n} faces"\nmsgstr[0] "{n} Fläche"\nmsgstr[1] ""\n\n'
        for text, words in (
            (head + good, ""),
            (good, "Plural-Forms"),
            (head + good + good, "only one of them counts"),
            (head + half, "a form is still empty"),
            (head + good + "msgstr without marks\n", "cannot be read"),
        ):
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(languages_files, "FOLDER", folder):
                os.mkdir(os.path.join(folder, "de"))
                with open(os.path.join(folder, "de", "sketch.po"), "w", encoding="utf-8") as stream:
                    stream.write(text)
                found = languages_files.mistakes("de")
            self.assertEqual(len(found), 1 if words else 0, (words, found))
            self.assertIn(words, "".join(found))


if __name__ == "__main__":
    unittest.main()
