# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI panel in VR, as plain data and arithmetic (fission180/vr_ai.py shows it; Luca,
2026-12-14: "Another thing missing is the AI tab. I'd like to be able to open the AI tab and see
the AI working in real time in VR").

- When: VR shows the AI panel exactly while the desktop shows it (ai_panel_ui: UTILITIES > AI,
  the ≡ menu's AI entry, an AI call that opens it on Activity), unless it was pulled out of the
  main window: a floating dock is a window of its own, and VR's pop-up windows show it already
  (vr_windows).
- Where: anchored to the LEFT controller like the dialogs (Luca, round 2: "I want all the dialog
  boxes and options to be anchored to the left controller ... I don't want it to follow my
  gaze"): on its left side, in the dialogs' line (vr_panels_core.left_stack), beyond the dialogs
  open now (a dialog wants an answer: it stays nearest the controller). Static to the
  controller: it moves with the hand, never turns to the head.
- Size: the X panel's browser's pixels per metre (13 px text is 6.5 mm, readable at arm's
  length); the dock is as tall as the main window, so a taller one is shown AI_MAX_H tall.
- Typing: VR's text keyboard (vr_keyboard) types into the panel's text boxes: the chat's message
  box, the key and address boxes get it and no note (review, round 4: "Type your message on the
  keyboard" said the opposite of what VR does; the round 4 had the pad's ABC page here, merged
  into VR's keyboard: merge/vr-round4). Only a text box of the panel neither VR's keyboard nor the
  number pad serves gets a note above the panel: "Type it on the keyboard".
- Live: the panels layer grabs a new picture when the dock repainted (vr_panels.MirrorPanel);
  Qt paints nothing of a minimized window, so then it is looked at again every POLL_S.

Pure Python (vr_math, vr_panels_core): unit tested in Fission180Tests/unit/test_vr_ai_core.py.
"""

from . import vr_math as m
from . import vr_panels_core as panels
from .i18n import tr

AI_PX_PER_M = panels.BROWSER_PX_PER_M  # like the X panel's browser: readable at arm's length
AI_MAX_H = 0.34  # the dock is as tall as the window: shown at most this tall (more px per metre)
POLL_S = 1.0  # a minimized window (never painted): a new picture is looked for this often

NOTE_SIZE = (0.30, 0.032)  # metres
NOTE_FONT = 0.42  # its text's pixel size, a part of its height (bold)
NOTE_GAP = 0.006  # between the panel's top edge and the note
NOTE_LIFT = 0.002  # the note a little in front of the panel's plane
NOTES = {
    "text": tr("Type it on the keyboard"),  # (a text box neither the pad nor VR's keyboard serves)
}


def mirrored(shown, floating):
    """VR shows the dock: the desktop shows it, docked in the main window (a floating one is a
    window of its own: vr_windows shows it)."""
    return bool(shown) and not bool(floating)


def size_m(px_w, px_h, px_per_m=AI_PX_PER_M, max_h=AI_MAX_H):
    """(width, height) in metres of a dock px_w x px_h pixels: px_per_m, or more pixels per
    metre for a tall one, so it is at most max_h tall (vr_panels.MirrorPanel does the same with
    px_per_m and max_height)."""
    density = panels.fit_density(px_h, px_per_m, max_h)
    return (float(px_w) / density, float(px_h) / density)


def panel_pose(dialog_sizes, ai_size, frame=panels.READ_FRAME):
    """The AI panel's pose in the left controller's space: on the controller's left side,
    beyond the dialogs (sizes [(width, height)] in their order on the controller, the nearest
    first), their tops in one line, turned as they are."""
    return panels.left_stack(list(dialog_sizes) + [tuple(ai_size)], frame)[-1]


def note_text(field):
    """The note for the box of the panel that has the keyboard: field "pad" (the number pad
    serves it) or "keyboard" (VR's text keyboard serves it: the chat's message box, the key, the
    address; vr_keyboard), no note; "text" (a text box neither serves: "Type it on the keyboard")
    or None (no box: no note)."""
    return NOTES.get(field)


def note_pose(panel_pose_, panel_height, size=NOTE_SIZE):
    """The note's pose (same parent as the panel): just above the panel's top edge, in its
    plane (a hair in front)."""
    up = panel_height / 2.0 + size[1] / 2.0 + NOTE_GAP
    return m.pose_mul(panel_pose_, ((0.0, up, NOTE_LIFT), panels.NO_TURN))


def poll_due(now, last, minimized, every=POLL_S):
    """A minimized window's panel is looked at again (Qt paints none of its widgets, so no
    repaint says it changed): every `every` seconds (at once the first time, or when the clock
    went back). A shown window: never (its repaints say when)."""
    if not minimized:
        return False
    return last is None or not 0.0 <= now - last < every
