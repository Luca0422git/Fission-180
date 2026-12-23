# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tooltips of the RENDER workspace (track F): one entry per ribbon command id, as in
tips/animation.py. The texts describe what Fission 180's own dialogs do (render_panels.py)."""

TIPS = {
    "Fission180_RenderPicture": {
        "summary": "Make a photo-like picture of the design and save it as a file.",
        "what": (
            "Works out how light falls on the bodies the 3D view shows, with their appearances, "
            "and saves a PNG picture. It is made on this computer and takes from a few seconds "
            "to some minutes, by its size and quality."
        ),
        "steps": [
            "Turn the 3D view until it shows what the picture should show.",
            "Click Render, then pick Picture Size and Quality.",
            "Say where to save it and click OK.",
            "Wait for the bar, or click Stop to give up.",
        ],
        "tips": [
            "Start with Draft: it shows light and view in seconds.",
            "Transparent Background leaves everything but the design out of the picture.",
        ],
        "picture": "render_picture.png",
    },
    "Fission180_RenderScene": {
        "summary": "Choose the light, background, ground and camera of the design's pictures.",
        "what": (
            "Sets what is around the design in a picture: lamps or a sky, a color or the "
            "surroundings behind it, a ground with its shadow, and the camera's lens. The "
            "settings are saved in the design; a small picture shows them at once."
        ),
        "steps": [
            "Pick an Environment and turn it with Rotation until the light falls well.",
            "Set Background, Ground Plane and Reflections.",
            "Pick a Camera; for Perspective type a Focal Length.",
            "Click OK, then Render.",
        ],
        "tips": [
            "Sunny Day gives hard shadows, Cloudy Day soft ones.",
            "Exposure +1 makes the picture twice as bright.",
        ],
        "picture": "render_scene.png",
    },
    "Fission180_RenderCanvas": {
        "summary": "Show the photo-like picture in the 3D view itself, finer from second to second.",
        "what": (
            "The picture lies over the 3D view: rough after a moment, then finer and finer. When "
            "you turn the view, change a color or the Scene Settings, it starts again. A bar at the "
            "bottom shows the time and how fine it is, with Pause, Save Picture and Stop."
        ),
        "steps": [
            "Click In-canvas Render.",
            "Turn and zoom as usual; let the view rest to see the picture.",
            "Open Scene Settings or Appearance and try the light and the materials.",
            "Click Save Picture to keep what you see, or In-canvas Render again to stop.",
        ],
        "tips": [
            "Ground Plane off makes it about three times faster.",
            "Pause frees the processor and keeps the picture.",
        ],
        "picture": "render_canvas.png",
    },
}
