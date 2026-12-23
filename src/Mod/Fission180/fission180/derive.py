# SPDX-License-Identifier: LGPL-2.1-or-later
"""Derive / Insert Derive, the document side (no Qt): read another saved design, bring its
bodies, sketches, construction geometry and user parameters into this one, keep them linked
(update when the source is saved again), break the link. derive_ui.py is the dialog; the
logic without FreeCAD is derive_core.py. Spec and sources: docs/fission180/parity/misc.md.

What a Derive makes (all found again by their Fission180Type):
  Derive         an App::FeaturePython at document level: the timeline step (kind "derive").
                 SourceFile (absolute) + SourceRelative (from this design's folder),
                 SourceStamp, SourceVersion (0: the latest saved version, else the version
                 number it was derived from), Items ("body:Body001", ...), Results
                 ("key=ObjectName"), PlaceAtOrigin, LinkBroken. No proxy: nothing to load
                 but plain properties.
  derived component  an App::Part (a component, not a timeline step of its own) for a
                 ticked component of the source, with its bodies and components inside it
                 (Fusion keeps the structure); its bodies sit in it at their place in the
                 source component.
  DerivedSolid   a hidden Part::Feature holding a derived body's solid; the derived body's
                 BaseFeature (PartDesign shows it as the body's first step, hidden from the
                 timeline), so features added on the derived body follow an update.
  derived sketch a Sketcher::SketchObject with the source's curves, each fixed (Block)
  derived plane  a PartDesign::Plane / Line / Point at the source's placement
  parameter      a property of the "Parameters" VarSet in its group "Derived" (read-only in
                 Change Parameters, usable in every formula)
The source design itself is never opened: a copy of its saved file is read and thrown away,
so an open source with unsaved changes is left alone and only saved versions are derived,
as in Fusion.
"""

import os
import shutil
import uuid

import FreeCAD as App

from . import bodies, carried, lineage, log, warn
from . import derive_core as core
from . import parameters_core, parameters_text, text_core

TYPE = "Derive"
SOLID_TYPE = "DerivedSolid"
SOLID_TYPEID = "Part::Feature"
DERIVED_PROP = "Fission180Derive"  # on every derived object: the name of its Derive
PARAM_GROUP = "Derived"
WARNING = "Fission180Warning"  # the timeline shows it in yellow (timeline_ops.WARNING)
DATUM_TYPES = {
    "PartDesign::Plane": "PartDesign::Plane",
    "PartDesign::Line": "PartDesign::Line",
    "PartDesign::Point": "PartDesign::Point",
    "Part::DatumPlane": "PartDesign::Plane",
    "Part::DatumLine": "PartDesign::Line",
    "Part::DatumPoint": "PartDesign::Point",
}
PARAM_TYPES = {
    parameters_text.PROPERTY: "text",
    "App::PropertyLength": "mm",
    "App::PropertyDistance": "mm",
    "App::PropertyAngle": "deg",
    "App::PropertyFloat": "",
    "App::PropertyInteger": "",
    "App::PropertyQuantity": "",
}

DeriveError = core.DeriveError


# -- reading a source design ----------------------------------------------------------------------
def _container_place(obj):
    """The placement the component(s) around `obj` give it (identity at the root)."""
    try:
        parent = obj.getParentGeoFeatureGroup()
    except Exception:
        parent = None
    while parent is not None and parent.TypeId == "PartDesign::Body":
        try:
            parent = parent.getParentGeoFeatureGroup()
        except Exception:
            parent = None
    if parent is None:
        return App.Placement(), None
    try:
        return parent.getGlobalPlacement(), parent
    except Exception:
        return App.Placement(parent.Placement), parent


def _component_label(obj):
    _place, part = _container_place(obj)
    return part.Label if part is not None else None


def _component_key(obj):
    _place, part = _container_place(obj)
    return core.item_key("component", part.Name) if part is not None else None


def _placements(obj):
    """(where it is in the design, where it is in its own component)."""
    glob = obj.getGlobalPlacement()
    outer, _part = _container_place(obj)
    return glob, outer.inverse().multiply(glob)


def _used_up(doc):
    try:
        return set(bodies.consumed(doc))
    except Exception:
        return set()


def _value_text(value, unit):
    try:
        number = value.Value if hasattr(value, "Value") else float(value)
        text = ("%.4f" % number).rstrip("0").rstrip(".")
        return text + (" " + unit if unit else "")
    except Exception:
        return str(value)


def _component_rows(doc, rows, items):
    """The components of a source design: one row each, and their data (placement in the
    design and in the component around them, the parent, the components and bodies directly
    inside) for a Derive that keeps the structure (derive_core.expand)."""
    from . import components

    parts = components.list_components(doc)
    for part in parts:
        if getattr(part, "Fission180Timeline", True) is False and not getattr(part, DERIVED_PROP, ""):
            continue  # an instance of a pattern / paste: its original is what is derived
        parent = components.container_of(part)
        key = core.item_key("component", part.Name)
        rows.append(
            {
                "kind": "component",
                "name": part.Name,
                "label": part.Label,
                "component": parent.Label if parent is not None else None,
            }
        )
        try:
            glob = part.getGlobalPlacement()
        except Exception:
            glob = App.Placement(part.Placement)
        items[key] = {
            "label": part.Label,
            "global": glob,
            "local": App.Placement(part.Placement),
            "parent": core.item_key("component", parent.Name) if parent is not None else None,
            "children": [
                core.item_key("component", c.Name) for c in components.components_in(doc, part)
            ],
            "bodies": [
                core.item_key("body", b.Name) for b in components.present_bodies_in(doc, part)
            ],
        }


