# SPDX-License-Identifier: LGPL-2.1-or-later
"""From Partdown text to the plan of a build: steps, sketches, designs of several files, joints,
and what is said about lines that cannot be converted (fission180.partdown.plan)."""

import json
import math
import os
import unittest

from fission180.partdown import files, plan, telling

STAND = os.path.join(os.path.dirname(os.path.dirname(__file__)), "fixtures", "partdown", "pen_stand")
TRAY = """partdown 2
part "Tray" {
  param n: count = 3
  param gap: length = 2
  sketch base on xy { slab = rect(70, 44, corner: 3) }
  tray = extrude(base, 14)
  sketch nub_plan on tray.top { dot = circle(d: 9) }
  nub = extrude(nub_plan, 6)
  sketch bar on tray.top { groove = rect(4, 20, center: [-25, 0]) }
  slots = cut(bar, depth: gap)
  bores = hole(tray.top, at: [[20, 9], [20, -9]], d: 5)
  sketch small on xy(33) { dot = circle(d: 20) }
  sketch profile on xz { side = polygon([[1, 0], [8, 0], [8, 5]]) }
  sketch tip on tray.top { bar = rect(5, 3, center: [0, 11]) }
%s
}
"""
FIRST = 15  # the line of the file where the line under test stands
COMMON = {"id", "key", "title", "file", "line", "note", "text"}


def tray(line, more=None):
    made = {"tray.part": TRAY % line}
    made.update(more or {})
    return plan.make(made, "tray.part")


def step(line, more=None):
    """The step of one line below the tray's, without the fields that every step has."""
    result = tray(line, more)
    stops = [f["reason"] for f in result["findings"] if f["level"] != "note"]
    if stops:
        raise AssertionError(stops[0])
    return {k: v for k, v in result["parts"][-1]["steps"][-1].items() if k not in COMMON}


def part(body):
    return plan.make({"a.part": 'partdown 2\npart "A" {\n%s\n}\n' % body})


def on(name, face="top"):
    return [{"step": name, "face": face}]


class FlangeTest(unittest.TestCase):
    def test_its_length(self):
        self.assertEqual(step("w = flange(tray.back, 9)")["length"], 9)
        self.assertEqual(step("w = flange(tray.back, flat: 9)"), {"op": "flange", "face": [{"step": "tray", "face": "back"}], "flat": 9})
        self.assertIs(step("w = flange(tray.back, 9, flat: true)")["flat"], True)
        for wrong in ("w = flange(tray.back)", "w = flange(tray.back, 9, flat: 8)", "w = flange(tray.back, flat: true)"):
            with self.assertRaisesRegex(AssertionError, "needs its length"):
                step(wrong)

    def test_the_names_of_its_bend_and_slots(self):
        found = step("w = flange(tray.back, 9, width: 5)\nf = fillet(edges(w_bend, w_relief, vertical), 1)")["edges"]
        self.assertEqual(found, {"only": ["vertical"], "between": [[{"step": "w", "face": "bend"}], [{"step": "w", "face": "relief"}]]})
        with self.assertRaisesRegex(AssertionError, "tray_bend"):  # (an extrude has none)
            step("f = fillet(edges(tray_bend), 1)")


