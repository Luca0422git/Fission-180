# SPDX-License-Identifier: LGPL-2.1-or-later
"""Programs to start from (SOLID > CREATE > Code, "Start from"; the AI help topic shows two). Written for
Fission 180: each makes a part someone could print or mill today, and shows a few words of the language.
Pure Python. (title, what it is, text); all in mm, as every example says its unit itself."""

from .i18n import tr

BLANK = '''# A part as a short program. Change a number and look.
width = param("width", 60, "mm")
depth = param("depth", 40, "mm")
height = param("height", 10, "mm")

part = box(width, depth, height)
part = part.fillet(4, "upright")
part -= cylinder(8, height)

make(part)
'''

BOX = '''# A box with a lid that slips over it. Tick "lid" for the lid:
# a second Code step with the tick on gives the other half.
width = param("width", 80, "mm", min=20)
depth = param("depth", 50, "mm", min=20)
height = param("height", 30, "mm", min=5)
wall = param("wall", 2, "mm", min=0.8, max=6)
gap = param("gap", 0.2, "mm", note="Room between lid and box")
lid = param("lid", False)

corner = 5
rim = 8    # how far the lid comes down

if lid:
    out = wall + gap
    part = rectangle(width + 2 * out, depth + 2 * out, round=corner + out).extrude(rim + wall)
    part -= rectangle(width + 2 * gap, depth + 2 * gap, round=corner + gap).extrude(rim).move(z=wall)
    part = part.chamfer(0.8, "bottom outside")
else:
    part = rectangle(width, depth, round=corner).extrude(height)
    inside = rectangle(width - 2 * wall, depth - 2 * wall, round=corner - min(wall, 4))
    part -= inside.extrude(height).move(z=wall)

make(part)
'''

BRACKET = '''# A shelf bracket: two legs, a rib, screw holes.
leg = param("leg", 80, "mm", min=30)
width = param("width", 30, "mm", min=26)
thick = param("thick", 5, "mm", min=3, max=8)
screw = param("screw", 4.5, "mm", min=2, max=5, note="Diameter of the screw holes")
holes = param("holes", 2, min=1, max=3, note="In a row, beside the rib on each side")

# seen from the side: x along the shelf, y up the wall
side = polygon([(0, 0), (leg, 0), (leg, thick), (thick, thick), (thick, leg), (0, leg)])
part = side.extrude(width, both=True)

rib = polygon([(thick, thick), (leg * 0.7, thick), (thick, leg * 0.7)]).extrude(thick, both=True)
part = part + rib

# the holes stand beside the rib, first in the leg that lies
hole = cylinder(screw, thick) + cone(screw, screw * 2, screw / 2).move(z=thick - screw / 2)
hole = hole.turn(-90, "x")    # now it goes along y
beside = (width + thick) / 4
for i in range(holes):
    x = leg - 10 - i * (leg * 0.7 / holes)
    for z in (-beside, beside):
        part -= hole.move(x=x, z=z)
        part -= hole.mirror("x").turn(-90, "z").move(y=x, z=z)

make(part.turn(90, "x"))
'''

KNOB = '''# A knob to turn by hand, for a hexagon bolt pushed in from below.
size = param("size", 40, "mm", min=20)
height = param("height", 15, "mm", min=8)
grips = param("grips", 8, min=3, max=16)
bolt = param("bolt", 6, "mm", choices=[4, 5, 6, 8], note="M4, M5, M6 or M8")

across = {4: 7, 5: 8, 6: 10, 8: 13}[bolt]    # the wrench size of its head
head = {4: 2.8, 5: 3.5, 6: 4, 8: 5.3}[bolt]

part = cylinder(size, height)
dent = size / grips * 1.6
part -= cylinder(dent, height).move(x=size / 2 + dent * 0.2).repeat_round(grips)
part = part.fillet(1.5, "top, bottom")

part -= cylinder(bolt + 0.4, height)
part -= regular_polygon(6, across + 0.3, flats=True).extrude(head + 0.5)

make(part)
'''

