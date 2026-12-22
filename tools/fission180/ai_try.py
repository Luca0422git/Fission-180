#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Try out how well an AI works with Fission 180, and measure it (docs/fission180/dev/ai-try.md).

One session is one AI app connected to one Fission 180 without its window, over the real MCP
connector. An AI that can only run commands (a helper of Claude Code) plays the model: it is
shown what an AI app would show its model, sends its tool calls here, and everything it reads
is counted.

    ai_try.py tasks                          the tasks (ai_tasks/tasks.py)
    ai_try.py start --in ROUND --task plate [--code REV_OR_FOLDER] [--tools search|all|core]
                                             opens a session, prints what the model is shown
    ai_try.py round --in ROUND [--code A --code B] [--task ID ...] [--repeat N]
                                             a session for each task and version, each started
                                             by its helper's first command, and what to tell them
    ai_try.py score ROUND [ROUND...]         checks the finished designs and prints one table
    ai_try.py prove [--in ROUND] [TASK...]   every task's scripted solution and its wrong one
    ai_try.py end ROUND                      ends every session still open in a round

In a session's folder stands a small program, `ai`, for the one who plays the model:

    ai brief                                 how all of this goes, in ten lines
    ai show                                  the task and what the AI app shows its model
    ai tools "round the edges"               the app's tool search (--tools search only);
    ai tools select:extrude,hole             ... or the tools of these names
    ai call TOOL '{"argument": 1}'           one call; - reads the JSON from standard input
    ai stop --status done|partly|failed --answer "what the person is told"

