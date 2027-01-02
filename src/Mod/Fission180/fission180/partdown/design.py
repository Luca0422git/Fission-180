# SPDX-License-Identifier: LGPL-2.1-or-later
"""Builds a planned Partdown design (plan.py): a component for each part, linked copies and mirror images for
its other uses, materials and colours, the joints (no Qt).

Parts that only cut or fill others stand in one component of their own, "Construction shapes", each once,
together with the shapes that a gap makes larger. The caller holds the undo step."""

import copy
import json

import FreeCAD as App

from .. import failed_steps, warn
from . import build, design_files, finished, jointing, larger, now, placing, sets, store, values
from ..i18n import tr

TOOLS = "Construction shapes"  # no-tr (a name in the design)
BY = "Fission180PartdownBy"  # on a larger copy: by how much
GAP = "Fission180PartdownGap"  # on a larger copy made of the same steps: by how much, and whose names that has
_placement = jointing.placement
FLAT_OR_ROUND = ("Plane", "Cylinder", "Cone", "Sphere", "Toroid")
NORMAL = {"yz": (1.0, 0.0, 0.0), "xz": (0.0, 1.0, 0.0), "xy": (0.0, 0.0, 1.0)}


class Cancelled(Exception):
    """The person pressed Cancel."""


class Design(jointing.Joints, design_files.Files):
    """One import. `tell(text, done, of)` is called before each step and says False to cancel."""

    stopped = None  # what stopped it: Cancel in the window, or whatever tell() raised (the AI's Stop)

    def __init__(self, doc, plan, parent=None, tell=None, shapes=None):
        self.doc, self.plan, self.parent = doc, plan, parent
        self.had = {o.ID for o in doc.Objects}  # (what is new after this is the import's)
        self.own = set()  # the numbers of objects that were the import's before (an update)
        self.tell = tell
        self.shapes = shapes  # finished.Finished: from the design's STEP file, for parts that cannot be built
        self.things = {t["id"]: t for t in plan["parts"] + plan["assemblies"]}
        self.main = plan["assemblies"][-1] if plan["assemblies"] else None
        self.homes = {}  # part or assembly -> its component (the original)
        self.bodies = {}  # part -> its body
        self.names = {}  # part -> its user parameters
        self.builders = {}
        self.used = {}  # "use" or "use.inner" -> component
        self.joints = {}
        self.findings = []
        self.unjoined = []  # joints that could not be made
        self.unfinished = []  # parts with a step that could not be built
        self.stood_in = []  # those of them that have their finished shape instead
        self.tools = None
        self.grown = {}
        self.steps = {row["name"]: row for row in (shapes.steps if shapes is not None else ())}  # STEP files that came along
        self.file_shapes = {}  # what the lines took of them
        self.total = sum(len(t.get("steps") or t["uses"] + t["joints"]) for t in self.things.values()) + 1
        self.done = 0

    def run(self):
        for name, owner, use in self._first_uses():
            self._home(name, owner, use)
        # (all parameters first: a new one makes FreeCAD compute again whatever stands on the others)
        for part in self.plan["parts"]:
            self.names[part["id"]] = self._names(part)
        for part in self.plan["parts"]:
            self._part(part)
        for part in self.plan["parts"]:
            if part["id"] in self.unfinished:
                self._stand_in(part)
        if self.main is not None:
            self._uses(self.main, self.parent, "")
            self._copies_like_originals()
            for name in self.stood_in:
                self._copies_shown(self.bodies[name], False)
            self.doc.recompute()
            for assembly in self.plan["assemblies"]:
                self._joints(assembly)
        if self.unfinished:  # (what was made for a line that then failed)
            self._tools_not_used()
        if self.main is None:
            for name, part in self.homes.items():
                self.used[name] = part
        self.doc.recompute()
        self._in_error()
        return self

    def _in_error(self):
        """No step stays in error in silence: each is said, with its part and its line."""
        lines = {s["key"]: (part, s) for part in self.plan["parts"] for s in part["steps"]}
        said = {(f["file"], f["line"]) for f in self.findings if f["level"] != "note"}
        for key, obj in self.ours():
            if "Invalid" not in obj.State:
                continue
            part, step = lines.get(key) or lines.get(key.rpartition(".")[0]) or (None, None)
            if step is None or (step["file"], step["line"]) in said:
                continue
            said.add((step["file"], step["line"]))
            why = failed_steps.why(obj).strip()
            said = {"part": part["title"], "step": obj.Label}
            self.finding(
                step,
                tr("{part}: the step {step} is in error. The part is not whole: open that step, or change the line.", **said)
                if why in ("", "Valid", "Touched")
                else tr(
                    "{part}: the step {step} is in error: {reason}. The part is not whole: open that step, or change the line.",
                    reason=why,
                    **said,
                ),
            )

    def _say(self, text, steps=1):
        self.done += steps
        try:
            if self.tell is not None and self.tell(text, min(self.done, self.total), self.total) is False:
                raise Cancelled()
        except BaseException as exc:
            self.stopped = exc
            raise

    def _copies_like_originals(self):
        """The other places of an assembly have the parts that came into it after them, and not those that went."""
        from .. import instances

        if instances.sync(self.doc):
            self.doc.recompute()

    def in_place(self):
        """The names of the components that stand in the design, without the originals of mirror images."""
        aside = tuple(u["id"] for u in self.main["uses"] if u.get("aside")) if self.main is not None else ()
        return [name for name in self.used if name.split(".")[0] not in aside]

    def everywhere(self):
        """`used`, and what is in the copies and the mirror images of an assembly: left.peg."""
        from .. import instances

        out, names = dict(self.used), {part.Name: name for name, part in self.used.items()}
        for name, part in self.used.items():
            home = names.get(getattr(instances.source_of(part), "Name", None)) if instances.is_instance(part) else None
            for holder in instances.nested_holders(part) if home is not None else ():
                inner = names.get(getattr(instances.nested_source(holder), "Name", None), "")
                if inner.startswith(home + "."):
                    out.setdefault(name + inner[len(home):], holder)
        return out

    def ids(self):
        """The numbers of all objects that this import made, its helpers as well."""
        return {o.ID for o in self.doc.Objects if o.ID in self.own or o.ID not in self.had}

    def ours(self):
        """[(mark, object)] of what this import made."""
        return store.marked(self.doc, self.ids())

    def never(self):
        """The marks of the lines that could not be made: a part stops before the first one."""
        out = []
        for name, builder in self.builders.items():
            if builder.failed:
                steps = self.things[name]["steps"]
                first = next(i for i, s in enumerate(steps) if s["key"] == builder.failed[0]["key"])
                out += [s["key"] for s in steps[first:] if s["op"] not in build.QUIET]
        return out + [joint["key"] for joint in self.unjoined]

    def keep(self, files, waiting=(), was=None, never=None, obj=None):
        """Kept in the design for the next update (store.read)."""
        ours = self.ours()
        steps = {step["key"] for part in self.things.values() for step in part.get("steps", ())}
        store.write(self.doc, {
            "main": self.plan["main"], "title": self.plan["title"], "files": files, "waiting": list(waiting),
            "stamps": self._files_kept(), "trees": self._trees_kept(),
            "names": store.names_of(self.names), "was": was or self.was(), "ids": store.runs(self.ids()),
            "never": sorted(set(self.never() if never is None else never)),
            "forms": {key: now.form(o) for key, o in ours if key in steps}}, obj)  # fmt: skip

    def was(self):
        """{part or assembly: its title, colour and material}, to know later what a person changed."""
        return {name: now.dress(self.homes.get(name), self.bodies.get(name)) for name in self.things
                if name in self.homes or name in self.bodies}  # fmt: skip

    def finding(self, step, reason, level="stop"):
        self.findings.append(
            {"file": step.get("file"), "line": step.get("line"), "text": step.get("text", ""), "reason": reason,
             "step": step.get("id"), "level": level}  # fmt: skip
        )

    # -- the components

    def _first_uses(self):
        """[(part or assembly, the assembly that holds it, use)]: where each one's original stands. What is only
        used as a mirror image has its original among the construction shapes."""
        out, seen = [], set()
        if self.main is None:
            return [(p["id"], None, None) for p in self.plan["parts"] if p["role"] != "tool"]

        def walk(assembly):
            for use in assembly["uses"]:
                name = use.get("part") or use.get("assembly")
                if name in seen or use["mirror"] or use.get("off"):
                    continue
                seen.add(name)
                out.append((name, assembly["id"], use))
                if "assembly" in use:
                    walk(self.things[name])

        walk(self.main)
        return out

    def _home(self, name, owner, use):
        from .. import components

        thing = self.things[name]
        parent = self.parent if owner is None or owner == self.main["id"] else self.homes[owner]
        if use is not None and use.get("aside"):
            parent = self._tool_home()
        taken = {o.Label for o in components.list_components(self.doc)}
        label = thing["title"] or name
        if label in taken and use is not None:
            label = "%s, %s" % (label, use["title"].lower())
        part = components.new_component(self.doc, label, parent)
        if thing.get("note"):
            part.Label2 = thing["note"]
        self.homes[name] = part
        build.mark(part, use["key"] if use is not None else thing["id"])

    def _tool_home(self):
        from .. import components

        if self.tools is None:
            self.tools = components.new_component(self.doc, TOOLS, self.parent)
            build.mark(self.tools, "#tools")
            _hide(self.tools)
        return self.tools

    # -- one part

    def _names(self, part):
        """The user parameters of a part, made."""
        # (`lid.wall` in a formula: the parameter of another part)
        others = {}
        for use in part.get("uses") or []:
            known = self.names.get(use["part"])
            if known is not None:
                others.update({"%s.%s" % (use["id"], own): (new, known.units[own]) for own, new in known.rename.items()})
        return build.Names(self.doc, part, part["id"].split(".")[0], others)

    def _part(self, part):
        from .. import components

        name = part["id"]
        home = self.homes.get(name)
        if home is None and part["role"] != "tool":  # (only its mirror image is used)
            home = self.homes[name] = components.new_component(self.doc, part["title"], self._tool_home())
        body = components.new_body_in(self.doc, home or self._tool_home(), None if home else part["title"])
        build.mark(body, name)
        self.bodies[name] = body
        self._build(part, body)
        if home is None:
            _hide(body)

    def _build(self, part, body):
        """The steps of a part in its (empty) body, and its look."""
        name = part["id"]
        builder = build.Part_(self.doc, part, body, self.names[name], sources=self._source, larger=self._larger,
                              files=self._from_file, placed=self._placed,
                              tell=lambda step: self._say("%s: %s" % (part["title"], step["title"])),
                              stopped=lambda exc: exc is self.stopped)  # fmt: skip
        builder.run()
        self.builders[name] = builder
        for step, reason in builder.findings:
            self.finding(step, reason, "note")
        if builder.failed:
            step, reason = builder.failed
            self.finding(step, reason)
            self.unfinished.append(name)
            body.Label2 = "unfinished: stops before line %d" % step["line"]  # no-tr
        self._sound(part, body)
        done = [o for o in self.doc.Objects if "Touched" not in o.State]
        self._look(part, body)
        for obj in done:  # (a colour or a material changes no shape: without this the last recompute makes every step again)
            obj.purgeTouched()

    def _sound(self, part, body):
        """Says so when FreeCAD made a solid with a fault in it, at the line where that begins."""
        if not body.Shape.Solids or body.Shape.isValid():
            return
        made = {step["key"]: step for step in part["steps"]}
        steps = [(made[getattr(o, build.KEY)], o) for o in body.Group
                 if getattr(o, build.KEY, "") in made and o.isDerivedFrom("PartDesign::Feature")]  # fmt: skip
        first = next((step for step, o in steps if o.Shape.Solids and not o.Shape.isValid()), part["steps"][-1])
        self.finding(first, tr("FreeCAD made a solid with a fault in it here: check {part} before you make it.", part=part["title"]))

    def _stand_in(self, part):
        """A part that could not be built to its end: its finished shape, when a STEP file of the design came along."""
        from .. import appearance, bodies

        name, body = part["id"], self.bodies[part["id"]]
        step = self.builders[name].failed[0]
        try:
            found = self.shapes.of(name) if self.shapes is not None and name in self.homes else None
            if found is None:
                return
            use, solids = found
            place = placing.STILL if use is None else self._place_of(use)
            made = finished.put(self, part, solids, _placement(place), "%s (no timeline)" % part["title"])  # no-tr
        except finished.NotFound as why:
            self.finding(step, tr("{part} stays unfinished: {why}.", part=part["title"], why=why), "note")
            return
        for new in made:
            build.mark(new, name + finished.MARK)
            new.ShapeMaterial = body.ShapeMaterial
            appearance.copy_body_appearance(body, new)
        bodies.set_shown(body, False)
        for sketch in (o for o in body.Group if o.isDerivedFrom("Sketcher::SketchObject")):  # (one that no step took yet)
            bodies.set_shown(sketch, False)
        self.stood_in.append(name)
        body.Label2 += "; its finished shape, without a timeline, is beside it"  # no-tr
        self.finding(step, tr("{part} has its finished shape from the STEP file instead. That one has no timeline: its steps cannot "
                     "be edited. What could be built of it is hidden beside it.", part=part["title"]), "note")  # fmt: skip

    def _copies_shown(self, body, shown):
        """The bodies in the linked copies of a component that show this one."""
        from .. import bodies, instances

        for obj in self.doc.Objects:
            if instances.is_copy_feature(obj) and obj.Source is body:
                for copied in (o for o in obj.InList if o.TypeId == "PartDesign::Body" and o.BaseFeature is obj):
                    bodies.set_shown(copied, shown)

    def _place_of(self, use):
        """Where a use will stand in the design (_uses puts it there after this)."""
        def built(name, step):
            try:
                return _rows(self.builders[name].frame(step))
            except Exception:
                return None

        place = placing.places(self.plan, built).get(use)
        if place is not None:
            return (place[0:4], place[4:8], place[8:12])
        if "." in use:
            raise finished.NotFound(tr("where it stands is not known before it is built"))
        return placing.STILL

    def _source(self, name):
        """The body a part of the design was built as, when it was built to its end."""
        return None if name in self.unfinished else self.bodies.get(name)

    def _larger(self, source, gap, names):
        """`source` with every face moved outward (or inward), each gap once: a copy that follows it and an Offset
        Face; where walls are curved, which FreeCAD cannot move together, the same steps with other numbers."""
        from .. import components

        formula, by = names.text(gap, "mm"), values.number(gap)
        key = (source.Name, formula or round(by, 9))
        if key in self.grown:
            return self.grown[key]
        size = formula or values.digits(by) + " mm"
        mark = "%s#larger" % getattr(source, build.KEY, "")
        for known in (o for has, o in self.ours() if has == mark):  # (made by the import, and this is an update)
            if getattr(known, BY, "") == size:
                self.grown[key] = known
                return known
        body = components.new_body_in(self.doc, self._tool_home(), self._larger_title(source, size))
        try:
            if not self._same_steps_larger(source, body, gap, names):
                self._faces_moved(source, body, by, formula)
        except Exception:
            design_files.hidden_out(body)
            raise
        build.mark(body, mark)
        _note(body, BY, size)
        _hide(body)
        self.grown[key] = body
        return body

    def _larger_title(self, source, size):
        named = self.things.get(getattr(source, build.KEY, ""), {}).get("title") or source.Label
        return "%s, %s by %s" % (named, "smaller" if size.startswith("-") else "larger", size.lstrip("-"))  # no-tr

    def _same_steps_larger(self, source, body, gap, names):
        """The steps of the part again, each a little larger (larger.py). False when that is not needed or not so."""
        part = self.things.get(getattr(source, build.KEY, ""))
        if part is None or all(type(f.Surface).__name__ in FLAT_OR_ROUND for f in source.Shape.Faces):
            return False
        if not self._steps_larger(part, body, gap, names):
            return False
        # (update.py makes it again with its part)
        _note(body, GAP, json.dumps({"gap": gap, "rename": names.rename, "units": names.units}))
        self.finding(dict(part["steps"][0], id=None),
                     tr("{part} has curved walls, which FreeCAD cannot move together. Its copy \"{body}\" is made of the same steps "
                     "with other numbers: it follows the parameters, not what you change in {part} by hand.", part=part["title"], body=body.Label), "note")  # fmt: skip
        return True

    def _steps_larger(self, part, body, gap, names):
        alias, own = larger.renamed(gap)
        new = larger.plan(part, own)
        if new is None:
            return False
        known = copy.copy(self.names[part["id"]])
        known.rename = dict(known.rename, **{a: names.rename[b] for a, b in alias.items()})
        known.units = dict(known.units, **{a: names.units[b] for a, b in alias.items()})
        builder = build.Part_(self.doc, new, body, known, sources=self._source, larger=self._larger,
                              files=self._from_file, placed=self._placed,
                              tell=lambda step: self._say("%s: %s" % (body.Label, step["title"]), 0),
                              stopped=lambda exc: exc is self.stopped)  # fmt: skip
        builder.run()
        if builder.failed:
            raise build.Cannot(tr("{body} cannot be made: {reason}", body=body.Label, reason=builder.failed[1]))
        return True

    def _faces_moved(self, source, body, by, formula):
        from .. import move, presspull

        copied = move.build({"bodies": [source], "move_type": "free", "copy": True, "into": body}, name="copy")[0]
        build.mark(copied, "%s#larger.copy" % getattr(source, build.KEY, ""))
        self.doc.recompute([body])
        faces = ["Face%d" % (i + 1) for i in range(len(copied.Shape.Faces))]
        step = presspull.make(body, copied, faces, by, "larger", "OffsetFace")
        step.Label = "Gap"
        if formula:
            from .. import parameters, parameters_core

            parameters.set_expression(step, "Distance", parameters_core.to_freecad(formula, parameters.user_names(self.doc)))  # fmt: skip
        self.doc.recompute([body])
        if "Invalid" in step.State or not step.Shape.Solids:
            raise build.Cannot(tr("{body} cannot be made larger by {size} mm: {reason}", body=source.Label, size=values.digits(by), reason=step.getStatusString()))  # fmt: skip

    def _look(self, part, body):
        """The material and the colour of a part."""
        from .. import appearance, material
        from . import looks

        try:
            told = part.get("material")
            if told:
                key, note = looks.material_key(told["name"], told.get("density"))
                if key:
                    material.assign(body, key)
                if note:
                    self.finding(dict(file=part["file"], line=told.get("line"), text=told["name"]), note, "note")
            if part.get("color"):
                appearance.set_body(body, appearance.custom(looks.rgb(part["color"])), keep_faces=True)
            self._file_colors(part, body)
        except Exception as exc:
            warn("partdown: the look of %s: %s" % (part["title"], exc))

    def _built_frame(self, name, step):
        """The frame of a part that only its solid knows: on a face, or on the axis of a hole or a round."""
        try:
            place = self.builders[name].frame(step)
        except Exception as exc:
            self.finding(step, str(exc))
            return None
        return _rows(place)

    # -- where each use stands

    def _uses(self, assembly, holder, path):
        """The uses of one assembly in its component: placed, copies and mirror images made."""
        from .. import instances

        hung = placing.hung(assembly, self.things, self._built_frame)
        for use in assembly["uses"]:
            if use.get("off"):
                continue
            self._say(tr("{part} is put in its place", part=use["title"]))
            name = use.get("part") or use.get("assembly")
            home, mirror = self.homes.get(name), use["mirror"]
            place = hung.get(use["id"])
            if place is None:
                self.finding(use, tr("where it stands follows from a face; it was put at the origin."))  # (why: _built_frame)
                place = placing.STILL
            place = _placement(place)
            if not mirror and getattr(home, build.KEY, "") == use["key"]:
                home.Placement = place
                part = home
                if "assembly" in use:
                    self._uses(self.things[name], home, path + use["id"] + ".")
            else:
                outer = holder.getGlobalPlacement() if holder is not None else App.Placement()
                part = instances.make_instance(home, holder, outer.multiply(place), mirror=NORMAL.get(mirror))
                build.mark(part, use["key"])
            self.used[path + use["id"]] = part