class Features(unittest.TestCase):
    """What each kind of line becomes."""

    def is_step(self, line, op, **wanted):
        got = step(line)
        self.assertEqual(got.pop("op"), op)
        self.assertEqual(got, wanted)

    def test_extrudes(self):
        self.is_step("a = extrude(profile, 8, both: true, draft: 1 deg)", "extrude", sketch="profile", height=8, both=True, draft=1)
        self.is_step("a = extrude(tip, to: nub.top)", "extrude", sketch="tip", to=on("nub"))
        self.is_step(
            "a = extrude(base, 4, from: 14, upright: [left, right])",
            "extrude",
            **{"sketch": "base", "height": 4, "from": 14, "upright": [{"name": "left"}, {"name": "right"}]},
        )

    def test_cuts(self):
        self.is_step("a = cut(tip)", "cut", sketch="tip")
        self.is_step("a = cut(tip, depth: gap / 2)", "cut", sketch="tip", depth={"value": 1, "formula": "gap / 2"})
        self.is_step("a = cut(profile, axis: y, outside: true)", "cut", sketch="profile", axis="y", outside=True)
        self.is_step("a = cut(tip, depth: 1, wrap: nub.sides)", "cut", sketch="tip", depth=1, wrap=on("nub", "sides"))
        self.assertEqual(step("a = cut(above: xy(12))")["above"]["origin"], [0, 0, 12])
        self.is_step("a = cut(loft: [base, small])", "cut", loft=["base", "small"])
        self.is_step(
            "a = cut(along: [[-9, 0, 6], [0, 0, 6], [0, -9, 6]], d: 3, bend: 1)",
            "cut",
            along={"points": [[-9, 0, 6], [0, 0, 6], [0, -9, 6]]},
            d=3,
            bend=1,
        )

    def test_holes(self):
        got = step("a = hole(tray.top, at: grid(center: [0, 0], count: [2, 2], step: [30, 11]), d: 3)")
        self.assertEqual(got["at"], [[-15, -5.5], [15, -5.5], [-15, 5.5], [15, 5.5]])
        self.assertEqual(got["layout"], {"kind": "grid", "center": [0, 0], "count": [2, 2], "step": [30, 11]})
        self.assertEqual(got["faces"], on("tray"))
        self.is_step(
            'a = hole(tray.right, at: [-7, 6], thread: "M4", depth: 9, thread_depth: 7)',
            "hole",
            at=[[-7, 6]],
            thread="M4",
            depth=9,
            thread_depth=7,
            faces=on("tray", "right"),
        )
        got = step("a = hole(tray.top, at: from(tray.left, 12, tray.front, 7), d: 3)")
        self.assertEqual(got["at"], {"from": [on("tray", "left"), 12, on("tray", "front"), 7]})
        got = step("frame flank = place(z: [1, 0, 0], origin: [35, 0, 7])\na = hole(flank, at: [0, 0], d: 3)")
        self.assertEqual(got["frame"], "flank")

    def test_a_row_of_holes_follows_its_params(self):
        got = step("a = hole(tray.top, at: row(from: [0, 0], to: [gap * 4, 0], count: 3), d: 1)")
        self.assertEqual(got["at"][0], [0, 0])
        self.assertEqual((got["at"][1][0]["value"], got["at"][2][0]["value"]), (4, 8))
        self.assertIn("gap", got["at"][1][0]["formula"])
        self.assertEqual(got["layout"]["count"], 3)

    def test_fillets_and_chamfers(self):
        rim = {"between": [on("tray"), on("tray", "sides")]}
        self.is_step("a = fillet(edges(tray.top, tray.sides), 1.5)", "fillet", edges=rim, size=1.5)
        self.is_step(
            "a = fillet(edges(tray.top, nub, concave), 1, run_on: false)",
            "fillet",
            edges={"only": ["concave"], "between": [on("tray"), [{"step": "nub"}]]},
            size=1,
            run_on=False,
        )
        self.is_step("a = fillet(edges(near: [35, 0, 14]), 1)", "fillet", edges={"near": [35, 0, 14], "between": []}, size=1)
        self.is_step(
            "a = fillet(between: [nub.left, nub.right], full: nub.top)",
            "fillet",
            between=[on("nub", "left"), on("nub", "right")],
            full=on("nub"),
        )
        self.is_step(
            "a = chamfer(edges(tray.top, tray.sides), [1, 3], along: tray.top)",
            "chamfer",
            edges=rim,
            size=[1, 3],
            along=on("tray"),
        )

    def test_shells_and_changed_faces(self):
        self.is_step(
            "a = shell(open: tray.top + nub.top, wall: 1.6, except: [[tray.bottom, 3]], inside: round)",
            "shell",
            **{"open": on("tray") + on("nub"), "wall": 1.6, "except": [[on("tray", "bottom"), 3]], "inside": "round"},
        )
        self.is_step("a = offset(tray.right, by: 2)", "offset", faces=on("tray", "right"), by=2)
        self.is_step("a = move(tray.right, by: [3, 0, 0])", "move", faces=on("tray", "right"), by=[3, 0, 0])
        self.is_step("a = move(between: [y: 12..31], by: [0, 4, 0])", "move", between={"y": [12, 31]}, by=[0, 4, 0])
        self.is_step("a = delete(nub.sides + nub.top)", "delete", faces=on("nub", "sides") + on("nub"))
        self.assertEqual(step("a = draft(tray.sides, angle: 2 deg, from: xy)")["angle"], 2)

    def test_the_original_of_a_mirror_image(self):
        """An assembly that stands only mirrored gets one use more, once, for the original; one that stands plain does not."""
        inner = 'partdown 2\nassembly "Sled" {\n  use a = part("tray.part")\n}\n'
        outer = 'partdown 2\nassembly "Team" {\n%s\n}\n'
        for lines, aside in ((["mirror: yz", "mirror: xz"], 1), (["mirror: yz", ""], 0), (["", "mirror: yz"], 0)):
            text = "\n".join('  use s%d = assembly("sled.asm"%s)' % (k, ", " + word if word else "") for k, word in enumerate(lines))
            made = plan.make({"tray.part": TRAY % "", "sled.asm": inner, "team.asm": outer % text}, "team.asm")
            uses = made["assemblies"][-1]["uses"]
            more = [u for u in uses if u.get("aside")]
            self.assertEqual((len(uses), len(more)), (2 + aside, aside), lines)
            self.assertTrue(all(u["mirror"] is None and u["assembly"] == "sled.asm" for u in more))
            self.assertEqual(telling.facts(made)["standing"], 2)

    def test_what_turns_and_what_is_copied(self):
        self.is_step("a = revolve(profile, axis: y)", "revolve", sketch="profile", axis="y")
        self.is_step(
            "a = repeat(slots, count: n + 1, by: [9, 0, 0])",
            "repeat",
            of=["slots"],
            count={"value": 4, "formula": "n + 1"},
            by=[9, 0, 0],
        )
        self.is_step("a = spin(nub + slots, count: 5, about: z)", "spin", of=["nub", "slots"], count=5, about="z")
        self.assertEqual(step("a = mirror(slots, across: xz(5))")["across"]["origin"], [0, -5, 0])

    def test_lofts_tubes_and_sweeps(self):
        self.is_step("a = loft([base, small], leave: tangent)", "loft", sketches=["base", "small"], leave="tangent")
        self.is_step("a = loft([base], to: [0, 1, 9])", "loft", sketches=["base"], to=[0, 1, 9])
        self.is_step("a = cut(loft: [base], from: [0, 1, 9])", "cut", loft=["base"], **{"from": [0, 1, 9]})
        self.is_step(
            "a = tube(along: helix(turns: 7, pitch: 3, d: 11, hand: left), d: 1.5)",
            "tube",
            along={"helix": {"pitch": 3, "turns": 7, "d": 11, "about": "z", "hand": "left"}},
            d=1.5,
        )
        got = step("a = sweep(tip, along: spline([[0, 11, 14], [0, 11, 30], [9, 11, 44]]))")
        self.assertEqual(got["along"], {"spline": [[0, 11, 14], [0, 11, 30], [9, 11, 44]]})

    def test_the_rest_is_there_to_be_refused_with_its_line(self):
        for line, op in (
            ("a = split(by: yz(3), half: 0)", "split"),
            ("a = lip(tray.top, along: tray.sides, width: 1, height: -1.4)", "lip"),
            ("a = rib([[5, 40], [30, 14]], on: xz, thickness: 3, toward: [0, -1])", "rib"),
            ("a = fill(nub.top, bulge: 1.2)", "fill"),
            ("a = thread(nub.sides, pitch: 1.25, length: 5, from: nub.top)", "thread"),
            ("a = thicken(tray.sides, 2, side: outside)", "thicken"),
            ("a = flange(tray.front, 17, flush: true)", "flange"),
            ("a = skin([[[0, 0, 0], [5, 0, 2]], [[0, 9, 0], [5, 9, 3]]], thick: 2)", "skin"),
        ):
            self.assertEqual(step(line)["op"], op)
            self.assertEqual(tray(line)["parts"][0]["steps"][-1]["line"], FIRST)

    def test_a_step_file(self):
        rows = [{"name": "parts/bolt.step", "stamp": "one"}, {"name": "bolt.step", "stamp": "two"}, {"name": "nut.stp", "stamp": "3", "own": True}]

        def told(line, name="parts/a.part", steps=rows):
            return plan.make({"files": {name: 'partdown 2\npart "A" {\n%s\n}\n' % line}, "steps": steps})["parts"][0]["steps"][0]

        line = 'a = import("bolt.step", origin: [0, 0, 5], scale: [1, 1, 2], solid: 1)'
        found = {"step": "parts/bolt.step", "stamp": "one", "origin": [0, 0, 5], "scale": [1, 1, 2], "solid": 1}
        self.assertEqual(told(line)["import"], found)  # (beside the file that names it, first)
        self.assertEqual(told(line, "a.part")["import"]["stamp"], "two")
        self.assertEqual(told('a = import("gear/nut.stp", named: "Nut")')["import"], {"step": "nut.stp", "stamp": "3", "named": "Nut"})
        for name in ("screw.step", "../bolt.step", "other/bolt.step"):  # (one of that name elsewhere is not taken for it)
            self.assertIn("%s did not come along" % name, told('a = import("%s")' % name)["cannot"])

    def cart(self, *lines):
        """The plan of an assembly of these lines, with a STEP file of a board, two wheels, a clip of two solids twice and
        a skin that is a surface."""
        at = lambda x: [1, 0, 0, x, 0, 1, 0, 0, 0, 0, 1, 0]  # noqa: E731
        rows = [("Board, 5 mm", 0, 0), ("Wheel", 1, 10), ("Wheel", 1, 20), ("Clip", 3, 0), ("Clip", 4, 0), ("Clip", 3, 7), ("Clip", 4, 7),
                ("3M skin", None, 0)]  # fmt: skip
        tree = [{"title": title, "solid": solid, "stands": at(x), "color": "#aa0000" if solid == 1 else None} for title, solid, x in rows]
        texts = {"all.asm": 'partdown 2\nassembly "All" {\n%s\n}\n' % "\n".join(lines),
                 "peg.part": 'partdown 2\npart "Peg" {\n  param w: length = 3\n  sketch s on xy { a = rect(w, 2) }\n  b = extrude(s, 2)\n'
                             "  frame tip = place(b.top, at: [0, 0])\n}\n"}  # fmt: skip
        found = plan.make({"files": texts, "main": "all.asm", "steps": [{"name": "cart.step", "stamp": "one", "tree": tree}]})
        said = [f["reason"] for f in found["findings"] if f["level"] != "note"]
        return {a["id"]: a for a in found["assemblies"]}, {p["id"]: p for p in found["parts"]}, said

    def test_a_step_file_part_by_part(self):
        things, parts, said = self.cart('use c = assembly("cart.step", without: [_3m_skin])')
        uses = things["cart.step@c"]["uses"]
        self.assertEqual([u["id"] for u in uses], ["board_5_mm", "wheel", "wheel[1]", "clip", "clip[1]", "clip[2]", "clip[3]"])
        self.assertEqual([u["part"] for u in uses[1:]], ["cart.step:" + name for name in (
            "wheel", "wheel", "clip", "clip[1]", "clip", "clip[1]")])  # fmt: skip
        self.assertEqual((uses[2]["title"], uses[2]["stands"][3], said), ("Wheel 2", 20, []))
        wheel = parts["cart.step:wheel"]
        self.assertEqual((wheel["title"], wheel["color"], wheel["role"]), ("Wheel", "#aa0000", "used"))
        self.assertEqual(wheel["steps"][0]["import"], {"step": "cart.step", "stamp": "one", "solid": 1, "own": True})
        self.assertEqual(self.cart('use c = assembly("cart.step")')[2], ["_3m_skin in cart.step is a surface and not a solid: it was left out."])

    def test_some_parts_of_a_step_file(self):
        def left(options):
            things, parts, said = self.cart('use c = assembly("cart.step", %s)' % options)
            return {u["id"]: parts[u["part"]] for u in things.get("cart.step@c", {"uses": []})["uses"]}, said

        self.assertEqual(list(left("only: [wheel, clip[2]]")[0]), ["wheel", "wheel[1]", "clip[2]"])
        self.assertEqual(list(left("only: [wheel, clip], without: [clip, wheel[0]]")[0]), ["wheel[1]"])
        found, said = left('only: [wheel, skin, _3m_skin], replace: [wheel[1]: part("peg.part", w: 5), _3m_skin: part("peg.part")]')
        self.assertEqual(said, ['cart.step has no part "skin". Its parts: board_5_mm, wheel, clip, _3m_skin.'])
        found, said = left('only: [wheel, _3m_skin], replace: [wheel[1]: part("peg.part", w: 5), _3m_skin: part("peg.part")]')
        self.assertEqual({k: (p["title"], [n["value"] for n in p["params"]]) for k, p in found.items()},
                         {"wheel": ("Wheel", []), "wheel[1]": ("Peg", [5]), "_3m_skin": ("Peg", [3])})  # fmt: skip
        found, _said = left('only: [board_5_mm, wheel], material: ["Oak", wheel[1]: ["Brass", 8400 kg/m3]]')
        self.assertEqual([p["material"]["name"] for p in found.values()], ["Oak", "Oak", "Brass"])
        self.assertAlmostEqual(found["wheel[1]"]["material"]["density"], 0.0084)
        for options, why in (("only: [wheel[2]]", "has 2 of wheel"), ("without: wheel", "list of parts"), ("w: 5", "option"),
                             ("without: [wheel, clip, board_5_mm, _3m_skin]", "No part"), ("replace: [wheel: 5]", "part(")):  # fmt: skip
            self.assertIn(why, left(options)[1][0])

    def test_frames_of_a_step_file(self):
        lines = ['use c = assembly("cart.step", only: [wheel], replace: [wheel[1]: part("peg.part")])',
                 "frame up = place(x: [1, 0, 0], z: [0, 0, 1], origin: [0, 0, 7])", 'use p = part("peg.part")']  # fmt: skip
        for end, wanted in (("c.world", {"use": "c", "frame": "world"}), ("c.up", {"use": "c", "frame": "up"}),
                            ("c.wheel[1].tip", {"use": "c", "path": ["wheel[1]"], "frame": "tip"})):  # fmt: skip
            things, _parts, said = self.cart(*lines, "joint j = fixed(%s, p.tip)" % end)
            self.assertEqual((said, things["all.asm"]["joints"][0]["a"]), ([], wanted))
        self.assertIn("is a part and not a frame", self.cart(*lines, "joint j = fixed(c.wheel, p.tip)")[2][0])
        self.assertIn("nowhere", self.cart(*lines, "joint j = fixed(c.nowhere, p.tip)")[2][0])

    def test_faces(self):
        def face(said):
            return step("a = offset(%s, by: 1)" % said)["faces"][0]

        self.assertEqual(face("tray"), {"step": "tray"})
        self.assertEqual(face("bores[1].wall"), {"step": "bores", "index": 1, "face": "wall"})
        self.assertEqual(
            face("tray.side(slab.corner[0])"),
            {"step": "tray", "face": "side", "piece": {"shape": "slab", "name": "corner", "index": 0}},
        )
        self.assertEqual(face("tray.top.near([1, 2, 14])"), {"step": "tray", "face": "top", "near": [1, 2, 14]})
        copied = step("more = spin(nub, count: 4, about: z)\na = offset(more[1].nub.top, by: 1)")["faces"]
        self.assertEqual(copied, [{"copy": [{"step": "more", "index": 1}], "step": "nub", "face": "top"}])


