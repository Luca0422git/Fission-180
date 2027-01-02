# SPDX-License-Identifier: LGPL-2.1-or-later
"""Designs that are not found any more, and finding them again. No Qt (find_design_ui.py is the
window).

A design keeps the designs it inserts (design_insert) or derives from (derive) by the place of their
file. A file moved or renamed outside Fission 180 (the file manager, a sync app, a folder copied to
another computer) is then missing: the part keeps its last shape, and nothing led back to the
file. Fusion has no such case (its cloud moves files itself); Inventor asks for each missing file
where it is now, and that is what this does:

  missing(doc)       what is missing, one entry a file;
  candidates(entry)  where it may be now: designs of the same name in the places searched, the
                     one with exactly the bytes it had last (`same`) first; renamed files are
                     found by their bytes;
  connect(doc, entry, path)   every component and Derive of this design that used the missing
                     file uses `path` from now on: one undo step.
"""

import os

from . import derive_core, design_insert, log, versions
from .i18n import tr

LOOK_FOR_BYTES = 200e6  # bytes read at most to find a design that was renamed


def missing(doc):
    """[{"path", "name", "links": [component], "derives": [step], "digest": sha1 or ""}]: the
    designs `doc` uses whose file is not there."""
    from . import derive

    found = {}

    def entry(path):
        key = os.path.normcase(os.path.normpath(path))
        return found.setdefault(
            key,
            {
                "path": os.path.normpath(path),
                "name": versions.design_name(path),
                "links": [],
                "derives": [],
                "digest": "",
            },
        )

    for comp in design_insert.linked_components(doc):
        path = design_insert.source_path(comp)
        if path and not os.path.isfile(path):
            one = entry(path)
            one["links"].append(comp.Name)
            one["digest"] = getattr(comp, design_insert.LINKED_STAMP, "") or one["digest"]
    for master in derive.masters(doc):
        if getattr(master, "LinkBroken", False) or derive.source_path(master) is not None:
            continue
        path = derive_core.expected_source(
            doc.FileName, getattr(master, "SourceRelative", ""), getattr(master, "SourceFile", "")
        )
        if path:
            one = entry(path)
            one["derives"].append(master.Name)
            one["digest"] = derive_core.parse_stamp(master.SourceStamp)[2] or one["digest"]
    return sorted(found.values(), key=lambda e: e["name"].lower())


def candidates(entry, folders, own=""):
    """[(path, same)] under `folders`: the designs that have the missing one's name, and, when none
    has its very bytes, any design that does (it was renamed). `same`: the bytes it had when it
    was last used here. Those first, then the nearest to where it was. `own`: the design that
    looks (never its own source)."""
    named, others = [], []
    wanted = os.path.basename(entry["path"]).lower()
    for path in versions.designs_of(folders):
        if own and versions.same_path(path, own):
            continue
        (named if os.path.basename(path).lower() == wanted else others).append(path)
    digest = entry["digest"]
    found = [(path, bool(digest) and _digest(path) == digest) for path in named]
    if digest and not any(same for _path, same in found):
        left = LOOK_FOR_BYTES
        for path in others:
            left -= _size(path)
            if left < 0:
                break
            if _digest(path) == digest:
                found.append((path, True))
    where = os.path.dirname(entry["path"])
    return sorted(found, key=lambda one: (not one[1], _steps(where, one[0]), one[0].lower()))


def _size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def _digest(path):
    try:
        return versions.file_sha1(path)
    except OSError:
        return ""


def _steps(folder, path):
    try:
        return os.path.relpath(os.path.dirname(path), folder).count(os.sep)
    except ValueError:  # (another drive)
        return 99


def folders(doc):
    """Where to look: the places of this computer in the window; beside the design without it."""
    if design_insert.App.GuiUp:
        from . import versions_ui

        return versions_ui.users_searched(doc.FileName or "")
    return [os.path.dirname(doc.FileName)] if doc.FileName else []


def connect(doc, entry, path, undo=True):
    """The components and Derives of `entry` (missing) use the design file `path`. One undo step
    "Find Design" (not `undo`: inside the caller's). Raises ValueError with the reason; the design is then as it was."""
    from . import derive, transactions

    path = os.path.abspath(path)
    if not versions.is_design(path) or not os.path.isfile(path):
        raise ValueError(tr("{file} is no design file.", file=os.path.basename(path)))
    if doc.FileName and versions.same_path(path, doc.FileName):
        raise ValueError(tr("A design cannot use itself."))
    comps = [doc.getObject(name) for name in entry["links"]]
    masters = [doc.getObject(name) for name in entry["derives"]]
    active = design_insert.App.ActiveDocument
    active = active.Name if active is not None else None

    same = bool(entry["digest"]) and _digest(path) == entry["digest"]

    def work():
        for comp in comps:
            _connect_copies(doc, comp, path)
        for master in masters:
            data = derive.read_source(path)
            if not any(key in data["items"] for key in master.Items):
                raise ValueError(
                    tr("{design} has nothing that {body} took: it is another design.", design=versions.design_name(path), body=master.Label)
                )
            master.SourceFile = path
            derive.set_relative(master)
            if not same:  # (the very file it had: nothing to take again, an older version stays)
                derive.update(master, data)
            derive.set_warning(master, "")
        doc.recompute()
        for comp in comps:
            design_insert.mark_up_to_date(comp)

    try:
        if undo:
            transactions.step(doc, tr("Find Design"), work)
        else:
            work()
    finally:
        design_insert.keep_active(active)
    log("%s: %s is %s now" % (doc.Label, entry["path"], path))


def _connect_copies(doc, comp, path):
    """The linked component `comp` repeats the bodies of the design `path`."""
    relative = versions.relative_path(doc.FileName, path) if doc.FileName else None
    setattr(comp, design_insert.LINKED_FILE, relative or path)
    if design_insert.configuration_of(comp) is None:  # (a configured one goes by its row's number)
        other = design_insert.open_source(path)
        features = design_insert.copy_features(comp)
        known = [design_insert.connect_copy(doc, comp, feature, other) for feature in features]
        if features and not any(known):
            raise ValueError(
                tr("{design} has none of the bodies of {component}: it is another design.", design=versions.design_name(path), component=comp.Label)
            )
    design_insert.get_latest(comp, undo=False)
