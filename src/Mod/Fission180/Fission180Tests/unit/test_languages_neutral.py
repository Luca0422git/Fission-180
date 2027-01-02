# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design, a script and an AI tool are the same in every language (docs/fission180/dev/languages-neutral.md). Here what
needs no FreeCAD: the AI tools' names, parameters and descriptions, the words of scripts and of files that are read
again, and that the program never puts a translated word into a design. The designs themselves, the tools' answers and
the files they write: headless/languages_check.py and run_tests.sh's run_gui_languages."""

import ast
import glob
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import i18n_freecad  # noqa: E402
from Fission180Tests import saved_design  # noqa: E402

# what a program in one language says of its AI tools, its scripts and its files, as JSON (run by a Python of its own:
# the tables are read while the modules are)
TOLD = """
import json, sys
sys.path.insert(0, sys.argv[1])
from fission180 import code_examples, code_help, code_words, i18n, parameters_core, parameters_file
from fission180.ai import catalog, mcp_core
said = {"language": i18n.language(), "marked": isinstance(i18n.tr("Origin"), i18n.Text)}
said["tools"] = catalog.mcp_tools()
said["catalogue"] = catalog.catalogue()
said["chat"] = catalog.chat_tools()
said["list"] = catalog.tool_list()
said["help"] = {t["name"]: catalog.tool_help(t["name"]) for t in said["tools"]}
said["overview"] = catalog.help_text()
said["columns"] = list(parameters_file.COLUMNS)
for module in (code_help, code_words, code_examples):
    for name in sorted(vars(module)):
        value = getattr(module, name)
        if name.isupper() and isinstance(value, (str, list, tuple, dict)):
            said["%s.%s" % (module.__name__, name)] = value
print(json.dumps(said, default=lambda v: type(v).__name__, sort_keys=True))
"""


def told(language):
    env = dict(os.environ, FISSION180_LANGUAGE=language, PYTHONIOENCODING="utf-8")
    run = subprocess.run([sys.executable, "-c", TOLD, ROOT], env=env, capture_output=True, timeout=300)
    if run.returncode:
        raise AssertionError(run.stderr.decode("utf-8", "replace")[-2000:])
    return json.loads(run.stdout.decode("utf-8").splitlines()[-1])


class Same(unittest.TestCase):
    def test_what_a_program_says_of_its_tools_and_scripts(self):
        english = told("en")
        self.assertGreater(len(english["tools"]), 200)
        for language in ("xx", "ar"):
            other = told(language)
            self.assertEqual(other.pop("language"), language)
            self.assertTrue(other.pop("marked"))  # (its texts do have a translation)
            for key, value in other.items():
                self.assertEqual(value, english[key], "%s in %s" % (key, language))

    def test_no_translated_word_is_put_into_a_design(self):
        """FreeCAD's properties begin with a capital (obj.Label, body.Description): never = shown(...)."""
        wrong = []
        for path in glob.glob(os.path.join(ROOT, "fission180", "**", "*.py"), recursive=True):
            with open(path, encoding="utf-8") as stream:
                text = stream.read()
            if "shown" not in text or "i18n" not in text:
                continue
            tree = ast.parse(text)
            names = {
                a.asname or a.name
                for node in ast.walk(tree)
                if isinstance(node, ast.ImportFrom) and (node.module or "").endswith("i18n")
                for a in node.names
                if a.name == "shown"
            }

            def translated(value):
                return any(
                    (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in names)
                    for n in ast.walk(value)
                )

            for node in ast.walk(tree):
                if isinstance(node, ast.Assign) and translated(node.value):
                    hit = any(isinstance(t, ast.Attribute) and t.attr[:1].isupper() for t in node.targets)
                elif isinstance(node, ast.Call) and any(translated(a) for a in node.args):
                    name = getattr(node.func, "attr", getattr(node.func, "id", ""))
                    hit = name in ("setattr", "addObject", "addProperty", "setExpression", "SetString", "newDocument")
                else:
                    continue
                if hit:
                    wrong.append("%s:%d" % (os.path.relpath(path, ROOT), node.lineno))
        self.assertEqual(wrong, [], "the English belongs there: drop shown()")


