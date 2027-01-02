# SPDX-License-Identifier: LGPL-2.1-or-later
"""Insert into Current Design (Fusion's Insert > Insert into Current Design, the Data
Panel's right-click): another saved design comes in as one component named after it,
linked to its file, and Break Link makes it independent. No Qt. Spec and sources:
docs/fission180/parity/insert-export.md ("Part 2") and parity/versions.md.

Fusion (help "Insert designs"): "The design is inserted as an external component ... An
Insert feature displays in the Timeline. The external component instance is associatively
linked to the source design"; then the Initial Position dialog places it. Autodesk blog:
right-click > Break Link: "Your component now becomes a stand-alone part, and you're free
to edit its features within your current file".

How it is built on FreeCAD: the component is an App::Part (Fission180Type Component, the
file's name in `Fission180LinkedFile`, relative to this design) holding, for every body of
the other design, a copy body whose first step is a `LinkedCopy` (Part::FeaturePython in
the component, hidden from the timeline) that copies the other design's body through an
App::PropertyXLink: FreeCAD stores the link by the file's path relative to this design and
opens the other design (hidden) with it, so a project folder moved as a whole keeps
working. The other design's own components come in as rows of the browser inside that
component (G-22, 2026-12-22), nested, named and placed as they are there: a row is an
App::Part with `Fission180LinkedOf`, the name of the component it shows, and it is no part
of its own (components.is_holder): the inserted design moves and is jointed as one. Get
Latest brings the rows in line too. (A component inserted before that date has no
`Fission180LinkedTree`: its bodies stay flat, so nothing tied to them is lost.) Break Link
copies the other design's components and bodies with every feature into the component in
place of the copies (design_paste.copy_between).

insert_copy (a design dragged from the Data Panel, Luca 2026-10-23: "make it a copy of the
file") does Insert and Break Link in one go, and keeps the other design's components: its
top-level components and bodies are copied with everything in them into one new component.
"""

import contextlib
import json
import os
import re
import shutil

import FreeCAD as App

from . import bodies, components, design_save, log, shape_box, shape_print, taken_over, warn
from .i18n import tjoin, tr, trn

LINKED_FILE = "Fission180LinkedFile"
LINKED_STAMP = "Fission180LinkedStamp"  # a digest of the other design's file when last taken
LINKED_TREE = "Fission180LinkedTree"  # on a linked component: it shows the design's components
LINKED_OF = "Fission180LinkedOf"  # on a component in it: the name of the one it shows
LINKED_ROWS = "Fission180LinkedRows"  # on a linked component: {the component there: [name, number] of its row}
COPY_TYPE = "LinkedCopy"
# a component that shows one configuration of a configured design (configurations.py): the id
# and the name of the row of that design's table. Its copies then hold that configuration's
# solids themselves (the design's own bodies are whatever configuration is active in it).
LINKED_CONFIGURATION = "Fission180LinkedConfiguration"
LINKED_CONFIGURATION_NAME = "Fission180LinkedConfigurationName"
CHOSEN = "ChosenConfiguration"  # on a copy: its solid was put there (_take_configuration)


class LinkedCopy:
    """The first step of a linked body: the solid of a body of another design. Saved as
    "fission180.design_insert.LinkedCopy": keep the name and properties."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        if "Source" not in obj.PropertiesList:
            obj.addProperty("App::PropertyXLink", "Source", "Linked", "The body it repeats")
        bodies.mark(obj, COPY_TYPE)
        bodies.hide_from_timeline(obj)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        if getattr(obj, CHOSEN, False):
            return  # one configuration of the other design: only Get Latest and a switch change it
        source = obj.Source
        if source is None or not bodies.alive(source):
            return  # the other design is not there: the copy keeps its last shape
        if source.Shape.isNull() or not source.Shape.Solids:
            return
        taken_over.put(obj, _shown_shape(obj, source), taken_over.origins(source))

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


# -- reading -----------------------------------------------------------------------------------
def is_copy_feature(obj):
    return bodies.kind(obj) == COPY_TYPE and isinstance(getattr(obj, "Proxy", None), LinkedCopy)


def is_linked(component):
    """True for a component inserted from another design and still linked to it."""
    return components.is_component(component) and bool(getattr(component, LINKED_FILE, ""))


def linked_components(doc):
    return [c for c in components.list_components(doc) if is_linked(c)]


def copy_features(component, aside=False):
    """The copy features of a linked component, those in the rows inside it too. aside: also those
    of bodies the configuration shown now has not (_put_aside)."""
    found = []
    for obj in list(getattr(component, "Group", [])):
        if is_copy_feature(obj):
            if aside or not getattr(obj, ASIDE, False):
                found.append(obj)
        elif is_linked_row(obj):
            found += copy_features(obj, aside)
    return found


ASIDE = "Fission180Aside"  # a copy kept empty for its joints: the configuration has not its body


def _put_aside(feature, body):
    """A body with joints that the configuration shown now has not: it stays, empty and unlisted,
    and its joints rest, so that a configuration that has it finds them as they were. False when
    it has no joints: it can go."""
    from . import instances, joints

    tied = joints.joints_of(body)
    if not tied:
        return False
    bodies.add_prop(feature, "App::PropertyBool", ASIDE, "Linked", "", True)
    setattr(feature, ASIDE, True)
    for joint in tied:
        if not joint.Suppressed:
            bodies.add_prop(joint, "App::PropertyBool", ASIDE, "Fission180", "", True)
            setattr(joint, ASIDE, True)
            joint.Suppressed = True
    instances._empty(feature, body)
    return True


def _take_back(feature, body):
    from . import instances, joints

    if not getattr(feature, ASIDE, False):
        return
    setattr(feature, ASIDE, False)
    instances._set_emptied(feature, False)
    for joint in joints.joints_of(body):
        if getattr(joint, ASIDE, False) and not any(
            getattr(f, ASIDE, False) and joint in joints.joints_of(copy_body(f))
            for f in joint.Document.findObjects("Part::FeaturePython")
            if is_copy_feature(f)
        ):
            setattr(joint, ASIDE, False)
            joint.Suppressed = False


def _drop_aside(component):
    """No longer linked: no configuration can bring these bodies back."""
    for feature in copy_features(component, aside=True):
        if getattr(feature, ASIDE, False):
            body = copy_body(feature)
            if body is not None:
                bodies.remove_body(body)
            component.Document.removeObject(feature.Name)


def is_linked_row(obj):
    """True for a component inside a linked one that shows a component of the other design."""
    return components.is_component(obj) and LINKED_OF in getattr(obj, "PropertiesList", [])


def shown_component(row):
    """The component of the other design a row shows; None when that design is not open whole
    (FreeCAD reads only the linked bodies of a design opened for its links)."""
    for feature in copy_features(row):
        source = feature.Source
        if source is not None and bodies.alive(source):
            return source.Document.getObject(getattr(row, LINKED_OF))
    return None


def linked_rows(component):
    """Every row inside a linked component (or a row), deepest first."""
    found = []
    for obj in list(getattr(component, "Group", [])):
        if is_linked_row(obj):
            found += linked_rows(obj)
            found.append(obj)
    return found


def _shown_shape(feature, source):
    """The solid a copy feature shows: in the coordinates of the other design's component
    when it is in the row of that component (which stands where the component stands), else
    in the other design's."""
    holder = components.container_of(feature)
    if holder is None or not is_linked_row(holder):
        return bodies.global_shape(source)
    return bodies.baked(source.Shape)


def copy_body(feature):
    for obj in feature.InList:
        if bodies.is_body(obj) and obj.BaseFeature is feature:
            return obj
    return None


def broken(doc):
    """Labels of the linked components whose design was not found."""
    found = []
    for comp in linked_components(doc):
        if any(f.Source is None for f in copy_features(comp)):
            found.append(comp.Label)
    return found


def source_bodies(other):
    """The bodies of another design that come in (those with a solid; not the ones a Combine
    of that design used up: they are not in it, as in Fusion)."""
    found = [o for o in other.Objects if o.TypeId == "PartDesign::Body"]
    gone = bodies.consumed(other)
    found = [b for b in found if bodies.has_solid(b) and b.Name not in gone]
    return sorted(found, key=lambda b: b.ID)


def design_name(path):
    return os.path.splitext(os.path.basename(path or ""))[0] or "Design"


# -- inserting ---------------------------------------------------------------------------------
def _used_files(path):
    """The design files the saved or open design `path` is built with (linked, derived)."""
    from . import versions

    found = []
    for name in App.listDocuments():
        document = App.getDocument(name)
        if document.FileName and versions.same_path(document.FileName, path):
            found += [source_path(c) for c in linked_components(document)]
    try:
        xml = versions.read_design_xml(path)
        found += list(versions.link_targets(xml, os.path.dirname(path)))
    except Exception:
        pass  # (not saved yet, or not readable: what is open says it)
    return [f for f in found if f]


