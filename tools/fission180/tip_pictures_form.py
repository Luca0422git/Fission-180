# SPDX-License-Identifier: LGPL-2.1-or-later
"""The tooltip pictures of the FORM tab: tools/fission180/make_tip_pictures.sh form [picture ...].

Each is a form in the workspace itself before and after the tool, by the tool's own function
(form_modify, form_create, form_symmetry, form_utilities), with what it works on picked."""

import math

import numpy as np
import tip_pictures as tp


# -- the workspace -------------------------------------------------------------------------------
def session():
    from fission180 import form_ui

    if form_ui.current() is None:
        tp.new_design()
        form_ui.create_form()
        form_ui.current().view.thicker(tp.SCALE * tp.K * 0.8)
    return form_ui.current()


def shot(cage, picks=None, mode="Smooth", cam=None):
    """The cage as the workspace draws it, with these picks lit."""
    from fission180 import form_visit

    s = session()
    s.visit = form_visit.Visit().with_cage(cage)
    s.picks = dict({"points": [], "edges": [], "faces": []}, **(picks or {}))
    s.view.mode = mode
    s.view.look = None
    s.show()
    if cam is not None or not tp._state["camera"]:
        tp.camera(cam or "iso", fit=False)
        s.fit()
        tp._state["camera"] = True
    return tp.render()


def pair(before, after, picks=None, after_picks=None, big=None, cam="iso", mode="Smooth"):
    """Before and after, one camera on both."""
    fit_on(big if big is not None else both(before, after), cam)
    return tp.before_after(shot(before, picks, mode), shot(after, after_picks, mode))


def both(*cages):
    from fission180 import form_tools as ft

    return ft.join(*[c for c in cages if len(c.faces)])


def fit_on(cage, cam="iso"):
    shot(cage, cam=cam)


def one(cage, picks=None, cam="iso", mode="Smooth"):
    fit_on(cage, cam)
    return tp.finish(shot(cage, picks, mode))


# -- cages and what is where on them ---------------------------------------------------------------
def near(cage, kind, *place):
    p = cage.points
    middle = {"points": lambda i: p[i], "edges": lambda e: p[list(e)].mean(0),
              "faces": lambda f: p[list(cage.faces[f])].mean(0)}[kind]  # fmt: skip
    names = {"points": range(len(p)), "edges": list(cage.edges()), "faces": range(len(cage.faces))}[kind]
    return min(names, key=lambda n: float(np.linalg.norm(middle(n) - np.array(place, dtype=float))))


def where(cage, kind, test):
    p = cage.points
    if kind == "faces":
        return [f for f, c in enumerate(cage.faces) if all(test(p[i]) for i in c)]
    if kind == "edges":
        return [e for e in cage.edges() if all(test(p[i]) for i in e)]
    return [i for i in range(len(p)) if test(p[i])]


def block(faces=(4, 4, 2), size=(40, 40, 18)):
    from fission180 import form_cage as fc

    return fc.box(*size, faces)


def bumps(n=6, high=5.0):
    from fission180 import form_cage as fc

    cage = fc.sheet(48, 48, (n, n))
    points = cage.points.copy()
    for i, p in enumerate(points):
        points[i][2] = high * math.sin(i * 2.4) if max(abs(p[0]), abs(p[1])) < 23 else 0.0
    return cage.copy(points)


def ring_line(radius, z=0.0, n=48):
    a = 2 * math.pi * np.arange(n) / n
    return np.column_stack([radius * np.cos(a), radius * np.sin(a), np.full(n, z)])


def line(points, closed=False):
    from fission180 import form_create as fcr

    return fcr.Line(points, closed=closed)


def moved(cage, picks, **move):
    from fission180 import form_edit as fe

    values = dict(fe.NONE)
    for name, value in move.items():
        values[name[:-1], "xyz".index(name[-1])] = value
    return cage.copy(fe.Move(cage, picks, fe.frame(cage, picks, fe.WORLD)).points(values))


# -- CREATE --------------------------------------------------------------------------------------------
def _shape(name, make, cam="iso"):
    @tp.picture("form_%s.png" % name)
    def picture():
        return one(make(), cam=cam)

    return picture


def _create():
    from fission180 import form_create, form_pipe

    return form_create, form_pipe


