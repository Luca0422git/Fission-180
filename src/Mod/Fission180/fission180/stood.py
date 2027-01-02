# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where the other parts stood for a step.

A cut through two components, a Combine, a Loft to a sketch of another part... takes something from another body.
In Fusion it takes it from where that body stood at the step's place in the timeline: a part moved later leaves the
step as it is. Here each step asked FreeCAD where the other body stands NOW: moved, all looked right until something
was computed, then the hole was gone or somewhere else, without a word.

A step that is computed asks here instead:

    place_of(obj)    obj.getGlobalPlacement(), as it was for the step
    frame_of(obj)    the same of the body or component `obj` is in (what its Shape's coordinates are)

The answer keeps the step's own body where it is now and puts the others round it as they stood. Outside a step's
computing, and for a step nothing has moved for, it is FreeCAD's own answer.

    @step            on a class's execute: it asks place_of
    @lays            on one that asks moved(step, obj) and lays the shapes itself (the hidden steps of an extrude)
    with of(step):   round what works a step out outside its execute (a dialog's OK, a hole's depth)

THE NOTE. Nothing is written when a step is made or a design is opened. A step without a note means: what it uses has
not moved since. The note is written in the moment before a part moves for the first time (the watch below), by
whatever moves it, in the same undo step: where the bodies and components stand that the step uses, and its own.
So a design saved before there was this module is safe from its next move on, and keeps the shape it has.

WHEN A STEP FOLLOWS ALL THE SAME. What stands before the step in the timeline counts, as in Fusion:
 - a captured Move before it that is made, edited, suppressed or deleted (follow_moves: the note keeps the movement
   those Moves made up to the step, and is corrected by what that has become);
 - a joint before it whose own values are edited, or whose geometry changes size, and what a pattern, a Derive...
   places (caused_by: the note is corrected by the movement). Dragging a joint or driving it is a plain move;
 - use_now(step): the button in the step's dialog.
A step the history marker stands before is not there yet: a part moved then is moved before the step."""

import contextlib
import functools
import inspect
import json

try:
    import FreeCAD as App
except ImportError:  # (a test of the plain functions of a step's module)
    App = None

from . import _remember, doc_epoch, doc_opened, in_pieces, other_than_saved

NOTE = "Fission180Stood"  # {name of a body or component ("" the design): where it stood [+ the captured Moves' part]}
HOLDERS = ("PartDesign::Body", "App::Part")
ROOT = ""
MOVE = "ComponentMove"  # component_move.FISSION180_TYPE
DRAFT = "PartDesign::Draft"  # drafting.NATIVE
WATCHED = ("Placement", "Movement", "Suppressed")
SAME = 1e-9
COPY_FROM = "Fission180FrameOf"  # extrude.FRAME_OF
OWN_FRAMES = "Frames"  # sketch_places.FRAMES
DRAWN_ON = ("Fission180Primitive", "Fission180Coil", "Fission180Gear")  # the plane or face it was drawn on: "ref"
# texts that name objects, but nothing the step is worked out from
MEMORY = ("Fission180LinkMemory", "Fission180SuppressInfo", "Fission180SuppressLinks", NOTE)

_on = None  # while a step with a note is worked out: {name: the movement from now to then, None for none}
_by_history = [0]  # inside component_move.apply_history
_same_place = [0]  # inside stays_put
_cause = []  # the steps (caused_by) whose doing the moves are now
_index = {}  # design -> _Users, until something is made, deleted or computed
_pending = {}  # design -> {step: note} of moves outside an undo step (an animation puts the parts back)
_seen = {}  # design -> {step: the captured Moves' part of what it uses}, to tell which have to be computed


# -- what a step asks -----------------------------------------------------------------------------------------------
def place_of(obj):
    """`obj`.getGlobalPlacement(), for a step that is worked out as it stood for that step."""
    place = obj.getGlobalPlacement()
    if _on is None:
        return place
    move = _move_of(obj)
    return place if move is None else move.multiply(place)


def frame_of(obj):
    """Where the body or component stands that `obj` is in: the place of its Shape's coordinates."""
    try:
        holder = obj.getParentGeoFeatureGroup()
    except Exception:
        holder = None
    place = holder.getGlobalPlacement() if holder is not None else App.Placement()
    if _on is None:
        return place
    move = _move_of(obj)
    return place if move is None else move.multiply(place)


def loose_place(obj):
    """For a step's reference that is in no body: where its Shape's coordinates are. The design's, but for the copy of
    another part's sketch or step that a pasted component's step has (note_copies)."""
    move = _on.get(obj.Name) if _on is not None else None
    return App.Placement() if move is None else App.Placement(move)


def fixed(back=False):
    """How shapes a step keeps in the design's coordinates (those of deleted bodies) are laid round it as it stood, or
    None. back: the movement for one that is to be kept now."""
    move = _on.get(ROOT) if _on is not None else None
    return move.inverse() if back and move is not None else move


def as_meant(movement):
    """A movement a step keeps in the design's coordinates, as it is now for the step's body."""
    move = fixed()
    return movement if move is None else move.multiply(App.Placement(movement)).multiply(move.inverse())


def moved(step, obj):
    """The movement of `obj` from where it stood for `step` to where it is now, or None."""
    moves = _moves(step)
    if moves is None:
        return None
    move = _move_of(obj, moves)
    return None if move is None else move.inverse()


def _holder(obj):
    """The body or component `obj` is in, None at the top of the design."""
    try:
        holder = obj.getParentGeoFeatureGroup()
        while holder is not None and holder.TypeId not in HOLDERS:
            holder = holder.getParentGeoFeatureGroup()
        return holder
    except Exception:
        return None


def _home(step):
    """The body the step makes: the one it is in, or that starts with it (a split-off piece, a copied body); for one
    that makes no body the component it is in."""
    holder = _holder(step)
    if holder is None or holder.TypeId != HOLDERS[0]:
        for user in step.InList:
            if user.TypeId == HOLDERS[0] and user.BaseFeature is step:
                return user
    return holder


def _chain(obj):
    """`obj` if it is a body or a component, and all it is in, inner ones first."""
    found = []
    holder = obj if obj.TypeId in HOLDERS else _holder(obj)
    while holder is not None:
        found.append(holder)
        holder = _holder(holder)
    return found


def _move_of(obj, moves=None):
    moves = _on if moves is None else moves
    if obj.Name in moves:
        return moves[obj.Name]
    holder = _holder(obj)
    if holder is None:
        return moves.get(ROOT)
    while holder is not None:
        if holder.Name in moves:
            return moves[holder.Name]
        holder = _holder(holder)
    return None  # (in one the step did not use when the parts moved: as it stands to the step's body now)


# -- the note -------------------------------------------------------------------------------------------------------
def _numbers(place):
    return list(place.Base) + list(place.Rotation.Q)


def _place(numbers):
    return App.Placement(App.Vector(*numbers[:3]), App.Rotation(*numbers[3:7]))


def _now(doc, name):
    """Where the body or component `name` stands now; None when it is gone."""
    if name == ROOT:
        return App.Placement()
    obj = doc.getObject(name)
    if obj is None:
        return None
    return obj.getGlobalPlacement() if obj.TypeId in HOLDERS else frame_of(obj)


def _text(step):
    waiting = _pending.get(step.Document.Name)
    if waiting and step.Name in waiting:
        return waiting[step.Name]
    return getattr(step, NOTE, "")


def read(step):
    """{name: numbers} of the step's note; {}: nothing it uses has moved."""
    text = _text(step)
    if not text:
        return {}
    try:
        return json.loads(text)
    except ValueError:
        return {}


def _write(step, kept):
    """The note of `step`. Outside an undo step it waits for the next compute or save: an animation moves the parts
    and puts them back, that is no change of the design."""
    doc = step.Document
    text = json.dumps(kept, sort_keys=True) if kept else ""
    # (an undo step is only prepared until its first change: a write joins that)
    if text and not doc.HasPendingTransaction and not App.getActiveTransaction():
        _pending.setdefault(doc.Name, {})[step.Name] = text
        return
    _pending.get(doc.Name, {}).pop(step.Name, None)
    _put(step, text)


def _put(step, text):
    if NOTE not in step.PropertiesList:
        if not text:
            return
        # (4: hidden, 8: writing it marks nothing for recompute)
        step.addProperty("App::PropertyString", NOTE, "Fission180", "Where the parts it uses stood", 4 | 8)
    if getattr(step, NOTE) != text:
        setattr(step, NOTE, text)


def _flush(doc):
    """What waited is written; what stands where it stood is dropped."""
    for name, text in _pending.pop(doc.Name, {}).items():
        step = doc.getObject(name)
        if step is None:
            continue
        kept = json.loads(text)
        had = getattr(step, NOTE, "")
        if had or _moves(step, kept) is not None:
            _put(step, text)


def _moves(step, kept=None):
    """{name: the movement from where it stands now to where it stood for `step`, seen from the step's own body},
    None for one that did not move; None when nothing did."""
    kept = read(step) if kept is None else kept
    if not kept:
        return None
    doc, home = step.Document, _home(step)
    own = home.Name if home is not None else ROOT
    here, was = _now(doc, own), kept.get(own)
    back = None  # from the design as it was round the step's body to the design round it now
    if was is not None and not here.isSame(_place(was), SAME):
        back = here.multiply(_place(was).inverse())
    moves, any_moved = {}, False
    for name, numbers in kept.items():
        now = None if name == own else _now(doc, name)
        if now is None:
            moves[name] = None
            continue
        then = _place(numbers) if back is None else back.multiply(_place(numbers))
        moves[name] = None if now.isSame(then, SAME) else then.multiply(now.inverse())
        any_moved = any_moved or moves[name] is not None
    return moves if any_moved else None


@contextlib.contextmanager
def of(step, kept=None):
    """What is worked out in this block for `step` (None: a new one) finds the other parts where they stood for it."""
    global _on
    before = _on
    try:
        _on = _moves(step, kept) if step is not None else None
    except Exception as exc:
        _on = None
        _remember("info", "where the parts stood for %s: %s" % (getattr(step, "Label", "a step"), exc))  # no-tr
    try:
        yield
    finally:
        _on = before


def for_dialog(step):
    """of(step) with what the hidden steps before it know (an extrude's Start: Object, a revolve's axis): what a dialog
    builds or shows of the whole step."""
    if step is None or not _is_there(step):
        return of(None)
    try:
        return of(step, _whole(step))
    except Exception as exc:
        _remember("info", "where the parts stood for %s: %s" % (step.Label, exc))  # no-tr
        return of(step)


def _whole(step):
    """The step's note and those of its helpers in one, round its body as in the first of them."""
    home = _home(step)
    own = home.Name if home is not None else ROOT
    whole = read(step)
    for one in helpers(step):
        kept = read(one)
        if not whole:
            whole = kept
            continue
        if kept.get(own) is None or whole.get(own) is None:
            continue
        back = _place(whole[own]).multiply(_place(kept[own]).inverse())
        for name, numbers in kept.items():
            if name not in whole:
                whole[name] = _numbers(back.multiply(_place(numbers)))
    return whole


def helpers(step):
    """The hidden steps in the same body that `step` is worked out from and that ask themselves (what an extrude starts
    on, a revolve's axis, the depth of a hole To an object)."""
    from . import timeline_ops

    home, found, todo, seen = _home(step), [], [step], {step.Name}
    while todo:
        for obj in todo.pop().OutList:
            if obj.Name in seen or not timeline_ops.is_helper(obj) or _home(obj) is not home:
                continue
            seen.add(obj.Name)
            todo.append(obj)
            if asks(obj):
                found.append(obj)
    return found


def step(execute):
    """For the execute of a class: the step asks place_of / frame_of."""

    @functools.wraps(execute)
    def worked_out(self, obj, *args):
        if _on is None and not getattr(obj, NOTE, "") and not _pending:
            return execute(self, obj, *args)
        with of(obj):
            return execute(self, obj, *args)

    worked_out.asks_where = True
    return worked_out


def asked_for(name):
    """For a function that builds or shows a step outside its execute (a dialog's preview): the parts stand as for the
    step it is given as the argument `name`, so that the dialog shows what OK gives. None there: a new step."""

    def wrap(function):
        at = list(inspect.signature(function).parameters).index(name)

        @functools.wraps(function)
        def asked(*args, **kwargs):
            step = args[at] if len(args) > at else kwargs.get(name)
            if step is None or not _is_there(step):
                return function(*args, **kwargs)
            with for_dialog(step):
                return function(*args, **kwargs)

        return asked

    return wrap


def _is_there(step):
    try:
        return bool(step.Name)
    except ReferenceError:  # (deleted)
        return False


def lays(execute):
    """For the execute of a class that asks moved(step, other) and lays the other body itself."""

    @functools.wraps(execute)
    def worked_out(self, obj, *args):
        if _on is None:
            return execute(self, obj, *args)
        with of(None):
            return execute(self, obj, *args)

    worked_out.asks_where = True
    return worked_out


def asks(obj):
    """Whether `obj` is a step that asks where the other parts stood."""
    if getattr(getattr(type(getattr(obj, "Proxy", None)), "execute", None), "asks_where", False):
        return True
    if obj.TypeId == "PartDesign::Hole":  # (its depth To an object: worked out by hole.py)
        return True
    if obj.TypeId == DRAFT and obj.NeutralPlane:  # (it reads its plane's numbers alone: drafting.plane_went)
        plane = obj.NeutralPlane[0]
        if plane is not None and _holder(plane) is not _home(obj):
            return True
    return obj.TypeId.startswith("PartDesign::") and obj.TypeId not in HOLDERS and _stays(obj)


def _stays(step):
    """A step that copies a sketch or a face of another part (extrude.copy_support), or the point an extrude ends on, or
    that was drawn on a plane of another part. The copy keeps where that stood and follows nothing; the note is for the
    step's dialog, which works the rest out from the parts."""
    known = step.PropertiesList
    if OWN_FRAMES in known or any(COPY_FROM in obj.PropertiesList for obj in step.OutList):
        return True
    return any(prop in known and _is_of_another(step, getattr(step, prop)) for prop in DRAWN_ON)


def _is_of_another(step, meta):
    try:
        obj = step.Document.getObject(json.loads(meta)["ref"][0])
        return obj is not None and _holder(obj) is not _home(step)
    except (ValueError, KeyError, TypeError, IndexError):  # (nothing it was drawn on is known)
        return False


# -- which steps use what from where --------------------------------------------------------------------------------
class _Names(dict):
    """Given to design_sync.rename_text as the names' map: notes each name of an object that a text has where a name
    of an object stands."""

    def __init__(self, doc):
        super().__init__()
        self.doc, self.found = doc, set()

    def __bool__(self):
        return True

    def get(self, name, other=None):
        if name and name not in self.found and self.doc.getObject(name) is not None:
            self.found.add(name)
        return other


def _named(step):
    """The objects the step's texts name."""
    from . import design_sync

    names = _Names(step.Document)
    for prop in step.PropertiesList:
        if prop in MEMORY or step.getTypeIdOfProperty(prop) != "App::PropertyString":
            continue
        text = getattr(step, prop)
        if text and prop not in design_sync.ID_PROPS and prop != "Fission180OnlyIn":
            design_sync.rename_text(prop, text, names)
    names.found.discard(step.Name)
    return [step.Document.getObject(name) for name in names.found]


def _used(step):
    """What the step takes something from outside its own body; one that belongs to another step uses what that does."""
    own, lead = _home(step), _lead(step)
    found = list(step.OutList) + _named(step)
    if lead is not None:
        found += list(lead.OutList) + _named(lead)
    seen, used = {step.Name}, []
    for obj in found:
        if obj is not None and obj.Name not in seen and obj is not own and _holder(obj) is not own:
            seen.add(obj.Name)
            used.append(obj)
    return used


class _User:
    """A step and the bodies and components it uses something from."""

    __slots__ = ("step", "holders", "movers", "loose")

    def __init__(self, step, used):
        home = _home(step)
        own = _chain(home) if home is not None else []
        chains = [own] + [_chain(obj) for obj in used] + ([[]] if _by_design(step) else [])
        self.step = step
        self.holders = {holder.Name for chain in chains for holder in chain}
        shared = set.intersection(*({holder.Name for holder in chain} for chain in chains))
        self.movers = self.holders - shared  # what, moved, changes how they stand to each other
        # a copy of another part's step that stands in no body (Paste New: design_sync.settle_loose)
        self.loose = [obj.Name for chain, obj in zip(chains[1:], used) if not chain and _is_loose(obj)]


def _by_design(step):
    """The step keeps something in the design's own coordinates: a Combine the shapes of deleted bodies, a Move or an
    Align its movement (turned with its component later, the body went another way at the next compute)."""
    if getattr(step, "FrozenBodies", None):
        return True
    if any(getattr(getattr(step, name, None), "Solids", None) for name in ("FrozenTarget", "FrozenOther")):
        return True
    return hasattr(getattr(step, "Proxy", None), "MOVES_IN_DESIGN") and not getattr(step, "OwnFrames", False)


def _is_loose(obj):
    from . import extrude_bodies, modify_bodies, split

    if not obj.TypeId.startswith("PartDesign::") and not split.is_split(obj):
        return False
    return any(
        split.is_piece(user) or extrude_bodies.is_follower(user) or modify_bodies.is_follower(user)
        for user in obj.InList
    )


class _Users:
    """The steps of a design that use something of another part, by what may move."""

    def __init__(self, doc):
        self.of = {}
        self.all = []
        self.done = set()  # movers whose steps all have their note
        for obj in doc.Objects:
            if not asks(obj):
                continue
            used = _used(obj)
            if not used and not _by_design(obj):
                continue
            user = _User(obj, used)
            if user.movers:
                self.all.append(user)
                for name in user.movers:
                    self.of.setdefault(name, []).append(user)


def _users(doc):
    found = _index.get(doc.Name)
    if found is None:
        found = _index[doc.Name] = _Users(doc)
    return found


def _times(doc):
    from . import modify_bodies

    return modify_bodies.step_times(doc)


def _time(step, times):
    """The step's place in the timeline: a hidden one's (the merge of an extrude that joins) is that of the step of
    its body that comes next."""
    if step.Name in times:
        return times[step.Name]
    home = _home(step)
    group = list(home.Group) if home is not None else []
    if step in group:
        at = group.index(step)
        for other in group[at:] + group[:at][::-1]:
            if other.Name in times:
                return times[other.Name]
    return len(times)


def _marker_time(doc, times):
    """The place of the first step after the history marker (none: after all of them)."""
    from . import timeline_ops

    after = [times[name] for name in timeline_ops.steps_after_marker(doc) if name in times]
    return min(after) if after else len(times) + 1


# -- the captured Moves ---------------------------------------------------------------------------------------------
class _Moved:
    """What the captured Moves of a design do up to a place in its timeline."""

    def __init__(self, doc, times):
        from . import component_move, timeline_ops

        self.rows = {}  # component -> [(place in the timeline, movement)]
        for row in component_move.steps(doc):
            part = component_move._component(row)
            if part is not None and not timeline_ops.is_suppressed(row):
                at = times.get(row.Name, len(times))
                self.rows.setdefault(part.Name, []).append((at, App.Placement(row.Movement)))
        for rows in self.rows.values():
            rows.sort(key=lambda row: row[0])
        self.doc = doc

    def until(self, name, time):
        """The movement (in the design) of the body or component `name` by the Moves before `time`; None: none."""
        if not self.rows or name == ROOT:
            return None
        obj, whole = self.doc.getObject(name), None
        for holder in reversed(_chain(obj)) if obj is not None else ():
            for at, movement in self.rows.get(holder.Name, ()):
                if at < time:
                    whole = movement if whole is None else movement.multiply(whole)
        return whole

    def after(self, names, time):
        return any(at > time for name in names for at, _movement in self.rows.get(name, ()))


def before_moves(doc):
    """A captured Move is about to be made, changed or taken away. A design saved without notes whose part was moved
    after a step has nothing that says so: written now, while the Moves are as they were."""
    try:
        users = _users(doc).all
        if not users:
            return
        times = _times(doc)
        moves = _Moved(doc, times)
        for user in users:
            if not read(user.step) and moves.after(user.movers, _time(user.step, times)):
                _note(user, times, moves)
        _seen[doc.Name] = _parts(users, times, moves)
    except Exception as exc:
        _remember("info", "where the parts stood: %s" % exc)  # no-tr


def crossing(doc):
    """Some step of the design takes something from another part."""
    try:
        return bool(_users(doc).all)
    except Exception:
        return False


def expects(doc):
    """before_moves was told of a change that follow_moves has not looked at."""
    return doc.Name in _seen


def _parts(users, times, moves):
    found = {}
    for user in users:
        time = _time(user.step, times)
        parts = {name: moves.until(name, time) for name in user.holders}
        found[user.step.Name] = {name: _numbers(move) for name, move in parts.items() if move is not None}
    return found


def follow_moves(doc):
    """The captured Moves are what they are now: a step after one of them takes the parts where that puts them."""
    try:
        users = _users(doc).all
        if not users:
            return
        times = _times(doc)
        moves = _Moved(doc, times)
        for user in users:
            kept = read(user.step)
            if kept and not _stays(user.step) and _corrected(user.step, kept, _time(user.step, times), moves):
                _write(user.step, kept)
                _to_compute(user.step)
        before, now = _seen.pop(doc.Name, None), _parts(users, times, moves)
        for user in users if before is not None else ():
            was, will = before.get(user.step.Name), now[user.step.Name]
            if was is not None and not read(user.step) and not _alike(was, will):
                _to_compute(user.step)
    except Exception as exc:
        _remember("info", "where the parts stood: %s" % exc)  # no-tr


def _alike(one, other):
    """Two {name: numbers} say the same (no entry: no movement)."""
    still = App.Placement()
    for name in set(one) | set(other):
        a = _place(one[name]) if name in one else still
        b = _place(other[name]) if name in other else still
        if not a.isSame(b, SAME):
            return False
    return True


def _corrected(step, kept, time, moves):
    """`kept` with what the captured Moves before the step do now. True when that is something else."""
    changed = False
    for name, numbers in kept.items():
        was = _place(numbers[7:14]) if len(numbers) > 7 else App.Placement()
        will = moves.until(name, time) or App.Placement()
        if was.isSame(will, SAME):
            continue
        stood = will.multiply(was.inverse()).multiply(_place(numbers))
        kept[name] = _numbers(stood) + ([] if will.isIdentity() else _numbers(will))
        changed = True
    return changed


@contextlib.contextmanager
def history():
    """Inside, the parts are put where their captured Moves have them (the history marker went somewhere)."""
    _by_history[0] += 1
    try:
        yield
    finally:
        _by_history[0] -= 1


# -- the moment before a part moves ---------------------------------------------------------------------------------
def _note(user, times, moves):
    """What `user.step` uses stands, for it, where it is now, but for what its note has already."""
    kept = _noted(user, times, moves)
    if kept:
        _write(user.step, kept)


def _noted(user, times, moves):
    """The step's note with all it uses; None when it has that."""
    step = user.step
    doc, kept = step.Document, read(step)
    home = _home(step)
    own = home.Name if home is not None else ROOT
    back = None  # (one it began to use after its own body had moved: as it stands to that body now)
    if kept.get(own) is not None:
        back = _place(kept[own]).multiply(_now(doc, own).inverse())
    time, added = _time(step, times), False
    old = _stood_before(step)
    for name in sorted(user.holders | {ROOT, own} | set(user.loose)):
        if name in kept:
            continue
        place = old.get(name) or _now(doc, name)
        if place is None:
            continue
        if back is not None:
            place = back.multiply(place)
        part = moves.until(name, time)
        kept[name] = _numbers(place) + (_numbers(part) if part is not None else [])
        added = True
    return kept if added else None


def _stood_before(step):
    """What a copy pasted by 0.1.0-beta.7.1.1 has instead of the note: where its lead's body stood."""
    from . import bodies

    place = bodies.other_stood(step)
    if place is None:
        return {}
    lead = _lead(step)
    home = _home(step)
    if lead is None or home is None:
        return {}
    there = home.getGlobalPlacement().multiply(place)
    holder = _holder(lead)
    return {(holder or lead).Name: there}


def _before(part):
    """The body or component `part` is about to move."""
    doc = part.Document
    users = _users(doc)
    if part.Name in users.done or part.Name not in users.of:
        return
    times = _times(doc)
    moves = _Moved(doc, times)
    marker = _marker_time(doc, times)
    complete = True
    for user in users.of[part.Name]:
        time = _time(user.step, times)
        kept = read(user.step)
        if not kept and not _stays(user.step):
            if time >= marker or (_cause and _follows(user, time, times)):
                complete = False
                if time >= marker:
                    _to_compute(user.step)  # (once the marker goes on)
                continue  # (moved before the step: it takes the part where that puts it)
            if _by_history[0] and not moves.after(user.movers, time):
                complete = False
                continue
        _note(user, times, moves)
    if complete:
        users.done.add(part.Name)


def note_copies(pairs):
    """`pairs`: [(a step, its copy)] of a pasted component. It stands somewhere else, but its steps take from the parts
    that were not copied with it what the first ones do."""
    names = {first.Name: made.Name for first, made in pairs}
    originals = {made.Name: first for first, made in pairs}
    doc = pairs[0][0].Document if pairs else None
    users = {user.step.Name: user for user in _users(doc).all} if doc is not None else {}
    if not any(first.Name in users for first, _made in pairs):
        return
    times = _times(doc)
    moves = _Moved(doc, times)
    for first, made in pairs:
        user = users.get(first.Name)
        if user is None or (user.movers <= set(names) and not read(first) and not _by_design(first)):
            continue  # (all it uses was copied too, and stands as it stood)
        kept = {names.get(name, name): numbers for name, numbers in (_noted(user, times, moves) or read(first)).items()}
        for used in _used(made):  # (a copy that stands in no body, a step or a plane of one: laid where the first is)
            other = originals.get(used.Name)
            if other is None or _holder(used) is not None or used.TypeId in HOLDERS:
                continue
            holder = _holder(other)
            numbers = kept.get(names.get(holder.Name, holder.Name) if holder is not None else other.Name)
            if numbers:
                kept[used.Name] = numbers[:7]
        _put(made, json.dumps(kept, sort_keys=True))


def _lead(step):
    """The step a follower, a split-off piece or a pattern's body belongs to."""
    return getattr(step, "Source", None) or getattr(step, "Split", None) or getattr(step, "Pattern", None)


def hand_over(step, other):
    """`other` takes the place of `step` in the timeline (a Draft of another kind): it takes the parts where that did."""
    if other is not step and not _makes_its_body(step, other):
        enter(other, known(step))


def _makes_its_body(step, other):
    """`other`, in the place of `step`, starts a body of its own (a cut edited to New Body). That is made now, on the
    sketch where a person sees it: no part stood anywhere for it."""
    return _home(other) is not _home(step) and getattr(other, "BaseFeature", None) is None


def known(lead):
    """The note of a whole step: the one `lead` has, or (a Scale, a Mirror: it uses its own body alone) one of its
    hidden steps in other bodies. Read before a change of the step takes one of those away."""
    hidden = [obj for obj in lead.InList if getattr(obj, "Source", None) is lead]
    return next(filter(None, (read(one) for one in (lead, *hidden))), {})


def enter(step, kept):
    """`step`, made now, belongs to a step with the note `kept`: a hidden one in a body that was added to it later, or
    the one that is put in its place. It takes the parts where that did, as if it had been there from the start. What
    the note does not know (the body that was added) stood to the innermost part round it that it knows as now."""
    if not kept or not asks(step):
        return
    user = _User(step, _used(step))
    found = _filled(step, kept, user.holders | {ROOT} | set(user.loose))
    if _moves(step, found) is not None:
        _write(step, found)


def goes_on(step, other):
    """What is worked out for `step` until its block ends (asked_for) is for `other`, which takes its place, from here
    on: seen from that one's body, when it is made in another one (the first body of a cut was taken off its list)."""
    global _on
    home = _home(other)
    if _makes_its_body(step, other):
        _on = None
        return
    if home is None or home is _home(step):
        return
    try:
        kept = _whole(step) or known(step)
        _on = _moves(other, _filled(other, kept, set(kept) | {holder.Name for holder in _chain(home)}))
    except Exception as exc:
        _remember("info", "where the parts stood for %s: %s" % (other.Label, exc))  # no-tr


def _filled(step, kept, names):
    """The places of `names` and of the step's own body for a note of `step`: those in `kept`, the others by them."""
    doc, home = step.Document, _home(step)
    own = home.Name if home is not None else ROOT
    times, moves, found = _times(doc), None, {}
    with of(None):
        for name in sorted(set(names) | {own}):
            if name in kept:
                found[name] = kept[name]
                continue
            place = _now(doc, name)
            if place is None:
                continue
            for holder in _chain(doc.getObject(name)) if name != ROOT else ():
                if holder.Name in kept:
                    place = _place(kept[holder.Name]).multiply(_now(doc, holder.Name).inverse()).multiply(place)
                    break
            moves = moves or _Moved(doc, times)
            part = moves.until(name, _time(_lead(step) or step, times))
            found[name] = _numbers(place) + (_numbers(part) if part is not None else [])
    return found


def renamed(text, names):
    """A note for the copy of its step in another design. `names`: {a name: the one there}, "" for the design itself."""
    try:
        kept = json.loads(text)
        return json.dumps({names.get(name, name): kept[name] for name in sorted(kept)}, sort_keys=True)
    except ValueError:
        return text


@contextlib.contextmanager
def stays_put():
    """Inside, something goes into another component and stands where it stood: its Placement changes, but it is no move
    (and half way it stands somewhere else)."""
    _same_place[0] += 1
    try:
        yield
    finally:
        _same_place[0] -= 1
        _index.clear()  # (what is in what is another now)


# -- a step that moves parts ----------------------------------------------------------------------------------------
def _follows(user, time, times):
    """Whether what moves the parts now stands before the step in the timeline."""
    if _stays(user.step):
        return False
    for by, joint in _cause:
        at = times.get(by) if by is not None else -1
        if at is None or at > time:
            return False
        if joint and not _joined_before(user, time, times):
            return False
    return True


def _joined_before(user, time, times):
    """A part the step uses is held by a joint that stands before it (one put on a joint after the step stood free
    when the step was made: what the joints before it do now is not the step's)."""
    from . import joints

    doc = user.step.Document
    for name in user.movers:
        part = doc.getObject(name)
        if part is not None and any(times.get(one.Name, len(times)) < time for one in joints.joints_of(part)):
            return True
    return False


@contextlib.contextmanager
def caused_by(doc, step=None, joint=False):
    """In this block parts move by what `step` (a joint whose values were edited, a pattern, a Derive) says: a step
    after it in the timeline goes along, one before it does not. None: by the joints there are, whose geometry
    changed."""
    by = step.Name if step is not None else None
    try:
        users = _users(doc).all if not doc.Transacting else []
        before = {name: _now(doc, name) for user in users for name in user.holders | {ROOT}}
    except Exception:
        users, before = [], {}
    _cause.append((by, joint))
    try:
        yield
    finally:
        _cause.pop()
        try:
            if any(not _same(place, _now(doc, name)) for name, place in before.items()):
                _go_along(doc, users, before, by, joint)
        except Exception as exc:
            _remember("info", "where the parts stood: %s" % exc)  # no-tr


def _same(one, other):
    return one is not None and other is not None and one.isSame(other, SAME)


def _go_along(doc, users, before, by, joint):
    times = _times(doc)
    _cause.append((by, joint))
    try:
        found = [user for user in users if _follows(user, _time(user.step, times), times)]
    finally:
        _cause.pop()
    for user in found:
        step, kept = user.step, read(user.step)
        home = _home(step)
        own = home.Name if home is not None else ROOT
        old, new, went = before[own], _now(doc, own), False
        for name in user.holders | {ROOT}:
            if name == own or before.get(name) is None or _now(doc, name) is None:
                continue
            was = old.inverse().multiply(before[name])
            will = new.inverse().multiply(_now(doc, name))
            if was.isSame(will, SAME):
                continue
            went = True
            if name in kept and own in kept:
                at = _place(kept[own])
                stood = at.inverse().multiply(_place(kept[name]))
                stood = will if stood.isSame(was, SAME) else will.multiply(was.inverse()).multiply(stood)
                kept[name][:7] = _numbers(at.multiply(stood))
        if went:
            if kept:
                _write(step, kept)
            _to_compute(step)


def _to_compute(step):
    from . import drafting, split

    # (a split has its pieces where it was computed)
    for one in (step.Split, step) if split.is_piece(step) else (step,):
        if one is not None:
            one.touch()
            if one.TypeId == DRAFT:
                drafting.plane_went(one)


# -- the button -----------------------------------------------------------------------------------------------------
def _steps_of(step):
    """`step` with the hidden ones it has in other bodies."""
    from . import extrude_bodies, modify_bodies, move, pattern, split

    found = [step] + helpers(step) + extrude_bodies.followers_of(step) + modify_bodies.followers_of(step)
    if split.is_split(step):
        found += [user for user in step.InList if split.is_piece(user)]
    if pattern.is_body_pattern(step):
        found += [user for user in step.InList if pattern.is_body_copy(user)]
    for one in list(found):
        found += [user for user in one.OutList + one.InList if extrude_bodies.is_merge(user)]
    if getattr(step, "BossGroup", ""):  # (a boss's other side and its screws)
        found += [obj for obj in step.Document.Objects if getattr(obj, "BossGroup", "") == step.BossGroup]
    if getattr(step, "MoveId", ""):  # (the same Move of other bodies)
        found += move.steps_of(step.MoveId, step.Document)
    return list(dict.fromkeys(found))


def _drawn_on(step):
    """Names of what the step was drawn on: its profile, or what that is a copy of, and the plane of a Box or a Coil."""
    found, known = set(), step.PropertiesList
    profile = getattr(step, "Profile", None)
    profile = profile[0] if isinstance(profile, (tuple, list)) and profile else profile
    if hasattr(profile, "PropertiesList"):
        found.add(profile.Name)
        if COPY_FROM in profile.PropertiesList:
            found |= {obj.Name for obj, _subs in profile.Support}
    for prop in DRAWN_ON:
        if prop in known and _is_of_another(step, getattr(step, prop)):
            found.add(json.loads(getattr(step, prop))["ref"][0])
    return found


def _went_off(step):
    """Only the step's own part has moved, and all it has from outside is what it was drawn on. A part drawn there and
    then moved to its place is the usual way to go on, nothing to ask about."""
    home, drawn, kept = _home(step), _drawn_on(step), read(step)
    if not drawn or not kept:
        return False
    own = _chain(home) if home is not None else []

    def still(holder):
        return holder in own or holder.Name not in kept or _now(step.Document, holder.Name).isSame(
            _place(kept[holder.Name]), SAME
        )

    return all(obj.Name in drawn and all(still(holder) for holder in _chain(obj)) for obj in _used(step))


def moved_parts(step):
    """The bodies and components `step` uses, its own too, that stand elsewhere now than they stood for it. None of
    them when they moved together: that changes nothing for it."""
    found = []
    for one in _steps_of(step):
        if _went_off(one):
            continue
        moves = _moves(one) or {}
        if not any(move is not None for name, move in moves.items() if name) and not goes_another_way(one):
            continue
        for name, numbers in read(one).items():
            obj = one.Document.getObject(name) if name else None
            if obj is not None and obj not in found and obj.TypeId in HOLDERS and not _now(obj.Document, name).isSame(
                _place(numbers), SAME
            ):
                found.append(obj)
    # (of a component and the bodies in it: the component)
    return [obj for obj in found if not any(holder in found for holder in _chain(obj) if holder is not obj)]


def goes_another_way(step):
    """The step's own component was turned, and what the step keeps in the design's coordinates with it."""
    if not _by_design(step) or _home(step) is None or type(step.Proxy).__name__ == "AlignFeature":
        return False  # (an Align's movement was worked out from what it was aligned to, not said by a person)
    with of(step):
        if fixed() is None:
            return False
        movement = getattr(step, "Movement", None)
        return movement is None or not as_meant(movement).isSame(movement, SAME)


def use_now(step):
    """`step` takes the parts where they stand now. The caller builds it again (its dialog) or recomputes, and holds the
    undo step."""
    from . import extrude, extrude_to_point, pattern, scale

    for one in _steps_of(step):
        if read(one):
            _pending.get(one.Document.Name, {}).pop(one.Name, None)
            _put(one, "")
            # (these keep, besides, where a reference stood when it was picked)
            for module in (extrude, extrude_to_point, pattern, scale):
                module.frames_now(one)
            _to_compute(one)
    _index.pop(step.Document.Name, None)


# -- the watch ------------------------------------------------------------------------------------------------------
class _Watch:
    slotBeforeChangeObjectProperties = WATCHED

    def slotBeforeChangeObject(self, obj, prop):
        if prop not in WATCHED:
            return
        try:
            doc = obj.Document
            if _same_place[0] or doc_epoch.reading(obj) or doc.Transacting or doc.Recomputing:
                return
            if prop == "Placement":
                if obj.TypeId in HOLDERS:
                    _before(obj)
            elif getattr(obj, "Fission180Type", "") == MOVE and doc.Name not in _seen:
                before_moves(doc)
        except Exception as exc:
            _remember("info", "where the parts stood: %s" % exc)  # no-tr

    def slotStartSaveDocument(self, doc, _name=None):
        try:
            if _pending.get(doc.Name):
                _flush(doc)
        except Exception as exc:
            _remember("info", "where the parts stood: %s" % exc)  # no-tr

    def slotRecomputedDocument(self, doc):
        if in_pieces.unfinished(doc):  # (the end of a piece: the whole is judged, and written to, after the last one)
            return self._again(doc)
        try:
            other_than_saved.computed(doc)
        except Exception as exc:
            _remember("info", "the steps as they were saved: %s" % exc)  # no-tr
        _index.pop(doc.Name, None)
        if _pending and not doc.HasPendingTransaction and not App.getActiveTransaction():
            self.slotStartSaveDocument(doc)  # (in an undo step it would go with that one's Undo)

    def _again(self, doc, *_args):
        _index.pop(doc.Name, None)

    slotOpenTransaction = _again
    slotCommitTransaction = _again

    def slotAbortTransaction(self, doc):
        self._again(doc)
        _seen.pop(doc.Name, None)

    slotUndoDocument = slotRedoDocument = slotAbortTransaction

    def slotCreatedObject(self, obj):
        if _index:
            _index.pop(obj.Document.Name, None)

    def slotDeletedObject(self, obj):
        self.slotCreatedObject(obj)
        if other_than_saved.kept():
            other_than_saved.gone(obj.Document, obj.Name)

    def slotDeletedDocument(self, doc):
        other_than_saved.gone(doc)
        for kept in (_index, _pending, _seen):
            kept.pop(doc.Name, None)


_watch = [None]


def watch():
    """From the first body on (bodies.py asks for it)."""
    if _watch[0] is None:
        _watch[0] = _Watch()
        App.addDocumentObserver(_watch[0])
        doc_opened.on_opened(other_than_saved.opened)


try:
    watch()
except Exception:  # (without FreeCAD: a test of the plain functions)
    pass
