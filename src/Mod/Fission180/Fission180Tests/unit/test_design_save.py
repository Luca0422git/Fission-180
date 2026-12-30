# SPDX-License-Identifier: LGPL-2.1-or-later
"""Saving a design whole or not at all (fission180/design_save.py), with a pretend FreeCAD
document whose saveCopy writes a small zip. The same in real FreeCAD: scenario files_save_safe."""

import errno
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import design_save as ds  # noqa: E402
from fission180 import versions  # noqa: E402


class Doc:
    Name = "Doc"
    Partial = False
    Tip = None

    def __init__(self, path="", text="one"):
        self.FileName, self.Label, self.LastModifiedDate, self.Uid = path, "Mine", "then", "u"
        self.text, self.cut, self.seen = text, None, []

    def saveCopy(self, path):
        self.seen.append((ds.is_stage(path), ds.final_path(path)))
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("Document.xml", "<Document>%s</Document>" % self.text)
            archive.writestr("Box.Shape.brp", self.text * 5000)
        if self.cut:  # a full disk: FreeCAD says nothing
            with open(path, "r+b") as handle:
                handle.truncate(self.cut)


def text_of(path):
    return versions.read_design_xml(path)[len("<Document>") : -len("</Document>")]


class Packing(unittest.TestCase):
    """pack and finish_copy: FreeCAD's unpacked file made small away from the window."""

    # (a part's name as FreeCAD writes it: plain bytes, no word about what letters they are)
    ODD = "Gehäuse.png".encode("utf-8")

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.path = os.path.join(self.root, "a.tmp.FCStd")
        self.parts = [("Document.xml", b"<Document>x</Document>" * 900), ("B.Shape.bin", os.urandom(5000)),
                      ("A.Shape.bin", b"shape" * 40000), ("Empty.txt", b""), ("0123456789a.png", b"png" * 50)]
        with zipfile.ZipFile(self.path, "w") as archive:
            archive.comment = b"FreeCAD Document"
            for name, data in self.parts:
                archive.writestr(zipfile.ZipInfo(name, (2026, 12, 28, 23, 59, 58)), data)
        with open(self.path, "rb") as handle:
            raw = handle.read()
        with open(self.path, "wb") as handle:
            handle.write(raw.replace(b"0123456789a.png", self.ODD.ljust(15, b"_")[:15]))

    def read(self, path=None):
        with zipfile.ZipFile(path or self.path) as archive:
            self.assertIsNone(archive.testzip())
            return [(i.orig_filename, i.date_time, archive.read(i)) for i in archive.infolist()], archive.comment

    def test_the_same_parts_in_the_same_order_and_smaller(self):
        before, size = self.read(), os.path.getsize(self.path)
        for threads, group in ((1, ds.GROUP), (3, 2000)):
            target = os.path.join(self.root, "packed%d" % threads)
            told = []
            with mock.patch.object(ds, "GROUP", group):  # (enterContext is Python 3.11's; a release is tested with 3.10 too)
                ds.pack(self.path, target, 1, lambda done, total: told.append((done, total)), None, threads)
            self.assertEqual(self.read(target), before)
            self.assertLess(os.path.getsize(target), size / 4)
            self.assertTrue(ds.whole(target))
            total = sum(len(data) for _name, data in self.parts)
            self.assertEqual(told[-1], (total, total))
        with open(target, "rb") as handle:
            self.assertEqual(handle.read().count(self.ODD.ljust(15, b"_")[:15]), 2)  # (its bytes, both lists)

    def test_an_empty_shape_is_written_as_one(self):
        """(an empty part made FreeCAD say "Reading failed from embedded file" at every opening)"""
        with zipfile.ZipFile(self.path, "a") as archive:
            archive.writestr("Box.SuppressedShape.bin", b"")
        ds.finish_copy(self.path)
        with zipfile.ZipFile(self.path) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read("Box.SuppressedShape.bin"), ds.NO_SHAPE)
            self.assertEqual(archive.read("Empty.txt"), b"")

    def test_a_note_at_the_end(self):
        """Which sheets were not drawn yet when the file was written (drawing_late)."""
        before = self.read()[0]
        for text in ("; one, two", "; \u00e4"):
            ds.add_note(self.path, text)
        self.assertEqual(ds.note(self.path), "FreeCAD Document; one, two; \u00e4")
        self.assertEqual(self.read()[0], before)
        self.assertTrue(ds.whole(self.path))
        ds.finish_copy(self.path)
        self.assertEqual(ds.note(self.path), "FreeCAD Document; one, two; \u00e4")
        with open(self.path, "ab") as file:
            file.write(b"more")
        self.assertRaises(ValueError, ds.add_note, self.path, "x")
        self.assertEqual(ds.note(os.path.join(self.root, "none")), "")

    def test_drawings_that_were_not_drawn_yet_say_so(self):
        """The sign on their views (drawing_sign) is put in while the file is packed, whatever happened to it before."""
        text = '<ObjectData><Object name="View"><Property name="Caption" type="s"><String value="%s"/></Property></Object></ObjectData>'
        for packed, level in ((False, 1), (True, 1), (False, 0)):
            kind = zipfile.ZIP_DEFLATED if packed else zipfile.ZIP_STORED
            with zipfile.ZipFile(self.path, "w", kind) as archive:
                archive.comment = b"FreeCAD Document"
                archive.writestr("Document.xml", text % "A" + " " * 30000)
                archive.writestr("GuiDocument.xml", text % "A")
                archive.writestr("B.Shape.bin", b"shape" * 5000)
            ds.add_note(self.path, "; sheets: Drawing")
            ds.add_note(self.path, ds.drawing_sign.NOTE + "View")
            with mock.patch.object(ds, "_chosen_level", return_value=level):
                ds.finish_copy(self.path)
                with mock.patch.object(ds.drawing_sign, "put", side_effect=AssertionError("twice")):
                    ds.finish_copy(self.path)
            parts, note = self.read()
            self.assertEqual(parts[0][2].decode(), text % ds.drawing_sign.on("A") + " " * 30000)
            self.assertEqual(parts[1][2].decode(), text % "A")
            self.assertEqual(note, b"FreeCAD Document; sheets: Drawing")
            self.assertEqual(os.listdir(self.root), ["a.tmp.FCStd"])

    def test_a_drawing_without_its_sign_is_a_whole_file_all_the_same(self):
        ds.add_note(self.path, ds.drawing_sign.NOTE + "View")  # (no such view)
        before = self.read()[0]
        ds.finish_copy(self.path)
        self.assertEqual(self.read()[0], before)
        ds.add_note(self.path, ds.drawing_sign.NOTE + "View")
        with mock.patch.object(ds, "_replace", side_effect=OSError(errno.EIO, "broken off")):
            ds.finish_copy(self.path)
        self.assertEqual(self.read()[0], before)
        self.assertEqual((ds.damage(self.path), os.listdir(self.root)), ("", ["a.tmp.FCStd"]))

    def test_the_note_stays_when_links_are_written_anew(self):
        ds.add_note(self.path, "; sheets: Drawing")
        versions.write_design_xml(self.path, "<Document>new</Document>")
        self.assertEqual((ds.note(self.path), text_of(self.path)), ("FreeCAD Document; sheets: Drawing", "new"))

    def test_finished_under_its_own_name(self):
        before, size = self.read(), os.path.getsize(self.path)
        ds.finish_copy(self.path)
        self.assertEqual(self.read(), before)
        self.assertLess(os.path.getsize(self.path), size / 4)
        self.assertEqual(os.listdir(self.root), ["a.tmp.FCStd"])
        with mock.patch.object(ds, "pack", side_effect=AssertionError("packed twice")):
            ds.finish_copy(self.path)

    def test_no_room_for_a_second_file(self):
        before = self.read()
        with mock.patch.object(ds.zlib, "compressobj", side_effect=OSError(errno.ENOSPC, "full")):
            ds.finish_copy(self.path)
        self.assertEqual(self.read(), before)
        self.assertEqual(os.listdir(self.root), ["a.tmp.FCStd"])

    def test_stopped_on_the_way(self):
        before = self.read()
        with self.assertRaises(ds.Stopped):
            ds.finish_copy(self.path, stopped=lambda: True)
        self.assertEqual(self.read(), before)
        self.assertEqual(os.listdir(self.root), ["a.tmp.FCStd"])

    def test_a_part_that_reads_wrong_is_not_packed_as_if_it_were_right(self):
        with open(self.path, "r+b") as handle:
            at = handle.read().index(b"shapeshape")
            handle.seek(at)
            handle.write(b"SHAPE")
        with self.assertRaises(Exception):
            ds.pack(self.path, os.path.join(self.root, "packed"), 1)

    def test_no_room_for_the_unpacked_file(self):
        doc, room = Doc("", "two"), []
        real = Doc.saveCopy

        def small_disk(path):
            doc.cut = None if room else 300  # the first try (unpacked) does not fit
            room.append(path)
            real(doc, path)

        doc.saveCopy = small_disk
        target = os.path.join(self.root, "b.FCStd")
        ds.write_copy(doc, target, packed=False)
        self.assertEqual((len(room), text_of(target)), (2, "two"))


