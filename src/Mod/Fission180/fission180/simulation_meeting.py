# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which faces of the bodies can come to touch each other while a study moves and bends them: what the
nonlinear static study (simulation_nonlinear) and the event studies (simulation_motion) share."""

import math

import FreeCAD as App

from . import log
from . import simulation_core as core
from . import simulation_io as sio
from . import simulation_meeting_core as rules
from . import simulation_motion_core as motion
from . import simulation_studies as studies
from .i18n import tjoin, tr

WENT_PAST = (
    tr("%s and %s bent farther than Fission 180 looked for faces that could meet: look whether they pass through "
    "each other in the results.")
)
ROOM = 0.1  # of the other body's size: how far past its way faces are still looked at


def same_round(one, other):
    """Whether two faces lie on the same cylinder or the same ball."""
    a, b = one.Surface, other.Surface
    if a.TypeId != b.TypeId or a.TypeId not in ("Part::GeomCylinder", "Part::GeomSphere"):
        return False
    near = 1e-4 * max(a.Radius, b.Radius)
    way = b.Center - a.Center
    if abs(a.Radius - b.Radius) > near:
        return False
    if a.TypeId == "Part::GeomSphere":
        return way.Length < near
    return a.Axis.cross(b.Axis).Length < 1e-4 and way.cross(a.Axis).Length < near


def round_plan(study):
    """The round faces with a Sliding contact, which get small elements of their own so that the parts can
    turn there: [{"a", "b": the bodies, "face": one of it, "size": mm of the elements there, "smaller": than
    the others, "touching": only where the bodies touch (the rest of a long shaft keeps the usual size),
    "work": how many there will be about, "many": whether that is too many, "own": the size of a Local Mesh
    Control on it (that one counts) or None}]."""
    import Part

    from . import simulation_simplify as simplify

    sim, out = studies._sim(), []
    pairs = [(a, b) for a, b, kind in sim.contacts(study) if kind == "sliding"]
    if not pairs:
        return out
    whole = Part.makeCompound([simplify.shape_of(study, b) for b in sim.study_bodies(study)])
    usual = sim._global_size(study, whole)
    own = {}
    for item in sim.items(study, "mesh"):
        if not item.Suppressed:
            wish = float(core.options("mesh", "local", sim.item_data(item)["options"])["size"])
            for body, subs, _moved in sim.resolve_picks(item):
                for sub in subs:
                    own[body.Name, sub] = min(wish, own.get((body.Name, sub), wish))
    ways = []  # [(names of bodies, how far they are moved, mm)]
    for item in sim.items(study, "constraint"):
        data = sim.item_data(item)
        if not item.Suppressed and data["kind"] == "displacement":
            way = App.Vector(*[float(data["options"].get(k) or 0.0) for k in "xyz"])
            ways.append(({body.Name for body, _subs, _moved in sim.resolve_picks(item)}, way))
    for pair in pairs:
        sides = [simplify.shape_of(study, b).Faces for b in pair]
        seen = []
        for face in sides[0]:
            if any(same_round(face, f) for f in seen) or not any(same_round(face, f) for f in sides[1]):
                continue
            seen.append(face)
            size, area, wishes = face.Surface.Radius / rules.ROUND_PARTS, 0.0, []
            for body, faces in zip(pair, sides):
                wishes.append(own.get((body.Name, "")))
                for index, other in enumerate(faces, 1):
                    if same_round(face, other):
                        area += other.Area
                        wishes.append(own.get((body.Name, "Face%d" % index)))
            wishes = [w for w in wishes if w is not None]
            work, touching = area / size**2, False
            if size < usual and work > rules.WHOLE_ROUND and face.Surface.TypeId == "Part::GeomCylinder":
                # (unless a part is moved along the axis: then what lies outside comes in)
                names, axis = {b.Name for b in pair}, face.Surface.Axis
                touching = not any(names & those and abs(way.dot(axis)) > size for those, way in ways)
                if touching:
                    work = 2.0 * _shared_area(face, sides) / size**2
            out.append(
                {
                    "a": pair[0],
                    "b": pair[1],
                    "face": face,
                    "size": min(size, usual),
                    "smaller": size < usual,
                    "touching": touching,
                    "work": work if size < usual else 0.0,
                    "many": size < usual and work > rules.MOST_ROUND,
                    "own": min(wishes + [usual]) if wishes else None,
                }
            )
    return out


def _shared_area(face, sides):
    """The area (mm2) in which the faces of two bodies on the cylinder or ball of `face` lie on each other."""
    import Part

    one, other = (Part.makeCompound([f for f in faces if same_round(face, f)]) for faces in sides)
    return one.common(other).Area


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
        self.chosen, self.rest = set(), {}  # _finer
        self.curved = []  # what _curved_contact knows of the contacts on curved faces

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

    def _surface_of(self, touching, skin):
        """(the surface that goes on from the faces that touch, the first faces beyond its edge) of a
        body. The second ones must stay out of a contact of bodies that touch from the start: a node of the
        other body that slips back from that edge by a hair would count as deep inside them."""
        return sio.smooth_faces(self.job._plain, touching, skin)

    def _touching(self, faces, name):
        """Those of a body's element faces that lie on the body `name` at the start."""
        import numpy as np
        import Part

        plain, job = self.job._plain, self.job
        middles, lengths = [], []
        for volume, number in faces:
            nodes = plain.volumes[volume]
            corners = np.array([plain.nodes[nodes[k]] for k in sio.CCX_TET_FACES[number - 1]], dtype=float)
            middle = corners.mean(axis=0)
            if len(nodes) == 10:  # (of the curved face)
                mids = np.array([plain.nodes[nodes[k]] for k in sio._TET10_MIDS[number - 1]], dtype=float)
                middle = (4.0 * mids.sum(axis=0) - corners.sum(axis=0)) / 9.0
            middles.append(middle)
            lengths.append(np.linalg.norm(corners[0] - corners[1]))
        middles = np.array(middles).reshape(-1, 3)
        near = 2e-3 * float(np.median(lengths)) if lengths else 0.0
        found = set()
        for solid, owner in zip(job._model_shape.Solids, job._owners):
            if owner.Name != name:
                continue
            for face in solid.Faces:
                box = face.BoundBox
                low = np.array([box.XMin, box.YMin, box.ZMin]) - near
                high = np.array([box.XMax, box.YMax, box.ZMax]) + near
                for k in np.flatnonzero(((middles >= low) & (middles <= high)).all(axis=1)):
                    if k not in found and face.distToShape(Part.Vertex(*middles[k]))[0] <= near:
                        found.add(k)
        return [faces[k] for k in sorted(found)]

    def _without_rims(self, a, b, near_a, near_b):
        """The element faces of two bodies that can meet, without those round the edge of the surfaces
        that touch from the start (_surface_of): what the other's nodes are kept out of. (Their own nodes
        keep all their faces: the share of the area that an edge node stands for comes from them.)"""
        sides = []
        for faces, other in ((near_a, b), (near_b, a)):
            touching = self._touching(faces, other)
            sides.append(set(faces).difference(self._surface_of(touching, faces)[1]) if touching else faces)
        return [sorted(side) for side in sides]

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

    def _finer(self):
        """{model face index: element size mm} of the round faces with a Sliding contact (round_plan)."""
        sim, job, out = studies._sim(), self.job, {}
        rows = [r for r in round_plan(job.study) if not r["many"] and r["own"] is None]
        model = job._model_shape.Faces if rows else ()
        self.chosen = set()  # the model faces whose elements are Fission 180's choice
        self.rest = {}  # model face where bodies touch -> those that go on from it with larger elements
        said, job.round_notes = job.round_notes, []
        for row in rows:
            size = row["size"] * job.round_scale
            found = {}
            for index, solids in sim._face_solids(job._model_shape).items():
                if {job._owners[k - 1].Name for k in solids} & {row["a"].Name, row["b"].Name}:
                    if same_round(row["face"], model[index - 1]):
                        found[index] = len(solids) == 2
            rest = [index for index, both in found.items() if not both] if row["touching"] else []
            for index, both in found.items():
                if both and rest:
                    self.rest[index] = rest
            for index in found:
                if index not in rest:
                    self.chosen.add(index)
                    if row["smaller"] or job.round_scale < 1.0:
                        out[index] = min(size, out.get(index, size))
            if row["smaller"] or job.round_scale < 1.0:
                radius = row["face"].Surface.Radius
                job.round_notes.append(
                    rules.FINER % (row["a"].Label, row["b"].Label, core.fmt(size, 3), core.fmt(radius, 3))
                )
        job.notes[:] = [n for n in job.notes if n not in said]  # (of the mesh before this one)
        for text in job.round_notes:
            self.note(text)
        return out

    def round_faces(self, pairs):
        """The cylinders and balls where the bodies of these contacts touch (rules.fit)."""
        job, out = self.job, []
        sides = [(set(p["a"]), set(p["b"])) for p in pairs or ()]
        for index, solids in studies._sim()._face_solids(job._model_shape).items():
            if len(solids) != 2 or not any(set(solids) & a and set(solids) & b for a, b in sides):
                continue
            surface = job._model_shape.Faces[index - 1].Surface
            if surface.TypeId not in ("Part::GeomCylinder", "Part::GeomSphere"):
                continue
            axis = tuple(surface.Axis) if surface.TypeId == "Part::GeomCylinder" else None
            row = {"index": index, "centre": tuple(surface.Center), "axis": axis, "radius": surface.Radius}
            out.append(dict(row, chosen=index in self.chosen))
        mesh = studies._sim().settings(job.study)["mesh"]
        self.curves = mesh["order"] == "parabolic" and mesh["curved"] and not job._straight
        return out

    def fitted(self, plain, faces):
        groups, share = plain.groups.get("Face") or {}, 1.0
        faces = [dict(f, elements=groups[f["index"]][0]) for f in faces if f["index"] in groups]
        if faces and self.curves:
            sio.straighten_mesh(plain)  # (first: it would take the middle nodes off the round face again)
        rules.fit(plain, faces)
        for face in faces:
            if face["chosen"]:
                share = min(share, rules.again(plain, face, plain.node_count))
        return share

    def _curved_contact(self, contact):
        """How well the elements follow the curved faces where two bodies touch, remembered for _slid.
        Returns how stiff a Sliding contact is there, x the usual (1: only flat faces)."""
        import numpy as np

        sim, job, plain = studies._sim(), self.job, self.job._plain
        twins, model = dict(contact["pairs"]), job._model_shape
        ones, others = set(contact["a"]), set(contact["b"])
        share = 1.0
        for index, solids in sim._face_solids(model).items():
            if len(solids) != 2 or not (set(solids) & ones and set(solids) & others):
                continue
            surface = model.Faces[index - 1].Surface
            group = (plain.groups.get("Face") or {}).get(index)
            if surface.TypeId == "Part::GeomPlane" or not group:
                continue
            rows = [plain.faces[e] for e in group[0] if e in plain.faces]
            nodes = [n for n in sorted({n for row in rows for n in row}) if n in twins]
            if not nodes:
                continue

            def nearest(point):
                return tuple(surface.value(*surface.parameter(App.Vector(*point))))

            youngs = [
                float(sim.study_material(job.study, job._owners[k - 1])[1]["youngs_mpa"]) for k in solids
            ]
            self.curved.append(
                {
                    "label": contact["label"],
                    "type": contact["type"],
                    "nodes": nodes,
                    "twins": [twins[n] for n in nodes],
                    "rows": rows,
                    "rest": [
                        plain.faces[e]
                        for k in self.rest.get(index, ())
                        for e in ((plain.groups.get("Face") or {}).get(k) or ((),))[0]
                        if e in plain.faces
                    ],
                    "axis": np.array(surface.Axis) if surface.TypeId == "Part::GeomCylinder" else None,
                    "nearest": nearest,
                    "radius": getattr(surface, "Radius", None),
                    "youngs": youngs,
                }
            )
            share = min(share, rules.softer(youngs))
        return share

    def _slid(self):
        """A note, or no result at all, where a curved face slid along another one."""
        import numpy as np

        at = {n: i for i, n in enumerate(self.node_ids)}
        said = {}
        for row in self.curved:
            both = [(at[a], at[b]) for a, b in zip(row["nodes"], row["twins"]) if a in at and b in at]
            if not both:
                continue
            one, other = np.array(both).T
            moves = [f["displacement"] for f in self.fields]
            slid = max(float(np.linalg.norm(m[one] - m[other], axis=1).max()) for m in moves)
            off, edge = rules.worst(self.job._plain, row["rows"], row["nearest"])
            if row["rest"]:
                # (moved along its axis: larger elements beside those that touched at the start came in)
                nodes, axis = self.job._plain.nodes, row["axis"]
                along = max(float(np.abs((m[one] - m[other]) @ axis).max()) for m in moves)
                places = [float(axis @ np.array(nodes[n])) for n in row["nodes"]]
                low, high = min(places) - along, max(places) + along
                came = [r for r in row["rest"] if any(low < axis @ np.array(nodes[n]) < high for n in r)]
                if along > edge and came:
                    off = max(off, rules.worst(self.job._plain, came, row["nearest"])[0])
            wrong, text, stress = rules.slid(dict(row, off=off, edge=edge), slid)
            if text and stress > said.get(row["label"], (0.0,))[0]:
                said[row["label"]] = (stress, wrong, text)
        for _stress, wrong, text in said.values():
            if wrong:
                error = core.SimulationError(text)
                error.whole = True
                raise error
            self.note(text)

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
                both = [tjoin(tr(" with ", about="between the names of two bodies that touch"), [labels[n] for n in parts(name)]) for name in (one[0], other[0])]
                self.note(WENT_PAST % tuple(both))

    def _leave_out_inside(self):
        """The moments from the first one on where the solver put one part inside another are no results
        (simulation_meeting_core.deepest). self.went_in: the two parts, when there were such."""
        import numpy as np

        self.went_in = None
        plain, most = self.job._plain, 0.0
        at = {n: i for i, n in enumerate(self.node_ids)}
        xyz = np.array([plain.nodes[n] for n in self.node_ids], dtype=float)
        owner = {}
        for index in range(1, len(self.job._owners) + 1):
            for volume in plain.groups["Solid"][index][0] if self.meet else ():
                owner[volume] = index

        def rows(faces):
            corners = [[plain.volumes[v][k] for k in sio.CCX_TET_FACES[n - 1]] for v, n in faces]
            return np.array([[at[n] for n in c] for c in corners if all(n in at for n in c)], dtype=int)

        looks = []
        for one, other in self.meet:
            for mine, its in ((one, other), (other, one)):
                solids = {owner[v] for v, _n in its if v in owner}
                body = [plain.volumes[v][:4] for v, index in owner.items() if index in solids]
                body = np.array([[at[n] for n in c] for c in body if all(n in at for n in c)], dtype=int)
                points, skin = rows(mine), rows(its)
                if len(points) and len(skin) and len(body):
                    # (a node the two share is on both)
                    points = np.setdiff1d(points, body)
                    looks.append((points, body, skin, mine[0][0], its[0][0]))
        for k, row in enumerate(self.fields):
            now = xyz + row["displacement"]
            for points, body, skin, mine, its in looks:
                if self.job._cancelled_check():
                    return
                deep, share = rules.deepest(now[points], now[body], now[skin])
                most = max(most, share)
                if share <= rules.INSIDE:
                    continue
                names = tuple(self.job._owners[owner[v] - 1].Label for v in (mine, its))
                told = (row["seconds"], names[0], deep, names[1])
                log("simulation: at %.4g %s is %.3g mm inside %s: left out from there" % told)
                if not k:
                    wrong = core.SimulationError(rules.WENT_IN_AT_ONCE % names)
                    wrong.whole = True
                    raise wrong
                self.went_in = names
                self.fields = self.fields[:k]
                self.reached = self.fields[-1]["seconds"]
                return
        if looks:
            log("simulation: the parts overlap by at most %.2g of an element" % most)