class Sketches(unittest.TestCase):
    def shapes(self, body, where="xy"):
        got = step("sketch s on %s { %s }" % (where, body))
        return got, {s["id"]: {k: v for k, v in s.items() if k not in ("id", "line")} for s in got["shapes"]}

    def test_planes(self):
        got, _shapes = self.shapes("a = circle(d: 2)", "xz(8)")
        self.assertEqual((got["plane"]["origin"], got["plane"]["z"]), ([0, -8, 0], [0, -1, 0]))
        got, _shapes = self.shapes("a = circle(d: 2)", "tray.right at [35, 3, 7]")
        self.assertEqual((got["plane"]["face"], got["plane"]["origin"]), (on("tray", "right"), [35, 3, 7]))
        got, _shapes = self.shapes("a = circle(d: 2)", "mid(tray.left, tray.right)")
        self.assertEqual(got["plane"]["faces"], [on("tray", "left"), on("tray", "right")])

    def test_shapes_as_drawn(self):
        got, shapes = self.shapes("a = rect(8, gap * 2, center: [1, 2], corner: 1, turn: 10 deg)")
        self.assertEqual(
            shapes["a"],
            {
                "kind": "rect",
                "width": 8,
                "height": {"value": 4, "formula": "gap * 2"},
                "center": [1, 2],
                "corner": 1,
                "turn": 10,
            },
        )
        self.assertEqual((got["area"], got["names"]), ("a", {}))

    def test_a_path_closes_by_itself(self):
        _got, shapes = self.shapes("a = path([0, 0], line([9, 0]), arc([9, 6], through: [12, 3]), spline([[5, 8], [0, 6]]))")
        pieces = shapes["a"]["pieces"]
        self.assertEqual([p["kind"] for p in pieces], ["line", "arc", "spline", "line"])
        self.assertEqual(pieces[1]["center"], [9, 3])
        self.assertAlmostEqual(pieces[1]["radius"], 3, 12)
        self.assertTrue(pieces[1]["ccw"])
        self.assertEqual(pieces[2]["points"], [[9, 6], [5, 8], [0, 6]])
        self.assertEqual((pieces[3]["from"], pieces[3]["to"], pieces[3]["closing"]), ([0, 6], [0, 0], True))

    def test_an_arc_by_its_radius_and_way(self):
        _got, shapes = self.shapes("a = path([0, 0], line([6, 0]), arc([0, 0], radius: 5, way: ccw))")
        arc = shapes["a"]["pieces"][1]
        self.assertAlmostEqual(arc["center"][0], 3, 9)
        self.assertAlmostEqual(arc["center"][1], -4, 9)  # (the shorter of the two arcs)

    def test_sums_and_changes(self):
        got, shapes = self.shapes("one = circle(d: 4, center: [9, 0])\nall = one + mirror(one, across: y) - rect(1, 1)")
        self.assertEqual(got["area"], "all")
        self.assertEqual(got["names"], {"all": {"-": [{"+": ["one", "all.1"]}, "all.2"]}})
        self.assertEqual(shapes["all.1"], {"kind": "mirror", "of": "one", "across": "y", "at": 0})

    def test_a_shape_that_nothing_uses_is_part_of_the_area(self):
        got, _shapes = self.shapes("one = circle(d: 4)\ntwo = circle(d: 2, center: [8, 0])")
        self.assertEqual(got["area"], {"+": ["one", "two"]})

    def test_a_formula_draws_the_same_outline_in_two_sketches(self):
        got = step("let strip = formula(w, is: rect(w, w / 4))\nsketch s on xy { a = strip(20) }")
        self.assertEqual((got["shapes"][0]["width"], got["shapes"][0]["height"]), (20, 5))

    def test_a_grid_of_points_inside_a_shape(self):
        steps = part(
            "sketch base on xy { a = rect(60, 60) }\nplate = extrude(base, 4)\n"
            "bores = hole(plate.top, at: spread(circle(d: 40) - circle(d: 10), step: 6, margin: 2, center: [1, 0]), d: 2)"
        )["parts"][0]["steps"]
        wanted = [
            [1 + 6 * i, 6 * j] for j in range(-9, 9) for i in range(-9, 9) if 7 <= math.hypot(1 + 6 * i, 6 * j) <= 18
        ]
        self.assertEqual(steps[-1]["at"], wanted)

    def test_a_grid_goes_through_the_middle_of_its_shape(self):
        # (a point that is exactly the margin away from an edge still belongs to it)
        body = "sketch s on xy { a = repeat(circle(d: 1), at: spread(rect(20, 10, center: [3, 1]), step: [8, 2], margin: 2)) }"
        found = part(body)["parts"][0]["steps"][0]["shapes"][-1]["at"]
        self.assertEqual(found, [[x, y] for y in (-1, 1, 3) for x in (-5, 3, 11)])

    def test_a_shape_that_only_says_where_points_go_is_not_drawn(self):
        result = part(
            "param w: length = 40\nsketch s on xy {\nplate = rect(w, 20)\nzone = offset(plate, -2)\n"
            "holes = repeat(circle(d: 2), at: spread(zone, step: [5, 4], margin: 1.5))\na = plate - holes\n}"
        )
        step = result["parts"][0]["steps"][0]
        self.assertEqual((step["area"], step["names"]["a"]), ("a", {"-": ["plate", "holes"]}))
        self.assertEqual(len(next(s for s in step["shapes"] if s["id"] == "holes")["at"]), 21)
        self.assertEqual([f["level"] for f in result["findings"]], ["note"])  # (w does not move them)

    def test_points_that_the_language_does_not_pin_down(self):
        for more in ("step: 2, stagger: true", "step: 2, jitter: 1", "step: 0", "step: 0.0001", "step: 9, margin: 3"):
            body = "sketch s on xy { a = repeat(circle(d: 1), at: spread(rect(4, 4), %s)) }" % more
            (found,) = part(body)["findings"]
            self.assertIn("spread()", found["reason"])
            self.assertEqual((found["level"], found["line"]), ("stop", 3))

    def test_guesses_and_what_must_hold(self):
        got = step("sketch s on xy { a = polygon([[0, 0], [40, 0], [~18, ~25]])\nkeep length(a.edge[1]) == 32 }")
        self.assertEqual(got["shapes"][0]["points"][2][0], {"value": 18, "guess": True})
        self.assertEqual((got["keeps"][0]["what"], got["keeps"][0]["value"]), ("length", 32))


