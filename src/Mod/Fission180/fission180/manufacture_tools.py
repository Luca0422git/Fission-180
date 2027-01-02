# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Tool Library of the MANUFACTURE workspace, without Qt: where tools are kept.

Libraries (Fusion's left column):
- "document": the tools the open design's operations use (kept inside each operation, so a
  design carries its tools with it). Editing one changes every operation that uses it.
- "local:<name>": the person's own libraries on this computer, kept as FreeCAD's own tool
  files so FreeCAD's CAM can read them too: <folder>/Bit/<id>.fctb (one tool-bit file per
  tool, manufacture_core.to_fctb) and <folder>/Library/<name>.fctl (the list with the tool
  numbers). The folder is Fission180/ToolLibrary in FreeCAD's user data folder.
- "sample:mm" / "sample:in": Fission 180's own small sample libraries (read only; copy a
  tool into a local library to change it).
"""

import json
import os
import re
import uuid

import FreeCAD as App

from . import log
from . import manufacture_core as core
from .i18n import tjoin, tr

CamError = core.CamError
DEFAULT_LOCAL = "Local"
SAMPLES = {
    "sample:mm": tr("Fission 180 Samples (Metric)"),
    "sample:in": tr("Fission 180 Samples (Inch)"),
}


def base_dir():
    override = os.environ.get("FISSION180_TOOL_LIBRARY")
    if override:
        return override
    return os.path.join(App.getUserAppDataDir(), "Fission180", "ToolLibrary")


def _dirs(create=False):
    base = base_dir()
    bit, lib = os.path.join(base, "Bit"), os.path.join(base, "Library")
    if create:
        os.makedirs(bit, exist_ok=True)
        os.makedirs(lib, exist_ok=True)
    return bit, lib


def _safe(name):
    # letters of every language are kept (before: "Fräsen" became "Frsen", a Japanese name
    # was refused); what a file name cannot hold (/ \\ : * ? " < > |) goes
    name = re.sub(r"[^\w .-]+", "", str(name or ""), flags=re.UNICODE).strip(" .")
    if not name:
        raise CamError(tr("Give the library a name (letters, digits, spaces)."))
    return name[:60]


def local_names():
    _bit, lib = _dirs()
    found = []
    if os.path.isdir(lib):
        for name in sorted(os.listdir(lib)):
            if name.endswith(".fctl"):
                found.append(name[: -len(".fctl")])
    if DEFAULT_LOCAL not in found:
        found.insert(0, DEFAULT_LOCAL)
    return found


def library_title(name):
    """The name of a library of one's own as it is shown (the first one, Local, is Fission 180's word)."""
    return tr("Local") if name == DEFAULT_LOCAL else name


def libraries(doc=None):
    """[{"key", "title", "readonly", "group"}] in Fusion's order: Document, Local, samples."""
    out = []
    if doc is not None:
        out.append(
            {
                "key": "document",
                "title": tr("Document: {name}", name=doc.Label),
                "readonly": False,
                "group": tr("Document"),
            }
        )
    for name in local_names():
        out.append(
            {
                "key": "local:" + name,
                "title": library_title(name),
                "readonly": False,
                "group": tr("Local"),
            }
        )
    for key, title in SAMPLES.items():
        out.append(
            {"key": key, "title": title, "readonly": True, "group": tr("Fission 180 Library")}
        )
    return out


def _read_list(name):
    _bit, lib = _dirs()
    path = os.path.join(lib, _safe(name) + ".fctl")
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return list(data.get("tools") or [])
    except Exception as exc:
        raise CamError(
            tr("The library file {file} could not be read: {error}", file=path, error=exc)
        )


def _write_list(name, entries):
    _bit, lib = _dirs(create=True)
    path = os.path.join(lib, _safe(name) + ".fctl")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"version": 1, "tools": entries}, handle, indent=2)


def _document_tools(doc):
    from . import manufacture

    found = {}
    for setup in manufacture.setups(doc):
        for op in manufacture.operations(setup):
            tool = manufacture.op_data(op)["options"].get("tool")
            if tool:
                key = tool.get("id") or "%s|%s" % (tool["number"], tool["name"])  # stays-english (a key)
                first = found.setdefault(key, tool)
                # (a preset saved in one operation is there for the others)
                have = [row["name"].lower() for row in first["presets"]]
                first["presets"] += [r for r in tool["presets"] if r["name"].lower() not in have]
    return list(found.values())


