# SPDX-License-Identifier: LGPL-2.1-or-later
"""The "+ Add an AI" buttons' file work: tell an AI app how to start Fission 180's MCP server
(docs/fission180/dev/briefs/home-cloud-ai.md, section 4.4). Every path can be passed in, so
the tests write into temporary folders; nothing here shows a window.

Each app keeps its MCP servers in its own file:
  * Claude Desktop: claude_desktop_config.json, {"mcpServers": {name: {"command", "args",
    "env"}}}, in %APPDATA%\\Claude\\ (Windows), ~/Library/Application Support/Claude/ (macOS).
    Claude Desktop has no official Linux build; ~/.config/Claude/ is where the community
    builds look (not verified against an official source). Claude reads it at start, so it
    has to be quit and started again.
  * Gemini CLI: ~/.gemini/settings.json with the same "mcpServers" shape ("command",
    "args", optional "env", "cwd", "timeout" in ms, "trust"), checked in
    github.com/google-gemini/gemini-cli docs/tools/mcp-server.md (October 2026). `/mcp`
    inside Gemini CLI lists the servers.
  * Claude Desktop extension (.mcpb, formerly .dxt): a zip with manifest.json at its root
    plus the server's files; opening it installs it in one click. Manifest fields from
    github.com/modelcontextprotocol/mcpb MANIFEST.md (manifest_version "0.3", October 2026):
    required manifest_version, name, version (semver), description, author {name}, server
    {type "python", entry_point, mcp_config {command, args, env}}; optional display_name,
    tools [{name, description}], keywords, license. "${__dirname}" in args is replaced by
    the folder Claude unpacks the extension into.
  * Claude Code, Codex CLI and other MCP apps: a command line to copy (`claude mcp add ...
    -- <command>`, `codex mcp add <name> -- <command>`: the codex CLI's own usage line in
    openai/codex codex-rs/cli/src/mcp_cmd.rs).

A file that is changed is backed up first (<file>.fission180-backup-<time>), a file that is not
valid JSON is never touched, and the new file is written atomically.
"""

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
import zipfile

from .. import os_files
from ..i18n import tjoin, tr

SERVER_NAME = "fission180"
ENTRY_POINT = "server/fission180/ai/fission180_mcp.py"
MANIFEST_VERSION = "0.3"
_SERVER_MODULES = (
    "tools_core.py",
    "mcp_core.py",
    "mcp_resources.py",
    "docs_core.py",
    "bridge_core.py",
    "fission180_mcp.py",
    "approach_core.py",  # (wave 8, ai-behaviour: the catalogue and mcp_core plan with it)
    "journal.py",  # (fission180_mcp.py: whether the window's program still runs, and its journal)
    "everyday.py",  # (approach_core reads it: requests in everyday words)
    "progress.py",  # (wave 8, ai-speed: fission180_mcp's progress notifications import it)
    "reply.py",  # (bridge_core and mcp_resources write JSON with it)
    "study_kinds.py",  # (the catalogue and approach_core: which simulation studies there are)
)
_DOCS = ("docs", "ai")  # the documents for AI models (resources fission180://docs/...)
_GOLDEN = ("Fission180Tests", "golden", "models")  # examples (fission180://examples/golden/...)
_BESIDE = (
    "i18n.py",  # (the others say their texts with it; without languages beside it: English)
    "i18n_bidi.py",  # (i18n.py: Arabic beside Latin words)
    "i18n_po.py",  # (i18n.py reads a language's files with it)
    "mesh_words.py",
    "code_words.py",
    "code_examples.py",
    "simulation_core.py",  # (study_kinds.py: the study types)
    "cooling_core.py",  # (simulation_core reads its loads)
    "simulation_event_core.py",
    "simulation_meeting_core.py",
    "simulation_nonlinear_core.py",
)
_CATALOG = "catalog"  # a package: every .py file in it goes into the extension


class InstallError(RuntimeError):
    """The connection could not be written; the message is a plain sentence."""


