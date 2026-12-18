# SPDX-License-Identifier: LGPL-2.1-or-later
"""One long OpenCASCADE call in a command-line FreeCAD of its own (kernel_outside.py).

Started as `freecadcmd kernel_worker.py` with the job's folder in FISSION180_KERNEL_JOB. The
folder holds job.json ({"op": "is_valid" | "general_fuse", "fuzzy": float}) and the shapes
(a.brep, b.brep). It writes its answer (answer.json, and result.brep for general_fuse) and
then done.json ({"ok": true} or {"ok": false, "error": "..."}); done.json comes last, so an
answer is whole when it is there.

It runs alone (not as part of the fission180 package): only FreeCAD's Part is used.
"""

import json
import os
import sys


def _read(folder, name):
    import Part

    shape = Part.Shape()
    shape.importBrep(os.path.join(folder, name))
    return shape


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
    else:
        raise ValueError("unknown job %r" % op)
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
    temp = os.path.join(folder, "done.json.part")
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(done, handle)
    os.replace(temp, os.path.join(folder, "done.json"))
    sys.stdout.flush()
    os._exit(0)  # no slow shutdown of the application for a finished job


if os.environ.get("FISSION180_KERNEL_JOB"):
    main()
