# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's ANIMATION workspace, the design side (no Qt: the dialogs, the timeline, the golden
models, the AI tools and the Drawing workspace's Exploded View all use this). The maths and the
storyboard data are animation_core.py; spec: docs/fission180/parity/animation.md.

Where it is stored: one hidden object "Animation" (App::FeaturePython, Fission180Type
"Animation") whose property Fission180Animation holds every storyboard as JSON. A change is
one write of that property inside an undo step, so Undo / Redo and save / reopen need nothing
more. Components are named by their FreeCAD object name (a renamed component keeps its
actions). What belongs to a component that was deleted is left out of every read, and is
dropped from the stored data at the next change (an Undo of the deletion brings it back
until then).

The contract for the Drawing workspace (and anyone else):

    storyboards(doc)                       names, in tab order
    duration(doc, name)                    seconds
    placements_at(doc, name, t=None)       {object name: App.Placement} of every component, its
                                           own Placement (parent frame) at time t (None: the end)
    global_placements_at(doc, name, t)     the same in design coordinates
    hidden_at(doc, name, t=None)           names of the components hidden at that time

Nothing here moves anything in the design: an animation is shown by animation_view.py on
the components' *views*.
"""

import json

import FreeCAD as App

from . import animation_core as core
from . import bodies, components, doc_epoch, log, warn
from .i18n import tr, trn

STORE_TYPE = "Animation"
PROP = "Fission180Animation"
AnimationError = core.AnimationError
V = App.Vector

# document name -> (stored text, raw data of the active configuration, doc_epoch count when read
# or None, that configuration)
_CACHE = {}
# What a playback frame asks again and again (the store 6 times, the components 4 times a
# frame: 7 ms of each 33 ms frame on a robot of 300 components), kept while nothing in any
# design changed: document name -> (doc_epoch count, the answer). Only while doc_epoch
# watches the documents (its count moves on every object made, changed or deleted, undo,
# redo); without the watch every call reads the design, as before.
_STORES = {}
_MOVABLES = {}
_EYES = {}  # document name -> (count, {component name: its own eye}) (design_eyes)
# The names of the undo steps the workspace made in this session: Undo in the workspace
# stops at a step that is not one of these (it is the design's: animation_ui).
STEPS = set()


# -- the saved object (module and class names are written into files: never rename) -------------
class StoreProxy:
    """The design's storyboards. Saved as "fission180.animation.StoreProxy"."""

    def __init__(self, obj):
        obj.Proxy = self
        StoreProxy.ensure(obj)

    @staticmethod
    def ensure(obj):
        bodies.add_prop(obj, "App::PropertyString", PROP, "Fission180")

    def onDocumentRestored(self, obj):
        StoreProxy.ensure(obj)

    def execute(self, obj):
        pass

    def onChanged(self, obj, prop):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        return None


def _epoch():
    """doc_epoch's count when its watch is installed, else None (then nothing is kept)."""
    return doc_epoch.value() if doc_epoch.installed() else None


def store(doc, create=False):
    """The object holding the design's storyboards (None when there is none yet)."""
    if doc is None:
        return None
    epoch = _epoch()
    kept = _STORES.get(doc.Name) if epoch is not None else None
    if kept is not None and kept[0] == epoch and (kept[1] is not None or not create):
        return kept[1]
    # (FreeCAD's own filter by type: a design of thousands of objects is asked this on
    # every tick of the workspace)
    found = None
    for obj in components.of_type(doc, "App::FeaturePython"):
        if bodies.kind(obj) == STORE_TYPE:
            found = obj
            break
    if epoch is not None:
        _STORES[doc.Name] = (epoch, found)
    if found is not None or not create:
        return found
    obj = doc.addObject("App::FeaturePython", "Animation")
    StoreProxy(obj)
    bodies.mark(obj, STORE_TYPE)
    bodies.hide_from_timeline(obj)
    obj.Label = "Animation"
    try:
        obj.purgeTouched()
    except Exception:
        pass
    return obj


def is_store(obj):
    try:
        return obj is not None and bodies.kind(obj) == STORE_TYPE
    except Exception:
        return False


# -- the components --------------------------------------------------------------------------
def movables(doc):
    """The components an animation can move: every component of the design, in the order
    they were made. (Bodies of the top level are not animated, as in Fusion.)"""
    epoch = _epoch() if doc is not None else None
    kept = _MOVABLES.get(doc.Name) if epoch is not None else None
    if kept is not None and kept[0] == epoch:
        return list(kept[1])  # (a list of its own: callers may change theirs)
    found = [c for c in components.list_components(doc) if components.alive(c)]
    if epoch is not None:
        _MOVABLES[doc.Name] = (epoch, tuple(found))
    return found


def movable_names(doc):
    return [c.Name for c in movables(doc)]


def component(doc, name):
    obj = doc.getObject(name) if doc is not None and name else None
    return obj if components.is_component(obj) and components.alive(obj) else None


def component_for(obj):
    """The component something clicked belongs to (itself when it is one), or None."""
    if obj is None:
        return None
    return components.component_of(obj)


def outermost(comp):
    """The top-level component a component lies in (itself when it is one): what a click in
    the 3D view takes, as in Fusion (a part inside a subassembly is picked by its browser
    row)."""
    if comp is None:
        return None
    above = components.ancestors(comp)
    return above[-1] if above else comp


