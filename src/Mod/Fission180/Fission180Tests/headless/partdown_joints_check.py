# SPDX-License-Identifier: LGPL-2.1-or-later
"""The joints of Partdown assemblies (no window). Run by Fission180Tests/unit/test_partdown_freecad.py. Prints
"partdown OK|BAD <what>" per check and "partdown joints done <n>".

Where every part has to stand is written down here by hand, from what the file says: never the importer's own answer."""

import math

import FreeCAD as App
import Part

from Fission180Tests.headless.partdown_build_check import V, built, say
from Fission180Tests.headless.partdown_features_check import ran

PLATE = """  param wide: length = 60
  param high: length = 6
  sketch s on xy { r = rect(wide, 40) }
  b = extrude(s, high)
  h = hole(b.top, at: [[-20, 10], [20, 10], [-20, -10]], d: 4)
  frame seat = place(b.top, at: [0, 0])
  frame holes = axis(h, at: b.top)
  frame ring = spin(place(b.top, at: [12, 0]), count: 3, about: z)
  frame rail = place(x: [0, 1, 0], z: [1, 0, 0], origin: [0, 0, high])
"""
# (nothing about it is the same from two sides: 5 x 3 x 9, its foot in a corner)
PEG = """  param tall: length = 9
  sketch s on xy { r = rect(5, 3, center: [2.5, 1.5]) }
  p = extrude(s, tall)
  frame foot = place(x: [1, 0, 0], z: [0, 0, -1], origin: [0, 0, 0])
  frame head = place(p.top, at: [0, 0])
"""
UP = App.Rotation()


def files(lines, **parts):
    parts = dict({"plate": PLATE, "peg": PEG}, **parts)
    out = {"%s.part" % name: 'partdown 2\npart "%s" {\n%s}\n' % (name.title(), text) for name, text in parts.items()}
    out["all.asm"] = 'partdown 2\nassembly "All" {\n%s\n}\n' % lines
    return out


def turned(angle, axis=(0, 0, 1)):
    return App.Rotation(V(*axis), angle)


def off(place, wanted):
    """How far three points of a part are from where they belong."""
    return max((place.multVec(p) - wanted.multVec(p)).Length for p in (V(), V(10, 0, 0), V(0, 10, 0), V(0, 0, 10)))


def stands(what, made, wanted, near=1e-6):
    """`wanted`: {use: (where, turned how)}"""
    from fission180 import joints

    worst = 0.0
    for use, (base, rotation) in wanted.items():
        if use not in made.used:
            return say(False, "%s: %s is there" % (what, use))
        worst = max(worst, off(joints.global_placement(made.used[use]), App.Placement(V(*base), rotation)))
    return say(worst < near, "%s: every part stands where it should (%.1e mm)" % (what, worst))


def told(what, made, level="stop"):
    found = [f["reason"] for f in made.findings + _planned(made) if level == "all" or f["level"] == level]
    say(not found, "%s: nothing is left open %s" % (what, found))
    broken = [o.Label for o in made.doc.Objects if "Invalid" in o.State]
    say(not broken, "%s: no step failed %s" % (what, broken))


def _planned(made):
    return [f for thing in made.plan["parts"] + made.plan["assemblies"] for f in thing["findings"]]


def changed(made, name, value):
    from fission180 import joints, parameters

    parameters.set_user(made.doc, name, value)
    made.doc.recompute()
    joints.after_rebuild(made.doc, now=True)
    made.doc.recompute()


def close(made):
    App.closeDocument(made.doc.Name)


