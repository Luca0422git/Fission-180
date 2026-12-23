# SPDX-License-Identifier: LGPL-2.1-or-later
"""The obvious spellings of a tool's arguments, read as they are meant (2026-12-22).

An AI that builds a part knows what it wants and often writes it a little differently from
the schema: extrude {"sketch": ...} for profile, "Top" for XY, "NewBody" for new_body, one
selector where a list of them stands, {"z": "max"} for {"axis": "z", "value": "max"}, a whole
argument sent as JSON text. Each of those was refused, in words that named the right one, and
cost the agent a call. Now what has ONE meaning is read; what could mean two things is still
refused, and the refusal says what the tool takes.

    read(tool, args)   -> (args, notes)      notes: the argument names read as another
    check(tool, args)  -> (args, problems)   read, then the catalogue's validate()

A value the schema already takes is never touched, so an argument that is right means what it
always meant. Pure Python (the MCP server an AI app starts carries it)."""

import json
import re

from . import kit, registry

# -- names --------------------------------------------------------------------------------------
# an argument name no tool has, or not this tool -> the ones it can mean, best first (taken only
# when the tool has that argument and the call does not give it)
MEANS = {
    "sketch": ("profile", "path"),
    "sketch_id": ("sketch", "profile"),
    "sketches": ("profiles", "more_profiles", "profile"),
    "profile": ("sketch",),
    "profile_id": ("profile", "sketch"),
    "base_sketch": ("profile",),
    "id": ("target", "step", "sketch", "body", "joint", "component", "study", "drawing"),
    "ids": ("steps", "features", "bodies", "targets"),
    "step_id": ("step", "target", "of"),
    "feature": ("features", "step", "target", "steps"),
    "features": ("steps",),
    "steps": ("features",),
    "body": ("of", "target", "body_id", "bodies", "component"),
    "body_id": ("body", "of", "target"),
    "component": ("target", "body"),
    "tool_body": ("tools",),
    "tool_bodies": ("tools",),
    "target_body": ("target",),
    "new_name": ("name", "label"),
    "label": ("name",),
    "title": ("name", "label"),
    "name": ("label", "target", "constraint"),
    "dimension": ("constraint",),
    "expression": ("value",),
    "formula": ("expression", "value"),
    "amount": ("distance", "value", "thickness"),
    "depth": ("distance",),
    "height": ("distance", "length"),
    "length": ("distance", "height"),
    "size": ("distance", "radius", "diameter", "sheet"),
    "offset": ("distance",),
    "wall": ("thickness",),
    "wall_thickness": ("thickness",),
    "fillet_radius": ("radius",),
    "chamfer_distance": ("distance",),
    "r": ("radius",),
    "d": ("diameter",),
    "dia": ("diameter",),
    "hole_diameter": ("diameter",),
    "through": ("through_all",),
    "thru": ("through_all",),
    "through_hole": ("through_all",),
    "reverse": ("flip",),
    "reversed": ("flip",),
    "flipped": ("flip",),
    "draft_angle": ("taper",),
    "taper_angle": ("taper",),
    "twist_angle": ("twist",),
    "position": ("at", "point"),
    "location": ("at", "point"),
    "center": ("at",),
    "point": ("at",),
    "points": ("at",),
    "at": ("point", "points"),
    "count": ("quantity",),
    "instances": ("quantity", "count"),
    "number": ("quantity", "count"),
    "copies": ("quantity", "count"),
    "quantity": ("count",),
    "count2": ("quantity2",),
    "spacing": ("distance",),
    "spacing2": ("distance2",),
    "total_angle": ("angle",),
    "edge": ("edges",),
    "face": ("faces",),
    "selector": ("select", "edges", "faces"),
    "selection": ("select",),
    "query": ("goal", "select", "topic"),
    "topic": ("query",),
    "type": ("kind", "preset", "element", "format"),
    "kind": ("type", "preset", "element"),
    "element_type": ("element",),
    "shape": ("kind",),
    "mode": ("type", "kind"),
    "operation": ("kind",),
    "plane": ("on",),
    "sketch_plane": ("plane",),
    "on_plane": ("on", "plane"),
    "shapes": ("geometry",),
    "entities": ("geometry", "curves", "items"),
    "elements": ("geometry", "items"),
    "file": ("path",),
    "filename": ("path",),
    "file_path": ("path",),
    "filepath": ("path",),
    "component1": ("first",),
    "component2": ("second",),
    "a": ("first",),
    "b": ("second",),
    "options": ("set",),
    "changes": ("set",),
    "values": ("set",),
    "properties": ("set",),
    "text": ("request",),
    "goal": ("request",),
    "uri": ("path",),
    "url": ("path",),
    "document": ("path",),
}
# where one of MEANS' readings is wrong for a tool: (tool, argument) -> never read
NOT_FOR = {
    ("extrude", "offset"),  # (its start's offset, or how far it goes?)
}
# a spacing is a distance between two copies, not the whole span
SPACED = {"spacing": ("distance", "distribution"), "spacing2": ("distance2", "distribution")}

