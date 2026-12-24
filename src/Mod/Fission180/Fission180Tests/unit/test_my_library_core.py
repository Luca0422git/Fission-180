# SPDX-License-Identifier: LGPL-2.1-or-later
"""My Library's rules (my_library_core): folder, categories, facts in a design file, index, search, providers. Without
FreeCAD; every part here is a small file made by the test."""

import os
import shutil
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import my_library_core as core  # noqa: E402
from fission180 import versions  # noqa: E402

XML = """<?xml version='1.0' encoding='utf-8'?>
<Document SchemaVersion="4" FileVersion="1">
    <Properties Count="2" TransientCount="0">
        <Property name="Label" type="App::PropertyString"><String value="Müller &amp; Söhne"/></Property>%s
    </Properties>
    <Objects Count="1"><Object type="Part::Feature" name="Meta"/></Objects>
    <ObjectData Count="1"><Object name="Meta"><Properties Count="1"><Property name="Meta" type="App::PropertyMap">
    <Map count="0"></Map></Property></Properties></Object></ObjectData>
</Document>
"""
META = """
        <Property name="Meta" type="App::PropertyMap" status="1">
            <Map count="1">
                <Item key="Other.Key" value="a &lt; b"/>
            </Map>
        </Property>"""


def make_design(path, meta=META, more=()):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("Document.xml", (XML % meta).encode("utf-8"))
        archive.writestr("Body.Shape.brp", b"shape" * 100)
        for name, data in more:
            archive.writestr(name, data)
    return path


