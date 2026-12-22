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

import FreeCAD as App

from . import bodies, components, log, warn

LINKED_FILE = "Fission180LinkedFile"
LINKED_STAMP = "Fission180LinkedStamp"  # a digest of the other design's file when last taken
LINKED_TREE = "Fission180LinkedTree"  # on a linked component: it shows the design's components
LINKED_OF = "Fission180LinkedOf"  # on a component in it: the name of the one it shows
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
        obj.Shape = _shown_shape(obj, source)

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


def copy_features(component):
    """The copy features of a linked component, those in the rows inside it too."""
    found = []
    for obj in list(getattr(component, "Group", [])):
        if is_copy_feature(obj):
            found.append(obj)
        elif is_linked_row(obj):
            found += copy_features(obj)
    return found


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
def insert_linked(doc, other, parent=None, label=None, configuration=None):
    """The design `other` (an open document, saved) as a linked component in `parent`
    (None: the root). `configuration`: the id of the row of its configuration table to show
    (a configured design without one: its active configuration), read from the saved file. No
    undo step of its own. Returns the component."""
    from . import configurations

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
                "%s is open with changes not saved: save it first (its saved configurations "
                "are inserted)." % design_name(other.FileName)
            )
    else:
        sources = source_bodies(other)
    if not sources:
        raise ValueError("%s has no bodies to insert." % design_name(other.FileName))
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
                "That configuration of %s has no bodies to insert." % design_name(path)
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
        raise ValueError("%s has no configurations any more." % design_name(other.FileName))
    for item in table["rows"]:
        if item["id"] == row_id:
            return item["name"]
    raise configurations_core.ConfigurationError(
        "%s has no such configuration any more: right-click its component > Switch "
        "Configuration and pick another one." % design_name(other.FileName)
    )


def _configured_label(design, row_name):
    return design if design == row_name else "%s - %s" % (design, row_name)


def _take_properties(comp, other, row_id):
    """The Part Number and Description its configuration has in the other design's table: the
    parts list of a drawing here shows them. Typed over here they stay as typed."""
    from . import configurations, instances

    for name, prop in (("part_number", instances.NUMBER_PROP), ("description", "Label2")):
        value = configurations.property_of(other, row_id, name)
        kept = "Fission180Configured_" + name  # what came from there last time
        bodies.add_prop(comp, "App::PropertyString", kept, "Fission180", "", True)
        if name == "part_number":
            bodies.add_prop(comp, "App::PropertyString", prop, "Fission180", "Part number", True)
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
    """The component's copies hold `parts`: a body the configuration has not goes (its joints
    with it), one it has more comes in."""
    doc = comp.Document
    wanted = {p["name"]: p for p in parts}
    for feature in copy_features(comp):
        name = getattr(feature, "SourceName", "") or (feature.Source.Name if feature.Source else "")
        source = feature.Source
        moved = source is not None and bodies.alive(source) and not _in_its_row(comp, feature, source)
        if name not in wanted or moved:  # (moved: in another component of its design since)
            old = copy_body(feature)
            if old is not None:
                bodies.remove_body(old)
            doc.removeObject(feature.Name)
    have = {}
    for feature in copy_features(comp):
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
        feature.Shape = _in_row(comp, feature, part["shape"])
        body = copy_body(feature)
        if body is None:
            continue
        if part["material"]:
            material.assign(body, part["material"])
        if appearance.PROP in body.PropertiesList or part["look"]:
            bodies.add_prop(body, "App::PropertyString", appearance.PROP, "Base", "", True)
            setattr(body, appearance.PROP, part["look"])
        for step in body.Group:
            step.touch()
    _drop_empty_rows(comp)


def _in_row(comp, feature, shape):
    """`shape`, in the coordinates of the other design, as the copy feature has to hold it: in
    those of the row it is in. (The rows of a configured design stay where they were made: where
    a configuration has the component is in its solids.)"""
    place, holder = App.Placement(), components.container_of(feature)
    while holder is not None and holder is not comp:
        place = holder.Placement.multiply(place)
        holder = components.container_of(holder)
    if place.isIdentity():
        return shape
    moved = shape.copy()
    moved.Placement = place.inverse().multiply(moved.Placement)
    return bodies.baked(moved)


