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
working. Bodies of the other design's components come in flat (as in a copy of a
component). Break Link copies the other design's bodies with every feature
(``Document.copyObject`` across documents) into the component in place of the copies.

insert_copy (a design dragged from the Data Panel, Luca 2026-10-23: "make it a copy of the
file") does Insert and Break Link in one go, and keeps the other design's components: its
top-level components and bodies are copied with everything in them into one new component.
"""

import contextlib
import os

import FreeCAD as App

from . import bodies, components, log, warn

LINKED_FILE = "Fission180LinkedFile"
LINKED_STAMP = "Fission180LinkedStamp"  # a digest of the other design's file when last taken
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
        obj.Shape = bodies.global_shape(source)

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
    return [o for o in getattr(component, "Group", []) if is_copy_feature(o)]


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
        raise ValueError("A design cannot be inserted into itself.")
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
                "%s is built with this design (it, or a design inserted in it, uses %s), so it "
                "cannot be inserted here." % (design_name(other.FileName), design_name(doc.FileName))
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
        if name not in wanted:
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
            _add_copy(doc, comp, other.getObject(part["name"]))
            feature = [f for f in copy_features(comp) if f.Source is not None][-1]
        bodies.add_prop(feature, "App::PropertyString", "SourceName", "Linked", "", True)
        bodies.add_prop(feature, "App::PropertyBool", CHOSEN, "Linked", "", True)
        feature.SourceName = part["name"]
        setattr(feature, CHOSEN, True)
        feature.Shape = part["shape"]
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
    features = copy_features(component)
    now = source_bodies(other)
    if not now:
        return False  # (an empty design: the component keeps what it shows)
    names = {b.Name for b in now}
    changed = False
    for feature in features:
        source = feature.Source
        if source is not None and bodies.alive(source) and source.Name in names:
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
    return changed


def get_latest(component, undo=True):
    """Fusion's Get Latest: bring a linked component up to date with the other design's saved
    file (read again from the file: changed by another program or another Fission 180), with
    the other components of this design that take the same file. Their copies are worked out
    again, and bodies made or deleted there come and go here (sync_bodies). One undo step, unless
    not `undo` (a design just opened). Returns True when `component`'s bodies changed. Raises ValueError with the reason
    when the design is not found or open with unsaved changes."""
    if not is_linked(component):
        raise ValueError("%s is not linked to another design." % component.Label)
    path = source_path(component)
    if not path or not os.path.isfile(path):
        raise ValueError(
            "%s is not found (%s): put it back in the project folder, or Break Link."
            % (
                design_name(getattr(component, LINKED_FILE, "")),
                getattr(component, LINKED_FILE, ""),
            )
        )
    doc = component.Document
    before = [_volume(copy_body(f)) for f in copy_features(component)]
    active = App.ActiveDocument.Name if App.ActiveDocument is not None else None
    try:
        other = _open_source(path)
    finally:
        keep_active(active)  # (reading the other design again makes it the active one)
    taking = same_source(component)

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
    another design (Fusion: "you can't edit it in place": open that design, or Break Link)."""
    comp = linked_around(obj)
    if comp is None:
        return ""
    return (
        "%s is linked to the design %s: open that design to change it (then Get Latest "
        "here), or right-click %s > Break Link to make it part of this design."
        % (comp.Label, getattr(comp, LINKED_FILE, ""), comp.Label)
    )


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
    comp.addObject(feature)
    body = components.new_body_in(doc, comp, label=source.Label)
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
                new = bodies.global_shape(source)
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
    copies = doc.copyObject(sources, True)
    if not isinstance(copies, (list, tuple)):
        copies = [copies]
    for source, copied in zip(sources, copies):
        current = components.container_of(copied)
        if current is not None and current is not comp:
            current.removeObject(copied)
        if components.container_of(copied) is not comp:
            comp.addObject(copied)
        if components.is_component(copied):
            components.mark(copied)
        _same_labels(source, copied)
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


def _same_labels(source, copied):
    """FreeCAD numbers the copies' labels when the name is taken (Body001): they keep the
    names they have in their own design (Body1 in every component, like Fusion's)."""
    pairs = [(source, copied)]
    if components.is_component(source):
        pairs += list(
            zip(
                components.bodies_in(source.Document, source, recursive=True),
                components.bodies_in(copied.Document, copied, recursive=True),
            )
        )
        pairs += list(zip(_components_inside(source), _components_inside(copied)))
    for original, made in pairs:
        try:
            if made.Label != original.Label:
                made.Label = original.Label
        except Exception:
            pass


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
    from . import handover

    made = []
    mapping = {}  # the name of what goes -> what stands for it from now on
    for feature, source in zip(features, sources):
        old = copy_body(feature)
        label = old.Label if old is not None else source.Label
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
        if old is not None:
            mapping[old.Name] = copied
            for step in old.Group:
                if step.TypeId == "PartDesign::FeatureBase" and copied.Tip is not None:
                    mapping[step.Name] = copied.Tip
        made.append(copied)
    # its joints, sketches on its faces, drawings... go over to the body copied in, before the
    # linked copy goes (deleting a body deletes its joints: Break Link took them all)
    going = {o.Name for f in features for o in [f, copy_body(f)] if o is not None}
    going |= set(mapping)
    ties = handover.plan_ties(doc, mapping, {component.Name})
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
    component.removeProperty(LINKED_FILE)
    if LINKED_STAMP in component.PropertiesList:
        component.removeProperty(LINKED_STAMP)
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
