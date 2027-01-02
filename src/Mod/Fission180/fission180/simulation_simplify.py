# SPDX-License-Identifier: LGPL-2.1-or-later
"""SIMPLIFY of a simulation study: holes, rounds and other small features (and any face) taken
off the bodies for the study only; the design stays as it is (Fusion's Remove Features and
Remove Faces; docs/fission180/parity/simulation.md, "Simplify"). Whole bodies are left out with
the study's own list of bodies (SimBodies, Study Materials > In Study).

What is taken off is kept in one item of the study (category "simplify"): its References are
steps of the design (the step, "") and faces (the body, "Face7"), so they follow design edits
like a load's picks; simulation.items() leaves this item out unless asked for it. shape_of()
heals the body without those faces (delete.heal, the code of the design's Delete Face), and
simulation.py asks it for every shape it meshes or measures. Picks stay on the design's faces;
elements() finds the same face on the simplified body."""

import FreeCAD as App

from . import bodies, shape_id, warn
from . import simulation_core as core
from . import simulation_primitives as primitives
from .i18n import tjoin, tr, trn

CATEGORY = "simplify"
MANY_FACES = 5000  # (faces of a body a step's own faces are still looked for in)
_KEPT = {}  # {key: (healed local shape, [names it could not take off])}


def _sim():
    from . import simulation

    return simulation


# -- the item ---------------------------------------------------------------------------------------
def item_of(study):
    """The study's Simplify item, or None."""
    found = _sim().items(study, CATEGORY)
    return found[0] if found else None


def set_picks(study, refs, replaced=None):
    """Take `refs` off for this study: [(step, "")] and [(body, "Face3")]; none: nothing is.
    `replaced`: its Replace with Primitives ([{"bodies", "shape", "axis", "size"}]; None: as
    they are). Returns the item (None when it went)."""
    sim = _sim()
    item = item_of(study)
    refs = list(refs or [])
    rows = primitives.clean(replaced) if replaced is not None else rows_of(item)
    doc = study.Document
    for row in rows:
        refs += [(doc.getObject(n), "") for n in row["bodies"] if doc.getObject(n) is not None]
    if not refs:
        if item is not None:
            sim.delete_item(item)
        return None
    opts = {"primitives": rows}
    if item is None:
        return sim.add_item(study, CATEGORY, CATEGORY, refs, opts, label="Simplify")  # no-tr (the design keeps it)
    return sim.update_item(item, refs=refs, opts=opts, suppressed=False)


def picked(item):
    """[(step, "")] and [(body, "Face3")] the item takes off (set_picks' own form)."""
    if item is None:
        return []
    steps, faces, _gone = picks(item)
    return [(s, "") for s in steps] + faces


def rows_of(item):
    """The item's replacements whose bodies are still there."""
    if item is None:
        return []
    out = []
    for row in primitives.clean(_sim().item_data(item)["options"].get("primitives")):
        names = [n for n in row["bodies"] if bodies.has_solid(item.Document.getObject(n))]
        if names:
            out.append(dict(row, bodies=names))
    return out


def replacements(study):
    """The study's replacements ([] while Simplify is suppressed)."""
    item = item_of(study)
    return [] if item is None or item.Suppressed else rows_of(item)


def replacement_of(study, body):
    """The replacement a body is in, or None."""
    for row in replacements(study):
        if body is not None and body.Name in row["bodies"]:
            return row
    return None


def gone_bodies(study):
    """The names of the bodies another body's primitive stands for in the study."""
    return {name for row in replacements(study) for name in row["bodies"][1:]}


def primitive(doc, row):
    """The solid of a replacement, in design coordinates."""
    return primitives.solid(
        [bodies.global_shape(doc.getObject(n), copy=False) for n in row["bodies"]], row
    )


def words_of(doc, row):
    return primitives.describe([doc.getObject(n).Label for n in row["bodies"]], row)


def steps_of(body):
    """The steps of a body that can be taken off: every one but its first."""
    from . import pattern

    try:
        found = pattern.body_history(body)
    except Exception:
        return []
    return [s for s in found[1:] if not getattr(s, "Suppressed", False)]


def picks(item):
    """([steps], [(body, "Face3")], how many are gone from the design) of the item."""
    steps, faces, gone = [], [], 0
    for obj, names, _moved in _sim().resolve_picks(item):
        if not names:
            gone += 1
        elif names == [""]:
            if not bodies.is_body(obj):  # (a body: Replace with Primitives, rows_of)
                steps.append(obj)
        else:
            faces += [(obj, n) for n in names]
    return steps, faces, gone


def step_faces(step, body):
    """The names of the faces of the body that `step` made."""
    from . import pattern

    shape = _sim()._local_shape(body)
    try:
        found = pattern.faces_made_by(step, shape, limit=MANY_FACES)
    except Exception:
        return []
    index = {f.hashCode(): i for i, f in enumerate(shape.Faces, 1)}
    names = ["Face%d" % index[f.hashCode()] for f in found if f.hashCode() in index]
    return names if len(names) < len(shape.Faces) else []


