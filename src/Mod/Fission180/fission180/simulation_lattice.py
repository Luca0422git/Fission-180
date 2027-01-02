# SPDX-License-Identifier: LGPL-2.1-or-later
"""A lattice in a study, as a softer solid (no Qt). Spec: docs/fission180/dev/briefs/track-together.md,
part 4.

A lattice is thousands of triangles: a mesh of small solid elements in every one of its walls takes
hours. So a study takes the body the lattice was put in (its faces are there to hold and to load), and
splits it in two: the skin, which is the material itself, and the inside, a solid that bends and weighs
as much as the lattice does as a whole (lattice_stiffness, worked out from one cell). How the whole
moves, and the stress in the skin, come out of that; the stress inside the lattice's own walls does
not, and nothing in a study says it does: the inside has no stress and no safety factor.

simulation.py asks this module which bodies hold a lattice (of), what their solids are (pieces), what
the inside is made of (inside) and how much of it is there (filled)."""

import math

import FreeCAD as App

from . import bodies, lattice_stiffness, log, shape_print, warn
from .simulation_core import SimulationError
from .i18n import known_text, tfmt, tjoin, tr, trn

INSTEAD = tr("Or suppress it in the timeline and solve the solid part: that is heavier and stiffer.")
STATIC_ONLY = (tr("%s: a lattice can be in a Static Stress study only. Or suppress it in the timeline and solve "
               "the solid part: that is heavier and stiffer."))
PRINTED = (tr("%s: 3D-printed in Study Materials makes the body one with a printer's own infill, and a lattice "
           "is one already: a study takes one of the two. Untick 3D-printed there."))
LEAST_SKIN = 10  # (a skin of a tenth of a cell: thinner ones were up to 16 % off)
# How many cells the inside must be thick, for most of it. A strut that ends in a skin nearby cannot turn there, so
# in a flat block it is stiffer than in a lattice without end, and the whole block with it: with 1 cell of Cross 20 %,
# with 2 cells of X-Cell 16 % (turned by 45 degrees, or in a wall that stands aslant), with half a cell of Octet 23 %,
# of Schwarz P 17 %; with these numbers of cells 14.5 % at most.
LEAST_CELLS = {"Cross": 2.0, "X-Cell": 3.0, "Octet": 1.0, "Schwarz P": 1.0}
LEAST = 0.5  # (the other shapes: 9 % off at most)
MOST_BLEND = 8  # (a Blend Distance of an eighth of a cell; larger ones: 18 % off)
# The rounds at the skin take their material from the walls in the middle, and those carry the load: a block is softer than
# a study says, the more so the less is left. Schwarz D, 30 % filled, cells turned by 45 degrees, an eighth of a cell: 29 %
# left, 26 % off; 20 % filled, not turned: 27 % left, 20 % off. With 48 % and more left: 14.5 % at most (own_walls).
LEAST_WALLS = 0.45
MARGIN = tr("about 15 %")  # how far the movement was from really meshed lattices (docs: tracks/together.md)
# A wall that bends by itself wants elements twice as long as it is thick (simulation_core.thin_wall_sizes);
# a skin leans on the lattice behind it and may have this many times that. Measured on a beam with a
# skin of 0.4 mm: from 0.8 to 4 mm long elements changed how far it moves by 0.2 %, and 48,000 nodes
# became 4,600.
SKIN_ELEMENTS = 3.0
_KEPT = {}  # {key: the inside of a body}: the last 16
_THICK = {}  # {key: how thick most of that is (mm)}
_WALLS = {}  # {key: the solidity of a lattice's own walls}


def is_lattice(obj):
    from . import lattice

    return bodies.kind(obj) == lattice.KIND


def of(body, users=None):
    """The Volumetric Lattice step that fills this body in the design now, or None. users:
    bodies.consumers() of its design, when the caller has it."""
    from . import mesh

    try:
        step = (bodies.consumers(body.Document) if users is None else users).get(body.Name)
        if step is None or not is_lattice(step) or mesh.rolled_back(step):
            return None
        return step
    except Exception:
        return None