def sets():
    """Copies of a part on the holes of a plate, and round an axis."""
    from fission180 import joints

    _doc, made = built(files("  use plate = part(\"plate.part\")\n  use pegs = part(\"peg.part\", copies: 3)\n"
                             "  joint held = fixed(plate.holes, pegs.foot, offset_a: [[2, place(z: [0, 0, 1], origin: [1, 2, 0])]])"))
    told("pegs in holes", made, "all")
    say(len(made.used) == 4 and len(joints.joints(made.doc)) == 3, "three pegs with a joint each")
    where = {"plate": ((0, 0, 0), UP), "pegs": ((-20, 10, 6), UP), "pegs[1]": ((20, 10, 6), UP), "pegs[2]": ((-19, -8, 6), UP)}
    stands("pegs in holes", made, where)
    say(len({c.Label for c in made.used.values()}) == 4, "each has a name of its own")
    changed(made, "high", "10 mm")
    stands("a higher plate takes the pegs along", made, {k: ((p[0], p[1], 10 if p[2] else 0), UP) for k, (p, _r) in where.items()})
    close(made)
    _doc, made = built(files("  use plate = part(\"plate.part\")\n  use pegs = part(\"peg.part\", copies: 3)\n"
                             "  joint held = revolute(plate.ring, pegs.foot, at: 20 deg, limit: -30..60 deg)"))
    told("pegs in a ring", made, "all")
    round_ = lambda high: {"pegs" if not k else "pegs[%d]" % k: (tuple(turned(120 * k).multVec(V(12, 0, high))), turned(120 * k + 20))
                           for k in range(3)}  # fmt: skip
    stands("pegs in a ring", made, round_(6))
    second = made.joints["held[1]"]
    say(joints.limits(second)["angle"]["max"] == 60 and abs(joints.value(second)[0] - 20) < 1e-6, "each has its limits and its angle")
    changed(made, "high", "2 mm")
    stands("the ring follows the plate", made, round_(2))
    close(made)


def grounded():
    """Joints to the world and to a frame of the assembly."""
    from fission180 import joints

    lines = ("  use peg = part(\"peg.part\")\n  use plate = part(\"plate.part\")\n  frame corner = place(x: [1, 0, 0], z: [0, 1, 0], origin: [40, 5, 3])\n"
             "  joint a = fixed(world, peg.foot, same_way: true)\n")  # fmt: skip
    _doc, made = built(files(lines + "  joint b = revolute(corner, plate.seat, at: 90 deg)"))
    told("a part on the world", made, "all")
    say(joints.is_grounded(made.used["peg"]), "a part fixed to the world is grounded")
    # the peg's foot looks down: the same way as the world's z, it stands on its head
    # the plate's top centre goes to the corner; its z against the corner's; its x along the corner's x turned by 90 about y
    x, z = turned(90, (0, 1, 0)).multVec(V(1, 0, 0)), V(0, -1, 0)
    plate = App.Placement(V(), App.Rotation(x, z.cross(x), z, "ZXY"))
    base = V(40, 5, 3) - plate.multVec(V(0, 0, 6))
    where = {"peg": ((0, 0, 0), turned(180, (1, 0, 0))), "plate": (tuple(base), plate.Rotation)}
    stands("a part on a frame of the assembly", made, where)
    turning = made.joints["b"]
    joints.drive(turning, angle=30.0)
    x = turned(30, (0, 1, 0)).multVec(V(1, 0, 0))
    plate = App.Placement(V(), App.Rotation(x, z.cross(x), z, "ZXY"))
    stands("turned on that frame", made, dict(where, plate=(tuple(V(40, 5, 3) - plate.multVec(V(0, 0, 6))), plate.Rotation)), 1e-4)
    close(made)
    lines = "  use plate = part(\"plate.part\")\n  joint a = fixed(world, plate.seat, offset_a: place(z: [0, 0, 1], origin: [0, 0, 50]))\n"
    _doc, made = built(files(lines))
    told("a part hung on the world by its top", made, "all")
    stands("a part hung on the world by its top", made, {"plate": ((0, 0, 56), turned(180, (1, 0, 0)))})
    changed(made, "high", "9 mm")
    stands("and it follows its height", made, {"plate": ((0, 0, 59), turned(180, (1, 0, 0)))})
    close(made)


