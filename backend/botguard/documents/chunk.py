"""Splits text into passages. Every passage is an exact slice of the original."""

import re

MAX_CHARS = 900

_HEADING = re.compile(r"^#{1,6}\s")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n")


def split_text(text: str, max_chars: int = MAX_CHARS) -> list[str]:
    """Pack paragraphs into passages, starting a new one at each Markdown heading."""
    passages: list[str] = []
    start: int | None = None
    end = 0
    for block_start, block_end in _blocks(text, max_chars):
        is_heading = _HEADING.match(text[block_start:block_end]) is not None
        too_long = start is not None and block_end - start > max_chars
        if start is not None and (is_heading or too_long):
            passages.append(text[start:end])
            start = None
        if start is None:
            start = block_start
        end = block_end
    if start is not None:
        passages.append(text[start:end])
    return passages


def _blocks(text: str, max_chars: int) -> list[tuple[int, int]]:
    blocks = []
    for match in re.finditer(r"\S(?:.|\n(?!\s*\n))*", text):
        start, end = match.start(), match.start() + len(match.group().rstrip())
        blocks.extend(_split_long(text, start, end, max_chars))
    return blocks


def _split_long(text: str, start: int, end: int, max_chars: int) -> list[tuple[int, int]]:
    pieces = []
    while end - start > max_chars:
        window = text[start : start + max_chars]
        breaks = [match.end() for match in _SENTENCE_END.finditer(window)]
        spaces = window.rfind(" ")
        cut = breaks[-1] if breaks else (spaces + 1 if spaces > 0 else max_chars)
        piece_end = start + len(text[start : start + cut].rstrip())
        if piece_end > start:
            pieces.append((start, piece_end))
        start += cut
    if text[start:end].strip():
        pieces.append((start, end))
    return pieces
