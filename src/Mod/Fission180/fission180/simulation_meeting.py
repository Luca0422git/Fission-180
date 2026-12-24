# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which faces of the bodies can come to touch each other while a study moves and bends them: what the
nonlinear static study (simulation_nonlinear) and the event studies (simulation_motion) share."""

import math

from . import simulation_io as sio
from . import simulation_motion_core as motion
from . import simulation_studies as studies

WENT_PAST = (
    "%s and %s bent farther than Fission 180 looked for faces that could meet: look whether they pass through "
    "each other in the results."
)
ROOM = 0.1  # of the other body's size: how far past its way faces are still looked at


def smooth_faces(mesh, start, skin, least=0.94):
    """(on, round): the element faces of `skin` ([(volume, CalculiX face number)]) that go on from those
    of `start` without an edge (the next one is turned by less than about 20 degrees, `least`: its
    cosine), and the first row of those beyond an edge that turns away (a wall that stands up is not)."""
    corners, normals, by_edge = {}, {}, {}
    for row in set(skin) | set(start):
        nodes = mesh.volumes[row[0]]
        a, b, c = corners[row] = tuple(nodes[k] for k in sio.CCX_TET_FACES[row[1] - 1])
        p = [mesh.nodes[n] for n in (a, b, c)]
        normal = sio._cross(sio._sub(p[1], p[0]), sio._sub(p[2], p[0]))
        length = math.sqrt(sio._dot(normal, normal)) or 1.0
        inside = mesh.nodes[next(n for n in nodes[:4] if n not in (a, b, c))]
        if sio._dot(normal, sio._sub(inside, p[0])) > 0:
            length = -length  # (out of the body)
        normals[row] = tuple(q / length for q in normal)
        for edge in ((a, b), (b, c), (c, a)):
            by_edge.setdefault(frozenset(edge), []).append(row)
    found, todo, beyond = set(start), list(start), set()
    while todo:
        row = todo.pop()
        a, b, c = corners[row]
        for edge in ((a, b), (b, c), (c, a)):
            for other in by_edge[frozenset(edge)]:
                if other in found:
                    continue
                if sio._dot(normals[row], normals[other]) >= least:
                    found.add(other)
                    todo.append(other)
                    continue
                top = next(n for n in corners[other] if n not in edge)
                if sio._dot(normals[row], sio._sub(mesh.nodes[top], mesh.nodes[a])) < 0:
                    beyond.add(other)
    return sorted(found), sorted(beyond - found)


class Meeting:
    """What simulation_nonlinear.Steps knows about faces that can meet."""

    rigid = frozenset()  # the names of the bodies that do not bend

    def _fresh_meeting(self):
        self.whole = {}  # rigid body name -> its driven directions (simulation_motion._drive)
        self.nodes_by_body = {}
        self.values = {}  # (node, direction 0..2) -> how far it is moved
        self.reach = None  # _reach
        self.looked = []  # [((body name, its ways), the same of the other, mm looked at beyond them)]
        self.meet = []  # [(element faces of one side, of the other)]: those looked at

    def _sort_nodes(self, mesh, model):
        self.nodes_by_body = {}
        for index, body in enumerate(self.job._owners, 1):
            nodes = self.nodes_by_body.setdefault(body.Name, set())
            nodes.update(mesh.nodes_of(model, "Solid%d" % index))

    def _look(self, cards):
        """Once what holds and moves the bodies is known."""
        self.values = {(n, d): v for n, row in cards["spc"].items() for d, v in row.items()}
        self.reach = self._reach()

    def _outer(self):
        """{body name: [(volume, face number)] of its skin}: the faces it shares with no other body."""
        job, plain = self.job, self.job._plain
        groups, own = plain.groups.get("Face") or {}, {}
        for index, solids in studies._sim()._face_solids(job._model_shape).items():
            if len(solids) == 1 and index in groups:
                own.setdefault(job._owners[solids[0] - 1].Name, []).extend(groups[index][0])
        return {name: sio.element_faces(plain, elements) for name, elements in own.items()}

    def _bodies_of(self, item):
        """The bodies an item is on."""
        found = {}
        for sub in self.job._subs[item.Name]:
            for index in self._solids_of(sub):
                body = self.job._owners[index - 1]
                found[body.Name] = body
        return found

    def _solids_of(self, sub):
        if sub.startswith("Solid"):
            return [int(sub[5:])]
        model = self.job._model_shape
        element = model.getElement(sub)
        kind = element.ShapeType + ("es" if element.ShapeType == "Vertex" else "s")
        return [
            k
            for k, solid in enumerate(model.Solids, 1)
            if any(element.isSame(e) for e in getattr(solid, kind))
        ]

    def _ways(self, name):
        """[(least, most) per axis] a body goes when its way is given in all three directions (a held
        face's body too), None when it can go anywhere. name: a body's, or a tuple of them."""
        if isinstance(name, tuple):
            every = [self._ways(n) for n in name]
            if None in every:
                return None
            return [(min(w[k][0] for w in every), max(w[k][1] for w in every)) for k in range(3)]
        row = self.whole.get(name)
        if name in self.rigid:
            if not row or not all(k in row for k in range(3)) or any(row.get(k, ("", 0))[1] for k in (3, 4, 5)):
                return None
            out = []
            for k in range(3):
                label, value = row[k]
                shares = [value * m for _t, m in self.curve_of(label)[1]] if value else [0.0]
                out.append((min(shares + [0.0]), max(shares + [0.0])))
            return out
        ways = [None, None, None]
        nodes = self.nodes_by_body.get(name) or ()
        for node in set(nodes) & set(self.held):
            for label, direction in self.held[node]:
                for k in range(3):
                    if abs(direction[k]) > 0.999:
                        value = self.values.get((node, k), 0.0)
                        shares = [value * m for _t, m in self.curve_of(label)[1]] if value else [0.0]
                        low, high = ways[k] or (0.0, 0.0)
                        ways[k] = (min(shares + [low]), max(shares + [high]))
        return ways if all(ways) else None

    def _face_boxes(self, faces):
        """(numpy array of the element faces' boxes, their size): what can come near is told by them."""
        import numpy as np

        plain = self.job._plain
        corners = np.array(
            [
                [plain.nodes[plain.volumes[v][k]] for k in sio.CCX_TET_FACES[number - 1]]
                for v, number in faces
            ]
        )
        area = np.linalg.norm(
            np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1
        )
        box = np.concatenate([corners.min(axis=1), corners.max(axis=1)], axis=1)
        return box, float(np.sqrt(np.median(area)))

    def _near(self, a, b, outer, boxes):
        """The element faces of two bodies that can come near each other: all of them when one of the
        two can go or bend anywhere."""
        ways = self._ways(a), self._ways(b)
        bends = a not in self.rigid or b not in self.rigid  # (names of several: they bend)
        if None in ways or (bends and self.reach is None):
            return outer[a], outer[b]
        # (how b moves as a sees it; the room is for what bends out of its way)
        seen = [(ways[1][k][0] - ways[0][k][1], ways[1][k][1] - ways[0][k][0]) for k in range(3)]
        back = [(-high, -low) for low, high in seen]
        out, rooms = [], []
        for mine, other, moves in ((a, b, seen), (b, a, back)):
            box = boxes[other]
            whole = tuple(box[:, :3].min(axis=0)) + tuple(box[:, 3:].max(axis=0))
            size = max(whole[k + 3] - whole[k] for k in range(3))
            rooms.append(ROOM * size + (self.reach if bends else 0.0))
            grown = motion.swept(whole, moves, rooms[-1])
            mine_box = boxes[mine]
            keep = (mine_box[:, :3] <= grown[3:]).all(axis=1) & (mine_box[:, 3:] >= grown[:3]).all(axis=1)
            out.append([f for f, k in zip(outer[mine], keep) if k])
        self.looked.append(((a, ways[0]), (b, ways[1]), min(rooms)))
        return out

    def _around(self, touching, skin):
        """(the surface that goes on from the faces that touch, the first faces beyond its edge) of a
        body. The second ones must stay out of a contact of bodies that touch from the start: a node of the
        other body that slips back from that edge by a hair would count as deep inside them."""
        return smooth_faces(self.job._plain, touching, skin)

    def _reach(self):
        """How far (mm) a body that bends can be pushed out of its place: as far as anything is moved.
        None: any distance, since a load pushes one that bends or is free, or a body turns. (A load on a
        rigid body whose way is given moves nothing.)"""
        sim, job = studies._sim(), self.job
        case = job._cases[job._case_index]
        given = {n for n in self.rigid if self._ways(n) is not None}
        if sim.case_gravity(job.study, case)["on"]:
            return None
        for item in sim.items(job.study, "load", case):
            if not item.Suppressed and not set(self._bodies_of(item) or ("",)) <= given:
                return None
        driven = {}  # item label -> its movement per axis
        for row in self.whole.values():
            if any(row.get(k, ("", 0.0))[1] for k in (3, 4, 5)):
                return None
            for k in range(3):
                if k in row:
                    driven.setdefault(row[k][0], [0.0] * 3)[k] = row[k][1]
        for (node, k), value in self.values.items():
            if value:
                driven.setdefault(self.moved.get((node, k)), [0.0] * 3)[k] = value
        return max(
            [
                math.dist(way, (0.0, 0.0, 0.0)) * max(abs(m) for _t, m in self.curve_of(label)[1])
                for label, way in driven.items()
            ]
            + [0.0]
        )

    def _went_past(self):
        """A note for every two bodies that bent farther than _near looked for faces that could meet."""
        at = {n: i for i, n in enumerate(self.node_ids)}
        labels = {b.Name: b.Label for b in self.job._owners}
        far = {}

        def parts(name):
            return name if isinstance(name, tuple) else (name,)

        def past(name, ways):
            if name in self.rigid:
                return 0.0
            if name not in far:
                nodes = set().union(*(self.nodes_by_body[n] for n in parts(name)))
                rows = [at[n] for n in nodes if n in at]
                far[name] = max(
                    max(ways[k][0] - f["displacement"][rows, k].min(), f["displacement"][rows, k].max() - ways[k][1])
                    for f in self.fields
                    for k in range(3)
                )
            return max(far[name], 0.0)

        for one, other, room in self.looked:
            if past(*one) + past(*other) > room:
                both = [" with ".join(labels[n] for n in parts(name)) for name in (one[0], other[0])]
                self.note(WENT_PAST % tuple(both))