_shape("box", lambda: _create()[0].box(44, 34, 26, (3, 2, 2)))
_shape("plane", lambda: _create()[0].plane(50, 40, (5, 4)))
_shape("cylinder", lambda: _create()[0].cylinder(30, 36, (8, 3)))
_shape("sphere", lambda: _create()[0].sphere(40, (8, 6)))
_shape("torus", lambda: _create()[0].torus(44, 16, (10, 6)))
_shape("quadball", lambda: _create()[0].quadball(40, 3))
_shape("pipe", lambda: _create()[1].pipe(
    [line([(-26, 0, 0), (0, 0, 0)]), line([(0, 0, 0), (20, -18, 0)]), line([(0, 0, 0), (16, 20, 14)])], 11))  # fmt: skip
_shape("extrude", lambda: _create()[0].extrude(
    line([(x, 7 * math.sin(x / 7.0), 0) for x in np.linspace(-26, 26, 60)]), [(24, 0, 3)], (0, 0, 1)))  # fmt: skip
_shape("revolve", lambda: _create()[0].revolve(
    line([(14 + 6 * math.sin(z / 6.0), 0, z) for z in np.linspace(0, 42, 50)]), (0, 0, 0), (0, 0, 1)))  # fmt: skip
_shape("sweep", lambda: _create()[0].sweep(
    line([(-26, 9 * math.cos(a), 9 * math.sin(a)) for a in np.linspace(0, math.pi, 30)]),
    line([(x, 0, 9 * math.sin(x / 9.0)) for x in np.linspace(-26, 26, 50)])))  # fmt: skip
_shape("loft", lambda: _create()[0].loft(
    [line(ring_line(18), True), line(ring_line(9, 20), True), line(ring_line(14, 38), True)], 8, 6))  # fmt: skip


@tp.picture("form_face.png")
def face():
    from fission180 import form_create

    cage = form_create.plane(40, 40, (2, 2))
    new, after = form_create.face(cage, [2, 5, (44, 4, 12), (42, -22, 12)])
    return pair(cage, new, {"points": [2, 5]}, after)


# -- MODIFY ----------------------------------------------------------------------------------------------
def _tool(name, make, cam="iso"):
    """make() -> (before, its picks, after, its picks)."""

    @tp.picture("form_%s.png" % name)
    def picture():
        before, picks, after, then = make()
        return pair(before, after, picks, then, cam=cam)

    return picture


def _mod():
    from fission180 import form_modify

    return form_modify


def _edit():
    cage = block((4, 4, 2))
    faces = [near(cage, "faces", 5, -5, 9), near(cage, "faces", 5, 5, 9)]
    return cage, {"faces": faces}, moved(cage, {"faces": faces}, movez=22), {"faces": faces}


def _middle_edges(cage):
    return where(cage, "edges", lambda p: abs(p[0]) < 1e-6 and p[2] > 8.9)


def _lid(cage):
    return where(cage, "edges", lambda p: p[2] > 8.9 and max(abs(p[0]), abs(p[1])) > 19.9)


def _with(function, cage, edges, *more):
    new, after = function(cage, edges, *more)
    return cage, {"edges": edges}, new, after


_tool("edit_form", _edit)
_tool("insert_edge", lambda: _with(_mod().insert_edge, *(lambda c: (c, _middle_edges(c)))(block((2, 4, 2)))))
_tool("crease", lambda: _with(_mod().crease, *(lambda c: (c, _lid(c)))(block())))
_tool("bevel_edge", lambda: _with(_mod().bevel_edge, *(lambda c: (c, _middle_edges(c)))(block((2, 4, 2)))))
_tool("slide_edge", lambda: _with(_mod().slide_edge, *(lambda c: (c, _middle_edges(c)))(block((2, 4, 2)))))


def _scan():
    """A lumpy stone as a mesh of triangles."""
    import numpy as np

    from fission180 import form_brush, form_create, form_subdiv

    cage = form_create.quadball(60, 5)
    for place, size, by in (([0, 0, 30], 40, [4, 0, 10]), ([30, 0, 0], 40, [8, 4, 0]), ([0, -30, 5], 34, [0, 6, 2])):
        cage = form_brush.run(cage, "grab", [place], size, by=by)[0]
    fine = form_subdiv.Refined(cage, 1)
    rough = fine.points * (1 + 0.012 * np.random.default_rng(3).standard_normal(len(fine.points)))[:, None]
    q = fine.quads
    return rough, np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])


