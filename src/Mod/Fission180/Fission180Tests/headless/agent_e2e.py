# SPDX-License-Identifier: LGPL-2.1-or-later
"""An AI agent's end-to-end test (docs/fission180/dev/cadcraft-lessons.md idea 3, after
CADCraft's agent_draws_a_plate_with_holes): a real part is built ONLY through MCP and
checked ONLY through MCP, the way an AI app does it.

The MCP server is started as an AI app starts it (by default `tools/fission180/fission180-cli
mcp --headless`: Fission 180 without its window, the tools run in that process) and this
script speaks JSON-RPC to it over stdin / stdout. It makes a 60 x 40 x 10 plate (sketch,
extrude), a 6 mm hole through it, a row of three holes (pattern), rounds the top edges
(fillet), takes the fillet back and puts it again (undo / redo), makes the plate 12 mm
thick by editing the extrude in the timeline, and fails once on purpose. Every result is
checked with numbers from inspect_design, query_geometry, check_design, diff_design and the
resource fission180://design, and render must return a PNG image as MCP image content.

    python3 agent_e2e.py [--out DIR] [-- SERVER COMMAND...]

tools/fission180/run_tests.sh runs it with --only headless / base. It writes
agent-e2e-report.json / .md to --out; exit status 0 when every check passed. The GUI
scenario ai_agent_e2e runs the same SCRIPT against the running Fission 180 through the bridge.
Plain Python (the server is the one that needs FreeCAD).
"""

import argparse
import base64
import json
import math
import os
import queue
import re
import struct
import subprocess
import sys
import threading
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
TIMEOUT = 180.0

PLATE = 60.0 * 40.0 * 10.0
HOLE_10 = math.pi * 3.0**2 * 10.0  # one 6 mm hole through 10 mm
TOP4 = {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4}
FILLET_LOSS = (150.0, 175.0)  # r = 2 on the 200 mm of top edges: about 200 * 4 * (1 - pi / 4)


class Mcp:
    """The AI app's side: one request at a time, answers read by a thread."""

    def __init__(self, command, env=None):
        self.proc = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        self.answers = queue.Queue()
        self.next_id = 1
        self.stderr = []
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._read_err, daemon=True).start()

    def _read(self):
        for line in self.proc.stdout:
            try:
                self.answers.put(json.loads(line))
            except ValueError:
                self.answers.put({"unreadable": line.decode("utf-8", "replace")})
        self.answers.put(None)

    def _read_err(self):
        for line in self.proc.stderr:
            self.stderr.append(line.decode("utf-8", "replace").rstrip())
            del self.stderr[:-200]

    def notify(self, method, params=None):
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        self.proc.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
        self.proc.stdin.flush()

    def request(self, method, params=None):
        ident = self.next_id
        self.next_id += 1
        message = {"jsonrpc": "2.0", "id": ident, "method": method}
        if params is not None:
            message["params"] = params
        self.proc.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
        self.proc.stdin.flush()
        end = time.time() + TIMEOUT
        while time.time() < end:
            try:
                answer = self.answers.get(timeout=max(0.1, end - time.time()))
            except queue.Empty:
                break
            if answer is None:
                raise RuntimeError("the MCP server stopped: %s" % "\n".join(self.stderr[-20:]))
            if answer.get("id") == ident:
                return answer
        raise RuntimeError("no answer to %s within %d s" % (method, TIMEOUT))

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(30)
        except Exception:
            self.proc.kill()


# -- what the checks read ------------------------------------------------------------------------
def text_of(result):
    return " ".join(c.get("text", "") for c in result.get("content", []) if c["type"] == "text")


def json_of(result):
    text = text_of(result)
    start = text.find("{")
    return json.loads(text[start:]) if start >= 0 else None


def png_size(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


def png_rgb(data):
    """The pixels of a PNG (8-bit RGB or RGBA, not interlaced, any row filter: what Fission 180's
    renderer and Qt write) as rows of (r, g, b), or None."""
    size = png_size(data)
    if size is None or data[24:25] != b"\x08" or data[25:26] not in (b"\x02", b"\x06"):
        return None
    if data[28:29] != b"\x00":
        return None
    width, height = size
    channels = 3 if data[25:26] == b"\x02" else 4
    pos, idat = 8, b""
    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        if data[pos + 4 : pos + 8] == b"IDAT":
            idat += data[pos + 8 : pos + 8 + length]
        pos += 12 + length
    raw = zlib.decompress(idat)
    stride = width * channels
    rows, prev = [], bytearray(stride)
    for y in range(height):
        kind = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1 : (y + 1) * (stride + 1)])
        for i in range(stride):
            left = line[i - channels] if i >= channels else 0
            up = prev[i]
            corner = prev[i - channels] if i >= channels else 0
            if kind == 1:
                line[i] = (line[i] + left) & 255
            elif kind == 2:
                line[i] = (line[i] + up) & 255
            elif kind == 3:
                line[i] = (line[i] + (left + up) // 2) & 255
            elif kind == 4:
                p = left + up - corner
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - corner)
                near = left if pa <= pb and pa <= pc else up if pb <= pc else corner
                line[i] = (line[i] + near) & 255
        rows.append([tuple(line[x * channels : x * channels + 3]) for x in range(width)])
        prev = line
    return rows


