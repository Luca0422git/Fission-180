# SPDX-License-Identifier: LGPL-2.1-or-later
"""A kernel call sent to another program that gives no answer leaves no folder behind
(fission180/kernel_outside.py): each holds the parts it was sent, many MB for a big design."""

import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from fission180 import kernel_outside


class Shape:
    def exportBrep(self, path):
        with open(path, "w") as handle:
            handle.write("part")


class NoFolderLeft(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.temp, ignore_errors=True)
        patches = [
            mock.patch.object(tempfile, "tempdir", self.temp),
            mock.patch.object(kernel_outside, "_safe_point", lambda what: None),
            mock.patch.object(kernel_outside, "_command", lambda: sys.executable),
            mock.patch.object(kernel_outside, "log", lambda text: None),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def _run(self, worker):
        path = os.path.join(self.temp, "worker.py")
        with open(path, "w") as handle:
            handle.write(worker)
        with mock.patch.object(kernel_outside, "_worker_file", lambda: path):
            found = kernel_outside._outside("is_valid", [Shape()], "checking")
        os.remove(path)
        return found

    def test_the_program_ends_without_an_answer(self):
        self.assertIsNone(self._run("pass\n"))
        self.assertEqual(os.listdir(self.temp), [])

    def test_it_says_it_could_not(self):
        self.assertIsNone(self._run("open('done.json', 'w').write('{\"ok\": false}')\n"))
        self.assertEqual(os.listdir(self.temp), [])

    def test_an_answer_keeps_its_folder_for_the_caller(self):
        answer, folder = self._run(
            "open('answer.json', 'w').write('{\"value\": true}')\n"
            "open('done.tmp', 'w').write('{\"ok\": true}')\n"
            "import os; os.rename('done.tmp', 'done.json')\n"
        )
        self.assertEqual(answer, {"value": True})
        self.assertTrue(os.path.isdir(folder))


if __name__ == "__main__":
    unittest.main()
