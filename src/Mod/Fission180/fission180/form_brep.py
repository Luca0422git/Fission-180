# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: a cage's surface as a solid (closed) or a shell (open) of real B-spline faces.

`shape(cage)` is what Finish Form and the timeline's step call. form_patches works out the patches
and the lines between them; here they become a shape. It is written as the text of a .brep file
(points, lines, faces and where each line runs on its faces) and read by the kernel in one go: the
faces share their edges from the start, so nothing is sewn, projected or guessed, and the gaps are
those of the last digit."""

import numpy as np

from . import form_cage as fc
from . import form_patches as fp
from .i18n import tr

TOLERANCE = 1e-7  # mm, of every edge and corner (the kernel's own smallest)


def _num(values):
    return " ".join(map(repr, np.asarray(values, dtype=float).ravel().tolist()))


def _frame(normal):
    x = np.cross(normal, np.eye(3)[int(np.argmin(np.abs(normal)))])
    x /= np.linalg.norm(x)
    return x, np.cross(normal, x)


class Text:
    """A .brep file in the making (OpenCASCADE's "CASCADE Topology V1")."""

    def __init__(self):
        self.curves2, self.curves, self.surfaces, self.shapes = [], [], [], []

    def add(self, name, rest):
        self.shapes.append((name, rest))
        return len(self.shapes) - 1

    def _ref(self, number, along=True):
        return "%s%d 0" % ("+" if along else "-", len(self.shapes) - number)

    def write(self, root):
        out = ["DBRep_DrawableShape", "", "CASCADE Topology V1, (c) Matra-Datavision", "Locations 0"]  # no-tr
        for title, rows in (("Curve2ds", self.curves2), ("Curves", self.curves)):
            out.append("%s %d" % (title, len(rows)))
            out += rows
        out += ["Polygon3D 0", "PolygonOnTriangulations 0", "Surfaces %d" % len(self.surfaces)]  # no-tr
        out += self.surfaces
        out += ["Triangulations 0", "", "TShapes %d" % len(self.shapes)]
        for name, (head, flags, children) in self.shapes:
            out += [name, head, "", flags]
            out.append(" ".join(self._ref(n, way) for n, way in children) + (" *" if children else "*"))
        out += ["", self._ref(root), ""]
        return "\n".join(out)


def _knots(t, end=4):
    return ["%r %d" % (float(k), end if i in (0, len(t) - 1) else 1) for i, k in enumerate(t)]


class Builder:
    def __init__(self, cage, levels=fp.LEVELS, longest=fp.LONGEST):
        self.surface = fp.Surface(cage, levels)
        self.layout = fp.Layout(self.surface, longest)
        self.text = Text()
        self._vertices, self._edges = {}, []
        self.faces = self._faces()

    def _vertex(self, point):
        if point not in self._vertices:
            head = "%r\n%s\n0 0" % (TOLERANCE, _num(self.surface.spot[point]))
            self._vertices[point] = self.text.add("Ve", (head, "0101101", []))
        return self._vertices[point]

    def _faces(self):
        """The number of each region's face in the text. Edges are written first, so they gather
        where they run on their faces before."""
        s, lay, text = self.surface, self.layout, self.text
        start = s.quads.faces.ravel()
        lines = []
        for chain in lay.chains:
            poles, knots = s.curve(chain)
            lines.append((poles, knots))
            text.curves.append("7 0 0  3 %d %d %s\n%s" % (
                len(poles), len(knots), _num(poles), " ".join(_knots(knots))))  # fmt: skip
        runs = [[] for _ in lay.chains]
        for number, region in enumerate(lay.regions):
            if region[0] == "patch":
                self._patch(region[1], number, runs)
            else:
                self._plane(region, number, runs, lines)
        edges = []
        for number, chain in enumerate(lay.chains):
            length = float(lines[number][1][-1])
            a, b = int(start[chain[0]]), int(start[fp._next(chain[-1])])
            head = [" %r 1 1 0" % TOLERANCE, "1  %d 0 0 %r" % (number + 1, length)]
            head += ["2  %d %d 0 0 %r" % (run, face + 1, length) for run, face in runs[number]]
            if len(runs[number]) == 2 and not s.quads.border[chain[0]]:
                head.append("4 C1 %d 0 %d 0" % tuple(face + 1 for _run, face in runs[number]))
            head.append("0")
            edges.append(text.add("Ed", ("\n".join(head), "0101000",
                                         [(self._vertex(a), True), (self._vertex(b), False)])))  # fmt: skip
        faces = []
        for number, loops in enumerate(lay.loops):
            wires = [(text.add("Wi", ("", "0101100", [(edges[c], way) for c, way in loop])), True)
                     for loop in loops]  # fmt: skip
            faces.append(text.add("Fa", ("0  %r %d 0" % (TOLERANCE, number + 1), "0101000", wires)))
        return faces

    def _patch(self, grid, number, runs):
        patch, text = self.surface.patch(grid), self.text
        rows = "\n".join(_num(row) for row in patch.poles)
        text.surfaces.append("9 0 0 0 0 3 3 %d %d %d %d %s\n\n%s\n\n%s\n" % (
            patch.poles.shape[0], patch.poles.shape[1], len(patch.u), len(patch.v), rows,
            "\n".join(_knots(patch.u)), "\n".join(_knots(patch.v))))  # fmt: skip
        begin, across, up = {}, patch.across, patch.up
        for places, row in zip(([(u, 0.0, 1, 0) for u in across], [(across[-1], v, 0, 1) for v in up],
                                [(u, up[-1], -1, 0) for u in across[::-1]],
                                [(0.0, v, 0, -1) for v in up[::-1]]), self.layout.around(grid)):  # fmt: skip
            for i, side in enumerate(row):
                begin[int(side)] = places[i], places[i + 1]
        for chain, along in self.layout.loops[number][0]:
            sides = self.layout.chains[chain]
            if along:
                u, v, du, dv = begin[sides[0]][0]
            else:  # the chain's beginning is where the side across from its first one ends
                u, v, du, dv = begin[int(self.surface.quads.twin[sides[0]])][1]
                du, dv = -du, -dv
            text.curves2.append("1 %r %r %d %d" % (float(u), float(v), du, dv))
            runs[chain].append((len(text.curves2), number))

    def _plane(self, region, number, runs, lines):
        _kind, _faces, origin, normal = region
        x, y = _frame(normal)
        y = np.cross(normal, x)
        text, loops = self.text, self.layout.loops[number]
        text.surfaces.append("1 %s %s %s %s" % tuple(map(_num, (origin, normal, x, y))))
        size = []
        for loop in loops:
            area = 0.0
            for chain, along in loop:
                poles, knots = lines[chain]
                flat = np.stack([(poles - origin) @ x, (poles - origin) @ y], axis=1)
                text.curves2.append("7 0 0  3 %d %d %s\n%s" % (
                    len(flat), len(knots), _num(flat), " ".join(_knots(knots))))  # fmt: skip
                runs[chain].append((len(text.curves2), number))
                part = (flat[:-1, 0] * flat[1:, 1] - flat[1:, 0] * flat[:-1, 1]).sum()
                area += part if along else -part
            size.append(area)
        order = sorted(range(len(loops)), key=lambda i: -abs(size[i]))  # the outline first
        loops[:] = [loops[i] for i in order]

    def finish(self, solid=True):
        """The whole as text: a solid for each closed piece (solid False: a shell), a shell for each open
        one."""
        lay, text = self.layout, self.text
        parent = list(range(len(lay.regions)))

        def root(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        users = [[] for _ in lay.chains]
        for number, loops in enumerate(lay.loops):
            for loop in loops:
                for chain, _along in loop:
                    users[chain].append(number)
        for both in users:
            for other in both[1:]:
                parent[root(other)] = root(both[0])
        self.order = []
        open_ones = {root(both[0]) for both in users if len(both) < 2}
        groups = {}
        for number in range(len(lay.regions)):
            groups.setdefault(root(number), []).append((self.faces[number], True))
        tops = []
        for key, faces in groups.items():
            self.order += [number for number in range(len(lay.regions)) if root(number) == key]
            closed = solid and key not in open_ones
            shell = text.add("Sh", ("", "0101100" if closed else "0101000", faces))
            tops.append(text.add("So", ("", "0100000", [(shell, True)])) if closed else shell)
        if len(tops) > 1:
            tops = [text.add("Co", ("", "0100000", [(n, True) for n in tops]))]
        return text.write(tops[0])

    def names(self):
        """{name: "Face1"...} after finish(). The kernel counts faces, edges and corners in the order
        it meets them walking through the shape; a name comes from the cage: a face's from the lowest
        of the cage's faces on it, an edge's from the lowest of its lines, a corner's from its point."""
        s, lay = self.surface, self.layout
        start = s.quads.faces.ravel()
        lowest = {}
        for face, region in zip(s.source.tolist(), lay.region_of.tolist()):
            lowest[region] = min(face, lowest.get(region, face))
        out, edges, corners, taken = {}, {}, {}, {}
        for number in self.order:
            name = "cage_f%d" % lowest[number]
            taken[name] = taken.get(name, 0) + 1  # (a face of the cage may lie on several)
            out[name if taken[name] == 1 else "%s_%d" % (name, taken[name])] = "Face%d" % (len(out) + 1)
        for number in self.order:
            for loop in lay.loops[number]:
                for chain, _along in loop:
                    if chain in edges:
                        continue
                    edges[chain] = len(edges) + 1
                    row = lay.chains[chain]
                    ends = [int(start[g]) for g in row] + [int(start[fp._next(row[-1])])]
                    a, b = min(tuple(sorted(e)) for e in zip(ends, ends[1:]))
                    out["cage_e%d_%d" % (a, b)] = "Edge%d" % edges[chain]
                    for end in (ends[0], ends[-1]):
                        if end not in corners:
                            corners[end] = len(corners) + 1
                            out["cage_v%d" % end] = "Vertex%d" % corners[end]
        return out


class Made:
    """shape: the Part shape. names: {a name of its own: "Face3"} for its faces, edges and corners."""

    def __init__(self, shape, names):
        self.shape, self.names = shape, names


def build(cage, levels=fp.LEVELS, solid=True):
    """A Made. solid False: a closed cage gives a shell too (a form that crosses itself). Raises FormError
    with a plain sentence."""
    import Part

    wrong = cage.problems()
    if wrong:
        raise fc.FormError(wrong[0])
    if not cage.faces:
        raise fc.FormError(tr("The form has no faces."))
    builder = Builder(_outward(cage), levels)
    made = Part.Shape()
    made.importBrepFromString(builder.finish(solid))
    if made.isNull():
        raise fc.FormError(tr("The form could not be turned into a body."))
    return Made(made, builder.names())


def shape(cage, levels=fp.LEVELS):
    """The cage's smooth body as a Part shape: a solid when it is closed, a shell when it has a rim,
    a compound of them when the cage has several pieces. Raises FormError with a plain sentence."""
    return build(cage, levels).shape


def _outward(cage):
    """The cage with every closed piece's faces seen from outside (a form pulled right through itself,
    or mirrored, is inside out: a solid must not be)."""
    if cage.rim() and len(cage.bodies()) == 1:
        return cage
    rims = {f for e in cage.rim() for f in cage.edges()[e]}
    turned = set()
    for faces in cage.bodies():
        if rims.intersection(faces):
            continue
        inside = 0.0
        for f in faces:
            p = cage.points[list(cage.faces[f])]
            inside += float(np.cross(p[1:-1] - p[0], p[2:] - p[0]).sum(axis=0) @ p[0])
        if inside < 0:
            turned.update(faces)
    if not turned:
        return cage
    out = cage.copy()
    out.faces = [f[::-1] if i in turned else f for i, f in enumerate(out.faces)]
    return out
