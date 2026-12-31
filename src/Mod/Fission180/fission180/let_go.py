# SPDX-License-Identifier: LGPL-2.1-or-later
"""The shapes our modules keep go when a design is closed (no Qt; nothing is loaded for it).

Many modules remember what they worked out of the last few shapes, and keep each shape so that it is known again. None of
them knows which design a shape was of, and nobody told them of a closed one. One face is enough: it holds the names of
its body, and those the names of the whole design (a big one, opened and closed, left 0.2 GB behind every time, 2026-12-30).
They are named here in one place, and doc_epoch, which hears of every closed design, has them all emptied: that costs the
time to work something out once more, no more. (Fission180Tests/headless/closed_design_check.py names one that is missing.)

Not for the scratch designs our own modules open and close in passing (temporary ones: a fillet makes one for each run), and
not in the list: what is kept by design and emptied by its own module."""

import sys

# (instances: what a copy was built from. A program from before core patch 90 never frees the Python part of an object it
# has read from a file, and with it these shapes stayed)
ON_PARTS = ("_known",)

KEPT = {
    "ai.geometry_facts": ("_KEPT",),
    "blend": ("_INFOS",),
    "blend_beside": ("_KNOWN", "_TOLD"),
    "blend_seam": ("_NONE_IN",),
    "code_design": ("_READ",),
    "decal": ("_MESHES", "_MASSES"),
    "delete": ("_CHECKED",),
    "drawing_light": ("_MADE",),
    "drawing_track": ("_PLACED_SHAPES", "_COUNTS", "_ROOTS"),
    "edge_faces": ("_NUMBERS", "_AROUND"),
    "extrude": ("_WHOLE_FACES",),
    "extrude_prism": ("_REACH",),
    "face_facts": ("_PRINTS",),  # (what it knows of the faces are numbers: they stay)
    "fillet_runout": ("_MEMO",),
    "fillet_sets": ("_FAILED", "_RESULTS"),
    "form_shell": ("_KNOWN",),
    "full_round": ("_LAST",),
    "idle_steps": ("_KNOWN",),
    "joints": ("_SOUND",),
    "kernel_blend": ("_KEPT",),
    "manufacture": ("_REST", "_BODY_SIGS"),
    "mass_exact": ("_SOLIDS", "_GRIDS", "_KNOTS"),
    "overlap_look": ("_SHAPES", "_MEASURED"),
    "pattern": ("_DIFFERENCES",),
    "plastic_advice": ("_SIZES",),
    "presspull_core": ("_PATCH",),
    "primitives": ("_EDGE_POINTS",),
    "reach_look": ("_NETS",),
    "properties_ui": ("_MEASURED",),
    "rebuild": ("_PIECES",),
    "recognize_mesh": ("_FACES",),
    "refind": ("_POOLS",),
    "seam_edges": ("_LAST",),
    "section_mesh": ("_KEPT",),
    "render": ("_MADE",),
    "selection_ui": ("_CORNERS",),
    "shape_checks": ("_VALID", "_FACE_BOXES", "_BOXES", "_BARE", "_VOLUMES"),
    "shape_id": ("_SEEN",),
    "shell_between": ("_LAST",),
    "shell_rescue": ("_MEASURED",),
    "shelling": ("_CORNERS", "_READERS", "_THICK", "_BAKED", "_VALID", "_SKINS", "_BOXES", "_SMALL", "_DRAWN",
                 "_SOUND_WALLS", "_MEASURED", "_REFUSED", "_PROBED"),  # fmt: skip
    "simulation": ("_LOCAL_SHAPES", "_MEASURED"),
    "simulation_lattice": ("_KEPT",),
    "simulation_simplify": ("_KEPT",),
    "surface": ("_POOLS",),
    "surface_analysis": ("_SHARP",),
    "taken_over": ("_ORIGINS",),
    "thread": ("_PARTS",),
    "thread_turns": ("_AXES",),
    "tries_outside": ("_SENT", "_MADE"),
}

# ... and these are dictionaries whose names stay: only what stands under them goes (None: under all of them)
NOTES = {
    # (not "source" and "pick": they are of the blend being made, and go with it. A design closed while one of another
    # design is made in pieces must not take them away: the blend would skip a look at its result)
    "fillet_robust": ("_STATE", ("blockers", "twins", "ungrooved", "between", "refined", "fails", "memo", "suspects",
                                 "tables", "clean", "passed", "corners", "tokens", "told")),  # fmt: skip
    "merge_faces": ("_LAST", None),
    "properties_readout_ui": ("_STATE", ("measured",)),
}


def _empty(module, name):
    for each in KEPT.get(name, ()):
        getattr(module, each).clear()
    each, only = NOTES.get(name, ("", None))
    notes = getattr(module, each) if each else {}
    for name, value in list(notes.items()):
        if only is not None and name not in only:
            continue
        if hasattr(value, "clear"):
            value.clear()
        elif not isinstance(value, (bool, int, float, str)):
            notes[name] = None


def _dialogs(doc):
    """A dialog stands in its class as the `last` one (for the tests), and holds what it worked on: one that is finished
    goes, and one of the closed design."""
    for module in [m for name, m in list(sys.modules.items()) if name.startswith(__package__ + ".")]:
        for cls in [c for c in list(vars(module).values()) if issubclass(type(c), type) and vars(c).get("last") is not None]:
            last = cls.last
            if hasattr(type(last), "__module__") and type(last).__module__.startswith(__package__) and _finished(last, doc):
                cls.last = None


def _finished(dialog, doc):
    if getattr(dialog, "_closed", False):
        return True
    own = getattr(dialog, "doc", None)
    try:
        return own is not None and doc is not None and own.Name == doc.Name
    except Exception:
        return True  # (its design is gone already)


def closed(doc=None):
    """A design is closed, or read again from its file. Never raises."""
    if getattr(doc, "Temporary", False):
        return
    try:
        for proxy in [getattr(obj, "Proxy", None) for obj in getattr(doc, "Objects", ())]:
            for name in ON_PARTS:
                getattr(proxy, "__dict__", {}).pop(name, None)
    except Exception as exc:
        from . import warn

        warn("what the parts of a closed design keep: %s" % exc)
    try:
        _dialogs(doc)
    except Exception as exc:
        from . import warn

        warn("what a closed design's dialogs keep: %s" % exc)
    for name in [*KEPT, *NOTES]:
        module = sys.modules.get("%s.%s" % (__package__, name))
        try:
            if module is not None:
                _empty(module, name)
        except Exception as exc:
            from . import warn

            warn("what %s keeps of a closed design: %s" % (name, exc))
