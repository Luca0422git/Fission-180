# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's documentation for AI models as a searchable library (Luca, 2026-10-21: "give
all the tools possible, with absolutely all the documentation available": a model that can
look through more documentation works better in Fission 180).

What is in the library:
  * every document under the docs root (<Mod>/Fission180/docs/ai, or $FISSION180_AI_DOCS): the
    handbook, the selector cookbook, the recipes, one reference page per tool (generated from
    the catalogue by tool_docs.py), the index of the golden models and a copy of Fission 180's
    own user documentation (user/: the cheat sheet, known issues, the Fusion parity specs);
  * the golden models (<Mod>/Fission180/Fission180Tests/golden/models, or
    $FISSION180_GOLDEN_MODELS): about 450 small designs in the design-step language, each with
    analytic measurements, looked up as examples.

What it answers (the tools docs_search, docs_read and examples_search, the MCP resources of
mcp_resources.py and the in-app assistant's system prompt all use it):
  * search(): keyword search ranked with BM25 (the ranking search engines use: rare words
    count more, long sections do not win by being long; headings and titles weigh more)
    over every section of every document, with a snippet and the section's anchor;
  * read(): a document, or one section of it by anchor, cut into pages for long ones;
  * examples(): recipes and golden models by words, tool, design-step op or tag;
  * prompt_index(): a short list of the documents for a system prompt (the documents
    themselves are fetched with the tools, never pasted into the prompt);
  * export_text(): every document in one Markdown file, for AI apps that load files
    (Claude Desktop projects and the like).

Recipes and handbook pages contain tool calls in fenced blocks marked "fission180-calls":
call_blocks() reads them; Fission180Tests/headless/docs_runner.py runs every block in real
FreeCAD, so every example in the documentation is known to work.

Pure Python: no FreeCAD, no Qt (the MCP server an AI app starts imports it).
"""

import json
import math
import os
import re
import sys

ENV_DOCS = "FISSION180_AI_DOCS"
ENV_GOLDEN = "FISSION180_GOLDEN_MODELS"
DOC_TYPES = {".md": "text/markdown", ".txt": "text/plain", ".json": "application/json"}
MAX_DOC_BYTES = 2 * 1024 * 1024
PAGE_CHARS = 7000  # one page of docs_read; the first has the list of sections after it
USER_PAGE = 5500  # of a document written for people (user/): long tables, read for one row
DOCS_URI = "fission180://docs/"
GOLDEN_URI = "fission180://examples/golden/"
TOOLS_URI = "fission180://tools/"  # the tools' MCP resources (mcp_resources.py)
CALLS_TAG = "fission180-calls"  # the fence info word of a block of tool calls

# The order the hand-written documents come in (the export, the prompt index); any other
# document follows in path order.
ORDER = (
    "README.md",
    "handbook.md",
    "concepts.md",
    "sketches.md",
    "selectors.md",
    "checking.md",
    "troubleshooting.md",
    "recipes/index.md",
)


def module_root():
    """<Mod>/Fission180 (the folder that holds the fission180 package): in the source tree, an
    install and the Claude extension (where it is the extension's server/ folder)."""
    here = os.path.dirname(os.path.abspath(__file__))  # <Mod>/Fission180/fission180/ai
    return os.path.dirname(os.path.dirname(here))


def docs_root():
    env = os.environ.get(ENV_DOCS)
    if env:
        return os.path.abspath(env)
    return os.path.join(module_root(), "docs", "ai")


def golden_root():
    env = os.environ.get(ENV_GOLDEN)
    if env:
        return os.path.abspath(env)
    return os.path.join(module_root(), "Fission180Tests", "golden", "models")


# -- Markdown -------------------------------------------------------------------------------------
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_ANCHOR_TAG = re.compile(r'^\s*<a id="([^"]+)"></a>\s*$')
_FENCE = re.compile(r"^\s*(```+|~~~+)(.*)$")


def slug(text):
    """GitHub's anchor for a heading: lower case, punctuation dropped, spaces to -."""
    text = re.sub(r"[^\w\- ]", "", text.lower(), flags=re.UNICODE)
    return text.strip().replace(" ", "-")


def sections(text):
    """The sections of a Markdown text: [{level, title, anchor, aliases, start, end, body_end}]
    with line numbers (start: the heading line, end: before the next heading of the same or
    a higher level, body_end: before the next heading of any level). Lines in code fences are
    never headings. The text before the first heading is a section of level 0 ("top")."""
    lines = text.split("\n")
    found = [{"level": 0, "title": "", "anchor": "top", "aliases": [], "start": 0}]
    fence = None
    pending_alias = []
    seen = {"top": 1}
    for number, line in enumerate(lines):
        match = _FENCE.match(line)
        if match:
            mark = match.group(1)[0]
            if fence is None:
                fence = mark
            elif fence == mark:
                fence = None
            continue
        if fence is not None:
            continue
        tag = _ANCHOR_TAG.match(line)
        if tag:
            pending_alias.append(tag.group(1))
            continue
        head = _HEADING.match(line)
        if not head:
            if line.strip():
                pending_alias = []
            continue
        title = head.group(2).strip()
        anchor = slug(title) or "section"
        if anchor in seen:
            seen[anchor] += 1
            anchor = "%s-%d" % (anchor, seen[anchor] - 1)
        else:
            seen[anchor] = 1
        found.append(
            {
                "level": len(head.group(1)),
                "title": title,
                "anchor": anchor,
                "aliases": list(pending_alias),
                "start": number,
            }
        )
        pending_alias = []
    for i, sec in enumerate(found):
        later = found[i + 1 :]
        sec["body_end"] = later[0]["start"] if later else len(lines)
        end = len(lines)
        for other in later:
            if sec["level"] and other["level"] <= sec["level"]:
                end = other["start"]
                break
        sec["end"] = end if sec["level"] else sec["body_end"]
    if found[0]["body_end"] == 0 or not "\n".join(lines[: found[0]["body_end"]]).strip():
        found = found[1:]
    return found


def title_of_text(text, fallback):
    for line in text.split("\n")[:40]:
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


def call_blocks(text):
    """The tool-call blocks of a document: [(line number, [call, ...])] where each call is
    {"tool", "args", "expect"?}. A block is a fenced block whose info string has
    "fission180-calls"; its content is a JSON list of calls. ValueError names a bad block."""
    blocks = []
    lines = text.split("\n")
    inside = None
    other = None  # the mark of another fenced block being skipped (its content is not ours)
    for number, line in enumerate(lines):
        match = _FENCE.match(line)
        if other is not None:
            if match and match.group(1)[0] == other and not match.group(2).strip():
                other = None
            continue
        if inside is None:
            if match and CALLS_TAG in match.group(2).split():
                inside = (number, match.group(1), [])
            elif match:
                other = match.group(1)[0]
            continue
        if match and match.group(1)[0] == inside[1][0] and not match.group(2).strip():
            start, _mark, body = inside
            try:
                calls = json.loads("\n".join(body))
            except ValueError as exc:
                raise ValueError("the block at line %d is not JSON: %s" % (start + 1, exc))
            if not isinstance(calls, list) or not all(
                isinstance(c, dict) and isinstance(c.get("tool"), str) for c in calls
            ):
                raise ValueError(
                    'the block at line %d must be a list of {"tool", "args"}' % (start + 1)
                )
            blocks.append((start + 1, calls))
            inside = None
            continue
        inside[2].append(line)
    if inside is not None:
        raise ValueError("the block at line %d is not closed" % (inside[0] + 1))
    return blocks


CODE_WEIGHT = 0.25  # words in code blocks (calls, recorded answers) count a quarter
LOW_WEIGHT = 0.3  # and the words of sections that only point elsewhere
LOW_RANK = 0.6  # and such a section's score: with every word lighter it also counts as a
# shorter one, which BM25 rewards, so lighter words alone hardly put it further down
LOW_SECTIONS = ("see also", "contents")
REPEATED = 3  # a section found word for word in this many documents is indexed once
USER_WEIGHT = 0.6  # the words of user/ (Luca's documents, about the dialogs)


def _section_key(sec, lines):
    """What makes two sections the same: their title and their text (not the heading line)."""
    first = sec["start"] + (1 if sec["level"] else 0)
    text = " ".join("\n".join(lines[first : sec["body_end"]]).split())
    return (sec["title"].lower(), text)


def split_code(text):
    """(the prose of a Markdown text, the content of its fenced code blocks)."""
    prose, code = [], []
    fence = None
    for line in text.split("\n"):
        match = _FENCE.match(line)
        if match:
            mark = match.group(1)[0]
            if fence is None:
                fence = mark
            elif fence == mark:
                fence = None
            continue
        (code if fence is not None else prose).append(line)
    return "\n".join(prose), "\n".join(code)


# -- words ----------------------------------------------------------------------------------------
_WORD = re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)*")
STOP = frozenset(
    "a an and are as at be by can do does for from has have how i if in into is it its me my "
    "of on or so than that the then there this to was what when where which while who why "
    "will with you your".split()
)


def stem(word):
    """A very small English stemmer: holes -> hole, sketches -> sketch, rounded -> round."""
    if word.isdigit() or len(word) <= 3:
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("ches", "shes", "sses", "xes")):
        return word[:-2]
    if word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    if word.endswith("ing") and len(word) > 5:
        return word[:-3]
    if word.endswith("ed") and len(word) > 4:
        return word[:-2]
    return word


