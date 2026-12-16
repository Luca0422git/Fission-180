"""The version rules (fission180/version_core.py) and the places that must agree on the version."""

import os
import re
import unittest

from fission180 import __version__, version_core as vc

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.abspath(os.path.join(HERE, "..", ".."))


class OrderTest(unittest.TestCase):
    ORDER = [
        "0.1.0-beta",
        "0.1.0-beta.2",
        "0.1.0-beta.10",
        "0.1.0-rc.1",
        "0.1.0",
        "0.1.1-beta",
        "0.1.1",
        "0.2.0",
        "1.0.0",
    ]

    def test_every_neighbour_pair_is_ordered(self):
        for older, later in zip(self.ORDER, self.ORDER[1:]):
            self.assertLess(vc.parse(older), vc.parse(later), (older, later))
            self.assertTrue(vc.newer(later, older), (later, older))
            self.assertFalse(vc.newer(older, later), (older, later))

    def test_the_whole_list_sorts_to_itself(self):
        shuffled = list(reversed(self.ORDER))
        self.assertEqual(sorted(shuffled, key=vc.parse), self.ORDER)

    def test_numbers_compare_as_numbers(self):
        self.assertTrue(vc.newer("0.10.0", "0.9.0"))
        self.assertTrue(vc.newer("0.1.0-beta.10", "0.1.0-beta.9"))
        # numeric pre-release parts sort before words, a longer list after its prefix
        self.assertTrue(vc.newer("0.1.0-beta", "0.1.0-1"))
        self.assertTrue(vc.newer("0.1.0-beta.1", "0.1.0-beta"))

    def test_equal_versions_are_not_newer(self):
        self.assertFalse(vc.newer("0.1.0-beta", "0.1.0-beta"))
        self.assertEqual(vc.parse("v0.1.0"), vc.parse("0.1.0"))
        self.assertEqual(vc.parse("0.1.0+build5"), vc.parse("0.1.0"))


class NamesTest(unittest.TestCase):
    def test_tag_names_and_a_leading_v_are_accepted(self):
        for text in ("fission180-v0.1.0-beta", "v0.1.0-beta", "0.1.0-beta", " 0.1.0-beta\n"):
            self.assertEqual(vc.canonical(text), "0.1.0-beta", text)
            self.assertEqual(vc.parse(text), vc.parse("0.1.0-beta"), text)

    def test_tag_for(self):
        self.assertEqual(vc.tag_for("0.1.0-beta"), "fission180-v0.1.0-beta")
        self.assertEqual(vc.tag_for("v0.1.0"), "fission180-v0.1.0")
        self.assertEqual(vc.tag_for("fission180-v0.1.0-beta.2"), "fission180-v0.1.0-beta.2")

    def test_is_prerelease(self):
        for text in ("0.1.0-beta", "0.1.0-beta.2", "0.1.0-rc.1", "fission180-v0.1.1-beta"):
            self.assertTrue(vc.is_prerelease(text), text)
        for text in ("0.1.0", "v1.2.3", "0.1.0+build"):
            self.assertFalse(vc.is_prerelease(text), text)


class JunkTest(unittest.TestCase):
    JUNK = [
        None,
        42,
        3.5,
        [],
        {},
        b"0.1.0",
        "",
        " ",
        "beta",
        "0.1",
        "0.1.0.0",
        "a.b.c",
        "01.2.3",
        "0.1.0-",
        "0.1.0-beta..2",
        "0.1.0 beta",
        "fission180-0.1.0",
        "latest",
    ]

    def test_junk_gives_none_and_never_raises(self):
        for text in self.JUNK:
            self.assertIsNone(vc.parse(text), repr(text))
            self.assertIsNone(vc.canonical(text), repr(text))
            self.assertIsNone(vc.tag_for(text), repr(text))
            self.assertFalse(vc.is_prerelease(text), repr(text))
            self.assertFalse(vc.newer(text, "0.1.0"), repr(text))
            self.assertFalse(vc.newer("9.9.9", text), repr(text))


class OneVersionTest(unittest.TestCase):
    def test_the_version_file_the_literal_and_the_package_agree(self):
        path = os.path.join(MODULE, "VERSION")
        if not os.path.isfile(path):
            self.skipTest("no VERSION file next to the module")
        with open(path, encoding="utf-8") as handle:
            text = handle.read().strip()
        self.assertIsNotNone(vc.parse(text), text)
        self.assertEqual(__version__, text)
        with open(os.path.join(MODULE, "fission180", "__init__.py"), encoding="utf-8") as handle:
            literal = re.search(r'_FALLBACK_VERSION = "([^"]+)"', handle.read())
        self.assertIsNotNone(literal)
        self.assertEqual(literal.group(1), text, "update _FALLBACK_VERSION with VERSION")

    def test_it_is_a_beta_for_now(self):
        self.assertTrue(vc.is_prerelease(__version__))


