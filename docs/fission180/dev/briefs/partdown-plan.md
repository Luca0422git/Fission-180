# The plan of a Partdown import: its format

What the Reader hands to the Builder: plain dicts, lists, texts, numbers, `true` and `null`, the same after a trip through
JSON. Defaults of the language are left out, not filled in, unless this page says "always". All lengths are mm, all
angles degrees, mass g. Lines count from 1. `file` is the name without `.txt` (`lid.part`).

```python
from fission180.partdown import files, plan
source = files.read(path_or_dict)        # a folder, a .zip, one file, or {name: text}; never outside it
result = plan.make(source, main=None)    # -> the dict below; never raises for what stands in a file
```

`files.read` gives `{"files": {name: text}, "main", "left_out": [{"file", "reason"}]}` or raises `files.Refused` (its `reason` is a
sentence for a person). `files.looks_like(path)` says whether a path is a design at all; `files.Portions` collects texts that come in
several calls (`add({name: text})`: a name that is there already goes on where it stopped, unless the text begins as a file; `read()` at the end).

`{"format": 1, "main": "box.asm", "title": "Box", "parts": [PART], "assemblies": [ASSEMBLY], "findings": [FINDING]}`
Parts are in build order (a part after the parts that it cuts with or brings in); of the assemblies, the last is the main
one. A design of one part file has `"assemblies": []`.

## Numbers, points, names

- **NUM**: a bare number, or `{"value": 33.2, "formula": "gap / 2"}` when it depends on a param or a scalar `let` of that
  file (also `"30 - floor"`: the value and the formula say the same). The formula uses the file's own names, `+ - * / ( )`,
  numbers, and `min max abs sqrt sin cos tan asin acos atan atan2 floor ceil round pi`; angles are degrees, no units
  in it. `values.number(num)`, `values.formula(num)` read both forms. `values.expression(num, "mm", names, units)`
  writes it for Fission's parameters (units put in where they are needed; `None` when it cannot be said there).
- **POINT**: `[NUM, NUM]` or `[NUM, NUM, NUM]`.
- Every step, use and joint has `id` (the name in the file), `key` (`"lid.part#rim"`, what an update compares), `title`
  ("Rim holes"), `file`, `line`, `note` (the `//` lines above it, or null) and `text` (the statement as written).
  `"off": true`: suppressed in the file (`//off`); build it suppressed or leave it out, nothing may stand on it.

## PART

```
{"id": "lid.part", "file": "lid.part", "title": "Lid", "note": null, "role": "used" | "tool",
 "given": {"gap": NUM}, "material": {"name": "PLA", "density": null}, "color": "#8a8f98" | null,
 "made": [{"by": ["print"], "label": null, "material": null}], "designation": null, "mass": null, "com": null,
 "params": [PARAM], "steps": [STEP], "stop_at": null, "findings": [FINDING]}
```

- One PART for each file **and set of values**: `lid.part` with the file's own values, `lid.part@tall_lid` when the use
  `tall_lid` gives others (`given`; numbers already worked out with them). Uses with equal values share one.
- `role` is `tool` when nothing but `import` / `cut(import:)` reaches it: the hidden group.
- `density` is g/mm3 when the file states it. `designation` has its `{param}` filled in.
- **PARAM** `{"id", "key", "line", "note", "kind": "length", "unit": "mm", "value": 12.5, "formula": null | "gap * 2",
  "min": NUM | null, "max": NUM | null, "label": "Width" | null, "let": false, "given": false}` in the order of the
  file. `kind`: `length angle count ratio mass ...`; `unit`: `mm deg g` ... or `""`. A scalar `let` is a PARAM with
  `"let": true` (kind `length`, `angle`, `mass` or `ratio`, as far as it can be told; make it a parameter when
  something uses it). Points and lists have no PARAM: they are filled in where they are used. `"own"`: the file's own value, when a
  use gives another one (`given`).
- `uses`: `[{"id", "part"}]` of the parts whose sizes this one reads: a formula says `post.pin_d` then. `sayings`: the lines that change no
  shape (`check datum tolerance pose physics fit arm`), as text; one `note` finding names them. `face_colors`: `[{"face", "color",
  "line"}]`. `bought`: true or false.
- `stop_at`: the index of the first step that cannot be converted, or null. The steps before it are good, those from it
  on are there to be shown (`"cannot": "reason"` on the step itself). Its finding says file, line and reason.

## STEP

`op` is `sketch`, `frame` or a feature.

