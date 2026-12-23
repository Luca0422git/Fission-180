# SPDX-License-Identifier: LGPL-2.1-or-later
"""The tooltip pictures of the Electronics Cooling study (SIMULATION > COOLING and its results):

    tools/fission180/make_tip_pictures.sh tools/fission180/tip_pictures_cooling.py [picture ...]

The demo is a plastic case with a board, a chip of 4 W, a fan's hole in one end and slots in the other
(the design of the study's tests). The results come from Fission 180's own air solver on a small grid."""

import tip_pictures as tp
import tip_pictures_simulation as base
import tip_pictures_workspaces as ws

del tp.PICTURES[:]  # (importing `base` lists all of its own pictures: only the ones below are made here)

CELLS = 40000


def demo(items=True):
    from fission180 import cooling, cooling_core
    from fission180 import simulation as sim
    from Fission180Tests.headless import cooling_designs as designs

    cooling_core.GRIDS = tuple((key, words, CELLS) for key, words, _n in cooling_core.GRIDS)
    tp.new_design("Case")
    parts = designs.boxed(tp.doc(), vents=True, fan=True)
    study = sim.create_study(tp.doc(), cooling_core.KIND)
    sim.add_item(study, "load", "part_heat", [(parts["chip"], "")], {"power": 4.0, "limited": True, "limit": 85.0})
    sim.add_item(study, "load", "circuit_board", [(parts["board"], "")])
    sim.add_item(study, "load", "fan", [(parts["case"], designs.round_hole(parts["case"]))], {"flow": 5.0})
    cooling.set_settings(study, {"grid": "fast"})
    parts["lid"].ViewObject.Visibility = False
    tp.recompute()
    return parts, study


def panel_picture(open_it):
    base.enter()
    try:
        open_it()
        panel = tp.wait_for_panel()
        tp.settle()
        return tp.dialog_picture(ws.trim_panel(tp.grab(panel)))
    finally:
        base.leave()


def _solve(study):
    """Here and now: the study's solver is a thread of this program, and tp.wait_for sleeps with Python's lock
    held, so behind the Solve dialog it would hardly get a turn."""
    from fission180 import simulation

    simulation.solve(study, timeout=600)
    tp.settle()


@tp.picture("sim_cooling.png")
def cooling_dialog():
    from fission180 import cooling_ui
    from fission180 import simulation as sim

    _parts, study = demo()
    item = sim.items(study, "load")[0]
    return panel_picture(lambda: cooling_ui.open_cooling(study, item=item))


@tp.picture("sim_airflow.png")
def airflow():
    from fission180 import cooling_ui

    _parts, study = demo()
    return panel_picture(lambda: cooling_ui.open_airflow(study))


@tp.picture("simr_cooling.png")
def results():
    """The parts in their colours with the air's way past them."""
    from fission180 import cooling_view

    parts, study = demo()
    base.enter()
    try:
        _solve(study)
        session = base.results(study)
        ws.look((-1, 1, -0.75))
        layer = cooling_view.layer(session)
        layer.set(what="nothing", lines=True)
        tp.settle()
        return base.view_picture(parts["case"])
    finally:
        base.leave()