def switch_configuration(component, row_id):
    """Fusion's Switch Configuration: the linked component shows another configuration of its
    design. One undo step. Its place, its joints (on bodies both have) and its name stay, a name
    Fission 180 gave it follows. Raises ValueError with the reason."""
    if configuration_of(component) is None:
        raise ValueError("%s is not a configuration of another design." % component.Label)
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
        if component.Label.startswith(_configured_label(design, old)):
            tail = component.Label[len(_configured_label(design, old)) :]
            component.Label = _configured_label(design, name) + tail
        doc.recompute()
        _set_stamp(component, stamp(path))

    from . import timeline_ops

    with timeline_ops.joined(doc, "Switch Configuration"):
        change()
    log("%s shows the configuration %s" % (component.Label, name))


def whole_source(path):
    """The other design as an open document with all its objects, not read again. Raises
    ValueError when its file is gone."""
    from . import versions

    if not path or not os.path.isfile(path):
        raise ValueError(
            "%s is not found: put it back in the project folder first." % design_name(path)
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
        return versions.resolve_relative(doc.FileName, relative)
    except Exception:
        return ""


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


def _open_source(path):
    """The other design as an open document, read again from its file: a design open only
    for its links (hidden, or partly) or open and unchanged is reloaded; one open with
    changes not saved is refused (Get Latest takes the saved design)."""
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
                        "%s is open with changes not saved: save it first (Get Latest takes "
                        "the saved design)." % design_name(path)
                    )
            except ValueError:
                raise
            except Exception:
                pass
        doc.restore()  # (the XLinks of the copies find its bodies again)
        return doc
    return App.openDocument(path, True)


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
        holder = found
    return holder


def _in_its_row(comp, feature, source):
    """False when the body went into another component of its design since."""
    if not getattr(comp, LINKED_TREE, False):
        return True
    rows, current = [], components.container_of(feature)
    while current is not None and is_linked_row(current):
        rows.append(getattr(current, LINKED_OF))
        current = components.container_of(current)
    return list(reversed(rows)) == [c.Name for c in _chain(source)]


def _sync_rows(comp):
    """The rows named and placed like the components they show. A design FreeCAD read in part
    (only the bodies linked) has no components: the rows stay as they are, and so do those of a
    component that shows one configuration (_in_row). True when one changed."""
    changed = False
    if configuration_of(comp) is not None:
        return False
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
        raise ValueError("%s is not linked to another design." % component.Label)
    if in_place(component):
        raise ValueError("%s is being edited in place: Finish Edit In Place first." % component.Label)
    path = _found_path(component)
    doc = component.Document
    before = [_volume(copy_body(f)) for f in copy_features(component)]
    active = App.ActiveDocument.Name if App.ActiveDocument is not None else None
    try:
        other = _open_source(path)
    finally:
        keep_active(active)  # (reading the other design again makes it the active one)
    taking = [c for c in same_source(component) if not in_place(c)]

    lost = []

    def follow():
        for comp in taking:
            chosen = configuration_of(comp)
            if chosen is not None:
                try:
                    name = configuration_name(other, chosen[0])
                    _take_parts(comp, other, configuration_parts(path, chosen[0]))
                    _set_configuration(comp, chosen[0], name)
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

        transactions.step(doc, "Get Latest", follow)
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
            "%s is not found (%s): put it back in the project folder, or Break Link."
            % (
                design_name(getattr(component, LINKED_FILE, "")),
                getattr(component, LINKED_FILE, ""),
            )
        )
    return path


def _volume(body):
    try:
        return float(body.Shape.Volume)
    except Exception:
        return 0.0


def on_opened(doc):
    """A design just opened: its linked components whose other design changed since are
    brought up to date (Fusion offers Get Latest; Fission 180 takes it at once and says so).
    Returns the labels of those that changed."""
    updated = []
    for comp in linked_components(doc):
        try:
            if not getattr(comp, LINKED_STAMP, ""):
                path = source_path(comp)
                if path and os.path.isfile(path):
                    _set_stamp(comp, stamp(path))  # from now on its changes are told
                continue
            if out_of_date(comp) and not in_place(comp):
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
    return (
        "%s is linked to the design %s: right-click %s > Edit In Place (or open that design) "
        "to change it, or Break Link to make it part of this design."
        % (comp.Label, getattr(comp, LINKED_FILE, ""), comp.Label)
    )


# -- Edit In Place (Fusion: the external component's own steps, changed inside this design;
# saving writes them to its design) ---------------------------------------------------------
IN_PLACE = "Fission180InPlace"  # on the component while it is edited in place (its bodies)
IN_PLACE_OF = "Fission180InPlaceOf"  # on a body copied in to be edited: the other's body


