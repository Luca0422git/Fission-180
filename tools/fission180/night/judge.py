# SPDX-License-Identifier: LGPL-2.1-or-later
"""Holds the solid Fission 180 made against the calculated one (README.md). Runs inside FreeCAD, needs no window."""

import math

import FreeCAD as App
import numpy as np
import Part

import recipe as recipes
import sums

OFF = 0.01  # mm a surface may be beside the calculated one (OpenCASCADE knows the edge where a hole meets a round to 0.007)
BESIDE = 0.02  # mm to either side of a surface: inside here, outside there
POINTS = 16  # points by chance, asked of both (slow: 3 ms each)
EACH = 5  # points per step on the calculated surface that Fission's must go through as well


def solids_of(shape):
    return list(shape.Solids)


def _spots(face, want=36):
    """Points on a face with the way out, away from its edges."""
    u0, u1, v0, v1 = face.ParameterRange
    if max(abs(u0), abs(u1), abs(v0), abs(v1)) > 1e50:
        return []
    out = []
    n = max(3, int(math.sqrt(want)))
    for tries in (n, 3 * n, 9 * n):
        out = []
        for i in range(tries):
            for j in range(tries):
                # (not the middle: it can lie on an edge, as half of a head's depth on the block's top)
                u = u0 + (u1 - u0) * (i + 0.4371) / tries
                v = v0 + (v1 - v0) * (j + 0.5627) / tries
                if not face.isPartOfDomain(u, v):
                    continue
                try:
                    out.append((face.valueAt(u, v), face.normalAt(u, v)))
                except Part.OCCError:
                    continue
        if len(out) >= 6 and (tries == n or "Plane" not in face.Surface.TypeId):
            break
    if len(out) < 6 and "Plane" in face.Surface.TypeId:  # (a sliver: only its rim was met)
        corners, three = face.tessellate(0.001)
        way = face.normalAt(u0, v0)
        out = [((corners[a] + corners[b] + corners[c]) / 3.0, way) for a, b, c in three]
    if len(out) > 2 * want:
        out = out[:: len(out) // want]
    return [(p, n) for p, n in out if isinstance(n, App.Vector) and n.Length > 0.5]


def _missing(shape, steps, part, near):
    """A piece of the calculated surface that Fission's solid does not have, step by step (however small it is)."""
    draw = np.random.default_rng(5)
    skin = Part.makeCompound(shape.Faces)  # (a point inside a solid is 0 away from it: a hole that is not there)
    for step in steps:
        if not recipes._on(step):
            continue
        own = recipes.surface_of(steps, step)
        if own is None:
            continue
        close = near[np.abs(own(near)) < 0.6]
        if len(close) > 400:
            close = close[draw.choice(len(close), 400, replace=False)]
        if not len(close):
            continue
        P = sums.onto(part, close)
        P = P[np.abs(own(P)) < 1e-4]
        if len(P) > EACH:
            P = P[draw.choice(len(P), EACH, replace=False)]
        for p in P:
            off = Part.Vertex(*(float(c) for c in p)).distToShape(skin)[0]
            if off > OFF and not _ends_here(shape, part, p) and not _hollow_too(steps, part, p):
                return ("missing", "%s: the calculated surface at %s is %.3f mm away from Fission's" % (
                    step["id"], tuple(round(float(c), 3) for c in p), off))
    return None


def _ends_here(shape, part, p):
    """Does Fission's solid go from inside to outside at this spot, where the calculated one does? (OpenCASCADE's word on
    how far away a surface is can be wrong: 0.1 mm, to its edge, for a spot in the middle of a round wall.)"""
    small = np.eye(3) * 1e-4
    way = part(p + small) - part(p - small)
    size = np.linalg.norm(way)
    if size == 0:
        return False
    try:
        inside, outside = (
            any(s.isInside(App.Vector(*(p + way / size * to)), 1e-6, False) for s in solids_of(shape)) for to in (OFF, -OFF)
        )
    except Part.OCCError:
        return False
    return inside and not outside


def _steep(part, P, N, value):
    """Where the calculated part ends right here although its value is not 0: it jumps there, as at the wall inside a
    rounded open rim (solid up to the edge of the flat top, and nothing of it from there on)."""
    return (np.abs(value) > OFF) & (part(P + N * OFF) <= 0) & (part(P - N * OFF) >= 0)


def _thin(shape, number, p, n, beside):
    """Is there another surface of the part within `beside` of this spot, on either side? Then nothing can be told from
    what is `beside` it (the corner of a boss just over the rounded edge of what it stands on)."""
    others = Part.makeCompound([face for k, face in enumerate(shape.Faces, 1) if k != number])
    p, n = App.Vector(*p), App.Vector(*n)
    return any(Part.makeLine(p, p + n * way).distToShape(others)[0] < 1e-7 for way in (beside, -beside))


def _hollow_too(steps, part, p):
    """Could the hollow go on a little past this spot of its calculated wall?"""
    if not any(step["do"] == "shell" for step in steps):
        return False
    small = np.eye(3) * 1e-4
    way = part(p + small) - part(p - small)
    size = np.linalg.norm(way)
    return size > 0 and bool(recipes.may_be_hollow(steps, (p + way / size * 0.05)[None])[0])


def compare(shape, steps):
    """[] when the shape is the calculated part, else [(what, words)], the worst first."""
    faults = []
    part = recipes.Part(steps)
    box = recipes.box_of(steps)
    if shape is None or shape.isNull() or not shape.Faces:
        return [("nothing", "there is no solid")]
    pieces = solids_of(shape)
    if len(pieces) != 1:
        faults.append(("pieces", "%d solids where one was calculated" % len(pieces)))
    if not shape.isValid():
        faults.append(("invalid", "FreeCAD calls the shape invalid"))
    if any(not shell.isClosed() for solid in pieces for shell in solid.Shells):
        faults.append(("open", "the solid is not closed"))
    # every surface of it is where the maths has one, with the part on the right side of it
    worst, where, turned = 0.0, None, []
    draw = np.random.default_rng(3)
    for number, face in enumerate(shape.Faces, 1):
        spots = _spots(face)
        if not spots:
            continue
        P = np.array([tuple(p) for p, _n in spots])
        N = np.array([tuple(n) for _p, n in spots])
        value = part(P)
        value[_steep(part, P, N, value)] = 0.0
        off = np.abs(value)
        doubt = np.flatnonzero(value > OFF)[:40]  # (a hollow that takes more than was calculated)
        if len(doubt):
            free = doubt[recipes.may_be_hollow(steps, P[doubt])]
            left = np.setdiff1d(np.arange(len(P)), free)
            P, N, off = P[left], N[left], off[left]
            if not len(P):
                continue
        k = int(off.argmax())
        if off[k] > worst:
            worst, where = float(off[k]), (number, face.Surface.TypeId.split("::")[-1], tuple(round(c, 3) for c in P[k]))
        beside = min(BESIDE, max(0.001, 4.0 * off.max()))  # (a sliver is thin, and right)
        spot, wrong = P, np.ones(len(P), bool)
        for _ in range(8):  # (off the seam where two solids of a join touch: 0 as well; a wrong face is wrong every time, a
            # spot 0.00005 mm from the edge of a right one is not)
            P = spot + (draw.random(spot.shape) - 0.5) * 4e-4
            wrong &= (part(P + N * beside) >= 0) | (part(P - N * beside) <= 0)
        if wrong.sum() >= max(3, 0.3 * len(spots)) and off.max() <= OFF and len(P) == len(spots):
            wrong = [k for k in np.flatnonzero(wrong) if not _thin(shape, number, spot[k], N[k], beside)]
            if len(wrong) >= max(3, 0.3 * len(spots)):
                turned.append((number, tuple(round(c, 3) for c in P[wrong[0]])))
    if worst > OFF:
        faults.append(("surface", "face %d (%s) is %.3f mm beside the calculated one, at %s" % (where[0], where[1], worst, where[2])))
    if turned:
        faults.append(("side", "face %d has the part on both sides, or on the wrong one, at %s" % turned[0]))
    # nothing is missing or too much inside
    near = []
    want, may = sums.volume(part, box, 400_000, near=near)
    have = sum(solid.Volume for solid in pieces) if pieces else shape.Volume
    if abs(have - want) > may:
        faults.append(("volume", "%.1f mm3, calculated %.1f (%+.2f %%)" % (have, want, 100.0 * (have - want) / want)))
    missing = _missing(shape, steps, part, np.concatenate(near))
    if missing:
        faults.append(missing)
    low, high = box
    P = low + np.random.default_rng(7).random((POINTS, 3)) * (high - low)
    value = part(P)
    try:
        odd = [
            p for p, g in zip(P, value)
            if abs(g) > 0.05 and any(s.isInside(App.Vector(*p), 1e-4, False) for s in pieces) != (g > 0)
        ]
    except Part.OCCError:
        odd = []
        faults.append(("invalid", "OpenCASCADE cannot say what is inside the solid"))
    odd = [p for p in odd if not (part(p[None])[0] > 0 and recipes.may_be_hollow(steps, p[None])[0])]
    if odd:
        faults.append(("inside", "%d of %d points are on the wrong side, one at %s" % (
            len(odd), POINTS, tuple(round(float(c), 2) for c in odd[0]))))
    if [what for what, _words in faults] == ["pieces"]:
        return []  # (every surface and the volume are right: a sliver came off, as it should)
    order = ["nothing", "volume", "missing", "surface", "inside", "side", "pieces", "open", "invalid"]
    return sorted(faults, key=lambda fault: order.index(fault[0]))