def leaning():
    """Frames on a block with draft: on its top, and on a side, which leans."""
    from fission180 import joints
    from Fission180Tests.headless.partdown_again_check import bring, bring_up, new_doc
    from Fission180Tests.headless.partdown_update_check import step

    def texts(lean, high):
        return files("""  use tub = part("tub.part")
  use one = part("peg.part")
  use two = part("peg.part")
  joint a = fixed(tub.lid, one.foot)
  joint b = fixed(tub.slope, two.foot)""", tub="""  param lean: angle = %d
  param high: length = %d
  sketch s on xy { r = rect(60, 40) }
  b = extrude(s, high, draft: lean)
  frame lid = place(b.end, at: [5, 4])
  frame slope = place(b.side(right), at: [30, 3, 9], x: [0, 1, 0])
""" % (lean, high))

    def where(lean, high):
        out = V(math.cos(math.radians(lean)), 0, math.sin(math.radians(lean)))  # (the way that the side looks)
        foot = V(30, 3, 9) - out * (V(0, 0, 9).dot(out))
        return {"one": ((5, 4, high), UP), "two": (tuple(foot), App.Rotation(V(0, 1, 0), V(), out, "ZXY"))}

    made = built(texts(6, 18))[1]
    told("on a leaning side", made)
    stands("on a leaning side", made, where(6, 18))
    changed(made, "high", "25 mm")
    stands("on a leaning side that is longer", made, where(6, 25))
    close(made)
    doc = new_doc("Leaning")
    bring(doc, texts(6, 18))
    _found, report = bring_up(doc, texts(3, 25))
    say(report["ok"], "a file with another draft %s" % [f["reason"] for f in report["findings"] if f["level"] != "note"])
    for use, (base, rotation) in where(3, 25).items():
        away = off(joints.global_placement(step(doc, "all.asm#" + use)), App.Placement(V(*base), rotation))
        say(away < 1e-4, "%s goes along (%.1e mm)" % (use, away))
    App.closeDocument(doc.Name)


def slides():
    """A pin in a slot, a screw, joints that follow others, and what Fission's joints do not have."""
    from fission180 import joints

    two = "  use plate = part(\"plate.part\")\n  use peg = part(\"peg.part\")\n"
    _doc, made = built(files(two + "  joint j = pin_slot(plate.seat, peg.foot, limit_x: -10..15, at_x: 4, at: 25 deg)"))
    told("a pin in a slot", made, "all")
    stands("a pin in a slot", made, {"plate": ((0, 0, 0), UP), "peg": ((4, 0, 6), turned(25))})
    pin = made.joints["j"]
    angle, slide = joints.value(pin)
    say(joints.fusion_type(pin) == "pinslot" and abs(angle - 25) < 1e-6 and abs(slide - 4) < 1e-6, "it reads %.3f and %.3f" % (angle, slide))
    say(joints.limits(pin)["slide"]["min"] == -10 and joints.limits(pin)["slide"]["max"] == 15, "the slot keeps its ends")
    joints.drive(pin, angle=-40.0, slide=99.0)
    stands("the pin goes to the slot's end", made, {"peg": ((15, 0, 6), turned(-40))}, 1e-4)
    close(made)
    _doc, made = built(files(two + "  joint j = cylindrical(plate.seat, peg.foot, pitch: 3, limit_z: 0..12)"))
    told("a screw", made, "all")
    joints.drive(made.joints["j"], angle=360.0)
    stands("a screw goes up by its pitch", made, {"peg": ((0, 0, 9), UP)}, 1e-4)
    close(made)
    three = two + "  use nut = part(\"peg.part\")\n  use cart = part(\"peg.part\")\n  joint drive = revolute(plate.seat, peg.foot, at: 10 deg)\n"
    _doc, made = built(files(three + "  joint gear = revolute(plate.ring, nut.foot, follows: drive, ratio: -0.5, at: -5 deg)\n"))
    say(any("cannot stand on 3 frames" in f["reason"] for f in _planned(made)), "one part on three frames is refused")
    close(made)
    side = PLATE + "  frame other = place(x: [1, 0, 0], z: [0, 0, 1], origin: [12, 0, high])\n"
    _doc, made = built(files(three + "  joint gear = revolute(plate.other, nut.foot, follows: drive, ratio: -0.5, at: -5 deg)\n"
                             "  joint rack = prismatic(plate.rail, cart.foot, follows: drive, per_turn: 36, at: 1)\n", plate=side))  # fmt: skip
    told("joints that follow", made, "all")
    # the rail's z is x, its x is y; the cart's foot looks down (its z against the rail's) with its x along y
    cart = App.Rotation(V(0, 1, 0), V(0, 0, 1), V(1, 0, 0), "ZXY")
    stands("joints that follow", made, {"peg": ((0, 0, 6), turned(10)), "nut": ((12, 0, 6), turned(-5)), "cart": ((1, 0, 6), cart)})
    joints.drive(made.joints["drive"], angle=100.0)
    stands("the others go along", made, {"peg": ((0, 0, 6), turned(100)), "nut": ((12, 0, 6), turned(-50)), "cart": ((10, 0, 6), cart)}, 1e-4)
    close(made)
    _doc, made = built(files(two + "  joint j = planar(plate.seat, peg.foot, limit_x: 0..5, at_x: 3, at_y: 2, at: 15 deg)"))
    say([f["level"] for f in _planned(made) if "no limits" in f["reason"]] == ["note"], "limits that are not kept are said")
    stands("a planar joint", made, {"peg": ((3, 2, 6), turned(15))})
    close(made)
    _doc, made = built(files(two + "  joint j = parallel(plate.seat, peg.foot, at_z: 3)"))
    say(any("no joint" in f["reason"] for f in made.findings), "a parallel joint is refused with its reason")
    stands("its part stands there all the same", made, {"peg": ((0, 0, 9), UP)})
    close(made)