def orange_pixels(rows):
    """How many pixels are the highlight's orange (render_core.HIGHLIGHT, shaded)."""
    return sum(1 for row in rows for r, g, b in row if r > 200 and 90 < g < 180 and b < 80)


def made_id(result):
    match = re.search(r"Its id is '([^']+)'", text_of(result))
    return match.group(1) if match else None


class Agent:
    """Calls tools through a transport (MCP over stdio here, the bridge in the GUI
    scenario) and records every check."""

    def __init__(self, call, read=None):
        self.call_raw = call  # (tool, args) -> MCP CallToolResult dict
        self.read = read  # (uri) -> resources/read result or None
        self.results = []
        self.ids = {}

    def check(self, label, ok, detail=""):
        self.results.append({"check": label, "ok": bool(ok), "detail": str(detail)[:600]})
        return bool(ok)

    def call(self, tool, args=None, expect_error=False):
        result = self.call_raw(tool, args or {})
        bad = bool(result.get("isError")) != bool(expect_error)
        self.check(
            "%s %s" % (tool, "fails as it should" if expect_error else "works"),
            not bad,
            text_of(result)[:400],
        )
        return result

    def body(self):
        data = json_of(self.call("inspect_design"))
        bodies = [b for b in (data or {}).get("bodies", []) if b.get("solid", True)]
        return (bodies[0] if bodies else {}), data

    def volume_is(self, label, expected, rel=1e-6):
        body, data = self.body()
        got = body.get("volume_mm3")
        ok = got is not None and abs(got - expected) <= rel * max(1.0, abs(expected))
        self.check(label, ok, "expected %.6f, got %s" % (expected, got))
        return got, data