@tp.picture("form_wrap_mesh.png")
def wrap_mesh():
    from fission180 import form_cage, form_wrap

    points, sides = _scan()
    before, after = form_cage.Cage(points, sides.tolist()), form_wrap.wrap(points, sides, faces=110)[0]
    fit_on(after)
    return tp.before_after(shot(before, mode="Box"), shot(after))


@tp.picture("form_analysis.png")
def analysis():
    from fission180 import form_analysis_ui, form_brush, form_create, form_modify_edges

    sheet = form_create.plane(60, 44, (9, 7))
    cage = form_modify_edges.thicken(sheet, 5.0)
    cage = cage[0] if isinstance(cage, tuple) else cage
    top = float(cage.points[:, 2].max())
    cage = form_brush.run(cage, "inflate", [[-14, -6, top], [12, 8, top]], 26, 100, turned=True)[0]
    s = session()
    fit_on(cage)
    before = shot(cage)
    s.analysis = form_analysis_ui.Watch(s, "Thickness", 3.0)
    try:
        after = shot(cage)
    finally:
        s.analysis.stop()
        s.analysis = None
    return tp.before_after(before, after)


def _sculpt():
    from fission180 import form_brush

    before = block((8, 8, 5))
    top = float(before.points[:, 2].max())
    wide = float(before.points[:, 0].max())
    after = form_brush.run(before, "grab", [[0, 0, top]], 1.5 * wide, by=[0, 0, 0.55 * wide])[0]
    path = [[-0.6 * wide, -0.55 * wide, top], [0.5 * wide, -0.6 * wide, top]]
    after = form_brush.run(after, "inflate", path, 0.7 * wide, 100, turned=True, times=2)[0]
    return before, {}, after, {}


_tool("sculpt", _sculpt)


@tp.picture("form_un_crease.png")
def un_crease():
    cage = block()
    edges = _lid(cage)
    creased = _mod().crease(cage, edges)[0]
    return pair(creased, cage, {"edges": edges}, {"edges": edges})


def _subdivide():
    cage = block((3, 3, 1))
    picks = [near(cage, "faces", 0, 0, 9)]
    new, after = _mod().subdivide(cage, picks, 2, 2)
    return cage, {"faces": picks}, new, after


_tool("subdivide", _subdivide)


def _insert_point():
    cage = block((3, 3, 1))
    spots = [(near(cage, "edges", 0, y, 9), 0.5) for y in (-6.67, 6.67)]
    new, after = _mod().insert_point(cage, spots)
    return cage, {"edges": [e for e, _t in spots]}, new, after


_tool("insert_point", _insert_point)


def _two_tubes(gap=14.0):
    from fission180 import form_create, form_tools

    low = form_create.cylinder(26, 14, (8, 1))
    high = low.copy(low.points + (0, 0, 14 + gap))
    return form_tools.join(low, high), [i for i in range(len(low.points))]


def _rims(cage, low, high):
    return ([e for e in cage.rim() if all(abs(cage.points[p][2] - low) < 1e-6 for p in e)],
            [e for e in cage.rim() if all(abs(cage.points[p][2] - high) < 1e-6 for p in e)])  # fmt: skip


def _merge():
    cage, _low = _two_tubes()
    one_, two = _rims(cage, 14, 28)
    new, after = _mod().merge_edge(cage, one_, two)
    return cage, {"edges": one_ + two}, new, after


def _bridge():
    cage, _low = _two_tubes(20)
    one_, two = _rims(cage, 14, 34)
    new, after = _mod().bridge(cage, {"edges": one_}, {"edges": two}, 2)
    return cage, {"edges": one_ + two}, new, after


_tool("merge_edge", _merge)
_tool("bridge", _bridge)


def _open_block():
    from fission180 import form_modify

    cage = block((4, 4, 2))
    return form_modify.delete(cage, [near(cage, "faces", x, y, 9) for x in (-5, 5) for y in (-5, 5)])[0]


def _fill():
    cage = _open_block()
    rim = cage.rim()
    new, after = _mod().fill_hole(cage, rim[0])
    return cage, {"edges": rim}, new, after