def plan(study):
    """{body name: (body, [face names], [(what, [face names])])} of what the study takes off;
    the groups say what each face is for (a step's label, "Face 7")."""
    item = item_of(study)
    if item is None or item.Suppressed:
        return {}
    steps, faces, _gone = picks(item)
    return plan_of(steps, faces)


def plan_of(steps, faces):
    out = {}

    def add(body, what, names):
        _body, all_names, groups = out.setdefault(body.Name, (body, [], []))
        groups.append((what, list(names)))
        all_names += [n for n in names if n not in all_names]

    for step in steps:
        body = bodies.body_of(step)
        if body is not None:
            add(body, step.Label, step_faces(step, body))
    for obj, name in faces:
        body = obj if bodies.is_body(obj) else bodies.body_of(obj)
        if body is not None:
            add(body, tr("Face {number}", number=name[4:]), [name])
    return out


def key(study):
    """What the simplified shapes depend on besides the bodies' own (() when nothing is taken
    off)."""
    return tuple(
        (name, tuple(sorted(found))) for name, (_b, found, _g) in sorted(plan(study).items())
    ) + tuple(
        (
            tuple(r["bodies"]),
            r["shape"],
            r["axis"],
            tuple(r["size"]),
            # (the other bodies it stands for are not among the study's: their shapes count too)
            _sim()._geometry_key([study.Document.getObject(n) for n in r["bodies"]], 0.0),
        )
        for r in replacements(study)
    )


# -- the shapes -------------------------------------------------------------------------------------
def healed(shape, names):
    """(the shape without its faces `names`, [names it could not take off])."""
    from . import delete

    names = list(names)
    if not names:
        return shape, []
    if len(names) >= len(shape.Faces):
        return shape, names
    try:
        return delete._heal(shape, [shape.getElement(n) for n in names]), []
    except delete.DeleteError:
        pass
    # one by one: what can go goes, the rest is named
    left, bad = shape, []
    for group in delete.groups([shape.getElement(n) for n in names]):
        now = [f for face in group for f in _same_faces(face, left)]
        try:
            left = delete._heal(left, now) if now else left
        except delete.DeleteError:
            bad += [n for n in names if any(shape.getElement(n).isSame(f) for f in group)]
    return left, bad


def _same_faces(face, shape):
    """The faces of `shape` that lie on `face` (it changed only where others were taken off)."""
    import Part

    sim = _sim()
    box = face.BoundBox
    box.enlarge(sim.GEOMETRY_TOL * 10)
    out = []
    for other in shape.Faces:
        if box.intersect(other.BoundBox) and all(
            face.distToShape(Part.Vertex(p))[0] <= sim.GEOMETRY_TOL
            for p in sim._probe_points(other)
        ):
            out.append(other)
    return out


def _local(body, names):
    """healed() of a body's own shape, remembered (the last 16)."""
    shape = _sim()._local_shape(body)
    box = shape.BoundBox
    at = (
        body.Document.Name,
        body.Name,
        shape_id.of(shape),
        tuple(round(v, 6) for v in (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)),
        tuple(sorted(names)),
    )
    made = _KEPT.get(at)  # (a design may be closed meanwhile, which empties it: let_go)
    if made is None:
        if len(_KEPT) >= 16:
            _KEPT.pop(next(iter(_KEPT)))
        made = _KEPT[at] = healed(shape, names)
    return made


def shape_of(study, body):
    """The body as the study has it, in design coordinates, to read only: without what
    Simplify takes off, or the primitive that stands for it."""
    row = replacement_of(study, body)
    if row is not None:
        return primitive(study.Document, row)
    entry = plan(study).get(body.Name)
    if entry is None:
        return bodies.global_shape(body, copy=False)
    return _placed(body, _local(body, entry[1])[0])


def taken_off(study):
    """{body name: the body as the study has it} of the bodies Simplify takes something off."""
    return {name: shape_of(study, entry[0]) for name, entry in plan(study).items()}


def _placed(body, local):
    out = local.copy(False)
    place = body.getGlobalPlacement()
    if not place.isIdentity():
        out.transformShape(place.toMatrix(), True)
    return out


def failures(study_plan):
    """[(body, [what could not be taken off])] of a plan (its steps' and faces' names)."""
    out = []
    for body, names, groups in study_plan.values():
        bad = set(_local(body, names)[1])
        words = [what for what, found in groups if not found or bad & set(found)]
        if words:
            out.append((body, words))
    return out