def script(agent, out_dir=None):
    """The part, built and checked only through tools (and resources when the transport
    has them). Returns the agent's results."""
    a = agent
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    # 1. nothing open yet (headless) or a fresh design (the app: new_design)
    a.call("new_design", {"name": "AgentPlate"})
    data = json_of(a.call("inspect_design"))
    solids = [b for b in (data or {}).get("bodies", []) if b.get("solid", True)]
    a.check("the new design has no solid", data is not None and not solids, data)
    # 2. the plate
    r = a.call(
        "create_sketch",
        {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "plate"}]},
    )
    a.ids["sketch"] = made_id(r)
    r = a.call("extrude", {"profile": a.ids["sketch"], "distance": 10})
    a.ids["extrude"] = made_id(r)
    _vol, data = a.volume_is("the plate is 60 x 40 x 10 (24000 mm3)", PLATE)
    snapshot = (data or {}).get("snapshot")
    a.check("inspect_design gives a snapshot id", snapshot, data and data.get("snapshot"))
    body, _ = a.body()
    # (what is usual is not said: one valid, closed solid)
    fine = body.get("valid", True) and body.get("solids", 1) == 1 and "volume_mm3" in body
    a.check("one valid solid", fine, body)
    a.check(
        "its bounding box is 60 x 40 x 10",
        (body.get("bbox_mm") or {}).get("size") == [60.0, 40.0, 10.0],
        body.get("bbox_mm"),
    )
    # 3. a hole through it, from a circle sketched on the top face (so it follows the face)
    r = a.call(
        "create_sketch",
        {"face": {"normal": [0, 0, 1], "count": 1}, "geometry": [{"circle": [12, 12, 3]}]},
    )
    a.ids["hole_sketch"] = made_id(r)
    r = a.call("hole", {"sketch": a.ids["hole_sketch"], "diameter": 6, "through_all": True})
    a.ids["hole"] = made_id(r)
    a.volume_is("the hole took pi * 3^2 * 10 away", PLATE - HOLE_10)
    diff = json_of(a.call("diff_design", {"since": "last_change"}))
    added = [s["id"] for s in (diff or {}).get("steps", {}).get("added", [])]
    a.check("diff_design last_change: the hole was added", a.ids["hole"] in added, diff)
    # 4. a row of three holes
    r = a.call(
        "pattern",
        {
            "kind": "rectangular",
            "features": [a.ids["hole"]],
            "direction": "X",
            "count": 3,
            "spacing": 18,
        },
    )
    a.ids["pattern"] = made_id(r)
    a.volume_is("three holes", PLATE - 3 * HOLE_10)
    found = json_of(a.call("query_geometry", {"select": {"type": "cylinder", "radius": 3}}))
    a.check("query_geometry finds three 6 mm holes", found and found["count"] == 3, found)
    xs = sorted(round(e["axis_point_mm"][0], 6) for e in (found or {}).get("elements", []))
    a.check("the holes are at x = 12, 30, 48", xs == [12.0, 30.0, 48.0], xs)
    a.check(
        "every hole has a ref",
        found and all(e.get("ref") for e in found["elements"]),
        found and [e.get("ref") for e in found["elements"]],
    )
    # 5. round the top edges, then undo / redo
    edges = json_of(a.call("query_geometry", {"element": "edges", "select": TOP4}))
    a.check(
        "query_geometry: the 4 top edges are 60, 40, 60, 40 mm",
        edges and sorted(e["length_mm"] for e in edges["elements"]) == [40.0, 40.0, 60.0, 60.0],
        edges,
    )
    before_fillet = PLATE - 3 * HOLE_10
    r = a.call("fillet", {"edges": TOP4, "radius": 2})
    a.ids["fillet"] = made_id(r)
    body, _ = a.body()
    filleted = body.get("volume_mm3") or 0.0
    loss = before_fillet - filleted
    a.check(
        "the fillet took %g to %g mm3 away" % FILLET_LOSS,
        FILLET_LOSS[0] < loss < FILLET_LOSS[1],
        "loss %.6f" % loss,
    )
    cyl = json_of(a.call("query_geometry", {"select": {"type": "cylinder", "radius": 2}}))
    a.check("4 round fillet faces of r 2", cyl and cyl["count"] == 4, cyl and cyl["count"])
    a.call("undo")
    a.volume_is("undo takes the fillet back", before_fillet)
    a.call("redo")
    a.volume_is("redo puts it again", filleted, 1e-9)
    # 6. a timeline edit: the plate 12 mm thick
    a.call("edit_step", {"step": a.ids["extrude"], "set": {"distance": 12}})
    body, data = a.body()
    a.check(
        "the edited plate is 12 mm thick",
        (body.get("bbox_mm") or {}).get("size") == [60.0, 40.0, 12.0],
        body.get("bbox_mm"),
    )
    expected = 60 * 40 * 12 - 3 * math.pi * 9 * 12 - loss  # the holes go through all
    got = body.get("volume_mm3") or 0
    a.check(
        "its volume follows (holes through 12 mm, same fillet)",
        abs(got - expected) < 0.5,
        "expected about %.3f, got %s" % (expected, got),
    )
    failed = [s["id"] for s in (data or {}).get("timeline", []) if s.get("status") == "error"]
    a.check("no step failed after the edit", not failed, failed)
    holes = json_of(a.call("query_geometry", {"select": {"type": "cylinder", "radius": 3}}))
    tops = sorted({e["bbox_mm"][5] for e in (holes or {}).get("elements", [])})
    a.check("the holes still go through: up to z = 12", tops == [12.0], tops)
    top = json_of(a.call("query_geometry", {"select": {"normal": [0, 0, 1], "count": 1}}))
    centre = top and top["elements"][0]["center_mm"][2]
    a.check("the top face is at z = 12", centre == 12.0, centre)
    timeline = json_of(a.call("get_timeline"))
    names = [s["id"] for s in (timeline or {}).get("steps", [])]
    a.check(
        "the timeline has every step in order",
        [n for n in names if n in a.ids.values()]
        == [a.ids[k] for k in ("sketch", "extrude", "hole_sketch", "hole", "pattern", "fillet")],
        names,
    )
    # 6b. a ref from query_geometry drives a change: the plate's front bottom edge
    edge = json_of(
        a.call(
            "query_geometry",
            {
                "element": "edges",
                "select": {
                    "type": "line",
                    "parallel": [1, 0, 0],
                    "at": [{"axis": "y", "value": "min"}, {"axis": "z", "value": "min"}],
                },
            },
        )
    )
    ref = ((edge or {}).get("elements") or [{}])[0].get("ref")
    a.check("query_geometry gives the edge a ref", ref and ref.get("count") == 1, edge)
    r = a.call("chamfer", {"edges": ref, "distance": 2})
    a.ids["chamfer"] = made_id(r)
    body, _ = a.body()
    chamfered = body.get("volume_mm3") or 0
    a.check(
        "the ref chamfered exactly that edge: 2 x 2 / 2 x 60 = 120 mm3 less",
        abs((got - chamfered) - 120.0) < 1e-4,
        "before %s, after %s" % (got, chamfered),
    )
    got = chamfered
    # 7. a mistake: changes nothing and says why
    r = a.call("fillet", {"edges": TOP4, "radius": 50}, expect_error=True)
    a.check(
        "the mistake is told in a sentence: those edges are smooth now",
        "Not done" in text_of(r) and "smooth" in text_of(r),
        text_of(r),
    )
    a.volume_is("the failed fillet changed nothing", got, 1e-9)
    # 8. check everything, with numbers and a picture
    check = json_of(a.call("check_design"))
    a.check("check_design: ok", check and check["ok"], check and check["problems"])
    # what those answers cost the AI (reply.py; before 2026-12-22 about twice as much)
    for tool, most in (
        ("inspect_design", 2200),
        ("get_timeline", 1100),
        ("check_design", 650),
        ("list_tools", 4800),  # (the names of 255 tools; 4500 when there were fewer)
    ):
        size = len(text_of(a.call(tool)))
        a.check("%s answers under %d characters" % (tool, most), size < most, size)
    diff = json_of(a.call("diff_design", {"since": snapshot}))
    added = [s["id"] for s in (diff or {}).get("steps", {}).get("added", [])]
    a.check(
        "diff_design since the first snapshot: hole, pattern, fillet added",
        all(a.ids[k] in added for k in ("hole", "pattern", "fillet")),
        added,
    )
    changed = [s["id"] for s in (diff or {}).get("steps", {}).get("changed", [])]
    a.check("... and the extrude changed", a.ids["extrude"] in changed, diff and diff["steps"])
    pictures = {}
    for args in (
        {},
        {
            "view": "top",
            "width": 400,
            "height": 300,
            "renderer": "software",
            "highlight": {"faces": {"type": "cylinder", "radius": 3}},
        },
        {  # the default renderer (the window's when Fission 180 is open): holes seen from above
            "view": "iso",
            "width": 400,
            "height": 300,
            "highlight": {"faces": {"normal": [0, 0, 1], "count": 1}},
        },
    ):
        r = a.call("render", args)
        images = [c for c in r.get("content", []) if c["type"] == "image"]
        size = None
        if images and images[0].get("mimeType") == "image/png":
            data = base64.b64decode(images[0]["data"])
            size = png_size(data)
            pictures[len(pictures)] = data
            if out_dir:
                name = "agent-render-%s%s.png" % (
                    args.get("view") or "iso",
                    "-highlight" if args.get("highlight") else "",
                )
                with open(os.path.join(out_dir, name), "wb") as handle:
                    handle.write(data)
        want = (args.get("width", 640), args.get("height", 480))
        a.check(
            "render %s returns a %d x %d PNG" % (args or "iso", want[0], want[1]),
            size == want,
            size,
        )
        rows = png_rgb(data) if size == want else None
        count = orange_pixels(rows) if rows else None
        if not args.get("highlight"):
            a.check("a plain render has no orange", count == 0, count)
        elif args.get("view") == "iso":  # the top face, seen from above, is a big orange area
            a.check(
                "the highlighted top face is orange in the picture (%s)" % text_of(r)[:60],
                count is not None and count > 0.1 * want[0] * want[1] and "in orange" in text_of(r),
                "%s orange pixels: %s" % (count, text_of(r)[:200]),
            )
    if out_dir:
        path = os.path.join(out_dir, "agent-plate.FCStd")
        if os.path.exists(path):
            os.remove(path)
        a.call("save_as", {"path": path})
        a.ids["file"] = path
    if a.read is not None:
        result = a.read("fission180://design")
        contents = (result or {}).get("contents") or [{}]
        try:
            design = json.loads(contents[0].get("text", ""))
        except ValueError:
            design = None
        bodies = [b for b in (design or {}).get("bodies", []) if b.get("solid", True)]
        a.check(
            "the resource fission180://design has the same volume",
            bodies and abs(bodies[0]["volume_mm3"] - got) < 1e-6,
            contents[0].get("text", "")[:300],
        )
    return a.results


