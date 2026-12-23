# SPDX-License-Identifier: LGPL-2.1-or-later
"""The second version of the RENDER workspace measured (docs/fission180/dev/briefs/track-f2.md),
with the real renderer and without a window, as render_check.py does the first:

    FISSION180_RENDERER=<folder of the renderer> \\
    freecadcmd -c "from Fission180Tests.headless import render2_check as c; c.main()"

  relief    a knurl's flanks stand at 45 degrees (the cosine law under a lamp straight above) and its
            grooves 1.41 mm apart; twice the Scale: twice as far apart, the same slopes; brushed metal
            stretches a lamp's reflection across its strokes; the switch off: flat
  live      the picture that gets finer (render_live.Live): the mean of its passes is the picture one
            long run gives; its noise falls with the root of the number of light paths; a change is
            shown and only what changed is read again; pause, close and their processes

FISSION180_RENDER_CHECKS="live ..." runs some of them; FISSION180_RENDER_OUT keeps the pictures.
Prints "[Fission 180] render check ok|BAD <what>" and "[Fission 180] render check done <n>"."""

import os
import time

import FreeCAD as App

from Fission180Tests.headless import render_check as first
from Fission180Tests.headless.render_check import ball, block, design, picture, say

V = App.Vector


# -- live ---------------------------------------------------------------------------------------------
def _until(live, test, seconds=60.0):
    """Turns of the live picture until test() or the time is over; how long it took."""
    began = time.time()
    while not test() and time.time() - began < seconds:
        live.poll()
        time.sleep(0.005)
    return time.time() - began


def _view(doc, size, view="iso"):
    from fission180 import render

    return render.standard_camera(*render.box_of(render.visible(doc)), view=view, shape=size)


