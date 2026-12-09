"""Line + intra-line diffing.

The diff is returned as compact opcode blocks (not per-line rows) so large,
mostly-unchanged files stay small on the wire. The frontend expands the blocks
into split / unified rows using the stored before/after text.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from .types import DiffBlock, FileDiff

_TOKEN_RE = re.compile(r"\w+|\s+|[^\w\s]", re.UNICODE)
# Past this many lines on either side we switch on difflib's autojunk heuristic to keep latency bounded.
_AUTOJUNK_THRESHOLD = 6000
_MAX_INLINE_LINE_LEN = 600


def split_lines(text: str | None) -> list[str]:
    if not text:
        return []
    # Normalise newlines so CRLF / LF differences never show up as changes.
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def normalise_text(text: str | None) -> str | None:
    if text is None:
        return None
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _tokens(line: str) -> list[str]:
    return _TOKEN_RE.findall(line)


def _merge_ranges(ranges: list[list[int]]) -> list[list[int]]:
    if not ranges:
        return []
    ranges.sort()
    merged = [ranges[0][:]]
    for start, end in ranges[1:]:
        if start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def inline_ranges(old: str, new: str) -> dict[str, list[list[int]]] | None:
    """Character ranges that differ between two paired lines, or ``None`` when the lines are too different."""
    if len(old) > _MAX_INLINE_LINE_LEN or len(new) > _MAX_INLINE_LINE_LEN:
        return None
    a, b = _tokens(old), _tokens(new)
    sm = SequenceMatcher(None, a, b, autojunk=False)
    # If the lines share very little, highlighting individual tokens is just noise.
    if sm.ratio() < 0.35:
        return None
    a_off = [0]
    for t in a:
        a_off.append(a_off[-1] + len(t))
    b_off = [0]
    for t in b:
        b_off.append(b_off[-1] + len(t))
    ra: list[list[int]] = []
    rb: list[list[int]] = []
    for tag, i0, i1, j0, j1 in sm.get_opcodes():
        if tag == "equal":
            continue
        if i1 > i0:
            ra.append([a_off[i0], a_off[i1]])
        if j1 > j0:
            rb.append([b_off[j0], b_off[j1]])
    return {"a": _merge_ranges(ra), "b": _merge_ranges(rb)}


def _collapse(ranges: list[tuple[int, int]]) -> list[list[int]]:
    """Merge adjacent / overlapping 1-based inclusive ranges."""
    out: list[list[int]] = []
    for s, e in sorted(ranges):
        if out and s <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def diff_texts(before: str | None, after: str | None) -> FileDiff:
    a = split_lines(before)
    b = split_lines(after)
    # ``"a\n".split("\n")`` yields a trailing empty element; drop it so line counts match editors.
    if a and a[-1] == "":
        a.pop()
    if b and b[-1] == "":
        b.pop()

    autojunk = len(a) > _AUTOJUNK_THRESHOLD or len(b) > _AUTOJUNK_THRESHOLD
    sm = SequenceMatcher(None, a, b, autojunk=autojunk)

    blocks: list[DiffBlock] = []
    added = removed = hunks = 0
    changed_after: list[tuple[int, int]] = []
    changed_before: list[tuple[int, int]] = []

    for tag, a0, a1, b0, b1 in sm.get_opcodes():
        if tag == "equal":
            blocks.append(DiffBlock(op="equal", a0=a0, a1=a1, b0=b0, b1=b1))
            continue
        hunks += 1
        removed += a1 - a0
        added += b1 - b0
        if a1 > a0:
            changed_before.append((a0 + 1, a1))
        if b1 > b0:
            changed_after.append((b0 + 1, b1))
        inline = None
        if tag == "replace":
            paired = min(a1 - a0, b1 - b0)
            inline = []
            for k in range(paired):
                inline.append(inline_ranges(a[a0 + k], b[b0 + k]) or {"a": [], "b": []})
        blocks.append(DiffBlock(op=tag, a0=a0, a1=a1, b0=b0, b1=b1, inline=inline))  # type: ignore[arg-type]

    return FileDiff(
        blocks=blocks,
        added=added,
        removed=removed,
        hunks=hunks,
        changed_after=_collapse(changed_after),
        changed_before=_collapse(changed_before),
    )


def line_in_ranges(line: int, ranges: list[list[int]]) -> bool:
    return any(s <= line <= e for s, e in ranges)


def range_overlaps(start: int, end: int, ranges: list[list[int]]) -> bool:
    return any(s <= end and start <= e for s, e in ranges)