# word as written -> its search words, each one string shared by the whole index: the index
# held 212,204 word entries as 191,275 separate copies of 11,114 words, about 6.6 MB more
# (efficiency sweep S02-10). Bounded: past MEMO_MAX words (searches add theirs) new words
# are worked out each time as before.
_MEMO = {}
MEMO_MAX = 50000


def _search_words(word):
    """words() of one word as written (lower case, as _WORD finds it), a tuple."""
    found = _MEMO.get(word)
    if found is not None:
        return found
    out = []
    if word not in STOP:
        out.append(stem(word) if "_" not in word else word)
        if "_" in word:
            out.extend(stem(p) for p in word.split("_") if p and p not in STOP)
    found = tuple(sys.intern(w) for w in out)
    if len(_MEMO) < MEMO_MAX:
        _MEMO[word] = found
    return found


def words(text):
    """The search words of a text: lower case, stemmed, stop words dropped; snake_case names
    count as themselves and as their parts (fillet_sets -> fillet_sets, fillet, set)."""
    out = []
    for word in _WORD.findall(text.lower()):
        out.extend(_search_words(word))
    return out


# -- the library ----------------------------------------------------------------------------------
class Doc:
    def __init__(self, rel, full):
        self.rel = rel
        self.full = full
        self.kind = DOC_TYPES[os.path.splitext(rel)[1].lower()]
        self._text = None

    @property
    def text(self):
        if self._text is None:
            if os.path.getsize(self.full) > MAX_DOC_BYTES:
                self._text = "(This document is too big to read: %d bytes.)" % os.path.getsize(
                    self.full
                )
            else:
                with open(self.full, encoding="utf-8") as handle:
                    self._text = handle.read()
        return self._text

    @property
    def title(self):
        fallback = os.path.splitext(os.path.basename(self.rel))[0]
        if self.kind != "text/markdown":
            return fallback
        return title_of_text(self.text, fallback)

    @property
    def uri(self):
        return DOCS_URI + self.rel