# -- words an enum can be given as (its own values always win) -----------------------------------
WORDS = {
    "newbody": "new_body",
    "new": "new_body",
    "create": "new_body",
    "newcomponent": "new_component",
    "add": "join",
    "union": "join",
    "fuse": "join",
    "merge": "join",
    "unite": "join",
    "subtract": "cut",
    "subtraction": "cut",
    "difference": "cut",
    "remove": "cut",
    "intersection": "intersect",
    "common": "intersect",
    "top": "XY",
    "bottom": "XY",
    "front": "XZ",
    "right": "YZ",
    "yx": "XY",
    "zx": "XZ",
    "zy": "YZ",
    "one": "one_side",
    "oneside": "one_side",
    "single": "one_side",
    "both": "symmetric",
    "bothsides": "symmetric",
    "symmetrical": "symmetric",
    "twosides": "two_sides",
    "twosided": "two_sides",
    "isometric": "iso",
    "home": "iso",
    "3d": "iso",
    "stp": "step",
    "igs": "iges",
    "face": "faces",
    "edge": "edges",
    "vertex": "vertices",
    "corner": "vertices",
    "box": "box",
    "cube": "box",
    "hinge": "revolute",
    "fixed": "rigid",
    "sliding": "slider",
    "prismatic": "slider",
    "offset": "OffsetPlane",
    "atangle": "PlaneAtAngle",
    "angle": "PlaneAtAngle",
    "tangent": "TangentPlane",
    "mid": "Midplane",
    "threepoints": "PlaneThreePoints",
    "alongpath": "PlaneAlongPath",
    "clearancehole": "clearance",
    "threaded": "tapped",
    "through": "all",
    "throughall": "all",
    "blind": "distance",
    "cbore": "counterbore",
    "csink": "countersink",
    "sockethead": "socket_head",
    "socketheadcap": "socket_head",
    "center": "centre",
    "centerpoint": "centre",
    "centre": "center",
    "middle": "midpoint",
}
_TRUE = ("true", "yes", "on")
_FALSE = ("false", "no", "off")

# -- directions and sides -------------------------------------------------------------------------
VECTORS = {
    "x": [1, 0, 0],
    "y": [0, 1, 0],
    "z": [0, 0, 1],
    "up": [0, 0, 1],
    "top": [0, 0, 1],
    "vertical": [0, 0, 1],
    "down": [0, 0, -1],
    "bottom": [0, 0, -1],
    "front": [0, -1, 0],
    "back": [0, 1, 0],
    "right": [1, 0, 0],
    "left": [-1, 0, 0],
}
SIDES = {  # (a person's words for a part's outside: Fusion's ViewCube)
    "top": ("z", "max"),
    "bottom": ("z", "min"),
    "front": ("y", "min"),
    "back": ("y", "max"),
    "right": ("x", "max"),
    "left": ("x", "min"),
}
SELECTOR_WORDS = {
    "surface_type": "type",
    "curve_type": "type",
    "geometry": "type",
    "kind": "type",
    "direction": None,  # (parallel for edges, normal for faces)
    "axis": None,  # (parallel for edges, along for faces)
    "face": "on_faces",
    "faces": "on_faces",
    "on_face": "on_faces",
    "of_faces": "on_faces",
    "position": "at",
    "location": "at",
    "nearest": "near",
    "closest_to": "near",
    "near_point": "near",
    "number": "count",
    "expected": "count",
}
KINDS_OF = {
    "straight": "line",
    "linear": "line",
    "lines": "line",
    "arc": "circle",
    "round": None,  # (circle for edges, cylinder for faces)
    "circular": "circle",
    "circles": "circle",
    "arcs": "circle",
    "planar": "plane",
    "flat": "plane",
    "cylindrical": "cylinder",
    "hole": "cylinder",
    "conical": "cone",
    "spherical": "sphere",
    "toroidal": "torus",
    "spline": "bspline",
}


def _plain(text):
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def _number(value):
    return kit.is_type(value, "number")


def _kinds(node):
    kinds = node.get("type")
    return kinds if isinstance(kinds, list) else [kinds] if kinds else []


def _read_json(value):
    """A list or an object sent as its JSON text, or the text itself."""
    text = value.strip()
    if text[:1] not in ("{", "["):
        return value
    try:
        got = json.loads(text)
    except ValueError:
        return value
    return got if isinstance(got, (dict, list)) else value


# -- selectors --------------------------------------------------------------------------------------
def _vector(value):
    if isinstance(value, str):
        text = value.strip().lower()
        sign = -1 if text.startswith("-") else 1
        found = VECTORS.get(text.lstrip("+-").strip())
        return [sign * v for v in found] if found else value
    if isinstance(value, dict) and value and set(value) <= {"x", "y", "z"}:
        return [value.get(k, 0) for k in "xyz"]
    return value


def _at_value(value):
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("max", "maximum", "highest", "top"):
            return "max"
        if low in ("min", "minimum", "lowest", "bottom"):
            return "min"
    return value  # (another text is a length: kit.selector_lengths reads it)


def _conditions(value):
    """An "at" as the list of its conditions: {"z": "max", "x": 5}, "top", ["top", "left"]."""
    if isinstance(value, str) and value.strip().lower() in SIDES:
        axis, end = SIDES[value.strip().lower()]
        return [{"axis": axis, "value": end}]
    if isinstance(value, dict):
        if "axis" in value:
            out = {"axis": value["axis"]}
            for key in ("value", "position", "at", "coordinate"):
                if key in value:
                    out["value"] = _at_value(value[key])
                    break
            extra = set(value) - {"axis", "value", "position", "at", "coordinate"}
            if isinstance(out["axis"], str) and "value" in out and not extra:
                return [out]
            return [value]
        low = {k.lower() if isinstance(k, str) else k: v for k, v in value.items()}
        if low and set(low) <= {"x", "y", "z"}:
            return [{"axis": k, "value": _at_value(low[k])} for k in "xyz" if k in low]
        return [value]
    if isinstance(value, list):
        out = []
        for item in value:
            out += _conditions(item)
        return out
    return [value]


def _side(word):
    """The face a side's name means: the flat face(s) there, facing that way."""
    axis, end = SIDES[word]
    return {"normal": list(VECTORS[word]), "at": {"axis": axis, "value": end}}