def refuse_circle(doc, other):
    """Raise ValueError when `other` is this design, or is built with it: each would hold the
    other without an end (A in B in A: every Get Latest made the other one out of date)."""
    from . import versions

    if other is doc or (doc.FileName and versions.same_path(doc.FileName, other.FileName or "")):
        raise ValueError(tr("A design cannot be inserted into itself."))
    if not doc.FileName or not other.FileName:
        return
    seen, waiting = set(), [other.FileName]
    while waiting and len(seen) < 500:
        path = waiting.pop()
        key = versions.path_key(path)
        if key in seen:
            continue
        seen.add(key)
        if versions.same_path(path, doc.FileName):
            raise ValueError(
                tr(
                    "{design} is built with this design (it, or a design inserted in it, uses {this_design}), so it "
                    "cannot be inserted here.",
                    design=design_name(other.FileName),
                    this_design=design_name(doc.FileName),
                )
            )
        waiting += _used_files(path)


def insert_linked(doc, other, parent=None, label=None, configuration=None):
    """The design `other` (an open document, saved) as a linked component in `parent`
    (None: the root). `configuration`: the id of the row of its configuration table to show
    (a configured design without one: its active configuration), read from the saved file. No
    undo step of its own. Returns the component."""
    from . import configurations

    refuse_circle(doc, other)
    table = configurations.stored(other)
    if table is not None and configuration is None:
        configuration = table["active"]
    parts = None
    if configuration is not None:
        parts = configuration_parts(other.FileName, configuration)
        row_name = configuration_name(other, configuration)
        sources = [other.getObject(p["name"]) for p in parts]
        if any(s is None for s in sources):
            raise ValueError(
                tr(
                    "{design} is open with changes not saved: save it first (its saved configurations are inserted).",
                    design=design_name(other.FileName),
                )
            )
    else:
        sources = source_bodies(other)
    if not sources:
        raise ValueError(tr("{design} has no bodies to insert.", design=design_name(other.FileName)))
    name = label or design_name(other.FileName)
    if parts is not None and not label:
        name = _configured_label(name, row_name)
    taken = {c.Label for c in components.list_components(doc)}
    unique, n = name, 1
    while unique in taken:  # a second insert of the same design: "Wheel (2)"
        n += 1
        unique = "%s (%d)" % (name, n)
    comp = components.new_component(doc, unique, parent)
    bodies.add_prop(comp, "App::PropertyString", LINKED_FILE, "Fission180")
    setattr(comp, LINKED_FILE, _relative(doc, other.FileName))
    _set_stamp(comp, stamp(other.FileName))
    bodies.add_prop(comp, "App::PropertyBool", LINKED_TREE, "Fission180", "", False)
    setattr(comp, LINKED_TREE, True)
    from . import instances

    with instances.several(doc):  # (the joints and the marker once, not for each body)
        for source in sources:
            _add_copy(doc, comp, source)
    if parts is not None:
        _set_configuration(comp, configuration, row_name)
        _take_parts(comp, other, parts)
        _take_properties(comp, other, configuration)
    doc.recompute()
    log("inserted %s as a linked component (%d bodies)" % (name, len(sources)))
    return comp


# -- one configuration of a configured design --------------------------------------------------
def configuration_of(component):
    """(row id, name) of the configuration a linked component shows, or None."""
    row_id = getattr(component, LINKED_CONFIGURATION, "") if is_linked(component) else ""
    return (row_id, getattr(component, LINKED_CONFIGURATION_NAME, "")) if row_id else None


_PARTS = {}  # (design file, its digest, row id) -> its parts: the last few, for more inserts
PARTS_KEPT = 8


def configuration_parts(path, row_id):
    """The bodies of configuration `row_id` of the saved design `path` (configurations.Variants
    .parts). Raises ValueError with the reason."""
    from . import configurations

    key = (os.path.abspath(path), stamp(path), row_id)
    if key not in _PARTS:
        with configurations.Variants(path) as variants:
            found = variants.parts(row_id)
        if not found:
            raise ValueError(
                tr("That configuration of {design} has no bodies to insert.", design=design_name(path))
            )
        _PARTS[key] = found
        while len(_PARTS) > PARTS_KEPT and not _HELD:
            _PARTS.pop(next(iter(_PARTS)))
    return [dict(part, shape=part["shape"].copy()) for part in _PARTS[key]]


_HELD = []  # not empty: every configuration read stays in _PARTS (made_ready)


@contextlib.contextmanager
def made_ready(wanted):
    """The configurations `wanted` ([(component, row id)]) read from their designs before the
    block, which then opens no file: opening a design inside an undo step ends that step, and
    what came after could not be undone. Raises ValueError with the reason."""
    _HELD.append(1)
    try:
        for component, row_id in wanted:
            path = source_path(component)
            whole_source(path)
            configuration_parts(path, row_id)
        yield
    finally:
        _HELD.pop()


def configuration_name(other, row_id):
    from . import configurations, configurations_core

    table = configurations.stored(other)
    if table is None:
        raise ValueError(tr("{design} has no configurations any more.", design=design_name(other.FileName)))
    for item in table["rows"]:
        if item["id"] == row_id:
            return item["name"]
    raise configurations_core.ConfigurationError(
        tr(
            "{design} has no such configuration any more: right-click its component > Switch "
            "Configuration and pick another one.",
            design=design_name(other.FileName),
        )
    )


def _configured_label(design, row_name):
    return design if design == row_name else "%s - %s" % (design, row_name)


def _rename_along(component, design, old, name):
    """The name Fission 180 gave a component follows its configuration ("Bracket - Long:2"); one a
    person typed ("Bracket left") stays."""
    was = _configured_label(design, old)
    tail = component.Label[len(was) :]
    if old != name and component.Label.startswith(was) and re.match(r"(:?\d+| \(\d+\))?$", tail):
        component.Label = _configured_label(design, name) + tail


def _take_properties(comp, other, row_id):
    """The Part Number and Description its configuration has in the other design's table: the
    parts list of a drawing here shows them. Typed over here they stay as typed."""
    from . import configurations, instances

    for name, prop in (("part_number", instances.NUMBER_PROP), ("description", "Label2")):
        value = configurations.property_of(other, row_id, name)
        kept = "Fission180Configured_" + name  # what came from there last time
        bodies.add_prop(comp, "App::PropertyString", kept, "Fission180", "", True)
        if name == "part_number":
            bodies.add_prop(comp, "App::PropertyString", prop, "Fission180", "Part number", True)  # no-tr
        if getattr(comp, prop, "") in ("", getattr(comp, kept)) and getattr(comp, prop) != value:
            setattr(comp, prop, value)
        if getattr(comp, kept) != value:
            setattr(comp, kept, value)


def _set_configuration(comp, row_id, name):
    for prop, value in ((LINKED_CONFIGURATION, row_id), (LINKED_CONFIGURATION_NAME, name)):
        bodies.add_prop(comp, "App::PropertyString", prop, "Fission180", "", True)
        if getattr(comp, prop) != value:
            setattr(comp, prop, value)


def _take_parts(comp, other, parts):
    """The component's copies hold `parts`: a body the configuration has not goes (one with joints
    is put aside with them), one it has more comes in."""
    doc = comp.Document
    wanted = {p["name"]: p for p in parts}
    for feature in copy_features(comp):
        name = getattr(feature, "SourceName", "") or (feature.Source.Name if feature.Source else "")
        source = feature.Source
        moved = source is not None and bodies.alive(source) and not _in_its_row(comp, feature, source)
        if name not in wanted or moved:  # (moved: in another component of its design since)
            old = copy_body(feature)
            if old is not None:
                if not moved and _put_aside(feature, old):
                    continue
                bodies.remove_body(old)
            doc.removeObject(feature.Name)
    have = {}
    for feature in copy_features(comp, aside=True):
        name = getattr(feature, "SourceName", "") or feature.Source.Name
        have[name] = feature
    from . import appearance, material

    for part in parts:
        feature = have.get(part["name"])
        if feature is None:
            feature = _add_copy(doc, comp, other.getObject(part["name"])).BaseFeature
        bodies.add_prop(feature, "App::PropertyString", "SourceName", "Linked", "", True)
        bodies.add_prop(feature, "App::PropertyBool", CHOSEN, "Linked", "", True)
        feature.SourceName = part["name"]
        setattr(feature, CHOSEN, True)
        row = components.container_of(feature)
        shape = part["local"] if is_linked_row(row) else part["shape"]
        taken_over.put(feature, shape, part.get("made_by"))
        body = copy_body(feature)
        if body is None:
            continue
        _take_back(feature, body)
        if part["material"]:
            material.assign(body, part["material"])
        if appearance.PROP in body.PropertiesList or part["look"]:
            bodies.add_prop(body, "App::PropertyString", appearance.PROP, "Base", "", True)
            setattr(body, appearance.PROP, part["look"])
        for step in body.Group:
            step.touch()
    # the rows stand where that configuration has its components, not where the active one has
    _drop_empty_rows(comp)
    places = {there[0]: there[2] for part in parts for there in part["inside"]}
    for row in linked_rows(comp):
        place = places.get(getattr(row, LINKED_OF))
        if place is not None and not _same_place(row.Placement, place):
            row.Placement = App.Placement(place)