def bring_in(doc, source, result, parent=None, tell=None, expected=None, solids=None, undo=tr("Import Partdown"), whole=None):
    """The one call for whoever imports (the AI tool, Open, Insert): builds the plan in `doc` and says what came of it.

    source: what files.read() gave; result: plan.make(source). parent: the component it goes into (None: the design's
    root). tell(text, done, of): before each step; answer False to cancel (Cancelled is raised, nothing stays).
    expected: rows of check.read_expected(); solids: the bodies of the design's STEP file. undo: the name of the undo
    step, or None when the caller holds one (then the caller takes it back when this raises). whole: the component
    made for this design alone, when there is one (it is `parent` then).

    Returns {"title", "main", "parts": [{"id", "title", "role", "steps", "of", "finished"}], "components", "joints",
    "parameters": [name], "findings": [FINDING, as in the plan: those of the plan first], "planned": how many of them
    are the plan's, "failed": [step names that
    FreeCAD marks as failed], "checked": check.compare() rows, "ok": every part finished, nothing failed, all rows
    ok}."""
    from .. import transactions

    if undo:
        with transactions.undo_step(doc, undo):
            return _brought_in(doc, source, result, parent, tell, expected, solids, whole)
    return _brought_in(doc, source, result, parent, tell, expected, solids, whole)