def selector(value, element):
    """A selector of faces or edges as the rules want it, from the ways an AI writes one."""
    if isinstance(value, str):
        value = _read_json(value)
    if isinstance(value, str):
        word = value.strip().lower()
        if word == "all":
            return {"all": True}
        if word in SIDES:
            return _side(word) if element == "faces" else {"on_faces": _side(word)}
        if word == "vertical" and element == "edges":
            return {"parallel": [0, 0, 1]}
        return value
    if isinstance(value, list) and value and all(isinstance(v, (dict, str)) for v in value):
        subs = [selector(v, element) for v in value]  # (several refs of query_geometry)
        if all(isinstance(s, dict) for s in subs):
            if len(subs) == 1:
                return subs[0]
            whole = {"any_of": subs}
            counts = [s.get("count") for s in subs]
            if all(isinstance(c, int) for c in counts):
                whole["count"] = sum(counts)
            return whole
        return value
    if not isinstance(value, dict):
        return value
    if len(value) == 1:  # (a pick where a selector stands: query_geometry gives both)
        inner = value.get("face" if element == "faces" else "edge")
        if isinstance(inner, dict):
            return selector(inner, element)
    out = {}
    for key, item in value.items():
        name = key
        if key not in kit.SELECTOR_KEYS and isinstance(key, str):
            low = key.lower()
            if low in kit.SELECTOR_KEYS:
                name = low
            elif low in ("x", "y", "z") and "at" not in value:
                out.setdefault("at", []).append({"axis": low, "value": _at_value(item)})
                continue
            elif low == "diameter" and _number(item) and "radius" not in value:
                name, item = "radius", item / 2.0
            elif low in ("direction", "axis"):
                faces = "normal" if low == "direction" else "along"
                name = "parallel" if element == "edges" else faces
            elif SELECTOR_WORDS.get(low):
                name = SELECTOR_WORDS[low]
            if name in value and name != key:
                name = key  # (both given: the call says which is wrong)
        if name in ("normal", "parallel", "along"):
            item = _vector(item)
        elif name == "type" and isinstance(item, str):
            low = item.strip().lower()
            if low in KINDS_OF:
                item = KINDS_OF[low] or ("circle" if element == "edges" else "cylinder")
            else:
                item = low
        elif name in ("on_faces", "not_on_faces"):
            item = selector(item, "faces")
        elif name == "any_of" and isinstance(item, list):
            item = [selector(s, element) for s in item]
        elif name == "count" and isinstance(item, str) and item.strip().isdigit():
            item = int(item)
        elif name in ("near", "at") and kit.are_numbers(item, 3):
            name = "near"  # (a point: the element nearest to it)
        elif name == "near" and isinstance(item, dict):
            item = _vector(item)
        elif name == "at":
            found = _conditions(item)
            item = found[0] if len(found) == 1 and not isinstance(item, list) else found
        elif name == "loop" and isinstance(item, str):
            low = item.strip().lower()
            item = {"inside": "inner", "outside": "outer"}.get(low, low)
        out[name] = item
    if isinstance(out.get("at"), list) and len(out["at"]) == 1 and "at" not in value:
        out["at"] = out["at"][0]
    if out.get("all") is True and set(out) - {"all", "count"}:
        out.pop("all")  # ("all" the edges these filters leave: what they pick anyway)
    if element == "edges" and "normal" in out and "on_faces" not in out:
        # the edges of the face that looks this way
        out["on_faces"] = {"normal": out.pop("normal")}
    return out


# -- picks -------------------------------------------------------------------------------------------
def pick(value):
    """A pick ({"plane": "XY"}, {"face": selector}...) from the ways an AI writes one."""
    if isinstance(value, str):
        value = _read_json(value)
    if isinstance(value, str):
        text = value.strip()
        up = text.upper()
        if up in kit.PLANES:
            return {"plane": up}
        if up in kit.AXES:
            return {"axis": up}
        if text.lower() == "origin":
            return {"origin": True}
        plane = WORDS.get(_plain(text))
        if plane in kit.PLANES and _plain(text) != "bottom":
            return {"plane": plane}
        return {"construct": text} if text else value
    if kit.are_numbers(value, 3):
        return {"vertex": value}
    if isinstance(value, dict):
        out = dict(value)
        if isinstance(out.get("plane"), str) and out["plane"] not in kit.PLANES:
            up = out["plane"].strip().upper()
            word = WORDS.get(_plain(out["plane"]))
            if up in kit.PLANES:
                out["plane"] = up
            elif word in kit.PLANES and _plain(out["plane"]) != "bottom":
                out["plane"] = word
            elif len(out) == 1:
                out = {"construct": out["plane"]}
        if isinstance(out.get("axis"), str) and out["axis"].strip().upper() in kit.AXES:
            out["axis"] = out["axis"].strip().upper()
        if "face" in out:
            out["face"] = selector(out["face"], "faces")
        if "edge" in out:
            out["edge"] = selector(out["edge"], "edges")
        if set(out) == {"point"} and kit.are_numbers(out["point"], 3):
            out = {"vertex": out["point"]}
        return out if out != value else value
    return value


def _is_pick(node):
    props = node.get("properties") or {}
    return "construct" in props and "plane" in props and "axis" in props


def _element_of(node):
    """ "faces" / "edges" when the schema node is a selector ("" for one whose element the
    tool's own map gives), None when it is none."""
    marked = kit._MARKED.get(id(node))
    if marked is not None:
        return marked
    return "" if "on_faces" in (node.get("properties") or {}) else None


# -- the shapes of a sketch --------------------------------------------------------------------------
def _xy(value):
    if isinstance(value, dict) and set(value) == {"x", "y"}:
        return [value["x"], value["y"]]
    return value


def _first(spec, *keys):
    for key in keys:
        if key in spec:
            return spec[key]
    return None


