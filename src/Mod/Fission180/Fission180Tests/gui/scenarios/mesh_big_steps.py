# SPDX-License-Identifier: LGPL-2.1-or-later
"""The MESH steps on a scan of 400,000 triangles (a ring with waves in it): what the person sees
while one works, Esc to stop it, OK, one Undo; only real input.

A  Remesh with Preview: the progress window opens at once, says "Remesh: 400,000 faces..."; Esc in
   it: the dialog stays and says it was cancelled, the body as it was; the main window has the
   keys again; OK works it out: 1 step, closed. Ctrl+Z: the body before; one undo step.
B  Smooth, a click on the window's Cancel, then Cancel of the dialog: nothing is left.
C  Generate Face Groups, Reduce of a face group, Plane Cut's dialog: OK each; the seconds each click
   took are in the log (no limit here: the machine draws without a graphics card).
D  Convert Mesh: Esc in its progress window stops the fitting of the round faces.
E  Convert Mesh again, Esc in the window before that one: nothing is converted, the dialog says so;
   Cancel leaves the body as it was."""

import time

import FreeCAD as App
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from fission180 import log
from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import mesh_steps as m

NAME = "ring"
COUNT = 400000
state = {"windows": [], "esc": False}


def ring_file():
    import os

    import numpy as np

    v = int((COUNT / 5.0) ** 0.5)
    u = COUNT // 2 // v
    a, b = np.meshgrid(2 * np.pi * np.arange(u) / u, 2 * np.pi * np.arange(v) / v, indexing="ij")
    r = 15.0 * (1 + 0.05 * np.sin(9 * a) * np.sin(6 * b))
    p = np.stack([(40 + r * np.cos(b)) * np.cos(a), (40 + r * np.cos(b)) * np.sin(a), r * np.sin(b)], -1)
    q = [np.roll(np.roll(p, -x, 0), -y, 1).reshape(-1, 3) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
    corners = np.concatenate([np.stack([q[0], q[1], q[2]], 1), np.stack([q[0], q[2], q[3]], 1)])
    rows = np.zeros(len(corners), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rows["v"] = corners
    path = os.path.join(m.OUT, "ring.stl")
    with open(path, "wb") as handle:
        handle.write(b"\0" * 80 + np.uint32(len(rows)).tobytes() + rows.tobytes())
    return path


def on_show(dialog):
    state["windows"].append(dialog.labelText())
    if state["esc"] == "key":
        QtTest.QTest.keyClick(dialog, QtCore.Qt.Key_Escape)
    elif state["esc"] == "click":
        button = dialog.findChild(QtWidgets.QPushButton)
        QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)


def timed(what, work):
    began = time.monotonic()
    work()
    QtWidgets.QApplication.processEvents()
    log("mesh_big_steps: %s took %.1f s" % (what, time.monotonic() - began))


def body():
    return m.body(NAME)


def a_open():
    from fission180 import mesh_progress

    mesh_progress.ON_SHOW = on_show
    m.mesh_tab()
    h.fit()
    state["faces"] = m.facets(body())
    h.check("about 400,000 faces", abs(state["faces"] - COUNT) < 3000, state["faces"])
    state["undo"] = App.ActiveDocument.UndoCount
    s.click_browser_row(NAME)
    timed("opening Remesh", lambda: h.ribbon("Remesh"))


def a_preview():
    state["esc"], state["windows"] = "key", []
    m.tick(m.panel().preview, True)


def a_stopped():
    h.check("one progress window, naming the step and the faces",
            len(state["windows"]) == 1 and state["windows"][0].startswith("Remesh: 39"), state["windows"])
    p = m.panel()
    h.check("the dialog stays and says so", p is not None and "Cancelled" in p.message.text(),
            p and p.message.text())
    h.check("the body as it was", m.facets(m.steps("MeshRemesh")[0]) == state["faces"])
    h.check("no window left", not [w for w in h.top_widgets() if w.isVisible() and
                                  w.objectName() == "Fission180MeshCombineProgress"])
    state["esc"], state["windows"] = False, []
    timed("OK of Remesh", lambda: h.task_button("OK"))


def a_done():
    h.check("dialog closed", m.panel() is None, m.panel() and m.panel().message.text())
    h.check("remeshed, closed", body().Fission180Type == "MeshRemesh" and m.facets(body()) < 10000
            and m.closed(body()), m.facets(body()))
    h.check("the progress window showed again", len(state["windows"]) == 1, state["windows"])
    h.check("one undo step", App.ActiveDocument.UndoCount == state["undo"] + 1,
            App.ActiveDocument.UndoNames)
    timed("Undo", i.undo)


def b_open():
    h.check("Ctrl+Z: the scan again", m.facets(body()) == state["faces"] and not m.steps("MeshRemesh"))
    s.click_browser_row(NAME)
    s.menu("MODIFY", "Smooth")


def b_preview():
    state["esc"] = "click"
    m.set_spin(m.panel().smoothness, 0.5)
    m.tick(m.panel().preview, True)


def b_cancel():
    h.check("Smooth stopped", "Cancelled" in m.panel().message.text(), m.panel().message.text())
    state["esc"] = False
    h.task_button("Cancel")


def b_gone():
    h.check("Cancel leaves nothing", m.panel() is None and not m.steps("MeshSmooth")
            and m.shown(body()) and App.ActiveDocument.UndoCount == state["undo"])
    s.click_browser_row(NAME)
    s.menu("PREPARE", "Generate Face Groups")


def c_groups():
    timed("OK of Generate Face Groups", lambda: h.task_button("OK"))


def c_cut():
    h.check("face groups step", body().Fission180Type == "MeshFaceGroups", body().Name)
    s.click_browser_row(NAME)
    h.ribbon("Reduce")


def c_reduce():
    m.choose(m.panel().reduce_target, "Proportion")
    m.set_spin(m.panel().proportion, 3)
    timed("OK of Reduce", lambda: h.task_button("OK"))


def c_done():
    h.check("3 % of the faces", abs(m.facets(body()) - 0.03 * state["faces"]) < 10, m.facets(body()))
    from fission180 import mesh_progress

    mesh_progress.ON_SHOW = None
    s.click_browser_row(NAME)
    esc_in_progress_window()
    s.menu("CONVERT", "Convert Mesh")


def esc_in_progress_window():
    """A person's Esc as soon as Convert Mesh's window is up (its events run meanwhile)."""
    timer = QtCore.QTimer()
    state["timer"], state["escaped"] = timer, 0

    def look():
        for window in QtWidgets.QApplication.topLevelWidgets():
            if window.objectName() == "Fission180ConvertMeshProgress" and window.isVisible():
                timer.stop()
                state["escaped"] += 1
                QtTest.QTest.keyClick(window, QtCore.Qt.Key_Escape)
                return

    timer.timeout.connect(look)
    timer.start(20)


def d_converted():
    p = m.panel()
    state["timer"].stop()
    h.check("Esc was pressed in Convert Mesh's window", state["escaped"] == 1, state["escaped"])
    h.check("the round faces' fitting was cancelled, no question of FreeCAD's",
            p is not None and "cancelled" in p.info.text(), p and p.info.text())
    h.task_button("Cancel")


def e_open():
    from fission180 import mesh_progress

    h.check("dialog closed", m.panel() is None)
    state["bodies"] = len(App.ActiveDocument.Objects)
    state["esc"], state["windows"] = "key", []
    state["after"], mesh_progress.SHOW_AFTER_S = mesh_progress.SHOW_AFTER_S, 0.0
    mesh_progress.ON_SHOW = on_show
    s.click_browser_row(NAME)
    s.menu("CONVERT", "Convert Mesh")


def e_stopped():
    from fission180 import mesh_progress

    mesh_progress.SHOW_AFTER_S, mesh_progress.ON_SHOW = state["after"], None
    p = m.panel()
    h.check("one window, looking for crossing faces", len(state["windows"]) == 1
            and state["windows"][0].startswith("Convert Mesh: looking"), state["windows"])
    h.check("the dialog stays and says that nothing was converted",
            p is not None and "Cancelled: the mesh was not converted" in p.message.text(),
            p and p.message.text())
    h.task_button("Cancel")


def d_end():
    h.check("dialog closed again", m.panel() is None)
    h.check("Cancel leaves the body as it was", m.shown(body())
            and len(App.ActiveDocument.Objects) == state["bodies"], App.ActiveDocument.Objects)
    h.shot("end")


h.run(
    "mesh_big_steps",
    [i.new_design("MeshBig")]
    + m.insert_file(ring_file())
    + [a_open, a_preview, a_stopped, a_done, b_open, b_preview, b_cancel, b_gone, c_groups, c_cut,
       c_reduce, c_done, d_converted, e_open, e_stopped, d_end],
    paced_by="state",
)
