# SPDX-License-Identifier: LGPL-2.1-or-later
"""The mesh bodies of a component (a lattice, a tessellated or inserted body) in its linked copies: Paste,
a pattern or a mirror of components. A solid body's copy is an instances.InstanceCopy with a body of its
own; a mesh body's is one MeshCopy, which holds the original's triangles where the copy stands. No Qt.

sync(doc) keeps them in line: one MeshCopy in each linked copy for every mesh body the original has now. A
mesh body's newest step is the body (mesh.py), so a copy is given the new one as its Source when a step is
added, taken away, suppressed or rolled back. timeline_ops.recompute, the mesh dialogs' OK and the
window's watch (instances._Watch) call it."""

import FreeCAD as App

from . import bodies, components, log, warn
from .i18n import tr

COPY = "MeshInstanceCopy"
OBJECT = "Mesh::FeaturePython"


def is_copy(obj):
    try:
        return getattr(obj, "Fission180Type", "") == COPY
    except Exception:
        return False


def original(obj):
    """The mesh body a linked copy repeats (through copies of copies); any other object: itself."""
    for _depth in range(20):
        source = getattr(obj, "Source", None) if is_copy(obj) else None
        if source is None:
            break
        obj = source
    return obj


def copies_of(part):
    """The mesh copies in a linked copy of a component, those in the components nested in it too."""
    from . import instances

    found = []
    for obj in list(getattr(part, "Group", [])):
        if is_copy(obj):
            found.append(obj)
        elif instances.is_nested_holder(obj):
            found += copies_of(obj)
    return found


def meshes_in(source, ends=None):
    """The mesh bodies a linked copy of `source` repeats: its own, and the copies in occurrences nested
    in it. `ends`: mesh.mesh_bodies(doc), when known."""
    from . import instances, mesh

    if source is None:
        return []
    ends = mesh.mesh_bodies(source.Document) if ends is None else ends
    return [m for m in ends if components.is_inside(m, source)
            and (not is_copy(m) or instances._nested_copy(m, source))]


def missing(part):
    """The mesh bodies of the original that this linked copy does not have."""
    from . import instances

    source = instances.source_of(part) if instances.is_instance(part) else None
    if source is None:
        return []
    have = {c.Source.Name for c in copies_of(part) if c.Source is not None and c.Mesh.CountFacets}
    return [m for m in meshes_in(source) if m.Name not in have and m.Mesh.CountFacets]


# -- where a copy stands ---------------------------------------------------------------------------
def _carry(obj):
    """The matrix from the design to the copy's component: a point of the original as it stands, to the same
    point of the copy. None: about to be removed (its pattern has fewer copies now)."""
    pattern, root = obj.Pattern, obj.Root
    if pattern is None:
        return (root.getGlobalPlacement().inverse() if root is not None else App.Placement()).toMatrix()
    from . import component_pattern, mirrored_part

    moves = list(getattr(pattern, "Moves", []) or [])
    if obj.Index >= len(moves):
        return None
    out = moves[obj.Index].toMatrix()
    shift = component_pattern.seed_shift(pattern, root)
    if shift is not None:
        out = out.multiply(shift.toMatrix())
    plane = component_pattern.mirror_plane(pattern)
    if plane is not None:
        out = mirrored_part._reflection(*plane).multiply(out)
    from . import mesh

    return mesh.container_placement(obj).inverse().toMatrix().multiply(out)