def switch_configuration(component, row_id):
    """Fusion's Switch Configuration: the linked component shows another configuration of its
    design. One undo step. Its place, its joints (on bodies both have) and its name stay, a name
    Fission 180 gave it follows. Raises ValueError with the reason."""
    if configuration_of(component) is None:
        raise ValueError(tr("{component} is not a configuration of another design.", component=component.Label))
    path = source_path(component)
    doc = component.Document
    other = whole_source(path)
    name = configuration_name(other, row_id)
    parts = configuration_parts(path, row_id)

    def change():
        design, old = design_name(path), configuration_of(component)[1]
        _set_configuration(component, row_id, name)
        _take_parts(component, other, parts)
        _take_properties(component, other, row_id)
        _rename_along(component, design, old, name)
        doc.recompute()
        _set_stamp(component, stamp(path))

    from . import timeline_ops

    # (quiet: a joint that rests names a vertex of a body that is empty now, _put_aside)
    with timeline_ops.joined(doc, tr("Switch Configuration")), timeline_ops.quiet():
        change()
    log("%s shows the configuration %s" % (component.Label, name))


def whole_source(path):
    """The other design as an open document with all its objects, not read again. Raises
    ValueError when its file is gone."""
    from . import versions

    if not path or not os.path.isfile(path):
        raise ValueError(
            tr("{design} is not found: put it back in the project folder first.", design=design_name(path))
        )

    active = App.ActiveDocument.Name if App.ActiveDocument is not None else None
    for name in App.listDocuments():
        doc = App.getDocument(name)
        if versions.same_path(doc.FileName, path) and not getattr(doc, "Partial", False):
            return doc
    try:
        return App.openDocument(path, True)
    finally:
        keep_active(active)


# -- the other design's file: up to date or not (Fusion: an out-of-date external component,
# Get Latest) -------------------------------------------------------------------------------
_STAMPS = {}  # design file -> ((mtime, size), digest): read again only when the file changes


def stamp(path):
    """A digest of a design file's bytes ("" when it is not there): what the linked component
    was last brought up to date with. (The browser asks on every refresh: a file is read
    again only when its date or size changed.)"""
    import hashlib

    try:
        st = os.stat(path)
        key = (st.st_mtime_ns, st.st_size)
        cached = _STAMPS.get(path)
        if cached is not None and cached[0] == key:
            return cached[1]
        with open(path, "rb") as handle:
            digest = hashlib.sha1(handle.read()).hexdigest()
        _STAMPS[path] = (key, digest)
        return digest
    except Exception:
        return ""


def _set_stamp(comp, value):
    bodies.add_prop(comp, "App::PropertyString", LINKED_STAMP, "Fission180", "", False)
    if getattr(comp, LINKED_STAMP, "") != value:
        setattr(comp, LINKED_STAMP, value)


def source_path(component):
    """The other design's file of a linked component (absolute), or ""."""
    from . import versions

    relative = getattr(component, LINKED_FILE, "") or ""
    doc = component.Document
    if not relative:
        return ""
    if not doc.FileName:
        return relative if os.path.isabs(relative) else ""
    try:
        path = versions.resolve_relative(doc.FileName, relative)
        if os.path.isfile(path):
            return path
    except Exception:
        path = ""
    # this design was saved in another folder (Save As): the copies know their design's file
    for feature in copy_features(component):
        try:
            found = feature.Source.Document.FileName
        except Exception:
            continue
        if found and os.path.isfile(found):
            return found
    return path


# folders looked through for a linked design that is not where it was, at most (a project on a
# network drive: each takes a moment)
SEARCH_FOLDERS = 2000


def find_moved(component):
    """The linked design's file when somebody moved it into another folder of the project: the
    one file of its name under the project folder (or this design's folder), its content the
    same as when it was last taken if there are several. "" when there is none, or no telling
    which."""
    from . import versions

    name = os.path.basename((getattr(component, LINKED_FILE, "") or "").replace("\\", "/"))
    here = component.Document.FileName
    if not name or not here:
        return ""
    roots = [os.path.dirname(os.path.abspath(here))]
    if App.GuiUp:
        try:
            from . import versions_ui

            project = versions_ui.project_folder()
            if project and (roots[0] + os.sep).startswith(os.path.abspath(project) + os.sep):
                roots = [os.path.abspath(project)]
        except Exception:
            pass
    found, looked = [], 0
    for root in roots:
        for folder, inside, files in os.walk(root):
            inside[:] = [  # (not the trash, nor the saved versions of a design)
                d
                for d in inside
                if d not in versions.HIDDEN_FOLDERS
                and not d.startswith(".")
                and not d.endswith(versions.VERSIONS_SUFFIX)
            ]
            looked += 1
            if looked > SEARCH_FOLDERS:
                log("%s: not looked for in every folder of %s" % (name, root))
                return ""
            if name in files:
                found.append(os.path.join(folder, name))
    found = [f for f in found if os.path.abspath(f) != os.path.abspath(here)]
    if len(found) > 1:
        wanted = getattr(component, LINKED_STAMP, "") or ""
        found = [f for f in found if wanted and stamp(f) == wanted]
    return found[0] if len(found) == 1 else ""


def follow_moved(component):
    """Link a component whose design file is not where it was to the place it was moved to
    (find_moved), with the others that take the same file. Returns the new path or ""."""
    path = source_path(component)
    if path and os.path.isfile(path):
        return ""
    found = find_moved(component)
    if not found:
        return ""
    doc = component.Document
    for comp in same_source(component):
        setattr(comp, LINKED_FILE, _relative(doc, found))
    log("%s: its design is in %s now" % (component.Label, os.path.dirname(found)))
    return found


def out_of_date(component):
    """True when the other design's file changed since the component was last brought up to
    date with it (Fusion marks such an external component and offers Get Latest)."""
    if not is_linked(component):
        return False
    stored = getattr(component, LINKED_STAMP, "") or ""
    if not stored:
        return False  # (inserted before Get Latest was built: nothing to compare with)
    path = source_path(component)
    now = stamp(path) if path else ""
    return bool(now) and now != stored


def open_source(path, latest=True):
    """The other design as an open document, read again from its file: a design open only
    for its links (hidden, or partly) or open and unchanged is reloaded; one open with
    changes not saved is refused (`latest`: with a word that Get Latest takes the saved design)."""
    from . import versions

    for name in App.listDocuments():
        doc = App.getDocument(name)
        if not versions.same_path(doc.FileName, path):
            continue
        if App.GuiUp:
            try:
                import FreeCADGui as Gui

                gdoc = Gui.getDocument(name)
                if gdoc is not None and gdoc.Modified:
                    raise ValueError(
                        tr(
                            "{design} is open with changes not saved: save it first (Get Latest takes the saved design).",
                            design=design_name(path),
                        )
                        if latest
                        else tr(
                            "{design} is open with changes not saved: save it first.", design=design_name(path)
                        )
                    )
            except ValueError:
                raise
            except Exception:
                pass
        _read_again(doc)  # (the XLinks of the copies find its bodies again)
        if name in App.listDocuments():
            return doc
        break
    return App.openDocument(path, True)


def _read_again(doc):
    """The open design `doc` as its file has it. One open only for its links stays out of
    sight: FreeCAD gave it a window, and so a tab the person never opened."""
    windows = _windows()
    seen = App.GuiUp and _has_window(doc.Name)
    doc.restore()
    if not App.GuiUp or seen:
        return
    try:
        for window in _windows() - windows:
            window.close()
    except Exception as exc:
        warn("the window of %s could not be closed: %s" % (doc.Label, exc))


def _windows():
    """The windows (tabs) in the main window."""
    if not App.GuiUp:
        return set()
    import FreeCADGui as Gui

    from .compat import QtWidgets

    area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    return set(area.subWindowList()) if area is not None else set()


def _has_window(name):
    import FreeCADGui as Gui

    try:
        return bool(Gui.getDocument(name).mdiViewsOfType("Gui::View3DInventor"))
    except Exception:
        return False


def same_source(component):
    """The linked components of `component`'s design that take the same design file (Fusion:
    the occurrences of one external component), `component` first."""
    from . import versions

    path = source_path(component)
    found = [component]
    for other in linked_components(component.Document):
        if other is component:
            continue
        try:
            if path and versions.same_path(source_path(other), path):
                found.append(other)
        except Exception:
            continue
    return found