_tool("fill_hole", _fill)


def _erase():
    cage = block((5, 5, 2))
    faces = where(cage, "faces", lambda p: p[2] > 8.9 and max(abs(p[0]), abs(p[1])) < 12.1)
    points = cage.points.copy()
    for i in where(cage, "points", lambda p: p[2] > 8.9 and max(abs(p[0]), abs(p[1])) < 4.1):
        points[i][2] += 10 * math.sin(3.0 * i)
    cage = cage.copy(points)
    new, after = _mod().erase_and_fill(cage, faces)
    return cage, {"faces": faces}, new, after


_tool("erase_fill", _erase)


def _weld():
    cage = block((4, 4, 1))
    picks = [near(cage, "points", 0, -10, 9), near(cage, "points", 10, -10, 9)]
    new, after = _mod().weld_vertices(cage, picks)
    return cage, {"points": picks}, new, after


_tool("weld_vertices", _weld)


def _unweld():
    cage = block((4, 4, 1))
    edges = [near(cage, "edges", 0, y, 9) for y in (-5, 5)]
    new, after = _mod().unweld_edges(cage, edges)
    p = new.points.copy()
    slit = {i for e in after["edges"] for i in e}
    for i in slit:
        beside = [f for f in new.faces if i in f]
        side = np.mean([p[list(f)].mean(0)[0] for f in beside])
        ends = [q for q in range(len(p)) if q != i and np.linalg.norm(new.points[q] - new.points[i]) < 1e-9]
        if ends:
            p[i][0] += 4.0 if side > 0 else -4.0
    return cage, {"edges": edges}, new.copy(p), after


_tool("unweld_edges", _unweld)


def _smooth():
    cage = bumps()
    faces = list(range(len(cage.faces)))
    new = cage
    for _ in range(3):
        new = _mod().smooth(new, faces, 1.0)[0]
    return cage, {}, new, {}


_tool("smooth", _smooth)


def _flatten():
    cage = bumps(4, 7)
    points = where(cage, "points", lambda p: max(abs(p[0]), abs(p[1])) < 13)
    new, after = _mod().flatten(cage, points, "plane", ((0, 0, 0), (0, 0, 1)))
    return cage, {"points": points}, new, after


_tool("flatten", _flatten)


def _straighten():
    from fission180 import form_create

    cage = form_create.plane(48, 30, (6, 3))
    points = [i for i, p in enumerate(cage.points) if p[1] < -14]
    crooked = cage.points.copy()
    for k, i in enumerate(points):
        crooked[i][1] += (6, -4, 5, -5, 4, -6, 3)[k]
    cage = cage.copy(crooked)
    new, after = _mod().straighten(cage, points, "line", ((0, -15, 0), (1, 0, 0)))
    return cage, {"points": points}, new, after


_tool("straighten", _straighten)


def _cylindrify():
    from fission180 import form_modify

    cage = block((2, 2, 4), (24, 24, 44))
    cage = form_modify.delete(cage, where(cage, "faces", lambda p: abs(p[2]) > 21.9))[0]
    faces = list(range(len(cage.faces)))
    points = cage.points * (1.25, 0.85, 1.0)
    cage = cage.copy(points)
    new, after = _mod().cylindrify(cage, faces)
    return cage, {"faces": faces}, new, after


_tool("cylindrify", _cylindrify)


def _pull():
    from fission180 import form_create, form_modify

    cage = form_create.plane(36, 36, (5, 5))
    cage = cage.copy(cage.points + (0, 0, 26))
    ball = form_create.quadball(52, 6)
    ball = ball.copy(ball.points - (0, 0, 14))
    tris = [(f[0], f[i], f[i + 1]) for f in ball.faces for i in (1, 2)]
    points = list(range(len(cage.points)))
    new = form_modify.pull(cage, points, form_modify.Triangles(ball.points, tris))[0]
    from fission180 import form_tools

    return form_tools.join(cage, ball), {"points": points}, form_tools.join(new, ball), {"points": points}


_tool("pull", _pull)