class MeshCopy:
    """Saved in files as "fission180.mesh_copies.MeshCopy": keep the name and the properties."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Instance", doc)

        # no-tr: begin (written into the design)
        add("App::PropertyLinkGlobal", "Source", "The mesh body this repeats")
        add("App::PropertyLinkGlobal", "Root", "The component the body belongs to")
        add("App::PropertyLinkGlobal", "Pattern", "The pattern that places this copy")
        add("App::PropertyInteger", "Index", "Which copy of the pattern")
        add("App::PropertyIntegerList", "FaceGroups", "The face group of each triangle")
        add("App::PropertyColorList", "FaceColors", "The colour of each triangle's group")
        # no-tr: end
        bodies.add_prop(obj, "App::PropertyString", "Fission180Role", "Base")
        obj.Fission180Role = COPY  # a helper: the timeline does not list it
        bodies.mark(obj, COPY)

    def onDocumentRestored(self, obj):
        try:
            self.ensure_properties(obj)
        except Exception as exc:
            warn("mesh copy %s: %s" % (obj.Label, exc))

    def execute(self, obj):
        from . import insert, mesh

        try:
            source = obj.Source
            if source is None or not components.alive(source):
                return  # (its original is gone: as it was)
            carry = _carry(obj)
            if carry is None:
                return
            carry = carry.multiply(mesh.global_placement(source).toMatrix())
            made = tuple(round(v, 10) for v in carry.A), source.Name, mesh.mesh_stamp(source)
            groups = mesh.groups_stamp(source)
            if getattr(self, "_made", None) == (made, groups, mesh.mesh_stamp(obj)):
                return  # (its component moved: the triangles stay as they are in it)
            triangles = insert.kernel_copy(source)
            triangles.transform(carry)
            if carry.determinant() < 0:
                triangles.flipNormals()  # (a mirror turns them inside out)
            obj.Mesh = triangles
            for prop in ("FaceGroups", "FaceColors"):
                wanted = list(getattr(source, prop, []) or [])
                if list(getattr(obj, prop)) != wanted:
                    setattr(obj, prop, wanted)
            self._made = made, groups, mesh.mesh_stamp(obj)
        except Exception as exc:
            warn("mesh copy %s: %s" % (obj.Label, exc))

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


# -- keeping them in line -----------------------------------------------------------------------------
def sync(doc):
    """Every linked copy gets the mesh bodies its original has now. True when something changed (then the
    design wants a recompute)."""
    from . import instances, mesh

    try:
        parts = [p for p in components.of_type(doc, "App::Part") if instances.is_instance(p)]
        if not parts:
            return False
        changed = False
        for _depth in range(5):  # (a copy of a component that holds copies)
            ends, again = mesh.mesh_bodies(doc), False
            for part in parts:
                again = _sync_one(part, ends) or again
            if not again:
                break
            changed = True
        return changed
    except Exception as exc:
        warn("mesh bodies of linked copies: %s" % exc)
        return False


def _sync_one(part, ends):
    from . import instances, lattice, mesh

    source = instances.source_of(part)
    if source is None:
        return False  # the original is gone: the copy keeps what it has
    wanted = {m.Name: m for m in meshes_in(source, ends)}
    changed, left = False, []
    for copy in copies_of(part):
        if copy.Source is not None and copy.Source.Name in wanted:
            changed = _same_name(copy, wanted.pop(copy.Source.Name)) or changed
        else:
            left.append(copy)
    for copy in left:  # another step is the body now, or there is none
        twin = next((m for m in wanted.values() if _one_body(copy.Source, m)), None)
        if twin is None:
            part.Document.removeObject(copy.Name)
        else:
            del wanted[twin.Name]
            copy.Source = twin
            _same_name(copy, twin)
        changed = True
    for body in wanted.values():
        if lattice.is_draft(body):
            continue  # (its dialog is open: the quick look is on the original alone)
        _add(part, body, source)
        changed = True
    return changed


def _one_body(one, other):
    """Whether two steps are of the same mesh body."""
    from . import mesh

    return one is not None and components.alive(one) and (one in mesh.history(other) or other in mesh.history(one))


def _same_name(copy, body):
    if copy.Label == body.Label or not App.GuiUp:  # (without the window FreeCAD numbers equal names)
        return False
    copy.Label = body.Label
    return False  # (nothing to work out again)


def _add(part, body, source):
    from . import instances, mesh

    copy = part.Document.addObject(OBJECT, COPY)
    MeshCopy(copy)
    copy.Source, copy.Root = body, source
    pattern = instances.pattern_of(part)
    if pattern is not None:
        copy.Pattern, copy.Index = pattern, int(getattr(part, instances.INDEX, 0) or 0)
    instances._holder_for(part, body, source).addObject(copy)
    copy.Label = body.Label
    mesh.attach_view(copy)
    mesh._copy_look(body, copy)
    log("%s has the mesh body %s too" % (part.Label, body.Label))
    return copy


def to_original(obj):
    """The original of a pick on a linked copy's mesh body, and what to tell about it ("": it is one)."""
    first = original(obj)
    if first is obj:
        return obj, ""
    part = components.container_of(first)
    return first, tr(
        "{body} is in a linked copy: this is done on the original, {original}, and every copy gets it.",
        body=obj.Label,
        original=part.Label if part is not None else first.Label,
    )
