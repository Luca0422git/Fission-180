# SPDX-License-Identifier: LGPL-2.1-or-later
"""The heavy boolean of a pattern, in a command-line FreeCAD of its own.

Started by pattern_progress.build_outside as `freecadcmd pattern_worker.py` with the job's
folder in FISSION180_PATTERN_JOB. The folder holds job.json ({"refine": bool}), base.brep
(the part before the pattern), and adds.brep / cuts.brep when there are copies to join / to
cut (each a compound of the copies). It writes result.brep and then done.json ({"ok": true}
or {"ok": false, "error": "..."}); done.json comes last, so a result is whole when it is
there.

It runs alone (not as part of the fission180 package, so nothing here may say "from ."): only
FreeCAD's Part (and the OpenCASCADE of pythonocc, when it is there: boolean()) and the package's
merge_faces are used, and the same two booleans as fission180.pattern.combine.
"""

import json
import os
import sys


def _read(folder, name):
    import Part

    path = os.path.join(folder, name)
    if not os.path.isfile(path):
        return None
    shape = Part.Shape()
    shape.importBrep(path)
    return shape


def _refined(shape):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if root not in sys.path:
        sys.path.insert(0, root)
    from fission180 import merge_faces

    return merge_faces.refined(shape)


def _kernel_boolean(kind, shape, tools):
    """shape fused with / cut by `tools` in ONE boolean of OpenCASCADE itself (through
    pythonocc, which FreeCAD's builds bring along), with its oriented bounding boxes on.
    FreeCAD's own Part booleans test the copies against each other with boxes along the axes:
    a groove that winds a tenth of a turn round a knob has a box that takes in its
    neighbours, so the kernel tried every one of them (the book's 25 times knurl: 11.0 s;
    8.4 s with oriented boxes, the same solid to the last face and edge). None when it
    cannot be done that way (no pythonocc, a kernel error): the caller then uses Part's.
    The result has no element names: only heavy builds come here, whose result came back
    from the command-line FreeCAD as a BREP file without them anyway."""
    try:
        import Part
        from OCC.Core.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
        from OCC.Core.TopTools import TopTools_ListOfShape

        arguments = TopTools_ListOfShape()
        arguments.Append(Part.__toPythonOCC__(shape))
        others = TopTools_ListOfShape()
        for tool in tools:
            others.Append(Part.__toPythonOCC__(tool))
        op = BRepAlgoAPI_Cut() if kind == "cut" else BRepAlgoAPI_Fuse()
        op.SetArguments(arguments)
        op.SetTools(others)
        op.SetRunParallel(True)  # as FreeCAD's own booleans
        op.SetNonDestructive(True)
        op.SetUseOBB(True)
        op.Build()
        if not op.IsDone() or op.HasErrors():
            return None
        result = Part.__fromPythonOCC__(op.Shape())
        if result.isNull():
            return None
        return result
    except Exception:
        return None


def boolean(kind, shape, tools):
    """shape.fuse(tools) / shape.cut(tools) (kind "fuse" / "cut"), the kernel's oriented
    boxes on when it can (_kernel_boolean)."""
    tools = list(tools)
    result = _kernel_boolean(kind, shape, tools)
    if result is not None:
        return result
    return shape.fuse(tools) if kind == "fuse" else shape.cut(tools)


def run(folder):
    with open(os.path.join(folder, "job.json"), "r", encoding="utf-8") as handle:
        job = json.load(handle)
    result = _read(folder, "base.brep")
    adds = _read(folder, "adds.brep")
    cuts = _read(folder, "cuts.brep")
    if adds is not None:
        result = boolean("fuse", result, adds.SubShapes)
    if cuts is not None:
        result = boolean("cut", result, cuts.SubShapes)
    if job.get("refine", True):
        try:
            result = _refined(result)
        except Exception:
            pass
    result.exportBrep(os.path.join(folder, "result.brep"))


def main():
    folder = os.environ.get("FISSION180_PATTERN_JOB", "")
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


if os.environ.get("FISSION180_PATTERN_JOB"):
    main()