def clicked_component(obj, sub):
    """The component a selection stands for: of something clicked in the 3D view (a face,
    an edge: `sub` is set) the top-level component it lies in; of a whole object (a browser
    row) the component itself, or the one it is in."""
    comp = component_for(obj)
    return outermost(comp) if sub else comp


def component_chain(obj):
    """The components something clicked lies in, outermost first (its own component last);
    [] when it is in none."""
    comp = component_for(obj)
    if comp is None:
        return []
    return list(reversed(components.ancestors(comp))) + [comp]


def design_hidden_by(comp):
    """The component whose hidden eye in the design keeps `comp` from being drawn: itself,
    or the nearest component it lies in that is hidden; None when the design shows it."""
    for one in [comp] + list(components.ancestors(comp)):
        if not design_visible(one):
            return one
    return None


def children(doc, parent):
    """The components directly inside `parent` (None: the top level)."""
    return components.components_in(doc, parent)


def label(doc, name):
    obj = doc.getObject(name) if doc is not None else None
    return obj.Label if obj is not None else name


def loose_bodies(doc):
    """The bodies at the top level of the design (not in any component): what Create
    Components from Bodies can turn into components to animate."""
    try:
        # (not one a Combine used up: it is not in the design)
        return [b for b in components.present_bodies_in(doc, None) if components.alive(b)]
    except Exception:
        return []


def no_components_text(doc):
    """Why nothing can be animated yet and the way out (the offer, the refusals, the AI)."""
    bodies = loose_bodies(doc)
    if not bodies:
        return (
            tr("An animation moves components, and this design has none (and no bodies to make "
            "them from). Model something in Design first.")
        )
    return (
        trn(
            "An animation moves components (as in Fusion), and this design has no components, "
            "only one body. Create Components from Bodies puts each body in a component of its own, "
            "where it is: one step in the design's timeline (in Design, Undo takes it back).",
            "An animation moves components (as in Fusion), and this design has no components, "
            "only {n} bodies. Create Components from Bodies puts each body in a component of its own, "
            "where it is: one step in the design's timeline (in Design, Undo takes it back).",
            len(bodies),
        )
    )


def need_components(doc):
    """The design's components, or AnimationError saying how to get some."""
    found = movables(doc)
    if not found:
        raise AnimationError(no_components_text(doc))
    return found


# -- reading ---------------------------------------------------------------------------------
def owner(doc):
    """Whose storyboards the design shows: "" for the design itself and for its original
    configuration, else the active configuration's row id (each configuration has storyboards of
    its own, as in Fusion)."""
    from . import configurations

    try:
        table = configurations.stored(doc)
    except Exception:
        return ""
    if table is None or table["active"] == table["rows"][0]["id"]:
        return ""
    return table["active"]


def _everything(doc):
    """The storyboards of every configuration."""
    obj = store(doc)
    text = getattr(obj, PROP, "") if obj is not None else ""
    try:
        return core.normalise(json.loads(text)) if text else core.empty()
    except Exception as exc:
        warn("the design's storyboards could not be read: %s" % exc)
        return core.empty()


def _raw(doc):
    epoch = _epoch()
    cached = _CACHE.get(doc.Name)
    if cached is not None and epoch is not None and cached[2] == epoch:
        return cached[1]  # nothing changed since it was read: not even the text is read
    obj = store(doc)
    text = getattr(obj, PROP, "") if obj is not None else ""
    whose = owner(doc)
    if cached is not None and cached[0] == text and cached[3] == whose:
        _CACHE[doc.Name] = (text, cached[1], epoch, whose)
        return cached[1]
    data = core.part_of(_everything(doc), whose)
    _CACHE[doc.Name] = (text, data, epoch, whose)
    return data


def load(doc):
    """The design's storyboards as animation_core data (a copy: change it freely), without
    what belongs to components that are gone."""
    import copy

    if doc is None:
        return core.empty()
    data = copy.deepcopy(_raw(doc))
    numbers = _numbers(doc)
    for board in data["storyboards"]:
        core.drop_missing(board, core.alive_in(board, numbers))
    return data


def dropped(doc, name=None):
    """How many actions the stored storyboards still hold of components that are gone."""
    if doc is None:
        return 0
    numbers = _numbers(doc)
    count = 0
    for board in _raw(doc)["storyboards"]:
        if name is not None and board["name"] != name:
            continue
        alive = core.alive_in(board, numbers)
        for act in board["actions"]:
            target = act.get("target")
            if act["kind"] != "view" and target and target not in alive:
                count += 1
    return count


def forget(doc_name):
    _CACHE.pop(doc_name, None)
    _STORES.pop(doc_name, None)
    _MOVABLES.pop(doc_name, None)
    _EYES.pop(doc_name, None)


def forget_eyes(doc_name):
    """design_eyes is read again at the next question (animation_view.invalidate)."""
    _EYES.pop(doc_name, None)


def storyboards(doc):
    """The names of the design's storyboards, in tab order."""
    return core.names(_raw(doc)) if doc is not None else []


def storyboard(doc, name):
    """One storyboard (a copy), or AnimationError."""
    found = core.find(load(doc), name)
    if found is None:
        raise AnimationError(tr('This design has no storyboard named "{name}".', name=name))
    return found


def duration(doc, name):
    return core.duration(storyboard(doc, name))


def _pose(placement):
    return core.pose(tuple(placement.Base), tuple(placement.Rotation.Q))


def _placement(pose):
    return App.Placement(V(*pose[0]), App.Rotation(*pose[1]))