def of_design(doc, users=None):
    """[(body, step)] of the design's lattices: what is left of it is a lattice (no later step
    uses it up, the active configuration has it)."""
    users = bodies.consumers(doc) if users is None else users
    out, off = [], None
    for name in users:
        body = doc.getObject(name)
        step = of(body, users) if body is not None and bodies.has_solid(body) else None
        if step is not None and step.Name not in users:
            off = bodies.suppressed_components(doc) if off is None else off
            if not bodies.in_suppressed_component(body, off):
                out.append((body, step))
    return out


def problem(step):
    """Why a study cannot take this lattice ("" when it can)."""
    from . import lattice

    try:
        if "Invalid" in step.State or not step.Mesh.CountFacets:
            return tr("its step could not be made")
        if not bodies.is_body(step.Source):
            return tr("it was made in a mesh body, which has no faces to hold or load")
        if lattice.fills_hollow(step):
            return tr("it fills a closed hollow (only a lattice in the whole body is worked out)")
        if step.SkinOn == lattice.OPEN:
            return tr("some of its faces are open (only a skin on All Faces is worked out)")
        if step.SkinOn == lattice.BARE or not skin_of(step) > 0:
            return (tr("it has no skin, and cells that are cut off at a bare face are up to 40 % stiffer or softer "
                    "than the ones inside (only a skin on All Faces is worked out)"))
        first, last = lattice.values_of(step)
        if step.Grading != lattice.EVEN and first != last:
            return tr("its solidity changes through the body (Even is worked out)")
        size = lattice.cell_size(step)
        if max(size) > min(size) * (1 + 1e-9):
            return tr("its cells are not the same size along X, Y and Z (Uniform is worked out)")
        if skin_of(step) < min(size) / LEAST_SKIN * (1 - 1e-9):
            return tr("its skin is thinner than a tenth of a cell (a thicker skin or smaller cells will do)")
        blend = lattice.blend_of(step)
        if blend > 0 and step.CellShape == "Cross":
            return (tr("it has a Blend Distance, and Cross struts with one are up to a fifth stiffer than a study "
                    "says (a Blend Distance of 0 or another Cell Shape will do)"))
        if blend > min(size) / MOST_BLEND * (1 + 1e-9):
            return tr("its Blend Distance is more than an eighth of a cell (a smaller one or bigger cells will do)")
    except Exception as exc:
        return str(exc)
    return ""


def solid_bodies(doc, shown=False):
    """bodies.solid_bodies and the bodies with a lattice a study can take, in the design's order: what
    the SIMULATION workspace works with. shown: only those that are seen (of a lattice, its step)."""
    found = bodies.solid_bodies(doc, visible_only=shown)
    names = {b.Name for b in found}
    more = [body for body, step in of_design(doc)
            if body.Name not in names and not problem(step) and (not shown or bodies.is_shown(step))]
    return sorted(found + more, key=lambda b: b.ID) if more else found


def _refused(step, why, then):
    return tjoin(" ", [tr("{body} cannot be in a study: {reason}.", body=step.Label, reason=why), then])


def too_few(step, cells, least):
    """Why a lattice with so few cells across cannot be solved."""
    said = trn(
        "{body}: most of its inside is only {cells} cells thick, and a study can work out {shape} from {least} cell "
        "on: with fewer, the skin holds the lattice stiffer than that.",
        "{body}: most of its inside is only {cells} cells thick, and a study can work out {shape} from {least} cells "
        "on: with fewer, the skin holds the lattice stiffer than that.",
        1 if least <= 1 else least,
        body=step.Label,
        cells="%.2g" % cells,
        shape=known_text(step.CellShape),
        least="%g" % least,
    )
    if step.CellShape in LEAST_CELLS:
        cure = tr("Smaller cells, or Gyroid as the Cell Shape, will do.")
    else:
        cure = tr("Smaller cells will do.")
    return tjoin(" ", [said, cure, INSTEAD])


def too_light(step):
    return tjoin(" ", [
        tr("{body}: more than half of the lattice's material is in the rounds of its Blend Distance, so its walls are "
           "thin in the middle, and a study would call it stiffer than it is. A smaller Blend Distance or a higher "
           "Solidity will do.", body=step.Label),
        INSTEAD,
    ])


def refused(doc):
    """Why the design's lattices cannot be in a study, in sentences ("" when each of them can)."""
    whys = ((step, problem(step)) for _body, step in of_design(doc))
    return tjoin(" ", [_refused(step, why, INSTEAD) for step, why in whys if why])


