# SPDX-License-Identifier: LGPL-2.1-or-later
"""An outcome of Generative Design as an editable form (no Qt). A cage of large faces is laid on the smooth body (form() here: like
voxel_solid.form, but the holes that count are those of the part, not those of the smooth surface: that one goes on far past the
space, with pockets and skins there that are cut away), and voxel_form.make puts it into the design: the form to push and pull, and a step behind it that cuts it to the space the study had,
with the kept bodies' exact faces. So the avoided bodies and the bolts' rooms stay free however the form is pulled.

Laying the form on takes as long as making the body, so it is done once, when the outcome is finished, in a FreeCAD beside this
one. The outcome keeps the cage, the space and the kept bodies: with them a form is made in a second, inside one undo step."""

import json
import os
import shutil
import tempfile

import numpy as np

from . import log, shape_id
from . import shape_study_make as beside
from .ai import geometry_facts
from .voxel_core import VoxelError
from .i18n import tr
from .saved_words import known_words

FACES = (800, 1300, 2000, 3000)  # of the cages that are tried
LEVELS = (0.5, 0.35, 0.65, 0.2)  # how full a cube must be to count
SHIFTS = ((0, 0, 0), (0.5, 0.5, 0.5), (0.5, 0, 0), (0, 0.5, 0), (0, 0, 0.5))
EACH = 2  # so many cages of about the same size at most: where two cross themselves, a third one mostly does too
TRIES = 8  # cages laid on at most (10 to 20 s each)
OFF = 0.02  # of the volume: a form further off the part than that is none

SCRIPT = beside.SCRIPT.replace("shape_study_make", "generative_form")


def cage_of(made, shape, keep, step, tell):
    """A finished body as a form: {"cage" (form_cage.Cage's text), "shape" (BREP text: the part it gives)}. made: .points, .triangles, .facts, .free (the smooth surface before it
    was cut to the space: points in mm, triangles). shape, keep: BREP texts of the space and the kept bodies. Runs in a
    background thread; tell(share, words) gives back False to stop. VoxelError where no sound form comes out."""
    folder = tempfile.mkdtemp(prefix="fission180_generative_%d_form_" % os.getpid())  # (generative._sweep knows the name)
    try:
        np.savez(os.path.join(folder, "in.npz"), points=made.points, triangles=made.triangles, free_points=made.free[0], free_triangles=made.free[1])
        beside._write(folder, "in.json", json.dumps({"step": step, "volume": made.facts["volume"], "pieces": made.facts["pieces"], "keep": len(keep)}))
        beside._write(folder, "shape.brep", shape)
        for i, one in enumerate(keep):
            beside._write(folder, "keep%d.brep" % i, one)
        command = beside._command()
        if command is None:
            work(folder, tell)
        else:
            beside._run(folder, command, tell, SCRIPT)
        if os.path.exists(os.path.join(folder, "make.log")):
            log("the form: %s" % "; ".join(line for line in beside._read(folder, "make.log").splitlines() if line.startswith("form of")))
        if os.path.exists(os.path.join(folder, "failed.txt")):
            raise VoxelError(known_words(beside._read(folder, "failed.txt").strip()) or tr("No form could be laid on this body."))
        if not os.path.exists(os.path.join(folder, "out.json")):
            raise VoxelError(tr("No form could be laid on this body: the program that does it stopped."))
        return {"cage": beside._read(folder, "cage.txt"), "shape": beside._read(folder, "form.brep")}
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def holes(full):
    """The Euler number of a body of cubes: its pieces, less its holes, and its hollows."""
    full, total = np.pad(np.asarray(full, dtype=bool), 1), 0
    for axes in ((), (0,), (1,), (2,), (0, 1), (0, 2), (1, 2), (0, 1, 2)):  # (the cubes, their sides, edges and corners)
        touched = full
        for axis in axes:
            touched = touched | np.roll(touched, 1, axis)
        total += (-1) ** (3 - len(axes)) * int(touched.sum())
    return total


def holes_of_mesh(triangles):
    """The same of the body inside a closed surface (half the surface's own); None where it is not closed."""
    t = np.asarray(triangles)
    edges = np.sort(np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1)
    found, count = np.unique(edges, axis=0, return_counts=True)
    if (count != 2).any():
        return None
    return (len(np.unique(t)) - len(found) + len(t)) // 2


def starts(free, space, want, step):
    """Cages of cubes round the smooth surface `free`, the coarsest first, each with the part's holes (`want`) in the space
    (its mesh). (points, triangles) both."""
    from . import form_wrap, voxel_core, voxelize_core

    p, t = np.asarray(free[0], dtype=float), np.asarray(free[1])
    area = 0.5 * np.linalg.norm(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), axis=1).sum()
    low, high, seen = p.min(axis=0), p.max(axis=0), set()
    for many in FACES:
        edge, given = float(np.sqrt(1.4 * area / many)), 0  # (the outside of cubes has about 1.4 times the area)
        for shift in SHIFTS:
            if given == EACH:
                break
            origin = low - edge * (1.0 + np.array(shift))
            grid = voxel_core.Grid(origin, edge, np.ceil((high - origin) / edge).astype(int) + 1)
            share, room = voxelize_core.fill(grid, p, t), voxelize_core.fill(grid, *space) > 0.02
            for level in LEVELS:
                full = form_wrap._joined_well(share >= level)
                if full.any() and holes(full & room) == want:
                    cage = form_wrap._outside_of(full, origin, edge)
                    if len(cage.faces) not in seen:
                        seen.add(len(cage.faces))
                        given += 1
                        yield cage
                    break  # (a cube elsewhere, or a smaller one, is more of a change than another level)