_TYPE_OF_SHAPE = {
    "rectangle": "rect",
    "centerrectangle": "center_rect",
    "centerrect": "center_rect",
    "centeredrectangle": "center_rect",
    "polyline": "polyline",
    "circle": "circle",
    "rect": "rect",
    "line": "line",
    "polygon": "polygon",
    "slot": "slot",
    "arc": "arc",
    "point": "point",
    "ellipse": "ellipse",
}


def shape(item, props):
    """One shape of a sketch: {"circle": [cx, cy, r]} from {"type": "circle", "center": [x, y],
    "radius": r}, {"circle": {"center": ..., "diameter": ...}} and the like."""
    if not isinstance(item, dict):
        return item
    known = [k for k in item if k in props and k != "name"]
    if not known:
        kind = _first(item, "type", "shape", "kind")
        name = _TYPE_OF_SHAPE.get(_plain(kind)) if isinstance(kind, str) else None
        spelled = [k for k in item if _TYPE_OF_SHAPE.get(_plain(k)) in props]
        if name is not None:
            body = {k: v for k, v in item.items() if k not in ("type", "shape", "kind", "name")}
        elif len(spelled) == 1:  # {"rectangle": [...]}
            name, body = _TYPE_OF_SHAPE[_plain(spelled[0])], item[spelled[0]]
        else:
            return item
        extra = {"name": item["name"]} if "name" in item else {}
    elif (
        len(known) == 1
        and isinstance(item[known[0]], dict)
        and known[0]
        in (
            "rect",
            "center_rect",
            "circle",
            "slot",
            "line",
            "arc",
            "ellipse",
        )
    ):
        name, body = known[0], item[known[0]]
        extra = {k: v for k, v in item.items() if k != name}
    else:
        name, body = (known[0], item[known[0]]) if len(known) == 1 else (None, None)
        if name == "ellipse" or name is None:
            extra = {k: v for k, v in item.items() if k != name}
        else:
            return item
    if name is None:
        return item
    if isinstance(body, dict):
        name, body = _numbers_of(name, body)
    if name not in props or body is None:
        return item
    return dict({name: body}, **extra)


def _numbers_of(name, spec):
    """(kind, its list of numbers) of a shape given by names, or (kind, None)."""
    center = _xy(_first(spec, "center", "centre", "at", "position"))
    if center is None and "cx" in spec and "cy" in spec:
        center = [spec["cx"], spec["cy"]]
    radius = _first(spec, "radius", "r")
    diameter = _first(spec, "diameter", "d")
    if radius is None and diameter is not None:
        radius = diameter / 2.0 if _number(diameter) else "(%s) / 2" % diameter
    if center is None and "x" in spec and "y" in spec and name in ("circle", "point"):
        center = [spec["x"], spec["y"]]
    if name == "circle":
        ok = isinstance(center, list) and len(center) == 2 and radius is not None
        return name, center + [radius] if ok else None
    if name == "point":
        return name, center if isinstance(center, list) else None
    if name in ("rect", "center_rect"):
        width = _first(spec, "width", "w", "length", "size_x")
        height = _first(spec, "height", "h", "size_y")
        if isinstance(spec.get("size"), list) and len(spec["size"]) == 2:
            width, height = spec["size"]
        if isinstance(center, list) and len(center) == 2 and "center" in "".join(spec):
            if width is not None and height is not None:
                return "center_rect", center + [width, height]
        corner = _xy(_first(spec, "corner", "origin", "start", "p1", "corner1", "min", "at"))
        if corner is None and "x" in spec and "y" in spec:
            corner = [spec["x"], spec["y"]]
        other = _xy(_first(spec, "corner2", "end", "p2", "max", "opposite"))
        if isinstance(corner, list) and len(corner) == 2:
            if isinstance(other, list) and len(other) == 2:
                return "rect", corner + other
            if _number(width) and _number(height) and all(_number(v) for v in corner):
                return "rect", corner + [corner[0] + width, corner[1] + height]
        return name, None
    if name == "line":
        a, b = _xy(_first(spec, "start", "from", "p1")), _xy(_first(spec, "end", "to", "p2"))
        ok = isinstance(a, list) and isinstance(b, list) and len(a) == len(b) == 2
        return name, a + b if ok else None
    if name == "slot":
        a, b = _xy(_first(spec, "start", "from", "p1")), _xy(_first(spec, "end", "to", "p2"))
        width = _first(spec, "width", "diameter")
        ok = isinstance(a, list) and isinstance(b, list) and width is not None
        return name, a + b + [width] if ok else None
    if name == "arc":
        a0, a1 = _first(spec, "start_angle", "a0", "start"), _first(spec, "end_angle", "a1", "end")
        ok = isinstance(center, list) and radius is not None and _number(a0) and _number(a1)
        return name, center + [radius, a0, a1] if ok else None
    if name == "ellipse":
        major = _first(spec, "major", "major_radius", "rx", "radius_x")
        minor = _first(spec, "minor", "minor_radius", "ry", "radius_y")
        ok = isinstance(center, list) and major is not None and minor is not None
        return name, center + [major, minor] if ok else None
    return name, None


# -- one value ------------------------------------------------------------------------------------------
def _enum(value, allowed):
    if value in allowed or not isinstance(value, str):
        return value
    plain = _plain(value)
    same = [a for a in allowed if isinstance(a, str) and _plain(a) == plain]
    if len(same) == 1:
        return same[0]
    word = WORDS.get(plain)
    if word in allowed and not (plain == "bottom" and word == "XY"):
        return word
    return value


def _wants(node, value):
    kinds = _kinds(node)
    return not kinds or any(kit.is_type(value, k) for k in kinds)