BAR = """  param long: length = %s
  sketch s on xy { r = rect(long + 6, 6, center: [long / 2, 0]) }
  b = extrude(s, 3)
  frame near = place(x: [1, 0, 0], z: [0, 0, -1], origin: [0, 0, 0])
  frame far = place(x: [1, 0, 0], z: [0, 0, 1], origin: [long, 0, 3])
  frame under = place(x: [1, 0, 0], z: [0, 0, -1], origin: [long, 0, 0])
"""


def ring():
    """Four bars whose last joint closes the ring: the free ones go where they have to."""
    from fission180 import joints

    frame, crank, link, rocker = 60.0, 20.0, 55.0, 40.0
    base = BAR % "60" + "  frame start = place(x: [1, 0, 0], z: [0, 0, 1], origin: [0, 0, 3])\n"
    lines = """  use base = part("base.part")
  use crank = part("crank.part")
  use link = part("link.part")
  use rocker = part("rocker.part")
  joint drive = revolute(base.start, crank.near, at: 50 deg)
  joint knee = revolute(crank.far, link.near, free: true, at: -40 deg)
  joint back = revolute(base.far, rocker.near, free: true, at: 100 deg)
  close last = revolute(link.under, rocker.far)
"""
    # (the link lies one layer above the crank: the rocker's far end is as high as the link's under side)
    _doc, made = built(files(lines, base=base, crank=BAR % "20", link=BAR % "55", rocker=BAR % "40"))
    told("four bars", made, "all")

    def solved(turn):
        a = math.radians(turn)
        knee = V(crank * math.cos(a), crank * math.sin(a), 0)
        way = V(frame, 0, 0) - knee
        d = way.Length
        along = (d * d + link * link - rocker * rocker) / (2 * d)
        up = math.sqrt(link * link - along * along)
        way.normalize()
        tip = knee + way * along + V(-way.y, way.x, 0) * up
        lean, rock = math.degrees(math.atan2(tip.y - knee.y, tip.x - knee.x)), math.degrees(math.atan2(tip.y, tip.x - frame))
        return {"base": ((0, 0, 0), UP), "crank": ((0, 0, 3), turned(turn)), "link": ((knee.x, knee.y, 6), turned(lean)),
                "rocker": ((frame, 0, 3), turned(rock))}  # fmt: skip

    stands("four bars", made, solved(50), 1e-3)
    joints.drive(made.joints["drive"], angle=80.0)
    stands("four bars driven on", made, solved(80), 1e-2)
    close(made)
    _doc, made = built(files(lines, base=base, crank=BAR % "20", link=BAR % "12", rocker=BAR % "9"))
    say(any("does not close" in f["reason"] for f in made.findings), "bars too short to close are said")
    close(made)