def server_command(python_exe, script_path, bridge_file=None):
    """(command, args) that start the MCP server with Fission 180's own Python."""
    args = [script_path]
    if bridge_file:
        args += ["--bridge-file", bridge_file]
    return python_exe, args


# -- where the apps keep their settings -------------------------------------------------
def claude_desktop_config_path(platform=None, env=None, home=None):
    platform = sys.platform if platform is None else platform
    env = os.environ if env is None else env
    home = os.path.expanduser("~") if home is None else home
    if platform.startswith("win"):
        base = env.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
        return os.path.join(base, "Claude", "claude_desktop_config.json")
    if platform == "darwin":
        return os.path.join(
            home, "Library", "Application Support", "Claude", "claude_desktop_config.json"
        )
    base = env.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    return os.path.join(base, "Claude", "claude_desktop_config.json")


def gemini_settings_path(home=None):
    home = os.path.expanduser("~") if home is None else home
    return os.path.join(home, ".gemini", "settings.json")


# -- JSON settings files ----------------------------------------------------------------
def _read_json(path):
    """The file's JSON object ({} when the file is missing or empty); InstallError when it
    cannot be read or is not a JSON object."""
    if not os.path.exists(path):
        return {}, False
    try:
        with open(path, encoding="utf-8-sig") as stream:
            text = stream.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise InstallError(tr("Fission 180 could not read {path}: {error}", path=path, error=exc))
    if not text.strip():
        return {}, True
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise InstallError(
            tr("Fission 180 did not change {path} because it is not valid JSON ({error}). Fix or remove the "
            "file, then try again.", path=path, error=exc)
        )
    if not isinstance(data, dict):
        raise InstallError(tr("Fission 180 did not change {path}: it does not hold a JSON object.", path=path))
    return data, True


def _backup(path, now=None):
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    target = "%s.fission180-backup-%s" % (path, stamp)
    n = 2
    while os.path.exists(target):
        target = "%s.fission180-backup-%s-%d" % (path, stamp, n)
        n += 1
    try:
        with open(path, "rb") as source, open(target, "xb") as copy:
            copy.write(source.read())
    except OSError as exc:
        raise InstallError(
            tr("Fission 180 could not back up {path}, so it did not change it: {error}", path=path, error=exc)
        )
    return target


def _write_atomic(path, data):
    """Write bytes through a temporary file in the same folder, keeping the old file's
    permissions."""
    folder = os.path.dirname(os.path.abspath(path))
    try:
        os.makedirs(folder, exist_ok=True)
        mode = os.stat(path).st_mode & 0o777 if os.path.exists(path) else None
        handle, tmp = tempfile.mkstemp(prefix=".fission180-", suffix=".tmp", dir=folder)
        try:
            with os.fdopen(handle, "wb") as stream:
                stream.write(data)
            if mode is not None and os.name == "posix":
                os.chmod(tmp, mode)
            os_files.replace_file(tmp, path)  # (Claude Desktop may be reading it)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
    except OSError as exc:
        raise InstallError(tr("Fission 180 could not write {path}: {error}", path=path, error=exc))


def _dump(data):
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def add_to_json_config(path, command, args, server_name=SERVER_NAME, env=None, now=None):
    """Set mcpServers.<server_name> = {"command", "args"(, "env")} in a JSON settings file,
    keeping everything else. Returns what was done, in words."""
    data, existed = _read_json(path)
    servers = data.get("mcpServers", {})
    if not isinstance(servers, dict):
        raise InstallError(tr('Fission 180 did not change {path}: its "mcpServers" is not an object.', path=path))
    entry = {"command": command, "args": list(args)}
    if env:
        entry["env"] = dict(env)
    if servers.get(server_name) == entry:
        return tr("Fission 180 was already set up in {path}; nothing changed.", path=path)
    replaced = server_name in servers
    backup = _backup(path, now) if existed else None
    servers[server_name] = entry
    data["mcpServers"] = servers
    _write_atomic(path, _dump(data))
    if replaced:
        text = tr("Updated Fission 180's entry in {path}.", path=path)
    else:
        text = tr("Added Fission 180 to {path}.", path=path)
    if backup:
        text = tjoin(" ", [text, tr("The previous file was kept as {backup}.", backup=backup)])
    return text


