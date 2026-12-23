# SPDX-License-Identifier: LGPL-2.1-or-later
"""The second version of the RENDER workspace measured (docs/fission180/dev/briefs/track-f2.md),
with the real renderer and without a window, as render_check.py does the first:

    FISSION180_RENDERER=<folder of the renderer> \\
    freecadcmd -c "from Fission180Tests.headless import render2_check as c; c.main()"

  lamps     a soft box and a spot, 100 %: white paper where they are aimed is white, at any size and
            distance; the light beside that point falls off as the formulas say; the spot's cone has its
            angle; two lamps add up; a lamp turned off is dark; a mirror shows the soft box's shape
  around    a picture as surroundings: .hdr, .exr and .png say the same; its left is on the left behind
            the design, it turns with Rotation; its light is the sum over the picture; it is kept in the
            design (the file may go), one Undo takes it back
  focus     an edge before and behind the point in focus is as wide as the lens formula says, with two
            f-numbers, in perspective and orthographic; at the point it is sharp; the surroundings
            behind are blurred by the same lens
  turntable the picture after a quarter turn is the picture of a design really turned, its light, lamps
            and camera still; as many pictures as asked, in a folder or a video another reader reads;
            the design stays in sight; the time said before is about the time it takes; Stop leaves nothing
  cut       a Section Analysis cuts the picture in the 3D view; .jpg is a JPEG, .tif is refused
  relief    a knurl's flanks stand at 45 degrees (the cosine law under a lamp straight above) and its
            grooves 1.41 mm apart; twice the Scale: twice as far apart, the same slopes; brushed metal
            stretches a lamp's reflection across its strokes; the switch off: flat
  live      the picture that gets finer (render_live.Live): the mean of its passes is the picture one
            long run gives; its noise falls with the root of the number of light paths; a change is
            shown and only what changed is read again; pause, close and their processes

FISSION180_RENDER_CHECKS="live ..." runs some of them; FISSION180_RENDER_OUT keeps the pictures.
Prints "[Fission 180] render check ok|BAD <what>" and "[Fission 180] render check done <n>"."""

import os
import tempfile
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
    _until(live, lambda: not live.stale and live.paths > 0)
    seen = live.pixels[tuple(int(v) for v in camera.project([(20, 15, 15)], *size)[0][::-1])]
    say(abs(int(seen[2]) - int(seen[0])) < 25, "a hidden body goes", [int(c) for c in seen])
    bodies.set_shown(base, False)
    live.design_changed()
    _until(live, lambda: live.state == "failed", 5)
    say("nothing to render" in live.message, "everything hidden: it says so", live.message)
    bodies.set_shown(base, True)
    live.design_changed()
    _until(live, lambda: live.state == "rendering" and not live.stale and live.paths > 0)
    say(live.state == "rendering" and live.paths > 0, "and comes back", live.state)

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


# -- focus -----------------------------------------------------------------------------------------------
def _edge(profile):
    """How wide (a standard deviation, pixels) the step from 0 to 1 in a row of numbers is."""
    import numpy as np

    slope = np.abs(np.diff(profile))
    x = np.arange(len(slope), dtype=float)
    middle = (slope * x).sum() / slope.sum()
    return float(np.sqrt((slope * (x - middle) ** 2).sum() / slope.sum()))