def form(made, shape, keep, step, volume, pieces, tell=None):
    """(cage, the part it gives: a Part shape). made: .free, .points, .triangles; shape: the space; keep: the kept bodies."""
    import Part

    from . import form_brep, form_cage, form_check, voxel_solid

    def say(share, words):
        if tell is not None and tell(share, words) is False:
            from . import voxel_core

            raise voxel_core.Stopped()

    p, t = shape.tessellate(0.1 * step)
    space, want, tried = (np.array([tuple(q) for q in p]), np.array(t)), holes_of_mesh(made.triangles), 0
    if want is None:
        raise VoxelError(tr("No form could be laid on this body: its surface is not closed."))
    say(0.0, tr("Laying the form on"))
    for cage in starts(made.free, space, want, step):
        tried += 1
        if tried > TRIES:
            break
        share = (tried - 1) / TRIES
        faces = len(cage.faces)
        try:
            cage = voxel_solid.laid_on(cage, made.free[0], made.free[1], tick=lambda s=share: say(s, tr("Laying the form on")))
            crossed = form_check.note(cage)
            if crossed:
                print("form of %d faces: %s" % (faces, crossed), flush=True)
                continue
            clay = form_brep.shape(cage)
            if not (clay.isValid() and clay.Solids):
                print("form of %d faces: no sound body" % faces, flush=True)
                continue
            say(share + 0.5 / TRIES, tr("Cutting the form to the part"))
            part = voxel_solid.cut(clay, shape, keep, pieces)
        except (form_cage.FormError, Part.OCCError, VoxelError) as exc:
            print("form of %d faces: %s" % (faces, exc), flush=True)
            continue
        off, got = abs(geometry_facts.as_given(part, "Volume") / volume - 1.0), holes_of_mesh(part.tessellate(0.1 * step)[1])
        print("form of %d faces: valid %s, %d solids, volume %.2f %% off, holes %s of %s" % (faces, part.isValid(), len(part.Solids), 100 * off, got, want), flush=True)
        if part.isValid() and len(part.Solids) == pieces and off <= OFF and got in (None, want):
            say(1.0, tr("Done"))
            return cage, part
    raise VoxelError(tr("This body could not be made into a form that can be edited: it has thin or crowded places."))


def work(folder, tell=None):
    """In the FreeCAD of its own."""
    try:
        import Part

        asked = json.loads(beside._read(folder, "in.json"))
        with np.load(os.path.join(folder, "in.npz")) as data:
            points, triangles, free = data["points"], data["triangles"], (data["free_points"], data["free_triangles"])
        shape = Part.Shape()
        shape.importBrep(os.path.join(folder, "shape.brep"))
        keep = [beside.read_solid(os.path.join(folder, "keep%d.brep" % i)) for i in range(asked["keep"])]
        made = _Read(points, triangles, free)
        cage, part = form(made, shape, keep, asked["step"], asked["volume"], asked["pieces"], tell)
        beside._write(folder, "cage.txt", cage.to_text())
        beside._write(folder, "form.brep", part.exportBrepToString())
        beside._write(folder, "out.json", json.dumps({"faces": len(cage.faces), "volume": geometry_facts.as_given(part, "Volume")}))
    except Exception as exc:
        import traceback

        print(traceback.format_exc(), flush=True)
        beside._write(folder, "failed.txt", str(exc) if isinstance(exc, ValueError) else tr("No form could be laid on this body ({error}).", error=exc))


class _Read:
    def __init__(self, points, triangles, free):
        self.points, self.triangles, self.free = points, triangles, free


_AHEAD = {}  # what a form is cut from -> the part: made beside the window just before make()


def ahead(text, original, kept, like=None):
    """work(tell) for a thread: the cut that make() needs, in a FreeCAD beside this one, so that the window lives (10 s for a form of
    250 faces). tell(share, words) raises, or gives back False, to stop."""
    from . import own_process, shape_study_body, voxel_form
    from .voxel_core import Stopped

    container = shape_study_body._container(like)
    key, given = _key(text, original, kept, container), voxel_form.job({"cage": text, "original": original, "kept": kept}, container)

    def work(tell):
        def told(share=0.0, words="", *_more):
            return tell(share or 0.0, words or "") is not False

        found = own_process.run(voxel_form.cut_apart, *given, progress=told, stopped=Stopped)
        _AHEAD.clear()
        _AHEAD[key] = found

    return work


def _key(text, original, kept, container):
    place = tuple(container.getGlobalPlacement().toMatrix().A) if container is not None else ()
    return text, shape_id.of(original), shape_id.of(kept), place


def make(doc, obj, text, original, kept, like=None):
    """The outcome `obj` as a form: the new body (the caller has the undo step). text: its cage; original, kept: Part shapes in the
    design's axes; like: a body whose component it goes into."""
    from . import generative, insert, shape_study_body, voxel_form

    label = insert._unique_label(doc, generative._body_name(obj, "form"), set())
    row, container = {"cage": text, "original": original, "kept": kept}, shape_study_body._container(like)
    found = _AHEAD.pop(_key(text, original, kept, container), None)
    return voxel_form.make(doc, label, row, container, None if found is None else voxel_form.from_bytes(found))
