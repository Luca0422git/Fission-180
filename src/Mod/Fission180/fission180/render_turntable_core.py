# SPDX-License-Identifier: LGPL-2.1-or-later
"""The turntable's arithmetic (render_turntable.py): the design turned, told by its camera and lamps; what
it covers while it turns; a time in words. No FreeCAD, no Qt."""

import copy
import math

from . import render_core as core
from .i18n import trn


def turned(camera, scene, middle, degrees):
    """(camera, scene) as the part sees them after it was turned by `degrees`: gone round the other
    way about the upright line through `middle`."""
    a = math.radians(-degrees)
    c, s = math.cos(a), math.sin(a)

    def way(v):
        return (c * v[0] - s * v[1], s * v[0] + c * v[1], v[2])

    def place(p):
        x, y, z = way([float(p[i]) - float(middle[i]) for i in range(3)])
        return [x + float(middle[0]), y + float(middle[1]), z + float(middle[2])]

    out = core.Camera(camera.kind, place(camera.position), way(camera.forward), way(camera.up), camera.extent)
    scene = copy.deepcopy(scene)
    scene["rotation"] = scene["rotation"] - degrees
    scene["focus"] = place(scene["focus"]) if scene["focus"] else []
    for lamp in scene["lamps"]:
        lamp["at"], lamp["azimuth"] = place(lamp["at"]), lamp["azimuth"] - degrees
    return out, scene


def swept(box):
    """Points round all that the design covers while it turns: the rims of the cylinder it stays in."""
    low, high = box
    middle = [(a + b) / 2.0 for a, b in zip(low, high)]
    wide = math.hypot(high[0] - low[0], high[1] - low[1]) / 2.0
    ring = [k * math.pi / 18.0 for k in range(36)]
    return [
        (middle[0] + wide * math.cos(a), middle[1] + wide * math.sin(a), z) for z in (low[2], high[2]) for a in ring
    ]


def in_sight(camera, box, size):
    """The camera, moved back or aside when the turning design would leave the picture."""
    points = swept(box)
    if camera.kind == "perspective" and min(camera.depth(p) for p in points) <= 0.0:
        return camera.fitted(points, size)
    at = camera.project(points, *size)
    if at.min() >= 0.0 and at[:, 0].max() <= size[0] and at[:, 1].max() <= size[1]:
        return camera
    return camera.fitted(points, size)


def in_words(seconds):
    """A time as a person says it: "40 seconds", "12 minutes", "2 hours 10 minutes"."""
    if seconds < 90:
        count = int(round(seconds / 5.0) * 5) if seconds > 20 else int(round(seconds))
        return trn("{n} second", "{n} seconds", max(1, count))
    minutes = int(round(seconds / 60.0))
    if minutes < 90:
        return trn("{n} minute", "{n} minutes", minutes)
    hours, minutes = divmod(int(round(seconds / 600.0)) * 10, 60)
    if not minutes:
        return trn("{n} hour", "{n} hours", hours)
    return trn("{n} hour {minutes} minutes", "{n} hours {minutes} minutes", hours, minutes="%d" % minutes)