def live():
    import numpy as np

    from fission180 import appearance, bodies, render, render_live

    doc = design()
    base = block(doc, (40, 30, 6), color=(0.75, 0.75, 0.75), shine=0.4)
    top = ball(doc, 9.0, at=(20, 15, 15), color=(0.8, 0.15, 0.1), shine=0.9)
    size = (240, 180)
    scene = dict(render.scene_settings(doc), environment="studio", ground=True)
    camera = _view(doc, size)

    # the noise and the mean, without the renderer's cleaning
    one = render_live.Live(doc, limit=128, denoise=False)
    one.show(camera, size, scene)
    took = _until(one, lambda: one.pixels is not None)
    say(one.small and one.pixels.shape[:2] == (60, 80), "a rough picture first", "after %.2f s" % took)
    lights = {}
    while one.state not in ("done", "failed") and one.seconds < 120:
        if one.poll():
            lights[one.paths] = one.light.copy()
        time.sleep(0.005)
    say(one.state == "done" and one.paths == 128, "it ends at its limit",
        "%d paths, passes at %s, %.1f s" % (one.paths, sorted(lights), one.seconds))
    truth = render_live.Live(doc, limit=640, denoise=False)
    truth.show(camera, size, scene)
    seed_away = 1000
    plain = render_live.core.next_pass  # (one long run instead of passes, other random numbers)
    render_live.core.next_pass = lambda done, *_a, **_k: 640 if not done else 0
    try:
        _until(truth, lambda: truth.small and truth.pixels is not None)
        truth.passes = seed_away
        _until(truth, lambda: truth.state in ("done", "failed"), 120)
    finally:
        render_live.core.next_pass = plain
    say(truth.paths == 640, "one long run to compare with", truth.state)
    whole = truth.light[..., :3]
    mean = float(one.light[..., :3].mean()) / float(whole.mean())
    say(abs(mean - 1.0) < 0.004, "the mean of the passes is the long run's light", "%.4f of it" % mean)
    counts = [n for n in sorted(lights) if n]
    noise = {n: float(np.sqrt(np.mean((np.minimum(lights[n][..., :3], 2) - np.minimum(whole, 2)) ** 2))) for n in counts}
    low, high = counts[1], counts[-1]
    # the error of n paths against 640: the root of (1/n + 1/640)
    want = np.sqrt((1.0 / low + 1.0 / 640) / (1.0 / high + 1.0 / 640))
    got = noise[low] / noise[high]
    say(0.7 * want < got < 1.5 * want, "the noise falls as the light paths grow",
        "%d to %d paths: %.2f times less (%.2f by the root of n)" % (low, high, got, want))
    truth.close()
    one.close()

    # what a person sees: cleaned, the same picture as Render's
    live = render_live.Live(doc)
    live.show(camera, size, scene)
    _until(live, lambda: live.paths >= 96)
    file, _c = picture(doc, "live_file", scene, size, camera=camera, quality="standard")
    first_file(live.pixels, "live")
    apart = np.abs(live.pixels.astype(int) - file.astype(int))
    say(float(apart.mean()) < 1.5 and float(np.percentile(apart, 99)) < 14, "as Render makes it",
        "%.2f of 255 apart in the mean, %d at the 99th of a hundred" % (apart.mean(), np.percentile(apart, 99)))

    # a change
    reads = live.reads
    live.design_changed()
    before = live.paths
    _until(live, lambda: not live.stale)
    say(live.reads == reads and live.paths >= before, "nothing changed: nothing read, it goes on")
    appearance.set_body(top, appearance.custom((0.1, 0.2, 0.85), 0.9, 0.0))
    live.design_changed()
    took = _until(live, lambda: not live.stale and live.passes > 0)
    middle = live.pixels[tuple(int(v / 3) for v in camera.project([(20, 15, 15)], *size)[0][::-1])]
    say(middle[2] > 1.5 * middle[0], "a new color shows", "%s after %.2f s" % ([int(c) for c in middle], took))
    say(live.reads == reads + 1, "only that body was read again", live.reads - reads)
    bodies.set_shown(top, False)
    live.design_changed()
    _until(live, lambda: not live.stale and live.passes > 1)
    seen = live.pixels[tuple(int(v) for v in camera.project([(20, 15, 15)], *size)[0][::-1])]
    say(abs(int(seen[2]) - int(seen[0])) < 25, "a hidden body goes", [int(c) for c in seen])
    bodies.set_shown(base, False)
    live.design_changed()
    _until(live, lambda: live.state == "failed", 5)
    say("nothing to render" in live.message, "everything hidden: it says so", live.message)
    bodies.set_shown(base, True)
    live.design_changed()
    _until(live, lambda: live.state == "rendering" and not live.stale and live.passes > 1)
    say(live.state == "rendering" and live.passes > 1, "and comes back", live.state)

    # another view: how soon it answers; pause; the end
    for n, view in enumerate(("front", "top", "iso")):
        turned = _view(doc, size, view)
        live.show(turned, size, scene)
        took = _until(live, lambda: live.passes > 0)
    say(took < 4.0, "a turned view has its rough picture soon", "%.2f s" % took)
    _until(live, lambda: live.paths >= 8)
    live.pause(True)
    kept, spent = live.paths, live.seconds
    _until(live, lambda: live._work is None, 5)
    time.sleep(0.2)
    say(live._work is None and live.poll() is False and live.seconds - spent < 0.01, "paused: nothing runs")
    live.pause(False)
    _until(live, lambda: live.paths > kept)
    say(live.paths > kept, "it goes on where it was", "%d, then %d paths" % (kept, live.paths))
    _until(live, lambda: live._work is not None and live._work._process is not None, 20)
    pid, folder = live._work._process.pid, live.folder
    live.close()
    say(not first._runs(pid) and not os.path.exists(folder) and not render._LIVE, "closed: nothing is left")
    App.closeDocument(doc.Name)


