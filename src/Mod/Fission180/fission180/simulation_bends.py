# SPDX-License-Identifier: LGPL-2.1-or-later
"""Small elements on the rounded edges that parts of a Quasi-Static study run over.

A snap hook starts to climb on the rounded edge of its catch. With one or two flat pieces round that edge the
contact finds no balance there and the solve stops. The rules and the numbers: simulation_contact_core.py."""

import math

from . import shape_box
from . import simulation_contact_core as rules
from . import simulation_core as core
from . import simulation_motion_core as motion
from . import simulation_nonlinear as steps
from . import simulation_studies as studies


def rounded(face):
    """The radius (mm) of a face that rounds off an outer edge or corner; None for any other face."""
    import FreeCAD as App

    surface = face.Surface
    kind = surface.TypeId
    if kind not in ("Part::GeomCylinder", "Part::GeomToroid", "Part::GeomSphere"):
        return None
    u0, u1, v0, v1 = face.ParameterRange
    if kind == "Part::GeomCylinder" and u1 - u0 > rules.MOST_TURN:
        return None  # (a pin or a hole, not an edge)
    radius = surface.MinorRadius if kind == "Part::GeomToroid" else surface.Radius
    u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
    # (from an outer edge the middle of the bend lies inside the body)
    middle = face.valueAt(u, v) - App.Vector(face.normalAt(u, v)).normalize() * radius
    away = middle - surface.Center
    if kind != "Part::GeomSphere":
        along = App.Vector(surface.Axis) * away.dot(surface.Axis)
        away = away - along
    off = away.Length
    if kind == "Part::GeomToroid":
        off = math.hypot(off - surface.MajorRadius, along.Length)
    return radius if off < 1e-3 * radius else None


def ways(study):
    """{body name: [(least, most) per axis]} of how far each body is moved, as its movements say; None for one
    that a load or a turn can take anywhere."""
    sim, out = studies._sim(), {b.Name: [(0.0, 0.0)] * 3 for b in studies._sim().study_bodies(study)}
    end = None
    for item in sim.items(study, "all"):
        if item.Suppressed:
            continue
        data = sim.item_data(item)
        if data["category"] not in ("constraint", "load"):
            continue
        opts = core.options(data["category"], data["kind"], data["options"])
        still = data["category"] == "constraint" and data["kind"] != "prescribed_rotation"
        for body, _subs, _moved in sim.resolve_picks(item):
            if not still:
                out[body.Name] = None
            elif data["kind"] == "prescribed_translation" and out.get(body.Name):
                points = steps.item_curve(item) or motion.default_curve(motion.QUASI, end, "displacement")
                row = out[body.Name]
                for k, axis in enumerate("xyz"):
                    far = [float(opts.get(axis) or 0.0) * m for _t, m in points]
                    row[k] = (min(far + [row[k][0]]), max(far + [row[k][1]]))
    if sim.settings(study)["gravity"]["on"]:
        return {name: None for name in out}
    return out


def _round(face):
    """((centre, axis, radius, least, most) of a cylinder, whether it is a hole) of a face; None for another one."""
    if face.Surface.TypeId != "Part::GeomCylinder":
        return None
    surface = face.Surface
    u0, u1, v0, v1 = face.ParameterRange
    u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
    away = face.valueAt(u, v) - surface.Center
    away = away - surface.Axis * away.dot(surface.Axis)
    ends = sorted((face.valueAt(u, s) - surface.Center).dot(surface.Axis) for s in (v0, v1))
    return (tuple(surface.Center), tuple(surface.Axis), surface.Radius, *ends), face.normalAt(u, v).dot(away) < 0


def pressed_in(study):
    """[(the round part, the one with the hole, how much too thick in mm)] of what a movement presses in."""
    from . import simulation_motion
    from . import simulation_simplify as simplify

    pairs = [row[:2] for row in simulation_motion.pairs(study) if row[2]["type"] == "separation"]
    if not pairs:
        return []
    far, faces, out = ways(study), {}, []
    for body in {b.Name: b for pair in pairs for b in pair}.values():
        faces[body.Name] = [row for row in map(_round, simplify.shape_of(study, body).Faces) if row]
    for a, b in pairs:
        for pin, hole in ((a, b), (b, a)):
            mine, other = far.get(pin.Name), far.get(hole.Name)
            way = None
            if mine and other:
                way = [(m[0] - o[1], m[1] - o[0]) for m, o in zip(mine, other)]
            much = [
                2.0 * (p[2] - h[2])
                for p, inner in faces[pin.Name]
                for h, is_hole in faces[hole.Name]
                if not inner and is_hole and rules.pressed_in(p, h, way)
            ]
            if much:
                out.append((pin, hole, max(much)))
    return out


def _farthest(study):
    """The longest way (mm) that a Prescribed Translation moves something, there and back."""
    sim, far = studies._sim(), 0.0
    for item in sim.items(study, "constraint"):
        data = sim.item_data(item)
        if item.Suppressed or data["kind"] != "prescribed_translation":
            continue
        opts = core.options(data["category"], data["kind"], data["options"])
        way = math.hypot(*(float(opts.get(axis) or 0.0) for axis in "xyz"))
        points = steps.item_curve(item) or motion.default_curve(motion.QUASI, None, "displacement")
        far = max(far, way * sum(abs(b[1] - a[1]) for a, b in zip(points, points[1:])))
    return far


