# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR view (experimental-vr) in a real FreeCAD window, with a pretend headset.

Run by tools/fission180/xr_check.sh: FreeCAD on a virtual screen (GLX), Monado as the OpenXR
runtime (its simulated headset and its null compositor: no screen, no GPU), and the module
Fission180XR built for this machine (FISSION180_XR_PATH):

    FISSION180_SMOKE_OUT=/dir FISSION180_XR_PATH=/build/dir FreeCAD vr_gui.py

A 400 x 200 x 100 mm design (Monado's simulated headset has 128 x 128 pixels per eye: a small
part at arm's length is a few pixels), the View workspace, its VR button: VR starts, frames run
at true size, the left eye's picture shows the design in its middle; the 3D view still draws
afterwards; the button stops VR, starts it again; leaving View while VR runs stops it too.
Not checked here: the floor grid (the simulated headset looks straight ahead and cannot look
down at the floor), hands and controllers (it has none; the hand math has its own unit tests). The result: vr.json in FISSION180_SMOKE_OUT, pictures beside it.
"""

import json
import os
import sys
import time

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h

OUT_DIR = os.environ.get("FISSION180_SMOKE_OUT") or App.getUserAppDataDir()
RESULT = os.path.join(OUT_DIR, "vr.json")
if os.environ.get("FISSION180_XR_PATH"):
    sys.path.insert(0, os.environ["FISSION180_XR_PATH"])
checks = []


def check(name, ok, detail=""):
    checks.append({"name": name, "ok": bool(ok), "detail": str(detail)})
    print("[Fission 180] vr %s: %s %s" % ("PASS" if ok else "FAIL", name, detail))


def finish():
    try:
        from fission180 import vr_view

        vr_view.stop()
    except Exception:
        pass
    with open(RESULT, "w") as handle:
        json.dump({"passed": bool(checks) and all(c["ok"] for c in checks), "checks": checks}, handle, indent=2)
    QtCore.QTimer.singleShot(0, QtWidgets.QApplication.instance().quit)


def later(seconds, fn):
    def step():
        try:
            fn()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            check("no exception in %s" % fn.__name__, False, exc)
            finish()

    QtCore.QTimer.singleShot(int(seconds * 1000), step)


def read_ppm(path):
    with open(path, "rb") as f:
        data = f.read()
    parts = data.split(b"\n", 3)
    w, hgt = (int(x) for x in parts[1].split())
    return w, hgt, parts[3]


def picture_facts(path):
    """Pixels of the dark room, of the blue floor grid, and of anything else (the design), in
    the middle half of the picture and in all of it."""
    w, hgt, px = read_ppm(path)
    counts = {"room": 0, "grid": 0, "other": 0, "middle_other": 0, "pixels": w * hgt}
    for y in range(0, hgt, 2):
        for x in range(0, w, 2):
            i = (y * w + x) * 3
            r, g, b = px[i], px[i + 1], px[i + 2]
            if r < 16 and g < 16 and b < 20:
                kind = "room"
            elif b > 150 and b > r + 60 and g > r:
                kind = "grid"
            else:
                kind = "other"
            counts[kind] += 1
            if kind == "other" and w / 4 < x < 3 * w / 4 and hgt / 4 < y < 3 * hgt / 4:
                counts["middle_other"] += 1
    return counts


def panel():
    from fission180 import view_ui

    return view_ui.STATE.get("panel")


def run():
    Gui.activateWorkbench("Fission180Workbench")
    import Part

    from fission180 import commands, view_ui, vr_view

    check("this build has the VR module", vr_view.available(), sys.path[0])
    Gui.runCommand("Fission180_NewDesign")
    body = commands.active_body()
    doc = App.ActiveDocument
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = (body.Origin.OriginFeatures[3], [""])
    sketch.MapMode = "FlatFace"
    v = App.Vector
    corners = [v(0, 0, 0), v(400, 0, 0), v(400, 200, 0), v(0, 200, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 100
    doc.recompute()
    view_ui.enter_workspace()
    later(1.0, in_view)


def in_view():
    from fission180 import view_ui

    p = panel()
    check("View shows its VR button", p is not None and getattr(p, "vr", None) is not None)
    if p is None or p.vr is None:
        return finish()
    p.vr.click()
    later(4.0, vr_on)


def vr_on():
    from fission180 import vr_view

    p = panel()
    check("VR runs after the button", vr_view.running())
    check("the button is ticked", p.vr.isChecked())
    if not vr_view.running():
        return finish()
    import Fission180XR

    status = Fission180XR.status()
    check("frames are being shown", "showing" in status, status)
    check("it starts at true size", "true size (1:1)" in status, status)
    vr_view.snapshot(os.path.join(OUT_DIR, "vr-left.ppm"))  # (asks for the next picture)
    later(1.0, picture)


def picture():
    from fission180 import vr_view

    path = os.path.join(OUT_DIR, "vr-left.ppm")
    ok, message = vr_view.snapshot(path)
    check("the left eye's picture is kept", ok, message)
    if ok:
        facts = picture_facts(path)
        check("the eye sees the design in the middle", facts["middle_other"] > 150, facts)
        try:
            from PySide import QtGui

            QtGui.QImage(path).save(os.path.join(OUT_DIR, "vr-left.png"))
        except Exception:
            pass
    p = panel()
    p.vr.click()
    later(1.0, stopped)


def stopped():
    from fission180 import view_ui, vr_view

    check("the button stops VR", not vr_view.running())
    check("the button is no longer ticked", not panel().vr.isChecked())
    view = Gui.ActiveDocument.ActiveView
    shot = os.path.join(OUT_DIR, "vr-desktop-after.png")
    view.saveImage(shot, 400, 300, "Black")
    check("the 3D view still draws after VR", os.path.exists(shot) and os.path.getsize(shot) > 1000)
    panel().vr.click()
    later(3.0, again)


def again():
    from fission180 import view_ui, vr_view

    check("VR starts a second time", vr_view.running())
    view_ui.leave_workspace()
    later(1.0, left)


def left():
    from fission180 import vr_view

    check("leaving View stops VR", not vr_view.running())
    finish()


def start():
    calm = h._calm()
    end = time.monotonic() + 120

    def look():
        main = Gui.getMainWindow()
        if main is not None and main.isVisible() and calm():
            later(0, run)
        elif time.monotonic() > end:
            check("FreeCAD started", False, h.busy())
            finish()
        else:
            h._later(h.POLL_MS, look)

    h._later(0, look)


start()
