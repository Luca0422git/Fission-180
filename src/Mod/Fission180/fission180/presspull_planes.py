# SPDX-License-Identifier: LGPL-2.1-or-later
"""Press Pull / Offset Face of flat faces among flat neighbours: the faces' planes moved,
every neighbour extended or trimmed to meet them, as Fusion's Offset Face does.

The general way (presspull_core._move) fuses or cuts a slab per face and then removes the
"steps" the slabs leave with OpenCASCADE's defeaturing. On a polyhedron that went wrong
(report 2026-12-20, issue 2): the 70 faces of a display-stack envelope offset by 0.2 mm came
back with 161 faces, a 0.2 x 0.2 mm step along every convex edge and slivers of 0.0014 mm2;
on a box with a corner cut off, pulling one face next to the cut filled the cut in (the
defeaturing extended the other neighbours over the slanted face). Here instead:

  * every face of the solid, one distance: OpenCASCADE's offset of the whole solid with
    sharp corners (BRepOffsetAPI_MakeOffsetShape, join Intersection): the same faces, moved;
  * flat faces whose neighbours are flat too (straight edges; the rest of the part may be
    anything, and round holes or bosses may stand in the moved face): the planes travel, the
    corners go along, a corner of four faces comes apart, faces with no room left go (_Net);
  * a face turned onto a plane that leans: the same net, its plane turned (turn_plane; Move of
    faces, Replace Face);
  * a face deleted: moved out until its neighbours meet and it is gone (run_out; Delete Face).

None (the general way then) when that does not apply: a curved neighbour that does not stand
square on the face, two faces folding onto each other. FaceGone when nothing is left of the
moved faces before the distance is reached. No GUI; needs FreeCAD's Part module.
"""

import math

import FreeCAD as App

TOL = 1e-7


def press_pull(base, faces, distance):
    """`base` (one solid) with `faces` (faces of it) moved by `distance` mm along their
    outward normals, or None when neither way here applies."""
    if abs(distance) < TOL or len(base.Solids) != 1 or not faces:
        return None
    solid = base.Solids[0]
    index = _indexes(solid, faces)
    if index is None:
        return None
    if len(index) == len(solid.Faces):
        found = solid_offset(solid, distance)
        if found is not None:
            return found
    return move_planes(solid, index, distance)


def _indexes(solid, faces):
    found = set()
    all_faces = solid.Faces
    for face in faces:
        hits = [i for i, f in enumerate(all_faces) if f.isSame(face)]
        if len(hits) != 1:
            return None
        found.add(hits[0])
    return found


def _outward(face):
    """The face's normal on the solid's outside (FreeCAD's normalAt follows the face's
    orientation)."""
    return face.normalAt(*_middle(face))


def _middle(face):
    u0, u1, v0, v1 = face.ParameterRange
    return (u0 + u1) / 2.0, (v0 + v1) / 2.0


def _plausible(base, result, area, distance):
    """A pull adds about the faces' area times the distance, a push takes it away: the
    corners add or take a little more, never the other way round or many times as much."""
    change = result.Volume - base.Volume
    expected = area * distance
    if change * distance <= 0:
        return False
    return abs(change) <= 4.0 * abs(expected) + 1e-6 * max(1.0, abs(base.Volume))


def solid_offset(solid, distance):
    """Every face of `solid` moved by `distance`, sharp corners: the solid's offset."""
    from . import shelling

    try:
        # (through Shell's guard: some parts crash FreeCAD here, shelling._meets_twice)
        out = shelling._kernel_offset(solid, distance, 2)
    except Exception:
        return None
    if out.isNull() or len(out.Solids) != 1:
        return None
    out = out.Solids[0]
    if not out.isValid() or len(out.Faces) != len(solid.Faces):
        return None
    if not _plausible(solid, out, solid.Area, distance):
        return None
    return out


def move_planes(solid, moved, distance):
    """`solid` with the faces numbered in `moved` moved by `distance`, or None. The faces round
    every corner that moves must be flat, the edges that move straight; the rest of the part
    may be anything (a round hole in a moved face, a rounded edge elsewhere: kept as it is).
    Raises FaceGone when the moved faces shrink to nothing on the way."""
    rates = {i: math.copysign(1.0, distance) for i in moved}
    ways = [[rates]]
    if len(moved) > 1:  # (all at once first; a corner that cannot: one face after the other)
        ways.append([{i: rates[i]} for i in sorted(moved)])
    for steps in ways:
        net = _Net(solid)
        try:
            for step in steps:
                net.run(step, abs(distance))
        except _Cannot:
            continue
        except FaceGone:
            if len(steps) > 1:
                continue  # (one after the other: another one may have run over it)
            raise
        out = net.result(distance)
        if out is not None:
            return out
    return None