def _value(node, value, name, element, notes, tool):
    """One value read by its schema node (element: "faces" / "edges" for a selector)."""
    found = _element_of(node)
    if found is not None:
        return selector(value, element or found or ("edges" if "edge" in str(name) else "faces"))
    if _is_pick(node):
        return pick(value)
    kinds = _kinds(node)
    if isinstance(value, str) and "string" not in kinds and ("object" in kinds or "array" in kinds):
        value = _read_json(value)
    elif isinstance(value, str) and value[:1] in "[{" and ("object" in kinds or "array" in kinds):
        value = _read_json(value)
    if "enum" in node:
        return _enum(value, node["enum"])
    if name in ("direction", "direction2", "axis", "plane") and "object" in kinds:
        value = _axis_or_plane(value, name)
    if isinstance(value, str) and "string" not in kinds:
        low = value.strip().lower()
        if "boolean" in kinds and low in _TRUE + _FALSE:
            return low in _TRUE
        # (one of a point stays a text: "1" is 1 in in a design in inches, as "1/2" is; made a
        # number here it was 1 mm: the inch walk, 2026-12-22)
        plain = ("number" in kinds or "integer" in kinds) and not kit.is_length(node, name)
        if plain and re.match(r"^[+-]?\d+(\.\d+)?$", low):
            got = float(low)
            return int(got) if got.is_integer() and "integer" in kinds else got
    if isinstance(value, dict) and node.get("properties"):
        return _object(node, value, notes, None, name or "")
    if isinstance(value, dict):  # (a free object: a pick inside it is read as one)
        picked = {"face": "faces", "edge": "edges"}
        value = {
            k: selector(v, picked[k]) if k in picked and isinstance(v, (dict, str)) else v
            for k, v in value.items()
        }
    items = node.get("items")
    if "array" in kinds and isinstance(items, dict):
        if not isinstance(value, list):
            single = _value(items, value, None, None, notes, tool)
            # one thing where a list of them stands (never one number of a point)
            if value is None or _number(value) or not _wants(items, single) or _wants(node, value):
                return value
            value = [value]
        props = items.get("properties") or {}
        if "circle" in props:  # (create_sketch's shapes, create_curve_sketch's curves)
            value = [shape(v, props) for v in value]
        inner = kit.item_name(node, name)
        return [
            _value(kit.item_schema(node, name, i), v, inner, None, notes, tool)
            for i, v in enumerate(value)
        ]
    return value


def _axis_or_plane(value, name):
    if isinstance(value, str):
        up = value.strip().upper()
        if name == "plane":
            word = WORDS.get(_plain(value))
            if up in kit.PLANES:
                return up
            return word if word in kit.PLANES and _plain(value) != "bottom" else value
        return up if up in kit.AXES else value
    if kit.are_numbers(value, 3) and name != "plane":
        on = [i for i, v in enumerate(value) if v]
        return "XYZ"[on[0]] if len(on) == 1 and value[on[0]] > 0 else value
    if isinstance(value, dict):
        out = dict(value)
        if set(out) == {"plane"} and out["plane"] in kit.PLANES:
            return out["plane"]
        if set(out) == {"axis"} and isinstance(out["axis"], str):
            return out["axis"].upper()
        if "face" in out:
            out["face"] = selector(out["face"], "faces")
        if "edge" in out:
            out["edge"] = selector(out["edge"], "edges")
        return out
    return value


# -- the names of an object's values ---------------------------------------------------------------------
def _meant(key, props, given, tool, fits):
    """The argument an unknown name means, or None. fits(name): the value given suits it."""
    if not isinstance(key, str) or (tool, key) in NOT_FOR:
        return None
    free = [p for p in props if p not in given]
    plain = _plain(key)
    for name in free:  # throughAll, Through-All, face for faces, edges for edge
        other = _plain(name)
        if plain == other or plain + "s" == other or plain == other + "s":
            return name
    for name in MEANS.get(key.lower(), ()):
        if name in free and fits(name):
            return name
    import difflib

    if len(plain) >= 5 and not plain[-1].isdigit():  # (a slip of the keyboard)
        near = difflib.get_close_matches(plain, [_plain(n) for n in free], n=2, cutoff=0.88)
        if len(near) == 1:
            return next(n for n in free if _plain(n) == near[0])
    return None


def _object(node, value, notes, tool, where=""):
    props = node.get("properties") or {}
    closed = node.get("additionalProperties") is False
    out = {}
    selectors = registry.BY_NAME[tool]["_selectors"] if tool in registry.BY_NAME else {}
    for key, item in value.items():
        name = key
        if key not in props and closed:
            found = _meant(
                key,
                props,
                list(value) + list(out),
                tool,
                lambda n, v=item: _wants(
                    props[n], _value(props[n], v, n, selectors.get(n), [], tool)
                ),
            )
            if found is not None:
                name = found
                shown = "%s.%s" % (where, key) if where else key
                notes.append((shown, name))
                if key in SPACED and SPACED[key][1] in props and SPACED[key][1] not in value:
                    out[SPACED[key][1]] = "spacing"
        sub = props.get(name)
        if sub is not None and item is not None:
            item = _value(sub, item, name, selectors.get(name), notes, tool)
        out[name] = item
    # an optional value sent as null is one left out
    needed = node.get("required") or ()
    return {
        k: v
        for k, v in out.items()
        if v is not None or k not in props or k in needed or "null" in _kinds(props[k])
    }


# -- what single tools need ---------------------------------------------------------------------------------
def _edit_step(args, _notes):
    """edit_step {"step": id, "distance": 12}: the options beside step instead of in set."""
    own = ("step", "set", "add_edges", "add_faces", "also", "keep_through")
    loose = {k: v for k, v in args.items() if k not in own}
    if "id" in loose and "step" not in args:
        step = loose.pop("id")
        args = dict({k: v for k, v in args.items() if k != "id"}, step=step)
    if not loose or "step" not in args or not isinstance(args.get("set", {}), dict):
        return args
    out = {k: v for k, v in args.items() if k not in loose}
    out["set"] = dict(args.get("set") or {}, **loose)
    return out