HONEYCOMB = '''# A plate with a honeycomb of holes: light, and air goes through.
width = param("width", 100, "mm", min=30)
depth = param("depth", 60, "mm", min=30)
thick = param("thick", 3, "mm", min=0.4)
cell = param("cell", 10, "mm", min=4, note="From side to side of a hole")
wall = param("wall", 1.6, "mm", min=0.4)
frame = param("frame", 5, "mm", min=1)

step = cell + wall
row = step * sqrt(3) / 2
hole = regular_polygon(6, cell, flats=True).turn(30).extrude(thick)

part = rectangle(width, depth, round=4).extrude(thick)
rows = int((depth - 2 * frame - cell * 2 / sqrt(3)) / row) + 1
columns = int((width - 2 * frame - cell) / step) + 1

holes = []
for j in range(rows):
    count = columns - j % 2       # every other row has one less, so it lies between
    for i in range(count):
        x = (i - (count - 1) / 2) * step
        y = (j - (rows - 1) / 2) * row
        holes.append(hole.move(x=x, y=y))

print(len(holes), "holes")
make(part - holes)
'''

VASE = '''# A twisted vase, solid inside. Slice it in "vase mode" (one wall, no top),
# or tick "hollow" for a vase with a wall of its own.
height = param("height", 120, "mm", min=20)
width = param("width", 60, "mm", min=20)
sides = param("sides", 6, min=3, max=12)
twist = param("twist", 60, "deg", min=-180, max=180)
lean = param("lean", 4, "deg", min=-5, max=15, note="How far the sides lean out")
hollow = param("hollow", False)
wall = param("wall", 2, "mm", min=0.8, max=4)

if width / 2 + height * tan(lean) < width / 8 + wall:
    stop("The sides meet before the top: less lean or height, or more width.")

corners = [(width / 2 * cos(360 * i / sides), width / 2 * sin(360 * i / sides)) for i in range(sides)]
levels = 4

def vase(thinner, bottom):
    """Rings on top of each other, each turned a little more, and a skin over them."""
    rings = []
    for k in range(levels + 1):
        z = bottom + (height - bottom) * k / levels
        ring = polygon(corners, round=wall + width / 15).scale(1 + z * tan(lean) / (width / 2))
        if thinner:
            ring = ring.offset(-thinner)
        rings.append(ring.turn(twist * z / height).move(z=z))
    return loft(rings)

part = vase(0, 0)
if hollow:
    part -= vase(wall, wall)
make(part)
'''

JAR = '''# A round jar with a lid that is pushed on (no thread). Tick "lid" for the lid.
inside = param("inside", 50, "mm", min=15, note="Diameter inside")
height = param("height", 60, "mm", min=20)
wall = param("wall", 2, "mm", min=1, max=5)
gap = param("gap", 0.15, "mm", note="Room between lid and jar")
lid = param("lid", False)

outside = inside + 4 * wall     # the lid ends flush with the jar
neck = inside + 2 * wall
rim = 10

if lid:
    part = cylinder(outside, rim + wall)
    part -= cylinder(neck + 2 * gap, rim).move(z=wall)
    part = part.fillet(1, "bottom")
else:
    part = cylinder(outside, height - rim) + cylinder(neck, height)
    part -= cylinder(inside, height).move(z=wall)
    part = part.fillet(1, "bottom outside")

make(part)
'''

PULLEY = '''# A pulley for a V-belt, with a keyway: a profile turned on a lathe.
size = param("size", 80, "mm", min=40, note="Outside diameter")
width = param("width", 16, "mm", min=8)
bore = param("bore", 12, "mm", min=5, max=16)
groove = param("groove", 9, "mm", min=2, max=12, note="Depth of the groove")
angle = param("angle", 38, "deg", min=30, max=45)

# half of its cut: x is the distance from the axis, y goes along it
r = size / 2
low = 3                                      # half the floor of the groove
top = low + groove * tan(angle / 2)          # half its mouth
half = width / 2
if r - groove < bore / 2 + 1:
    stop("The groove reaches the bore: less groove or bore, or a larger size.")
if top > half - 0.4:
    stop("The groove is wider than the pulley: more width, or less groove.")

cut = polygon([
    (bore / 2, -half), (r, -half), (r, -top), (r - groove, -low),
    (r - groove, low), (r, top), (r, half), (bore / 2, half),
])
part = cut.revolve()

part -= box(bore / 3, bore / 2 + 2.2, width).move(y=(bore / 2 + 2.2) / 2, z=-half)
make(part.move(z=half))
'''