def checks(study, found):
    """[(level, sentence)] for the pre-check: found: the study's bodies."""
    from . import simulation_studies_core as rules
    from . import simulation

    doc = study.Document
    users = bodies.consumers(doc)
    names = {b.Name for b in found}
    out = []
    for body, step in of_design(doc, users):
        why = problem(step)
        if why:
            asked = body.Name in names or not found
            out.append(("error" if asked else "warning",
                        _refused(step, why, INSTEAD if asked else tr("It is left out of this study."))))
            continue
        if body.Name not in names:
            continue
        if simulation.study_data(study)["type"] != rules.STATIC:
            out.append(("error", STATIC_ONLY % step.Label))
            continue
        if simulation.printing.options(study, body):
            out.append(("error", PRINTED % step.Label))
            continue
        try:
            facts = inside(study, body, step)
        except SimulationError as exc:
            out.append(("error", str(exc)))
            continue
        out.append(("warning", said(step, facts)))
    return out


def said(step, facts):
    """What a person must know about the numbers of a study with this lattice."""
    text = (
        tr("{step} is solved as a softer solid with the stiffness of its cells: how far it moves is right "
        "to {margin}, but the stress in the lattice's own walls or struts is not worked out.", step=step.Label, margin=MARGIN)
    )
    if not facts["drained"]:
        return text
    return tjoin(" ", [
        text, tr("Its drain holes are not in the study: the skin is weaker beside them than the colors show.")
    ])


# -- the inside ------------------------------------------------------------------------------------
def skin_of(step):
    from . import lattice

    return lattice.wall_of(step)


def _shape(study, body):
    from . import simulation

    return simulation.simplify.shape_of(study, body)


def _key(body, shape, skin):
    box = shape.BoundBox
    where = [box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax, shape.Volume, shape.Area]
    for solid in shape.Solids:
        where += list(solid.CenterOfMass)
    marks = tuple(shape_print.marks(shape))  # (two holes moved apart: all the rest is the same)
    return (body.Document.Name, body.Name, round(skin, 9), len(shape.Faces)) + tuple(round(v, 6) for v in where) + marks


def room(study, body, step):
    """The solids the lattice is in (the body without its skin), in design coordinates."""
    shape, skin = _shape(study, body), skin_of(step)
    key = _key(body, shape, skin)
    made = _KEPT.get(key, False)  # (a design may be closed meanwhile, which empties it: let_go)
    if made is False:
        if len(_KEPT) >= 16:
            _KEPT.pop(next(iter(_KEPT)))
        try:
            made = [s for solid in shape.Solids for s in _without_skin(solid, skin)]
        except Exception as exc:
            log("simulation: the inside of %s: %s" % (body.Label, exc))
            made = None
        _KEPT[key] = made
    if made is None:
        raise SimulationError(
            tr("{step}: the study cannot tell its skin from its inside. That comes from places thinner than "
            "two skins, or from faces that cannot be moved inward. A thinner skin may do it.", step=step.Label)
        )
    return made


def cells_across(study, body, step):
    """How many cells fit across most of the inside: how thick it is there (thickness_core), whatever the box
    round it says: an L of two thin plates is thin."""
    import numpy as np

    from . import lattice, thickness_core

    key = _key(body, _shape(study, body), skin_of(step))
    cell = min(lattice.cell_size(step))
    solids = room(study, body, step)
    if key not in _THICK:
        if len(_THICK) >= 16:
            _THICK.pop(next(iter(_THICK)))
        _THICK[key] = min(
            thickness_core.mostly(np.array([tuple(p) for p in points]), np.array(faces))
            for points, faces in (s.tessellate(cell / 50.0) for s in solids))
    return _THICK[key] / cell