def placed(comp, offset):
    """Where a component is with the storyboard's `offset` (core.offsets_at; None: at home), in
    its parent's frame."""
    if offset is None or core.pose_is_identity(offset, 1e-12):
        return App.Placement(comp.Placement)
    return _placement(core.pose_mul(offset, _pose(comp.Placement)))


def placements_of(doc, board, t=None):
    """{component name: App.Placement} at time t of a storyboard given as data."""
    if t is None:
        t = core.duration(board)
    offsets = core.offsets_at(board, float(t))
    return {comp.Name: placed(comp, offsets.get(comp.Name)) for comp in movables(doc)}


def placements_at(doc, name, t=None):
    """{object name: App.Placement}: every component's own Placement (in its parent's frame)
    at time t of the storyboard `name` (t None: its end, Fusion's exploded state)."""
    return placements_of(doc, storyboard(doc, name), t)


def global_of(doc, local):
    """{name: placement in design coordinates} from placements in the parents' frames."""
    out = {}

    def resolve(comp):
        if comp.Name in out:
            return out[comp.Name]
        parent = components.container_of(comp)
        own = local.get(comp.Name, comp.Placement)
        if parent is None:
            out[comp.Name] = App.Placement(own)
        else:
            out[comp.Name] = resolve(parent).multiply(own)
        return out[comp.Name]

    for comp in movables(doc):
        resolve(comp)
    return out


def global_placements_at(doc, name, t=None):
    return global_of(doc, placements_at(doc, name, t))


def hidden_at(doc, name, t=None):
    """Names of the components hidden at time t of the storyboard (by the storyboard, or
    hidden in the design and never shown by it)."""
    board = storyboard(doc, name)
    if t is None:
        t = core.duration(board)
    return hidden_of(doc, board, t)


def hidden_of(doc, board, t):
    """The components the storyboard hides at time t (its own eye: a part inside a hidden
    component is not drawn either). A storyboard starts with the design's eyes and can show a
    component hidden in the design, or hide one it shows, as in Fusion."""
    opacity = core.opacity_at(board, float(t), design_eyes(doc))
    return {comp.Name for comp in movables(doc) if opacity.get(comp.Name, 1.0) <= 0.0}


def design_eyes(doc):
    """{component name: shown by its own eye in the design} (where every storyboard starts).
    Kept while the design is unchanged: every frame of a playback asks it of every component."""
    epoch = _epoch() if doc is not None else None
    kept = _EYES.get(doc.Name) if epoch is not None else None
    if kept is not None and kept[0] == epoch:
        return dict(kept[1])
    found = {comp.Name: design_visible(comp) for comp in movables(doc)}
    if epoch is not None:
        _EYES[doc.Name] = (epoch, found)
    return dict(found)


def opacity_of(doc, board, t):
    """{component name: 0..1} of every component at time t of the storyboard."""
    return core.opacity_at(board, float(t), design_eyes(doc))


def _shown(obj):
    try:
        vobj = obj.ViewObject
        return bool(vobj.Visibility) if vobj is not None else bool(obj.Visibility)
    except Exception:
        return True


def eye_memory(doc, comp):
    """What the Design browser's eye of a component hid along with it ({object names} that
    were shown), or None when it does not know (hidden another way, or an older design)."""
    from . import eye_memory

    try:
        from . import browser_ui

        found = browser_ui.BrowserWidget._eye_memory.get((doc.Name, comp.Name))
        if found is not None:
            return set(found)
    except Exception:
        pass
    return eye_memory.recall(comp)  # (saved with the design: after a reopen too)


def _hidden_along(comp, name):
    """Whether `name` (inside `comp`'s hidden ancestors) was hidden only along with one of
    them: Fusion's own eye of a part inside a hidden component stays on. None: no hidden
    component it is in."""
    doc = comp.Document
    hidden = [a for a in components.ancestors(comp) if not _shown(a)]
    if not hidden:
        return None
    for one in [comp] + list(components.ancestors(comp)):
        if not _shown(one):
            memory = eye_memory(doc, one)
            if memory is not None:
                return name in memory
    return True  # (as the Design eye shows it again when it does not know: everything)


def design_visible(comp):
    """The component's own eye in the design, as Fusion has it: off when it was hidden itself;
    on when it is shown, or hidden only because a component it is in was hidden with its eye
    (Fission 180's Design eye hides what is inside too, and shows it again)."""
    if _shown(comp):
        return True
    return bool(_hidden_along(comp, comp.Name)) if components.ancestors(comp) else False


def hidden_with(comp):
    """What the design hides inside `comp` only because `comp` (or a component it is in) is
    hidden: its own bodies and their solids (Tip), which a storyboard that shows `comp` draws
    as the Design eye would show them again."""
    out = []
    doc = comp.Document
    memory = None
    for one in [comp] + list(components.ancestors(comp)):
        if not _shown(one):
            memory = eye_memory(doc, one)
            if memory is not None:
                break
    for body in components.present_bodies_in(doc, comp):  # (a used-up body stays hidden)
        if memory is not None and body.Name not in memory:
            continue  # (hidden by its own eye before)
        out.append(body)
        tip = getattr(body, "Tip", None)
        if tip is not None:
            out.append(tip)
    return out