def read_doc(doc):
    """Everything a Derive can take from an open design, as plain data (shapes copied):
    {"rows": [dialog rows], "items": {key: data}, "derives": [source files of its Derives]}.
    """
    rows, items = [], {}
    try:
        _component_rows(doc, rows, items)
    except Exception as exc:
        warn("derive: the components of %s: %s" % (doc.Label, exc))
    used_up = _used_up(doc)
    for body in bodies.list_bodies(doc):
        if body.Name in used_up or getattr(body, "Fission180Timeline", True) is False:
            continue
        try:
            shape = body.Shape
            if shape.isNull() or not shape.Solids:
                continue
        except Exception:
            continue
        glob, local = _placements(body)
        key = core.item_key("body", body.Name)
        rows.append(
            {
                "kind": "body",
                "name": body.Name,
                "label": body.Label,
                "component": _component_label(body),
            }
        )
        solid = shape.copy()
        solid.Placement = App.Placement()  # the body's own frame; placed below
        solid = _without_names(solid)
        items[key] = {
            "label": body.Label,
            "shape": solid,
            "made_by": lineage.of_body(body),
            "global": glob,
            "local": local,
            "material": _material_of(body),
            "look": getattr(body, "Fission180Appearance", ""),
            "user_material": getattr(body, "Fission180UserMaterial", ""),
        }
    for obj in doc.Objects:
        if obj.TypeId == "Sketcher::SketchObject":
            if getattr(obj, "Fission180Timeline", True) is False and not getattr(
                obj, DERIVED_PROP, ""
            ):
                continue  # a helper sketch of a step (a Single Hole's): not the user's
            glob, local = _placements(obj)
            key = core.item_key("sketch", obj.Name)
            rows.append(
                {
                    "kind": "sketch",
                    "name": obj.Name,
                    "label": obj.Label,
                    "component": _component_label(obj),
                }
            )
            geos = []
            for i, geo in enumerate(obj.Geometry):
                try:
                    construction = bool(obj.getConstruction(i))
                except Exception:
                    construction = False
                try:
                    gid = obj.getGeometryId(i)
                except Exception:
                    gid = None
                geos.append((geo.copy(), construction, gid))
            # Each curve with everything FreeCAD keeps on it (obj.Geometry hands points
            # without it: an ellipse's foci and a B-spline's knots lost their role), and the
            # constraints that tie those helper curves to their ellipse or B-spline.
            try:
                facades = list(obj.GeometryFacadeList)
            except Exception:
                facades = None
            internal = [c for c in obj.Constraints if c.Type == "InternalAlignment"]
            items[key] = {
                "label": obj.Label,
                "in": _component_key(obj),
                "geometry": geos,
                "facades": facades,
                "internal": internal,
                "global": glob,
                "local": local,
            }
        elif obj.TypeId in DATUM_TYPES:
            if getattr(obj, "Fission180Timeline", True) is False and not getattr(
                obj, DERIVED_PROP, ""
            ):
                continue
            glob, local = _placements(obj)
            key = core.item_key("construction", obj.Name)
            rows.append(
                {
                    "kind": "construction",
                    "name": obj.Name,
                    "label": obj.Label,
                    "component": _component_label(obj),
                }
            )
            items[key] = {
                "label": obj.Label,
                "in": _component_key(obj),
                "type": DATUM_TYPES[obj.TypeId],
                "global": glob,
                "local": local,
            }
    for row in _parameter_rows(doc):
        key = core.item_key("parameter", row["name"])
        rows.append(
            {
                "kind": "parameter",
                "name": row["name"],
                "label": parameters_core.display_name(row["name"]),
                "component": None,
                "value_text": _value_text(row["value"], row["unit"]),
            }
        )
        items[key] = row
    derives = []
    for master in masters(doc):
        derives.append(master.SourceFile)
    return {"rows": rows, "items": items, "derives": derives}


def _without_names(shape):
    """The solids of a body as FreeCAD has them from a file: its elements go by number."""
    import Part

    return Part.Compound([Part.Solid(one) for one in shape.Solids])


def _parameter_rows(doc):
    """The design's own and derived parameters: [{name, type_id, unit, value, comment}]."""
    from . import parameters

    container = doc.getObject("Parameters")
    if container is None or container.TypeId != "App::VarSet":
        return []
    found = []
    former = {}
    for was, now in parameters.former_names(doc).items():
        former.setdefault(parameters_core.prop_name(now), []).append(parameters_core.prop_name(was))
    for name in container.PropertiesList:
        group = container.getGroupOfProperty(name)
        if group not in ("Parameters", PARAM_GROUP, parameters_text.TEXT_GROUP):
            continue
        type_id = container.getTypeIdOfProperty(name)
        if type_id not in PARAM_TYPES:
            continue
        shown = parameters_core.display_name(name)
        value = getattr(container, name)
        if type_id == parameters_text.PROPERTY:  # (what it says there, in this design's quotes)
            value = text_core.literal(parameters_text.value(doc, shown))
        found.append(
            {
                "name": name,
                "type_id": type_id,
                "unit": PARAM_TYPES[type_id],
                "shown_in": parameters.unit_of_parameter(doc, shown),
                "value": value,
                "comment": parameters.comment_of(container, name),
                "former": former.get(name, []),
            }
        )
    return found