def own_walls(study, body, step):
    """The solidity (0..1) the lattice's walls have themselves, without the rounds of a Blend Distance: read off its
    triangles, which are what is saved. Deep in the body all their corners lie on one level of the cell's pattern;
    how much of a cell is on the solid side of it is what the walls fill."""
    import numpy as np
    import Part

    from . import lattice, mesh

    pattern, blend, found = lattice.pattern_of(step), lattice.blend_of(step), mesh.global_mesh(step)
    back = mesh.container_placement(step).inverse()  # (the pattern is in the component's coordinates)
    key = (_key(body, _shape(study, body), skin_of(step)), pattern.shape, tuple(pattern.size), tuple(pattern.origin),
           pattern.turn.tobytes(), blend, found.CountPoints, found.CountFacets, round(found.Volume, 6))
    if key in _WALLS:
        return _WALLS[key]
    solids = [(s, Part.makeCompound(s.Shells)) for s in room(study, body, step)]
    points, deep = found.Points, []
    for n in np.random.default_rng(1).permutation(len(points))[:4000]:
        at = App.Vector(points[n].x, points[n].y, points[n].z)
        if any(s.isInside(at, 1e-7, False) and border.distToShape(Part.Vertex(at))[0] > blend for s, border in solids):
            deep.append(tuple(back.multVec(at)))
            if len(deep) == 300:
                break

    def level(at):
        return np.max(np.broadcast_arrays(*pattern.at(*np.asarray(at, dtype=float).T)), axis=0)

    middles = (np.arange(48) + 0.5) / 48.0
    cell = np.stack(np.meshgrid(middles, middles, middles, indexing="ij"), axis=-1).reshape(-1, 3) * pattern.size
    walls = float((level(cell @ pattern.turn.T + pattern.origin) < np.median(level(deep))).mean()) if deep else 0.0
    if len(_WALLS) >= 16:
        _WALLS.pop(next(iter(_WALLS)))
    _WALLS[key] = walls
    return walls


def _without_skin(solid, skin):
    """The solids of what is deeper than `skin` in a solid; raises when that cannot be made."""
    import Part

    moved = solid.makeOffsetShape(-skin, 1e-4, join=0)
    found = moved.Solids or [Part.Solid(shell) for shell in moved.Shells]
    volume = sum(s.Volume for s in found)
    if not found or not all(s.isValid() for s in found) or not 0 < volume < solid.Volume:
        raise ValueError("no closed solid came out")  # no-tr (for the log)
    # (a look from outside: points all over the body are in it just when they are that deep)
    box = solid.BoundBox
    border = Part.makeCompound(solid.Shells)
    looked = 0
    for n in range(1, 4001):
        at = App.Vector(*(lo + size * ((n * step) % 1.0) for lo, size, step in (
            (box.XMin, box.XLength, 0.8191725134), (box.YMin, box.YLength, 0.6710436067),
            (box.ZMin, box.ZLength, 0.5497004779))))
        if not solid.isInside(at, 1e-7, False):
            continue
        deep = border.distToShape(Part.Vertex(at))[0]
        if abs(deep - skin) < 0.05 * skin:
            continue
        if any(s.isInside(at, 1e-7, False) for s in found) != (deep > skin):
            raise ValueError("a point %.3f mm deep is on the wrong side" % deep)  # no-tr (for the log)
        looked += 1
        if looked >= 120:
            break
    return [_plain(s, skin) for s in found]


def _plain(solid, skin):
    """The inside with sharp corners where it is hardly rounded: the inner side of a 2 mm fillet under a
    1.2 mm skin has a radius of 0.8 mm, and the mesh would follow it with ten times the elements."""
    small = []
    for face in solid.Faces:
        surface = face.Surface
        radius = getattr(surface, "MinorRadius", None) or getattr(surface, "Radius", None)
        if radius is None or not radius < 1.5 * skin or surface.TypeId == "Part::GeomPlane":
            continue
        u0, u1, v0, v1 = face.ParameterRange
        most = max(face.curvatureAt((u0 + u1) / 2.0, (v0 + v1) / 2.0), key=abs)
        if (most > 0) == (face.Orientation == "Reversed"):  # (it bulges out: a rounding, no hole)
            small.append(face)
    if not small:
        return solid
    try:
        sharp = solid.defeaturing(small)
        if len(sharp.Solids) == 1 and sharp.isValid() and 0 <= sharp.Volume / solid.Volume - 1.0 < 0.05:
            return sharp.Solids[0]
    except Exception:
        pass
    return solid


def filled(study, body, step):
    """How much of the inside is solid (0..1): measured on the lattice itself, its triangles."""
    from . import lattice

    own = bodies.global_shape(body, copy=False)
    volume = float(step.Mesh.Volume)
    if any(f.Surface.TypeId != "Part::GeomPlane" for f in own.Faces):
        # (round faces lose a little as triangles, which is no part of the inside)
        volume += own.Volume - lattice.skin_mesh(step).Volume
    skin = skin_of(step)
    deep = sum(s.Volume for s in _own_room(body, own, skin, study, step))
    return (volume - (own.Volume - deep)) / deep