class CannotBeConverted(unittest.TestCase):
    """A finding with the line, the reason and, if near, the word that was probably meant."""

    def stop(self, line, *words, **more):
        result = tray(line)
        found = [f for f in result["findings"] if f["level"] == "stop"][0]
        self.assertEqual((found["file"], found["line"]), ("tray.part", FIRST))
        for word in words:
            self.assertIn(word, found["reason"])
        for key, value in more.items():
            self.assertEqual(found[key], value)
        part = result["parts"][0]
        self.assertEqual(part["stop_at"], 10)  # (the ten steps above it are good)
        self.assertEqual(part["steps"][10]["cannot"], found["reason"])
        return result

    def test_words_that_are_not_there(self):
        self.stop("a = filet(edges(tray.top), 1)", "filet", meant="fillet")
        self.stop("a = pocket(tip, depth: 3)", "pocket", meant="cut")
        self.stop("a = extrude(tipp, 3)", "tipp", meant="tip")
        self.stop("a = extrude(tip, 3, dwon: true)", "dwon", meant="down")
        self.stop("a = offset(tray.topp, by: 1)", "topp", meant="top")
        self.stop("a = frobnicate(tip)", "frobnicate", meant=None)

    def test_meshes(self):
        self.stop("a = sculpt([ball([0, 0, 0], d: 9)], blend: 5)", "sculpt", mesh=True)
        self.stop("a = cut(where: [z > 1, abs(gyroid(9)) > 0.7], detail: 0.5)", "where", mesh=True)
        self.stop('a = import("owl.stl")', "owl.stl", mesh=True)
        self.stop('a = cut(import: "owl.stl")', "owl.stl", mesh=True)

    def test_values_that_make_no_sense(self):
        self.stop("a = extrude(tip, 0)", "0")
        self.stop("a = extrude(tip)", "height")
        self.stop("a = hole(tray.top, at: [0, 0])", "d:")
        self.stop("a = fillet(edges(tray.top), -1)", "larger than 0")
        self.stop("a = extrude(tip, 3 deg)", "length")

    def test_used_above_its_own_line(self):
        self.stop("a = extrude(late, 3)\nsketch late on xy { b = circle(d: 2) }", "above the line")

    def test_what_uses_a_broken_line_names_that_line(self):
        result = tray("a = filet(edges(tray.top), 1)\nb = offset(a, by: 1)")
        self.assertIn("line 15", result["findings"][1]["reason"])

    def test_nothing_is_built_on_a_line_that_is_switched_off(self):
        result = tray("//off a = extrude(tip, 3)\nb = offset(a.top, by: 1)")
        self.assertEqual([f["level"] for f in result["findings"]], ["stop"])

    def test_smooth_splines_are_said_not_guessed(self):
        self.stop("sketch s on xy { a = path([0, 0], line([9, 0]), spline([[5, 8], [0, 6]], smooth: start)) }", "smooth")

    def test_a_part_that_is_a_mesh_of_its_own_stops_the_parts_that_need_it(self):
        more = {"owl.part": 'partdown 2\npart "Owl" {\nbody = sculpt([ball([0, 0, 0], d: 9)])\n}\n'}
        result = plan.make(dict({"tray.part": TRAY % 'a = cut(import: "owl.part")'}, **more), "tray.part")
        reasons = [f["reason"] for f in result["findings"] if f["file"] == "tray.part"]
        self.assertIn("owl.part", reasons[0])


