# SPDX-License-Identifier: LGPL-2.1-or-later
"""Long-running jobs while their design is closed (bug hunt, 2026-12-18; FreeCAD closes every
design when Fission 180 quits, so this is also what quitting mid-job does). Real input for the
commands; the setups are made by script, the designs are closed as the tab's close does.

  G  MANUFACTURE > Generate on a plate's setup; the design closed while the engine runs:
     the generating stops, the engine's process ends, nothing is left running.
  P  MANUFACTURE > Simulate playing; the design closed: the player closes with it (it drew
     the stock into a view that was gone), nothing is said as a fault.
  S  SIMULATION > Solve of a cantilever; the design closed while it meshes or solves: the
     solve stops, the progress shows no running job, the solver's process ends, its
     temporary folder goes.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import cam_steps as cam
from Fission180Tests.gui import harness as h

s = {}


# -- G: Generate -------------------------------------------------------------------------------------
def build(name):
    def step():
        from fission180 import manufacture_core as core

        m = cam.cam()
        doc = cam.doc()
        s[name] = doc.Name
        setup = m.create_setup(
            doc,
            {
                "stock": {"side": 2.0, "top": 1.0},
                "wcs": {"origin": "stock_point", "box_point": [-1, -1, 1]},
            },
        )
        m.add_operation(setup, "face", [], {"tool": core.make_tool("flat", 10.0, number=1)})
        m.add_operation(
            setup,
            "contour2d",
            [(cam.body(), cam.bottom_face())],
            {
                "tool": core.make_tool("flat", 6.0, number=2),
                "passes": {"multiple_depths": True, "stepdown": 2.0},
            },
        )
        doc.recompute()

    step.__name__ = "build_" + name
    return step


def enter(tag):
    def step():
        h.check("%s: Manufacture" % tag, cam.enter())

    step.__name__ = "enter_" + tag
    return step


def g_generate():
    h.ribbon("Generate")


def _run():
    return cam.ui_module().STATE["run"]


g_generate.done = lambda: _run() is not None and getattr(_run(), "_process", None) is not None
g_generate.done_what = "the toolpath engine is running"
g_generate.while_busy = True


def g_close():
    s["engine"] = _run()._process
    App.closeDocument(s["gen"])


g_close.while_busy = True
g_close.done = lambda: not cam.ui_module().generating()
g_close.done_what = "the generating stopped"


def g_after():
    h.check("the design is closed", s["gen"] not in App.listDocuments())
    proc = s.get("engine")
    if proc is not None:
        try:
            proc.wait(timeout=10)
        except Exception:
            pass
    h.check("the engine's process ended", proc is None or proc.poll() is not None)
    h.check("nothing generating", not cam.ui_module().generating())


# -- P: Simulate -------------------------------------------------------------------------------------
def p_generate():
    h.ribbon("Generate")


p_generate.done = lambda: cam.generated()
p_generate.done_what = "the toolpaths were generated"
p_generate.timeout_s = 300


def p_simulate():
    h.ribbon("Simulate")


p_simulate.done = lambda: cam.player() is not None
p_simulate.done_what = "the Simulate player is open"


def p_play():
    cam.player_button("play")


p_play.while_busy = True


def p_close():
    from fission180 import manufacture_simulate_ui

    s["player"] = manufacture_simulate_ui.OPEN["player"]
    h.check("it plays", s["player"] is not None and s["player"].playing)
    App.closeDocument(s["sim_cam"])


p_close.while_busy = True
p_close.done = lambda: cam.player() is None
p_close.done_what = "the player closed with its design"


def p_after():
    from fission180 import manufacture_simulate_ui

    h.check("the design is closed", s["sim_cam"] not in App.listDocuments())
    player = s.get("player")
    alive = manufacture_simulate_ui._alive(player) if player is not None else False
    h.check("the player is gone", not alive or not player.isVisible())
    h.check("it stopped playing", not alive or not player.timer.isActive())


# -- S: Solve ------------------------------------------------------------------------------------------
def s_setup():
    import Part

    from fission180 import bodies, simulation

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("JobsSolve")
    s["solve"] = doc.Name
    base = doc.addObject("Part::Feature", "BeamShape")
    base.Shape = bodies.baked(Part.makeBox(100, 10, 10))
    body = doc.addObject("PartDesign::Body", "Beam")
    body.BaseFeature = base
    doc.recompute()
    base.Visibility = False
    study = s["study"] = simulation.create_study(doc)
    simulation.set_settings(study, {"mesh": {"size_pct": 2.0}})
    faces = body.Shape.Faces
    root = [i for i, f in enumerate(faces, 1) if abs(f.CenterOfMass.x) < 1e-6][0]
    tip = [i for i, f in enumerate(faces, 1) if abs(f.CenterOfMass.x - 100) < 1e-6][0]
    simulation.add_item(study, "constraint", "fixed", [(body, "Face%d" % root)])
    simulation.add_item(
        study, "load", "force", [(body, "Face%d" % tip)],
        {"direction": "vector", "vector": [0, 0, -1], "magnitude": 100.0},
    )
    doc.recompute()
    Gui.SendMsgToActiveView("ViewFit")


def _solve_run():
    from fission180 import simulation_solve_dialog

    return simulation_solve_dialog.RUN


def s_start():
    from fission180 import simulation_solve_dialog

    h.check("the solve starts", simulation_solve_dialog.start([s["study"]]))


s_start.done = lambda: _solve_run()["job"] is not None and _solve_run()["job"].stage in (
    "mesh", "solve", "write"
)
s_start.done_what = "the solve is meshing or solving"
s_start.while_busy = True
s_start.timeout_s = 120


def s_close():
    job = _solve_run()["job"]
    s["job"] = job
    s["work"] = getattr(job, "work", None)
    App.closeDocument(s["solve"])


s_close.while_busy = True
s_close.done = lambda: _solve_run()["job"] is None
s_close.done_what = "the solve stopped"
s_close.timeout_s = 120


def s_after():
    job = s.get("job")
    h.check("the design is closed", s["solve"] not in App.listDocuments())
    h.check("no solve running", _solve_run()["job"] is None)
    process = getattr(job, "_process", None) if job is not None else None
    h.check("the solver's process ended", process is None or process.poll() is not None)
    work = s.get("work")
    h.check("its temporary folder went", not work or not os.path.isdir(work), work)


h.run(
    "jobs_close_hunt",
    [
        cam.new_plate("JobsGenerate"),
        build("gen"),
        enter("G"),
        g_generate,
        g_close,
        g_after,
        cam.new_plate("JobsSimulate"),
        build("sim_cam"),
        enter("P"),
        p_generate,
        p_simulate,
        p_play,
        p_close,
        p_after,
        s_setup,
        s_start,
        s_close,
        s_after,
    ],
    paced_by="state",
)