def mark_up_to_date(component):
    """Remember the other design's file as it is now (its copies have just followed it)."""
    path = source_path(component)
    if path and os.path.isfile(path):
        _set_stamp(component, stamp(path))


def keep_active(name):
    """Make the document `name` the active one again (in the window too) if it is not."""
    if not name or name not in App.listDocuments():
        return
    try:
        if App.ActiveDocument is None or App.ActiveDocument.Name != name:
            App.setActiveDocument(name)
        if App.GuiUp:
            import FreeCADGui as Gui

            if Gui.ActiveDocument is None or Gui.ActiveDocument.Document.Name != name:
                Gui.setActiveDocument(name)
    except Exception as exc:
        warn("could not make %s the active design again: %s" % (name, exc))


def sync_bodies(component, other):
    """A linked component holds the bodies its design has now: one made there since comes in,
    one that is gone (deleted, used up by a Combine) goes, its joints with it. A body the
    person deleted here stays deleted. Returns True when a body came or went."""
    doc = component.Document
    changed = _sync_rows(component)
    features = copy_features(component)
    now = source_bodies(other)
    if not now:
        return changed  # (an empty design: the component keeps what it shows)
    names = {b.Name for b in now}
    for feature in features:
        source = feature.Source
        if source is not None and bodies.alive(source) and source.Name in names:
            if _in_its_row(component, feature, source):
                continue
        old = copy_body(feature)
        label = old.Label if old is not None else feature.Label
        if old is not None:
            bodies.remove_body(old)
        doc.removeObject(feature.Name)
        log("%s: %s is no longer in %s" % (component.Label, label, design_name(other.FileName)))
        changed = True
    have = {f.Source.Name for f in copy_features(component)}
    from . import instances

    with instances.several(doc):
        for source in now:
            if source.Name not in have:
                _add_copy(doc, component, source)
                log("%s: %s came in" % (component.Label, source.Label))
                changed = True
    return _drop_empty_rows(component) or changed


def _drop_empty_rows(component):
    """Rows with nothing left in them go. True when one went."""
    gone = False
    for row in linked_rows(component):  # deepest first
        if not list(row.Group):
            component.Document.removeObject(row.Name)
            gone = True
    return gone


# -- the other design's components, as rows ------------------------------------------------------
def _chain(source):
    """The components of the other design a body is in, the outermost first."""
    found = []
    current = components.container_of(source)
    while current is not None and len(found) < 50:
        found.append(current)
        current = components.container_of(current)
    return list(reversed(found))


def _row_for(comp, source):
    """The component the copy of `source` goes into: the linked component itself for a body at
    the top of its design, else the row of its component, made (with the ones around it)
    when missing."""
    if not getattr(comp, LINKED_TREE, False):
        return comp
    holder = comp
    for there in _chain(source):
        found = None
        for obj in holder.Group:
            if is_linked_row(obj) and getattr(obj, LINKED_OF) == there.Name:
                found = obj
                break
        if found is None:
            found = components.new_component(comp.Document, there.Label, holder)
            bodies.add_prop(found, "App::PropertyString", LINKED_OF, "Fission180", "", False)
            setattr(found, LINKED_OF, there.Name)
            bodies.hide_from_timeline(found)
            found.Placement = App.Placement(there.Placement)
            _came_back(comp, found, [c.Name for c in _chain(there)] + [there.Name])
        holder = found
    return holder


def _came_back(comp, row, chain):
    """A new row for a component of the other design. One that was here before (another
    configuration, a version without it) may come back under another name: its animation is
    kept by name, so it goes over to this one."""
    from . import animation

    bodies.add_prop(comp, "App::PropertyString", LINKED_ROWS, "Fission180", "", True)
    try:
        known = json.loads(getattr(comp, LINKED_ROWS) or "{}")
    except ValueError:
        known = {}
    key, doc = "/".join(chain), comp.Document
    if key in known:
        old, number = known[key]
        if doc.getObject(old) is None or doc.getObject(old).ID != number:
            animation.component_renamed(doc, old, row.Name, number)
    known[key] = [row.Name, row.ID]
    setattr(comp, LINKED_ROWS, json.dumps(known, sort_keys=True))


def _in_its_row(comp, feature, source):
    """False when the body went into another component of its design since."""
    if not getattr(comp, LINKED_TREE, False):
        return True
    rows, current = [], components.container_of(feature)
    while current is not None and is_linked_row(current):
        rows.append(getattr(current, LINKED_OF))
        current = components.container_of(current)
    return list(reversed(rows)) == [c.Name for c in _chain(source)]


def _grow_tree(comp, other):
    """A component inserted before 2026-12-22 holds its design's bodies flat: they go into rows
    like that design's components, the same objects, where they stand, with everything tied to
    them (joints, grounds, sketches on their faces). True when it grew rows."""
    if getattr(comp, LINKED_TREE, False):
        return False
    from . import handover

    doc = comp.Document
    moving = []
    for feature in copy_features(comp):
        source, body = feature.Source, copy_body(feature)
        if body is None or source is None or not bodies.alive(source):
            _relink(doc, comp, feature)
            source = feature.Source
        if body is not None and source is not None and components.container_of(source) is not None:
            moving.append((feature, body, source))
    bodies.add_prop(comp, "App::PropertyBool", LINKED_TREE, "Fission180", "", False)
    setattr(comp, LINKED_TREE, True)
    if not moving:
        return False
    mapping = {body.Name: body for _f, body, _s in moving}
    ties = handover.plan_ties(doc, mapping, {comp.Name})
    stood = {body.Name: body.getGlobalPlacement() for _f, body, _s in moving}
    for feature, body, source in moving:
        row = _row_for(comp, source)
        comp.removeObject(body)
        comp.removeObject(feature)
        row.addObject(feature)
        row.addObject(body)
        for step in [feature] + [o for o in body.Group if o.TypeId == "PartDesign::FeatureBase"]:
            step.recompute()
        body.recompute()
    for obj in doc.Objects:  # what copied a face of one of them: its zero is elsewhere now
        if not components.is_reference(obj):
            continue
        source, _subs = components.reference_source(obj)
        body = bodies.body_of(source) if source is not None else None
        if body is not None and body.Name in stood:
            frame = getattr(obj, components.REF_FRAME)
            back = stood[body.Name].inverse().multiply(body.getGlobalPlacement())
            setattr(obj, components.REF_FRAME, frame.multiply(back))
    handover.retie(doc, ties, mapping)
    log("%s shows the components of %s now" % (comp.Label, design_name(other.FileName)))
    return True


def _sync_rows(comp):
    """The rows named and placed like the components they show. A design FreeCAD read in part
    (only the bodies linked) has no components: the rows stay as they are. True when one
    changed."""
    if configuration_of(comp) is not None:
        return False  # (_take_parts places them: the other design may be another configuration)
    changed = False
    done = set()
    for feature in copy_features(comp):
        source = feature.Source
        if source is None or not bodies.alive(source):
            continue
        row, there = components.container_of(feature), components.container_of(source)
        while row is not None and there is not None and is_linked_row(row):
            if getattr(row, LINKED_OF) != there.Name or row.Name in done:
                break
            done.add(row.Name)
            if not _same_place(row.Placement, there.Placement):
                row.Placement = App.Placement(there.Placement)
                changed = True
            if row.Label != there.Label:
                before = row.Label  # (without the window FreeCAD numbers a name in use)
                row.Label = there.Label
                changed = changed or row.Label != before
            row, there = components.container_of(row), components.container_of(there)
    return changed


def _same_place(a, b):
    from . import joints

    return joints.same_place(a, b)