def _match():
    from fission180 import form_create

    cage = form_create.cylinder(28, 22, (8, 2))
    rim = [e for e in cage.rim() if all(cage.points[p][2] > 10 for p in e)]
    high = max(cage.points[:, 2])
    a = np.linspace(0, 2 * math.pi, 97)
    curve = np.column_stack([21 * np.cos(a), 15 * np.sin(a), high + 6 + 5 * np.cos(2 * a)])
    new, after = _mod().match(cage, rim, curve)
    return cage, {"edges": rim}, new, after


_tool("match", _match)


def _interpolate():
    cage = block((2, 2, 2), (36, 36, 30))
    new = _mod().interpolate(cage)[0]
    return cage, {"points": list(range(len(cage.points)))}, new, {"points": list(range(len(new.points)))}


@tp.picture("form_interpolate.png")
def interpolate():
    before, picks, after, then = _interpolate()
    fit_on(both(before, after))
    return tp.before_after(shot(before, picks, "Control Frame"), shot(after, then))


def _thicken():
    from fission180 import form_create

    cage = form_create.plane(46, 40, (4, 4))
    points = cage.points.copy()
    points[:, 2] = 0.03 * points[:, 0] ** 2
    cage = cage.copy(points)
    new = _mod().thicken(cage, -5.0)[0]
    return cage, {}, new, {}


_tool("thicken", _thicken)


def _freeze():
    cage = block((5, 4, 2))
    faces = where(cage, "faces", lambda p: p[2] > 8.9 and p[0] < -3.9)
    new = _mod().freeze(cage, faces=faces)[0]
    return cage, {"faces": faces}, new, {}


_tool("freeze", _freeze)


@tp.picture("form_un_freeze.png")
def un_freeze():
    before, picks, after, _then = _freeze()
    return pair(after, before, picks, {})


def _delete():
    cage = block((4, 4, 2))
    faces = [near(cage, "faces", x, y, 9) for x in (-5, 5) for y in (-5, 5)]
    return cage, {"faces": faces}, _mod().delete(cage, faces)[0], {}


_tool("delete", _delete)


# -- SYMMETRY ------------------------------------------------------------------------------------------------
MIRROR = {"kind": "mirror", "origin": [0, 0, 0], "normal": [1, 0, 0]}


def symmetrical(cage):
    out = cage.copy()
    out.symmetry = [dict(MIRROR, on=[cage.points[0].tolist()])]
    return out


@tp.picture("form_mirror_internal.png")
def mirror_internal():
    cage = symmetrical(block((4, 3, 2)))
    face_ = near(cage, "faces", 15, 0, 9)
    return pair(cage, moved(cage, {"faces": [face_]}, movez=16), {"faces": [face_]}, {"faces": [face_]})


@tp.picture("form_circular_internal.png")
def circular_internal():
    from fission180 import form_create

    cage = form_create.cylinder(40, 12, (12, 1), ends="open")
    cage = _mod().fill_hole(cage, [e for e in cage.rim() if cage.points[e[0]][2] > 6][0], "star")[0]
    side = [f for f, c in enumerate(cage.faces) if len(c) == 4]
    cage = cage.copy()
    cage.symmetry = [{"kind": "circular", "origin": [0, 0, 0], "axis": [0, 0, 1], "count": 6,
                      "on": [cage.points[0].tolist()]}]  # fmt: skip
    face_ = min(side, key=lambda f: cage.points[list(cage.faces[f])].mean(0) @ (-0.7, 1.0, 0))
    out = cage.points[list(cage.faces[face_])].mean(0)
    out = out / np.linalg.norm(out) * 10
    return pair(cage, moved(cage, {"faces": [face_]}, movex=out[0], movey=out[1]),
                {"faces": [face_]}, {"faces": [face_]})  # fmt: skip


@tp.picture("form_mirror_duplicate.png")
def mirror_duplicate():
    from fission180 import form_symmetry

    cage = block((3, 4, 2), (30, 40, 18))
    cage = cage.copy(cage.points + (15, 0, 0))
    cage = _mod().delete(cage, where(cage, "faces", lambda p: p[0] < 0.1))[0]
    cage = moved(cage, {"faces": [near(cage, "faces", 25, 0, 9)]}, movez=9)
    return pair(cage, form_symmetry.mirror_duplicate(cage, (0, 0, 0), (1, 0, 0))[0])