class Case(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="my-library-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def part(self, relative, **facts):
        path = make_design(os.path.join(self.root, "Mechanical", *relative.split("/")) + ".FCStd")
        if facts:
            core.write_facts(path, facts)
        return path


class NameTests(unittest.TestCase):
    def test_a_name_a_file_can_have(self):
        self.assertEqual(core.clean_name("1/4-20 x 1"), "1-4-20 x 1")
        self.assertEqual(core.clean_name('Plate 1/4" thick'), "Plate 1-4 in thick")
        self.assertEqual(core.clean_name("../../etc/passwd"), "-..-etc-passwd".strip(" ."))
        self.assertEqual(core.clean_name(" ... "), "")

    def test_a_category_stays_in_the_library(self):
        self.assertEqual(core.clean_category("Fasteners / Metric"), "Fasteners/Metric")
        for bad in ("", "..", "../..", "/", "\\..\\"):
            self.assertEqual(core.clean_category(bad), core.OTHER, bad)
        self.assertEqual(core.clean_category(".git"), "git")

    def test_the_name_of_a_downloaded_file(self):
        self.assertEqual(core.name_of_file("/x/91290A115_Socket Head Screw.STEP"), "91290A115_Socket Head Screw")
        self.assertTrue(core.score(entry("91290A115_Socket Head Screw"), "91290a115 socket"))

    def test_a_part_number_or_words(self):
        for text, yes in (("91290A115", True), ("HBN5-40", True), ("m3 nut", False), ("bearing", False), ("", False), ("M3", False)):
            self.assertEqual(core.looks_like_a_number(text), yes, text)

    def test_facts_are_one_line_and_a_link_is_a_web_address(self):
        self.assertEqual(core.clean_fact("supplier", " McMaster\n-Carr\x00 "), "McMaster -Carr")
        self.assertEqual(core.clean_fact("link", "file:///etc/passwd"), "")
        self.assertEqual(core.clean_fact("link", "javascript:alert(1)"), "")
        self.assertEqual(core.clean_fact("link", "https://example.com/a"), "https://example.com/a")
        self.assertEqual(len(core.clean_fact("words", "x" * 5000)), core.MOST_FACT)


class FactsTests(Case):
    def test_written_and_read_and_everything_else_stays(self):
        path = self.part("Fasteners/Screw")
        with zipfile.ZipFile(path) as archive:
            before = archive.read("Document.xml").decode()
        core.write_facts(path, {"supplier": 'M & "S" <ß>', "number": "91290A115"})
        facts = core.read_facts(path)
        self.assertEqual((facts["supplier"], facts["number"], facts["license"]), ('M & "S" <ß>', "91290A115", ""))
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(archive.namelist(), ["Document.xml", "Body.Shape.brp"])  # (FreeCAD reads them in this order)
            self.assertEqual(archive.read("Body.Shape.brp"), b"shape" * 100)
            after = archive.read("Document.xml").decode()
        self.assertIn('key="Other.Key" value="a &lt; b"', after)
        self.assertEqual(before[before.index("<Objects") :], after[after.index("<Objects") :])
        core.write_facts(path, {"supplier": "", "number": ""})
        self.assertEqual(core.read_facts(path)["supplier"], "")
        self.assertNotIn(core.META, versions.read_design_xml(path))
        self.assertEqual(os.listdir(os.path.dirname(path)), ["Screw.FCStd"])  # (nothing left beside it)

    def test_a_design_without_the_property(self):
        path = make_design(os.path.join(self.root, "old.FCStd"), meta="")
        core.write_facts(path, {"number": "7"})
        self.assertEqual(core.read_facts(path)["number"], "7")
        self.assertIn('<Properties Count="3"', versions.read_design_xml(path))

    def test_the_picture(self):
        path = self.part("A/B")
        core.write_facts(path, {}, picture=b"\x89PNG one")
        core.write_facts(path, {"number": "1"}, picture=b"\x89PNG two")
        self.assertEqual(versions.thumbnail_bytes(path), b"\x89PNG two")
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(archive.namelist().count("thumbnails/Thumbnail.png"), 1)

    def test_the_stamp_is_of_the_part_not_of_its_facts(self):
        path = self.part("A/B")
        stamp = core.content_stamp(path)
        core.write_facts(path, {"number": "1", "supplier": "x"}, picture=b"\x89PNG")
        self.assertEqual(core.content_stamp(path), stamp)
        other = make_design(os.path.join(self.root, "x.FCStd"), more=[("More.brp", b"1")])
        self.assertNotIn(core.content_stamp(other), ("", stamp))
        self.assertEqual(core.content_stamp(self.root), "")

    def test_a_file_that_is_no_design(self):
        path = os.path.join(self.root, "x.FCStd")
        for data in (b"", b"not a zip"):
            with open(path, "wb") as handle:
                handle.write(data)
            with self.assertRaises(core.LibraryError):
                core.read_facts(path)
            with self.assertRaises(core.LibraryError):
                core.write_facts(path, {"number": "1"})
            with open(path, "rb") as handle:
                self.assertEqual(handle.read(), data)

    def test_a_huge_or_hostile_document_is_not_read_on(self):
        path = os.path.join(self.root, "x.FCStd")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("Document.xml", b" " * (core.MOST_HEAD + (1 << 20)))
        with self.assertRaises(core.LibraryError):
            core.read_facts(path)
        bomb = META.replace("a &lt; b", "&bomb;")
        self.assertEqual(core.read_facts(make_design(path, meta=bomb))["supplier"], "")


class IndexTests(Case):
    def index(self):
        return core.Index(self.root, os.path.join(self.root, "cache", "index.json")).load()

    def test_an_empty_library(self):
        index = self.index()
        index.refresh()
        self.assertEqual((index.entries(), index.offline), ([], False))

    def test_parts_facts_and_the_cache(self):
        path = self.part("Fasteners/Metric/M5 screw", supplier="ACME", number="A1")
        self.part("loose")
        os.makedirs(os.path.join(self.root, "Mechanical", versions.TRASH_FOLDER))
        make_design(os.path.join(self.root, "Mechanical", versions.TRASH_FOLDER, "gone.FCStd"))
        make_design(os.path.join(self.root, "Mechanical", "loose.versions", "v1.FCStd"))
        index = self.index()
        self.assertTrue(index.refresh())
        self.assertFalse(index.refresh())
        found = {e.name: e for e in index.entries()}
        self.assertEqual(sorted(found), ["M5 screw", "loose"])
        self.assertEqual(found["loose"].category, core.OTHER)
        entry = found["M5 screw"]
        self.assertEqual((entry.category, entry.supplier, entry.number, entry.path, entry.key), ("Fasteners/Metric", "ACME", "A1", path, "mech:Fasteners/Metric/M5 screw.FCStd"))
        read, core.read_facts = core.read_facts, None  # (the next one must not read a file again)
        try:
            again = self.index()
            self.assertEqual(len(again.entries()), 2)
            again.refresh()
        finally:
            core.read_facts = read
        self.assertEqual({e.number for e in again.entries()}, {"A1", ""})
        core.write_facts(path, {"number": "B2"})
        self.assertTrue(again.refresh())
        self.assertIn("B2", {e.number for e in again.entries()})

    def test_a_broken_cache_and_a_broken_part(self):
        self.part("A")
        with open(os.path.join(self.root, "Mechanical", "B.FCStd"), "wb") as handle:
            handle.write(b"half a file")
        os.makedirs(os.path.join(self.root, "cache"))
        for text in ("", "[]", '{"version": 1, "root": "%s", "parts": {"x": 3}}' % self.root):
            with open(os.path.join(self.root, "cache", "index.json"), "w") as handle:
                handle.write(text)
            index = self.index()
            index.refresh()
            self.assertEqual({e.name: bool(e.note) for e in index.entries()}, {"A": False, "B": True})

    def test_a_folder_that_cannot_be_reached_keeps_its_parts_listed(self):
        drive = self.root
        self.root = os.path.join(drive, "nas", "My Library")
        self.part("A")
        index = core.Index(self.root, os.path.join(drive, "index.json"))
        index.refresh()
        away = os.path.join(drive, "away")
        os.rename(self.root, away)
        self.assertTrue(index.refresh())
        self.assertTrue(index.offline)
        self.assertIn("cannot be reached", index.entries()[0].note)
        os.rename(away, self.root)
        self.assertTrue(index.refresh())
        self.assertEqual(index.entries()[0].note, "")
        os.makedirs(os.path.join(drive, "nas", "Other"))  # (the drive is there, the library was thrown away)
        shutil.rmtree(self.root)
        self.assertTrue(index.refresh())
        self.assertEqual((index.entries(), index.offline), ([], False))

    def test_the_same_download_is_found(self):
        self.part("A", digest="abc")
        index = self.index()
        index.refresh()
        self.assertEqual(index.same("abc").name, "A")
        self.assertIsNone(index.same("other"))
        self.assertIsNone(index.same(""))


class ChangeTests(Case):
    def test_a_free_name(self):
        path = self.part("Fasteners/Screw")
        self.assertEqual(core.free_path(self.root, "Fasteners", "Screw"), path.replace("Screw.F", "Screw 2.F"))

    def test_rename_and_another_category(self):
        path = self.part("A/One")
        self.part("A/Two")
        os.makedirs(os.path.join(self.root, "Mechanical", "A", "One.versions"))
        with self.assertRaises(core.LibraryError):
            core.move_part(self.root, path, name="Two")
        with self.assertRaises(core.LibraryError):
            core.move_part(self.root, path, name=" .. ")
        self.assertEqual(core.move_part(self.root, path), path)
        new = core.move_part(self.root, path, name="1/4 pin", category="B/C")
        self.assertEqual(os.path.relpath(new, self.root), os.path.join("Mechanical", "B", "C", "1-4 pin.FCStd"))
        self.assertTrue(os.path.isfile(new) and os.path.isdir(new[:-6] + ".versions"))
        self.assertFalse(os.path.exists(path))

    def test_only_what_is_in_the_library_is_changed(self):
        outside = make_design(os.path.join(self.root, "outside.FCStd"))
        for change in (core.move_part, core.trash_part):
            with self.assertRaises(core.LibraryError):
                change(self.root, outside)
        self.assertTrue(os.path.isfile(outside))
        for key in ("../../outside.FCStd", "", "A/../../../outside.FCStd", "/etc/passwd"):
            with self.assertRaises(core.LibraryError):
                core.part_path(self.root, key)

    def test_removed_is_in_the_trash_folder(self):
        path = self.part("A/One")
        target = core.trash_part(self.root, path)
        self.assertTrue(os.path.isfile(target) and versions.TRASH_FOLDER in target)
        self.assertFalse(os.path.exists(os.path.dirname(path)))  # (the empty category goes)
        self.assertTrue(os.path.isdir(os.path.join(self.root, "Mechanical")))


def entry(name, **more):
    return core.Entry("mech:" + name, name, **more)


class SearchTests(unittest.TestCase):
    PARTS = [
        entry("Socket head screw M5x16", category="Fasteners/Metric", supplier="McMaster-Carr", number="91290A228"),
        entry("Socket head screw M5x20", category="Fasteners", supplier="McMaster-Carr", number="91290A242"),
        entry("Screwdriver holder", category="Other"),
        entry("Motor", category="Motors and Actuators", words="nema 17 stepper"),
        entry("Pin 1-4-20", category="Fasteners"),
    ]

    def names(self, words="", category=""):
        return [e.name for e in core.pick(self.PARTS, words, category)]

    def test_words(self):
        self.assertEqual(self.names("m5 x 16"), ["Socket head screw M5x16"])
        self.assertEqual(self.names("M5×16"), ["Socket head screw M5x16"])
        self.assertEqual(self.names("1/4-20"), ["Pin 1-4-20"])
        self.assertEqual(self.names("stepper motor"), ["Motor"])
        self.assertEqual(self.names("91290a242"), ["Socket head screw M5x20"])
        self.assertEqual(self.names("screw")[-1], "Screwdriver holder")  # (a whole word first)
        self.assertEqual(self.names("screw zebra"), [])

    def test_categories(self):
        self.assertEqual(self.names(category="Fasteners"), ["Pin 1-4-20", "Socket head screw M5x16", "Socket head screw M5x20"])
        self.assertEqual(self.names("screw", "Fasteners/Metric"), ["Socket head screw M5x16"])


class ProviderTests(unittest.TestCase):
    def setUp(self):
        kept = (list(core.PROVIDERS), list(core.PROVIDER_MODULES), dict(core._state))
        self.said = []
        core.PROVIDERS[:] = []
        core.PROVIDER_MODULES[:] = ["no_such_module_at_all"]
        core._state.update(read=False, warn=self.said.append)

        def back():
            core.PROVIDERS[:], core.PROVIDER_MODULES[:] = kept[0], kept[1]
            core._state.update(kept[2])

        self.addCleanup(back)

    def test_all_are_asked_and_one_that_fails_is_left_out(self):
        class Good:
            kind = "electronic"

            def search(self, words, category="", limit=200):
                return core.pick([entry("LM317", kind="electronic"), entry("LM317 own", kind="electronic", origin=core.FISSION)], words, category, limit)

            def categories(self):
                return ["Regulators"]

            def can_take(self, path):
                return path.endswith(".kicad_sym")

            def add_files(self, paths, **_facts):
                return core.Report(added=[entry(os.path.basename(p)) for p in paths])

        class Bad:
            kind = "mechanical"

            def search(self, words, category="", limit=200):
                raise RuntimeError("broken")

        good = core.register(Good())
        core.register(Bad())
        core.register(good)
        self.assertEqual([e.name for e in core.search("lm317")], ["LM317", "LM317 own"])
        self.assertEqual(core.search("lm317", kind="mechanical"), [])
        self.assertEqual(len(self.said), 2)
        self.assertEqual(core.categories("electronic"), {"Regulators": 0})
        self.assertIs(core.provider_of(entry("x", kind="electronic")), good)
        report = core.add_files(["/a/x.kicad_sym", "/a/y.exe"])
        self.assertEqual((len(report.added), len(report.refused)), (1, 1))
        self.assertIn("y.exe was not added", report.text())


if __name__ == "__main__":
    unittest.main()