def focus():
    import numpy as np

    from fission180 import render, render_images as images, render_live

    core, size = render.core, (240, 240)
    doc = design()
    # three plates across the view, each covering the left half; the camera looks along +Y
    gaps = {"near": -40.0, "sharp": 0.0, "far": 80.0}
    for n, y in enumerate(gaps.values()):
        block(doc, (300, 0.5, 12), at=(-300, y, 14 * n - 20), color=(0.2, 0.2, 0.2))
    scene = dict(core.settings(), ground=False, environment="even", blur=True, focus=[0, 0, -14 + 14.0])
    cameras = {
        "perspective": core.Camera("perspective", (0, -200, 0), (0, 1, 0), (0, 0, 1), core.field_of_view(50.0)),
        "orthographic": core.Camera("orthographic", (0, -500, 0), (0, 1, 0), (0, 0, 1), 96.0),
    }
    rows = {}
    for kind, camera in cameras.items():
        for f_number in (4.0, 8.0):
            live = render_live.Live(doc, denoise=False)
            live.show(camera, size, dict(scene, f_number=f_number))
            _until(live, lambda: live.paths >= 256 or live.state == "failed", 60)
            alpha = live.light[..., 3]
            live.close()
            for n, (what, y) in enumerate(gaps.items()):
                row = int(round(camera.project([(0, y, 14 * n - 14)], *size)[0][1]))
                rows[kind, f_number, what] = _edge(alpha[row - 2 : row + 3].mean(axis=0))
    for kind, camera in cameras.items():
        # the distance the lens stands at: orthographic: where 50 mm see as much
        away = 200.0 if kind == "perspective" else 48.0 / np.tan(core.field_of_view(50.0) / 2)
        pixel = {what: (2 * (away + y) * np.tan(core.field_of_view(50.0) / 2) if kind == "perspective" else 96.0) / 240 for what, y in gaps.items()}
        for what in ("near", "far"):
            got, want = [], []
            for f_number in (4.0, 8.0):
                # the circle a point becomes, at the plane in focus: opening x |d - s| / d; back at the
                # edge's own depth: x d / s. An edge under an even disc of radius R: R / 2.
                y = gaps[what]
                circle = 50.0 / f_number * abs(y) / away
                own = rows[kind, f_number, "sharp"]
                got.append(np.sqrt(max(0.0, rows[kind, f_number, what] ** 2 - own**2)))
                want.append(circle / 2.0 / 2.0 / pixel[what])
            say(max(abs(g / w - 1) for g, w in zip(got, want)) < 0.08, "%s: the %s edge is as soft as the lens makes it" % (kind, what),
                "%.2f and %.2f pixels, by the formula %.2f and %.2f" % (*got, *want))
        say(max(rows[kind, f, "sharp"] for f in (4.0, 8.0)) < 1.0, "%s: sharp where it is in focus" % kind,
            "%.2f pixels" % rows[kind, 4.0, "sharp"])
    # what is endlessly far: an edge of the surroundings, by the same lens
    sky = np.zeros((1024, 2048, 3), np.float32)
    sky[:, 512:1536] = 1.0  # (bright from +Y to the right)
    camera = cameras["perspective"]
    far = core.far_blur(camera, dict(scene, f_number=4.0), (0, 0, 0), size)
    seen = images.behind(sky, camera, size, far)[100:140, :, 0].mean(axis=0)
    want = 12.5 / 2 / 200.0 / np.tan(core.field_of_view(50.0) / 2) * 120.0
    say(abs(far / want - 1) < 1e-6 and abs(_edge(seen) / (far / 2) - 1) < 0.05, "the surroundings are out of focus as far things are",
        "%.2f pixels, by the formula %.2f" % (_edge(seen), want / 2))
    wide = images.behind(sky, camera, size, 60.0)[100:140, :, 0].mean(axis=0)
    say(abs(_edge(wide) / 30.0 - 1) < 0.05, "also when that is very much", "%.1f of 30 pixels" % _edge(wide))
    off = core.settings({"blur": False})
    say(core.lens(camera, off, (0, 0, 0)) is None, "off: no lens")
    live = render_live.Live(doc)
    live.show(camera, size, dict(scene, focus=[0, -300, 0]))
    _until(live, lambda: live.state == "failed", 20)
    say("behind the camera" in live.message, "a point behind the camera is refused", live.message)
    live.close()
    App.closeDocument(doc.Name)


# -- turntable -------------------------------------------------------------------------------------------
def _odd(doc, turn=0.0):
    """A design without any symmetry, turned about its middle as on a turntable."""
    parts = [((30, 20, 10), (0, 0, 0), (0.7, 0.7, 0.72)), ((8, 8, 14), (2, 2, 10), (0.8, 0.15, 0.1)), ((6, 14, 5), (22, 3, 10), (0.1, 0.3, 0.8))]
    middle = V(15, 10, 0)
    spin = App.Rotation(V(0, 0, 1), turn)
    for size, at, color in parts:
        block(doc, size, at=tuple(middle + spin.multVec(V(*at) - middle)), color=color, shine=0.5, turn=(V(0, 0, 1), turn))


