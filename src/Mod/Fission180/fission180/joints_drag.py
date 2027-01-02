# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Component Drag: press the left button on a component in the canvas and drag it.
It moves within the freedom its joints leave it (a revolute arm turns, a slider slides, a
component held by nothing moves in the plane facing you), live, and the whole drag is one
undo step. Grounded components and components held to them by rigid joints stay where
they are (a note says why). Joint limits stop the motion; with contact sets on, the parts
stop where they touch. Motion links make their other joint follow.

This is the only place a canvas drag moves components (the Move dialog is components-2's).
The mouse reaches it through selection_ui's view filter: a press that moves more than a
few pixels on a component (not inside a command, not in a sketch, no Shift / Ctrl) is a
component drag instead of a selection box. The maths is in motion_core.py, the plan of
what moves in joints.drag_plan. Spec: docs/fission180/parity/joints.md, "Dragging".
"""

import FreeCAD as App

from . import busy, contact, doc_epoch, joints, joints_reach, log, mechanism, model_names
from . import motion_core, moved_parts, preview, tangent, warn
from .i18n import tr

PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180"  # no-tr
KEY = "ComponentDrag"
SLICE = 0.1  # s of finding out what is in the way until the window lives for a moment (DragSession._later)
WINDOW_MS = 400  # let go while that still goes on: the window with Cancel comes after so long
_STATE = {"session": None, "last": None}


# -- the SELECT menu's Component Drag tick ---------------------------------------------------------
def enabled():
    try:
        return bool(App.ParamGet(PARAMS).GetBool(KEY, True))
    except Exception:
        return True


def set_enabled(on):
    App.ParamGet(PARAMS).SetBool(KEY, bool(on))
    log("Component Drag %s" % ("on" if on else "off"))


def toggle():
    set_enabled(not enabled())


def reset():
    """Back to Fusion's default (on): the test harness calls this before each scenario."""
    try:
        App.ParamGet(PARAMS).RemBool(KEY)
    except Exception:
        pass


def active():
    """The drag under way (tests), or None."""
    return _STATE["session"]


def last():
    """What the last drag did (tests): a dict, or None."""
    return _STATE["last"]


# -- the pointer ----------------------------------------------------------------------------------
def _coin_pixel(gl, pos):
    ratio = gl.devicePixelRatioF()
    return pos.x() * ratio, (gl.height() - pos.y()) * ratio


def ray(view, gl, pos):
    """(origin, direction) of the line from the eye through widget pixel `pos`."""
    x, y = _coin_pixel(gl, pos)
    point = App.Vector(view.getPoint(int(round(x)), int(round(y))))
    try:
        perspective = view.getCameraType() == "Perspective"
    except Exception:
        perspective = False
    if perspective:
        cam = view.getCameraNode()
        eye = App.Vector(*cam.position.getValue())
        direction = point - eye
        if direction.Length < 1e-9:
            direction = App.Vector(view.getViewDirection())
        return eye, direction.normalize()
    direction = App.Vector(view.getViewDirection()).normalize()
    return point - direction * 10000.0, direction


def _t(v):
    return (float(v.x), float(v.y), float(v.z))


def _pick_at(view, gl, pos):
    """(part, grab point) under widget pixel `pos`: the nearest solid of a component or body
    there (a joint's glyph drawn over it does not hide it), else (None, None)."""
    x, y = _coin_pixel(gl, pos)
    pixel = (int(round(x)), int(round(y)))
    infos = []
    try:
        infos = list(view.getObjectsInfo(pixel) or [])
    except Exception:
        infos = []
    if not infos:
        try:
            info = view.getObjectInfo(pixel)
            infos = [info] if info else []
        except Exception:
            infos = []
    for info in infos:
        part, grab = _part_of_info(info)
        if part is not None:
            return part, grab
        try:
            obj = App.getDocument(info["Document"]).getObject(info["Object"])
        except Exception:
            obj = None
        if obj is not None and not joints.is_assembly_piece(obj):
            break  # something else is in front (a sketch, a plane): not a component drag
    return None, None


def _part_of_info(info):
    if not info or not info.get("Object"):
        return None, None
    doc = App.getDocument(info["Document"]) if info.get("Document") else App.ActiveDocument
    root = info.get("ParentObject")
    sub = info.get("SubName") or ""
    if root is None:
        root = doc.getObject(info.get("Object"))
        sub = info.get("Component") or ""
    elif isinstance(root, str):
        root = doc.getObject(root)
    if root is None:
        return None, None
    pick = joints.resolve_selection(root, sub, App.Vector(info["x"], info["y"], info["z"]))
    if pick is None or not pick.element.startswith(("Face", "Edge", "Vertex")):
        return None, None
    obj = pick.obj
    try:
        if obj.TypeId.startswith("Sketcher") or obj.isDerivedFrom("Part::Datum"):
            return None, None
        if not obj.Shape.Solids:
            return None, None
    except Exception:
        return None, None
    return pick.part, App.Vector(info["x"], info["y"], info["z"])


def _in_design():
    """Component Drag belongs to the Design workspace: Animation, Simulation and Manufacture
    never change the design (a drag in Animation moved the part in the design itself, and Undo
    there does not take a step of the design back). Electronics does: its 3D PCB tab is the
    design's own 3D view, and a part dragged there takes its footprint along."""
    from . import workspace_switch

    return workspace_switch.other("electronics", App.ActiveDocument) is None


def can_start(gl, view, pos):
    """True when a drag starting at widget pixel `pos` is a Component Drag."""
    if not enabled() or not _in_design():
        return False
    part, _grab = _pick_at(view, gl, pos)
    return part is not None and joints.takes_part_in_assembly(part)


def start(gl, view, pos):
    """Start a Component Drag at widget pixel `pos` (where the button went down), or return
    None when what is there is not a component that drags (the press then draws a box)."""
    try:
        if not enabled() or _STATE["session"] is not None or not _in_design():
            return None
        part, grab = _pick_at(view, gl, pos)
        if part is None or not joints.takes_part_in_assembly(part):
            return None
        session = DragSession(part.Document, view, gl, part, grab)
        _STATE["session"] = session
        return session
    except Exception as exc:
        warn("Component Drag: %s" % exc)
        return None


def _close_step(doc, abort=False):
    """End the drag's undo step and its pending name (commitTransaction / abortTransaction
    leave the name pending when the step holds no change: the next change anywhere would
    open a step under it)."""
    try:
        if abort:
            doc.abortTransaction()
        else:
            doc.commitTransaction()
    finally:
        try:
            App.closeActiveTransaction(abort)
        except Exception:
            pass


# -- one drag -------------------------------------------------------------------------------------
class DragSession:
    """One press-move-release on a component: everything starts from where the parts stood
    at the press, so nothing drifts; release keeps it (one undo step), Esc puts it back."""

    @busy.says(tr("Getting the parts ready to move"))
    def __init__(self, doc, view, gl, part, grab):
        self.doc = doc
        self.view = view
        self.gl = gl
        self.part = part
        self.grab = App.Vector(grab)
        self.plan = joints.drag_plan(part)
        self.kind = self.plan["kind"]
        self.moved = False
        self.done = False
        self.blocked_by = None
        self.prev_turn = 0.0
        self.values = None  # (angle, slide) the joint reads now
        self.told = False
        self.joint = None
        self.waits = None  # the pointer's place while what is in the way is found out (_later)
        self.after = None  # ... where it went meanwhile
        self.works = False  # ... it is being found out, and the window lives now and then (_breathe)
        self.off = False  # ... Esc came
        self.window = None  # ... the button came up: the ProgressWindow
        self.stood = None  # where the parts are shown while they are tried elsewhere (_follow)
        self.line = None  # ... what busy.py says meanwhile
        self.heard = 0  # how many pairs contact does not count for were told so far
        self.step = None  # moved_parts.Step: whether anything is to be computed at the end
        self.rides = None  # joints.riding of what a free drag moves: the parts and where they stood, or ()
        if self.kind == "held":
            self._tell(self.plan["why"])
            log("Component Drag: %s" % self.plan["why"])
            self.start_places = None
            _STATE["last"] = {
                "part": part.Name,
                "kind": "held",
                "moved": False,
                "why": self.plan["why"],
            }
            return
        self.step = moved_parts.Step(doc)
        moved_parts.watch_history()
        doc_epoch.in_motion(self, True)
        try:
            self._begin()
        except Exception:
            _close_step(doc, abort=True)
            self._let_go()
            raise

    def _begin(self):
        """The drag moves something: its undo step, where everything stands, what moves along."""
        doc, part, view = self.doc, self.part, self.view
        doc.openTransaction(tr("Drag {part}", part=part.Label))
        movers = self.plan.get("movers") or [part]
        joints.remember_places(doc, movers)
        self.start_places = joints.placements(doc)
        self.rest_before = joints.rest_values(doc)  # Fusion's Rest: see finish()
        self.view_dir = App.Vector(view.getViewDirection()).normalize()
        if getattr(part, "ElecPart", ""):  # a part of a circuit board slides on the board (electronics_board3d)
            self.view_dir = part.getGlobalPlacement().Rotation.multVec(App.Vector(0, 0, 1))
        joint = self.plan.get("joint")
        if joint is not None:
            self.joint = joint
            self.start_values = joints.value(joint)
            self.values = self.start_values
            j2 = joints.jcs_global(joint, 1)
            self.center = j2.Base
            self.axis = j2.Rotation.multVec(App.Vector(0, 0, 1))
            slide_axis = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}[joints.slide_axis(joint)]
            self.slide_dir = j2.Rotation.multVec(App.Vector(*slide_axis))
        else:
            self.joint = None
        self.path = None
        self.whole = self._whole_mechanism()
        if self.whole is not None:
            self.kind = "mechanism"
            joints.remember_places(doc, [p for p, _body, _seen in self.whole.parts.values()])
            pairs = []  # (it minds its own: mechanism.Mechanism.bumpers)
            self._tell_ignored()
        else:
            moving = contact.moved_by(joint) if joint is not None else {}
            moving.update({p.Name: "dragged" for p in movers})
            pairs = contact.pairs_between(doc, moving)
        self.contact = contact.Watcher(pairs)
        self.pairs = self.contact.pairs
        if self.whole is not None:
            pass
        elif (
            joint is not None
            and joints.motions_of(joint)
            and getattr(joint, "JointType", "") in joints.HOLDABLE
            and joints_reach.loops(joint)
        ):
            # a closed loop goes where its other joints let it, and back the same way
            self.path = joints_reach.LoopPath(
                joint, self.plan.get("anchor"), self._place, pairs=self.contact
            )
        log(
            "Component Drag: %s (%s%s)"
            % (part.Label, self.kind, ", %s" % joint.Label if joint is not None else "")
        )

    def _whole_mechanism(self):
        """The mechanism.Mechanism this drag moves, or None when one joint (or none) does."""
        movers = self.plan.get("movers") or [self.part]
        if self.joint is None and not any(tangent.of_part(p) for p in movers):
            return None
        try:
            whole = mechanism.Mechanism(self.part, push=True)
            return whole if whole.whole() else None
        except Exception as exc:
            warn("Component Drag: one joint at a time: %s" % exc)
            return None

    def _tell(self, text):
        if self.told:
            return
        self.told = True
        try:
            from . import commands

            commands.tell(text)
        except Exception:
            log(text)

    def _tell_ignored(self):
        """Say it when contact does not count between some of the parts (in a big design that is
        found as they begin to move)."""
        watch = self.whole.watch if self.whole is not None else self.contact
        found = 0 if watch is None else len(watch.ignored)
        if found > self.heard:
            self.heard, self.told = found, False
            self._tell(contact.ignored_text(watch))

    # -- moves ----------------------------------------------------------------------------------
    @busy.says(tr("Moving the parts"))
    def follow(self, pos, at_once=False):
        """The pointer is at widget pixel `pos`: put the parts where the drag says. In a big design
        that may take a while: it goes on later (_later), or `at_once`. They end at the same place."""
        if self.done or self.kind == "held":
            return
        if self.works or (self.waits is not None and pos is not self.waits):
            self.after = pos  # (one place after the other: none would ever be done)
            return
        self._follow(pos, at_once)

    def _follow(self, pos, at_once=False):
        slice = None if at_once else SLICE
        try:
            origin, direction = ray(self.view, self.gl, pos)
            o, d = _t(origin), _t(direction)
            if self.whole is not None:
                self._along_mechanism(o, d, slice)
            else:
                self.contact.begin(slice)
                if self.contact.later:
                    self.stood = joints.placements(self.doc)
                try:
                    if self.kind == "free":
                        self._free(o, d)
                    else:
                        self._along_joint(o, d)
                except contact.NotYet:
                    joints.apply_placements(self.doc, self.stood)
                    raise
                finally:
                    self.stood = None
            self.moved = True
            self.waits = None
            if self.whole is not None or self.contact.later:
                self._tell_ignored()
        except contact.CalledOff:
            self.waits = None
        except contact.NotYet as wait:
            self.moved = True
            self._later(pos, wait)
        except Exception as exc:
            self.waits = None  # (or _go_on would ask for the same for ever)
            warn("Component Drag: %s" % exc)

    def _place(self, joint, angle, slide):
        joints.place_joint(joint, angle, slide, self.plan["side"], movers=self.plan["movers"])

    def _restore(self):
        joints.apply_placements(self.doc, self.start_places)

    def _along_mechanism(self, o, d, slice=None):
        """Everything that hangs together moves so that the pressed point comes as near the
        pointer as it can (mechanism_core)."""
        whole = self.whole
        goal = whole.core.grab(whole.body, _t(self.grab), o, d)
        self.blocked_by = whole.go(goal, slice=slice)
        whole.write()
        if self.joint is not None:
            self.values = joints.value(self.joint)

    def _later(self, pos, wait):
        """What may be in the way in a big design takes a while to find out: the mouse move ends, and it
        goes on from a timer (_go_on). The parts come after the pointer when it is known."""
        from .compat import QtCore

        self.waits = pos
        if self.line is None:
            self.line = busy.begin(tr("Moving the parts"))
        busy.step(*wait.said)
        if App.GuiUp:  # (without a window nothing would ever run it)
            QtCore.QTimer.singleShot(0, self._go_on)

    def _line_off(self):
        if self.line is not None:
            busy.end(self.line)
            self.line = None

    def _go_on(self):
        """The rest of it, with the window alive all along: the mouse, Esc and the button that comes up
        are heard in between (_breathe) and heeded here."""
        if self.done or self.works or self.waits is None:
            return
        watch = self.whole.watch if self.whole is not None else self.contact
        self.works, watch.pump = True, self._breathe
        try:
            while self.waits is not None and not self.off:
                self._follow(self.waits)
                if self.after is not None:
                    self.waits, self.after = self.after, None
        except Exception as exc:
            warn("Component Drag: %s" % exc)
        self.works, watch.pump, self.waits = False, None, None
        ended, self.window = self.window, None
        if ended is not None:
            ended.close()
        self._line_off()
        if self.off:
            self.cancel()
        elif ended is not None:
            self.finish()

    def _breathe(self, what, done, whole):
        """The window's events, in the middle of finding out what is in the way: the parts are shown
        where they were, and nothing but this drag may change them."""
        tried = None
        if self.stood is not None:
            tried = joints.placements(self.doc)
            joints.apply_placements(self.doc, self.stood)
        if self.window is not None:
            self.window.set(done / float(max(whole, 1)))
            self.window.pump()
            self.off = self.off or self.window.cancelled()
        else:
            self._events()
        if self.off:
            raise contact.CalledOff(what, done, whole)
        if tried is not None:
            joints.apply_placements(self.doc, tried)

    @staticmethod
    def _events():
        from .compat import QtCore, QtWidgets

        if App.GuiUp:
            QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 20)

    def _end_later(self):
        """The button came up before it was known what is in the way: True when _go_on ends the drag,
        behind a window with Cancel (nothing else can be done to the design until then)."""
        if self.waits is None or not (App.GuiUp or self.works):
            return False
        if self.window is None and not self.off:
            from . import progress_window

            self._line_off()
            self.window = progress_window.ProgressWindow(tr("Moving the parts"), after_ms=WINDOW_MS)
        return True

    def _free(self, o, d):
        move = motion_core.free_move_from_ray(_t(self.grab), _t(self.view_dir), o, d)
        if move is None:
            return
        movers = self.plan["movers"]
        if self.rides is None:
            self._restore()
            self.rides = joints.riding(self.doc, movers)

        def put(fraction):
            shift = App.Placement(App.Vector(*move) * fraction, App.Rotation())
            if self.rides:
                joints.ride(self.rides, shift)
                return
            self._restore()
            joints.move_parts(movers, shift)

        self._with_contact(put)
        if not self.rides:
            joints.solve(self.doc)

    def _along_joint(self, o, d):
        joint = self.joint
        kind = motion_core.DRAG_KIND.get(joints.fusion_type(joint))
        sign = 1.0 if self.plan["side"] == 0 else -1.0
        a0, s0 = self.start_values
        grab = _t(self.grab)
        target_angle = target_slide = None
        move = turn = None
        if kind in ("slide", "turn+slide"):
            ds = motion_core.slide_from_ray(grab, _t(self.slide_dir), o, d)
            if ds is not None:
                target_slide = s0 + sign * ds
                grab = _t(self.grab + self.slide_dir * ds)
        if kind in ("turn", "turn+slide"):
            dt = motion_core.turn_from_ray(
                _t(self.center), _t(self.axis), grab, o, d, previous=self.prev_turn
            )
            if dt is not None:
                self.prev_turn = dt
                target_angle = a0 + sign * dt
        if kind == "plane":
            move = motion_core.plane_move_from_ray(grab, _t(self.axis), o, d)
        if kind == "ball":
            turn = motion_core.ball_turn_from_ray(_t(self.center), grab, o, d)
        movers = self.plan["movers"]
        side = self.plan["side"]
        if target_angle is not None or target_slide is not None:
            lead = None
            tied = joints.own_ratio(joint)
            if tied is not None and target_angle is not None and target_slide is not None:
                # a screw (its turn tied to its slide): the pointer leads with the motion it
                # asks more of, counted in the same units
                first, _second, ratio, _offset = tied
                turned, slid = abs(target_angle - a0), abs(target_slide - s0)
                if first == "angle":
                    lead = "slide" if slid > abs(ratio) * turned else "angle"
                else:
                    lead = "angle" if turned > abs(ratio) * slid else "slide"
            target_angle, target_slide = joints.clamp_values(
                joint, target_angle, target_slide, lead=lead
            )
            if self.path is not None:
                self.values = self.path.go(target_angle, target_slide)
                self.blocked_by = self.path.hit
                return

            def put(fraction):
                self._restore()
                angle = slide = None
                if target_angle is not None:
                    angle = a0 + (target_angle - a0) * fraction
                if target_slide is not None:
                    slide = s0 + (target_slide - s0) * fraction
                joints.place_joint(joint, angle, slide, side, movers=movers)
                joints.follow_links(joint)

            self._with_contact(put)
        elif move is not None or turn is not None:

            def put(fraction):
                self._restore()
                if move is not None:
                    shift = App.Vector(*move) * fraction
                    joints.move_parts(movers, App.Placement(shift, App.Rotation()))
                else:
                    rot = joints.from_frame(((0.0, 0.0, 0.0), turn)).Rotation
                    if fraction < 1.0:
                        axis, angle = rot.Axis, rot.Angle * fraction
                        rot = App.Rotation(axis, angle * 57.29577951308232)
                    c = self.center
                    about = (
                        App.Placement(c, App.Rotation())
                        * App.Placement(App.Vector(), rot)
                        * App.Placement(c * -1, App.Rotation())
                    )
                    joints.move_parts(movers, about)

            self._with_contact(put, turned=turn is not None)
        else:
            return
        code = joints.solve(self.doc, keep=self.plan.get("anchor"), hold=joint)
        if code not in (0,):
            # the other joints cannot follow there: the drag stops where it last could
            self._restore()
            if self.values is not None and self.values != self.start_values:
                joints.place_joint(joint, self.values[0], self.values[1], side, movers=movers)
                joints.follow_links(joint)
                joints.solve(self.doc, keep=self.plan.get("anchor"))
            return
        self.values = joints.value(joint)

    def _with_contact(self, put, turned=False):
        """Put the parts at the whole move, or (contact sets on and they run into each
        other) at the last place on the way there where they still only touch."""
        if not self.contact:
            put(1.0)
            return
        # (how far the parts go: a ball turns them, everything else moves them all alike)
        put(0.0)
        reach = 2.0 * self.contact.reach(self.center) if turned else 0.0
        before = [joints.global_placement(p) for p in self.plan["movers"]]
        put(1.0)
        after = [joints.global_placement(p) for p in self.plan["movers"]]
        way = max([(a.Base - b.Base).Length for a, b in zip(after, before)] or [0.0]) + reach
        touched = []

        def blocked(fraction):
            put(fraction)
            pair = self.contact.blocked()
            if pair is not None:
                touched[:] = [pair]
            return pair is not None

        def room():
            return self.contact.room / max(way, 1e-9)

        pieces = motion_core.pieces_for(way, self.contact.thin)
        fraction = motion_core.first_touch(blocked, pieces, room=room if self.contact.later else None)
        self.blocked_by = touched[0] if fraction < 1.0 and touched else None
        put(fraction)

    # -- the end ------------------------------------------------------------------------------
    @busy.says(tr("Moving the parts"))
    def finish(self):
        """The button came up: keep where the parts are (one undo step)."""
        if self.done or self._end_later():
            return
        self.done = True
        _STATE["session"] = None
        if self.kind == "held" or self.start_places is None:
            return
        try:
            self._line_off()
            if self.waits is not None:  # (let go before it was known what is in the way)
                for pos in (self.waits, self.after):
                    if pos is not None:
                        self._follow(pos, at_once=True)
                self.waits = self.after = None
            if self.moved and self.whole is not None:
                self.whole.count_turns()
                if joints.needs_solve(self.doc):  # (never seen: the joints hold as they are)
                    joints.solve(self.doc, keep=self.plan.get("anchor"))
            if self.moved:
                # Fusion's Rest: a joint with a rest position goes back to it once its
                # component is let go (only the joints this drag moved)
                if self.whole is not None and self.whole.bumpers:
                    self.whole.let_go()  # (it pushes on its way back, and may be held)
                    back = []
                else:
                    back = joints.settle_rest(self.doc, self.rest_before)
                if back:
                    self.rested = [j.Name for j in back]
            moved = self.moved and self._changed()
            # (nothing to compute unless something is built from where the components stand)
            settled = self.step.settle(more=not moved)
            with model_names.same_sizes():
                _close_step(self.doc, abort=not moved)
            if not moved:
                self.step.settle()  # (taken back: nothing is left to compute)
            elif not settled:
                preview.recompute(self.doc)
            self._report(moved)
        except Exception as exc:
            warn("Component Drag: %s" % exc)
        self._let_go()

    def cancel(self):
        """Esc while dragging: everything goes back where it was."""
        if self.done:
            return
        if self.works:  # (_go_on does it, as soon as it hears of it)
            self.off = True
            return
        self.done = True
        _STATE["session"] = None
        if self.kind == "held" or self.start_places is None:
            return
        try:
            self._restore()
            joints.solve(self.doc)
            _close_step(self.doc, abort=True)
            if not self.step.settle():
                preview.recompute(self.doc)
            self._report(False)
            log("Component Drag cancelled")
        except Exception as exc:
            warn("Component Drag: %s" % exc)
        self._let_go()

    def _let_go(self):
        """No more moves come: the browser and the timeline look at the design again (on their
        next tick)."""
        self._line_off()
        doc_epoch.in_motion(self, False)
        self.step.drop()

    def _changed(self):
        now = joints.placements(self.doc)
        for name, values in self.start_places.items():
            if name == joints.ANGLES_KEY:
                continue
            if now.get(name) is None:
                continue
            if any(abs(a - b) > 1e-9 for a, b in zip(values, now[name])):
                return True
        return False

    def _report(self, moved):
        record = {"part": self.part.Name, "kind": self.kind, "moved": moved}
        if getattr(self, "rested", None):
            record["rested"] = list(self.rested)
        if self.joint is not None:
            record["joint"] = self.joint.Name
            record["values"] = joints.value(self.joint)
        if self.blocked_by is not None:
            record["contact"] = [p.Name for p in self.blocked_by]
        _STATE["last"] = record
        if moved:
            log(
                "Component Drag: %s moved%s"
                % (
                    self.part.Label,
                    (
                        (
                            " (%s at %.2f°, %.3f mm)"
                            % ((self.joint.Label,) + tuple(record["values"]))
                        )
                        if self.joint is not None
                        else ""
                    ),
                )
            )