def tools(key, doc=None):
    """The tools of a library, by tool number."""
    if key == "document":
        found = _document_tools(doc) if doc is not None else []
    elif key in SAMPLES:
        found = core.sample_library("in" if key.endswith(":in") else "mm")
    elif key.startswith("local:"):
        bit, _lib = _dirs()
        found = []
        for entry in _read_list(key[6:]):
            path = os.path.join(bit, str(entry.get("path") or ""))
            try:
                with open(path, "r", encoding="utf-8") as handle:
                    tool = core.from_fctb(json.load(handle))
            except (OSError, ValueError, CamError):
                continue  # (a tool file removed or damaged outside Fission 180)
            try:
                tool["number"] = int(entry.get("nr", tool["number"]))
            except (TypeError, ValueError):
                pass
            if not tool.get("id"):
                tool["id"] = os.path.splitext(os.path.basename(path))[0]
            found.append(tool)
    else:
        raise CamError(
            tr(
                "Unknown tool library {key}.",
                key=repr(key),
            )
        )
    return sorted(found, key=lambda t: (t["number"], t["name"]))


def find(key, tool_id, doc=None):
    for tool in tools(key, doc):
        if tool.get("id") == tool_id:
            return tool
    return None


def next_number(key, doc=None):
    used = {t["number"] for t in tools(key, doc)}
    n = 1
    while n in used:
        n += 1
    return n


def save_tool(key, tool, doc=None):
    """Keep `tool` in library `key` (new, or replacing the one with its id). Returns it."""
    tool = core.tool(tool)
    problems = core.tool_problems(tool)
    if problems:
        raise CamError(tjoin(" ", problems))
    if key in SAMPLES:
        raise CamError(
            tr("The sample library cannot be changed: copy the tool into a library of your own.")
        )
    if key == "document":
        return _save_document_tool(doc, tool)
    if not key.startswith("local:"):
        raise CamError(
            tr(
                "Unknown tool library {key}.",
                key=repr(key),
            )
        )
    name = key[6:]
    if not tool.get("id") or str(tool["id"]).startswith("sample-"):
        tool["id"] = str(uuid.uuid4())
    bit, _lib = _dirs(create=True)
    file_name = "%s.fctb" % tool["id"]
    with open(os.path.join(bit, file_name), "w", encoding="utf-8") as handle:
        json.dump(core.to_fctb(tool), handle, indent=2)
    entries = [e for e in _read_list(name) if e.get("path") != file_name]
    entries.append({"nr": int(tool["number"]), "path": file_name})
    entries.sort(key=lambda e: int(e.get("nr", 0)))
    _write_list(name, entries)
    log("tool %s kept in library %s" % (core.tool_title(tool), name))
    return tool


def keep_presets(tool):
    """The presets of an operation's tool go to the tool of that id in the local library it came
    from; the library's name, or "" when it is from none."""
    for name in local_names():
        key = "local:" + name
        if any(e.get("path") == "%s.fctb" % tool.get("id") for e in _read_list(name)):
            found = find(key, tool["id"])
            save_tool(key, core.merge(found, {"presets": tool["presets"]}))
            return name
    return ""


def _save_document_tool(doc, tool):
    from . import manufacture

    if doc is None or not tool.get("id"):
        raise CamError(
            tr(
                "A design's own tools are the ones its operations use: pick the tool in an operation."
            )
        )
    changed = 0
    for setup in manufacture.setups(doc):
        for op in manufacture.operations(setup):
            data = manufacture.op_data(op)
            used = data["options"].get("tool")
            if used and used.get("id") == tool["id"]:
                data["options"]["tool"] = tool
                manufacture.update_operation(op, options=data["options"])
                changed += 1
    if not changed:
        raise CamError(tr("No operation of this design uses that tool."))
    log("tool %s changed in %d operation(s)" % (core.tool_title(tool), changed))
    return tool


def delete_tool(key, tool_id, doc=None):
    if key in SAMPLES:
        raise CamError(tr("The sample library cannot be changed."))
    if key == "document":
        raise CamError(
            tr(
                "A design's own tools are the ones its operations use: give the operation another "
                "tool instead."
            )
        )
    name = key[6:]
    bit, _lib = _dirs()
    file_name = "%s.fctb" % tool_id
    entries = _read_list(name)
    kept = [e for e in entries if e.get("path") != file_name]
    if len(kept) == len(entries):
        return False
    _write_list(name, kept)
    still_used = any(
        e.get("path") == file_name
        for other in local_names()
        if other != name
        for e in _read_list(other)
    )
    if not still_used:
        try:
            os.remove(os.path.join(bit, file_name))
        except OSError:
            pass
    return True


def copy_tool(tool, to_key, doc=None):
    """A copy of `tool` (from any library) in the local library `to_key`, with the next free
    tool number when its own is taken there."""
    if not to_key.startswith("local:"):
        raise CamError(tr("Tools are copied into a library of your own (Local)."))
    new = core.tool(dict(tool, id=""))
    if new["number"] in {t["number"] for t in tools(to_key, doc)}:
        new["number"] = next_number(to_key, doc)
    return save_tool(to_key, new, doc)


def new_library(name):
    name = _safe(name)
    if name in local_names() and os.path.isfile(os.path.join(_dirs()[1], name + ".fctl")):
        raise CamError(tr("There is already a library named {name}.", name=name))
    _write_list(name, [])
    return "local:" + name