class TheComparing(unittest.TestCase):
    """saved_design.py: blind to what no two savings share, and to nothing else."""

    OBJECTS = (
        '<Objects>\n  <Object type="Part::Box" name="Box" id="%d" />\n  <Object type="App::Line" name="Axis" id="%d" />\n'
        '</Objects>\n<Data>\n  <Object name="Box">\n    <String value="%s"/>\n  </Object>\n</Data>\n'
    )

    def differ(self, ours, base):
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for name, text in (("a", ours), ("b", base)):
                paths.append(os.path.join(folder, name + ".FCStd"))
                with zipfile.ZipFile(paths[-1], "w") as pack:
                    pack.writestr("Document.xml", text)
                    pack.writestr("Box.Shape.brp", name)
            return saved_design.differences(*paths)

    def test_the_same_design(self):
        ours = self.OBJECTS % (700, 701, "made 2027-01-01T10:00:00Z")
        self.assertEqual(self.differ(ours, self.OBJECTS % (31, 32, "made 2026-12-31T09:30:11Z")), [])

    def test_another_word_number_or_translation(self):
        base = self.OBJECTS % (1, 2, "XY-plane 12.5")
        for words in ("XY-Ebene 12.5", "XY-plane 12,5", "XY-plane 12.6"):
            self.assertEqual(len(self.differ(self.OBJECTS % (1, 2, words), base)), 1, words)
        ours = self.OBJECTS % (1, 2, "[X\u00dd-pl\u00e5\u00f1\u00e9\u00b7\u00b7]")
        self.assertIn("holds the translated", self.differ(ours, ours)[0])

    def test_a_place_in_the_timeline_from_a_small_first_number(self):
        """A rank is counted from the design's first id; 15 from 4 on came out as 3 (the remainder), and failed a run."""
        rank = '<Property name="Fission180Rank" type="x">\n<Float value="%s"/>\n'
        said = lambda first, at: self.OBJECTS % (first, first + 1, "") + rank % at  # noqa: E731
        self.assertEqual(self.differ(said(4, "15.0"), said(700, "711.0")), [])
        self.assertEqual(len(self.differ(said(4, "15.0"), said(700, "712.0"))), 1)

    def test_the_numbers_of_what_is_in_a_sketch(self):
        """Hole with another number of previews: the same design; an edge of another kind is another one."""
        line = ('<Geometry type="Part::%s" id="%d" migrated="1">\n<GeoExtensions count="1">\n'
                '<GeoExtension type="Sketcher::SketchGeometryExtension" id="%d" geometryLayer="0"/>\n')
        base = self.OBJECTS % (1, 2, "") + line % ("GeomPoint", 43, 43)
        self.assertEqual(self.differ(self.OBJECTS % (1, 2, "") + line % ("GeomPoint", 46, 46), base), [])
        self.assertEqual(len(self.differ(self.OBJECTS % (1, 2, "") + line % ("GeomCircle", 43, 43), base)), 1)

    def test_the_colours_of_a_step_file(self):
        """Written in another order at each start: the same; another colour on a body: not."""
        def step(*coloured):
            lines = ["#1 = BODY('a');", "#2 = BODY('b');"]
            lines.append("#10 = MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',(%s),#1);" % ",".join("#%d" % (20 + 2 * i) for i in range(len(coloured))))
            for i, (body, colour) in enumerate(coloured):
                lines += ["#%d = STYLED_ITEM('color',(#%d),#%d);" % (20 + 2 * i, 21 + 2 * i, body), "#%d = COLOUR_RGB('',%s);" % (21 + 2 * i, colour)]
            return saved_design._step("\n".join(lines).encode())

        self.assertEqual(step((1, "1.,0.,0."), (2, "0.,0.,1.")), step((2, "0.,0.,1."), (1, "1.,0.,0.")))
        self.assertNotEqual(step((1, "1.,0.,0."), (2, "0.,0.,1.")), step((1, "0.,0.,1."), (2, "1.,0.,0.")))


class FreeCADsNames(unittest.TestCase):
    """i18n_freecad's file of "translations" that are the English."""

    def test_qt_finds_every_word(self):
        data = i18n_freecad.qm()
        at, parts = 16, {}
        while at < len(data):
            tag, size = struct.unpack(">BI", data[at : at + 5])
            parts[tag] = data[at + 5 : at + 5 + size]
            at += 5 + size
        places = [struct.unpack(">II", parts[0x42][i : i + 8]) for i in range(0, len(parts[0x42]), 8)]
        self.assertEqual(places, sorted(places))  # (Qt looks with a binary search)
        found = set()
        for number, start in places:
            self.assertEqual(parts[0x69][start], 3)
            size = struct.unpack(">I", parts[0x69][start + 1 : start + 5])[0]
            word = parts[0x69][start + 5 : start + 5 + size].decode("utf-16-be")
            self.assertEqual(i18n_freecad._hash(word.encode("utf-8")), number)
            found.add(word)
        self.assertEqual(found, {w for texts in i18n_freecad.WORDS.values() for w in texts.split("|")})

    def test_every_file_of_freecads_is_asked_about(self):
        for place, word in i18n_freecad._PROBES:
            self.assertIn(word, i18n_freecad.WORDS[place].split("|"))


if __name__ == "__main__":
    unittest.main()