**`sketch`**: `plane`, `shapes`, `names`, `area`, `keeps`.

- `plane` always has `"on"`: `{"on": "xz", "at": NUM, "origin": [0, -8, 0], "x": [1, 0, 0], "y": [0, 0, 1], "z": [0, -1, 0]}`
  (`at` counts along `z`, the way an extrude goes, so `xz` at 8 lies at y = -8; the four vectors are bare numbers) or
  `{"on": "face", "face": [FACE], "origin": POINT | null}` or `{"on": "frame", "frame": "id"}` or
  `{"on": "mid", "faces": [[FACE], [FACE]]}`.
- `shapes`: every shape once, as drawn, each with an `id`. A shape with a name of its own has that name as its id
  (`rim = circle(...)`: `rim`); the ones inside a longer expression are `whole.1`, `whole.2` in reading order.
  Drawn: `rect` (`width height center corner turn`), `circle` (`d` or `r`, `center`), `slot` (`from to width end_width`),
  `polygon` (`points corner`), `ngon` (`count across center turn`), `ellipse` (`width height center turn`), `spline` (closed: `points`),
  `path` (`pieces`), `stroke`, `gear`, `text`, `import`, `outline`. Made from others: `mirror` (`of across at`), `repeat`
  (`of at`: points), `offset` (`of by`), `move` (`of by`), `turn` (`of angle`), `spin` (`of count step`), `round` (`of by`).
  `of` is a TREE. `corner` is NUM or a list of NUM.
- `path`: `pieces`, all points absolute, each `{"id": "seg[0]", "kind": "line", "from": POINT, "to": POINT}`,
  `arc` (also `center`, `radius`, `ccw`, and what the file gave: `through`, `way`) or `spline` (`points` with the first
  one, `smooth`: null, "start", "end" or "both": it takes the direction of the curve beside it there, see point 10 of partdown.md). `given` on an
  arc says which of `through center radius` the file states; the others are worked out. Always closed: a last line that the file leaves out is there with `"closing": true`.
- **TREE**: `"rim"` (an id of `shapes`, or of `names`), `{"+": [TREE, ...]}`, `{"-": [TREE, TREE]}`, `{"&": [TREE, TREE]}`.
  `names`: the named shapes that are more than one shape: `{"whole": TREE}`. `area`: the TREE the sketch covers.
  Shapes and names that `area` does not reach through are not drawn by the language either.
- `shapes.inside(step, x, y)` says whether a point lies in the area (to pick regions; works through mirrors, copies and
  offsets, exact), `shapes.loops(step)` gives the outlines in place, `shapes.spline(points, closed)` gives
  `{"parameters", "start", "end"}` for the interpolation, `shapes.area(step)` a second opinion on its size.
- `keeps`: `[{"what": "length", "of": [{"shape", "name", "index"}], "value": NUM, "line", "text"}]`, what must hold in the sketch; the
  numbers it moves have `"guess": true`. The `turn` of a `rect` is about its own middle. An `ngon` is read with a corner on +x
  (with a `note` finding: the language does not say it). A different radius for each corner is a `stop` finding for now.
- The points of a `spread` are plain numbers, worked out once (a `note` finding when a param was in it). A shape that only says where
  they go is in `shapes`, but not in the `area`. With `stagger` or `jitter` it is a `stop` finding.
- `shapes.area` raises `text.Trouble` for a sketch that is too large or too fine (over 5 million chords), or whose outline does not
  close; the reader refuses more than 20,000 shapes in one sketch, every copy counted.
- `shapes.inside` is right to about 0.001 mm of an edge that comes from an `offset`, to rounding elsewhere. Pass the same dict again:
  what was worked out about it is kept.
- An `offset` keeps the distance: sharp where edges move apart from a convex corner, an arc round a corner that opens.
  (Seen in the reference: an inward offset has arcs of that radius at the inside corners, not sharp ones.)

**Features**: the options of the file, under the language's own names; those that are there are listed, no others.

