# SPDX-License-Identifier: LGPL-2.1-or-later
"""Qt's own file format for translations (.qm), written in memory: so that the words Qt puts into windows by itself
(OK, Copy, Paste: qt_words.py) are shown in every language, also those Qt has no file for (Hindi, Indonesian).
Pure Python."""

import struct

_MAGIC = bytes.fromhex("3cb86418caef9c95cd211cbf60a1bddd")
_HASHES, _MESSAGES = 0x42, 0x69
_END, _TRANSLATION, _SOURCE, _CONTEXT, _COMMENT = 1, 3, 6, 7, 8


def _hash(data):
    """The hash Qt finds a text by (ELF's)."""
    h = 0
    for byte in data:
        h = ((h << 4) + byte) & 0xFFFFFFFF
        high = h & 0xF0000000
        if high:
            h ^= high >> 24
        h &= ~high & 0xFFFFFFFF
    return h or 1


def pack(rows):
    """The bytes of a .qm file of [(context, English, translation)]."""
    messages, places = b"", []

    def part(tag, data):
        return struct.pack(">BI", tag, len(data)) + data

    for context, source, said in rows:
        places.append((_hash(source.encode("utf-8")), len(messages)))
        messages += part(_TRANSLATION, said.encode("utf-16-be")) + part(_COMMENT, b"")
        messages += part(_SOURCE, source.encode("utf-8")) + part(_CONTEXT, context.encode("utf-8")) + bytes([_END])
    hashes = b"".join(struct.pack(">II", h, at) for h, at in sorted(places))
    return _MAGIC + part(_HASHES, hashes) + part(_MESSAGES, messages)