def in_place(component):
    try:
        return is_linked(component) and bool(getattr(component, IN_PLACE, ""))
    except Exception:
        return False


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
    """The bodies being edited in place: every body of the component but its copies."""
    return [b for b in components.bodies_in(component.Document, component) if not is_copy_body(b)]


def _full_source(path):
    """The other design, open as a whole and as its file has it (_open_source: refused while it
    is open with changes not saved, or they would be saved with ours)."""
    active = App.ActiveDocument.Name if App.ActiveDocument is not None else None
    try:
        other = _open_source(path)
        if getattr(other, "Partial", False):
            other = App.openDocument(path, True)  # (FreeCAD opened only what the links need)
        return other
    finally:
        keep_active(active)


def why_not_in_place(sources):
    """Why these bodies of the other design cannot be changed here ("" when they can). They are
    copied in and put back in the place of the old ones, so nothing outside may hang on them, nor
    they on anything outside (a parameter, another body, a joint, a drawing)."""
    for body in sources:
        inside = _inside(body)
        outside = _outside_references(body)
        for obj in [body] + list(body.Group):
            for user in obj.InList:
                if user.Document is not body.Document or user.Name in inside:
                    continue
                if components.is_component(user) or user.Label in outside:
                    continue
                if user.TypeId in ("App::DocumentObjectGroup", "Assembly::AssemblyObject"):
                    continue
                outside.append(user.Label)
        if outside:
            return "In %s, %s and %s belong together: right-click > Open to change it there." % (
                design_name(body.Document.FileName),
                body.Label,
                ", ".join(outside[:3]) + (" and more" if len(outside) > 3 else ""),
            )
    return ""


def _copy_body_in(doc, component, source, label):
    """`source` (a body of another design) copied into `component` with every step, where it
    stands in that design (Break Link's copy)."""
    copied = doc.copyObject(source, True)
    if isinstance(copied, (list, tuple)):
        copied = [c for c in copied if bodies.is_body(c)][0]
    try:
        outer = source.getParentGeoFeatureGroup()
        if outer is not None:
            copied.Placement = outer.getGlobalPlacement().multiply(copied.Placement)
    except Exception:
        pass
    current = components.container_of(copied)
    if current is not None:
        current.removeObject(copied)
    component.addObject(copied)
    copied.Label = label
    try:
        from . import appearance

        appearance.copy_body_appearance(source, copied)
    except Exception:
        pass
    return copied


def _show(obj, shown):
    try:
        if obj.Visibility != shown:
            obj.Visibility = shown
    except Exception:
        pass


def start_in_place(component):
    """Edit In Place: the other design's bodies with all their steps are copied into the
    component to be changed here (its timeline shows them; the rest of this design stays as
    it is, for reference); the copies the design shows otherwise are hidden meanwhile. An
    out-of-date component is brought up to date first. No undo step of its own. Returns the
    bodies to edit; ValueError with the reason when it cannot."""
    if not is_linked(component):
        raise ValueError("%s is not linked to another design." % component.Label)
    if in_place(component):
        return in_place_bodies(component)
    path = _found_path(component)
    if out_of_date(component):
        get_latest(component, undo=False)
    other = _full_source(path)
    doc = component.Document
    features = copy_features(component)
    for feature in features:
        source = feature.Source
        if source is None or not bodies.alive(source) or source.Document is not other:
            if not _relink(doc, component, feature):
                raise ValueError(
                    "%s of %s is not found: Get Latest first."
                    % (getattr(feature, "SourceLabel", "A body"), design_name(path))
                )
    why = why_not_in_place([f.Source for f in features])
    if why:
        raise ValueError(why)
    made, names = [], []
    for feature in features:
        source = feature.Source
        old = copy_body(feature)
        copied = _copy_body_in(doc, component, source, old.Label if old else source.Label)
        bodies.add_prop(copied, "App::PropertyString", IN_PLACE_OF, "Fission180", "", False)
        setattr(copied, IN_PLACE_OF, source.Name)
        if old is not None:
            _show(old, False)
        made.append(copied)
        names.append(source.Name)
    bodies.add_prop(component, "App::PropertyString", IN_PLACE, "Fission180", "", False)
    setattr(component, IN_PLACE, json.dumps({"sources": names}))
    doc.recompute()
    log("%s is edited in place (%d bodies of %s)" % (component.Label, len(made), path))
    return made


def _inside(body):
    """Names of what belongs to `body`: its steps, its origin and their own helpers."""
    names = {body.Name}
    for obj in list(body.Group) + [getattr(body, "Origin", None)]:
        if obj is None:
            continue
        names.add(obj.Name)
        for sub in getattr(obj, "Group", []) or []:
            names.add(sub.Name)
        for sub in getattr(obj, "OriginFeatures", []) or []:
            names.add(sub.Name)
    return names


