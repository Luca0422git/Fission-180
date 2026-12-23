# SPDX-License-Identifier: LGPL-2.1-or-later
"""Programs a person or an AI would write for the Code step (gears, threads by hand, enclosures, hinges, vases,
pegboard hooks, honeycombs, letters, sweeps, lofts), run by code_check.programs(). (name, program, its volume by hand
or None, how near)."""

from math import hypot, pi, radians, sin, sqrt, cos


def _teeth(count, points):
    """The corners of a gear: for each tooth these (radius, degrees from its middle)."""
    return [(r * cos(radians(360 / count * i + a)), r * sin(radians(360 / count * i + a)))
            for i in range(count) for r, a in points]


def _area(points):
    pairs = zip(points, points[1:] + points[:1])
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in pairs)) / 2


def _turned(points):
    """The volume of an outline (distance from the axis, height) turned round the axis: a cone's ring for each side."""
    pairs = zip(points, points[1:] + points[:1])
    return abs(sum((a[0] ** 2 + a[0] * b[0] + b[0] ** 2) * (b[1] - a[1]) for a, b in pairs)) * pi / 3


def _ridge(radius, high, wide, pitch, length, steps=20000):
    """What a thread adds to a bar: a triangle `wide` at the bar and `high` out, seen in any cut through the axis."""
    total = sum((radius + max(0.0, high * (1 - abs((i + 0.5) / steps * pitch - pitch / 2) / (wide / 2)))) ** 2 - radius ** 2
                for i in range(steps))
    return pi * total / steps * length