def _primitive(args, _notes):
    """primitive {"kind": "box", "size": [l, w, h], "at": [x, y]}; at [x, y, z] on the ground
    plane starts at that height; plane "Halfway" is a construction plane."""
    out = dict(args)
    size = out.get("size", out.get("dimensions"))
    if isinstance(size, list) and len(size) == 3 and out.get("kind", "box") == "box":
        out.pop("size", None), out.pop("dimensions", None)
        for key, value in zip(("length", "width", "height"), size):
            out.setdefault(key, value)
    for key in ("position", "at", "center", "origin"):
        place = out.get(key)
        flat = isinstance(place, list) and len(place) in (2, 3)
        high = flat and any(place[2:])
        if high and (out.get("plane", "XY") != "XY" or "offset" in out):
            continue  # (whose x, y and z: the plane's or the design's? asked)
        if flat and "x" not in out and "y" not in out:
            out.pop(key)
            out["x"], out["y"] = place[:2]
            if high:
                out["offset"] = place[2]
            break
    plane = out.get("plane")
    if isinstance(plane, str) and plane.strip():
        if _enum(plane, kit.PLANES) not in kit.PLANES and _plain(plane) not in WORDS:
            out["plane"] = {"construct": plane}
    return out


def _hole(args, _notes):
    """hole {"depth": "through"}, a hole's place as position / center."""
    out = dict(args)
    for key in ("position", "location", "center", "point"):
        if key in out and "at" not in out and "face" in out:
            out["at"] = out.pop(key)
            break
    depth = out.get("depth")
    if isinstance(depth, str) and _plain(depth) in ("through", "throughall", "all", "thru"):
        out.pop("depth")
        out["through_all"] = True
    return out


def _shell(args, _notes):
    """shell {"body": "Box"}: that body's shell ("body" alone means closed all round)."""
    name = args.get("body")
    if not isinstance(name, str) or _plain(name) in ("true", "false", "yes", "no") or "bodies" in args:
        return args
    out = {k: v for k, v in args.items() if k not in ("body", "faces")}
    out["bodies"] = [dict({"body": name}, **({"faces": args["faces"]} if "faces" in args else {}))]
    return out


def _set_parameter(args, _notes):
    if "value" in args and "expression" in args and args["value"] in (None, "", 0):
        return dict({k: v for k, v in args.items() if k != "expression"}, value=args["expression"])
    rows = args.get("parameters")
    if isinstance(rows, list) and rows and all(isinstance(r, dict) and "name" in r for r in rows):
        # ([{"name": "wall", "value": 2}] for {"wall": 2})
        return dict(args, parameters={r["name"]: r.get("value", r.get("expression")) for r in rows})
    return args


def _extrude(args, notes):
    """extrude {"through_all": true, "distance": 20}: all the way through is the wider word."""
    if args.get("through_all") is not True or args.get("distance") is None:
        return args
    notes.append(("distance and through_all", "through_all"))
    return {k: v for k, v in args.items() if k != "distance"}


def _docs_read(args, _notes):
    """docs_read {"uri": ...}: examples_search gives each example's uri."""
    if "uri" not in args or "path" in args:
        return args
    return dict({k: v for k, v in args.items() if k != "uri"}, path=args["uri"])


_SIM_PICK = ("face", "edge", "vertex", "body")


def _held_or_loaded(args, _notes):
    """add_load {"on": [{"normal": [0, 0, 1]}]}: a selector where {"face": selector} stands."""
    picks = args.get("on")
    picks = [picks] if isinstance(picks, dict) else picks
    if not isinstance(picks, list):
        return args
    return dict(args, on=[_sim_pick(one) for one in picks])


def _sim_pick(one):
    if not isinstance(one, dict) or not one or any(key in one for key in _SIM_PICK):
        return one
    if not any(key in one for key in ("type", "normal", "radius", "at", "near", "parallel", "all")):
        return one
    given = {k: v for k, v in one.items() if k != "of"}
    edge = given.get("type") in ("line", "circle", "ellipse") or "parallel" in given
    out = {"edge" if edge else "face": given}
    return dict(out, of=one["of"]) if "of" in one else out


def _set_model_parameter(args, notes):
    """{"value": "width / 2"}, "30 mm" or "1 1/2": it goes in `expression`, which reads it as
    Change Parameters does, in the design's units (in set_parameter and set_sketch_dimension a
    formula is the value). "2" was 2 mm in a design in inches."""
    value = args.get("value")
    if not isinstance(value, str) or not value.strip() or "expression" in args:
        return args
    notes.append(("value", "expression"))
    return dict({k: v for k, v in args.items() if k != "value"}, expression=value)


_SLIDES = ("slider",)
_LIMIT_WORDS = {"minimum": "min", "maximum": "max", "low": "min", "high": "max", "lower": "min"}
_LIMIT_WORDS.update(upper="max", start="min", end="max", minimum_angle="min", maximum_angle="max")


def limits(value, slides=False):
    """A joint's limits as {"angle": {"min", "max", "rest"}, "slide": {...}}: also [0, 180] and
    {"min": 0, "max": 180} for a joint with one motion (slides: it slides)."""
    motion = "slide" if slides else "angle"

    def one(side):
        if isinstance(side, (list, tuple)) and len(side) == 2:
            return {"min": side[0], "max": side[1]}
        if isinstance(side, dict):
            return {_LIMIT_WORDS.get(k, k): v for k, v in side.items()}
        return side

    if isinstance(value, (list, tuple)):
        return {motion: one(value)}
    if not isinstance(value, dict):
        return value
    if "angle" in value or "slide" in value:
        return {k: one(v) for k, v in value.items()}
    return {motion: one(value)}