def _own_room(body, own, skin, study, step):
    """room() of the body as the design has it (Simplify may have closed a hole for the study)."""
    shape = _shape(study, body)
    if _key(body, shape, skin) == _key(body, own, skin):
        return room(study, body, step)
    return [s for solid in own.Solids for s in _without_skin(solid, skin)]


def inside(study, body, step=None):
    """What the study makes of the lattice in a body: {"step", "shape", "cell" (mm), "cells" (how many
    fit across most of it), "share", "skin", "E", "G", "nu" (lattice_stiffness.constants of the
    study's material), "axes" (the cell's x and y in the design), "density" kg/m3 or None, "drained":
    whether it has drain holes}."""
    from . import lattice, mesh, simulation

    step = of(body) if step is None else step
    _name, props, _source = simulation.study_material(study, body)
    try:
        share = filled(study, body, step)
        numbers = lattice_stiffness.moduli(step.CellShape, share, float(props["poisson"]))
    except SimulationError:
        raise
    except Exception as exc:
        raise SimulationError(tfmt("{step}: {error}", step=step.Label, error=str(exc)))
    young = float(props["youngs_mpa"])
    turn = mesh.container_placement(step).Rotation
    own = lattice.pattern_of(step).turn
    axes = [turn.multVec(App.Vector(*(float(own[k][n]) for k in range(3)))) for n in (0, 1)]
    cell, cells = min(lattice.cell_size(step)), cells_across(study, body, step)
    least = LEAST_CELLS.get(step.CellShape, LEAST)
    if lattice.blend_of(step) > 0:
        least = max(least, 1.0)
    if cells < 0.96 * least:  # (cells_across is right to 4 %)
        raise SimulationError(too_few(step, cells, least))
    if lattice.blend_of(step) > 0 and own_walls(study, body, step) < LEAST_WALLS * share:
        raise SimulationError(too_light(step))
    density = props.get("density")
    return dict(
        lattice_stiffness.constants(numbers, young),
        step=step.Name, shape=step.CellShape, cell=cell, cells=cells, share=share,
        skin=skin_of(step), axes=[tuple(a) for a in axes],
        density=float(density) * share if density and density > 0 else None,
        drained=lattice.drain_of(step, mesh.container_placement(step)) is not None,
    )


def weighed(study, body, shape):
    """[(solid, how much of it is there)] of a body's shape in a study: its weight is that times the
    material's. One row a solid; a lattice's body is [(all of it, 1), (its inside, share - 1)]."""
    step = of(body)
    solids = [(solid, 1.0) for solid in shape.Solids]
    if step is None or problem(step):
        return solids
    less = filled(study, body, step) - 1.0
    return solids + [(solid, less) for solid in room(study, body, step)]


# -- the solver's input ----------------------------------------------------------------------------
def cards(facts):
    """(CalculiX's cards of the inside's stiffness, its *ORIENTATION's two points or None)."""
    e, g, nu = facts["E"], facts["G"], facts["nu"]
    elastic = "*ELASTIC,TYPE=ENGINEERING CONSTANTS\n%r,%r,%r,%r,%r,%r,%r,%r,\n%r\n" % tuple(
        float(v) for v in (*e, nu[0], nu[1], nu[2], g[2], g[1], g[0]))
    x, y = facts["axes"]
    straight = math.dist(x, (1, 0, 0)) < 1e-12 and math.dist(y, (0, 1, 0)) < 1e-12
    return elastic, None if straight else tuple(x) + tuple(y)


def key(body, users=None):
    """What of a body's lattice a solve depends on besides the body itself (None: it has none)."""
    from . import lattice

    step = of(body, users)
    if step is None:
        return None
    try:
        volume = float("%.7g" % step.Mesh.Volume)
        turns = [round(float(getattr(step, "Turn" + a)), 6) for a in "XYZ"]
        blend = lattice.blend_of(step)
        return [step.CellShape, [round(v, 6) for v in lattice.cell_size(step)], turns, step.SkinOn,
                round(skin_of(step), 6), volume, problem(step)] + ([round(blend, 6)] if blend else [])
    except Exception as exc:
        warn("simulation: the lattice of %s: %s" % (body.Label, exc))
        return [step.Name]
