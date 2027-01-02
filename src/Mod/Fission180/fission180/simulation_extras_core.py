# SPDX-License-Identifier: LGPL-2.1-or-later
"""The numbers behind the global loads, point masses and connectors of a Static Stress study
(no FreeCAD, no Qt). The document side is simulation_extras.py.

- **Global loads**: every bit of material feels a force of density x a field that is linear in
  its place: f(x) = b + A x (an acceleration in a line: b; turning about an axis: outwards with
  velocity squared, and back against an angular acceleration). `field_forces` turns it into
  forces at the mesh's nodes, exact for the element's shape functions.
- **Rigid Body Connector**: the picks move as one stiff piece with the anchor: at each node
  u = u_anchor + turn x arm, one CalculiX *EQUATION per direction, the turn being the
  movement of an extra node. Interpolation: the anchor's movement is the weighted average of
  the picks' (the equation the other way round).
- **Bolt Connector**: a round beam between the ring under the head and the ring under the nut
  (or the threaded hole's face). A beam's 12 end movements deform it in 6 independent ways
  (stretch, twist, and two ways of bending in each plane); each is one equation on an extra
  node held by one spring (CalculiX SPRING1), so the beam needs no elements of its own and the
  solid mesh no turning freedoms. The preload pulls the stretch spring through a second extra
  node (the "nut's turn"): tightened with a force first, then held where it got to.
"""

import math

from . import simulation_core as core
from .i18n import tr

STEEL = "steel"


# -- fields ----------------------------------------------------------------------------------------
def turning_field(point, axis, velocity, acceleration):
    """(A, b) of the force per mass f = b + A x (mm/s2) on a part turning about the axis through
    `point` along `axis`: velocity (rad/s) pulls every bit straight out from the axis,
    velocity2 x radius; acceleration (rad/s2, right-hand rule) leaves it behind, against the
    turn, acceleration x radius."""
    k = core.unit_vector(axis)
    w2 = float(velocity) ** 2
    alpha = [float(acceleration) * c for c in k]
    a = [[0.0] * 3 for _ in range(3)]
    for i in range(3):
        for j in range(3):
            a[i][j] = w2 * ((1.0 if i == j else 0.0) - k[i] * k[j])
    # - alpha x r
    cross = [
        [0.0, -alpha[2], alpha[1]],
        [alpha[2], 0.0, -alpha[0]],
        [-alpha[1], alpha[0], 0.0],
    ]
    for i in range(3):
        for j in range(3):
            a[i][j] -= cross[i][j]
    b = [-sum(a[i][j] * float(point[j]) for j in range(3)) for i in range(3)]
    return a, b


def field_at(field, x):
    a, b = field
    return [b[i] + sum(a[i][j] * x[j] for j in range(3)) for i in range(3)]


def add_fields(fields):
    a, b = [[0.0] * 3 for _ in range(3)], [0.0] * 3
    for fa, fb in fields:
        for i in range(3):
            b[i] += fb[i]
            for j in range(3):
                a[i][j] += fa[i][j]
    return a, b


# a rule on the tetrahedron exact to degree 3 (a parabolic shape function times a linear field)
_FIELD_POINTS = [((0.25, 0.25, 0.25, 0.25), -4.0 / 30.0)] + [
    (tuple(0.5 if i == k else 1.0 / 6.0 for i in range(4)), 9.0 / 120.0) for k in range(4)
]


def field_forces(nodes, volumes, density, field, chunk=20000, cancelled=None):
    """{node: [fx, fy, fz]} (N) of the force per mass `field` ((A, b), mm/s2) on the elements
    `volumes` ({id: node ids}); density: {element id: t/mm3}."""
    import numpy as np

    a = np.array(field[0], dtype=float)
    b = np.array(field[1], dtype=float)
    ids = sorted(nodes)
    index = {n: i for i, n in enumerate(ids)}
    xyz = np.array([nodes[n] for n in ids], dtype=float).reshape(-1, 3)
    total = np.zeros((len(ids), 3))
    for count in (4, 10):
        elements = [e for e in volumes if len(volumes[e]) == count and density.get(e)]
        for start in range(0, len(elements), chunk):
            if cancelled is not None and cancelled():
                break
            part = elements[start : start + chunk]
            conn = np.array([[index[n] for n in volumes[e]] for e in part], dtype=np.int64)
            rho = np.array([density[e] for e in part], dtype=float)
            x = xyz[conn]  # (elements, nodes, 3)
            force = np.zeros_like(x)
            for point, weight in _FIELD_POINTS:
                if count == 10:
                    shape = np.array(core.tet10_shape(point))
                    grads = np.array(core.tet10_gradients(point), dtype=float)
                else:
                    shape = np.array(point)
                    grads = np.array(
                        [[-1.0, -1.0, -1.0], [1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]], dtype=float
                    )
                jac = np.einsum("eni,nj->eij", x, grads)
                det = np.abs(np.linalg.det(jac))
                place = np.einsum("eni,n->ei", x, shape)
                f = (b + place @ a.T) * (rho * det * weight)[:, None]
                force += shape[None, :, None] * f[:, None, :]
            for k in range(3):
                total[:, k] += np.bincount(
                    conn.ravel(), weights=force[:, :, k].ravel(), minlength=len(ids)
                )
    return {n: total[i].tolist() for n, i in index.items() if total[i].any()}


