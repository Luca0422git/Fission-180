# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's code keeps no Python object of a layout item (fission180/layout_items.py).

PySide keeps the object of a layout item as long as its layout's when Python asks a layout for
an item (itemAt(i), itemAtPosition()) or adds a filled layout to a placed one (addLayout,
insertLayout); Qt deletes the item on its own and the object then comes back for the next
widget made at its address (CI 2026-12-16, neon_panels: "'QWidgetItem' object has no attribute
'objectName'"). So the app goes through layout_items: add_layout / insert_layout / release /
holding / sub_layouts. The GUI scenario layout_items_released checks what is left after real
use; this test keeps the calls from coming back in code that scenario does not reach.
"""

import os
import re
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
PACKAGE = os.path.join(ROOT, "fission180")

# calls that make PySide keep item objects (layout_items.py itself makes them and lets go)
DIRECT = re.compile(r"\.(addLayout|insertLayout|itemAtPosition)\(")
# a layout's itemAt(index) (a view's itemAt(pos) gives a row, no layout item)
BY_INDEX = re.compile(r"\.itemAt\(\s*(\d+|i|j|k|n|index|row|col|count)\s*\)")
# files that walk a layout by index on purpose and call layout_items.release() after it
RELEASED = {"appearance_edit_ui.py"}


def _sources():
    for folder, _dirs, files in os.walk(PACKAGE):
        for name in sorted(files):
            if name.endswith(".py") and name != "layout_items.py":
                yield os.path.join(folder, name)


def _code_lines(path):
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            code = line.split("#", 1)[0]
            if code.strip():
                yield number, code


class LayoutItemsKept(unittest.TestCase):
    def test_no_add_layout_or_item_at_position(self):
        found = [
            "%s:%d %s" % (os.path.relpath(path, PACKAGE), number, code.strip())
            for path in _sources()
            for number, code in _code_lines(path)
            if DIRECT.search(code)
        ]
        self.assertEqual(found, [], "use layout_items.add_layout / insert_layout instead")

    def test_no_layout_walk_by_index_left_held(self):
        found = []
        for path in _sources():
            name = os.path.basename(path)
            hits = [
                "%s:%d %s" % (name, number, code.strip())
                for number, code in _code_lines(path)
                if BY_INDEX.search(code)
            ]
            if not hits:
                continue
            with open(path, encoding="utf-8") as handle:
                releases = "layout_items.release(" in handle.read()
            if name not in RELEASED or not releases:
                found.extend(hits)
        self.assertEqual(
            found, [], "walk with layout_items.holding / sub_layouts, or release() after it"
        )

    def test_the_helpers_are_there(self):
        with open(os.path.join(PACKAGE, "layout_items.py"), encoding="utf-8") as handle:
            text = handle.read()
        for name in ("def add_layout", "def insert_layout", "def release", "def holding",
                     "def sub_layouts", "def is_widget", "def live_items", "invalidate("):
            self.assertIn(name, text)


if __name__ == "__main__":
    unittest.main()
