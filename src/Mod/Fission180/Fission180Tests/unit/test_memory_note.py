# SPDX-License-Identifier: LGPL-2.1-or-later
"""memory_note: the memory lines written on Android (phones, tablets, the Quest)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from fission180 import memory_note  # noqa: E402

STATUS = """Name:\tpython3
VmPeak:\t 2000000 kB
VmHWM:\t  819200 kB
VmRSS:\t  512000 kB
VmSwap:\t   10240 kB
Threads:\t12
"""


class MemoryNoteTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.status = os.path.join(self.folder, "status")
        with open(self.status, "w", encoding="utf-8") as handle:
            handle.write(STATUS)
        self.old_env = os.environ.get("F180_RESULTS_DIR")
        memory_note.STATE.update({"t0": None, "notes": []})

    def tearDown(self):
        if self.old_env is None:
            os.environ.pop("F180_RESULTS_DIR", None)
        else:
            os.environ["F180_RESULTS_DIR"] = self.old_env

    def test_read_takes_the_three_fields_in_megabytes(self):
        values = memory_note.read(self.status)
        self.assertEqual(values, {"VmHWM": 800.0, "VmRSS": 500.0, "VmSwap": 10.0})

    def test_unreadable_file_gives_nothing(self):
        self.assertEqual(memory_note.read(os.path.join(self.folder, "missing")), {})

    def test_line_says_it_in_plain_words(self):
        line = memory_note.text("window up", {"VmRSS": 500.0, "VmHWM": 800.0, "VmSwap": 10.0}, 12.4)
        self.assertEqual(line, "Memory (window up at 12 s): in use 500 MB, most so far 800 MB, swapped out 10 MB")
        self.assertEqual(memory_note.text("x", {}), "Memory (x): not readable")

    def test_nothing_written_on_a_pc(self):
        os.environ.pop("F180_RESULTS_DIR", None)
        self.assertIsNone(memory_note.note("window up"))

    def test_shared_logs_folder_only_with_all_files_access(self):
        self.assertIsNone(memory_note.shared_logs_folder({"F180_SHARED_DOCUMENTS": "/docs"}))
        self.assertEqual(memory_note.shared_logs_folder({"F180_SHARED_DOCUMENTS": "/docs", "F180_ALL_FILES_ACCESS": "1"}),
                         os.path.join("/docs", "Fission 180 Logs"))
        self.assertIsNone(memory_note.shared_logs_folder({"F180_ALL_FILES_ACCESS": "1"}))

    def test_a_copy_goes_to_the_shared_documents(self):
        os.environ["F180_RESULTS_DIR"] = self.folder
        docs = os.path.join(self.folder, "Documents")
        old = {k: os.environ.get(k) for k in ("F180_SHARED_DOCUMENTS", "F180_ALL_FILES_ACCESS")}
        os.environ.update({"F180_SHARED_DOCUMENTS": docs, "F180_ALL_FILES_ACCESS": "1"})
        try:
            line = memory_note.note("window up")
            with open(os.path.join(docs, "Fission 180 Logs", memory_note.FILE), encoding="utf-8") as handle:
                self.assertIn(line, handle.read())
        finally:
            for key, value in old.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def test_android_writes_the_file(self):
        os.environ["F180_RESULTS_DIR"] = self.folder
        line = memory_note.note("window up")
        self.assertTrue(line.startswith("Memory (window up at 0 s): "))
        with open(os.path.join(self.folder, memory_note.FILE), encoding="utf-8") as handle:
            self.assertIn(line, handle.read())


if __name__ == "__main__":
    unittest.main()
