# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: a hollow form that has had holes, pockets or roundings since it was finished (no Qt).

The inside of a wall `t` thick is every place at least `t` from all of the part's faces. A step that only takes
material away leaves of the form's own inside (form_shell) what is not nearer than `t` to one of the new faces:

  a hole, a pocket, a cut      its tool, grown by t all round, is taken out of the inside
  an outside edge rounded r    the edge of the inside under it is rounded r - t, and stays sharp where the wall is
                               as thick as the rounding or thicker: every place of it is far enough away then
  an inside edge rounded r     (the bottom of a hole) the edge over it is rounded r + t

So the steps after the form are done again to the inside, with these sizes (`Plan._cavity`). The outside of the shell is
the part itself, untouched, and nothing is offset that OpenCASCADE cannot. What was made is measured:
`_measure`. A step that adds material, or one whose size cannot be told, is named, with what to do."""

import math

from . import bodies, face_facts, log, near_faces
from . import form_cage as fc
from .i18n import tr

SAME = 1e-6  # mm
ON = 1e-5  # mm: a place lies on a face
EVEN = 0.02  # of the wall (0.02 mm at least): how far it may be from its thickness
SOME = 0.02  # mm: a rounding smaller than this is none
SPOTS = ((0.5, 0.5), (0.3, 0.7), (0.7, 0.3), (0.2, 0.2), (0.8, 0.8))
FIRST = tr("Put the Shell right after the form in the timeline (drag it there), before that step.")


class Cannot(fc.FormError):
    """A step the inside cannot follow: a sentence."""


def owner(solid):
    """(the form step, the steps after it up to the one whose body `solid` is), or None."""
    import FreeCAD as App

    from . import form

    for doc in App.listDocuments().values():
        if not any(form.is_form(o) for o in doc.Objects):
            continue
        for obj in doc.Objects:
            if not hasattr(obj, "BaseFeature") or not _is(getattr(obj, "Shape", None), solid):
                continue
            steps, at = [], obj
            while at is not None and not form.is_form(at) and len(steps) < 200:
                if not bodies.is_suppressed(at):
                    steps.append(at)
                at = getattr(at, "BaseFeature", None)
            if at is not None and form.is_form(at) and steps:
                return at, steps[::-1]
    return None


def _is(shape, solid):
    """The same body: the very one, or one with the same corners and faces (a body's own copy of its step)."""
    if shape is None or shape.isNull() or len(shape.Solids) != 1:
        return False
    one = shape.Solids[0]
    if one.isSame(solid):
        return True
    if (len(one.Faces), len(one.Edges), len(one.Vertexes)) != (
            len(solid.Faces), len(solid.Edges), len(solid.Vertexes)):  # fmt: skip
        return False
    if not all((a.Point - b.Point).Length < SAME for a, b in zip(one.Vertexes, solid.Vertexes)):
        return False
    prints = [[face_facts.print_of(f) for f in s.Faces] for s in (one, solid)]
    if None not in prints[0] and prints[0] == prints[1]:
        return True  # (the same faces to the last number: no need to sum their areas)
    return abs(one.Area - solid.Area) < SAME * max(1.0, solid.Area)


def plan(solid, faces, inside, outside, rounded, own_of):
    """The Plan of a shell of `solid` without `faces`, or None (no form under it; nothing was done to it)."""
    if outside > 0 or inside <= 0:
        return None
    found = owner(solid)
    if found is None:
        return None
    step, after = found
    own = own_of(step.Shape.Solids[0]) if len(step.Shape.Solids) == 1 else None
    if own is None or rounded and own.rounds(inside, 0.0):
        return None
    return Plan(own, step, after, solid, faces, inside, rounded)


class Plan:
    """The same questions as form_shell.Plan answers."""

    def __init__(self, own, step, after, solid, faces, inside, rounded):
        self.own, self.step, self.after = own, step, after
        self.solid, self.faces, self.inside, self.rounded = solid, faces, inside, rounded
        self.fades, self._opening = own.fades, None
        self.stuck = ""  # the step or the face the inside cannot follow, in words

    def folds(self):
        """Why there is no such wall, in words, or ''."""
        from . import form_shell

        try:
            opening = self.opening()[0]
        except Cannot as exc:
            self.stuck = str(exc)
            return ""
        return form_shell.Plan(self.own, None, (), opening, self.inside, 0.0).folds()

    # ---------------------------------------------------------------- what is taken away
    def opening(self):
        """(the cage's faces under the openings, [the form's flat faces they lie on])."""
        if self._opening is None:
            self._opening = self._find_opening()
        return self._opening

    def _find_opening(self):
        import Part

        form, numbers = self.step.Shape.Solids[0], []
        for face in self.faces:
            if type(face.Surface).__name__ != "Plane":
                raise Cannot(tr("Only a flat face of this form can be taken away by Shell."))
            spot = Part.Vertex(_inner_spot(face))
            here = [i for i, f in enumerate(form.Faces) if type(f.Surface).__name__ == "Plane"
                    and f.distToShape(spot)[0] < ON]  # fmt: skip
            if not here:
                raise Cannot(tr("The face to take away was made after the form.") + " " + FIRST)
            numbers.append(here[0])
        kept = [f for f in self.solid.Faces if not any(f.isSame(g) for g in self.faces)]
        for number in set(numbers):
            flat = form.Faces[number]
            if any(type(f.Surface).__name__ == "Plane" and flat.distToShape(Part.Vertex(_inner_spot(f)))[0] < ON
                   for f in kept):  # fmt: skip
                raise Cannot(tr("A step after the form cut the face to take away in pieces: pick all of them."))
        for face in self.faces:
            for edge in face.Edges:
                for other in self.solid.ancestorsOfType(edge, Part.Face):
                    if not other.isSame(face) and _smooth(face, other, edge):
                        raise Cannot(tr("The edge of the face to take away is rounded, and the wall would end in nothing "
                                     "there. Put the Shell before that rounding in the timeline."))  # fmt: skip
        numbers = sorted(set(numbers))
        opening = self.own.opening(numbers)
        if opening is None:
            raise Cannot(tr("Only a flat face with sharp edges can be taken away by Shell on this form."))
        return opening, [form.Faces[i] for i in numbers]

    # ---------------------------------------------------------------- the inside
    def _cavity(self, opening):
        room, under, lying = self.own._skin(self.inside, 1.0, opening, "in")
        before = self.step.Shape.Solids[0]
        for step in self.after:
            now = step.Shape.Solids[0]
            if now.isSame(before):
                continue
            try:
                room = self._follow(room, step, before, now)
            except Cannot:
                raise
            except Exception as exc:
                log("Shell, the inside after %s: %s" % (step.Label, exc))
                raise Cannot(tr("The wall cannot follow {step}.", step=step.Label) + " " + FIRST)
            if room.isNull() or not room.Solids or room.Volume <= 0:
                raise Cannot(tr("With a {thickness} mm wall nothing is left to hollow out.", thickness="%g" % self.inside))
            before = now
        return room

    def _follow(self, room, step, before, now):
        """The inside after one more step."""
        kind = step.TypeId
        if kind == "PartDesign::Fillet" or bodies.kind(step) == "Fillet" and hasattr(step, "Radius"):
            return self._rounded(room, step, before, now)
        if now.Volume > before.Volume * (1 + 1e-9):
            raise Cannot(tr("{step} adds material to the form, and the wall cannot follow it.", step=step.Label) + " " + FIRST)
        for tool in _tools(step, before, now):
            grown = tool.makeOffsetShape(self.inside, 1e-4, False, False, 0, 0 if self.rounded else 2)
            if not grown.Solids or not grown.isValid() or grown.Volume <= tool.Volume:
                raise Cannot(tr("The wall cannot follow {step}.", step=step.Label) + " " + FIRST)
            room = room.cut(grown)
        return room

    def _rounded(self, room, step, before, now):
        import Part

        radius, base = float(step.Radius.Value), step.Base[1]
        names = [n.lstrip("?") for n in base]
        edges = before.Edges if getattr(step, "UseAllEdges", False) else []
        for name in names if not edges else ():
            part = before.getElement(name)
            edges += part.Edges if name.startswith("Face") else [part]
        want = {}
        for edge in edges:
            sides = before.ancestorsOfType(edge, Part.Face)
            if len(sides) != 2 or _smooth(sides[0], sides[1], edge):
                continue  # (a rounding runs on over smooth edges by itself)
            size = radius + self.inside if _hollow(sides[0], sides[1], edge) else radius - self.inside
            if size > SOME:
                want.setdefault(round(size, 9), []).append((edge, sides))
        for size, some in want.items():
            found = [c for c in room.Edges if any(self._over(c, edge, sides) for edge, sides in some)]
            if not found:
                raise Cannot(tr("The wall cannot follow {step}.", step=step.Label) + " " + FIRST)
            room = room.makeFillet(size, found)
        return room

    def _over(self, inner, edge, sides):
        """True when the inside's edge `inner` is where the walls of both faces beside `edge` meet."""
        import Part

        if inner.Length < 1e-6 or inner.Degenerated:
            return False
        near = max(0.02 * self.inside, 0.01)
        first, last = inner.ParameterRange
        for part in (0.5, 0.2, 0.8):
            place = inner.valueAt(first + (last - first) * part)
            if edge.distToShape(Part.Vertex(place))[0] > 6 * self.inside + near:
                return False
            if any(abs(_from_surface(face, place) - self.inside) > near for face in sides):
                return False
        return True

    # ---------------------------------------------------------------- the shell
    def make(self, tags=None):
        """The shell; Cannot (and `stuck` says the same) where a step cannot be followed."""
        if not self.stuck:
            try:
                return self._made()
            except Cannot as exc:
                self.stuck = str(exc)
            except Exception as exc:
                log("Shell of a form with later steps: %s" % exc)
                self.stuck = tr("The walls of this form could not be made.") + " " + FIRST
        raise Cannot(self.stuck)

    def _made(self):
        import Part

        opening, flats = self.opening()
        room = self._cavity(opening)
        kept = [f for f in self.solid.Faces if not any(f.isSame(g) for g in self.faces)]
        lies = [next((k for k, flat in enumerate(flats) if _in_plane(f, flat)), None) for f in room.Faces]
        walls = [f for f, k in zip(room.Faces, lies) if k is None]
        self._measure(walls, kept)
        if not self.faces:
            made = Part.Solid(Part.Compound([self.solid.Shells[0]] + [s.reversed() for s in room.Shells]))
            made.mapSubElement([self.solid, room])
            return made
        rims = []
        for k, flat in enumerate(flats):
            up = flat.normalAt(*flat.Surface.parameter(flat.CenterOfMass))
            wires = [w for f in self.faces if _in_plane(f, flat) for w in f.Wires]
            wires += [w for f, there in zip(room.Faces, lies) if there == k for w in f.Wires]
            for face in Part.makeFace(wires, "Part::FaceMakerBullseye").Faces:
                rims.append(face if face.normalAt(*face.Surface.parameter(face.CenterOfMass)).dot(up) > 0
                            else face.reversed())  # fmt: skip
        inner = [f.reversed() for f in walls]
        made = Part.Solid(Part.Shell(kept + inner + rims))
        if not made.isValid() or not made.Shells[0].isClosed():
            made = self.solid.cut(room)
            if len(made.Solids) != 1:
                raise Cannot(tr("The wall round a hole in the face to take away would stand alone, touching nothing. Put the "
                             "Shell before that hole, or take away no face."))  # fmt: skip
            return made.Solids[0]
        ring = Part.Compound(rims)
        ring.ElementMap = {"rim_%d" % (i + 1): "Face%d" % (i + 1) for i in range(len(rims))}
        made.mapSubElement([self.solid, room, ring])
        return made

    def _measure(self, walls, kept):
        """Is the wall as thick as asked for? At places on each face of the inside: never nearer to the outside,
        and somewhere on it just as far."""
        near = max(EVEN * self.inside, 0.02)
        outside = near_faces.Near(kept, near_faces.padded)
        for face in walls:
            far = []
            u0, u1, v0, v1 = face.ParameterRange
            for a, b in SPOTS:
                uv = u0 + (u1 - u0) * a, v0 + (v1 - v0) * b
                if face.isPartOfDomain(*uv):
                    far.append(outside.distance(face.valueAt(*uv)))
            if not far:
                far = [outside.distance(_inner_spot(face))]
            if min(far) < self.inside - near or min(far) > self.inside + near and face.Area > self.inside**2:
                raise Cannot(tr("The wall would not be even here ({thickness} mm in one place).", thickness="%.3g" % min(far)) + " " + FIRST)


# -------------------------------------------------------------------- faces and edges
def _tools(step, before, now):
    """What the step takes away, as solids: its own tool (a hole's cylinder), or the very pieces (a pattern)."""
    import Part

    tool = getattr(step, "AddSubShape", None)
    if tool is not None and not tool.isNull() and tool.Solids:
        tool = tool.copy()
        tool.Placement = step.Placement.multiply(tool.Placement)
        skin = Part.Compound(tool.Faces)
        old = Part.Compound(before.Faces)
        for face in now.Faces:  # (it is the tool only when every new face lies on it)
            spot = Part.Vertex(_inner_spot(face))
            if old.distToShape(spot)[0] > 1e-4 and skin.distToShape(spot)[0] > 1e-3:
                break
        else:
            return tool.Solids
    piece = before.cut(now)
    if not piece.Solids:
        raise Cannot(tr("The wall cannot follow {step}.", step=step.Label) + " " + FIRST)
    return piece.Solids


def _inner_spot(face):
    """A place inside the face, away from its edges."""
    u0, u1, v0, v1 = face.ParameterRange
    for n in (2, 3, 5, 8, 13, 21, 34):
        for a in range(1, n):
            for b in range(1, n):
                uv = u0 + (u1 - u0) * a / n, v0 + (v1 - v0) * b / n
                if face.isPartOfDomain(*uv):
                    return face.valueAt(*uv)
    edge = face.Edges[0]
    return edge.valueAt(sum(edge.ParameterRange) / 2)


def _in_plane(face, flat):
    """A flat face in the plane of `flat`, and over it."""
    import Part

    if type(face.Surface).__name__ != "Plane":
        return False
    return flat.distToShape(Part.Vertex(_inner_spot(face)))[0] < ON


def _from_surface(face, place):
    surface = face.Surface
    return (surface.value(*surface.parameter(place)) - place).Length


def _normals(one, two, edge):
    place = edge.valueAt(sum(edge.ParameterRange) / 2)
    return place, [f.normalAt(*f.Surface.parameter(place)) for f in (one, two)]


def _smooth(one, two, edge):
    if edge.Degenerated or edge.Length < 1e-7:
        return False
    _place, (a, b) = _normals(one, two, edge)
    return a.dot(b) > math.cos(math.radians(0.5))


def _hollow(one, two, edge):
    """True when the material wraps round the edge (an inside corner)."""
    from . import shelling

    place = edge.valueAt(sum(edge.ParameterRange) / 2)
    mine = next(e for e in one.Edges if e.isSame(edge))
    return shelling._concave(None, one, two, place, mine)