# -- changing --------------------------------------------------------------------------------
def write(doc, data):
    """Store the active configuration's storyboards beside those of the others (no undo step of
    its own: change() makes one)."""
    numbers = _numbers(doc)
    for board in data["storyboards"]:
        board["ids"] = {n: numbers[n] for n in sorted(core.targets(board)) if n in numbers}
    _store(doc, core.with_part(_everything(doc), owner(doc), data))


def component_renamed(doc, old, new, number=None):
    """What the storyboards (of every configuration) say of the component `old` they say of
    `new` from now on; inside the undo step that changes them (core.renamed)."""
    if store(doc) is None:
        return
    data = _everything(doc)
    for board in data["storyboards"]:
        core.renamed(board, old, new, number)
    _store(doc, data)


def _numbers(doc):
    return {c.Name: c.ID for c in movables(doc)}


def forget_configurations(doc, row_ids):
    """Configurations are being deleted (inside that undo step): their storyboards go too."""
    if store(doc) is not None:
        _store(doc, core.without_owners(_everything(doc), row_ids))


def _store(doc, data):
    obj = store(doc, create=True)
    text = json.dumps(data, sort_keys=True)
    if getattr(obj, PROP) != text:
        setattr(obj, PROP, text)
    try:
        obj.purgeTouched()
    except Exception:
        pass
    _CACHE.pop(doc.Name, None)


def change(doc, step, fn):
    """Change the design's storyboards in one undo step named `step`: fn(data) edits the
    data (animation_core's dict) and its result is returned. step None: no undo step of its
    own (a dialog holds one open). A refusal (AnimationError) changes nothing."""
    if doc is None:
        raise AnimationError(tr("Open a design first."))
    gone = dropped(doc)
    data = load(doc)
    before = json.dumps(data, sort_keys=True)
    result = fn(data)
    if json.dumps(data, sort_keys=True) == before:
        return result
    if step is None:
        write(doc, data)
    else:
        STEPS.add(step)
        doc.openTransaction(step)
        try:
            write(doc, data)
        except Exception:
            doc.abortTransaction()
            raise
        finally:
            try:
                App.closeActiveTransaction()
            except Exception:
                pass
    if gone:
        log("animation: %d action(s) of deleted components dropped" % gone)
    return result


def new_storyboard(doc, name=None, clean=True, step=tr("New Storyboard")):
    """A new storyboard after the last one; returns its name. clean False: it starts as the
    last storyboard ends (Fusion's "Start from end of previous")."""

    def run(data):
        title = core.check_name(data, name) if name else core.unique_name(core.names(data))
        start = None
        if not clean and data["storyboards"]:
            previous = core.find(data, data.get("active")) or data["storyboards"][-1]
            start = core.end_state(previous)
        data["storyboards"].append(core.new_storyboard(title, start))
        data["active"] = title
        return title

    made = change(doc, step, run)
    log("storyboard %s made (%s)" % (made, "clean" if clean else "from the end of the previous"))
    return made


def ensure_storyboard(doc, step=tr("New Storyboard")):
    """The design's active storyboard's name, making "Storyboard1" when it has none."""
    data = _raw(doc)
    if data["storyboards"]:
        return data["active"] or data["storyboards"][0]["name"]
    return new_storyboard(doc, step=step)


def rename_storyboard(doc, name, new, step=tr("Rename Storyboard")):
    def run(data):
        board = _board(data, name)
        title = core.check_name(data, new, but=board)
        if data.get("active") == board["name"]:
            data["active"] = title
        board["name"] = title
        return title

    return change(doc, step, run)


def delete_storyboard(doc, name, step=tr("Delete Storyboard")):
    def run(data):
        board = _board(data, name)
        index = data["storyboards"].index(board)
        data["storyboards"].remove(board)
        left = data["storyboards"]
        if data.get("active") == name:
            data["active"] = left[min(index, len(left) - 1)]["name"] if left else ""
        return data["active"]

    return change(doc, step, run)


def duplicate_storyboard(doc, name, step=tr("Duplicate Storyboard")):
    def run(data):
        board = _board(data, name)
        title = core.copy_name(core.names(data), name)
        index = data["storyboards"].index(board)
        data["storyboards"].insert(index + 1, core.copied_storyboard(board, title))
        data["active"] = title
        return title

    return change(doc, step, run)


def reverse_storyboard(doc, name, step=tr("Reverse Storyboard")):
    def run(data):
        board = _board(data, name)
        index = data["storyboards"].index(board)
        data["storyboards"][index] = core.reversed_storyboard(board)
        return name

    return change(doc, step, run)


# -- copy and paste (kept for the session, not in the computer's clipboard) --------------------
COPIED = {"storyboard": None, "actions": None}  # each (document name, storyboard data)


def _copied(doc, what, nothing):
    kept = COPIED[what]
    if kept is None:
        raise AnimationError(nothing)
    if kept[0] != doc.Name:
        raise AnimationError(
            tr("What was copied is of another design: its components are not in this one.")
        )
    data = core.copied_storyboard(kept[1], kept[1]["name"])
    core.drop_missing(data, core.alive_in(data, _numbers(doc)))
    return data


def can_paste(doc, what):
    return doc is not None and COPIED[what] is not None and COPIED[what][0] == doc.Name


def copy_storyboard(doc, name):
    COPIED["storyboard"] = (doc.Name, storyboard(doc, name))


