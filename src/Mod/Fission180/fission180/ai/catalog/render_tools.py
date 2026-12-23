# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI tools for the RENDER workspace (track F, docs/fission180/render.md): scene_settings and
render_picture. The work is in fission180/ai/actions/render_actions.py, on the same code as the
workspace's dialogs (fission180/render.py, render_core.py). Pure Python.

(The tool `render`, verify_tools.py, is another thing: a quick technical picture for the AI to
check its own work.)"""

from .kit import array, boolean, enum, integer, number, schema, string, vector3
from .registry import define, example

ENVIRONMENTS = ("studio", "even", "strips", "dark", "day", "overcast", "evening", "picture")
ASPECTS = ("view", "16:9", "3:2", "4:3", "1:1", "3:4", "2:3", "9:16")
QUALITIES = ("draft", "standard", "final")
VIEWS = ("window", "iso", "front", "back", "top", "bottom", "left", "right")


def _extra_scene(args, problems):
    if args.get("reset") and len(args) > 1:
        problems.append("reset stands alone: it puts every setting back")


def _extra_picture(args, problems):
    if "direction" in args and "view" in args:
        problems.append("give view (a standard view) or direction, not both")
    for key in ("direction", "up"):
        if key in args and not any(abs(c) > 1e-12 for c in args[key]):
            problems.append("%s must not be [0, 0, 0]" % key)
    if "scale" in args and "configurations" not in args:
        problems.append("scale goes with configurations")


define(
    "scene_settings",
    "Scene Settings",
    "render",
    "RENDER > SETUP > Scene Settings",
    "Read or change what is around the design in its photo-like pictures (render_picture), saved "
    "in the design: environment (the light: studio softboxes, even white, strips of light tubes, "
    "dark studio, sunny day, overcast, evening sun; picture: the "
    "design's own, given with picture: a .hdr, .exr, panorama or photo, which is kept in the design), rotation (degrees the light is turned about "
    "the vertical, counter-clockwise from above), brightness (percent), background (color: one "
    "color; environment: the surroundings are seen), color, ground (the design stands on a floor "
    "that shows its shadow), reflections (the floor mirrors it), relief (the patterns of wood, knurl, carbon, leather... are "
    "real heights in millimetres, on by default; off: colors only), camera (view: as the 3D view; "
    "orthographic; perspective with focal_length in mm on a 36 x 24 mm picture), exposure (stops: "
    "+1 is twice as bright), blur (depth of field: what is not as far away as focus, a point [x, y, z] mm of the "
    "design, is blurred, by a real lens of f_number: 2 much, 16 little), aspect (the picture's shape). Lamps: render_lamp. Without arguments it only reads. "
    "Answers every setting.",
    schema(
        {
            "environment": enum(ENVIRONMENTS, "the light around the design"),
            "picture": string("a picture file (full path) as the design's surroundings: light and background"),
            "rotation": number("degrees the light is turned", minimum=-360, maximum=360),
            "brightness": number("percent of the light's normal strength", minimum=0, maximum=1000),
            "background": enum(("color", "environment"), "what is seen behind the design"),
            "color": string('the background color, "#rrggbb"'),
            "ground": boolean("a floor with the design's shadow"),
            "reflections": boolean("the floor mirrors the design"),
            "relief": boolean("wood, knurl, carbon, leather, brushed metal have real heights"),
            "camera": enum(("view", "orthographic", "perspective"), "the kind of camera"),
            "focal_length": number("mm, for the perspective camera", minimum=10, maximum=500),
            "exposure": number("stops", minimum=-10, maximum=10),
            "blur": boolean("depth of field"),
            "focus": vector3("[x, y, z] mm: what is sharp (default: the design's middle)"),
            "f_number": number("the lens' opening: small numbers blur more", minimum=0.5, maximum=1000),
            "aspect": enum(ASPECTS, "the picture's shape (view: as the 3D view)"),
            "reset": boolean("put every setting back to its default", default=False),
        }
    ),
    extra=_extra_scene,
    needs=("design",),
    own_id=False,
    title_fn=lambda a: "AI: Scene Settings",
    examples=[
        example({"environment": "day", "rotation": 40}, "sunlight from the side"),
        example(
            {"background": "color", "color": "#20242c", "ground": True, "reflections": True},
            "on a polished dark floor",
        ),
        example({"camera": "perspective", "focal_length": 35, "aspect": "16:9"}, "a wide lens"),
        example({"blur": True, "focus": [0, 0, 20], "f_number": 2.8}, "one place sharp, the rest soft"),
        example({"picture": "~/pictures/workshop.hdr", "rotation": 90, "background": "environment"}, "a room of one's own"),
        example({}, "read the settings"),
    ],
)


def _extra_lamp(args, problems):
    what = args.get("action", "list")
    if what in ("list", "remove") and set(args) - {"action", "name"}:
        problems.append("%s takes no other values" % what)
    if "rename" in args and what != "change":
        problems.append("rename goes with action change")


define(
    "render_lamp",
    "Lamps",
    "render",
    "RENDER > SETUP > Lamps",
    "Lamps placed in the scene of the design's photo-like pictures, besides scene_settings' environment "
    "(turn that down with its brightness, or use environment dark, to see them well). action add, "
    "change, remove, list (default). kind box (a soft box: width x height, soft shadows) or spot (a "
    "cone of angle degrees from a lamp size mm across). at: the point of the design it is aimed at; it "
    "stands distance mm from there, azimuth degrees from the design's front to the right (90: right "
    "side, 180: behind) and elevation degrees above the horizon. brightness in percent where it is "
    "aimed: 100 alone makes white paper white. What add is not given fits the design. Lengths in mm. "
    "The lamps are not in the picture themselves, only their light and their reflections. Answers all lamps.",
    schema(
        {
            "action": enum(("list", "add", "change", "remove"), "what to do", default="list"),
            "name": string("which lamp (add: its name)"),
            "rename": string("change: its new name"),
            "kind": enum(("box", "spot"), "soft box or spot"),
            "at": vector3("[x, y, z] mm: what it is aimed at"),
            "azimuth": number("degrees from the front to the right", minimum=-360, maximum=360),
            "elevation": number("degrees above the horizon", minimum=-90, maximum=90),
            "distance": number("mm from that point", minimum=0.01, maximum=1000000),
            "width": number("mm, a soft box", minimum=0.01, maximum=1000000),
            "height": number("mm, a soft box", minimum=0.01, maximum=1000000),
            "size": number("mm across, a spot's lamp", minimum=0.01, maximum=1000000),
            "angle": number("degrees, a spot's cone", minimum=1, maximum=170),
            "brightness": number("percent, where it is aimed", minimum=0, maximum=10000),
            "color": string('"#rrggbb"'),
            "on": boolean("off: kept, but dark"),
        }
    ),
    extra=_extra_lamp,
    needs=("design",),
    own_id=False,
    title_fn=lambda a: "AI: Lamps",
    examples=[
        example({"action": "add", "kind": "box", "azimuth": -45, "elevation": 40}, "a soft box, front left"),
        example({"action": "add", "kind": "spot", "at": [0, 0, 20], "angle": 25, "brightness": 200}, "a spot on one place"),
        example({"action": "change", "name": "Spot", "color": "#ffd9a0", "brightness": 60}, "warmer and weaker"),
        example({}, "list them"),
    ],
)

define(
    "render_picture",
    "Render",
    "render",
    "RENDER > RENDER > Render",
    "Make a photo-like picture of the visible bodies with their appearances (path-traced on the "
    "person's computer: light, shadow, glass, metal) and save it as a PNG or JPEG file: for showing a "
    "design, not for checking it (render is quick and exact for that). Set appearances first "
    "(appearance), then the light (scene_settings). view: window (what the 3D view shows; the "
    "default with the window), or a standard view that fits the design (iso, front...), or "
    "direction [x, y, z] where the camera stands. width in pixels (default 1280), height (default: "
    "by the scene's aspect), quality draft (seconds) | standard | final (minutes when it is big). "
    "transparent: nothing but the design. Answers the file, its size, the time it took and a small "
    "copy of the picture to look at. A file that exists is not replaced unless overwrite is true. "
    "configurations: in a configured design one picture for each of these rows (names; [\"all\"]: "
    "every one), named <picture>-<configuration>.png, all with the same light and from the same side; "
    "scale same (default: one camera for all, a longer part is longer in its picture), each (every one "
    "fills its picture) or view (the camera stays where it is). A row that cannot be made is named with "
    "its reason; the design stays on its own configuration. "
    "Refused with the reason where Fission 180 has no renderer.",
    schema(
        {
            "path": string("the picture file to write (a full path, .png or .jpg)"),
            "view": enum(VIEWS, "where the camera stands"),
            "direction": vector3("[x, y, z] where the camera looks from (instead of view)"),
            "up": vector3("[x, y, z] the picture's up (default: Z)"),
            "zoom": number("closer than what fits the design (2: twice)", minimum=0.05, maximum=50),
            "width": integer("pixels", default=1280, minimum=16, maximum=8000),
            "height": integer("pixels (default: by the aspect)", minimum=16, maximum=8000),
            "quality": enum(QUALITIES, "how clean the picture is", default="standard"),
            "transparent": boolean("leave the background out", default=False),
            "configurations": array(string("name"), 'a picture for each of these rows; ["all"]', 1, 200),
            "scale": enum(("same", "each", "view"), "with configurations",
                          default="same"),
            "timeout": integer("stop after this many seconds", default=900, minimum=5, maximum=7200),
        },
        ["path"],
    ),
    changes=False,
    writes_files=True,
    confirm_overwrite=True,
    needs=("design",),
    extra=_extra_picture,
    title_fn=lambda a: "AI: Render",
    examples=[
        example({"path": "~/pictures/bracket.png"}, "the design as the window shows it"),
        example(
            {"path": "~/pictures/bracket.png", "view": "iso", "quality": "draft", "width": 640},
            "a quick look",
        ),
        example(
            {"path": "~/pictures/hero.png", "direction": [1, -2, 0.7], "width": 3840, "quality": "final"},
            "a big, clean picture from the front right",
        ),
        example(
            {"path": "~/pictures/bracket.png", "configurations": ["all"], "view": "iso"},
            "every size of a configured design, at the same scale",
        ),
    ],
)


def _extra_canvas(args, problems):
    if "path" in args and args.get("action") != "save":
        problems.append("path goes with action save")


define(
    "canvas_render",
    "In-canvas Render",
    "render",
    "RENDER > IN-CANVAS RENDER > In-canvas Render",
    "The photo-like picture in the window's 3D view itself, finer from second to second, as the "
    "person sees it: for trying light, colors and views together. action start (default) shows "
    "RENDER and begins (or goes on), pause, resume, stop, status, save (path: a PNG or JPEG file of what "
    "shows). It starts again by itself after set_view, appearance, scene_settings or a change of the "
    "design. light_paths: wait until the picture has so many per pixel (48 is as fine as Draft, 160 "
    "Standard, 640 Final; start and save wait for 32 by default, 0: do not wait), at most timeout "
    "seconds. Answers the state, the light paths and a small copy of the picture. For a picture of a "
    "given size, or without a window: render_picture.",
    schema(
        {
            "action": enum(("start", "status", "pause", "resume", "save", "stop"), "what to do", default="start"),
            "light_paths": integer("wait for this fineness", minimum=0, maximum=640),
            "timeout": integer("wait at most this many seconds", default=120, minimum=1, maximum=3600),
            "path": string("save: the picture file to write (a full path, .png or .jpg)"),
        }
    ),
    changes=False,
    writes_files=True,
    confirm_overwrite=True,
    needs=("design", "gui"),
    extra=_extra_canvas,
    title_fn=lambda a: "AI: In-canvas Render",
    examples=[
        example({}, "show the picture in the 3D view"),
        example({"action": "status", "light_paths": 160}, "wait until it is as fine as Standard"),
        example({"action": "save", "path": "~/pictures/view.png"}, "keep what shows"),
        example({"action": "stop"}, "the ordinary view again"),
    ],
)


def _extra_turntable(args, problems):
    _extra_picture(args, problems)
    if args.get("only_time") and "path" in args:
        problems.append("only_time makes nothing: leave path out")


define(
    "render_turntable",
    "Turntable",
    "render",
    "RENDER > RENDER > Turntable",
    "The design turning once round, as photo-like pictures: kind pictures (count of them, default 36, "
    "frame_00001.png ... in the folder path) or video (an .mp4 of count pictures at fps a second, default 6 "
    "seconds at 12). Camera, light and lamps stand still, the design turns counter-clockwise about its "
    "upright middle line. This takes long: ask with only_time first (it measures a small piece and answers "
    "the seconds, nothing is written) and tell the person. view, direction, width, height, quality, transparent: "
    "as in render_picture. Refused when it would take longer than timeout. Answers where it is, the time it "
    "took, and four of the pictures side by side.",
    schema(
        {
            "path": string("pictures: the folder to make; video: the .mp4 file (full paths)"),
            "kind": enum(("pictures", "video"), "what to make", default="pictures"),
            "count": integer("how many pictures one turn has", minimum=2, maximum=1000),
            "fps": integer("video: pictures a second", default=12, minimum=1, maximum=120),
            "only_time": boolean("say how long it would take, make nothing", default=False),
            "view": enum(VIEWS, "where the camera stands"),
            "direction": vector3("[x, y, z] where the camera looks from (instead of view)"),
            "up": vector3("[x, y, z] the picture's up (default: Z)"),
            "zoom": number("closer than what fits the turning design (2: twice)", minimum=0.05, maximum=50),
            "width": integer("pixels", default=1280, minimum=16, maximum=8000),
            "height": integer("pixels (default: by the aspect)", minimum=16, maximum=8000),
            "quality": enum(QUALITIES, "how clean each picture is", default="standard"),
            "transparent": boolean("pictures: leave the background out", default=False),
            "timeout": integer("at most this many seconds", default=1800, minimum=5, maximum=86400),
        }
    ),
    changes=False,
    writes_files=True,
    confirm_overwrite=True,
    needs=("design",),
    extra=_extra_turntable,
    title_fn=lambda a: "AI: Turntable",
    examples=[
        example({"only_time": True, "view": "iso", "width": 800, "quality": "draft"}, "how long would it take?"),
        example({"path": "~/pictures/bracket-round", "view": "iso", "width": 800}, "36 pictures"),
        example({"path": "~/pictures/bracket.mp4", "kind": "video", "count": 72, "fps": 24, "quality": "draft"}, "3 seconds of video"),
    ],
)