UP = {"normal": "+z", "at": "top", "count": 1}  # (as AI apps write it: read as meant)


def bracket_steps(radius=5):
    return [
        {"tool": "set_parameter", "args": {"parameters": {"half": "wall / 2", "wall": 6, "long": 80}}},
        {
            "tool": "create_sketch",
            "args": {
                "plane": "Top",
                "geometry": [{"rect": [0, 0, "long", 40]}],
                "name": "Plate outline",
            },
        },
        {"tool": "extrude", "args": {"sketch": "Plate outline", "distance": "wall", "name": "Plate"}},
        {
            "tool": "hole",
            "args": {"face": UP, "at": [40, 20, 6], "diameter": 6, "through": True, "name": "Bolt"},
        },
        {"tool": "fillet", "args": {"edges": {"parallel": "z", "count": 4}, "radius": radius}},
        {"tool": "check_design"},
        {"tool": "render", "args": {"width": 200, "height": 150}},
    ]


def bracket_volume(length=80.0, wall=6.0, radius=5.0):
    corners = (4 - math.pi) * radius**2 if radius else 0.0
    return (length * 40.0 - corners - math.pi * 9.0) * wall


def hinge(agent):
    """A joint with its limits, in one call: they could not be set by an AI at all (2026-12-22)."""
    a = agent
    a.call("new_design", {"name": "Hinge"})
    a.call("set_parameter", {"name": "open", "value": "120 deg"})
    leaf = {"kind": "box", "length": 40, "width": 20, "height": 4}
    pin = {"kind": "cylinder", "diameter": 6, "height": 20, "x": 0, "y": -10}
    for name, args in (("Leaf", leaf), ("Pin", pin)):
        a.call("primitive", dict(args, operation="new_component", name=name))
    round_face = {"type": "cylinder", "count": 1}
    joint = {"type": "revolute", "components": ["Leaf", "Pin"], "limits": [0, 180]}
    joint["position"] = {"component": "Pin", "face": round_face}
    text = text_of(a.call("as_built_joint", joint))
    a.check("a joint is made with its limits", "Limits 0 to 180 degrees" in text, text)
    text = text_of(a.call("drive_joint", {"joint": "Revolute 1", "angle": 200}))
    a.check("... and stops at them", "at angle 180 degrees (was 0)." in text and "slide" not in text, text)
    change = {"step": "Revolute 1", "set": {"limits": {"angle": {"max": "open"}}}}
    text = text_of(a.call("edit_step", change))
    a.check("edit_step changes them", "limits 0 to 120 degrees" in text and "Moved" in text, text)
    a.call("set_parameter", {"name": "open", "value": "90 deg"})
    facts = (json_of(a.call("get_step", {"step": "Revolute 1"})) or {}).get("definition") or {}
    a.check(
        "... and they follow a parameter",
        facts.get("limits") == {"angle": {"min": 0, "max": 90}} and facts.get("angle") == 90,
        facts,
    )
    a.call("undo"), a.call("undo")
    facts = (json_of(a.call("get_step", {"step": "Revolute 1"})) or {}).get("definition") or {}
    a.check(
        "undo gives the limits and the place back",
        facts.get("limits") == {"angle": {"min": 0, "max": 180}} and facts.get("angle") == 180,
        facts,
    )
    # where a moved part stands, in the design's coordinates
    a.call("ground", {"component": "Pin", "ground": True})
    text = text_of(a.call("drive_joint", {"joint": "Revolute 1", "angle": 0}))
    told = text.partition("Leaf: ")[2].partition(";")[0].partition(" from ")[2]
    rows = {b["label"]: b for b in json_of(a.call("inspect_design"))["bodies"]}
    low = ", ".join("%.4g" % (round(v, 6) + 0.0) for v in rows["Leaf"]["bbox_mm"]["min"])
    a.check("the answer has the place in the design", told.startswith("(%s)" % low), (text, low))
    slide = {"step": "Revolute 1", "set": {"limits": {"slide": {"max": 3}}}}
    text = text_of(a.call("edit_step", slide, expect_error=True))
    a.check("limits a joint cannot have are refused", "takes no slide limits" in text, text)