def _material_of(body):
    try:
        return body.ShapeMaterial
    except Exception:
        return None


class _Copy:
    """A copy of a saved design opened hidden and read, then closed and removed again."""

    def __init__(self, path):
        self.path = path
        self.copy = None
        self.doc = None
        self.active = None
        self.folder = None  # a temporary folder made for the copy (removed with it)

    def __enter__(self):
        if not self.path or not os.path.isfile(self.path):
            raise DeriveError("The design %s was not found." % (self.path or "(none)"))
        self.active = App.ActiveDocument.Name if App.ActiveDocument else None
        token = uuid.uuid4().hex[:12]
        folder = os.path.dirname(os.path.abspath(self.path))
        self.copy = core.copy_name(folder, token)
        try:
            self._write(self.copy)
        except OSError:
            import tempfile

            # A folder that cannot be written (a read-only share): a temporary folder.
            self.folder = tempfile.mkdtemp(prefix="fission180-derive-")
            self.copy = core.copy_name(self.folder, token)
            self._write(self.copy)
        try:
            self.doc = App.openDocument(self.copy, True)  # hidden: no tab of its own
        except Exception as exc:
            self._remove_file()
            raise DeriveError(
                "%s could not be read: %s" % (core.design_name(self.path), exc)
            ) from exc
        return self.doc

    def _write(self, target):
        """The copy itself (configurations.py: of a design as it is in memory)."""
        shutil.copyfile(self.path, target)

    def __exit__(self, *exc):
        try:
            if self.doc is not None and self.doc.Name in App.listDocuments():
                App.closeDocument(self.doc.Name)
        except Exception as error:
            warn("derive: closing the copy of %s: %s" % (core.design_name(self.path), error))
        self._remove_file()
        if self.active and self.active in App.listDocuments():
            try:
                App.setActiveDocument(self.active)
                if App.GuiUp:
                    import FreeCADGui as Gui

                    Gui.setActiveDocument(self.active)
            except Exception:
                pass
        return False

    def _remove_file(self):
        try:
            if self.copy and os.path.isfile(self.copy):
                os.remove(self.copy)
        except OSError:
            pass
        if self.folder:
            shutil.rmtree(self.folder, ignore_errors=True)


def read_source(path, version_file=None, version=0):
    """What a saved design offers to derive (see read_doc), read from a copy of its file,
    plus "stamp" (the file read), "path" and "version". `version_file`: an older saved
    version of the design (extracted from its versions) to read instead, `version` its
    number; the stamp is then that version's, so the Derive shows that a newer one exists."""
    source = version_file or path
    with _Copy(source) as doc:
        data = read_doc(doc)
    data["stamp"] = core.file_stamp(source)
    data["path"] = os.path.abspath(path)
    data["name"] = core.design_name(path)
    data["version"] = int(version or 0) if version_file else 0
    return data


# -- the Derive step ------------------------------------------------------------------------------
def is_derive(obj):
    return bodies.kind(obj) == TYPE


def masters(doc):
    # every Derive is an App::FeaturePython (make_master): only those are asked, not every
    # object of the design (the same list, in the same document order)
    if doc is None:
        return []
    return [o for o in doc.findObjects("App::FeaturePython") if is_derive(o)]


def derived_from(obj):
    """The Derive that made `obj` (a derived body, sketch, plane or solid), or None."""
    try:
        name = getattr(obj, DERIVED_PROP, "")
    except Exception:
        return None
    if not name:
        return None
    master = obj.Document.getObject(name)
    return master if is_derive(master) else None


def _add(obj, kind, name, doc, hidden=True):
    bodies.add_prop(obj, kind, name, "Derive", doc, hidden)


def make_master(doc, source_path, label=None):
    master = doc.addObject("App::FeaturePython", "Derive")
    bodies.mark(master, TYPE)
    _add(master, "App::PropertyString", "SourceFile", "The source design (absolute path)", False)
    _add(master, "App::PropertyString", "SourceRelative", "The source from this design's folder")
    _add(master, "App::PropertyString", "SourceName", "The source design's name", False)
    _add(master, "App::PropertyString", "SourceStamp", "The source file as last read")
    _add(master, "App::PropertyStringList", "Items", "What is derived (kind:name)")
    _add(master, "App::PropertyStringList", "Results", "What each item became (key=Name)")
    _add(master, "App::PropertyStringList", "ItemLabels", "The items' names in the source")
    _add(master, "App::PropertyBool", "PlaceAtOrigin", "At their component's origin", False)
    _add(master, "App::PropertyBool", "LinkBroken", "No longer follows the source", False)
    _add_version(master)
    master.SourceFile = os.path.abspath(source_path)
    master.SourceName = core.design_name(source_path)
    set_relative(master)
    if label:
        master.Label = label
    return master


def _add_version(master):
    if "SourceVersion" not in master.PropertiesList:
        _add(
            master,
            "App::PropertyInteger",
            "SourceVersion",
            "The source's version it was derived from (0: the latest)",
            False,
        )


def version_of(master):
    """The source version a Derive uses (0: the latest saved one)."""
    return int(getattr(master, "SourceVersion", 0) or 0)


def set_relative(master, design_file=None):
    """SourceRelative from the design's file (none yet for a design never saved)."""
    design_file = design_file if design_file is not None else master.Document.FileName
    if not design_file:
        return
    try:
        rel = os.path.relpath(
            os.path.abspath(master.SourceFile), os.path.dirname(os.path.abspath(design_file))
        ).replace(os.sep, "/")
    except ValueError:
        rel = ""  # another drive (Windows): only the absolute path
    if master.SourceRelative != rel:
        master.SourceRelative = rel


