"""Explain an eligibility result in simple Tamil + English, citing the official source.

PRIVACY: Gemini gets ONLY
  1. anonymous result codes from the rule engine (e.g. "income: not_eligible"), and
  2. public official text (the rule quotes + chunks retrieved from data/go_pdfs/).
Never names, numbers, dates or any value the user typed. `anonymous_facts` builds the prompt data from a
fixed list of keys, so even if the engine result grew a new field it would not be sent.

If Gemini is off, fails, or hits its free-tier limit, we return the static text instead.
"""
import asyncio
import json
import logging

import httpx
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.eligibility.messages import TITLES, static_explanation
from app.rag import gemini
from app.rag.store import search

logger = logging.getLogger(__name__)

TOP_K = 4
# The website never waits long for Gemini: the whole explanation (embedding + search + answer) must finish in
# this many seconds, and each HTTP call has the same connect + read timeout. Slower -> the static text.
EXPLAIN_TIMEOUT_S = 5
MAX_ANSWER_CHARS = 2000  # per language; a longer answer is probably rambling -> static text


def anonymous_facts(scheme: dict, result: dict) -> dict:
    """The ONLY result data that may go to Gemini: rule codes, outcomes and public rule text."""
    return {
        "scheme": scheme.get("name_en", scheme["id"]),
        "version": result.get("version"),
        "overall": result["result"],
        "conditions": [
            {"code": c["code"], "topic_en": TITLES["en"].get(c["code"], c["code"]),
             "topic_ta": TITLES["ta"].get(c["code"], c["code"]), "result": c["result"], "reason": c.get("reason"),
             **({"official_rule": c["citation"]["source_quote"], "source_url": c["citation"]["source_url"],
                 "conflict": c["citation"].get("conflict")} if c.get("citation") else {}),
             **({"depends_on": c["depends"]["en"]} if c.get("depends") else {})}
            for c in result["conditions"]
        ],
    }


def search_query(scheme: dict, result: dict) -> str:
    """Public text used to find the right chunks: scheme name + the rule codes we need to explain."""
    codes = " ".join(sorted({c["code"].replace("_", " ") for c in result["conditions"]}))
    return f"{scheme.get('name_en', scheme['id'])} eligibility {result.get('version') or ''} {codes}".strip()


def build_prompt(facts: dict, chunks: list[dict]) -> str:
    sources = "\n\n".join(f"[{i}] {c['title']} ({c['source_url']})\n{c['text']}" for i, c in enumerate(chunks, 1))
    return (
        "You explain Tamil Nadu scholarship eligibility results to students in very simple words.\n"
        "Use ONLY the result codes and the official text below. Do not add any rule, number or date that is "
        "not in the official text. A result of 'unknown' means we could not decide: say that clearly and tell "
        "the student to confirm with the department. Cite the source URL for every rule you mention.\n"
        "Never print the codes (like govt_school_6_12, not_eligible, unknown): use topic_en / topic_ta and plain "
        "words such as 'meets the rule', 'does not meet the rule', 'not decided'. Write the Tamil answer fully in "
        "simple Tamil (English only for URLs and scheme names).\n"
        'Reply as JSON: {"en": "<English, max 120 words>", "ta": "<simple Tamil, max 120 words>"}\n\n'
        f"RESULT (anonymous codes):\n{json.dumps(facts, ensure_ascii=False, indent=1)}\n\n"
        f"OFFICIAL TEXT:\n{sources}"
    )


def _answer(raw: str, chunks: list[dict]) -> dict:
    data = json.loads(raw)
    en, ta = str(data["en"]).strip(), str(data["ta"]).strip()
    if not en or not ta or len(en) > MAX_ANSWER_CHARS or len(ta) > MAX_ANSWER_CHARS:
        raise ValueError("bad answer")
    return {"en": en, "ta": ta, "source": "gemini",
            "chunks": [{"source_url": c["source_url"], "title": c["title"]} for c in chunks]}


