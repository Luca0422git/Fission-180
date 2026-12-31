# SPDX-License-Identifier: LGPL-2.1-or-later
"""The toolpath engine on the Quest (fission180/manufacture.py, Run), in real FreeCAD without a window, with a stand-in for
the app's library folder (Fission180Tests/unit/test_manufacture_app_freecad.py runs it).

  started   the app's own program (libfission180_cmd.so) gets the engine's file and the libraries' folder, and makes it
  crashed   it ends in the middle of an operation: the toolpath failed, and Fission does not try the same in itself
  absent    it does not start: this toolpath and the next one are made in Fission, and it is not tried again

Prints "[Fission 180] app engine OK|BAD <what>" per check, and "... done <n>"."""

import os
import shlex
import stat
import tempfile
import traceback

import FreeCAD as App
import Part

from fission180 import manufacture as cam
from fission180 import manufacture_core as core

_checks = {"n": 0}


def check(what, good, more=""):
    _checks["n"] += 1
    print("[Fission 180] app engine %s %s%s" % ("OK" if good else "BAD", what, " (%s)" % (more,) if more != "" else ""), flush=True)


def program(folder, *lines):
    path = os.path.join(folder, "libfission180_cmd.so")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("#!/bin/sh\necho \"$LD_LIBRARY_PATH $1\" >> %s\n%s\n" % (
            shlex.quote(os.path.join(folder, "calls.txt")), "\n".join(lines)))
    os.chmod(path, stat.S_IRWXU)


def calls(folder):
    try:
        with open(os.path.join(folder, "calls.txt"), encoding="utf-8") as handle:
            return handle.read().splitlines()
    except OSError:
        return []


def main():
    real = shlex.split(os.environ.get("FISSION180_FC_CMD", ""))
    doc = App.newDocument("AppEngine")
    try:
        with tempfile.TemporaryDirectory() as folder:
            _checks_in(doc, folder, " ".join(map(shlex.quote, real)))
    except Exception as exc:
        traceback.print_exc()
        check("raised %r" % exc, False)
    finally:
        os.environ.pop("F180_NATIVE_LIBS", None)
        App.closeDocument(doc.Name)
    print("[Fission 180] app engine done %d" % _checks["n"], flush=True)


def _checks_in(doc, folder, real):
    body = doc.addObject("PartDesign::Body", "Body")
    base = doc.addObject("Part::Feature", "Base")
    base.Shape = Part.makeBox(40, 30, 10).cut(Part.makeBox(20, 10, 5, App.Vector(10, 10, 5)))
    body.BaseFeature = base
    doc.recompute()
    setup = cam.create_setup(doc)
    floor = [(body, "Face%d" % i) for i, f in enumerate(body.Shape.Faces, 1)
             if abs(f.BoundBox.ZMin - 5) < 1e-6 and f.BoundBox.ZLength < 1e-6]
    op = cam.add_operation(setup, "pocket2d", floor, {"tool": core.make_tool("flat", 4)})

    def run():
        made = cam.Run(setup, [op], background=True).start()
        made.wait(120)
        return made

    os.environ["F180_NATIVE_LIBS"] = folder
    program(folder, "unset LD_LIBRARY_PATH", 'exec %s "$@"' % real)
    first = run()
    told = calls(folder)
    check("the app's own program makes it", first.state == "done" and not first.errors, (first.state, first.message, first.errors))
    check("it gets the libraries' folder and the engine", len(told) == 1 and told[0].startswith(folder + " ")
          and told[0].endswith("manufacture_engine.py"), told)
    length = ((cam.result(op) or {}).get("stats") or {}).get("cut_length") or 0
    check("a toolpath", length > 50, length)

    program(folder, 'echo "0 1" > "$FISSION180_CAM_JOB/progress.txt"', "exit 139")
    second = run()
    check("it crashed on a shape: that is said, not tried again here", second.state == "failed" and "crashed" in second.message,
          (second.state, second.message))
    check("and the next one starts it again", not cam._app_cmd_stopped and len(calls(folder)) == 2, cam._app_cmd_stopped)

    program(folder, "echo cannot link", "exit 1")
    third = run()
    check("it does not start: made in Fission", third.state == "done" and not third.errors, (third.state, third.message))
    fourth = run()
    check("nor is it tried again", fourth.state == "done" and len(calls(folder)) == 3, calls(folder))
    check("the reason is kept", len(cam._app_cmd_stopped) == 1 and "cannot link" in cam._app_cmd_stopped[0], cam._app_cmd_stopped)
    again = ((cam.result(op) or {}).get("stats") or {}).get("cut_length") or 0
    check("the same toolpath either way", abs(again - length) < 1e-6, (length, again))


if __name__ == "__main__":
    main()
