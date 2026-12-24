# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a person (the window) and an AI (the tool) are told about a Partdown design before and after
it is brought in: how much there is, what cannot be converted and what that means. Pure logic."""

SHOWN = 200  # characters of a line of the file


def counted(many, one, more=None):
    """ "1 part", "3 parts"."""
    return "%d %s" % (many, one if many == 1 else more or one + "s")


def standing(result):
    """How many parts stand in the design, every copy counted."""
    things = {t["id"]: t for t in result["parts"] + result["assemblies"]}
    known = {}

    def many(name):
        thing = things[name]
        if "joints" not in thing:
            return 1
        if name not in known:
            known[name] = sum(u["copies"] * many(u.get("part") or u["assembly"]) for u in _on(thing["uses"]))
        return known[name]

    return many(result["assemblies"][-1]["id"]) if result["assemblies"] else len(result["parts"])


def _on(lines):
    return [line for line in lines if not line.get("off") and not line.get("aside")]


def facts(result):
    """The design in numbers. steps: the lines that become something, sketches with them."""
    parts = result["parts"]
    return {
        "title": result["title"],
        "main": result["main"],
        "parts": len([p for p in parts if p["role"] != "tool"]),
        "shaping_parts": len([p for p in parts if p["role"] == "tool"]),
        "standing": standing(result),
        "joints": sum(len(_on(a["joints"])) for a in result["assemblies"]),
        "parameters": sum(1 for p in parts for one in p["params"] if not one["let"]),
        "steps": sum(len(_on(p["steps"])) for p in parts),
    }


def sentence(result):
    """ "Pen stand: 4 parts (6 pieces with every copy), 3 joints, 5 parameters, 21 steps"."""
    of = facts(result)
    pieces = counted(of["parts"], "part")
    if of["standing"] != of["parts"]:
        pieces += " (%s with every copy)" % counted(of["standing"], "piece")
    if of["shaping_parts"]:
        pieces += " and %s that only cut or fill others" % counted(of["shaping_parts"], "part")
    said = [pieces]
    for key, word in (("joints", "joint"), ("parameters", "parameter"), ("steps", "step")):
        if of[key]:
            said.append(counted(of[key], word))
    return "%s: %s" % (of["title"] or of["main"] or "Design", ", ".join(said))


def place(finding):
    """ "lid.part, line 12"."""
    if finding.get("line"):
        return "%s, line %d" % (finding["file"], finding["line"])
    return finding.get("file") or "The files"


def _once(findings):
    """Each thing once: a part that is used with other values is planned, and refused, again."""
    seen, out = set(), []
    for one in findings:
        key = (one.get("file"), one.get("line"), one["reason"])
        if key not in seen:
            seen.add(key)
            out.append(one)
    return out


def cannot(findings):
    """The findings that stop a part or a whole file."""
    return [f for f in _once(findings) if f["level"] != "note"]


def notes(findings):
    return [f for f in _once(findings) if f["level"] == "note"]


def row(finding):
    """One finding as a line for a person."""
    text = " ".join(str(finding.get("text") or "").split())
    said = "%s: %s" % (place(finding), finding["reason"])
    return "%s\n    %s" % (said, text[:SHOWN]) if text else said


def why_nothing(result):
    """Why nothing at all can be built of these files, or ""."""
    if result["parts"] and any(_on(p["steps"]) for p in result["parts"]):
        return ""
    first = cannot(result["findings"])
    if first:
        return "%s: %s" % (place(first[0]), first[0]["reason"])
    return "There is nothing to build in these files."


def before(result, steps=None):
    """What the window shows before anything is built: [(heading, [lines])], [] when there is nothing
    to say. A heading says what the lines under it mean for the design. steps: the STEP files that came along."""
    out = []
    stops = cannot(result["findings"])
    if stops:
        heading = "Cannot be converted. A part stops before such a line and is marked unfinished; the others come in"
        if steps:
            heading += ". Its finished shape is taken from the STEP file, without a timeline, when it has the part"
        out.append((heading, [row(f) for f in stops]))
    said = [row(f) for f in notes(result["findings"])]
    if said:
        out.append(("Good to know", said))
    return out


def unfinished(report):
    """The parts of an import that were not built to their end."""
    return [p for p in report["parts"] if not p["finished"]]


def after(result, report):
    """What came of an import, in the same form as before(): only what was not said before it."""
    said = {(f.get("file"), f.get("line"), f["reason"]) for f in result["findings"]}
    fresh = [f for f in _once(report["findings"]) if (f.get("file"), f.get("line"), f["reason"]) not in said]
    out = []
    stops = [row(f) for f in fresh if f["level"] != "note"]
    if stops:
        out.append(("Fission could not build these lines", stops))
    if report["failed"]:
        out.append(("Steps that failed", list(report["failed"])))
    rows = ["%s: %d of %d steps" % (p["title"], p["steps"], p["of"]) for p in unfinished(report)]
    if rows:
        out.append(("Unfinished parts", rows))
    told = [row(f) for f in fresh if f["level"] == "note"]
    if told:
        out.append(("Good to know", told))
    off = [r["say"] for r in report["checked"] if not r["ok"]]
    if off:
        out.append(("Not the size that was expected", off))
    return out


def done(report):
    """ "Pen stand: 6 components, 3 joints, 5 parameters"."""
    said = [counted(len([p for p in report["parts"] if p["role"] != "tool"]), "part")]
    if report["components"]:
        said.append("%s in place" % counted(report["components"], "component"))
    for many, word in ((report["joints"], "joint"), (len(report["parameters"]), "parameter")):
        if many:
            said.append(counted(many, word))
    return "%s: %s" % (report["title"] or report["main"], ", ".join(said))


# ---- an update: what a changed file does to a design that was imported before

DOES = (
    ("conflict", "Changed by you and by the file. It stays as you made it, unless you choose the file's"),
    ("set", "Will change"),
    ("blocked", "Cannot be brought in"),
    ("keep", "Stays as you made it"),
)


def listed(names, most=6):
    """ "a, b and c", "a, b, c and 9 more"."""
    names = list(names)
    if len(names) > most + 1:
        names = names[:most] + ["%d more" % (len(names) - most)]
    return names[0] if len(names) == 1 else "%s and %s" % (", ".join(names[:-1]), names[-1]) if names else ""


def ident(change):
    """The name of a change that a choice is made by."""
    return change["key"] if change["path"] is None else "%s %s" % (change["key"], change["path"])


def changes(found):
    """What an update would do: [(conflict, set, blocked or keep, its heading, [changes])], without empty ones."""
    out = []
    for kind, head in DOES:
        does = (kind, "add", "remove", "remake", "move") if kind == "set" else (kind,)
        rows = [c for c in found["changes"] if c["do"] in does]
        if rows:
            out.append((kind, head, rows))
    return out


def nothing(found):
    """Why there is nothing to do, or ""."""
    if any(c["do"] != "keep" for c in found["changes"]):
        return ""
    kept = len(found["changes"])
    if kept:
        return "Nothing to update: the files say what this design was made of. What you changed stays (%s)." % counted(
            kept, "change"
        )
    return "Nothing to update: this design is what the files say."


def update_sentence(found):
    """ "Pen stand: 4 changes, 1 that you decide, 2 that cannot be brought in"."""
    many = {kind: len(rows) for kind, _head, rows in changes(found)}
    said = [counted(many.get("set", 0), "change")] if many.get("set") else []
    if many.get("conflict"):
        said.append("%s changed on both sides" % counted(many["conflict"], "thing"))
    if many.get("blocked"):
        said.append("%d that cannot be brought in" % many["blocked"])
    return "%s: %s" % (found["result"]["title"] or found["result"]["main"], ", ".join(said) or "nothing to change")


def updated(report):
    """ "Pen stand: 4 changes brought in"."""
    done = [c for c in report["changes"] if c["done"] and c["do"] != "keep"]
    return "%s: %s brought in" % (report["title"], counted(len(done), "change"))


def after_update(report, planned=()):
    """What an update left, in the form of before(): [(heading, [lines])]. planned: the findings told before it."""
    out = []
    left = [c for c in report["changes"] if c["done"] is False]
    if left:
        out.append(("Not brought in", [why_not(c) for c in left]))
    asked = [c for c in report["changes"] if c["done"] is None]
    if asked:
        out.append(("Changed on both sides, and left as you made it", [c["say"] for c in asked]))
    if report["failed"]:
        out.append(("Steps that failed", list(report["failed"])))
    said = {(f.get("file"), f.get("line"), f["reason"]) for f in planned}
    reasons = " ".join(c["why"] for c in left)
    fresh = [f for f in _once(report["findings"]) if (f.get("file"), f.get("line"), f["reason"]) not in said]
    stops = [row(f) for f in fresh if f["level"] != "note" and f["reason"] not in reasons]
    if stops:
        out.append(("Fission could not build these lines", stops))
    told = [row(f) for f in fresh if f["level"] == "note"]
    if told:
        out.append(("Good to know", told))
    return out


def why_not(change):
    return "%s %s" % (change["say"], change["why"][:1].upper() + change["why"][1:]) if change["why"] else change["say"]
