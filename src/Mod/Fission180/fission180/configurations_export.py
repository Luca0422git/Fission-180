# SPDX-License-Identifier: LGPL-2.1-or-later
"""Export of chosen configurations, or all of them, each to a file of its own (gap G-66). No Qt.

Fusion's Export takes the active configuration ("switch to Active Configuration, then pick
STL"); no built-in way to export all of them at once was found, only add-ins and wishes in
Autodesk's forum. FILE > Export does the active one here too. This writes any of them, from a
hidden copy of the design: the design itself does not change and stays on its configuration.
"""

import os
import time

from . import configurations as conf
from . import configurations_core as core
from . import export, log

TELL_EVERY = 2.0  # seconds: opening the hidden copy again takes a part of one
FORMATS = [label for label, _ending, _kind in export.FORMATS]


def plan(doc, row_ids, folder, fmt):
    """[(row id, name, path)] of the files export() writes: "<design>-<configuration>.step"."""
    table = conf.need(doc)
    base = os.path.splitext(os.path.basename(doc.FileName or ""))[0] or doc.Label
    names = [core.row(table, row_id)["name"] for row_id in row_ids]
    paths = export.body_file_names(names, folder, export.safe_name(base), export.extension_of(fmt))
    return list(zip(row_ids, names, paths))


def replaced(doc, row_ids, folder, fmt):
    """The files of `plan` that are there already."""
    return [path for _id, _name, path in plan(doc, row_ids, folder, fmt) if os.path.exists(path)]


def export_configurations(
    doc,
    row_ids,
    folder,
    fmt="STEP",
    level=export.DEFAULT_REFINEMENT,
    surface=None,
    normal=None,
    unit="Millimeter",
    progress=None,
):
    """Write each configuration of `row_ids` to `folder`. Returns {"files": [path],
    "failed": [(name, reason)]}: one that cannot be made does not stop the others.
    `progress(done, count, name)`, asked every TELL_EVERY seconds, may return False to stop."""
    if not row_ids:
        raise conf.Error("Tick at least one configuration to export.")
    if not folder:
        raise conf.Error("Choose a folder.")
    todo = plan(doc, row_ids, folder, fmt)
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as exc:
        raise conf.Error("The folder %s cannot be used: %s" % (folder, exc.strerror or exc))
    files, failed = [], []
    variants, told = None, None
    try:
        for i, (row_id, name, path) in enumerate(todo):
            if progress is not None and (told is None or time.monotonic() - told > TELL_EVERY):
                # (the window draws and takes clicks now: without the hidden copy, which came up
                # as a tab of its own and in the timeline)
                variants = _closed(variants)
                if progress(i, len(todo), name) is False:
                    break
                told = time.monotonic()
            try:
                if variants is None:
                    variants = conf.Variants(doc=doc)
                    variants.__enter__()
                variants.use(row_id)
                files += _write(variants.doc, path, fmt, level, surface, normal, unit)
            except Exception as exc:
                failed.append((name, str(exc) or exc.__class__.__name__))
    finally:
        _closed(variants)
    log("configurations: %d exported to %s, %d not" % (len(files), folder, len(failed)))
    return {"files": files, "failed": failed}


def _closed(variants):
    if variants is not None:
        variants.__exit__(None, None, None)
    return None


def _write(doc, path, fmt, level, surface, normal, unit):
    off = conf.hidden_by_table(doc)
    found = [b for b in export.exportable_bodies(doc) if b.Name not in off]
    if not found:
        raise conf.Error("nothing is shown in it.")
    if export.format_entry(fmt)[2] == "step":
        return [export.export_step(found, path)]
    written = export.export_mesh_files(doc, found, fmt, path, level, surface, normal, unit)
    return [file_path for file_path, _triangles in written]
