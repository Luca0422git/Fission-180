# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: a finished form made hollow from its cage, where OpenCASCADE's offset gives up (form_inner has the
sum; no Qt).

`of(shape)` finds the form step whose body `shape` is, exactly as it was finished: the first step after it is
the one that gains, and any other shape goes the old way (shelling). `Own.walls` gives the whole shell: the
form's own faces, a second form 1.5 mm (say) under them, and where a flat face is taken away the ring between
the two in its plane. Nothing is cut, so nothing can be left out."""

import time

import numpy as np

from . import form_brep, form_inner, warn
from . import form_patches as fp
from . import form_subdiv as fs
from .i18n import tjoin, tr

SAME = 1e-6  # mm: a corner of the form and one of the shape are the same
FLAT = 0.02  # the sine of the angle over a crease that folds nothing
TRIES = 7  # how often the search for the thickest wall halves
SEARCH = 6  # seconds after which it tries no other


class Own:
    """A closed form's cage with the faces of its body: regions[number] lies under Face<number + 1>."""

    def __init__(self, cage):
        self.cage = form_brep._outward(cage)
        builder = form_brep.Builder(self.cage)
        builder.finish()
        self.layout = builder.layout
        self.source = np.asarray(builder.surface.source)
        self.regions = builder.order
        named = {old: new for new, old in builder.names().items() if old.startswith("Vertex")}
        self.corners = [builder.surface.spot[int(named["Vertex%d" % (i + 1)][6:])] for i in range(len(named))]
        self.inner = form_inner.Walls(self.cage)
        self.fades = _fades(self.cage)

    def is_body(self, solid):
        """True when `solid` is this form's body and nothing else."""
        spots = [tuple(v.Point) for v in solid.Vertexes]
        return (len(solid.Faces) == len(self.regions) and len(spots) == len(self.corners)
                and (not spots or np.abs(np.array(spots) - self.corners).max() < SAME))  # fmt: skip

    # ---------------------------------------------------------------- what is taken away
    def opening(self, numbers):
        """The cage's faces under the body's faces `numbers` (0: Face1), or None where one is not flat with a
        crease all round: there the inside would not know how to end."""
        out = set()
        quads, layout = self.layout.s.quads, self.layout
        for number in numbers:
            at = self.regions[number]
            region = layout.regions[at]
            if region[0] != "plane":
                return None
            sides = [side for loop in layout.loops[at] for chain, _along in loop
                     for side in layout.chains[chain]]
            if not all(quads.border[side] for side in sides):
                return None
            faces = set(self.source[region[1]].tolist())
            if (np.isin(self.source, list(faces)) != np.isin(np.arange(len(self.source)), region[1])).any():
                return None
            if out and np.isin(self.source[quads.twin[sides] // 4], list(out)).any():
                return None  # (two that meet at an edge: the wall between them ends in a point)
            out |= faces
        return out

    def rounds(self, inside, outside):
        """True when a wall with round corners differs from a sharp one: it goes in past an inside corner of
        the form, or out past an outside one."""
        one = self.inner.outside(0)
        net = fs.Net.of(one.base)
        side = np.nonzero(net.border & (net.twin >= 0))[0]
        across = net.next[net.twin[side]]  # (the same corner in the face across)
        along = one.spot[net.start[net.next[side]]] - one.spot[net.start[side]]
        turn = np.einsum("ij,ij->i", np.cross(one.normal[side], one.normal[across]), along)
        turn /= np.maximum(np.linalg.norm(along, axis=1), 1e-300)
        return bool(inside > 0 and (turn < -FLAT).any() or outside > 0 and (turn > FLAT).any())

    # ---------------------------------------------------------------- the walls
    def walls(self, solid, numbers, opening, inside, outside, tags=None):
        """The shell as a Part solid: `solid` is the form's body, `numbers` its faces that are taken away (0:
        Face1), `opening` what opening() says of them. Raises form_inner.Folded with a plain sentence."""
        import Part

        far = self._skin(outside, -1.0, opening, "out") if outside > 0 else (solid, None, list(numbers))
        near = self._skin(inside, 1.0, opening, "in") if inside > 0 else (solid, None, list(numbers))
        far, near = [_tagged(one, tag) for one, tag in zip((far, near), tags or (None, None))]
        outer = [f for i, f in enumerate(far[0].Faces) if i not in far[2]]
        inner = [f.reversed() for i, f in enumerate(near[0].Faces) if i not in near[2]]
        if not numbers:
            made = Part.Solid(Part.Compound([far[0].Shells[0], near[0].Shells[0].reversed()]))
            made.mapSubElement([far[0], near[0]])
            return made
        rims = []
        for number in numbers:
            region = self.layout.regions[self.regions[number]]
            wires = far[0].Faces[self._same(far, number)].Wires + near[0].Faces[self._same(near, number)].Wires
            flat = Part.makeFace(wires, "Part::FaceMakerBullseye")
            for face in flat.Faces:
                up = face.normalAt(*face.Surface.parameter(face.CenterOfMass))
                rims.append(face if up.dot(_vector(region[3])) > 0 else face.reversed())
        made = Part.Solid(Part.Shell(outer + inner + rims))
        ring = Part.Compound(rims)
        ring.ElementMap = {"rim_%d" % (i + 1): "Face%d" % (i + 1) for i in range(len(rims))}
        made.mapSubElement([far[0], near[0], ring])
        return made

    def _same(self, skin, number):
        """The number of the skin's face in the plane of the form's flat face `number`."""
        if skin[1] is None:
            return number
        one = self.source[self.layout.regions[self.regions[number]][1]]
        return next(i for i in skin[2] if np.isin(skin[1][i], one).any())

    def _skin(self, depth, side, opening, name):
        """(the form's body `depth` in (side 1) or out (-1), the form's faces under each of its faces, the
        numbers of those that lie in an opening)."""
        import Part

        cage, source = self.inner.inside(side * depth, opening)
        # (as long as the form's own patches, however fine its inside is)
        builder = form_brep.Builder(cage, longest=fp.LONGEST * self.inner.halved(len(cage.faces)))
        made = Part.Shape()
        made.importBrepFromString(builder.finish())
        if made.isNull() or len(made.Solids) != 1:
            raise form_inner.Folded(tr("No smooth inside was found for this form."))
        layout = builder.layout
        under = [set() for _ in layout.regions]
        for face, region in zip(np.asarray(builder.surface.source).tolist(), layout.region_of.tolist()):
            under[region].add(int(source[face]))
        under = [sorted(under[number]) for number in builder.order]
        names, taken = {}, {}
        for new, old in builder.names().items():
            if old.startswith("Face"):  # (after the form's own face: a finer inside keeps its names)
                new = "f%d" % under[int(old[4:]) - 1][0]
                taken[new] = taken.get(new, 0) + 1
                new += "" if taken[new] == 1 else "_%d" % taken[new]
            names["%s_%s" % (name, new.replace("cage_", ""))] = old
        made = made.Solids[0]
        made.ElementMap = names
        return made, under, [i for i, faces in enumerate(under) if opening.issuperset(faces)]


def _tagged(skin, tag):
    from . import shelling

    if tag and skin[1] is not None:
        shelling._tagged((skin[0],), (tag,))
    return skin


def _vector(values):
    import FreeCAD as App

    return App.Vector(*map(float, values))


def _fades(cage):
    """True when a crease ends in the middle of the surface: OpenCASCADE's offset never gets by there."""
    ends = {}
    for a, b in cage.creases:
        for point in (a, b):
            ends[point] = ends.get(point, 0) + 1
    corners = set(cage.corners)
    return any(many == 1 and point not in corners for point, many in ends.items())


class Plan:
    """One shell of one form: the faces taken away and the walls."""

    def __init__(self, own, solid, numbers, opening, inside, outside):
        self.own, self.solid, self.numbers, self.opening = own, solid, numbers, opening
        self.inside, self.outside, self.fades = inside, outside, own.fades

    def folds(self):
        """Why there is no such wall and what is the thickest, in words, or ''."""
        for what, depth in (("inside", self.inside), ("outside", -self.outside)):
            if depth:
                try:
                    self.own.inner.inside(depth, self.opening)
                except form_inner.Folded as exc:
                    most = self._most(what, depth)
                    thick = "%g" % abs(depth)
                    return tjoin(" ", [
                        tr("A {thickness} mm inside wall does not go here.", thickness=thick) if what == "inside" else
                        tr("A {thickness} mm outside wall does not go here.", thickness=thick),
                        str(exc),
                        tr("The thickest that goes is about {most} mm.", most="%g" % most) if most else
                        tr("Try a much thinner one, or smooth the form where it bends most (Edit Form)."),
                    ])  # fmt: skip
        return ""

    def uneven(self):
        """What a person should know about walls that are not everywhere as thick as asked for, or ''."""
        for depth in (self.inside, -self.outside):
            found = self.own.inner.uneven(depth, self.opening) if depth else None
            if found:
                return tr(
                    "The wall is not quite even: {thinnest} to {thickest} mm thick in a few places, "
                    "{thickness} mm everywhere else.",
                    thinnest="%.2f" % found[0], thickest="%.2f" % found[1], thickness="%g" % abs(depth),
                )  # fmt: skip
        return ""

    def _most(self, what, depth):
        low, high = 0.0, depth
        for _ in range(TRIES):
            middle = (low + high) / 2.0
            if self.own.inner.goes(middle, self.opening):
                low = middle
            else:
                high = middle
        begin = time.perf_counter()
        for share in (0.95, 0.8, 0.6, 0.4, 0.2, 0.1):
            if time.perf_counter() - begin > SEARCH:
                break
            size = float("%.2g" % (share * abs(low)))
            try:
                if size:
                    self.own.inner.inside(size if depth > 0 else -size, self.opening)
                    return size
            except form_inner.Folded:
                pass
        return 0.0

    def make(self, tags=None):
        return self.own.walls(self.solid, self.numbers, self.opening, self.inside, self.outside, tags)


def folds_over(shape):
    """Does a moved face of a shell OpenCASCADE made fold over itself: is the form bent more tightly there than
    the wall is thick? Neither isValid nor the check for booleans looks inside one face: a knob 1.5 mm thick
    whose top bends at 0.98 mm passed both, and its 3MF file had 19,724 triangles through each other."""
    for face in shape.Faces:
        moved = face.Surface
        if moved.TypeId != "Part::GeomOffsetSurface" or moved.BasisSurface.TypeId != "Part::GeomBSplineSurface":
            continue
        own, off = moved.BasisSurface, moved.OffsetValue
        u0, u1, v0, v1 = face.ParameterRange
        across, along = _spots(own.getUKnots(), u0, u1), _spots(own.getVKnots(), v0, v1)
        for u in across:
            for v in along:
                try:
                    bend = max(off * own.curvature(u, v, "Max"), off * own.curvature(u, v, "Min"))
                except Exception:  # (no curvature at a star's own point)
                    continue
                if bend > 1.0 and face.isPartOfDomain(u, v):
                    return True
    return False


def _spots(knots, first, last):
    """Where a spline bends most: just inside both ends of each of its spans, and half way."""
    ends = [first, *(k for k in knots if first < k < last), last]
    return [a + (b - a) * share for a, b in zip(ends, ends[1:]) for share in (0.02, 0.5, 0.98)]


def plan(solid, faces, inside, outside, rounded):
    """The Plan of a shell of `solid` without `faces`, or None: no form, or not this way (a curved face taken
    away, or round corners asked for where they differ from sharp ones)."""
    own = of(solid)
    if own is None:
        try:  # (a form with holes and roundings since)
            from . import form_shell_after

            return form_shell_after.plan(solid, faces, inside, outside, rounded, of)
        except Exception as exc:
            warn("the walls of the form under this part cannot be made: %s" % exc)
            return None
    try:
        numbers = [i for i, f in enumerate(solid.Faces) if any(f.isSame(gone) for gone in faces)]
        opening = own.opening(numbers) if len(numbers) == len(faces) else None
        if opening is None or rounded and own.rounds(inside, outside):
            return None
        return Plan(own, solid, numbers, opening, inside, outside)
    except Exception as exc:
        warn("the form's own walls cannot be made: %s" % exc)
        return None


# ------------------------------------------------------------------------------- which form is it
_KNOWN = []  # [(the shape, its Own or None, how many forms the open designs had)], newest first


def of(solid):
    """The Own of the form step whose body `solid` is, or None."""
    try:
        import FreeCAD as App

        from . import form

        steps = [o for doc in App.listDocuments().values() for o in doc.Objects if form.is_form(o)]
        if not steps:
            return None
        for known in _KNOWN:
            if known[0].isSame(solid) and (known[1] is not None or known[2] == len(steps)):
                return known[1]
        found = _found(solid, steps)
        _KNOWN.insert(0, (solid, found, len(steps)))
        del _KNOWN[4:]
        return found
    except Exception as exc:
        warn("not known whether this part is a form: %s" % exc)
        return None


def _found(solid, steps):
    from . import form

    if len(solid.Shells) != 1:
        return None
    count = (len(solid.Faces), len(solid.Edges), len(solid.Vertexes))
    first = solid.Vertexes[0].Point if solid.Vertexes else None
    for step in steps:
        shape = step.Shape
        if (len(shape.Faces), len(shape.Edges), len(shape.Vertexes)) != count or len(shape.Solids) != 1:
            continue
        if first is not None and min((v.Point - first).Length for v in shape.Vertexes) > SAME:
            continue
        cage = form.cage_of(step)
        if not cage.is_closed() or len(cage.bodies()) != 1:
            continue
        own = Own(cage)
        if own.is_body(solid):
            return own
    return None