def turn_plane(solid, face, normal, level):
    """`solid` with its flat face `face` turned (and moved) onto the plane normal . x = level,
    or None when that does not apply (a curved neighbour, a round boss on the face). Raises
    FaceGone when the face shrinks to nothing on the way. Holes standing square in the face
    are plugged, the face turned, the holes opened again."""
    import Part

    index = _indexes(solid, [face])
    if index is None or len(solid.Solids) != 1:
        return None
    index = index.pop()
    try:
        net = _Net(solid.Solids[0])
        net._read(index)
        net._find_straight(index)
        old = net.normal[index]
        origin = face.Vertexes[0].Point
        holes = [loop.wire for loop in net.loops[index] if loop.wire is not None]
        if holes and net.loops[index][0].wire is not None:
            return None
        net.turn(index, normal, level)
        if not holes:
            out = net.solid()
            return out if _no_crossing(out) else None
        ends = [net.at[k] for loop in net.loops[index] if loop.wire is None for k, _e in loop]
        depth = 1.0 + max(abs((p - origin).dot(old)) for p in ends)
        plugs, tools = [], []
        for wire in holes:
            disc = Part.Face(wire)
            plug = disc.extrude(old * -depth)
            if solid.common(plug).Volume > 1e-6 * plug.Volume:
                return None  # a boss, or a hole not so deep
            plugs.append(plug)
            disc.translate(old * -depth)
            tools.append(disc.extrude(old * 2 * depth))
        from . import merge_faces

        whole = merge_faces.refined(solid.fuse(plugs))
        point = _face_middle(face)
        twins = [f for f in whole.Faces if f.Surface.TypeId == "Part::GeomPlane"
                 and _outward(f).dot(old) > 1 - 1e-9 and f.isInside(point, 1e-6, True)]
        if len(whole.Solids) != 1 or len(twins) != 1:
            return None
        if len(twins[0].Wires) != len(face.Wires) - len(holes):
            return None
        turned = turn_plane(whole, twins[0], normal, level)
        if turned is None:
            return None
        out = _holes_kept(solid, face, whole, twins[0], turned, ends, origin, old)
        if out is not None:
            return out
        out = turned.cut(tools)
        if len(out.Solids) != 1 or not out.isValid():
            return None
        return out.Solids[0]
    except _Cannot:
        return None


def stands_alone(solid, face):
    """True if every face next to flat face `face` stands square on it."""
    import Part

    normal = _outward(face)
    for edge in face.Edges:
        for other in solid.ancestorsOfType(edge, Part.Face):
            if not other.isSame(face) and not _stands_square(other, normal):
                return False
    return True


def run_out(solid, face):
    """`solid` with flat face `face` moved out (else in) until its neighbours meet and nothing
    is left of it: what is there once it is deleted. None when they never meet, or only
    further away than the part is big."""
    index = _indexes(solid, [face])
    if index is None or len(solid.Solids) != 1:
        return None
    for way in (1.0, -1.0):
        net = _Net(solid.Solids[0])
        try:
            net.run({i: way for i in index}, 2.0 * solid.BoundBox.DiagonalLength)
        except _Cannot:
            continue
        except FaceGone:
            out = net.result(way)
            if out is not None:
                return out
    return None


def _holes_kept(solid, face, whole, twin, turned, ends, origin, old):
    """The part with its holes pulled out past the leaning plane, and what the plugged part
    loses there cut off it: the holes' walls grow in one piece (_pulled_and_cut in
    replace_face.py says why). None when it cannot be pulled that far."""
    from . import presspull_core as core

    out = max(0.0, max((p - origin).dot(old) for p in ends))
    try:
        if out > TOL:
            out += 0.01 * max(1.0, out)
            solid = core.press_pull(solid, [face], out)
            whole = core.press_pull(whole, [twin], out)
        found = solid.cut(whole.cut(turned))
        if len(found.Solids) == 1 and found.isValid() and _no_crossing(found):
            return found.Solids[0]
    except Exception:
        pass
    return None


def _face_middle(face):
    from . import presspull_core as core

    return core._inner_point(face)


class _Cannot(Exception):
    """This way does not apply (a curved neighbour, faces folding onto each other)."""


class FaceGone(Exception):
    """The moved faces shrink to nothing after `reach` mm: nothing is left to move further.
    `net` is the part at that moment."""

    def __init__(self, reach, net):
        Exception.__init__(self, "gone after %g mm" % reach)  # no-tr
        self.reach = reach
        self.net = net


def _no_crossing(shape):
    """False when faces of `shape` cross each other: a pocket's floor pushed down into a slot
    that runs under it. isValid() does not see that (it looks at each face and its neighbours),
    and the volume was read off the crossing faces: 190 mm3 too little, and "done"."""
    try:
        shape.check(True)
        return True
    except Exception:
        return False