# -- couplings -------------------------------------------------------------------------------------
def average_terms(nodes, points, weights, at):
    """([3 lists of (node, dof 1..3, coefficient)] for the movement at the place `at`, [3 lists]
    for the turn) of a patch of nodes taken as a whole: what forces spread over it as a remote
    force and a moment (simulation_core.distribute) work against."""
    middle = core.weighted_middle(points, weights)
    arm = [at[i] - middle[i] for i in range(3)]
    moves, turns = [], []
    for k in range(3):
        e = [1.0 if i == k else 0.0 for i in range(3)]
        moves.append(core.distribute(points, weights, e, core._cross(arm, e)))
        turns.append(core.distribute(points, weights, (0.0, 0.0, 0.0), e))

    def terms(rows):
        return [
            (n, d + 1, row[d]) for n, row in zip(nodes, rows) for d in range(3) if row[d] != 0.0
        ]

    return [terms(r) for r in moves], [terms(r) for r in turns]


def conductor(ends, places, conductance, first, element, name):
    """CalculiX lines of a bolt as a path for heat (dof 11) between two patches of nodes: a small
    brick whose two end faces have the mean temperature of the patches. ends: two {node: weight};
    places: the middles of the two; conductance: W/K; first, element: free numbers (8 nodes, 1
    element). Its heat reaches the patches' nodes by their weights."""
    axis = [b - a for a, b in zip(*places)]
    length = math.sqrt(sum(c * c for c in axis)) or 1.0
    axis = [c / length for c in axis]
    side = [0.0, 0.0, 0.0]
    side[min(range(3), key=lambda k: abs(axis[k]))] = 1.0
    u = core.unit_vector(core._cross(axis, side))
    v = core._cross(axis, u)
    h = length / 10.0  # (half its width; its conductivity makes up for the size)
    nodes, lines = [], []
    for at in places:
        for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            nodes.append(tuple(at[k] + h * (a * u[k] + b * v[k]) for k in range(3)))
    lines.append("*NODE")
    lines += ["%d,%.13g,%.13g,%.13g" % ((first + k,) + p) for k, p in enumerate(nodes)]
    lines += ["*ELEMENT,TYPE=C3D8,ELSET=%s" % name]
    lines.append(",".join(str(n) for n in [element] + list(range(first, first + 8))))
    through = conductance * 1000.0 * length / (4.0 * h * h)  # (mW/K over mm)
    lines += ["*MATERIAL,NAME=%s" % name, "*CONDUCTIVITY", "%.13g" % through]
    lines += ["*DENSITY", "1e-20", "*SPECIFIC HEAT", "1."]  # (it stores nothing)
    lines += ["*SOLID SECTION,ELSET=%s,MATERIAL=%s" % (name, name)]
    for end, weights in enumerate(ends):
        whole = sum(weights.values())
        for k in range(4):
            node = first + 4 * end + k
            shares = [(n, 11, -w / whole) for n, w in sorted(weights.items()) if w]
            lines += equation([(node, 11, 1.0)] + shares)
    lines += ["*INITIAL CONDITIONS,TYPE=TEMPERATURE"]
    return lines, [first + k for k in range(8)]


MANY_TIED = 150  # nodes: an equation over more of them is written as small sums (small_sums)
GROUP = 12  # nodes of one such sum
BRANCH = 8  # sums added up at a time