def rings():
    """A table that goes up and down on three legs: one line closes three rings."""
    from fission180 import joints

    disc = "  sketch s on xy { c = circle(d: 80) }\n  b = extrude(s, 3)\n"
    base = disc + ("  frame feet = spin(place(x: [1, 0, 0], z: [0, 1, 0], origin: [30, 0, 3]), count: 3, about: z)\n"
                   "  frame mid = place(x: [1, 0, 0], z: [0, 0, 1], origin: [0, 0, 3])\n")  # fmt: skip
    table = disc + ("  frame slots = spin(place(x: [1, 0, 0], z: [0, 1, 0], origin: [20, 0, 0]), count: 3, about: z)\n"
                    "  frame below = place(x: [1, 0, 0], z: [0, 0, -1], origin: [0, 0, 0])\n")  # fmt: skip
    lines = """  use base = part("base.part")
  use table = part("table.part")
  use legs = part("leg.part", copies: 3)
  joint lift = prismatic(base.mid, table.below, at: 18)
  joint hips = revolute(base.feet, legs.near, free: true, at: -40 deg)
  close tips = pin_slot(table.slots, legs.under)
"""
    _doc, made = built(files(lines, base=base, table=table, leg=BAR % "25"))
    told("a table on three legs", made, "all")

    def solved(high):
        out = {"base": ((0, 0, 0), UP), "table": ((0, 0, 3 + high), UP)}
        for k in range(3):  # (a leg lies on its side: its flat top looks round the table)
            up = turned(120 * k).multiply(turned(-math.degrees(math.asin(high / 25.0)), (0, 1, 0))).multiply(turned(-90, (1, 0, 0)))
            out["legs[%d]" % k if k else "legs"] = (tuple(turned(120 * k).multVec(V(30, 0, 3))), up)
        return out

    stands("a table on three legs", made, solved(18), 1e-3)
    joints.drive(made.joints["lift"], slide=10.0)
    stands("the table goes down on them", made, solved(10), 1e-2)
    close(made)


def nested():
    """An assembly in another: its own joints, its frames named through it, its parts' copies."""
    from fission180 import joints

    inner = """partdown 2
assembly "Hand" {
  use palm = part("plate.part")
  use pegs = part("peg.part", copies: 3)
  frame start_ = place(x: [1, 0, 0], z: [0, 0, 1], origin: [5, 0, 0])
  joint base_ = fixed(start_, palm.seat, same_way: true)
  joint grip = revolute(palm.holes, pegs.foot, at: 30 deg)
}
"""
    texts = files("  use arm = part(\"plate.part\", high: 20)\n  use hand = assembly(\"hand.asm\")\n"
                  "  joint wrist = revolute(arm.seat, hand.palm.rail, at: 15 deg)\n")  # fmt: skip
    texts = {name: text for name, text in texts.items() if name != "all.asm"} | {"hand.asm": inner, "all.asm": texts["all.asm"]}
    _doc, made = built(texts)
    told("an assembly in another", made, "all")
    # in the hand the palm's top centre is at [5, 0, 0]; its rail (z along x, x along y) goes on the arm's top, face to face
    palm = App.Placement(V(5, 0, -6), UP)
    rail = App.Placement(V(5, 0, 0), App.Rotation(V(0, 1, 0), V(0, 0, 1), V(1, 0, 0), "ZXY"))
    seat = App.Placement(V(0, 0, 20), turned(15).multiply(turned(180, (1, 0, 0))))
    hand = seat.multiply(rail.inverse())
    where = {"hand": hand, "hand.palm": hand.multiply(palm)}
    for name, at in (("pegs", (-20, 10, 6)), ("pegs[1]", (20, 10, 6)), ("pegs[2]", (-20, -10, 6))):
        where["hand." + name] = hand.multiply(palm).multiply(App.Placement(V(*at), turned(30)))
    stands("an assembly in another", made, {k: (tuple(p.Base), p.Rotation) for k, p in where.items()})
    joints.drive(made.joints["wrist"], angle=60.0)
    hand = App.Placement(V(0, 0, 20), turned(60).multiply(turned(180, (1, 0, 0)))).multiply(rail.inverse())
    worst = off(joints.global_placement(made.used["hand.palm"]), hand.multiply(palm))
    say(worst < 1e-6, "the whole hand turns with its wrist (%.1e mm)" % worst)
    close(made)


