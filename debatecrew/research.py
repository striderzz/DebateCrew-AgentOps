"""Evidence helpers: turn web-search citations or uploaded documents into a numbered source list."""

from __future__ import annotations

import io
import re
from collections import Counter

from .llm.base import Citation
from .schemas import Source

MAX_SOURCES = 8
CHUNK_CHARS = 700
_WORD = re.compile(r"[a-z0-9]+")
_STOP = set(
    "a an the of to in on for and or is are be with should vs versus than that this it as by at from use "
    "do does more less raise raises".split()
)


def sources_from_citations(citations: list[Citation], origin: str = "web") -> list[Source]:
    """Dedupe by URL, keep the longest snippet per URL, number them S1..Sn."""
    by_url: dict[str, Citation] = {}
    order: list[str] = []
    for c in citations:
        if c.url not in by_url:
            by_url[c.url] = c
            order.append(c.url)
        elif len(c.snippet) > len(by_url[c.url].snippet):
            by_url[c.url] = c
    out = []
    for i, url in enumerate(order[:MAX_SOURCES], start=1):
        c = by_url[url]
        snippet = " ".join(c.snippet.split())[:400]
        out.append(Source(id=f"S{i}", url=url, title=c.title[:160] or url, snippet=snippet, origin=origin))
    return out


def extract_text(filename: str, data: bytes) -> str:
    if filename.lower().endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    return data.decode("utf-8", errors="replace")


def _terms(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if w not in _STOP and len(w) > 2]


def _chunks(text: str) -> list[str]:
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, buf = [], ""
    for p in paras:
        if len(buf) + len(p) > CHUNK_CHARS and buf:
            chunks.append(buf)
            buf = ""
        buf = f"{buf}\n{p}".strip()
    if buf:
        chunks.append(buf)
    # Split very long paragraphs too.
    out = []
    for c in chunks:
        out.extend(c[i : i + CHUNK_CHARS] for i in range(0, len(c), CHUNK_CHARS))
    return out


def sources_from_documents(motion: str, docs: list[tuple[str, str]], k: int = 6) -> list[Source]:
    """Rank chunks of uploaded docs by term overlap with the motion (a small BM25-style score)."""
    q = Counter(_terms(motion))
    scored: list[tuple[float, str, int, str]] = []
    for name, text in docs:
        for i, chunk in enumerate(_chunks(text)):
            terms = Counter(_terms(chunk))
            if not terms:
                continue
            overlap = sum(min(terms[t], 3) for t in q)
            score = overlap / (1 + len(chunk) / 1000)
            scored.append((score, name, i, chunk))
    scored.sort(key=lambda x: x[0], reverse=True)
    picked = [s for s in scored if s[0] > 0][:k] or scored[:k]
    return [
        Source(id=f"S{n}", url=f"upload://{name}#chunk-{i + 1}", title=f"{name}, part {i + 1}",
               snippet=" ".join(chunk.split())[:400], origin="upload")
        for n, (_, name, i, chunk) in enumerate(picked, start=1)
    ]


CITE = re.compile(r"\[(S\d+)\]")


def cited_ids(text: str) -> list[str]:
    seen: list[str] = []
    for m in CITE.findall(text):
        if m not in seen:
            seen.append(m)
    return seen
