# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tooltips of the RENDER workspace (track F): one entry per ribbon command id, as in
tips/animation.py. The texts describe what Fission 180's own dialogs do (render_panels.py)."""

from ..i18n import tr

TIPS = {
    "Fission180_RenderPicture": {
        "summary": tr("Make a photo-like picture of the design and save it as a file."),
        "what": (
            tr("Works out how light falls on the bodies the 3D view shows, with their appearances, "
            "and saves a PNG or JPEG picture. It is made on this computer and takes from a few seconds "
            "to some minutes, by its size and quality.")
        ),
        "steps": [
            tr("Turn the 3D view until it shows what the picture should show."),
            tr("Click Render, then pick Picture Size and Quality."),
            tr("Say where to save it and click OK."),
            tr("Wait for the bar, or click Stop to give up."),
        ],
        "tips": [
            tr("Start with Draft: it shows light and view in seconds."),
            tr("Transparent Background leaves everything but the design out of the picture."),
            tr("In a configured design, Configurations makes a picture of each row you choose, all at "
            "one scale."),
        ],
        "picture": "render_picture.png",
    },
    "Fission180_RenderScene": {
        "summary": tr("Choose the light, background, ground and camera of the design's pictures."),
        "what": (
            tr("Sets what is around the design in a picture: lamps or a sky, a color or the "
            "surroundings behind it, a ground with its shadow, and the camera's lens. The "
            "settings are saved in the design. Generate Preview makes a small picture with them.")
        ),
        "steps": [
            tr("Pick an Environment and turn it with Rotation until the light falls well."),
            tr("Set Background, Ground Plane and Reflections."),
            tr("Pick a Camera; for Perspective type a Focal Length."),
            tr("Click Generate Preview to see them on the design."),
            tr("Click OK, then Render."),
        ],
        "tips": [
            tr("Sunny Day gives hard shadows, Cloudy Day soft ones."),
            tr("Exposure +1 makes the picture twice as bright."),
        ],
        "picture": "render_scene.png",
    },
    "Fission180_RenderCanvas": {
        "summary": tr("Show the photo-like picture in the 3D view itself, finer from second to second."),
        "what": (
            tr("The picture lies over the 3D view: rough after a moment, then finer and finer. When "
            "you turn the view, change a color or the Scene Settings, it starts again. A bar at the "
            "bottom shows the time and how fine it is, with Pause, Save Picture and Stop.")
        ),
        "steps": [
            tr("Click In-canvas Render."),
            tr("Turn and zoom as usual; let the view rest to see the picture."),
            tr("Open Scene Settings or Appearance and try the light and the materials."),
            tr("Click Save Picture to keep what you see, or In-canvas Render again to stop."),
        ],
        "tips": [
            tr("Ground Plane off makes it about three times faster."),
            tr("Pause frees the processor and keeps the picture."),
        ],
        "picture": "render_canvas.png",
    },
    "Fission180_RenderLamps": {
        "summary": tr("Place soft boxes and spots round the design."),
        "what": (
            tr("Adds lamps to the light of the Environment, each aimed at a point you click on the design. "
            "Brightness is measured there: 100 % alone makes white paper white. Lines show the lamps "
            "while the dialog is open; the picture has their light, not the lamps.")
        ),
        "steps": [
            tr("Click Add Soft Box or Add Spot."),
            tr("Click a point of the design to aim it."),
            tr("Set where it stands with Direction, Height Angle and Distance."),
            tr("Set its size and Brightness, then click OK."),
        ],
        "tips": [
            tr("A large lamp, or one that is near, gives soft shadows; a small one sharp ones."),
            tr("Choose Dark Studio or a low Brightness in Scene Settings to see the lamps' own light."),
        ],
        "picture": "render_lamps.png",
    },
    "Fission180_RenderTurntable": {
        "summary": tr("Make pictures or a video of the design turning once round."),
        "what": (
            tr("Renders the design again and again, each time turned a little further about its upright "
            "middle line, while camera and lamps stand still. The dialog says how long it will take "
            "before you start: it makes a small piece first and measures.")
        ),
        "steps": [
            tr("Turn the 3D view until it shows the design as the first picture should."),
            tr("Click Turntable and choose Pictures or Video."),
            tr("Pick the size, the quality and how many pictures, and read the time."),
            tr("Say where to save it and click OK."),
        ],
        "tips": [
            tr("36 pictures are one every 10 degrees, as web shops use them."),
            tr("Draft at a small size is good enough for a first look."),
        ],
        "picture": "render_turntable.png",
    },
}