def delete_library(key):
    if not key.startswith("local:"):
        raise CamError(tr("Only libraries of your own can be deleted."))
    name = key[6:]
    for tool in tools(key):
        delete_tool(key, tool["id"])
    try:
        os.remove(os.path.join(_dirs()[1], _safe(name) + ".fctl"))
    except OSError:
        pass
    return True


def rename_library(key, name):
    """A library of your own under another name (its tools and their numbers kept)."""
    if not key.startswith("local:"):
        raise CamError(tr("Only libraries of your own can be renamed."))
    old, new = key[6:], _safe(name)
    if new == old:
        return key
    if new in local_names() and os.path.isfile(os.path.join(_dirs()[1], new + ".fctl")):
        raise CamError(tr("There is already a library named {name}.", name=new))
    entries = _read_list(old)
    _write_list(new, entries)
    try:
        os.remove(os.path.join(_dirs()[1], _safe(old) + ".fctl"))
    except OSError:
        pass
    log("tool library %s renamed %s" % (old, new))
    return "local:" + new


EXPORT_KIND = "fission180-tool-library"


def export_library(key, path, doc=None):
    """Every tool of library `key` (any library) written to `path` as one file (JSON) that
    import_library reads back on this or another computer. Returns how many tools."""
    found = tools(key, doc)
    if not found:
        raise CamError(tr("That library has no tool to export."))
    title = dict((lib["key"], lib["title"]) for lib in libraries(doc)).get(key, key)
    data = {"kind": EXPORT_KIND, "version": 1, "name": title, "tools": found}
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
    except OSError as exc:
        raise CamError(
            tr("The library could not be written to {file}: {error}", file=path, error=exc)
        )
    log("tool library %s exported to %s (%d tools)" % (title, path, len(found)))
    return len(found)


def _free_name(name):
    name = _safe(name)
    taken = set(local_names())
    if name not in taken or not os.path.isfile(os.path.join(_dirs()[1], name + ".fctl")):
        return name
    n = 2
    while "%s %d" % (name, n) in taken:
        n += 1
    return "%s %d" % (name, n)


def import_library(path):
    """A new library of your own from a file: one written by export_library, a FreeCAD tool
    library (.fctl, its tool bits beside it or in the Bit folder next to its folder) or a
    single FreeCAD tool bit (.fctb). Named after the file (or the exported library), with a
    number added when that name is taken. Returns its key."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        raise CamError(
            tr("{file} could not be read as a tool library: {error}", file=path, error=exc)
        )
    stem = os.path.splitext(os.path.basename(path))[0]
    found = []
    skipped = 0
    if isinstance(data, dict) and data.get("kind") == EXPORT_KIND:
        if isinstance(data.get("name"), str):
            stem = data["name"] or stem
        for given in data.get("tools") or []:
            if not isinstance(given, dict):
                skipped += 1  # (not a tool: before, an AttributeError and no word)
                continue
            found.append(core.tool(given))
    elif isinstance(data, dict) and isinstance(data.get("tools"), list):
        here = os.path.dirname(os.path.abspath(path))
        for entry in data["tools"]:
            if not isinstance(entry, dict):
                skipped += 1
                continue
            rel = str(entry.get("path") or "")
            for folder in (here, os.path.join(os.path.dirname(here), "Bit")):
                bit = os.path.join(folder, rel)
                if rel and os.path.isfile(bit):
                    break
            else:
                continue
            try:
                with open(bit, "r", encoding="utf-8") as handle:
                    tool = core.from_fctb(json.load(handle))
                tool["number"] = int(entry.get("nr", tool["number"]))
            except (OSError, ValueError, TypeError, AttributeError, CamError):
                skipped += 1
                continue
            found.append(tool)
    elif isinstance(data, dict) and "shape" in data:
        found.append(core.from_fctb(data))
    if not found:
        raise CamError(
            tr("{file} holds no tool Fission 180 can read.", file=os.path.basename(path))
        )
    if skipped:
        log("tool library %s: %d entries that are not tools left out" % (path, skipped))
    try:
        free = _free_name(stem)
    except CamError:  # (a file name with nothing a library name can hold)
        free = _free_name("Imported tools")  # no-tr (a file name)
    key = "local:" + free
    _write_list(key[6:], [])
    for tool in found:
        save_tool(key, dict(tool, id=""))
    log("tool library %s imported from %s (%d tools)" % (key[6:], path, len(found)))
    return key


def import_fctb(path, to_key):
    """A FreeCAD tool-bit file (.fctb) copied into a local library."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            tool = core.from_fctb(json.load(handle))
    except (OSError, ValueError) as exc:
        raise CamError(tr("That file could not be read as a FreeCAD tool: {error}", error=exc))
    return copy_tool(tool, to_key)
