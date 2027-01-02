# SPDX-License-Identifier: LGPL-2.1-or-later
"""Operation templates (Fusion's Store as Template / Create From Template): operations kept under
a name with all their settings but without the geometry they were picked on, in the user's own
folder beside the tool library (Templates/<name>.json), and made again in any setup. No Qt."""

import json
import os

from . import log
from . import manufacture_core as core
from . import manufacture_tools
from .i18n import tfmt, tr

CamError = core.CamError
ENDING = ".json"


def folder(create=False):
    path = os.path.join(manufacture_tools.base_dir(), "Templates")
    if create:
        os.makedirs(path, exist_ok=True)
    return path


def _file(name):
    try:
        return os.path.join(folder(), manufacture_tools._safe(name) + ENDING)
    except CamError:
        raise CamError(tr("Give the template a name (letters, digits, spaces)."))


def names():
    """The templates there are, by name."""
    try:
        found = [n[: -len(ENDING)] for n in os.listdir(folder()) if n.endswith(ENDING)]
    except OSError:
        return []
    return sorted(found, key=str.lower)


def without_geometry(kind, options):
    """An operation's settings as a template keeps them: what belongs to one part's own geometry
    (places of tabs and entries, a picked boundary) goes, everything else stays."""
    out = core.op_options(kind, options)
    out["linking"]["entry_points"] = []
    if isinstance(out["geometry"].get("tabs"), dict):
        out["geometry"]["tabs"]["points"] = []
    return out


def save(name, operations, replace=False):
    """Keep `operations` ([{"kind", "label", "options"}]) under `name`; the name as it is kept."""
    path = _file(name)
    if not operations:
        raise CamError(tr("Pick the operations of the template first."))
    if os.path.exists(path) and not replace:
        raise CamError(
            tr("There is a template called {path} already.", path=os.path.basename(path)[:-5])
        )
    kept = [
        {
            "kind": row["kind"],
            "label": str(row.get("label") or ""),
            "options": without_geometry(row["kind"], row["options"]),
        }
        for row in operations
    ]
    folder(create=True)
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "operations": kept}, handle, indent=2)
    except OSError as exc:
        raise CamError(tr("The template could not be kept: {error}", error=exc))
    log("template %s kept (%d operations)" % (name, len(kept)))
    return os.path.basename(path)[: -len(ENDING)]


def load(name):
    """The operations of a template: [{"kind", "label", "options"}]."""
    try:
        with open(_file(name), "r", encoding="utf-8") as handle:
            rows = json.load(handle)["operations"]
        found = [
            {
                "kind": row["kind"],
                "label": str(row.get("label") or ""),
                "options": core.op_options(row["kind"], row.get("options")),
            }
            for row in rows
            if row["kind"] in core.OPERATIONS
        ]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise CamError(tr("The template {name} could not be read ({error}).", name=name, error=exc))
    if not found:
        raise CamError(tr("The template {name} holds no operation.", name=name))
    return found


def rename(name, new):
    old, path = _file(name), _file(new)
    if old == path:
        return name
    if os.path.exists(path) and old.lower() != path.lower():
        raise CamError(
            tr("There is a template called {path} already.", path=os.path.basename(path)[:-5])
        )
    try:
        os.rename(old, path)
    except OSError as exc:
        raise CamError(tr("The template could not be renamed: {error}", error=exc))
    return os.path.basename(path)[: -len(ENDING)]


def delete(name):
    try:
        os.remove(_file(name))
    except OSError as exc:
        raise CamError(tr("The template could not be deleted: {error}", error=exc))


def describe(rows):
    """One line for each operation of a template, for people."""
    out = []
    for row in rows:
        tool = row["options"].get("tool")
        line = row["label"] or core.op_title(row["kind"])
        out.append(
            tfmt(
                "{operation}: {tool}",
                operation=line,
                tool=core.tool_title(tool) if tool else tr("no tool"),
            )
        )
    return out


def of_operations(ops):
    """What save() keeps of a design's operations, in their order."""
    from . import manufacture as cam

    out = []
    for op in ops:
        data = cam.op_data(op)
        out.append({"kind": data["kind"], "label": op.Label, "options": data["options"]})
    return out


def use(name, setup):
    """The template's operations at the end of `setup`, without geometry. Returns them."""
    from . import manufacture as cam

    rows = load(name)
    for row in rows:
        ok, why = cam.available(row["kind"])
        if not ok:
            raise CamError(
                tr(
                    "{operation} is not available. {reason}",
                    operation=core.op_title(row["kind"]),
                    reason=why,
                )
            )
    made = [cam.add_operation(setup, row["kind"], [], row["options"]) for row in rows]
    log("template %s: %d operations in %s" % (name, len(made), setup.Label))
    return made