class _Net:
    """The part's flat faces as planes and loops of corners, moved the way Fusion moves them:
    the planes of the moved faces travel, each corner goes where its faces' planes meet, and
    where that changes which faces touch, the net changes with it:

      * a corner of four or more faces comes apart (_split): the bottom corner of two chamfers
        of a box, one of them moved. Before, no corner was found there, the general way took
        over and gave a box with a chamfer filled in (324 mm3 more for a pull of 0.1 mm);
      * an edge shrinks to nothing on the way (_collapse): its corners become one, faces with
        no room left go (a chamfer pulled out until the sharp edge is back, the top of a
        chamfered box pushed down past its chamfers).

    Corners move in straight lines between two such moments, so each is found exactly. A loop
    is [[corner number, the edge from it to the next corner or None for a new straight one]],
    round the outline as seen from outside (holes the other way).

    A moved face may also have loops of another kind, a round hole or a boss with a curved
    outline whose sides stand square on the face (_Loop.wire): they go straight on.

    result() makes the solid from the net; where the moved faces run into another place of the
    part (a pocket's floor into a slot under it) or have such straight loops, the room the
    faces swept is joined to the part or cut from it instead.
"""

    MOMENTS = 500

    def __init__(self, solid):
        self.faces = solid.Faces
        self.normal = {}  # face number -> its normal (outward), read when first needed
        self.loops = {}  # face number -> its loops, the outline first; [] once it is gone
        self.dirty = set()  # the faces to make again
        self.at = [v.Point for v in solid.Vertexes]  # corner number -> where it is now
        self.solid_before = solid
        self.blocked = None  # (_in_the_way)
        self.leans = False  # a face next to a moved one leans, or moves too
        self.swept = []  # [(a moved face's loops: [(corner before, after)] or a prism,
                         #  the faces round it)]
        self.scale = max(1.0, solid.BoundBox.DiagonalLength)
        self.tol = 1e-8 * self.scale
        vertexes = solid.Vertexes
        buckets = {}  # hash -> [corner numbers]: isSame vertexes share a hash
        for k, vertex in enumerate(vertexes):
            buckets.setdefault(vertex.hashCode(), []).append(k)
        self._vertexes, self._buckets = vertexes, buckets
        self.round_corner = {}  # corner number -> the faces it is (or was) a corner of
        for i, face in enumerate(self.faces):
            for vertex in face.Vertexes:
                self.round_corner.setdefault(self._number(vertex), set()).add(i)

    def _number(self, vertex):
        for k in self._buckets.get(vertex.hashCode(), ()):
            if vertex.isSame(self._vertexes[k]):
                return k
        raise _Cannot("corner")

    # -- reading the part --------------------------------------------------------------------
    def _read(self, i):
        """Face i's plane and loops."""
        if i in self.loops:
            return
        face = self.faces[i]
        if face.Surface.TypeId != "Part::GeomPlane":
            raise _Cannot("curved face")  # no-tr
        normal = _outward(face)
        outer = face.OuterWire
        loops = []
        for wire in [outer] + [w for w in face.Wires if not w.isSame(outer)]:
            edges = wire.OrderedEdges
            ends = [[self._number(v) for v in e.Vertexes] for e in edges]
            start = None
            for first in ends[0]:
                k, starts = first, []
                for pair in ends:
                    if k not in pair:
                        break
                    starts.append(k)
                    k = pair[0] if pair[-1] == k else pair[-1]
                if len(starts) == len(ends) and k == first:
                    start = starts
                    break
            if start is None:
                raise _Cannot("loop")
            points = []
            for k, edge in zip(start, edges):
                points.append(self.at[k])
                if not _straight(edge):
                    inner = edge.discretize(12)[1:-1]
                    if (inner[0] - self.at[k]).Length > (inner[-1] - self.at[k]).Length:
                        inner.reverse()
                    points += inner
            loop = _Loop([k, e] for k, e in zip(start, edges))
            if (_winding(points).dot(normal) > 0) != (not loops):
                turned = [e for _k, e in loop][::-1]
                order = [k for k, _e in loop][::-1]  # corner n .. 0
                turned = turned[1:] + turned[:1]
                loop = _Loop([k, e] for k, e in zip(order, turned))
            loops.append(loop)
        self.normal[i] = normal
        self.loops[i] = loops

    def _find_straight(self, i):
        """Mark the loops of moved face i that are not flat all round but whose sides all stand
        square on it (a round hole through it, a round boss on it)."""
        import Part

        normal = self.normal[i]
        wires = [w for w in self.faces[i].Wires]
        for loop in self.loops[i]:
            edges = [e for _k, e in loop]
            if loop.wire is not None or any(e is None for e in edges):
                continue
            if all(_straight(e) for e in edges) and not any(
                self.faces[j].Surface.TypeId != "Part::GeomPlane"
                for k, _e in loop for j in self.round_corner[k]
            ):
                continue  # flat all round
            curved, square = False, True
            for edge in edges:
                others = [f for f in self.solid_before.ancestorsOfType(edge, Part.Face)
                          if not f.isSame(self.faces[i])]
                if len(others) != 1:
                    square = False
                    break
                if others[0].Surface.TypeId != "Part::GeomPlane" or not _straight(edge):
                    curved = True
                square = square and _stands_square(others[0], normal)
            if curved and square:
                loop.wire = next(w for w in wires if any(edges[0].isSame(e) for e in w.Edges))

    def _leaning(self, i, rates):
        """True if a face next to moved face i leans, or moves too."""
        for loop in self.loops[i]:
            if loop.wire is not None:
                continue
            for k, _e in loop:
                for j in self.round_corner[k]:
                    if j == i:
                        continue
                    if j in rates or self.faces[j].Surface.TypeId != "Part::GeomPlane":
                        return True
                    if not _stands_square(self.faces[j], self.normal[i]):
                        return True
        return False

    def _fan(self, k):
        """The faces round corner k in order, as [(face, next corner along the edge shared with
        the following face of the fan, that edge)]."""
        ahead, behind = {}, {}
        for i in self.round_corner[k]:
            self._read(i)
            for loop in self.loops[i]:
                for j, (corner, edge) in enumerate(loop):
                    if corner != k:
                        continue
                    if i in ahead:
                        raise _Cannot("a face meets itself in a corner")  # no-tr
                    ahead[i] = (loop[(j + 1) % len(loop)][0], edge)
                    before = loop[j - 1]
                    if before[0] in behind:
                        raise _Cannot("two edges between the same corners")  # no-tr
                    behind[before[0]] = i
        if len(ahead) < 2:
            raise _Cannot("corner")
        first = i = min(ahead)
        fan = []
        while True:
            to, edge = ahead[i]
            fan.append((i, to, edge))
            i = behind.get(to)
            if i is None or len(fan) > len(ahead):
                raise _Cannot("corner")
            if i == first:
                break
        if len(fan) != len(ahead):
            raise _Cannot("two parts of the solid touch in a corner")  # no-tr
        return fan

    # -- moving ------------------------------------------------------------------------------
    def run(self, rates, length):
        """Move the faces of `rates` (face number -> +1 or -1, mm outward per mm) by `length`."""
        left = length
        for i in rates:
            self._read(i)
            self._find_straight(i)
        self.leans = self.leans or any(self._leaning(i, rates) for i in rates)
        round_sides = any(loop.wire is not None for i in rates for loop in self.loops[i])
        if round_sides and not self.leans:
            raise _Cannot("nothing but straight sides: the slabs do that")  # no-tr
        for _moment in range(self.MOMENTS):
            if not any(self.loops[i] for i in rates):
                raise FaceGone(length - left, self)
            moving = {k for i in rates for loop in self.loops[i] if loop.wire is None
                      for k, _e in loop}
            speeds = {}
            queue = sorted(moving)
            while queue:
                k = queue.pop()
                fan = self._fan(k)
                if len(fan) == 2:
                    self._drop(k, fan)  # a corner half way along a straight edge
                    continue
                speed = self._speed(fan, rates)
                if speed is None:
                    queue += self._split(k, fan, rates)
                    continue
                speeds[k] = speed
            step, edges = left, []
            for a, b, edge in self._edges_of(speeds):
                gap = self.at[b] - self.at[a]
                drift = speeds.get(b, _ZERO) - speeds.get(a, _ZERO)
                if (speeds.get(a, _ZERO).Length > 1e-12 or speeds.get(b, _ZERO).Length > 1e-12):
                    if edge is not None and not _straight(edge):
                        raise _Cannot("curved edge")  # no-tr
                if gap.Length < self.tol:
                    if drift.Length < 1e-9:
                        raise _Cannot("no way apart")  # no-tr
                    continue
                along = gap * (1.0 / gap.Length)
                rate = drift.dot(along)
                if (drift - along * rate).Length > 1e-7 * max(1.0, drift.Length):
                    raise _Cannot("an edge would turn")  # no-tr
                if rate < -1e-12:
                    edges.append((gap.Length / -rate, a, b))
            if edges:
                step = min(step, min(e[0] for e in edges))
            before = {k: self.at[k] for k in speeds}
            beside = {i: set().union(*(self.round_corner[k] for loop in self.loops[i]
                                       for k, _e in loop)) for i in rates}
            for k, speed in speeds.items():
                if speed.Length > 1e-12:
                    self.at[k] = self.at[k] + speed * step
                    self._soil(k)
            for i, rate in rates.items():
                if self.loops[i]:
                    start = self.normal[i] * (rate * (length - left))
                    end = self.normal[i] * (rate * (length - left + step))
                    self.swept.append(([
                        [(before[k], self.at[k]) for k, _e in loop] if loop.wire is None
                        else (loop.wire, start, end) for loop in self.loops[i]], beside[i]))
            left -= step
            gone = [(a, b) for when, a, b in edges
                    if when <= step or (self.at[a] - self.at[b]).Length < self.tol]
            if gone:
                self._collapse(gone)
            if left <= self.tol:
                return
        raise _Cannot("too many changes on the way")  # no-tr

    def turn(self, f, normal, level):
        """Turn (and move) flat face f onto the plane normal . x = level (`normal` outward), its
        neighbours staying in their planes. On the way the plane goes from the old one to the
        new one evenly in its four numbers: each corner then runs along the edge of the faces
        that stay, and two corners meet just when the plane passes the point where those faces
        meet, an equation of the first degree."""
        self._read(f)
        n0 = App.Vector(self.normal[f])
        d0 = n0.dot(self.at[self.loops[f][0][0][0]])
        if n0.dot(normal) < 1e-6:
            raise _Cannot("turned over")  # no-tr
        n_way, d_way = normal - n0, level - d0
        now = 0.0
        for _moment in range(self.MOMENTS):
            if not self.loops[f]:
                raise FaceGone(0.0, self)
            normal_now, level_now = n0 + n_way * now, d0 + d_way * now
            size = normal_now.Length
            self.normal[f] = normal_now * (1.0 / size)
            if now >= 1.0:
                self.dirty.add(f)
                return
            speeds = {}
            queue = sorted({k for loop in self.loops[f] if loop.wire is None for k, _e in loop})
            while queue:
                k = queue.pop()
                fan = self._fan(k)
                if len(fan) == 2:
                    self._drop(k, fan)
                    continue
                for i, _to, _e in fan:
                    if i != f and self.normal[i].cross(self.normal[f]).Length < 1e-7:
                        raise _Cannot("a face level with it")  # no-tr
                rates = {f: (d_way - n_way.dot(self.at[k])) / size}
                speed = self._speed(fan, rates)
                if speed is None:
                    queue += self._split(k, fan, rates)
                    continue
                speeds[k] = speed if speed.Length > 1e-10 * self.scale else _ZERO
            step, meetings = 1.0, []
            for a, b, edge in self._edges_of(speeds):
                va, vb = speeds.get(a, _ZERO), speeds.get(b, _ZERO)
                if (va.Length > 0 or vb.Length > 0) and edge is not None and not _straight(edge):
                    raise _Cannot("curved edge")  # no-tr
                if (self.at[a] - self.at[b]).Length < self.tol:
                    continue
                point = self.at[b] if b not in speeds else self.at[a] if a not in speeds else (
                    _lines_meet(self.at[a], va, self.at[b], vb))
                if point is None:
                    continue
                change = n_way.dot(point) - d_way
                if abs(change) < 1e-12 * self.scale:
                    continue
                when = now - (normal_now.dot(point) - level_now) / change
                if now + 1e-12 < when <= 1.0:
                    meetings.append((when, a, b))
            if meetings:
                step = min(m[0] for m in meetings)
            normal_then, level_then = n0 + n_way * step, d0 + d_way * step
            for k, speed in speeds.items():
                if speed.Length == 0:
                    continue
                slope = normal_then.dot(speed)
                if slope * normal_now.dot(speed) <= 0 or abs(slope) < 1e-9 * speed.Length:
                    raise _Cannot("a corner runs away")  # no-tr
                self.at[k] = self.at[k] + speed * (
                    (level_then - normal_then.dot(self.at[k])) / slope)
                self._soil(k)
            now = step
            gone = [(a, b) for when, a, b in meetings
                    if when <= step or (self.at[a] - self.at[b]).Length < self.tol]
            if gone:
                self._collapse(gone)
        raise _Cannot("too many changes on the way")  # no-tr

    def _soil(self, k):
        """Corner k moved: its faces are made again, its edges are new straight ones."""
        for i in self.round_corner[k]:
            self._read(i)
            self.dirty.add(i)
            for loop in self.loops[i]:
                for j, entry in enumerate(loop):
                    if entry[0] == k:
                        entry[1] = loop[j - 1][1] = None

    def _edges_of(self, corners):
        done = set()
        for k in corners:
            for i in self.round_corner[k]:
                for loop in self.loops[i]:
                    for j, (a, edge) in enumerate(loop):
                        b = loop[(j + 1) % len(loop)][0]
                        if a != b and (a == k or b == k) and (min(a, b), max(a, b)) not in done:
                            done.add((min(a, b), max(a, b)))
                            yield a, b, edge

    def _speed(self, fan, rates):
        """How corner moves per mm: every plane of its fan keeps going through it. None when no
        one point does that (the corner comes apart)."""
        rows = [(self.normal[i], rates.get(i, 0.0)) for i, _to, _e in fan]
        for (i, to, _edge), (j, _to, _e) in zip(fan, fan[1:] + fan[:1]):
            turn = self.normal[i].cross(self.normal[j]).Length
            if turn > 1e-7:
                continue
            if self.normal[i].dot(self.normal[j]) < 0:
                raise _Cannot("two faces fold onto each other")  # no-tr
            if rates.get(i, 0.0) != rates.get(j, 0.0):
                raise _Cannot("part of a split face moves: a step stays there")  # no-tr
            # two parts of one flat face: the line between them stays where it is
            k = self._corner_of(fan)
            line = self.at[to] - self.at[k]
            if line.Length < self.tol:
                raise _Cannot("split face")  # no-tr
            side = line.cross(self.normal[i])
            rows.append((side * (1.0 / side.Length), 0.0))
        return _solve(rows)

    def _corner_of(self, fan):
        here = [set(k for loop in self.loops[i] for k, _e in loop) for i, _to, _e in fan[:3]]
        common = set.intersection(*here)
        nexts = {to for _i, to, _e in fan}
        for k in common:
            if k not in nexts:
                return k
        raise _Cannot("corner")

    def _split(self, k, fan, rates):
        """Corner k of four or more faces whose planes no longer meet in one point: one face, f,
        goes its own way. It either cuts the corner off (new corners on the edges between the
        others, and an edge of f with each of them) or draws back from it (the faces on either
        side of f now meet: one new edge between them, from the old corner to f). Returns the
        corners whose speed is to be found again."""
        if len(fan) < 4:
            raise _Cannot("corner")
        for turn in range(len(fan)):
            f = fan[turn][0]
            rest = fan[turn + 1:] + fan[:turn]
            normals = [self.normal[i] for i, _to, _e in rest]
            base = _solve([(n, rates.get(i, 0.0)) for n, (i, _to, _e) in zip(normals, rest)])
            if base is None:
                continue
            own = rates.get(f, 0.0) - self.normal[f].dot(base)
            if abs(own) < 1e-9:
                continue
            slopes = []
            for _i, to, _e in rest[:-1]:  # the edges between the others
                away = self.at[to] - self.at[k]
                if away.Length < self.tol:
                    break
                slopes.append(self.normal[f].dot(away) / away.Length * own)
            if len(slopes) != len(rest) - 1:
                continue
            if all(x > 1e-9 for x in slopes):
                return self._cut_corner(k, f, rest)
            if all(x < 1e-9 for x in slopes):  # (0: an overhang's underside level with f)
                ridge = normals[0].cross(normals[-1])
                if ridge.Length < 1e-7 or abs(ridge.dot(self.normal[f])) < 1e-9:
                    continue
                return self._draw_back(k, f, rest)
        raise _Cannot("corner")

    def _new_corner(self, k, faces):
        self.at.append(App.Vector(self.at[k]))
        self.round_corner[len(self.at) - 1] = set(faces)
        return len(self.at) - 1

    def _entry(self, i, k):
        for loop in self.loops[i]:
            for j, entry in enumerate(loop):
                if entry[0] == k:
                    return loop, j
        raise _Cannot("corner")

    def _cut_corner(self, k, f, rest):
        new = [self._new_corner(k, (f, a[0], b[0])) for a, b in zip(rest, rest[1:])]
        self._soil(k)
        # (fan order: a face's edge onwards is shared with the face after it, so f's loop comes
        # in from the last of the others and goes out along the first)
        loop, j = self._entry(f, k)
        loop[j:j + 1] = [[c, None] for c in reversed(new)]
        for n, (i, _to, _e) in enumerate(rest):
            loop, j = self._entry(i, k)
            # (in along the edge shared with the face before, out along the one after)
            corners = new[max(0, n - 1):n + 1]
            loop[j:j + 1] = [[c, None] for c in corners]
        self.round_corner[k] = set()
        return new

    def _draw_back(self, k, f, rest):
        first, last = rest[0][0], rest[-1][0]
        q = self._new_corner(k, (f, first, last))
        self._soil(k)
        loop, j = self._entry(f, k)
        loop[j][0] = q
        loop, j = self._entry(first, k)  # in from f: first the new corner, then the old one
        loop.insert(j, [q, None])
        loop, j = self._entry(last, k)  # out to f: the old corner, then the new one
        loop.insert(j + 1, [q, None])
        self.round_corner[k] = {i for i, _to, _e in rest}
        return [q, k]

    def _drop(self, k, fan):
        """A corner between only two faces, half way along their straight edge."""
        for i, _to, _e in fan:
            loop, j = self._entry(i, k)
            before, after = loop[j - 1], loop[(j + 1) % len(loop)]
            if len(loop) < 4 or not all(e is None or _straight(e) for e in (before[1], loop[j][1])):
                raise _Cannot("curved edge")  # no-tr
            line = self.at[after[0]] - self.at[before[0]]
            off = line.cross(self.at[k] - self.at[before[0]]).Length
            if off > 1e-6 * max(1.0, line.Length):
                raise _Cannot("corner")
        self._soil(k)
        for i, _to, _e in fan:
            loop, j = self._entry(i, k)
            del loop[j]
        self.round_corner[k] = set()

    def _collapse(self, pairs):
        """The corners of each pair have met: they are one, and faces left with no room go."""
        name = {}

        def root(k):
            while name.get(k, k) != k:
                k = name[k]
            return k

        for a, b in pairs:
            a, b = root(a), root(b)
            if a != b:
                name[b] = a
        for b in list(name):
            a = root(b)
            if a == b:
                continue
            for i in self.round_corner[a] | self.round_corner[b]:
                self._read(i)
            self._soil(a)
            self._soil(b)
            for i in self.round_corner[b]:
                for loop in self.loops[i]:
                    for entry in loop:
                        if entry[0] == b:
                            entry[0] = a
            self.round_corner[a] = self.round_corner[a] | self.round_corner[b]
            self.round_corner[b] = set()
        for i in set().union(*(self.round_corner[root(a)] for a, _b in pairs)):
            loops = self.loops[i]
            kept = [_tidy(loop) for loop in loops]
            if not kept[0]:
                if any(kept[1:]):
                    raise _Cannot("a face shrank onto its hole")  # no-tr
                kept = []
            before = {k for loop in loops for k, _e in loop}
            self.loops[i] = [loop for loop in kept if loop]
            for k in before - {k for loop in self.loops[i] for k, _e in loop}:
                self.round_corner[k].discard(i)

    # -- the solid ---------------------------------------------------------------------------
    def result(self, distance):
        """The part after the moves, or None."""
        base = self.solid_before
        if not self.leans and self._in_the_way():
            return None  # (all sides square: the slabs do that, and quicker)
        ways = [self._by_room, self._sewn]
        if len(self.swept) > 4 or not self._in_the_way():
            ways.reverse()  # (sewing is quicker than a boolean, when nothing can cross)
        for way in ways:
            try:
                out = way(distance)
            except _Cannot:
                continue
            if (out.Volume - base.Volume) * distance > 0:
                return out
        return None

    def _sewn(self, _distance):
        out = self.solid()
        if self._in_the_way() and not _no_crossing(out):
            raise _Cannot("crossing")
        return out

    def _in_the_way(self):
        """False when it is sure that nothing of the part stands in the room the moved faces
        sweep, or touches it: no face reaches the room's box but the moved face's neighbours,
        and the room lies on one side of their planes. (Checking the whole solid for it took
        1 s on a plate with 100 pockets.)"""
        if self.blocked is None:
            boxes = [f.BoundBox for f in self.faces]
            self.blocked = any(
                self._meets(loops, boxes, beside) for loops, beside in self.swept)
        return self.blocked

    def _meets(self, loops, boxes, beside):
        if any(isinstance(loop, tuple) for loop in loops):
            return True
        points = [p for pair in loops[0] for p in pair]
        room = App.BoundBox()
        for p in points:
            room.add(p)
        near = 1e-6 * self.scale
        inner = App.BoundBox(room)
        inner.enlarge(-near)
        room.enlarge(near)
        for i, (face, box) in enumerate(zip(self.faces, boxes)):
            if not box.intersect(room):
                continue
            surface = face.Surface
            if i not in beside or surface.TypeId != "Part::GeomPlane":
                return True
            if not box.intersect(inner):
                continue
            sides = [surface.Axis.dot(p - surface.Position) for p in points]
            if min(sides) < -near and max(sides) > near:
                return True
        return False

    def _by_room(self, distance):
        """The part with the room the moved faces swept joined to it, or cut from it."""
        try:
            tools = []
            for loops, _beside in self.swept:
                room = _room(loops[0])
                if len(loops) > 1:
                    room = room.cut([_room(hole) for hole in loops[1:]])
                if room.Solids:
                    tools.append(room)
            base = self.solid_before
            out = base.fuse(tools) if distance > 0 else base.cut(tools)
        except _Cannot:
            raise
        except Exception as exc:
            raise _Cannot(str(exc))
        if len(out.Solids) != 1 or not out.isValid():
            raise _Cannot("not a solid")  # no-tr
        return out.Solids[0]

    def solid(self):
        import Part

        if any(loop.wire is not None for loops in self.loops.values() for loop in loops):
            raise _Cannot("round sides")  # no-tr

        made = []
        sides = {}
        for i in self.dirty:
            for loop in self.loops[i]:
                corners = [k for k, _e in loop]
                if len(set(corners)) != len(corners):
                    raise _Cannot("a face touches itself")  # no-tr
                for a, b in zip(corners, corners[1:] + corners[:1]):
                    sides.setdefault((a, b), []).append(i)
        for (a, b), ones in sides.items():
            for i in ones:
                for j in sides.get((b, a), ()):
                    if self.normal[i].dot(self.normal[j]) < -1.0 + 1e-12:
                        raise _Cannot("two faces fold onto each other")  # no-tr
        try:
            for i, face in enumerate(self.faces):
                if i not in self.dirty:
                    made.append(face)  # (nothing of it moves: kept as it is)
                    continue
                if not self.loops[i]:
                    continue  # (no room left for it)
                new_face = Part.Face([self._wire(loop) for loop in self.loops[i]])
                if new_face.Area < 1e-9:
                    raise _Cannot("no area")  # no-tr
                made.append(new_face)
            shell = Part.Shell(made)
            shell.sewShape()
            shells = shell.Shells
            if len(shells) != 1 or not shells[0].isClosed():
                raise _Cannot("not closed")  # no-tr
            out = Part.Solid(shells[0])
            if out.Volume < 0:
                out.reverse()
        except _Cannot:
            raise
        except Exception as exc:
            raise _Cannot(str(exc))
        if len(out.Faces) != len(made) or not out.isValid():
            raise _Cannot("not a solid")  # no-tr
        return out

    def _wire(self, loop):
        import Part

        if all(edge is None for _k, edge in loop):
            points = [self.at[k] for k, _e in loop]
            return Part.makePolygon(points + points[:1])
        edges = []
        for (a, edge), (b, _next) in zip(loop, loop[1:] + loop[:1]):
            edges.append(edge if edge is not None else Part.makeLine(self.at[a], self.at[b]))
        return Part.Wire(edges)


