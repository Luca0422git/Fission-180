#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Is a renderer folder whole? It makes one picture, and the picture is measured.

    python3 tools/fission180/render/test_scene.py FOLDER [WORK]

A white ball that sends back 80 % of the light, under an even white light of 1 from all sides, is
0.8 bright everywhere, whatever the angle (physics: a matt surface under an even sky); beside it
the light itself is seen, 1.0. The program runs in an environment of its own, so a library that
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


def main(folder, work):
    import numpy as np

    core, images = _code()
    program = core.find_program([os.path.abspath(folder)], os.name == "nt")
    if program is None:
        sys.exit("[Fission 180] renderer: STOPPED: there is no renderer in %s" % folder)
    os.makedirs(work, exist_ok=True)
    images.write_exr(os.path.join(work, "environment.exr"), images.environment("even", 256, 0.0))
    scene = core.Scene([-1.0, -1.0, -1.0], [1.0, 1.0, 1.0])
    made = core.material({"color": (1.0, 1.0, 1.0), "shininess": 0.0})
    made.update(color=[WHITE] * 3, roughness=1.0, ior=1.0)  # (matt only: no shine on top)
    scene.add_material("white", made)
    points, triangles, normals = ball(np)
    scene.add_mesh(points, triangles, normals, "white")
    camera = core.Camera("orthographic", [0, -5, 0], [0, 1, 0], [0, 0, 1], 2.6)
    what = core.settings({"environment": "even", "background": "environment", "ground": False})
    text = scene.text(camera, (240, 160), what)
    with open(os.path.join(work, "scene.xml"), "w", encoding="utf-8") as handle:
        handle.write(text)
    out = os.path.join(work, "picture.exr")
    if os.path.exists(out):
        os.remove(out)
    start = time.time()
    done = subprocess.run(
        core.command(program, "scene.xml", "picture.exr", "standard"),
        cwd=work,
        env=clean_environment(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=600,
    )
    said = done.stdout.decode("utf-8", "replace")
    if done.returncode or not os.path.isfile(out):
        print(said[-3000:])
        sys.exit("[Fission 180] renderer: STOPPED: it made no picture (exit code %s)" % done.returncode)
    picture = images.read_exr(out)
    light = images.ground_light(images.environment("even", 256, 0.0))
    light = float(np.mean(light))
    middle = float(picture[50:110, 90:150, :3].mean())
    edge = float(picture[78:82, 64:70, :3].mean())  # (near the outline: another angle)
    sky = float(picture[2:20, 2:20, :3].mean())
    print(
        "[Fission 180] renderer: %.1f s; ball %.4f in its middle, %.4f near its edge (physics: %.4f); "
        "the light %.4f (%.4f)" % (time.time() - start, middle, edge, WHITE * light, sky, light)
    )
    for name, got, right in (("middle", middle, WHITE * light), ("edge", edge, WHITE * light),
                             ("light", sky, light)):
        if abs(got - right) > ALLOWED * max(1.0, right):
            sys.exit("[Fission 180] renderer: STOPPED: the %s is %.4f, not %.4f" % (name, got, right))
    return True


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    import tempfile

    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else tempfile.mkdtemp(prefix="fission180-render"))