| `op` | Fields |
|---|---|
| `extrude` | `sketch`, `height` or `to` [FACE], `down both from draft upright wrap` |
| `cut` | by sketch: `sketch depth down both from draft outside`; by another part: `import` (as below), `outside`; `above` / `below` PLANE; `sketch` with `axis at angle` (revolve); `loft`, `along`, `skin`, `sew`, `surface`, `where` |
| `import` | `import`: `{"part": id of a PART}` or `{"step": a file name}`, with `gap origin scale solid named ...` in it; `cut` has the same |
| `hole` | `faces` [FACE] or `frame`, `at` [POINT] or `{"from": [[FACE], NUM, [FACE], NUM]}`, `d` or `thread`, `depth draft point counterbore_d counterbore_depth countersink_d countersink_angle thread_depth`; `layout` when `at` was a row, a grid or a ring (`{"kind": "ring", "center", "radius", "count", "step", "start"}`): the same points, to pattern instead |
| `fillet`, `chamfer` | `edges` EDGES, `size` NUM or a list, `at along angle run_on between full near` |
| `offset` | `faces` [FACE], `by`, `within` (a sketch id), `down both` |
| `shell` | `open` [FACE], `wall inside except` |
| `revolve` | `sketch axis at angle` |
| `repeat`, `spin`, `mirror` | `of` [step ids], `count by at` / `count about step` / `across` |
| `split lip rib fill draft thread loft tube sweep skin sew thicken flange move delete datum tolerance sculpt` | as in the file |

- **FACE**: `{"step": "wall", "face": "top", "piece": {"shape": "whole", "name": "edge", "index": 2}, "index": 1, "near": POINT,
  "copy": [{"step": "more", "index": 1}]}` (the first copy that `more` made), `"local": true`: only `step` is always there; without `face` it means all faces of the step. `face` is the language's word
  (`top start sides side wall walls floor ...`). A sum of faces is a longer list.
- **EDGES**: `{"between": [[FACE], [FACE]], "only": ["concave"], "near": POINT}`; one entry in `between`: all its edges.

**`frame`**: `{"place": {"origin": POINT, "z": POINT, "x": POINT | null, "x_given": false}}` or `{"face": [FACE], "at": POINT, "x"}` or
`{"axis": [step ids], "at": [FACE]}`; also `"count"` for sets. The language does not state the x of a frame that has none.
Read here: for a z along an axis, the x of a face that looks that way (z +Z, -Z or -Y: x +X; +Y: -X; +X: +Y; -X: -Y). On a mirrored use it is the one of the z that the mirror
image has, not the mirrored x. For any
other z, `x` is null: do not make one up; a joint or a sketch that needs it gets a finding.

## ASSEMBLY

`{"id", "file", "title", "note", "params", "uses": [USE], "frames": [STEP], "joints": [JOINT], "findings"}`

- **USE**: `{"id": "tall_lid", "part": "lid.part@tall_lid"` or `"assembly": "hand.asm"`, `"given": {"height": 9}, "mirror": null | "yz",
  "copies": 1}` and the common fields. Several copies are written out one by one (`sets.py`): `pegs`, `pegs[1]`, `pegs[2]`,
  each with a `key` of its own and `copies` 1; a joint of a set likewise (`held`, `held[1]` ...).
- **JOINT**: `{"id", "kind": "revolute", "a": END, "b": END, "same_way": false, "limits": {"turn": [0, 90]}, "at": {"turn": 30}}`;
  the motions are `turn`, `x`, `y`, `z` (a `prismatic` has `z`); also `follows ratio per_turn pitch free close`. **END**: `{"use": "box",
  "frame": "seat"}`, `{"use": "hand", "path": ["palm"], "frame": "wrist"}`, `{"frame": "own_frame"}` or `{"world": true}`; `"nth": 2` with a frame that is several (holes, a spun one): the third.
  A joint brings the frames' points together, their x the same way, their z opposite, or the same with `same_way`.