def doc_files(root=None):
    """[(relative path with /, absolute path)] of the documents, sorted. Hidden files and
    folders starting with . or _ are left out."""
    root = root or docs_root()
    found = []
    if not os.path.isdir(root):
        return found
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith((".", "_")))
        for name in sorted(files):
            if name.startswith(".") or os.path.splitext(name)[1].lower() not in DOC_TYPES:
                continue
            full = os.path.join(folder, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            found.append((rel, full))
    return sorted(found, key=lambda item: _order_key(item[0]))


def _order_key(rel):
    if rel in ORDER:
        return (0, ORDER.index(rel), rel)
    group = 1
    if rel.startswith("recipes/"):
        group = 2
    elif rel == "tools.md" or rel.startswith("reference/"):
        group = 3
    elif rel.startswith("examples/"):
        group = 4
    elif rel.startswith("user/"):
        group = 5
    return (group, 0, rel)


def golden_models(root=None):
    """[{id, title, tags, ops, note, path}] of the golden models, sorted by id."""
    root = root or golden_root()
    out = []
    if not os.path.isdir(root):
        return out
    for name in sorted(os.listdir(root)):
        if not name.endswith(".json") or name.startswith("."):
            continue
        path = os.path.join(root, name)
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            continue
        steps = data.get("steps") if isinstance(data.get("steps"), list) else []
        ops = []
        for step in steps:
            op = step.get("op") if isinstance(step, dict) else None
            if isinstance(op, str) and op not in ops:
                ops.append(op)
        expect = data.get("expect") if isinstance(data.get("expect"), dict) else {}
        out.append(
            {
                "id": data.get("id") or name[:-5],
                "title": str(data.get("title", "")),
                "tags": [str(t) for t in data.get("tags", []) if isinstance(t, str)],
                "ops": ops,
                "steps": len(steps),
                "note": str(expect.get("note", "")),
                "xfail": bool(data.get("xfail")),
                "path": path,
            }
        )
    return out


def op_tools():
    """{op: [tool names that build it]} from the catalogue."""
    from . import catalog

    out = {}
    for entry in catalog.TOOLS:
        for op in entry["ops"]:
            out.setdefault(op, []).append(entry["name"])
    return out


class _Unit:
    """One searchable piece: a section of a document, or one example."""

    __slots__ = ("doc", "anchor", "title", "level", "body", "terms", "length", "extra", "rank")

    def __init__(self, doc, anchor, title, level, body, weighted, extra=None, rank=1.0):
        self.doc = doc
        self.anchor = anchor
        self.title = title
        self.level = level
        self.body = body
        self.extra = extra or {}
        self.rank = rank  # its score is multiplied by this
        counts = {}
        for word, weight in weighted:
            counts[word] = counts.get(word, 0) + weight
        self.terms = counts
        self.length = sum(counts.values()) or 1


class _Index:
    """BM25 over units (k1 1.2, b 0.75: the usual values)."""

    K1 = 1.2
    B = 0.75

    def __init__(self, units):
        self.units = units
        self.df = {}
        for unit in units:
            for word in unit.terms:
                self.df[word] = self.df.get(word, 0) + 1
        self.avg = (sum(u.length for u in units) / len(units)) if units else 1.0

    def scores(self, query_words):
        n = len(self.units)
        wanted = []
        for word in query_words:
            if word not in wanted:
                wanted.append(word)
        out = []
        for unit in self.units:
            score = 0.0
            for word in wanted:
                tf = unit.terms.get(word)
                if not tf:
                    continue
                df = self.df.get(word, 0)
                idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
                norm = tf + self.K1 * (1 - self.B + self.B * unit.length / self.avg)
                score += idf * tf * (self.K1 + 1) / norm
            if score > 0:
                out.append((score * unit.rank, unit))
        out.sort(key=lambda item: (-item[0], item[1].doc, item[1].anchor))
        return out


_CACHE = {}


def _signature(root, golden):
    parts = []
    for rel, full in doc_files(root):
        try:
            stat = os.stat(full)
        except OSError:
            continue
        parts.append((rel, stat.st_mtime_ns, stat.st_size))
    try:
        parts.append(("golden", os.stat(golden).st_mtime_ns if os.path.isdir(golden) else 0))
    except OSError:
        pass
    return tuple(parts)


class Library:
    """The documents and examples of one docs root (and golden models folder)."""

    def __init__(self, root=None, golden=None):
        self.root = os.path.abspath(root or docs_root())
        self.golden = os.path.abspath(golden or golden_root())
        self.docs = [Doc(rel, full) for rel, full in doc_files(self.root)]
        self.by_rel = {d.rel: d for d in self.docs}
        self._sections = {}
        self._doc_index = None
        self._examples = None
        self._example_index = None

    # documents
    def doc(self, rel):
        return self.by_rel.get(rel)

    def sections_of(self, rel):
        if rel not in self._sections:
            doc = self.by_rel[rel]
            self._sections[rel] = sections(doc.text) if doc.kind == "text/markdown" else []
        return self._sections[rel]

    def find_section(self, rel, anchor):
        for sec in self.sections_of(rel):
            if anchor == sec["anchor"] or anchor in sec["aliases"]:
                return sec
        return None

    def anchors(self, rel):
        out = set()
        for sec in self.sections_of(rel):
            out.add(sec["anchor"])
            out.update(sec["aliases"])
        return out

    def doc_index(self):
        if self._doc_index is None:
            units = []
            seen = set()
            repeated = self._repeated_sections()
            for doc in self.docs:
                lines = doc.text.split("\n")
                head = words(doc.title) + words(doc.rel.replace("/", " ").replace("-", " "))
                secs = self.sections_of(doc.rel) or [
                    {
                        "level": 0,
                        "title": doc.title,
                        "anchor": "top",
                        "aliases": [],
                        "start": 0,
                        "body_end": len(lines),
                    }
                ]
                for sec in secs:
                    body = "\n".join(lines[sec["start"] : sec["body_end"]])
                    key = _section_key(sec, lines)
                    if key in repeated:
                        # the same section on many pages (every reference page's Answer):
                        # indexed once and weighted down, so it does not fill the results
                        # for its words ahead of the page that explains them
                        if key in seen:
                            continue
                        seen.add(key)
                    # Luca's documents (user/) describe the dialogs: the AI's own pages first
                    scale = USER_WEIGHT if doc.rel.startswith("user/") else 1.0
                    weighted = [(w, 3 * scale) for w in words(sec["title"])]
                    weighted += [(w, scale) for w in head]
                    prose, code = split_code(body)
                    low = sec["title"].lower() in LOW_SECTIONS or key in repeated
                    weighted += [(w, (LOW_WEIGHT if low else 1) * scale) for w in words(prose)]
                    weighted += [(w, CODE_WEIGHT * scale) for w in words(code)]
                    units.append(
                        _Unit(
                            doc.rel, sec["anchor"], sec["title"], sec["level"], body, weighted,
                            rank=LOW_RANK if low else 1.0,
                        )
                    )
            self._doc_index = _Index(units)
        return self._doc_index

    def _repeated_sections(self):
        """The keys (_section_key) of sections that several documents have word for word."""
        count = {}
        for doc in self.docs:
            lines = doc.text.split("\n")
            for sec in self.sections_of(doc.rel):
                key = _section_key(sec, lines)
                count[key] = count.get(key, 0) + 1
        return {k for k, n in count.items() if n >= REPEATED and k[1]}

    # examples
    def examples(self):
        if self._examples is None:
            found = []
            tools_of = op_tools()
            for model in golden_models(self.golden):
                tools = []
                for op in model["ops"]:
                    for name in tools_of.get(op, []):
                        if name not in tools:
                            tools.append(name)
                found.append(
                    {
                        "kind": "golden",
                        "id": model["id"],
                        "title": model["title"],
                        "tags": model["tags"],
                        "ops": model["ops"],
                        "tools": tools,
                        "note": model["note"],
                        "known_gap": model["xfail"],
                        "uri": GOLDEN_URI + model["id"],
                        "_path": model["path"],
                    }
                )
            for doc in self.docs:
                if not doc.rel.startswith("recipes/") or doc.rel == "recipes/index.md":
                    continue
                if doc.kind != "text/markdown":
                    continue
                try:
                    blocks = call_blocks(doc.text)
                except ValueError:
                    blocks = []
                tools = []
                for _line, calls in blocks:
                    for call in calls:
                        inside = [s.get("tool") for s in (call.get("args") or {}).get("steps", [])
                                  if isinstance(s, dict)] if call["tool"] == "run_steps" else []  # fmt: skip
                        for name in [call["tool"]] + inside:
                            if name and name not in tools:
                                tools.append(name)
                tags = []
                summary = ""
                for part in doc.text.split("\n\n"):  # (the first paragraph says what it is)
                    line = " ".join(part.split())
                    if line.lower().startswith("tags:"):
                        tags = [t.strip() for t in line[5:].split(",") if t.strip()]
                    elif not summary and line and not line.startswith(("#", "<!--")):
                        summary = line
                found.append(
                    {
                        "kind": "recipe",
                        "id": os.path.splitext(os.path.basename(doc.rel))[0],
                        "title": doc.title,
                        "tags": tags,
                        "ops": [],
                        "tools": tools,
                        "note": summary,
                        "calls": sum(len(c) for _l, c in blocks),
                        "uri": doc.uri,
                    }
                )
            self._examples = found
        return self._examples

    def example_index(self):
        if self._example_index is None:
            units = []
            for ex in self.examples():
                weighted = [(w, 3) for w in words(ex["title"] + " " + ex["id"].replace("_", " "))]
                weighted += [(w, 2) for w in words(" ".join(ex["tags"]))]
                weighted += [(w, 1) for w in words(" ".join(ex["ops"] + ex["tools"]))]
                weighted += [(w, 1) for w in words(ex["note"])]
                if ex["kind"] == "recipe":
                    weighted += [(w, 1) for w in words("recipe step by step tool calls")]
                # (a recipe is what an AI can copy; a golden model proves one feature)
                rank = 1.0 if ex["kind"] == "recipe" else 0.5
                units.append(_Unit(ex["uri"], "", ex["title"], 0, ex["note"], weighted, ex, rank))
            self._example_index = _Index(units)
        return self._example_index


def library(root=None, golden=None):
    """The library for these folders, built once and again when a file changes."""
    root = os.path.abspath(root or docs_root())
    golden = os.path.abspath(golden or golden_root())
    key = (root, golden)
    sig = _signature(root, golden)
    cached = _CACHE.get(key)
    if cached is None or cached[0] != sig:
        cached = (sig, Library(root, golden))
        _CACHE[key] = cached
    return cached[1]


# -- answers --------------------------------------------------------------------------------------
def snippet(body, query_words, width=30):
    """About `width` words of body around the most query words (Markdown marks kept)."""
    tokens = body.split()
    if not tokens:
        return ""
    wanted = set(query_words)
    hits = [1 if wanted & set(words(t)) else 0 for t in tokens]
    best, best_at, run = -1, 0, 0
    for i in range(len(tokens)):
        run += hits[i]
        if i >= width:
            run -= hits[i - width]
        if run > best:
            best, best_at = run, max(0, i - width + 1)
    start = max(0, best_at - 4) if best > 0 else 0
    piece = tokens[start : start + width]
    text = " ".join(piece)
    if start > 0:
        text = "... " + text
    if start + width < len(tokens):
        text += " ..."
    return text


def search(query, limit=8, scope="all", per_doc=3, lib=None):
    """docs_search: the sections that best match the query. scope: all, or a folder of the
    docs root ("recipes", "reference", "user", "examples") or a file ("handbook.md").
    Returns {query, results: [{uri, path, anchor, document, section, score, snippet}],
    total}."""
    lib = lib or library()
    scope = known_scope(scope, lib)
    query_words = words(query or "")
    index = lib.doc_index()
    results = []
    per = {}
    total = 0
    for score, unit in index.scores(query_words):
        if scope != "all":
            folder = scope.rstrip("/") + "/"
            if unit.doc != scope and not unit.doc.startswith(folder):
                continue
        total += 1
        if per.get(unit.doc, 0) >= per_doc or len(results) >= limit:
            continue
        per[unit.doc] = per.get(unit.doc, 0) + 1
        doc = lib.doc(unit.doc)
        anchor = "" if unit.anchor == "top" else "#" + unit.anchor
        body = unit.body
        if unit.level:
            body = body.split("\n", 1)[1] if "\n" in body else ""
        body = _COMMENT.sub("", body)
        body = _FENCED.sub("", body) if _FENCED.sub("", body).strip() else body
        results.append(
            {
                "uri": doc.uri + anchor,
                "path": unit.doc,
                "anchor": unit.anchor,
                "document": doc.title,
                "section": unit.title or doc.title,
                "score": round(score, 3),
                "snippet": snippet(body, query_words),
            }
        )
    return {"query": query, "results": results, "total": total}


class UnknownScope(ValueError):
    """docs_search was given a scope that is no folder or document of the docs root."""


def known_scope(scope, lib):
    """The scope as search() uses it: "all", a folder ("recipes") or a document
    ("handbook.md"; "handbook" is taken for it). UnknownScope for anything else."""
    scope = (scope or "all").strip().strip("/") or "all"
    if scope == "all":
        return scope
    rels = [d.rel for d in lib.docs]
    if scope in rels or any(r.startswith(scope + "/") for r in rels):
        return scope
    if scope + ".md" in rels:
        return scope + ".md"
    folders = sorted({r.split("/", 1)[0] for r in rels if "/" in r})
    raise UnknownScope(
        "%r is not a folder or document of the documentation: give all, a folder (%s) or a "
        "document such as handbook.md (docs_read with path index lists them)."
        % (scope, ", ".join(folders))
    )


def parse_target(target):
    """A docs_read target -> ("doc", relative path, anchor) or ("golden", id, "").
    Accepts fission180://docs/<path>[#anchor], fission180://examples/golden/<id>, a path under the
    docs root ("recipes/bracket.md#holes") or golden/<id>."""
    if not isinstance(target, str) or not target.strip():
        return None
    text = target.strip()
    if text.startswith(GOLDEN_URI):
        return ("golden", text[len(GOLDEN_URI) :].strip("/"), "")
    if text.startswith("golden/"):
        return ("golden", text[len("golden/") :].replace(".json", "").strip("/"), "")
    if text.startswith(DOCS_URI):
        text = text[len(DOCS_URI) :]
    elif text.startswith(TOOLS_URI):  # a tool's MCP resource: its reference page
        name, _sep, anchor = text[len(TOOLS_URI) :].partition("#")
        return ("doc", "reference/%s.md" % name.strip("/"), anchor.strip())
    elif text.rstrip("/") == "fission180://tools":
        return ("doc", "tools.md", "")
    elif text.startswith("fission180://handbook"):  # every document in one file: the list
        return ("doc", "index", "")
    elif text.startswith("fission180://"):
        return None
    rel, _sep, anchor = text.partition("#")
    return ("doc", rel.strip().lstrip("./"), anchor.strip())


def safe_rel(rel, root):
    """The absolute path of a document inside root, or None (no .., no hidden parts)."""
    root = os.path.realpath(root)
    if not rel or rel.startswith(("/", "\\")) or "\\" in rel or ":" in rel:
        return None
    parts = rel.split("/")
    if any(p in ("", ".", "..") or p.startswith(".") for p in parts):
        return None
    full = os.path.realpath(os.path.join(root, *parts))
    if not full.startswith(root + os.sep) or not os.path.isfile(full):
        return None
    if os.path.splitext(full)[1].lower() not in DOC_TYPES:
        return None
    return full


class NotFound(Exception):
    """docs_read was given something that is not there; the message says what is."""


_FOR_US = ("proof", "tests", "test")  # (table columns with the names of our checks)


_ABOUT_EXPECT = re.compile(r"(?:(?<=[.:)])\s+|(?<=\n))[^.`]*`expect`[^.]*\.")  # (its sentence)


_TOOL_LINK = re.compile(r"\[`?(\w+)`?\]\(fission180://docs/reference/\1\.md\)")
_DOC_LINK = re.compile(r"\[([^\]\n]+)\]\(fission180://docs/([^)\s]+)\)")
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_FENCED = re.compile(r"^```.*?^```[^\n]*$", re.S | re.M)


def _calls_only(text):
    """The text with its blocks of calls written as the calls alone, one per line: "expect" is
    for our tests (a third of a recipe)."""
    lines, out, block = text.split("\n"), [], None
    for line in lines:
        fence = _FENCE.match(line)
        if block is None:
            out.append(line)
            if fence and CALLS_TAG in fence.group(2).split():
                block = []
            continue
        if not (fence and not fence.group(2).strip()):
            block.append(line)
            continue
        try:
            calls = json.loads("\n".join(block))
            rows = [_call_text({k: v for k, v in c.items() if k != "expect"}) for c in calls]
            out += ["[%s]" % ",\n".join(rows)]
        except (ValueError, AttributeError):
            out += block  # (as it is written: a test names the broken block)
        out.append(line)
        block = None
    return "\n".join(out + (block or []))


def _call_text(call):
    args = call.get("args") or {}
    if call.get("tool") != "run_steps" or not isinstance(args.get("steps"), list):
        return _compact(call)
    steps = ",\n  ".join(_compact(step) for step in args["steps"])
    rest = {k: v for k, v in args.items() if k != "steps"}
    head = _compact({"tool": "run_steps", "args": rest})[:-2] + ("," if rest else "")
    return '%s"steps":[\n  %s]}}' % (head, steps)


def served(text):
    """A document as an AI reads it: its calls without what our tests expect of them, without
    the comment that says how the page is made, and without the column of the checks that
    prove a row (blind round 2: a table of 8,700 characters, a third of it names of tests)."""
    text = _ABOUT_EXPECT.sub("", _calls_only(text))
    text = _TOOL_LINK.sub(r"\1", text)
    text = _DOC_LINK.sub(r"\1 (\2)", text)
    lines, cut, fenced = [], None, False
    for line in text.split("\n"):
        if _FENCE.match(line):
            fenced = not fenced
        if not fenced and line.startswith("<!--") and line.rstrip().endswith("-->"):
            continue
        if fenced or not line.startswith("|"):
            cut = None
            lines.append(line)
            continue
        cells = re.split(r"(?<!\\)\|", line.strip().strip("|"))
        if cut is None:  # (the table's head)
            cut = [i for i, cell in enumerate(cells) if cell.strip().lower() in _FOR_US]
        if cut:
            line = "|%s|" % "|".join(c for i, c in enumerate(cells) if i not in cut)
        lines.append(line)
    return "\n".join(lines).strip("\n")


def _pages(text, size):
    """The text cut into pages of at most `size` characters, at line ends."""
    if len(text) <= size:
        return [text]
    pages, current, length = [], [], 0
    for line in text.split("\n"):
        while len(line) > size:  # (a single very long line)
            if current:
                pages.append("\n".join(current))
                current, length = [], 0
            pages.append(line[:size])
            line = line[size:]
        if length + len(line) + 1 > size and current:
            pages.append("\n".join(current))
            current, length = [], 0
        current.append(line)
        length += len(line) + 1
    if current:
        pages.append("\n".join(current))
    return pages


def _close_names(name, choices, n=5):
    import difflib

    return difflib.get_close_matches(name, list(choices), n=n, cutoff=0.4)


def read(target, page=1, page_chars=None, toc=None, lib=None):
    """docs_read: {uri, title, section, page, pages, text, sections?}. A section (an anchor
    after #) is that heading and everything under it. Raises NotFound with a sentence that
    names what exists."""
    lib = lib or library()
    parsed = parse_target(target)
    if parsed is None:
        raise NotFound(
            "%r is not a document: give a path such as handbook.md or recipes/bracket.md "
            "(docs_search finds them), a URI fission180://docs/<path>, or "
            "fission180://examples/golden/<id>." % (target,)
        )
    kind, rel, anchor = parsed
    page_chars = page_chars or (USER_PAGE if str(rel).startswith("user/") else PAGE_CHARS)
    if kind == "doc" and rel in ("index", "index.md") and lib.doc(rel) is None:
        text = index_text(lib)
        pages = _pages(text, page_chars)
        page = min(max(1, int(page)), len(pages))
        return {
            "uri": DOCS_URI + "index",
            "title": "Fission 180 documentation for AI models",
            "section": "",
            "page": page,
            "pages": len(pages),
            "text": pages[page - 1],
        }
    if kind == "golden":
        models = {m["id"]: m for m in golden_models(lib.golden)}
        model = models.get(rel)
        if model is None:
            near = _close_names(rel, models)
            raise NotFound(
                "There is no golden model %r.%s examples_search finds them."
                % (rel, " Close: %s." % ", ".join(near) if near else "")
            )
        with open(model["path"], encoding="utf-8") as handle:
            data = json.load(handle)
        tools_of = op_tools()
        made_by = {op: tools_of.get(op, []) for op in model["ops"]}
        head = (
            "Golden model %s: %s. Its steps are Fission 180's design-step language (what the AI "
            "tools build), not tool calls; the tools that build each op: %s. expect holds the "
            "measurements the finished part has (expect.note says where they come from)."
            % (
                model["id"],
                model["title"],
                "; ".join(
                    "%s: %s" % (op, ", ".join(t) or "(a test helper, no tool)")
                    for op, t in made_by.items()
                ),
            )
        )
        text = head + "\n" + _compact(data)
        pages = _pages(text, page_chars)
        page = min(max(1, int(page)), len(pages))
        return {
            "uri": GOLDEN_URI + model["id"],
            "title": model["title"],
            "section": "",
            "page": page,
            "pages": len(pages),
            "text": pages[page - 1],
        }
    doc = lib.doc(rel)
    if doc is None or safe_rel(rel, lib.root) is None:
        near = _close_names(rel, lib.by_rel)
        raise NotFound(
            "There is no document %r.%s docs_search finds documents; fission180://docs/index "
            "lists them all." % (rel, " Close: %s." % ", ".join(near) if near else "")
        )
    text = doc.text
    section_title = ""
    if anchor:
        sec = lib.find_section(rel, anchor)
        if sec is None:
            near = _close_names(anchor, lib.anchors(rel))
            raise NotFound(
                "%s has no section #%s.%s Read it without # to see its sections."
                % (rel, anchor, " Close: %s." % ", ".join("#" + n for n in near) if near else "")
            )
        lines = text.split("\n")
        text = "\n".join(lines[sec["start"] : sec["end"]]).strip("\n")
        section_title = sec["title"]
    pages = _pages(served(text), page_chars)
    page = min(max(1, int(page)), len(pages))
    out = {
        "uri": doc.uri + ("#" + anchor if anchor else ""),
        "title": doc.title,
        "section": section_title,
        "page": page,
        "pages": len(pages),
        "text": pages[page - 1],
    }
    if toc or (toc is None and not anchor and page == 1 and len(pages) > 1):
        out["sections"] = [
            {"anchor": s["anchor"], "title": s["title"], "level": s["level"]}
            for s in lib.sections_of(rel)
            if s["level"]
        ][:300]
    return out


def index_text(lib=None):
    """Every document with its title, as a Markdown list."""
    lib = lib or library()
    lines = ["# Fission 180 documentation for AI models", ""]
    for doc in lib.docs:
        lines.append("- %s: %s" % (doc.rel, doc.title))
    count = len(golden_models(lib.golden))
    if count:
        lines += [
            "",
            "Golden models: %d, read as golden/<id> (examples/golden-models.md lists them by "
            "feature)." % count,
        ]
    return "\n".join(lines) + "\n"


def examples(query="", tool=None, op=None, tag=None, kind="all", limit=3, lib=None):
    """examples_search: recipes (tested tool-call sequences) and golden models (design-step
    lists with measured results) that match. Returns {results: [...], total}."""
    lib = lib or library()
    pool = lib.examples()

    def keep(ex):
        if kind not in (None, "", "all") and ex["kind"] != kind:
            return False
        if tool and tool not in ex["tools"]:
            return False
        if op and op not in ex["ops"]:
            return False
        if tag and tag.lower() not in [t.lower() for t in ex["tags"]]:
            return False
        return True

    query_words = words(query or "")
    if query_words:
        ranked = [
            (score, unit.extra)
            for score, unit in lib.example_index().scores(query_words)
            if keep(unit.extra)
        ]
    else:
        ranked = [
            (0.0, ex)
            for ex in sorted(pool, key=lambda e: (e["kind"] != "recipe", e["id"]))
            if keep(ex)
        ]
    results = []
    for score, ex in ranked[: max(1, int(limit))]:
        row = {k: v for k, v in ex.items() if not k.startswith("_")}
        if query_words:
            row["score"] = round(score, 3)
        if len(row.get("note", "")) > 300:
            row["note"] = row["note"][:297] + "..."
        results.append(row)
    return {"results": results, "total": len(ranked)}


# -- for prompts and files ------------------------------------------------------------------------
def prompt_index(lib=None, max_chars=3000):
    """A short list of the documentation for a system prompt: what to read when."""
    lib = lib or library()
    if not lib.docs:
        return ""
    lines = [
        "Fission 180's documentation for you (search it with docs_search, read a document or one "
        "section with docs_read, find tested examples with examples_search; read a tool's "
        "reference page before using its less common options):"
    ]
    recipes, reference, user, other = [], 0, 0, []
    for doc in lib.docs:
        if doc.rel.startswith("recipes/") and doc.rel != "recipes/index.md":
            recipes.append(os.path.splitext(os.path.basename(doc.rel))[0])
        elif doc.rel.startswith("reference/"):
            reference += 1
        elif doc.rel.startswith("user/"):
            user += 1
        else:
            other.append("- %s: %s" % (doc.rel, doc.title))
    lines += other
    if recipes:
        lines.append("- recipes/<name>.md, tested step-by-step tool calls: %s" % ", ".join(recipes))
    if reference:
        lines.append(
            "- reference/<tool>.md: one page per tool (%d): every argument, the errors and a "
            "complete example call with its real answer" % reference
        )
    if user:
        lines.append(
            "- user/...: the documentation for people (%d documents: cheat sheet, "
            "known issues, feature outline, one Fusion parity spec per feature)" % user
        )
    text = "\n".join(lines)
    if len(text) > max_chars:
        text = text[: max_chars - 4].rsplit("\n", 1)[0] + "\n..."
    return text


EXPORT_TITLE = "Fission 180 for AI models (all the documentation in one file)"


def tokens_text(characters):
    """About how many tokens (what AI apps count their context in) a text of this many
    characters is, in words: about 4 characters a token for English Markdown."""
    tokens = characters / 4.0
    if tokens >= 1000:
        return "{:,}".format(int(round(tokens, -3)))
    return "{:,}".format(int(round(tokens, -2)) or 100)


def export_text(full=False, lib=None, compact=False):
    """Every document in one Markdown file, for AI apps that load files. Leaves out the copy
    of the user documentation (user/) unless full; compact also leaves out the reference
    pages and the golden model index (the handbook, guides, recipes and tools.md stay). A
    link fission180://docs/<path> points to the part of this file headed "File: <path>"."""
    lib = lib or library()

    def wanted(doc):
        if doc.kind != "text/markdown":
            return False
        if doc.rel.startswith("user/"):
            return bool(full)
        if compact and doc.rel.startswith(("reference/", "examples/")):
            return False
        return True

    chosen = [d for d in lib.docs if wanted(d)]
    what = "the handbook, the guides, the recipes and the list of tools"
    if compact:
        what = "the handbook, the guides, the recipes and the list of tools (one line each)"
    if not compact:
        what = "the handbook, the guides, the recipes, the reference page of every tool"
    if full:
        what += " and Fission 180's documentation for people"
    out = [
        "# " + EXPORT_TITLE,
        "",
        "Fission 180 is a parametric CAD program built on FreeCAD that works like Autodesk "
        "Fusion. This file holds Fission 180's documentation for AI models: %s. Each part "
        'starts with a line "File: <path>"; a link fission180://docs/<path> in the text means '
        "that part. When Fission 180's MCP server is connected, the same documents are "
        "resources and the tools docs_search / docs_read / examples_search search them." % what,
        "",
        "## Contents",
        "",
    ]
    for doc in chosen:
        out.append("- File: %s (%s)" % (doc.rel, doc.title))
    for doc in chosen:
        text = doc.text.rstrip("\n")
        if compact and doc.rel == "tools.md":
            text = compact_tools(text)
        out += ["", "---", "", "File: %s" % doc.rel, "", text]
    return "\n".join(out).rstrip() + "\n"


def compact_tools(text):
    """tools.md for the compact file: without the table of every tool (the lists by category
    below it name each tool again), and each tool's line cut to its first sentence (the whole
    description is on its reference page and in tools/list). Wave 8 brought it from 60 to 111
    thousand characters, the compact file past 300 thousand (about 84 thousand tokens)."""
    out = []
    skipping = False
    for line in text.split("\n"):
        if line.startswith("## "):
            skipping = line.strip() == "## All tools"
            if skipping:
                out.append(
                    "(The table of every tool is left out of this compact file: the lists "
                    "below name every tool, by category.)"
                )
                continue
        if skipping:
            continue
        if line.startswith("- [`") and "): " in line:
            head, _sep, rest = line.partition("): ")
            out.append(head + "): " + _first_sentence(rest))
            continue
        out.append(line)
    return "\n".join(out)


def _first_sentence(text, longest=240):
    """The first sentence of a tool's description (a full stop followed by a space, after a
    few words: "e.g. " and "mm. " inside a sentence are rare there), at most `longest`
    characters, cut at a word."""
    end = text.find(". ", 20)
    sentence = text if end < 0 else text[: end + 1]
    if len(sentence) > longest:
        sentence = sentence[:longest].rsplit(" ", 1)[0] + "..."
    return sentence


def _example_row(ex, most=170):
    """One example in one line: its path, what it is, what it shows, the tools in it."""
    note = _first_sentence(ex.get("note") or "", most)
    tools = [t for t in ex["tools"] if t not in ("new_design", "check_design", "inspect_design")]
    row = "- %s: %s%s. Tools: %s%s" % (
        ex["uri"].replace("fission180://docs/", "").replace(GOLDEN_URI, "golden/"),
        ex["title"].replace("Recipe: ", ""),
        ". " + note.rstrip(".") if note and note != ex["title"] else "",
        ", ".join(tools[:8]) or "none",
        ", ..." if len(tools) > 8 else "",
    )
    return row + (" (known gap: %s)" % ex["known_gap"] if ex.get("known_gap") else "")


# -- the tools ------------------------------------------------------------------------------------
TOOLS = ("docs_search", "docs_read", "examples_search")


def _compact(value):
    from . import bridge_core

    return bridge_core.compact_json(value)


def tool_answer(tool, args, lib=None):
    """The answer of docs_search / docs_read / examples_search: (text, is_error). Never
    raises (a broken docs folder is told in a sentence)."""
    args = args if isinstance(args, dict) else {}
    try:
        lib = lib or library()
        if not lib.docs and tool != "examples_search":
            return (
                "Fission 180's documentation for AI models is not installed here (%s is empty)."
                % lib.root,
                True,
            )
        if tool == "docs_search":
            try:
                found = search(
                    args.get("query", ""),
                    int(args.get("limit", 8)),
                    args.get("scope", "all"),
                    lib=lib,
                )
            except UnknownScope as exc:
                return str(exc), True
            if not found["results"]:
                return (
                    "Nothing in the documentation matches %r%s. Try other or fewer words; "
                    "docs_read with path index lists every document."
                    % (
                        found["query"],
                        "" if args.get("scope", "all") == "all" else " in %s" % args["scope"],
                    ),
                    False,
                )
            head = "%d of %d matching sections (read one with docs_read and its path):" % (
                len(found["results"]),
                found["total"],
            )
            rows = [
                "%s%s  %s\n  %s"
                % (
                    r["path"],
                    "" if r["anchor"] == "top" else "#" + r["anchor"],
                    r["section"]
                    if r["section"] == r["document"]
                    else "%s: %s" % (r["document"], r["section"]),
                    r["snippet"],
                )
                for r in found["results"]
            ]
            return head + "\n" + "\n".join(rows), False
        if tool == "docs_read":
            target = args.get("path", "")
            if args.get("section") and "#" not in target:
                target = target + "#" + str(args["section"]).lstrip("#")
            got = read(target, int(args.get("page", 1)), lib=lib)
            where = got["uri"]
            head = "%s (%s)%s, page %d of %d%s:" % (
                where,
                got["title"],
                ", section %s" % got["section"] if got["section"] else "",
                got["page"],
                got["pages"],
                "; ask page %d for more" % (got["page"] + 1) if got["page"] < got["pages"] else "",
            )
            text = head + "\n\n" + got["text"].rstrip("\n")
            if got.get("sections"):
                text += "\n\nSections (give one as section, or path#anchor):\n" + "\n".join(
                    "%s#%s %s" % ("  " * (s["level"] - 1), s["anchor"], s["title"])
                    for s in got["sections"]
                )
            return text, False
        if tool == "examples_search":
            found = examples(
                args.get("query", ""),
                args.get("tool"),
                args.get("op"),
                args.get("tag"),
                args.get("kind", "all"),
                int(args.get("limit", 3)),
                lib=lib,
            )
            if not found["results"]:
                return (
                    "No example matches. Try fewer words, or kind recipe / golden alone.",
                    False,
                )
            rows = [_example_row(ex) for ex in found["results"]]
            head = "%d of %d examples, best first (docs_read with its path gives all its calls)%s:" % (
                len(rows),
                found["total"],
                "; more with limit" if found["total"] > len(rows) else "",
            )
            return head + "\n" + "\n".join(rows), False
        return "There is no documentation tool called %r." % tool, True
    except NotFound as exc:
        return str(exc), True
    except Exception as exc:  # never let a docs problem end a tool call badly
        return "Fission 180 could not read its documentation: %s" % exc, True
