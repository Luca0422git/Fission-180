# SPDX-License-Identifier: LGPL-2.1-or-later
"""The tooltip pictures of the RENDER workspace (track F):
FISSION180_RENDERER=<folder of the renderer> tools/fission180/make_tip_pictures.sh render [picture ...].

A brushed knob, a glass ball and a painted block on an oak board: the 3D view beside the picture
the renderer makes of it, and the same design under three environments. Made by the workspace's
own code (fission180/render.py Job), from the view's camera."""

import os
import shutil
import tempfile

import tip_pictures as tp

GROUND = {"ground": True, "background": "environment"}


def things():
    import FreeCAD as App

    from fission180 import appearance

    tp.new_design("Things")
    doc = tp.doc()
    first = tp.body()

    def body(name):
        return doc.addObject("PartDesign::Body", name)

    def edges(step):
        return ["Edge%d" % (i + 1) for i in range(len(step.Shape.Edges))]

    board, block, knob, ball = first, body("Block"), body("Knob"), body("Ball")
    tp.fillet(tp.box(84, 56, 6, at=(-42, -28, -6), into=board), edges(board.Tip), 1.5, into=board)
    tp.fillet(tp.box(24, 22, 26, at=(-34, -4, 0), into=block), edges(block.Tip), 2.5, into=block)
    turned = tp.cylinder(12, 20, at=(20, 6, 0), into=knob)
    tp.fillet(turned, [tp.edge_at(turned, (20, 18, 20))], 2.5, into=knob)
    step = ball.newObject("PartDesign::AdditiveSphere", "Sphere")
    step.Radius = 9
    step.Placement.Base = App.Vector(0, -14, 9)
    tp.recompute()
    for thing, look in (
        (board, "wood_oak"),
        (block, "paint_red"),
        (knob, "aluminium_brushed"),
        (ball, "glass_clear"),
    ):
        appearance.set_body(thing, appearance.find(look))
    tp.recompute()
    along = App.Vector(-0.45, 1.0, -0.62).normalize()
    right = along.cross(App.Vector(0, 0, 1)).normalize()
    turned = App.Rotation(right, right.cross(along), along * -1, "ZXY")
    tp.camera()  # (fits the design)
    tp.view().setCameraOrientation(turned.Q)
    tp.view().fitAll()
    tp._zoom(tp.view(), 1.02)
    tp.settle()