def turntable():
    import shutil

    import numpy as np

    from fission180 import animation_video_core as video
    from fission180 import mp4_h264_core, render, render_light, render_turntable, render_turntable_core

    folder = first.tempfile.mkdtemp(prefix="fission180-turntable-check-")
    size = (240, 180)
    doc = design()
    _odd(doc)
    box = render.box_of(render.visible(doc))
    lamp = render_light.lamp({"kind": "spot", "at": [6, 6, 24], "azimuth": 60, "elevation": 50, "distance": 90, "angle": 30, "brightness": 80})
    scene = dict(render.scene_settings(doc), environment="studio", rotation=20.0, ground=True, lamps=[lamp], background="environment")
    camera = render.core.Camera("perspective", (70, -90, 60), (-0.55, 1.0, -0.5), (0, 0, 1), 0.5)
    options = dict(width=size[0], height=size[1], camera=camera, scene=scene, quality="standard")

    timing = render_turntable.Timing(doc, dict(options, count=4))
    timing.wait(100)
    measured = timing.elapsed
    began = time.time()
    job = render_turntable.Turntable(doc, dict(options, count=4, path=os.path.join(folder, "round")))
    state = job.wait(200)
    took = time.time() - began
    say(state == "done" and timing.state == "done", "four pictures", job.message)
    say(0.55 < timing.seconds / took < 1.8, "the time said before", "%.1f s said, %.1f s it took; measured in %.1f s"
        % (timing.seconds, took, measured))  # fmt: skip
    names = sorted(os.listdir(os.path.join(folder, "round")))
    say(names == ["frame_%05d.png" % n for n in (1, 2, 3, 4)], "their names", names)
    frames = [first.read(os.path.join(folder, "round", n)) for n in names]
    if first.OUT:
        for n, name in enumerate(names):
            shutil.copy(os.path.join(folder, "round", name), os.path.join(first.OUT, "turntable_%d.png" % n))
    App.closeDocument(doc.Name)
    # the same design really turned a quarter, the lamp and the light still
    doc = design()
    _odd(doc, 90.0)
    middle = [(a + b) / 2 for a, b in zip(*box)]
    aim = V(6 - middle[0], 6 - middle[1], 24)
    still = dict(lamp, at=[middle[0] + aim.x, middle[1] + aim.y, 24])
    really, _c = picture(doc, "really_turned", dict(scene, lamps=[still]), size, camera=job.still[0], quality="standard")
    apart = np.abs(really.astype(int) - frames[1].astype(int))
    before = np.abs(really.astype(int) - frames[0].astype(int))
    say(float(apart.mean()) < 1.5 and float(before.mean()) > 4 * float(apart.mean()), "the second picture is the design turned a quarter",
        "%.2f of 255 apart in the mean (the first picture: %.2f)" % (apart.mean(), before.mean()))
    App.closeDocument(doc.Name)

    doc = design()
    _odd(doc)
    path = os.path.join(folder, "round.mp4")
    small = dict(options, width=161, height=121, quality="draft", kind="video", count=6, fps=12, path=path)
    job = render_turntable.Turntable(doc, small)
    job.wait(100)
    info = mp4_h264_core.mp4_info(path) if os.path.isfile(path) else {}
    say(job.state == "done" and not os.path.exists(path + ".part"), "a video", "%s %s" % (job.message, info))
    decoded = _by_ffmpeg(path)
    if decoded is not None:
        say(decoded == (160, 120, 6), "ffmpeg reads it: width, height, pictures", decoded)
    # from so near that turning would leave the picture: the camera goes back
    near = render.core.Camera("orthographic", (15, -100, 10), (0, 1, 0), (0, 0, 1), 26.0)
    job = render_turntable.Turntable(doc, dict(options, camera=near, count=2, path=os.path.join(folder, "near")))
    at = job.still[0].project(render_turntable_core.swept(box), *size)
    say(at.min() >= 0 and at[:, 0].max() <= size[0] and at[:, 1].max() <= size[1], "a design that would leave the picture stays in it",
        "%.0f to %.0f pixels" % (at[:, 0].min(), at[:, 0].max()))
    while not job.poll() and job.stage != "render":
        time.sleep(0.01)
    job.cancel()
    job.wait(20)
    left = sorted(n for n in os.listdir(folder) if n not in ("round", "round.mp4"))
    say(job.state == "cancelled" and not left and not render._LIVE, "Stop leaves nothing", left)
    for wrong, words in (({"count": 1}, "2 to 1000"), ({"count": "x"}, "whole number"), ({"kind": "gif"}, "one of"), ({"path": ""}, "where to save"),
                         ({"kind": "video", "width": 6000}, "at most")):  # fmt: skip
        try:
            render_turntable.Turntable(doc, dict(options, **dict({"path": os.path.join(folder, "x")}, **wrong)))
            said = "nothing"
        except render.RenderError as exc:
            said = str(exc)
        say(words in said, "%s is refused" % wrong, said)
    say(not render._LIVE and sorted(os.listdir(folder)) == ["round", "round.mp4"], "and nothing begun", os.listdir(folder))
    App.closeDocument(doc.Name)
    shutil.rmtree(folder, ignore_errors=True)