class Designs(unittest.TestCase):
    """Several files: the made-up pen stand of the fixtures."""

    def setUp(self):
        self.plan = plan.make(files.read(STAND))
        self.parts = {p["id"]: p for p in self.plan["parts"]}

    def test_reads_without_a_finding_and_is_plain_data(self):
        self.assertEqual(self.plan["findings"], [])
        self.assertEqual((self.plan["main"], self.plan["title"]), ("main.asm", "Pen stand"))
        self.assertEqual(json.loads(json.dumps(self.plan)), self.plan)

    def test_a_part_with_other_values_is_another_part(self):
        self.assertEqual(sorted(self.parts), ["base.part", "foot.part", "foot.part@back_foot", "sign.part"])
        self.assertEqual(self.parts["foot.part@back_foot"]["steps"][1]["height"]["value"], 7)
        self.assertEqual(self.parts["foot.part@back_foot"]["designation"], "Foot 12 x 7 mm")
        self.assertEqual(self.parts["foot.part"]["designation"], "Foot 10 x 4 mm")
        self.assertAlmostEqual(self.parts["foot.part"]["material"]["density"], 0.0011)

    def test_parts_come_before_what_needs_them(self):
        order = [p["id"] for p in self.plan["parts"]]
        self.assertLess(order.index("sign.part"), order.index("base.part"))

    def test_uses_and_joints(self):
        assembly = self.plan["assemblies"][-1]
        uses = {u["id"]: u for u in assembly["uses"]}
        self.assertEqual((uses["foot_left"]["mirror"], uses["foot_right"]["mirror"]), ("yz", None))
        self.assertEqual((uses["back_foot"]["part"], uses["foot_left"]["part"]), ("foot.part@back_foot", "foot.part"))
        fold = assembly["joints"][0]
        self.assertEqual((fold["kind"], fold["same_way"]), ("revolute", True))
        self.assertEqual((fold["limits"], fold["at"]), ({"turn": [-80, 20]}, {"turn": 0}))
        self.assertEqual(fold["b"], {"use": "sign", "frame": "hinge"})

    def test_a_part_that_only_shapes_others_is_a_tool(self):
        texts = files.read(STAND)["files"]
        texts["main.asm"] = 'partdown 2\nassembly "Alone" {\nuse base = part("base.part")\n}\n'
        del texts["foot.part"]
        roles = {p["id"]: p["role"] for p in plan.make(texts)["parts"]}
        self.assertEqual(roles, {"sign.part": "tool", "base.part": "used"})

    def test_sizes_of_another_part(self):
        peg = 'partdown 2\npart "Peg" {\nparam d: length = 6\nsketch s on xy { a = circle(d: d) }\nbody = extrude(s, 9)\n}\n'
        result = tray('use peg = part("peg.part")\na = hole(tray.top, at: [0, 0], d: peg.d + 0.3)', {"peg.part": peg})
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["parts"][-1]["steps"][-1]["d"], {"value": 6.3, "formula": "peg.d + 0.3"})

    def test_files_that_use_each_other(self):
        a = 'partdown 2\npart "A" {\nuse b = part("b.part")\n}\n'
        b = 'partdown 2\npart "B" {\nuse a = part("a.part")\n}\n'
        result = plan.make({"a.part": a, "b.part": b}, "a.part")
        self.assertIn("circle", result["findings"][0]["reason"])
        self.assertEqual(plan.make({"a.part": a, "b.part": b})["findings"][0]["level"], "refused")

    def test_assemblies_that_double_each_time(self):
        made = {"a0.part": 'partdown 2\npart "A" {\nsketch s on xy { a = circle(d: 2) }\nb = extrude(s, 1)\n}\n'}
        for k in range(20):
            use = 'part("a0.part")' if k == 0 else 'assembly("a%d.asm")' % k
            made["a%d.asm" % (k + 1)] = 'partdown 2\nassembly "A" {\nuse one = %s\nuse two = %s\n}\n' % (use, use)
        result = plan.make(made)
        self.assertEqual({f["reason"] for f in result["findings"]}, {"More than 5000 parts would stand in this design."})

    def test_a_missing_file_and_a_missing_frame(self):
        said = 'partdown 2\nassembly "A" {\nuse x = part("x.part")\nuse y = part("y.part")\njoint j = fixed(x.seat, x.foot)\n}\n'
        x = 'partdown 2\npart "X" {\nframe seat = place(z: [0, 0, 1], origin: [0, 0, 0])\n}\n'
        found = plan.make({"a.asm": said, "x.part": x})["findings"]
        self.assertEqual([f["line"] for f in found], [4, 5])
        self.assertIn("y.part", found[0]["reason"])
        self.assertIn("foot", found[1]["reason"])

    def test_a_value_for_a_param_that_is_not_there(self):
        said = 'partdown 2\nassembly "A" {\nuse x = part("x.part", hight: 4)\n}\n'
        x = 'partdown 2\npart "X" {\nparam height: length = 3\n}\n'
        found = plan.make({"a.asm": said, "x.part": x})["findings"][0]
        self.assertEqual((found["line"], found["meant"]), (3, "height"))