def screwed(agent):
    """A screw in its pilot hole is no clash; one without a hole is (2026-12-22)."""
    a = agent
    a.call("new_design", {"name": "Screwed"})
    steps = [
        {"kind": "box", "length": 40, "width": 40, "height": 20, "name": "Block"},
        {"face": dict(UP), "at": [10, 10, 20], "diameter": 2.5, "depth": 15},
        {"face": dict(UP), "at": [10, 30, 20], "diameter": 2.5, "depth": 15},
        {"standard": "iso4762", "size": "3", "length": 10, "similar": True, "name": "Screw"},
    ]
    steps[3]["edge"] = {"type": "circle", "radius": 1.25, "near": [10, 10, 20], "count": 1}
    tools = ("primitive", "hole", "hole", "insert_hardware")
    calls = [{"tool": t, "args": s} for t, s in zip(tools, steps)]
    a.call("run_steps", {"steps": calls})
    text = text_of(a.call("check_design"))
    data = json_of(a.call("check_design")) or {}
    a.check("a screw in its pilot hole is no clash", data.get("ok") is True, data.get("problems"))
    a.check("... and it is said", "Screw in Block" in str(data.get("notes")), data.get("notes"))
    screws = [b for b in data.get("bodies") or () if "Screw" in b["label"]]
    a.check("both holes have their screw", len(screws) == 2, [b["label"] for b in screws])
    rows = (json_of(a.call("physical_properties")) or {}).get("bodies") or []
    kinds = {b.get("material") for b in rows if "Screw" in b["label"]}
    a.check("a screw's copies are of its material", kinds == {"Steel"}, sorted(map(str, kinds)))
    a.check("... in few words", len(text) < 1300, len(text))
    clash = {"kind": "box", "x": 30, "y": 30, "length": 30, "width": 30, "height": 30}
    a.call("primitive", dict(clash, operation="new_body", name="Clash"))
    data = json_of(a.call("check_design")) or {}
    a.check(
        "a real clash still is one",
        len(data.get("problems") or ()) == 1 and "Clash" in data["problems"][0],
        data.get("problems"),
    )


