# SPDX-License-Identifier: LGPL-2.1-or-later
"""Turns the Meta Quest Touch Plus controller models (tools/fission180/vr_controller_model/, MIT,
see SOURCE.md there) into the data VR's drawn controllers read (fission180/vr_controller_core.py):

    src/Mod/Fission180/fission180/vr_assets/controller_left.json / controller_right.json
    src/Mod/Fission180/fission180/vr_assets/controller_left.png  / controller_right.png
    src/Mod/Fission180/fission180/vr_assets/controller-model-LICENSE.md

    python3 tools/fission180/import_vr_controller.py      (needs numpy and Pillow)

What it does, per controller:
- the parts as they are in the model, in the OpenXR grip space of the hand (the models are drawn
  in WebXR's grip space, which is OpenXR's: metres, +X right, +Y back, -Z up the handle): the
  body, the trigger, the grip button, the thumbstick, the two face buttons and, on the left, the
  menu button (the body's cap printed with the menu sign). Each keeps its texture coordinates.
  (The thumb rest is no part of its own: on the real one it is a plain bit of the face, and
  cut out of the body it lit up as a ragged patch);
- how each part moves, read from the model's own animation points (WebXR's "..._min" / "..._max"
  nodes): the trigger and the grip button turn, the face buttons go in, the stick tilts 20 degrees
  and goes in when clicked;
- which tone each part is (the texture's light plastic or dark face), so a pressed part can glow
  in its own tone;
- the outlines Neon Lights draws: the rims of the holes the face plate, the buttons, the stick,
  the trigger and the grip button sit in;
- the texture, 1024 x 1024, as a PNG with a colour table (VR recolours the table for each look):
  on the right controller the Meta logo printed on the system button is replaced by the Fission
  180 logo (the licence does not cover Meta's trademarks).

Everything printed starts with "[Fission 180] import_vr_controller".
"""

import base64
import json
import math
import os
import re
import shutil
import struct
import sys
import zlib

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
SOURCE = os.path.join(HERE, "vr_controller_model")
OUT = os.path.join(REPO, "src", "Mod", "Fission180", "fission180", "vr_assets")
LOGO = os.path.join(REPO, "src", "Mod", "Fission180", "fission180", "icons", "fission180.svg")
FORMAT = 2
TEXTURE_SIZE = 1024
STICK_TILT_DEG = 20.0  # (the model's thumbstick axis nodes: 2 asin(0.1736))
# The cap printed with the menu sign (left) / the Meta logo (right): its texture coordinates.
CAP_UV = ((0.29, 0.88), (0.39, 0.98))
LINE_LIFT = 0.0004  # metres: Neon Lights' outlines just off the surface (else its faces hide them)
NAMES = {
    "left": {"x_button": "primary", "y_button": "secondary"},
    "right": {"a_button": "primary", "b_button": "secondary"},
}
LABELS = {"left": ("X", "Y"), "right": ("A", "B")}


def say(text):
    print("[Fission 180] import_vr_controller: %s" % text, flush=True)


# -- reading a .glb -------------------------------------------------------------------------------
_COMPONENT = {5126: np.float32, 5123: np.uint16, 5125: np.uint32, 5121: np.uint8}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def read_glb(path):
    data = open(path, "rb").read()
    _magic, _version, length = struct.unpack_from("<III", data, 0)
    offset, gltf, binary = 12, None, None
    while offset < length:
        size, kind = struct.unpack_from("<II", data, offset)
        chunk = data[offset + 8: offset + 8 + size]
        if kind == 0x4E4F534A:
            gltf = json.loads(chunk)
        elif kind == 0x004E4942:
            binary = chunk
        offset += 8 + size
    return gltf, binary


def accessor(gltf, binary, index):
    a = gltf["accessors"][index]
    view = gltf["bufferViews"][a["bufferView"]]
    dtype = np.dtype(_COMPONENT[a["componentType"]])
    width = _WIDTH[a["type"]]
    start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = view.get("byteStride", 0)
    if stride and stride != dtype.itemsize * width:
        rows = [np.frombuffer(binary, dtype, width, start + k * stride) for k in range(a["count"])]
        return np.array(rows)
    values = np.frombuffer(binary, dtype, a["count"] * width, start)
    return values.reshape(a["count"], width) if width > 1 else values