def renewed():
    """The file again: joints of sets, to the world, of a ring and with links stay what they are, or become what it says."""
    from fission180 import joints
    from Fission180Tests.headless.partdown_again_check import bring, bring_up, new_doc
    from Fission180Tests.headless.partdown_update_check import step

    side = PLATE.replace("frame seat", "frame other = place(x: [1, 0, 0], z: [0, 0, 1], origin: [12, 0, high])\n  frame seat")
    texts = files("""  use plate = part("plate.part")
  use pegs = part("peg.part", copies: 3)
  use peg = part("peg.part")
  use pin = part("peg.part")
  use nut = part("peg.part")
  frame corner = place(x: [1, 0, 0], z: [0, 0, 1], origin: [0, 0, 5])
  joint down = fixed(corner, plate.seat, same_way: true)
  joint held = revolute(plate.ring, pegs.foot, at: 20 deg)
  joint slot = pin_slot(plate.seat, pin.foot, at_x: 4)
  joint drive = revolute(plate.seat, peg.foot, at: 10 deg)
  joint gear = revolute(plate.other, nut.foot, follows: drive, ratio: -2, at: -20 deg)
""", plate=side)
    doc = new_doc("Renewed")
    bring(doc, texts)

    def ids():
        return sorted(o.ID for o in doc.Objects if o.Name != "Fission180PartdownStore")

    def turns(name, angle, what):
        found = joints.value(step(doc, "all.asm#" + name))[0]
        say(abs(found - angle) < 1e-4, "%s (%.4f)" % (what, found))

    before = ids()
    _found, report = bring_up(doc, texts)
    say(report["ok"] and not report["changes"] and ids() == before, "the same file again changes nothing %s" % report["changes"][:2])
    more = dict(texts, **{"all.asm": texts["all.asm"].replace("at: 20 deg", "at: 45 deg").replace("copies: 3", "copies: 4")
                          .replace("at_x: 4", "at_x: 9"), "plate.part": texts["plate.part"].replace("count: 3", "count: 4")})  # fmt: skip
    _found, report = bring_up(doc, more)
    say(report["ok"], "another angle and one more peg %s" % [f["reason"] for f in report["findings"]])
    for k, name in enumerate(("held", "held[1]", "held[2]", "held[3]")):
        turns(name, 45, "%s has its new angle" % name)
        place = joints.global_placement(step(doc, "all.asm#pegs" + name[4:]))
        away = off(place, App.Placement(turned(90 * k).multVec(V(12, 0, 5)), turned(90 * k + 45)))
        say(away < 1e-4, "... and its place (%.1e mm)" % away)
    say(abs(joints.value(step(doc, "all.asm#slot"))[1] - 9) < 1e-4, "the pin goes to its new place in the slot")
    driven = dict(more, **{"all.asm": more["all.asm"].replace("at: 10 deg", "at: 30 deg").replace("at: -20 deg", "at: -60 deg")})
    _found, report = bring_up(doc, driven)
    turns("drive", 30, "the driver has its new angle")
    turns("gear", -60, "and what follows it too")
    joints.drive(step(doc, "all.asm#drive"), angle=0.0)
    turns("gear", 0, "it still follows")
    say(len(joints.motion_links(doc)) == 1, "with one link")
    App.closeDocument(doc.Name)


CART = """partdown 2
assembly "Cart" {
  use plate = part("plate.part")
  use peg = part("peg.part")
  joint pivot = revolute(plate.seat, peg.foot, at: 20 deg)
}
"""


def in_view(doc):
    """One shape of all bodies that stand in the design: those among the construction shapes are left out."""
    from fission180 import bodies, components

    hidden = [o for o in components.list_components(doc) if getattr(o, "Fission180Partdown", "") == "#tools"]
    out = []
    for body in (o for o in doc.Objects if o.TypeId == "PartDesign::Body"):
        around, inside = components.container_of(body), False
        while around is not None:
            inside, around = inside or around in hidden, components.container_of(around)
        if not inside:
            out += bodies.global_shape(body).Solids
    return Part.makeCompound(out)


def carts(high=6.0, angle=20.0, tall=9.0, ways=("yz",)):
    """The plate and the peg on it, turned over on its x axis there, made here; `ways`: as it is (None), or mirrored."""
    plate = Part.makeBox(60, 40, high, V(-30, -20, 0))
    for x, y in ((-20, 10), (20, 10), (-20, -10)):
        plate = plate.cut(Part.makeCylinder(2, high, V(x, y, 0)))
    peg = Part.makeBox(5, 3, tall)
    peg.rotate(V(), V(0, 0, 1), angle)
    out = plate.Solids + peg.translated(V(0, 0, high)).Solids
    return Part.makeCompound([s if way is None else s.mirror(V(), V(1, 0, 0)) for way in ways for s in out])


