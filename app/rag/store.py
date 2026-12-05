"""RAG store: chunk the saved official texts (data/go_pdfs/*.txt), keep them in go_chunks, search them.

Only public government text is stored. Each saved text starts with a header:
    source_url: ...
    fetched_on: ...
    title: ...
    schemes: bc_mbc_dnc_postmatric        (comma-separated scheme ids)
    method: ...
    ---
"""
import math
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import GoChunk

SOURCES_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "go_pdfs"
MAX_CHARS = 900  # about 200-250 words: small enough to be specific, big enough to keep a rule together
PAGE_BREAK = "--- page break ---"


@dataclass
class Source:
    source_url: str
    title: str
    schemes: list[str]
    body: str
    method: str = ""  # how the text was read: web page / PDF text layer / "... OCR ..." for scans


def parse_source(text: str) -> Source:
    head, sep, body = text.partition("\n---\n")
    if not sep:
        raise ValueError("source file has no header")
    meta = dict(line.split(":", 1) for line in head.splitlines() if ":" in line)
    meta = {k.strip(): v.strip() for k, v in meta.items()}
    schemes = [s.strip() for s in meta.get("schemes", "").split(",") if s.strip()]
    if not meta.get("source_url") or not schemes:
        raise ValueError("source file needs source_url and schemes")
    return Source(meta["source_url"], meta.get("title", ""), schemes, body, meta.get("method", ""))


def _split_long(line: str, max_chars: int) -> list[str]:
    parts, cur = [], ""
    for word in line.split():
        if cur and len(cur) + 1 + len(word) > max_chars:
            parts.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    return parts + ([cur] if cur else [])


def chunk_text(body: str, max_chars: int = MAX_CHARS) -> list[str]:
    """Join lines into chunks of at most ~max_chars. The last line of a chunk starts the next one (overlap)."""
    lines = [p for raw in body.splitlines() if (s := raw.strip()) and s != PAGE_BREAK
             for p in _split_long(s, max_chars)]
    chunks, cur = [], []
    for line in lines:
        if cur and len(" ".join(cur)) + 1 + len(line) > max_chars:
            chunks.append("\n".join(cur))
            cur = cur[-1:] if len(cur[-1]) + len(line) < max_chars else []
        cur.append(line)
    if cur:
        chunks.append("\n".join(cur))
    return chunks


def load_sources(folder: Path = SOURCES_DIR) -> list[Source]:
    return [parse_source(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.txt"))]


def save_chunks(session: Session, source: Source, chunks: list[str], vectors: list[list[float]]) -> int:
    """Replace this source's chunks (so running ingest twice doesn't make duplicates)."""
    session.execute(delete(GoChunk).where(GoChunk.source_url == source.source_url))
    for scheme_id in source.schemes:
        session.add_all(GoChunk(scheme_id=scheme_id, source_url=source.source_url, title=source.title[:300],
                                chunk_index=i, text=c, embedding=v) for i, (c, v) in enumerate(zip(chunks, vectors)))
    return len(chunks) * len(source.schemes)


def _cosine(a: list[float], b: list[float]) -> float:
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else 0.0


def search(session_factory: sessionmaker, scheme_id: str, query_vec: list[float], k: int = 4) -> list[dict]:
    """The k chunks of this scheme closest to the query (pgvector cosine distance; plain Python on SQLite)."""
    with session_factory() as s:
        q = select(GoChunk).where(GoChunk.scheme_id == scheme_id)
        if s.get_bind().dialect.name == "postgresql":
            rows = s.scalars(q.order_by(GoChunk.embedding.cosine_distance(query_vec)).limit(k)).all()
        else:
            rows = sorted(s.scalars(q).all(), key=lambda r: -_cosine(list(r.embedding), query_vec))[:k]
        return [{"source_url": r.source_url, "title": r.title, "text": r.text} for r in rows]
