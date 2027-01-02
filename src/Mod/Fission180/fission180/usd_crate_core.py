# SPDX-License-Identifier: LGPL-2.1-or-later
"""The binary form of a USD layer (.usdc, "crate"; inside most .usdz files other programs
write), read into the same prims the text form gives (usd_core.py). No FreeCAD, no Qt, no USD
library: numpy. Written from the open description of the format (AOUSD Core Specification 1.0,
"Crate file format"); unit tested against files Pixar's own library wrote.

A crate is tables: tokens (every word, once), strings, fields (a name and a value), sets of
fields, paths (a tree) and specs (a path with its set of fields). A value is eight bytes: its
type, and either the value itself or where in the file it is."""

import struct

import numpy as np

from .mesh_files_core import FileError
from .i18n import tr

MAGIC = b"PXR-USDC"
_ARRAY, _INLINED, _COMPRESSED = 1 << 63, 1 << 62, 1 << 61
_NONE = 0xFFFFFFFF
BIGGEST = 1 << 31  # (bytes one table or array may take once unpacked)

# type number -> numpy kind and how many of them make one value
_NUMBERS = {
    1: ("|u1", 1), 2: ("|u1", 1), 3: ("<i4", 1), 4: ("<u4", 1), 5: ("<i8", 1), 6: ("<u8", 1),
    7: ("<f2", 1), 8: ("<f4", 1), 9: ("<f8", 1), 13: ("<f8", 4), 14: ("<f8", 9), 15: ("<f8", 16),
    16: ("<f8", 4), 17: ("<f4", 4), 18: ("<f2", 4), 19: ("<f8", 2), 20: ("<f4", 2),
    21: ("<f2", 2), 22: ("<i4", 2), 23: ("<f8", 3), 24: ("<f4", 3), 25: ("<f2", 3),
    26: ("<i4", 3), 27: ("<f8", 4), 28: ("<f4", 4), 29: ("<f2", 4), 30: ("<i4", 4),
    56: ("<f8", 1),
}  # fmt: skip
_BOOL, _STRING, _TOKEN, _ASSET = 1, 10, 11, 12
_MATRICES = {13: 2, 14: 3, 15: 4}
_QUATERNIONS = (16, 17, 18)
_REFERENCES, _TOKENS, _SPECIFIER, _VARIANTS, _SAMPLES, _PAYLOAD, _PAYLOADS = 35, 41, 42, 45, 46, 47, 55
PRIM, ATTRIBUTE, RELATIONSHIP = 6, 1, 8