def get_latest(component, undo=True):
    """Fusion's Get Latest: bring a linked component up to date with the other design's saved
    file (read again from the file: changed by another program or another Fission 180), with
    the other components of this design that take the same file. Their copies are worked out
    again, and bodies made or deleted there come and go here (sync_bodies). One undo step, unless
    not `undo` (a design just opened). Returns True when `component`'s bodies changed. Raises ValueError with the reason
    when the design is not found or open with unsaved changes."""
    if not is_linked(component):
        raise ValueError(tr("{component} is not linked to another design.", component=component.Label))
    if in_place(component):
        raise ValueError(
            tr("{component} is being edited in place: Finish Edit In Place first.", component=component.Label)
        )
    path = source_path(component)
    if not path or not os.path.isfile(path):
        # (linked to its new place in the undo step below)
        path = find_moved(component) or _found_path(component)
    doc = component.Document
    before = [_volume(copy_body(f)) for f in copy_features(component)]
    active = App.ActiveDocument.Name if App.ActiveDocument is not None else None
    try:
        other = open_source(path)
    finally:
        keep_active(active)  # (reading the other design again makes it the active one)
    taking = [c for c in same_source(component) if not in_place(c)]

    lost = []

    def follow():
        follow_moved(component)
        for comp in taking:
            _grow_tree(comp, other)
            chosen = configuration_of(comp)
            if chosen is not None:
                try:
                    name = configuration_name(other, chosen[0])
                    _take_parts(comp, other, configuration_parts(path, chosen[0]))
                    _set_configuration(comp, chosen[0], name)
                    _rename_along(comp, design_name(path), chosen[1], name)
                    _take_properties(comp, other, chosen[0])
                except ValueError as exc:  # (its row was deleted there: it stays as it was)
                    lost.append((comp, exc))
                continue
            for feature in copy_features(comp):
                if feature.Source is None or not bodies.alive(feature.Source):
                    _relink(doc, comp, feature)
                if feature.Source is not None and copy_body(feature) is not None:
                    _same_material(feature.Source, copy_body(feature))
                feature.touch()
            sync_bodies(comp, other)
        doc.recompute()
        for comp in taking:
            if comp not in [c for c, _why in lost]:
                _set_stamp(comp, stamp(path))
        if lost and lost[0][0] is component:
            raise lost[0][1]

    if undo:
        from . import transactions

        transactions.step(doc, tr("Get Latest"), follow)
    else:
        follow()
    after = [_volume(copy_body(f)) for f in copy_features(component)]
    changed = any(abs(a - b) > 1e-6 for a, b in zip(before, after)) or len(before) != len(after)
    log(
        "%s brought up to date with %s%s"
        % (component.Label, design_name(path), "" if changed else " (no change)")
    )
    return changed


def _found_path(component):
    """The other design's file, or ValueError with the reason when it is not there."""
    path = source_path(component)
    if not path or not os.path.isfile(path):
        raise ValueError(
            tr(
                "{design} is not found ({file}): put it back in the project folder, or Break Link (the part "
                "stays as it is, without its features).",
                design=design_name(getattr(component, LINKED_FILE, "")),
                file=getattr(component, LINKED_FILE, ""),
            )
        )
    return path


def _volume(body):
    try:
        return float(body.Shape.Volume)
    except Exception:
        return 0.0


def on_opened(doc, moved=None):
    """A design just opened: its linked components whose other design changed since are
    brought up to date (Fusion offers Get Latest; Fission 180 takes it at once and says so).
    Returns the labels of those that changed; the ones whose design was found in another
    folder go into `moved` as well."""
    updated = []
    for comp in linked_components(doc):
        try:
            if not getattr(comp, LINKED_STAMP, ""):
                path = source_path(comp)
                if path and os.path.isfile(path):
                    _set_stamp(comp, stamp(path))  # from now on its changes are told
                continue
            if in_place(comp):
                continue
            path = source_path(comp)
            if not (path and os.path.isfile(path)):
                if find_moved(comp):
                    if moved is not None:
                        moved += [c.Label for c in same_source(comp) if c.Label not in moved]
                    get_latest(comp, undo=False)
                    updated += [c.Label for c in same_source(comp) if c.Label not in updated]
                continue
            if out_of_date(comp):
                get_latest(comp, undo=False)  # (and the others that take the same file)
                updated += [c.Label for c in same_source(comp) if c.Label not in updated]
        except ValueError as exc:
            warn("linked %s: %s" % (comp.Label, exc))
        except Exception as exc:
            warn("linked %s: %s" % (comp.Label, exc))
    return updated


# -- not edited in place (Fusion: open the design, or Break Link) -----------------------------
def linked_around(obj):
    """The linked component `obj` (a component, a body, a step) is in, or None."""
    try:
        current = (
            obj
            if components.is_component(obj)
            else components.container_of(bodies.body_of(obj) or obj)
        )
        while current is not None:
            if is_linked(current):
                return current
            current = components.container_of(current)
    except Exception:
        return None
    return None


def locked_reason(obj):
    """Why `obj` cannot be changed in place ("" when it can): it is in a component linked to
    another design (Fusion: "you can't edit it in place": Edit In Place, open that design, or
    Break Link). While the component is edited in place its bodies can be changed (not the
    hidden copies the design shows otherwise)."""
    comp = linked_around(obj)
    if comp is None:
        return ""
    if in_place(comp):
        body = obj if bodies.is_body(obj) else bodies.body_of(obj)
        if body is None or not is_copy_body(body):
            return ""
    return tr(
        "{component} is linked to the design {file}: right-click {component} > Edit In Place (or open that design) "
        "to change it, or Break Link to make it part of this design.",
        component=comp.Label,
        file=getattr(comp, LINKED_FILE, ""),
    )


# -- Edit In Place (Fusion: the external component's own steps, changed inside this design;
# saving writes them to its design) ---------------------------------------------------------
# On the component while it is edited in place, as JSON (design_sync.py): "names" {what was
# copied in: what it is in the other design}, "base" what each of them said then, "stamp" the
# other design's file then (or as last written from here).
IN_PLACE = "Fission180InPlace"
_WRITTEN = {}  # (design, component, file) -> its stamp as last written from here


def in_place(component):
    try:
        return is_linked(component) and bool(getattr(component, IN_PLACE, ""))
    except Exception:
        return False


def edited_around(obj):
    """The component edited in place that `obj` is in (not `obj` itself), or None."""
    try:
        around = components.container_of(obj)
        while around is not None:
            if in_place(around):
                return around
            around = components.container_of(around)
    except Exception:
        pass
    return None


def busy_reason(component):
    """Why nothing can be made from `component` as a whole now ("" when it can): it, or a
    component in it, is edited in place, so what it holds is about to change."""
    for comp in in_place_components(component.Document):
        if comp is component or components.is_inside(comp, component):
            return tr("{component} is edited in place: Finish Edit In Place first.", component=comp.Label)
    return ""


def in_place_components(doc):
    return [c for c in linked_components(doc) if in_place(c)]


def is_copy_body(body):
    """A linked component's body that repeats a body of the other design."""
    try:
        return is_copy_feature(body.BaseFeature)
    except Exception:
        return False


def locked_body_names(doc):
    """Names of the bodies of `doc` no step may change: those of components linked to another
    design (the copies of one edited in place too)."""
    names = set()
    try:
        for comp in linked_components(doc):
            for body in components.bodies_in(doc, comp, recursive=True):
                if not in_place(comp) or is_copy_body(body):
                    names.add(body.Name)
    except Exception:
        pass
    return names


def in_place_bodies(component):
    """The bodies being edited in place: every body in the component but its copies."""
    found = components.bodies_in(component.Document, component, recursive=True)
    return [b for b in found if not is_copy_body(b) and not bodies.is_bare(b)]


def _state(component):
    try:
        found = json.loads(getattr(component, IN_PLACE, "") or "{}")
    except Exception:
        found = {}
    return found.get("names", {}), found.get("base", {}), found.get("stamp", "")


def _keep_state(component, other, names, path):
    from . import design_sync

    base = design_sync.snapshot(component.Document, other, names)
    base[""] = design_sync.labels(component.Document, other, names)
    text = json.dumps({"names": names, "base": base, "stamp": stamp(path)}, sort_keys=True)
    bodies.add_prop(component, "App::PropertyString", IN_PLACE, "Fission180", "", False)
    setattr(component, IN_PLACE, text)


def parameters_in(component, create=False):
    """The parameters of the design edited in place in `component` (None: it has none)."""
    from . import parameters

    doc = component.Document
    names, _base, _stamp = _state(component)
    for name, source in names.items():
        if source == parameters.core.CONTAINER and doc.getObject(name) is not None:
            return doc.getObject(name)
    for obj in component.Group:
        if obj.TypeId == "App::VarSet" and obj.Name.startswith(parameters.core.CONTAINER):
            return obj
    if not create:
        return None
    with _own_parameters(doc):
        made = doc.addObject("App::VarSet", parameters.core.CONTAINER)
    made.Label = "Parameters"
    component.addObject(made)
    return made


@contextlib.contextmanager
def _own_parameters(doc):
    """What is made meanwhile does not get the name `Parameters`: that is the object of the
    design's own parameters (parameters.container), and this one has none yet."""
    from . import parameters

    held = None
    if doc.getObject(parameters.core.CONTAINER) is None:
        held = doc.addObject("App::VarSet", parameters.core.CONTAINER)
    try:
        yield
    finally:
        if held is not None:
            doc.removeObject(held.Name)


def _full_source(path):
    """The other design, open as a whole and as its file has it (open_source: refused while it
    is open with changes not saved, or they would be saved with ours)."""
    active = App.ActiveDocument.Name if App.ActiveDocument is not None else None
    try:
        other = open_source(path, latest=False)
        if getattr(other, "Partial", False):
            other = App.openDocument(path, True)  # (FreeCAD opened only what the links need)
        return other
    finally:
        keep_active(active)


def why_not_in_place(path):
    """Why the design at `path` cannot be edited from here ("" when it can): said before
    anything is changed, not when the changes are to be saved."""
    if not os.access(path, os.W_OK) or not os.access(os.path.dirname(path), os.W_OK):
        return tr("{file} is read-only, so changes could not be saved to it.", file=os.path.basename(path))
    return ""