def in_view(size):
    """What the 3D view shows, `size` pixels, not moved or cut."""
    from PIL import Image

    folder = tempfile.mkdtemp(prefix="fission180-tip-")
    try:
        path = os.path.join(folder, "view.png")
        tp.view().saveImage(path, size[0] * 3, size[1] * 3, "#%02x%02x%02x" % tp.BACKGROUND)
        return Image.open(path).convert("RGB").resize(size, Image.LANCZOS)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def rendered(size, environment):
    """The renderer's picture of the same view, `size` pixels."""
    from PIL import Image

    from fission180 import render

    render.change_scene(tp.doc(), dict(GROUND, environment=environment))
    folder = tempfile.mkdtemp(prefix="fission180-tip-")
    try:
        path = os.path.join(folder, "picture.png")
        job = render.Job(
            tp.doc(),
            {
                "path": path,
                "width": size[0] * 2,
                "height": size[1] * 2,
                "quality": "standard",
                "camera": render.camera_of_view(tp.view()),
            },
        )
        if job.wait() != "done":
            raise RuntimeError(job.message)
        return Image.open(path).convert("RGB").resize(size, Image.LANCZOS)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def row(pictures, gap, labels):
    from PIL import Image

    out = Image.new("RGB", tp.SIZE, tp.BACKGROUND)
    x = 0
    for image, label in zip(pictures, labels):
        out.paste(image, (x, 0))
        tp.text(out, (x + image.width // 2, tp.SIZE[1] - tp.px(6)), label, tp.TEXT, px=11, anchor="mb")
        x += image.width + gap
    return out


@tp.picture("render_picture.png")
def render_picture():
    things()
    size = ((tp.SIZE[0] - tp.GAP) // 2, tp.SIZE[1])
    out = row([in_view(size), rendered(size, "studio")], tp.SIZE[0] - 2 * size[0], ("3D view", "Picture"))
    return tp.arrow(out, size[0] + tp.px(6), tp.SIZE[0] - size[0] - tp.px(6), tp.SIZE[1] // 2)


@tp.picture("render_scene.png")
def render_scene():
    things()
    gap = tp.px(4)
    size = ((tp.SIZE[0] - 2 * gap) // 3, tp.SIZE[1])
    keys, names = ("studio", "day", "evening"), ("Studio", "Sunny Day", "Evening Sun")
    return row([rendered(size, key) for key in keys], gap, names)


def settled(size, **scene):
    """The view's picture under these Scene Settings, `size` pixels."""
    from fission180 import render

    render.change_scene(tp.doc(), scene)
    return rendered(size, render.scene_settings(tp.doc())["environment"])


def passes(size, counts):
    """The picture in the 3D view after so many light paths, one of each (not cleaned: what a person
    sees getting finer)."""
    import time

    from PIL import Image

    from fission180 import render, render_live

    render.change_scene(tp.doc(), dict(GROUND, environment="studio"))
    live = render_live.Live(tp.doc(), denoise=False)
    out = []
    try:
        live.show(render.camera_of_view(tp.view()), size, render.scene_settings(tp.doc()))
        for count in counts:
            while live.pixels is None or live.paths < count:
                if live.state == "failed":
                    raise RuntimeError(live.message)
                live.poll()
                time.sleep(0.005)
            image = Image.fromarray(live.pixels)
            out.append(image if image.size == size else image.resize(size, Image.NEAREST))
    finally:
        live.close()
    return out


@tp.picture("render_canvas.png")
def render_canvas():
    """The same view as it gets finer, side by side."""
    things()
    gap = tp.px(4)
    size = ((tp.SIZE[0] - 2 * gap) // 3, tp.SIZE[1])
    rough, _some, fine = passes(size, (0, 4, 400))
    return row([in_view(size), rough, fine], gap, ("3D view", "At once", "Finer"))


@tp.picture("render_lamps.png")
def render_lamps():
    """The design in a dark room with a soft box, then with a warm spot too."""
    from fission180 import render, render_light

    things()
    size = ((tp.SIZE[0] - tp.GAP) // 2, tp.SIZE[1])
    box = render.box_of(render.visible(tp.doc()))
    soft = render_light.fitting("box", box, 0)
    spot = dict(render_light.fitting("spot", box, 1), at=[20.0, 6.0, 20.0], angle=22.0, brightness=260.0, color=[1.0, 0.72, 0.42])
    # (render_light.lamps names them)
    first = settled(size, environment="dark", brightness=30.0, lamps=[soft], **GROUND)
    second = settled(size, lamps=[dict(soft, brightness=35.0), spot])
    return row([first, second], tp.SIZE[0] - 2 * size[0], ("Soft Box", "Soft Box and Spot"))


@tp.picture("render_turntable.png")
def render_turntable():
    """Four pictures of one turn."""
    from PIL import Image

    from fission180 import render, render_turntable

    things()
    render.change_scene(tp.doc(), dict(GROUND, environment="studio"))
    gap = tp.px(4)
    size = ((tp.SIZE[0] - gap) // 2, (tp.SIZE[1] - gap) // 2)
    folder = tempfile.mkdtemp(prefix="fission180-tip-")
    try:
        job = render_turntable.Turntable(
            tp.doc(),
            {
                "path": os.path.join(folder, "round"),
                "width": size[0] * 2,
                "height": size[1] * 2,
                "count": 8,
                "quality": "standard",
                "camera": render.camera_of_view(tp.view()),
            },
        )
        if job.wait() != "done":
            raise RuntimeError(job.message)
        names = sorted(os.listdir(job.target))[:4]
        shots = [Image.open(os.path.join(job.target, n)).convert("RGB").resize(size, Image.LANCZOS) for n in names]
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    out = Image.new("RGB", tp.SIZE, tp.BACKGROUND)
    for n, shot in enumerate(shots):
        x, y = (n % 2) * (size[0] + gap), (n // 2) * (size[1] + gap)
        out.paste(shot, (x, y))
        tp.text(out, (x + size[0] // 2, y + size[1] - tp.px(4)), "%d°" % (45 * n), tp.TEXT, px=11, anchor="mb")
    return out