def source_path(master):
    """The source file this Derive reads now (relative path first), or None."""
    return core.resolve_source(master.Document.FileName, master.SourceRelative, master.SourceFile)


def state(master, refresh=True):
    """derive_core's UP_TO_DATE / NEWER / MISSING / BROKEN for a Derive. A copied, unchanged
    source refreshes the stored stamp (refresh=True) and counts as up to date."""
    if getattr(master, "LinkBroken", False):
        return core.BROKEN
    path = source_path(master)
    if path is None:
        return core.MISSING
    try:
        st = os.stat(path)
    except OSError:
        return core.MISSING
    result, fresh = core.compare_stamp(
        master.SourceStamp,
        st.st_mtime,
        st.st_size,
        lambda: core.file_digest_cached(path, st.st_mtime, st.st_size),
    )
    if fresh and refresh:
        try:
            master.SourceStamp = fresh
        except Exception:
            pass
    return result


def set_warning(obj, text):
    """The timeline's yellow note on the Derive (never saved: it is found again on open)."""
    if WARNING not in obj.PropertiesList:
        if not text:
            return
        obj.addProperty("App::PropertyString", WARNING, "Derive", "Why the timeline warns", 4 | 2)
        try:  # a note, not a change of the design: no "unsaved" star for it
            obj.setPropertyStatus(WARNING, ["NoModify"])
        except Exception:
            pass
    if getattr(obj, WARNING) != text:
        setattr(obj, WARNING, text)


# -- building what is derived --------------------------------------------------------------------
def _place_for(data, at_origin):
    return data["local"] if at_origin else data["global"]


def _mark_derived(obj, master):
    _add(obj, "App::PropertyString", DERIVED_PROP, "The Derive that made it")
    setattr(obj, DERIVED_PROP, master.Name)


def _new_body(doc, label, component):
    body = doc.addObject("PartDesign::Body", "Body")
    if component is not None:
        component.addObject(body)
    body.Label = label
    return body


def _solid_shape(data, at_origin):
    """The derived solid in design coordinates, its placement baked into the geometry
    (PartDesign's base feature drops a shape's own placement).

    It comes without the names FreeCAD gave its elements in the source (read_doc): they are written
    in codes of that design ("#16e"), which are other names in this one. A pick on a derived face was
    told by another sketch's curve here, and after an update FreeCAD could follow it to any face
    (2026-12-23). What made each face is kept in words instead (_keep_origins)."""
    shape = data["shape"].copy()
    place = _place_for(data, at_origin)
    if not place.isIdentity():
        shape.transformShape(place.toMatrix(), True)
    return shape


def _build_body(master, data, component, structured=False):
    """A derived body (in `component`). structured: it lies in a derived component, at
    its place in its source component (the component carries the rest of the placement)."""
    doc = master.Document
    holder = doc.addObject(SOLID_TYPEID, "DerivedSolid")
    bodies.mark(holder, SOLID_TYPE)
    bodies.hide_from_timeline(holder)
    _mark_derived(holder, master)
    holder.Shape = _solid_shape(data, True if structured else master.PlaceAtOrigin)
    _keep_origins(holder, data)
    body = _new_body(doc, data["label"], component)
    _mark_derived(body, master)
    body.BaseFeature = holder
    for obj in body.Group:
        if obj.TypeId == "PartDesign::FeatureBase":
            bodies.hide_from_timeline(obj)
            _mark_derived(obj, master)
    _copy_look(body, data)
    if App.GuiUp:
        try:
            holder.ViewObject.Visibility = False
        except Exception:
            pass
    return body


def _keep_origins(holder, data):
    """What drew each face in the source design, so that a round, a sketch, a hole made on it here
    stays on it when the source is changed (carried.py)."""
    prop = carried.MADE_BY
    bodies.add_prop(holder, "App::PropertyStringList", prop, "Derive", "What made its faces", True)
    setattr(holder, prop, list(data.get("made_by") or ()))


def _copy_look(body, data):
    if data.get("material") is not None:
        try:
            body.ShapeMaterial = data["material"]
        except Exception:
            pass
    for prop, text in (
        ("Fission180Appearance", data.get("look")),
        ("Fission180UserMaterial", data.get("user_material")),  # material.USER_PROP
    ):
        if not text and prop not in body.PropertiesList:
            continue
        try:
            bodies.add_prop(body, "App::PropertyString", prop, "Base", "", True)
            if getattr(body, prop) != (text or ""):
                setattr(body, prop, text or "")
        except Exception:
            pass


def _fill_sketch(sketch, data):
    """The derived sketch's curves: the source's, fixed (Block). Each curve keeps what
    FreeCAD keeps on its source curve: its geometry id (an update deletes and adds every
    curve; later steps and references name the ids), its construction flag, and the role of
    an ellipse's or B-spline's helper curves (axes, foci, poles, knots), which stay tied to
    their curve by the source's InternalAlignment constraints."""
    import Sketcher

    if sketch.GeometryCount:
        sketch.deleteAllGeometry()
    facades = data.get("facades")
    if facades and len(facades) == len(data["geometry"]) and _set_facades(sketch, facades):
        for index, item in enumerate(data["geometry"]):
            if not item[1]:
                try:
                    sketch.addConstraint(Sketcher.Constraint("Block", index))
                except Exception:
                    pass
        for constraint in data.get("internal") or []:
            try:
                sketch.addConstraint(constraint)
            except Exception as exc:
                warn("derive: %s: a helper curve is not tied (%s)" % (sketch.Label, exc))
        return
    ids = []
    for item in data["geometry"]:
        geo, construction = item[0], item[1]
        index = sketch.addGeometry(geo.copy(), construction)
        if len(item) > 2 and item[2] is not None:
            ids.append((index, item[2]))
        if not construction:
            try:
                sketch.addConstraint(Sketcher.Constraint("Block", index))
            except Exception:
                pass
    if ids:
        try:
            sketch.setGeometryIds(ids)
        except Exception as exc:
            warn("derive: %s keeps new curve ids (%s)" % (sketch.Label, exc))