def _loose_limits(args, slides):
    """The limits in arguments of their own ("max_angle", "angle_min", "angle_limits")."""
    out, found = {}, {}
    for key, value in args.items():
        words = str(key).split("_")
        ends = [w for w in words if w in ("min", "max", "rest")]
        motion = [w for w in words if w in ("angle", "slide")]
        if len(words) == 2 and motion and ends:
            found.setdefault(motion[0], {})[ends[0]] = value
        elif len(words) == 2 and motion and words[1] in ("limits", "limit", "range"):
            found[motion[0]] = limits(value, motion[0] == "slide").get(motion[0], value)
        elif words in (["min"], ["max"]):
            found.setdefault("slide" if slides else "angle", {})[key] = value
        else:
            out[key] = value
    if found:
        out.setdefault("limits", found)
    return out


def joint_changes(args, slides):
    """A joint's arguments (or an edit_step's set) with its limits in one place."""
    out = _loose_limits(args, slides)
    if out.get("limits") is not None:
        out["limits"] = limits(out["limits"], slides)
    return out


def _joint(args, _notes):
    return joint_changes(args, args.get("type") in _SLIDES)


def _run_steps(args, _notes):
    """The steps of run_steps as an AI app writes a tool call: {"name": tool, "arguments"},
    {"tool": "extrude", "distance": 5} or {"extrude": {"distance": 5}}."""
    if "calls" in args and "steps" not in args:
        args = dict({k: v for k, v in args.items() if k != "calls"}, steps=args["calls"])
    if not isinstance(args.get("steps"), list):
        return args
    return dict(args, steps=[_one_step(step) for step in args["steps"]])


def _one_step(step):
    if not isinstance(step, dict):
        return step
    out = {registry.bare(k): v for k, v in step.items()}
    for key in ("tool", "name"):
        if key in out:
            out[key] = registry.bare(out[key])
    if "tool" not in out:
        if len(out) == 1 and next(iter(out)) in registry.BY_NAME:
            tool, given = next(iter(out.items()))
            return {"tool": tool, "args": given if isinstance(given, dict) else {}}
        if out.get("name") in registry.BY_NAME and ("arguments" in out or "args" in out):
            out["tool"] = out.pop("name")
    for key in ("arguments", "input", "params"):
        if key in out and "args" not in out:
            out["args"] = out.pop(key)
    if isinstance(out.get("args"), str):
        out["args"] = _from_json(out["args"])
    if out.get("tool") in registry.BY_NAME and "args" not in out:
        loose = {k: v for k, v in out.items() if k not in ("tool", "expect")}
        out = {k: v for k, v in out.items() if k not in loose}
        out["args"] = loose
    return out


def _from_json(text):
    try:
        return json.loads(text)
    except ValueError:
        return text


def _query(args, _notes):
    """query_geometry's select: a selector of the kind element says."""
    element = str(args.get("element") or args.get("type") or "faces").rstrip("s") + "s"
    if "select" not in args or element not in ("faces", "edges"):
        return args
    return dict(args, select=selector(args["select"], element))


def _picture(args, _notes):
    """render {"size": [800, 600]}, {"section": "XZ"}"""
    if isinstance(args.get("section"), str):
        args = dict(args, section={"plane": _enum(args["section"], kit.PLANES)})
    size = args.get("size")
    if not kit.are_numbers(size, 2) or "width" in args or "height" in args:
        return args
    out = {k: v for k, v in args.items() if k != "size"}
    return dict(out, width=int(size[0]), height=int(size[1]))


def _create_sketch(args, _notes):
    """create_sketch {"plane": "Halfway"}: a plane that is none of the origin's three is a
    construction plane, which goes in `on`."""
    plane = args.get("plane")
    if not isinstance(plane, str) or not plane.strip() or "on" in args or "face" in args:
        return args
    if _enum(plane, kit.PLANES) in kit.PLANES or _plain(plane) in WORDS or args.get("offset"):
        return args
    return dict({k: v for k, v in args.items() if k != "plane"}, on=plane)


def _tool_named(args, _notes):
    """The tool a call asks about, as an AI app names it (mcp__fission180__hole)."""
    return {k: registry.bare(v) if k in ("tool", "topic") else v for k, v in args.items()}


def _export(args, _notes):
    """export {"path": "/home/me/part.step"}: the ending says the format."""
    path = args.get("path")
    if "format" in args or not isinstance(path, str) or "." not in path:
        return args
    ending = path.rsplit(".", 1)[1].lower()
    ending = {"stp": "step", "igs": "iges", "brp": "brep"}.get(ending, ending)
    known = ("step", "iges", "stl", "3mf", "obj", "brep", "dxf", "dwg", "fbx", "usdz", "usda", "sat")
    return dict(args, format=ending) if ending in known else args


BEFORE = {
    "get_help": _tool_named,
    "examples_search": _tool_named,
    "export": _export,
    "create_sketch": _create_sketch,
    "create_curve_sketch": _create_sketch,
    "joint": _joint,
    "as_built_joint": _joint,
    "edit_step": _edit_step,
    "hole": _hole,
    "shell": _shell,
    "primitive": _primitive,
    "set_parameter": _set_parameter,
    "extrude": _extrude,
    "docs_read": _docs_read,
    "add_constraint": _held_or_loaded,
    "add_load": _held_or_loaded,
    "set_model_parameter": _set_model_parameter,
    "run_steps": _run_steps,
    "query_geometry": _query,
    "render": _picture,
    "screenshot": _picture,
}


