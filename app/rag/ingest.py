"""Build the RAG index: python -m app.rag.ingest

Reads data/go_pdfs/*.txt (public official text), chunks it, embeds the chunks with Gemini (free tier)
and stores them in the go_chunks table (pgvector). Safe to run again: each source is replaced.
Only some sources: python -m app.rag.ingest tnadw.tn.gov.in   (keeps sources whose URL contains the text)
Needs GEMINI_API_KEY and the database (docker compose up -d db).
"""
import asyncio
import logging
import sys

from app.config import get_settings
from app.db.session import SessionLocal, init_db
from app.rag.gemini import embed
from app.rag.store import chunk_text, load_sources, save_chunks

logger = logging.getLogger(__name__)


async def ingest(only: str | None = None) -> int:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise SystemExit("GEMINI_API_KEY is not set")
    init_db()
    total = 0
    for source in load_sources():
        if only and only not in source.source_url:
            continue
        chunks = chunk_text(source.body)
        vectors = await embed(chunks, settings.gemini_api_key, settings.gemini_embed_model, retries=5)
        with SessionLocal.begin() as session:
            total += save_chunks(session, source, chunks, vectors)
        logger.info("%s: %d chunks", source.source_url, len(chunks))
    return total


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print(f"stored {asyncio.run(ingest(sys.argv[1] if len(sys.argv) > 1 else None))} chunks")
