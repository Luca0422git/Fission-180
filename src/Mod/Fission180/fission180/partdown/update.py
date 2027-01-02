# SPDX-License-Identifier: LGPL-2.1-or-later
"""Brings a changed Partdown design into the one that was imported before (no Qt).

    told = look(doc, result, store)     what would change, each with a sentence; changes nothing
    report = apply(doc, files, told)    does it, as one undo step

merge.compare() says what the file changed and what a person changed since the import; both are kept wherever they do
not touch the same number. Numbers are written into the steps that are there. When a part has more changed than numbers
(a line more, one less, another shape), its steps are made again in the same body, with the numbers a person gave
them; joints, copies and other parts that use the body stay on it. A part on which somebody built further by hand is not
made again: that is said, and its numbers are still brought up to date.

An assembly is left as it stands: only a part that is new, or whose joint is another one now, is put where the file has
it; what was turned, slid or moved by hand stays there."""

import copy
import json
import math

import FreeCAD as App

from .. import log, warn
from . import build, design, design_files, finished, follow, merge, now, placing, sketches, step_parts, store, values
from . import plan as planning
from .faces import FaceError
from ..i18n import tjoin, tr

STRUCTURE = ("add", "remove", "remake", "move")
WORDS = ("params", "uses", "steps", "frames", "joints")
FREE = ("limits", "at", "note", "title", "text", "line", "file", "motor")  # of a joint: what it can get where it is


class NothingKept(ValueError):
    """The design has no import that could be brought up to date."""


def look(doc, result, obj=None, tell=None):
    """What the plan `result` would change in the import kept in `obj` (None: the last one). {"changes":
    merge.compare()'s, "before": what the design was made of, "result", "kept", "store"}. Raises NothingKept.
    tell(text): before each part that is read."""
    kept = store.read(obj or (store.stores(doc) or [None])[-1])
    if not kept:
        raise NothingKept(tr("Nothing in this design came from Partdown files, so there is nothing to bring up to date."))
    kept["names"] = named_now(doc, kept.get("names") or {})
    before = as_built(kept)
    changes = merge.compare(before, result, now.read(doc, before, kept, tell))
    return {"changes": changes, "before": before, "result": result, "kept": kept,
            "store": (obj or store.stores(doc)[-1]).Name}  # fmt: skip


def named_now(doc, names):
    """The table of parameter names of an import, with the names that a person gave them since."""
    from .. import parameters

    new, own = parameters.former_names(doc), set(parameters.own_names(doc))
    return {part: {name: [new[row[0]] if row[0] not in own and row[0] in new else row[0]] + row[1:]
                   for name, row in table.items()} for part, table in names.items()}  # fmt: skip


def as_built(kept):
    """The plan of what is in the design: of the files of the last import, with the lines that it could not do."""
    trees = kept.get("trees") or {}
    steps = [store.step_row(name, stamp, trees) for name, stamp in (kept.get("stamps") or {}).items()]
    before = planning.make({"files": dict(kept["files"]), "steps": steps}, kept.get("main"))
    things = {t["id"]: t for t in before["parts"] + before["assemblies"]}
    for row in kept.get("waiting") or ():
        if row["thing"] is None:
            rows = before["parts" if row["word"] == "steps" else "assemblies"]
            name = lambda t: t["id"]  # noqa: E731
        elif row["thing"] in things:
            rows, name = things[row["thing"]].setdefault(row["word"], []), lambda line: line["key"]
        else:
            continue
        at = next((i for i, line in enumerate(rows) if name(line) == row["key"]), None)
        if at is not None:
            rows[at : at + 1] = [row["line"]] if row["line"] is not None else []
        elif row["line"] is not None:
            above = next((i for i, line in enumerate(rows) if name(line) == row["after"]), -1)
            rows.insert(above + 1, row["line"])
    never = set(kept.get("never") or ())
    for thing in things.values():
        if thing.get("stop_at") is not None:
            stops = [i for i, step in enumerate(thing["steps"]) if step.get("cannot")]
            thing["stop_at"] = stops[0] if stops else None
        for line in merge._lines(thing):
            if line["key"] in never:
                line["never"] = True
    return before


def apply(doc, files, told, choices=None, tell=None, undo=tr("Update from Partdown")):
    """Brings the design up to date. files: {name: text} the plan was made of; told: look()'s answer. choices:
    {(key, path): "file" or "mine"} for the conflicts, and for what a person changed alone when the file's is wanted
    after all; what is not in it stays as the person made it. tell(text, done, of) and undo as in design.bring_in().

    Returns {"changes": merge.compare()'s, each with "done": True, False or None (a conflict nobody decided) and "why"
    when not; "again": titles of the parts whose steps were made again; "failed": labels of steps that FreeCAD marks as
    failed; "findings"; "title"; "ok"}."""
    from .. import transactions

    if undo:
        with transactions.undo_step(doc, undo):
            return _Update(doc, files, told, choices or {}, tell).run()
    return _Update(doc, files, told, choices or {}, tell).run()


def write(step, path, value):
    """One number of a planned step, by its path (merge.values_of), and the point where the next piece of an outline
    begins with it. False when the step has no such number."""
    if path.startswith("limits.") and step.get("op") == "joint":
        step["limits"][path[7:]] = [None if math.isinf(values.number(v)) else v for v in value]
        return True
    if path.startswith("at.") and step.get("op") == "joint":
        step["at"][path[3:]] = value
        return True
    shape, names = merge.shape_of(path, step)
    thing = next(s for s in step["shapes"] if s["id"] == shape) if shape is not None else step
    try:
        for name in names[:-1]:
            thing = thing[int(name)] if isinstance(thing, list) else thing[name]
        last = int(names[-1]) if isinstance(thing, list) else names[-1]
        thing[last]  # (KeyError, IndexError: no such number)
        thing[last] = value
    except (KeyError, IndexError, TypeError, ValueError):
        return False
    if shape is not None and names[0] == "pieces":
        whole = next(s for s in step["shapes"] if s["id"] == shape)
        pieces, open_ = whole["pieces"], whole["kind"] == "stroke"  # (its end is not its start)
        k = int(names[1])
        first, end = names[2:] in (["from"], ["points", "0"]), len(pieces[k].get("points", ())) - 1
        if names[2:] in (["to"], ["points", str(end)]) or (first and not k):
            for piece, begins in ((pieces[k - 1], False), (pieces[(k + 1) % len(pieces)], True)):
                if first == begins or (open_ and k == (0 if first else len(pieces) - 1)):
                    continue
                if "points" in piece:
                    piece["points"][0 if begins else -1] = value
                else:
                    piece["from" if begins else "to"] = value
    return True


def _by_name(plan):
    return {t["id"]: t for t in plan["parts"] + plan["assemblies"]}