def _set_facades(sketch, facades):
    """The source's curves into the (empty) derived sketch with every extension (id,
    construction, internal role, layers); the blocked state comes from the Block
    constraints added after. False when it did not work (the caller adds them plainly)."""
    try:
        for facade in facades:
            if facade.Blocked:
                facade.Blocked = False
        sketch.GeometryFacadeList = facades
        return len(sketch.Geometry) == len(facades)
    except Exception as exc:
        log("derive: %s: curves added one by one (%s)" % (sketch.Label, exc))
        try:
            if sketch.GeometryCount:
                sketch.deleteAllGeometry()
        except Exception:
            pass
        return False


def _put_steps(master, items, made):
    """The derived sketches and planes where they belong once the components are placed: with
    their own component derived too, where they are in it (they counted from the design's origin
    although the body that holds them had moved with its component, 2026-12-22)."""
    doc = master.Document
    for key, name in made.items():
        kind, _name = core.parse_item(key)
        item = items.get(key)
        obj = doc.getObject(name) if kind in ("sketch", "construction") else None
        if item is None or obj is None:
            continue
        body = obj.getParentGeoFeatureGroup()
        part = doc.getObject(made.get(item.get("in") or "", ""))
        if part is not None:
            place = part.getGlobalPlacement().multiply(item["local"])
        elif body is not None and _in_derived_component(master, body):
            place = _place_for(item, master.PlaceAtOrigin)
        else:
            obj.Placement = _place_for(item, master.PlaceAtOrigin)
            continue
        if body is not None:
            place = body.getGlobalPlacement().inverse().multiply(place)
        obj.Placement = place


def _build_sketch(master, data, body):
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.Label = data["label"]
    try:
        sketch.MapMode = "Deactivated"
    except Exception:
        pass
    sketch.Placement = _place_for(data, master.PlaceAtOrigin)
    _fill_sketch(sketch, data)
    _mark_derived(sketch, master)
    bodies.hide_from_timeline(sketch)
    return sketch


def _build_datum(master, data, body):
    datum = body.newObject(data["type"], data["type"].split("::")[1])
    datum.Label = data["label"]
    try:
        datum.MapMode = "Deactivated"
    except Exception:
        pass
    datum.Placement = _place_for(data, master.PlaceAtOrigin)
    _mark_derived(datum, master)
    bodies.hide_from_timeline(datum)
    return datum


def _params(doc, create=False):
    from . import parameters

    return parameters.container(doc, create=create)


def _build_parameter(master, data):
    doc = master.Document
    container = _params(doc, create=True)
    taken = set(container.PropertiesList)
    name = core.unique_name(data["name"], taken)
    note = "Derived from %s" % master.SourceName
    if data.get("comment"):
        note += ": " + data["comment"]
    container.addProperty(data["type_id"], name, PARAM_GROUP, note)
    setattr(container, name, data["value"])
    try:
        container.setPropertyStatus(name, ["ReadOnly"])
    except Exception:
        pass
    _show_in(doc, name, data)
    return name


def _show_in(doc, name, data):
    """A parameter in inches there is one in inches here."""
    from . import parameters

    unit, name = data.get("shown_in"), parameters_core.display_name(name)
    if parameters_core.PARAMETER_UNITS.get(unit) and parameters.unit_of_parameter(doc, name) != unit:
        held = getattr(parameters.container(doc), parameters.UNITS_PROP, None) or {}
        parameters._remember(
            doc, parameters.UNITS_PROP, "App::PropertyMap", dict(held, **{name: unit})
        )


def _target_body(doc, made_bodies, target_body, component):
    if target_body is not None and bodies.alive(target_body):
        return target_body
    if made_bodies:
        return made_bodies[0]
    body = _new_body(doc, "Body1", component)
    return body


def _component_place(master, data, key, inside, destination):
    """Where a derived component goes in the component that holds it: inside another derived
    component at its place in its source parent; at the top in the design where it is in the
    source (or at the destination's origin with Place Objects At Origin)."""
    item = data["items"][key]
    if key in inside:
        return App.Placement(item["local"])
    if master.PlaceAtOrigin:
        return App.Placement()
    outer = App.Placement()
    if destination is not None:
        try:
            outer = destination.getGlobalPlacement()
        except Exception:
            outer = App.Placement(destination.Placement)
    return outer.inverse().multiply(item["global"])