def paste_storyboard(doc, step=tr("Paste Storyboard")):
    """The copied storyboard as a new one after the active one, also into another configuration
    of the design. Returns its name."""
    board = _copied(doc, "storyboard", tr("Copy a storyboard first."))

    def run(data):
        names = core.names(data)
        title = board["name"] if board["name"] not in names else core.copy_name(names, board["name"])
        board["name"] = title
        index = names.index(data["active"]) + 1 if data["active"] in names else len(names)
        data["storyboards"].insert(index, board)
        data["active"] = title
        return title

    return change(doc, step, run)


def copy_actions(doc, name, action_ids):
    """Returns how many actions were copied."""
    clipped = core.clip(storyboard(doc, name), action_ids)
    COPIED["actions"] = (doc.Name, clipped)
    return len(clipped["actions"])


def paste_actions(doc, name, playhead, backwards=False, onto=None, step=tr("Paste Actions")):
    """The copied actions again on the storyboard `name`, starting at the playhead (core.paste).
    `onto`: another component does them. Returns the new actions."""
    clipped = _copied(doc, "actions", tr("Copy actions of the timeline first."))
    if not clipped["actions"]:
        raise AnimationError(tr("The components of the copied actions are not in the design any more."))
    fit = None
    targets = core.clip_targets(clipped)
    if onto is not None and len(targets) == 1 and targets[0] != onto.Name:
        fit = _fit(doc, component(doc, targets[0]), onto)

    def run(data):
        board = _board(data, name)
        made = core.paste(
            board, clipped, playhead, backwards, onto.Name if onto is not None else None, fit
        )
        if onto is not None and clipped["trails"] and onto.Name not in board["trails"]:
            board["trails"].append(onto.Name)
        return made

    return change(doc, step, run)


def set_move(doc, board, act, move=None, angle=None):
    """What a transform action does, changed: `move` (dx, dy, dz) in design coordinates, `angle`
    in degrees about the axis it has."""
    comp = component(doc, act.get("target"))
    if act["kind"] != "transform" or comp is None:
        raise AnimationError(tr("Only a move or a turn of a component has a distance or an angle."))
    if move is not None:
        world = global_of(doc, placements_of(doc, board, float(act["start"])))
        act["move"] = [float(c) for c in to_parent_frame(comp, V(*move), world=world)]
    if angle is not None:
        act["angle"] = float(angle)
    if core.v_len(tuple(act["move"])) < 1e-9 and abs(float(act["angle"])) < 1e-9:
        raise AnimationError(
            tr("It would not move at all: give it a distance, or delete the action (Del in the "
            "timeline).")
        )


def _fit(doc, source, target):
    """core.paste's `fit`: directions stay as the design has them, a turn goes about the same
    spot seen from the middle of the component."""

    def frame(comp):
        parent = components.container_of(comp)
        return parent.getGlobalPlacement().Rotation if parent is not None else App.Rotation()

    def middle(comp, own):
        box = local_box(doc, comp)
        point = V(*core.box_centre(box)) if box is not None else V()
        return point if own else comp.Placement.multVec(point)

    return {
        "turn": tuple(frame(target).inverted().multiply(frame(source)).Q),
        "from": tuple(middle(source, False)),
        "to": tuple(middle(target, False)),
        "pins": tuple(middle(target, True) - middle(source, True)),
    }


def move_storyboard(doc, name, index, step=tr("Move Storyboard")):
    """Put a storyboard's tab at position `index` (0 = first)."""

    def run(data):
        board = _board(data, name)
        data["storyboards"].remove(board)
        data["storyboards"].insert(max(0, min(int(index), len(data["storyboards"]))), board)
        return name

    return change(doc, step, run)


FIRST = "Storyboard1"  # what the first storyboard is called (Fusion makes it by itself)


def _board(data, name):
    """The storyboard to change. A design without storyboards gets its first one here, the
    moment something is recorded on it (the workspace shows an empty "Storyboard1" before
    that, without touching the design)."""
    board = core.find(data, name)
    if board is None and not data["storyboards"] and name == FIRST:
        board = core.new_storyboard(FIRST)
        data["storyboards"].append(board)
        data["active"] = FIRST
    if board is None:
        raise AnimationError(tr('This design has no storyboard named "{name}".', name=name))
    return board


# -- boxes (for the explode) -----------------------------------------------------------------
def local_box(doc, comp, local=None, _seen=None):
    """The box of a component's solids in its own frame (xmin, ymin, zmin, xmax, ymax, zmax),
    its nested components included (at the placements `local` gives them, else their own).
    None for a component with nothing in it."""
    _seen = _seen or set()
    if comp.Name in _seen:
        return None
    _seen = _seen | {comp.Name}
    boxes = []
    for body in components.present_bodies_in(doc, comp):  # (not a Combine's used-up tools)
        try:
            shape = body.Shape
            if shape is None or shape.isNull():
                continue
            bb = shape.BoundBox
            if bb.isValid():
                boxes.append((bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax))
        except Exception:
            continue
    for child in components.components_in(doc, comp):
        inner = local_box(doc, child, local, _seen)
        if inner is not None:
            place = (local or {}).get(child.Name, child.Placement)
            boxes.append(moved_box(inner, place))
    return core.box_union(boxes) if boxes else None


def moved_box(box, placement):
    """A box under a placement: the box around its eight moved corners."""
    points = []
    for x in (box[0], box[3]):
        for y in (box[1], box[4]):
            for z in (box[2], box[5]):
                points.append(placement.multVec(V(x, y, z)))
    return (
        min(p.x for p in points),
        min(p.y for p in points),
        min(p.z for p in points),
        max(p.x for p in points),
        max(p.y for p in points),
        max(p.z for p in points),
    )