- `placing.places(result)` gives every part of the main assembly its place as 12 numbers (the rows of a 3 x 4 matrix from the
  part's file to the design, the mirror of a mirrored use in it), `"hand.palm"` for a part in a sub-assembly, null where a frame
  needs the built part. A check of the built joints. `places(result, built)`, `hung(assembly, things, built)` and
  `Ends(assembly, things, built)`: `built(part's id, STEP)` gives the 3 rows of 4 numbers of a frame on the built part, or None. It is
  asked for a frame on a face or an axis only; its x counts for nothing: the x of the file is taken, or the one that goes with the z.
  `origin_nums(step, part)`: the frame's origin in the part as three NUMs with their formulas, or None.

## FINDING

`{"file", "line", "text", "reason", "step": id | null, "level": "refused" | "stop" | "note", "mesh": false, "meant": null | "fillet"}`.
`refused`: the whole file cannot be read. `stop`: this statement cannot be converted; the part stops before it.
`note`: worth telling, stops nothing (a `check` line, an `off` line). `line` 0 is the file as a whole (one that was left out). `reason` is
a sentence for a person.

## Example (made up)

```
partdown 2
// Fits the drawer's old rail.
part "Rail stop" {
  param wide: length = 24 in 10..40 "Width"
  sketch side on xz(-3) {
    right = path([0, 0], line([wide / 2, 0]), line([wide / 2, 5]), spline([[7, 8], [0, 9]]))
    whole = mirror(right, across: y) + right
  }
  // Goes through, so that dust falls out.
  stop = extrude(side, 6, down: true)
}
```

```json
{"id": "rail_stop.part", "file": "rail_stop.part", "title": "Rail stop", "note": "Fits the drawer's old rail.", "role": "used",
 "params": [{"id": "wide", "key": "rail_stop.part#wide", "line": 4, "kind": "length", "unit": "mm", "value": 24, "formula": null,
             "min": 10, "max": 40, "label": "Width", "let": false}],
 "steps": [
  {"op": "sketch", "id": "side", "key": "rail_stop.part#side", "title": "Side", "line": 5,
   "plane": {"on": "xz", "at": -3, "origin": [0, 3, 0], "x": [1, 0, 0], "y": [0, 0, 1], "z": [0, -1, 0]},
   "shapes": [
    {"id": "right", "kind": "path", "line": 6, "pieces": [
     {"id": "seg[0]", "kind": "line", "from": [0, 0], "to": [{"value": 12, "formula": "wide / 2"}, 0]},
     {"id": "seg[1]", "kind": "line", "from": [{"value": 12, "formula": "wide / 2"}, 0], "to": [{"value": 12, "formula": "wide / 2"}, 5]},
     {"id": "seg[2]", "kind": "spline", "points": [[{"value": 12, "formula": "wide / 2"}, 5], [7, 8], [0, 9]], "smooth": null},
     {"id": "seg[3]", "kind": "line", "from": [0, 9], "to": [0, 0], "closing": true}]},
    {"id": "whole.1", "kind": "mirror", "line": 7, "of": "right", "across": "y", "at": 0}],
   "names": {"whole": {"+": ["whole.1", "right"]}}, "area": "whole"},
  {"op": "extrude", "id": "stop", "key": "rail_stop.part#stop", "title": "Stop", "line": 10, "sketch": "side", "height": 6, "down": true,
   "note": "Goes through, so that dust falls out.", "text": "stop = extrude(side, 6, down: true)"}],
 "stop_at": null, "findings": []}
```

## The design now, for an update

`merge.compare(before, new, now)`: `before` is the plan that was imported last (kept in the design), `new` the plan of the new
text, `now` what the Builder reads from the design: `{key: {"there": true, "values": {path: NUM or POINT}, "off": false,
"stood_on_by": ["Fillet 3"]}}` for each mark. What the Builder cannot read back it leaves out: that counts as unchanged.

- `path` is the place of the number in the step: `"height"`, `"shapes.right.pieces.2.points.1"`, `"shapes.rim.d"`, `"plane.at"`, for a PARAM
  `"value"`. `merge.values_of(step)` lists all of a step, each once (the end of a line, not also the start of the next one; a point of a
  spline from its second one on). Ids have dots as well: `merge.shape_of(path, step)` gives `("whole.1", ["at"])`.
- `now` may give bare numbers. A number with a formula is expected to be worth what the formula gives **with the design's own
  params**, so a param that a person changed is one change, not one for each thing that follows from it.
- `stood_on_by`: a name for what was made by hand, the key for what was imported (that holds nothing back when it goes as well).
- For the texts of a part (`title color material designation`) the key is the part's id.

The answer is a list of changes in the order of the timeline (what goes: take it out last first), each
`{"do", "key", "path", "before", "new", "now", "after": key | null, "file", "line", "say": "a sentence"}`:

| `do` | What it means |
|---|---|
| `set` | Only the file changed it: put `new` there. `path` is a number's place, or `off note label kind min max color ...` |
| `keep` | Only a person changed it (or took it out: `path` null): leave it, and say so |
| `conflict` | Both did, to different things: a person decides between `new` and `now`. `path` null: they took it out |
| `add` | A new line; `after` is the key above it. A whole part comes as one change with the part's id |
| `remove` | The line is gone |
| `remake` | More than numbers changed; `what` names it, `stands` what stands on it. The `keep` and `conflict` of its numbers follow |
| `move` | It stands elsewhere in the order, below `after` |
| `blocked` | Not possible: something stands on it (`stands`), or the new line cannot be converted. It stays as it is |
