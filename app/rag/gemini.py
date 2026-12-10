"""Tiny Gemini REST client (free tier). Only PUBLIC text may be sent here.

The Gemini free tier may use inputs for training, so callers must send only official scheme text
and anonymous result codes: never names, numbers, dates or anything the user typed.
"""
import asyncio

import httpx

from app.db.models import EMBED_DIM

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
TIMEOUT_S = 30
BATCH = 50  # texts per embedding request
RETRY_WAIT_S = 65  # the free-tier limit is per minute


async def embed(texts: list[str], api_key: str, model: str, task: str = "RETRIEVAL_DOCUMENT",
                retries: int = 0, timeout: float = TIMEOUT_S) -> list[list[float]]:
    """One vector (EMBED_DIM numbers) per text. task: RETRIEVAL_DOCUMENT for G.O. chunks, RETRIEVAL_QUERY for queries.

    retries: how often to wait and try again after a 429 (free-tier per-minute limit). Only the offline
    ingest uses this; the website never waits (it falls back to static text instead).
    """
    vectors: list[list[float]] = []
    async with httpx.AsyncClient(timeout=timeout) as client:
        for i in range(0, len(texts), BATCH):
            requests = [{"model": f"models/{model}", "content": {"parts": [{"text": t}]},
                         "taskType": task, "outputDimensionality": EMBED_DIM} for t in texts[i:i + BATCH]]
            for attempt in range(retries + 1):
                r = await client.post(f"{BASE_URL}/{model}:batchEmbedContents", json={"requests": requests},
                                      headers={"x-goog-api-key": api_key})
                if r.status_code != 429 or attempt == retries:
                    break
                await asyncio.sleep(RETRY_WAIT_S)
            r.raise_for_status()
            vectors += [e["values"] for e in r.json()["embeddings"]]
    if len(vectors) != len(texts) or any(len(v) != EMBED_DIM for v in vectors):
        raise ValueError("unexpected embedding size")
    return vectors


async def generate_json(prompt: str, api_key: str, model: str, temperature: float = 0.2, schema: dict | None = None,
                        timeout: float = TIMEOUT_S) -> str:
    """Ask Gemini for a JSON answer; returns the raw JSON text.

    schema: a JSON Schema the answer must follow (structured output). The scheme drafting tool uses this with
    temperature 0; the explanations keep the defaults.
    """
    config = {"responseMimeType": "application/json", "temperature": temperature}
    if schema is not None:
        config["responseJsonSchema"] = schema
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": config}
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.post(f"{BASE_URL}/{model}:generateContent", json=body, headers={"x-goog-api-key": api_key})
        r.raise_for_status()  # 429 (free-tier limit) also lands here -> the caller falls back
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]