def _by_ffmpeg(path):
    """(width, height, pictures) as ffmpeg decodes the file; None: there is no ffmpeg here."""
    import re
    import shutil
    import subprocess

    program = shutil.which("ffmpeg")
    if program is None or not os.path.isfile(path):
        return None
    said = subprocess.run([program, "-i", path, "-f", "null", "-"], capture_output=True, text=True).stderr
    size, frames = re.search(r"Video: h264.*? (\d\d+)x(\d\d+)[, ]", said), re.findall(r"frame=\s*(\d+)", said)
    return (int(size.group(1)), int(size.group(2)), int(frames[-1])) if size and frames else said[-300:]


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


def _lit(doc, lamps, mm=12.0, pixels=120, **scene):
    """The plate from above under these lamps alone (linear light, green)."""
    SCENE.update(lamps=lamps, brightness=0.0, **scene)
    try:
        return _above(doc, mm, pixels)
    finally:
        for key in ("lamps", "brightness", *scene):
            SCENE.pop(key, None)


def _corner(x, y, d):
    """The share of a rectangle x by y with one corner over the point, d above it."""
    import numpy as np

    a, b = x / d, y / d
    p, q = np.sqrt(1 + a * a), np.sqrt(1 + b * b)
    return (a / p * np.arctan(b / p) + b / q * np.arctan(a / q)) / (2 * np.pi)


def lamps():
    import numpy as np

    from fission180 import render, render_light

    doc = _plate(None, size=(200, 200))
    render.appearance.set_body(render.visible(doc)[0], render.appearance.custom((0.8, 0.8, 0.8), 0.0, 0.0))
    paper = float(np.median(_above(doc, 12.0, 60)))  # (under an even light of 1 from all round)
    at, results = [10.0, 10.0, 2.0], []
    for kind in ({"kind": "box", "width": 200, "height": 100, "distance": 300}, {"kind": "box", "width": 20, "height": 20, "distance": 50},
                 {"kind": "spot", "size": 5, "distance": 80}, {"kind": "spot", "size": 40, "distance": 900}):  # fmt: skip
        made = render_light.lamp(dict(kind, at=at, elevation=90, azimuth=0))
        light = _lit(doc, [made], mm=2.0, pixels=40)
        results.append(float(np.median(light)) / paper)
    say(max(abs(r - 1.0) for r in results) < 0.04, "100 % makes white paper white, near or far, big or small",
        ", ".join("%.3f" % r for r in results))
    made = render_light.lamp({"at": at, "elevation": 90, "azimuth": 0, "width": 120, "height": 60, "distance": 60})
    middle = float(np.median(_lit(doc, [made], mm=2.0, pixels=40)))
    slanted = render_light.lamp(made, None)
    slanted["elevation"] = 30.0
    got = float(np.median(_lit(doc, [dict(slanted, width=10, height=10, distance=400)], mm=2.0, pixels=40))) / paper
    say(abs(got - 0.5) < 0.03, "a lamp 30 degrees above the horizon gives a level plate half", "%.3f" % got)
    # beside the point: the plate is moved under a camera that stays: 40 mm along the lamp's width
    wide = _lit(doc, [made], mm=100.0, pixels=100)
    row = np.median(wide[47:53], axis=0) / middle
    worst = 0.0
    for off in (10, 20, 30, 40):
        share = (_corner(60 + off, 30, 60) + (_corner(60 - off, 30, 60))) * 2 / render_light.rectangle_share(120, 60, 60)
        worst = max(worst, abs(float(row[50 + off - 1 : 50 + off + 2].mean()) - share))
    say(worst < 0.03, "a soft box's light falls off as the formula of a rectangle says", "%.3f apart at most" % worst)
    spot = render_light.lamp({"kind": "spot", "at": at, "elevation": 90, "azimuth": 0, "distance": 60, "size": 1, "angle": 60})
    seen = _lit(doc, [spot], mm=100.0, pixels=200)
    row = np.median(seen[97:103], axis=0)
    lit = float((row > 0.01 * row.max()).sum()) * 0.5
    say(abs(lit - 2 * 60 * np.tan(np.radians(30))) < 2.0, "a spot's cone has its angle", "%.1f mm across, by the angle %.1f"
        % (lit, 2 * 60 * np.tan(np.radians(30))))  # fmt: skip
    # (off its middle by 15 mm: the cosine three times, inside the soft edge's inner part)
    fall = float(row[128:133].mean() / row[98:103].mean())
    say(abs(fall - np.cos(np.arctan(15 / 60.0)) ** 3) < 0.05, "and falls off with the cosine cubed", "%.3f, by the formula %.3f"
        % (fall, np.cos(np.arctan(15 / 60.0)) ** 3))  # fmt: skip
    one = float(np.median(_lit(doc, [dict(made, brightness=60.0)], mm=2.0, pixels=40))) / paper
    both = float(np.median(_lit(doc, [dict(made, brightness=60.0), spot], mm=2.0, pixels=40))) / paper
    say(abs(one - 0.6) < 0.03 and abs(both - 1.6) < 0.06, "60 % and 100 % together are 160 %", "%.3f, %.3f" % (one, both))
    dark = float(np.max(_lit(doc, [dict(made, on=False)], mm=2.0, pixels=40)))
    say(dark < 1e-4, "a lamp that is off gives no light", dark)
    red = _lit_rgb(doc, dict(made, color=[1.0, 0.2, 0.2]))
    say(red[0] > 5 * red[1], "a red lamp shines red", [round(float(c), 3) for c in red])
    App.closeDocument(doc.Name)
    _mirrored()