class _Loop(list):
    """One loop of a face (see _Net); `wire`: the wire itself when its sides go straight on."""

    wire = None


_ZERO = App.Vector()


def _stands_square(face, normal):
    """True if `face` goes on straight along `normal`, whatever its outline."""
    surface = face.Surface
    kind = type(surface).__name__
    if kind == "Plane":
        return abs(surface.Axis.dot(normal)) < 1e-9
    if kind == "Cylinder":
        return surface.Axis.cross(normal).Length < 1e-9
    if kind == "SurfaceOfExtrusion":
        return surface.Direction.cross(normal).Length < 1e-9 * surface.Direction.Length
    return False


def _room(loop):
    """What one loop of a moved face sweeps, as a solid: between its corners before and after,
    or straight along (a wire, from, to)."""
    import Part

    if isinstance(loop, tuple):
        wire, start, end = loop
        face = Part.Face(wire)
        face.translate(start)
        return face.extrude(end - start)
    faces = []
    for a, b in zip(loop, loop[1:] + loop[:1]):
        faces.append(_polygon([a[0], b[0], b[1], a[1]]))
    faces.append(_polygon([a for a, _b in loop]))
    faces.append(_polygon([b for _a, b in loop]))
    shell = Part.Shell([f for f in faces if f is not None])
    shell.sewShape()
    if len(shell.Shells) != 1 or not shell.Shells[0].isClosed():
        raise _Cannot("room")
    room = Part.Solid(shell.Shells[0])
    if room.Volume < 0:
        room.reverse()
    if not room.isValid():
        raise _Cannot("room")
    return room