class Builders(unittest.TestCase):
    def test_no_builder_takes_the_name_of_another(self):
        """The builder of a part is put together from several files: a method in two of them would hide the first."""
        import ast
        import glob

        where, seen = os.path.dirname(plan.__file__), {}
        for path in sorted(glob.glob(os.path.join(where, "build*.py")) + [os.path.join(where, "making.py")]):
            with open(path, encoding="utf-8") as file:
                classes = [c for c in ast.parse(file.read()).body if isinstance(c, ast.ClassDef)]
            for made in classes:
                if made.name in ("Names", "PathDrawing", "Cannot"):  # (not parts of the builder)
                    continue
                for method in made.body:
                    if isinstance(method, ast.FunctionDef):
                        seen.setdefault(method.name, []).append(made.name)
        shared = {"__init__", "renamed", "trace_again"}  # (these call the one before them)
        self.assertEqual({name: rows for name, rows in seen.items() if len(rows) > 1 and name not in shared}, {})


class Sets(unittest.TestCase):
    """Copies of a part and frames that are several: written out one by one."""

    PLATE = ("sketch s on xy { r = rect(40, 40) }\nb = extrude(s, 4)\nh = hole(b.top, at: [[-9, 0], [9, 0]], d: 3)\n"
             "more = repeat(h, count: 3, by: [0, 8, 0])\nframe holes = axis(h + more, at: b.top)\n"
             "frame ring = spin(place(b.top, at: [5, 0]), count: 4, about: z)\nframe one = place(b.top, at: [0, 0])")  # fmt: skip

    def made(self, said, copies=1):
        text = 'partdown 2\npart "P" {\n%s\n}\n'
        pins = "use pins = part(\"pin.part\", copies: %d)" % copies
        result = plan.make({
            "a.asm": 'partdown 2\nassembly "A" {\nuse plate = part("plate.part")\n%s\n%s\n}\n' % (pins, said),
            "plate.part": text % self.PLATE,
            "pin.part": text % "frame foot = place(z: [0, 0, -1], origin: [0, 0, 0])",
        })
        return result["assemblies"][0], [f["reason"] for f in result["findings"] if f["level"] != "note"]

    def test_a_pin_for_every_hole(self):
        for frame, many in (("holes", 6), ("ring", 4)):
            made, wrong = self.made("joint j = fixed(plate.%s, pins.foot)" % frame, many)
            self.assertEqual(wrong, [])
            self.assertEqual([u["id"] for u in made["uses"]][1:3], ["pins", "pins[1]"])
            self.assertEqual([j["a"].get("nth") for j in made["joints"]], list(range(many)))
            self.assertEqual(len({u["key"] for u in made["uses"]} | {j["key"] for j in made["joints"]}), 1 + 2 * many)

    def test_one_offset_for_one_of_them(self):
        made, wrong = self.made("joint j = fixed(plate.ring, pins.foot, offset_b: [[1, place(z: [0, 0, 1], origin: [1, 0, 0])]])", 4)
        self.assertEqual((wrong, ["offset_b" in j for j in made["joints"]]), ([], [False, True, False, False]))

    def test_what_cannot_be_paired(self):
        for said, copies, words in (
            ("joint j = fixed(plate.ring, pins.foot)", 3, "4 frames and the other 3"),
            ("joint j = fixed(plate.ring, pins.foot)", 1, "one part cannot stand on 4"),
            ("joint j = revolute(plate.ring, pins.foot)\njoint k = revolute(plate.one, pins.foot, follows: j)", 4, "set of 4"),
        ):
            _made, wrong = self.made(said, copies)
            self.assertEqual([words in w for w in wrong], [True], wrong)