def quat_matrix(q):
    x, y, z, w = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


def local_matrix(node):
    if "matrix" in node:
        return np.array(node["matrix"], dtype=float).reshape(4, 4).T
    m = np.eye(4)
    if "scale" in node:
        m = np.diag(list(node["scale"]) + [1.0])
    if "rotation" in node:
        r = np.eye(4)
        r[:3, :3] = quat_matrix(node["rotation"])
        m = r @ m
    if "translation" in node:
        t = np.eye(4)
        t[:3, 3] = node["translation"]
        m = t @ m
    return m


def world_nodes(gltf):
    """{name: (world matrix at rest, node)} for every node."""
    out = {}

    def walk(index, parent):
        node = gltf["nodes"][index]
        world = parent @ local_matrix(node)
        out[node.get("name", "#%d" % index)] = (world, node)
        for child in node.get("children", []):
            walk(child, world)

    for root in gltf["scenes"][gltf.get("scene", 0)]["nodes"]:
        walk(root, np.eye(4))
    return out


def mesh_of(gltf, binary, world, node):
    """(vertices (n, 3) in grip space, normals (n, 3), uvs (n, 2), triangles (m, 3))."""
    prim = gltf["meshes"][node["mesh"]]["primitives"][0]
    p = accessor(gltf, binary, prim["attributes"]["POSITION"]).astype(float)
    n = accessor(gltf, binary, prim["attributes"]["NORMAL"]).astype(float)
    uv = accessor(gltf, binary, prim["attributes"]["TEXCOORD_0"]).astype(float)
    tris = accessor(gltf, binary, prim["indices"]).astype(np.int64).reshape(-1, 3)
    rot = world[:3, :3]
    p = (rot @ p.T).T + world[:3, 3]
    normal_matrix = np.linalg.inv(rot).T
    n = (normal_matrix @ n.T).T
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    return p, n, uv, tris


def texture_of(gltf, binary):
    image = gltf["images"][gltf["textures"][0]["source"]]
    view = gltf["bufferViews"][image["bufferView"]]
    start = view.get("byteOffset", 0)
    import io

    return Image.open(io.BytesIO(binary[start: start + view["byteLength"]])).convert("RGB")


# -- the parts --------------------------------------------------------------------------------------
class Mesh:
    def __init__(self, vertices, normals, uvs, triangles):
        self.vertices, self.normals, self.uvs, self.triangles = vertices, normals, uvs, triangles

    def subset(self, faces):
        """A Mesh of only these faces (its vertices renumbered)."""
        tris = self.triangles[faces]
        used, inverse = np.unique(tris.reshape(-1), return_inverse=True)
        return Mesh(self.vertices[used], self.normals[used], self.uvs[used], inverse.reshape(-1, 3))


def connected_groups(triangles, faces):
    """The faces (a subset) in groups joined by shared vertices, the biggest first."""
    parent = {int(f): int(f) for f in faces}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    by_vertex = {}
    for f in faces:
        for v in triangles[f]:
            by_vertex.setdefault(int(v), []).append(int(f))
    for group in by_vertex.values():
        for f in group[1:]:
            a, b = find(group[0]), find(f)
            if a != b:
                parent[a] = b
    groups = {}
    for f in faces:
        groups.setdefault(find(int(f)), []).append(int(f))
    return sorted(groups.values(), key=len, reverse=True)


def tones_of(texture):
    """The texture's light plastic, dark face and label colours (the most common of each)."""
    colours = sorted(texture.getcolors(1 << 24), reverse=True)
    greys = [c for _n, c in colours if max(c) - min(c) <= 2]
    light = next(c for c in greys if sum(c) / 3.0 > 128)
    dark = next(c for c in greys if sum(c) / 3.0 < 128)
    label = next(c for _n, c in colours if max(c) - min(c) > 8 and 100 < sum(c) / 3.0 < 220)
    return {"light": list(light), "dark": list(dark), "label": list(label)}