def _words_in(thing):
    """Every text in a line (the names of the lines that it needs are among them)."""
    if isinstance(thing, dict):
        return {w for key, part in thing.items() if key not in ("note", "text", "title") for w in _words_in(part)}
    if isinstance(thing, list):
        return {w for part in thing for w in _words_in(part)}
    return {thing} if isinstance(thing, str) else set()


class _Update(design.Design):
    def __init__(self, doc, files, told, choices, tell):
        super().__init__(doc, told["result"], None, tell)
        self.steps = {row["name"]: row for row in told.get("steps") or ()}
        self.kept, self.files, self.choices = told["kept"], files, choices
        self.store, self.own = doc.getObject(told["store"]), store.ids_of(told["kept"])
        self.before, self.before_things = told["before"], _by_name(told["before"])
        self.changes = [dict(c, done=None, why="") for c in told["changes"]]
        self.made = store.by_key(doc, self.own)
        self.hands = now.ByHand(doc, self.own)
        self.remade = set()
        self.again, self.touched, self.was_ = [], set(), dict(self.kept.get("was") or {})
        self.kept_never = set(self.kept.get("never") or ())
        self.new_lines = {line["key"] for t in self.things.values() for line in merge._lines(t)}
        self.old_lines = {line["key"]: line for t in self.before_things.values() for line in merge._lines(t)}
        for change in self.changes:
            if change["do"] == "keep" and not self._wants_file(change):
                change["done"] = True
        self._stay_together()
        self._take_up()
        self.olds = {}
        self.things = {name: self._as_it_will_be(thing) for name, thing in self.things.items()}
        for name, old in self.before_things.items():  # (one that stays, though the files have it no more)
            if name not in self.things and not self.of([name], "remove"):
                self.things[name] = copy.deepcopy(merge.worked_out(old) if "joints" in old else old)
        self.main = self.things[self.main["id"]] if self.main is not None else None
        self.total = 2 + sum(self._work(t) for t in self.things.values())

    def _work(self, thing):
        """How many steps it says while it works on a part or an assembly."""
        mine = self._wanted(self.of({line["key"] for line in merge._lines(thing)}))
        if "steps" in thing and any(self._is_structure(c) for c in mine):
            return len(thing["steps"])
        return len({c["key"] for c in mine})

    # -- what is there

    def _take_up(self):
        """The components, bodies and parameters of the import."""
        from .. import components

        main = self.before["assemblies"][-1] if self.before["assemblies"] else None
        self.tools = self.made.get("#tools")
        self.moved_in = set()  # names in `used` of originals that this update took to another line of the files
        self.had_ = set(self.made)  # (a joint that is gone later without its line went with the part that it held)
        table = self.kept.get("names") or {}
        for part in self.before["parts"]:
            self.names[part["id"]] = build.Names.known(self.doc, part, table.get(part["id"], {}))
            body = self.made.get(part["id"])
            if body is not None and body.TypeId == "PartDesign::Body":
                self.bodies[part["id"]] = body
        if main is None:
            for part in self.before["parts"]:
                home = now.home_of(self.bodies.get(part["id"]))
                if home is not None and home is not self.tools:
                    self.homes[part["id"]] = self.used[part["id"]] = home
        for thing in self.before["assemblies"]:
            for use in thing["uses"]:
                name, obj = use.get("part") or use.get("assembly"), self.made.get(use["key"])
                if obj is not None and not use["mirror"] and name not in self.homes and self._is_original(obj):
                    self.homes[name] = obj
        for name, body in self.bodies.items():  # (a copy that a person made can have taken over)
            home = now.home_of(body)
            if name not in self.homes and home is not None and home is not self.tools:
                self.homes[name] = home
        if main is not None:
            self._walk(main, "")
        whole = self.made.get(store.WHOLE)
        homes = list(self.homes.values())
        self.parent = whole if whole is not None else components.container_of(homes[0]) if homes else None

    def _walk(self, assembly, path):
        for use in assembly["uses"]:
            obj = self.made.get(use["key"])
            if obj is None:
                continue
            self.used[path + use["id"]] = obj
            if "assembly" in use and self.homes.get(use["assembly"]) is obj:
                self._walk(self.before_things[use["assembly"]], path + use["id"] + ".")

    def _is_original(self, component):
        from .. import instances

        try:
            return not instances.is_instance(component)
        except Exception:
            return True

    def _refresh(self):
        """What was made or taken out since is known."""
        self.made = store.by_key(self.doc, self.ids())

    # -- what each change comes to

    def of(self, keys, *kinds):
        return [c for c in self.changes if c["key"] in keys and (not kinds or c["do"] in kinds)]

    def _choice(self, change):
        return self.choices.get((change["key"], change["path"]))

    def _wants_file(self, change):
        """A number (or a line) that is to become what the file says."""
        if change["do"] == "conflict":
            return self._choice(change) == "file"
        if change["do"] == "keep":  # (asked for afterwards)
            return self._choice(change) == "file" and change["says"] is not None
        return change["do"] == "set"

    def _wanted(self, changes):
        return [c for c in changes if c["do"] in STRUCTURE or self._wants_file(c)]

    def _line_gone(self, change):
        return change["key"] in self.old_lines and change["key"] not in self.new_lines

    def _is_structure(self, change):
        """More than a number of a step that is there."""
        if change["do"] in STRUCTURE:
            return True
        if not self._wants_file(change):
            return False
        if change["path"] == "off":
            return change["key"] not in self.made
        return change["path"] is None or self._line_gone(change)

    def _stay_together(self):
        """A line that stays though the file has it no more needs the lines that it is made of: they stay as well."""
        gone = {c["key"]: c for c in self.changes if self._line_gone(c)}
        going = {key for key, c in gone.items() if c["do"] == "remove" or self._wants_file(c)}
        todo = [key for key in gone if key not in going]
        todo += [c["key"] for c in self.of(self.old_lines, "blocked") if c["key"] in self.new_lines]  # (its old line stays)
        while todo:
            key = todo.pop()
            words, thing = _words_in(self.old_lines[key]), key.rpartition("#")[0]
            for other in [k for k in going if k.rpartition("#")[0] == thing and self.old_lines[k]["id"] in words]:
                going.discard(other)
                todo.append(other)
                gone[other].update(do="blocked", why=tr("{name} needs it.", name=self.old_lines[key].get("title", key)))

    def _as_it_will_be(self, new):
        """A part or an assembly of the new files as it is to stand in the design: with the numbers that stay as a person
        made them, and with the lines that stay though the file has them no more, or has them in a way that cannot be
        converted."""
        old, out = self.before_things.get(new["id"]), copy.deepcopy(new)
        if "joints" in out:
            out = merge.worked_out(out)
        if old is None:
            return out
        for word in WORDS:
            if word not in out:
                continue
            rows, last = {line["key"]: line for line in out[word]}, None
            for line in old.get(word, ()):
                key = line["key"]
                if key in rows:
                    if rows[key].get("cannot") and not line.get("cannot"):
                        out[word][[r["key"] for r in out[word]].index(key)] = copy.deepcopy(line)
                    last = key
                elif not any(c["do"] == "remove" or self._wants_file(c) for c in self.of([key])) and self._in_design(line):
                    at = [r["key"] for r in out[word]].index(last) + 1 if last is not None else 0
                    out[word].insert(at, copy.deepcopy(line))
                    last = key
        if out.get("stop_at") is not None:
            stops = [i for i, step in enumerate(out["steps"]) if step.get("cannot")]
            out["stop_at"] = stops[0] if stops else None
        self._as_a_person_made_it(out)
        return out

    def _in_design(self, line):
        return line["key"] in self.made or line.get("op") in build.QUIET or "unit" in line

    def _as_a_person_made_it(self, thing, always=False):
        """always: as it is now, also where the file's is wanted."""
        lines = {line["key"]: line for line in merge._lines(thing)}
        for change in self.of(lines, "keep", "conflict"):
            line = lines[change["key"]]
            if (self._wants_file(change) and not always) or change["path"] == "form":
                continue
            if change["path"] is None:
                line["gone"] = True  # (a person took it out)
            elif change["path"] == "off":
                line["off"] = change["now"]
            elif change["path"] != "value" and not write(line, change["path"], change["now"]):
                change["done"], change["why"] = False, tr("its new line has no such number.")

    # -- the work

    def run(self):
        self._worked_out(new=False)
        self._joints_by_hand()
        self._params()
        self._worked_out()
        for part in self.plan["parts"]:
            if part["id"] in self.before_things:
                self._one_part(self.things[part["id"]])
        self._originals()
        self._leaving()
        self._coming()
        self._refresh()
        self._worked_out()
        for assembly in self.plan["assemblies"]:
            self._assembly(self.things[assembly["id"]])
        frames = {line["key"] for things in (self.things, self.before_things) for thing in things.values()
                  for line in merge._lines(thing) if line.get("op") in build.QUIET}  # fmt: skip
        self._done(self.of(frames))  # (a joint that could not follow one is a finding of its own)
        self._tools_not_used(self.hands.on_part)
        self._params_gone()
        self._say(tr("The design is computed"))
        self.doc.recompute()
        self._copies_like_originals()
        self._refresh()
        self._given_away()
        for change in self.changes:
            if change["done"] is None and change["do"] != "conflict":
                change["done"] = False
        self._in_error()
        failed = [o.Label for _key, o in self.ours() if "Invalid" in o.State]
        for name, dressed in self.was().items():
            self.was_.setdefault(name, dressed)
        self.keep(self.files, self._waiting(), self.was_, self._never(), self.store)
        for change in self.changes:  # (decided, and done: a change like any other)
            if change["do"] in ("conflict", "keep") and change["done"] and self._wants_file(change):
                change["do"] = "set"
        return {"changes": self.changes, "again": self.again, "failed": failed, "findings": self.findings,
                "title": self.plan["title"],
                "ok": not failed and all(c["done"] for c in self.changes)
                and not any(f["level"] != "note" for f in self.findings)}  # fmt: skip

    def _done(self, changes, done=True, why=""):
        for change in changes:
            if change["done"] is None or (change["done"] is False and done):
                if change["do"] == "conflict" and not self._wants_file(change):
                    if self._choice(change) == "mine":
                        change["done"] = True
                    continue
                change["done"], change["why"] = done, why

    def _try(self, changes, work):
        """work(), and what came of it written to the changes."""
        try:
            work()
            self._done(changes)
            return True
        except Exception as exc:
            if exc is self.stopped:
                raise
            if not isinstance(exc, (build.Cannot, FaceError, sketches.SketchError, ValueError)):
                import traceback

                log("partdown update: %s" % traceback.format_exc())
            self._done(changes, False, str(exc) or type(exc).__name__)
            return False

    # -- parameters

    def _params(self):
        from .. import parameters

        for part in self.plan["parts"]:
            if part["id"] not in self.before_things:
                self.names[part["id"]] = self._names(part)
                continue
            names, rows = self.names[part["id"]], {p["key"]: p for p in part["params"]}
            self._others(part, names)
            for change in self.of(rows):
                param = rows[change["key"]]
                if change["do"] == "add" or (change["path"] is None and self._wants_file(change)):
                    self._say(change["say"])
                    self._try([change], lambda: names._add(param, part))
                elif change["path"] == "value" and self._wants_file(change):
                    self._say(change["say"])
                    num = merge._param_value(param)
                    text = names.text(num, param["unit"]) or values.expression(values.number(num), param["unit"])
                    self._try([change], lambda: parameters.set_user(self.doc, names.rename[param["id"]], text))
                elif change["do"] == "set":
                    self._try([change], lambda: parameters.set_comment(self.doc, names.rename[param["id"]],
                                                                       build.comment(param)))  # fmt: skip
        self.doc.recompute()

    def _others(self, part, names):
        """The names of other parts that a part reads since this file."""
        for use in part.get("uses") or []:
            known = self.names.get(use["part"])
            for own, new in (known.rename if known is not None else {}).items():
                names.rename.setdefault("%s.%s" % (use["id"], own), new)
                names.units.setdefault("%s.%s" % (use["id"], own), known.units[own])

    def _params_gone(self):
        from .. import parameters

        gone = {c["key"] for c in self.changes if c["do"] == "remove" and c["done"]}
        for name, thing in self.before_things.items():
            for param in thing["params"] if name in gone and name in self.names else ():  # (they go with their part)
                try:
                    parameters.remove_user(self.doc, self.names[name].rename[param["id"]])
                except Exception as exc:  # (something of the person's follows it)
                    log("partdown: the parameter %s stays: %s" % (param["id"], exc))
            for param in thing["params"]:
                for change in self.of([param["key"]]):
                    if change["do"] == "remove" or (self._line_gone(change) and self._wants_file(change)):
                        self._try([change], lambda: parameters.remove_user(self.doc, self.names[name].rename[param["id"]]))

    def _worked_out(self, new=True):
        """Every number of the plans as it is with the parameters that the design has now (a person's among them)."""
        from .. import parameters

        rows = {row["name"]: row["value"] for row in parameters.user_parameters(self.doc)}
        for name, names in self.names.items():
            table = {own: values.plain(float(rows[new])) for own, new in names.rename.items() if new in rows}
            if new and name in self.things:
                self.things[name] = follow.with_values(self.things[name], table)
            if name in self.before_things:
                old = copy.deepcopy(self.before_things[name])
                self._as_a_person_made_it(old, always=True)
                self.olds[name] = follow.with_values(old, table)
        for name, thing in self.before_things.items():
            self.olds.setdefault(name, thing)
        self.main = self.things[self.main["id"]] if self.main is not None else None

    # -- the steps of one part

    def _one_part(self, part):
        name, body = part["id"], self.bodies.get(part["id"])
        look = self._wanted(self.of([name], "set", "conflict", "keep"))
        if look:
            self._words(part, body, look)
        keys = {s["key"] for s in part["steps"] + self.before_things[name]["steps"] if s["op"] not in build.QUIET}
        mine = self.of(keys)
        work = self._wanted(mine)
        self._done([c for c in mine if c["do"] == "conflict" and c not in work])
        other = self._stands_on_another(part)
        if not work and not other:
            return
        self.touched.add(name)
        if body is None:
            self._done(work, False, tr("its body is not in the design any more."))
            return
        stopped = any(k in self.kept_never for k in keys)  # (an unfinished part: perhaps it can be finished now)
        structure = [c for c in work if self._is_structure(c)]
        if not structure and not stopped and not other and self._numbers(part, work):
            self._copies_again(part)
            return
        by_hand = self._by_hand(body)
        if by_hand:
            if structure or stopped or other:
                self._numbers(part, [c for c in work if c not in structure])
            self._done(work, False, tr("something was changed or built on this part by hand: {steps}.",
                steps=tjoin(", ", by_hand[:4])))  # fmt: skip
            if other:
                self.finding(dict(part["steps"][0], id=None), tr("{part} takes in {other}, which has other steps now. It was not made again, "
                             "as something was changed or built on it by hand ({steps}): check it.", part=part["title"], other=other, steps=tjoin(", ", by_hand[:4])), "note")  # fmt: skip
            self._copies_again(part)
            return
        self._say(tr("{part} is made again", part=part["title"]), 0)
        self._made_again(part, body)
        self._copies_again(part)
        failed = self.builders[name].failed
        for change in work:
            step = next((s for s in part["steps"] if s["key"] == change["key"]), None)
            made = step is None or step.get("off") or step["id"] in self.builders[name].made
            self._done([change], bool(made), "" if made else failed[1] if failed else tr("it was not made."))

    def _stands_on_another(self, part):
        """The title of a part that this one takes in and builds on, when that one was made again: its faces are other ones
        now. (What it takes in with its last step follows by itself.)"""
        found = None
        for step in part["steps"]:
            told = step.get("import")
            if isinstance(told, dict) and told.get("part") in self.remade:
                found = found or self.things[told["part"]]["title"]
            elif found and step["op"] not in build.QUIET and not step.get("off") and not step.get("gone"):
                return found
        return None

    def _numbers(self, part, changes):
        """The changed numbers written into the steps that are there. False when a step has no place for one."""
        name, left = part["id"], True
        olds = {s["key"]: s for s in self.olds[name]["steps"]}
        for step in part["steps"]:
            mine = [c for c in changes if c["key"] == step["key"]]
            obj = self.made.get(step["key"])
            if not mine or obj is None:
                continue
            self._say("%s: %s" % (part["title"], step["title"]))
            for change in [c for c in mine if c["path"] in ("off", "note")]:
                mine.remove(change)
                self._try([change], lambda: self._switch(obj, change))
            if not mine:
                continue
            if step["op"] == "sketch":
                left = self._try(mine, lambda: now.sketch(obj, step, self.names[name], olds.get(step["key"]))) and left
                continue
            held = merge.values_of(step)
            for change in mine:
                try:
                    if now.put(obj, step, self.made, change["path"], held[change["path"]], self.names[name]):
                        self._done([change])
                        continue
                except Exception as exc:
                    log("partdown: %s: %s" % (step["title"], exc))
                left = False
        self.doc.recompute([self.bodies[name]])
        bad = [o for o in self.bodies[name].Group if "Invalid" in o.State]
        return left and not bad

    def _switch(self, obj, change):
        if change["path"] == "note":
            obj.Label2 = change["new"] or ""
            return
        from .. import timeline_ops

        with timeline_ops.inside(self.doc):
            (timeline_ops.suppress if change["new"] else timeline_ops.unsuppress)(self.doc, [obj.Name])

    def _by_hand(self, body):
        """The labels of what would be lost if the import's steps in a body were made again: steps made by hand in it,
        what stands on its steps, and steps in which a person changed more than numbers."""
        out, group = [], list(body.Group)
        for obj in group:
            ours = obj.ID in self.own or obj.ID not in self.had
            if not ours and obj.isDerivedFrom("PartDesign::Feature"):
                out.append(obj.Label)
            elif ours:
                out += [label for label in self.hands.on(obj) if label not in out]
                forms = self.kept.get("forms") or {}
                key = getattr(obj, build.KEY, "")
                if key in forms and obj.ID in self.own and forms[key] != now.form(obj):
                    out.append(tr("{step} itself", step=obj.Label))
        return list(dict.fromkeys(out))

    def _made_again(self, part, body):
        users = self._emptied(body)
        self._build(dict(part, steps=[s for s in part["steps"] if not s.get("gone")]), body)
        self._used_again(users, body)
        if self.builders[part["id"]].failed is None:
            self._stand_in_leaves(part, body)
        self.again.append(part["title"])
        self.remade.add(part["id"])
        self._refresh()

    def _stand_in_leaves(self, part, body):
        """The part is finished now: the shape from the STEP file that stood in for it goes, unless something stands on it."""
        from .. import bodies, instances

        for mark, obj in self.ours():
            if mark != part["id"] + finished.MARK:
                continue
            if self.hands.on_part(obj):
                self.finding(part["steps"][-1], tr("{part} is finished now. Its shape without a timeline stays beside it, as something "
                             "of yours stands on that one.", part=part["title"]), "note")  # fmt: skip
                continue
            base = obj.BaseFeature
            bodies.remove_body(obj)
            if base is not None and self.doc.getObject(base.Name) is not None and not base.InList:
                self.doc.removeObject(base.Name)
            instances.sync(self.doc)
            bodies.set_shown(body, True)
            self._copies_shown(body, True)

    def _look(self, part, body):
        """(A body that is made again keeps its look: _words changes it. Only the colors that a STEP file has on faces
        belong to its shape; when a person gave the body another one, that stays.)"""
        name, home = part["id"], self.homes.get(part["id"])
        if name not in self.before_things:
            super()._look(part, body)
        elif now.dress(home, body).get("color") == self.was_.get(name, {}).get("color"):
            self._file_colors(part, body)
            if name in self.was_:
                self.was_[name] = dict(self.was_[name], color=now.dress(home, body).get("color"))

    def _copies_again(self, part):
        """The larger copies of a part (for the gap of another one's cut) that do not follow it by themselves."""
        mark = "%s#larger" % part["id"]
        for body in [o for key, o in self.ours() if key == mark and getattr(o, design.GAP, "")]:
            told = json.loads(getattr(body, design.GAP))
            names = copy.copy(self.names[part["id"]])
            names.rename, names.units = told["rename"], told["units"]
            try:
                users = self._emptied(body)
                if not self._steps_larger(part, body, told["gap"], names):
                    raise build.Cannot(tr("{body} cannot be made of the steps it has now.", body=body.Label))
                self._used_again(users, body)
            except Exception as exc:
                if exc is self.stopped:
                    raise
                self.finding(dict(part["steps"][0], id=None), tr("{body} was not brought up to date: {error}", body=body.Label, error=str(exc)))

    def _emptied(self, body):
        """The import's steps out of a body. Returns the steps of other bodies that cut or join with it, or copy it: they
        name its last step, and _used_again() gives them the new one."""
        from .. import bodies, extrude, joints, move

        steps = list(body.Group)
        base = self._shape_kept(body)
        users = [(o, [t in steps for t in o.Tools]) for o in self.doc.Objects
                 if "Tools" in o.PropertiesList and o not in steps and any(t in steps for t in o.Tools)]  # fmt: skip
        tools = [list(o.Tools) for o, _own in users]
        copies = [o for o in self.doc.Objects if move.is_copy(o) and o.Source in steps]
        ours = self.ids()
        for obj in reversed(list(body.Group)):
            if not bodies.alive(obj) or joints.is_joint_origin(obj):  # (an origin is the assembly's: its joint needs it)
                continue
            if obj.ID in ours:
                bodies.remove_step(obj)
        design_files.base_out(self.doc, body, base)
        for obj in list(body.Group):  # (the outlines that its extrudes used)
            if extrude.is_helper(obj) and not [o for o in obj.InList if o is not body]:
                bodies.remove_step(obj)
        return [(o, [None if own else t for own, t in zip(flags, had)]) for (o, flags), had in zip(users, tools)] + [
            (o, None) for o in copies]  # fmt: skip

    @staticmethod
    def _used_again(users, body):
        for obj, tools in users:
            if tools is None:
                obj.Source = body.Tip
            else:
                obj.Tools = [body.Tip if t is None else t for t in tools]

    # -- title, colour and material

    def _words(self, part, body, changes):
        from .. import appearance

        name, home = part["id"], self.homes.get(part["id"])
        for change in changes:
            word = change["path"]
            if word == "title":
                self._try([change], lambda: self._named(name, home if home is not None else body, part["title"]))
            elif word == "color" and body is not None and not part.get("color"):
                self._try([change], lambda: appearance.set_body(body, None, keep_faces=True))
            elif word in ("color", "material") and body is not None:
                only = dict(part, **{"material" if word == "color" else "color": None})
                self._try([change], lambda: super(_Update, self)._look(only, body))
            else:
                self._done([change])
            if change["done"] and word in self.was_.get(name, {}):
                self.was_[name] = dict(self.was_[name], **{word: now.dress(home, body)[word]})

    def _named(self, name, obj, title):
        if obj is None:
            raise build.Cannot(tr("it is not in the design any more."))
        obj.Label = title
        for body in [o for key, o in self.ours() if key == "%s#larger" % name and getattr(o, design.BY, "")]:
            body.Label = self._larger_title(self.bodies[name], getattr(body, design.BY))

    # -- parts that come and go

    def _originals(self):
        """The original of a part or an assembly goes where its first place is now, with all that a person made on it: when
        the assembly that it stood in goes; out of the construction shapes when it no longer stands only as a mirror
        image, or into them."""
        if self.main is None:
            return
        olds = {use["key"]: use for thing in self.before["assemblies"] for use in thing["uses"]}
        news = {use["key"]: use for thing in self.plan["assemblies"] for use in thing["uses"] if not use.get("off")}
        places, takes = self._first_uses(), set()
        for name, owner, _use in reversed(places):  # (the new assemblies that take in something that is there)
            if owner not in self.before_things and (name in self.homes or name in takes):
                takes.add(owner)
        for name, owner, use in places:
            path = "" if owner == self.main["id"] else self._path_of(owner)
            if name in takes and name not in self.homes and path is not None:
                self._home(name, owner, use)
                self.used[path + use["id"]] = self.homes[name]
                if "step" in self.things[owner]:
                    self.homes[name].Placement = design._placement(step_parts.rows_of(use["stands"]))
                continue
            home, holder = self.homes.get(name), self.parent if owner == self.main["id"] else self.homes.get(owner)
            old = olds.get(getattr(home, build.KEY, ""))
            if home is None or old is None or old["key"] == use["key"]:
                continue
            stays = old["key"] in news and self._same_use(old, news[old["key"]])
            if bool(old.get("aside")) == bool(use.get("aside")) and (stays or use["key"] in self.made):
                continue  # (a copy that is there takes over: _leaving)
            goes = lambda: self._original_goes(home, old, use, path, self._tool_home() if use.get("aside") else holder)  # noqa: B023, E731
            if path is None or not self._try([], goes):
                self.finding(use, tr("{part} could not be taken from where it stood to its new place.", part=home.Label))

    def _original_goes(self, home, old, use, path, holder):
        from .. import components

        there = self.made.get(use["key"])
        if there is not None and there is not home:  # (the mirror image that this line was)
            components.remove(self.doc, there)
            self.used = {k: o for k, o in self.used.items() if o is not there}
        was = next(k for k, o in self.used.items() if o is home)
        mine = {k: o for k, o in self.used.items() if k == was or k.startswith(was + ".")}
        self.used = {k: o for k, o in self.used.items() if k not in mine}
        self.used.update({path + use["id"] + k[len(was):]: o for k, o in mine.items()})
        components.place(home, holder)
        self.moved_in.add(path + use["id"])
        build.mark(home, use["key"])
        self.made.pop(old["key"], None)
        self.made[use["key"]] = home
        self._done(self.of([old["key"]], "remove") + self.of([use["key"]], "add"))

    def _leaving(self):
        """Uses, parts and assemblies that the files have no more."""
        from .. import bodies, components, timeline_ops

        for old in self.before["assemblies"]:
            path, new = self._path_of(old["id"]), self.things.get(old["id"])
            if path is None or new is None:
                continue
            uses = {use["id"]: use for use in new["uses"]}
            for use in old["uses"]:
                obj, now_ = self.used.get(path + use["id"]), uses.get(use["id"])
                same = now_ is not None and not now_.get("off") and self._same_use(use, now_)
                if obj is None or same or (now_ is not None and now_.get("gone")):
                    continue
                self._say(tr("{part} goes", part=obj.Label))
                mine = self.of([use["key"]], "remove", "remake", "set", "conflict")
                if self._try(mine, lambda: self._use_out(use, obj)):
                    self.used = {k: o for k, o in self.used.items()
                                 if k != path + use["id"] and not k.startswith(path + use["id"] + ".")}  # fmt: skip
                    self._new_homes()
        for change in [c for c in self.changes if c["do"] == "remove" and c["key"] in self.before_things]:
            name = change["key"]

            def leave():
                body, home = self.bodies.get(name), self.homes.get(name)
                if body is not None and bodies.alive(body):
                    users = self._needed_by(body)
                    if users:
                        raise build.Cannot(tr("{steps} uses it.", steps=", ".join(users[:4])))
                with timeline_ops.inside(self.doc):
                    if home is not None and bodies.alive(home) and not self._is_used(name):
                        components.remove(self.doc, home)
                    elif body is not None and bodies.alive(body):
                        bodies.remove_body(body)

            if self._try([change], leave):
                self.homes.pop(name, None)
                self.bodies.pop(name, None)
        self._refresh()

    def _same_use(self, a, b):
        keys = ("part", "assembly", "mirror")
        return [a.get(k) for k in keys] == [b.get(k) for k in keys]

    def _is_used(self, name):
        return any(name in (u.get("part"), u.get("assembly")) for a in self.plan["assemblies"] for u in a["uses"])

    def _needed_by(self, body):
        """The labels of steps in other bodies that take this one (a cut with it)."""
        inside = {o.Name for o in body.Group} | {body.Name}
        return [o.Label for o in self.doc.Objects if "Tools" in o.PropertiesList and o.Name not in inside
                and any(t is not None and t.Name in inside for t in o.Tools)]  # fmt: skip

    def _use_out(self, use, obj):
        """One copy of a part out of the assembly. (When it is the original, FreeCAD's steps go to a copy that stays.)"""
        from .. import components, timeline_ops

        name = use.get("part") or use.get("assembly")
        if self.homes.get(name) is obj and name in self.things and not any(
            o is not obj for u, o in self._copies_of(name)
        ):  # fmt: skip
            raise build.Cannot(tr("{part} is not placed any more, but other parts are still cut with it.", part=obj.Label))
        body = self.bodies.get(name)
        if self.homes.get(name) is obj and body is not None and not self._copies_of(name)[1:] and self._needed_by(body):
            raise build.Cannot(tr("{steps} uses it.", steps=", ".join(self._needed_by(body)[:4])))
        with timeline_ops.inside(self.doc):
            components.remove(self.doc, obj)

    def _copies_of(self, name):
        """[(use, component)] of a part or an assembly in the design."""
        out = []
        for thing in self.before["assemblies"]:
            path = self._path_of(thing["id"])
            for use in thing["uses"]:
                obj = self.used.get((path or "") + use["id"]) if path is not None else None
                if name in (use.get("part"), use.get("assembly")) and obj is not None:
                    out.append((use, obj))
        return out

    def _new_homes(self):
        """After an original went, a copy of it has its steps."""
        from .. import bodies

        for name, home in list(self.homes.items()):
            if bodies.alive(home):
                continue
            heir = next((o for _use, o in self._copies_of(name) if bodies.alive(o) and self._is_original(o)), None)
            if heir is None and bodies.alive(self.bodies.get(name)):
                heir = now.home_of(self.bodies[name])
            if heir is not None:
                self.homes[name] = heir
            else:
                del self.homes[name]

    def _coming(self):
        """Parts and assemblies that are new in the files."""
        for name, owner, use in self._first_uses():
            if name not in self.homes and self._to_come(use, name):
                self._home(name, owner, use)
        for part in self.plan["parts"]:
            name, change = part["id"], self.of([part["id"]], "add")
            if name in self.before_things or name in self.bodies:
                continue

            def work():
                self._part(self.things[name])
                failed = self.builders[name].failed
                if failed:
                    raise build.Cannot(failed[1])

            self._try(change, work)
        for assembly in self.plan["assemblies"]:
            if assembly["id"] not in self.before_things:
                here = assembly["id"] in self.homes
                self._done(self.of([assembly["id"]], "add"), here, "" if here else tr("it has no place in the design."))

    def _to_come(self, use, name):
        """Is this place of a part one that is to be made? (Not when a person took it out.)"""
        if name not in self.before_things:
            return True
        return bool(use) and use["key"] not in self.made and bool(self._wanted(self.of([use["key"]])))

    # -- where the parts stand, and the joints

    def _assembly(self, assembly):
        old = self.before_things.get(assembly["id"]) or {"uses": [], "joints": [], "id": assembly["id"]}
        words = self._wanted(self.of([assembly["id"]], "set", "conflict", "keep"))
        if words:
            self._words(dict(assembly), None, words)
        lines = {line["key"]: line for line in assembly["uses"] + assembly["joints"]}
        mine = self.of(set(lines) | {line["key"] for line in old["uses"] + old["joints"]})
        work = self._wanted(mine)
        self._done([c for c in mine if c["do"] == "conflict" and c not in work])
        path = self._path_of(assembly["id"])
        if path is None:
            self._done(work, False, tr("this assembly is not in the design any more."))
            return
        self._try([c for c in work if self._line_gone(c)], lambda: self._joints_gone(old, lines))
        ends = placing.Ends(assembly, self.things, self._built_frame)
        olds = {joint["key"]: joint for joint in old["joints"]}
        known = {joint["key"] for joint in merge.worked_out(old)["joints"]} if olds else set()
        fresh = [u for u in assembly["uses"] if not u.get("off") and not u.get("gone") and path + u["id"] not in self.used
                 and (u["key"] not in self.old_lines or self._wanted(self.of([u["key"]])))
                 or path + u["id"] in self.moved_in]  # fmt: skip
        there = {u["id"] for u in fresh} | {name[len(path) :] for name in self.used if name.startswith(path)}
        anew, stay = [], []
        for joint in assembly["joints"]:
            obj = self.made.get(joint["key"])
            if any("use" in end and end["use"] not in there for end in (joint["a"], joint["b"])):
                continue  # (a person took one of its parts out)
            asked = bool(self._wanted(self.of([joint["key"]])))
            if joint.get("off") or joint.get("gone"):
                if obj is not None and joint.get("off"):
                    self._try(self.of([joint["key"]], "set", "conflict"), lambda: self._joint_out(joint))
            elif obj is None:
                if joint["key"] not in known or joint["key"] in self.had_ or asked or self._fresh_end(joint, path):
                    anew.append(joint)
            elif not self._still_right(joint, olds.get(joint["key"]), obj, ends, path):
                anew.append(joint)
            else:
                stay.append((joint, obj))
        self._elsewhere(assembly, old, path)
        if fresh or anew:
            uses = [c for c in work if c["key"] in {u["key"] for u in assembly["uses"]}]
            self._try(uses, lambda: self._put_in_place(assembly, fresh, anew, path))
            self._joined_anew(assembly, anew, olds, path)
        moved = {c["key"] for c in self.changes if c["do"] in ("set", "remake")}
        for joint, obj in stay:
            ends_ = {"%s#%s" % (use.get("part") or use.get("assembly"), end["frame"]) for end in (joint["a"], joint["b"])
                     for use in assembly["uses"] if use["id"] == end.get("use") and not end.get("path")}  # fmt: skip
            if joint["key"] in self.by_hand and ends_ & moved:
                self.finding(joint, tr("{name}: you put it elsewhere, and it stays there.", name=obj.Label), "note")
            asked = self._wanted(self.of([joint["key"]]))
            if asked:
                self._say(tr("Joint: {joint}", joint=joint["title"]))
                self._try(asked, lambda: self._joint_told(obj, joint, asked))
        self._done(work)

    def _elsewhere(self, assembly, old, path):
        """The parts of a STEP file that this has in another place now go there, but not those that a person moved."""
        was = {use["key"]: use for use in old["uses"]}
        for use in assembly["uses"]:
            part, before = self.used.get(path + use["id"]), was.get(use["key"])
            asked = self._wanted([c for c in self.of([use["key"]]) if c["path"] == "stands"])
            if part is None or before is None or not asked:
                continue
            if _near(part.Placement, design._placement(step_parts.rows_of(before["stands"]))):
                part.Placement = design._placement(step_parts.rows_of(use["stands"]))
            else:
                self.finding(use, tr("{name}: you put it elsewhere, and it stays there.", name=part.Label), "note")

    def _joints_by_hand(self):
        """The joints that a person put elsewhere: they are not where the old files have them. (Asked before anything
        changes.) They stay there, unless the file changes their own line."""
        things, self.things, self.by_hand = self.things, self.olds, set()
        try:
            for thing in self.before["assemblies"]:
                path = self._path_of(thing["id"])
                if path is None:
                    continue
                ends = placing.Ends(thing, self.olds, self._built_frame)
                for joint in thing["joints"]:
                    obj = self.made.get(joint["key"])
                    if obj is not None and not joint.get("off") and not self._still_right(joint, joint, obj, ends, path):
                        self.by_hand.add(joint["key"])
        finally:
            self.things, self.builders, self.resumed, self.findings = things, {}, frozenset(), []

    def _fresh_end(self, joint, path):
        """Is one of its two parts new?"""
        return any(path + end["use"] not in self.used for end in (joint["a"], joint["b"]) if "use" in end)

    def _still_right(self, joint, old, obj, ends, path):
        """Can this joint stay as it is? Its line says the same but for range and place, and its two sides are where the
        frames of the file are now."""
        if old is None or self._fresh_end(joint, path):
            return False
        a, b = (merge._bare({k: v for k, v in merge.worked_out({"x": j})["x"].items() if k not in FREE and k != "never"}
                            | {"limits": {}, "at": {}, "op": ""}) for j in (old, joint))  # fmt: skip
        if a != b:
            return False
        if joint["key"] in self.by_hand:
            return True
        right = self._stands_right(joint, obj, ends, path, ends.assembly)
        return self._rigid_still_right(joint, ends, path) if right is None else right

    def _rigid_still_right(self, joint, ends, path):
        """The same for two parts that hold each other where they stood when they were joined."""
        from .. import joints

        obj = self.made[joint["key"]]
        one, other = joints.part2(obj), joints.part1(obj)
        frames = []
        for end, off in ((joint["a"], "a"), (joint["b"], "b")):
            frame = self._own_frame(end, ends, path) if "use" in end else None
            if frame is not None and "offset_" + off in joint:
                frame = placing.joined(frame, placing._offset(joint, off))
            frames.append(frame)
        if None in frames or one is None or other is None:
            return True
        flip = App.Placement() if joint["same_way"] else App.Placement(App.Vector(), App.Rotation(App.Vector(1, 0, 0), 180))
        wanted = self._global(one).multiply(design._placement(frames[0])).multiply(flip)
        return _near(wanted, self._global(other).multiply(design._placement(frames[1])))

    @staticmethod
    def _global(part):
        return part.getGlobalPlacement()

    def _joints_gone(self, old, lines):
        for joint in old["joints"]:
            if joint["key"] not in lines:
                self._joint_out(joint)

    def _joint_out(self, joint, made=None):
        """A joint with its two origins out of the design."""
        from .. import bodies, joints

        obj = made or self.made.get(joint["key"])
        if bodies.alive(obj):
            joints.delete_joint(obj)
        for side in ("moving", "standing"):
            origin = self.made.pop("%s.%s" % (joint["key"], side), None)
            if bodies.alive(origin):
                self.doc.removeObject(origin.Name)
        self.made.pop(joint["key"], None)

    def _put_in_place(self, assembly, fresh, anew, path):
        """New parts in, and every part where it belongs: what a joint that stays holds together stays as it stands."""
        from .. import components, instances

        file = placing.hung(assembly, self.things, self._built_frame)
        file = {name: None if rows is None else design._placement(rows) for name, rows in file.items()}
        holder = self.homes.get(assembly["id"]) or self.parent
        outer = holder.getGlobalPlacement() if holder is not None else App.Placement()
        inner = outer.inverse()
        stands = {}
        for use in assembly["uses"]:
            part = self.used.get(path + use["id"])
            if part is not None:
                stands[use["id"]] = inner.multiply(self._global(part))
        old = {name: place for name, place in stands.items() if path + name not in self.moved_in}
        places = self._places(assembly, file, old, {joint["id"] for joint in anew})
        for use in assembly["uses"]:
            name, place = use.get("part") or use.get("assembly"), places.get(use["id"])
            if place is None:
                place = App.Placement()
                if use in fresh:
                    self.finding(use, tr("where it stands follows from a face; it was put at the origin."))
            part = self.used.get(path + use["id"])
            if part is not None:
                if not _near(place, stands[use["id"]]):
                    around = components.container_of(part)
                    around = around.getGlobalPlacement() if around is not None else App.Placement()
                    part.Placement = around.inverse().multiply(outer).multiply(place)
                continue
            if use not in fresh:
                continue
            self._say(tr("{part} is put in its place", part=use["title"]))
            if self.homes.get(name) is None:
                raise build.Cannot(tr("{part} could not be made.", part=use["title"]))
            if getattr(self.homes[name], build.KEY, "") == use["key"]:
                part = self.homes[name]
                part.Placement = place
            else:
                part = instances.make_instance(self.homes[name], holder, outer.multiply(place),
                                               mirror=design.NORMAL.get(use["mirror"]))  # fmt: skip
                build.mark(part, use["key"])
            self.used[path + use["id"]] = part
            if "assembly" in use and self.homes[name] is part and name not in self.before_things:
                self._uses(self.things[name], part, path + use["id"] + ".")
        self.doc.recompute()
        self._refresh()

    @staticmethod
    def _places(assembly, file, stands, anew):
        """{use: where it goes}: along the joints from the first part, which stays."""
        links = []
        for joint in assembly["joints"]:
            if joint.get("off") or joint.get("close"):
                continue
            ends = [end.get("use") for end in (joint["a"], joint["b"])]
            links.append((ends[0], ends[1], joint["id"] in anew))
        file, stands = dict(file), dict(stands)
        file[None] = stands[None] = App.Placement()
        uses = [use["id"] for use in assembly["uses"]]
        first = next((u for u in uses if u in stands), uses[0] if uses else None)
        out = {None: App.Placement()}
        if first is not None:
            out[first] = stands.get(first) or file.get(first)
        going = True
        while going:
            going = False
            for a, b, is_new in links:
                if (a in out) == (b in out):
                    continue
                known, other = (a, b) if a in out else (b, a)
                source = file if is_new or known not in stands or other not in stands else stands
                if source.get(known) is None or source.get(other) is None or out[known] is None:
                    out[other] = stands.get(other)
                else:
                    out[other] = out[known].multiply(source[known].inverse().multiply(source[other]))
                going = True
        return {use: out.get(use, stands.get(use) or file.get(use)) for use in uses}

    def _joined_anew(self, assembly, anew, olds, path):
        """The joints that are new or other ones now, each with what a person gave the old one."""
        from .. import joints

        for joint in anew:
            old, count = self.made.get(joint["key"]), self._wrong()
            held = self._held_of(old, olds.get(joint["key"])) if old is not None and joints.is_joint(old) else None
            sides = [self.made.pop("%s.%s" % (joint["key"], side), None) for side in ("moving", "standing")]
            aside = [(o, o.Label) for o in [old] + sides if o is not None]
            for obj, label in aside:  # (or FreeCAD gives the new ones a number)
                obj.Label = "%s, as it was" % label  # no-tr
            self._joints(assembly, only=(joint["id"],))
            made = self.joints.get(path + joint["id"])
            if self._wrong() > count or made is None:
                why = self.findings[-1]["reason"] if self._wrong() > count else tr("the joint was not made.")
                self._done(self._wanted(self.of([joint["key"]])), False, why)
                for obj, label in aside:
                    obj.Label = label
                self.made.update({"%s.%s" % (joint["key"], side): o for side, o in zip(("moving", "standing"), sides) if o})
                continue
            if old is not None:
                if held is not None and joints.is_joint(made):  # (a part fixed to the world is just grounded)
                    self._give_back(made, old, held)
                self._joint_out(joint, old)
                for origin in sides:
                    if origin is not None and origin.isAttachedToDocument():
                        self.doc.removeObject(origin.Name)
            self._done(self._wanted(self.of([joint["key"]])))
        self._refresh()

    def _wrong(self):
        return sum(1 for f in self.findings if f["level"] != "note")

    def _held_of(self, obj, old):
        """What a person gave a joint that no line of the file tells."""
        from .. import joints

        known = {"label": obj.Label if old is not None and obj.Label != old["title"] else None}
        known["locked"], known["offsets"] = joints.is_locked(obj), joints.offsets(obj)
        known["rest"] = {kind: limit["rest"] for kind, limit in joints.limits(obj).items()}
        known["off"] = bool(getattr(obj, "Suppressed", False))
        return known

    def _give_back(self, made, old, held):
        from .. import joints, timeline_ops

        if held["label"]:
            made.Label = held["label"]
        same = {k: v for k, v in held["offsets"].items() if k != "mate" and v and v != joints.offsets(made)[k]}
        if same:
            joints.set_offset(made, **same)
        for kind, rest in held["rest"].items():
            limits = joints.limits(made)[kind]
            if rest is not None and limits["rest"] is None:
                joints.set_limits(made, **{kind: dict(limits, rest=rest)})
        for user in [o for o in old.InList if o.ID not in self.own]:  # (a motion link, a study: they go on with the new one)
            for prop, _kind in timeline_ops._link_props(user):
                value = getattr(user, prop)
                if value is old:
                    setattr(user, prop, made)
                elif isinstance(value, (list, tuple)) and old in value:
                    setattr(user, prop, [made if o is old else o for o in value])
        if held["locked"] and joints.fusion_type(made) != "rigid":
            joints.set_locked(made)
        if held["off"]:
            with timeline_ops.inside(self.doc):
                timeline_ops.suppress(self.doc, [made.Name])

    def _joint_told(self, obj, joint, changes):
        """The range, the place and the note of a joint that stays."""
        for change in changes:
            if change["path"] == "note":
                obj.Label2 = change["new"] or ""
        paths = {c["path"] for c in changes}
        only = {word: {m: v for m, v in joint[word].items() if "%s.%s" % (word, m) in paths} for word in ("limits", "at")}
        if any(only.values()):
            self._limits(obj, dict(joint, **only))

    def _built_frame(self, name, step):
        if name not in self.builders and name in self.bodies:
            try:
                part = self.things.get(name) or self.olds[name]
                self.builders[name] = build.Part_(self.doc, part, self.bodies[name], self.names[name]).resume(self.made)
                self.resumed |= {name}
            except Exception as exc:
                warn("partdown: the faces of %s: %s" % (name, exc))
        return super()._built_frame(name, step)

    resumed = frozenset()

    # -- what is kept for the next time

    def _given_away(self):
        """A line that the file has no more, and that a person wants to keep: from now on it is theirs."""
        for change in self.changes:
            if change["do"] == "conflict" and self._line_gone(change) and self._choice(change) == "mine":
                obj = self.made.get(change["key"])
                change["done"] = True
                if obj is not None:
                    build.mark(obj, "")
                    self.own.discard(obj.ID)
                    self.had.add(obj.ID)

    def _never(self):
        """The marks of the lines that could not be made, in this update or before."""
        made = {key for key, _o in self.ours()}
        fresh = {name for name in self.builders if name not in self.resumed}
        old = {k for k in self.kept_never if k.rpartition("#")[0] not in fresh and k not in made and k in self.new_lines}
        self.builders = {name: self.builders[name] for name in fresh}
        return old | set(self.never())

    def _waiting(self):
        """Where the design is not as the files say after this: the lines that it has instead."""
        out, seen = [], set()
        for change in self.changes:
            key, undecided = change["key"], change["done"] is None and self._line_gone(change)
            if key is None or key in seen or not (change["done"] is False or undecided):
                continue
            if change["path"] in ("title", "color", "material", "designation", "form"):
                continue
            seen.add(key)
            if key in self.bodies and key not in self.before_things:
                continue  # (a new part that is there up to the line where it stopped: _never() has that one)
            out += self._row(key)
        return out

    def _row(self, key):
        if key in self.kept_never:
            return []
        for old, new in ((self.before, self.plan), (self.plan, self.before)):
            for word, lists in (("steps", "parts"), ("uses", "assemblies")):
                for i, thing in enumerate(old[lists]):
                    if thing["id"] == key:  # (a whole part or assembly)
                        line = thing if old is self.before else None
                        return [{"thing": None, "word": word, "key": key, "line": line,
                                 "after": old[lists][i - 1]["id"] if i else None}]  # fmt: skip
            for thing in old["parts"] + old["assemblies"]:
                for word in WORDS:
                    for i, line in enumerate(thing.get(word, ()) if word != "uses" or "joints" in thing else ()):
                        if line["key"] == key:
                            return [{"thing": thing["id"], "word": word, "key": key,
                                     "line": line if old is self.before else None,
                                     "after": thing[word][i - 1]["key"] if i else None}]  # fmt: skip
        return []


def _near(a, b, tol=1e-5):
    """The same place: every number of the two matrices."""
    return all(abs(p - q) <= tol for p, q in zip(a.toMatrix().A, b.toMatrix().A))