class Joints(unittest.TestCase):
    def joint(self, said):
        seat = "frame seat = place(z: [0, 0, 1], origin: [0, 0, 0])"
        made = {
            "a.asm": 'partdown 2\nassembly "A" {\nuse a = part("p.part")\nuse b = part("p.part")\n%s\n}\n' % said,
            "p.part": 'partdown 2\npart "P" {\n%s\n}\n' % seat,
        }
        result = plan.make(made)
        self.notes = [f["reason"] for f in result["findings"] if f["level"] == "note"]
        if len(result["findings"]) > len(self.notes):
            raise AssertionError(next(f["reason"] for f in result["findings"] if f["level"] != "note"))
        return result["assemblies"][0]["joints"][-1]

    def test_motions(self):
        slide = self.joint("joint j = prismatic(a.seat, b.seat, at: 8, limit: 0..35)")
        self.assertEqual((slide["limits"], slide["at"]), ({"z": [0, 35]}, {"z": 8}))
        ball = self.joint("joint j = ball(a.seat, b.seat, limit: 18 deg)")
        self.assertEqual((ball["limits"], len(self.notes)), ({"lean": [0, 18]}, 1))  # (Fission's has no limit)
        both = self.joint("joint j = cylindrical(a.seat, b.seat, limit: -10..10 deg, limit_z: 0..16)")
        self.assertEqual(both["limits"], {"z": [0, 16], "turn": [-10, 10]})
        flat = self.joint("joint j = planar(a.seat, b.seat, limit_x: 0..5, at_y: 2)")
        self.assertEqual((flat["limits"], flat["at"]), ({"x": [0, 5]}, {"y": 2}))

    def test_a_joint_that_follows_another(self):
        said = "joint j = revolute(a.seat, b.seat)\njoint k = revolute(a.seat, b.seat, follows: j, ratio: -0.4)"
        self.assertEqual((self.joint(said)["follows"], self.joint(said)["ratio"]), ("j", -0.4))

    def test_to_the_world(self):
        self.assertEqual(self.joint("joint j = fixed(world, a.seat)")["a"], {"world": True})

    def test_what_a_joint_does_not_have(self):
        with self.assertRaisesRegex(AssertionError, "limit_x"):
            self.joint("joint j = revolute(a.seat, b.seat, limit_x: 0..5)")
        with self.assertRaisesRegex(AssertionError, "revolute"):
            self.joint("joint j = revolte(a.seat, b.seat)")