def face_tones(texture, mesh):
    """Each face: True where the texture is the light plastic (at its middle); the printed
    letters (their blue-grey) belong to the dark face they are printed on."""
    rgb = np.asarray(texture).astype(float)
    bright = rgb.mean(axis=2) > 128.0
    plain = (rgb.max(axis=2) - rgb.min(axis=2)) < 4.0
    light = bright & plain
    h, w = light.shape
    middle = mesh.uvs[mesh.triangles].mean(axis=1)
    x = np.clip((middle[:, 0] * w).astype(int), 0, w - 1)
    y = np.clip((middle[:, 1] * h).astype(int), 0, h - 1)
    return light[y, x]


def axis_angle(q):
    """(unit axis, angle in radians) of a quaternion (x, y, z, w), the angle 0..pi."""
    q = np.array(q, dtype=float)
    if q[3] < 0:
        q = -q
    s = np.linalg.norm(q[:3])
    angle = 2.0 * math.atan2(s, q[3])
    axis = q[:3] / s if s > 1e-12 else np.array([1.0, 0.0, 0.0])
    return axis, angle


def quat_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def quat_inverse(q):
    x, y, z, w = q
    return (-x, -y, -z, w)


def turn_of(nodes, prefix):
    """A part turning about its point: (pivot, axis, angle) from <prefix>_pressed_min / _max."""
    lo = nodes[prefix + "_pressed_min"][1]
    hi = nodes[prefix + "_pressed_max"][1]
    rel = quat_mul(hi.get("rotation", (0, 0, 0, 1)), quat_inverse(lo.get("rotation", (0, 0, 0, 1))))
    axis, angle = axis_angle(rel)
    return list(lo.get("translation", (0, 0, 0))), axis, angle


def slide_of(nodes, prefix):
    lo = np.array(nodes[prefix + "_pressed_min"][1].get("translation", (0, 0, 0)), dtype=float)
    hi = np.array(nodes[prefix + "_pressed_max"][1].get("translation", (0, 0, 0)), dtype=float)
    move = hi - lo
    travel = float(np.linalg.norm(move))
    return move / travel, travel


def stick_of(nodes, mesh):
    """The stick's pivot, its own axes in grip space (x: where its top goes for stick x = +1, y:
    for stick y = +1 (forward, OpenXR's sign; WebXR's y axis is the other way round), z: out of
    the face along the shaft), the tilt angle and how far a click pushes it in."""
    world, node = nodes["xr_standard_thumbstick_pressed_value"]
    pivot = world[:3, 3]
    rot = world[:3, :3]
    # the shaft: the stick's farthest point from the pivot, seen from the pivot
    far = mesh.vertices[np.argmax(np.linalg.norm(mesh.vertices - pivot, axis=1))]
    shaft = rot.T @ (far - pivot)  # (in the pivot node's own frame)
    local_z = np.zeros(3)
    local_z[int(np.argmax(np.abs(shaft)))] = math.copysign(1.0, shaft[int(np.argmax(np.abs(shaft)))])

    def tip_after(name):
        turn = quat_matrix(nodes[name][1].get("rotation", (0, 0, 0, 1)))
        return rot @ (turn @ local_z)

    z = rot @ local_z
    x = tip_after("xr_standard_thumbstick_xaxis_pressed_max") - z
    y = tip_after("xr_standard_thumbstick_yaxis_pressed_min") - z  # (WebXR y = -1: pushed forward)
    x -= z * np.dot(x, z)
    y -= z * np.dot(y, z)
    x /= np.linalg.norm(x)
    y /= np.linalg.norm(y)
    lo = np.array(nodes["xr_standard_thumbstick_pressed_min"][1]["translation"], dtype=float)
    hi = np.array(nodes["xr_standard_thumbstick_pressed_max"][1]["translation"], dtype=float)
    travel = float(np.linalg.norm(hi - lo))
    pushed = (hi - lo) / travel
    if np.dot(pushed, z) > -0.8:
        raise SystemExit("the stick's click does not push it in along its shaft: %s vs %s" % (pushed, z))
    return pivot, x, y, z, math.radians(STICK_TILT_DEG), travel


