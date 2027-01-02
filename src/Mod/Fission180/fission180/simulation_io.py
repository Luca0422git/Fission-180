# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's Static Stress files without FreeCAD: the mesh Gmsh writes (UNV), CalculiX's
input (the mesh, materials, pressures, gravity, the step) and the numbers worked out from its
results. Plain Python (numpy where it helps), no document: simulation.Job runs these in its
background thread, so a big study is handed to the solver and read back while the window
keeps answering (before 0.1.0-beta.4.5.1 FreeCAD's own reader and writer ran on the window's
thread: about 3 s of freeze on a 160 000-node study).

Node orders: a UNV element lists its nodes in the UNV order; FreeCAD's mesh (SMESH) and
CalculiX each have their own. The permutations below were read from FreeCAD 1.1's own reader
(Fem.read) and writer (writeABAQUS) on the same Gmsh mesh (the unit tests keep a sample)."""

import math

# UNV FE descriptor -> (kind, nodes, [index into the UNV list] for FreeCAD's mesh (SMESH),
# [index into the UNV list] for CalculiX)
_TET10 = "C3D10"
_TET4 = "C3D4"
UNV_TYPES = {
    118: ("volume", 10, (0, 4, 2, 9, 5, 3, 1, 6, 8, 7), (4, 0, 2, 9, 5, 1, 3, 8, 6, 7)),
    111: ("volume", 4, (0, 2, 1, 3), (2, 0, 1, 3)),
    92: ("face", 6, (0, 2, 4, 1, 3, 5), None),
    91: ("face", 3, (0, 1, 2), None),
    24: ("edge", 3, (0, 2, 1), None),
    22: ("edge", 3, (0, 2, 1), None),
    21: ("edge", 2, (0, 1), None),
    11: ("edge", 2, (0, 1), None),
}
_BEAMS = (11, 21, 22, 23, 24)  # (a line of beam orientation before the nodes)

# CalculiX's faces of a tetrahedron, by its corner nodes (CCX order, 0-based): face 1..4
CCX_TET_FACES = ((0, 1, 2), (0, 3, 1), (1, 3, 2), (2, 3, 0))


class Cancelled(Exception):
    """The job was cancelled while a file was read or written."""


class PlainMesh:
    """A mesh as plain Python: nodes {id: (x, y, z)}, volumes {id: node ids in CalculiX's
    order}, faces / edges {id: node ids in FreeCAD's order}, and Gmsh's groups ({"Face" /
    "Edge" / "Solid": {model index: (element ids, sorted node ids)}}, as
    simulation._mesh_groups gave them from FreeCAD's mesh)."""

    def __init__(self):
        self.nodes = {}
        self.volumes = {}
        self.faces = {}
        self.edges = {}
        self.groups = {"Face": {}, "Edge": {}, "Solid": {}}
        self.kind = None  # "C3D10" | "C3D4"
        self.smesh = {}  # volume id -> node ids in FreeCAD's order
        self.curves = None  # what straighten_mesh did, once it ran

    @property
    def node_count(self):
        return len(self.nodes)

    @property
    def volume_count(self):
        return len(self.volumes)

    def element_nodes(self, element):
        """Node ids of any element (volume: CalculiX order; face / edge: FreeCAD's order)."""
        for table in (self.faces, self.edges, self.smesh):
            if element in table:
                return table[element]
        return self.volumes.get(element, ())


def straighten_mesh(mesh):
    """The curved elements of a PlainMesh that turned inside out (or nearly) made straight-sided
    in place (core.straighten_tets), once for every solver input that is written from it.
    Returns (elements made straight, elements still bad)."""
    import numpy as np

    from . import simulation_core as core

    if mesh.curves is None:
        mesh.curves = (0, 0)
        if mesh.kind == "C3D10" and mesh.volumes:
            ids = np.array(sorted(mesh.nodes), dtype=np.int64)
            row_of = np.full(int(ids.max()) + 1, -1, dtype=np.int64)
            row_of[ids] = np.arange(len(ids))
            xyz = np.array([mesh.nodes[n] for n in ids.tolist()], dtype=float)
            rows = row_of[np.array(list(mesh.volumes.values()), dtype=np.int64)]
            moved, straightened, left = core.straighten_tets(xyz, rows)
            for row in moved:
                mesh.nodes[int(ids[row])] = tuple(xyz[row].tolist())
            mesh.curves = (straightened, left)
    return mesh.curves


def _number(text):
    return float(text.replace("D", "E").replace("d", "e"))


def read_unv(path, cancelled=None):
    """The PlainMesh of a UNV file (Gmsh's or Netgen's). `cancelled()`: checked now and then,
    raising Cancelled when it says True."""
    mesh = PlainMesh()
    with open(path, encoding="utf-8", errors="replace") as handle:
        lines = handle.read().splitlines()
    i, count = 0, len(lines)
    groups_raw = []
    while i < count:
        if lines[i].strip() != "-1" or i + 1 >= count:
            i += 1
            continue
        dataset = lines[i + 1].strip()
        i += 2
        if cancelled is not None and cancelled():
            raise Cancelled()
        if dataset == "2411":  # nodes
            while i < count and lines[i].strip() != "-1":
                node = int(lines[i].split()[0])
                x, y, z = (_number(v) for v in lines[i + 1].split()[:3])
                mesh.nodes[node] = (x, y, z)
                i += 2
                if cancelled is not None and not node % 20000 and cancelled():
                    raise Cancelled()
            i += 1
        elif dataset == "2412":  # elements
            n = 0
            while i < count and lines[i].strip() != "-1":
                head = lines[i].split()
                element, fe, size = int(head[0]), int(head[1]), int(head[5])
                i += 1
                if fe in _BEAMS:
                    i += 1
                found = []
                while len(found) < size:
                    found += [int(v) for v in lines[i].split()]
                    i += 1
                info = UNV_TYPES.get(fe)
                if info is None:
                    continue
                kind, _size, smesh, ccx = info
                if kind == "volume":
                    mesh.volumes[element] = tuple(found[k] for k in ccx)
                    mesh.smesh[element] = tuple(found[k] for k in smesh)
                    mesh.kind = _TET10 if fe == 118 else _TET4
                elif kind == "face":
                    mesh.faces[element] = tuple(found[k] for k in smesh)
                else:
                    mesh.edges[element] = tuple(found[k] for k in smesh)
                n += 1
                if cancelled is not None and not n % 20000 and cancelled():
                    raise Cancelled()
            i += 1
        elif dataset in ("2477", "2467", "2452", "2435"):  # groups
            while i < count and lines[i].strip() != "-1":
                head = lines[i].split()
                if not head:  # (an empty group is followed by an empty line)
                    i += 1
                    continue
                entries = int(head[-1])
                name = lines[i + 1].strip()
                i += 2
                ids = []
                while len(ids) < entries * 4 and i < count and lines[i].strip() != "-1":
                    ids += [int(v) for v in lines[i].split()]
                    i += 1
                members = [(ids[k], ids[k + 1]) for k in range(0, len(ids), 4)]
                groups_raw.append((name, members))
            i += 1
        else:
            while i < count and lines[i].strip() != "-1":
                i += 1
            i += 1
    _make_groups(mesh, groups_raw)
    return mesh


def _make_groups(mesh, groups_raw):
    import re

    pattern = re.compile(r"^(Edge|Face|Solid)(\d+)(?:_\w+)?$")
    found = {"Face": {}, "Edge": {}, "Solid": {}}
    for name, members in groups_raw:
        match = pattern.match(name)
        if not match:
            continue
        kind, number = match.group(1), int(match.group(2))
        elements, nodes = found[kind].setdefault(number, ([], set()))
        for code, ident in members:
            if code == 7:  # a node
                nodes.add(ident)
            elif code == 8:  # an element
                elements.append(ident)
                nodes.update(mesh.element_nodes(ident))
    mesh.groups = {
        kind: {n: (elements, sorted(nodes)) for n, (elements, nodes) in table.items()}
        for kind, table in found.items()
    }


def _corners(mesh, element):
    nodes = mesh.volumes[element]
    return [mesh.nodes[n] for n in nodes[:4]]


def volume_sizes(mesh):
    """{element: its volume (mm3)}, from its corners."""
    import numpy as np

    ids = list(mesh.volumes)
    corners = np.array([[mesh.nodes[n] for n in mesh.volumes[e][:4]] for e in ids], dtype=float)
    a, b, c = (corners[:, k] - corners[:, 0] for k in (1, 2, 3))
    return dict(zip(ids, (np.abs((np.cross(a, b) * c).sum(axis=1)) / 6.0).tolist()))


def mesh_stats(mesh, limit):
    """simulation._mesh_stats of a PlainMesh: {"nodes", "elements", "smallest", "largest",
    "worst_aspect", "over_limit", "sampled"} (element edges and aspect ratios from the
    corner nodes; a big mesh is measured on an even sample of its elements)."""
    from . import simulation_core as core

    volumes = sorted(mesh.volumes)
    step = max(1, len(volumes) // 15000)
    lengths, ratios = [], []
    for e in volumes[::step]:
        pts = _corners(mesh, e)
        for i in range(4):
            for j in range(i + 1, 4):
                lengths.append(distance(pts[i], pts[j]))
        ratios.append(core.tetra_aspect(*pts))
    out = core.mesh_quality(lengths, ratios, limit)
    out.update({"nodes": mesh.node_count, "elements": mesh.volume_count, "sampled": step > 1})
    return out


def thin_wall_rows(mesh, walls, sample=2000):
    """simulation_core.thin_wall_note's rows: [(label, wall thickness, median element edge)]
    for walls [(label, thickness, [model solid indexes])] (Gmsh's groups say which elements
    are whose; without them, the whole mesh against all the bodies together)."""
    import statistics

    from . import simulation_core as core

    solids = mesh.groups.get("Solid", {})
    rows_in = []
    for label, thickness, indexes in walls:
        elements = []
        for index in indexes:
            found = solids.get(index)
            if found:
                elements += [e for e in found[0] if e in mesh.volumes]
        rows_in.append((label, thickness, elements))
    if walls and not any(elements for _l, _t, elements in rows_in):
        thickness = sum(t for _l, t, _i in walls) / len(walls)
        rows_in = [(core.both(l for l, _t, _i in walls), thickness, sorted(mesh.volumes))]
    rows = []
    for label, thickness, elements in rows_in:
        if not elements:
            continue
        step = max(1, len(elements) // sample)
        sizes = []
        for e in elements[::step]:
            p = _corners(mesh, e)
            sizes.append(sum(distance(p[i], p[j]) for i in range(4) for j in range(i + 1, 4)) / 6)
        if sizes:
            rows.append((label, thickness, statistics.median(sizes)))
    return rows


def faces_on_nodes(mesh, nodes):
    """[(volume id, CalculiX face number)] of the volume faces whose nodes all lie in `nodes`
    (a model face's mesh nodes, when Gmsh's groups are missing)."""
    nodes = set(nodes)
    out = []
    if not nodes:
        return out
    for volume, vn in mesh.volumes.items():
        if sum(1 for n in vn[:4] if n in nodes) < 3:
            continue
        for number, corners in enumerate(CCX_TET_FACES, 1):
            if all(vn[k] in nodes for k in corners):
                if len(vn) == 10 and not all(vn[m] in nodes for m in _TET10_MIDS[number - 1]):
                    continue
                out.append((volume, number))
    out.sort()
    return out


# the mid-side nodes (CCX order, 0-based) of each CalculiX face of a 10-node tetrahedron, in the
# order of CCX_TET_FACES' sides: between its 1st and 2nd corner, its 2nd and 3rd, its 3rd and 1st
_TET10_MIDS = ((4, 5, 6), (7, 8, 4), (8, 9, 5), (9, 7, 6))


def face_loads(mesh, faces, value, cuts=1):
    """A load that differs over a face, spread over the nodes as the elements feel it (N_i x
    value, integrated). faces: [(volume id, CalculiX face number)]; value(points) -> an array of
    numbers for an array of points (n x 3); cuts: each triangle in cuts x cuts pieces, for a
    value with an edge in it. Returns ({node: the share value x area}, {node: [x, y, z] of value
    x area x outward normal}, the sum of the shares, their first moment [x, y, z])."""
    import numpy as np

    shares, pushes = {}, {}
    total, first = 0.0, np.zeros(3)
    # Strang and Fix's 6 points (exact to degree 4), in every piece of the triangle
    a1, a2, w1, w2 = 0.445948490915965, 0.091576213509771, 0.223381589678011, 0.109951743655322
    rule = [(a1, a1, w1), (1 - 2 * a1, a1, w1), (a1, 1 - 2 * a1, w1)]
    rule += [(a2, a2, w2), (1 - 2 * a2, a2, w2), (a2, 1 - 2 * a2, w2)]
    points = []
    step = 1.0 / cuts
    for i in range(cuts):
        for j in range(cuts - i):
            points += [((i + u) * step, (j + v) * step, w * step**2 / 2) for u, v, w in rule]
            if j < cuts - i - 1:
                points += [
                    ((i + 1 - u) * step, (j + 1 - v) * step, w * step**2 / 2) for u, v, w in rule
                ]
    u, v, w = [np.array(c) for c in zip(*points)]
    t = 1.0 - u - v
    zero, one = np.zeros_like(u), np.ones_like(u)
    for volume, number in faces:
        vn = mesh.volumes[volume]
        ids = [vn[k] for k in CCX_TET_FACES[number - 1]]
        if len(vn) == 10:
            ids += [vn[k] for k in _TET10_MIDS[number - 1]]
            shape = [t * (2 * t - 1), u * (2 * u - 1), v * (2 * v - 1), 4 * t * u, 4 * u * v]
            shape.append(4 * v * t)
            du = [1 - 4 * t, 4 * u - 1, zero, 4 * (t - u), 4 * v, -4 * v]
            dv = [1 - 4 * t, zero, 4 * v - 1, -4 * u, 4 * u, 4 * (t - v)]
        else:
            shape, du, dv = [t, u, v], [-one, one, zero], [-one, zero, one]
        xyz = np.array([mesh.nodes[n] for n in ids], dtype=float)
        shape, du, dv = np.array(shape), np.array(du), np.array(dv)
        at = shape.T @ xyz
        normal = np.cross(du.T @ xyz, dv.T @ xyz)
        inside = np.array(mesh.nodes[next(vn[k] for k in range(4) if vn[k] not in ids[:3])])
        if np.dot(normal.sum(axis=0), xyz[:3].mean(axis=0) - inside) < 0:
            normal = -normal
        size = np.asarray(value(at), dtype=float) * w
        area = size * np.linalg.norm(normal, axis=1)
        total += float(area.sum())
        first += area @ at
        for k, node in enumerate(ids):
            shares[node] = shares.get(node, 0.0) + float((shape[k] * area).sum())
            push = (shape[k] * size) @ normal
            old = pushes.setdefault(node, [0.0, 0.0, 0.0])
            for c in range(3):
                old[c] += float(push[c])
    return shares, pushes, total, [float(c) for c in first]


# -- CalculiX's input ------------------------------------------------------------------------
def _write_ids(handle, ids, per_line=10):
    ids = list(ids)
    for k in range(0, len(ids), per_line):
        handle.write(",".join(str(v) for v in ids[k : k + per_line]) + "\n")


def element_faces(mesh, face_elements):
    """[(volume id, CalculiX face number)] of the volume faces lying on the given surface
    elements (a model face's triangles)."""
    wanted = {}
    for element in face_elements:
        nodes = mesh.faces.get(element)
        if nodes:
            wanted[frozenset(nodes[:3])] = element
    if not wanted:
        return []
    corners = set()
    for key in wanted:
        corners |= key
    out = []
    for volume, nodes in mesh.volumes.items():
        if nodes[0] not in corners and nodes[1] not in corners and nodes[2] not in corners:
            continue
        for number, (a, b, c) in enumerate(CCX_TET_FACES, 1):
            if frozenset((nodes[a], nodes[b], nodes[c])) in wanted:
                out.append((volume, number))
    out.sort()
    return out


def smooth_faces(mesh, start, skin, least=0.94):
    """(on, round): the element faces of `skin` ([(volume, CalculiX face number)]) that go on from those
    of `start` without an edge (the next one is turned by less than about 20 degrees, `least`: its
    cosine), and the first row of those beyond an edge that turns away (a wall that stands up is not)."""
    corners, normals, by_edge = {}, {}, {}
    for row in set(skin) | set(start):
        nodes = mesh.volumes[row[0]]
        a, b, c = corners[row] = tuple(nodes[k] for k in CCX_TET_FACES[row[1] - 1])
        p = [mesh.nodes[n] for n in (a, b, c)]
        normal = _cross(_sub(p[1], p[0]), _sub(p[2], p[0]))
        length = math.sqrt(_dot(normal, normal)) or 1.0
        inside = mesh.nodes[next(n for n in nodes[:4] if n not in (a, b, c))]
        if _dot(normal, _sub(inside, p[0])) > 0:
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
                if _dot(normals[row], normals[other]) >= least:
                    found.add(other)
                    todo.append(other)
                    continue
                top = next(n for n in corners[other] if n not in edge)
                if _dot(normals[row], _sub(mesh.nodes[top], mesh.nodes[a])) < 0:
                    beyond.add(other)
    return sorted(found), sorted(beyond - found)


class Soft(tuple):
    """A row of write_input's `materials` for the inside of a lattice, a softer solid: its youngs and
    poisson are only about right; elastic: its *ELASTIC cards; turned: None, or its own x and y
    direction in the design (ax, ay, az, bx, by, bz)."""

    elastic = ""
    turned = None


def write_input(path, mesh, materials, pressures, gravity, extra, cancelled=None):
    """CalculiX's input, as FreeCAD's writer made it for Fission 180's studies (the same cards
    and the same numbers), from a PlainMesh:

    materials: [(name, youngs MPa, poisson, density kg/m3, [volume ids] or None for all)]
    pressures: [(label, MPa (negative pulls), [(volume, face)])]
    gravity: None or (g mm/s2, (dx, dy, dz))
    extra: {"model": text before the step, "step": text inside the step, "steps": [texts of
    further steps], "nonlinear": bool} (simulation._solver_cards' and the contacts' cards), or
    in place of "step": "spc" {node: {dof 0..2: value}}, "loads" {node: [fx, fy, fz]}, "print"
    (the outputs), "held_extra" (*BOUNDARY lines of the connectors' extra nodes), "preload"
    (*CLOAD lines that tighten bolts) and "tightened" (the nodes those act on, direction 1).
    Tightened bolts take a step of their own before the loads: with contacts that open or
    slide the bolts are then held where they got to (*BOUNDARY, FIXED) and the loads come on
    top; a linear model solves the two apart and the results are added up (add_sets), because
    CalculiX does not carry a linear step's state into the next.

    Study types besides Static Stress (simulation_studies.py): "density" (True: written without
    gravity too), "material" (a function of a row of `materials`: its cards in place of the
    elastic ones), "expansion" (a function of a row: cards after them), "write_steps" (a function
    that writes the steps in place of the static one) and "step" (text inside the step with the
    loads: the temperatures). "printed" (simulation_print.Prints): rows that are mixes of a 3D print
    get its cards and axes."""
    extra = extra or {}
    with open(path, "w", encoding="utf-8") as f:
        f.write("** written by Fission 180 for CalculiX\n")  # no-tr
        f.write("*Node, NSET=Nall\n")  # no-tr
        for n, node in enumerate(sorted(mesh.nodes)):
            x, y, z = mesh.nodes[node]
            f.write("%d, %.13e, %.13e, %.13e\n" % (node, x, y, z))
            if cancelled is not None and not n % 20000 and cancelled():
                raise Cancelled()
        f.write("*Element, TYPE=%s, ELSET=Evolumes\n" % (mesh.kind or _TET10))  # no-tr
        for n, element in enumerate(sorted(mesh.volumes)):
            f.write("%d, %s\n" % (element, ", ".join(str(v) for v in mesh.volumes[element])))
            if cancelled is not None and not n % 20000 and cancelled():
                raise Cancelled()
        f.write("*ELSET, ELSET=Eall\nEvolumes\n")  # no-tr
        for k, (name, _e, _nu, _rho, elements) in enumerate(materials, 1):
            f.write("*ELSET,ELSET=SimMaterial%dSolid\n" % k)
            if elements is None:
                f.write("Evolumes\n")
            else:
                _write_ids(f, sorted(elements))
        printed = getattr(extra.get("printed"), "cards", None) or {}
        for text in getattr(extra.get("printed"), "axes", ()):
            f.write(text)
        f.write("*PHYSICAL CONSTANTS, ABSOLUTE ZERO=0, STEFAN BOLTZMANN=5.670374419e-11\n")
        for k, row in enumerate(materials, 1):
            name, youngs, poisson, density, _elements = row
            f.write("** %s\n" % name.replace("\n", " "))
            if getattr(row, "turned", None):
                f.write("*ORIENTATION, NAME=SimTurned%d, SYSTEM=RECTANGULAR\n" % k)  # no-tr
                f.write("%.12g,%.12g,%.12g,%.12g,%.12g,%.12g\n" % tuple(row.turned))
            f.write("*MATERIAL, NAME=SimMaterial%d\n" % k)  # no-tr
            if extra.get("material"):
                f.write(extra["material"](row))
                continue
            if name in printed:
                f.write(printed[name]["elastic"])
            elif getattr(row, "elastic", ""):
                f.write(row.elastic)
            else:
                f.write("*ELASTIC\n%.13g,%.13g\n" % (youngs, poisson))
            if gravity is not None or extra.get("density"):
                # kg/m3 -> t/mm3
                f.write("*DENSITY\n%.13e\n" % (float(density) * 1e-12))
            if extra.get("expansion"):
                f.write(extra["expansion"](row))
        for k, row in enumerate(materials, 1):
            axes = ""
            if row[0] in printed and not extra.get("material"):
                axes = ", ORIENTATION=%s" % printed[row[0]]["orientation"]
            elif getattr(row, "turned", None):
                axes = ", ORIENTATION=SimTurned%d" % k  # no-tr
            f.write(
                "*SOLID SECTION, ELSET=SimMaterial%dSolid, MATERIAL=SimMaterial%d%s\n" % (k, k, axes)  # no-tr
            )
        if extra.get("model"):
            f.write(extra["model"])
        preload = extra.get("preload") or []
        if extra.get("write_steps"):
            extra["write_steps"](f)
        elif preload:
            still = {n: {dof: 0.0 for dof in row} for n, row in (extra.get("spc") or {}).items()}
            # (the temperatures come with the loads: a linear solve adds the two steps up)
            _step(f, dict(extra, step=""), _boundary(still, extra), ["*CLOAD"] + list(preload))
            if extra.get("nonlinear"):
                fixed = ["*BOUNDARY,FIXED"] + ["%d,1,1" % n for n in extra["tightened"]]
                held = _boundary(extra.get("spc"), extra) + fixed
                _step(f, extra, held, _cloads(extra), pressures, gravity)
            else:
                turned = ["%d,1,1" % n for n in extra["tightened"]]
                held = _boundary(extra.get("spc"), extra, turned, ", OP=NEW")
                loads = (_cloads(extra) or ["*CLOAD"]) + ["%d,1,0" % extra["tightened"][0]]
                loads[0] += ", OP=NEW"
                _step(f, extra, held, loads, pressures, gravity)
        else:
            _step(
                f, extra, _boundary(extra.get("spc"), extra), _cloads(extra), pressures, gravity
            )
        for text in extra.get("steps", ()):
            f.write(text)
    return path


def _boundary(spc, extra, more=(), option=""):
    from . import simulation_core as core

    lines = core.inp_boundaries(spc or {}) + list(extra.get("held_extra") or []) + list(more)
    return ["*BOUNDARY" + option] + lines if lines else []


def _cloads(extra):
    from . import simulation_core as core

    lines = core.inp_loads(extra.get("loads") or {})
    return ["*CLOAD"] + lines if lines else []


def _step(f, extra, boundary, loads, pressures=(), gravity=None):
    f.write("*STEP, INC=2000\n")
    f.write("*STATIC\n")
    f.write(extra.get("static", "1.0,1.0,1e-05,1.0") + "\n")
    _step_loads(f, pressures, gravity)
    f.write("*NODE FILE\nU\n*EL FILE\nS, E\n")
    if extra.get("contact_output"):
        f.write(extra["contact_output"])
    if boundary or loads:
        f.write("**\n** Fission 180: constraints, loads and reactions\n")  # no-tr
        f.write("\n".join(boundary + loads) + "\n")
    f.write(extra.get("print", "") + extra.get("step", ""))
    f.write("*END STEP\n")


def _step_loads(f, pressures, gravity):
    for label, value, faces in pressures:
        if not faces:
            continue
        f.write("** %s\n*DLOAD\n" % label)
        for volume, number in faces:
            # (never %r: CalculiX reads the first 20 characters of a number, so of
            # "7.682101638860643e-06" it took 7.682101638860643e-0, a million times as much)
            f.write("%d,P%d,%.13g\n" % (volume, number, value))
    if gravity is not None:
        g, (dx, dy, dz) = gravity
        f.write("*DLOAD\nEall,GRAV,%.13g,%.13g,%.13g,%.13g\n" % (float(g), dx, dy, dz))


# -- contacts other than Bonded -----------------------------------------------------------------
def _volumes_of(mesh, solids):
    found = []
    for index in solids:
        group = mesh.groups.get("Solid", {}).get(index)
        if group:
            found += [e for e in group[0] if e in mesh.volumes]
    return found


def _tet_faces_on(mesh, volumes, nodes):
    """[(volume, CalculiX face number, corner node ids, the volume's 4th corner)] of the faces
    of `volumes` whose nodes all lie in `nodes`."""
    out = []
    for volume in volumes:
        vn = mesh.volumes[volume]
        if sum(1 for n in vn[:4] if n in nodes) < 3:
            continue
        for number, corners in enumerate(CCX_TET_FACES, 1):
            if not all(vn[k] in nodes for k in corners):
                continue
            if len(vn) == 10 and not all(vn[m] in nodes for m in _TET10_MIDS[number - 1]):
                continue
            other = next(vn[k] for k in range(4) if k not in corners)
            out.append((volume, number, tuple(vn[k] for k in corners), other))
    return out


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def split_contacts(mesh, pairs, face_solids):
    """Cut the shared mesh apart where two bodies meet with a contact other than Bonded (the
    model's bodies share their faces, so the two sides' nodes are the same: each node there
    gets a twin for the second body, at the same place).

    pairs: [{"label", "type", "friction", "a": [model solid indexes], "b": [...]}], and where bodies on
    the two sides have contacts of their own "own": [(solid of a, solid of b)] of this contact, "stay":
    those of the ones glued to each other
    face_solids: {model face index: [model solid indexes it bounds]}: a face of the second
    body alone keeps its group (loads and constraints on it) with the twins.

    The mesh is changed in place; returns one dict per pair that met in the mesh: "pairs"
    [(node, twin)], "a_faces" / "b_faces" [(volume, face number)], "normals" {node: unit
    normal out of the first body}, and the pair's "label", "type", "friction"."""
    out = []
    next_id = max(mesh.nodes) + 1 if mesh.nodes else 1
    before = {}  # model solid index -> its nodes before any cut
    for index in {i for pair in pairs for side in "ab" for i in pair[side]}:
        found = before[index] = set()
        for e in _volumes_of(mesh, [index]):
            found.update(mesh.volumes[e])
    first = {}  # twin -> the node it was made of

    def where(couples):
        return set().union(*(before[i] & before[j] for i, j in couples))

    for pair in pairs:
        a_vol = _volumes_of(mesh, pair["a"])
        b_vol = _volumes_of(mesh, pair["b"])
        if not a_vol or not b_vol:
            continue
        own = pair.get("own") or [(i, j) for i in pair["a"] for j in pair["b"]]
        meet, stay = where(own), where(pair.get("stay") or ())
        a_nodes = set()
        for e in a_vol:
            a_nodes.update(mesh.volumes[e])
        shared = set()
        for e in b_vol:
            shared.update(n for n in mesh.volumes[e] if n in a_nodes)
        shared = {n for n in shared if first.get(n, n) in meet and first.get(n, n) not in stay}
        if not shared:
            continue
        twin = {}
        for node in sorted(shared):
            twin[node] = next_id
            mesh.nodes[next_id] = mesh.nodes[node]
            first[next_id] = first.get(node, node)
            next_id += 1
        for e in b_vol:
            mesh.volumes[e] = tuple(twin.get(n, n) for n in mesh.volumes[e])
            if e in mesh.smesh:
                mesh.smesh[e] = tuple(twin.get(n, n) for n in mesh.smesh[e])
        b_solids = set(pair["b"])
        for index in pair["b"]:
            group = mesh.groups.get("Solid", {}).get(index)
            if group:
                mesh.groups["Solid"][index] = (group[0], sorted(twin.get(n, n) for n in group[1]))
        for face, solids in face_solids.items():
            if not solids or not set(solids) <= b_solids:
                continue
            group = mesh.groups.get("Face", {}).get(face)
            if not group:
                continue
            for element in group[0]:
                if element in mesh.faces:
                    mesh.faces[element] = tuple(twin.get(n, n) for n in mesh.faces[element])
            mesh.groups["Face"][face] = (group[0], sorted(twin.get(n, n) for n in group[1]))
        # (the faces that reach the edge of a contact that stays glued have nodes there with no twin)
        sides, places = [], []
        for k in (0, 1):
            solids = sorted({couple[k] for couple in own})
            volumes = _volumes_of(mesh, solids)
            nodes = {n for e in volumes for n in mesh.volumes[e] if first.get(n, n) in meet}
            found = _tet_faces_on(mesh, volumes, nodes)
            sides.append([f for f in found if not all(first.get(n, n) in stay for n in f[2])])
            places.append({first.get(n, n): n for n in sorted(nodes, reverse=True)})
        a_faces, b_faces = sides
        # (where three bodies meet an earlier contact cut some already: they are this one's too)
        for origin, node in places[0].items():
            if origin not in stay and node not in twin and places[1].get(origin, node) != node:
                twin[node] = places[1][origin]
        normals = {}
        for _volume, _number, corners, other in a_faces:
            p = [mesh.nodes[n] for n in corners]
            normal = _cross(_sub(p[1], p[0]), _sub(p[2], p[0]))
            if _dot(normal, _sub(mesh.nodes[other], p[0])) > 0:
                normal = (-normal[0], -normal[1], -normal[2])  # (out of the first body)
            for n in corners:
                acc = normals.setdefault(n, [0.0, 0.0, 0.0])
                for k in range(3):
                    acc[k] += normal[k]
        for n, v in list(normals.items()):
            length = math.sqrt(_dot(v, v))
            normals[n] = tuple(c / length for c in v) if length > 0 else None
        # mid-side nodes: the normal of the corners beside them
        for volume, number, corners, _other in a_faces:
            vn = mesh.volumes[volume]
            if len(vn) != 10:
                continue
            face_normal = [0.0, 0.0, 0.0]
            for n in corners:
                if normals.get(n):
                    for k in range(3):
                        face_normal[k] += normals[n][k]
            for m in _TET10_MIDS[number - 1]:
                if vn[m] not in normals or normals[vn[m]] is None:
                    length = math.sqrt(_dot(face_normal, face_normal))
                    if length > 0:
                        normals[vn[m]] = tuple(c / length for c in face_normal)
        out.append(
            {
                "label": pair.get("label", ""),
                "type": pair["type"],
                "friction": float(pair.get("friction", 0.0)),
                "penetration": pair.get("penetration", "symmetric"),
                "pairs": sorted(twin.items()),
                "a": sorted({i for i, _j in own}),
                "b": sorted({j for _i, j in own}),
                "a_faces": sorted((v, f) for v, f, _c, _o in a_faces),
                "b_faces": sorted((v, f) for v, f, _c, _o in b_faces),
                "normals": normals,
            }
        )
    return out


def _equation(terms):
    """CalculiX *EQUATION lines for sum(coef * u(node, dof)) = 0 (the first term is the one
    CalculiX works out from the others)."""
    lines = ["*EQUATION", str(len(terms))]
    row = []
    for node, dof, coef in terms:
        row.append("%d,%d,%.13g" % (node, dof, coef))
        if len(row) == 4:
            lines.append(",".join(row))
            row = []
    if row:
        lines.append(",".join(row))
    return lines


# A Sliding contact between parts that turn far: the pull it could take (x the penalty stiffness), and how
# far a node may be off the other face (x the size of its element face) and still be held to it
SLIDING_PULL = 1.0e4
SLIDING_NEAR = 0.05


def contact_cards(contacts, penalty, held=(), in_equations=None, taken=(), bends=False):
    """(CalculiX lines before the step, nonlinear) for the contacts split_contacts made:
    Separation and Rough as node-to-face penalty contact (the second body's nodes slave to the
    first's faces), Sliding as an equation per node and its twin (they move together across the
    contact, freely along it), No Contact as nothing. `penalty`: MPa per mm of overclosure
    (simulation_core.contact_penalty); `held`: nodes a constraint holds (an equation must not
    work out a held direction); `taken`: (node, dof) a connector's equation works out; `bends`:
    the study follows large movements, where a Sliding contact is a node-to-face contact that pulls as
    it pushes (an equation would keep the direction the faces have at the start)."""
    from . import simulation_core as core

    # the directions a constraint holds at each node: an equation must not work one out
    blocked = set()
    for node, rows in (held.items() if isinstance(held, dict) else ((n, None) for n in held)):
        for _label, d in rows or (("", (1.0, 1.0, 1.0)),):
            for i in range(3):
                if abs(d[i]) > 1e-9:
                    blocked.add((node, i + 1))
    lines = []
    nonlinear = False
    used = set(taken)  # (node, dof) worked out by an equation already
    if in_equations is None:
        in_equations = set()  # (filled: the nodes in a Sliding contact's equations)
    for k, c in enumerate(contacts, 1):
        kind = c["type"]
        slides = bends and kind == "sliding"
        if (slides or kind in core.CONTACT_NONLINEAR) and c["a_faces"] and c["b_faces"]:
            nonlinear = True
            lines.append("** contact %d: %s (%s)" % (k, c["label"], core.contact_title(kind)))  # no-tr
            for name, faces in (("SFCA%d" % k, c["a_faces"]), ("SFCB%d" % k, c["b_faces"])):
                lines.append("*SURFACE, NAME=%s, TYPE=ELEMENT" % name)
                lines += ["%d,S%d" % (v, f) for v, f in faces]
            lines.append("*SURFACE INTERACTION, NAME=SFCI%d" % k)
            lines.append("*SURFACE BEHAVIOR, PRESSURE-OVERCLOSURE=LINEAR")
            if slides:
                # p = K d (1/2 + atan(d / e) / pi), e = pi pull / K: with a pull this far above every
                # stress a spring of K / 2 both ways, there from the first moment on
                share = c.get("share", 1.0)  # (softer on a curved face: simulation_meeting_core)
                law = (2.0 * share * penalty, SLIDING_PULL * share * penalty, SLIDING_NEAR)
                lines.append("%.6g,%.6g,%.6g" % law)
            else:
                lines.append("%.6g,%.6g" % (penalty, core.CONTACT_PULL))
            friction = core.ROUGH_FRICTION if kind == "rough" else c["friction"]
            if friction > 0:
                lines.append("*FRICTION")
                lines.append("%.6g,%.6g" % (friction, penalty / 10.0))
            # (node-to-face: CalculiX's face-to-face contact gave forces that did not balance
            # with 10-node elements, 62 kN against 18 kN on two pressed blocks)
            lines.append("*CONTACT PAIR, INTERACTION=SFCI%d, TYPE=NODE TO SURFACE" % k)
            lines.append("SFCB%d,SFCA%d" % (k, k))
            if c.get("penetration", "symmetric") == "symmetric":
                # (Fusion's Symmetric: the first body's nodes against the second's faces too)
                lines.append("*CONTACT PAIR, INTERACTION=SFCI%d, TYPE=NODE TO SURFACE" % k)
                lines.append("SFCA%d,SFCB%d" % (k, k))
        elif kind == "sliding":
            lines.append("** contact %d: %s (Sliding)" % (k, c["label"]))  # no-tr
            for node, twin in c["pairs"]:
                normal = c["normals"].get(node)
                if not normal:
                    continue
                order = sorted(range(3), key=lambda i: -abs(normal[i]))
                terms = []
                for first, second in ((twin, node), (node, twin)):
                    dof = next(
                        (
                            i
                            for i in order
                            if (first, i + 1) not in used and (first, i + 1) not in blocked
                        ),
                        None,
                    )
                    if dof is None or abs(normal[dof]) < 1e-6:
                        continue
                    sign = 1.0 if first == twin else -1.0
                    terms = [(first, dof + 1, sign * normal[dof])]
                    terms += [
                        (first, i + 1, sign * normal[i])
                        for i in range(3)
                        if i != dof and abs(normal[i]) > 1e-12
                    ]
                    terms += [
                        (second, i + 1, -sign * normal[i])
                        for i in range(3)
                        if abs(normal[i]) > 1e-12
                    ]
                    used.add((first, dof + 1))
                    break
                if terms:
                    lines += _equation(terms)
                    in_equations.update((node, twin))
    return lines, nonlinear


def tie_cards(mesh, ties, held=(), in_equations=None, glued_to=None):
    """CalculiX lines (before the step) gluing bodies across a gap (Offset Bonded): for each of
    `ties` ({"label", "a_faces", "b_faces": model face indexes, "search": mm}) the nodes of the
    side with more of them on its faces (CalculiX's advice: the finer side) are tied to the
    other side's element faces (*TIE, POSITION TOLERANCE = the search distance, ADJUST=NO:
    the nodes stay where they are, the gap is kept and does not change). A node a constraint
    holds, or one already worked out by an equation, is left out (CalculiX ties every
    direction of a node: it cannot also be held or in another equation).
    `glued_to`: a set that gets the nodes of the other side: the glue pulls on them, which is
    no reaction of a constraint that holds one. Returns (lines, [(label, tied node count)])."""
    if in_equations is None:
        in_equations = set()
    skip = set(held) | set(in_equations)
    lines, counts = [], []
    for k, tie in enumerate(ties, 1):
        sides = []
        for faces in (tie["a_faces"], tie["b_faces"]):
            elements = []
            for index in faces:
                group = mesh.groups.get("Face", {}).get(index)
                if group:
                    elements += list(group[0])
            found = element_faces(mesh, elements)
            nodes = set()
            for volume, number in found:
                vn = mesh.volumes[volume]
                nodes.update(vn[i] for i in CCX_TET_FACES[number - 1])
                if len(vn) == 10:
                    nodes.update(vn[i] for i in _TET10_MIDS[number - 1])
            sides.append((found, nodes))
        (a_found, a_nodes), (b_found, b_nodes) = sides
        if not a_found or not b_found:
            counts.append((tie.get("label", ""), 0))
            continue
        if len(a_nodes) > len(b_nodes):
            slave, master, others = a_nodes, b_found, b_nodes
        else:
            slave, master, others = b_nodes, a_found, a_nodes
        slave = sorted(n for n in slave if n not in skip)
        if not slave:
            counts.append((tie.get("label", ""), 0))
            continue
        lines.append("** offset bonded %d: %s (glued across the gap)" % (k, tie.get("label", "")))  # no-tr
        lines.append("*SURFACE, NAME=TIES%d, TYPE=NODE" % k)
        lines += [str(n) for n in slave]  # (one per line: CalculiX's rule for a surface)
        lines.append("*SURFACE, NAME=TIEM%d, TYPE=ELEMENT" % k)
        lines += ["%d,S%d" % (v, f) for v, f in master]
        lines.append(
            "*TIE, NAME=TIE%d, POSITION TOLERANCE=%.6g, ADJUST=NO"
            % (k, max(float(tie.get("search", 1.0)) * 1.01, 1e-6))
        )
        lines.append("TIES%d,TIEM%d" % (k, k))
        in_equations.update(slave)
        if glued_to is not None:
            glued_to.update(others)
        counts.append((tie.get("label", ""), len(slave)))
    return lines, counts


# -- results -----------------------------------------------------------------------------------
def frd_times(path):
    """The times of an frd file's result sets, in its order, each once."""
    out = []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not line.endswith("\n"):
                break  # (a solver that was stopped: it was still writing this line)
            if line.startswith("  100C"):
                t = float(line[12:24])
                if not out or t != out[-1]:
                    out.append(t)
    return out


def read_fields(path, wanted, cancelled=None, times=None, keep=None):
    """[(name, step number, [node ids], (nodes, columns) array)] of the result blocks of an frd
    file whose name is in `wanted` ("DISP", "NDTEMP", "FLUX"), in the file's order (FreeCAD's
    reader keeps one block of a kind per mode and drops the rest). times: a list that gets the time
    (or frequency) each of them belongs to. keep(name, time): whether a block is wanted (all are)."""
    import numpy as np

    out = []
    name, step, columns, ids, rows, seen = None, 0, 0, [], [], 0
    now = 0.0
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not line.endswith("\n"):
                break  # (as in frd_times: a block without its end is not taken either)
            head = line[:3]
            if head == " -1":
                if name is None:
                    continue
                ids.append(int(line[3:13]))
                text = line[13:].rstrip("\r\n").replace("NAN(IND)", "NAN     ")
                rows.append([text[k : k + 12] for k in range(0, 12 * columns, 12)])
                seen += 1
                if cancelled is not None and not seen % 20000 and cancelled():
                    raise Cancelled()
            elif head == " -4":
                words = line[3:].split()
                name = words[0] if words and words[0] in wanted else None
                if name is not None and keep is not None and not keep(name, now):
                    name = None
                ids, rows, columns = [], [], 0
            elif head == " -5":
                # (a component CalculiX only names, "ALL", has no numbers: its last field is 1)
                if name is not None and line[3:].split()[0] != "ALL":
                    columns += 1
            elif head == " -3":
                if name is not None:
                    # (a moment at which nothing touches has a contact table without rows)
                    values = np.zeros((0, columns))
                    if rows:
                        values = np.array(rows, dtype="S12").astype(float).reshape(len(ids), -1)
                    out.append((name, step, ids, values))
                    if times is not None:
                        times.append(now)
                name = None
            elif times is not None and line.startswith("  100C"):
                now = float(line[12:24])
            elif line.startswith("    1PSTEP"):
                step = int(line.split()[-1]) if line.split()[-1].isdigit() else step
    return out


def result_mesh(mesh, node_ids):
    """The result's mesh from the solve's: (new number of each node id, [(new number, x, y, z)],
    [each volume's new numbers in FreeCAD's order]) for the nodes `node_ids`, numbered from 1 in
    their order; the same shape of data as result_arrays'."""
    new_id = {old: k for k, old in enumerate(node_ids, 1)}
    volumes = [tuple(new_id[n] for n in mesh.smesh[e]) for e in sorted(mesh.smesh)]
    return new_id, [(new_id[n],) + tuple(mesh.nodes[n]) for n in node_ids], volumes


def flat_push(mesh, faces, value):
    """{node: [x, y, z]} (N) of a pressure `value` (MPa, pushing in) on `faces` when they are
    flat and look the same way, None for a round face or several: a force that keeps its
    direction while the part moves."""
    import numpy as np

    _shares, pushes, _total, _first = face_loads(mesh, faces, lambda p: np.full(len(p), 1.0))
    rows = np.array([v for v in pushes.values()], dtype=float).reshape(-1, 3)
    whole = rows.sum(axis=0)
    size = float(np.linalg.norm(whole))
    sizes = float(np.linalg.norm(rows, axis=1).sum())
    if not size or abs(np.abs(rows @ (whole / size)).sum() - sizes) > 1e-6 * sizes:
        return None
    return {n: [-value * c for c in v] for n, v in pushes.items()}


# -- heat --------------------------------------------------------------------------------------
_TRI6 = (  # Strang and Fix's 6 points: (u, v, weight)
    (0.445948490915965, 0.445948490915965, 0.111690794839005),
    (0.108103018168070, 0.445948490915965, 0.111690794839005),
    (0.445948490915965, 0.108103018168070, 0.111690794839005),
    (0.091576213509771, 0.091576213509771, 0.054975871827661),
    (0.816847572980459, 0.091576213509771, 0.054975871827661),
    (0.091576213509771, 0.816847572980459, 0.054975871827661),
)


def face_heat(mesh, faces, temperature, law):
    """The heat through element faces whose flow depends on the temperature there: faces
    [(volume id, CalculiX face number)], temperature {node: value}, law(array of temperatures)
    -> heat flow into the model per area. Returns ({node: its share}, the sum)."""
    import numpy as np

    if not faces:
        return {}, 0.0
    u, v, w = [np.array(c) for c in zip(*_TRI6)]
    t = 1.0 - u - v
    zero, one = np.zeros_like(u), np.ones_like(u)
    rows = []
    for volume, number in faces:
        vn = mesh.volumes[volume]
        ids = [vn[k] for k in CCX_TET_FACES[number - 1]]
        if len(vn) == 10:
            ids += [vn[k] for k in _TET10_MIDS[number - 1]]
        rows.append(ids)
    if len(rows[0]) == 6:
        shape = [t * (2 * t - 1), u * (2 * u - 1), v * (2 * v - 1), 4 * t * u, 4 * u * v, 4 * v * t]
        du = [1 - 4 * t, 4 * u - 1, zero, 4 * (t - u), 4 * v, -4 * v]
        dv = [1 - 4 * t, zero, 4 * v - 1, -4 * u, 4 * u, 4 * (t - v)]
    else:
        shape, du, dv = [t, u, v], [-one, one, zero], [-one, zero, one]
    shape, du, dv = np.array(shape), np.array(du), np.array(dv)  # (nodes, points)
    xyz = np.array([[mesh.nodes[n] for n in ids] for ids in rows], dtype=float)
    temps = np.array([[temperature[n] for n in ids] for ids in rows], dtype=float)
    a = np.einsum("np,fnc->fpc", du, xyz)
    b = np.einsum("np,fnc->fpc", dv, xyz)
    area = np.linalg.norm(np.cross(a, b), axis=2) * w  # (faces, points)
    flow = law(temps @ shape) * area
    shares = np.einsum("fp,np->fn", flow, shape)
    out = {}
    for ids, row in zip(rows, shares.tolist()):
        for n, value in zip(ids, row):
            out[n] = out.get(n, 0.0) + value
    return out, float(flow.sum())


def _tet10_slopes():
    """dN/d(xi, eta, zeta) of CalculiX's 10-node tetrahedron at its 10 nodes: (10, 10, 3)
    [place, node, direction]."""
    import numpy as np

    corners = np.eye(4)
    pairs = ((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3))
    places = np.vstack([corners, [(corners[i] + corners[j]) / 2.0 for i, j in pairs]])
    out = np.zeros((10, 10, 3))
    for p, volume in enumerate(places):
        by_corner = np.zeros((10, 4))  # dN/dL
        for i in range(4):
            by_corner[i, i] = 4.0 * volume[i] - 1.0
        for k, (i, j) in enumerate(pairs, 4):
            by_corner[k, i], by_corner[k, j] = 4.0 * volume[j], 4.0 * volume[i]
        out[p] = by_corner[:, 1:] - by_corner[:, :1]
    return out


def slopes(mesh, node_ids, values, cancelled=None):
    """(nodes, 3) array of how fast a nodal value changes along X, Y and Z (per mm) at the nodes
    `node_ids` (the mean of the elements that meet there), from their `values`."""
    import numpy as np

    at = {n: k for k, n in enumerate(node_ids)}
    values = np.asarray(values, dtype=float)
    points = np.array([mesh.nodes[n] for n in node_ids], dtype=float)
    rows = np.array([[at[n] for n in nodes] for nodes in mesh.volumes.values()], dtype=np.int64)
    total, count = np.zeros((len(node_ids), 3)), np.zeros(len(node_ids))
    if not len(rows):
        return total
    if rows.shape[1] == 10:
        table = _tet10_slopes()
    else:
        table = np.repeat(
            np.array([[-1.0, -1.0, -1.0], [1, 0, 0], [0, 1, 0], [0, 0, 1]])[None], 4, axis=0
        )
    for start in range(0, len(rows), 20000):
        if cancelled is not None and cancelled():
            raise Cancelled()
        part = rows[start : start + 20000]
        turn = np.einsum("pnd,enc->epdc", table, points[part])  # d(x, y, z)/d(xi, eta, zeta)
        size = np.abs(np.linalg.det(turn))
        good = size > 1e-12 * max(float(size.max()), 1e-30)
        turn[~good] = np.eye(3)  # (an element squeezed flat at a node: that place is left out)
        local = np.einsum("pnd,en->epd", table, values[part])
        slope = np.linalg.solve(turn, local[..., None])[..., 0]
        slope[~good] = 0.0
        for c in range(3):
            np.add.at(total[:, c], part.ravel(), slope[..., c].ravel())
        np.add.at(count, part.ravel(), good.astype(float).ravel())
    return total / np.maximum(count, 1.0)[:, None]


def heat_step(f, heat):
    """The step of a steady heat solve. heat (mm, mW, kelvin): "fixed" {node: temperature},
    "films" and "radiation" [(label, [(volume, face)], film or emissivity, ambient)], "sources"
    {node: mW}, "sets" {set name: (label, [nodes])} of the applied temperatures. "time" (over
    time from the initial temperatures, simulation_time.py): {"duration" s, "steps" in all,
    "every": results every so many steps}; the loads are whole from the first step on, and the
    steps are too many for a direct solver at each (the iterative one is 4 times faster)."""
    time, every = heat.get("time"), ""
    if time:
        every = ", FREQUENCY=%d" % time["every"]
        f.write("*STEP, INC=%d, AMPLITUDE=STEP\n" % (time["steps"] + 1))
        f.write("*HEAT TRANSFER, DIRECT, SOLVER=ITERATIVE CHOLESKY\n")
        f.write("%.13g,%.13g\n" % (time["duration"] / time["steps"], time["duration"]))
    else:
        f.write("*STEP, INC=500\n*HEAT TRANSFER, STEADY STATE\n1.0,1.0\n")
    if heat["fixed"]:
        f.write("*BOUNDARY\n")
        for node, value in sorted(heat["fixed"].items()):
            f.write("%d,11,11,%.13g\n" % (node, value))
    for card, face, key in (("*FILM", "F", "films"), ("*RADIATE", "R", "radiation")):
        for label, faces, value, ambient in heat[key]:
            f.write("** %s\n%s\n" % (label, card))
            for volume, number in faces:
                f.write("%d,%s%d,%.13g,%.13g\n" % (volume, face, number, ambient, value))
    if heat["sources"]:
        f.write("*CFLUX\n")
        for node, value in sorted(heat["sources"].items()):
            f.write("%d,11,%.13g\n" % (node, value))
    f.write("*NODE FILE%s\nNT\n*EL FILE%s\nHFL\n" % (every, every))
    for name in heat["sets"]:
        f.write("*NODE PRINT, NSET=%s, TOTALS=ONLY%s\nRFL\n" % (name, every))
    f.write("*END STEP\n")


def last_sets(frd):
    """The result sets of a parsed frd (FreeCAD's read_frd_result) that are the end of a step:
    a nonlinear step (contacts) writes one per increment; the last one of each step counts.
    Steps are told apart by the step number CalculiX writes, else by time going back to its
    start."""
    sets = list(frd.get("Results") or [])
    if not sets:
        return []
    out = []
    last_time = None
    for result in sets:
        t = result.get("time", 0.0)
        if out and last_time is not None and t > last_time:
            out[-1] = result  # a later increment of the same step
        else:
            out.append(result)
        last_time = t
    return out


def add_sets(sets):
    """The sum of result sets on the same nodes (displacements, stresses, strains): a linear
    model's parts solved apart (a bolt's preload, the loads)."""
    sets = [s for s in sets if s]
    if len(sets) < 2:
        return dict(sets[0]) if sets else {}
    out = dict(sets[-1])
    for key in ("disp", "stress", "strain"):
        tables = [s.get(key) or {} for s in sets]
        if not all(tables):
            continue
        count = 3 if key == "disp" else 6
        out[key] = {
            node: tuple(sum(t[node][k] for t in tables) for k in range(count))
            for node in tables[-1]
            if all(node in t for t in tables)
        }
    return out


def _of_stress(s):
    """(von Mises, the three principal stresses from the largest, the largest shear) of the stress
    at every node (xx yy zz xy xz yz); NaN where it is not known."""
    import numpy as np

    normal, shear = s[:, :3], s[:, 3:]
    pressure = normal.mean(axis=1, keepdims=True)
    vm = np.sqrt(1.5 * ((normal - pressure) ** 2).sum(axis=1) + 3.0 * (shear**2).sum(axis=1))
    bad = np.isnan(s).any(axis=1)
    t = np.where(bad[:, None], 0.0, s)
    n = len(s)
    sigma = np.empty((n, 3, 3))
    sigma[:, 0, 0], sigma[:, 1, 1], sigma[:, 2, 2] = t[:, 0], t[:, 1], t[:, 2]
    sigma[:, 0, 1] = sigma[:, 1, 0] = t[:, 3]
    sigma[:, 0, 2] = sigma[:, 2, 0] = t[:, 4]
    sigma[:, 1, 2] = sigma[:, 2, 1] = t[:, 5]
    eig = np.linalg.eigvalsh(sigma) if n else np.zeros((0, 3))
    big, mid, small = eig[:, 2].copy(), eig[:, 1].copy(), eig[:, 0].copy()
    for values in (big, mid, small):
        values[bad] = np.nan
    return vm, big, mid, small, (big - small) / 2.0


def leave_out_inside(arrays, mesh, materials):
    """What result_arrays gave, without the stress and the strain inside a lattice (the softer solid's
    are no lattice's). Where its solid skin (or another body) begins, CalculiX gives the mean of the
    two materials: there the strain is worked out again from the moves of the solid elements alone, and
    the stress from it."""
    import numpy as np

    ids = arrays["old_node_ids"]
    at = {n: k for k, n in enumerate(ids)}
    soft = np.zeros(len(ids), dtype=bool)
    left = {}  # {element: (Young's modulus, Poisson's ratio)} of the solid elements
    for row in materials:
        for element in mesh.volumes if row[4] is None else row[4]:
            if isinstance(row, Soft):
                soft[[at[n] for n in mesh.volumes[element] if n in at]] = True
            else:
                left[element] = row[1], row[2]
    edge = {n for n, inside in zip(ids, soft.tolist()) if inside}
    near = {e: mesh.volumes[e] for e in left if not edge.isdisjoint(mesh.volumes[e])}
    s, strain = arrays["stress"].copy(), arrays["strain"].copy()
    s[soft], strain[soft] = np.nan, np.nan
    by_material = {}
    for element in near:
        by_material.setdefault(left[element], []).append(element)
    total, count = np.zeros((len(ids), 12)), np.zeros(len(ids))
    for (young, poisson), elements in by_material.items():
        nodes = sorted({n for e in elements for n in near[e] if n in at})
        rows = np.array([at[n] for n in nodes])
        part = PlainMesh()
        part.nodes, part.volumes = mesh.nodes, {e: near[e] for e in elements}
        d = arrays["displacement"][rows]
        g = np.stack([slopes(part, nodes, d[:, c]) for c in range(3)], axis=1)  # d(u_c)/d(x_k)
        e = (g + g.transpose(0, 2, 1)) / 2.0
        mu = young / 2.0 / (1.0 + poisson)
        lam = young * poisson / (1.0 + poisson) / (1.0 - 2.0 * poisson)
        t = 2.0 * mu * e + lam * np.trace(e, axis1=1, axis2=2)[:, None, None] * np.eye(3)
        six = lambda m: np.stack(  # noqa: E731
            [m[:, 0, 0], m[:, 1, 1], m[:, 2, 2], m[:, 0, 1], m[:, 0, 2], m[:, 1, 2]], axis=1)
        many = np.zeros(len(ids))
        for element in elements:
            many[[at[n] for n in near[element] if n in at]] += 1.0
        total[rows] += np.hstack([six(t), six(e)]) * many[rows, None]
        count[rows] += many[rows]
    again = soft & (count > 0)
    s[again] = total[again, :6] / count[again, None]
    strain[again] = total[again, 6:] / count[again, None]
    arrays["stress"], arrays["strain"] = s, strain
    names = ("von_mises", "principal_max", "principal_med", "principal_min", "max_shear")
    arrays.update(zip(names, _of_stress(s)))
    for k, name in enumerate(names):  # (after the three moves and their length)
        known = arrays[name][~np.isnan(arrays[name])]
        arrays["stats"][8 + 2 * k : 10 + 2 * k] = [float(known.min()), float(known.max())] if known.size else [0.0, 0.0]


def result_arrays(frd, result_set, cancelled=None):
    """Everything a result object holds, worked out with numpy from one parsed result set:
    nodes numbered 1..N in the solve's node order (FreeCAD's compact_result), elements 1..M,
    and per node: displacement vectors and lengths, the stress and strain tensors, von Mises,
    the principal stresses and the largest shear, FreeCAD's Stats list."""
    import numpy as np

    disp = result_set.get("disp") or {}
    node_ids = list(disp)
    mesh_nodes = frd.get("Nodes") or {}
    order = sorted(mesh_nodes)
    new_id = {old: k for k, old in enumerate(order, 1)}
    volumes = []
    for key in ("Tetra10Elem", "Tetra4Elem"):
        table = frd.get(key) or {}
        for element in sorted(table):
            volumes.append(tuple(new_id[n] for n in table[element]))
    if cancelled is not None and cancelled():
        raise Cancelled()
    d = np.array([disp[n] for n in node_ids], dtype=float).reshape(-1, 3)
    lengths = np.sqrt((d * d).sum(axis=1))
    stress = result_set.get("stress") or {}
    strain = result_set.get("strain") or {}
    s = np.array([stress.get(n, (0.0,) * 6) for n in node_ids], dtype=float).reshape(-1, 6)
    e = np.array([strain.get(n, (0.0,) * 6) for n in node_ids], dtype=float).reshape(-1, 6)
    vm, big, mid, small, shear_max = _of_stress(s)
    n = len(node_ids)

    def lo_hi(a):
        a = np.asarray(a, dtype=float)
        if not a.size:
            return 0.0, 0.0
        return float(np.nanmin(a)), float(np.nanmax(a))

    stats = []
    for column in range(3):
        lo, hi = lo_hi(d[:, column]) if n else (0.0, 0.0)
        stats += [lo, hi]
    for values in (lengths, vm, big, mid, small, shear_max):
        stats += list(lo_hi(values))
    # (Peeq, temperature, mass flow, network pressure: none in Static Stress)
    stats += [0.0] * 8
    return {
        "nodes": [(new_id[k],) + tuple(mesh_nodes[k]) for k in order],
        "volumes": volumes,
        "node_numbers": [new_id[k] for k in node_ids],
        "old_node_ids": node_ids,
        "displacement": d,
        "lengths": lengths,
        "stress": s,
        "strain": e,
        "von_mises": vm,
        "principal_max": big,
        "principal_med": mid,
        "principal_min": small,
        "max_shear": shear_max,
        "stats": stats,
        "time": result_set.get("time", 1.0),
    }


def read_contact(path):
    """{node: (pressure, shear 1, shear 2)} (MPa) of the last contact block (CalculiX's
    *CONTACT FILE CDIS, CSTR: COPEN, CSLIP1, CSLIP2, CPRESS, CSHEAR1, CSHEAR2 at the contact's
    nodes) of an frd file, {} when it has none (FreeCAD's frd reader skips these blocks)."""
    found = {}
    current = None
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith(" -4") and line[3:].split()[:1] == ["CONTACT"]:
                current = {}
                continue
            if current is None:
                continue
            if line.startswith(" -1"):
                try:
                    node = int(line[3:13])
                    values = [float(line[13 + 12 * k : 25 + 12 * k]) for k in range(6)]
                except ValueError:
                    continue
                current[node] = (values[3], values[4], values[5])
            elif line.startswith(" -3"):
                found, current = current, None
    return found


# (C3D10's mid-edge nodes, in CalculiX's order, and the corner nodes at the ends of each edge)
_TET10_EDGES = ((4, 0, 1), (5, 1, 2), (6, 2, 0), (7, 0, 3), (8, 1, 3), (9, 2, 3))


def contact_corners(contact, volumes):
    """The pressures of `contact` (read_contact) with each corner node of a 10-node element
    given the mean of the mid-edge contact nodes next to it. CalculiX's node-to-surface
    contact loads a quadratic face mostly through its mid-edge nodes, so its corner nodes read
    a fraction of the pressure the face carries (a uniform 100 MPa reads 10-40 MPa at
    corners): the picture would be spotty. Linear elements are left as they are."""
    near = {}
    for nodes in volumes.values():
        if len(nodes) != 10:
            continue
        for mid, one, two in _TET10_EDGES:
            m = nodes[mid]
            if m not in contact:
                continue
            for corner in (nodes[one], nodes[two]):
                if corner in contact:
                    near.setdefault(corner, set()).add(m)
    out = dict(contact)
    for corner, mids in near.items():
        values = [contact[m] for m in mids]
        out[corner] = tuple(sum(v[k] for v in values) / len(values) for k in range(3))
    return out


def contact_array(contact, node_ids, points=None):
    """Per node of the result (in `node_ids` order): the contact pressure (MPa, 0 where the
    faces do not press). With `points` ({node: (x, y, z)}) a node and its twin across the
    contact (the mesh is cut there: two nodes at one place) both show the pressure at that
    place, the sum of what CalculiX gives each side: a symmetric contact is two contact
    pairs that each carry part of the load, an unsymmetric one gives only one side's."""
    import numpy as np

    own = {n: max(v[0], 0.0) for n, v in contact.items()}
    if not points:
        return np.array([own.get(n, 0.0) for n in node_ids], dtype=float)

    def place(n):
        p = points.get(n)
        return None if p is None else (round(p[0], 6), round(p[1], 6), round(p[2], 6))

    at = {}
    for n, v in own.items():
        key = place(n)
        if key is not None:
            at[key] = at.get(key, 0.0) + v
    return np.array([at.get(place(n), own.get(n, 0.0)) for n in node_ids], dtype=float)


def equivalent_strain(e):
    """von Mises equivalent strain per node from the (N, 6) strain tensors (xx, yy, zz, xy,
    xz, yz), as simulation._equivalent_strain."""
    import numpy as np

    e = np.asarray(e, dtype=float).reshape(-1, 6)
    exx, eyy, ezz, exy, exz, eyz = (e[:, k] for k in range(6))
    a = (exx - eyy) ** 2 + (eyy - ezz) ** 2 + (ezz - exx) ** 2
    b = 6.0 * (exy**2 + eyz**2 + exz**2)
    return (2.0 / 3.0) * np.sqrt((a + b) / 2.0)


def distance(a, b):
    return math.sqrt(sum((p - q) ** 2 for p, q in zip(a, b)))