# -- relief ---------------------------------------------------------------------------------------------
class Lamp:
    """Within `with`: the environment "even" is one round lamp in black, seen in this direction."""

    def __init__(self, direction, degrees=3.0, light=300.0):
        self.how = (direction, degrees, light)

    def __enter__(self):
        import numpy as np

        from fission180 import render
        from fission180 import render_images as images

        direction, degrees, light = self.how
        d = images.directions(images.ENV_WIDTH)
        toward = np.array(direction, dtype=float) / np.linalg.norm(direction)
        lit = (d @ toward) > np.cos(np.radians(degrees / 2.0))
        self.before = dict(render._SKIES)
        render._SKIES.clear()
        render._SKIES["even"] = np.repeat(lit[..., None] * np.float32(light), 3, axis=2)

    def __exit__(self, *_a):
        from fission180 import render

        render._SKIES.clear()
        render._SKIES.update(self.before)


def _plate(texture, scale=100.0, rotation=0.0, metal=False, size=(20, 20)):
    """A design of one plate, 20 x 20 mm, with this pattern (its color all one)."""
    from fission180 import appearance

    doc = design()
    body = block(doc, (size[0], size[1], 2))
    color = (0.6, 0.6, 0.6)
    look = appearance.custom(color, 0.75 if metal else 0.0, 0.0)
    if texture:
        look.update(texture=texture, scale=scale, rotation=rotation, pattern_color=list(color))
    if metal:
        look["group"] = "Metal"
    appearance.set_body(body, look)
    return doc


def _above(doc, mm, pixels):
    """The light (linear, one number a pixel) of the plate's middle, mm wide, seen from above."""
    from fission180 import render, render_images as images

    camera = render.core.Camera("orthographic", (10, 10, 50), (0, 0, -1), (0, 1, 0), mm)
    path = os.path.join(first._folder(), "relief.png")
    light = []
    plain = images.developed
    images.developed = lambda rgba, *a, **k: light.append(rgba[..., 1].copy()) or plain(rgba, *a, **k)
    try:
        options = {"path": path, "width": pixels, "height": pixels, "camera": camera, "quality": "draft"}
        options["scene"] = dict(render.scene_settings(doc), **SCENE)
        job = render.Job(doc, dict(options, denoise=False))
        if job.wait(120.0) != "done":
            say(False, "a picture from above", job.message)
    finally:
        images.developed = plain
    import numpy as np

    light = np.concatenate(light)
    return np.minimum(light, 3.0 * np.median(light))  # (a stray bright pixel counts for hundreds)


SCENE = {"environment": "even", "ground": False, "background": "color"}


def _pitch(light, mm):
    """How far apart (mm) the lines of a picture `mm` wide lie, along its strongest slanted wave."""
    import numpy as np

    size = light.shape[0]
    window = np.hanning(size)
    wave = np.abs(np.fft.rfft2((light - light.mean()) * window[:, None] * window[None, :], s=(4 * size, 4 * size)))
    wave[:12] = wave[-12:] = 0.0  # (not the picture's middle brightness, nor waves along an edge:
    wave[:, :12] = 0.0  # both sets of grooves together repeat along those, too)
    row, column = np.unravel_index(int(wave.argmax()), wave.shape)
    row = row - 4 * size if row > 2 * size else row
    return 4.0 * mm / float(np.hypot(row, column))


def relief():
    import numpy as np

    from fission180 import render_relief

    known = render_relief.RELIEFS["knurl"]
    render_relief.RELIEFS["knurl"] = known[:4] + (0.0,)  # (no painted light: only the lamp's)
    try:
        _slopes(np)
    finally:
        render_relief.RELIEFS["knurl"] = known
    # a lamp's reflection in brushed metal, seen from above in a perspective
    spread = {}
    with Lamp((0, 0, 1), degrees=6.0):
        for rotation in (0.0, 90.0):
            doc = _plate("brushed", rotation=rotation, metal=True)
            spread[rotation] = _glare(doc)
            App.closeDocument(doc.Name)
    say(spread[0.0][1] > 1.8 * spread[0.0][0], "strokes left to right: the lamp's reflection is a tall streak",
        "%.1f mm wide, %.1f mm tall" % spread[0.0])
    say(spread[90.0][0] > 1.8 * spread[90.0][1], "the pattern turned: the streak too",
        "%.1f mm wide, %.1f mm tall" % spread[90.0])