def picks_and_places(agent):
    """A sketch's curve as a construction pick; a step made anew tells its new id; the tree
    gives a moved component's body where it stands (2026-12-22)."""
    a = agent
    a.call("new_design", {"name": "Picks"})
    line = {"plane": "XZ", "name": "Rail", "geometry": [{"line": [0, 0, 0, 40]}]}
    a.call("create_sketch", line)
    pick = {"preset": "PlaneAlongPath", "refs": [{"sketch": "Rail", "at": [0, 20]}], "fraction": 0.5}
    a.call("construct_plane", dict(pick, name="Halfway"))
    a.call("create_sketch", {"plane": "Halfway", "name": "Disc", "geometry": [{"circle": [0, 0, 5]}]})
    text = text_of(a.call("extrude", {"profile": "Disc", "distance": 2, "name": "Slice"}))
    a.check("a plane half way along a sketched line", "x 2 mm from (-5, -5, " in text, text)
    missing = dict(pick, refs=[{"sketch": "Rial", "at": [0, 20]}])
    text = text_of(a.call("construct_plane", missing, expect_error=True))
    a.check("a sketch that is not there: the nearest is named", "Rail" in text, text)
    a.call("new_component", {"label": "Arm"})
    a.call("primitive", {"kind": "box", "length": 10, "width": 10, "height": 10, "name": "Fist"})
    a.call("move_copy", {"components": ["Arm"], "dx": 100})
    rows = [r for r in _rows(json_of(a.call("get_design")) or {}) if r.get("label") == "Fist"]
    box = (rows or [{}])[0].get("bbox_mm") or [0]
    a.check("the tree gives a moved part where it stands", abs(box[0] - 100) < 0.01, rows)


def _rows(node):
    """Every row of an answer, however deep."""
    if isinstance(node, dict):
        yield node
        node = list(node.values())
    if isinstance(node, list):
        for child in node:
            yield from _rows(child)


def long_run(agent):
    """A run of more steps than FreeCAD's own 20 is one undo without a window too, as with it
    (undo_depth.py; what Undo cannot reach is said: ai_places_check)."""
    a = agent
    a.call("new_design", {"name": "Long"})
    box = {"kind": "box", "length": 5, "width": 5, "height": 5, "operation": "new_body"}
    steps = [{"tool": "primitive", "args": dict(box, x=10 * i, name="B%d" % i)} for i in range(23)]
    text = text_of(a.call("run_steps", {"steps": steps}))
    a.check("a run of 23 steps is within Undo's reach", "does not reach" not in text, text[:300])
    text = text_of(a.call("undo"))
    a.check("... and one undo takes all of it", "(23 steps). No solid body yet" in text, text)


def plastic_part(agent):
    """A body made after the plastic rule was given weighs as that plastic (it was Steel)."""
    a = agent
    a.call("new_design", {"name": "Plastic"})
    a.call("plastic_rule", {"rule": "ABS 2 mm"})
    a.call("primitive", {"kind": "box", "length": 30, "width": 30, "height": 30, "name": "Cube"})
    later = {"kind": "box", "x": 50, "length": 10, "width": 10, "height": 10, "name": "Later"}
    a.call("primitive", dict(later, operation="new_body"))
    rows = (json_of(a.call("physical_properties")) or {}).get("bodies") or [{}]
    rows = [r for r in rows if "Later" in str(r)] or [{}]  # (made after the rule was given)
    a.check("a new part has its rule's plastic", "ABS" in str(rows[0].get("material")), rows)
    top = {"normal": [0, 0, 1], "count": 1}
    a.call("shell", {"faces": top, "thickness": 2, "name": "Hollow"})
    rim = {"on_faces": {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}}
    lip = {"of": "Hollow", "edges": rim, "lip_width": 1, "lip_height": 1.5}
    text = text_of(a.call("lip", lip, expect_error=True))
    a.check("two outlines: the refusal says how to pick one", 'rim: "inner"' in text, text)
    a.call("lip", dict(lip, kind="lip", edges=dict(rim, loop="inner")))
    # a name taken a second time is told at once, not at the first call that uses it
    ring = {"plane": "XY", "geometry": [{"circle": [60, 0, 5]}], "name": "Ring"}
    a.call("create_sketch", ring)
    text = text_of(a.call("create_sketch", ring))
    a.check("a name given twice is told", "is called 'Ring' too" in text, text)


