# SPDX-License-Identifier: LGPL-2.1-or-later
"""Partdown files built as Fission designs, in FreeCAD without a window. Run by
Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per check and
"partdown build done <n>". Every solid is compared with one made here from plain boxes and prisms, or with
what the same file gives with another number in its text: never with the importer's own word for it.

- which way things go: extrudes and cuts from all three planes, `down`, `from`, `both`, moved planes, faces
- which regions of a sketch a step takes; cuts from outside, by another part, with a gap; Offset Face in an outline
- a design of several parts: copies, a mirror image that follows, joints with limits, parameters, one undo step,
  save and open; a line that cannot be converted"""

import os
import tempfile
import traceback

import FreeCAD as App
import Part

V = App.Vector
ELL = [[1, 2], [9, 2], [9, 5], [4, 5], [4, 11], [1, 11]]  # (nothing about it is the same from two sides)
PLANES = {  # the language's planes: across, up, the way an extrude goes
    "xy": (V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)),
    "xz": (V(1, 0, 0), V(0, 0, 1), V(0, -1, 0)),
    "yz": (V(0, 1, 0), V(0, 0, 1), V(1, 0, 0)),
}
_checks = {"n": 0}
STEPS = []  # STEP files that come along with every design of a check: {"name", "path"}


def say(ok, what):
    _checks["n"] += 1
    print("partdown %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def part(text, title="Test"):
    return 'partdown 2\npart "%s" {\n%s\n}\n' % (title, text)


def built(files, main=None):
    """(document, Design) of {name: text}."""
    from fission180.partdown import design, finished, plan

    source = {"files": files, "main": main or list(files)[-1], "left_out": [], "steps": [dict(row) for row in STEPS]}
    result = plan.make(source)
    doc = App.newDocument("partdown")
    doc.UndoMode = 1
    doc.openTransaction("Import Partdown")
    made = design.Design(doc, result, shapes=finished.Finished(result, source)).run()
    doc.commitTransaction()
    return doc, made


def solid(made, name=None):
    from fission180 import bodies

    names = list(made.bodies)
    return bodies.global_shape(made.bodies[name or names[-1]])


def prism(plane, points, start, end):
    """The solid between two heights over a plane."""
    x, y, z = PLANES[plane]
    corners = [x * p[0] + y * p[1] + z * start for p in points]
    return Part.Face(Part.makePolygon(corners + corners[:1])).extrude(z * (end - start))


def off(a, b):
    """mm3 that only one of two solids has."""
    out = 0.0
    for one, other in ((a, b), (b, a)):
        left = one.cut(other)
        out += sum(s.Volume for s in left.Solids)
    return out


def same(what, made, wanted, name=None, limit=1e-6):
    if made.findings:
        return say(False, "%s: %s" % (what, "; ".join(f["reason"] for f in made.findings)))
    got = solid(made, name)
    left = off(got, wanted)
    return say(left < limit and got.isValid(), "%s (%.2e mm3 off)" % (what, left))


def directions():
    poly = "outline = polygon(%s)" % ELL
    ways = {  # what stands in the line: from and to, counted along the plane's own way from the plane
        "extrude": [("7", 0, 7), ("7, down: true", 0, -7), ("7, from: 3", 3, 10), ("7, down: true, from: 3", -3, -10),
                    ("7, both: true", -3.5, 3.5)],
        "cut": [("depth: 7", 0, -7), ("depth: 7, down: true", 0, 7), ("depth: 7, from: 3", -3, -10),
                ("depth: 7, both: true", -3.5, 3.5), ("", -50, 50)],
    }  # fmt: skip
    block = Part.makeBox(60, 60, 60, V(-30, -30, -30))
    for plane, at in (("xy", 4), ("xz", 4), ("yz", -2.5), ("xz", 0)):
        for words, start, end in ways["extrude"]:
            text = "sketch s on %s(%s) { %s }\nbody = extrude(s, %s)" % (plane, at, poly, words)
            doc, made = built({"a.part": part(text)})
            same("extrude on %s(%s), %s" % (plane, at, words), made, prism(plane, ELL, at + start, at + end))
            App.closeDocument(doc.Name)
        for words, start, end in ways["cut"]:
            text = ("sketch b on xy(-30) { r = rect(60, 60) }\nblock = extrude(b, 60)\n"
                    "sketch s on %s(%s) { %s }\nhole = cut(s%s)" % (plane, at, poly, ", " + words if words else ""))  # fmt: skip
            doc, made = built({"a.part": part(text)})
            same("cut on %s(%s), %s" % (plane, at, words or "through"), made,
                 block.cut(prism(plane, ELL, at + start, at + end)))  # fmt: skip
            App.closeDocument(doc.Name)
    # on a face: outward for an extrude, inward for a cut
    text = """sketch b on xz(5) { r = rect(20, 30, center: [2, 3]) }
    block = extrude(b, 8)
    sketch s on block.%s { outline = polygon([[1, 2], [6, 2], [6, 4], [1, 7]]) }
    more = %s"""
    small = [[1, 2], [6, 2], [6, 4], [1, 7]]
    block = Part.makeBox(20, 8, 30, V(-8, -13, -12))
    for face, sign, height in (("front", 1, 13), ("back", -1, 5)):
        # (seen from the back, x goes the other way)
        seen = small if face == "front" else [[-x, y] for x, y in small]
        out = prism("xz", seen, height, height + 4 * sign)
        inside = prism("xz", seen, height, height - 3 * sign)
        doc, made = built({"a.part": part(text % (face, "extrude(s, 4)"))})
        same("extrude on the %s" % face, made, block.fuse(out).removeSplitter())
        App.closeDocument(doc.Name)
        doc, made = built({"a.part": part(text % (face, "cut(s, depth: 3)"))})
        same("cut on the %s" % face, made, block.cut(inside))
        App.closeDocument(doc.Name)
        doc, made = built({"a.part": part(text % (face, "cut(s)"))})
        same("cut through from the %s" % face, made, block.cut(prism("xz", seen, 0, 40)))
        App.closeDocument(doc.Name)


def regions():
    def box(w, h, x, y, high=5):
        return Part.makeBox(w, h, high, V(x - w / 2.0, y - h / 2.0, 0))

    def disc(r, x, y, high=5):
        return Part.makeCylinder(r, high, V(x, y, 0))

    a, b, c, d = box(20, 12, 0, 0), box(10, 20, 8, 4), disc(3, -4, 0), disc(1.5, -4, 0)
    texts = {"a": "a = rect(20, 12)", "b": "b = rect(10, 20, center: [8, 4])",
             "c": "c = circle(d: 6, center: [-4, 0])", "d": "d = circle(r: 1.5, center: [-4, 0])"}  # fmt: skip
    for tree, wanted in (
        ("a + b", a.fuse(b)),
        ("a - b", a.cut(b)),
        ("a & b", a.common(b)),
        ("a - c", a.cut(c)),
        ("a + b - (c - d)", a.fuse(b).cut(c.cut(d))),
        ("(b - a) + d", b.cut(a).fuse(d)),
        ("mirror(b - a, across: y) + b", None),
    ):
        if wanted is None:
            corner = [[-10, 6], [-3, 6], [-3, 14], [-13, 14], [-13, -6], [-10, -6]]
            wanted = prism("xy", corner, 0, 5).fuse(b)
        shapes = "\n".join(line for name, line in texts.items() if name in tree.replace("mirror(", "").replace("across", ""))
        text = "sketch s on xy { %s\nwhole = %s }\nbody = extrude(s, 5)" % (shapes, tree)
        doc, made = built({"a.part": part(text)})
        same("the regions of %s" % tree, made, wanted)
        for sketch in [o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject"]:
            say(sketch.solve() == 0 and sketch.FullyConstrained, "%s: its sketch is fully defined" % tree)
        App.closeDocument(doc.Name)


def others():
    """Cuts from outside, by and with another part, a patch of a face pressed in."""
    tool = part("sketch s on xy(2) { r = rect(6, 4, center: [1, 0]) }\nbody = extrude(s, 5)", "Plug")
    host = "param play: length = 0.25\nsketch b on xy { r = rect(20, 16) }\nblock = extrude(b, 10)\n"
    block = Part.makeBox(20, 16, 10, V(-10, -8, 0))
    plug = Part.makeBox(6, 4, 5, V(-2, -2, 2))
    more = Part.makeBox(6.5, 4.5, 5.5, V(-2.25, -2.25, 1.75))
    for words, wanted in (
        ('room = cut(import: "plug.part")', block.cut(plug)),
        ('room = cut(import: "plug.part", gap: 0.25)', block.cut(more)),
        ('room = cut(import: "plug.part", gap: play)', block.cut(more)),
        ('left = cut(import: "plug.part", outside: true)', plug),
    ):
        doc, made = built({"plug.part": tool, "host.part": part(host + words)}, "host.part")
        same(words, made, wanted)
        say([o.Label for o in doc.Objects if o.Label == "Construction shapes"] == ["Construction shapes"],
            "%s: the other part is a construction shape" % words)  # fmt: skip
        if "play" in words:
            from fission180 import parameters

            parameters.set_user(doc, "play", "0.5 mm")
            doc.recompute()
            wider = Part.makeBox(7, 5, 6, V(-2.5, -2.5, 1.5))
            same("the gap follows its parameter", made, block.cut(wider))
        App.closeDocument(doc.Name)
    text = 'core = import("plug.part")\nsketch p on xy(2) { r = circle(d: 2, center: [1, 0]) }\nbar = extrude(p, 9)'
    doc, made = built({"plug.part": tool, "host.part": part(text)}, "host.part")
    same("another part's solid as the first step", made, plug.fuse(Part.makeCylinder(1, 9, V(1, 0, 2))))
    App.closeDocument(doc.Name)
    text = """sketch b on xy { r = rect(20, 16) }
    block = extrude(b, 10)
    sketch round on xz(-20) { outline = polygon([[-12, 0], [12, 0], [12, 7], [-12, 10]]) }
    trimmed = cut(round, outside: true)
    sketch patch on xy(30) { r = rect(8, 6, center: [3, 2]) }
    pocket = offset(%s, by: %s, within: patch%s)"""
    slope = prism("xz", [[-12, 0], [12, 0], [12, 7], [-12, 10]], -20, 20)
    trimmed = block.common(slope)
    for by in (-1.5, 1.0):
        doc, made = built({"a.part": part(text % ("block.bottom", by, ", down: true"))})
        patch = Part.makeBox(8, 6, abs(by), V(-1, -1, 0 if by < 0 else -by))
        same("a patch of a face moved by %s" % by, made, trimmed.cut(patch) if by < 0 else trimmed.fuse(patch))
        App.closeDocument(doc.Name)
    patches()


def patches():
    """A patch of a face that stands at a slant to the sketch, reaches the face's edge, or is on a round wall: its walls
    run along the sketch's direction, it keeps the face's name, the walls are the step's."""
    base = "param deep: length = 0.8\nsketch b on xy { r = rect(30, 20) }\nblock = extrude(b, 12)\n"
    slant = (base + "sketch side on yz(-20) { p = polygon([[-11, -1], [11, -1], [11, 3.6], [-11, 12.4]]) }\n"
             "roof = cut(side, outside: true)\n")  # fmt: skip
    body = Part.makeBox(30, 20, 12, V(-15, -10, 0)).common(prism("yz", [[-10, 0], [10, 0], [10, 4], [-10, 12]], -20, 20))
    top = next(f for f in body.Faces if f.normalAt(0, 0).z > 0.5)
    n = top.normalAt(0, 0)

    def moved(by, x, y, wide, long):
        """The layer between the slanted face, made larger, and where it goes, inside an upright box."""
        big = Part.makePlane(200, 200, V(-100, -100, 0))
        big.Placement = App.Placement(top.CenterOfMass, App.Rotation(V(0, 0, 1), n)).multiply(big.Placement)
        return big.extrude(n * by).common(Part.makeBox(wide, long, 100, V(x - wide / 2.0, y - long / 2.0, -20)))

    for what, x, y, wide, long in (("inside", 3, -1, 8, 6), ("over its edge", 12, 6, 10, 12)):
        text = slant + "sketch patch on xy(20) { r = rect(%s, %s, center: [%s, %s]) }\n" % (wide, long, x, y)
        for by, sign in (("-deep", -1), ("deep", 1)):
            doc, made = built({"a.part": part(text + "seat = offset(roof, by: %s, within: patch, down: true)" % by)})
            layer = moved(sign * 0.8, x, y, wide, long)
            if sign > 0:  # (beside the block's walls it does not grow past them)
                layer = layer.common(Part.makeBox(30, 20, 100, V(-15, -10, -20)))
            want = body.cut(layer) if sign < 0 else body.fuse(layer)
            same("a patch of a slanted face, %s, %s" % (what, by), made, want)
            if what == "inside" and sign < 0:
                from fission180 import parameters

                parameters.set_user(doc, "deep", "1.1 mm")
                doc.recompute()
                same("it follows its parameter", made, body.cut(moved(-1.1, x, y, wide, long)))
            App.closeDocument(doc.Name)
    rod = ("param r1: length = 10\nsketch c on xy { r = circle(d: 2 * r1) }\nrod = extrude(c, 30)\n"
           "sketch label on xz { r = rect(8, 6, center: [0, 15]) }\n")  # fmt: skip
    text = rod + "dent = offset(rod.sides, by: -0.5, within: label)\nsoft = chamfer(edges(dent, rod.sides, convex), 0.2)"
    doc, made = built({"a.part": part(text.split("\nsoft")[0])})
    ring = Part.makeCylinder(10, 30).cut(Part.makeCylinder(9.5, 30))
    front = ring.common(Part.makeBox(8, 30, 6, V(-4, -30, 12)))
    same("a dent in a round wall, on one side only", made, Part.makeCylinder(10, 30).cut(front))
    App.closeDocument(doc.Name)
    doc, made = built({"a.part": part(text)})
    soft = solid(made)
    say(not made.findings and soft.isValid() and len(soft.Faces) == 12, "the walls are the step's, the floor stays a side "
        "of the rod: the rim is found (%d faces, %s)" % (len(soft.Faces), [f["reason"] for f in made.findings]))  # fmt: skip
    App.closeDocument(doc.Name)


def holes():
    """A hole is a Hole; copies of steps; a hollowed part."""
    from fission180 import hole, parameters

    def drill(d, x, y, depth, wide=0.0, deep=0.0, tip=False):
        """Down from z = 10."""
        out = Part.makeCylinder(d / 2.0, depth, V(x, y, 10 - depth))
        if wide:
            out = out.fuse(Part.makeCylinder(wide / 2.0, deep, V(x, y, 10 - deep)))
        if tip:
            high = d / 2.0 / 1.6642794823505174  # (tan 59 degrees)
            out = out.fuse(Part.makeCone(0, d / 2.0, high, V(x, y, 10 - depth - high)))
        return out

    base = ("param n: count = 3\nparam step: length = 9\nparam screw: length = 3.4\n"
            "sketch s on xy { r = rect(70, 40, center: [3, 0]) }\nblock = extrude(s, 10)\n")  # fmt: skip
    block = Part.makeBox(70, 40, 10, V(-32, -20, 0))
    # (right and left of it stand at 38 and -32, front and back at -20 and 20)
    cases = [
        ("h = hole(block.top, at: grid(center: [0, 0], count: [2, 2], step: [40, 20]), d: screw, counterbore_d: 6.5, "
         "counterbore_depth: 3)", [drill(3.4, x, y, 10, 6.5, 3) for x in (-20, 20) for y in (-10, 10)]),
        ("h = hole(block.top, at: from(block.left, 12, block.front, 7), d: 3, depth: 6)", [drill(3, -20, -13, 6)]),
        ("h = hole(block.top, at: [5, 8], d: 4, depth: 5, point: 118 deg)", [drill(4, 5, 8, 5, tip=True)]),
        ('h = hole(block.top, at: [[5, 8], [-5, -8]], thread: "M4", depth: 7)', [drill(3.3, 5, 8, 7), drill(3.3, -5, -8, 7)]),
        ("h = hole(block.top, at: [-20, 6], d: 2)\nmore = repeat(h, count: n, by: [step, 0, 0])",
         [drill(2, -20 + 9 * k, 6, 10) for k in range(3)]),
        ("h = hole(block.top, at: [0, 12], d: 2, depth: 4)\nmore = spin(h, count: 4, about: z)",
         [drill(2, x, y, 4) for x, y in ((0, 12), (12, 0), (0, -12), (-12, 0))]),
        ("h = hole(block.top, at: [20, 6], d: 2)\nmore = mirror(h, across: yz)", [drill(2, 20, 6, 10), drill(2, -20, 6, 10)]),
    ]  # fmt: skip
    for words, away in cases:
        doc, made = built({"a.part": part(base + words)})
        wanted = block.cut(away)
        same(words.split("\n")[-1], made, wanted)
        say(sum(1 for o in doc.Objects if hole.is_hole(o)) == 1, "it is one Hole in the timeline")
        if "screw" in words and not made.findings:
            parameters.set_user(doc, "screw", "4 mm")
            doc.recompute()
            wide = block.cut([drill(4, x, y, 10, 6.5, 3) for x in (-20, 20) for y in (-10, 10)])
            same("the holes follow their parameter", made, wide)
        if "repeat" in words and not made.findings:
            parameters.set_user(doc, "n", "5")
            parameters.set_user(doc, "step", "8 mm")
            doc.recompute()
            same("the row follows its parameters", made, block.cut([drill(2, -20 + 8 * k, 6, 10) for k in range(5)]))
        App.closeDocument(doc.Name)
    doc, made = built({"a.part": part(base + "param wall: length = 2\nhollow = shell(open: block.top, wall: wall)")})
    same("a shell open at the top", made, block.cut(Part.makeBox(66, 36, 10, V(-30, -18, 2))))
    App.closeDocument(doc.Name)


def own_bodies(component):
    return [o for o in component.Group if o.TypeId == "PartDesign::Body"]


def fixture():
    """The made-up pen stand of the fixtures: {name: text}."""
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures", "partdown", "pen_stand")
    from fission180.partdown import files

    return files.read(here)["files"]


def assembly():
    from fission180 import instances, joints, mass_exact, parameters
    from fission180.partdown import design, placing, plan, store

    texts = fixture()
    doc, made = built(texts, "main.asm")
    say([f["level"] for f in made.findings] == ["note"] and "curved walls" in made.findings[0]["reason"],
        "the pen stand comes in, with one note: %s" % [f["reason"] for f in made.findings])  # fmt: skip
    broken = [o.Name for o in doc.Objects if "Invalid" in o.State]
    say(not broken, "no step failed %s" % broken)
    left = made.used["foot_left"]
    say(instances.is_mirrored(left) and instances.source_of(left) is made.used["foot_right"], "the left foot is the right one's mirror image")
    fold = made.joints["fold"]
    say(joints.limits(fold)["angle"]["min"] == -80 and joints.limits(fold)["angle"]["max"] == 20, "the fold keeps its limits")

    def stands(found, words):
        """Each part stands where the frames and joints of the text put it."""
        result = plan.make({"files": found, "main": "main.asm", "left_out": []})
        worst = 0.0
        for use, rows in placing.places(result).items():
            place = joints.global_placement(made.used[use])
            m = design._placement([rows[i : i + 4] for i in (0, 4, 8)]) if use != "foot_left" else None
            if m is None:
                m = App.Placement(V(*rows[3::4]), App.Rotation())
            for p in (V(), V(10, 0, 0), V(0, 10, 0)):
                worst = max(worst, (place.multVec(p) - m.multVec(p)).Length)
        say(worst < 1e-6, "%s: every part stands where the file says (%.1e mm)" % (words, worst))

    stands(texts, "as it comes in")
    joints.drive(fold, angle=15.0)
    doc.recompute()
    stands({k: v.replace("at: 0 deg", "at: 15 deg") for k, v in texts.items()}, "the sign folded by 15 degrees")
    joints.drive(fold, angle=0.0)
    doc.recompute()

    # another number in Change Parameters gives what the same number in the file gives
    from fission180 import bodies

    changed = {"wide": ("base.part", "= 60 in", "= 72 in", 72), "tall": ("sign.part", "= 22 in", "= 30 in", 30),
               "foot_tall": ("foot.part", "tall: length = 4", "tall: length = 5.5", 5.5)}  # fmt: skip
    names = parameters.user_names(doc)
    for name, (file, old, new, value) in changed.items():
        if not say(name in names, "the parameter %s is there" % name):
            continue
        before = {r["name"]: r["shown"] for r in parameters.user_rows(doc)}[name]
        parameters.set_user(doc, name, "%r mm" % value)
        doc.recompute()
        fresh_doc, fresh = built(dict(texts, **{file: texts[file].replace(old, new)}), "main.asm")
        for one in made.used:
            a, b = ([bodies.global_shape(b) for b in own_bodies(x.used[one])] for x in (made, fresh))
            va, vb = (sum(mass_exact.volume(s) for s in x) for x in (a, b))
            say(len(a) == len(b) and off(a[0], b[0]) < 2e-3, "%s = %s: %s is what the file gives (%.4f mm3 off, %.4f and %.4f)"
                % (name, value, one, off(a[0], b[0]), va, vb))  # fmt: skip
        App.closeDocument(fresh_doc.Name)
        App.setActiveDocument(doc.Name)
        parameters.set_user(doc, name, before)
        doc.recompute()

    count = len(doc.Objects)
    made.keep(texts)
    fn = os.path.join(tempfile.mkdtemp(), "stand.FCStd")
    shapes = {use: bodies.global_shape(own_bodies(c)[0]).copy() for use, c in made.used.items()}
    names = {use: c.Name for use, c in made.used.items()}
    formulas = lambda: sorted((o.Name, path, text) for o in doc.Objects for path, text in o.ExpressionEngine)  # noqa: E731
    told = formulas()
    doc.saveAs(fn)
    App.closeDocument(doc.Name)
    doc = App.openDocument(fn)
    say(told and formulas() == told, "each of the %d formulas is there again (%d)" % (len(told), len(formulas())))
    doc.recompute()
    say(not [o for o in doc.Objects if "Invalid" in o.State], "it opens again without a failed step")
    worst = max(off(shapes[u], bodies.global_shape(own_bodies(doc.getObject(n))[0])) for u, n in names.items())
    say(worst < 1e-6, "every part is as it was saved (%.1e mm3 off)" % worst)
    say(store.read(store.stores(doc)[-1])["files"] == texts, "the files are kept in the design")
    App.closeDocument(doc.Name)

    doc, made = built(texts, "main.asm")
    doc.undo()
    say(len(doc.Objects) == 0, "one Undo takes the whole import back (%d left of %d)" % (len(doc.Objects), count))
    App.closeDocument(doc.Name)


def unsupported():
    """A line that cannot be converted: the part stops before it, says where, and the others come in."""
    good = part("sketch s on xy { r = rect(5, 5) }\nbody = extrude(s, 5)", "Good")
    bad = part("sketch s on xy { r = rect(5, 5) }\nbody = extrude(s, 5)\nbend = flange(edges(body.end, body.sides), 4)", "Bad")
    main = 'partdown 2\nassembly "Two" {\nuse good = part("good.part")\nuse bad = part("bad.part")\n}\n'
    doc, made = built({"good.part": good, "bad.part": bad, "main.asm": main}, "main.asm")
    found = [f for f in made.findings if f["file"] == "bad.part"]
    say(len(found) == 1 and found[0]["line"] == 5 and found[0]["reason"], "the line is named: %s" % found)
    say(abs(solid(made, "good.part").Volume - 125) < 1e-9 and abs(solid(made, "bad.part").Volume - 125) < 1e-9, "both parts are in")
    say("unfinished" in made.bodies["bad.part"].Label2, "the stopped part says so")
    App.closeDocument(doc.Name)


def main():
    for check in (directions, regions, others, holes, assembly, unsupported):
        try:
            check()
        except Exception:
            say(False, "%s: %s" % (check.__name__, traceback.format_exc()[-1500:].replace("\n", " / ")))
        for doc in list(App.listDocuments().values()):
            App.closeDocument(doc.Name)
    print("partdown build done %d" % _checks["n"], flush=True)