def sibling_boxes(doc, parent, local):
    """{name: box in the parent's frame} of the components directly in `parent` (None: the
    top level), at the placements `local`. Components with nothing in them are left out."""
    out = {}
    for comp in children(doc, parent):
        inner = local_box(doc, comp, local)
        if inner is not None:
            out[comp.Name] = moved_box(inner, local.get(comp.Name, comp.Placement))
    return out


def centre_of(doc, comp, local=None):
    """The middle of a component's box in its parent's frame (None when it is empty)."""
    inner = local_box(doc, comp, local)
    if inner is None:
        return None
    place = (local or {}).get(comp.Name, comp.Placement)
    return place.multVec(V(*core.box_centre(inner)))


def global_centre(doc, comp, local=None):
    """The middle of a component's box in design coordinates."""
    inner = local_box(doc, comp, local)
    if inner is None:
        return None
    if local is None:
        local = {c.Name: c.Placement for c in movables(doc)}
    return global_of(doc, local)[comp.Name].multVec(V(*core.box_centre(inner)))


# -- explode ---------------------------------------------------------------------------------
def explode_groups(doc, selected=None, levels="one"):
    """[(parent or None, [members])]: which components an Auto Explode moves, group by group
    (the members of a group move away from the middle of their parent's components).
    Nothing selected: the top level. A selected component that holds components: its
    children. Selected components that hold none: those, among their siblings.
    levels "all": the components inside every member too."""
    need_components(doc)
    selected = [c for c in (selected or []) if components.is_component(c)]
    groups = []
    if not selected:
        groups.append((None, children(doc, None)))
    else:
        leaves = {}
        for comp in selected:
            if children(doc, comp):
                groups.append((comp, children(doc, comp)))
            else:
                parent = components.container_of(comp)
                key = parent.Name if parent is not None else ""
                leaves.setdefault(key, (parent, []))[1].append(comp)
        groups.extend(leaves.values())
    if levels == "all":
        index = 0
        while index < len(groups):
            for member in groups[index][1]:
                inner = children(doc, member)
                if inner and not any(g[0] is member for g in groups):
                    groups.append((member, inner))
            index += 1
    groups = [(parent, members) for parent, members in groups if members]
    if not groups:
        raise AnimationError(tr("There is nothing to explode: pick a component that holds parts."))
    return groups


def explode_plan(doc, board, t, selected=None, levels="one", scale=1.0):
    """[(component name, (dx, dy, dz))] in the order of a Sequential Explosion: what an Auto
    Explode at time t of a storyboard does. Moves are in each component's parent frame."""
    return plan_from(explode_boxes(doc, board, t, selected, levels), scale)


def _unseen(doc, board, t):
    """The components hidden at time t that the storyboard does not show later either: Auto
    Explode moves what is seen, and a crate nobody sees sent the parts in it flying past its
    walls. (One that comes back later is moved with the others.)"""
    later = {
        a["target"]
        for a in core.ordered(board, "visibility")
        if a.get("show") and core._end(a) > float(t)
    }
    return hidden_of(doc, board, t) - later


def explode_boxes(doc, board, t, selected=None, levels="one"):
    """[(names of the members, {name: box})] of each group an Auto Explode at time t of a
    storyboard moves: the half of explode_plan that measures the bodies, which does not
    depend on the scale (Auto Explode's slider measures them once: efficiency sweep S02-07).
    Read it, never change it."""
    local = placements_of(doc, board, t)
    found = []
    unseen = _unseen(doc, board, t) - {c.Name for c in (selected or [])}
    for parent, members in explode_groups(doc, selected, levels):
        boxes = sibling_boxes(doc, parent, local)
        boxes = {name: box for name, box in boxes.items() if name not in unseen}
        if len(boxes) < 2:
            continue  # a single part has nothing to move away from
        found.append(({m.Name for m in members}, boxes))
    return found


def plan_from(groups_boxes, scale=1.0):
    """explode_plan from explode_boxes' groups at an explosion scale (no design read)."""
    plan = []
    for names, boxes in groups_boxes:
        moves = core.explode_moves(boxes, scale)
        for name in core.explode_order(boxes, moves):
            if name in names and core.v_len(moves[name]) > 1e-9:
                plan.append((name, moves[name]))
    return plan


def apply_moves(board, plan, playhead, sequential=False, trails=None):
    """Record a plan [(name, move)] on a storyboard at the playhead: one move action each
    (One-Step: each from where the component's last action ended to the playhead;
    Sequential: one after another), or the start positions in the scratch zone. Returns the
    actions made."""
    made = []
    if core.in_scratch(playhead):
        for name, move in plan:
            core.record_transform(board, name, move, (0, 0, 1), 0.0, (0, 0, 0), playhead)
    else:
        starts = [core.default_start(board, name, playhead) for name, _move in plan]
        if sequential:  # one after another, from where the earliest of them is free
            spans = core.sequence_spans(len(plan), min(starts or [0.0]), playhead, True)
        else:  # each from where its own last action ended
            spans = [(start, float(playhead)) for start in starts]
        for (name, move), span in zip(plan, spans):
            act = core.record_transform(
                board, name, move, (0, 0, 1), 0.0, (0, 0, 0), playhead, span=span
            )
            if act is not None:
                made.append(act)
    if trails is not None:
        names = [name for name, _move in plan]
        kept = [n for n in board.get("trails", []) if n not in names]
        board["trails"] = kept + (names if trails else [])
    return made