def _outside_references(body):
    """Labels of what `body`'s steps refer to outside it (another body or component of this
    design): such a step cannot go into the other design as it is."""
    inside = _inside(body)
    found = []
    for obj in [body] + list(body.Group):
        for dep in getattr(obj, "OutList", []) or []:
            if dep.Name in inside or dep.Document is not body.Document:
                continue
            if dep.TypeId in ("App::Origin",) or components.is_component(dep):
                continue
            if dep.Label not in found:
                found.append(dep.Label)
    return found


def in_place_changed(component):
    """True when the bodies edited in place differ from the other design's saved ones (a
    body added or deleted, a different solid, other steps)."""
    try:
        state = json.loads(getattr(component, IN_PLACE, "") or "{}")
    except Exception:
        state = {}
    edited = in_place_bodies(component)
    other_doc = None
    for feature in copy_features(component):
        if feature.Source is not None:
            other_doc = feature.Source.Document
            break
    names = [getattr(b, IN_PLACE_OF, "") for b in edited]
    if sorted(names) != sorted(state.get("sources", [])) or "" in names:
        return True
    for body in edited:
        source = other_doc.getObject(getattr(body, IN_PLACE_OF)) if other_doc else None
        if source is None:
            return True
        if [o.TypeId for o in body.Group] != [o.TypeId for o in source.Group]:
            return True
        try:
            mine = body.Shape.copy()
            theirs = source.Shape.copy()
            outer = source.getParentGeoFeatureGroup()
            if outer is not None:
                theirs.Placement = outer.getGlobalPlacement().multiply(theirs.Placement)
            if not _same(mine, theirs) or abs(mine.Area - theirs.Area) > 1e-6 * max(
                1.0, theirs.Area
            ):
                return True
        except Exception:
            return True
    return False


def write_back(component, save=None):
    """Save the bodies edited in place into the other design (its file, through `save(doc)`:
    a new version), in place of the ones they came from; bodies added here go in too, bodies
    deleted here go from it. Then every component of this design taking that file follows.
    The component stays in place. No undo step of its own (the other design's file is not
    undone). Returns the other design; ValueError with the reason when it cannot."""
    if not in_place(component):
        raise ValueError("%s is not edited in place." % component.Label)
    path = _found_path(component)
    edited = in_place_bodies(component)
    for body in edited:
        outside = _outside_references(body)
        if outside:
            raise ValueError(
                "%s refers to %s, outside %s: the design %s cannot hold that. Remove the "
                "reference (or Break Link) first."
                % (body.Label, ", ".join(outside), component.Label, design_name(path))
            )
    other = _full_source(path)
    try:
        state = json.loads(getattr(component, IN_PLACE, "") or "{}")
    except Exception:
        state = {}
    # not part of this design's undo step: Ctrl+Z here would take the bodies back there too, out
    # of step with its file
    undo_mode, other.UndoMode = other.UndoMode, 0
    try:
        kept = _put_back(other, edited, state.get("sources", []))
        other.recompute()
        (save or (lambda d: d.save()))(other)
    except Exception:
        other.restore()  # (as its file has it: nothing half changed is left open)
        raise
    finally:
        other.UndoMode = undo_mode
    setattr(component, IN_PLACE, json.dumps({"sources": sorted(kept)}))
    _follow_written(component, other, path)
    log("%s: %d bodies written to %s" % (component.Label, len(edited), path))
    return other


def _put_back(other, edited, sources):
    """The bodies edited in place copied into their design, in place of those they came from
    (`sources`: the names of all that were taken). Returns the new ones' names."""
    kept = set()
    for body in edited:
        old = other.getObject(getattr(body, IN_PLACE_OF, "") or "")
        outer = old.getParentGeoFeatureGroup() if old is not None else None
        made = other.copyObject(body, True)
        if isinstance(made, (list, tuple)):
            made = [c for c in made if bodies.is_body(c)][0]
        if outer is not None:
            outer.addObject(made)
            made.Placement = outer.getGlobalPlacement().inverse().multiply(body.Placement)
        try:
            from . import appearance

            appearance.copy_body_appearance(body, made)
        except Exception:
            pass
        label = body.Label
        if old is not None:
            label = old.Label
            bodies.remove_body(old)
        made.Label = label
        bodies.add_prop(body, "App::PropertyString", IN_PLACE_OF, "Fission180", "", False)
        setattr(body, IN_PLACE_OF, made.Name)
        kept.add(made.Name)
    for name in sources:
        gone = other.getObject(name)
        if gone is not None and name not in kept and bodies.is_body(gone):
            bodies.remove_body(gone)  # deleted while edited in place
    return kept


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
    """Leave Edit In Place: the bodies edited here go, the copies show again (as the other
    design is saved: write_back first to keep the changes). No undo step of its own."""
    if not in_place(component):
        return
    doc = component.Document
    for body in in_place_bodies(component):
        bodies.remove_body(body)
    for feature in copy_features(component):
        body = copy_body(feature)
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


