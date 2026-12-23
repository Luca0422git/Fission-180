# SPDX-License-Identifier: LGPL-2.1-or-later
"""The configuration table as plain data (fission180/configurations_core.py)."""

import json
import unittest

from fission180 import configurations_core as core
from fission180.parameters_core import _replace
from fission180.parameters_text import replace_names


def aspect(kind, name):
    if kind == "parameter":
        return {"kind": kind, "name": name, "label": name}
    return {"kind": kind, "object": name, "label": name}


class Rows(unittest.TestCase):
    def setUp(self):
        self.t = core.new_table("Bracket")
        self.first = self.t["rows"][0]["id"]
        self.width = core.add_column(self.t, aspect("parameter", "width"), "20 mm")

    def test_new_rows_copy_the_active_one(self):
        a, b = core.add_rows(self.t, 2)
        self.assertEqual(core.names(self.t), ["Bracket", "Configuration 2", "Configuration 3"])
        core.set_cell(self.t, a, self.width, "30 mm")
        self.assertEqual(core.resolve(self.t, b)[self.width], "20 mm")
        self.t["active"] = a
        (c,) = core.add_rows(self.t)
        self.assertEqual(core.resolve(self.t, c)[self.width], "30 mm")

    def test_count_is_checked(self):
        for wrong in (0, -1, 101, "x", None):
            with self.assertRaises(core.ConfigurationError):
                core.add_rows(self.t, wrong)

    def test_copies_go_to_the_bottom_with_their_own_name(self):
        core.add_rows(self.t)
        made = core.copy_rows(self.t, [self.first])
        self.assertEqual(self.t["rows"][-1]["id"], made[0])
        self.assertEqual(core.names(self.t)[-1], "Bracket (2)")

    def test_names_are_unique_whatever_the_case(self):
        (a,) = core.add_rows(self.t)
        with self.assertRaises(core.ConfigurationError):
            core.rename_row(self.t, a, "BRACKET")
        with self.assertRaises(core.ConfigurationError):
            core.rename_row(self.t, a, "  ")
        core.rename_row(self.t, a, " Large ")
        self.assertEqual(core.names(self.t), ["Bracket", "Large"])
        core.rename_row(self.t, a, "LARGE")  # its own name in another case

    def test_the_first_row_stays_first_and_stays(self):
        a, b = core.add_rows(self.t, 2)
        with self.assertRaises(core.ConfigurationError):
            core.delete_rows(self.t, [self.first])
        with self.assertRaises(core.ConfigurationError):
            core.move_row(self.t, self.first, 2)
        core.move_row(self.t, b, 0)
        self.assertEqual([r["id"] for r in self.t["rows"]], [self.first, b, a])
        core.move_row(self.t, b, 99)
        self.assertEqual([r["id"] for r in self.t["rows"]], [self.first, a, b])

    def test_a_refused_delete_deletes_nothing(self):
        a, _b = core.add_rows(self.t, 2)
        with self.assertRaises(core.ConfigurationError):
            core.delete_rows(self.t, [a, self.first])
        self.assertEqual(len(self.t["rows"]), 3)
        core.delete_rows(self.t, [a])
        self.assertEqual(len(self.t["rows"]), 2)