def _build_components(master, data, keys, component, made, skip=()):
    """The derived components of the ticked components (and of those inside them), with
    their bodies (derive_core.expand). Fills `made` {key: name}; returns the bodies made.
    `skip`: keys not to make (made before: an update does not bring back what was deleted)."""
    from . import components

    doc = master.Document
    comps, inside, _flat = core.expand(keys, data["items"])
    made_bodies = []
    for key in comps:
        if key in skip or (key in made and doc.getObject(made[key]) is not None):
            continue
        parent = doc.getObject(made.get(inside.get(key), "")) if key in inside else component
        part = components.new_component(doc, data["items"][key]["label"], parent)
        bodies.hide_from_timeline(part)  # the Derive is the step (Fusion: one Derive step)
        _mark_derived(part, master)
        part.Placement = _component_place(master, data, key, inside, parent)
        made[key] = part.Name
    for key, owner in inside.items():
        if core.parse_item(key)[0] != "body" or key in made or key in skip:
            continue
        part = doc.getObject(made.get(owner, ""))
        if part is None:
            continue
        body = _build_body(master, data["items"][key], part, structured=True)
        made[key] = body.Name
        made_bodies.append(body)
    return made_bodies


def build(master, data, keys, target_body=None, component=None):
    """Make the derived objects of `keys` (item keys) from read_source() data. Returns the
    {key: object name} of what was made. `target_body`: the body that holds derived sketches
    and planes (the active one); `component`: where derived bodies go (None: the root). A
    ticked component comes with its structure (derived components holding their bodies)."""
    doc = master.Document
    made = {}
    labels = list(master.ItemLabels)
    _comps, inside, flat = core.expand(keys, data["items"])
    made_bodies = _build_components(master, data, keys, component, made)
    for key in flat:
        kind, _name = core.parse_item(key)
        if kind == "body" and key in data["items"]:
            body = _build_body(master, data["items"][key], component)
            made[key] = body.Name
            made_bodies.append(body)
    holder = None
    for key in flat:
        kind, _name = core.parse_item(key)
        item = data["items"].get(key)
        if item is None:
            continue
        if kind in ("sketch", "construction"):
            if holder is None:
                holder = _target_body(doc, made_bodies, target_body, component)
            obj = (_build_sketch if kind == "sketch" else _build_datum)(master, item, holder)
            made[key] = obj.Name
        elif kind == "parameter":
            made[key] = _build_parameter(master, item)
    for key in list(keys) + [k for k in inside if k not in keys]:
        item = data["items"].get(key)
        if item is not None:
            labels.append("%s=%s" % (key, item.get("label") or item.get("name") or ""))
    results = core.result_map(master.Results)
    results.update(made)
    master.Results = core.result_entries(results)
    _put_steps(master, data["items"], results)
    current = list(master.Items)
    master.Items = current + [k for k in keys if k not in current]
    master.ItemLabels = sorted(set(labels))
    return made


def derive(doc, source, keys, place_at_origin=False, target_body=None, component=None):
    """A new Derive in `doc` from `source` (read_source() data) with these item keys. No
    transaction of its own. Returns the Derive."""
    keys = [k for k in keys if k in source["items"]]
    if not keys:
        raise DeriveError("Tick at least one body, sketch, construction object or parameter.")
    master = make_master(doc, source["path"])
    master.PlaceAtOrigin = bool(place_at_origin)
    master.SourceStamp = source["stamp"]
    master.SourceVersion = int(source.get("version", 0) or 0)
    build(master, source, keys, target_body, component)
    log("derived %s from %s into %s" % (core.summary(keys), source["name"], doc.Label or doc.Name))
    return master


# -- results ---------------------------------------------------------------------------------------
def results(master):
    """{item key: object or parameter name} of what still exists."""
    doc = master.Document
    found = {}
    container = _params(doc)
    for key, name in core.result_map(master.Results).items():
        kind, _n = core.parse_item(key)
        if kind == "parameter":
            if container is not None and name in container.PropertiesList:
                found[key] = name
        elif doc.getObject(name) is not None:
            found[key] = name
    return found


def result_bodies(master):
    doc = master.Document
    out = []
    for key, name in results(master).items():
        if core.parse_item(key)[0] == "body":
            body = doc.getObject(name)
            if body is not None:
                out.append(body)
    return out


def result_steps(master):
    """The derived sketches and planes (they live in bodies)."""
    doc = master.Document
    out = []
    for key, name in results(master).items():
        if core.parse_item(key)[0] in ("sketch", "construction"):
            obj = doc.getObject(name)
            if obj is not None:
                out.append(obj)
    return out


def result_components(master):
    """The derived components (App::Part) of a Derive, parents before what is inside them."""
    doc = master.Document
    out = []
    for key, name in results(master).items():
        if core.parse_item(key)[0] == "component":
            part = doc.getObject(name)
            if part is not None:
                out.append(part)
    return sorted(out, key=lambda o: o.ID)


def _in_derived_component(master, body):
    """True when a derived body lies in one of this Derive's components (its solid then
    sits at its place in its source component)."""
    try:
        from . import components

        part = components.container_of(body)
        return part is not None and getattr(part, DERIVED_PROP, "") == master.Name
    except Exception:
        return False


def result_parameters(master):
    return [n for k, n in results(master).items() if core.parse_item(k)[0] == "parameter"]


def orphan_solids(doc):
    """Hidden solids of derived bodies that are gone (deleted with their body)."""
    used = set()
    for body in bodies.list_bodies(doc):
        base = getattr(body, "BaseFeature", None)
        if base is not None:
            used.add(base.Name)
    return [o for o in doc.Objects if bodies.kind(o) == SOLID_TYPE and o.Name not in used]


def _solid_holder(body):
    base = getattr(body, "BaseFeature", None)
    return base if bodies.kind(base) == SOLID_TYPE else None