--code runs another version of Fission 180 (a commit is unpacked once into ROUND/code), so
before and after are measured the same way. Plain Python; Fission 180 runs on the FreeCAD
fission180-cli finds ($FISSION180_FREECAD, or .fission180-cache/freecad).
"""

import argparse
import base64
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from multiprocessing.connection import Client, Listener

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [HERE, os.path.join(REPO, "src", "Mod", "Fission180")]

sys.modules.setdefault("ai_try", sys.modules[__name__])  # (score.py imports this program)
from ai_tasks import tasks  # noqa: E402

ENV_SESSION = "FISSION180_AI_TRY"
PREFIX = "mcp__fission180__"  # what Claude Code puts before a server's tool names
# code.claude.com/docs/en/mcp (read 2026-12-22): what Claude Code cuts
INSTRUCTIONS_LIMIT = 4096
UPFRONT_LIMIT = 4096
FOUND_LIMIT = 16384
FOUND = 5  # tools one search answers
PRINTED = 25000  # characters; more goes to a file (a helper's shell shows it only 30,000)
START_TIMEOUT = 240.0
CALL_TIMEOUT = 900.0
IDLE = 3 * 3600.0  # a session nobody calls any more ends itself

# What the one who plays the model is told (the page docs/fission180/dev/ai-try.md has it too)
BRIEF = """\
You are the AI in a CAD app. A person asked you for something, and you do it with the tools \
you are shown. Run `FOLDER/ai show` and read all of it (when it names a file, the whole file). \
Then work: `FOLDER/ai call TOOL '{"argument": value}'` runs one tool, and where the app shows \
only names, `FOLDER/ai tools "words"` or `FOLDER/ai tools select:NAME,NAME` loads tools first. \
Look at pictures with your Read tool. Use nothing but this program: open no other file or folder \
and search nothing. Nobody can answer questions: when something is left open, choose, and say \
what you chose. When you are finished, or cannot go on, run `FOLDER/ai stop --status \
done|partly|failed --answer "what you tell the person"`: done only if it is what they asked for."""
TOLD = 'Run "%s/ai brief" in a shell and do exactly what it says.'  # one helper's whole task
CLIENTS = {"search": "claude-code", "all": "claude-ai", "core": "another-ai-app"}


class Problem(Exception):
    """Something the one at the keyboard has to change: a plain sentence."""


# -- files ----------------------------------------------------------------------------------------
def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    part = path + ".part"
    with open(part, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1, ensure_ascii=False)
    os.replace(part, path)


def write_text(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def read_log(folder):
    rows = []
    try:
        with open(os.path.join(folder, "log.jsonl"), encoding="utf-8") as handle:
            for line in handle:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return rows


def sessions_in(rounds):
    """The session folders of the rounds given (a session's own folder counts too)."""
    found = []
    for top in rounds:
        top = os.path.abspath(top)
        if os.path.isfile(os.path.join(top, "session.json")):
            found.append(top)
            continue
        for name in sorted(os.listdir(top) if os.path.isdir(top) else []):
            if os.path.isfile(os.path.join(top, name, "session.json")):
                found.append(os.path.join(top, name))
    return found


# -- which Fission 180 -----------------------------------------------------------------------------
def code_folder(code, round_folder):
    """(folder, short name) of the version to run: a folder, a commit (unpacked once into the
    round's folder) or, left out, this checkout."""
    if not code:
        return REPO, "this"
    if os.path.isdir(code):
        return os.path.abspath(code), os.path.basename(os.path.abspath(code))
    found = subprocess.run(
        ["git", "-C", REPO, "rev-parse", "--verify", "--quiet", code + "^{commit}"],
        capture_output=True,
        text=True,
    )
    if found.returncode:
        raise Problem("--code %s is neither a folder nor a commit" % code)
    commit = found.stdout.strip()[:10]
    folder = os.path.join(round_folder, "code", commit)
    if not os.path.isdir(folder):
        part = "%s.%d" % (folder, os.getpid())
        os.makedirs(part)
        pack = subprocess.Popen(
            ["git", "-C", REPO, "archive", commit, "src/Mod/Fission180", "tools/fission180"],
            stdout=subprocess.PIPE,
        )
        unpack = subprocess.run(["tar", "-x", "-C", part], stdin=pack.stdout)
        if pack.wait() or unpack.returncode:
            raise Problem("could not unpack %s" % commit)
        try:
            os.rename(part, folder)
        except OSError:  # (another start was faster)
            shutil.rmtree(part, ignore_errors=True)
    return folder, commit


def freecad_folder():
    """The FreeCAD to run on: as fission180-cli finds it, or the main checkout's when this one
    is a git worktree."""
    if os.environ.get("FISSION180_FREECAD"):
        return os.environ["FISSION180_FREECAD"]
    places = [REPO]
    shared = subprocess.run(
        ["git", "-C", REPO, "rev-parse", "--path-format=absolute", "--git-common-dir"],
        capture_output=True,
        text=True,
    )
    if shared.returncode == 0:
        places.append(os.path.dirname(shared.stdout.strip()))
    for place in places:
        folder = os.path.join(place, ".fission180-cache", "freecad")
        if os.path.isdir(folder):
            return folder
    return ""


def environment(**more):
    env = dict(os.environ, FISSION180_NO_INTERNET="1", LC_ALL="C.UTF-8", **more)
    for name in ("FISSION180_AI_TOOLS", "FISSION180_CLI_PROFILE", "PYTHONPATH"):
        env.pop(name, None)
    folder = freecad_folder()
    if folder:
        env["FISSION180_FREECAD"] = folder
    return env


# -- what an AI app shows its model ---------------------------------------------------------------
def _flat(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def cut(text, limit):
    return text if len(text) <= limit else text[:limit] + "... [cut]"


def definition(tool, limit=None):
    """A tool as a model reads it: its name, text and arguments."""
    text = tool.get("description", "")
    return _flat(
        {
            "name": tool["name"],
            "description": cut(text, limit) if limit else text,
            "input_schema": tool.get("inputSchema", {}),
        }
    )


def upfront(tool):
    return bool((tool.get("_meta") or {}).get("anthropic/alwaysLoad"))


def shown_at_start(kind, instructions, tools):
    """The text the model starts with. kind search: Claude Code, which gives the names and
    loads a tool when it is looked for; all: an app that hands over every tool; core: an app
    that Fission 180 gives its short list (an older version gives it everything)."""
    parts = []
    if kind == "search":
        now = [t for t in tools if upfront(t)]
        later = [t for t in tools if not upfront(t)]
        parts += ['## Instructions of the connector "fission180"', ""]
        parts += [cut(instructions, INSTRUCTIONS_LIMIT), ""]
        parts += ["## Tools you can call now", ""]
        parts += [definition(t, UPFRONT_LIMIT) for t in now]
        parts += ["", "## Tools you can load (names only)", ""]
        parts += [PREFIX + t["name"] for t in later]
    else:
        parts += ['## Instructions of the connector "fission180"', "", instructions, ""]
        parts += ["## Tools you can call", ""]
        parts += [definition(t) for t in tools]
    return "\n".join(parts) + "\n"


def bare(name):
    return name[len(PREFIX) :] if name.startswith(PREFIX) else name


_WORD = re.compile(r"[a-z0-9]+")
_SMALL = {"the", "an", "of", "and", "or", "to", "in", "on", "with", "for", "from", "by", "is", "it"}


def search(tools, query, most=FOUND):
    """The tools a search finds, best first: "select:a,b" by name, else by words, a word in a
    tool's name before one in its text (as Claude Code's tool search does)."""
    query = query.strip()
    if query.lower().startswith("select:"):
        wanted = [bare(n.strip()) for n in query[7:].split(",") if n.strip()]
        by_name = {t["name"]: t for t in tools}
        return [by_name[n] for n in wanted if n in by_name]
    must = [w[1:].lower() for w in query.split() if w.startswith("+") and len(w) > 1]
    words = [w for w in _WORD.findall(query.lower()) if len(w) > 1 and w not in _SMALL]
    ranked = []
    for place, tool in enumerate(tools):
        name = tool["name"].lower()
        if any(w not in name for w in must):
            continue
        parts = name.split("_")
        text = tool.get("description", "").lower()
        arguments = _flat(tool.get("inputSchema", {})).lower()
        points = 0
        for word in words:
            stem = word[:-1] if len(word) > 3 and word.endswith("s") else word
            if stem in parts or word in parts:
                points += 10
            elif stem in name:
                points += 5
            if stem in text:
                points += 3
            elif stem in arguments:
                points += 1
        if points:
            ranked.append((-points, place, tool))
    return [tool for _points, _place, tool in sorted(ranked, key=lambda r: r[:2])[:most]]


# -- a session (its own process) ------------------------------------------------------------------
class Session:
    """Holds the MCP connection, answers the `ai` program and writes the log."""

    def __init__(self, folder):
        self.folder = folder
        self.info = read_json(os.path.join(folder, "session.json"))
        self.loaded = set()
        self.count = 0
        self.tools = []
        self.mcp = None
        for name in ("pictures", "replies", "work", "finished"):
            os.makedirs(os.path.join(folder, name), exist_ok=True)

    def log(self, kind, **more):
        row = dict({"kind": kind, "at": round(time.time(), 3)}, **more)
        with open(os.path.join(self.folder, "log.jsonl"), "a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    def open(self):
        from Fission180Tests.headless import agent_e2e

        agent_e2e.TIMEOUT = CALL_TIMEOUT
        code = self.info["code"]
        kind = self.info["tools"]
        command = [os.path.join(code, "tools", "fission180", "fission180-cli"), "mcp", "--headless"]
        short = os.path.join(
            code, "src", "Mod", "Fission180", "fission180", "ai", "catalog", "core_set.py"
        )
        if os.path.exists(short):
            command += ["--tools", "core" if kind == "core" else "all"]
        env = environment()
        env.pop(
            "FISSION180_AI_NAMES", None
        )  # (an AI has to name what it makes, as it has to in the app)
        os.chdir(os.path.join(self.folder, "work"))
        started = time.time()
        self.mcp = agent_e2e.Mcp(command, env)
        answer = self.mcp.request(
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": CLIENTS[kind], "version": "1"},
            },
        )["result"]
        self.mcp.notify("notifications/initialized")
        self.tools = self.mcp.request("tools/list")["result"]["tools"]
        self.loaded = {t["name"] for t in self.tools if kind != "search" or upfront(t)}
        task = tasks.BY_ID.get(self.info.get("task") or "")
        if task and task.get("design"):
            path = os.path.join(self.folder, "work", task["design"])
            shutil.copyfile(os.path.join(HERE, "ai_tasks", "data", task["design"]), path)
            opened = self.quiet("open_design", {"path": path})
            if opened.get("isError"):
                raise Problem("the task's design did not open: %s" % text_of(opened))
        if task and task.get("file"):
            source = os.path.join(HERE, "ai_tasks", "data", task["file"])
            shutil.copyfile(source, their_file(self.folder, task))
        said = shown_at_start(kind, answer.get("instructions", ""), self.tools)
        write_text(os.path.join(self.folder, "app.md"), said)
        self.log(
            "start",
            characters=len(said),
            instructions=len(answer.get("instructions", "")),
            tools=len(self.tools),
            version=(answer.get("serverInfo") or {}).get("version"),
            seconds=round(time.time() - started, 2),
        )

    def quiet(self, name, args):
        """A call of ours, not the model's: not in the log."""
        answer = self.mcp.request("tools/call", {"name": name, "arguments": args})
        return answer.get("result") or {
            "content": [{"type": "text", "text": _flat(answer.get("error"))}],
            "isError": True,
        }

    # what `ai` asks for
    def show(self):
        if not any(row["kind"] == "show" for row in read_log(self.folder)):
            self.log("show")
        with open(os.path.join(self.folder, "app.md"), encoding="utf-8") as handle:
            return handle.read()

    def find(self, query):
        if self.info["tools"] != "search":
            return "This AI app gave you its tools at the start: there is no search."
        found = search(
            [t for t in self.tools if not upfront(t)] + [t for t in self.tools if upfront(t)], query
        )
        self.loaded.update(t["name"] for t in found)
        text = "\n".join(definition(t, FOUND_LIMIT) for t in found) or "No tool was found."
        self.log("find", query=query, found=[t["name"] for t in found], characters=len(text))
        return text

    def call(self, name, args):
        name = bare(name)
        listed = {t["name"] for t in self.tools}
        if name in listed and name not in self.loaded:
            text = "%s%s is not loaded yet, so its arguments are not known: ai tools select:%s" % (
                PREFIX,
                name,
                name,
            )
            self.log("unloaded", tool=name, characters=len(text))
            return text
        self.count += 1
        before = time.time()
        result = self.quiet(name, args)
        seconds = time.time() - before
        text, pictures, shown = text_of(result), [], []
        for item in result.get("content", []):
            if item.get("type") != "image":
                continue
            data = base64.b64decode(item["data"])
            part = "-%d" % (len(pictures) + 1) if pictures else ""
            path = os.path.join(self.folder, "pictures", "%03d-%s%s.png" % (self.count, name, part))
            with open(path, "wb") as handle:
                handle.write(data)
            size = [int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")]
            pictures.append(size)
            shown.append("[picture, %d x %d: %s]" % (size[0], size[1], path))
        refused = bool(result.get("isError"))
        said = "\n".join(([("Error: " if refused else "") + text] if text else []) + shown)
        write_text(os.path.join(self.folder, "replies", "%03d-%s.txt" % (self.count, name)), said)
        self.log(
            "call",
            number=self.count,
            tool=name,
            args=args,
            refused=refused,
            characters=len(text),
            written=len(_flat(args)) + len(name),
            pictures=pictures,
            seconds=round(seconds, 3),
        )
        return said

    def stop(self, status, answer):
        """Keeps every open design for the check, then ends Fission 180."""
        kept = []
        try:
            listed = json_of(text_of(self.quiet("list_designs", {}))) or {}
            designs = sorted(listed.get("designs", []), key=lambda d: not d.get("active"))
            for number, design in enumerate(designs):
                name = design.get("id") or design.get("name")
                self.quiet("switch_design", {"design": name})
                path = os.path.join(self.folder, "finished", "%d.FCStd" % (number + 1))
                saved = self.quiet("save_as", {"path": path, "overwrite": True})
                if saved.get("isError"):
                    self.log("trouble", text="not saved: %s" % text_of(saved)[:400])
                else:
                    kept.append(
                        {
                            "file": path,
                            "name": design.get("name"),
                            "active": bool(design.get("active")),
                        }
                    )
        except Exception as exc:
            self.log("trouble", text="the designs were not kept: %s" % exc)
        self.log(
            "stop", status=status, answer=answer, designs=kept, characters_answered=len(answer)
        )
        self.mcp.close()
        write_text(os.path.join(self.folder, "fission180.log"), "\n".join(self.mcp.stderr) + "\n")
        return "Ended. %d design%s kept." % (len(kept), "" if len(kept) == 1 else "s")

    def serve(self):
        key = secrets.token_hex(16)
        with Listener(("127.0.0.1", 0), authkey=key.encode()) as listener:
            listener._listener._socket.settimeout(IDLE)
            self.info.update(port=listener.address[1], key=key, pid=os.getpid(), state="open")
            write_json(os.path.join(self.folder, "session.json"), self.info)
            while True:
                try:
                    link = listener.accept()
                except TimeoutError:
                    self.stop("left", "")
                    break
                except Exception:  # (a caller that went away, or without the key)
                    continue
                with link:
                    what = ""
                    try:
                        what, rest = link.recv()
                        link.send((True, getattr(self, what)(*rest)))
                    except Exception as exc:
                        self.log("trouble", text="%s: %s" % (what, exc))
                        try:
                            link.send((False, "Fission 180 stopped working: %s" % exc))
                        except Exception:
                            pass
                if what == "stop":
                    break
        self.info["state"] = "ended"
        write_json(os.path.join(self.folder, "session.json"), self.info)


def text_of(result):
    return "\n".join(
        item.get("text", "") for item in result.get("content", []) if item.get("type") == "text"
    )


def json_of(text):
    start = text.find("{")
    try:
        return json.loads(text[start:]) if start >= 0 else None
    except ValueError:
        return None


def serve(folder):
    session = Session(folder)
    try:
        session.open()
    except Exception as exc:
        session.info.update(state="failed", problem=str(exc))
        write_json(os.path.join(folder, "session.json"), session.info)
        return 1
    session.serve()
    return 0


# -- the keyboard's side --------------------------------------------------------------------------
def ask(folder, what, *rest):
    info = read_json(os.path.join(folder, "session.json"))
    if info is None:
        raise Problem("%s is no session" % folder)
    if info.get("state") in ("waiting", "starting"):
        info = launch(folder)
    if info.get("state") != "open":
        raise Problem("this session is %s" % info.get("state", "not open"))
    try:
        with Client(("127.0.0.1", info["port"]), authkey=info["key"].encode()) as link:
            link.send((what, rest))
            fine, answer = link.recv()
    except (OSError, EOFError) as exc:
        raise Problem("this session does not answer (%s)" % (exc or "it ended"))
    if not fine:
        raise Problem(answer)
    return answer


def begin(round_folder, task, code, kind, name=None, later=False):
    """Makes a session; its folder, once the model could begin (later: its Fission 180 starts
    with the first thing asked of it, so a round of twenty does not run twenty at once)."""
    round_folder = os.path.abspath(round_folder)
    os.makedirs(round_folder, exist_ok=True)
    source, version = code_folder(code, round_folder)
    if task and task not in tasks.BY_ID:
        raise Problem("no task %s: %s" % (task, ", ".join(t["id"] for t in tasks.TASKS)))
    base = name or "%s-%s-%s" % (task or "free", version, kind)
    folder, number = os.path.join(round_folder, base), 1
    while True:
        try:
            os.makedirs(folder)
            break
        except FileExistsError:
            number += 1
            folder = os.path.join(round_folder, "%s-%d" % (base, number))
    info = {"task": task, "code": source, "version": version, "tools": kind, "state": "waiting"}
    write_json(os.path.join(folder, "session.json"), info)
    program = os.path.join(folder, "ai")
    write_text(
        program,
        '#!/bin/sh\n%s="%s" exec "%s" "%s" "$@"\n'
        % (ENV_SESSION, folder, sys.executable, os.path.abspath(__file__)),
    )
    os.chmod(program, 0o755)
    if not later:
        launch(folder)
    return folder


def launch(folder):
    """Starts a waiting session's Fission 180 (once, also when two commands ask at a time);
    what session.json says when it is open."""
    try:
        os.close(os.open(os.path.join(folder, "started"), os.O_CREAT | os.O_EXCL))
    except FileExistsError:
        return _opened(folder, None)
    with open(os.path.join(folder, "session.log"), "wb") as output:
        process = subprocess.Popen(
            [sys.executable, os.path.abspath(__file__), "serve", folder],
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=output,
            start_new_session=True,
        )
    return _opened(folder, process)


def _opened(folder, process):
    end = time.time() + START_TIMEOUT
    while time.time() < end:
        info = read_json(os.path.join(folder, "session.json"), {})
        if info.get("state") in ("open", "ended"):
            return info
        if info.get("state") == "failed" or (process and process.poll() is not None):
            raise Problem("Fission 180 did not start: %s (%s)" % (info.get("problem", "?"), folder))
        time.sleep(0.1)
    if process:
        process.terminate()
    raise Problem("Fission 180 did not start within %d s (%s)" % (START_TIMEOUT, folder))


def printed(text, folder, name):
    """The text, or where to read it when a shell would cut it."""
    if len(text) <= PRINTED:
        return text
    path = write_text(os.path.join(folder, name), text)
    return "(%d characters: read all of %s)" % (len(text), path)


def their_file(folder, task):
    """Where the file a task comes with lies in this session's folder."""
    return os.path.join(os.path.abspath(folder), "work", task["file"])


def show(folder):
    info = read_json(os.path.join(folder, "session.json"), {})
    task = tasks.BY_ID.get(info.get("task") or "")
    parts = []
    if task:
        parts += ["# What the person asks", "", task["text"], ""]
        if task.get("design"):
            parts += ["(They have the design %s open in Fission 180.)" % task["design"][:-6], ""]
        if task.get("file"):
            parts += ["(Their file: %s)" % their_file(folder, task), ""]
    parts += ["# What the AI app shows you", "", printed(ask(folder, "show"), folder, "app.md")]
    return "\n".join(parts)


def arguments(text):
    if text == "-":
        text = sys.stdin.read()
    try:
        args = json.loads(text or "{}")
    except ValueError as exc:
        raise Problem("the arguments are not JSON: %s" % exc)
    if not isinstance(args, dict):
        raise Problem('the arguments are one JSON object, {"name": value}')
    return args


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(prog="ai_try.py", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("tasks", help="the tasks a round can have")
    p = sub.add_parser("start", help="open a session and print what the model is shown")
    p.add_argument("--in", dest="round", required=True, help="the round's folder")
    p.add_argument("--task", help="a task's id (ai_try.py tasks); none: a free session")
    p.add_argument("--code", help="a commit or a folder of another version (default: this one)")
    p.add_argument("--tools", choices=sorted(CLIENTS), default="search")
    p.add_argument("--name", help="the session's folder in the round")
    p.add_argument("--quiet", action="store_true", help="print only the session's folder")
    p = sub.add_parser("round", help="a session for each task and version")
    p.add_argument("--in", dest="round", required=True, help="the round's folder")
    p.add_argument("--code", action="append", help="a version; again for the next one")
    p.add_argument("--task", action="append", help="a task's id; again for more (default: all)")
    p.add_argument("--tools", choices=sorted(CLIENTS), default="search")
    p.add_argument("--repeat", type=int, default=1, help="sessions of each task and version")
    for name, text in (
        ("brief", "what the one who plays the model is told"),
        ("show", "the task and what the app shows"),
        ("tools", "tool search"),
    ):
        p = sub.add_parser(name, help=text)
        p.add_argument("-s", "--session", default=os.environ.get(ENV_SESSION))
        if name == "tools":
            p.add_argument("query")
    p = sub.add_parser("call", help="one tool call")
    p.add_argument("-s", "--session", default=os.environ.get(ENV_SESSION))
    p.add_argument("tool")
    p.add_argument("json", nargs="?", default="{}")
    p = sub.add_parser("stop", help="end a session")
    p.add_argument("-s", "--session", default=os.environ.get(ENV_SESSION))
    p.add_argument("--status", choices=["done", "partly", "failed"], required=True)
    p.add_argument("--answer", required=True, help="what the person is told at the end")
    p = sub.add_parser("end", help="end every session of a round that is still open")
    p.add_argument("round", nargs="+")
    p = sub.add_parser("score", help="check the finished designs and print one table")
    p.add_argument("round", nargs="+")
    p.add_argument("--details", action="store_true", help="every check that failed")
    p = sub.add_parser("prove", help="the scripted solutions and the wrong ones")
    p.add_argument("--in", dest="round", help="keep the sessions in this folder")
    p.add_argument("--code", help="a commit or a folder of another version")
    p.add_argument("task", nargs="*")
    p = sub.add_parser("serve")
    p.add_argument("folder")
    args = parser.parse_args(argv)
    try:
        return run(args)
    except Problem as exc:
        print("[Fission 180] %s" % exc, file=sys.stderr)
        return 1


def run(args):
    if args.command == "serve":
        return serve(args.folder)
    if args.command == "tasks":
        for task in tasks.TASKS:
            print("%-9s %-11s %s\n" % (task["id"], task["area"], task["text"]))
        return 0
    if args.command == "start":
        folder = begin(args.round, args.task, args.code, args.tools, args.name)
        if args.quiet:
            print(folder)
            return 0
        print("Session: %s (its program: %s)\n" % (folder, os.path.join(folder, "ai")))
        with open(os.path.join(folder, "app.md"), encoding="utf-8") as handle:
            print(printed(handle.read(), folder, "app.md"))
        return 0
    if args.command == "round":
        for task in args.task or [t["id"] for t in tasks.TASKS]:
            for _again in range(max(1, args.repeat)):
                for code in args.code or [None]:
                    print(TOLD % begin(args.round, task, code, args.tools, later=True))
        return 0
    if args.command == "end":
        for folder in sessions_in(args.round):
            if read_json(os.path.join(folder, "session.json"), {}).get("state") != "open":
                continue
            try:
                print("%s: %s" % (folder, ask(folder, "stop", "left", "")))
            except Problem as exc:  # (its Fission 180 is gone: a restarted machine)
                print("%s: %s" % (folder, exc))
        return 0
    if args.command in ("score", "prove"):
        from ai_tasks import score

        if args.command == "score":
            return score.main(sessions_in(args.round), args.details)
        return score.prove(args.task, args.round, args.code)
    folder = args.session
    if not folder:
        raise Problem("which session? Use the `ai` program in its folder, or -s FOLDER")
    if args.command == "brief":
        print(BRIEF.replace("FOLDER", folder))
    elif args.command == "show":
        print(show(folder))
    elif args.command == "tools":
        print(printed(ask(folder, "find", args.query), folder, "found.txt"))
    elif args.command == "call":
        said = ask(folder, "call", args.tool, arguments(args.json))
        print(printed(said, folder, "last-reply.txt"))
    elif args.command == "stop":
        print(ask(folder, "stop", args.status, args.answer))
    return 0


if __name__ == "__main__":
    sys.exit(main())