class Saving(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.design = os.path.join(self.root, "Part.FCStd")
        self.scratch = os.path.join(self.root, "scratch")
        self.doc = Doc()
        ds.save(self.doc, self.design, backups=1).done()

    def left(self):
        return sorted(n for n in os.listdir(self.root) if n not in ("Part.FCStd", "scratch"))

    def test_first_save(self):
        self.assertEqual((self.doc.FileName, self.doc.Label), (self.design, "Part"))
        self.assertNotEqual(self.doc.LastModifiedDate, "then")
        self.assertTrue(ds.whole(self.design))
        self.assertEqual(self.left(), [])
        self.assertEqual(self.doc.seen, [(True, self.design)])
        self.assertFalse(ds.is_stage(self.design))

    def test_the_older_file_becomes_the_one_backup(self):
        for text in ("two", "three"):
            self.doc.text = text
            ds.save(self.doc, backups=1).done()
        self.assertEqual(text_of(self.design), "three")
        self.assertEqual(len(self.left()), 1, self.left())
        self.assertEqual(text_of(os.path.join(self.root, self.left()[0])), "two")

    def test_quick_saves_with_the_same_time(self):
        """(a USB stick's times go in steps of 2 s)"""
        for keep, left in ((1, ["six"]), (2, ["five", "six"])):
            texts = ["two", "three", "four", "five", "six", "seven"]
            with mock.patch.object(ds.os.path, "getmtime", return_value=1.7e9):
                for text in texts:
                    self.doc.text = text
                    ds.save(self.doc, backups=keep).done()
            kept = [text_of(os.path.join(self.root, name)) for name in self.left()]
            self.assertEqual(sorted(kept), left)

    def test_no_hard_links_here(self):
        self.doc.text = "two"
        with mock.patch.object(ds.os, "link", side_effect=OSError(errno.EPERM, "no")):
            ds.save(self.doc, backups=1).done()
            self.assertEqual(text_of(self.design), "two")
            self.assertEqual(len(self.left()), 1)

    def test_cut_off_by_a_full_disk(self):
        self.doc.text, self.doc.cut = "two", 300
        for how in ({}, {"remote": True, "scratch": self.scratch}):
            with self.assertRaises(ds.SaveError) as caught:
                ds.save(self.doc, backups=1, **how)
            self.assertIn("disk is full", str(caught.exception))
            self.assertIsNone(caught.exception.stage)
            self.assertEqual(text_of(self.design), "one")
            self.assertEqual(self.left(), [])
        self.assertFalse(ds.saving())

    def test_a_failed_save_as_keeps_its_file_and_name(self):
        with self.assertRaises(ds.SaveError):
            ds.save(self.doc, os.path.join(self.design, "sub", "Other.FCStd"))
        self.assertEqual((self.doc.FileName, self.doc.Label), (self.design, "Part"))

    def test_network_drive(self):
        self.doc.text, seen = "two", []

        def runner(work):
            return work(lambda done, total: seen.append((done, total)), lambda: False)

        saved = ds.save(self.doc, remote=True, scratch=self.scratch, runner=runner, backups=0)
        self.assertEqual(text_of(self.design), "two")
        self.assertEqual(saved.sha1, versions.file_sha1(self.design))
        self.assertEqual(versions.file_sha1(saved.source), saved.sha1)
        self.assertEqual(seen[-1][0], seen[-1][1])
        saved.done()
        self.assertEqual(os.listdir(self.scratch), [])
        self.assertEqual(self.left(), [])

    def test_network_drive_goes_away_half_way(self):
        self.doc.text = "two"

        def gone(done, total):
            raise OSError(errno.EIO, "gone")

        with self.assertRaises(ds.SaveError) as caught:
            ds.save(self.doc, remote=True, scratch=self.scratch, runner=lambda w: w(gone, None))
        self.assertIn("stopped answering", str(caught.exception))
        self.assertEqual(text_of(self.design), "one")
        self.assertEqual(text_of(caught.exception.stage), "two")  # (kept on this computer)
        self.assertEqual(self.left(), [])
        ds.drop_stage(caught.exception.stage)
        self.assertEqual(os.listdir(self.scratch), [])

    def test_stopped(self):
        self.doc.text = "two"
        with self.assertRaises(ds.Stopped):
            ds.save(
                self.doc, remote=True, scratch=self.scratch, runner=lambda w: w(None, lambda: True)
            )
        self.assertEqual(text_of(self.design), "one")
        self.assertEqual(self.left(), [])

    def test_renames_refused(self):
        self.doc.text = "two"
        with mock.patch.object(ds.os, "replace", side_effect=PermissionError(13, "held")), (
            mock.patch.object(ds, "REPLACE_PAUSE_S", 0)
        ):
            ds.save(self.doc, backups=1).done()
            self.assertEqual(text_of(self.design), "two")
            self.doc.text = "three"
            ds.save(self.doc, direct=True, scratch=self.scratch).done()
        self.assertEqual(text_of(self.design), "three")
        self.assertEqual(self.left(), [])

    def test_no_link_and_the_move_refused_brings_the_old_one_back(self):
        new = os.path.join(self.root, "new")
        shutil.copy(self.design, new)
        real, calls = os.replace, []

        def replace(a, b):
            calls.append((a, b))
            if a == new:
                raise PermissionError(13, "held")
            real(a, b)

        with mock.patch.object(ds.os, "link", side_effect=OSError), mock.patch.object(
            ds.os, "replace", replace
        ), mock.patch.object(ds, "REPLACE_PAUSE_S", 0):
            with self.assertRaises(PermissionError):
                ds._swap(new, self.design, 1, None)
        self.assertEqual(text_of(self.design), "one")

    def test_part_read_for_a_link_is_never_saved(self):
        self.doc.Partial = True
        with self.assertRaises(ds.SaveError):
            ds.save(self.doc)
        self.assertEqual(text_of(self.design), "one")

    def test_one_save_at_a_time(self):
        def runner(work):
            with self.assertRaises(ds.SaveError):
                ds.save(self.doc)
            return work(None, None)

        ds.save(self.doc, runner=runner).done()
        self.assertFalse(ds.saving())

    def test_old_stages_are_swept(self):
        old = os.path.join(self.scratch, ds.STAGE_PREFIX + "old")
        os.makedirs(old)
        os.utime(old, (1000, 1000))
        ds.save(self.doc, remote=True, scratch=self.scratch).done()
        self.assertEqual(os.listdir(self.scratch), [])

    def test_whole(self):
        self.assertTrue(ds.whole(self.design))
        with open(self.design, "rb") as handle:
            data = handle.read()
        for name, bad in (("cut", data[:-30]), ("hole", b"\0" * 400 + data[400:]), ("none", b"")):
            path = os.path.join(self.root, name)
            with open(path, "wb") as handle:
                handle.write(bad)
            self.assertFalse(ds.whole(path), name)

    def test_damage(self):
        def made(name, xml, data=b"x" * 3000, method=zipfile.ZIP_STORED):
            path = os.path.join(self.root, name)
            with zipfile.ZipFile(path, "w", method) as archive:
                archive.writestr("Document.xml", xml)
                archive.writestr("Box.Shape.brp", data)
            return path

        part = '<Part file="Box.Shape.brp"/><XLink file="../Other.FCStd"/><Part file=""/>'
        good = made("good.FCStd", part)
        self.assertEqual(ds.damage(good), "")
        self.assertEqual(ds.damage(self.design), "")
        self.assertIn("missing", ds.damage(made("lost.FCStd", part + '<Part file="A.Shape.brp"/>')))
        self.assertIn("not there", ds.damage(os.path.join(self.root, "none.FCStd")))
        with open(good, "rb") as handle:
            data = handle.read()
        hole = data.replace(b"x" * 200, b"\0" * 200, 1)
        for name, bad, words in (
            ("empty.FCStd", b"", "empty"),
            ("cut.FCStd", data[: len(data) // 2], "cut off"),
            ("text.FCStd", b"hello", "no design"),
            ("hole.FCStd", hole, "cannot be read"),
        ):
            path = os.path.join(self.root, name)
            with open(path, "wb") as handle:
                handle.write(bad)
            self.assertIn(words, ds.damage(path), name)
        self.assertEqual(ds.damage(os.path.join(self.root, "hole.FCStd"), full=False), "")


class BrokenOff(unittest.TestCase):
    """The notes of running saves: what a crash in the middle leaves can be found."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.design = os.path.join(self.root, "Part.FCStd")
        self.scratch = os.path.join(self.root, "scratch")
        self.doc = Doc()

    def crash(self, where):
        """Fission 180 goes down at `where` of a save: nothing after it runs."""

        class Gone(BaseException):
            pass

        def die(*_args, **_more):
            raise Gone()

        with mock.patch.object(ds, where, die), mock.patch.object(ds, "_remove"):
            with self.assertRaises(Gone):
                ds.save(self.doc, self.design, scratch=self.scratch, base={"size": 7})

    def test_nothing_is_left_after_a_save(self):
        ds.save(self.doc, self.design, scratch=self.scratch).done()
        self.assertEqual(os.listdir(self.scratch), [])

    def test_a_whole_stage_is_the_newest_work(self):
        self.crash("publish")
        found = ds.broken_off(self.scratch, lambda _pid: False)
        self.assertEqual([(e["design"], e["whole"], e["base"]) for e in found], [(self.design, True, {"size": 7})])
        self.assertEqual(text_of(found[0]["stage"]), "one")
        ds.forget_broken_off(found[0])
        self.assertEqual((os.listdir(self.root), os.listdir(self.scratch)), (["scratch"], []))

    def test_a_save_still_running_in_another_window_is_left_alone(self):
        self.crash("publish")
        self.assertEqual(ds.broken_off(self.scratch, lambda _pid: True), [])

    def test_a_stage_cut_off_is_no_work(self):
        self.crash("settle")
        found = ds.broken_off(self.scratch, lambda _pid: False)
        with open(found[0]["stage"], "r+b") as handle:
            handle.truncate(100)
        self.assertEqual([e["whole"] for e in ds.broken_off(self.scratch, lambda _pid: False)], [False])

    def test_a_note_cut_off(self):
        os.makedirs(self.scratch)
        with open(os.path.join(self.scratch, "save-1.json"), "w") as handle:
            handle.write('{"desi')
        found = ds.broken_off(self.scratch, lambda _pid: False)
        self.assertEqual([e["whole"] for e in found], [False])
        ds.forget_broken_off(found[0])
        self.assertEqual(os.listdir(self.scratch), [])

    def test_only_a_stage_folder_is_ever_removed(self):
        os.makedirs(self.scratch)
        note = os.path.join(self.scratch, "save-1.json")
        open(note, "w").close()
        mine = os.path.join(self.root, "mine", "design.FCStd")
        os.makedirs(os.path.dirname(mine))
        ds.forget_broken_off({"stage": mine, "note": note})
        self.assertTrue(os.path.isdir(os.path.dirname(mine)))


if __name__ == "__main__":
    unittest.main()