# -- the outlines ---------------------------------------------------------------------------------
def chains(edges):
    """Edges (pairs of welded vertex keys) joined into polylines."""
    neighbours = {}
    for a, b in edges:
        neighbours.setdefault(a, []).append(b)
        neighbours.setdefault(b, []).append(a)
    left = set(map(frozenset, edges))
    out = []
    while left:
        edge = next(iter(left))
        a, b = tuple(edge)
        left.discard(edge)
        line = [a, b]
        for forward in (True, False):
            while True:
                end = line[-1] if forward else line[0]
                nxt = None
                for n in neighbours.get(end, []):
                    if frozenset((end, n)) in left:
                        nxt = n
                        break
                if nxt is None:
                    break
                left.discard(frozenset((end, nxt)))
                if forward:
                    line.append(nxt)
                else:
                    line.insert(0, nxt)
        out.append(line)
    return out


def outlines(body):
    """Neon Lights' lines on the body: the rims of its holes (round the face plate, the buttons,
    the stick, the trigger and the grip button), lifted LINE_LIFT off the surface along it (a
    line on the surface is hidden by the faces beside it)."""
    keys = [tuple(np.round(v, 6)) for v in body.vertices]
    normal_sum = {}
    for i, k in enumerate(keys):
        normal_sum[k] = normal_sum.get(k, 0.0) + body.normals[i]
    point = {}
    for i, k in enumerate(keys):
        n = normal_sum[k]
        size = np.linalg.norm(n)
        point[k] = body.vertices[i] + (n / size * LINE_LIFT if size > 1e-9 else 0.0)
    count = {}
    for tri in body.triangles:
        for i in range(3):
            edge = frozenset((keys[tri[i]], keys[tri[(i + 1) % 3]]))
            if len(edge) == 2:
                count[edge] = count.get(edge, 0) + 1
    rims = [tuple(edge) for edge, n in count.items() if n == 1]
    return {"rims": [[point[k] for k in line] for line in chains(rims) if len(line) > 2]}


# -- the texture ----------------------------------------------------------------------------------
def logo_shapes():
    """The Fission 180 logo's shapes (the two halves and the spark), in the SVG's 64 x 64 units."""
    svg = open(LOGO, encoding="utf-8").read()
    shapes = []
    for match in re.finditer(r'<polygon points="([^"]+)" fill="([^"]+)"', svg):
        pts = [tuple(float(v) for v in p.split(",")) for p in match.group(1).split()]
        shapes.append(pts)
    if len(shapes) < 3:
        raise SystemExit("the logo's shapes were not found in %s" % LOGO)
    return shapes