ELBOW = '''# A pipe bend with a flange at each end.
inside = param("inside", 20, "mm", min=5, max=35)
wall = param("wall", 3, "mm", min=1, max=10)
bend = param("bend", 40, "mm", min=30, note="Radius of the bend")
bolts = param("bolts", 4, min=2, max=12)

pipe = inside + 2 * wall
rim = pipe + 30
thick = 6
leg = bend + 15

way = line([(0, 0, 0), (0, 0, leg), (leg, 0, leg)], round=bend)

flange = cylinder(rim, thick)
flange -= cylinder(5.5, thick).move(x=pipe / 2 + 8).repeat_round(bolts)

part = circle(pipe).sweep(way)
part += flange
part += flange.turn(-90, "y").move(x=leg, z=leg)
part -= circle(inside).sweep(way)
make(part)
'''

TAG = '''# A name tag for a key ring.
name = param("name", "ANNA")
size = param("size", 12, "mm", min=5, note="Height of the letters")
thick = param("thick", 3, "mm", min=1.5)

letters = text(name, size, bold=True)
w = letters.size()[0]
letters = letters.move(x=-letters.center()[0], y=-letters.center()[1])

ring = size * 0.5
length = w + size * 1.6 + ring
part = slot(length, size * 1.7).extrude(thick)
part = part.move(x=-ring / 2).chamfer(0.5, "top, bottom")
part -= cylinder(ring, thick).move(x=-w / 2 - size * 0.45)

make(part + letters.extrude(1).move(z=thick, x=ring * 0.3))
'''

BOLT = '''# A bolt to print, and with "nut" ticked the nut that turns on it.
size = param("size", "M10", choices=["M6", "M8", "M10", "M12"])
long = param("long", 25, "mm", min=8, max=40, note="Of the thread")
room = param("room", 0.1, "mm", min=0, max=0.2, note="More: turns more easily")
nut = param("nut", False)

flats = {"M6": 10, "M8": 13, "M10": 16, "M12": 18}[size]    # the wrench
head = regular_polygon(6, flats, flats=True)

if nut:
    high = flats / 2
    part = head.extrude(high) - thread(size, high, inside=True, room=room)
else:
    part = head.extrude(flats * 0.4).chamfer(0.5, "bottom")
    part += thread(size, long, room=room).move(z=flats * 0.4)

make(part)
'''

GEAR = '''# A gear on a shaft with a flat side. Two of them run together when
# their module is the same, (teeth + teeth) * module / 2 apart.
teeth = param("teeth", 24, min=16, max=80)
module = param("module", 1.5, min=1, max=3, note="The size of a tooth, in mm")
thick = param("thick", 8, "mm", min=3)
slant = param("slant", 0, "deg", min=-20, max=20, note="Slanted teeth; the other gear needs minus this")
shaft = param("shaft", 5, "mm", min=2, max=8)
room = param("room", 0.1, "mm", min=0, max=0.2)

part = gear(teeth, module, room=room).extrude(thick, twist=slant)
part += cylinder(shaft + 6, thick + 6)

# the shaft's hole, a flat side left standing
hole = circle(shaft) - rectangle(shaft, shaft).move(x=shaft * 0.9)
make(part - hole.extrude(thick + 6))
'''

EXAMPLES = [
    (tr("Block with a hole"), tr("The shortest one: three numbers, a block, a hole"), BLANK),
    (tr("Box with a lid"), tr("A box and its slip-on lid, with one tick between them"), BOX),
    (tr("Shelf bracket"), tr("Two legs, a rib and countersunk screw holes"), BRACKET),
    (tr("Knob for a bolt"), tr("A knob to turn by hand, round a hexagon bolt"), KNOB),
    (tr("Honeycomb plate"), tr("A light plate full of hexagon holes"), HONEYCOMB),
    (tr("Twisted vase"), tr("A vase for vase mode, or with a wall"), VASE),
    (tr("Jar with a lid"), tr("A round jar, its lid pushed on"), JAR),
    (tr("Pulley"), tr("Turned like on a lathe, with a keyway"), PULLEY),
    (tr("Pipe bend"), tr("A swept pipe with two flanges"), ELBOW),
    (tr("Name tag"), tr("Raised letters on a tag for a key ring"), TAG),
    (tr("Bolt and nut"), tr("Real threads, with room for printing; a tick gives the nut"), BOLT),
    (tr("Gear wheel"), tr("A gear with a hub, for a shaft with a flat side"), GEAR),
]


def text_of(title):
    return next(text for name, _what, text in EXAMPLES if name == title)