def _lasts(study, rows):
    """About how long the solve takes (seconds). rows: plan's."""
    import Part

    from . import simulation_simplify as simplify

    sim = studies._sim()
    shapes = [simplify.shape_of(study, b) for b in sim.study_bodies(study)]
    usual = sim._global_size(study, Part.makeCompound(shapes))
    nodes = core.mesh_nodes([(shape.Volume, usual) for shape in shapes])
    nodes += rules.BEND_NODES * sum(face.Area / size**2 for _body, face, size, _many in rows)
    return rules.lasts(_farthest(study), min(row[2] for row in rows), nodes)


def _own(study):
    """{(body name, element name, "" for the whole body): (size mm, label)} of the Local Mesh Controls: they
    count, and where two are on one face the smaller."""
    sim, out = studies._sim(), {}
    for item in sim.items(study, "mesh"):
        if item.Suppressed:
            continue
        size = float(core.options("mesh", "local", sim.item_data(item)["options"])["size"])
        for body, subs, _moved in sim.resolve_picks(item):
            for sub in subs:
                out[body.Name, sub] = min((size, item.Label), out.get((body.Name, sub), (math.inf, "")))
    return out


def plan(study, controlled=None):
    """The rounded edges that another body can run over: [(body, face, element size mm, whether all of them
    together take too many elements)]. controlled: a list that gets (label, size, radius) of those with a Local
    Mesh Control, which are left alone."""
    import Part

    from . import simulation_motion
    from . import simulation_simplify as simplify

    sim = studies._sim()
    pairs = [(a, b) for a, b, how in simulation_motion.pairs(study) if how["type"] == "separation"]
    if not pairs:
        return []
    shapes = {b.Name: simplify.shape_of(study, b) for b in sim.study_bodies(study)}
    usual = sim._global_size(study, Part.makeCompound(list(shapes.values())))
    moved, own, found, area = ways(study), _own(study), {}, 0.0
    for pair in pairs:
        for mine, other in (pair, pair[::-1]):
            box = shape_box.plain(shapes[other.Name])  # (never too small, as that of the drawn part is)
            whole = (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)
            ways_mine, ways_other = moved[mine.Name], moved[other.Name]
            grown = None
            if ways_mine is not None and ways_other is not None:
                seen = [
                    (ways_other[k][0] - ways_mine[k][1], ways_other[k][1] - ways_mine[k][0])
                    for k in range(3)
                ]
                grown = motion.swept(whole, seen, rules.NEAR * box.DiagonalLength)
            bare = shapes[mine.Name].copy(True, False).Faces  # (not drawn)
            for index, face in enumerate(shapes[mine.Name].Faces, 1):
                if (mine.Name, index) in found:
                    continue
                here = bare[index - 1].BoundBox
                here = (here.XMin, here.YMin, here.ZMin, here.XMax, here.YMax, here.ZMax)
                if grown is not None and not motion.boxes_meet(here, grown):
                    continue
                radius = rounded(face)
                keys = (mine.Name, ""), (mine.Name, "Face%d" % index)
                chosen = min((own[key] for key in keys if key in own), default=None)
                if chosen:
                    if radius and controlled is not None:
                        controlled.append((chosen[1], chosen[0], radius))
                    continue
                size = rules.bend_size(radius, usual) if radius else None
                if size:
                    found[mine.Name, index] = (mine, face, size)
                    area += face.Area / size**2
    return [row + (area > rules.MOST_BENDS,) for row in found.values()]


def small(study):
    """Whether rounded edges of a study get small elements."""
    return any(not row[3] for row in plan(study))


def finer(side):
    """{model face index: element size mm} for simulation._size_fields. side: a simulation_motion.Moving."""
    sim, job, out = studies._sim(), side.job, {}
    rows = [row for row in plan(job.study) if not row[3]]
    if not rows:
        return out
    model = job._model_shape.Faces
    for index, solids in sim._face_solids(job._model_shape).items():
        names = {job._owners[k - 1].Name for k in solids}
        for body, face, size, _many in rows:
            if body.Name in names and _same(model[index - 1], face):
                out[index] = min(size, out.get(index, size))
    if out:
        side.note(rules.BENDS % core.fmt(min(out.values()), 3))
    return out


def _same(one, other):
    """Whether a face of the model is one of a body, or a piece of it."""
    if one.Surface.TypeId != other.Surface.TypeId or one.Area > 1.001 * other.Area:
        return False
    u0, u1, v0, v1 = one.ParameterRange
    point = one.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
    return other.isInside(point, 1e-4, True)


def checks(study):
    """[(level, sentence)] for the pre-check."""
    out, said, controlled = [], set(), []
    for pin, hole, much in pressed_in(study):
        out.append(("error", rules.PRESSED_IN % (pin.Label, core.fmt(much, 4), hole.Label)))
    rows = plan(study, controlled)
    for label, size, radius in controlled:
        if rules.coarse_bend(radius, size) and label not in said:
            said.add(label)
            sizes = core.fmt(size, 3), core.fmt(radius / rules.BEND_PARTS, 2)
            out.append(("warning", rules.COARSE_BENDS % ((label,) + sizes)))
    for body, _face, size, many in rows:
        if many and body.Name not in said:
            said.add(body.Name)
            out.append(("warning", rules.MANY_BENDS % (body.Label, core.fmt(size, 3))))
    if rows and not rows[0][3]:
        seconds = _lasts(study, rows)
        if seconds > rules.LONG:
            out.append(("warning", rules.TAKES_LONG % rules.lasts_text(seconds)))
    return out