async def _with_deadline(work, fallback) -> dict:
    """Run the Gemini work with the EXPLAIN_TIMEOUT_S deadline; any error, 429, timeout or empty index ->
    fallback(). Logs only the error type, never the text."""
    try:
        answer = await asyncio.wait_for(work, EXPLAIN_TIMEOUT_S)
    except (httpx.HTTPError, SQLAlchemyError, ValueError, KeyError, IndexError, TypeError, TimeoutError) as e:
        logger.warning("explain: using static text (%s)", type(e).__name__)
        return fallback()
    return answer or fallback()


def _static(scheme: dict, result: dict) -> dict:
    return {"en": static_explanation(result, "en"), "ta": static_explanation(result, "ta"),
            "source": "static", "chunks": []}


async def explain(scheme: dict, result: dict, settings: Settings | None = None,
                  session_factory: sessionmaker | None = None) -> dict:
    """{en, ta, source: "gemini" | "static", chunks: [{source_url, title}]}"""
    settings = settings or get_settings()
    if not settings.gemini_api_key:
        return _static(scheme, result)
    if session_factory is None:
        from app.db.session import SessionLocal
        session_factory = SessionLocal

    async def ask() -> dict | None:
        [query_vec] = await gemini.embed([search_query(scheme, result)], settings.gemini_api_key,
                                         settings.gemini_embed_model, task="RETRIEVAL_QUERY",
                                         timeout=EXPLAIN_TIMEOUT_S)
        chunks = await asyncio.to_thread(search, session_factory, scheme["id"], query_vec, TOP_K)
        if not chunks:  # index not built yet: nothing official to ground the answer in
            return None
        raw = await gemini.generate_json(build_prompt(anonymous_facts(scheme, result), chunks),
                                         settings.gemini_api_key, settings.gemini_model, timeout=EXPLAIN_TIMEOUT_S)
        return _answer(raw, chunks)

    return await _with_deadline(ask(), lambda: _static(scheme, result))


# ---------- Milestone 4 Stage C: one explanation for a combined report (1-3 schemes) ----------
TOP_K_EACH = 2  # official chunks per scheme, so 3 schemes still give a short prompt


def _static_many(pairs: list[tuple[dict, dict]]) -> dict:
    """Static text: each scheme's own static explanation under its name."""
    out = {}
    for lang in ("en", "ta"):
        name = "name_ta" if lang == "ta" else "name_en"
        out[lang] = "\n\n".join(f"{scheme.get(name, scheme['id'])}\n{static_explanation(result, lang)}"
                                for scheme, result in pairs)
    return {**out, "source": "static", "chunks": []}


async def explain_many(pairs: list[tuple[dict, dict]], settings: Settings | None = None,
                       session_factory: sessionmaker | None = None) -> dict:
    """{en, ta, source, chunks} for several schemes with AT MOST ONE Gemini explanation call (one embedding
    request for all search queries + one generate call). Gemini gets only anonymous_facts of each scheme and
    public official text. Any error, 429 or empty index -> the static text."""
    settings = settings or get_settings()
    if not settings.gemini_api_key or not pairs:
        return _static_many(pairs)
    if session_factory is None:
        from app.db.session import SessionLocal
        session_factory = SessionLocal

    async def ask() -> dict | None:
        vectors = await gemini.embed([search_query(s, r) for s, r in pairs], settings.gemini_api_key,
                                     settings.gemini_embed_model, task="RETRIEVAL_QUERY", timeout=EXPLAIN_TIMEOUT_S)
        chunks = []
        for (scheme, _), vec in zip(pairs, vectors):
            chunks += await asyncio.to_thread(search, session_factory, scheme["id"], vec, TOP_K_EACH)
        if not chunks:
            return None
        facts = {"schemes": [anonymous_facts(s, r) for s, r in pairs]}
        raw = await gemini.generate_json(build_prompt(facts, chunks), settings.gemini_api_key, settings.gemini_model,
                                         timeout=EXPLAIN_TIMEOUT_S)
        return _answer(raw, chunks)

    return await _with_deadline(ask(), lambda: _static_many(pairs))