def _show(obj, shown):
    try:
        if obj.Visibility != shown:
            obj.Visibility = shown
    except Exception:
        pass


def start_in_place(component):
    """Edit In Place: everything the other design is made of (its bodies and components with all
    their steps, its sketches and parameters) is copied into the component to be changed here
    (its timeline shows it; the rest of this design stays as it is, for reference); the copies
    the design shows otherwise are hidden meanwhile. An out-of-date component is brought up to
    date first. No undo step of its own. Returns the bodies to edit; ValueError with the reason
    when it cannot."""
    from . import design_sync

    if not is_linked(component):
        raise ValueError(tr("{component} is not linked to another design.", component=component.Label))
    if in_place(component):
        return in_place_bodies(component)
    path = _found_path(component)
    why = why_not_in_place(path)
    if why:
        raise ValueError(why)
    if out_of_date(component):
        get_latest(component, undo=False)
    other = _full_source(path)
    doc = component.Document
    for feature in copy_features(component):
        source = feature.Source
        if source is None or not bodies.alive(source) or source.Document is not other:
            if not _relink(doc, component, feature):
                raise ValueError(
                    tr(
                        "{body} of {design} is not found: Get Latest first.",
                        body=getattr(feature, "SourceLabel", tr("A body")),
                        design=design_name(path),
                    )
                )
    with _own_parameters(doc):
        names = design_sync.copy_in(other, component)
    for feature in copy_features(component):
        old = copy_body(feature)
        if old is not None:
            _show(old, False)
    doc.recompute()
    _look_like(other, doc, names)
    _keep_state(component, other, names, path)
    made = in_place_bodies(component)
    log("%s is edited in place (%d bodies of %s)" % (component.Label, len(made), path))
    return made


def _look_like(one, other, names):
    """The bodies' appearances, from the design `one` to `other` (names: {there: here})."""
    from . import appearance

    for there, here in names.items():
        source, made = one.getObject(here), other.getObject(there)
        if source is not None and made is not None and bodies.is_body(made):
            try:
                appearance.copy_body_appearance(source, made)
            except Exception:
                pass


def in_place_changed(component):
    """True when something edited in place is not as the other design's file has it."""
    from . import design_sync

    names, base, _then = _state(component)
    if design_sync.changed(component, names, base):
        return True
    # (Undo here after a Finish: what is here is what the file had before it)
    return _WRITTEN.get(_written_key(component)) == _file_stamp(component) != _then


def _file_stamp(component):
    path = source_path(component)
    return stamp(path) if path and os.path.isfile(path) else ""


def _written_key(component):
    return component.Document.Name, component.Name, os.path.normcase(source_path(component) or "")


def write_back(component, save=None):
    """Save what was changed in place into the other design (its file, through `save(doc)`: a new
    version). Only the changes are written, into the objects they belong to: whatever else is
    in that design (joints, drawings, setups) stays tied to them. Then every component of this
    design taking that file follows. The component stays in place. No undo step of its own (the
    other design's file is not undone). The file is left as it was when anything goes wrong.
    Returns the labels of what was also changed in the other design meanwhile, in the same
    place (the change made here was kept; the other one is in its earlier version). ValueError
    with the reason when it cannot."""
    from . import design_sync

    if not in_place(component):
        raise ValueError(tr("{component} is not edited in place.", component=component.Label))
    path = _found_path(component)
    why = why_not_in_place(path)
    if why:
        raise ValueError(why)
    copies = [copy_body(f) for f in copy_features(component)]
    if all(b in copies or bodies.is_bare(b) for b in _bodies_of(component)):
        raise ValueError(
            tr(
                "{component} has no body left, so there is nothing to save. Press Ctrl+Z to bring one back, "
                "or choose Discard Changes.",
                component=component.Label,
            )
        )
    other = _full_source(path)
    names, base, then = _state(component)
    now = stamp(path)
    ours = now == then or _WRITTEN.get(_written_key(component)) == now
    # not part of this design's undo step: Ctrl+Z here would take the changes back there too,
    # out of step with its file
    undo_mode, other.UndoMode = other.UndoMode, 0
    try:
        names, both = design_sync.put_back(component, other, names, base, ours)
        _look_like(component.Document, other, {s: n for n, s in names.items()})
        _save_safely(other, path, save or (lambda d: d.save()))
    except Exception:
        _read_again(other)  # (as its file has it: nothing half changed is left open)
        raise
    finally:
        other.UndoMode = undo_mode
    _keep_state(component, other, names, path)
    _WRITTEN[_written_key(component)] = stamp(path)
    _follow_written(component, other, path)
    log("%s: written to %s" % (component.Label, path))
    return sorted({label for label, _prop in both})


def _whole(path, other):
    """True when the file at `path` holds the design `other` whole (every part of it readable,
    all its objects in it)."""
    import xml.etree.ElementTree as tree
    import zipfile

    try:
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:
                return False
            root = tree.fromstring(archive.read("Document.xml"))
        found = {o.get("name") for o in root.iter("Object")}
        return all(o.Name in found for o in other.Objects)
    except Exception:
        return False


def _save_safely(other, path, save):
    """The other design saved, without a moment in which its file could be lost: it is written
    beside it first and read again; only when that is whole is the file itself replaced, and
    its old one is put back should that go wrong."""
    folder, name = os.path.split(path)
    beside = os.path.join(folder, ".%s.new.FCStd" % name)  # (FreeCAD wants its own ending)
    old = os.path.join(folder, ".%s.old" % name)
    try:
        design_save.save_copy(other, beside)
        if not _whole(beside, other):
            raise ValueError(tr("{design} could not be written whole: it was left as it was.", design=name))
        shutil.copy2(path, old)
        try:
            save(other)
            if not _whole(path, other):
                raise ValueError(tr("{design} was not saved whole: it was put back as it was.", design=name))
        except Exception:
            if not _whole(path, other) and _readable(old):
                os.replace(old, path)
            raise
    finally:
        for left in (beside, old):
            try:
                os.remove(left)
            except OSError:
                pass


def _readable(path):
    import zipfile

    try:
        with zipfile.ZipFile(path) as archive:
            return archive.testzip() is None
    except Exception:
        return False


def _follow_written(component, other, path):
    """Every component here that takes the file just written follows it."""
    doc = component.Document
    taking = same_source(component)
    for comp in taking:
        for feature in copy_features(comp):
            if feature.Source is None or not bodies.alive(feature.Source):
                _relink(doc, comp, feature)
            feature.touch()
        sync_bodies(comp, other)
        if in_place(comp):
            for feature in copy_features(comp):
                _show(copy_body(feature), False)
    doc.recompute()
    for comp in taking:
        _set_stamp(comp, stamp(path))


def end_in_place(component):
    """Leave Edit In Place: what was copied in goes, the copies show again (as the other design
    is saved: write_back first to keep the changes); a joint or sketch of this design made on
    a body meanwhile goes over to its copy. No undo step of its own."""
    from . import design_sync, handover

    if not in_place(component):
        return
    doc = component.Document
    names, _base, _then = _state(component)
    copies = {f.Source.Name: copy_body(f) for f in copy_features(component) if f.Source}
    inside = design_sync.inside(component)
    going = set(inside) | {n for n in names if doc.getObject(n) is not None}
    mapping = {}
    for name, source in names.items():
        body, copy = doc.getObject(name), copies.get(source)
        if body is None or copy is None or not bodies.is_body(body):
            continue
        mapping[name] = copy
        if body.Tip is not None and copy.Tip is not None:
            mapping[body.Tip.Name] = copy.Tip
    try:
        ties = handover.plan_ties(doc, mapping, {component.Name})
        handover.retie(doc, ties, mapping)
        skip = going | {component.Name} | {b.Name for b in copies.values() if b is not None}
        handover.relink(doc, mapping, skip=skip)
    except Exception as exc:
        warn("Edit In Place: what was made on %s: %s" % (component.Label, exc))
    objects = [doc.getObject(n) for n in going]
    for obj in reversed(App.getDependentObjects([o for o in objects if o is not None], 3)):
        try:
            if obj.Name in going:
                doc.removeObject(obj.Name)
        except Exception:
            pass  # (an origin went with its body)
    for body in [copy_body(f) for f in copy_features(component)]:
        if body is not None:
            _show(body, True)
    component.removeProperty(IN_PLACE)
    doc.recompute()
    log("%s: Edit In Place finished" % component.Label)


def _relative(doc, path):
    try:
        from . import versions

        return versions.relative_path(doc.FileName, path)
    except Exception:
        return os.path.basename(path)


