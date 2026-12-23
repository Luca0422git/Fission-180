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