def read(tool, args):
    """(the arguments as they are meant, [(name given, name read)]). Never raises: arguments it
    cannot read come back as they were, for validate() to say what is wrong with them."""
    entry = registry.BY_NAME.get(tool)
    if entry is None or not isinstance(args, dict):
        return args, []
    notes = []
    try:
        given = BEFORE[tool](args, notes) if tool in BEFORE else args
        out = _object(entry["input_schema"], given, notes, tool)
    except Exception:
        return args, []
    return (args, []) if out == args else (out, notes)


def said(notes):
    """ " (sketch read as profile.)" for the answer, so the agent writes it right next time."""
    if not notes:
        return ""
    return " (Read %s.)" % ", ".join("%s as %s" % pair for pair in dict.fromkeys(notes))


# -- what is wrong, and what is right ----------------------------------------------------------------------------
_UNKNOWN = re.compile(r"^(\S+) is not a known argument(?: in (\S+))?$")
_OBJECT = re.compile(r"^(\S+) must be (?:an|a \w+) object$|^(\S+) must be a list$")


def _node_at(schema, path):
    """The schema node of "refs[0].face"."""
    node = schema
    for part in re.findall(r"[^.\[\]]+", path):
        if part.isdigit():
            node = node.get("items") if isinstance(node, dict) else None
        else:
            node = (node.get("properties") or {}).get(part) if isinstance(node, dict) else None
        if node is None:
            return None
    return node


def _example(node, element=None, name=""):
    if not isinstance(node, dict):
        return ""
    found = _element_of(node)
    if found is not None:
        if (element or found or name) in ("edges", "edge", "add_edges"):
            return (
                ' (edges are picked by where they are: {"type": "line", "at": {"axis": "z", '
                '"value": "max"}, "count": 4}, or a ref query_geometry gave)'
            )
        return (
            ' (faces are picked by where they are: {"normal": [0, 0, 1], "at": {"axis": "z", '
            '"value": "max"}, "count": 1}, or a ref query_geometry gave)'
        )
    if _is_pick(node):
        return (
            ' (a pick: {"plane": "XY"}, {"axis": "Z"}, {"face": selector}, {"edge": selector}...)'
        )
    if node.get("properties"):
        return " (with %s)" % ", ".join(list(node["properties"])[:12])
    return ""


def explained(tool, problems):
    """validate()'s problems with what the tool does take: the arguments' names after an
    unknown one, the form of a selector or pick that is none."""
    entry = registry.BY_NAME.get(tool)
    if entry is None:
        return problems
    schema, out, named = entry["input_schema"], [], set()
    for problem in problems:
        text = problem
        unknown = _UNKNOWN.match(problem)
        shaped = _OBJECT.match(problem)
        if unknown and "did you mean" not in problem:
            node = _node_at(schema, unknown.group(2)) if unknown.group(2) else schema
            props = (node or {}).get("properties")
            if props and id(node) not in named:
                named.add(id(node))
                text += " (%s takes %s)" % (unknown.group(2) or tool, ", ".join(props))
        elif shaped:
            path = shaped.group(1) or shaped.group(2)
            last = path.split(".")[-1]
            text += _example(_node_at(schema, path), entry["_selectors"].get(path), last)
        out.append(text)
    return out


def step_name(tool, args):
    """(args without it, the name) of a "name" given to a tool whose schema has none but that
    makes a timeline step (a hole, a fillet, a pattern): the step gets it (executor.run), so
    the next calls can use it. (args, None) otherwise."""
    entry = registry.BY_NAME.get(tool)
    if entry is None or not isinstance(args, dict) or not isinstance(args.get("name"), str):
        return args, None
    if "name" in entry["input_schema"].get("properties", {}) or not entry["own_id"]:
        return args, None
    if not entry["changes_design"] or not (entry["kind"] == "steps" or tool in NAMED_ACTIONS):
        return args, None
    return {k: v for k, v in args.items() if k != "name"}, args["name"].strip() or None


NAMED_ACTIONS = ("joint", "as_built_joint")


def _formulas(node, value, path=""):
    """The paths of the angles and counts given as a text: a parameter's name or a formula
    ("tilt", "360 / n"), which executor.run reads against the design's own parameters."""
    if isinstance(value, str):
        return [path] if kit.other_kind(node, path.split(".")[-1].split("[")[0]) else []
    found = []
    if isinstance(value, dict):
        for key, sub in (node.get("properties") or {}).items():
            if key in value:
                found += _formulas(sub, value[key], (path + "." if path else "") + key)
    elif isinstance(value, list) and isinstance(node.get("items"), dict):
        for i, item in enumerate(value):
            found += _formulas(node["items"], item, "%s[%d]" % (path, i))
    return found


def check(tool, args, validate):
    """(the arguments as they are meant, the problems left, in words that say what is right).
    For the doors before the executor (the MCP server, the bridge, the chat): an angle or a
    count that names a parameter passes here (over MCP it was refused as no number, although
    the tools' own texts offer it); the executor reads it, or says why it cannot."""
    args, _notes = read(tool, args)
    entry = registry.BY_NAME.get(tool)
    meant = step_name(tool, args)[0]
    if entry is not None and isinstance(meant, dict):  # (["1 1/2", "3/4"] for a point)
        meant = kit.rough_lengths(entry["input_schema"], meant)
    problems = validate(tool, meant)
    if problems and entry is not None and isinstance(args, dict):
        texts = {p + " must be " for p in _formulas(entry["input_schema"], args)}
        problems = [
            p
            for p in problems
            if not any(p == t + words for t in texts for words in ("a number", "a whole number"))
        ]
    return args, explained(tool, problems)