def _mirrored():
    """A soft box in a flat mirror, seen along the line it is thrown back on: its own size and light."""
    import numpy as np

    from fission180 import render, render_light, render_live

    doc = _plate(None, size=(200, 200))
    render.appearance.set_body(render.visible(doc)[0], dict(render.appearance.find("mirror")))
    lamp = render_light.lamp({"at": [10, 10, 2], "azimuth": 180, "elevation": 45, "distance": 100, "width": 40, "height": 20})
    camera = render.core.Camera("orthographic", (10, -60, 72), (0, 1, -1), (0, 0, 1), 60.0)
    live = render_live.Live(doc)
    live.show(camera, (120, 120), dict(render.scene_settings(doc), ground=False, environment="even", brightness=0.0, lamps=[lamp]))
    _until(live, lambda: live.paths >= 32 or live.state == "failed")
    light = live.light[..., 1]
    live.close()
    App.closeDocument(doc.Name)
    lit = light > 0.5 * light.max()
    rows, columns = lit.any(axis=1).sum() * 0.5, lit.any(axis=0).sum() * 0.5
    say(abs(columns - 40) < 1.6 and abs(rows - 20) < 1.6, "a mirror shows the soft box as large as it is",
        "%.1f x %.1f mm" % (columns, rows))
    own = 0.92 / render_light.rectangle_share(40, 20, 100)
    say(abs(float(np.median(light[lit])) / own - 1) < 0.06, "and as bright", "%.1f, by the formula %.1f" % (np.median(light[lit]), own))


def _lit_rgb(doc, lamp):
    from fission180 import render, render_live

    live = render_live.Live(doc)
    camera = render.core.Camera("orthographic", (10, 10, 50), (0, 0, -1), (0, 1, 0), 2.0)
    scene = dict(render.scene_settings(doc), ground=False, environment="even", brightness=0.0, lamps=[lamp])
    live.show(camera, (48, 48), scene)
    _until(live, lambda: live.paths >= 4 or live.state == "failed")
    out = live.light[..., :3].reshape(-1, 3).mean(axis=0)
    live.close()
    return out