class Themes(unittest.TestCase):
    def setUp(self):
        self.t = core.new_table("A")
        self.a = self.t["rows"][0]["id"]
        self.w = core.add_column(self.t, aspect("parameter", "w"), "1 mm")
        self.h = core.add_column(self.t, aspect("parameter", "h"), "2 mm")
        self.b, self.c = core.add_rows(self.t, 2)
        core.set_cell(self.t, self.b, self.w, "5 mm")

    def values(self):
        return [
            (core.resolve(self.t, r)[self.w], core.resolve(self.t, r)[self.h])
            for r in (self.a, self.b, self.c)
        ]

    def test_a_theme_keeps_every_value_and_shares_rows(self):
        before = self.values()
        theme = core.make_theme(self.t, [self.w, self.h], "Sizes")
        self.assertEqual(self.values(), before)
        self.assertEqual(len(core.theme(self.t, theme)["rows"]), 2)  # A and C are the same
        self.assertEqual([c["kind"] for c in self.t["columns"]], ["theme"])

    def test_columns_go_in_and_out_with_their_values(self):
        core.set_cell(self.t, self.c, self.h, "9 mm")
        before = self.values()
        theme = core.make_theme(self.t, [self.w])
        core.move_to_theme(self.t, self.h, theme)
        self.assertEqual(self.values(), before)  # A and C shared a theme row: split
        core.move_to_top(self.t, self.w)
        self.assertEqual(self.values(), before)
        core.move_to_top(self.t, self.h)
        self.assertEqual(self.values(), before)
        self.assertEqual(self.t["themes"], [])
        self.assertEqual({c["id"] for c in self.t["columns"]}, {self.w, self.h})

    def test_materials_make_their_theme_table(self):
        one = core.add_column(self.t, aspect("material", "Body"), "steel")
        two = core.add_column(self.t, aspect("material", "Body001"), "pla")
        self.assertEqual(len(self.t["themes"]), 1)
        self.assertEqual(self.t["themes"][0]["name"], "Material Theme")
        self.assertEqual(core.resolve(self.t, self.b)[two], "pla")
        with self.assertRaises(core.ConfigurationError):
            core.move_to_top(self.t, one)
        core.remove_column(self.t, one)
        core.remove_column(self.t, two)
        self.assertEqual(self.t["themes"], [])
        self.assertNotIn("theme", [c["kind"] for c in self.t["columns"]])

    def test_a_used_theme_is_not_deleted(self):
        core.add_column(self.t, aspect("material", "Body"), "steel")
        theme = self.t["themes"][0]["id"]
        used = self.t["themes"][0]["rows"][0]["id"]
        more = core.add_theme_row(self.t, theme)
        with self.assertRaises(core.ConfigurationError):
            core.delete_theme_row(self.t, theme, used)
        core.delete_theme_row(self.t, theme, more)

    def test_a_live_change_leaves_the_other_configurations_alone(self):
        m = core.add_column(self.t, aspect("material", "Body"), "steel")
        holder = self.t["themes"][0]
        self.assertTrue(core.take_live(self.t, {m: "pla", self.w: "7 mm"}))
        found = [core.resolve(self.t, r)[m] for r in (self.a, self.b, self.c)]
        self.assertEqual(found, ["pla", "steel", "steel"])
        self.assertEqual([v[0] for v in self.values()], ["7 mm", "5 mm", "1 mm"])
        # its own theme row now: a second change changes it, no third row
        core.take_live(self.t, {m: "abs"})
        self.assertEqual([r["cells"][m] for r in holder["rows"]], ["steel", "abs"])
        # back to steel: the row that has it
        core.take_live(self.t, {m: "steel"})
        head = core.theme_column(self.t, holder["id"])["id"]
        self.assertEqual(self.t["rows"][0]["cells"][head], self.t["rows"][1]["cells"][head])
        self.assertFalse(core.take_live(self.t, {m: "steel"}))


class Design(unittest.TestCase):
    def test_one_column_for_one_aspect(self):
        t = core.new_table("A")
        core.add_column(t, aspect("suppress", "Pad"), False)
        core.add_column(t, aspect("visible", "Pad"), True)
        with self.assertRaises(core.ConfigurationError):
            core.add_column(t, aspect("suppress", "Pad"), True)

    def test_a_renamed_parameter_is_followed(self):
        t = core.new_table("A")
        w = core.add_column(t, aspect("parameter", "w"), "3 mm")
        h = core.add_column(t, aspect("parameter", "h"), "w * 2 + wide")
        core.rename_parameter(t, "w", "width", _replace)
        self.assertEqual(core.place_of(t, w)[1]["name"], "width")
        self.assertEqual(core.resolve(t, t["active"])[h], "width * 2 + wide")
        self.assertEqual(core.uses_parameter(t, "width", _replace), ["A"])
        self.assertEqual(core.uses_parameter(t, "w", _replace), [])

    def test_a_renamed_parameter_is_followed_in_texts(self):
        t = core.new_table("A")
        # (a foot mark opens no text: 5' + w; an escaped quote does not end one)
        size = core.add_column(t, aspect("parameter", "long"), "5' + w")
        words = core.add_column(t, aspect("parameter", "label"), "'it\\'s w ' + w")
        core.rename_parameter(t, "w", "width", replace_names, {"label"})
        self.assertEqual(core.resolve(t, t["active"])[size], "5' + width")
        self.assertEqual(core.resolve(t, t["active"])[words], "'it\\'s w ' + width")
        self.assertEqual(core.uses_parameter(t, "width", replace_names, {"label"}), ["A"])
        self.assertEqual(core.uses_parameter(t, "s", replace_names, {"label"}), [])

    def test_columns_of_gone_things_go(self):
        t = core.new_table("A")
        core.add_column(t, aspect("suppress", "Pad"), False)
        core.add_column(t, aspect("material", "Body"), "steel")
        core.drop_gone(t, lambda c: False)
        self.assertEqual((t["columns"], t["themes"]), ([], []))

    def test_a_damaged_table_is_none(self):
        t = core.new_table("A")
        self.assertIsNotNone(core.check(json.loads(json.dumps(t))))
        for wrong in (None, {}, [], dict(t, active="r99"), dict(t, rows=[])):
            self.assertIsNone(core.check(wrong))

    def test_a_newer_program_s_table_is_none(self):
        """What it means cannot be known: it is left alone, not half understood."""
        t = core.new_table("A")
        self.assertIsNone(core.check(dict(t, version=core.VERSION + 1)))
        t["columns"].append({"id": "c9", "kind": "thread", "object": "Hole"})
        self.assertIsNone(core.check(t))

    def test_a_column_named_twice_goes_into_a_theme_table_once(self):
        t = core.new_table("A")
        c = core.add_column(t, aspect("suppress", "Pad"), False)
        made = core.make_theme(t, [c, c], "Two")
        self.assertEqual([x["id"] for x in core.theme(t, made)["columns"]], [c])


if __name__ == "__main__":
    unittest.main()
