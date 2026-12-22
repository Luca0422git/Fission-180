# SPDX-License-Identifier: LGPL-2.1-or-later
"""Things a person makes with FORM > MODIFY, step by step as they would, with the tools' own functions:
each step is (what is done, the cage after it). Tests and pictures use them."""

import math

import numpy as np

from fission180 import form_cage as fc, form_create, form_edit, form_modify as fm


def near(cage, kind, *place):
    """The point, edge or face whose middle is nearest to the place."""
    if kind == "points":
        return int(np.argmin(np.linalg.norm(cage.points - place, axis=1)))
    names = list(cage.edges()) if kind == "edges" else list(range(len(cage.faces)))
    middle = [cage.points[list(e if kind == "edges" else cage.faces[e])].mean(axis=0) for e in names]
    return names[int(np.argmin(np.linalg.norm(np.array(middle) - place, axis=1)))]


def lifted(cage, points, by):
    out = cage.points.copy()
    out[list(points)] += np.array(by, dtype=float)
    return cage.copy(out)


def loop(cage, *place):
    from fission180 import form_pick

    found = form_pick.loop(cage, near(cage, "edges", *place))
    return [fc.edge(*e) for e in found]


def mouse():
    """A computer mouse: a box, the back high and the front low, a line round the foot kept sharp, a groove
    between the buttons, softer sides."""
    c = form_create.box(110, 60, 34, (4, 4, 2))
    yield "box", c
    top = [p for p in range(len(c.points)) if c.points[p][2] > 33]
    pts = c.points.copy()
    for p in top:
        x = pts[p][0] / 55
        pts[p][2] = 34 - 10 * max(0, x) ** 1.0 - 4 * max(0, -x) ** 2 - 5 * (abs(pts[p][1]) / 30) ** 2
    c = c.copy(pts)
    yield "a rounded back", c
    foot = [e for e in c.edges() if all(c.points[p][2] < 1e-9 for p in e)
            and any(all(abs(abs(c.points[p][d]) - s) < 1e-9 for p in e) for d, s in ((0, 55), (1, 30)))]  # fmt: skip
    c = fm.crease(c, foot)[0]
    yield "a flat, sharp foot", c
    line = [e for e in c.edges() if all(abs(c.points[p][1]) < 1e-9 and c.points[p][2] > 15
                                        and c.points[p][0] > -1 for p in e)]  # fmt: skip
    c, after = fm.insert_edge(c, line, 0.12, "both")
    yield "lines beside the middle of the front", c
    c = lifted(c, {p for e in line for p in e if c.points[p][0] > 1}, (0, 0, -3))
    yield "a groove between the buttons", c
    sides = [n for n, f in enumerate(c.faces) if abs(c.points[list(f), 1]).min() > 25]
    c = fm.smooth(c, sides, 0.3)[0]
    yield "softer sides", c


def bottle():
    """A bottle: a cylinder, its shoulder and neck, a floor, a sharp line round the floor, a handle bridged
    from the shoulder to the belly, a wall 2 mm thick."""
    c = form_create.cylinder(70, 160, (8, 8))
    yield "cylinder", c
    pts = c.points.copy()
    for p in range(len(pts)):
        z = pts[p][2]
        k = 1.0 if z <= 100 else 0.75 if z <= 121 else 0.42
        pts[p][:2] *= k
    c = c.copy(pts)
    yield "shoulder and neck", c
    low = [e for e in c.rim() if c.points[e[0]][2] < 1]
    c = fm.fill_hole(c, low[0])[0]
    c = fm.crease(c, low)[0]
    yield "a floor with a sharp edge", c
    faces = [near(c, "faces", 40, 13, z) for z in (110, 30)]
    out = np.array([math.cos(math.pi / 8), math.sin(math.pi / 8), 0])
    for step in (16, 20):  # (in two steps: the handle then leaves room for the fingers)
        c, _after = form_edit.extrude(c, {"faces": faces, "edges": [], "points": []})
        c = lifted(c, {p for n in faces for p in c.faces[n]}, out * step)
    yield "two stubs", c
    under = near(c, "faces", *(out * 58 + (0, 0, 100)))
    over = near(c, "faces", *(out * 58 + (0, 0, 40)))
    c = fm.bridge(c, {"faces": [under]}, {"faces": [over]}, 3)[0]
    yield "a handle", c
    c = fm.thicken(c, -2, "soft")[0]
    yield "a wall of 2 mm", c


def mask():
    """A face mask: a sheet bent over a cylinder, two holes for the eyes, a nose pulled out, 3 mm thick."""
    c = form_create.plane(160, 200, (8, 10))
    yield "sheet", c
    pts = c.points.copy()
    angle = pts[:, 0] / 80
    pts[:, 0], pts[:, 2] = 80 * np.sin(angle), 80 * np.cos(angle) - 0.002 * pts[:, 1] ** 2
    c = c.copy(pts)
    yield "bent round the head", c
    eyes = [near(c, "faces", x, 30, z) for x, z in ((-33, 72), (33, 72))]
    c = fm.subdivide(c, eyes)[0]
    yield "finer round the eyes", c
    inner = [near(c, "points", s * 80 * math.sin(30 / 80), 30, 80 * math.cos(30 / 80)) for s in (-1, 1)]
    c = fm.delete(c, points=inner)[0]
    c = fm.delete(c, [near(c, "faces", s * 29, 30, 74) for s in (-1, 1)])[0]
    yield "two holes", c
    nose = [near(c, "points", 0, y, 80) for y in (0, -20)]
    c = lifted(c, nose[:1], (0, 0, 14))
    c = lifted(c, nose[1:], (0, 0, 22))
    yield "a nose", c
    c = fm.thicken(c, 3)[0]
    yield "3 mm thick", c


def ear():
    """A cup's ear: a cup, an arm pulled out of the wall twice and turned down, welded to the wall below."""
    c = form_create.cylinder(80, 80, (8, 5))
    c = fm.fill_hole(c, next(e for e in c.rim() if c.points[e[0]][2] < 1))[0]
    yield "cup", c
    out = np.array([math.cos(math.pi / 8), math.sin(math.pi / 8), 0])
    side = np.array([-out[1], out[0], 0])
    arm = near(c, "faces", *(out * 37 + (0, 0, 56)))
    up = np.array([0.0, 0.0, 1.0])
    for step, down, turn in ((16, 0, 0), (14, -8, 50), (3, -18, 50)):  # (pulled, then turned down)
        c, _after = form_edit.extrude(c, {"faces": [arm], "edges": [], "points": []})
        ends = list(c.faces[arm])
        c = lifted(c, ends, out * step + up * down)
        middle, pts, a = c.points[ends].mean(axis=0), c.points.copy(), math.radians(turn)
        for p in ends:
            x, y, z = ((pts[p] - middle) @ d for d in (out, side, up))
            y *= 0.75  # (each a little narrower)
            pts[p] = (middle + side * y + out * (x * math.cos(a) + z * math.sin(a))
                      + up * (z * math.cos(a) - x * math.sin(a)))  # fmt: skip
        c = c.copy(pts)
        yield "an arm, %d mm further" % step, c
    wall = near(c, "faces", *(out * 37 + (0, 0, 8)))
    c = fm.bridge(c, {"faces": [arm]}, {"faces": [wall]}, 2)[0]
    yield "back to the wall", c


THINGS = {"mouse": mouse, "bottle": bottle, "mask": mask, "ear": ear}