def one_call(agent):
    """A part in one call (run_steps), in the words an AI app uses, and what an AI needs to get
    the next call right: one Undo, a refusal that says which step and what there is (2026-12-22:
    a plain bracket took 24 calls)."""
    a = agent
    a.call("new_design", {"name": "OneCall"})
    r = a.call("run_steps", {"name": "Bracket", "steps": bracket_steps()})
    text = text_of(r)
    a.check("run_steps: every step has its line", "\n5. Fillet1 = " in text, text[:600])
    a.check("... the hole says what it is", "1 hole, 6 mm across, through" in text, text[:600])
    a.check("... the bodies are told once", text.count("Bodies now: ") == 1, text[:600])
    pictures = [c for c in r.get("content", []) if c["type"] == "image"]
    a.check("... and its picture comes with it", len(pictures) == 1, len(pictures))
    a.volume_is("the bracket is right", bracket_volume())
    text = text_of(a.call("undo"))
    a.check("one undo takes the whole call back", "No solid body yet" in text, text)
    left = (json_of(a.call("get_timeline")) or {}).get("steps")
    a.check("... and nothing of it is left", left == [], left)
    a.call("redo")
    a.volume_is("one redo brings it back", bracket_volume())
    # several parameters at once, one Undo
    a.call("set_parameter", {"parameters": {"long": 100, "wall": "half * 2 + 2", "half": 3}})
    a.volume_is("three parameters in one call", bracket_volume(100.0, 8.0))
    a.call("undo")
    a.volume_is("... are one Undo step", bracket_volume())
    # the names given work as ids, whatever their capitals
    a.call("suppress_step", {"step": "bolt"})
    a.volume_is("a step found by the name it was given", bracket_volume() + math.pi * 9.0 * 6.0)
    a.call("suppress_step", {"step": "Bolt", "suppress": False})
    # a step that fails: which one, what stands, one undo
    pin = [
        {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"circle": [130, 0, 5]}]}},
        {
            "tool": "extrude",
            "args": {"profile": "$1", "distance": 10, "operation": "new_body", "name": "Pin"},
        },
        {"tool": "fillet", "args": {"edges": {"near": [130, 0, 10]}, "radius": 50}},
        {"tool": "render"},
    ]
    text = text_of(a.call("run_steps", {"steps": pin}, expect_error=True))
    a.check("the step that failed is named", "Stopped at step 3 of 4 (fillet)" in text, text)
    a.check("... with the value that fits", "Largest radius that fits here" in text, text)
    a.check("... and what to give again", "give only steps 3 to 4 again" in text, text)
    a.check("... the steps before it stand", "Pin: 785.398 mm3" in text, text)
    a.call("undo")
    text = text_of(a.call("run_steps", {"steps": pin, "on_error": "undo"}, expect_error=True))
    a.check("on_error undo leaves nothing", "Everything was taken back" in text, text)
    a.check("... no pin", "Pin" not in text.partition("taken back")[2], text)
    pin[1]["args"]["wibble"] = 1
    text = text_of(a.call("run_steps", {"steps": pin}, expect_error=True))
    a.check("wrong arguments are found before anything runs", "step 2 (extrude)" in text, text)
    a.volume_is("the bracket stands as it was", bracket_volume())
    # nothing is taken for something else without a word: a point off the face, a name twice
    beside = {"face": dict(UP), "at": [220, 20, 6], "diameter": 6, "through_all": True}
    text = text_of(a.call("hole", beside, expect_error=True))
    a.check("a hole beside the part is refused", "is not on the face picked" in text, text)
    twin = {"plane": "XY", "geometry": [{"rect": [200, 0, 240, 40]}], "name": "Plate outline"}
    a.call("create_sketch", twin)
    text = text_of(
        a.call("extrude", {"profile": "Plate outline", "distance": 5}, expect_error=True)
    )
    a.check("a name two sketches have gets both ids", "Sketch1" in text and "Sketch2" in text, text)
    a.call("undo")
    # picking: the openings' edges, the nearest one, and refusals that say what there is
    a.call(
        "fillet",
        {"edges": {"on_faces": dict(UP), "loop": "inner", "count": 1}, "radius": 0.5},
    )
    text = text_of(a.call("undo"))
    r = a.call("chamfer", {"edges": {"near": [0, 20, 6], "type": "line"}, "size": 1})
    a.check("the edge nearest a point", "1 edge" in text_of(r), text_of(r))
    a.call("undo")
    r = a.call("fillet", {"edges": {"type": "circle", "radius": 4}, "radius": 1}, expect_error=True)
    a.check("a count left out is no trap", r.get("isError"), text_of(r))
    edges = {"parallel": [0, 0, 1], "at": {"axis": "x", "value": 41}, "count": 2}
    text = text_of(a.call("fillet", {"edges": edges, "radius": 1}, expect_error=True))
    a.check("the filter that left nothing is named", "centre at x = 41 (theirs:" in text, text)
    text = text_of(a.call("edit_step", {"step": "Bolts", "diameter": 5}, expect_error=True))
    a.check("a wrong name gets the near ones", "Hole1 (Bolt)" in text, text)
    return a.results