@tp.picture("form_circular_duplicate.png")
def circular_duplicate():
    from fission180 import form_symmetry

    cage = block((2, 2, 1), (18, 12, 10))
    cage = cage.copy(cage.points + (20, 0, 0))
    return pair(cage, form_symmetry.circular_duplicate(cage, (0, 0, 0), (0, 0, 1), 6)[0])


@tp.picture("form_clear_symmetry.png")
def clear_symmetry():
    cage = symmetrical(block((4, 3, 2)))
    face_ = near(cage, "faces", 15, 0, 9)
    alone = cage.copy()
    alone.symmetry = []
    return pair(moved(cage, {"faces": [face_]}, movez=14), moved(alone, {"faces": [face_]}, movez=14),
                {"faces": [face_]}, {"faces": [face_]})  # fmt: skip


@tp.picture("form_isolate_symmetry.png")
def isolate_symmetry():
    from fission180 import form_symmetry

    cage = symmetrical(block((6, 5, 2)))
    face_ = near(cage, "faces", 10, 0, 9)
    made = form_symmetry.isolate(cage, {"faces": [face_]})
    made = made[0] if isinstance(made, tuple) else made
    return pair(cage, moved(made, {"faces": [face_]}, movez=14), {"faces": [face_]}, {"faces": [face_]})


# -- UTILITIES, FINISH -------------------------------------------------------------------------------------------
@tp.picture("form_display_modes.png")
def display_modes():
    cage = moved(block((2, 2, 2), (34, 34, 26)), {"points": [near(block((2, 2, 2), (34, 34, 26)),
                                                                 "points", 0, 0, 13)]}, movez=12)  # fmt: skip
    fit_on(cage)
    return tp.side_by_side([shot(cage, {}, "Box"), shot(cage, {}, "Control Frame"), shot(cage)],
                           ["Box", "Control Frame", "Smooth"])  # fmt: skip


@tp.picture("form_repair_body.png")
def repair_body():
    from fission180 import form_utilities

    cage = block((4, 4, 2))
    stars = [i for i, near_ in enumerate(cage.neighbours()) if len(near_) != 4]
    _ = form_utilities
    return one(cage, {"points": stars})


@tp.picture("form_make_uniform.png")
def make_uniform():
    from fission180 import form_utilities

    cage = block((4, 4, 2))
    points = cage.points.copy()
    points[:, 0] = np.sign(points[:, 0]) * (abs(points[:, 0]) / 20) ** 3 * 20 + 4 * (abs(points[:, 0]) < 1)
    cage = cage.copy(points)
    return pair(cage, form_utilities.uniform(cage))


@tp.picture("form_convert.png")
def convert():
    cage = _create()[0].quadball(40, 2)
    fit_on(cage)
    before = shot(cage, {}, "Box")
    return tp.before_after(before, shot(cage), ("Mesh", "Form"))


@tp.picture("form_better_performance.png")
def better_performance():
    cage = _create()[0].quadball(40, 6)
    fit_on(cage)
    fine = shot(cage)
    session().view.quick = True
    try:
        return tp.before_after(fine, shot(cage), ("Off", "On"))
    finally:
        session().view.quick = False


def clay():
    """A little mouse."""
    cage = block((3, 4, 2), (34, 56, 18))
    back = [i for i, p in enumerate(cage.points) if p[2] > 8.9 and 5 < p[1] < 20]
    cage = moved(cage, {"points": back}, movez=12)
    front = [i for i, p in enumerate(cage.points) if p[1] < -27]
    cage = moved(cage, {"points": front}, scalex=0.75, movez=-1)
    low = where(cage, "edges", lambda p: p[2] < -8 and (abs(p[0]) > 12 or abs(p[1]) > 27))
    return _mod().crease(cage, low)[0]


@tp.picture("form_create.png")
def create():
    return pair(block((3, 4, 2), (34, 56, 18)), clay())


@tp.picture("form_finish.png")
def finish():
    from fission180 import form_ui

    cage = clay()
    fit_on(cage)
    before = shot(cage)
    s = form_ui.current()
    from fission180 import form_draft

    form_draft.write(s.draft, s.visit)
    s.text = s.draft.Visit
    form_ui.finish_form()
    tp.settle()
    after = tp.render()
    return tp.before_after(before, after, ("Form", "Body"))


