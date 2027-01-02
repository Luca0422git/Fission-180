# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawing templates a person made: title block layouts (drawing_core.default_layout's
form: the block's size and its fields, each with a caption, place, size and text size),
saved by name in the user's Fission 180 folder and offered by Create Drawing's Template list.
No Qt (the dialog is drawing_templates_ui.py).

    <user data>/Fission180/drawing-templates/title-blocks/<name>.json
"""

import json
import os

from . import drawing, log
from . import drawing_core as core
from .i18n import tr

DEFAULT = tr("Fission 180 title block")
BLANK = tr("Blank sheet (frame only)")
BAD_CHARS = '\\/:*?"<>|'  # (not in a file name on Windows)


class TemplateError(drawing.DrawingError):
    pass


def folder():
    path = os.path.join(drawing.template_folder(), "title-blocks")
    os.makedirs(path, exist_ok=True)
    return path


def _safe(name):
    name = str(name or "").strip()
    if not name or name in (DEFAULT, BLANK):
        raise TemplateError(tr("Give the template a name of its own."))
    if any(c in name for c in BAD_CHARS) or name.startswith("."):
        raise TemplateError(tr("A template's name cannot have {signs} in it.", signs=" ".join(BAD_CHARS)))
    return name


def path_of(name):
    return os.path.join(folder(), _safe(name) + ".json")


def save(name, layout):
    """Save a title block layout as the template `name` (replacing one of that name)."""
    try:
        layout = core.clean_layout(layout)
    except ValueError as exc:
        raise TemplateError(str(exc))
    path = path_of(name)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"name": _safe(name), "layout": layout}, handle, indent=1)
    log("drawing template %s saved" % name)
    return path


def names():
    """The saved templates' names, sorted."""
    found = []
    for entry in sorted(os.listdir(folder())):
        if entry.endswith(".json"):
            found.append(entry[: -len(".json")])
    return found


def load(name):
    """The layout of the template `name`. Raises TemplateError when it cannot be read."""
    try:
        with open(path_of(name), encoding="utf-8") as handle:
            data = json.load(handle)
        return core.clean_layout(data.get("layout") or {})
    except TemplateError:
        raise
    except Exception as exc:
        raise TemplateError(tr("The template {name} cannot be read: {error}", name=name, error=str(exc)))


def choices():
    """What Create Drawing's Template list offers: ours, a blank sheet, then the saved ones."""
    return [DEFAULT, BLANK] + names()


def chosen(choice):
    """(title_block, layout) for a Template list choice."""
    if choice == BLANK:
        return False, None
    if choice in (DEFAULT, "", None):
        return True, None
    return True, load(choice)
