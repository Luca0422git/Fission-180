# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which paths are Partdown designs, and how one gets into a project folder (fission180.partdown.intake and the Data
Panel's own rules). No FreeCAD."""

import os
import shutil
import tempfile
import unittest
import zipfile

from fission180 import data_panel_core, versions
from fission180.partdown import files, intake, plan

STAND = os.path.join(os.path.dirname(os.path.dirname(__file__)), "fixtures", "partdown", "pen_stand")
PEG = 'partdown 2\npart "Peg" {\n  sketch s on xy { a = circle(d: 6) }\n  body = extrude(s, 10)\n}\n'


class Paths(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top)

    def put(self, name, text=PEG):
        path = os.path.join(self.top, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as out:
            out.write(text)
        return path

    def zipped(self, name, inside):
        path = os.path.join(self.top, name)
        with zipfile.ZipFile(path, "w") as out:
            for one, text in inside.items():
                out.writestr(one, text)
        return path

    def test_what_is_a_design(self):
        for path in (STAND, self.put("peg.part"), self.put("peg.part.txt"), self.put("said.txt"),
                     self.zipped("peg.zip", {"project/peg.part.txt": PEG})):  # fmt: skip
            self.assertTrue(intake.mine(path), path)

    def test_everything_else_goes_on_as_before(self):
        other = os.path.join(self.top, "other")
        os.makedirs(other)
        for path in (self.put("notes.txt", "Buy screws."), self.zipped("photos.zip", {"a.png": "x"}), other,
                     self.put("half.part", "half a download"), self.put("robot.asm", "mov ax, 1"),
                     os.path.join(self.top, "gone.zip"), "", None):  # fmt: skip
            self.assertFalse(intake.mine(path), path)

    def test_a_design_file_is_not_looked_into(self):
        """Every .FCStd is a zip as well: its ending is enough."""
        self.assertFalse(intake.mine(self.zipped("peg.FCStd", {"peg.part": PEG})))

    def test_it_is_asked_once_for_a_file_that_stays(self):
        path, asked = self.put("peg.part"), []
        real = files.looks_like
        files.looks_like = lambda one: asked.append(one) or real(one)
        self.addCleanup(setattr, files, "looks_like", real)
        self.assertTrue(all(intake.mine(path) for _i in range(50)))
        self.assertEqual(len(asked), 1)
        self.put("peg.part", "Now it is something else.")
        self.assertFalse(intake.mine(path))

    def test_names(self):
        for path, name in (("/a/Pen stand.partdown.zip", "Pen stand"), ("/a/stand/", "stand"), ("C:\\b\\c.zip", "c"),
                           ("/a/main.asm.txt", "main"), ("/a/lid.v2.part", "lid.v2")):  # fmt: skip
            self.assertEqual(intake.name_of(path.replace("\\", "/")), name)

    def test_upload_makes_one_card(self):
        project = os.path.join(self.top, "project")
        os.makedirs(project)
        self.assertEqual(data_panel_core.upload_kind(STAND), "partdown")
        first, second = intake.pack(STAND, project), intake.pack(STAND, project)
        self.assertEqual([os.path.basename(p) for p in (first, second)], ["pen_stand.partdown.zip", "pen_stand 2.partdown.zip"])
        self.assertEqual(files.read(first)["files"], files.read(STAND)["files"])
        self.assertEqual(sorted(os.listdir(project)), ["pen_stand 2.partdown.zip", "pen_stand.partdown.zip"])
        _folders, cards = versions.list_folder(project)
        self.assertEqual([(c["name"], c["cad"]) for c in cards], [("pen_stand 2.partdown.zip", True), ("pen_stand.partdown.zip", True)])
        self.assertTrue(data_panel_core.draggable(first))
        self.assertEqual(data_panel_core.upload_kind(first), "cad")  # (copied as it is)

    def test_upload_of_the_first_file_takes_the_ones_it_uses(self):
        made = intake.pack(os.path.join(STAND, "main.asm.txt"), self.top)
        self.assertEqual(sorted(files.read(made)["files"]), ["base.part", "foot.part", "main.asm", "sign.part"])

    def test_other_files_are_not_taken_by_upload(self):
        self.assertIsNone(data_panel_core.upload_kind(self.put("notes.txt", "Buy screws.")))
        self.assertIsNone(data_panel_core.upload_kind(self.zipped("photos.zip", {"a.png": "x"})))
        self.assertIsNone(data_panel_core.upload_kind(self.top))

    def test_a_design_of_which_nothing_can_be_built_is_refused_with_its_reason(self):
        with self.assertRaises(intake.Refused) as said:
            intake.look({"peg.part": PEG.replace("partdown 2", "partdown 3")})
        self.assertIn("peg.part", str(said.exception))
        with self.assertRaises(intake.Refused):
            intake.look(os.path.join(self.top, "gone"))

    def test_expected_values(self):
        row = {"peg": {"volume_mm3": 282.7, "bbox_mm": [-3, -3, 0, 3, 3, 10]}}
        path = self.put("expected.json", '{"peg": {"volume_mm3": 282.7, "bbox_mm": [-3, -3, 0, 3, 3, 10]}}')
        self.assertEqual(intake.expected(row), intake.expected(path))
        self.assertIsNone(intake.expected(None))
        for wrong in ("{not json", os.path.join(self.top, "gone.json"), {"peg": {"volume_mm3": 1}}, {"peg": 3}):
            with self.assertRaises(intake.Refused):
                intake.expected(wrong)


class LaidOver(unittest.TestCase):
    """The files of an update in place of the ones that the design was made of."""

    def setUp(self):
        read = files.read(STAND)
        self.kept = {"files": read["files"], "main": plan.make(read)["main"], "title": "Pen stand"}
        self.base = read["files"]["base.part"].replace("thick: length = 12", "thick: length = 14")

    def laid(self, given, main=None):
        source, result, notes = intake.laid_over({"files": given, "main": main}, self.kept)
        self.assertEqual(result["title"], "Pen stand")
        return source, notes

    def test_one_file_of_several(self):
        source, notes = self.laid({"base.part": self.base})
        self.assertEqual((set(source["files"]), source["files"]["base.part"]), (set(self.kept["files"]), self.base))
        self.assertIn("they stay as they were: ", notes[0])

    def test_one_file_that_lies_in_another_folder_now(self):
        source, _notes = self.laid({"new/base.part": self.base})
        self.assertEqual((set(source["files"]), source["files"]["base.part"]), (set(self.kept["files"]), self.base))

    def test_the_first_file_has_another_name(self):
        given = dict(self.kept["files"], **{"stand.asm": self.kept["files"][self.kept["main"]]})
        del given[self.kept["main"]]
        source, notes = self.laid(given, "stand.asm")
        self.assertEqual(source["main"], self.kept["main"])
        self.assertEqual(notes, ["%s has another name now: stand.asm." % self.kept["main"]])

    def test_a_file_that_is_not_used_any_more_goes(self):
        text = self.kept["files"][self.kept["main"]]
        rows = [row for row in text.splitlines(True) if "foot" not in row]
        source, notes = self.laid({self.kept["main"]: "".join(rows)})
        self.assertNotIn("foot.part", source["files"])
        self.assertNotIn("foot.part", " ".join(notes))

    def test_files_of_another_design(self):
        with self.assertRaises(intake.Refused) as said:
            intake.laid_over({"files": {"peg.part": PEG}, "main": "peg.part"}, self.kept)
        self.assertIn("belongs to Pen stand", str(said.exception))


if __name__ == "__main__":
    unittest.main()
