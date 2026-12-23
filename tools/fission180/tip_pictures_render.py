# SPDX-License-Identifier: LGPL-2.1-or-later
"""The tooltip pictures of the RENDER workspace (track F):
FISSION180_RENDERER=<folder of the renderer> tools/fission180/make_tip_pictures.sh render [picture ...].

A knob, a glass ball and a painted block, the 3D view beside the picture the renderer makes of
it, and the same design under two lights. Rendered by Fission 180's own renderer job
(fission180/render.py) at the final picture's size, so nothing is scaled."""

import os
import tempfile

import tip_pictures as tp


def things():
    """A brushed metal knob, a glass ball, a painted block and a wooden board under them."""
    import FreeCAD as App

    from fission180 import appearance, bodies

    tp.new_design("Things")
    made = {
        "board": tp.box(90, 60, 6, at=(-45, -30, -6), into="new"),
        "block": tp.box(26, 22, 18, at=(-38, 0, 0), into="new"),
        "knob": tp.cylinder(13, 22, at=(18, 8, 0), into="new"),
    }
    made["block"] = tp.fillet(made["block"], [e for e in _edges(made["block"])], 3)
    made["knob"] = tp.fillet(made["knob"], [tp.edge_at(made["knob"], (31, 8, 22))], 3)
    ball = App.ActiveDocument.addObject("PartDesign::Body", "Ball")
    step = ball.newObject("PartDesign::AdditiveSphere", "Sphere")
    step.Radius = 10
    ball.Placement.Base = App.Vector(-6, -14, 10)
    tp.recompute()
    looks = {"board": "Oak", "knob": "Aluminum, brushed", "block": None}
    for key, name in looks.items():
        body = bodies.body_of(made[key]) if hasattr(bodies, "body_of") else made[key].getParentGeoFeatureGroup()
        look = appearance.library_look(name) if name else appearance.custom((0.80, 0.12, 0.10), 0.7, 0.0)
        appearance.set_body(body, look)
    appearance.set_body(ball, appearance.library_look("Glass, clear"))
    tp.recompute()


def _edges(step):
    return range(1, len(step.Shape.Edges) + 1)


def rendered(size, **scene):
    """A picture of the view as it is, `size` pixels, as a Pillow image."""
    from PIL import Image

    from fission180 import render

    path = os.path.join(tempfile.mkdtemp(prefix="fission180-tip-"), "tip.png")
    job = render.Job(
        tp.doc(),
        {
            "path": path,
            "width": size[0],
            "height": size[1],
            "quality": "final",
            "camera": render.camera_of_view(tp.view()),
            "scene": scene,
        },
    )
    if job.wait() != "done":
        raise RuntimeError(job.message)
    return Image.open(path).convert("RGB")