def remove_from_json_config(path, server_name=SERVER_NAME, now=None):
    """Remove mcpServers.<server_name>, keeping a backup. Returns what was done, in words."""
    data, existed = _read_json(path)
    servers = data.get("mcpServers")
    if not existed or not isinstance(servers, dict) or server_name not in servers:
        return tr("Fission 180 was not set up in {path}; nothing changed.", path=path)
    backup = _backup(path, now)
    del servers[server_name]
    _write_atomic(path, _dump(data))
    return tr("Removed Fission 180 from {path}. The previous file was kept as {backup}.", path=path, backup=backup)


def is_configured(path, server_name=SERVER_NAME):
    """Whether an app's settings file has Fission 180's entry (Home's AI card); never raises."""
    try:
        data, _existed = _read_json(path)
    except InstallError:
        return False
    servers = data.get("mcpServers")
    return isinstance(servers, dict) and server_name in servers


ONE_CLAUDE_CONNECTION = (
    tr("If Claude Desktop also lists Fission 180 as an extension (Settings > Extensions), remove "
    "that one: two connections to the same Fission 180 send it the same work twice, and an "
    "extension keeps the connector of the Fission 180 it was made with, also after an update.")
)


def add_to_claude_desktop(command, args, path=None, now=None):
    path = path or claude_desktop_config_path()
    text = add_to_json_config(path, command, args, now=now)
    again = tr("Quit Claude Desktop completely (also from the tray) and start it again.")
    return tjoin(" ", [text, again, ONE_CLAUDE_CONNECTION])


def remove_from_claude_desktop(path=None, now=None):
    return remove_from_json_config(path or claude_desktop_config_path(), now=now)


def add_to_gemini(command, args, path=None, now=None):
    path = path or gemini_settings_path()
    text = add_to_json_config(path, command, args, now=now)
    again = tr("Start Gemini CLI again and type /mcp to check that Fission 180 is listed.")
    return tjoin(" ", [text, again])


def remove_from_gemini(path=None, now=None):
    return remove_from_json_config(path or gemini_settings_path(), now=now)


# -- Claude Desktop extension (.mcpb) ---------------------------------------------------
_SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")


def manifest(version, python_exe, entry_point=ENTRY_POINT, bridge_file=None, tools=None):
    """The extension's manifest.json. python_exe: Fission 180's bundled Python (an absolute
    path, so the extension does not depend on a Python installed on the computer)."""
    if not isinstance(version, str) or not _SEMVER.match(version):
        raise InstallError(tr("the extension needs a version like 1.2.3, got {version}", version=repr(version)))
    args = ["${__dirname}/" + entry_point]
    if bridge_file:
        args += ["--bridge-file", bridge_file]
    if tools is None:
        from . import tools_core

        tools = [
            {"name": t["name"], "description": t["description"].split(". ")[0].rstrip(".") + "."}
            for t in tools_core.TOOLS
        ]
    return {
        "manifest_version": MANIFEST_VERSION,
        "name": SERVER_NAME,
        "display_name": "Fission 180",
        "version": version,
        "description": "Lets Claude build and change the design open in Fission 180, step by step "
        "and with undo.",  # no-tr: (in the extension's file)
        "author": {"name": "Fission 180"},
        "server": {
            "type": "python",
            "entry_point": entry_point,
            "mcp_config": {"command": python_exe, "args": args, "env": {}},
        },
        "tools": tools,
        "keywords": ["cad", "3d", "design", "fission180", "freecad"],
        "license": "LGPL-2.1-or-later",
    }


