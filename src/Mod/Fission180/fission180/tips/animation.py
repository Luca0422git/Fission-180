# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tooltips of the ANIMATION workspace (wave 8, builder tips-workspaces).

One entry per ribbon command id: "summary" (the small tooltip), "what", "steps", "tips" and
"picture" (a file in fission180/icons/tips/, made by tools/fission180/tip_pictures_animation.py).
The texts describe what Fission 180's own dialogs do (animation_ui.py, animation_panels.py,
animation_timeline_ui.py). Animating never moves anything in the design itself.
"""

from ..i18n import tr

_PLAYHEAD = tr("Drag the playhead on the timeline to the time the move should end.")

TIPS = {
    "Fission180_AnimNewStoryboard": {
        "summary": tr("Add a storyboard: a new animation of the design."),
        "what": (
            tr("A storyboard is one animation, shown as a tab under the timeline. Clean starts "
            "with every component where the design has it; Start from end of previous starts "
            "where the last storyboard ended, to go on from there.")
        ),
        "steps": [
            tr("Click New Storyboard."),
            tr("Pick the Storyboard Type: Clean or Start from end of previous."),
            tr("Type a Name and click OK: a new tab opens under the timeline."),
        ],
        "tips": [
            tr("Right-click a storyboard tab > Reverse turns an explode into an assemble."),
        ],
        "picture": "anim_new_storyboard.png",
    },
    "Fission180_AnimTransform": {
        "summary": tr("Move or turn components; past the start it is recorded as an action."),
        "what": (
            tr("Moves or turns the components you pick with the arrows and rings, or typed "
            "distances and angles. With the playhead past 0 the move becomes an action on the "
            "timeline that ends at the playhead; at 0 it only sets where they start.")
        ),
        "steps": [
            _PLAYHEAD,
            tr("Click Transform Components, then click the components."),
            tr("Drag an arrow or a ring, or type X / Y / Z Distance and Angle."),
            tr("Click OK: a bar appears on the component's row."),
        ],
        "tips": [
            tr("Set Pivot moves the centre the components turn about."),
            tr("Trail Line Visibility draws the path as a line."),
        ],
        "picture": "anim_transform.png",
    },
    "Fission180_AnimRestoreHome": {
        "summary": tr("Send the selected components back to where the design has them."),
        "what": (
            tr("Puts components back in their design position. Past the start of the timeline "
            "this is recorded as a move action ending at the playhead, so they fly home.")
        ),
        "steps": [
            tr("Click the components to send home (in the view or the browser)."),
            _PLAYHEAD,
            tr("Click Restore Home."),
        ],
        "tips": [],
        "picture": "anim_restore_home.png",
    },
    "Fission180_AnimExplodeOne": {
        "summary": tr("Move the components of an assembly apart; subassemblies stay whole."),
        "what": (
            tr("Makes an exploded view in one click: the biggest component stays and the others "
            "move away from it, evenly spaced. One Level moves the direct children only; "
            "subassemblies move as one piece.")
        ),
        "steps": [
            _PLAYHEAD,
            tr("Click the assembly (nothing picked: the whole design)."),
            tr("Click Auto Explode: One Level."),
            tr("Set Explosion Scale and One-Step or Sequential; click OK."),
        ],
        "tips": [
            tr("Sequential moves them one after another, the farthest first."),
        ],
        "picture": "anim_explode_one.png",
    },
    "Fission180_AnimExplodeAll": {
        "summary": tr("Move every component apart, also the parts inside subassemblies."),
        "what": (
            tr("Like Auto Explode: One Level, but every level comes apart: the parts of each "
            "subassembly also move away from each other. Good for a full exploded view of a "
            "product.")
        ),
        "steps": [
            _PLAYHEAD,
            tr("Click the assembly (nothing picked: the whole design)."),
            tr("Click Auto Explode: All Levels."),
            tr("Set Explosion Scale and One-Step or Sequential; click OK."),
        ],
        "tips": [],
        "picture": "anim_explode_all.png",
    },
    "Fission180_AnimManualExplode": {
        "summary": tr("Pick components and the direction each one explodes along."),
        "what": (
            tr("Explodes components one by one in directions you choose, when Auto Explode does "
            "not pick the right ones. Six arrows show on each picked component; click the dot "
            "at an arrow's end, or pick the Axis in the dialog.")
        ),
        "steps": [
            _PLAYHEAD,
            tr("Click Manual Explode, then click a component."),
            tr("Click an arrow's end dot (or pick the Axis) and type the Distance."),
            tr("Repeat for other components; click OK."),
        ],
        "tips": [],
        "picture": "anim_explode_manual.png",
    },
    "Fission180_AnimShowHide": {
        "summary": tr("Show or hide the selected components at the playhead."),
        "what": (
            tr("Makes components appear or disappear in the animation, for example to show what "
            "is inside a case. Past the start it is recorded as an action (instant, or a fade "
            "over a duration); at 0 it sets what shows from the start.")
        ),
        "steps": [
            tr("Click the components."),
            tr("Drag the playhead to the time it should happen."),
            tr("Click Show/Hide."),
        ],
        "tips": [
            tr("Right-click the action > Edit Action to make it fade."),
        ],
        "picture": "anim_show_hide.png",
    },
    "Fission180_AnimCallout": {
        "summary": tr("Add a text note pinned to a point of a component."),
        "what": (
            tr("Puts a callout (a text with a line to a point) in the animation, shown from the "
            "playhead on. Pinned to a component it moves with it; it also shows in the "
            "published video.")
        ),
        "steps": [
            tr("Drag the playhead to where the note should appear."),
            tr("Click Create Callout, then click a point on the model."),
            tr("Type the Text and click OK."),
        ],
        "tips": [
            tr("Its bar on the timeline can be dragged and stretched like any action."),
        ],
        "picture": "anim_callout.png",
    },
    "Fission180_AnimView": {
        "summary": tr("Choose whether turning and zooming the view is recorded as a camera move."),
        "what": (
            tr("With View on (the default), turning, panning or zooming the view with the "
            "playhead past 0 is recorded as a View action, so the camera moves in the "
            "animation. Switch it off to look around without recording.")
        ),
        "steps": [
            tr("Drag the playhead to where the camera move should end."),
            tr("Make sure View is on (ticked), then orbit, pan or zoom."),
            tr("Click View to switch recording off when done."),
        ],
        "tips": [
            tr("With the playhead at 0 the view sets how the storyboard starts."),
        ],
        "picture": "anim_view.png",
    },
    "Fission180_AnimPublishVideo": {
        "summary": tr("Save the storyboard (or all of them) as a video file."),
        "what": (
            tr("Plays the animation off screen and writes it to a video: MP4 or AVI, with nothing "
            "to install, or a series of PNG pictures. Choose the storyboards, "
            "the size and the frame rate.")
        ),
        "steps": [
            tr("Click Publish Video."),
            tr("Pick the Video Scope: Current Storyboard or All Storyboards."),
            tr("Pick the Video Resolution, File Type and Frame Rate."),
            tr("Check Save As (Browse... picks another file) and click OK; Cancel stops it."),
        ],
        "tips": [
            tr("AVI plays in VLC and Windows' players."),
        ],
        "picture": "anim_publish_video.png",
    },
}