# -- update ----------------------------------------------------------------------------------------
def _follow_renames(master, data):
    """A parameter its design gave another name is the same one: the Derive lists it under the
    new name, and it is called that here too (when that name is free)."""
    from . import parameters

    doc, items = master.Document, data["items"]
    now = {
        core.item_key("parameter", was): key
        for key, item in items.items()
        if core.parse_item(key)[0] == "parameter"
        for was in item.get("former", ())
    }
    moved = {k: now[k] for k in master.Items if k not in items and now.get(k) not in (None, *master.Items)}
    if not moved:
        return
    made, labels = core.result_map(master.Results), core.result_map(master.ItemLabels)
    for old, new in moved.items():
        name, wanted = made.pop(old, None), core.parse_item(new)[1]
        shown = parameters_core.display_name
        if name is not None:
            if name in _params(doc).PropertiesList and name == core.parse_item(old)[1]:
                if parameters.rename_derived(doc, shown(name), shown(wanted)):
                    name = wanted
            made[new] = name
        if old in labels:
            labels.pop(old)
            labels[new] = shown(wanted)
        log("%s: %s is now %s" % (master.Label, core.parse_item(old)[1], wanted))
    master.Items = [moved.get(k, k) for k in master.Items]
    master.Results = core.result_entries(made)
    master.ItemLabels = core.result_entries(labels)


def update(master, data=None):
    """Bring the source's saved changes in. Returns the item keys no longer in the source
    (they keep their last shape). No transaction of its own."""
    if master.LinkBroken:
        raise DeriveError("The link to %s was broken: it no longer updates." % master.SourceName)
    if data is None:
        path = source_path(master)
        if path is None:
            raise DeriveError(core.state_words(core.MISSING, master.SourceName))
        data = read_source(path)
    doc = master.Document
    _follow_renames(master, data)
    made = results(master)
    gone = []
    container = _params(doc)
    ever = core.result_map(master.Results)  # what was ever made (deleted ones stay deleted)
    comps, inside, _flat = core.expand(master.Items, data["items"])
    new = [k for k in comps + list(inside) if k not in ever]
    if new:  # a ticked component got more bodies or components in the source: made now
        destination = None
        for key in comps:
            if key not in inside and key in made:
                destination = components_parent(doc.getObject(made[key]))
                break
        fresh = dict(made)
        _build_components(master, data, master.Items, destination, fresh, skip=set(ever))
        mapping = core.result_map(master.Results)
        mapping.update({k: v for k, v in fresh.items() if k in new})
        master.Results = core.result_entries(mapping)
        made = results(master)
    implied = [k for k in dict.fromkeys(comps + list(inside)) if k not in master.Items]
    for key in list(master.Items) + implied:
        kind, _name = core.parse_item(key)
        item = data["items"].get(key)
        if item is None:
            if key in master.Items:
                gone.append(key)
            continue
        name = made.get(key)
        if name is None:
            continue  # deleted in this design: not brought back
        if kind == "component":
            part = doc.getObject(name)
            if part is not None:
                part.Placement = _component_place(
                    master, data, key, inside, components_parent(part)
                )
        elif kind == "body":
            body = doc.getObject(name)
            holder = _solid_holder(body) if body is not None else None
            if holder is not None:
                structured = key in inside or _in_derived_component(master, body)
                holder.Shape = _solid_shape(item, True if structured else master.PlaceAtOrigin)
                _keep_origins(holder, item)
                holder.touch()
                _copy_look(body, item)
        elif kind == "sketch":
            sketch = doc.getObject(name)
            if sketch is not None:
                _fill_sketch(sketch, item)
        elif kind == "parameter" and container is not None:
            try:
                if getattr(container, name) != item["value"]:
                    setattr(container, name, item["value"])
                _show_in(doc, name, item)
            except Exception as exc:
                warn("derive: parameter %s: %s" % (name, exc))
    _put_steps(master, data["items"], made)
    master.SourceStamp = data["stamp"]
    _add_version(master)
    master.SourceVersion = int(data.get("version", 0) or 0)
    if data.get("path"):
        master.SourceFile = data["path"]
        set_relative(master)
    set_warning(master, _gone_words(master, gone))
    log("%s updated from %s" % (master.Label, master.SourceName))
    return gone


def components_parent(part):
    """The component a derived component sits in (None: the root)."""
    try:
        from . import components

        return components.container_of(part) if part is not None else None
    except Exception:
        return None


def _gone_words(master, gone):
    if not gone:
        return ""
    labels = core.result_map(master.ItemLabels)
    names = [labels.get(k) or core.parse_item(k)[1] for k in gone]
    return "%s no longer has %s: kept as %s last was." % (
        master.SourceName,
        ", ".join(names),
        "it" if len(names) == 1 else "they",
    )


def set_place_at_origin(master, on, data):
    """Place Objects At Origin changed in the edit dialog: everything placed again."""
    if bool(master.PlaceAtOrigin) == bool(on):
        return
    master.PlaceAtOrigin = bool(on)
    doc = master.Document
    _comps, inside, _flat = core.expand(master.Items, data["items"])
    for key, name in results(master).items():
        kind, _n = core.parse_item(key)
        item = data["items"].get(key)
        obj = doc.getObject(name) if kind != "parameter" else None
        if item is None or obj is None:
            continue
        if kind == "component":
            obj.Placement = _component_place(master, data, key, inside, components_parent(obj))
        elif kind == "body" and (key in inside or _in_derived_component(master, obj)):
            continue  # it sits in its derived component, which moved
        elif kind == "body":
            holder = _solid_holder(obj)
            if holder is not None:
                holder.Shape = _solid_shape(item, master.PlaceAtOrigin)
    _put_steps(master, data["items"], results(master))


