# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: one visit to the workspace, as plain data (no Qt, no FreeCAD): its form bodies, all in one
cage, their names and which are shown, and how they are told apart after a tool changed the cage.

A body is one connected piece of the cage. Tools know nothing of names, so after each tool the
pieces are compared with the ones before: the piece that kept most of a body's points is that body."""

import json

from . import form_cage as fc
from . import form_tools as ft
from .i18n import tr

FORMAT = 1


class Body:
    """name: as the browser shows it. step: the name of the document's step it was opened from ("":
    made in this visit). faces: its face numbers in the visit's cage."""

    def __init__(self, name, step="", shown=True, faces=()):
        self.name, self.step, self.shown, self.faces = name, step, shown, list(faces)


def _key(point):
    return tuple(round(float(x), 6) + 0.0 for x in point)


class Visit:
    def __init__(self, cage=None, bodies=()):
        self.cage = cage if cage is not None else fc.Cage([], [])
        self.bodies = list(bodies)

    @classmethod
    def of(cls, parts):
        """parts: [(name, step, cage)] : the bodies a finished form is opened with again."""
        bodies, start = [], 0
        for name, step, cage in parts:
            bodies.append(Body(name, step, True, range(start, start + len(cage.faces))))
            start += len(cage.faces)
        return cls(ft.join(*[c for _n, _s, c in parts]) if parts else None, bodies)

    def with_cage(self, cage, name="Body"):
        """The visit after a tool returned `cage`. New bodies are named like the design's (name:
        their first word, or a function that gives the next name)."""
        pieces = cage.bodies()
        if cage.faces == self.cage.faces:  # (a drag: the same faces, only places)
            return Visit(cage, [Body(b.name, b.step, b.shown, b.faces) for b in self.bodies])
        homes = {}
        for number, body in enumerate(self.bodies):
            for f in body.faces:
                for p in self.cage.faces[f]:
                    homes.setdefault(_key(self.cage.points[p]), set()).add(number)
        votes = []
        for at, piece in enumerate(pieces):
            seen = {}
            for p in {p for f in piece for p in cage.faces[f]}:
                for number in homes.get(_key(cage.points[p]), ()):
                    seen[number] = seen.get(number, 0) + 1
            votes += [(-n, number, at) for number, n in seen.items()]
        if not votes and len(pieces) == len(self.bodies):  # (every point moved: by their order)
            votes = [(0, i, i) for i in range(len(pieces))]
        owner, used = {}, set()
        for _n, number, at in sorted(votes):
            if at not in owner and number not in used:
                owner[at] = number
                used.add(number)
        kept = {owner[at]: at for at in owner}
        out = []
        for number, body in enumerate(self.bodies):
            if number in kept:
                out.append(Body(body.name, body.step, body.shown, pieces[kept[number]]))
        taken = {b.name for b in self.bodies}
        for at, piece in enumerate(pieces):
            if at not in owner:
                fresh = name(taken) if callable(name) else _next(name, taken)
                taken.add(fresh)
                out.append(Body(fresh, "", True, piece))
        return Visit(cage, out)

    def body_of_face(self, face):
        for body in self.bodies:
            if face in body.faces:
                return body
        return None

    def hidden_faces(self):
        return {f for b in self.bodies if not b.shown for f in b.faces}

    def parts(self):
        """[(Body, its cage)] : what Finish Form writes into the document."""
        return [(b, ft.part(self.cage, b.faces)[0]) for b in self.bodies]

    def to_text(self):
        return json.dumps(
            {"format": FORMAT, "cage": json.loads(self.cage.to_text()),
             "bodies": [[b.name, b.step, b.shown, _runs(b.faces)] for b in self.bodies]},
            separators=(",", ":"))  # fmt: skip

    @classmethod
    def from_text(cls, text):
        try:
            data = json.loads(text)
            newer = int(data.get("format", 0)) > FORMAT
            if not newer:
                cage = fc.Cage.from_text(json.dumps(data["cage"]))
                return cls(cage, [Body(n, s, bool(v), _unrun(f)) for n, s, v, f in data["bodies"]])
        except fc.FormError:
            raise
        except Exception as err:
            raise fc.FormError(tr("The form's data cannot be read: {error}", error=str(err))) from err
        raise fc.FormError(tr("This form was made with a newer Fission 180. Update Fission 180 to edit it."))


def _next(word, taken):
    n = 1
    while "%s%d" % (word, n) in taken:
        n += 1
    return "%s%d" % (word, n)


def _runs(numbers):
    """[3, 4, 5, 9] as [[3, 3], [9, 1]]: first and how many."""
    out = []
    for n in sorted(numbers):
        if out and out[-1][0] + out[-1][1] == n:
            out[-1][1] += 1
        else:
            out.append([n, 1])
    return out


def _unrun(runs):
    return [i for first, many in runs for i in range(first, first + many)]