def _add_copy(doc, comp, source):
    feature = doc.addObject("Part::FeaturePython", COPY_TYPE)
    LinkedCopy(feature)
    feature.Source = source
    # (beta 3 QA) the body's name, to find it again if it is replaced (_relink)
    bodies.add_prop(feature, "App::PropertyString", "SourceLabel", "Linked", "", False)
    feature.SourceLabel = source.Label
    bodies.add_prop(feature, "App::PropertyString", "SourceName", "Linked", "", False)
    feature.SourceName = source.Name  # (names are given once in a design: bodies share labels)
    row = _row_for(comp, source)
    row.addObject(feature)
    body = components.new_body_in(doc, row, label=source.Label)
    body.BaseFeature = feature
    for obj in body.Group:
        if obj.TypeId == "PartDesign::FeatureBase":
            bodies.hide_from_timeline(obj)
    _same_material(source, body)
    try:
        from . import appearance

        appearance.copy_body_appearance(source, body)
    except Exception:
        pass
    if App.GuiUp:
        try:
            feature.ViewObject.Visibility = False
        except Exception:
            pass
    return body


def _same_material(source, body):
    """The copy is of the material its source is (2026-12-22: a linked part in PLA weighed
    what steel weighs, 7.27 g for 1.14 g)."""
    from . import material

    try:
        for obj in [body] + list(body.Group):
            if "ShapeMaterial" not in obj.PropertiesList:
                continue
            if obj.ShapeMaterial.UUID != source.ShapeMaterial.UUID:
                obj.ShapeMaterial = source.ShapeMaterial
        kept = getattr(source, material.USER_PROP, "")
        if kept or material.USER_PROP in body.PropertiesList:
            bodies.add_prop(body, "App::PropertyString", material.USER_PROP, "Base", "", True)
            setattr(body, material.USER_PROP, kept)
    except Exception as exc:
        warn("linked %s: its material did not come along: %s" % (body.Label, exc))


def refresh(doc, others=None):
    """Recompute the linked copies whose design changed since they were computed (the
    other design was saved again): True when something changed. The labels of the linked components
    this design held another shape of go into `others`."""
    changed = False
    for comp in linked_components(doc):
        try:
            changed = _sync_rows(comp) or changed
        except Exception as exc:
            warn("linked %s: %s" % (comp.Label, exc))
        for feature in copy_features(comp):
            if getattr(feature, CHOSEN, False):
                continue  # (Get Latest brings its configuration up to date)
            source = feature.Source
            if source is None or not bodies.alive(source):
                try:
                    if _relink(doc, comp, feature):
                        feature.touch()
                        changed = True
                except Exception as exc:
                    warn("linked %s: %s" % (comp.Label, exc))
                continue
            try:
                new = _shown_shape(feature, source)
                old = feature.Shape
                if old.isNull() or not _same(old, new):
                    if others is not None and not (old.isNull() or new.isNull() or comp.Label in others):
                        others.append(comp.Label)
                    feature.touch()
                    changed = True
            except Exception as exc:
                warn("linked %s: %s" % (comp.Label, exc))
    return changed


def _relink(doc, comp, feature):
    """A linked copy whose body is gone from the other design, linked again to the body of
    that design with the same name. (beta 3 QA: Finish of an Auto Timeline rebuild there
    gives the rebuilt body the original's name, as another object: every design that linked
    the part said "not found" and kept the old shape.) True when it was."""
    from . import versions

    relative = getattr(comp, LINKED_FILE, "")
    if not relative or not doc.FileName:
        return False
    path = versions.resolve_relative(doc.FileName, relative)
    if not os.path.isfile(path):
        return False
    other = None
    for name in App.listDocuments():
        if versions.same_path(App.getDocument(name).FileName, path):
            other = App.getDocument(name)
    if other is None or getattr(other, "Partial", False):
        # (FreeCAD opens a linked design partly, with only the objects linked: none of them
        # is there any more; opening it again loads it whole)
        other = App.openDocument(path, True)
    return connect_copy(doc, comp, feature, other)


def connect_copy(doc, comp, feature, other):
    """The copy repeats the body of the open design `other` that has its body's name. True when
    there is one."""
    body = copy_body(feature)
    wanted = getattr(feature, "SourceLabel", "") or (body.Label if body is not None else "")
    found = [b for b in source_bodies(other) if b.Label == wanted]
    if len(found) > 1:  # Body1 of every component: the same object, else the same component's
        name = getattr(feature, "SourceName", "")
        row = components.container_of(feature)
        there = getattr(row, LINKED_OF, "") if row is not None else ""
        found = [b for b in found if name and b.Name == name] or [
            b
            for b in found
            if getattr(components.container_of(b), "Name", "") == there
        ]
    if len(found) != 1:
        return False
    feature.Source = found[0]
    log("linked %s: %s found again in %s" % (comp.Label, wanted, design_name(other.FileName)))
    return True


def _same(a, b):
    try:
        if abs(a.Volume - b.Volume) > 1e-6 * max(1.0, abs(b.Volume)):
            return False
        one, other = shape_box.plain(a), shape_box.plain(b)  # (not as they are drawn)
        return (
            one.isInside(other.Center)
            and abs(one.DiagonalLength - other.DiagonalLength) < 1e-6
            and shape_print.alike(a, b)  # (a hole moved: the same size, 2026-12-24)
        )
    except Exception:
        return False


# -- a copy (a design dragged from the Data Panel) ---------------------------------------------
def top_level(other):
    """What a copy of the design `other` brings in: its components and bodies at the top
    (what is in them comes along), in the order they were made."""
    found = []
    for obj in other.Objects:
        if obj.TypeId not in (components.PART, components.BODY):
            continue
        if obj.TypeId == components.BODY and bodies.is_bare(obj):
            continue  # (the empty body that holds the design's Origin is no part of it)
        if components.container_of(obj) is None and _parent(obj) is None:
            found.append(obj)
    return sorted(found, key=lambda o: o.ID)


def _parent(obj):
    try:
        return obj.getParentGeoFeatureGroup()
    except Exception:
        return None


def insert_copy(doc, other, parent=None, label=None):
    """The design `other` (an open document) copied into `doc` as one new component named
    after it, in `parent` (None: the root): its components, bodies and every step, with no
    link back to its file (Luca: a design dragged from the Data Panel comes in as a copy).
    The copies keep their places inside the new component. No undo step of its own.
    Returns the component."""
    if other is doc:
        raise ValueError(tr("A design cannot be inserted into itself."))
    sources = top_level(other)
    if not any(bodies.has_solid(b) for s in sources for b in _bodies_of(s)):
        raise ValueError(tr("{design} has no bodies to insert.", design=design_name(other.FileName or other.Label)))
    name = label or design_name(other.FileName) or other.Label
    taken = {c.Label for c in components.list_components(doc)}
    unique, n = name, 1
    while unique in taken:  # a second copy of the same design: "Wheel (2)"
        n += 1
        unique = "%s (%d)" % (name, n)
    comp = components.new_component(doc, unique, parent)
    from . import design_paste, instances

    names = {}
    with instances.several(doc):
        copies = design_paste.copy_between(doc, sources, names)
        for source, copied in zip(sources, copies):
            current = components.container_of(copied)
            if current is not None and current is not comp:
                current.removeObject(copied)
            if components.container_of(copied) is not comp:
                comp.addObject(copied)
            if components.is_component(copied):
                components.mark(copied)
    _component_step_first(comp)
    doc.recompute()
    _carry_joints(other, doc, zip(sources, copies), names)
    log(
        "inserted a copy of %s (%d bodies, no link to its file)"
        % (name, sum(len(_bodies_of(c)) for c in copies))
    )
    return comp


def _carry_joints(other, doc, pairs, names):
    """The other design's joints between what was copied (joints_carry)."""
    from . import joints_carry

    found = []
    for source, copied in pairs:
        found += joints_carry.twins(source, copied)
    return joints_carry.carry(other, doc, found, names)


def _bodies_of(obj):
    if bodies.is_body(obj):
        return [obj]
    return components.bodies_in(obj.Document, obj, recursive=True)


def _components_inside(component):
    return [
        c
        for c in components.list_components(component.Document)
        if c is not component and components.is_inside(c, component)
    ]


# -- Break Link --------------------------------------------------------------------------------
def break_link(component):
    """Make a linked component independent: the other design's bodies with all their
    features are copied in (their steps join the timeline), the linked copies go. No undo
    step of its own. Returns the new bodies."""
    if not is_linked(component):
        raise ValueError(tr("{component} is not linked to another design.", component=component.Label))
    if in_place(component):
        raise ValueError(busy_reason(component))
    path = source_path(component)
    there = bool(path and os.path.isfile(path))
    chosen = configuration_of(component)
    if (chosen is not None and not there) or any(
        f.Source is None or not bodies.alive(f.Source) for f in copy_features(component)
    ):
        if there or find_moved(component):
            if chosen is None or not there:
                get_latest(component, undo=False)
        else:
            return _keep_solids(component)
    if chosen is not None:
        return _break_configured(component, chosen[0])
    return _break_link(component, [f.Source for f in copy_features(component)])