def small_sums(nodes, points, rows, blocked, first, tails=None):
    """The equations `rows` (term lists over many `nodes`, each: sum = 0, or sum + tails[r] = 0) as
    many short ones that say exactly the same: each small group of neighbouring nodes has its share
    of every sum in extra nodes, and the shares are added up in a tree. One equation over 1000 nodes
    ties each to each other, and CalculiX's solver took minutes to put such a matrix in order (a
    20 mm ring at 4 mm elements: 16 s, so 1 s, with the same result to the last digit).

    Returns (extra nodes [(number from `first` on, place)], [equations as term lists], {(node, dof)
    worked out}), or None when a group has nothing free to solve its sums for."""
    import numpy as np

    count = len(rows)
    index = {n: i for i, n in enumerate(nodes)}
    table = np.zeros((count, len(nodes), 3))
    for r, terms in enumerate(rows):
        for node, dof, coef in terms:
            table[r, index[node], dof - 1] += coef
    top = np.abs(table).max(axis=(1, 2))
    table /= top[:, None, None]
    places = np.asarray(points, dtype=float)
    groups, left = [], [np.arange(len(nodes))]
    while left:
        part = left.pop()
        if len(part) <= GROUP:
            groups.append(part)
            continue
        spread = np.ptp(places[part], axis=0)
        part = part[np.argsort(places[part][:, int(spread.argmax())], kind="stable")]
        left += [part[len(part) // 2 :], part[: len(part) // 2]]
    extra, out, used = [], [], set()

    def shares(place):
        """`count` movements of extra nodes, one per equation."""
        number = first + len(extra)
        extra.extend((number + k, tuple(place)) for k in range((count + 2) // 3))
        return [(number + r // 3, r % 3 + 1) for r in range(count)]

    level = []
    for part in groups:
        keys = [(nodes[i], d + 1) for i in part for d in range(3)]
        free = np.array([key not in blocked for key in keys])
        mine = shares(places[part].mean(axis=0))
        a = np.hstack([table[:, part, :].reshape(count, -1), -np.eye(count)])
        scale = np.abs(a[:, : len(keys)]).max()
        keys += mine
        todo, pivots = list(range(count)), []
        while todo:
            size = np.abs(a[todo][:, : len(free)]) * free
            r, pivot = np.unravel_index(int(size.argmax()), size.shape)
            if size[r, pivot] <= 1e-6 * scale:
                return None
            r = todo.pop(int(r))
            a[r] /= a[r, pivot]
            for other in range(count):
                if other != r:
                    a[other] -= a[other, pivot] * a[r]
            pivots.append((r, int(pivot)))
        for r, pivot in pivots:
            others = [c for c in np.flatnonzero(np.abs(a[r]) > 1e-14) if c != pivot]
            out.append([keys[pivot] + (1.0,)] + [keys[c] + (float(a[r, c]),) for c in others])
            used.add(keys[pivot])
        level.append(mine)
    while len(level) > BRANCH:
        above = []
        for start in range(0, len(level), BRANCH):
            some = level[start : start + BRANCH]
            whole = shares(places.mean(axis=0))
            for r in range(count):
                out.append([s[r] + (1.0,) for s in some] + [whole[r] + (-1.0,)])
            above.append(whole)
        level = above
    for r in range(count):
        tail = [(n, d, c / float(top[r])) for n, d, c in (tails[r] if tails else ())]
        out.append([s[r] + (1.0,) for s in level] + tail)
    return extra, out, used


def held_as_a_whole(nodes, points, weights, at, moves, turns, blocked=()):
    """([equations as term lists], {(node, dof) worked out}): the patch of nodes, taken as a
    whole and carried to the place `at`, does not move along `moves` nor turn about `turns`
    (0..2 each). blocked: (node, dof 1..3) a constraint holds already. The equations are solved
    for one node's movement each, which is in no other (the solver need not chase them). Raises
    core.SimulationError when the others leave nothing to hold."""
    import numpy as np

    along, about = average_terms(nodes, points, weights, at)
    rows = [along[k] for k in moves] + [about[k] for k in turns]
    column = {(n, d + 1): 3 * i + d for i, n in enumerate(nodes) for d in range(3)}
    keys = sorted(column, key=column.get)
    a = np.zeros((len(rows), len(column)))
    for r, terms in enumerate(rows):
        for node, dof, coef in terms:
            a[r, column[(node, dof)]] += coef
    a /= np.abs(a).max(axis=1, keepdims=True)
    free = np.array([key not in blocked for key in keys])
    used = []
    for r in range(len(rows)):
        size = np.abs(a[r]) * free
        pivot = int(size.argmax())
        if size[pivot] <= 1e-9:
            raise core.SimulationError(
                tr("the other constraints on its faces hold them already in one of its directions: "
                "switch that direction off, or pick other faces.")
            )
        a[r] /= a[r, pivot]
        for other in range(len(rows)):
            if other != r:
                a[other] -= a[other, pivot] * a[r]
        used.append(pivot)
    out = []
    for r, pivot in enumerate(used):
        terms = [keys[pivot] + (1.0,)]
        terms += [
            keys[c] + (float(a[r, c]),)
            for c in np.flatnonzero(np.abs(a[r]) > 1e-12)
            if c != pivot and c not in used
        ]
        out.append(terms)
    return out, {keys[c] for c in used}


def solve_equations(rows, blocked, first_choice):
    """[terms] of the equations `rows` [(label, terms)] solved for one movement each that is in
    no other of them (as held_as_a_whole): a free one of a node in `first_choice` (the mesh's),
    another node's only where a constraint holds all of those. An equation left without anything
    free says nothing and is dropped."""
    import numpy as np

    keys = sorted({(n, d) for _label, terms in rows for n, d, _c in terms})
    column = {key: c for c, key in enumerate(keys)}
    a = np.zeros((len(rows), len(keys)))
    for r, (_label, terms) in enumerate(rows):
        for node, dof, coef in terms:
            a[r, column[(node, dof)]] += coef
    free = np.array([key not in blocked and key[0] in first_choice for key in keys])
    rest = np.array([key not in blocked and key[0] not in first_choice for key in keys])
    used = {}
    for r in range(len(rows)):
        for choice in (free, rest):
            size = np.abs(a[r]) * choice
            pivot = int(size.argmax())
            if size[pivot] > 1e-9:
                break
        else:
            continue
        a[r] /= a[r, pivot]
        for other in range(len(rows)):
            if other != r:
                a[other] -= a[other, pivot] * a[r]
        used[r] = pivot
    out = []
    for r, pivot in used.items():
        others = np.flatnonzero(np.abs(a[r]) > 1e-12)
        out.append(
            [keys[pivot] + (1.0,)] + [keys[c] + (float(a[r, c]),) for c in others if c != pivot]
        )
    return out


def combine(parts):
    """[(node, dof, coefficient)] of sum(factor x terms), like terms added, near-zero ones
    dropped."""
    out = {}
    for factor, terms in parts:
        for node, dof, coef in terms:
            out[(node, dof)] = out.get((node, dof), 0.0) + factor * coef
    top = max((abs(c) for c in out.values()), default=0.0)
    return [(n, d, c) for (n, d), c in sorted(out.items()) if abs(c) > 1e-13 * top]


def equation(terms):
    """CalculiX *EQUATION lines for sum(coefficient x u) = 0; the first term is the one worked
    out from the others."""
    lines = ["*EQUATION", "%d" % len(terms)]
    fields = ["%d,%d,%.13g" % t for t in terms]
    for i in range(0, len(fields), 4):
        lines.append(",".join(fields[i : i + 4]))
    return lines


def rigid_equations(anchor, at, turn, nodes, dofs, blocked=()):
    """([equations as term lists], {(node, dof) worked out}) of picks that move as one stiff
    piece: every node follows the node `anchor` (at the place `at`) and the turn (the movement
    of the node `turn`). dofs: the directions passed on (0..2); blocked: (node, dof 1..3) a
    constraint holds or another equation works out (left alone)."""
    out, used = [], set()
    for node, point in nodes:
        if node == anchor:
            continue
        r = [point[i] - at[i] for i in range(3)]
        for k in dofs:
            if (node, k + 1) in blocked:
                continue
            i, j = (k + 1) % 3, (k + 2) % 3  # (turn x r)_k = turn_i r_j - turn_j r_i
            terms = [(node, k + 1, 1.0), (anchor, k + 1, -1.0)]
            if r[j]:
                terms.append((turn, i + 1, -r[j]))
            if r[i]:
                terms.append((turn, j + 1, r[i]))
            out.append(terms)
            used.add((node, k + 1))
    return out, used


def turn_stiffness(youngs, points, at):
    """A very soft spring (N mm / rad) on a connector's turn: nothing against the part's own
    (about E x radius3), enough that a turn nothing decides (picks all on one line) is not left
    undefined for the solver."""
    size = max((math.dist(p, at) for p in points), default=1.0) or 1.0
    return 1e-8 * float(youngs) * size**3


# -- the bolt --------------------------------------------------------------------------------------
def bolt_force(opts, diameter):
    """The preload (N): the axial force typed, or the tightening torque / (friction coefficient
    x diameter) (F = T / (K d)); 0 for none."""
    if opts.get("preload") == "axial":
        return float(opts["force"])
    if opts.get("preload") == "torque":
        return float(opts["torque"]) / (float(opts["friction"]) * float(diameter))
    return 0.0


def bolt_stiffness(youngs, poisson, diameter, length):
    """(stretch N/mm, twist N mm, bending N mm, sway N mm) of a round bar: E A / L, G J / L,
    E I / L and 12 E I / L with its shear (Timoshenko)."""
    area = math.pi * diameter**2 / 4.0
    inertia = math.pi * diameter**4 / 64.0
    shear = youngs / (2.0 * (1.0 + poisson))
    phi = 12.0 * youngs * inertia / (0.9 * shear * area * length**2)
    return (
        youngs * area / length,
        shear * 2.0 * inertia / length,
        youngs * inertia / length,
        12.0 * youngs * inertia / length / (1.0 + phi),
    )


def bolt_axes(axis):
    a = core.unit_vector(axis)
    b = core.unit_vector(core.across_axis(a))
    return a, b, core._cross(a, b)


def bolt_modes(head, nut, axis, length):
    """The six ways a bolt deforms, as term lists on the mesh's nodes: [stretch, twist, bending
    1, sway 1, bending 2, sway 2]. head, nut: average_terms of the two ends at the bolt's axis;
    axis: from the head to the nut."""
    a, b, c = bolt_axes(axis)

    def along(rows, v, factor=1.0):
        return [(factor * v[k], rows[k]) for k in range(3)]

    (uh, th), (un, tn) = head, nut
    modes = [
        combine(along(un, a) + along(uh, a, -1.0)),
        combine(along(tn, a) + along(th, a, -1.0)),
    ]
    for across, about, sign in ((b, c, 1.0), (c, b, -1.0)):
        modes.append(combine(along(tn, about, sign) + along(th, about, -sign)))
        modes.append(
            combine(
                along(tn, about, 0.5 * sign)
                + along(th, about, 0.5 * sign)
                + along(un, across, -1.0 / length)
                + along(uh, across, 1.0 / length)
            )
        )
    return modes


def bolt_result(moves, stiffness, length, diameter):
    """What the bolt carries, from its six deformations: {"axial" (N, + = pulled), "shear" (N),
    "moment" (N mm, the larger end's), "torsion" (N mm), "stress" (MPa: axial / area plus the
    bending at the skin)}."""
    k_axial, k_twist, k_bend, k_sway = stiffness
    e, t, b1, s1, b2, s2 = moves
    axial = k_axial * e
    shear = math.hypot(k_sway * s1, k_sway * s2) / length
    ends = [
        math.hypot(k_bend * b1 * s + k_sway * s1 / 2.0, k_bend * b2 * s + k_sway * s2 / 2.0)
        for s in (1.0, -1.0)
    ]
    moment = max(ends)
    area = math.pi * diameter**2 / 4.0
    return {
        "axial": axial,
        "shear": shear,
        "moment": moment,
        "torsion": k_twist * t,
        "stress": abs(axial) / area + 32.0 * moment / (math.pi * diameter**3),
    }


def spring_cards(name, element, node, dof, stiffness):
    """One spring to the ground (SPRING1) of `stiffness` on direction `dof` (1..3) of a node."""
    return [
        "*ELEMENT,TYPE=SPRING1,ELSET=%s" % name,
        "%d,%d" % (element, node),
        "*SPRING,ELSET=%s" % name,
        "%d" % dof,
        "%.12e" % stiffness,
    ]


def moves_from_dat(text, set_name, steps=1):
    """{node: [ux, uy, uz]} CalculiX printed for a node set (*NODE PRINT ... U), summed over the
    last `steps` tables."""
    tables, lines = [], (text or "").splitlines()
    head = "displacements (vx,vy,vz) for set %s" % set_name.lower()  # no-tr
    for i, line in enumerate(lines):
        if not line.strip().lower().startswith(head + " "):
            continue
        table = {}
        for follow in lines[i + 1 :]:
            parts = follow.split()
            if not parts:
                if table:
                    break
                continue
            try:
                table[int(parts[0])] = [float(v) for v in parts[1:4]]
            except ValueError:
                break
        tables.append(table)
    out = {}
    for table in tables[-steps:]:
        for node, values in table.items():
            acc = out.setdefault(node, [0.0, 0.0, 0.0])
            for k in range(3):
                acc[k] += values[k]
    return out