def _polygon(points):
    """The flat face with these corners (the same one twice in a row counts once), or None
    when it has no area."""
    import Part

    corners = []
    for p in points:
        if not corners or (p - corners[-1]).Length > 1e-7:
            corners.append(p)
    while len(corners) > 1 and (corners[0] - corners[-1]).Length < 1e-7:
        corners.pop()
    if len(corners) < 3 or _winding(corners).Length < 1e-9:
        return None
    return Part.Face(Part.makePolygon(corners + corners[:1]))


def _straight(edge):
    return type(edge.Curve).__name__ == "Line"


def _tidy(loop):
    """`loop` without corners that come twice in a row and without spurs (there and back along
    one edge); [] when nothing with an area is left."""
    if loop.wire is not None:
        return loop
    loop = _Loop(loop)
    changed = True
    while changed and loop:
        changed = False
        for j in range(len(loop)):
            size = len(loop)
            if size < 3:
                return []
            if loop[j][0] == loop[(j + 1) % size][0]:
                del loop[j]
                changed = True
                break
            if loop[j - 1][0] == loop[(j + 1) % size][0]:
                for one in sorted((j, (j + 1) % size), reverse=True):
                    del loop[one]
                loop[(j - 1) % len(loop)][1] = None
                changed = True
                break
    return loop if len(loop) >= 3 else []


