# SPDX-License-Identifier: LGPL-2.1-or-later
"""An outcome of Generative Design as an editable form (no Qt). voxel_solid.form lays a cage of large faces on the smooth body, and
voxel_form.make puts it into the design: the form to push and pull, and a step behind it that cuts it to the space the study had,
with the kept bodies' exact faces. So the avoided bodies and the bolts' rooms stay free however the form is pulled.

Laying the form on takes as long as making the body, so it is done once, when the outcome is finished, in a FreeCAD beside this
one. The outcome keeps the cage, the space and the kept bodies: with them a form is made in a second, inside one undo step."""

import json
import os
import shutil
import tempfile
from types import SimpleNamespace

import numpy as np

from . import shape_study_make as beside
from .voxel_core import VoxelError

SCRIPT = beside.SCRIPT.replace("shape_study_make", "generative_form")


def cage_of(made, shape, keep, step, tell):
    """The cage (form_cage.Cage's text) of a finished body. made: .points, .triangles, .facts, .free (the smooth surface before it
    was cut to the space: points in mm, triangles). shape, keep: BREP texts of the space and the kept bodies. Runs in a
    background thread; tell(share, words) gives back False to stop. VoxelError where no sound form comes out."""
    folder = tempfile.mkdtemp(prefix="fission180_form_")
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
        if os.path.exists(os.path.join(folder, "failed.txt")):
            raise VoxelError(beside._read(folder, "failed.txt").strip() or "No form could be laid on this body.")
        if not os.path.exists(os.path.join(folder, "out.json")):
            raise VoxelError("No form could be laid on this body: the program that does it stopped.")
        return beside._read(folder, "cage.txt")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def work(folder, tell=None):
    """In the FreeCAD of its own."""
    try:
        import Part

        from . import voxel_solid

        asked = json.loads(beside._read(folder, "in.json"))
        with np.load(os.path.join(folder, "in.npz")) as data:
            points, triangles, free = data["points"], data["triangles"], (data["free_points"], data["free_triangles"])
        shape = Part.Shape()
        shape.importBrep(os.path.join(folder, "shape.brep"))
        keep = [beside.read_solid(os.path.join(folder, "keep%d.brep" % i)) for i in range(asked["keep"])]
        got = voxel_solid.form(SimpleNamespace(
            work=SimpleNamespace(free=free, in_mm=lambda p: p, step=asked["step"]), points=points, triangles=triangles,
            facts={"volume": asked["volume"], "pieces": asked["pieces"]}, original=shape, volumes=keep), progress=tell)
        beside._write(folder, "cage.txt", got.cage.to_text())
        beside._write(folder, "out.json", json.dumps(got.facts, default=float))
    except Exception as exc:
        import traceback

        print(traceback.format_exc(), flush=True)
        beside._write(folder, "failed.txt", str(exc) if isinstance(exc, ValueError) else "No form could be laid on this body (%s)." % exc)


def make(doc, obj, text, original, kept, like=None):
    """The outcome `obj` as a form: the new body (the caller has the undo step). text: its cage; original, kept: Part shapes in the
    design's axes; like: a body whose component it goes into."""
    from . import insert, shape_study_body, voxel_form

    label = insert._unique_label(doc, "Design from %s" % obj.Label, set())
    row = {"cage": text, "original": original, "kept": kept}
    return voxel_form.make(doc, label, row, shape_study_body._container(like))
