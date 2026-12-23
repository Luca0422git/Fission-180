# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is still read of a damaged configuration table (fission180/configurations_repair_core.py)."""

import json
import random
import unittest

from fission180 import configurations_core as core
from fission180 import configurations_repair_core as rc


def table():
    t = core.new_table("Bracket")
    core.add_column(t, {"kind": "parameter", "name": "width", "label": "width"}, "20 mm")
    core.add_column(t, {"kind": "suppress", "object": "Hole", "label": "Hole: Suppress"}, False)
    core.add_column(t, {"kind": "material", "object": "Body", "label": "Body: Physical Material"}, "steel")
    for i in range(5):
        (row,) = core.add_rows(t)
        core.rename_row(t, row, "Size %d" % i)
        core.set_cell(t, row, "c2", "%d mm" % (30 + i))
    return t


def text(t):
    return json.dumps(t, sort_keys=True)  # (as configurations._write)


def fill(t, row_id, column_id):
    """What the design has now, as the caller writes it: a switch for a switch, words for the rest."""
    kind = next(c["kind"] for _theme, c in core.places(t) if c["id"] == column_id)
    core.set_cell(t, row_id, column_id, False if kind in core.SWITCHES else "x")


class Salvage(unittest.TestCase):
    def test_a_whole_table_loses_nothing(self):
        t = table()
        got = rc.salvage(text(t))
        self.assertEqual((got.lost, got.empty, got.active), ([], [], True))
        self.assertEqual({k: got.table[k] for k in ("rows", "columns", "themes")},
                         {k: t[k] for k in ("rows", "columns", "themes")})  # fmt: skip

    def test_cut_off_anywhere(self):
        """Cut off after every 7th letter: never an exception, always a table that can be read, and never
        a value that was not in the first one."""
        t = table()
        whole = text(t)
        values = {r["name"]: r["cells"].get("c2") for r in t["rows"]}
        most = 0
        for end in range(0, len(whole), 7):
            got = rc.salvage(whole[:end])
            if got.table is None:
                continue
            for row in got.table["rows"]:
                kept = row["cells"].get("c2")
                if kept is not None and row["name"] in values:
                    self.assertEqual(kept, values[row["name"]])
            for theme, row_id, column_id in got.empty:  # (the caller's part)
                fill(got.table, row_id, column_id)
            self.assertIsNotNone(core.check(json.loads(json.dumps(got.table))), end)
            most = max(most, len(got.table["rows"]))
            self.assertTrue(got.lost, end)
        self.assertEqual(most, 6)

    def test_one_configuration_overwritten(self):
        t = table()
        whole = text(t)
        at = whole.index('"Size 2"')
        got = rc.salvage(whole[: at - 1] + "\x01\x02#" + whole[at + 10 :])
        names = core.names(got.table)
        self.assertEqual([n for n in names if n.startswith("Size")], ["Size 0", "Size 1", "Size 3", "Size 4"])
        self.assertEqual(len(names), 6)  # (its cells are whole: it is kept without its name)
        nameless = next(r for r in got.table["rows"] if r["name"] not in core.names(t))
        self.assertEqual(nameless["cells"]["c2"], "32 mm")
        self.assertEqual(names.index(nameless["name"]), 3)  # (in its place)

    def test_one_cell_overwritten(self):
        whole = text(table())
        at = whole.index('"33 mm"')
        got = rc.salvage(whole[:at] + "@@@" + whole[at + 7 :])
        self.assertEqual(len(got.table["rows"]), 6)
        row = core.row_named(got.table, "Size 3")
        self.assertEqual(row["cells"]["c4" if "c4" in row["cells"] else "c3"], False)
        self.assertEqual([p[1:] for p in got.empty], [(row["id"], "c2")])

    def test_random_damage(self):
        whole = text(table())
        chance = random.Random(180)
        for _n in range(400):
            letters = list(whole)
            for _k in range(chance.randint(1, 4)):
                at = chance.randrange(len(letters))
                letters[at : at + chance.randint(0, 40)] = chance.choice(["", "{", "}", '"', "\\", "xyz", "[]", ","])
            try:
                got = rc.salvage("".join(letters))
            except rc.Newer:
                continue
            if got.table is None:
                continue
            for _theme, row_id, column_id in got.empty:
                fill(got.table, row_id, column_id)
            self.assertIsNotNone(core.check(got.table), "".join(letters))
            ids = [r["id"] for h in [got.table] + got.table["themes"] for r in h["rows"] + h["columns"]]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertGreater(got.table["next"], max(int(i[1:]) for i in ids))

    def test_pieces_missing(self):
        t = table()
        t["themes"] = []
        got = rc.salvage(text(t))
        self.assertIn("A theme table is lost", " ".join(got.lost))
        self.assertEqual(len(got.table["rows"]), 6)
        t = table()
        t["active"] = "r999"
        self.assertFalse(rc.salvage(text(t)).active)
        t = table()
        del t["columns"][2]
        got = rc.salvage(text(t))
        self.assertIn("Which theme", " ".join(got.lost))
        self.assertIsNotNone(core.check(got.table))

    def test_nothing_left(self):
        for nothing in ("x", "{}", "[]", "null", "3", '{"rows": []}', "\x00" * 50):
            self.assertIsNone(rc.salvage(nothing).table, nothing)

    def test_a_newer_one_is_not_damaged(self):
        t = table()
        t["version"] = core.VERSION + 1
        with self.assertRaises(rc.Newer):
            rc.salvage(text(t))
        t = table()
        t["columns"][0]["kind"] = "colour_of_the_sky"
        with self.assertRaises(rc.Newer):
            rc.salvage(text(t))


if __name__ == "__main__":
    unittest.main()