def _break_configured(component, row_id):
    """The features come from a copy of the other design switched to the configuration."""
    from . import configurations

    path = source_path(component)
    if not path or not os.path.isfile(path):
        return _break_link(component, [])
    with configurations.Variants(path) as variants:
        variants.use(row_id)
        names = [f.SourceName for f in copy_features(component)]
        made = _break_link(component, [variants.doc.getObject(n) for n in names])
    for prop in (LINKED_CONFIGURATION, LINKED_CONFIGURATION_NAME):
        component.removeProperty(prop)
    return made


def _break_link(component, sources):
    doc = component.Document
    features = copy_features(component)
    if not sources or any(s is None or not bodies.alive(s) for s in sources):
        raise ValueError(
            tr(
                "Some bodies of {component} are not found in its design {file}: Get Latest first.",
                component=component.Label,
                file=getattr(component, LINKED_FILE),
            )
        )
    from . import animation, appearance, design_paste, handover, instances, joints_carry

    other = sources[0].Document
    if getattr(other, "Partial", False):
        raise ValueError(
            tr("The design {design} is only partly open: open it, then Break Link.", design=other.Label)
        )
    _drop_aside(component)
    rows = linked_rows(component)
    tops = top_level(other)
    names = {}
    twins = {}  # an object of the other design (its name) -> its copy here
    with instances.several(doc):
        copies = design_paste.copy_between(doc, tops, names)
        for top, copied in zip(tops, copies):
            twins.update({a.Name: b for a, b in joints_carry.twins(top, copied)})
            current = components.container_of(copied)
            if current is not None and current is not component:
                current.removeObject(copied)
            if components.container_of(copied) is not component:
                component.addObject(copied)
            if components.is_component(copied):
                components.mark(copied)
    made = []
    mapping = {}  # the name of what goes -> what stands for it from now on
    for feature, source in zip(features, sources):
        old, copied = copy_body(feature), twins.get(source.Name)
        if copied is None or not bodies.alive(copied):
            raise ValueError(
                tr("{body} could not be copied from {design}.", body=source.Label, design=other.Label)
            )
        made.append(copied)
        try:
            appearance.copy_body_appearance(source, copied)
        except Exception:
            pass
        if old is None:
            continue
        mapping[old.Name] = copied
        for step in old.Group:
            if step.TypeId == "PartDesign::FeatureBase" and copied.Tip is not None:
                mapping[step.Name] = copied.Tip
    for row in rows:
        copied = twins.get(getattr(row, LINKED_OF))
        if copied is None or not components.alive(copied):
            continue
        mapping[row.Name] = copied
        planes = {getattr(f, "Role", ""): f for f in copied.Origin.OriginFeatures}
        for feature in row.Origin.OriginFeatures:
            if getattr(feature, "Role", "") in planes:
                mapping[feature.Name] = planes[feature.Role]
    # its joints, sketches on its faces, drawings... go over to the body copied in, before the
    # linked copy goes (deleting a body deletes its joints: Break Link took them all)
    going = {o.Name for f in features for o in [f, copy_body(f)] if o is not None}
    going |= set(mapping)
    going |= {r.Name for r in rows}
    for row in rows:
        if row.Name in mapping:
            animation.component_renamed(doc, row.Name, mapping[row.Name].Name, row.ID)
    ties = handover.plan_ties(doc, mapping, {component.Name} | {r.Name for r in rows})
    handover.retie(doc, ties, mapping)
    handover.relink(doc, mapping, skip=going | {component.Name} | {b.Name for b in made})
    with instances.several(doc):
        for feature in features:
            old = copy_body(feature)
            if old is not None:
                bodies.remove_body(old)
            try:
                doc.removeObject(feature.Name)
            except Exception:
                pass
        for row in rows:  # deepest first
            for left in list(row.Group):  # (anything put in a row goes on standing in the component)
                row.removeObject(left)
                component.addObject(left)
            doc.removeObject(row.Name)
    for prop in (LINKED_FILE, LINKED_STAMP, LINKED_TREE):
        if prop in component.PropertiesList:
            component.removeProperty(prop)
    _component_step_first(component)
    doc.recompute()
    _carry_joints(other, doc, zip(tops, copies), names)
    log("%s is no longer linked (%d bodies copied in)" % (component.Label, len(made)))
    return made


def _keep_solids(component):
    """Break Link of a component whose design is gone (its file deleted): there are no features to
    copy in, so its solids stay in this design as they are, to be worked on like an imported
    part. Returns the bodies."""
    made = []
    _drop_aside(component)
    for feature in copy_features(component):
        feature.Source = None
        body = copy_body(feature)
        if body is not None:
            made.append(body)
    for row in linked_rows(component):
        row.removeProperty(LINKED_OF)
        row.Fission180Timeline = True
    for prop in (
        LINKED_FILE,
        LINKED_STAMP,
        LINKED_TREE,
        LINKED_CONFIGURATION,
        LINKED_CONFIGURATION_NAME,
    ):
        if prop in component.PropertiesList:
            component.removeProperty(prop)
    _component_step_first(component)
    component.Document.recompute()
    log("%s is no longer linked: its design is gone, %d solids kept" % (component.Label, len(made)))
    return made


def features_came(made):
    """True when Break Link's bodies have features of their own (not only kept solids)."""
    return any(not is_copy_feature(getattr(b, "BaseFeature", None)) for b in made)


def _component_step_first(part):
    try:
        from . import instances

        instances._step_before_its_features(part)
    except Exception as exc:
        warn("Break Link: %s" % exc)


# -- the watch: a design opened with linked components -----------------------------------------
class _Watch:
    """After a design opens, its linked copies are recomputed when the other design changed
    since (Fusion offers Get Latest; the copies show the saved design at once here)."""

    def slotCreatedDocument(self, doc):
        try:
            name = doc.Name
            from .compat import QtCore

            QtCore.QTimer.singleShot(400, lambda: _refresh_later(name))
        except Exception:
            pass


def _refresh_later(name):
    try:
        if name not in App.listDocuments():
            return
        doc = App.getDocument(name)
        if doc.Restoring or doc.Transacting:
            # (however long it takes: a limit of a few seconds left big designs half set up)
            from .compat import QtCore

            QtCore.QTimer.singleShot(300, lambda: _refresh_later(name))
            return
        said = bring_up(doc)
        if said:
            from . import commands

            commands.tell(said)
    except Exception as exc:
        warn("linked designs: %s" % exc)


def bring_up(doc):
    """What the watch does a moment after `doc` was opened, now. Returns what is to be told of it ("" when nothing)."""
    try:
        name = doc.Name
        if not linked_components(doc):
            return ""
        was_modified = _modified(name)
        moved, others = [], []
        updated = on_opened(doc, moved)
        refreshed = refresh(doc, others)
        if refreshed:
            doc.recompute()
            log("linked designs brought up to date in %s" % doc.Label)
        if not updated and not refreshed and was_modified is False:
            _set_modified(name, False)  # (only an older insert got its stamp: no change)
        changed = [label for label in updated if label not in moved]
        said = []
        if changed:
            said.append(
                trn(
                    "Brought up to date with the saved design: {names} (changed since this design was saved).",
                    "Brought up to date with the saved designs: {names} (changed since this design was saved).",
                    len(changed),
                    names=", ".join(changed),
                )
            )
        if moved:
            said.append(tr("Found in another folder and connected again: {names}.", names=", ".join(moved)))
        # (saved, or kept for a crash, while the other design was open with changes that were not saved: its shape
        # changed back here without a word, 2026-12-30)
        others = [label for label in others if label not in updated]
        if others:
            said.append(
                trn(
                    "Shown as last saved in its own design: {names} (this design still held another shape of it).",
                    "Shown as last saved in their own designs: {names} (this design still held another shape of them).",
                    len(others),
                    names=", ".join(others),
                )
            )
        return tjoin(" ", said)
    except Exception as exc:
        warn("linked designs: %s" % exc)
        return ""


def settle(doc):
    """What the watch does a moment after opening, now: for whoever asks what is missing (the
    window Find Design offered a design that was connected again while it opened)."""
    _refresh_later(doc.Name)


def _modified(name):
    """The window's 'changed' mark of the document `name` (None without a window)."""
    try:
        import FreeCADGui as Gui

        return bool(Gui.getDocument(name).Modified)
    except Exception:
        return None


def _set_modified(name, value):
    try:
        import FreeCADGui as Gui

        Gui.getDocument(name).Modified = value
    except Exception:
        pass


_WATCH = {"observer": None}


def install_watch():
    if _WATCH["observer"] is None and App.GuiUp:
        _WATCH["observer"] = _Watch()
        App.addDocumentObserver(_WATCH["observer"])