def _lines_meet(a, u, b, v):
    """Where the lines a + s u and b + t v (in one plane) meet, or None (parallel, or a corner
    that stays)."""
    if u.Length == 0 or v.Length == 0:
        return None
    u, v = u * (1.0 / u.Length), v * (1.0 / v.Length)
    across = u.cross(v)
    if across.Length < 1e-9:
        return None
    s = (b - a).cross(v).dot(across) / across.dot(across)
    return a + u * s


def _solve(rows):
    """The x with n . x = r for every (n, r) of rows, or None (none, or not only one)."""
    pick = []
    for n, r in rows:
        if not pick:
            pick.append((n, r))
        elif len(pick) == 1 and n.cross(pick[0][0]).Length > 1e-6:
            pick.append((n, r))
        elif len(pick) == 2 and abs(n.dot(pick[0][0].cross(pick[1][0]))) > 1e-6:
            pick.append((n, r))
            break
    if len(pick) < 3:
        return None
    (n1, r1), (n2, r2), (n3, r3) = pick
    x = (n2.cross(n3) * r1 + n3.cross(n1) * r2 + n1.cross(n2) * r3) * (1.0 / n1.dot(n2.cross(n3)))
    if any(abs(n.dot(x) - r) > 1e-7 * max(1.0, x.Length) for n, r in rows):
        return None
    return x


def _winding(points):
    """The polygon's normal times twice its area (Newell): which way round it runs."""
    n = App.Vector()
    for a, b in zip(points, points[1:] + points[:1]):
        n += App.Vector(
            (a.y - b.y) * (a.z + b.z), (a.z - b.z) * (a.x + b.x), (a.x - b.x) * (a.y + b.y)
        )
    return n
