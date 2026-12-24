# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the mold filling estimate is compared with: melt in a wide slot between cold walls, worked out
in full on a grid along the flow and across the wall. Every column carries heat along with the melt (and
across, where the profile of the speed changes along the way), conducts it to the walls and is heated by
the shearing; the front puts what arrives everywhere across the wall. It takes seconds for a slot, so it is no way to fill a part. Written for these tests from the
equations of the flow and of heat (not from another program)."""

import math

import numpy as np

from fission180 import simulation_molding_core as molding


def slot_pressure(plastic, melt, mold, h, long, seconds, columns=40, across=30, heated=True):
    """MPa at the gate when a slot `long` x h (mm) is full after `seconds` at an even rate."""
    return slot(plastic, melt, mold, h, long, seconds, columns, across, heated)[0]


def slot(plastic, melt, mold, h, long, seconds, columns=40, across=30, heated=True):
    """(MPa at the gate, the heat that is missing over the heat the walls took: 0 when none is lost)."""
    n, tau, *_rest = plastic["viscosity"]
    tau = tau * 1e-6
    # the Cross law upside down: x = still viscosity x rate / tau* from stress / tau*
    x = np.geomspace(1e-12, 1e12, 4000)
    log_x, log_s = np.log(x), np.log(x / (1.0 + x ** (1.0 - n)))
    half = h / 2.0
    edge = half * np.linspace(0.0, 1.0, across + 1) ** 1.6  # (from the wall, close together there)
    y, wide = 0.5 * (edge[1:] + edge[:-1]), np.diff(edge)
    z = half - y
    spread = molding.spread(plastic)
    store = plastic["dense"] * plastic["heat"] * 1e-6  # MPa per K
    dx, speed = long / columns, long / seconds
    dt = dx / speed
    left = spread * dt / (np.concatenate([[y[0]], np.diff(y)]) * wide)
    right = np.append(spread * dt / (np.diff(y) * wide[:-1]), 0.0)
    warm = np.full((columns, across), float(melt))
    needs = lost = made = 0.0
    for step in range(columns):
        now = warm[: step + 1]
        still = np.exp(np.minimum(molding._log_still(plastic, now), 60.0)) * 1e-6
        still = np.where(now <= plastic.get("sets", plastic["eject"]), 1e300, still)

        def rates(log_slope):
            stress = np.exp(log_slope)[:, None] * z
            return stress, tau / still * np.exp(np.interp(np.log(stress / tau), log_s, log_x))

        low, high = np.full(step + 1, -12.0), np.full(step + 1, 8.0)
        for _k in range(40):  # (the slope that pushes the melt at the speed asked for)
            slope = 0.5 * (low + high)
            fast = (rates(slope)[1] * z * wide).sum(axis=1) / half > speed
            high, low = np.where(fast, slope, high), np.where(fast, low, slope)
        stress, rate = rates(slope)
        u = np.cumsum(rate * wide, axis=1) - 0.5 * rate * wide
        u *= (speed * half / (u * wide).sum(axis=1))[:, None]
        needs = float(np.exp(slope).sum() * dx)
        after = warm.copy()
        for j in range(step + 1):
            # what comes in is what the column before has at the end of the step, as the column itself: with
            # one of them at the start and the other at the end the melt would hardly carry any heat
            if j == 0:
                before, comes = np.full(across, float(melt)), u[0]
            elif j == step:  # (the front: mixed)
                before, comes = (after[j - 1] * u[j - 1] * wide).sum() / (speed * half), u[j]
            else:
                before, comes = after[j - 1], u[j - 1]
            along = u[j] * dt / dx
            # the speed away from the wall at the borders of the cells: no melt is lost
            up = np.concatenate([[0.0], np.cumsum((comes - u[j]) * wide)]) * dt / dx
            up[-1] = 0.0
            away, back = np.maximum(up, 0.0), np.maximum(-up, 0.0)
            carries = np.diag(1.0 + along + left + right + (away[1:] + back[:-1]) / wide)
            carries -= np.diag(left[1:] + away[1:-1] / wide[1:], -1)
            carries -= np.diag(right[:-1] + back[1:-1] / wide[:-1], 1)
            gains = dt * stress[j] * rate[j] / store if heated else np.zeros(across)
            rest = warm[j] + comes * dt / dx * before + gains
            rest[0] += left[0] * mold
            after[j] = np.linalg.solve(carries, rest)
            lost += left[0] * wide[0] * (after[j][0] - mold)
            made += float((gains * wide).sum())
        if step + 1 < columns:
            after[step + 1] = float((after[step] * u[step] * wide).sum() / (u[step] * wide).sum())
        warm = after
    kept = float(((warm - melt) * wide).sum())
    return needs, (kept + lost - made) / max(lost, 1e-30)


def newton_slot(viscosity, h, long, seconds):
    """The same for a plain liquid with walls as hot as the melt: 12 η L² / (h² t)."""
    return 12.0 * viscosity * long * long / (h * h * seconds)


def plate_middle(spread, h, seconds, melt, mold):
    """°C in the middle of a plate put between cold walls: the exact series."""
    total = 0.0
    for k in range(40):
        m = 2 * k + 1
        total += (-1) ** k / m * math.exp(-((m * math.pi) ** 2) * spread * seconds / (h * h))
    return mold + (melt - mold) * 4.0 / math.pi * total