def _brought_in(doc, source, result, parent, tell, expected, solids, whole):
    from . import check

    made = Design(doc, result, parent, tell, finished.Finished(result, source, expected, solids))
    if whole is not None:
        made.own.add(whole.ID)
    made.run()
    made.keep(source["files"])
    findings = list(result["findings"]) + [f for t in result["parts"] + result["assemblies"] for f in t["findings"]]
    planned = len(findings)
    said = {(f["file"], f["line"], f["reason"]) for f in findings}
    findings += [f for f in made.findings if (f["file"], f["line"], f["reason"]) not in said]
    failed = [o.Label for _key, o in made.ours() if "Invalid" in o.State]
    parts = []
    for part in result["parts"]:
        builder = made.builders.get(part["id"])
        steps = [s for s in part["steps"] if s["op"] not in build.QUIET]
        parts.append({
            "id": part["id"], "title": part["title"], "role": part["role"], "of": len(steps),
            "steps": sum(1 for s in steps if builder is not None and s["id"] in builder.made),
            "finished": builder is not None and builder.failed is None})  # fmt: skip
    rows = check.compare(sets.by_number(made.everywhere(), expected), expected, solids, lambda name: made._say(tr("{name} is compared", name=name))) if expected else []
    return {
        "title": result["title"], "main": result["main"], "parts": parts, "components": len(made.in_place()),
        "joints": len(made.joints), "failed": failed, "findings": findings, "planned": planned, "checked": rows,
        "parameters": [new for names in made.names.values() for new in names.rename.values()],
        "ok": not failed and all(p["finished"] for p in parts) and all(r["ok"] for r in rows)}  # fmt: skip


def _hide(obj):
    from .. import bodies

    bodies.set_shown(obj, False)  # (without a window too: the design is opened in one later)


_note, _rows = design_files.note, design_files.rows