if __name__ == "__main__":
    unittest.main()


class LinesTest(unittest.TestCase):
    """Update lines (docs/superpowers/specs/2026-12-10-update-lines-design.md). Since VR joined the
    main line as a beta (0.1.0-beta.4.5.0) Fission 180 is the only line; the VR line's tags stay
    readable (RETIRED_LINES), the way SciForge's old names did (test_vr_line_ended.py has the rest)."""

    VR_TAG = "fission180-exp-vr-v0.1.0-beta.4.3.2.vr.1"

    def test_the_main_line_and_the_vr_line_that_ended(self):
        self.assertEqual(list(vc.LINES), [vc.MAIN])
        self.assertEqual(vc.LINES[vc.MAIN]["prefix"], "fission180-v")
        self.assertEqual(vc.RETIRED_LINES[vc.EXPERIMENTAL_VR]["prefix"], "fission180-exp-vr-v")
        self.assertEqual(vc.RETIRED_LINES[vc.EXPERIMENTAL_VR]["until"], "0.1.0-beta.4.5.0")
        self.assertEqual(vc.line_label(vc.MAIN), "Fission 180")
        self.assertEqual(vc.line_label(vc.EXPERIMENTAL_VR), "Fission 180")
        for line in list(vc.LINES.values()) + list(vc.RETIRED_LINES.values()):
            # (installs from before the lines read every tag starting with fission180-v)
            self.assertTrue(line["prefix"] == vc.TAG_PREFIX or not line["prefix"].startswith(vc.TAG_PREFIX))

    def test_line_of_a_tag(self):
        self.assertEqual(vc.line_of(self.VR_TAG), "experimental-vr")
        self.assertEqual(vc.line_of("fission180-v0.1.0-beta"), "main")
        for junk in ("junk", "", None, 3, "fission180-exp-vr-vjunk", "sciforge-v0.1.0-beta", "v0.1.0-beta"):
            self.assertIsNone(vc.line_of(junk), junk)

    def test_tag_for_each_line(self):
        self.assertEqual(vc.tag_for("0.1.0-beta"), "fission180-v0.1.0-beta")
        self.assertEqual(vc.tag_for("0.1.0-beta", vc.MAIN), "fission180-v0.1.0-beta")
        self.assertIsNone(vc.tag_for("0.1.0-beta.4.3.2.vr.5", vc.EXPERIMENTAL_VR))  # (ended)
        self.assertIsNone(vc.tag_for("0.1.0-beta", "no-such-line"))

    def test_vr_versions_read_and_sort(self):
        self.assertEqual(vc.canonical(self.VR_TAG), "0.1.0-beta.4.3.2.vr.1")
        self.assertTrue(vc.newer("0.1.0-beta.4.3.2.vr.1", "0.1.0-beta.4.3.2"))
        self.assertTrue(vc.newer("0.1.0-beta.4.3.3.vr.1", "0.1.0-beta.4.3.2.vr.9"))
        self.assertTrue(vc.newer("0.1.0-beta.4.5.0", "0.1.0-beta.4.3.2.vr.4"))

    def test_clean_line(self):
        self.assertEqual(vc.clean_line("main"), "main")
        for other in ("experimental-vr", "", None, "develop", 5):
            self.assertEqual(vc.clean_line(other), "main")

    def test_retired(self):
        self.assertTrue(vc.retired("experimental-vr"))
        for other in ("main", "", None, "develop", 5):
            self.assertFalse(vc.retired(other))


class ProgramLineTest(unittest.TestCase):
    def test_this_tree_says_its_line(self):
        # "main" written out (not just no file): a full install over a VR-line install must
        # overwrite the VR LINE file, never leave it behind
        import fission180

        with open(os.path.join(MODULE, "LINE"), "r", encoding="utf-8") as handle:
            written = handle.readline().strip()
        self.assertEqual(written, "main")
        self.assertEqual(fission180.program_line(), written)

    def test_a_line_file_names_the_line_and_junk_or_an_ended_line_is_main(self):
        import tempfile

        import fission180

        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "LINE")
        for text in ("main\n", "experimental-vr\n", "whatever\n"):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
            self.assertEqual(fission180.program_line(path), "main", text)
        self.assertEqual(fission180.program_line(os.path.join(folder, "missing")), "main")
