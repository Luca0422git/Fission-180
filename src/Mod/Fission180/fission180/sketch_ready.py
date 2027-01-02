# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the first sketch of a session needs, made ready beforehand, a small piece at a time.

FreeCAD draws the icon of each of its about 130 sketch commands from its SVG file when the first sketch opens (for
toolbars that Fission 180 keeps hidden), and our own sketch files are read from the disk then: a quarter of a second in
one go on a PC, more on a headset, where the picture must not stand still. `get_ready` does that in pieces, each icon
one, for whoever has a quiet moment: it can be called again and again, and once all is done it does nothing.

Nothing a person sees or a design holds changes: no workbench is activated, no toolbar made, no document asked for."""

from time import perf_counter

from . import log

# (what sketch_ui.edit_sketch takes in on the first sketch; one that is loaded already costs nothing)
OURS = (  # no-tr: begin
    "dialog_place edit_marker edit_rollback sketch_arc_middle sketch_areas sketch_axes sketch_centerline "
    "sketch_curve_picks sketch_dimension_signs sketch_draw_helpers sketch_external sketch_feature_options "
    "sketch_field_names sketch_grid sketch_helpers sketch_line sketch_mode sketch_palette sketch_pattern_core "
    "sketch_pattern_glyphs sketch_pattern_record sketch_put_back sketch_right_angles sketch_select sketch_ui"
    # no-tr: end
).split()
THEIRS = ("SketcherGui", "Sketcher", "Profiles", "Show")

_state = {"pieces": None, "done": False}


def _load(name):
    import importlib

    importlib.import_module(name)


def _icon(command):
    import FreeCADGui as Gui

    name = Gui.Command.get(command).getInfo().get("pixmap")
    if name:
        Gui.getIcon(name)  # (FreeCAD keeps it: its toolbars take the same one)


def _pieces():
    """What there is to do, one function after the other (the commands are known once SketcherGui is loaded)."""
    for name in THEIRS:
        yield lambda name=name: _load(name)
    for name in OURS:
        yield lambda name=name: _load("%s.%s" % (__package__, name))
    import FreeCADGui as Gui

    for command in Gui.listCommands():
        if command.startswith("Sketcher_"):
            yield lambda command=command: _icon(command)


def get_ready(seconds=0.005):
    """Do the next pieces until `seconds` have gone by (one at least: loading SketcherGui is one that cannot be
    divided). True while some are left. Never raises; a piece that fails is left out: the first sketch does it then."""
    if _state["done"]:
        return False
    end = perf_counter() + seconds
    if _state["pieces"] is None:
        _state["pieces"] = _pieces()
    while True:
        try:
            piece = next(_state["pieces"], None)
        except Exception as exc:
            log("the first sketch: not all is made ready (%s)" % exc)
            piece = None
        if piece is None:
            _state.update(pieces=None, done=True)
            return False
        try:
            piece()
        except Exception as exc:
            log("the first sketch: one thing is not ready yet (%s)" % exc)
        if perf_counter() >= end:
            return True