def refresh(doc):
    """Recompute the linked copies whose design changed since they were computed (the
    other design was saved again): True when something changed."""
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
    body = copy_body(feature)
    wanted = getattr(feature, "SourceLabel", "") or (body.Label if body is not None else "")
    if not wanted:
        return False
    other = None
    for name in App.listDocuments():
        if versions.same_path(App.getDocument(name).FileName, path):
            other = App.getDocument(name)
    if other is None or getattr(other, "Partial", False):
        # (FreeCAD opens a linked design partly, with only the objects linked: none of them
        # is there any more; opening it again loads it whole)
        other = App.openDocument(path, True)
    found = [b for b in source_bodies(other) if b.Label == wanted]
    if len(found) != 1:
        return False
    feature.Source = found[0]
    log("linked %s: %s found again in %s" % (comp.Label, wanted, design_name(path)))
    return True


def _same(a, b):
    try:
        if abs(a.Volume - b.Volume) > 1e-6 * max(1.0, abs(b.Volume)):
            return False
        return (
            a.BoundBox.isInside(b.BoundBox.Center)
            and abs(a.BoundBox.DiagonalLength - b.BoundBox.DiagonalLength) < 1e-6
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
        raise ValueError("A design cannot be inserted into itself.")
    sources = top_level(other)
    if not any(bodies.has_solid(b) for s in sources for b in _bodies_of(s)):
        raise ValueError("%s has no bodies to insert." % design_name(other.FileName or other.Label))
    name = label or design_name(other.FileName) or other.Label
    taken = {c.Label for c in components.list_components(doc)}
    unique, n = name, 1
    while unique in taken:  # a second copy of the same design: "Wheel (2)"
        n += 1
        unique = "%s (%d)" % (name, n)
    comp = components.new_component(doc, unique, parent)
    from . import design_paste

    copies = design_paste.copy_between(doc, sources)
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
    log(
        "inserted a copy of %s (%d bodies, no link to its file)"
        % (name, sum(len(_bodies_of(c)) for c in copies))
    )
    return comp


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
        raise ValueError("%s is not linked to another design." % component.Label)
    chosen = configuration_of(component)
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
            "The design %s is not found, so its features cannot be copied in. Put it back "
            "in the project folder first." % getattr(component, LINKED_FILE)
        )
    from . import appearance, design_paste, handover

    other = sources[0].Document
    if getattr(other, "Partial", False):
        raise ValueError(
            "The design %s is only partly open: open it, then Break Link." % other.Label
        )
    rows = linked_rows(component)
    tops = top_level(other)
    copies = design_paste.copy_between(doc, tops)
    twins = {}  # an object of the other design (its name) -> its copy here
    for top, copied in zip(tops, copies):
        twins.update({a.Name: b for a, b in design_paste.twins(top, copied)})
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
            raise ValueError("%s could not be copied from %s." % (source.Label, other.Label))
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
    ties = handover.plan_ties(doc, mapping, {component.Name} | {r.Name for r in rows})
    handover.retie(doc, ties, mapping)
    handover.relink(doc, mapping, skip=going | {component.Name} | {b.Name for b in made})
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
    log("%s is no longer linked (%d bodies copied in)" % (component.Label, len(made)))
    return made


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
        if not linked_components(doc):
            return
        was_modified = _modified(name)
        updated = on_opened(doc)
        refreshed = refresh(doc)
        if refreshed:
            doc.recompute()
            log("linked designs brought up to date in %s" % doc.Label)
        if not updated and not refreshed and was_modified is False:
            _set_modified(name, False)  # (only an older insert got its stamp: no change)
        if updated:
            from . import commands

            commands.tell(
                "Brought up to date with the saved design%s: %s (changed since this design "
                "was saved)." % ("s" if len(updated) > 1 else "", ", ".join(updated))
            )
    except Exception as exc:
        warn("linked designs: %s" % exc)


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