def gap(doc, wanted):
    """The volume that only one of the two has, solid by solid."""
    here, left = in_view(doc).Solids, wanted.Solids
    if len(here) != len(left):
        return "%d solids, not %d" % (len(here), len(left))
    return sum(min(a.cut(b).Volume + b.cut(a).Volume for b in left) for a in here)


def mirrored():
    """An assembly that stands only as a mirror image: its original is among the construction shapes."""
    from fission180 import joints
    from Fission180Tests.headless.partdown_again_check import bring, bring_up, new_doc, undo
    from Fission180Tests.headless.partdown_update_check import step

    def texts(lines='  use left = assembly("cart.asm", mirror: yz)', cart=CART, **parts):
        return dict({"cart.asm": cart}, **files(lines, **parts))

    def near(what, wanted):
        off_ = gap(doc, wanted)
        say(not isinstance(off_, str) and off_ < 1e-3, "%s (%s mm3 off)" % (what, off_ if isinstance(off_, str) else "%.1e" % off_))

    def again(what, new, wanted):
        _found, report = bring_up(doc, new)
        say(report["ok"], "%s %s" % (what, [f["reason"] for f in report["findings"] if f["level"] != "note"]))
        doc.recompute()
        near("... and it is there", wanted)
        found, _report = bring_up(doc, new)
        say(not found["changes"], "... the same files again are nothing new %s" % [(c["key"], c["do"]) for c in found["changes"]])

    _doc, made = built(texts(), "all.asm")
    told("an assembly that is only a mirror image", made, "all")
    say(made.in_place() == ["left"], "it counts once %s" % made.in_place())
    from fission180.partdown import check

    want = carts().Solids[1]  # (the peg)
    row = {"left.peg": {"volume_mm3": want.Volume, "bbox_mm": check.box_of(want), "faces": 6}}
    rows = check.compare(made.everywhere(), row)
    say(rows[0]["ok"], "a list of values finds the peg in it: %s" % rows[0]["say"])
    close(made)
    doc = new_doc("Mirrored")
    bring(doc, texts())
    near("a cart that is only a mirror image", carts())
    joint = step(doc, "cart.asm#pivot")
    say(joint is not None and joints.is_joint(joint), "its inner joint is there")
    from fission180 import parameters

    parameters.set_user(doc, "high", "8 mm")
    doc.recompute()
    joints.after_rebuild(doc, now=True)
    doc.recompute()
    near("a parameter of a part in it", carts(high=8))
    parameters.set_user(doc, "high", "6 mm")
    doc.recompute()
    joints.after_rebuild(doc, now=True)
    doc.recompute()
    bring_up(doc, texts(peg=PEG.replace("= 9", "= 14")))
    undo(doc)
    near("a taller peg, undone", carts())
    again("a taller peg", texts(peg=PEG.replace("= 9", "= 14")), carts(tall=14))
    again("another angle", texts(cart=CART.replace("20", "50")), carts(angle=50))
    turned_ = CART.replace("20", "50")
    left, right = '  use left = assembly("cart.asm", mirror: yz)', '  use right = assembly("cart.asm")'
    again("the plain one comes too", texts(right + "\n" + left, turned_), carts(angle=50, ways=(None, "yz")))
    undo(doc)
    undo(doc)
    near("... undone", carts(angle=50))
    again("the plain one after it", texts(left + "\n" + right, turned_), carts(angle=50, ways=(None, "yz")))
    pivot = step(doc, "cart.asm#pivot")
    say(pivot is not None and "Invalid" not in pivot.State, "its joint is still there")
    again("the plain one goes", texts(left, turned_), carts(angle=50))
    again("the mirror image becomes the plain one", texts(left.replace(", mirror: yz", ""), turned_), carts(angle=50, ways=(None,)))
    again("and a mirror image again", texts(left, CART), carts())
    joints.drive(step(doc, "cart.asm#pivot"), angle=70.0)
    doc.recompute()
    near("the joint of the original moves its mirror image", carts(angle=70))
    alone = Part.makeBox(5, 3, 9)
    again("another part in its place", texts('  use one = part("peg.part")'), alone)
    App.closeDocument(doc.Name)


def main():
    from fission180 import joints

    joints.own_solver_off()  # (as in Fission itself, with and without its window)
    ran("joints", leaning, sets, grounded, slides, ring, rings, nested, renewed, mirrored)
