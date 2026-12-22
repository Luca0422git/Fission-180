# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Corner Closure of an older design keeps its corner (never-lose-work, 2026-12-22).

fixtures/before_folded_relief_closure.FCStd is the golden model sheetmetal_smm_corner_closure_vertex
built and saved by Fission 180 0.1.0-beta.3.3 (its own modules, from the release's tag). Since
0.1.0-beta.4.5.1 a Flange cuts its corner relief into the folded part: computed again, the edges
the closure had picked are called otherwise, and it turned red ("?Edge28 is not an edge of the
body any more"). Now it takes the edges where they were. The volume wanted is the golden model's
of today, 9055.62605.

Prints "old closure ok|BAD <what>" and "old closure done <n>". Run by
Fission180Tests/unit/test_old_closure_freecad.py."""

import os
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(os.path.dirname(HERE), "fixtures", "before_folded_relief_closure.FCStd")
count = [0]


def check(what, ok, detail=""):
    count[0] += 1
    print("old closure %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail))


def state(doc):
    body = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][0]
    red = [o.Name + ": " + o.getStatusString() for o in doc.Objects if "Invalid" in o.State]
    return body.Shape.Volume, body.Shape.isValid(), red


def main():
    import FreeCAD as App

    folder = tempfile.mkdtemp(prefix="fission180-old-closure-")
    try:
        path = os.path.join(folder, "Tray.FCStd")
        shutil.copyfile(FIXTURE, path)
        doc = App.openDocument(path)
        volume, valid, red = state(doc)
        check("opens as it was saved", abs(volume - 9055.5906) < 1e-3 and valid and not red, (volume, red))
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        volume, valid, red = state(doc)
        check("computed again: no step is red", not red, red)
        check("... today's closure", abs(volume - 9055.62605) < 1e-3 and valid, volume)
        again = os.path.join(folder, "Again.FCStd")
        doc.saveAs(again)
        App.closeDocument(doc.Name)
        doc = App.openDocument(again)
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        volume, valid, red = state(doc)
        check("saved, opened and computed: the same", abs(volume - 9055.62605) < 1e-3 and not red, (volume, red))
        App.closeDocument(doc.Name)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    print("old closure done %d" % count[0])


if __name__ == "__main__":
    main()