def remove_items(master, keys):
    """Take items out of a Derive (unticked in the edit dialog): their objects go, the steps
    built on them keep working where they can (delete.py). No transaction of its own."""
    from . import delete

    doc = master.Document
    made = results(master)
    body_objs, step_objs, params, parts = [], [], [], []
    # an unticked component takes what lies in it along (unless still ticked on its own)
    from . import components

    gone_parts = {made[k] for k in keys if core.parse_item(k)[0] == "component" and k in made}
    expanded = list(keys)
    for key, name in made.items():
        if key in expanded or key in master.Items:
            continue
        obj = doc.getObject(name)
        if obj is not None and any(a.Name in gone_parts for a in components.ancestors(obj)):
            expanded.append(key)
    for key in expanded:
        name = made.get(key)
        kind, _n = core.parse_item(key)
        if name is None:
            continue
        if kind == "parameter":
            params.append(name)
        elif kind == "body":
            body_objs.append(doc.getObject(name))
        elif kind == "component":
            parts.append(doc.getObject(name))
        else:
            step_objs.append(doc.getObject(name))
    if step_objs:
        delete.delete_steps(doc, [o for o in step_objs if o is not None])
    if body_objs:
        remove_bodies(doc, [b for b in body_objs if b is not None])
    _remove_components(doc, [p for p in parts if p is not None])
    _remove_parameters(doc, params)
    mapping = core.result_map(master.Results)
    for key in expanded:
        mapping.pop(key, None)
    master.Results = core.result_entries(mapping)
    master.Items = [k for k in master.Items if k not in keys]


def _remove_components(doc, parts):
    """Derived components (their bodies are gone already): the outermost ones are removed
    with what is still in them."""
    from . import components

    names = {p.Name for p in parts}
    for part in parts:
        if not bodies.alive(part):
            continue
        if any(a.Name in names for a in components.ancestors(part)):
            continue  # goes with the component around it
        try:
            components.remove(doc, part, _top=False)
        except Exception as exc:
            warn("derive: component %s stays: %s" % (part.Label, exc))


def remove_bodies(doc, targets):
    """Derived bodies with their hidden solid holders."""
    from . import delete

    holders = [_solid_holder(b) for b in targets]
    delete.delete_bodies(doc, targets)
    for holder in holders:
        if holder is not None and bodies.alive(holder):
            try:
                doc.removeObject(holder.Name)
            except Exception:
                pass


def _remove_parameters(doc, names):
    container = _params(doc)
    if container is None:
        return
    for name in names:
        if name in container.PropertiesList:
            try:
                container.setPropertyStatus(name, ["-ReadOnly"])
            except Exception:
                pass
            try:
                from . import parameters, parameters_core

                parameters.keep_values_without(doc, parameters_core.display_name(name))
                container.removeProperty(name)
            except Exception as exc:
                warn("derive: parameter %s stays: %s" % (name, exc))


def remove_master_parts(master):
    """What goes with a deleted Derive (delete.py): its parameters and its components (their
    bodies are gone by then). Its bodies, sketches and planes are taken by
    delete.extra_steps / its step list."""
    _remove_parameters(master.Document, result_parameters(master))
    _remove_components(master.Document, result_components(master))


def break_link(master):
    """Fusion's Break Link: the derived objects stay as they are and never update again;
    the derived parameters become ordinary user parameters. No transaction of its own."""
    if master.LinkBroken:
        return False
    container = _params(master.Document)
    for name in result_parameters(master):
        if container is None:
            break
        try:
            container.setPropertyStatus(name, ["-ReadOnly"])
        except Exception:
            pass
        try:
            texts = container.getTypeIdOfProperty(name) == parameters_text.PROPERTY
            container.setGroupOfProperty(name, parameters_text.TEXT_GROUP if texts else "Parameters")
        except Exception as exc:
            warn("derive: parameter %s: %s" % (name, exc))
    master.LinkBroken = True
    set_warning(master, "")
    log("%s: link to %s broken" % (master.Label, master.SourceName))
    return True


def sources_of_file(path):
    """The source files a saved design's own Derives read (for the loop check), without
    opening it: read from the copy only when it has a Derive at all."""
    try:
        import zipfile

        with zipfile.ZipFile(path) as zf:
            xml = zf.read("Document.xml").decode("utf-8", "replace")
    except Exception:
        return []
    if "SourceFile" not in xml:
        return []
    import re

    from xml.sax.saxutils import unescape

    found = []
    for match in re.finditer(
        r'<Property name="SourceFile" type="App::PropertyString"[^>]*>\s*<String value="([^"]*)"',
        xml,
    ):
        found.append(unescape(match.group(1), {"&quot;": '"', "&apos;": "'"}))
    return found


def check(doc_file, source):
    """Refuse a derive that loops (DeriveError): the source, or a design it derives from
    (at any depth), derives from this design."""
    feeding, seen, todo = [], set(), [source]
    while todo and len(seen) < 200:
        path = todo.pop()
        norm = os.path.normcase(os.path.normpath(os.path.abspath(path)))
        if norm in seen:
            continue
        seen.add(norm)
        found = sources_of_file(path)
        feeding.extend(found)
        todo.extend(found)
    core.check_cycle(doc_file, source, feeding)