def replace_logo(texture, tones):
    """The Meta logo on the right controller's system button -> the Fission 180 logo, in the
    label colour, as big as the logo it replaces, upright like the A and B beside it."""
    w, h = texture.size
    (u0, v0), (u1, v1) = CAP_UV
    box = (int(u0 * w), int(v0 * h), int(u1 * w), int(v1 * h))
    region = np.asarray(texture.crop(box)).astype(int)
    dark = np.array(tones["dark"])
    light = np.array(tones["light"])
    # the printing: the label's blue-grey (the plastic and the face are plain greys), with its
    # smoothed edges (the label colour mixed with the dark face keeps some of its tint)
    tint = region.max(axis=2) - region.min(axis=2)
    ink = (tint >= 4) & (np.abs(region - light).sum(axis=2) > 24)
    ys, xs = np.nonzero(ink)
    if len(xs) < 50:
        raise SystemExit("the Meta logo was not found on the right controller's texture")
    cx, cy = box[0] + xs.mean(), box[1] + ys.mean()
    size = max(xs.max() - xs.min(), ys.max() - ys.min()) + 1
    # erase it: every printed pixel of the cap back to the dark face
    pixels = np.asarray(texture).copy()
    sub = pixels[box[1]:box[3], box[0]:box[2]]
    sub[ink] = dark
    # the printed pixels' antialiased edges next to them, too
    grown = ink.copy()
    grown[1:, :] |= ink[:-1, :]
    grown[:-1, :] |= ink[1:, :]
    grown[:, 1:] |= ink[:, :-1]
    grown[:, :-1] |= ink[:, 1:]
    not_light = np.abs(sub - light).sum(axis=2) > 24
    sub[grown & not_light] = dark
    out = Image.fromarray(pixels)
    # draw the logo four times bigger, then shrink it onto the cap (smooth edges)
    scale = 4
    side = int(size * 1.15) * scale
    mask = Image.new("L", (side, side), 0)
    draw = ImageDraw.Draw(mask)
    shapes = logo_shapes()
    xs_all = [p[0] for s in shapes for p in s]
    ys_all = [p[1] for s in shapes for p in s]
    lo_x, hi_x, lo_y, hi_y = min(xs_all), max(xs_all), min(ys_all), max(ys_all)
    unit = (side - 2 * scale) / max(hi_x - lo_x, hi_y - lo_y)
    off_x = (side - (hi_x - lo_x) * unit) / 2.0
    off_y = (side - (hi_y - lo_y) * unit) / 2.0
    for shape in shapes:
        draw.polygon([(off_x + (x - lo_x) * unit, off_y + (y - lo_y) * unit) for x, y in shape], fill=255)
    mask = mask.resize((side // scale, side // scale), Image.LANCZOS)
    ink_layer = Image.new("RGB", mask.size, tuple(tones["label"]))
    out.paste(ink_layer, (int(round(cx - mask.size[0] / 2.0)), int(round(cy - mask.size[1] / 2.0))), mask)
    return out, (cx / w, cy / h, size)


def save_texture(texture, path):
    small = texture.resize((TEXTURE_SIZE, TEXTURE_SIZE), Image.LANCZOS)
    table = small.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    table.info.clear()  # (the model's PNG had a transparency and a colour profile: not wanted)
    table.save(path, optimize=True)
    return small


# -- writing --------------------------------------------------------------------------------------
def _pack(fmt, values):
    raw = struct.pack("<%d%s" % (len(values), fmt), *values)
    return base64.b64encode(zlib.compress(raw, 9)).decode("ascii")


def _r(v, digits=7):
    return [round(float(c), digits) for c in v]


def part_record(name, mesh, tone, motion):
    big = len(mesh.vertices) > 65535
    rec = {
        "name": name,
        "vertex_count": int(len(mesh.vertices)),
        "triangle_count": int(len(mesh.triangles)),
        "vertices": _pack("f", [float(c) for c in mesh.vertices.reshape(-1)]),
        "normals": _pack("h", [max(-32767, min(32767, int(round(c * 32767.0)))) for c in mesh.normals.reshape(-1)]),
        "uvs": _pack("f", [float(c) for c in mesh.uvs.reshape(-1)]),
        "triangles": _pack("I" if big else "H", [int(i) for i in mesh.triangles.reshape(-1)]),
        "index_type": "uint32" if big else "uint16",
        "tone": tone,
    }
    rec.update(motion)
    return rec


def build(side):
    gltf, binary = read_glb(os.path.join(SOURCE, side + ".glb"))
    nodes = world_nodes(gltf)
    texture = texture_of(gltf, binary)
    tones = tones_of(texture)
    meshes = {}
    for name, (world, node) in nodes.items():
        if node.get("mesh") is not None:
            meshes[name] = Mesh(*mesh_of(gltf, binary, world, node))
    body = meshes["controller_mesh"]
    # the cap printed with the menu sign (left) / the logo (right): the biggest joined piece
    middle_uv = body.uvs[body.triangles].mean(axis=1)
    (u0, v0), (u1, v1) = CAP_UV
    in_cap = np.nonzero((middle_uv[:, 0] > u0) & (middle_uv[:, 0] < u1) & (middle_uv[:, 1] > v0)
                        & (middle_uv[:, 1] < v1))[0]
    cap = connected_groups(body.triangles, in_cap)[0]
    taken = set(cap) if side == "left" else set()
    keep = np.array([f for f in range(len(body.triangles)) if f not in taken])
    parts = []

    def tone_of(mesh):
        return "light" if face_tones(texture, mesh).mean() > 0.5 else "dark"

    parts.append(part_record("body", body.subset(keep), "two", {"motion": "fixed"}))
    pivot, axis, angle = turn_of(nodes, "xr_standard_trigger")
    parts.append(part_record("trigger", meshes["trigger"], tone_of(meshes["trigger"]), {
        "motion": "turn", "input": "trigger", "touch": "trigger", "pivot": _r(pivot), "axis": _r(axis),
        "angle": round(angle, 6)}))
    pivot, axis, angle = turn_of(nodes, "xr_standard_squeeze")
    parts.append(part_record("grip", meshes["squeeze"], tone_of(meshes["squeeze"]), {
        "motion": "turn", "input": "squeeze", "pivot": _r(pivot), "axis": _r(axis), "angle": round(angle, 6)}))
    stick = meshes["thumbstick"]
    pivot, x, y, z, tilt, travel = stick_of(nodes, stick)
    parts.append(part_record("stick", stick, tone_of(stick), {
        "motion": "tilt", "input": "stick", "touch": "stick", "pivot": _r(pivot), "x": _r(x), "y": _r(y),
        "z": _r(z), "angle": round(tilt, 6), "travel": round(travel, 7)}))
    for model_name, name in NAMES[side].items():
        direction, travel = slide_of(nodes, model_name)
        label = LABELS[side][0 if name == "primary" else 1]
        rec = part_record(name, meshes[model_name], tone_of(meshes[model_name]), {
            "motion": "slide", "input": name, "touch": name, "direction": _r(direction),
            "travel": round(travel, 7)})
        rec["label"] = label
        parts.append(rec)
    if side == "left":
        parts.append(part_record("menu", body.subset(np.array(cap)), "dark", {"motion": "fixed", "input": "menu"}))
    lines = outlines(body)  # (the whole body: the menu cap keeps its ring)
    logo = None
    if side == "right":
        texture, logo = replace_logo(texture, tones)
    texture_name = "controller_%s.png" % side
    save_texture(texture, os.path.join(OUT, texture_name))
    total = sum(p["triangle_count"] for p in parts)
    data = {
        "format": FORMAT,
        "side": side,
        "what": "The Meta Quest Touch Plus controller (WebXR Input Profiles, MIT: "
                "controller-model-LICENSE.md), made by tools/fission180/import_vr_controller.py",
        "space": "OpenXR grip space of the %s hand, metres: +X right, +Y back, -Z up the handle" % side,
        "triangle_count": total,
        "texture": texture_name,
        "tones": tones,
        "parts": parts,
        "lines": [{"name": name, "polylines": [_pack("f", [float(c) for p in line for c in p]) for line in polys]}
                  for name, polys in lines.items()],
    }
    path = os.path.join(OUT, "controller_%s.json" % side)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=1)
        handle.write("\n")
    say("%s: %d triangles (%s); lines: %s; tones %s%s -> %s" % (
        side, total, ", ".join("%s %d %s" % (p["name"], p["triangle_count"], p["tone"]) for p in parts),
        ", ".join("%s %d" % (n, len(p)) for n, p in lines.items()), tones,
        "; logo at uv (%.3f, %.3f), %d px" % logo if logo else "", path))
    return data


def main():
    os.makedirs(OUT, exist_ok=True)
    for side in ("left", "right"):
        build(side)
    shutil.copyfile(os.path.join(SOURCE, "LICENSE.md"), os.path.join(OUT, "controller-model-LICENSE.md"))
    say("done")


if __name__ == "__main__":
    sys.exit(main())