def elements(study, obj, element, kind):
    """The elements of the simplified body that a picked face, edge or corner of the design's
    body is now: itself where nothing changed; a face that grew over a hole taken off is found
    by the picked face's own points; [] when it was taken off."""
    import Part

    body = obj if bodies.is_body(obj) else bodies.body_of(obj)
    entry = plan(study).get(body.Name) if body is not None else None
    if entry is None and replacement_of(study, body) is None:
        return [element]
    sim = _sim()
    tol = sim.GEOMETRY_TOL
    shape = shape_of(study, body)
    rows = {"faces": shape.Faces, "edges": shape.Edges, "vertices": shape.Vertexes}.get(kind, [])
    if kind == "faces":
        points = lambda e: sim._probe_points(e)  # noqa: E731
    elif kind == "edges":
        points = lambda e: [  # noqa: E731
            e.valueAt(e.FirstParameter + (e.LastParameter - e.FirstParameter) * t)
            for t in (0.2, 0.5, 0.8)
        ]
    else:
        points = lambda e: [e.Point]  # noqa: E731
    lies = lambda a, b: all(  # noqa: E731
        b.distToShape(Part.Vertex(p))[0] <= tol for p in points(a)
    )
    box = element.BoundBox
    box.enlarge(tol * 10)
    near = [e for e in rows if box.intersect(e.BoundBox)]
    return [e for e in near if lies(element, e) or lies(e, element)]


# -- finding small features -------------------------------------------------------------------------
def small_faces(shape, size):
    """The names of the round faces no wider than `size` (a hole's, a boss's or a round's
    diameter) and of the faces only they touch: a blind hole's floor, a counterbore's ring."""
    faces = shape.Faces
    found = set()
    for i, face in enumerate(faces, 1):
        surface = face.Surface
        radius = getattr(surface, "MinorRadius", None) or getattr(surface, "Radius", None)
        if radius is not None and 2.0 * float(radius) <= size * (1 + 1e-9):
            found.add(i)
    if not found or len(found) == len(faces):
        return []
    beside = {i: set() for i in range(1, len(faces) + 1)}
    by_edge = {}
    for i, face in enumerate(faces, 1):
        for edge in face.Edges:
            by_edge.setdefault(edge.hashCode(), set()).add(i)
    for owners in by_edge.values():
        for i in owners:
            beside[i] |= owners - {i}
    grown = True
    while grown:
        more = {i for i in beside if i not in found and beside[i] and beside[i] <= found}
        found |= more
        grown = bool(more)
    if len(found) == len(faces):
        return []
    return ["Face%d" % i for i in sorted(found)]


def find_small(body, size):
    """[face names] of the body's small round features that can be taken off."""
    shape = _sim()._local_shape(body)
    names = small_faces(shape, size)
    if not names:
        return []
    bad = set(_local(body, names)[1])
    return [n for n in names if n not in bad]


# -- the checks before a solve ----------------------------------------------------------------------
def checks(study):
    """[(level, sentence)] of the study's Simplify."""
    item = item_of(study)
    if item is None or item.Suppressed:
        return []
    sim = _sim()
    out = []
    now = plan(study)
    for body, words in failures(now):
        out.append(("error", refusal(body, words)))
    _steps, _faces, gone = picks(item)
    if gone:
        out.append(
            (
                "warning",
                trn("Simplify: {n} of the faces it takes off is no longer in the design.", "Simplify: {n} of the faces it takes off are no longer in the design.", gone),
            )
        )
    for other in sim.items(study):
        if other.Suppressed:
            continue
        for obj, names, _moved in sim.resolve_picks(other):
            body = obj if bodies.is_body(obj) else bodies.body_of(obj)
            if body is None or names in ([], [""]):
                continue
            row = replacement_of(study, body)
            if body.Name not in now and row is None:
                continue
            shape = bodies.global_shape(obj, copy=False)
            if any(
                not elements(study, obj, shape.getElement(n), sim._element_kind(n)) for n in names
            ):
                said = (
                    tr("{item} is on something Simplify takes off {body}: pick another place, or keep "
                    "it in Simplify.", item=other.Label, body=body.Label)
                )
                if row is not None:
                    where = {"item": other.Label, "body": body.Label}
                    if row["shape"] == "box":
                        said = tr("{item} is on {body}, which is a box in this study, and that place is not on it: "
                        "pick a face the box covers, or keep the body as it is.", **where)
                    elif row["shape"] == "cylinder":
                        said = tr("{item} is on {body}, which is a cylinder in this study, and that place is not on it: "
                        "pick a face the cylinder covers, or keep the body as it is.", **where)
                    else:
                        said = tr("{item} is on {body}, which is a sphere in this study, and that place is not on it: "
                        "pick a face the sphere covers, or keep the body as it is.", **where)
                out.append(("error", said))
                break
    return out


def refusal(body, words):
    return (
        tr("Simplify cannot take {names} off {body}: the faces around cannot close the gap. Take off what "
        "stands on it too, or leave it.", names=tjoin(", ", words[:4]), body=body.Label)
    )


def describe(study):
    """One sentence for the browser, the report and the AI ("" when nothing is taken off)."""
    item = item_of(study)
    if item is None or item.Suppressed:
        return ""
    steps, faces, _gone = picks(item)
    words = [s.Label for s in steps]
    if faces:
        words.append(trn("{n} face", "{n} faces", len(faces)))
    said = [tr("Without {names}", names=tjoin(", ", words))] if words else []
    said += [words_of(study.Document, row) for row in rows_of(item)]
    return tjoin("; ", said)