def auto_explode(
    doc,
    name,
    playhead,
    selected=None,
    levels="one",
    scale=1.0,
    sequential=False,
    trails=None,
    step=tr("Auto Explode"),
):
    """Auto Explode: One Level / All Levels on a storyboard at the playhead. Returns the
    plan [(component name, move)]."""

    def run(data):
        board = _board(data, name)
        plan = explode_plan(doc, board, playhead, selected, levels, scale)
        if not plan:
            raise AnimationError(
                tr("Nothing to explode here: the components sit on top of each other or there "
                "is only one.")
            )
        apply_moves(board, plan, playhead, sequential, trails)
        return plan

    return change(doc, step, run)


def manual_plan(doc, picks, distance, scale=1.0, world=None):
    """[(name, move)] of a Manual Explode: `picks` is [(component, axis)] with axis one of
    "X+", "X-", "Y+", "Y-", "Z+", "Z-" (design directions) and each moves `distance` x
    `scale` along it. The axis is turned into the frame of the component's parent."""
    plan = []
    for comp, axis in picks:
        if axis not in core.AXES:
            raise AnimationError(tr("Pick the axis {component} explodes along.", component=comp.Label))
        direction = to_parent_frame(comp, V(*core.AXES[axis]), world=world)
        move = direction * (float(distance) * float(scale))
        plan.append((comp.Name, (move.x, move.y, move.z)))
    return plan


def manual_explode(
    doc,
    name,
    playhead,
    picks,
    distance,
    scale=1.0,
    sequential=False,
    trails=None,
    step=tr("Manual Explode"),
):
    def run(data):
        board = _board(data, name)
        world = global_of(doc, placements_of(doc, board, playhead))
        plan = manual_plan(doc, picks, distance, scale, world=world)
        plan = [p for p in plan if core.v_len(p[1]) > 1e-9]
        if not plan:
            raise AnimationError(tr("Pick a component and its axis, and a distance above 0."))
        apply_moves(board, plan, playhead, sequential, trails)
        return plan

    return change(doc, step, run)


# -- transforms ------------------------------------------------------------------------------
def to_parent_frame(comp, vector, point=False, world=None):
    """A design-coordinates direction (or point) in the frame of a component's parent.
    `world`: {name: placement in design coordinates} as a storyboard has the components at
    the time in question (global_of(placements_of(...))); without it, as the design has them."""
    parent = components.container_of(comp)
    if parent is None:
        return V(vector)
    place = (world or {}).get(parent.Name) or parent.getGlobalPlacement()
    if point:
        return place.inverse().multVec(V(vector))
    return place.Rotation.inverted().multVec(V(vector))


def transform(
    doc, name, playhead, targets, move=(0, 0, 0), axis=(0, 0, 1), angle=0.0, pivot=None, step=None
):
    """Transform Components by numbers, in design coordinates: a turn of `angle` degrees
    about `axis` through `pivot` (default: the middle of the components), then a move by
    `move` (mm). Recorded at the playhead. Returns the actions (none in the scratch zone)."""
    targets = [c for c in targets if components.is_component(c)]
    if not targets:
        raise AnimationError(tr("Pick the components to transform first."))

    def run(data):
        board = _board(data, name)
        made = []
        centre = pivot
        local = placements_of(doc, board, playhead)
        world = global_of(doc, local)
        if centre is None:
            points = [global_centre(doc, c, local) for c in targets]
            points = [p for p in points if p is not None]
            centre = sum(points, V()) * (1.0 / len(points)) if points else V()
        for comp in targets:
            m = to_parent_frame(comp, V(*move), world=world)
            a = to_parent_frame(comp, V(*axis), world=world)
            p = to_parent_frame(comp, V(*centre), point=True, world=world)
            act = core.record_transform(
                board, comp.Name, tuple(m), tuple(a), float(angle), tuple(p), playhead
            )
            if act is not None:
                made.append(act)
        return made

    return change(doc, step, run)


def restore_home(doc, name, playhead, targets, step=tr("Restore Home")):
    targets = [c for c in targets if components.is_component(c)]
    if not targets:
        raise AnimationError(tr("Pick the components to send home first."))

    def run(data):
        board = _board(data, name)
        made, moved = [], 0
        for comp in targets:
            here = core.offset_at(board, comp.Name, playhead)
            if core.pose_is_identity(here, 1e-9):
                continue
            moved += 1
            act = core.record_home(board, comp.Name, playhead)
            if act is not None:
                made.append(act)
        if not moved:
            raise AnimationError(tr("Already home: the storyboard has not moved that here."))
        return made

    return change(doc, step, run)


def show_hide(doc, name, playhead, targets, show=None, step="Show/Hide"):
    """Show / Hide at the playhead: each target is toggled (show None), shown or hidden."""
    targets = [c for c in targets if components.is_component(c)]
    if not targets:
        raise AnimationError(tr("Pick the components to show or hide first."))

    def run(data):
        board = _board(data, name)
        made = []
        for comp in targets:
            # (a component hidden in the design starts hidden here and can be shown: the
            # design's own eye does not change)
            now = core.visible_at(board, comp.Name, playhead, design_visible(comp))
            want = (not now) if show is None else bool(show)
            if want == now:
                continue
            act = core.record_visibility(board, comp.Name, want, playhead)
            made.append(act if act is not None else comp.Name)
        return made

    return change(doc, step, run)


