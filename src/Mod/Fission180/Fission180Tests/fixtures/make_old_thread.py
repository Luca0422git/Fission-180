# SPDX-License-Identifier: LGPL-2.1-or-later
"""Makes before_one_face_threads.FCStd, a design saved by Fission 180 before modeled threads got
one face per flank (0.1.0-beta.4.5.1, 2026-12-18): its threads have one face per turn. Run
without a window at a commit before that change (it was made at 1d2b2360):

    git worktree add --detach /tmp/base 1d2b2360
    FISSION180_MODULE=/tmp/base/src/Mod/Fission180 freecadcmd -c \\
        "exec(open('Fission180Tests/fixtures/make_old_thread.py').read())"

Run with today's code it writes threads with one face per side instead, so the file in the
repository is the one made then. The design (hand-checkable, all made with the AI's tools as
a person's clicks would make them):
  Body    a cylinder 10 across and 20 high on XY, Thread M10x1.5 modeled (the whole face),
          Chamfer 1 on the top edge, Fillet 0.5 on the bottom edge: steps after the thread
          that were made on edges its grooves run out through
  Body001 a cylinder 33 across and 16 high, Thread M33x3.5 modeled, then Offset Face -0.25 on
          the thread (the book's Geocache screw: the thread's FaceOffset)
Scenario-free check: Fission180Tests/headless/thread_faces_check.py.
"""

import os
import sys

MODULE = os.environ.get("FISSION180_MODULE", "")
if MODULE:
    sys.path.insert(0, MODULE)

import FreeCAD as App  # noqa: E402

# (run with exec() from the module's folder, as above: no __file__)
HERE = os.path.join(os.getcwd(), "Fission180Tests", "fixtures")
OUT = os.environ.get("FISSION180_FIXTURE_OUT", os.path.join(HERE, "before_one_face_threads.FCStd"))
TOP = {"edges": {"at": {"axis": "z", "value": "max"}, "type": "circle", "count": 1}}
BOTTOM = {"edges": {"at": {"axis": "z", "value": "min"}, "type": "circle", "count": 1}}


def main():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    from fission180.ai import headless

    host = headless.HeadlessHost(allow_overwrite=True)

    def call(tool, args):
        answer = headless.call(tool, args, host)
        if answer["is_error"]:
            raise RuntimeError("%s: %s" % (tool, answer["text"]))

    call("new_design", {"name": "before_one_face_threads"})
    call("primitive", {"kind": "cylinder", "plane": "XY", "x": 0, "y": 0, "diameter": 10,
                       "height": 20})
    call("thread", {"faces": {"type": "cylinder", "radius": 5, "count": 1}, "modeled": True})
    call("chamfer", dict(TOP, distance=1.0))
    call("fillet", dict(BOTTOM, radius=0.5))
    call("primitive", {"kind": "cylinder", "plane": "XY", "x": 60, "y": 0, "diameter": 33,
                       "height": 16, "operation": "new_body"})
    call("thread", {"faces": {"type": "cylinder", "radius": 16.5, "count": 1},
                    "modeled": True})
    doc = App.ActiveDocument
    from fission180 import thread

    big = [o for o in doc.Objects if thread.is_thread(o)][-1]
    big.FaceOffset = -0.25  # what Offset Face / Press Pull on the thread sets
    doc.recompute()
    for obj in doc.Objects:
        if "Invalid" in obj.State or "Error" in obj.State:
            raise RuntimeError("%s did not build: %s" % (obj.Name, obj.State))
    doc.saveAs(OUT)
    print("[Fission 180] saved %s" % OUT, flush=True)


main()