def mcpb_files(mod_root):
    """{archive name: source path} of the server's files, from <Mod>/Fission180."""
    files = {"server/fission180/__init__.py": os.path.join(mod_root, "fission180", "__init__.py")}
    files["server/fission180/ai/__init__.py"] = os.path.join(
        mod_root, "fission180", "ai", "__init__.py"
    )
    files["server/fission180/os_files.py"] = os.path.join(mod_root, "fission180", "os_files.py")
    for name in _SERVER_MODULES:
        files["server/fission180/ai/" + name] = os.path.join(mod_root, "fission180", "ai", name)
    # what the catalogue takes from beside it (modules that import nothing but each other)
    for name in _BESIDE:
        files["server/fission180/" + name] = os.path.join(mod_root, "fission180", name)
    # the tool catalogue (tools_core and the server read it): the whole package
    folder = os.path.join(mod_root, "fission180", "ai", _CATALOG)
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if name.endswith(".py"):
            files["server/fission180/ai/%s/%s" % (_CATALOG, name)] = os.path.join(folder, name)
    # the documents for AI models, where the server looks for them (server/docs/ai)
    docs = os.path.join(mod_root, *_DOCS)
    for here, dirs, names in os.walk(docs) if os.path.isdir(docs) else []:
        dirs[:] = sorted(d for d in dirs if not d.startswith((".", "_")))
        for name in sorted(names):
            if name.endswith((".md", ".txt", ".json")) and not name.startswith("."):
                rel = os.path.relpath(os.path.join(here, name), mod_root).replace(os.sep, "/")
                files["server/" + rel] = os.path.join(here, name)
    # the golden models, which examples_search and docs_read look up (server/Fission180Tests/...)
    golden = os.path.join(mod_root, *_GOLDEN)
    for name in sorted(os.listdir(golden)) if os.path.isdir(golden) else []:
        if name.endswith(".json") and not name.startswith("."):
            files["server/%s/%s" % ("/".join(_GOLDEN), name)] = os.path.join(golden, name)
    return files


def build_mcpb(out_path, files, manifest_data):
    """Write the .mcpb zip: manifest.json at the root plus files {archive name: source}."""
    for name in files:
        parts = name.replace("\\", "/").split("/")
        if name.startswith(("/", "\\")) or ".." in parts or ":" in name or name == "manifest.json":
            raise InstallError(tr("{name} cannot go into the extension", name=repr(name)))
    for source in files.values():
        if not os.path.isfile(source):
            raise InstallError(tr("Fission 180 could not find {path} to put into the extension.", path=source))
    folder = os.path.dirname(os.path.abspath(out_path))
    try:
        os.makedirs(folder, exist_ok=True)
        handle, tmp = tempfile.mkstemp(prefix=".fission180-", suffix=".tmp", dir=folder)
        os.close(handle)
        try:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("manifest.json", json.dumps(manifest_data, indent=2))
                for name in sorted(files):
                    archive.write(files[name], name.replace("\\", "/"))
            os_files.replace_file(tmp, out_path)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
    except OSError as exc:
        raise InstallError(tr("Fission 180 could not write the extension {path}: {error}", path=out_path, error=exc))
    return out_path


# -- other apps -------------------------------------------------------------------------
def command_line(command, args, platform=None):
    parts = [command] + list(args)
    platform = sys.platform if platform is None else platform
    if platform.startswith("win"):
        return subprocess.list2cmdline(parts)
    return shlex.join(parts)


def other_app_text(command, args, platform=None):
    """What to copy for apps Fission 180 cannot set up itself."""
    line = command_line(command, args, platform)
    return tjoin(
        "\n",
        [
            "Claude Code:",  # no-tr
            "  claude mcp add --transport stdio --scope user %s -- %s" % (SERVER_NAME, line),  # no-tr
            "Codex CLI:",
            "  codex mcp add %s -- %s" % (SERVER_NAME, line),  # no-tr
            tr("Other MCP apps (stdio server):"),
            "  " + tr("command: {command}", command=command),
            "  " + tr("arguments: {arguments}", arguments=json.dumps(list(args))),
        ],
    )