PROGRAMS = [
    ("spur gear trapezoid teeth", """teeth = param("teeth", 20)
module = 2
r_out = module * (teeth + 2) / 2
r_root = module * (teeth - 2.5) / 2
points = []
for i in range(teeth):
    angle = 360 / teeth * i
    points.append((r_root * cos(angle - 6), r_root * sin(angle - 6)))
    points.append((r_out * cos(angle - 2.5), r_out * sin(angle - 2.5)))
    points.append((r_out * cos(angle + 2.5), r_out * sin(angle + 2.5)))
    points.append((r_root * cos(angle + 6), r_root * sin(angle + 6)))
gear = polygon(points).extrude(8)
gear -= cylinder(6, 8)
make(gear)""",
     (_area(_teeth(20, ((17.5, -6), (22, -2.5), (22, 2.5), (17.5, 6)))) - 9 * pi) * 8, 1e-5),
    ("involute gear", """def involute(base, t):
    # t in degrees
    a = t * pi / 180
    return (base * (cos(t) + a * sin(t)), base * (sin(t) - a * cos(t)))

z = param("teeth", 18, min=10)
m = param("module", 2, "mm")
pressure = 20
rp = m * z / 2
rb = rp * cos(pressure)
ra = rp + m
rf = rp - 1.25 * m
tmax = sqrt((ra / rb) ** 2 - 1) * 180 / pi
half = 90 / z + (tan(pressure) * 180 / pi - pressure)
def rotate(p, a):
    return (p[0] * cos(a) - p[1] * sin(a), p[0] * sin(a) + p[1] * cos(a))
outline = []
for i in range(z):
    mid = 360 / z * i
    right = [rotate(involute(rb, tmax * k / 6), mid - half) for k in range(7)]
    left = [rotate((x, -y), mid + half) for x, y in [involute(rb, tmax * k / 6) for k in range(6, -1, -1)]]
    foot = rf
    outline.append((foot * cos(mid - half), foot * sin(mid - half)))
    outline += right + left
    outline.append((foot * cos(mid + half), foot * sin(mid + half)))
make(polygon(outline).extrude(6) - cylinder(8, 6))""",
     None, 1e-5),
    ("helical gear", """pts = []
for i in range(12):
    a = i * 30
    pts += [(18*cos(a-9), 18*sin(a-9)), (22*cos(a-4), 22*sin(a-4)), (22*cos(a+4), 22*sin(a+4)), (18*cos(a+9), 18*sin(a+9))]
make(polygon(pts).extrude(10, twist=20))""",
     _area(_teeth(12, ((18, -9), (22, -4), (22, 4), (18, 9)))) * 10, 1e-5),
    ("bevel gear blank", """make(cone(40, 24, 10) - cylinder(8, 10))""",
     pi * 10 / 3 * (400 + 240 + 144) - 160 * pi, 1e-5),
    ("bolt with thread", """d = param("d", 8, "mm")
pitch = 1.25
length = 20
core = d - 1.0825 * pitch
bolt = cylinder(core, length)
tooth = polygon([(-0.2, -pitch*0.48), (0, -pitch*0.48), (0.541 * pitch, -pitch*0.06), (0.541*pitch, pitch*0.06), (0, pitch*0.48), (-0.2, pitch*0.48)])
bolt += tooth.sweep(helix(core, pitch, length - 4)).move(z=2)
bolt += regular_polygon(6, 13, flats=True).extrude(5.3).move(z=-5.3)
make(bolt)""",
     None, 1e-5),
    ("nut with thread", """pitch = 1.5
nut = regular_polygon(6, 17, flats=True).extrude(8) - cylinder(8.5, 8)
cutter = polygon([(-0.3, -0.7), (0, -0.7), (0.8, 0), (0, 0.7), (-0.3, 0.7)]).sweep(helix(8.5, pitch, 12)).move(z=-2)
make(nut - cutter)""",
     None, 1e-5),
    ("bottle neck thread 2 turns", """neck = cylinder(24, 14) - cylinder(20, 14)
ridge = polygon([(-0.4, -1), (0, -1), (1.2, -0.3), (1.2, 0.3), (0, 1), (-0.4, 1)])
neck += ridge.sweep(helix(24, 3, 6)).move(z=4)
make(neck)""",
     None, 1e-5),
    ("enclosure 4 bosses", """w, d, h, t = 90, 60, 28, 2
case = rectangle(w, d, round=6).extrude(h).shell(t, open="top")
for x in (-1, 1):
    for y in (-1, 1):
        boss = cylinder(8, h - 4).move(x=x * (w / 2 - 7), y=y * (d / 2 - 7))
        case += boss
        case -= cylinder(2.8, h).move(x=x * (w / 2 - 7), y=y * (d / 2 - 7), z=4)
make(case)""",
     None, 1e-5),
    ("enclosure plain", """w=80
d=50
h=30
t=2
body = box(w,d,h) - box(w-2*t,d-2*t,h).move(z=t)
make(body)""",
     80 * 50 * 30 - 76 * 46 * 28, 1e-5),
    ("enclosure vents", """case = box(80, 50, 30).shell(2, open="top")
slot1 = slot(16, 3).extrude(10, both=True).turn(90, "x").move(y=-25, z=15)
case -= slot1.repeat(4, z=0, x=18).move(x=-27)
make(case)""",
     80 * 50 * 30 - 76 * 46 * 28 - 4 * (13 * 3 + pi * 2.25) * 2, 1e-5),
    ("hinge leaf", """leaf = box(40, 30, 3).move(y=17)
barrel = cylinder(8, 40).turn(90, "y").move(x=-20, z=4)
part = leaf + barrel + box(40, 6, 3).move(y=2)
for i in range(5):
    if i % 2 == 1:
        part -= box(8.4, 9, 9).move(x=-16 + 8 * i, y=0, z=-0.5)
part -= cylinder(3.2, 50).turn(90, "y").move(x=-25, z=4)
make(part)""",
     None, 1e-5),
    ("vase sine", """layers = 12
rings = []
for i in range(layers + 1):
    z = 100 * i / layers
    d = 60 + 15 * sin(i * 30)
    rings.append(circle(d).move(z=z))
vase = loft(rings)
make(vase.shell(2, open="top"))""",
     None, 1e-5),
    ("vase revolve", """outline = [(0, 0), (30, 0), (38, 30), (22, 70), (28, 90), (26, 90), (20, 70), (36, 30), (28, 2), (0, 2)]
make(polygon(outline).revolve())""",
     _turned(((0, 0), (30, 0), (38, 30), (22, 70), (28, 90), (26, 90), (20, 70), (36, 30), (28, 2), (0, 2))), 1e-5),
    ("vase smooth lines", """r = [(0, 0), (30, 0), (38, 30), (22, 70), (28, 90)]
wall = line([(30, 0), (38, 30), (22, 70), (28, 90)], smooth=True).thicken(2)
make(wall.revolve() + cylinder(60, 2).move(z=-1))""",
     None, 1e-5),
    ("pegboard hook", """rod = 6
hook = line([(0, 0, 0), (0, 0, 12), (10, 0, 12), (10, 0, -30), (45, 0, -30), (45, 0, -15)], round=4)
make(circle(rod).sweep(hook))""",
     9 * pi * (12 + 10 + 42 + 35 + 15 - 8 * 4 + 2 * pi * 4), 1e-5),
    ("pegboard plate", """plate = box(60, 5, 40)
for x in (-12.7, 12.7):
    plate += cylinder(6, 8).turn(90, "x").move(x=x, y=-2.5, z=32)
make(plate)""",
     60 * 5 * 40 + 2 * pi * 9 * 8, 1e-5),
    ("honeycomb own", """s = 8
hexa = regular_polygon(6, s, flats=True).extrude(4)
part = box(80, 60, 4)
holes = []
for row in range(-3, 4):
    for col in range(-3, 4):
        holes.append(hexa.turn(30).move(x=col * 10 + (row % 2) * 5, y=row * 8.66))
part -= union(holes)
make(part)""",
     80 * 60 * 4 - 49 * sqrt(3) / 2 * 64 * 4 + 14 * (3 * 8.66 + 8 / sqrt(3) - 30) ** 2 * sqrt(3) * 4, 1e-5),
    ("text plate raised", """make(box(60, 20, 3) + text('HELLO', 8).move(x=-20, y=-4, z=3).extrude(1))""",
     None, 1e-5),
    ("text plate engraved", """t = text('OK', 10)
t = t.move(x=-t.center()[0], y=-t.center()[1], z=2)
make(box(40, 20, 3) - t.extrude(1))""",
     None, 1e-5),
    ("text on side", """t = text('SIDE', 6).extrude(1).turn(90, 'x').move(x=-10, y=-10, z=3)
make(box(40, 20, 12) + t)""",
     None, 1e-5),
    ("spring", """make(circle(2).sweep(helix(20, 5, 40)))""",
     8 * pi * hypot(20 * pi, 5), 1e-4),
    ("conical spring", """make(circle(2).sweep(helix(30, 5, 30, top=12)))""",
     None, 1e-5),
    ("spring flat ends", """c = circle(3).sweep(helix(20, 6, 48))
make(c & box(60, 60, 42).move(z=3))""",
     None, 1e-5),
    ("funnel", """make(loft([circle(60), circle(12).move(z=40)]) - loft([circle(56), circle(8).move(z=40)]))""",
     pi * 40 / 12 * (3600 + 720 + 144 - 3136 - 448 - 64), 1e-5),
    ("square to round duct", """outer = loft([rectangle(40, 40), circle(30).move(z=50)])
inner = loft([rectangle(36, 36), circle(26).move(z=50)])
make(outer - inner)""",
     None, 1e-5),
    ("washer", """make(cylinder(20, 2) - cylinder(10.5, 2))""",
     pi / 4 * (400 - 110.25) * 2, 1e-5),
    ("hex standoff", """make(regular_polygon(6, 7, flats=True).extrude(20) - cylinder(3.3, 8) - cylinder(3.3, 8).move(z=12))""",
     49 * sqrt(3) / 2 * 20 - 2 * pi * 1.65 ** 2 * 8, 1e-5),
    ("L bracket gusset", """base = box(60, 40, 4)
wall = box(4, 40, 50).move(x=-28)
g = polygon([(-26, 4), (10, 4), (-26, 40)]).extrude(4, both=True).turn(90, "x")
part = base + wall + g
part -= cylinder(5, 4).move(x=15, y=12)
part -= cylinder(5, 4).move(x=15, y=-12)
make(part)""",
     60 * 40 * 4 + 4 * 40 * 46 + 36 * 36 / 2 * 4 - 2 * pi * 6.25 * 4, 1e-5),
    ("cable clip", """ring = circle(12) - circle(8)
ring -= rectangle(6, 5).move(x=5)
make(ring.extrude(10) + box(4, 14, 10).move(x=-7))""",
     None, 1e-5),
    ("drawer handle", """p = line([(-48, 0, 0), (-48, 0, 25), (48, 0, 25), (48, 0, 0)], round=12)
make(ellipse(12, 8).sweep(p))""",
     24 * pi * (50 + 96 - 48 + 12 * pi), 1e-5),
    ("phone stand", """side = polygon([(0, 0), (80, 0), (80, 8), (30, 8), (55, 80), (47, 83), (18, 8), (8, 8), (8, 18), (0, 18)])
make(side.extrude(60).turn(90, "x").fillet(1, "along y"))""",
     None, 1e-5),
    ("knurled knob", """k = cylinder(30, 12)
for i in range(36):
    k -= cylinder(2, 12).move(x=15).turn(i * 10)
make(k)""",
     None, 1e-5),
    ("star", """pts = [((20 if i % 2 == 0 else 9) * cos(36 * i), (20 if i % 2 == 0 else 9) * sin(36 * i)) for i in range(10)]
make(polygon(pts).extrude(5))""",
     5 * 10 * 0.5 * 20 * 9 * sin(radians(36)), 1e-5),
    ("star rounded", """pts = [((20 if i % 2 == 0 else 9) * cos(36 * i), (20 if i % 2 == 0 else 9) * sin(36 * i)) for i in range(10)]
make(polygon(pts, round=1).extrude(5).fillet(0.5, 'top'))""",
     None, 1e-5),
    ("dice", """d = box(16, 16, 16).fillet(2)
pip = sphere(3)
d -= pip.move(z=16)
for s in (-1, 1):
    d -= pip.move(x=8, y=4 * s, z=8 + 4 * s)
make(d)""",
     None, 1e-5),
    ("pipe tee", """make((cylinder(20, 60) + cylinder(20, 30).turn(90, 'y').move(z=30)) - cylinder(16, 60) - cylinder(16, 30).turn(90, 'y').move(z=30))""",
     None, 1e-5),
    ("lego brick", """b = box(31.8, 15.8, 9.6) - box(28.8, 12.8, 8.1)
for x in range(4):
    for y in range(2):
        b += cylinder(4.8, 1.8).move(x=(x - 1.5) * 8, y=(y - 0.5) * 8, z=9.6)
for x in range(3):
    b += (cylinder(6.51, 8.1) - cylinder(4.8, 8.1)).move(x=(x - 1) * 8)
make(b)""",
     31.8 * 15.8 * 9.6 - 28.8 * 12.8 * 8.1 + 8 * pi * 2.4 ** 2 * 1.8 + 3 * pi / 4 * (6.51 ** 2 - 4.8 ** 2) * 8.1, 1e-5),
    ("fan grille rings", """g = cylinder(80, 3) - cylinder(74, 3)
for d in (20, 40, 60):
    g += cylinder(d, 3) - cylinder(d - 3, 3)
for i in range(4):
    g += box(76, 3, 3).turn(45 * i)
make(g)""",
     None, 1e-5),
    ("slot ring grille", """make(cylinder(80, 3) - slot(20, 5).extrude(3).move(x=22).repeat_round(8))""",
     pi * 1600 * 3 - 8 * (75 + pi * 6.25) * 3, 1e-5),
    ("cam", """make(loft([circle(20), circle(20).move(z=5)]) + cylinder(10, 5).move(x=10))""",
     None, 1e-5),
    ("cam hull by polygon", """from_a = []
for a in range(90, 271, 15):
    from_a.append((10 * cos(a), 10 * sin(a)))
for a in range(-60, 61, 15):
    from_a.append((25 + 4 * cos(a), 4 * sin(a)))
make(polygon(from_a).extrude(6))""",
     None, 1e-5),
    ("dovetail", """t = polygon([(-5, 0), (5, 0), (8, 6), (-8, 6)]).extrude(40)
make(box(30, 12, 40) + t.move(y=6))""",
     30 * 12 * 40 + 13 * 6 * 40, 1e-5),
    ("ratchet", """pts = []
n = 16
for i in range(n):
    a = 360 / n * i
    pts.append((20 * cos(a), 20 * sin(a)))
    pts.append((24 * cos(a), 24 * sin(a)))
make(polygon(pts).extrude(5) - cylinder(8, 5))""",
     (16 * 0.5 * 24 * 20 * sin(radians(22.5)) - 16 * pi) * 5, 1e-5),
    ("keyring torus", """make(torus(30, 4))""",
     2 * pi ** 2 * 15 * 4, 1e-5),
    ("ball bearing race", """p = polygon([(10, 0), (15, 0), (15, 9), (10, 9)]) - circle(6).move(x=16, y=4.5)
make(p.revolve())""",
     None, 1e-5),
    ("spiral", """pts = []
for i in range(60):
    a = i * 18
    r = 5 + a / 360 * 5
    pts.append((r * cos(a), r * sin(a)))
make(line(pts, smooth=True).thicken(1.5).extrude(4))""",
     None, 1e-5),
    ("spiral corners", """pts = []
for i in range(60):
    a = i * 18
    r = 5 + a / 360 * 5
    pts.append((r * cos(a), r * sin(a)))
make(line(pts).thicken(1.5).extrude(4))""",
     None, 1e-5),
    ("wave washer", """rings = []
make(polygon([(x, 3 * sin(x * 6)) for x in range(0, 121, 4)] + [(120, 20), (0, 20)]).extrude(5))""",
     None, 1e-5),
    ("airfoil", """up = []
low = []
for i in range(21):
    x = (1 - cos(i * 9)) / 2
    t = 5 * 0.12 * (0.2969 * sqrt(x) - 0.126 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 - 0.1036 * x ** 4)
    up.append((x * 100, t * 100))
    low.append((x * 100, -t * 100))
make(polygon(up[::-1] + low[1:-1]).extrude(50))""",
     None, 1e-5),
    ("lattice", """bars = []
for i in range(6):
    bars.append(box(60, 2, 2).move(y=(i - 2.5) * 10))
    bars.append(box(2, 60, 2).move(x=(i - 2.5) * 10))
make(union(bars))""",
     12 * 60 * 4 - 36 * 8, 1e-5),
    ("stairs", """s = []
for i in range(8):
    s.append(box(10, 30, 5 * (i + 1)).move(x=10 * i))
make(union(s))""",
     10 * 30 * 5 * 36, 1e-5),
    ("spiral stairs", """s = cylinder(10, 60)
step = box(30, 10, 4).move(x=15)
for i in range(12):
    s = s + step.turn(30 * i).move(z=5 * i)
make(s)""",
     None, 1e-5),
    ("cookie cutter", """heart = polygon([(0, -20), (22, 4), arc((14, 20), (0, 10)), arc((-14, 20), (-22, 4))])
make(heart.offset(1).extrude(15) - heart.extrude(15))""",
     None, 1e-5),
    ("tray", """tray = rectangle(120, 80, round=10).extrude(20).shell(2, open='top')
make(tray.fillet(0.5, 'top'))""",
     None, 1e-5),
    ("tray dividers", """tray = box(120, 80, 20) - box(116, 76, 18).move(z=2)
for i in range(1, 4):
    tray += box(2, 76, 18).move(x=-60 + 30 * i, z=2)
make(tray)""",
     120 * 80 * 20 - 116 * 76 * 18 + 3 * 2 * 76 * 18, 1e-5),
    ("wheel spokes", """rim = cylinder(60, 8) - cylinder(50, 8)
hub = cylinder(14, 8)
spoke = box(20, 4, 8).move(x=16)
wheel = rim + hub + spoke.repeat_round(5)
make(wheel - cylinder(5, 8))""",
     None, 1e-5),
    ("clamp half", """b = box(40, 20, 15)
b -= cylinder(20, 20).turn(90, 'x').move(y=10, z=15)
b -= cylinder(4, 15).move(x=15)
b -= cylinder(4, 15).move(x=-15)
make(b)""",
     40 * 20 * 15 - pi * 50 * 20 - 2 * pi * 4 * 15, 1e-5),
    ("inch plate 2", """units('in')
w = param('w', 4, 'in')
make(box(w, 2, 1/4) - cylinder(1/4, 1/4).move(x=w/2 - 1/2))""",
     25.4 ** 3 * (4 * 2 * 0.25 - pi / 64 * 0.25), 1e-5),
    ("cup with handle", """cup = cylinder(70, 80).shell(3, open="top")
handle = rectangle(8, 12).sweep(line([(33, 0, 15), (60, 0, 15), (60, 0, 65), (33, 0, 65)], round=12))
make(cup + handle)""",
     None, 1e-5),
    ("screw boss ribs", """b = cylinder(8, 15) + box(20, 1.5, 12) + box(1.5, 20, 12)
make(b - cylinder(3, 15))""",
     None, 1e-5),
    ("chamfered block", """make(box(20, 20, 10).chamfer(1, 'top').chamfer(1, 'bottom'))""",
     4000 - 2 * (80 * 0.5 - 4 / 3), 1e-5),
    ("snap", """p = polygon([(0, 0), (2, 0), (2, 15), (4, 17), (2, 22), (0, 22)])
make(p.extrude(8))""",
     (2 * 22 + 0.5 * 7 * 2) * 8, 1e-5),
    ("a thread as in any cut through the axis", """d, high, wide, pitch, turns = 10, 1, 1.9, 2, 12
ridge = polygon([(-0.5, -wide / 2), (0, -wide / 2), (high, 0), (0, wide / 2), (-0.5, wide / 2)])
make(cylinder(d, 30).move(z=-3) + ridge.sweep(helix(d, pitch, pitch * turns)))""",
     25 * pi * 30 + _ridge(5, 1, 1.9, 2, 24), 1e-3),
    ("the same thread to the left, turned over and mirrored", """d, high, wide, pitch, turns = 10, 1, 1.9, 2, 12
ridge = polygon([(-0.5, -wide / 2), (0, -wide / 2), (high, 0), (0, wide / 2), (-0.5, wide / 2)])
coil = helix(d, pitch, pitch * turns, left=True).turn(180, "x").mirror("z").turn(35, "y")
make(ridge.sweep(coil) + cylinder(d, 30).move(z=-3).turn(180, "x").mirror("z").turn(35, "y"))""",
     25 * pi * 30 + _ridge(5, 1, 1.9, 2, 24), 1e-3),
]