def _unpack_block(data, limit):
    """One LZ4 block."""
    out = bytearray()
    pos, end = 0, len(data)
    while pos < end:
        head = data[pos]
        pos += 1
        count = head >> 4
        if count == 15:
            while True:
                more = data[pos]
                pos += 1
                count += more
                if more != 255:
                    break
        out += data[pos : pos + count]
        pos += count
        if pos >= end:
            break
        back = data[pos] | data[pos + 1] << 8
        pos += 2
        count = head & 15
        if count == 15:
            while True:
                more = data[pos]
                pos += 1
                count += more
                if more != 255:
                    break
        count += 4
        start = len(out) - back
        if back == 0 or start < 0 or len(out) + count > limit:
            raise FileError(tr("the file is damaged (a packed block)"))
        if back >= count:
            out += out[start : start + count]
        else:
            piece = bytes(out[start:])
            out += (piece * (count // back + 1))[:count]
    return bytes(out)


def unpack(data, limit):
    """What was packed: one LZ4 block, or several, each with its length before it."""
    if limit > BIGGEST:
        raise FileError(tr("it is too big to be read"))
    chunks, data = data[0], memoryview(data)[1:]
    if chunks == 0:
        return _unpack_block(data, limit)
    out, pos = [], 0
    for _ in range(chunks):
        size = struct.unpack_from("<i", data, pos)[0]
        out.append(_unpack_block(data[pos + 4 : pos + 4 + size], limit))
        pos += 4 + size
    return b"".join(out)


def unpack_numbers(data, count, wide=False):
    """`count` whole numbers written as differences: a common one, two bits for each saying how
    long its difference is, then the differences."""
    if count == 0:
        return np.zeros(0, dtype=np.int64)
    sizes = (8, 2, 4, 8) if wide else (4, 1, 2, 4)
    raw = unpack(data, sizes[0] + (count * 2 + 7) // 8 + count * sizes[0] + 16)
    common = int.from_bytes(raw[: sizes[0]], "little", signed=True)
    at = sizes[0]
    codes = np.frombuffer(raw, dtype=np.uint8, count=(count * 2 + 7) // 8, offset=at)
    codes = ((codes[:, None] >> np.array([0, 2, 4, 6], dtype=np.uint8)) & 3).reshape(-1)[:count]
    at += (count * 2 + 7) // 8
    length = np.array([0, sizes[1], sizes[2], sizes[3]], dtype=np.int64)[codes]
    where = at + np.concatenate([[0], np.cumsum(length)[:-1]])
    if at + int(length.sum()) > len(raw):
        raise FileError(tr("the file is damaged (a packed list of numbers)"))
    steps = np.full(count, common, dtype=np.int64)
    whole = np.frombuffer(raw, dtype=np.uint8)
    for code in (1, 2, 3):
        pick = np.nonzero(codes == code)[0]
        if len(pick):
            size = sizes[code]
            block = whole[where[pick][:, None] + np.arange(size)]
            steps[pick] = np.ascontiguousarray(block).view("<i%d" % size).reshape(-1)
    return np.cumsum(steps)


class Crate:
    def __init__(self, data):
        if data[:8] != MAGIC or len(data) < 88:
            raise FileError(tr("this is not a USD file"))
        self.data = data
        self.version = tuple(data[8:11])
        if self.version[0] != 0:
            raise FileError(
                tr("it is a newer USD file than can be read ({version})", version="%d.%d" % self.version[:2])
            )
        if self.version < (0, 4, 0):
            raise FileError(tr("it is a very old USD file ({version})", version="%d.%d.%d" % self.version))
        toc = struct.unpack_from("<q", data, 16)[0]
        count = struct.unpack_from("<Q", data, toc)[0]
        self.sections = {}
        for i in range(min(count, 64)):
            name, start, size = struct.unpack_from("<16sqq", data, toc + 8 + 32 * i)
            self.sections[name.split(b"\0")[0].decode("ascii", "replace")] = start, size
        self._tables()

    def _part(self, name):
        if name not in self.sections:
            raise FileError(tr("the file is damaged (no {part} in it)", part=name))
        return self.sections[name][0]

    def _u64(self, pos):
        return struct.unpack_from("<Q", self.data, pos)[0]

    def _list(self, pos, count, wide=False):
        """A packed list of whole numbers at pos: (its numbers, where it ends)."""
        size = self._u64(pos)
        pos += 8
        return unpack_numbers(self.data[pos : pos + size], count, wide), pos + size

    def _tables(self):
        pos = self._part("TOKENS")
        _count, full, size = struct.unpack_from("<QQQ", self.data, pos)
        words = unpack(self.data[pos + 24 : pos + 24 + size], full + 16)
        self.tokens = [w.decode("utf-8", "replace") for w in words.split(b"\0")]
        pos = self._part("STRINGS")
        count = self._u64(pos)
        self.strings = np.frombuffer(self.data, "<u4", count, pos + 8).tolist()
        pos = self._part("FIELDS")
        count = self._u64(pos)
        names, pos = self._list(pos + 8, count)
        size = self._u64(pos)
        values = np.frombuffer(unpack(self.data[pos + 8 : pos + 8 + size], count * 8 + 16), "<u8")
        self.fields = list(zip(names.tolist(), values.tolist()))
        pos = self._part("FIELDSETS")
        self.sets = self._list(pos + 8, self._u64(pos))[0].tolist()
        self._read_paths()
        pos = self._part("SPECS")
        count = self._u64(pos)
        paths, pos = self._list(pos + 8, count)
        sets, pos = self._list(pos, count)
        kinds, pos = self._list(pos, count)
        self.specs = list(zip(paths.tolist(), sets.tolist(), kinds.tolist()))

    def _read_paths(self):
        pos = self._part("PATHS")
        total = self._u64(pos)
        count = self._u64(pos + 8)
        index, pos = self._list(pos + 16, count)
        words, pos = self._list(pos, count)
        jumps, pos = self._list(pos, count)
        index, words, jumps = index.tolist(), words.tolist(), jumps.tolist()
        paths = [None] * total
        waiting = [(0, None)] if count else []
        while waiting:
            at, parent = waiting.pop()
            while True:
                if at >= count or paths[index[at]] is not None:
                    raise FileError(tr("the file is damaged (its paths)"))
                if parent is None:
                    path = "/"
                else:
                    word = self.tokens[abs(words[at])]
                    if words[at] < 0:
                        path = parent + "." + word
                    elif word.startswith("{"):
                        path = parent + word  # (a variant)
                    else:
                        path = parent.rstrip("/") + "/" + word
                paths[index[at]] = path
                jump = jumps[at]
                inside, beside = jump > 0 or jump == -1, jump >= 0
                if inside:
                    if beside:
                        waiting.append((at + jump, parent))
                    parent = path
                elif not beside:
                    break
                at += 1
        self.paths = paths

    # -- values
    def value(self, rep):
        """The value of eight bytes, or None for a kind nothing here needs."""
        kind = rep >> 48 & 0xFF
        payload = rep & (1 << 48) - 1
        if rep & _ARRAY:
            return self._array(kind, payload, bool(rep & _COMPRESSED))
        if rep & _INLINED:
            return self._inlined(kind, payload)
        if kind in _NUMBERS:
            code, count = _NUMBERS[kind]
            return _shaped(kind, np.frombuffer(self.data, code, count, payload))
        if kind == _TOKENS:
            count = self._u64(payload)
            return [self.tokens[i] for i in np.frombuffer(self.data, "<u4", count, payload + 8)]
        if kind == _SAMPLES:
            return self._first_sample(payload)
        if kind in (_REFERENCES, _PAYLOADS):
            return self._references(payload, kind == _REFERENCES)
        if kind == _PAYLOAD:
            asset, prim = struct.unpack_from("<II", self.data, payload)
            return [(self._string(asset), self._path(prim))]
        if kind == _VARIANTS:
            count = self._u64(payload)
            pairs = np.frombuffer(self.data, "<u4", count * 2, payload + 8).tolist()
            return {self._string(a): self._string(b) for a, b in zip(pairs[::2], pairs[1::2])}
        return None

    def _string(self, number):
        return "" if number == _NONE else self.tokens[self.strings[number]]

    def _path(self, number):
        return "" if number == _NONE else (self.paths[number] or "")

    def _inlined(self, kind, payload):
        raw = struct.pack("<I", payload & 0xFFFFFFFF)
        if kind == _BOOL:
            return bool(payload & 0xFF)
        if kind in (_TOKEN, _ASSET):
            return self.tokens[payload]
        if kind == _STRING:
            return self._string(payload)
        if kind == _SPECIFIER:
            return ("def", "over", "class")[payload] if payload < 3 else "over"
        if kind in _MATRICES:
            side = _MATRICES[kind]
            return np.diag(np.frombuffer(struct.pack("<Q", payload), "|i1", side).astype(float))
        if kind in (9, 56):  # (a double that is a float too)
            return struct.unpack("<f", raw)[0]
        if kind in (5, 6):
            return struct.unpack("<i" if kind == 5 else "<I", raw)[0]
        if kind in _NUMBERS:
            code, count = _NUMBERS[kind]
            if count == 1:
                size = np.dtype(code).itemsize
                return np.frombuffer(raw[:size], code)[0].item()
            if np.dtype(code).itemsize * count > 4:
                return np.frombuffer(raw, "|i1", count).astype(float)
            return np.frombuffer(raw, code, count).astype(float)
        return None

    def _array(self, kind, pos, packed):
        if pos == 0:
            return np.zeros(0)
        if self.version < (0, 5, 0):
            pos += 4
        if self.version < (0, 7, 0):
            count, pos = struct.unpack_from("<I", self.data, pos)[0], pos + 4
        else:
            count, pos = self._u64(pos), pos + 8
        if count > BIGGEST:
            raise FileError(tr("the file is damaged (a list without an end)"))
        if kind in (_TOKEN, _ASSET, _STRING):
            found = np.frombuffer(self.data, "<u4", count, pos).tolist()
            return [self._string(i) if kind == _STRING else self.tokens[i] for i in found]
        if kind not in _NUMBERS:
            return None
        code, each = _NUMBERS[kind]
        if packed and count >= 16:
            if kind in (3, 4, 5, 6):
                return self._list(pos, count, wide=kind in (5, 6))[0]
            how, pos = self.data[pos : pos + 1], pos + 1
            if how == b"i":
                return self._list(pos, count)[0].astype(float)
            if how != b"t":
                raise FileError(tr("the file is damaged (a packed list of numbers)"))
            size = struct.unpack_from("<I", self.data, pos)[0]
            table = np.frombuffer(self.data, code, size, pos + 4)
            return table[self._list(pos + 4 + table.nbytes, count)[0]]
        found = np.frombuffer(self.data, code, count * each, pos)
        return found.reshape(count, each) if each > 1 else found

    def _first_sample(self, pos):
        """An animated value: what it is at its first time."""
        pos += struct.unpack_from("<q", self.data, pos)[0]  # (the times, then the values)
        pos += 8
        pos += struct.unpack_from("<q", self.data, pos)[0]
        if not self._u64(pos):
            return None
        return self.value(self._u64(pos + 8))

    def _references(self, pos, plain):
        """[(file, prim)] of a list of references or payloads (what it adds, not what it takes
        away)."""
        flags, pos = self.data[pos], pos + 1
        found = []
        for bit in (2, 4, 32, 64, 8, 16):  # explicit, added, prepended, appended, deleted, ordered
            if not flags & bit:
                continue
            count, pos = self._u64(pos), pos + 8
            for _ in range(min(count, 100000)):
                asset, prim = struct.unpack_from("<II", self.data, pos)
                pos += 8
                if plain or self.version >= (0, 8, 0):
                    pos += 16  # (its time offset and scale)
                if plain:
                    if self._u64(pos):
                        return found + [(self._string(asset), self._path(prim))]
                    pos += 8  # (no custom data)
                if bit not in (8, 16):
                    found.append((self._string(asset), self._path(prim)))
        return found


def _shaped(kind, numbers):
    if kind in _MATRICES:
        return numbers.reshape(_MATRICES[kind], _MATRICES[kind]).astype(float)
    if kind in _QUATERNIONS:  # (kept as x y z w; the text form says w first)
        return np.array([numbers[3], numbers[0], numbers[1], numbers[2]], dtype=float)
    return numbers[0].item() if len(numbers) == 1 else numbers.astype(float)


WANTED = {
    "default", "timeSamples", "targetPaths", "specifier", "typeName", "active", "references",
    "payload", "variantSelection", "defaultPrim", "upAxis", "metersPerUnit", "instanceable",
}  # fmt: skip


def read_layer(data):
    """{path: (kind, {field: value})} of every spec of a crate file's bytes."""
    try:
        crate = Crate(data)
        cache, found = {}, {}
        for path, first, kind in crate.specs:
            fields = {}
            at = first
            while crate.sets[at] not in (-1, _NONE):
                number = crate.sets[at]
                name, rep = crate.fields[number]
                name = crate.tokens[name]
                if name in WANTED:
                    if number not in cache:
                        cache[number] = crate.value(rep)
                    fields[name] = cache[number]
                at += 1
            found[crate.paths[path]] = (kind, fields)
        return found
    except FileError:
        raise
    except (struct.error, IndexError, ValueError, TypeError, OverflowError) as exc:
        raise FileError(tr("the file is damaged ({error})", error=str(exc)))