def _slopes(np):
    # (a lamp 20 degrees off the vertical, along x: the four flanks get cos 45 cos 20 +- sin 20 / 2, in
    # the mean cos 45 of what the flat plate gets; Cycles takes some per cent off for a relief that is
    # only in the light, where its edges would throw shadows. Straight above is the pole of the light's map.)
    lean = np.radians(20.0)
    mean = {}
    with Lamp((np.sin(lean), 0, np.cos(lean))):
        for what, texture, scale in (("flat", None, 100), ("knurl", "knurl", 100), ("large", "knurl", 200)):
            doc = _plate(texture, scale)
            light = _above(doc, 12.0, 240)
            mean[what] = float(light.mean())
            if what == "knurl":
                flat = np.cos(lean)
                sides = [(np.cos(np.radians(45)) * flat + k * np.sin(lean) / 2) / flat for k in (-1, 1)]
                near = _above(doc, 3.0, 240)
                got = [float(np.percentile(near, k)) / mean["flat"] for k in (25, 75)]
                say(max(abs(a - b) for a, b in zip(got, sides)) < 0.05, "the flanks away from the lamp and towards it",
                    "%.3f and %.3f of the flat plate, by the cosine %.3f and %.3f" % (*got, *sides))
                pitch = _pitch(light, 12.0)
                say(abs(pitch / (20.0 / 10 / np.sqrt(2)) - 1) < 0.02,
                    "a knurl's grooves are 1.414 mm apart", "%.3f mm" % pitch)
                single = pitch
            elif what == "large":
                pitch = _pitch(light, 12.0)
                say(abs(pitch / single - 2.0) < 0.05, "Scale 200 %: twice as far apart", "%.3f mm" % pitch)
            App.closeDocument(doc.Name)
        # both flanks 45 degrees but for the flat tips: 0.15 x 0.15 of the area
        want = 0.15**2 + (1 - 0.15**2) * np.cos(np.radians(45.0))
        for what in ("knurl", "large"):
            got = mean[what] / mean["flat"]
            say(abs(got - want) < 0.02, "its flanks stand at 45 degrees (%s)" % what,
                "%.3f of the light on a flat plate, by the cosine %.3f" % (got, want))
        SCENE["relief"] = False
        try:
            doc = _plate("knurl")
            light = _above(doc, 12.0, 120)
            low, high = (float(np.percentile(light, k)) / mean["flat"] for k in (2, 98))
            say(low > 0.95 and high < 1.35, "Surface Relief off: flat, with painted light as in the 3D view",
                "%.3f to %.3f of the flat plate" % (low, high))
            App.closeDocument(doc.Name)
        finally:
            del SCENE["relief"]

def _glare(doc):
    """(width, height) in mm of a lamp's reflection on the plate, by its light's spread."""
    import numpy as np

    from fission180 import render, render_live

    camera = render.core.Camera("perspective", (10, 10, 20), (0, 0, -1), (0, 1, 0), 2 * np.arctan(0.5))
    live = render_live.Live(doc, denoise=False)
    live.show(camera, (160, 160), dict(render.scene_settings(doc), **SCENE))
    _until(live, lambda: live.paths >= 32 or live.state == "failed", 60)
    light = live.light[..., 1]
    live.close()
    y, x = np.mgrid[0:160, 0:160] * (18.0 / 160) - 9.0
    whole = float(light.sum())
    return tuple(float(np.sqrt((light * axis**2).sum() / whole)) for axis in (x, y))


def first_file(pixels, name):
    """A picture kept to be looked at (FISSION180_RENDER_OUT)."""
    from fission180 import render_images as images

    if first.OUT:
        with open(os.path.join(first._folder(), name + ".png"), "wb") as handle:
            handle.write(images.png_bytes(pixels))


CHECKS = (live, relief)


def main(names=None):
    first.CHECKS = CHECKS
    first.main(names)