class Edges(unittest.TestCase):
    """outline(): the edge of the face that a sketch lies on."""

    def order(self, *lines):
        result = tray("\n".join(lines))
        self.assertEqual([f["reason"] for f in result["findings"] if f["level"] != "note"], [])
        return [s["id"] for s in result["parts"][0]["steps"]][10:]

    def test_the_face_counts_as_it_is_at_the_first_use(self):
        lines = ["sketch lip on tray.top { all = outline() }", "vent = hole(tray.top, at: [[9, 0]], d: 3)", "rim = extrude(lip, 2)",
                 "dent = hole(tray.top, at: [[-9, 0]], d: 3)", "slit = cut(lip, depth: 1)"]  # fmt: skip
        self.assertEqual(self.order(*lines), ["vent", "lip", "rim", "dent", "slit"])
        lines[0] = "sketch lip on tray.top { all = rect(9, 9) }"
        self.assertEqual(self.order(*lines), ["lip", "vent", "rim", "dent", "slit"])

    def test_not_on_a_face(self):
        for plane in ("xy", "xz(5)"):
            found = tray("sketch lip on %s { all = outline() }\nrim = extrude(lip, 2)" % plane)["findings"]
            self.assertTrue(any("not on a face" in f["reason"] and f["line"] == FIRST for f in found), found)


if __name__ == "__main__":
    unittest.main()
