from __future__ import annotations

import re
from dataclasses import dataclass

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)


@dataclass(frozen=True)
class Chunk:
    index: int
    heading: str
    text: str
    approx_tokens: int


def estimate_tokens(text: str) -> int:
    """Whitespace-based token estimate aligned with Gemini File Search white_space_config."""
    words = text.split()
    return max(1, int(round(len(words) * 1.3))) if words else 0


def chunk_markdown(
    markdown: str,
    *,
    max_tokens: int = 400,
    overlap_tokens: int = 40,
) -> list[Chunk]:
    """Split Markdown on heading boundaries first, then apply sliding-window token chunking.

    Mirrors the `white_space_config` passed to Gemini File Search Store so we can
    deterministically log chunk counts per file and total chunks embedded.
    """
    if max_tokens <= 0:
        raise ValueError("max_tokens must be positive")
    if overlap_tokens < 0 or overlap_tokens >= max_tokens:
        raise ValueError("overlap_tokens must be in [0, max_tokens)")

    # Strip YAML frontmatter for chunk counting
    body = re.sub(r"^---\n.*?\n---\n+", "", markdown, count=1, flags=re.DOTALL).strip()
    if not body:
        return []

    sections: list[tuple[str, str]] = []
    matches = list(HEADING_RE.finditer(body))
    if not matches:
        sections.append(("Document", body))
    else:
        if matches[0].start() > 0:
            preamble = body[: matches[0].start()].strip()
            if preamble:
                sections.append(("Overview", preamble))
        for i, m in enumerate(matches):
            start = m.start()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
            heading = m.group(2).strip()
            content = body[start:end].strip()
            if content:
                sections.append((heading, content))

    max_words = max(1, int(max_tokens / 1.3))
    overlap_words = int(overlap_tokens / 1.3)
    step = max(1, max_words - overlap_words)

    chunks: list[Chunk] = []
    for heading, sec_text in sections:
        words = sec_text.split()
        if len(words) <= max_words:
            chunks.append(
                Chunk(
                    index=len(chunks),
                    heading=heading,
                    text=sec_text,
                    approx_tokens=estimate_tokens(sec_text),
                )
            )
            continue
        for pos in range(0, len(words), step):
            slice_words = words[pos : pos + max_words]
            if not slice_words:
                break
            chunk_text = " ".join(slice_words)
            chunks.append(
                Chunk(
                    index=len(chunks),
                    heading=heading,
                    text=chunk_text,
                    approx_tokens=estimate_tokens(chunk_text),
                )
            )
            if pos + max_words >= len(words):
                break
    return chunks