def _hdr(path, light):
    """A Radiance file of linear light, packed row by row as other programs write it."""
    import numpy as np

    height, width = light.shape[:2]
    top = light.max(axis=2)
    power = np.where(top > 1e-30, np.floor(np.log2(np.maximum(top, 1e-30))) + 1, 0).astype(int)
    rgb = np.clip(light * np.ldexp(1.0, 8 - power)[..., None], 0, 255).astype(np.uint8)
    rgbe = np.concatenate([rgb, (power + 128)[..., None].astype(np.uint8)], axis=2)
    with open(path, "wb") as handle:
        handle.write(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y %d +X %d\n" % (height, width))
        for row in rgbe:
            handle.write(bytes((2, 2, width >> 8, width & 255)))
            for channel in range(4):
                line, at = row[:, channel].tobytes(), 0
                while at < width:
                    run = 1
                    while at + run < width and run < 127 and line[at + run] == line[at]:
                        run += 1
                    if run > 2:
                        handle.write(bytes((128 + run, line[at])))
                    else:
                        run = min(2, width - at)
                        handle.write(bytes((run,)) + line[at : at + run])
                    at += run


def around():
    import shutil

    import numpy as np

    from fission180 import render, render_images as images

    folder = first.tempfile.mkdtemp(prefix="fission180-around-")
    # a map drawn here: a grey sky, ground, a red panel left of the picture's middle, a blue one right,
    # and a small bright lamp high above the middle
    v, u = np.mgrid[0:256, 0:512]
    sky = np.where((v < 128)[..., None], (0.5, 0.55, 0.6), (0.2, 0.18, 0.15)).astype(np.float32)
    sky[90:140, 170:220] = (0.8, 0.05, 0.05)
    sky[90:140, 292:342] = (0.05, 0.05, 0.8)
    plain = sky.copy()
    sky[40:46, 253:259] = 60.0
    files = {kind: os.path.join(folder, "sky." + kind) for kind in ("hdr", "exr", "png")}
    _hdr(files["hdr"], sky)
    images.write_exr(files["exr"], sky)
    with open(files["png"], "wb") as handle:
        handle.write(images.png_bytes((images.to_screen(plain) * 255 + 0.5).astype(np.uint8)))
    made = {kind: render.read_picture(path, folder) for kind, path in files.items()}
    maps = {kind: images.read_exr(path)[..., :3] for kind, (path, _facts) in made.items()}
    apart = np.abs(maps["hdr"] - maps["exr"]) / np.maximum(maps["exr"], 0.05)
    say(float(np.percentile(apart, 99.5)) < 0.04, ".hdr and .exr of one sky are the same light", "%.4f apart" % np.percentile(apart, 99.5))
    flat, _show = render.read_picture(files["png"], folder)[0], made["png"][1]["show"]
    flat = images.read_exr(flat)[..., :3] * _show
    want = np.roll(plain, -128, axis=1)
    say(float(np.percentile(np.abs(flat - want), 99)) < 0.02, "a .png is seen as it is", "shown %.2f times its light" % _show)
    real, first_time = images.read_exr, [True]

    def once(path, *_most):
        if first_time[0]:
            first_time[0] = False
            raise images.PictureError("packed in a way not read here")
        return real(path)

    asked, command = [], render.core.command
    render.core.command = lambda *a, **k: asked.append(command(*a, **k)) or asked[-1]
    images.read_exr = once
    odd = os.path.join(folder, "M\u00fcller")
    os.mkdir(odd)
    try:
        other = render.read_picture(files["exr"], odd)[0]
    finally:
        images.read_exr, render.core.command = real, command
    # (on Windows the renderer reads a folder with an umlaut wrongly: it must not be told one)
    say(len(asked) == 1 and not [word for word in asked[0][1:] if os.sep in word], "the renderer is given names without folders", asked[0][1:])
    other = real(other)[..., :3]
    small = [render.core.images.np.asarray(_shrunk(m, 32)) for m in (other, maps["exr"])]
    if first.OUT:
        for name, m in zip(("round_renderer", "round_own"), (other, maps["exr"])):
            first_file((images.to_screen(images.roll_off(m[::4, ::4])) * 255).astype(np.uint8), name)
    say(float(np.abs(small[0] - small[1]).max() / small[1].max()) < 0.03, "an .exr only the renderer can read: the same light",
        "%.4f apart" % float(np.abs(small[0] - small[1]).max() / small[1].max()))

    doc = design()
    ball(doc, 5.0, color=(0.8, 0.8, 0.8))
    path, facts = made["hdr"]
    render.change_scene(doc, {"environment": "picture", "picture": facts, "ground": False, "background": "environment"}, picture=path)
    for name in list(files.values()) + [p for p, _f in made.values()]:
        os.remove(name)
    camera = render.core.Camera("perspective", (0, -40, 0), (0, 1, 0), (0, 0, 1), 1.6)
    pixels, _c = picture(doc, "around", None, (320, 160), camera=camera)
    left, right = pixels[80, 60].astype(int), pixels[80, 260].astype(int)
    say(left[0] > 2 * left[2] and right[2] > 2 * right[0], "its left is left behind the design, its right right", (list(left), list(right)))
    _faces(doc, maps["hdr"], render.picture_file(doc))
    turned, _c = picture(doc, "around_turned", {"rotation": 60.0}, (320, 160), camera=camera)
    shift = 60.0  # (counter-clockwise from above: what was behind the design is now at its left)
    here = turned[80].astype(int)
    red, was = (np.flatnonzero((row[:, 0] > 2 * row[:, 2])) for row in (here, pixels[80].astype(int)))
    say(len(red) == 0 or red.mean() < was.mean(), "Rotation turns it counter-clockwise from above", "%d degrees" % shift)
    path = os.path.join(folder, "kept.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    again, _c = picture(doc, "around_again", None, (320, 160), camera=camera)
    say(int(np.abs(again.astype(int) - pixels.astype(int)).max()) == 0, "saved and opened again, the files gone: the same picture")
    doc.UndoMode = 1
    before = render.picture_file(doc)
    small_sky = os.path.join(folder, "other.png")
    with open(small_sky, "wb") as handle:
        handle.write(images.png_bytes(np.full((40, 80, 3), 200, np.uint8)))
    new, facts = render.read_picture(small_sky, folder)
    old_light = images.read_exr(before)
    render.change_scene(doc, {"picture": facts}, picture=new)
    say(images.read_exr(render.picture_file(doc)).shape != old_light.shape, "another picture takes its place", facts["name"])
    doc.undo()
    back = render.scene_settings(doc)["picture"]["name"], images.read_exr(render.picture_file(doc)).shape == old_light.shape
    say(back == ("sky.hdr", True), "one Undo: the first one again", back)
    for wrong, words in ((os.path.join(folder, "none.hdr"), "no file"), (path, "cannot be read")):
        try:
            render.read_picture(wrong, folder)
            said = "nothing"
        except render.RenderError as exc:
            said = str(exc)
        say(words in said, "%s is refused" % os.path.basename(wrong), said)
    App.closeDocument(doc.Name)
    shutil.rmtree(folder, ignore_errors=True)


def _faces(doc, light, path):
    """Matt plates facing the front, the left and up under this map of light: as bright as the sum over
    all of the map a plate can see, each direction by its cosine."""
    import numpy as np

    from fission180 import render, render_live
    from fission180 import render_images as images

    d = images.directions(light.shape[1])
    size = np.sin(np.pi * (np.arange(d.shape[0]) + 0.5) / d.shape[0])[:, None] * (np.pi / d.shape[0]) ** 2
    scene = {"environment": "even", "ground": False, "brightness": 100.0}
    plate = design()
    block(plate, (20, 20, 20), color=(0.8, 0.8, 0.8))
    got, want = [], []
    for normal, up in (((0, -1, 0), (0, 0, 1)), ((-1, 0, 0), (0, 0, 1)), ((0, 0, 1), (0, 1, 0))):
        n = np.array(normal, float)
        camera = render.core.Camera("orthographic", tuple(np.array([10, 10, 10]) + 50 * n), tuple(-n), up, 6.0)
        seen = []
        for name in ("even", "picture"):
            live = render_live.Live(plate)
            live.show(camera, (40, 40), dict(render.core.settings(), **dict(scene, environment=name)), path)
            _until(live, lambda: live.paths >= 64 or live.state == "failed", 30)
            seen.append(np.median(live.light[..., :3].reshape(-1, 3), axis=0))
            live.close()
        got.append(seen[1] / seen[0])
        want.append((light * (np.clip(d @ n, 0, None) * size)[..., None]).sum(axis=(0, 1)) / np.pi)
    App.closeDocument(plate.Name)
    off = float(np.abs(np.array(got) / np.array(want) - 1).max())
    say(off < 0.04, "plates facing front, left and up get the light the map sends there",
        "%.3f off at most; front %s, by the sum %s" % (off, np.round(got[0], 3), np.round(want[0], 3)))


def _shrunk(light, width):
    from fission180 import render_light

    return render_light.resized(light, width // 2, width)


def _plate(texture, scale=100.0, rotation=0.0, metal=False, size=(20, 20)):
    """A design of one plate, 20 x 20 mm, with this pattern (its color all one)."""
    from fission180 import appearance

    doc = design()
    body = block(doc, (size[0], size[1], 2), at=(10 - size[0] / 2, 10 - size[1] / 2, 0))  # (its middle: 10, 10)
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
    most = float(np.median(light))
    return np.minimum(light, 3.0 * most) if most > 0.0 else light  # (a stray bright pixel counts for hundreds)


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


# -- cut, files -----------------------------------------------------------------------------------------
def cut():
    """A Section Analysis goes through the picture in the 3D view as well, and its going back; a picture
    named .jpg is a JPEG, other kinds are refused before the work."""
    import numpy as np

    from fission180 import render, render_live

    doc = design()
    block(doc, (20, 20, 20), color=(0.8, 0.1, 0.1))
    size = (160, 160)
    camera = render.core.Camera("orthographic", (10, -60, 10), (0, 1, 0), (0, 0, 1), 40.0)
    scene = dict(render.scene_settings(doc), ground=False)
    real, now = render.shown_cuts, [[]]
    render.shown_cuts = lambda _doc: list(now[0])  # (the analysis itself needs the window: render_canvas)
    try:
        live = render_live.Live(doc)
        live.show(camera, size, scene)
        wide = {}
        for what, cuts in (("whole", []), ("cut", [((5, 0, 0), (1, 0, 0), None, App.Placement(V(5, 0, 0), App.Rotation(V(0, 0, 1), V(1, 0, 0))))]), ("whole again", [])):
            now[0] = cuts
            live.design_changed()
            _until(live, lambda: not live.stale and live.paths > 0)
            wide[what] = float((live.light[80, :, 3] > 0.5).sum()) * 40.0 / 160
        beside = os.path.join(first._folder(), "beside_live.png")
        job = render.Job(doc, {"path": beside, "width": 64, "height": 64, "quality": "draft", "camera": camera, "scene": scene})
        job.wait(60)
        say(job.state == "done" and not live.finished, "Render makes a file while the picture in the 3D view is there", job.message)
        live.close()
    finally:
        render.shown_cuts = real
    say(abs(wide["whole"] - 20) < 0.5 and abs(wide["cut"] - 5) < 0.5 and abs(wide["whole again"] - 20) < 0.5,
        "a section cuts the picture in the 3D view", wide)
    folder = first.tempfile.mkdtemp(prefix="fission180-kinds-")
    options = {"width": 160, "height": 160, "quality": "draft", "camera": camera, "scene": scene}
    made = {}
    for name in ("a.png", "a.jpg", "b.v1.2"):
        job = render.Job(doc, dict(options, path=os.path.join(folder, name)))
        job.wait(60)
        made[name] = job.path
    with open(made["a.jpg"], "rb") as handle:
        head = handle.read(3)
    apart = np.abs(first.read(made["a.jpg"])[..., :3].astype(int) - first.read(made["a.png"])[..., :3].astype(int))
    say(head == b"\xff\xd8\xff" and float(apart.mean()) < 1.5, ".jpg is a JPEG with the same picture", "%.2f apart" % apart.mean())
    say(sorted(os.listdir(folder)) == ["a.jpg", "a.png", "b.v1.2.png"], "their names", os.listdir(folder))
    for more, words in (({"path": os.path.join(folder, "a.tif")}, "PNG or JPEG"), ({"path": os.path.join(folder, "c.jpg"), "transparent": True}, "transparent")):
        try:
            render.Job(doc, dict(options, **more))
            said = "nothing"
        except render.RenderError as exc:
            said = str(exc)
        say(words in said, "refused before the work", said)
    say(not render._LIVE and len(os.listdir(folder)) == 3, "and nothing begun")
    App.closeDocument(doc.Name)
    __import__("shutil").rmtree(folder, ignore_errors=True)


def first_file(pixels, name):
    """A picture kept to be looked at (FISSION180_RENDER_OUT)."""
    from fission180 import render_images as images

    if first.OUT:
        with open(os.path.join(first._folder(), name + ".png"), "wb") as handle:
            handle.write(images.png_bytes(pixels))


def rough_use():
    """What a person's files and folders do to it (track F's second check, 2026-12-23): a damaged .exr is
    refused (the renderer shows such a picture pink, and the design was lit pink), a text with that name
    too; a folder nobody may write to is refused before the turntable begins; a body whose color
    alone changed keeps its triangles (a bolt froze the window for 4 seconds)."""
    from fission180 import appearance, render, render_turntable

    doc = design()
    body = block(doc, (20, 20, 10))
    folder = tempfile.mkdtemp(prefix="fission180-rough-")
    for name, data in (("damaged.exr", b"\x76\x2f\x31\x01" + bytes(40)), ("text.exr", b"hello")):
        path = os.path.join(folder, name)
        with open(path, "wb") as handle:
            handle.write(data)
        try:
            say(False, "%s is refused" % name, render.read_picture(path, folder))
        except render.RenderError as exc:
            say("OpenEXR" in str(exc), "%s is refused" % name, exc)
    camera = render.standard_camera(*render.box_of(render.visible(doc)))
    try:
        render_turntable.Turntable(doc, {"path": "/proc/turn", "width": 64, "height": 48, "count": 4, "camera": camera})
        say(False, "a turntable's folder that cannot be written")
    except render.RenderError as exc:
        say("/proc" in str(exc) and not render._LIVE, "a turntable's folder that cannot be written", exc)
    first = render.tessellated(body.Tip.Shape, 0.05)
    appearance.set_body(body, appearance.custom((0.9, 0.1, 0.1), 0.3, 0.0))
    say(render.tessellated(body.Tip.Shape, 0.05) is first, "another color: the same triangles")
    body.Tip.Height = 12
    doc.recompute()
    high = max(face[0][:, 2].max() for face in render.tessellated(body.Tip.Shape, 0.05))
    say(abs(high - 12.0) < 1e-6, "another height: new ones", "%.3f mm" % high)
    import shutil

    shutil.rmtree(folder, ignore_errors=True)
    App.closeDocument(doc.Name)


CHECKS = (live, relief, lamps, around, focus, turntable, cut, rough_use)


def main(names=None):
    first.CHECKS = CHECKS
    first.main(names)
