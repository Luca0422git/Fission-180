# SPDX-License-Identifier: LGPL-2.1-or-later
"""One long OpenCASCADE call in a command-line FreeCAD of its own (kernel_outside.py).

Started as `freecadcmd kernel_worker.py` with the job's folder in FISSION180_KERNEL_JOB. The
folder holds job.json ({"op": "is_valid" | "general_fuse", "fuzzy": float}) and the shapes
(a.brep, b.brep). With a time limit (kernel_limit.py): {"op": "press_pull" | "delete_faces" | "design_advice", ...}
and one compound of the shapes (a.bin); the answer's shapes are in result.bin. It writes its
answer (answer.json, and result.brep for general_fuse) and then done.json ({"ok": true} or
{"ok": false, "error": "..."}); done.json comes last, so an answer is whole when it is there.

It runs alone (not as part of the fission180 package): only FreeCAD's Part is used, and for
press_pull and delete_faces the package's own geometry code.
"""

import json
import os
import sys


def _read(folder, name):
    import Part

    shape = Part.Shape()
    shape.importBrep(os.path.join(folder, name))
    return shape


def _press_pull(folder, job):
    """presspull_core.press_pull of the first shape of a.bin, its faces the others."""
    import Part

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if root not in sys.path:
        sys.path.insert(0, root)
    from fission180 import presspull_core

    given = Part.Shape()
    given.importBinary(os.path.join(folder, "a.bin"))
    base, faces = given.SubShapes[0], given.SubShapes[1:]
    notes, pieces = [], []
    result = presspull_core.press_pull(
        base, faces, job["distance"], bool(job["refine"]), notes, pieces
    )
    Part.makeCompound([result] + pieces[:1]).exportBinary(os.path.join(folder, "result.bin"))
    return {"notes": notes}


def _delete_faces(folder, job):
    """delete._heal_here of the first shape of a.bin, its faces the others."""
    import Part

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if root not in sys.path:
        sys.path.insert(0, root)
    from fission180 import delete

    given = Part.Shape()
    given.importBinary(os.path.join(folder, "a.bin"))
    healed = delete._heal_here(given.SubShapes[0], given.SubShapes[1:], bool(job["refine"]))
    Part.makeCompound([healed]).exportBinary(os.path.join(folder, "result.bin"))
    return {}


def _design_advice(folder, job):
    """plastic_advice.measure_shape of each shape of a.bin."""
    import FreeCAD
    import Part

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if root not in sys.path:
        sys.path.insert(0, root)
    from fission180 import plastic_advice

    given = Part.Shape()
    given.importBinary(os.path.join(folder, "a.bin"))
    return {
        "bodies": [
            plastic_advice.measure_shape(shape, one["rule"], FreeCAD.Vector(*one["pull"]), job["checks"])
            for shape, one in zip(given.SubShapes, job["bodies"])
        ]
    }


def run(folder):
    with open(os.path.join(folder, "job.json"), "r", encoding="utf-8") as handle:
        job = json.load(handle)
    op = job.get("op")
    answer = {}
    if op == "is_valid":
        answer["value"] = bool(_read(folder, "a.brep").isValid())
    elif op == "general_fuse":
        a = _read(folder, "a.brep")
        b = _read(folder, "b.brep")
        fuzzy = float(job.get("fuzzy") or 0.0)
        result, _map = a.generalFuse([b], fuzzy) if fuzzy else a.generalFuse([b])
        result.exportBrep(os.path.join(folder, "result.brep"))
    elif op == "press_pull":
        answer = _press_pull(folder, job)
    elif op == "delete_faces":
        answer = _delete_faces(folder, job)
    elif op == "design_advice":
        answer = _design_advice(folder, job)
    else:
        raise ValueError("unknown job %r" % (op,))  # no-tr
    with open(os.path.join(folder, "answer.json"), "w", encoding="utf-8") as handle:
        json.dump(answer, handle)


def main():
    folder = os.environ.get("FISSION180_KERNEL_JOB", "")
    if not folder:
        return
    done = {"ok": True}
    try:
        run(folder)
    except Exception as exc:
        done = {"ok": False, "error": str(exc)}
        done["plain"] = type(exc).__name__ in ("PressPullError", "DeleteError")  # (its text is for the person)
    temp = os.path.join(folder, "done.json.part")
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(done, handle)
    os.replace(temp, os.path.join(folder, "done.json"))
    sys.stdout.flush()
    os._exit(0)  # no slow shutdown of the application for a finished job


if os.environ.get("FISSION180_KERNEL_JOB"):
    main()
