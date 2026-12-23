#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Is a renderer folder whole? It makes two pictures, and they are measured.

    python3 tools/fission180/render/test_scene.py FOLDER [WORK]

A white ball that sends back 80 % of the light, under an even white light of 1 from all sides, is
0.8 bright everywhere, whatever the angle (physics: a matt surface under an even sky); beside it
the light itself is seen, 1.0. Then the same ball in the sun: its shadow on the ground is where the
sun's direction puts it, and as dark as the sky alone leaves it. The program runs in an environment of its own, so a library that
is missing from the folder is found out here and not on somebody's computer. The scene is
written by the workspace's own code (fission180/render_core.py). Needs numpy."""

import os
import subprocess
import sys
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.abspath(os.path.join(HERE, "..", "..", "..", "src", "Mod", "Fission180", "fission180"))
WHITE = 0.8  # what the ball sends back
ALLOWED = 0.01


def _code():
    """render_core and render_images without the rest of Fission 180 (whose package wants FreeCAD)."""
    package = types.ModuleType("fission180")
    package.__path__ = [MODULE]
    sys.modules.setdefault("fission180", package)
    import importlib

    return (
        importlib.import_module("fission180.render_core"),
        importlib.import_module("fission180.render_images"),
    )


def ball(np, rows=48, columns=96):
    """A round ball of radius 1 as triangles: (points, triangles, normals)."""
    up = np.linspace(0.0, np.pi, rows + 1)
    around = np.linspace(0.0, 2.0 * np.pi, columns, endpoint=False)
    u, a = np.meshgrid(up, around, indexing="ij")
    points = np.stack([np.sin(u) * np.cos(a), np.sin(u) * np.sin(a), np.cos(u)], axis=2)
    points = points.reshape(-1, 3)
    out = []
    for r in range(rows):
        for c in range(columns):
            here, right = r * columns + c, r * columns + (c + 1) % columns
            if r > 0:
                out.append((here, here + columns, right))
            if r < rows - 1:
                out.append((right, here + columns, right + columns))
    return points, np.array(out), points.copy()


def clean_environment():
    if os.name == "nt":
        root = os.environ["SystemRoot"]
        return {
            "SystemRoot": root,
            "PATH": os.path.join(root, "System32"),
            "TEMP": os.environ.get("TEMP", root),
        }
    return {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent"}


def picture(core, images, program, work, camera, what, size):
    """The renderer's own picture (linear light) of the white ball."""
    import numpy as np

    images.write_exr(
        os.path.join(work, "environment.exr"), images.environment(what["environment"], 2048, 0.0)
    )
    scene = core.Scene([-1.0, -1.0, -1.0], [1.0, 1.0, 1.0])
    made = core.material({"color": (1.0, 1.0, 1.0), "shininess": 0.0})
    made.update(color=[WHITE] * 3, roughness=1.0, ior=1.0)  # (matt only: no shine on top)
    scene.add_material("white", made)
    points, triangles, normals = ball(np)
    scene.add_mesh(points, triangles, normals, "white")
    with open(os.path.join(work, "scene.xml"), "w", encoding="utf-8") as handle:
        handle.write(scene.text(camera, size, what))
    out = os.path.join(work, "picture.exr")
    if os.path.exists(out):
        os.remove(out)
    done = subprocess.run(
        core.command(program, "scene.xml", "picture.exr", "standard"),
        cwd=work,
        env=clean_environment(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=600,
    )
    if done.returncode or not os.path.isfile(out):
        print(done.stdout.decode("utf-8", "replace")[-3000:])
        sys.exit("[Fission 180] renderer: STOPPED: it made no picture (exit code %s)" % done.returncode)
    return images.read_exr(out)


def main(folder, work):
    core, images = _code()
    program = core.find_program([os.path.abspath(folder)], os.name == "nt")
    if program is None:
        sys.exit("[Fission 180] renderer: STOPPED: there is no renderer in %s" % folder)
    os.makedirs(work, exist_ok=True)

    def near(what, got, right, allowed=ALLOWED):
        good = abs(got - right) <= allowed
        print("[Fission 180] renderer: %s %.4f, by physics %.4f%s"
              % (what, got, right, "" if good else ": WRONG"), flush=True)
        return good

    start = time.time()
    camera = core.Camera("orthographic", [0, -5, 0], [0, 1, 0], [0, 0, 1], 2.6)
    what = core.settings({"environment": "even", "background": "environment", "ground": False})
    even = picture(core, images, program, work, camera, what, (240, 160))
    good = [
        near("the ball's middle", float(even[50:110, 90:150, :3].mean()), WHITE),
        near("the ball near its outline", float(even[78:82, 64:70, :3].mean()), WHITE),
        near("the light itself", float(even[2:20, 2:20, :3].mean()), 1.0),
    ]
    # the sun's shadow on the ground, from above: where the sun's direction puts it, and only
    # what the sky gives is left there
    camera = core.Camera("orthographic", [0, 0, 5], [0, 0, -1], [0, 1, 0], 6.0)
    what = core.settings({"environment": "day"})
    shade = picture(core, images, program, work, camera, what, (160, 160))[..., 3]
    light = images.environment("day", 2048, 0.0)
    sun = images.directions(2048)[divmod(int(light.sum(axis=2).argmax()), 2048)]
    sky = light.copy()
    sky[light.max(axis=2) > 20.0] = 0.0
    away = -sun[:2] / (sun[0] ** 2 + sun[1] ** 2) ** 0.5
    spots = []
    for way in (1.75 * away, -1.75 * away):
        x, y = camera.project([(way[0], way[1], -1.0)], 160, 160)[0]
        spots.append(float(shade[int(y) - 2 : int(y) + 3, int(x) - 2 : int(x) + 3].mean()))
    # (the ball hides a part of the sky too: it is at least as dark as without the sun)
    lost = 1.0 - images.ground_light(sky) / images.ground_light(light)
    good.append(near("the sun's shadow", spots[0], lost + 0.08, 0.08))
    good.append(near("no shadow on the other side", spots[1], 0.05, 0.08))
    print("[Fission 180] renderer: two pictures in %.1f s" % (time.time() - start), flush=True)
    if not all(good):
        sys.exit("[Fission 180] renderer: STOPPED: a picture is not what physics says")
    return True


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    import tempfile

    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else tempfile.mkdtemp(prefix="fission180-render"))
