# SPDX-License-Identifier: LGPL-2.1-or-later
"""How the files of a Partdown design come in, and what a stranger's folder or zip may not do
(fission180.partdown.files). The zips are made here, in a folder that is thrown away."""

import os
import stat
import struct
import tempfile
import time
import unittest
import zipfile

from fission180.partdown import files, plan

STAND = os.path.join(os.path.dirname(os.path.dirname(__file__)), "fixtures", "partdown", "pen_stand")
PEG = 'partdown 2\npart "Peg" {\nparam d: length = 6\n}\n'
NAMES = ["base.part", "foot.part", "main.asm", "sign.part"]


class Folder(unittest.TestCase):
    def setUp(self):
        self.made = tempfile.TemporaryDirectory()
        self.addCleanup(self.made.cleanup)
        self.top = os.path.join(self.made.name, "design")
        os.mkdir(self.top)

    def put(self, name, content=PEG):
        path = os.path.join(self.top, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as out:
            out.write(content if isinstance(content, bytes) else content.encode("utf-8"))
        return path

    def zipped(self, entries, method=zipfile.ZIP_DEFLATED):
        """A zip of {name or ZipInfo: content}, beside the design's folder."""
        path = os.path.join(self.made.name, "design.zip")
        with zipfile.ZipFile(path, "w", method) as out:
            for name, content in entries:
                out.writestr(name, content, method)
        return path

    def refused(self, source, *words):
        start = time.monotonic()
        with self.assertRaises(files.Refused) as caught:
            files.read(source)
        self.assertLess(time.monotonic() - start, 30.0)
        for word in words:
            self.assertIn(word, caught.exception.reason)
        return caught.exception.reason


class WaysIn(Folder):
    def stand(self):
        out = []
        for name in sorted(os.listdir(STAND)):
            with open(os.path.join(STAND, name), encoding="utf-8") as opened:
                out.append((name, opened.read()))
        return out

    def test_folder_zip_one_file_and_texts_are_the_same(self):
        folder = files.read(STAND)
        self.assertEqual(sorted(folder["files"]), NAMES)
        packed = files.read(self.zipped([("my stand/" + n, t) for n, t in self.stand()]))
        self.assertEqual(packed["files"], folder["files"])
        one = files.read(os.path.join(STAND, "main.asm.txt"))
        self.assertEqual((one["files"], one["main"]), (folder["files"], "main.asm"))
        self.assertEqual(files.read(dict(self.stand()))["files"], folder["files"])
        windows = files.read(self.zipped([(n, t.replace("\n", "\r\n")) for n, t in self.stand()]))
        self.assertEqual(windows["files"], folder["files"])

    def test_one_part_brings_what_it_uses_and_no_more(self):
        found = files.read(os.path.join(STAND, "base.part.txt"))
        self.assertEqual((sorted(found["files"]), found["main"]), (["base.part", "sign.part"], "base.part"))

    def test_with_and_without_txt_and_by_the_first_line(self):
        self.put("a.part")
        self.put("b.part.txt", PEG.replace("Peg", "Other"))
        self.put("notes.txt", "Buy screws.\n")
        self.put("said.txt", "\ufeff// from a chat\npartdown 2\nassembly \"All\" {\n}\n")
        found = files.read(self.top)
        self.assertEqual(sorted(found["files"]), ["a.part", "b.part", "said.asm"])

    def test_meshes_are_left_out_and_named(self):
        self.put("a.part")
        self.put("a.mesh.txt", "partdown 2\n0 0 0\n")
        found = files.read(self.top)
        self.assertEqual(sorted(found["files"]), ["a.part"])
        self.assertEqual([o["file"] for o in found["left_out"]], ["a.mesh.txt"])
        notes = plan.make(found)["findings"]
        self.assertEqual(notes, [])  # (nobody needs them: not worth a word)

    def test_a_step_file_beside_them(self):
        self.put("tools/a.part")
        self.assertNotIn("steps", files.read(self.top))
        self.put("tools/a.step", "ISO-10303-21;\n")
        self.put("all.STP", "ISO-10303-21;\n")
        found = files.read(self.top)
        self.assertEqual((sorted(found["files"]), [s["name"] for s in found["steps"]]), (["a.part"], ["all.STP", "a.step"]))
        one = files.read(os.path.join(self.top, "tools", "a.part"))
        self.assertEqual([s["name"] for s in one["steps"]], ["a.step"])
        packed = files.read(self.zipped([("x/a.part", PEG), ("x/a.step", "ISO-10303-21;\n")]))
        self.assertEqual([(s["name"], s["entry"]) for s in packed["steps"]], [("a.step", "x/a.step")])

    def test_step_files_that_a_line_names(self):
        user = 'partdown 2\npart "A" {\n  a = import("lib/bolt.step")\n  b = cut(import: "../far.step")\n}\n'
        self.put("design/a.part", user)
        self.put("design/lib/bolt.step", b"ISO-10303-21;\nbolt")
        self.put("design/other.step", b"ISO-10303-21;\n")
        self.put("far.step", b"ISO-10303-21;\n")
        one = files.read(os.path.join(self.top, "design", "a.part"))
        self.assertEqual([s["name"] for s in one["steps"]], ["lib/bolt.step"])  # (nothing outside, nothing that nobody names)
        self.assertEqual(files.steps_named(one["files"].values()), {"bolt.step", "far.step"})
        packed = files.read(self.zipped([("x/a.part", user), ("x/lib/bolt.step", b"ISO-10303-21;\nbolt")]))
        stamps = [files.stamp(found["steps"][0]) for found in (one, packed)]
        self.assertEqual(stamps[0], stamps[1])
        self.assertEqual(plan.make(packed)["parts"][0]["steps"][0]["import"], {"step": "lib/bolt.step", "stamp": stamps[0]})
        self.put("design/lib/bolt.step", b"ISO-10303-21;\nBolt")
        self.assertNotEqual(files.stamp(files.read(self.top)["steps"][0]), stamps[0])
        self.assertEqual(files.stamp({"path": os.path.join(self.top, "gone.step")}), "")

    def test_folders_in_folders(self):
        self.put("main.asm", 'partdown 2\nassembly "A" {\nuse x = part("parts/x.part")\n}\n')
        self.put("parts/x.part", 'partdown 2\npart "X" {\nuse y = part("y.part")\n}\n')
        self.put("parts/y.part")
        for source in (self.top, os.path.join(self.top, "main.asm")):
            found = files.read(source)
            self.assertEqual(sorted(found["files"]), ["main.asm", "parts/x.part", "parts/y.part"])
            self.assertEqual(plan.make(found)["findings"], [])

    def test_in_portions(self):
        portions = files.Portions()
        portions.add({"a.part.txt": PEG[:20]})
        portions.add({"a.part.txt": PEG[20:]})
        self.assertEqual(portions.add({"b.part": PEG}), ["a.part", "b.part"])
        self.assertEqual(portions.read()["files"], {"a.part": PEG, "b.part": PEG})
        portions.add({"b.part": PEG + "// again\n"})  # (a whole file: it takes the old one's place)
        self.assertTrue(portions.read()["files"]["b.part"].endswith("again\n"))

    def test_portions_do_not_grow_without_end(self):
        portions = files.Portions()
        with self.assertRaises(files.Refused):
            for _i in range(100):
                portions.add({"a.part": "x" * (files.MAX_ALL // 20)})
        self.assertLessEqual(portions.size, files.MAX_ALL)

    def test_what_is_a_design(self):
        path = self.put("said.txt")
        self.assertTrue(files.looks_like(path))
        self.assertTrue(files.looks_like(self.top))
        self.assertTrue(files.looks_like(self.zipped([("a.part", PEG)])))
        self.assertFalse(files.looks_like(self.put("notes.txt", "Buy screws.")))
        self.assertFalse(files.looks_like(self.put("picture.png", b"\x89PNG\r\n\0\0")))
        self.assertFalse(files.looks_like(os.path.join(self.top, "nothing.part")))

    def test_nothing_to_read(self):
        self.refused(self.top, "no Partdown file")
        self.refused(os.path.join(self.top, "gone.part"), "no such file")
        self.refused(self.put("a.part", "solid cube\n"), "partdown 2")
        self.refused({}, "no Partdown file")

    def test_another_version_is_refused_when_it_is_read(self):
        self.put("a.part", PEG.replace("partdown 2", "partdown 3"))
        found = plan.make(files.read(self.top))["findings"]
        self.assertEqual(found[0]["level"], "refused")
        self.assertIn("3", found[0]["reason"])


class Names(Folder):
    BAD = ("../a.part", "x/../../a.part", "/etc/a.part", "C:/a.part", "C:a.part", "..\\a.part", "\\\\host\\a.part")

    def test_names_that_lead_elsewhere(self):
        for name in self.BAD + ("a\0.part", "a\n.part", ""):
            self.refused({name: PEG})
        for name in self.BAD:
            self.refused(self.zipped([("good.part", PEG), (name, PEG)]))

    def test_a_used_name_does_not_climb_either(self):
        with open(os.path.join(self.made.name, "secret.part"), "w", encoding="utf-8") as out:
            out.write(PEG)
        path = self.put("a.part", 'partdown 2\npart "A" {\nuse s = part("../secret.part")\n}\n')
        self.refused(path, "climbs")

    def test_two_files_with_one_name(self):
        self.refused({"a.part": PEG, "a.part.txt": PEG}, "same name")

    def test_files_that_use_each_other_are_read_once(self):
        self.put("a.part", 'partdown 2\npart "A" {\nuse b = part("b.part")\n}\n')
        self.put("b.part", 'partdown 2\npart "B" {\nuse a = part("a.part")\n}\n')
        found = files.read(os.path.join(self.top, "a.part"))
        self.assertEqual(sorted(found["files"]), ["a.part", "b.part"])
        self.assertIn("circle", plan.make(found)["findings"][0]["reason"])


@unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "links need a right on Windows")
class Links(Folder):
    def setUp(self):
        Folder.setUp(self)
        self.outside = os.path.join(self.made.name, "outside")
        os.mkdir(self.outside)
        with open(os.path.join(self.outside, "s.part"), "w", encoding="utf-8") as out:
            out.write(PEG.replace("Peg", "Secret"))

    def test_links_in_a_folder_are_not_followed(self):
        self.put("a.part")
        os.symlink(os.path.join(self.outside, "s.part"), os.path.join(self.top, "s.part"))
        os.symlink(self.outside, os.path.join(self.top, "more"))
        os.symlink(self.top, os.path.join(self.top, "again"))
        found = files.read(self.top)
        self.assertEqual(list(found["files"]), ["a.part"])
        self.assertIn("links are not followed", found["left_out"][0]["reason"])

    def test_nor_for_a_file_that_is_used(self):
        os.symlink(os.path.join(self.outside, "s.part"), os.path.join(self.top, "s.part"))
        os.symlink(self.outside, os.path.join(self.top, "more"))
        for used in ("s.part", "more/s.part"):
            path = self.put("a.part", 'partdown 2\npart "A" {\nuse s = part("%s")\n}\n' % used)
            self.assertEqual(list(files.read(path)["files"]), ["a.part"])

    def test_a_link_in_a_zip(self):
        entry = zipfile.ZipInfo("s.part")
        entry.create_system = 3
        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
        self.refused(self.zipped([("a.part", PEG), (entry, "/etc/passwd")]), "link")

    def test_a_pipe_does_not_make_it_wait(self):
        self.put("a.part")
        os.mkfifo(os.path.join(self.top, "b.part"))
        self.assertEqual(list(files.read(self.top)["files"]), ["a.part"])


class TooMuch(Folder):
    def test_a_file_that_unpacks_to_far_more(self):
        bomb = b"partdown 2\n" + b" " * (files.MAX_TEXT * 4 + 100)
        path = self.zipped([("a.part", bomb)])
        self.assertLess(os.path.getsize(path), 100000)
        self.refused(path, "too large")

    def test_many_files_that_are_large_together(self):
        big = "partdown 2\n" + "// x\n" * (files.MAX_TEXT // 6)
        self.refused(self.zipped([("p%d.part" % i, big) for i in range(8)]), "too large")
        self.refused({"p%d.part" % i: big for i in range(8)}, "too large")

    def test_a_zip_that_lies_about_its_sizes(self):
        path = self.zipped([("a.part", "partdown 2\n" + " " * 50000)])
        with open(path, "rb") as opened:
            data = bytearray(opened.read())
        place = data.rindex(b"PK\x01\x02")  # (the list at the end: says 20 bytes instead)
        data[place + 24 : place + 28] = struct.pack("<I", 20)
        with open(path, "wb") as out:
            out.write(data)
        try:
            found = files.read(path)
        except files.Refused:
            return
        self.assertLessEqual(len(found["files"]["a.part"]), 50011)

    def test_very_many_files(self):
        self.refused({"p%d.part" % i: PEG for i in range(files.MAX_TAKEN + 1)}, "files")
        self.refused(self.zipped([("p%d.txt" % i, "") for i in range(files.MAX_ENTRIES + 1)]), "files")

    def test_a_large_folder(self):
        for i in range(files.MAX_ENTRIES + 1):
            self.put("n%d.bin" % i, b"")
        self.refused(self.top, "Choose the folder")

    def test_deep_folders_end(self):
        self.put("a.part")
        self.put("/".join("d" * (files.MAX_FOLDERS + 3)) + "/b.part")
        self.assertEqual(list(files.read(self.top)["files"]), ["a.part"])

    def test_a_long_file(self):
        self.refused({"a.part": "partdown 2\n" + " " * files.MAX_TEXT}, "too large")


class Damaged(Folder):
    def test_zero_bytes_and_other_codings(self):
        self.refused(self.put("a.part", PEG.encode() + b"\0"), "not a text file")
        self.refused(self.put("a.part", PEG.encode() + b"// caf\xe9\n"), "UTF-8", "line 5")
        self.assertEqual(files.read(self.put("a.part", PEG.encode("utf-16")))["files"]["a.part"], PEG)
        self.assertEqual(files.read(self.put("a.part", b"\xef\xbb\xbf" + PEG.encode()))["files"]["a.part"], PEG)

    def test_one_bad_file_in_a_folder_is_left_out_with_its_reason(self):
        self.put("a.part")
        self.put("b.part", b"partdown 2\n\xff\xff\xff")
        found = files.read(self.top)
        self.assertEqual((list(found["files"]), found["left_out"][0]["file"]), (["a.part"], "b.part"))

    def test_a_broken_zip(self):
        path = self.zipped([("a.part", PEG * 50), ("b.part", PEG * 50)])
        with open(path, "rb") as opened:
            data = opened.read()
        broken = bytearray(data)
        for k in range(45, 60):
            broken[k] ^= 0xFF
        with open(path, "wb") as out:
            out.write(bytes(broken))
        self.refused(path, "zip")
        with open(path, "wb") as out:
            out.write(data[:-40])
        self.refused(path)

    def test_a_locked_zip(self):
        path = self.zipped([("a.part", PEG)])
        with open(path, "rb") as opened:
            data = bytearray(opened.read())
        for mark, place in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
            data[data.index(mark) + place] |= 1
        with open(path, "wb") as out:
            out.write(data)
        self.refused(path, "password")

    def test_no_text(self):
        self.refused({"a.part": 5}, "text")


if __name__ == "__main__":
    unittest.main()