def add_callout(doc, name, playhead, text, point, comp=None, step=tr("Create Callout")):
    """A callout at a design-coordinates `point`; with `comp` it follows that component."""

    def run(data):
        board = _board(data, name)
        where = V(*point)
        target = ""
        if comp is not None and components.is_component(comp):
            local = placements_of(doc, board, playhead)
            where = global_of(doc, local)[comp.Name].inverse().multVec(where)
            target = comp.Name
        return core.record_callout(board, target, tuple(where), text, playhead)

    return change(doc, step, run)


def callout_points(doc, board, t):
    """[(action, App.Vector in design coordinates)] of the callouts shown at time t."""
    found = core.callouts_at(board, t)
    if not found:
        return []
    world = global_of(doc, placements_of(doc, board, t))
    out = []
    for act in found:
        point = V(*act["point"])
        if act.get("target"):
            place = world.get(act["target"])
            if place is None:
                continue
            point = place.multVec(point)
        out.append((act, point))
    return out


def trail_lines(doc, board, t=None, steps=12):
    """[[App.Vector, ...]] in design coordinates: for every component with Trail Line
    Visibility on, the path its middle takes during each of its transform actions (up to
    time t; None: all of them)."""
    comps = {}  # name -> component, in the trails' order (each looked up once)
    for name in board.get("trails", []):
        comp = component(doc, name)
        if comp is not None:
            comps[name] = comp
    if not comps:
        return []
    lines = []
    centres = {}
    for name, comp in comps.items():
        inner = local_box(doc, comp)
        if inner is not None:
            centres[name] = V(*core.box_centre(inner))
    for name, centre in centres.items():
        comp = comps[name]
        # Only the components this one lies in move it: each point works out their
        # placements alone (a point used to place every component of the design: 1.4 s
        # for 20 trails on a robot of 300 components, every frame of a playback with
        # View actions). Same numbers as global_of(doc, placements_of(doc, board, at)).
        chain = list(reversed([comp] + components.ancestors(comp)))  # outermost first
        moved = {c.Name for c in chain if components.alive(c)}  # what placements_of places
        acts = [a for a in core.ordered(board, "transform") if a["target"] in moved]
        for act in core.ordered(board, "transform", name):
            if act.get("trail_hidden"):  # (that line alone hidden)
                continue
            start, end = float(act["start"]), float(act["end"])
            if t is not None and start >= t:
                continue
            stop = end if t is None else min(end, t)
            count = steps if abs(float(act.get("angle") or 0.0)) > 1e-9 else 1
            points = []
            for i in range(count + 1):
                at = start + (stop - start) * i / float(count)
                place = _chain_placement(board, chain, moved, acts, at)
                points.append(place.multVec(centre))
            _pulled(points, act, stop >= end)
            if (points[0] - points[-1]).Length > 1e-6 or count > 1:
                lines.append(points)
    return lines


def _pulled(points, act, arrived):
    """A trail line pulled longer (core.TRAIL_ENDS): on in the direction it ends (once the
    component is there) and begins."""
    more, before = (float(act.get(key) or 0.0) for key in core.TRAIL_ENDS)
    if more > 0.0 and arrived:
        way = points[-1] - points[-2]
        if way.Length > 1e-9:
            points[-1] = points[-1] + way * (more / way.Length)
    if before > 0.0:
        way = points[0] - points[1]
        if way.Length > 1e-9:
            points[0] = points[0] + way * (before / way.Length)


def _chain_placement(board, chain, moved, acts, t):
    """The design placement of chain[-1] at time t, its chain of components given outermost
    first: what global_of(doc, placements_of(doc, board, t)) gives it, with the same
    arithmetic in the same order, worked out for the chain only. `moved`: the names of the
    chain's components placements_of places (the living ones); `acts`: the storyboard's
    transform actions of those, in core.ordered's order."""
    t = float(t)
    # core.offsets_at, limited to the chain's components (each one's actions in the same order)
    starts = board["start"]["poses"]
    offsets = {name: core.pose_from(starts[name]) for name in moved if name in starts}
    for act in acts:
        f = core.fraction(act, t)
        if f <= 0.0:
            continue
        name = act["target"]
        offsets[name] = core.pose_mul(core.transform_pose(act, f), offsets.get(name, core.IDENTITY))
    place = None
    for comp in chain:
        own = comp.Placement  # (global_of's own placement of a component placements_of skips)
        if comp.Name in moved:  # placements_of's own placement
            offset = offsets.get(comp.Name)
            if offset is None or core.pose_is_identity(offset, 1e-12):
                own = App.Placement(comp.Placement)
            else:
                own = _placement(core.pose_mul(offset, _pose(comp.Placement)))
        # global_of: the outermost as it is, then each one inside it multiplied on
        place = App.Placement(own) if place is None else place.multiply(own)
    return place


# -- facts for tests and the AI tools --------------------------------------------------------
def summary(doc, name):
    """A storyboard in numbers: its length, its actions by kind, the components it moves."""
    board = storyboard(doc, name)
    kinds = {}
    for act in board["actions"]:
        kinds[act["kind"]] = kinds.get(act["kind"], 0) + 1
    return {
        "name": board["name"],
        "duration": round(core.duration(board), 6),
        "actions": kinds,
        "components": [n for n in core.rows(board) if not n.startswith("__")],
        "trails": list(board.get("trails", [])),
    }
