# SPDX-License-Identifier: LGPL-2.1-or-later
"""A quick stand-in for the air solver (air_heat_core.solve), for tests of everything around it: the
dialogs, the results' display, save and reopen. The numbers are made up but add up: every body is
warmer than the room by its heat and a little of its neighbours', the air rises over the hot ones
and goes along every fan."""

import numpy as np

from fission180 import air_grid_core as ag


def solve(case, options=None, progress=None, kelvin_per_watt=8.0, converged=True, swing=0.0):
    options = options or ag.Options()
    grid = ag.make_grid(case, ag.Options(cells=min(options.cells, 60000), gap_cells=2))
    label, openings, notes = ag.rasterize(case, grid)
    for n in range(5):
        if progress is not None and progress(n / 5.0, "Round %d" % n, {"round": n}) is False:
            raise ag.Stopped()
    centers = np.stack(np.meshgrid(*grid.centers(), indexing="ij"), axis=-1)
    temperature = np.full(grid.shape, float(case.ambient))
    velocity = np.zeros(grid.shape + (3,))
    made = sum(s.power for s in case.solids)
    up = -np.asarray(case.gravity, float)
    up = up / np.linalg.norm(up) if np.linalg.norm(up) else up
    span = float(np.linalg.norm(np.subtract(case.hi, case.lo)))
    for n, solid in enumerate(case.solids):
        cells = label == n
        if not cells.any() or not solid.power:
            continue
        middle = centers[cells].mean(axis=0)
        size = max(float(np.ptp(centers[cells], axis=0).max()), 1.0)
        far = np.linalg.norm(centers - middle, axis=-1)
        near = np.exp(-far / (2.0 * size))
        temperature += kelvin_per_watt * solid.power * near
        velocity += 0.1 * near[..., None] * up
    for fan in case.fans:
        lo, hi = np.asarray(fan.lo, float), np.asarray(fan.hi, float)
        axis = fan.axis if fan.axis is not None else int(np.argmin(hi - lo))
        off = centers - (lo + hi) / 2.0
        off[..., axis] = 0.0
        near = np.exp(-np.linalg.norm(off, axis=-1) / (0.1 * span))
        velocity[..., axis] += fan.way * near * 2.0
    velocity[label >= 0] = 0.0
    solids = []
    for n, solid in enumerate(case.solids):
        t = temperature[label == n]
        t = t if len(t) else np.array([np.nan])
        solids.append(
            ag.SolidResult(solid.name, float(t.max()), float(t.mean()), float(t.min()), solid.power,
                           0.8 * solid.power, 0.2 * solid.power, 1.5, int((label == n).sum()))
        )
    fans = []
    for fan in case.fans:
        flow = fan.flow if fan.flow is not None else 0.5 * max(q for q, _p in fan.curve)
        fans.append(ag.FanResult(fan.name, flow, 5.0, 1.0, case.ambient + 2.0))
    vents = [ag.VentResult(v.name, 0.0, 0.001, case.ambient + 5.0, 0.4, 0.5 * made) for v in case.vents]
    words = "The airflow settled." if converged else "The airflow kept changing."
    steady = "settled" if converged else "moving"
    if swing:  # (the full width; `converged` says whether it is little enough for a verdict)
        steady = "swings" if converged else "moving"
        words = "Swings a little: about the same all the time." if converged else "Not settled: the air keeps swinging, by some degrees."
        for solid in solids:
            solid.swing, solid.peak = swing, solid.highest + swing / 2.0
    out = ag.Result(
        grid=grid, solid=label, temperature=temperature, velocity=velocity, pressure=np.zeros(grid.shape),
        turbulence=np.zeros(grid.shape), solids=solids, fans=fans, vents=vents, sides={},
        balance=ag.Balance(made, 0.8 * made, 0.0, 0.2 * made, 0.001, 0.0),
        converged=converged, words=words, notes=notes, history=[], seconds=0.1,
    )
    out.steady = steady
    return out


def install():
    from fission180 import cooling

    cooling.solver = solve
