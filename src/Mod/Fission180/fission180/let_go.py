# SPDX-License-Identifier: LGPL-2.1-or-later
"""The shapes our modules keep go when a design is closed (no Qt; nothing is loaded for it).

Many modules remember what they worked out of the last few shapes, and keep each shape so that it is known again. None of
them knows which design a shape was of, and nobody told them of a closed one: a big design opened and closed left 0.2 GB
behind every time, most of it the faces of face_facts (2026-12-30). They are named here in one place, and doc_epoch, which
hears of every closed design, has them all emptied: that costs the time to work something out once more, no more.

Not for the scratch designs our own modules open and close in passing (temporary ones: a fillet makes one for each run), and
not in the list: what is kept by design and emptied by its own module, and what a thread beside the window may be reading."""

import sys

KEPT = {
    "blend_seam": ("_NONE_IN",),
    "code_design": ("_READ",),
    "decal": ("_MESHES", "_MASSES"),
    "delete": ("_CHECKED",),
    "drawing_light": ("_MADE",),
    "drawing_track": ("_PLACED_SHAPES", "_COUNTS", "_ROOTS"),
    "edge_faces": ("_NUMBERS",),
    "extrude": ("_WHOLE_FACES",),
    "extrude_prism": ("_REACH",),
    "face_facts": ("_PRINTS",),  # (what it knows of the faces are numbers: they stay)
    "fillet_runout": ("_MEMO",),
    "fillet_sets": ("_FAILED", "_RESULTS"),
    "form_shell": ("_KNOWN",),
    "full_round": ("_LAST",),
    "manufacture": ("_REST", "_BODY_SIGS"),
    "mass_exact": ("_SOLIDS",),
    "overlap_look": ("_SHAPES", "_MEASURED"),
    "pattern": ("_DIFFERENCES",),
    "plastic_advice": ("_SIZES",),
    "presspull_core": ("_PATCH",),
    "primitives": ("_EDGE_POINTS",),
    "reach_look": ("_NETS",),
    "rebuild": ("_PIECES",),
    "recognize_mesh": ("_FACES",),
    "refind": ("_POOLS",),
    "seam_edges": ("_LAST",),
    "section_mesh": ("_KEPT",),
    "selection_ui": ("_CORNERS",),
    "shape_checks": ("_VALID", "_FACE_BOXES", "_BOXES", "_BARE", "_VOLUMES"),
    "shape_id": ("_SEEN",),
    "shell_between": ("_LAST",),
    "shell_rescue": ("_MEASURED",),
    "shelling": ("_CORNERS", "_READERS", "_THICK", "_BAKED", "_VALID", "_SKINS", "_BOXES", "_SMALL", "_DRAWN",
                 "_SOUND_WALLS", "_MEASURED"),  # fmt: skip
    "surface": ("_POOLS",),
    "surface_analysis": ("_SHARP",),
    "taken_over": ("_ORIGINS",),
    "thread": ("_PARTS",),
    "thread_turns": ("_AXES",),
}


def closed(doc=None):
    """A design is closed, or read again from its file. Never raises."""
    if getattr(doc, "Temporary", False):
        return
    for name, kept in KEPT.items():
        module = sys.modules.get("%s.%s" % (__package__, name))
        for each in kept if module is not None else ():
            try:
                getattr(module, each).clear()
            except Exception as exc:
                from . import warn

                warn("what %s.%s keeps of a closed design: %s" % (name, each, exc))