def command_line(agent, path, out_dir):
    """The saved part checked and drawn from the command line (fission180-cli check / render)."""
    cli = os.path.join(REPO, "tools", "fission180", "fission180-cli")
    done = subprocess.run([cli, "check", path], capture_output=True, timeout=TIMEOUT)
    out = done.stdout.decode("utf-8", "replace")
    agent.check(
        "fission180-cli check: the saved part is OK",
        done.returncode == 0 and "Design check: OK" in out,
        out[:300] + done.stderr.decode()[-300:],
    )
    png = os.path.join(out_dir, "agent-cli-top.png")
    if os.path.exists(png):
        os.remove(png)
    done = subprocess.run(
        [cli, "render", path, png, "--view", "top", "--size", "300x200"],
        capture_output=True,
        timeout=TIMEOUT,
    )
    size = None
    if os.path.isfile(png):
        with open(png, "rb") as handle:
            size = png_size(handle.read(32))
    agent.check(
        "fission180-cli render writes a 300 x 200 PNG",
        done.returncode == 0 and size == (300, 200),
        (size, done.stderr.decode()[-300:]),
    )
    # review 2026-10-22, F6: the refusal names the command's own option, and a --tool that
    # is not JSON is a bad command line (exit status 2)
    step = os.path.join(out_dir, "agent-cli.step")
    for _ in range(2):  # (the second run finds the file there)
        done = subprocess.run([cli, "convert", path, step], capture_output=True, timeout=TIMEOUT)
    out = done.stdout.decode("utf-8", "replace")
    agent.check(
        "fission180-cli convert over an existing file says to add --force",
        done.returncode == 1 and "add --force" in out and "--allow-overwrite" not in out,
        (done.returncode, out[:300]),
    )
    # an existing design opened and edited by a Fission 180 that has built nothing yet: the
    # steps were half loaded then, and stayed so (2026-12-22)
    edit = 'edit_step {"step": "Extrude1", "set": {"distance": 7}}'
    done = subprocess.run(
        [cli, "run", path, "--tool", edit, "--tool", "get_timeline"],
        capture_output=True,
        timeout=TIMEOUT,
    )
    out = done.stdout.decode("utf-8", "replace")
    agent.check(
        "an edit is the first thing done to an opened design",
        done.returncode == 0 and "Edit" in out,
        (done.returncode, out[:300], done.stderr.decode()[-300:]),
    )
    done = subprocess.run(
        [cli, "run", "--tool", "extrude {bad json"], capture_output=True, timeout=TIMEOUT
    )
    agent.check(
        "fission180-cli run with a --tool that is not JSON exits 2",
        done.returncode == 2 and b"not JSON" in done.stderr,
        (done.returncode, done.stderr.decode()[-300:]),
    )


# -- the headless run ----------------------------------------------------------------------------
def default_command():
    return [os.path.join(REPO, "tools", "fission180", "fission180-cli"), "mcp", "--headless"]


def run_over_mcp(command, out_dir=None):
    client = Mcp(command)
    results = []
    agent = None
    try:
        init = client.request(
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "claude-code-agent-test", "version": "1"},
            },
        )
        caps = init.get("result", {}).get("capabilities", {})
        client.notify("notifications/initialized")
        tools = client.request("tools/list")["result"]["tools"]
        names = {t["name"] for t in tools}

        def call(tool, args):
            answer = client.request("tools/call", {"name": tool, "arguments": args})
            if "error" in answer:
                return {
                    "content": [{"type": "text", "text": answer["error"]["message"]}],
                    "isError": True,
                }
            return answer["result"]

        def read(uri):
            return client.request("resources/read", {"uri": uri}).get("result")

        agent = Agent(call, read)
        agent.check(
            "initialize offers tools, resources and prompts",
            {"tools", "resources", "prompts"} <= set(caps),
            caps,
        )
        agent.check(
            "tools/list has the checking tools",
            {"inspect_design", "query_geometry", "check_design", "render", "diff_design"} <= names,
            sorted(names)[:10],
        )
        prompt = client.request(
            "prompts/get", {"name": "model_part", "arguments": {"description": "a plate"}}
        )
        agent.check("prompts/get model_part", "result" in prompt, prompt)
        listed = client.request("resources/list")["result"]["resources"]
        agent.check(
            "resources/list has the design",
            any(r["uri"] == "fission180://design" for r in listed),
            listed[:3],
        )
        docs = read("fission180://docs/tools.md")
        agent.check(
            "the tool reference is a resource",
            docs and "inspect_design" in docs["contents"][0]["text"],
            str(docs)[:200],
        )
        script(agent, out_dir)
        one_call(agent)
        hinge(agent)
        screwed(agent)
        picks_and_places(agent)
        plastic_part(agent)
        long_run(agent)
        if agent.ids.get("file"):
            client.close()
            command_line(agent, agent.ids["file"], out_dir)
        results = agent.results
    except Exception as exc:
        results = (agent.results if agent else []) + [
            {
                "check": "the run",
                "ok": False,
                "detail": "%s; server said: %s" % (exc, " | ".join(client.stderr[-10:])),
            }
        ]
    finally:
        client.close()
    return results


def write_report(results, out_dir, name="agent-e2e"):
    report = {"passed": bool(results) and all(r["ok"] for r in results), "results": results}
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, name + "-report.json"), "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
        with open(os.path.join(out_dir, name + "-report.md"), "w", encoding="utf-8") as handle:
            handle.write("# AI agent end-to-end test\n\n| Check | Result |\n|---|---|\n")
            for r in results:
                handle.write(
                    "| %s | %s |\n"
                    % (r["check"], "pass" if r["ok"] else "FAIL: " + r["detail"].replace("|", "/"))
                )
    return report


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    command = None
    if "--" in argv:
        command = argv[argv.index("--") + 1 :]
        argv = argv[: argv.index("--")]
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", default=None)
    options = parser.parse_args(argv)
    results = run_over_mcp(command or default_command(), options.out)
    report = write_report(results, options.out)
    for r in results:
        print(
            "[Fission 180] agent %s %s %s"
            % ("PASS" if r["ok"] else "FAIL", r["check"], "" if r["ok"] else r["detail"])
        )
    print(
        "[Fission 180] agent summary: %d checks, %d failed"
        % (len(results), len([r for r in results if not r["ok"]]))
    )
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
